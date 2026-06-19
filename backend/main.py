"""
TrafficWatch – FastAPI backend
Run:  uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""
import asyncio
import json
import os
from typing import Set

import uuid

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Load backend-local env vars (e.g., ANTHROPIC_API_KEY) before config imports.
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

from config import CAMERAS, SNAPSHOT_DIR, UPLOAD_DIR

# Ensure snapshots dir exists before StaticFiles mount (must be at module level)
os.makedirs(SNAPSHOT_DIR, exist_ok=True)
from database import (
    create_upload_job,
    get_hourly_counts,
    get_recent_incidents,
    get_recent_vehicles,
    get_total_counts,
    get_upload_job,
    init_db,
    list_upload_jobs,
    resolve_incident,
    update_upload_job,
)
from detector import CameraProcessor
from search import nl_search


def _log_camera_task_done(task: asyncio.Task) -> None:
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        import traceback

        traceback.print_exception(type(exc), exc, exc.__traceback__)


MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MB
_ALLOWED_VIDEO_EXT = {".mp4", ".webm", ".mov", ".mkv"}


def _schedule_upload_ingest(job_id: str, camera_id: str, path: str, display_name: str) -> None:
    async def _go() -> None:
        update_upload_job(job_id, "processing", None)
        proc = CameraProcessor(
            {
                "id": camera_id,
                "name": display_name,
                "source": path,
                "type": "file",
            },
            broadcast_fn=None,
        )
        try:
            await proc.process(loop_file=False)
            update_upload_job(job_id, "done", None)
            print(f"[upload] job={job_id} ingest finished OK")
        except Exception as e:
            update_upload_job(job_id, "error", repr(e))
            import traceback

            traceback.print_exc()

    asyncio.create_task(_go()).add_done_callback(_log_camera_task_done)


# ── App setup ──────────────────────────────────────────────────────────────────

app = FastAPI(title="TrafficWatch API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── WebSocket manager ──────────────────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self._clients: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._clients.add(ws)
        print(f"[WS] Client connected  total={len(self._clients)}")

    def disconnect(self, ws: WebSocket):
        self._clients.discard(ws)
        print(f"[WS] Client disconnected  total={len(self._clients)}")

    async def broadcast(self, message: str):
        dead: Set[WebSocket] = set()
        for ws in list(self._clients):
            try:
                await ws.send_text(message)
            except Exception as e:
                print(f"[WS] send failed ({type(e).__name__}): {e}")
                dead.add(ws)
        self._clients -= dead


manager = ConnectionManager()
processors: dict[str, CameraProcessor] = {}


# ── Lifecycle ──────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    init_db()
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    for cam in CAMERAS:
        proc = CameraProcessor(cam, broadcast_fn=manager.broadcast)
        processors[cam["id"]] = proc
        if cam.get("type") == "snapshot_url":
            t = asyncio.create_task(proc.process_snapshot_url())
        else:
            t = asyncio.create_task(proc.process())
        t.add_done_callback(_log_camera_task_done)
    print(f"[TrafficWatch] Started  cameras={[c['id'] for c in CAMERAS]}")


@app.on_event("shutdown")
async def shutdown():
    for proc in processors.values():
        proc.stop()


# ── WebSocket endpoint ─────────────────────────────────────────────────────────

@app.websocket("/api/ws")
async def ws_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            # keep connection alive; client may send pings
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(ws)


# ── REST API ───────────────────────────────────────────────────────────────────

@app.get("/api/cameras")
def list_cameras():
    return [
        {
            "id":     cam["id"],
            "name":   cam["name"],
            "type":   cam["type"],
            "active": processors.get(cam["id"]) and processors[cam["id"]].running,
        }
        for cam in CAMERAS
    ]


@app.get("/api/vehicles")
def list_vehicles(limit: int = 50):
    return get_recent_vehicles(limit)


@app.get("/api/incidents")
def list_incidents(limit: int = 20):
    return get_recent_incidents(limit)


@app.patch("/api/incidents/{incident_id}/resolve")
def resolve(incident_id: int):
    resolve_incident(incident_id)
    return {"ok": True}


@app.get("/api/stats/{camera_id}")
def camera_stats(camera_id: str, hours: int = 24):
    hourly  = get_hourly_counts(camera_id, hours)
    totals  = get_total_counts(camera_id)
    session = dict(processors[camera_id].session_counts) if camera_id in processors else {}
    return {"hourly": hourly, "totals": totals, "session": session}


@app.get("/api/counts")
def live_counts():
    """Real-time session vehicle counts for all cameras."""
    return {
        cam_id: dict(proc.session_counts)
        for cam_id, proc in processors.items()
    }


# ── Natural language search ────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    unique_plates_only: bool = False


@app.post("/api/search")
async def search(req: SearchRequest):
    if not req.query.strip():
        raise HTTPException(400, "query must not be empty")
    result = await nl_search(req.query, unique_plates_only=req.unique_plates_only)
    return result


# ── Upload MP4 → background ingest → vehicles / incidents (Search / NL over last 24h) ─

@app.post("/api/uploads")
async def upload_video(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(400, "Missing filename")
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in _ALLOWED_VIDEO_EXT:
        raise HTTPException(
            400,
            f"Unsupported format {ext!r}. Allowed: {', '.join(sorted(_ALLOWED_VIDEO_EXT))}",
        )
    job_id = str(uuid.uuid4())
    camera_id = f"upload-{job_id}"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    stored_path = os.path.join(UPLOAD_DIR, f"{job_id}{ext}")
    total = 0
    try:
        with open(stored_path, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        413,
                        f"File too large (max {MAX_UPLOAD_BYTES // (1024 * 1024)} MB)",
                    )
                out.write(chunk)
    except HTTPException:
        if os.path.isfile(stored_path):
            try:
                os.unlink(stored_path)
            except OSError:
                pass
        raise
    abs_path = os.path.abspath(stored_path)
    create_upload_job(job_id, file.filename, abs_path, camera_id)
    display_name = f"Upload: {file.filename}"
    _schedule_upload_ingest(job_id, camera_id, abs_path, display_name)
    return {
        "job_id": job_id,
        "camera_id": camera_id,
        "status": "pending",
        "detail": "Processing in the background. Poll GET /api/uploads/{job_id} for status.",
    }


@app.get("/api/uploads")
def uploads_list(limit: int = 50):
    return list_upload_jobs(min(limit, 200))


@app.get("/api/uploads/{job_id}")
def uploads_get(job_id: str):
    row = get_upload_job(job_id)
    if not row:
        raise HTTPException(404, "Unknown job_id")
    return row


# ── Serve snapshot images ──────────────────────────────────────────────────────

app.mount("/snapshots", StaticFiles(directory=SNAPSHOT_DIR), name="snapshots")


# ── Dev entry point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)

"""
Core detection engine.

Responsibilities:
 - Open RTSP / local-file video sources with OpenCV
 - Run YOLOv8 vehicle detection on every Nth frame
 - Track vehicles with a centroid tracker to spot stopped vehicles
 - Run EasyOCR on vehicle crops for license plate text
 - Fire incidents (stopped vehicle, wrong-way) with cooldown
 - Broadcast annotated frames + metadata over WebSocket
"""
import asyncio
import base64
import json
import os
import time
import traceback
from collections import defaultdict, deque
from datetime import datetime
from urllib.request import urlopen, Request

import cv2
import numpy as np

from config import (
    INCIDENT_COOLDOWN_SECS,
    OCR_EVERY_N_FRAMES,
    PLATE_CONFIDENCE,
    PROCESS_EVERY_N_FRAMES,
    SNAPSHOT_DIR,
    STOPPED_PIXEL_DELTA,
    STOPPED_VEHICLE_SECONDS,
    VEHICLE_CLASSES,
    VEHICLE_CONFIDENCE,
)
from database import log_incident, log_vehicle

# ── Lazy model loading ─────────────────────────────────────────────────────────

_yolo = None
_ocr = None


def get_yolo():
    global _yolo
    if _yolo is None:
        from ultralytics import YOLO
        _yolo = YOLO("yolov8n.pt")  # nano – fast inference, fine for traffic scenes
    return _yolo


def get_ocr():
    global _ocr
    if _ocr is None:
        import easyocr
        # 'en' covers Nigerian/Kenyan/Ghanaian plates (Latin script)
        _ocr = easyocr.Reader(["en"], gpu=False, verbose=False)
    return _ocr


# YOLO / EasyOCR are synchronous and must not block the asyncio loop (or WS + HTTP stall).
# Serialize inference: shared models are not safe for concurrent multi-threaded predict.
_yolo_infer_lock = asyncio.Lock()
_ocr_infer_lock = asyncio.Lock()


def _predict_vehicles(model, small: np.ndarray):
    return model(
        small,
        verbose=False,
        conf=VEHICLE_CONFIDENCE,
        classes=list(VEHICLE_CLASSES.keys()),
    )


# ── Centroid Tracker ───────────────────────────────────────────────────────────

class CentroidTracker:
    """
    Matches detection centroids frame-to-frame by nearest distance.
    Maintains position history per object to detect stopped vehicles.
    """

    def __init__(self, max_disappeared: int = 40):
        self.next_id: int = 0
        self.objects: dict[int, tuple] = {}      # id -> (cx, cy)
        self.disappeared: dict[int, int] = defaultdict(int)
        self.history: dict[int, deque] = {}      # id -> deque of (cx,cy)
        self.first_seen: dict[int, float] = {}   # id -> epoch
        self.max_disappeared = max_disappeared

    def _register(self, centroid: tuple):
        self.objects[self.next_id] = centroid
        self.history[self.next_id] = deque(maxlen=60)
        self.history[self.next_id].append(centroid)
        self.first_seen[self.next_id] = time.time()
        self.next_id += 1

    def _deregister(self, oid: int):
        self.objects.pop(oid, None)
        self.disappeared.pop(oid, None)
        self.history.pop(oid, None)
        self.first_seen.pop(oid, None)

    def update(self, centroids: list[tuple]) -> dict[int, tuple]:
        if not centroids:
            for oid in list(self.disappeared):
                self.disappeared[oid] += 1
                if self.disappeared[oid] > self.max_disappeared:
                    self._deregister(oid)
            return self.objects

        if not self.objects:
            for c in centroids:
                self._register(c)
            return self.objects

        obj_ids = list(self.objects.keys())
        obj_cents = np.array(list(self.objects.values()), dtype=float)
        new_cents = np.array(centroids, dtype=float)

        # Distance matrix
        D = np.linalg.norm(obj_cents[:, None] - new_cents[None, :], axis=2)
        rows = D.min(axis=1).argsort()
        cols = D.argmin(axis=1)[rows]

        used_rows, used_cols = set(), set()
        for r, c in zip(rows, cols):
            if r in used_rows or c in used_cols:
                continue
            oid = obj_ids[r]
            self.objects[oid] = centroids[c]
            self.history[oid].append(centroids[c])
            self.disappeared[oid] = 0
            used_rows.add(r)
            used_cols.add(c)

        for r in range(len(obj_ids)):
            if r not in used_rows:
                oid = obj_ids[r]
                self.disappeared[oid] += 1
                if self.disappeared[oid] > self.max_disappeared:
                    self._deregister(oid)

        for ci, c in enumerate(centroids):
            if ci not in used_cols:
                self._register(c)

        return self.objects

    def is_stopped(self, oid: int) -> bool:
        """Return True if the object has barely moved over its recent history."""
        hist = self.history.get(oid)
        if not hist or len(hist) < 20:
            return False
        pts = np.array(list(hist)[-20:], dtype=float)
        deltas = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        age = time.time() - self.first_seen.get(oid, time.time())
        return bool(np.all(deltas < STOPPED_PIXEL_DELTA) and age > STOPPED_VEHICLE_SECONDS)


# ── Utilities ──────────────────────────────────────────────────────────────────

def extract_plate(frame: np.ndarray, bbox: tuple) -> tuple[str | None, float]:
    """
    Crop the vehicle region and run EasyOCR.
    Returns (plate_text, confidence) or (None, 0.0).
    Tuned for African plate styles: white background, varied fonts.
    """
    x1, y1, x2, y2 = bbox
    h, w = frame.shape[:2]
    # Expand crop slightly for context
    pad = 8
    x1, y1 = max(0, x1 - pad), max(0, y1 - pad)
    x2, y2 = min(w, x2 + pad), min(h, y2 + pad)
    crop = frame[y1:y2, x1:x2]
    if crop.size == 0:
        return None, 0.0

    # Pre-process: upscale small crops, increase contrast
    ch, cw = crop.shape[:2]
    if cw < 100 or ch < 30:
        scale = max(100 / cw, 30 / ch)
        crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    results = get_ocr().readtext(
        crop,
        allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789- ",
        paragraph=False,
    )

    best_text, best_conf = None, 0.0
    for (_, text, conf) in results:
        text = text.strip().upper().replace(" ", "")
        # Valid plate: 4–10 alphanumeric chars
        if 4 <= len(text) <= 10 and conf > best_conf:
            best_text = text
            best_conf = conf

    return (best_text, best_conf) if best_conf >= PLATE_CONFIDENCE else (None, 0.0)


def save_snapshot(frame: np.ndarray, camera_id: str, prefix: str = "incident") -> str:
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    fname = f"{prefix}_{camera_id}_{int(time.time())}.jpg"
    path = os.path.join(SNAPSHOT_DIR, fname)
    cv2.imwrite(path, frame)
    return path


def frame_to_b64(frame: np.ndarray, quality: int = 55) -> str:
    _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return base64.b64encode(buf).decode("utf-8")


# ── Camera Processor ───────────────────────────────────────────────────────────

COLORS = {
    "car":        (0, 220, 80),
    "motorcycle": (255, 160, 0),
    "bus":        (0, 140, 255),
    "truck":      (220, 0, 220),
}


class CameraProcessor:
    """
    One instance per camera.  Runs as an asyncio Task via `process()`.
    Broadcasts JSON messages over the shared WebSocket manager.
    """

    def __init__(self, camera_config: dict, broadcast_fn=None):
        self.cfg = camera_config
        self.broadcast = broadcast_fn          # coroutine: async def broadcast(msg: str)
        self.tracker = CentroidTracker()
        self.running = False

        # Count each tracked object once per run (not every frame)
        self.session_counts: dict[str, int] = defaultdict(int)
        self._counted_track_ids: set[int] = set()

        self._frame_n = 0                      # raw frame counter
        self._proc_n = 0                       # processed-frame counter
        self._incident_ts: dict[str, float] = {}   # incident_type -> last epoch

        # Cached detection overlay for smooth inter-frame rendering
        self._cached_detections: list[dict] = []
        self._cached_in_frame_counts: dict[str, int] = {}

    # ── Main loop ─────────────────────────────────────────────────────────────

    async def _broadcast_frame(self, display: np.ndarray, in_frame_counts: dict):
        """Encode a display frame and broadcast it over WebSocket."""
        stream = cv2.resize(display, (640, 360))
        b64 = frame_to_b64(stream, quality=50)
        unique_counts = {k: int(v) for k, v in self.session_counts.items()}
        in_frame_ints = {k: int(v) for k, v in in_frame_counts.items()}
        msg = {
            "type":            "frame",
            "camera_id":       self.cfg["id"],
            "camera_name":     self.cfg["name"],
            "image":           b64,
            "counts":          unique_counts,
            "unique_counts":   unique_counts,
            "in_frame_counts": in_frame_ints,
            "timestamp":       datetime.utcnow().isoformat(timespec="seconds"),
        }
        return json.dumps(msg, default=str)

    async def process(self, *, loop_file: bool = True):
        """
        loop_file: For type=file, rewind to start when EOF (live demo tiles).
                   Set False for one-shot upload ingest (write events then exit).
        """
        self.running = True
        source = self.cfg["source"]
        cap = cv2.VideoCapture(source)

        if not cap.isOpened():
            print(f"[{self.cfg['id']}] WARNING Cannot open: {source}")
            self.running = False
            return

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        print(f"[{self.cfg['id']}] OK Opened  fps={fps:.1f}  source={source}")

        model = await asyncio.to_thread(get_yolo)
        _sent_first = False

        while self.running:
            try:
                ret, frame = cap.read()
                if not ret:
                    if self.cfg.get("type") == "file":
                        if loop_file:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            self.tracker = CentroidTracker()
                            self.session_counts = defaultdict(int)
                            self._counted_track_ids.clear()
                            await asyncio.sleep(0.05)
                            continue
                        break
                    break

                self._frame_n += 1
                if self._frame_n % PROCESS_EVERY_N_FRAMES != 0:
                    await asyncio.sleep(0)
                    continue

                self._proc_n += 1
                display, in_frame_counts = await self._run_frame(model, frame)

                if self.broadcast and display is not None:
                    payload = await self._broadcast_frame(display, in_frame_counts)
                    await self.broadcast(payload)
                    if not _sent_first:
                        _sent_first = True
                        print(
                            f"[{self.cfg['id']}] OK First frame pushed to WS "
                            f"(json ~{len(payload) // 1024} KiB)"
                        )

                await asyncio.sleep(0)
            except Exception:
                print(f"[{self.cfg['id']}] ERROR in camera loop:")
                traceback.print_exc()
                break

        cap.release()
        self.running = False
        print(f"[{self.cfg['id']}] Stopped.")

    async def process_snapshot_url(self):
        """
        For type=snapshot_url cameras: periodically fetch a JPEG from a URL,
        run detection, and broadcast.  Prefetches the next snapshot while
        processing the current one to minimise dead time.
        """
        self.running = True
        url = self.cfg["source"]
        refresh = self.cfg.get("refresh_secs", 1)
        cam_id = self.cfg["id"]

        print(f"[{cam_id}] OK Snapshot-URL camera  refresh={refresh}s  url={url[:80]}...")

        model = await asyncio.to_thread(get_yolo)
        _sent_first = False

        def _fetch():
            r = Request(url, headers={"User-Agent": "TrafficWatch/1.0"})
            return urlopen(r, timeout=30).read()

        # Kick off the first fetch immediately
        pending_fetch = asyncio.ensure_future(asyncio.to_thread(_fetch))

        while self.running:
            try:
                resp = await pending_fetch

                # Start fetching the NEXT snapshot right away (overlaps with
                # detection + broadcast of the current one).
                pending_fetch = asyncio.ensure_future(asyncio.to_thread(_fetch))

                arr = np.frombuffer(resp, dtype=np.uint8)
                frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)

                if frame is None:
                    print(f"[{cam_id}] WARNING Could not decode snapshot, retrying...")
                    await asyncio.sleep(refresh)
                    continue

                self._frame_n += 1
                self._proc_n += 1
                display, in_frame_counts = await self._run_frame(model, frame)

                if self.broadcast and display is not None:
                    payload = await self._broadcast_frame(display, in_frame_counts)
                    await self.broadcast(payload)
                    if not _sent_first:
                        _sent_first = True
                        print(
                            f"[{cam_id}] OK First snapshot pushed to WS "
                            f"(json ~{len(payload) // 1024} KiB)"
                        )

            except Exception:
                print(f"[{cam_id}] ERROR fetching snapshot:")
                traceback.print_exc()
                await asyncio.sleep(refresh)
                pending_fetch = asyncio.ensure_future(asyncio.to_thread(_fetch))

        self.running = False
        print(f"[{cam_id}] Stopped.")

    async def _run_frame(self, model, frame: np.ndarray) -> tuple[np.ndarray, dict[str, int]]:
        """Detect → track → OCR → incident check → annotate; return (frame, in_frame_counts)."""
        h, w = frame.shape[:2]
        scale = min(1.0, 640.0 / max(h, w))
        small = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale < 1 else frame.copy()

        async with _yolo_infer_lock:
            results = await asyncio.to_thread(_predict_vehicles, model, small)

        detections: list[dict] = []
        centroids: list[tuple] = []

        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                conf   = float(box.conf[0])
                x1, y1, x2, y2 = [int(v / scale) for v in box.xyxy[0].tolist()]
                vtype  = VEHICLE_CLASSES.get(cls_id, "unknown")
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                detections.append({"bbox": (x1, y1, x2, y2), "type": vtype, "conf": conf, "centroid": (cx, cy)})
                centroids.append((cx, cy))

        # Update tracker
        tracked = self.tracker.update(centroids)

        # Count each tracked object once (nearest detection centroid -> vehicle type).
        if detections and tracked:
            used_det_idx: set[int] = set()
            for oid, tcent in tracked.items():
                best_i = -1
                best_d = 1e12
                tx, ty = tcent
                for i, det in enumerate(detections):
                    if i in used_det_idx:
                        continue
                    dx = det["centroid"][0] - tx
                    dy = det["centroid"][1] - ty
                    dist2 = dx * dx + dy * dy
                    if dist2 < best_d:
                        best_d = dist2
                        best_i = i
                if best_i >= 0:
                    used_det_idx.add(best_i)
                    if oid not in self._counted_track_ids:
                        self._counted_track_ids.add(oid)
                        self.session_counts[detections[best_i]["type"]] += 1

        # Stopped-vehicle incident check
        for oid in list(self.tracker.objects.keys()):
            if self.tracker.is_stopped(oid):
                self._fire_incident(
                    "stopped_vehicle",
                    frame,
                    f"Stopped/broken-down vehicle detected on {self.cfg['name']}",
                )

        # OCR (throttled – expensive)
        run_ocr = (self._proc_n % OCR_EVERY_N_FRAMES == 0)
        for det in detections:
            plate_text, plate_conf = None, 0.0
            if run_ocr:
                async with _ocr_infer_lock:
                    plate_text, plate_conf = await asyncio.to_thread(
                        extract_plate, frame, det["bbox"]
                    )

            # Log to DB every 3rd processed frame to avoid huge tables
            if self._proc_n % 3 == 0:
                log_vehicle(
                    self.cfg["id"],
                    det["type"],
                    float(det["conf"]),
                    plate_text,
                    plate_conf if plate_text else None,
                )

        # Count vehicles currently visible in this frame (per type).
        in_frame_counts: dict[str, int] = defaultdict(int)
        for det in detections:
            in_frame_counts[det["type"]] += 1

        # Cache detections for smooth inter-frame rendering
        self._cached_detections = detections

        # Annotate frame
        display = frame.copy()
        for det in detections:
            x1, y1, x2, y2 = det["bbox"]
            color = COLORS.get(det["type"], (200, 200, 200))
            cv2.rectangle(display, (x1, y1), (x2, y2), color, 2)
            label = f"{det['type']} {det['conf']:.0%}"
            cv2.putText(display, label, (x1, max(y1 - 6, 10)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)

        # HUD overlay
        y_off = 20
        for vtype, cnt in self.session_counts.items():
            cv2.putText(display, f"{vtype}: {cnt}", (10, y_off),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            y_off += 18

        return display, dict(in_frame_counts)

    # ── Incident helper ────────────────────────────────────────────────────────

    def _fire_incident(self, incident_type: str, frame: np.ndarray, description: str):
        now = time.time()
        if now - self._incident_ts.get(incident_type, 0) < INCIDENT_COOLDOWN_SECS:
            return
        self._incident_ts[incident_type] = now

        snapshot_path = save_snapshot(frame, self.cfg["id"], incident_type)
        log_incident(self.cfg["id"], incident_type, description, snapshot_path)

        if self.broadcast:
            asyncio.create_task(self.broadcast(json.dumps(
                {
                    "type":          "incident",
                    "camera_id":     self.cfg["id"],
                    "camera_name":   self.cfg["name"],
                    "incident_type": incident_type,
                    "description":   description,
                    "snapshot_path": snapshot_path,
                    "timestamp":     datetime.utcnow().isoformat(timespec="seconds"),
                },
                default=str,
            )))

    def stop(self):
        self.running = False










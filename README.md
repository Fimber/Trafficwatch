# TrafficWatch

**TrafficWatch** is a locally hosted traffic monitoring system built for real-world road conditions—unstructured traffic, varied lighting, and affordable IP cameras common across African cities. It combines computer vision (YOLOv8), license plate OCR (EasyOCR), incident detection, and a React dashboard with live WebSocket feeds and natural-language search over your own data.

All processing and storage stay on your machine. Video never leaves your network unless you choose to send a search query to Anthropic’s API.

---

## Table of contents

- [Overview](#overview)
- [Features](#features)
- [How it works](#how-it-works)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Requirements](#requirements)
- [Installation](#installation)
- [Running the app](#running-the-app)
- [Demo mode](#demo-mode)
- [Camera sources](#camera-sources)
- [Video upload](#video-upload)
- [Dashboard UI](#dashboard-ui)
- [Natural language search](#natural-language-search)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [WebSocket protocol](#websocket-protocol)
- [Database](#database)
- [Performance tuning](#performance-tuning)
- [Tips for African road conditions](#tips-for-african-road-conditions)
- [Troubleshooting](#troubleshooting)
- [Security and privacy](#security-and-privacy)
- [License](#license)

---

## Overview

TrafficWatch ingests video from local files, RTSP streams, or periodic JPEG snapshot URLs. For each camera it:

1. Detects vehicles (cars, motorcycles/okadas, buses, trucks) with **YOLOv8**.
2. Tracks objects with a **centroid tracker** to count unique vehicles per session and detect **stopped vehicles**.
3. Runs **EasyOCR** on vehicle crops to read license plates (Latin-script formats used in Nigeria, Kenya, Ghana, and similar regions).
4. Logs detections and incidents to **SQLite** and pushes annotated frames to the browser over **WebSockets**.
5. Lets operators ask **plain-English questions**; **Claude** turns them into safe `SELECT` queries against the local database.

The stack is deliberately simple: no cloud GPU, no ORM, no Kubernetes—suitable for a laptop, edge PC, or small NVR at a junction.

---

## Features

| Area | What you get |
|------|----------------|
| **Vehicle detection** | YOLOv8-nano on COCO vehicle classes; bounding boxes and confidence on the live feed |
| **License plate OCR** | EasyOCR with alphanumeric allowlist; results stored with confidence scores |
| **Incident detection** | Stopped/broken-down vehicles after configurable dwell time; snapshot saved per incident |
| **Live dashboard** | Multi-camera grid, session counts, in-frame counts, hourly bar charts (Recharts) |
| **Alerts** | Real-time incident feed via WebSocket; resolve incidents in the UI |
| **Video upload** | Upload `.mp4` / `.webm` / `.mov` / `.mkv` (up to 500 MB); background ingest into the same DB schema |
| **NL search** | Ask questions in English; Claude generates read-only SQL; optional unique-plates mode |
| **Demo mode** | Works with local video files and public snapshot URLs—no physical camera required |
| **Extensible incidents** | Schema supports `wrong_way` and `red_light`; logic can be extended in `detector.py` |

---

## How it works

```mermaid
flowchart LR
  subgraph sources [Video sources]
    MP4[Local MP4]
    RTSP[RTSP camera]
    URL[JPEG snapshot URL]
  end

  subgraph backend [Python backend]
    CP[CameraProcessor]
    YOLO[YOLOv8]
    OCR[EasyOCR]
    TRK[Centroid tracker]
    DB[(SQLite)]
    API[FastAPI REST]
    WS[WebSocket /api/ws]
  end

  subgraph frontend [React frontend]
    DASH[Dashboard]
    ALERT[Alerts]
    UP[Upload]
    SRCH[Search]
  end

  MP4 --> CP
  RTSP --> CP
  URL --> CP
  CP --> YOLO --> TRK
  TRK --> OCR
  CP --> DB
  CP --> WS
  API --> DB
  SRCH -->|Anthropic API| Claude[Claude Sonnet]
  Claude --> DB
  WS --> DASH
  WS --> ALERT
  API --> UP
  API --> SRCH
```

**Per-frame pipeline** (on every *N*th frame, see `PROCESS_EVERY_N_FRAMES`):

1. Resize frame for inference (max dimension 640 px).
2. Run YOLO; map class IDs to `car`, `motorcycle`, `bus`, `truck`.
3. Update centroid tracker; increment session counts once per tracked object.
4. If an object has been nearly stationary long enough → fire `stopped_vehicle` incident (with cooldown).
5. Every *M*th processed frame → OCR on vehicle crops → `log_vehicle` to SQLite.
6. Annotate frame and broadcast JPEG (base64) + counts over WebSocket.

Heavy inference runs in thread pools with asyncio locks so the event loop stays responsive for HTTP and WebSocket clients.

---

## Tech stack

| Layer | Technologies |
|-------|----------------|
| **Backend** | Python 3.11+, FastAPI, Uvicorn, OpenCV, Ultralytics (YOLOv8), EasyOCR, NumPy, Anthropic SDK |
| **Frontend** | React 18, Vite 5, Tailwind CSS 3, Recharts, Lucide icons |
| **Data** | SQLite (WAL mode), static snapshot files on disk |
| **Models** | `yolov8n.pt` (downloaded automatically on first run), EasyOCR English reader |

---

## Project structure

```
trafficwatch/
├── README.md                 # This file
├── requirements.txt          # Python dependencies
├── demo/
│   ├── download_samples.py   # Optional Pexels sample downloader
│   ├── sample1.mp4           # Demo video (you provide or download)
│   └── sample2.mp4
├── backend/
│   ├── main.py               # FastAPI app, WebSocket manager, upload API
│   ├── detector.py           # YOLO, tracking, OCR, incidents, broadcast
│   ├── database.py           # SQLite schema and helpers
│   ├── search.py             # Claude NL → SQL → results
│   ├── config.py             # Cameras, thresholds, paths
│   ├── .env                  # ANTHROPIC_API_KEY (gitignored)
│   ├── yolov8n.pt            # YOLO weights (auto-fetched)
│   ├── trafficwatch.db       # SQLite database (created at runtime)
│   ├── snapshots/            # Incident JPEGs
│   └── uploads/              # User-uploaded videos
└── frontend/
    ├── package.json
    ├── vite.config.js        # Dev proxy to backend :8000
    └── src/
        ├── App.jsx           # Shell, WebSocket, tab routing
        ├── Dashboard.jsx     # Live cameras + hourly chart
        ├── Alerts.jsx        # Incident feed + resolve
        ├── Upload.jsx        # MP4 upload + job status
        └── Search.jsx        # Natural-language search UI
```

---

## Requirements

- **Python** 3.11 or newer
- **Node.js** 18 or newer (for the frontend dev server)
- **Anthropic API key** — used only for the **Search** tab (not per video frame)
- **Disk space** — YOLO + EasyOCR models; SQLite and snapshots grow with runtime
- **Optional:** NVIDIA GPU (current config uses CPU for EasyOCR: `gpu=False`)

---

## Installation

### 1. Clone or open the project

```bash
cd trafficwatch
```

### 2. Backend virtual environment

**Linux / macOS:**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r ../requirements.txt
```

**Windows (PowerShell):**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r ..\requirements.txt
```

First backend start downloads YOLOv8-nano weights and initializes EasyOCR (can take a few minutes).

### 3. Anthropic API key (Search tab only)

Create `backend/.env`:

```env
ANTHROPIC_API_KEY=sk-ant-your-key-here
```

Or set the environment variable before starting the server:

```bash
# Linux / macOS
export ANTHROPIC_API_KEY="sk-ant-..."

# Windows PowerShell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

### 4. Frontend dependencies

```bash
cd ../frontend
npm install
```

---

## Running the app

Start **both** services. The UI expects the API on port **8000** and the Vite dev server on **5173**.

**Terminal 1 — backend** (from `backend/` with venv active):

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 — frontend** (from `frontend/`):

```bash
npm run dev
```

Open **[http://localhost:5173](http://localhost:5173)**.

Vite proxies `/api` and `/snapshots` to `http://127.0.0.1:8000`, including WebSocket upgrades for `/api/ws`.

**Production-style frontend build:**

```bash
cd frontend
npm run build
npm run preview
```

Serve the built assets behind a reverse proxy that also forwards `/api` and `/snapshots` to the backend.

---

## Demo mode

TrafficWatch runs without hardware cameras if you configure **file** or **snapshot_url** sources in `backend/config.py`.

### Demo videos

Point `cam1` (and optionally `cam2`) at local `.mp4` files:

```python
{
    "id": "cam1",
    "name": "Junction A – Demo",
    "source": "../demo/sample1.mp4",   # relative to backend/ or use absolute path
    "type": "file",
},
```

**Automatic download** (optional):

```bash
python demo/download_samples.py
```

This fetches two short Creative Commons clips from Pexels into `demo/sample1.mp4` and `demo/sample2.mp4`. If downloads fail, copy any traffic footage to those paths manually.

File cameras **loop** by default so the dashboard always has a live-looking feed.

### Snapshot URL cameras

For HTTP JPEG endpoints (e.g. public gate cameras), use `type: "snapshot_url"`:

```python
{
    "id": "cam2",
    "name": "Gate Camera (Live)",
    "source": "https://example.com/camera/snapshot.jpg",
    "type": "snapshot_url",
    "refresh_secs": 1,
},
```

The processor prefetches the next image while detecting on the current one to reduce idle time.

---

## Camera sources

Edit the `CAMERAS` list in `backend/config.py`. Supported `type` values:

| Type | `source` | Behavior |
|------|----------|----------|
| `file` | Path to `.mp4` (or any OpenCV-readable file) | Loops video; used for demos and uploads |
| `rtsp` | `rtsp://user:pass@ip:554/stream1` | Live stream via OpenCV `VideoCapture` |
| `snapshot_url` | HTTP(S) URL returning a JPEG | Poll every `refresh_secs` (default 1) |

**RTSP example:**

```python
{
    "id": "cam3",
    "name": "Main Road – Ikeja",
    "source": "rtsp://admin:password@192.168.1.100:554/stream1",
    "type": "rtsp",
},
```

**Formats often compatible with OpenCV:**

- `rtsp://user:pass@ip:554/stream1` — Dahua, Hikvision, many NVRs
- `rtsp://ip/live/ch00_1` — generic IP cameras
- HTTP MJPEG URLs where `VideoCapture` can open them

Restart the backend after changing `CAMERAS`. New cameras appear on the dashboard automatically.

---

## Video upload

The **Upload** tab accepts traffic footage for offline analysis:

- **Formats:** `.mp4`, `.webm`, `.mov`, `.mkv`
- **Max size:** 500 MB
- **Flow:** `POST /api/uploads` → file saved under `backend/uploads/` → background `CameraProcessor` runs once (`loop_file=False`) → rows in `vehicles` and `incidents` with `camera_id` like `upload-<uuid>`

Poll job status:

```http
GET /api/uploads/{job_id}
```

When status is `done`, use the **Search** tab with queries such as *“vehicles from uploaded footage in the last 24 hours”*.

---

## Dashboard UI

| Tab | Purpose |
|-----|---------|
| **Dashboard** | Live camera tiles (base64 JPEG stream), per-type session counts, in-frame counts, 24-hour bar chart per camera |
| **Alerts** | Incidents from WebSocket + historical list from API; mark resolved |
| **Upload** | Drag-and-drop video ingest and job list |
| **Search** | Natural-language queries over SQLite; shows SQL and results table |

Connection status (**Live** / **Reconnecting**) reflects the WebSocket to `/api/ws`. Incident badge in the header links to Alerts.

---

## Natural language search

Powered by **Claude** (`claude-sonnet-4-20250514` in `search.py`):

1. User enters plain English (e.g. *“trucks on cam2 after 6pm today”*).
2. Claude returns JSON: `{ "sql": "SELECT ...", "explanation": "..." }`.
3. Backend executes **SELECT-only** queries (max 100 rows unless the model adds a higher `LIMIT`).
4. Results render in a table; optional **unique plates only** mode hints Claude to use `DISTINCT plate_text`.

**Requires** `ANTHROPIC_API_KEY`. If unset, Search returns a clear error without affecting detection.

**Example queries** (also shown in the UI):

- List license numbers detected in the last 24 hours
- Show me all trucks that passed camera 2 after 6pm
- Vehicles from uploaded footage in the last 24 hours
- Any incidents on camera 1 today?
- Show stopped vehicle incidents from the last 24 hours

**Limitation:** There is no vehicle colour in the schema; colour questions are explained in the response instead of queried.

---

## Configuration

All tunables live in `backend/config.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `VEHICLE_CONFIDENCE` | `0.35` | YOLO confidence threshold; lower = more detections (noisier in low light) |
| `PLATE_CONFIDENCE` | `0.20` | Minimum OCR confidence to accept a plate string |
| `STOPPED_VEHICLE_SECONDS` | `10` | How long an object must be tracked before a stopped-vehicle incident |
| `STOPPED_PIXEL_DELTA` | `15` | Max centroid movement (pixels) per step to count as “not moving” |
| `INCIDENT_COOLDOWN_SECS` | `30` | Minimum gap between same incident type per camera |
| `PROCESS_EVERY_N_FRAMES` | `2` | Run detection on 1-in-N frames (CPU vs accuracy) |
| `OCR_EVERY_N_FRAMES` | `3` | Run plate OCR every Nth **processed** frame |
| `SEND_EVERY_N_FRAMES` | `2` | Reserved for stream pacing (detection uses processed frames) |
| `VEHICLE_CLASSES` | COCO 2,3,5,7 | Maps to car, motorcycle, bus, truck |

**Storage paths** (relative to `backend/` when the server runs from that directory):

- `DB_PATH` → `trafficwatch.db`
- `SNAPSHOT_DIR` → `snapshots/`
- `UPLOAD_DIR` → `uploads/`

---

## API reference

Base URL: `http://localhost:8000` (or via Vite proxy at `/api` on port 5173).

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/cameras` | GET | List configured cameras and whether each processor is running |
| `/api/vehicles?limit=50` | GET | Recent vehicle detections |
| `/api/incidents?limit=20` | GET | Recent incidents |
| `/api/incidents/{id}/resolve` | PATCH | Mark incident resolved |
| `/api/stats/{camera_id}?hours=24` | GET | Hourly counts, DB totals, live session counts |
| `/api/counts` | GET | Live session vehicle counts for all cameras |
| `/api/search` | POST | NL search body: `{ "query": "...", "unique_plates_only": false }` |
| `/api/uploads` | POST | Multipart video upload; returns `job_id`, `camera_id`, `status` |
| `/api/uploads` | GET | List upload jobs (`?limit=50`) |
| `/api/uploads/{job_id}` | GET | Single job status: `pending` \| `processing` \| `done` \| `error` |
| `/api/ws` | WebSocket | Live `frame` and `incident` JSON messages |
| `/snapshots/{filename}` | GET | Static incident images |

**Search request example:**

```json
POST /api/search
{
  "query": "motorcycles detected this morning on cam1",
  "unique_plates_only": false
}
```

**Search response shape:**

```json
{
  "query": "...",
  "explanation": "...",
  "sql": "SELECT ...",
  "results": [ { "id": 1, "vehicle_type": "motorcycle", ... } ],
  "count": 42
}
```

---

## WebSocket protocol

Connect to `ws://localhost:8000/api/ws` (or `ws://localhost:5173/api/ws` through Vite).

**`frame`** — annotated camera feed:

```json
{
  "type": "frame",
  "camera_id": "cam1",
  "camera_name": "Junction A – Demo",
  "image": "<base64 JPEG>",
  "counts": { "car": 12, "motorcycle": 3 },
  "unique_counts": { "car": 12, "motorcycle": 3 },
  "in_frame_counts": { "car": 2, "motorcycle": 1 },
  "timestamp": "2026-05-17T14:32:00"
}
```

**`incident`** — real-time alert:

```json
{
  "type": "incident",
  "camera_id": "cam1",
  "camera_name": "Junction A – Demo",
  "incident_type": "stopped_vehicle",
  "description": "Stopped/broken-down vehicle detected on ...",
  "snapshot_path": "snapshots/stopped_vehicle_cam1_1234567890.jpg",
  "timestamp": "2026-05-17T14:32:00"
}
```

---

## Database

SQLite file: `backend/trafficwatch.db` (created on startup via `init_db()`).

### Tables

**`vehicles`** — detection log (sampled every 3rd processed frame to limit growth)

| Column | Type | Notes |
|--------|------|--------|
| `camera_id` | TEXT | e.g. `cam1`, `upload-<uuid>` |
| `timestamp` | TEXT | ISO-8601 UTC |
| `vehicle_type` | TEXT | car, motorcycle, bus, truck |
| `confidence` | REAL | YOLO score |
| `plate_text` | TEXT | nullable |
| `plate_confidence` | REAL | nullable |

**`incidents`**

| Column | Type | Notes |
|--------|------|--------|
| `incident_type` | TEXT | `stopped_vehicle`, extensible |
| `description` | TEXT | Human-readable |
| `snapshot_path` | TEXT | Relative path under `snapshots/` |
| `resolved` | INTEGER | 0 = open, 1 = resolved |

**`upload_jobs`** — tracks background ingest jobs

**`traffic_stats`** — reserved for future hourly rollups

Indexes exist on `(camera_id, timestamp)` for vehicles and incidents.

**Reset data:** stop the backend, delete `trafficwatch.db`, restart (schema recreated). Snapshots in `snapshots/` are not auto-deleted.

---

## Performance tuning

| Goal | Suggestion |
|------|------------|
| Lower CPU | Increase `PROCESS_EVERY_N_FRAMES` (e.g. 5–8) and `OCR_EVERY_N_FRAMES` (e.g. 10) |
| Smoother UI | Decrease `PROCESS_EVERY_N_FRAMES` on capable hardware |
| Fewer DB rows | Detection already logs every 3rd processed frame; adjust in `detector.py` `_run_frame` |
| GPU OCR | Set `gpu=True` in `get_ocr()` if CUDA is available |
| Smaller WS payloads | Lower JPEG quality in `frame_to_b64` / `_broadcast_frame` |

YOLO and OCR share asyncio locks—only one inference of each type runs at a time across all cameras.

---

## Tips for African road conditions

- **Low light:** Lower `VEHICLE_CONFIDENCE` to `0.25`; consider brightness/contrast preprocessing in `detector.py` → `_run_frame()` before YOLO.
- **Okadas / keke:** COCO maps okadas to `motorcycle` or sometimes `car`. Fine-tune YOLO on local data (e.g. [Roboflow](https://roboflow.com)) for keke-specific classes.
- **Plate fonts:** EasyOCR uses Latin `en`; adjust `allowlist` in `extract_plate()` for local plate formats.
- **Cheap cameras:** RTSP drops often recover on the next read loop; prefer fewer processed frames on weak hardware.
- **Privacy:** Run entirely on-prem; restrict who can reach port 8000 on your LAN.

---

## Troubleshooting

| Symptom | Things to check |
|---------|------------------|
| Black camera tile | `source` path or URL in `config.py`; OpenCV can open the stream (`VideoCapture` / snapshot URL) |
| `Cannot open: ...` in logs | Wrong path, missing demo file, or blocked URL |
| WebSocket “Reconnecting” | Backend running on `:8000`; firewall; use `127.0.0.1` if `localhost` resolves oddly on Windows |
| Search always errors | `ANTHROPIC_API_KEY` in `backend/.env` or environment; restart Uvicorn after setting |
| No plates detected | Plates small in frame; lower `PLATE_CONFIDENCE`; increase resolution or camera angle |
| High CPU | Raise `PROCESS_EVERY_N_FRAMES` and `OCR_EVERY_N_FRAMES` |
| Upload stuck on `processing` | Check backend logs; very long videos take time; job moves to `error` with message on failure |
| First start very slow | Normal—YOLO weights + EasyOCR model download |

---

## Security and privacy

- Designed for **local deployment**; CORS is permissive (`*`) for development—tighten before exposing to the internet.
- NL search sends **query text** (not video) to Anthropic when the Search tab is used.
- Do not commit `backend/.env` or API keys (see `.gitignore`).
- RTSP credentials live in `config.py`; protect that file on shared servers.
- Generated SQL is **SELECT-only**; arbitrary writes are rejected in `execute_raw_query`.

---

## License

MIT — use, modify, and deploy locally. Keep traffic and plate data under your own policies and local regulations.

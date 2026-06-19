import os

# Repo root (parent of backend/) — matches demo/download_samples.py output
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# ─────────────────────────────────────────
# Camera sources
# Type "file" = local .mp4 for demo/dev
# Type "rtsp" = live camera stream
# ─────────────────────────────────────────
CAMERAS = [
    {
        "id": "cam1",
        "name": "Junction A – Demo",
        "source": r"C:\\Users\\admin\\Documents\\Trafficwatch\\trafficwatch\\demo\\vid1.mp4",
        "type": "file",
    },
    {
        "id": "cam2",
        "name": "Lagos Apapa – Inbound Gate (Live)",
        "source": "https://cms-cd.apmterminals.com/apm/api/v1/gatecameras/gate-camera?id=13b8ab33-4dfd-46ad-8085-a113b86c35e3",
        "type": "snapshot_url",
        "refresh_secs": 1,
    },
    # Live RTSP example (uncomment and fill in):
    # {
    #     "id": "cam3",
    #     "name": "Main Road – Live",
    #     "source": "rtsp://admin:password@192.168.1.100:554/stream1",
    #     "type": "rtsp",
    # },
]

# ─────────────────────────────────────────
# Detection thresholds
# ─────────────────────────────────────────
VEHICLE_CONFIDENCE = 0.35      # lower = more sensitive (good for poor lighting)
PLATE_CONFIDENCE   = 0.20      # lower threshold to retain more borderline plate reads

# Seconds a vehicle must stay still before "stopped vehicle" incident fires
STOPPED_VEHICLE_SECONDS = 10

# Pixel-movement threshold: less than this per frame = "not moving"
STOPPED_PIXEL_DELTA = 15

# Cooldown between repeated incidents of the same type per camera (seconds)
INCIDENT_COOLDOWN_SECS = 30

# Process every Nth video frame (lower = smoother but more CPU; 2 ≈ 15 fps from 30-fps source)
PROCESS_EVERY_N_FRAMES = 2

# Send a frame to the WebSocket every Nth raw frame (lower = smoother video).
# Non-detection frames reuse cached bounding-box overlays for near-zero cost.
SEND_EVERY_N_FRAMES = 2

# Run plate OCR every Nth processed frame (expensive op)
OCR_EVERY_N_FRAMES = 3

# ─────────────────────────────────────────
# YOLO class IDs (COCO dataset)
# ─────────────────────────────────────────
VEHICLE_CLASSES = {
    2: "car",
    3: "motorcycle",   # includes okadas (motorbike taxis)
    5: "bus",
    7: "truck",
}

# Tricycles (keke) aren't in COCO; we map them to motorcycle visually.
# YOLOv8 custom fine-tune is recommended for keke/okada discrimination.

# ─────────────────────────────────────────
# Storage
# ─────────────────────────────────────────
DB_PATH       = "trafficwatch.db"
SNAPSHOT_DIR  = "snapshots"
UPLOAD_DIR    = "uploads"   # user-uploaded MP4s (processed once → vehicles / incidents rows)

# ─────────────────────────────────────────
# Anthropic API (for NL search only)
# ─────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

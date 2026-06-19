"""
SQLite database layer.
No ORM – uses raw sqlite3 for zero-dependency simplicity.
"""
import sqlite3
import json
import os
from datetime import datetime
from config import DB_PATH, SNAPSHOT_DIR


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # concurrent reads + writes
    return conn


def init_db():
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
        CREATE TABLE IF NOT EXISTS vehicles (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            camera_id        TEXT    NOT NULL,
            timestamp        TEXT    NOT NULL,
            vehicle_type     TEXT,
            confidence       REAL,
            plate_text       TEXT,
            plate_confidence REAL,
            thumbnail_path   TEXT
        );

        CREATE TABLE IF NOT EXISTS incidents (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            camera_id      TEXT    NOT NULL,
            timestamp      TEXT    NOT NULL,
            incident_type  TEXT    NOT NULL,
            description    TEXT,
            snapshot_path  TEXT,
            resolved       INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS traffic_stats (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            camera_id      TEXT    NOT NULL,
            timestamp      TEXT    NOT NULL,
            hour           INTEGER NOT NULL,
            vehicle_counts TEXT             -- JSON: {"car":10,"truck":3,...}
        );

        CREATE INDEX IF NOT EXISTS idx_vehicles_camera_ts
            ON vehicles(camera_id, timestamp);

        CREATE INDEX IF NOT EXISTS idx_incidents_camera_ts
            ON incidents(camera_id, timestamp);

        CREATE TABLE IF NOT EXISTS upload_jobs (
            id                TEXT PRIMARY KEY,
            original_filename TEXT    NOT NULL,
            stored_path       TEXT    NOT NULL,
            camera_id         TEXT    NOT NULL,
            status            TEXT    NOT NULL DEFAULT 'pending',
            error_message     TEXT,
            created_at        TEXT    NOT NULL,
            updated_at        TEXT    NOT NULL
        );
    """)
    conn.commit()
    conn.close()


# ── Write helpers ──────────────────────────────────────────────────────────────

def log_vehicle(
    camera_id: str,
    vehicle_type: str,
    confidence: float,
    plate_text: str | None = None,
    plate_confidence: float | None = None,
    thumbnail_path: str | None = None,
) -> int:
    conn = get_db()
    c = conn.cursor()
    now = datetime.utcnow().isoformat(timespec="seconds")
    c.execute(
        """INSERT INTO vehicles
               (camera_id, timestamp, vehicle_type, confidence,
                plate_text, plate_confidence, thumbnail_path)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (camera_id, now, vehicle_type, confidence,
         plate_text, plate_confidence, thumbnail_path),
    )
    conn.commit()
    row_id = c.lastrowid
    conn.close()
    return row_id


def log_incident(
    camera_id: str,
    incident_type: str,
    description: str,
    snapshot_path: str | None = None,
) -> int:
    conn = get_db()
    c = conn.cursor()
    now = datetime.utcnow().isoformat(timespec="seconds")
    c.execute(
        """INSERT INTO incidents
               (camera_id, timestamp, incident_type, description, snapshot_path)
           VALUES (?, ?, ?, ?, ?)""",
        (camera_id, now, incident_type, description, snapshot_path),
    )
    conn.commit()
    row_id = c.lastrowid
    conn.close()
    return row_id


def resolve_incident(incident_id: int):
    conn = get_db()
    conn.execute("UPDATE incidents SET resolved=1 WHERE id=?", (incident_id,))
    conn.commit()
    conn.close()


# ── Read helpers ───────────────────────────────────────────────────────────────

def get_recent_vehicles(limit: int = 50) -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM vehicles ORDER BY timestamp DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_recent_incidents(limit: int = 20) -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM incidents ORDER BY timestamp DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_hourly_counts(camera_id: str, hours: int = 24) -> list[dict]:
    """Returns per-hour, per-type vehicle counts for the dashboard chart."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT strftime('%Y-%m-%dT%H:00:00', timestamp) AS hour,
               vehicle_type,
               COUNT(*)                                  AS count
        FROM   vehicles
        WHERE  camera_id = ?
          AND  timestamp >= datetime('now', ? || ' hours')
        GROUP BY hour, vehicle_type
        ORDER BY hour
        """,
        (camera_id, f"-{hours}"),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_total_counts(camera_id: str) -> dict:
    """Total vehicle counts by type for a camera (session totals)."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT vehicle_type, COUNT(*) AS count
        FROM   vehicles
        WHERE  camera_id = ?
        GROUP BY vehicle_type
        """,
        (camera_id,),
    ).fetchall()
    conn.close()
    return {r["vehicle_type"]: r["count"] for r in rows}


# ── Upload jobs (MP4 → DB events) ─────────────────────────────────────────────

def create_upload_job(
    job_id: str,
    original_filename: str,
    stored_path: str,
    camera_id: str,
) -> None:
    conn = get_db()
    now = datetime.utcnow().isoformat(timespec="seconds")
    conn.execute(
        """INSERT INTO upload_jobs
               (id, original_filename, stored_path, camera_id, status, created_at, updated_at)
           VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
        (job_id, original_filename, stored_path, camera_id, now, now),
    )
    conn.commit()
    conn.close()


def update_upload_job(
    job_id: str,
    status: str,
    error_message: str | None = None,
) -> None:
    conn = get_db()
    now = datetime.utcnow().isoformat(timespec="seconds")
    conn.execute(
        """UPDATE upload_jobs
           SET status = ?, error_message = ?, updated_at = ?
           WHERE id = ?""",
        (status, error_message, now, job_id),
    )
    conn.commit()
    conn.close()


def list_upload_jobs(limit: int = 50) -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        """SELECT id, original_filename, camera_id, status, error_message,
                  created_at, updated_at
           FROM upload_jobs
           ORDER BY created_at DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_upload_job(job_id: str) -> dict | None:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM upload_jobs WHERE id = ?",
        (job_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def execute_raw_query(sql: str, params: tuple = ()) -> list[dict]:
    """Used by Claude-powered NL search. SELECT only."""
    if not sql.strip().upper().startswith("SELECT"):
        raise ValueError("Only SELECT queries are permitted.")
    conn = get_db()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

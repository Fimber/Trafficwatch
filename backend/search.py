"""
Natural-language search powered by Claude.

Flow:
  1. User sends a plain-English query (e.g. "trucks on cam2 after 6pm today")
  2. Claude generates a safe SELECT statement for the local SQLite schema
  3. We execute it and return the rows + explanation
"""
import json
import os
import re

import anthropic

from database import execute_raw_query

# ── Schema description Claude sees ────────────────────────────────────────────

DB_SCHEMA = """
SQLite database for a traffic monitoring system.

Table: vehicles
  id               INTEGER PRIMARY KEY
  camera_id        TEXT     -- e.g. 'cam1', 'cam2'
  timestamp        TEXT     -- ISO-8601 UTC, e.g. '2024-06-01T14:32:00'
  vehicle_type     TEXT     -- 'car' | 'motorcycle' | 'bus' | 'truck'
  confidence       REAL     -- YOLOv8 detection confidence 0-1
  plate_text       TEXT     -- license plate string if detected, else NULL
  plate_confidence REAL     -- OCR confidence 0-1, NULL if no plate
  thumbnail_path   TEXT     -- file path to JPEG thumbnail, may be NULL

Table: incidents
  id             INTEGER PRIMARY KEY
  camera_id      TEXT
  timestamp      TEXT     -- ISO-8601 UTC
  incident_type  TEXT     -- 'stopped_vehicle' | 'wrong_way' | 'red_light'
  description    TEXT
  snapshot_path  TEXT     -- file path to incident snapshot
  resolved       INTEGER  -- 0 = open, 1 = resolved

Table: upload_jobs
  id                TEXT PRIMARY KEY   -- UUID of the upload job
  original_filename TEXT
  stored_path       TEXT               -- server path (not exposed in NL queries)
  camera_id         TEXT               -- same as vehicles.camera_id for that ingest, e.g. 'upload-<uuid>'
  status            TEXT               -- 'pending' | 'processing' | 'done' | 'error'
  error_message     TEXT
  created_at        TEXT
  updated_at        TEXT

Notes:
- Timestamps are stored as UTC.  Use SQLite date functions to filter:
    date('now')         → today's date
    datetime('now','-24 hours') → last 24 hours (use for "yesterday" windows too)
    datetime('now','-6 hours') → 6 hours ago
    strftime('%H', timestamp)  → extract hour (00-23)
- There is NO colour column.  If the user asks about colour, explain that.
- Live demo cameras: cam1 = "Junction A", cam2 = "Junction B".
- User-uploaded MP4s are ingested with camera_id LIKE 'upload-%' (UUID suffix).
  To search only uploads from the last 24h:
    WHERE camera_id LIKE 'upload-%' AND timestamp >= datetime('now','-24 hours')
"""

SYSTEM_PROMPT = f"""You are a SQL query generator for a traffic monitoring database.

{DB_SCHEMA}

Rules:
- Return ONLY valid JSON, no markdown.
- The JSON must have exactly two keys: "sql" and "explanation".
- "sql"  must be a single SQLite SELECT statement.
- Always add LIMIT 100 unless the user asks for more.
- Never use INSERT / UPDATE / DELETE / DROP / CREATE.
- For colour requests, set sql to an empty string and explain the limitation.
- For "license/licence numbers" requests, query vehicles.plate_text where plate_text IS NOT NULL.
- For time words: "today" = date('now'), "this morning" = hour 06-11,
  "this afternoon" = hour 12-17, "tonight" = hour 18-23,
  "yesterday" = date('now','-1 day'), "last 24 hours" = datetime('now','-24 hours').
- For "uploaded footage" / "my upload", filter camera_id LIKE 'upload-%'.

Example output:
{{"sql": "SELECT * FROM vehicles WHERE camera_id='cam2' AND strftime('%H',timestamp)>='18' AND date(timestamp)=date('now') ORDER BY timestamp DESC LIMIT 100", "explanation": "All vehicles detected on camera 2 after 6 pm today, most recent first."}}
"""


# ── Public search function ─────────────────────────────────────────────────────

async def nl_search(query: str, unique_plates_only: bool = False) -> dict:
    """Convert a natural-language query to SQL via Claude, execute, return rows."""
    anthropic_api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not anthropic_api_key:
        return {
            "error": "ANTHROPIC_API_KEY not set.  "
                     "Export it as an environment variable and restart the server.",
            "results": [],
        }

    client = anthropic.Anthropic(api_key=anthropic_api_key)

    user_query = query
    if unique_plates_only:
        # Hint Claude to produce distinct plate-centric output.
        user_query = (
            f"{query}\n\n"
            "IMPORTANT: Return UNIQUE license numbers only. Prefer SELECT DISTINCT plate_text "
            "with plate_text IS NOT NULL (and include latest timestamp/camera when useful)."
        )

    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=512,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_query}],
        )
    except anthropic.APIError as exc:
        return {"error": f"Anthropic API error: {exc}", "results": []}

    raw = response.content[0].text.strip()

    # Strip accidental markdown fences
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.MULTILINE)
    raw = re.sub(r"\s*```$", "", raw, flags=re.MULTILINE)

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        # Last-ditch: find the first {...} block
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                parsed = json.loads(m.group())
            except json.JSONDecodeError:
                return {"error": "Could not parse Claude response.", "raw": raw, "results": []}
        else:
            return {"error": "Claude returned non-JSON.", "raw": raw, "results": []}

    sql         = parsed.get("sql", "").strip()
    explanation = parsed.get("explanation", "")

    if not sql:
        # Claude indicated it cannot answer (e.g. colour query)
        return {"query": query, "explanation": explanation, "results": [], "count": 0}

    if not sql.upper().startswith("SELECT"):
        return {"error": "Generated query is not a SELECT statement.", "sql": sql, "results": []}

    try:
        rows = execute_raw_query(sql)
    except Exception as exc:
        return {"error": f"SQL execution error: {exc}", "sql": sql, "results": []}

    return {
        "query":       query,
        "explanation": explanation,
        "sql":         sql,
        "results":     rows,
        "count":       len(rows),
    }

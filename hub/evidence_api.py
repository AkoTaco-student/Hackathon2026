from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from hub.store import EventStore

APP_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = Path(os.getenv("SENTINEL_EVIDENCE_DIR", str(APP_ROOT / "var" / "evidence"))).resolve()
EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
STORE = EventStore(Path(os.getenv("SENTINEL_DB", str(APP_ROOT / "var" / "sentinel.db"))))

app = FastAPI(title="Swiss Sentinel Evidence API", version="0.1.0")


def safe_segment(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", value)
    if not cleaned or cleaned in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid path segment")
    return cleaned[:96]


@app.get("/health")
async def health():
    return {"ok": True, "service": "evidence-api", "mode": "development-no-auth"}


@app.get("/api/v1/status")
async def hub_status():
    return {
        "ok": True,
        "service": "evidence-api",
        "event_count": len(STORE.list_events(limit=5000)),
        "incident_count": len(STORE.list_incidents()),
        "mode": "development-no-auth",
    }


@app.get("/api/v1/events")
async def list_events(limit: int = 100):
    return [event.as_public_dict() for event in STORE.list_events(limit=limit)]


@app.get("/api/v1/incidents")
async def list_incidents():
    return STORE.list_incidents()


@app.post("/api/v1/evidence")
async def upload_evidence(
    organisation_id: str = Form(...),
    event_id: str = Form(...),
    attachment_id: str = Form(...),
    file: UploadFile = File(...),
):
    """Development upload endpoint. Put authentication and TLS termination in front before deployment."""
    org = safe_segment(organisation_id)
    event = safe_segment(event_id)
    attachment = safe_segment(attachment_id)
    target_dir = EVIDENCE_ROOT / org / event
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / attachment
    digest = hashlib.sha256()
    size = 0
    try:
        with target.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > 512 * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="Evidence file exceeds 512 MB development limit")
                digest.update(chunk)
                output.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return {"attachment_id": attachment, "sha256": digest.hexdigest(), "size_bytes": size, "storage_key": f"{org}/{event}/{attachment}"}


@app.get("/api/v1/evidence/{organisation_id}/{event_id}/{attachment_id}")
async def download_evidence(organisation_id: str, event_id: str, attachment_id: str):
    path = EVIDENCE_ROOT / safe_segment(organisation_id) / safe_segment(event_id) / safe_segment(attachment_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Evidence not found")
    return FileResponse(path, filename=path.name)

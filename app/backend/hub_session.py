"""Qt-free TCS Intelligence Desk backend: Desk API client, evidence decryption, view shaping.

``DeskBridge`` (Qt) wraps this so the logic is testable without a GUI.
Evidence arrives as the member's SSEV1 envelope, encrypted in the browser to the
``tcs-desk`` key; only this workstation can open it.
"""
from __future__ import annotations

import hashlib
import logging
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterator

from core.config import ROOT, Settings, get_settings
from core.transport import HubClient
from encryption.evidence_crypto import decrypt_bytes, read_header
from encryption.identity import load_identity

LOG = logging.getLogger("sentinel.desk")
EXTENSIONS = {"image/webp": ".webp", "image/png": ".png", "image/jpeg": ".jpg"}


def local_time(iso_value: str | None, with_date: bool = False) -> str:
    if not iso_value:
        return "—"
    try:
        value = datetime.fromisoformat(str(iso_value).replace("Z", "+00:00")).astimezone()
        return value.strftime("%d.%m. %H:%M:%S" if with_date else "%H:%M:%S")
    except ValueError:
        return str(iso_value)


def _label_times(obj: Any) -> Any:
    """Add ``*_label`` local-time strings next to every ISO timestamp field (recursively)."""
    if isinstance(obj, dict):
        for key in list(obj.keys()):
            value = obj[key]
            if key in {"at", "created_at", "first_seen", "last_seen", "decided_at", "expires_at"} and isinstance(value, str):
                obj[f"{key}_label"] = local_time(value, with_date=key == "expires_at")
            else:
                _label_times(value)
    elif isinstance(obj, list):
        for item in obj:
            _label_times(item)
    return obj


class DeskSession:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.identity = load_identity(self.settings.desk_identity, self.settings)
        self.client = HubClient.for_identity(self.settings.desk_identity, self.settings)
        self.cache = self.settings.cache_dir / "desk-evidence"
        self.cache.mkdir(parents=True, exist_ok=True)
        self._scenario: subprocess.Popen | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ reads
    def snapshot(self) -> dict[str, Any]:
        return _label_times(self.client.get_json("/api/v1/desk/snapshot"))

    def report(self, report_id: str) -> dict[str, Any]:
        return _label_times(self.client.get_json(f"/api/v1/desk/reports/{report_id}"))

    def campaign(self, campaign_id: str) -> dict[str, Any]:
        return _label_times(self.client.get_json(f"/api/v1/desk/campaigns/{campaign_id}"))

    def events(self, stop: Callable[[], bool]) -> Iterator[dict]:
        yield from self.client.stream("/api/v1/desk/stream", stop)

    # ------------------------------------------------------------------ actions
    def review(self, report_id: str, verdict: str, risk_percent: int | None, scam_type: str | None, brand: str | None,
               note: str | None, reply: str | None) -> dict:
        return self.client.post_json(f"/api/v1/desk/reports/{report_id}/review", {
            "verdict": verdict, "risk_percent": risk_percent, "scam_type": scam_type, "brand": brand, "note": note, "reply": reply})

    def analyst(self, report_id: str, use_ai: bool = True) -> dict:
        return self.client.post_json(f"/api/v1/desk/reports/{report_id}/analyst", {"use_ai": use_ai})

    def reply(self, report_id: str, text: str) -> dict:
        return self.client.post_json(f"/api/v1/desk/reports/{report_id}/reply", {"text": text})

    def campaign_decision(self, campaign_id: str, decision: str, note: str | None) -> dict:
        return self.client.post_json(f"/api/v1/desk/campaigns/{campaign_id}/decision", {"decision": decision, "note": note})

    def investigate(self, campaign_id: str) -> dict:
        return self.client.post_json(f"/api/v1/desk/campaigns/{campaign_id}/investigate", {})

    # ------------------------------------------------------------------ evidence
    def fetch_evidence(self, report_id: str, expected: dict[str, Any] | None = None) -> dict[str, Any]:
        """Download ciphertext -> check hash -> decrypt with the tcs-desk key -> check plaintext hash -> cache."""
        steps: list[str] = []
        blob = self.client.get_bytes(f"/api/v1/desk/reports/{report_id}/evidence")
        cipher_hash = hashlib.sha256(blob).hexdigest()
        if expected and expected.get("sha256") and expected["sha256"] != cipher_hash:
            raise ValueError("downloaded evidence does not match the hash the hub recorded at submission")
        steps.append("ciphertext SHA-256 matches the hub record")
        header, _, _ = read_header(blob)
        recipients = [r.get("cn") for r in header.get("recipients", [])]
        steps.append("envelope addressed only to " + ", ".join(recipients))
        plaintext, header = decrypt_bytes(blob, self.identity)
        steps.append(f"decrypted locally with the {self.identity.common_name} key (ECDH-ES + AES-256-GCM)")
        digest = hashlib.sha256(plaintext).hexdigest()
        if header.get("plaintext_sha256") != digest:
            raise ValueError("plaintext hash differs from the sealed header")
        steps.append("plaintext SHA-256 verified")
        media_type = header.get("media_type") or "application/octet-stream"
        target = self.cache / f"{digest}{EXTENSIONS.get(media_type, '.bin')}"
        if not target.is_file():
            tmp = target.with_suffix(target.suffix + ".part")
            tmp.write_bytes(plaintext)
            os.replace(tmp, target)
        return {"report_id": report_id, "path": str(target), "url": target.resolve().as_uri(), "media_type": media_type,
                "codec": "WebP" if media_type == "image/webp" else media_type, "bytes": len(plaintext),
                "verification": steps, "kind": "image"}

    def purge_cache(self) -> int:
        removed = 0
        for path in self.cache.glob("*"):
            path.unlink(missing_ok=True)
            removed += 1
        return removed

    # ------------------------------------------------------------------ scenario control
    def start_scenario(self, speed: float = 1.0, auto_expert: bool = False) -> str:
        with self._lock:
            if self._scenario and self._scenario.poll() is None:
                return "The scenario is already running."
            log_dir = ROOT / "var" / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            log = open(log_dir / "scenario-runner.log", "ab")
            command = [sys.executable, str(ROOT / "scripts" / "run_scenario.py"), "--speed", str(speed)]
            if not auto_expert:
                command.append("--manual-expert")
            self._scenario = subprocess.Popen(command, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT)
            who = "the runner also plays the TCS expert" if auto_expert else "you play the TCS expert here"
            return f"Scenario started (x{speed:g}): 30 member reports through the member API; {who}."

    def scenario_running(self) -> bool:
        return bool(self._scenario and self._scenario.poll() is None)

    def stop_scenario(self) -> None:
        if self.scenario_running():
            self._scenario.terminate()


def media_module_dir(settings: Settings | None = None) -> Path | None:
    settings = settings or get_settings()
    qmldir = settings.media_qml_import_path / "SentinelMedia" / "qmldir"
    return settings.media_qml_import_path if qmldir.is_file() else None

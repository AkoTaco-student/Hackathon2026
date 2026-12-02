"""Central configuration.

Every component reads its settings from here. Values come from, in
increasing priority: defaults below, ``.env`` in the repository root, and
real environment variables.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def _bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (ROOT / path)


@dataclass(frozen=True)
class Settings:
    # --- PKI / identities -----------------------------------------------------
    ca_cert: Path
    ca_key: Path
    issued_dir: Path
    server_identity: str          # TLS certificate of the Desk API listener
    hub_identity: str             # hub analysis key: decrypts member analysis envelopes in RAM
    desk_identity: str            # TCS Desk workstation: the only key that opens consented evidence

    # --- Listeners ----------------------------------------------------------------
    desk_bind_host: str
    desk_port: int
    desk_url: str
    member_bind_host: str
    member_port: int
    member_public_url: str

    # --- Storage ------------------------------------------------------------------
    db_path: Path
    evidence_dir: Path
    cache_dir: Path
    evidence_retention_days: int

    # --- Security policy ----------------------------------------------------------
    replay_window_seconds: int
    max_upload_bytes: int

    # --- Behaviour config files -------------------------------------------------
    decision_config: Path
    channels_config: Path

    # --- AI ---------------------------------------------------------------------------
    ai_base_url: str
    ai_api_key: str
    ai_model: str
    ai_vision_model: str
    ai_timeout_seconds: float
    ai_agent_mode: str            # auto | tools | json
    ai_max_steps: int
    ai_temperature: float
    ai_send_images: bool          # send the (sanitised) image to the vision model

    # --- OCR ------------------------------------------------------------------------
    ocr_enabled: bool
    ocr_languages: str

    # --- Dashboard -------------------------------------------------------------------
    dashboard_poll_seconds: float
    media_qml_import_path: Path

    def identity_dir(self, name: str) -> Path:
        return self.issued_dir / name

    def identity_files(self, name: str) -> tuple[Path, Path]:
        directory = self.identity_dir(name)
        return directory / "cert.pem", directory / "key.pem"

    @property
    def ai_configured(self) -> bool:
        return bool(self.ai_base_url and self.ai_api_key and self.ai_model)

    def load_json(self, path: Path) -> dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    dotenv = _load_dotenv(ROOT / ".env")

    def e(name: str, default: str) -> str:
        value = os.environ[name] if name in os.environ else dotenv.get(name, default)
        return default if value == "" and default != "" else value   # empty in .env = use the default

    desk_host = e("SENTINEL_DESK_HOST", "127.0.0.1")
    desk_port = int(e("SENTINEL_DESK_PORT", "8443"))
    member_host = e("SENTINEL_MEMBER_HOST", "127.0.0.1")
    member_port = int(e("SENTINEL_MEMBER_PORT", "8080"))
    public_host = "localhost" if member_host in {"127.0.0.1", "0.0.0.0"} else member_host
    model = e("AI_MODEL", "swiss-ai/apertus-v1.5-70b")
    return Settings(
        ca_cert=_path(e("SENTINEL_CA_CERT", "certificates/certs/ca_dir/ec_ca_cert.pem")),
        ca_key=_path(e("SENTINEL_CA_KEY", "certificates/certs/ca_dir/ec_ca_private.pem")),
        issued_dir=_path(e("SENTINEL_ISSUED_DIR", "certificates/issued")),
        server_identity=e("SENTINEL_SERVER_IDENTITY", "sentinel-server"),
        hub_identity=e("SENTINEL_HUB_IDENTITY", "sentinel-hub"),
        desk_identity=e("SENTINEL_DESK_IDENTITY", "tcs-desk"),
        desk_bind_host=desk_host,
        desk_port=desk_port,
        desk_url=e("SENTINEL_DESK_URL", f"https://{'localhost' if desk_host in {'127.0.0.1', '0.0.0.0'} else desk_host}:{desk_port}"),
        member_bind_host=member_host,
        member_port=member_port,
        member_public_url=e("SENTINEL_MEMBER_URL", f"{'https' if os.getenv('SENTINEL_MEMBER_TLS', dotenv.get('SENTINEL_MEMBER_TLS', 'false')).lower() in {'1', 'true', 'yes'} else 'http'}://{public_host}:{member_port}"),
        db_path=_path(e("SENTINEL_DB", "var/sentinel.db")),
        evidence_dir=_path(e("SENTINEL_EVIDENCE_DIR", "var/evidence")),
        cache_dir=_path(e("SENTINEL_CACHE_DIR", "var/cache")),
        evidence_retention_days=int(e("SENTINEL_EVIDENCE_RETENTION_DAYS", "30")),
        replay_window_seconds=int(e("SENTINEL_REPLAY_WINDOW_SECONDS", "300")),
        max_upload_bytes=int(e("SENTINEL_MAX_UPLOAD_BYTES", str(12 * 1024 * 1024))),
        decision_config=_path(e("SENTINEL_DECISION_CONFIG", "config/decision.json")),
        channels_config=_path(e("SENTINEL_CHANNELS_CONFIG", "config/official_channels.json")),
        ai_base_url=e("AI_API_BASE_URL", "https://api.publicai.co/v1").rstrip("/"),
        ai_api_key=e("AI_API_KEY", ""),
        ai_model=model,
        ai_vision_model=e("AI_VISION_MODEL", model),
        ai_timeout_seconds=float(e("AI_TIMEOUT_SECONDS", "60")),
        ai_agent_mode=e("AI_AGENT_MODE", "auto").lower(),
        ai_max_steps=int(e("AI_MAX_STEPS", "5")),
        ai_temperature=float(e("AI_TEMPERATURE", "0.1")),
        ai_send_images=_bool(e("AI_SEND_IMAGES", "true")),
        ocr_enabled=_bool(e("SENTINEL_OCR", "true")),
        ocr_languages=e("SENTINEL_OCR_LANGUAGES", "eng+fra+deu+ita"),
        dashboard_poll_seconds=float(e("SENTINEL_DASHBOARD_POLL_SECONDS", "8")),
        media_qml_import_path=_path(e("SENTINEL_MEDIA_QML_PATH", "video_backend/build/qml")),
    )


def reset_settings_cache() -> None:
    get_settings.cache_clear()

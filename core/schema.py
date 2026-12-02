from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Severity(str, Enum):
    info = "info"
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class Indicator(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    type: str = Field(min_length=2, max_length=32)
    value: str = Field(min_length=1, max_length=512)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    context: str | None = Field(default=None, max_length=256)

    @field_validator("type")
    @classmethod
    def normalise_type(cls, value: str) -> str:
        return value.lower().replace(" ", "_")


class AttachmentReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attachment_id: str = Field(min_length=3, max_length=96)
    kind: str = Field(min_length=2, max_length=32)
    codec: str = Field(min_length=2, max_length=32)
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    original_sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")
    original_size_bytes: int | None = Field(default=None, ge=0)
    evidence_role: str = "supporting"
    local_original_retained: bool = True
    media_type: str = "application/octet-stream"
    file_name: str | None = Field(default=None, max_length=160)
    # Application-level encryption of the transmitted derivative. ``sha256``
    # and ``size_bytes`` always describe the bytes actually stored/transmitted
    # (ciphertext when encrypted); ``plaintext_sha256`` the decrypted derivative.
    encryption: str = "none"
    plaintext_sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")
    recipients: list[str] = Field(default_factory=list, max_length=8)
    storage_key: str | None = Field(default=None, max_length=300)


class SecurityEvent(BaseModel):
    """Versioned, privacy-minimised event contract shared by all producers."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: str = "1.0"
    event_id: str = Field(min_length=8, max_length=96)
    organisation_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,48}$")
    observed_at: datetime
    received_at: datetime | None = None
    sensor_type: str = Field(min_length=2, max_length=64)
    event_type: str = Field(min_length=3, max_length=96)
    severity: Severity = Severity.low
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    summary: str = Field(min_length=1, max_length=1600)
    indicators: list[Indicator] = Field(default_factory=list, max_length=64)
    attachments: list[AttachmentReference] = Field(default_factory=list, max_length=32)
    privacy: dict[str, Any] = Field(default_factory=lambda: {
        "sanitised": False,
        "contains_raw_personal_data": False,
        "policy": "unreviewed",
    })
    tags: list[str] = Field(default_factory=list, max_length=24)

    @field_validator("observed_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("observed_at must include a timezone offset or Z")
        return value.astimezone(timezone.utc)

    @field_validator("event_type", "sensor_type")
    @classmethod
    def normalise_label(cls, value: str) -> str:
        value = re.sub(r"[^a-zA-Z0-9_.:-]+", "_", value.strip().lower())
        return value[:96]

    def as_public_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

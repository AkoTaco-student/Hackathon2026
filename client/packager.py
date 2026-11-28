from __future__ import annotations

import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
import tempfile

from core.sanitise import sanitise_text
from uuid import uuid4

from core.compression import compress_text, encode_jpegxl, encode_jpegxs, sha256_file
from core.schema import AttachmentReference, SecurityEvent


def package_evidence(
    event: SecurityEvent,
    output_dir: Path,
    logs: list[Path] | None = None,
    screenshots: list[Path] | None = None,
    videos: list[Path] | None = None,
    text_codec: str = "gzip",
    jpegxl_distance: float = 1.5,
    jxs_backend: Path | None = None,
    jxs_bitrate_mbps: float = 400.0,
    jxs_frame_rate: float = 50.0,
) -> dict:
    """Build a directory package containing lossless event metadata + derivatives.

    Source originals are never silently deleted or overwritten. Compressed
    derivatives are packaged; original hashes are recorded for provenance.
    Keep originals in the organisation's evidence system according to its
    retention/legal policy.
    """
    logs = logs or []
    screenshots = screenshots or []
    videos = videos or []
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Package output directory is not empty: {output_dir}. Choose a fresh path.")
    output_dir.mkdir(parents=True, exist_ok=True)
    attachment_dir = output_dir / "attachments"
    attachment_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []
    refs: list[AttachmentReference] = []

    def record(
        original_source: Path,
        destination: Path,
        kind: str,
        codec: str,
        role: str = "supporting",
        redactions: list[str] | None = None,
    ) -> None:
        original_size = original_source.stat().st_size
        encoded_size = destination.stat().st_size
        digest = sha256_file(destination)
        original_digest = sha256_file(original_source)
        attachment_id = f"att-{uuid4().hex[:12]}"
        entry = {
            "attachment_id": attachment_id,
            "kind": kind,
            "codec": codec,
            "file_name": destination.name,
            "relative_path": str(destination.relative_to(output_dir)),
            "size_bytes": encoded_size,
            "original_size_bytes": original_size,
            "sha256": digest,
            "original_sha256": original_digest,
            "compression_ratio": round(original_size / encoded_size, 3) if encoded_size else None,
            "evidence_role": role,
            "local_original_retained": True,
            "redactions_applied_to_derivative": sorted(set(redactions or [])),
        }
        entries.append(entry)
        refs.append(AttachmentReference(
            attachment_id=attachment_id, kind=kind, codec=codec,
            size_bytes=encoded_size, sha256=digest,
            original_sha256=original_digest, original_size_bytes=original_size,
            evidence_role=role, local_original_retained=True,
        ))

    for source in logs:
        source = source.resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        # Logs are converted to UTF-8 text and passed through the basic
        # redactor before compression. This is only a first-pass filter;
        # organisation-specific review/DLP is still required.
        try:
            raw_text = source.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Log {source} is not UTF-8 text; do not force text compression on binary evidence") from exc
        sanitised_log_text, log_redactions = sanitise_text(raw_text)
        suffix = ".zst" if text_codec == "zstd" else ".gz"
        destination = attachment_dir / f"{source.name}{suffix}"
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".sanitised.log", delete=False) as handle:
            staging_path = Path(handle.name)
            handle.write(sanitised_log_text)
        try:
            codec = compress_text(staging_path, destination, text_codec)
        finally:
            staging_path.unlink(missing_ok=True)
        record(source, destination, "text_log", codec, redactions=log_redactions)

    for source in screenshots:
        source = source.resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        destination = attachment_dir / f"{source.stem}.jxl"
        codec = encode_jpegxl(source, destination, jpegxl_distance)
        record(source, destination, "screenshot", codec, role="lossy_preview")

    for source in videos:
        source = source.resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        backend = (jxs_backend or Path("video_backend")).resolve()
        destination = attachment_dir / f"{source.stem}.jxs"
        codec = encode_jpegxs(
            source, destination, backend,
            bitrate_mbps=jxs_bitrate_mbps, frame_rate=jxs_frame_rate,
        )
        record(source, destination, "video_stream", codec, role="low_latency_preview")

    enriched = event.model_copy(update={"attachments": refs})
    event_path = output_dir / "event.json"
    event_path.write_text(json.dumps(enriched.as_public_dict(), indent=2), encoding="utf-8")
    manifest = {
        "package_schema_version": "1.0",
        "package_id": f"pkg-{uuid4().hex[:12]}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "event_id": enriched.event_id,
        "organisation_id": enriched.organisation_id,
        "metadata_file": "event.json",
        "metadata_encoding": "UTF-8 JSON; lossless; not compressed",
        "attachments": entries,
        "privacy_notice": "Check summary, indicators and evidence for personal/confidential data before sharing.",
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    archive = output_dir.with_suffix(".zip")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as zf:
        for path in sorted(output_dir.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(output_dir))
    return {"directory": str(output_dir), "archive": str(archive), "manifest": manifest}

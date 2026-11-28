from __future__ import annotations

import gzip
import hashlib
import shutil
import subprocess
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def compress_text(source: Path, destination: Path, codec: str = "gzip") -> str:
    """Losslessly compress a text/log attachment. Returns the codec used."""
    codec = codec.lower()
    if codec == "gzip":
        with source.open("rb") as inp, destination.open("wb") as raw_out:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, compresslevel=6, mtime=0) as out:
                shutil.copyfileobj(inp, out)
        return "gzip"
    if codec == "zstd":
        try:
            import zstandard as zstd
        except ImportError as exc:
            raise RuntimeError("zstandard package is missing; install requirements.txt or choose gzip") from exc
        compressor = zstd.ZstdCompressor(level=6, write_checksum=True, write_content_size=True)
        with source.open("rb") as inp, destination.open("wb") as out:
            compressor.copy_stream(inp, out)
        return "zstd"
    raise ValueError(f"Unsupported text codec: {codec}")


def encode_jpegxl(source: Path, destination: Path, distance: float = 1.5, encoder: str = "cjxl") -> str:
    """Create a lossy JPEG XL derivative using the reference cjxl CLI."""
    if not 0.0 < distance <= 25.0:
        raise ValueError("JPEG XL distance must be in (0, 25].")
    executable = shutil.which(encoder)
    if not executable:
        raise RuntimeError("cjxl was not found. Install a JPEG XL CLI build before packaging screenshots.")
    command = [executable, str(source), str(destination), "-d", str(distance), "-e", "7"]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not destination.exists():
        raise RuntimeError(f"JPEG XL encoding failed: {(result.stderr or result.stdout)[-1200:]}")
    return "jpeg-xl-lossy"


def encode_jpegxs(
    source: Path,
    destination: Path,
    backend: Path,
    bitrate_mbps: float = 400.0,
    frame_rate: float = 50.0,
) -> str:
    """Delegate JPEG XS encode to the user-supplied C++ streaming backend.

    The folder is intentionally empty in this starter. A small CLI contract is
    documented in video_backend/README.md; no fake JPEG XS output is produced.
    """
    if bitrate_mbps <= 0 or frame_rate <= 0:
        raise ValueError("JPEG XS bitrate and frame rate must be positive.")
    executable = backend / "bin" / "sentinel-jxs-encode"
    if not executable.exists():
        raise RuntimeError(
            f"JPEG XS backend is not installed: {executable}. Add your C++/FFmpeg backend as documented."
        )
    command = [
        str(executable), "--input", str(source), "--output", str(destination),
        "--target-bitrate-mbps", str(bitrate_mbps), "--frame-rate", str(frame_rate),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not destination.exists():
        raise RuntimeError(f"JPEG XS encoding failed: {(result.stderr or result.stdout)[-1200:]}")
    return "jpeg-xs"

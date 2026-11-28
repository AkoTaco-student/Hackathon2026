#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def media_duration(path: Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        return None
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark the supplied JPEG XS C++ backend at several target bitrates")
    parser.add_argument("input", type=Path)
    parser.add_argument("--bitrates-mbps", nargs="+", type=float, default=[200, 400, 600, 800])
    parser.add_argument("--frame-rate", type=float, default=50.0)
    parser.add_argument("--backend", type=Path, default=ROOT / "video_backend")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "var" / "benchmarks" / "jpegxs")
    args = parser.parse_args()
    executable = args.backend / "bin" / "sentinel-jxs-encode"
    if not executable.exists():
        raise SystemExit(f"JPEG XS backend not installed: {executable}; see docs/VIDEO_BACKEND_CONTRACT.md")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    duration = media_duration(args.input)
    rows = []
    for bitrate in args.bitrates_mbps:
        output = args.output_dir / f"{args.input.stem}-{bitrate:g}Mbps.jxs"
        started = time.perf_counter()
        result = subprocess.run([
            str(executable), "--input", str(args.input), "--output", str(output),
            "--target-bitrate-mbps", str(bitrate), "--frame-rate", str(args.frame_rate),
        ], capture_output=True, text=True)
        elapsed = time.perf_counter() - started
        if result.returncode != 0 or not output.exists():
            rows.append({"target_bitrate_mbps": bitrate, "error": (result.stderr or result.stdout)[-1200:]})
            continue
        size = output.stat().st_size
        actual_mbps = (size * 8 / duration / 1_000_000) if duration and duration > 0 else None
        rows.append({
            "target_bitrate_mbps": bitrate,
            "output_bytes": size,
            "encode_ms": round(elapsed * 1000, 3),
            "source_duration_seconds": duration,
            "estimated_actual_bitrate_mbps": round(actual_mbps, 3) if actual_mbps else None,
            "source_frame_rate": args.frame_rate,
            "output": str(output),
            "note": "Measure decoded quality and end-to-end frame latency separately; this script measures size/time only.",
        })
    print(json.dumps({"input": str(args.input), "results": rows}, indent=2))


if __name__ == "__main__":
    main()

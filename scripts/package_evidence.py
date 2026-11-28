#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path as _BootstrapPath
sys.path.insert(0, str(_BootstrapPath(__file__).resolve().parents[1]))

import argparse
import json
from pathlib import Path

from client.packager import package_evidence
from core.schema import SecurityEvent


def main() -> None:
    parser = argparse.ArgumentParser(description="Package one normalised event with typed evidence attachments")
    parser.add_argument("event", type=Path, help="Normalised event JSON")
    parser.add_argument("--output", type=Path, required=True, help="Package directory path; a sibling ZIP is created")
    parser.add_argument("--log", type=Path, action="append", default=[])
    parser.add_argument("--screenshot", type=Path, action="append", default=[])
    parser.add_argument("--video", type=Path, action="append", default=[])
    parser.add_argument("--text-codec", choices=["gzip", "zstd"], default="gzip")
    parser.add_argument("--jpegxl-distance", type=float, default=1.5, help="cjxl distance; smaller means higher quality")
    parser.add_argument("--jxs-backend", type=Path, default=Path("video_backend"))
    parser.add_argument("--jxs-bitrate-mbps", type=float, default=400.0)
    parser.add_argument("--jxs-frame-rate", type=float, default=50.0)
    args = parser.parse_args()

    event = SecurityEvent.model_validate_json(args.event.read_text(encoding="utf-8"))
    result = package_evidence(
        event, args.output, logs=args.log, screenshots=args.screenshot, videos=args.video,
        text_codec=args.text_codec, jpegxl_distance=args.jpegxl_distance,
        jxs_backend=args.jxs_backend, jxs_bitrate_mbps=args.jxs_bitrate_mbps,
        jxs_frame_rate=args.jxs_frame_rate,
    )
    print(json.dumps({"package_dir": result["directory"], "archive": result["archive"], "attachments": len(result["manifest"]["attachments"])}, indent=2))


if __name__ == "__main__":
    main()

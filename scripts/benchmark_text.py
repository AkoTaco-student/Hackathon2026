#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path as _BootstrapPath
sys.path.insert(0, str(_BootstrapPath(__file__).resolve().parents[1]))

import argparse
import gzip
import json
import time
from pathlib import Path

from core.compression import compress_text


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare lossless gzip and Zstandard on one text/log file")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("var/benchmarks"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    source_size = args.input.stat().st_size
    results = []
    for codec in ("gzip", "zstd"):
        output = args.output_dir / (args.input.name + (".gz" if codec == "gzip" else ".zst"))
        start = time.perf_counter()
        try:
            actual = compress_text(args.input, output, codec)
        except RuntimeError as exc:
            results.append({"codec": codec, "available": False, "reason": str(exc)})
            continue
        elapsed = time.perf_counter() - start
        out_size = output.stat().st_size
        results.append({
            "codec": actual, "available": True,
            "input_bytes": source_size, "output_bytes": out_size,
            "ratio_input_over_output": round(source_size / out_size, 4) if out_size else None,
            "space_saved_percent": round((1 - out_size / source_size) * 100, 2) if source_size else 0,
            "encode_ms": round(elapsed * 1000, 3),
            "throughput_mib_s": round(source_size / (1024 * 1024) / elapsed, 3) if elapsed else None,
        })
    print(json.dumps({"input": str(args.input), "results": results}, indent=2))


if __name__ == "__main__":
    main()

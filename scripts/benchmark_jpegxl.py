#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from pathlib import Path


def psnr(original: Path, decoded: Path) -> float | None:
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return None
    a = np.asarray(Image.open(original).convert("RGB"), dtype=np.float64)
    b = np.asarray(Image.open(decoded).convert("RGB"), dtype=np.float64)
    if a.shape != b.shape:
        return None
    mse = float(np.mean((a - b) ** 2))
    if mse == 0:
        return float("inf")
    return round(10 * __import__("math").log10((255.0 ** 2) / mse), 3)


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark JPEG XL screenshot quality/size/encode time across distance values")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("var/benchmarks/jpegxl"))
    parser.add_argument("--distances", nargs="+", type=float, default=[0.5, 1.0, 1.5, 2.0, 3.0])
    args = parser.parse_args()
    cjxl, djxl = shutil.which("cjxl"), shutil.which("djxl")
    if not cjxl:
        raise SystemExit("cjxl is not installed; install the JPEG XL command-line tools first.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    original_size = args.input.stat().st_size
    rows = []
    for distance in args.distances:
        if not 0 < distance <= 25:
            raise SystemExit(f"Invalid distance {distance}: expected (0, 25].")
        output = args.output_dir / f"{args.input.stem}-d{distance:g}.jxl"
        started = time.perf_counter()
        result = subprocess.run([cjxl, str(args.input), str(output), "-d", str(distance), "-e", "7"], capture_output=True, text=True)
        elapsed = (time.perf_counter() - started) * 1000
        if result.returncode != 0 or not output.exists():
            rows.append({"distance": distance, "error": (result.stderr or result.stdout)[-1000:]})
            continue
        decoded, score = args.output_dir / f"decoded-d{distance:g}.png", None
        if djxl:
            decode_result = subprocess.run([djxl, str(output), str(decoded)], capture_output=True, text=True)
            if decode_result.returncode == 0 and decoded.exists():
                score = psnr(args.input, decoded)
                decoded.unlink(missing_ok=True)
        size = output.stat().st_size
        rows.append({
            "distance": distance,
            "encoded_bytes": size,
            "original_bytes": original_size,
            "ratio_original_over_encoded": round(original_size / size, 4) if size else None,
            "space_saved_percent": round((1 - size / original_size) * 100, 2) if original_size else 0,
            "encode_ms": round(elapsed, 3),
            "psnr_db": score,
            "output": str(output),
        })
    print(json.dumps({"input": str(args.input), "results": rows}, indent=2))


if __name__ == "__main__":
    main()

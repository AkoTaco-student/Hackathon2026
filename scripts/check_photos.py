#!/usr/bin/env python3
"""Run a folder of real photos / screenshots through the image pipeline and print what it found.

For every image: QR codes decoded, OCR characters and confidence, whether the photo counts as
readable, the clues (tactics) extracted, and the risk level the decision engine gives WITHOUT
community knowledge and WITHOUT the AI. Nothing is uploaded and nothing is written unless --json
is given. Use it to find the photos the pipeline cannot read before the demo.

    python scripts/check_photos.py path/to/folder
    python scripts/check_photos.py letter.jpg sms.png --channel letter --json out.json
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}


def to_png(raw: bytes) -> bytes:
    """Decode any supported image and re-encode it as PNG, upright, like the hub does before reading it."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(raw)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        out = io.BytesIO()
        image.save(out, format="PNG")
    return out.getvalue()


def check_image(path: Path, channel: str, languages: str, channels, config) -> dict:
    from analysis.decision import decide, fingerprint
    from analysis.privacy import mask_text
    from analysis.signals import extract_signals
    from analysis.vision import read_image

    started = time.monotonic()
    row: dict = {"file": path.name}
    try:
        png = to_png(path.read_bytes())
    except Exception as exc:  # noqa: BLE001 - report every unreadable file instead of stopping the run
        row.update({"error": f"cannot open image: {exc}"})
        return row
    reading = read_image(png, True, languages)
    masked = mask_text(reading.ocr_text)
    signals = extract_signals("", "", masked.text, reading.qr, channel, channels, config)
    fp = fingerprint(signals, config["campaigns"]["strong_indicators"])
    assessment = decide(signals, fp, {}, config, channels, "en")
    qr_summary = []
    for item in reading.qr:
        if item["kind"] == "swiss_qr_bill":
            bill = item["bill"]
            qr_summary.append(f"QR-bill {bill['iban']} {bill['amount']} {bill['currency']} -> {bill['creditor']['name']}"
                              f"{'' if bill['reference_ok'] else ' (reference not standard)'}")
        else:
            qr_summary.append(f"{item['kind']}: {item.get('payload', '')[:80]}")
    row.update({
        "size": f"{reading.width}x{reading.height}",
        "qr": qr_summary,
        "ocr_available": reading.ocr_available,
        "ocr_chars": len(reading.ocr_text),
        "ocr_confidence": reading.ocr_confidence,
        "readable": reading.readable,
        "masked": masked.redactions,
        "language": signals["language"],
        "brands": signals["brands"],
        "scam_type": signals["scam_type"],
        "clues": [t["name"] for t in signals["tactics"]],
        "indicators": [f"{i['type']}:{i['value']}" for i in signals["indicators"] if i["type"] != "url"],
        "risk_percent": assessment["risk_percent"],
        "band": assessment["band"],
        "reliability": assessment["reliability"],
        "notes": reading.notes,
        "seconds": round(time.monotonic() - started, 2),
        "ocr_text_masked": masked.text,
    })
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check real photos against the image pipeline.")
    parser.add_argument("paths", nargs="+", help="image files and/or folders")
    parser.add_argument("--channel", default="other", help="channel passed to the clue extraction (sms, letter, email, qr, ...)")
    parser.add_argument("--languages", default="eng+fra+deu+ita", help="tesseract languages")
    parser.add_argument("--json", dest="json_out", help="write the full results, including masked OCR text, to this file")
    parser.add_argument("--show-text", action="store_true", help="print the masked OCR text of every image")
    args = parser.parse_args(argv)

    from analysis.channels import Channels
    from core.config import ROOT

    config = json.loads((ROOT / "config" / "decision.json").read_text(encoding="utf-8"))
    channels = Channels.load(ROOT / "config" / "official_channels.json")

    files: list[Path] = []
    for raw in args.paths:
        path = Path(raw)
        if path.is_dir():
            files.extend(sorted(p for p in path.rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES))
        elif path.is_file():
            files.append(path)
        else:
            print(f"not found: {raw}", file=sys.stderr)
    if not files:
        print("no images found", file=sys.stderr)
        return 2

    rows = [check_image(path, args.channel, args.languages, channels, config) for path in files]

    problems = 0
    for row in rows:
        print("-" * 78)
        print(row["file"])
        if "error" in row:
            problems += 1
            print(f"  ERROR     {row['error']}")
            continue
        if not row["ocr_available"]:
            print("  WARNING   tesseract is not installed: no OCR, text clues are missing")
        if not row["readable"]:
            problems += 1
            print("  PROBLEM   unreadable: no QR code and too little legible text")
        print(f"  image     {row['size']}, {row['seconds']} s")
        print(f"  QR        {'; '.join(row['qr']) if row['qr'] else 'none found'}")
        print(f"  OCR       {row['ocr_chars']} characters, confidence {row['ocr_confidence']}")
        print(f"  masked    {', '.join(row['masked']) if row['masked'] else 'nothing'}")
        print(f"  language  {row['language']}   brands: {', '.join(row['brands']) or '-'}   type: {row['scam_type']}")
        print(f"  clues     {', '.join(row['clues']) if row['clues'] else 'none'}")
        print(f"  found     {', '.join(row['indicators']) if row['indicators'] else 'no indicators'}")
        level = "no needle" if row["band"] == "new" else f"{row['risk_percent']}%"
        print(f"  result    {row['band']} ({level}), reliability {row['reliability']}")
        if args.show_text:
            print("  text      " + row["ocr_text_masked"].replace("\n", "\n            "))
    print("-" * 78)
    print(f"{len(rows)} image(s), {problems} with a problem (cannot open or unreadable)")

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"full results written to {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

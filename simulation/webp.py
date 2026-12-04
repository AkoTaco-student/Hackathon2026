"""Image policy for member submissions (mirror of app/member/js/image.js).

Two copies, two goals:
* analysis copy (OCR/QR on the hub, never stored): up to 2800 px; screenshots / QR -> LOSSLESS WebP,
  camera photos (incl. photos of letters) -> WebP q92.
* evidence copy (consent only, stored for N days): up to 1600 px; screenshots / QR lossless, photos q80.
QR detection and the classifier run on the original pixels, before any compression.
``encode_adaptive`` is the v2 single-copy policy, kept for comparison (scripts/eval_ocr.py --policy v2).
"""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps

MAX_TEXT_SIDE = 1600
MAX_PHOTO_SIDE = 1280
ANALYSIS = {"max_side": 2800, "lossy_quality": 92}
EVIDENCE = {"max_side": 1600, "lossy_quality": 80}


@dataclass
class Encoded:
    data: bytes
    mode: str          # lossless | lossy
    reason: str        # qr | text | photo
    width: int
    height: int
    original: dict


def classify(image: Image.Image) -> tuple[str, dict]:
    """Return ('text'|'photo', metrics) using the same thresholds as the browser."""
    thumb = image.convert("RGB").copy()
    thumb.thumbnail((256, 256))
    pixels = list(thumb.get_flattened_data() if hasattr(thumb, "get_flattened_data") else thumb.getdata())
    w, h = thumb.size
    colours = len({(r >> 3, g >> 3, b >> 3) for r, g, b in pixels})
    flat = 0
    for y in range(h):
        row = y * w
        for x in range(1, w):
            a, b = pixels[row + x], pixels[row + x - 1]
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2]) < 6:
                flat += 1
    flat_ratio = flat / max(1, h * (w - 1))
    kind = "text" if colours < 2500 and flat_ratio > 0.55 else "photo"
    return kind, {"colours": colours, "flat_ratio": round(flat_ratio, 3)}


def has_qr(image: Image.Image) -> bool:
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False
    gray = np.array(image.convert("L"))
    ok = cv2.QRCodeDetector().detectAndDecode(gray)[0]
    return bool(ok)


def encode_adaptive(raw: bytes) -> Encoded:
    with Image.open(io.BytesIO(raw)) as source:
        source = ImageOps.exif_transpose(source)           # EXIF is not copied: re-encoding strips metadata
        original = {"width": source.width, "height": source.height, "bytes": len(raw), "type": (source.format or "").lower()}
        image = source.convert("RGB")
    qr = has_qr(image)
    kind, metrics = classify(image)
    reason = "qr" if qr else kind
    lossless = reason in {"qr", "text"}
    limit = MAX_TEXT_SIDE if lossless else MAX_PHOTO_SIDE
    if max(image.size) > limit:
        image.thumbnail((limit, limit), Image.LANCZOS)
    out = io.BytesIO()
    if lossless:
        image.save(out, format="WEBP", lossless=True, method=4)
    else:
        image.save(out, format="WEBP", quality=80, method=4)
    original.update(metrics)
    return Encoded(out.getvalue(), "lossless" if lossless else "lossy", reason, image.width, image.height, original)


def _encode(raw: bytes, spec: dict) -> Encoded:
    with Image.open(io.BytesIO(raw)) as source:
        camera_file = (source.format or "").upper() in {"JPEG", "MPO", "HEIF"}
        source = ImageOps.exif_transpose(source)
        original = {"width": source.width, "height": source.height, "bytes": len(raw), "type": (source.format or "").lower()}
        image = source.convert("RGB")
    qr = has_qr(image)
    kind, metrics = classify(image)
    reason = "qr" if qr else ("photo" if camera_file else kind)     # camera files are photos, screenshots are PNG
    lossless = reason in {"qr", "text"}
    if max(image.size) > spec["max_side"]:
        image.thumbnail((spec["max_side"], spec["max_side"]), Image.LANCZOS)
    out = io.BytesIO()
    if lossless:
        image.save(out, format="WEBP", lossless=True, method=4)
    else:
        image.save(out, format="WEBP", quality=spec["lossy_quality"], method=4)
    original.update(metrics)
    return Encoded(out.getvalue(), "lossless" if lossless else "lossy", reason, image.width, image.height, original)


def encode_for_analysis(raw: bytes) -> Encoded:
    """The copy the hub reads (OCR, QR). Legibility first; decrypted in memory only."""
    return _encode(raw, ANALYSIS)


def encode_for_evidence(raw: bytes) -> Encoded:
    """The copy stored for TCS experts (consent only). Size first."""
    return _encode(raw, EVIDENCE)

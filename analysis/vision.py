"""Read images in memory: QR codes (incl. Swiss QR-bill), OCR with word boxes.

Nothing here writes to disk: images arrive as bytes, tesseract reads stdin and
writes stdout, OpenCV works on numpy arrays.
"""
from __future__ import annotations

import io
import shutil
import subprocess
from dataclasses import dataclass, field

from analysis.indicators import iban_valid, normalise_iban


@dataclass
class ImageReading:
    width: int = 0
    height: int = 0
    format: str = ""
    qr: list[dict] = field(default_factory=list)
    ocr_text: str = ""
    ocr_words: list[dict] = field(default_factory=list)
    ocr_available: bool = False
    ocr_confidence: float = 0.0     # mean tesseract word confidence, 0..100 (0 when OCR did not run)
    readable: bool = True           # False: no QR code and no usable text -> ask the member for a better photo
    notes: list[str] = field(default_factory=list)


# Below these, a photo with no QR code counts as unreadable (blurred, too dark, cut off).
READABLE_MIN_CONFIDENCE = 40.0
READABLE_MIN_CHARS = 15


def qr_reference_valid(reference: str) -> bool:
    """QR reference (QRR): 27 digits, last one a modulo-10 recursive check digit."""
    ref = reference.replace(" ", "")
    if len(ref) != 27 or not ref.isdigit():
        return False
    table = (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)
    carry = 0
    for digit in ref[:-1]:
        carry = table[(carry + int(digit)) % 10]
    return (10 - carry) % 10 == int(ref[-1])


def creditor_reference_valid(reference: str) -> bool:
    """ISO 11649 creditor reference (SCOR): 'RF' + 2 check digits + up to 21 characters."""
    ref = reference.replace(" ", "").upper()
    if not ref.startswith("RF") or not 5 <= len(ref) <= 25 or not ref[2:4].isdigit() or not ref.isalnum():
        return False
    digits = "".join(str(int(ch, 36)) for ch in ref[4:] + ref[:4])
    return int(digits) % 97 == 1


def parse_swiss_qr_bill(payload: str) -> dict | None:
    """Parse a Swiss QR-bill payload (SPC / 0200). Returns None if it is not one."""
    lines = payload.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if len(lines) < 31 or lines[0].strip() != "SPC":
        return None
    get = lambda i: lines[i].strip() if i < len(lines) else ""  # noqa: E731
    iban = normalise_iban(get(3))
    amount = get(18)
    qr_iban = iban[:2] in {"CH", "LI"} and iban[4:9].isdigit() and 30000 <= int(iban[4:9]) <= 31999
    reference_type, reference = get(27), get(28).replace(" ", "")
    # SIX Implementation Guidelines QR-bill v2.4: a QR-IBAN goes with a QR reference, a plain IBAN with SCOR or NON.
    if qr_iban:
        reference_ok = reference_type == "QRR" and qr_reference_valid(reference)
    elif reference_type == "SCOR":
        reference_ok = creditor_reference_valid(reference)
    else:
        reference_ok = reference_type == "NON" and not reference
    return {
        "version": get(1),
        "iban": iban,
        "iban_valid": iban_valid(iban),
        "qr_iban": qr_iban,
        "iban_ch_li": iban[:2] in {"CH", "LI"},
        "creditor": {"name": get(5), "line1": get(6), "line2": get(7), "postal_code": get(8), "town": get(9),
                     "country": get(10)},
        "amount": float(amount) if amount.replace(".", "", 1).isdigit() else None,
        "currency": get(19),
        "reference_type": reference_type,
        "reference": reference,
        "reference_ok": reference_ok,    # informative for the Desk; not scored (a payable scam bill is also valid)
        "message": get(29),
        "trailer_ok": get(30) == "EPD",
    }


def decode_qr(image_bytes: bytes) -> list[dict]:
    try:
        import cv2
        import numpy as np
    except ImportError:
        return []
    array = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_GRAYSCALE)
    if image is None:
        return []
    detector = cv2.QRCodeDetector()
    payloads: list[str] = []
    for scale in (1.0, 2.0, 0.5):
        candidate = image if scale == 1.0 else cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        try:
            ok, decoded, _points, _ = detector.detectAndDecodeMulti(candidate)
        except cv2.error:
            ok, decoded = False, []
        if ok:
            payloads.extend(d for d in decoded if d)
        if not payloads:
            try:
                single, _pts, _ = detector.detectAndDecode(candidate)
            except cv2.error:
                single = ""
            if single:
                payloads.append(single)
        if payloads:
            break
    results = []
    for payload in dict.fromkeys(payloads):
        bill = parse_swiss_qr_bill(payload)
        if bill:
            results.append({"kind": "swiss_qr_bill", "payload_preview": payload[:60], "bill": bill})
        elif payload.lower().startswith(("http://", "https://", "www.")):
            results.append({"kind": "url", "payload": payload})
        else:
            results.append({"kind": "text", "payload": payload[:500]})
    return results


def ocr(image_bytes: bytes, languages: str, timeout: float = 25.0) -> tuple[str, list[dict], bool]:
    """Tesseract via stdin/stdout. Returns (text, words with boxes, available)."""
    text, words, available, _confidence = ocr_detailed(image_bytes, languages, timeout)
    return text, words, available


def ocr_detailed(image_bytes: bytes, languages: str, timeout: float = 25.0) -> tuple[str, list[dict], bool, float]:
    """Like :func:`ocr`, plus the mean word confidence (0..100) over everything tesseract saw."""
    binary = shutil.which("tesseract")
    if not binary:
        return "", [], False, 0.0
    from PIL import Image

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    scale = 1.0
    if image.width < 1100:      # small screenshots OCR better upscaled
        scale = 1100 / image.width
        image = image.resize((int(image.width * scale), int(image.height * scale)))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    try:
        result = subprocess.run([binary, "stdin", "stdout", "-l", languages, "--psm", "3", "tsv"],
                                input=buffer.getvalue(), capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return "", [], True, 0.0
    if result.returncode != 0:
        # a missing language pack: retry with English only
        if languages != "eng":
            return ocr_detailed(image_bytes, "eng", timeout)
        return "", [], True, 0.0
    words, lines_text, current, last_key = [], [], [], None
    confidences: list[float] = []
    for row in result.stdout.decode("utf-8", "replace").splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5":
            continue
        text = cols[11].strip()
        try:
            conf = float(cols[10])
        except ValueError:
            conf = -1
        if text and conf >= 0:
            confidences.append(conf)
        if not text or conf < 30:
            continue
        key = (cols[2], cols[3], cols[4])  # block, paragraph, line
        if key != last_key and current:
            lines_text.append(" ".join(current))
            current = []
        last_key = key
        current.append(text)
        words.append({"text": text, "line_key": key, "left": int(int(cols[6]) / scale), "top": int(int(cols[7]) / scale),
                      "width": int(int(cols[8]) / scale) + 1, "height": int(int(cols[9]) / scale) + 1})
    if current:
        lines_text.append(" ".join(current))
    confidence = round(sum(confidences) / len(confidences), 1) if confidences else 0.0
    return "\n".join(lines_text), words, True, confidence


def read_image(image_bytes: bytes, ocr_enabled: bool = True, languages: str = "eng+fra+deu+ita") -> ImageReading:
    from PIL import Image

    reading = ImageReading()
    with Image.open(io.BytesIO(image_bytes)) as image:
        reading.width, reading.height, reading.format = image.width, image.height, (image.format or "").lower()
    reading.qr = decode_qr(image_bytes)
    if ocr_enabled:
        reading.ocr_text, reading.ocr_words, reading.ocr_available, reading.ocr_confidence = ocr_detailed(image_bytes, languages)
        if not reading.ocr_available:
            reading.notes.append("tesseract not installed: no OCR (brew install tesseract tesseract-lang)")
        elif not reading.qr:
            # Only OCR can tell us the photo is unusable; without OCR we cannot know, so we do not block.
            reading.readable = (reading.ocr_confidence >= READABLE_MIN_CONFIDENCE
                                and len(reading.ocr_text.strip()) >= READABLE_MIN_CHARS)
            if not reading.readable:
                reading.notes.append("unreadable photo: no QR code and too little legible text")
    return reading

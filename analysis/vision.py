"""Read untrusted images in memory: QR codes (incl. Swiss QR-bill), OCR with word boxes, key fields.

Nothing here writes to disk: images arrive as bytes, tesseract reads stdin and
writes stdout, OpenCV works on numpy arrays.

Pipeline (v3):
  load_untrusted   header-only size check before decoding (decompression bombs), format allow-list
  decode_qr        OpenCV WeChat detector when available (robust on photos), classic detector fallback,
                   several scales + a binarised try; Swiss QR-bill parsed
  ocr              document flattening for camera photos -> orientation (tesseract OSD, then a
                   confidence vote) -> contrast (CLAHE) -> text-height normalisation -> tesseract
  repair_text      OCR-typical damage fixed where a checksum or syntax proves it: IBAN (mod-97),
                   URLs broken by spaces, "http:/" -> "http://"
  fields           sender line of a chat screenshot, URLs, IBANs, amounts
"""
from __future__ import annotations

import io
import re
import shutil
import statistics
import subprocess
from dataclasses import dataclass, field

from analysis.indicators import iban_valid, normalise_iban

MAX_PIXELS = 40_000_000           # ~ 7300 x 5500; larger is refused before decoding
MAX_SIDE = 12_000
ALLOWED_FORMATS = {"PNG", "WEBP", "JPEG", "GIF", "BMP"}
ANALYSIS_MAX_SIDE = 2800


class ImageRejected(ValueError):
    """The image is refused before decoding (too many pixels, unknown format, corrupt)."""


@dataclass
class ImageReading:
    width: int = 0
    height: int = 0
    format: str = ""
    qr: list[dict] = field(default_factory=list)
    ocr_text: str = ""
    ocr_words: list[dict] = field(default_factory=list)
    ocr_available: bool = False
    ocr_confidence: float | None = None       # mean word confidence 0-100
    doc_type: str = "unknown"                  # screenshot | document_photo | photo
    rotation: int = 0                          # degrees applied before OCR
    flattened: bool = False                    # a photographed page was perspective-corrected
    repairs: list[str] = field(default_factory=list)
    fields: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------------------------- loading
def load_untrusted(data: bytes):
    """Open an untrusted image safely: format allow-list and pixel limits checked from the header only."""
    from PIL import Image, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        image = Image.open(io.BytesIO(data))
    except Image.DecompressionBombError as exc:
        raise ImageRejected("image declares too many pixels (decompression bomb)") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageRejected(f"not a readable image: {exc}") from exc
    if image.format not in ALLOWED_FORMATS:
        raise ImageRejected(f"image format {image.format} is not accepted")
    width, height = image.size
    if width <= 0 or height <= 0 or width > MAX_SIDE or height > MAX_SIDE or width * height > MAX_PIXELS:
        raise ImageRejected(f"image of {width}x{height} pixels exceeds the limit")
    try:
        image.load()
    except (OSError, Image.DecompressionBombError) as exc:
        raise ImageRejected(f"image could not be decoded: {exc}") from exc
    return image


def to_analysis_png(data: bytes, max_side: int = ANALYSIS_MAX_SIDE) -> bytes:
    """Untrusted bytes -> orientation-corrected RGB PNG, at most ``max_side`` on the long side."""
    from PIL import Image, ImageOps

    image = load_untrusted(data)
    image = ImageOps.exif_transpose(image).convert("RGB")
    if max(image.size) > max_side:
        image.thumbnail((max_side, max_side), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


# ---------------------------------------------------------------------------------------------- QR codes
def parse_swiss_qr_bill(payload: str) -> dict | None:
    """Parse a Swiss QR-bill payload (SPC / 0200). Returns None if it is not one."""
    lines = payload.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if len(lines) < 31 or lines[0].strip() != "SPC":
        return None
    get = lambda i: lines[i].strip() if i < len(lines) else ""  # noqa: E731
    iban = normalise_iban(get(3))
    amount = get(18)
    return {
        "version": get(1),
        "iban": iban,
        "iban_valid": iban_valid(iban),
        "qr_iban": iban[:2] in {"CH", "LI"} and iban[4:9].isdigit() and 30000 <= int(iban[4:9]) <= 31999,
        "creditor": {"name": get(5), "line1": get(6), "line2": get(7), "postal_code": get(8), "town": get(9),
                     "country": get(10)},
        "amount": float(amount) if amount.replace(".", "", 1).isdigit() else None,
        "currency": get(19),
        "reference_type": get(27),
        "reference": get(28),
        "message": get(29),
        "trailer_ok": get(30) == "EPD",
    }


def _qr_payloads(gray) -> list[str]:
    import cv2

    payloads: list[str] = []
    if hasattr(cv2, "wechat_qrcode_WeChatQRCode"):          # opencv-contrib: much better on photos
        try:
            decoded, _ = cv2.wechat_qrcode_WeChatQRCode().detectAndDecode(gray)
            payloads.extend(d for d in decoded if d)
        except cv2.error:
            pass
    if payloads:
        return payloads
    detector = cv2.QRCodeDetector()
    binarised = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10)
    for candidate in (gray, binarised):
        for scale in (1.0, 2.0, 0.5):
            img = candidate if scale == 1.0 else cv2.resize(candidate, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            try:
                ok, decoded, _points, _ = detector.detectAndDecodeMulti(img)
            except cv2.error:
                ok, decoded = False, []
            if ok:
                payloads.extend(d for d in decoded if d)
            if not payloads:
                try:
                    single, _pts, _ = detector.detectAndDecode(img)
                except cv2.error:
                    single = ""
                if single:
                    payloads.append(single)
            if payloads:
                return payloads
    return payloads


def decode_qr(image_bytes: bytes) -> list[dict]:
    try:
        import cv2
        import numpy as np
    except ImportError:
        return []
    gray = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        return []
    results = []
    for payload in dict.fromkeys(_qr_payloads(gray)):
        bill = parse_swiss_qr_bill(payload)
        if bill:
            results.append({"kind": "swiss_qr_bill", "payload_preview": payload[:60], "bill": bill})
        elif payload.lower().startswith(("http://", "https://", "www.")):
            results.append({"kind": "url", "payload": payload})
        else:
            results.append({"kind": "text", "payload": payload[:500]})
    return results


# ---------------------------------------------------------------------------------------------- preprocessing
def _order_quad(pts):
    import numpy as np

    pts = pts.reshape(4, 2).astype("float32")
    s, d = pts.sum(axis=1), np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], dtype="float32")


def flatten_document(gray):
    """Find a photographed page (largest 4-corner contour) and warp it flat. Returns (image, done)."""
    import cv2
    import numpy as np

    h, w = gray.shape
    scale = 900 / max(h, w) if max(h, w) > 900 else 1.0
    small = cv2.resize(gray, None, fx=scale, fy=scale) if scale != 1.0 else gray
    edges = cv2.Canny(cv2.GaussianBlur(small, (5, 5), 0), 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area_total = small.shape[0] * small.shape[1]
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        area = cv2.contourArea(contour)
        if area < 0.30 * area_total or area > 0.97 * area_total:
            continue
        approx = cv2.approxPolyDP(contour, 0.02 * cv2.arcLength(contour, True), True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue
        quad = _order_quad(approx) / scale
        tl, tr, br, bl = quad
        out_w = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
        out_h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
        if out_w < 200 or out_h < 200:
            continue
        target = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], dtype="float32")
        matrix = cv2.getPerspectiveTransform(quad, target)
        return cv2.warpPerspective(gray, matrix, (out_w, out_h), flags=cv2.INTER_CUBIC), True
    return gray, False


def _flat_ratio(gray) -> float:
    import numpy as np

    small = gray[:: max(1, gray.shape[0] // 256), :: max(1, gray.shape[1] // 256)]
    diff = np.abs(np.diff(small.astype(np.int16), axis=1))
    return float((diff < 3).mean())


def _rotate(gray, degrees: int):
    import cv2

    # tesseract OSD "Rotate: 90" = turn the image 90 degrees clockwise to make it upright
    return {0: gray, 90: cv2.rotate(gray, cv2.ROTATE_90_CLOCKWISE), 180: cv2.rotate(gray, cv2.ROTATE_180),
            270: cv2.rotate(gray, cv2.ROTATE_90_COUNTERCLOCKWISE)}[degrees]


def _png(gray) -> bytes:
    import cv2

    ok, buf = cv2.imencode(".png", gray)
    return buf.tobytes() if ok else b""


# ---------------------------------------------------------------------------------------------- tesseract
def _tesseract(png: bytes, languages: str, psm: int, timeout: float) -> tuple[list[dict], bool]:
    binary = shutil.which("tesseract")
    if not binary:
        return [], False
    try:
        result = subprocess.run([binary, "stdin", "stdout", "-l", languages, "--psm", str(psm), "tsv"],
                                input=png, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return [], True
    if result.returncode != 0:
        if languages != "eng":          # a missing language pack: retry with English only
            return _tesseract(png, "eng", psm, timeout)
        return [], True
    words = []
    for row in result.stdout.decode("utf-8", "replace").splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5" or not cols[11].strip():
            continue
        try:
            conf = float(cols[10])
        except ValueError:
            continue
        words.append({"text": cols[11].strip(), "conf": conf, "line_key": (cols[2], cols[3], cols[4]),
                      "left": int(cols[6]), "top": int(cols[7]), "width": int(cols[8]), "height": int(cols[9])})
    return words, True


def _osd_rotation(png: bytes, timeout: float) -> int | None:
    binary = shutil.which("tesseract")
    if not binary:
        return None
    try:
        result = subprocess.run([binary, "stdin", "stdout", "--psm", "0"], input=png, capture_output=True,
                                timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return None
    match = re.search(r"Rotate:\s*(\d+)", result.stdout.decode("utf-8", "replace"))
    conf = re.search(r"Orientation confidence:\s*([\d.]+)", result.stdout.decode("utf-8", "replace"))
    if match and conf and float(conf.group(1)) >= 1.5:
        return int(match.group(1)) % 360
    return None


def _score(words: list[dict]) -> float:
    good = [w for w in words if w["conf"] >= 60 and len(w["text"]) >= 2]
    return sum(len(w["text"]) for w in good) * (statistics.mean(w["conf"] for w in good) / 100 if good else 0)


def ocr_image(png: bytes, languages: str, timeout: float = 25.0) -> ImageReading:
    """OCR with preprocessing. Returns a partial ImageReading (text, words, confidence, geometry notes)."""
    reading = ImageReading()
    if not shutil.which("tesseract"):
        reading.notes.append("tesseract not installed: no OCR (brew install tesseract tesseract-lang)")
        return reading
    reading.ocr_available = True
    import cv2
    import numpy as np

    gray = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        return reading
    h0, w0 = gray.shape
    flat = _flat_ratio(gray)
    reading.doc_type = "screenshot" if flat > 0.55 else "photo"
    if reading.doc_type == "photo":
        gray, reading.flattened = flatten_document(gray)
        if reading.flattened:
            reading.doc_type = "document_photo"
            reading.notes.append("photographed page flattened (perspective corrected)")
    # orientation: tesseract OSD; if it is unsure, a sideways photo is caught by the confidence vote below
    rotation = _osd_rotation(_png(gray), timeout) or 0
    # contrast for photos (uneven light); screenshots are already clean
    if reading.doc_type != "screenshot":
        gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    # text height normalisation: tesseract is best at ~25-35 px capitals
    if max(gray.shape) < 1400:
        factor = 1400 / max(gray.shape)
        gray = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)

    def run(img, rot) -> tuple[list[dict], float]:
        words, _ = _tesseract(_png(_rotate(img, rot)), languages, 3, timeout)
        return words, _score(words)

    words, score = run(gray, rotation)
    if score < 40 and rotation == 0:                      # nearly nothing legible: try sideways
        for alt in (90, 270):
            alt_words, alt_score = run(gray, alt)
            if alt_score > max(score * 2, 40):
                words, score, rotation = alt_words, alt_score, alt
                break
    heights = sorted(w["height"] for w in words if w["conf"] >= 60 and len(w["text"]) >= 3)
    if heights:
        median_h = heights[len(heights) // 2]
        if median_h < 20:                                 # small print: upscale and read again
            factor = min(3.0, 28 / max(median_h, 1))
            bigger = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
            big_words, big_score = run(bigger, rotation)
            if big_score > score:
                words, score, gray = big_words, big_score, bigger
                reading.notes.append(f"small text upscaled x{factor:.1f}")
    reading.rotation = rotation
    if rotation:
        reading.notes.append(f"image rotated {rotation} degrees for reading")

    # map boxes back to the analysis image only when no geometry changed (used for masking regions)
    geometry_kept = not reading.flattened and rotation == 0
    sx, sy = w0 / gray.shape[1], h0 / gray.shape[0]
    kept = [w for w in words if w["conf"] >= 30]
    lines, current, last = [], [], None
    for word in kept:
        if word["line_key"] != last and current:
            lines.append(" ".join(current))
            current = []
        last = word["line_key"]
        current.append(word["text"])
        if geometry_kept:
            reading.ocr_words.append({"text": word["text"], "conf": word["conf"], "line_key": word["line_key"],
                                      "left": int(word["left"] * sx), "top": int(word["top"] * sy),
                                      "width": int(word["width"] * sx) + 1, "height": int(word["height"] * sy) + 1})
    if current:
        lines.append(" ".join(current))
    if not geometry_kept:
        reading.notes.append("word boxes not mapped back (page was rotated or flattened): image masking uses a full blur")
    reading.ocr_text = "\n".join(lines)
    confident = [w["conf"] for w in kept if len(w["text"]) >= 2]
    reading.ocr_confidence = round(statistics.mean(confident), 1) if confident else None
    upright = _rotate(gray, rotation)
    phone_like = upright.shape[0] > 1.4 * upright.shape[1]
    sender = _sender_line(words, upright.shape) if phone_like and reading.doc_type != "photo" else None
    if phone_like and reading.doc_type != "photo" and not sender:
        # chat apps often draw the sender in light text on a dark header bar: read that band inverted
        band = 255 - upright[: int(upright.shape[0] * 0.18)]
        band_words, _ = _tesseract(_png(band), languages, 6, timeout)
        sender = _sender_line(band_words, upright.shape)
    reading.fields["sender"] = sender
    return reading


# ---------------------------------------------------------------------------------------------- repairs + fields
_IBAN_CONFUSABLE = str.maketrans({"O": "0", "o": "0", "Q": "0", "D": "0", "I": "1", "l": "1", "|": "1", "i": "1",
                                  "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "G": "6"})
_DIGIT_NEIGHBOURS = {"0": "869", "1": "74", "2": "7", "3": "895", "4": "1", "5": "63", "6": "580", "7": "12",
                     "8": "0369", "9": "830"}
_IBAN_SPAN = re.compile(r"\b(CH|LI)\s?([0-9OoQDIl|iSsBZzG]{2}(?:\s?[0-9A-Za-z|]{1,4}){4,6})")


def _repair_iban(candidate: str) -> str | None:
    """Return a valid CH/LI IBAN for an OCR'd candidate, or None. Only fixes that the checksum proves unique."""
    country, rest = candidate[:2], re.sub(r"\s", "", candidate[2:])
    digits = rest.translate(_IBAN_CONFUSABLE).upper()
    if len(digits) < 19:
        return None
    digits = digits[:19]
    iban = country + digits
    if iban_valid(iban):
        return iban
    solutions = set()
    for index, char in enumerate(digits):
        for alt in _DIGIT_NEIGHBOURS.get(char, ""):
            trial = country + digits[:index] + alt + digits[index + 1:]
            if iban_valid(trial):
                solutions.add(trial)
    return solutions.pop() if len(solutions) == 1 else None


def repair_text(text: str) -> tuple[str, list[str]]:
    """Fix OCR damage only where syntax or a checksum proves the fix."""
    repairs: list[str] = []
    fixed = re.sub(r"\b(https?):/(?!/)", r"\1://", text)
    fixed = re.sub(r"\b(https?)\s*:\s*/\s*/\s*", r"\1://", fixed)
    # 'post-ch-douane . example / fr' -> 'post-ch-douane.example/fr' (only inside URL-looking runs)
    fixed = re.sub(r"(?<=[a-z0-9-])\s*\.\s+(?=(?:ch|com|net|org|info|example|io|app|li|de|fr|it|eu|online|site|xyz)\b)", ".", fixed)
    fixed = re.sub(r"(\.(?:ch|com|net|org|info|example|io|app|li|de|fr|it|eu))\s+/\s*", r"\1/", fixed)
    if fixed != text:
        repairs.append("url spacing")

    def iban_sub(match: re.Match) -> str:
        raw = match.group(0)
        # the span may run into the next word: cut it after 21 IBAN characters (CH + 19)
        count, cut = 0, len(raw)
        for index, char in enumerate(raw):
            if not char.isspace():
                count += 1
                if count == 21:
                    cut = index + 1
                    break
        if count < 21:
            return raw
        head, tail = raw[:cut], raw[cut:]
        compact = re.sub(r"\s", "", head)
        if iban_valid(compact.upper()):
            return raw
        repaired = _repair_iban(compact)
        if repaired:
            repairs.append(f"iban {compact} -> {repaired} (checksum)")
            return " ".join(repaired[i:i + 4] for i in range(0, len(repaired), 4)) + tail
        return raw

    fixed = _IBAN_SPAN.sub(iban_sub, fixed)
    return fixed, repairs


_TIME = re.compile(r"^\d{1,2}[:.]\d{2}$")


def _sender_line(words: list[dict], shape: tuple[int, int]) -> str | None:
    """Sender of a phone screenshot: the top-most real text line in the header band (skipping the clock)."""
    height = shape[0]
    lines: dict[tuple, list[dict]] = {}
    for word in words:
        if word["conf"] >= 40 and word["top"] < height * 0.18 and re.search(r"[A-Za-z0-9+]", word["text"]):
            lines.setdefault(word["line_key"], []).append(word)
    for line in sorted(lines.values(), key=lambda ws: min(w["top"] for w in ws)):
        text = " ".join(w["text"] for w in line).strip()
        if not text or _TIME.match(text) or len(re.sub(r"\W", "", text)) < 3:
            continue
        return text
    return None


def read_image(image_bytes: bytes, ocr_enabled: bool = True, languages: str = "eng+fra+deu+ita") -> ImageReading:
    """Untrusted analysis-copy bytes -> QR codes, OCR text (repaired), confidence, fields."""
    image = load_untrusted(image_bytes)
    png = image_bytes
    if image.format != "PNG":
        out = io.BytesIO()
        image.convert("RGB").save(out, format="PNG")
        png = out.getvalue()
    reading = ImageReading()
    if ocr_enabled:
        reading = ocr_image(png, languages)
        reading.ocr_text, reading.repairs = repair_text(reading.ocr_text)
    reading.width, reading.height, reading.format = image.width, image.height, (image.format or "").lower()
    reading.qr = decode_qr(png)
    from analysis import indicators as ind

    found = ind.extract(reading.ocr_text)
    reading.fields.update({
        "urls": sorted({i["value"] for i in found if i["type"] == "url"}),
        "ibans": sorted({i["value"] for i in found if i["type"] == "iban"}),
        "phones": sorted({i["value"] for i in found if i["type"] == "phone"}),
        "amounts": [a for a, _ in ind.parse_amounts(reading.ocr_text)][:5],
    })
    return reading

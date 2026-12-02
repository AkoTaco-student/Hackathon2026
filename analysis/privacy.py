"""Privacy shield: mask the member's personal data before anything reaches a model,
a log or the Desk. Scam indicators (beneficiary IBAN, sender domain/number) are kept.

Text:  names after salutations, street addresses, postcode+town, AHV/AVS numbers,
       card numbers, e-mail local parts, plus the generic secrets/internal-IP rules
       of core.sanitise.
Image: the same detectors run on OCR word boxes; matching words are blacked out
       in memory before the image is sent to the vision model.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from core.sanitise import sanitise_text

SALUTATION = re.compile(
    r"\b(?:Dear|Hello|Hi|Mr\.?|Mrs\.?|Ms\.?|Madame|Monsieur|Mme|M\.|Bonjour|Chère?|Cher|Sehr geehrte[rs]?|Liebe[rs]?|Herr|Frau|Hallo|Gentile|Caro|Cara|Egregio|Signora?|Sig\.?|Buongiorno)"
    r"[ ,]+((?:[A-ZÄÖÜÀ-Ý][\w'’-]+)(?:[ ]+[A-ZÄÖÜÀ-Ý][\w'’-]+)?)")
STREET = re.compile(
    r"\b(?:(?:Rue|Avenue|Av\.|Chemin|Ch\.|Route|Rte|Place|Boulevard|Bd|Via|Viale|Piazza|Corso)\s+(?:de\s+la\s+|de\s+l'|des\s+|du\s+|de\s+)?[A-ZÀ-Ý][\w'’-]+(?:\s+[A-ZÀ-Ý][\w'’-]+)?"
    r"|[A-ZÄÖÜ][\wäöü-]*(?:strasse|straße|gasse|weg|platz|allee|ring|rain))\s+\d{1,4}[a-z]?\b")
POSTCODE_TOWN = re.compile(r"\b(?:CH-)?[1-9]\d{3}\s+[A-ZÄÖÜÀ-Ý][\wäöüéèà'’-]+(?:\s+[A-ZÄÖÜÀ-Ý][\wäöüéèà'’-]+)?\b")
AHV = re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b")
CARD = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")
EMAIL_LOCAL = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b")


def _luhn(number: str) -> bool:
    digits = [int(d) for d in re.sub(r"\D", "", number)]
    if len(digits) < 13:
        return False
    total = 0
    for i, digit in enumerate(reversed(digits)):
        if i % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


@dataclass
class MaskResult:
    text: str
    redactions: list[str] = field(default_factory=list)
    spans: list[tuple[int, int]] = field(default_factory=list)   # spans in the ORIGINAL text


def _find_spans(text: str) -> list[tuple[int, int, str]]:
    spans: list[tuple[int, int, str]] = []
    for match in SALUTATION.finditer(text):
        spans.append((match.start(1), match.end(1), "person_name"))
    for pattern, label in ((STREET, "street_address"), (POSTCODE_TOWN, "postcode_town"), (AHV, "ahv_number")):
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end(), label))
    from analysis.indicators import IBAN_RE  # IBANs are payment rails we must keep (they are the community indicator)
    iban_spans = [(m.start(), m.end()) for m in IBAN_RE.finditer(text.upper())]
    for match in CARD.finditer(text):
        inside_iban = any(a <= match.start() < b for a, b in iban_spans)
        if _luhn(match.group(0)) and not inside_iban:
            spans.append((match.start(), match.end(), "card_number"))
    for match in EMAIL_LOCAL.finditer(text):
        spans.append((match.start(1), match.end(1), "email_local_part"))
    spans.sort()
    merged: list[tuple[int, int, str]] = []
    for start, end, label in spans:
        if merged and start < merged[-1][1]:
            prev = merged[-1]
            merged[-1] = (prev[0], max(prev[1], end), prev[2])
        else:
            merged.append((start, end, label))
    return merged


PLACEHOLDER = {"person_name": "[NAME]", "street_address": "[ADDRESS]", "postcode_town": "[PLACE]",
               "ahv_number": "[AHV]", "card_number": "[CARD]", "email_local_part": "[USER]"}


def mask_text(text: str) -> MaskResult:
    if not text:
        return MaskResult("")
    spans = _find_spans(text)
    parts, last = [], 0
    for start, end, label in spans:
        parts.append(text[last:start])
        parts.append(PLACEHOLDER[label])
        last = end
    parts.append(text[last:])
    masked, generic = sanitise_text("".join(parts))
    return MaskResult(masked, sorted({label for _, _, label in spans} | set(generic)), [(s, e) for s, e, _ in spans])


def mask_image(image_bytes: bytes, words: list[dict]) -> tuple[bytes, int]:
    """Black out OCR words that overlap personal-data spans. Returns (PNG bytes, n_masked)."""
    from PIL import Image, ImageDraw

    if not words:
        return image_bytes, 0
    lines: dict[tuple, list[dict]] = {}
    for word in words:
        lines.setdefault(word["line_key"], []).append(word)
    boxes = []
    for line_words in lines.values():
        text, offsets = "", []
        for word in line_words:
            if text:
                text += " "
            offsets.append((len(text), len(text) + len(word["text"]), word))
            text += word["text"]
        for start, end, _label in _find_spans(text):
            for w_start, w_end, word in offsets:
                if w_start < end and w_end > start:
                    boxes.append(word)
    if not boxes:
        return image_bytes, 0
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    draw = ImageDraw.Draw(image)
    for word in boxes:
        pad = 2
        draw.rectangle([word["left"] - pad, word["top"] - pad, word["left"] + word["width"] + pad,
                        word["top"] + word["height"] + pad], fill=(0, 0, 0))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue(), len(boxes)

"""Privacy shield: mask the member's personal data before anything reaches a model,
a log or the Desk. Scam indicators (beneficiary IBAN, sender domain/number) are kept.

Text:  names after salutations and before/after sign-offs, street addresses, postcode+town,
       AHV/AVS numbers, card numbers, e-mail local parts, the member's own phone number
       ("call me on…"; a scammer's number stays visible), birth dates, plus the generic
       secrets/internal-IP rules of core.sanitise. Measured by scripts/benchmark.py masking.
Image: the same detectors run on OCR word boxes; matching words are blacked out
       in memory before the image is sent to the vision model.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from core.sanitise import sanitise_text

_NAME = r"[A-ZÄÖÜÀ-Ý][\w'’-]+"
SALUTATION = re.compile(
    r"\b(?:Dear|Hello|Hi|Mr\.?|Mrs\.?|Ms\.?|Madame|Monsieur|Mme|M\.|Bonjour|Chère?|Cher|Sehr geehrte[rs]?|Liebe[rs]?|Herr|Frau|Hallo|Gentile|Caro|Cara|Egregio|Signora?|Sig\.?|Buongiorno)"
    r"[ ,]+(?:(?:Herr|Frau|Mr\.?|Mrs\.?|Ms\.?|Dr\.?|Prof\.?|Monsieur|Madame|Signora?|Sig\.?)[ ]+)*"
    r"(" + _NAME + r"(?:[ ]+" + _NAME + r"){0,2})")
INTRO = re.compile(
    r"(?i:my name is|i am|i'm|it's|this is|je m'appelle|je suis|ici|c'est|mein name ist|ich bin|hier ist|hier spricht|"
    r"mi chiamo|sono|from:|von:|de:|da:|my (?:daughter|son|husband|wife|neighbour|neighbor|mother|father)|"
    r"ma (?:fille|voisine|mère)|mon (?:fils|mari|voisin|père)|meine (?:Tochter|Frau|Nachbarin|Mutter)|mein (?:Sohn|Mann|Nachbar|Vater)|"
    r"mia (?:figlia|moglie|madre)|mio (?:figlio|marito|padre)|order for)"
    r"[ ,:]+(?:(?:Herr|Frau|Mr\.?|Mrs\.?|Ms\.?|Dr\.?|Mme|M\.|Monsieur|Madame|Signora?|Sig\.?)[ ]+)*"
    r"(" + _NAME + r"(?:[ ]+" + _NAME + r")?)(?=[ ,.;:<(\n!?]|$)")
SIGN_OFF = re.compile(
    r"(?i:regards|best wishes|kind regards|best|thanks|thank you|cordialement|salutations|bien à vous|amitiés|merci|grüsse|grüße|"
    r"gruss|liebe grüsse|danke|saluti|cordiali saluti|grazie|sincerely|cheers)[ ]*[,\n][ \n]*(" + _NAME + r"(?:[ ]+" + _NAME + r")?)")
OWN_PHONE = re.compile(
    r"(?i:call me(?: back)?(?: on| at)?|my (?:phone |mobile |own )?(?:number|mobile|phone)(?: is)?|reach me (?:on|at)|reply to [\w ]{0,20}? on|"
    r"my own number|rappelez[- ]moi(?: au)?|"
    r"appelez[- ]moi(?: au)?|mon (?:numéro|natel|portable)(?: est)?|rufen Sie mich(?: auf| unter)?|meine (?:Nummer|Natelnummer)(?: ist)?|"
    r"mi richiami(?: al)?|il mio numero(?: è)?)[ :]*((?:\+|00)?\d[\d ]{7,16}\d)")
MONTHS = (r"(?:jan(?:uary|vier|uar)?|feb(?:ruary|ruar)?|févr(?:ier)?|mar(?:ch|s|z)?|märz|apr(?:il|ile)?|avr(?:il)?|ma[iy]|mai|juin|"
          r"jun[ei]?|juil(?:let)?|jul[iy]?|aug(?:ust)?|août|sep(?:tember|tembre)?|oct(?:ober|obre)?|okt(?:ober)?|nov(?:ember|embre)?|"
          r"dec(?:ember)?|déc(?:embre)?|dez(?:ember)?|gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|"
          r"novembre|dicembre)")
BIRTHDATE_WORDS = re.compile(r"(?i)\b(?:[0-3]?\d\.?\s+" + MONTHS + r"\.?\s+(?:19\d{2}|200\d|201[0-5])|" + MONTHS +
                             r"\.?\s+[0-3]?\d,?\s+(?:19\d{2}|200\d|201[0-5]))\b")
BIRTHDATE = re.compile(r"\b(?:0?[1-9]|[12]\d|3[01])[./](?:0?[1-9]|1[0-2])[./](?:19\d{2}|200\d|201[0-5])\b")
STREET = re.compile(
    r"\b(?:(?:Rue|Avenue|Av\.|Chemin|Ch\.|Route|Rte|Place|Boulevard|Bd|Via|Viale|Piazza|Corso)\s+(?:de\s+la\s+|de\s+l'|des\s+|du\s+|de\s+)?[A-ZÀ-Ý][\w'’-]+(?:\s+[A-ZÀ-Ý][\w'’-]+)?"
    r"|[A-ZÄÖÜ][\wäöü-]*(?:strasse|straße|gasse|weg|platz|allee|ring|rain))\s+\d{1,4}[a-z]?\b")
POSTCODE_TOWN = re.compile(r"\b(?:CH-)?[1-9]\d{3}\s+(?:St\.\s+)?[A-ZÄÖÜÀ-Ý][\wäöüéèà'’-]+(?:\s+[A-ZÄÖÜÀ-Ý][\wäöüéèà'’-]+)?\b")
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


_ORG_WORDS: set[str] | None = None


def _org_words() -> set[str]:
    """Organisation names must never be masked as a person ("This is PostFinance security")."""
    global _ORG_WORDS
    if _ORG_WORDS is None:
        import json
        from pathlib import Path

        words: set[str] = {"tcs", "apple", "microsoft", "google", "amazon", "netflix", "dhl", "hsbc", "revolut", "paypal", "bank", "police",
                           "support", "swisscom", "sunrise", "salt", "migros", "coop", "raiffeisen",
                           # family words are not names, and they are what the "Hi Mum, new number" scam rule looks for
                           "mum", "mom", "mama", "mami", "mamma", "maman", "dad", "papa", "papi", "nonna", "nonno", "oma", "opa",
                           "grandma", "grandpa", "mamie", "papy", "customer", "client", "kunde", "cliente", "team", "service"}
        try:
            data = json.loads((Path(__file__).resolve().parents[1] / "config" / "official_channels.json").read_text(encoding="utf-8"))
            for org in data.get("organisations", []):
                names = [org.get("id", "")] + list(org.get("aliases", []))
                name = org.get("name")
                names += list(name.values()) if isinstance(name, dict) else [name or ""]
                for n in names:
                    words.update(w.lower() for w in str(n).replace(".", " ").split())
        except (OSError, ValueError):
            pass
        _ORG_WORDS = words
    return _ORG_WORDS


def _is_org(name: str) -> bool:
    return any(w.lower().strip("'’-") in _org_words() for w in name.split())


def _find_spans(text: str) -> list[tuple[int, int, str]]:
    from analysis.indicators import IBAN_RE  # IBANs are payment rails we must keep (they are the community indicator)
    iban_spans = [(m.start(), m.end()) for m in IBAN_RE.finditer(text.upper())]
    in_iban = lambda pos: any(a <= pos < b for a, b in iban_spans)  # noqa: E731
    spans: list[tuple[int, int, str]] = []
    for pattern, label in ((SALUTATION, "person_name"), (INTRO, "person_name"), (SIGN_OFF, "person_name"), (OWN_PHONE, "own_phone")):
        for match in pattern.finditer(text):
            if label == "person_name" and _is_org(match.group(1)):
                continue
            spans.append((match.start(1), match.end(1), label))
    for pattern, label in ((STREET, "street_address"), (POSTCODE_TOWN, "postcode_town"), (AHV, "ahv_number"),
                           (BIRTHDATE, "birth_date"), (BIRTHDATE_WORDS, "birth_date")):
        for match in pattern.finditer(text):
            if not in_iban(match.start()):
                spans.append((match.start(), match.end(), label))
    for match in CARD.finditer(text):
        if _luhn(match.group(0)) and not in_iban(match.start()):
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
               "ahv_number": "[AHV]", "card_number": "[CARD]", "email_local_part": "[USER]", "own_phone": "[PHONE]",
               "birth_date": "[DATE]"}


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

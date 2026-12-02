"""Indicator extraction and normalisation (IBAN, URL/domain, phone, e-mail, amounts)."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

IBAN_RE = re.compile(r"\b([A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?)\b")
URL_RE = re.compile(r"\b((?:https?://|www\.)[^\s<>\"']+|[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:ch|com|net|org|info|xyz|top|online|site|example|li|de|fr|it|eu|io|co|app|shop|click|link|live)(?:/[^\s<>\"']*)?)", re.I)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b")
PHONE_RE = re.compile(r"(?<![\d.])(?:\+|00)?(?:41|33|49|39|44|234|1)?[ ./-]?\(?0?\d{2}\)?(?:[ ./-]?\d{2,3}){3,4}(?![\d.])")
AMOUNT_RE = re.compile(r"(?:\b(CHF|EUR|SFr\.?|Fr\.|Fr\b|€)\s?(\d{1,6}(?:[.,]\d{2})?)(?![\d])|(?<![\d\w.,])(\d{1,6}(?:[.,]\d{2})?)\s?(CHF\b|EUR\b|Fr\.|Fr\b|€)(?![a-zA-Z]))", re.I)


def iban_valid(iban: str) -> bool:
    value = iban.replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}", value):
        return False
    rearranged = value[4:] + value[:4]
    digits = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(digits) % 97 == 1


def normalise_iban(value: str) -> str:
    return value.replace(" ", "").upper()


def normalise_host(value: str) -> str:
    text = value.strip()
    if "://" not in text:
        text = "//" + text
    host = (urlsplit(text).hostname or "").lower().strip(".")
    return host[4:] if host.startswith("www.") else host


def normalise_phone(value: str) -> str | None:
    digits = re.sub(r"[^\d+]", "", value)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if digits.startswith("0") and len(digits) == 10:
        digits = "+41" + digits[1:]
    if not digits.startswith("+"):
        return None
    return digits if 10 <= len(digits) <= 15 else None


def parse_amounts(text: str) -> list[tuple[float, str]]:
    found = []
    for match in AMOUNT_RE.finditer(text):
        currency = (match.group(1) or match.group(4) or "").upper().replace("SFR", "CHF").replace("FR.", "CHF").replace("FR", "CHF").replace("€", "EUR")
        number = (match.group(2) or match.group(3)).replace(",", ".")
        try:
            found.append((float(number), currency or "CHF"))
        except ValueError:
            continue
    return found


def extract(text: str) -> list[dict]:
    """Return indicators [{type, value, display}] found in free text."""
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str, display: str | None = None) -> None:
        key = (kind, value)
        if value and key not in seen:
            seen.add(key)
            out.append({"type": kind, "value": value, "display": display or value})

    for match in IBAN_RE.finditer(text.upper()):
        iban = normalise_iban(match.group(1))
        if iban_valid(iban):
            add("iban", iban, match.group(1))
    for match in EMAIL_RE.finditer(text):
        add("email", match.group(0).lower())
        add("domain", normalise_host(match.group(1)))
    emails = {m.group(0).lower() for m in EMAIL_RE.finditer(text)}
    for match in URL_RE.finditer(text):
        raw = match.group(1).rstrip(".,;:!?)")
        if any(raw.lower() in email for email in emails):
            continue
        host = normalise_host(raw)
        if not host or "." not in host:
            continue
        if "/" in raw.split("//")[-1] or raw.lower().startswith(("http", "www")):
            add("url", raw if "://" in raw else "https://" + raw, raw)
        add("domain", host)
    for match in PHONE_RE.finditer(text):
        phone = normalise_phone(match.group(0))
        if phone:
            add("phone", phone, match.group(0).strip())
    return out

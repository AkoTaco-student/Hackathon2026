"""Image clues that feed the decision engine: QR-bill vs printed text, lookalike hosts, unreadable photos.

The pipeline only produces clues (tactics); the percentage stays with analysis.decision.
"""
from __future__ import annotations

import io
import json
import shutil

import pytest
from PIL import Image, ImageDraw, ImageFont

from analysis.channels import Channels
from analysis.decision import decide, fingerprint
from analysis.signals import extract_signals
from analysis.vision import (creditor_reference_valid, ocr, parse_swiss_qr_bill, qr_reference_valid, read_image)
from core.config import ROOT
from simulation.media import qr_image, swiss_qr_payload

CONFIG = json.loads((ROOT / "config" / "decision.json").read_text(encoding="utf-8"))
CHANNELS = Channels.load(ROOT / "config" / "official_channels.json")
needs_ocr = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")

QR_IBAN = "CH4431999123000889012"            # example QR-IBAN from the SIX guidelines
OTHER_IBAN = "CH93 0076 2011 6238 5295 7"    # a different, valid Swiss IBAN
CREDITOR = {"name": "Muster Treuhand AG", "street": "Bahnhofstrasse", "number": "7", "postal": "8001", "town": "Zürich"}


def letter(lines: list[str], qr_payload: str | None = None) -> bytes:
    page = Image.new("RGB", (1400, 1500), "white")
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=34)
    y = 60
    for line in lines:
        draw.text((80, y), line, fill="black", font=font)
        y += 60
    if qr_payload:
        page.paste(qr_image(qr_payload, module_px=8), (80, 760))
    out = io.BytesIO()
    page.save(out, format="PNG")
    return out.getvalue()


def tactics_for(text: str = "", image: bytes | None = None) -> tuple[set[str], dict]:
    reading = read_image(image) if image else None
    signals = extract_signals(text, "", reading.ocr_text if reading else "", reading.qr if reading else [], "letter",
                              CHANNELS, CONFIG)
    fp = fingerprint(signals, CONFIG["campaigns"]["strong_indicators"])
    return {t["name"] for t in signals["tactics"]}, decide(signals, fp, {}, CONFIG, CHANNELS, "en")


def test_reference_check_digits():
    assert qr_reference_valid("21 00000 00003 13947 14300 09017")
    assert not qr_reference_valid("21 00000 00003 13947 14300 09018")
    assert creditor_reference_valid("RF18 5390 0754 7034")
    assert not creditor_reference_valid("RF19 5390 0754 7034")


def test_bill_parser_reports_reference_and_country():
    lines = swiss_qr_payload(QR_IBAN, CREDITOR, 120.0).split("\n")
    lines[27], lines[28] = "QRR", "210000000003139471430009017"
    bill = parse_swiss_qr_bill("\n".join(lines))
    assert bill["reference_ok"] and bill["iban_ch_li"] and bill["qr_iban"]
    # a QR-IBAN without a QR reference does not follow the standard
    assert parse_swiss_qr_bill(swiss_qr_payload(QR_IBAN, CREDITOR, 120.0))["reference_ok"] is False
    foreign = parse_swiss_qr_bill(swiss_qr_payload("DE89370400440532013000", CREDITOR, 120.0))
    assert foreign["iban_ch_li"] is False and foreign["reference_ok"] is True


def test_ocr_keeps_its_three_value_contract():
    assert len(ocr(letter(["Rechnung"]), "eng")) == 3


@needs_ocr
def test_qr_code_paying_another_account_than_printed():
    image = letter(["Muster Treuhand AG", "Rechnung Nr. 2026-118", "Betrag: CHF 120.00", f"IBAN: {OTHER_IBAN}",
                    "Zahlbar innert 10 Tagen"], swiss_qr_payload(QR_IBAN, CREDITOR, 120.0))
    names, assessment = tactics_for(image=image)
    assert "qr_bill_iban_mismatch" in names and "qr_bill_amount_mismatch" not in names
    assert assessment["band"] == "very_likely_scam"
    assert assessment["reasons"][0]["key"] == "qr_bill_iban_mismatch"


@needs_ocr
def test_matching_qr_bill_raises_no_mismatch():
    image = letter(["Muster Treuhand AG", "Rechnung Nr. 2026-118", "Betrag: CHF 120.00",
                    "IBAN: CH44 3199 9123 0008 8901 2"], swiss_qr_payload(QR_IBAN, CREDITOR, 120.0))
    names, assessment = tactics_for(image=image)
    assert "qr_bill_iban_mismatch" not in names and "qr_bill_amount_mismatch" not in names
    assert assessment["band"] != "very_likely_scam"


@needs_ocr
def test_amount_in_code_differs_from_text():
    image = letter(["Muster Treuhand AG", "Rechnung", "Betrag: CHF 120.00"], swiss_qr_payload(QR_IBAN, CREDITOR, 890.0))
    names, _ = tactics_for(image=image)
    assert "qr_bill_amount_mismatch" in names and "qr_bill_iban_mismatch" not in names


def test_mismatch_also_works_on_pasted_text():
    reading_qr = [{"kind": "swiss_qr_bill", "payload_preview": "", "bill": parse_swiss_qr_bill(swiss_qr_payload(QR_IBAN, CREDITOR, 50.0))}]
    signals = extract_signals(f"Please pay CHF 50.00 to {OTHER_IBAN}", "", "", reading_qr, "letter", CHANNELS, CONFIG)
    assert "qr_bill_iban_mismatch" in {t["name"] for t in signals["tactics"]}


@pytest.mark.parametrize("host, expected", [
    ("p0st-ch.info", True),          # digit swapped for a letter
    ("twlnt.ch", True),              # one typo away from twint.ch
    ("postfinanse.ch", True),        # one typo away from postfinance.ch
    ("post.ch", False),              # the real one
    ("twint.ch", False),
    ("point.ch", False),             # an ordinary word, two letters away
    ("example.org", False),
])
def test_lookalike_hosts(host, expected):
    signals = extract_signals(f"Please confirm at https://{host}/login", "", "", [], "sms", CHANNELS, CONFIG)
    assert ("lookalike_domain" in {t["name"] for t in signals["tactics"]}) is expected


@needs_ocr
def test_unreadable_photo_is_flagged_but_qr_only_is_fine():
    blank = Image.new("RGB", (500, 500), "white")
    out = io.BytesIO()
    blank.save(out, format="PNG")
    reading = read_image(out.getvalue())
    assert reading.readable is False and reading.ocr_confidence == 0.0

    qr_only = io.BytesIO()
    qr_image("https://parkpay-ch.example/zone4", module_px=8).save(qr_only, format="PNG")
    assert read_image(qr_only.getvalue()).readable is True

    text_page = read_image(letter(["Sehr geehrte Kundin", "Ihre Rechnung ist offen", "Bitte bezahlen Sie CHF 45.00"]))
    assert text_page.readable is True and text_page.ocr_confidence >= 40

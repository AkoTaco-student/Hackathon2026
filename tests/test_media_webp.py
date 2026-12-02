"""Adaptive WebP: QR / text lossless (still decodable), photos lossy; QR-bill survives the pipeline."""
from __future__ import annotations

from datetime import datetime

from analysis.vision import read_image
from simulation.media import render
from simulation.webp import encode_adaptive

NOW = datetime(2026, 12, 1, 10, 0)


def test_qr_sticker_photo_is_lossless_and_decodes():
    png = render({"generator": "qr_sticker", "qr": "https://twint-parking-pay.example/zone4", "seed": 3}, NOW)
    encoded = encode_adaptive(png)
    assert encoded.mode == "lossless" and encoded.reason == "qr"
    reading = read_image(encoded.data, False, "eng")
    assert reading.qr and reading.qr[0]["payload"] == "https://twint-parking-pay.example/zone4"


def test_screenshot_is_lossless():
    png = render({"generator": "sms", "sender": "+41 79 000 00 00", "text": "Pay CHF 2.95 now"}, NOW)
    assert encode_adaptive(png).mode == "lossless"


def test_photo_is_lossy_and_smaller():
    png = render({"generator": "photo_flyer", "title": "WIN", "text": "You won a phone", "seed": 5}, NOW)
    encoded = encode_adaptive(png)
    assert encoded.mode == "lossy" and len(encoded.data) < len(png) / 5


def test_swiss_qr_bill_letter_roundtrip():
    spec = {"generator": "letter", "text": "Bitte bezahlen.", "subject": "Rechnung",
            "qr_bill": {"iban": "CH44 3199 9123 0008 8901 2", "amount": 48.5,
                        "creditor": {"name": "PL Inkasso Services GmbH", "street": "X", "number": "1", "postal": "8600", "town": "Dübendorf"}}}
    encoded = encode_adaptive(render(spec, NOW))
    assert encoded.mode == "lossless"
    bills = [q for q in read_image(encoded.data, False, "eng").qr if q["kind"] == "swiss_qr_bill"]
    assert bills and bills[0]["bill"]["iban"] == "CH4431999123000889012" and bills[0]["bill"]["amount"] == 48.5

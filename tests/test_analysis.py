"""Decision engine: meter bands, NEW, 'never safe', privacy masking keeps payment rails."""
from __future__ import annotations

import json

import pytest

from analysis.channels import Channels
from analysis.decision import decide, fingerprint
from analysis.indicators import extract, parse_amounts
from analysis.privacy import mask_text
from analysis.signals import extract_signals
from analysis.vision import parse_swiss_qr_bill
from core.config import ROOT

CONFIG = json.loads((ROOT / "config" / "decision.json").read_text())
CHANNELS = Channels.load(ROOT / "config" / "official_channels.json")


def assess(text: str, channel: str = "sms", community: dict | None = None, lang: str = "en") -> dict:
    signals = extract_signals(text, "", "", [], channel, CHANNELS, CONFIG)
    fp = fingerprint(signals, CONFIG["campaigns"]["strong_indicators"])
    return decide(signals, fp, community or {}, CONFIG, CHANNELS, lang)


@pytest.mark.parametrize("text, band", [
    ("Swiss Post: your parcel is held at customs. Pay CHF 2.95 at https://post-ch-douane.example/pay", "very_likely_scam"),
    ("Café du Lac: your table for 4 is confirmed for Friday 19:30.", "no_indications"),
    ("Hello! Earn 300 CHF per day liking videos, contact our recruiter +41 76 555 12 34, places are limited.", "new"),
    ("Hi mum, my phone broke, this is my new number +41 78 222 33 44, text me on WhatsApp", "new"),
    ("The police called: my money is at risk and I must move my savings to a safe account", "very_likely_scam"),
])
def test_bands(text, band):
    assert assess(text)["band"] == band


def test_new_has_no_needle_and_needs_expert():
    a = assess("Hello! Earn 300 CHF per day liking videos, contact our recruiter +41 76 555 12 34, places are limited.")
    assert a["band"] == "new" and a["show_needle"] is False and a["needs_expert"] is True


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_meter_never_says_safe(lang):
    for band, texts in CONFIG["band_text"].items():
        for field in ("title", "explain", "action"):
            value = texts[field][lang].lower()
            assert "safe" not in value.replace("unsafe", "") or "never 'safe'" in value or "jamais" in value
            assert "sûr" not in value or "jamais" in value


def test_official_domain_dampens():
    genuine = assess("Die Post: Ihre Sendung wird heute zugestellt. Sendungsverfolgung: https://www.post.ch/sendungen")
    assert genuine["band"] == "no_indications"


def test_known_indicator_raises_score():
    text = "New job: earn 300 CHF per day, write to +41 76 555 12 34"
    before = assess(text)
    signals = extract_signals(text, "", "", [], "sms", CHANNELS, CONFIG)
    phone = next(i for i in signals["indicators"] if i["type"] == "phone")
    after = assess(text, community={"known_scam_indicators": [phone]})
    assert after["risk_percent"] > before["risk_percent"] and after["band"] == "very_likely_scam"


def test_iban_survives_masking_but_cards_do_not():
    result = mask_text("Pay to IBAN CH44 3199 9123 0008 8901 2, card 4111 1111 1111 1111 please")
    assert "CH44 3199 9123 0008 8901 2" in result.text and "4111" not in result.text
    assert extract(result.text)[0]["value"] == "CH4431999123000889012"


def test_amounts_do_not_match_words():
    assert parse_amounts("pay to CH93 0076 2011 6238 5295 7 from now") == []
    assert parse_amounts("Payez 1.95 CHF") == [(1.95, "CHF")]


def test_swiss_qr_bill_parser():
    payload = "\n".join(["SPC", "0200", "1", "CH4431999123000889012", "S", "PL Inkasso", "Weg", "1", "8600", "Dübendorf", "CH",
                         "", "", "", "", "", "", "", "48.50", "CHF", "", "", "", "", "", "", "", "NON", "", "", "EPD"])
    bill = parse_swiss_qr_bill(payload)
    assert bill["iban_valid"] and bill["qr_iban"] and bill["amount"] == 48.5 and bill["creditor"]["name"] == "PL Inkasso"

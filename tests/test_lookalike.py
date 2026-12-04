"""Look-alike domain detection (digit swaps, homoglyphs, typos, embedded official domains)."""
from __future__ import annotations

import pytest

from analysis.channels import Channels
from analysis.lookalike import check_host, damerau, skeletons
from core.config import ROOT

CHANNELS = Channels.load(ROOT / "config" / "official_channels.json")


@pytest.mark.parametrize("host, kind, org", [
    ("p0st.ch", "homoglyph", "swiss-post"),            # 4-letter brand: caught although too short for typo matching
    ("p0stfinance.ch", "homoglyph", "postfinance"),
    ("tw1nt.ch", "homoglyph", "twint"),                # '1' read as 'i'
    ("xn--pst-sed.ch", "homoglyph", "swiss-post"),     # Cyrillic 'о' in punycode
    ("twlnt.ch", "typo", "twint"),
    ("twnit.ch", "typo", "twint"),                     # transposition = one edit
    ("postfinnance.ch", "typo", "postfinance"),
    ("post.ch.secure-pay.example", "embedded", "swiss-post"),
    ("post-ch-douane.example", "embedded", "swiss-post"),
    ("twint.cc", "tld_swap", "twint"),
    ("tcs-renouvellement.example", "brand_token", "tcs"),
    ("twint-refund.example", "brand_token", "twint"),
])
def test_detects(host, kind, org):
    hit = check_host(host, CHANNELS)
    assert hit is not None and (hit.kind, hit.org_id) == (kind, org)


@pytest.mark.parametrize("host", ["post.ch", "www.post.ch", "twint.ch", "postal-museum.ch", "posteo.de", "sbb.ch", "google.com"])
def test_genuine_or_unrelated_hosts_pass(host):
    assert check_host(host, CHANNELS) is None


def test_ocr_flag_is_carried():
    assert check_host("p0st.ch", CHANNELS, from_ocr=True).from_ocr is True


def test_helpers():
    assert "twint" in skeletons("tw1nt") and "post" in skeletons("p0st") and "mail" in skeletons("rnail")
    assert damerau("twnit", "twint") == 1

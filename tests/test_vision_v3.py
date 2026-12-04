"""Image reader v3: decompression-bomb guard, checksum-proven repairs, degraded photos."""
from __future__ import annotations

import io
import shutil
from datetime import datetime

import pytest
from PIL import Image

from analysis import indicators as ind
from analysis.vision import ImageRejected, load_untrusted, read_image, repair_text
from simulation.degrade import degrade
from simulation.media import render
from simulation.webp import encode_for_analysis, encode_for_evidence


def _png_declaring(width: int, height: int) -> bytes:
    """A few hundred bytes that claim to be a huge image (classic decompression bomb shape)."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    header = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"\x00" * 64)) + chunk(b"IEND", b"")


def test_pixel_bomb_is_refused_before_decoding():
    bomb = _png_declaring(30000, 30000)
    assert len(bomb) < 500
    with pytest.raises(ImageRejected):
        load_untrusted(bomb)


def test_unknown_format_is_refused():
    with pytest.raises(ImageRejected):
        load_untrusted(b"%PDF-1.7 not an image")


@pytest.mark.parametrize("text, expected", [
    ("pay CH93 OO76 2O11 6238 5295 7 now", "CH9300762011623852957"),      # letter O read for zero
    ("pay CH93 0076 2011 6238 5295 1 now", "CH9300762011623852957"),      # one misread digit, unique fix
])
def test_iban_repair_is_checksum_proven(text, expected):
    fixed, repairs = repair_text(text)
    assert repairs and expected in {i["value"] for i in ind.extract(fixed) if i["type"] == "iban"}


def test_valid_iban_is_left_alone():
    assert repair_text("CH93 0076 2011 6238 5295 7")[1] == []


def test_two_copies_policy():
    flyer = Image.open(io.BytesIO(render({"generator": "photo_flyer", "title": "WIN", "text": "You won a phone", "seed": 5},
                                         datetime(2026, 12, 4))))
    out = io.BytesIO()
    flyer.resize((3200, 2400)).save(out, format="PNG")              # a 7.7-megapixel phone photo
    png = out.getvalue()
    analysis, evidence = encode_for_analysis(png), encode_for_evidence(png)
    assert analysis.mode == evidence.mode == "lossy"
    assert max(analysis.width, analysis.height) > max(evidence.width, evidence.height)   # sharper copy for OCR
    assert len(evidence.data) < len(analysis.data)


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")
def test_sideways_camera_photo_of_a_letter_is_read():
    spec = {"generator": "letter", "subject": "Mahnung", "text": "Bitte zahlen Sie auf CH93 0076 2011 6238 5295 7 innert 5 Tagen.",
            "sender": {"name": "Inkasso"}, "recipient": {}}
    photo = degrade(render(spec, datetime(2026, 12, 4)), "rotated", seed=3)
    reading = read_image(encode_for_analysis(photo).data, True, "deu+eng")
    assert reading.rotation in {90, 270}
    assert "CH9300762011623852957" in {i["value"] for i in ind.extract(reading.ocr_text) if i["type"] == "iban"}

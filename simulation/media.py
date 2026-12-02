"""Render synthetic scam evidence with Pillow (real, decodable QR codes and Swiss QR-bills).

Every picture carries a small "SYNTHETIC TEST SAMPLE" mark. Domains use
``.example``; QR-bill IBANs are checksum-valid test values.

Generators: sms, whatsapp, email, letter (with Swiss QR-bill), webpage,
qr_sticker (photo of a parking-meter sticker), photo_flyer (lossy photo case).
"""
from __future__ import annotations

import io
import random
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SANS = ["/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"]
BOLD = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]
MONO = ["/System/Library/Fonts/Menlo.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf"]


def _font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont:
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        words, line = paragraph.split(" "), ""
        for word in words:
            trial = (line + " " + word).strip()
            if draw.textlength(trial, font=font) <= width:
                line = trial
            else:
                if line:
                    lines.append(line)
                line = word
        lines.append(line)
    return lines


def _mark(img: Image.Image) -> None:
    d = ImageDraw.Draw(img)
    f = _font(SANS, max(11, img.width // 60))
    text = "SYNTHETIC TEST SAMPLE · Swiss Sentinel"
    w = d.textlength(text, font=f)
    d.text((img.width - w - 10, img.height - f.size - 8), text, fill=(150, 150, 150), font=f)


def _png(img: Image.Image) -> bytes:
    _mark(img)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


# ---------------------------------------------------------------- QR codes
def qr_image(payload: str, module_px: int = 6, swiss_cross: bool = False) -> Image.Image:
    import cv2

    params = cv2.QRCodeEncoder.Params()
    params.correction_level = cv2.QRCodeEncoder_CORRECT_LEVEL_M
    matrix = cv2.QRCodeEncoder.create(params).encode(payload)
    size = matrix.shape[0]
    img = Image.fromarray(matrix).convert("RGB").resize((size * module_px, size * module_px), Image.NEAREST)
    border = 4 * module_px
    canvas = Image.new("RGB", (img.width + 2 * border, img.height + 2 * border), "white")
    canvas.paste(img, (border, border))
    if swiss_cross:
        d = ImageDraw.Draw(canvas)
        c, s = canvas.width // 2, max(14, canvas.width // 7)
        d.rectangle([c - s // 2 - 3, c - s // 2 - 3, c + s // 2 + 3, c + s // 2 + 3], fill="white")
        d.rectangle([c - s // 2, c - s // 2, c + s // 2, c + s // 2], fill="black")
        arm, thick = int(s * 0.32), max(2, int(s * 0.12))
        d.rectangle([c - arm, c - thick, c + arm, c + thick], fill="white")
        d.rectangle([c - thick, c - arm, c + thick, c + arm], fill="white")
    return canvas


def swiss_qr_payload(iban: str, creditor: dict, amount: float | None, currency: str = "CHF",
                     debtor: dict | None = None, message: str = "") -> str:
    def address(a: dict | None) -> list[str]:
        if not a:
            return [""] * 7
        return ["S", a.get("name", ""), a.get("street", ""), a.get("number", ""), a.get("postal", ""), a.get("town", ""),
                a.get("country", "CH")]
    lines = ["SPC", "0200", "1", iban.replace(" ", "")] + address(creditor) + [""] * 7 + \
            [f"{amount:.2f}" if amount is not None else "", currency] + address(debtor) + ["NON", "", message, "EPD"]
    return "\n".join(lines)


# ---------------------------------------------------------------- generators
def gen_sms(spec: dict, when: datetime) -> bytes:
    w, h = 720, 1280
    img = Image.new("RGB", (w, h), (242, 242, 247))
    d = ImageDraw.Draw(img)
    f_small, f_head, f_body = _font(SANS, 24), _font(BOLD, 30), _font(SANS, 30)
    d.text((32, 20), when.strftime("%H:%M"), fill="black", font=f_small)
    d.rectangle([0, 70, w, 190], fill=(250, 250, 252))
    d.ellipse([w // 2 - 36, 80, w // 2 + 36, 152], fill=(170, 175, 185))
    sender = spec.get("sender", "Unknown")
    d.text((w / 2 - d.textlength(sender, font=f_head) / 2, 156), sender, fill="black", font=f_head)
    y = 240
    stamp = spec.get("time_label") or when.strftime("%a %H:%M")
    d.text((w / 2 - d.textlength(stamp, font=f_small) / 2, y), stamp, fill=(140, 140, 145), font=f_small)
    y += 50
    bubble_w = w - 160
    lines = _wrap(d, spec["text"], f_body, bubble_w - 40)
    bh = len(lines) * 40 + 36
    d.rounded_rectangle([28, y, 28 + bubble_w, y + bh], radius=26, fill=(229, 229, 234))
    for i, line in enumerate(lines):
        colour = (10, 96, 220) if ("http" in line or ".example" in line or "www." in line) else (20, 20, 20)
        d.text((48, y + 18 + i * 40), line, fill=colour, font=f_body)
    return _png(img)


def gen_whatsapp(spec: dict, when: datetime) -> bytes:
    w, h = 720, 1280
    img = Image.new("RGB", (w, h), (236, 229, 221))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 140], fill=(7, 94, 84))
    d.text((110, 60), spec.get("sender", "+41 76 000 00 00"), fill="white", font=_font(BOLD, 32))
    d.ellipse([24, 48, 90, 114], fill=(200, 200, 200))
    f = _font(SANS, 30)
    y = 200
    for chunk in spec["text"].split("\n\n"):
        lines = _wrap(d, chunk, f, w - 200)
        bh = len(lines) * 40 + 46
        d.rounded_rectangle([24, y, w - 120, y + bh], radius=16, fill="white")
        for i, line in enumerate(lines):
            d.text((44, y + 16 + i * 40), line, fill=(20, 20, 20), font=f)
        d.text((w - 220, y + bh - 34), when.strftime("%H:%M"), fill=(120, 120, 120), font=_font(SANS, 22))
        y += bh + 24
    return _png(img)


def gen_email(spec: dict, when: datetime) -> bytes:
    w, h = 1200, 900
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 80], fill=(32, 41, 56))
    d.text((30, 24), "Mail", fill="white", font=_font(BOLD, 30))
    f, fb = _font(SANS, 24), _font(BOLD, 24)
    y = 110
    for label, value in (("From:", spec.get("sender", "")), ("To:", spec.get("recipient", "")),
                         ("Date:", when.strftime("%d.%m.%Y %H:%M")), ("Subject:", spec.get("subject", ""))):
        d.text((40, y), label, fill=(90, 90, 90), font=fb)
        d.text((170, y), value, fill="black", font=f)
        y += 38
    d.line([40, y + 10, w - 40, y + 10], fill=(220, 220, 220), width=2)
    y += 40
    if spec.get("logo"):
        d.rectangle([40, y, 300, y + 60], fill=tuple(spec.get("logo_colour", (255, 204, 0))))
        d.text((56, y + 14), spec["logo"], fill="black", font=_font(BOLD, 28))
        y += 90
    for line in _wrap(d, spec["text"], f, w - 80):
        colour = (10, 96, 220) if ("http" in line or ".example" in line) else (25, 25, 25)
        d.text((40, y), line, fill=colour, font=f)
        y += 34
    if spec.get("button"):
        d.rounded_rectangle([40, y + 20, 380, y + 80], radius=8, fill=(10, 96, 220))
        d.text((60, y + 36), spec["button"], fill="white", font=fb)
    return _png(img)


def gen_webpage(spec: dict, when: datetime) -> bytes:
    w, h = 1200, 860
    img = Image.new("RGB", (w, h), (243, 244, 246))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 70], fill=(222, 225, 230))
    d.rounded_rectangle([120, 16, w - 120, 56], radius=18, fill="white")
    d.text((140, 24), "⚠ " + spec.get("url", "https://example.example"), fill=(60, 60, 60), font=_font(SANS, 22))
    d.rounded_rectangle([w // 2 - 300, 130, w // 2 + 300, 700], radius=12, fill="white")
    if spec.get("logo"):
        d.rectangle([w // 2 - 260, 160, w // 2 - 40, 220], fill=tuple(spec.get("logo_colour", (255, 204, 0))))
        d.text((w // 2 - 245, 172), spec["logo"], fill="black", font=_font(BOLD, 28))
    d.text((w // 2 - 260, 250), spec.get("title", "Sign in"), fill="black", font=_font(BOLD, 34))
    y = 320
    for field in spec.get("fields", ["Card number", "Expiry", "CVV"]):
        d.text((w // 2 - 260, y), field, fill=(80, 80, 80), font=_font(SANS, 22))
        d.rectangle([w // 2 - 260, y + 30, w // 2 + 260, y + 76], outline=(160, 160, 160), width=2)
        y += 100
    d.rounded_rectangle([w // 2 - 260, y + 10, w // 2 + 260, y + 66], radius=8, fill=(10, 96, 220))
    d.text((w // 2 - 60, y + 24), spec.get("button", "Continue"), fill="white", font=_font(BOLD, 24))
    if spec.get("text"):
        for i, line in enumerate(_wrap(d, spec["text"], _font(SANS, 20), 520)):
            d.text((w // 2 - 260, 720 + i * 26), line, fill=(180, 30, 30), font=_font(SANS, 20))
    return _png(img)


def gen_letter(spec: dict, when: datetime) -> bytes:
    w, h = 1240, 1754
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    f, fb, fs = _font(SANS, 26), _font(BOLD, 26), _font(SANS, 22)
    sender = spec.get("sender", {})
    d.rectangle([80, 70, 360, 150], fill=tuple(spec.get("logo_colour", (255, 204, 0))))
    d.text((96, 92), spec.get("logo", sender.get("name", ""))[:18], fill="black", font=_font(BOLD, 32))
    d.text((80, 170), f"{sender.get('name', '')} · {sender.get('street', '')} {sender.get('number', '')} · "
                      f"{sender.get('postal', '')} {sender.get('town', '')}", fill=(90, 90, 90), font=fs)
    member = spec.get("recipient", {})
    y = 260
    for line in (member.get("salutation_line", ""), member.get("street", ""), member.get("postal_town", "")):
        d.text((720, y), line, fill="black", font=f)
        y += 36
    d.text((80, 420), f"{spec.get('place', 'Bern')}, {when.strftime('%d.%m.%Y')}", fill="black", font=f)
    d.text((80, 480), spec.get("subject", ""), fill="black", font=_font(BOLD, 30))
    y = 550
    for line in _wrap(d, spec["text"], f, w - 160):
        d.text((80, y), line, fill="black", font=f)
        y += 38
    bill = spec.get("qr_bill")
    if bill:
        top = h - 620
        for x in range(0, w, 18):
            d.line([x, top, x + 9, top], fill=(120, 120, 120), width=2)
        d.text((80, top + 30), "Empfangsschein / Récépissé", fill="black", font=fb)
        d.text((460, top + 30), "Zahlteil / Section paiement", fill="black", font=fb)
        payload = swiss_qr_payload(bill["iban"], bill["creditor"], bill.get("amount"), bill.get("currency", "CHF"),
                                   bill.get("debtor"), bill.get("message", ""))
        qr = qr_image(payload, module_px=6, swiss_cross=True)
        qr = qr.resize((330, 330), Image.NEAREST) if qr.width > 330 else qr
        img.paste(qr, (460, top + 80))
        yy = top + 80
        cred = bill["creditor"]
        for label, value in (("Konto / Payable to", f"{bill['iban']}"), ("", cred["name"]),
                             ("", f"{cred.get('street', '')} {cred.get('number', '')}"),
                             ("", f"{cred.get('postal', '')} {cred.get('town', '')}"),
                             ("Betrag / Montant", f"{bill.get('currency', 'CHF')} {bill['amount']:.2f}" if bill.get("amount") else "")):
            if label:
                d.text((830, yy), label, fill=(90, 90, 90), font=_font(BOLD, 20))
                yy += 28
            d.text((830, yy), value, fill="black", font=fs)
            yy += 32
        d.text((80, top + 80), bill["creditor"]["name"], fill="black", font=fs)
        d.text((80, top + 112), bill["iban"], fill="black", font=fs)
    return _png(img)


def gen_qr_sticker(spec: dict, when: datetime) -> bytes:
    rnd = random.Random(spec.get("seed", 7))
    w, h = 1280, 960
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(0, w, 2):
            base = 120 + int(40 * y / h)
            v = base + rnd.randint(-12, 12)
            px[x, y] = (v, v + 4, v + 10)
            if x + 1 < w:
                px[x + 1, y] = (v, v + 4, v + 10)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([340, 120, 940, 860], radius=20, fill=(70, 74, 82))
    d.text((420, 150), spec.get("title", "PARKING"), fill=(250, 250, 250), font=_font(BOLD, 64))
    sticker = Image.new("RGB", (420, 520), "white")
    sd = ImageDraw.Draw(sticker)
    sd.text((24, 18), spec.get("sticker_text", "Pay by app"), fill="black", font=_font(BOLD, 34))
    qr = qr_image(spec["qr"], module_px=8).resize((340, 340), Image.NEAREST)
    sticker.paste(qr, (40, 80))
    sd.text((24, 440), spec.get("sticker_small", ""), fill="black", font=_font(SANS, 24))
    sticker = sticker.rotate(rnd.uniform(-4, 4), expand=True, fillcolor=(70, 74, 82))
    img.paste(sticker, (430, 260))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    return _png(img)


def _photo_background(w: int, h: int, rnd: random.Random) -> Image.Image:
    """Brick wall with uneven light and coarse grain, so it reads (and classifies) as a camera photo."""
    img = Image.new("RGB", (w, h), (150, 80, 60))
    d = ImageDraw.Draw(img)
    row_h, brick_w = 64, 150
    for row, y in enumerate(range(0, h, row_h)):
        offset = (row % 2) * brick_w // 2
        for x in range(-offset, w, brick_w):
            base = (rnd.randint(120, 185), rnd.randint(55, 95), rnd.randint(40, 70))
            d.rectangle([x + 4, y + 4, x + brick_w - 4, y + row_h - 4], fill=base)
    grain_w, grain_h = w // 5, h // 5
    grain = Image.new("RGB", (grain_w, grain_h))
    grain.putdata([tuple(128 + rnd.randint(-45, 45) for _ in range(3)) for _ in range(grain_w * grain_h)])
    img = Image.blend(img, grain.resize((w, h), Image.BILINEAR), 0.35)
    light = Image.radial_gradient("L").resize((w, h)).point(lambda v: 255 - v // 2)
    return Image.composite(img, Image.new("RGB", (w, h), (20, 15, 10)), light)


def gen_photo_flyer(spec: dict, when: datetime) -> bytes:
    rnd = random.Random(spec.get("seed", 3))
    w, h = 1600, 1200
    img = _photo_background(w, h, rnd)
    flyer = Image.new("RGB", (900, 700), (250, 246, 228))
    fd = ImageDraw.Draw(flyer)
    fd.text((40, 40), spec.get("title", "NOTICE"), fill=(190, 20, 20), font=_font(BOLD, 72))
    y = 160
    for line in _wrap(fd, spec["text"], _font(BOLD, 40), 820):
        fd.text((40, y), line, fill=(20, 20, 20), font=_font(BOLD, 40))
        y += 54
    flyer = flyer.resize((620, 482), Image.LANCZOS)
    flyer = flyer.rotate(rnd.uniform(-6, 6), expand=True, fillcolor=(0, 0, 0)).filter(ImageFilter.GaussianBlur(0.8))
    mask = Image.new("L", flyer.size, 0)
    ImageDraw.Draw(mask).rectangle([8, 8, flyer.width - 8, flyer.height - 8], fill=255)
    img.paste(flyer, (480, 340), mask.filter(ImageFilter.GaussianBlur(6)))
    return _png(img)


GENERATORS: dict[str, Callable[[dict, datetime], bytes]] = {
    "sms": gen_sms, "whatsapp": gen_whatsapp, "email": gen_email, "letter": gen_letter, "webpage": gen_webpage,
    "qr_sticker": gen_qr_sticker, "photo_flyer": gen_photo_flyer,
}


def render(spec: dict[str, Any], when: datetime) -> bytes:
    generator = GENERATORS.get(spec["generator"])
    if not generator:
        raise ValueError(f"unknown media generator {spec['generator']}")
    return generator(spec, when)


__all__ = ["render", "qr_image", "swiss_qr_payload", "GENERATORS", "textwrap"]

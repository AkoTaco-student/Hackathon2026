"""Make clean synthetic renders look like what members really send.

* ``camera``  - a phone photo of a printed page/screen: perspective tilt, uneven light,
                slight blur, sensor noise, JPEG round-trip.
* ``rotated`` - the same photo taken sideways (90 degrees), a common member mistake.
* ``lowres``  - a small, recompressed screenshot (forwarded through a messenger).

Deterministic for a given seed, so OCR changes can be compared run to run.
"""
from __future__ import annotations

import io
import random

from PIL import Image, ImageDraw, ImageFilter


def _jpeg(img: Image.Image, quality: int) -> Image.Image:
    out = io.BytesIO()
    img.convert("RGB").save(out, format="JPEG", quality=quality)
    return Image.open(io.BytesIO(out.getvalue())).convert("RGB")


def _perspective(img: Image.Image, rnd: random.Random, strength: float) -> Image.Image:
    import numpy as np

    w, h = img.size
    pad = int(0.12 * max(w, h))
    canvas = Image.new("RGB", (w + 2 * pad, h + 2 * pad), (88, 74, 60))     # a table under the page
    canvas.paste(img, (pad, pad))
    W, H = canvas.size
    d = strength * min(w, h)
    src = [(pad, pad), (pad + w, pad), (pad + w, pad + h), (pad, pad + h)]
    dst = [(pad + rnd.uniform(-d, d), pad + rnd.uniform(-d, d)), (pad + w + rnd.uniform(-d, d), pad + rnd.uniform(-d, d)),
           (pad + w + rnd.uniform(-d, d), pad + h + rnd.uniform(-d, d)), (pad + rnd.uniform(-d, d), pad + h + rnd.uniform(-d, d))]
    # PIL wants the inverse mapping (output -> input) as 8 coefficients
    A, B = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); B.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); B.append(v)
    coeffs = np.linalg.solve(np.array(A, dtype=float), np.array(B, dtype=float))
    return canvas.transform((W, H), Image.PERSPECTIVE, tuple(coeffs), Image.BICUBIC, fillcolor=(88, 74, 60))


def _light(img: Image.Image, rnd: random.Random) -> Image.Image:
    w, h = img.size
    shade = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(shade)
    cx, cy = rnd.uniform(0, w), rnd.uniform(0, h)
    d.ellipse([cx - w, cy - h, cx + w, cy + h], fill=90)
    shade = shade.filter(ImageFilter.GaussianBlur(max(w, h) / 6))
    dark = Image.new("RGB", (w, h), (30, 28, 25))
    return Image.composite(dark, img, shade)


def _noise(img: Image.Image, rnd: random.Random, amp: int) -> Image.Image:
    import numpy as np

    arr = np.asarray(img).astype(np.int16)
    rng = np.random.default_rng(rnd.randint(0, 2**31))
    arr = arr + rng.integers(-amp, amp + 1, size=arr.shape, dtype=np.int16)
    return Image.fromarray(np.clip(arr, 0, 255).astype("uint8"))


def degrade(png: bytes, kind: str, seed: int = 1) -> bytes:
    rnd = random.Random(seed)
    img = Image.open(io.BytesIO(png)).convert("RGB")
    if kind == "clean":
        pass
    elif kind in {"camera", "rotated"}:
        img = _perspective(img, rnd, 0.06)
        img = _light(img, rnd)
        img = img.filter(ImageFilter.GaussianBlur(0.9))
        img = _noise(img, rnd, 10)
        if kind == "rotated":
            img = img.rotate(90, expand=True)
        img = _jpeg(img, 82)
    elif kind == "lowres":
        img = img.resize((int(img.width * 0.55), int(img.height * 0.55)), Image.BILINEAR)
        img = _jpeg(img, 60)
    else:
        raise ValueError(kind)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()

#!/usr/bin/env python3
"""End-to-end check against a RUNNING hub, exactly like a member's browser would use it.

For every case: open an anonymous member session, seal the submission to the hub key,
send it over HTTP, wait for the sealed assessment on the member's event stream, and
compare the risk band with what is expected. Images are encoded with the same adaptive
WebP policy as the web app, so the whole image path is exercised:
WebP -> hub decodes in memory -> QR / Swiss QR-bill -> OCR -> masking -> clues -> engine.

    scripts/sentinel.sh start                      # hub in the background
    python scripts/e2e_check.py                    # built-in cases
    python scripts/e2e_check.py --image letter.jpg --channel letter   # your own photo as well

Exit code 0 when every built-in case lands in its expected band. Start from a fresh
hub (scripts/sentinel.sh reset) for repeatable results: the community loop remembers
earlier reports.
"""
from __future__ import annotations

import argparse
import io
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

QR_IBAN = "CH4431999123000889012"            # example QR-IBAN from the SIX guidelines
PRINTED_IBAN = "CH93 0076 2011 6238 5295 7"  # a different, valid Swiss IBAN
CREDITOR = {"name": "Muster Treuhand AG", "street": "Bahnhofstrasse", "number": "7", "postal": "8001", "town": "Zürich"}


def letter_png(lines: list[str], qr_payload: str | None = None) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    from simulation.media import qr_image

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


def sticker_png() -> bytes:
    from simulation.media import qr_image

    out = io.BytesIO()
    qr_image("https://parkpay-ch.example/zone4", module_px=8).save(out, format="PNG")
    return out.getvalue()


def blank_png() -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (600, 600), "white").save(out, format="PNG")
    return out.getvalue()


def built_in_cases() -> list[dict]:
    from simulation.media import swiss_qr_payload

    return [
        {"name": "SMS scam, French, lookalike link", "channel": "sms",
         "text": "La Poste: votre colis est retenu en douane. Veuillez payer CHF 2.95 dans les 24 heures sur "
                 "https://post-ch-douane.example/pay",
         "expect": {"very_likely_scam"}},
        {"name": "SMS scam, digit-swapped link", "channel": "sms",
         "text": "Die Post: Ihr Paket wartet. Bitte bezahlen Sie CHF 1.99 innerhalb von 24 Stunden auf http://p0st-ch.example/zoll",
         "expect": {"very_likely_scam"}},
        {"name": "Genuine delivery notice, official link", "channel": "sms",
         "text": "Die Post: Ihre Sendung wird heute zwischen 10 und 12 Uhr zugestellt. Sendungsverfolgung: https://www.post.ch/sendungen",
         "expect": {"no_indications"}},
        {"name": "Letter photo: QR code pays another account than printed", "channel": "letter",
         "image": letter_png(["Muster Treuhand AG", "Rechnung Nr. 2026-118", "Betrag: CHF 120.00", f"IBAN: {PRINTED_IBAN}",
                              "Zahlbar innert 10 Tagen"], swiss_qr_payload(QR_IBAN, CREDITOR, 120.0)),
         "expect": {"very_likely_scam"}, "expect_reason": "qr_bill_iban_mismatch"},
        {"name": "Letter photo: QR code matches the printed account", "channel": "letter",
         "image": letter_png(["Muster Treuhand AG", "Rechnung Nr. 2026-118", "Betrag: CHF 120.00",
                              "IBAN: CH44 3199 9123 0008 8901 2"], swiss_qr_payload(QR_IBAN, CREDITOR, 120.0)),
         "expect": {"no_indications", "suspicious", "new"}},
        {"name": "Photo of a QR sticker leading to an unknown site", "channel": "qr", "image": sticker_png(),
         "expect": {"suspicious", "new", "very_likely_scam"}},
        {"name": "Blank photo (nothing readable)", "channel": "other", "image": blank_png(),
         "expect": {"new"}},
    ]


def prepare(image_bytes: bytes) -> tuple[bytes, dict]:
    """Encode like the browser does and build the image metadata the hub expects."""
    from simulation.webp import encode_adaptive

    encoded = encode_adaptive(image_bytes)
    meta = {"codec": "image/webp", "mode": encoded.mode, "width": encoded.width, "height": encoded.height,
            "bytes": len(encoded.data), "encoder": "pillow-libwebp (e2e check)",
            "classifier": {"reason": encoded.reason, "qr_detected": encoded.reason == "qr"},
            "original": {k: encoded.original.get(k) for k in ("width", "height", "bytes", "type")}}
    return encoded.data, meta


def run_case(base_url: str, case: dict, lang: str, timeout: float) -> dict:
    from simulation.member_client import MemberAPIError, MemberClient

    events: list[dict] = []
    got = threading.Event()
    stop = threading.Event()

    def on_event(event: dict) -> None:
        events.append(event)
        if event.get("type") == "assessment":
            got.set()

    started = time.monotonic()
    try:
        client = MemberClient(base_url, lang=lang).start()
        client.listen(on_event, stop)
        time.sleep(0.3)   # let the event stream connect before submitting
        kwargs: dict = {"text": case.get("text", ""), "link": case.get("link", ""), "channel": case.get("channel", "other")}
        if case.get("image"):
            data, meta = prepare(case["image"])
            kwargs.update({"image": meta, "image_bytes": data})
        report_id = client.submit(**kwargs)
    except (MemberAPIError, OSError) as exc:
        stop.set()
        return {"error": str(exc)}
    arrived = got.wait(timeout)
    stop.set()
    if not arrived:
        return {"error": f"no assessment within {timeout:.0f} s", "report_id": report_id}
    event = next(e for e in events if e.get("type") == "assessment")
    assessment = event["report"]["assessment"]
    return {
        "report_id": report_id,
        "seconds": round(time.monotonic() - started, 1),
        "steps": [e.get("step") for e in events if e.get("type") == "progress"],
        "band": assessment["band"],
        "risk_percent": assessment.get("risk_percent"),
        "show_needle": assessment.get("show_needle"),
        "reliability": assessment.get("reliability"),
        "reasons": [r["key"] for r in assessment.get("reasons", [])],
        "reason_texts": [r["text"] for r in assessment.get("reasons", [])],
        "action": (assessment.get("action") or {}).get("text"),
        "source": assessment.get("source"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="End-to-end check against a running hub.")
    parser.add_argument("--member-url", default=None, help="default: the hub's member URL from the settings")
    parser.add_argument("--lang", default="en", choices=["en", "fr"], help="language of the member-facing texts")
    parser.add_argument("--timeout", type=float, default=90.0, help="seconds to wait for each assessment")
    parser.add_argument("--image", action="append", default=[], help="also submit this photo (repeatable)")
    parser.add_argument("--channel", default="other", help="channel for --image photos (sms, letter, email, qr, ...)")
    parser.add_argument("--only-images", action="store_true", help="skip the built-in cases")
    args = parser.parse_args(argv)

    from core.config import get_settings

    base_url = args.member_url or get_settings().member_public_url
    cases = [] if args.only_images else built_in_cases()
    for raw in args.image:
        path = Path(raw)
        if not path.is_file():
            print(f"not found: {raw}", file=sys.stderr)
            return 2
        cases.append({"name": f"Your photo: {path.name}", "channel": args.channel, "image": path.read_bytes(), "expect": None})
    if not cases:
        print("nothing to run", file=sys.stderr)
        return 2

    print(f"Hub: {base_url}")
    failures = 0
    for case in cases:
        print("-" * 78)
        print(case["name"])
        result = run_case(base_url, case, args.lang, args.timeout)
        if "error" in result:
            failures += 1
            print(f"  FAIL    {result['error']}")
            continue
        level = "no needle" if not result["show_needle"] else f"{result['risk_percent']}%"
        print(f"  steps   {' > '.join(str(s) for s in result['steps']) or '(none seen)'}")
        print(f"  result  {result['band']} ({level}), reliability {result['reliability']}, {result['seconds']} s")
        for key, text in zip(result["reasons"], result["reason_texts"]):
            print(f"  reason  {key}: {text}")
        print(f"  action  {result['action']}")
        expected = case.get("expect")
        if expected is None:
            continue
        ok = result["band"] in expected
        wanted_reason = case.get("expect_reason")
        if ok and wanted_reason and wanted_reason not in result["reasons"]:
            ok = False
            print(f"  FAIL    expected the reason '{wanted_reason}'")
        elif not ok:
            print(f"  FAIL    expected {' or '.join(sorted(expected))}")
        else:
            print("  PASS")
        failures += 0 if ok else 1
    print("-" * 78)
    checked = sum(1 for c in cases if c.get("expect") is not None)
    print(f"{checked - failures if failures <= checked else 0} of {checked} built-in case(s) passed" if checked else "done")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

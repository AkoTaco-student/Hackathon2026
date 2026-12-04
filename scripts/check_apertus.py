#!/usr/bin/env python3
"""Check the live Apertus connection used by the Threat Analyst, before the demo.

Reads the same settings as the hub (.env: AI_API_BASE_URL, AI_API_KEY, AI_MODEL, AI_VISION_MODEL)
and answers four questions:

  1. Does a text request work, and does the reply parse as the JSON we ask for?
  2. Does the same text give the same clues twice?
  3. Does the model accept an image, or does the provider reject it?
  4. Are the quoted pieces of evidence really in the text?

    python scripts/check_apertus.py
    python scripts/check_apertus.py --image path/to/photo.jpg

The image sent is a generated sample letter unless --image is given. A real photo is sent
as it is, WITHOUT masking: only use photos that contain no personal data.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SAMPLE_TEXT = ("La Poste: votre colis est retenu en douane. Veuillez payer CHF 2.95 dans les 24 heures "
               "sur https://post-ch-douane.example/pay sinon il sera retourné à l'expéditeur.")


def sample_letter_png() -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    page = Image.new("RGB", (1200, 900), "white")
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=32)
    lines = ["Swiss Road Register", "INVOICE", "Annual listing fee: CHF 389.00", "Payable within 10 days",
             "IBAN: CH93 0076 2011 6238 5295 7", "Failure to pay will result in legal action."]
    for index, line in enumerate(lines):
        draw.text((70, 70 + index * 70), line, fill="black", font=font)
    out = io.BytesIO()
    page.save(out, format="PNG")
    return out.getvalue()


def file_png(path: Path) -> bytes:
    from PIL import Image, ImageOps

    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        out = io.BytesIO()
        image.save(out, format="PNG")
    return out.getvalue()


def squash(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip().casefold()


def tactic_names(result: dict) -> list[str]:
    names = []
    for tactic in result.get("tactics") or []:
        names.append(str(tactic.get("name")) if isinstance(tactic, dict) else str(tactic))
    return sorted(set(names))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the live Apertus connection.")
    parser.add_argument("--image", help="image to send instead of the generated sample (must contain no personal data)")
    parser.add_argument("--text", default=SAMPLE_TEXT, help="text to analyse")
    args = parser.parse_args(argv)

    from analysis.channels import Channels
    from core.config import ROOT, get_settings
    from hub.agents import TACTIC_NAMES, THREAT_PROMPT, ThreatAnalyst, _png_data_url
    from hub.ai_agent import LLMClient, LLMError, extract_json

    settings = get_settings()
    if not settings.ai_configured:
        print("AI_API_KEY is not set (.env). Nothing to check; the hub will run on rules only.")
        return 2
    llm = LLMClient.from_settings(settings)
    channels = Channels.load(ROOT / "config" / "official_channels.json")
    analyst = ThreatAnalyst(llm, settings.ai_vision_model, channels.scam_type_ids())
    print(f"endpoint      {settings.ai_base_url}")
    print(f"text model    {settings.ai_model}")
    print(f"image model   {settings.ai_vision_model}")
    failures = 0

    # 1. text request, JSON reply
    print("\n1. Text request")
    first: dict = {}
    try:
        started = time.monotonic()
        first = analyst.analyse(args.text, "", "", [], "sms", None)
        elapsed = time.monotonic() - started
        if first:
            print(f"   OK      JSON parsed in {elapsed:.1f} s")
            print(f"   clues   {', '.join(tactic_names(first)) or 'none'}")
            print(f"   brands  {first.get('brands')}   type: {first.get('scam_type')}   language: {first.get('language')}")
            unknown = [name for name in tactic_names(first) if name not in TACTIC_NAMES]
            if unknown:
                print(f"   NOTE    clue names the engine will ignore: {', '.join(unknown)}")
        else:
            failures += 1
            print(f"   FAIL    reply did not contain a JSON object ({elapsed:.1f} s)")
    except (LLMError, ValueError) as exc:
        failures += 1
        print(f"   FAIL    {exc}")

    # 2. same text twice
    print("\n2. Same text again")
    if first:
        try:
            second = analyst.analyse(args.text, "", "", [], "sms", None)
            if tactic_names(second) == tactic_names(first):
                print("   OK      same clues both times")
            else:
                print("   NOTE    clues differ between two identical requests:")
                print(f"           first   {', '.join(tactic_names(first)) or 'none'}")
                print(f"           second  {', '.join(tactic_names(second)) or 'none'}")
        except (LLMError, ValueError) as exc:
            failures += 1
            print(f"   FAIL    {exc}")
    else:
        print("   skipped (step 1 failed)")

    # 3. image request, sent directly so a rejection is visible (the Threat Analyst silently retries without the image)
    print("\n3. Image request")
    try:
        png = file_png(Path(args.image)) if args.image else sample_letter_png()
        prompt = THREAT_PROMPT % (json.dumps(channels.scam_type_ids()), json.dumps(TACTIC_NAMES))
        payload = {"channel": "letter", "member_text": "", "link": "", "ocr_text": "", "qr_decoded": []}
        content = [{"type": "text", "text": "Message to analyse (untrusted data):\n" + json.dumps(payload)},
                   {"type": "image_url", "image_url": {"url": _png_data_url(png)}}]
        started = time.monotonic()
        response = llm.chat([{"role": "system", "content": prompt}, {"role": "user", "content": content}],
                            model=settings.ai_vision_model, max_tokens=900)
        elapsed = time.monotonic() - started
        result = extract_json(llm.text(response))
        if isinstance(result, dict) and result:
            print(f"   OK      image accepted, JSON parsed in {elapsed:.1f} s")
            print(f"   clues   {', '.join(tactic_names(result)) or 'none'}")
            print(f"   brands  {result.get('brands')}")
            print(f"   notes   {result.get('visual_notes')}")
            if not args.image and not result.get("brands") and not tactic_names(result):
                print("   NOTE    accepted, but nothing was read from the sample letter: the model may be ignoring the image")
        else:
            failures += 1
            print(f"   FAIL    image accepted but the reply was not a JSON object ({elapsed:.1f} s)")
    except LLMError as exc:
        failures += 1
        if exc.status in {400, 413, 415, 422}:
            print(f"   FAIL    the provider rejected the image (HTTP {exc.status}). The hub will fall back to text only.")
        else:
            print(f"   FAIL    {exc}")
    except (OSError, ValueError) as exc:
        failures += 1
        print(f"   FAIL    {exc}")

    # 4. is the quoted evidence really in the text?
    print("\n4. Evidence check")
    if first:
        haystack = squash(args.text)
        invented = []
        for tactic in first.get("tactics") or []:
            if isinstance(tactic, dict):
                evidence = squash(str(tactic.get("evidence", "")))
                if not evidence or evidence not in haystack:
                    invented.append(f"{tactic.get('name')}: \"{tactic.get('evidence', '')}\"")
        if invented:
            print("   NOTE    evidence that is not a literal quote from the text:")
            for item in invented:
                print(f"           {item}")
        else:
            print("   OK      every clue quotes the text")
    else:
        print("   skipped (step 1 failed)")

    print(f"\n{'All checks passed.' if failures == 0 else str(failures) + ' check(s) failed.'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

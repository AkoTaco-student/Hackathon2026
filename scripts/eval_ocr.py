#!/usr/bin/env python3
"""Field-level accuracy of the image reader on synthetic, degraded member images.

For each sample we know the truth (URL, IBAN, amount, QR payload, sender) and
check whether the hub extracts it after the image went through the member
policy (analysis copy) and a degradation (clean / camera photo / sideways / low-res).

    python scripts/eval_ocr.py               # table + totals
    python scripts/eval_ocr.py --json out.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis import indicators as ind  # noqa: E402
from analysis.vision import read_image  # noqa: E402
from simulation.degrade import degrade  # noqa: E402
from simulation.media import render  # noqa: E402
from simulation.webp import encode_adaptive, encode_for_analysis  # noqa: E402

NOW = datetime(2026, 12, 4, 9, 30)
LETTER = {"generator": "letter", "logo": "Die Post",
          "sender": {"name": "Die Post · Logistik Inkasso", "street": "Wankdorfallee", "number": "4", "postal": "3030", "town": "Bern"},
          "recipient": {"salutation_line": "Frau Muster", "street": "Musterweg 1", "postal_town": "1000 Lausanne"},
          "subject": "Letzte Mahnung: offene Zustellgebühr",
          "text": "Sehr geehrte Kundin\n\nFür Ihre Sendung ist eine Zustellgebühr offen. Bitte begleichen Sie den Betrag innert 5 Tagen "
                  "auf das Konto CH93 0076 2011 6238 5295 7 oder mit dem QR-Einzahlungsschein.\n\nFreundliche Grüsse",
          "qr_bill": {"iban": "CH44 3199 9123 0008 8901 2", "amount": 48.5,
                      "creditor": {"name": "PL Inkasso Services GmbH", "street": "Industriestrasse", "number": "12", "postal": "8600", "town": "Dübendorf"}}}
SAMPLES = [
    ("sms-fr", {"generator": "sms", "sender": "+41 79 812 45 10",
                "text": "La Poste: votre colis est retenu. Réglez 2.95 CHF de frais: https://post-ch-douane.example/fr"},
     {"url_host": "post-ch-douane.example", "sender": "+41798124510", "amount": 2.95}),
    ("sms-de", {"generator": "sms", "sender": "SwissPost",
                "text": "Die Post: Ihr Paket wartet. Zahlen Sie 2.95 CHF Zollgebühr: https://zoll-post-ch.example/de"},
     {"url_host": "zoll-post-ch.example", "sender": "SwissPost", "amount": 2.95}),
    ("whatsapp", {"generator": "whatsapp", "sender": "+41 76 555 12 34",
                  "text": "Hallo! Homeoffice-Job: verdienen Sie 300 CHF pro Tag.\n\nSchreiben Sie an recruit-team.example"},
     {"url_host": "recruit-team.example", "sender": "+41765551234"}),
    ("email", {"generator": "email", "sender": "security@postfinance-secure-login.example", "recipient": "[member]",
               "subject": "Ihr Konto wird gesperrt", "logo": "PostFinance",
               "text": "Bestätigen Sie Ihre Identität unter https://postfinance-secure-login.example/verify innert 24 Stunden.",
               "button": "Jetzt bestätigen"},
     {"url_host": "postfinance-secure-login.example"}),
    ("letter", LETTER, {"iban": "CH9300762011623852957", "qr_iban": "CH4431999123000889012", "amount": 48.5}),
    ("sticker", {"generator": "qr_sticker", "qr": "https://twint-parking-pay.example/zone4", "seed": 7},
     {"qr_payload": "https://twint-parking-pay.example/zone4"}),
]
DEGRADATIONS = ["clean", "camera", "rotated", "lowres"]


def check(reading, truth: dict) -> dict[str, bool]:
    text = reading.ocr_text
    found = ind.extract(text)
    hosts = {i["value"] for i in found if i["type"] == "domain"}
    ibans = {i["value"] for i in found if i["type"] == "iban"}
    qr_payloads = {q.get("payload") for q in reading.qr if q["kind"] != "swiss_qr_bill"}
    qr_ibans = {q["bill"]["iban"] for q in reading.qr if q["kind"] == "swiss_qr_bill"}
    amounts = {a for a, _ in ind.parse_amounts(text)} | {q["bill"]["amount"] for q in reading.qr if q["kind"] == "swiss_qr_bill"}
    sender = (getattr(reading, "fields", {}) or {}).get("sender") or ""
    result = {}
    if "url_host" in truth:
        result["url"] = truth["url_host"] in hosts
    if "iban" in truth:
        result["iban (text)"] = truth["iban"] in ibans
    if "qr_iban" in truth:
        result["qr-bill"] = truth["qr_iban"] in qr_ibans
    if "amount" in truth:
        result["amount"] = any(abs(a - truth["amount"]) < 0.01 for a in amounts)
    if "qr_payload" in truth:
        result["qr"] = truth["qr_payload"] in qr_payloads
    if "sender" in truth:
        result["sender"] = sender.replace(" ", "").lower() == truth["sender"].replace(" ", "").lower()
    return result


def run(policy: str = "v3") -> dict:
    encode = encode_for_analysis if policy == "v3" else encode_adaptive
    rows, totals = [], {}
    for name, spec, truth in SAMPLES:
        clean_png = render(spec, NOW)
        for kind in DEGRADATIONS:
            photo = degrade(clean_png, kind, seed=hash(name) % 1000)
            copy = encode(photo)           # what the browser sends for the check
            started = time.monotonic()
            reading = read_image(copy.data, True, "eng+fra+deu+ita")
            elapsed = time.monotonic() - started
            result = check(reading, truth)
            rows.append({"sample": name, "kind": kind, "copy": f"{copy.mode} {len(copy.data) // 1024} KB",
                         "seconds": round(elapsed, 1), "fields": result,
                         "confidence": getattr(reading, "ocr_confidence", None), "notes": reading.notes})
            for field, ok in result.items():
                t = totals.setdefault(field, [0, 0])
                t[0] += int(ok); t[1] += 1
    return {"rows": rows, "totals": totals}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json")
    parser.add_argument("--policy", choices=["v3", "v2"], default="v3", help="v2 = the old single-copy image policy")
    args = parser.parse_args()
    result = run(args.policy)
    for r in result["rows"]:
        marks = "  ".join(f"{k}:{'ok' if v else 'MISS'}" for k, v in r["fields"].items())
        print(f"{r['sample']:<9} {r['kind']:<8} {r['copy']:<16} {r['seconds']:>5}s  conf {r['confidence']}  {marks}")
    print()
    total_ok = sum(v[0] for v in result["totals"].values())
    total = sum(v[1] for v in result["totals"].values())
    for field, (ok, n) in result["totals"].items():
        print(f"{field:<12} {ok}/{n}")
    print(f"ALL          {total_ok}/{total}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

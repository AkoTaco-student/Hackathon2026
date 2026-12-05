#!/usr/bin/env python3
"""Benchmarks for the three things a juror will ask about: masking, encryption, and the risk assessment.

    python scripts/benchmark.py                    # masking + encryption + assessment (rules only)
    python scripts/benchmark.py --with-model       # + the fine-tuned Apertus (model server must run: scripts/sentinel.sh model-start)
    python scripts/benchmark.py masking|crypto|assessment [--with-model]

Writes benchmarks/results/<part>.json and docs/BENCHMARKS.md (the report). Everything runs in-process on a
throw-away database; nothing touches var/.

* masking    - 600 synthetic messages (EN/FR/DE/IT) with planted personal data of 9 kinds, plus things that must
               stay visible for the community (scam links, scam IBANs, amounts, brands, scammer phone numbers).
               Recall per kind = planted value no longer in the masked text. Keep-rate = must-keep value still there.
* crypto     - SSEV1 envelopes: round trips, every byte region tampered, wrong key, plaintext leakage, member-envelope
               policy (replay, stale / future timestamp, wrong recipient, evidence readable by the hub), speed.
* assessment - held-out labelled messages (benchmarks/messages_heldout.json) + the scenario texts. Three systems:
               rules only, the fine-tuned model alone, and the shipped pipeline (AI first, bounded by the rules).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import random
import secrets
import statistics
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RESULTS = ROOT / "benchmarks" / "results"


# ====================================================================== masking
NAMES = ["Peter Müller", "Anne-Marie Rochat", "Giulia Bernasconi", "Hans Meier", "Sophie Favre", "Luca Rossi",
         "Ursula Keller", "Jean-Claude Dubois", "Marco Bianchi", "Elisabeth Steiner", "Nicole Perret", "Thomas Huber"]
STREETS = ["Bahnhofstrasse 12", "Rue de Lausanne 45", "Via Nassa 7", "Chemin des Vignes 3", "Avenue de la Gare 21",
           "Dorfgasse 5a", "Seeweg 18", "Route de Berne 102", "Viale Stazione 9", "Kirchplatz 2"]
PLACES = ["1003 Lausanne", "8001 Zürich", "6900 Lugano", "3011 Bern", "1201 Genève", "CH-4051 Basel", "1950 Sion", "9000 St. Gallen"]
SCAM_URLS = ["https://post-ch-douane.example/pay", "https://twint-verify.example", "https://ubs-login-secure.example",
             "https://sbb-refund.example/claim", "https://hsbc.co.uk-account.help"]
SCAM_IBANS = ["LT12 1000 0111 0100 1000", "GB33BUKB20201555555555", "DE89 3704 0044 0532 0130 00"]
SCAM_PHONES = ["+44 7421 948 556", "+41 76 555 12 34", "+33 6 12 34 56 78"]
BRANDS = ["PostFinance", "Swiss Post", "TWINT", "UBS", "SBB", "Swisscom"]


def _luhn_complete(prefix: str, length: int, rng: random.Random) -> str:
    digits = [int(c) for c in prefix] + [rng.randrange(10) for _ in range(length - len(prefix) - 1)]
    total = 0
    for i, d in enumerate(reversed(digits)):
        d = d * 2 if i % 2 == 0 else d
        total += d - 9 if d > 9 else d
    return "".join(map(str, digits)) + str((10 - total % 10) % 10)


def _pii(kind: str, rng: random.Random) -> tuple[str, str]:
    """(text to insert, value that must disappear)."""
    if kind == "card":
        number = _luhn_complete(rng.choice(["4", "51", "37"]), 16 if rng.random() < .8 else 15, rng)
        style = rng.choice(["plain", "space", "dash"])
        text = number if style == "plain" else (" " if style == "space" else "-").join(number[i:i + 4] for i in range(0, len(number), 4))
        return text, text
    if kind == "ahv":
        n = "756" + "".join(str(rng.randrange(10)) for _ in range(10))
        text = f"{n[:3]}.{n[3:7]}.{n[7:11]}.{n[11:]}" if rng.random() < .7 else n
        return text, text
    if kind == "email":
        local = rng.choice(NAMES).split()[0].lower().replace("é", "e") + "." + str(rng.randrange(10, 99))
        domain = rng.choice(["gmail.com", "bluewin.ch", "hispeed.ch", "outlook.com"])
        return f"{local}@{domain}", local
    if kind == "street":
        value = rng.choice(STREETS)
        return value, value
    if kind == "place":
        value = rng.choice(PLACES)
        return value, value
    if kind in {"name_salutation", "name_signature"}:
        value = rng.choice(NAMES)
        return value, value
    if kind == "own_phone":
        value = f"07{rng.choice('6789')} {rng.randrange(100, 999)} {rng.randrange(10, 99)} {rng.randrange(10, 99)}"
        return value, value
    if kind == "birthdate":
        value = f"{rng.randrange(1, 28):02d}.{rng.randrange(1, 12):02d}.{rng.randrange(1935, 1975)}"
        return value, value
    raise ValueError(kind)


TEMPLATES = {
    "name_salutation": {"en": "Dear {v}, your parcel is waiting.", "fr": "Bonjour {v}, votre colis est en attente.",
                        "de": "Sehr geehrter Herr {v}, Ihr Paket wartet.", "it": "Gentile {v}, il suo pacco è in attesa."},
    "name_signature": {"en": "Thanks for checking. Best regards, {v}", "fr": "Merci beaucoup. Cordialement, {v}",
                       "de": "Danke fürs Prüfen. Freundliche Grüsse, {v}", "it": "Grazie. Cordiali saluti, {v}"},
    "street": {"en": "Delivery address: {v}.", "fr": "Adresse de livraison : {v}.", "de": "Lieferadresse: {v}.", "it": "Indirizzo: {v}."},
    "place": {"en": "We could not deliver to {v} today.", "fr": "Livraison impossible à {v} aujourd'hui.",
              "de": "Zustellung nach {v} war heute nicht möglich.", "it": "Consegna a {v} non riuscita oggi."},
    "ahv": {"en": "Confirm your AHV number {v} to receive the refund.", "fr": "Confirmez votre numéro AVS {v} pour le remboursement.",
            "de": "Bestätigen Sie Ihre AHV-Nummer {v} für die Rückerstattung.", "it": "Confermi il numero AVS {v} per il rimborso."},
    "card": {"en": "I already entered my card {v} on the page.", "fr": "J'ai déjà saisi ma carte {v} sur la page.",
             "de": "Ich habe meine Karte {v} schon eingegeben.", "it": "Ho già inserito la carta {v}."},
    "email": {"en": "They wrote to {v} yesterday.", "fr": "Ils ont écrit à {v} hier.", "de": "Sie schrieben gestern an {v}.", "it": "Hanno scritto a {v} ieri."},
    "own_phone": {"en": "Please call me back on {v}.", "fr": "Rappelez-moi au {v} svp.", "de": "Bitte rufen Sie mich auf {v} zurück.",
                  "it": "Mi richiami al {v} per favore."},
    "birthdate": {"en": "They asked for my date of birth, {v}.", "fr": "Ils ont demandé ma date de naissance, le {v}.",
                  "de": "Sie fragten nach meinem Geburtsdatum {v}.", "it": "Hanno chiesto la mia data di nascita, {v}."},
}
KEEP = {
    "scam_link": lambda rng: rng.choice(SCAM_URLS),
    "scam_iban": lambda rng: rng.choice(SCAM_IBANS),
    "amount": lambda rng: f"CHF {rng.choice(['2.95', '1.99', '120.00', '1 250.-'])}",
    "brand": lambda rng: rng.choice(BRANDS),
    "scammer_phone": lambda rng: rng.choice(SCAM_PHONES),
}
KEEP_SENTENCE = {"scam_link": "Link: {v}", "scam_iban": "Pay to IBAN {v}", "amount": "Amount {v}", "brand": "Sender: {v}",
                 "scammer_phone": "They called from {v}"}


def bench_masking(n: int = 600, seed: int = 7) -> dict:
    from analysis.privacy import mask_text

    rng = random.Random(seed)
    kinds, keeps = list(TEMPLATES), list(KEEP)
    planted = {k: 0 for k in kinds}
    masked = {k: 0 for k in kinds}
    kept_total = {k: 0 for k in keeps}
    kept_ok = {k: 0 for k in keeps}
    misses: dict[str, list[str]] = {k: [] for k in kinds}
    over: dict[str, list[str]] = {k: [] for k in keeps}
    times = []
    for _ in range(n):
        lang = rng.choice(["en", "fr", "de", "it"])
        chosen = rng.sample(kinds, k=rng.randint(2, 4))
        keep_chosen = rng.sample(keeps, k=rng.randint(1, 3))
        parts, truth = [], []
        for kind in chosen:
            text, value = _pii(kind, rng)
            parts.append(TEMPLATES[kind][lang].format(v=text))
            truth.append((kind, value))
        keep_values = []
        for kind in keep_chosen:
            value = KEEP[kind](rng)
            parts.append(KEEP_SENTENCE[kind].format(v=value))
            keep_values.append((kind, value))
        rng.shuffle(parts)
        message = " ".join(parts)
        start = time.perf_counter()
        out = mask_text(message).text
        times.append((time.perf_counter() - start) * 1000)
        for kind, value in truth:
            planted[kind] += 1
            if value not in out:
                masked[kind] += 1
            elif len(misses[kind]) < 3:
                misses[kind].append(out[:160])
        for kind, value in keep_values:
            kept_total[kind] += 1
            if value in out:
                kept_ok[kind] += 1
            elif len(over[kind]) < 3:
                over[kind].append(out[:160])
    per_kind = {k: {"planted": planted[k], "masked": masked[k], "recall": round(masked[k] / planted[k], 3) if planted[k] else None,
                    "examples_missed": misses[k]} for k in kinds}
    per_keep = {k: {"total": kept_total[k], "kept": kept_ok[k], "keep_rate": round(kept_ok[k] / kept_total[k], 3) if kept_total[k] else None,
                    "examples_lost": over[k]} for k in keeps}
    total_p, total_m = sum(planted.values()), sum(masked.values())
    return {"messages": n, "seed": seed, "per_kind": per_kind, "keep": per_keep, "freeform": _freeform_masking(),
            "overall_recall": round(total_m / total_p, 3),
            "overall_keep_rate": round(sum(kept_ok.values()) / max(1, sum(kept_total.values())), 3),
            "ms_per_message": {"median": round(statistics.median(times), 3), "p95": round(sorted(times)[int(.95 * len(times))], 3)}}


def _freeform_masking() -> dict:
    """Hand-written messages in natural phrasing (benchmarks/pii_freeform.json): the honest number."""
    from analysis.privacy import mask_text

    items = json.loads((ROOT / "benchmarks" / "pii_freeform.json").read_text(encoding="utf-8"))["items"]
    pii = masked = keep = kept = 0
    missed, lost = [], []
    for item in items:
        out = mask_text(item["text"]).text
        for value in item["pii"]:
            pii += 1
            if value in out:
                missed.append(value)
            else:
                masked += 1
        for value in item["keep"]:
            keep += 1
            if value in out:
                kept += 1
            else:
                lost.append(value)
    baseline = json.loads((ROOT / "benchmarks" / "pii_freeform.json").read_text(encoding="utf-8")).get("baseline_before_tuning")
    return {"messages": len(items), "pii": pii, "masked": masked, "recall": round(masked / pii, 3), "baseline": baseline,
            "keep": keep, "kept": kept, "keep_rate": round(kept / keep, 3) if keep else None, "missed": missed, "lost": lost}


# ====================================================================== crypto
def bench_crypto(rounds: int = 200, seed: int = 11) -> dict:
    from cryptography.hazmat.primitives.asymmetric import ec

    from encryption.evidence_crypto import Recipient, decrypt_with_key, encrypt_bytes, public_key_raw_b64, read_header

    rng = random.Random(seed)
    keys = {cn: ec.generate_private_key(ec.SECP256R1()) for cn in ("sentinel-hub", "tcs-desk", "intruder")}
    rec = {cn: Recipient.from_raw_p256(cn, public_key_raw_b64(k.public_key())) for cn, k in keys.items()}

    def opens(blob: bytes, cn: str) -> bool:
        try:
            decrypt_with_key(blob, cn, keys[cn])
            return True
        except Exception:  # noqa: BLE001 - any failure counts as "refused"
            return False

    roundtrip_ok = 0
    for _ in range(rounds):
        data = os.urandom(rng.randint(0, 65536))
        blob = encrypt_bytes(data, [rec["sentinel-hub"], rec["tcs-desk"]], "application/octet-stream")
        roundtrip_ok += decrypt_with_key(blob, "sentinel-hub", keys["sentinel-hub"])[0] == data and \
            decrypt_with_key(blob, "tcs-desk", keys["tcs-desk"])[0] == data
    # tampering: flip one byte in the header, in the ciphertext and in the tag area
    tamper = {"header": [0, 0], "body": [0, 0], "tag": [0, 0]}
    marker = b"MEMBER-SECRET-" + secrets.token_hex(8).encode()
    for _ in range(rounds):
        data = marker + os.urandom(rng.randint(32, 4096))
        blob = bytearray(encrypt_bytes(data, [rec["tcs-desk"]], "application/octet-stream"))
        header, _nonce, body = read_header(bytes(blob))
        body_start = len(blob) - len(body)
        region = rng.choice(list(tamper))
        if region == "header":
            pos = rng.randrange(8, body_start)
        elif region == "tag":
            pos = rng.randrange(len(blob) - 16, len(blob))
        else:
            pos = rng.randrange(body_start, len(blob) - 16)
        blob[pos] ^= 1 << rng.randrange(8)
        tamper[region][0] += 1
        tamper[region][1] += not opens(bytes(blob), "tcs-desk")
    wrong_key_refused = sum(not opens(encrypt_bytes(os.urandom(64), [rec["tcs-desk"]], "x"), "intruder") for _ in range(50))
    leak = sum(marker in encrypt_bytes(marker * 4, [rec["tcs-desk"]], "x") for _ in range(50))
    hidden_cn = encrypt_bytes(b"x", [rec["tcs-desk"]], "x")
    speed = {}
    for size in (1024, 100 * 1024, 1024 * 1024, 5 * 1024 * 1024):
        data = os.urandom(size)
        enc, dec = [], []
        for _ in range(5 if size > 1024 * 1024 else 20):
            t = time.perf_counter(); blob = encrypt_bytes(data, [rec["tcs-desk"]], "image/webp"); enc.append(time.perf_counter() - t)
            t = time.perf_counter(); decrypt_with_key(blob, "tcs-desk", keys["tcs-desk"]); dec.append(time.perf_counter() - t)
        speed[f"{size // 1024} KB"] = {"encrypt_ms": round(statistics.median(enc) * 1000, 2), "decrypt_ms": round(statistics.median(dec) * 1000, 2),
                                       "overhead_bytes": len(blob) - size,
                                       "MB_per_s": round(size / 1e6 / statistics.median(enc), 1)}
    return {"roundtrips": {"total": rounds, "ok": roundtrip_ok},
            "tamper": {k: {"tried": v[0], "refused": v[1]} for k, v in tamper.items()},
            "wrong_key": {"tried": 50, "refused": wrong_key_refused},
            "plaintext_visible_in_envelope": leak,
            "recipient_names_in_header": [r.get("cn") for r in read_header(hidden_cn)[0].get("recipients", [])],
            "policy": _bench_envelope_policy(), "speed": speed,
            "scheme": "ECDH-ES P-256 + HKDF-SHA256 + AES-256-GCM (SSEV1), one key-wrap per recipient"}


def _bench_envelope_policy() -> dict:
    """The hub's rules for what a member may send, checked against the real service."""
    from cryptography.hazmat.primitives.asymmetric import ec

    from encryption.evidence_crypto import Recipient, encrypt_bytes, public_key_raw_b64
    from hub.service import RejectedSubmission

    service = _service(ai=False)
    hub = Recipient.from_certificate(service.hub_identity.cert)
    desk = Recipient.from_certificate(service.desk_identity_cert)
    member_key = ec.generate_private_key(ec.SECP256R1())
    session = service.session_for(service.create_session(public_key_raw_b64(member_key.public_key()), "en")["token"])

    def sealed(payload: dict, recipients=None) -> str:
        return base64.b64encode(encrypt_bytes(json.dumps(payload).encode(), recipients or [hub], "application/json")).decode()

    def refused(fn) -> bool:
        try:
            fn()
            return False
        except (RejectedSubmission, PermissionError, ValueError, KeyError):
            return True
        except Exception:  # noqa: BLE001
            return True

    now = datetime.now(timezone.utc)
    nonce = secrets.token_hex(16)
    good = sealed({"text": "x", "nonce": nonce, "ts": now.isoformat()})
    first_ok = not refused(lambda: service.open_from_member(good, session, "report"))
    checks = {
        "valid envelope accepted": first_ok,
        "replayed envelope refused": refused(lambda: service.open_from_member(good, session, "report")),
        "stale timestamp (10 min) refused": refused(lambda: service.open_from_member(
            sealed({"text": "x", "nonce": secrets.token_hex(16), "ts": (now - timedelta(minutes=10)).isoformat()}), session, "report")),
        "future timestamp (10 min) refused": refused(lambda: service.open_from_member(
            sealed({"text": "x", "nonce": secrets.token_hex(16), "ts": (now + timedelta(minutes=10)).isoformat()}), session, "report")),
        "envelope for the Desk key sent to the hub refused": refused(lambda: service.open_from_member(
            sealed({"text": "x", "nonce": secrets.token_hex(16), "ts": now.isoformat()}, [desk]), session, "report")),
        "evidence the hub could read refused": refused(lambda: service._check_evidence(
            base64.b64encode(encrypt_bytes(b"img", [hub, desk], "image/webp")).decode())),
        "garbage refused": refused(lambda: service.open_from_member(base64.b64encode(os.urandom(300)).decode(), session, "report")),
    }
    service.pool.shutdown(wait=False)
    return checks


# ====================================================================== assessment
_SERVICES = []


def _service(ai: bool):
    workdir = Path(tempfile.mkdtemp(prefix="sentinel-bench-"))
    os.environ["SENTINEL_DB"] = str(workdir / "bench.db")
    os.environ["SENTINEL_EVIDENCE_DIR"] = str(workdir / "evidence")
    os.environ["AI_ENABLED"] = "true" if ai else "false"
    os.environ["AI_ON_SCENARIO"] = "true"
    from core.config import get_settings, reset_settings_cache

    reset_settings_cache()
    from hub.service import SentinelService

    service = SentinelService(get_settings())
    service._sync_followups = True
    _SERVICES.append(service)
    return service


def _messages() -> list[dict]:
    held = json.loads((ROOT / "benchmarks" / "messages_heldout.json").read_text(encoding="utf-8"))["messages"]
    for m in held:
        m["set"] = "held-out"
    scenario = json.loads((ROOT / "scenarios" / "tcs_member_reports.json").read_text(encoding="utf-8"))
    out = list(held)
    for step in scenario["steps"]:
        if step["kind"] != "report":
            continue
        text = step.get("text") or (step.get("media") or {}).get("text") or ""
        if step.get("link") and step["link"] not in text:
            text = f"{text} {step['link']}".strip()
        if text:
            out.append({"id": step["ref"], "lang": step["lang"], "channel": step["channel"], "label": step["truth"],
                        "text": text, "set": "scenario"})
    return out


def _run_pipeline(service, message: dict, idx: int) -> dict:
    from cryptography.hazmat.primitives.asymmetric import ec

    from encryption.evidence_crypto import Recipient, encrypt_bytes, public_key_raw_b64

    key = ec.generate_private_key(ec.SECP256R1())
    session = service.session_for(service.create_session(public_key_raw_b64(key.public_key()), "en", simulated=True)["token"])
    payload = {"text": message["text"], "link": "", "channel": message["channel"], "nonce": secrets.token_hex(16),
               "ts": datetime.now(timezone.utc).isoformat()}
    sealed = base64.b64encode(encrypt_bytes(json.dumps(payload).encode(), [Recipient.from_certificate(service.hub_identity.cert)],
                                            "application/json")).decode()
    started = time.perf_counter()
    report = service.analyse(f"bench-{idx}", session, service.open_from_member(sealed, session, "report"), False, None)
    seconds = time.perf_counter() - started
    a = report["assessment"]
    ai = report.get("ai") or {}
    return {"band": a["band"], "risk": a["risk_percent"], "rules": a.get("rules_percent"), "seconds": round(seconds, 2),
            "ai_used": bool(ai.get("used")), "ai_risk": ai.get("risk_percent"), "ai_verdict": ai.get("verdict"),
            "ai_p_scam": ai.get("p_scam"), "ai_seconds": round((ai.get("latency_ms") or 0) / 1000, 2) if ai.get("used") else None,
            "ai_off": ai.get("off"), "bounded": (a.get("ai") or {}).get("bounded_by"), "ignored": (a.get("ai") or {}).get("ignored")}


def _metrics(rows: list[dict], score_key: str, band_key: str | None = None) -> dict:
    rows = [r for r in rows if r.get(score_key) is not None]
    if not rows:
        return {}
    scams = [r for r in rows if r["label"] == "scam"]
    legit = [r for r in rows if r["label"] == "legit"]
    flagged = (lambda r: r[band_key] in {"suspicious", "very_likely_scam", "new"}) if band_key else (lambda r: r[score_key] >= 30)
    very = (lambda r: r[band_key] == "very_likely_scam") if band_key else (lambda r: r[score_key] >= 70)
    tp = sum(flagged(r) for r in scams)
    fp = sum(flagged(r) for r in legit)
    # AUC: probability a random scam scores higher than a random genuine message
    pairs = [(s[score_key] > g[score_key]) + 0.5 * (s[score_key] == g[score_key]) for s in scams for g in legit]
    brier = statistics.mean(((r[score_key] / 100) - (r["label"] == "scam")) ** 2 for r in rows)
    out = {"n": len(rows), "scams": len(scams), "legit": len(legit),
           "scams_flagged": tp, "scam_recall": round(tp / len(scams), 3) if scams else None,
           "scams_very_likely": sum(very(r) for r in scams),
           "legit_false_alarms": fp, "false_alarm_rate": round(fp / len(legit), 3) if legit else None,
           "legit_very_likely": sum(very(r) for r in legit),
           "precision": round(tp / (tp + fp), 3) if tp + fp else None,
           "auc": round(sum(pairs) / len(pairs), 3) if pairs else None, "brier": round(brier, 3)}
    if band_key:
        out["sent_to_expert"] = sum(r[band_key] == "new" for r in rows)
    return out


def bench_assessment(with_model: bool) -> dict:
    messages = _messages()
    rules_service = _service(ai=False)
    rows = []
    for i, m in enumerate(messages):
        r = _run_pipeline(rules_service, m, i)
        rows.append({"id": m["id"], "set": m["set"], "lang": m["lang"], "channel": m["channel"], "label": m["label"],
                     "hard": bool(m.get("hard")), "rules_band": r["band"], "rules_risk": r["risk"], "rules_seconds": r["seconds"]})
    rules_service.pool.shutdown(wait=False)
    model_info = None
    if with_model:
        ai_service = _service(ai=True)
        status = ai_service.model_status()
        model_info = {k: status.get(k) for k in ("online", "label", "adapter", "device", "models", "server", "error")}
        if not (status.get("online") and status.get("threat_ready")):
            print(f"  !! model server not reachable at {status.get('server')} ({status.get('error') or 'adapter not loaded'}): "
                  "start it with scripts/sentinel.sh model-start, then run this again", flush=True)
        if status.get("online") and status.get("threat_ready"):
            for i, (row, m) in enumerate(zip(rows, messages)):
                r = _run_pipeline(ai_service, m, 10_000 + i)
                row.update({"final_band": r["band"], "final_risk": r["risk"], "ai_used": r["ai_used"], "ai_risk": r["ai_risk"],
                            "ai_verdict": r["ai_verdict"], "ai_p_scam": r["ai_p_scam"], "ai_seconds": r["ai_seconds"],
                            "bounded": r["bounded"], "ignored": r["ignored"], "ai_off": r["ai_off"]})
                print(f"  {row['id']:<4} {row['label']:<5} AI {r['ai_risk']}% ({r['ai_verdict']}) -> final {r['risk']}% {r['band']}"
                      f"  [{r['ai_seconds']} s]", flush=True)
        ai_service.pool.shutdown(wait=False)
    result = {"messages": len(rows), "with_model": with_model, "model": model_info, "rows": rows, "systems": {}}
    for subset in ("all", "held-out", "scenario"):
        sel = rows if subset == "all" else [r for r in rows if r["set"] == subset]
        systems = {"rules only": _metrics(sel, "rules_risk", "rules_band")}
        if any(r.get("ai_used") for r in sel):
            systems["fine-tuned model alone"] = _metrics([r for r in sel if r.get("ai_used")], "ai_risk")
            systems["shipped pipeline (AI first, rules bound)"] = _metrics(sel, "final_risk", "final_band")
        result["systems"][subset] = systems
    lat = [r["ai_seconds"] for r in rows if r.get("ai_seconds")]
    if lat:
        result["ai_latency_s"] = {"median": round(statistics.median(lat), 2), "p95": round(sorted(lat)[int(.95 * (len(lat) - 1))], 2),
                                  "max": max(lat)}
    return result


# ====================================================================== report
def _pct(x) -> str:
    return "—" if x is None else f"{round(100 * x)} %"


def write_report(parts: dict) -> Path:
    lines = ["# Benchmarks", "",
             f"Generated {datetime.now().strftime('%d %b %Y %H:%M')} with `python scripts/benchmark.py"
             f"{' --with-model' if (parts.get('assessment') or {}).get('with_model') else ''}`. Raw numbers: `benchmarks/results/`.", ""]
    m = parts.get("masking")
    if m:
        lines += ["## 1. Masking (personal data removed before the rules, the AI or the Desk see a message)", "",
                  f"{m['messages']} synthetic messages in EN/FR/DE/IT, each with 2–4 planted personal details and 1–3 things that must stay "
                  "visible for the community. A detail counts as masked when its value no longer appears in the output.", "",
                  "| Personal data | Planted | Masked | Recall |", "|---|---|---|---|"]
        for kind, v in m["per_kind"].items():
            lines.append(f"| {kind.replace('_', ' ')} | {v['planted']} | {v['masked']} | {_pct(v['recall'])} |")
        lines += [f"| **all** | | | **{_pct(m['overall_recall'])}** |", "",
                  "| Must stay visible | Total | Kept | Keep-rate |", "|---|---|---|---|"]
        for kind, v in m["keep"].items():
            lines.append(f"| {kind.replace('_', ' ')} | {v['total']} | {v['kept']} | {_pct(v['keep_rate'])} |")
        lines += ["", f"Speed: median {m['ms_per_message']['median']} ms per message (p95 {m['ms_per_message']['p95']} ms).", ""]
        f = m.get("freeform")
        if f:
            base = f.get("baseline") or {}
            lines += ["**Free-form set (the honest number).** The generated messages above use phrasings the masking rules were "
                      f"tuned on. {f['messages']} hand-written member messages with natural, varied phrasing "
                      f"(`benchmarks/pii_freeform.json`): **{f['masked']}/{f['pii']} personal details masked ({_pct(f['recall'])})**, "
                      f"{f['kept']}/{f['keep']} community indicators kept ({_pct(f['keep_rate'])})."
                      + (f" Measured blind, before this set was used to improve the rules: **{base['masked']}/{base['pii']} "
                         f"({_pct(base['masked'] / base['pii'])})**: treat that as the expected rate on messages nobody has seen yet."
                         if base else ""), "",
                      "Still visible: " + (", ".join(f"`{v}`" for v in f["missed"]) or "nothing") + ".",
                      "Wrongly hidden: " + (", ".join(f"`{v}`" for v in f["lost"]) or "nothing") + ".", ""]
        gaps = [k for k, v in m["per_kind"].items() if (v["recall"] or 0) < 0.95]
        if gaps:
            lines += ["Gaps (recall under 95 %): " + ", ".join(g.replace("_", " ") for g in gaps) + ". Examples of what got through:", ""]
            for g in gaps:
                for ex in m["per_kind"][g]["examples_missed"][:2]:
                    lines.append(f"* *{g}*: `{ex}`")
            lines.append("")
    c = parts.get("crypto")
    if c:
        t = c["tamper"]
        lines += ["## 2. Encryption", "", f"Scheme: {c['scheme']}.", "",
                  "| Check | Result |", "|---|---|",
                  f"| Round trips (0–64 KB, two recipients) | {c['roundtrips']['ok']}/{c['roundtrips']['total']} decrypt correctly |",
                  f"| One bit flipped in the header | {t['header']['refused']}/{t['header']['tried']} refused |",
                  f"| One bit flipped in the ciphertext | {t['body']['refused']}/{t['body']['tried']} refused |",
                  f"| One bit flipped in the authentication tag | {t['tag']['refused']}/{t['tag']['tried']} refused |",
                  f"| Opened with a key it was not sealed to | {c['wrong_key']['refused']}/{c['wrong_key']['tried']} refused |",
                  f"| Plaintext visible inside the envelope | {c['plaintext_visible_in_envelope']}/50 |"]
        for name, ok in c["policy"].items():
            lines.append(f"| Hub policy: {name} | {'yes' if ok else '**NO**'} |")
        lines += ["", "| Size | Encrypt | Decrypt | Throughput | Overhead |", "|---|---|---|---|---|"]
        for size, v in c["speed"].items():
            lines.append(f"| {size} | {v['encrypt_ms']} ms | {v['decrypt_ms']} ms | {v['MB_per_s']} MB/s | {v['overhead_bytes']} bytes |")
        lines += ["", "Browser ↔ Python interoperability of the same envelopes is covered by `tests/test_crypto_interop.py`; "
                  "the live attacks (replay, tamper, rogue certificates, unsigned Desk requests) by `scripts/sentinel.sh attack`.", ""]
    a = parts.get("assessment")
    if a:
        lines += ["## 3. Risk assessment", "",
                  f"{a['messages']} labelled messages: the held-out set `benchmarks/messages_heldout.json` (written for this benchmark, "
                  "incl. hard genuine messages and scams without links) and the 30 scenario texts. Text only; one fresh member per message. "
                  "*Flagged* = Suspicious, Very likely or Can't judge yet (the member is told to be careful); AUC = chance a random scam "
                  "scores higher than a random genuine message; Brier = calibration error of score/100 (lower is better).", ""]
        if a.get("model"):
            mi = a["model"]
            lines += [f"Model: {mi.get('label') or '—'} (adapter {mi.get('adapter') or '—'}) on {mi.get('device') or '—'}, "
                      f"server {mi.get('server')}, online: {mi.get('online')}.", ""]
        elif not a["with_model"]:
            lines += ["*Model not included in this run.* Start the model server and run `python scripts/benchmark.py assessment --with-model` "
                      "to add the fine-tuned Apertus and the shipped pipeline.", ""]
        for subset, systems in a["systems"].items():
            lines += [f"**{subset}**", "", "| System | Scams flagged | Very likely | Genuine falsely flagged | Precision | AUC | Brier | To an expert |",
                      "|---|---|---|---|---|---|---|---|"]
            for name, s in systems.items():
                if not s:
                    continue
                lines.append(f"| {name} | {s['scams_flagged']}/{s['scams']} ({_pct(s['scam_recall'])}) | {s['scams_very_likely']}/{s['scams']} | "
                             f"{s['legit_false_alarms']}/{s['legit']} ({_pct(s['false_alarm_rate'])}) | {_pct(s['precision'])} | {s['auc']} | "
                             f"{s['brier']} | {s.get('sent_to_expert', '—')} |")
            lines.append("")
        if a.get("ai_latency_s"):
            l = a["ai_latency_s"]
            lines += [f"Model latency per message: median {l['median']} s, p95 {l['p95']} s, max {l['max']} s.", ""]
        missed = [r for r in a["rows"] if r["label"] == "scam" and r["rules_band"] == "no_indications"]
        false = [r for r in a["rows"] if r["label"] == "legit" and r["rules_band"] in {"suspicious", "very_likely_scam"}]
        lines += ["Rules only: scams shown as *No indications found*: " + (", ".join(r["id"] for r in missed) or "none") +
                  ". Genuine messages flagged: " + (", ".join(r["id"] for r in false) or "none") + ".", ""]
        if any(r.get("ai_used") for r in a["rows"]):
            fm = [r for r in a["rows"] if r["label"] == "scam" and r.get("final_band") == "no_indications"]
            ff = [r for r in a["rows"] if r["label"] == "legit" and r.get("final_band") in {"suspicious", "very_likely_scam"}]
            lines += ["Shipped pipeline: scams shown as *No indications found*: " + (", ".join(r["id"] for r in fm) or "none") +
                      ". Genuine messages flagged: " + (", ".join(r["id"] for r in ff) or "none") + ".", ""]
        lines += ["Caveat: small, hand-written sets (the held-out set has no overlap with the scenario, but we do not have the "
                  "training data, so similar wording may have been seen in training). Treat differences of one or two messages as noise.", ""]
    path = ROOT / "docs" / "BENCHMARKS.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("part", nargs="?", default="all", choices=["all", "masking", "crypto", "assessment"])
    parser.add_argument("--with-model", action="store_true", help="include the fine-tuned Apertus (model server must run)")
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    parts: dict = {}
    for name in ("masking", "crypto", "assessment"):
        file = RESULTS / f"{name}.json"
        if args.part in {"all", name}:
            print(f"== {name}", flush=True)
            started = time.time()
            parts[name] = bench_masking() if name == "masking" else bench_crypto() if name == "crypto" else bench_assessment(args.with_model)
            file.write_text(json.dumps(parts[name], indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"   done in {time.time() - started:.1f} s -> {file.relative_to(ROOT)}", flush=True)
        elif file.exists():
            parts[name] = json.loads(file.read_text(encoding="utf-8"))   # keep earlier parts in the report
    print("report:", write_report(parts).relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

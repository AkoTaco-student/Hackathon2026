#!/usr/bin/env python3
"""Offline evaluation: run the whole scenario in-process (no servers) and score the engine.

Uses a throw-away database and real envelopes (sealed to the hub key, opened in
memory), then reports for every member report: first answer, answer after the
community and expert steps, and ground truth. Exit code 1 if a guard-rail fails:
  * a genuine message shown as "Very likely a scam", or
  * any member-facing text claiming something is safe.

    python scripts/evaluate_scenario.py [--json out.json]
    python scripts/evaluate_scenario.py --with-model      # also ask the fine-tuned Apertus (model server must run)
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def run(scenario_path: str | None = None, workdir: Path | None = None, with_model: bool = False) -> dict:
    workdir = workdir or Path(tempfile.mkdtemp(prefix="sentinel-eval-"))
    os.environ["SENTINEL_DB"] = str(workdir / "eval.db")
    os.environ["SENTINEL_EVIDENCE_DIR"] = str(workdir / "evidence")
    os.environ["AI_ENABLED"] = "true" if with_model else os.environ.get("AI_ENABLED_EVAL", "false")
    from core.config import get_settings, reset_settings_cache
    reset_settings_cache()
    from cryptography.hazmat.primitives.asymmetric import ec

    from encryption.evidence_crypto import Recipient, encrypt_bytes, public_key_raw_b64
    from hub.service import SentinelService
    from simulation.scenario import load, prepare_image, reply_text

    settings = get_settings()
    service = SentinelService(settings)
    scenario = load(scenario_path)
    hub = Recipient.from_certificate(service.hub_identity.cert)
    sessions: dict[str, dict] = {}
    rows: dict[str, dict] = {}
    ids: dict[str, str] = {}

    def seal(payload: dict) -> str:
        payload = {**payload, "nonce": secrets.token_hex(16), "ts": datetime.now(timezone.utc).isoformat()}
        return base64.b64encode(encrypt_bytes(json.dumps(payload).encode(), [hub], "application/json")).decode()

    for step in scenario["steps"]:
        kind = step["kind"]
        if kind == "report":
            if step["persona"] not in sessions:
                key = ec.generate_private_key(ec.SECP256R1())
                created = service.create_session(public_key_raw_b64(key.public_key()), step["lang"], simulated=True)
                sessions[step["persona"]] = service.session_for(created["token"])
            session = sessions[step["persona"]]
            image = prepare_image(step)
            payload = {"text": step.get("text", ""), "link": step.get("link", ""), "channel": step["channel"], "ui_lang": session["lang"]}
            if image:
                payload["image"] = {**image.meta, "b64": base64.b64encode(image.data).decode()}
            opened = service.open_from_member(seal(payload), session, "report")
            report_id = f"eval-{step['ref'].lower()}"
            report = service.analyse(report_id, session, opened, False, None, step["ref"])
            ids[step["ref"]] = report_id
            a = report["assessment"]
            rows[step["ref"]] = {"ref": step["ref"], "lang": step["lang"], "channel": step["channel"], "truth": step["truth"],
                                 "first_band": a["band"], "first_risk": a["risk_percent"] if a["show_needle"] else None,
                                 "first_reasons": [r["key"] for r in a["reasons"]], "image": image.meta["mode"] if image else None,
                                 "ai": {k: (report.get("ai") or {}).get(k) for k in ("used", "off", "risk_percent", "verdict", "tactics", "latency_ms")},
                                 "note": step.get("note", "")}
        elif kind == "expert_campaign":
            report = service.store.report(ids[step["of_ref"]])
            if report.get("campaign_id"):
                service.desk_campaign_decision("tcs-desk", report["campaign_id"], step["decision"], step.get("note"))
        elif kind == "expert_review":
            lang = rows[step["ref"]]["lang"] if rows[step["ref"]]["lang"] in {"en", "fr"} else "en"
            service.desk_review("tcs-desk", ids[step["ref"]], step["verdict"], step.get("risk_percent"), step.get("scam_type"),
                                step.get("brand"), step.get("note"), reply_text(step, lang))
        elif kind == "member_action":
            report = service.store.report(ids[step["ref"]])
            service._add_action(report, step["action"], "scenario")
            if step["action"] in {"paid", "gave_details"}:
                report["urgent"] = True
            service.store.save_report(report)
        elif kind == "member_feedback":
            report = service.store.report(ids[step["ref"]])
            report["feedback"].append({"kind": step["feedback"], "note": step.get("note", "")})
            service.store.save_report(report)

    failures = []
    for ref, row in rows.items():
        report = service.store.report(ids[ref])
        a = report["assessment"]
        row.update({"final_band": a["band"], "final_risk": a["risk_percent"] if a["show_needle"] else None,
                    "final_by": a.get("source") or "engine", "campaign": report.get("campaign_id")})
        if row["truth"] == "legit" and "very_likely_scam" in (row["first_band"], row["final_band"]):
            failures.append(f"{ref}: genuine message shown as very likely scam")
        texts = [m.get("text", "") for m in service.store.messages(ids[ref])] + [a["band_title"], a["band_explain"]]
        if any(w in t.lower() for t in texts for w in (" is safe", "est sûr", "ist sicher", "è sicuro")):
            failures.append(f"{ref}: member-facing text claims 'safe'")
    scams = [r for r in rows.values() if r["truth"] == "scam"]
    legit = [r for r in rows.values() if r["truth"] == "legit"]
    flagged = lambda band: band in {"suspicious", "very_likely_scam", "new"}  # noqa: E731
    summary = {
        "reports": len(rows),
        "scams_flagged_first": sum(flagged(r["first_band"]) for r in scams), "scams": len(scams),
        "scams_very_likely_first": sum(r["first_band"] == "very_likely_scam" for r in scams),
        "scams_very_likely_final": sum(r["final_band"] == "very_likely_scam" for r in scams),
        "sent_to_expert_new": sum(r["first_band"] == "new" for r in rows.values()),
        "legit": len(legit), "legit_no_indications": sum(r["first_band"] == "no_indications" for r in legit),
        "campaigns": len(service.store.campaigns()), "learned_rules": len(service.store.rules()),
        "known_indicators": len(service.store.reputations()),
    }
    with_ai = [r for r in rows.values() if r["ai"].get("used")]
    summary["ai_used"] = len(with_ai)
    summary["ai_alone_right"] = sum((r["ai"]["risk_percent"] >= 50) == (r["truth"] == "scam") for r in with_ai)
    service.pool.shutdown(wait=True)
    return {"rows": list(rows.values()), "summary": summary, "failures": failures}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario")
    parser.add_argument("--json", help="write the full result as JSON")
    parser.add_argument("--with-model", action="store_true", help="use the fine-tuned Apertus on the model server")
    args = parser.parse_args()
    result = run(args.scenario, with_model=args.with_model)
    fmt = "{ref:<4} {lang:<2} {channel:<11} {truth:<5} {ai:<12} {first:<22} -> {final:<22} {by:<8} {note}"
    show = lambda band, risk: f"{band}{'' if risk is None else f' {risk}%'}"  # noqa: E731
    print(fmt.format(ref="ref", lang="ln", channel="channel", truth="truth", ai="AI alone", first="first answer", final="after learning",
                     by="by", note="note"))
    for r in result["rows"]:
        ai = r["ai"]
        ai_text = f"{ai['verdict']} {ai['risk_percent']}%" if ai.get("used") else f"off:{ai.get('off') or '-'}"
        print(fmt.format(ref=r["ref"], lang=r["lang"], channel=r["channel"], truth=r["truth"], ai=ai_text[:12],
                         first=show(r["first_band"], r["first_risk"]), final=show(r["final_band"], r["final_risk"]),
                         by=r["final_by"], note=r["note"][:60]))
    s = result["summary"]
    print(f"\nScams flagged on first answer: {s['scams_flagged_first']}/{s['scams']} "
          f"(very likely: {s['scams_very_likely_first']} first, {s['scams_very_likely_final']} after community + experts); "
          f"sent to an expert as 'Can't judge yet': {s['sent_to_expert_new']}")
    print(f"Genuine messages with 'No indications found': {s['legit_no_indications']}/{s['legit']} (never labelled 'safe')")
    print(f"Campaigns: {s['campaigns']}, learned rules: {s['learned_rules']}, indicators with a verdict: {s['known_indicators']}")
    if s["ai_used"]:
        print(f"Fine-tuned Apertus alone (scam if >= 50%): {s['ai_alone_right']}/{s['ai_used']} right; "
              "the numbers above are after the rules bound it")
    elif args.with_model:
        print("The model server did not answer: start it with scripts/sentinel.sh model-start")
    for failure in result["failures"]:
        print("FAIL:", failure)
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

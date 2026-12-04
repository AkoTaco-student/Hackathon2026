#!/usr/bin/env python3
"""Replay the member-report scenario through the real HTTP APIs.

Each persona is an anonymous member session with its own browser-style key pair;
reports are sealed exactly like the web app does (analysis envelope -> hub key,
optional evidence envelope -> TCS Desk key). Expert steps are sent to the Desk
API with the tcs-desk certificate, unless --manual-expert is given (then the
presenter clicks them in the TCS Intelligence Desk and the runner just reminds you).

    python scripts/run_scenario.py                 # real time (~6 min)
    python scripts/run_scenario.py --speed 3       # 3x faster
    python scripts/run_scenario.py --manual-expert # you play the TCS expert in the Desk
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.config import get_settings  # noqa: E402
from core.transport import HubClient, HubHTTPError  # noqa: E402
from simulation.member_client import MemberAPIError, MemberClient  # noqa: E402
from simulation.scenario import DEFAULT_SCENARIO, load, prepare_image, reply_text  # noqa: E402

BOLD, DIM, RESET = "\033[1m", "\033[2m", "\033[0m"
BAND_COLOUR = {"very_likely_scam": "\033[31m", "suspicious": "\033[33m", "no_indications": "\033[32m", "new": "\033[36m"}


def say(text: str) -> None:
    print(time.strftime("%H:%M:%S"), text, flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", default=str(DEFAULT_SCENARIO))
    parser.add_argument("--speed", type=float, default=1.0, help="time compression factor (2 = twice as fast)")
    parser.add_argument("--member-url", default=None, help="default: SENTINEL member URL (http://localhost:8080)")
    parser.add_argument("--manual-expert", action="store_true", help="do not send expert steps; act in the Desk instead")
    parser.add_argument("--from", dest="start", type=float, default=0, help="skip steps before this offset (seconds)")
    args = parser.parse_args()

    settings = get_settings()
    scenario = load(args.scenario)
    base = args.member_url or settings.member_public_url
    desk = None if args.manual_expert else HubClient.for_identity(settings.desk_identity, settings)
    stop = threading.Event()
    personas: dict[str, MemberClient] = {}
    reports: dict[str, tuple[str, MemberClient]] = {}
    refs_by_id: dict[str, str] = {}

    def on_event_for(persona: str):
        def on_event(ev: dict) -> None:
            rid = ev.get("report_id") or (ev.get("report") or {}).get("report_id")
            ref = refs_by_id.get(rid, "?")
            kind = ev.get("type")
            if kind == "assessment":
                a = ev["report"]["assessment"]
                colour = BAND_COLOUR.get(a["band"], "")
                needle = f"{a['risk_percent']:>3}%" if a.get("show_needle") else "  ? "
                say(f"  {ref} -> {colour}{needle} {a['band_title']}{RESET}  {DIM}{'; '.join(r['key'] for r in a['reasons'])}{RESET}")
            elif kind == "assessment_update":
                a = ev["assessment"]
                say(f"  {ref} updated by {ev.get('by')}: {a['risk_percent']}% {a['band_title']}")
            elif kind == "campaign_alert":
                say(f"  {BOLD}{persona} receives campaign alert:{RESET} {ev['title']} ({ev['report_count']} reports)")
            elif kind == "message":
                m = ev["message"]
                if m["role"] == "expert":
                    say(f"  {BOLD}{persona} gets the TCS expert's answer on {ref}{RESET}")
                elif m["role"] == "system" and m.get("kind") in {"campaign_match", "emergency_plan"}:
                    say(f"  {persona}: {m['kind'].replace('_', ' ')} on {ref}")
        return on_event

    def member(step: dict) -> MemberClient:
        name = step["persona"]
        if name not in personas:
            client = MemberClient(base, lang=step.get("lang", "en") if step.get("lang") in {"en", "fr"} else "en").start()
            client.listen(on_event_for(name), stop)
            personas[name] = client
            time.sleep(0.2)
        return personas[name]

    def report_id(ref: str) -> str:
        return reports[ref][0]

    steps = [s for s in scenario["steps"] if s["at"] >= args.start]
    say(f"{BOLD}{scenario['name']}{RESET}: {len(steps)} steps, member app {base}, "
        f"expert steps {'manual (Desk)' if desk is None else 'automatic'}")
    started = time.monotonic()
    try:
        for step in steps:
            due = (step["at"] - args.start) / max(args.speed, 0.01)
            delay = due - (time.monotonic() - started)
            if delay > 0:
                time.sleep(delay)
            kind = step["kind"]
            try:
                if kind == "report":
                    client = member(step)
                    image = prepare_image(step)
                    rid = client.submit(text=step.get("text", ""), link=step.get("link", ""), channel=step["channel"],
                                        image=image.meta if image else None, image_bytes=image.data if image else None,
                                        consent=step.get("consent", False), scenario_ref=step["ref"],
                                        evidence_bytes=image.evidence if image else None)
                    reports[step["ref"]] = (rid, client)
                    refs_by_id[rid] = step["ref"]
                    extra = f" + {image.meta['mode']} WebP {image.meta['bytes'] // 1024} KB" if image else ""
                    say(f"{step['ref']} {step['persona']} [{step['lang']}/{step['channel']}]{extra}: {DIM}{step.get('note', '')}{RESET}")
                elif kind == "member_feedback":
                    rid, client = reports[step["ref"]]
                    client.feedback(rid, step["feedback"], step.get("note", ""))
                    say(f"{step['ref']} member feedback: {step['feedback']}")
                elif kind == "member_action":
                    rid, client = reports[step["ref"]]
                    client.action(rid, step["action"])
                    say(f"{step['ref']} member did: {step['action']}")
                elif kind == "member_message":
                    rid, client = reports[step["ref"]]
                    client.message(rid, step["text"])
                    say(f"{step['ref']} member asks: {step['text']}")
                elif desk is None:
                    target = step.get("ref") or step.get("of_ref")
                    say(f"{BOLD}>>> Your turn in the Desk:{RESET} {kind.replace('_', ' ')} on {target} "
                        f"({step.get('decision') or step.get('verdict')}) - {step.get('note', '')}")
                elif kind == "expert_campaign":
                    detail = desk.get_json(f"/api/v1/desk/reports/{report_id(step['of_ref'])}")
                    cid = detail.get("campaign_id") or (detail.get("campaign") or {}).get("campaign_id")
                    if not cid:
                        say(f"  (no campaign for {step['of_ref']} yet - skipped)")
                        continue
                    result = desk.post_json(f"/api/v1/desk/campaigns/{cid}/decision", {"decision": step["decision"], "note": step.get("note")})
                    say(f"{BOLD}TCS Desk {step['decision']}s campaign {cid}{RESET}: {result['members_alerted']} member(s) alerted, "
                        f"{len(result['rescored'])} report(s) rescored")
                elif kind == "expert_review":
                    rid, client = reports[step["ref"]]
                    result = desk.post_json(f"/api/v1/desk/reports/{rid}/review", {
                        "verdict": step["verdict"], "risk_percent": step.get("risk_percent"), "scam_type": step.get("scam_type"),
                        "brand": step.get("brand"), "note": step.get("note"), "reply": reply_text(step, client.lang)})
                    say(f"{BOLD}TCS expert reviews {step['ref']}{RESET}: {step['verdict']} -> {result['assessment']['risk_percent']}%; "
                        f"learned {len(result['learned'])} item(s), rescored {len(result['rescored'])}")
            except (MemberAPIError, HubHTTPError, OSError) as exc:
                say(f"  ! {kind} {step.get('ref') or step.get('of_ref')}: {exc}")
        time.sleep(4)
    except KeyboardInterrupt:
        say("interrupted")
    finally:
        stop.set()
    say("scenario finished")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

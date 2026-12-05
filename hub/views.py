"""Read models for the TCS Intelligence Desk. Every number is computed from the store."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from hub.service import SentinelService

QUEUE_LABELS = {"new": "NEW", "disputed": "Disputed", "emerging": "Emerging campaigns", "confirmed": "Confirmed threats",
                "expert": "Expert", "all": "All"}
URGENT_ACTIONS = {"paid", "gave_details"}


def _age_minutes(created_at: str, now: datetime) -> float:
    try:
        return max(0.0, (now - datetime.fromisoformat(created_at)).total_seconds() / 60)
    except ValueError:
        return 0.0


def triage(report: dict, campaign: dict | None, config: dict, now: datetime | None = None) -> dict[str, Any]:
    """Expert-queue priority 0-100. A triage score (how soon an expert should look), NOT a scam probability."""
    cfg = config.get("triage", {})
    weights = cfg.get("weights", {})
    now = now or datetime.now(timezone.utc)
    a = report["assessment"]
    actions = {x["action"] for x in report.get("member_actions", [])}
    kinds = {f["kind"] for f in report.get("feedback", [])}
    harm = 100 if (actions & URGENT_ACTIONS or kinds & {"already_paid", "gave_codes"}) else 60 if "clicked_link" in actions else 0
    risk = 60 if a["band"] == "new" else int(a["risk_percent"])
    level = (campaign or {}).get("level")
    camp = 100 if level == "confirmed" else 60 if level == "suspected" else 0
    count = int((campaign or {}).get("report_count") or 0) + len((report.get("community") or {}).get("known_scam_indicators") or [])
    community = min(100, count * 5)
    recency = max(0.0, 100 * (1 - _age_minutes(report["created_at"], now) / max(1, cfg.get("recency_minutes", 180))))
    uncertainty = 100 if a["band"] == "new" or "wrong_assessment" in kinds else round((1 - float(a.get("reliability") or 0)) * 100)
    parts = [
        {"key": "harm", "label": "Member paid or gave details", "value": harm},
        {"key": "risk", "label": "Engine risk", "value": risk},
        {"key": "campaign", "label": "Campaign match", "value": camp},
        {"key": "community", "label": f"Community reports ({count})", "value": community},
        {"key": "recency", "label": "Recency", "value": int(recency)},
        {"key": "uncertainty", "label": "Low engine confidence", "value": int(uncertainty)},
    ]
    score = sum(weights.get(p["key"], 0) * p["value"] for p in parts)
    if report.get("urgent"):
        score = max(score, cfg.get("urgent_min", 80))
    if a["band"] == "new":
        score = max(score, cfg.get("new_min", 60))
    score = int(round(min(100, score)))
    label = next((lv["id"] for lv in cfg.get("levels", []) if score >= lv["min"]), "LOW")
    for part in parts:
        part["weight"] = weights.get(part["key"], 0)
        part["points"] = round(part["weight"] * part["value"])
    return {"score": score, "level": label, "parts": parts}


def case_state(report: dict) -> dict[str, Any]:
    """Status shown on the Desk: Urgent · paid / Expert / Open / Closed, plus queue tags."""
    actions = {x["action"] for x in report.get("member_actions", [])}
    kinds = {f["kind"] for f in report.get("feedback", [])}
    paid = bool(actions & URGENT_ACTIONS or kinds & {"already_paid", "gave_codes"})
    reviewed = report["status"] == "expert_reviewed" or bool(report.get("expert"))
    needs_expert = not reviewed and (report["status"] in {"new", "disputed"} or report["assessment"]["band"] == "new"
                                     or bool(report.get("urgent")))
    disputed = "wrong_assessment" in kinds and not reviewed
    tags = []
    if report.get("urgent") and not reviewed:
        tags.append("URGENT")
    if report["assessment"]["band"] == "new" and not reviewed:
        tags.append("CAN'T JUDGE")
    if disputed:
        tags.append("DISPUTED")
    if reviewed or (report["status"] == "closed" and not report.get("urgent")):
        display = "Closed"
    elif report.get("urgent") and paid:
        display = "Urgent · paid"
    elif report.get("urgent"):
        display = "Urgent"
    elif needs_expert:
        display = "Expert"
    else:
        display = "Open"
    return {"display_status": display, "needs_expert": needs_expert, "disputed": disputed, "paid": paid, "tags": tags}


def _report_row(report: dict, service: SentinelService, campaigns: dict[str, dict] | None = None) -> dict[str, Any]:
    a = report["assessment"]
    cid = report.get("campaign_id")
    campaign = (campaigns or {}).get(cid) if campaigns is not None else (service.store.campaign(cid) if cid else None)
    fp = report.get("fingerprint", {})
    brand = fp.get("brand")
    feedback = report.get("feedback", [])
    return {
        "report_id": report["report_id"], "created_at": report["created_at"], "status": report["status"],
        "source": report.get("source"), "channel": report.get("channel"), "language": report.get("language"),
        "summary": report.get("summary", "")[:240], "risk_percent": a["risk_percent"], "band": a["band"],
        "band_title": a.get("band_title"), "show_needle": a.get("show_needle", True), "reliability": a.get("reliability"),
        "assessment_source": a.get("source", "engine"), "scam_type": fp.get("scam_type"),
        "scam_type_label": service.channels.scam_type_label(fp.get("scam_type", "unknown"), "en"),
        "brand": brand, "brand_name": service.channels.name(brand, "en") if brand else None,
        "campaign_id": report.get("campaign_id"), "consent": report.get("consent", False),
        "has_image": bool(report.get("image")), "urgent": bool(report.get("urgent")),
        "feedback_kinds": [f["kind"] for f in feedback], "expert_verdict": (report.get("expert") or {}).get("verdict"),
        "indicators": [{"type": i["type"], "value": i["value"]} for i in report["signals"]["indicators"]][:6],
        "case_id": report.get("case_id") or report["report_id"].upper(),
        "ai_percent": (report.get("ai") or {}).get("risk_percent") if (report.get("ai") or {}).get("used") else None,
        "member_actions": [x["action"] for x in report.get("member_actions", [])],
        "version": max(1, len(report.get("engine_history", []))),
        **case_state(report),
        "triage": triage(report, campaign, service.config),
        "campaign_level": (campaign or {}).get("level"), "campaign_title": (campaign or {}).get("title"),
        "campaign_reports": (campaign or {}).get("report_count"),
    }


def report_detail(report: dict, service: SentinelService) -> dict[str, Any]:
    row = _report_row(report, service)
    evidence = service.store.evidence(report["report_id"])
    campaign = service.store.campaign(report.get("campaign_id"))
    return {**row, "text": report.get("text", ""), "link": report.get("link", ""), "ocr_text": report.get("ocr_text", ""),
            "qr": report.get("qr", []), "image": report.get("image"), "privacy": report.get("privacy"),
            "signals": {k: report["signals"].get(k) for k in ("tactics", "brands", "scam_type", "language", "amounts", "official_hosts", "intent", "llm_used")},
            "fingerprint": report.get("fingerprint"), "community": report.get("community"),
            "assessment": report["assessment"], "engine_history": report.get("engine_history", []),
            "expert": report.get("expert"), "feedback": report.get("feedback", []), "ai": report.get("ai"),
            "messages": service.store.messages(report["report_id"]),
            "evidence": {"available": bool(evidence), "size_bytes": evidence["size_bytes"], "expires_at": evidence["expires_at"],
                         "sha256": evidence["sha256"], "codec": evidence["meta"].get("codec")} if evidence else None,
            "campaign": {k: campaign.get(k) for k in ("campaign_id", "title", "level", "report_count", "languages")} if campaign else None,
            "processing_ms": report.get("processing_ms"),
            "versions": [{"version": i + 1, "at": h.get("at"), "by": h.get("by"), "risk": h["final"].get("risk"),
                          "band": h["final"].get("band")} for i, h in enumerate(report.get("engine_history", []))],
            "member_online": service.member_online(report.get("session_id")),
            "last_message_at": (service.store.messages(report["report_id"]) or [{}])[-1].get("created_at"),
            "analyst": (service.store.latest_agent_run(report["report_id"], "case_analyst") or {}).get("result")}


def campaign_view(campaign: dict, service: SentinelService) -> dict[str, Any]:
    reports = [r for r in (service.store.report(rid) for rid in campaign.get("report_ids", [])) if r]
    run = service.store.latest_agent_run(campaign["campaign_id"], "campaign_investigator")
    return {**{k: v for k, v in campaign.items() if k not in {"session_ids"}},
            "brand_name": service.channels.name(campaign.get("brand"), "en") if campaign.get("brand") else None,
            "reports": [_report_row(r, service, {campaign["campaign_id"]: campaign}) for r in reports],
            "bands": {band: sum(1 for r in reports if r["assessment"]["band"] == band)
                      for band in ("no_indications", "suspicious", "very_likely_scam", "new")},
            "investigation": run}


def _series(times: list[datetime], start: datetime, buckets: int, width: timedelta) -> list[int]:
    out = [0] * buckets
    for t in times:
        index = int((t - start) / width)
        if 0 <= index < buckets:
            out[index] += 1
    return out


def desk_snapshot(service: SentinelService, limit: int = 300, rejections: list[dict] | None = None) -> dict[str, Any]:
    store = service.store
    reports = store.reports(limit=limit)
    campaigns = store.campaigns()
    now = datetime.now(timezone.utc)
    window = timedelta(minutes=60)
    start = now - window
    times = [datetime.fromisoformat(r["created_at"]) for r in reports]
    by_id = {c["campaign_id"]: c for c in campaigns}
    rows = [_report_row(r, service, by_id) for r in reports]
    queues = {
        "new": [r for r in rows if r["status"] == "new"],
        "disputed": sorted([r for r in rows if r["status"] == "disputed"], key=lambda r: (not r["urgent"], r["created_at"])),
        "emerging": [campaign_view(c, service) for c in campaigns if c["level"] == "suspected"],
        "confirmed": [campaign_view(c, service) for c in campaigns if c["level"] == "confirmed"],
        "expert": sorted([r for r in rows if r["needs_expert"]], key=lambda r: -r["triage"]["score"]),
        "disputed_cases": sorted([r for r in rows if r["disputed"]], key=lambda r: -r["triage"]["score"]),
        "all": sorted(rows, key=lambda r: -r["triage"]["score"]),
    }
    bands = {b: sum(1 for r in rows if r["band"] == b) for b in ("no_indications", "suspicious", "very_likely_scam", "new")}
    log = store.learning_log(limit=60)
    corrections = [entry for entry in log if entry["action"] == "expert_correction"]
    warned = sum(c.get("members_warned", 0) for c in campaigns)
    reviewed = [r for r in reports if r.get("expert")]
    agreement = sum(1 for r in reviewed if _same_side(r)) / len(reviewed) if reviewed else None
    overview = _overview(service, reports, rows, campaigns, now)
    by_rid = {r["report_id"]: r for r in rows}
    return {
        "generated_at": now.isoformat(),
        "overview": overview,
        "evidence": _evidence_rows(service, by_rid),
        "events": _events(store.learning_log(limit=80), by_rid),
        "reports": rows,
        "queues": queues,
        "queue_counts": {k: len(v) for k, v in queues.items()},
        "campaigns": [campaign_view(c, service) for c in campaigns if c["level"] in {"single", "rejected"}][:30],
        "metrics": {
            "reports_total": store.count_reports(), "reports_hour": store.count_reports(start),
            "new_queue": len(queues["new"]), "disputed": len(queues["disputed"]),
            "urgent": sum(1 for r in queues["disputed"] if r["urgent"]),
            "emerging": len(queues["emerging"]), "confirmed": len(queues["confirmed"]),
            "members_warned": warned, "bands": bands, "corrections": len(corrections),
            "learned_rules": len([r for r in store.rules() if r["active"]]),
            "known_indicators": len(store.reputations()),
            "engine_expert_agreement": None if agreement is None else round(agreement * 100),
            "series": {"reports": _series(times, start, 12, window / 12)},
            "volume_per_minute": _series(times, start, 60, timedelta(minutes=1)),
            "languages": sorted({r["language"] for r in rows if r["language"] and r["language"] != "unknown"}),
        },
        "learning": {"log": log[:40], "rules": store.rules()[:30], "reputation": store.reputations()[:60]},
        "rejections": store.rejections(limit=20),
        "rejection_count": store.rejection_count(),
        "pipeline": service.pipeline_status(),
        "channels": {"scam_types": [{"id": t, "label": service.channels.scam_type_label(t, "en")} for t in service.channels.scam_type_ids()],
                     "organisations": [{"id": o["id"], "name": service.channels.name(o["id"], "en") or o["id"]}
                                       for o in service.channels.organisations]},
    }


def _same_side(report: dict) -> bool:
    history = report.get("engine_history", [])
    first = history[0]["final"]["band"] if history else report["assessment"]["band"]
    verdict = report["expert"]["verdict"]
    if verdict == "scam":
        return first in {"suspicious", "very_likely_scam"}
    if verdict == "legit":
        return first == "no_indications"
    return True


def _overview(service: SentinelService, reports: list[dict], rows: list[dict], campaigns: list[dict], now: datetime) -> dict[str, Any]:
    hour, prev = now - timedelta(hours=1), now - timedelta(hours=2)
    created = [datetime.fromisoformat(r["created_at"]) for r in reports]
    last_hour = sum(1 for t in created if t >= hour)
    prev_hour = sum(1 for t in created if prev <= t < hour)
    waiting = [r for r in rows if r["needs_expert"]]
    week = (now - timedelta(days=7)).isoformat()
    log = service.store.learning_log(limit=3000)
    corrections_week = sum(1 for e in log if e["action"] == "expert_correction" and e["at"] >= week)
    reviewed = [r for r in reports if r.get("expert")][:100]
    agreement = round(100 * sum(1 for r in reviewed if _same_side(r)) / len(reviewed)) if reviewed else None
    labels = service.config.get("member_actions", {}).get("labels", {})
    action_counts = {k: 0 for k in labels}
    for r in rows:
        for a in r["member_actions"]:
            action_counts[a] = action_counts.get(a, 0) + 1
    languages: dict[str, int] = {}
    for r in rows:
        if r["language"] and r["language"] != "unknown":
            languages[r["language"]] = languages.get(r["language"], 0) + 1
    graph_campaigns = [{"campaign_id": c["campaign_id"], "title": c.get("title"), "level": c["level"],
                        "report_count": c.get("report_count", 0),
                        "cases": [{"report_id": rid, "band": (next((x for x in rows if x["report_id"] == rid), {}) or {}).get("band")}
                                  for rid in c.get("report_ids", [])[:12]]}
                       for c in campaigns if c["level"] in {"suspected", "confirmed"}][:8]
    singles = [{"report_id": r["report_id"], "band": r["band"]} for r in rows if not r.get("campaign_id")
               or by_level(campaigns, r["campaign_id"]) in {"single", "rejected"}][:24]
    return {
        "reports_hour": last_hour, "reports_prev_hour": prev_hour, "reports_delta": last_hour - prev_hour,
        "waiting_expert": len(waiting), "urgent": sum(1 for r in waiting if "URGENT" in r["tags"]),
        "paid": sum(1 for r in rows if r["paid"]),
        "emerging": sum(1 for c in campaigns if c["level"] == "suspected"),
        "confirmed": sum(1 for c in campaigns if c["level"] == "confirmed"),
        "members_warned": sum(c.get("members_warned", 0) for c in campaigns),
        "corrections_week": corrections_week, "agreement_last_100": agreement, "reviews_counted": len(reviewed),
        "member_actions": [{"action": k, "label": labels.get(k, k), "count": v} for k, v in action_counts.items()],
        "member_actions_total": sum(1 for r in rows if r["member_actions"]),
        "languages": [{"language": k, "count": v} for k, v in sorted(languages.items(), key=lambda kv: -kv[1])],
        "graph": {"campaigns": graph_campaigns, "singles": singles},
        "incoming": rows[:12],
    }


def by_level(campaigns: list[dict], campaign_id: str) -> str | None:
    return next((c["level"] for c in campaigns if c["campaign_id"] == campaign_id), None)


def _evidence_rows(service: SentinelService, rows: dict[str, dict]) -> list[dict]:
    out = []
    for e in service.store.evidence_list():
        row = rows.get(e["report_id"], {})
        out.append({"report_id": e["report_id"], "case_id": row.get("case_id", e["report_id"]),
                    "filename": f"{e['report_id']}.ssev", "size_bytes": e["size_bytes"], "sha256": e["sha256"],
                    "created_at": e["created_at"], "expires_at": e["expires_at"], "codec": e["meta"].get("codec"),
                    "recipient": e["meta"].get("recipient"), "band": row.get("band")})
    return out


def _events(log: list[dict], rows: dict[str, dict]) -> list[dict]:
    out = []
    for e in log:
        rid = e.get("report_id")
        out.append({"at": e["at"], "actor": e["actor"], "action": e["action"],
                    "case_id": rows.get(rid, {}).get("case_id") if rid else None, "report_id": rid,
                    "detail": {k: v for k, v in e.items() if k not in {"at", "actor", "action"}}})
    return out

"""Read models for the TCS Intelligence Desk. Every number is computed from the store."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from hub.service import SentinelService

QUEUE_LABELS = {"new": "NEW", "disputed": "Disputed", "emerging": "Emerging campaigns", "confirmed": "Confirmed threats"}


def _report_row(report: dict, service: SentinelService) -> dict[str, Any]:
    a = report["assessment"]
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
            "processing_ms": report.get("processing_ms")}


def campaign_view(campaign: dict, service: SentinelService) -> dict[str, Any]:
    reports = [r for r in (service.store.report(rid) for rid in campaign.get("report_ids", [])) if r]
    run = service.store.latest_agent_run(campaign["campaign_id"], "campaign_investigator")
    return {**{k: v for k, v in campaign.items() if k not in {"session_ids"}},
            "brand_name": service.channels.name(campaign.get("brand"), "en") if campaign.get("brand") else None,
            "reports": [_report_row(r, service) for r in reports],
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
    rows = [_report_row(r, service) for r in reports]
    queues = {
        "new": [r for r in rows if r["status"] == "new"],
        "disputed": sorted([r for r in rows if r["status"] == "disputed"], key=lambda r: (not r["urgent"], r["created_at"])),
        "emerging": [campaign_view(c, service) for c in campaigns if c["level"] == "suspected"],
        "confirmed": [campaign_view(c, service) for c in campaigns if c["level"] == "confirmed"],
    }
    bands = {b: sum(1 for r in rows if r["band"] == b) for b in ("no_indications", "suspicious", "very_likely_scam", "new")}
    log = store.learning_log(limit=60)
    corrections = [entry for entry in log if entry["action"] == "expert_correction"]
    warned = sum(c.get("members_warned", 0) for c in campaigns)
    reviewed = [r for r in reports if r.get("expert")]
    agreement = sum(1 for r in reviewed if _same_side(r)) / len(reviewed) if reviewed else None
    return {
        "generated_at": now.isoformat(),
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

"""Community knowledge: campaigns, indicator reputation, learned rules, rescoring.

This is where the two jury points live:

* Community loop - a new report that shares an IBAN / domain / phone number
  (or the same lure: scam type + impersonated brand, in any language) with
  earlier reports joins their campaign and gets a higher score; once an expert
  confirms the campaign, every member who reported it gets a campaign alert,
  and every later match scores as "confirmed by TCS".
* Learning from corrections - when an expert overrides a score, the report's
  indicators get a reputation and, if the engine was wrong about the pattern,
  a learned rule is created. All open reports are re-scored immediately and the
  before/after is written to the learning log.
"""
from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, Callable

from analysis.channels import Channels
from analysis.decision import decide, fingerprint
from hub.store import Store, iso, utcnow

Notify = Callable[[str, dict], None]          # (session_id, payload) -> None
DeskEvent = Callable[[dict], None]


class Knowledge:
    def __init__(self, store: Store, config: dict[str, Any], channels: Channels,
                 notify: Notify | None = None, desk_event: DeskEvent | None = None) -> None:
        self.store = store
        self.config = config
        self.channels = channels
        self.notify = notify or (lambda session_id, payload: None)
        self.on_change: Callable[[dict, str], None] | None = None   # member chat gets a new Diagnosis card
        self.desk_event = desk_event or (lambda payload: None)

    # ------------------------------------------------------------------ lookup
    @property
    def strong_types(self) -> list[str]:
        return list(self.config.get("campaigns", {}).get("strong_indicators", []))

    def _indicator_items(self, signals: dict) -> list[dict]:
        official = set(signals.get("official_hosts", []))
        return [i for i in signals.get("indicators", [])
                if i["type"] in self.strong_types and not (i["type"] == "domain" and i["value"] in official)]

    @staticmethod
    def lure_ok(signals: dict) -> bool:
        """A shared lure (scam type + brand) alone may link a report to a campaign only if the report itself
        shows scam tactics and does not point to the brand's official website (genuine messages share lures too)."""
        tactics = {t["name"] for t in signals.get("tactics", [])} - {"impersonation"}
        return bool(tactics) and not signals.get("official_hosts")

    def find_campaign(self, fp: dict, exclude_report: str | None = None, lure_ok: bool = True) -> tuple[dict | None, str | None]:
        votes: dict[str, list[str]] = {}
        for key in fp.get("indicator_keys", []):
            kind, _, value = key.partition(":")
            for report_id in self.store.reports_with_indicator(kind, value):
                if report_id == exclude_report:
                    continue
                report = self.store.report(report_id)
                if report and report.get("campaign_id"):
                    votes.setdefault(report["campaign_id"], []).append(key)
        if votes:
            best = max(votes, key=lambda cid: (len(set(votes[cid])), self._level_rank(cid)))
            campaign = self.store.campaign(best)
            if campaign:
                return campaign, "shared " + ", ".join(sorted(set(votes[best]))[:3])
        if lure_ok and fp.get("lure"):
            window = timedelta(days=int(self.config.get("campaigns", {}).get("window_days", 30)))
            for campaign in self.store.campaigns(since=utcnow() - window):
                if campaign.get("lure") == fp["lure"] and campaign["level"] != "rejected":
                    return campaign, f"same lure ({fp['lure'].replace('|', ' / ')})"
        return None, None

    def _level_rank(self, campaign_id: str) -> int:
        campaign = self.store.campaign(campaign_id) or {}
        return {"confirmed": 3, "suspected": 2, "single": 1}.get(campaign.get("level"), 0)

    def community_for(self, signals: dict, fp: dict, exclude_report: str | None = None) -> dict[str, Any]:
        known, legit = [], []
        for item in self._indicator_items(signals):
            rep = self.store.reputation(item["type"], item["value"])
            if rep and rep["label"] == "scam":
                known.append({**item, "ref": rep.get("ref")})
            elif rep and rep["label"] == "legit":
                legit.append(item)
        campaign, match = self.find_campaign(fp, exclude_report, lure_ok=self.lure_ok(signals))
        community: dict[str, Any] = {"known_scam_indicators": known[:3], "legit_indicators": legit,
                                     "learned_rules": self.store.rules_for(fp["pattern"]), "campaign": None}
        if campaign and campaign["level"] != "rejected":
            others = [r for r in campaign.get("report_ids", []) if r != exclude_report]
            community["campaign"] = {"campaign_id": campaign["campaign_id"], "level": campaign["level"],
                                     "report_count": len(others), "match": match}
        return community

    def assess(self, signals: dict, lang: str, exclude_report: str | None = None) -> tuple[dict, dict, dict]:
        fp = fingerprint(signals, self.strong_types)
        community = self.community_for(signals, fp, exclude_report)
        assessment = decide(signals, fp, community, self.config, self.channels, lang)
        return fp, community, assessment

    # ------------------------------------------------------------------ campaigns
    def assign_campaign(self, report: dict) -> dict | None:
        fp = report["fingerprint"]
        if not fp.get("indicator_keys") and not fp.get("lure"):
            return None
        campaign, match = self.find_campaign(fp, report["report_id"], lure_ok=self.lure_ok(report["signals"]))
        if campaign is None and report["assessment"]["band"] == "no_indications":
            return None  # no scam signs and nothing in common with earlier reports
        now = iso()
        if campaign is None:
            brand_name = self.channels.name(fp.get("brand"), "en") or "unknown sender"
            campaign = {
                "campaign_id": "cmp-" + uuid.uuid4().hex[:8], "created_at": now, "level": "single",
                "lure": fp.get("lure"), "scam_type": fp.get("scam_type"), "brand": fp.get("brand"),
                "title": f"{self.channels.scam_type_label(fp.get('scam_type', 'unknown'), 'en')} · {brand_name}",
                "report_ids": [], "session_ids": [], "languages": [], "channels": [], "indicator_keys": [],
                "first_seen": now, "members_warned": 0, "history": [{"at": now, "event": "created"}],
            }
            match = "new campaign"
        if report["report_id"] not in campaign["report_ids"]:
            campaign["report_ids"].append(report["report_id"])
        if report.get("session_id") and report["session_id"] not in campaign["session_ids"]:
            campaign["session_ids"].append(report["session_id"])
        for field, value in (("languages", fp.get("language")), ("channels", fp.get("channel"))):
            if value and value != "unknown" and value not in campaign[field]:
                campaign[field].append(value)
        campaign["indicator_keys"] = sorted(set(campaign["indicator_keys"]) | set(fp.get("indicator_keys", [])))
        if not campaign.get("lure") and fp.get("lure"):
            campaign["lure"], campaign["scam_type"], campaign["brand"] = fp["lure"], fp["scam_type"], fp["brand"]
        campaign["report_count"] = len(campaign["report_ids"])
        campaign["member_count"] = len(campaign["session_ids"]) or campaign["report_count"]
        campaign["last_seen"] = now
        risks = [r["assessment"]["risk_percent"] for r in (self.store.report(rid) for rid in campaign["report_ids"]) if r]
        campaign["max_risk"] = max(risks + [report["assessment"]["risk_percent"]])
        previous = campaign["level"]
        threshold = int(self.config.get("campaigns", {}).get("suspected_min_reports", 2))
        if previous == "single" and campaign["report_count"] >= threshold:
            campaign["level"] = "suspected"
            campaign["history"].append({"at": now, "event": "suspected", "reports": campaign["report_count"]})
        if previous == "confirmed":
            campaign["members_warned"] = campaign.get("members_warned", 0) + 1   # this member was warned on submit
        self.store.save_campaign(campaign)
        report["campaign_id"], report["campaign_match"] = campaign["campaign_id"], match
        campaign["_level_changed"] = previous != campaign["level"]
        return campaign

    def decide_campaign(self, campaign_id: str, decision: str, actor: str, note: str | None = None) -> dict:
        campaign = self.store.campaign(campaign_id)
        if not campaign:
            raise KeyError(campaign_id)
        label = "scam" if decision == "confirm" else "legit"
        campaign["level"] = "confirmed" if decision == "confirm" else "rejected"
        campaign["decided_by"], campaign["decided_at"], campaign["note"] = actor, iso(), note
        campaign["history"].append({"at": iso(), "event": campaign["level"], "by": actor})
        keys = set()
        for report_id in campaign["report_ids"]:
            report = self.store.report(report_id)
            if not report:
                continue
            for item in self._indicator_items(report["signals"]):
                self.store.set_reputation(item["type"], item["value"], label, "campaign", campaign_id)
                keys.add(f"{item['type']}:{item['value']}")
        alerted = 0
        if decision == "confirm":
            for session_id in campaign["session_ids"]:
                self.notify(session_id, {"type": "campaign_alert", "campaign_id": campaign_id,
                                         "report_count": campaign["report_count"], "title": campaign["title"]})
                alerted += 1
            campaign["members_warned"] = campaign.get("members_warned", 0) + alerted
        self.store.save_campaign(campaign)
        changes = self.rescore(reason=f"campaign {campaign_id} {campaign['level']}", keys=keys, pattern=None,
                               lure=campaign.get("lure"))
        self.store.log(actor, f"campaign_{campaign['level']}", {
            "campaign_id": campaign_id, "title": campaign["title"], "indicators": sorted(keys)[:12],
            "members_alerted": alerted, "rescored": changes, "note": note})
        self.desk_event({"type": "campaign", "campaign_id": campaign_id, "level": campaign["level"]})
        return {"campaign": campaign, "rescored": changes, "members_alerted": alerted}

    # ------------------------------------------------------------------ expert corrections
    def expert_review(self, report_id: str, verdict: str, actor: str, risk_percent: int | None = None,
                      scam_type: str | None = None, brand: str | None = None, note: str | None = None) -> dict:
        report = self.store.report(report_id)
        if not report:
            raise KeyError(report_id)
        before = report["assessment"]
        signals = report["signals"]
        if scam_type and scam_type in self.channels.scam_type_ids():
            signals["scam_type"] = scam_type
        if brand and self.channels.organisation(brand) and brand not in signals["brands"]:
            signals["brands"].insert(0, brand)
        fp = fingerprint(signals, self.strong_types)
        report["fingerprint"] = fp
        label = {"scam": "scam", "legit": "legit"}.get(verdict)
        learned = []
        if label:
            for item in self._indicator_items(signals):
                self.store.set_reputation(item["type"], item["value"], label, "expert", report_id)
                learned.append(f"{item['type']}:{item['value']} → {label}")
        rule = None
        engine_band = before.get("band")
        comm = self.config.get("community", {})
        if label == "scam" and fp["scam_type"] != "unknown" and engine_band != "very_likely_scam":
            rule = {"rule_id": "rule-" + uuid.uuid4().hex[:6], "pattern": fp["pattern"], "label": "scam",
                    "strength": comm.get("learned_pattern", 0.6), "source_report": report_id,
                    "note": note or f"expert marked {engine_band} report as scam"}
        elif label == "legit" and engine_band in {"suspicious", "very_likely_scam"} and fp["scam_type"] != "unknown":
            rule = {"rule_id": "rule-" + uuid.uuid4().hex[:6], "pattern": fp["pattern"], "label": "legit",
                    "damping": 0.4, "source_report": report_id, "note": note or f"expert marked {engine_band} report as genuine"}
        if rule:
            self.store.add_rule(rule)
            learned.append(f"rule {rule['rule_id']}: {rule['pattern']} → {rule['label']}")

        _fp, _community, engine_after = self.assess(signals, report.get("ui_lang", "en"), exclude_report=report_id)
        final = dict(engine_after)
        if risk_percent is not None or label:
            percent = risk_percent if risk_percent is not None else (max(90, engine_after["risk_percent"]) if label == "scam"
                                                                     else min(15, engine_after["risk_percent"]))
            percent = max(int(self.config.get("floor_percent", 3)), min(99, int(percent)))
            band = next(b["id"] for b in self.config["bands"] if b["min"] <= percent < b["max"])
            texts = self.config["band_text"][band]
            lang = report.get("ui_lang", "en")
            final.update({"risk_percent": percent, "band": band, "show_needle": True, "needs_expert": False,
                          "band_title": texts["title"].get(lang, band), "band_explain": texts["explain"].get(lang, "")})
        final["source"] = "expert"
        report["expert"] = {"verdict": verdict, "risk_percent": final["risk_percent"], "by": actor, "at": iso(),
                            "note": note, "scam_type": signals["scam_type"], "brand": fp.get("brand")}
        report["engine_history"] = report.get("engine_history", []) + [
            {"at": iso(), "by": actor, "before": {"risk": before["risk_percent"], "band": before["band"]},
             "engine_after": {"risk": engine_after["risk_percent"], "band": engine_after["band"]},
             "final": {"risk": final["risk_percent"], "band": final["band"]}}]
        report["assessment"] = final
        report["status"] = "expert_reviewed"
        self.store.save_report(report)
        changes = self.rescore(reason=f"expert review of {report_id}", keys=set(fp["indicator_keys"]), pattern=fp["pattern"],
                               skip=report_id)
        self.store.log(actor, "expert_correction", {
            "report_id": report_id, "verdict": verdict,
            "before": {"risk": before["risk_percent"], "band": before["band"]},
            "after": {"risk": final["risk_percent"], "band": final["band"]},
            "learned": learned, "rescored": changes, "note": note})
        if report.get("session_id"):
            self.notify(report["session_id"], {"type": "assessment_update", "report_id": report_id,
                                               "assessment": final, "by": "expert"})
            if self.on_change:
                self.on_change(report, "expert")
        self.desk_event({"type": "report", "report_id": report_id, "change": "expert_reviewed"})
        return {"report": report, "learned": learned, "rescored": changes}

    # ------------------------------------------------------------------ rescoring
    def rescore(self, reason: str, keys: set[str], pattern: str | None, skip: str | None = None,
                lure: str | None = None) -> list[dict]:
        """Re-run the decision engine on open reports affected by new knowledge."""
        affected: set[str] = set()
        for key in keys:
            kind, _, value = key.partition(":")
            affected.update(self.store.reports_with_indicator(kind, value))
        window = utcnow() - timedelta(days=int(self.config.get("campaigns", {}).get("window_days", 30)))
        for report in self.store.reports(limit=2000, where="WHERE created_at>=?", params=(iso(window),)):
            fp = report.get("fingerprint", {})
            if pattern and fp.get("pattern") == pattern:
                affected.add(report["report_id"])
            if lure and fp.get("lure") == lure and self.lure_ok(report.get("signals", {})):
                affected.add(report["report_id"])
        changes = []
        for report_id in sorted(affected):
            if report_id == skip:
                continue
            report = self.store.report(report_id)
            if not report or report.get("status") == "expert_reviewed":
                continue
            old = report["assessment"]
            _fp, community, new = self.assess(report["signals"], report.get("ui_lang", "en"), exclude_report=report_id)
            if (new["risk_percent"], new["band"]) == (old["risk_percent"], old["band"]):
                continue
            report["assessment"] = new
            report["engine_history"] = report.get("engine_history", []) + [
                {"at": iso(), "by": "rescore", "reason": reason, "before": {"risk": old["risk_percent"], "band": old["band"]},
                 "final": {"risk": new["risk_percent"], "band": new["band"]}}]
            if report["status"] == "new" and new["band"] != "new":
                report["status"] = "assessed"
            self.store.save_report(report)
            changes.append({"report_id": report_id, "before": old["risk_percent"], "after": new["risk_percent"],
                            "band_before": old["band"], "band_after": new["band"]})
            if report.get("session_id"):
                self.notify(report["session_id"], {"type": "assessment_update", "report_id": report_id,
                                                   "assessment": new, "by": "learning"})
                if self.on_change:
                    self.on_change(report, "learning")
        if changes:
            self.desk_event({"type": "rescored", "count": len(changes)})
        return changes

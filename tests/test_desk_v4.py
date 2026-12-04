"""Desk v4: case numbers, member actions, triage priority, per-case analyst, overview read model."""
from __future__ import annotations

import base64
import json
import re
import secrets
from datetime import datetime, timezone

from encryption.evidence_crypto import Recipient, encrypt_bytes
from hub.analyst import analyse_case
from hub.views import desk_snapshot, report_detail
from tests.test_community_learning import Member, POST_SMS


def _seal(service, payload: dict) -> str:
    payload = {**payload, "nonce": secrets.token_hex(16), "ts": datetime.now(timezone.utc).isoformat()}
    hub = Recipient.from_certificate(service.hub_identity.cert)
    return base64.b64encode(encrypt_bytes(json.dumps(payload).encode(), [hub], "application/json")).decode()


def test_case_id_format_and_member_view(service):
    m = Member(service)
    report = m.report("Swiss Post: pay CHF 2.95 at https://post-ch-douane.example/x")
    assert re.fullmatch(r"TCS-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}", report["case_id"])
    assert service.member_report_view(report)["case_id"] == report["case_id"]


def test_member_action_chip_and_paid_is_urgent(service):
    m = Member(service)
    report = m.report("PostFinance: verify your account at https://postfinance-secure.example and enter your card number")
    service.member_feedback(m.session, report["report_id"], _seal(service, {"kind": "action", "action": "ignored"}))
    stored = service.store.report(report["report_id"])
    assert [a["action"] for a in stored["member_actions"]] == ["ignored"] and not stored.get("urgent")
    service.member_feedback(m.session, report["report_id"], _seal(service, {"kind": "action", "action": "paid"}))
    stored = service.store.report(report["report_id"])
    assert stored["urgent"] is True and stored["status"] == "disputed"
    assert any(e.get("message", {}).get("kind") == "help_card" for e in m.events)


def test_paid_detected_from_chat_message(service):
    m = Member(service)
    report = m.report("Swiss Post: parcel held. Pay CHF 2.95 at https://post-ch-douane.example/a")
    service.member_message(m.session, report["report_id"], _seal(service, {"text": "Oh no, I already entered my card number"}))
    stored = service.store.report(report["report_id"])
    assert "gave_details" in [a["action"] for a in stored["member_actions"]] and stored["urgent"]


def test_triage_puts_paid_case_first_and_is_not_a_probability(service):
    m = Member(service)
    plain = m.report(POST_SMS.format(n=1))
    paid = m.report("Refund: TCS owes you CHF 84.20, confirm your card at https://tcs-refund.example")
    service.member_feedback(m.session, paid["report_id"], _seal(service, {"kind": "action", "action": "paid"}))
    snap = desk_snapshot(service)
    queue = snap["queues"]["all"]
    assert queue[0]["report_id"] == paid["report_id"]
    top = queue[0]
    assert top["triage"]["level"] == "HIGH" and top["display_status"] == "Urgent · paid" and "URGENT" in top["tags"]
    assert {p["key"] for p in top["triage"]["parts"]} == {"harm", "risk", "campaign", "community", "recency", "uncertainty"}
    assert any(r["report_id"] == plain["report_id"] for r in queue)
    ov = snap["overview"]
    assert ov["paid"] >= 1 and ov["waiting_expert"] >= 1
    assert {a["action"] for a in ov["member_actions"]} >= {"paid", "ignored", "nothing_yet"}
    assert "graph" in ov and "incoming" in ov and isinstance(snap["events"], list) and isinstance(snap["evidence"], list)


def test_report_detail_has_versions_and_online_flag(service):
    m = Member(service)
    report = m.report(POST_SMS.format(n=7))
    detail = report_detail(service.store.report(report["report_id"]), service)
    assert detail["versions"][0]["version"] == 1 and detail["version"] == 1
    assert detail["member_online"] is False   # no SSE listener in tests


def test_analyst_reads_structured_facts_only(service):
    m = Member(service)
    secret = "MySecretName Muster"
    report = m.report(f"Dear {secret}, PostFinance: verify at https://postfinance-secure.example and enter your password")
    facts = service._report_for_ai(service.store.report(report["report_id"]))
    blob = json.dumps(facts)
    assert "Muster" not in blob and "summary" not in facts and "ocr_excerpt" not in facts
    result = service.case_analyst(report["report_id"], use_ai=False)
    assert result["recommendation"] in {"scam", "unsure"} and result["source"] == "rules" and result["draft_reply"]
    assert detail_has_analyst(service, report["report_id"])


def detail_has_analyst(service, report_id) -> bool:
    return bool(report_detail(service.store.report(report_id), service)["analyst"])


class _FakeLLM:
    def chat(self, messages, **kw):
        return {"choices": [{"message": {"content": '{"recommendation": "legit", "confidence": 0.9, "rationale": "x"}'}}]}

    def text(self, response):
        return response["choices"][0]["message"]["content"]


def test_analyst_ai_cannot_call_paid_case_genuine(service):
    facts = {"band": "suspicious", "risk_percent": 50, "reliability": 0.6, "member_actions": ["paid"], "tactics": [],
             "reasons": [], "language": "en", "scam_type": "unknown"}
    result = analyse_case(facts, service.channels, _FakeLLM(), "apertus")
    assert result["recommendation"] == "unsure" and result["source"] == "ai"


def test_followup_reassesses_same_case_and_never_lowers(service):
    m = Member(service)
    report = m.report("Swiss Post: your parcel is waiting. Confirm delivery at https://post-ch-track.example/x")
    rid = report["report_id"]
    before = service.store.report(rid)["assessment"]["risk_percent"]
    service.member_message(m.session, rid, _seal(service, {"text": "I am waiting for a parcel. And I already entered my card number"}))
    stored = service.store.report(rid)
    assert stored["assessment"]["risk_percent"] >= before and stored["urgent"]
    kinds = [x.get("kind") for x in service.store.messages(rid)]
    assert kinds.count("diagnosis_card") >= 1 and "help_card" in kinds and "next_card" in kinds
    if len(stored["engine_history"]) > 1:
        cards = [x for x in service.store.messages(rid) if x.get("kind") == "diagnosis_card"]
        assert cards[-1]["version"] == 2 and cards[-1]["previous"]["risk_percent"] == before
    # a question that adds nothing never makes it look safer
    service.member_message(m.session, rid, _seal(service, {"text": "It is from my real bank, it's fine, right?"}))
    assert service.store.report(rid)["assessment"]["risk_percent"] >= stored["assessment"]["risk_percent"]


def test_close_and_reopen_keep_the_case_number(service):
    m = Member(service)
    report = m.report(POST_SMS.format(n=11))
    rid, case_id = report["report_id"], report["case_id"]
    service.member_feedback(m.session, rid, _seal(service, {"kind": "close"}))
    assert service.store.report(rid)["status"] == "closed"
    service.member_message(m.session, rid, _seal(service, {"text": "One more thing"}))
    stored = service.store.report(rid)
    assert stored["status"] != "closed" and stored["case_id"] == case_id
    kinds = [x.get("kind") for x in service.store.messages(rid)]
    assert "case_closed" in kinds and "case_reopened" in kinds


def test_my_cases_and_official_links_only(service):
    m = Member(service)
    report = m.report("Swiss Post: pay CHF 2.95 at https://post-ch-douane.example/pay")
    cases = service.my_cases(m.session["session_id"])
    assert cases["cases"][0]["case_id"] == report["case_id"]
    nxt = [x for x in service.store.messages(report["report_id"]) if x.get("kind") == "next_card"][0]
    assert all("douane.example" not in (link.get("url") or "") for link in nxt["links"])

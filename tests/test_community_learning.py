"""Community loop and learning from experts (in-process, real envelopes)."""
from __future__ import annotations

import base64
import json
import secrets
from datetime import datetime, timezone

from cryptography.hazmat.primitives.asymmetric import ec

from encryption.evidence_crypto import Recipient, encrypt_bytes, public_key_raw_b64

POST_SMS = "Swiss Post: parcel held at customs. Pay CHF 2.95 at https://post-ch-douane.example/{n}"


class Member:
    def __init__(self, service, lang="en"):
        self.service = service
        key = ec.generate_private_key(ec.SECP256R1())
        token = service.create_session(public_key_raw_b64(key.public_key()), lang)["token"]
        self.session = service.session_for(token)
        self.events: list[dict] = []
        sid = self.session["session_id"]
        original = service.notify_member

        def capture(session_id, payload, _orig=original):
            if session_id == sid:
                self.events.append(payload)
            _orig(session_id, payload)
        service.notify_member = capture
        service.knowledge.notify = capture

    def report(self, text, channel="sms", ref=None):
        payload = {"text": text, "channel": channel, "nonce": secrets.token_hex(16), "ts": datetime.now(timezone.utc).isoformat()}
        hub = Recipient.from_certificate(self.service.hub_identity.cert)
        sealed = base64.b64encode(encrypt_bytes(json.dumps(payload).encode(), [hub], "application/json")).decode()
        opened = self.service.open_from_member(sealed, self.session, "report")
        return self.service.analyse(ref or "rep-" + secrets.token_hex(4), self.session, opened, False, None)


def test_campaign_confirmation_alerts_reporters_and_warns_next_member(service):
    a, b = Member(service, "fr"), Member(service)
    r1 = a.report(POST_SMS.format(n="fr"))
    r2 = b.report(POST_SMS.format(n="de"))
    campaign = service.store.campaign(r1["campaign_id"])
    assert r1["campaign_id"] == r2["campaign_id"] and campaign["level"] == "suspected"

    result = service.desk_campaign_decision("tcs-desk", campaign["campaign_id"], "confirm", "wave")
    assert result["members_alerted"] == 2
    assert any(e.get("type") == "campaign_alert" for e in a.events)

    c = Member(service)
    r3 = c.report("Your parcel is waiting, release it at https://post-ch-douane.example/x")
    assert r3["assessment"]["band"] == "very_likely_scam"
    assert r3["assessment"]["reasons"][0]["key"] in {"confirmed_campaign", "known_scam_indicator"}


def test_expert_verdict_on_new_case_raises_next_report_with_same_phone(service):
    m = Member(service)
    first = m.report("Hello! Earn 300 CHF per day liking videos. Contact our recruiter +41 76 555 12 34, places are limited.", "whatsapp")
    assert first["assessment"]["band"] == "new" and first["status"] == "new"
    review = service.desk_review("tcs-desk", first["report_id"], "scam", 92, "job_offer", None, "job scam", "This is a scam.")
    assert any(item.startswith("phone:") for item in review["learned"])
    assert any(e.get("type") == "assessment_update" and e["assessment"]["source"] == "expert" for e in m.events)
    assert any(e.get("type") == "message" and e["message"]["role"] == "expert" for e in m.events)

    nxt = Member(service).report("Homeoffice: verdienen Sie 300 CHF pro Tag, schreiben Sie +41 76 555 12 34", "whatsapp")
    assert nxt["assessment"]["band"] == "very_likely_scam"
    assert "known_scam_indicator" in [r["key"] for r in nxt["assessment"]["reasons"]]


def test_expert_correction_creates_rule_that_scores_new_pattern(service):
    m = Member(service, "fr")
    under = m.report("Bonjour, intéressé par votre annonce sur Tutti. J'ai payé, pour recevoir l'argent cliquez https://a-pay.example", "marketplace")
    assert under["assessment"]["band"] == "suspicious"
    review = service.desk_review("tcs-desk", under["report_id"], "scam", 93, "marketplace_payment", None, "classic", None)
    assert any(item.startswith("rule ") for item in review["learned"])
    other = Member(service).report("Hi, about your ad on Ricardo: I paid, to receive the money click https://b-pay.example", "marketplace")
    assert "learned_pattern" in [r["key"] for r in other["assessment"]["reasons"]]
    assert other["assessment"]["risk_percent"] > under["engine_history"][0]["final"]["risk"]
    log = service.store.learning_log()
    assert log[0]["action"] == "expert_correction" and log[0]["before"]["band"] == "suspicious"


def test_genuine_message_never_joins_campaign_by_lure(service):
    a, b = Member(service), Member(service)
    a.report(POST_SMS.format(n="1"))
    b.report(POST_SMS.format(n="2"))
    genuine = Member(service).report("Die Post: Ihre Sendung wird heute zugestellt. Sendungsverfolgung: https://www.post.ch/sendungen")
    assert genuine.get("campaign_id") is None and genuine["assessment"]["band"] == "no_indications"


def test_member_feedback_marks_urgent_and_sends_emergency_plan(service):
    m = Member(service)
    report = m.report("PostFinance: verify your account, enter password and card number at https://postfinance-secure.example")
    payload = {"kind": "gave_codes", "nonce": secrets.token_hex(16), "ts": datetime.now(timezone.utc).isoformat()}
    hub = Recipient.from_certificate(service.hub_identity.cert)
    sealed = base64.b64encode(encrypt_bytes(json.dumps(payload).encode(), [hub], "application/json")).decode()
    service.member_feedback(m.session, report["report_id"], sealed)
    stored = service.store.report(report["report_id"])
    assert stored["status"] == "disputed" and stored["urgent"] is True
    assert any(e.get("message", {}).get("kind") == "emergency_plan" for e in m.events)

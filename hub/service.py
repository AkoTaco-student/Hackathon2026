"""Sentinel service: everything between the two interfaces.

Member submission path (RAM only for the analysis copy):
  sealed analysis envelope ──decrypt in memory──► privacy shield (text) ──► image: QR / QR-bill / OCR
  ──► mask personal data in the image ──► Threat Analyst (Apertus, optional) + rule signals
  ──► fingerprint ──► community knowledge ──► decision engine (scam meter) ──► campaign
  ──► Member Assistant reply ──► sealed to the member's session key ──► SSE
Consented evidence: a second envelope, encrypted in the browser to the TCS Desk key only;
the hub stores the ciphertext with an expiry and cannot read it.
"""
from __future__ import annotations

import base64
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import logging
import secrets
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from analysis.channels import Channels
from analysis.privacy import mask_image, mask_text
from analysis.signals import extract_signals, merge_llm
from analysis.vision import ImageRejected, read_image, to_analysis_png
from core.config import Settings
from encryption.evidence_crypto import (EvidenceCryptoError, Recipient, decrypt_with_key, encrypt_bytes,
                                        public_key_raw_b64, read_header)
from encryption.identity import load_identity
from hub.agents import MemberAssistant, ThreatAnalyst, investigator
from hub.ai_agent import LLMClient, LLMError
from hub.bus import Bus
from hub.knowledge import Knowledge
from hub.store import Store, iso, utcnow

LOG = logging.getLogger("sentinel.service")
MEMBER_CN = "member-session"
CHANNELS_ALLOWED = {"sms", "whatsapp", "email", "letter", "qr", "website", "phone", "marketplace", "other"}


class RejectedSubmission(Exception):
    pass


class SentinelService:
    def __init__(self, settings: Settings, store: Store | None = None, bus: Bus | None = None) -> None:
        self.settings = settings
        self.store = store or Store(settings.db_path)
        self.bus = bus or Bus()
        self.config = json.loads(settings.decision_config.read_text(encoding="utf-8"))
        self.channels = Channels.load(settings.channels_config)
        self.hub_identity = load_identity(settings.hub_identity, settings)
        self.desk_identity_cert = load_identity(settings.desk_identity, settings).cert
        self.knowledge = Knowledge(self.store, self.config, self.channels, notify=self.notify_member,
                                   desk_event=lambda payload: self.bus.publish("desk", payload))
        self.llm = LLMClient.from_settings(settings) if settings.ai_configured else None
        self.threat_analyst = ThreatAnalyst(self.llm, settings.ai_vision_model, self.channels.scam_type_ids()) if self.llm else None
        self.assistant = MemberAssistant(self.llm)
        self.pool = cf.ThreadPoolExecutor(max_workers=4, thread_name_prefix="analysis")
        self.agent_pool = cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix="investigator")
        self._investigations: dict[str, float] = {}
        self._lock = threading.Lock()
        self.stats = {"ai_errors": 0, "ai_calls": 0, "ocr_available": None, "started_at": iso()}
        settings.evidence_dir.mkdir(parents=True, exist_ok=True)

    # ================================================================ keys & sessions
    def public_keys(self) -> dict[str, Any]:
        return {"hub": {"cn": self.hub_identity.common_name, "raw": public_key_raw_b64(self.hub_identity.cert.public_key()),
                        "fingerprint": hashlib.sha256(self.hub_identity.cert.public_key().public_bytes(
                            *_spki())).hexdigest()[:16]},
                "desk": {"cn": self.settings.desk_identity, "raw": public_key_raw_b64(self.desk_identity_cert.public_key()),
                         "fingerprint": hashlib.sha256(self.desk_identity_cert.public_key().public_bytes(*_spki())).hexdigest()[:16]}}

    def create_session(self, member_key_b64: str, lang: str, simulated: bool = False) -> dict[str, str]:
        Recipient.from_raw_p256(MEMBER_CN, member_key_b64)  # validates the key
        token = secrets.token_urlsafe(32)
        session_id = "ses-" + uuid.uuid4().hex[:12]
        self.store.add_session(session_id, _hash(token), member_key_b64, lang if lang in {"en", "fr"} else "en", simulated)
        return {"session_id": session_id, "token": token}

    def session_for(self, token: str | None) -> dict:
        session = self.store.session_by_token(_hash(token or ""))
        if not session:
            raise PermissionError("unknown or expired session")
        return session

    def seal_for(self, session: dict, payload: dict[str, Any]) -> dict[str, str]:
        """Encrypt a payload to the member's browser session key (only that browser can read it)."""
        sealed = encrypt_bytes(json.dumps(payload, default=str).encode("utf-8"),
                               [Recipient.from_raw_p256(MEMBER_CN, session["member_key"])], "application/json")
        return {"sealed": base64.b64encode(sealed).decode("ascii")}

    def notify_member(self, session_id: str, payload: dict[str, Any]) -> None:
        session = self.store.session(session_id)
        if session:
            self.bus.publish(f"session:{session_id}", self.seal_for(session, payload))

    def open_from_member(self, sealed_b64: str, session: dict, scope: str) -> dict[str, Any]:
        try:
            blob = base64.b64decode(sealed_b64, validate=True)
            if len(blob) > self.settings.max_upload_bytes:
                raise RejectedSubmission("submission too large")
            plaintext, _header = decrypt_with_key(blob, self.hub_identity.common_name, self.hub_identity.private_key)
            payload = json.loads(plaintext)
        except (ValueError, EvidenceCryptoError) as exc:
            raise RejectedSubmission(f"envelope could not be opened: {exc}") from exc
        finally:
            plaintext = None  # noqa: F841 - drop the reference early
        try:
            sent = dt.datetime.fromisoformat(str(payload.get("ts")).replace("Z", "+00:00"))
        except ValueError as exc:
            raise RejectedSubmission("missing timestamp") from exc
        if abs((utcnow() - sent).total_seconds()) > self.settings.replay_window_seconds:
            raise RejectedSubmission("timestamp outside replay window")
        if not self.store.use_nonce(f"{scope}:{session['session_id']}", str(payload.get("nonce", "")),
                                    self.settings.replay_window_seconds) or len(str(payload.get("nonce", ""))) < 16:
            raise RejectedSubmission("nonce reused (replay)")
        return payload

    # ================================================================ member submissions
    def submit(self, session: dict, analysis_b64: str, evidence_b64: str | None, consent: bool,
               scenario_ref: str | None = None) -> str:
        payload = self.open_from_member(analysis_b64, session, "report")
        report_id = "rep-" + uuid.uuid4().hex[:10]
        evidence_blob = None
        if consent and evidence_b64:
            evidence_blob = base64.b64decode(evidence_b64, validate=True)
            header, _, _ = read_header(evidence_blob)
            recipients = {r.get("cn") for r in header.get("recipients", [])}
            if recipients != {self.settings.desk_identity}:
                raise RejectedSubmission("evidence must be encrypted to the TCS Desk key only")
        self.pool.submit(self._analyse_safely, report_id, session, payload, consent, evidence_blob, scenario_ref)
        return report_id

    def _analyse_safely(self, *args) -> None:
        try:
            self.analyse(*args)
        except Exception as exc:
            LOG.exception("analysis failed")
            report_id, session = args[0], args[1]
            self.notify_member(session["session_id"], {"type": "error", "report_id": report_id,
                                                       "message": f"analysis failed: {type(exc).__name__}"})

    def _progress(self, session_id: str, report_id: str, step: str, detail: str = "") -> None:
        self.notify_member(session_id, {"type": "progress", "report_id": report_id, "step": step, "detail": detail})

    def analyse(self, report_id: str, session: dict, payload: dict, consent: bool, evidence_blob: bytes | None,
                scenario_ref: str | None = None) -> dict:
        started = time.monotonic()
        sid = session["session_id"]
        ui_lang = payload.get("ui_lang") if payload.get("ui_lang") in {"en", "fr"} else session["lang"]
        channel = payload.get("channel") if payload.get("channel") in CHANNELS_ALLOWED else "other"
        self._progress(sid, report_id, "privacy")
        text_mask = mask_text(str(payload.get("text", ""))[:8000])
        link_mask = mask_text(str(payload.get("link", ""))[:1000])
        image_meta, reading, ocr_mask, masked_png, masked_regions = None, None, None, None, 0
        image = payload.get("image") or None
        if image and image.get("b64"):
            self._progress(sid, report_id, "reading_image")
            raw = base64.b64decode(image["b64"], validate=True)
            try:
                png = to_analysis_png(raw)        # header-checked: decompression bombs are refused here
            except ImageRejected as exc:
                png = None
                image_meta = {"rejected": str(exc)[:160]}
            raw = None  # noqa: F841
            if png:
                reading = read_image(png, self.settings.ocr_enabled, self.settings.ocr_languages)
                self.stats["ocr_available"] = reading.ocr_available if self.settings.ocr_enabled else False
                ocr_mask = mask_text(reading.ocr_text)
                if self.threat_analyst and self.settings.ai_send_images:
                    if reading.ocr_words or not reading.ocr_text:
                        masked_png, masked_regions = mask_image(png, reading.ocr_words)
                    else:
                        # text was read on a rotated / flattened page: boxes cannot be masked reliably,
                        # so the AI gets the masked text only, never an unmasked picture
                        masked_png = None
                png = None  # noqa: F841 - the decoded image is no longer referenced
                image_meta = {k: image.get(k) for k in ("codec", "mode", "width", "height", "bytes", "classifier", "encoder")}
                image_meta.update({"original": image.get("original"), "qr_found": len(reading.qr), "ocr_chars": len(reading.ocr_text),
                                   "masked_regions": masked_regions, "decoded": f"{reading.width}x{reading.height} {reading.format}",
                                   "doc_type": reading.doc_type, "rotation": reading.rotation, "flattened": reading.flattened,
                                   "ocr_confidence": reading.ocr_confidence, "repairs": reading.repairs[:5],
                                   "sender": (reading.fields or {}).get("sender"), "reader_notes": reading.notes[:5],
                                   "image_sent_to_ai": masked_png is not None})
        qr = reading.qr if reading else []
        self._progress(sid, report_id, "checking")
        signals = extract_signals(text_mask.text, link_mask.text, ocr_mask.text if ocr_mask else "", qr, channel,
                                  self.channels, self.config, ocr_confidence=reading.ocr_confidence if reading else None)
        ai_note = None
        if self.threat_analyst:
            self._progress(sid, report_id, "ai")
            try:
                self.stats["ai_calls"] += 1
                llm = self.threat_analyst.analyse(text_mask.text, link_mask.text, ocr_mask.text if ocr_mask else "",
                                                  _qr_for_ai(qr), channel, masked_png)
                signals = merge_llm(signals, llm, self.channels, self.config)
                ai_note = {"intent": llm.get("intent"), "visual_notes": llm.get("visual_notes"), "model": self.settings.ai_vision_model,
                           "estimate": signals.get("ai_estimate")}
            except (LLMError, ValueError) as exc:
                self.stats["ai_errors"] += 1
                ai_note = {"error": str(exc)[:200]}
        masked_png = None  # noqa: F841
        fp, community, assessment = self.knowledge.assess(signals, ui_lang)
        status = "new" if assessment["band"] == "new" else "assessed"
        summary = (text_mask.text or (ocr_mask.text if ocr_mask else "") or link_mask.text)[:600]
        report = {
            "report_id": report_id, "session_id": sid, "created_at": iso(), "status": status, "source": "scenario" if scenario_ref else "member",
            "scenario_ref": scenario_ref, "channel": channel, "language": signals["language"], "ui_lang": ui_lang,
            "consent": bool(consent and evidence_blob), "text": text_mask.text[:2000], "link": link_mask.text[:500],
            "ocr_text": (ocr_mask.text[:1500] if ocr_mask else ""), "summary": summary,
            "qr": _qr_for_ai(qr), "image": image_meta,
            "privacy": {"text_redactions": sorted(set(text_mask.redactions + link_mask.redactions + (ocr_mask.redactions if ocr_mask else []))),
                        "image_regions_masked": masked_regions, "image_stored": bool(consent and evidence_blob),
                        "analysis_copy": "decrypted in memory only, not written to disk"},
            "signals": signals, "fingerprint": fp, "community": _community_summary(community),
            "assessment": assessment, "engine_history": [{"at": iso(), "by": "engine", "final": {"risk": assessment["risk_percent"], "band": assessment["band"]}}],
            "ai": ai_note, "feedback": [], "expert": None, "processing_ms": None,
        }
        campaign = self.knowledge.assign_campaign(report)
        if evidence_blob:
            path = self.settings.evidence_dir / f"{report_id}.ssev"
            path.write_bytes(evidence_blob)
            self.store.add_evidence(report_id, str(path), hashlib.sha256(evidence_blob).hexdigest(), len(evidence_blob),
                                    {"codec": (image_meta or {}).get("codec"), "recipient": self.settings.desk_identity},
                                    self.settings.evidence_retention_days)
        report["processing_ms"] = int((time.monotonic() - started) * 1000)
        self.store.save_report(report)
        text, source = self.assistant.reply(assessment, summary, ui_lang)
        message = self.store.add_message(report_id, "assistant", {"text": text, "source": source})
        member_view = self.member_report_view(report)
        self.notify_member(sid, {"type": "assessment", "report": member_view, "message": message})
        if campaign and campaign["level"] == "confirmed":
            note = self.store.add_message(report_id, "system", {"kind": "campaign_match", "campaign_id": campaign["campaign_id"],
                                                                "report_count": campaign["report_count"]})
            self.notify_member(sid, {"type": "message", "report_id": report_id, "message": note})
        self.bus.publish("desk", {"type": "report", "report_id": report_id, "change": "new", "band": assessment["band"],
                                  "campaign_id": report.get("campaign_id")})
        if campaign and campaign["level"] == "suspected" and self.llm:
            self.schedule_investigation(campaign["campaign_id"])
        return report

    def member_report_view(self, report: dict) -> dict:
        a = report["assessment"]
        return {"report_id": report["report_id"], "created_at": report["created_at"], "status": report["status"],
                "assessment": {k: a.get(k) for k in ("risk_percent", "show_needle", "band", "band_title", "band_explain",
                                                     "reliability", "reasons", "action", "needs_expert", "source")},
                "privacy": report["privacy"], "image": report.get("image"), "campaign_id": report.get("campaign_id"),
                "qr": [{"kind": q["kind"], **({"iban": q["bill"]["iban"], "creditor": q["bill"]["creditor"]["name"],
                                                "amount": q["bill"]["amount"], "currency": q["bill"]["currency"]}
                                               if q["kind"] == "swiss_qr_bill" else {"payload": q.get("payload", "")[:200]})}
                       for q in report.get("qr", [])]}

    def history(self, session_id: str) -> list[dict]:
        reports = self.store.reports(limit=20, where="WHERE session_id=?", params=(session_id,))
        return [{"report": self.member_report_view(r), "messages": self.store.messages(r["report_id"])} for r in reversed(reports)]

    # ================================================================ member follow-ups
    def _own_report(self, session: dict, report_id: str) -> dict:
        report = self.store.report(report_id)
        if not report or report.get("session_id") != session["session_id"]:
            raise PermissionError("report does not belong to this session")
        return report

    def member_message(self, session: dict, report_id: str, sealed_b64: str) -> None:
        report = self._own_report(session, report_id)
        payload = self.open_from_member(sealed_b64, session, "message")
        question = mask_text(str(payload.get("text", ""))[:1000]).text
        lang = payload.get("ui_lang") if payload.get("ui_lang") in {"en", "fr"} else report.get("ui_lang", "en")
        member_msg = self.store.add_message(report_id, "member", {"text": question})
        self.bus.publish("desk", {"type": "message", "report_id": report_id})

        def work() -> None:
            history = self.store.messages(report_id)
            text, source = self.assistant.reply(report["assessment"], report["summary"], lang, question, history)
            message = self.store.add_message(report_id, "assistant", {"text": text, "source": source})
            self.notify_member(session["session_id"], {"type": "message", "report_id": report_id, "message": message})

        self.notify_member(session["session_id"], {"type": "message", "report_id": report_id, "message": member_msg})
        self.pool.submit(work)

    def member_feedback(self, session: dict, report_id: str, sealed_b64: str) -> None:
        report = self._own_report(session, report_id)
        payload = self.open_from_member(sealed_b64, session, "feedback")
        kind = payload.get("kind")
        if kind not in {"wrong_assessment", "already_paid", "gave_codes"}:
            raise RejectedSubmission("unknown feedback kind")
        note = mask_text(str(payload.get("note", ""))[:600]).text
        report["feedback"].append({"kind": kind, "note": note, "at": iso()})
        if report["status"] != "expert_reviewed" or kind != "wrong_assessment":
            report["status"] = "disputed"
        report["urgent"] = report.get("urgent") or kind in {"already_paid", "gave_codes"}
        self.store.save_report(report)
        lang = report.get("ui_lang", "en")
        if kind == "wrong_assessment":
            text = ("Merci. Un expert TCS va revoir cette analyse et vous répondra ici. Votre retour améliore le système."
                    if lang == "fr" else "Thank you. A TCS expert will review this assessment and reply here. Your feedback improves the system.")
            msg = self.store.add_message(report_id, "system", {"kind": "dispute_received", "text": text})
        else:
            plan = self.channels.emergency(kind, lang)
            msg = self.store.add_message(report_id, "system", {"kind": "emergency_plan", "plan": plan})
        self.notify_member(session["session_id"], {"type": "message", "report_id": report_id, "message": msg})
        self.store.log("member", f"feedback_{kind}", {"report_id": report_id, "risk": report["assessment"]["risk_percent"],
                                                       "band": report["assessment"]["band"]})
        self.bus.publish("desk", {"type": "report", "report_id": report_id, "change": "disputed", "urgent": report["urgent"]})

    # ================================================================ desk actions
    def desk_review(self, actor: str, report_id: str, verdict: str, risk_percent: int | None, scam_type: str | None,
                    brand: str | None, note: str | None, reply: str | None) -> dict:
        if verdict not in {"scam", "legit", "unsure"}:
            raise ValueError("verdict must be scam, legit or unsure")
        result = self.knowledge.expert_review(report_id, verdict, actor, risk_percent, scam_type, brand, note)
        if reply:
            self.desk_reply(actor, report_id, reply)
        return {"report_id": report_id, "assessment": result["report"]["assessment"], "learned": result["learned"],
                "rescored": result["rescored"]}

    def desk_reply(self, actor: str, report_id: str, text: str) -> dict:
        report = self.store.report(report_id)
        if not report:
            raise KeyError(report_id)
        message = self.store.add_message(report_id, "expert", {"text": text[:2000], "by": "TCS expert"})
        if report.get("session_id"):
            self.notify_member(report["session_id"], {"type": "message", "report_id": report_id, "message": message})
        self.bus.publish("desk", {"type": "message", "report_id": report_id})
        return message

    def desk_campaign_decision(self, actor: str, campaign_id: str, decision: str, note: str | None) -> dict:
        if decision not in {"confirm", "reject"}:
            raise ValueError("decision must be confirm or reject")
        result = self.knowledge.decide_campaign(campaign_id, decision, actor, note)
        return {"campaign_id": campaign_id, "level": result["campaign"]["level"], "members_alerted": result["members_alerted"],
                "rescored": result["rescored"]}

    # ================================================================ campaign investigator
    def schedule_investigation(self, campaign_id: str, force: bool = False) -> bool:
        if not self.llm:
            return False
        with self._lock:
            last = self._investigations.get(campaign_id, 0)
            if not force and time.monotonic() - last < 30:
                return False
            self._investigations[campaign_id] = time.monotonic()
        self.agent_pool.submit(self._investigate, campaign_id)
        return True

    def _investigate(self, campaign_id: str) -> None:
        steps: list[dict] = []

        def progress(event: dict) -> None:
            steps.append(event)
            self.bus.publish("desk", {"type": "agent", "subject": campaign_id, "event": event})

        agent = investigator(self.llm, self._investigator_tools(campaign_id), lambda: self._campaign_for_ai(campaign_id),
                             progress, self.settings.ai_agent_mode, self.settings.ai_max_steps)
        try:
            outcome = agent.run()
            self.store.add_agent_run(campaign_id, "campaign_investigator", "completed", outcome, steps)
        except Exception as exc:  # noqa: BLE001
            self.store.add_agent_run(campaign_id, "campaign_investigator", "failed", {"error": str(exc)[:300]}, steps)
        self.bus.publish("desk", {"type": "campaign", "campaign_id": campaign_id, "change": "investigated"})

    def _campaign_for_ai(self, campaign_id: str) -> dict:
        c = self.store.campaign(campaign_id) or {}
        return {k: c.get(k) for k in ("campaign_id", "title", "level", "scam_type", "brand", "languages", "channels",
                                       "report_count", "indicator_keys", "first_seen", "last_seen", "max_risk")}

    def _investigator_tools(self, campaign_id: str):
        def call(name: str, args: dict) -> Any:
            if name == "list_campaign_reports":
                campaign = self.store.campaign(campaign_id) or {}
                return [self._report_for_ai(self.store.report(rid)) for rid in campaign.get("report_ids", [])[:25]
                        if self.store.report(rid)]
            if name == "lookup_indicator":
                kind, value = str(args.get("type", "")), str(args.get("value", "")).strip()
                ids = self.store.reports_with_indicator(kind, value)
                return {"reputation": self.store.reputation(kind, value), "report_ids": ids[:20],
                        "campaigns": sorted({(self.store.report(r) or {}).get("campaign_id") for r in ids} - {None})}
            if name == "find_similar_campaigns":
                me = self.store.campaign(campaign_id) or {}
                return [self._campaign_for_ai(c["campaign_id"]) for c in self.store.campaigns()
                        if c["campaign_id"] != campaign_id and (c.get("scam_type") == me.get("scam_type") or
                                                                (me.get("brand") and c.get("brand") == me.get("brand")))][:8]
            if name == "get_learning_log":
                return self.store.learning_log(limit=15)
            return {"error": f"unknown tool {name}"}
        return call

    @staticmethod
    def _report_for_ai(report: dict) -> dict:
        return {"report_id": report["report_id"], "language": report["language"], "channel": report["channel"],
                "summary": report["summary"][:400], "ocr_excerpt": report.get("ocr_text", "")[:300],
                "indicators": [f"{i['type']}:{i['value']}" for i in report["signals"]["indicators"]][:8],
                "tactics": report["fingerprint"]["tactics"], "risk_percent": report["assessment"]["risk_percent"],
                "band": report["assessment"]["band"], "status": report["status"],
                "expert_verdict": (report.get("expert") or {}).get("verdict")}

    # ================================================================ housekeeping
    def purge_expired_evidence(self) -> int:
        removed = 0
        for row in self.store.expired_evidence():
            Path(row["path"]).unlink(missing_ok=True)
            self.store.delete_evidence(row["report_id"])
            removed += 1
        return removed

    def pipeline_status(self) -> dict:
        return {"ai": {"configured": bool(self.llm), "model": self.settings.ai_model if self.llm else None,
                       "vision_model": self.settings.ai_vision_model if self.llm else None,
                       "provider": self.settings.ai_base_url if self.llm else None, "calls": self.stats["ai_calls"],
                       "errors": self.stats["ai_errors"], "send_images": self.settings.ai_send_images},
                "ocr": {"enabled": self.settings.ocr_enabled, "available": self.stats["ocr_available"],
                        "languages": self.settings.ocr_languages},
                "member_listener": self.settings.member_public_url, "desk_listener": self.settings.desk_url,
                "evidence": {**self.store.evidence_totals(), "retention_days": self.settings.evidence_retention_days,
                             "recipient": self.settings.desk_identity},
                "keys": {k: v["fingerprint"] for k, v in self.public_keys().items()},
                "member_streams": self.bus.listeners("desk"), "started_at": self.stats["started_at"]}


# ---------------------------------------------------------------------- helpers
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _spki():
    from cryptography.hazmat.primitives import serialization
    return serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo


def _qr_for_ai(qr: list[dict]) -> list[dict]:
    out = []
    for item in qr:
        if item["kind"] == "swiss_qr_bill":
            bill = item["bill"]
            out.append({"kind": "swiss_qr_bill", "bill": {"iban": bill["iban"], "iban_valid": bill["iban_valid"],
                                                          "creditor": bill["creditor"], "amount": bill["amount"],
                                                          "currency": bill["currency"], "message": bill["message"]}})
        else:
            out.append({"kind": item["kind"], "payload": item.get("payload", "")[:300]})
    return out


def _community_summary(community: dict) -> dict:
    return {"known_scam_indicators": [f"{i['type']}:{i['value']}" for i in community.get("known_scam_indicators", [])],
            "legit_indicators": [f"{i['type']}:{i['value']}" for i in community.get("legit_indicators", [])],
            "campaign": community.get("campaign"),
            "learned_rules": [{"rule_id": r["rule_id"], "label": r["label"], "pattern": r["pattern"]}
                              for r in community.get("learned_rules", [])]}

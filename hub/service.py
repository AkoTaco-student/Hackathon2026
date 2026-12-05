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
from analysis.indicators import normalise_host
from analysis.privacy import mask_text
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
        self.knowledge.on_change = self._assessment_changed
        self.llm = LLMClient.from_settings(settings) if settings.ai_configured else None
        self.threat_analyst = ThreatAnalyst(self.llm, settings.ai_threat_model, self.channels.scam_type_ids(),
                                            settings.ai_threat_prompt_file) if self.llm else None
        self.assistant = MemberAssistant(self.llm)
        self.pool = cf.ThreadPoolExecutor(max_workers=4, thread_name_prefix="analysis")
        self._sync_followups = False   # tests: run follow-up re-assessment inline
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
        evidence_blob = self._check_evidence(evidence_b64) if consent and evidence_b64 else None
        self.pool.submit(self._analyse_safely, report_id, session, payload, consent, evidence_blob, scenario_ref)
        return report_id

    def _check_evidence(self, evidence_b64: str) -> bytes:
        blob = base64.b64decode(evidence_b64, validate=True)
        header, _, _ = read_header(blob)
        recipients = {r.get("cn") for r in header.get("recipients", [])}
        if recipients != {self.settings.desk_identity}:
            raise RejectedSubmission("evidence must be encrypted to the TCS Desk key only")
        return blob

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
                scenario_ref: str | None = None, prior: dict | None = None) -> dict:
        started = time.monotonic()
        sid = session["session_id"]
        ui_lang = payload.get("ui_lang") if payload.get("ui_lang") in {"en", "fr"} else session["lang"]
        channel = payload.get("channel") if payload.get("channel") in CHANNELS_ALLOWED else "other"
        self._progress(sid, report_id, "privacy")
        text_mask = mask_text(str(payload.get("text", ""))[:8000])
        link_mask = mask_text(str(payload.get("link", ""))[:1000])
        image_meta, reading, ocr_mask, masked_png, masked_regions = None, None, None, None, 0
        image = payload.get("image") or None
        if not prior or image:   # the member's own words, as stored (personal details already hidden)
            member_msg = self.store.add_message(report_id, "member", {"text": text_mask.text[:2000], "has_image": bool(image)})
            self.notify_member(sid, {"type": "message", "report_id": report_id, "message": member_msg})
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
                # Apertus 8B reads text only: the model gets the masked text read from the picture, never the picture.
                png = None  # noqa: F841 - the decoded image is no longer referenced
                image_meta = {k: image.get(k) for k in ("codec", "mode", "width", "height", "bytes", "classifier", "encoder")}
                image_meta.update({"original": image.get("original"), "qr_found": len(reading.qr), "ocr_chars": len(reading.ocr_text),
                                   "masked_regions": masked_regions, "decoded": f"{reading.width}x{reading.height} {reading.format}",
                                   "doc_type": reading.doc_type, "rotation": reading.rotation, "flattened": reading.flattened,
                                   "ocr_confidence": reading.ocr_confidence, "repairs": reading.repairs[:5],
                                   "sender": (reading.fields or {}).get("sender"), "reader_notes": reading.notes[:5],
                                   "image_sent_to_ai": masked_png is not None})
        qr = reading.qr if reading else []
        # A follow-up in an open case adds context: the case is re-assessed on everything said so far.
        prior_text = (prior or {}).get("text", "")
        all_text = "\n".join(x for x in (prior_text, text_mask.text) if x)[:8000]
        all_link = link_mask.text or (prior or {}).get("link", "")
        new_ocr = ocr_mask.text if ocr_mask else ""
        all_ocr = "\n".join(x for x in ((prior or {}).get("ocr_text", ""), new_ocr) if x)[:4000]
        all_qr = list((prior or {}).get("qr", [])) + _qr_for_ai(qr)
        self._progress(sid, report_id, "checking")
        signals = extract_signals(all_text, all_link, all_ocr, all_qr, channel,
                                  self.channels, self.config, ocr_confidence=reading.ocr_confidence if reading else None)
        actions = {a["action"] for a in (prior or {}).get("member_actions", [])} | set(self.detect_actions(text_mask.text))
        _member_evidence(signals, actions)
        ai_note = self._run_threat_model(sid, report_id, all_text, all_link, all_ocr, all_qr, channel, scenario_ref, signals) \
            or (prior or {}).get("ai")
        masked_png = None  # noqa: F841
        fp, community, assessment = self.knowledge.assess(signals, ui_lang, exclude_report=report_id if prior else None)
        if prior:
            return self._reassessed(prior, session, signals, fp, community, assessment, ai_note, image_meta,
                                    text_mask, link_mask, ocr_mask, all_qr, consent, evidence_blob, started)
        status = "new" if assessment["band"] == "new" else "assessed"
        summary = (text_mask.text or (ocr_mask.text if ocr_mask else "") or link_mask.text)[:600]
        report = {
            "report_id": report_id, "case_id": new_case_id(), "session_id": sid, "created_at": iso(), "status": status, "source": "scenario" if scenario_ref else "member",
            "scenario_ref": scenario_ref, "channel": channel, "language": signals["language"], "ui_lang": ui_lang,
            "consent": bool(consent and evidence_blob), "text": text_mask.text[:2000], "link": link_mask.text[:500],
            "ocr_text": (ocr_mask.text[:1500] if ocr_mask else ""), "summary": summary,
            "qr": _qr_for_ai(qr), "image": image_meta,
            "privacy": {"text_redactions": sorted(set(text_mask.redactions + link_mask.redactions + (ocr_mask.redactions if ocr_mask else []))),
                        "image_regions_masked": masked_regions, "image_stored": bool(consent and evidence_blob),
                        "analysis_copy": "decrypted in memory only, not written to disk"},
            "signals": signals, "fingerprint": fp, "community": _community_summary(community),
            "assessment": assessment, "engine_history": [{"at": iso(), "by": "engine", "final": {"risk": assessment["risk_percent"], "band": assessment["band"]}}],
            "ai": ai_note, "feedback": [], "member_actions": [], "expert": None, "processing_ms": None,
        }
        campaign = self.knowledge.assign_campaign(report)
        self._store_evidence(report_id, evidence_blob, image_meta)
        report["processing_ms"] = int((time.monotonic() - started) * 1000)
        self.store.save_report(report)
        # the cards carry the details; the opening line stays short. Apertus answers the member's own questions.
        text, source = self._card_text("first_answer_image" if image_meta else "first_answer", ui_lang), "template"
        message = self.store.add_message(report_id, "assistant", {"text": text, "source": source})
        member_view = self.member_report_view(report)
        self.notify_member(sid, {"type": "assessment", "report": member_view, "message": message})
        self._post_cards(report, sid, ("diagnosis", "next"))
        if assessment["band"] in {"suspicious", "very_likely_scam"}:
            self._post(report, sid, "assistant", {"text": self._card_text("ask_followup", ui_lang), "source": "template"})
        if campaign and campaign["level"] == "confirmed":
            note = self.store.add_message(report_id, "system", {"kind": "campaign_match", "campaign_id": campaign["campaign_id"],
                                                                "report_count": campaign["report_count"]})
            self.notify_member(sid, {"type": "message", "report_id": report_id, "message": note})
        self.bus.publish("desk", {"type": "report", "report_id": report_id, "change": "new", "band": assessment["band"],
                                  "campaign_id": report.get("campaign_id")})
        if campaign and campaign["level"] == "suspected" and self.llm and self.settings.ai_auto_investigate:
            self.schedule_investigation(campaign["campaign_id"])
        return report

    def _store_evidence(self, report_id: str, evidence_blob: bytes | None, image_meta: dict | None) -> None:
        if not evidence_blob:
            return
        path = self.settings.evidence_dir / f"{report_id}.ssev"
        path.write_bytes(evidence_blob)
        self.store.add_evidence(report_id, str(path), hashlib.sha256(evidence_blob).hexdigest(), len(evidence_blob),
                                {"codec": (image_meta or {}).get("codec"), "recipient": self.settings.desk_identity},
                                self.settings.evidence_retention_days)

    def _reassessed(self, report: dict, session: dict, signals: dict, fp: dict, community: dict, assessment: dict,
                    ai_note: dict | None, image_meta: dict | None, text_mask, link_mask, ocr_mask, all_qr: list,
                    consent: bool, evidence_blob: bytes | None, started: float) -> dict:
        """Follow-up context on an existing case. Chat context can raise the risk, never lower it
        (a scammer must not be able to talk the meter down through the member); experts' verdicts stand."""
        report = self.store.report(report["report_id"]) or report
        rid, sid, lang = report["report_id"], session["session_id"], report.get("ui_lang", "en")
        old = report["assessment"]
        reviewed = report.get("status") == "expert_reviewed"
        if not reviewed and old["band"] != "new" and assessment["band"] != "new" and assessment["risk_percent"] < old["risk_percent"]:
            assessment = old
        changed = not reviewed and (assessment["band"], assessment["risk_percent"]) != (old["band"], old["risk_percent"])
        report["text"] = "\n".join(x for x in (report.get("text", ""), text_mask.text) if x)[:4000]
        if link_mask.text:
            report["link"] = link_mask.text[:500]
        if ocr_mask and ocr_mask.text:
            report["ocr_text"] = "\n".join(x for x in (report.get("ocr_text", ""), ocr_mask.text) if x)[:3000]
        report["qr"] = all_qr
        if image_meta:
            report["image"] = image_meta
        if evidence_blob and consent:
            self._store_evidence(rid, evidence_blob, image_meta)
            report["consent"] = True
            report["privacy"]["image_stored"] = True
        report["privacy"]["text_redactions"] = sorted(set(report["privacy"].get("text_redactions", []) + text_mask.redactions
                                                          + link_mask.redactions + (ocr_mask.redactions if ocr_mask else [])))
        if not reviewed:
            report["signals"], report["fingerprint"], report["community"] = signals, fp, _community_summary(community)
            report["ai"] = ai_note
        if changed:
            report["assessment"] = assessment
            report["engine_history"] = report.get("engine_history", []) + [
                {"at": iso(), "by": "engine", "reason": "member context",
                 "before": {"risk": old["risk_percent"], "band": old["band"]},
                 "final": {"risk": assessment["risk_percent"], "band": assessment["band"]}}]
            if report["status"] in {"new", "assessed", "closed"}:
                report["status"] = "new" if assessment["band"] == "new" else "assessed"
        report["processing_ms"] = int((time.monotonic() - started) * 1000)
        self.store.save_report(report)
        self.notify_member(sid, {"type": "case", "report": self.member_report_view(report)})
        if changed:
            self._post(report, sid, "assistant", {"text": self._card_text("changed", lang), "source": "template"})
            self._post_cards(report, sid, ("diagnosis",))
            self.bus.publish("desk", {"type": "report", "report_id": rid, "change": "reassessed", "band": assessment["band"]})
        return report

    # ---------------------------------------------------------------- the fine-tuned model
    def model_status(self) -> dict[str, Any]:
        if not self.llm:
            return {"enabled": False, "online": False}
        info = self.llm.status()
        details = (info.get("details") or {}).get(self.settings.ai_threat_model, {})
        return {"enabled": True, "online": info.get("online", False), "models": info.get("models", []),
                "threat_model": self.settings.ai_threat_model, "chat_model": self.settings.ai_model,
                "threat_ready": self.settings.ai_threat_model in info.get("models", []),
                "label": details.get("label") or "Apertus 8B · TCS fine-tune", "adapter": details.get("adapter"),
                "base": details.get("base"), "device": details.get("device"), "server": self.settings.ai_base_url,
                "error": info.get("error")}

    def _run_threat_model(self, sid: str, report_id: str, text: str, link: str, ocr: str, qr: list, channel: str,
                          scenario_ref: str | None, signals: dict) -> dict | None:
        """First risk assessment by the fine-tuned Apertus. Returns the note stored with the case (what the model
        said, how sure it was, which model) or a note saying why it did not run. Rules alone decide then."""
        if not self.threat_analyst:
            return {"used": False, "off": "disabled"}
        if scenario_ref and not self.settings.ai_on_scenario:
            return {"used": False, "off": "scenario"}
        status = self.model_status()
        if not status["online"] or not status["threat_ready"]:
            return {"used": False, "off": "offline"}
        self._progress(sid, report_id, "ai")
        try:
            self.stats["ai_calls"] += 1
            result = self.threat_analyst.analyse(text, link, ocr, qr, channel)
        except (LLMError, ValueError) as exc:
            self.stats["ai_errors"] += 1
            self.llm._status = {}   # re-check the server next time
            return {"used": False, "off": "error", "error": str(exc)[:200]}
        merge_llm(signals, result, self.channels, self.config)
        return {"used": True, "model": result.get("model"), "label": status["label"], "adapter": status.get("adapter"),
                "verdict": result.get("verdict"), "p_scam": result.get("p_scam"), "risk_percent": result.get("risk_percent"),
                "confidence": result.get("confidence"), "tactics": [t["name"] for t in result.get("tactics", [])],
                "rationale": result.get("rationale"), "intent": result.get("intent"), "latency_ms": result.get("latency_ms"),
                "format": result.get("format"), "estimate": signals.get("ai_estimate")}

    def ai_view(self, report: dict, lang: str) -> dict:
        """What the member and the expert are shown about the AI's part in a decision."""
        note = report.get("ai") or {}
        a = report["assessment"]
        info = a.get("ai") or {}
        reasons_cfg = self.config.get("reasons", {})
        signal_cfg = self.config.get("signals", {})
        brand = (report.get("fingerprint") or {}).get("brand")
        domains = self.channels.official_domains(brand) if brand else []
        params = {"brand": self.channels.name(brand, lang) if brand else ("the sender" if lang != "fr" else "l'expéditeur"),
                  "official": domains[0] if domains else ("the official website" if lang != "fr" else "le site officiel")}
        tactic_texts = []
        for name in note.get("tactics", [])[:4]:
            key = (signal_cfg.get(name) or {}).get("reason")
            text = (reasons_cfg.get(key) or {}).get(lang) or (reasons_cfg.get(key) or {}).get("en")
            try:
                text = text.format(**params) if text else None
            except (KeyError, IndexError):
                text = None          # a reason that needs details the model did not give: leave it out
            if text and text not in tactic_texts:
                tactic_texts.append(text)
        if not note.get("used"):
            return {"used": False, "off": note.get("off") or ("error" if note.get("error") else "disabled")}
        final = a["risk_percent"]
        ai_risk = note.get("risk_percent")
        if info.get("ignored") or not info.get("used"):
            relation = "ignored"
        elif a["band"] == "new":
            relation = "expert"
        elif ai_risk is not None and final - ai_risk >= 5:
            relation = "raised"        # the rules found hard evidence: the score stays at least this high
        elif ai_risk is not None and ai_risk - final >= 5:
            relation = "lowered"       # genuine evidence (official site, expert-confirmed sender) caps the score
        else:
            relation = "agreed"
        return {"used": True, "label": note.get("label"), "risk_percent": ai_risk, "confidence": note.get("confidence"),
                "verdict": note.get("verdict"), "tactics": tactic_texts, "relation": relation, "final_percent": final,
                "rules_percent": a.get("rules_percent"), "rationale": note.get("rationale") if lang == "en" else None,
                "latency_ms": note.get("latency_ms")}

    # ---------------------------------------------------------------- chat cards
    def _card_text(self, key: str, lang: str, sub: str | None = None) -> str:
        node = self.config.get("card_text", {}).get(key, {})
        if sub is not None:
            node = node.get(sub, {})
        return node.get(lang) or node.get("en") or ""

    def _post(self, report: dict, sid: str | None, role: str, body: dict) -> dict:
        message = self.store.add_message(report["report_id"], role, body)
        if sid:
            self.notify_member(sid, {"type": "message", "report_id": report["report_id"], "message": message})
        return message

    def _versions(self, report_id: str, kind: str) -> list[dict]:
        return [m for m in self.store.messages(report_id) if m.get("kind") == kind]

    def diagnosis_card(self, report: dict, by: str = "engine") -> dict:
        a, lang = report["assessment"], report.get("ui_lang", "en")
        actions = {x["action"] for x in report.get("member_actions", [])}
        earlier = self._versions(report["report_id"], "diagnosis_card")
        prev = earlier[-1] if earlier else None
        if a["band"] in {"suspicious", "very_likely_scam"} and actions & {"paid", "gave_details"}:
            headline = self._card_text("headline", lang, "paid" if "paid" in actions else "gave_details")
        else:
            headline = self._card_text("headline", lang, a["band"])
        return {"kind": "diagnosis_card", "version": len(earlier) + 1, "by": by, "risk_percent": a["risk_percent"],
                "show_needle": a.get("show_needle", True), "band": a["band"], "band_title": a.get("band_title"),
                "band_explain": a.get("band_explain"), "headline": headline, "reasons": a.get("reasons", []),
                "reliability": a.get("reliability"), "action": (a.get("action") or {}).get("text"),
                "ai_used": bool((a.get("ai") or {}).get("used")), "ai": self.ai_view(report, lang),
                "previous": {"risk_percent": prev["risk_percent"], "band": prev["band"], "band_title": prev.get("band_title"),
                             "show_needle": prev.get("show_needle", True), "at": prev.get("created_at")} if prev else None}

    def next_card(self, report: dict) -> dict:
        a, lang = report["assessment"], report.get("ui_lang", "en")
        brand = (report.get("fingerprint") or {}).get("brand")
        links = self.official_links(brand, lang)
        text = (a.get("action") or {}).get("text") if brand else None
        return {"kind": "next_card", "version": len(self._versions(report["report_id"], "next_card")) + 1,
                "text": text or self._card_text("next_default" if brand else "next_none", lang), "links": links,
                "organisation": self.channels.name(brand, lang) if brand else None}

    def help_card(self, report: dict, action: str) -> dict:
        lang = report.get("ui_lang", "en")
        plan = self.channels.emergency("already_paid" if action == "paid" else "gave_codes", lang)
        return {"kind": "help_card", "version": len(self._versions(report["report_id"], "help_card")) + 1, "action": action,
                "reason": self._card_text("help_reason", lang, action), "short": self._card_text("help_short", lang, action),
                "plan": plan}

    def official_links(self, brand: str | None, lang: str) -> list[dict]:
        """Only from config/official_channels.json - never a link taken from the suspicious message."""
        out: list[dict] = []
        if brand:
            channel = self.channels.official_channel(brand)
            name = self.channels.name(brand, lang) or brand
            domains = self.channels.official_domains(brand)
            url = channel.get("url") or (f"https://www.{domains[0]}" if domains else "")
            if url:
                out.append({"kind": "web", "title": f"{name} website" if lang != "fr" else f"Site de {name}", "url": url,
                            "subtitle": url.split("//")[-1].rstrip("/")})
            if channel.get("phone"):
                out.append({"kind": "phone", "title": f"Call {name}" if lang != "fr" else f"Appeler {name}", "url": f"tel:{channel['phone']}",
                            "subtitle": channel["phone"]})
        out.append({"kind": "tcs", "title": "Call TCS" if lang != "fr" else "Appeler le TCS", "url": "",
                    "subtitle": "TCS members" if lang != "fr" else "Membres TCS"})
        return out

    def _post_cards(self, report: dict, sid: str | None, kinds: tuple[str, ...], by: str = "engine") -> None:
        for kind in kinds:
            body = self.diagnosis_card(report, by) if kind == "diagnosis" else self.next_card(report)
            self._post(report, sid, "system", body)

    def _assessment_changed(self, report: dict, by: str) -> None:
        """Expert review or community learning changed a case: the member gets a new Diagnosis card."""
        self._post(report, report.get("session_id"), "system", self.diagnosis_card(report, by))

    def member_report_view(self, report: dict) -> dict:
        a = report["assessment"]
        return {"report_id": report["report_id"], "case_id": report.get("case_id"), "created_at": report["created_at"],
                "status": report["status"], "member_actions": [a["action"] for a in report.get("member_actions", [])],
                "closed_at": report.get("closed_at"), "closed": bool(report.get("closed_at")), "channel": report.get("channel"),
                "assessment": {k: a.get(k) for k in ("risk_percent", "show_needle", "band", "band_title", "band_explain",
                                                     "reliability", "reasons", "action", "needs_expert", "source")},
                "privacy": report["privacy"], "image": report.get("image"), "campaign_id": report.get("campaign_id"),
                "qr": [{"kind": q["kind"], **({"iban": q["bill"]["iban"], "creditor": q["bill"]["creditor"]["name"],
                                                "amount": q["bill"]["amount"], "currency": q["bill"]["currency"]}
                                               if q["kind"] == "swiss_qr_bill" else {"payload": q.get("payload", "")[:200]})}
                       for q in report.get("qr", [])]}

    def my_cases(self, session_id: str) -> dict:
        """'My cases' (demo sign-in): this browser's cases and how many members their campaigns warned.
        Computed from campaigns, without linking identity to analysis data."""
        reports = self.store.reports(limit=50, where="WHERE session_id=?", params=(session_id,))
        cases, campaigns = [], {}
        for r in reports:
            fp = r.get("fingerprint", {})
            camp = self.store.campaign(r.get("campaign_id")) if r.get("campaign_id") else None
            warned = int((camp or {}).get("members_warned", 0)) if camp and camp.get("level") == "confirmed" else 0
            if camp:
                campaigns[camp["campaign_id"]] = warned
            label = self.channels.scam_type_label(fp.get("scam_type", "unknown"), r.get("ui_lang", "en")) \
                if fp.get("scam_type") not in {None, "unknown"} else None
            brand = self.channels.name(fp.get("brand"), r.get("ui_lang", "en")) if fp.get("brand") else None
            cases.append({"report_id": r["report_id"], "case_id": r.get("case_id"), "created_at": r["created_at"],
                          "status": r["status"], "closed": bool(r.get("closed_at")), "channel": r.get("channel"), "band": r["assessment"]["band"],
                          "band_title": r["assessment"].get("band_title"), "title": " · ".join(x for x in (brand, label) if x) or None,
                          "warned": warned})
        return {"cases": cases, "warned_total": sum(campaigns.values())}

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
        """A chat message in a case. It is answered AND re-assessed with the case (new context can produce v2).
        Writing in a closed case reopens it under the same number."""
        report = self._own_report(session, report_id)
        payload = self.open_from_member(sealed_b64, session, "message")
        raw = str(payload.get("text", ""))[:1000]
        question = mask_text(raw).text
        lang = payload.get("ui_lang") if payload.get("ui_lang") in {"en", "fr"} else report.get("ui_lang", "en")
        sid = session["session_id"]
        self._post(report, sid, "member", {"text": question})
        self.bus.publish("desk", {"type": "message", "report_id": report_id})
        if report.get("closed_at") or report["status"] == "closed":
            self.reopen(session, report)
        urgent = [a for a in self.detect_actions(raw) if self.record_action(session, report, a, "chat", follow_up=False)]

        def work() -> None:
            before = len((self.store.report(report_id) or report).get("engine_history", []))
            current = self.analyse(report_id, session, {"text": raw, "channel": report.get("channel"), "ui_lang": lang},
                                   False, None, prior=self.store.report(report_id) or report)
            changed = len(current.get("engine_history", [])) > before
            for action in urgent:
                self._post(current, sid, "system", self.help_card(current, action))
            if not changed:
                history = self.store.messages(report_id)
                text, source = self.assistant.reply(current["assessment"], current.get("summary", ""), lang, question, history)
                self._post(current, sid, "assistant", {"text": text, "source": source})

        self._followup(work, report_id, sid)

    def _followup(self, work, report_id: str, sid: str) -> None:
        if self._sync_followups:
            self._safely(work, report_id, sid)
        else:
            self.pool.submit(self._safely, work, report_id, sid)

    def _safely(self, fn, report_id: str, sid: str) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            LOG.exception("follow-up failed")
            self.notify_member(sid, {"type": "error", "report_id": report_id, "message": f"follow-up failed: {type(exc).__name__}"})

    def add_to_case(self, session: dict, report_id: str, analysis_b64: str, evidence_b64: str | None, consent: bool) -> str:
        """A new picture (or text) sent inside an open case: re-assess the same case."""
        report = self._own_report(session, report_id)
        payload = self.open_from_member(analysis_b64, session, "report")
        evidence_blob = self._check_evidence(evidence_b64) if consent and evidence_b64 else None
        if report.get("closed_at") or report["status"] == "closed":
            self.reopen(session, report)

        def work() -> None:
            before = len((self.store.report(report_id) or report).get("engine_history", []))
            current = self.analyse(report_id, session, payload, consent, evidence_blob, prior=self.store.report(report_id) or report)
            if len(current.get("engine_history", [])) == before:
                self._post(current, session["session_id"], "assistant",
                           {"text": self._card_text("added_same", current.get("ui_lang", "en")), "source": "template"})
            self.notify_member(session["session_id"], {"type": "done", "report_id": report_id})

        self._followup(work, report_id, session["session_id"])
        return report_id

    def close_case(self, session: dict, report: dict) -> None:
        report = self.store.report(report["report_id"]) or report
        if report["status"] in {"new", "assessed"}:
            report["status"] = "closed"
        report["closed_at"] = iso()
        self.store.save_report(report)
        self._post(report, session["session_id"], "system", {"kind": "case_closed", "case_id": report.get("case_id")})
        self.notify_member(session["session_id"], {"type": "case", "report": self.member_report_view(report)})
        self.store.log("member", "case_closed", {"report_id": report["report_id"]})
        self.bus.publish("desk", {"type": "report", "report_id": report["report_id"], "change": "closed"})

    def reopen(self, session: dict, report: dict) -> None:
        report = self.store.report(report["report_id"]) or report
        if report["status"] == "closed":
            report["status"] = "new" if report["assessment"]["band"] == "new" else "assessed"
        report.pop("closed_at", None)
        self.store.save_report(report)
        self._post(report, session["session_id"], "system", {"kind": "case_reopened", "case_id": report.get("case_id"),
                                                              "text": self._card_text("reopened", report.get("ui_lang", "en"))})
        self.notify_member(session["session_id"], {"type": "case", "report": self.member_report_view(report)})

    def member_feedback(self, session: dict, report_id: str, sealed_b64: str) -> None:
        report = self._own_report(session, report_id)
        payload = self.open_from_member(sealed_b64, session, "feedback")
        kind = payload.get("kind")
        if kind == "close":
            self.close_case(session, report)
            return
        if kind == "action":
            action = payload.get("action")
            if action not in self.config.get("member_actions", {}).get("labels", {}):
                raise RejectedSubmission("unknown member action")
            self.record_action(session, report, action, "chip")
            return
        if kind not in {"wrong_assessment", "already_paid", "gave_codes"}:
            raise RejectedSubmission("unknown feedback kind")
        note = mask_text(str(payload.get("note", ""))[:600]).text
        report["feedback"].append({"kind": kind, "note": note, "at": iso()})
        if report["status"] != "expert_reviewed" or kind != "wrong_assessment":
            report["status"] = "disputed"
        report["urgent"] = report.get("urgent") or kind in {"already_paid", "gave_codes"}
        self.store.save_report(report)
        self.store.log("member", f"feedback_{kind}", {"report_id": report_id, "risk": report["assessment"]["risk_percent"],
                                                       "band": report["assessment"]["band"]})
        if kind == "wrong_assessment":
            lang = report.get("ui_lang", "en")
            text = ("Merci. Un expert TCS va revoir cette analyse et vous répondra ici. Votre retour améliore le système."
                    if lang == "fr" else "Thank you. A TCS expert will review this assessment and reply here. Your feedback improves the system.")
            self._post(report, session["session_id"], "system", {"kind": "dispute_received", "text": text})
        else:   # SOS button: same path as telling the assistant
            self.record_action(session, report, "paid" if kind == "already_paid" else "gave_details", "sos")
        self.bus.publish("desk", {"type": "report", "report_id": report_id, "change": "disputed", "urgent": report["urgent"]})

    # ================================================================ member actions ("What did you do?")
    def detect_actions(self, text: str) -> list[str]:
        low = " ".join(text.lower().split())
        lex = self.config.get("member_actions", {}).get("lexicon", {})
        return [action for action, phrases in lex.items() if any(p in low for p in phrases)]

    @staticmethod
    def _add_action(report: dict, action: str, source: str) -> bool:
        actions = report.setdefault("member_actions", [])
        if any(a["action"] == action for a in actions):
            return False
        actions.append({"action": action, "source": source, "at": iso()})
        return True

    def record_action(self, session: dict, report: dict, action: str, source: str, follow_up: bool = True) -> bool:
        """Store what the member did. 'paid' / 'gave_details' make the case urgent; the case is re-assessed
        (the member's account is evidence: the page asked for card details or money) and the Help card arrives.
        Returns True when the action is new and urgent (the caller posts the Help card when follow_up is False)."""
        report = self.store.report(report["report_id"]) or report
        if not self._add_action(report, action, source):
            return False
        urgent = action in self.config.get("member_actions", {}).get("urgent", [])
        sid = session["session_id"]
        if urgent:
            report["urgent"] = True
            if report["status"] in {"assessed", "new", "closed"}:
                report["status"] = "disputed"
        self.store.save_report(report)
        self.store.log("member", "member_action", {"report_id": report["report_id"], "action": action, "source": source})
        self.bus.publish("desk", {"type": "report", "report_id": report["report_id"], "change": "member_action",
                                  "action": action, "urgent": bool(report.get("urgent"))})
        if not urgent:
            self._post(report, sid, "system", {"kind": "action_recorded", "action": action})
            return False
        if follow_up:
            rid = report["report_id"]

            def work() -> None:
                current = self.analyse(rid, session, {"text": "", "channel": report.get("channel"), "ui_lang": report.get("ui_lang")},
                                       False, None, prior=self.store.report(rid) or report)
                self._post(current, sid, "system", self.help_card(current, action))

            self._followup(work, rid, sid)
        return True

    def member_online(self, session_id: str | None) -> bool:
        return bool(session_id) and self.bus.listeners(f"session:{session_id}") > 0

    # ================================================================ per-case AI analyst
    def case_analyst(self, report_id: str, use_ai: bool = True) -> dict:
        """Recommendation for the expert. Reads structured fields only (band, risk, tactics, indicator types,
        campaign, member actions) - never the message text, the image or the member's identity."""
        from hub.analyst import analyse_case
        report = self.store.report(report_id)
        if not report:
            raise KeyError(report_id)
        campaign = self.store.campaign(report.get("campaign_id"))
        facts = self._report_for_ai(report)
        facts["campaign"] = {k: campaign.get(k) for k in ("campaign_id", "level", "report_count", "scam_type")} if campaign else None
        facts["reliability"] = report["assessment"].get("reliability")
        facts["ai_rules"] = {k: (report["assessment"].get("ai") or {}).get(k) for k in ("used", "risk_percent", "rules_percent", "disagreement")}
        online = bool(self.llm) and self.model_status().get("online")
        result = analyse_case(facts, self.channels, self.llm if use_ai and online else None, self.settings.ai_model)
        self.store.add_agent_run(report_id, "case_analyst", "done", result, result.get("trace", []))
        return result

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
        if not self.llm or not self.model_status().get("online"):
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
        """Structured facts only: no message text, no OCR text, no image, no session or identity.
        Indicator values are kept for domains/IBAN countries/phone prefixes only (already masked upstream)."""
        fp = report.get("fingerprint", {})
        return {"report_id": report["report_id"], "language": report["language"], "channel": report["channel"],
                "scam_type": fp.get("scam_type"), "brand": fp.get("brand"),
                "indicators": [f"{i['type']}:{_indicator_for_ai(i)}" for i in report["signals"]["indicators"]][:8],
                "tactics": fp.get("tactics", []), "reasons": [r["key"] for r in report["assessment"].get("reasons", [])],
                "risk_percent": report["assessment"]["risk_percent"], "band": report["assessment"]["band"],
                "status": report["status"], "member_actions": [a["action"] for a in report.get("member_actions", [])],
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
        model = self.model_status()
        return {"ai": {**model, "configured": bool(self.llm) and model.get("online", False), "model": model.get("label"),
                       "calls": self.stats["ai_calls"], "errors": self.stats["ai_errors"], "send_images": False},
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


def _member_evidence(signals: dict, actions: set[str]) -> None:
    """What the member did is evidence about the message: entering card details or codes means the page asked for
    them; paying means it asked for money."""
    names = {t["name"] for t in signals.get("tactics", [])}
    if "gave_details" in actions and "credential_request" not in names:
        signals.setdefault("tactics", []).append({"name": "credential_request", "evidence": "member entered card details or codes",
                                                   "source": "member"})
    if "paid" in actions and "payment_request" not in names:
        signals.setdefault("tactics", []).append({"name": "payment_request", "evidence": "member paid", "source": "member"})


_CASE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_case_id() -> str:
    """Member-facing case number TCS-XXXX-XXXX (no 0/O/1/I to avoid confusion on the phone)."""
    chars = "".join(secrets.choice(_CASE_ALPHABET) for _ in range(8))
    return f"TCS-{chars[:4]}-{chars[4:]}"


def _indicator_for_ai(indicator: dict) -> str:
    kind, value = indicator["type"], str(indicator["value"])
    if kind == "iban":
        return value[:2] + "…"          # country only
    if kind == "phone":
        return value[:6] + "…"          # country / operator prefix only
    if kind == "email":
        return "…@" + value.split("@")[-1]   # sender domain only
    if kind == "url":
        return normalise_host(value)    # host only, never the path (it can carry tracking ids)
    return value[:120]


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

"""The fine-tuned Apertus runs on OUR model server (scripts/serve_model.py). These tests run the real server code
with a fake engine (no 16 GB download) and check the whole path: hub client -> server -> parsed assessment ->
AI-first decision bounded by the rules -> what the member and the expert are shown."""
from __future__ import annotations

import json
import socket
import threading
import time

import pytest

from hub.agents import ThreatAnalyst, parse_threat_output
from hub.ai_agent import LLMClient
from hub.views import report_detail, _report_row
from scripts.serve_model import CHAT, THREAT, build_app
from tests.test_community_learning import Member


class FakeEngine:
    device, adapter_id, adapter_path = "cpu", "abc123def456", "x"

    def __init__(self, verdict="scam", p=0.95):
        self.verdict, self.p, self.calls = verdict, p, []

    def models(self):
        return [{"id": THREAT, "meta": {"label": "Apertus 8B · TCS fine-tune", "adapter": self.adapter_id}}, {"id": CHAT, "meta": {}}]

    def generate(self, model_name, messages, max_tokens, temperature, want_logprobs, top_n):
        self.calls.append(model_name)
        if model_name == THREAT:
            text = json.dumps({"verdict": self.verdict, "tactics": ["lookalike_domain", "small_fee", "not_a_tactic"],
                               "rationale": "Small customs fee through a look-alike link"})
            other = "legit" if self.verdict == "scam" else "scam"
            import math
            lp = [{"token": '{"', "logprob": 0.0, "top_logprobs": []}, {"token": "verdict", "logprob": 0.0, "top_logprobs": []},
                  {"token": self.verdict, "logprob": math.log(self.p),
                   "top_logprobs": [{"token": self.verdict, "logprob": math.log(self.p)}, {"token": other, "logprob": math.log(1 - self.p)}]}]
            choice = {"message": {"content": text}, "logprobs": {"content": lp} if want_logprobs else None}
        else:
            choice = {"message": {"content": "Please call your bank using the number on your card."}}
        return {"model": model_name, "choices": [choice]}


def _serve(engine, token=None):
    import uvicorn

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(build_app(engine, token), host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    return server, f"http://127.0.0.1:{port}/v1"


@pytest.fixture()
def model_server():
    engine = FakeEngine()
    server, url = _serve(engine)
    yield engine, url
    server.should_exit = True


def _use_model(service, url, token=""):
    service.llm = LLMClient(url, token, CHAT)
    service.threat_analyst = ThreatAnalyst(service.llm, THREAT, service.channels.scam_type_ids())
    service.assistant.llm = service.llm


def test_fine_tuned_model_makes_the_first_assessment(service, model_server):
    engine, url = model_server
    _use_model(service, url)
    m = Member(service)
    report = m.report("Swiss Post: customs fee CHF 2.95 due today at https://post-ch-zoll.example/pay")
    stored = service.store.report(report["report_id"])
    note = stored["ai"]
    assert engine.calls[0] == THREAT and note["used"] and note["p_scam"] == 0.95 and note["risk_percent"] == 95
    assert note["tactics"] == ["lookalike_domain", "small_fee"]      # unknown names dropped
    assert stored["assessment"]["ai"]["used"] and stored["assessment"]["engine"] == "decision-v2-ai-first"
    card = [x for x in service.store.messages(report["report_id"]) if x.get("kind") == "diagnosis_card"][0]
    assert card["ai"]["used"] and card["ai"]["risk_percent"] == 95 and card["ai"]["relation"] in {"agreed", "raised", "lowered"}
    assert card["ai"]["tactics"] and not any("{" in text for text in card["ai"]["tactics"])
    assert _report_row(stored, service)["ai_percent"] == 95
    assert report_detail(stored, service)["ai"]["label"] == "Apertus 8B · TCS fine-tune"
    assert service.pipeline_status()["ai"]["online"] and service.pipeline_status()["ai"]["adapter"] == "abc123def456"


def test_model_cannot_talk_a_hard_scam_down(service):
    engine = FakeEngine(verdict="legit", p=0.97)
    server, url = _serve(engine)
    try:
        _use_model(service, url)
        m = Member(service)
        report = m.report("PostFinance: your account is blocked. Enter your password and the SMS code at https://postfinance-secure-login.example")
        stored = service.store.report(report["report_id"])
        assert stored["ai"]["risk_percent"] == 3
        assert stored["assessment"]["risk_percent"] >= 30                 # rule floor from hard evidence
        card = [x for x in service.store.messages(report["report_id"]) if x.get("kind") == "diagnosis_card"][0]
        assert card["ai"]["relation"] == "raised"
    finally:
        server.should_exit = True


def test_chat_jobs_use_the_base_model(service, model_server):
    from tests.test_desk_v4 import _seal

    engine, url = model_server
    _use_model(service, url)
    m = Member(service)
    report = m.report("Hello, is this real? https://post-ch-zoll.example/pay customs fee CHF 2.95")
    service.member_message(m.session, report["report_id"], _seal(service, {"text": "What does customs mean here?"}))
    assert CHAT in engine.calls
    result = service.case_analyst(report["report_id"], use_ai=True)
    assert result["source"] in {"ai", "rules"} and engine.calls.count(CHAT) >= 2


def test_model_offline_means_rules_only_and_says_so(service):
    service.llm = LLMClient("http://127.0.0.1:9/v1", "", CHAT)
    service.threat_analyst = ThreatAnalyst(service.llm, THREAT, service.channels.scam_type_ids())
    m = Member(service)
    report = m.report("Swiss Post: customs fee CHF 2.95 due today at https://post-ch-zoll.example/pay")
    stored = service.store.report(report["report_id"])
    assert stored["ai"] == {"used": False, "off": "offline"} and not stored["assessment"]["ai"]["used"]
    card = [x for x in service.store.messages(report["report_id"]) if x.get("kind") == "diagnosis_card"][0]
    assert card["ai"] == {"used": False, "off": "offline"}
    assert stored["assessment"]["band"] in {"suspicious", "very_likely_scam"}


def test_server_token_is_enforced():
    engine = FakeEngine()
    server, url = _serve(engine, token="s3cret")
    try:
        assert not LLMClient(url, "", CHAT).status(max_age=0)["online"]
        assert LLMClient(url, "s3cret", CHAT).status(max_age=0)["models"] == [THREAT, CHAT]
    finally:
        server.should_exit = True


def test_output_formats():
    assert parse_threat_output('{"risk_percent": 81, "confidence": 0.7, "tactics": [{"name": "urgency", "evidence": "today"}]}')["risk_percent"] == 81
    assert {t["name"] for t in parse_threat_output("scam\nlookalike_domain; small_fee")["tactics"]} == {"lookalike_domain", "small_fee"}
    legit = parse_threat_output('{"label": "legit", "tactics": []}')
    assert legit["verdict"] == "legit" and legit["risk_percent"] == 15

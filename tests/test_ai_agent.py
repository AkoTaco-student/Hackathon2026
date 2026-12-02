import json

import pytest

from hub.ai_agent import AnalystAgent, LLMClient, LLMError, extract_json, normalise_assessment

INCIDENT = {"incident_id": "inc-1", "title": "t", "kill_chain_stages": ["delivery", "execution"],
            "organisations": [{"id": "org-one"}, {"id": "org-two"}],
            "shared_indicators": [{"type": "domain", "ref": "DOMAIN-abcd1234"}]}
FINAL = {"headline": "H", "assessment": "A", "confidence": "medium",
         "recommended_actions": [{"audience": "org-one", "urgency": "now", "action": "block"},
                                 {"audience": "not-a-member", "action": "x"}, "reset passwords"]}


class ScriptedLLM(LLMClient):
    def __init__(self, replies):
        super().__init__("http://unused", "k", "m")
        self.replies = list(replies)
        self.requests = []

    def chat(self, messages, tools=None):
        self.requests.append({"messages": list(messages), "tools": tools})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return {"choices": [{"message": reply}]}


def _call(name, args, i):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def test_native_tool_loop():
    tools_called = []
    llm = ScriptedLLM([_call("get_incident_timeline", {}, 0), _call("lookup_indicator", {"ref": "DOMAIN-abcd1234"}, 1),
                       _call("submit_assessment", FINAL, 2)])
    agent = AnalystAgent(llm, lambda n, a: tools_called.append((n, a)) or {"ok": True}, lambda: INCIDENT, mode="tools")
    out = agent.run()
    assert out["mode"] == "tools" and out["tool_calls"] == ["get_incident_timeline", "lookup_indicator"]
    assert tools_called[1] == ("lookup_indicator", {"ref": "DOMAIN-abcd1234"})
    audiences = [a["audience"] for a in out["assessment"]["recommended_actions"]]
    assert audiences == ["org-one", "all", "all"]
    assert llm.requests[1]["messages"][-1]["role"] == "tool"


def test_auto_mode_falls_back_to_json_protocol():
    llm = ScriptedLLM([
        LLMError("LLM HTTP 400", 400, '{"error": "tool_choice auto is not supported"}'),
        {"role": "assistant", "content": '```json\n{"thought": "look", "action": "get_related_incidents", "args": {}}\n```'},
        {"role": "assistant", "content": 'Done: {"final": ' + json.dumps(FINAL) + "}"},
    ])
    out = AnalystAgent(llm, lambda n, a: {"related": []}, lambda: INCIDENT, mode="auto").run()
    assert out["mode"] == "json" and out["tool_calls"] == ["get_related_incidents"]
    assert llm.requests[1]["tools"] is None


def test_errors_surface_in_tools_mode():
    llm = ScriptedLLM([LLMError("LLM HTTP 401", 401, "unauthorized")])
    with pytest.raises(LLMError):
        AnalystAgent(llm, lambda n, a: {}, lambda: INCIDENT, mode="auto").run()


def test_extract_and_normalise():
    assert extract_json('noise {"a": {"b": "}"}} trailing') == {"a": {"b": "}"}}
    result = normalise_assessment({"confidence": "certain", "what_it_establishes": "one"}, INCIDENT)
    assert result["confidence"] == "low" and result["what_it_establishes"] == ["one"]
    assert result["kill_chain_stage"] == "execution"

"""Scenario loading and media preparation shared by the runner, the evaluator and the tests."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import ROOT
from simulation.media import render
from simulation.webp import encode_for_analysis, encode_for_evidence

DEFAULT_SCENARIO = ROOT / "scenarios" / "tcs_member_reports.json"
REPORT_KINDS = {"report"}
EXPERT_KINDS = {"expert_campaign", "expert_review"}
MEMBER_KINDS = {"member_feedback", "member_message", "member_action"}


@dataclass
class PreparedImage:
    data: bytes                 # analysis copy (sent to the hub key, never stored)
    meta: dict[str, Any]
    png: bytes
    evidence: bytes = b""       # evidence copy (sent to the TCS Desk key, stored only with consent)
    evidence_meta: dict[str, Any] | None = None


def load(path: Path | str | None = None) -> dict[str, Any]:
    scenario = json.loads(Path(path or DEFAULT_SCENARIO).read_text(encoding="utf-8"))
    refs = set()
    for step in scenario["steps"]:
        kind = step.get("kind")
        if kind not in REPORT_KINDS | EXPERT_KINDS | MEMBER_KINDS:
            raise ValueError(f"unknown step kind {kind!r}")
        if kind == "report":
            if step["ref"] in refs:
                raise ValueError(f"duplicate ref {step['ref']}")
            refs.add(step["ref"])
        else:
            target = step.get("ref") or step.get("of_ref")
            if target not in refs:
                raise ValueError(f"step at {step['at']}s refers to {target}, which is not reported before it")
    scenario["steps"].sort(key=lambda s: s["at"])
    return scenario


def prepare_image(step: dict[str, Any], when: datetime | None = None) -> PreparedImage | None:
    """Render the synthetic picture and encode it with the same adaptive WebP policy as the browser."""
    if not step.get("media"):
        return None
    png = render(step["media"], when or datetime.now())
    encoded = encode_for_analysis(png)
    evidence = encode_for_evidence(png)
    meta = {"codec": "image/webp", "mode": encoded.mode, "width": encoded.width, "height": encoded.height,
            "bytes": len(encoded.data), "encoder": "pillow-libwebp (scenario)", "purpose": "analysis",
            "classifier": {"reason": encoded.reason, "qr_detected": encoded.reason == "qr",
                           "colours": encoded.original.get("colours"), "flat_ratio": encoded.original.get("flat_ratio")},
            "original": {k: encoded.original.get(k) for k in ("width", "height", "bytes", "type")}}
    evidence_meta = {"codec": "image/webp", "mode": evidence.mode, "width": evidence.width, "height": evidence.height,
                     "bytes": len(evidence.data), "purpose": "evidence"}
    return PreparedImage(encoded.data, meta, png, evidence.data, evidence_meta)


def reply_text(step: dict[str, Any], lang: str) -> str | None:
    reply = step.get("reply")
    if isinstance(reply, dict):
        return reply.get(lang) or reply.get("en") or next(iter(reply.values()), None)
    return reply

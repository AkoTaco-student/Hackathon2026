"""Scenario loading and media preparation shared by the runner, the evaluator and the tests."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import ROOT
from simulation.media import render
from simulation.webp import encode_adaptive

DEFAULT_SCENARIO = ROOT / "scenarios" / "tcs_member_reports.json"
REPORT_KINDS = {"report"}
EXPERT_KINDS = {"expert_campaign", "expert_review"}
MEMBER_KINDS = {"member_feedback", "member_message"}


@dataclass
class PreparedImage:
    data: bytes
    meta: dict[str, Any]
    png: bytes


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
    encoded = encode_adaptive(png)
    meta = {"codec": "image/webp", "mode": encoded.mode, "width": encoded.width, "height": encoded.height,
            "bytes": len(encoded.data), "encoder": "pillow-libwebp (scenario)",
            "classifier": {"reason": encoded.reason, "qr_detected": encoded.reason == "qr",
                           "colours": encoded.original.get("colours"), "flat_ratio": encoded.original.get("flat_ratio")},
            "original": {k: encoded.original.get(k) for k in ("width", "height", "bytes", "type")}}
    return PreparedImage(encoded.data, meta, png)


def reply_text(step: dict[str, Any], lang: str) -> str | None:
    reply = step.get("reply")
    if isinstance(reply, dict):
        return reply.get(lang) or reply.get("en") or next(iter(reply.values()), None)
    return reply

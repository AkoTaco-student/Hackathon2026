"""Per-case AI analyst for the TCS expert (the "AI analyst (Apertus)" panel of the Desk).

It reads STRUCTURED FACTS ONLY - band, risk, reliability, tactics, indicator types (hosts / country codes),
campaign level, what the member did. It never sees the message text, the OCR text, the image or the member's
identity. Without an AI key a deterministic recommendation is produced from the same facts, so the panel always
works; with a key, Apertus may refine the recommendation but stays bounded by the facts (see `_bound`).
"""
from __future__ import annotations

import json
from typing import Any

from hub.ai_agent import LLMError, extract_json

URGENT_ACTIONS = {"paid", "gave_details"}
HARD_TACTICS = {"credential_request", "remote_access", "gift_card_or_crypto", "safe_account", "changed_bank_details"}

REPLIES = {
    "paid": {
        "en": "A TCS expert checked your case: this is a scam. Because you already paid or gave details, please call your bank now "
              "to block the card and dispute the payment, then report it to the police (cyber crime). Do not answer the sender again.",
        "fr": "Un expert TCS a vérifié votre dossier : il s'agit d'une arnaque. Comme vous avez déjà payé ou donné des informations, "
              "appelez tout de suite votre banque pour bloquer la carte et contester le paiement, puis signalez-le à la police. "
              "Ne répondez plus à l'expéditeur.",
    },
    "scam": {
        "en": "A TCS expert checked your case: this is a scam. Do not click, pay or reply. You can delete the message. "
              "If you are unsure about a real delivery or bill, use the organisation's official app or website.",
        "fr": "Un expert TCS a vérifié votre dossier : il s'agit d'une arnaque. Ne cliquez pas, ne payez pas, ne répondez pas. "
              "Vous pouvez supprimer le message. En cas de doute, passez par l'application ou le site officiel de l'organisation.",
    },
    "legit": {
        "en": "A TCS expert checked your case: we found no sign of a scam. If something still feels wrong, contact the organisation "
              "through its official website or app rather than the links in the message.",
        "fr": "Un expert TCS a vérifié votre dossier : nous n'avons trouvé aucun signe d'arnaque. Si quelque chose vous semble encore "
              "étrange, contactez l'organisation via son site ou son application officielle plutôt que par les liens du message.",
    },
    "unsure": {
        "en": "A TCS expert looked at your case and cannot confirm it either way yet. Please do not pay or share codes until you have "
              "checked with the organisation through its official channel. We will tell you here if we learn more.",
        "fr": "Un expert TCS a examiné votre dossier et ne peut pas encore trancher. Ne payez pas et ne donnez aucun code avant d'avoir "
              "vérifié auprès de l'organisation par son canal officiel. Nous vous informerons ici si nous en apprenons davantage.",
    },
}

PROMPT = """You assist a TCS fraud expert. You receive structured facts about ONE member case (no message text).
Recommend a verdict for the expert: "scam", "legit" or "unsure". Be conservative: never "legit" when the member
paid or gave details, when a hard tactic is present, or when the case belongs to a confirmed campaign.
Answer ONLY with JSON: {"recommendation": "...", "confidence": 0.0-1.0, "rationale": "one or two sentences"}.
Facts:
%s"""


def reply_template(kind: str, lang: str) -> str:
    texts = REPLIES.get(kind, REPLIES["unsure"])
    return texts.get(lang) or texts["en"]


def _rules(facts: dict[str, Any]) -> tuple[str, float, list[dict]]:
    trace: list[dict] = []
    band, risk = facts.get("band"), int(facts.get("risk_percent") or 0)
    reliability = float(facts.get("reliability") or 0)
    actions = set(facts.get("member_actions") or [])
    tactics = set(facts.get("tactics") or [])
    campaign = facts.get("campaign") or {}
    reasons = set(facts.get("reasons") or [])
    trace.append({"step": "engine", "detail": f"band {band}, risk {risk}%, reliability {round(reliability * 100)}%"})
    if campaign:
        trace.append({"step": "campaign", "detail": f"{campaign.get('level')} campaign, {campaign.get('report_count')} report(s)"})
    if actions:
        trace.append({"step": "member", "detail": "member reported: " + ", ".join(sorted(actions))})
    hard = sorted(tactics & HARD_TACTICS)
    if hard:
        trace.append({"step": "tactics", "detail": "hard tactics: " + ", ".join(hard)})

    if campaign.get("level") == "confirmed":
        return "scam", 0.9, trace
    if band == "very_likely_scam" or hard:
        return "scam", round(min(0.95, 0.65 + 0.3 * reliability), 2), trace
    if "ai_rules_disagree" in reasons:
        trace.append({"step": "disagreement", "detail": "AI and rules disagree strongly: check the evidence"})
        return "unsure", 0.4, trace
    if band == "no_indications" and not actions & URGENT_ACTIONS and reliability >= 0.55:
        return "legit", round(min(0.85, 0.4 + 0.5 * reliability), 2), trace
    if band == "suspicious" and risk >= 55:
        return "scam", round(0.45 + 0.3 * reliability, 2), trace
    return "unsure", round(0.3 + 0.2 * reliability, 2), trace


def _bound(facts: dict[str, Any], recommendation: str) -> str:
    """The AI may not call a case genuine against hard facts."""
    actions = set(facts.get("member_actions") or [])
    hard = set(facts.get("tactics") or []) & HARD_TACTICS
    confirmed = (facts.get("campaign") or {}).get("level") == "confirmed"
    if recommendation == "legit" and (actions & URGENT_ACTIONS or hard or confirmed):
        return "unsure"
    return recommendation


def analyse_case(facts: dict[str, Any], channels: Any, llm: Any = None, model: str | None = None) -> dict[str, Any]:
    recommendation, confidence, trace = _rules(facts)
    source, rationale = "rules", None
    if llm is not None:
        try:
            raw = llm.text(llm.chat([{"role": "user", "content": PROMPT % json.dumps(facts, ensure_ascii=False)}], max_tokens=300))
            result = extract_json(raw)
            ai_rec = str(result.get("recommendation", "")).lower()
            if ai_rec in {"scam", "legit", "unsure"}:
                bounded = _bound(facts, ai_rec)
                trace.append({"step": "apertus", "detail": f"AI suggests {ai_rec}" + (f" → bounded to {bounded}" if bounded != ai_rec else "")})
                recommendation = bounded
                confidence = round(max(0.0, min(1.0, float(result.get("confidence", confidence)))), 2)
                rationale = str(result.get("rationale", ""))[:300] or None
                source = "ai"
        except (LLMError, ValueError, TypeError, KeyError) as exc:
            trace.append({"step": "apertus", "detail": f"AI unavailable ({type(exc).__name__}); rules recommendation kept"})
    actions = set(facts.get("member_actions") or [])
    template = "paid" if recommendation == "scam" and actions & URGENT_ACTIONS else recommendation
    lang = "fr" if facts.get("language") == "fr" else "en"
    scam_label = channels.scam_type_label(facts.get("scam_type") or "unknown", "en") if facts.get("scam_type") else None
    if not rationale:
        rationale = {"scam": f"Facts point to a scam{(' (' + scam_label + ')') if scam_label and facts.get('scam_type') != 'unknown' else ''}.",
                     "legit": "Enough evidence and no scam signal; confirm as genuine if the sender checks out.",
                     "unsure": "Not enough to decide from the structured facts; look at the evidence."}[recommendation]
    return {"recommendation": recommendation, "confidence": confidence, "rationale": rationale, "source": source,
            "model": model if source == "ai" else None, "template": template, "draft_reply": reply_template(template, lang),
            "trace": trace, "reads": "structured facts only - never the message text, image or member identity"}

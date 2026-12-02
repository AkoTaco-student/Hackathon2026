"""Decision engine: signals + community knowledge → TCS scam meter.

* risk      = noisy-OR of contribution strengths (config/decision.json)
* reliability = how much evidence the judgement rests on (0..1)
* band      = no_indications | suspicious | very_likely_scam | new
* the meter never says "safe"; NEW shows no needle and routes to an expert
"""
from __future__ import annotations

from typing import Any

from analysis.channels import Channels

RAIL_BY_TACTIC = {"gift_card_or_crypto": "gift_card_or_crypto"}


def fingerprint(signals: dict[str, Any], strong_types: list[str]) -> dict[str, Any]:
    official = set(signals.get("official_hosts", []))
    keys = set()
    for item in signals.get("indicators", []):
        kind, value = item["type"], item["value"]
        if kind == "url":
            continue  # URLs link through their domain key
        if kind == "domain" and value in official:
            continue
        if kind in strong_types:
            keys.add(f"{kind}:{value}")
    rails = set()
    for item in signals.get("indicators", []):
        if item["type"] == "iban":
            rails.add("iban_ch" if item["value"].startswith(("CH", "LI")) else "iban_foreign")
    if any(q.get("kind") == "swiss_qr_bill" for q in signals.get("qr", [])):
        rails.add("qr_bill")
    names = sorted({t["name"] for t in signals.get("tactics", [])})
    if "gift_card_or_crypto" in names:
        rails.add("gift_card_or_crypto")
    if "credential_request" in names:
        rails.add("credentials")
    brand = signals["brands"][0] if signals.get("brands") else None
    scam_type = signals.get("scam_type", "unknown")
    return {
        "scam_type": scam_type,
        "brand": brand,
        "brands": signals.get("brands", []),
        "rails": sorted(rails),
        "tactics": names,
        "indicator_keys": sorted(keys),
        "lure": f"{scam_type}|{brand}" if scam_type != "unknown" and brand else None,
        "pattern": f"{scam_type}|{brand or '-'}|{'+'.join(sorted(rails)) or '-'}",
        "language": signals.get("language", "unknown"),
        "channel": signals.get("channel"),
        "intent": signals.get("intent"),
    }


def _text(config: dict, key: str, lang: str, **params: Any) -> str:
    entry = config.get("reasons", {}).get(key, {})
    template = entry.get(lang) or entry.get("en") or key
    try:
        return template.format(**params)
    except (KeyError, IndexError):
        return template


def decide(signals: dict[str, Any], fp: dict[str, Any], community: dict[str, Any], config: dict[str, Any],
           channels: Channels, lang: str = "en") -> dict[str, Any]:
    lang = lang if lang in {"en", "fr"} else "en"
    weights = config.get("signals", {})
    comm = config.get("community", {})
    brand = fp.get("brand")
    brand_name = channels.name(brand, lang) or (brand or "")
    official = ", ".join(channels.official_domains(brand)) if brand else ""
    contributions: list[dict[str, Any]] = []

    for tactic in signals.get("tactics", []):
        spec = weights.get(tactic["name"])
        if spec:
            contributions.append({"key": tactic["name"], "strength": float(spec["strength"]), "reason": spec["reason"],
                                  "evidence": tactic.get("evidence", ""), "source": tactic.get("source", "rules"),
                                  "params": {"brand": brand_name, "official": official or "the official website"}})

    for item in community.get("known_scam_indicators", []):
        contributions.append({"key": f"known:{item['type']}", "strength": comm.get("known_scam_indicator", 0.75),
                              "reason": "known_scam_indicator", "evidence": item.get("display", item["value"]),
                              "source": "community", "params": {"kind": _kind_label(item["type"], lang)}})
    campaign = community.get("campaign")
    if campaign and campaign.get("level") == "confirmed":
        contributions.append({"key": "campaign:confirmed", "strength": comm.get("confirmed_campaign_match", 0.85),
                              "reason": "confirmed_campaign", "evidence": campaign["campaign_id"], "source": "community",
                              "params": {"count": campaign.get("report_count", 0)}})
    elif campaign and campaign.get("report_count", 0) >= 1 and campaign.get("level") != "rejected":
        strength = min(comm.get("suspected_campaign_max", 0.45),
                       comm.get("suspected_campaign_per_report", 0.12) * campaign["report_count"])
        contributions.append({"key": "campaign:suspected", "strength": strength, "reason": "suspected_campaign",
                              "evidence": campaign["campaign_id"], "source": "community",
                              "params": {"count": campaign["report_count"]}})
    for rule in community.get("learned_rules", []):
        if rule.get("label") == "scam":
            contributions.append({"key": f"learned:{rule['rule_id']}", "strength": float(rule.get("strength", comm.get("learned_pattern", 0.6))),
                                  "reason": "learned_pattern", "evidence": rule.get("pattern", ""), "source": "expert",
                                  "params": {}})

    risk = 1.0
    for item in contributions:
        risk *= 1.0 - max(0.0, min(0.99, item["strength"]))
    risk = 1.0 - risk
    dampers = []
    if community.get("legit_indicators"):
        dampers.append(("legit_indicator", comm.get("legit_indicator_damping", 0.5)))
    if signals.get("official_hosts") and not any(c["key"] in {"lookalike_domain", "brand_link_mismatch"} for c in contributions):
        dampers.append(("official_link", comm.get("official_domain_damping", 0.7)))
    for rule in community.get("learned_rules", []):
        if rule.get("label") == "legit":
            dampers.append((f"learned:{rule['rule_id']}", float(rule.get("damping", 0.5))))
    for _name, factor in dampers:
        risk *= factor
    floor = float(config.get("floor_percent", 3))
    percent = int(round(max(floor, min(99.0, risk * 100))))

    rel_cfg = config.get("reliability", {})
    reliability = rel_cfg.get("base", 0.15)
    reliability += rel_cfg.get("per_signal", 0.08) * min(4, len(contributions))
    reliability += rel_cfg.get("text_weight", 0.25) * min(1.0, signals.get("text_chars", 0) / max(1, rel_cfg.get("text_chars_full", 160)))
    if fp.get("indicator_keys"):
        reliability += rel_cfg.get("indicator_bonus", 0.1)
    if signals.get("llm_used"):
        reliability += rel_cfg.get("llm_bonus", 0.1)
    if any(c["source"] in {"community", "expert"} for c in contributions):
        reliability += rel_cfg.get("community_bonus", 0.2)
    reliability = round(min(rel_cfg.get("max", 0.97), reliability), 2)

    band = next((b["id"] for b in config.get("bands", []) if b["min"] <= percent < b["max"]), "suspicious")
    new_cfg = config.get("new_rules", {})
    known_pattern = bool(campaign or community.get("known_scam_indicators") or community.get("learned_rules"))
    new_reason = None
    if reliability < new_cfg.get("min_reliability", 0.35):
        new_reason = "too_little"
    elif fp.get("scam_type") == "unknown" and percent >= new_cfg.get("unknown_type_min_risk", 30) and not known_pattern and band != "very_likely_scam":
        new_reason = "unknown_pattern"
    if new_reason:
        band = "new"

    ranked = sorted(contributions, key=lambda c: -c["strength"])
    reasons, seen = [], set()
    if new_reason:
        reasons.append({"key": new_reason, "text": _text(config, new_reason, lang)})
        seen.add(new_reason)
    for item in ranked:
        if item["reason"] in seen:
            continue
        seen.add(item["reason"])
        reasons.append({"key": item["reason"], "text": _text(config, item["reason"], lang, **item["params"])})
        if len(reasons) == 3:
            break
    if not reasons:
        reasons.append({"key": "nothing_found", "text": _text(config, "nothing_found", lang)})

    band_text = config.get("band_text", {}).get(band, {})
    org_name = brand_name or config.get("fallback_org", {}).get(lang, "the organisation")
    specific = channels.recommended_action(brand, lang) if band != "new" else None
    action_template = band_text.get("action", {}).get(lang) or band_text.get("action", {}).get("en", "")
    return {
        "engine": "decision-v1",
        "risk_percent": percent,
        "show_needle": band != "new",
        "band": band,
        "band_title": band_text.get("title", {}).get(lang, band),
        "band_explain": band_text.get("explain", {}).get(lang, ""),
        "reliability": reliability,
        "reasons": reasons,
        "action": {"text": specific or action_template.format(org=org_name), "organisation": brand,
                   "organisation_name": brand_name or None, "official_channel": channels.official_channel(brand)},
        "needs_expert": band == "new",
        "contributions": [{k: v for k, v in c.items() if k != "params"} for c in ranked],
        "dampers": [{"name": name, "factor": factor} for name, factor in dampers],
        "language": lang,
    }


def _kind_label(kind: str, lang: str) -> str:
    labels = {"iban": ("bank account (IBAN)", "compte bancaire (IBAN)"), "domain": ("website", "site web"),
              "url": ("link", "lien"), "phone": ("phone number", "numéro de téléphone"),
              "email": ("e-mail address", "adresse e-mail"), "twint": ("TWINT number", "numéro TWINT")}
    en, fr = labels.get(kind, (kind, kind))
    return fr if lang == "fr" else en

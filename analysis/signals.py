"""Deterministic signal extraction (works without any AI).

Input: the member's text + link, OCR text and QR results.
Output: a Signals dict that the decision engine scores. The optional Threat
Analyst LLM can add signals through :func:`merge_llm`, never a percentage.
"""
from __future__ import annotations

import re
from typing import Any

from analysis import indicators as ind
from analysis.channels import Channels

STOPWORDS = {
    "en": {"the", "your", "you", "and", "is", "to", "please", "click", "has", "been", "for"},
    "fr": {"le", "la", "les", "votre", "vous", "et", "est", "pour", "veuillez", "cliquez", "colis", "des"},
    "de": {"der", "die", "das", "ihr", "ihre", "sie", "und", "ist", "bitte", "klicken", "paket", "wurde"},
    "it": {"il", "la", "le", "suo", "sua", "lei", "e", "è", "per", "prego", "clicchi", "pacco", "della"},
}
TACTICS = ("payment_request", "credential_request", "urgency", "threat", "prize", "secrecy", "remote_access",
           "gift_card_or_crypto", "unsolicited_refund", "changed_bank_details", "safe_account", "easy_money", "family_new_number")


def detect_language(text: str) -> str:
    words = re.findall(r"[a-zàâçéèêëîïôûùüÿñæœäöß']+", text.lower())
    if not words:
        return "unknown"
    scores = {lang: sum(1 for w in words if w in stop) for lang, stop in STOPWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else "unknown"


_DIGIT_SWAPS = str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s"})


def _undo_digit_swaps(value: str) -> str:
    """'p0st' -> 'post': scam hosts replace letters with look-alike digits."""
    return value.translate(_DIGIT_SWAPS)


def _edit_distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def _typo_of_official(host: str, channels: Channels) -> str | None:
    """Organisation id if the host's main label is one or two typos away from an official domain label
    ('twlnt.ch' ~ 'twint.ch'). Only labels of 5+ letters are compared, shorter ones collide with real words."""
    labels = host.split(".")
    label = _undo_digit_swaps(labels[-2] if len(labels) >= 2 else labels[0]).replace("-", "")
    for org in channels.organisations:
        for domain in org.get("official_domains", []):
            official = domain.split(".")[0]
            if len(official) >= 5 and label != official and _edit_distance(label, official) <= (2 if len(official) >= 9 else 1):
                return org["id"]
    return None


def _contains(text: str, terms: list[str]) -> list[str]:
    lowered = text.lower()
    return [term for term in terms if term.lower() in lowered]


def extract_signals(text: str, link: str, ocr_text: str, qr: list[dict], channel: str,
                    channels: Channels, config: dict[str, Any]) -> dict[str, Any]:
    lexicon = config.get("lexicon", {})
    corpus = "\n".join(part for part in (text, link, ocr_text) if part)
    qr_text = "\n".join(item.get("payload", "") for item in qr if item.get("kind") in {"url", "text"})
    indicators = ind.extract(corpus + "\n" + qr_text)
    # What is PRINTED (typed, pasted or read by OCR), before the QR content is added: needed to compare both.
    printed_ibans = [item["value"] for item in ind.extract(corpus) if item["type"] == "iban"]
    printed_amounts = [amount for amount, _currency in ind.parse_amounts(corpus)]
    for item in qr:
        if item["kind"] == "swiss_qr_bill" and item["bill"]["iban"]:
            indicators.append({"type": "iban", "value": item["bill"]["iban"], "display": item["bill"]["iban"], "source": "qr_bill"})
        elif item["kind"] == "url":
            indicators.append({"type": "url", "value": item["payload"], "display": item["payload"], "source": "qr"})
            indicators.append({"type": "domain", "value": ind.normalise_host(item["payload"]), "display": ind.normalise_host(item["payload"]), "source": "qr"})
    unique: dict[tuple[str, str], dict] = {}
    for item in indicators:
        unique.setdefault((item["type"], item["value"]), item)
    indicators = list(unique.values())

    tactics: dict[str, dict] = {}

    def hit(name: str, evidence: str, source: str = "rules") -> None:
        tactics.setdefault(name, {"name": name, "evidence": evidence[:120], "source": source})

    for tactic in TACTICS:
        terms = _contains(corpus, lexicon.get(tactic, []))
        if terms:
            hit(tactic, ", ".join(terms[:3]))

    amounts = ind.parse_amounts(corpus)
    for item in qr:
        if item["kind"] == "swiss_qr_bill" and item["bill"].get("amount") is not None:
            amounts.append((item["bill"]["amount"], item["bill"].get("currency") or "CHF"))
    small_max = float(lexicon.get("small_fee_max_chf", 10))
    if any(0 < amount <= small_max for amount, _ in amounts) and "payment_request" in tactics:
        hit("small_fee", ", ".join(f"{a:.2f} {c}" for a, c in amounts[:2]))

    brands = channels.detect_brands(corpus)
    hosts = sorted({item["value"] for item in indicators if item["type"] == "domain"})
    for host in hosts:
        if any(host == s or host.endswith("." + s) for s in lexicon.get("link_shorteners", [])):
            hit("link_shortener", host)
    official_hosts, foreign_hosts = [], []
    tokens = channels.brand_tokens()
    for host in hosts:
        owner = channels.owner_of_domain(host)
        if owner:
            official_hosts.append(host)
            continue
        foreign_hosts.append(host)
        compact = host.replace("-", "").replace(".", "")
        plain = _undo_digit_swaps(compact)
        for org_id, words in tokens.items():
            if any(word in compact or word in plain for word in words):
                hit("lookalike_domain", host)
                if org_id not in brands:
                    brands.append(org_id)
                break
        else:
            typo_org = _typo_of_official(host, channels)
            if typo_org:
                hit("lookalike_domain", host)
                if typo_org not in brands:
                    brands.append(typo_org)
    if brands and foreign_hosts and "lookalike_domain" not in tactics:
        hit("brand_link_mismatch", foreign_hosts[0])
    if brands:
        hit("impersonation", ", ".join(brands))

    ibans = [item["value"] for item in indicators if item["type"] == "iban"]
    if brands and any(not iban.startswith(("CH", "LI")) for iban in ibans):
        hit("foreign_iban_swiss_brand", next(i for i in ibans if not i.startswith(("CH", "LI"))))
    for item in qr:
        if item["kind"] == "url" and not channels.owner_of_domain(ind.normalise_host(item["payload"])):
            hit("qr_to_unknown_domain", ind.normalise_host(item["payload"]))
        if item["kind"] == "swiss_qr_bill":
            creditor = item["bill"]["creditor"]["name"].lower()
            claimed = [channels.organisation(b) for b in brands]
            if claimed and creditor and not any(
                    any(alias in creditor for alias in (org or {}).get("aliases", [])) for org in claimed):
                hit("qr_bill_creditor_mismatch", item["bill"]["creditor"]["name"])
            if not item["bill"]["iban_valid"]:
                hit("qr_bill_creditor_mismatch", "invalid IBAN in QR-bill")
            # The code pays another account than the one printed on the paper: a sticker over a real
            # invoice, or a tampered PDF. Only IBANs with a valid checksum are compared, so an OCR
            # misreading of the printed IBAN cannot trigger this.
            bill_iban = item["bill"]["iban"]
            if bill_iban and item["bill"]["iban_valid"] and printed_ibans and bill_iban not in printed_ibans:
                hit("qr_bill_iban_mismatch", f"QR code: {bill_iban} / printed: {printed_ibans[0]}")
            bill_amount = item["bill"].get("amount")
            if bill_amount is not None and printed_amounts and all(abs(bill_amount - a) > 0.005 for a in printed_amounts):
                hit("qr_bill_amount_mismatch", f"QR code: {bill_amount:.2f} / text: {printed_amounts[0]:.2f}")

    scam_type = "unknown"
    for type_id, terms in config.get("scam_type_keywords", {}).items():
        if type_id.startswith("_"):
            continue
        if _contains(corpus, terms):
            scam_type = type_id
            break
    if scam_type == "unknown" and any(i["kind"] == "swiss_qr_bill" for i in qr):
        scam_type = "fake_invoice"
    if scam_type == "parcel_fee" and "customs" in brands:
        scam_type = "customs_fee"

    return {
        "language": detect_language(corpus),
        "channel": channel,
        "brands": brands,
        "scam_type": scam_type,
        "tactics": list(tactics.values()),
        "indicators": indicators,
        "official_hosts": official_hosts,
        "amounts": [{"amount": a, "currency": c} for a, c in amounts[:5]],
        "qr": qr,
        "text_chars": len(corpus.strip()),
        "intent": None,
        "llm_used": False,
    }


def merge_llm(signals: dict[str, Any], llm: dict[str, Any], channels: Channels, config: dict[str, Any]) -> dict[str, Any]:
    """Add the Threat Analyst's findings. Unknown tactic names / scam types are ignored."""
    allowed_tactics = set(config.get("signals", {}))
    names = {t["name"] for t in signals["tactics"]}
    for tactic in llm.get("tactics", []) or []:
        name = str(tactic.get("name") if isinstance(tactic, dict) else tactic)
        if name in allowed_tactics and name not in names:
            evidence = str(tactic.get("evidence", "")) if isinstance(tactic, dict) else ""
            signals["tactics"].append({"name": name, "evidence": evidence[:120], "source": "ai"})
            names.add(name)
    for brand in llm.get("brands", []) or []:
        found = channels.detect_brands(str(brand))
        for org_id in found:
            if org_id not in signals["brands"]:
                signals["brands"].append(org_id)
    scam_type = llm.get("scam_type")
    if signals["scam_type"] == "unknown" and scam_type in channels.scam_type_ids():
        signals["scam_type"] = scam_type
    existing = {(i["type"], i["value"]) for i in signals["indicators"]}
    for item in llm.get("indicators", []) or []:
        if not isinstance(item, dict):
            continue
        extracted = ind.extract(str(item.get("value", "")))
        for found in extracted:
            if (found["type"], found["value"]) not in existing:
                found["source"] = "ai"
                signals["indicators"].append(found)
                existing.add((found["type"], found["value"]))
    if llm.get("intent"):
        signals["intent"] = str(llm["intent"])[:200]
    if signals["language"] == "unknown" and llm.get("language") in {"en", "fr", "de", "it"}:
        signals["language"] = llm["language"]
    signals["llm_used"] = True
    return signals

from __future__ import annotations

import ipaddress
import re
from copy import deepcopy

from core.schema import SecurityEvent

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.I)
TOKEN_RE = re.compile(r"(?i)\b(api[\s_-]*key|token|password|secret)\s*[:=]\s*[^\s,;]+")
USER_RE = re.compile(r"(?i)\b(user(?:name)?|account|principal)\s*[:=]\s*[^\s,;]+")
HOST_RE = re.compile(r"(?i)\b(host(?:name)?|device|endpoint|computer)\s*[:=]\s*[^\s,;]+")


_INTERNAL_NETWORKS = [ipaddress.ip_network(net) for net in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",   # RFC 1918
    "100.64.0.0/10",                                     # carrier-grade NAT
    "127.0.0.0/8", "169.254.0.0/16", "0.0.0.0/8",        # loopback, link-local, this-network
    "fc00::/7", "fe80::/10", "::1/128", "::/128",
)]


def _is_private_ip(value: str) -> bool:
    """True for addresses that identify a participant's *internal* network.

    Documentation/benchmark ranges (RFC 5737, RFC 3849, 198.18.0.0/15) are
    deliberately treated as shareable external addresses: synthetic scenarios
    use them to stand in for internet infrastructure.
    """
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return any(address in network for network in _INTERNAL_NETWORKS if network.version == address.version)


def sanitise_text(text: str) -> tuple[str, list[str]]:
    """Redact obvious identifiers/secrets in free text; not a substitute for DLP."""
    result = text
    redactions: list[str] = []
    result, n = EMAIL_RE.subn("[REDACTED_EMAIL]", result)
    if n:
        redactions.append("email_address")
    result, n = BEARER_RE.subn("Bearer [REDACTED]", result)
    if n:
        redactions.append("bearer_token")
    result, n = TOKEN_RE.subn(lambda m: f"{m.group(1)}=[REDACTED]", result)
    if n:
        redactions.append("credential_like_value")
    result, n = USER_RE.subn(lambda m: f"{m.group(1)}=[REDACTED]", result)
    if n:
        redactions.append("user_identifier")
    result, n = HOST_RE.subn(lambda m: f"{m.group(1)}=[REDACTED]", result)
    if n:
        redactions.append("device_or_host_identifier")
    # Private IP addresses in narrative are suppressed. Indicator objects are
    # handled separately so an organisation can make an explicit sharing choice.
    ipv4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
    def redact_ip(match: re.Match[str]) -> str:
        if _is_private_ip(match.group(0)):
            redactions.append("private_ip_in_summary")
            return "[REDACTED_INTERNAL_IP]"
        return match.group(0)
    result = ipv4.sub(redact_ip, result)
    return result, sorted(set(redactions))


def sanitise_event(event: SecurityEvent) -> SecurityEvent:
    data = deepcopy(event.model_dump(mode="python"))
    cleaned, redactions = sanitise_text(data["summary"])
    data["summary"] = cleaned
    safe_indicators = []
    for indicator in data.get("indicators", []):
        kind = str(indicator.get("type", "")).lower()
        value = str(indicator.get("value", "")).strip()
        # By default, do not share identity-like indicators or internal hostnames.
        if kind in {"email", "email_address", "username", "hostname", "internal_host"}:
            redactions.append("identity_like_indicator")
            continue
        if kind in {"ip", "ipv4", "ip_address", "ipv6"} and _is_private_ip(value):
            redactions.append("non_public_ip_indicator")
            continue
        if kind in {"domain", "fqdn", "url"}:
            lower_value = value.lower()
            host_part = lower_value.split("/", 3)[2] if "://" in lower_value else lower_value
            if any(host_part.endswith(suffix) for suffix in (".local", ".internal", ".lan", ".corp", ".home")) or "@" in host_part:
                redactions.append("internal_or_credentialed_host_indicator")
                continue
            if kind == "url" and ("?" in value or "#" in value):
                redactions.append("url_query_or_fragment_removed")
                continue
        safe_indicators.append({**indicator, "value": value})
    data["indicators"] = safe_indicators
    data["privacy"] = {
        **(data.get("privacy") or {}),
        "sanitised": True,
        # The basic rule set cannot prove that every personal identifier is gone.
        "contains_raw_personal_data": "unknown_after_basic_sanitisation",
        "human_review_required": True,
        "policy": "basic-regex-v1",
        "redactions": sorted(set(redactions)),
    }
    return SecurityEvent.model_validate(data)

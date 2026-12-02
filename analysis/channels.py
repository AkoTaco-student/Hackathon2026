"""Official channels directory (config/official_channels.json)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

UNSET = {"", "todo"}


def _set(value: str | None) -> bool:
    return bool(value) and not str(value).strip().lower().startswith("todo")


@dataclass
class Channels:
    raw: dict[str, Any]

    @classmethod
    def load(cls, path: Path) -> "Channels":
        return cls(json.loads(path.read_text(encoding="utf-8")))

    @property
    def organisations(self) -> list[dict[str, Any]]:
        return self.raw.get("organisations", [])

    def organisation(self, org_id: str | None) -> dict[str, Any] | None:
        return next((org for org in self.organisations if org["id"] == org_id), None)

    def name(self, org_id: str | None, lang: str) -> str | None:
        org = self.organisation(org_id)
        if not org:
            return None
        names = org.get("name", {})
        for value in (names.get(lang), names.get("en"), *names.values()):
            if _set(value):
                return value
        return None

    def detect_brands(self, text: str) -> list[str]:
        lowered = f" {text.lower()} "
        found = []
        for org in self.organisations:
            for alias in org.get("aliases", []):
                if re.search(r"(?<![a-z0-9])" + re.escape(alias.lower()) + r"(?![a-z0-9])", lowered):
                    found.append(org["id"])
                    break
        return found

    def official_domains(self, org_id: str | None = None) -> list[str]:
        orgs = [self.organisation(org_id)] if org_id else self.organisations
        return [domain for org in orgs if org for domain in org.get("official_domains", [])]

    def owner_of_domain(self, host: str) -> str | None:
        host = host.lower().strip(".")
        for org in self.organisations:
            for domain in org.get("official_domains", []):
                if host == domain or host.endswith("." + domain):
                    return org["id"]
        return None

    def brand_tokens(self) -> dict[str, list[str]]:
        """Tokens that appear in lookalike hosts, e.g. 'post', 'twint', 'postfinance'."""
        tokens: dict[str, list[str]] = {}
        for org in self.organisations:
            words = {domain.split(".")[0] for domain in org.get("official_domains", [])}
            words |= {alias.replace(" ", "") for alias in org.get("aliases", []) if len(alias) >= 4 and "." not in alias}
            tokens[org["id"]] = sorted(w for w in words if len(w) >= 4)
        return tokens

    def official_channel(self, org_id: str | None) -> dict[str, str]:
        org = self.organisation(org_id) or {}
        channel = org.get("official_channel", {})
        return {key: value for key, value in channel.items() if _set(value)}

    def recommended_action(self, org_id: str | None, lang: str) -> str | None:
        org = self.organisation(org_id) or {}
        actions = org.get("recommended_action", {})
        value = actions.get(lang) or actions.get("en")
        return value if _set(value) else None

    def scam_type_label(self, type_id: str, lang: str) -> str:
        for item in self.raw.get("scam_types", []):
            if item["id"] == type_id:
                return item["label"].get(lang) or item["label"].get("en") or type_id
        return type_id.replace("_", " ")

    def scam_type_ids(self) -> list[str]:
        return [item["id"] for item in self.raw.get("scam_types", [])]

    def emergency(self, kind: str, lang: str) -> dict[str, Any]:
        plan = self.raw.get("emergency", {}).get(kind, {})
        pick = lambda d: (d.get(lang) if _set(d.get(lang)) else d.get("en")) if isinstance(d, dict) else d  # noqa: E731
        steps = [pick(step) for step in plan.get("steps", []) if _set(pick(step))]
        contacts = [{"label": pick(c.get("label", {})), "phone": c.get("phone") if _set(c.get("phone")) else "",
                     "url": c.get("url") if _set(c.get("url")) else ""}
                    for c in plan.get("contacts", []) if _set(pick(c.get("label", {})))]
        general = self.raw.get("general_reporting", {})
        return {"kind": kind, "title": pick(plan.get("title", {})) or kind, "steps": steps, "contacts": contacts,
                "general_reporting": {"name": pick(general.get("name", {})), "url": general.get("url")}
                if _set(general.get("url")) else None}


@lru_cache(maxsize=4)
def load_channels(path: str) -> Channels:
    return Channels.load(Path(path))

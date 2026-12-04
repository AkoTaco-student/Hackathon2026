"""Look-alike domains: hosts built to be mistaken for an official one.

Rules catch these better than an LLM: they are character-level (LLM tokenisers are not)
and an attacker cannot talk a checksum or an edit distance out of its verdict.

Kinds (strongest first):
  homoglyph      p0st.ch, tw1nt.ch, pоst.ch (Cyrillic о), xn--pst-…: same skeleton as an official
                 label, different characters
  embedded       post.ch.secure-pay.example, post-ch.example, www-twint-ch.info: the official
                 domain sits inside a host it does not own
  typo           twlnt.ch, postfinnance.ch, twnit.ch: 1-2 edits from an official label (longer labels only)
  tld_swap       twint.cc, postfinance.com: the official label under another top-level domain
  brand_token    twint-refund.example, mypost-delivery.example: a brand word inside the host

OCR caveat: a camera photo of a genuine "post.ch" can read as "p0st.ch". A homoglyph or typo found
ONLY in OCR text is therefore reported with ``from_ocr=True`` and weighed lower by the engine.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable

from analysis.channels import Channels

# digits and symbols used as letters; '1' can stand for 'l' or 'i'
_SWAPS = {"0": "o", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "9": "g", "@": "a", "$": "s", "!": "i"}
_ONE = ("l", "i")
# characters from other scripts that render like Latin letters (common IDN homoglyphs)
_CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d",
    "ɡ": "g", "ո": "n", "ս": "u", "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "ι": "i", "κ": "k", "ⅼ": "l", "ı": "i",
    "ł": "l", "ö": "o", "ó": "o", "ò": "o", "ô": "o", "í": "i", "ì": "i", "é": "e", "è": "e", "ê": "e",
    "á": "a", "à": "a", "â": "a", "ä": "a", "ü": "u", "ú": "u",
})
_MULTI = (("rn", "m"), ("vv", "w"), ("cl", "d"))
# a few two-label public suffixes so 'evil.co.uk' is read as 'evil'
_TWO_LEVEL = {"co.uk", "org.uk", "com.au", "co.at", "or.at", "com.br", "co.jp", "com.tr"}
MIN_TYPO_LEN = 5        # 'post', 'tcs' collide with real words: no typo matching under 5 letters


@dataclass(frozen=True)
class Lookalike:
    host: str
    org_id: str
    kind: str               # homoglyph | embedded | typo | tld_swap | brand_token
    official: str           # the official domain it imitates
    detail: str
    from_ocr: bool = False


def _idna(host: str) -> str:
    host = host.lower().strip(".")
    if "xn--" in host:
        try:
            return host.encode("ascii").decode("idna")
        except UnicodeError:
            return host
    return host


def skeletons(label: str) -> set[str]:
    """All plain-Latin readings of a label: confusables mapped, digit swaps undone, rn->m etc."""
    base = label.translate(_CONFUSABLES).replace("-", "").replace("_", "")
    variants = {""}
    for char in base:
        options = _ONE if char == "1" else (_SWAPS.get(char, char),)
        variants = {v + o for v in variants for o in options}
        if len(variants) > 64:            # pathological input: stop branching
            variants = set(list(variants)[:64])
    out = set(variants)
    for v in variants:
        for a, b in _MULTI:
            out.add(v.replace(a, b))
    return out


def registrable(host: str) -> tuple[str, str]:
    """(label, suffix) of the registrable domain: 'login.post.ch.evil.co.uk' -> ('evil', 'co.uk')."""
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in _TWO_LEVEL:
        return parts[-3], ".".join(parts[-2:])
    if len(parts) >= 2:
        return parts[-2], parts[-1]
    return parts[0], ""


def damerau(a: str, b: str) -> int:
    """Edit distance counting a swap of two neighbours ('twnit' vs 'twint') as one edit."""
    rows = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        rows[i][0] = i
    for j in range(len(b) + 1):
        rows[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = a[i - 1] != b[j - 1]
            rows[i][j] = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[-1][-1]


@lru_cache(maxsize=8)
def _official_index(channels_id: int, orgs: tuple) -> list[tuple[str, str, str, str]]:
    """(org_id, official domain, label, suffix) for every official domain."""
    index = []
    for org_id, domains in orgs:
        for domain in domains:
            label, suffix = registrable(domain)
            index.append((org_id, domain, label, suffix))
    return index


def check_host(host: str, channels: Channels, from_ocr: bool = False) -> Lookalike | None:
    host = _idna(host)
    if not host or channels.owner_of_domain(host):
        return None                                   # genuine official domain or subdomain
    orgs = tuple((org["id"], tuple(org.get("official_domains", []))) for org in channels.organisations)
    index = _official_index(id(channels), orgs)
    label, suffix = registrable(host)
    label_skeletons = skeletons(label)
    compact_host = host.replace("-", "").replace(".", "")

    for org_id, official, off_label, off_suffix in index:
        # 1. homoglyph: same skeleton, different characters (p0st.ch, pоst.ch, tw1nt.ch)
        if off_label in label_skeletons and label != off_label:
            return Lookalike(host, org_id, "homoglyph", official, f"'{label}' reads as '{off_label}'", from_ocr)
    for org_id, official, off_label, off_suffix in index:
        # 2. embedded: the whole official domain inside a host it does not own
        joined = official.replace(".", "")
        if official in host or (len(joined) >= 6 and joined in compact_host):
            return Lookalike(host, org_id, "embedded", official, f"contains '{official}'", from_ocr)
    for org_id, official, off_label, off_suffix in index:
        # 3. TLD swap: the official label under another ending
        if label == off_label and suffix != off_suffix:
            return Lookalike(host, org_id, "tld_swap", official, f".{suffix} instead of .{off_suffix}", from_ocr)
    for org_id, official, off_label, off_suffix in index:
        # 4. typo: 1 edit (2 for labels of 9+ letters), only for labels long enough not to collide with words
        if len(off_label) < MIN_TYPO_LEN:
            continue
        limit = 2 if len(off_label) >= 9 else 1
        best = min(damerau(s, off_label) for s in label_skeletons)
        if 0 < best <= limit and abs(len(label) - len(off_label)) <= limit:
            return Lookalike(host, org_id, "typo", official, f"'{label}' is {best} edit(s) from '{off_label}'", from_ocr)
    host_words = set(re.split(r"[-._]", host))
    for org_id, words in channels.brand_tokens().items():
        # 5. brand word inside the host. Short words ('post', 'tcs') only as a whole word between
        #    separators ('tcs-renouvellement', 'post-delivery'), so 'postal-museum.ch' or 'posteo.de' do not match.
        official_labels = {registrable(d)[0] for d in channels.official_domains(org_id)}
        candidates = set(words) | official_labels
        hit = next((w for w in sorted(candidates) if (len(w) >= 5 and any(w in sk for sk in skeletons(compact_host)))
                    or (len(w) < 5 and any(w in skeletons(token) for token in host_words))), None)
        if hit:
            official = (channels.official_domains(org_id) or [""])[0]
            return Lookalike(host, org_id, "brand_token", official, f"brand word '{hit}' in the address", from_ocr)
    return None


def check_hosts(hosts: Iterable[str], channels: Channels, ocr_only: set[str] | None = None) -> list[Lookalike]:
    ocr_only = ocr_only or set()
    found = []
    for host in hosts:
        hit = check_host(host, channels, from_ocr=host in ocr_only)
        if hit:
            found.append(hit)
    return found

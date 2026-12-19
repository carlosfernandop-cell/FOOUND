"""Extra ways to find a role for review. Never change the approved Brief.

The original family and explicit exclusions remain authoritative. These
variants only reach the same location, verdict, evidence and fit checks.
"""
from __future__ import annotations

import re
from functools import lru_cache

_SENIOR = re.compile(r"^(?:senior|sr\.?)\s+", re.I)
# Keep level or exact-title requirements literal. When in doubt, decline
# additional discovery across this Brief, not just the closest sentence.
_STRICT = re.compile(
    r"\b(?:exact (?:title|match)(?:s)? (?:only|required)|"
    r"(?:only|must|required|minimum|at least|no lower than)\b[^.\n]{0,45}\b(?:sr|senior)|"
    r"(?:sr\.?|senior)\b[^.\n]{0,45}\b(?:only|required|mandatory|or (?:above|higher))|"
    r"senior[- ]level only|no (?:title )?variants)\b", re.I)
_JUNIOR = re.compile(r"\b(?:jr|junior|assistant|associate|trainee|entry level|new grad|apprentice)\b")
_OTHER = re.compile(r"\b(?:assistant to|reporting to|reports to|office of|account director|"
                    r"creative operations|creative services coordinator|creative director assistant|creative director intern)\b")
_UNSAFE_BASE = {"director", "manager", "lead", "head", "officer", "vp", "executive",
                "staff", "principal", "generalist", "partner", "creative", "brand", "design"}

# These describe the function, not the employer. Never match 'creative'
# alone, unrelated directors, or a description mentioning someone's boss.
_CREATIVE = ("creative director", "director of creative", "director creative",
             "director brand creative", "director of brand creative",
             "head of creative", "head of brand creative", "creative lead",
             "vp creative", "vp of creative", "chief creative officer")
_CD = re.compile(r"^(?:(?:senior|sr|executive|group|global|principal|brand) )*"
                 r"(?:cd|ecd|gcd)(?:$| (?:brand|design|art|copy|creative|advertising|marketing|campaigns)\b)")


def words(s: str) -> str:
    return re.sub(r"[^\w+#]+", " ", s.casefold()).strip()


def variants(families, content, expand):
    """Only drop a leading Senior modifier on a specific professional role."""
    if content.get("exact_title") or content.get("strict_seniority"):
        return []

    def locked(value):
        if isinstance(value, dict):
            return any(locked(v) for v in value.values())
        if isinstance(value, list):
            return any(locked(v) for v in value)
        return isinstance(value, str) and _STRICT.search(value)

    if locked(content):
        return []
    extra = {}
    for family in families:
        base = _SENIOR.sub("", family).strip()
        if base in {"creative director", "cd", "director of creative", "director, creative"}:
            extra.update(dict.fromkeys(_CREATIVE))
        elif base != family and base not in _UNSAFE_BASE and len(base) > 2:
            for form in expand(base):
                if words(form) and form not in _UNSAFE_BASE:
                    extra[form] = None
            if base.endswith(" director"):
                extra["head of " + base[:-len(" director")]] = None
    return list(extra)


@lru_cache(maxsize=256)
def _matcher(phrases):
    # The phrases can contain punctuation, including C++ and C#.
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(p) for p in phrases) + r")(?!\w)")


@lru_cache(maxsize=256)
def _excluded(exclusions):
    return tuple(words(k) for k in exclusions if words(k))


def related(title, phrases, exclusions):
    if not phrases or not title:
        return False
    text = words(title)
    if _JUNIOR.search(text) or _OTHER.search(text):
        return False
    expanded = re.sub(r"\bsr\b", "senior", text)
    if any(k in text or k in expanded for k in _excluded(tuple(exclusions))):
        return False
    if "creative director" in phrases and _CD.match(text):
        return True
    return bool(_matcher(tuple(phrases)).search(text))


def diagnostic(counts, prior, version):
    """Diagnose repeated title starvation separately from a selective judge."""
    def stopped(c):
        return (isinstance(c, dict) and isinstance(c.get("set_aside"), dict)
                and type(c.get("market_fetched")) is int
                and c["market_fetched"] > 0 and c.get("eligible") == 0
                and (c.get("set_aside") or {}).get("title") == c["market_fetched"])
    if not version or not stopped(counts):
        return None
    consecutive = 1
    for payload in reversed(prior or []):
        if (not isinstance(payload, dict)
                or not isinstance(payload.get("authority"), dict)
                or payload["authority"].get("brief_version") != version
                or not stopped(payload.get("counts") or {})):
            break
        consecutive += 1
    if consecutive >= 5:
        return {"reason": "role_filter_empty", "checks": consecutive}
    return None

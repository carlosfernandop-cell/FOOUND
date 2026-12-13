"""The common read boundary for a model-written Brief or Candidate page."""

import json


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("ambiguous field")
        result[key] = value
    return result


def _invalid_number(_name):
    raise ValueError("invalid JSON number")


def read_chapters(text: str) -> dict | None:
    """Read one complete object. Never search inside a broken outer reply."""
    if not isinstance(text, str):
        return None
    start = text.find("{")
    if start < 0 or "[" in text[:start]:
        return None
    try:
        decoder = json.JSONDecoder(object_pairs_hook=_unique_object, parse_constant=_invalid_number)
        obj, end = decoder.raw_decode(text, start)
    except (ValueError, RecursionError):
        return None
    if any(c in text[end:] for c in "{}[]") or not isinstance(obj.get("chapters"), list):
        return None
    return obj


def cited_ids(value, known: dict[str, str]) -> list[str]:
    """A citation is an entry in an array, never a dict key or a substring."""
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(known[key] for key in value if isinstance(key, str) and key in known))

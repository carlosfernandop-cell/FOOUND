"""Property tests for the fit reply: whole families of the read failures FOOUND
has had, not single examples. No network, no key, seeded and deterministic.
Runs under pytest and as a script.

History these generalise:
- 1 December: a judgment wrapped in prose with a braced aside was thrown
  away, because the old match ran from the first "{" to the last "}" (#33).
- 2 and 3 December: replies cut off at the token ceiling were counted as
  unusable without a name, then named "truncated" (#33); the ceiling was
  raised (#41).

Invariants of _fit_reply(text, stop_reason) -> (score, why, pause, reason):
R1 recovery    any complete judgment object, wrapped in any prose, fences,
               braced asides or unscored objects, is read exactly once.
R2 no invention a reply without a complete scored object with a non-empty
               why never yields a score.
R3 named       reason is "" exactly when a score is returned, else one of
               FIT_UNUSABLE; a reply cut at the ceiling is "truncated".
R4 bounded     score is an integer in 0..100; why and pause are prefixes of
               what the model wrote, within their limits.
"""

from __future__ import annotations

import json
import random

import hunt_runner as hr

SEED = 20261203
CASES = 1500


def _ja():
    return hr._import_job_alerts_adapters()


WORDS = ["your", "platform", "work", "fits", "brand", "launch", "scope", "Zürich", "São",
         "café", "—", "–", "naïve", "🙂", "{braces}", "[list]", '"quoted"', "back\\slash",
         "new\nline", "tab\there", "100%", "€", "東京", "{", "}", ":", ","]


def _text(rng, lo=1, hi=40):
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(lo, hi)))


def _judgment(rng):
    score = rng.choice([rng.randint(0, 100), rng.randint(-50, -1), rng.randint(101, 400),
                        float(rng.randint(0, 100)) + 0.5])
    why = _text(rng, 1, 60)
    while not why.strip():
        why = _text(rng, 1, 60)
    obj = {"score": score, "why": why, "pause": _text(rng, 0, 40)}
    if rng.random() < 0.2:
        obj["extra"] = {"nested": [1, 2, {"deep": "x"}]}
    keys = list(obj)
    rng.shuffle(keys)
    return {k: obj[k] for k in keys}


def _wrapper(rng):
    """Text that may surround a judgment: prose, fences, braced asides,
    objects without a score, arrays, an unterminated brace."""
    parts = []
    for _ in range(rng.randint(0, 4)):
        kind = rng.randrange(6)
        if kind == 0:
            parts.append(_text(rng, 1, 15))
        elif kind == 1:
            parts.append("{" + _text(rng, 1, 5) + "}")
        elif kind == 2:
            parts.append(json.dumps({"note": _text(rng, 1, 5)}))
        elif kind == 3:
            parts.append("```json")
        elif kind == 4:
            parts.append(json.dumps([1, "two", {"three": 3}]))
        else:
            parts.append("{ unterminated " + _text(rng, 1, 3))
    return "\n".join(parts)


def _expected(ja, obj):
    score = max(0, min(100, int(obj["score"])))
    return score, ja._cut(obj["why"], 220), ja._cut(obj["pause"], 160)


def test_r1_recovers_any_wrapped_judgment():
    ja = _ja()
    rng = random.Random(SEED)
    for case in range(CASES):
        obj = _judgment(rng)
        before, after = _wrapper(rng), _wrapper(rng)
        text = before + ("\n" if before else "") + json.dumps(obj, ensure_ascii=rng.random() < 0.5) + ("\n" if after else "") + after
        stop = rng.choice(["end_turn", "max_tokens", "", "stop_sequence"])
        got = ja._fit_reply(text, stop)
        want = _expected(ja, obj) + ("",)
        assert got == want, (case, text[:300], got, want)


def test_r2_never_invents_a_judgment():
    ja = _ja()
    rng = random.Random(SEED + 1)
    for case in range(CASES):
        obj = _judgment(rng)
        full = json.dumps(obj)
        kind = rng.randrange(4)
        if kind == 0:                                   # cut anywhere before the closing brace
            text = _wrapper(rng) + "\n" + full[: rng.randint(0, len(full) - 1)]
        elif kind == 1:                                 # a scored object whose why is empty
            text = _wrapper(rng) + json.dumps({"score": obj["score"], "why": " " * rng.randint(0, 3)})
        elif kind == 2:                                 # prose only
            text = _text(rng, 0, 30).replace("{", "(").replace("}", ")")
        else:                                           # objects without a score
            text = _wrapper(rng) + json.dumps({"why": obj["why"], "pause": obj["pause"]})
        stop = rng.choice(["end_turn", "max_tokens", ""])
        score, why, pause, reason = ja._fit_reply(text, stop)
        assert score is None and why is None and pause is None, (case, kind, text[:300])
        assert reason in ja.FIT_UNUSABLE, (case, reason)
        if stop == "max_tokens":
            assert reason == "truncated", (case, kind, reason)


def test_r3_reason_is_named_exactly_when_no_score():
    ja = _ja()
    rng = random.Random(SEED + 2)
    for case in range(CASES):
        pieces = [_wrapper(rng)]
        if rng.random() < 0.5:
            full = json.dumps(_judgment(rng))
            pieces.append(full if rng.random() < 0.5 else full[: rng.randint(0, len(full))])
        text = "\n".join(pieces)
        score, why, pause, reason = ja._fit_reply(text, rng.choice(["end_turn", "max_tokens", ""]))
        assert (reason == "") == (score is not None), (case, text[:200], score, reason)
        assert reason in ("",) + tuple(ja.FIT_UNUSABLE), (case, reason)


def test_r4_bounded_and_faithful():
    ja = _ja()
    rng = random.Random(SEED + 3)
    for case in range(CASES):
        obj = _judgment(rng)
        obj["why"] = _text(rng, 30, 120)
        obj["pause"] = _text(rng, 20, 90)
        score, why, pause, reason = ja._fit_reply(_wrapper(rng) + json.dumps(obj) + _wrapper(rng), "end_turn")
        assert reason == "" and isinstance(score, int) and 0 <= score <= 100, (case, score, reason)
        assert len(why) <= 221 and len(pause) <= 161, (case, len(why), len(pause))
        assert obj["why"].strip().startswith(why.rstrip("…")), (case, why[:80])
        assert obj["pause"].strip().startswith(pause.rstrip("…")), (case, pause[:80])


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  ok  {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL {fn.__name__}: {str(e)[:400]}")
    print(f"\nGATE: {'FAIL' if failed else 'PASS'} — {len(tests) - failed}/{len(tests)} reply property tests, {CASES} cases each.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

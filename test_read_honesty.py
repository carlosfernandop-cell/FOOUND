"""Quality review 2026-12-01: what an edition may claim. No network, no key,
no database, synthetic roles only. Runs under pytest and as a script.

W   why now says only what the run observed: "still listed", never "still
    open"; a missing posting date is said; a resurfaced role names the day
    FOOUND first saw it. The public Shortlist default is byte-identical.
T   a tie at the top is not a choice: no "I'd start with", the same label
    whatever the input order; order, lead flag and the deep look unchanged.
F   a failed read is named by an enum from the original loop's own report,
    with no new call and no text kept; posting evidence is counted.
N   nothing consequential moved: same seats, fits, order, refusals, unread.
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
from datetime import datetime, timezone

import hunt_runner as hr
import test_hunt_runner as t

check = t.check
NOW = datetime(2026, 12, 1, 4, 0, tzinfo=timezone.utc)


def _ja():
    return hr._import_job_alerts_adapters()


def _hunt(raw, score, *, fetch_jd=lambda _u: "", agent_no=9, prior=None, probe=None):
    """One private first_edition through the Runner seam. Returns
    (payload, html, stdout, logs). Any requests.post is a test failure."""
    ja = _ja()
    db = t.MemoryDb()
    aid = t._ready_agent(db, t.STRUCTURED, agent_no=agent_no)
    for p in prior or []:
        db.editions.append({"agent_id": aid, "edition_date": "2026-09-04", "payload": p,
                            "html": "<html></html>", "outcome": "seats"})
    db.add_job(aid, "first_edition")
    posts = []
    saved_post = ja.requests.post
    ja.requests.post = lambda *a, **k: posts.append(1) or (_ for _ in ()).throw(AssertionError("network"))
    logs = []

    class H(logging.Handler):
        def emit(self, record):
            logs.append(self.format(record))

    h = H()
    hr.log.addHandler(h)
    out = io.StringIO()
    captured = []
    try:
        with contextlib.redirect_stdout(out):
            runner = hr.Runner(db, collector=lambda _c: raw, today=t.FROZEN_TODAY, fetch_jd=fetch_jd,
                               score=score, profile=t.FIXTURE_PROFILE, state_loader=lambda _a, _n: None,
                               model_probe=probe)
            original = runner._hunt

            def capture(*a, **k):
                r = original(*a, **k)
                captured.append(r)
                return r
            runner._hunt = capture
            runner.run()
    finally:
        ja.requests.post = saved_post
        hr.log.removeHandler(h)
    check("no model or network call outside the injected scorer", posts == [])
    r = captured[0]
    return r["payload"], r["html"], out.getvalue(), "\n".join(logs)


def _role(x, **kw):
    return {"title": f"Creative Director {x}", "company": f"Co{x}", "location": "Remote",
            "url": f"https://x.invalid/{x}", **kw}


# ---------------------------------------------------------------------------
# W · why now
# ---------------------------------------------------------------------------

def test_w_public_default_is_byte_identical():
    ja = _ja()
    now = t.FROZEN_NOW
    check("W public no date", ja.why_now_text({"title": "x", "company": "y"}, False) == "Still open as of 8:00 AM ET")
    check("W public new + posted", ja.why_now_text({"posted_at": datetime(2026, 8, 28, 8, tzinfo=timezone.utc)}, True, now=now)
          == "Surfaced for the first time this morning &middot; posted today &middot; still open as of 8:00 AM ET")
    check("W public resurfaced", ja.why_now_text({"posted_at": "2026-08-20T12:00:00Z"}, False, now=now)
          == "Posted 8 days ago &middot; still open as of 8:00 AM ET")
    check("W public ignores first_seen unless listed",
          ja.why_now_text({}, False, now=now, as_of="9:00 AM UTC", first_seen="2026-08-01") == "Still open as of 9:00 AM UTC")


def test_w_private_says_listed_not_open():
    ja = _ja()
    resurfaced = ja.why_now_text({"posted_at": None}, False, now=NOW, as_of="4:00 AM UTC",
                                 listed=True, first_seen="2026-09-04")
    check("W resurfaced, no date", resurfaced ==
          "First seen Sep 4 &middot; no posting date given &middot; still listed as of 4:00 AM UTC", resurfaced)
    new = ja.why_now_text({"posted_at": None}, True, now=NOW, as_of="4:00 AM UTC", listed=True, first_seen="2026-12-01")
    check("W new, no date", new ==
          "Surfaced for the first time this morning &middot; no posting date given &middot; still listed as of 4:00 AM UTC", new)
    dated = ja.why_now_text({"posted_at": "2026-11-21T00:00:00Z"}, False, now=NOW, as_of="4:00 AM UTC",
                            listed=True, first_seen="2026-11-24")
    check("W dated keeps its age, no missing-date clause", dated ==
          "First seen Nov 24 &middot; posted 10 days ago &middot; still listed as of 4:00 AM UTC", dated)
    for fs in (None, "", "not a date", "2026-12-01", "2027-01-01"):
        got = ja.why_now_text({}, False, now=NOW, as_of="4:00 AM UTC", listed=True, first_seen=fs)
        check(f"W first_seen {fs!r} is omitted", got == "No posting date given &middot; still listed as of 4:00 AM UTC", got)
    check("W another year names the year", ja.why_now_text({}, False, now=NOW, as_of="4:00 AM UTC", listed=True,
                                                          first_seen="2025-11-30").startswith("First seen Nov 30, 2025"))
    check("W no clock, no invented clock", ja.why_now_text({}, False, now=NOW, listed=True) == "No posting date given &middot; still listed")


def test_w_private_edition_never_says_still_open():
    raw = [_role("A"), _role("B", posted_at=datetime(2026, 8, 30, tzinfo=timezone.utc))]
    prior_key = hr.role_key(raw[0])
    prior = [{"seats": [{"role_key": prior_key, "first_seen": "2026-08-04"}]}]
    p, html_doc, out, logs = _hunt(raw, t._score_by_title({}, default=(70, "w", "p")), prior=prior)
    wn = {s["company"]: s["why_now"] for s in p["seats"]}
    check("W e2e resurfaced undated", wn["CoA"].startswith("First seen Aug 4 &middot; no posting date given &middot; still listed as of "), wn)
    import re
    check("W e2e new dated (the runner's clock is the wall clock)",
          re.fullmatch(r"Surfaced for the first time this morning &middot; posted \d+ days ago &middot; "
                       r"still listed as of \d{1,2}:\d{2} [AP]M UTC", wn["CoB"]) is not None, wn)
    check("W e2e never 'still open'", "still open" not in json.dumps(p).lower() and "still open" not in html_doc.lower())


# ---------------------------------------------------------------------------
# T · a tie at the top
# ---------------------------------------------------------------------------

def test_t_tie_is_not_a_choice_and_is_order_independent():
    a = {"role_key": "a", "company": "Alpha", "fit": 60}
    b = {"role_key": "b", "company": "Beta", "fit": 60}
    one, two = hr.assign_editorial_labels([a, b]), hr.assign_editorial_labels([b, a])
    for labeled in (one, two):
        check("T same label for both orders", [s["seclabel"] for s in labeled] == ["I can't separate these two"] * 2)
        check("T no I'd start with", not any("start with" in s["seclabel"] for s in labeled))
        check("T flags", [s["tied_at_top"] for s in labeled] == [True, True] and [s["lead"] for s in labeled] == [True, False])
    check("T order still the input's (no reordering)", [s["company"] for s in one] == ["Alpha", "Beta"]
          and [s["company"] for s in two] == ["Beta", "Alpha"])


def test_t_untied_and_lower_ties_unchanged():
    lab = hr.assign_editorial_labels([{"company": "A", "fit": 61}, {"company": "B", "fit": 60}, {"company": "C", "fit": 60}])
    check("T one point apart is still a choice (no threshold invented)",
          lab[0]["seclabel"] == "I'd start with A" and not lab[0]["tied_at_top"])
    check("T a tie below the top keeps its old labels",
          [s["seclabel"] for s in lab[1:]] == ["Worth your attention"] * 2 and not any(s["tied_at_top"] for s in lab))
    strong = hr.assign_editorial_labels([{"company": "A", "fit": 85}, {"company": "B", "fit": 85}, {"company": "C", "fit": 82}])
    check("T strong tie, then the remainder as before",
          [s["seclabel"] for s in strong] == ["I can't separate these two"] * 2 + ["Unusually strong"])
    check("T unscored seats are never a tie", hr.assign_editorial_labels([{"company": "A"}, {"company": "B"}])[0]["seclabel"]
          == "I'd start with A")
    check("T one seat", hr.assign_editorial_labels([{"company": "A", "fit": 60}])[0]["seclabel"] == "I'd start with A")
    check("T empty", hr.assign_editorial_labels([]) == [])


def test_t_edition_and_payload_say_the_tie():
    raw = [_role("A"), _role("B")]
    p, html_doc, _out, _logs = _hunt(raw, t._score_by_title({}, default=(60, "w", "p")))
    check("T payload", [(s["tied_at_top"], s["seclabel"]) for s in p["seats"]] == [(True, "I can't separate these two")] * 2)
    check("T structural lead unchanged", [s["lead"] for s in p["seats"]] == [True, False])
    check("T html says it once, never I'd start", html_doc.count("I can&rsquo;t separate these two") == 1
          and "start with" not in html_doc)
    p2, html2, _o, _l = _hunt(raw, t._score_by_title({"Creative Director A": (61, "w", "p")}, default=(60, "w", "p")))
    check("T untied edition unchanged", p2["seats"][0]["seclabel"] == "I'd start with CoA" and "I&rsquo;d start with CoA" in html2)


# ---------------------------------------------------------------------------
# F · failed reads and posting evidence
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# U · unusable replies: recovered when a judgment is present, named when not
# ---------------------------------------------------------------------------

GOOD = '{"score": 72, "why": "Your platform pattern fits.", "pause": "Scope unclear."}'


def test_u_reply_reader_table():
    jal = _ja()
    fr = jal._fit_reply
    rows = [
        (GOOD, "", (72, "")),
        ("```json\n" + GOOD + "\n```", "", (72, "")),
        ("Here is my assessment of the role.\n" + GOOD, "", (72, "")),
        (GOOD + "\nNote: the posting {was thin}.", "", (72, "")),
        ('{"score": 81, "why": "Brace in text {ok} here.", "pause": "p"}', "", (81, "")),
        ('{"score": 150, "why": "w", "pause": "p"}', "", (100, "")),
        ('{"score": "64", "why": "w", "pause": ""}', "", (64, "")),
        ('I weigh the evidence first. {"score": 70, "why": "Your sys', "max_tokens", (None, "truncated")),
        ("I cannot judge this posting: it is a JavaScript shell.", "end_turn", (None, "no_json")),
        ('{"score": 70, "why": "unterminated', "end_turn", (None, "invalid_json")),
        ('{"score": 70, "why": "", "pause": "p"}', "end_turn", (None, "incomplete")),
        ('{"score": "high", "why": "w"}', "end_turn", (None, "incomplete")),
        ('{"score": Infinity, "why": "w"}', "end_turn", (None, "incomplete")),
        ('{"score": 70, "why": null, "pause": "p"}', "end_turn", (None, "incomplete")),
        ('{"verdict": "fits", "why": "w"}', "end_turn", (None, "invalid_json")),
        ("", "", (None, "no_json")),
    ]
    for text, stop, (want_score, want_reason) in rows:
        score, why, pause, reason = fr(text, stop)
        check(f"U {text[:30]!r}", (score, reason) == (want_score, want_reason), (score, reason))
        check("U usable carries why", (reason == "") == bool(why))
    check("U reasons closed", set(jal.FIT_UNUSABLE) <= set(hr.FIT_FAILURE_REASONS))


def test_u_classifier_names_the_last_attempt():
    c = hr.classify_fit_failure
    check("U named", c("  [Fit attempt 1] unusable reply (truncated): 'RAW'") == "truncated")
    check("U last attempt wins", c("  [Fit attempt 1] unusable reply (no_json): 'a'\n"
                                   "  [Fit attempt 2] unusable reply (invalid_json): 'b'") == "invalid_json")
    check("U legacy marker kept", c("  [Fit attempt 2] unusable reply: 'b'") == "unusable_reply")
    check("U api still wins", c("  [Fit attempt 1] unusable reply (no_json): 'a'\n  [Fit API 529] x") == "http_5xx")


class _Reply:
    def __init__(self, text, stop="end_turn"):
        self.ok, self.status_code, self.text = True, 200, ""
        self._body = {"content": [{"type": "text", "text": text}], "stop_reason": stop}

    def json(self):
        return self._body


def _score_with(replies):
    jal = _ja()
    agent = jal.load_agent_config("001")
    sent = []
    saved = (jal.requests.post, jal.ANTHROPIC_KEY)
    queue = list(replies)
    jal.requests.post = lambda *a, **k: sent.append(1) or queue.pop(0)
    jal.ANTHROPIC_KEY = "offline-fixture"
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            out = jal.score_fit(agent, "PROFILE", {"title": "Design lead", "company": "Fixture Co",
                                                   "location": "Berlin", "url": "u"}, "JD")
    finally:
        jal.requests.post, jal.ANTHROPIC_KEY = saved
    return out, len(sent), buf.getvalue()


def test_u_score_fit_recovers_a_judgment_wrapped_in_prose():
    # The old greedy match ran from the first "{" to the last "}", so any
    # braced aside after the object made the whole read unusable.
    out, calls, printed = _score_with([_Reply("My read of this role.\n" + GOOD
                                              + "\n(Scores above {70} mean a strong case.)")])
    check("U recovered on the first call", out == (72, "Your platform pattern fits.", "Scope unclear.") and calls == 1, (out, calls))
    check("U nothing reported", "unusable" not in printed, printed)


def test_u_score_fit_names_why_both_attempts_failed():
    out, calls, printed = _score_with([_Reply('{"score": 70, "why": "Your sys', "max_tokens"),
                                       _Reply("Not enough posting text to judge.")])
    check("U two attempts, as before", calls == 2 and out == (None, None, None), (out, calls))
    check("U named per attempt", "unusable reply (truncated)" in printed and "unusable reply (no_json)" in printed, printed)
    check("U classified as the last attempt", hr.classify_fit_failure(printed) == "no_json")
    check("U reply text never printed (public Actions log)",
          "Your sys" not in printed and "posting text" not in printed and "chars" in printed, printed)


def test_u_score_fit_asks_for_room_to_finish():
    # 3 December: the failed fit reads were truncated at 600 tokens.
    jal = _ja()
    agent = jal.load_agent_config("001")
    asked = []
    saved = (jal.requests.post, jal.ANTHROPIC_KEY)
    jal.requests.post = lambda *a, **k: asked.append(k["json"]["max_tokens"]) or _Reply(GOOD)
    jal.ANTHROPIC_KEY = "offline-fixture"
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            jal.score_fit(agent, "PROFILE", {"title": "Design lead", "company": "Fixture Co",
                                             "location": "Berlin", "url": "u"}, "JD")
    finally:
        jal.requests.post, jal.ANTHROPIC_KEY = saved
    check("U fit read ceiling is the named constant", asked == [jal.FIT_MAX_TOKENS], asked)
    check("U fit read ceiling leaves room past 600", jal.FIT_MAX_TOKENS >= 1200, jal.FIT_MAX_TOKENS)


def test_u_failed_reads_carry_their_posting_class():
    def scorer(_a, _p, job, _jd):
        if job["title"].endswith("A"):
            return 72, "why", "pause"
        print("  [Fit attempt 1] unusable reply (truncated): 'RAW'")
        print("  [Fit attempt 2] unusable reply (no_json): 'RAW'")
        return None, None, None

    fetch = lambda url: ("Responsibilities " * 40) if url.endswith("B") else "Enable JavaScript to run this app."
    raw = [_role(x, url=f"https://x.invalid/{x}") for x in "ABC"]
    p, _html, out, _logs = _hunt(raw, scorer, fetch_jd=fetch)
    rq = p["read_quality"]
    check("U failed named", rq["failed"] == {"no_json": 2}, rq)
    check("U failed posting split", rq["failed_posting"] == {"short": 1, "text": 1}, rq)
    check("U no raw text kept", "RAW" not in json.dumps(rq) and "'RAW'" not in out.split("[operator]")[-1])


def test_f_classifier_table():
    c = hr.classify_fit_failure
    rows = [
        ('  [Fit API 400] {"error": "RAWBODY"}', "http_4xx"),
        ("  [Fit API 401] {}", "http_4xx"),
        ("  [Fit API 429] {}", "http_429"),
        ("  [Fit API 500] {}", "http_5xx"),
        ("  [Fit API 529] overloaded", "http_5xx"),
        ("  [Fit error] Role X: HTTPSConnectionPool(host='h', port=443): Read timed out. (read timeout=60)", "timeout"),
        ("  [Fit error] Role X: 'score'", "error"),
        ("  [Fit attempt 1] unusable reply: 'x'\n  [Fit attempt 2] unusable reply: 'y'", "unusable_reply"),
        ("  [Fit attempt 1] unusable reply: 'x'\n  [Fit API 529] overloaded", "http_5xx"),
        ("", "unreported"),
    ]
    for text, want in rows:
        check(f"F {want}", c(text) == want, c(text))
    check("F enum closed", set(want for _t, want in rows) <= set(hr.FIT_FAILURE_REASONS))
    e = hr.posting_evidence_class
    check("F posting none", e("") == "none" and e("   \n ") == "none" and e(None) == "none")
    check("F posting short", e("You need to enable JavaScript to run this app.") == "short")
    check("F posting text", e("Responsibilities " * 40) == "text")


def test_f_partial_failures_are_named_without_text_or_calls():
    calls = []

    def scorer(_a, _p, job, jd):
        calls.append(job["title"])
        tag = job["title"][-1]
        if tag == "A":
            return 72, "why RAWWHY", "pause"
        if tag == "B":
            print('  [Fit API 429] {"error": {"message": "RAWBODY rate"}}')
        elif tag == "C":
            print(f"  [Fit error] {job['title']}: HTTPSConnectionPool(host='secret.invalid'): Read timed out.")
        else:
            print("  [Fit attempt 1] unusable reply: 'RAWREPLY'")
            print("  [Fit attempt 2] unusable reply: 'RAWREPLY'")
        return None, None, None

    raw = [_role(x) for x in "ABCD"]
    probes = []
    p, html_doc, out, logs = _hunt(raw, scorer, probe=lambda: probes.append(1) or "all_model_reads_failed")
    check("F one read per role, no retry added", sorted(calls) == sorted(r["title"] for r in raw))
    check("F no probe on a partial day", probes == [])
    check("F counts keys unchanged (the exact-dict test elsewhere still holds)",
          not any(k.startswith(("read_", "posting")) for k in p["counts"]), sorted(p["counts"]))
    check("F counts as before", p["counts"]["model_reads_attempted"] == 4 and p["counts"]["model_reads_failed"] == 3)
    check("F classes", p["read_quality"]["failed"] == {"http_429": 1, "timeout": 1, "unusable_reply": 1}, p["read_quality"])
    line = [ln for ln in out.splitlines() if ln.startswith("[operator]")][0]
    check("F operator line names them last", line.endswith(" read_failed=http_429:1,timeout:1,unusable_reply:1 posting=none:4"), line)
    blob = out + "\n" + logs + "\n" + json.dumps(p["read_quality"]) + json.dumps(p["counts"])
    check("F nothing captured leaks", not any(x in blob for x in ("RAWBODY", "RAWREPLY", "RAWWHY", "secret.invalid",
                                                                    "Creative Director", "CoB", "x.invalid")))


def test_f_all_reads_failed_still_probes_once_and_names_classes():
    probes = []

    def scorer(_a, _p, _job, _jd):
        print("  [Fit API 400] {}")
        return None, None, None

    p, _h, out, _l = _hunt([_role("A"), _role("B")], scorer, probe=lambda: probes.append(1) or "all_model_reads_failed")
    check("F existing probe behaviour kept", probes == [1] and p["engine_reason"] == "all_model_reads_failed")
    check("F classes on an unavailable day", p["read_quality"]["failed"] == {"http_4xx": 2})
    check("F unavailable operator line carries them", "read_failed=http_4xx:2" in out, out)


def test_f_posting_evidence_is_counted_and_never_changes_the_input():
    pages = {"https://x.invalid/A": "", "https://x.invalid/B": "You need to enable JavaScript to run this app.",
             "https://x.invalid/C": "About the role. " * 40}
    seen = {}

    def scorer(_a, _p, job, jd):
        seen[job["title"]] = jd
        return 70, "w", "p"

    raw = [_role("A"), _role("B"), _role("C")]
    p, _h, out, _l = _hunt(raw, scorer, fetch_jd=lambda u: pages[u])
    check("F the judge receives exactly what was fetched", [seen[r["title"]] for r in raw] == [pages[r["url"]] for r in raw])
    check("F posting counts", p["read_quality"]["posting"] == {"none": 1, "short": 1, "text": 1}, p["read_quality"])
    by = {s["company"]: s["posting_evidence"] for s in p["seats"]}
    check("F per seat", by == {"CoA": "none", "CoB": "short", "CoC": "text"}, by)
    check("F evidence hash rule unchanged", [bool(s["evidence_hash"]) for s in sorted(p["seats"], key=lambda s: s["company"])]
          == [False, True, True])


def test_f_operator_tail_drops_anything_outside_the_enums():
    line = hr.operator_line(9, {}, "ai", "seats", read_quality={"failed": {"http_429": 2, "Secret Role": 1, "error": True},
                                                                "posting": {"none": 1, "<b>": 3}})
    check("F only enums and ints", line.endswith(" read_failed=http_429:2 posting=none:1"), line)
    check("F absent read_quality adds nothing", hr.operator_line(9, {}, "ai", "seats").endswith("outcome=seats"))


# ---------------------------------------------------------------------------
# B · board text when the posting page is a JavaScript shell
# ---------------------------------------------------------------------------

SHELL = ("<html><head><script>window.__app={}</script><style>.x{}</style></head>"
         "<body><div id='root'></div>Duolingo Careers. Loading</body></html>")
BOARD_HTML = "&lt;p&gt;You will lead the brand voice across " + "markets, campaigns and product. " * 20 + "&lt;/p&gt;"
GH_LIST = "https://boards-api.greenhouse.io/v1/boards/duolingo/jobs"
GH_JOB = "https://boards-api.greenhouse.io/v1/boards/duolingo/jobs/8442934002"
DUO = "https://careers.duolingo.com/jobs/8442934002?gh_jid=8442934002"


class _Get:
    def __init__(self, ok=True, data=None, text=""):
        self.ok, self.status_code, self._data, self.text = ok, 200 if ok else 500, data, text

    def json(self):
        return self._data


def _board_world(routes):
    """Route requests.get by URL; record every URL. No network."""
    jal = _ja()
    calls = []
    saved = jal.requests.get
    jal._BOARD_POSTINGS.clear()

    def get(url, headers=None, timeout=None):
        calls.append(url)
        hit = routes.get(url)
        if hit is None:
            raise AssertionError(f"unexpected url {url}")
        if isinstance(hit, Exception):
            raise hit
        return hit

    jal.requests.get = get
    return jal, calls, lambda: setattr(jal.requests, "get", saved)


def _old_scrape(html_text):
    import html as h, re as r
    t = r.sub(r"<script.*?</script>", " ", html_text, flags=r.S | r.I)
    t = r.sub(r"<style.*?</style>", " ", t, flags=r.S | r.I)
    t = r.sub(r"<[^>]+>", " ", t)
    t = h.unescape(t)
    return r.sub(r"\s+", " ", t).strip()[:6000]


def test_b_greenhouse_shell_reads_the_board_text():
    gh = {"jobs": [{"id": 8442934002, "title": "Creative Director", "absolute_url": DUO, "location": {"name": "NY"}}]}
    jal, calls, restore = _board_world({GH_LIST: _Get(data=gh), DUO: _Get(text=SHELL),
                                        GH_JOB: _Get(data={"content": BOARD_HTML})})
    try:
        listed = jal.fetch_greenhouse("duolingo", "Duolingo")
        jd = jal.fetch_jd_text(DUO)
    finally:
        restore()
    check("B listed as before", listed[0]["url"] == DUO and set(listed[0]) == {"title", "location", "url", "company", "posted_at"})
    check("B shell alone is short", hr.posting_evidence_class(_old_scrape(SHELL)) == "short")
    check("B board text reaches the judge", jd.startswith("You will lead the brand voice") and "<" not in jd
          and "&lt;" not in jd and hr.posting_evidence_class(jd) == "text", jd[:80])
    check("B one extra call, to the board's own job", calls == [GH_LIST, DUO, GH_JOB], calls)


def test_b_a_full_page_makes_no_extra_call_and_is_byte_identical():
    page = "<html><body><h1>Creative Director</h1>" + "<p>Lead the studio &amp; the craft.</p>" * 30 + "</body></html>"
    gh = {"jobs": [{"id": 8442934002, "title": "CD", "absolute_url": DUO, "location": {}}]}
    jal, calls, restore = _board_world({GH_LIST: _Get(data=gh), DUO: _Get(text=page)})
    try:
        jal.fetch_greenhouse("duolingo", "Duolingo")
        jd = jal.fetch_jd_text(DUO)
    finally:
        restore()
    check("B same text as the old scrape", jd == _old_scrape(page))
    check("B no board call", calls == [GH_LIST, DUO], calls)


def test_b_unlisted_or_failing_board_keeps_the_page_and_never_raises():
    other = "https://example.invalid/jobs/1"
    gh = {"jobs": [{"id": 8442934002, "title": "CD", "absolute_url": DUO, "location": {}},
                   {"id": "x1", "title": "CD", "absolute_url": "https://careers.duolingo.com/jobs/x1", "location": {}}]}
    for fail in (_Get(ok=False), ConnectionError("down"), _Get(data={"content": None})):
        jal, calls, restore = _board_world({GH_LIST: _Get(data=gh), DUO: _Get(text=SHELL),
                                            GH_JOB: fail, other: _Get(text=SHELL)})
        try:
            jal.fetch_greenhouse("duolingo", "Duolingo")
            jd = jal.fetch_jd_text(DUO)
            jd_other = jal.fetch_jd_text(other)
        finally:
            restore()
        check(f"B failure keeps the page ({type(fail).__name__})", jd == _old_scrape(SHELL), jd)
        check("B unlisted role untouched", jd_other == _old_scrape(SHELL) and calls.count(other) == 1
              and GH_JOB not in calls[calls.index(other):], calls)
        check("B a non numeric id is never used", "https://careers.duolingo.com/jobs/x1" not in jal._BOARD_POSTINGS)


def test_b_ashby_shell_uses_the_listed_description_without_a_call():
    lst = "https://api.ashbyhq.com/posting-api/job-board/fixture"
    url = "https://jobs.ashbyhq.com/fixture/abc"
    plain = "Shape the product story. " * 30
    ab = {"jobs": [{"id": "abc", "title": "Brand lead", "jobUrl": url, "location": "Berlin", "descriptionPlain": plain},
                   {"id": "def", "title": "Design lead", "jobUrl": url + "2", "location": "Berlin",
                    "descriptionHtml": "<p>Own the system &amp; " + "the craft. " * 40 + "</p>"}]}
    jal, calls, restore = _board_world({lst: _Get(data=ab), url: _Get(text=SHELL), url + "2": _Get(ok=False)})
    try:
        listed = jal.fetch_ashby("fixture", "Fixture")
        jd = jal.fetch_jd_text(url)
        jd2 = jal.fetch_jd_text(url + "2")
    finally:
        restore()
    check("B ashby listed as before", [j["url"] for j in listed] == [url, url + "2"])
    check("B ashby plain used", jd == plain.strip() and hr.posting_evidence_class(jd) == "text")
    check("B ashby html made readable", jd2.startswith("Own the system & the craft.") and "<" not in jd2, jd2[:60])
    check("B no extra call", calls == [lst, url, url + "2"], calls)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        print(fn.__name__)
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  FAIL {fn.__name__}: {e}")
    print()
    print(f"GATE: {'FAIL' if failed else 'PASS'} — {len(tests) - failed}/{len(tests)} read honesty tests.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())


def test_synthesis_reads_with_the_hunts_model():
    # The reading model was a retired snapshot for a week before anyone saw it
    # (404 on every read after 30 November 2026). Keep one model across the
    # engine so a retirement breaks the hunt too, where it is seen at once.
    import job_alerts
    import synthesis_runner
    assert synthesis_runner.MODEL_ID == job_alerts.CLAUDE_MODEL
    assert synthesis_runner.MODEL_ID != "claude-sonnet-4-5-20250929"


def test_open_mirror_counts_rows_without_a_handle():
    # FND-38: Memory shows deal-breakers that have no handle, so a waiting
    # deal-breaker keeps the Mirror open and the Brief waits for it (or for
    # the quiet period), instead of being drafted without the salary floor.
    import hunt_runner as hr
    seen = []
    db = hr.RestDb("https://fixture.invalid", "fixture-key")
    db._get = lambda path: seen.append(path) or [{"id": "a"}, {"id": "b"}]
    assert db.open_mirror_count("00000000-0000-4000-8000-000000000001") == 2
    assert "handle=" not in seen[0]
    assert "status=eq.active" in seen[0] and "provenance=in.(stated,extracted,inferred)" in seen[0]


def test_reporting_line_is_not_a_target_role():
    # 7 December, test person 002: "design reporting directly to the CEO or
    # Chief Product Officer" compiled into the families "ceo" and "chief
    # product officer", and the only eligible role of 7,063 was "Executive
    # Assistant to the CEO". A reporting line names who the seat answers to.
    import hunt_runner as hr
    content = {"chapters": [
        {"title": "THE MOVE", "subjects": [{"handle": "The seat", "lines": [
            "Take a seat at the leadership table, with design reporting directly to the CEO or Chief Product Officer."]}]},
        {"title": "ROLE SPACE", "subjects": [{"handle": "Craft", "lines": ["Head of Design, VP of Design."]}]},
        {"title": "WHERE", "subjects": [{"handle": "Geography", "lines": ["Chicago, remote US, New York."]}]},
    ]}
    cfg = hr.compile_from_content(content, "2026-12-08T00:00:00Z", "test")
    assert cfg["families"] == ["head of design", "vp design"]
    assert not any("ceo" in i or "chief" in i for i in cfg["include"])
    # a seat named outright still counts, and so does a title after a comma
    cfg2 = hr.compile_from_content({"chapters": [{"title": "ROLE SPACE", "subjects": [
        {"handle": "Seat", "lines": ["Chief Product Officer, reporting to the CEO."]}]},
        {"title": "WHERE", "subjects": [{"handle": "Where", "lines": ["Remote US."]}]}]},
        "2026-12-08T00:00:00Z", "test")
    assert cfg2["families"] == ["chief product officer"]


def test_title_variants_of_a_requested_seat_count():
    # FND-40, Carlos 7 December: "Head of Product Design", "Director of
    # Design" and "Head of Brand Design" count as the seat "Head of Design".
    import hunt_runner as hr
    inc = hr.expand_role_family("head of design")
    for title in ("Head of Product Design", "Director of Design", "Design Director",
                  "Head of Brand Design", "Head, Design"):
        assert any(p in title.lower() for p in inc), title
    vp = hr.expand_role_family("vp design")
    assert any(p in "vp, product design" for p in vp)
    # a hand-written row stays authoritative (the founding creative seats)
    assert hr.expand_role_family("head of brand") == list(hr.ROLE_SYNONYMS["head of brand"])


def test_widened_market_reaches_a_us_brief():
    # FND-40: a Chicago / remote US Brief now meets US consumer, health and
    # media boards, not only Europe's.
    import market_sources as ms
    labels = [s.label for s in ms.REGISTRY]
    assert len(labels) == len(set(labels))
    slugs = [(s.ats, s.slug) for s in ms.REGISTRY]
    assert len(slugs) == len(set(slugs))
    us = {s.label for s in ms.REGISTRY if ms.regions_meet(s.regions, {"us", "remote"})}
    for name in ("Peloton", "The New York Times", "Glossier", "Oscar Health", "Sprout Social"):
        assert name in us


def test_candidate_years_read_as_words():
    """Live on 8 December the Candidate editor showed "{2021–}" and the note
    under it repeated "2021–present". Years are words; the note is the city."""
    import candidate_draft as cd
    assert cd._years("{2021–}") == "2021 to now"
    assert cd._years("{2018–22}") == "2018 to 2022"
    assert cd._years("2012") == "2012"
    assert cd._place("Berlin · 2022–present") == "Berlin"
    assert cd._place("2021–present") == ""
    assert "{2022" not in cd.draft_candidate_prompt("", [])


def test_candidate_education_and_recognition_are_grounded_or_absent():
    """Education and recognition are FOOUND-written lines like chapters: each
    must cite a confirmed statement, or it never reaches the page."""
    import json
    import candidate_draft as cd
    ok = "11111111-1111-1111-1111-111111111111"
    reply = json.dumps({
        "line": "This is the candidate I work for. Twenty years of brand work.",
        "chapters": [{"company": "Northwind", "years": "2022 to now", "at_rest": "Head of Design",
                      "narrative": "Built the team.", "meta": "Berlin", "grounds": [ok]}],
        "education": [
            {"years": "2010-2012", "degree": "MA Interaction Design", "school": "Konstfack, Stockholm", "grounds": [ok]},
            {"years": "2007", "degree": "Invented degree", "school": "Nowhere", "grounds": ["not-an-id"]},
            {"years": "", "degree": "", "school": "Empty", "grounds": [ok]},
        ],
        "recognition": [
            {"year": "2021", "title": "Gold, Nordic Product Awards, for Halden checkout", "grounds": [ok]},
            {"year": "2020", "title": "Award nobody gave", "grounds": []},
            {"year": "2019", "title": "See https://example.com/prize", "grounds": [ok]},
        ],
    })
    page, why = cd.parse_candidate_draft(reply, [ok])
    assert why == "" and page is not None
    assert page["education"] == [{"years": "2010 to 2012", "degree": "MA Interaction Design",
                                  "school": "Konstfack, Stockholm", "grounds": [ok]}]
    assert [r["title"] for r in page["recognition"]] == ["Gold, Nordic Product Awards, for Halden checkout"]
    # a reply without them leaves both empty, never absent
    bare, _ = cd.parse_candidate_draft(json.dumps({"line": "This is the candidate I work for. X.",
        "chapters": [{"company": "A", "years": "2020", "grounds": [ok]}]}), [ok])
    assert bare["education"] == [] and bare["recognition"] == []
    prompt = cd.draft_candidate_prompt("", [])
    assert "education:" in prompt and "recognition:" in prompt and "Never infer an award from praise" in prompt
    assert "\u2014" not in prompt and "\u2013" not in prompt


def test_candidate_draft_whole_document_and_ground_types():
    import json
    import candidate_draft as cd

    chapter = {"company": "Sample", "narrative": "Studied the } character.", "grounds": ["a", "a", "unknown"]}
    body = {"line": "A practitioner.", "chapters": [chapter]}
    valid = json.dumps(body)
    page, why = cd.parse_candidate_draft("Known details:\n" + valid, ["a"])
    assert why == "" and page["chapters"][0]["grounds"] == ["a"]
    assert page["chapters"][0]["narrative"] == chapter["narrative"]
    for text in (valid[:-1], valid + valid, '{"other":' + valid, '[' + valid + ']',
                 valid.replace('{"line":', '{"line":"ignored", "line":'), valid + '[]',
                 json.dumps(dict(body, chapters=1)), "{" * 2000):
        assert cd.parse_candidate_draft(text, ["a"])[0] is None
    for bad in ("a", {"a": True}, 1, True, ["missing"], [None], None):
        reply = json.dumps(dict(body, chapters=[dict(chapter, grounds=bad)]))
        assert cd.parse_candidate_draft(reply, ["a"])[0] is None
    for section in ("education", "recognition", "trusted_with"):
        for bad in ("text", 1, {}, True):
            reply = json.dumps({**body, section: bad})
            assert cd.parse_candidate_draft(reply, ["a"]) == (None, "malformed_sections")


def test_read_structured_job_and_keep_pay():
    import posting_review as pr
    import json
    ja = _ja()
    url = "https://example.org/jobs/123456"
    text = "You will lead the studio and set direction. " * 13
    data = {"@type": "JobPosting", "url": url + "-studio", "description": text,
            "baseSalary": {"currency": "USD", "value": 100000}}
    page = '<script type="application/ld+json">' + json.dumps({"@graph": [data]}) + '</script>'
    result = pr.structured(page, url, None, ja._readable)
    assert pr.substantive(result) and "100000" in result
    assert not pr.structured(page, url + "0", None, ja._readable)
    assert not pr.structured(page + page, url, None, ja._readable)
    assert not pr.substantive("Careers sign in search terms home " * 40)
    job = {"positionId": "123456", "description": text, "postingFooters": [
        {"localizations": {"en_US": [{"content": "Pay range and equity."}]}}]}
    state = {"loaderData": {"jobDetails": {"jobsData": job}}}
    assert "equity" in pr.structured("", url, state, ja._readable)
    assert not pr.structured("", url + "7", state, ja._readable)


def test_review_requires_evidence_and_keeps_exploration_separate():
    import posting_review as pr
    import json
    jd = "You will lead the studio and own the creative work."
    base = dict(work=3, scope=2, craft=3, direction=3, terms=2, conflict=False,
                why="The studio needs your hiring experience.", pause="Reporting line unclear.",
                evidence=1, question="Who signs off?")
    def grade(**kw):
        return pr.grade(json.dumps(dict(base, **kw)), jd)
    assert not grade(evidence="text that is not from this job")
    assert not grade(evidence=2) and not grade(evidence=True) and not grade(evidence=0)
    assert grade(evidence="1")[3]["passage"] == 1
    assert not grade(scope=True) and not grade(work=5) and not grade(question="vague")
    fit, why, pause, review = grade()
    assert fit == 59
    role = dict(fit=fit, review=review, ai_why=why)
    assert pr.exploring(role)
    assert not pr.exploring(dict(role, fit=60))
    assert not pr.exploring(dict(role, research={"status": "applied"}))
    assert grade(conflict=True)[0] < 50 and grade(work=1)[0] < 50
    assert grade(scope=3, question="")[0] >= 60
    assert not pr.exploring(dict(role, review=dict(review, question="")))

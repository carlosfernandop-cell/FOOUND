"""health_watch: a stopped service must never be silent. No network, no key,
no database, synthetic agents only. Runs under pytest and as a script.

A   assess: fresh editions are ok; a missed day is stale; no edition yet is
    stale once the agent is old enough; daily editions off checks failures only.
C   error text is reduced to closed codes; causes are named in a fixed order.
P   public output: agent numbers, counts and codes only, never addresses,
    ids or raw error text.
R   run: one email on a problem, none when healthy or on a dry run; a database
    that cannot be read is reported and emailed; missing mail settings still
    turn the run red; exit codes 0 ok, 1 alert, 2 unreadable.
F   fresh reads: the newest edition is an alert when more than a third of its
    fresh reads failed (at least 3), judged on production's own history;
    reasons reduce to the engine's closed enum; only counts are selected.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import health_watch as hw

NOW = datetime(2026, 12, 2, 13, 17, tzinfo=timezone.utc)
A1, A2 = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
SECRET_ERROR = "provider said sk-ant-SECRET for person@example.com"


def check(label, cond, detail=""):
    if not cond:
        raise AssertionError(f"{label} {detail}".strip())


def ago(hours):
    return (NOW - timedelta(hours=hours)).isoformat()


def agents(*rows):
    return [{"id": aid, "agent_no": n, "created_at": ago(created)} for aid, n, created in rows]


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


class FakeRequests:
    """Answers the three read paths from fixtures and records every URL."""

    def __init__(self, agent_rows, editions, failed, explode=False):
        self.agent_rows, self.editions, self.failed, self.explode = agent_rows, editions, failed, explode
        self.urls = []

    def get(self, url, headers=None, timeout=None):
        self.urls.append(url)
        if self.explode:
            raise ConnectionError("synthetic outage")
        path = url.split("/rest/v1/", 1)[1]
        if path.startswith("agents?"):
            return FakeResponse(self.agent_rows)
        if path.startswith("editions?"):
            aid = path.split("agent_id=eq.", 1)[1].split("&", 1)[0]
            made = self.editions.get(aid)
            if isinstance(made, dict):
                return FakeResponse([made])
            return FakeResponse([{"created_at": made}] if made else [])
        if path.startswith("jobs?"):
            return FakeResponse(self.failed)
        raise AssertionError(f"unexpected path {path}")

    def post(self, *a, **k):
        raise AssertionError("health_watch must never write")

    patch = delete = put = post


class FakeSmtp:
    sent = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def sendmail(self, frm, to, msg):
        FakeSmtp.sent.append((frm, to, msg))


MAIL_ENV = {"SUPABASE_URL": "https://example.invalid", "SUPABASE_SERVICE_KEY": "service-key",
            "GMAIL_USER": "sender@example.com", "GMAIL_APP_PASSWORD": "pw",
            "RECIPIENT_EMAIL": "operator@example.com", "FOOUND_DAILY_EDITIONS": "1",
            "GITHUB_RUN_ID": "42", "GITHUB_REPOSITORY": "owner/FOOUND"}


def _run(agent_rows, editions, failed, env=None, argv=(), explode=False):
    FakeSmtp.sent = []
    lines = []
    fake = FakeRequests(agent_rows, editions, failed, explode)
    code = hw.run(list(argv), env=dict(MAIL_ENV if env is None else env), now=NOW,
                  requests_module=fake, smtp_factory=FakeSmtp, out=lines.append)
    return code, lines, list(FakeSmtp.sent), fake


# A ---------------------------------------------------------------------------

def test_a_fresh_editions_are_ok():
    r = hw.assess(agents((A1, 1, 900), (A2, 2, 900)), {A1: ago(9), A2: ago(9.2)}, [], NOW)
    check("A ok", r.status == "ok", r)
    check("A hours", [a.hours_since_edition for a in r.agents] == [9.0, 9.2], r.agents)


def test_a_missed_day_is_stale_at_the_boundary():
    fresh = hw.assess(agents((A1, 1, 900)), {A1: ago(29.9)}, [], NOW)
    stale = hw.assess(agents((A1, 1, 900)), {A1: ago(30.1)}, [], NOW)
    check("A 29.9h ok", fresh.status == "ok")
    check("A 30.1h stale", stale.status == "alert" and stale.agents[0].stale)
    check("A silent cause when nothing failed", stale.causes == ["silent"], stale.causes)


def test_a_no_edition_yet_is_stale_only_once_old_enough():
    young = hw.assess(agents((A1, 1, 5)), {}, [], NOW)
    old = hw.assess(agents((A1, 1, 40)), {}, [], NOW)
    check("A new agent not alarmed", young.status == "ok", young)
    check("A old agent without edition alarmed", old.status == "alert" and old.agents[0].hours_since_edition is None)


def test_a_daily_off_checks_failures_only():
    quiet = hw.assess(agents((A1, 1, 900)), {A1: ago(500)}, [], NOW, daily_on=False)
    failing = hw.assess(agents((A1, 1, 900)), {A1: ago(500)}, [{"agent_id": A1, "error": "judgment_unavailable"}],
                        NOW, daily_on=False)
    check("A daily off, stale not alarmed", quiet.status == "ok", quiet)
    check("A daily off, failures still alarmed", failing.status == "alert" and not failing.agents[0].stale)


def test_a_an_outage_is_caught_on_day_one():
    failed = [{"agent_id": aid, "error": "judgment_unavailable"} for aid in (A1, A2) for _ in range(5)]
    r = hw.assess(agents((A1, 1, 900), (A2, 2, 900)), {A1: ago(33), A2: ago(33)}, failed, NOW)
    check("A both stale", all(a.stale for a in r.agents), r.agents)
    check("A failures counted", r.failed_total == 10 and r.agents[0].failed == {"judgment_unavailable": 5})
    check("A cause named", r.causes == ["judgment_unavailable"], r.causes)


# C ---------------------------------------------------------------------------

def test_c_error_text_reduces_to_closed_codes():
    check("C judgment", hw.error_code("judgment_unavailable") == "judgment_unavailable")
    check("C authority", hw.error_code("authority_changed:paused") == "authority_changed")
    for raw in (SECRET_ERROR, None, 7, "", "judgment_unavailable extra"):
        check(f"C other {raw!r}", hw.error_code(raw) == "other")


def test_c_causes_follow_a_fixed_order():
    failed = [{"agent_id": A2, "error": "x"}, {"agent_id": A1, "error": "judgment_unavailable"},
              {"agent_id": A1, "error": "authority_changed:no_version"}]
    r = hw.assess(agents((A1, 1, 900), (A2, 2, 900)), {A1: ago(3), A2: ago(3)}, failed, NOW)
    check("C order", r.causes == ["judgment_unavailable", "authority_changed", "other"], r.causes)


# P ---------------------------------------------------------------------------

def test_p_public_output_and_email_never_carry_private_text():
    failed = [{"agent_id": A1, "error": SECRET_ERROR}]
    code, lines, sent, _ = _run(agents((A1, 1, 900)), {A1: ago(40)}, failed)
    text = "\n".join(lines)
    _, _, msg = sent[0]
    body = msg.split("\n\n", 1)[1]
    for leak in ("@", "sk-ant", "SECRET", A1, "person"):
        check(f"P no {leak!r} in log", leak not in text, text)
        check(f"P no {leak!r} in body", leak not in body, body)
    check("P log names the agent number", "agent=1 " in text, text)


# R ---------------------------------------------------------------------------

def test_r_healthy_sends_nothing_and_exits_zero():
    code, lines, sent, fake = _run(agents((A1, 1, 900)), {A1: ago(9)}, [])
    check("R exit 0", code == 0, code)
    check("R no email", sent == [], sent)
    check("R read only, three kinds of read", {u.split("/rest/v1/")[1].split("?")[0] for u in fake.urls}
          == {"agents", "editions", "jobs"}, fake.urls)


def test_r_problem_sends_one_email_and_exits_one():
    failed = [{"agent_id": A1, "error": "judgment_unavailable"}] * 5
    code, lines, sent, _ = _run(agents((A1, 1, 900)), {A1: ago(33)}, failed)
    check("R exit 1", code == 1, code)
    check("R one email", len(sent) == 1, sent)
    frm, to, msg = sent[0]
    check("R to operator", to == "operator@example.com", to)
    check("R subject", "1 of 1 agents without an edition" in msg, msg)
    check("R cause", "Anthropic Console billing" in msg, msg)
    check("R run link", "https://github.com/owner/FOOUND/actions/runs/42" in msg, msg)
    check("R log", "alert email sent" in lines, lines)


def test_r_alert_address_override():
    env = dict(MAIL_ENV, FOOUND_ALERT_EMAIL="alerts@example.com")
    _, _, sent, _ = _run(agents((A1, 1, 900)), {A1: ago(33)}, [], env=env)
    check("R override", sent[0][1] == "alerts@example.com", sent)


def test_r_dry_run_never_emails():
    code, lines, sent, _ = _run(agents((A1, 1, 900)), {A1: ago(33)}, [], argv=["--dry-run"])
    check("R dry exit 1", code == 1)
    check("R dry no email", sent == [] and "alert email skipped: dry run" in lines, lines)


def test_r_unreadable_database_is_a_problem():
    code, lines, sent, _ = _run(agents((A1, 1, 900)), {}, [], explode=True)
    check("R exit 2", code == 2, code)
    check("R reason class only", lines[0] == "health status=unreadable reason=ConnectionError", lines)
    check("R emailed", len(sent) == 1 and "could not read the database" in sent[0][2], sent)


def test_r_missing_configuration_still_turns_red():
    env = {k: v for k, v in MAIL_ENV.items() if not k.startswith(("GMAIL", "RECIPIENT"))}
    code, lines, sent, _ = _run(agents((A1, 1, 900)), {A1: ago(33)}, [], env=env)
    check("R red without mail", code == 1 and sent == [] and "alert email not_configured" in lines, lines)
    no_db = {k: v for k, v in MAIL_ENV.items() if not k.startswith("SUPABASE")}
    code, lines, sent, _ = _run([], {}, [], env=no_db)
    check("R missing database settings is unreadable", code == 2 and len(sent) == 1, (code, lines))


def test_r_mail_failure_is_reported_not_raised():
    class Broken(FakeSmtp):
        def login(self, user, password):
            raise OSError("synthetic smtp refusal")

    lines = []
    code = hw.run([], env=dict(MAIL_ENV), now=NOW,
                  requests_module=FakeRequests(agents((A1, 1, 900)), {A1: ago(33)}, []),
                  smtp_factory=Broken, out=lines.append)
    check("R still red", code == 1, code)
    check("R failure named by class", "alert email failed reason=OSError" in lines, lines)


# F ---------------------------------------------------------------------------

def _reads(attempted, failed, reasons=None, hours=9):
    return {"created_at": ago(hours), "attempted": attempted, "failed": failed,
            "reasons": reasons}


def test_f_production_history_decides_the_line():
    # (attempted, failed) from production editions; True where an alert is due.
    rows = [((11, 11), True),    # 8 to 21 September: every read failed
            ((13, 5), True),     # 7 September, agent 2, the day before
            ((11, 6), True),     # 2 December, agent 1
            ((24, 8), False),    # 1 December, agent 1: exactly a third
            ((24, 7), False),    # 7 September, agent 1
            ((9, 1), False), ((4, 0), False),
            ((3, 2), False)]     # two of three is a share, not yet a pattern
    for (tried, lost), want in rows:
        r = hw.assess(agents((A1, 1, 900)), {A1: ago(9)}, [], NOW,
                      latest_reads={A1: _reads(tried, lost)})
        a = r.agents[0]
        check(f"F {lost}/{tried}", a.reads_failing is want and (r.status == "alert") is want, (a, r.status))
        check(f"F {lost}/{tried} cause", ("reads_failing" in r.causes) is want, r.causes)
    r = hw.assess(agents((A1, 1, 900)), {A1: ago(9)}, [], NOW, latest_reads={A1: _reads(0, 0)})
    check("F no reads is no claim", r.agents[0].reads is None and r.status == "ok", r.agents)


def test_f_a_stale_edition_is_not_judged_twice():
    r = hw.assess(agents((A1, 1, 900)), {A1: ago(40)}, [], NOW,
                  latest_reads={A1: _reads(11, 11, hours=40)})
    check("F stale wins", r.agents[0].stale and r.agents[0].reads is None and r.causes == ["silent"], r)


def test_f_daily_off_still_judges_a_recent_edition():
    r = hw.assess(agents((A1, 1, 900)), {A1: ago(9)}, [], NOW, daily_on=False,
                  latest_reads={A1: _reads(11, 6)})
    check("F daily off", r.status == "alert" and r.causes == ["reads_failing"], r)


def test_f_reasons_are_closed_and_counts_only():
    raw = {"unusable_reply": 6, SECRET_ERROR: 1, "no_json": "2", "truncated": True, "timeout": -3}
    check("F enum", hw.read_reasons(raw) == {"no_json": 2, "other": 1, "unusable_reply": 6},
          hw.read_reasons(raw))
    check("F not a dict", hw.read_reasons("unusable_reply") == {} and hw.read_reasons(None) == {})
    import hunt_runner
    check("F every engine reason is known here", set(hunt_runner.FIT_FAILURE_REASONS) <= set(hw.READ_REASONS),
          set(hunt_runner.FIT_FAILURE_REASONS) - set(hw.READ_REASONS))
    check("F engine enum mirrored", set(hw.READ_REASONS) == {
        "http_4xx", "http_429", "http_5xx", "timeout", "truncated", "no_json",
        "invalid_json", "incomplete", "unusable_reply", "error", "unreported"})


def test_f_run_alerts_once_with_named_reasons_and_nothing_private():
    eds = {A1: _reads(11, 6, {"unusable_reply": 6, SECRET_ERROR: 1}), A2: _reads(4, 0, {})}
    code, lines, sent, fake = _run(agents((A1, 1, 900), (A2, 2, 900)), eds, [])
    check("F exit 1", code == 1, code)
    check("F one email", len(sent) == 1, sent)
    msg = sent[0][2]
    check("F subject", "FOOUND health: 6 of 11 fresh reads failed in the newest editions" in msg, msg)
    check("F body names counts and reasons", "6 of 11 fresh reads failed in its newest edition (1 other, 6 unusable_reply)" in msg, msg)
    check("F cause", "never judged" in msg, msg)
    text = "\n".join(lines)
    check("F log line", "agent=1 hours_since_edition=9.0 failed_24h=0 stale=no reads_failed=6/11 "
          "read_reasons=other:1,unusable_reply:6" in text, text)
    check("F summary", "reads_failing=1" in lines[0], lines[0])
    body = msg.split("\n\n", 1)[1]
    for leak in ("@", "sk-ant", "SECRET", A1, A2, "person"):
        check(f"F no {leak!r}", leak not in text and leak not in body)
    eds_urls = [u for u in fake.urls if "/rest/v1/editions?" in u]
    check("F selects counts and enum keys only", eds_urls and all(
        "select=created_at,attempted:payload->counts->model_reads_attempted,"
        "failed:payload->counts->model_reads_failed,reasons:payload->read_quality->failed&" in u
        for u in eds_urls), eds_urls)


def test_f_older_payloads_without_counts_stay_ok():
    code, lines, sent, _ = _run(agents((A1, 1, 900)), {A1: {"created_at": ago(9)}}, [])
    check("F older payload ok", code == 0 and sent == [] and "reads_failed=none" in lines[1], lines)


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
    print(f"GATE: {'FAIL' if failed else 'PASS'} — {len(tests) - failed}/{len(tests)} health watch tests.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

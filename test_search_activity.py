"""Only synthetic accounts, times, and service replies."""
from datetime import datetime
from unittest.mock import patch

import pytest
import hunt_runner as hr
from test_open_intelligence_gates import ready_db


@pytest.mark.parametrize("instant,current,following", [
    ("2026-03-28T23:08:00+00:00", 4, 3),
    ("2026-10-24T23:08:00+00:00", 3, 4),
    ("2026-12-14T18:01:00-06:00", 4, 4),
])
def test_clock_uses_edition_day_and_local_gate(instant, current, following):
    now = datetime.fromisoformat(instant)
    clock = hr.search_clock(now, True)
    start, tomorrow = map(datetime.fromisoformat, [clock["p_opens_at"], clock["p_following_at"]])
    assert start.hour == current and tomorrow.hour == following
    assert hr.edition_hour_reached(start) and hr.edition_hour_reached(tomorrow)
    assert start.date() == datetime.fromisoformat(clock["p_checked_at"]).date()


@pytest.mark.parametrize("enabled", [True, False])
def test_receipt_makes_no_hunt_or_account_write(monkeypatch, enabled):
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY"):
        monkeypatch.setenv(k, "local-only")
    monkeypatch.setenv("FOOUND_DAILY_EDITIONS", "1" if enabled else "0")
    with patch.object(hr.RestDb, "_post") as write:
        assert hr.main(["--record-search-clock"]) == 0
        assert write.call_count == 1
        endpoint, params = write.call_args.args
        assert endpoint == "rpc/record_search_clock"
        assert params["p_enabled"] is enabled and len(params)==4
        write.side_effect = RuntimeError("synthetic")
        assert hr.main(["--record-search-clock"]) == 1


def test_pause_after_enqueue_stops_before_collection():
    db, aid, _ = ready_db()
    db.agent_state[aid] = "paused"
    job = db.add_job(aid, "first_edition")
    runner = hr.Runner(db=db)
    with patch.object(runner, "_hunt") as hunt:
        report = runner._run_one(db.jobs[job])
        assert report.action == "noop" and report.detail["reason"] == "search_inactive"
        assert db.jobs[job]["status"] == "done"
        hunt.assert_not_called()


def test_unknown_account_never_authorizes_work():
    db = hr.RestDb("local-only", "local-only")
    with patch.object(db, "_get") as read:
        for rows in [[], [{"id":"other","state":"at_work"}]]:
            read.return_value = rows
            with pytest.raises(hr.HuntError):
                db.search_enabled("mine")
        read.return_value = [{"id":"mine","state":"paused"}]
        assert not db.search_enabled("mine")
        read.return_value[0]["state"] = "at_work"
        assert db.search_enabled("mine")


@pytest.mark.parametrize("state,approved,prior,expected", [
    ("at_work", True, "not_ready", 1),
    ("at_work", True, "ready", 0),
    ("paused", True, "not_ready", 0),
    ("at_work", False, "not_ready", 0),
])
def test_recheck_respects_prior_consent_and_duplicate_guard(state, approved, prior, expected):
    db, aid, bid = ready_db()
    db.agent_state[aid] = state
    db.briefs[bid].update(readiness=prior, confirmed_at="2026-12-01T10:00:00Z" if approved else None)
    runner = hr.Runner(db=db)
    with patch.object(runner, "_with_person", return_value=({}, "ready")):
        for _ in range(2):
            job = db.add_job(aid, "refresh_readiness")
            assert runner._run_one(db.jobs[job]).action == "refreshed"
    assert len([j for j in db.jobs.values() if j["type"] == "first_edition"]) == expected


def test_abandoned_job_holds_today_but_never_blocks_tomorrow():
    db, aid, _ = ready_db()
    now = datetime.fromisoformat("2026-12-14T10:00:00+00:00")
    job = db.add_job(aid, "first_edition", status="running", requested_at=now.isoformat(),
                     payload={"brief_version":1, "edition_date":"2026-12-14",
                              "attempt":1, "engine":hr.current_engine_sha()})
    today = hr.Runner(db=db, today=now.date())
    assert today.enqueue_daily(now)["already_queued"] == 1
    db.jobs[job].update(status="failed", error="search_interrupted",
                        completed_at="2026-12-14T12:01:00+00:00")
    assert today.enqueue_daily(now)["failed_on_basis"] == 1
    tomorrow = now.replace(day=15)
    runner = hr.Runner(db=db, today=tomorrow.date())
    assert runner.enqueue_daily(tomorrow)["queued"] == 1
    assert runner.enqueue_daily(tomorrow)["queued"] == 0


def test_late_worker_cannot_overwrite_recovery(monkeypatch):
    db = hr.RestDb("local-only", "local-only")
    with patch.object(db, "_patch") as write:
        db.complete("example")
        db.fail("example", "edition_persist_failed")
        assert write.call_count == 2
        assert all(call.args[0] == "jobs?id=eq.example&status=eq.running" for call in write.call_args_list)
    monkeypatch.setenv("SUPABASE_URL", "local-only")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "local-only")
    with patch.object(hr.RestDb, "_post", return_value=1) as recover:
        assert hr.main(["--recover-searches"]) == 0
        recover.assert_called_once_with("rpc/recover_searches", {})

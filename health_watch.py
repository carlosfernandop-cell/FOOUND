"""FOOUND health watch: say so when the service stops working.

A long outage once went unnoticed because nothing reported it: every
hunt failed, several times a day, and no one was told. This check exists
so that a stopped service is never silent again.

Once a day it reads, with the service key and read only:
  * every agent whose state is at_work, and when its newest edition was made;
  * failed first_edition jobs in the last 24 hours, by error code.

It reports a problem when a working agent has had no edition for
STALE_HOURS (only while daily editions are switched on), when hunts are
failing, or when the database cannot be read. On a problem it emails the
operator once and exits non-zero, so the workflow run also turns red.

Public safe: this repository's Actions logs are public. Output names agent
numbers, counts and closed error codes only. No email address, user id,
role, company, prompt or raw error text is ever printed or sent.

  python health_watch.py            read, report, email on a problem
  python health_watch.py --dry-run  read and report, never email
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

STALE_HOURS = 30          # daily hunts run near 04:00 UTC; 30h means a day was missed
FAILURE_WINDOW_HOURS = 24
ERROR_CODES = ("judgment_unavailable", "authority_changed", "other")

CAUSES = {
    "judgment_unavailable": (
        "Every model call in those hunts failed. The usual causes are exhausted "
        "Anthropic API credit, an invalid key or a provider outage. Check the "
        "Anthropic Console billing page first."
    ),
    "authority_changed": (
        "The Brief or the agent's state changed while the hunt ran (paused, "
        "superseded or unconfirmed). Usually expected; check if it repeats."
    ),
    "other": "A hunt failed for another reason. Read the heartbeat run logs.",
    "silent": (
        "No hunt is failing, yet no edition was written. The engine may not be "
        "running: check that the heartbeat workflow is still beating and that "
        "daily editions are switched on."
    ),
    "unreadable": (
        "The health check could not read the database. Supabase may be down, or "
        "the service key or URL may have changed."
    ),
}


def error_code(raw) -> str:
    """A job's error text, reduced to a closed code. The text itself is dropped."""
    text = raw if isinstance(raw, str) else ""
    if text.strip() == "judgment_unavailable":
        return "judgment_unavailable"
    if text.startswith("authority_changed"):
        return "authority_changed"
    return "other"


def _parse(ts):
    if not isinstance(ts, str) or not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@dataclass
class AgentHealth:
    agent_no: int
    hours_since_edition: float | None   # None: no edition yet
    failed: dict = field(default_factory=dict)
    stale: bool = False


@dataclass
class Report:
    status: str                          # ok | alert | unreadable
    agents: list = field(default_factory=list)
    daily_on: bool = True
    causes: list = field(default_factory=list)

    @property
    def failed_total(self) -> int:
        return sum(sum(a.failed.values()) for a in self.agents)


def assess(agents, latest_edition, failed_jobs, now, *, daily_on=True,
           stale_hours=STALE_HOURS) -> Report:
    """Pure judgment. agents: [{id, agent_no, created_at}] at_work only.
    latest_edition: {agent_id: created_at}. failed_jobs: [{agent_id, error}]
    within the failure window. No I/O."""
    by_agent: dict = {}
    for job in failed_jobs:
        code = error_code(job.get("error"))
        counts = by_agent.setdefault(job.get("agent_id"), {})
        counts[code] = counts.get(code, 0) + 1

    out, causes = [], []
    for agent in sorted(agents, key=lambda a: a.get("agent_no") or 0):
        made = _parse(latest_edition.get(agent.get("id")))
        since = (now - made).total_seconds() / 3600 if made else None
        failed = dict(sorted(by_agent.get(agent.get("id"), {}).items()))
        stale = False
        if daily_on:
            if since is not None:
                stale = since > stale_hours
            else:
                born = _parse(agent.get("created_at"))
                stale = born is not None and (now - born).total_seconds() / 3600 > stale_hours
        out.append(AgentHealth(int(agent.get("agent_no") or 0),
                               round(since, 1) if since is not None else None, failed, stale))
        for code in failed:
            if code not in causes:
                causes.append(code)
        if stale and not failed and "silent" not in causes:
            causes.append("silent")

    problem = any(a.stale or a.failed for a in out)
    return Report("alert" if problem else "ok", out, daily_on,
                  [c for c in ERROR_CODES + ("silent",) if c in causes])


def public_lines(report: Report) -> list[str]:
    """Numbers, agent numbers and closed codes only."""
    errs = {}
    for a in report.agents:
        for code, n in a.failed.items():
            errs[code] = errs.get(code, 0) + n
    errors = ",".join(f"{k}:{v}" for k, v in sorted(errs.items())) or "none"
    lines = [f"health status={report.status} agents={len(report.agents)} "
             f"stale={sum(a.stale for a in report.agents)} failed_24h={report.failed_total} "
             f"errors={errors} daily_editions={'on' if report.daily_on else 'off'}"]
    for a in report.agents:
        since = "none" if a.hours_since_edition is None else f"{a.hours_since_edition:.1f}"
        lines.append(f"agent={a.agent_no} hours_since_edition={since} "
                     f"failed_24h={sum(a.failed.values())} stale={'yes' if a.stale else 'no'}")
    return lines


def message(report: Report, run_url: str = "") -> tuple[str, str]:
    """Subject and plain text body for the operator."""
    if report.status == "unreadable":
        subject = "FOOUND health: the check could not read the database"
        body = [CAUSES["unreadable"]]
    else:
        stale = [a for a in report.agents if a.stale]
        subject = (f"FOOUND health: {len(stale)} of {len(report.agents)} agents without an edition"
                   if stale else f"FOOUND health: {report.failed_total} failed hunts in 24 hours")
        body = []
        for a in report.agents:
            if a.hours_since_edition is None:
                when = "has no edition yet"
            else:
                when = f"last edition {a.hours_since_edition:.0f} hours ago"
            fails = ", ".join(f"{n} {code}" for code, n in a.failed.items()) or "no failed hunts"
            body.append(f"Agent {a.agent_no}: {when}; {fails} in the last 24 hours.")
        body.append("")
        body += [CAUSES[c] for c in report.causes]
    if run_url:
        body += ["", f"Run: {run_url}"]
    body += ["", "Sent by health_watch.py once a day while a problem lasts."]
    return subject, "\n".join(body)


# I/O ------------------------------------------------------------------------

def read_state(base: str, key: str, now: datetime, requests_module=None):
    """Read only. Returns (agents, latest_edition, failed_jobs)."""
    requests = requests_module
    if requests is None:
        import requests  # noqa: F811
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    root = base.rstrip("/") + "/rest/v1/"

    def get(path):
        r = requests.get(root + path, headers=headers, timeout=30)
        r.raise_for_status()
        return r.json()

    agents = get("agents?state=eq.at_work&select=id,agent_no,created_at&order=agent_no.asc")
    latest = {}
    for a in agents:
        rows = get(f"editions?agent_id=eq.{a['id']}&select=created_at"
                   f"&order=created_at.desc&limit=1")
        if rows:
            latest[a["id"]] = rows[0].get("created_at")
    since = (now - timedelta(hours=FAILURE_WINDOW_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    failed = get(f"jobs?type=eq.first_edition&status=eq.failed"
                 f"&requested_at=gte.{since}&select=agent_id,error")
    return agents, latest, failed


def send_mail(subject: str, body: str, env=None, smtp_factory=None) -> str:
    """Email the operator. Returns 'sent' or 'not_configured'. Never logs the address."""
    env = os.environ if env is None else env
    user = env.get("GMAIL_USER", "")
    password = env.get("GMAIL_APP_PASSWORD", "")
    to = env.get("FOOUND_ALERT_EMAIL") or env.get("RECIPIENT_EMAIL", "")
    if not (user and password and to):
        return "not_configured"
    from email.mime.text import MIMEText
    msg = MIMEText(body, "plain")
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    if smtp_factory is None:
        import smtplib
        smtp_factory = lambda: smtplib.SMTP("smtp.gmail.com", 587, timeout=30)  # noqa: E731
    with smtp_factory() as s:
        s.starttls()
        s.login(user, password)
        s.sendmail(user, to, msg.as_string())
    return "sent"


def run(argv, env=None, now=None, requests_module=None, smtp_factory=None, out=print) -> int:
    env = os.environ if env is None else env
    now = now or datetime.now(timezone.utc)
    dry = "--dry-run" in argv
    daily_on = env.get("FOOUND_DAILY_EDITIONS", "1") == "1"
    run_url = ""
    if env.get("GITHUB_RUN_ID"):
        run_url = (f"{env.get('GITHUB_SERVER_URL', 'https://github.com')}/"
                   f"{env.get('GITHUB_REPOSITORY', '')}/actions/runs/{env['GITHUB_RUN_ID']}")
    try:
        agents, latest, failed = read_state(env["SUPABASE_URL"], env["SUPABASE_SERVICE_KEY"],
                                            now, requests_module)
        report = assess(agents, latest, failed, now, daily_on=daily_on)
    except Exception as e:  # noqa: BLE001  any failure to read is itself a problem
        out(f"health status=unreadable reason={type(e).__name__}")
        report = Report("unreadable", causes=["unreadable"])
    else:
        for line in public_lines(report):
            out(line)
    if report.status == "ok":
        return 0
    if dry:
        out("alert email skipped: dry run")
    else:
        subject, body = message(report, run_url)
        try:
            out(f"alert email {send_mail(subject, body, env, smtp_factory)}")
        except Exception as e:  # noqa: BLE001
            out(f"alert email failed reason={type(e).__name__}")
    return 2 if report.status == "unreadable" else 1


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))

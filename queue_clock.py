"""Wake the existing heartbeat early for queued work, without reading a payload.

The clock already holds an idle runner until the quarter hour. This replaces
that sleep, outside the worker lock. The regular handoff is the hard deadline.
"""
import http.client
import json
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit


def pending():
    """A single indexed read. No IDs, prompts, response text or writes."""
    url = urlsplit(os.environ["SUPABASE_URL"])
    key = os.environ["SUPABASE_SERVICE_KEY"]
    if not key or url.scheme != "https" or not (url.hostname or "").endswith(".supabase.co"):
        raise ValueError("Missing queue configuration")
    connection = http.client.HTTPSConnection(url.hostname, timeout=4)
    try:
        # A deferred upload may deliberately remain queued. It must not
        # dispatch a new run indefinitely. The normal sweep reads all ages.
        now = datetime.now(timezone.utc)
        stamp = "%Y-%m-%dT%H:%M:%SZ"
        since = (now - timedelta(minutes=2)).strftime(stamp)
        until = (now + timedelta(seconds=5)).strftime(stamp)
        path = ("/rest/v1/jobs?status=eq.queued&select=status&limit=1"
                f"&requested_at=gte.{since}&requested_at=lte.{until}")
        connection.request("GET", path,
                           headers={"apikey": key, "Authorization": "Bearer " + key})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("Queue status unavailable")
        rows = json.loads(response.read(256))
        if rows == []:
            return False
        if rows != [{"status": "queued"}]:
            raise ValueError("Invalid queue status")
        return True
    finally:
        connection.close()


def wait_until(deadline, read=pending, now=time.monotonic, sleep=time.sleep):
    failures = 0
    while deadline - now() > 5:
        try:
            if read():
                return "queue"
            failures = 0
        except Exception:
            # Fail back to the clock without printing HTTP errors or secrets.
            failures += 1
            if failures == 1:
                print("::warning::Queue check unavailable. Keeping the scheduled handoff.")
            if failures == 3:
                break
        sleep(max(0, min(12 * (1 + failures), deadline - now())))
    sleep(max(0, deadline - now()))
    return "clock"


if __name__ == "__main__":
    end = time.monotonic() + (900 - time.time() % 900)
    reason = wait_until(end)
    print("Handoff:", reason)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        print("reason=" + reason, file=out)

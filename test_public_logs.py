"""Public Actions logs never carry an email address. Static, offline.

This repository is public, so anything a workflow prints is readable by
anyone. A recipient address was once printed after each email. This guard
fails if any engine module prints or logs a mail address variable again.
Runs under pytest and as a script.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ADDRESS_NAMES = ("RECIPIENT", "GMAIL_USER", "FOOUND_ALERT_EMAIL", "RECIPIENT_EMAIL", "recipient_email")
CALL = re.compile(r"\b(print|log(?:ger|ging)?\.(?:debug|info|warning|error|exception)|_log)\s*\(")


def offending_lines(text: str) -> list[str]:
    bad = []
    for line in text.splitlines():
        if not CALL.search(line):
            continue
        if any(re.search(r"\{[^}]*\b" + name + r"\b", line) or re.search(r"[(,+]\s*" + name + r"\b", line)
               for name in ADDRESS_NAMES):
            bad.append(line.strip())
    return bad


def test_no_module_prints_a_mail_address():
    found = {}
    for path in sorted(ROOT.glob("*.py")):
        if path.name.startswith("test_"):
            continue
        bad = offending_lines(path.read_text(encoding="utf-8"))
        if bad:
            found[path.name] = bad
    assert not found, f"address printed to public logs: {found}"


def test_the_guard_catches_the_old_line():
    assert offending_lines('    print(f"Email sent to {RECIPIENT}")')
    assert offending_lines("    print('to', RECIPIENT)")
    assert not offending_lines('    print("Email sent")')
    assert not offending_lines('    msg["To"] = RECIPIENT')


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn()
        except AssertionError as e:
            failed += 1
            print(f"FAIL {fn.__name__}: {e}")
    print(f"GATE: {'FAIL' if failed else 'PASS'} — {len(tests) - failed}/{len(tests)} public log tests.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

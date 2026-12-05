# Root cause: jasonrr/forge#291

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: the gateway test that fails by chance (#291)

**The code has a real race. Fix the code for the scan test. The restart test has a separate fault, and there the test is wrong.**

`repro.sh` makes all of these failures happen every time.

## 1. The scan test: the code is wrong

Test: `test_a_scan_retires_an_open_retry_whose_send_arrived_late_and_presents_nothing`

Two scans at the same time can send the same request twice. The fault is in `handle()` in `engine/muster/gateway.py`.
`S.presenting` is the list of requests that a scan is busy with. It must stop the second scan. It has two gaps.

**Gap A: the hold is dropped too soon.**
- Line 208 checks `S.presenting`.
- Lines 211-215 hold the request during `reconcile` only, then let it go.
- Line 242 then waits for `obsolete()` (a read of GitHub) with no hold.
- Line 244 takes the hold again, but does not check whether the other scan has it.
- So the other scan gets past line 208 during that wait. Both scans send.

**Gap B: the scan uses an old copy.**
- `scan()` reads all requests once, at the start.
- A scan can be slow on the first request. The other scan then sends the second request and finishes with it.
- The slow scan still has the old copy, which says "not shown yet". The check before the send (after line 244) reads only
  the status. The status is still `open`. So it sends again.

**Evidence**
- I logged each step of both scans, with 24 test runs at a time. The test failed in 45 of 200 runs.
- In 44 of the 45

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/sh
# Run from the worktree root. Makes the chance failures of issue #291 happen every time, by making one step slow.
# It changes no file in the worktree. Exit 0: all three cases pass (fixed). Exit 1: at least one fails.
#   obsolete     the GitHub read is slow: both scans pass the `presenting` guard (gateway.py)
#   reconcile    the first request is slow: a scan acts on an old copy of the second request (gateway.py)
#   answer_part  the thread returns late: the restart test checks `called` too early (test_gateway.py)
set -u
ENGINE="${ENGINE:-$PWD/engine}"   # ENGINE=<other copy> tries a fix elsewhere
PY="${PY:-$PWD/engine/.venv/bin/python}"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/repro.XXXXXX") || exit 2
trap 'rm -rf "$TMP"' EXIT
# printf, not a here document: the sandbox refuses the temp file that /bin/sh makes for one.
printf '%s\n' '
import os, time
import pytest

@pytest.fixture(autouse=True)
def slow_step(hermes, monkeypatch):  # after the hermes fixture of test_gateway, which replaces decisions.obsolete
    from muster import decisions
    name = os.environ["SLOW"]
    real = getattr(decisions, name)
    def slow(*a, **k):
        if name == "reconcile":  # only the retry whose first send arrived (it is marked as shown)
            if a[0].get("presented"):
                time.sleep(1)
            return real(*a, **k)
        out = real(*a, **k)
        time.sleep(1 if name == "obsolete" else 0.3)
        return out
    monkeypatch.setattr(decisions, name, slow)
' > "$TMP/slow_step.py" || exit 2
cd "$ENGINE" || exit 2
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP"
bad=0
try() {
  echo "=== slow step: $1"
  SLOW=$1 "$PY" -m pytest -q --tb=short -p no:cacheprovider -p slow_step --basetemp="$TMP/t" "tests/test_gateway.py::$2" || bad=1
}
SCAN=test_a_scan_retires_an_open_retry_whose_send_arrived_late_and_presents_nothing
try obsolete "$SCAN"
try reconcile "$SCAN"
try answer_part test_a_telegram_restart_presents_only_the_unanswered_questions_and_keeps_the_answers
exit $bad
~~~~

## Deviations

- T1 commit 4e74722 — deviation: none — parked: none
- T2 commit 5e7c22b — deviation: none — parked: none

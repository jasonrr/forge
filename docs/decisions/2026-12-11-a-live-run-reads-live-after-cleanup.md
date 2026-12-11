# Root cause: A released run reads live after cleanup

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: cleanup's old "merged" line wins over the stored state

**The fix is one condition on one line: `engine/muster/progress.py:257`.**

## The cause

`progress.state()` writes both the `text` and the `state` key. It tests rules in order. The first match wins.

1. Line 255: the release words ("Live · ..."). This rule is skipped when the run has a run state (`not covered`).
2. Line 257: cleanup recorded that the work is resolved. It returns the key `finished` and the text "merged · activation not verified".
3. Line 265: the run has a run state, so `told()` picks the words from that state. For `live` it gives the live text.

Rule 2 comes before rule 3, and it does not look at the run state. So a `live` run with cleanup's record never gets to rule 3.

`engine/muster/status.py` is not at fault. It reads `run_state`, `actor` and `why` from the stored state (lines 93-99). It takes `text` and `state` from `progress.state()` (line 106). That is why one row disagrees with itself.

## The missing worktree is not the trigger

The trigger is the file `runs/<card>/activity/resolved`. `cleanup.resolve` writes it (`engine/muster/cleanup.py:1092`) once the release is settled (the check is at line 1086). In the repro the worktree is gone in both readings. Only that file changes:

    before: state=live     run_state=live release=live  ✅ Live · PR #521 on production · checked 17:19
    after:  state=finished run_state=live release=live  ✅ PR #521 merged · activation not verified at me

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the worktree root. Exit 1: the bug is there. Exit 0: it is fixed. Exit 2: the script could not test it.
# It copies the worktree's engine/ to a temporary folder and tests that copy, so it changes nothing in the worktree
# (pytest cannot collect a test outside engine/ here: it would list folders the sandbox hides). It uses the real code: status.snapshot (what `muster status --json` prints).
set -euo pipefail
root="$(pwd)"
[ -f "$root/engine/muster/progress.py" ] || { echo "repro: run this from the worktree root" >&2; exit 2; }
py="${REPRO_PYTHON:-$root/engine/.venv/bin/python}"
"$py" -c 'import pytest' 2>/dev/null || { echo "repro: no pytest in $py; set REPRO_PYTHON" >&2; exit 2; }
tmp="$(mktemp -d "${TMPDIR:-/tmp}/repro.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/engine"
tar -C "$root/engine" -cf - --exclude .venv --exclude __pycache__ . | tar -C "$tmp/engine" -xf -
cat > "$tmp/engine/tests/test_repro.py" <<'PY'
import time

from muster import config, core, decisions, progress, release, states, status
from tests import steps
from tests.test_status import adhoc_run, card, home  # noqa: F401

CID, REPO = "t_a5c7aca2", "jasonrr/forge"
URL = f"https://github.com/{REPO}/pull/521"


def test_a_live_run_reads_live_before_and_after_cleanup(home, tmp_path):  # noqa: F811
    config.settings.update(repos=[f"{REPO}=/c/forge"], deploy_branch=[f"{REPO}=production"])
    card(CID, "done")
    adhoc_run(CID, pipeline=True, role="coder", launched=True, worktree=str(tmp_path / "gone"),
              state={"name": "live", "since": time.time(), "count": 1, "next": None})
    steps.save(CID, {"step": "finished", "pr": URL, "tasks": []})
    progress.touch(CID, "launched", "{}")
    progress.touch(CID, "review", URL)
    progress.touch(CID, "activation", "steps t_act1")
    req = decisions.create("build", CID, run={"repo": REPO, "branch": "b", "base": "main"}, pr=URL, head="a" * 40)
    decisions.transition(req["id"], ("open",), "done", outcome="✅ Merged\nMerged into main.")
    rec = release.load(REPO)
    rec.update(branch="production", base="main",
               deploy={"state": "live", "sha": "c9", "cards": [CID], "branch": "production"},
               changes=[{"card": CID, "number": 521, "sha": "c9", "state": "live", "title": "t", "request": None,
                         "decision": None, "merged_at": "2026-12-11T21:00:00Z", "live_at": time.time()}])
    core.save_json(release.path(REPO), rec)

    def row():
        return next(r for r in status.snapshot()["runs"] if r["card"] == CID)

    before = row()
    assert not release.owns(CID)  # the release is settled, so cleanup.resolve goes on to write its record
    progress.mark_resolved(CID, time.time())  # the one thing cleanup.resolve writes for a run with no topic
    after = row()
    for when, r in (("before cleanup", before), ("after cleanup", after)):
        print(f"{when}: state={r['state']} run_state={r['run_state']} release={r['release']['state']} text={r['text']}")
    for r in (before, after):  # the worktree is gone in both: only the record differs
        assert (r["run_state"], r["release"]["state"]) == ("live", "live")
    assert states.stored(CID)["name"] == "live"
    assert before["state"] == "live" and before["text"].startswith("✅ Live · PR #521 on production")
    assert after["state"] == "live", after["text"]
    assert after["text"] == before["text"]
PY
cd "$tmp/engine"
code=0
env -u MUSTER_PANE PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$tmp/engine" "$py" -m pytest -q -s --tb=short \
  -p no:cacheprovider --basetemp "$tmp/base" tests/test_repro.py > "$tmp/out" 2>&1 || code=$?
cat "$tmp/out"
if [ "$code" = 0 ]; then echo "repro: fixed, a live run reads live after cleanup"; exit 0; fi
if [ "$code" = 1 ] && grep -q "^after cleanup: state=finished run_state=live release=live" "$tmp/out"; then
  echo "repro: the bug is there"; exit 1
fi
echo "repro: the test did not run as planned (pytest exit $code); this says nothing about the bug" >&2; exit 2
~~~~

## A note from the run's orchestrator

On `engine/muster/progress.py:257`, add `and not (covered and said)`. Do not use plain `and not covered`: a merged run with no release must keep its `see Activate card` line. Add a test to `engine/tests/test_status.py` that records cleanup on a run with a stored state and a release. Cover `live`, and also the other wrong rows in the report (`not-released`, `not-live`, `merged` with a held release). Cover a merged run with no release, which must not change. Do not change the words for a held release: that is a separate fault.

## Deviations

- T1 commit eefff37 — deviation: none — not fixed: none
- T2 commit 3f7ef11 — deviation: none — not fixed: none

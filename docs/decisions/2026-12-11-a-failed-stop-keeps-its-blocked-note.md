# Root cause: jasonrr/forge#171

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause of issue #171

Both cases in the issue are real today. They have two different causes. PR #516 covers only part of case 2.

`repro.sh` uses the test suite's fake board, fake git and fake GitHub. It does not show a real Hermes or a real pane.
I could not read the issue on GitHub (no network). I used the text in the brief.

## What happens today

| Case | Small job (no pipeline) | Pipeline run, after a send-back |
|---|---|---|
| 1. `kanban create` fails once, and a prompt waits behind the stop | Bug | Bug |
| 2. Another wait card is open when the stop arrives | Covered by #516: a held question carries the whole note | Bug: no card and no question carries the note |

"Held question" means a saved question that Home and `muster decisions` show.

## Case 1: a late card after the human answered

**Cause:** `runs.drain` delivers a prompt before an older stop that failed. It then tries the old stop again as if it were new.

1. The stop fails. `engine/muster/runs.py:246-247` keeps it and continues with the next event.
2. The prompt is delivered. It finds no wait card, so it closes nothing.
3. The next drain tries the stop again. `BLOCKED.md` is still there. `adhoc.deliver` (`engine/muster/adhoc.py:277-289`) opens "The coder is blocked".

The docstring of `drain` says "a prompt must not overtake the wait it closes". The `continue` breaks that rule.
It was safe until PR #169, because a stop opened no wait before that.

#516 does not fix this. It makes it a little worse: in

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/bash
# Issue #171. Run from the worktree root. Exit 0: both cases are right. Exit 1: the bug is there. Exit 2: cannot run.
# It drives the real runs.drain with the suite's own fakes for the board, git and gh. It writes only to a temp folder.
engine="${ENGINE_DIR:-$PWD/engine}"; py="${ENGINE_PYTHON:-$PWD/engine/.venv/bin/python}"
[ -f "$engine/muster/runs.py" ] && [ -x "$py" ] || { echo "repro: run from the worktree root, with engine/.venv" >&2; exit 2; }
work=$(mktemp -d "${TMPDIR:-/tmp}/repro171.XXXXXX") || exit 2
trap 'rm -rf "$work"' EXIT
cat > "$work/test_repro.py" <<'PY'
"""Issue #171: each test states the right behaviour, so it fails while the bug is there."""
import time

import pytest

from muster import core, decisions, runs, states
from tests.test_blocked_revision import note  # noqa: F401 - fixture
from tests.test_role_runs import coder, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, board, fire, run1  # noqa: F401 - fixtures

NOTE = "Doing: the parser\nStuck on: two readers disagree\nNeed: pick A or B\n"


def revising(pipeline):
    run = runs.load(CARD)
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, **({"pipeline": True} if pipeline else {})})
    states.write_state(CARD, name="revising", since=time.time(), count=3, next=None)


def questions():
    return [r for r in decisions.for_run_card(CARD, "question") if "two readers disagree" in r["questions"][0]["text"]]


@pytest.mark.parametrize("pipeline", [False, True], ids=["small-job", "pipeline"])
def test_case1_no_blocked_card_after_the_human_answered(note, board, monkeypatch, pipeline):
    revising(pipeline)
    note.write_text(NOTE)
    fire(monkeypatch, "stop")
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")  # the human answers in the pane
    board["fail"]["create"] = 1  # `kanban create` fails once
    runs.drain(CARD)
    assert board["fail"]["create"] == 0, "the failure was not reached: this test shows nothing"
    runs.drain(CARD)  # the next flush
    late = [c for c, s in board["cards"].items() if c.startswith("t_wait") and s == "blocked"]
    assert late == [], f"a card says the coder is blocked after the answer: {board['comments'][late[0]]}"
    assert states.stored(CARD)["name"] == "revising"


@pytest.mark.parametrize("pipeline", [False, True], ids=["small-job", "pipeline"])
def test_case2_the_note_reaches_the_human_behind_another_wait(note, board, monkeypatch, pipeline):
    revising(pipeline)
    states.write_state(CARD, name="asking")  # a question is open
    fire(monkeypatch, "notification", message="Which table?")
    runs.drain(CARD)
    wait = runs.wait_card(runs.run_dir(CARD))
    assert wait, "the question opened no wait card: this test shows nothing"
    note.write_text(NOTE)
    fire(monkeypatch, "stop")
    runs.drain(CARD)
    assert runs.pending(CARD) == [], "the stop is still queued: it was not consumed"
    on_a_card = any("two readers disagree" in c or "The coder is blocked" in c
                    for texts in board["comments"].values() for c in texts)
    assert on_a_card or [r for r in questions() if r["status"] == "open"], \
        "the stop was consumed, and no card and no request carries the blocked note"
PY
cd "$engine" || exit 2
env -u MUSTER_PANE PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$engine" "$py" -m pytest -q --tb=line \
  -p no:cacheprovider -p tests.conftest -c /dev/null --rootdir="$work" --confcutdir="$work" \
  --import-mode=importlib "$work/test_repro.py"
case $? in 0) echo "repro: the bug is gone"; exit 0;; 1) echo "repro: the bug is there"; exit 1;; *) echo "repro: could not run" >&2; exit 2;; esac
~~~~

## A note from the run's orchestrator

Fix both cases. Read the whole report in scratch/root-cause.md: the question text was cut. Case 1: in runs.drain, drop a failed stop only when a newer prompt is queued behind it. Do not drop a failed design event, and keep retrying a failed stop that has no newer prompt. Also make the prompt move a pipeline run from asking back to revising when the failed stop left no wait card (adhoc.close_note_wait). Case 2: let a pipeline run's blocked handback make the held question in adhoc.with_blocked_request. The approved decision docs/decisions/2026-12-11-blocked-coder-gets-a-request.md already says a blocked handback gets it, and runs.flush already calls answer_blocked for any run marked blocked_request. Add tests for small jobs and pipeline runs in both cases. For the pipeline question, also test a typed answer, Stop the run, and a prompt typed in the pane, each while another wait card is open.

## Deviations

- T1 commit b317978 — deviation: none — not fixed: none
- T2 commit 5713085 — deviation: none — not fixed: none

# Root cause: jasonrr/forge#431

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

`repro.sh` does not show a real run: it uses the test suite's fake agents and fake GitHub, and it does not open Home.

# Root cause: the plan round is not shown, and plan notes are lost after a recheck

**Both bugs are real and not yet fixed. Each is a small gap in the engine. No new record, process or state is needed.**

A "p3" is a small note that does not block the plan. A "recheck" is the shorter review after the plan was fixed.

## Bug 1 (#431): nothing shows the plan round

**Cause:** the engine saves the round, but the status code never reads it.

- `engine/muster/pipeline.py:1190` adds 1 to `plan_rounds` for each fix round of the plan.
- `engine/muster/status.py:82-85` loads that same record. It takes only `step`, `pr` and `tasks`.
- The text comes from `progress.state` (`engine/muster/status.py:106`). For a working run it says only "Working" and the last activity (`engine/muster/progress.py:380-386`).
- A plan has no tasks yet, so `tasks` is 0 of 0. Home then has no count to show.

Proof: with `plan_rounds` at 2, the text was `Working · no tool activity yet`.

**The report is out of date on one point.** Home no longer shows the word "plan" for these runs. Since commit `6f5cac7` (2026-12-08), `runLine` in `herdr/mods/forge/model.js:112` leaves out the step when the run has a state. So the new text must contain the word "plan" itself. Home then needs no change.

## Bug 2 (#195): plan notes are lost after a recheck

**Cause:** `accept_plan` posts only the list it is giv

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Exits non-zero while either bug is there. Run from the worktree root. Changes no file in the worktree:
# it copies engine/ to a temporary folder, adds one test file there and runs only that file.
# PATCH=<file> applies a trial fix to the copy first. TESTS=<path> runs other tests of the copy instead.
set -euo pipefail
[ -f engine/muster/pipeline.py ] || { echo "run this from the worktree root" >&2; exit 2; }
root=$PWD
tmp=$(mktemp -d "${TMPDIR:-/tmp}/plan-round.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/engine" "$tmp/scripts"
tar -C engine --exclude=./.venv --exclude=__pycache__ --exclude=.pytest_cache -cf - . | tar -C "$tmp/engine" -xf -
cp scripts/test-engine.sh "$tmp/scripts/"
[ ! -d engine/.venv ] || ln -s "$root/engine/.venv" "$tmp/engine/.venv"
[ -z "${PATCH:-}" ] || patch -s -d "$tmp" -p1 < "$PATCH"

cat > "$tmp/engine/tests/test_repro_plan_round.py" <<'PY'
import pytest

from muster import pipeline
from tests import steps
from tests.test_pipeline_design import answer, advance, dz, env, planned, reviewed, requests, state  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401
from tests.test_runs import board, clone  # noqa: F401
from tests.test_status import home, launch, one, pipeline_run  # noqa: F401


def test_the_copy_is_what_runs():
    assert "plan-round." in pipeline.__file__


@pytest.mark.parametrize("step", ["plan", "plan-review"])
def test_431_status_text_says_the_plan_round(home, step):
    pipeline_run("t_plan1")
    launch("t_plan1")
    steps.save("t_plan1", {"step": step, "design": "x.md", "plan_rounds": 2, "tasks": []})
    run = one("t_plan1")
    print("status text:", run["text"], "| run_state:", run["run_state"], "| tasks:", run["tasks"])
    assert "round 2 of 3" in run["text"]


def noted(p):
    return "\n".join(text for marker, text in p["comments"] if marker == "plan-review")


def test_195_p3_of_the_full_review_is_posted_after_a_recheck(dz):
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    reviewed(dz, ())  # the recheck is clean
    assert state(dz)["step"] == "coder"
    assert "[ambiguity] finding p3" in noted(dz)


def test_195_p3_is_posted_when_the_human_skips_at_the_round_limit(dz):
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    for _ in range(3):
        planned(dz)
        reviewed(dz, ("p1",))
    assert len(requests(dz)) == 1
    answer(dz, "Skip")
    advance(dz)
    assert state(dz)["step"] == "coder"
    assert "[ambiguity] finding p3" in noted(dz)
PY
bash "$tmp/scripts/test-engine.sh" -p no:cacheprovider ${TESTS:-tests/test_repro_plan_round.py}
~~~~

## A note from the run's orchestrator

Keep both fixes small and follow the cautions in root-cause.md. `trial.patch` is a starting point, not a finished fix. (1) Status text: say the plan fix round and its limit, and say nothing for the first plan. (2) Plan notes: always include the p3 notes of the list given to `accept_plan`, even when `findings.jsonl` can be read, because `keep` can fail to write its line. Cover the recheck path and the Skip path with tests. Do not write "Closes #195" unless its other items are checked.

## Deviations

- T1 commit 4a117fa — deviation: none — not fixed: none
- T2 commit 1585541 — deviation: none — not fixed: none

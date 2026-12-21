# Root cause: jasonrr/forge#88

> Superseded in part (2026-12-21): item 1, the block list of `type_prompt` and `adhoc.catch_up` for typed text. Item 2 (`claude.asked_by_shell`) stays. Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: both faults are real, and neither is fixed yet

`repro.sh` fakes the `orca` program, the board, git and GitHub. It runs the real Muster code. It does not show a live Orca agent in an unknown state, or a live Codex agent that asks.

This run did not include the text of issue #111. Only the brief's summary was here. Read the issue before you fix item 2.

## 1. Issue #88: text is typed into an agent in an unknown state

**Cause.** `type_prompt` uses a block list where it needs an allow list. `engine/muster/decisions.py:1602` names two bad states: `BUSY = ("working", "blocked")`. Line 1619 refuses only those two. Every other state passes.

**How a state gets past it.**

- Orca: `engine/muster/multiplexers/orca.py`, `agent()`, turns a state it does not know into `orca-<state>`.
- herdr-core: `engine/muster/multiplexers/herdr_core.py:208` does the same with `hc-<state>`.
- herdr: `agent()` gives back the state as herdr said it, so `unknown` passes too.
- The multiplexer contract (`engine/muster/multiplexers/__init__.py`) says any such state is "neither ready nor delivered".

**Evidence.** With the Orca state `thinking`, `type_prompt` typed `fix it`. With `working` and `waiting` it typed nothing.

**The same fault is in a third place.** `adhoc.catch_up` (`engine/muster/adhoc.py:505`) uses the same `BUSY` list. It moves the worktree (the agent's copy of the code) to the newest commit before a send-back is typed. If only `type_prompt` is fixed, Muster types nothing but s

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the worktree root. Exit 0: both faults are fixed. Exit 1: a fault is there. Exit 2: the check itself broke.
# It writes nothing in the worktree. ENGINE=<folder> checks another copy of engine/ (used to try a fix).
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$PWD"; engine="${ENGINE:-$root/engine}"; py="$root/engine/.venv/bin/python"
[ -x "$py" ] && [ -f "$engine/muster/decisions.py" ] || { echo "run this from the worktree root"; exit 2; }
export TMPDIR="$here/tmp" PYTHONDONTWRITEBYTECODE=1; mkdir -p "$TMPDIR"; printf "[pytest]\n" > "$here/pytest.ini"
run() { (cd "$here" && env -u MUSTER_PANE PYTHONPATH="$engine" "$py" -m pytest -q -p no:cacheprovider -p tests.conftest \
  -c "$here/pytest.ini" --rootdir "$here" --import-mode=importlib --tb=line -rA -k "$1" "$here/test_repro.py"); }
run control || { echo "BROKEN: a control check failed, so this run proves nothing"; exit 2; }
run bug; code=$?
[ $code -eq 0 ] && { echo "FIXED: no fault found"; exit 0; }
[ $code -eq 1 ] && { echo "BUG: at least one fault is there (see FAILED lines)"; exit 1; }
echo "BROKEN: pytest exit $code"; exit 2
~~~~

## A note from the run's orchestrator

Fix both items. (1) In `decisions.type_prompt` and `adhoc.catch_up`, go on only when the state is in `multiplexers.READY`. Change both in the same commit, then remove `BUSY`. For a state that is not known, do not say "the agent was busy": say that Muster cannot tell if the agent is ready. Update the `catch_up` docstring. (2) In `claude.asked_by_shell`, check every line of the command, but not the text inside here-documents. Update the comment that says "on the command's first line". Tests: change the `echo hi` row in `engine/tests/test_claude.py` to True. Add rows for `set -e` then the ask, and for a file written by a here-document that only names the ask command (False). In `engine/tests/test_send_back_follows.py`, use `done` in place of `unknown`, and add a check that the worktree stays put for `unknown`. Add a test that `type_prompt` types nothing for an unknown state. `scratch/tried-fix.patch` is a start, not the final code. Read the text of issues #88 and #111 if you can. Run `bash scripts/test-engine.sh` at the end.

## Deviations

- T1 commit e3d2012 — deviation: none — not fixed: none
- T2 commit 1f17d0c — deviation: none — not fixed: none

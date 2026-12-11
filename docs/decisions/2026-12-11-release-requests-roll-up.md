# Root cause: jasonrr/forge#519

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: issue #519, Release requests pile up

`repro.sh` uses the engine's own GitHub fake (`FakeGh`). It does not use real GitHub. It does not show the Home row titles. It only counts the open requests that have a `release` field.

## Cause, in one sentence

Each Release request belongs to one change. When a newer change gets a request, no code closes the open requests of the older changes that the newer request now carries.

## How it happens

1. The pass `releases()` sends every new merged change in an "ask me" repo to `ask()`, one at a time.
   `engine/muster/release.py:837-838`: `for change in fresh: ask(repo, rec, change)`.
2. `ask()` makes one held question on that change's own card. It lists every commit from the deploy branch up to this change.
   `engine/muster/release.py:337-355`. The list comes from `waiting()` at line 341. So PR B's request also lists PR A.
3. `ask()` looks for an older request only with `found(change["card"], "release", change["sha"])` (line 339, defined at 320-324). That search covers only the same card, the same ask and the same commit. It never looks at other changes' requests. Nothing in `ask()` closes them.
4. The older change stays `state == "asked"` with its request open. The pass only acts on it when someone taps it (`settle_asked`, line 447). So every merge adds one more open request. Eight merges give eight rows.
5. The same gap exists between the two kinds of request. A held change has the one "standing" request (`ask == "waitin

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Issue #519 repro. Run from the worktree root. Exits non-zero while Release requests pile up.
# Copies engine/ (no .venv) to a temp folder, adds the scratch test, runs it with the engine's own
# test fakes (FakeGh, no network). Writes nothing in the worktree.
set -u
S=/Users/jasonrosoff/.muster/data/runs/t_a5c7aca2/scratch
ROOT=$(pwd)
W=$(mktemp -d "${TMPDIR:-/tmp}/repro519.XXXXXX") || exit 2
trap 'rm -rf "$W"' EXIT
rsync -a --exclude .venv --exclude __pycache__ --exclude .pytest_cache "$ROOT/engine/" "$W/engine/" || exit 2
cp "$S/test_roll_up.py" "$W/engine/tests/test_roll_up_519.py"
cd "$W/engine" || exit 2
PYTHONDONTWRITEBYTECODE=1 "$ROOT/engine/.venv/bin/python" -m pytest -q -s -p no:cacheprovider \
  tests/test_roll_up_519.py
~~~~

## A note from the run's orchestrator

Fix it where the request is made (ask() and releases() in engine/muster/release.py), not in the UI. Keep one open release request for each repo and branch. When a newer request carries older changes, close their asked requests and the standing request as stale, the way standing() does at line 392. Reuse decisions.transition and the existing out-of-date tap path. A tap on a closed older request must never release more than that request showed. Change the expectation in engine/tests/test_release.py:1162 on purpose, and add the two cases from scratch/test_roll_up.py as real tests.

## Deviations

- T1 commit b6a0597 — deviation: none — not fixed: none
- T2 commit f61881e — deviation: none — not fixed: none

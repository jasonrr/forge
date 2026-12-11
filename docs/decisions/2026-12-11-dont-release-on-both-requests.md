# Root cause: jasonrr/forge#529

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: issue #529

**The two Release requests have two separate "no" answers in the code. The "no" on the after-merge request means "keep waiting", and waiting changes always get a request.**

All line numbers are in `engine/muster/release.py`, at commit `9d43d83`.

## The cause

1. `ask()` makes the request after a merge. It offers `Hold for later` (lines 363 and 364).
2. `settle_asked()` reads that answer and calls `hold()` (lines 568 to 571).
3. `hold()` sets the change to `held`. Then it calls `standing()` (lines 543 to 547).
4. `standing()` makes the request "Release what is waiting" for every `held` change. This is the second question.

The other request already does the right thing. `settle_standing()` reads `Don't release` and sets the changes to `unreleased` (lines 596 to 603). No code opens a request for `unreleased` changes alone. The next merge lists them.

So the engine is not broken by accident. It was designed this way:

- `Hold for later` came with commit `fe85928` (#138).
- `Don't release` came with commit `321370b` (#417), on the second request only. Its plan cut the first request on purpose: `docs/decisions/2026-12-08-release-dont-release.md`, line 37.
- #521 made the requests roll up into one. It did not change the two answers.

## The label is only half of it

When a new merge comes in, `roll_up()` sets the older changes to `held` (line 407). They have no request of their own. If "no" covers only the newest change, the older ones stay `held`, and t

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/sh
# Issue #529. Run from the worktree root. Exits non-zero while the bug is there. Changes no file in the worktree.
# $1 (optional): another engine folder to test, for example a patched copy.
here=$(cd "$(dirname "$0")" && pwd)
engine=$(cd "${1:-engine}" && pwd) || exit 2
py="$(pwd)/engine/.venv/bin/python"
tmp=$(mktemp -d "$here/tmp.XXXXXX") || exit 2
trap 'rm -rf "$tmp"' EXIT
cd "$engine" || exit 2
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$engine" "$py" -m pytest -c "$engine/pyproject.toml" --rootdir "$here" --confcutdir "$here" \
  -p tests.conftest -p no:cacheprovider --basetemp "$tmp/t" -q --tb=short "$here/test_repro_529.py"
~~~~

## A note from the run's orchestrator

Follow the four traps in root-cause.md, not probe-b.diff as it stands. Save the decision before the request ends, and keep the replay of a saved "hold". Still take Hold for later on requests that are already open. Check moved() before a refusal. Do not delete the tests that fail: give them another real way to reach the held state. In the plan, say how you handle a listed change whose run ends after the no.

## Deviations

- T1 commit ca5a6ba — deviation: none — not fixed: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit 89fe5fa — deviation: none — not fixed: none
- T3 commit b4f3338 — deviation: none — not fixed: none

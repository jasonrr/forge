# Root cause: jasonrr/forge#258

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script does not use real GitHub. A fake `gh` records the new issue, then fails. That is the same as a timeout after GitHub took the write.

# Root cause: a retry opens the same issue again (open part of #258)

**Decision:** fix only `publish.open_issue`. The two comment paths already read back first. Only the issue path does not.

## The cause

`publish.open_issue` posts with no read-back. When `gh issue create` fails after GitHub made the issue, muster does not know the URL. The next try opens a second issue.

- `engine/muster/publish.py:242-249`: `open_issue` runs `gh issue create` and nothing else. Its docstring says "Not safe to repeat".
- `engine/muster/pipeline.py:1755`: `file_unfixed` calls it. The URL goes into `task["issue"]` only when gh returns.
- `engine/muster/pipeline.py:1764-1770`: on a `CommandError` with nothing filed, muster stops and asks the human ("could not be put in an issue"). Retry gives one more fix round. The next review at the limit comes back to line 1755. `task["issue"]` is still empty, so muster opens a new issue.
- `engine/muster/pipeline.py:1738-1739`: the docstring admits it: "A crash between gh's issue create and that save opens a second issue on the next flush".
- The issue body has no muster marker (`pipeline.unfixed_issue`, `pipeline.py:1724-1729`). So today nothing can find it again.

## Evidence

`repro.sh` copies `engine/` to a temp folder and runs `test_retry_reads_back.py` there. The test uses the real `publish.open_issue` and th

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Repro for the open part of #258: a Retry after `gh issue create` lost its answer opens the same issue again.
# Run from the worktree root. Exits non-zero while the bug is there.
# It copies engine/ (without .venv) to a temp folder, adds the test beside the engine's own tests, and runs it
# with the engine's Python. The worktree is not changed.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(pwd)"
[ -f "$root/engine/muster/pipeline.py" ] || { echo "repro: run from the worktree root" >&2; exit 2; }
py=""
for c in "${HERMES_PYTHON:-}" "$HOME/.hermes/hermes-agent/.venv/bin/python" "$root/engine/.venv/bin/python"; do
  if [ -n "$c" ] && [ -x "$c" ] && "$c" -c 'import pytest' 2>/dev/null; then py="$c"; break; fi
done
[ -n "$py" ] || { echo "repro: no Python with pytest" >&2; exit 2; }
work="$(mktemp -d "${TMPDIR:-/tmp}/repro258.XXXXXX")"
trap 'rm -rf "$work"' EXIT
rsync -a --exclude .venv --exclude __pycache__ --exclude .pytest_cache "$root/engine/" "$work/engine/"
cp "$here/test_retry_reads_back.py" "$work/engine/tests/test_retry_reads_back.py"
cd "$work/engine"
env -u MUSTER_PANE "$py" -m pytest -q -p no:cacheprovider tests/test_retry_reads_back.py
~~~~

## A note from the run's orchestrator

Follow the report's option (a): a muster marker as the last line of the issue body, and a read-back in `open_issue` before `gh issue create`, like `publish.comment` and `publish.issue_comment`. Read with the issue list (state all, by the publishing login), not search. Run the list read with `bot_env()` so the author is the login that posts. Update the docstrings at `engine/muster/publish.py:243-244` and `engine/muster/pipeline.py:1738-1739`. Move the repro test into `engine/tests/test_pipeline_unfixed.py`.

## Deviations

- T1 commit 0f89edd — deviation: none — not fixed: none
- T2 commit a5b1c43 — deviation: none — not fixed: none

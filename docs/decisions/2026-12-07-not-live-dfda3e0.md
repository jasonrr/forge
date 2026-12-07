# Root cause: Not live: jasonrr/forge dfda3e0

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

repro.sh does not show the CI job hang itself, or which step hung. It checks the config, the timing, and the gate's answer to "cancelled".

# Root cause: the CI run on dfda3e0 ran past its 15-minute limit, so GitHub cancelled it, and the release gate refused an untested commit

**Decision:** No code in the three released commits broke. Before you release dfda3e0 again, read the job log of the CI run on dfda3e0 and find the step that hung. Then re-run CI on that commit.

## What happened

1. PR #366 merged dfda3e0 to `main` at 13:42:58Z. This is GitHub's commit time (`git log -1 --format=%cI dfda3e0`, committer "GitHub"). The push started a CI run.
2. Each CI job has `timeout-minutes: 15` (`.github/workflows/ci.yml:15` forge, `:40` engine). GitHub stops a job past this limit. The run then ends with the conclusion "cancelled".
3. The release started at 13:52:12Z. `scripts/ci-passed.sh:5-11` asked GitHub every 10 s. The run was still going.
4. At 13:58:30Z the run had ended "cancelled". That is 932 s (15 min 32 s) after the push. This is the 15-minute limit, plus queue time, the cancel itself and one 10-second poll.
5. `scripts/ci-passed.sh:9` treats any end that is not "success" as a failure. It printed `ci-passed: CI on dfda3e0b5af3 ended with: cancelled` and exited 1. That is the deploy log, word for word. So `release.yml:14` failed.

The gate did its job. It correctly refused a commit that no CI run finished testing.

## Why I say timeout, not a code bug

- The code passes h

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the worktree root. Exits 1 while the cause is there: a CI job that runs past its 15-minute limit
# ends "cancelled", and scripts/ci-passed.sh then refuses the release. It cannot reach GitHub, so it checks the
# config, the timing in the deploy log, and ci-passed.sh's answer to a "cancelled" run (with a stand-in gh).
set -uo pipefail
found=0
say() { echo "repro: $*"; }

# 1. Each CI job has a 15-minute limit; GitHub stops a job past it and reports the run as "cancelled".
n=$(grep -cE '^    timeout-minutes: 15$' .github/workflows/ci.yml)
[ "$n" = 2 ] && { say "ci.yml: both jobs (forge, engine) stop at 15 minutes (lines 15, 40)"; found=$((found+1)); }

# 2. Concurrency cannot have cancelled it: on a push to main the group is ci-<sha>, one run per commit.
grep -q 'group: ci-${{ github.event.pull_request.number || github.sha }}' .github/workflows/ci.yml \
  && say "ci.yml:10: the concurrency group is per commit on main, so no later push cancelled it"

# 3. Timing: dfda3e0 reached main at its GitHub commit time; the gate saw "cancelled" 15.5 minutes later.
pushed=$(git log -1 --format=%ct dfda3e0b5af37660d3d885d1317ccce453cc6b7a)
seen=$(TZ=UTC date -j -f '%Y-%m-%dT%H:%M:%S' 2026-12-07T13:58:30 +%s 2>/dev/null || date -u -d 2026-12-07T13:58:30 +%s)
gap=$((seen - pushed))
say "dfda3e0 on main at $(TZ=UTC date -r "$pushed" +%H:%M:%SZ 2>/dev/null || date -u -d @"$pushed" +%H:%M:%SZ); 'cancelled' seen at 13:58:30Z: ${gap}s later"
# 15 minutes of job, plus queue time, the cancel itself and one 10 s poll of ci-passed.sh
[ "$gap" -ge 900 ] && [ "$gap" -le 960 ] && { say "that is the 15-minute limit plus under a minute"; found=$((found+1)); }

# 4. ci-passed.sh turns a cancelled CI run into exit 1, with the exact line in the deploy log.
t=$(mktemp -d "${TMPDIR:-/tmp}/repro.XXXXXX"); trap 'rm -rf "$t"' EXIT
mkdir -p "$t/bin"
printf '#!/bin/sh\necho "completed cancelled"\n' > "$t/bin/gh"
printf '#!/bin/sh\nexit 0\n' > "$t/bin/sleep"
chmod +x "$t/bin/gh" "$t/bin/sleep"
out=$(PATH="$t/bin:$PATH" bash scripts/ci-passed.sh dfda3e0b5af37660d3d885d1317ccce453cc6b7a 2>&1); rc=$?
say "ci-passed.sh with CI 'completed cancelled': exit $rc: $out"
[ "$rc" = 1 ] && [ "$out" = "ci-passed: CI on dfda3e0b5af3 ended with: cancelled" ] && found=$((found+1))

if [ "$found" = 3 ]; then say "FAIL: a CI run cut off at 15 minutes leaves the commit untested, and the release gate refuses it"; exit 1; fi
say "the cause is not there ($found/3 checks matched)"; exit 0
~~~~

## Deviations

- T1 commit 0b9fc0f — deviation: none — not fixed: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit 9d7c82a — deviation: none — not fixed: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"

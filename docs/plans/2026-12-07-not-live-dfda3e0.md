# Plan: a CI run that GitHub cancelled is run once more, and the gate names the step that was cut off

**Goal:** a release no longer ends "not live" only because one CI job ran past its 15-minute limit. When GitHub cancelled the CI run on the released commit, `scripts/ci-passed.sh` prints the job and step that were cut off, runs CI on that commit once more, and waits for the new result. The gate still refuses a commit that no CI run finished testing: a run with a failed job is never run again, and a second cancel is refused.

**Design:** `docs/decisions/2026-12-07-not-live-dfda3e0.md`

**Branch:** `fix/not-live-dfda3e0`

**Verify the whole feature:** `bash scripts/ci-passed.test.sh`

## The choice

The design says no code broke. A CI job hung, GitHub stopped it at `timeout-minutes: 15`, the run ended "cancelled", and `scripts/ci-passed.sh:9` refused the release. The design's remedy is: read the job log, find the step that hung, and run CI again on that commit. This plan puts that remedy in the gate itself, so the next cut-off run does not need a person:

1. On a cancelled run, the gate reads the run's jobs (`gh run view <id> --attempt <n> --json jobs`). It prints each job that did not pass, with its conclusion and the step that stopped. That is "find the step that hung", in the deploy log.
2. If any job of the run ended "failure", the gate refuses, as for a failed run. A failed run is never run again, even when GitHub calls the whole run "cancelled".
3. If it was the first attempt and no job failed, the gate runs CI again (`gh run rerun <id>`) and waits up to 20 more minutes. If the rerun call itself fails, GitHub may still have started it (a 502, a timeout, a lost answer). So the gate keeps polling for one minute, and refuses only if no attempt 2 shows.
4. A second cancel, or a run a person already ran again, is refused with the step named.

So the cause in the design's chain (a cut-off run → the gate refuses → "not live") is gone for a one-time hang. A hang that comes back still stops the release, with its step named.

**Does this need to exist, and does it exist already?** It is needed: without it, each one-time hang is a false "not live" and a person must re-run CI by hand. What I inspected:

- `scripts/ci-passed.sh` (the gate), `scripts/ci-passed.test.sh` (its test, with a stand-in `gh`), `.github/workflows/ci.yml` (line 35 runs the gate's test in CI), `.github/workflows/release.yml`, `scripts/publish.sh:17` (the other caller), `scripts/publish.test.sh:14` (replaces the gate with a stub, so it is not affected).
- `engine/muster/release.py`: `DEPLOY_WAIT = 60 * 60` (line 133). Muster follows the deploy run for 60 minutes, so a release job of up to 45 minutes still fits. `tested()` (added in 72409fb) only asks whether a run exists, so it is not affected.
- The installed `gh` 2.106.1: `gh run list --json` has `attempt` and `databaseId`; `gh run view` has `--attempt` and the `jobs` field; `gh run rerun <run-id>` reruns a whole run. All native, no new package. `jq` is on GitHub's `ubuntu-latest` runners and at `/usr/bin/jq` on macOS; the test uses it to run the gate's own `--jq` filters.

The options compared:

| Option | Fit | Cost |
| --- | --- | --- |
| **`gh run rerun` in `ci-passed.sh` (chosen)** | Works in both callers (`release.yml` and `publish.sh`). Keeps the gate's rule: only a passed run counts. | About 30 lines of shell we own. `release.yml` needs `actions: write`. No new dependency. |
| A Marketplace "retry workflow" action | Works only inside GitHub Actions, not in `publish.sh`. | A third-party action to pin and watch. A tie to one platform's add-on. |
| Accept "cancelled" as a pass | Removes the refusal. | Releases untested commits. The design says the gate is right to refuse. |
| A longer `timeout-minutes` | Does not remove a hang; it only waits longer for it. | Every real hang costs more time. |
| A time limit on each test (`node --test --test-timeout`, pytest-timeout) | Turns a hang into a "failure". | The gate then refuses with no rerun, so a one-time hang still ends "not live". We also do not know which step hung. |

Whole reruns, not `--failed`: CI takes about one minute when nothing hangs (`docs/decisions/2026-12-04-ci-and-production-releases.md`: 26 s and 32 s), so a full rerun is cheap and needs no guess about how GitHub counts a cancelled job.

**A defect found while planning:** GitHub gives an empty conclusion while a run goes on, so `gh run list` prints `queued  2 42` (two spaces). Bash `read` with spaces merges the two spaces, and the attempt would be read as `42`. The new `--jq` line joins the fields with commas, and the script reads them with `IFS=,`, which keeps an empty field. The test has a case with an empty conclusion.

**Followed:** `docs/decisions/2026-12-04-ci-and-production-releases.md` (only a passed CI run lets a commit be released; `release.yml` is the deploy run muster follows). `docs/learnings.md:436` "every wait in a test has a bound" (the stand-in `sleep` and the 120-poll limit stay). `docs/learnings.md:473` "read the fixture a test step leans on" (the stand-in `gh` serves one line per call, for every `gh` call, and the last line repeats). `docs/learnings.md:496` "leave counts out of a plan unless the plan check ran that step alone" (the counts below were run). `docs/learnings.md:679` "give fixtures every field the predicate reads" (the jobs fixture has `name`, `conclusion` and `steps` with `name`, `status`, `conclusion`).

**What was tried while planning:** the script and test in Task 1 were run on a scratch copy of this worktree:

- The new test passes with the new script. With the old script, the new test fails with `expected exit 0 after the second run passed: ci-passed: CI on 0123456789ab ended with: cancelled`.
- Four broken copies of the new script each make the test fail: a rerun call that fails refuses at once; a failed job is treated as cut off; fields are read with spaces, not commas; the failed step is not named (the message said `forge (failure): no step`).
- The design's script exits 1 on the old script. It exits 0 on the new one, but that is not proof of the fix (see Task 1, step 5).

## Task 1

**`ci-passed.sh` names the cut-off step and runs a cancelled CI run once more**

**Exists because:** without it, a CI job that hangs once makes `scripts/ci-passed.sh` refuse the release, and the release ends "not live" while the code is fine.

**Model:** haiku

**Files:**

- `scripts/ci-passed.sh` (replace the whole file)
- `scripts/ci-passed.test.sh` (replace the whole file)

**Interfaces:**

- Callers do not change: `bash scripts/ci-passed.sh <full commit SHA>` from `scripts/publish.sh:17` and `.github/workflows/release.yml:14`. It still exits 0 only when the newest CI run on that commit of `main` ended "success".
- New `gh` calls: `gh run view <id> --attempt <n> --json jobs --jq …` and `gh run rerun <id>`. In GitHub Actions, the rerun needs the token permission `actions: write`. Task 2 gives it. Locally (`publish.sh`) the person's own `gh` login has it.
- The `gh run list --jq` line now prints `<status>,<conclusion>,<attempt>,<run id>`, joined by commas.
- The `gh run view --jq` line prints `failed <jobs>` when a job ended "failure", else `cut <jobs>`. `<jobs>` is `<job> (<conclusion>): <step>`, joined by `; `.

**Pattern to follow:** the existing `scripts/ci-passed.sh` loop (poll every 10 s, at most 120 polls, `|| run=` when GitHub does not answer) and the existing `scripts/ci-passed.test.sh` stand-in `gh` (one scripted line per call, the line `fail` exits 1) with a stand-in `sleep`. The stand-in now also writes its arguments to `$CALLS`, and puts a JSON line through `jq` with the call's own `--jq` filter, as the real `gh` does.

**Steps, test first:**

1. Replace `scripts/ci-passed.test.sh` with this whole file. Keep it executable as it is now.

~~~bash
#!/usr/bin/env bash
# Checks ci-passed.sh with a stand-in gh (one scripted answer per call) and a sleep that does nothing.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
mkdir -p "$t/bin"
# gh writes its arguments to $t/calls, takes line 1 of $t/runs and deletes it unless it is the last; the line "fail" makes it
# exit 1. A line that starts with [ or { is GitHub's JSON: gh puts it through jq with the call's --jq filter, as the real gh
# does, so the test runs ci-passed.sh's own filters. Any other line is printed as it is.
cat > "$t/bin/gh" <<'GH'
#!/bin/sh
echo "$*" >> "$CALLS"
line=$(sed -n 1p "$RUNS")
[ "$(wc -l < "$RUNS")" -gt 1 ] && sed -i.bak 1d "$RUNS"
[ "$line" = fail ] && exit 1
q=; prev=; for a in "$@"; do [ "$prev" = --jq ] && q=$a; prev=$a; done
case "$line" in
  "["*|"{"*) printf '%s\n' "$line" | jq -r "$q" ;;
  *) echo "$line" ;;
esac
GH
printf '#!/bin/sh\nexit 0\n' > "$t/bin/sleep"; chmod +x "$t/bin/gh" "$t/bin/sleep"
run() { printf '%s\n' "$@" > "$t/runs"; : > "$t/calls"; PATH="$t/bin:$PATH" RUNS="$t/runs" CALLS="$t/calls" bash "$here/ci-passed.sh" 0123456789abcdef 2>&1; }
count() { grep -c "$1" "$t/calls" || true; }
# A gh run list answer: [{status, conclusion, attempt, databaseId}]. GitHub gives an empty conclusion while a run goes on.
list() { printf '[{"status":"%s","conclusion":"%s","attempt":%s,"databaseId":42}]' "$1" "$2" "$3"; }
# A gh run view --json jobs answer, from "name:conclusion:the step that stopped:that step's conclusion" for each job.
jobs() {
  local j= sep= name conc step sconc
  for a in "$@"; do
    IFS=: read -r name conc step sconc <<< "$a"
    j="$j$sep{\"name\":\"$name\",\"conclusion\":\"$conc\",\"steps\":[{\"name\":\"Set up job\",\"status\":\"completed\",\"conclusion\":\"success\"},{\"name\":\"$step\",\"status\":\"completed\",\"conclusion\":\"$sconc\"},{\"name\":\"Post\",\"status\":\"completed\",\"conclusion\":\"skipped\"}]}"
    sep=,
  done
  printf '{"jobs":[%s]}' "$j"
}

run "$(list completed success 1)"
if out=$(run "$(list completed failure 1)"); then echo "expected exit 1" >&2; exit 1; fi
echo "$out" | grep -q failure
[ "$(count '^run rerun')" = 0 ] || { echo "a failed run must not be run again" >&2; exit 1; }
run '[]' "$(list in_progress '' 1)" "$(list completed success 1)"
if run '[]' >/dev/null; then echo "expected exit 1 on no finished run" >&2; exit 1; fi
run fail "$(list completed success 1)"

# A cancelled run (a job past its timeout-minutes) tested nothing: name the cut-off step, run CI once more, wait for it.
# Calls: list, view (the jobs), rerun, list (GitHub's old answer), list, list.
out=$(run "$(list completed cancelled 1)" "$(jobs 'forge:cancelled:Run node --test show/*.test.mjs:cancelled' 'engine:success:Run uv:success')" \
  '' "$(list completed cancelled 1)" "$(list queued '' 2)" "$(list completed success 2)") \
  || { echo "expected exit 0 after the second run passed: $out" >&2; exit 1; }
grep -qx 'run view 42 --attempt 1 --json jobs --jq .*' "$t/calls" || { echo "expected the jobs of attempt 1 to be read" >&2; exit 1; }
echo "$out" | grep -qF 'cancelled, cut off in: forge (cancelled): Run node --test show/*.test.mjs. Running it once more.' \
  || { echo "expected the cut-off step: $out" >&2; exit 1; }
grep -qx 'run rerun 42' "$t/calls" || { echo "expected run 42 to run again" >&2; exit 1; }
[ "$(count '^run rerun')" = 1 ] || { echo "expected one rerun" >&2; exit 1; }

# GitHub does not answer when asked for the jobs: ask again at the next poll, then go on.
out=$(run "$(list completed cancelled 1)" fail "$(list completed cancelled 1)" "$(jobs 'forge:cancelled:a:cancelled')" \
  '' "$(list completed success 2)") || { echo "expected exit 0 after the jobs were read at the second poll: $out" >&2; exit 1; }
[ "$(count '^run rerun')" = 1 ] || { echo "expected one rerun" >&2; exit 1; }

# The run was cancelled, but a job in it failed: a failed run is never run again.
if out=$(run "$(list completed cancelled 1)" "$(jobs 'forge:failure:Run node --test show/*.test.mjs:failure' 'engine:cancelled:Run uv sync:cancelled')"); then
  echo "expected exit 1 when a job failed" >&2; exit 1
fi
echo "$out" | grep -qF 'failed in: forge (failure): Run node --test show/*.test.mjs; engine (cancelled): Run uv sync' \
  || { echo "expected the failed step: $out" >&2; exit 1; }
[ "$(count '^run rerun')" = 0 ] || { echo "a run with a failed job must not be run again" >&2; exit 1; }

# The second run is cancelled too: refuse, name its step, and do not run it a third time.
if out=$(run "$(list completed cancelled 1)" "$(jobs 'forge:cancelled:a:cancelled')" '' \
  "$(list completed cancelled 2)" "$(jobs 'engine:cancelled:Run uv sync:cancelled')"); then
  echo "expected exit 1 on a second cancel" >&2; exit 1
fi
echo "$out" | grep -qF 'cancelled on attempt 2, cut off in: engine (cancelled): Run uv sync' || { echo "expected the second cut-off step: $out" >&2; exit 1; }
[ "$(count '^run rerun')" = 1 ] || { echo "expected one rerun, not two" >&2; exit 1; }

# A run a person already ran again, then cancelled: refuse without a rerun.
if out=$(run "$(list completed cancelled 2)" "$(jobs 'forge:cancelled:a:cancelled')"); then echo "expected exit 1" >&2; exit 1; fi
[ "$(count '^run rerun')" = 0 ] || { echo "attempt 2 must not run again" >&2; exit 1; }

# The rerun call fails, but GitHub started attempt 2 (its answer was lost): wait for it, and pass when it passes.
out=$(run "$(list completed cancelled 1)" "$(jobs 'forge:cancelled:a:cancelled')" fail \
  "$(list completed cancelled 1)" "$(list in_progress '' 2)" "$(list completed success 2)") \
  || { echo "expected exit 0 when attempt 2 started after a failed rerun call: $out" >&2; exit 1; }
[ "$(count '^run rerun')" = 1 ] || { echo "expected one rerun call" >&2; exit 1; }

# The rerun call fails and no attempt 2 shows in one minute (6 polls): refuse the release.
if out=$(run "$(list completed cancelled 1)" "$(jobs 'forge:cancelled:a:cancelled')" fail "$(list completed cancelled 1)"); then
  echo "expected exit 1 when GitHub did not run CI again" >&2; exit 1
fi
echo "$out" | grep -qF 'GitHub did not run CI on 0123456789ab again' || { echo "expected the failed rerun: $out" >&2; exit 1; }
[ "$(count '^run list')" = 7 ] || { echo "expected 1 list call before the rerun and 6 after: $(count '^run list')" >&2; exit 1; }
echo "ci-passed.test: ok"
~~~

2. Run `bash scripts/ci-passed.test.sh`. It must fail on the old script with `expected exit 0 after the second run passed: ci-passed: CI on 0123456789ab ended with: cancelled`.

3. Replace `scripts/ci-passed.sh` with this whole file. Keep it executable as it is now.

~~~bash
#!/usr/bin/env bash
# Exits 0 when CI (.github/workflows/ci.yml) passed on a commit of main. Waits up to 20 minutes for a run that has not ended.
# A run that GitHub cancelled tested nothing: a job ran past its timeout-minutes (or a person stopped it). The script says
# which step was cut off, runs CI again once, and waits up to 20 minutes more. A run with a failed job is never run again.
# Usage: scripts/ci-passed.sh <full commit SHA>   (publish.sh and .github/workflows/release.yml run it)
set -euo pipefail
sha=${1:0:12}
jobs_of() { # prints "failed <jobs>" or "cut <jobs>" for attempt $2 of run $1: each job that did not pass, with the step that stopped
  gh run view "$1" --attempt "$2" --json jobs --jq '(if any(.jobs[]; .conclusion == "failure") then "failed" else "cut" end)
    + " " + ([.jobs[] | select(.conclusion != "success" and .conclusion != "skipped")
      | .name + " (" + .conclusion + "): " + ([.steps[] | select(.conclusion == "failure" or .conclusion == "cancelled"
        or .status != "completed") | .name][0] // "no step")] | join("; "))'
}
polls=120 again= grace= # grace: polls left for attempt 2 to show after a rerun call that failed
while [ "$polls" -gt 0 ]; do
  polls=$((polls - 1))
  run=$(gh run list --workflow ci.yml --branch main --commit "$1" --limit 1 --json status,conclusion,attempt,databaseId \
    --jq '.[0] | "\(.status),\(.conclusion),\(.attempt),\(.databaseId)"') || run= # GitHub did not answer: try again
  status= conclusion= attempt= id=
  IFS=, read -r status conclusion attempt id <<< "$run" || true # commas: a run that goes on has an empty conclusion
  if [ -n "$grace" ]; then
    if [ -n "$attempt" ] && [ "$attempt" != null ] && [ "$attempt" != 1 ]; then grace= # attempt 2 started after all
    else
      grace=$((grace - 1))
      if [ "$grace" = 0 ]; then echo "ci-passed: GitHub did not run CI on $sha again" >&2; exit 1; fi
    fi
  fi
  case "$status,$conclusion" in
    completed,success) exit 0 ;;
    completed,cancelled)
      if [ "$attempt" = 1 ] && [ -z "$again" ]; then
        jobs=$(jobs_of "$id" 1) || jobs= # GitHub did not answer: ask again at the next poll
        case "$jobs" in
          failed\ *) echo "ci-passed: CI on $sha failed in: ${jobs#failed }" >&2; exit 1 ;;
          cut\ *)
            echo "ci-passed: CI on $sha was cancelled, cut off in: ${jobs#cut }. Running it once more." >&2
            again=1 polls=120
            gh run rerun "$id" >/dev/null || grace=6 # GitHub may have started it and lost the answer: look for attempt 2
            ;;
        esac
      elif [ "$attempt" != 1 ]; then # attempt 1 after the rerun is GitHub's old answer: wait for the new one
        jobs=$(jobs_of "$id" "$attempt") || jobs="? GitHub did not say"
        echo "ci-passed: CI on $sha was cancelled on attempt $attempt, cut off in: ${jobs#* }. It is not run again." >&2
        exit 1
      fi ;;
    completed,*) echo "ci-passed: CI on $sha ended with: $conclusion" >&2; exit 1 ;;
  esac
  sleep 10
done
echo "ci-passed: no finished CI run for $sha after 20 minutes" >&2
exit 1
~~~

4. Run `bash scripts/ci-passed.test.sh`. It must print `ci-passed.test: ok`.

5. Run the design's own script from the worktree root. Before step 3 it exits 1. After step 3 it must exit 0 and print `repro: the cause is not there (2/3 checks matched)`:

~~~sh
awk '/^~~~~sh$/{f=1;next}/^~~~~$/{f=0}f' docs/decisions/2026-12-07-not-live-dfda3e0.md > "$TMPDIR/repro.sh"
bash "$TMPDIR/repro.sh"
~~~

   This step is not proof of the fix. The design's stand-in `gh` gives the old two-word answer `completed cancelled`, with no attempt and no run id. The new script cannot read it, waits 120 polls and exits 1 with `ci-passed: no finished CI run for dfda3e0b5af3 after 20 minutes`. The design's check 4 fails only because that text changed. The proof is the test in step 1: its cancel cases fail on the old script and pass on the new one. Do not change the design's file.

**Verify:** `bash scripts/ci-passed.test.sh`

## Task 2

**`release.yml` may run CI again, and waits long enough for it; AGENTS.md says so**

**Exists because:** without `actions: write`, GitHub refuses `gh run rerun` from the release job, so the gate prints "GitHub did not run CI … again" and refuses. Without a longer job limit, GitHub stops the release job at 25 minutes, before a rerun can end (20 minutes of waiting for the first run plus up to 20 for the second).

**Model:** haiku

**Files:**

- `.github/workflows/release.yml`
- `AGENTS.md` (section **Shipping**)

**Interfaces:** takes from Task 1: `scripts/ci-passed.sh` calls `gh run rerun` with the job's `GH_TOKEN` and can wait for two 20-minute windows. Gives: the release job's token may rerun workflow runs. Muster follows the deploy run for up to 60 minutes (`DEPLOY_WAIT` in `engine/muster/release.py:133`), so 45 minutes still fits. Do not change `engine/`.

**Pattern to follow:** the existing `permissions:` block and `timeout-minutes:` key in `.github/workflows/release.yml`, and the existing **Shipping** paragraph in `AGENTS.md`.

**Steps, test first:**

1. Run the Verify command below. It must fail now (the file says `actions: read` and `timeout-minutes: 25`).

2. In `.github/workflows/release.yml`, change the line `  actions: read` to this line:

~~~yaml
  actions: write # scripts/ci-passed.sh runs a cancelled CI run once more (gh run rerun)
~~~

   Then change `    timeout-minutes: 25` to:

~~~yaml
    timeout-minutes: 45 # ci-passed.sh waits up to 20 minutes for CI, and 20 more after a rerun; muster follows for 60
~~~

   Change nothing else in the file.

3. In `AGENTS.md`, section **Shipping**, first paragraph, find this sentence:

   `On each push to `production`, `.github/workflows/release.yml` checks that CI passed on that commit: that is the deploy run muster follows after Release now, which does not wait for CI first.`

   Add this sentence right after it, in the same paragraph:

   `When GitHub cancelled that CI run (a job ran past its `timeout-minutes`), `scripts/ci-passed.sh` prints the job and step that were cut off and runs CI on the commit once more; a second cancel, or a run with a failed job, still stops the release.`

4. Run the Verify command. It must pass.

**Verify:** `/usr/bin/grep -qE '^  actions: write( |$)' .github/workflows/release.yml && /usr/bin/grep -qE '^    timeout-minutes: 45( |$)' .github/workflows/release.yml && ! /usr/bin/grep -q 'actions: read' .github/workflows/release.yml && /usr/bin/grep -q 'runs CI on the commit once more' AGENTS.md`

## Not in this plan

- A live check of the rerun on GitHub. No sandboxed run can reach GitHub. The first CI run that GitHub cancels after this merges is the live proof: the release job's log should show `cut off in:` and `Running it once more.`
- A check of which conclusion GitHub gives a run with one failed job and one cut-off job. It cannot be checked offline. The gate reads each job's conclusion, so the answer does not matter: a failed job always refuses.
- A time limit on each test. It would turn a hang into a "failure", which the gate refuses with no rerun; see the table above.

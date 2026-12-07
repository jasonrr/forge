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

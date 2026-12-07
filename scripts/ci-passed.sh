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

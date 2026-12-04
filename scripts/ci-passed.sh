#!/usr/bin/env bash
# Exits 0 when CI (.github/workflows/ci.yml) passed on a commit of main. Waits up to 20 minutes for a run that has not ended.
# Usage: scripts/ci-passed.sh <full commit SHA>   (publish.sh and .github/workflows/release.yml run it)
set -euo pipefail
for _ in $(seq 120); do
  run=$(gh run list --workflow ci.yml --branch main --commit "$1" --limit 1 --json status,conclusion --jq '.[0] | "\(.status) \(.conclusion)"') || run= # GitHub did not answer: try again
  case "$run" in
    "completed success") exit 0 ;;
    completed*) echo "ci-passed: CI on ${1:0:12} ended with: ${run#completed }" >&2; exit 1 ;;
  esac
  sleep 10
done
echo "ci-passed: no finished CI run for ${1:0:12} after 20 minutes" >&2
exit 1

#!/usr/bin/env bash
# Behaviour tests: a real agent does past tasks with the forge skills, in `claude plugin eval`. evals/AGENTS.md has the rules.
#   scripts/eval.sh [--without <step> | --with legacy-plan-review | --check-graders] [options of claude plugin eval]
# --without: take one step out; --with legacy-plan-review: use the original pair. --check-graders: no task runs; the graders
# judge each real fix and each known bug. It uses this machine's Claude login, so runs count against its plan.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD patch="" check="" arm=all
case "${1-}" in
  -h|--help) sed -n '2,5p' scripts/eval.sh; exit 0 ;;
  --without) [ "${2-}" = plan-review ] || { echo "eval.sh: unknown step '${2-}'" >&2; exit 2; }; patch=plan-review; arm=without-plan-review; shift 2 ;;
  --with) [ "${2-}" = legacy-plan-review ] || { echo "eval.sh: unknown mode '${2-}'" >&2; exit 2; }; patch=legacy-plan-review; arm=with-legacy-plan-review; shift 2 ;;
  --check-graders) check=1; arm="check-graders"; shift ;;
esac
for arg in "$@"; do
  case "$arg" in --with|--without|--check-graders) echo "eval.sh: only one leading mode is allowed" >&2; exit 2 ;; esac
done
# Under /tmp: the runs' sandbox lets the agent read the plugin there. pwd -P: it knows only the real path.
t=$(mktemp -d /tmp/forge-eval.XXXXXX); trap 'rm -rf "$t"' EXIT
p=$(cd "$t" && pwd -P)/plugin
mkdir -p "$p/.claude-plugin" "$p/hooks" "$p/evals" "$p/bin"
jq 'del(.hooks)' .claude-plugin/plugin.json > "$p/.claude-plugin/plugin.json"  # hooks run outside the runs' sandbox
cp -R skills multiplexers "$p/"; cp hooks/*.sh "$p/hooks/"  # skills call hooks/*.sh
[ -z "$patch" ] || (cd "$p" && git apply "$root/evals/steps/$patch.patch") || {
  echo "eval.sh: evals/steps/$patch.patch no longer applies: write it again from the skill as it is now" >&2; exit 1; }
# one_case <name in the copy> <case>: what both kinds of case share.
one_case() {
  mkdir -p "$p/evals/$1/graders"
  printf 'schema_version: "1.1"\nname: %s\ncontext:\n  scaffold_script: scaffold.sh\n' "$1" > "$p/evals/$1/case.yaml"
  cp "evals/$2/graders/fixed.md" "$p/evals/$1/graders/"
}
for d in evals/*/; do
  name=$(basename "$d"); [ -f "$d/fix" ] || continue
  fix=$(cat "$d/fix")
  if [ -n "$check" ]; then
    for kind in fix bug; do
      one_case "$name-$kind" "$name"; c="$p/evals/$name-$kind"
      if [ "$kind" = bug ]; then cp "$d/bug.diff" "$c/change.diff"
      else git diff --no-ext-diff "$fix^1" "$fix" -- . ':!docs' > "$c/change.diff"; fi
      # shellcheck disable=SC2016  # the scaffold expands it, not this script
      echo 'cp "$(dirname "$0")/change.diff" .' > "$c/scaffold.sh"
      printf -- '---\nmax_turns: 2\n---\nReply with one word: done\n' > "$c/prompt.md"
    done
  else
    one_case "$name" "$name"; c="$p/evals/$name"
    git archive "$fix^1" | gzip > "$c/base.tgz"
    cp "$d/design.md" evals/shared/scaffold.sh "$c/"
    cp "$d/graders/told.md" evals/shared/ran-tests.md evals/shared/wrote-diff.md "$c/graders/"
    sed "s/@CASE@/$name/g" evals/shared/task.md > "$c/prompt.md"
  fi
done
# macOS: /usr/bin/git only points at the real one, and the pointer fails in the runs' sandbox. The real one runs there.
if [ "$(command -v git)" = /usr/bin/git ] && command -v xcrun >/dev/null; then
  for g in git git-upload-pack git-receive-pack git-upload-archive; do
    # shellcheck disable=SC2016  # the wrapper expands it, not this script
    printf '#!/bin/sh\nexec "%s" "$@"\n' "$(xcrun -f "$g")" > "$p/bin/$g"; chmod +x "$p/bin/$g"
  done
fi
# mktemp: two runs that start in the same second must not share a folder.
mkdir -p evals/results; out=$(mktemp -d "$root/evals/results/$(date +%Y%m%d-%H%M%S)-$arm.XXXXXX")
model=opus; [ -z "$check" ] || model=haiku  # haiku only says "done"; sonnet judges
[ -n "$check" ] || echo "eval.sh: $arm. A task takes 5 to 60 minutes and prints nothing until all end. Result: $out" >&2
# The runs' sandbox lets the agent read each PATH folder. Of those in the home folder, keep only the ones a run needs.
path=""; IFS=: read -ra dirs <<< "$PATH"
for d in "${dirs[@]}"; do
  case "$d" in "$HOME"/*)
    need=""; for tool in claude uv node python3.14 jq; do [ "$(command -v "$tool" || true)" != "$d/$tool" ] || need=1; done
    [ -n "$need" ] || continue ;;
  esac
  path="$path:$d"
done
# env -i: this session's own variables (MUSTER_RELAY, CLAUDE_CODE_*) and any API key must not reach the runs.
rc=0
env -i PATH="$p/bin$path" HOME="$HOME" USER="${USER-}" ${CLAUDE_CONFIG_DIR:+"CLAUDE_CONFIG_DIR=$CLAUDE_CONFIG_DIR"} TERM=dumb nice -n 10 \
  claude plugin eval "$p" --trust-plugin --scaffold --ablation none --threshold 0 --no-publish --model "$model" \
  --judge-model sonnet --output-dir "$out" --json "$out/result.json" --allow-tools Bash Write Edit ${1+"$@"} || rc=$?
[ -s "$out/result.json" ] || { echo "eval.sh: claude plugin eval wrote no result (exit $rc)" >&2; exit "$((rc ? rc : 1))"; }
jq -r 'select(.partial) | "eval.sh: not every run was done: \(.partialReason)"' "$out/result.json" >&2
if [ -n "$check" ]; then
  jq -r '.cases[] | .name as $n | .arms.with[] | (any(.graders[]?; .name == "fixed" and .passed)) as $pass
    | [(if .error == null and (.skippedPaidGraders | not) and any(.graders[]?; .name == "fixed") and $pass == ($n | endswith("-fix")) then "ok" else "WRONG" end), $n,
       (.error // (if $pass then "passed" else "failed" end))] | @tsv' "$out/result.json" | tee "$out/table.tsv"
  if grep -q '^WRONG' "$out/table.tsv" || [ ! -s "$out/table.tsv" ]; then exit 1; fi
  exit "$rc"
fi
jq -r '["TASK", "RUN", "KNOWN BUG", "RAN TESTS", "MINUTES", "COST"], (.cases[] | .name as $n | .arms.with | to_entries[]
  | .key as $i | .value | [.graders[]? | select(.passed) | .name] as $ok
  | [$n, $i + 1,
     (if .error then "error: \(.error)" elif .skippedPaidGraders then "error: not graded, cost ceiling"
      elif $ok | index("wrote-diff") | not then "error: no change.diff"
      elif $ok | index("fixed") then "fixed" elif $ok | index("told") then "reported" else "missed" end),
     (if $ok | index("ran-tests") then "yes" else "no" end),
     ((.durationSeconds // 0) / 60 | round), "$\((.costUsd // 0) * 100 | round / 100)"]) | @tsv' "$out/result.json" |
  tee "$out/table.tsv"
exit "$rc"

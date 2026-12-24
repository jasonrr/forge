#!/usr/bin/env bash
# Checks eval.sh with a stand-in claude: the copy it tests, a step taken out, and the table. Starts no model.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
fail() { echo "eval.test: $1" >&2; exit 1; }
# Every step's patch still applies to the skills as they are.
for patch in "$here"/evals/steps/*.patch; do
  (cd "$here" && git apply --check "$patch") || fail "$patch no longer applies: write it again from the skill as it is now"
done
# A small repository with one case: the fix is its second commit.
r="$t/repo"; mkdir -p "$r/scripts" "$r/hooks" "$r/.claude-plugin" "$r/evals/one/graders" "$r/evals/results/old"
cp "$here/scripts/eval.sh" "$r/scripts/"; cp -R "$here/skills" "$here/multiplexers" "$r/"
cp -R "$here/evals/shared" "$here/evals/steps" "$r/evals/"
cp "$here/.claude-plugin/plugin.json" "$r/.claude-plugin/"; echo : > "$r/hooks/dev-loop.sh"
g() { git -C "$r" -c user.name=t -c user.email=t@example.com "$@"; }
git init -q -b main "$r"; echo old > "$r/code"; g add code; g commit -qm base
echo new > "$r/code"; g commit -qam fix; g rev-parse HEAD > "$r/evals/one/fix"
echo design > "$r/evals/one/design.md"; echo bug > "$r/evals/one/bug.diff"
for name in fixed told; do printf -- '---\ntype: llm\n---\nPASS\n' > "$r/evals/one/graders/$name.md"; done
# The stand-in records its environment and arguments, keeps the plugin copy, and writes the result file it finds in $RESULT.
mkdir "$t/bin"; cat > "$t/bin/claude" <<EOF
#!/usr/bin/env bash
env > "$t/env"; printf '%s\n' "\$@" > "$t/argv"; rm -rf "$t/seen"; cp -R "\$3" "$t/seen"
while [ \$# -gt 0 ]; do [ "\$1" != --json ] || cp "$t/result" "\$2"; shift; done
exit \$(cat "$t/rc")
EOF
chmod +x "$t/bin/claude"; echo 0 > "$t/rc"
run='"durationSeconds":120,"costUsd":2.5'
cat > "$t/result" <<EOF
{"costUsd":10,"partial":false,"cases":[{"name":"one","arms":{"with":[
 {"error":null,$run,"graders":[{"name":"fixed","passed":true},{"name":"told","passed":false},{"name":"wrote-diff","passed":true},{"name":"ran-tests","passed":true}]},
 {"error":null,$run,"graders":[{"name":"fixed","passed":false},{"name":"told","passed":true},{"name":"wrote-diff","passed":true},{"name":"ran-tests","passed":true}]},
 {"error":null,$run,"graders":[{"name":"fixed","passed":false},{"name":"told","passed":false},{"name":"wrote-diff","passed":true},{"name":"ran-tests","passed":false}]},
 {"error":null,$run,"graders":[{"name":"fixed","passed":false},{"name":"told","passed":false},{"name":"wrote-diff","passed":false},{"name":"ran-tests","passed":true}]},
 {"error":"timed out after 3600s",$run,"graders":[{"name":"fixed","passed":false}]}]}}]}
EOF
mkdir -p "$t/home/unused" "$t/home/tools"; mv "$t/bin/claude" "$t/home/tools/"  # claude is in the home folder, as often
ev() { HOME="$t/home" PATH="$t/home/tools:$t/home/unused:$PATH" CLAUDE_CONFIG_DIR="$t/config dir" MUSTER_RELAY=r1 CLAUDE_CODE_SESSION_ID=s1 bash "$r/scripts/eval.sh" "$@"; }
out=$(ev --runs 5) || fail "a good run failed: $out"
for word in fixed reported missed 'error: no change.diff' 'error: timed out after 3600s'; do
  grep -q "$word" <<< "$out" || fail "the table lacks '$word': $out"
done
# The copy: no active hooks, no old results, the files from before the fix, the case's own name in the prompt.
[ "$(jq -r '.hooks // "none"' "$t/seen/.claude-plugin/plugin.json")" = none ] || fail "the copy has active hooks"
[ ! -e "$t/seen/evals/results" ] || fail "old results are in the copy"
[ "$(tar xzOf "$t/seen/evals/one/base.tgz" code)" = old ] || fail "the case does not start before the fix"
grep -q '2026-12-01-one.md' "$t/seen/evals/one/prompt.md" || fail "the prompt does not name the design"
[ ! -e "$t/seen/evals/one/bug.diff" ] || fail "the known bug is in the copy"
check_common() {
  grep -q 'reread the plan yourself' "$t/seen/skills/plan/SKILL.md" || fail "self reread missing"
  grep -q 'muster plan check' "$t/seen/skills/plan/SKILL.md" || fail "plan validation missing"
}
check_common
grep -Fq 'dispatch **one** fresh `sonnet`' "$t/seen/skills/plan/SKILL.md" || fail "combined reviewer missing"
for word in 'Correctness/invariants' 'approved design linked in the plan' 'interruptions, retries and downstream effects' 'setup, action and observable expected result'; do
  grep -Fq "$word" "$t/seen/skills/plan/SKILL.md" || fail "combined reviewer lacks $word"
done
if grep -qE '^(MUSTER_RELAY|CLAUDE_CODE_SESSION_ID)=' "$t/env"; then fail "this session's environment reached the run"; fi
grep -qx "CLAUDE_CONFIG_DIR=$t/config dir" "$t/env" || fail "the login's own folder did not reach the run"
grep -q "^PATH=.*$t/home/tools" "$t/env" || fail "the folder with claude is not on PATH"
if grep -q "^PATH=.*$t/home/unused" "$t/env"; then fail "a home folder that no run needs is on PATH"; fi
grep -qx -- --runs "$t/argv" || fail "options are not passed on"
ls "$r"/evals/results/*-all.*/result.json > /dev/null || fail "the result was not kept"
# Two runs in the same second keep a folder each.
printf '#!/bin/sh\necho 20260101-000000\n' > "$t/home/tools/date"; chmod +x "$t/home/tools/date"
ev > /dev/null; ev > /dev/null; rm "$t/home/tools/date"
[ "$(find "$r/evals/results" -name '20260101-000000-all.*' | wc -l)" -eq 2 ] || fail "two runs in one second shared a folder"
# What counts as a test run.
pattern=$(sed -n "s/^input_match: '\(.*\)'$/\1/p" "$here/evals/shared/ran-tests.md")
ran() { P=$pattern C=$1 node -e 'process.exit(new RegExp(process.env.P).test(process.env.C) ? 0 : 1)'; }
for c in 'bash scripts/test-engine.sh' './scripts/test-engine.sh tests/x.py' 'cd engine && pytest -q' 'uv run pytest' 'node --test home/a.test.js'; do
  ran "$c" || fail "not seen as a test run: $c"
done
for c in 'cat scripts/test-engine.sh' 'grep -n pytest engine/pyproject.toml' 'ls'; do if ran "$c"; then fail "seen as a test run: $c"; fi; done
# Each mode changes only the copy and preserves reread and validation.
ev --with legacy-plan-review > /dev/null
check_common
if grep -Fq 'minimum evidence needed' "$t/seen/skills/plan/SKILL.md"; then fail "combined prompt leaked into legacy trial"; fi
grep -Fq 'dispatch **two** fresh `sonnet`' "$t/seen/skills/plan/SKILL.md" || fail "legacy reviewers missing"
grep -Fq 'Ambiguity (zero-context coder)' "$t/seen/skills/plan/SKILL.md" || fail "legacy ambiguity review missing"
grep -Fq 'Correctness/invariants (adversary)' "$t/seen/skills/plan/SKILL.md" || fail "legacy adversary missing"
ls "$r"/evals/results/*-with-legacy-plan-review.*/result.json > /dev/null || fail "legacy result name missing"
ev --without plan-review > /dev/null
check_common
if grep -q 'fresh `sonnet` subagent' "$t/seen/skills/plan/SKILL.md"; then fail "reviewer still in copy"; fi
cmp -s "$here/skills/plan/SKILL.md" "$r/skills/plan/SKILL.md" || fail "repository skill changed"
ls "$r"/evals/results/*-without-plan-review.*/result.json > /dev/null || fail "result step missing"
for args in '--without nothing' '--with nothing' '--with legacy-plan-review --without plan-review' '--without plan-review --without plan-review' '--check-graders --with legacy-plan-review' '--runs 1 --with legacy-plan-review'; do
  rm -f "$t/argv"
  if ev $args > /dev/null 2>&1; then fail "invalid switches accepted: $args"; fi
  [ ! -e "$t/argv" ] || fail "claude ran with invalid switches: $args"
done
# A stale patch stops either mode before any model runs.
sed 's/dispatch \*\*one\*\*/dispatch **1**/' "$here/skills/plan/SKILL.md" > "$r/skills/plan/SKILL.md"
for args in '--without plan-review' '--with legacy-plan-review'; do
  rm -f "$t/argv"
  if ev $args > /dev/null 2>&1; then fail "stale patch accepted: $args"; fi
  [ ! -e "$t/argv" ] || fail "claude ran after a stale patch"
done
cp "$here/skills/plan/SKILL.md" "$r/skills/plan/SKILL.md"
# The graders' own check: the real fix must pass, the known bug must not.
checked() { printf '{"costUsd":0,"cases":[{"name":"one-fix","arms":{"with":[{"error":null,"graders":[{"name":"fixed","passed":%s}]}]}},{"name":"one-bug","arms":{"with":[{"error":null,"graders":[{"name":"fixed","passed":%s}]}]}}]}' "$1" "$2" > "$t/result"; }
checked true false; ev --check-graders > /dev/null || fail "good graders were refused"
[ "$(tail -1 "$t/seen/evals/one-fix/change.diff")" = +new ] || fail "one-fix does not hold the real fix"
[ "$(cat "$t/seen/evals/one-bug/change.diff")" = bug ] || fail "one-bug does not hold the known bug"
checked true true; if ev --check-graders > /dev/null; then fail "a grader that passes the bug was accepted"; fi
# The tool's own failure is the command's failure.
echo 2 > "$t/rc"; if ev > /dev/null 2>&1; then fail "the tool's exit code was lost"; fi
echo "eval.test: ok"

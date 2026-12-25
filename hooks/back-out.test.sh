#!/usr/bin/env bash
# The back-out of brainstorm, plan and debug, and /forge:pause: the session reaches the main checkout even when
# ExitWorktree does nothing, pause clears the Track label, and the back-out line deletes an empty track branch
# when local main is behind origin/main but keeps a branch with its own commits. Then that a design's mockup folder moves and is committed with it.
# Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$PWD
BACKOUT=(brainstorm plan debug)
FALLBACK='(`ExitWorktree` with `keep`; with no such tool, or when it reports that no worktree session is active, `cd` to the main checkout)'
CLEAR='do the clearing line of your multiplexer file'"'"'s `## Track` when it has that heading'
fail() { echo "back-out.test.sh: $*" >&2; exit 1; }

for name in "${BACKOUT[@]}" pause; do
  f="skills/$name/SKILL.md"
  ! grep -nF -- '`ExitWorktree` with `keep`, or `cd` to it' "$f" || fail "$f: a back-out lacks the fallback for an ExitWorktree that does nothing"
done
for f in skills/pause/SKILL.md skills/plan/SKILL.md; do
  grep -qF -- "$FALLBACK" "$f" || fail "$f does not move back to the main checkout with the fallback"
  grep -qF -- "$CLEAR" "$f" || fail "$f does not clear the Track label"
done
# Plan's Dispatch leaves the worktree: a session that stays on the track shows beside the build agent it started, not above it.
dispatch=$(grep -F -- '- **Dispatch:**' skills/plan/SKILL.md || true)
case "$dispatch" in *"only after the agent started and only when this session was moved into the worktree in this conversation"*"$FALLBACK"*"$CLEAR"*) ;; *) fail "skills/plan/SKILL.md: Dispatch does not move a session it moved in back to the main checkout, after the agent started, and clear the Track label" ;; esac

grep -qF -- "without force" multiplexers/tmux.md || fail "tmux back-out must not force removal"
grep -qF -- "preserve work on any refusal" <(tr "[:upper:]" "[:lower:]" < multiplexers/tmux.md) || fail "tmux back-out must preserve work on refusal"

# The delete line: one form in all three skills, proved in a scratch repo.
line=""
for name in "${BACKOUT[@]}"; do
  f="skills/$name/SKILL.md"
  grep -qF -- "$FALLBACK, $CLEAR" "$f" || fail "$f: the back-out does not move back with the fallback, then clear the Track label"
  got=$(grep -oE -- '`ROOT=[^`]*worktree remove "<that path>"[^`]*`' "$f" | head -1)
  [ -n "$got" ] || fail "$f has no back-out delete line"
  got=${got//fix\/<slug>/<that branch>}
  [ -z "$line" ] || [ "$got" = "$line" ] || fail "$f: the back-out delete line differs from skills/${BACKOUT[0]}/SKILL.md"
  line=$got
done
case "$line" in *" -D "*|*--force*) fail "the back-out delete line uses -D or --force" ;; esac
line=${line#\`}; line=${line%\`}

tmp=$(mktemp -d "${TMPDIR:-/tmp}/back-out.XXXXXX"); trap 'rm -rf "$tmp"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q --bare -b main "$tmp/origin.git"
git clone -q "$tmp/origin.git" "$tmp/main" 2>/dev/null
mkdir -p "$tmp/main/.claude"
printf 'routing: on\n' > "$tmp/main/.claude/dev-loop.md"
reader="$(cd "$(dirname "$REPO/skills/plan/SKILL.md")/../.." && pwd -P)/hooks/dev-loop.sh"
(cd "$tmp/main" && bash "$reader" | grep -qx 'routing: on') || fail "scratch: absolute Forge routing reader did not read checkout"
git -C "$tmp/main" commit -q --allow-empty -m A && git -C "$tmp/main" push -q origin main
git clone -q "$tmp/origin.git" "$tmp/other"
git -C "$tmp/other" commit -q --allow-empty -m B && git -C "$tmp/other" push -q origin main
git -C "$tmp/main" fetch -q origin main
[ "$(git -C "$tmp/main" rev-list --count main..origin/main)" = 1 ] || fail "scratch: local main is not behind origin/main"

backout() { # <branch> <worktree>: run the skills' delete line from the main checkout
  local cmd=${line//<that path>/$2}
  cmd=${cmd//<that branch>/$1}
  (cd "$tmp/main" && bash -c "$cmd") >/dev/null 2>&1 || true
}
git -C "$tmp/main" worktree add -q --no-track -b fix/empty "$tmp/wt-empty" origin/main
backout fix/empty "$tmp/wt-empty"
[ ! -d "$tmp/wt-empty" ] || fail "scratch: the empty worktree was not removed"
! git -C "$tmp/main" rev-parse -q --verify refs/heads/fix/empty >/dev/null || fail "scratch: the empty track branch was kept while local main is behind origin/main"

git -C "$tmp/main" worktree add -q --no-track -b fix/work "$tmp/wt-work" origin/main
git -C "$tmp/wt-work" commit -q --allow-empty -m own
backout fix/work "$tmp/wt-work"
git -C "$tmp/main" rev-parse -q --verify refs/heads/fix/work >/dev/null || fail "scratch: a branch with its own commit was deleted"
[ -z "$(git -C "$tmp/main" config --get branch.fix/work.merge || true)" ] || fail "scratch: the kept branch got an upstream"
echo "back-out.test.sh: OK"

# A design's mockup folder travels with it: plan brings both in, build commits both, start lists only the design.
bring=$(grep -oE -- '`ROOT=[^`]*mkdir -p docs/decisions docs/plans;[^`]*`' skills/plan/SKILL.md | head -1)
list=$(grep -oE -- '`git -c core.quotePath=false diff --name-only[^`]*git -c core.quotePath=false ls-files[^`]*`' skills/start/SKILL.md | head -1)
[ -n "$bring" ] && [ -n "$list" ] || fail "mockup: a command is missing from plan or start"
fill() { local c=${1#\`}; c=${c%\`}; c=${c//<design-file>/d.md}; c=${c//<plan-file>/d.md}; printf '%s' "${c//<design-stem>/d}"; }
mkdir -p "$tmp/main/docs/decisions/d-mockup"
echo design > "$tmp/main/docs/decisions/d.md"
echo '<p>x</p>' > "$tmp/main/docs/decisions/d-mockup/a.html"
echo x > "$tmp/main/docs/decisions/d-mockup/b.md"
git -C "$tmp/main" worktree add -q --no-track -b feat/mock "$tmp/wt-mock" origin/main
(cd "$tmp/wt-mock" && bash -c "$(fill "$bring")")
[ ! -e "$tmp/main/docs/decisions/d.md" ] && [ ! -e "$tmp/main/docs/decisions/d-mockup" ] || fail "mockup: drafts left in the main checkout"
[ "$(cd "$tmp/wt-mock" && bash -c "$(fill "$list")")" = docs/decisions/d.md ] || fail "mockup: start's listing before the commit is not just the design"
(cd "$tmp/wt-mock" && git add docs/decisions/d.md && git add docs/decisions/d-mockup && git commit -qm plan)
[ "$(git -C "$tmp/wt-mock" show --name-only --format= HEAD | sort | tr '\n' ' ')" = "docs/decisions/d-mockup/a.html docs/decisions/d-mockup/b.md docs/decisions/d.md " ] || fail "mockup: the commit lacks a file"
[ "$(cd "$tmp/wt-mock" && bash -c "$(fill "$list")")" = docs/decisions/d.md ] || fail "mockup: start's listing is not just the design"
# git quotes a non-ASCII name unless told not to, and the filter would then drop the design.
git -C "$tmp/wt-mock" config core.quotePath true
echo '# é' > "$tmp/wt-mock/docs/decisions/é.md"
(cd "$tmp/wt-mock" && bash -c "$(fill "$list")") | grep -qx 'docs/decisions/é.md' || fail "mockup: start's listing drops a non-ASCII design"
echo "back-out.test.sh: mockup OK"

# Every finished-track check must reject an explicitly partial engine response in its first projection.
for skill in start debug brainstorm plan; do
  filter=$(sed -n "s/.*jq -r --arg w .* --arg b .* '\(if .* end\)' 2>\/dev\/null.*/\1/p" "skills/$skill/SKILL.md")
  [ -n "$filter" ] || fail "$skill: missing completeness projection"
  [ "$(printf '%s\n' '{"complete":false,"runs":[]}' | jq -r --arg w /tree --arg b branch "$filter")" = incomplete ] || fail "$skill: partial scan accepted"
  [ -z "$(printf '%s\n' '{"complete":true,"runs":[]}' | jq -r --arg w /tree --arg b branch "$filter")" ] || fail "$skill: complete scan rejected"
  [ -z "$(printf '%s\n' '{"runs":[]}' | jq -r --arg w /tree --arg b branch "$filter")" ] || fail "$skill: older status rejected"
  grep -Fq "If it prints \`incomplete\`, stop" "skills/$skill/SKILL.md" || fail "$skill: no incomplete stop"
done

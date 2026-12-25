#!/usr/bin/env bash
# Runs session-start.sh against temp repos: new name, old name, routing off, no file,
# new name unreadable (must not fall through to the old one), and via a symlink.
# Then checks pi/extensions/routing.ts agrees with the hook on the same repos.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
run() { CLAUDE_PROJECT_DIR="$1" bash "$here/session-start.sh"; }
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; export GIT_CEILING_DIRECTORIES="$t"; trap 'chmod -R u+rwx "$t"; rm -rf "$t"' EXIT
mkdir -p "$t/new/.claude" "$t/old/.claude" "$t/off/.claude" "$t/none" "$t/locked/.claude"
printf '# dev loop\nrouting: on\n' > "$t/new/.claude/dev-loop.md"
printf '# dev loop\nrouting: on\n' > "$t/old/.claude/tally-dev-loop.md"
printf '# dev loop\nrouting: off\n' > "$t/off/.claude/dev-loop.md"
printf 'routing: on\n' > "$t/locked/.claude/dev-loop.md"; chmod 000 "$t/locked/.claude/dev-loop.md"
printf 'routing: on\n' > "$t/locked/.claude/tally-dev-loop.md"
printf 'routing: on\ntracking: off\n' > "$t/new/.claude/dev-loop.md"
run "$t/new" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
printf 'routing: off\ntracking: on\n' > "$t/off/.claude/dev-loop.md"
[ -z "$(run "$t/off")" ] || { echo "tracking enabled routing context"; exit 1; }
run "$t/new" | jq -e '.hookSpecificOutput.additionalContext | test("/forge:plan") and test("<dev-loop>") and (test("tally") | not)' >/dev/null
run "$t/new" | jq -e '.hookSpecificOutput.additionalContext | test("question dialog tool")' >/dev/null
run "$t/new" | jq -e '.hookSpecificOutput.additionalContext | test("/forge:terminal") and test("sudo -n")' >/dev/null
run "$t/old" | jq -e '.hookSpecificOutput.additionalContext | test("/forge:build")' >/dev/null
[ -z "$(run "$t/off")" ]
[ -z "$(run "$t/none")" ]
[ -z "$(run "$t/locked")" ]
ln -s "$here/session-start.sh" "$t/link.sh"
CLAUDE_PROJECT_DIR="$t/new" bash "$t/link.sh" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
# No CLAUDE_PROJECT_DIR (Codex, pi): config at the git root is found from a subdirectory,
# and a subdirectory's own config wins over the root's.
mkdir -p "$t/blocked/.claude"; printf 'routing: on\n' > "$t/blocked/.claude/dev-loop.md"; chmod 000 "$t/blocked/.claude"
[ -z "$(run "$t/blocked")" ]
# Unsearchable .claude in a subdir is skipped like a missing file: the git root's config decides.
mkdir -p "$t/blk2/.claude" "$t/blk2/s/.claude"; git -C "$t/blk2" init -q
printf 'routing: on\n' > "$t/blk2/.claude/dev-loop.md"; chmod 000 "$t/blk2/s/.claude"
(cd "$t/blk2/s" && env -u CLAUDE_PROJECT_DIR bash "$here/session-start.sh") | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
mkdir -p "$t/gitrepo/.claude" "$t/gitrepo/a/b" "$t/nested/.claude" "$t/nested/sub/.claude"
git -C "$t/gitrepo" init -q; git -C "$t/nested" init -q
printf 'routing: on\n' > "$t/gitrepo/.claude/dev-loop.md"
printf 'routing: off\n' > "$t/nested/.claude/dev-loop.md"
printf 'routing: on\n' > "$t/nested/sub/.claude/dev-loop.md"
(cd "$t/gitrepo/a/b" && env -u CLAUDE_PROJECT_DIR bash "$here/session-start.sh") | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
(cd "$t/nested/sub" && env -u CLAUDE_PROJECT_DIR bash "$here/session-start.sh") | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
[ -z "$(cd "$t/nested" && env -u CLAUDE_PROJECT_DIR bash "$here/session-start.sh")" ]
# A repo dir whose name ends in a space: the hook's $(...) keeps it, so routing.ts must too.
mkdir -p "$t/sp /.claude" "$t/sp /a"; git -C "$t/sp " init -q
printf 'routing: on\n' > "$t/sp /.claude/dev-loop.md"
(cd "$t/sp /a" && env -u CLAUDE_PROJECT_DIR bash "$here/session-start.sh") | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
# The mode line (docs/decisions/2026-12-01-decide-together.md): after the block, only for mode: auto or yolo, only while routing is on.
mkdir -p "$t/auto/.claude" "$t/yolo/.claude" "$t/bad/.claude" "$t/offauto/.claude"
printf 'routing: on\nmode: auto\n' > "$t/auto/.claude/dev-loop.md"
printf 'routing: on\nmode: yolo\n' > "$t/yolo/.claude/dev-loop.md"
printf 'routing: on\nmode: always\n' > "$t/bad/.claude/dev-loop.md"
printf 'routing: off\nmode: auto\n' > "$t/offauto/.claude/dev-loop.md"
run "$t/auto" | jq -e '.hookSpecificOutput.additionalContext | test("</dev-loop>\nThis repository.s mode is auto[.]\n$")' >/dev/null
run "$t/yolo" | jq -e '.hookSpecificOutput.additionalContext | test("</dev-loop>\nThis repository.s mode is yolo[.]\n$")' >/dev/null
run "$t/bad" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>") and (test("This repository.s mode") | not)' >/dev/null
run "$t/new" | jq -e '.hookSpecificOutput.additionalContext | test("This repository.s mode") | not' >/dev/null
[ -z "$(run "$t/offauto")" ]
# The mode is main's, never the branch's own (issue 191): a tracked file's line as origin/main has it, else the main checkout's untracked file.
g="git -c user.name=t -c user.email=t@t -c commit.gpgsign=false"; o="$t/own"; mkdir -p "$o/.claude"; git -C "$o" init -q -b main
lv() { (cd "$1" && bash "$here/dev-loop.sh" | sed -n 's/^mode: //p'); }
printf 'routing: on\nmode: auto\n' > "$o/.claude/dev-loop.md"
$g -C "$o" add -f .claude; $g -C "$o" commit -qm a; git -C "$o" update-ref refs/remotes/origin/main HEAD
git -C "$o" worktree add -q -b raise "$t/raise"; printf 'routing: on\nmode: yolo\n' > "$t/raise/.claude/dev-loop.md"
$g -C "$t/raise" commit -qam b
[ "$(lv "$t/raise")" = auto ]; [ "$(lv "$t/raise/.claude")" = auto ]
run "$t/raise" | jq -e '.hookSpecificOutput.additionalContext | test("mode is auto[.]")' >/dev/null
$g -C "$o" rm -q --cached .claude/dev-loop.md; $g -C "$o" commit -qm c; git -C "$o" update-ref refs/remotes/origin/main HEAD
printf 'mode: ask\n' > "$o/.claude/dev-loop.md"
[ "$(lv "$t/raise")" = ask ]   # main has no tracked file: the main checkout's own
rm "$o/.claude/dev-loop.md"; [ -z "$(lv "$t/raise")" ]
git -C "$t/raise" checkout -q --detach; git -C "$o" checkout -q raise
[ -z "$(lv "$o")" ]   # the branch is checked out in the main checkout: its tracked file still does not count
# No remote: the local main decides, and a branch open in the main checkout still does not.
n="$t/noremote"; mkdir -p "$n/.claude" "$n/sub/.claude"; git -C "$n" init -q -b main; printf 'mode: ask\n' > "$n/.claude/dev-loop.md"
printf 'mode: auto\n' > "$n/sub/.claude/dev-loop.md"; $g -C "$n" add -f .; $g -C "$n" commit -qm a
git -C "$n" checkout -q -b up; printf 'mode: yolo\n' > "$n/.claude/dev-loop.md"; $g -C "$n" commit -qam b
[ "$(lv "$n")" = ask ]; [ "$(lv "$n/sub")" = auto ]
c="$t/case"; git init -q -b main "$c"; $g -C "$c" commit -q --allow-empty -m a; git -C "$c" checkout -q -b up
mkdir "$c/.Claude"; printf 'mode: yolo\n' > "$c/.Claude/dev-loop.md"; $g -C "$c" add -f .Claude; $g -C "$c" commit -qm b
[ -z "$(lv "$c")" ]   # macOS opens .Claude as .claude
# A link on main that stays inside the repository is followed (issue 224); CRLF reads as LF everywhere (issue 192).
k="$t/link"; git init -q -b main "$k"; mkdir "$k/.claude" "$k/shared"; printf 'routing: on\r\nmode: auto\r\n' > "$k/shared/d.md"
ln -s ../shared/d.md "$k/.claude/dev-loop.md"; $g -C "$k" add -f .; $g -C "$k" commit -qm a
[ "$(lv "$k")" = auto ]
run "$k" | jq -e '.hookSpecificOutput.additionalContext | test("mode is auto[.]")' >/dev/null
# Every setting is main's: a branch can switch routing neither on nor off, and a linked worktree gets the main checkout's untracked file.
w="$t/wt"; git init -q -b main "$w"; $g -C "$w" commit -q --allow-empty -m a; mkdir "$w/.claude"; printf 'routing: on\n' > "$w/.claude/dev-loop.md"
git -C "$w" worktree add -q -b side "$t/side"
run "$t/side" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
# A byte that is not UTF-8 cuts nothing off.
b="$t/bytes"; mkdir -p "$b/.claude"; printf 'note: caf\351\nmode: auto\n' > "$b/.claude/dev-loop.md"
[ "$(cd "$b" && LC_ALL=en_US.UTF-8 bash "$here/dev-loop.sh" | LC_ALL=C sed -n 's/^mode: //p')" = auto ]
# Home sends the script's text to another machine.
[ "$(cd "$k" && bash -c "$(cat "$here/dev-loop.sh")" | sed -n 's/^mode: //p')" = auto ]
# A remote nothing was fetched from yet: the local main still decides.
git -C "$k" remote add origin /nowhere; [ "$(lv "$k")" = auto ]
# The main remote is named upstream (issue 266): its main decides. A remote with any other name never does: it can be a contributor's fork, or a place the branch was pushed to.
u="$t/upstream"; git init -q -b main "$u"; mkdir "$u/.claude"; printf 'mode: auto\n' > "$u/.claude/dev-loop.md"; $g -C "$u" add -f .; $g -C "$u" commit -qm a
git -C "$u" remote add upstream /nowhere; git -C "$u" update-ref refs/remotes/upstream/main HEAD; git -C "$u" checkout -q -b up
printf 'mode: yolo\n' > "$u/.claude/dev-loop.md"; $g -C "$u" commit -qam b
[ "$(lv "$u")" = auto ]
[ "$(cd "$u" && bash "$here/dev-loop.sh" --source)" = "refs/remotes/upstream/main:.claude/dev-loop.md" ]
[ "$(cd "$u" && bash "$here/dev-loop.sh" --base)" = "refs/remotes/upstream/main" ]
git -C "$u" remote rename upstream contrib; for x in $(git -C "$u" for-each-ref --format='%(refname)' refs/remotes/upstream); do git -C "$u" update-ref -d "$x"; done
git -C "$u" update-ref refs/remotes/contrib/main HEAD; [ -z "$(lv "$u")" ]
# No remote and a main branch with another name: init.defaultBranch names it.
r="$t/trunk"; git init -q -b trunk "$r"; mkdir "$r/.claude"; printf 'mode: auto\n' > "$r/.claude/dev-loop.md"; $g -C "$r" add -f .; $g -C "$r" commit -qm a
git -C "$r" config init.defaultBranch trunk; git -C "$r" checkout -q -b up; printf 'mode: yolo\n' > "$r/.claude/dev-loop.md"; $g -C "$r" commit -qam b
[ "$(lv "$r")" = auto ]
# Only "no repository here" reads the folder's own file (issue 268): not a checkout git refuses, nor a worktree whose repository is gone.
[ -z "$(export GIT_TEST_ASSUME_DIFFERENT_OWNER=1 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1; lv "$t/raise")" ]
gone="$t/gone"; mkdir -p "$gone/.claude"; echo "gitdir: $t/nowhere" > "$gone/.git"; printf 'mode: yolo\n' > "$gone/.claude/dev-loop.md"
[ -z "$(lv "$gone")" ]
# A submodule's git folder is elsewhere: its own untracked file still counts.
sm="$t/super"; git init -q -b main "$sm"; $g -C "$sm" -c protocol.file.allow=always submodule --quiet add "$w" sub; mkdir -p "$sm/sub/.claude"; printf 'mode: auto\n' > "$sm/sub/.claude/dev-loop.md"
[ "$(lv "$sm/sub")" = auto ]
node --experimental-strip-types --no-warnings --input-type=module -e '
const { devLoop, routingOn, modeLine } = await import(process.argv[1]);
const at = (d) => devLoop(`${process.argv[2]}/${d}`);
if (modeLine(at("own")) !== "") throw new Error("routing.ts takes the branch mode");
const lv = ["auto", "yolo", "bad", "new"].map((d) => modeLine(at(d)));
if (lv.join("|") !== "This repository\x27s mode is auto.|This repository\x27s mode is yolo.||") throw new Error(`routing.ts mode line disagrees with hook: ${lv}`);
const got = ["new", "old", "off", "none", "locked", "gitrepo/a/b", "nested/sub", "nested", "blocked", "blk2/s", "sp /a"].map((d) => routingOn(at(d)));
if (got.join() !== "true,true,false,false,false,true,true,false,false,true,true") throw new Error(`routing.ts disagrees with hook: ${got}`);
' "file://$here/../pi/extensions/routing.ts" "$t"
# No HOME: routing still prints.
env -u HOME CLAUDE_PROJECT_DIR="$t/new" bash "$here/session-start.sh" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
# The show watcher moved to jasonrr/show (its session.start handler starts it): a leftover watch-on file starts no node here.
fake="$t/fakebin"; mkdir -p "$fake" "$t/show"; touch "$t/show/watch-on"
printf '#!/bin/sh\necho "$@" >> "%s/node.log"\n' "$fake" > "$fake/node"; chmod +x "$fake/node"
plain="$t/plain"; mkdir -p "$plain"
[ -z "$(FORGE_SHOW_DIR="$t/show" PATH="$fake:$PATH" CLAUDE_PROJECT_DIR="$plain" bash "$here/session-start.sh")" ]
sleep 1
[ ! -e "$fake/node.log" ]
echo "session-start.test.sh: OK"

#!/usr/bin/env bash
# pr-tasks.sh with a fake gh that prints its agent hint on stderr: the hint never reaches the pull request body. Run from anywhere.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
fail() { echo "pr-tasks.test.sh: $*" >&2; exit 1; }
t=$(mktemp -d "${TMPDIR:-/tmp}/pr-tasks.XXXXXX"); trap 'rm -rf "$t"' EXIT
mkdir "$t/bin"; git init -q -b fix/x "$t/repo"; cd "$t/repo"
git -c user.name=t -c user.email=t@t commit -q --allow-empty -m a
cat > "$t/bin/gh" <<'EOF'
#!/usr/bin/env bash
echo "hint: if you need to wait for this pull request, use gh event listen" >&2
case "$1 $2" in
  "pr list") [ ! -f "$T/fail" ] || exit 1; [ "$3 $4 $5 $6" = "--head fix/x --state open" ] || exit 9; cat "$T/list" ;;
  "pr edit") [ "$3 $4 $5" = "7 --body-file -" ] || exit 9; cat > "$T/written" ;;
  *) exit 9 ;;
esac
EOF
chmod +x "$t/bin/gh"; export T="$t" PATH="$t/bin:$PATH"
run() { rm -f "$t/written"; bash "$here/pr-tasks.sh" "$@" > "$t/out" 2>&1; } # merged, as an agent's shell tool does
body() { jq -n --arg b "$1" '[{number: 9, body: "- [ ] T2 — a fork", isCrossRepository: true, headRefOid: "f00d"}, {number: 7, body: $b, isCrossRepository: false, headRefOid: "beef"}]' > "$t/list"; }
refused() { ! run "$@" || fail "$*: not refused"; [ ! -e "$t/written" ] || fail "$*: a refused tick wrote the body"; }

old=$'Plan: docs/plans/a.md\n\n- [x] T1 — one\n- [ ] T2 — two `a` $b & \\n\n- [ ] T12 — twelve\n\nText.'
body "$old"
run tick 2 || fail "tick 2 failed: $(cat "$t/out")"
[ "$(cat "$t/written")" = "${old/- \[ \] T2 /- [x] T2 }" ] || fail "tick 2 wrote: $(cat "$t/written")"
run || fail "the list failed"
[ "$(grep '^- ' "$t/out")" = "$(grep '^- \[ \]' <<< "$old")" ] || fail "the list printed: $(cat "$t/out")"
run tick 1 && [ ! -e "$t/written" ] || fail "a ticked box was written again"
refused tick 3
refused tick
refused tick T2
refused tock 2
body $'- [x] T1 — one'; run || fail "an all-ticked list failed"
! grep -q '^- ' "$t/out" || fail "an all-ticked list printed a box"
body ''; refused tick 1; refused
echo '[]' > "$t/list"; refused tick 1; refused
fork() { jq -n --arg o "$1" '[{number: 7, body: "- [ ] T2 — a fork", isCrossRepository: true, headRefOid: $o}]' > "$t/list"; }
fork 0123456789012345678901234567890123456789; refused tick 2; refused
fork "$(git rev-parse HEAD)"; run tick 2 && [ "$(cat "$t/written")" = '- [x] T2 — a fork' ] || fail "a pull request from the person's own fork was not ticked: $(cat "$t/out")"
echo 'hint: on stdout' > "$t/list"; refused tick 1
grep -q 'jq could not read' "$t/out" || fail "an unreadable answer is not named: $(cat "$t/out")"
body "$old"; touch "$t/fail"; refused tick 2; refused

# No skill writes a body itself: the read before it is what let the hint in.
! grep -n 'gh pr edit' "$here"/../skills/*/SKILL.md || fail "a skill edits a pull request body itself: use hooks/pr-tasks.sh"
echo "pr-tasks.test.sh: OK"

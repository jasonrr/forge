#!/usr/bin/env bash
# web-home.sh opens the right web Home page for the folder it runs in: a stand-in terminal-browser prints what it was given.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/forge-keys.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/plain"
cat >"$tmp/bin/terminal-browser" <<'EOF'
#!/usr/bin/env bash
echo "${PIXEL_SKIP_GRAPHICS_CHECK:-unset} $*"
EOF
chmod +x "$tmp/bin/terminal-browser"
git init -q "$tmp/my répo"
git -C "$tmp/my répo" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$tmp/my répo" worktree add -q -b feat/x "$tmp/wt"
git clone -q --bare "$tmp/my répo" "$tmp/bare.git"
git -C "$tmp/bare.git" worktree add -q -b feat/y "$tmp/bare-wt"
root="$(cd "$tmp/wt" && git rev-parse --path-format=absolute --git-common-dir)"; root="${root%/.git}"
wt="$(cd "$tmp/wt" && git rev-parse --show-toplevel)"
enc() { node -e 'process.stdout.write(encodeURIComponent(process.argv[1]).replace(/%2F/g, "/").replace(/[!\x27()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase()))' "$1"; }
check() { # name, folder, page, expected path after the address
  local got
  got="$(cd "$2" && GIT_CEILING_DIRECTORIES="$tmp" PATH="$tmp/bin:$PATH" bash "$here/web-home.sh" http://127.0.0.1:8801// "$3" </dev/null)"
  [ "$got" = "1 open http://127.0.0.1:8801$4" ] || { echo "FAIL $1: $got" >&2; exit 1; }
  echo "ok $1"
}
# The repository's name has a space and a non-ASCII letter: both must be encoded as UTF-8 bytes.
check home-in-repo "$tmp/my répo" home "/?repo=$(enc "$root")&in=herdr"
check start-in-repo "$tmp/my répo" start "/start?repo=$(enc "$root")&in=herdr"
check track-in-worktree "$tmp/wt" track "/track?repo=$(enc "$root")&path=$(enc "$wt")&in=herdr"
check track-in-main-checkout "$tmp/my répo" track "/?repo=$(enc "$root")&in=herdr"
check track-in-bare-worktree "$tmp/bare-wt" track "/track?repo=$(enc "$(cd "$tmp/bare.git" && pwd -P)")&path=$(enc "$(cd "$tmp/bare-wt" && pwd -P)")&in=herdr"
check home-outside-git "$tmp/plain" home "/?in=herdr"
check start-outside-git "$tmp/plain" start "/start?in=herdr"
check track-outside-git "$tmp/plain" track "/?in=herdr"
if (cd "$tmp/plain" && PATH="$tmp/bin:$PATH" bash "$here/web-home.sh" http://127.0.0.1:8801 bogus </dev/null 2>/dev/null); then echo "FAIL bad-page: exit 0" >&2; exit 1; fi
echo "ok bad-page"

# Plan: the forge keys in Herdr open web Home

Goal: `cmd-shift-h`, `cmd-shift-n` and `cmd-shift-j` open web Home (Home, Start, the track page) in terminal-browser in a new pane on the right, in place of native Home.

**Design:** `docs/decisions/2026-12-15-forge-keys-web-home.md`

Branch: `feat/p2-the-forge-keys-in-herdr-cmd-shift-h-c`

Whole-feature verify: `bash scripts/web-home.test.sh && bash scripts/install-herdr-mod.test.sh`

Followed: `scripts/install-herdr-mod.sh` (its `want`/`old` rule: replace only forge's own bindings), `scripts/install-herdr-mod.test.sh` (scratch Herdr home, `check` helper), `scripts/install-home.sh` (default port 8801, tailnet port + 1), `home/server.js` routes `/`, `/start`, `/track?repo=&path=` (an unknown track redirects to Home with `gone=1`), `docs/learnings.md` line 978 (`PIXEL_SKIP_GRAPHICS_CHECK=1` in a new Herdr pane).

## Task 1

**`scripts/web-home.sh`: open the right web Home page for the pane's folder**

- **Exists because:** a key's action is fixed text; the track page needs the folder the pane starts in, and that is only known when the pane runs.
- **Model:** sonnet
- **Files:** new `scripts/web-home.sh`, new `scripts/web-home.test.sh`, `.github/workflows/ci.yml` (one line), `AGENTS.md` (one word list).
- **terminal-browser:** `terminal-browser open [url]` opens the browser in the current pane (checked against `terminal-browser open --help`; `--split` is not used, it needs the Ghostty app).
- **Interface given to Task 2:** `bash <checkout>/scripts/web-home.sh <address> home|start|track`. It `exec`s `terminal-browser open <address-without-trailing-slash><path>` with `PIXEL_SKIP_GRAPHICS_CHECK=1` in the environment. Bad arguments or no `terminal-browser`: it prints `web-home: <why>` on stderr, waits for Enter (so the pane does not vanish silently) and exits 1.

Steps, test first:

1. Write `scripts/web-home.test.sh` exactly:

```bash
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
root="$(cd "$tmp/wt" && dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
wt="$(cd "$tmp/wt" && git rev-parse --show-toplevel)"
enc() { node -e 'process.stdout.write(encodeURIComponent(process.argv[1]).replace(/%2F/g, "/").replace(/[!\x27()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase()))' "$1"; }
check() { # name, folder, page, expected path after the address
  local got
  got="$(cd "$2" && GIT_CEILING_DIRECTORIES="$tmp" PATH="$tmp/bin:$PATH" bash "$here/web-home.sh" http://127.0.0.1:8801/ "$3" </dev/null)"
  [ "$got" = "1 open http://127.0.0.1:8801$4" ] || { echo "FAIL $1: $got" >&2; exit 1; }
  echo "ok $1"
}
# The repository's name has a space and a non-ASCII letter: both must be encoded as UTF-8 bytes.
check home-in-repo "$tmp/my répo" home "/?repo=$(enc "$root")"
check start-in-repo "$tmp/my répo" start "/start?repo=$(enc "$root")"
check track-in-worktree "$tmp/wt" track "/track?repo=$(enc "$root")&path=$(enc "$wt")"
check track-in-main-checkout "$tmp/my répo" track "/?repo=$(enc "$root")"
check home-outside-git "$tmp/plain" home "/"
check start-outside-git "$tmp/plain" start "/start"
check track-outside-git "$tmp/plain" track "/"
if (cd "$tmp/plain" && PATH="$tmp/bin:$PATH" bash "$here/web-home.sh" http://127.0.0.1:8801 bogus </dev/null 2>/dev/null); then echo "FAIL bad-page: exit 0" >&2; exit 1; fi
echo "ok bad-page"
```

Run `bash scripts/web-home.test.sh`: it fails (no `web-home.sh`).

2. Write `scripts/web-home.sh` exactly, then `chmod +x scripts/web-home.sh scripts/web-home.test.sh`:

```bash
#!/usr/bin/env bash
# Opens web Home in terminal-browser in this pane, on the page for the folder the pane started in.
# The forge keys in Herdr run it (scripts/install-herdr-mod.sh writes them). usage: web-home.sh <address> home|start|track
set -uo pipefail
PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin" # a key's pane may start with a short PATH
die() { echo "web-home: $1" >&2; read -r -p "Press Enter to close. " _ || true; exit 1; }
[ $# -eq 2 ] || die "usage: web-home.sh <address> home|start|track"
url="${1%/}" page="$2"
# enc walks bytes (LC_ALL=C, only inside it, so terminal-browser keeps the person's locale); "& 255" because bash 3.2 sign-extends a byte over 0x7F
enc() { local LC_ALL=C s="$1" out="" c i n; for ((i = 0; i < ${#s}; i++)); do c="${s:i:1}"; case "$c" in [A-Za-z0-9._~/-]) out+="$c" ;; *) printf -v n '%d' "'$c"; printf -v c '%%%02X' $((n & 255)); out+="$c" ;; esac; done; printf '%s' "$out"; }
root="" here=""
if common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then root="$(dirname "$common")"; here="$(git rev-parse --show-toplevel 2>/dev/null)"; fi
repo=""; [ -z "$root" ] || repo="?repo=$(enc "$root")"
case "$page" in
  home) path="/$repo" ;;
  start) path="/start$repo" ;;
  track) if [ -n "$here" ] && [ "$here" != "$root" ]; then path="/track?repo=$(enc "$root")&path=$(enc "$here")"; else path="/$repo"; fi ;;
  *) die "unknown page '$page' (home, start or track)" ;;
esac
tb="$(command -v terminal-browser)" || die "terminal-browser not found on PATH"
export PIXEL_SKIP_GRAPHICS_CHECK=1 # a new Herdr terminal answers the graphics check "no" at first (docs/learnings.md)
exec "$tb" open "$url$path"
```

3. In `.github/workflows/ci.yml`, add `      - run: bash scripts/web-home.test.sh` on the line right after `      - run: bash scripts/install-herdr-mod.test.sh`.
4. In `AGENTS.md`, in the sentence starting `Script tests:`, add `` `bash scripts/web-home.test.sh`, `` right after `` `bash scripts/install-herdr-mod.test.sh`, ``.

**Verify:** `bash scripts/web-home.test.sh`

## Task 2

**`scripts/install-herdr-mod.sh` writes the web Home keys**

- **Exists because:** the keys in `keys.json` are what a person presses; without this they still open native Home.
- **Model:** sonnet
- **Files:** `scripts/install-herdr-mod.sh`, `scripts/install-herdr-mod.test.sh`, `README.md` (line 59).
- **Interface taken from Task 1:** `scripts/web-home.sh` exists beside `install-herdr-mod.sh`; its arguments are `<address> home|start|track`.

Steps, test first:

1. Replace `scripts/install-herdr-mod.test.sh` whole with:

```bash
#!/usr/bin/env bash
# The keys install-herdr-mod.sh writes, in a scratch Herdr home: new ones, its own older bindings, and a binding of the person's.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/forge-keys.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
web() { printf '{"command":"pane.split","args":{"direction":"right","argv":["/bin/bash","%s","%s","%s"]}}' "$here/web-home.sh" "$1" "$2"; }
native() { printf '{"command":"pane.split","args":{"direction":"right","mod":"forge","props":{"view":"%s"}}}' "$1"; }
tab='{"command":"tab.new","args":{"name":"Forge","mod":"forge","props":{"view":"home"}}}'
local_url=http://127.0.0.1:8801
check() { # name, keys.json before, key, that key after, then install-herdr-mod.sh arguments
  local name="$1" before="$2" key="$3" want="$4" app="$tmp/$1" got; shift 4
  mkdir -p "$app"; printf '%s' "$before" >"$app/keys.json"
  HERDR_APP_HOME="$app" bash "$here/install-herdr-mod.sh" "$@" >/dev/null
  got="$(node -p 'JSON.stringify(JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")).global[process.argv[2]])' "$app/keys.json" "$key")"
  [ "$got" = "$want" ] || { echo "FAIL $name: $got" >&2; exit 1; }
  echo "ok $name"
}
check new-home '{}' cmd-shift-h "$(web "$local_url" home)"
check new-start '{}' cmd-shift-n "$(web "$local_url" start)"
check new-track '{}' cmd-shift-j "$(web "$local_url" track)"
check native-home "{\"global\":{\"cmd-shift-h\":$(native home)}}" cmd-shift-h "$(web "$local_url" home)"
check native-start '{"global":{"cmd-shift-n":"mod.open:forge"}}' cmd-shift-n "$(web "$local_url" start)"
check native-track "{\"global\":{\"cmd-shift-j\":$(native track)}}" cmd-shift-j "$(web "$local_url" track)"
check old-forge-tab "{\"global\":{\"cmd-shift-h\":$tab}}" cmd-shift-h "$(web "$local_url" home)"
# Herdr can write keys.json back with its names sorted.
check old-forge-tab-sorted '{"global":{"cmd-shift-h":{"args":{"mod":"forge","name":"Forge","props":{"view":"home"}},"command":"tab.new"}}}' cmd-shift-h "$(web "$local_url" home)"
check already-web "{\"global\":{\"cmd-shift-h\":$(web "$local_url" home)}}" cmd-shift-h "$(web "$local_url" home)"
check other-url "{\"global\":{\"cmd-shift-h\":$(web http://old:1 home)}}" cmd-shift-h "$(web https://box.example.ts.net:8802 home)" --home-url https://box.example.ts.net:8802
check moved-checkout '{"global":{"cmd-shift-j":{"command":"pane.split","args":{"direction":"right","argv":["/bin/bash","/old/checkout/scripts/web-home.sh","http://127.0.0.1:8801","track"]}}}}' cmd-shift-j "$(web "$local_url" track)"
check own-binding '{"global":{"cmd-shift-h":"app.hide"}}' cmd-shift-h '"app.hide"'
check own-split '{"global":{"cmd-shift-j":{"command":"pane.split","args":{"direction":"down"}}}}' cmd-shift-j '{"command":"pane.split","args":{"direction":"down"}}'
if HERDR_APP_HOME="$tmp/bad-url" bash "$here/install-herdr-mod.sh" --home-url not-a-url >/dev/null 2>&1; then echo "FAIL bad-url: exit 0" >&2; exit 1; fi
[ ! -e "$tmp/bad-url" ] || { echo "FAIL bad-url: it made $tmp/bad-url" >&2; exit 1; }
echo "ok bad-url"
```

Run `bash scripts/install-herdr-mod.test.sh`: it fails at `new-home`.

2. In `scripts/install-herdr-mod.sh`:
   - Replace the two lines `watch=` and `case "${1:-}" in … esac` with:

```bash
usage() { echo "usage: install-herdr-mod.sh [--watch] [--home-url <web Home address>]" >&2; exit 2; }
watch= home_url=http://127.0.0.1:8801 # web Home on this machine (scripts/install-home.sh); from another machine, its tailnet address
while [ $# -gt 0 ]; do
  case "$1" in
    --watch) watch=1; shift ;;
    --home-url) [ $# -ge 2 ] || usage; home_url="$2"; shift 2 ;;
    *) usage ;;
  esac
done
[[ "$home_url" =~ ^https?://[^[:space:]]+$ ]] || usage
```

   - In the header comment (line 3), change `Also adds Forge keys to keys.json` to `Also adds the Forge keys (web Home in terminal-browser, through scripts/web-home.sh) to keys.json`.
   - Change `node - "$app" <<'EOF'` to `node - "$app" "$(cd "$(dirname "$0")" && pwd)/web-home.sh" "$home_url" <<'EOF'`.
   - In the node program, replace the first line's `app = process.argv[2]` with `[app, script, url] = process.argv.slice(2)` (the line becomes `const fs = require("fs"), path = require("path"), { isDeepStrictEqual: same } = require("util"), [app, script, url] = process.argv.slice(2), f = path.join(app, "keys.json");`), and replace the `want` and `old` blocks (from `const want = {` through the `const old = …;` line) with:

```js
const web = (page) => ({ command: "pane.split", args: { direction: "right", argv: ["/bin/bash", script, url, page] } });
const want = { "cmd-shift-h": web("home"), "cmd-shift-n": web("start"), "cmd-shift-j": web("track") };
// What earlier versions of this script bound: ours, so it is replaced. Any other binding is the person's.
const native = (view) => ({ command: "pane.split", args: { direction: "right", mod: "forge", props: { view } } });
const old = {
  "cmd-shift-h": [native("home"), { command: "tab.new", args: { name: "Forge", mod: "forge", props: { view: "home" } } }],
  "cmd-shift-n": ["mod.open:forge"],
  "cmd-shift-j": [native("track")],
};
// A web-home.sh key is ours whatever its address or checkout, so a rerun with another --home-url replaces it.
const ours = (key, v) => old[key].some((o) => same(v, o)) || (v?.command === "pane.split" && typeof v.args?.argv?.[1] === "string" && v.args.argv[1].endsWith("/scripts/web-home.sh"));
```

   - In the loop, change `if (key in g && !same(g[key], old[key]))` to `if (key in g && !ours(key, g[key]))`.
   - Change the success message to: `` console.log(`install-herdr-mod: added Forge keys (cmd-shift-h web Home, cmd-shift-n Start, cmd-shift-j track page, at ${url}). keys.json is now yours: new Herdr default shortcuts won't arrive automatically.`); ``
3. In `README.md` line 59, replace `adds ⌘⇧H (Home, in a pane on the right), ⌘⇧N (Start work) and ⌘⇧J (track pane) to `keys.json` without replacing a binding you already have (only its own earlier ⌘⇧H, which opened a tab)` with `adds ⌘⇧H (web Home), ⌘⇧N (Start work) and ⌘⇧J (the track page of the folder you are in), each in terminal-browser in a pane on the right, to `keys.json` without replacing a binding you already have (only its own earlier ones). They open web Home at `http://127.0.0.1:8801`; on a machine that is not web Home's, give `--home-url https://<tailnet name>:8802``.

**Verify:** `bash scripts/install-herdr-mod.test.sh && bash scripts/web-home.test.sh`

## Not in this plan

- A pane started inside a git submodule or a bare repository: its root comes out wrong and Home shows its first repository. Rare; accepted.

- The live check in Herdr (press each key once): the human does it after the build. It answers whether `pane.split` `argv` starts in the focused pane's folder and whether the pane closes when the browser exits.

# The forge keys in Herdr open web Home

Issue #647.

## Problem

`scripts/install-herdr-mod.sh` binds three keys in `~/.config/herdr-app/keys.json`, and all three open native Home (the Herdr mod): `cmd-shift-h` (split right, Home), `cmd-shift-n` (the Start window), `cmd-shift-j` (split right, the track pane). A person who wants web Home in Herdr types `terminal-browser open <address>` in a pane by hand. A key's action is fixed text, but two things change: web Home's address (different on each machine), and the track (found from the folder the new pane starts in).

Followed: `docs/decisions/2026-12-06-web-home.md` (web Home, its address and routes), `docs/learnings.md` line 977 (a new Herdr terminal answers terminal-browser's graphics check "no" for its first ~150 ms; `PIXEL_SKIP_GRAPHICS_CHECK=1` skips the check).

## Chosen approach

**One script, `scripts/web-home.sh <address> home|start|track`.** It runs in the new pane, in that pane's folder. It works out the path, then `exec`s `terminal-browser open <address><path>` with `PIXEL_SKIP_GRAPHICS_CHECK=1`, no `--split` (it opens in the pane it runs in). It finds `terminal-browser` on `PATH`, then at `/opt/homebrew/bin/terminal-browser`, else prints why and waits for Enter, so the pane does not vanish with no message.

- `ROOT` = the git common dir's parent of the pane's folder; `HERE` = `git rev-parse --show-toplevel`. Outside a git folder both are empty.
- `home` → `/?repo=<ROOT>` (just `/` with no repo).
- `start` → `/start?repo=<ROOT>` (just `/start` with no repo).
- `track` → `/track?repo=<ROOT>&path=<HERE>` when `HERE` ≠ `ROOT`; else the same as `home`. A worktree that is no track: web Home already sends it to Home (`gone=1`).
- Every value is URL-encoded.

**The address is put into the key's action.** `install-herdr-mod.sh` takes `--home-url <url>` (default `http://127.0.0.1:8801`, the address on the server's machine; from another machine, the tailnet address `https://<name>:8802`). The keys become:

```json
"cmd-shift-h": { "command": "pane.split", "args": { "direction": "right", "argv": ["/bin/bash", "<checkout>/scripts/web-home.sh", "<url>", "home"] } },
"cmd-shift-n": { "command": "pane.split", "args": { "direction": "right", "argv": ["/bin/bash", "<checkout>/scripts/web-home.sh", "<url>", "start"] } },
"cmd-shift-j": { "command": "pane.split", "args": { "direction": "right", "argv": ["/bin/bash", "<checkout>/scripts/web-home.sh", "<url>", "track"] } }
```

`<checkout>` is the checkout the install script runs from, the same one the mod link points at. No config file: the address lives in the key.

**Ours vs the person's.** The script replaces a key only when it is unbound, or holds one of forge's own actions: the native ones of today (`want` now), the old `tab.new` one, or any `pane.split` whose `argv[1]` ends in `/scripts/web-home.sh` (so a rerun with a new `--home-url` or from a moved checkout replaces it). Any other binding is left, with the message it prints today.

**Native Home stays installed.** The mod link is not touched (its removal is #633). To get the old keys back, a person sets them in `keys.json`; the PR body shows the three old actions.

**Test.** `scripts/install-herdr-mod.test.sh` grows: new install, today's native action replaced, an older web action with another URL replaced, a person's binding kept. A new `scripts/web-home.test.sh` runs the script with a stand-in `terminal-browser` on `PATH` (it prints its argv) in a scratch repo, a worktree of it and a non-git folder, and checks each of the three paths.

**Live check (by the human in Herdr).** Press each key once. Unknown today, and the trial answers it: does `pane.split` with `argv` start in the focused pane's folder, and does the pane close when the browser exits. If the folder is wrong, `track` falls back to Home and that is reported.

## Cut and why

- **Reading the `forge.track` label** (a session that moved into a worktree keeps its first folder for Herdr). The new pane is a new terminal: it does not know which terminal it came from, so it cannot read that label. Weak case, as the issue says.
- **A floating window for `cmd-shift-n`.** terminal-browser opens in a pane; a split is the nearest.
- **A flag to put the native keys back.** Nothing breaks without it: the old actions are in the PR body, and #633 removes native Home anyway.
- **Finding the address on its own** (probing 127.0.0.1, reading tailscale). The person who installs knows which machine they are on; one flag with a default is less to break.

## Open questions

None.

## Deviations

- T1 commit 4580f383 — deviation: none — not fixed: none
- T2 commit 32fc0baa, 1fc3c9da, 63f29a99 — deviation: the plan's success message used a quoted string, so `${url}` printed as text (1fc3c9da makes it a template string); the plan's `ours` rule took any `web-home.sh` binding as forge's and so replaced a key the person changed (63f29a99 counts it as ours only when its checkout path or address is the only difference) — not fixed: none
- review commit 2f597ba9 — deviation: a rerun with no `--home-url` keeps the address the keys hold; the repo root strips `/.git` like web Home; `--home-url` refuses `?` and `#`; every trailing slash is stripped — not fixed: https://github.com/jasonrr/forge/issues/655

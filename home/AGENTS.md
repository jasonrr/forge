# Web Home: agent rules

Paths are from the repository root. The root `AGENTS.md` applies too.

`home/` is web Home: Home in a browser, served by one machine. `server.js` is a `node:http` server (no package, no build step) that draws the loader core's lanes as HTML with no script in the page. `adapter.js` is its adapter for the loader core (`herdr/mods/forge/load.js`): commands through `node:child_process`, a cache in memory, one machine (every `on` is null). `herdr-app.js` holds every command line of the multiplexer (the Herdr desktop app); another multiplexer is another file with the same three functions (`look`, `kinds`, `open`). `page.js` makes the HTML. A rule about loading or starting goes in `load.js`, logic about rows and command lines in `model.js`; `home/` only draws and routes. Test: `node --test home/*.test.js`. Design: `docs/decisions/2026-12-06-web-home.md`. `look` asks `hc get <address> --json` for each agent terminal and puts its `forge.track` label on the row as `track`: a session that moved into a worktree keeps its first folder for Herdr, and `tracks()` in `model.js` uses the label in its place.

The lock, each control with the threat it stops. Do not remove one without a new design:

- Both ports listen on `127.0.0.1` only. Threat: anyone on the local network taps Release now.
- The tailnet port (the local port plus one) is the only one `tailscale serve` points at, and every request on it must carry a `Tailscale-User-Login` from the `--allow` list. Threat: the tailnet's second user, or a tagged device.
- Every POST must have an `Origin` that is one of that port's own addresses. Threat: a web page open in the person's browser posts to this server.
- Every answer carries `content-security-policy: frame-ancestors 'self'`. Threat: a web page puts Home in a frame and gets the person to click a button in it; that click has Home's own `Origin`. Start work shows Home in a frame behind its window, so `'self'` stays allowed.

`POST /reply` sends a Full access run's card id and the text; the server finds the run again in its own data and runs `muster reply`. A POST never trusts a path, a command or an argument list from a form: it sends an id, and the server finds the object again in its own data. Every value in the HTML passes through `esc`. Before a change to a command line in `herdr-app.js`, check it against `herdr-app commands` and `hc --help`.

The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal, Cancel) names it again. A new form does the same. A start that fails goes back to its form with every value it sent: in the address, or as the answer itself when the address would be too long for Node. A confirm page sends back a digest of the request it asked about (`confirmed`); when the request changed since, nothing runs. The digest covers what the person saw; a tap with `confirmed` reads the engine again before it compares.

Always on: `scripts/install-home.sh [--allow <tailscale login>] [--port <n>] [--name <tailnet name>]` writes the launchd agent `com.forge.home` (macOS) and prints the `tailscale serve` command for other devices; `--remove` takes it out. After a change under `home/` or to `load.js` or `model.js`, the running server still has the old code: `launchctl kickstart -k gui/$(id -u)/com.forge.home`. Test: `bash scripts/install-home.test.sh`.

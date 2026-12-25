# Web Home: agent rules

Paths are from the repository root. The root `AGENTS.md` applies too.

## What it is

`home/` is web Home: Home in a browser, served by one machine. `server.js` is a `node:http` server (no package, no build step). The server keeps every rule.

- Home, Backlog, Start and the Track page are one app in the browser and need JavaScript: `/`, `/backlog`, `/done`, `/start` and `/track` answer an empty shell (`SHELL`), and the ES modules under `home/app/` draw it with Preact: `motion.js` (the small motions), `main.js` (state, fetches, forms, keys), `views.js` (the components), `logic.js` (the rules with no DOM, which the tests import), `taps.js` (what a pressed button shows until its answer, and what a person typed in an open row or on a track), `chat.js` (the Chat tab) and `icons.js`. They draw from `GET /api/home`, `/api/backlog`, `/api/start` and `/api/track`; a POST with `accept: application/json` answers JSON (`asJson`: `ok` and a `toast`, with a `location` or a `confirm`).
- The pages and the app only draw and route: `load.js` prepares a start and runs the engine actions; rules about rows and command lines go in `model.js`.

Design: `docs/decisions/2026-12-06-web-home.md`.

## Test

Run `node --test home/*.test.js` for all Node tests, including the state walk. When the root scope script prints `home` without `states`, run `bash -O extglob -c 'node --test home/!(states).test.js'` for the focused suite. Both include the contract fixtures under `engine/tests/contract/`.

Layout: `node home/layout-check.mjs`, after any change to the CSS (what it checks: [Design](docs/design.md)).

## Read before a change

No control of the lock is removed without a new design. Each control, with the threat it stops, is in [Server and safety](docs/server-and-safety.md).

- [Server and safety](docs/server-and-safety.md) — Read when changing the server, a port, a header, a route or form, the release code, reply or approve, HTML escaping or markdown, a vendor file, a tap's message or lock, an engine action, live updates, document saving, links between Homes, or the always-on install.
- [Lists](docs/lists.md) — Read when changing Home, Backlog, Done or the Floor: a row, its facts, status, action or button, a group, a filter, an empty state, an address, typed text that is kept, or the state map and its walk.
- [Track page](docs/track-page.md) — Read when changing an open track: its tabs, header, card and foot, Pause and the next step, the document editor, the Chat tab and its pictures, or Open agent.
- [Start](docs/start.md) — Read when changing the Start work dialog, `POST /start`, the agent and model picker, or how and where an agent opens.
- [Keys](docs/keys.md) — Read when changing a key, the selection, the focus, a control of a Floor token, a confirm, or the page title.
- [Design](docs/design.md) — Read when changing CSS, a colour, the theme, a motion, an icon's size or tone, or the layout check.

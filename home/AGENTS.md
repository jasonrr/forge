# Web Home: agent rules

Paths are from the repository root. The root `AGENTS.md` applies too.

## What it is

`home/` is web Home: Home in a browser, served by one machine. `server.js` is a `node:http` server (no package, no build step). The server keeps every rule.

- Home, Backlog, Done this week, Assistant, Start and the Track page are one app in the browser and need JavaScript: `/`, `/backlog`, `/done`, `/assistant`, `/start` and `/track` answer an empty shell (`SHELL`), and the ES modules under `home/app/` draw it with Preact: `motion.js` (the small motions), `main.js` (state, fetches, forms, keys), `views.js` (the components), `logic.js` (the rules with no DOM, which the tests import), `taps.js` (what a pressed button shows until its answer, and what a person typed in an open row or on a track), `chat.js` (the Chat tab) and `icons.js`. They draw from `GET /api/home`, `/api/backlog`, `/api/assistant`, `/api/start` and `/api/track`; a POST with `accept: application/json` answers JSON (`asJson`: `ok` and a `toast`, with a `location` or a `confirm`).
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

## Settings page

- `/settings` loads the shell with `app/theme.js` and its own Preact entry point `app/settings.js`. `settings-page.js` contributes styles to `/home.css`. The Settings link lives in the shared rail and the phone list header sheet. The Settings menu uses normal page navigation. Setup keeps source switches in the page so the first approver and multiplexer stay put.
- Keep the version and displayed settings together. Never draw a writable form from a failed read. A new setup checks `configured` before applying defaults. Compare concurrent changes before using the new version. Release codes belong only on the scriptless review origin.
- The icon picker reads `vendor/lucide.json` only when it opens, and a drawing reaches the page only through `addArt`.
- The Settings walk in `layout-check.mjs` keeps writes in memory. Use `node --test home/settings-page.test.js home/app.test.js` and `node home/layout-check.mjs --require`.

## Settings API

- GET /api/settings returns {version,values,exists,repos:[{slug,path,base}],user:{login,id}|null,folders:[path],service,machine,available,home}. Machine is a hostname string, home the user's absolute home directory, base nullable. Values follow engine/muster/config.py DEFAULTS. Only repos are registered. Folders are discovered roots. With no engine available, available is false and local repository editing still works.
- GET /api/settings also returns icons: {path: name} for each repo and folder, and art: {name: markup} for those that `app/icons.js` may not have. GET /api/settings/repo returns art for its own `values.icon`. art is left out when empty.
- GET /api/settings also returns push: {key,origin}, or null when this Home has no tailnet address (key null: its files in `~/.forge/push/` cannot be read, and the error output says why). The row "Notifications on this device" needs the page to be at that origin, and its three POST /push/ routes answer {ok,said?,sent?}. `window.pushManager.subscribe` stays the first call of the tap: Safari shows its permission dialog only then. The rules of what rings are the engine's (`waiting` in `muster decisions list --json`); `push.js` sends once for each id and device.
- GET /api/settings/repo?path= returns {version,configured,shared,sharedLenses,values,base,file,pending?} for a known root. Configured is true when a settings file exists. Base is the branch for a shared settings PR, pending a PR URL. Values are strings for routing, tracking, mode, build-with, build-model, start-harness, start-place, icon, codex-models, pi-models, omp-models and lenses.
- POST /settings uses a URLSearchParams field data containing JSON {action,...}. Errors (also on reads) give {ok:false,error,stale?,pr?,path?}. Success gives {ok:true,pr?,path?,location?,boot?} plus inspect results below. Send changed values only.
- inspect sends {path,slug,clone} (clone boolean, path absolute or ~/..., slug optional for local). Returns {slug,path,base,repo,registered}, base the GitHub default, repo the repo read above or null before cloning, registered the existing configured path or null.
- add sends {path,slug,clone,base,values,share,version,repoVersion,approver_login,multiplexer}. Version from machine, repoVersion from inspect.repo.version for an existing checkout. Empty values with share false keeps existing settings. Approver login and multiplexer only needed on first setup.
- repo sends {path,version,values,share} using repo read version and boolean share. general sends {version,values} with machine keys except repos, per-repo keys and approver_id. For auto_approvers send [{login,label?,repos}] (IDs resolved on server).
- checkout sends {slug,version,path,base,role_prepare,reviewer_model}. release sends {slug,version,values} for merge_rule, merge_paths, deploy_branch, release_rule, live_check, rollback_rule, review_rule. Per-repo values are unprefixed strings, blank clears. A protected save returns location for full-page navigation to the release origin.
- service sends {service,previous} after review. Previous is the full service read, service its edited copy. Shape {port:number,allow:[login],name:string,links:[{name,url}],multiplexer:"herdr-app"|"relay",enabled:boolean,off:string|null}. Success returns boot to follow via /api/update and address for the new Home.
- GET /api/settings/models?kind= lists installed codex, pi or omp model selectors on demand. It runs only fixed commands outside the repo, with a total deadline and output limit. An error exposes no command output; saved and custom values remain usable.

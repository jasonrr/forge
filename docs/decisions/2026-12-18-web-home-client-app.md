# Web Home as a client-side app

Followed: `2026-12-06-web-home.md`, `2026-12-12-web-home-track-page.md`, `2026-12-14-acp-relay.md`, `2026-12-15-home-clarity-redesign.md`, `2026-12-15-web-home-live-and-edit.md`, `2026-12-17-terminal-chat.md`, `home/AGENTS.md`. This design replaces two of their rules: "no framework" and "every form still works with no script".

## Problem

- Web Home is HTML made by the server (`home/page.js`). Most taps are a form post, a 303 and a full page load. `live.js` swaps `<main>`, and falls back to `location.reload()`.
- Chat shows a sent message only when the stream sends it back (about 2 s). Chat carries no picture in either direction: the relay prompt is text only (`engine/muster/relay.py`), `muster reply` types text, and `markdown.js` has pictures off.
- At 390 px wide (checked with real device metrics), nothing runs off the right side. The faults are: the Home card has an empty gap, chat text sits 4 px from the edge, the Backlog dialog does not fill the screen, the Track tabs are cut at the right, the toast is 8 px too wide, and side paddings are 4, 12, 16, 18 and 20 px. Nothing uses the safe-area insets.
- Bug: the Backlog repository menu (`page.js`, `others.length > 1`) never shows on a host whose Home knows one repository. Home finds repositories from open Herdr spaces, `~/.herdr/worktrees` and the unwritten `forge-repos` file, not from muster's `repos` list. The Backlog page has no menu at all.
- The person wants a framework that can grow. The earlier designs refused one because a bad vendor script on a page that can tap Release now is a real threat. So the design must make Release safe with vendor code present.

## Chosen approach

**Safety first, in three layers.**
1. *Little vendor code, held still.* Preact, htm and `@preact/signals` are copied into `home/vendor/` as their built ES module files, unchanged, with no build step and no npm at run time. They need no other package. A test holds the sha256 of each file (as `markdown-it.cjs` is held now); an update is a pull request a person reviews. Threat: a vendor release that turns bad reaches Home with no person seeing it.
2. *Nothing leaves.* Every answer carries `content-security-policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-src 'self'; frame-ancestors 'self'` (`frame-src 'self'` until the frame behind a dialog goes in stage 4). The CSS moves from the inline `<style>` to `GET /home.css`. Threat: a script sends chat text or the release code to another server. Known limit: a script can still navigate the top window to another address.
3. *Release and Roll back live on their own origin.* The server listens on two more 127.0.0.1 ports (local port + 2, and + 3 for the tailnet; `scripts/install-home.sh` prints the second `tailscale serve` line). That origin serves only the confirm page for a Release or Roll back answer: plain server HTML, no script (`default-src 'none'`), `frame-ancestors 'none'`. After the answer the release page shows the result itself and a link back; it does not redirect to the app, so its `form-action 'self'` holds in every browser. The release code is typed there, and `POST /answer` for those two choices is accepted only with that origin's `Origin`. The app links to the page; this is the one full page navigation left. Threat: a script in the app reads the code as it is typed, or draws a false code box. With this, it cannot read the page, cannot post as it, and a code it tricked out of the person does nothing from the app's origin. The existing lock controls (host check, allow list, five wrong codes) stay on all ports.

*Accepted, as today:* a script in the app can still start an agent or send chat text, and a Full access agent has the person's logins. Layers 1 and 2 are the guard for that. Putting Start and chat on the plain origin would end the smooth app the person asked for.

**The app.** The server keeps every rule (`load.js`, `model.js`, `actions.js` unchanged in role) and answers JSON: `GET /api/home`, `/api/track`, `/api/backlog`, `/api/start`, each the view the page functions get today, with markdown already made into safe HTML on the server. Every POST route keeps its checks (an id, never a path; the server finds the object again) and answers JSON. The client is ES modules under `home/app/`: one shell page, components in htm, routes with the History API, signals for state. `/events` says `changed` and the client gets the JSON again; a field with text or focus is never replaced. No `location.reload()`, no meta refresh, no iframe behind Start. Confirm steps are dialogs in the app, with the same `confirmed` digest. The app needs JavaScript; only the Release page works without it.

**Chat.** A sent message shows at once, marked "Sending…", and is matched to the stream's copy when that arrives; a refusal marks it failed with the reason and puts the text back in the box. The log keeps its place and its pieces across live updates.
- *Pictures from the person:* paste, drop or pick (PNG, JPEG, GIF, WebP by magic bytes; at most 4 for a message, 10 MiB each; SVG refused). Home saves each under its own folder in the temp dir and passes the path: `muster relay send --image <path>` sends an ACP image block when the agent's `promptCapabilities.image` is true, else names the path in the text; `muster reply --image <path>` names the path in the typed text. Both chat kinds get the same treatment.
- *Pictures from the agent:* an ACP image block, or a markdown picture whose target is a file of an allowed type that resolves (real path) inside the track's worktree. Home serves it from `GET /chat/image` with a fixed content type and `nosniff`; the server finds the worktree from its own row. A picture at a web address is shown as a link and never loaded.

**Layout.** One spacing scale from the `--s-*` tokens in `design.js`: 16 px side margin under 520 px, on every page. No element is wider than the screen; long text wraps or is cut with an ellipsis. Cards size to their content. The bar, toasts, the New data pill and the chat box respect `env(safe-area-inset-*)` (`viewport-fit=cover`). Desktop keeps the two-column Track page. A headless Chrome script draws Home, Backlog, Start, Track and Chat at 390 and 1280 px and fails on sideways overflow.

**Backlog repositories.** `muster status --json` gains an optional `repos` list (`owner/name` and the clone's path under `clone_root`, only when that folder exists). Home adds those folders to its sources. The repository menu shows on Home's Backlog line and on the Backlog page whenever Home knows more than one repository; a pick changes the list in place.

**Order.** Stages merge one at a time, each leaving Home working: (1) Backlog repositories; (2) the CSS file, the CSP and the layout; (3) the Release origin; (4) the JSON routes and the app for Home, Backlog and Start; (5) Track and Chat in the app; (6) pictures. Vendor code enters at stage 4, after the Release origin exists. `home/AGENTS.md` and root `AGENTS.md` change with each stage (`load.test.js` holds their words).

## Cut and why

- **React, a bundler, assistant-ui's code.** Hundreds of build packages, each able to change the output; Preact gives the same component model with three files.
- **A no-script copy of every page.** Two renderers of each screen; the person chose a client-side app.
- **Service worker, offline use, push.** Nobody asked; a service worker is also one more thing a bad script could hold on to.
- **Trusted Types.** Agent text is escaped on the server and enters through one component; add it when a second place takes HTML.
- **Pictures from web addresses, SVG, video and other files.** A loaded web picture tells its server who reads the chat; SVG can carry script.
- **Start and chat on the plain origin.** See *Accepted* above.

## Open questions

None.

## Deviations

- stage 4 T1 commit a8a1fe64 — deviation: the test of an unreadable folder checks `status.is_clone`, the fallback the plan names — not fixed: none
- T2 commit 970aa3df and the one after it — deviation: the ordering test expects `RC-Data-Tools` before `aaa`, because the sort puts capitals first; the clones are asked about all at once, not one by one; one existing test waits one tick more, because the engine is read first — not fixed: none
- T3 commit a1fdf49e and the one after it — deviation: the menu is not inside the `.sub` text of the dialog's bar, so it has the same letters as Home's menu and needs no CSS rule; picture check done at 1280 and 390 px: every repository name shows whole — not fixed: none
- review commit 60709181 and 0bc9c10c — deviation: with two copies of one GitHub repository, the first in Home's list wins in Up next (the person's checkout, not muster's clone); the menu adds parent folders to two equal names; `repos` lists only a folder that has its own `.git` — not fixed: none
- stage 2 T1 commit 40086c75 and 77c5e516 — deviation: a Markdown table's column alignment is a class now (`home/markdown.js`), because `style-src 'self'` blocks the `style` attribute that markdown-it writes; the plan did not name it — not fixed: none
- stage 2 T2 commits 671b4be0, 268bb56c, 409d5681 and the one after them — deviation: the toast was inside the screen, so rule f also asks for 16 px at the sides at 390 px; rule c measures the text itself, not its element; chat's own side padding is 8 px, because a message has 8 px more; the check also draws the Plan, PR and Issues tabs and the design editor, reports a page that did not load and any CSP violation; the side safe-area insets hold at every width, because `viewport-fit=cover` does and a phone on its side is wider than 520 px — not fixed: https://github.com/jasonrr/forge/issues/791
- stage 2 review commit e0f024e5 — deviation: the bottom safe-area insets of the chat box, the toasts and New data are in their base rules, so a phone on its side has them too; the layout check tries again when Chrome still writes to its temporary folder — not fixed: none
- stage 3 T1 commit 9cb8dae2 — deviation: the check reads every pick of the answer, not only the first question's (review finding) — not fixed: none
- stage 3 T2 commits 6a8756a5 and e8169126 — deviation: an `--origin` port above 65533 is refused, because URL ignores a port out of range and would give the app's own origin as the release origin; when one port is in use, `serve` closes the others; `CSP` is exported for the test — not fixed: none
- stage 3 T3 commit 4378f7a0 and e8565645 — deviation: the loader core reads the engine first for every answer from the release origin, so a link older than the server does not say the request is gone; an error is a page that says it may have run, with a way back; a refused save (`POST /doc`) passes the release origin too; the layout check draws the code field; a request that is no release any more gets the "only on the release page" refusal — not fixed: none
- stage 3 T4 commit 1e8b836e — deviation: the lock list says two ports, or four with `--allow`; after an update the new tailnet port answers only when web Home restarts, which Home's own "code changed" warning and the pull request say — not fixed: none
- stage 3 T5 commit fe7d295b and 2bfa4fbf — deviation: the low-screen rule has no width limit (the plan's 900 px left out phones of 915 and 932 px held sideways, and a low desktop window had the same fault); rule h taps the middle of each control, because the boxes of the form's parts never overlapped in #791; the check also draws 1280 x 500 — not fixed: none
- stage 3 review commit 27d3a7a1 — deviation: the same answer sent again while it runs gets the first one's result, because neither the browser nor Home would show it (the plan had it refused as busy); the release page's title is only ever one of the two choices or "Release"; `RELEASE_PICKS` in `model.js` names the two choices once; the small dialog scrolls — not fixed: https://github.com/jasonrr/forge/issues/794
- stage 4 T1 commit 1395fab5 — deviation: `home/model.test.js` also changed (its icon test read the deleted `home/icons/`) — not fixed: none
- stage 4 T2 commits 954f7f15 and 56ef5d7d — deviation: `reqOf` and `askFor` live in `page.js` and the HTML draws from them; a JSON answer carries only the message of its own tap (the plan sent whatever message waited, so a Refresh that worked could show an older refusal) — not fixed: none

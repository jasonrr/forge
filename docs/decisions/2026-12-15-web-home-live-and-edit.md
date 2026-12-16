# Web Home updates live, edits a design or a plan, and opens an agent's tab

## Problem

Jason wants one Home: web Home (`home/`), shown in the terminal browser inside Herdr, in place of native Home (`herdr/mods/forge/main.js`). Web Home has the Chat tab, and native Home cannot get one cheaply (a Herdr mod has no web view and reads no stream). Three things stop web Home from taking the place today:

- It is up to a minute behind. A page loads itself again each 60 s (`again` in `home/page.js`), and never while it shows a field. Native Home follows a folder watch.
- A design or a plan is read only. Native Home edits it in place (`edit` and `save` in `main.js`).
- No button goes to an agent's tab (`tab` and `focus` are `"none"` in `WEB_STEPS`).

Records followed: `2026-12-06-web-home.md` (the lock, the loader core), `2026-12-14-acp-relay.md` (the chat's stream and `script-src 'self'`), `2026-12-11-web-home-keeps-its-place.md` (each form carries its place), `home/AGENTS.md`. Reversed, by Jason's choice on 2026-12-15: in `2026-12-12-web-home-track-page.md`, "Editing the design or plan: read only" and "Focus an agent, Open tab".

## Chosen approach

**Live updates.** One new stream, `GET /events?<the page's own query>`, with the chat stream's rules (same-origin only, the page must be the server's own, at most 8 open streams). While a stream is open the server follows local sources only: `hc events` (agents), and a watch on each open track's `docs/` and its git `HEAD` log (`fs.watch`). The engine has no such sign, so the server reads it each 5 s while a page is open (forced; `muster status --json` takes 0.2 s here). 500 ms after a change, or after an engine read, the server draws the page of each stream. When that page's digest differs from the last one sent, it sends one `changed` event with no content. GitHub data keeps its 60 s cache (`GH_TTL`, the `gh` limit); the stream also checks each 60 s so that data arrives. A second static script, `home/live.js` (`GET /live.js`; `script-src 'self'` is unchanged), then gets the page's own address again and swaps the page's `<main>` in place: scroll, open `<details>` and toasts stay. This replaces the `forge-refresh` timer when the stream is open; with no script the `noscript` refresh stays. The Chat tab's log is left out of the swap (it has its own stream).

**While you type.** When a field has text or focus (the rule `typing()` has now, checked in the page), nothing swaps. A pill "New data" shows at the bottom; a tap on it swaps. So Backlog updates live too, and its search box is safe. Chosen without asking: a field that lost focus with no text in it counts as not typing.

```
 Design   Plan   PR   Chat                              [ Edit ]
 ────────────────────────────────────────────────────────────────
 ┌────────────────────────────────────────────────────────────┐
 │ # Web Home live and edit                                   │
 │ Problem: Home is one minute behind ...                     │
 └────────────────────────────────────────────────────────────┘
 Changed on disk since you opened it. Save merges both.
                                              [ Cancel ] [ Save ]
                         ( New data )
```

**Edit.** The Design and Plan tabs get an Edit link (`&edit=1`): a plain `<textarea>` with the file's text, Save and Cancel. The form sends `track`, `tab` and `base` (the text as read); never a path. `POST /doc` finds the file again from the server's own row. The save rule moves from `main.js` to the loader core as `saveDoc` in `load.js`, and both Homes call it: write when the file still equals `base`; else `git merge-file` (yours, before, agent); a clean merge is written; a conflict is written with its markers and one agent starts in the worktree to resolve it, as native Home does now (the one start with no engine read: the file is already written and must be resolved). A save is refused only when the merge command itself fails; then nothing is written and the text stays in the box. The result is a toast. The adapter gains `writeText(path, text, expected)` (web: one save per document at a time; write a temp file, compare, then rename; #642). Lock: unchanged. Threat that a save adds: a POST that writes a file; the Origin check, the tailnet allow list and "the server finds the file" already stop a stranger, and the file is only a track's own design or plan.

**Open tab.** `WEB_STEPS` maps `tab` and `focus` to a post, `POST /focus` with the row's key, which runs `herdr-app do agent.focus --terminal <address>` (checked against `herdr-app commands`) from a new `focus` function in `home/herdr-app.js`. A relay agent's button is a link to its Chat tab. A `tab` step has no address, so the server finds the agent as native Home does (`lead` in `model.js`, else the agent in the run's worktree); with no agent there is no button. Chosen without asking: the button is drawn on both ports. Jason's Herdr window is on another machine than the server, so its requests come through the tailnet port; from a phone the tap only moves a tab on the desk.

**Tests.** `home/*.test.js` for the stream's rules, the digest (no event when nothing changed: learnings line 81), `/doc` and `/focus`; `load.test.js` for `saveDoc` with all three outcomes; `row-action.test.js` walks the two new web steps. A look by eye in the terminal browser at the end.

## Cut and why

- **Pushing HTML pieces for Home, as the chat does.** Each row would need an id and a draw rule; a swap of `<main>` gives the same result.
- **A watch on muster's data dir** (the first draft). The plan's reviewer found it holds every run's sandbox (26 GB here) and changes without stop while a run works, and its layout is the engine's own. A read each 5 s needs no path. So an agent or a file shows in under a second, and the engine in up to 5 s.
- **A faster `gh` cache or GitHub webhooks.** The limit is real, and a webhook needs a public address.
- **A code editor package.** A plain text box does the job, and the page can tap Release now.
- **Swapping around a field in use.** A row can move under the pointer.
- **Deleting native Home.** After a trial of web Home in the terminal browser. Its issue is opened.
- **j, k and Enter keys, the badge, other machines.** Not in Jason's picks for this design. Issues are opened.

## Open questions

- Does the terminal browser keep an `EventSource` open, and draw the swap clean? Only Jason can look: the pane must be a terminal that is local to the machine with the Herdr window, opened on the server's tailnet address. `docs/learnings.md` lines 121 to 123: a terminal browser on a remote machine's terminal can blank on each new frame, and a local one never does. The look is the last step before merge. If it fails, stop and come back to this design.

## Deviations
- T1 commit 49f6dae7 — deviation: the merge-file exit check also refuses a code that is not an integer (native Home's `r.code >= 0` let a null code through); one extra test for the file changing again during the merge — not fixed: none
- T2 commit 358e812c — deviation: none (the AGENTS.md exception clause keeps its words "except the one that resolves a save conflict", now naming `saveDoc`) — not fixed: none
- T3 commit e9228505 — deviation: POST /doc draws a forged tab as the design tab (was a 500), and a refused Save draws the form even when the file is gone now (review p3s, fixed with tests); writeText and scratch got a test in home/adapter.test.js — not fixed: none
- T4 commit eb54ef78 — deviation: herdrApp gets a `tabs: true` marker so nodeAdapter.focus picks the Herdr app file when the relay is the start multiplexer (the plan did not say how to tell the two apart) — not fixed: none
- T5 commit d6450bfc — deviation: follow() starts the stream and runs sync() once itself; review p2 fixed here (a stop during the retry wait started a new hc events) and a watch whose folder was removed is opened again at the next sync (nodeWatch takes onGone) — not fixed: none
- T6 commit 9306f9c2 — deviation: the 5 s engine read is a plain `core.loadMuster(null, call, true)` call and server.test.js names that one line as allowed (the plan's call clashed with its no-`loadMuster(` guard); review p2 fixed here: a stream's Home draw passes `issues: false`, so it starts no gh command (the plan's `homeView` move kept `core.homeIssues`, which starts gh on each draw when gh fails) — not fixed: none
- T7 commit a08df892 — deviation: `trackPage` names its option `live: liveOn` (the helper is `live`); a `.pill` CSS rule added; review p3 fixed here: a swap checks again for typing after its fetch, and only the New data pill forces it — not fixed: none
- review commit 22c44fee — deviation: saveDoc refuses a Save while the file holds conflict markers; live.js shows the New data pill instead of reloading over typing — not fixed: https://github.com/jasonrr/forge/issues/638 https://github.com/jasonrr/forge/issues/639 https://github.com/jasonrr/forge/issues/640 https://github.com/jasonrr/forge/issues/641 https://github.com/jasonrr/forge/issues/642 https://github.com/jasonrr/forge/issues/643

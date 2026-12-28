# Web Home: a page for one track

> Superseded in part (2026-12-28): Track opens on Chat when available and uses compact Overview and bottom sheets instead of attached tabs. [Decision](2026-12-28-compact-track.md).

> Superseded in part (2026-12-22): the look, the rail, the order of the tabs and what a title opens. `docs/decisions/2026-12-22-home-redesign.md`, point 2.

## Problem

A click on a track row in web Home (`home/`) does nothing. In Herdr the same work has the track pane: what the track waits on, its requests, its next step, the design, the plan, the pull request, the issues, its agents and its last commits. `docs/decisions/2026-12-06-web-home.md` cut that pane from web Home, because a browser cannot show a Herdr window. But the pane's content is data that web Home has or can read, so a page can show it. This design reverses that one cut, for reading, answering, the next step and Pause.

Followed: `2026-12-06-web-home.md` (the lock, no script in a page, `load.js` loads and `home/` draws), `2026-12-11-web-home-keeps-its-place.md` (each form says where to go back), and `docs/learnings.md` line 478 (no second agent in a worktree that a run owns).

## Chosen approach

**The link.** The title of every row whose item has a worktree (`item.path`) is a link to `GET /track?repo=<shown repository>&path=<worktree>`. The server compares `path` with the rows of its own `homeLanes` and uses that row; it never opens a path from the address. No match: back to Home with the line "That track is gone (paused, merged or removed)."

**The page**, one column, so it fits a phone:

```
← Home   Web home track page                        [↻]
         forge · feat/web-home-track-page
───────────────────────────────────────────────────────
WAITING ON   agent is waiting on you
REQUESTS     Question: Which color?   [Red] [Blue]
NEXT         [Review]   [Pause → issue]
───────────────────────────────────────────────────────
[Design]  Plan 3/5   PR #542   Issues (1)
───────────────────────────────────────────────────────
  Web Home: a page for one track
  Problem
  A click on a track row does nothing...
───────────────────────────────────────────────────────
AGENTS       ● t3g6  blocked
ACTIVITY     a1b2c3d  Add the track page · 2 hours ago
```

- The top reuses what the Home row has: `askUnder` (requests and Reply) and the row's buttons (`actions`: next step, Archive).
- **Pause → issue** is `POST /pause` with `repo` and `track` (the worktree). The server finds the row again and starts an agent in the worktree with the pause skill (`core.openAgent`), as native Home does. It is not drawn, and is refused, when the track is merged, when a run owns the worktree (`ownsTree`), or when no multiplexer answers. Like `/next`, a second tap within a minute starts nothing.
- A tab is a link (`&tab=design|plan|pr|issues`; design is the default). Design and Plan show the file formatted; a missing file says "no design on this branch yet". Plan first lists the tasks with ✓ or ○ (`planTasks`). PR shows the title, state, link and description. Issues lists the linked issues with their links.
- Every form on the page also sends `track=<path>`. Each redirect, refusal and Cancel then goes back to this page instead of Home. When the track is gone, `/track` itself sends the person Home.
- The page loads itself again each minute by Home's rule: never while it shows a field to type or tick in.

**Loading.** One new method in `load.js`, tested in `load.test.js`, reads only what the open tab needs (the file, the pull request's description, or the issues, through `cachedGh` with the keys native Home uses) and the last 6 commits. A read that fails says so on the page. Native Home keeps its own loading: it also serves its editor, and a move would change a surface this work does not touch.

**Formatted text** is made on this machine (the human chose this). `markdown-it` 14 (MIT) is copied into `home/vendor/` as its one built file, with its licence text, because forge has no install step. Settings: `html` stays off and the image rule is disabled. Its docs (checked 2026-12-12) say that HTML in the text is then escaped and that `javascript:` links are refused. This is the one value that does not pass through `esc`, and the threat is real: an agent's file or a pull request's text that puts a working link or button in Home could tap Release now. So a test feeds it a script tag, an `onerror` image and a `javascript:` link. The show tool's `marked` is not used: it loads from the web and does not refuse such links by itself. Checked 2026-12-12 with version 14.3.3: the built file loads in Node, and the test texts come out harmless. Only `http` and `https` links are links, and they open a new tab.

**Records.** `home/AGENTS.md` gets the page, `/pause` and the one exception to `esc`. `GLOSSARY.md` gets **Track page**: the page of web Home that shows one track.

## Cut and why

- Editing the design or plan: the human chose read only. Herdr's pane and the agent do it.
- Focus an agent, Open tab: a browser cannot show a Herdr window. The page names the agent and its state.
- A menu to pick the agent: web Home's other step buttons have none.
- A page for drafts, for runs with no worktree and for merged pull requests with no worktree: none is a track with files to read. They keep their GitHub link.
- Pictures in the text: a picture would make the browser call another server.

## Open questions

None.

## Deviations

- T1 commit 3966ee7 — deviation: none — not fixed: none
- T2 commit 1a90bc4 — deviation: none — not fixed: none (two p3 notes left as they are: the `/issues/` filter and the quiet cache time are the rules native Home uses)
- T3 commits b898b3a, db1a262 — deviation: one CSS rule was added after a look at phone width, because web Home hides the small text of a dense row there, and on this page that is the commit's time and the state of a pull request or issue — not fixed: none
- T4 commit f68dc74 — deviation: none — not fixed: none
- review commit c2e2549 — deviation: Pause and the next step read the engine before they start an agent, and share one "started" key, so that they stop each other; Refresh on the Track page reads the open tab again; a page that loads itself keeps the one-time line when its track is gone — not fixed: https://github.com/jasonrr/forge/issues/543 https://github.com/jasonrr/forge/issues/544 https://github.com/jasonrr/forge/issues/545

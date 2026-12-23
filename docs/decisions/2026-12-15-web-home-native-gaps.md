# Web Home gets what only native Home has

> Superseded in part (2026-12-23): web Home starts no agent to remove a worktree: it runs git itself (#915).

First of two changes. This one closes the gaps. The second one (its own design, after a trial) deletes native Home (#633) and moves `load.js`, `model.js`, `actions.js`, `design.js`, the icons and their tests from `herdr/mods/forge/` to `home/`.

## Problem

Jason wants one Home: web Home. Native Home (the Herdr mod, `herdr/mods/forge/main.js`) is no longer opened by any forge key, but it still has four things web Home lacks. Jason decided on 2026-12-15 that all four are built before the delete:

1. Keys (#634). Web Home needs the mouse for every act.
2. The Needs-you count (#635). Native Home puts it on Herdr's Dock badge. No `herdr-app` or `hc` command sets that badge, so a web page cannot.
3. Other machines (#636). Web Home shows only its own machine.
4. The agent picker on a row's step and on Pause. Web Home has it on Start only, so `POST /next` and `POST /pause` always start the default agent.

Followed: `docs/decisions/2026-12-06-web-home.md`, `2026-12-13-home-engine-actions.md`, `2026-12-15-web-home-live-and-edit.md`, `2026-12-15-forge-keys-web-home.md`, and `home/AGENTS.md`.

## Chosen approach

All of it is in `home/`. Nothing under `herdr/mods/forge/` changes, and native Home stays as it is for the trial. Every form still works with no script.

```
tab title:  (2) Home · forge

Home · forge                    Also: mini ↗  vps ↗      [Backlog] [Start work]

NEEDS YOU
▌#642  Web Home saves one design at a time     [Answer]            <- selected (j / k)
 #651  Try again on a failed launch            [Review the PR][▾]

IN PROGRESS                                             ▾ opens:  (•) Claude Code
 feat/forge-keys   building                    [Open tab]         ( ) Codex
                                                                  ( ) omp
Track page:   [Write the plan][▾]   [Pause → issue][▾]
```

1. **Keys**, in `home/home.js`, on Home only. `j`/`↓` and `k`/`↑` move the selection; Home and End go to the first and last row; Enter runs the selected row's one action (it clicks the row's own button or link), never in the Done lane, so never "Remove worktree"; `o` opens the row's GitHub link; `r` presses the bar's Refresh button (`POST /refresh`, the forced refresh that native Home's `r` does); Escape closes the newest toast. A held key only moves. The keys are off while `live.js`'s `busy()` is true (a field has text or focus, a Reply is open) or a `▾` menu is open. The selected row has the class `cur` and is scrolled into view. The selection is kept by the row's key across a live swap; when that row is gone, the first row is selected. The rule "which row is next" is one pure function with a node test.
2. **Count in the title.** Home's `<title>` is `(N) Home · <repository>` when its Needs-you lane has N rows, and has no count at zero. On a live swap `live.js` also sets `document.title`, and it does so even while a field holds the swap back. A page drawn with a failed source keeps the title it had (the count is unknown, not zero: native Home's rule).
3. **Links to other Homes.** Each machine runs its own web Home. `server.js` takes `--link <name>=<url>`, more than once, and `scripts/install-home.sh` passes it on. Home's bar shows them as `Also: <name> ↗`. A URL that is not http(s) stops the server at start. The server reads nothing from the other Home. Jason chose this over one page that runs commands on each machine with `hc exec --on`.
4. **Agent picker.** The radios-in-`<details>` menu of the Start page becomes one function in `page.js`. It is drawn as a bare `▾` inside the form of each button that posts to `/next` (Home rows and the Track page) and of Pause, only when more than one agent kind is installed. `/next` and `/pause` find the form's `agent` in `kindsNow()` and give it to `core.step` and `core.pause`, which already take `agent`. A missing or unknown value is the default agent, as today. A draft's button already leads to the Start page, which has the picker.

When this is merged and Jason has used it, #634, #635 and #636 are closed by it.

## Cut and why

- One page for every machine (`hc exec --on`): Jason chose links.
- A macOS notification for the count: Jason chose the title only.
- Herdr's own Remove worktree dialog: web Home starts the agent that removes it, and the result is the same.
- "Open tab" for a run with no agent (native Home focuses a pane in the worktree): web Home says the row has no agent tab. Nothing breaks without it.
- Keys on the Track page and Backlog: native Home has keys on Home only.
- The delete of native Home and the move of the shared files: the second change.

## Open questions

- Does the terminal browser pane in Herdr show the page title? The trial answers it. If it does not, the count shows only in a browser tab and on the phone.

## Deviations
- T1 commit 574fcad8 — deviation: live.test.js "click on #newdata" test needed one more tick and a fetch count of 2, since changed now always fetches — not fixed: none
- T2 commit 352ba4ea — deviation: an old server.test.js regex for the dense row tag was widened to allow the new attributes — not fixed: none
- T3 commit 60208522 — deviation: none — not fixed: none
- T4 commit e97fb289 — deviation: the start.test.js reload-tag check clears the seeded requests first, since their answer form already holds the tag back — not fixed: none
- T5 commit d34662fd — deviation: README.md has no install-home section, so it is unchanged (as the plan said) — not fixed: none
- review commit bed91480 — deviation: install-home.sh checks each --link with the server's linksOf (the plan had only a shell regex, which let a bad port crash-loop the server); linksOf refuses user:pass; the key listener keys on <main data-home> instead of a first [data-row]; the 60 s reload holds for an open or picked agent menu — not fixed: https://github.com/jasonrr/forge/issues/660

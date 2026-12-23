# Web Home redesign

> Superseded in part (2026-12-22): point 5's rule for a helper's events. Every event of a helper is now reported, only to open and end that helper's own question, also beside a working parent (#864; `track.helper_hooked`).

## Problem

Web Home is hard to use across several repositories, and it is not trusted.

- Work lanes mix all repositories; the repository is one grey word in a row. There is no grouping and no filter.
- A row shows little. To see the plan, the issues, the pull request or what the agent did, the person opens the Track page and hunts through tabs.
- State flickers. `track.answer` (`muster/track.py`) calls a run "waiting / human" the moment a `Stop` hook arrives, also while the agent's helpers (reviewers, subagents) still run, and while the pull request reading is up to 3.5 minutes old. Under the relay a helper's `PostToolUse` then flips the parent back to working. A ready pull request whose checks still run is "ready / nobody", which Home draws as "An agent is working".
- A tap gives no feedback. Every POST answers only when its work ends (a start can take a minute); the button is only disabled. One server-wide `busy` flag refuses every other tap meanwhile. `load.js` already names its steps ("Creating worktree…") but `server.js` throws them away (`say() {}`).
- Where an agent opens (terminal multiplexer or relay) is a server flag, not a choice at Start work.

## Chosen approach

The owner chose the layout of the mockup `mockups/home-redesign/forge/`, with an activity strip, and then the look of `mockups/home-redesign/v-kit2/` (`index.html`, `DESIGN.md` with its colour tokens for light and dark, pictures in `shots/`). `v-kit2` is the reference for both: build what it shows; where this text and the mockup differ, this text wins.

```
┌ rail ────────┐┌ Home  Group: Repo|Move      [+ Start work] ┐┌ peek (≥1100px) ────────┐
│ All repos    ││ Needs you 6  forge 2 · RC-Data-Tools 2 …   ││ RC-Data-Tools  Weekly… │
│ forge    3 ②││ ▌forge  2 need you · 3 working           + ││ ◆ Your move  ▰▰▰▱▱▱    │
│ RC-Data… 1 ②││ ◆ Stop button…  ▰▰▰▰▰▱ 3/3 Relay·opus #848✓ [Merge]│ Overview Chat Plan …  │
│ …            ││ ◌ Relay restart Wrapping up · 3 reviewers   ││ [question + choices]   │
│ Home         ││ ◔ tmux pairs    ▰▰▰▱▱▱ 4/7 #105 Sandboxed   ││ Plan 2/4  ✓ ● ○ ○      │
│ Floor        ││ ▌RC-Data-Tools  2 need you · 1 working    + ││ Recent work (5 lines)  │
│ Backlog      ││ ◆ Weekly notes  ▰▰▰▱▱▱ 2/4 #279  [Answer…]  ││ Linked: issue, PR, …   │
│ Done 103     ││ ▌hermes…  Nobody is working   [Start work]  ││ [Message the agent]    │
└──────────────┘└────────────────────────────────────────────┘└────────────────────────┘
```

1. **Home.** A rail of repositories (needs-you and working counts) and views. The list is grouped by repository under sticky headers; inside one: Your move and Stuck, then Wrapping up, then Agent's move. One dense line per track: state, title and branch, phase track, plan n/m, issue, where it runs and model, pull request and checks, last change, an activity strip of the last 2 hours, and one primary action. `Group: Move` is the cross-repository list by next move, each row with a repository badge. On a phone: two-line rows, a bottom bar, and a tap opens the track.
2. **Track.** The peek (wide screens) and the Track page are one component: tabs Overview (default), Chat, Plan, Design, PR, Issues. Overview holds the decision (answer, Allow or Deny, Merge, Review, Release link), plan tasks, the last 5 things the agent did, linked issue, pull request, checks and branch, where it runs with Open agent or Chat, and a one-line message box. The existing Chat, document editor, release origin and every lock rule in `home/AGENTS.md` stay as they are.
3. **Floor.** A view for wide screens: repositories down, phases across, a token per track, metal that glows where an agent works. A token opens the same peek. A phone shows a note instead.
4. **Start work** asks where it works: Terminal, Relay or Sandboxed, each offered when it is up, with its reason when not (replaces the choice by `--multiplexer`, which stays as the default).
5. **Wrapping up**, fixed at the source with no timer in Home. The engine gives a new `run_state: "wrapping"` with actor `nobody` (additive, API stays 3) when a live session stopped and (a) a helper of it still runs (Claude Code's `background_tasks` at the Stop; a background shell is not counted, since a dev server never ends), or (c) GitHub was not read since the Stop (the Stop then reads the pull request at once). It ends by itself after 15 minutes. (b) A ready pull request whose checks are unread or still run keeps the engine's existing row, `ready` with actor `nobody`, because the Merge request is made from that row. Home draws both rows as its own tone, "Wrapping up", in In progress and never in Needs you. A helper's own events are already dropped on every route and stay dropped, except one (amended 2026-12-22, the owner's decision on #851): a background helper's `PermissionRequest`, and only that event, reaches the run as its question, while its parent is idle (its Stop left the helper running). Beside a working parent it stays dropped: no event says that the dialog closed, and the row would ask for the rest of the turn (#864). Its dialog waits for the person at the terminal and no event of the parent says so, so the row said "Wrapping up" (or that an agent works) for as long as it was open. The hook reports it and never holds it (Claude shows that dialog only after the hook returns), so Home shows the question and the person answers it in the terminal. The rule is `track.helper_s_own`; the captured payload is `tests/contract/hooks/permission-background.json`. `states.py` is not touched (Full access is outside the stored-state kernel).
6. **Feedback.** A tap draws within 100 ms from what the form knows (a "Starting…" row, "Sending…", "Merging…"). The server passes the loader's step names to the app as `progress` events on `/events`, keyed by a tap id; other actions get step names the same way. "Merged" and "Released" are drawn only from the engine's proof. The `busy` flag becomes one flag per row, so a slow start does not refuse an answer on another row.
7. **Look and motion.** The look is `v-kit2`: a plain panel in a light and a dark theme (CSS custom properties; the system's setting first, a switch in the rail's foot to override), no frames where space and alignment separate, no colour for a repository (its symbol, its name and a section break tell it apart), and colour only for meaning: yellow is your move, green is an agent at work now, red is stuck or failed. Primary actions are keycaps that travel down when pressed; other actions are flat. The phase is six marks with the current one lit, and its name as a word. Rows move between groups with same-document view transitions; working states animate, finished states are still; `prefers-reduced-motion` turns all of it off. Plain words stay; the one forge word is "Floor".
8. **UI state map.** Home has a table of its states, like the engine's, so that the page is tested together with the engine. The tables are in `home/states.js`, and `home/states.test.js` walks them with Home's own code.
   - Table 1, a row's status: each row of the engine (state and actor) has one status in Home. The list of the engine's rows is a file that an engine test holds equal to the engine's code, so a new row fails a test on both sides. What else decides a status (a blocked run, an answer on its way, Stop) has a line of its own.
   - Table 2, a tap's life: from the press through the server's progress to the answer (ran, refused, unknown, or asks first). A small walker visits every state that a tap can reach and checks what must always hold. It calls the same function as the page for what an answer does.
   - The test fails when a row, a state or a step of a table is not walked. A place where Home is wrong today is in the output as a known difference, and the test fails the day it is fixed.
   - Table 3, where the person is (view, repository filter, grouping, List or Floor, width), comes with the new Home list.

Followed: `docs/decisions/2026-12-06-web-home.md`, `2026-12-12-web-home-track-page.md`, `2026-12-16-pi-subagent-status.md`, `2026-12-10-one-stored-run-state.md`. The plan should stage it: engine state, feedback, Home list, Track and peek, activity strip, Floor; each stage ships alone.

Not settled, and it blocks only the Home list stage: the icons (state, repository symbols, views) and the exact layout of the rail. The owner refines them on `v-kit2` while the first two stages, which draw nothing new, are built; the Home list stage starts when he says they are right.

## Decided after approval (2026-12-22)

The owner decided these for the later stages. Where the rest of this file differs, this list wins.

- The words for a state are "Needs you" and "Working". The word "move" is not used for a state, and the Group switch reads "Repo | Status".
- The rail shows the views first: Home, Backlog, Done this week. Below them, under the heading "Repos", is the repository filter. It stays when the view changes, and the page title shows it.
- Floor is a switch on Home ("View: List | Floor") and not a page. It shows only when the window is wide enough.
- The Start work choices read Terminal, In Forge and Sandboxed. The person does not see the word "relay".
- Forge picks a repository's icon from a small set by the repository's name. A line `icon: <name>` in that repository's dev-loop file sets another one.
- Rows carry no repository icon when they are grouped by status. Answer, Review, Merge and Release each have their own icon.
- Every empty state says what is empty, why, and one next action.
- The Forge logo goes to Home.
- Yellow in the activity strip means that the run waited for the person.

## Cut and why

- Benches (a column per repository) and Trace as the home screen: shown and not chosen. Queue's cross-repository list survives only as `Group: Move`.
- A command palette, pinning, snooze, push notifications: nothing breaks without them.
- Forge verbs for actions (stoke, quench): plain words are the glossary's.
- A debounce or minimum display time in the app: the state is made right in the engine instead.
- The forge look of the first rounds (hot metal, ember colour) and the looks `v-refined`, `v-ledger` and the first `v-kit`: shown and not chosen.
- Every mockup folder but `v-kit2/`: delete them in the first commit.

## Open questions

- Answered, verified here on Claude Code 2.1.355 with a background shell task: the `Stop` input carries `background_tasks` (each with `id`, `type`, `status: "running"`), so rule (a) reads it and needs no new hook. When the task ends, the session wakes with a `UserPromptSubmit` (its prompt is a `<task-notification>`), and the next `Stop` has an empty list. Documented and not yet verified here: the same list names background subagents. The plan's first task holds one such payload as a fixture, with a subagent in it. Codex and omp have no such signal: for them only rules (b) and (c) apply.
- Answered: the activity strip is drawn from the hook events that the engine logs for each run (`runs/<card>/prompt-seen.jsonl`, Sandboxed and Full access alike), which `muster status --json` reads as 24 five-minute buckets (`activity`), with commits from `git log`.
- Does a Sandboxed row flicker too (`asking` to `working` when "the quiet session moved on")? Not traced; check before closing the state stage.

## Deviations

- T1 commit d2eeaa59 — deviation: `hooked` clears `helpers` and `stop_at` in one place, for every state but `stopped`, so a dialog after a Stop clears them too (review p3). Ruled, not changed: in a terminal with no multiplexer a helper's own events still reach `hooked`, as before this change; forge needs a multiplexer — not fixed: none
- T2 commit aba06638 — deviation: `busy` uses `wrapping(s, now)` itself, not the end of its text (without a reading it can only mean helpers); `reference.md` also names the 15 minute end of the reading rule (review p3s) — not fixed: none
- T3 commit e60ca2bf — deviation: none. Ruled, not changed (review p3): a sweep that meets a Stop's read skips that run once and does its work at the next one, as it does beside any other holder of the run's lock — not fixed: none
- T4 commits c0d1e145, 923b7eff — deviation: the glossary entry also names the pull request reading (review p3). Ruled, not changed (review p3): `homeRow` keeps its `circle-dashed` icon as the plan asks, though the card that Home draws does not read it — not fixed: none
- review commit 4417ab19 — deviation: `muster archive` waits up to 10 s for the run's lock, since each Stop now holds it while GitHub answers; `read_pr` never saves over a newer reading; the glossary's Tone entry and the reference's `muster reply` row name every state — not fixed: https://github.com/jasonrr/forge/issues/851, https://github.com/jasonrr/forge/issues/852
- activity T1 commit 1ed61de3 — deviation: none. Ruled, not changed (review p3): in a Sandboxed run a parallel tool that ends while a permission dialog is open ends the `waiting` mark early; the open request itself stays on the row, and telling the tools apart would need the request files in every tool hook — not fixed: none
- activity T2 commit d737982d — deviation: none. Dropped (review p3, a helper's dialog hides the tool calls of the main agent): the three callers drop every event with `agent_id` before `hooked` — not fixed: https://github.com/jasonrr/forge/issues/855
- activity T3 commit 218febcb — deviation: none — not fixed: none
- activity T4 commit f401eaa1 — deviation: commit 9c2a2891: the comment and `docs/surfaces.md` say that the lists move with the clock too, not only `end` (review p3), so a later stage keeps all of `activity` out of the digest — not fixed: none
- stage 2 T1 commit 371163fe — deviation: none — not fixed: none
- stage 2 T2 commit 16146cc6 — deviation: none (two engine reads at once: the last one to end wins for up to 5 s, as the plan accepts; the engine refuses an answer to a request that has its answer) — not fixed: none
- stage 2 T3 commit 4afbadf2 — deviation: one test more, for the steps of a Sandboxed draft start, and AGENTS.md names all five steps (review p3s). A Merge typed as a note shows no step: the engine takes the typed label as the choice, as before — not fixed: none
- stage 2 T4 commit da1a37f2 — deviation: c1058c9f on top: taps.js finds a button with no name by its label (review p2: one row can have two forms with the same fields), and four more of Home's own labels have a doing form (p3) — not fixed: none
- stage 2 T5 commit e819bf7e — deviation: none in the code; the app.test.js block was put two lines lower, after the T4 fix moved the file. The first tap of a Merge shows "Merging…" also while the server only prepares its confirm, as the plan asks — not fixed: none
- stage 2 review commit 7eafd96a — deviation: a model of the agent menu says "Starting…" and Done says "Recording…" (review p3s). Ruled, not changed (review p2): Release now and Roll back still wait for a start that runs, because the release origin's answer stays behind `act` too, as the plan asks — not fixed: https://github.com/jasonrr/forge/issues/853
- activity review commit 796c7939 — deviation: `commit_times` reads the run's clone, not its worktree, so a Sandboxed run's own .git file names no git config for a command outside the wall, and it asks for no signature check — not fixed: https://github.com/jasonrr/forge/issues/855, https://github.com/jasonrr/forge/issues/857
- UI state map (PR #856), T1 commit 7b968e81, 0b5d75d2 — deviation: after review the engine test also covers the held questions of `progress.HELD_BY_OTHERS` — not fixed: none
- UI state map, T2 commit 15b2f42d, 0b5d75d2 — deviation: two modifiers added after review (a stopped run that is also blocked, a pull request GitHub says is merged) — not fixed: the five known statuses in `DIFFERS` and the headline of a finished run, as planned
- UI state map, T3 commit 187b8d58, 004ce42a — deviation: more cases for `answered` after review, and its comment says what `main.js` still does — not fixed: none
- UI state map, T4 commit 90286612, fb647206 — deviation: a tap remembers that its form left the screen, so the walk has 12304 states and not 8560; leaving while a confirm is open is named as left out — not fixed: https://github.com/jasonrr/forge/issues/853
- UI state map, T5 commit 2bc0b490 — deviation: after review two sentences of `home/AGENTS.md` and one of this file say less, to match the code — not fixed: none
- home-data (part 3a, PR #858) T1 commit aa62a9db — deviation: none. Dropped (review p3): the engine's own messages that say "relay" are on the plan's list of what it leaves out — not fixed: none
- home-data (part 3a, PR #858) T2 commit a80b046e, f2d5ec8a — deviation: after review a Full access run that waits for a message is `answer` beside any Merge that cannot be tapped now, also one that only waits for its checks (the plan's table said only a stuck one); every blocked agent counts and not only the first; a row in Needs you no longer draws the sign of Wrapping up. Ruled, not changed (review p3): a blocked row with an undelivered answer can still draw that sign, as before — not fixed: none
- home-data (part 3a, PR #858) T3 commit bd508c38, f2d5ec8a — deviation: `runs.where` is `sandbox` only for a run that is locked in, so a record of the old builder says no place (review p3). Dropped (review p3): a run with no run state gives no phase; the engine always prints one — not fixed: none
- home-data (part 3a, PR #858) T4 commit 3e43c7e2 — deviation: none — not fixed: none
- home-data (part 3a, PR #858) T5 commit 6ce57fb2 — deviation: none — not fixed: none
- home-data (part 3a, PR #858) T6 commit 6cefac57, d4cf4a63 — deviation: after review the default place is off too when its known list has no installed agent, and a Sandboxed start with no muster answers the reason that the dialog shows. Ruled, not changed (review p3): a list of agents that could not be read says that none is installed, as the plan's test asks — not fixed: https://github.com/jasonrr/forge/issues/859
- home-data (part 3a, PR #858) T7 commit 91e5cb8e — deviation: none. Ruled, not changed (review p3): a dev-loop file that cannot be read is tried again after 5 s, as for a repository with a row — not fixed: none
- home-data (part 3a, PR #858) review commit 9053d40a — deviation: Sandboxed is off with its reason when no agent is installed, as the two other places are; the counts of a repository are `repoCounts` in `home/model.js`. The plan leaves `main` with this pull request; its wire contract, which part 3b reads, is https://github.com/jasonrr/forge/blob/52723852d388d350a11b1839036a07ed311e801a/docs/plans/2026-12-22-home-data.md#the-wire-contract — not fixed: https://github.com/jasonrr/forge/issues/859
- home-screen (part 3b, PR #866) T1 commit 274ed2c0 — deviation: none — not fixed: none
- home-screen (part 3b, PR #866) T2 commit 20ee6c6a — deviation: none. Ruled, not changed (review p3): the filter of `t.line` also reads the agent's own text, so "blocked: need the key" is "need the key", as the plan asks; the row's status says that it is blocked — not fixed: none (https://github.com/jasonrr/forge/issues/867 is fixed on main, #868)
- home-screen (part 3b, PR #866) T3 commit 9803f010, c05ddba0 — deviation: after review only the merge choice of a build request (`merge` on the wire choice, from `reqOf`) and Release now act on a closed row; a send-back, a design, "Leave PR open" and Roll back open it first (p1). Before the first load ends the lists say that Home is still loading, not "Nothing needs you" (p2) — not fixed: none
- home-screen (part 3b, PR #866) T4 commit 7295ea76, 3cdfe88d — deviation: after review the closed row's merge button says "Merge" (its title and value stay the engine's whole label), the Issue and button columns are wider, an open Review row keeps its Review link, and a draft's checks are named in its title. Ruled, not changed (review p3): at 320 px "Release now" touches the plan count; the layout check starts at 360 px — not fixed: none
- home-screen (part 3b, PR #866) T5 commit 8a823785, 8611772b — deviation: after review the note at the top says why Start work is off, a greyed button shows its title, and a phone shows "Nobody is working" beside an idle repository (the plan hid it there, which looked like lost rows). Ruled, not changed (review p3): a greyed button in an open row takes a faint hover colour — not fixed: none
- home-screen (part 3b, PR #866) T6 commit ac2cbb0a, f4f4d4d0, 57fa5b50 — deviation: after review a key typed in a text field stays there (the Backlog search box let `j`, Enter and `n` act on the list, p1), a sent text does not come back when its row closed during the send (p2), a group's heading leaves the top with its last row and an opened row always shows its title (the picture in the brief: no rows were lost, the stuck heading covered its last row) — not fixed: none
- home-screen (part 3b, PR #866) T7 commit d283215b, 5726c1a4 — deviation: after review the CSS that only the removed components used is gone too, and the colour of the first button in an open row has its test back — not fixed: https://github.com/jasonrr/forge/issues/871
- home-screen (part 3b, PR #866) review commit 25490786, 9ae3b449 and the CI fix after them — deviation: the places of Start work are read again with each read of Home while the default place is down, also by the minute timer; rows of another search are never kept; web Home that does not answer has its own empty state (`unreached`); a /api/backlog row always names its button (a server change the plan does not name, so that Resume stays Resume); the search box stays when a search failed; the wheel listener is on the window, a repository in the phone's bar is not draggable, and no timer ends a drag — not fixed: https://github.com/jasonrr/forge/issues/871
- home-start (part 3c, PR #872) T1 commit 9d7edfc1 — deviation: none — not fixed: none
- home-start (part 3c, PR #872) T2 commit e655d187, 940af689 — deviation: after review "Open agent" is off only when the terminal is closed, with that reason; it had the reason of the default place, also when that was Forge (p3) — not fixed: none
- home-start (part 3c, PR #872) T3 commit 97bdbd7c, 2bbc0b5f — deviation: after review a text typed with no repository picked comes back when the last repository has no text or issue left (it could not be reached again), and the walk of two repositories types two texts, so it can tell them apart (p3s) — not fixed: none
- home-start (part 3c, PR #872) T4 commit 391a59a8, 585c03ed — deviation: after review the place, mode and agent of the repository before are not drawn while another one loads, and a tap then saves nothing (p1: they were saved as the new repository's last choices, so Terminal could stand in for its Sandboxed); a text field is 16 px on a phone held sideways too (p3) — not fixed: none
- home-start (part 3c, PR #872) T5 commit 1ac7b48b, f0c6ffe0, 3e965086 — deviation: as the brief asked, the reason of a picked agent that is off stands beside the button and not under the selects, with a rule in the layout check at both widths, and `--shots` also draws the dialog ready, with a place off, with an agent off and refused; after review a scroll with the keyboard up does not go back to the text box (p3) — not fixed: none
- home-start (part 3c, PR #872) review commit cd62318d — deviation: a change to a repository with its own text draws a new text box and tick box (`swaps` in the pick), and `forge.start` holds only the choices that the person made, not every one that was on screen — not fixed: none
- home-track (stage 4, PR #875) T1 commit 44797fbd, f23685b0 — deviation: after review the stream of a track compares the state of its pull request and its issues again (the plan's code left `meta` out for both halves, p2); the Backlog walk of the layout check, which failed once, looks for the hidden row by its key (a race in the walk that was on main before) — not fixed: none

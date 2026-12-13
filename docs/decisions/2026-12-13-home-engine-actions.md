# Home actions: one module runs them, and a row names its own

Paths are from the repository root. From the architecture review of 2026-12-13 (candidates 1 and 2) and the human's ten answers in that conversation. Followed: `docs/decisions/2026-12-06-web-home.md` (the loader core and its adapter; "each row's next step is data from `model.js`"), `2026-12-11-home-answer-block-follows-its-request.md`, `2026-12-11-web-home-keeps-its-place.md` (the confirm digest, #367), `2026-12-12-web-home-track-page.md` (Pause and the step read the engine first), `2026-12-11-release-requests-roll-up.md`, and `docs/learnings.md` lines 41, 479, 690, 884, 885. This design reverses one line of the web-home design, by the human's answers 2 and 5: "Native Home must look and act as it does today".

## Problem

Each Home runs an answer, a Reply and an archive with its own copy of the same steps: make the command line, run it with a time limit, make the printed line, read the engine again (`home/server.js` :168-225, `herdr/mods/forge/main.js` :323-362). `model.js` gives only the command line. The checks differ. Web Home refuses a pick that is not one of the request's choices, and a yes for a request that changed since the confirm was shown (a digest; `checks`, `rule` and the question text can change under one request id). Native Home has neither. Web Home reads the engine and asks git for the branch before Pause or a row's step starts an agent (learning 884: a second agent in a worktree that a run owns); native Home starts the agent from data that can be a minute old. The rule "what does this row's button do" is an if-chain in each Home (`actOf` in `server.js` :33-47, which says it copies native Home; `homeView` and `next` in `main.js` :432-455, :534-541), and "a run that owns its worktree gets no second agent" is in both.

## Chosen approach

The human's answers are marked (A1) to (A10). The rest are choices of this design.

1. **The engine action module is part of `herdr/mods/forge/load.js`** (A1): methods of the loader core, no new file. It reaches the machine only through the adapter it has (`exec`, `openAgent`) and takes `on`, so both adapters (`herdrAdapter`, `nodeAdapter`) serve it.
2. **Five actions** (A3): answer a request, Reply, archive, Pause, and a row's step. Each does the whole action: its checks, the command or the agent start, the printed line, the read of the engine after. Each gives back one of three results: **done** (the line to show, and whether it is bad), **confirm** (the words to ask, and a token for what was shown), **refused** (why; nothing ran). A Home gives the input and draws the result. It runs no `muster` command and calls no `openAgent` for these five by itself.
3. **Checks for an answer, for both Homes** (A2). A pick must be one of its question's choices. An answer that `confirmOf` asks about gives **confirm** first; the token is web Home's digest (the words shown, `questions`, `choices`, `release`). A call with a token reads the engine first; when the digest differs it runs nothing and gives **confirm** again with the new words, or **refused** when nothing asks now. The confirm words are the module's: a Merge names the checks ("Checks: …") in both Homes, as web Home does now. `load.js` imports no `node:` module (`load.test.js` forbids it, and no `node:` import is proved inside the Herdr mod), so the adapter may give `digest(text)`: web Home's gives sha1, as now, and native Home's gives none, so its token is the text itself, kept in the view.
4. **Checks for Pause and a step, for both Homes** (A5): read the engine first, and run nothing when that read failed (`unread`); the row must still offer that action; ask git for the worktree's branch, and run nothing when it is not the branch the surface showed (`moved`). The words are web Home's of today. In native Home the checks run before Herdr's Remove dialog opens too.
5. **Each surface keeps how it does a thing.** Web Home keeps its tap memory (`taps`, A6), its confirm page, its lock and its forms. Native Home keeps the agent kind picker, Herdr's Remove dialog (A7; the module takes the picked agent kind as input), the two-tap Archive, and the Answer block's state (`ask`). Native Home draws a **refused** line where it draws a failure line today: at the request for an answer, in Home's warnings (beside "Archive failed") or the track pane's message line for Pause and a step.
6. **`herdr/mods/forge/model.js` names a row's action as data** (A4): one function gives, for a lane and a row, the row's main action and whether Archive is offered. The kinds cover every button either Home draws on a row: none, answer, Reply, open the run's tab, start from an issue, start from a draft, the design-needed start, and the next step's kinds (pull request, focus, remove, agent). A Home maps each kind to its own tap and draws nothing for a kind it cannot do. The worktree-owner rule lives only there. `actOf` and `homeView` keep only the mapping.
7. **Three pull requests** (A8): (1) answer, Reply and archive through the module, with item 3; (2) item 6, with a walk: one test drives every action kind through the real code of both Homes (`createApp` for web Home, `fake-herdr.js` for native Home) and fails on a kind a Home neither draws nor skips by name; (3) Pause and the step through the module, with item 4.
8. **Tests** (A9): new tests go through the module with `fake(run, over)` of `load.test.js`, and through the row-action function with the contract fixtures. A test in `model.test.js` that calls a small helper directly (`answerArgv` :822, `confirmOf` :1046, `archiveArgv` :1119, `draftStep`/`designStep` :1168, `nextStep` :1178, `replyArgv` :1272) is deleted when a new test covers the same behaviour; the helper then loses its `export` if nothing else imports it. The lock, page and `fake-herdr.js` tests stay. No test opens Herdr (learning 41): the human looks at native Home in Herdr once before each of the three merges.
9. **A comment marks each part that stays in a shared file** (the human's request of 2026-12-13). At the head of the engine actions in `load.js` and of the row-action function in `model.js`, a `ponytail:` comment says that the part is a candidate for a file of its own, and when: a sixth action, a second kind of token, or state that the actions keep between calls for `load.js`; a row action that needs more than the row and its lane for `model.js`. The pull request that adds the part adds its comment.
10. **Words.** `GLOSSARY.md` gets **Action**: "What a tap on a row of Home does: an answer, a Reply, an archive, a Pause or the start of an agent" (A10), in pull request 1. New names use it. Old names with "step" stay. `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` say where the five actions and the row's action live, in the pull request that moves each.

What a person sees change, in native Home only:

```
Needs you
▾ forge · Merge #571 "Home actions through one module"            Answer
    Review  build
    Merge now, as it stands? Nothing is deployed until it is released
    to production. Checks: 2 passed, 1 running.
    This request changed. Nothing ran yet.
    [ Merge ]  [ Cancel ]

⚠ The runs on this machine could not be read (muster status exited 1). Nothing ran. Try again.
⚠ That worktree is now on feat/other, not on feat/home-engine-actions. Nothing ran. Refresh, then try again.
```

## Cut and why

- **A new file for the module** (A1): `load.js` has the runner, the status read and both adapters. Item 9 says when to move it.
- **Tap memory in native Home** (A6): it would be state shared between the views of the mod, and native Home shows the new agent at once. No fault asks for it.
- **An agent kind picker in web Home** (A7): no one asked for it.
- **Renaming the old "step" names** (A10): each rename grows the `RETIRED` list of `hooks/glossary.test.sh`; it is its own job.
- **Moving the Answer block's state out of `main.js`**, and **splitting `model.js`** (status reader, lanes, prompt text): review candidates with no fault behind them.

## Open questions

None.

## Deviations

- T1 commit bfc60127 — deviation: none — not fixed: none
- T2 commit dd3b3246 — deviation: none — not fixed: none
- T3 commits ffec474c, 83d991f2 — deviation: `sendAnswer` and `sendReply` return when that request or run is already busy, because the review proved that two taps before the next draw ran the command twice (an old fault, fixed here) — not fixed: none
- T4 commits 6325d949, 6cb9f98b — deviation: the Home agent file also says that only `answer` gives confirm and that `digest` is in the adapter, because the review found both sentences not exact — not fixed: none
- review commit fb1dea82 — deviation: `ask.busy` is a set of request ids and run cards, and the end of an answer closes only its own confirm. With one mark, the new first tap that only asks freed the buttons of another request that still ran. Two assertions of `answer-line.test.js` that read the mark changed with it — not fixed: https://github.com/jasonrr/forge/issues/571 https://github.com/jasonrr/forge/issues/572 https://github.com/jasonrr/forge/issues/573

Pull request 2 of 3 (#574):

- T1 commit 09665f91 — deviation: none — not fixed: none
- T2 commit b6d10d8e — deviation: none — not fixed: none
- T3 commit 490aecc3 — deviation: none — not fixed: none
- T4 commit 87e000db — deviation: none — not fixed: none
- review: no findings, no fix — deviation: none — not fixed: none

Pull request 3 of 3 (#577):

- T1 commit 149313ae — deviation: none — not fixed: none
- T2 commit 53e6cc59 — deviation: none — not fixed: none
- T3 commit b0e67d88, b108541d — deviation: review fix: the plan's code used the tap's own `cx` after an await, which Herdr refuses; a step and Pause now work in `cx.spawn`, and Archive, which had the same fault before, too. `tap()` in `fake-herdr.js` proves it — not fixed: none
- T4 commit f619c487 — deviation: none — not fixed: none
- T5 commit 93dbb478, e972716c — deviation: `keptPicks` stands above the comment of `callOf`, not between the two — not fixed: none
- T6 commit 738bb60a, e3281535 — deviation: the sentence on `step` also says that a changed label runs nothing and that only an item with a worktree has the branch check — not fixed: none
- review commit c7880b6a — deviation: `startOnce` in `main.js` starts one agent at a time for each worktree, because the read of the engine before a start gives time for a second tap; it ends with the start and is no tap memory. The merge of `main` gives `step` a `script` and the step's `model` (#576) — not fixed: https://github.com/jasonrr/forge/issues/578, https://github.com/jasonrr/forge/issues/579

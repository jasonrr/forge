# Native Home: one agent per tap, a refusal you can read, and one next step

Paths are from the repository root. Fixes #575, #578 and #579, the faults left by `docs/decisions/2026-12-13-home-engine-actions.md` (pull request #577). Followed: that design, `2026-12-12-web-home-track-page.md` (web Home's tap memory) and `docs/learnings.md` lines 478, 883 and 958. This design reverses one line of that design's "Cut and why": "Tap memory in native Home". The human asked for the three fixes on 2026-12-13 and knew of that line.

## Problem

- **#579.** `startOnce` (`herdr/mods/forge/main.js`) marks a running start in the view (`this.starting`) and drops the mark when the start command was sent. Home and the track pane are two views, so a tap in each starts two agents in one worktree. A second tap before the new agent shows on the row starts a second agent too. A draft's button (`draftStart`) has no mark at all.
- **#578.** The track pane draws a refusal as `saveMsg` on the line of the tabs, in a part that does not shrink. A long text can push the tabs away or lose its end. A refresh does not clear it. It says "Tap Refresh", and the pane has no Refresh button.
- **#575.** The "Brainstorm" and "Plan" buttons of an empty doc tab (`begin`) start `/forge:start` in the worktree with no read of the engine and no branch check, also when an agent already works there. The pane's NEXT button starts the same skill, with the checks.

## Chosen approach

1. **One tap memory, in Herdr's `shared()`** (#579). One key, `forge.taps`: the start's key (as `startOnce` makes it now: machine and worktree, or repository and issue) to the time until which a second tap starts nothing. `startOnce` writes it in the tap itself, before any await, and it replaces `this.starting`. A start that was refused or failed, and a removal that Herdr's own dialog took over, deletes its mark. The mark holds while the start runs, five minutes at most (a view closed in the middle must not hold it for ever), and for 60 seconds after a start that worked, as in web Home. Each write drops the marks that ended.
2. **A second tap in that minute says why it does nothing**, where that view draws a refusal: "An agent is starting there, or started less than a minute ago. Nothing ran. Look for its tab, or try again in a minute." The step and Pause stop each other, as in web Home.
3. **A draft's button uses the same memory** (a choice: the same fault in the same file). Its key is the repository and the draft's slug. This is for a button that starts the agent itself. Where a run can be started, the button opens the Start dialog, which has its own flag (`launching`) and closes after the start.
4. **The trade-off of the tap memory.** It is state that all views of the mod share, and Herdr keeps `shared()` in `shared.json`. The cost is two small writes for each start, and each write draws every mod again. After a good start, a person who wants a second agent in that worktree from Home must wait one minute, also when the first agent stopped at once. In return, one tap gives one agent, whichever view it was in. The memory holds times only. It is not a record of agents, nothing else reads it, and losing it costs only the guard.
5. **The pane's messages get a line of their own under the tabs** (#578), over the full width, and the text wraps. A refusal of Pause or of a step moves from `saveMsg` to the pane's own `stepErr`, and `refresh` clears it at its start, as `refreshHome` does in Home. `saveMsg` (saved, merge failed, save failed) is drawn on the same line, because its failure texts are as long, but a refresh does not clear it: it can say that the person's text is still in the editor.
6. **The refusal names no button** (#578). In `moved` (`herdr/mods/forge/load.js`), "Tap Refresh, then try again." becomes "Try again after the next refresh." It is true in both Homes.
7. **An empty doc tab shows the track's next step** (#575): the same button as NEXT, with the same label, agent picker and checks (`nx` in `renderDetail`). `begin` is deleted. The heading "NEXT" over that button becomes "NEXT STEP" (the human, 2026-12-13: "Next" alone does not say what it is next of). The label is then "Start", "Plan", "Resume" or "Review", and "Open tab" or "Answer" when an agent works or waits there. It is not drawn when the step is "Remove worktree", which does not belong in an empty doc, or for a worktree that a run owns, as now.
8. **Tests** run the real `main.js` on `fake-herdr.js`, whose `shared()` becomes a real store that its views share: two views and one worktree, a tap after the start, a mark older than a minute, a refusal that frees the button; the empty doc's button on a moved branch; a refusal drawn under the tabs and cleared by a refresh. `herdr/mods/forge/AGENTS.md` says where the memory and the line are. No test opens Herdr, so the human looks at native Home once before the merge.

The track pane, after a refused tap on an empty Design tab:

```
 home-action-follow-ups  fix/home-action-follow-ups      [in progress] [Pause → issue] [claude ▾]
 Design   Plan   PR   Issues (3)
 ------------------------------------------------------------------------------------------
 That worktree is now on feat/other, not on fix/home-action-follow-ups. Nothing ran. Try
 again after the next refresh.
 ------------------------------------------------------------------------------------------
 no design on this branch yet                                        | WAITING ON
 [Start] [claude ▾]                                                  | you, to start
                                                                     | NEXT STEP
                                                                     | [Start] [claude ▾]
```

## Cut and why

- **A mark that ends when the new agent shows.** Herdr's `run()` gives no id for the tab it opened, so native Home cannot tell the new agent from an old one. A minute is enough: a working agent then changes the button to "Open tab".
- **One tap memory for both Homes.** Web Home is another process and cannot read `shared()`. A tap in each can still start two agents; no issue asks for it.
- **A "Started" button.** It needs a timer to draw itself again after the minute. The line says the same.
- **A Refresh button in the track pane.** The pane reads again by itself each minute.
- **The agent that resolves a save conflict** (`save`). It has its own guard (`saving`), and it must start beside an agent that works.

## Open questions

None.

## Deviations

- T1 commit e13b8649 — deviation: the dispatching session made the edits from the plan's proved code itself, with no coder, and saw each new test fail first (T2 and T3 too) — not fixed: none
- T2 commit 74e52c82 — deviation: none — not fixed: none
- T3 commit 36b9be65 — deviation: none — not fixed: none
- review commit c6666da7 — deviation: the mark holds the time until which a tap starts nothing (five minutes at most while the start runs, then a minute), not the time of the tap: a start on a slow remote machine can take longer than a minute. The refusal's words changed with it — not fixed: none

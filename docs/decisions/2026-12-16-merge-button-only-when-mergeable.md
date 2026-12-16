# A Merge or Release button that cannot work is grey and says why

Engine paths are relative to `engine/`. Follows `2026-12-08-one-answer-who-must-act.md` (the engine is the one place that says who acts), `2026-12-08-why-carries-the-check-result.md`, `2026-12-11-release-now-needs-a-passed-ci-run.md` and `2026-12-13-home-engine-actions.md`. Branch `fix/merge-button-only-when-mergeable`, draft PR #677.

## Problem

A request is made from one fact (the pull request is ready; the change is merged), and its tap checks more (`decisions._merge`: passed checks, a clean merge state; `release.tested`: CI's result). So on 2026-12-16 Home showed "Merge PR #666" while checks ran, while it conflicted with `main`, and under "Agent's move" while the agent worked on it; "Your move: the merge is your decision" with no button; and "Release now" while CI ran on the merge commit. Each tap was refused.

PR #677 hid the request until the tap could work. Its review found four faults that all come from hiding: the request is made again as a new one each time (#678), a hidden release had no place for its reason and needed time limits, a row had no reason, a `[skip ci]` commit got a button that never works (#679). The human chose on 2026-12-16 to rework it.

## Chosen approach

**One request, and the engine says when its tap cannot work.**

1. **The request is made as before #677**: once per head when the pull request is ready (`track.ask_merge`), once per merged change (`release.ask`, `release.standing`). Remove from #677: `track.HELD` and the take-back in `track.sweep`, the green gate before `ask_merge`, `release.ci_waits` and its limits. A request is never ended because it cannot be tapped now.
2. (The word is `unready`, not "blocked": `GLOSSARY.md` gives "blocked" to how a run stands, and `inbox.blocked` and Home's `run.blocked` exist.) **`decisions.unready(req)`** returns `None` or `{"label": <the choice it stops>, "why": <one line>, "stuck": bool}`. It reads saved readings only (no GitHub call when a surface lists). It uses the same checks as the tap, so the two cannot disagree: put each check in one function that both call.
   - Merge request (kind `build`, the choice whose action is `merge`), Full access and Sandboxed: GitHub's merge state is not one the tap takes (`its checks still run`, `it conflicts with <base>`, `the check <name> did not pass`, `its checks are not read yet`). For a Full access run also: the checks are not green, and `the agent works on it` (a live session is `working` or `asking`). `_merge` gains that last refusal.
   - Release request (`release.ask` is `release` or `waiting`, the choice `Release now`): `release.tested` does not pass for its commit: `CI still runs on <sha>`, `no CI run tested <sha>`, `CI did not pass on <sha> (<link>)`, GitHub not read. The release pass saves this reading beside the release record each pass; `Don't release` is never stopped.
   - `stuck` is true when nothing changes it without a person or an agent: a conflict, a failed check, failed CI, no CI run. False while something still runs or is not read yet.
3. **`inbox.requests` prints `unready`** (before `tool`; `api` stays 3) and, while unready, changes the question text of the copy it prints (as `decisions.advised` does): "PR #666 is not ready to merge: its checks still run." / "PR #668 is merged into main. It cannot be released yet: CI still runs on 395b206." When `stuck` and no agent works: "The agent stopped, and PR #666 cannot merge: it conflicts with main. What should it do?" The saved request keeps its text.
4. **`inbox.answer` refuses** the unready choice with the same `why`, before anything runs. `_merge` and `release.move` keep their checks as the second guard.
5. **Who acts** (`track.answer`, and `progress.who_acts` for a Sandboxed run and a merged change): `human` only when the request is not unready, or is `stuck` with no agent at work. Unready and not stuck: `nobody` (`session` while the agent works). The row's `why` is the same line as the request's text. In the stuck case the run takes a Reply, and the typed note reaches the agent; the plan finds whether a Full access build request's note already does that and keeps one path.
6. **Both Homes draw, and decide nothing**: `model.js` reads `unready`; the button whose label is `unready.label` is drawn disabled with its usual name (`Button` in `ui.js` has `disabled`; web Home adds the attribute and a `button:disabled` rule); `actions.js` `answer` refuses that pick with `why` before the confirm. The reason is in the question text and the row line, not on the button (the human's choice).
7. **A reading that waits is read again sooner**: while a build request's verdict is `wait`, its checks are read again after 60 s, not `CHECKS_OLD` (180 s). Without this the button stays grey up to 3 minutes after the checks pass.
8. **A walk in the same PR**: `tests/test_track_walk.py` and the release walk drive each `unready` reason through `status.snapshot()` and a refused `decisions answer`, then clear it and tap. Contract fixtures (`tests/contract/status/`) and `herdr/mods/forge/contract.test.js`, `row-action.test.js` get the key.

Mockups the human approved (2026-12-16):

```
● Waiting                                   (In progress)
full access · PR #666 is not ready to merge: its checks still run
Review
PR #666 is not ready to merge: its checks still run.
[ Merge PR #666 ]  (grey)

● Your move                                 (stuck, agent stopped)
The agent stopped, and PR #666 cannot merge: it conflicts with main. What should it do?
[ Merge PR #666 ]  (grey)
[ or type what to change: it is sent back      ]  Send note

● Waiting
PR #668 is merged into main. It cannot be released yet: CI still runs on 395b206.
[ Release now ] (grey)   [ Don't release ]
```

Closes #678 and #679.

## Cut and why

- **Hiding the request (PR #677 as it was).** It needs a take-back, a re-make and time limits, and has no place for the reason.
- **Homes working the reason out from `checks`.** Two more copies of the tap's rule; the engine is the one place.
- **The engine sending the stuck agent back by itself.** The human chose to be asked: "What should it do?"
- **The reason on the button.** The question text and the row line carry it.
- **A way to release a `[skip ci]` commit.** Its button is grey with the reason; a later tested commit's release carries it.
- **Roll back and the other release requests.** No report of a refused tap there.

## Open questions

None.

## Deviations
- T1 commit c4542124 — deviation: the plan's Verify grep fails on release.py's HELD, which main has too; checked instead that the tree equals the merge base plus the plan and design; no reviewer, since the diff to the merge base is empty — not fixed: none
- T2 commit 2d3164c0 — deviation: none — not fixed: none
- T3 commit 45179df1 — deviation: none — not fixed: none
- T4 commit f21a63ed 54f809dc — deviation: test_review_end.py asserted a Sandboxed Merge request keeps its recommended button on BEHIND/DIRTY/BLOCKED; updated to the design (no recommended button while unready, the text says why); test_cards.py fails after test_track_walk.py in one run, also on main — not fixed: none
- T5 commit f23c6ca1 — deviation: test_the_walk needed the s3 stop event to carry ADDRESS and the fake multiplexer alive for the reply assert; test-only — not fixed: none
- T6 commit 209e844f — deviation: none; test_cards.py and test_state_walk_words.py fail when run after test_track_walk.py in one pytest process (also before this task); the full suite passes — not fixed: none
- T7 commit 12398293 8ff6bd92 — deviation: fix round: a typed note equal to the unready label was not refused (engine inbox.answer and Home actions.js); both refuse it now — not fixed: none
- T8 commit bd58c49c — deviation: learnings bullets went under the heading earlier tasks had opened; fixed a list comma in the ready clause — not fixed: none
- review commit 3f9d15c3 — deviation: a Full access note goes to the agent only on an open, not stale request and when it names no choice; a refused merge state is read again after 60 s — not fixed: https://github.com/jasonrr/forge/issues/685 https://github.com/jasonrr/forge/issues/686 https://github.com/jasonrr/forge/issues/687

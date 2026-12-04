# A pipeline stop carries a reason code

Issue: https://github.com/jasonrr/forge/issues/239. Code paths are relative to `engine/`.

## Problem

`muster/pipeline.py` decides what to do after a stop by matching the words of its own message. `stop` retries once when the text before the first colon contains a phrase in `RETRIED`. `orchestrator.CLASSES` uses seven patterns to decide whether the run's orchestrator may answer. `what_stopped`, `retry_because` and `retry` read the same sentences again. A reworded message changes the behaviour with no error (`docs/learnings.md` has the same mistake with "Sent ✓").

## Chosen approach

`stop(run, state, why, code=None, unpushed=False)`. `why` stays the sentence people read, word for word as today. `code` is a short string, and every decision reads it and never `why`.

| Code | Stops | Retried once | Orchestrator class |
|---|---|---|---|
| `session` | a session did not start, ended before its step was done, or lost its connection | yes | none |
| `findings` | a reviewer or re-reviewer left no usable findings (`lens_findings` too) | yes | none |
| `report` | the debugger did not finish | yes | none |
| `publish` | publishing failed (`conflicts.land` too) | yes | none |
| `nothing` | publishing failed because there is nothing to publish | yes | none |
| `coder-blocked`, `reviewer-blocked`, `planner-blocked`, `debugger-blocked` | that role is blocked | no | stuck |
| `unchanged` | the coder changed nothing for this task | no | stuck |
| `task-rounds` | a task is still failing after its rounds, also when the pull request was closed while parking | no | stuck |
| `branch-check` | a task's check failed after the branch fix | no | stuck |
| `branch-unchanged` | the branch fix changed nothing | no | stuck |
| `unfinished` | the pull request is not finished | no | stuck |
| `plan-rounds` | the plan is still failing after its rounds | no | plan |
| none | everything else: a dialog, "a session is blocked", findings that could not be parked, "could not skip", a plain `adhoc.said(error)` | no | none: the human answers |

- `RETRIED` becomes a tuple of codes and `orchestrator.CLASSES` a dict of code to class. A code in neither, or no code, is asked of the human at once. `unpushed` still means never retried and always the human's.
- **Codes inside an exception.** `publish.publish` raises a `LaunchError` subclass for "nothing to publish", so the steps that publish can tell `nothing` from `publish`. `pipeline.publishing()` raises a subclass too, so `conclude_step` passes `publish` for it. Both keep their messages. Except for these two, the caller already knows the code.
- "(muster already retried this step once)" stays in the sentence. `retry_because` is told so by an argument, not by reading the ending.
- **Saved state.** `stop` saves `code` in pipeline.json beside `why`, and whatever clears `why` clears it. `retry` is the only reader of a saved reason that decides anything (a refused publish is published again without a new session; `nothing` starts a fresh coder). A run stopped before the upgrade has `why` and no `code` key: there, and only there, `retry` reads the old sentence.

Followed: `docs/decisions/2026-12-01-no-waits.md` (what is retried) and `docs/decisions/2026-12-01-orchestrator.md` (who answers). Neither behaviour changes. Tests that call `stop` or `classify` with a sentence pass a code instead, and one test stops with a reworded sentence and the same code and gets the same behaviour.

## Cut and why

- **An enum or a Stop class.** Strings in two tables do the same, and they are saved as JSON as they are.
- **Codes for every `LaunchError`.** Only pipeline stops are matched by words.
- **Translating old sentences to codes for every reader.** Only `retry` decides from a saved reason.

## Open questions

None.

## Deviations

- T1 commit 7d512a4 — deviation: none (d550fa2 tidies three lines) — parked: none

# Hand-off fixes after phase 2

Phase 2 of the forge and muster merge was the first phase built by a handed-off pipeline on this repository. The run worked, and it showed faults that will meet every later handed-off phase. They are recorded as findings 1 to 12 in `docs/plans/muster-findings.md` on `feat/forge-muster-merge` and as issues #118, #119 and #120. No plan for phases 3 to 9 fixes them. This design fixes them before phase 3 is handed off. It is built together, not handed off, because the hand-off machinery is what is being fixed.

## What changes

1. **A role's shell lines are no longer refused by Claude Code's command check** (finding 7). A Claude role's settings gain the permission rule `Bash`. The wall stays as it is: the sandbox is on, fails closed and allows no unsandboxed command. Tested on 2026-11-29 with a role's own settings: without the rule, `FOO=1 echo hi | tail -1` and `mkdir -p a/b && cp … ; echo "exit=$?"` are refused in `dontAsk`; with it they run, and `touch ~/x` and `ls ~` still fail with "Operation not permitted". The prompt line that tells a role a refused command "is not retried in another spelling" (`engine/prompts/role-command-check.md`) goes, since nothing refuses any more.
   - Cut test: what does the command check stop that the wall does not? Nothing found. It refused 28 of 47 sessions' harmless lines and left five roles without a run of their check.
2. **A Claude role has a writable temp folder** (finding 8): `TMPDIR` is the run's `cache/tmp`, as it already is for Codex roles and for the check muster runs.
3. **The role brief says what its check is for** (finding 4): one sentence in the coder and reviewer prompts: run the task's check; a wider run (a whole suite) can fail for reasons of the wall and is the coordinator's to run. No per-repository setting.
4. **A ruling at a stop binds the next reviewer** (finding 6): a note given with Retry is placed in the reviewer's brief above the task text, worded as overriding it where they differ.
5. **Retry after "publishing failed" retries the publish** (finding 11), with no new coder.
6. **A finished pipeline with a skipped task can be recommended** (finding 12): `muster recommend` accepts its draft pull request; the review names the skip. `muster recommend --help` says the summary needs its "Merge triggers:" and "After merge:" lines.
7. **The last step does not stop on its own push** (#119): `record()` waits for GitHub to show the pushed head (a few tries) before it compares.
8. **The plan commit does not lose work** (#118, #120): `commit_plan` keeps a coder's edits to the plan and design; a `--plan` launch refuses a plan that differs from the base's copy, as it does a design; `record()` commits only its own change to the design.
9. **`muster launch` refuses early** when the login cannot push to the repository (finding 5) and no longer refuses a worktrees folder reached through a symlink (finding 1).

## Cut and why

- **Making the engine's whole suite pass inside the wall** (a fake `hermes` on `PATH`): the suite drives the real Hermes CLI on purpose. The coordinator runs it outside.
- **A per-repository "what cannot run here" setting**: one sentence in the brief covers it.
- **Finding 2** (a scratch install is not the muster a run calls): moot since the cutover; one muster is installed.
- **Plan rules** (a Verify names whole files, no `-k`; finding 9): a rule for plan authors, added to the plan-format text in phase 3, not engine code.

## Deviations
- T1 commit 64e91aa — deviation: none. Review notes, p3: a stale comment about the command check in `tests/test_claude.py` (fixed in the review commit) — parked: none
- T2 commit 6024b90 — deviation: none. Whether `env.sh` wins over the `TMPDIR` Claude Code sets is proven only by the live run — parked: none
- T3 commit 51de000 — deviation: none. Review notes, p3: `tick` clears the note just before `next_task` does (kept: the plan said to leave every other clear); a note typed at a branch-fix stop reaches the branch re-review under the "ruling" heading — parked: none
- T4 commit ee62c72 — deviation: none. The plan asked for a recorded list of started sessions; the tests count them with the state's `seq` instead — parked: none
- T5 commit fe150e9 — deviation: review fix in fe150e9: Merge checks that the pull request is still the run's own before it marks a skipped pipeline's draft ready, and checks again after. The plan did not say `send-back` is refused for such a run until its own review; it is ("no agent is left"). Its plan file stays on the branch at merge; the card says so — parked: none
- T6 commit 5592ca6 — deviation: review fix in 5592ca6: `committed` returns None only when HEAD has no such file, so a failed git read is not taken for "nothing was reviewed". Review notes, p3: a retry whose Deviations bullets changed since the first try is refused as an unreviewed edit; every unfinished answer from `verify` is retried, not only the two that can change — parked: none
- T7 commit 95ba05e — deviation: the plan first said to drop `fresh` so the session's edit would be in the `plan:` commit; the plan review showed no reviewer reads that commit, so the commit keeps the launched text and the edit is written back for task 1's commit. Review fix in 95ba05e: the write-back also happens when the plan commit's push is refused — parked: none
- T8 commit b86a467 — deviation: review fix in b86a467: an `OSError` from the push check (no `gh` on `PATH`) is a refusal too. The two shared fakes are both in `tests/test_runs.py`, not one in `tests/test_role_runs.py` as the plan said. Review note, p3: the push check runs before the "already has a run" check, so a relaunch with the network down is refused for the network — parked: none
- review commit 5954bf4 — deviation: four p2 from the branch review, fixed here: a skipped pipeline's card no longer offers send-back and a typed reply to it is refused with a fresh card; Merge waits while GitHub reports the merge state as UNKNOWN after "ready"; a merged skipped pipeline's card is completed with `adhoc.complete`; `record`'s refusal for an unreviewed edit is `Unseen`, so Skip there blocks the card with the true reason and sets no `branch_skipped`. The live run is done after the merge, because the installed muster is an editable install of the main checkout — parked: https://github.com/jasonrr/forge/issues/123
- review commit (script test) — deviation: `scripts/test-engine.test.sh` is fixed here, outside the plan: its "no Python at all" case ran the real `scripts/test-engine.sh`, which since #116 falls back to `engine/.venv`, so in any checkout with installed dependencies (every role's worktree) the case ran the whole suite on that Python and failed. It now runs a copy of the layout with no `.venv` — parked: none

# Tests and test infrastructure

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## support-connected-machines (PR #22, 2026-11-02)

- The forge repo is public: a manual check run on a private repo must be written up generically (the auto-mode classifier blocked a PR body naming private branches).

## forge-show (PR #53, 2026-11-21)

- `node --test <dir>/` fails on Node 22 (it reads the argument as a file) → write the glob, `node --test dir/*.test.mjs`.

## import-muster (PR #80, 2026-11-29)

- A pipe to `tail` hides a long test run's progress and its exit code → an implementer could not tell slow from hung; write the output to a file and read the file.

## muster: muster (PR #1, 2026-10-07)

- `python3 -m pytest` assumed by the plan, but the system python3 has no pytest → verify commands fail as written; run them inside a project `.venv` (`uv venv .venv && uv pip install --python .venv/bin/python pytest`, then `. .venv/bin/activate`).

## muster: 2026-10-07 carried from rc-intake docs/learnings.md

- A test fake that keys a resource globally when the real system keys it per repo (fake herdr: branch unique across all clones) → a cross-repo bug cannot even be reproduced; key fakes the way the real system does.

## muster: actionable decisions (issue #17, 2026-10-08)

- A muster pane runs `--permission-mode auto`, so a harmless command never prompts → to test prompts live, add a `permissions.ask` rule for one exact command to the throwaway worktree's ignored `.claude/settings.local.json` after launch; Claude reloads it live and the ask rule overrides auto mode.

## muster: slack-acceptance-design (2026-10-20)

- An isolation stub for `herdr` or `gh` placed earlier on PATH → `core.prepare_env` prepends `$HOME/.local/bin:/opt/homebrew/bin`, where the real binaries live, and the production `hermes` launcher runs `python3 -I`, which drops `PYTHONPATH` and so any sitecustomize shim. Intercept at `core.run`, and put the wrappers in the test `$HOME/.local/bin`.

## muster: orca-host (PR #73, 2026-11-12)

- A plan that adds a key to a record, claiming "existing tests pass unchanged" → exact-dict assertions break (test_core links, test_decisions run_of); grep tests for `== {` on that dict before claiming it.
- A test that inspects lazily-filled state (a target link filled only in check()) passes vacuously; run the test against the pre-fix code before trusting it.
- A live check run with the desktop window open does not cover the headless runtime (`orca serve`): pane titles need a renderer → run host live checks in every runtime mode the operator will use.
- A live test that worked only because Orca happened to be quick (a git-made checkout removed or opened at once) hid a launch bug: Orca finds a checkout git made about 16 s later, with no rescan command → wait for a host's discovery on the shared step (open_tab), and have live tests follow the real flow (open a terminal) rather than shortcut it.
- A live test on a fresh untrusted repo leaned on Orca reporting Claude's trust dialog, which it does only sometimes → run live agents in a repo Claude already trusts, as real runs do (worktrees inherit the repo's trust), and leave the dialog mapping to the fake.

## muster: herdr-core-host (PR #84, 2026-11-19)

- A mutation check made with macOS `sed -i` (no backup suffix) edits nothing and the "failing" test still passes, so the check looks done and proves nothing → use `sed -i ''` and confirm the edit with `git diff --stat` before reading the test result.

## muster: standalone-muster (PR #89, 2026-11-21)

- Three reviewers running pytest at once on one machine starved each other (the hermes-param contract tests never finished for two of them) → tell parallel reviewers to run only the files-scoped tests, and run the slow full suite once in the controller.

## muster: test-suite-audit (PR #111, 2026-11-29)

- A list of "known failures" marked non-strict xfail hid tests that failed only under the wrong interpreter → the two real alarms on it (Hermes had reshaped a private name muster writes) were muted with them; a test that cannot run in an environment fails or skips with its reason, never joins a list.
- A drift test read the Hermes source for a string that could appear anywhere in the file → it stayed green through three shape changes that would break the call; check the structure the call depends on (the class's bases, the signature, no override).
- A helper thread looped until the code under test did something → when that code broke, the test hung for hours and swallowed SIGTERM instead of failing; every wait in a test has a bound.
- Parallel reviewers and mutation agents shared one worktree → one saw another's temporary mutation as a failure; each gets its own checkout.

## muster: agent-kinds (PR #112, 2026-11-29)

- A macOS permission dialog can block every process of a CLI at once (Codex, even `--version`, for 15 minutes) → a hang across unrelated commands is the machine, not the change; ask the human to look at the screen.

## muster-cutover (PR #84, 2026-11-29)

- The two `tests/test_bridge.py` tests that hung in a Herdr desktop session pass now, and `scripts/test-engine.sh` no longer filters them → ignore the older `muster:` learnings that tell a planner to add `-k "not sigterm and not pane_answering_as_the_hook"`.
- A plan step that bounds a whole-suite run with an alarm shorter than the suite on the build machine can only ever report "timed out" → bound the specific tests in question, then run the suite once without the bound.

## handoff-fixes (PR #122, 2026-11-29)

- A check that names a filter (`-k`) or a whole suite that cannot pass inside the wall → a regression passes the task's check, or a coder spends its turn proving a failure is not its own. A Verify names whole test files that pass inside the wall; the whole suite is the coordinator's, outside.

## forge-muster-merge-p4-home (PR #127, 2026-11-30)

- Live UI proofs on the person's own Herdr window → a renamed copy of the mod (`mods/forge-p4`, with `mod: "forge"` rewritten) opened as tabs in your own space renders every view on real data, but clicks and keys on the person's display are out of bounds; a plan should say which proofs need a click so they land in the driver's live run, not in the build.

## faster-engine-tests (2026-11-30)

- pytest deletes old `pytest-N` folders under the shared `pytest-of-<user>` root when it starts, and a nested pytest started by a test counts too → a test that spawned pytest took 61 s deleting an old full run's 1.2M files, and the outer run paid the same at start-up where `--durations` never shows it. Give a nested pytest its own `--basetemp`, and keep the files each test writes few.

## fewer-stops (PR #153, 2026-11-30)

- A plan step that says how many tests fail first (task 5: 7 of 9) or how many files change (task 8: "two files", one named) was not checked when the plan was → the implementer reported 6 of 9 and one file. Leave counts out of a plan unless the plan check ran that step alone.

## orchestrator (PR #173, 2026-12-01)

- A plan that says existing assertions "keep passing as written" after a wording change (T7: `SKIP_SAYS`, `what_stopped`) → grep the old strings in every test before saying so; five assertions in three other test files had to change.
- A task that adds a keyword argument to a function other tests fake (T8: `release.merge_rule(..., by=)`) → list every fake of that function in the task's files, or its first run breaks suites outside the file list.

## multiplexer-adapters (PR #198, 2026-12-02)

- `contract.test.js` asserts on skill text (argv tables, a sentence count) → a plan that moves skill text must list those assertions and retarget them in the same task.

## ci-and-production-releases (PR #279, 2026-12-04)

- A file's time comes from a coarse clock on Linux, so two writes in one instant tie → set the time from `time.time_ns()` when order matters.
- A test that awaits `asyncio.all_tasks()` once misses a task that a task starts → loop until none is left.

## glossary-multiplexer (PR #321, 2026-12-05)

- A bulk rename of "host" in tests also caught "the gateway host", a channel's host → only the full engine suite (test_gateway.py is outside the task's Verify list) found it; run the whole suite after a word rename.

## run-state-five (PR #407, 2026-12-08)

- Reviewers who revert each fix in a scratch copy found branches no test pinned (an unread merge, a failed card post) → ask for a mutation table in every test review.

## one-answer-who-must-act (PR #440, 2026-12-08)

- A test that reads state other tests filled (a module-level set, "runs last") → passes serially and fails under CI's `pytest -n auto`, where each worker has its own; check a plan's order-dependent test with `-n auto` before it lands.

## full-access-engine-record (PR #454, 2026-12-09)

- A plan's Verify names a test file from memory (`tests/test_adhoc.py`) → it does not exist and the verify cannot pass; check each Verify path with `ls` when writing the plan.

## one-stored-run-state PR 3 (PR #491, 2026-12-10)

- A new row of MOVES makes old test lists stale in files no task names (MOVES_ARTIFICIAL, a release test's "illegal" parameter, a read counter) → three tests failed only in the whole suite; run the whole engine suite after every task that adds a row, not only the task's Verify files.

## engine-watches-github (PR #513, 2026-12-11)

- A test row that pins today's pick (open, else newest) can encode a bug (a closed pull request hiding a merge) → check a pinned order against a decision before keeping it.

## approval-dialog-limits (PR #523, 2026-12-11)

- A live proof in a scratch `MUSTER_HOME` with more than one session of the same run → an old session's newer time can hide the fault (or prove a false fix); delete the old session files of killed scratch sessions before each try.

## one-run-record-no-cards-2 (PR #547, 2026-12-12)

- A plan that replaces a check (`states.name`) by one that skips some rows (`states.placed` skips end states) → the tests that called the old one lose that cover in silence; for each replaced call in a test, name what the old one refused and assert that.

## one-run-record-no-cards-4 (PR #551, 2026-12-12)

- A table that turns `not <marker>.exists()` into `decisions.wait(CARD) is None` → in a test whose run has another id the new assert is always true; check the id of each changed assert.

## home-engine-actions-2 (PR #574, 2026-12-13)

- A task says "run the test: it fails", and the coder filters the output with a grep that matches nothing → three of four coders never saw the failure and went on; the dispatcher puts the old code file back for one run (`git show <commit>:<file>`), sees the new tests fail, and restores it before the review starts.
- A change that must keep behavior, with the old code still in git → run the old and the new file side by side on made-up rows and compare the calls of each tap, not only the labels; limit the rows to shapes that `homeGroups` can make, or impossible mixes hide the result in noise.

## acp-relay (PR #600, 2026-12-14)
- a helper said a result with log names and the logs were not there (it had deleted them in a reset) → the row had no proof; read the evidence folder before a helper's table is believed
- a live test for an agent was written inside a suite whose autouse fixture hides that agent's home (`CODEX_HOME`) → the test could not pass on any machine; a plan with a live test for an agent reads `tests/conftest.py` for what the suite hides from it
- a live test set a bad API key for every kind, also the kinds whose key the code does not remove → pi failed for the test's own reason; a test that plants a bad value plants it only where the code under test removes it

## home-clarity-redesign (PR #626, 2026-12-15)
- A task's Verify command that runs only some of the folder's test files (task 11 left out `row-action.test.js`) → a broken old test slips past the task; run `node --test herdr/mods/forge/*.test.js home/*.test.js` after any change to `main.js`.

## merge-button-only-when-mergeable (PR #677, 2026-12-16)

- A plan task that changes what a shared function prints (`decisions.shown` takes `recommended` away) listed only the test files it thought of → `test_review_end.py` held the old rule and failed; the task's Verify should run every test file that greps for the changed key.

## faster-test-runs (PR #675, 2026-12-16)

- Checks that read a module's SEEN skipped under xdist, and CI always ran with `-n auto` → the walk completeness checks ran nowhere but a local serial run. `xdist_group` plus `--dist loadgroup` keeps a module on one worker. A worker does not see `--dist` in its config; it reads it from `workerinput["mainargv"]`.
- Tests that assign into `config.settings` leaked into the next test on the same worker → a change in test order failed 23 tests. The sandbox fixture now resets every key of `config.DEFAULTS` per test.

## harness-env-and-xdist-loadgroup (PR #708, 2026-12-16)

- A test-harness machine whose `env()` falls back to the real `os.environ` → the operator's ambient selector (`PI_PACKAGE_DIR` here) reaches the code under test and fails pi's ownership check intermittently, reading as a stale checkout (#694); a harness's environment must be exactly its own overrides, never a merge with the machine's.
- muster: a pytest-xdist worker's `setup_config` overwrites `config.option.dist` with `"no"`, and `workerinput`'s `mainargv` is the raw main command line → the `whole_module` fixture (`tests/conftest.py`) that parses `mainargv` for `--dist loadgroup` skips its check when the flag comes from `PYTEST_ADDOPTS` or the ini `addopts` (#676); the worker's reliable signal is `config.option.loadgroup`, which xdist sets from the worker's own parse of all three sources.

## revision-ended-status (PR #719, 2026-12-16)

- muster: state walks also drive crash tests by fixture signature → keep parameterized edge probes separate from the registered walk.

## terminal-chat (PR #739, 2026-12-17)

- A docs task changed a sentence of `home/AGENTS.md` that `home/load.test.js` matches word for word, and its Verify ran no Home test → a task that edits `home/AGENTS.md` or a `home/docs/*.md` file names `node --test home/load.test.js` in its Verify.

## terminal-chat-follow-ups (PR #755, 2026-12-17)

- A test called `monkeypatch.undo()` to take back one patch → it took back every fixture's patch too, and the next line read the real data dir. Use `with monkeypatch.context() as patch:` for a patch that ends inside a test.

## test-flakes (PR #766, 2026-12-17)

- A stale relay record already saying idle can satisfy a restart test's readiness check before the new child exists → use a distinct stale state; End during Popen must also be remembered and reap the child once it exists, rather than crashing a kill thread on None.pid.
- Awaiting a Promise from a deliberately unreferenced child leaves Node's event loop empty → a real sender.hold test needs its own live handle, cleaned in finally, and a test deadline. Node 22.23.0 cancelled the test and its successors before this change.

## muster: engine-lose-work (PR #764, 2026-12-17)

- A dry run that no longer saves clocks cannot seed its own quiet window → fixture helpers must use normal checks before the final dry check, and shared fake CLI worlds must model newly required process evidence across multiplexer switches.

- Concurrent default pytest runs can finish all cases and then spend minutes deleting retained shared temporary trees → use fresh unique basetemp directories for scoped probes, and collect the process exit instead of treating a 100% display as success.
## home-small (PR #765, 2026-12-17)

- scripts/test-engine.sh changes into engine before pytest → named test paths start with tests/, and nonexistent page.test.js must not replace the actual Track and Reply route tests in a plan.
- Starting a full suite while a coder still adds regressions can mix imported code and later test files → run the merge-gate suite only after the implementation tree is stable.
## muster: state names (PR #761, 2026-12-17)

- Shared pytest numbered-directory cleanup can dominate test teardown → use a private basetemp when several agents run large suites.
- Parameterized walk arguments look like fixture names to the generic crash harness → register fixture-only entry points and keep the parameter variants as ordinary tests.
- Comparing argv positions in race probes → pagination can silently stop the injection; match the endpoint and assert the injected event happened.

## engine-small (PR #768, 2026-12-17)

- A shared test fake that drops new reader arguments breaks every imported state and crash walk → forward the omission collector and scan options to the real reader instead of weakening those assertions.

## record-facts-only (PR #772, 2026-12-17)

- A CLI help or missing-config refusal does not execute a changed answer path → use the configured fixture-backed CLI walks before accepting a clean review verdict.

- A failed fake subprocess can make pytest print inherited environment values → give probes harmless environments before inducing failures.

## ci-speed-and-flakes (2026-12-18)

- muster: a test that removes a request's file with no lock, while `bridge.poll` runs → poll's `decisions.update` (read, then write, under the lock) read it just before and writes it back, and the loop never ends (two CI runs on main cut off at 12 min) → a test removes a record under `decisions.locked`, as `decisions.save` does.
- muster: a test that counts open descriptors before and after a call → an earlier test's unreachable open files close when the collector happens to run inside the call, and the count drops (`assert 14 == 16`) → `gc.collect()` before the first count.

## forge-restart (PR #787, 2026-12-18)

- muster: a test that writes a live relay's registry file with `core.save_json` races the relay's own save (both use `<id>.json.tmp`, so one `os.replace` fails with FileNotFoundError) → to test what a reader does with a changed record, patch `relay.registry` in the test and leave the file alone

## multiplexer-adapters-2 (PR #792, 2026-12-18)

- A model-pinned worker returned without beginning implementation, and follow-up dispatch reported "aborted before dispatch" → check worker status and retry a fresh default-model worker on a clean worktree.

## interactive-role-checks (PR #805, 2026-12-18)

- muster: An observation pause can raise EOF or interrupt during teardown → put cleanup in finally and test both exits.
- muster: A probe module is also imported through runpy from an isolated working directory → import test-only helpers inside the live entry point.

## codex-dispatcher-pairs (PR #817, 2026-12-20)

- A cheap model that must spell a slug backward misses some answers although every report arrived once → when a live case fails, read the session file before you blame the delivery; the row stays a fail.

## tmux-codex-role (PR #820, 2026-12-20)

- muster: `-k codex` in `tests/test_tmux_live.py` also picks the pi and omp cases, whose model name holds "codex" → name the exact test id, or a live run costs three agents.

## remove-typed-input-engine (PR #834, 2026-12-21)

- muster: new tests that were made in the same pass as the deletions were never seen red → write the one that holds the new rule first, run it, then delete.

## codex-server-start-forge (PR #831, 2026-12-21)

- Codex runs its hooks through a login shell, which puts the system folders first in `PATH` → a test's stand-in program needs a `ZDOTDIR` with a `.zprofile` that puts it first again; an inherited `PATH` is not enough, and the log stays empty with no error.

## state-truth (PR #863, 2026-12-22)

- A live probe pressed Enter to open the agent view while a permission dialog could appear, and the Enter allowed the dialog → in a probe that may only decline, never send Enter while a dialog may be pending; use Escape and read the pane first.

## pr-body-hint (PR #879, 2026-12-22)

- `home/contract.test.js` holds words of the skills, so a changed command in `skills/*/SKILL.md` fails there and not in `hooks/*.test.sh` → run `node --test home/*.test.js` after a change to a skill.

## never-ask-at-auto-or-yolo (PR #883, 2026-12-23)

- a reviewer probed `hooks/track.sh` with edge payloads and no fake `muster` on PATH → a held request reached the live muster of this worktree's run; a review brief for a hook must say to put a fake `muster` first on PATH.
- a captured payload keeps Claude's key `effort`, whose value `medium` is a retired word → `hooks/glossary.test.sh` fails on the fixture; run that check in the Verify of every task that adds a file.

## start-work-pictures (PR #902, 2026-12-23)

- `node --test pi/extensions/track.test.mjs` in a session of the relay → three `forge_ask` tests fail, because the test reads the session's own `MUSTER_RELAY`. Run it with `env -u MUSTER_RELAY`.

## relay-question-tool (issue #898, 2026-12-23)

- `(bash scripts/test-engine.sh …) &` in a script → the shell starts the job with SIGINT ignored, no child can trap it, and `test_a_start_stopped_while_it_waits_ends_its_server_and_itself[2]` fails each time; start the suite in the foreground or with the harness's own background option.

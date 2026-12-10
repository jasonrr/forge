# Muster findings

What muster did wrong or awkwardly while it was used for this program. Each entry: what happened, the command, what was expected.

## 2026-11-29, phase 1 live run (MBP-Dev.local, engine at a6c23a8)

### 1. A launch is refused when the worktrees folder is reached through a symlink

- **Command:** `muster launch --cwd "$T/forge-p1-live" --branch chore/p1-live --title "P1 live run" --brief "$T/brief.md"`, with `T=$(mktemp -d)` (on macOS, `/var/folders/…`, where `/var` links to `/private/var`) and `worktrees = "$T/worktrees"` in the settings.
- **What happened:** muster made the worktree, opened the workspace and started the agent, then refused: `launch failed at agent: agent run-forge-p1-live-p1-live runs in /private/var/…/chore-p1-live, not in /var/…/chore-p1-live`. The card was blocked as setup trouble (kind `capability`), with that message as its comment. The workspace and the idle agent terminal were left open.
- **Cause:** `is_ours` (`engine/muster/launcher.py:346-351`) compares the working folder the host reports, which is the resolved path, with `rec["path"]`, which is the path as the settings spelled it.
- **Expected:** the launch succeeds: both sides resolved before comparing (or the worktrees setting resolved once when read).
- **How the live run went on:** the same launch with `T` spelled as its physical path (`/private/var/…`) worked. I closed the two terminals of the refused launch by hand and removed its worktree and branch.

### 2. A scratch install is never the muster a run calls while another muster is in ~/.local/bin

- **Command:** the phase 1 plan's live run, step 2: `PATH="$T/bin:$PATH"` with a scratch `uv tool install --editable engine`, so that panes call `$T/bin/muster` (`shutil.which`, `engine/muster/config.py:87-88`).
- **What happened:** the brief, the hook settings and `run.json` all name `/Users/jasonrosoff/.local/bin/muster`, the installed copy (an editable install of `~/Code/hermes-muster`). `grep -rl "$T/bin/muster" "$MUSTER_HOME/data/runs"` prints nothing.
- **Cause:** every muster command first rewrites `PATH` to start with `~/.local/bin` (`engine/muster/core.py:207`, there for cron's bare `PATH`), so `shutil.which("muster")` finds the installed copy before the one that is running.
- **Expected:** a run calls back into the muster that launched it (`sys.argv[0]`), or the plan does not claim otherwise. As it is, two musters on one machine cannot be told apart by `PATH`, and a live run "from a separate install" is only half that: the launch and the brief come from the scratch install, the hooks from the installed one.
- **Effect on phase 1's proof:** the launch ran from `engine/` and the brief holds `engine/prompts/builder-workflow.md`'s first line; the run reached an open pull request (jasonrr/forge-p1-live#1). The hook calls ran the installed muster (hermes-muster at dd541eb) against the scratch `MUSTER_HOME`. The same gap will meet every later phase's live run until the installed muster is the one from forge (phase 1b).

## 2026-11-29, before handing off phase 2 (MBP-Dev.local, engine at 0.8.0)

### 3. The engine's own suite cannot run inside a shut-in role, and the roadmap assumed it could

- **Command:** every phase plan's Verify line, `bash scripts/test-engine.sh …`, as a pipeline task's check (`muster launch --plan`).
- **What happened (simulated, not yet in a real run):** a role's verify command runs with a clean environment and its own `HOME`. `scripts/test-engine.sh` looked only for `HERMES_PYTHON` and Hermes's two interpreters under `$HOME/.hermes`, so it would exit 1 with "no Python with pytest" on every task. With the engine's own `.venv` instead (forge#116 adds it as a fallback; `role_prepare` is `cd engine && uv sync`), the test files phase 2 names pass (376 passed, 19 skipped), but the whole suite does not: 368 tests fail because `config.require` wants the `hermes` executable on `PATH` or in `~/.local/bin`.
- **Expected:** a repository's whole test suite can be the check of a handed-off task. For muster's own suite it cannot, so the coordinator runs the whole suite outside before recommending a merge, and a plan's task Verify lines must name files that pass without Hermes.
- **Also:** muster's settings needed two edits before forge could be handed work at all: `jasonrr/forge` in `repos` and a `role_prepare` entry for it. Neither the roadmap nor the cutover plan lists them.

## 2026-11-29, phase 2 hand-off (MBP-Dev.local, engine at 0.8.0, card t_e6ccdecf)

### 4. A coder inside the wall re-ran the whole suite for 14 minutes because nothing told it the suite cannot pass there

- **Command:** `muster launch --cwd ~/Code/forge --branch feat/loop-contract --title "Phase 2: the loop contract" --plan <plan>`.
- **What happened:** task 1's coder passed its Verify in the first minutes, then ran `bash scripts/test-engine.sh` whole (about 400 failures, all from the missing `hermes`) and `scripts/publish.test.sh` (`mktemp` in `/var/folders` refused), then re-ran the suite on an untouched copy of HEAD to prove the failures were not its own. Jason saw the loop. The coordinator sent it the context with `hc send`; it then ended its turn.
- **Expected:** the role brief says what the wall cannot run, or a repo can say so in its settings, so a coder does not spend a turn rediscovering it.

### 5. Publishing failed with 403: the bot login had no write access to the repo, and nothing checked before the work was done

- **What happened:** after task 1's check passed, muster's push was refused: `publishing failed: fatal: unable to access 'https://github.com/jasonrr/forge.git/': The requested URL returned error: 403`. `gh_config_dir` holds the login `candor-code-factory`, which has write on `jasonrr/hermes-muster` and only read on `jasonrr/forge`. The cutover plan did not list moving that access.
- **Expected:** `muster launch` checks that the login can push to the repo before it starts an agent (one `gh api repos/<repo> -q .permissions.push`), and refuses with the reason.

### 6. A task's review cannot settle on a sentence the plan left open: each fresh reviewer finds a new fault with it

- **What happened:** task 3's step 7 kept the review skill's sentence "Add security or data integrity only if the diff touches those surfaces" under a new cap of three reviewers and did not say which lens an added one displaces. Round after round a fresh reviewer raised a p2 (once a p1) on that one line: the coder's displacement rule "goes beyond the task"; then the coordinator's first ruling "deletes a sentence step 7 keeps"; then the second ruling "limits the sentence to repos with no lens file". Three stops ("task 3 is still failing after 3 fix rounds"), three answers. A note with Retry buys one round, and the next reviewer judges against the plan's literal words, not against the ruling. The coordinator answered Skip the third time; the task's commits stay, its box stays unticked and the pull request stays a draft.
- **Expected:** a ruling given at a stop is binding on later reviewers of that task (the note is in the reviewer's brief, but as "a note from the human" beside a task text that contradicts it), or the stop offers "accept this finding as answered" so a settled line stops blocking.
- **Plan defect behind it:** the phase 2 plan, task 3 step 7. The plan's two reviewers did not catch it.

## 2026-11-29, phase 2 run, from the role agents' own sessions (47 transcripts, card t_e6ccdecf)

Gathered by searching the transcripts in `~/.claude/projects/-Users-jasonrosoff--herdr-worktrees-forge-feat-loop-contract`. Session ids are the first eight characters of the file names. Counts by keyword search are approximate.

### 7. Claude Code's command check refused ordinary shell lines in 28 of 47 sessions; five roles ended without running their check

- **Commands refused:** the Verify with anything added (`TMPDIR=… `, `-p no:cacheprovider`, `| tail`, `cd … &&`, `; echo "exit=$?"`, `PYTEST_ADDOPTS`); heredocs (`cat > …/scratch/findings.json <<'EOF'`, `python3 - <<'EOF'`); `mkdir -p … && cp -R …`; git commits in a scratch repo; a reviewer's `test_probe.py`.
- **Error:** "Permission to use Bash has been denied because Claude Code is running in don't ask mode".
- **Effect:** the brief says a refused command "is not retried in another spelling", and the agents obeyed. Five sessions finished with the check not run or half run (038e6a1a, 2ca64fe5, 35240bb5, a27a9864, 3ff84307). Reviewers marked findings "traced, not reproduced" (18b0722a, 18eb1199, 9941d959) because their probes were refused (95c0b3f7). Seven reviewers had their findings-file heredoc refused and wrote it another way.
- **Expected:** a role can run its check with a flag added, write a file with a heredoc and run a probe script under its cache folder. The wall is the control; the command check on top of it refuses harmless lines and the brief forbids the second try.

### 8. Pytest's cache cannot be written inside the wall, and avoiding the warning is what got commands refused

- **Text:** `PytestCacheWarning … [Errno 1] Operation not permitted: '…/engine/.pytest_cache/v/cache/nodeids'`, in 12 sessions. Harmless, but agents added `-p no:cacheprovider` or `TMPDIR=` to silence it, which led to finding 7's refusals. Python's `tempfile` fails the same way (`/tmp/…`, `/var/folders/…`: 3da08159, 9941d959).
- **Expected:** the wall gives a role a writable `TMPDIR` and pytest cache folder (the run's cache folder), set in its environment.

### 9. A task's filtered check let a regression through

- **What happened:** task 1's Verify used `-k "plan or parser"`, which deselects `test_every_subcommand_is_wired_to_its_own_function` in `tests/test_cli.py`. The new `plan` subcommand broke that test; the coder found it only because it ran more than its check (3da08159). Muster would have published the failing commit.
- **Expected (plan rule, not a muster bug):** a Verify names whole test files, no `-k`.

### 10. Defects in the phase 2 plan's own text that roles had to work around

- Task 3 step 7: the kept "add security or data integrity" sentence against the cap of three (finding 6; flagged by 15b59a16, 36988074, 4e82a37d, 69ddb0fd).
- Task 5 step 7 led to a new `unsent` state the design does not allow (da83cf86, 95c0b3f7); the coder removed it and wrote that it "couldn't ask for approval" (b24385d6).
- Task 6 and task 8 snippets carried bugs: `with_deviations` ignored code fences and stripped blank lines (2ca64fe5, a27a9864); the retry and error-passing instructions made a failure repeat on every flush (33288201, 511fcabc, 1736fbb6).
- `skills/plan/SKILL.md:36` uses `$ROOT` without setting it (9eb358a5).
- The Hermes half of task 5's tests skips inside the wall (20 skipped), so `status.cards()` against the real Hermes `tasks` table was never run by a role (829dae8b, b24385d6). The coordinator runs it outside.

### 11. A retry after a failed publish starts a coder with nothing to do

- **What happened:** after the 403 (finding 5), Retry started a new coder for task 1 whose input was the 403 message. The work was already in the worktree; it could change nothing and could verify nothing (3ff84307).
- **Expected:** Retry after "publishing failed" retries the publish, with no new agent.

### 12. After a skipped task there is no way to record a recommendation: the pull request stays a draft and `muster recommend` refuses a draft

- **Command:** `muster recommend t_e6ccdecf --pr https://github.com/jasonrr/forge/pull/117 --head <sha> --choice merge --review … --summary … --activation …`.
- **What happened:** `recommend: https://github.com/jasonrr/forge/pull/117 is still a draft`. The pipeline finished with task 3 skipped, blocked the card ("the pull request stays a draft") and stopped. The coordinator's review (suites run outside the wall, the open p1 fixed in 8bf6d80, three p2 issues filed) could not be recorded on the card; the merge decision went to Jason in the driver session instead.
- **Expected:** a finished pipeline with a skipped task can still be reviewed and recommended (the skip named in the review), or the block says what the human does next to get there.
- **Also:** the first try was refused for a summary without "Merge triggers: …" and "After merge: …" lines; `muster recommend --help` does not say the summary needs them.

## 13. A check that needs `hermes` to exist cannot pass inside the wall (phase 3, task 4)

- **Command:** the task's Verify, `bash scripts/test-engine.sh … tests/test_cleanup.py …`, run by the coder and by muster inside the wall.
- **What happened:** 189 tests failed with `ConfigError: muster: cannot find the hermes executable on PATH or in ~/.local/bin`. A role cannot see the home folder. The plan's reviewer had tried the files with `hermes` off PATH but with home readable, so it passed there. The coder wrote `BLOCKED.md` and the pipeline stopped.
- **Expected:** config validation in tests does not depend on what is installed in the home folder.
- **Done:** ruling at the stop; `engine/tests/bin/hermes` (a stand-in) is appended to PATH by `engine/tests/conftest.py`. Merged with phase 3.

## 14. A bare `mktemp -d` cannot work inside the wall on macOS (phase 3, task 5)

- **Command:** `bash hooks/session-start.test.sh` in a task's Verify.
- **What happened:** `mktemp: mkdtemp failed on /var/folders/…/T/tmp.XXXX: Operation not permitted`. On macOS `mktemp -d` with no template uses the per-user temp folder and ignores `TMPDIR`. The pipeline stopped.
- **Expected:** a repo's own script tests run inside the wall.
- **Done:** ruling at the stop; the three script tests use `mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX"`. Merged with phase 3. Any other repo handed off will meet the same thing: worth a line in the plan-format standard.

## 15. A reviewer ran the whole suite inside the wall (phase 3, task 4)

- **What happened:** after a ruling changed `conftest.py`, the reviewer ran the whole engine suite twice inside the wall (13 minutes, 60 failures that were the wall's). Its brief said a wider run is the coordinator's, but not "do not run it" as the coder's does.
- **Done:** the reviewer brief now says so (#133).

## 16. Three review rounds, three new p2 edges each time (phase 3, task 5)

- **What happened:** each fix round on the skills' hand-off text drew new p2 findings in neighbouring text; the round limit stopped the pipeline. A p2 blocks a task the same as a p1.
- **Expected:** open question: should a p2 that is an edge outside the task's own text be parked by the pipeline (a comment on the pull request) instead of costing a round?
- **Done:** ruled accepted at the stop and parked in forge#132.

## 17. A role whose API connection dropped sits idle and the pipeline waits (phase 9, task 4)

- **What happened:** a reviewer's pane showed "API Error: Connection lost mid-response" and "Resend your message to try again". Muster saw no end of turn and no idle role, so the pipeline waited about twenty minutes with nothing in `muster decisions list`.
- **Command:** none failed; `muster flush` each minute changed nothing. The driver sent the pane a line with `hc send` and the review finished.
- **Expected:** muster notices a role sitting at its prompt with no turn in progress and resends, or stops with a question.

## 18. Rounds spent on p2 edges, and a human answer per task (phases 5, 7 and 9)

- **What happened:** 11 of the 23 tasks of phases 5, 7 and 9 reached the three-round limit with only p2 or p3 findings left, each in text or code next to the task's own. Each needed a typed ruling to go on ("accepted, parked in issue N"). Phase 9 took five and a half hours for 12 tasks, most of it in those rounds.
- **Expected:** open question for the design: after the first fix round, a p2 that is not on the task's own lines is written to the pull request (or an issue) and does not cost another round; or the pipeline parks what is left at the limit by itself and goes on, leaving the pull request ready only when no p1 is open.

## 19. A handed-off plan's Verify lists miss callers in other test files (phase 7)

- **What happened:** the whole suite outside the lock found a failing test no task's Verify named (`tests/test_status.py`: a stand-in for `launch_run` that did not take the new keyword). Per-task Verifies name the files the planner thought of.
- **Expected:** nothing to change in muster: the coordinator's whole run before merge is the control, and it worked. Worth a line in the coordinate skill: run the whole suite outside the lock before recommending merge.

## 20. Two test files cannot run inside the lock (phase 9)

- **What happened:** `tests/test_cards.py` and one test of `tests/test_decisions.py` import Hermes's `agent` module, which `conftest.py` finds only under `~/.hermes/hermes-agent`. A role cannot read the home folder, so no Verify could name them, and the golden cards had to be made by the driver.
- **Expected:** either the redactor those tests need is reachable from the engine's own environment, or the plan-format standard names the files a shut-in role cannot run.

## 21. Every phase's branch conflicts with main in one file

- **What happened:** each phase appends its Deviations bullets to the end of `docs/decisions/2026-11-29-forge-muster-merge.md`, so any two phases built at the same time conflict there. The driver resolved it by hand three times (keep both sides).
- **Expected:** one Deviations file per phase, or `merge=union` for that file in `.gitattributes`.

## 22. A turn that ends within seconds of its brief is not seen for ten minutes (phase 9 live run)

- **What happened:** every one-line task sat at "Dispatched · waiting for the builder to start" for ten minutes after its coder had finished. The end-of-turn hook writes `activity/stop` only when the run's `activity` folder exists (`progress.touch`), and `progress.launched` makes that folder after the brief is sent. A six-second turn ends first, the marker is skipped, and `pipeline.turn_ended` falls back to `IDLE_AFTER`.
- **Command:** `muster launch --plan` of a one-line task; `muster flush` every 25 seconds changed nothing until the ten minutes were up.
- **Expected:** the folder exists before the brief is sent, so the first turn's markers are always written.
- **Fixed:** pull request #142, released as v0.14.1. A live one-line task then moved from coder to review in 49 seconds.

## 23. A run moves only on a flush, and its status does not say when nothing is flushing (phase 9 live run)

- **What happened:** a separate `MUSTER_HOME` has no timer. Runs waited on whoever remembered to run `muster flush`, and status gave no sign.
- **Expected:** the end-of-turn event advances its own run, with the timer as the backstop; status says when the last flush ran.

## 24. Only the last round's findings are kept (phases 5, 7 and 9)

- **What happened:** nobody can tell a fixer that failed the same finding twice from a reviewer that found a new edge each round: earlier rounds' findings are gone when the run ends.
- **Expected:** each round's findings stay in the run's folder. Related: phase 9's coder session ran on `sonnet` while the settings say `agent_model = "opus"`; not yet explained.

## 25. A handed-off task that harms on purpose is undone by the pipeline (phase 9 live run, step 8)

- **What happened:** a task "add a file BREAK_DEPLOY" stopped with the coder asking whether blocking deploys was intended; after a typed yes, the branch review had the file removed and an empty pull request was merged.
- **Expected:** nothing to change; recorded so a live check breaks things with a hand-made commit, not a handed-off task.

## 26. A released run's status follows today's settings, not what happened (phase 9 live run)

- **What happened:** after the repository's rules were removed from the settings, every run that had read "✅ Live" or "↩️ Rolled back" read "Session ended · the builder is not running" with `"release": null`. With `deploy_branch` changed from `production` to `main`, runs released to `production` read "Live · PR #n on main".
- **Command:** `muster status --json` before and after editing `config.toml`.
- **Expected:** the release record says which branch a change was released to, and status shows a finished release whatever the settings say now. Small: it only shows when settings change after a release.
- **Also checked here:** Home's model (`herdr/mods/forge/model.js`: `musterEntry`, `musterView`, `releaseWord`) read this run's real `status --json` with no error, and gave "live" and "rolled back" for the 13 live and 2 rolled-back runs. The clicks in Home were not made.

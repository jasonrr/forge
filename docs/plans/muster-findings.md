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

# Plan: Muster cutover (last sync, one set of records, one version, old repository archived)

**Human gate. Do not start until the human says go.** Two things must be true first. (1) The phase 1 pull request (`chore/import-muster`) is merged with a merge commit. (2) `jasonrr/hermes-muster` has no open pull request: `#112` (agent kinds A1), `#82` and `fix/test-suite-audit` are each merged or closed. Merging or closing them is the human's call, never the agent's. Task 1 checks both by command, but the human's word comes first: after this plan nothing is pulled from the old repository again. Run this plan with `/forge:build` in a session, not as a walled run: tasks 1, 4 and 5 use `gh` and the network, and task 5 waits for the human.

**Goal:** `engine/` holds muster's final state, the repository has one set of records and one version, agent kinds A1 is in `engine/` or on a forge branch, and `jasonrr/hermes-muster` is archived and points here.

**Design:** `docs/decisions/2026-11-29-forge-muster-merge.md`, point 2 ("Records move to the repo's one set", "One version", "Two steps") and point 8 (A1 comes over with the last sync).

**Branch:** `chore/muster-cutover`

**Depends on:** phase 1 merged. `hermes-muster` has nothing open (`#112`, `#82`, `fix/test-suite-audit` merged or closed). The human's go.

**Verify (whole phase):** `bash hooks/session-start.test.sh && node --test show/*.test.mjs && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && node --test herdr/mods/forge/model.test.js && bash scripts/test-engine.test.sh && bash scripts/publish.test.sh && bash scripts/test-engine.sh && [ "$(gh repo view jasonrr/hermes-muster --json isArchived --jq .isArchived)" = true ] && [ "$(ls engine/docs)" = plans ] && [ ! -e scripts/sync-engine.sh ]`

**The engine suite needs a Python with pytest.** If `bash scripts/test-engine.sh --collect-only -q >/dev/null` exits 1, export `HERMES_PYTHON` in every shell that runs a Verify line here. On `MacBook-Pro.local` phase 1 made a wrapper for this: `export HERMES_PYTHON="$HOME/.cache/forge-engine/python"`. If that file is missing, stop and ask. Make no virtual environment inside `engine/`.

**How this pull request is merged.** With a merge commit, by the human: `gh pr merge <n> --merge --match-head-commit "$(git rev-parse HEAD)"`. Task 1 puts a `git subtree pull` merge commit on the branch, and a squash or rebase merge drops the history it brings. `/forge:review-branch` ends by offering "merge it" and names no method (`skills/review-branch/SKILL.md:50`). On this branch the agent never takes that option: it marks the pull request ready and leaves the command above to the human. Never rebase this branch. This is the last pull request with that rule. After it, `engine/` is edited in forge like any other folder and pull requests are squash merges again.

## Research

Task order: the last sync is first because every other task edits or moves files under `engine/`, and a pull after such an edit conflicts. The records come before the version change so the lens text is written once. Agent kinds is fourth so it can check that A1's decision moved with the others.

Roadmap coverage (the 1b row of "What each phase delivers"): the last sync is task 1. One set of records and `docs/muster/` is task 2. One version is task 3. The pointer and the archive are task 5. "Installs on mbp-dev moved" is task 5's "After the merge" list. Task 4 covers the roadmap's A1 row: `hermes-muster#112` comes over with the last sync, or as a forge branch when it was closed unmerged.

"The clone" is `/Users/jasonrosoff/.cache/forge-research/hermes-muster`, `origin/main` at `3d10786` (`fix/test-suite-audit` merged there on 2026-11-29. `#82` and `#112` were still open). Later merges change `engine/` again, so tasks 2 and 3 find their targets by pattern. Line numbers below are as of `3d10786` and are for orientation only.

**Patterns the tasks follow**

- Shell tests and scripts: as in phase 1 (`hooks/session-start.test.sh:1-9`, `scripts/publish.sh:5-7`).
- Version bump: `perl -pi`, not `sed -i`, then a check that the files hold the new value, then `git commit` naming each file (`scripts/publish.sh` lines that start `perl -pi`, `[ "$(jq -r .version`, `git commit -q -m "Release v$new"`).
- Learnings sections: `## <slug> (PR #<n>, <date>)` in both files (`docs/learnings.md:3`, clone `docs/learnings.md:3`).
- A branch's plan and design are `docs/plans/<file>` and `docs/decisions/<same name>` on that branch. `/forge:build` reads them there (`skills/build/SKILL.md:12`). Review removes the plan and finds the design as "the one this branch adds" (`skills/review-branch/SKILL.md:46-47`).
- Lenses: one line per lens, `- name: charter`, under `## Lenses`. Muster's parser is `^- ([a-z][a-z0-9-]*):\s*(.+)$` and keeps the first three (`engine/muster/pipeline.py:51`, `:118-126`). Forge's skills prefer a committed `docs/review-lenses.md` over the dev-loop file (`skills/review-branch/SKILL.md:18`), and a branch review starts two or three reviewers (`:22`).

**Name collisions between the two record sets**

| Record | Forge | Muster | Result |
|---|---|---|---|
| `docs/decisions/` | 14 files, none with a muster file's name | 8 dated files and `README.md` (9 once `#112` is merged) | The dated files move to `docs/decisions/` with `git mv`. No rename needed. The `README.md` is removed: forge's folder has none. |
| `docs/learnings.md` | 16 sections | 46 sections, 289 lines | Muster's sections are appended, each heading prefixed `muster: `. Its issue and pull request numbers are the old repository's, so the prefix marks them. |
| `docs/review-lenses.md` | none at the root. Lenses are `.claude/dev-loop.md:5-8`, a tracked file (correctness, invariants, simplicity) | correctness, invariants, channel-safety, simplicity | One root file with four lenses in muster's order, charters merged. The dev-loop file loses its `## Lenses`. |
| `docs/plans/` | none on `main` (`docs/decisions/2026-11-19-plans-off-main.md`) | 41 files and `README.md` | **They stay at `engine/docs/plans/`.** See below. |
| Manual | none | `architecture.md`, `setup.md`, `channels.md`, `reference.md`, `design.md` | Move to `docs/muster/`. |

**Why muster's plans stay under `engine/docs/plans/`.** (1) Engine code and tests read or cite them: `engine/tests/test_pipeline_text.py:68` parses `docs/plans/2026-11-28-role-contracts.md` as a fixture, and `engine/muster/channels/slack.py:1`, `engine/muster/decisions.py:4`, `engine/muster/hosts/herdr_core.py:4`, `engine/muster/hosts/orca.py:3`, `engine/tests/fake_orca.py:2` and `engine/tests/acceptance/README.md:3` name plan files. (2) Four plan names equal decision names (`2026-10-07-muster-plugin.md`, `2026-11-12-orca-host.md`, `2026-11-19-herdr-core-host.md`, `2026-11-28-role-contracts.md`), so moving them into `docs/decisions/` collides. (3) The harm the plans-off-main decision names is stale files in the folder forge's tools read, and those tools use the root pathspec `docs/plans` (`herdr/mods/forge/model.js:303`, `:307`, `herdr/mods/forge/main.js:197`, `hooks/routing.md:5-6`). `engine/docs/plans` matches none of them. (4) Sorting 41 files needs judgment per file, and forge has the tool for that: `prompts/clean-up-plans.md` (`README.md:14`), run as its own pull request.

**Relative links that break when the records move** (clone, at `3d10786`):

| File and line | Link | Becomes |
|---|---|---|
| `README.md:20,40,56,73,79,83,108,111,118,121,138,142,143,144,158,165` | `docs/<setup,channels,reference,architecture,design>.md` | `../docs/muster/<name>.md` |
| `README.md:167`, `:168` | `docs/learnings.md`, `docs/review-lenses.md` | `../docs/learnings.md`, `../docs/review-lenses.md` |
| `README.md:169` | `docs/decisions/README.md` | `../docs/decisions/` |
| `docs/architecture.md:3`, `docs/reference.md:3`, `docs/setup.md:4` | `../README.md` | `../../engine/README.md` |
| `docs/architecture.md:78` | `../AGENTS.md` | `../../engine/AGENTS.md` |
| `docs/architecture.md:87` | `decisions/2026-11-21-standalone-muster.md` | `../decisions/2026-11-21-standalone-muster.md` |
| `docs/reference.md:195`, `docs/setup.md:131` | `../prompts/builder-workflow.md` | `../../engine/prompts/builder-workflow.md` |
| `docs/reference.md:375`, `:391` | `../prompts/README.md` | `../../engine/prompts/README.md` |
| `docs/decisions/2026-10-07-muster-plugin.md:1`, `docs/decisions/2026-10-08-decision-channels.md:1` | `../../README.md` | `../../engine/README.md` (unchanged, it would open forge's README) |

Links between the five manual files keep working: they move together. `README.md:161` (`AGENTS.md`) and `README.md:169` (`docs/plans/README.md`) keep working: those files stay. The agent-kinds decision on `#112` has no relative link. No file under `engine/docs/plans/` links to a moved file.

Plain-text paths that go stale: `plugin.yaml:13`, `:26`, `muster/config.py:75`, `muster/adhoc.py:420`, `muster/sandbox.py:24` and a comment at `tests/acceptance/conftest.py:243` say `docs/setup.md` or `docs/channels.md`. No test asserts them: `grep -rn 'setup\.md' tests` in the clone finds only that comment. Paths inside the moved decisions (`muster/...`) are left as written: they are history.

**Tests that read the moved files:** `tests/test_pipeline_branch.py:21` and `tests/test_pipeline_text.py:74` read `docs/review-lenses.md` and expect the names `correctness`, `invariants`, `channel-safety`. `tests/test_prompts.py:106` reads `README.md`, which stays, and only for skill names.

**Version lines:** `engine/plugin.yaml:2` is `version: "0.1.0"`, `engine/pyproject.toml:3` is `version = "0.1.0"`. Each file has exactly one line that starts with `version`. No engine test or module reads `0.1.0`.

**Reinstalling the Hermes plugin from a new source** (`~/.hermes/hermes-agent/hermes_cli/`):

- A folder already at `plugins/muster` without `--force` is refused: "already exists" (`plugins_cmd_install.py:498-503`). With `--force` and a different recorded source the folder is replaced whole: the keep-your-files path runs only for the same source (`:473-474`).
- Muster keeps nothing in that folder. Data is `$HERMES_HOME/plugin-data/muster` (`engine/muster/config.py:192-204`), settings are `plugins.entries.muster.settings` in `config.yaml`, cron lines run copies in `$HERMES_HOME/scripts/` (`engine/docs/setup.md:54-57`). The plugin key stays `muster` because the folder is named by `engine/plugin.yaml:1`.
- `hermes plugins remove muster` deletes `plugins.entries.muster` and the enabled entry (`_forget_plugin_config`, `plugins_cmd.py:596-626`). So the reinstall never removes first.
- A pinned install is refused without `--ref` (`plugins_cmd_install.py:504-507`). A `plugins/muster` that is a symlink is refused: "already installed outside the catalog" (`:452-458`). The install asks for dependency consent, so it is run at a terminal.
- `hermes -p <profile> <command>` runs a command against a named profile's home (`hermes --help`).

**mbp-dev's installs** (read over ssh on 2026-11-29). The Hermes plugin is in profile `bean` only: a folder at `~/.hermes/profiles/bean/plugins/muster`, pinned, source `https://github.com/jasonrr/hermes-muster`. The default home has no `plugins/muster`. Standalone `muster` is a uv tool, editable from `~/Code/hermes-muster`. The crontab calls `~/.local/bin/muster tick`, `flush` and `cleanup` and logs to `~/automations/logs/muster-cron.log`. One skill link points into the old checkout: `~/.codex/skills/muster-dispatch/SKILL.md`.

**Agent kinds A1** is `hermes-muster#112`, a draft on branch `feat/agent-kinds` (read 2026-11-29: six commits on top of `1d2616c`, two of its plan's six tasks built). It adds `docs/decisions/2026-11-29-agent-kinds.md`, `docs/plans/2026-11-29-agent-kinds.md`, `muster/codex.py`, `pi.py`, `omp.py` and tests. Its body is already a checklist of `T<n>` lines. On that date it did not merge cleanly into `main`: `tests/test_claude.py` and `tests/test_herdr_core.py` conflicted. GitHub keeps `refs/pull/112/head` after the branch is deleted, and `git subtree pull` takes that ref: it runs `git fetch <repository> <ref>` and merges `FETCH_HEAD` with `-Xsubtree=engine` (`cmd_pull` in `$(git --exec-path)/git-subtree`, git 2.54.0).

## Task 1
**Pull `hermes-muster` into `engine/` for the last time**

**Exists because:** tasks 2 and 3 move and edit files under `engine/`. A commit that reaches the old repository after that can only be brought over by hand. Without this task, everything merged there since phase 1's import (A1, if `#112` was merged) is missing from forge.

**Model:** sonnet

**Files:** `engine/**` (changed only by the merge commit `scripts/sync-engine.sh` makes). Changed only if step 6 says so: `scripts/test-engine.sh`, `scripts/test-engine.test.sh`.

**Interfaces:** consumes `scripts/sync-engine.sh` and `scripts/test-engine.sh` from phase 1. Produces the final `engine/` tree that tasks 2, 3 and every later phase edit.

**Steps:**

1. Check the gate by command. Stop if any line fails.
   - `test -f scripts/sync-engine.sh && test -f engine/plugin.yaml` (phase 1 is on this branch).
   - `[ "$(gh pr list -R jasonrr/hermes-muster --state open --json number --jq length)" = 0 ]` (nothing is open: `#112`, `#82` and `fix/test-suite-audit` are merged or closed).
   - `git fetch -q https://github.com/jasonrr/hermes-muster.git main && [ "$(git rev-parse HEAD:engine)" = "$(git rev-parse "$(git merge-base HEAD FETCH_HEAD)^{tree}")" ]` (`engine/` still equals the last commit pulled from the old repository, so nothing under it was edited in forge. If this fails, list the files with `git diff --stat "$(git merge-base HEAD FETCH_HEAD)" HEAD:engine` and stop).
2. Failing check first: `git merge-base --is-ancestor FETCH_HEAD HEAD` fails while the old repository is ahead. If it already passes, the last pull has happened: skip step 3.
3. Run `bash scripts/sync-engine.sh`. It prints `pulled <n> commits into engine/`. A conflict is not expected, because forge edited nothing under `engine/`. If the merge stops, run `git merge --abort` and report.
4. `[ "$(git rev-parse HEAD:engine)" = "$(git rev-parse 'FETCH_HEAD^{tree}')" ]` (`engine/` equals the old repository's tree).
5. `bash scripts/test-engine.sh` to its end. If it is red, stop and report: it is the old repository's own state.
6. Decide whether the `-k` filter in `scripts/test-engine.sh` is still needed. `fix/test-suite-audit` gave every wait in a test a bound, which is not proof. The hang was seen only in a Herdr desktop session, so do this step only when `$HC_TERMINAL_ID` is set. Otherwise skip it. Run `perl -e 'alarm 280; exec @ARGV' bash scripts/test-engine.sh -k ""` (an empty `-k` selects every test, and the alarm ends a hang).
   - Exit 0: remove the filter. In `scripts/test-engine.sh` the last line becomes `exec env -u MUSTER_PANE "$py" -m pytest -q ${1+"$@"}` and the three comment lines above it become the one line `# MUSTER_PANE makes tests/test_standalone_e2e.py fail inside a muster pane.` In `scripts/test-engine.test.sh` the expected string becomes `"-m pytest -q tests/test_cli.py "`.
   - Any other exit: change nothing, and note the exit code as a Deviations bullet.
7. Push. Do not rebase this branch.

**Verify:** `git fetch -q https://github.com/jasonrr/hermes-muster.git main && git merge-base --is-ancestor FETCH_HEAD HEAD && bash scripts/test-engine.test.sh && bash scripts/test-engine.sh`

## Task 2
**One set of records: decisions, learnings, lenses, and the manual under `docs/muster/`**

**Exists because:** two `docs/decisions/` folders, two learnings files and two lens sources mean a builder reads half the prior art and a reviewer in forge never gets the engine's channel-safety lens. The design fixes one set (point 2, "Records move to the repo's one set").

**Model:** sonnet

**Files:** moved `engine/docs/decisions/2026-*.md` to `docs/decisions/`. Removed `engine/docs/decisions/README.md`, `engine/docs/learnings.md`. Moved `engine/docs/{architecture,setup,channels,reference,design}.md` to `docs/muster/`. Moved `engine/docs/review-lenses.md` to `engine/tests/golden/review-lenses.md`. New `docs/review-lenses.md`. Changed `docs/learnings.md`, `.claude/dev-loop.md`, `AGENTS.md`, `scripts/test-engine.sh` (one comment), `engine/README.md`, `engine/docs/plans/README.md`, `engine/tests/test_pipeline_branch.py`, `engine/tests/test_pipeline_text.py`, and each file that step 9 lists.

**Interfaces:** produces root `docs/review-lenses.md` (lens names `correctness`, `invariants`, `channel-safety`, `simplicity`, read by forge's skills and by `pipeline.lenses` when forge is the target repository), the fixture `engine/tests/golden/review-lenses.md` (phase 2 reads it there), and `docs/muster/` (phases 2, 3, 5 and 6 edit the manual there). Consumes task 1's final tree.

**Steps:**

1. Failing test first. Point the two engine tests at the fixture that does not exist yet:
   - `engine/tests/test_pipeline_branch.py`: the line `LENSES = Path(__file__).resolve().parent.parent / "docs" / "review-lenses.md"` becomes `LENSES = Path(__file__).resolve().parent / "golden" / "review-lenses.md"`.
   - `engine/tests/test_pipeline_text.py`: `pipeline.lenses(Path("docs/review-lenses.md").read_text())` becomes `pipeline.lenses((Path(__file__).parent / "golden" / "review-lenses.md").read_text())`.
   - `bash scripts/test-engine.sh tests/test_pipeline_branch.py tests/test_pipeline_text.py` must fail.
2. `git mv engine/docs/review-lenses.md engine/tests/golden/review-lenses.md`. The two files pass again. Nothing globs `tests/golden/*.md` (`engine/tests/test_prompts.py:78` globs `*.txt`).
3. Write `docs/review-lenses.md`:

```text
# Review lenses

One file for the whole repository. "Forge side" is `skills/`, `hooks/`, `pi/`, `herdr/`, `show/` and `scripts/`. "Engine" is `engine/` (muster), whose rules are `engine/AGENTS.md`. A branch review runs the first three lenses in this order and names the rest as not run.

## Lenses
- correctness: Forge side: every skill step runs as written in macOS bash/zsh, and every hc/herdr/herdr-app/gh flag matches its --help. Engine: attack logic, edge cases, restart/replay and race paths. p1 = a dispatch, build, review, cleanup or publish step that fails or does the wrong thing, or wrong engine behavior a real run hits.
- invariants: Forge side: hooks/routing.md is the only copy of the block; session-start.sh and routing.ts resolve config the same way (dev-loop.md, then tally-dev-loop.md; the first regular file decides; exact `routing: on`); the hook does nothing without opt-in (the routing hook; the show module is separate, owner-approved on 2026-11-21, and acts only when `HC_TERMINAL_ID` is set); skills check $HC_TERMINAL_ID, then HERDR_ENV, then plain; never clean up on blocked/failed, never --force or -D; a release bumps .claude-plugin/plugin.json, .codex-plugin/plugin.json and package.json together; `hooks/show.js` imports nothing and asks before a view that carries a `command` runs; `herdr-app mod.open forge-show` is called at most once per show call, under the lock. Engine: the engine/AGENTS.md contract: private Hermes names only in engine/muster/hermes_private.py (each with Hermes file:line + upstream issue comment + a loud test); Hermes surfaces, hermes kanban, herdr/orca CLI, gh, stdlib before own code; no stated requirement cut; the files ledger and the decisions CLI are the approved reimplementations and must not drift from the kanban contract test. p1 = breaking any of these.
- channel-safety: Telegram/Slack decisions and cleanup: only approvers act, agent/human text escaped, a tap never acts on another version, restarts/replays post nothing new, merge re-checks PR ownership, cleanup preserves work in a verified bundle before removal. p1 = non-approver can act, lost work, or a duplicate post.
- simplicity: rules duplicated across skills that can drift apart, prose that restates another rule, machinery with no answer to "what breaks without this", over-engineering; prefer deletion and native features. Findings cap at p2.
```

   Before saving, compare the forge half of each charter with `.claude/dev-loop.md` lines 6 to 8 and the engine half with `engine/tests/golden/review-lenses.md`. If either source changed since this plan was written, the source wins.
4. `.claude/dev-loop.md`: delete the `## Lenses` heading, its three lens lines and the blank line before the heading. The file keeps `# dev loop`, `routing: on`, `builder-model: opus`.
5. Decisions. `for f in engine/docs/decisions/2026-*.md; do [ ! -e "docs/decisions/$(basename "$f")" ] || echo "COLLISION $f"; done` must print nothing (if it prints, stop). Then move them all: `for f in engine/docs/decisions/2026-*.md; do git mv "$f" docs/decisions/; done`. At `3d10786` that is eight files: `2026-10-07-muster-plugin.md`, `2026-10-08-decision-channels.md`, `2026-11-12-orca-host.md`, `2026-11-19-herdr-core-host.md`, `2026-11-21-standalone-muster.md`, `2026-11-28-role-contracts.md`, `2026-11-28-role-pipeline.md`, `2026-11-29-pipeline-hygiene.md`. `2026-11-29-agent-kinds.md` is the ninth when `#112` was merged. Then `git rm engine/docs/decisions/README.md`, and fix the two links: `perl -pi -e 's{\]\(\.\./\.\./README\.md\)}{](../../engine/README.md)}g' docs/decisions/2026-10-07-muster-plugin.md docs/decisions/2026-10-08-decision-channels.md`.
6. Manual. `mkdir -p docs/muster && git mv engine/docs/architecture.md engine/docs/setup.md engine/docs/channels.md engine/docs/reference.md engine/docs/design.md docs/muster/`. Then:
   - Links: `perl -pi -e 's{\]\(\.\./README\.md\)}{](../../engine/README.md)}g; s{\]\(\.\./AGENTS\.md\)}{](../../engine/AGENTS.md)}g; s{\]\(\.\./prompts/}{](../../engine/prompts/}g; s{\]\(decisions/}{](../decisions/}g' docs/muster/*.md`
   - In each of the five files, add after the title line a blank line and this line:

```text
Code paths in this file (`muster/`, `prompts/`, `tests/`, `scripts/`) are relative to `engine/` in `jasonrr/forge`.
```

   - In `docs/muster/setup.md`, find each line by its text and replace that text, keeping the line's indent:
     - `hermes plugins install <path-or-git-url>` becomes `hermes plugins install jasonrr/forge#engine`
     - `cp scripts/*.sh "${HERMES_HOME:-$HOME/.hermes}/scripts/"   # from this repo` becomes `cp engine/scripts/*.sh "${HERMES_HOME:-$HOME/.hermes}/scripts/"   # from a checkout of jasonrr/forge`
     - the line that ends `python tests/acceptance/gate.py` is wrapped as `(cd engine && <the same line>)`
     - `ROLES_LIVE=1 python -m pytest tests/test_roles_live.py` becomes `ROLES_LIVE=1 bash scripts/test-engine.sh tests/test_roles_live.py`
     - `uv tool install --editable <checkout>` becomes `uv tool install --editable <checkout>/engine`
7. Learnings. Insert after line 1 of `docs/learnings.md` a blank line and this line:

```text
Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.
```

   Then append and remove (`tail -n +3` drops muster's `# Learnings` title and the blank line under it):

```bash
n=$(grep -c '^## ' engine/docs/learnings.md)
{ printf '\n'; tail -n +3 engine/docs/learnings.md | sed 's/^## /## muster: /'; } >> docs/learnings.md
[ "$(grep -c '^## muster: ' docs/learnings.md)" = "$n" ] && git rm -q engine/docs/learnings.md
```

8. `engine/README.md`: run the command below. Then, in its Development section, replace the line that ends `-m pytest -q` with `bash scripts/test-engine.sh   # from the repository root; it runs pytest inside engine/`.

```bash
perl -pi -e 's{\]\(docs/(architecture|setup|channels|reference|design)\.md}{](../docs/muster/$1.md}g;
  s{\]\(docs/learnings\.md\)}{](../docs/learnings.md)}g; s{\]\(docs/review-lenses\.md\)}{](../docs/review-lenses.md)}g;
  s{\]\(docs/decisions/README\.md\)}{](../docs/decisions/)}g; s{`docs/architecture\.md`}{`docs/muster/architecture.md`}g;
  s{^hermes plugins validate \.$}{hermes plugins validate engine}' engine/README.md
```

9. Stale path text in the engine: `grep -rlE '(^|[^/a-z])docs/(setup|channels|reference|architecture|design)\.md' engine/muster engine/plugin.yaml engine/prompts engine/tests engine/AGENTS.md` lists the files (at `3d10786`: `engine/plugin.yaml`, `engine/muster/config.py`, `engine/muster/adhoc.py`, `engine/muster/sandbox.py`, `engine/tests/acceptance/conftest.py`). On each listed file run `perl -pi -e 's{(?<![/a-z])docs/(setup|channels|reference|architecture|design)\.md}{docs/muster/$1.md}g'`. In `scripts/test-engine.sh`, when its comment still names `engine/docs/learnings.md, "role-contracts"`, change that to `docs/learnings.md, "muster: role-contracts"`.
10. `engine/docs/plans/README.md`: replace its last line (the one that starts `Builders add new plans here`) with the first line below.
11. `AGENTS.md` (root): after the bullet that starts `- Engine rules are` add the second line below.

```text
No new plans are added here. In this repository a plan lives in `docs/plans/` on its branch and is removed at review (`docs/decisions/2026-11-19-plans-off-main.md`).
- Records are one set: `docs/decisions/`, `docs/learnings.md` (muster's sections start `muster:`) and `docs/review-lenses.md` cover both sides. Decisions and learnings that came from muster write code paths (`muster/…`, `prompts/…`, `tests/…`) relative to `engine/`. The engine's manual is `docs/muster/`. `engine/docs/plans/` is the engine's archive of old plans and takes no new files.
```

12. Run the Verify command.

**Verify:** `bash scripts/test-engine.sh && [ "$(ls engine/docs)" = plans ] && test -f docs/review-lenses.md && test -f engine/tests/golden/review-lenses.md && ! grep -q '^## Lenses' .claude/dev-loop.md && [ "$(grep -c '^## muster: ' docs/learnings.md)" -ge 46 ] && ! grep -rqE '(^|[^/a-z])docs/(setup|channels|reference|architecture|design)\.md' engine/muster engine/plugin.yaml engine/README.md && ! { for f in engine/README.md docs/muster/*.md; do grep -o '\]([^)#]*' "$f" | sed 's/^](//' | grep -Ev '^(https?:|mailto:|$)' | while read -r l; do [ -e "$(dirname "$f")/$l" ] || echo "$f $l"; done; done | grep -q .; }`

## Task 3
**One version: the release bumps the engine's two version fields**

**Exists because:** the design sets one version for the product ("`engine/plugin.yaml` and `engine/pyproject.toml` take the version `publish.sh` bumps"). Without it a release of v0.8.x ships a Hermes plugin that says `0.1.0` forever, and nobody can tell which forge release an installed engine came from. It waited for the last sync so that a sync could not conflict on the version line.

**Model:** sonnet

**Files:** changed `scripts/publish.sh`, new `scripts/publish.test.sh`, changed `docs/review-lenses.md`, changed `AGENTS.md`.

**Interfaces:** consumes `engine/plugin.yaml` and `engine/pyproject.toml` version lines. Produces no interface. The first release after this plan moves both files from `0.1.0` to forge's version.

**Steps:**

1. Write the failing test `scripts/publish.test.sh` and `chmod +x` it:

```bash
#!/usr/bin/env bash
# Runs publish.sh's two engine version lines on copies of the engine's files, and checks the commit names them.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
mkdir "$t/engine"; cp "$here/../engine/plugin.yaml" "$here/../engine/pyproject.toml" "$t/engine/"
lines=$(grep -E '^perl -pi .* engine/(plugin\.yaml|pyproject\.toml)$' "$here/publish.sh")
[ "$(printf '%s\n' "$lines" | wc -l | tr -d ' ')" = 2 ]
(cd "$t" && new=9.9.9 && eval "$lines")
grep -qx 'version: "9.9.9"' "$t/engine/plugin.yaml"
grep -qx 'version = "9.9.9"' "$t/engine/pyproject.toml"
[ "$(cat "$t/engine/plugin.yaml" "$t/engine/pyproject.toml" | grep -c '9\.9\.9')" = 2 ]  # no other line changed
grep -Eq '^git commit .* engine/plugin\.yaml engine/pyproject\.toml$' "$here/publish.sh"
echo "publish.test: ok"
```

2. Run it. It must fail (the `grep` finds no line).
3. `scripts/publish.sh`, directly after the line that starts `[ "$(jq -r .version .claude-plugin/plugin.json)$(jq -r .version .codex-plugin/plugin.json)` add:

```bash
# The engine takes forge's version. Anchored on the key, not the old value: the engine was at 0.1.0 when imported.
perl -pi -e "s/^version: \".*\"\$/version: \"$new\"/" engine/plugin.yaml
perl -pi -e "s/^version = \".*\"\$/version = \"$new\"/" engine/pyproject.toml
[ "$(sed -n 's/^version: "\(.*\)"$/\1/p' engine/plugin.yaml)$(sed -n 's/^version = "\(.*\)"$/\1/p' engine/pyproject.toml)" = "$new$new" ] || die "engine version bump failed"
```

4. `scripts/publish.sh`: the commit line becomes `git commit -q -m "Release v$new" -- .claude-plugin/plugin.json .codex-plugin/plugin.json package.json engine/plugin.yaml engine/pyproject.toml`. Add `bash scripts/publish.test.sh` on its own line directly before `bash scripts/test-engine.sh --skip-ok`. In the header comment, `Claude, Codex and pi manifests` becomes `Claude, Codex and pi manifests and the engine's two version fields`.
5. `docs/review-lenses.md`: `a release bumps .claude-plugin/plugin.json, .codex-plugin/plugin.json and package.json together` becomes `a release bumps .claude-plugin/plugin.json, .codex-plugin/plugin.json, package.json, engine/plugin.yaml and engine/pyproject.toml together`.
6. `AGENTS.md`, Shipping paragraph: `` bumps `version` in `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json` and `package.json`; `` becomes `` bumps `version` in `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json` and `package.json`, and sets the same version in `engine/plugin.yaml` and `engine/pyproject.toml`; ``. In the bullet that starts `- Engine rules are`, add `` `bash scripts/publish.test.sh` `` to the script tests.
7. Run `bash scripts/publish.test.sh`. It must print `publish.test: ok`.

**Verify:** `bash scripts/publish.test.sh && bash -n scripts/publish.sh && grep -q 'engine/pyproject.toml together' docs/review-lenses.md && grep -q 'engine/pyproject.toml' AGENTS.md`

## Task 4
**Agent kinds A1: confirm the last sync brought it, or bring the closed branch over as a forge branch**

**Exists because:** A1 is `hermes-muster#112`, a draft with code. Merged, its code and decision came with task 1, and this task proves the decision is in the one set of records. Closed unmerged, its commits exist only in a repository that task 5 archives. Without this task they are retyped by hand under new paths, or lost.

**Model:** sonnet

**Files:** `#112` merged: none (checks only). `#112` closed unmerged: nothing on this branch. On the new forge branch `feat/agent-kinds`: `engine/**` (changed only by the `git subtree pull` merge commit), `engine/docs/plans/2026-11-29-agent-kinds.md` moved to `docs/plans/`, `engine/docs/decisions/2026-11-29-agent-kinds.md` moved to `docs/decisions/`.

**Interfaces:** consumes `refs/pull/112/head` of `hermes-muster`, task 1's sync and task 2's move of the decisions. Produces, when merged: `engine/muster/codex.py`, `pi.py`, `omp.py` and `docs/decisions/2026-11-29-agent-kinds.md`, which phase 2's `agents.json` task and A2 read. When closed: the forge branch `feat/agent-kinds`, which `/forge:build` continues. Until it merges, phase 2's adapter test skips.

**Steps:**

1. `s=$(gh pr view 112 -R jasonrr/hermes-muster --json state --jq .state)`. `OPEN` means the gate was wrong: stop.
2. `MERGED`: run the Verify command. There is no failing check first, because task 2 already moved the file. If the decision is still under `engine/docs/decisions/`, move it as task 2 step 5 does. `engine/docs/plans/2026-11-29-agent-kinds.md` stays in the archive: it is A1's finished plan. The task ends here.
3. `CLOSED`. Failing check first: the Verify command fails (forge has no `feat/agent-kinds`). The branch starts at the commit whose `engine/` equals the old `main`, before the records moved, so the pull meets no moved file:

```bash
old=https://github.com/jasonrr/hermes-muster.git
[ -z "$(git ls-remote origin refs/heads/feat/agent-kinds)" ] || { echo "forge already has feat/agent-kinds"; exit 1; }
git fetch -q "$old" main && want=$(git rev-parse 'FETCH_HEAD^{tree}')
start=$(git rev-list --first-parent HEAD | while read -r c; do [ "$(git rev-parse -q --verify "$c:engine")" = "$want" ] && { echo "$c"; break; }; done)
[ -n "$start" ] || { echo "no commit here has hermes-muster main as engine/"; exit 1; }
git checkout -q -b feat/agent-kinds "$start"
git subtree pull --prefix=engine -m "Bring hermes-muster#112 (closed unmerged) into engine/" "$old" refs/pull/112/head
```

4. If the pull stops on conflicts, they are in files both `main` and the branch changed (on 2026-11-29: `engine/tests/test_claude.py`, `engine/tests/test_herdr_core.py`). In each, the branch's side wins where it removed or rewrote code, and `main`'s new tests stay where they still apply. `git add` them and `git commit --no-edit`. Then run `bash scripts/test-engine.sh` on each conflicted test file and on `tests/test_kinds.py`. If they are not green after one attempt: `git merge --abort` when the merge is still open, `git checkout -q chore/muster-cutover && git branch -D feat/agent-kinds`, then stop and ask the human.
5. Put the plan and the design where forge's loop reads them: `mkdir -p docs/plans && git mv engine/docs/plans/2026-11-29-agent-kinds.md docs/plans/ && git mv engine/docs/decisions/2026-11-29-agent-kinds.md docs/decisions/`. The design is not edited. In the plan, insert after line 1 (its `# Plan:` title) a blank line and this block:

```text
> **Moved from `jasonrr/hermes-muster#112`, closed unmerged at the cutover.** In forge, muster is the folder `engine/`. Read this plan with these changes:
> 1. Every source, test and prompt path gains the prefix `engine/` (`muster/codex.py` is `engine/muster/codex.py`). The manual is `docs/muster/`. `docs/decisions/`, `docs/learnings.md` and `docs/review-lenses.md` are at forge's root.
> 2. Every pytest command runs as `bash scripts/test-engine.sh <the same test paths and flags>`. Never run pytest from forge's root.
> 3. The engine's rules are `engine/AGENTS.md`. The pull request is opened against `jasonrr/forge` and squash merged.
> 4. Tasks with a Deviations bullet in the design are built: tick them when the draft pull request is opened. Before the next task, run `git merge origin/main` once the cutover is on `main`. The manual and the records moved there, and git follows the renames.
```

6. `git add docs/plans/2026-11-29-agent-kinds.md && git commit -q -m "plan: agent-kinds moved to forge, paths under engine/"` (the two renames are the only other staged changes), `git push -q -u origin feat/agent-kinds`, `git checkout -q chore/muster-cutover`.
7. Leave the trail before the archive: `gh pr comment 112 -R jasonrr/hermes-muster --body "Continued in jasonrr/forge on branch feat/agent-kinds, under engine/."` A later agent-kinds pull request (A2, A3) that was closed unmerged is brought over the same way, with its own number and branch name.

**Verify:** `s=$(gh pr view 112 -R jasonrr/hermes-muster --json state --jq .state) && if [ "$s" = MERGED ]; then test -f docs/decisions/2026-11-29-agent-kinds.md && test -f engine/muster/codex.py && [ ! -e engine/docs/decisions ]; else [ "$s" = CLOSED ] && git fetch -q origin feat/agent-kinds && h=$(git ls-remote https://github.com/jasonrr/hermes-muster.git refs/pull/112/head | cut -f1) && git merge-base --is-ancestor "$h" FETCH_HEAD && git cat-file -e FETCH_HEAD:docs/decisions/2026-11-29-agent-kinds.md && git cat-file -e FETCH_HEAD:engine/muster/codex.py && git show FETCH_HEAD:docs/plans/2026-11-29-agent-kinds.md | grep -q scripts/test-engine.sh; fi`

## Task 5
**Cutover: the old repository points here and is archived, and the sync script is removed**

**Exists because:** while `hermes-muster` accepts pushes there are two places to change muster, and the design's "one repository" is not true. Without the pointer, existing installs and readers land on a dead repository with no way to find the new one. Without removing the sync script, an agent can run it and merge an archived tree's stale state over forge's edits.

**Model:** sonnet

**Files:** removed `scripts/sync-engine.sh`, `scripts/sync-engine.test.sh`. Changed `scripts/publish.sh`, `AGENTS.md`. In `jasonrr/hermes-muster`: `README.md` (one commit, its own pull request).

**Interfaces:** consumes `scripts/check-engine-install.sh` from phase 1. Produces the state every later phase assumes: `engine/` is edited only in forge.

**Steps:** Each is marked with who does it. "Human" steps are never done by an agent, even when it has the credentials. The agent does steps 1 to 5, then asks the human for 6 and 7 and waits.

1. (Agent) The branch is pushed and the install proof passes on it: `bash scripts/check-engine-install.sh "$(git rev-parse HEAD)"`.
2. (Agent) Nothing reached the old repository since task 1, and nothing is open there: `git fetch -q https://github.com/jasonrr/hermes-muster.git main && git merge-base --is-ancestor FETCH_HEAD HEAD && [ "$(gh pr list -R jasonrr/hermes-muster --state open --json number --jq length)" = 0 ]`. If it fails, the gate was wrong: stop and report. Do not run `scripts/sync-engine.sh` here: after task 2 it would merge into moved files.
3. (Agent) Remove the sync machinery: `git rm scripts/sync-engine.sh scripts/sync-engine.test.sh`. Delete the line `bash scripts/sync-engine.test.sh` from `scripts/publish.sh`. In `AGENTS.md`, replace the whole bullet that starts ``- Until `jasonrr/hermes-muster` is archived`` with ``- `engine/` is edited here like any other folder. Its history came in through `git subtree`, and the old repository `jasonrr/hermes-muster` is archived.`` In the bullet that starts `- Engine rules are`, the script tests become `` `bash scripts/test-engine.test.sh`, `bash scripts/publish.test.sh` ``.
4. (Agent) Open the pointer pull request in the old repository, one commit, titled `Muster has moved to jasonrr/forge`. In a fresh clone of `jasonrr/hermes-muster` on branch `chore/moved-to-forge`, replace the whole `README.md` with:

```text
# Muster has moved

Muster now lives in [jasonrr/forge](https://github.com/jasonrr/forge) under `engine/`, with this repository's full history. This repository is archived and takes no issues or pull requests.

- Hermes plugin: `hermes plugins install jasonrr/forge#engine --force`. The plugin is still named `muster`. Its settings, its data folder and its cron lines do not change. Do not run `hermes plugins remove muster` first: that deletes the settings.
- Standalone: `uv tool install --editable --force <forge checkout>/engine`.
- Manual: https://github.com/jasonrr/forge/tree/main/docs/muster
```

5. (Agent) Copy the "After the merge" list below into this pull request's body under that heading. The plan file is removed at review, and the pull request body is what remains.
6. (Human) Merge the pointer pull request.
7. (Human) Archive: `gh repo archive jasonrr/hermes-muster --yes`. It can be undone in the repository's settings.

**After the merge** (not part of Verify. Steps 2 to 7 are the human's, on mbp-dev, where muster is installed):

1. (Human) Merge this pull request with the `gh pr merge --merge` command in the plan's header. Then, on the human's "ship it": `git checkout main && git pull --ff-only && scripts/publish.sh minor` (the roadmap's level for 1b), with `HERMES_PYTHON` exported so the release does not skip the engine suite.
2. `git -C ~/Code/forge pull --ff-only`. Read the Hermes install again: `ls -ld ~/.hermes/profiles/bean/plugins/muster` and `jq .muster ~/.hermes/profiles/bean/plugins/.install-metadata.json`. On 2026-11-29 it was a pinned folder, so: `hermes -p bean plugins install jasonrr/forge#engine --force --ref "$(git ls-remote https://github.com/jasonrr/forge.git refs/heads/main | cut -f1)"`. If it is no longer pinned, drop `--ref`. If it has become a symlink, Hermes refuses to install over it: `ln -sfn ~/Code/forge/engine ~/.hermes/profiles/bean/plugins/muster`. Never `hermes plugins remove muster`.
3. Restart the gateway (the manual says so after every install, `docs/muster/setup.md`). Check: `hermes -p bean muster launch --help` exits 0, `hermes -p bean plugins list` shows `muster` enabled, and `jq -r .muster.source ~/.hermes/profiles/bean/plugins/.install-metadata.json` names `jasonrr/forge`.
4. Standalone: `uv tool install --editable --force ~/Code/forge/engine`. Then `muster launch --help` exits 0, and the next cron minute adds no error to `~/automations/logs/muster-cron.log`.
5. Cron script copies: `for d in ~/.hermes/scripts ~/.hermes/profiles/bean/scripts; do for s in tick flush cleanup; do diff ~/Code/forge/engine/scripts/muster-$s.sh "$d/muster-$s.sh"; done; done` prints nothing. If it prints, copy the three files again.
6. Skill links: `find ~/.claude/skills ~/.codex/skills -maxdepth 2 -lname '*/hermes-muster/*'` lists them (on 2026-11-29: `~/.codex/skills/muster-dispatch/SKILL.md`). Relink each with `ln -sfn` to the same path under `~/Code/forge/engine/` (phase 3 replaces these links).
7. The old checkout `~/Code/hermes-muster` is kept or deleted as the human chooses, once `git -C ~/Code/hermes-muster status --porcelain` shows nothing they still need.
8. Agent kinds: A2 (`feat/codex-roles`) and A3 (`feat/pi-omp-roles`) are planned in forge with `/forge:plan` from `docs/decisions/2026-11-29-agent-kinds.md`. If task 4 made the forge branch `feat/agent-kinds`, A1 is finished there first with `/forge:build`.

**Verify:** `[ "$(gh repo view jasonrr/hermes-muster --json isArchived --jq .isArchived)" = true ] && [ "$(gh pr list -R jasonrr/hermes-muster --state open --json number --jq length)" = 0 ] && gh api repos/jasonrr/hermes-muster/readme -H "Accept: application/vnd.github.raw" | grep -q 'github.com/jasonrr/forge' && git merge-base --is-ancestor "$(gh api repos/jasonrr/hermes-muster/commits/main --jq '.parents[0].sha')" HEAD && [ ! -e scripts/sync-engine.sh ] && ! grep -q 'sync-engine' AGENTS.md scripts/publish.sh`

The fourth check proves nothing but the pointer commit is missing from forge: the old `main`'s tip is the pointer, and its first parent must already be in this branch's history.

## No-muster check

1. No file a forge install loads changed: `git diff --quiet origin/main...HEAD -- skills hooks pi herdr show openmausbot prompts .claude-plugin .codex-plugin .agents package.json` exits 0.
2. Forge's own tests pass with no Python: `HOME="$(mktemp -d)" HERMES_PYTHON=/nonexistent bash scripts/test-engine.sh --skip-ok` prints the skip line (the empty `HOME` hides Hermes's own interpreters), then `bash hooks/session-start.test.sh && node --test show/*.test.mjs && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && node --test herdr/mods/forge/model.test.js && bash scripts/publish.test.sh`.
3. The one forge-side behavior that moves is this repository's own reviews. Their lenses now come from `docs/review-lenses.md` instead of `.claude/dev-loop.md` (the skills already prefer the committed file, `skills/review-branch/SKILL.md:18`). The three forge charters are unchanged, each gains an engine half, and channel-safety is new. A branch review still starts at most three reviewers (`:22`), so it now runs correctness, invariants and channel-safety and names simplicity as not run, as the file's first paragraph says. No other repository reads either file.

## Live run

After "After the merge" steps 1 to 4, on mbp-dev, in `~/Code/forge` on `main`:

1. `bash scripts/check-engine-install.sh` (no SHA: it installs `main` into scratch homes) prints `ok (standalone and Hermes)`.
2. Scratch standalone run. `export T="$(mktemp -d)" MUSTER_HOME="$T/muster" UV_TOOL_DIR="$T/tools" UV_TOOL_BIN_DIR="$T/bin" PATH="$T/bin:$PATH"`, then `uv tool install --editable engine` and `[ "$(command -v muster)" = "$T/bin/muster" ]`. Inside `$T`: `gh repo create "$(gh api user --jq .login)/forge-p1b-live" --private --clone --add-readme`. Write `$MUSTER_HOME/config.toml` with the keys of `docs/muster/setup.md`, section "Standalone": `repos = ["<login>/forge-p1b-live=<T>/forge-p1b-live"]`, `approver_login`, `approver_id` (`gh api user --jq .id`), `host` (the one this machine uses) and `worktrees = "<T>/worktrees"`. Write `$T/brief.md`: `Add a file hello.txt holding the word hello. No design is needed.` Then `muster launch --cwd "$T/forge-p1b-live" --branch chore/p1b-live --title "P1b live run" --brief "$T/brief.md"`. Run `muster flush` each minute and answer what `muster decisions list` shows, until the throwaway repository has an open pull request.
3. Proof the record edits are live in the installed engine: `MUSTER_HOME="$T/empty" muster launch --cwd "$T/forge-p1b-live" --branch chore/x --title x --brief "$T/brief.md"` fails with a message that names `docs/muster/setup.md#standalone` (`engine/muster/config.py`, the "no settings file" message).
4. The real installs answer: `hermes -p bean muster launch --help` exits 0, and `~/automations/logs/muster-cron.log` shows no error from the cron minutes since the reinstall.
5. Record date, machine, commit and result as a Deviations bullet in the design. The human deletes the throwaway repository and `$T`.

## Not in this phase

- **Building agent kinds.** A1 is built in `hermes-muster#112`, or on the forge branch `feat/agent-kinds` that task 4 makes when `#112` was closed unmerged. The plans for A2 (Codex roles, `model_tiers`) and A3 (pi and omp roles) are not written here: `/forge:plan` writes each from `docs/decisions/2026-11-29-agent-kinds.md` when its turn comes (roadmap).
- **Sorting muster's 41 old plans** (`engine/docs/plans/`): cut from this plan. They stay, for the four reasons in Research. The tool is `prompts/clean-up-plans.md`, as its own pull request, once someone wants it.
- **Rewriting paths inside the moved decisions and learnings** (`muster/pipeline.py` to `engine/muster/pipeline.py`): cut. They are dated records. Nothing reads them by path, and `AGENTS.md` says how to read them.
- **Folding `engine/README.md` into the root README, or rewriting the manual for the three grades:** phase 5 (`docs/surfaces.md`, setup docs from the new install path).
- **Renaming the Python package `hermes-muster` or the plugin `muster`:** cut by the design ("Renaming the engine"). The unchanged name is also what lets `uv tool install --force` and `hermes plugins install --force` replace the old install in place.
- **Reading every lens, at most three reviewers, omitted lenses reported:** phase 2. Until then muster's pipeline reads the first three lenses of the root file (correctness, invariants, channel-safety) and leaves out simplicity, as it did in its own repository.
- **The contract fixtures, `muster status --json`, `muster plan check`:** phase 2. **Standards, `MUSTER_PANE`, `coordinate`:** phase 3.
- **Rewriting the imported commits that carry a `Claude-Session:` trailer:** a human decision, flagged in phase 1. After the archive it would no longer break a pull, but it would change every imported commit id.

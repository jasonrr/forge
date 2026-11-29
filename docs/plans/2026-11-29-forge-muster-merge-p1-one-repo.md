# Plan: One repository (forge imports muster as `engine/`)

**Goal:** `jasonrr/forge` holds muster under `engine/` with its full history, can pull it again, runs its Python suite from one command and from the release script, and both installs from the new location are proven, with no file under `engine/` edited.

**Design:** `docs/decisions/2026-11-29-forge-muster-merge.md`, point 2 (one repository): the import, the subfolder that is the whole plugin, the standalone install, two test suites. Point 2's records, one-version and cutover bullets are built by `docs/plans/2026-11-29-forge-muster-merge-p1b-cutover.md`.

**Branch:** `chore/import-muster`

**Depends on:** nothing. `jasonrr/hermes-muster` may keep changing. Each later change comes over with `scripts/sync-engine.sh` in its own pull request, the last one in p1b task 1.

**Verify (whole phase):** `bash hooks/session-start.test.sh && node --test show/*.test.mjs && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && node --test herdr/mods/forge/model.test.js && bash scripts/sync-engine.test.sh && bash scripts/test-engine.test.sh && bash scripts/test-engine.sh && git merge-base --is-ancestor 4d2f0162764905f438d2cafdc62eb970a80f1c97 HEAD && git diff --quiet 'HEAD^{/Import jasonrr.hermes-muster as engine}' HEAD -- engine`

**The engine suite needs `HERMES_PYTHON` on this machine.** `scripts/test-engine.sh` exits 1 on `MacBook-Pro.local` until it is exported: neither of Hermes's two interpreters here has pytest. Task 2, step 5 has the exact lines. Export it in every shell that runs the line above or task 2's Verify.

**How this pull request is merged (read before task 1).** With a merge commit: `gh pr merge <n> --merge --match-head-commit "$(git rev-parse HEAD)"`. Never squash, never rebase, and never through muster's Merge button, which squashes (`muster/decisions.py:797` in the clone). Reason: `git subtree add` makes a commit with two parents, forge's `HEAD` and muster's tip (`$(git --exec-path)/git-subtree:913-917`, git 2.54.0). A squash merge keeps the files and drops the second parent, so muster's whole history disappears and the next `git subtree pull` stops with `refusing to merge unrelated histories`. A rebase merge cannot keep a two-parent commit either. This conflicts with two standing rules: the human's global rule "Merge via PR; prefer linear history" (`~/.codex/AGENTS.md:49`) and forge's habit of squash merges (`AGENTS.md:14` names "the squash-merge message on `main`"). The conflict is resolved by exception: this pull request, and every later one that contains a `scripts/sync-engine.sh` run, is merged with `--merge`. All others stay squash merges. The repository allows it (`gh repo view jasonrr/forge --json mergeCommitAllowed` is `true`, and `main` has no branch protection and no rulesets, read 2026-11-29). `/forge:review-branch` ends by offering "merge it" and names no merge method (`skills/review-branch/SKILL.md:50`). On this branch the agent never takes that option: it marks the pull request ready and leaves the command above to the human. Never `git rebase` this branch, and never run `scripts/sync-engine.sh` on it, because the checks below compare `engine/` with the import commit. If `main` moves, merge `main` into the branch. If `hermes-muster` moves, that sync is its own later pull request. After the merge, check the history survived: `git fetch origin main && git merge-base --is-ancestor 4d2f0162764905f438d2cafdc62eb970a80f1c97 origin/main`.

## Research

Roadmap coverage. The roadmap's exit for phase 1 (`docs/plans/2026-11-29-forge-muster-merge.md:62`) is: `engine/` with its history and a sync script (task 1), `scripts/test-engine.sh` in `publish.sh` (task 2), both installs proven in scratch homes (task 3), nothing behaves differently (task 4 and the No-muster check). The records, the one version and the archive are phase 1b (`:63`), because each edits files under `engine/`, which phase 1 never does (`:27`).

"The clone" below is `/Users/jasonrosoff/.cache/forge-research/hermes-muster` at `3d10786` (95 commits, 222 tracked files, 3.3 MB). After task 1 the same file is at `engine/<path>`. Upstream may move again before the import. Line numbers and counts below are as of `3d10786`.

**Patterns the tasks follow**

- Shell scripts: `set -euo pipefail`, `cd "$(dirname "$0")/.."`, a `die()` helper (`scripts/publish.sh:5-7`). A missing tool is skipped with one printed line (`scripts/publish.sh:30`).
- Shell tests: a `*.test.sh` beside the script, `here=` for its folder, `mktemp -d` with a `trap` that removes it, bare commands as assertions under `set -e` (`hooks/session-start.test.sh:1-9`).
- `git subtree` without `--squash`: `add` reads the tree under the prefix and commits with parents `HEAD` and the upstream commit (`git-subtree:885-917`). `pull` is `git fetch` then `git merge --no-ff -Xsubtree=<prefix>` (`git-subtree:1061-1064`, `1069-1080`). `-m` sets the message for both (`git subtree -h`). Both refuse a tree with tracked modifications (`git-subtree:772-782`).
- The engine suite's standing rules, from muster's own learnings (clone `docs/learnings.md:249`, `:267`): inside a muster pane `MUSTER_PANE` makes `tests/test_standalone_e2e.py` fail, and in a Herdr desktop session two tests in `tests/test_bridge.py` hang (`:92` `test_sigterm_from_claude_means_the_pane_answered`, `:101` `test_the_pane_answering_as_the_hook_emits_is_never_reported_confirmed`). The fix there is `env -u MUSTER_PANE` and `-k "not sigterm and not pane_answering_as_the_hook"`. A Verify line that named the hanging file never ended. Whether `fix/test-suite-audit` ended the hang is not proven, so the filter stays. p1b task 1 tests it and removes the filter if it can.
- The interpreter. Muster's own line is `"${HERMES_PYTHON:-$HOME/.hermes/hermes-agent/.venv/bin/python}" -m pytest -q` (clone `README.md:149`). The suite imports Hermes modules (`hermes_cli`, `tools`, `hermes_constants`. Some tests skip without them), so it wants Hermes's own Python with pytest added. Decided 2026-11-29: `test-engine.sh` tries `$HERMES_PYTHON`, then `~/.hermes/hermes-agent/.venv/bin/python`, then `~/.hermes/hermes-agent/venv/bin/python`, and uses the first that can `import pytest`. On this machine (`MacBook-Pro.local`) `.venv/` does not exist, and `venv/bin/python` (3.11, imports `hermes_cli`) has no pytest. So the suite runs here only with `HERMES_PYTHON` exported. Task 2, step 5 says to what.

**Every place muster assumes it sits at a repository root.** The whole tree moves together, so a path computed from a file's own location does not change. Proof per item:

| Where (clone path:line) | What it assumes | Under `engine/` |
|---|---|---|
| `muster/config.py:228` | `PROMPTS` is `<this file>/../../prompts` | No change. Resolves to `engine/prompts`. Standalone needs an editable install so `__file__` stays in the checkout (`docs/setup.md:284`). |
| `__init__.py:7`, `:9`, `:18` | `from .muster import ...`, `root = Path(__file__).resolve().parent`, `root / "prompts"` | No change. Hermes copies only the subfolder, so the plugin folder still holds `__init__.py`, `muster/` and `prompts/` side by side. |
| `pyproject.toml:21-23` | `testpaths = ["tests"]`, `pythonpath = ["."]`, `--import-mode=importlib`, all relative to the folder holding `pyproject.toml` | No change when pytest runs inside `engine/`. Forge's root has no `pyproject.toml`, `pytest.ini` or `conftest.py`. |
| `pyproject.toml:15` | `packages = ["muster", ...]` relative to `pyproject.toml` | No change. `uv tool install --editable engine` reads it there. |
| `tests/test_cli.py:12`, `tests/test_gateway.py:17`, `tests/test_prompts.py:17`, `tests/test_config.py:291`, `tests/test_operating_profile.py:234`, `tests/test_sandbox.py:30`, `tests/test_pipeline_branch.py:21` | `Path(__file__).resolve().parent.parent` is the plugin root (`plugin.yaml`, `__init__.py`, `README.md`, `docs/review-lenses.md`) | No change. All resolve to `engine/`. |
| `tests/acceptance/conftest.py:27`, `gate.py:24`, `test_shim.py:13` | `parents[2]` is the checkout to install. `conftest.py:139` links `plugins/muster` to it | No change. `engine/` is the plugin, which is also what Hermes installs. |
| `tests/test_pipeline_text.py:68`, `:74` | `Path("docs/plans/2026-11-28-role-contracts.md")` and `Path("docs/review-lenses.md")` relative to the **current folder** | **Needs the suite to run with `engine/` as the current folder.** Task 2's script does the `cd`. Run from forge's root these two tests fail. |
| `tests/test_prompts.py:85` | `git ls-files prompts` with `cwd=ROOT` | No change. Git prints paths relative to the current folder, so the output is still `prompts/<name>.md`. |
| `scripts/muster-tick.sh:3`, `muster-flush.sh:3`, `muster-cleanup.sh:3` | Nothing: each is `exec <hermes> muster <verb>`. They are copied to `$HERMES_HOME/scripts/` (`docs/setup.md:54`) | No code change. The copy source becomes `engine/scripts/*.sh` (a docs line, changed in p1b). |
| `plugin.yaml:13`, `:26`; `muster/config.py:75`, `muster/adhoc.py:420`, `muster/sandbox.py:24` | Text that says "see docs/setup.md" or "docs/channels.md" | Still true until the manual moves. p1b task 2 changes them. |
| `README.md` (21 links), `docs/*.md`, `docs/decisions/*.md` relative links | Links relative to each file | No change now. Every target moves with its source. p1b task 2 lists the ones that break when records move. |
| `muster/core.py:18-23`, `:91-94`, `:114-136` | File names inside a target worktree's git folder, the `worktrees` setting, Hermes's home | Not relative to the plugin. No change. |
| `tests/test_hermes_private.py:16` | Hermes's checkout: `$HERMES_AGENT_DIR`, else `~/.hermes/hermes-agent` | Not a root assumption, but the result depends on that checkout's version (clone `docs/learnings.md:234`). Unchanged by the move. |

**What `hermes plugins install jasonrr/forge#engine` does** (files under `~/.hermes/hermes-agent/hermes_cli/`):

1. `_resolve_git_url` (`plugins_cmd.py:301-337`) splits at `#`: URL `https://github.com/jasonrr/forge.git`, subfolder `engine`. The design calls this function `_parse_identifier`. That name does not exist.
2. `_clone_plugin_repo` (`plugins_cmd_git.py:218-257`) makes a depth-1 blobless clone under `$HERMES_HOME/plugins/.install-*/plugin` and checks out only `/engine/` (`_restrict_checkout_to_subdir`, `:207-215`). With `--ref <40-character SHA>` it fetches and detaches at that commit (`:160-179`) and records the install as pinned.
3. `_resolve_subdir_within` (`plugins_cmd.py:340-354`) refuses a subfolder that is missing, is a file, or resolves outside the clone.
4. The installed folder is named by the manifest, not the subfolder: `manifest.get("name")` (`plugins_cmd_install.py:448-449`) is `muster` (`engine/plugin.yaml:1`). `_sanitize_plugin_name` (`plugins_cmd.py:269-294`) gives `$HERMES_HOME/plugins/muster`. Only the subfolder's tree is published there (`plugins_cmd_install.py:548`).
5. The record in `$HERMES_HOME/plugins/.install-metadata.json` under key `muster` is `{"pinned": ..., "revision": <sha>, "source": <url>#engine}` (`plugins_cmd_install.py:509-513`, `plugins_cmd_git.py:193-195`). For the shorthand the URL keeps `.git`: `_resolve_git_url` builds `https://github.com/jasonrr/forge.git` and `_scrub_git_url` (`plugins_cmd_git.py:182-190`) keeps the path, so the source is `https://github.com/jasonrr/forge.git#engine`. The `mem0` record on this machine has the same shape (`"source": "https://github.com/mem0ai/mem0#integrations/hermes-plugin-mem0"`, folder `~/.hermes/plugins/mem0`). Its URL has no `.git` because it came from the catalog.
6. Flags (`hermes plugins install --help`): `--force`, `--ref COMMIT_SHA`, `--enable`, `--no-enable`, `--no-deps`, `--yes-deps`.
7. What a scratch `HERMES_HOME` does not isolate. The plugin folder, the metadata file and `config.yaml` are under `HERMES_HOME` (`_plugins_dir`, `plugins_cmd.py:262-266`). But publication goes through Hermes's package manager (`publish_plugin`, `plugins_transaction.py:17-49`), which takes the install lock of the real Hermes checkout and records a receipt for it (`pm/install.py`, `_venv_install_lock` and `_publish_inactive`). For a plugin that is not enabled it changes no dependency.

**What each harness does with the extra `engine/` tree.** Nothing must exclude it.

- Claude Code: the marketplace entry's source is the whole repository (`.claude-plugin/marketplace.json:10`, `"source": "./"`). Its cache already holds every top-level folder, used or not (`~/.claude/plugins/cache/forge/forge/0.4.0/` lists `docs`, `dev_scripts`, `prompts`, `scripts`). `engine/` will be copied too and read by nothing.
- Codex: skills come only from `./skills/` (`.codex-plugin/plugin.json:10`). The source is the whole repository (`.agents/plugins/marketplace.json:7`), and `~/.codex/plugins/cache/forge/forge/<version>/` holds the whole tree today.
- pi: only `skills` and two named extension files are loaded (`package.json:8-11`). There is no `files` field and no `.npmignore`.
- omp: installs the same marketplace (`README.md:32-35`) as a clone of the whole repository (`~/.omp/plugins/cache/plugins/forge___forge___0.7.4/` holds every top-level folder). `[UNVERIFIED]` which manifest names its skills. The live run checks its skill list after the release.
- The clone has no `SKILL.md`, `hooks.json`, `.mcp.json`, `package.json` or `.claude/` file (`git ls-files` in the clone), so no harness can discover a component inside `engine/`.
- One intended effect: `engine/CLAUDE.md` (the one line `@AGENTS.md`) and `engine/AGENTS.md` load as nested rules when an agent works inside forge's `engine/` folder.

## Task 1
**Import muster under `engine/` with its history, and a script that repeats the pull**

**Exists because:** without the history the design's "imports with its history" is false and `git subtree pull` has no merge base. Without the script, the pull is retyped by hand until the cutover, and one `--squash` or one run on `main` breaks the next pull.

**Model:** sonnet

**Files:** new `scripts/sync-engine.sh`, new `scripts/sync-engine.test.sh`, new `engine/**` (muster's whole tree, 222 files at `3d10786`, made by `git subtree add` only, never by hand).

**Interfaces:** produces `engine/` (consumed by every later task and phase) and `scripts/sync-engine.sh` (consumed by p1b task 1, which runs it for the last time, and removed by p1b task 5). Environment overrides `ENGINE_REMOTE` and `ENGINE_BRANCH` exist for the test only.

**Steps:**

1. Check the start state: `[ ! -e engine ] && [ -z "$(git status --porcelain --untracked-files=no)" ] && [ "$(git branch --show-current)" = chore/import-muster ]`.
2. Write the failing test `scripts/sync-engine.test.sh`:

```bash
#!/usr/bin/env bash
# Runs sync-engine.sh against two throwaway repositories: an upstream, and a repository laid out like this one.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main "$t/up"; echo one > "$t/up/a.txt"
git -C "$t/up" add a.txt; git -C "$t/up" commit -q -m "up one"
git init -q -b main "$t/repo"; mkdir "$t/repo/scripts"; cp "$here/sync-engine.sh" "$t/repo/scripts/"
git -C "$t/repo" add scripts; git -C "$t/repo" commit -q -m base
run() { (cd "$t/repo" && ENGINE_REMOTE="$t/up" bash scripts/sync-engine.sh 2>&1); }
refuses() { local out; if out=$(run); then echo "expected a refusal: $out" >&2; exit 1; fi
  echo "$out" | grep -q "$1" || { echo "wrong refusal: $out" >&2; exit 1; }; }
refuses "no engine/"
(cd "$t/repo" && git subtree add --prefix=engine "$t/up" main >/dev/null 2>&1)
refuses "on main"
git -C "$t/repo" checkout -q -b chore/sync
out=$(run); echo "$out" | grep -q "already current"
echo two > "$t/up/b.txt"; git -C "$t/up" add b.txt; git -C "$t/up" commit -q -m "up two"
out=$(run); echo "$out" | grep -q "pulled 1 commits"
[ "$(cat "$t/repo/engine/b.txt")" = two ]
git -C "$t/repo" merge-base --is-ancestor "$(git -C "$t/up" rev-parse HEAD)" HEAD  # history kept, not squashed
[ "$(git -C "$t/repo" rev-list --count --min-parents=2 HEAD)" = 2 ]                 # the add and the pull are merges
echo dirty >> "$t/repo/engine/a.txt"; refuses "not clean"
echo "sync-engine.test: ok"
```

3. Run `bash scripts/sync-engine.test.sh`. It must fail (`cp`: no `sync-engine.sh`).
4. Write `scripts/sync-engine.sh` and `chmod +x` both files:

```bash
#!/usr/bin/env bash
# Pull jasonrr/hermes-muster main into engine/ with its history (git subtree, never --squash).
# Run it on a branch. The pull makes a merge commit, so that branch's pull request must be merged
# with a merge commit (gh pr merge --merge): a squash or rebase merge drops the engine's history.
# ENGINE_REMOTE and ENGINE_BRANCH override the source; the test uses them.
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "sync-engine: $*" >&2; exit 1; }
remote="${ENGINE_REMOTE:-https://github.com/jasonrr/hermes-muster.git}"
branch="${ENGINE_BRANCH:-main}"
[ -d engine ] || die "no engine/ here; import it first (git subtree add --prefix=engine)"
[ "$(git branch --show-current)" != main ] || die "on main; run this on a branch and merge its pull request with a merge commit"
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "working tree not clean"
before=$(git rev-parse HEAD)
git subtree pull --prefix=engine -m "Sync engine/ from hermes-muster $branch" "$remote" "$branch" \
  || die "the merge stopped. Conflicts: resolve them and git commit, or git merge --abort. 'refusing to merge unrelated histories': the import was squash-merged and the engine's history is gone, so stop and tell the human"
if [ "$(git rev-parse HEAD)" = "$before" ]; then
  echo "sync-engine: engine/ is already current"
else
  echo "sync-engine: pulled $(git rev-list --count "$before"..FETCH_HEAD) commits into engine/; merge this branch's pull request with: gh pr merge --merge"
fi
```

5. Run the test again. It must print `sync-engine.test: ok`. Commit the two files by path. `git subtree add` refuses a staged change, so commit before step 6.
6. Import: `git subtree add --prefix=engine -m "Import jasonrr/hermes-muster as engine/ with its history" https://github.com/jasonrr/hermes-muster.git main`.
7. Check the import. All three must hold. If one fails, do not push: stop and report.
   - `[ "$(git rev-parse HEAD^2)" = "$(git rev-parse FETCH_HEAD)" ]` (the second parent is muster's tip, the commit `git subtree add` just fetched, `git-subtree:880-881`).
   - `[ "$(git rev-parse HEAD:engine)" = "$(git rev-parse 'HEAD^2^{tree}')" ]` (`engine/` is muster's tree, byte for byte).
   - `git merge-base --is-ancestor 4d2f0162764905f438d2cafdc62eb970a80f1c97 HEAD` (muster's first commit is reachable).
8. Push the branch. Do not amend, rebase or squash from here on. Count what came in: `git rev-list --count 'HEAD^{/Import jasonrr.hermes-muster as engine}^2'` (95 at `3d10786`) and `git log --grep='Claude-Session:' --format=%h 'HEAD^{/Import jasonrr.hermes-muster as engine}^2' | wc -l` (40 at `3d10786`). Put these two lines at the top of the pull request body, with the two counts filled in: `Merge with a merge commit only: gh pr merge --merge. A squash or rebase destroys the imported history.` and `<m> of the <n> imported commits carry a Claude-Session: trailer. They are kept, because rewriting them breaks git subtree pull. Close this pull request if that is not acceptable.`

Notes for the reviewer of this task: the diff is muster's whole imported tree. Review `scripts/sync-engine.sh`, its test and step 7's three checks. Do not read the imported tree: step 7's second check proves it is unchanged.

Known and accepted: 40 of muster's 95 commits (at `3d10786`) carry a `Claude-Session:` trailer, which `AGENTS.md:14` forbids for commits made here. They are imported as they are. Rewriting them changes every commit id and breaks `git subtree pull`. They are reachable from `main` but are not on its first-parent line. The human is told in the pull request body.

**Verify:** `bash scripts/sync-engine.test.sh && git merge-base --is-ancestor 4d2f0162764905f438d2cafdc62eb970a80f1c97 HEAD && test -f engine/plugin.yaml && test -f engine/muster/pipeline.py && git rev-parse -q --verify 'HEAD^{/Import jasonrr.hermes-muster as engine}^2' >/dev/null && git diff --quiet 'HEAD^{/Import jasonrr.hermes-muster as engine}' HEAD -- engine`

## Task 2
**One command runs the engine suite from inside `engine/`, and the release script calls it**

**Exists because:** two engine tests read paths relative to the current folder (`engine/tests/test_pipeline_text.py:68`, `:74`), `MUSTER_PANE` fails one file and two tests hang in a Herdr session. Without one script, the interpreter, the `cd`, the `env -u` and the `-k` filter are copied into `publish.sh`, `AGENTS.md` and every later plan's Verify line. Without the `publish.sh` call, a release ships an engine nobody tested.

**Model:** sonnet

**Files:** new `scripts/test-engine.sh`, new `scripts/test-engine.test.sh`, changed `scripts/publish.sh`.

**Interfaces:** produces `bash scripts/test-engine.sh [--skip-ok] [pytest arguments]`. Every later phase writes its engine Verify lines as `bash scripts/test-engine.sh tests/<file>.py`. The interpreter is the first of `$HERMES_PYTHON`, `~/.hermes/hermes-agent/.venv/bin/python`, `~/.hermes/hermes-agent/venv/bin/python` that can `import pytest`. Exit 1 when none can, unless `--skip-ok`. A caller that wants the skip for certain also sets `HOME` to an empty folder. Consumes `engine/` from task 1.

**Steps:**

1. Write the failing test `scripts/test-engine.test.sh`:

```bash
#!/usr/bin/env bash
# Checks test-engine.sh with a stand-in interpreter: the skip rule, the order it looks in, the folder it runs in, what it passes.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
# No interpreter (an empty HOME hides Hermes's two): exit 1 by default, exit 0 with a printed line under --skip-ok.
mkdir "$t/home"
if out=$(HOME="$t/home" HERMES_PYTHON="$t/none" bash "$here/test-engine.sh" 2>&1); then echo "expected exit 1: $out" >&2; exit 1; fi
echo "$out" | grep -q "no Python with pytest"
out=$(HOME="$t/home" HERMES_PYTHON="$t/none" bash "$here/test-engine.sh" --skip-ok 2>&1)
echo "$out" | grep -q "skipping the engine suite"
# A stand-in interpreter records the folder, MUSTER_PANE and its arguments.
cat > "$t/py" <<'EOF'
#!/bin/sh
[ "$1" = -c ] && exit 0
{ pwd -P; echo "pane=${MUSTER_PANE-unset}"; printf '%s\n' "$@"; } > "$REC"
EOF
chmod +x "$t/py"
REC="$t/rec" MUSTER_PANE=1 HERMES_PYTHON="$t/py" bash "$here/test-engine.sh" tests/test_cli.py
[ "$(sed -n 1p "$t/rec")" = "$(cd "$here/../engine" && pwd -P)" ]
grep -qx "pane=unset" "$t/rec"
[ "$(sed -n '3,$p' "$t/rec" | tr '\n' ' ')" = "-m pytest -q -k not sigterm and not pane_answering_as_the_hook tests/test_cli.py " ]
# Order: HERMES_PYTHON without pytest is passed over, .venv comes before venv, venv is used when it is the only one.
printf '#!/bin/sh\nexit 1\n' > "$t/bad"; chmod +x "$t/bad"
h="$t/home/.hermes/hermes-agent"; mkdir -p "$h/venv/bin" "$h/.venv/bin"
printf '#!/bin/sh\n[ "$1" = -c ] && exit 0\necho venv > "$REC"\n' > "$h/venv/bin/python"; chmod +x "$h/venv/bin/python"
REC="$t/rec2" HOME="$t/home" HERMES_PYTHON="$t/bad" bash "$here/test-engine.sh"; [ "$(cat "$t/rec2")" = venv ]
printf '#!/bin/sh\n[ "$1" = -c ] && exit 0\necho dotvenv > "$REC"\n' > "$h/.venv/bin/python"; chmod +x "$h/.venv/bin/python"
REC="$t/rec2" HOME="$t/home" HERMES_PYTHON="$t/bad" bash "$here/test-engine.sh"; [ "$(cat "$t/rec2")" = dotvenv ]
echo "test-engine.test: ok"
```

2. Run it. It must fail (no `test-engine.sh`).
3. Write `scripts/test-engine.sh` and `chmod +x` both files:

```bash
#!/usr/bin/env bash
# Run the engine's Python suite from inside engine/: two of its tests read paths relative to that folder.
# Usage: scripts/test-engine.sh [--skip-ok] [pytest arguments]
#   --skip-ok   exit 0 with a printed line when no Python with pytest is found (publish.sh passes it)
# The interpreter is the first of these that can import pytest: HERMES_PYTHON, Hermes's .venv, Hermes's venv.
set -euo pipefail
cd "$(dirname "$0")/../engine"
skip_ok=""
if [ "${1:-}" = --skip-ok ]; then skip_ok=1; shift; fi
py=""
for c in "${HERMES_PYTHON:-}" "$HOME/.hermes/hermes-agent/.venv/bin/python" "$HOME/.hermes/hermes-agent/venv/bin/python"; do
  if [ -n "$c" ] && [ -x "$c" ] && "$c" -c 'import pytest' 2>/dev/null; then py="$c"; break; fi
done
if [ -z "$py" ]; then
  why="no Python with pytest (tried HERMES_PYTHON, then .venv and venv under $HOME/.hermes/hermes-agent)"
  if [ -n "$skip_ok" ]; then echo "test-engine: $why; skipping the engine suite"; exit 0; fi
  echo "test-engine: $why; set HERMES_PYTHON" >&2; exit 1
fi
# MUSTER_PANE makes tests/test_standalone_e2e.py fail inside a muster pane. The two SIGTERM tests in
# tests/test_bridge.py hang in a Herdr desktop session (engine/docs/learnings.md, "role-contracts").
# A -k given by the caller comes later and replaces this one.
exec env -u MUSTER_PANE "$py" -m pytest -q -k "not sigterm and not pane_answering_as_the_hook" ${1+"$@"}
```

4. Run `bash scripts/test-engine.test.sh`. It must print `test-engine.test: ok`.
5. Set the interpreter for this machine. If `bash scripts/test-engine.sh --collect-only -q >/dev/null` exits 0, one of the three interpreters has pytest and nothing is needed. On `MacBook-Pro.local` none has. The accepted answer here (decided 2026-11-29) is a wrapper around Hermes's `venv/bin/python`, outside the repository and outside `~/.hermes`:

```bash
d="$HOME/.cache/forge-engine"; h="$HOME/.hermes/hermes-agent/venv/bin/python"
uv pip install -q --python "$h" --target "$d/site" 'pytest>=8'   # --target writes only under $d
printf '#!/bin/sh\nPYTHONPATH="%s${PYTHONPATH:+:$PYTHONPATH}" exec "%s" "$@"\n' "$d/site" "$h" > "$d/python" && chmod +x "$d/python"
export HERMES_PYTHON="$d/python"
```

   `[UNVERIFIED]` that this wrapper works: it was written from reading and never run. Check: `"$HERMES_PYTHON" -c 'import pytest, hermes_cli'` exits 0. If it fails, stop and report. Export `HERMES_PYTHON` in every shell on this machine that runs a Verify line naming `scripts/test-engine.sh`, in this phase and later ones. Create no virtual environment inside `engine/`.
6. `[UNVERIFIED]` how long the suite takes (1,547 test functions at `3d10786`, all mocked). Run `time bash scripts/test-engine.sh` once to its end. If it takes more than 240 seconds, stop and report: every later plan's Verify line assumes it fits in 300.
7. If the suite is red, run it on the unmoved tree, with `py` set to the interpreter `test-engine.sh` uses on this machine (`$HERMES_PYTHON` here): `d=$(mktemp -d) && git archive 'HEAD^{/Import jasonrr.hermes-muster as engine}^2' | tar -x -C "$d" && (cd "$d" && env -u MUSTER_PANE "$py" -m pytest -q -k "not sigterm and not pane_answering_as_the_hook")`. That copy is not a git checkout, so `tests/test_prompts.py`'s `git ls-files` test fails there: ignore it. The same failing tests in both places mean the move did not cause them: stop and report the list. Upstream no longer keeps an expected-failures list (`tests/known_failures.txt` was removed by `fix/test-suite-audit`), and no file under `engine/` changes in this phase, so a red test is never silenced here. A test that fails only under `engine/` is a root assumption the Research table missed: stop and report it with its `path:line`.
8. Change `scripts/publish.sh`:
   - Lines 2-3, replace the comment with: `# Ship forge: test (the engine's Python suite too, when a Python with pytest is found), bump the version in the` / `# Claude, Codex and pi manifests, commit, tag, push to main, then refresh the local Claude Code, Codex and omp installs.`
   - After line 30 (the `herdr-app check` line) add:

```bash
bash scripts/sync-engine.test.sh
bash scripts/test-engine.test.sh
bash scripts/test-engine.sh --skip-ok
```

**Verify:** `bash scripts/test-engine.test.sh && bash scripts/test-engine.sh && bash -n scripts/publish.sh && grep -qx 'bash scripts/test-engine.sh --skip-ok' scripts/publish.sh`

## Task 3
**A script that proves both installs from the new location, in scratch homes**

**Exists because:** the design names this as a risk to prove before the old repository is archived ("`hermes plugins install owner/repo#subdir` names the installed folder ... proven for this plugin on a scratch `HERMES_HOME` in phase 1"). The proof runs at least three times (here, in the live run, in p1b task 5), and phase 3 needs it again when skills link into `engine/`. Typed by hand, it touches the real `~/.hermes`.

**Model:** sonnet

**Files:** new `scripts/check-engine-install.sh`.

**Interfaces:** produces `bash scripts/check-engine-install.sh [<40-character SHA pushed to origin>]`, exit 0 only when both installs work. p1b task 5 and the Live run call it. Consumes `engine/`.

**Steps:**

1. Three things reading could not settle. Check each by hand before writing code. If one is false, stop and report, do not work around it.
   - `[UNVERIFIED]` Hermes installs without a prompt in an empty home, and its security scan passes this tree. Read from code: `--no-enable` skips the enable question and `engine/plugin.yaml` declares no `requires_env`. Check: `HERMES_HOME="$(mktemp -d)" hermes plugins list </dev/null` exits 0 and `ls -A ~/.hermes/plugins` is unchanged. Prior art for a scratch home running real Hermes: `engine/tests/acceptance/conftest.py:129-140`.
   - `[UNVERIFIED]` GitHub serves a branch commit by SHA to the depth-1 fetch Hermes makes (`plugins_cmd_git.py:165`). The first run of the script with a SHA settles it.
   - `[UNVERIFIED]` what Hermes's package manager writes in the real checkout during a scratch install (Research, Hermes item 7). The script's check of the real home guards the parts that matter: plugins, metadata, settings.

   Settled on 2026-11-29, no check needed: uv honours `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR` (`UV_TOOL_DIR=/tmp/x uv tool dir` prints `/tmp/x`, uv 0.13.9), and the recorded source keeps `.git` (Research, Hermes item 5).
2. This task has no unit test: the script is itself the test, and it needs the network. Run the Verify command first. It must fail (no script).
3. Write `scripts/check-engine-install.sh` and `chmod +x` it:

```bash
#!/usr/bin/env bash
# Prove both installs of the engine from this repository, in scratch homes. It leaves ~/.muster, the real
# Hermes home's plugins and settings, and every file under engine/ as they were, and checks that it did.
# Usage: scripts/check-engine-install.sh [<40-character commit SHA that is pushed to origin>]
#   With a SHA, Hermes installs that commit (a branch before its merge). With none, it installs main.
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "check-engine-install: $*" >&2; exit 1; }
for tool in uv hermes jq; do command -v "$tool" >/dev/null || die "$tool not found"; done
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
export MUSTER_HOME="$t/muster"   # nothing below may read ~/.muster
real="${HERMES_HOME:-$HOME/.hermes}"
snap() { { ls -A "$real/plugins" || true; cat "$real/plugins/.install-metadata.json" "$real/config.yaml" || true; } 2>/dev/null | cksum; }
before=$(snap)

# 1. Standalone: an editable install, so muster reads engine/prompts through this checkout.
UV_TOOL_DIR="$t/tools" UV_TOOL_BIN_DIR="$t/bin" uv tool install -q --editable engine
"$t/bin/muster" launch --help >/dev/null
py=$(echo "$t"/tools/*/bin/python)
[ "$("$py" -c 'from muster import config; print(config.PROMPTS)')" = "$(pwd -P)/engine/prompts" ] \
  || die "standalone muster does not read prompts from engine/prompts"

# 2. Hermes: the subfolder installs as the plugin "muster", and only engine/ is copied.
export HERMES_HOME="$t/hermes"; mkdir -p "$HERMES_HOME"
hermes plugins install "jasonrr/forge#engine" ${1:+--ref "$1"} --no-enable </dev/null
p="$HERMES_HOME/plugins/muster"
[ -d "$p" ] || die "the plugin folder is not named muster: $(ls "$HERMES_HOME/plugins")"
[ ! -e "$p/skills" ] && [ ! -e "$p/engine" ] || die "more than engine/ was installed"
if [ -n "${1:-}" ]; then  # the installed tree is that commit's engine/, file for file
  git ls-tree -r --name-only "$1" -- engine | sed 's#^engine/##' | while read -r f; do
    git show "$1:engine/$f" | cmp -s - "$p/$f" || die "$p/$f differs from $1:engine/$f"
  done
fi
for f in plugin.yaml __init__.py muster/cli.py prompts/role-coder.md scripts/muster-flush.sh; do
  [ -f "$p/$f" ] || die "$p/$f missing"
done
src=$(jq -r .muster.source "$HERMES_HOME/plugins/.install-metadata.json")
[ "$src" = "https://github.com/jasonrr/forge.git#engine" ] || die "unexpected source in .install-metadata.json: $src"
[ "$(snap)" = "$before" ] || die "the real Hermes home $real changed during the proof"
[ -z "$(git status --porcelain -- engine)" ] || die "the proof left files under engine/: $(git status --porcelain -- engine)"
echo "check-engine-install: ok (standalone and Hermes)"
```

4. Push the branch, then run the Verify command. If Hermes's security scan stops the install or asks a question, stop and report what it printed. Do not add `--force`. The editable install leaves `engine/hermes_muster.egg-info/`, which `engine/.gitignore` ignores. That the plugin loads from this layout is not checked here (enabling needs dependency consent and Hermes's package store). It is covered by the suite: `engine/tests/test_cli.py:102-125` loads `engine/__init__.py` as a plugin package and checks what it registers. Step 3's file-for-file check ties the installed tree to that tested tree.

**Verify:** `[ "$(git rev-parse HEAD)" = "$(git rev-parse '@{u}')" ] && bash scripts/check-engine-install.sh "$(git rev-parse HEAD)"`

## Task 4
**Agent rules and README: the three layers, the two suites, where engine rules live**

**Exists because:** `AGENTS.md:3` says forge is skills, a hook, extensions and mods with "No binary, no build step, no store", and lists tests that no longer cover a third of the repository. An agent that reads it will edit `engine/` (which breaks the next sync), run pytest from the root (two tests fail), or squash a sync pull request (history lost).

**Model:** haiku

**Files:** changed `AGENTS.md`, changed `README.md`. Root files only. `engine/AGENTS.md` and `engine/README.md` are not touched.

**Interfaces:** consumes the script names from tasks 1 to 3. p1b task 5 removes the "edit nothing under `engine/`" bullet and the sync lines this task adds.

**Steps:**

1. Failing check first: run the Verify command. It must fail.
2. `AGENTS.md`: after line 3 (the paragraph that starts `Forge is skills, one hook`) add a blank line and this paragraph:

```text
`engine/` is muster, the Python engine: runs, a ledger, decisions, terminal hosts, sandboxed roles, a pipeline and cleanup. It was imported from `jasonrr/hermes-muster` with its history (`git subtree`). It is a whole Hermes plugin (`engine/plugin.yaml`, installed with `hermes plugins install jasonrr/forge#engine`) and a standalone command (`uv tool install --editable engine`). Three layers: surfaces (the Herdr mods, skills in any harness), the engine (`engine/`), and the loop rules (`skills/`). The forge side and the engine never import each other, and the forge side works with no engine installed.
```

3. `AGENTS.md`: after the bullet that starts `- Test:` (line 7) add these two bullets:

```text
- Engine rules are `engine/AGENTS.md` and apply to every change under `engine/`. Engine suite: `bash scripts/test-engine.sh [pytest arguments]`. It runs pytest inside `engine/` (two tests read paths relative to that folder), with the first of `HERMES_PYTHON`, Hermes's `.venv` and Hermes's `venv` that has pytest, and exits 1 when none has. Never run pytest from the repository root. Script tests: `bash scripts/test-engine.test.sh`, `bash scripts/sync-engine.test.sh`. Install proof in scratch homes: `bash scripts/check-engine-install.sh [<pushed commit SHA>]`.
- Until `jasonrr/hermes-muster` is archived, edit nothing under `engine/`: change it there, then run `scripts/sync-engine.sh` on a branch. Merge that pull request with `gh pr merge --merge`, never squash or rebase: either one drops the engine's history. Every other pull request is merged as before.
```

4. `AGENTS.md`, the Shipping paragraph (line 18): replace `runs the tests; bumps` with `runs the tests, and the engine's Python suite when a Python with pytest is found (otherwise it prints that it skipped it); bumps`.
5. `README.md`: before the last line (`MIT.`, line 61) add this section and a blank line:

```text
## Engine (muster)

`engine/` holds muster, the Python engine that runs the same loop under supervision: runs, a ledger, decisions in Telegram or Slack, sandboxed roles and cleanup. Forge works without it. Nothing in the skills, the hook or the Herdr mods needs Python.

Install it standalone from a checkout of this repository:

    uv tool install --editable engine

Or as a Hermes plugin. Hermes installs the `engine` folder as the plugin `muster`:

    hermes plugins install jasonrr/forge#engine

Then follow [engine/README.md](engine/README.md).
```

**Verify:** `grep -q 'engine/AGENTS.md' AGENTS.md && grep -q 'scripts/test-engine.sh' AGENTS.md && grep -q 'gh pr merge --merge' AGENTS.md && grep -q "engine's Python suite" AGENTS.md && grep -q '^## Engine (muster)$' README.md && grep -q 'hermes plugins install jasonrr/forge#engine' README.md && git diff --quiet 'HEAD^{/Import jasonrr.hermes-muster as engine}' HEAD -- engine`

## No-muster check

This phase changes no file that a forge install loads. Three checks, all run on the branch:

1. No shipped forge surface changed, and nothing under `engine/` changed since the import: `git diff --quiet origin/main...HEAD -- skills hooks pi herdr show openmausbot prompts .claude-plugin .codex-plugin .agents package.json && git diff --quiet 'HEAD^{/Import jasonrr.hermes-muster as engine}' HEAD -- engine` exits 0.
2. With no Python at all, the release script's new step skips and forge's own tests pass: `HOME="$(mktemp -d)" HERMES_PYTHON=/nonexistent bash scripts/test-engine.sh --skip-ok` prints `skipping the engine suite` and exits 0 (the empty `HOME` hides Hermes's own interpreters, and task 2's test asserts this), then `bash hooks/session-start.test.sh && node --test show/*.test.mjs && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && node --test herdr/mods/forge/model.test.js`.
3. Nothing under `engine/` can be discovered by a harness: `git ls-files engine | grep -Ei '(^|/)(SKILL\.md|hooks\.json|\.mcp\.json|package\.json)$'` prints nothing.

## Live run

On the machine that has muster's interpreter and a terminal host muster supports. Nothing here reads or writes `~/.muster`, the real Hermes home's plugins and settings, or the installed `muster`. Step 3 makes a real private GitHub repository, which step 9 deletes.

1. `bash scripts/check-engine-install.sh "$(git rev-parse HEAD)"` prints `ok (standalone and Hermes)`.
2. Scratch standalone install: `export T="$(mktemp -d)" && export MUSTER_HOME="$T/muster" UV_TOOL_DIR="$T/tools" UV_TOOL_BIN_DIR="$T/bin" PATH="$T/bin:$PATH" && uv tool install --editable engine && [ "$(command -v muster)" = "$T/bin/muster" ]`. The `PATH` line matters: panes call the `muster` that `shutil.which` finds (`engine/muster/config.py:86-87`).
3. Throwaway repository: `gh repo create "$(gh api user --jq .login)/forge-p1-live" --private --clone --add-readme` inside `$T`.
4. `mkdir -p "$MUSTER_HOME"` and write `$MUSTER_HOME/config.toml` with the keys `engine/docs/setup.md:288-293` shows: `repos = ["<login>/forge-p1-live=<T>/forge-p1-live"]`, `approver_login = "<login>"`, `approver_id = <gh api user --jq .id>`, `host = "<the host this machine uses: herdr, orca or herdr-core>"`, `worktrees = "<T>/worktrees"`.
5. Write `$T/brief.md`: `Add a file hello.txt holding the word hello. State the approach yourself; no design is needed.` Then `muster launch --cwd "$T/forge-p1-live" --branch chore/p1-live --title "P1 live run" --brief "$T/brief.md"`.
6. Run `muster flush` once a minute by hand, answer what `muster decisions list` shows, and stop when the throwaway repository has an open pull request from `chore/p1-live`.
7. Proof that the run used the new location: `grep -rl "$T/bin/muster" "$MUSTER_HOME/data/runs"` prints at least one file, and the brief under `$MUSTER_HOME/data/runs/*/brief.md` contains the first line of `engine/prompts/builder-workflow.md`.
8. After the merge and `scripts/publish.sh` (`patch`, the roadmap's level for phase 1, with `HERMES_PYTHON` exported so the release does not skip the engine suite): `ls ~/.claude/plugins/cache/forge/forge/<new version>/skills` equals `ls skills`, and `omp plugin list --json` still shows `forge@forge` with the same skills as before (this settles the omp `[UNVERIFIED]` above).
9. Record date, machine, commit and result as a Deviations bullet in the design. Then the human deletes the throwaway repository and `$T`.

## Not in this phase

- **The last sync, one set of records (decisions, learnings, lenses, `docs/muster/`), the one version (the engine's two version fields in `publish.sh`), the cutover (the old repository's README pointer and its archive, the reinstalls on mbp-dev) and the agent-kinds files:** `docs/plans/2026-11-29-forge-muster-merge-p1b-cutover.md`, branch `chore/muster-cutover`. Each edits or moves files under `engine/`, or needs the old repository to be final.
- **Editing anything under `engine/`:** forbidden until p1b task 1 has run the sync for the last time.
- **Excluding `engine/` from the Claude Code, Codex, pi or omp installs:** cut. Nothing loads it and it adds 3.3 MB. Revisit if an install measurably slows.
- **A wrapper script for the two install commands:** cut. Each is one existing command (`uv tool install --editable engine`, `hermes plugins install jasonrr/forge#engine`). Only the proof needed a script.
- **Searching further for a Python (`python3` on PATH, a uv-made environment):** cut. The script tries `HERMES_PYTHON` and Hermes's two interpreters, then prints a skip or fails. `HERMES_PYTHON` covers every other machine.
- **Rewriting muster's 40 commits that carry a `Claude-Session:` trailer:** not done, see task 1. A human decision.
- **Sweeping `engine/docs/plans/`:** p1b decides it (they stay as the engine's archive).
- **Continuous integration for either suite:** neither repository has one. Not part of the merge.
- **`muster status --json`, `muster plan check`, fixtures:** phase 2. **Skills reading engine standards, `MUSTER_PANE`:** phase 3. **Home:** phase 4.

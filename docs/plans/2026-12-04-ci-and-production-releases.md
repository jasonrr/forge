# CI, and releases through a production branch

**Goal:** GitHub tests every pull request and main, and a release moves the production branch to a tested commit of main in about a minute.

**Design:** `docs/decisions/2026-12-04-ci-and-production-releases.md`

**Branch:** `feat/ci-and-production-releases`

**Verify the whole feature:** `bash scripts/publish.test.sh && node --test show/*.test.mjs && bash scripts/test-engine.sh tests/test_cards.py tests/test_slack.py tests/test_role_runs.py tests/test_pipeline_branch.py`, then the pull request's own CI run is green.

Followed: `scripts/test-engine.test.sh` (stub programs on PATH), `docs/decisions/2026-11-29-forge-muster-merge.md` (Release, Live), `docs/learnings.md` on `HERMES_AGENT_DIR` and on the Codex install cache.

## Task 1
**The engine suite passes on Linux and in parallel**

**Exists because:** CI runs on Linux, where 8 tests fail today.

**Model:** haiku

**Files:** `engine/muster/progress.py`, `engine/tests/test_pipeline_branch.py`, `engine/tests/test_role_runs.py`, `engine/tests/test_slack.py`, `engine/tests/test_progress.py`, `engine/pyproject.toml`. Takes and gives no interface.

1. In `engine/tests/test_progress.py` add this test. It fails today, because the file's time comes from the file system's coarser clock. `conftest.py`'s automatic `sandbox` fixture already gives each test its own home:

```python
def test_two_observations_in_one_instant_keep_their_order(monkeypatch):
    progress.touch("t_tie", "launched", "{}")
    for n, kind in ((1_000_000_001_000, "review"), (1_000_000_002_000, "revision")):
        monkeypatch.setattr(progress.time, "time_ns", lambda n=n: n)
        progress.touch("t_tie", kind)
    times = progress.mtimes("t_tie")
    assert times["review"] < times["revision"] < 1001  # the two times above, about 1000 s after 1970
```

2. Apply this patch as it is (`git apply`):

```diff
diff --git a/engine/muster/progress.py b/engine/muster/progress.py
index c4d1a61..f4e7c81 100644
--- a/engine/muster/progress.py
+++ b/engine/muster/progress.py
@@ -23,6 +23,7 @@ final, posting, lost, retry_at}. Only hooks and completions write activity, so a
 import collections
 import contextlib
 import json
+import os
 import re
 import time
 
@@ -66,6 +67,8 @@ def touch(ledger, kind, text=None):
             file.touch()
         else:
             file.write_text(text)
+        now = time.time_ns()
+        os.utime(file, ns=(now, now))
     except OSError as caught:
         with contextlib.suppress(OSError):  # an unwritable log must not fail a launch or a completion either
             core.log("progress", f"{ledger}: {kind}: {caught}")
diff --git a/engine/tests/test_pipeline_branch.py b/engine/tests/test_pipeline_branch.py
index 588a186..a3feb98 100644
--- a/engine/tests/test_pipeline_branch.py
+++ b/engine/tests/test_pipeline_branch.py
@@ -801,8 +801,8 @@ def test_changed_since_lists_a_submodule_pointer(tmp_path, monkeypatch):
     run = {"worktree": str(tree), "tree_git_dir": str(tree / ".git")}
 
     def git(*args):
-        return core.run([*publish.git_of(run), "-c", "user.name=t", "-c", "user.email=t@t", *args],
-                        env=publish.repo_only_env()).strip()
+        return core.run(["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@t", *args],  # not git_of: git 2.39
+                        env=publish.repo_only_env()).strip()  # commits nothing when submodules are ignored
 
     core.run(["git", "init", "-q", str(tree)], env=publish.repo_only_env())
     git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},vendor/lib")
diff --git a/engine/tests/test_role_runs.py b/engine/tests/test_role_runs.py
index d1c94d3..3ef3585 100644
--- a/engine/tests/test_role_runs.py
+++ b/engine/tests/test_role_runs.py
@@ -577,7 +577,7 @@ def hc_clone(board, clone, monkeypatch, tmp_path):
             return world.handle(argv)
         return base_run(argv)
     monkeypatch.setattr(core, "run", fake_run)
-    monkeypatch.setattr(pi, "open", lambda file, *args, **kwargs: io.BytesIO(b"\xcf\xfa") if str(file) == "/bin/omp"
+    monkeypatch.setattr(pi, "open", lambda file, *args, **kwargs: io.BytesIO(b"\xcf\xfa") if str(file) == os.path.realpath("/bin/omp")
                         else open(file, *args, **kwargs), raising=False)
     monkeypatch.setattr(herdr_core, "sleep", lambda s: None)
     monkeypatch.setitem(config.settings, "host", "herdr-core")
diff --git a/engine/tests/test_slack.py b/engine/tests/test_slack.py
index 7770c7d..2898fb0 100644
--- a/engine/tests/test_slack.py
+++ b/engine/tests/test_slack.py
@@ -213,8 +213,8 @@ def answer_tap(channel, body, action):
     async def go():
         ack = fs.Ack(channel.order)
         await slack.on_action(ack, body, action)
-        for task in [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]:
-            await task
+        while tasks := asyncio.all_tasks() - {asyncio.current_task()}:  # a task may start another
+            await asyncio.gather(*tasks)
         return ack
 
     return asyncio.run(go())
```

3. In `engine/pyproject.toml` make the dev group `dev = ["pytest>=8", "pytest-xdist>=3"]`. `engine/uv.lock` is ignored by git: commit no lock file.

**Verify:** `bash scripts/test-engine.sh tests/test_progress.py tests/test_cards.py tests/test_slack.py tests/test_role_runs.py tests/test_pipeline_branch.py`

## Task 2
**The show watcher knows a newer copy of itself without a version number**

**Exists because:** `show/show.mjs` replaces a running watcher only when `package.json`'s version is higher, and that version stops changing. An old watcher would run for ever.

**Model:** sonnet

**Files:** `show/show.mjs`, `show/show.test.mjs`. Takes and gives no interface.

1. In `show/show.test.mjs` (line 12) make `VERSION` the value the code will use: `String(Math.floor(statSync(SHOW).mtimeMs / 1000))`, with `SHOW` defined above it. The existing tests of `watch --ensure` then fail.
2. In `show/show.mjs` (line 275) make `VERSION` `String(Math.floor(statSync(new URL(import.meta.url)).mtimeMs / 1000))`, with `'0.0.0'` when the file cannot be read, as today. `newer()` stays as it is: it compares numbers part by part, so any such value is newer than a running watcher's old `0.21.3`. Add one comment line: an install is a fresh checkout, so its files are newer than the last install's.
3. The comment at line 441 says "only when this copy's forge is newer": make it "only when this copy's file is newer". A development checkout's fresh file also counts as newer: accepted.

**Verify:** `node --test show/show.test.mjs`

## Task 3
**CI on GitHub, and the check that a released commit passed it**

**Exists because:** nothing tests a pull request today, and a release may only skip the tests when something else ran them.

**Model:** sonnet

**Files:** `.github/workflows/ci.yml`, `.github/workflows/release.yml`, `scripts/ci-passed.sh`, `scripts/ci-passed.test.sh`. Gives task 4 `scripts/ci-passed.sh <full SHA>`: exit 0 when CI passed on that commit.

1. Write `scripts/ci-passed.test.sh` first, in the style of `scripts/test-engine.test.sh`: a `mktemp -d` folder with a stub `gh` and a stub `sleep` that does nothing, both first on PATH, and the real `ci-passed.sh` run by its path. The stub `gh` prints line 1 of `$t/runs` and deletes that line unless it is the last (write lines with `printf`: one ends in a space). With the line `fail` it exits 1. Cases: `completed success` exits 0; `completed failure` exits 1 and names `failure`; `null null`, then `in_progress `, then `completed success` exits 0; only `null null` exits 1; `fail`, then `completed success` exits 0. It ends with `echo "ci-passed.test: ok"`.
2. `scripts/ci-passed.sh`:

```bash
#!/usr/bin/env bash
# Exits 0 when CI (.github/workflows/ci.yml) passed on a commit of main. Waits up to 20 minutes for a run that has not ended.
# Usage: scripts/ci-passed.sh <full commit SHA>   (publish.sh and .github/workflows/release.yml run it)
set -euo pipefail
for _ in $(seq 120); do
  run=$(gh run list --workflow ci.yml --branch main --commit "$1" --limit 1 --json status,conclusion --jq '.[0] | "\(.status) \(.conclusion)"') || run= # GitHub did not answer: try again
  case "$run" in
    "completed success") exit 0 ;;
    completed*) echo "ci-passed: CI on ${1:0:12} ended with: ${run#completed }" >&2; exit 1 ;;
  esac
  sleep 10
done
echo "ci-passed: no finished CI run for ${1:0:12} after 20 minutes" >&2
exit 1
```

3. `.github/workflows/ci.yml`:

```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
concurrency: # a new push to a pull request stops its old run; each commit of main keeps its own
  group: ci-${{ github.event.pull_request.number || github.sha }}
  cancel-in-progress: true
jobs:
  forge:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-node@v5
        with:
          node-version: 24
      - run: |
          git config --global user.name ci
          git config --global user.email ci@example.invalid
          git config --global init.defaultBranch main
      - run: bash hooks/session-start.test.sh
      - run: bash hooks/standards.test.sh
      - run: bash hooks/multiplexers.test.sh
      - run: node --test show/*.test.mjs
      - run: node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js
      - run: node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs
      - run: node --experimental-strip-types --no-warnings --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))'
      - run: bash scripts/test-engine.test.sh
      - run: bash scripts/ci-passed.test.sh
      - run: bash scripts/publish.test.sh
  engine:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    env:
      HERMES_COMMIT: 18ea42187cb1edc6676a11688065743111b26e38 # the Hermes muster is tested with; its tests import Hermes's own modules
    steps:
      - uses: actions/checkout@v5
      - run: |
          git config --global user.name ci
          git config --global user.email ci@example.invalid
          git config --global init.defaultBranch main
          git init -q "$RUNNER_TEMP/hermes"
          git -C "$RUNNER_TEMP/hermes" fetch -q --depth 1 https://github.com/NousResearch/hermes-agent.git "$HERMES_COMMIT"
          git -C "$RUNNER_TEMP/hermes" checkout -q FETCH_HEAD
          pipx install uv
      - working-directory: engine
        run: |
          uv sync -q
          HERMES_AGENT_DIR="$RUNNER_TEMP/hermes" uv run --no-sync pytest -q -n auto -o tmp_path_retention_policy=failed
```

4. `.github/workflows/release.yml`:

```yaml
name: release
on:
  push:
    branches: [production]
permissions:
  contents: read
  actions: read
jobs:
  ci-passed: # installs read the production branch itself, so there is nothing to deploy: this says the released commit was tested
    runs-on: ubuntu-latest
    timeout-minutes: 25
    steps:
      - uses: actions/checkout@v5
      - run: bash scripts/ci-passed.sh "$GITHUB_SHA"
        env:
          GH_TOKEN: ${{ github.token }}
```

**Verify:** `bash scripts/ci-passed.test.sh`

## Task 4
**"Ship it" moves production, and installs follow it**

**Exists because:** `scripts/publish.sh` runs 10 minutes of tests that CI now runs, and installs follow `main`.

**Model:** sonnet

**Files:** `scripts/publish.sh`, `scripts/publish.test.sh`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`. Takes `scripts/ci-passed.sh <full SHA>` from task 3.

1. Rewrite `scripts/publish.test.sh` first. In a `mktemp -d` folder make a bare `origin.git` and a clone with one commit on `main`, pushed to `main` and `production`. The clone holds a copy of `scripts/publish.sh`, a stub `scripts/ci-passed.sh` that runs `exit "${CI_EXIT:-0}"` (not `$CI`, which GitHub sets to `true`), a stub `scripts/test-engine.sh` that runs `echo "$KANBAN_LIVE $*" > "$REC"`, and the files `engine/muster/ledger.py`, `engine/muster/core.py` and `README`. Stub `claude`, `codex`, `omp` and `herdr-app` (exit 0, print nothing) first on PATH. Set the git identity with `GIT_AUTHOR_*` and `GIT_COMMITTER_*`. Cases:
   - a new commit to `README`, pushed to `main`: `production` in `origin.git` becomes that commit, and the stub test-engine did not run;
   - a new commit to `engine/muster/core.py`: it ran with `KANBAN_LIVE=1` and `--skip-ok tests/test_kanban_contract.py`;
   - `CI_EXIT=1`: exit 1, `production` unchanged;
   - an unpushed commit: exit 1, `production` unchanged;
   - a commit on `production` that `main` does not have (`git commit-tree HEAD^{tree} -p HEAD`, pushed with `git push origin <it>:refs/heads/production`): exit 1, `production` unchanged;
   - any argument: exit 1.
   Also assert `jq -e 'has("version") | not' .claude-plugin/plugin.json` and that `marketplace.json`'s forge source is `jasonrr/forge` at `production`.
2. Replace everything in `scripts/publish.sh` above the line `if command -v claude >/dev/null; then` with this, and keep the three install blocks below it as they are, except that the Claude block's two fallbacks stay word for word:

```bash
#!/usr/bin/env bash
# Release forge: move the production branch to main's newest commit, then refresh the local Claude Code, Codex and omp installs.
# CI tested that commit (.github/workflows/ci.yml). Only what CI cannot run runs here: the mod check, and the live Hermes cases.
# Usage: scripts/publish.sh
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "publish: $*" >&2; exit 1; }

[ $# = 0 ] || die "it takes no arguments: a release is a commit, not a version number"
[ "$(git branch --show-current)" = main ] || die "not on main"
[ -z "$(git status --porcelain)" ] || die "working tree not clean"
git fetch -q origin main production
sha=$(git rev-parse HEAD)
[ "$sha" = "$(git rev-parse origin/main)" ] || die "main is not at origin/main; pull or push first"
git merge-base --is-ancestor origin/production "$sha" || die "production has commits main does not"

bash scripts/ci-passed.sh "$sha"
if command -v herdr-app >/dev/null; then herdr-app check herdr/mods/forge; herdr-app check herdr/mods/forge-show; else echo "publish: no herdr-app here; skipping the mod check"; fi
# About 5 minutes, so only when the code that talks to Hermes changed since the last release (engine/AGENTS.md).
git diff --quiet origin/production "$sha" -- engine/muster/ledger.py engine/muster/core.py engine/tests/test_kanban_contract.py \
  || KANBAN_LIVE=1 bash scripts/test-engine.sh --skip-ok tests/test_kanban_contract.py

git push -q origin "$sha:refs/heads/production" # never forced: GitHub refuses a move that is not a fast-forward
echo "publish: production is at ${sha:0:12}"

```

3. Remove `version` from `.claude-plugin/plugin.json`. In `.claude-plugin/marketplace.json` make the plugin's source `{ "source": "github", "repo": "jasonrr/forge", "ref": "production" }`. Leave the version in `.codex-plugin/plugin.json`, `package.json`, `engine/plugin.yaml` and `engine/pyproject.toml`.

**Verify:** `bash scripts/publish.test.sh`

## Task 5
**The docs say how forge is tested and released**

**Exists because:** "ship it" is an instruction in `AGENTS.md`, and it describes the old script.

**Model:** sonnet

**Files:** `AGENTS.md`, `engine/AGENTS.md`, `engine/tests/test_kanban_contract.py` (its docstring only), `README.md`, `docs/learnings.md`, `docs/review-lenses.md`. Takes the behaviour of tasks 3 and 4.

1. `AGENTS.md`, **Shipping**: what `scripts/publish.sh` does now; that only this script and Home's Release now move `production`, and only forward to a commit of `main`; that Claude Code's version is the commit id and the numbers left in the other manifests do not change; that "ship it" means merge the pull request, `git checkout main && git pull --ff-only`, then `scripts/publish.sh` with no argument; keep "If the script stops, report its message; don't work around its checks." Drop the authorization for a version-bump commit and tag, and say the user has authorized moving `production` this way. In the bullet list above it: the **Release** bullet says an unbumped change never reaches an installed copy; it is now a change that is not on `production`. The **Engine rules** bullet says `publish.sh` still runs the engine suite; it is now CI. Name the two workflows and the pinned Hermes commit once.
2. `engine/AGENTS.md` line 19 and the docstring of `engine/tests/test_kanban_contract.py`: `publish.sh` sets `KANBAN_LIVE=1` only when `ledger.py`, `core.py` or that test changed since the last release.
3. `README.md`, **Install** (line 27): Codex becomes `codex plugin marketplace add jasonrr/forge@production`. Add one line: Claude Code and omp follow the `production` branch by themselves. An older Codex install needs `codex plugin marketplace remove forge` and the two commands once. Leave pi as it is.
4. `docs/review-lenses.md`, the invariants lens: replace "a release bumps .claude-plugin/plugin.json, .codex-plugin/plugin.json, package.json, engine/plugin.yaml and engine/pyproject.toml together" with "a release only fast-forwards `production` to a commit of `main` that passed CI, and .claude-plugin/plugin.json has no version".
5. `docs/learnings.md`, at the end, under a new heading `## ci-and-production-releases (2026-12-04)`: a file's time comes from a coarse clock on Linux, so two writes in one instant tie → set the time from `time.time_ns()` when order matters; a test that awaits `asyncio.all_tasks()` once misses a task that a task starts → loop until none is left; a next version committed after each release gives two merged changes one number → let Claude Code use the commit id.

**Verify:** `grep -q 'jasonrr/forge@production' README.md && ! grep -q 'patch|minor|major' AGENTS.md && bash hooks/standards.test.sh`

## Before the merge

The session that merges does these, not an implementer:

1. The pull request's own CI run is green.
2. `git push origin 'v0.21.3^{commit}:refs/heads/production'`, before the merge: `marketplace.json` on `main` names that branch.
3. After the merge and green CI on `main`: `scripts/publish.sh`. The installed plugin's version becomes the commit id.
4. Add to `~/.muster/config.toml`, keeping its comments: `deploy_branch = ["jasonrr/forge=production"]`, and a `live_check` for the same repo that runs `claude plugin marketplace update forge && claude plugin update forge@forge` and passes when the installed version is the first 12 characters of `$LIVE_SHA`. The release rule stays `ask-me`. Release now does not wait for CI on `main` first: `release.yml` does, and muster reports the release as not live when it fails. Accepted.

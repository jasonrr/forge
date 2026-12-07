# Plan: ruff in CI for the engine

Goal: `ruff check muster tests` passes in `engine/` with a rule set written in `engine/pyproject.toml`, and CI fails a pull
request that adds a lint error (issue #394).

**Design:** `docs/decisions/2026-12-07-engine-ruff-in-ci.md`

Branch: `feat/p3-add-ruff-to-ci-for-the-engine-and-cle`

Whole-feature verify: `(cd engine && uv run ruff check muster tests) && bash scripts/test-engine.sh -q -n auto`

Followed: the `engine` job of `.github/workflows/ci.yml` (steps run with `working-directory: engine` after
`uv sync -q`, tools called as `uv run --no-sync`); the engine-suite bullet of `AGENTS.md` (line 12);
`docs/decisions/2026-12-04-ci-and-production-releases.md`. `docs/learnings.md` line 139: `engine/uv.lock` is
gitignored (`.gitignore` line 16) and must stay untracked, so the exact version pin in `pyproject.toml` is the pin.

Every change here is behaviour-free. No test is added: ruff itself is the check, and the engine suite proves nothing
changed.

## Task 1
**Ruff settings and the pinned ruff in `engine/pyproject.toml`**

- **Exists because:** with no settings, `ruff check` uses the installed version's default rules (about 409 in 0.17.6),
  so the result changes with the ruff version and CI cannot hold a line.
- **Model:** haiku
- **Files:** `engine/pyproject.toml` only. Gives Task 2 and Task 3 the rule set and `uv run ruff`.
- **Steps:**
  1. In `[dependency-groups]`, change `dev = ["pytest>=8", "pytest-xdist>=3"]` to
     `dev = ["pytest>=8", "pytest-xdist>=3", "ruff==0.17.6"]`.
  2. Append at the end of the file:
     ```toml

     [tool.ruff]
     line-length = 120

     [tool.ruff.lint]
     # ruff's classic default set (real errors) plus import order; long lines (E501) are not checked
     # (docs/decisions/2026-12-07-engine-ruff-in-ci.md)
     select = ["E4", "E7", "E9", "F", "I"]

     [tool.ruff.lint.per-file-ignores]
     # a test module imports a pytest fixture from another test module and a test takes it as a parameter
     "tests/**" = ["F811"]
     ```
  3. Run `cd engine && uv sync -q` (it downloads ruff, so it needs the network; if it fails, stop and report the
     error). Do not add `engine/uv.lock` to git.
- **Verify:** `cd engine && uv run --no-sync ruff --version | grep -qx 'ruff 0.17.6' && uv run --no-sync ruff check --show-settings muster/core.py | grep -q 'line_length = 120'`

## Task 2
**Clean up every error the new rule set reports, with no change in behaviour**

- **Exists because:** CI (Task 3) fails while any error is left.
- **Model:** sonnet
- **Files:** files under `engine/muster` and `engine/tests` that ruff names. Takes the rule set from Task 1.
- **Steps:**
  1. First, in `engine/tests/test_state_walk.py`, replace the line
     `from tests.test_pipeline_bug import asked as root_asked, bug  # noqa: F401 - bug is a fixture` with these two lines:
     ```python
     from tests.test_pipeline_bug import asked as root_asked
     from tests.test_pipeline_bug import bug  # noqa: F401 - fixture
     ```
     Without this, the fix below splits the line, the `noqa` stays on `root_asked`, and the fixture import `bug` is
     deleted: `test_asking_to_dismissed` and `test_dismissed_to_gone` then fail with `fixture 'bug' not found`.
     Then run `cd engine && uv run --no-sync ruff check --fix muster tests`. This fixes import order (I001), unused imports
     (F401) and f-strings with no placeholder (F541). The imported names it removes must be exactly these, none of
     them a fixture: `sys` in `muster/bridge.py`, `roles` in `muster/cli.py`, `config` in `tests/test_claude.py`,
     `requests` and `run` in `tests/test_orchestrator_root.py` (plain helpers, not fixtures), `adhoc` in
     `tests/test_pipeline_questions.py` (still imported there as `muster.adhoc`). Read `git diff` to check. Do not use `--unsafe-fixes`.
  2. `uv run --no-sync ruff check muster tests` lists what is left. Expected, as of this plan (line numbers can move
     after step 1):
     - `muster/pipeline.py:245` E741 variable `l`: rename it to a clear name (for example `line`) at each use in
       that scope.
     - `tests/test_cleanup.py:155` E741 variable `l`: the same.
     - `tests/test_cleanup.py:647` F841 `main` assigned and never used: `real_checkouts(world)` builds the checkouts the test needs, so
       keep the call and drop only `main = ` (the line becomes `    real_checkouts(world)`).
     - `tests/test_orchestrator_answer.py:274` F402 loop variable `text` shadows the import `text` from line 13:
       rename the loop variable and its uses inside the loop.
     Fix anything else it lists the same way: smallest edit, no behaviour change. Add no `noqa` and no new ignore, except as step 1 and step 3 say.
  3. If step 1 removed an import that is kept for its side effect, or moved an import whose order matters (a module that must be imported after a `sys.path` or
     environment change), the suite in step 4 fails; then put that import back and add `# noqa: F401` (removed) or `# noqa: I001` (moved,
     on the first line of that import block), with a comment saying why.
  4. From the worktree root: `bash scripts/test-engine.sh -q -n auto` must pass, with the same skips and xfails as
     before. If a test fails in a file the cleanup did not touch (one review saw two `tests/test_slack.py` tests fail
     once under `-n auto`), run that file alone with `bash scripts/test-engine.sh -q tests/<file>` before you blame the
     cleanup.
- **Verify:** `(cd engine && uv run --no-sync ruff check muster tests) && bash scripts/test-engine.sh -q tests/test_state_walk.py tests/test_cleanup.py tests/test_orchestrator_answer.py`

## Task 3
**Lint step in CI, and the lint command in `AGENTS.md`**

- **Exists because:** without the CI step a new lint error merges unseen; without the line in `AGENTS.md` an agent
  does not know to run it before pushing.
- **Model:** haiku
- **Files:** `.github/workflows/ci.yml`, `AGENTS.md`.
- **Steps:**
  1. In `.github/workflows/ci.yml`, job `engine`, the last step runs `uv sync -q` then pytest with
     `working-directory: engine`. Insert, between `uv sync -q` and the `HERMES_AGENT_DIR=...` pytest line of that same
     `run: |` block, the line `uv run --no-sync ruff check muster tests` (same indentation). A lint error then stops
     the job before the tests.
  2. In `AGENTS.md`, in the bullet that starts ``- Engine rules are `engine/AGENTS.md` ``, right after the sentence
     ``Engine suite: `bash scripts/test-engine.sh [pytest arguments]`.`` and before `It runs pytest inside`, insert this
     sentence (one space before it):
     ```
     Engine lint: `cd engine && uv run ruff check muster tests` (rules in `engine/pyproject.toml`; CI runs it).
     ```
  3. Run `bash hooks/glossary.test.sh AGENTS.md`; it must pass.
- **Verify:** `grep -q 'uv run --no-sync ruff check muster tests' .github/workflows/ci.yml && grep -q 'Engine lint: .cd engine && uv run ruff check muster tests. (rules in' AGENTS.md && bash hooks/glossary.test.sh AGENTS.md`

## After the merge (not a task)

Design item 7, blame. The pull request is squash-merged, so its commit on `main` exists only after the merge. Once
it is merged, open a second small pull request from a new branch off `origin/main` that:

1. Adds `.git-blame-ignore-revs` at the repository root:
   ```
   # Lint cleanup, no behaviour change (#394): ruff in CI for the engine
   <full 40-character SHA of the squash commit on main>
   ```
2. Adds to `AGENTS.md`, after the `Engine lint:` sentence, this sentence:
   ```
   Lint-only commits are listed in `.git-blame-ignore-revs`; GitHub's blame skips them, and `git config blame.ignoreRevsFile .git-blame-ignore-revs` (once per clone) makes `git blame` skip them too.
   ```

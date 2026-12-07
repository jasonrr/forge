# Ruff in CI for the engine

Issue #394. Followed: `docs/decisions/2026-12-04-ci-and-production-releases.md` (CI layout), `engine/AGENTS.md`.

## Problem

No linter runs in CI. `engine/pyproject.toml` has no ruff settings, so `ruff check` uses whatever rules the installed
ruff version turns on by default. Ruff 0.17.6 turns on about 409 rules and reports 950 errors in `engine/muster` and
`engine/tests`. The count changes with the ruff version, so a number in an issue is not a rule set.

The issue says to keep "the 120-character line limit of `engine/AGENTS.md`". That file states no such limit. The
code is written to about 120 characters, but 541 lines are longer.

## Chosen approach

1. **Rule set, written down in `engine/pyproject.toml`.** `[tool.ruff] line-length = 120` and
   `[tool.ruff.lint] select = ["E4", "E7", "E9", "F", "I"]`: ruff's classic default set (real errors: undefined
   names, unused imports, syntax) plus import order. This choice was made without asking. With it, today's errors are
   443 F811, 45 I001, 6 F401, 2 F541, 2 E741, 1 F841, 1 F402.
2. **F811 in tests is off: `[tool.ruff.lint.per-file-ignores] "tests/**" = ["F811"]`.** All 443 are one pattern:
   a test module imports a pytest fixture from another test module (`from tests.test_decisions import world`) and
   a test takes it as a parameter. None of the 443 is a test function defined twice. Moving the fixtures to
   `conftest.py` does not work: several modules each have their own different `world` fixture.
3. **Ruff pinned in the dev group:** `ruff==0.17.6` in `[dependency-groups] dev`. `engine/uv.lock` is
   gitignored, so the exact pin is what holds the version. The local run and CI then use the same ruff.
4. **Clean up, behaviour unchanged.** `ruff check --fix muster tests` (I001, F401, F541), then the rest by hand
   (rename the two `l` variables, the unused `main`, the shadowed `text`). `bash scripts/test-engine.sh`
   after each step.
5. **CI:** in the `engine` job, after `uv sync -q`, a step `uv run --no-sync ruff check muster tests`
   (working directory `engine`).
6. **`AGENTS.md`:** name `cd engine && uv run ruff check muster tests` beside the engine test command.
7. **Blame (asked by the human).** The cleanup must not hide who wrote each line. GitHub's blame view and
   `git blame` both read a `.git-blame-ignore-revs` file at the repository root. The pull request is
   squash-merged, so the commit to list exists only after the merge. So: the pull request holds only the steps above.
   After it merges, a second small pull request adds `.git-blame-ignore-revs` with that merge commit's full SHA and
   a comment line, and adds to `AGENTS.md` the one-time local setting
   `git config blame.ignoreRevsFile .git-blame-ignore-revs`.

## Cut and why

- **E501 (long lines):** 541 lines to rewrap by hand, and nothing breaks with a long line. `line-length = 120` stays
  set, for the import sorter and for a later choice.
- **The 409-rule default set (PLR0402, ISC004, PLW1510 and others):** style rules. They depend on the ruff version and
  find no defect here.
- **Bugbear (`B`):** 26 findings, 21 of them `zip()` without `strict=`. Its own issue if wanted.
- **`ruff format`:** would rewrite every file and is not asked for.

## Open questions

None.

## Deviations

- T1 commit b0de232 — deviation: none — not fixed: none
- T2 commit 81d48ed — deviation: full suite run without `-n auto` (pytest-xdist is not in the interpreter `scripts/test-engine.sh` picks here); the plan counted seven removed imports, ruff removed the six names the plan lists — not fixed: none
- T3 commit ea63ac6 — deviation: review p3 fixed in 06bd357: "It runs pytest" after the new lint sentence read as the lint command, now "The suite runs pytest" — not fixed: none

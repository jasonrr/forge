# A check for a test defined twice in one engine test file

Issue #402. Followed: `docs/decisions/2026-12-07-engine-ruff-in-ci.md` (item 2 turned F811 off for `tests/**`), `engine/AGENTS.md`.

## Problem

`engine/pyproject.toml` turns off ruff's F811 for `tests/**`, because 443 places in the test modules import a pytest
fixture from another test module and take it as a parameter. F811 is also the rule that reports a function defined
twice. So when a pull request adds a second `def test_a` to a test file that already has one, Python keeps only the
second, the first test silently stops running, and `ruff check` still passes. Today no engine test file has such a
duplicate.

## Chosen approach

One new test file, `engine/tests/test_no_duplicate_tests.py`, with one test. Nothing else changes: no CI step, no
ruff setting, no new dependency. The engine suite (`bash scripts/test-engine.sh`, and the `engine` job of
`.github/workflows/ci.yml`) already runs every file under `engine/tests`, so it runs this one.

The test:

- Finds every `*.py` file under the folder the test file is in (`Path(__file__).parent.rglob("*.py")`), so it does
  not depend on the working directory.
- Parses each with the standard library `ast` module. It does not import them.
- In each scope, looks only at the direct children. A scope is the module body or the body of a `class` (at any
  depth, so walk the tree for `ClassDef` nodes). It collects the `FunctionDef` and `AsyncFunctionDef` nodes whose
  name starts with `test_`.
- Fails when a name appears twice in one scope. The failure message lists each duplicate as
  `<path relative to engine/tests>:<line of the later definition> <name> (first defined at line <n>)`, all
  duplicates in one message.

The same name in two different files, or in two different classes of one file, is not a duplicate. Definitions inside
`if`/`try` blocks or inside functions are not checked.

To prove the check works, keep the finding logic in a small function in the same file that takes source text and
returns the duplicates. A second test in that file calls it with a short source string that defines `test_a` twice at
module level and twice in one class, plus the same name in two different classes, and asserts that it reports exactly
the first two.

Verify: `bash scripts/test-engine.sh tests/test_no_duplicate_tests.py` passes, `cd engine && uv run ruff check
muster tests` passes, and the full `bash scripts/test-engine.sh` passes.

Add one sentence to the F811 comment in `engine/pyproject.toml` that names `tests/test_no_duplicate_tests.py` as the
check for a test defined twice.

## Cut and why

- **Turning F811 back on** (moving the fixtures, or 443 `# noqa` marks): a large diff. The earlier design found that
  the move to `conftest.py` does not work, because several modules each have their own different `world` fixture.
- **A separate script and CI step:** the suite already runs in CI, so a test there needs neither.
- **Duplicate fixtures, helpers and non-test functions:** the issue is about a test that silently stops running.
- **The forge side's JavaScript and shell tests:** not in the issue.

## Open questions

None.

## Deviations

- T1 commit bf3a946 — deviation: none — not fixed: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit 923bc07 — deviation: none — not fixed: none

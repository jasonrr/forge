# Plan: a check for a test defined twice in one engine test file

**Goal:** the engine suite fails when one engine test file defines the same `test_` function twice in one scope. Today Python keeps only the second one, the first test stops running, and `ruff check` still passes, because F811 is off for `tests/**`.

**Design:** `docs/decisions/2026-12-07-duplicate-test-names-check.md`

**Branch:** `chore/duplicate-test-names-check`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_no_duplicate_tests.py && (cd engine && uv run --no-sync ruff check muster tests) && bash scripts/test-engine.sh > "$TMPDIR/engine-suite.log" 2>&1; echo "exit $?"; tail -3 "$TMPDIR/engine-suite.log"`

The full suite takes 6 to 8 minutes where Hermes's `.venv` exists (`docs/learnings.md`, line 141). Each task's Verify runs one file only.

## Why custom code

- **Does it need to exist?** Yes. `engine/pyproject.toml` turns off F811 for `tests/**` (decision `docs/decisions/2026-12-07-engine-ruff-in-ci.md`, item 2). Nothing else in the repo catches a test defined twice.
- **Inspected:** `engine/pyproject.toml` (ruff settings, the dev group `pytest`, `pytest-xdist`, `ruff==0.17.6`), `scripts/test-engine.sh`, the `engine` job in `.github/workflows/ci.yml` (it runs the suite and `uv run --no-sync ruff check muster tests`), and the `ast` checks in `engine/tests/test_hermes_private.py` (lines 22 to 23 and 82 to 84).
- **Options compared** (from known tool behaviour; this run has no network):
  - ruff F811: it reports any name defined again. It has no setting that limits it to `test_` names. The 443 fixture imports make it unusable in `tests/**`. ruff's `PT` (pytest-style) rules have no duplicate-test rule.
  - pylint `function-redefined` (E0102): the same problem as F811, plus a new dependency. Rejected.
  - pytest: it does not warn. Python has already replaced the first function before pytest collects the module.
  - Custom test with the standard library `ast` module: about 25 lines, no dependency, no CI change. It runs in the suite that CI already runs. Chosen.
- **Followed:** `docs/decisions/2026-12-07-engine-ruff-in-ci.md`; `engine/AGENTS.md` (standard library first); `docs/learnings.md` line 81 (a stated property needs a test that names it: the source-string test), line 141 (single-file Verify lines), line 144 (write a long run to a file, not to `tail`).
- **Checked before writing:** the code in Task 1 was run in a scratch copy. Both tests pass against today's `engine/tests` (no duplicate exists). A planted duplicate in a subfolder fails with `sub/test_dup.py:3 test_b (first defined at line 2)`. `ruff check` passes on the file.

## Task 1

**Add `engine/tests/test_no_duplicate_tests.py`: a test that fails on a test defined twice in one scope**

**Exists because:** F811 is off for `tests/**`, so a second `def test_a` in one file silently stops the first test from running, and no check fails.

**Model:** `haiku` (the complete file is below).

**Files:** create `engine/tests/test_no_duplicate_tests.py`. Change no other file.

**Interfaces:** none taken. It gives `duplicate_tests(source: str) -> list[tuple[int, str, int]]`: for each duplicate, the line of the later definition, the name, and the line of the first definition. The engine suite (`bash scripts/test-engine.sh`, and the `engine` job in `.github/workflows/ci.yml`) already collects every `test_*.py` file under `engine/tests`, so no CI or config change is needed.

**Pattern followed:** `engine/tests/test_hermes_private.py` lines 82 to 84 parse source with `ast.parse` and read the direct `body` of each `ast.ClassDef` found by `ast.walk`.

**Rules the code must keep (from the design):**

- Find files with `Path(__file__).parent.rglob("*.py")`, so the working directory does not matter.
- Parse with `ast`. Never import the files.
- A scope is the module body, or the body of a `class` at any depth. Look only at the direct children of each scope. Count `FunctionDef` and `AsyncFunctionDef` nodes whose name starts with `test_`.
- The same name in two files, or in two classes of one file, is not a duplicate. Definitions inside `if`/`try` blocks or inside functions are not checked.
- One failure message lists every duplicate, each as `<path relative to engine/tests>:<line of the later definition> <name> (first defined at line <n>)`.

**Steps, test first:**

1. Write the file with only the import lines, `TESTS`, the proof test `test_finds_a_test_defined_twice_in_one_scope_only` (copy it from the complete file below), and this stub:

   ```python
   def duplicate_tests(source):
       return []
   ```

   Run `bash scripts/test-engine.sh tests/test_no_duplicate_tests.py`. It must fail: `[] == [(3, "test_a", 1), (8, "test_a", 6)]` is false.

2. Replace the stub with the real `duplicate_tests`, and add `test_no_test_file_defines_a_test_twice`. The file must then be exactly this:

   ```python
   """No engine test file defines a test twice in one scope: Python keeps only the last, so the first stops running.

   ruff's F811 would catch it, but it is off for tests/** (engine/pyproject.toml,
   docs/decisions/2026-12-07-duplicate-test-names-check.md).
   """
   import ast
   from pathlib import Path

   TESTS = Path(__file__).parent


   def duplicate_tests(source):
       """(line, name, first line) for each test_ function defined again in the module body or in one class body."""
       tree = ast.parse(source)
       found = []
       for scope in [tree, *(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef))]:
           first = {}
           for node in scope.body:
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                   if node.name in first:
                       found.append((node.lineno, node.name, first[node.name]))
                   else:
                       first[node.name] = node.lineno
       return found


   def test_finds_a_test_defined_twice_in_one_scope_only():
       source = (
           "def test_a():\n"  # 1
           "    pass\n"
           "def test_a():\n"  # 3
           "    pass\n"
           "class TestOne:\n"
           "    def test_a(self):\n"  # 6
           "        pass\n"
           "    async def test_a(self):\n"  # 8
           "        pass\n"
           "class TestTwo:\n"
           "    def test_a(self):\n"  # 11
           "        pass\n"
       )
       assert sorted(duplicate_tests(source)) == [(3, "test_a", 1), (8, "test_a", 6)]


   def test_no_test_file_defines_a_test_twice():
       found = [
           f"{path.relative_to(TESTS)}:{line} {name} (first defined at line {first})"
           for path in sorted(TESTS.rglob("*.py"))
           for line, name, first in duplicate_tests(path.read_text(encoding="utf-8"))
       ]
       assert not found, "a test defined twice; Python runs only the last one:\n" + "\n".join(found)
   ```

   The proof source defines `test_a` twice at module level (lines 1 and 3), twice in `TestOne` (lines 6 and 8, the second one `async`), and once more in `TestTwo` (line 11). The test asserts that exactly the first two are reported, so the `TestTwo` one is proved not to count.

3. Run `bash scripts/test-engine.sh tests/test_no_duplicate_tests.py`. Both tests pass. Run `cd engine && uv run --no-sync ruff check muster tests`. It prints `All checks passed!`.

4. Optional manual proof, then undo it: add a second `def test_finds_a_test_defined_twice_in_one_scope_only(): pass` at the end of the file and run the Verify command. `test_no_test_file_defines_a_test_twice` must fail with `test_no_duplicate_tests.py:<line> test_finds_a_test_defined_twice_in_one_scope_only (first defined at line 27)`. Remove the added lines.

**Verify:** `bash scripts/test-engine.sh tests/test_no_duplicate_tests.py`

## Task 2

**Name the new check in the F811 comment in `engine/pyproject.toml`**

**Exists because:** a reader who sees F811 turned off for `tests/**` would think a test defined twice goes unchecked, and might turn F811 back on or add a second check.

**Model:** `haiku` (the exact text is below).

**Files:** `engine/pyproject.toml`, the `[tool.ruff.lint.per-file-ignores]` table only.

**Interfaces:** it names `tests/test_no_duplicate_tests.py`, the file that Task 1 adds. Change no ruff setting.

**Pattern followed:** the existing one-line `#` comment above `"tests/**" = ["F811"]`.

**Steps, test first:**

1. Run the Verify command. It fails, because `engine/pyproject.toml` does not name `tests/test_no_duplicate_tests.py` yet.

2. Replace this block:

   ```toml
   [tool.ruff.lint.per-file-ignores]
   # a test module imports a pytest fixture from another test module and a test takes it as a parameter
   "tests/**" = ["F811"]
   ```

   with this block:

   ```toml
   [tool.ruff.lint.per-file-ignores]
   # a test module imports a pytest fixture from another test module and a test takes it as a parameter.
   # F811 also reports a test defined twice; tests/test_no_duplicate_tests.py checks for that instead.
   "tests/**" = ["F811"]
   ```

3. Run the Verify command. It passes and prints `All checks passed!`.

**Verify:** `grep -q 'tests/test_no_duplicate_tests.py' engine/pyproject.toml && cd engine && uv run --no-sync ruff check muster tests`

## Not in this plan

These are the design's own cuts, not requirements: turning F811 back on, a separate script or CI step, checks for duplicate fixtures or helpers, and the forge side's JavaScript and shell tests.

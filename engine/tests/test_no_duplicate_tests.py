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

"""No card is written to tell or ask a person (docs/decisions/2026-12-12-one-run-record-no-cards.md, pull request 3,
part 2): a card is only the thing a run id comes from."""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

import muster
from muster import cards, core, events, files_backend, intake

ROOT = Path(muster.__file__).parent  # engine/muster
# The Full access and issue ids come from a card until Tasks 2 and 3 of pull request 3, part 3: a create anywhere else
# is a card made for a person.
CREATES = {("track.py", "make")}
# A verb the caller builds: intake makes the create of an issue card (card_argv), and `muster card` passes the
# person's own verb, which the board refuses but for create, show and archive.
BUILT = {("intake.py", "intake"), ("inbox.py", "card_cmd")}


@pytest.mark.parametrize("module", ["cards", "events", "decisions", "intake", "cleanup", "release",
                                    "conflicts", "states"])
def test_each_module_imports_first_with_no_cycle(module):
    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)


def kanban_calls():
    """(file, innermost function, verb) of each core.kanban(...) call under muster/. verb: the first argument when it
    is a string, else its source."""
    found = []
    for path in sorted(ROOT.rglob("*.py")):
        stack = []

        class Visit(ast.NodeVisitor):
            def visit_FunctionDef(self, node):
                stack.append(node.name)
                self.generic_visit(node)
                stack.pop()

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Call(self, node):
                if ast.unparse(node.func) == "core.kanban" and node.args:
                    first = node.args[0]
                    verb = first.value if isinstance(first, ast.Constant) else ast.unparse(first)
                    found.append((path.relative_to(ROOT).as_posix(), stack[-1] if stack else "", verb))
                self.generic_visit(node)

        Visit().visit(ast.parse(path.read_text()))
    return found


def test_the_board_has_no_verb_to_tell_or_ask(standalone_home):
    for verb in ("comment", "block", "unblock", "complete"):
        with pytest.raises(core.CommandError, match="invalid choice"):  # not "no such task"
            files_backend.call("muster", [verb, "t_00000000", "text"])


def test_the_engine_writes_a_card_only_to_make_a_run_id_or_to_archive_it():
    calls = kanban_calls()
    assert calls, "the search found no core.kanban call"
    bad = [c for c in calls if not (c[2] in ("show", "archive") or c[2] == "create" and c[:2] in CREATES
                                    or c[:2] in BUILT)]
    assert bad == []
    assert intake.card_argv("o/r", {"number": 1, "title": "t"}, {"id": 2})[0] == "create"


def test_the_card_posts_are_gone():
    assert [n for n in ("post", "drop", "end_reviews", "expect", "PURPOSES") if hasattr(cards, n)] == []
    assert [n for n in ("copy_wait", "drop_card", "asked") if hasattr(events, n)] == []

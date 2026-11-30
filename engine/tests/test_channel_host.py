"""The channel host interface ("The host" in muster/channels/__init__.py) against every use in the files a second
host must run unchanged. A use outside the list, or a listed member nothing uses, fails."""

import ast
import re
import sys
from pathlib import Path

from muster import channels

PACKAGE = Path(channels.__file__).resolve().parents[1]
FILES = ("gateway.py", "channels/shared.py", "channels/slack.py")
LISTED = set(re.findall(r"^- `(ctx|app|client|adapter|event|source)\.(\w+)", channels.__doc__, re.M))
NAMES = {"ctx": "ctx", "CTX": "ctx", "app": "app", "adapter": "adapter", "event": "event", "src": "source"}


def kind(node):
    """Which host object an expression is: ctx (`ctx`, `CTX`, `shared.CTX`), app, client (`T.client`), adapter
    (`adapter`, `T.adapter`), event, source; else None."""
    if isinstance(node, ast.Name):
        return NAMES.get(node.id)
    if isinstance(node, ast.Attribute):
        if node.attr == "CTX":
            return "ctx"
        if isinstance(node.value, ast.Name) and node.value.id == "T" and node.attr in ("client", "adapter"):
            return node.attr
    return None


def used(tree):
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and kind(node.value):
            out.add((kind(node.value), node.attr))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("hasattr", "getattr")
                and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and kind(node.args[0])):
            out.add((kind(node.args[0]), node.args[1].value))
    return out


def trees():
    return {name: ast.parse((PACKAGE / name).read_text()) for name in FILES}


def test_the_driver_and_slack_use_only_listed_host_members():
    assert LISTED, 'muster/channels/__init__.py has no "The host" list'
    for name, tree in trees().items():
        assert used(tree) <= LISTED, f"{name} uses {sorted(used(tree) - LISTED)}: add it to The host, or remove the use"


def test_every_listed_member_is_used():
    everything = set().union(*(used(tree) for tree in trees().values()))
    assert LISTED <= everything, f"The host lists {sorted(LISTED - everything)}, which nothing uses"


def test_the_driver_and_slack_import_no_host_module():
    for name, tree in trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                assert node.module.split(".")[0] in sys.stdlib_module_names, f"{name} imports {node.module}"
            if isinstance(node, ast.ImportFrom) and node.level:  # muster's own: not the Hermes-only modules
                reached = set((node.module or "").split(".")) | {alias.name for alias in node.names}
                assert not reached & {"hermes_private", "telegram"}, f"{name} imports {sorted(reached)}"
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] in sys.stdlib_module_names, f"{name} imports {alias.name}"


def bullet(member):
    """The text of one bullet of The host, on one line."""
    found = re.search(rf"^- `{re.escape(member)}\b.*?(?=^- |^$)", channels.__doc__, re.M | re.S)
    return " ".join(found.group().split())


def test_the_spawn_task_bullet_names_what_muster_calls_on_the_returned_task():
    # the scan above cannot see these: the host's task is held as gateway.S.task
    calls = {node.attr for node in ast.walk(trees()["gateway.py"]) if isinstance(node, ast.Attribute)
             and isinstance(node.value, ast.Attribute) and ast.unparse(node.value) == "S.task"}
    assert calls, "gateway.py no longer calls anything on S.task"
    for call in calls:
        assert f"`{call}()`" in bullet("ctx.spawn_task"), f"The host does not say the spawned task has {call}()"


def test_the_client_bullet_says_an_unanswered_call_raises_without_a_response():
    # slack.show posts again after an error with .response, never after one without (tests/test_slack.py)
    assert "without `.response`" in bullet("client.chat_postMessage")

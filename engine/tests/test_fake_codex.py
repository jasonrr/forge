"""The fake worlds' stand-in for Codex's server (tests/fake_inbox.py): a Codex that a world started with codex.start
takes the client's operations there, as pi, omp and Claude take their inbox stand-in's."""
from muster import codex, codex_server
from tests import fake_inbox


class Tiny:
    """The least of a fake world that the stand-in needs."""
    kind = "codex"

    def __init__(self):
        self.calls, self.taken = [], []

    def reading(self, where):
        return True

    def busy(self, where):
        return bool(self.taken)

    def take(self, where, text):
        self.taken.append((where, text))
        return "ok", {"ok": True}


def test_a_codex_started_with_its_server_takes_the_clients_operations_in_the_world():
    world = Tiny()
    fake_inbox.serve(world, ("codex",))
    argv = codex.start("m", ["hook"], None, cwd="/w", socket="/tmp/s.sock", log="/tmp/s.log")
    assert fake_inbox.codex_socket(argv) == "/tmp/s.sock"
    fake_inbox.started(world, "pane-1", [*argv, "--", "the brief"])
    address = {"socket": "/tmp/s.sock", "pid": 1, "started": "x", "thread": "s1"}
    assert codex_server.inspect(address)[1]["state"] == "idle"
    assert codex_server.follow_up(address, "more", "human") == ("ok", {"ok": True})
    assert world.taken == [("pane-1", "more")] and world.commands[-1] == ("follow_up", "human", "more")
    assert codex_server.inspect(address)[1]["state"] == "busy"
    assert world.calls[-1] == ["inbox", "inspect", "pane-1"]
    assert codex_server.approve(address, None, "touch a", "deny", "human") == ("ok", {"ok": True})
    assert world.commands[-1] == ("approve", "human", None)


def test_the_screen_of_a_codex_start_line_is_what_its_shell_execs():
    argv = codex.start("m", ["hook"], None, cwd="/w", socket="/tmp/s.sock", log="/tmp/s.log")
    assert fake_inbox.codex_screen([*argv, "--", "the brief"]) == [
        *codex.command("m", ["hook"], None, None, "/w"), "--remote", "unix:///tmp/s.sock", "--cd", "/w",
        "--", "the brief"]
    assert fake_inbox.codex_screen(["codex", "-m", "m"]) is None

"""muster chat watch: the chat of a run's terminal session as a stream, and the session it follows."""
import json

import pytest

from muster import chat, track
from tests.test_runs import board, clone  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_reply import ADDRESS, card, waiting  # noqa: F401 - fixtures
from tests.test_track_sessions import QUESTION, hook, saved

SID = "5f0c2a9e-0000-4000-8000-000000000001"


def user(text):
    return json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n"


@pytest.fixture
def run(card, monkeypatch, tmp_path):  # noqa: F811
    waiting(monkeypatch, card, session=SID, address=ADDRESS, agent="claude")
    path = tmp_path / ".claude/projects/x" / f"{SID}.jsonl"
    path.parent.mkdir(parents=True)
    return card, path


def go(card, path=None, rounds=0, steps=(), home=None, **kw):
    got, todo = [], list(steps)
    chat.watch(card["card"], got.append, sleep=lambda s: todo.pop(0)() if todo else None, rounds=rounds,
               home=home or path.parents[2].parent if path else home, **kw)
    return got


def test_session_of(card, monkeypatch):  # noqa: F811
    assert chat.session_of(card["card"]) is None
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="claude")
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="b",
         address={"multiplexer": "relay", "pane": "r1"}, agent="claude")
    assert chat.session_of(card["card"]) is None  # the one seen last is a relay
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="c", address=ADDRESS, agent="codex")
    assert chat.session_of(card["card"])["session"] == "c"
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", session_id="c", address=ADDRESS)
    path = track.session_dir(card["card"]) / "c.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "gone": True}))
    assert chat.session_of(card["card"]) is None  # b (relay) is still the newest live one
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="../x", address=ADDRESS, agent="claude")
    assert chat.session_of(card["card"]) is None  # an id that is no file name


def test_state_of():
    assert [chat.state_of(s) for s in ("working", "quiet", "asking")] == ["working", "working", "blocked"]
    assert {chat.state_of(s) for s in ("idle", "waiting", "ready", "stopped", "what")} == {"idle"}


def test_not_a_full_access_run(run, monkeypatch):
    card, path = run
    monkeypatch.setattr(track, "is_ours", lambda r: False)
    got = go(card, path)
    assert [(e["kind"], e["text"]) for e in got] == [("notice", "This is not a Full access run.")]


def test_no_session_is_gone(card):  # noqa: F811
    got = []
    assert chat.watch(card["card"], got.append) == 0
    assert [(e["kind"], e["state"]) for e in got] == [("state", "gone")]


def test_first_read_then_state(run):
    card, path = run
    path.write_text(user("one") + user("two"))
    got = go(card, path)
    assert [e["kind"] for e in got] == ["said", "said", "state"]
    assert [e["n"] for e in got] == [1, 2, 3] and all(isinstance(e["at"], float) for e in got)
    assert [e.get("q") for e in got] == [1, 2, None]
    assert got[-1]["state"] == "idle" and got[-1]["why"] is None


def test_first_read_keeps_the_last_200(run):
    card, path = run
    path.write_text("".join(user(f"m{i}") for i in range(300)))
    got = go(card, path)
    assert got[0]["kind"] == "notice" and got[0]["text"] == "Earlier messages are in the terminal."
    said = [e for e in got if e["kind"] == "said"]
    assert len(said) == 200 and said[-1]["text"] == "m299" and said[0]["text"] == "m100"
    assert len({e["q"] for e in said}) == 200 and all(isinstance(e["q"], int) for e in said)


def test_a_long_file_is_read_from_its_tail(run, monkeypatch):
    card, path = run
    lines = [user(f"message {i:03}") for i in range(30)]
    path.write_text("".join(lines))
    monkeypatch.setattr(chat, "TAIL", 400)
    got = go(card, path)
    assert got[0]["kind"] == "notice"
    said = [e["text"] for e in got if e["kind"] == "said"]
    assert 0 < len(said) < 30 and said[-1] == "message 029"
    assert said == [f"message {i:03}" for i in range(30 - len(said), 30)]


def test_new_lines_and_half_lines_show_in_later_rounds(run):
    card, path = run
    path.write_text(user("one"))
    more = user("two")

    def append(text):
        return lambda: path.open("a").write(text)

    got = go(card, path, rounds=3, steps=[append(user("two")), append(more[:20]), append(more[20:])])
    said = [(e["text"], e["q"]) for e in got if e["kind"] == "said"]
    assert said == [("one", 1), ("two", 2), ("two", 3)]
    assert [e["n"] for e in got] == list(range(1, len(got) + 1))


def test_a_half_line_waits_for_its_end(run):
    card, path = run
    path.write_text("")
    half = user("late")
    got = go(card, path, rounds=2, steps=[lambda: path.open("a").write(half[:15]), lambda: path.open("a").write(half[15:])])
    assert [e["text"] for e in got if e["kind"] == "said"] == ["late"]
    assert [e["kind"] for e in got].index("said") == len(got) - 1


def test_a_shorter_file_is_read_again_from_the_start(run):
    card, path = run
    path.write_text(user("first one") + user("second one"))
    got = go(card, path, rounds=1, steps=[lambda: path.write_text(user("z"))])
    assert [(e["text"], e["q"]) for e in got if e["kind"] == "said"] == [("first one", 1), ("second one", 2), ("z", 3)]


def test_no_file_at_the_start(run):
    card, path = run
    got = go(card, path, rounds=2, steps=[lambda: None, lambda: path.write_text("".join(user(f"m{i}") for i in range(300)))])
    assert [e["kind"] for e in got[:2]] == ["notice", "state"]
    assert got[0]["text"].startswith("No session file was found")
    rest = got[2:]
    assert rest[0]["text"] == "Earlier messages are in the terminal."
    said = [e for e in rest if e["kind"] == "said"]
    assert len(said) == 200 and len({e["q"] for e in said}) == 200


def test_asking_is_blocked(run, monkeypatch):
    card, path = run
    path.write_text("")
    got = go(card, path, rounds=1, steps=[lambda: hook(monkeypatch, card, "ask", session_id=SID, address=ADDRESS, **QUESTION)])
    assert [e["state"] for e in got if e["kind"] == "state"] == ["idle", "blocked"]


def test_a_gone_session_ends_the_watch(run):
    card, path = run
    path.write_text("")

    def end():
        p = track.session_dir(card["card"]) / f"{SID}.json"
        p.write_text(json.dumps({**saved(card, SID), "gone": True}))

    got = go(card, path, rounds=5, steps=[end])
    assert got[-1]["kind"] == "state" and got[-1]["state"] == "gone"

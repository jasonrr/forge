"""An agent (MUSTER_PANE or MUSTER_RELAY set) cannot answer a permission request; a person can, and an agent can still
answer any other kind."""
import time

import pytest

from muster import cli, config, decisions

QUESTION = [{"text": "Which?", "header": "Pick", "multi": False,
             "options": [{"label": "A", "description": ""}, {"label": "B", "description": ""}]}]


@pytest.fixture(autouse=True)
def home(standalone_home, monkeypatch):
    config.load_file()
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    monkeypatch.delenv("MUSTER_RELAY", raising=False)


def permission():
    return decisions.create("permission", "run-1", session="s1", run={"kind": "full-access"}, alive=time.time(),
                            tool={"name": "Bash"})


def question():
    return decisions.create("question", "run-1", session="s1", run={"kind": "full-access"}, alive=time.time(),
                            tool={"name": "AskUserQuestion"}, questions=QUESTION, choices=[["A", "B"]])


@pytest.mark.parametrize("flag", ["--allow", "--deny"])
def test_a_relay_agent_cannot_answer_a_permission_request(flag, monkeypatch, capsys):
    monkeypatch.setenv("MUSTER_RELAY", "abc")
    req = permission()
    assert cli.standalone(["decisions", "answer", req["id"], flag]) == 1
    assert "an agent cannot answer a permission request" in capsys.readouterr().err
    assert decisions.load(req["id"])["status"] == "open"


def test_a_relay_agent_can_answer_a_question(monkeypatch):
    monkeypatch.setenv("MUSTER_RELAY", "abc")
    req = question()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "A"]) == 0
    assert decisions.load(req["id"])["status"] == "answered"


def test_a_person_can_answer_a_permission_request():
    req = permission()
    assert cli.standalone(["decisions", "answer", req["id"], "--allow"]) == 0
    assert decisions.load(req["id"])["answer"] == {"decision": "allow"}


def test_a_pane_still_cannot_answer_anything(monkeypatch, capsys):
    monkeypatch.setenv("MUSTER_PANE", "1")
    req = question()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "A"]) == 2
    assert "an agent pane cannot answer its own request" in capsys.readouterr().err

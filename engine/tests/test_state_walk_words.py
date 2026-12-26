"""The state walk again, with other words: each outcome, header and hand-up line that muster writes for a person on a
request, each label of a Pipeline or Root cause choice, and the words of a problem outside muster are replaced, and
every walk must still end where the table says. A tap gives the label the request shows, so each walk's answer is
the new label. So no move learns a fact from those words
(docs/decisions/2026-12-13-facts-in-fields.md, the check of the rule). The walks are test_state_walk's own, collected
here a second time; the fixture below changes the words for each of them. A walk that fails only here reads a fact
from words: fix that reader, never this file."""
import pytest

import muster.adhoc as adhoc
import muster.decisions as decisions
import muster.orchestrator as orchestrator
import muster.pipeline as pipeline
import muster.release as release
import muster.sendback as sendback
import muster.states as states
import tests.test_state_walk as walk
from tests.test_state_walk import *  # noqa: F403 - every walk and its fixtures, run again with other words

OTHER = "Other words"


@pytest.fixture(scope="module", autouse=True)
def fresh_seen():
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(walk, "SEEN", set())
        yield


@pytest.fixture(autouse=True)
def other_words(monkeypatch):
    """Each word a person reads in place of a fact: the outcomes, the headers, the leads and the hand-up line."""
    for module, name in ((decisions, "QUEUED"), (decisions, "DELIVERED"), (sendback, "DELIVERED"), (adhoc, "SENT"),
                         (adhoc, "STOPPED"), (release, "HEADER"), (release, "NOT_LIVE")):
        monkeypatch.setattr(module, name, f"{OTHER}: {module.__name__}.{name}")
    monkeypatch.setattr(decisions, "MERGED_OUTSIDE", OTHER + ": merged outside muster, {url}")
    monkeypatch.setattr(decisions, "NOT_OPEN", OTHER + ": {url} {state}")  # why a pull request that is not open is refused
    monkeypatch.setattr(decisions, "merged", lambda req, kind, text, head: f"{OTHER}: merged at {head}")
    monkeypatch.setattr(decisions, "LEADS", {k: OTHER + ": {who} on " + k + "." for k in decisions.LEADS})
    monkeypatch.setattr(decisions, "HEADERS", {k: f"{OTHER}: {k}" for k in decisions.HEADERS})
    monkeypatch.setattr(orchestrator, "HANDED_UP", f"{OTHER}, handed up: ")
    monkeypatch.setattr(states, "OUTSIDE", f"{OTHER}: outside")  # the words of a problem outside muster
    monkeypatch.setattr(orchestrator, "AGAIN", f"{OTHER}: it failed again.")  # the advice in muster's own pick
    said = dict(pipeline.LABELS)  # a walk taps the label a person reads; it is now the other words
    monkeypatch.setattr(pipeline, "LABELS", {choice: f"{OTHER}: {choice}" for choice in said})
    tapped = {label: pipeline.LABELS[choice] for choice, label in said.items()}
    answer = walk.answer
    monkeypatch.setattr(walk, "answer", lambda p, value: answer(p, tapped.get(value, value)))


def test_the_words_are_other_words():
    assert decisions.ended_as("queued")["outcome"].startswith(OTHER)
    assert decisions.ended_as("delivered")["outcome"].startswith(OTHER)
    assert decisions.asked("pipeline", "?", [])["questions"][0]["header"].startswith(OTHER)
    assert orchestrator.lines("why").startswith(OTHER)
    assert release.question.__defaults__[0] is None  # the header is read at the call, so the new words reach it
    assert pipeline.LABELS["stop"].startswith(OTHER) and states.OUTSIDE.startswith(OTHER)
    assert pipeline.choice_of({}, {"step": "coder"}, pipeline.LABELS["stop"]) == "stop"

"""pipeline park: at the round limit with no p1 open, muster parks the open findings in an issue and goes on
(docs/decisions/2026-11-30-fewer-stops.md, change 2)."""

import pytest

from muster import core, pipeline, publish

RUN = {"repo": "o/r", "title": "Build  it\nnow", "card": "t_1"}
P2 = {"severity": "p2", "verdict": "confirmed", "where": "a.py:1", "summary": "wrong `x`", "scenario": "it breaks"}
URL = "https://github.com/o/r/issues/7"


def test_open_issue_asks_gh_as_the_publishing_login_and_returns_the_url(monkeypatch):
    calls = []
    monkeypatch.setattr(publish, "bot_env", lambda: {"GH": "bot"})
    monkeypatch.setattr(core, "run", lambda argv, env=None: calls.append((argv, env)) or f"Creating issue in o/r\n\n{URL}\n")
    assert publish.open_issue(RUN, "[p2] t", "body") == URL
    assert calls == [(["gh", "issue", "create", "-R", "o/r", "--title", "[p2] t", "--body", "body"], {"GH": "bot"})]


def test_open_issue_without_a_url_is_a_failure(monkeypatch):
    monkeypatch.setattr(core, "run", lambda argv, env=None: "\n")
    with pytest.raises(core.CommandError, match="printed no issue URL"):
        publish.open_issue(RUN, "t", "b")


def test_the_parked_issue_names_the_run_the_task_the_findings_and_the_pull_request():
    title, body = pipeline.parked_issue(RUN, {"n": 2}, [P2], "https://github.com/o/r/pull/9")
    assert title == "[p2] Build it now, task 2: findings left at the round limit"
    assert "p2 confirmed a.py:1: wrong 'x' Scenario: it breaks" in body and "`x`" not in body  # fenced, as a comment
    assert body.endswith("From PR #9 https://github.com/o/r/pull/9")


def test_a_parked_tasks_deviations_bullet_names_the_issue_before_its_p3_notes():
    task = {"n": 1, "state": "done", "rounds": 3, "p3": [{}], "head": "1a2b3c4d", "parked": URL}
    [bullet] = pipeline.deviations({"tasks": [task]})
    assert bullet == ("- T1 commit 1a2b3c4 — deviation: 3 fix rounds after a failed check or a review finding; the "
                      "review's open findings were parked at the round limit, none of them a p1 — parked: "
                      f"{URL} and p3 notes in the pull request comment \"Task 1: notes from the review, not fixed\"")
    [plain] = pipeline.deviations({"tasks": [{**task, "p3": []}]})
    assert plain.endswith(f"— parked: {URL}")


def test_issue_comment_asks_gh_as_the_publishing_login(monkeypatch):
    calls = []
    monkeypatch.setattr(publish, "bot_env", lambda: {"GH": "bot"})
    monkeypatch.setattr(core, "run", lambda argv, env=None: calls.append((argv, env)) or "")
    publish.issue_comment(RUN, URL, "more")
    assert calls == [(["gh", "issue", "comment", URL, "-R", "o/r", "--body", "more"], {"GH": "bot"})]

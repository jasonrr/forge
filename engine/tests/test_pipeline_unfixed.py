"""pipeline unfixed: at the round limit with no p1 open, muster puts the open findings in an issue and goes on
(docs/decisions/2026-11-30-fewer-stops.md, change 2)."""

import json

import pytest

from muster import core, pipeline, publish
from tests.test_pipeline_loop import (
    PR,
    advance,
    answer,
    brief,
    findings,
    pipe,  # noqa: F401 - fixture
    requests,
    settle,
    state,
    to_review,
)
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures

RUN = {"repo": "o/r", "title": "Build  it\nnow", "card": "t_1"}
P2 = {"severity": "p2", "verdict": "confirmed", "where": "a.py:1", "summary": "wrong `x`", "scenario": "it breaks"}
URL = "https://github.com/o/r/issues/7"


def test_open_issue_asks_gh_as_the_publishing_login_and_returns_the_url(monkeypatch):
    calls = []
    monkeypatch.setattr(publish, "bot_env", lambda: {"GH": "bot"})
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: calls.append((argv, env)) or f"Creating issue in o/r\n\n{URL}\n")
    assert publish.open_issue(RUN, "[p2] t", "body") == URL
    assert calls == [(["gh", "issue", "create", "-R", "o/r", "--title", "[p2] t", "--body", "body"], {"GH": "bot"})]


def test_open_issue_without_a_url_is_a_failure(monkeypatch):
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: "\n")
    with pytest.raises(core.CommandError, match="printed no issue URL"):
        publish.open_issue(RUN, "t", "b")


def test_the_unfixed_issue_names_the_run_the_task_the_findings_and_the_pull_request():
    title, body = pipeline.unfixed_issue(RUN, {"n": 2}, [P2], "https://github.com/o/r/pull/9")
    assert title == "[p2] Build it now, task 2: findings left at the round limit"
    assert "p2 confirmed a.py:1: wrong 'x' Scenario: it breaks" in body and "`x`" not in body  # fenced, as a comment
    assert body.endswith("From PR #9 https://github.com/o/r/pull/9")


def test_a_task_with_unfixed_findings_deviations_bullet_names_the_issue_before_its_p3_notes():
    task = {"n": 1, "state": "done", "rounds": 3, "p3": [{}], "head": "1a2b3c4d", "issue": URL}
    [bullet] = pipeline.deviations({"tasks": [task]})
    assert bullet == ("- T1 commit 1a2b3c4 — deviation: 3 fix rounds after a failed check or a review finding; the "
                      "review's open findings were put in an issue at the round limit, none of them a p1 — not fixed: "
                      f"{URL} and p3 notes in the pull request comment \"Task 1: notes from the review, not fixed\"")
    [plain] = pipeline.deviations({"tasks": [{**task, "p3": []}]})
    assert plain.endswith(f"— not fixed: {URL}")


def test_issue_comment_asks_gh_as_the_publishing_login_once_per_marker(monkeypatch):
    calls, posted = [], []
    monkeypatch.setattr(publish, "bot_env", lambda: {"GH": "bot"})

    def run(argv, env=None, timeout=300):
        calls.append((argv, env))
        if argv[2] == "view":
            return json.dumps({"comments": [{"body": body} for body in posted]})
        posted.append(argv[-1])
        return ""
    monkeypatch.setattr(core, "run", run)
    publish.issue_comment(RUN, URL, "more", "task-1-unfixed-2")
    publish.issue_comment(RUN, URL, "more", "task-1-unfixed-2")  # a replay: muster died before it saved the filing
    view = (["gh", "issue", "view", URL, "-R", "o/r", "--json", "comments"], {"GH": "bot"})
    assert calls == [view, (["gh", "issue", "comment", URL, "-R", "o/r", "--body",
                             "more\n\n<!-- muster:task-1-unfixed-2 -->"], {"GH": "bot"}), view]


def test_a_filing_marker_is_the_same_for_the_same_findings_and_differs_for_others():
    assert pipeline.filing_marker(1, [P2]) == pipeline.filing_marker(1, [dict(reversed(P2.items()))])
    assert pipeline.filing_marker(1, [P2]).startswith("task-1-unfixed-")
    assert pipeline.filing_marker(1, [P2]) != pipeline.filing_marker(1, [{**P2, "where": "a.py:2"}])
    assert pipeline.filing_marker(1, [P2]) != pipeline.filing_marker(2, [P2])



@pytest.fixture
def issues(pipe, monkeypatch):
    """publish.open_issue recorded instead of run, and publish.issue_comment in pipe["added"] as (url, text) and its
    marker in pipe["added_markers"]; pipe["issue_error"] makes open_issue fail."""
    made = []
    pipe["added"], pipe["added_markers"] = [], []

    def issue_comment(run, url, text, marker):
        pipe["added"].append((url, text))
        pipe["added_markers"].append(marker)
    monkeypatch.setattr(publish, "issue_comment", issue_comment)

    def open_issue(run, title, text):
        if pipe.get("issue_error"):
            raise pipe["issue_error"]
        made.append((title, text))
        return f"https://github.com/o/r/issues/{len(made)}"
    monkeypatch.setattr(publish, "open_issue", open_issue)
    return made


def at_the_limit(p, *severities):
    """Three fix rounds, each review reporting a p2; then a fourth review reports `severities`."""
    to_review(p)
    for _ in range(pipeline.MAX_ROUNDS):
        findings(p, "p2")
        settle(p)
        settle(p)
        assert state(p)["step"] == "review"
    findings(p, *severities)
    settle(p)


def test_open_p2_findings_at_the_limit_are_put_in_an_issue_and_the_task_is_ticked(pipe, issues):
    at_the_limit(pipe, "p2", "p3")
    assert requests(pipe) == []
    [(title, text)] = issues
    assert title == "[p2] Build it, task 1: findings left at the round limit"
    assert "finding p2" in text and "finding p3" not in text and text.endswith(f"From PR #1 {PR}")
    s = state(pipe)
    task = s["tasks"][0]
    assert task["state"] == "done" and task["issue"] == "https://github.com/o/r/issues/1" and task["rounds"] == 3
    assert s["at"] == 1 and s["step"] == "coder" and "Write part two." in brief(pipe)
    assert [m for m, _ in pipe["comments"]] == ["task-1-unfixed", "task-1-p3"]
    assert pipe["comments"][0][1].startswith("Task 1: findings left at the round limit, now in "
                                             "https://github.com/o/r/issues/1")
    assert "- [x] T1" in pipe["bodies"][-1] and pipe["added"] == []
    assert "https://github.com/o/r/issues/1" in pipeline.deviations(s)[0]


def test_a_p1_at_the_limit_still_asks_the_human(pipe, issues):
    at_the_limit(pipe, "p1", "p2")
    assert issues == [] and state(pipe)["tasks"][0]["state"] == "pending"
    assert "still failing after 3 fix rounds" in requests(pipe)[0]["questions"][0]["text"]


def test_an_issue_that_cannot_be_opened_asks_the_human_and_says_why(pipe, issues):
    pipe["issue_error"] = core.CommandError("gh issue create: exit 1\nHTTP 403: Resource not accessible")
    at_the_limit(pipe, "p2")
    text = requests(pipe)[0]["questions"][0]["text"]
    assert "could not be put in an issue: HTTP 403: Resource not accessible" in text
    assert state(pipe)["tasks"][0]["state"] == "pending" and "issue" not in state(pipe)["tasks"][0]


def test_a_retry_after_a_failed_filing_gives_a_coder_the_findings(pipe, issues):
    pipe["issue_error"] = core.CommandError("gh issue create: exit 1\nHTTP 403")
    at_the_limit(pipe, "p2")
    answer(pipe, "Retry")
    advance(pipe)
    assert state(pipe)["step"] == "coder" and "> p2 real a.py:0: finding p2" in brief(pipe)


def test_a_failed_comment_after_the_issue_opens_no_second_issue(pipe, issues, monkeypatch):
    posted = pipe["comments"]
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: (_ for _ in ()).throw(core.CommandError("gh: 502")))
    at_the_limit(pipe, "p2")
    assert len(issues) == 1 and state(pipe)["tasks"][0]["state"] == "pending" and requests(pipe) == []
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: posted.append((marker, text)))
    advance(pipe)  # the next flush judges the review again
    assert len(issues) == 1 and state(pipe)["tasks"][0]["state"] == "done" and state(pipe)["tasks"][0]["rounds"] == 3


def test_a_check_that_fails_past_the_limit_is_never_put_in_an_issue(pipe, issues):
    pipe["fail"] = "FAILED tests/test_1.py"
    for _ in range(pipeline.MAX_ROUNDS + 1):
        settle(pipe)
    assert issues == [] and len(requests(pipe)) == 1


def test_findings_of_a_later_round_join_the_same_issue_and_get_their_own_comment(pipe, issues, monkeypatch):
    posted = pipe["comments"]

    def closed(run, text, marker):
        raise core.LaunchError("the run has no open pull request")
    monkeypatch.setattr(publish, "comment", closed)
    at_the_limit(pipe, "p2")  # the issue opens, then the comment finds the pull request closed: the human is asked
    assert len(issues) == 1 and len(requests(pipe)) == 1 and state(pipe)["tasks"][0]["state"] == "pending"
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: posted.append((marker, text)))
    answer(pipe, "Retry")  # one more fix round
    advance(pipe)
    settle(pipe)
    assert state(pipe)["step"] == "review"
    findings(pipe, "p2", "p2")  # the next review reports other findings
    settle(pipe)
    url = "https://github.com/o/r/issues/1"
    assert len(issues) == 1 and requests(pipe)[0]["status"] != "open"
    [(where, text)] = pipe["added"]
    assert where == url and "a.py:1: finding p2" in text and text.startswith("After one more fix round")
    assert pipe["added_markers"] == [pipeline.filing_marker(1, state(pipe)["tasks"][0]["issue_findings"][1])]
    assert [m for m, _ in posted] == ["task-1-unfixed", "task-1-unfixed-2"]  # the first filing's comment, late, too
    assert "a.py:1" not in posted[0][1] and "a.py:1: finding p2" in posted[1][1] and url in posted[1][1]
    task = state(pipe)["tasks"][0]
    assert task["state"] == "done" and task["issue"] == url and len(task["issue_findings"]) == 2
    advance(pipe)
    assert len(pipe["added"]) == 1 and len(posted) == 2  # nothing is filed twice


def test_the_branch_reviewers_are_told_what_is_in_an_issue(pipe, issues):
    at_the_limit(pipe, "p2")
    assert pipeline.unfixed_findings(state(pipe)) == [("https://github.com/o/r/issues/1",
                                                      state(pipe)["tasks"][0]["issue_findings"][0])]
    to_review(pipe)  # task 2
    findings(pipe)
    settle(pipe)
    assert state(pipe)["step"] == "branch-review"
    for session in state(pipe)["sessions"]:
        assert "## Findings already in an issue" in session["brief"]
        assert "https://github.com/o/r/issues/1\n> p2 real a.py:0: finding p2 Scenario: it breaks" in session["brief"]


def test_a_branch_brief_quotes_unfixed_findings_and_says_to_report_them_again_only_as_a_p1():
    text = pipeline.branch_brief(["correctness", "attack"], "main", "/o.json", "Mind the cache.", [(URL, [P2])])
    assert "Do not report a finding that is already among them, unless under your lens it is a p1." in text and pipeline.DATA_NOTE in text
    assert f"{URL}\n> p2 confirmed a.py:1: wrong `x` Scenario: it breaks" in text
    assert text.index("Write your findings to") < text.index("## Findings already in an issue") < text.index("Mind the cache.")
    assert "already in an issue" not in pipeline.branch_brief(["correctness", "attack"], "main", "/o.json")


def test_failed_checks_use_up_no_fix_round_of_the_first_reviews_findings(pipe, issues):
    pipe["fail"] = "FAILED tests/test_1.py"
    for _ in range(pipeline.MAX_ROUNDS):
        settle(pipe)
    pipe["fail"] = None
    settle(pipe)
    assert state(pipe)["step"] == "review"
    findings(pipe, "p2")
    settle(pipe)
    assert issues == [] and "still failing after 3 fix rounds" in requests(pipe)[0]["questions"][0]["text"]

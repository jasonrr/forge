import pytest

from muster import core, publish


def test_facts_only_and_unknowns():
    title, body = publish.check_facts("owner/repo", {
        "check": "live check", "at": 0, "exit_code": 3,
        "link": "https://github.com/owner/repo/actions/runs/12",
        "command": "FORBIDDEN", "extra": "FORBIDDEN",
    })
    assert "FORBIDDEN" not in title + body
    assert "live check" in body and "3" in body
    assert "https://github.com/owner/repo/actions/runs/12" in body
    _, body = publish.check_facts("owner/repo", {"check": "FORBIDDEN", "exit_code": True,
                                                "link": "https://evil.test/owner/repo/issues/1"})
    assert "FORBIDDEN" not in body and "evil.test" not in body
    assert "not observed" in body and "not captured" in body


def test_record_checks_result(monkeypatch):
    run = {"repo": "owner/repo"}
    record = {"facts": {}, "issue": None, "marker": "safe", "since": "2020"}
    monkeypatch.setattr(publish, "open_issue", lambda *args: ("https://evil.test/issues/1", True))
    with pytest.raises(core.LaunchError):
        publish.record_check(run, record)


def test_record_reuses_create_and_comments_after_lost_response(monkeypatch):
    run = {"repo": "owner/repo"}
    record = {"facts": {"check": "live check"}, "issue": None, "marker": "safe", "since": "2020"}
    calls = []
    monkeypatch.setattr(publish, "open_issue", lambda *args: ("https://github.com/owner/repo/issues/4", False))
    monkeypatch.setattr(publish, "issue_comment", lambda *args: calls.append(args))
    assert publish.record_check(run, record) == "https://github.com/owner/repo/issues/4"
    assert len(calls) == 1 and calls[0][1] == "https://github.com/owner/repo/issues/4"


def test_invalid_marker_has_fixed_error():
    with pytest.raises(core.LaunchError, match="Invalid publication marker"):
        publish.record_check({"repo": "o/r"}, {"marker": "FORBIDDEN!", "facts": {}, "since": "2020"})


def test_invalid_time_is_unknown():
    _, body = publish.check_facts("o/r", {"at": 10 ** 400})
    assert "Observed: not observed" in body


def test_readback_failure_stays_pending(monkeypatch):
    def fail(*args):
        raise core.CommandError("read failed")
    monkeypatch.setattr(publish, "find_issue", fail)
    monkeypatch.setattr(core, "run", lambda *args, **kwargs: pytest.fail("must not create after failed readback"))
    with pytest.raises(core.CommandError):
        publish.record_check({"repo": "o/r"}, {"facts": {}, "issue": None, "marker": "safe", "since": "2020"})


@pytest.mark.parametrize("check", ["deploy workflow", None, "invalid"])
def test_workflow_link_must_match_observed_id(check):
    _, body = publish.check_facts("a/b", {"check": check, "run_id": 123,
                                        "link": "https://github.com/a/b/actions/runs/999"})
    assert "Link: not observed" in body


@pytest.mark.parametrize("url", [
    "https://github.com/other/repo/actions/runs/123",
    "https://elsewhere.test/owner/repo/actions/runs/123",
    "https://github.com/owner/repo/actions/runs/123?secret=x",
    "https://github.com/owner/repo/actions/runs/123#secret",
    "https://github.com/owner/repo/actions/runs/abc",
    "https://github.com/owner/repo/actions/runs/0123",
])
def test_invalid_observation_links_are_unknown(url):
    _, body = publish.check_facts("owner/repo", {"check": "deploy workflow", "run_id": 123, "link": url})
    assert "Link: not observed" in body


@pytest.mark.parametrize("lost", ["create", "comment"])
def test_lost_publication_response_replays_without_duplicates(monkeypatch, lost):
    import json

    url = "https://github.com/owner/repo/issues/4"
    issue = None
    comments = []
    calls = []
    lost_once = False

    def gh(argv, env=None):
        nonlocal issue, lost_once
        calls.append(argv)
        assert env == {}
        if argv[:3] == ["gh", "api", "user"]:
            return "bot\n"
        if argv[:3] == ["gh", "api", "--paginate"]:
            return json.dumps(issue) if issue else ""
        if argv[:3] == ["gh", "issue", "create"]:
            issue = {"html_url": url, "body": argv[argv.index("--body") + 1]}
            if not lost_once:
                lost_once = True
                raise core.CommandError("lost response")
            return url
        if argv[:3] == ["gh", "issue", "view"]:
            return json.dumps({"comments": [{"body": text} for text in comments]})
        if argv[:3] == ["gh", "issue", "comment"]:
            comments.append(argv[argv.index("--body") + 1])
            if not lost_once:
                lost_once = True
                raise core.CommandError("lost response")
            return ""
        pytest.fail(f"unexpected gh operation: {argv[:3]}")

    monkeypatch.setattr(publish, "bot_env", lambda: {})
    monkeypatch.setattr(core, "run", gh)
    forbidden = {key: f"FORBIDDEN_{key}" for key in (
        "command", "script", "stdout", "stderr", "diagnosis", "configuration", "title", "filename", "extra")}
    run = {"repo": "owner/repo", **forbidden}
    record = {"facts": {"check": "live check", "at": 1, "exit_code": 2, **forbidden},
              "issue": None if lost == "create" else url, "marker": "safe", "since": "2020-01-01T00:00:00Z",
              **forbidden}
    with pytest.raises(core.CommandError, match="lost response"):
        publish.record_check(run, record)
    assert publish.record_check(run, record) == url
    assert sum(argv[:3] == ["gh", "issue", "create"] for argv in calls) == (1 if lost == "create" else 0)
    assert sum(argv[:3] == ["gh", "issue", "comment"] for argv in calls) == (1 if lost == "comment" else 0)
    assert len(comments) == (1 if lost == "comment" else 0)
    assert all(value not in arg for value in forbidden.values() for argv in calls for arg in argv)


@pytest.mark.parametrize("kind", ["pull", "issues"])
def test_associated_link_without_check_is_preserved(kind):
    url = f"https://github.com/a/b/{kind}/5"
    _, body = publish.check_facts("a/b", {"link": url})
    assert f"Link: {url}" in body


@pytest.mark.parametrize("kind", ["pull", "issues"])
def test_associated_link_with_workflow_path_as_repo(kind):
    url = f"https://github.com/actions/runs/{kind}/5"
    _, body = publish.check_facts("actions/runs", {"run_id": 123, "link": url})
    assert f"Link: {url}" in body


@pytest.mark.parametrize("invalid", ["", 0, -1, True, "https://github.com/foreign/repo/issues/4",
                                    "https://github.com/owner/repo/issues/4?secret=x"])
def test_invalid_saved_target_opens_own_issue(monkeypatch, invalid):
    run = {"repo": "owner/repo"}
    record = {"facts": {}, "issue": invalid, "marker": "safe", "since": "2020"}
    opened = []
    monkeypatch.setattr(publish, "open_issue", lambda owner, *args: opened.append(owner) or
                        ("https://github.com/owner/repo/issues/9", True))
    monkeypatch.setattr(publish, "issue_comment", lambda *args: pytest.fail("no comment on invalid target"))
    assert publish.record_check(run, record) == "https://github.com/owner/repo/issues/9"
    assert opened == [run]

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


def test_record_checks_target_and_result(monkeypatch):
    run = {"repo": "owner/repo"}
    record = {"facts": {}, "issue": "https://github.com/owner/repo/issues/5?bad=1", "marker": "safe", "since": "2020"}
    with pytest.raises(core.LaunchError):
        publish.record_check(run, record)
    record["issue"] = None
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

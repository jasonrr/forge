"""states.outside: changes no step of muster's made, read once a flush (the pull request merged or closed on
GitHub)."""
from types import SimpleNamespace

import pytest

import muster.core as core
import muster.decisions as decisions
import muster.inbox as inbox
import muster.pipeline as pipeline
import muster.pulls as pulls
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests.test_github_walk import flush, hand_merge
from tests.test_pipeline_branch import br  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, pipe, to_review  # noqa: F401 - pipe is a fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_state_walk import finished_run, recommend, ship, skipped, stopped, tap  # noqa: F401 - fixtures


def test_a_merge_on_github_is_the_move_to_merged(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    hand_merge(ship["gh"])
    flush()
    card = ship["card"]
    assert _read(card) == "merged"
    assert not [r for r in decisions.for_run_card(card, "build") if r["status"] in ("open", "answered")]


def test_a_closed_pull_request_is_a_problem(ship, tmp_path):
    """The human's decision (2026-12-10, closed: A): the build card stays open, and reopening makes it work again."""
    finished_run(ship)
    recommend(ship, tmp_path)
    card = ship["card"]
    ship["gh"].prs[PR].update(state="CLOSED")
    flush()
    assert _read(card) == "recommended"
    assert [r["status"] for r in decisions.for_run_card(card, "build")][0] == "open"
    refused = [p for p in runs.load(card)["problems"] if p["kind"] == "refused"]
    assert [p["what"] for p in refused] == [states.OUTSIDE_ROW]  # clear() finds it by its what, not its words
    assert [p["text"] for p in refused] == [
        f"pull request {PR.rsplit('/', 1)[-1]} CLOSED outside muster: reopen the pull request or archive the run"]
    ship["gh"].prs[PR].update(state="OPEN")
    flush()
    assert not [p for p in runs.load(card).get("problems", []) if p["kind"] == "refused"]
    assert _read(card) == "recommended"
    assert [r["status"] for r in decisions.for_run_card(card, "build")][0] == "open"


def test_a_finished_run_asks_github_every_tenth_minute_after_an_hour(ship, monkeypatch):
    finished_run(ship)
    card = ship["card"]
    with states.lock(card):
        states.write_state(card, since=600 * 1000 - 7200)
    calls = []
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: calls.append(branch) or [])
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000 + 60)
    states.outside(card)
    assert calls == []
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000)
    states.outside(card)
    assert len(calls) == 1


def test_a_stopped_run_asks_github_every_tenth_minute(stopped, monkeypatch):
    card = stopped["card"]
    assert release.pr_of(card, runs.load(card)) == PR  # its draft
    with states.lock(card):
        states.write_state(card, since=600 * 1000 - 60)  # inside its first hour
    calls = []
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: calls.append(branch) or [])
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000 + 60)
    states.outside(card)
    assert calls == []
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000)
    states.outside(card)
    assert len(calls) == 1


def test_a_closed_pull_request_of_a_stopped_run_is_no_problem(stopped, monkeypatch):
    card = stopped["card"]
    assert release.pr_of(card, runs.load(card)) == PR  # its draft
    number = int(PR.rsplit("/", 1)[-1])
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: [
        {"number": number, "state": "CLOSED", "url": PR}, {"number": number + 5, "state": "OPEN", "url": PR + "5"}])
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000)
    states.outside(card)
    assert states.stored(card)["name"] == "stopped"
    assert not [p for p in runs.load(card).get("problems", []) if p["kind"] == "refused"]


def test_a_refused_tap_then_a_hand_merge_is_not_muster_s_merge(skipped):
    card = skipped["card"]
    hand_merge(skipped["gh"])
    flush()
    assert states.stored(card)["name"] == "merged"
    req = next(r for r in decisions.for_run_card(card, "build") if r["status"] == "done")
    req.setdefault("audit", []).append({"step": "executing"})  # a refused tap reached executing, then failed
    decisions.save(req)
    assert release.tapped(card) is False
    req["unconfirmed"] = 1.0  # a merge its read-back could not confirm
    decisions.save(req)
    assert release.tapped(card) is True


def test_a_closed_pull_request_keeps_the_request_open(ship, tmp_path):
    finished_run(ship)
    req = recommend(ship, tmp_path)
    card = ship["card"]
    ship["gh"].prs[PR].update(state="CLOSED")
    flush()
    assert decisions.obsolete(decisions.load(req["id"])) is None
    assert decisions.load(req["id"])["status"] == "open"
    assert _read(card) == "recommended"


def test_a_closed_pull_request_keeps_the_request_open_with_other_words(ship, tmp_path, monkeypatch):
    monkeypatch.setattr(decisions, "NOT_OPEN", "Other words {url} {state}")
    finished_run(ship)
    req = recommend(ship, tmp_path)
    card = ship["card"]
    ship["gh"].prs[PR].update(state="CLOSED")
    flush()
    assert decisions.obsolete(decisions.load(req["id"])) is None
    assert decisions.load(req["id"])["status"] == "open"
    assert _read(card) == "recommended"
    req = decisions.load(req["id"])
    pr = decisions.view(req["pr"], decisions.PR_FIELDS)
    assert decisions.refusal(req["run"], req["pr"], pr, req["head"])[0] == "closed"


def test_a_pull_request_closed_then_merged_leaves_no_closed_problem(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    card = ship["card"]
    ship["gh"].prs[PR].update(state="CLOSED")
    flush()
    assert [p for p in runs.load(card)["problems"] if p["kind"] == "refused"]
    ship["gh"].prs[PR].update(state="OPEN")
    hand_merge(ship["gh"])
    flush()
    assert states.stored(card)["name"] == "merged"
    assert not [p for p in runs.load(card).get("problems", []) if p["kind"] == "refused"]


def test_a_newer_pull_request_wins_over_a_closed_one(ship, tmp_path, monkeypatch):
    finished_run(ship)
    recommend(ship, tmp_path)
    card = ship["card"]
    number = int(PR.rsplit("/", 1)[-1])
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: [
        {"number": number, "state": "CLOSED", "url": PR}, {"number": number + 5, "state": "OPEN", "url": PR + "5"}])
    states.outside(card)
    [text] = [p["text"] for p in runs.load(card)["problems"] if p["kind"] == "refused"]
    assert f"pull request {number + 5} OPEN" in text and "newer pull request" in text


def test_a_merge_tap_that_finishes_during_the_github_read_is_not_a_problem(ship, tmp_path, monkeypatch):
    finished_run(ship)
    recommend(ship, tmp_path)
    card = ship["card"]
    real = pulls.of_branch

    def late(repo, branch, env=None):
        found = real(repo, branch, env=env)
        tap(ship, "merge")  # the Merge tap finishes while outside() waits for GitHub
        return [{**p, "state": "MERGED"} for p in found]

    monkeypatch.setattr(pulls, "of_branch", late)
    states.outside(card)
    assert states.stored(card)["name"] == "merged"
    assert not [p for p in runs.load(card).get("problems", []) if p["kind"] == "refused"]
    assert not [r for r in decisions.for_run_card(card, "build") if (r.get("answer") or {}).get("by") == "outside"]


def _read(card):
    """The stored state, which the records must fit."""
    name, facts = states.name_of(card), states.facts(states.read(card))
    assert states.fits(name, facts), (name, facts)
    return name


def _open_builds(card):
    return [r for r in decisions.for_run_card(card, "build") if r["status"] == "open"]


def test_a_send_back_tap_on_a_closed_pull_request_is_refused_and_works_after_a_reopen(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path, "send-back", feedback="Rename x.")
    card, typed = ship["card"], []
    on_submit = ship["world"].on_submit
    ship["world"].on_submit = lambda text: (typed.append(text), on_submit(text))
    ship["gh"].prs[PR].update(state="CLOSED")
    req = tap(ship, "send-back")
    assert req["status"] == "failed" and "CLOSED" in req["outcome"] and "reopen the pull request" in req["outcome"]
    assert not typed
    assert len(_open_builds(card)) == 1
    assert _read(card) == "recommended"
    ship["gh"].prs[PR].update(state="OPEN")
    assert tap(ship, "send-back")["status"] == "done"
    assert _read(card) == "revising"


def test_a_merge_tap_on_a_closed_pull_request_is_refused_and_works_after_a_reopen(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    card = ship["card"]
    ship["gh"].prs[PR].update(state="CLOSED")
    req = tap(ship, "merge")
    assert req["status"] == "failed" and "reopen the pull request" in req["outcome"]
    assert len(_open_builds(card)) == 1
    assert _read(card) == "recommended"
    ship["gh"].prs[PR].update(state="OPEN")
    assert tap(ship, "merge")["status"] == "done"
    assert states.stored(card)["name"] == "merged"


def test_a_pull_request_closed_while_a_merge_tap_waits_for_github_keeps_a_request(ship, tmp_path, monkeypatch):
    """The refusal's code comes from the newest read: UNKNOWN at the tap, closed at the next read."""
    finished_run(ship)
    recommend(ship, tmp_path)
    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
    real, reads = decisions.view, []

    def view(url, fields, env=None, timeout=None):
        got = real(url, fields, env, timeout)
        if "autoMergeRequest" not in fields:  # not the merge's read
            return got
        reads.append(got["state"])
        ship["gh"].prs[PR].update(state="CLOSED")
        return {**got, "mergeStateStatus": "UNKNOWN"}
    monkeypatch.setattr(decisions, "view", view)
    req = tap(ship, "merge")
    assert reads == ["OPEN", "CLOSED"]
    assert req["status"] == "failed" and "reopen the pull request" in req["outcome"]
    assert len(_open_builds(ship["card"])) == 1 and _read(ship["card"]) == "recommended"


def test_a_tap_on_an_archived_run_does_nothing(ship, tmp_path):
    finished_run(ship)
    req = recommend(ship, tmp_path)
    card = ship["card"]
    assert inbox.archive(SimpleNamespace(card=card)) == 0
    assert states.stored(card)["name"] == "gone"
    decisions.transition(req["id"], ("open", "stale"), "answered", answer={"action": "merge"})
    decisions.execute(req["id"])
    got = decisions.load(req["id"])
    assert got["status"] == "failed" and "archived" in got["outcome"]
    assert not any(c for c in ship["gh"].calls if "merge" in c)
    assert not _open_builds(card)


@pytest.fixture
def working(ship):
    to_review(ship)
    card = ship["card"]
    assert _read(card) == "working"
    assert release.pr_of(card, runs.load(card)) == PR
    ship["gh"].prs[PR]["isDraft"] = True
    return ship


def test_working_draft_merged_on_github(working):
    card = working["card"]
    hand_merge(working["gh"])
    flush()
    assert _read(card) == "merged"
    assert pipeline.load(card)["step"] is None and not pipeline.load(card)["sessions"]
    assert runs.load(card)["closed"]
    flush()
    assert _read(card) == "merged"
    assert len(decisions.for_run_card(card, "build")) == 1
    assert not release.tapped(card)
    rec = {**release.load("o/r"), "base": "main", "since": ""}
    release.discover("o/r", rec)
    assert [(c["card"], c["state"]) for c in rec["changes"]] == [(card, "merged")]
    assert _read(card) == "merged"


@pytest.mark.parametrize("reading", ["open", "closed", "fork", "other", "foreign", "unreadable"])
def test_working_needs_its_own_merge(working, reading, monkeypatch):
    card, gh = working["card"], working["gh"]
    if reading == "closed":
        gh.prs[PR].update(state="CLOSED")
    elif reading in ("fork", "other"):
        hand_merge(gh)
        gh.prs[PR].update(isCrossRepository=reading == "fork", number=1 if reading == "fork" else 2)
    elif reading == "foreign":
        hand_merge(gh)
        gh.prs[PR].update(url="https://github.com/other/repo/pull/1")
    elif reading == "unreadable":
        def unreadable(*args, **kwargs):
            raise core.CommandError("offline")
        monkeypatch.setattr(pulls, "of_branch", unreadable)
    flush()
    assert _read(card) == "working"
    assert pipeline.load(card)["step"] == "review"
    assert not decisions.for_run_card(card, "build")
    assert not [p for p in runs.load(card).get("problems", []) if p["kind"] == "refused"]


def test_working_draft_after_an_hour(working, monkeypatch):
    card = working["card"]
    hand_merge(working["gh"])
    with states.lock(card):
        states.write_state(card, since=600 * 1000 - 7200)
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000 + 60)
    states.outside(card)
    assert _read(card) == "working"
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000)
    states.outside(card)
    assert _read(card) == "merged"

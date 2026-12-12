"""states.outside: changes no step of muster's made, read once a flush (a hand Archive, the pull request merged or closed
on GitHub)."""
import asyncio
from types import SimpleNamespace

import muster.core as core
import muster.decisions as decisions
import muster.gateway as gateway
import muster.pulls as pulls
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests.test_github_walk import flush, hand_merge
from tests.test_pipeline_branch import br  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, pipe  # noqa: F401 - pipe is a fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures
from tests.test_state_walk import finished_run, recommend, ship, skipped, stopped, tap  # noqa: F401 - fixtures


def test_a_hand_archive_is_the_move_to_gone(br):
    assert states.stored(br["card"])["name"] == "working"
    core.kanban("archive", br["card"])
    flush()
    state = states.stored(br["card"])
    assert state["name"] == "gone" and state["next"] is None


def test_a_merge_on_github_is_the_move_to_merged(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    hand_merge(ship["gh"])
    flush()
    card = ship["card"]
    assert states.stored(card)["name"] == "merged"
    assert states.name(states.facts(states.read(card, states.board())), 0)[0] == "merged"
    assert not [r for r in decisions.for_run_card(card, "build") if r["status"] in ("open", "answered")]


def test_a_closed_pull_request_is_a_problem(ship, tmp_path):
    """The human's decision (2026-12-10, closed: A): the build card stays open, and reopening makes it work again."""
    finished_run(ship)
    recommend(ship, tmp_path)
    card = ship["card"]
    ship["gh"].prs[PR].update(state="CLOSED")
    flush()

    def read():
        return states.name(states.facts(states.read(card, states.board())), 0)[0]
    assert states.stored(card)["name"] == read() == "recommended"
    assert [r["status"] for r in decisions.for_run_card(card, "build")][0] == "open"
    refused = [p for p in runs.load(card)["problems"] if p["kind"] == "refused"]
    assert [p["text"] for p in refused] == [
        f"pull request {PR.rsplit('/', 1)[-1]} CLOSED outside muster: reopen the pull request or archive the run"]
    ship["gh"].prs[PR].update(state="OPEN")
    flush()
    assert not [p for p in runs.load(card).get("problems", []) if p["kind"] == "refused"]
    assert states.stored(card)["name"] == read() == "recommended"
    assert [r["status"] for r in decisions.for_run_card(card, "build")][0] == "open"


def test_a_finished_run_asks_github_every_tenth_minute_after_an_hour(ship, monkeypatch):
    finished_run(ship)
    card = ship["card"]
    with states.lock(card):
        states.write_state(card, since=600 * 1000 - 7200)
    calls = []
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: calls.append(branch) or [])
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000 + 60)
    states.outside(card, states.board())
    assert calls == []
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000)
    states.outside(card, states.board())
    assert len(calls) == 1


def test_a_stopped_run_asks_github_every_tenth_minute(stopped, monkeypatch):
    card = stopped["card"]
    assert release.pr_of(card, runs.load(card)) == PR  # its draft
    with states.lock(card):
        states.write_state(card, since=600 * 1000 - 60)  # inside its first hour
    calls = []
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: calls.append(branch) or [])
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000 + 60)
    states.outside(card, states.board())
    assert calls == []
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000)
    states.outside(card, states.board())
    assert len(calls) == 1


def test_a_closed_pull_request_of_a_stopped_run_is_no_problem(stopped, monkeypatch):
    card = stopped["card"]
    assert release.pr_of(card, runs.load(card)) == PR  # its draft
    number = int(PR.rsplit("/", 1)[-1])
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: [
        {"number": number, "state": "CLOSED", "url": PR}, {"number": number + 5, "state": "OPEN", "url": PR + "5"}])
    monkeypatch.setattr(states.time, "time", lambda: 600 * 1000)
    states.outside(card, states.board())
    assert states.stored(card)["name"] == "stopped"
    assert not [p for p in runs.load(card).get("problems", []) if p["kind"] == "refused"]


def test_a_hand_archive_of_a_stopped_run_is_the_move_to_gone(stopped):
    core.kanban("archive", stopped["card"])
    flush()
    state = states.stored(stopped["card"])
    assert state["name"] == "gone" and state["next"] is None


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


def test_a_closed_pull_request_keeps_the_card_open_for_the_gateway_too(ship, tmp_path, monkeypatch):
    monkeypatch.setattr(gateway, "CHANNEL", SimpleNamespace(durable_prompts=False))  # a gateway that runs has one
    finished_run(ship)
    req = recommend(ship, tmp_path)
    card = ship["card"]
    ship["gh"].prs[PR].update(state="CLOSED")
    flush()
    assert decisions.obsolete(decisions.load(req["id"])) is None
    assert asyncio.run(gateway.obsolete(decisions.load(req["id"]))) is False
    assert decisions.load(req["id"])["status"] == "open"
    assert states.stored(card)["name"] == states.name(states.facts(states.read(card, states.board())), 0)[0] == "recommended"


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
    states.outside(card, states.board())
    [text] = [p["text"] for p in runs.load(card)["problems"] if p["kind"] == "refused"]
    assert f"pull request {number + 5} OPEN" in text and "newer pull request" in text


def test_archiving_a_run_with_a_stuck_move_drops_the_move(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    card = ship["card"]
    with states.lock(card):
        states.write_state(card, next={"to": "merged", "args": {}, "n": 9, "effects": [], "done": [], "tries": states.TRIES,
                                       "error": "boom"})
    core.kanban("archive", card)
    states.outside(card, states.board())
    assert states.stored(card)["name"] == "gone" and states.stored(card)["next"] is None
    assert [p for p in runs.load(card)["problems"] if p["kind"] == "dropped"]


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
    states.outside(card, states.board())
    assert states.stored(card)["name"] == "merged"
    assert not [p for p in runs.load(card).get("problems", []) if p["kind"] == "refused"]
    assert not [r for r in decisions.for_run_card(card, "build") if (r.get("answer") or {}).get("by") == "outside"]


def _read(card):
    return states.name(states.facts(states.read(card, states.board())), 0)[0]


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
    assert states.stored(card)["name"] == _read(card) == "recommended"
    ship["gh"].prs[PR].update(state="OPEN")
    assert tap(ship, "send-back")["status"] == "done"
    assert states.stored(card)["name"] == _read(card) == "revising"


def test_a_merge_tap_on_a_closed_pull_request_is_refused_and_works_after_a_reopen(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    card = ship["card"]
    ship["gh"].prs[PR].update(state="CLOSED")
    req = tap(ship, "merge")
    assert req["status"] == "failed" and "reopen the pull request" in req["outcome"]
    assert len(_open_builds(card)) == 1
    assert states.stored(card)["name"] == _read(card) == "recommended"
    ship["gh"].prs[PR].update(state="OPEN")
    assert tap(ship, "merge")["status"] == "done"
    assert states.stored(card)["name"] == "merged"


def test_a_tap_on_an_archived_run_does_nothing(ship, tmp_path):
    finished_run(ship)
    req = recommend(ship, tmp_path)
    card = ship["card"]
    core.kanban("archive", card)
    flush()
    assert states.stored(card)["name"] == "gone"
    decisions.transition(req["id"], ("open", "stale"), "answered", answer={"action": "merge"})
    decisions.execute(req["id"])
    got = decisions.load(req["id"])
    assert got["status"] == "failed" and "archived" in got["outcome"]
    assert not any(c for c in ship["gh"].calls if "merge" in c)
    assert not _open_builds(card)

"""states.move: one writer of a Sandboxed run's stored state, saved before its effects, finished by the next try."""

import time

import pytest

import muster.adhoc as adhoc
import muster.config as config
import muster.core as core
import muster.decisions as decisions
import muster.effects as effects
import muster.launcher as launcher
import muster.progress as progress
import muster.runs as runs
import muster.states as states
import muster.status as status
from tests import steps
from tests.test_runs import CARD, RUN, machine  # noqa: F401 - fixture

REAL = states.notify  # the fixture state_problems replaces it per test


class Died(BaseException):
    """A killed process: no except Exception catches it."""


SEEN = []  # (effect, the next it read from run.json, n)
PLAN = {}  # effect name -> what it does on its next calls: "die", "raise", or nothing


def act(name, args, n):
    SEEN.append((name, runs.load(CARD)["state"].get("next") if isinstance(runs.load(CARD).get("state"), dict) else None, n))
    todo = PLAN.get(name) or []
    what = todo.pop(0) if todo else None
    if what == "die":
        raise Died
    if what == "raise":
        raise RuntimeError("gh down")


@effects.effect("checked")
def checked_step(card, args, n):
    act("checked_step", args, n)


@effects.effect("once")
def once_step(card, args, n):
    act("once_step", args, n)


TWO = ("checked_step", "once_step")


@pytest.fixture
def run(machine):
    SEEN.clear()
    PLAN.clear()
    with steps.lock(CARD):
        runs.create(CARD, states.start(CARD, {**RUN, "role": "coder"}))
    return machine


def stored():
    return runs.load(CARD)["state"]


def problems(kind=None):
    return [p for p in runs.load(CARD).get("problems", []) if kind in (None, p["kind"])]


def test_a_legal_move_saves_next_before_its_first_effect(run):
    assert states.move(CARD, "working", {"a": 1}, TWO) is True
    (_, first, n), (_, second, _) = SEEN
    assert first["to"] == "working" and first["args"] == {"a": 1} and first["n"] == n == 1 and first["done"] == []
    assert second["done"] == ["checked_step", "once_step"]
    got = stored()
    assert got["name"] == "working" and got["count"] == 1 and got["next"] is None


def test_a_move_not_in_moves_is_refused_and_changes_nothing_else(run):
    before = stored()
    assert states.move(CARD, "merged", {}, TWO) is False
    assert SEEN == [] and stored() == before
    assert [p["text"] for p in problems("refused")] == ["launching > merged"]


def test_a_killed_checked_effect_runs_again_on_finish(run):
    PLAN["checked_step"] = ["die"]
    with pytest.raises(Died):
        states.move(CARD, "working", {}, TWO)
    assert stored()["next"]["done"] == []
    assert states.finish(CARD) is True
    assert [s[0] for s in SEEN] == ["checked_step", "checked_step", "once_step"]
    assert stored()["name"] == "working" and stored()["next"] is None


def test_a_killed_once_effect_is_not_run_again_and_is_a_lost_problem(run):
    PLAN["once_step"] = ["die"]
    with pytest.raises(Died):
        states.move(CARD, "working", {"x": 2}, TWO)
    assert stored()["next"]["inflight"] == "once_step"
    assert states.finish(CARD) is True
    assert [s[0] for s in SEEN] == ["checked_step", "once_step"]
    [lost] = problems("lost")
    assert lost["redo"] == {"effect": "once_step", "args": {"x": 2}, "n": 1}
    assert stored()["name"] == "working"
    assert adhoc.recover(CARD, resend=True) == 0  # (n) the human asks for it again
    assert [s[0] for s in SEEN][-1] == "once_step" and len(SEEN) == 3 and problems("lost") == []


def test_five_failures_stop_the_replay_until_recover(run):
    PLAN["checked_step"] = ["raise"] * 5
    assert states.move(CARD, "working", {}, TWO) is False
    for _ in range(4):
        assert states.finish(CARD) is False
    assert stored()["next"]["tries"] == 5 and stored()["next"]["error"] == "checked_step: gh down"
    assert len(problems("failing")) == 1
    calls = len(SEEN)
    assert states.finish(CARD) is False and len(SEEN) == calls
    assert adhoc.recover(CARD) == 0
    assert stored()["name"] == "working" and stored()["next"] is None and problems("failing") == []


def test_a_difference_is_told_only_when_it_lasts(run, monkeypatch):
    monkeypatch.setattr(states, "SETTLE", 120)  # conftest makes it 0
    monkeypatch.setattr(states, "notify", REAL)
    # recommended needs a build request, and the run has none
    states.write_state(CARD, name="recommended", since=time.time(), next=None)  # just moved: its writes may still be landing
    states.sweep()
    assert problems("differs") == []
    states.write_state(CARD, since=time.time() - 120)
    outbox = runs.run_dir(CARD) / "outbox"
    outbox.mkdir()
    (outbox / "1.json").write_text("{}")  # a hook's event waits to be drained
    states.sweep()
    assert problems("differs") == []
    (outbox / "1.json").unlink()
    progress.touch(CARD, "beat")  # an agent at work keeps the records young: the state's own age counts
    states.sweep()
    assert [p["kind"] for p in problems("differs")] == ["differs"]


def test_a_retry_of_the_cut_off_move_finishes_it_and_asks_nothing_more(run):
    PLAN["once_step"] = ["die"]
    with pytest.raises(Died):
        states.move(CARD, "working", {}, TWO)
    assert states.move(CARD, "working", {}, ("checked_step",)) is True
    assert stored()["name"] == "working" and stored()["count"] == 1 and problems("refused") == []


def test_every_outside_call_of_an_effect_has_the_designs_60_s():
    seen = []
    assert core.LIMIT.get() is None

    @effects.effect("checked")
    def calls_out(card, args, n):
        seen.append(core.LIMIT.get())

    effects.EFFECTS["calls_out"][1]("c", {}, 0)
    assert seen == [60] and core.LIMIT.get() is None
    with core.limited(0.2), pytest.raises(core.CommandError, match="no answer in 0.2 s"):
        core.run(["sleep", "3"])


def test_a_move_while_an_earlier_one_fails_leaves_next_as_it_was(run):
    PLAN["checked_step"] = ["raise", "raise"]
    assert states.move(CARD, "working", {}, TWO) is False
    before = stored()["next"]
    assert states.move(CARD, "asking", {}, ()) is False
    assert stored()["next"] == {**before, "tries": 2, "error": "checked_step: gh down"}
    assert stored()["name"] == "launching"


def test_an_archive_drops_a_stuck_move(run):
    PLAN["checked_step"] = ["raise"] * 9
    states.move(CARD, "working", {}, TWO)
    assert states.move(CARD, "gone", {}, ()) is True
    assert stored()["name"] == "gone" and stored()["next"] is None
    [dropped] = problems("dropped")
    assert dropped["text"] == "move 1 to working dropped for gone: checked_step: gh down"


def test_a_run_with_no_stored_state_runs_its_effects_unrecorded(run):
    with steps.lock(CARD):
        runs.save_key(CARD, "state", "working")  # an old run's launch outcome string counts as none
    assert states.move(CARD, "merged", {}, TWO) is None
    assert [(s[0], s[2]) for s in SEEN] == [("checked_step", 0), ("once_step", 0)]
    assert runs.load(CARD)["state"] == "working"


def test_a_move_inside_the_runs_launch_lock_works(run):
    with launcher.launch_lock(runs.run_dir(CARD)):
        assert states.move(CARD, "working", {}, TWO) is True


def test_a_move_made_request_id_is_16_hex_and_the_same_on_a_replay():
    import muster.inbox as inbox
    rid = decisions.move_rid(CARD, 3)
    assert inbox.ID.fullmatch(rid) and rid == decisions.move_rid(CARD, 3) and rid != decisions.move_rid(CARD, 4)


def test_a_request_with_a_given_id_is_made_once():
    one = decisions.create("question", CARD, rid="c-m1", text="a")
    two = decisions.create("question", CARD, rid="c-m1", text="b")
    assert one == two and two["text"] == "a" and len(list(decisions.root().glob("c-m1*.json"))) == 1


def test_a_request_with_a_given_id_is_found_in_the_archive_too():
    one = decisions.create("question", CARD, rid="c-m2", text="a")
    decisions.transition(one["id"], ("open",), "done")
    two = decisions.create("question", CARD, rid="c-m2", text="b")
    assert two["status"] == "done" and two["text"] == "a" and not (decisions.root() / "c-m2.json").exists()


def test_status_lists_run_problems(standalone_home):
    config.load_file()
    from tests.test_status import adhoc_run

    adhoc_run(CARD, role="coder")
    with steps.lock(CARD):
        runs.save_key(CARD, "state", {"name": "launching", "since": 0, "count": 0, "next": None})
    states.move(CARD, "merged")
    got = status.snapshot()
    [p] = got["problems"]
    assert p["card"] == CARD and p["kind"] == "refused" and p["text"] == "launching > merged" and p["at"]
    [row] = got["runs"]
    assert [q["kind"] for q in row["problems"]] == ["refused"]


def test_status_prints_a_runs_rows_without_what(standalone_home):
    config.load_file()
    from tests.test_status import adhoc_run

    adhoc_run(CARD, role="coder")
    with steps.lock(CARD):
        runs.save_key(CARD, "state", {"name": "launching", "since": 0, "count": 0, "next": None})
    states.failed(CARD, "gh tick", "boom", "do x", tries=1)
    assert [p["what"] for p in runs.load(CARD)["problems"]] == ["gh tick"]  # saved
    [row] = status.snapshot()["runs"]
    assert [sorted(p) for p in row["problems"]] == [["at", "key", "kind", "text"]]  # what is not printed


def test_every_effect_has_a_kind():
    assert all(kind in ("checked", "once") for kind, _ in effects.EFFECTS.values())
    with pytest.raises(ValueError):
        effects.effect("checked")(checked_step)


def test_a_move_on_a_card_with_no_run_json_runs_its_effects_unrecorded(run):
    assert states.move("t_intake", "working", {}, TWO) is None
    assert [(s[0], s[2]) for s in SEEN] == [("checked_step", 0), ("once_step", 0)]
    assert not runs.run_dir("t_intake").exists()


def test_two_cut_off_moves_are_two_lost_problems_and_resend_does_both(run):
    PLAN["once_step"] = ["die", "die"]
    for to in ("working", "working"):
        with pytest.raises(Died):
            states.move(CARD, to, {"to": to}, TWO)
        assert states.finish(CARD) is True
    assert [p["redo"]["n"] for p in problems("lost")] == [1, 2]
    assert adhoc.recover(CARD, resend=True) == 0
    assert [(s[0], s[2]) for s in SEEN][-2:] == [("once_step", 1), ("once_step", 2)] and problems("lost") == []


def test_resend_reports_and_resends_a_once_effect_cut_off_before_any_finish(run):
    PLAN["once_step"] = ["die"]
    with pytest.raises(Died):
        states.move(CARD, "working", {}, TWO)
    assert adhoc.recover(CARD, resend=True) == 0
    assert [s[0] for s in SEEN] == ["checked_step", "once_step", "once_step"]
    assert problems("lost") == [] and stored()["name"] == "working"


def test_a_cleared_problem_is_told_again(run):
    states.problem(CARD, "refused", "x")
    states.problem(CARD, "refused", "x")
    assert len(problems("refused")) == 1 and "problem:refused:x" in states.told(CARD)
    states.clear(CARD, "refused")
    assert "problem:refused:x" not in states.told(CARD)
    states.problem(CARD, "refused", "x")
    assert len(problems("refused")) == 1 and "problem:refused:x" in states.told(CARD)


PENDING = {"to": "working", "args": {}, "n": 1, "effects": ["checked_step"], "done": [], "tries": 0, "error": None}


def test_the_flush_finishes_a_cut_off_move_of_a_role_run(run):
    states.write_state(CARD, name="launching", next=PENDING)
    runs.flush()
    assert stored()["name"] == "working" and stored()["next"] is None and SEEN[0][0] == "checked_step"


def test_the_flush_finishes_a_cut_off_move_of_a_closed_run(run):
    with steps.lock(CARD):
        runs.patch(CARD, closed=True)
    states.write_state(CARD, name="launching", next=PENDING)
    runs.flush()
    assert stored()["name"] == "working" and stored()["next"] is None


def test_the_flush_moves_a_run_stored_launching_after_its_launch_was_saved(run):
    assert stored()["name"] == "launching" and runs.load(CARD)["launched"] and stored()["next"] is None
    runs.flush()
    assert stored()["name"] == "working" and stored()["count"] == 1
    assert states.move(CARD, "stopped") is True  # a later stop is no longer refused


def test_the_sweep_tells_a_difference_and_clears_it_when_the_records_agree(run, monkeypatch):
    monkeypatch.setattr(states, "notify", REAL)
    monkeypatch.setattr(states, "live", lambda *a: False)
    states.write_state(CARD, name="recommended", since=0, next=None)  # no build request
    states.sweep()
    [told] = problems("differs")
    assert "Stored recommended" in told["text"]
    states.write_state(CARD, name="finished-skipped")  # a role run is never this: the name changed, the records still do not fit
    states.sweep()
    [told] = problems("differs")  # one row: the older one ended
    assert "Stored finished-skipped" in told["text"]
    states.write_state(CARD, name="working", next=None)
    states.sweep()
    assert problems("differs") == []
    states.write_state(CARD, name="gone", next=None)  # an end state is not compared
    states.sweep()
    assert problems("differs") == []


@pytest.mark.parametrize("name", ["gone", "working"])
def test_the_release_pass_leaves_a_run_whose_move_is_not_legal(run, name):
    from muster import release
    states.write_state(CARD, name=name, next=None)
    release.follow_states({"repo": "o/r", "changes": [{"card": CARD, "state": "merged"}]})
    assert stored()["name"] == name and problems() == []


def test_the_release_pass_still_moves_a_run_whose_move_is_legal(run):
    from muster import release
    states.write_state(CARD, name="merged", next=None)
    release.follow_states({"repo": "o/r", "changes": [{"card": CARD, "state": "deploying"}]})
    assert stored()["name"] == "releasing"


@pytest.mark.parametrize("name", ["merged", "not-released"])
@pytest.mark.parametrize("state", ["live", "not-live"])
def test_a_run_enrolled_after_its_deploy_ended_goes_on_to_the_state_of_its_change(run, state, name):
    from muster import release
    states.write_state(CARD, name=name, next=None)
    release.follow_states({"repo": "o/r", "changes": [{"card": CARD, "state": state}]})
    assert stored()["name"] == state and problems() == []

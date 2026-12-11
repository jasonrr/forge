"""fail-forever walk: when an outside command never works, is the human told?

Each probe makes one outside command fail on every call, then runs muster's own pass 10 times in standalone muster (the
files backend, no chat channel). It then asks two things:

1. the human can see it: the picture `muster status --json` prints (status.snapshot) has a request, a blocked row or a
   run problem that names the failure; and
2. the failing command ran fewer than 10 times, or the row of 1 exists. A retry with a notice is fine; a silent retry
   for ever is the fault.

The pass is runs.flush for a run, cleanup.cleanup (five minutes apart, as cron runs it) for a worktree, and intake.tick
for a hold. The passes run back to back: a state's own time limit (states.STATES, 10 min or more) never passes here.
A probe that shows a fault is xfail(strict, raises=AssertionError): it fails the day the fault is fixed. Its setup is
in a fixture, so a broken setup is an error and never reads as the fault.

This walk had no network, so the texts of issues #255, #258, #300, #392 and #436 could not be read. #382 and #384 are
named in the code beside the line that fails (pipeline.py, decisions.py, and the decision
docs/decisions/2026-12-07-one-run-state.md). A fault that is not shown to match one of those two is "new" here. Before
you open a new issue for it, compare it with the five issues above.

What each probe saw, in 10 passes:
- tick, accept plan, conclude, unfixed findings: gh is called on each of the 10 flushes. Each failure is only logged.
  The run reads "working" with no problem.
- send-back: the Send tap fails once. Muster then opens a new "Send this to the agent?" request, and nothing retries it.
  But the request does not say that the agent's session is gone, so each new Send tap fails the same way.
- herdr-core removal: the removal fails once. The quiet clock then starts again, so it is tried again about each 30 min.
  Each failure is only logged.
- orphan, open-agent: the state check posts its notice card once. That card is "done", and status lists no done notice.
  The orphan has no run.json and the open agent's run card is archived, so status has no run row for either.
- hold reminder: the read-back of each reminder card fails once. The next tick finds that card by its key. It is
  blocked, so status shows it as a blocked row.

| probe                                   | result | issue                                     |
|-----------------------------------------|--------|-------------------------------------------|
| test_gh_fails_in_tick                   | holds  | #382                                      |
| test_gh_fails_in_accept_plan            | holds  | #382                                      |
| test_gh_fails_in_conclude               | holds  | #382                                      |
| test_gh_fails_while_unfixed_findings_are_filed | holds  | new (same shape as #382, in file_unfixed) |
| test_send_back_to_a_gone_agent          | holds  | #384                                      |
| test_herdr_core_worktree_removal_fails  | holds  | new                                       |
| test_orphan_notice_in_standalone        | holds  | new (the orphan itself is #380)           |
| test_open_agent_notice_in_standalone    | holds  | new                                       |
| test_hold_reminder_read_back_fails      | holds  | none                                      |

Fixed by docs/decisions/2026-12-11-a-failure-that-repeats-tells-the-human.md: seen() also reads the top-level problems list of status.
The conclude probe's note above was wrong: its old setup never reached publish.ready (0 calls); its fixture now checks
that gh was called, as ticking and accepting do.
"""
import argparse
import json
import os
import time

import pytest

import muster.config as config
import muster.core as core
import muster.publish as publish
import muster.runs as runs
import muster.states as states
import muster.status as status
from tests.test_cleanup_herdr_core import world  # noqa: F401 - fixture
from tests.test_hold import fake  # noqa: F401 - fixture
from tests.test_pipeline_branch import br, passing, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_design import dz, env, planned  # noqa: F401 - dz, env are fixtures
from tests.test_pipeline_loop import findings, pipe, settle, state, to_review  # noqa: F401 - pipe is a fixture
from tests.test_pipeline_unfixed import at_the_limit, issues  # noqa: F401 - issues is a fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures
from tests.test_state_walk import at, finished_run, recommend, ship, tap  # noqa: F401 - ship is a fixture

FLUSHES = 10
REAL_NOTIFY = states.notify  # conftest's state_problems replaces it in each test


@pytest.fixture(autouse=True)
def files_backend(standalone_home):
    """Standalone muster: the files backend, no chat channel. Autouse, so it is on before any run is launched."""
    config.load_file()
    return standalone_home


class Fails:
    """An outside command that fails on every call, with words the human must be shown."""

    def __init__(self, words, command="gh"):
        self.words, self.command, self.calls = words, command, 0

    def __call__(self, *a, **k):
        self.calls += 1
        raise core.CommandError(f"{self.command}: exit 1\n{self.words}")


def flush():
    for _ in range(FLUSHES):
        runs.flush(argparse.Namespace(once=True))


def seen(card, words):
    """Whether status.snapshot shows the human a request, a blocked row or a run problem with these words."""
    snap = status.snapshot()
    shown = [json.dumps(snap["requests"]), json.dumps(snap["blocked"])]
    shown += [r["problem"] or "" for r in snap["runs"] if r["card"] == card]
    shown += [p["text"] or "" for p in snap["problems"] if p["card"] == card]
    return any(words in text for text in shown)


def told(card, words, calls):
    """The two checks of the walk."""
    visible = seen(card, words)
    assert visible, f"status shows nothing about {words!r}; the command ran {calls} times in {FLUSHES} passes"
    assert calls < FLUSHES or visible, calls


# -- gh in the pipeline ----------------------------------------------------------------------------------------------

@pytest.fixture
def ticking(pipe, monkeypatch):
    """Task 1's review passed; gh cannot write the pull request body, so the tick fails."""
    to_review(pipe)
    findings(pipe)
    gh = pipe["gh"] = Fails("HTTP 502 tick-body")
    monkeypatch.setattr(publish, "set_body", gh)
    settle(pipe)
    if state(pipe)["step"] != "review" or not gh.calls:
        raise RuntimeError(f"the setup did not reach a failing tick: {state(pipe)['step']} {gh.calls}")
    at(pipe["card"], "working")
    gh.calls = 0
    return pipe


def test_gh_fails_in_tick(ticking):
    flush()
    told(ticking["card"], ticking["gh"].words, ticking["gh"].calls)


@pytest.fixture
def accepting(dz, monkeypatch):
    """The plan review passed; gh cannot write the pull request body, so the accept fails."""
    planned(dz)
    gh = dz["gh"] = Fails("HTTP 502 accept-body")
    monkeypatch.setattr(publish, "set_body", gh)
    from tests.test_pipeline_design import reviewed

    reviewed(dz, (), ())
    if state(dz)["step"] != "plan-review" or not gh.calls:
        raise RuntimeError(f"the setup did not reach a failing accept: {state(dz)['step']} {gh.calls}")
    at(dz["card"], "working")
    gh.calls = 0
    return dz


def test_gh_fails_in_accept_plan(accepting):
    flush()
    told(accepting["card"], accepting["gh"].words, accepting["gh"].calls)


@pytest.fixture
def concluding(br, monkeypatch):
    """Every task and the branch review passed; gh cannot mark the pull request ready."""
    to_conclude(br)
    gh = br["gh"] = Fails("HTTP 502 pr-ready")
    monkeypatch.setattr(publish, "ready", gh)
    passing(br)
    settle(br)
    if state(br)["step"] != "conclude" or not gh.calls:
        raise RuntimeError(f"the setup did not reach a failing ready: {state(br)['step']} {gh.calls}")
    at(br["card"], "working")
    gh.calls = 0
    return br


def test_gh_fails_in_conclude(concluding):
    flush()
    told(concluding["card"], concluding["gh"].words, concluding["gh"].calls)


@pytest.fixture
def unfixed(pipe, issues, monkeypatch):
    """Task 1 reached its round limit with a p2: the findings went into an issue, and gh cannot post the pull request
    comment that links it."""
    gh = pipe["gh"] = Fails("HTTP 502 unfixed-comment")
    monkeypatch.setattr(publish, "comment", gh)
    at_the_limit(pipe, "p2")
    if len(issues) != 1 or state(pipe)["tasks"][0]["state"] != "pending" or not gh.calls:
        raise RuntimeError(f"the setup did not file the findings: {issues} {state(pipe)['tasks'][0]}")
    at(pipe["card"], "working")
    gh.calls = 0
    return pipe


def test_gh_fails_while_unfixed_findings_are_filed(unfixed):
    flush()
    told(unfixed["card"], unfixed["gh"].words, unfixed["gh"].calls)


# -- a send-back to an agent whose session is gone ---------------------------------------------------------------------

@pytest.fixture
def sending(ship, tmp_path, monkeypatch):
    """A finished run recommended for a send-back, and its agent's session is gone. The human taps Send back."""
    import muster.decisions as decisions

    finished_run(ship)
    recommend(ship, tmp_path, "send-back", feedback="Rename x.")
    pane = runs.load(ship["card"])["pane"]
    ship["world"].agents.pop(pane)
    real, typed = decisions.type_prompt, []

    def type_prompt(rid, run, text):
        why = real(rid, run, text)
        typed.append(why)
        return why
    monkeypatch.setattr(decisions, "type_prompt", type_prompt)
    req = tap(ship, "send-back")
    if not typed or "gone" not in (typed[0] or ""):
        raise RuntimeError(f"the setup did not reach a send-back to a gone session: {typed} {req.get('status')}")
    if not [r for r in decisions.for_run_card(ship["card"], "feedback") if r["status"] == "open"]:
        raise RuntimeError("the setup did not reopen the send-back as a request")
    ship["typed"] = typed
    typed.clear()
    return ship


def test_send_back_to_a_gone_agent(sending):
    flush()
    told(sending["card"], "session is gone", len(sending["typed"]))


# -- a worktree removal that cannot succeed (herdr-core) ---------------------------------------------------------------

@pytest.fixture
def removing(request, tmp_path, monkeypatch):
    """test_cleanup_herdr_core's merged, quiet issue worktree, and herdr-core's `git worktree remove` fails each time."""
    import muster.cleanup as cleanup
    from tests.test_cleanup import REPO

    clone = tmp_path / "clone"
    clone.mkdir()
    monkeypatch.setitem(config.settings, "repos", [*config.settings["repos"], f"{REPO}={clone}"])
    cleanup.lock_path().parent.mkdir(parents=True, exist_ok=True)
    world = request.getfixturevalue("world")
    os.makedirs(world.path)  # the worktree stays on disk, as a failed removal leaves it
    gh, inner = Fails("fatal: cannot remove the worktree: busy", "sh -c git worktree remove"), world.run

    def run(argv, env=None, timeout=300):
        if argv[:2] == ["sh", "-c"] and "worktree remove" in argv[2]:
            world.calls.append(argv)
            return gh(argv)
        return inner(argv, env)
    monkeypatch.setattr(core, "run", run)
    world.gh = gh
    return world


def test_herdr_core_worktree_removal_fails(removing):
    from tests.test_cleanup import window

    window(removing, runs=FLUSHES - 1)
    told(removing.card["card"], removing.gh.words, removing.gh.calls)


# -- the state check's notices in standalone muster ----------------------------------------------------------------------

def posts(monkeypatch):
    """The real notice (conftest's state_problems replaces it), counted: each call of cards.post it makes."""
    import muster.cards as cards

    made, real = [], cards.post
    monkeypatch.setattr(states, "notify", REAL_NOTIFY)
    monkeypatch.setattr(cards, "post", lambda *a, **k: made.append(a) or real(*a, **k))
    return made


@pytest.fixture
def orphan(board, clone, srt, tmp_path, monkeypatch):
    """A --plan launch whose write of run.json fails (a full disk), with the pipeline.json the old code saved before it
    (#380): run.json now holds the steps record, so only a run folder from before can still be an orphan."""
    import muster.adhoc as adhoc
    from tests.test_pipeline_loop import PLAN, fakes

    p = fakes(board, srt, monkeypatch)
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN)
    real = core.save_json

    def save_json(path, data):
        if path.name == "run.json":
            raise OSError(28, "No space left on device")
        return real(path, data)
    monkeypatch.setattr(core, "save_json", save_json)
    try:
        adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan))
    except OSError:
        pass
    monkeypatch.setattr(core, "save_json", real)
    [p["card"]] = [d.name for d in runs.runs_dir().iterdir() if d.is_dir()]
    core.save_json(runs.run_dir(p["card"]) / "pipeline.json", {"step": "coder", "tasks": []})  # the old code's write
    if (runs.run_dir(p["card"]) / "run.json").exists():
        raise RuntimeError("the setup saved run.json")
    p["posts"] = posts(monkeypatch)
    return p


def test_orphan_notice_in_standalone(orphan):
    flush()
    if [a[2] for a in orphan["posts"]] != [f"state:{orphan['card']}:orphan"]:  # the check found it, once
        raise RuntimeError(f"the state check did not post the orphan notice once: {orphan['posts']}")
    told(orphan["card"], "no run record", len(orphan["posts"]))


@pytest.fixture
def open_agent(pipe, monkeypatch):
    """A run at work whose run card the human archives by hand while its coder still works."""
    from tests.test_pipeline_loop import agents

    agents(pipe, "working")
    at(pipe["card"], "working")
    core.kanban("archive", pipe["card"])
    if states.check(pipe["card"], states.board(), 0, confirm=False)[0] != "gone":
        raise RuntimeError("the setup did not archive the run card")
    pipe["posts"] = posts(monkeypatch)
    return pipe


def test_open_agent_notice_in_standalone(open_agent):
    flush()
    if [a[2] for a in open_agent["posts"] if a[2].startswith("state:")] != [f"state:{open_agent['card']}:open-agent"]:  # once
        raise RuntimeError(f"the state check did not post the open-agent notice once: {open_agent['posts']}")
    told(open_agent["card"], "an agent is still open", len(open_agent["posts"]))


def rows(card, kind):
    return [p for p in status.snapshot()["problems"] if p["card"] == card and p["kind"] == kind]


def test_orphan_row_ends_with_the_orphan(orphan):
    states.sweep()
    assert rows(orphan["card"], "orphan")
    core.save_json(runs.run_dir(orphan["card"]) / "run.json", {"pipeline": True, "repo": "r"})
    states.sweep()
    assert not rows(orphan["card"], "orphan")


def test_open_agent_row_ends_when_the_agent_stops(open_agent):
    from tests.test_pipeline_loop import agents

    states.sweep()
    assert rows(open_agent["card"], "open-agent")
    agents(open_agent, "idle")
    states.sweep()
    assert not rows(open_agent["card"], "open-agent")


def test_open_agent_row_does_not_flap(open_agent, monkeypatch):
    monkeypatch.setattr(states, "SETTLE", 120)
    card = open_agent["card"]
    states.record_problem(card, "open-agent", "x", key=f"state:{card}:open-agent")
    states.sweep(now=time.time() + 10)
    assert rows(card, "open-agent")


# -- a hold reminder whose read-back fails ---------------------------------------------------------------------------------

@pytest.fixture
def holding(request, monkeypatch):
    """test_hold's incident on the files backend: #494 and #495 are held as duplicates of #493, and 24 h on each hold
    posts its one reminder. The read-back of a reminder card (kanban show) fails each time."""
    import muster.hold as hold
    import muster.intake as intake
    from tests.test_hold import tick

    monkeypatch.setattr(intake, "sandboxed", lambda: False)  # test_hold's old_route: the old builder
    fake = request.getfixturevalue("fake")
    made, real = {}, core.kanban  # the reminder's idempotency key -> the card ids its creates returned
    fake.readback = Fails("database is locked", "kanban show")

    def kanban(*args):
        if args[0] == "show" and any(args[1] in ids for ids in made.values()):
            return fake.readback()
        out = real(*args)
        if args[0] == "create" and (key := args[args.index("--idempotency-key") + 1]).startswith("muster-hold-reminder:"):
            made.setdefault(key, set()).add(json.loads(out)["id"])
        return out
    monkeypatch.setattr(core, "kanban", kanban)
    fake.tick, fake.reminders = tick, made
    fake.tick()
    # 24 h later: the hold reminds whether #493's agent is gone or only silent (its launch in the fake world can go
    # either way), so every later tick has a reminder to post
    later = hold.clock() + hold.REMIND_AFTER
    monkeypatch.setattr(hold, "clock", lambda: later)
    return fake


def test_hold_reminder_read_back_fails(holding):
    for _ in range(FLUSHES):
        holding.tick()
    assert holding.readback.calls >= 1  # a reminder was posted and its read-back failed
    assert holding.reminders and all(len(ids) == 1 for ids in holding.reminders.values()), holding.reminders  # one each
    for ids in holding.reminders.values():
        told(next(iter(ids)), "This is the only reminder", holding.readback.calls)


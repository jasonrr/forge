"""No code reads the run card of a Sandboxed run (docs/decisions/2026-12-12-one-run-record-no-cards.md, pull request 2)."""
import importlib
import importlib.util
import inspect
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]


def source(module, name=None):
    """The source of muster.<module>, or of one function of it."""
    mod = importlib.import_module(f"muster.{module}")
    return inspect.getsource(getattr(mod, name) if name else mod)


def test_a_test_must_store_its_runs_state():
    from tests import stored

    assert callable(stored.put)
    assert "stateless" in (ROOT / "tests" / "conftest.py").read_text()


def test_the_state_table_has_no_card_fact():
    from muster import states

    assert "card" not in states.FACTS and "card" not in states.WORDS
    assert all("card" not in mix for state in states.STATES for mix in state["when"])
    assert has("states", "name", "truth", "adopt", "HELD") == []
    assert has("pipeline", "repair") == []
    assert "board" not in inspect.signature(states.check).parameters
    assert "board" not in inspect.signature(states.read).parameters
    assert "NO_STATE" not in (ROOT / "tests" / "conftest.py").read_text()


def test_the_stored_state_must_fit_the_records():
    from muster import states

    working = {"kind": "R", "launched": "yes", "step": "none", "ask": "no", "build": "none", "revising": "no",
               "change": "none", "review": "none"}
    assert states.fits("working", working)
    assert states.fits("gone", working)  # gone asks nothing of the records
    assert not states.fits("recommended", working)  # recommended needs a build request
    assert not states.fits("working", {**working, "step": "a step no table knows"})
    assert not states.fits("no such state", working)
    assert states.placed("working", working, 0) == ("session", None)
    assert states.placed("working", working, 900) == ("session", "stuck")
    assert states.placed("recommended", working, 0) == ("human", "differs")
    assert states.placed("gone", working, 10 ** 9) == (None, None)  # an end state is not compared
    assert states.placed("no such state", working, 0) == (None, None)


def test_standing_and_the_block_exist():
    assert has("states", "standing", "standing_of", "block", "blocked", "carry") == [
        "standing", "standing_of", "block", "blocked", "carry"]
    assert "states.block(" in source("effects", "set_blocked")
    assert "kanban(\"complete\"" not in source("effects", "set_blocked") and "kanban(\"block\"" not in source("effects", "set_blocked")


def test_the_hook_path_and_recover_read_no_run_card():
    for name in ("end_wait", "close_note_wait", "deliver", "reconcile", "revised", "stall", "answer_blocked"):
        assert "events.status(" not in source("adhoc", name), name
    assert "status(link" not in source("events", "open_wait")
    assert "status(card)" not in source("events", "blocked")
    assert "card_status(" not in source("launcher", "recoverable")
    assert "block_kind(" not in source("launcher", "recoverable") + source("launcher", "report_failure")
    assert "states.standing(" in source("launcher", "report_failure")  # an intake record's card gets nothing


def test_the_flush_the_release_pass_and_the_lists_read_no_run_card():
    assert "events.status(" not in source("pipeline", "advance")
    assert "events.status(" not in source("conflicts", "notice") + source("conflicts", "over")
    assert "events.status(" not in source("runs", "closed")
    assert "events.status(" not in source("intake", "issue_run")
    assert "states.standing(" in source("intake", "issue_card")
    assert "status.cards(" not in source("release", "discover")
    assert 'status == "done"' not in source("inbox", "reviews")
    assert "states.blocked(" in source("inbox", "blocked")
    assert has("status", "run_problems") == ["run_problems"]


def test_archive_is_a_command():
    from muster import cli

    assert cli.SUBCOMMANDS["archive"] == ("inbox", "archive")
    assert "archive(" in source("inbox", "card_cmd")
    assert list(inspect.signature(importlib.import_module("muster.states").outside).parameters) == ["card"]


def test_a_cleanup_warning_is_a_request():
    """Point 5 of the design: the answer to a cleanup warning is a request's, read by cleanup, not the archive of a
    card, and no card is written beside it."""
    assert has("cleanup", "ask", "kept", "answered") == ["ask", "kept", "answered"]
    assert has("cleanup", "escalate", "unsent", "ASK_LINE") == []
    assert "decisions.create(" in source("cleanup", "ask")
    assert "kept(" in source("cleanup", "step") and has("cleanup", "overdue", "resolved") == []
    assert "cleanup" in source("inbox", "answer") and "end_run(" in source("cleanup", "answered")


def test_cleanup_reads_the_stored_state_and_has_no_issue_worktree_part():
    """Pull request 2 of docs/decisions/2026-12-12-one-run-record-no-cards.md: cleanup reads no run card (point 5), and
    the part that only an issue worktree reached is deleted (point 9)."""
    assert not has("cleanup", "run_card_status", "intake_link", "closure", "card_of", "run_card_of", "retire")
    code = source("cleanup")
    for word in ("events.status", '"show"', "CARD_FILE", "branch_prefix", "intake_dir", "launch.json", "stranded",
                 "Closes #", '"issue"'):
        assert word not in code, word
    assert "states.standing(" in source("cleanup", "coding") and "states.standing(" in source("cleanup", "settle")
    assert '"done"' not in source("runs", "ended") and '"ended"' in source("runs", "ended")


def test_the_review_list_reads_no_card():
    from muster import inbox

    assert not inspect.signature(inbox.reviews).parameters
    code = source("inbox", "reviews")
    assert "review_key" not in code and "startswith" not in code and "review_due" in code
    assert "review_due" in source("effects", "post_review") and "review_due" in source("decisions", "review_card")
    assert "review_due" in source("effects", "end_reviews")  # the review that is due ends


def test_the_intake_reads_no_card_status():
    code = source("intake", "waiting") + source("intake", "start_failed") + source("intake", "intake")
    assert "card_status(" not in code and 'get("status")' not in code
    assert "start_failure(" in source("intake", "intake") and "cued" in source("intake", "waiting")
    assert "FAILED" in source("inbox", "archive")


def test_the_blocked_list_and_the_activation_come_from_records():
    from muster import cli

    assert cli.SUBCOMMANDS["activated"] == ("decisions", "activated")
    assert has("decisions", "activated", "activation_reason") == ["activated", "activation_reason"]
    assert "kanban" not in source("decisions", "activated") and "cards.post" not in source("decisions", "handoff")
    assert 'states.keep(run_card, "activation"' in source("decisions") and "save_key(" not in source("decisions")
    code = source("inbox", "blocked")
    assert "activation_reason(" in code and "start_failure(" in code
    assert "in waits" not in code and "decisions.waits()" in code and "wait_card" not in code


def test_the_open_cards_are_carried_once():
    assert has("carries", "carry", "CARRIED") == ["carry", "CARRIED"]
    assert "carries.carry()" in source("runs", "flush")
    assert importlib.util.find_spec("muster.cards") is None


def test_a_wait_is_a_request():
    from muster import events

    assert has("decisions", "WAIT", "OPENED", "wait", "waits") == ["WAIT", "OPENED", "wait", "waits"]
    assert list(inspect.signature(events.open_wait).parameters) == ["link", "detail", "key", "opened", "ask"]
    assert list(inspect.signature(events.close_wait).parameters) == ["run_card", "event"]
    assert has("events", "STALE_CLAIM", "copy_wait", "drop_card") == [] and has("adhoc", "wait_copy") == []
    assert "decisions.wait(card)" in source("events", "moved") and '"card"' not in source("events", "moved")
    assert "O_EXCL" not in source("events", "open_wait")  # no claim by a file: the request is the claim
    assert "decisions.WAIT" in source("inbox", "answer") and "decisions.WAIT" in source("cleanup", "owner_free")
    assert '"close_wait"' in source("cleanup", "retired")
    assert has("adhoc", "wait_says") == [] and has("adhoc", "opened") == ["opened"]
    assert "kanban" not in source("adhoc", "opened") and "kanban" not in source("conflicts", "tell")
    for module, name in (("adhoc", "close_note_wait"), ("adhoc", "revised"), ("decisions", "rereview"), ("conflicts", "tell")):
        assert "wait_says" not in source(module, name), (module, name)
    for module in ("adhoc", "states", "bridge", "conflicts", "pipeline", "decisions", "effects"):
        assert "WAIT_KIND" not in source(module) and "wait_card(" not in source(module), module
    assert "WAIT_KIND" not in source("runs", "multiplexer_block")
    assert "directory" not in inspect.signature(importlib.import_module("muster.runs").multiplexer_block).parameters
    assert has("adhoc", "clear_dead_claim") == []  # no code writes an empty marker any more
    assert list(inspect.signature(importlib.import_module("muster.inbox").blocked).parameters) == []
    assert has("runs", "wait_card") == [] and has("events", "carry_wait") == ["carry_wait"]
    assert "WAIT_KIND" not in source("runs") and "WAIT_KIND" not in source("inbox")
    assert "WAIT_KIND" not in source("events").replace(source("events", "carry_wait"), "")  # only the carry names the file
    assert "events.carry_wait(card)" in source("runs", "flush")
    assert "WAIT_KIND" not in (ROOT / "tests" / "stored.py").read_text()

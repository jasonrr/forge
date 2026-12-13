import argparse
import json
import os
import sys
import time
import types

import pytest

from muster import cli, config, core, decisions, events, files_backend, inbox, runs
from tests import stored


@pytest.fixture
def home(standalone_home):
    config.load_file()  # flag on: requests and cards live under MUSTER_HOME
    return standalone_home


def run(capsys, *argv):
    code = cli.standalone(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def question(**extra):
    q = {"text": "Which db?", "header": "DB", "multi": False,
         "options": [{"label": "pg", "description": ""}, {"label": "sqlite", "description": ""}]}
    return decisions.create("question", "t_1", questions=[q], choices=[["pg", "sqlite"]], alive=time.time(), **extra)


def build():
    labels = ["Merge pr", "Send back…", "Leave PR open"]
    return decisions.create("build", "t_1", run={}, pr="u", head="h", actions=["merge", "send-back", "nothing"],
                            choices=[labels], questions=[{"text": "Merge?", "header": "Build", "multi": False,
                                                          "options": [{"label": x} for x in labels]}])


def card(key, status="ready"):
    made = json.loads(files_backend.call(config.settings["board"], ["create", "--idempotency-key", key, "--json", "--", key]))
    if status != "ready":
        files_backend.call(config.settings["board"], ["complete", made["id"], "--summary", "s"])
    return made


def test_a_question_is_listed_and_answered_by_choice(home, capsys):
    rid = question()["id"]
    code, out, _ = run(capsys, "decisions", "list", "--json")
    listed = json.loads(out)["requests"]
    assert code == 0 and [r["id"] for r in listed] == [rid] and listed[0]["choices"] == [["pg", "sqlite"]]
    assert run(capsys, "decisions", "answer", rid, "--choice", "sqlite")[0] == 0
    req = decisions.load(rid)
    assert req["status"] == "answered" and req["answer"] == {"Which db?": "sqlite"}


def test_free_text_answers_the_only_question(home, capsys):
    rid = question()["id"]
    assert run(capsys, "decisions", "answer", rid, "--text=-- use duckdb")[0] == 0
    assert decisions.load(rid)["answer"] == {"Which db?": "-- use duckdb"}


def test_a_wrong_label_records_nothing(home, capsys):
    rid = question()["id"]
    code, _, err = run(capsys, "decisions", "answer", rid, "--choice", "mysql")
    assert code == 2 and err
    req = decisions.load(rid)
    assert req["status"] == "open" and "partial" not in req


def test_a_wait_cannot_be_answered(home, capsys):
    stored.make("t_1", {}, "asking")
    rid = stored.wait("t_1")["id"]
    code, out, err = run(capsys, "decisions", "answer", rid, "--text", "x")
    assert code != 0 and "archive t_1" in out + err
    assert decisions.load(rid)["status"] == "open"


def test_a_multi_select_takes_a_json_array_of_labels(home, capsys):
    rid = question()["id"]
    decisions.update(rid, questions=[{**decisions.load(rid)["questions"][0], "multi": True}])
    assert run(capsys, "decisions", "answer", rid, "--choice", '["pg", "mysql"]')[0] == 2
    assert run(capsys, "decisions", "answer", rid, "--choice", '["pg", "sqlite"]')[0] == 0
    assert decisions.load(rid)["answer"] == {"Which db?": "pg, sqlite"}


def test_a_permission_deny_with_a_message_reads_back(home, capsys):
    rid = decisions.create("permission", "t_1", tool={"name": "Bash"}, alive=time.time())["id"]
    assert run(capsys, "decisions", "answer", rid, "--deny", "--message", "no")[0] == 0
    assert decisions.load(rid)["answer"] == {"decision": "deny", "message": "no"}
    other = decisions.create("permission", "t_1", tool={"name": "Bash"}, alive=time.time())["id"]
    assert run(capsys, "decisions", "answer", other, "--choice", "x")[0] == 2
    assert run(capsys, "decisions", "answer", other, "--allow")[0] == 0
    assert decisions.load(other)["answer"] == {"decision": "allow"}


def test_allow_on_a_question_is_refused(home, capsys):
    rid = question()["id"]
    assert run(capsys, "decisions", "answer", rid, "--allow")[0] == 2
    assert decisions.load(rid)["status"] == "open"


def test_a_builder_pane_cannot_answer(home, capsys, monkeypatch):
    rid = question()["id"]
    monkeypatch.setenv("MUSTER_PANE", "1")
    code, _, err = run(capsys, "decisions", "answer", rid, "--choice", "pg")
    assert code == 2 and "pane" in err and decisions.load(rid)["status"] == "open"
    assert run(capsys, "card", "show", "t_x")[0] == 2


def test_answer_under_hermes_exits_2_and_records_nothing(home, capsys):
    rid = question()["id"]
    config.standalone = False
    args = argparse.ArgumentParser()
    cli.setup(args)
    code = inbox.main(args.parse_args(["decisions", "answer", rid, "--choice", "pg"]))
    config.standalone = True
    assert code == 2 and "chat channel" in capsys.readouterr().err
    assert decisions.load(rid)["status"] == "open"


def test_a_bad_id_exits_2(home, capsys):
    for argv in (["show", "../x"], ["answer", "XYZ", "--allow"]):
        code, _, err = run(capsys, "decisions", *argv)
        assert code == 2 and "16 lowercase hex" in err  # refused before any file is read (../x would escape the dir)
    assert run(capsys, "decisions", "show", "0" * 16)[0] == 2


def test_show_prints_the_request(home, capsys):
    rid = question()["id"]
    assert json.loads(run(capsys, "decisions", "show", rid)[1])["id"] == rid


def held():
    q = {"text": "Retry?", "header": "R", "multi": False, "options": [{"label": "Retry"}, {"label": "Stop"}]}
    req = decisions.create("question", "t_1", questions=[q], choices=[["Retry", "Stop"]], held=True)
    decisions.update(req["id"], created_at=time.time() - 600)
    return req


def test_a_held_question_is_not_staled_for_a_missing_heartbeat(home):
    req = held()
    assert inbox.stale(decisions.load(req["id"])) is None
    assert decisions.load(req["id"])["status"] == "open"


def test_a_request_lists_its_release_field(home, capsys):
    q = {"text": "Release?", "header": "Release", "multi": False, "options": [{"label": "Release now"}]}
    released = decisions.create("question", "t_1", questions=[q], choices=[["Release now"]], held=True,
                                release={"ask": "release"})
    plain = question()
    listed = {r["id"]: r for r in json.loads(run(capsys, "decisions", "list", "--json")[1])["requests"]}
    assert listed[released["id"]]["release"] == {"ask": "release"}
    assert list(listed[plain["id"]])[-1] == "release" and listed[plain["id"]]["release"] is None


@pytest.mark.parametrize("flag, value", [("--text", "go on"), ("--choice", "Retry")])
def test_a_held_question_is_answered(home, capsys, flag, value):
    rid = held()["id"]
    run(capsys, "decisions", "answer", rid, flag, value)
    got = decisions.load(rid)
    assert got["status"] == "answered" and got["answer"] == {"Retry?": value}


def test_a_stale_question_is_ended_not_answered(home, capsys):
    rid = question()["id"]
    decisions.update(rid, alive=time.time() - 3600)
    code, out, _ = run(capsys, "decisions", "answer", rid, "--choice", "pg")
    assert code == 1 and "stopped waiting" in out
    assert decisions.load(rid)["status"] == "stale"


def test_a_build_left_open_ends_done(home, capsys, monkeypatch):
    monkeypatch.setattr(decisions, "obsolete", lambda req: None)
    rid = build()["id"]
    code, out, _ = run(capsys, "decisions", "answer", rid, "--choice", "Leave PR open")
    assert code == 0 and "done" in out
    assert decisions.load(rid)["status"] == "done"


def test_an_obsolete_build_is_staled_not_answered(home, capsys, monkeypatch):
    monkeypatch.setattr(decisions, "obsolete", lambda req: "u is MERGED")
    rid = build()["id"]
    code, out, _ = run(capsys, "decisions", "answer", rid, "--choice", "Leave PR open")
    assert code == 1 and "u is MERGED" in out
    assert decisions.load(rid)["outcome"] == "Not shown: u is MERGED"


def test_answering_twice_says_so(home, capsys):
    rid = question()["id"]
    run(capsys, "decisions", "answer", rid, "--choice", "pg")
    code, out, _ = run(capsys, "decisions", "answer", rid, "--choice", "sqlite")
    assert code == 1 and "already answered" in out
    assert decisions.load(rid)["answer"] == {"Which db?": "pg"}


def test_a_finished_run_without_a_build_request_is_a_review(home, capsys):
    made = card("run", "done")
    stored.make(made["id"], {})
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert [(r["kind"], r["run_card"]) for r in reviews] == [("build", made["id"])]
    unfinished = card("working")  # a run whose card is not done yet is not a review
    stored.make(unfinished["id"], {}, "working")
    assert [r["run_card"] for r in json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]] == [made["id"]]
    decisions.create("build", made["id"], head="h")
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == []


def test_a_closed_run_is_still_a_review_until_a_request_exists(home, capsys):
    made = card("run", "done")
    stored.make(made["id"], {"closed": True})
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert [(r["kind"], r["run_card"]) for r in reviews] == [("build", made["id"])]


def test_a_design_needed_card_is_listed_until_a_run_takes_its_card(home, capsys):
    made = card("design-needed:t_1", "done")
    core.save_json(core.intake_dir() / "t_1" / "needed.json",
                   {"card": "t_1", "repo": "o/r", "issue": 7, "title": "Add a page", "event": 1, "cue": made["id"]})
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert reviews == [{"kind": "design-needed", "run_card": "t_1", "card": "t_1", "repo": "o/r", "issue": 7,
                        "title": "Add a page"}]
    files_backend.call(config.settings["board"], ["archive", made["id"]])  # the cue card is not read
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == reviews
    assert "--design FILE --issue N" in next(line for line in run(capsys, "decisions", "list")[1].splitlines()
                                              if line.startswith("Next:"))
    (config.data_dir() / "runs" / "t_1").mkdir(parents=True)
    (config.data_dir() / "runs" / "t_1" / "run.json").write_text("{}")
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == []


START = {"card": "t_2", "repo": "o/r", "issue": 541, "title": "Fix the parser", "event": 9,
         "reason": "omp cannot be shut in on Orca"}


def test_a_start_needed_record_is_listed_as_a_row(home, capsys):
    core.save_json(core.intake_dir() / "t_2" / "start-needed.json", START)
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert reviews == [{"kind": "start-needed", "run_card": "t_2", "card": "t_2", "repo": "o/r", "issue": 541,
                        "title": "Fix the parser", "reason": "omp cannot be shut in on Orca"}]


def test_a_start_needed_record_whose_issue_a_live_run_names_is_not_listed(home, capsys):
    core.save_json(core.intake_dir() / "t_2" / "start-needed.json", START)
    made = card("run:o/r:fix/x")
    stored.make(made["id"], {"repo": "o/r", "issue": 541}, "working")
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == []


def test_a_foreign_run_card_file_is_skipped(home, capsys):
    made = card("ok", "done")
    stored.make(made["id"], {})
    root = files_backend.root(config.settings["board"])
    (root / "junk.json").write_text("{not json")
    (root / "t_00000000.json").write_text("{}")  # no created_at
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert [r["run_card"] for r in reviews] == [made["id"]]


def test_a_revised_review_card_is_a_review_until_its_head_has_a_request(home, capsys):
    stored.make("t_1", {"review_due": {"head": "abc123", "cycle": None}})
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert [{k: r[k] for k in ("kind", "run_card", "head", "card")} for r in reviews] == [
        {"kind": "build", "run_card": "t_1", "head": "abc123", "card": "t_1"}]
    decisions.create("build", "t_1", head="older")  # a request for another head does not cover it
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == reviews
    decisions.create("build", "t_1", head="abc123")
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == []


def test_a_wait_is_listed_with_its_reason(home, capsys):
    card("fine")  # a card that is not blocked stays out
    stored.make("t_run", {}, "working")
    req = stored.wait("t_run", detail="launch failed", copy="t_wait")
    blocked = json.loads(run(capsys, "decisions", "list", "--json")[1])["blocked"]
    assert blocked == [{"card": req["id"], "title": "", "block_kind": "needs_input", "reason": "launch failed",
                        "run_card": "t_run"}]
    assert "launch failed" in run(capsys, "decisions", "list")[1]


def test_card_shows_a_card(home, capsys):
    made = card("k")
    code, out, _ = run(capsys, "card", "show", made["id"], "--json")
    assert code == 0 and json.loads(out)["task"]["id"] == made["id"]


def test_card_under_hermes_is_refused(home, capsys):
    config.standalone = False
    args = argparse.ArgumentParser()
    cli.setup(args)
    assert inbox.card_cmd(args.parse_args(["card", "show", "t_1"])) == 2
    assert "hermes kanban" in capsys.readouterr().err


@pytest.mark.parametrize("standalone", [True, False])
def test_display_hides_a_secret_without_hermes(monkeypatch, standalone):
    monkeypatch.setattr(config, "standalone", standalone)
    monkeypatch.setitem(sys.modules, "agent.redact", None)
    assert core.display("token ghp_abc123 at postgres://u:hunter2@db") == "token [redacted] at postgres://u:[redacted]@db"


def test_display_gives_hermes_the_text_before_hidden_characters_are_made_visible(monkeypatch):
    given, hermes = [], types.ModuleType("agent.redact")
    hermes.redact_approval_display = lambda text, force, prose: given.append((text, force, prose)) or "as Hermes shows it"
    monkeypatch.setitem(sys.modules, "agent", types.ModuleType("agent"))
    monkeypatch.setitem(sys.modules, "agent.redact", hermes)
    split = f"hermes{chr(0x200B)}only"  # a key only Hermes knows must reach it unchanged
    assert core.display(f"token ghp_abc123 {split}", prose=True) == "as Hermes shows it"
    assert given == [(f"token [redacted] {split}", True, True)]


def two_questions():
    rid = question()["id"]
    qs = decisions.load(rid)["questions"]
    decisions.update(rid, questions=qs + [{**qs[0], "text": "Which cache?"}], choices=[["pg", "sqlite"]] * 2)
    return rid


def test_rerunning_a_two_question_answer_fills_the_missing_slot(home, capsys):
    rid = two_questions()
    decisions.answer_part(rid, 0, ["pg", [0]], 2, lambda parts: {})
    code, out, _ = run(capsys, "decisions", "answer", rid, "--choice", "sqlite")
    assert code == 0 and "answered" in out
    assert decisions.load(rid)["answer"] == {"Which db?": "pg", "Which cache?": "sqlite"}


def test_a_slot_answered_meanwhile_is_reported_not_sent(home, capsys, monkeypatch):
    rid = two_questions()
    real = decisions.answer_part

    def racing(r, n, part, total, compose):
        if n == 0 and "0" not in (decisions.load(r).get("partial") or {}):
            real(r, 0, ["sqlite", [1]], total, compose)  # the channel answered it first
        return real(r, n, part, total, compose)
    monkeypatch.setattr(decisions, "answer_part", racing)
    code, _, err = run(capsys, "decisions", "answer", rid, "--choice", "pg", "--choice", "pg")
    assert code == 1 and "Which db?" in err
    assert decisions.load(rid)["answer"] == {"Which db?": "sqlite", "Which cache?": "pg"}


def test_a_corrupt_run_record_does_not_break_list(home, capsys):
    made = card("run", "done")
    (config.data_dir() / "runs" / made["id"]).mkdir(parents=True)
    (config.data_dir() / "runs" / made["id"] / "run.json").write_text("{not json")
    code, out, _ = run(capsys, "decisions", "list", "--json")
    assert code == 0 and json.loads(out)["reviews"] == []


def test_a_failed_execution_exits_1(home, capsys, monkeypatch):
    monkeypatch.setattr(decisions, "obsolete", lambda req: None)
    rid = build()["id"]
    monkeypatch.setattr(decisions, "execute", lambda rid, boot: decisions.transition(
        rid, ("answered",), "failed", outcome="gh refused"))
    code, out, _ = run(capsys, "decisions", "answer", rid, "--choice", "Leave PR open")
    assert code == 1 and "failed" in out


def test_an_empty_multi_select_is_refused(home, capsys):
    rid = question()["id"]
    decisions.update(rid, questions=[{**decisions.load(rid)["questions"][0], "multi": True}])
    assert run(capsys, "decisions", "answer", rid, "--choice", "[]")[0] == 2
    assert decisions.load(rid)["status"] == "open"


def test_show_on_an_unreadable_request_exits_2(home, capsys):
    rid = question()["id"]
    (config.data_dir() / "decisions" / f"{rid}.json").write_text("{not json")
    code, _, err = run(capsys, "decisions", "show", rid)
    assert code == 2 and "unreadable" in err


def test_sweep_stales_a_dead_question_and_keeps_a_fresh_one(home):
    old = question()["id"]
    decisions.update(old, alive=time.time() - 10_000)
    fresh = question()["id"]
    inbox.sweep()
    assert decisions.load(old)["status"] == "stale" and decisions.load(fresh)["status"] == "open"


def test_sweep_stales_a_build_whose_pull_request_moved_on(home, monkeypatch):
    rid = build()["id"]
    monkeypatch.setattr(decisions, "obsolete", lambda req: "u is MERGED, not OPEN")
    inbox.sweep()
    assert decisions.load(rid)["status"] == "stale"


def test_sweep_executes_an_answered_build(home):
    rid = build()["id"]
    decisions.transition(rid, ("open",), "answered", answer={"action": "nothing"})
    inbox.sweep()
    assert decisions.load(rid)["status"] == "done"


def test_sweep_reads_the_checks_of_a_merge_that_waits(home, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    monkeypatch.setattr(decisions, "execute", lambda *a, **k: None)
    failed = [{"__typename": "CheckRun", "name": "engine", "status": "COMPLETED", "conclusion": "CANCELLED"}]
    monkeypatch.setattr(decisions, "view", lambda url, fields, env=None, timeout=None: {
        "headRefOid": "h", "mergeStateStatus": "BLOCKED", "statusCheckRollup": failed})
    req = build()
    decisions.transition(req["id"], ("open",), "answered", answer={"by": "rule", "action": "merge"})
    inbox.sweep()
    assert decisions.checks_of(decisions.load(req["id"]))["result"] == "the check engine did not pass"


def test_sweep_leaves_a_request_a_live_answer_command_is_running(home):
    rid = build()["id"]
    decisions.transition(rid, ("open",), "executing", executing_boot=f"cli:{os.getpid()}")
    inbox.sweep()
    assert decisions.load(rid)["status"] == "executing"


def test_sweep_recovers_a_request_whose_answer_command_died(home, monkeypatch):
    rid = build()["id"]
    decisions.transition(rid, ("open",), "executing", executing_boot="cli:99999999")
    seen = []
    monkeypatch.setattr(decisions, "recover", lambda req: seen.append(req["id"]))
    inbox.sweep()
    assert seen == [rid]


def test_flush_sweeps_only_in_standalone(standalone_home, monkeypatch):
    def boom():
        raise AssertionError("sweep ran")
    monkeypatch.setattr(inbox, "sweep", boom)
    assert runs.flush() == 0  # flag off
    config.load_file()
    with pytest.raises(AssertionError):
        runs.flush()


def test_sweep_does_not_recover_a_request_that_finished_since_the_snapshot(home, monkeypatch):
    rid = build()["id"]
    decisions.transition(rid, ("open",), "executing", executing_boot="cli:99999999")
    snapshot = decisions.load(rid)
    decisions.transition(rid, ("executing",), "done", outcome="finished")
    monkeypatch.setattr(decisions, "open_requests", lambda: [snapshot])
    monkeypatch.setattr(decisions, "recover", lambda req: pytest.fail("recovered a finished request"))
    inbox.sweep()


def test_sweep_goes_on_after_a_request_raises(home, monkeypatch):
    first, second = build()["id"], build()["id"]
    for rid in (first, second):
        decisions.transition(rid, ("open",), "answered", answer={"action": "nothing"})
    real = decisions.execute

    def execute(rid, boot=""):
        if rid == first:
            raise RuntimeError("boom")
        real(rid, boot)
    monkeypatch.setattr(decisions, "execute", execute)
    inbox.sweep()
    assert decisions.load(second)["status"] == "done"


def test_a_finished_debugger_run_is_not_a_build_to_review(home):
    made = card("run", "done")
    stored.make(made["id"], {"role": "debugger"})
    assert inbox.reviews() == []
    stored.make(made["id"], {"role": "coder"})
    assert [r["run_card"] for r in inbox.reviews()] == [made["id"]]


def test_a_blocked_run_is_one_row_from_its_record(home, capsys):
    made = card("run")
    files_backend.call(config.settings["board"], ["block", made["id"], "x", "--kind", "capability"])
    stored.make(made["id"], {"title": "Run T"}, "working")
    stored.block(made["id"], "capability", "no window")
    other = card("plain")  # a blocked card that is no run: not listed
    files_backend.call(config.settings["board"], ["block", other["id"], "stuck"])
    rows = json.loads(run(capsys, "decisions", "list", "--json")[1])["blocked"]
    assert [(r["card"], r["title"], r["block_kind"], r["reason"]) for r in rows] == [
        (made["id"], "Run T", "capability", "no window")]


def test_a_second_review_of_a_commit_is_listed_until_its_own_cycle_has_a_request(home, capsys):
    decisions.create("build", "t_1", head="abc123", cycle=1)  # the request that was sent back at this commit
    stored.make("t_1", {"review_due": {"head": "abc123", "cycle": 2}})
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert [{k: r[k] for k in ("kind", "run_card", "head", "card")} for r in reviews] == [
        {"kind": "build", "run_card": "t_1", "head": "abc123", "card": "t_1"}]
    decisions.create("build", "t_1", head="abc123", cycle=2)
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == []


def test_end_reviews_archives_the_runs_review_cards_but_those_of_one_commit(home):
    from muster import cards

    keys = ("review:t_1:h1", "review:t_1:h1:2", "review:t_1:h2", "review:t_2:h2", "design:t_1:v1:h2", "review:t_1")
    ids = {key: card(key, "done")["id"] for key in keys}

    def left():
        return {key for key, id_ in ids.items() if cards.status(id_) != "archived"}
    cards.end_reviews("t_1", keep="h1")
    assert left() == set(keys) - {"review:t_1:h2"}  # both cards of h1 stay: only the commit is compared
    cards.end_reviews("t_1")
    cards.end_reviews("t_1")  # safe to repeat
    assert left() == {"review:t_2:h2", "design:t_1:v1:h2", "review:t_1"}


def test_end_reviews_says_when_the_board_cannot_be_read(monkeypatch):
    import sqlite3

    from muster import cards, hermes_private

    def locked(db):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(hermes_private, "task_rows", locked)
    with pytest.raises(core.CommandError, match="database is locked"):
        cards.end_reviews("t_1")


def test_a_review_that_is_due_ends_when_the_run_is_merged_or_gone(home):
    from muster import effects

    stored.make("t_1", {"review_due": {"head": "h2", "cycle": None}})
    decisions.create("build", "t_1", head="h1")
    assert [r["head"] for r in inbox.reviews()] == ["h2"]
    effects.EFFECTS["end_reviews"][1]("t_1", {}, 1)
    assert json.loads((config.data_dir() / "runs" / "t_1" / "run.json").read_text())["review_due"] is None
    assert inbox.reviews() == []
    stored.make("t_2", {"review_due": {"head": "h3", "cycle": None}}, "gone")
    assert inbox.reviews() == []
    path = config.data_dir() / "runs" / "t_3" / "run.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"role": "coder", "review_due": {"head": "h4", "cycle": None}}))  # no stored state
    assert [r["head"] for r in inbox.reviews()] == ["h4"]


def test_the_review_effect_records_the_review_that_is_due(home):
    from muster import effects

    stored.make("t_1", {})
    review = {"key": "review:t_1:h2", "title": "t", "body": "b", "text": "x"}
    effects.EFFECTS["post_review"][1]("t_1", {"review": review, "due": {"head": "h2", "cycle": None}}, 1)
    assert json.loads((config.data_dir() / "runs" / "t_1" / "run.json").read_text())["review_due"] == {
        "head": "h2", "cycle": None}


def cleanup_request():
    labels = ["Keep it"]
    return decisions.create("cleanup", "t_1", run={"repo": "o/r", "branch": "fix/x"}, actions=["keep"], choices=[labels],
                            questions=[{"text": "Cleanup kept the workspace of fix/x: 1 uncommitted or untracked files: "
                                                "a.py.", "header": "Workspace kept in r", "multi": False,
                                        "options": [{"label": x, "description": ""} for x in labels]}])


def test_a_cleanup_request_is_listed_answered_by_choice_and_acted_on(home, capsys):
    from muster import cleanup

    rid = cleanup_request()["id"]
    [listed] = json.loads(run(capsys, "decisions", "list", "--json")[1])["requests"]
    assert listed["kind"] == "cleanup" and listed["choices"] == [["Keep it"]] and listed["run_card"] == "t_1"
    code, _, err = run(capsys, "decisions", "answer", rid, "--text", "keep it please")
    assert code == 2 and "takes --choice" in err and decisions.load(rid)["status"] == "open"
    code, out, _ = run(capsys, "decisions", "answer", rid, "--choice", "Keep it")
    assert code == 0 and out.strip() == f"done: {cleanup.KEPT}"  # inbox.answer acted at once: cleanup.answered
    assert decisions.load(rid)["status"] == "done"


WHY = "The agent has been idle for 10 minutes and is not finished: no pull request."


def test_a_wait_is_a_blocked_row_with_its_own_id(home):
    stored.make("t_w", {"title": "T"}, "working")
    req = stored.wait("t_w", opened="idle", detail=WHY)
    assert inbox.blocked() == [{"card": req["id"], "title": "", "block_kind": "needs_input", "reason": WHY, "run_card": "t_w"}]
    events.close_wait("t_w", "prompt")
    assert inbox.blocked() == []


def test_a_blocked_card_on_the_board_is_no_row(home):
    card("t_b", "blocked")
    assert inbox.blocked() == []


def test_a_wait_of_a_run_that_is_gone_is_no_row(home):
    stored.make("t_w", {"title": "T"}, "working")
    stored.wait("t_w", detail=WHY)
    stored.put("t_w", "gone")
    assert inbox.blocked() == []


def test_a_wait_of_a_run_with_no_record_is_no_row(home):
    decisions.create(decisions.WAIT, "t_none", opened="asked", detail="x", key="k", title="", ask=None, card=None, run={})
    assert inbox.blocked() == []

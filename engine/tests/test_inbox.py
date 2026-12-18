import json
import os
import time

import pytest

from muster import cli, config, core, decisions, events, inbox, progress, runs, track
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
    """An id for a test's run: no card is written."""
    return {"id": runs.new_id()}


def test_a_question_is_listed_and_answered_by_choice(home, capsys):
    rid = question()["id"]
    code, out, _ = run(capsys, "decisions", "list", "--json")
    listed = json.loads(out)["requests"]
    assert code == 0 and [r["id"] for r in listed] == [rid] and listed[0]["choices"] == [["pg", "sqlite"]]
    assert run(capsys, "decisions", "answer", rid, "--choice", "sqlite")[0] == 0
    req = decisions.load(rid)
    assert req["status"] == "answered" and req["answer"] == {"Which db?": "sqlite"}


def test_a_secret_in_a_question_is_masked_where_it_is_listed_and_its_shown_label_answers(home, capsys):
    """#560: a Sandboxed run's question keeps its raw text, and status --json and decisions list show it masked."""
    token = "ghp_" + "A1b2C3d4" * 5
    q = {"text": f"Use {token}?", "header": "Token", "multi": False,
         "options": [{"label": f"yes {token}", "description": f"sends {token}"}, {"label": "no", "description": ""}]}
    rid = decisions.create("question", "t_1", questions=[q], choices=[[f"yes {token}", "no"]], alive=time.time())["id"]
    for argv in (("decisions", "list", "--json"), ("status", "--json")):
        out = run(capsys, *argv)[1]
        assert token not in out and "[redacted]" in out, argv
    listed = json.loads(run(capsys, "decisions", "list", "--json")[1])["requests"][0]
    assert listed["questions"][0]["text"] == "Use [redacted]?" and listed["choices"] == [["yes [redacted]", "no"]]
    assert listed["questions"][0]["options"][1] == {"label": "no", "description": ""}
    assert run(capsys, "decisions", "answer", rid, "--choice", "yes [redacted]")[0] == 0
    assert decisions.load(rid)["answer"] == {f"Use {token}?": f"yes {token}"}  # the agent gets its own choice back
    assert token not in run(capsys, "decisions", "show", rid)[1]


def test_two_choices_that_mask_alike_are_told_apart_and_each_answers_its_own(home, capsys):
    a, b = "ghp_" + "A" * 36, "ghp_" + "B" * 36
    q = {"text": "Which?", "header": "T", "multi": False,
         "options": [{"label": f"use {a}", "description": ""}, {"label": f"use {b}", "description": ""}]}
    rid = decisions.create("question", "t_1", questions=[q], choices=[[f"use {a}", f"use {b}"]], alive=time.time())["id"]
    listed = json.loads(run(capsys, "decisions", "list", "--json")[1])["requests"][0]
    assert listed["choices"] == [["use [redacted]", "use [redacted] (2)"]]
    assert [o["label"] for o in listed["questions"][0]["options"]] == listed["choices"][0]
    assert run(capsys, "decisions", "answer", rid, "--choice", "use [redacted] (2)")[0] == 0
    assert decisions.load(rid)["answer"] == {"Which?": f"use {b}"}
    lit = {"text": "Which?", "header": "T", "multi": False,
           "options": [{"label": x, "description": ""} for x in (f"use {a}", f"use {b}", "use [redacted] (2)")]}
    req = {"questions": [lit], "choices": [[o["label"] for o in lit["options"]]]}
    assert decisions.shape(req, 0, "use [redacted] (2)")[1] == [1]  # the shown label, not a raw choice that reads alike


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
    assert run(capsys, "card", "archive", "t_x")[0] == 2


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


def test_a_design_needed_record_is_listed_until_a_run_takes_its_card(home, capsys):
    made = card("design-needed:t_1", "done")
    core.save_json(core.intake_dir() / "t_1" / "needed.json",
                   {"card": "t_1", "repo": "o/r", "issue": 7, "title": "Add a page", "event": 1, "cue": made["id"]})
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert reviews == [{"kind": "design-needed", "run_card": "t_1", "card": "t_1", "repo": "o/r", "issue": 7,
                        "title": "Add a page"}]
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


def test_a_revised_run_is_a_review_until_its_head_has_a_request(home, capsys):
    stored.make("t_1", {"review_due": {"head": "abc123", "cycle": None}})
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert [{k: r[k] for k in ("kind", "run_card", "head", "card")} for r in reviews] == [
        {"kind": "build", "run_card": "t_1", "head": "abc123", "card": "t_1"}]
    decisions.create("build", "t_1", head="older")  # a request for another head does not cover it
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == reviews
    decisions.create("build", "t_1", head="abc123")
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == []


def test_a_run_that_revises_is_no_review_until_its_revision_ends(home, capsys):
    stored.make("t_1", {}, "finished")
    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
    assert [(r["kind"], r["run_card"]) for r in reviews] == [("build", "t_1")]
    stored.put("t_1", "revising")
    progress.touch("t_1", "launched")
    progress.touch("t_1", "revision")
    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == []


def test_a_wait_is_listed_with_its_reason(home, capsys):
    card("fine")  # a card that is not blocked stays out
    stored.make("t_run", {}, "working")
    req = stored.wait("t_run", detail="launch failed", copy="t_wait")
    blocked = json.loads(run(capsys, "decisions", "list", "--json")[1])["blocked"]
    assert blocked == [{"card": req["id"], "title": "", "block_kind": "needs_input", "reason": "launch failed",
                        "run_card": "t_run"}]
    assert "launch failed" in run(capsys, "decisions", "list")[1]


def test_display_hides_a_secret():
    assert core.display("token ghp_abc123 at postgres://u:hunter2@db") == "token [redacted] at postgres://u:[redacted]@db"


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


def test_full_access_build_free_text_is_reply_but_named_and_held_answers_keep_request_ids(home, capsys, monkeypatch):
    monkeypatch.setattr(decisions, "obsolete", lambda req: None)
    replies, executed = [], []
    monkeypatch.setattr(track, "reply", lambda args: replies.append((args.card, args.text)) or 0)
    monkeypatch.setattr(decisions, "execute", lambda rid, boot: executed.append(rid))
    req = build()
    decisions.update(req["id"], run={"kind": "full-access"})
    got = question(run={"kind": "full-access"})
    assert run(capsys, "decisions", "answer", req["id"], "--text", "Make a test")[0] == 0
    assert replies == [("t_1", "Make a test")] and decisions.load(req["id"])["status"] == "open"

    assert run(capsys, "decisions", "answer", req["id"], "--text", "Leave PR open")[0] == 0
    assert run(capsys, "decisions", "answer", got["id"], "--text", "Use SQLite")[0] == 0
    assert executed == [req["id"]]
    assert decisions.load(req["id"])["answer"] == {"action": "nothing"}
    assert decisions.load(got["id"])["answer"] == {"Which db?": "Use SQLite"}
    assert replies == [("t_1", "Make a test")]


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
    assert decisions.checks_of(decisions.load(req["id"]))["result"] == "the check `engine` did not pass"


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


def test_flush_sweeps(standalone_home, monkeypatch):
    def boom():
        raise AssertionError("sweep ran")
    monkeypatch.setattr(inbox, "sweep", boom)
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
    stored.make(made["id"], {"title": "Run T"}, "working")
    stored.block(made["id"], "capability", "no window")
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
    review = {"key": "review:t_1:h2", "title": "t", "body": "b", "text": "x"}  # a move an older muster saved: not read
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


def test_a_wait_of_a_run_that_is_gone_is_no_row(home):
    stored.make("t_w", {"title": "T"}, "working")
    stored.wait("t_w", detail=WHY)
    stored.put("t_w", "gone")
    assert inbox.blocked() == []


def test_a_wait_of_a_run_with_no_record_is_no_row(home):
    decisions.create(decisions.WAIT, "t_none", opened="asked", detail="x", key="k", title="", ask=None, card=None, run={})
    assert inbox.blocked() == []


def test_sweep_retains_legacy_design_answers_without_retargeting():
    from muster import inbox

    first = decisions.create("design", "t_legacy", status="answered",
                             answer={"text": "Approve v2"}, proposal={"version": 2})
    later = decisions.create("design", "t_legacy", proposal={"version": 3})
    inbox.sweep()
    saved = decisions.load(first["id"])
    assert saved["status"] == "failed"
    assert saved["answer"] == {"text": "Approve v2"}
    assert saved["delivery"]["phase"] == "failed" and "fresh request" in saved["delivery"]["action"]
    assert decisions.load(later["id"])["status"] == "open"


def test_delivery_summary_preserves_unresolved_and_latest_terminal_by_scope(home):
    token = "ghp_" + "A1b2C3d4" * 5

    def add(rid, phase, revision, created):
        request = question(rid=rid, created_at=created)
        decisions.transition(request["id"], ("open",), "answered" if phase == "waiting" else
                             "done" if phase == "delivered" else "failed",
                             delivery={"phase": phase, "revision": revision, "reason": token, "action": "Check."})

    proposal = {"kind": "proposal", "key": "/work/design.md"}
    feedback = {"kind": "feedback", "pr": "https://github.com/o/r/pull/1"}
    add("v2", "failed", proposal, 1)
    add("late", "uncertain", proposal, 2)
    add("old", "failed", feedback, 3)
    add("v3", "delivered", proposal, 4)
    add("other", "failed", None, 5)
    add("ready", "delivered", feedback, 6)
    add("waiting", "waiting", {"kind": "question"}, 7)
    open_question = question()
    assert [r["id"] for r in inbox.requests()] == [open_question["id"]]
    assert [d["id"] for d in inbox.deliveries("t_1")] == ["late", "waiting", "other"]  # a delivered answer hides its scope's older failure and shows no line
    assert all(d["reason"] == "[redacted]" for d in inbox.deliveries("t_1"))


@pytest.mark.parametrize("kind", ["sandboxed", "full-access"])
def test_status_keeps_waiting_and_archived_delivery_separate_from_open_requests(home, capsys, monkeypatch, kind):
    card = "t_1"
    stored.make(card, {"card": card, "kind": kind, "repo": "o/r", "worktree": str(home),
                       "launch": {"path": str(home), "branch": "fix/x", "kind": "claude"}}, "working")
    monkeypatch.setattr(track, "fill", lambda *_: None)
    monkeypatch.setattr(track, "worktree_presence", lambda *_: "available")
    monkeypatch.setattr(track, "branch_refusal", lambda *_: None)
    waiting = question(rid="waiting", session="original", hook_binding={
        "phase": "waiting", "target": {"session": "original"}, "revision": {"kind": "question"},
        "reason": "Answer waiting for delivery", "action": ""})
    decisions.transition(waiting["id"], ("open",), "answered", answer={"Which db?": "pg"})
    failed = question(rid="failed")
    decisions.transition(failed["id"], ("open",), "failed",
                         delivery={"phase": "failed", "reason": "Request ended.", "action": "Get a fresh request."})
    open_question = question()
    if kind == "full-access":
        core.save_json(track.session_dir(card) / "original.json", {
            "session": "original", "state": "asking", "at": waiting["created_at"],
            "ask": {"kind": "question", "held": True, "text": "Which db?"}})
    _, out, _ = run(capsys, "status", "--json")
    got = json.loads(out)
    entry = next(r for r in got["runs"] if r["card"] == card)
    assert [(d["id"], d["phase"]) for d in entry["deliveries"]] == [("waiting", "waiting"), ("failed", "failed")]
    assert [r["id"] for r in got["requests"]] == [open_question["id"]]
    if kind == "full-access":
        assert entry["text"] == "Answer waiting for delivery"


def test_status_gives_a_delivered_held_answer_no_line_but_its_text(home, capsys, monkeypatch):
    card = "t_1"
    stored.make(card, {"card": card, "kind": "full-access", "repo": "o/r", "worktree": str(home),
                       "launch": {"path": str(home), "branch": "fix/x", "kind": "claude"}}, "working")
    monkeypatch.setattr(track, "fill", lambda *_: None)
    monkeypatch.setattr(track, "worktree_presence", lambda *_: "available")
    monkeypatch.setattr(track, "branch_refusal", lambda *_: None)
    sent = question(rid="sent", session="original", hook_binding={"phase": "waiting", "target": {"session": "original"}})
    decisions.transition(sent["id"], ("open",), "done", answer={"Which db?": "pg"},
                         delivery={"phase": "delivered", "reason": "Sent through the hook.", "action": ""})
    core.save_json(track.session_dir(card) / "original.json", {
        "session": "original", "state": "asking", "at": sent["created_at"],
        "ask": {"kind": "question", "held": True, "text": "Which db?"}})
    _, out, _ = run(capsys, "status", "--json")
    entry = next(r for r in json.loads(out)["runs"] if r["card"] == card)
    assert "deliveries" not in entry  # the session still says asking: the card says the answer went, in one place
    assert entry["text"] == "Sent through the hook."

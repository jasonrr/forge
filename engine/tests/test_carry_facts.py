"""decisions.carry_facts: once for a data dir, the facts that older records kept only in words become fields
(docs/decisions/2026-12-13-facts-in-fields.md). Each record is written here in its old shape, as an older muster saved it."""
import json

from muster import config, core, decisions, launcher, orchestrator, pipeline, runs, states

WHY = "it chose Skip, which this run leaves to you"
SENT = ("↩️ Sent back\nYour feedback reached the builder; revisions are pending.", "✓ Feedback delivered · revision pending", "Sent ✓")  # an outcome now, before #58, #48


def old(rid, **fields):
    """A request file as an older muster saved it: no result, ask or handed_up. An ended one is in archive/."""
    archived = fields.get("status") in decisions.TERMINAL
    path = decisions.root() / ("archive" if archived else "") / f"{rid}.json"
    core.save_json(path, {"id": rid, "run_card": "t_1", "audit": [], "created_at": 1, **fields})
    return path


def held(header, text="Retry?"):
    return {"kind": "question", "status": "open", "held": True,
            "questions": [{"text": text, "header": header, "multi": False, "options": []}]}


def build(status, outcome):
    return {"kind": "build", "status": status, "outcome": outcome,
            "questions": [{"text": "Merge?", "header": "Build", "multi": False, "options": []}]}


def run_with(run_id, asking=None, reading=None):
    """A run.json whose steps record has this asking, and its checks.json when reading is given."""
    directory = runs.run_dir(run_id)
    directory.mkdir(parents=True, exist_ok=True)
    core.save_json(directory / "run.json", {"role": "coder", "pipeline_state": {"step": "coder", "asking": asking}})
    if reading is not None:
        core.save_json(directory / "checks.json", reading)


def read(path):
    return json.loads(path.read_text())


def marker():
    return config.data_dir() / decisions.FACTS_CARRIED


def test_old_requests_get_result_ask_and_handed_up():
    want = {  # id: (the old request, the keys the step adds)
        "m1": (build("done", "✅ Merged by itself\nx"), {"result": "merged", "ask": "build"}),
        "m2": (build("done", "Merged PR #3"), {"result": "merged", "ask": "build"}),  # a Full access merge
        "m3": (build("done", "✅ Merged outside muster\nx"), {"result": "merged", "ask": "build"}),
        "q1": (build("done", "⏳ Merge queued\nx"), {"result": "queued", "ask": "build"}),
        "q2": (build("failed", "Merge queued, then GitHub did not merge it"), {"ask": "build"}),
        "l1": (build("done", "⏸ Left open\nx"), {"ask": "build"}),
        "s0": ({"kind": "feedback", "status": "done", "outcome": SENT[0]}, {"result": "delivered"}),
        "s1": ({"kind": "feedback", "status": "done", "outcome": SENT[1]}, {"result": "delivered"}),
        "s2": ({"kind": "feedback", "status": "done", "outcome": SENT[2]}, {"result": "delivered"}),
        "c1": (build("done", SENT[0]), {"result": "delivered", "ask": "build"}),  # a build request's copy
        "r1": (held("Root cause"), {"ask": "root-cause"}),
        "p1": (held("Pipeline", f"{orchestrator.HANDED_UP}{WHY}\nMy pick: Skip\n\nDetails\nRetry?"),
               {"ask": "pipeline", "handed_up": WHY}),
        "b1": (held("Blocked"), {"ask": "blocked"}),
        "a1": ({"kind": "question", "status": "open", "questions": [{"text": "?", "header": "Build"}]}, {}),  # an agent's
        "x1": ({**build("done", "✅ Merged\nx"), "result": None, "ask": None}, {}),  # a key that is there, null too, stays
        "v1": ({"kind": "build", "status": "open", "recommended": "merge", "questions": [
            {"text": f"🟡 PR #3\n**{decisions.lead('merge', 'Hermes')}**\nThe review.", "header": "Build"}]},
               {"ask": "build", "advised_by": "Hermes"}),
        "v2": ({"kind": "build", "status": "open", "recommended": "send-back", "questions": [
            {"text": f"**{decisions.lead('send-back', 'Hermes')}**", "header": "Build"}]}, {"ask": "build"}),  # no merge advice
    }
    paths = {rid: old(rid, **fields) for rid, (fields, _) in want.items()}
    before = {rid: read(path) for rid, path in paths.items()}
    decisions.carry_facts()
    for rid, (_, added) in want.items():
        assert decisions.load(rid) == {**before[rid], **added}, rid
    assert marker().exists()


def test_old_readings_and_steps_records_get_their_fields():
    readings = {  # run id: (the old checks.json, the keys the step adds)
        "t_1": ({"head": "h", "result": "the check ci did not pass", "at": 1}, {"verdict": "no", "failed": "ci"}),
        "t_2": ({"head": "h", "result": "passed", "at": 1}, {"verdict": "green", "failed": None}),
        "t_3": ({"head": "h", "result": "running", "at": 1}, {"verdict": "wait", "failed": None}),
        "t_4": ({"head": "h", "result": "GitHub's merge state is DIRTY", "at": 1}, {"verdict": "no", "failed": None}),
        "t_5": ({"head": "h", "tried": 1}, {}),  # only a failed try: no reading
        "t_6": ({"head": "h", "result": "passed", "verdict": "no", "failed": "ci", "at": 1}, {}),  # newer than its words
    }
    asks = {"t_1": ({"n": 1, "header": "Pipeline"}, "pipeline"), "t_2": ({"n": 1, "header": "Root cause"}, "root-cause"),
            "t_3": ({"n": 1, "header": "Build"}, "build"), "t_4": (None, None),
            "t_5": ({"n": 1, "header": "Build", "ask": "pipeline"}, "pipeline"), "t_6": ({"n": 1}, None)}
    for run_id, (reading, _) in readings.items():
        run_with(run_id, asks[run_id][0], reading)
    decisions.carry_facts()
    for run_id, (reading, added) in readings.items():
        assert read(runs.run_dir(run_id) / "checks.json") == {**reading, **added}, run_id
    for run_id, (asking, ask) in asks.items():
        want = asking if asking is None or ask is None else {**asking, "ask": ask}
        assert runs.load(run_id)["pipeline_state"]["asking"] == want, run_id
    assert marker().exists()


def test_a_move_cut_off_before_the_update_ends_with_the_fields():
    """A move saved in run.json with its effects not yet run: finish() replays its args, so they get the fields too."""
    merge = old("m1", **{**build("executing", None), "answer": {"action": "merge"}})
    moves = {"t_1": {"to": "merged", "args": {"end": [["m1", ["executing"], "done", {"outcome": "✅ Merged\nx"}]]},
                     "effects": ["end_request"]},
             "t_2": {"to": "asking", "args": {"request": {**held("Blocked"), "wait": None}}, "effects": ["make_request"]}}
    for run_id, pending in moves.items():
        run_with(run_id)
        saved = {"name": {"t_1": "merging", "t_2": "working"}[run_id], "since": 1, "count": 1,
                 "next": {**pending, "n": 2, "done": [], "tries": 0, "error": None}}
        core.save_json(runs.run_dir(run_id) / "run.json", {**runs.load(run_id), "state": saved})
    decisions.carry_facts()
    for run_id in moves:
        states.settle(run_id)
        assert states.stored(run_id)["next"] is None, run_id
    assert not merge.exists() and decisions.result_of(decisions.load("m1")) == "merged"
    assert [decisions.ask_of(r) for r in decisions.for_run_card("t_2", "question")] == ["blocked"]


def test_a_file_that_does_not_parse_is_skipped_and_holds_nothing():
    old("m1", **build("done", "✅ Merged\nx"))
    bad = decisions.root() / "bad.json"
    bad.write_text("{oops")
    (decisions.root() / "a-no-id.json").write_text('{"kind": "build", "questions": [{"header": "Build"}]}')  # save needs its status
    run_with("t_1", {"n": 1, "header": "Pipeline"})
    (runs.run_dir("t_1") / "checks.json").write_text("[1, 2")
    core.save_json(runs.run_dir("t_1") / "run.json", {**runs.load("t_1"), "state": "working"})  # an old run's launch outcome string
    decisions.carry_facts()
    assert decisions.result_of(decisions.load("m1")) == "merged" and bad.read_text() == "{oops"
    assert runs.load("t_1")["pipeline_state"]["asking"]["ask"] == "pipeline"  # the bad checks.json did not stop its run
    logged = core.log_path("decisions").read_text()
    assert marker().exists() and "carry_facts: bad.json" in logged and "carry_facts: t_1:" not in logged


def test_a_request_that_cannot_be_read_now_leaves_no_marker(monkeypatch):
    old("m1", **build("done", "✅ Merged\nx"))
    real = decisions.load

    def unread(rid):
        raise OSError("the disk did not answer")

    monkeypatch.setattr(decisions, "load", unread)
    decisions.carry_facts()
    assert not marker().exists()
    monkeypatch.setattr(decisions, "load", real)
    decisions.carry_facts()
    assert decisions.result_of(decisions.load("m1")) == "merged" and marker().exists()


def test_a_busy_run_leaves_no_marker(monkeypatch):
    run_with("t_1", {"n": 1, "header": "Pipeline"})

    def busy(run_id, wait=0):
        raise launcher.LaunchFailure("busy", "the run's lock is held")

    monkeypatch.setattr(states, "lock", busy)
    decisions.carry_facts()
    assert "ask" not in runs.load("t_1")["pipeline_state"]["asking"] and not marker().exists()


def test_a_second_run_changes_nothing_and_the_marker_ends_it():
    path = old("m1", **build("done", "✅ Merged\nx"))
    run_with("t_1", {"n": 1, "header": "Pipeline"}, {"head": "h", "result": "passed", "at": 1})
    files = [path, runs.run_dir("t_1") / "run.json", runs.run_dir("t_1") / "checks.json"]
    decisions.carry_facts()
    first = [f.read_bytes() for f in files]
    marker().unlink()
    decisions.carry_facts()  # with no marker it runs again, and every key is there: it writes nothing
    assert [f.read_bytes() for f in files] == first and marker().exists()
    later = old("m2", **build("done", "✅ Merged\nx"))
    decisions.carry_facts()
    assert "result" not in read(later)  # the marker is there: nothing is read again


def test_the_flush_runs_it_and_its_failure_never_stops_the_flush(monkeypatch):
    calls = []

    def fails():
        calls.append(1)
        raise OSError("disk full")

    monkeypatch.setattr(decisions, "carry_facts", fails)
    runs.flush()
    assert calls == [1] and "carry of the facts kept in words: disk full" in runs.log_path().read_text()


# -- carry_facts_2: problem rows, held questions, steps records, moves cut off and findings.jsonl


def marker_2():
    return config.data_dir() / decisions.FACTS_CARRIED_2


def with_rows(run_id, rows):
    run_with(run_id)
    core.save_json(runs.run_dir(run_id) / "run.json", {**runs.load(run_id), "problems": rows})


def test_a_record_of_another_shape_is_left_as_it_is():
    """A string or a dict where a list is expected is not written back as a list of its parts, and a row with no kind
    gets no key."""
    assert decisions.old_question({"questions": "abc"}) == {}
    assert decisions.old_question({"questions": {"text": "x"}}) == {}
    assert pipeline.old_findings('{"at": 1, "step": "plan-review", "findings": "[a] x"}\n') is None
    assert states.old_problem({"text": "x", "at": 1}) == {}


OWN = f"Muster would pick Retry: {pipeline.retry_because('session', again=True)}"  # the pick of a second stop


def test_old_problem_rows_get_key_and_what():
    rows = [{"kind": "failing", "text": "gh tick keeps failing: boom; do x", "at": 1},
            {"kind": "failing", "text": "move 3 to working failed 5 times, last save_step: x keeps failing: y; muster "
                                        "recover t_1 tries it again", "at": 1},
            {"kind": "refused", "text": f"pull request 7 CLOSED {states.OUTSIDE}: reopen the pull request or archive "
                                        "the run", "at": 1},
            {"kind": "refused", "text": "launching > merged", "at": 1},
            {"kind": "quiet", "text": "working, but quiet", "at": 1, "key": "state:t_1:working:stuck"}]
    with_rows("t_1", rows)
    runs.run_dir("t_2").mkdir(parents=True)
    core.save_json(runs.run_dir("t_2") / "problems.json",
                   {"problems": [{"kind": "failing", "text": "gh ready keeps failing: x; y", "at": 1}]})
    decisions.carry_facts_2()
    assert [(p["key"], p.get("what")) for p in runs.load("t_1")["problems"]] == [
        (f"problem:failing:{rows[0]['text']}", "gh tick"), (f"problem:failing:{rows[1]['text']}", "move"),
        (f"problem:refused:{rows[2]['text']}", states.OUTSIDE_ROW), ("problem:refused:launching > merged", None),
        ("state:t_1:working:stuck", None)]
    [extra] = read(runs.run_dir("t_2") / "problems.json")["problems"]
    assert (extra["key"], extra["what"]) == ("problem:failing:gh ready keeps failing: x; y", "gh ready")
    assert marker_2().exists()
    states.worked("t_1", "gh tick")  # a carried row is found by its what
    assert [p.get("what") for p in runs.load("t_1")["problems"]][0] == "move"


def test_old_steps_records_get_note_by_and_choice():
    mark = pipeline.OLD_BY_ORCH
    records = {  # run id: (the old steps record, the keys the step adds or changes)
        "t_1": ({"step": "coder", "note": mark + "use the fixture", "decision": "Stop the pipeline"},
                {"note": "use the fixture", "note_by": "orchestrator", "choice": "stop"}),
        "t_2": ({"step": "coder", "note": "typed by a person", "decision": "Retry"}, {"note_by": "human", "choice": "retry"}),
        "t_3": ({"step": "root-cause", "note": None, "decision": "Leave it"}, {"choice": "dismiss"}),
        "t_4": ({"step": "root-cause", "decision": "rollback"}, {"choice": "note"}),  # no release: a note, as act read it
        "t_5": ({"step": "coder", "note": None, "decision": None}, {}),
        "t_6": ({"step": "coder", "note": mark + "x", "note_by": "human", "decision": "Skip", "choice": "retry"}, {}),
    }
    for run_id, (steps, _) in records.items():
        run_with(run_id)
        core.save_json(runs.run_dir(run_id) / "run.json", {**runs.load(run_id), "pipeline_state": steps})
    run_with("t_7")
    core.save_json(runs.run_dir("t_7") / "run.json", {**runs.load("t_7"), "deploy": {"repo": "o/r"},
                                                      "pipeline_state": {"step": "root-cause", "decision": "Roll back"}})
    decisions.carry_facts_2()
    for run_id, (steps, added) in records.items():
        assert runs.load(run_id)["pipeline_state"] == {**steps, **added}, run_id
    assert runs.load("t_7")["pipeline_state"]["choice"] == "roll-back"
    assert marker_2().exists()


def test_old_held_questions_get_again():
    plain = f"Muster would pick Retry: {pipeline.retry_because('session')}"
    a = old("a1", kind="question", status="open", held=True, questions=[{"text": OWN, "own_pick": OWN, "header": "Pipeline"}])
    b = old("b1", kind="question", status="open", held=True,
            questions=[{"text": plain, "own_pick": plain, "header": "Pipeline"}])
    c = old("c1", kind="question", status="done", held=True,
            questions=[{"text": OWN, "own_pick": OWN, "again": False, "header": "Pipeline"}])
    decisions.carry_facts_2()
    assert read(a)["questions"][0]["again"] is True
    assert "again" not in read(b)["questions"][0] and read(c)["questions"][0]["again"] is False


def test_a_move_cut_off_before_the_update_ends_with_note_by_choice_and_again():
    """A move saved in run.json with its effects not yet run: finish() replays its args, so they get the fields too."""
    request = {"kind": "question", "status": "open", "held": True, "ask": "pipeline", "wait": None,
               "questions": [{"text": f"Stopped.\n\n{OWN}", "own_pick": OWN, "header": "Pipeline", "multi": False,
                              "options": []}]}
    pending = {"to": "asking", "args": {"patch": {"note": pipeline.OLD_BY_ORCH + "use it", "decision": "Skip"},
                                        "request": request},
               "effects": ["save_step", "make_request"], "n": 2, "done": [], "tries": 0, "error": None}
    run_with("t_1", {"n": 1, "header": "Pipeline", "ask": "pipeline"})
    saved = {"name": "working", "since": 1, "count": 1, "next": pending}
    core.save_json(runs.run_dir("t_1") / "run.json", {**runs.load("t_1"), "state": saved})
    decisions.carry_facts_2()
    args = states.stored("t_1")["next"]["args"]
    assert args["patch"] == {"note": "use it", "note_by": "orchestrator", "decision": "Skip", "choice": "skip"}
    assert args["request"]["questions"][0]["again"] is True
    states.settle("t_1")
    assert states.stored("t_1")["next"] is None and pipeline.note_by(pipeline.load("t_1")) == "orchestrator"
    assert [r["questions"][0]["again"] for r in decisions.for_run_card("t_1", "question")] == [True]


def test_a_note_of_a_move_cut_off_after_the_update_keeps_its_author():
    """Newer code saves only the changed keys in a patch: a second note of the orchestrator has no note_by there, because
    the steps record holds it already. It is not the human's."""
    run_with("t_1", {"n": 1})
    saved = {"name": "working", "since": 1, "count": 1, "next": {
        "to": "working", "args": {"patch": {"note": "the second note"}}, "effects": ["save_step"], "n": 2, "done": [],
        "tries": 0, "error": None}}
    core.save_json(runs.run_dir("t_1") / "run.json", {**runs.load("t_1"), "state": saved, "pipeline_state": {
        "step": "coder", "note": "the first note", "note_by": "orchestrator"}})
    decisions.carry_facts_2()
    assert states.stored("t_1")["next"] == saved["next"]
    states.settle("t_1")
    steps = pipeline.load("t_1")
    assert steps["note"] == "the second note" and pipeline.note_by(steps) == "orchestrator"


def test_a_crash_between_the_move_and_the_steps_record_keeps_each_notes_author(monkeypatch):
    """The move gets its fields before the steps record it patches: a step that stops between the two writes reads the
    human's note in the patch as the human's when it runs again."""
    run_with("t_1")
    saved = {"name": "working", "since": 1, "count": 1, "next": {
        "to": "working", "args": {"patch": {"note": "typed by a person"}}, "effects": ["save_step"], "n": 2, "done": [],
        "tries": 0, "error": None}}
    core.save_json(runs.run_dir("t_1") / "run.json", {**runs.load("t_1"), "state": saved, "pipeline_state": {
        "step": "coder", "note": pipeline.OLD_BY_ORCH + "use it"}})

    def full(*_, **__):
        raise OSError("disk full")

    with monkeypatch.context() as one_write_fails:
        one_write_fails.setattr(states, "write_state", full)
        decisions.carry_facts_2()
    assert not marker_2().exists()
    decisions.carry_facts_2()
    assert states.stored("t_1")["next"]["args"]["patch"] == {"note": "typed by a person", "note_by": "human"}
    assert pipeline.note_by(pipeline.load("t_1")) == "orchestrator" and marker_2().exists()


def test_a_row_that_is_no_row_stops_no_other_fact_of_its_run():
    with_rows("t_1", [{"kind": "refused", "text": "x", "at": 1}, None])
    core.save_json(runs.run_dir("t_1") / "run.json", {**runs.load("t_1"), "pipeline_state": {"step": "coder", "decision": "Retry"}})
    runs.run_dir("t_2").mkdir(parents=True)
    core.save_json(runs.run_dir("t_2") / "problems.json", {"problems": [None, {"kind": "refused", "text": "y", "at": 1}]})
    decisions.carry_facts_2()
    assert [p and p["key"] for p in runs.load("t_1")["problems"]] == ["problem:refused:x", None]
    assert runs.load("t_1")["pipeline_state"]["choice"] == "retry"
    assert [p and p["key"] for p in read(runs.run_dir("t_2") / "problems.json")["problems"]] == [None, "problem:refused:y"]


def test_the_new_findings_file_is_on_the_disk_before_it_replaces_the_old(monkeypatch):
    run_with("t_1")
    path, synced = runs.run_dir("t_1") / "findings.jsonl", []
    path.write_text(json.dumps({"at": 1, "step": "plan-review", "task": None, "findings": [{"summary": "[recheck] a"}]}) + "\n")
    fsync = core.os.fsync
    monkeypatch.setattr(core.os, "fsync", lambda fd: (synced.append("lens" in path.read_text()), fsync(fd)))
    decisions.carry_facts_2()
    assert synced == [False] and pipeline.lens_of(json.loads(path.read_text())["findings"][0]) == "recheck"


def test_old_findings_get_their_lens_and_a_cut_record_is_kept():
    run_with("t_1")

    def line(step, *summaries):
        return json.dumps({"at": 1, "step": step, "task": None, "findings": [
            {"severity": "p3", "where": "x", "summary": s, "scenario": "y"} for s in summaries]})

    cut = line("plan-review", "[recheck] e")[:-5]  # a full disk cut it
    path = runs.run_dir("t_1") / "findings.jsonl"
    path.write_text("\n".join([line("plan-review", "[ambiguity] a", "[adversary] b"), line("plan-review", "[recheck] c"),
                                line("review", "[not a lens] d"), cut]))  # a task review: the agent's own words
    decisions.carry_facts_2()
    text = path.read_text()
    kept = [json.loads(x) for x in text.splitlines()[:3]]
    assert [[pipeline.lens_of(f) for f in k["findings"]] for k in kept] == [["ambiguity", "adversary"], ["recheck"], [None]]
    assert text.endswith("\n" + cut) and marker_2().exists()


def test_a_file_that_does_not_parse_is_logged_and_stops_no_other():
    with_rows("t_1", [{"kind": "refused", "text": "x", "at": 1}])
    (runs.run_dir("t_1") / "findings.jsonl").write_bytes(b"\xff\xfe")  # not UTF-8
    (runs.run_dir("t_1") / "problems.json").write_text("{oops")
    runs.run_dir("t_2").mkdir(parents=True)
    (runs.run_dir("t_2") / "run.json").write_text("[1, 2")
    decisions.root().mkdir(parents=True, exist_ok=True)
    (decisions.root() / "bad.json").write_text("{oops")
    (decisions.root() / "a-no-status.json").write_text(json.dumps({"kind": "question", "questions": [{"own_pick": OWN}]}))
    decisions.carry_facts_2()
    assert runs.load("t_1")["problems"][0]["key"] == "problem:refused:x"  # the bad files beside it did not stop it
    logged = core.log_path("decisions").read_text()
    for name in ("bad.json", "a-no-status.json", "t_1/findings.jsonl", "t_1/problems.json", "t_2/run.json"):
        assert f"carry_facts_2: {name}" in logged, name
    assert marker_2().exists()


def test_a_busy_run_leaves_no_second_marker(monkeypatch):
    with_rows("t_1", [{"kind": "refused", "text": "x", "at": 1}])

    def busy(run_id, wait=0):
        raise launcher.LaunchFailure("busy", "the run's lock is held")

    monkeypatch.setattr(states, "lock", busy)
    decisions.carry_facts_2()
    assert "key" not in runs.load("t_1")["problems"][0] and not marker_2().exists()


def test_it_runs_where_the_first_marker_is_and_a_second_run_changes_nothing():
    marker().parent.mkdir(parents=True, exist_ok=True)
    marker().write_text("")  # pull request 1's step ran on this machine already
    with_rows("t_1", [{"kind": "refused", "text": "x", "at": 1}])
    path = runs.run_dir("t_1") / "run.json"
    decisions.carry_facts_2()
    first = path.read_bytes()
    assert runs.load("t_1")["problems"][0]["key"] == "problem:refused:x"
    marker_2().unlink()
    decisions.carry_facts_2()  # with no marker it runs again, and every key is there: it writes nothing
    assert path.read_bytes() == first and marker_2().exists()


def test_the_flush_runs_the_second_step_and_its_failure_never_stops_the_flush(monkeypatch):
    calls = []

    def fails():
        calls.append(1)
        raise OSError("disk full")

    monkeypatch.setattr(decisions, "carry_facts_2", fails)
    runs.flush()
    assert calls == [1] and "carry of the facts kept in words, 2: disk full" in runs.log_path().read_text()

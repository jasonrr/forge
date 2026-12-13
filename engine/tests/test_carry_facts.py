"""decisions.carry_facts: once for a data dir, the facts that older records kept only in words become fields
(docs/decisions/2026-12-13-facts-in-fields.md). Each record is written here in its old shape, as an older muster saved it."""
import json

from muster import config, core, decisions, launcher, orchestrator, runs, sendback, states

WHY = "it chose Skip, which this run leaves to you"
SENT = (sendback.DELIVERED, "✓ Feedback delivered · revision pending", "Sent ✓")  # an outcome now, before #58, #48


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

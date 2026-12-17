import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from muster import (
    adhoc,
    bridge,
    cleanup,
    cli,
    config,
    core,
    decisions,
    effects,
    inbox,
    pipeline,
    progress,
    publish,
    release,
    runs,
    states,
    status,
    stopping,
)
from tests.test_bridge import ASK, LINK
from tests.test_cleanup import cleanup_state, resolvable, world  # noqa: F401 - fixtures
from tests.test_conflicts import CARD, ready_to_land, tip, w  # noqa: F401 - fixture
from tests.test_pipeline_bug import asked, board, bug, clone, env, headed, srt  # noqa: F401 - fixtures
from tests.test_pipeline_loop import advance
from tests.test_pipeline_loop import answer as bug_answer
from tests.test_release import (  # noqa: F401 - fixtures
    answer,
    deploy,
    deploy_run,
    deploying,
    fallback,
    finished,
    full_access,
    gh,
    home,
    merged_and_asked,
    not_live,
    patches,
    released,
    shipped,
)


def test_conflict_landing_leaves_held_parent_alone(w):
    child = ready_to_land(w)
    before = tip(w)
    states.problem(CARD, "differs", "Confirmed mismatch")
    pipeline.advance(runs.load(child["card"]))
    assert states.held(CARD)
    assert tip(w) == before
    assert not runs.load(CARD).get("review_due")


def test_hold_after_release_journal_save_prevents_branch_move(shipped, monkeypatch):
    rid = merged_and_asked(shipped, "t_1", 7)
    answer(rid, release.NOW)
    save = release.save

    def persist(rec):
        save(rec)
        if rec.get("moving") and not states.held("t_1"):
            states.problem("t_1", "differs", "Confirmed while persisting release intent")

    monkeypatch.setattr(release, "save", persist)
    release.releases()
    assert states.held("t_1")
    assert not patches(shipped)
    assert release.load("o/r")["moving"]["sha"] == "c7"
    assert shipped.branches["production"][-1] != "c7"


def test_cli_updates_open_legacy_root_cause_choices(bug, standalone_home, capsys):
    asked(bug)
    [req] = headed(bug, "Root cause")
    first = req["questions"][0]
    options = [first["options"][0], {"label": "Leave it", "description": "End here."}]
    decisions.update(req["id"], questions=[{**first, "options": options}], choices=[["Fix it", "Leave it"]])
    advance(bug)
    capsys.readouterr()
    assert cli.standalone(["decisions", "list", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    old = next(row for row in out["requests"] if row["id"] == req["id"])
    assert old["choices"] == [["Fix it", "Record it", "Dismiss it"]]
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "Record it"]) == 0
    assert decisions.load(req["id"])["status"] == "answered"


def test_replacement_request_replays_original_answer_settlement(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live)
    rid = req["id"]
    answer(rid, "maybe")
    real = release.end

    def stop_once(target, outcome):
        if target == rid:
            raise KeyboardInterrupt
        return real(target, outcome)

    monkeypatch.setattr(release, "end", stop_once)
    with pytest.raises(KeyboardInterrupt):
        release.rollbacks()
    monkeypatch.setattr(release, "end", real)
    replacement = deploy()["request"]
    assert replacement != rid
    answer(replacement, "Dismiss it")
    release.rollbacks()
    assert decisions.load(replacement)["status"] == "done"
    assert decisions.load(rid)["status"] == "done"


def test_not_live_publication_redacts_url_credentials(deploying, not_live, monkeypatch):
    dummy = "placeholder-review-password"
    command = f"curl https://example.test:{dummy}@localhost/health"
    req = fallback(deploying, not_live, live_check=[f"o/r={command}"])
    sent = []
    def issue(run, title, body, marker, since):
        sent.append(body)
        return "https://example.test/issue", True
    monkeypatch.setattr(publish, "open_issue", issue)
    answer(req["id"], "Record it")
    release.rollbacks()
    assert dummy not in sent[0]
    assert dummy not in deploy()["output"]


def test_upgrade_settles_legacy_leave_answer(deploying, not_live):
    req = fallback(deploying, not_live)
    rid = req["id"]
    decisions.update(rid, choices=[["Roll back", "Leave it"]])
    answer(rid, "Leave it")
    rec = release.load("o/r")
    rec["deploy"]["state"] = "left"
    release.save(rec)
    release.rollbacks()
    assert decisions.load(rid)["status"] == "done"
    assert decisions.load(rid)["outcome"] == "Dismissed"
    assert list(decisions.load(rid)["answer"].values()) == ["Leave it"]


@pytest.mark.parametrize("legacy_deploy", [False, True])
def test_rollback_targets_original_branch_after_rebind(deploying, not_live, monkeypatch, legacy_deploy):
    req = fallback(deploying, not_live)
    assert req["release"]["branch"] == "production"
    if legacy_deploy:
        rec = release.load("o/r")
        rec["deploy"].pop("branch")
        release.save(rec)
    deploying.branches["staging"] = list(deploying.branches["production"])
    original_tip = deploying.branches["production"][-1]
    monkeypatch.setitem(config.settings, "deploy_branch", ["o/r=staging"])
    release.releases()
    assert release.load("o/r")["branch"] == "staging"
    assert deploy()["branch"] == "production"
    answer(req["id"], "Roll back")
    for _ in range(5):
        release.rollbacks()
    assert decisions.load(req["id"])["outcome"] == "Rolling back"
    assert deploying.branches["production"][-1] == "r90"
    assert deploying.branches["staging"][-1] == original_tip


def test_native_hook_defers_answer_during_hold(tmp_path, monkeypatch, capsys):
    card = LINK["card"]
    core.save_json(runs.run_dir(card) / "run.json", {
        "role": "coder", "state": {"name": "working"}, "problems": []})
    states.problem(card, "differs", "Confirmed mismatch")
    assert states.held(card)
    monkeypatch.setattr(bridge.signal, "signal", lambda *_: None)
    monkeypatch.setattr(bridge, "poll", lambda *_: None)
    bridge.wait(tmp_path, LINK, ASK)
    [req] = decisions.open_requests()
    (config.home() / "config.toml").touch()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "pg"]) == 0
    capsys.readouterr()
    req = decisions.load(req["id"])
    bridge.deliver(req, ASK["tool_input"])
    assert capsys.readouterr().out == ""
    assert decisions.load(req["id"])["status"] == "answered"
    assert states.held(card)


@pytest.mark.parametrize("during_patch", [False, True])
def test_rollback_preserves_record_answer(deploying, not_live, monkeypatch, during_patch):
    req = fallback(deploying, not_live, rollback_rule=["o/r=by-itself"])
    for _ in range(8):
        if deploy()["revert"]["step"] == "merged":
            break
        release.rollbacks()
    assert deploy()["revert"]["step"] == "merged"
    if during_patch:
        real = core.run

        def patch(argv, **kwargs):
            if argv[:4] == ["gh", "api", "-X", "PATCH"]:
                assert decisions.load(req["id"])["status"] == "open"
                answer(req["id"], "Record it")
            return real(argv, **kwargs)

        monkeypatch.setattr(core, "run", patch)
    else:
        answer(req["id"], "Record it")
    calls = []
    monkeypatch.setattr(publish, "open_issue", lambda *args: (calls.append(args), ("https://issue", True))[1])
    release.rollbacks()
    assert deploy()["sha"] == "r90"
    release.rollbacks()
    assert decisions.load(req["id"])["outcome"].startswith("Recorded")
    assert calls


def test_hold_during_deploy_read_defers_failure(deploying, released, monkeypatch):
    released()
    deploying.runs["c7"] = [deploy_run(conclusion="failure")]
    real = core.run

    def run(argv, **kwargs):
        answer = real(argv, **kwargs)
        if argv[:3] == ["gh", "run", "list"]:
            states.problem("t_7", "differs", "Confirmed while the deploy read was in flight")
        return answer

    monkeypatch.setattr(core, "run", run)
    release.deploys()
    assert states.held("t_7")
    assert deploy()["state"] != "failed"
    assert release.of("t_7")["state"] != "not-live"
    assert states.name_of("t_7") == "releasing"


def test_large_failed_release_publishes_bounded_evidence(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live)
    rec = release.load("o/r")
    for number in range(10, 250):
        card = f"t_{number}"
        sha = f"{number:040x}"
        rec["changes"].append({**rec["changes"][0], "card": card, "number": number,
                               "sha": sha, "title": "A" * 245, "merged_at": ""})
        rec["deploy"]["cards"].append(card)
        rec["deploy"]["commits"].append(sha)
    release.save(rec)
    posted = []
    monkeypatch.setattr(publish, "open_issue", lambda *args: (posted.append(args[2]), ("https://issue", True))[1])
    monkeypatch.setattr(publish, "issue_comment", lambda *args: posted.append(args[2]))
    answer(req["id"], "Record it")
    release.settle_failed("o/r", release.load("o/r"))
    assert decisions.load(req["id"])["status"] == "done"
    assert len(posted) > 1
    assert all(len(part.encode()) <= 64_000 for part in posted)
    assert "PR #249" in "".join(posted)


def test_not_live_publication_redacts_short_bearer_token(deploying, not_live, monkeypatch):
    command = "curl -H 'Authorization: Bearer abc123' https://x.test/health"
    req = fallback(deploying, not_live, live_check=[f"o/r={command}"])
    answer(req["id"], "Record it")
    posted = []

    def post(run, title, text, marker, since):
        posted.append(text)
        return "https://issue", True

    monkeypatch.setattr(publish, "open_issue", post)
    release.settle_failed("o/r", release.load("o/r"))
    assert "abc123" not in posted[0]
    assert decisions.load(req["id"])["outcome"] == "Recorded"


def test_hold_during_cleanup_read_defers_resolution(world, monkeypatch):
    resolvable(world)
    rid = decisions.create("build", "t_1")["id"]
    real = cleanup.pull_requests

    def prs(*args, **kwargs):
        result = real(*args, **kwargs)
        states.problem("t_1", "differs", "Confirmed while cleanup read the pull request")
        return result

    monkeypatch.setattr(cleanup, "pull_requests", prs)
    cleanup.resolve(False)
    assert states.held("t_1")
    assert progress.resolved_at("t_1") is None
    assert decisions.load(rid)["status"] == "open"


def test_archive_ends_unanswered_not_live(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live)
    monkeypatch.setattr(config, "load_file", lambda: None)
    assert cli.standalone(["archive", req["run_card"]]) == 0
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "Dismiss it"]) == 1
    saved = decisions.load(req["id"])
    assert saved["status"] == "stale" and saved["outcome"] == release.NO_ANSWER
    assert not saved.get("answer")


def test_archive_ends_the_current_failed_deploy_after_a_saved_answer(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live)
    answer(req["id"], "Record it")
    monkeypatch.setattr(publish, "open_issue", lambda *_: pytest.fail("archive started publication"))
    assert inbox.archive(argparse.Namespace(card=req["run_card"])) == 0
    release.rollbacks()
    assert decisions.load(req["id"])["outcome"] == release.ARCHIVED_ANSWER
    assert deploy()["state"] == "dismissed"


@pytest.mark.parametrize("published", [False, True])
def test_archive_settles_admitted_answer(deploying, not_live, monkeypatch, published):
    req = fallback(deploying, not_live)
    answer(req["id"], "Record it")
    transition = decisions.transition

    def post(*args):
        if published:
            return "https://issue", True
        raise core.CommandError("issue write unavailable")

    def interrupted(rid, statuses, target, **fields):
        if rid == req["id"] and target == "done":
            raise OSError("interrupted before settling the answer")
        return transition(rid, statuses, target, **fields)

    monkeypatch.setattr(publish, "open_issue", post)
    monkeypatch.setattr(decisions, "transition", interrupted)
    release.rollbacks()
    assert states.stored(req["run_card"])["next"]["to"] == "recorded"
    finished(deploying, "t_9", 9, "Change 9")
    deploying.merge(9, "Change 9")
    release.releases()
    assert deploy()["sha"] == "c9"
    monkeypatch.setattr(decisions, "transition", transition)
    monkeypatch.setattr(publish, "open_issue", lambda *_: pytest.fail("archive retried publication"))
    assert inbox.archive(argparse.Namespace(card=req["run_card"])) == 0
    assert states.name_of(req["run_card"]) == "gone"
    release.rollbacks()
    saved = decisions.load(req["id"])
    assert saved["status"] == "done"
    assert list(saved["answer"].values()) == ["Record it"]
    expected = "Recorded" if published else release.ARCHIVED_ANSWER
    assert saved["outcome"] == expected


def test_relay_cannot_answer_not_live(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live)
    monkeypatch.setattr(config, "load_file", lambda: None)
    monkeypatch.setenv("MUSTER_RELAY", "test-relay")
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "Record it"]) == 1
    assert decisions.load(req["id"])["status"] == "open"


@pytest.mark.parametrize("during_publication", [True, False])
def test_accepted_stop_cancels_terminal_publication_move(bug, monkeypatch, during_publication):
    asked(bug)
    card = bug["card"]
    bug_answer(bug, "Record it")

    def post(*args):
        if during_publication:
            with ThreadPoolExecutor(max_workers=1) as other:
                assert other.submit(stopping.request, card).result()["shutdown"]["phase"] == "requested"
            return "https://github.com/o/r/issues/99", True
        raise core.CommandError("interrupted publication")

    monkeypatch.setattr(publish, "open_issue", post)
    advance(bug)
    assert states.name_of(card) == "asking"
    if not during_publication:
        stopping.request(card)
    assert stopping.advance(card)["shutdown"]["phase"] == "stopped"
    assert states.name_of(card) == "stopped"


def test_open_legacy_not_live_offers_record(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live)
    first, = req["questions"]
    options = [first["options"][0], {"label": "Leave it", "description": "End here."}]
    decisions.update(req["id"], questions=[{**first, "options": options}], choices=[["Roll back", "Leave it"]])
    monkeypatch.setattr(config, "load_file", lambda: None)
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "Record it"]) == 0


def test_malformed_legacy_question_remains_readable():
    req = decisions.create("question", "t_1", ask="root-cause", choices=[["Fix it", "Leave it"]], questions=[{}])
    assert decisions.load(req["id"]) == req
    assert req in decisions.read_all(False)


@pytest.mark.parametrize("flag", [
    "-u 'health:fake-review-secret'",
    "--oauth2-bearer fake-review-secret",
    "--oauth2-bearer='fake-review-secret'",
    "--proxy-user 'health:fake-review-secret'",
    "--pass fake-review-secret",
    "-H 'Authorization:Bearer fake-review-secret'",
])
def test_publication_never_exposes_live_check_credential(deploying, not_live, monkeypatch, flag):
    req = fallback(deploying, not_live, live_check=[f"o/r=curl {flag} https://example.test/health"])
    sent = []
    monkeypatch.setattr(publish, "open_issue", lambda *args: (sent.append(args[2]), ("https://issue", True))[1])
    answer(req["id"], "Record it")
    release.rollbacks()
    assert sent
    assert "fake-review-secret" not in sent[0]


@pytest.mark.parametrize("tap", ["Record it", "Dismiss it"])
def test_supersession_preserves_saved_answer(deploying, not_live, monkeypatch, tap):
    req = fallback(deploying, not_live)
    sent = []
    monkeypatch.setattr(publish, "open_issue", lambda *args: (sent.append(args[2]), ("https://issue", True))[1])
    answer(req["id"], tap)
    finished(deploying, "t_9", 9, "Change 9")
    deploying.merge(9, "Change 9")
    release.releases()
    assert deploy()["sha"] == "c9"
    release.rollbacks()
    saved = decisions.load(req["id"])
    assert saved["answer"]
    assert saved["outcome"] == ("Recorded" if tap == "Record it" else "Dismissed")
    if tap == "Record it":
        assert len(sent) == 1 and "Change 9" not in sent[0]
    else:
        assert not sent


def test_rollback_follows_already_pushed_revert_when_publication_fails(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live, rollback_rule=["o/r=by-itself"])
    for _ in range(8):
        if deploy()["revert"]["step"] == "merged":
            break
        release.rollbacks()
    assert deploy()["revert"]["step"] == "merged"
    answer(req["id"], "Record it")

    def fail(*args):
        raise core.CommandError("synthetic publication unavailable")

    monkeypatch.setattr(publish, "open_issue", fail)
    for _ in range(8):
        release.rollbacks()
    assert deploying.branches["production"][-1] == "r90", (deploying.branches, [argv for argv, _ in deploying.calls if "-X" in argv], release.load("o/r")["moving"])
    assert deploy()["sha"] == "r90"
    assert decisions.load(req["id"])["status"] == "answered"
    assert states.stored(req["run_card"])["next"]["tries"] == states.TRIES
    deploying.runs["r90"] = [deploy_run()]
    release.deploys()
    assert release.of(req["run_card"])["state"] == "rolled-back"
    monkeypatch.setattr(publish, "open_issue", lambda *_: ("https://issue", True))
    assert adhoc.recover(req["run_card"]) == 0
    assert decisions.load(req["id"])["outcome"].startswith("Recorded")
    facts = states.facts(states.read(req["run_card"]))
    assert (facts["kind"], facts["change"]) == ("R", "rolled-back")
    assert states.name_of(req["run_card"]) == "recorded"
    assert states.fits("recorded", facts)


def test_adopted_legacy_replacement_replays_prior_settlement(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live)
    rid = req["id"]
    answer(rid, "maybe")
    # The old version crashed after creating a replacement, before saving its pointer.
    replacement = decisions.create("question", req["run_card"], **{key: req[key] for key in
        ("held", "wait", "run", "release", "questions", "choices")})
    real = release.end

    def interrupted(target, outcome):
        if target == rid:
            raise KeyboardInterrupt
        return real(target, outcome)

    monkeypatch.setattr(release, "end", interrupted)
    with pytest.raises(KeyboardInterrupt):
        release.rollbacks()
    assert deploy()["request"] == replacement["id"]
    monkeypatch.setattr(release, "end", real)
    answer(replacement["id"], "Dismiss it")
    release.rollbacks()
    assert decisions.load(replacement["id"])["status"] == "done"
    assert decisions.load(rid)["status"] == "done"


def test_root_publication_redacts_debugger_evidence(bug, monkeypatch):
    credential = "review-placeholder-only"
    asked(bug, repro=f"curl https://health:{credential}@example.test/health")
    sent = []
    monkeypatch.setattr(publish, "open_issue", lambda *args: (sent.append(args[2]), ("https://issue", True))[1])
    bug_answer(bug, "Record it")
    advance(bug)
    assert sent
    assert credential not in sent[0]


def test_unenrolled_carrier_hold_at_branch_update(shipped, monkeypatch):
    finished(shipped, "t_6", 6, "Change 6")
    shipped.merge(6, "Change 6")
    rid = merged_and_asked(shipped, "t_7", 7)
    # Delay the carrier's enrollment, as if its merge had yet to be observed by muster.
    record = release.load("o/r")
    record["changes"] = [c for c in record["changes"] if c["card"] != "t_6"]
    release.save(record)
    answer(rid, release.NOW)
    real_records = status.records

    def records(*args, **kwargs):
        for row in real_records(*args, **kwargs):
            yield row
            if row[0] == "t_6" and (release.load("o/r").get("moving") or {}).get("sha") == "c7":
                with ThreadPoolExecutor(max_workers=1) as other:
                    other.submit(states.problem, "t_6", "differs", "competing observer confirmed the mismatch").result()
    monkeypatch.setattr(status, "records", records)
    assert shipped.branches["production"][-1] != "c7"

    with pytest.raises(release.Held):
        release.advance("o/r", release.load("o/r"), "c7")
    assert states.held("t_6")
    assert shipped.branches["production"][-1] != "c7"


@pytest.mark.parametrize("fallback_record", [False, True])
def test_old_snapshot_quoted_native_credential(monkeypatch, fallback_record):
    evidence = "curl --proxy-pass 'review-marker-A review-marker-B' https://example.test"
    text = evidence if fallback_record else pipeline.root_script(evidence)
    sent = []
    monkeypatch.setattr(publish, "open_issue", lambda *a: (sent.append(a[2]), ("https://issue", True))[1])
    effects.publish_root("t_7", {"fallback": fallback_record, "record": {
        "repo": "o/r", "text": text, "title": "Evidence", "issue": None, "marker": "probe", "since": "today",
    }}, 0)
    assert "review-marker-B" not in sent[0], sent[0]


@pytest.mark.parametrize("held_during_read", [False, True])
@pytest.mark.parametrize("whole_pass", [False, True])
def test_unreadable_unenrolled_candidate_only_blocks_when_held(shipped, monkeypatch, held_during_read, whole_pass):
    if whole_pass:
        rid = merged_and_asked(shipped, "t_7", 7)
        answer(rid, release.NOW)
    else:
        shipped.merge(7, "Change 7")
    finished(shipped, "t_1", 91)
    rec = release.load("o/r")
    assert not states.held("t_1")
    assert not any(change["card"] == "t_1" for change in rec["changes"])
    rec.update(branch="production", base="main")
    real = core.run

    def command(argv, **kw):
        if argv[:4] == ["gh", "pr", "view", "https://github.com/o/r/pull/91"]:
            if held_during_read:
                states.problem("t_1", "differs", "mismatch confirmed during an unreadable pull request")
            raise core.CommandError("unrelated pull request unavailable")
        return real(argv, **kw)

    monkeypatch.setattr(core, "run", command)
    if whole_pass:
        release.releases()
        assert shipped.branches["production"][-1] == ("c0" if held_during_read else "c7")
    elif held_during_read:
        with pytest.raises(release.Held):
            release.advance("o/r", rec, "c7")
        assert shipped.branches["production"] == ["c0"]
    else:
        release.advance("o/r", rec, "c7")
        assert shipped.branches["production"][-1] == "c7"


def test_stateless_dismiss_crash_then_supersede(deploying, not_live, monkeypatch):
    req = fallback(deploying, not_live)
    rid = req["id"]
    full_access(deploying, req["run_card"], 7)
    assert states.stored(req["run_card"]) is None
    answer(rid, "Dismiss it")
    real = effects.EFFECTS["end_request"]

    def crash(*a):
        raise KeyboardInterrupt

    monkeypatch.setitem(effects.EFFECTS, "end_request", (real[0], crash))
    with pytest.raises(KeyboardInterrupt):
        release.settle_failed("o/r", release.load("o/r"))
    assert deploy()["state"] == "dismissed"
    monkeypatch.setitem(effects.EFFECTS, "end_request", real)
    finished(deploying, "t_9", 9, "Change 9")
    deploying.merge(9, "Change 9")
    release.releases()
    assert deploy()["sha"] == "c9"
    release.rollbacks()
    assert decisions.load(rid)["outcome"] == "Dismissed"


@pytest.mark.parametrize("held", [False, True])
def test_unreadable_enrolled_ancestry_only_blocks_when_held(shipped, monkeypatch, held):
    finished(shipped, "t_1", 91)
    shipped.merge(7, "Change 7")
    rec = release.load("o/r")
    rec.update(branch="production", base="main")
    rec["changes"] = [{"card": "t_1", "sha": "c91", "state": "merged"}]
    if held:
        states.problem("t_1", "differs", "mismatch before unreadable ancestry")
    real = core.run

    def command(argv, **kw):
        if argv[:3] == ["gh", "api", "repos/o/r/compare/c7...c91"]:
            raise core.CommandError("unrelated ancestry unavailable")
        return real(argv, **kw)

    monkeypatch.setattr(core, "run", command)
    if held:
        with pytest.raises(release.Held):
            release.advance("o/r", rec, "c7")
        assert shipped.branches["production"] == ["c0"]
    else:
        release.advance("o/r", rec, "c7")
        assert shipped.branches["production"][-1] == "c7"

"""core: the approver's newest agent-ready label → one run id → one herdr pane."""

import argparse
import fcntl
import json
import os
import shlex
import shutil
import sys
import time
from pathlib import Path

import pytest

import muster.core as core
import muster.intake as intake
import muster.launcher as launcher
from muster import config, runs
from tests import stored
from tests.fake_herdr import World, starts

REPO = "Radical-Candor-LLC/radicalcandorai"
JASON = {"login": "jasonrr", "id": 108170}
OTHER = {"login": "someone", "id": 1}


@pytest.fixture(autouse=True)
def issue_id(monkeypatch):
    """The id intake draws for a new label event (runs.new_id): the one these tests name."""
    monkeypatch.setattr(runs, "new_id", lambda: "t_abc123")


def tick(dry_run=False):
    return intake.tick(argparse.Namespace(dry_run=dry_run))


def recover(card, resend=False, adopt=False):
    return intake.recover(argparse.Namespace(card=card, resend=resend, adopt=adopt))


def labeled(actor, event_id, at, name="agent-ready"):
    return {"id": event_id, "event": "labeled", "actor": actor, "label": {"name": name}, "created_at": at}


def test_approval_is_the_newest_agent_ready_label_event_by_the_approver():
    assert intake.approval([labeled(JASON, 10, "2026-09-16T10:00:00Z")])["id"] == 10


def test_a_label_by_anyone_else_is_refused():
    assert intake.approval([labeled(OTHER, 11, "2026-09-16T10:00:00Z")]) is None


def test_a_relabel_by_someone_else_after_the_approver_is_refused():
    events = [
        labeled(JASON, 10, "2026-09-16T10:00:00Z"),
        {"id": 12, "event": "unlabeled", "actor": OTHER, "label": {"name": "agent-ready"},
         "created_at": "2026-09-16T11:00:00Z"},
        labeled(OTHER, 13, "2026-09-16T12:00:00Z"),
    ]
    assert intake.approval(events) is None


def test_another_label_name_or_no_label_event_is_refused():
    assert intake.approval([labeled(JASON, 14, "2026-09-16T10:00:00Z", name="bug")]) is None
    assert intake.approval([]) is None


def test_matching_login_with_a_different_id_is_refused():
    assert intake.approval([labeled({"login": "jasonrr", "id": 2}, 15, "2026-09-16T10:00:00Z")]) is None


def test_approver_login_case_insensitive():
    assert intake.approval([labeled({"login": "JasonRR", "id": 108170}, 16, "2026-09-16T10:00:00Z")])["id"] == 16
    assert intake.approval([labeled({"login": "JASONRR", "id": 2}, 17, "2026-09-16T10:00:00Z")]) is None


SENTRY = {"login": "sentry[bot]", "id": 39604003}
WHO = {**SENTRY, "label": "automatic-approval"}


def bot_issue(user=SENTRY, labels=("agent-ready", "automatic-approval")):
    return {"number": 397, "title": "Add a unit test", "state": "open", "user": user,
            "labels": [{"name": name} for name in labels]}


def bot_events(main=SENTRY, auto=SENTRY):
    return [labeled(main, 407, "2026-09-16T10:00:00Z"),
            labeled(auto, 408, "2026-09-16T10:00:01Z", name="automatic-approval")]


@pytest.fixture
def sentry_rule(monkeypatch):
    monkeypatch.setitem(config.settings, "auto_approvers", [{**SENTRY, "repos": [REPO.lower()]}])


def test_a_bot_opened_issue_with_both_labels_is_approved_by_its_main_label_event(sentry_rule):
    event, who = intake.automatic(REPO, bot_issue(), bot_events())
    assert event["id"] == 407 and who == WHO  # the main label's event, which recover checks the card against


@pytest.mark.parametrize("case", ["relabeled-by-human", "repo-not-listed", "opened-by-someone-else",
                                  "entry-label-gone", "id-mismatch", "main-label-by-human"])
def test_an_automatic_approval_is_refused(sentry_rule, monkeypatch, case):
    issue, events, repo = bot_issue(), bot_events(), REPO
    if case == "relabeled-by-human":
        events.append(labeled(JASON, 409, "2026-09-17T10:00:00Z", name="automatic-approval"))
    elif case == "repo-not-listed":
        repo = "Radical-Candor-LLC/radicalcandorwebsite"
    elif case == "opened-by-someone-else":
        issue = bot_issue(user=OTHER)
    elif case == "entry-label-gone":
        issue = bot_issue(labels=("agent-ready",))
    elif case == "id-mismatch":
        issue, events = bot_issue(user={**SENTRY, "id": 1}), bot_events({**SENTRY, "id": 1}, {**SENTRY, "id": 1})
    else:
        events.append(labeled(OTHER, 409, "2026-09-17T10:00:00Z"))
    assert intake.automatic(repo, issue, events) is None
    assert intake.approve(repo, issue, events) == (None, None)


def test_the_second_entry_that_matches_is_the_approver(monkeypatch):
    other = {"login": "other[bot]", "id": 5, "repos": [REPO]}
    monkeypatch.setitem(config.settings, "auto_approvers", [other, {**SENTRY, "label": "Sentry-OK", "repos": [REPO]}])
    events = bot_events()[:1] + [labeled(SENTRY, 408, "2026-09-16T10:00:01Z", name="sentry-ok")]
    assert intake.automatic(REPO, bot_issue(labels=("agent-ready", "sentry-ok")), events)[1] == {**SENTRY, "label": "Sentry-OK"}


def test_a_bot_relabel_after_the_human_is_an_automatic_approval(sentry_rule):
    events = [labeled(JASON, 300, "2026-09-15T10:00:00Z")] + bot_events()
    assert intake.approve(REPO, bot_issue(), events) == (events[1], WHO)


def test_no_auto_approvers_leaves_the_human_rule_alone():
    assert config.settings["auto_approvers"] == []
    assert intake.approve(REPO, bot_issue(), bot_events()) == (None, None)
    human = [labeled(JASON, 10, "2026-09-16T10:00:00Z")]
    assert intake.approve(REPO, {"number": 1, "labels": []}, human) == (human[0], None)


def fake_world(tmp_path, calls, failing_repo=None, fail_on=None, branches=(), world=None, labels=()):
    """Stubs gh; herdr, git and `gh pr list` are fake_herdr's World.
    `fail_on(argv)` true → that call raises. `branches` are checkouts made earlier by nobody we know."""
    world = world or World(tmp_path)
    clone = config.repos()[REPO][0]
    for b in branches:
        world.worktree(clone, b, path=tmp_path / "elsewhere" / b.replace("/", "-"))
    worktree = core.worktrees_dir() / clone.name / "muster-397"
    git_dir = tmp_path / "gitdirs" / "muster-397"

    def fake_run(argv, env=None, timeout=300):
        if fail_on and fail_on(argv):
            calls.append(argv)
            raise core.CommandError(f"{' '.join(argv[:3])}: exit 1\nboom")
        if argv[:2] == ["git", "-C"] and argv[3:5] == ["branch", "--list"]:
            return ""
        out = world.handle(argv)
        if out is not None:
            calls.append(argv)
            return out
        calls.append(argv)
        if argv[:2] == ["gh", "api"] and "/issues?" in argv[-1]:
            repo = argv[-1].split("repos/")[1].split("/issues?")[0]
            if repo == failing_repo:
                raise core.CommandError("gh api: exit 4")
            if repo != REPO:
                return ""
            assert "labels=agent-ready" in argv[-1] and "state=open" in argv[-1] and "--paginate" in argv
            return "\n".join(json.dumps(i) for i in [
                {"number": 397, "title": "Add a unit test", "labels": [{"name": n} for n in labels]},
                {"number": 5, "title": "Not approved", "labels": []},
                {"number": 6, "title": "A PR with the label", "labels": [], "pull_request": {"url": "x"}},
            ]) + "\n"
        if argv[:2] == ["gh", "api"] and argv[-1].endswith("/comments?per_page=100"):
            return "[]"
        if argv[:2] == ["gh", "api"] and argv[-1].endswith(f"repos/{REPO}/issues/397"):
            return json.dumps({"number": 397, "title": "Add a unit test", "state": "open", "body": "",
                               "labels": [{"name": n} for n in labels]})
        if argv[:2] == ["gh", "api"]:
            number = int(argv[-1].split("/issues/")[1].split("/")[0])
            actor = JASON if number == 397 else OTHER
            return json.dumps(labeled(actor, 10 + number, "2026-09-16T10:00:00Z")) + "\n"
        raise AssertionError(argv)
    fake_run.world = world
    return fake_run, worktree, git_dir


def test_gate_skips_missing_clone(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    skipped = list(config.repos())[2]
    clone = config.repos()[skipped][0]
    shutil.rmtree(clone / ".git")
    assert tick() == 0
    assert not any(skipped in c[-1] for c in calls if c[:2] == ["gh", "api"])
    assert f"{skipped}: skipped, clone {clone} has no .git" in capsys.readouterr().out


def test_a_held_lock_means_another_tick_is_running_and_this_one_does_nothing(tmp_path, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(core, "run", fake_world(tmp_path, calls)[0])
    core.lock_path("tick").parent.mkdir(parents=True, exist_ok=True)
    with open(core.lock_path("tick"), "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert tick() == 0
        assert tick(dry_run=True) == 2
        assert "busy; settings were not checked" in capsys.readouterr().err
    assert calls == []


def test_pane_env_expands_a_tilde_gh_config_dir(monkeypatch):
    monkeypatch.setitem(config.settings, "gh_config_dir", "~/.config/gh-bot")
    expected = str(Path("~/.config/gh-bot").expanduser())
    assert f"GH_CONFIG_DIR={expected}" in launcher.pane_env()


def test_pane_env_carries_musters_home_and_marks_the_pane():
    assert launcher.pane_env()[:2] == [f"MUSTER_HOME={config.home()}", "MUSTER_PANE=1"]


def test_approval_label_name_is_case_insensitive():
    assert intake.approval([labeled(JASON, 18, "2026-09-16T10:00:00Z", name="Agent-Ready")])["id"] == 18


def test_the_issue_query_url_encodes_the_label(tmp_path, monkeypatch):
    monkeypatch.setitem(config.settings, "label", "ready & go")
    calls = []
    monkeypatch.setattr(core, "run", lambda argv: calls.append(argv) or "")
    intake.intake(REPO)
    assert "labels=ready%20%26%20go&" in calls[0][-1]


def test_a_command_error_never_carries_a_token():
    """CommandError text reaches card bodies (setup_trouble) and logs: a token gh or git echoes is cut first."""
    with pytest.raises(core.CommandError) as e:
        core.run(["sh", "-c", "echo ghp_ABCDEF0123 github_pat_11AB_cd >&2; exit 1", "ghs_inargv9"])
    assert "ghp_" not in str(e.value) and "github_pat_" not in str(e.value) and "[redacted]" in str(e.value)
    assert core.SECRET.sub("[redacted]", "highs_x token=ghp_abc") == "highs_x token=[redacted]"


def test_a_github_token_right_after_an_escape_in_a_repr_is_redacted():
    shown = str(KeyError("x\nghp_ABCDEF0123")) + " " + repr("\x0bghs_ABCDEF0123") + " " + repr("\tgithub_pat_11AB")
    assert "\\nghp_" in shown  # the repr writes the newline as two characters
    out = core.SECRET.sub("[redacted]", shown)
    assert "ghp_" not in out and "ghs_" not in out and "github_pat_" not in out, out
    assert core.SECRET.sub("[redacted]", "\\nothing_ghp_x knghp_y") == "\\nothing_ghp_x knghp_y"
    for text in (repr(chr(0x200b) + "ghp_ABCDEF0123"), json.dumps(chr(0xe9) + "ghp_ABCDEF0123"), "\\x0Bghp_ABCDEF0123",
                 repr(chr(0xe0001) + "ghp_ABCDEF0123")):
        assert "ABCDEF" not in core.SECRET.sub("[redacted]", text), text


def test_any_secret_right_after_an_escape_is_hidden_on_a_card():
    """Every gitleaks rule that starts at a word break, not only GitHub's (#250)."""
    key = "AKIA" + "Q3EGRZ7T5ZXH4BLW"
    for text in (repr("x\n" + key), json.dumps(chr(0x2028) + key), "plain " + key):
        assert key[4:] not in core.display(text), text


def test_a_command_error_keeps_the_commands_own_output_redacted_and_its_text_unchanged():
    """Issue 364: a verify command prints its failures on stdout. The error keeps both streams for the verify
    path (sandbox.check), and its text stays stderr only, as every other caller reads it."""
    with pytest.raises(core.CommandError) as e:
        core.run(["sh", "-c", "echo '1 failed, 3 passed'; echo ghp_ABCDEF0123; echo oops >&2; exit 1"])
    assert e.value.stdout == "1 failed, 3 passed\n[redacted]\n"
    assert e.value.stderr == "oops\n"
    # argv[:3] holds the whole script, so the message's token is hidden too; stdout is not in the message
    assert str(e.value) == "sh -c echo '1 failed, 3 passed'; echo [redacted]; echo oops >&2; exit 1: exit 1\noops"


def test_a_command_error_made_by_hand_has_empty_output():
    error = core.CommandError("gh issue create: printed no issue URL")
    assert (str(error), error.stdout, error.stderr) == ("gh issue create: printed no issue URL", "", "")


def test_a_timed_out_command_keeps_what_it_printed_before_it_hung():
    """Issue 364: a check that prints its failure and then hangs. Its group is killed, then its output is read."""
    with pytest.raises(core.CommandError) as e:
        core.run(["sh", "-c", "echo 'FAILED x'; echo ghp_ABCDEF0123 >&2; sleep 30"], timeout=1)
    assert str(e.value) == "sh -c echo 'FAILED x'; echo [redacted] >&2; sleep 30: no answer in 1 s"
    assert (e.value.stdout, e.value.stderr) == ("FAILED x\n", "[redacted]\n")


def test_a_timed_out_command_whose_grandchild_holds_the_pipes_still_ends(monkeypatch):
    """A grandchild that left the group (setsid) keeps the pipes open: the read gives up after KILLED_WAIT."""
    monkeypatch.setattr(core, "KILLED_WAIT", 1)
    script = ("import os, time\nprint('FAILED x', flush=True)\n"
              "if os.fork() == 0:\n    os.setsid()\n    time.sleep(5)\n    os._exit(0)\ntime.sleep(30)")
    started = time.monotonic()
    with pytest.raises(core.CommandError, match="no answer in 1 s") as e:
        core.run([sys.executable, "-c", script], timeout=1)
    assert time.monotonic() - started < 4
    assert (e.value.stdout, e.value.stderr) == ("", "")


def test_a_timed_out_command_that_is_already_dead_still_says_it_timed_out(monkeypatch):
    """The command ended, but a grandchild that left the group holds the pipes. macOS answers EPERM for the group,
    which holds only the dead command (issue 884): the error is still the timeout."""
    monkeypatch.setattr(core, "KILLED_WAIT", 1)
    script = "import os, time\nif os.fork() == 0:\n    os.setsid()\n    time.sleep(4)\n    os._exit(0)"
    with pytest.raises(core.CommandError, match="no answer in 1 s"):
        core.run([sys.executable, "-c", script], timeout=1)


def test_a_timed_out_command_killed_inside_a_character_keeps_what_it_printed():
    """Python writes to a pipe in blocks, so the kill can cut a two-byte character in two. The failure printed first
    must stay (issue 364): the cut byte becomes U+FFFD, and the error is still a CommandError."""
    with pytest.raises(core.CommandError, match="no answer in 1 s") as e:
        core.run(["sh", "-c", r"printf 'FAILED t.py::x\nok \342\234'; sleep 30"], timeout=1)
    assert (e.value.stdout, e.value.stderr) == ("FAILED t.py::x\nok �", "")


def test_a_failed_command_keeps_a_stdout_that_is_not_text():
    with pytest.raises(core.CommandError) as e:
        core.run(["sh", "-c", r"printf 'FAILED t.py::x\n\377\n'; exit 1"])
    assert e.value.stdout == "FAILED t.py::x\n�\n"


@pytest.mark.parametrize("script", [r"printf '\377'", r"printf '\377' >&2", r"printf '\377' >&2; exit 1"])
def test_a_command_whose_returned_text_or_error_text_is_not_text_still_raises_unicode_decode_error(script):
    """release.py reads these as "not text": what core.run returns, and the stderr in an error's text, stay strict."""
    with pytest.raises(UnicodeDecodeError):
        core.run(["sh", "-c", script])


def test_run_still_turns_carriage_returns_into_newlines():
    assert core.run(["sh", "-c", r"printf 'a\r\nb\rc\n'"]) == "a\nb\nc\n"


# auto_approvers: a listed bot's own issue launches, briefed as a bug and never attributed to the approver


def bot_world(tmp_path, calls, issue=None):
    """fake_world, but issue 397 is the Sentry bot's, labeled by it with both labels."""
    issue = issue or bot_issue()
    base = fake_world(tmp_path, calls)[0]

    def run(argv, env=None, timeout=300):
        if argv[:2] == ["gh", "api"] and f"repos/{REPO}/issues?" in argv[-1]:
            calls.append(argv)
            return json.dumps(issue) + "\n"
        if argv[:2] == ["gh", "api"] and "/issues/397/timeline" in argv[-1]:
            calls.append(argv)
            return "\n".join(json.dumps(e) for e in bot_events()) + "\n"
        return base(argv)
    run.world = base.world
    return run


def test_without_a_rule_the_bot_issue_is_skipped(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(core, "run", bot_world(tmp_path, []))
    assert tick() == 0
    assert "no auto_approvers entry approves it" in capsys.readouterr().out



def fake_exit(monkeypatch):
    class Exits:
        pid, returncode = 0, 1

        def __init__(self, argv, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def communicate(self, timeout=None):
            return b'{"ok": false, "error": {"code": "x_y"}}', b""  # core.run reads bytes and decodes them

    monkeypatch.setattr(core.subprocess, "Popen", Exits)


def test_run_keeps_orcas_stdout_error(monkeypatch):
    fake_exit(monkeypatch)
    with pytest.raises(core.CommandError) as err:
        core.run(["orca", "status"])
    assert "x_y" in str(err.value)


def test_run_does_not_add_stdout_for_other_commands(monkeypatch):
    fake_exit(monkeypatch)
    with pytest.raises(core.CommandError) as err:
        core.run(["gh", "status"])
    assert "x_y" not in str(err.value)


def test_prepare_env_finds_orca_and_lsof_under_crons_path(monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    core.prepare_env()
    path = os.environ["PATH"].split(":")
    assert "/Applications/Orca.app/Contents/Resources/bin" in path and "/usr/sbin" in path


def test_issue_data_is_two_gh_reads_and_refuses_what_is_not_an_open_issue(monkeypatch):
    calls = []
    issue = {"number": 7, "state": "open", "title": "t", "body": "b"}

    def fake(argv):
        calls.append(argv)
        if argv[-1].endswith("repos/o/r/issues/7"):
            return json.dumps(issue)
        assert argv[-1].endswith("repos/o/r/issues/7/comments?per_page=100")
        return "[]"

    monkeypatch.setattr(core, "run", fake)
    assert intake.issue_data("o/r", 7) == (issue, [])
    assert [argv[:2] for argv in calls] == [["gh", "api"]] * 2
    for change in ({"state": "closed"}, {"pull_request": {"url": "x"}}):
        issue = {"number": 7, "state": "open", "title": "t", "body": "b", **change}
        with pytest.raises(core.LaunchError, match="is not an open issue"):
            intake.issue_data("o/r", 7)


def start_run(tmp_path, monkeypatch, calls, launch=None, **world):
    """The sandboxed route over fake_world; adhoc.launch_run is a recorder that appends to calls."""
    from muster import adhoc

    monkeypatch.setattr(intake, "unwalled_reason", lambda: None)
    fake, _, _ = fake_world(tmp_path, calls, **world)
    monkeypatch.setattr(core, "run", fake)

    def recorder(*args, **kwargs):
        calls.append(("launch_run", args, kwargs))
        if isinstance(launch, Exception):
            raise launch
        return {"state": "working", "pane": "p"}

    monkeypatch.setattr(adhoc, "launch_run", recorder)


def test_a_labelled_bug_is_started_with_the_issue_as_data(tmp_path, monkeypatch):
    from muster import pipeline

    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    assert tick() == 0
    [run] = [c for c in calls if c[0] == "launch_run"]
    _, args, kwargs = run
    assert kwargs["bug"] == pipeline.BUG_FROM_ISSUE and kwargs["issue"] == 397 and kwargs["card"] == "t_abc123"
    assert args[1] is None and args[2] == "Add a unit test"
    assert not starts(calls)


def test_an_approved_issue_gets_one_run(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    assert tick() == 0
    # one active path: never the Docker dispatcher, never an assignee
    assert not any("dispatch" in c or "--assignee" in c for c in calls if isinstance(c, list))
    assert [c[2]["card"] for c in calls if c[0] == "launch_run"] == ["t_abc123"]
    out = capsys.readouterr().out
    assert f"{REPO}#5 skipped" in out and "#6" not in out


def test_a_label_whose_agent_cannot_be_shut_in_starts_nothing_and_records_start_needed(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    monkeypatch.setattr(intake, "unwalled_reason", lambda: "omp cannot be shut in on Orca")
    assert tick() == 0
    assert not any(c[0] == "launch_run" for c in calls)
    assert not starts(calls)
    record = json.loads((core.intake_dir() / "t_abc123" / "start-needed.json").read_text())
    assert (record["repo"], record["issue"], record["reason"]) == (REPO, 397, "omp cannot be shut in on Orca")
    assert "start needed: omp cannot be shut in on Orca" in capsys.readouterr().out
    assert tick() == 0  # a second tick comes to need_start again: the same record, and it is not said again
    out = capsys.readouterr().out
    assert "start needed" not in out and "record exists" not in out


def test_a_start_needed_record_goes_when_a_run_can_take_the_issue(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    monkeypatch.setattr(intake, "unwalled_reason", lambda: "omp cannot be shut in on Orca")
    assert tick() == 0
    monkeypatch.setattr(intake, "unwalled_reason", lambda: None)  # the agent kind was changed
    assert tick() == 0
    assert [c for c in calls if c[0] == "launch_run"]
    assert not (core.intake_dir() / "t_abc123" / "start-needed.json").exists()


def test_a_run_that_took_a_start_needed_issue_ends_its_row_for_good(tmp_path, monkeypatch, capsys):
    # launch --issue N --agent claude takes the record's id, as it takes a "design needed" one. The run is done and the
    # label is still on: the row does not come back under the same label event.
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    monkeypatch.setattr(intake, "unwalled_reason", lambda: "omp cannot be shut in on Orca")
    core.save_json(core.intake_dir() / "t_s" / "start-needed.json", {"card": "t_s", "repo": REPO, "issue": 397,
                   "title": "Add a unit test", "event": 407, "reason": "omp cannot be shut in on Orca"})
    assert intake.issue_card(REPO, 397) == "t_s"
    core.save_json(config.data_dir() / "runs" / "t_s" / "run.json", {"card": "t_s", "repo": REPO, "issue": 397})
    monkeypatch.setattr(intake, "issue_run", lambda repo, number: None)  # the run is over
    assert tick() == 0
    assert not (core.intake_dir() / "t_abc123" / "start-needed.json").exists()
    assert "already started run t_s; a new label event is needed" in capsys.readouterr().out


def test_a_label_event_takes_the_id_of_its_record_again(tmp_path, monkeypatch, capsys):
    start_run(tmp_path, monkeypatch, [])
    core.save_json(core.intake_dir() / "t_rec" / "needed.json",
                   {"card": "t_rec", "repo": REPO.upper(), "issue": 397, "title": "Add a unit test", "event": 407,
                    "cued": True})
    monkeypatch.setattr(runs, "new_id", lambda: pytest.fail("a new id"))
    assert tick() == 0
    assert f"{REPO}#397 task t_rec record exists" in capsys.readouterr().out


def test_a_label_event_with_two_old_ids_takes_the_one_whose_start_failed(tmp_path, monkeypatch, capsys):
    """An older muster gave one label event a second id after a person archived its failed start: the first id keeps its
    started.json and sorts first, and the second has the "start failed" row. That row holds: nothing starts again."""
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    rec = {"repo": REPO, "issue": 397, "event": 407, "title": "Add a unit test", "reason": "r"}
    for card, name in (("t_old", "started.json"), ("t_two", "started.json"), ("t_two", "start-failed.json")):
        core.save_json(core.intake_dir() / card / name, {"card": card, **rec})
    assert tick() == 0
    assert [c for c in calls if c[0] == "launch_run"] == []
    assert f"{REPO}#397 task t_two record exists" in capsys.readouterr().out


def test_a_bug_start_a_killed_tick_left_is_started_again_with_the_same_id(tmp_path, monkeypatch):
    """A tick killed between start_bug_run's record and its launch: the next tick starts the run with the record's id."""
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    core.save_json(core.intake_dir() / "t_old" / "started.json", {"card": "t_old", "repo": REPO, "issue": 397, "event": 407})
    assert tick() == 0
    [(_, _, kwargs)] = [c for c in calls if c[0] == "launch_run"]
    assert kwargs["card"] == "t_old"


def test_an_issue_record_with_no_run_is_open_while_its_file_exists():
    core.save_json(core.intake_dir() / "t_rec" / "needed.json",
                   {"card": "t_rec", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 407, "cued": True})
    stored.old_card("t_rec", "archived")
    assert intake.issue_card(REPO, 397) == "t_rec"


def test_a_failing_repository_is_reported_and_the_rest_still_run(tmp_path, monkeypatch, capsys):
    calls = []
    failing = list(config.repos())[1]
    start_run(tmp_path, monkeypatch, calls, failing_repo=failing)
    assert tick() == 1
    out = capsys.readouterr().out
    assert f"{failing}: gh api: exit 4" in out
    assert f"{REPO}#397 task t_abc123: design needed" in out


def test_one_issue_with_a_failing_timeline_is_named_and_the_next_issue_still_runs(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    base = core.run
    monkeypatch.setattr(core, "run",
                        lambda a, env=None, timeout=300: ("[]\n" if a[:2] == ["gh", "api"] and "/issues/5/timeline" in a[-1]
                                             else base(a)))
    assert tick() == 1
    out = capsys.readouterr().out
    assert f"{REPO}#5: " in out and f"{REPO}#397 task t_abc123: design needed" in out


def test_recover_of_a_card_without_a_run_record_says_to_label_again(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(core, "run", fake_world(tmp_path, [])[0])
    assert recover("t_nope") == 1
    err = capsys.readouterr().err
    assert "no run record (runs/t_nope/run.json)" in err and "put the label on the issue again" in err


def test_a_bot_approved_issue_starts_as_a_bug_attributed_to_the_bot(tmp_path, monkeypatch, sentry_rule):
    from muster import pipeline

    calls = []
    start_run(tmp_path, monkeypatch, calls)
    monkeypatch.setattr(core, "run", bot_world(tmp_path, calls))
    assert tick() == 0
    [run] = [c for c in calls if c[0] == "launch_run"]
    assert run[2]["bug"] == pipeline.BUG_FROM_ISSUE
    assert json.loads((core.intake_dir() / "t_abc123" / "started.json").read_text())["event"] == 407


def test_dry_run_says_an_issue_would_start_automatically(tmp_path, monkeypatch, sentry_rule, capsys):
    start_run(tmp_path, monkeypatch, [])
    monkeypatch.setattr(core, "run", bot_world(tmp_path, []))
    assert tick(dry_run=True) == 0
    assert f"{REPO}#397 would start a bug run (automatic): {REPO}#397@407" in capsys.readouterr().out


def test_a_labelled_feature_records_design_needed_and_starts_nothing(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    assert tick() == 0
    assert not any(c[0] == "launch_run" for c in calls)
    record = json.loads((core.intake_dir() / "t_abc123" / "needed.json").read_text())
    assert record == {"card": "t_abc123", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 407,
                      "cued": True}


def test_a_second_tick_leaves_a_waiting_design_needed_record_alone(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    core.save_json(core.intake_dir() / "t_abc123" / "needed.json",
                   {"card": "t_abc123", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 407,
                    "cue": "t_cue", "cued": True})
    before = (core.intake_dir() / "t_abc123" / "needed.json").read_text()
    assert tick() == 0
    assert "record exists" in capsys.readouterr().out
    assert (core.intake_dir() / "t_abc123" / "needed.json").read_text() == before


def test_an_issue_a_live_run_names_gets_no_card(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    stored.make("t_run", {"repo": REPO, "issue": 397}, "working")
    assert tick() == 0
    assert f"{REPO}#397 skipped: run t_run already works on it" in capsys.readouterr().out


def test_a_record_a_finished_run_took_is_skipped_whatever_an_old_card_says(tmp_path, monkeypatch):
    start_run(tmp_path, monkeypatch, [])
    for card, took in (("t_took", True), ("t_free", False)):
        core.save_json(core.intake_dir() / card / "needed.json",
                       {"card": card, "repo": REPO, "issue": 55, "title": "T", "event": 1, "cue": "c"})
        if took:
            stored.make(card, {"repo": REPO}, "finished")
    stored.old_card("t_free", "archived")  # not read: a record no run took is open while its file exists
    assert intake.issue_card(REPO, 55) == "t_free"
    (core.intake_dir() / "t_free" / "needed.json").unlink()
    assert intake.issue_card(REPO, 55) is None


def test_a_design_needed_record_is_closed_when_its_issue_leaves_the_list(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    old = core.intake_dir() / "t_old" / "needed.json"
    core.save_json(old, {"card": "t_old", "repo": REPO, "issue": 900, "title": "Gone", "event": 1, "cue": "t_cue900"})
    assert tick() == 0
    assert not old.exists()
    assert f"{REPO}#900: design-needed record closed, the issue left the list" in capsys.readouterr().out


def test_a_failed_run_start_is_recorded_and_blocks_no_card(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls, launch=core.LaunchError("--role needs the sandbox runtime"),
               labels=("bug",))
    assert tick() == 1
    failed = intake.start_failure("t_abc123")
    assert "remove the agent-ready label, wait one tick, and apply it again" in failed["reason"]
    assert failed["what"] == "run start" and "To retry:" in failed["reason"] and failed["event"] == 407


def test_dry_run_names_the_route(tmp_path, monkeypatch, capsys):
    calls = []
    (tmp_path / "bug").mkdir()
    (tmp_path / "feature").mkdir()
    start_run(tmp_path / "bug", monkeypatch, calls, labels=("bug",))
    assert tick(dry_run=True) == 0
    assert all(c[:2] == ["gh", "api"] for c in calls if isinstance(c, list))
    assert "would start a bug run" in capsys.readouterr().out
    start_run(tmp_path / "feature", monkeypatch, calls)
    assert tick(dry_run=True) == 0
    assert "would ask for a design" in capsys.readouterr().out


def test_a_relabelled_bug_whose_earlier_run_is_done_gets_a_branch_of_its_own(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    core.save_json(config.data_dir() / "runs" / "t_old" / "run.json",
                   {"card": "t_old", "repo": REPO, "issue": 397, "branch": "muster/397", "role": "debugger", "launched": True})
    stored.put("t_old", "finished")
    assert tick() == 0
    [(_, args, kwargs)] = [c for c in calls if c[0] == "launch_run"]
    assert args[1] == "fix/issue-397-abc123" and kwargs["issue"] == 397 and kwargs["card"] == "t_abc123"


def test_relabelled_bug_uses_fresh_branch_when_archived_branch_remains(tmp_path, monkeypatch):
    calls = []
    clone = config.repos()[REPO][0]
    real_run = core.run
    real_run(["git", "-C", str(clone), "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "--allow-empty", "-m", "base"])
    real_run(["git", "-C", str(clone), "branch", "muster/397"])
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    fake_run = core.run
    monkeypatch.setattr(core, "run", lambda argv, **kw: real_run(argv, **kw) if argv[:3] == ["git", "-C", str(clone)] and "--list" in argv else fake_run(argv, **kw))
    core.save_json(config.data_dir() / "runs" / "t_old" / "run.json",
                   {"card": "t_old", "repo": REPO, "branch": "muster/397", "role": "debugger"})
    stored.put("t_old", "gone")
    assert tick() == 0
    [(_, args, _)] = [c for c in calls if c[0] == "launch_run"]
    assert args[1] == "fix/issue-397-abc123"


def test_a_design_needed_record_left_half_done_is_completed_on_the_next_tick(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    core.save_json(core.intake_dir() / "t_abc123" / "needed.json",
                   {"card": "t_abc123", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 407,
                    "cue": None})
    assert tick() == 0
    assert "record exists" not in capsys.readouterr().out
    saved = json.loads((core.intake_dir() / "t_abc123" / "needed.json").read_text())
    assert saved["issue"] == 397 and saved["cued"] is True


def test_a_design_needed_record_from_before_cued_is_saved_again_once(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    path = core.intake_dir() / "t_abc123" / "needed.json"
    core.save_json(path, {"card": "t_abc123", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 407,
                          "cue": "t_old"})
    assert tick() == 0
    assert json.loads(path.read_text())["cued"] is True and "record exists" not in capsys.readouterr().out
    assert tick() == 0
    assert "record exists" in capsys.readouterr().out


def test_a_design_needed_record_that_fails_is_recorded_once(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    real, tried = core.save_json, []

    def save_json(path, *a, **k):
        if path.name == "needed.json":
            tried.append(path)
            raise OSError("the disk is full")
        return real(path, *a, **k)
    monkeypatch.setattr(core, "save_json", save_json)
    assert tick() == 1
    failed = intake.start_failure("t_abc123")
    assert failed["what"] == "design-needed record" and "To retry:" in failed["reason"] and failed["event"] == 407
    calls.clear()
    assert tick() == 0
    assert len(tried) == 1
    assert "record exists" in capsys.readouterr().out


def test_a_newer_design_needed_record_for_the_same_issue_closes_the_older_one(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    old = core.intake_dir() / "t_old" / "needed.json"
    core.save_json(old, {"card": "t_old", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 1,
                         "cue": "t_cueold"})
    assert tick() == 0
    assert not old.exists() and (core.intake_dir() / "t_abc123" / "needed.json").is_file()
    assert f"{REPO}#397: design-needed record t_old closed, replaced by t_abc123" in capsys.readouterr().out


def test_a_started_bug_run_is_not_dispatched_again_under_the_same_label_event(tmp_path, monkeypatch, capsys):
    # Its run over, then retired or archived: the same event starts nothing again.
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    assert tick() == 0
    core.save_json(config.data_dir() / "runs" / "t_abc123" / "run.json",
                   {"card": "t_abc123", "repo": REPO, "issue": 397, "branch": "muster/397"})
    assert tick() == 0
    assert len([c for c in calls if c[0] == "launch_run"]) == 1
    assert "already started run t_abc123; a new label event is needed" in capsys.readouterr().out


def test_a_design_run_is_not_asked_for_again_under_the_same_label_event(tmp_path, monkeypatch, capsys):
    # launch --design --issue took the record's id; that run is over, then archived: the same event asks for nothing.
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    assert tick() == 0
    core.save_json(config.data_dir() / "runs" / "t_abc123" / "run.json",
                   {"card": "t_abc123", "repo": REPO, "issue": 397, "branch": "muster/397"})
    calls.clear()
    assert tick() == 0
    assert "already started run t_abc123; a new label event is needed" in capsys.readouterr().out


def test_a_relabel_that_takes_the_bug_route_closes_the_older_design_needed_record(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    old = core.intake_dir() / "t_old" / "needed.json"
    core.save_json(old, {"card": "t_old", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 1,
                         "cue": "t_cueold"})
    assert tick() == 0
    assert [c for c in calls if c[0] == "launch_run"]
    assert not old.exists()
    assert f"{REPO}#397: design-needed record t_old closed, replaced by t_abc123" in capsys.readouterr().out


def test_a_timeout_stops_everything_the_command_started(tmp_path):
    """A command that outlives its timeout is stopped with all it started: a sandbox wrapper's child (uv under srt)
    left running holds its locks, and the retry hangs on them."""
    pidfile = tmp_path / "pid"
    with pytest.raises(core.CommandError, match="no answer in 1 s"):
        core.run(["bash", "-c", f"sleep 60 & echo $! > {pidfile}; wait"], timeout=1)
    child = int(pidfile.read_text())
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    os.kill(child, 9)
    pytest.fail("the command's child outlived its timeout")


def test_a_timeout_returns_even_when_a_grandchild_left_the_group(tmp_path):
    """A grandchild in its own session escapes the group kill and keeps the pipes open: run still returns on time."""
    pidfile = tmp_path / "pid"
    escape = f"import os, time; os.setsid(); open({str(pidfile)!r}, 'w').write(str(os.getpid())); time.sleep(30)"
    started = time.time()
    try:
        with pytest.raises(core.CommandError, match="no answer in 1 s"):
            core.run(["bash", "-c", f"{sys.executable} -c {shlex.quote(escape)} & sleep 60"], timeout=1)
        assert time.time() - started < 5
    finally:
        for _ in range(30):
            if pidfile.exists() and pidfile.read_text():
                try:
                    os.kill(int(pidfile.read_text()), 9)
                except ProcessLookupError:
                    pass
                break
            time.sleep(0.1)


def test_an_old_record_still_ends_its_approval_event(tmp_path, monkeypatch):
    """Data on disk: a retired run's record says its approval event ended, so a tick never starts that issue again."""
    fake_world(tmp_path, [])
    core.save_json(core.intake_dir() / "t_old" / "launch.json",
                   {"repo": REPO, "issue": 397, "event": 407, "retired": {"at": 1}})
    assert intake.resolved(REPO, 397, 407) is True
    assert intake.resolved(REPO, 397, 408) is False


def test_a_start_failed_record_goes_when_its_issue_leaves_the_list_or_gets_a_new_label_event(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls)
    gone = core.intake_dir() / "t_gone" / intake.FAILED
    core.save_json(gone, {"card": "t_gone", "repo": REPO, "issue": 900, "title": "Gone", "event": 1, "what": "run start",
                          "reason": "x. To retry: y"})
    older = core.intake_dir() / "t_old" / intake.FAILED
    core.save_json(older, {"card": "t_old", "repo": REPO, "issue": 397, "title": "T", "event": 1, "what": "run start",
                           "reason": "x. To retry: y"})
    assert tick() == 0
    assert not gone.exists() and not older.exists()
    out = capsys.readouterr().out
    assert f"{REPO}#900: start-failed record closed, the issue left the list" in out
    assert f"{REPO}#397: start-failed record t_old closed, replaced by t_abc123" in out


def test_run_captures_actual_returncode_before_decoding():
    result = {}
    with pytest.raises(UnicodeDecodeError):
        core.run(["sh", "-c", r"printf '\377' >&2; exit 7"], result=result)
    assert result == {"returncode": 7}
    result = {}
    assert core.run(["sh", "-c", "exit 0"], result=result) == ""
    assert result == {"returncode": 0}
    result = {"returncode": 7}
    with pytest.raises(core.CommandError):
        core.run(["sh", "-c", "sleep 2"], timeout=0.01, result=result)
    assert result == {}


def test_command_deadline_counts_elapsed_time_and_survives_nested_limits(monkeypatch):
    class Process:
        returncode = 0

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def communicate(self, *, timeout):
            timeouts.append(timeout)
            return b"", b""

    now = [0]
    timeouts = []
    monkeypatch.setattr(core.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(core.subprocess, "Popen", lambda *_args, **_kwargs: Process())
    with core.limited(10):
        with core.limited(deadline=30):
            core.run(["test"])
            now[0] = 25
            with core.limited(20, deadline=40):
                core.run(["test"])
            now[0] = 30
            with pytest.raises(core.CommandError, match="deadline"):
                core.run(["test"])
        core.run(["test"])
    assert timeouts == [10, 5, 10]


def test_command_deadline_leaves_no_extra_timeout_cleanup_window(monkeypatch):
    import subprocess

    class Process:
        pid = 123

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def communicate(self, *, timeout):
            timeouts.append(timeout)
            if len(timeouts) == 1:
                now[0] += timeout
                raise subprocess.TimeoutExpired(["test"], timeout)
            return b"", b""

    now = [29]
    timeouts = []
    monkeypatch.setattr(core.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(core.os, "killpg", lambda *_args: None)
    monkeypatch.setattr(core.subprocess, "Popen", lambda *_args, **_kwargs: Process())
    with core.limited(deadline=30), pytest.raises(core.CommandError, match="no answer"):
        core.run(["test"])
    assert timeouts == [1, 0]

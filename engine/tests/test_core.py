"""core: the approver's newest agent-ready label → one run card on the muster board → one herdr pane."""

import argparse
import fcntl
import json
import os
import shlex
import shutil
import sys
import time
import types
from pathlib import Path

import pytest

import muster.core as core
import muster.intake as intake
import muster.launcher as launcher
from muster import config
from tests import stored
from tests.fake_herdr import World

REPO = "Radical-Candor-LLC/radicalcandorai"
JASON = {"login": "jasonrr", "id": 108170}
OTHER = {"login": "someone", "id": 1}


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


def test_card_argv_is_an_unassigned_card_on_the_board_keyed_by_the_label_event():
    argv = intake.card_argv(REPO, {"number": 397, "title": "-Add a unit test"}, {"id": 10})
    assert argv[:5] == ["hermes", "kanban", "--board", "muster", "create"]
    assert argv[-2:] == ["--", "-Add a unit test"]
    assert argv[argv.index("--idempotency-key") + 1] == f"{REPO}#397@10"
    assert "--json" in argv
    for gone in ("--assignee", "--skill", "--max-runtime", "--max-retries"):
        assert gone not in argv
    body = argv[argv.index("--body") + 1]
    assert f"https://github.com/{REPO}/issues/397" in body
    assert body.endswith(core.PROVENANCE)
    assert argv[argv.index("--created-by") + 1] == core.CREATED_BY


def fake_world(tmp_path, calls, failing_repo=None, card_age=0, fail_on=None, branches=(),
               subs=None, card=None, world=None, boards=("muster",), labels=(), done=()):
    """Stubs gh and hermes; herdr, git and `gh pr list` are fake_herdr's World.
    `fail_on(argv)` true → that call raises. `branches` are checkouts made earlier by nobody we know.
    `done`: card ids that `show` answers done."""
    world = world or World(tmp_path)
    clone = config.repos()[REPO][0]
    for b in branches:
        world.worktree(clone, b, path=tmp_path / "elsewhere" / b.replace("/", "-"))
    worktree = core.worktrees_dir() / clone.name / "muster-397"
    git_dir = tmp_path / "gitdirs" / "muster-397"
    completed = set(done)

    def fake_run(argv, env=None, timeout=300):
        if fail_on and fail_on(argv):
            calls.append(argv)
            raise core.CommandError(f"{' '.join(argv[:3])}: exit 1\nboom")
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
        if argv[:4] == ["hermes", "kanban", "boards", "list"]:
            return json.dumps([{"slug": b} for b in boards])
        if argv[:2] == ["hermes", "kanban"]:
            verb = argv[4]
            if verb == "create":
                key = argv[argv.index("--idempotency-key") + 1] if "--idempotency-key" in argv else ""
                return json.dumps({"id": "t_cue" if key.startswith("design-needed:") else "t_abc123",
                                   "status": "ready", "assignee": None,
                                   "created_at": int(time.time()) - card_age}) + "\n"
            if verb == "complete":
                completed.add(argv[5])
                return ""
            if verb == "show":
                if argv[5] in completed:
                    return json.dumps({"task": {"id": argv[5], "status": "done", "assignee": None}})
                return json.dumps({"task": card or {"id": argv[5], "status": "ready", "assignee": None}})
            if verb == "notify-list":
                return json.dumps(subs if subs is not None else [{"chat_id": "4242", "user_id": "4242", "chat_type": "dm", "notifier_profile": "default", "delivery_mode": "notify+wake"}])
            if verb in ("notify-subscribe", "comment", "block", "archive"):
                return ""
        raise AssertionError(argv)
    fake_run.world = world
    return fake_run, worktree, git_dir


def blocks(calls):
    return [c for c in calls if c[:2] == ["hermes", "kanban"] and c[4] == "block"]


def test_gate_skips_missing_clone(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS)
    skipped = list(config.repos())[2]
    clone = config.repos()[skipped][0]
    shutil.rmtree(clone / ".git")
    assert tick() == 0
    assert not any(skipped in c[-1] for c in calls if c[:2] == ["gh", "api"])
    assert f"{skipped}: skipped, clone {clone} has no .git" in capsys.readouterr().out


GROUP = {"chat_id": "-1004455490829", "user_id": "8768235002", "chat_type": "group"}


def use_group(monkeypatch):
    for key, value in GROUP.items():
        monkeypatch.setitem(config.settings, f"notify_{key}", value)


def test_a_held_lock_means_another_tick_is_running_and_this_one_does_nothing(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(core, "run", fake_world(tmp_path, calls)[0])
    core.lock_path("tick").parent.mkdir(parents=True, exist_ok=True)
    with open(core.lock_path("tick"), "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert tick() == 0
    assert calls == []


def test_tick_keeps_the_hermes_home_and_leaves_the_kanban_home_to_hermes(tmp_path, monkeypatch):
    # Hermes shares one board root across profiles; pinning it to a profile's home would fork the board.
    monkeypatch.setattr(core, "run", fake_world(tmp_path, [])[0])
    monkeypatch.delenv("HERMES_KANBAN_HOME")
    tick(dry_run=True)
    assert os.environ["HERMES_HOME"] == str(tmp_path / "hermes")
    assert "HERMES_KANBAN_HOME" not in os.environ
    monkeypatch.setenv("HERMES_KANBAN_HOME", str(tmp_path / "kanban"))
    tick(dry_run=True)
    assert os.environ["HERMES_KANBAN_HOME"] == str(tmp_path / "kanban")


def test_tick_refuses_missing_board(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(core, "run", fake_world(tmp_path, calls, boards=())[0])
    with pytest.raises(config.ConfigError, match="muster"):
        tick()
    assert not any(c[4:5] == ["create"] for c in calls)


@pytest.mark.parametrize("out", ["boom", "not json", "5"])
def test_a_board_list_that_fails_or_is_not_json_is_a_config_error(tmp_path, monkeypatch, out):
    base = fake_world(tmp_path, [])[0]

    def run(argv, env=None, timeout=300):
        if argv[:4] == ["hermes", "kanban", "boards", "list"]:
            if out == "boom":
                raise core.CommandError("hermes kanban boards: exit 1\ndatabase is locked")
            return out
        return base(argv)
    monkeypatch.setattr(core, "run", run)
    with pytest.raises(config.ConfigError, match="cannot list kanban boards"):
        tick()


def test_unparseable_create_output_is_reported_and_nothing_launches(tmp_path, monkeypatch, capsys):
    calls = []
    base = fake_world(tmp_path, calls)[0]
    monkeypatch.setattr(core, "run",
                        lambda a, env=None, timeout=300: ("warning: something\n"
                                             if a[:2] == ["hermes", "kanban"] and a[4] == "create" else base(a)))
    assert tick() == 1
    assert not any(c[0] == "herdr" for c in calls)
    assert any(line.startswith(f"{REPO}#397: ") for line in capsys.readouterr().out.splitlines())


def test_pane_env_expands_a_tilde_gh_config_dir(monkeypatch):
    monkeypatch.setitem(config.settings, "gh_config_dir", "~/.config/gh-bot")
    expected = str(Path("~/.config/gh-bot").expanduser())
    assert f"GH_CONFIG_DIR={expected}" in launcher.pane_env()


def test_pane_env_carries_a_kanban_home_that_differs(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_KANBAN_HOME", str(tmp_path / "kanban"))
    assert launcher.pane_env()[:2] == [f"HERMES_HOME={tmp_path / 'hermes'}", f"HERMES_KANBAN_HOME={tmp_path / 'kanban'}"]


def test_notify_target_stringifies_ids_yaml_parsed_as_ints(monkeypatch):
    monkeypatch.setitem(config.settings, "notify_chat_id", -1004455490829)
    monkeypatch.setitem(config.settings, "notify_user_id", 8768235002)
    assert core.notify_target() == {"chat_id": "-1004455490829", "user_id": "8768235002", "chat_type": "group"}
    monkeypatch.setitem(config.settings, "notify_user_id", "")
    assert core.notify_target()["user_id"] == "-1004455490829"


@pytest.mark.parametrize("users, expected", [("42", ["42"]), (42, ["42"]), (["42", 43], ["42", "43"]),
                                             ("42, 43,", ["42", "43"])])
def test_approvers_reads_one_id_a_comma_list_or_a_yaml_list(monkeypatch, users, expected):
    monkeypatch.setitem(config.settings, "notify_chat_id", "-100123")
    monkeypatch.setitem(config.settings, "notify_user_id", users)
    assert core.approvers() == expected
    assert core.notify_target()["user_id"] == expected[0]


def test_slack_never_reads_the_telegram_home(monkeypatch):
    monkeypatch.setattr(core, "telegram_home", lambda: 1 / 0)
    for key, value in {"notify_platform": "slack", "notify_chat_id": "C1", "notify_user_id": "U1,U2"}.items():
        monkeypatch.setitem(config.settings, key, value)
    assert core.notify_target() == {"chat_id": "C1", "user_id": "U1", "chat_type": "group"}
    monkeypatch.setitem(config.settings, "notify_chat_id", "")
    with pytest.raises(config.ConfigError, match="notify_chat_id"):
        core.notify_target()


def test_approvers_fall_back_to_the_dm_but_never_in_a_group(monkeypatch):
    monkeypatch.setitem(config.settings, "notify_user_id", "")
    assert core.approvers() == ["4242"]  # TELEGRAM_HOME_CHANNEL: the DM chat is the human
    monkeypatch.setitem(config.settings, "notify_user_id", "55")
    assert core.approvers() == ["4242"]  # a DM has only its human in it, as before
    monkeypatch.setitem(config.settings, "notify_user_id", "")
    monkeypatch.setitem(config.settings, "notify_chat_id", "-100123")
    assert core.approvers() == []


def test_board_db_follows_the_kanban_home_and_the_default_board_layout(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "hermes_cli.kanban_db", None)  # no Hermes: else Hermes's own function answers
    monkeypatch.setenv("HERMES_KANBAN_HOME", str(tmp_path / "kb"))
    assert core.board_db() == tmp_path / "kb" / "kanban" / "boards" / "muster" / "kanban.db"
    monkeypatch.setitem(config.settings, "board", "default")
    assert core.board_db() == tmp_path / "kb" / "kanban.db"


def test_board_db_asks_hermes_when_it_runs_inside_hermes(monkeypatch):
    fake = types.ModuleType("hermes_cli.kanban_db")
    fake.kanban_db_path = lambda board: Path("/root") / f"{board}.db"
    monkeypatch.setitem(sys.modules, "hermes_cli.kanban_db", fake)
    assert core.board_db() == Path("/root/muster.db")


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



def test_switch_mode_changes_each_matching_row_in_place(monkeypatch):
    """Only the row key and the mode: Hermes updates that row's mode and keeps its user, chat type and cursor."""
    rows = [{"platform": "slack", "chat_id": "C1", "thread_id": "171.5", "delivery_mode": "notify+wake"},
            {"platform": "telegram", "chat_id": 4242, "thread_id": None, "delivery_mode": "notify+wake"},
            {"platform": "slack", "chat_id": "C1", "thread_id": "", "delivery_mode": "notify"}]
    seen = []
    monkeypatch.setattr(core, "kanban", lambda *argv: json.dumps(rows) if argv[0] == "notify-list" else seen.append(argv))
    core.switch_mode("t_1", "notify+wake", "wake")
    assert seen == [
        ("notify-subscribe", "t_1", "--platform", "slack", "--chat-id", "C1", "--thread-id", "171.5", "--delivery-mode", "wake"),
        ("notify-subscribe", "t_1", "--platform", "telegram", "--chat-id", "4242", "--delivery-mode", "wake")]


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


SUB = {"chat_id": "4242", "user_id": "4242", "chat_type": "dm", "notifier_profile": "default",
       "delivery_mode": "notify+wake"}
WAKE_SUBS = [SUB, {**SUB, "delivery_mode": "wake"}]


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


def kanban_calls(calls, verb):
    return [c for c in calls if isinstance(c, list) and c[:2] == ["hermes", "kanban"] and c[4] == verb]


def test_a_labelled_bug_is_started_with_the_issue_as_data(tmp_path, monkeypatch):
    from muster import pipeline

    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    assert tick() == 0
    [run] = [c for c in calls if c[0] == "launch_run"]
    _, args, kwargs = run
    assert kwargs["bug"] == pipeline.BUG_FROM_ISSUE and kwargs["issue"] == 397 and kwargs["card"] == "t_abc123"
    assert args[1] is None and args[2] == "Add a unit test"
    sub = next(c for c in kanban_calls(calls, "notify-subscribe") if c[5] == "t_abc123")
    assert calls.index(sub) < calls.index(run)
    assert not any(isinstance(c, list) and c[:3] == ["herdr", "agent", "start"] for c in calls)


def test_an_approved_issue_gets_one_card_and_one_subscription(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    assert tick() == 0
    # one active path: never the Docker dispatcher, never an assignee
    assert not any("dispatch" in c or "--assignee" in c for c in calls if isinstance(c, list))
    assert len(kanban_calls(calls, "create")) == 1
    sub = next(c for c in kanban_calls(calls, "notify-subscribe"))
    assert sub[5] == "t_abc123"
    for flag, value in (("--platform", "telegram"), ("--chat-id", "4242"), ("--user-id", "4242"),
                        ("--chat-type", "dm"), ("--notifier-profile", "default"), ("--delivery-mode", "notify+wake")):
        assert sub[sub.index(flag) + 1] == value
    out = capsys.readouterr().out
    assert f"{REPO}#5 skipped" in out and "#6" not in out


def test_a_label_whose_agent_cannot_be_shut_in_starts_nothing_and_records_start_needed(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    monkeypatch.setattr(intake, "unwalled_reason", lambda: "omp cannot be shut in on Orca")
    assert tick() == 0
    assert not any(c[0] == "launch_run" for c in calls)
    assert not any(isinstance(c, list) and c[:3] == ["herdr", "agent", "start"] for c in calls)
    record = json.loads((core.intake_dir() / "t_abc123" / "start-needed.json").read_text())
    assert (record["repo"], record["issue"], record["reason"]) == (REPO, 397, "omp cannot be shut in on Orca")
    assert "start needed: omp cannot be shut in on Orca" in capsys.readouterr().out
    assert tick() == 0  # a second tick comes to need_start again: the same record, and it is not said again
    out = capsys.readouterr().out
    assert "start needed" not in out and "card exists" not in out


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
    # launch --issue N --agent claude takes the record's card, as it takes a "design needed" one. The run is done and the
    # label is still on: the row does not come back under the same label event.
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",), done=("t_abc123",))
    monkeypatch.setattr(intake, "unwalled_reason", lambda: "omp cannot be shut in on Orca")
    core.save_json(core.intake_dir() / "t_s" / "start-needed.json", {"card": "t_s", "repo": REPO, "issue": 397,
                   "title": "Add a unit test", "event": 407, "reason": "omp cannot be shut in on Orca"})
    assert intake.issue_card(REPO, 397) == "t_s"
    core.save_json(config.data_dir() / "runs" / "t_s" / "run.json", {"card": "t_s", "repo": REPO, "issue": 397})
    monkeypatch.setattr(intake, "issue_run", lambda repo, number: None)  # the run is over
    assert tick() == 0
    assert not (core.intake_dir() / "t_abc123" / "start-needed.json").exists() and not kanban_calls(calls, "create")
    assert "already started run t_s; a new label event is needed" in capsys.readouterr().out


def test_a_ready_card_a_killed_tick_left_without_a_run_is_started(tmp_path, monkeypatch, capsys):
    """A tick killed between `kanban create` and the start: the next tick sees "card exists", no record."""
    calls = []
    start_run(tmp_path, monkeypatch, calls, card_age=60, labels=("bug",))
    assert tick() == 0
    assert len([c for c in calls if c[0] == "launch_run"]) == 1
    assert "card exists" not in capsys.readouterr().out


def test_a_subscription_that_does_not_read_back_blocks_the_card(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=[], labels=("bug",))
    assert tick() == 1
    assert not any(c[0] == "launch_run" for c in calls)
    [block] = blocks([c for c in calls if isinstance(c, list)])
    assert block[5:8] == ["--kind", "capability", "t_abc123"]


def test_cards_subscribe_the_configured_group_with_the_configured_user(tmp_path, monkeypatch):
    (core.hermes_home() / ".env").write_text("OTHER=1\n")  # the group never needs the DM
    use_group(monkeypatch)
    calls = []
    sub = {**GROUP, "notifier_profile": "default", "delivery_mode": "notify+wake"}
    start_run(tmp_path, monkeypatch, calls, subs=[sub], labels=("bug",))
    assert tick() == 0
    argv = kanban_calls(calls, "notify-subscribe")[0]
    for flag, value in (("--chat-id", "-1004455490829"), ("--user-id", "8768235002"), ("--chat-type", "group"),
                        ("--notifier-profile", "default"), ("--delivery-mode", "notify+wake")):
        assert argv[argv.index(flag) + 1] == value


def test_a_group_subscription_that_reads_back_as_a_dm_blocks_the_card(tmp_path, monkeypatch):
    use_group(monkeypatch)
    calls = []
    sub = {**GROUP, "chat_type": "dm", "notifier_profile": "default", "delivery_mode": "notify+wake"}
    start_run(tmp_path, monkeypatch, calls, subs=[sub], labels=("bug",))
    assert tick() == 1
    assert blocks([c for c in calls if isinstance(c, list)])


def test_a_missing_telegram_home_blocks_the_card_without_printing_env(tmp_path, monkeypatch, capsys):
    (core.hermes_home() / ".env").write_text("OTHER=secret-value\n")
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    assert tick() == 1
    assert "TELEGRAM_HOME_CHANNEL" in blocks([c for c in calls if isinstance(c, list)])[0][8]
    assert "secret-value" not in capsys.readouterr().out


def test_a_failing_repository_is_reported_and_the_rest_still_run(tmp_path, monkeypatch, capsys):
    calls = []
    failing = list(config.repos())[1]
    start_run(tmp_path, monkeypatch, calls, failing_repo=failing, subs=WAKE_SUBS)
    assert tick() == 1
    out = capsys.readouterr().out
    assert f"{failing}: gh api: exit 4" in out
    assert f"{REPO}#397 task t_abc123: design needed" in out


def test_one_issue_with_a_failing_timeline_is_named_and_the_next_issue_still_runs(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS)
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


def test_an_automatic_card_says_the_bot_approved_it():
    body = intake.card_argv(REPO, {"number": 397, "title": "t"}, {"id": 10}, WHO)
    body = body[body.index("--body") + 1]
    assert "approved automatically" in body and "Label event 10." in body and body.endswith(core.PROVENANCE)
    plain = intake.card_argv(REPO, {"number": 397, "title": "t"}, {"id": 10})
    assert "approved automatically" not in plain[plain.index("--body") + 1]


def test_a_bot_approved_issue_starts_as_a_bug_attributed_to_the_bot(tmp_path, monkeypatch, sentry_rule):
    from muster import pipeline

    calls = []
    start_run(tmp_path, monkeypatch, calls)
    monkeypatch.setattr(core, "run", bot_world(tmp_path, calls))
    assert tick() == 0
    [run] = [c for c in calls if c[0] == "launch_run"]
    assert run[2]["bug"] == pipeline.BUG_FROM_ISSUE
    create = kanban_calls(calls, "create")[0]
    assert "Label event 407." in create[create.index("--body") + 1]
    assert create[create.index("--idempotency-key") + 1] == f"{REPO}#397@407"


def test_dry_run_says_an_issue_would_start_automatically(tmp_path, monkeypatch, sentry_rule, capsys):
    start_run(tmp_path, monkeypatch, [])
    monkeypatch.setattr(core, "run", bot_world(tmp_path, []))
    assert tick(dry_run=True) == 0
    assert f"{REPO}#397 would start a bug run (automatic): {REPO}#397@407" in capsys.readouterr().out


def test_an_issue_start_asks_for_its_topic_before_subscribing_in_it(tmp_path, monkeypatch):
    calls, order = [], []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    monkeypatch.setattr(launcher, "topic", lambda card, repo, title, issue=None, branch=None:
                        order.append(("topic", card, repo, issue)))
    real = core.subscribe
    monkeypatch.setattr(core, "subscribe", lambda card, run_card=None: (order.append(("subscribe", card, run_card)),
                                                                      real(card, run_card)))
    assert tick() == 0
    assert order[:2] == [("topic", "t_abc123", REPO, 397), ("subscribe", "t_abc123", "t_abc123")]


def test_a_labelled_feature_opens_a_design_needed_card_and_starts_nothing(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS)
    assert tick() == 0
    assert not any(c[0] == "launch_run" for c in calls)
    record = json.loads((core.intake_dir() / "t_abc123" / "needed.json").read_text())
    assert record["issue"] == 397 and record["cue"] == "t_cue"
    [create] = [c for c in kanban_calls(calls, "create")
                if c[c.index("--idempotency-key") + 1] == "design-needed:t_abc123"]
    assert create[-1] == "radicalcandorai#397: design needed"
    sub = next(c for c in kanban_calls(calls, "notify-subscribe") if c[5] == "t_cue")
    assert sub[sub.index("--delivery-mode") + 1] == "wake"
    [complete] = [c for c in kanban_calls(calls, "complete") if c[5] == "t_cue"]
    summary = complete[complete.index("--summary") + 1]
    assert summary.startswith(f"Design needed: {REPO}#397.") and len(summary) <= 200
    assert calls.index(create) < calls.index(sub) < calls.index(complete)


def test_a_second_tick_leaves_a_waiting_design_needed_card_alone(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS, card_age=60, done=("t_cue",))
    core.save_json(core.intake_dir() / "t_abc123" / "needed.json",
                   {"card": "t_abc123", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 407,
                    "cue": "t_cue", "cued": True})
    assert tick() == 0
    assert not [c for c in kanban_calls(calls, "create") if "design-needed:t_abc123" in c]
    assert "card exists" in capsys.readouterr().out
    assert json.loads((core.intake_dir() / "t_abc123" / "needed.json").read_text())["cued"] is True


def test_an_issue_a_live_run_names_gets_no_card(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS)
    stored.make("t_run", {"repo": REPO, "issue": 397}, "working")
    assert tick() == 0
    assert not kanban_calls(calls, "create")
    assert f"{REPO}#397 skipped: run t_run already works on it" in capsys.readouterr().out


def test_a_record_a_finished_run_took_is_skipped_whatever_its_card_says(tmp_path, monkeypatch):
    start_run(tmp_path, monkeypatch, [], subs=WAKE_SUBS)
    for card, took in (("t_took", True), ("t_free", False)):
        core.save_json(core.intake_dir() / card / "needed.json",
                       {"card": card, "repo": REPO, "issue": 55, "title": "T", "event": 1, "cue": "c"})
        if took:
            stored.make(card, {"repo": REPO}, "finished")
    monkeypatch.setattr(launcher, "card_status", lambda card: "ready")
    assert intake.issue_card(REPO, 55) == "t_free"
    (core.intake_dir() / "t_free" / "needed.json").unlink()
    assert intake.issue_card(REPO, 55) is None


def test_a_design_needed_record_is_closed_when_its_issue_leaves_the_list(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS)
    old = core.intake_dir() / "t_old" / "needed.json"
    core.save_json(old, {"card": "t_old", "repo": REPO, "issue": 900, "title": "Gone", "event": 1, "cue": "t_cue900"})
    assert tick() == 0
    assert {c[5] for c in kanban_calls(calls, "archive")} == {"t_old", "t_cue900"}
    assert not old.exists()
    assert f"{REPO}#900: design-needed card closed, the issue left the list" in capsys.readouterr().out


def test_a_failed_run_start_blocks_the_card(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls, launch=core.LaunchError("--role needs the sandbox runtime"),
               labels=("bug",))
    assert tick() == 1
    [block] = blocks([c for c in calls if isinstance(c, list)])
    assert block[5:8] == ["--kind", "capability", "t_abc123"]
    assert "remove the agent-ready label, wait one tick, and apply it again" in block[8]
    failed = intake.start_failure("t_abc123")
    assert failed["what"] == "run start" and "To retry:" in failed["reason"] and failed["event"] == 407


def test_dry_run_names_the_route(tmp_path, monkeypatch, capsys):
    calls = []
    (tmp_path / "bug").mkdir()
    (tmp_path / "feature").mkdir()
    start_run(tmp_path / "bug", monkeypatch, calls, labels=("bug",))
    assert tick(dry_run=True) == 0
    assert all(c[:2] in (["gh", "api"], ["hermes", "kanban"]) for c in calls if isinstance(c, list))
    assert not kanban_calls(calls, "create")
    assert "would start a bug run" in capsys.readouterr().out
    start_run(tmp_path / "feature", monkeypatch, calls)
    assert tick(dry_run=True) == 0
    assert "would ask for a design" in capsys.readouterr().out


def test_a_relabelled_bug_whose_earlier_run_is_done_gets_a_branch_of_its_own(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",), done=("t_old",))
    core.save_json(config.data_dir() / "runs" / "t_old" / "run.json",
                   {"card": "t_old", "repo": REPO, "issue": 397, "branch": "muster/397", "role": "debugger", "launched": True})
    stored.put("t_old", "finished")
    assert tick() == 0
    [(_, args, kwargs)] = [c for c in calls if c[0] == "launch_run"]
    assert args[1] == "fix/issue-397-abc123" and kwargs["issue"] == 397 and kwargs["card"] == "t_abc123"


def test_a_design_needed_card_whose_cue_was_never_sent_is_sent_on_the_next_tick(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS, card_age=60)
    core.save_json(core.intake_dir() / "t_abc123" / "needed.json",
                   {"card": "t_abc123", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 407,
                    "cue": None})
    assert tick() == 0
    assert [c for c in kanban_calls(calls, "create") if "design-needed:t_abc123" in c]
    assert [c for c in kanban_calls(calls, "complete") if c[5] == "t_cue"]
    assert "card exists" not in capsys.readouterr().out
    saved = json.loads((core.intake_dir() / "t_abc123" / "needed.json").read_text())
    assert saved["cue"] == "t_cue" and saved["cued"] is True


def test_a_design_needed_record_from_before_cued_is_sent_again_once(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS, card_age=60)
    path = core.intake_dir() / "t_abc123" / "needed.json"
    core.save_json(path, {"card": "t_abc123", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 407,
                          "cue": "t_old"})
    assert tick() == 0
    assert [c for c in kanban_calls(calls, "create") if "design-needed:t_abc123" in c]
    assert json.loads(path.read_text())["cued"] is True
    calls.clear()
    assert tick() == 0
    assert not [c for c in kanban_calls(calls, "create") if "design-needed:t_abc123" in c]


def test_a_failed_design_needed_card_blocks_a_watched_card(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS, card_age=60,
               fail_on=lambda argv: argv[:2] == ["hermes", "kanban"] and argv[4] == "create"
               and "design-needed:t_abc123" in argv)
    assert tick() == 1
    lists = [c for c in calls if isinstance(c, list)]
    [block] = blocks(lists)
    assert block[7] == "t_abc123"
    sub = next(c for c in kanban_calls(lists, "notify-subscribe") if c[5] == "t_abc123")
    assert lists.index(sub) < lists.index(block)
    failed = intake.start_failure("t_abc123")
    assert failed["what"] == "design-needed card" and "To retry:" in failed["reason"] and failed["event"] == 407
    calls.clear()
    monkeypatch.setattr(launcher, "card_status", lambda card: "ready")  # the card is not read
    assert tick() == 0
    assert not [c for c in kanban_calls(calls, "create") if "design-needed:t_abc123" in c]
    assert not blocks([c for c in calls if isinstance(c, list)])
    assert "card exists" in capsys.readouterr().out


def test_a_newer_design_needed_record_for_the_same_issue_closes_the_older_one(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS)
    old = core.intake_dir() / "t_old" / "needed.json"
    core.save_json(old, {"card": "t_old", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 1,
                         "cue": "t_cueold"})
    assert tick() == 0
    assert {c[5] for c in kanban_calls(calls, "archive")} == {"t_old", "t_cueold"}
    assert not old.exists() and (core.intake_dir() / "t_abc123" / "needed.json").is_file()
    assert f"{REPO}#397: design-needed card t_old closed, replaced by t_abc123" in capsys.readouterr().out


def test_a_started_bug_run_is_not_dispatched_again_under_the_same_label_event(tmp_path, monkeypatch, capsys):
    # Its card done, then retired or archived: create would make a new card for the same event.
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",), done=("t_abc123",))
    assert tick() == 0
    core.save_json(config.data_dir() / "runs" / "t_abc123" / "run.json",
                   {"card": "t_abc123", "repo": REPO, "issue": 397, "branch": "muster/397"})
    assert tick() == 0
    assert len([c for c in calls if c[0] == "launch_run"]) == 1
    assert "already started run t_abc123; a new label event is needed" in capsys.readouterr().out


def test_a_design_run_is_not_asked_for_again_under_the_same_label_event(tmp_path, monkeypatch, capsys):
    # launch --design --issue took the record's card; that run's card done, then archived: create makes a new card.
    calls = []
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS, done=("t_abc123",))
    assert tick() == 0
    core.save_json(config.data_dir() / "runs" / "t_abc123" / "run.json",
                   {"card": "t_abc123", "repo": REPO, "issue": 397, "branch": "muster/397"})
    calls.clear()
    assert tick() == 0
    assert not [c for c in kanban_calls(calls, "create")]
    assert "already started run t_abc123; a new label event is needed" in capsys.readouterr().out


def test_a_relabel_that_takes_the_bug_route_closes_the_older_design_needed_record(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    old = core.intake_dir() / "t_old" / "needed.json"
    core.save_json(old, {"card": "t_old", "repo": REPO, "issue": 397, "title": "Add a unit test", "event": 1,
                         "cue": "t_cueold"})
    assert tick() == 0
    assert [c for c in calls if c[0] == "launch_run"]
    assert {c[5] for c in kanban_calls(calls, "archive")} == {"t_old", "t_cueold"}
    assert not old.exists()
    assert f"{REPO}#397: design-needed card t_old closed, replaced by t_abc123" in capsys.readouterr().out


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
    start_run(tmp_path, monkeypatch, calls, subs=WAKE_SUBS)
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
    assert {"t_gone", "t_old"} <= {c[5] for c in kanban_calls(calls, "archive")}

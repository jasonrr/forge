"""release: a release of a commit the deploy branch is already past follows the commit the branch is at, and keeps its
own name."""

import pytest

from muster import config, core, decisions, release
from tests.test_release import (  # noqa: F401 - deploying, gh, home, not_live, released, shipped: fixtures
    CHECK,
    REVERT_URL,
    RUN_DEPLOY,
    T0,
    answer,
    changes,
    deploy,
    deploy_run,
    deploying,
    finished,
    gh,
    git_calls,
    home,
    live_checks,
    merged_and_asked,
    not_live,
    patches,
    released,
    reverting,
    settled,
    shipped,
)


def push_by_hand(gh, sha):
    """A person commits `sha` to main and pushes production to it, as scripts/publish.sh does."""
    gh.branches["main"].append(sha)
    gh.branches["production"] = list(gh.branches["main"])
    gh.runs[sha] = [deploy_run()]  # the only deploy run: production never stopped at an older commit


@pytest.fixture
def checked(deploying, monkeypatch):
    """A live check that passes only when LIVE_SHA is the commit production is at, as an installed version is."""
    def run(argv, env=None, **kw):
        out = deploying(argv, env, **kw)
        if argv[:2] == ["/bin/sh", "-c"] and env["LIVE_SHA"] != deploying.branches["production"][-1]:
            raise core.CommandError("sh -c: exit 1\nanother version is installed")
        return out

    monkeypatch.setattr(core, "run", run)
    return deploying


def test_a_release_production_is_already_past_is_checked_where_production_is(checked):
    config.settings.update(live_check=[f"o/r={CHECK}"])
    rid = merged_and_asked(checked, "t_7", 7)
    push_by_hand(checked, "c9")
    answer(rid, release.NOW)
    release.releases()
    assert patches(checked) == []
    d = deploy()
    assert (d["sha"], d["tip"], d["commits"], d["cards"]) == ("c7", "c9", ["c7"], ["t_7"])
    release.deploys()
    assert [env["LIVE_SHA"] for _, env in live_checks(checked)] == ["c9"]
    assert changes()[7]["state"] == "live" and release.load("o/r")["live"] == "c9"


def test_a_revert_production_is_already_past_is_checked_where_production_is(checked, not_live):
    not_live(live_check=[f"o/r={CHECK}"])
    checked.branches["main"].append("r90")
    rec = release.load("o/r")
    rec["deploy"]["revert"] = {"step": "merged", "branch": "fix/revert-c7", "pr": REVERT_URL, "at": T0, "sha": "r90"}
    release.save(rec)
    push_by_hand(checked, "c91")
    release.tick()
    d = deploy()
    assert (d["sha"], d["tip"], d["commits"], d["rollback"], d["state"]) == ("r90", "c91", ["r90"], True, "live")
    assert changes()[7]["state"] == "rolled-back"


def test_a_move_a_crash_cut_short_follows_where_production_is_while_a_roll_back_starts(deploying, not_live):
    not_live()
    finished(deploying, "t_9", 9, "Change 9")
    deploying.merge(9, "Change 9")
    rec = release.load("o/r")
    release.discover("o/r", rec)
    rec["moving"] = {"sha": "c9", "commits": ["c9"]}  # GitHub made the move, then the process died
    release.save(rec)
    push_by_hand(deploying, "c10")
    release.roll_back(RUN_DEPLOY)
    release.releases()
    d = deploy()
    assert (d["sha"], d["tip"], d["commits"], changes()[9]["state"]) == ("c9", "c10", ["c9"], "deploying")


def test_a_move_that_timed_out_follows_where_production_is(deploying, monkeypatch):
    def run(argv, env=None, **kw):
        out = deploying(argv, env, **kw)
        if argv[:4] == ["gh", "api", "-X", "PATCH"]:  # GitHub made the move, a person pushed, and the answer was lost
            push_by_hand(deploying, "c9")
            raise core.CommandError("gh api -X: exit 1\ntimeout")
        return out

    rid = merged_and_asked(deploying, "t_7", 7)
    monkeypatch.setattr(core, "run", run)
    answer(rid, release.NOW)
    release.releases()
    assert (deploy()["sha"], deploy()["tip"], deploy()["commits"]) == ("c7", "c9", ["c7"])


def fail(what="the deploy failed"):
    release.failed("o/r", release.load("o/r"), what, {"databaseId": 55})


def test_two_releases_under_one_pushed_commit_stay_two_releases(deploying, not_live):
    first = merged_and_asked(deploying, "t_7", 7)
    deploying.merge(8, "Change 8")  # its run is not done yet: once #8 is asked, #7's request is closed (#519)
    push_by_hand(deploying, "c9")
    answer(first, release.NOW)
    release.releases()
    fail()
    release.rollbacks()
    finished(deploying, "t_8", 8, "Change 8")
    release.releases()
    second = changes()[8]["request"]
    answer(second, release.NOW)
    release.releases()
    d = deploy()
    assert (d["sha"], d["tip"], d["commits"], d["cards"]) == ("c8", "c9", ["c8"], ["t_8"])
    fail()
    assert release.roll_back(RUN_DEPLOY) is False  # the old tap, on the release of c7
    assert "revert" not in deploy()
    release.rollbacks()
    assert [run["branch"] for run in deploying.launches] == ["fix/not-live-c7", "fix/not-live-c8"]


def test_a_change_that_went_out_by_the_push_does_not_join_the_release(deploying):
    rid = merged_and_asked(deploying, "t_7", 7)
    deploying.merge(8, "Change 8")  # its run is not done yet
    push_by_hand(deploying, "c9")
    answer(rid, release.NOW)
    release.releases()
    finished(deploying, "t_8", 8, "Change 8")
    release.releases()
    assert (deploy()["commits"], deploy()["cards"], changes()[8]["state"]) == (["c7"], ["t_7"], "asked")


def test_a_change_that_went_out_by_the_push_is_never_the_next_releases_to_revert(deploying):
    rid = merged_and_asked(deploying, "t_7", 7)
    deploying.merge(8, "Change 8")  # its run is not done yet
    push_by_hand(deploying, "c9")
    answer(rid, release.NOW)
    release.releases()
    release.settle("o/r", release.load("o/r"), "live")
    answer(merged_and_asked(deploying, "t_10", 10), release.NOW)
    release.releases()
    finished(deploying, "t_8", 8, "Change 8")
    release.releases()
    assert (deploy()["sha"], deploy()["commits"], changes()[8]["state"]) == ("c10", ["c10"], "live")


def test_a_release_that_takes_over_follows_the_pushed_commits_runs_too(deploying):
    rid = merged_and_asked(deploying, "t_7", 7)
    push_by_hand(deploying, "c9")
    answer(rid, release.NOW)
    release.releases()
    answer(merged_and_asked(deploying, "t_10", 10), release.NOW)
    release.releases()
    assert (deploy()["sha"], deploy()["earlier"]) == ("c10", [{"sha": "c9", "branch": "production"}])


def test_a_revert_the_pushed_commit_holds_keeps_its_change_rolled_back(deploying, not_live):
    pr = reverting(deploying, not_live)
    finished(deploying, "t_11", 11, "Change 11")
    deploying.merge(11, "Change 11")
    release.releases()  # held while the roll back is in progress
    pr.update(state="MERGED", mergeCommit={"oid": "r90"})  # merged by hand, after #11: never released
    deploying.branches["main"].append("r90")
    settled()
    push_by_hand(deploying, "c12")
    answer(release.load("o/r")["standing"], release.NOW)
    release.releases()
    assert (deploy()["sha"], deploy()["tip"]) == ("c11", "c12")
    release.deploys()
    assert [changes()[n]["state"] for n in (7, 11)] == ["rolled-back", "released"]


def test_a_failure_says_the_branch_holds_more_than_the_release(deploying, not_live):
    rid = merged_and_asked(deploying, "t_7", 7)
    push_by_hand(deploying, "c9")
    answer(rid, release.NOW)
    release.releases()
    fail()
    said = ("he deploy failed (production was at the newer c9, which holds other commits too: a roll back does not "
            "revert those)")  # no first letter: the report starts a sentence with it
    assert said in deploy()["why"]
    deploying.raises.append(core.LaunchError("srt is not on PATH"))
    release.rollbacks()
    assert said in deploying.launches[0]["bug"]
    assert said in decisions.load(deploy()["request"])["questions"][0]["text"]
    release.roll_back(RUN_DEPLOY)
    release.rollbacks()
    [create] = [argv for argv, _ in deploying.calls if argv[:3] == ["gh", "pr", "create"]]
    assert create[create.index("--title") + 1] == "Revert the release of c7 (1 change)"
    assert said in create[create.index("--body") + 1]
    [revert] = [c for c in git_calls(deploying) if c[1][:1] == ["revert"]]
    assert revert[1] == ["revert", "-m", "1", "--no-edit", "c7"]

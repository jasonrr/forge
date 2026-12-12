# Plan: Release now needs a CI run that passed

**Goal:** Muster moves the deploy branch only to a commit whose CI run passed. CI is the set of tests that GitHub runs on
a commit. Today muster asks only if there is a run, so a failed run is enough (issue jasonrr/forge#379).

**Design:** `docs/decisions/2026-12-11-release-now-needs-a-passed-ci-run.md`

**Branch:** `fix/release-now-needs-a-passed-ci-run`

**Verify the whole feature:** `bash scripts/test-engine.sh -n auto && (cd engine && .venv/bin/ruff check muster tests) && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

## What was checked before this plan

- **Does this need to exist?** Yes. `tested` in `engine/muster/release.py` asks GitHub only for the run's number. The
  deploy run and the live check look at CI too late: the branch has moved by then.
- **Does it exist already?** Most of it. `RUNS` (the fields to ask for), `PASSED` (the results that count as passed),
  `DEPLOY_WAIT` (60 minutes), `RUN_GRACE` (5 minutes for a run to appear), `Refused`, `refuse()`, `stuck()`, `unread()`
  and `tell_about()` are all in `engine/muster/release.py`. This plan uses them.
- **Options compared:**
  1. *Use `scripts/ci-passed.sh`.* It waits up to 20 minutes and can start CI again. It names this repository's `ci.yml`
     and `main`. A muster pass must be short, and it serves many repositories. It does not fit.
  2. *Use `checks()` in `engine/muster/release.py`.* It judges a pull request, not a commit. It needs one more GitHub call.
  3. *Let GitHub require passed checks on the deploy branch.* Each owner must set that up. Muster cannot count on it.
  4. *Ask the same `gh run list` call for the result too.* Chosen. It needs no extra GitHub call, and the waits reuse
     the limits and notices of the same file. No other option waits without a tap, so this code is worth owning.
- **Packages:** none is needed. `gh` already gives the answer. So there is no new dependency, licence, build step or
  service. There was no network, so no outside package was looked up.
- **No shared helper with `follow()`.** There, a cancelled deploy run is not a failure, because the live check decides.
  Here, a cancelled CI run tested nothing, so it refuses. The shared part would be one line.
- **Followed decisions:** `docs/decisions/2026-12-07-one-run-state.md` (the state table, where #379 is a known gap) and
  `docs/decisions/2026-12-04-ci-and-production-releases.md` (`production` gets only commits that CI passed).
- **Followed learnings** (`docs/learnings.md`): name each test file that a change reaches. `engine/tests/test_states.py`
  wants the old #379 comment, so Task 1 changes it. A state rule has a walk through real code.
- **Proof:** the code of Tasks 1 to 3 ran in a scratch copy, one task at a time. The new tests failed before their task
  and passed after it. The design's script passed 7 of 7 at the end. The full engine suite passed, but for one test
  in `engine/tests/test_prompts.py` that needs a git repository, which the copy was not. The design's script needs
  `repro_ci_passed.py`, which is not in the repository. A coder does not need it: the new tests show the same failures.

## How each point of the design is met

| Point | Where |
|---|---|
| A failed or cancelled run refuses on every path | Task 1: `tested` raises `Refused`. Tests: a tap, a release by itself, a roll back |
| No run still refuses | Task 1: the same words as today. Task 3: with no tap, it refuses after 5 minutes, because GitHub needs some seconds to list a new run |
| A tap is refused at once with `CI still runs on <sha>` | Task 2: `move` |
| A release by itself waits for the next pass while CI runs | Task 2: `move` and `wait_for_ci` |
| A roll back waits for the next pass while CI runs, and not as a plain `Refused` | Task 2: `NotYet` and `revert_release` |
| The roll back's wait ends after `DEPLOY_WAIT` | Task 2: `revert_release` calls `stuck` |
| Reuse `RUNS` and `PASSED` | Task 1: `tested` |
| Test both no-tap paths with a run that still goes | Task 2 |
| The script stops showing the failure, and a test fails without the fix | Tasks 1 and 2 |

## Choices a reviewer asked about

- **Each workflow counts, not only the one named CI.** The design says that a failed or cancelled run refuses on every
  path. Muster does not know which workflow of a repository is the important one, and a new setting for that is not in
  the design. So a failed side workflow also stops a release. The refusal names the workflow and links its run. The
  way out is to run it again, or to move the branch by hand. Task 4 writes both in the manual.
- **`advance` in `revert_release` stays inside `if rec["branch"] != rec["base"]:`.** It is there today and it does not
  move. Where the deploy branch is the base branch, the merge is the release, and nothing is moved or checked.
- **A release by itself waits with no end, as the design says.** But it is not silent: after 60 minutes the human is told
  once (Task 2).

## Task 1
**A CI run that failed or was cancelled refuses the release**

**Exists because:** without it, `Release now` moves production to a commit whose tests failed. The dumb alternative, the
check after the move, is too late: installs read the branch as soon as it moves.

**Model:** sonnet

**Files:**
- `engine/muster/release.py`
- `engine/muster/states.py`
- `engine/tests/test_release.py`
- `engine/tests/test_states.py`
- `engine/tests/test_state_walk.py`

**Interfaces:**
- Takes from `engine/muster/release.py`: `RUNS = "databaseId,status,conclusion,url,workflowName"` and
  `PASSED = ("success", "skipped", "neutral")`. `RUNS` is defined below `tested`. That is fine: it is read at call time.
- Gives: `tested(repo, base, sha)` returns nothing, and raises `Refused(why)`. Before, it returned True or False. Its only
  caller is `advance`. The stand-in for GitHub in the tests, `FakeGh`, gets `ci`: a dict from a commit to its CI runs.
- Gives the test helper `merged_revert(deploying, not_live, run)` in `engine/tests/test_release.py`.

**Rules:**
- Read `engine/AGENTS.md` first. Never run pytest from the repository root: use `scripts/test-engine.sh`.
- Code blocks show the exact indent. Paste them as they are.
- Judge every run in the list, of any workflow. One run that did not pass refuses, also when others passed.
- A run that still goes is not judged in this task. It gives no refusal, as today.
- Follow the pattern in `follow()` in the same file, which reads the same fields. Do not copy its `CUT` rule: a cancelled
  CI run tested nothing, so it refuses here.

**Steps:**

1. In `engine/tests/test_release.py`, teach `FakeGh` to give CI results. In `__init__`, add this line directly after the
   line that starts with `self.untested = set()`:

```python
        self.ci = {}  # the CI runs of a commit of main, while main is not the deploy branch; one that passed if not here
```

2. In `FakeGh.__call__`, find this text. It is two branches: one for the CI call, and one `assert` for the deploy call:

```python
        if argv[:3] == ["gh", "run", "list"]:
            sha, branch = argv[argv.index("--commit") + 1], argv[argv.index("--branch") + 1]
            if argv[-1] == "databaseId":  # release.tested: did any run test this commit of main
                assert argv == ["gh", "run", "list", "-R", "o/r", "--commit", sha, "--branch", "main", "--event",
                                "push", "--json", "databaseId"], argv
                return "[]" if sha in self.untested else '[{"databaseId": 99}]'
            assert argv == ["gh", "run", "list", "-R", "o/r", "--commit", sha, "--branch", branch, "--event", "push",
                            "--json", "databaseId,status,conclusion,url,workflowName"], argv
```

   Replace all of it with the text below. Both calls now ask for the same fields, so one `assert` covers both, and both
   old `assert`s go. The branch now tells the calls apart: `tested` reads `main`, and the deploy runs are read on the
   deploy branch. Where `main` is itself the deploy branch, `tested` is never called, so a call for `main` is then a
   deploy call. That is what the `config.repo_value` test is for. The lines from `if self.runs_error:` on stay.

```python
        if argv[:3] == ["gh", "run", "list"]:
            sha, branch = argv[argv.index("--commit") + 1], argv[argv.index("--branch") + 1]
            assert argv == ["gh", "run", "list", "-R", "o/r", "--commit", sha, "--branch", branch, "--event", "push",
                            "--json", "databaseId,status,conclusion,url,workflowName"], argv
            if branch == "main" and config.repo_value("deploy_branch", "o/r") != "main":  # release.tested: its CI runs
                return json.dumps([] if sha in self.untested else self.ci.get(sha, [deploy_run(n=99)]))
```

3. In `test_a_deploy_is_followed_on_the_branch_it_was_released_to`, the old field name no longer tells the two calls
   apart. Find these two lines:

```python
    [branch] = [argv[argv.index("--branch") + 1] for argv, _ in deploying.calls
                if argv[:3] == ["gh", "run", "list"] and argv[-1] != "databaseId"]  # the deploy runs, not the CI run
```

   Replace them with these. Only the second line changes:

```python
    [branch] = [argv[argv.index("--branch") + 1] for argv, _ in deploying.calls
                if argv[:3] == ["gh", "run", "list"] and "main" not in argv]  # the deploy runs, not the CI run
```

4. Add these tests directly after `test_a_commit_no_ci_run_tested_is_never_released`:

```python
@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "timed_out"])
def test_release_now_is_refused_when_the_commits_ci_run_did_not_pass(shipped, conclusion):
    """Issue #379. A second run that passed, or one that still goes, does not hide the one that did not pass."""
    rid = merged_and_asked(shipped, "t_1", 7)
    shipped.ci["c7"] = [deploy_run("in_progress", "", n=3), deploy_run(n=2), deploy_run(conclusion=conclusion)]
    answer(rid, release.NOW)
    release.releases()
    assert patches(shipped) == [] and (changes()[7]["state"], changes()[7]["decision"]) == ("held", None)
    assert (f"The last release was refused: CI did not pass on c7 (the workflow deploy ended with: {conclusion}, "
            "https://github.com/o/r/actions/runs/1). production is unchanged." in standing_text())
    shipped.ci["c7"] = [deploy_run(), deploy_run(conclusion="skipped", n=2)]  # run again on GitHub, and it passed
    answer(release.load("o/r")["standing"], release.NOW)
    release.releases()
    assert [argv for argv, _ in patches(shipped)] == [patch_to("c7")] and changes()[7]["state"] == "deploying"


def test_a_release_by_itself_is_refused_when_the_commits_ci_run_failed(shipped):
    config.settings.update(release_rule=["o/r=by-itself"])
    shipped.ci["c7"] = [deploy_run(conclusion="failure")]
    merged_and_asked(shipped, "t_1", 7)
    assert patches(shipped) == [] and changes()[7]["state"] == "held"
    assert "CI did not pass on c7 (the workflow deploy ended with: failure, " in standing_text()
```

5. Add this helper and test directly before `test_a_revert_that_does_not_apply_stops_and_removes_its_worktree`:

```python
def merged_revert(deploying, not_live, run):
    """The roll back's pull request is merged as r90, whose CI run on main is `run`; its release was tried once."""
    reverting(deploying, not_live)
    deploying.ci["r90"] = [run]
    for _ in range(3):  # merge it, read it merged, release it
        release.rollbacks()
    assert deploy()["revert"]["step"] == "merged" and patch_to("r90") not in [argv for argv, _ in patches(deploying)]


@pytest.mark.parametrize("conclusion", ["failure", "cancelled"])
def test_a_merged_revert_whose_ci_run_did_not_pass_stops(deploying, not_live, conclusion):
    merged_revert(deploying, not_live, deploy_run(conclusion=conclusion))
    assert deploy()["state"] == "stuck"
    assert deploy()["revert"]["why"] == ("The roll back was merged and not released: CI did not pass on r90 (the "
                                         f"workflow deploy ended with: {conclusion}, {deploy_run()['url']})")
```

6. In `engine/tests/test_state_walk.py`, add this walk directly before `def not_released_run(`. A walk drives a state
   change through the real code:

```python
@walks("merged", "releasing")
def test_merged_to_releasing_needs_a_ci_run_that_passed(rship, tmp_path):
    """Issue #379: a tap on a commit whose CI run failed moves nothing. Run again and passed, the next tap releases it."""
    rid = release_asked(rship, tmp_path)["id"]
    rship["gh"].ci["c1"] = [deploy_run("failure")]
    decisions.transition(rid, ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    assert state_of(rship["card"]) == "merged" and rship["gh"].branches["production"] == ["c0"]
    rship["gh"].ci["c1"] = [deploy_run()]
    decisions.transition(release.load("o/r")["standing"], ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    assert state_of(rship["card"]) == "releasing" and rship["gh"].branches["production"] == ["c0", "c1"]
```

7. In `engine/tests/test_states.py`, the dict `DIFFERENCES` lists the known gaps between the code and the state table.
   This gap closes, so take `379: "release.py"` out. The dict then reads:

```python
DIFFERENCES = {375: "pipeline.py", 376: "progress.py",
               381: "pipeline.py", 385: "pipeline.py", 386: "pipeline.py",
               397: "adhoc.py"}
```

8. Run `bash scripts/test-engine.sh -n 4 tests/test_release.py tests/test_state_walk.py`. The new tests must fail. Many
   old tests fail too, because the stand-in now expects the new fields.

9. In `engine/muster/release.py`, replace the `# run state: merged -> releasing` comment and the whole `tested` function
   with this:

```python
# run state: merged -> releasing (muster/states.py): the commit's CI run passed
def tested(repo, base, sha):
    """Refused(why) when a run that a push to `base` started for `sha` did not pass, or there is none. A commit with
    [skip ci] in its message starts none (issue 280). A run GitHub runs again keeps its number and gives its newest
    result, so it can pass later."""
    try:
        found = json.loads(core.run(["gh", "run", "list", "-R", repo, "--commit", sha, "--branch", base, "--event",
                                     "push", "--json", RUNS], env=decisions.human_gh_env()))
    except (core.CommandError, ValueError) as error:
        raise Refused(f"GitHub's runs for {sha[:7]} on {base} could not be read ({adhoc.last_line(error)})") from error
    if not found:
        raise Refused(f"no CI run tested {sha[:7]} on {base} (a commit with [skip ci] in its message starts none)")
    broke = next((r for r in found if r["status"] == "completed" and r["conclusion"] not in PASSED), None)
    if broke:
        raise Refused(f"CI did not pass on {sha[:7]} (the workflow {broke['workflowName']} ended with: "
                      f"{broke['conclusion']}, {broke['url']})")
```

10. In `advance`, find these two lines:

```python
    if not tested(repo, base, sha):  # as scripts/publish.sh stops: the live check alone must not judge it
        raise Refused(f"no CI run tested {sha[:7]} on {base} (a commit with [skip ci] in its message starts none)")
```

    Replace them with this one line:

```python
    tested(repo, base, sha)  # as scripts/publish.sh stops: the live check alone must not judge it
```

11. In `engine/muster/states.py`, in the `MOVES` row `("merged", "releasing", ...)`, remove ` (issue #379)`. The row reads:

```python
    ("merged", "releasing", "Release now. The commit's CI run passed; the move is a fast-forward."),
```

12. Run the Verify command. All tests pass. Then run `(cd engine && .venv/bin/ruff check muster tests)`.

**Verify:** `! grep -q 'issue #379' engine/muster/release.py && bash scripts/test-engine.sh -n 4 tests/test_release.py tests/test_release_tip.py tests/test_states.py tests/test_state_walk.py tests/test_moves_requests.py`

## Task 2
**While CI still runs, a tap is refused and a release with no tap waits**

**Exists because:** without it, `Release now` moves production before the tests end. The dumb alternative, one plain refusal
for every caller, breaks two paths. A release by itself would stop and ask the human each time. A roll back would stop for
good, because `revert_release` calls `stuck` on any `Refused`, and the bad release would stay up.

**Model:** sonnet

**Files:**
- `engine/muster/release.py`
- `engine/tests/test_release.py`

**Interfaces:**
- Takes `tested(repo, base, sha)` in `engine/muster/release.py`. It returns nothing, and raises `Refused(why)` when there
  is no run or when a run did not pass. `advance` calls it before it moves the branch.
- Takes `tell_about(repo, rec, change, key, what, line)` in the same file: it sends the human one notice about a change.
  The same `key` never makes a second card.
- Takes from `engine/tests/test_release.py`: `FakeGh.ci` (a dict from a commit to its CI runs), `deploy_run(status,
  conclusion, n)`, `later(gh, minutes)` (it sets the clock), and `merged_revert(deploying, not_live, run)`, which merges
  a roll back as commit `r90` with the CI run `run`.
- Gives `class NotYet(Refused)`. `tested` raises it. `move` and `revert_release` catch it before `Refused`.
- Gives `wait_for_ci(repo, rec, change, why)`, which `move` calls for a release by itself.
- Gives new fields in the release record: `ci_since` (the first pass that saw no result yet) in a change and in
  `deploy["revert"]`, and `ci_told` (the human was told) in a change. An old record without them works.

**Rules:**
- Read `engine/AGENTS.md` first. Never run pytest from the repository root: use `scripts/test-engine.sh`.
- Code blocks show the exact indent. Paste them as they are.
- A run that did not pass refuses at once, also while another run still goes.
- A tap is a change with `decision` set to `"release"`. That is also true in a repository with `release_rule` `by-itself`.
- While a release by itself waits, the change stays `merged`, no request is made, and nothing is saved as `refused`. The
  next pass tries again, because `take` reads each `merged` change. This wait has no end. After 60 minutes the human is
  told once, so a run that never ends is not silent.
- The roll back's wait counts from `ci_since`, not from `revert["at"]`. `revert["at"]` is the start of the roll back, and
  the pull request's own checks can use up that hour. Then the roll back would stop at its first look at CI.

**Steps:**

1. In `engine/tests/test_release.py`, add these tests directly after
   `test_a_release_by_itself_is_refused_when_the_commits_ci_run_failed`:

```python
def test_release_now_is_refused_at_once_while_ci_still_runs(shipped):
    rid = merged_and_asked(shipped, "t_1", 7)
    shipped.ci["c7"] = [deploy_run("in_progress", "")]
    config.settings.update(release_rule=["o/r=by-itself"])  # a tap is a tap under this rule too
    answer(rid, release.NOW)
    release.releases()
    assert patches(shipped) == [] and (changes()[7]["state"], changes()[7]["decision"]) == ("held", None)
    assert "The last release was refused: CI still runs on c7. production is unchanged." in standing_text()


@pytest.mark.parametrize("ended", ["success", "failure"])
def test_a_release_by_itself_waits_while_ci_still_runs(shipped, ended):
    config.settings.update(release_rule=["o/r=by-itself"])
    shipped.ci["c7"] = [deploy_run("queued", "")]
    merged_and_asked(shipped, "t_1", 7)
    release.releases()
    assert patches(shipped) == [] and opened() == []
    assert (changes()[7]["state"], release.load("o/r")["refused"]) == ("merged", None)
    shipped.ci["c7"] = [deploy_run(conclusion=ended)]
    release.releases()
    assert changes()[7]["state"] == ("deploying" if ended == "success" else "held")
    assert len(patches(shipped)) == (ended == "success")


def test_a_move_a_crash_cut_short_waits_while_ci_runs_again(shipped):
    """By itself, `moving` saved and the branch not moved: the wait drops `moving`, which would hold back a roll back."""
    config.settings.update(release_rule=["o/r=by-itself"])
    shipped.ci["c7"] = [deploy_run("in_progress", "")]
    merged_and_asked(shipped, "t_1", 7)
    release.save({**release.load("o/r"), "moving": {"sha": "c7", "commits": ["c7"]}})
    release.releases()
    assert release.load("o/r")["moving"] is None and changes()[7]["state"] == "merged" and opened() == []
    del shipped.ci["c7"]
    release.releases()
    assert len(patches(shipped)) == 1 and changes()[7]["state"] == "deploying"


def test_a_release_by_itself_that_waits_an_hour_for_ci_says_so_once(deploying):
    """A run can wait for days (no runner, an approval). The release goes on waiting, and the human knows. A newer merge
    does not start the hour again."""
    config.settings.update(release_rule=["o/r=by-itself"])
    deploying.ci.update(c7=[deploy_run("waiting", "")], c9=[deploy_run("queued", "")])
    merged_and_asked(deploying, "t_1", 7)
    later(deploying, 50)
    merged_and_asked(deploying, "t_2", 9, "Import CSV")
    assert deploying.told == []
    for minutes in (61, 62, 130):
        later(deploying, minutes)
        release.releases()
    assert deploying.told == [("t_1", "ci-waits:c7", (
        "⚠️ production is not released yet: CI still runs on c9. It has waited for more than 60 minutes. Muster looks "
        "again about once a minute, and releases it by itself when CI passes."))]
    assert [c["state"] for c in changes().values()] == ["merged", "merged"] and opened() == []
    del deploying.ci["c9"]  # it passed
    release.releases()
    assert [argv for argv, _ in patches(deploying)] == [patch_to("c9")]
```

2. Add these tests directly after the helper `merged_revert`:

```python
def test_a_merged_revert_waits_for_its_ci_run_and_is_released(deploying, not_live):
    merged_revert(deploying, not_live, deploy_run("in_progress", ""))
    later(deploying, 59)
    release.rollbacks()
    assert deploy()["state"] == "failed" and told(deploying, "stuck:c7") == []
    del deploying.ci["r90"]  # it passed
    later(deploying, 61)  # however late it is read: a run that passed is released
    release.rollbacks()
    assert [argv for argv, _ in patches(deploying)].count(patch_to("r90")) == 1
    assert (deploy()["sha"], deploy()["rollback"], deploy()["state"]) == ("r90", True, "following")


def test_a_merged_revert_stops_when_its_ci_run_still_goes_after_an_hour(deploying, not_live):
    merged_revert(deploying, not_live, deploy_run("in_progress", ""))
    later(deploying, 61)
    release.rollbacks()
    release.rollbacks()
    d = deploy()
    assert (d["sha"], d["state"]) == ("c7", "stuck") and patch_to("r90") not in [a for a, _ in patches(deploying)]
    assert d["revert"]["why"] == "The roll back was merged and not released: CI still runs on r90 after 60 minutes"
    [line] = told(deploying, "stuck:c7")
    assert line.startswith("⚠️ The roll back was merged and not released: CI still runs on r90 after 60 minutes.")


def test_the_wait_for_a_merged_reverts_ci_run_has_its_own_hour(deploying, not_live):
    """Its pull request took 50 minutes of the first hour: the wait for CI on main still gets a whole one."""
    reverting(deploying, not_live)
    deploying.ci["r90"] = [deploy_run("in_progress", "")]
    for minutes in (50, 51, 52, 111):
        later(deploying, minutes)
        release.rollbacks()
    assert deploy()["state"] == "failed"
    later(deploying, 113)
    release.rollbacks()
    assert deploy()["state"] == "stuck"
```

3. Run `bash scripts/test-engine.sh -n 4 tests/test_release.py`. The eight new test cases must fail, and no other.

4. In `engine/muster/release.py`, replace the `# run state: merged -> releasing` comment and the whole `tested` function
   with this. It goes directly after `class Refused`:

```python
class NotYet(Refused):
    """CI has no result for the commit yet. A tap is refused with it; a release with no tap waits for a later pass."""


# run state: merged -> releasing (muster/states.py): the commit's CI run passed
def tested(repo, base, sha):
    """Refused(why) when a run that a push to `base` started for `sha` did not pass, or there is none; else NotYet(why)
    while one has not ended. A commit with [skip ci] in its message starts none (issue 280). A run GitHub runs again
    keeps its number and gives its newest result, so it can pass later."""
    try:
        found = json.loads(core.run(["gh", "run", "list", "-R", repo, "--commit", sha, "--branch", base, "--event",
                                     "push", "--json", RUNS], env=decisions.human_gh_env()))
    except (core.CommandError, ValueError) as error:
        raise Refused(f"GitHub's runs for {sha[:7]} on {base} could not be read ({adhoc.last_line(error)})") from error
    if not found:
        raise Refused(f"no CI run tested {sha[:7]} on {base} (a commit with [skip ci] in its message starts none)")
    broke = next((r for r in found if r["status"] == "completed" and r["conclusion"] not in PASSED), None)
    if broke:
        raise Refused(f"CI did not pass on {sha[:7]} (the workflow {broke['workflowName']} ended with: "
                      f"{broke['conclusion']}, {broke['url']})")
    if any(r["status"] != "completed" for r in found):
        raise NotYet(f"CI still runs on {sha[:7]}")
```

5. `move` ends with this text:

```python
    try:
        commits, tip = advance(repo, rec, change["sha"])
        begin_deploy(repo, rec, change["sha"], commits, tip=tip)
    except Refused as why:
        refuse(repo, rec, change, str(why))
```

   Replace it with the text below, which also adds the function `wait_for_ci` after `move`. The `NotYet` part must come
   before the `Refused` part, because `NotYet` is a kind of `Refused`. `wait_for_ci` always saves, with or without a
   saved `moving`:

```python
    try:
        commits, tip = advance(repo, rec, change["sha"])
        begin_deploy(repo, rec, change["sha"], commits, tip=tip)
    except NotYet as why:
        if change["decision"] == "release":  # a tap is answered at once
            refuse(repo, rec, change, str(why))
        else:
            wait_for_ci(repo, rec, change, why)
    except Refused as why:
        refuse(repo, rec, change, str(why))


def wait_for_ci(repo, rec, change, why):
    """A release by itself that has no CI result yet: the change stays `merged`, so take tries it again on the next
    pass. A `moving` a crash left is dropped: advance compared, and the branch had not moved. The wait has no end, so
    once DEPLOY_WAIT is past the human is told, once. That clock is the oldest waiting change's: a newer merge does not
    start it again. Told before it is saved: the key makes a replay after a crash the same card."""
    now = time.time()
    change.setdefault("ci_since", now)
    rec["moving"] = None
    first = min((c for c in rec["changes"] if c["state"] == "merged" and c.get("ci_since")),
                key=lambda c: c["ci_since"], default=change)
    if now - first["ci_since"] > DEPLOY_WAIT and not first.get("ci_told"):
        tell_about(repo, rec, first, f"ci-waits:{first['sha']}", "release waits for CI",
                   f"⚠️ {rec['branch']} is not released yet: {why}. It has waited for more than {DEPLOY_WAIT // 60} "
                   "minutes. Muster looks again about once a minute, and releases it by itself when CI passes.")
        first["ci_told"] = True
    save(rec)
```

6. Replace the whole `revert_release` function with this. Only the docstring and the `except NotYet` part are new. The
   `try` block stays inside `if rec["branch"] != rec["base"]:`, where it is today:

```python
def revert_release(repo, rec):
    """The step `merged`: released like any release, as a roll back carrying the failed deploy's cards. advance
    compares first, so a replay after a crash moves nothing twice. While the revert has no CI result it waits for the
    next pass, up to DEPLOY_WAIT from the first pass that saw none: the pull request's own checks used `at`'s hour."""
    d = rec["deploy"]
    sha = tip = d["revert"]["sha"]
    if rec["branch"] != rec["base"]:
        # advance moves to a commit of the base: one past the revert's parent would release what nobody approved
        held_back = also(repo, rec, sha)
        if held_back:
            stuck(repo, rec, f"The roll back was merged and not released: {held_back}")
            return
        try:
            _, tip = advance(repo, rec, sha)
        except NotYet as why:
            since = d["revert"].setdefault("ci_since", time.time())
            save(rec)
            if time.time() - since > DEPLOY_WAIT:
                stuck(repo, rec, f"The roll back was merged and not released: {why} after {DEPLOY_WAIT // 60} minutes")
            return
        except Refused as why:
            stuck(repo, rec, f"The roll back was merged and not released: {why}")
            return
    rec["reverted"] = rec.get("reverted", []) + [c for c in d["commits"] if c not in rec.get("reverted", [])]
    begin_deploy(repo, rec, sha, [sha], cards=list(d["cards"]), rollback=True, tip=tip)
```

7. Run the Verify command. All tests pass. Then run `(cd engine && .venv/bin/ruff check muster tests)`.

**Verify:** `grep -q 'class NotYet' engine/muster/release.py && bash scripts/test-engine.sh -n 4 tests/test_release.py tests/test_release_tip.py tests/test_states.py tests/test_state_walk.py tests/test_crash_walk.py tests/test_moves_requests.py`

## Task 3
**With no tap, a run not listed yet or one failed read does not end the wait**

**Exists because:** a roll back now reads GitHub about once a minute for up to an hour. Without this task, one failed read
in that time stops it for good. So does a look at GitHub in the seconds between the merge and the moment GitHub lists the
new run. The dumb alternative, to wait an hour for every reason, hides a commit that will never have a run.

**Model:** sonnet

**Files:**
- `engine/muster/release.py`
- `engine/tests/test_release.py`

**Interfaces:**
- Takes from `engine/muster/release.py`: `class NotYet(Refused)`, which means "no CI result yet". `tested` raises it while a
  run still goes. `move` refuses a tap with it at once, and calls `wait_for_ci(repo, rec, change, why)` when there was no
  tap. `revert_release` waits on it, and calls `stuck` when `DEPLOY_WAIT` (60 minutes) is past.
- Takes `RUN_GRACE` (5 minutes), `CHECK_TRIES` (3) and `unread(repo, rec, error)` from the same file. `unread` raises the
  error to the pass, which logs it and tries again. After the roll back's first hour, it calls `stuck` only when 3 reads
  in a row over 5 minutes failed.
- Takes from `engine/tests/test_release.py`: `merged_revert(deploying, not_live, run)`, which merges a roll back as commit
  `r90` with the CI run `run`, `FakeGh.ci` (a dict from a commit to its CI runs) and `FakeGh.untested` (commits with no run).
- Gives `class NoRun(NotYet)` and `class Unread(NotYet)`, and a fourth argument of `unread`: `what`, the thing not read.

**Rules:**
- Read `engine/AGENTS.md` first. Never run pytest from the repository root: use `scripts/test-engine.sh`.
- Code blocks show the exact indent. Paste them as they are.
- A tap does not change: no run, or a failed read, refuses it at once, with the same words as before.
- No run still refuses with no tap too, but only after `RUN_GRACE`. This is the limit `follow()` uses for a deploy run.

**Steps:**

1. In `engine/tests/test_release.py`, in `FakeGh.__init__`, add this line directly after the line that starts with
   `self.untested = set()`:

```python
        self.ci_error = None  # what release.tested's `gh run list` fails with
```

2. In `FakeGh.__call__`, add these two lines directly after the line that ends with `# release.tested: its CI runs`:

```python
                if self.ci_error:
                    raise core.CommandError(self.ci_error)
```

3. Add these tests directly before `test_a_change_already_on_the_deploy_branch_is_not_moved_again`:

```python
def test_a_release_by_itself_waits_five_minutes_for_its_ci_run_to_be_listed(deploying):
    """GitHub lists a push's run some seconds after the merge, and the pass after a merge can be sooner."""
    config.settings.update(release_rule=["o/r=by-itself"])
    deploying.untested.update(("c7", "c9"))
    merged_and_asked(deploying, "t_1", 7)
    later(deploying, 4)
    release.releases()
    assert (changes()[7]["state"], opened(), patches(deploying)) == ("merged", [], [])
    deploying.untested.discard("c7")
    release.releases()
    assert [argv for argv, _ in patches(deploying)] == [patch_to("c7")]
    merged_and_asked(deploying, "t_2", 9, "Import CSV")
    later(deploying, 10)
    release.releases()
    assert changes()[9]["state"] == "held" and len(patches(deploying)) == 1
    assert "The last release was refused: no CI run tested c9 on main" in standing_text()


@pytest.mark.parametrize("compare", [True, False])
def test_a_release_by_itself_tries_again_after_a_failed_read(shipped, monkeypatch, compare):
    config.settings.update(release_rule=["o/r=by-itself"])
    if compare:
        failing_compare(shipped, monkeypatch, "c7...main", 1)
    else:
        shipped.ci_error = "gh: HTTP 502"
    merged_and_asked(shipped, "t_1", 7)
    assert (changes()[7]["state"], opened(), patches(shipped)) == ("merged", [], [])
    shipped.ci_error = None
    release.releases()
    assert changes()[7]["state"] == "deploying" and len(patches(shipped)) == 1


def test_release_now_is_refused_at_once_when_githubs_runs_cannot_be_read(shipped):
    rid = merged_and_asked(shipped, "t_1", 7)
    shipped.ci_error = "gh: HTTP 502"
    answer(rid, release.NOW)
    release.releases()
    assert patches(shipped) == [] and changes()[7]["state"] == "held"
    assert "GitHub's runs for c7 on main could not be read (gh: HTTP 502)" in standing_text()
```

4. Add these tests directly before `test_a_merged_revert_whose_ci_run_did_not_pass_stops`. Put them above its
   `@pytest.mark.parametrize` line:

```python
def test_a_merged_revert_waits_five_minutes_for_its_ci_run_to_be_listed(deploying, not_live):
    reverting(deploying, not_live)
    deploying.untested.add("r90")
    for minutes in (0, 0, 0, 4):  # merge it, read it merged, release it, and again
        later(deploying, minutes)
        release.rollbacks()
    assert (deploy()["state"], deploy()["revert"]["step"]) == ("failed", "merged")
    later(deploying, 6)
    release.rollbacks()
    assert deploy()["state"] == "stuck" and patch_to("r90") not in [argv for argv, _ in patches(deploying)]
    assert deploy()["revert"]["why"].startswith("The roll back was merged and not released: no CI run tested r90 on main")


def test_a_failed_read_does_not_stop_a_merged_revert(deploying, not_live):
    """Before the hour, and after it: only three failed reads in a row over five minutes stop it, as for its pull
    request."""
    merged_revert(deploying, not_live, deploy_run("in_progress", ""))
    for minutes in (30, 61):
        deploying.ci_error = "gh: HTTP 502"
        later(deploying, minutes)
        release.rollbacks()
        assert deploy()["state"] == "failed" and told(deploying, "stuck:c7") == []
    deploying.ci_error = None
    del deploying.ci["r90"]  # it passed
    release.rollbacks()
    assert (deploy()["sha"], deploy()["state"]) == ("r90", "following")


def test_failed_reads_that_are_not_in_a_row_do_not_stop_a_merged_revert(deploying, not_live):
    """Its pull request took 50 minutes, so the wait for CI goes on past the hour that failed reads are counted after."""
    reverting(deploying, not_live)
    deploying.ci["r90"] = [deploy_run("in_progress", "")]
    for minutes, error in ((50, None), (51, None), (52, None), (61, "gh: HTTP 502"), (65, None), (67, "gh: HTTP 502"),
                           (68, "gh: HTTP 502")):
        later(deploying, minutes)
        deploying.ci_error = error
        release.rollbacks()
    assert deploy()["state"] == "failed"


def test_a_merged_revert_whose_runs_stay_unreadable_after_the_hour_stops(deploying, not_live):
    merged_revert(deploying, not_live, deploy_run("in_progress", ""))
    deploying.ci_error = "gh: HTTP 502"
    for minutes in (61, 63):
        later(deploying, minutes)
        release.rollbacks()
        assert deploy()["state"] == "failed"
    later(deploying, 67)
    release.rollbacks()
    assert deploy()["state"] == "stuck"
    assert deploy()["revert"]["why"] == ("The roll back was merged and not released: CI's result for r90 could not be "
                                         "read within 60 minutes (gh: HTTP 502)")
```

5. Run `bash scripts/test-engine.sh -n 4 tests/test_release.py`. These must fail, and no other: each new test but
   `test_release_now_is_refused_at_once_when_githubs_runs_cannot_be_read`. That one passes already. It keeps the tap as it is.

6. In `engine/muster/release.py`, replace everything from the line `class NotYet(Refused):` to the end of the `tested`
   function with this:

```python
class NotYet(Refused):
    """CI has no result for the commit yet. A tap is refused with it; a release with no tap waits for a later pass."""
    limit = DEPLOY_WAIT  # s a roll back waits for it


class NoRun(NotYet):
    """GitHub lists no run. It lists one some seconds after the push, so a release with no tap waits RUN_GRACE."""
    limit = RUN_GRACE


class Unread(NotYet):
    """GitHub could not be read; `__cause__` is the error."""


# run state: merged -> releasing (muster/states.py): the commit's CI run passed
def tested(repo, base, sha):
    """Refused(why) when a run that a push to `base` started for `sha` did not pass, NoRun when there is none, Unread
    when GitHub cannot be read, else NotYet while one has not ended. A commit with [skip ci] in its message starts none
    (issue 280). A run GitHub runs again keeps its number and gives its newest result, so it can pass later."""
    try:
        found = json.loads(core.run(["gh", "run", "list", "-R", repo, "--commit", sha, "--branch", base, "--event",
                                     "push", "--json", RUNS], env=decisions.human_gh_env()))
    except (core.CommandError, ValueError) as error:
        raise Unread(f"GitHub's runs for {sha[:7]} on {base} could not be read ({adhoc.last_line(error)})") from error
    if not found:
        raise NoRun(f"no CI run tested {sha[:7]} on {base} (a commit with [skip ci] in its message starts none)")
    broke = next((r for r in found if r["status"] == "completed" and r["conclusion"] not in PASSED), None)
    if broke:
        raise Refused(f"CI did not pass on {sha[:7]} (the workflow {broke['workflowName']} ended with: "
                      f"{broke['conclusion']}, {broke['url']})")
    if any(r["status"] != "completed" for r in found):
        raise NotYet(f"CI still runs on {sha[:7]}")
```

7. In `advance`, only the failed compare changes its class. Find these two lines:

```python
        why = f"GitHub did not compare {branch} with {base} for {sha[:7]} ({adhoc.last_line(error)})"
        raise Refused(why) from error
```

   Replace them with:

```python
        why = f"GitHub did not compare {branch} with {base} for {sha[:7]} ({adhoc.last_line(error)})"
        raise Unread(why) from error
```

8. In `wait_for_ci`, find these two lines:

```python
    change.setdefault("ci_since", now)
    rec["moving"] = None
```

   Replace them with:

```python
    change.setdefault("ci_since", now)
    if isinstance(why, NoRun) and now - change["ci_since"] > why.limit:
        refuse(repo, rec, change, str(why))
        return
    rec["moving"] = None
```

9. In `unread`, replace the `def` line and the first line of its docstring. Find:

```python
def unread(repo, rec, error):
    """The revert's pull request could not be read: tried again each pass. Before DEPLOY_WAIT the error reaches the
```

   Replace with:

```python
def unread(repo, rec, error, what="The roll back's pull request"):
    """`what` of the revert could not be read: tried again each pass. Before DEPLOY_WAIT the error reaches the
```

10. At the end of `unread`, find:

```python
        stuck(repo, rec, f"The roll back's pull request could not be read within {DEPLOY_WAIT // 60} minutes "
```

    Replace with:

```python
        stuck(repo, rec, f"{what} could not be read within {DEPLOY_WAIT // 60} minutes "
```

11. In `revert_release`, replace the whole `except NotYet as why:` part, down to its `return`, with this. The `Unread`
    part must come first, because `Unread` is a kind of `NotYet`. The `except Refused` part below it stays:

```python
        except Unread as why:
            unread(repo, rec, why.__cause__,
                   f"The roll back was merged and not released: CI's result for {sha[:7]}")
            return
        except NotYet as why:
            since = d["revert"].setdefault("ci_since", time.time())
            d["revert"].pop("unread", None)  # GitHub was read: only failed reads in a row stop the roll back
            save(rec)
            if time.time() - since > why.limit:
                stuck(repo, rec, f"The roll back was merged and not released: {why} after {why.limit // 60} minutes")
            return
```

12. Run the Verify command. All tests pass. Then run `(cd engine && .venv/bin/ruff check muster tests)`.

**Verify:** `grep -q 'class NoRun' engine/muster/release.py && bash scripts/test-engine.sh -n 4 tests/test_release.py tests/test_release_tip.py tests/test_states.py tests/test_state_walk.py tests/test_crash_walk.py tests/test_moves_requests.py`

## Task 4
**The manual and AGENTS.md say what Release now checks**

**Exists because:** without it, `AGENTS.md` tells every agent that Release now "does not wait for CI first", and a person
whose tap is refused finds no text that says what to do next.

**Model:** haiku

**Files:**
- `AGENTS.md`
- `docs/muster/setup.md`
- `docs/muster/reference.md`

**Interfaces:** none. This task changes text only. It describes `tested`, `move` and `revert_release` in
`engine/muster/release.py`, which already work this way.

**Steps:**

1. In `AGENTS.md`, under `## Shipping`, find this text. It is in the middle of one long line:

```text
that is the deploy run muster follows after Release now, which does not wait for CI first. When GitHub cancelled that CI run (a job ran past its `timeout-minutes`), `scripts/ci-passed.sh` prints
```

   Replace it with this text, on the same line:

```text
that is the deploy run muster follows after Release now. Release now looks at CI before it moves `production`: a tap on a commit whose CI run failed, was cancelled or still runs moves nothing, and the next Release request says why, with a link to a failed run. Run a failed or cancelled run again on GitHub, and tap again when it passed. In `scripts/publish.sh` and in that deploy run, when GitHub cancelled the CI run (a job ran past its `timeout-minutes`), `scripts/ci-passed.sh` prints
```

2. In `docs/muster/setup.md`, under `### Releasing`, the first list ends with the line
   `everything merged before that commit too. Each request lists those changes.` Add these items directly after it:

```markdown
- The commit's CI must have passed. Muster reads every GitHub Actions run that the push to the base branch started for
  that commit, of any workflow. It moves nothing when one failed or was cancelled, or when there is no run. The changes
  are held, and the next request says why, with a link to the run. Run it again on GitHub, then tap `Release now` again.
  To release in spite of it, move the deploy branch to that commit yourself, then tap: muster records the release.
- While CI still runs, a tap on `Release now` is refused at once with `CI still runs on <commit>`. A release by itself
  waits, and muster looks again about once a minute. After an hour it tells you once, and goes on waiting. A roll back
  also waits, for up to an hour, and then it stops and you are told.
```

3. In the same file, a few lines lower, find:

```text
`by-itself` releases each merged change at once, and `never` stops
at the merge.
```

   Replace it with:

```text
`by-itself` releases each merged change
when its CI has passed, and `never` stops at the merge.
```

4. In `docs/muster/reference.md`, find this table row:

```text
| `Release` | A change merged and `release_rule` is `ask-me` | `Release now` | Fast-forwards the deploy branch to that change's merge commit, releasing everything merged before it |
```

   Replace it with this row:

```text
| `Release` | A change merged and `release_rule` is `ask-me` | `Release now` | Fast-forwards the deploy branch to that change's merge commit, releasing everything merged before it. Refused when that commit's CI run failed, was cancelled, still runs or does not exist |
```

5. Run the Verify command.

**Verify:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && ! grep -q 'does not wait for CI first' AGENTS.md && grep -q 'Release now looks at CI before it moves' AGENTS.md && grep -q 'CI still runs on <commit>' docs/muster/setup.md && grep -q 'when its CI has passed' docs/muster/setup.md && grep -q 'still runs or does not exist' docs/muster/reference.md`

## Not in this plan

The design asks for none of these. They are here so that a reviewer can see they were looked at.

- **A commit whose runs were all skipped counts as passed.** The design says to reuse `PASSED`, and `PASSED` holds `skipped`.
- **A release by itself tries only the newest merged change, as today.** If work merges more often than CI ends, it can
  wait for long. The notice after 60 minutes tells the human.
- **A setting that names the CI workflow.** See "Choices a reviewer asked about".
- **The compare that `revert_release` makes first, in `also`.** A failed one already reaches the pass and is tried again.

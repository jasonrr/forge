# Plan: one module finds a run's pull request

**Goal:** every read of a branch's pull requests in `engine/muster/` goes through one new module,
`engine/muster/pulls.py`, which holds the one rule that a pull request from a fork (its head repository is not the
run's repository, `isCrossRepository`) is never the run's. That fixes a bug found by reading the code. Today
`gh pr list --head <branch>` matches the branch name in any repository. So an open fork pull request with the
run's branch name makes `adhoc.verify` say "2 pull requests are open from this branch", and a finished run looks
unfinished. A merged one makes `publish.refuse_merged` refuse to publish.

There is no design file. The design is the human's issue text: "One module finds the run's pull request and knows its
state. The callers ask it. ... one rule about forks ... 7 reads, one interface ... Tests stop matching exact gh
commands." Out of scope: issues #260, #259 and #131. Do not design for them.

**Branch:** `fix/run-pull-request-2`

**Whole-feature verify:** `bash scripts/test-engine.sh tests/test_pulls.py tests/test_publish.py tests/test_runs.py tests/test_launch.py tests/test_release.py tests/test_core.py tests/test_role_runs.py`
(about 95 s). Then run the full engine suite once: `bash scripts/test-engine.sh` (budget 8 minutes, `docs/learnings.md`).

> Note for every task: `tests/test_conflicts.py`, `tests/test_revision_retry.py`, `tests/test_outside_push.py`, `tests/test_bridge.py`, `tests/test_cards.py` and `tests/test_slack.py` cannot pass inside the sandbox (they need Hermes). No Verify names them. Do not run them and do not edit them. The coordinator runs them outside the sandbox before the merge.

## Context every task needs

- Engine rules: `engine/AGENTS.md`. Run tests only through `bash scripts/test-engine.sh tests/<file>.py` from the
  repository root, never pytest from the root (`AGENTS.md`). Every Verify below runs offline.
- This is a refactor. Behaviour stays the same except one thing: a fork's pull request is dropped from every read
  listed below. Each caller keeps its own state, base, draft and head checks exactly as they are.
- **The interface (made in Task 1, used by Tasks 2 to 5):**
  `pulls.of_branch(repo, branch, env=None) -> list[dict]`. It returns the pull requests from `branch` in `repo`
  itself, in every state, in gh's order (newest first). Each dict has the keys in `pulls.FIELDS`. It raises
  `core.CommandError` when gh cannot answer, as the reads it replaces do. `env` goes to `core.run` unchanged
  (`publish.bot_env()` for bot reads, `None` for the operator's login, as each caller uses today).
- `pulls.FIELDS` is one fixed string, the union of the fields the seven reads ask for today, plus
  `isCrossRepository`. It is fixed so that a caller test fakes one call shape. A pull request with no
  `isCrossRepository` key counts as the repository's own: older test fakes leave the key out.
- **How tests change:** a unit test of a moved caller fakes `pulls.of_branch` with `monkeypatch.setattr(pulls,
  "of_branch", ...)` and does not match gh argv. Only `tests/test_pulls.py` matches the gh argv, once.
  `tests/test_pulls.py` also holds one end-to-end fork test per fixed caller. Each fakes `core.run` at gh level and
  fails on main today. Integration "world" fakes stay as they are: `tests/fake_herdr.py` `World`, the `board`
  fixture, the `w` fixture in `tests/test_conflicts.py` and `Gh` in `tests/test_release.py`. They answer any
  `gh pr list` by `argv[:3]`, and the module still runs `gh pr list`. `Gh` in `tests/test_release.py` returns only
  the requested `--json` fields, so `pulls.FIELDS` must hold every field `release.FIELDS` names.
- **Reads by branch, and what this plan does with each** (found with
  `grep -rnE '"pr", "list"|pulls\?head' engine/muster`):

  | Read | Fork rule today | Plan |
  |---|---|---|
  | `adhoc.verify` (adhoc.py:57) | none: **bug** | Task 3 |
  | `adhoc.ended` (adhoc.py:85) | filters | Task 3 |
  | `publish.open_prs` (publish.py:64), behind `refuse_merged`, `pr_url`, `view` and the create check in `publish` | none: **bug** | Task 2 |
  | `launcher.pull_requests` (launcher.py:147), behind `adhoc` recover and `intake.relaunch` | none: a merged fork PR refuses a relaunch | Task 4 |
  | `conflicts.notice` (conflicts.py:29) | filters | Task 4 |
  | `release.by_branch` (release.py:221) | none: a newer fork PR is enrolled as the run's change | Task 5 |
  | `release.revert_pr` (release.py:1381) | `release.ours` | Task 5 |
  | `cleanup.pull_requests` (cleanup.py:418) | GitHub's `head=<owner>:<branch>`, and `merged_gate` checks `head.repo.full_name` | **Left.** It is already fork-safe. It uses the REST API (`gh api --paginate`) with a different shape (`merged_at`, `head.sha`) and every page, and three cleanup callers read that shape. Moving it would change cleanup for no fix. |

  Reads by URL, not by branch, are **left**: `decisions.view` and `decisions.refusal` (already refuses a fork),
  `events.py:545` (`gh pr view <url> --json headRefName`), the `gh pr view` inside `publish.view` (the URL comes from
  `pr_url`, which is fixed in Task 2), and `release.revert_merge`. `release.ours` stays as it is, because
  `revert_merge` still calls it on a pull request read by URL. `gh pr create`, `edit`, `comment`, `ready` and
  `merge` are writes, and they stay too.
- Learnings followed (`docs/learnings.md`): single-file Verify lines, not whole-suite runs (the role-clean-env and
  hermes-update entries). Moves are keyed by (module, name), and module names must not collide with locals
  (clarify-code-organization). That is why the module is `pulls`, not `prs`: `prs` is a local name in adhoc,
  launcher and release.

## Task 1
**`muster/pulls.py`: the branch's pull requests, never a fork's**

- **Exists because:** each caller asks GitHub its own way, and four of them let a fork's pull request with the same
  branch name count as the run's. The rule needs one home before any caller can use it.
- **Model:** sonnet
- **Files:** create `engine/muster/pulls.py` and `engine/tests/test_pulls.py`.
- **Gives:** `pulls.of_branch(repo, branch, env=None)` and `pulls.FIELDS`, as in "The interface" above.
- **Steps, test first.** Write `engine/tests/test_pulls.py`:

```python
"""pulls: the one reader of a branch's pull requests. A fork's pull request with the same branch name is never the run's."""

import json

import pytest

from muster import core, pulls

OWN = {"number": 9, "url": "https://github.com/o/r/pull/9", "state": "OPEN", "isCrossRepository": False}
FORK_OPEN = {"number": 10, "url": "https://github.com/o/r/pull/10", "state": "OPEN", "isCrossRepository": True}
FORK_MERGED = {"number": 11, "url": "https://github.com/o/r/pull/11", "state": "MERGED", "isCrossRepository": True}


@pytest.fixture
def gh(monkeypatch):
    """core.run as gh: `gh pr list` answers gh["prs"]; git answers HEAD "h1" and a clean tree."""
    seen = {"calls": [], "prs": []}

    def fake(argv, env=None, **_):
        seen["calls"].append((argv, env))
        if argv[:3] == ["gh", "pr", "list"]:
            return json.dumps(seen["prs"])
        if argv[0] == "git":
            return "h1\n" if "rev-parse" in argv else ""
        raise AssertionError(argv)
    monkeypatch.setattr(core, "run", fake)
    return seen


@pytest.mark.parametrize("fork", [FORK_OPEN, FORK_MERGED])
def test_a_forks_pull_request_with_the_same_branch_name_is_never_the_runs(gh, fork):
    gh["prs"] = [fork, OWN]
    assert pulls.of_branch("o/r", "feat/x") == [OWN]


def test_a_pull_request_with_no_fork_field_is_the_repositorys_own(gh):
    gh["prs"] = [{"url": "u", "state": "OPEN"}]
    assert pulls.of_branch("o/r", "feat/x") == [{"url": "u", "state": "OPEN"}]


def test_it_asks_gh_for_every_state_of_the_branch_in_the_runs_repository(gh):
    env = {"GH_CONFIG_DIR": "/bot"}
    pulls.of_branch("o/r", "feat/x", env=env)
    [(argv, used)] = gh["calls"]
    assert argv == ["gh", "pr", "list", "-R", "o/r", "--head", "feat/x", "--state", "all", "--json", pulls.FIELDS]
    assert used is env
    assert {"isCrossRepository", "number", "url", "state", "title", "isDraft", "headRefOid", "baseRefName",
            "closedAt", "mergedAt", "mergeCommit", "mergeable"} == set(pulls.FIELDS.split(","))
```

  Run it and see it fail (there is no `muster.pulls`). Then write `engine/muster/pulls.py`. It follows the shape of
  the reads it replaces (`json.loads(core.run([...]))`, as in `launcher.pull_requests`):

```python
"""pulls: the pull requests of a run's branch, as GitHub has them. Every read of a branch's pull requests asks here.

One rule lives here: a pull request whose head is in another repository (a fork with a branch of the same name) is
never the run's. `gh pr list --head` matches the branch name only, in any repository.
"""

import json

from . import core

# The union of what the callers read, and the fork flag. A pull request with no flag is the repository's own.
FIELDS = ("number,url,state,title,isDraft,headRefOid,baseRefName,closedAt,mergedAt,mergeCommit,mergeable,"
          "isCrossRepository")


def of_branch(repo, branch, env=None):
    """The pull requests from `branch` of `repo` itself, in every state, newest first. Raises CommandError when gh
    cannot answer: unknown is never "none"."""
    found = json.loads(core.run(["gh", "pr", "list", "-R", repo, "--head", branch, "--state", "all",
                                 "--json", FIELDS], env=env))
    return [pr for pr in found if not pr.get("isCrossRepository")]
```

  No caller changes in this task.

**Verify:** `bash scripts/test-engine.sh tests/test_pulls.py`

## Task 2
**`publish.open_prs` asks `pulls`: a merged fork pull request no longer stops publishing**

- **Exists because:** `publish.open_prs` lists fork pull requests too. So `refuse_merged` refuses a run whose
  branch name a merged fork pull request shares, and `pr_url` can return a fork's open pull request. Then
  `set_body`, `comment` and `ready` would act on a stranger's pull request.
- **Model:** sonnet
- **Files:** `engine/muster/publish.py` (`open_prs` and the import line), `engine/tests/test_publish.py` (the `git`
  fixture, one new test), `engine/tests/test_pulls.py` (one new test).
- **Takes:** `pulls.of_branch` from Task 1.
- **Behaviour to keep:** `open_prs` still returns only OPEN and MERGED pull requests, reads the branch of
  `run["lands"]` when that is set (a conflict run), and uses `bot_env()`. `refuse_merged`, `pr_url`, `view` and the
  `if not open_prs(run)` check in `publish` are unchanged.
- **Steps, test first.**
  1. Add to `engine/tests/test_pulls.py`: add `publish` to its `from muster import ...` line, then:

```python
def test_a_merged_fork_pull_request_does_not_stop_a_run_publishing(gh):
    run = {"repo": "o/r", "branch": "feat/x"}
    gh["prs"] = [FORK_MERGED, FORK_OPEN, OWN]
    publish.refuse_merged(run)  # raised "the pull request is merged" before
    assert publish.pr_url(run) == OWN["url"]  # was the fork's
```

  2. In `engine/tests/test_publish.py`, change the `git` fixture so the caller's tests fake the module, not gh argv.
     Add `pulls` to `from muster import config, core, publish, runs`. Add `"asked": []` to `state`. Delete the
     `if argv[:3] == ["gh", "pr", "list"]:` branch from `fake`. After `monkeypatch.setattr(core, "run", fake)`, add:

```python
    monkeypatch.setattr(pulls, "of_branch",
                        lambda repo, branch, env=None: state["asked"].append((repo, branch, env)) or list(state["prs"]))
```

     The `gh pr create` branch still appends to `state["prs"]`, so the existing tests keep their meaning. Then add:

```python
def test_open_prs_asks_pulls_for_the_branch_it_lands_on_with_the_bot_login(git):
    git["prs"] = [*OPEN, {"url": "m", "state": "MERGED"}, {"url": "c", "state": "CLOSED"}]
    assert publish.open_prs(RUN) == [*OPEN, {"url": "m", "state": "MERGED"}]
    publish.open_prs({**RUN, "lands": {"branch": "feat/y", "head": "h" * 40}})
    assert [(repo, branch) for repo, branch, _ in git["asked"]] == [("o/r", "feat/x"), ("o/r", "feat/y")]
    assert git["asked"][0][2]["GH_CONFIG_DIR"] == str(core.gh_config_dir())
```

     Put it after `test_pr_url_is_the_open_one`, because it uses `OPEN`, which is defined just above that test.
  3. In `engine/muster/publish.py`, change the import to `from . import config, core, pulls, runs` and `open_prs` to:

```python
def open_prs(run):
    """The pull requests of the run's branch; a conflict run's (muster.conflicts) is the one it lands on."""
    return [pr for pr in pulls.of_branch(run["repo"], (run.get("lands") or run)["branch"], env=bot_env())
            if pr["state"] in ("OPEN", "MERGED")]
```

  `tests/test_role_runs.py`, `tests/test_pipeline_*.py` and `tests/test_pipeline_loop.py` monkeypatch
  `publish.refuse_merged` or `publish.pr_url` by name, and they need no change.

**Verify:** `bash scripts/test-engine.sh tests/test_pulls.py tests/test_publish.py tests/test_role_runs.py`

## Task 3
**`adhoc.verify` and `adhoc.ended` ask `pulls`: an open fork pull request no longer makes a finished run look unfinished**

- **Exists because:** `adhoc.verify` counts every OPEN or MERGED pull request with the branch's name. An open fork
  pull request makes two, and the run is reported "2 pull requests are open from this branch" and never completes.
  `adhoc.ended` already filters forks itself; it moves so the rule lives in one place.
- **Model:** sonnet
- **Files:** `engine/muster/adhoc.py` (`verify`, `ended`, the import line, the module docstring's "A turn end is
  not success" paragraph), `engine/tests/test_runs.py` (two new tests), `engine/tests/test_pulls.py` (one new test).
- **Takes:** `pulls.of_branch` from Task 1.
- **Behaviour to keep:** every check and message in `verify` after the list (one pull request, its base, draft,
  head, dirty tree) and its operator env (no `env`); `ended` still returns None when any listed pull request is open
  or there are none, else the newest `closedAt` as epoch seconds.
- **Steps, test first.**
  1. Add to `engine/tests/test_pulls.py`: add `adhoc` to its `from muster import ...` line, then:

```python
def test_an_open_fork_pull_request_does_not_make_a_finished_run_look_unfinished(gh):
    own = {**OWN, "headRefOid": "h1", "baseRefName": "main", "isDraft": False}
    gh["prs"] = [{**FORK_OPEN, "headRefOid": "evil", "baseRefName": "main", "isDraft": False}, own]
    run = {"repo": "o/r", "branch": "feat/x", "base": "main", "worktree": "/wt"}
    assert adhoc.verify(run) == (own, None)  # was (None, "2 pull requests are open from this branch")
```

  2. Add to `engine/tests/test_runs.py` (add `import muster.pulls as pulls` beside its other `import muster.` lines):

```python
PULLS_RUN = {"card": "t_v", "repo": "o/r", "branch": "feat/x", "base": "main", "worktree": "/wt"}


def test_verify_judges_what_pulls_names(monkeypatch):
    asked, prs = [], [{"url": "u1", "state": "OPEN", "headRefOid": "h1", "baseRefName": "main", "isDraft": False},
                      {"url": "u0", "state": "CLOSED", "headRefOid": "h0", "baseRefName": "main", "isDraft": False}]
    monkeypatch.setattr(core, "run", lambda argv, env=None, **_: "h1\n" if "rev-parse" in argv else "")
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: asked.append((repo, branch, env)) or prs)
    assert adhoc.verify(PULLS_RUN) == (prs[0], None)
    assert asked == [("o/r", "feat/x", None)]


def test_ended_is_the_last_close_of_what_pulls_names(monkeypatch):
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: [
        {"state": "MERGED", "closedAt": "2026-12-01T00:00:00Z"}, {"state": "CLOSED", "closedAt": "2026-12-02T00:00:00Z"}])
    assert adhoc.ended(PULLS_RUN) == 1796169600  # 2026-12-02T00:00:00Z
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: [{"state": "OPEN", "closedAt": None}])
    assert adhoc.ended(PULLS_RUN) is None
```

  3. In `engine/muster/adhoc.py`, add `pulls` to the `from . import (...)` list after `publish`. In `verify`,
     replace the `prs = [...]` statement with:

```python
    prs = [pr for pr in pulls.of_branch(run["repo"], run["branch"]) if pr["state"] in ("OPEN", "MERGED")]
```

     In `ended`, replace the `prs = [...]` statement with `prs = pulls.of_branch(run["repo"], run["branch"])`.
     In the module docstring, change "non-draft pull request from the run's branch into its base" to "non-draft
     pull request from the run's branch (in the run's own repository: never a fork's, muster.pulls) into its base".
     Keep `import json` and `datetime`; adhoc still uses both.

  The integration tests that feed `gh pr list` through `World.prs` or `board["prs"]` (`tests/test_core.py`,
  `tests/test_revision_retry.py`, `tests/test_outside_push.py`, `tests/test_blocked_revision.py`) need no change.
  `tests/test_events.py`, `tests/test_pipeline_branch.py` and `tests/test_orchestrator_build.py` monkeypatch
  `adhoc.verify` by name, and they need no change either.

**Verify:** `bash scripts/test-engine.sh tests/test_pulls.py tests/test_runs.py tests/test_core.py`

## Task 4
**`launcher.pull_requests` and `conflicts.notice` ask `pulls`**

- **Exists because:** `launcher.pull_requests` counts a merged or open fork pull request with the branch's name as
  "work a relaunch must not run over", so `recover` and `intake.relaunch` refuse a run for a stranger's pull
  request. `conflicts.notice` filters forks itself and moves so the rule lives in one place.
- **Model:** sonnet
- **Files:** `engine/muster/launcher.py` (`pull_requests`, imports), `engine/muster/conflicts.py` (`notice`, imports),
  `engine/tests/test_launch.py` (`test_pull_requests_name_the_open_and_merged_ones_not_a_closed_one`),
  `engine/tests/test_pulls.py` (one new test).
- **Takes:** `pulls.of_branch` from Task 1.
- **Behaviour to keep:** `launcher.pull_requests` returns the URLs of the OPEN and MERGED ones with the operator's
  env. `conflicts.notice` picks the first OPEN pull request into `run["base"]`, read with `publish.bot_env()`, and
  everything after that line is unchanged.
- **Steps, test first.**
  1. Add to `engine/tests/test_pulls.py`: add `launcher` to its `from muster import ...` line, then:

```python
def test_a_fork_pull_request_does_not_refuse_a_relaunch(gh):
    gh["prs"] = [FORK_MERGED, FORK_OPEN]
    assert launcher.pull_requests("o/r", "feat/x") == []  # named both fork urls before
```

  2. In `engine/tests/test_launch.py`, add `import muster.pulls as pulls` beside its other `import muster.` lines,
     and replace `test_pull_requests_name_the_open_and_merged_ones_not_a_closed_one` with:

```python
def test_pull_requests_name_the_open_and_merged_ones_not_a_closed_one(monkeypatch):
    asked = []
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: asked.append((repo, branch, env)) or [
        {"url": "u1", "state": "OPEN"}, {"url": "u2", "state": "MERGED"}, {"url": "u3", "state": "CLOSED"}])
    assert launcher.pull_requests("o/r", "fix/x") == ["u1", "u2"]
    assert asked == [("o/r", "fix/x", None)]
```

  3. In `engine/muster/launcher.py`, add `pulls` to its `from . import ...` line, and make `pull_requests`:

```python
def pull_requests(repo, branch):
    """Open or merged pull requests from the branch: work a relaunch must not run over."""
    return [pr["url"] for pr in pulls.of_branch(repo, branch) if pr.get("state") in ("OPEN", "MERGED")]
```

     Keep `import json`: launcher uses it elsewhere.
  4. In `engine/muster/conflicts.py`, add `pulls` to the `from . import (...)` list after `publish`. In `notice`,
     replace the `pr = next((pr for pr in json.loads(core.run(...)) ...), None)` statement with:

```python
    pr = next((pr for pr in pulls.of_branch(run["repo"], run["branch"], env=publish.bot_env())
               if pr["state"] == "OPEN" and pr["baseRefName"] == run["base"]), None)
```

     Keep `import json`: conflicts uses it at its `core.kanban` call.

  `tests/test_conflicts.py`'s `test_no_run_without_a_conflict_on_the_runs_own_open_pull_request` stays as it is. Its
  `{"isCrossRepository": True}` case now passes through `pulls`' rule. `tests/test_core.py`
  (`test_recover_refuses_an_issue_whose_branch_already_has_a_pull_request`, through `World.prs`) and
  `tests/test_runs.py` (monkeypatches `launcher.pull_requests`) need no change.

**Verify:** `bash scripts/test-engine.sh tests/test_pulls.py tests/test_launch.py tests/test_core.py`

## Task 5
**`release.by_branch` and `release.revert_pr` ask `pulls`**

- **Exists because:** `release.by_branch` takes the highest-numbered pull request with the branch's name, so a newer
  fork pull request is enrolled as the run's release change. `revert_pr` already drops forks through
  `release.ours`; it moves so the read is the same one.
- **Model:** sonnet
- **Files:** `engine/muster/release.py` (`by_branch`, `revert_pr`, imports), `engine/tests/test_release.py` (one new
  test), `engine/tests/test_pulls.py` (one new test).
- **Takes:** `pulls.of_branch` from Task 1.
- **Behaviour to keep:** `by_branch` returns None for no branch or no pull request, else the one with the highest
  `number`, read with the operator's env. `revert_pr` still adopts only a pull request that is OPEN or MERGED and
  `ours(pr, rec)`, read with `publish.bot_env()`. `release.ours`, `release.FIELDS` and `discover` are unchanged.
- **Steps, test first.**
  1. Add to `engine/tests/test_pulls.py`: add `release` to its `from muster import ...` line, then:

```python
def test_a_newer_fork_pull_request_is_not_the_runs_release_change(gh):
    gh["prs"] = [FORK_MERGED, {**OWN, "state": "MERGED"}]
    assert release.by_branch("o/r", "feat/x")["number"] == OWN["number"]  # was the fork's 11
```

  2. Add to `engine/tests/test_release.py` (add `import muster.pulls as pulls` beside its other `import muster.` lines):

```python
def test_by_branch_is_the_newest_of_what_pulls_names(monkeypatch):
    asked = []
    monkeypatch.setattr(pulls, "of_branch",
                        lambda repo, branch, env=None: asked.append((repo, branch)) or [{"number": 3}, {"number": 8}])
    assert release.by_branch("o/r", "feat/x") == {"number": 8}
    assert release.by_branch("o/r", None) is None and asked == [("o/r", "feat/x")]
```

  3. In `engine/muster/release.py`, add `pulls` to its `from . import ...` list. Make `by_branch`'s body after the
     `if not branch` guard:

```python
    found = pulls.of_branch(repo, branch)
    return max(found, key=lambda pr: pr["number"]) if found else None
```

     In `revert_pr`, replace the `prs = json.loads(core.run([... "gh", "pr", "list" ...]))` statement with
     `prs = pulls.of_branch(repo, branch, env=publish.bot_env())`. Keep `import json`: release uses it elsewhere.

  `tests/test_release.py`'s `Gh` fake answers `gh pr list` with only the requested fields, and every field the
  release tests read is in `pulls.FIELDS`. `test_a_pull_request_it_did_not_make_is_never_adopted` (a fork
  `fix/revert-c7`) keeps passing, and its other tests need no change.

**Verify:** `bash scripts/test-engine.sh tests/test_pulls.py tests/test_release.py`

## Task 6
**The manual says a fork's pull request is never the run's**

- **Exists because:** `docs/muster/reference.md` and `docs/muster/architecture.md` state the finished rule as "one
  open or merged, non-draft pull request from the branch", which a reader takes to include a fork's. After Tasks 2
  to 5 that is wrong. No other doc names the moved code: `AGENTS.md`, `engine/AGENTS.md` and `docs/muster/` name
  none of `open_prs`, `by_branch` or `launcher.pull_requests`. `reference.md` line 493 is cleanup's read, which
  this plan leaves, so it stays.
- **Model:** haiku
- **Files:** `docs/muster/reference.md`, `docs/muster/architecture.md`.
- **Steps.**
  1. `docs/muster/reference.md`, the **Completion** bullet (about line 104): change "non-draft pull request goes
     from the branch into the base," to "non-draft pull request goes from the branch (never a fork's branch of the
     same name) into the base,". Keep the
     line wrapping of the bullet at about 110 characters.
  2. `docs/muster/architecture.md`, step 5 (about line 16): change "non-draft pull request from its branch into its
     base has the worktree's HEAD as its head, and" to "non-draft pull request from its branch into its base (never
     a fork's branch of the same name) has the worktree's HEAD as its head, and". In the line below the list, change
     "`adhoc.verify` checks both conditions" to "`adhoc.verify` checks both conditions, reading the pull requests
     through `pulls.of_branch`,".

**Verify:** `grep -q "never a fork's branch of the same name" docs/muster/reference.md && grep -q "never a fork's branch of the same name" docs/muster/architecture.md && grep -q "pulls.of_branch" docs/muster/architecture.md`

## Not in this plan

- `cleanup.pull_requests` and the reads by URL (see the table above), and issues #260, #259 and #131.
- No change to `decisions.refusal` or `release.ours`. They judge a pull request read by URL, and they already refuse
  a fork.

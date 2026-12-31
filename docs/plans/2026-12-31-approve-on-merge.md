# Plan: approve on the Merge tap (review_rule)

**Goal:** in a repository whose base branch requires an approving review, a human's Merge tap first approves the pull
request with the login that did not write it, then merges. Per repository, off unless `review_rule` says `on-tap`.

**Design:** `docs/decisions/2026-12-31-approve-on-merge.md`

**Branch:** `feat/approve-on-merge`

**Verify the whole feature:** `bash scripts/test-engine.sh`

Before the first test in a fresh worktree: `cd engine && uv sync` (the suite needs `engine/.venv`; see "Engine suite"
in `engine/AGENTS.md`). Read `engine/AGENTS.md` before any change under `engine/`, and `home/AGENTS.md` before Task 4.

Followed: the per-repo rule pattern of `merge_rule` in `engine/muster/config.py` (`DEFAULTS`, `REPO_RULES`,
`REPO_KEYS`, `require_rules`); the tap tests in `engine/tests/test_merge_unknown.py`, which use the `world` fixture of
`engine/tests/test_decisions.py`; the lesson in `docs/learnings/releases-and-github.md` ("a request was made from one
fact while its tap checked more → Home showed a button that was refused"); `docs/decisions/2026-11-29-forge-muster-merge.md`
(GitHub's state is the authority; branch protection is never bypassed). Use the words of `GLOSSARY.md`: a question for
a person is a "request"; "Approval" there means a Codex command, so this feature says "approving review" and "review".

## Task 1
**The review_rule setting**

**Exists because:** without a per-repository switch the tap would approve in every repository at once; the human
chose off by default.

**Model:** sonnet

**Files:** `engine/muster/config.py`, `engine/tests/test_config.py`, `docs/muster/setup.md`. Gives Tasks 2 and 3:
`config.review_on_tap(repo) -> bool`.

**Steps, test first:**

1. In `engine/tests/test_config.py`, beside the bad-rule cases (about line 272) and following their pattern, add
   tests that fail now: `review_rule = ["o/a=always"]` raises `ConfigError` naming the allowed values;
   `review_rule = ["o/a=on-tap"]` with `gh_config_dir = ""` raises `ConfigError` whose text contains
   `needs gh_config_dir`; the same with `gh_config_dir` set passes `config.require()` and
   `config.review_on_tap("o/a")` is `True`; with nothing set `config.review_on_tap("o/a")` is `False`.
2. `engine/muster/config.py`:
   - `DEFAULTS`, after `rollback_rule`'s neighbours (lines 34-39):
     `"review_rule": [],  # ["owner/name=on-tap"]: the Merge tap first approves the pull request with the login that did not write it; else never`
   - `REPO_RULES`: add `"review_rule": ("never", "on-tap")`. `REPO_KEYS`: append `"review_rule"`.
   - In `require_rules`, in the `for slug in repos():` loop, beside the `merge_rule` check:
     ```python
     if repo_value("review_rule", slug) == "on-tap" and not settings["gh_config_dir"]:
         raise ConfigError(f"muster: review_rule {slug}=on-tap needs gh_config_dir: with one login nothing can approve")
     ```
   - Beside `merge_paths`:
     ```python
     def review_on_tap(repo):
         """True when the repo's review_rule lets a human's Merge tap approve the pull request first."""
         return repo_value("review_rule", repo) == "on-tap"
     ```
3. `docs/muster/setup.md`, section "Merge, release and the live check"
   (`test_every_rule_setting_is_in_the_manual` needs the key there in backticks; that section must not contain the
   words "supervised", "walled", "sandboxed" or "ad hoc" in any case):
   - Table row after `merge_paths`:
     `| \`review_rule\` | \`never\`, \`on-tap\` | Never: a base branch that requires a review refuses the tap until someone approves |`
   - After the sentence that starts "`release_rule` and `live_check` need", add: "`review_rule` set to `on-tap` needs
     `gh_config_dir`: with one login nothing can approve."
   - In the TOML example add `review_rule   = ["jasonrr/site=on-tap"]`.
   - After the "### Merging by itself" part and before "### Releasing", add:

```markdown
### Approving on the tap

Some repositories require an approving review on the base branch, from a login that did not write the pull request.
With `review_rule` set to `on-tap`, your Merge tap gives that review first:

- It acts only on your own tap, never for a merge by itself. A repository with `merge_rule` set to `by-itself` that
  requires a review waits for your tap.
- It acts only when GitHub says a review is required (`reviewDecision` is `REVIEW_REQUIRED`) and nothing else is
  known to block the merge. Muster reads no ruleset: a repository that requires no review is not approved.
- The review is your own login's, unless you wrote the pull request; then it is the bot login's (`gh_config_dir`).
  It is pinned to the reviewed commit, and its text says it came from your Merge tap.
- It approves only when the base branch's ruleset dismisses stale approvals on a push. Without that, an approval
  for one commit would let later commits merge with no tap, so the tap stops and says to turn it on.
- It does not approve while auto-merge is on for the pull request, or when an agent answered the request.
- When GitHub still blocks the merge after the review (changes were requested, a required check is missing, two
  reviews are needed), the tap stops and says so. The review stays on the pull request.

Branch protection is still never bypassed: the rule adds a real review by a second login on your decision. It sets
no bypass and changes no rule of the repository. It does not give you a second person.
```

4. Run the test file; it passes.

**Verify:** `bash scripts/test-engine.sh tests/test_config.py`

## Task 2
**Readings: a pull request that only lacks a review is not refused before the tap**

**Exists because:** today three readers turn `BLOCKED` into "no", so Home would disable the Merge button and the tap
of Task 3 could never run.

**Model:** sonnet

**Files:** `engine/muster/release.py`, `engine/muster/decisions.py`, `engine/muster/assistant_tools.py`,
`engine/tests/test_decisions.py` (the `World` fake only), `engine/tests/test_release.py` (its `FakeGh` when a read of
the new field fails there, and the two `merge_rule` tests below), new `engine/tests/test_review_rule.py`. Takes `config.review_on_tap` from Task 1.
Gives Task 3: `release.review_only(repo, pr) -> bool`, and `reviewDecision` in `decisions.CHECK_FIELDS`.

**Steps, test first:**

1. `World.__init__` in `engine/tests/test_decisions.py`: add `"reviewDecision": ""` to `self.pr` (its `view` raises
   `KeyError` for a field the dict lacks). Do the same in any other fake that the suite then shows failing on
   `reviewDecision`.
2. Create `engine/tests/test_review_rule.py`. Import as `test_merge_unknown.py` does
   (`from tests.test_decisions import HEAD, URL, build, state, world  # noqa: F401`). Set the rule with
   `monkeypatch.setitem(config.settings, "review_rule", [f"{repo}=on-tap"])` where `repo` is the slug of
   `world.run_dict["repo"]`. A "review-only" pull request is
   `world.pr.update(mergeStateStatus="BLOCKED", reviewDecision="REVIEW_REQUIRED")`. Write these tests and see them fail:
   - `release.review_only(repo, pr)` is `True` for a review-only pull request with the rule; `False` with the rule
     unset; `False` when `reviewDecision` is `""`, `"CHANGES_REQUESTED"` or `"APPROVED"`; `False` when
     `mergeStateStatus` is `"CLEAN"`; `False` when `statusCheckRollup` holds a check that still runs
     (`{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS"}`) or one that failed.
   - `decisions.reading(req, pr)` for a build request at `HEAD` on a review-only pull request: with the rule, the
     saved reading has `verdict == "green"`, `result == "passed"`, `state == "BLOCKED"` and `review is True`; with the
     rule unset, `verdict == "wait"` and `review is False` (today's behavior).
   - `decisions.unready(req)` after that reading: `None` with the rule; with the rule unset its `why` is
     "GitHub blocks the merge: a required check or review is missing" (today's text).
   - In `engine/tests/test_release.py`, with that file's own fixtures for its `merge_rule` tests (not `World`):
     `release.merge_rule` in a repository with `merge_rule` `by-itself` and `review_rule` `on-tap`, on a pull request
     with `reviewDecision == "REVIEW_REQUIRED"`, returns
     `("ask", "this repository requires a review, so it waits for your tap")`. With `review_rule` unset the same pull
     request gives what it gives today (`"wait"` for `BLOCKED`): the rule changes nothing in a repository that did
     not set it.
3. `engine/muster/decisions.py`: `CHECK_FIELDS = "mergeStateStatus,statusCheckRollup,reviewDecision"`.
   `engine/muster/assistant_tools.py:177`: remove the literal `reviewDecision,` from the field list (it now comes with
   `CHECK_FIELDS`; a field must not be named twice).
4. `engine/muster/release.py`, after `checks`:
   ```python
   def review_only(repo, pr):
       """True when a missing review is all GitHub names against the merge and the repo's review_rule lets a human's
       Merge tap approve first (config.review_on_tap): REVIEW_REQUIRED, BLOCKED, and no check failed or still runs.
       GitHub can block for a reason this read does not show (a required check that never started), so the tap reads
       the state again after it approved (decisions._merge_locked)."""
       waiting, failed = rollup(pr)
       return (config.review_on_tap(repo) and pr.get("reviewDecision") == "REVIEW_REQUIRED"
               and pr.get("mergeStateStatus") == "BLOCKED" and not waiting and not failed)
   ```
   In `merge_rule`, the read at about line 139 becomes
   `decisions.view(pr_url, "mergeStateStatus,statusCheckRollup,reviewDecision", decisions.human_gh_env())`, and directly
   after the `by == "orchestrator" and not pr.get("statusCheckRollup")` check add:
   ```python
   if config.review_on_tap(repo) and pr.get("reviewDecision") == "REVIEW_REQUIRED":  # only a person's tap approves
       return "ask", "this repository requires a review, so it waits for your tap"
   ```
5. `decisions.reading`: after `verdict, why = release.checks(pr)`, compute
   `review = release.review_only(repo, pr)` where `repo` is `run_of(req["run_card"])["repo"]`, and `False` when the
   run cannot be read (`OSError`, `ValueError`, `KeyError`). When `review` is true, `verdict` is `"green"` (so `result`
   is `"passed"`). Save `"review": review` in the reading beside `"state"`.
6. `decisions.unready`: the branch `if state == "BLOCKED":` becomes `if state == "BLOCKED" and not got.get("review"):`.
   Change nothing else there: a review-only reading has `verdict == "green"`, so the later branches pass it.
   Do not change `checks_for_report`: a report still says a `BLOCKED` pull request is not mergeable.
7. Run the Verify command; it passes. Then run `bash scripts/test-engine.sh` once and fix any other fake that lacks
   `reviewDecision`.

A review-only reading needs every check passed, so one failed or running check that GitHub does not require also
keeps the button off until it is green or a person approves by hand. That is the design's choice: do not widen it.

**Verify:** `bash scripts/test-engine.sh tests/test_review_rule.py tests/test_merge_unknown.py tests/test_config.py tests/test_release.py`

## Task 3
**The tap: approve, read again, merge**

**Exists because:** this is the feature; without it the human approves by hand as the other login before every merge.

**Model:** opus

**Files:** `engine/muster/decisions.py`, `engine/tests/test_decisions.py` (the `World` fake only),
`engine/tests/test_review_rule.py`. Takes `release.review_only` and `CHECK_FIELDS` from Task 2.

The approval is the one act here that a later reader cannot undo, so every guard below is required. An approval
must never be given: without a person's own tap; by an agent that answers a request; for a pull request with
auto-merge on; in a repository where an approval outlives a push; or twice in one tap.

**Steps, test first:**

1. `World` in `engine/tests/test_decisions.py`:
   - add to `self.pr`: `"author": {"login": "jasonrr"}` (`conftest.py` sets `approver_login="jasonrr"`);
   - add attributes `self.review_error = None`, `self.review_effect = {"reviewDecision": "APPROVED", "mergeStateStatus": "CLEAN"}`
     and `self.rules = [{"type": "pull_request", "parameters": {"dismiss_stale_reviews_on_push": True}}]`;
   - in `World.run`, before the branch for any other `gh api` call: for `argv[:2] == ["gh", "api"]` with `argv[2]`
     ending `/reviews`, raise `core.CommandError(self.review_error)` when it is set, else
     `self.pr.update(self.review_effect)` and return `"{}"`; for `argv[2]` containing `/rules/branches/`, return
     `json.dumps(self.rules)`;
   - add `def review_calls(self): return [(a, e) for a, e in self.calls if a[:2] == ["gh", "api"] and a[2].endswith("/reviews")]`.
2. In `engine/tests/test_review_rule.py` add these tap tests (`rid = build(world, {"action": "merge"})`, then
   `decisions.execute(rid)`) and see them fail. "Review-only" and the rule are as in Task 2. Where a test names a
   run kind, set it the way `test_decisions.py` already does for its Full access cases (find with
   `rg -n "full-access" engine/tests/test_decisions.py`); run the first test for both kinds.
   - Human wrote it: one review call; its argv contains `"event=APPROVE"`, `f"commit_id={HEAD}"` and the path
     `repos/<repo>/pulls/<number>/reviews`; its env has `GH_CONFIG_DIR == str(core.gh_config_dir())` and empty
     `GH_TOKEN` and `GITHUB_TOKEN`; then exactly one merge call whose env has no `GH_CONFIG_DIR`; the review call is
     before the merge call in `world.calls`; `state(rid)[0] == "done"` and `"Merged" in state(rid)[1]`.
   - Bot wrote it (`world.pr["author"] = {"login": "candor-bot"}`): the review call's env has none of
     `GH_CONFIG_DIR`, `GH_TOKEN`, `GITHUB_TOKEN`; it merges.
   - The author's login differs only in case (`"JasonRR"`): the bot's env approves.
   - Rule unset: no review call, no merge call, the outcome contains `"BLOCKED"`.
   - Rule set, `BLOCKED`, `reviewDecision == ""`: no review call, no merge call.
   - Answer by the rule (`build(world, {"action": "merge", "by": "rule"})`, with `release.merge_rule` patched as
     `test_moves_pipeline.py:124` does), and the same for `"by": "orchestrator"`: no review call, no merge call.
   - An agent answers (`monkeypatch.setattr(core, "agent_calling", lambda: True)`): no review call, no merge call.
   - Auto-merge is on (`world.pr["autoMergeRequest"] = {"enabledAt": "2026-12-31T00:00:00Z"}`): no review call.
   - A check failed, and separately a check still runs, for a run of each kind (the rollup entries of Task 2):
     no review call.
   - GitHub keeps stale approvals (`world.rules = [{"type": "pull_request", "parameters": {"dismiss_stale_reviews_on_push": False}}]`,
     and separately `world.rules = []`): no review call, no merge call, the outcome contains `"dismiss stale"`.
   - Still blocked after the review (`world.review_effect = {"reviewDecision": "APPROVED"}`): exactly one review
     call, no merge call, the request is not `done`, the outcome contains `"still BLOCKED"`.
   - The review call fails (`world.review_error = "gh api: exit 1\nHTTP 422: Can not approve your own pull request"`):
     no merge call, the outcome contains `"Can not approve"`.
   - GitHub still works the state out (`world.review_effect = {"reviewDecision": "APPROVED", "mergeStateStatus": "UNKNOWN"}`):
     one review call, no merge call, and the same request is open again for another tap, as
     `test_merge_unknown.py` asserts for a state that stays unknown. Then set `mergeStateStatus = "CLEAN"`, tap again:
     it merges, and `len(world.review_calls()) == 1`.
   - GitHub merged it during the read-back (`world.review_effect = {"reviewDecision": "APPROVED", "state": "MERGED", "mergeCommit": {"oid": "c" * 40}, "mergeStateStatus": "UNKNOWN"}`):
     the request ends `done` with `"Merged"` in its outcome.
   - Full access run, and the review starts a check (`world.review_effect` sets `mergeStateStatus` `"UNSTABLE"` and a
     `statusCheckRollup` with one `IN_PROGRESS` CheckRun): one review call, no merge call.
   - Stop is asked during the read-back: make the fake's review branch flip a flag, and patch `stopping.check` so it
     raises, after that flag is set, the same exception the existing tests of a stopped run use (find them with
     `rg -n "stopping" engine/tests/test_decisions.py`): no merge call.
3. `engine/muster/decisions.py`, beside `human_gh_env` (reach `config` and `json` as the module already does):
   ```python
   def review_env(pr):
       """The gh environment that approves on a Merge tap: the human's own login, unless the human wrote the pull
       request (author is approver_login, whatever the case); then the bot's (publish.bot_env)."""
       if str((pr.get("author") or {}).get("login", "")).lower() == config.settings["approver_login"].lower():
           from . import publish  # lazy, as the other imports of publish in this module

           return publish.bot_env()
       return human_gh_env()


   def stale_dismissed(repo, base, env):
       """True when a ruleset on the base branch dismisses approving reviews on a push. Without it an approval given
       for one commit lets later commits merge with no tap, so approve() is never called. Classic branch protection
       is not read: it answers False. Raises core.CommandError, ValueError."""
       rules = json.loads(core.run(["gh", "api", f"repos/{repo}/rules/branches/{base}"], env=env))
       return any(r.get("type") == "pull_request"
                  and (r.get("parameters") or {}).get("dismiss_stale_reviews_on_push") is True for r in rules)


   def approve(repo, url, head, pr):
       """One approving review of the pull request, pinned to head, from review_env's login. Raises core.CommandError."""
       who = config.settings["approver_login"]
       core.run(["gh", "api", f"repos/{repo}/pulls/{pr_number(url)}/reviews", "-f", "event=APPROVE",
                 "-f", f"commit_id={head}", "-f", f"body=Approved on {who}'s Merge tap in forge, at {head[:12]}."],
                env=review_env(pr))
   ```
4. In `_merge_locked`:
   - `fields` always holds `statusCheckRollup` (today only for a Full access run), and gains
     `reviewDecision,author`. Without the rollup `review_only` would see no failed check on a run of the other kind.
   - Directly before the gate `if not why and pr.get("mergeStateStatus") not in MERGEABLE:` add
     ```python
     review = (not why and not by_rule and not core.agent_calling() and not pr.get("autoMergeRequest")
               and release.review_only(run["repo"], pr))
     ```
     and make the gate `if not why and not review and pr.get("mergeStateStatus") not in MERGEABLE:`.
   - Move the Full access checks that follow (the agent-at-work test, `reading` and its verdict, the presence test:
     today's lines from `if own:` to the `presence_refusal` stop) into one local function that returns the reason to
     stop or `None`, and call it where those lines are now, with the same `stop(..., refused=True)`. Behavior
     must not change; it exists so the same checks can run a second time.
   - After `stopping.check(req["run_card"])` and before the `try:` that runs `gh pr merge`, when `review` is true:
     1. `stale_dismissed(run["repo"], pr["baseRefName"], env)`: when false,
        `stop(f"review_rule needs GitHub to dismiss stale approvals on a push to {pr['baseRefName']}: turn that on in its ruleset", refused=True)`
        and return. A failed read stops with its last line.
     2. `approve(run["repo"], req["pr"], head, pr)`. A `core.CommandError`, `OSError` or `ValueError` stops with the
        error's last non-empty line, `refused=True`, and returns.
     3. Read the pull request again with `view(req["pr"], fields, env)`, up to `READBACK_TRIES` times with
        `READBACK_WAIT` between reads (a failed read counts as a try), until `state` is `"MERGED"` or
        `mergeStateStatus` is in `MERGEABLE`.
     4. `state == "MERGED"`: change nothing more and go on to the existing merge call; its existing handling of a
        pull request that is already merged records the merge (see `test_github_walk.py`, "already merged").
     5. Still `UNKNOWN`: `retap(req)` and return (the next tap finds `APPROVED` and approves nothing).
        Any other state not in `MERGEABLE`:
        `stop(f"it was approved, and the merge state is still {state}", refused=True)` and return.
     6. On a mergeable read: `refusal(run, req["pr"], pr, head)` again, then `stopping.check(req["run_card"])` again,
        then for a Full access run the local function of the checks again, with the fresh `pr`. Stop on any reason.
   - Never approve twice in one tap, never try the other login, never dismiss a review.
5. Run the Verify command, then `bash scripts/test-engine.sh` and `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_review_rule.py tests/test_merge_unknown.py tests/test_decisions.py`

## Task 4
**Home Settings keeps the new rule**

**Exists because:** Home's Settings screens name the rule keys in their own lists; a key missing there cannot be
set from Home, and a save from Home must not lose it.

**Model:** sonnet

**Files:** `home/settings.js`, `home/app/settings.js`, `home/settings.test.js`, `home/AGENTS.md`. Takes the key name
`review_rule` and its values `never`, `on-tap` from Task 1.

**Steps, test first:**

1. Read `home/AGENTS.md`. Run `rg -n rollback_rule home -g '!node_modules'`: every hit is a place `review_rule` goes,
   following `rollback_rule`'s pattern at that place.
2. `home/settings.test.js`: add `"review_rule"` to the key list of the loop at about line 197, and add
   `{ review_rule: "always" }` to the refused values at about line 220. Run `node --test home/settings.test.js` and
   see it fail.
3. `home/settings.js` and `home/app/settings.js`: add `"review_rule"` to each `policy` array, after `merge_paths`.
   In `home/settings.js` add the label `review_rule: "Approve on the Merge tap"` beside the other labels (line 13).
   In `home/app/settings.js`, beside the `merge_rule` field (find how `rollback_rule` is drawn at about line 244 and
   how its allowed values are listed), draw the field with the label "Approve on the Merge tap". The other rule
   fields send a blank value for the default and show it as "Ask me"; this rule's default is Never, so its blank
   option must read "Never" (change the display helper near line 252 for this key only) and its one other value is
   `on-tap`, shown as "On my Merge tap". Add the hint: "For a repository that requires a review. Your Merge tap approves with the
   login that did not write the pull request, then merges. Needs a bot login."
4. `home/AGENTS.md` line 48: add `review_rule` to the list of keys the release save sends.
5. Run the Verify command; it passes.

**Verify:** `node --test home/settings.test.js home/settings-page.test.js home/app.test.js`

## Not in this plan

Turning the rule on for `Radical-Candor-LLC/radicalcandorai` in `~/.muster/config.toml`, and the try on one real pull
request there (design, open question 1): the human does both after this is released.

# The engine watches GitHub: plan

Goal: a queued merge stays `merging` and outside() follows it to merged, recommended or finished (#383); a Full access run reads its pull request through `pulls.of_branch` and sees a new one after a merge (#458).

**Design:** `docs/decisions/2026-12-11-engine-watches-github.md`

Branch: `feat/engine-watches-github`

Whole-feature verify: `bash scripts/test-engine.sh` (from the repository root; never pytest from the root). Lint: `cd engine && uv run ruff check muster tests`.

Followed: `states.outside()` and its merge move (`engine/muster/states.py` ~line 821), `MOVES` rows `merging > merged / recommended / finished` (~line 129-134), `limit()` (~line 274), `decisions._merge` (~line 1340-1378) and its recover path (~line 1671-1685), `track.read_pr` (`engine/muster/track.py` ~line 416), `pulls.of_branch` and `pulls.FIELDS` (`engine/muster/pulls.py`), the walk `engine/tests/test_github_walk.py`. Rules: `engine/AGENTS.md`. Every MOVES row has a walk in `tests/test_state_walk.py`; this plan adds no row.

## Task 1

**A queued merge stays merging, and outside() follows it (#383)**

**Exists because:** after a queued merge no STATES row fits (`merging` asks for `build: executing`) and nothing reads the pull request again, so a dropped queue reaches nobody.

**Model:** sonnet

**Files:** `engine/muster/states.py`, `engine/muster/pulls.py`, `engine/muster/decisions.py` (comments only), `engine/tests/test_github_walk.py`, and any test that pins the `merging` row or `pulls.FIELDS` (find with grep; update it).

**Steps, test first:**

1. In `test_github_walk.py`: remove the xfail reason from the probe `("recommended", queued_then_checks_fail, "recommended", {"human"})`. Add two events beside `queued_then_checks_fail`, built the same way (the fake gh's `merge` sets `autoMergeRequest`, then `tap(p, "merge")`): `queued_then_merged` (then `hand_merge(gh)` with `autoMergeRequest=None`) and `queued_then_closed` (then `state="CLOSED", closedAt=later(), autoMergeRequest=None`). Probes: `probe("recommended", queued_then_merged, "merged", {"human", "cleanup"})` (read what a merged run's actor is in the existing `merged_by_hand` probes and use the same set) and `probe("recommended", queued_then_closed, "finished", NOBODY)` (read the finished row: if a finished run after a close is acted on by the coordinator, use the set the existing "finished" probes use). Update the docstring table: the #383 row holds; two new rows. Run the walk: these fail before the change.
2. `pulls.FIELDS`: add `autoMergeRequest`. Check `tests/test_release.FakeGh` returns it (add the key to its pull request records if it filters fields).
3. `STATES`, the `merging` row: both fact sets take `"build": ("executing", "queued")` (exactly; approved by the human 2026-12-11).
4. `limit()`: `if state["name"] == "merging" and facts["build"] == "queued": return 7200  # GitHub's checks run before a queued merge: twice release.WAIT_MAX` (approved). Update its docstring count ("Four states" → the right number).
5. `outside()`: also read a run stored `merging` whose read fact `build` is `"queued"` (read it with `facts(read(card, cards))` as `settle()`/`check()` do; never during a Merge tap, when `build` is `executing`). The `url` is the same as for ASKS (`release.pr_of(card, run)`). Skip the ten-minute cadence rule for it, as for recommended (one read a flush). Under the lock, after the re-check:
   - `MERGED`: the same move as today (`move(card, "merged", {...}, ["note_merged"])`).
   - `OPEN` and no `autoMergeRequest`: `move(card, "recommended", ...)` with the args and effects the refused Merge uses to go `merging > recommended` with a new open build request (read `decisions.stop(..., refused=True)` and the effects in `engine/muster/effects.py` it names; reuse them, do not write new ones). If the refused path makes the new request outside `move()`, call that same function here.
   - `CLOSED`: `move(card, "finished", ...)` with the effects the `merging > finished` row's refused-Merge path uses (same search).
   - `OPEN` with `autoMergeRequest`: nothing.
   Keep today's behaviour for ASKS states unchanged.
6. `decisions.py`: remove the two comments `# run state: none fits "queued" ...; nothing watches the pull request after this, issue #383`. If `tests/test_states.py` `DIFFERENCES` lists 383, remove that entry.
7. Run `tests/test_state_walk.py`, `tests/test_states.py`, `tests/test_outside.py`, `tests/test_github_walk.py`, `tests/test_decisions.py`, `tests/test_merge_unknown.py`, `tests/test_contract.py`.

**Verify:** `bash scripts/test-engine.sh tests/test_github_walk.py tests/test_state_walk.py tests/test_states.py tests/test_outside.py tests/test_decisions.py tests/test_merge_unknown.py tests/test_contract.py`

## Task 2

**A Full access run reads its pull request through pulls.of_branch, also after a merge (#458)**

**Exists because:** `track.read_pr` has its own `gh pr list` and returns a merged reading for ever, so a new pull request on the same branch is never seen.

**Model:** sonnet

**Files:** `engine/muster/track.py`, `engine/muster/pulls.py`, the track tests (`grep -ln read_pr engine/tests`).

**Steps, test first:**

1. In the track test file that covers `read_pr`: a test where the saved reading is merged (pr.json `{"state": "merged", ...}`, older than `decisions.CHECKS_OLD`), and GitHub (`pulls.of_branch` patched, or the fake gh those tests use) now has a newer OPEN pull request from the same branch and base: `read_pr` returns the new one (state `ready` or `draft`, its number). And a test that a merged reading younger than `CHECKS_OLD` is not read again (no call).
2. `pulls.FIELDS`: add `body` and `headRefName`.
3. `track.read_pr`: drop the `if saved.get("state") == "merged": return saved, 0` line, so a merged reading follows the same `fresh` clock. Replace the `core.run(["gh", "pr", "list", ...])` call with `pulls.of_branch(run["repo"], run["branch"])`, keeping its `timeout` only if `of_branch` can take one (if not, add a `timeout=None` parameter to `of_branch` passed to `core.run`). Keep the filter (same head and base, not cross-repository, not closed before `made`) and the pick. `READ_PR` goes if nothing else uses it.
4. Check `track.records()` / the sweep calls `read_pr` only for a run that is not retired (read it): a retired run must not be read again.

**Verify:** `bash scripts/test-engine.sh tests/test_track.py tests/test_github_walk.py` (use the real file names grep finds for the track tests; keep test_github_walk.py)

# Plan: the release of a change that a Full access run merged is followed

**Goal:** A merged pull request of a Full access run gets a Release request, is followed through the deploy, and its row says when the change is live.

**Design:** `docs/decisions/2026-12-14-full-access-release.md`

**Branch:** `feat/full-access-release`. From issue #453.

**Whole-feature verify:** `bash scripts/test-engine.sh && (cd engine && .venv/bin/python -m ruff check muster tests) && node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

**Read and followed:** `engine/AGENTS.md`; `docs/decisions/2026-12-09-full-access-engine-record.md` (the state is worked out from files, never stored); `2026-12-08-run-state-five.md`; `2026-12-13-facts-in-fields.md`; `docs/learnings.md` (a table of rows ships with a walk through real code; a module-level `SEEN` is skipped under pytest-xdist; run the whole suite after a row is added). Patterns: the enroll loop of `release.discover`, the hold in `cleanup.py` (`release.owns(...) or release.awaited(...)`), `progress.who_acts` and `states.STATES` for who acts, `track.reread` in `decisions._merge`, the stubs of `release_world` in `engine/tests/test_status.py`.

**What the plan settles that the design left open:**

- `track.ROWS` gets six new pairs, not five. `("not-live", None)` is new: after the human answered Leave it, nobody acts, so the row goes to Done, as the design's point 3 says.
- One worktree can merge a second pull request (#458). The release record keeps one change for a run. So the second one is taken in when the first one's release is settled. Until then the run stays, also when its worktree is gone, and once the work is over its row shows the first one's release. A first change that is held waits for the human's answer, with no time limit.
- A merged run that is not retired when this ships is taken in too, if it merged after the release record began. One whose change went out with `scripts/publish.sh` before can ask once for a release that is already out: Don't release closes it. On 2026-12-14 this machine has no such run for this repository.
- A pull request that GitHub never lets muster read keeps its row, as it does for a Sandboxed run. `muster archive <run>` ends it.
- The extra GitHub read for a lost worktree is made only in a repository that names a deploy branch and releases. When that read fails, the run stays and the next sweep reads again.
- An open Release request does not stop a Reply to an agent that goes on in the same worktree.
- `updated_at` counts the time the change went live, so Home's Done row does not drop out early.

## Task 1
**The release pass takes in a Full access run whose pull request merged**

- **Exists because:** `release.discover` skips every run with no stored state, so a Full access merge never gets a Release request.
- **Model:** haiku
- **Files:** `engine/muster/release.py`, `engine/tests/test_release.py`
- **Interfaces:** takes `track.is_ours(run)` and `track.pr_of(card)` (both exist; `pr_of` gives `{"state", "number", "url", "at", …}` from `runs/<card>/pr.json`, or `{"state": "none"}` with no such file). Gives `release.awaited(run_card, repo, number=None)`: with a `number`, true until that pull request of the run is a change of the record. Task 2 calls it.

Each diff is complete and was tested on commit `7cff1423`. Copy it exactly (a line that holds one space is a context line) to a file outside the repository and run `git apply <file>` from the worktree root, or make the same edits by hand. If a hunk does not apply because `main` moved, make the same change at the new place and say so in your report. If a test still fails after both steps, report it and change nothing else.

**Step 1.** Apply the tests. Run the Verify command: the new tests fail.

```diff
diff --git a/engine/tests/test_release.py b/engine/tests/test_release.py
index ff172f89..184b4fcd 100644
--- a/engine/tests/test_release.py
+++ b/engine/tests/test_release.py
@@ -20,7 +20,9 @@ import muster.progress as progress
 import muster.pulls as pulls
 import muster.release as release
 import muster.runs as runs
+import muster.states as states
 import muster.status as status
+import muster.track as track
 from tests import steps, stored
 
 URL = "https://github.com/o/r/pull/7"
@@ -454,6 +456,58 @@ def test_discover_enrolls_a_finished_run_and_not_a_working_one(shipped):
     assert set(changes()) == {7}
 
 
+def full_access(gh, card, number, state="merged", **fields):
+    """A Full access run whose own reading of pull request `number` is `state`. It has no stored state."""
+    rec = {"card": card, "repo": "o/r", "title": "feat/" + card, "branch": "feat/" + card, "base": "main", "kind": track.KIND,
+           "worktree": "/w", "launch": {"base": "main", "branch": "feat/" + card}, **fields}
+    core.save_json(runs.run_dir(card) / "run.json", rec)
+    core.save_json(runs.run_dir(card) / "pr.json", {"at": 1, "state": state, "number": number,
+                                                    "url": f"https://github.com/o/r/pull/{number}"})
+    gh.registered[1].append((card, rec, None))
+
+
+def test_discover_enrolls_a_full_access_run_whose_pull_request_merged(shipped):
+    full_access(shipped, "t_1", 7)
+    full_access(shipped, "t_2", 8, state="ready")
+    full_access(shipped, "t_3", 9, retired={"reason": "worktree gone"})
+    for n in (7, 8, 9):
+        shipped.merge(n, f"Change {n}")
+    release.releases()
+    assert set(changes()) == {7} and changes()[7]["state"] == "asked"
+    assert [r["run_card"] for r in opened()] == ["t_1"]
+
+
+def test_a_full_access_run_s_pull_request_merged_before_the_record_began_is_closed(shipped):
+    full_access(shipped, "t_1", 7)
+    shipped.merge(7, "Export CSV")
+    shipped.prs["https://github.com/o/r/pull/7"]["mergedAt"] = "2020-01-01T00:00:00Z"
+    release.releases()
+    assert changes()[7]["state"] == "closed" and opened() == [] and not release.awaited("t_1", "o/r", 7)
+
+
+@pytest.mark.parametrize("state", sorted(states.CHANGE))
+def test_the_release_pass_writes_nothing_into_a_run_with_no_stored_state(shipped, state):
+    full_access(shipped, "t_1", 7)
+    path = runs.run_dir("t_1") / "run.json"
+    before = path.read_bytes()
+    release.follow_states({"repo": "o/r", "changes": [{"card": "t_1", "state": state}]})
+    assert path.read_bytes() == before and sorted(p.name for p in path.parent.iterdir()) == ["pr.json", "run.json"]
+
+
+@pytest.mark.parametrize("state, taken", [("asked", False), ("held", False), ("live", True), ("unreleased", True)])
+def test_a_second_pull_request_of_a_full_access_run_waits_until_the_first_is_settled(shipped, state, taken):
+    full_access(shipped, "t_1", 9)
+    rec = release.load("o/r")
+    rec.update(base="main", since="2020-01-01T00:00:00Z", branch="production",
+               changes=[{"card": "t_1", "number": 7, "sha": "c7", "state": state, "merged_at": "", "request": None,
+                         "decision": None}])
+    release.save(rec)
+    shipped.merge(9, "Import CSV")
+    assert release.awaited("t_1", "o/r", 9) and not release.awaited("t_1", "o/r", 7)
+    release.discover("o/r", rec)
+    assert [c["number"] for c in rec["changes"]] == ([9] if taken else [7])
+
+
 def test_discover_never_enrolls_a_stopped_run_with_no_block(shipped):
     finished(shipped, "t_1", 7)
     stored.put("t_1", "stopped")
```

**Step 2.** Apply the code. Run the Verify command: all tests pass.

```diff
diff --git a/engine/muster/release.py b/engine/muster/release.py
index 1fa3fe66..2fd3101f 100644
--- a/engine/muster/release.py
+++ b/engine/muster/release.py
@@ -22,6 +22,7 @@ from . import (
     runs,
     states,
     status,
+    track,
 )
 
 GREEN = ("SUCCESS", "NEUTRAL", "SKIPPED")  # a finished check that holds no merge
@@ -215,13 +216,14 @@ def owns(run_card):
                             and (change["deploy"] or {}).get("state") in (*FOLLOWED, "failed")))
 
 
-def awaited(run_card, repo):
+def awaited(run_card, repo, number=None):
     """True for a run in a repo that names a deploy branch and asks about releases while the pass has not enrolled it:
-    cleanup asks this of a merged run, whose release is not settled until the pass makes it a change."""
+    cleanup asks this of a merged run, whose release is not settled until the pass makes it a change. `number`: that
+    pull request of the run, for a Full access run, which can merge more than one from its worktree."""
     for slug, rec in every():
         if slug.lower() == repo.lower():
             return (config.repo_value("release_rule", slug) != "never"
-                    and all(c["card"] != run_card for c in rec["changes"]))
+                    and all(c["card"] != run_card or number not in (None, c["number"]) for c in rec["changes"]))
     return False
 
 
@@ -277,21 +279,38 @@ def by_branch(repo, branch):
     return max(found, key=lambda pr: pr["number"]) if found else None
 
 
+def merged_own(card, run, rec):
+    """The address of the merged pull request a Full access run waits to be enrolled for, or None. Its own reading of it
+    (track.read_pr) decides, whoever merged it. A run has one change at a time: a second pull request from the same
+    worktree waits until the first one's release is settled, and then takes its place (discover)."""
+    pr, old = track.pr_of(card), next((c for c in rec["changes"] if c["card"] == card), None)
+    if run.get("retired") or pr.get("state") != "merged":
+        return None
+    if old and (old["number"] == pr.get("number") or old["state"] == "held" or owns(card)):
+        return None
+    return pr.get("url")
+
+
 def discover(repo, rec):
     """Enroll each finished run of this repo whose pull request has settled: merged into the base since the record
     began (`merged`), or anything else (`closed`), a run with no pull request too. One still open is read again next
     pass. Every run that has ended is enrolled in the end, so release.awaited never holds cleanup for good. A
     stopped run, or one finished with skipped work, is never enrolled, merged by hand or not: its change goes out with
-    the next release (#395). One muster's Merge tap merged is (tapped), blocked or not (#378)."""
+    the next release (#395). One muster's Merge tap merged is (tapped), blocked or not (#378). A Full access run has no
+    standing: its merged pull request enrolls it (merged_own)."""
     known = {c["card"] for c in rec["changes"]}
     for card, run, _ in status.records():
-        if run["repo"].lower() != repo.lower() or card in known:
-            continue
-        standing = states.standing(card)  # None: a Full access run, never enrolled
-        if not (standing == "ended" or standing == "blocked" and tapped(card)):
+        if run["repo"].lower() != repo.lower():
             continue
+        own = merged_own(card, run, rec) if track.is_ours(run) else None
+        if not own:
+            if track.is_ours(run) or card in known:
+                continue
+            standing = states.standing(card)
+            if not (standing == "ended" or standing == "blocked" and tapped(card)):
+                continue
         try:  # one pull request that cannot be read must not stop the rest of the pass: it is read again next pass
-            url = pr_of(card, run)
+            url = own or pr_of(card, run)
             # ponytail: one gh call a pass per finished run still in review, in a repo that names a deploy branch
             pr = decisions.view(url, FIELDS) if url else by_branch(repo, run["launch"].get("branch"))
         except Exception as caught:  # noqa: BLE001 - a lost pull request or an unreadable pipeline state
@@ -302,6 +321,10 @@ def discover(repo, rec):
             continue
         merged = (pr["state"] == "MERGED" and pr.get("baseRefName") == rec["base"] and (pr.get("mergeCommit") or {})
                   .get("oid") and (pr.get("mergedAt") or "") >= rec["since"])
+        if card in known:  # a Full access run's next pull request: its settled change goes, from the last deploy too
+            rec["changes"] = [c for c in rec["changes"] if c["card"] != card]
+            if rec["deploy"]:
+                rec["deploy"]["cards"] = [c for c in rec["deploy"]["cards"] if c != card]
         rec["changes"].append({"card": card, "number": pr["number"], "pr": pr["url"],
                                "sha": (pr.get("mergeCommit") or {}).get("oid"), "title": pr["title"],
                                "run_branch": run["launch"].get("branch"), "merged_at": pr.get("mergedAt"),
```

**Verify:** `bash scripts/test-engine.sh tests/test_release.py tests/test_release_tip.py tests/test_move.py`

## Task 2
**A run whose worktree is gone stays until its release is settled, and the Merge tap is read at once**

- **Exists because:** `track.sweep` ends a run when its worktree is gone, so a worktree removed directly after the merge loses the merge and its release.
- **Model:** haiku
- **Files:** `engine/muster/track.py`, `engine/muster/decisions.py`, `engine/tests/test_track_sweep.py`, `engine/tests/test_track_merge.py`
- **Interfaces:** takes `release.awaited(run_card, repo, number=None)` (with a `number`: true until that pull request of the run is a change of the release record, in a repository that names a deploy branch and whose `release_rule` is not `never`) and `release.owns(run_card)` (true while the change is on its way, or is not live and unanswered). Also takes `track.reread(card)`, which exists: it marks the saved reading old (`at` 0), so the next sweep reads GitHub again. Gives `track.unsettled(card, run, now)`, used by `track.sweep` only.

Each diff is complete and was tested on commit `7cff1423`. Copy it exactly (a line that holds one space is a context line) to a file outside the repository and run `git apply <file>` from the worktree root, or make the same edits by hand. If a hunk does not apply because `main` moved, make the same change at the new place and say so in your report. If a test still fails after both steps, report it and change nothing else.

**Step 1.** Apply the tests. Run the Verify command: the new tests fail.

```diff
diff --git a/engine/tests/test_track_merge.py b/engine/tests/test_track_merge.py
index 3c7f4eb1..e0a31685 100644
--- a/engine/tests/test_track_merge.py
+++ b/engine/tests/test_track_merge.py
@@ -202,7 +202,7 @@ def tap(capsys, req):
     return code, decisions.load(req["id"])
 
 
-def test_the_tap_merges_and_no_release_follows(gh, capsys, monkeypatch):
+def test_the_tap_merges_and_the_next_sweep_reads_the_merge(gh, capsys, monkeypatch):
     def no_activate(*a, **k):
         raise AssertionError("activate")
 
@@ -214,10 +214,10 @@ def test_the_tap_merges_and_no_release_follows(gh, capsys, monkeypatch):
             "release"} <= set(listed)
     code, done = tap(capsys, req)
     assert code == 0 and done["status"] == "done" and done["outcome"] == "Merged PR #3"
-    assert decisions.result_of(done) == "merged"  # saved for #453; nothing reads it for a Full access run yet
+    assert decisions.result_of(done) == "merged"
     assert gh.merges == [["gh", "pr", "merge", URL, "--squash", "--match-head-commit", "h1"]]
-    assert track.read_pr(runs.load(CARD), NOW, force=True)[0]["state"] == "merged"
-    assert [r for r in decisions.read_all(False) + decisions.read_all(True) if r["kind"] == "release"] == []
+    sweep(NOW + 1)  # the reading of NOW is young, but the tap marked it old: the release pass after this sweep sees the merge
+    assert track.pr_of(CARD)["state"] == "merged"
 
 
 @pytest.mark.parametrize("rollup, words", [
diff --git a/engine/tests/test_track_sweep.py b/engine/tests/test_track_sweep.py
index 1d28f9a0..135ce53b 100644
--- a/engine/tests/test_track_sweep.py
+++ b/engine/tests/test_track_sweep.py
@@ -3,7 +3,7 @@ import json
 
 import pytest
 
-from muster import adhoc, carries, cleanup, config, core, decisions, multiplexers, runs, status, track
+from muster import adhoc, carries, cleanup, config, core, decisions, multiplexers, release, runs, status, track
 from tests import stored
 
 NOW = 1_000_000.0
@@ -203,6 +203,46 @@ def test_a_run_whose_worktree_is_gone_is_archived(home, monkeypatch):
     assert status.snapshot(NOW)["runs"] == []
 
 
+@pytest.fixture
+def deploys(home, monkeypatch):
+    """A run whose worktree is gone and whose draft was read a moment ago, in a repository that deploys from production."""
+    config.settings.update(repos=["o/r=/c@main"], deploy_branch=["o/r=production"])
+    make(CARD, home / "nowhere")
+    monkeypatch.setattr(core, "run", Gh([pull(3, isDraft=True)]))
+    track.read_pr(runs.load(CARD), NOW - 1)
+
+
+def ended(now=NOW):
+    track.sweep(now)
+    return bool((runs.load(CARD).get("retired") or {}).get("archived"))
+
+
+def test_a_merge_directly_before_the_worktree_went_is_read_and_keeps_the_run(deploys, monkeypatch):
+    gh = Gh([pull(3, "MERGED")])
+    monkeypatch.setattr(core, "run", gh)
+    assert not ended() and saved_pr()["state"] == "merged" and gh.calls == 1
+    assert not ended(NOW + 60) and gh.calls == 1  # merged is final: it waits for the release pass, and asks GitHub nothing
+    rec = release.load("o/r")
+    rec["changes"] = [{"card": CARD, "number": 3, "sha": "c3", "state": "unreleased"}]
+    core.save_json(release.path("o/r"), rec)
+    assert ended(NOW + 120)
+
+
+def test_a_read_that_fails_keeps_the_run_until_one_works(deploys, monkeypatch):
+    monkeypatch.setattr(core, "run", Gh(fail=True))
+    assert not ended() and not ended(NOW + 60)
+    monkeypatch.setattr(core, "run", Gh([pull(3, isDraft=True)]))
+    assert ended(NOW + 120)  # it is a draft still: the run ends as before
+
+
+@pytest.mark.parametrize("settings", [{"deploy_branch": []}, {"release_rule": ["o/r=never"]}])
+def test_a_repository_that_never_releases_asks_github_nothing_more(deploys, monkeypatch, settings):
+    config.settings.update(settings)
+    gh = Gh(fail=True)
+    monkeypatch.setattr(core, "run", gh)
+    assert ended() and gh.calls == 0
+
+
 def test_a_failed_end_is_tried_again(home, monkeypatch):
     card = card_on_board()
     make(card, home / "nowhere")
```

**Step 2.** Apply the code. Run the Verify command: all tests pass.

```diff
diff --git a/engine/muster/decisions.py b/engine/muster/decisions.py
index c0cbd525..9d659304 100644
--- a/engine/muster/decisions.py
+++ b/engine/muster/decisions.py
@@ -1419,6 +1419,9 @@ def _merge(req, boot):
             head = state.get("headRefOid")
             if own:
                 transition(rid, ("executing",), "done", **ended_as("merged", f"Merged {progress.pr_name(req['pr'])}"))
+                from . import track  # lazy: track imports decisions lazily too
+
+                track.reread(req["run_card"])  # the next sweep reads the merge, and its release is followed at once
                 return
             settled(req, ("executing",), "done", ended_as("merged", merged(req, *activate(req, head, run["repo"]), head)),
                     "merged", merging(req["run_card"]))
diff --git a/engine/muster/track.py b/engine/muster/track.py
index 6c64df41..8aec3624 100644
--- a/engine/muster/track.py
+++ b/engine/muster/track.py
@@ -561,9 +561,24 @@ def carry(card, run):
         runs.patch(card, carried=True)
 
 
+def unsettled(card, run, now):
+    """Whether a run whose worktree is gone stays: the release of a pull request it merged is not settled (release.owns),
+    or the last one is merged and not taken in yet (release.awaited). In a repository that releases, a pull request not
+    read as merged is read once more first: the worktree can go directly after the merge. While that read fails the run
+    stays, and the next sweep reads again."""
+    from . import release  # lazy: release imports status, which imports this module
+
+    pr = pr_of(card)
+    if pr.get("state") != "merged" and pr.get("at") != now and release.awaited(card, run["repo"], pr.get("number")):
+        pr, asked = read_pr(run, now, force=True)
+        if asked and pr.get("at") != now:
+            return True
+    return release.owns(card) or pr.get("state") == "merged" and release.awaited(card, run["repo"], pr.get("number"))
+
+
 def sweep(now=None):
     """For each live Full access run: read its pull request, ask whether a quiet agent is gone, and end the run
-    when its worktree is gone. One broken run never stops the next."""
+    when its worktree is gone and no release of it is on its way (unsettled). One broken run never stops the next."""
     now = time.time() if now is None else now
     for card, run in records():
         try:
@@ -575,7 +590,7 @@ def sweep(now=None):
                     runs.log(f"{card} session {path.name}: {error}")
             if answer(run, now)["state"] == "ready":
                 ask_merge(card, run, pr_of(card))
-            if worktree_gone(run):
+            if worktree_gone(run) and not unsettled(card, run, now):
                 with launcher.launch_lock(runs.run_dir(card)):
                     end(card, "worktree gone")
         except Exception as error:  # noqa: BLE001 - a hook-fed record can be anything
```

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_track_merge.py`

## Task 3
**The row says where the release is, and a walk drives every row through real code**

- **Exists because:** `track.answer` stops at `merged` and `status.ours` prints `"release": None`, so Home shows no Release request on the row and never says that the change is live.
- **Model:** haiku
- **Files:** `engine/muster/track.py`, `engine/muster/status.py`, `engine/tests/test_track_walk.py`, `engine/tests/test_track_rows.py`, `engine/tests/test_track_reply.py`, `engine/tests/test_status.py`, `engine/tests/contract/status/release.json`, `herdr/mods/forge/model.test.js`. No JavaScript outside the test changes.
- **Interfaces:** takes `release.of(card)`, `release.owns(card)`, `release.words(change)`, `release.public(card)`, `release.AS_STATE`, `states.CHANGE`, `states.STATES`, `states.why(state, actor)` and `progress.who_acts(got, waits, card)`, which all exist. The walk also needs what the two tasks before this one added: `release.discover` takes in a Full access run, and `track.sweep` keeps a run whose release is not settled. Gives `track.change_of(run, pr)` and `track.released(run, pr)`. `herdr/mods/forge/model.js` already draws these states for a run of any kind.

Each diff is complete and was tested on commit `7cff1423`. Copy it exactly (a line that holds one space is a context line) to a file outside the repository and run `git apply <file>` from the worktree root, or make the same edits by hand. If a hunk does not apply because `main` moved, make the same change at the new place and say so in your report. If a test still fails after both steps, report it and change nothing else.

**Step 1.** Apply the tests. Run the Verify command: the new tests fail.

```diff
diff --git a/engine/tests/contract/status/release.json b/engine/tests/contract/status/release.json
index 3a09bc82..765a1c76 100644
--- a/engine/tests/contract/status/release.json
+++ b/engine/tests/contract/status/release.json
@@ -106,6 +106,44 @@
       "reply": false,
       "problems": [],
       "worktree_own": false
+    },
+    {
+      "card": "t_rel4",
+      "repo": "jasonrr/forge",
+      "clone": "/Users/j/Code/forge",
+      "branch": "feat/full",
+      "base": "main",
+      "worktree": "/Users/j/Code/forge/.claude/worktrees/full",
+      "pane": null,
+      "multiplexer": null,
+      "agent": "claude",
+      "locked_in": false,
+      "role": null,
+      "state": "releasing",
+      "text": "🚀 PR #12 released to production · following the deploy",
+      "step": null,
+      "tasks": {
+        "done": 4,
+        "total": 4
+      },
+      "pr": "https://github.com/jasonrr/forge/pull/12",
+      "title": "Status JSON",
+      "updated_at": 1796039224,
+      "release": {
+        "branch": "production",
+        "sha": "c12",
+        "state": "deploying",
+        "deploy": "https://github.com/o/r/actions/runs/56",
+        "live_at": null
+      },
+      "run_state": "releasing",
+      "problem": null,
+      "actor": "engine",
+      "why": "releasing",
+      "kind": "full-access",
+      "reply": false,
+      "problems": [],
+      "worktree_own": false
     }
   ],
   "requests": [
diff --git a/engine/tests/test_status.py b/engine/tests/test_status.py
index d0a54e4b..9cae878d 100644
--- a/engine/tests/test_status.py
+++ b/engine/tests/test_status.py
@@ -195,10 +195,15 @@ def release_world(monkeypatch):
         "t_rel1": change("t_rel1", 7, "held"),
         "t_rel2": change("t_rel2", 9, "deploying", deploy={
             "state": "following", "sha": "c9", "run": {"url": "https://github.com/o/r/actions/runs/55"}}),
-        "t_rel3": change("t_rel3", 5, "live", live_at=time.time())}
+        "t_rel3": change("t_rel3", 5, "live", live_at=time.time()),
+        "t_rel4": change("t_rel4", 12, "deploying", deploy={
+            "state": "following", "sha": "c12", "run": {"url": "https://github.com/o/r/actions/runs/56"}})}
     monkeypatch.setattr(release, "of", changes.get)
     for cid, branch in (("t_rel1", "feat/export"), ("t_rel2", "feat/fast"), ("t_rel3", "feat/list")):
         adhoc_run(cid, branch=branch)
+    full_access_run("t_rel4")
+    core.save_json(runs.run_dir("t_rel4") / "pr.json", {"at": 1, "state": "merged", "number": 12, "done": 4, "total": 4,
+                                                        "url": "https://github.com/jasonrr/forge/pull/12", "head": "h"})
 
     def held(cid, header, text, labels, ask, sha, entries):
         decisions.create(
diff --git a/engine/tests/test_track_reply.py b/engine/tests/test_track_reply.py
index 7a2281df..a5f78813 100644
--- a/engine/tests/test_track_reply.py
+++ b/engine/tests/test_track_reply.py
@@ -233,6 +233,15 @@ def test_an_open_request_wins_over_the_session_file(card, fake, monkeypatch, kin
     assert send(card) == 1 and fake.calls == []
 
 
+def test_a_release_request_does_not_stop_a_reply(card, fake, monkeypatch):
+    """The run's first pull request merged and its Release request is open; the agent goes on in the same worktree."""
+    waiting(monkeypatch, card, address=ADDRESS)
+    decisions.create("question", card["card"], held=True, wait=None, run={"repo": "o/r", "kind": "adhoc"},
+                     release={"ask": "release", "repo": "o/r", "branch": "production", "sha": "c3", "changes": []},
+                     questions=[{"text": "Release it?", "header": "Release", "multi": False, "options": []}], choices=[[]])
+    assert snap(card)["reply"] is True and send(card) == 0
+
+
 def test_a_merge_request_does_not_stop_a_reply(card, fake, monkeypatch):
     waiting(monkeypatch, card, address=ADDRESS)
     decisions.create("build", card["card"], questions=[], choices=[])
diff --git a/engine/tests/test_track_rows.py b/engine/tests/test_track_rows.py
index 3e447f55..66d3f858 100644
--- a/engine/tests/test_track_rows.py
+++ b/engine/tests/test_track_rows.py
@@ -3,7 +3,7 @@ import os
 
 import pytest
 
-from muster import config, core, progress, runs, track
+from muster import config, core, progress, release, runs, track
 
 NOW = 1_000_000.0
 CARD = "t_fa1"
@@ -140,6 +140,31 @@ def test_two_sessions(run):
     assert got(run)[0] == "ended-session"
 
 
+@pytest.mark.parametrize("state, owned, row, text", [
+    ("merged", True, ("merged", "cleanup", "merged"), "Merged · PR #7"),  # no request of its own is open
+    ("held", False, ("merged", "cleanup", "merged"), "⏸ PR #7 merged · held for later"),
+    ("rolled-back", False, ("merged", "cleanup", "merged"), "↩️ Rolled back · PR #7 · reverted on production"),
+    ("unreleased", False, ("not-released", None, "merged, not released"), "⏸ PR #7 merged · not released"),
+    ("deploying", True, ("releasing", "engine", "releasing"), "🚀 PR #7 released to production · following the deploy"),
+    ("released", False, ("live", "cleanup", "live"), "✅ PR #7 released to production · not checked live"),
+    ("not-live", True, ("not-live", "human", "not live: your decision"), "⚠️ Not live · PR #7 on production"),
+    ("not-live", False, ("not-live", None, "not live"), "⚠️ Not live · PR #7 on production"),
+    ("never", False, ("merged", "cleanup", "merged · PR #7"), "Merged · PR #7"),
+    ("closed", False, ("merged", "cleanup", "merged · PR #7"), "Merged · PR #7")])
+def test_a_merged_pull_request_reads_its_release(run, monkeypatch, state, owned, row, text):
+    change = {"card": CARD, "number": 7, "sha": "c7", "state": state, "branch": "production", "base": "main", "deploy": None}
+    monkeypatch.setattr(release, "of", lambda card: change)
+    monkeypatch.setattr(release, "owns", lambda card: owned)
+    pr("merged")
+    assert got(run) == row and track.answer(run, NOW)["text"] == text
+    pr("merged", number=8)  # the worktree's next pull request: the change before it shows until it is settled
+    assert got(run) == (row if owned else ("merged", "cleanup", "merged · PR #8"))
+    pr("draft", number=8)
+    assert got(run)[0] == "waiting"
+    run["worktree"] = None
+    assert got(run) == (row if owned else ("ended", None, "ended"))
+
+
 def test_states_are_the_rows():
     """Last in the file: SEEN holds what answer gave in every test above."""
     if os.environ.get("PYTEST_XDIST_WORKER"):  # each worker fills its own SEEN; the serial run (scripts/test-engine.sh) checks it
diff --git a/engine/tests/test_track_walk.py b/engine/tests/test_track_walk.py
index 96d487d2..14262244 100644
--- a/engine/tests/test_track_walk.py
+++ b/engine/tests/test_track_walk.py
@@ -13,13 +13,15 @@ import time
 
 import pytest
 
-from muster import adhoc, cli, config, core, decisions, events, multiplexers, runs, status, track
+from muster import adhoc, cli, config, core, decisions, events, multiplexers, release, runs, status, track
 from tests.test_events import ns
+from tests.test_release import FakeGh, deploy_run
 from tests.test_runs import board, clone, srt  # noqa: F401 - fixtures
+from tests.test_track_merge import URL
 from tests.test_track_merge import Gh as MergeGh
 from tests.test_track_sessions import QUESTION
 
-SEEN = set()  # the states seen(): one per row of track.ROWS
+SEEN = set()  # the (state, actor) pairs seen(): one per row of track.ROWS
 LABEL = "Merge PR #3"
 ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}
 
@@ -69,7 +71,7 @@ def seen(card, state, actor):
     [run] = [r for r in status.snapshot()["runs"] if r["card"] == card]
     assert run["kind"] == "full-access" and run["run_state"] == state and run["actor"] == actor, run
     assert (run["run_state"], run["actor"]) in track.ROWS and run["why"] and run["text"], run
-    SEEN.add(state)
+    SEEN.add((state, actor))
     return run
 
 
@@ -221,7 +223,7 @@ def test_a_removed_worktree_ends_and_a_sandboxed_launch_takes_the_branch(board,
     sh("git", "-C", str(main), "worktree", "remove", "--force", str(wt))
     got = track.answer(runs.load(card), time.time())
     assert got["state"] == "ended" and got["actor"] is None
-    SEEN.add("ended")
+    SEEN.add(("ended", None))
 
     launched = adhoc.launch_run(clone["path"], "feat/y", "Fix the thing", clone["brief"], role="coder", verify="true")
     assert runs.load(card)["retired"]["reason"] == "a Sandboxed run took the branch"
@@ -250,7 +252,170 @@ def test_muster_archive_ends_a_full_access_run(standalone_home, board, clone, sr
     assert adhoc.branch_holder(rec["repo"], rec["branch"]) is None
 
 
+class ReleaseGh(FakeGh):
+    """The release tests' GitHub, with the pull request of the run's branch, which `gh pr merge` merges."""
+
+    def __init__(self):
+        super().__init__()
+        self.opens(3)
+
+    def opens(self, number):
+        url = URL.replace("/3", f"/{number}")
+        self.prs[url] = {**MergeGh().pr, "number": number, "url": url, "title": f"Change {number}"}
+
+    def merge(self, number, title):
+        url = URL.replace("/3", f"/{number}")
+        old = self.prs[url]
+        super().merge(number, title)
+        self.prs[url] = {**old, **self.prs[url]}
+
+    def __call__(self, argv, env=None, **kw):
+        if argv[:3] == ["gh", "pr", "merge"]:
+            self.merge(self.prs[argv[3]]["number"], self.prs[argv[3]]["title"])
+            return ""
+        return super().__call__(argv, env=env, **kw)
+
+
+@pytest.fixture
+def ships(standalone_home, tmp_path, monkeypatch, capsys):
+    """A Full access run with a ready pull request, in a repository that deploys from production and asks first."""
+    main, wt = tmp_path / "clone", tmp_path / "wt"
+    sh("git", "init", "-b", "main", str(main))
+    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
+    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/x", str(wt))
+    path = standalone_home / "config.toml"
+    kept = [line for line in path.read_text().splitlines() if not line.startswith("repos ")]
+    path.write_text("\n".join([*kept, f'repos = ["o/r={main}@main"]', 'deploy_branch = ["o/r=production"]',
+                               'live_check = ["o/r=true"]', ""]))
+    config.load_file()
+    gh, clock = ReleaseGh(), [time.time()]
+    monkeypatch.setattr(core, "run", lambda argv, env=None, **kw: real_git(argv) if argv[0] == "git" else gh(argv, env=env))
+    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
+    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
+    monkeypatch.setattr(time, "time", lambda: clock[0])
+
+    def no_debugger(*a, **k):
+        raise core.LaunchError("no srt")
+
+    monkeypatch.setattr(adhoc, "launch_run", no_debugger)  # so a failed deploy asks Roll back or Leave it
+    card = track.make(wt)
+    runs.flush()  # the release record starts here: a merge before it is not asked about
+    assert builds(card)[0]["status"] == "open"
+    return {"gh": gh, "clock": clock, "card": card, "main": main, "wt": wt}
+
+
+def passes(s, seconds=180):
+    s["clock"][0] += seconds
+    runs.flush()
+
+
+def asked(card, choice):
+    """Answer the run's one open release question, as Home does."""
+    [req] = [r for r in decisions.for_run_card(card, "question") if r["status"] == "open"]
+    cli.standalone(["decisions", "answer", req["id"], "--choice", choice])
+
+
+def remove(s):
+    sh("git", "-C", str(s["main"]), "worktree", "remove", "--force", str(s["wt"]))
+
+
+def ends(s, gone):
+    """The release is settled: a run whose worktree is gone is retired by the next sweep, any other keeps its row."""
+    passes(s)
+    assert (s["card"] in [r["card"] for r in status.snapshot()["runs"]]) is not gone
+    assert bool((runs.load(s["card"]).get("retired") or {}).get("archived")) is gone
+
+
+@pytest.mark.parametrize("gone", [False, True], ids=["worktree-stays", "worktree-gone"])
+@pytest.mark.parametrize("by", ["tap", "github"])
+@pytest.mark.parametrize("end", ["live", "not-live", "not-released"])
+def test_the_walk_of_a_release(ships, end, by, gone):
+    s, card = ships, ships["card"]
+    if by == "tap":
+        assert tap(builds(card)[0])["status"] == "done"
+    else:  # the agent's own `gh pr merge`, or a person on GitHub
+        s["gh"].merge(3, "Change 3")
+    if gone:
+        remove(s)
+    passes(s, 1 if by == "tap" or gone else 180)  # the tap and the lost worktree need no wait for an old reading
+    run = seen(card, "merged", "human")
+    assert run["text"] == "PR #3 merged · the release is your decision" and run["release"]["state"] == "merged"
+    assert [r["run_card"] for r in status.snapshot()["requests"] if r["release"]] == [card]
+
+    if end == "not-released":
+        asked(card, release.DONT)
+        release.tick()
+        assert seen(card, "not-released", None)["text"] == "⏸ PR #3 merged · not released"
+        ends(s, gone)
+        return
+    asked(card, release.NOW)
+    passes(s, 0)
+    assert s["gh"].branches["production"][-1] == "c3"
+    assert "following the deploy" in seen(card, "releasing", "engine")["text"]
+    if end == "live":
+        s["gh"].runs["c3"] = [deploy_run()]
+        release.tick()
+        run = seen(card, "live", "cleanup")
+        assert run["text"].startswith("✅ Live · PR #3 on production · checked ") and run["release"]["state"] == "live"
+        assert run["updated_at"] == int(s["clock"][0])
+    else:
+        s["gh"].runs["c3"] = [deploy_run(conclusion="failure", n=55)]  # FakeGh has the log of run 55
+        passes(s, 0)
+        passes(s, 0)
+        assert seen(card, "not-live", "human")["text"].startswith("⚠️ Not live · PR #3 on production")
+        asked(card, release.LEAVE)
+        release.tick()
+        seen(card, "not-live", None)
+    ends(s, gone)
+
+
+def test_a_second_pull_request_of_the_worktree_is_released_after_the_first(ships):
+    s, card = ships, ships["card"]
+    tap(builds(card)[0])
+    passes(s)
+    s["gh"].opens(5)  # the agent goes on in the same worktree while PR #3 waits for its answer
+    passes(s)
+    run = seen(card, "ready", "human")
+    assert run["release"] is None and run["pr"].endswith("/5")
+    s["gh"].merge(5, "Change 5")
+    remove(s)
+    passes(s)
+    run = seen(card, "merged", "human")  # the first one's Release request is still open
+    assert "PR #3" in run["text"] and run["pr"].endswith("/3")
+    assert [c["number"] for c in release.load("o/r")["changes"]] == [3]
+    asked(card, release.NOW)
+    passes(s)
+    s["gh"].runs["c3"] = [deploy_run()]
+    passes(s)
+    passes(s)
+    assert [(c["number"], c["state"]) for c in release.load("o/r")["changes"]] == [(5, "asked")]
+    assert release.load("o/r")["deploy"]["cards"] == []
+    assert "PR #5" in seen(card, "merged", "human")["text"]
+    asked(card, release.NOW)
+    passes(s, 0)
+    s["gh"].runs["c5"] = [deploy_run(n=2)]
+    release.tick()
+    assert "PR #5" in seen(card, "live", "cleanup")["text"]
+
+
+def test_a_release_outlives_a_worktree_that_went_with_a_second_pull_request_open(ships):
+    s, card = ships, ships["card"]
+    tap(builds(card)[0])
+    passes(s)
+    s["gh"].opens(5)
+    passes(s)
+    remove(s)
+    passes(s)
+    assert "PR #3" in seen(card, "merged", "human")["text"]
+    asked(card, release.NOW)
+    passes(s, 0)
+    s["gh"].runs["c3"] = [deploy_run()]
+    release.tick()
+    assert status.snapshot()["runs"][0]["pr"].endswith("/5")  # settled: the row is the open pull request's, and ends
+    ends(s, True)
+
+
 def test_every_row_was_walked():
     if os.environ.get("PYTEST_XDIST_WORKER"):  # each worker fills its own SEEN; the serial run (scripts/test-engine.sh) checks it
         pytest.skip("SEEN is per process under pytest-xdist")
-    assert SEEN == {state for state, _ in track.ROWS}
+    assert SEEN == set(track.ROWS)
diff --git a/herdr/mods/forge/model.test.js b/herdr/mods/forge/model.test.js
index 8366f9e2..d9cb70e8 100644
--- a/herdr/mods/forge/model.test.js
+++ b/herdr/mods/forge/model.test.js
@@ -991,11 +991,20 @@ test("design needed: the design is asked to name its issue, in the form that lat
 const REL = fx("status/release.json");
 test("release: runs keeps the release of a run and of a request, and null when there is none", () => {
   const st = runs(REL, "files");
-  assert.deepEqual(st.runs.map((r) => r.release?.state ?? null), ["held", "deploying", "live"]);
+  assert.deepEqual(st.runs.map((r) => r.release?.state ?? null), ["held", "deploying", "live", "deploying"]);
   assert.equal(st.runs[1].release.deploy, "https://github.com/o/r/actions/runs/55");
   assert.deepEqual(st.requests.map((q) => q.release?.ask ?? null), ["waiting", "not-live"]);
   assert.equal(runs({ api: 3, runs: [{ ...REL.runs[0], release: undefined }], requests: [] }, "files").runs[0].release, null);
 });
+test("release: a Full access run's merged pull request is drawn by its release, in the engine's words", () => {
+  const run = runs(REL, "files").runs.find((r) => r.kind === "full-access");
+  assert.deepEqual(runLine({ run }), ["full access", "🚀 PR #12 released to production · following the deploy"]);
+  for (const [runState, actor, lane] of [["merged", "human", "needs"], ["releasing", "engine", "flight"], ["live", "cleanup", "done"], ["not-live", "human", "needs"], ["not-live", null, "done"], ["not-released", null, "done"]]) {
+    const muster = { "": { runs: [{ ...run, runState, actor, at: Date.now() / 1000 }], requests: [] } };
+    const { items } = homeGroups({ muster }).find((g) => g.key === lane);
+    assert.deepEqual(items.map((t) => t.run.card), [run.card], `${runState} ${actor}`);
+  }
+});
 test("release: a merged track with an open request needs you, a deploying one is in progress, a live one is done and says so", () => {
   const tr = (over) => tracks(input({ root: "/r", nwo: "me/r", prs: [{ ...input().prs[0], state: "MERGED" }], ...over })).find((t) => t.branch === "feat/ring");
   assert.equal(tr({ runs: [{ ...RUN, state: "held" }], requests: [{ ...ASK, release: { ask: "waiting" } }] }).group, "needs");
```

**Step 2.** Apply the code. Run the Verify command: all tests pass.

```diff
diff --git a/engine/muster/status.py b/engine/muster/status.py
index 766f4f07..4ff31d63 100644
--- a/engine/muster/status.py
+++ b/engine/muster/status.py
@@ -44,14 +44,19 @@ def moved_at(rec):
 
 def ours(card, rec, file, now):
     """A Full access run's entry: its state, actor and why come from track.answer, not from the Sandboxed table."""
+    from . import release  # lazy, as in entry
+
     a, launch, pr = track.answer(rec, now), rec["launch"], track.pr_of(card)
     last = track.newest(rec, track.sessions(card))
+    change = track.change_of(rec, pr)
+    rel = release.public(card) if change else None
     return {"card": card, "repo": rec["repo"], "clone": launch.get("clone"), "branch": launch.get("branch"),
             "base": launch.get("base"), "worktree": rec.get("worktree") or launch.get("path"), "pane": None,
             "multiplexer": None, "agent": last.get("agent"), "locked_in": False, "role": None, "state": a["state"],
             "text": a["text"], "step": None, "tasks": {"done": pr.get("done"), "total": pr["total"]} if (pr.get("total") or 0) > 0 else None,
-            "pr": pr.get("url"), "title": rec.get("title") or "",
-            "updated_at": int(max(track.seen(last), file.stat().st_mtime, moved_at(rec))), "release": None, "run_state": a["state"],
+            "pr": (change or {}).get("pr") or pr.get("url"), "title": rec.get("title") or "",
+            "updated_at": int(max(track.seen(last), file.stat().st_mtime, moved_at(rec), (rel or {}).get("live_at") or 0)),
+            "release": rel, "run_state": a["state"],
             "problem": None, "actor": a["actor"], "why": a["why"], "kind": "full-access",
             "reply": track.reply_to(rec, now) is not None}
 
diff --git a/engine/muster/track.py b/engine/muster/track.py
index 8aec3624..389fd7ad 100644
--- a/engine/muster/track.py
+++ b/engine/muster/track.py
@@ -36,7 +36,10 @@ def sessions(card):
 
 QUIET = 900
 IDLE = 86400
-ROWS = (("merged", "cleanup"), ("ended", None), ("asking", "human"), ("working", "session"), ("ready", "human"),
+# the first seven are a merged pull request's, by its change in the release record (released); ("merged", "cleanup") is also
+# the row of one with no change there
+ROWS = (("merged", "human"), ("merged", "cleanup"), ("not-released", None), ("releasing", "engine"), ("live", "cleanup"),
+        ("not-live", "human"), ("not-live", None), ("ended", None), ("asking", "human"), ("working", "session"), ("ready", "human"),
         ("ended-session", "human"), ("idle", "nobody"), ("quiet", "nobody"), ("waiting", "human"))
 ACTORS = dict(ROWS)
 
@@ -71,6 +74,35 @@ def worktree_gone(run):
     return not ((w := run.get("worktree")) and Path(w).is_dir())
 
 
+def change_of(run, pr):
+    """The release record's change (release.of) that a run's row shows, or None: with its work over (the pull request
+    read last is merged, or the worktree is gone), the change of that pull request, or an earlier one of the same
+    worktree whose release is not settled."""
+    from . import release  # lazy: release imports status, which imports this module
+
+    change = release.of(run["card"]) if pr.get("state") == "merged" or worktree_gone(run) else None
+    return change if change and (change["number"] == pr.get("number") or release.owns(run["card"])) else None
+
+
+def released(run, pr):
+    """{state, actor, why, text} of a run whose row shows a change of the release record, by the tables a Sandboxed run
+    uses; None with no such change, or one that nothing releases (never, closed)."""
+    from . import progress, release, states  # lazy: see change_of
+
+    card, change = run["card"], change_of(run, pr)
+    state = change and release.AS_STATE.get(states.CHANGE.get(change["state"]))
+    if not state:
+        return None
+    actor = next(s["actor"] for s in states.STATES if s["name"] == state)
+    actor = progress.who_acts((state, actor, None, {}), [], card)  # merged: the human only while a request asks
+    if state == "not-live" and not release.owns(card):
+        actor = None  # answered (Leave it), or a newer release took its place: nobody acts
+    said = release.words(change)  # None while nothing is released
+    text = said[1] if said else (f"PR #{change['number']} merged · the release is your decision" if actor == "human"
+                                 else f"Merged · PR #{change['number']}")
+    return {"state": state, "actor": actor, "why": states.why(state, actor) or "not live", "text": text}
+
+
 def answer(run, now):
     """{state, actor, why, text} of a Full access run, worked out from its files each time it is asked."""
     from . import progress  # lazy: progress imports runs at the top of the module
@@ -82,8 +114,10 @@ def answer(run, now):
     n, age = pr.get("number"), now - seen(last)
     tasks = f" · {pr.get('done')} of {pr['total']} tasks done" if pr.get("state") == "draft" and (pr.get("total") or 0) > 0 else ""
     asking = next((s for s in live if s.get("state") == "asking"), None)
+    if got := released(run, pr):
+        return got
     if pr.get("state") == "merged":
-        state, why = "merged", f"merged · PR #{n}"
+        return {"state": "merged", "actor": "cleanup", "why": f"merged · PR #{n}", "text": f"Merged · PR #{n}"}
     elif worktree_gone(run):
         state, why = "ended", "ended"
     elif asking:
@@ -119,8 +153,8 @@ def reply_to(run, now):
     decides, never the multiplexer's status: with a dialog open, typed text picks an option (spike, 2026-12-09)."""
     from . import decisions  # lazy: decisions imports runs
 
-    if any(r.get("run_card") == run["card"] and r.get("kind") in ("question", "permission")
-           for r in decisions.open_requests(orchestrated=True)):
+    if any(r.get("run_card") == run["card"] and r.get("kind") in ("question", "permission") and not r.get("release")
+           for r in decisions.open_requests(orchestrated=True)):  # a Release request is no dialog of the agent
         return None  # a held dialog is open, whatever a parallel tool's event made the session file say
     state = answer(run, now)["state"]
     live = [s for s in sessions(run["card"]) if not s.get("gone")]
```

**Verify:** `bash scripts/test-engine.sh tests/test_track_walk.py tests/test_track_rows.py tests/test_track_reply.py tests/test_status.py tests/test_contract.py && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`

## Task 4
**The docs say that a Full access merge gets a Release request**

- **Exists because:** `AGENTS.md` tells an agent to run `scripts/publish.sh` when no run made the change, and an agent that does so after a Full access merge makes a release that muster does not know.
- **Model:** haiku
- **Files:** `AGENTS.md`, `docs/muster/reference.md`, `docs/decisions/2026-12-09-full-access-engine-record.md`
- **Interfaces:** none.

Each step replaces one exact text. Each old text is in its file once.

**Step 1.** In `AGENTS.md`, under `## Shipping`, replace

```text
Then tap Release now, which is Home's button
```

with

```text
A merge of a Full access run's pull request gets a Release request too, whoever merged it (Home's Merge, `gh pr merge` or a person on GitHub), at the next `muster flush` that reads the merge: at once after Home's Merge, else within about 3 minutes. Wait for it. Then tap Release now, which is Home's button
```

**Step 2.** In the same paragraph, replace

```text
only when there is no Release request to answer: no run made the change, or this machine has no muster.
```

with

```text
only on a machine with no muster, or for a change that no run made (work outside a linked worktree).
```

**Step 3.** In `docs/muster/reference.md`, replace

```text
first row that holds: `merged` (cleanup; the pull request is merged), `ended`
```

with

```text
first row that holds: a merged pull request (below), `ended`
```

**Step 4.** On the same line of that file, replace

```text
`waiting` (human; the agent stopped). A request belongs
```

with

```text
`waiting` (human; the agent stopped). A merged pull request reads by its release, as a Sandboxed run's does: `merged` (human while its Release request is open, otherwise cleanup), `not-released` (null), `releasing` (engine), `live` (cleanup; also a release with no live check), `not-live` (human until it is answered, then null). In a repository with no `deploy_branch` it stays `merged` (cleanup). When the worktree is gone, the run stays until that release is settled. A request belongs
```

**Step 5.** In `docs/decisions/2026-12-09-full-access-engine-record.md`, replace

```text
the run ends at merged; a Sandboxed run keeps its Release request.
```

with

```text
the run ends at merged; a Sandboxed run keeps its Release request. (No longer so since `docs/decisions/2026-12-14-full-access-release.md`: the release is followed, and the run stays until it is settled.)
```

**Verify:** `grep -q "gets a Release request too, whoever merged it" AGENTS.md && grep -q "only on a machine with no muster" AGENTS.md && grep -q "reads by its release" docs/muster/reference.md && grep -q "No longer so since" docs/decisions/2026-12-09-full-access-engine-record.md && bash hooks/glossary.test.sh`

## Not in this plan

- The design's own cuts: a stored state, activation after a Full access merge, a pull request merged after its run was retired, runs retired before this change, cleanup of the worktree, issue #563.
- The Merge request's hint does not say what the merge starts in this repository (a Sandboxed run's hint does).
- After the merge: the first Release request for a Full access merge in this repository is the live proof. Look at it in Home before the tap.

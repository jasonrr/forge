# Plan: Don't release means no on both Release requests

**Goal:** When the human taps `Don't release` on the request a merge makes, that request closes and no second request
follows. Today that request offers `Hold for later`, and muster then asks again with "Release what is waiting" (issue
jasonrr/forge#529).

**Design:** `docs/decisions/2026-12-11-dont-release-on-both-requests.md`

**Branch:** `fix/dont-release-on-both-requests`

**Verify the whole feature:** `bash scripts/test-engine.sh -n auto && (cd engine && .venv/bin/ruff check muster tests) && node --test herdr/mods/forge/model.test.js home/*.test.js && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

## What was checked before this plan

- **Does this need to exist?** Yes. The two requests give two different answers for "no". No setting changes that.
- **Does it exist already?** Most of it. The change state `unreleased`, the run state `not-released` and the move
  `merged -> not-released` exist since #417. `end()`, `closed()`, `moved()` and the saved `decision` in
  `engine/muster/release.py` do the rest. This plan reuses them.
- **Options compared:**
  1. *Change only the label.* Smallest. It fails: `hold()` still calls `standing()`, which makes the second request.
  2. *Mark only the newest change as unreleased.* It fails: the older changes that `roll_up()` set to `held` get a
     standing request on the next pass.
  3. *Use the engine's own states and cover every change the request lists.* Chosen. It adds three small functions and one
     key in the release record.
- **Packages:** none fits. This is a rule inside muster's own release record. So there is no new dependency, licence,
  build step or service.
- **Followed decisions:** `docs/decisions/2026-12-08-release-dont-release.md` (what `Don't release` means) and
  `docs/decisions/2026-12-11-release-requests-roll-up.md` (one open request; a tap acts only on what it showed).
- **Followed learnings** (`docs/learnings.md`): a request text change names `tests/test_cards.py`. A state rule has a walk
  that drives it through real code. Here each route from `merged` to `not-released` has its own walk.
- **One learning is not followed, on purpose.** It says to make a request again when its choices are old. The design says
  to still take `Hold for later` on requests that are already open, so they stay open and work as before.
- **Proof:** all the code below ran in a scratch copy. The whole engine suite passed there (4166 passed), and so did the
  lint, Home, web Home, standards and glossary tests.
- **The design's script:** it needs `test_repro_529.py`, which is not in the repository. The planner had a copy. With
  Task 1 done, its 6 checks pass. A coder does not need it: the first new test in Task 1 shows the same failure.

## How each point of the design is met

| Point | Where |
|---|---|
| Save the decision before the request ends | Task 1: `settle_asked` saves `decision` as `dont`, then `decline` ends the request |
| Keep the replay of a saved `hold` | Task 1: the `hold` branch in `releases()` stays, with its tests |
| Still take `Hold for later` on open requests | Task 1: the `LATER` branch stays; the test helper `answer_later` uses it |
| Check `moved()` before a refusal | Task 1: `settle_asked` checks it first; `rebind` drops a saved `dont` for the old branch |
| Do not delete tests that fail | Task 1: none is deleted. `held` comes from an old open request, or from a refused release |
| Trap 1: a crash must not leave the request `answered` | Task 1: the same saved `dont`, replayed by `releases()` |
| Trap 2: an older request must not stay open | Task 1: `decline` closes it, and leaves one with a `Release now` tap alone |
| Trap 3: an old refusal must not be said again | Task 1: `decline` clears `refused` when nothing is held |
| Trap 4: the deploy branch can change before the tap is read | Task 1: the `moved()` check above |
| A listed change whose run ends after the no | Task 2: it becomes `unreleased` and no request is made. If a later release already carried it, it joins that release. If the deploy branch changed, muster asks about it |

## Two taps at the same time

The human can tap `Release now` on an older request, and then `Don't release` on a newer one that lists the same change.
Both taps can wait for the same pass. The rule is the one in `docs/decisions/2026-12-11-release-requests-roll-up.md`: the
first tap releases exactly what it showed. The no covers the rest. Task 1 does this for both kinds of older request: a
change's own request, and "Release what is waiting". Any other answer on the older request releases nothing, so the no
covers those changes too.

## How each route to `not-released` is walked

| Route from `merged` to `not-released` | Walk in `engine/tests/test_state_walk.py` |
|---|---|
| The tap on the change's own request | Task 1: `test_merged_to_not_released` |
| The tap on "Release what is waiting" | Task 1: `test_merged_to_not_released_from_the_standing_request` |
| The tap on a newer change's request | Task 1: `test_merged_to_not_released_from_a_newer_request` |
| No tap: the change is enrolled after the answer | Task 2: `test_merged_to_not_released_when_the_run_is_enrolled_after_the_answer` |

## Task 1

**Don't release on the request a merge makes**

**Exists because:** without it, "no" after a merge means "keep waiting", and muster asks a second time. A new label alone
fails, because `hold()` still makes the second request.

**Model:** sonnet

**Files:**
- `engine/muster/release.py`
- `engine/muster/states.py`
- `engine/tests/test_release.py`
- `engine/tests/test_state_walk.py`
- `engine/tests/test_cards.py`
- `engine/tests/golden/cards/release-now.txt`

**Interfaces:**
- Takes: `end(rid, outcome)`, `closed(rid, outcome)`, `moved(rec, req)`, `answered(rid)` in `engine/muster/release.py`.
- Gives: `remember(rec, req)`, which adds the commits a request listed to `rec["declined"]` (a sorted list). Gives
  `decline(rec, change)`, `tapped_now(rec, rid)` and the saved decision `"dont"`. Gives the test helpers
  `answer_later(rid)`, `next_merge(p, monkeypatch)` and `no_release_asked(p)`. Task 2 uses `remember`, `rec["declined"]`
  and the three test helpers.

**Background:** a release record (`rec`) holds `changes`. Each change has a `state` and a saved `decision`. `asked` means
its own request is open. `held` means it waits, and `standing()` makes the request "Release what is waiting" for held
changes. `unreleased` means the human said no, and nothing asks about it again. A newer request lists older changes, and
`roll_up()` sets those to `held`.

**Two taps:** the pass runs `settle_asked` before `settle_standing`. So a `Release now` tap on "Release what is waiting"
can still wait when `decline` runs. `decline` must not touch the changes that tap showed, or the tap is lost.
`tapped_now` finds such a tap. It does the same for an older change's own request.

**Pattern to follow:** `settle_asked` already saves `decision` first, then acts, and `releases()` finishes a saved `hold`
after a crash. `dont` works the same way.

**Rules for this task:** Apply each diff below exactly. Its lines are the complete change. Run the engine tests only with
`bash scripts/test-engine.sh <files>`: it runs inside `engine/`, so its paths start at `tests/`. Never run pytest from the
repository root. Do not change `docs/decisions/`. The `grep` in a Verify command only checks that the new tests exist.

**Step 1: write the tests.** Apply these diffs.

`test_merged_to_not_released` must take only fixtures as arguments. `tests/test_move_crash_walk.py` calls it by name with
fixtures, so do not add `parametrize` to it.

~~~~diff
--- a/engine/tests/test_release.py
+++ b/engine/tests/test_release.py
@@ -488,8 +488,14 @@
     return changes()[number]["request"]
 
 
+def answer_later(rid):
+    """Hold for later, tapped on a request made before Don't release was on both requests: still open, still taken."""
+    decisions.update(rid, choices=[[release.NOW, release.LATER]])
+    answer(rid, release.LATER)
+
+
 def held(gh, card, number, title="Export CSV"):
-    answer(merged_and_asked(gh, card, number, title), release.LATER)
+    answer_later(merged_and_asked(gh, card, number, title))
     release.releases()
 
 
@@ -533,7 +539,7 @@
     [req] = opened("t_1")
     assert req["id"] == change["request"]
     assert req["kind"] == "question" and req["held"] is True
-    assert req["questions"][0]["header"] == "Release" and req["choices"] == [["Release now", "Hold for later"]]
+    assert req["questions"][0]["header"] == "Release" and req["choices"] == [["Release now", "Don't release"]]
     assert req["release"] == {"ask": "release", "repo": "o/r", "branch": "production", "sha": "c7",
                               "changes": [{"number": 7, "title": "Export CSV", "sha": "c7"}]}
     assert req["questions"][0]["text"].startswith("PR #7 is merged into main. Release it to production now?")
@@ -572,7 +578,7 @@
 
 def test_hold_for_later_collects_into_one_standing_request(shipped):
     rid = merged_and_asked(shipped, "t_1", 7)
-    answer(rid, release.LATER)
+    answer_later(rid)
     release.releases()
     req = decisions.load(rid)
     assert req["status"] == "done" and req["outcome"].startswith("⏸ Held for later")
@@ -733,7 +739,7 @@
     answer(rid, "maybe tomorrow")
     release.releases()
     req = decisions.load(rid)
-    assert req["status"] == "done" and req["outcome"].startswith("Not understood")
+    assert req["status"] == "done" and req["outcome"] == "Not understood\nTap Release now or Don't release."
     release.releases()
     [again] = opened("t_1")
     assert again["id"] != rid and changes()[7] == {**changes()[7], "state": "asked", "request": again["id"]}
@@ -797,7 +803,7 @@
 
 def test_a_standing_request_that_could_not_be_made_is_made_on_a_later_pass(shipped):
     rid = merged_and_asked(shipped, "t_1", 7)
-    answer(rid, release.LATER)
+    answer_later(rid)
     refusing_compare(shipped, 1)
     release.releases()
     assert changes()[7]["state"] == "held" and release.load("o/r")["standing"] is None
@@ -821,7 +827,7 @@
                                                      ("hold", release.LATER, "⏸ Held for later")])
 def test_a_crash_after_the_decision_was_saved_ends_its_request(shipped, decision, said, outcome):
     rid = merged_and_asked(shipped, "t_1", 7)
-    answer(rid, said)
+    answer_later(rid) if said == release.LATER else answer(rid, said)
     rec = release.load("o/r")
     rec["changes"][0]["decision"] = decision
     release.save(rec)
@@ -832,7 +838,7 @@
 
 def test_a_pull_request_that_cannot_be_read_does_not_stop_the_repo(shipped):
     rid = merged_and_asked(shipped, "t_1", 7)
-    answer(rid, release.LATER)
+    answer_later(rid)
     finished(shipped, "t_2", 8)  # its pull request is unknown to gh: every read fails
     finished(shipped, "t_3", 9, "Import CSV")
     shipped.merge(9, "Import CSV")
@@ -891,7 +897,7 @@
     held(shipped, "t_1", 7)
     first = release.load("o/r")["standing"]
     rid = merged_and_asked(shipped, "t_2", 9, "Import CSV")
-    answer(rid, release.LATER)
+    answer_later(rid)
     decisions.transition(rid, ("answered",), "done", outcome="⏸ Held for later")
     rec = release.load("o/r")
     next(c for c in rec["changes"] if c["number"] == 9).update(state="held", decision=None)
@@ -1229,7 +1235,7 @@
 
 def test_hold_for_later_on_the_rolled_up_request_makes_one_standing_request_for_both(shipped):
     merged_and_asked(shipped, "t_1", 7)
-    answer(merged_and_asked(shipped, "t_2", 9, "Import CSV"), release.LATER)
+    answer_later(merged_and_asked(shipped, "t_2", 9, "Import CSV"))
     release.releases()
     [req] = releases_open()
     assert req["id"] == release.load("o/r")["standing"] and req["release"]["sha"] == "c9"
@@ -1274,7 +1280,7 @@
     assert [r["id"] for r in releases_open()] == [changes()[9]["request"]]
 
 
-@pytest.mark.parametrize("said", [release.LATER, release.NOW])
+@pytest.mark.parametrize("said", [release.LATER, release.NOW, release.DONT])
 def test_a_refusal_while_a_newer_request_is_open_is_said_once_and_never_after_a_release(shipped, monkeypatch, said):
     first = merged_and_asked(shipped, "t_1", 7)
     answer(first, release.NOW)
@@ -1288,11 +1294,14 @@
     assert [r["id"] for r in releases_open()] == [second] and release.load("o/r")["standing"] is None
     assert release.load("o/r")["refused"] == "production has commits main does not"
     shipped.branches["production"] = ["c0"]
-    answer(second, said)
+    answer_later(second) if said == release.LATER else answer(second, said)
     release.releases()
     assert release.load("o/r")["refused"] is None
     if said == release.LATER:
         assert standing_text().startswith("The last release was refused: production has commits main does not.")
+    elif said == release.DONT:  # the next merge's request does not say the refusal again
+        third = merged_and_asked(shipped, "t_3", 11, "Search")
+        assert decisions.load(third)["questions"][0]["text"].startswith("PR #11 is merged into main.")
     else:
         assert [argv for argv, _ in patches(shipped)] == [patch_to("c9")] and changes()[7]["state"] == "deploying"
 
@@ -1324,7 +1333,7 @@
     monkeypatch.setattr(release, "roll_up", lambda *a, **kw: None)  # the crash: #9's request saved, nothing closed
     second = merged_and_asked(shipped, "t_2", 9, "Import CSV")
     monkeypatch.setattr(release, "roll_up", roll_up)
-    answer(second, release.LATER)  # tapped before a pass finished the roll up
+    answer_later(second)  # tapped before a pass finished the roll up
     release.releases()
     [req] = releases_open()
     assert req["id"] == release.load("o/r")["standing"] and [e["sha"] for e in req["release"]["changes"]] == ["c7", "c9"]
@@ -2779,3 +2788,199 @@
                         lambda repo, branch, env=None: asked.append((repo, branch)) or [{"number": 3}, {"number": 8}])
     assert release.by_branch("o/r", "feat/x") == {"number": 8}
     assert release.by_branch("o/r", None) is None and asked == [("o/r", "feat/x")]
+
+
+# -- Don't release on the request a merge makes (#529) -------------------------------------------------------------
+
+
+def test_dont_release_after_a_merge_closes_it_and_no_request_follows(shipped):
+    first = merged_and_asked(shipped, "t_1", 7)
+    rid = merged_and_asked(shipped, "t_2", 9, "Import CSV")  # it lists #7 too, which waits as held
+    assert decisions.load(rid)["choices"] == [[release.NOW, release.DONT]]
+    answer(rid, release.DONT)
+    for _ in range(3):
+        release.releases()
+        assert releases_open() == [] and release.load("o/r")["standing"] is None
+    req = decisions.load(rid)
+    assert (req["status"], req["outcome"]) == ("done", release.NOT_RELEASED)
+    assert decisions.load(first)["status"] == "stale" and patches(shipped) == []
+    assert [(changes()[n]["state"], changes()[n]["decision"]) for n in (7, 9)] == [("unreleased", None)] * 2
+    newer = merged_and_asked(shipped, "t_3", 11, "Search")  # the next merge lists them, and its release carries them
+    assert [e["sha"] for e in decisions.load(newer)["release"]["changes"]] == ["c7", "c9", "c11"]
+    answer(newer, release.NOW)
+    release.releases()
+    assert [changes()[n]["state"] for n in (7, 9, 11)] == ["deploying"] * 3
+
+
+def test_dont_release_after_a_merge_covers_a_change_a_refused_release_held(shipped):
+    rid = merged_and_asked(shipped, "t_1", 7)
+    shipped.untested.add("c7")
+    answer(rid, release.NOW)
+    release.releases()  # refused: held with no Hold for later, and the standing request says why
+    assert changes()[7]["state"] == "held" and release.load("o/r")["standing"]
+    answer(merged_and_asked(shipped, "t_2", 9, "Import CSV"), release.DONT)
+    release.releases()
+    assert changes()[7]["state"] == changes()[9]["state"] == "unreleased" and opened() == []
+
+
+@pytest.mark.parametrize("ended", [False, True])
+def test_a_crash_after_dont_release_was_saved_finishes_it(shipped, monkeypatch, ended):
+    merged_and_asked(shipped, "t_1", 7)
+    rid = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    answer(rid, release.DONT)
+
+    def crash(at, outcome):
+        if ended:
+            decisions.transition(at, ("answered",), "done", outcome=outcome)
+        raise RuntimeError("crash")
+
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "end", crash)
+        release.releases()
+    assert (changes()[9]["state"], changes()[9]["decision"]) == ("asked", "dont")  # saved before the request ended
+    assert decisions.load(rid)["status"] == ("done" if ended else "answered")
+    release.releases()
+    assert (decisions.load(rid)["status"], decisions.load(rid)["outcome"]) == ("done", release.NOT_RELEASED)
+    assert [(changes()[n]["state"], changes()[n]["decision"]) for n in (7, 9)] == [("unreleased", None)] * 2
+    assert opened() == [] and release.load("o/r")["standing"] is None
+
+
+@pytest.mark.parametrize("saved", [False, True])
+def test_dont_release_for_a_deploy_branch_that_changed_asks_about_the_new_one(shipped, monkeypatch, saved):
+    shipped.branches["staging"] = ["c0"]
+    rid = merged_and_asked(shipped, "t_1", 7)
+    answer(rid, release.DONT)
+    if saved:  # a crash after the answer was saved, then the deploy branch changed
+        with monkeypatch.context() as patch:
+            patch.setattr(release, "decline", lambda rec, change: None)
+            release.releases()
+        assert changes()[7]["decision"] == "dont"
+    config.settings.update(deploy_branch=["o/r=staging"])
+    release.releases()
+    assert decisions.load(rid)["outcome"].startswith("Out of date")
+    new = decisions.load(changes()[7]["request"])
+    assert (changes()[7]["state"], changes()[7]["decision"]) == ("asked", None)
+    assert (new["id"] != rid, new["status"], new["release"]["branch"]) == (True, "open", "staging")
+
+
+def test_a_release_tap_that_reached_the_older_request_first_stands_after_dont_release_on_the_newer(shipped, monkeypatch):
+    first = merged_and_asked(shipped, "t_1", 7)
+    answer(first, release.NOW)
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "settle_asked", lambda repo, rec, change: None)  # the tap lands after its settle step
+        second = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    rec = release.load("o/r")
+    rec["changes"].reverse()  # the newer one is settled first
+    release.save(rec)
+    answer(second, release.DONT)
+    release.releases()
+    assert [argv for argv, _ in patches(shipped)] == [patch_to("c7")]
+    assert (changes()[7]["state"], changes()[9]["state"]) == ("deploying", "unreleased") and opened() == []
+
+
+@pytest.mark.parametrize("ended", [True, False])
+def test_a_release_tap_that_reached_the_standing_request_first_stands_after_dont_release(shipped, monkeypatch, ended):
+    shipped.untested.add("c7")
+    answer(merged_and_asked(shipped, "t_1", 7), release.NOW)
+    release.releases()  # refused: #7 is held, and the standing request asks about it
+    shipped.untested.clear()
+    standing = release.load("o/r")["standing"]
+    answer(standing, release.NOW)
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "settle_standing", lambda repo, rec: None)  # the tap lands after its settle step
+        merged_and_asked(shipped, "t_2", 8, "Search")
+        newest = merged_and_asked(shipped, "t_3", 9, "Import CSV")  # it lists #7 and #8
+    assert [changes()[n]["state"] for n in (7, 8, 9)] == ["held", "held", "asked"]
+    answer(newest, release.DONT)
+    if not ended:  # a crash right after the answer was saved
+        with monkeypatch.context() as patch:
+            patch.setattr(release, "end", lambda rid, outcome: 1 / 0)
+            release.releases()
+        assert decisions.load(standing)["status"] == "answered" and changes()[9]["decision"] == "dont"
+    release.releases()
+    assert [argv for argv, _ in patches(shipped)] == [patch_to("c7")]  # what the tap showed, and nothing newer
+    assert [changes()[n]["state"] for n in (7, 8, 9)] == ["deploying", "unreleased", "unreleased"]
+    assert decisions.load(standing)["outcome"].startswith("🚀 Releasing") and opened() == []
+
+
+def test_a_release_tap_on_the_standing_request_stands_when_the_newer_request_lists_less(shipped, monkeypatch):
+    held(shipped, "t_1", 7)
+    rec = release.load("o/r")
+    rec["changes"].append({**rec["changes"][0], "card": "t_x", "number": 5, "sha": "c5", "title": "Hand release",
+                           "merged_at": "2000-01-01T00:00:00Z"})  # held, and on no list: production has it already
+    release.save(rec)
+    answer(release.load("o/r")["standing"], release.NOW)
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "settle_standing", lambda repo, rec: None)  # the tap lands after its settle step
+        newer = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    answer(newer, release.DONT)
+    release.releases()
+    assert [argv for argv, _ in patches(shipped)] == [patch_to("c7")]
+    assert (changes()[7]["state"], changes()[9]["state"]) == ("deploying", "unreleased") and opened() == []
+
+
+@pytest.mark.parametrize("said", [release.LATER, release.DONT, "maybe tomorrow"])
+def test_another_answer_on_an_older_request_does_not_stop_dont_release_on_the_newer(shipped, monkeypatch, said):
+    first = merged_and_asked(shipped, "t_1", 7)
+    answer(first, said)
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "settle_asked", lambda repo, rec, change: None)  # the answer lands after its settle step
+        second = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    rec = release.load("o/r")
+    rec["changes"].reverse()  # the newer one is settled first
+    release.save(rec)
+    answer(second, release.DONT)
+    release.releases()
+    assert changes()[7]["state"] == changes()[9]["state"] == "unreleased" and opened() == []
+    assert decisions.load(first)["status"] == "done"
+
+
+@pytest.mark.parametrize("said", [release.DONT, "maybe tomorrow"])
+def test_another_answer_on_the_standing_request_does_not_stop_dont_release_on_the_newer(shipped, monkeypatch, said):
+    held(shipped, "t_1", 7)
+    standing = release.load("o/r")["standing"]
+    answer(standing, said)
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "settle_standing", lambda repo, rec: None)  # the answer lands after its settle step
+        newer = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    answer(newer, release.DONT)
+    release.releases()
+    assert changes()[7]["state"] == changes()[9]["state"] == "unreleased" and opened() == []
+    assert decisions.load(standing)["status"] == "done" and release.load("o/r")["standing"] is None
+
+
+def test_dont_release_closes_a_standing_request_a_crash_left_open(shipped, monkeypatch):
+    held(shipped, "t_1", 7)
+    standing = release.load("o/r")["standing"]
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "roll_up", lambda *a, **kw: None)  # the crash: #9's request saved, nothing closed
+        newer = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    answer(newer, release.DONT)
+    release.releases()
+    assert decisions.load(standing)["outcome"] == "Out of date\nThe request for PR #9 carries it now."
+    assert changes()[7]["state"] == changes()[9]["state"] == "unreleased" and opened() == []
+
+
+def test_dont_release_on_the_newer_of_two_open_requests_closes_the_older(shipped, monkeypatch):
+    first = merged_and_asked(shipped, "t_1", 7)
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "roll_up", lambda *a, **kw: None)  # the crash: #9's request saved, nothing closed
+        second = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    rec = release.load("o/r")
+    rec["changes"].reverse()  # the newer one is settled first
+    release.save(rec)
+    answer(second, release.DONT)
+    release.releases()
+    assert decisions.load(first)["status"] == "stale" and opened() == []
+    assert changes()[7]["state"] == changes()[9]["state"] == "unreleased"
+
+
+def test_dont_release_on_an_older_request_leaves_the_newer_one_open(shipped, monkeypatch):
+    first = merged_and_asked(shipped, "t_1", 7)
+    answer(first, release.DONT)
+    with monkeypatch.context() as patch:
+        patch.setattr(release, "settle_asked", lambda repo, rec, change: None)  # the tap lands after its settle step
+        second = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    release.releases()
+    assert (changes()[7]["state"], changes()[9]["state"]) == ("unreleased", "asked")
+    assert [r["id"] for r in opened()] == [second]
~~~~

~~~~diff
--- a/engine/tests/test_state_walk.py
+++ b/engine/tests/test_state_walk.py
@@ -774,13 +774,18 @@
                and argv[argv.index("--branch") + 1] == "main" for argv, _ in rship["gh"].calls)
 
 
-def not_released_run(p, tmp_path):
-    req = release_asked(p, tmp_path)
-    decisions.transition(req["id"], ("open",), "answered", answer={"q": release.LATER})
+def not_released_run(p, tmp_path, standing=False):
+    """Don't release on the request the merge made, or (`standing`) on the one a refused release leaves."""
+    rid = release_asked(p, tmp_path)["id"]
+    if standing:
+        p["gh"].untested.add("c1")
+        decisions.transition(rid, ("open",), "answered", answer={"q": release.NOW})
+        release.releases()
+        rid = release.load("o/r")["standing"]
+        assert state_of(p["card"]) == "merged"
+    decisions.transition(rid, ("open",), "answered", answer={"q": release.DONT})
     release.releases()
-    decisions.transition(release.load("o/r")["standing"], ("open",), "answered", answer={"q": release.DONT})
-    release.releases()
-    assert state_of(p["card"]) == "not-released"
+    assert state_of(p["card"]) == "not-released" and release.load("o/r")["standing"] is None
 
 
 @walks("merged", "not-released")
@@ -788,20 +793,52 @@
     not_released_run(rship, tmp_path)
 
 
-@walks("not-released", "releasing")
-def test_not_released_to_releasing(rship, tmp_path, monkeypatch):
+@walks("merged", "not-released")
+def test_merged_to_not_released_from_the_standing_request(rship, tmp_path):
+    not_released_run(rship, tmp_path, standing=True)
+
+
+def next_merge(p, monkeypatch):
+    """Another run's pull request merges after this one's and the release pass asks about it: its open request."""
     import muster.progress as progress
 
-    not_released_run(rship, tmp_path)
     fix = {"repo": "o/r", "title": "Fix it", "launch": {"base": "main", "branch": "fix/it"}}
     real_records, real_cards = status.records, status.cards
     monkeypatch.setattr(status, "records", lambda: [*real_records(), ("t_fix", fix, None)])
     monkeypatch.setattr(status, "cards", lambda: [*real_cards(), {"id": "t_fix", "status": "done"}])
     progress.touch("t_fix", "launched")
     progress.touch("t_fix", "review", FIX)
-    rship["gh"].merge(2, "Fix it")
+    p["gh"].merge(2, "Fix it")
     release.releases()
     [req] = [r for r in decisions.for_run_card("t_fix", "question") if r["status"] == "open"]
+    assert {"c1", "c2"} <= {e["sha"] for e in req["release"]["changes"]}
+    return req
+
+
+def no_release_asked(p):
+    """No release request is open, and none comes on the next pass."""
+    release.releases()
+    assert release.load("o/r")["standing"] is None
+    assert not [r for r in decisions.open_requests() if r.get("release") and r["status"] == "open"]
+
+
+@walks("merged", "not-released")
+def test_merged_to_not_released_from_a_newer_request(rship, tmp_path, monkeypatch):
+    """The change waits as held, with no request of its own: the answer on the newer request that lists it moves it."""
+    own = release_asked(rship, tmp_path)["id"]
+    newer = next_merge(rship, monkeypatch)
+    assert decisions.load(own)["status"] == "stale" and release.of(rship["card"])["state"] == "held"
+    assert state_of(rship["card"]) == "merged"
+    decisions.transition(newer["id"], ("open",), "answered", answer={"q": release.DONT})
+    release.releases()
+    assert state_of(rship["card"]) == "not-released"
+    no_release_asked(rship)
+
+
+@walks("not-released", "releasing")
+def test_not_released_to_releasing(rship, tmp_path, monkeypatch):
+    not_released_run(rship, tmp_path)
+    req = next_merge(rship, monkeypatch)
     decisions.transition(req["id"], ("open",), "answered", answer={"q": release.NOW})
     release.releases()
     assert release.load("o/r")["deploy"]["sha"] == "c2" and state_of(rship["card"]) == "releasing"
~~~~

~~~~diff
--- a/engine/tests/test_cards.py
+++ b/engine/tests/test_cards.py
@@ -265,5 +265,5 @@
         # the fixture's patched title is "Make Muster docs a manual"; "answers the agent" is the hint every card has
         text = cards.shown[name].replace("Make Muster docs a manual", "").replace("answers the agent", "")
         assert not re.search(r"muster|the builder", text, re.I), name
-    for label in ("Release now", "Hold for later", "Roll back", "Leave it"):
+    for label in ("Release now", "Don't release", "Roll back", "Leave it"):
         assert any(f"[ {label} ]" in text for text in cards.shown.values()), label
~~~~

~~~~diff
--- a/engine/tests/golden/cards/release-now.txt
+++ b/engine/tests/golden/cards/release-now.txt
@@ -7,11 +7,11 @@
 │ • PR #230 Rename the report tab
 │
 │ • Release now: Moves production to main as of PR #231. The deploy starts.
-│ • Hold for later: Nothing is released. It waits with the other held changes.
+│ • Don't release: Nothing is released. This request closes and does not come back for these changes.
 │
 │ Pick one, or type your own answer below. Typing here answers the agent; a thread reply goes to the
 │ coordinator.
 │
-│ [ Release now ]  [ Hold for later ]
+│ [ Release now ]  [ Don't release ]
 │
 │ Your own words: [ … ]
~~~~

**Step 2: see them fail.** Run the Verify command. 52 tests fail. These are the right failures:
- `tests/test_release.py`: 20. Two are old tests with new expected words: `test_a_merged_run_is_enrolled_once_and_asked`
  and `test_a_typed_note_is_not_an_answer`. The other 18 are new.
- `tests/test_cards.py`: `test_release_requests`.
- `tests/test_state_walk.py`: `test_merged_to_not_released`, `test_merged_to_not_released_from_a_newer_request`,
  `test_not_released_to_releasing` and `test_not_released_to_gone`.
- `tests/test_move_crash_walk.py`: 27, every one a `merged-not-released`, `not-released-releasing` or `not-released-gone`
  case.

`test_merged_to_not_released_from_the_standing_request` passes already: that request offers `Don't release` today.

**Step 3: change the engine.** Apply these diffs.

~~~~diff
--- a/engine/muster/release.py
+++ b/engine/muster/release.py
@@ -128,7 +128,9 @@
 
 
 OWNED = ("merged", "asked", "deploying")  # a change in one of these is not finished: cleanup keeps its card and topic
+# LATER: no new request offers it; one made before Don't release was on both requests can still be open and tapped
 HEADER, NOW, LATER, DONT = "Release", "Release now", "Hold for later", "Don't release"
+DONT_MEANS = "Nothing is released. This request closes and does not come back for these changes."
 SHOWN = 20  # commits a request lists; the rest are counted
 DEPLOY_WAIT = 60 * 60  # s from the release to a passing check before it counts as failed
 RUN_GRACE = 5 * 60  # s to wait for a deploy run to appear; also the least time three failed checks span
@@ -360,8 +362,8 @@
         checked = " and is checked live" if config.repo_value("live_check", repo) else ""
         options = [{"label": NOW,
                     "description": f"Moves {branch} to {base} as of PR #{n}. The deploy starts{checked}."},
-                   {"label": LATER, "description": "Nothing is released. It waits with the other held changes."}]
-        req = question(repo, rec, change, "release", entries, text, options, [[NOW, LATER]], refused=refused)
+                   {"label": DONT, "description": DONT_MEANS}]
+        req = question(repo, rec, change, "release", entries, text, options, [[NOW, DONT]], refused=refused)
     change.update(state="asked", request=req["id"])
     save(rec)
     roll_up(rec, change, req)
@@ -398,7 +400,7 @@
     if req["status"] != "open" or moved(rec, req):
         return
     carried = {e["sha"] for e in req["release"]["changes"]} - {change["sha"]}
-    outcome = f"Out of date\nThe request for PR #{change['number']} carries it now."
+    outcome = CARRIED.format(n=change["number"])
     for c in rec["changes"]:
         if c is change or c["sha"] not in carried or c["decision"] or c["state"] not in rolled:
             continue
@@ -508,8 +510,7 @@
             text = f"The last release was refused: {refused}. {rec['branch']} is unchanged.\n\n" + text
         options = [{"label": NOW, "description": f"Moves {rec['branch']} to {rec['base']} as of PR "
                                                  f"#{newest['number']}."},
-                   {"label": DONT, "description": "Nothing is released. This request closes and does not come back "
-                                                  "for these changes."}]
+                   {"label": DONT, "description": DONT_MEANS}]
         req = question(repo, rec, newest, "waiting", entries, text, options, [[NOW, DONT]], refused=refused)
     rec.update(standing=req["id"], refused=None)
     save(rec)
@@ -530,6 +531,7 @@
 RELEASING = "🚀 Releasing\n{branch} moves to {base} as of PR #{n}."
 HELD = "⏸ Held for later\nIt waits with the other held changes."
 NOT_RELEASED = "Not released\nIt closes. A later release carries these too."
+CARRIED = "Out of date\nThe request for PR #{n} carries it now."
 
 
 def end(rid, outcome):
@@ -547,6 +549,46 @@
     standing(repo, rec)
 
 
+def remember(rec, req):
+    """Keep the commits a Don't release answer was shown, so decline can finish after a crash with no request to read.
+    The caller saves. ponytail: never pruned, a few commit ids for each answer; rebind empties it."""
+    rec["declined"] = sorted({*rec.get("declined", ()), *(e["sha"] for e in req["release"]["changes"])})
+
+
+def tapped_now(rec, rid):
+    """The commits a Release now tap on the request `rid` was shown, while its settle step has not acted on it: empty
+    with no such tap. Any other answer releases nothing, so it does not stop a Don't release."""
+    req, value = answered(rid)
+    return {e["sha"] for e in req["release"]["changes"]} if value == NOW and not moved(rec, req) else set()
+
+
+def decline(rec, change):
+    """Finish a saved Don't release on an asked change's own request: that change, and each waiting change the request
+    listed, is unreleased, so no request asks about them again. A Release now tap that reached an older request first
+    (an asked change's own, or the standing one) stands: what that request showed is left to settle_asked or
+    settle_standing. Replayed after a crash from the record alone."""
+    end(change["request"], NOT_RELEASED)
+    outcome, listed = CARRIED.format(n=change["number"]), set(rec["declined"])
+    if rec["standing"] and {c["sha"] for c in rec["changes"] if c["state"] == "held"} <= listed:
+        closed(rec["standing"], outcome)  # closed first, so no tap can land after the next line; settle_standing clears it
+    going = tapped_now(rec, rec["standing"]) if rec["standing"] else set()
+    for c in rec["changes"]:
+        if c is change or c["sha"] not in listed or c["decision"] or c["state"] not in ("asked", "held"):
+            continue
+        if c["state"] == "held" and c["sha"] in going:
+            continue
+        if c["state"] == "asked" and c["request"]:
+            closed(c["request"], outcome)
+            if tapped_now(rec, c["request"]):
+                continue
+            end(c["request"], outcome)  # another answer reached it first: it releases nothing either
+        c.update(state="unreleased", request=None)
+    change.update(state="unreleased", decision=None)
+    if all(c["state"] != "held" for c in rec["changes"]):
+        rec["refused"] = None  # as standing() does when nothing is held: the next request does not say an old refusal
+    save(rec)
+
+
 def settle_asked(repo, rec, change):
     """Act on the answer to one change's request. Each answer is saved as `decision` before it is performed."""
     releasing = RELEASING.format(branch=rec["branch"], base=rec["base"], n=change["number"])
@@ -556,7 +598,7 @@
     req, value = answered(change["request"])
     if req is not None and value is None:
         return
-    if value == NOW and moved(rec, req):
+    if value in (NOW, DONT) and moved(rec, req):
         decisions.transition(req["id"], ("answered",), "done", outcome=f"Out of date\n{rec['branch']} is the deploy "
                                                                        "branch now. A new request follows.")
         change.update(state="merged", request=None)
@@ -565,14 +607,19 @@
         change["decision"] = "release"
         save(rec)
         end(req["id"], releasing)
-    elif value == LATER:
+    elif value == DONT:
+        change["decision"] = "dont"
+        remember(rec, req)
+        save(rec)
+        decline(rec, change)
+    elif value == LATER:  # a request made before Don't release was on both requests
         change["decision"] = "hold"
         save(rec)
         hold(repo, rec, change)
     else:
         if req is not None:
             decisions.transition(req["id"], ("answered",), "done",
-                                 outcome="Not understood\nTap Release now or Hold for later.")
+                                 outcome=f"Not understood\nTap {' or '.join(req['choices'][0])}.")
         change.update(state="merged", request=None)
         save(rec)
 
@@ -854,18 +901,18 @@
 
 
 def rebind(rec, branch):
-    """The deploy branch configured now. When it changed, a saved release decision and a move a crash cut short were
-    approved for the old one and move nothing: an asked change is asked again, a held one waits for the standing
-    request made for the new branch. The record's branch is the one every saved decision was made for."""
+    """The deploy branch configured now. When it changed, a saved decision (Release now or Don't release) and a move a
+    crash cut short were made for the old one and do nothing: an asked change is asked again, a held one waits for the
+    standing request made for the new branch. The record's branch is the one every saved decision was made for."""
     if rec["branch"] and rec["branch"] != branch:
         for c in rec["changes"]:
-            if c["decision"] == "release":
+            if c["decision"] in ("release", "dont"):
                 c["decision"] = None
                 if c["state"] == "asked":
                     if c["request"]:
                         stale(c["request"], f"Out of date\n{branch} is the deploy branch now. A new request follows.")
                     c.update(state="merged", request=None)
-        rec.update(moving=None, branch=branch)
+        rec.update(moving=None, branch=branch, declined=[])
         save(rec)
     rec["branch"] = branch
 
@@ -894,6 +941,8 @@
             for change in rec["changes"]:
                 if change["decision"] == "hold":
                     hold(repo, rec, change)
+                elif change["decision"] == "dont":
+                    decline(rec, change)
             discover(repo, rec)
             for change in rec["changes"]:
                 if change["state"] == "asked" and change["decision"] in (None, "release"):
~~~~

~~~~diff
--- a/engine/muster/states.py
+++ b/engine/muster/states.py
@@ -135,7 +135,7 @@
     ("merging", "finished", "A Merge tap its refusal check stopped (the pull request closed, its head moved, a draft), or a recover that cannot read GitHub. After: the build request failed, and no fresh card follows."),
     ("merging", "finished-skipped", "The same, for a run whose human skipped work (issue #492): the stored state follows the records."),
     ("merged", "releasing", "Release now. The commit's CI run passed (issue #379); the move is a fast-forward."),
-    ("merged", "not-released", "A Don't release tap on the standing request. After: the change is unreleased and no standing request names it."),
+    ("merged", "not-released", "A Don't release tap on a release request that lists the change: its own, a newer change's, or the standing one. After: the change is unreleased and no standing request names it."),
     ("not-released", "releasing", "A later release moved the deploy branch past its commit. After: the change is deploying."),
     ("merged", "gone", "No deploy branch: the cleanup pass, after its quiet time."),
     ("releasing", "live", "The deploy run ended and the live check passed, or there is none."),
~~~~

**Step 4: check.** Run `(cd engine && .venv/bin/ruff check muster tests)`. It must print `All checks passed!`. Then run the
Verify command. Every test must pass.

**Verify:** `grep -q test_dont_release_after_a_merge_closes_it engine/tests/test_release.py && bash scripts/test-engine.sh -n auto tests/test_release.py tests/test_release_tip.py tests/test_cards.py tests/test_state_walk.py tests/test_move_crash_walk.py tests/test_states.py`

## Task 2

**A listed change whose run ends after the no is not asked about**

**Exists because:** a request lists every commit, also one whose run is not done yet. Without this task, that run ends
later, muster enrolls its change as `merged`, and asks again about a change the human already said no to.

**Model:** sonnet

**Files:**
- `engine/muster/release.py`
- `engine/muster/states.py`
- `engine/tests/test_release.py`
- `engine/tests/test_state_walk.py`

**Interfaces:**
- Takes, already in `engine/muster/release.py`: `remember(rec, req)`, which adds the commits a request listed to
  `rec["declined"]`. `settle_asked` calls it for `Don't release`. `rebind` empties the list when the deploy branch changes.
- Takes, already in `engine/tests/test_release.py`: `answer_later(rid)`, which taps `Hold for later` on an old request.
- Takes, already in `engine/tests/test_state_walk.py`: `merged_run(p, tmp_path)`, `next_merge(p, monkeypatch)`, which
  merges another run's pull request and returns its open release request, and `no_release_asked(p)`, which checks that no
  release request is open or comes on the next pass.
- Gives: `take()` sets a `merged` change to `unreleased` when `rec["declined"]` holds its commit.

**Background:** `discover()` enrolls a change when its run is done. `take()` then acts on each `merged` change. The new
check comes after three others, so this order holds:
1. A change that a roll back undid reads rolled back.
2. A change that a release already carried joins that release.
3. When the deploy branch is the base branch, the merge is the release.
4. Only then, a change the human said no to becomes `unreleased`.

The same gap is in the request "Release what is waiting", so `settle_standing` calls `remember` too.

This is a new route from the run state `merged` to `not-released`, with no tap of its own. A state rule in this repository
ships with a walk that drives each route through real code. So this task adds that walk, and the move's text in
`engine/muster/states.py` names the route.

**Rules for this task:** Apply each diff below exactly. Its lines are the complete change. Run the engine tests only with
`bash scripts/test-engine.sh <files>`: it runs inside `engine/`, so its paths start at `tests/`. Never run pytest from the
repository root. Do not change `docs/decisions/`. The `grep` in a Verify command only checks that the new tests exist.

**Step 1: write the tests.** Apply these diffs.

~~~~diff
--- a/engine/tests/test_release.py
+++ b/engine/tests/test_release.py
@@ -2984,3 +2984,46 @@
     release.releases()
     assert (changes()[7]["state"], changes()[9]["state"]) == ("unreleased", "asked")
     assert [r["id"] for r in opened()] == [second]
+
+
+@pytest.mark.parametrize("ask", ["release", "waiting"])
+def test_a_listed_change_whose_run_ends_after_dont_release_is_not_asked_about(shipped, ask):
+    shipped.merge(7, "Export CSV")  # merged first; its run is not done yet
+    rid = merged_and_asked(shipped, "t_2", 9, "Import CSV")
+    if ask == "waiting":
+        answer_later(rid)
+        release.releases()
+        rid = release.load("o/r")["standing"]
+    assert decisions.load(rid)["release"]["ask"] == ask
+    assert [e["sha"] for e in decisions.load(rid)["release"]["changes"]] == ["c7", "c9"]
+    answer(rid, release.DONT)
+    release.releases()
+    finished(shipped, "t_1", 7)
+    release.releases()
+    assert changes()[7]["state"] == changes()[9]["state"] == "unreleased" and opened() == []
+    answer(merged_and_asked(shipped, "t_3", 11, "Search"), release.NOW)
+    release.releases()
+    assert [changes()[n]["state"] for n in (7, 9, 11)] == ["deploying"] * 3
+
+
+def test_a_listed_change_whose_run_ends_after_a_later_release_joins_that_release(shipped):
+    shipped.merge(7, "Export CSV")
+    answer(merged_and_asked(shipped, "t_2", 9, "Import CSV"), release.DONT)
+    release.releases()
+    answer(merged_and_asked(shipped, "t_3", 11, "Search"), release.NOW)
+    release.releases()
+    finished(shipped, "t_1", 7)
+    release.releases()
+    assert changes()[7]["state"] == "deploying" and "t_1" in release.load("o/r")["deploy"]["cards"]
+
+
+def test_a_listed_change_whose_run_ends_after_the_deploy_branch_changed_is_asked_about(shipped):
+    shipped.branches["staging"] = ["c0"]
+    shipped.merge(7, "Export CSV")
+    answer(merged_and_asked(shipped, "t_2", 9, "Import CSV"), release.DONT)
+    release.releases()
+    config.settings.update(deploy_branch=["o/r=staging"])
+    finished(shipped, "t_1", 7)
+    release.releases()
+    assert changes()[7]["state"] == "asked"
+    assert decisions.load(changes()[7]["request"])["release"]["branch"] == "staging"
~~~~

~~~~diff
--- a/engine/tests/test_state_walk.py
+++ b/engine/tests/test_state_walk.py
@@ -835,6 +835,27 @@
     no_release_asked(rship)
 
 
+@walks("merged", "not-released")
+@pytest.mark.parametrize("standing", [False, True])
+def test_merged_to_not_released_when_the_run_is_enrolled_after_the_answer(rship, tmp_path, monkeypatch, standing):
+    """No tap moves it: the answer named its commit before the release pass knew the run, so take() moves it."""
+    merged_run(rship, tmp_path)
+    unread = rship["gh"].prs.pop(PR)  # GitHub does not give its pull request yet, so the pass does not enroll it
+    rid = next_merge(rship, monkeypatch)["id"]
+    if standing:
+        rship["gh"].untested.add("c2")
+        decisions.transition(rid, ("open",), "answered", answer={"q": release.NOW})
+        release.releases()  # refused: the standing request lists the commit too
+        rid = release.load("o/r")["standing"]
+    decisions.transition(rid, ("open",), "answered", answer={"q": release.DONT})
+    release.releases()
+    assert release.of(rship["card"]) is None and state_of(rship["card"]) == "merged"
+    rship["gh"].prs[PR] = unread
+    release.releases()
+    assert release.of(rship["card"])["state"] == "unreleased" and state_of(rship["card"]) == "not-released"
+    no_release_asked(rship)
+
+
 @walks("not-released", "releasing")
 def test_not_released_to_releasing(rship, tmp_path, monkeypatch):
     not_released_run(rship, tmp_path)
~~~~

**Step 2: see them fail.** Run the Verify command. Both cases of
`test_a_listed_change_whose_run_ends_after_dont_release_is_not_asked_about` must fail, and both cases of
`test_merged_to_not_released_when_the_run_is_enrolled_after_the_answer`. The other two new tests pass already. They hold
the order above and the branch change.

**Step 3: change the engine.** Apply these diffs.

~~~~diff
--- a/engine/muster/release.py
+++ b/engine/muster/release.py
@@ -550,8 +550,8 @@
 
 
 def remember(rec, req):
-    """Keep the commits a Don't release answer was shown, so decline can finish after a crash with no request to read.
-    The caller saves. ponytail: never pruned, a few commit ids for each answer; rebind empties it."""
+    """Keep the commits a Don't release answer was shown: a change whose run ends after the answer is not asked about
+    again (take). The caller saves. ponytail: never pruned, a few commit ids for each answer; rebind empties it."""
     rec["declined"] = sorted({*rec.get("declined", ()), *(e["sha"] for e in req["release"]["changes"])})
 
 
@@ -644,6 +644,7 @@
         for c in rec["changes"]:  # every held change: a newer standing request replaces this one, so the human saw them all
             if c["state"] == "held":
                 c.update(state="unreleased", decision=None)
+        remember(rec, req)
         save(rec)  # saved before the request ends: a replay after a crash finds nothing held and ends it the same way
         decisions.transition(req["id"], ("answered",), "done", outcome=NOT_RELEASED)
         rec["standing"] = None
@@ -992,7 +993,15 @@
             status, gained, _ = waiting(repo, rec["deploy"]["sha"], newest["sha"])
             shas = made_by(repo, rec, going, gained) if status == "ahead" else shas
         begin_deploy(repo, rec, newest["sha"], shas)
-    elif rule == "by-itself":
+        return
+    for change in fresh:
+        if change["sha"] in rec.get("declined", ()):  # its run ended after a Don't release on a request that listed it
+            change["state"] = "unreleased"
+            save(rec)
+    fresh = [c for c in fresh if c["state"] == "merged"]
+    if not fresh:
+        return
+    if rule == "by-itself":
         move(repo, rec, fresh[-1])
     else:  # the newest first: its request carries the older ones (roll_up), which then need none
         for change in reversed(fresh):
~~~~

~~~~diff
--- a/engine/muster/states.py
+++ b/engine/muster/states.py
@@ -135,7 +135,7 @@
     ("merging", "finished", "A Merge tap its refusal check stopped (the pull request closed, its head moved, a draft), or a recover that cannot read GitHub. After: the build request failed, and no fresh card follows."),
     ("merging", "finished-skipped", "The same, for a run whose human skipped work (issue #492): the stored state follows the records."),
     ("merged", "releasing", "Release now. The commit's CI run passed (issue #379); the move is a fast-forward."),
-    ("merged", "not-released", "A Don't release tap on a release request that lists the change: its own, a newer change's, or the standing one. After: the change is unreleased and no standing request names it."),
+    ("merged", "not-released", "A Don't release tap on a release request that lists the change: its own, a newer change's, or the standing one. Or the release pass, with no tap, for a change enrolled after such a tap named its commit. After: the change is unreleased and no standing request names it."),
     ("not-released", "releasing", "A later release moved the deploy branch past its commit. After: the change is deploying."),
     ("merged", "gone", "No deploy branch: the cleanup pass, after its quiet time."),
     ("releasing", "live", "The deploy run ended and the live check passed, or there is none."),
~~~~

**Step 4: check.** Run `(cd engine && .venv/bin/ruff check muster tests)`. It must print `All checks passed!`. Then run the
Verify command. Every test must pass.

**Verify:** `grep -q test_a_listed_change_whose_run_ends_after_dont_release engine/tests/test_release.py && grep -q test_merged_to_not_released_when_the_run_is_enrolled engine/tests/test_state_walk.py && bash scripts/test-engine.sh -n auto tests/test_release.py tests/test_release_tip.py tests/test_state_walk.py tests/test_move_crash_walk.py tests/test_states.py`

## Task 3

**Say it in the manual, the skill and the glossary**

**Exists because:** the manual, the README, the surfaces page and the coordinate skill tell people and agents to expect `Hold for later`,
which no new request offers.

**Model:** haiku

**Files:**
- `README.md`
- `GLOSSARY.md`
- `docs/muster/setup.md`
- `docs/muster/reference.md`
- `docs/surfaces.md`
- `engine/skills/coordinate/SKILL.md`, and its copy `skills/coordinate/SKILL.md`
- `engine/tests/test_config.py`
- `herdr/mods/forge/model.test.js`

**Interfaces:** takes nothing from code and gives nothing to code. The words must match the engine: both Release requests
offer `Release now` and `Don't release`. The release record has a key `declined`.

**Rules for this task:** Apply each diff below exactly. Its lines are the complete change. Run the engine tests only with
`bash scripts/test-engine.sh <files>`: it runs inside `engine/`, so its paths start at `tests/`. Never run pytest from the
repository root. Do not change `docs/decisions/`. The `grep` in a Verify command only checks that the new tests exist.

**Step 1: change the two tests.** Apply these diffs.

~~~~diff
--- a/engine/tests/test_config.py
+++ b/engine/tests/test_config.py
@@ -385,6 +385,6 @@
     section = page.split(heading, 1)[1].split("\n## ", 1)[0]
     for key in config.REPO_KEYS:
         assert f"\x60{key}\x60" in section
-    for words in ("LIVE_SHA", "Release now", "Hold for later"):
+    for words in ("LIVE_SHA", "Release now", "Don't release"):
         assert words in section
     assert not re.search(r"supervised|walled|sandboxed|ad[ -]hoc", section, re.IGNORECASE)
~~~~

~~~~diff
--- a/herdr/mods/forge/model.test.js
+++ b/herdr/mods/forge/model.test.js
@@ -1015,7 +1015,7 @@
   assert.equal(confirmOf(build, 1, { base: "main" }), null);
   assert.equal(confirmOf({ ...build, release: { ask: "merge", branch: "main" } }, 0, { base: "main" }), "Merge now, as it stands? main deploys: the deploy starts.");
   assert.equal(confirmOf({ ...build, release: { ask: "merge", branch: "production" } }, 0, { base: "main" }), "Merge now, as it stands? Nothing is deployed until it is released to production.");
-  const rel = { kind: "question", actions: null, choices: [["Release now", "Hold for later"]], release: { ask: "release", branch: "production", changes: [{}, {}, {}] } };
+  const rel = { kind: "question", actions: null, choices: [["Release now", "Don't release"]], release: { ask: "release", branch: "production", changes: [{}, {}, {}] } };
   assert.equal(confirmOf(rel, 0, null), "Release now? This moves production and starts the deploy. It releases 3 changes.");
   assert.equal(confirmOf(rel, 1, null), null);
   assert.equal(confirmOf({ kind: "question", actions: null, choices: [["Roll back", "Fix it", "Leave it"]], release: { ask: "not-live", branch: "production" } }, 0, null), "Roll back now? What that release carried is reverted, and production moves again.");
~~~~

**Step 2: see the check fail.** Run the Verify command. The tests in it pass already. Its last part, the `grep`, must print
lines with `Hold for later` from the docs, so the command fails.

**Step 3: change the docs.** Apply these diffs.

~~~~diff
--- a/docs/muster/setup.md
+++ b/docs/muster/setup.md
@@ -400,16 +400,19 @@
 `release_rule` decides what happens after a merge. `by-itself` releases each merged change at once, and `never` stops
 at the merge. With `ask-me` there are two requests:
 
-- **One change.** A merged piece of work asks `Release now` or `Hold for later`. Its request lists every change it
+- **One change.** A merged piece of work asks `Release now` or `Don't release`. Its request lists every change it
   would release. Only one release request is open at a time for a repository and its deploy branch. When work merges
   while a request is open, the new request lists the older changes too. The older requests close as `Out of date`,
   and those changes wait as held. A tap on a closed request releases nothing.
-- **Release what is waiting.** Held changes collect into one standing request that lists them, with two choices,
-  `Release now` and `Don't release`. `Don't release` closes it for those changes: nothing comes back until the next
-  merge, whose request lists them too. Muster replaces it when the list changes. While a newer change's request is open,
+- **Release what is waiting.** When a release is refused, its changes wait as held. They collect into one standing
+  request that lists them, with the same two choices. Muster replaces it when the list changes. While a newer change's request is open,
   there is no standing request: that request lists the held changes too. A tap on "Release what is waiting" releases
   exactly the change it named, and what was merged before it, never anything newer.
 
+`Don't release` means the same on both. It closes the request for every change it lists, and no other request follows.
+A listed change whose run ends after your answer is not asked about either. The next merge's request lists those changes
+too, and a later release carries them.
+
 Only work merged after the rules were first read is asked about. Work merged outside the engine gets no request of
 its own: it rides along with the next release and is named in its list.
 
~~~~

~~~~diff
--- a/docs/muster/reference.md
+++ b/docs/muster/reference.md
@@ -243,7 +243,8 @@
 A repo that names a deploy branch has one record, `<data dir>/release/<owner>__<name>.json`. Its keys are `repo`,
 `branch` (the deploy branch), `base`, `since` (when the rules were first read), `live` (the last commit checked live),
 `standing` (the request for held changes), `moving` (a branch move under way), `deploy` (the last release and how it
-ended), `refused` (why the last move was refused) and `changes`, plus `reverted` and `reverts` after a roll back. Each
+ended), `refused` (why the last move was refused) and `changes`, plus `declined` (the commits a Don't release answer
+was shown, emptied when the deploy branch changes), and `reverted` and `reverts` after a roll back. Each
 change has a `state`: `merged`, `asked`, `held`, `unreleased` (the human tapped Don't release; the next release
 carries it), `deploying`, `live`, `released` (no live check), `not-live`, `rolled-back`, `never` (this repo does not
 release it) or `closed` (the run ended with nothing merged to release).
@@ -444,8 +445,8 @@
 | Header | When | Answer | What it does |
 |---|---|---|---|
 | `Release` | A change merged and `release_rule` is `ask-me` | `Release now` | Fast-forwards the deploy branch to that change's merge commit, releasing everything merged before it |
-| | | `Hold for later` | Releases nothing. The change, and the changes the request lists, join the standing request |
-| `Release` | Changes are held ("Release what is waiting") | `Release now` | Releases up to the newest change the request names |
+| | | `Don't release` | Releases nothing. The request closes, and no request follows for the changes it lists. A later release carries them. A request made by an older muster shows `Hold for later` instead: its changes join the standing request |
+| `Release` | Changes are held, for example after a refused release ("Release what is waiting") | `Release now` | Releases up to the newest change the request names |
 | | | `Don't release` | Releases nothing. The request closes and does not come back for those changes. A later release carries them |
 | `Root cause` | The debugger found why a release is not live | `Roll back` | The third choice, listed first, while that release can still be rolled back: reverts it, then releases and checks the revert. Nothing is built |
 | | | `Fix it`, or a typed note | Plans and builds a fix from the root cause |
~~~~

~~~~diff
--- a/README.md
+++ b/README.md
@@ -48,7 +48,7 @@
 
 Home also shows the backlog of the repo whose space it is open in; the repo's name in that line is a menu that shows another repo's backlog. The backlog opens as a window over Home, as Start work does. Every view paints from its last result at once and refreshes behind it. Home lists every repo behind an open space or a `~/.herdr/worktrees` entry; to keep a repo on Home with neither, add its path to `~/.config/herdr-app/forge-repos` (one per line, `#` comments, `~` allowed).
 
-When muster, the engine that runs the sandboxed runs, is set up on a machine (`muster` on PATH with `~/.muster/config.toml`, the Hermes plugin, or both), Home also reads `muster status --json` and `hermes muster status --json` there once a minute. A run you started shows on its track's row as "sandboxed run", with its step and state. When it waits on you it moves to Needs you, and **Answer** opens its question, permission prompt or review with the choices as buttons and a field for a typed note. Merge asks first. In a repo that sets release rules, merged work shows under Needs you with **Release now** and **Hold for later**, and held work collects into one row, Release what is waiting. A row under Done this week then says whether the work is live. A labelled issue that needs a design shows under Needs you with **Write the design**, which opens your agent on it. When you approve the design, the agent offers to start a run for it. Work started through Hermes is read-only here: answer in your chat channel or in the agent's tab. **Start work** and a draft's button then ask "Where does it work?". Full access: an agent works in a tab with your tools and your logins, as before. Sandboxed: it has a copy of the code and nothing else, works by itself, and messages you when it has a question or the work is ready. A run starts from an approved design, a plan, or your brief and a test command. It is offered for an agent kind that has locked-in roles, which is Claude Code and Codex today. The answer picked first is the repo's `build-with:` line in `.claude/dev-loop.md`. After a run starts the draft files it took leave the main checkout. Without muster none of this appears.
+When muster, the engine that runs the sandboxed runs, is set up on a machine (`muster` on PATH with `~/.muster/config.toml`, the Hermes plugin, or both), Home also reads `muster status --json` and `hermes muster status --json` there once a minute. A run you started shows on its track's row as "sandboxed run", with its step and state. When it waits on you it moves to Needs you, and **Answer** opens its question, permission prompt or review with the choices as buttons and a field for a typed note. Merge asks first. In a repo that sets release rules, merged work shows under Needs you with **Release now** and **Don't release**, and work a refused release left waiting collects into one row, Release what is waiting. A row under Done this week then says whether the work is live. A labelled issue that needs a design shows under Needs you with **Write the design**, which opens your agent on it. When you approve the design, the agent offers to start a run for it. Work started through Hermes is read-only here: answer in your chat channel or in the agent's tab. **Start work** and a draft's button then ask "Where does it work?". Full access: an agent works in a tab with your tools and your logins, as before. Sandboxed: it has a copy of the code and nothing else, works by itself, and messages you when it has a question or the work is ready. A run starts from an approved design, a plan, or your brief and a test command. It is offered for an agent kind that has locked-in roles, which is Claude Code and Codex today. The answer picked first is the repo's `build-with:` line in `.claude/dev-loop.md`. After a run starts the draft files it took leave the main checkout. Without muster none of this appears.
 
 Install it with `bash scripts/install-herdr-mod.sh`. It symlinks `herdr/mods/forge` into `~/.config/herdr-app/mods/forge`, adds ⌘⇧H (Home), ⌘⇧N (Start work) and ⌘⇧J (track pane) to `keys.json` without replacing a binding you already have, and prints the command to hide the old docked block. To go back to the docked sidebar, run the script from a checkout of the older version, and run `herdr-app do layout.show '{"id":"<id>"}'`.
 
~~~~

~~~~diff
--- a/GLOSSARY.md
+++ b/GLOSSARY.md
@@ -48,7 +48,7 @@
 - revising: a send-back reached the agent and no new head was reviewed yet.
 - merging: the engine is merging the pull request.
 - merged: GitHub merged the pull request and it is not released yet.
-- not-released: the human tapped Don't release on the held changes; nobody acts next, and the next release carries it.
+- not-released: the human tapped Don't release on a request that lists the change; nobody acts next, and the next release carries it.
 - releasing: the deploy branch moved and muster follows the deploy.
 - live: the release reached the installs.
 - not-live: the deploy or the live check failed.
~~~~

~~~~diff
--- a/engine/skills/coordinate/SKILL.md
+++ b/engine/skills/coordinate/SKILL.md
@@ -97,7 +97,7 @@
 
 **Run the whole suite first.** A sandboxed run checks each task with the test files its plan names, inside the lock. A caller in a file no task named is not run. Before you record `--choice merge` for a sandboxed run, run the repository's whole test suite on the pull request's head, outside the lock, and say in the review file that you did and what it printed.
 
-**Release is the human's answer.** After a merge the human may get a request with "Release now" and "Hold for later". Held work collects into one request, "Release what is waiting". Its choices are "Release now" and "Don't release". "Don't release" closes it and releases nothing: those changes show `release.state` `unreleased`, and a later release carries them. Releasing one change releases everything merged before it, and the request lists those changes. Never answer these requests. If the human asks what is waiting, read `release` on each run in `muster status --json` and the open requests, and tell them in a sentence or two.
+**Release is the human's answer.** After a merge the human may get a request with "Release now" and "Don't release". Work that a refused release left waiting collects into one request, "Release what is waiting", with the same two choices. "Don't release" closes the request and releases nothing, and no other request follows for the changes it lists: those changes show `release.state` `unreleased`, and a later release carries them. Releasing one change releases everything merged before it, and the request lists those changes. Never answer these requests. If the human asks what is waiting, read `release` on each run in `muster status --json` and the open requests, and tell them in a sentence or two.
 
 **After a release, code follows the deploy and runs the live check.** Say "live" only for a run whose `release.state` is `live`. `released` means released and not checked live. It does not say that a deploy ran: say "deployed" only when the notice says the deploy passed. `deploying` means not known yet. A wake whose line starts `✅ Live`, `✅ Merged by itself`, `✅ PR #`, `↩️ Rolled back` or `⚠️` is a notice: tell the human in one sentence what it says, and do nothing else. A `⚠️` notice can say that a release is not live, that a pull request was not merged by itself and waits for their tap, or that a roll back stopped.
 
~~~~

~~~~diff
--- a/docs/surfaces.md
+++ b/docs/surfaces.md
@@ -77,7 +77,7 @@
 when you leave, and messages you when it has a question and when the work is ready to look at. Each step is
 tested and checked by a second agent before the next one starts.
 
-A surface that cannot start a sandboxed run does not draw that answer, and a surface that can only start a sandboxed run does not ask. Labels, options, cards and chat text say "Full access", "Sandboxed", "sandboxed run", "shut in", "locked in", "by itself", "Release now", "Hold for later" and "live", and never name the engine. Command lines, code and this page may name it.
+A surface that cannot start a sandboxed run does not draw that answer, and a surface that can only start a sandboxed run does not ask. Labels, options, cards and chat text say "Full access", "Sandboxed", "sandboxed run", "shut in", "locked in", "by itself", "Release now", "Don't release" and "live", and never name the engine. Command lines, code and this page may name it.
 
 ## The three shapes
 
~~~~

**Step 4: copy the skill.** Run `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`. The two files must be
equal.

**Step 5: check.** Run the Verify command. `docs/muster/reference.md` keeps one mention of `Hold for later`, for requests
made by an older muster. That is correct.

**Verify:** `bash scripts/test-engine.sh tests/test_config.py tests/test_surfaces_doc.py && bash hooks/standards.test.sh && bash hooks/glossary.test.sh && node --test herdr/mods/forge/model.test.js && ! grep -n "Hold for later" README.md docs/surfaces.md docs/muster/setup.md skills/coordinate/SKILL.md engine/skills/coordinate/SKILL.md engine/tests/test_config.py herdr/mods/forge/model.test.js`

## Not in this plan

- **Removing `Hold for later` from the code.** The design keeps it for requests that are already open.
- **The words "held for later" on a change that waits.** That state still exists, so its words stay.

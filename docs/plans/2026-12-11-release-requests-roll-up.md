# Plan: one open Release request for each repo and deploy branch (#519)

**Goal:** A merge in an "ask me" repo no longer adds one more open Release request. The newest request lists every
waiting change. It closes the older asked requests and the standing request as out of date, and those changes wait
as held. A tap on a closed request releases nothing. A tap that reached an older request before it closed releases
only what that request showed.

**Design:** `docs/decisions/2026-12-11-release-requests-roll-up.md`

**Branch:** `fix/release-requests-roll-up`

**Verify the whole feature:** `scripts/test-engine.sh tests/test_release.py tests/test_release_tip.py tests/test_cards.py tests/test_state_walk.py tests/test_moves_requests.py`

## Why this code, and no package

- **Must it exist?** Yes. `engine/muster/release.py` `ask()` makes one request per change. Nothing closes the older
  ones (root cause in the design). Eight merges gave eight open rows.
- **Does it exist already?** Partly, and the plan reuses it. `standing()` already ends the request it replaces with
  `decisions.transition(..., "stale")` (`engine/muster/release.py:392`). `answered()` (line 231) reads a request's
  status. `moved()` (line 381) says a request is for an old deploy branch. `found()` (line 320) adopts a request made
  before a crash. The "Out of date" outcome text is the one `settle_asked` and `settle_standing` already use. A tap on a
  stale request is refused by `decisions.answer_part` ("closed"), so it releases nothing with no new code.
- **A package?** No. This is muster's own request bookkeeping. No library knows these records. No new dependency.
- **The UI?** No change. `herdr/mods/forge/model.js` draws one row for each open request. With one open request it
  draws one row. The design says to fix it at the source.
- **Read and followed:** `docs/decisions/2026-12-08-release-dont-release.md` (point 3: the next merge's request lists
  unreleased changes; that stays true). `docs/learnings.md`, release-dont-release: a change to request text names
  `tests/test_cards.py`, so it is in every Verify. learnings line 827: a rule put in one caller misses the other, so
  the standing-request gate lives in one function, `wanted()`, that both callers use. learnings line 779: hold back
  only on live statuses, so `carrier()` reads only open or answered requests.
- **Checked before writing this plan:** the code in Task 1 was run on a copy of `engine/`. All 299 tests in the five
  Verify files pass with it. The whole engine suite passes, apart from 13 tests in `tests/test_config.py`,
  `tests/test_prompts.py` and `tests/test_surfaces_doc.py` that read files outside `engine/`. 16 of the new or changed
  tests fail on `main`. The two tests for a standing request that rolls up an asked one, and for the pass order, also
  fail with the plan's first version of the code.

## Task 1

**Roll older Release requests into the newest one**

**Exists because:** without it, each merge adds one more open Release request, and a held change keeps its standing
request open beside a newer asked one (#519).

**Model:** `sonnet`

**Files:**
- `engine/muster/release.py` (change)
- `engine/tests/test_release.py` (change and add tests)
- `engine/tests/test_release_tip.py` (change one test)

**Interfaces:**
- New in `release.py`: `said(rec, entries)`, `closed(rid, outcome)`, `roll_up(rec, change, req, rolled=...)`,
  `roll_ups(rec)`, `carrier(rec, sha, standing=True)`, `wanted(rec)`, `outdated(rec)`, `take(repo, rec)`.
- `question()` takes a new keyword `refused=None`. When it is set, the request gets a top-level field `"refused"`.
  When it is not set, the request is the same as today, so the golden cards in `tests/test_cards.py` do not change.
- `releases()` keeps every step it has, in this order: settle the taps, `decided()`, then `take()` (the part of the
  pass that acts on fresh merged changes, moved out unchanged apart from the ask order), then `roll_ups(rec)`, then
  the standing request check, which now uses `outdated(rec)`. `take()` asks about the newest fresh change first.
- No change to `engine/muster/states.py`. `asked` and `held` both read the change fact `waiting`
  (`states.CHANGE`), so a change that moves from `asked` to `held` moves no run state.

**The rules this task builds:**
1. One open release request for each repo and deploy branch. When `ask()` makes or adopts the request for a change,
   `roll_up()` reads the request's own list (`req["release"]["changes"]`). Every other change on that list, in state
   `merged` or `asked` and with no saved decision, becomes `held` with `request=None`. Its open request ends `stale`
   with the outcome `Out of date\nThe request for PR #<n> carries it now.`. The standing request ends the same way when
   the new request lists every held change. Then `rec["standing"]` is `None`.
2. Close only from `open` (`closed()`). A request that a tap has already answered is left alone, and the change stays
   `asked` (or `rec["standing"]` stays). The next pass's `settle_asked` or `settle_standing` acts on the tap. That tap
   releases only what its request showed (`upto()` stops at its change).
3. No standing request while an asked change's own request (open or tapped, for the deploy branch configured now)
   lists the newest held change. `wanted()` is `newest_held()` with that gate. `standing()` and the pass's check
   (`outdated()`) both use it. While that gate holds, `outdated()` is False, so the pass never replaces a standing
   request that a tap reached first: `settle_standing` acts on that tap on the next pass.
4. In one pass, ask about the newest fresh change first. Its request lists the older fresh ones, so they become held
   and get no request of their own. A fresh change still `merged` after that (a same-second tie the list did not
   hold) is asked next, and its request rolls up the others.
5. A change enrolled late, whose commit an open request already lists (`carrier()`), gets no request. It becomes
   `held`.
6. A crash between saving the new request and closing the old ones is finished on the next pass by `roll_ups(rec)`.
   It rolls up only `asked` changes, never `merged` ones, because the pass may still join or undo a merged change.
   It looks at every open release request: each asked change's own request and the standing request. The newest of
   them (by the `merged_at` of the change it names) rolls up the rest.
7. A standing request is a release request too. When `standing()` makes or adopts one, it calls `roll_up()` with
   `rolled=("asked",)`. So an older asked change whose request it lists waits as held, and its request ends as out of
   date. Example: a crash left requests for PR #7 and PR #9 open, and the human taps Hold for later on #9. The
   standing request for #9 lists #7 too, so #7's request closes and one request stays open.
8. The pass asks about fresh changes before it checks the standing request. A request made in this pass can carry
   the held changes. So the pass never makes a standing request that the same pass then closes. Example: #7 is held,
   and the human types a reply that is not a choice on #9's request. `settle_asked` puts #9 back to `merged`. The
   pass asks about #9 again, and that request lists #7. No standing request is made.
9. A refusal is never lost. Today the standing request says "The last release was refused: …". Now the asked
   request can be the one request, so:
   - the standing request keeps the refusal it said on the request (`refused=` in `question()`);
   - a new asked request says the saved refusal (`rec["refused"]`), or the one the standing request it replaces said
     (`said()`). Then `roll_up()` clears `rec["refused"]`;
   - while `wanted()` holds the standing request back, `standing()` keeps `rec["refused"]` (if anything is held), so
     the next request says it;
   - `begin_deploy()` clears `rec["refused"]`. After a release, "The last release was refused" is no longer true.

### Steps, test first

**Step 1: change the tests that check the old behavior, on purpose.**

In `engine/tests/test_release.py`:

a. In `test_hold_for_later_collects_into_one_standing_request`, replace this line:

```python
    assert old["status"] == "stale" and old["outcome"].startswith("Superseded")
```

with:

```python
    assert old["status"] == "stale" and old["outcome"].startswith("Out of date")  # PR #9's request carried it
```

b. Replace all of `test_a_prompt_typed_in_the_pane_leaves_release_requests_open` with:

```python
def test_a_prompt_typed_in_the_pane_leaves_release_requests_open(shipped):
    held(shipped, "t_1", 7)
    standing = release.load("o/r")["standing"]
    bridge.settle("t_1", {"hook_event_name": "UserPromptSubmit"})
    release.releases()
    assert decisions.load(standing)["status"] == "open" and release.load("o/r")["standing"] == standing
    asked = merged_and_asked(shipped, "t_2", 9, "Import CSV")
    for card in ("t_1", "t_2"):
        bridge.settle(card, {"hook_event_name": "UserPromptSubmit"})
    release.releases()
    assert decisions.load(asked)["status"] == "open" and changes()[9]["request"] == asked
    assert [r["id"] for r in opened()] == [asked]
```

c. In `test_release_now_moves_the_branch_and_closes_what_it_covered`, replace:

```python
    req = decisions.load(standing)
    assert req["status"] == "stale" and "Released with PR #9" in req["outcome"]
```

with:

```python
    req = decisions.load(standing)
    assert req["status"] == "stale" and req["outcome"].startswith("Out of date")  # PR #9's request carried it
```

d. Replace all of `test_a_change_merged_in_the_same_second_is_carried_only_when_the_move_carried_its_commit`
(today at line 1162) with this. The old test tapped #7's request after #9 was asked. That request is now closed. The
new test taps #7 while #9 is enrolled but not yet asked, and keeps the same-second check:

```python
def test_a_change_merged_in_the_same_second_is_carried_only_when_the_move_carried_its_commit(shipped):
    # #519: once #9 is asked, #7's request is closed, so #7 is tapped while #9 is enrolled and not yet asked
    first = merged_and_asked(shipped, "t_1", 7)
    finished(shipped, "t_2", 9, "Import CSV")
    shipped.merge(9, "Import CSV")
    rec = release.load("o/r")  # a merge queue ties: GitHub's mergedAt has second resolution
    rec["changes"][0]["merged_at"] = shipped.prs["https://github.com/o/r/pull/9"]["mergedAt"]
    release.save(rec)
    answer(first, release.NOW)
    release.releases()
    assert [argv for argv, _ in patches(shipped)] == [patch_to("c7")]
    assert shipped.branches["production"] == ["c0", "c7"]
    assert (changes()[7]["state"], changes()[9]["state"]) == ("deploying", "asked")
    assert changes()[9]["merged_at"] == changes()[7]["merged_at"]
    assert release.load("o/r")["deploy"]["cards"] == ["t_1"]
    assert [r["id"] for r in opened()] == [changes()[9]["request"]]
```

e. In `test_a_compare_that_fails_refuses_the_release_and_says_why`, replace everything from the line after
`shipped.merge(9, "Import CSV")` to the end of the test with:

```python
    release.releases()
    assert patches(shipped) == [] and (changes()[7]["state"], changes()[7]["decision"]) == ("held", None)
    [req] = opened()  # #519: #9's request carries #7, so it is the one request, and it says the refusal
    assert req["id"] == changes()[9]["request"] and release.load("o/r")["standing"] is None
    assert req["questions"][0]["text"].startswith("The last release was refused: GitHub did not compare production "
                                                  "with main for c7 (gh: Not Found (HTTP 404)). production is unchanged.")
    assert release.load("o/r")["refused"] is None
    release.releases()
    assert patches(shipped) == [] and changes()[7]["state"] == "held" and [r["id"] for r in opened()] == [req["id"]]
```

In `engine/tests/test_release_tip.py`, in `test_two_releases_under_one_pushed_commit_stay_two_releases`, replace the
lines from `first = merged_and_asked(deploying, "t_7", 7)` to the first `answer(second, release.NOW)` with:

```python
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
```

The rest of that test stays. `finished` is already imported there.

**Step 2: add the new tests.** In `engine/tests/test_release.py`, put this block just above `def lost_move(`. The first
two tests are the two cases from the debugger's `test_roll_up.py`, made real:

```python
# -- one release request for a repo and its deploy branch (#519) ---------------------------------------------------


def releases_open():
    return [r for r in opened() if r.get("release") and r["release"].get("ask") in ("release", "waiting")]


def test_two_unanswered_merges_leave_one_release_request(shipped):
    first = merged_and_asked(shipped, "t_1", 7, "Export CSV")
    merged_and_asked(shipped, "t_2", 9, "Import CSV")
    release.releases()  # a later pass makes no second one
    [req] = releases_open()
    assert (req["run_card"], [e["sha"] for e in req["release"]["changes"]]) == ("t_2", ["c7", "c9"])
    old = decisions.load(first)
    assert old["status"] == "stale" and old["outcome"] == "Out of date\nThe request for PR #9 carries it now."
    assert (changes()[7]["state"], changes()[7]["request"]) == ("held", None)
    assert release.load("o/r")["standing"] is None


def test_a_held_change_and_a_new_merge_leave_one_release_request(shipped):
    held(shipped, "t_1", 7)  # Hold for later: the standing request carries c7
    standing = release.load("o/r")["standing"]
    merged_and_asked(shipped, "t_2", 9, "Import CSV")
    [req] = releases_open()
    assert req["run_card"] == "t_2"
    assert decisions.load(standing)["status"] == "stale" and release.load("o/r")["standing"] is None
    release.releases()
    assert [r["id"] for r in releases_open()] == [req["id"]]


def test_two_merges_in_one_pass_ask_only_about_the_newest(shipped):
    for card, number in (("t_1", 7), ("t_2", 9)):
        finished(shipped, card, number)
        shipped.merge(number, f"Change {number}")
    release.releases()
    [req] = releases_open()
    assert req["run_card"] == "t_2" and decisions.for_run_card("t_1", "question") == []
    assert (changes()[7]["state"], changes()[9]["state"]) == ("held", "asked")


def test_release_now_on_the_rolled_up_request_releases_all_it_listed(shipped):
    merged_and_asked(shipped, "t_1", 7)
    answer(merged_and_asked(shipped, "t_2", 9, "Import CSV"), release.NOW)
    release.releases()
    assert [argv for argv, _ in patches(shipped)] == [patch_to("c9")]
    assert (changes()[7]["state"], changes()[9]["state"]) == ("deploying", "deploying") and opened() == []


def test_hold_for_later_on_the_rolled_up_request_makes_one_standing_request_for_both(shipped):
    merged_and_asked(shipped, "t_1", 7)
    answer(merged_and_asked(shipped, "t_2", 9, "Import CSV"), release.LATER)
    release.releases()
    [req] = releases_open()
    assert req["id"] == release.load("o/r")["standing"] and req["release"]["sha"] == "c9"
    assert [e["sha"] for e in req["release"]["changes"]] == ["c7", "c9"]


def test_a_tap_on_a_closed_older_request_releases_nothing(shipped):
    first = merged_and_asked(shipped, "t_1", 7)
    merged_and_asked(shipped, "t_2", 9, "Import CSV")
    _, taken = decisions.transition(first, ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    assert taken is False and patches(shipped) == [] and decisions.load(first)["status"] == "stale"
    assert (changes()[7]["state"], changes()[7]["decision"]) == ("held", None)


def test_a_tap_that_reached_the_older_request_first_releases_only_what_it_showed(shipped, monkeypatch):
    first = merged_and_asked(shipped, "t_1", 7)
    answer(first, release.NOW)
    settle = release.settle_asked
    monkeypatch.setattr(release, "settle_asked", lambda repo, rec, change: None)  # the tap lands after its settle step
    merged_and_asked(shipped, "t_2", 9, "Import CSV")
    assert decisions.load(first)["status"] == "answered" and changes()[7]["state"] == "asked"
    monkeypatch.setattr(release, "settle_asked", settle)
    release.releases()
    assert [argv for argv, _ in patches(shipped)] == [patch_to("c7")]
    assert (changes()[7]["state"], changes()[9]["state"]) == ("deploying", "asked")
    assert [r["id"] for r in releases_open()] == [changes()[9]["request"]]


def test_a_tap_that_reached_the_standing_request_first_releases_only_what_it_showed(shipped, monkeypatch):
    held(shipped, "t_1", 7)
    standing = release.load("o/r")["standing"]
    answer(standing, release.NOW)
    settle = release.settle_standing
    monkeypatch.setattr(release, "settle_standing", lambda repo, rec: None)  # the tap lands after its settle step
    merged_and_asked(shipped, "t_2", 9, "Import CSV")
    assert decisions.load(standing)["status"] == "answered" and release.load("o/r")["standing"] == standing
    monkeypatch.setattr(release, "settle_standing", settle)
    release.releases()
    assert [argv for argv, _ in patches(shipped)] == [patch_to("c7")]
    assert (changes()[7]["state"], changes()[9]["state"]) == ("deploying", "asked")
    assert [r["id"] for r in releases_open()] == [changes()[9]["request"]]


@pytest.mark.parametrize("said", [release.LATER, release.NOW])
def test_a_refusal_while_a_newer_request_is_open_is_said_once_and_never_after_a_release(shipped, monkeypatch, said):
    first = merged_and_asked(shipped, "t_1", 7)
    answer(first, release.NOW)
    settle = release.settle_asked
    monkeypatch.setattr(release, "settle_asked", lambda repo, rec, change: None)  # the tap lands after its settle step
    second = merged_and_asked(shipped, "t_2", 9, "Import CSV")
    monkeypatch.setattr(release, "settle_asked", settle)
    shipped.branches["production"] = ["c0", "hotfix"]
    release.releases()  # #7's tap is refused while #9's request is the open one
    assert patches(shipped) == [] and changes()[7]["state"] == "held"
    assert [r["id"] for r in releases_open()] == [second] and release.load("o/r")["standing"] is None
    assert release.load("o/r")["refused"] == "production has commits main does not"
    shipped.branches["production"] = ["c0"]
    answer(second, said)
    release.releases()
    assert release.load("o/r")["refused"] is None
    if said == release.LATER:
        assert standing_text().startswith("The last release was refused: production has commits main does not.")
    else:
        assert [argv for argv, _ in patches(shipped)] == [patch_to("c9")] and changes()[7]["state"] == "deploying"


def test_a_roll_up_a_crash_cut_short_is_finished_on_the_next_pass(shipped, monkeypatch):
    first = merged_and_asked(shipped, "t_1", 7)
    roll_up = release.roll_up
    monkeypatch.setattr(release, "roll_up", lambda *a, **kw: None)  # the crash: #9's request saved, nothing closed
    merged_and_asked(shipped, "t_2", 9, "Import CSV")
    assert len(releases_open()) == 2
    monkeypatch.setattr(release, "roll_up", roll_up)
    release.releases()
    assert [r["run_card"] for r in releases_open()] == ["t_2"] and decisions.load(first)["status"] == "stale"


def test_a_change_enrolled_late_that_the_open_request_lists_gets_no_request(shipped):
    shipped.merge(7, "Export CSV")  # merged first, its run not done yet
    rid = merged_and_asked(shipped, "t_2", 9, "Import CSV")
    assert [e["sha"] for e in decisions.load(rid)["release"]["changes"]] == ["c7", "c9"]
    finished(shipped, "t_1", 7)
    release.releases()
    assert [r["run_card"] for r in releases_open()] == ["t_2"]
    assert (changes()[7]["state"], changes()[7]["request"]) == ("held", None)


def test_hold_for_later_on_the_newer_of_two_open_requests_closes_the_older(shipped, monkeypatch):
    first = merged_and_asked(shipped, "t_1", 7)
    roll_up = release.roll_up
    monkeypatch.setattr(release, "roll_up", lambda *a, **kw: None)  # the crash: #9's request saved, nothing closed
    second = merged_and_asked(shipped, "t_2", 9, "Import CSV")
    monkeypatch.setattr(release, "roll_up", roll_up)
    answer(second, release.LATER)  # tapped before a pass finished the roll up
    release.releases()
    [req] = releases_open()
    assert req["id"] == release.load("o/r")["standing"] and [e["sha"] for e in req["release"]["changes"]] == ["c7", "c9"]
    old = decisions.load(first)
    assert old["status"] == "stale" and old["outcome"] == "Out of date\nThe request for PR #9 carries it now."
    assert (changes()[7]["state"], changes()[9]["state"]) == ("held", "held")
    release.releases()
    assert [r["id"] for r in releases_open()] == [req["id"]]


def test_a_reply_not_understood_on_the_one_request_makes_no_standing_request_on_the_way(shipped):
    held(shipped, "t_1", 7)
    asked = merged_and_asked(shipped, "t_2", 9, "Import CSV")
    answer(asked, "Maybe next week")
    release.releases()
    assert decisions.load(asked)["outcome"].startswith("Not understood")
    [req] = releases_open()
    assert req["run_card"] == "t_2" and req["id"] != asked and release.load("o/r")["standing"] is None
    standings = [r for r in decisions.for_run_card("t_1", "question") if r["release"]["ask"] == "waiting"]
    assert len(standings) == 1  # only the one made when #7 was held: none was made and closed in this pass
```

Run `scripts/test-engine.sh tests/test_release.py tests/test_release_tip.py`. On `main`, 16 tests fail. The tap-first
tests and the rewritten same-second and tip tests pass on `main` too. They guard what must not change.

**Step 3: the code.** All edits are in `engine/muster/release.py`.

a. Replace `question()` with:

```python
def question(repo, rec, change, ask, entries, text, options, choices, header=HEADER, branch=None, sha=None,
             refused=None):
    """A held question on the change's card. `branch` and `sha` default to the deploy branch and the change's commit.
    `refused`: the refusal its text says, kept on the request so a request that replaces it says it too (roll_up)."""
    return decisions.create(
        "question", change["card"], held=True, wait=None,
        run={"repo": repo, "pane": None, "kind": "adhoc", "branch": change["run_branch"], "title": change["title"]},
        release={"ask": ask, "repo": repo, "branch": branch or rec["branch"], "sha": sha or change["sha"],
                 "changes": entries},
        questions=[{"text": text, "header": header, "multi": False, "options": options}], choices=choices,
        **({"refused": refused} if refused else {}))
```

b. Replace `ask()` with this, and put the four new functions right after it:

```python
def ask(repo, rec, change):
    """Ask whether to release this one change now, naming everything else the release would carry. The request is
    the one open release request for the repo and its deploy branch (roll_up)."""
    req = found(change["card"], "release", change["sha"])
    if req is None and carrier(rec, change["sha"]):  # enrolled late: a request the human has already lists it
        change.update(state="held", request=None)
        save(rec)
        return
    if req is None:
        _, commits, _ = waiting(repo, rec["branch"], change["sha"])
        entries = named(rec, commits)
        n, base, branch = change["number"], rec["base"], rec["branch"]
        text = f"PR #{n} is merged into {base}. Release it to {branch} now?"
        others = [e for e in entries if e["sha"] != change["sha"]]
        if others:
            text += (f"\n\nReleasing it also releases {len(others)} earlier change{'s' * (len(others) != 1)} that "
                     f"{'are' if len(others) != 1 else 'is'} merged and not released yet:\n{lines(others)}")
        refused = said(rec, entries)
        if refused:
            text = f"The last release was refused: {refused}. {branch} is unchanged.\n\n" + text
        checked = " and is checked live" if config.repo_value("live_check", repo) else ""
        options = [{"label": NOW,
                    "description": f"Moves {branch} to {base} as of PR #{n}. The deploy starts{checked}."},
                   {"label": LATER, "description": "Nothing is released. It waits with the other held changes."}]
        req = question(repo, rec, change, "release", entries, text, options, [[NOW, LATER]], refused=refused)
    change.update(state="asked", request=req["id"])
    save(rec)
    roll_up(rec, change, req)


def said(rec, entries):
    """The refusal a new asked request must say: one saved and not said yet, or the one the open standing request said
    when this request carries every held change, so roll_up closes that one."""
    if rec.get("refused"):
        return rec["refused"]
    req, value = answered(rec["standing"]) if rec["standing"] else (None, None)
    carried = {e["sha"] for e in entries}
    held = {c["sha"] for c in rec["changes"] if c["state"] == "held"}
    return req.get("refused") if req and value is None and held <= carried else None


def closed(rid, outcome):
    """End an open request as stale with `outcome`: True once it can no longer be tapped (ended now, ended before, or
    gone). False while a tap on it waits for its settle step, which acts on exactly what it showed."""
    try:
        req, ok = decisions.transition(rid, ("open",), "stale", outcome=outcome)
    except (FileNotFoundError, TypeError):
        return True
    return ok or req["status"] != "answered"


def roll_up(rec, change, req, rolled=("merged", "asked")):
    """Keep one open release request for the repo and its deploy branch: `req`, the request just made or adopted for
    `change`. Every other waiting change its list carries waits as held, with no request of its own: an older asked
    change's request and the standing request end as out of date, the way standing() ends the one it replaces. A tap
    that reached one of them first is left to settle_asked or settle_standing, and releases what it showed. `rolled`:
    the states a carried change may be in to be rolled up; ask() rolls up the merged changes the pass asks about,
    roll_ups only asked ones (a merged change it meets may still be joined or undone)."""
    if req["status"] != "open" or moved(rec, req):
        return
    carried = {e["sha"] for e in req["release"]["changes"]} - {change["sha"]}
    outcome = f"Out of date\nThe request for PR #{change['number']} carries it now."
    for c in rec["changes"]:
        if c is change or c["sha"] not in carried or c["decision"] or c["state"] not in rolled:
            continue
        if c["state"] == "asked" and c["request"] and not closed(c["request"], outcome):
            continue
        c.update(state="held", request=None)
    held = {c["sha"] for c in rec["changes"] if c["state"] == "held"}
    if rec["standing"] not in (None, req["id"]) and held <= carried and closed(rec["standing"], outcome):
        rec["standing"] = None  # never req itself: standing() rolls up from the standing request too
    if rec.get("refused") and req.get("refused") == rec["refused"]:
        rec["refused"] = None  # req says it
    save(rec)


def roll_ups(rec):
    """Finish a roll_up a crash or a waiting tap cut short: the newest open release request, an asked change's own or
    the standing request, rolls up the asked changes it lists."""
    asking = [(c, c["request"]) for c in rec["changes"] if c["state"] == "asked" and c["request"]]
    req, _ = answered(rec["standing"]) if rec["standing"] else (None, None)
    newest = req and next((c for c in rec["changes"] if c["sha"] == req["release"]["sha"]), None)
    if newest:
        asking.append((newest, rec["standing"]))
    for change, rid in sorted(asking, key=lambda n: n[0]["merged_at"] or "", reverse=True):
        req, value = answered(rid)
        if req is not None and value is None:
            roll_up(rec, change, req, rolled=("asked",))
            return
```

c. Put these three functions right after `newest_held()`:

```python
def carrier(rec, sha, standing=True):
    """The release request, open or tapped, for the deploy branch configured now, whose list already holds `sha`: an
    asked change's own request, or (with `standing`) the standing request. None when none does."""
    rids = [c["request"] for c in rec["changes"] if c["state"] == "asked" and c["request"]]
    for rid in rids + ([rec["standing"]] if standing and rec["standing"] else []):
        req, _ = answered(rid)
        if req and not moved(rec, req) and sha in {e["sha"] for e in req["release"]["changes"]}:
            return req
    return None


def wanted(rec):
    """The held change a standing request must name now: newest_held, or None while an asked change's own request
    carries it (roll_up: that one is the release request)."""
    newest = newest_held(rec)
    return None if newest is None or carrier(rec, newest["sha"], standing=False) else newest


def outdated(rec):
    """True when the standing request must be made again: it does not name what wanted() names. Never while an asked
    change's own request carries the held changes: roll_up closes an open standing request, and a tap on it is
    settled on the next pass, releasing only what it showed."""
    newest = wanted(rec)
    if newest is None and newest_held(rec) is not None:
        return False
    return shown(rec) != (newest or {}).get("sha")
```

d. In `standing()`, replace:

```python
    newest = newest_held(rec)
    if newest is None:
        rec.update(standing=None, refused=None)
        save(rec)
        return
```

with:

```python
    newest = wanted(rec)
    if newest is None:
        # a refusal waits for the standing request made after the asked one is answered, while anything is held
        rec.update(standing=None, refused=refused if newest_held(rec) else None)
        save(rec)
        return
```

In the same function, replace
`req = question(repo, rec, newest, "waiting", entries, text, options, [[NOW, DONT]])` with
`req = question(repo, rec, newest, "waiting", entries, text, options, [[NOW, DONT]], refused=refused)`.

Then replace the last two lines of the function:

```python
    rec.update(standing=req["id"], refused=None)
    save(rec)
```

with:

```python
    rec.update(standing=req["id"], refused=None)
    save(rec)
    roll_up(rec, newest, req, rolled=("asked",))  # an older asked change it lists waits as held, with this request
```

e. In `begin_deploy()`, replace the line `rec["moving"] = None` (just before its `save(rec)` near the end) with:

```python
    rec.update(moving=None, refused=None)  # a release moved the branch: an older refusal is no longer news
```

f. In `releases()`, replace everything from the line `            if rec["standing"]:` (the one just before
`settle_standing(repo, rec)`) to the end of the function, its `except` clause included, with the code below. The
part of the pass that acts on fresh merged changes moves, unchanged, into the new function `take()`. Each `continue`
in it becomes `return`. The one change in it is the ask order at its end. The standing request check moves after
`take()`, so a request made by an ask in this pass is seen (rule 8):

```python
            if rec["standing"]:
                settle_standing(repo, rec)
            decided(repo, rec)  # a decision saved above, or before a crash, moves in this pass
            take(repo, rec)
            roll_ups(rec)
            if outdated(rec):  # after the asks: a request made in this pass may carry the held changes
                standing(repo, rec)  # one a failed call or a crash did not make, or made before the held list changed
        except Exception as caught:  # noqa: BLE001 - one repo must not stop another
            runs.log(f"release {repo}: {caught!r}")


def take(repo, rec):
    """Act on each merged change with no decision yet, by the repo's release rule: never, joined to the deploy that
    carried it, undone by a roll back, deployed (the deploy branch is the base), released by itself, or asked about."""
    rule = config.repo_value("release_rule", repo) or "ask-me"
    fresh = sorted((c for c in rec["changes"] if c["state"] == "merged" and not c["decision"]),
                   key=lambda c: c["merged_at"] or "")
    if not fresh:
        return
    if rule == "never":
        for change in fresh:
            change["state"] = "never"
        save(rec)
        return
    for change in fresh:
        if change["sha"] in rec.get("reverted", ()):
            undone(rec, change)
        elif carried(repo, rec, change):
            join(repo, rec, change)
    fresh = [c for c in fresh if c["state"] == "merged"]
    if not fresh:
        return
    if rec["branch"] == rec["base"]:  # the merge is the release
        if busy(rec):  # a roll back in progress: they wait for a later pass
            return
        newest = fresh[-1]
        # every merged commit is on the branch: a tie is carried. After a release, the deploy carries the commits the
        # branch gained since that the carried changes made, so a roll back reverts all of a rebase merge and none of
        # what people merged and deployed by their own push
        going = upto(rec, newest, [c["sha"] for c in rec["changes"]])
        shas = [c["sha"] for c in going]
        if rec["deploy"]:
            status, gained, _ = waiting(repo, rec["deploy"]["sha"], newest["sha"])
            shas = made_by(repo, rec, going, gained) if status == "ahead" else shas
        begin_deploy(repo, rec, newest["sha"], shas)
    elif rule == "by-itself":
        move(repo, rec, fresh[-1])
    else:  # the newest first: its request carries the older ones (roll_up), which then need none
        for change in reversed(fresh):
            if change["state"] == "merged":
                ask(repo, rec, change)
```

Put nothing between `releases()` and `take()`: `take()` comes right after `releases()`, before `made_by()`.

**Step 4:** run the Verify. Then run the whole engine suite once with `scripts/test-engine.sh -n auto` (learnings:
a release change once broke a test in a file no task named). `tests/test_state_walk.py` and
`tests/test_moves_requests.py` drive the pass through real code. They must pass unchanged.

**Verify:** `scripts/test-engine.sh tests/test_release.py tests/test_release_tip.py tests/test_cards.py tests/test_state_walk.py tests/test_moves_requests.py`

## Task 2

**Say in the muster docs that one Release request is open at a time**

**Exists because:** `docs/muster/setup.md` and `docs/muster/reference.md` say that each merged change asks, and that
the standing request says why a release was refused. After Task 1 both are wrong, and a person who reads them looks
for requests that are no longer there.

**Model:** `haiku`

**Files:** `docs/muster/setup.md`, `docs/muster/reference.md`. No code. Interfaces: none. It describes Task 1's
behavior.

### Steps

1. In `docs/muster/setup.md`, under "With `ask-me` there are two requests:", replace the bullet that starts with
   `- **One change.**` (one line) with:

```markdown
- **One change.** A merged piece of work asks `Release now` or `Hold for later`. Its request lists every change it
  would release. Only one release request is open at a time for a repository and its deploy branch. When work merges
  while a request is open, the new request lists the older changes too. The older requests close as `Out of date`,
  and those changes wait as held. A tap on a closed request releases nothing.
```

2. In the same file, in the bullet `- **Release what is waiting.**`, after the sentence
   "Muster replaces it when the list changes.", add: "While a newer change's request is open, there is no standing
   request: that request lists the held changes too."

3. In the same file, in the section on a roll back in flight, the bullet `- **It is not the base branch.**` is two
   lines. Keep its first line as it is. Replace its second line, which is exactly
   `  standing request says why.`, with exactly `  next release request says why.` (two spaces first). The first
   line already ends with `and the`, so the sentence now reads "is held, and the next release request says why."

4. In `docs/muster/reference.md`, under `### Release requests`, after the paragraph that ends "for the rules behind
   them.", add this paragraph:

```markdown
Only one release request is open at a time for a repository and its deploy branch. A newer merge's request lists the
older and held changes. Their requests close as `Out of date`, and a tap on a closed request releases nothing.
```

5. In the same table, change the `Hold for later` row's "What it does" cell to: "Releases nothing. The change, and the
   changes the request lists, join the standing request".

**Verify:** `grep -q "Only one release request is open at a time" docs/muster/setup.md && grep -q "Only one release request is open at a time" docs/muster/reference.md && grep -q "^  next release request says why\.$" docs/muster/setup.md`

## Not in this plan

- `skills/coordinate/SKILL.md` (and its copy `engine/skills/coordinate/SKILL.md`). Its words stay true: held work
  collects into one request, and the coordinator never answers release requests. No edit is needed.
- Home (`herdr/mods/forge/model.js`). It draws one row for each open request. One open request gives one row. The
  design puts the fix in the engine.

# Review cards end with the run: implementation plan

**Goal:** a review card ends when its run ends or a newer commit takes its place, an old request and a revision end when they must, and the advice to merge is not shown while a check of the pull request failed. This fixes #434, #408, #409 and #437.

**Design:** `docs/decisions/2026-12-11-review-cards-end-with-the-run.md`

**Branch:** `fix/review-cards-end-with-the-run`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_review_end.py tests/test_state_walk.py tests/test_cleanup.py tests/test_inbox.py tests/test_runs.py tests/test_outside_push.py tests/test_revision_retry.py tests/test_moves_requests.py tests/test_progress.py tests/test_release.py tests/test_decisions.py tests/test_status.py tests/test_slack.py tests/test_gateway.py tests/test_channels.py tests/test_channel_host.py tests/test_outside.py`

**How this plan was checked:** all six tasks were built in order in a scratch copy. After each task its Verify command passed, and with the new tests but without that task's code it failed. The whole-feature command passed (1555 tests, 150 seconds). The whole engine suite passed on the result (4235 passed, 418 skipped, 2 expected failures, 9 minutes). The sandbox hides Hermes, so CI is the check with Hermes.

## Why this code, and not something else

**Does it need to exist?** Yes. No code archives a review card today. `inbox.reviews` (`engine/muster/inbox.py`) hides one only when a build request has the same commit, so a merged or archived run leaves its card on the list for good.

**Does something already do it?** The parts do, and the plan uses them:

- `core.kanban("archive", …)` archives a card on both backends (Hermes and files).
- `status.cards(comments=False)` (`engine/muster/status.py`) reads every live card with its key on both backends.
- `states.move` with its effects saves a step and tries it again after a failure.
- `cards.post` (`engine/muster/cards.py`) finds the card of an existing key, so a repeat posts nothing new.
- `decisions.checks_of` holds the last reading of the checks.

What was missing is the few lines that join them. I read those files, plus `decisions.py`, `cleanup.py`, `progress.py`, `gateway.py`, `adhoc.py`, `conflicts.py`, `channels/` and both Homes' code (`home/page.js`, `herdr/mods/forge/model.js`). The standard library and the installed packages have nothing for this: it is muster's own board and state. I did not search outside the repository: the work has no network, and no outside package can know these keys.

**Options compared for #434:**

| Option | Result |
|---|---|
| **The archive as an effect, added inside `states.move`** (chosen) | One place. Covers callers that name no effects (a hand archive) and runs with no stored state. A failure is tried again. |
| Each caller of a move names the effect | More than one place to keep right, and a new caller can forget it, which is today's fault. |
| Only a pass that looks for old cards | The card stays until the pass runs, and a merged run's card is still not archived, so the pass needs its own rule for "ended". |
| `inbox.reviews` hides the card | The card stays on the board, and each reader of the board needs the same filter. |

A small pass is still added in `cleanup` for two cases that make no move: a run with no stored state that a person archived, and cards left over from before this fix.

**Cost to own:** no new dependency, record or state, and no lockfile change. The new code is two effects, one board helper, one clean-up pass, one test for a failed check and the functions that word the advice.

## What this plan follows

- `docs/decisions/2026-12-10-one-stored-run-state.md`: every effect is `checked` or `once`, and a move that fails is finished by the flush.
- `docs/decisions/2026-12-08-why-carries-the-check-result.md`: the status line already names the failed check; only the advice before it changes.
- `docs/decisions/2026-12-02-rereview-outside-push.md`: a push from outside gets a review card, and the open request is what makes the next check try again.
- `docs/learnings.md`: "Before a plan adds a board read to the flush, name how the flush tests' fake board answers it" (Task 1 does). "A walk enters where the engine enters" and a changed move ships with its walk (Tasks 2, 3 and 4). An archived card frees its key, so the card of the current commit is never archived (Tasks 1 and 3).

## Where each part of the design is

| Design | Task |
|---|---|
| #434, and note (2): runs with no stored state | 2 (a run that ends), 3 (a newer commit) |
| Note (1): compare only the commit part of the key | 1 |
| #408, note (3) | 3 |
| #409, note (5): a run stored as `asking` | 4 |
| #437, note (4): status line and Home | 5 |
| #437, note (4): Slack | 6 |
| Note (6): a test for each fault, and a walk of each changed move | 2 (`merged`, `gone`), 3 (`recommended` or `revising` to `finished`), 4 (`asking` to `finished`), 5 and 6 (advice; no move) |

Tasks 2 to 5 share `engine/tests/test_review_end.py`, and each adds to it. Each task needs the ones before it.

## Task 1
**A review card can be read by its key and archived by its run**

**Exists because:** #434 needs one place that knows which cards are a run's review cards, and which commit each is for.

**Model:** sonnet

A **review card** is a small board card that wakes the coordinator (the agent that reviews finished work) to review one commit of a run's pull request. Its key is `review:<run card>:<commit>`, or `review:<run card>:<commit>:<cycle>` when the same commit is reviewed once more. It is `done` from the moment it is posted, so only an archive takes it off the list of reviews that wait.

Two faults are in the reader today. `inbox.reviews` takes everything after the run card as the commit, so `<commit>:<cycle>` never equals a request's commit. And nothing can archive a run's review cards.

**Files:** `engine/muster/cards.py`, `engine/muster/inbox.py`, `engine/tests/conftest.py`, `engine/tests/test_runs.py`, `engine/tests/test_inbox.py`.

**Takes:** `status.cards(comments=False)`, a list of live cards, each with `id` and `key`; `core.kanban("archive", <card>)`; a build request's `head` and `cycle`.

**Gives:**
- `cards.review_key(key)` returns `(run card, commit, cycle or None)`, or `None` for any other key.
- `cards.end_reviews(run_card, keep=None)` archives the run's review cards, but not those of the commit `keep`. It is safe to repeat. It raises `core.CommandError` when the board cannot be read.

**Pattern to follow:** `cards.status` in the same file for the board call; the late `from . import …` lines in `engine/muster/effects.py` for imports that would go in a circle.

**Never archive the card of the commit under review.** An archive frees the card's key, so the next check would post the card again. That is why `keep` compares only the commit, and both `<commit>` and `<commit>:<cycle>` stay.

**Rules for this task:** change only the files named here. Add no dependency. Put no AI attribution in the commit (`AGENTS.md`). In a diff below, `-` lines go, `+` lines come, and the other lines show the place. The code is complete: use it as written. Before you commit, run `engine/.venv/bin/ruff check engine/muster engine/tests`; it must print `All checks passed!`.

**Step 1. Give the test board an answer.** Later tasks read the board inside a flush. Most tests have no Hermes database, so that read would raise. The fixture in `conftest.py` makes a board with no database an empty one. The `board` fixture in `test_runs.py` answers from its own cards.

```diff
--- a/engine/tests/conftest.py
+++ b/engine/tests/conftest.py
@@ -121,6 +121,16 @@ def no_checks_on_status(monkeypatch):
     monkeypatch.setattr(decisions, "ASK_GITHUB", False)
 
 
+@pytest.fixture(autouse=True)
+def no_board_database(monkeypatch):
+    """The test world has no Hermes board database: a board with none holds no cards. tests/test_runs.py's board
+    fixture gives its own cards."""
+    from muster import hermes_private
+
+    real = hermes_private.task_rows
+    monkeypatch.setattr(hermes_private, "task_rows", lambda db: real(db) if Path(db).is_file() else [])
+
+
 @pytest.fixture(autouse=True)
 def state_problems(monkeypatch, request):
     """No test gets a notice card from the state sweep: what it would tell lands in the list this yields."""
--- a/engine/tests/test_runs.py
+++ b/engine/tests/test_runs.py
@@ -17,6 +17,7 @@ import muster.claude as claude
 import muster.config as config
 import muster.core as core
 import muster.events as events
+import muster.hermes_private as hermes_private
 import muster.intake as intake
 import muster.launcher as launcher
 import muster.multiplexers as multiplexers
@@ -122,9 +123,16 @@ def board(tmp_path, monkeypatch):
         cards[card] = {"block": "blocked", "archive": "archived", "complete": "done", "unblock": "ready"}[verb]
         return ""
     monkeypatch.setattr(core, "run", fake_run)
+    monkeypatch.setattr(hermes_private, "task_rows", lambda db: board_rows(state))
     return state
 
 
+def board_rows(state):
+    """hermes_private.task_rows over the fake board: (id, title, status, key, block kind) of each card not archived."""
+    keys = {card: key for key, card in state["keys"].items()}
+    return [(c, c, s, keys.get(c), state["kinds"].get(c)) for c, s in state["cards"].items() if s != "archived"]
+
+
 @pytest.fixture
 def run1(board):
     core.save_json(runs.run_dir(CARD) / "run.json", RUN)
```

**Step 2. Write the failing tests** at the end of `engine/tests/test_inbox.py`:

```diff
--- a/engine/tests/test_inbox.py
+++ b/engine/tests/test_inbox.py
@@ -551,3 +551,39 @@ def test_a_finished_debugger_run_is_not_a_build_to_review(home):
     assert inbox.reviews(cards) == []
     record.write_text('{"role": "coder"}')
     assert [r["run_card"] for r in inbox.reviews(cards)] == [made["id"]]
+
+
+def test_a_second_review_of_a_commit_is_listed_until_its_own_cycle_has_a_request(home, capsys):
+    decisions.create("build", "t_1", head="abc123", cycle=1)  # the request that was sent back at this commit
+    made = card("review:t_1:abc123:2", "done")
+    reviews = json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"]
+    assert reviews == [{"kind": "build", "run_card": "t_1", "head": "abc123", "card": made["id"]}]
+    decisions.create("build", "t_1", head="abc123", cycle=2)
+    assert json.loads(run(capsys, "decisions", "list", "--json")[1])["reviews"] == []
+
+
+def test_end_reviews_archives_the_runs_review_cards_but_those_of_one_commit(home):
+    from muster import cards
+
+    keys = ("review:t_1:h1", "review:t_1:h1:2", "review:t_1:h2", "review:t_2:h2", "design:t_1:v1:h2", "review:t_1")
+    ids = {key: card(key, "done")["id"] for key in keys}
+
+    def left():
+        return {key for key, id_ in ids.items() if cards.status(id_) != "archived"}
+    cards.end_reviews("t_1", keep="h1")
+    assert left() == set(keys) - {"review:t_1:h2"}  # both cards of h1 stay: only the commit is compared
+    cards.end_reviews("t_1")
+    cards.end_reviews("t_1")  # safe to repeat
+    assert left() == {"review:t_2:h2", "design:t_1:v1:h2", "review:t_1"}
+
+
+def test_end_reviews_says_when_the_board_cannot_be_read(monkeypatch):
+    import sqlite3
+
+    from muster import cards, hermes_private
+
+    def locked(db):
+        raise sqlite3.OperationalError("database is locked")
+    monkeypatch.setattr(hermes_private, "task_rows", locked)
+    with pytest.raises(core.CommandError, match="database is locked"):
+        cards.end_reviews("t_1")
```

Run the Verify command. The three new tests fail: `cards.end_reviews` does not exist, and the listed commit is `abc123:2`.

**Step 3. Write the code.**

```diff
--- a/engine/muster/cards.py
+++ b/engine/muster/cards.py
@@ -2,6 +2,7 @@
 repeat, and lives here only. The wait card (events.open_wait) and a run's own card are not posted here."""
 
 import json
+import sqlite3
 
 from . import conversation, core
 
@@ -13,6 +14,27 @@ PURPOSES = {WAKE: ({"mode": "wake"}, "done"),  # the coordinator alone: the run'
             ASK: ({}, "blocked")}  # the human must act
 
 
+def review_key(key):
+    """(run card, commit, cycle or None) of a review card's key `review:<run card>:<commit>[:<cycle>]`, else None."""
+    parts = (key or "").split(":")
+    return (parts[1], parts[2], parts[3] if len(parts) == 4 else None) if parts[0] == "review" and len(parts) in (3, 4) else None
+
+
+def end_reviews(run_card, keep=None):
+    """Archive the run's review cards, but those of the commit `keep`: only an archive takes one off the list of reviews
+    due (inbox.reviews). Safe to repeat. Raises when the board cannot be read or a card not archived."""
+    from . import status as board  # lazy: status imports this module's neighbours; renamed, status() is a function here
+
+    try:
+        live = board.cards(comments=False)
+    except sqlite3.Error as error:  # Hermes's board file: the callers handle a board that does not answer as this error
+        raise core.CommandError(f"the board could not be read: {error}") from error
+    for c in live:
+        found = review_key(c.get("key"))
+        if found and found[0] == run_card and (keep is None or found[1] != keep):
+            core.kanban("archive", c["id"])
+
+
 def status(card):
     return json.loads(core.kanban("show", card, "--json"))["task"]["status"]
 
--- a/engine/muster/inbox.py
+++ b/engine/muster/inbox.py
@@ -86,6 +86,7 @@ def with_run(entry):
 def reviews(cards):
     """Work the coordinator must review: design versions and finished builds that no request covers yet, and
     labelled issues that wait for a design no run has taken."""
+    from . import cards as cards_  # renamed: the parameter is cards
     from . import intake
 
     every = decisions.read_all(False) + decisions.read_all(True)
@@ -105,11 +106,12 @@ def reviews(cards):
                                 for r in decisions.for_run_card(led, "question"))):
                 found.append({"kind": "design", "run_card": led, "proposal": f"{v}:{sha}", "card": card["id"]})
         elif key.startswith("review:"):
-            parts = key.split(":", 2)
-            if len(parts) < 3:
+            parts = cards_.review_key(key)
+            if parts is None:
                 continue  # a malformed key is skipped, as for design:
-            _, led, head = parts
-            if not any(r.get("run_card") == led and r.get("head") == head for r in builds):
+            led, head, cycle = parts  # a cycle: the commit is reviewed once more, so only that cycle's request covers it
+            if not any(r.get("run_card") == led and r.get("head") == head and cycle in (None, str(r.get("cycle")))
+                       for r in builds):
                 found.append(with_run({"kind": "build", "run_card": led, "head": head, "card": card["id"]}))
         elif key.startswith("design-needed:"):
             led = key.split(":", 1)[1]
```

**Step 4.** Run the Verify command again. All tests pass. Commit.

**Verify:** `bash scripts/test-engine.sh tests/test_inbox.py tests/test_runs.py`

## Task 2
**A run that is merged or archived ends its review cards**

**Exists because:** #434: nothing archives a review card, so a finished run stays on the list of work to review.

**Model:** sonnet

A **review card** is a small board card that wakes the coordinator (the agent that reviews finished work) to review one commit of a run's pull request. Its key is `review:<run card>:<commit>`, or `review:<run card>:<commit>:<cycle>` when the same commit is reviewed once more. It is `done` from the moment it is posted, so only an archive takes it off the list of reviews that wait.

A **move** (`states.move` in `engine/muster/states.py`) changes a run's stored state. It first saves the move, then runs its **effects** (named functions in `engine/muster/effects.py`). When an effect fails, the next flush (the pass that runs each minute) tries it again. So an effect marked `checked` must be safe to run twice. A run with no stored state runs the effects and saves nothing.

**Files:** `engine/muster/effects.py`, `engine/muster/states.py`, `engine/muster/cleanup.py`, `docs/muster/reference.md`, `engine/tests/test_review_end.py` (new), `engine/tests/test_state_walk.py`, `engine/tests/test_cleanup.py`.

**Takes (there already):** `cards.review_key(key)` returns `(run card, commit, cycle or None)` or `None`. `cards.end_reviews(run_card, keep=None)` archives the run's review cards, but not those of the commit `keep`; it is safe to repeat and raises when the board does not answer. The `board` fixture of `tests/test_runs.py` answers `status.cards` from its own cards.

**Gives:** the effect `end_reviews` (it reads `args["keep"]` when given), and `states.ENDS_REVIEWS`, the states that end every review card of a run.

**Pattern to follow:** the effects around `make_request` in `effects.py`; `clear_gone` and `resolve` in `cleanup.py`.

**Why here:**
- The effect is added at the top of `states.move`, before both early returns. So it also runs for a caller that names no effects (`states.outside`, for a run a person archived), for a run with no stored state, and for an issue run with no `run.json`.
- A run with no stored state that a person merges makes no move at all. `cleanup.resolve` handles that merge, so it ends the cards too.
- A run with no stored state that a person archives makes no move either. `end_left_reviews` finds its cards. It also clears the cards left from before this fix. It acts only when the board says `archived`: a run card the board does not know is left alone.

**Rules for this task:** change only the files named here. Add no dependency. Put no AI attribution in the commit (`AGENTS.md`). In a diff below, `-` lines go, `+` lines come, and the other lines show the place. The code is complete: use it as written. Before you commit, run `engine/.venv/bin/ruff check engine/muster engine/tests`; it must print `All checks passed!`.

**Step 1. Write the failing tests.** Make `engine/tests/test_review_end.py`:

```python
"""A review card ends with its run, with a newer commit, and with its revision (#434 #408 #409). Each test drives a real move
through muster's own code, over the fake board and the fake GitHub of tests/test_state_walk.py."""


import muster.cards as cards
import muster.cleanup as cleanup
import muster.core as core
import muster.inbox as inbox
import muster.runs as runs
import muster.states as states
import muster.status as status
from tests.test_pipeline_branch import br  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, pipe  # noqa: F401 - pipe: fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import CARD, board, clone, fire, revised  # noqa: F401 - fixtures, but CARD and fire
from tests.test_state_walk import (  # noqa: F401 - ship: fixture
    finished_run,
    recommend,
    recommend_args,
    run,
    sent_back_run,
    ship,
    state_of,
    stop_hook,
)


def listed(card):
    """The commits `muster status` lists as waiting for a review of this run."""
    return [r["head"] for r in inbox.reviews(status.cards(comments=False)) if r["run_card"] == card and r.get("head")]


def live(b, card):
    """The keys of the run's review cards that are still on the board."""
    return sorted(k for k, c in b["keys"].items() if k.startswith(f"review:{card}:") and b["cards"][c] != "archived")


def outside_push(p, tmp_path):
    """Recommended at h1, then h2 is pushed from outside: the run is finished and h2 waits for its review."""
    finished_run(p)
    req = recommend(p, tmp_path)
    p["gh"].prs[PR]["headRefOid"] = "h2"
    assert inbox.stale(req) and states.stored(p["card"])["name"] == "finished"
    assert listed(p["card"]) == ["h2"]


def merge_by_hand(p):
    from tests.test_github_walk import hand_merge  # lazy: that module imports test_state_walk

    hand_merge(p["gh"])


# -- the run ends ----------------------------------------------------------------------------------------------------

def test_cleanup_archives_the_run_and_its_review_card(ship, tmp_path):
    outside_push(ship, tmp_path)
    cleanup.retire(ship["card"], "worktree gone", f"retired {ship['card']}: worktree gone")
    assert states.stored(ship["card"])["name"] == "gone" and listed(ship["card"]) == []


def test_a_run_archived_by_hand_ends_its_review_card(ship, tmp_path):
    """states.outside asks for the move to gone and names no effect."""
    outside_push(ship, tmp_path)
    core.kanban("archive", ship["card"])
    runs.flush()
    assert states.stored(ship["card"])["name"] == "gone" and listed(ship["card"]) == []


def test_a_merge_at_a_later_commit_ends_the_review_card(ship, tmp_path):
    outside_push(ship, tmp_path)
    ship["gh"].prs[PR]["headRefOid"] = "h3"  # one more push, then a person merges it
    merge_by_hand(ship)
    runs.flush()
    assert state_of(ship["card"]) == "merged" and live(ship["board"], ship["card"]) == []


def test_a_review_card_the_board_kept_is_ended_by_the_next_flush(ship, tmp_path):
    outside_push(ship, tmp_path)
    merge_by_hand(ship)
    ship["board"]["fail"]["archive"] = 1
    states.outside(ship["card"], states.board())
    assert states.stored(ship["card"])["next"]["to"] == "merged"  # saved, not lost
    states.settle(ship["card"], states.board())
    assert states.stored(ship["card"])["name"] == "merged" and live(ship["board"], ship["card"]) == []


def review_card(card, head="h2"):
    return cards.post(cards.WAKE, card, f"review:{card}:{head}", "t", "b", "x")[0]


def test_a_run_with_no_stored_state_ends_its_review_card_when_it_is_retired(revised):
    review_card(CARD)
    review_card("t_other")  # another run's card stays
    assert states.stored(CARD) is None
    assert states.move(CARD, "gone", {"status": "archived"}, ["set_card"]) is None
    assert live(revised, CARD) == [] and live(revised, "t_other") == ["review:t_other:h2"]


def test_an_issue_run_with_no_run_record_ends_its_review_card_too(revised):
    revised["cards"]["t_issue"] = "done"
    review_card("t_issue")
    assert states.move("t_issue", "gone", {"status": "archived"}, ["set_card"]) is None
    assert live(revised, "t_issue") == []


def test_cleanup_ends_the_review_cards_of_a_run_already_archived(revised, capsys):
    """A run with no stored state that the human archived makes no move, and one archived before this fix left its card."""
    review_card(CARD)
    review_card("t_gone")
    revised["cards"]["t_gone"] = "archived"
    review_card("t_unknown")  # the board does not know this run card: never taken for archived
    assert cleanup.end_left_reviews(dry=True) is False and live(revised, "t_gone") == ["review:t_gone:h2"]
    assert cleanup.end_left_reviews(dry=False) is False
    assert live(revised, "t_gone") == [] and len(live(revised, CARD)) == len(live(revised, "t_unknown")) == 1
```

Add this to `engine/tests/test_cleanup.py`:

```diff
--- a/engine/tests/test_cleanup.py
+++ b/engine/tests/test_cleanup.py
@@ -2135,6 +2135,19 @@ def test_a_run_with_no_topic_gets_the_same_handoff_and_its_saved_approvals_end(w
     assert "t_1: work resolved, PR #16 merged; activation" in capsys.readouterr().out
 
 
+def test_a_merge_by_hand_ends_the_review_card_of_a_run_with_no_stored_state(world, monkeypatch):
+    """Such a run makes no move to merged, so the pass that resolves it ends the card (#434)."""
+    import muster.hermes_private as hermes_private
+
+    without_topic(world)
+    world.cards["t_review"] = {"status": "done", "comments": []}
+    keys = {"t_review": "review:t_1:h2"}
+    monkeypatch.setattr(hermes_private, "task_rows", lambda db: [
+        (card, card, c["status"], keys.get(card), None) for card, c in world.cards.items() if c["status"] != "archived"])
+    assert main(["--dry-run"]) == 0 and world.cards["t_review"]["status"] == "done"
+    assert main([]) == 0 and world.cards["t_review"]["status"] == "archived" and world.cards["t_1"]["status"] == "done"
+
+
 def test_a_run_with_no_topic_waits_for_its_release(world, monkeypatch, capsys):
     from muster import progress, release
     without_topic(world)
```

**Step 2. Make every walk check it.** A walk is a test that drives one move through the real code. The new fixture puts an older review card on the board before each walk's move to `merged` or `gone`, and checks after the test that the card is archived. It also fails when such a walk made no such move. The `rship` fixture stops replacing `status.cards`, because the `board` fixture now answers it. The two other replacements must take the `comments` argument.

```diff
--- a/engine/tests/test_state_walk.py
+++ b/engine/tests/test_state_walk.py
@@ -119,6 +119,28 @@ def says(cid, name, row_actor, facts):
     SEEN.add((name, actor))
 
 
+@pytest.fixture(autouse=True)
+def an_old_review_card(request, monkeypatch):
+    """Every walk into a state of states.ENDS_REVIEWS takes a review card of an older commit along: it is on the board just
+    before the move, and archived after it."""
+    if "board" not in request.fixturenames:
+        yield
+        return
+    board_, real, made = request.getfixturevalue("board"), states.move, {}
+
+    def move(card, to, *a, **k):
+        if to in states.ENDS_REVIEWS and card not in made and (states.stored(card) or {}).get("name") != to:
+            made[card] = board_["keys"][f"review:{card}:old"] = f"t_old{len(made)}"
+            board_["cards"][made[card]] = "done"
+        return real(card, to, *a, **k)
+    monkeypatch.setattr(states, "move", move)
+    yield
+    if any(name == request.node.name and b in states.ENDS_REVIEWS for (_, b), name in WALKED.items()):
+        assert made, "the walk made no move that ends review cards"
+    for card, old in made.items():
+        assert board_["cards"][old] == "archived", (card, states.stored(card))
+
+
 def test_every_move_is_walked():
     import re
 
@@ -723,12 +745,10 @@ RUN_DEPLOY = {"repo": "o/r", "branch": "production", "sha": "c1"}
 @pytest.fixture
 def rship(ship, clone, monkeypatch):
     """ship, in a repo that deploys from production and asks before releasing. The run's card is the only run the release
-    pass knows (the board's list of done cards, status.cards, is the fake's); GitHub is FakeGh."""
+    pass knows; GitHub is FakeGh."""
     monkeypatch.setitem(config.settings, "repos", [f"o/r={clone['path']}"])
     monkeypatch.setitem(config.settings, "deploy_branch", ["o/r=production"])
     monkeypatch.setitem(config.settings, "live_check", [f"o/r={CHECK}"])
-    cards = ship["board"]["cards"]
-    monkeypatch.setattr(status, "cards", lambda: [{"id": c, "status": s} for c, s in cards.items() if s != "archived"])
     monkeypatch.setattr(launcher, "base_of", lambda clone, configured=None: ("main", None))
     return ship
 
@@ -805,7 +825,7 @@ def next_merge(p, monkeypatch):
     fix = {"repo": "o/r", "title": "Fix it", "launch": {"base": "main", "branch": "fix/it"}}
     real_records, real_cards = status.records, status.cards
     monkeypatch.setattr(status, "records", lambda: [*real_records(), ("t_fix", fix, None)])
-    monkeypatch.setattr(status, "cards", lambda: [*real_cards(), {"id": "t_fix", "status": "done"}])
+    monkeypatch.setattr(status, "cards", lambda comments=True: [*real_cards(comments), {"id": "t_fix", "status": "done"}])
     progress.touch("t_fix", "launched")
     progress.touch("t_fix", "review", FIX)
     p["gh"].merge(2, "Fix it")
@@ -928,7 +948,7 @@ def test_not_live_to_live(rship, tmp_path, monkeypatch):
     fix = {"repo": "o/r", "title": "Fix it", "launch": {"base": "main", "branch": "fix/it"}}
     real_records, real_cards = status.records, status.cards
     monkeypatch.setattr(status, "records", lambda: [*real_records(), ("t_fix", fix, None)])
-    monkeypatch.setattr(status, "cards", lambda: [*real_cards(), {"id": "t_fix", "status": "done"}])
+    monkeypatch.setattr(status, "cards", lambda comments=True: [*real_cards(comments), {"id": "t_fix", "status": "done"}])
     progress.touch("t_fix", "launched")
     progress.touch("t_fix", "review", FIX)
     rship["gh"].merge(2, "Fix it")
```

Run the Verify command. The new tests fail, and the walks stop on an error, because `states.ENDS_REVIEWS` does not exist yet.

**Step 3. Write the code.**

```diff
--- a/engine/muster/cleanup.py
+++ b/engine/muster/cleanup.py
@@ -86,6 +86,7 @@ import os
 import re
 import shlex
 import shutil
+import sqlite3
 import stat
 import sys
 import time
@@ -1083,6 +1084,7 @@ def resolve(dry):
                 if req["kind"] in ("build", "feedback", "design") and req["status"] == "open":
                     decisions.transition(req["id"], ("open",), "stale",
                                          outcome=f"The work is resolved: PR #{newest['number']} merged")
+            cards.end_reviews(run_card)  # a run with no stored state makes no move to merged, which ends them
             if release.owns(run_card) or release.awaited(run_card, link["repo"]):
                 say(f"{run_card}: PR #{newest['number']} merged; "
                     + ("its topic stays open until its release is settled" if ref is not None
@@ -1253,6 +1255,33 @@ def clear_gone():
             say(f"{folder.name}: row not cleared: {error}")
 
 
+def end_left_reviews(dry):
+    """End the review cards of every run whose run card is archived, however it was: a run with no stored state that the
+    human archived makes no move to gone, and runs archived before that move ended review cards left theirs (#434).
+    True on a failure."""
+    from . import status  # lazy: scaffolding() and coding() have a local of this name
+
+    try:
+        live = status.cards(comments=False)
+    except (*FAILURES, sqlite3.Error) as error:
+        say(f"review cards: the board could not be read: {error}")
+        return True
+    failed, known = False, {c["id"] for c in live}
+    for run_card in sorted({found[0] for c in live if (found := cards.review_key(c.get("key")))} - known):
+        if run_card_status(run_card) != "archived":
+            continue  # unknown to the board: never taken for archived
+        if dry:
+            say(f"{run_card}: would end its review cards: its run card is archived")
+            continue
+        try:
+            cards.end_reviews(run_card)
+            say(f"{run_card}: its review cards ended: its run card is archived")
+        except FAILURES as error:
+            say(f"{run_card}: its review cards are not ended: {error}")
+            failed = True
+    return failed
+
+
 def run_once(dry):
     try:
         old = json.loads(state_path().read_text())
@@ -1282,6 +1311,7 @@ def run_once(dry):
     if not dry:
         clear_gone()
     failed = settle(dry) or failed
+    failed = end_left_reviews(dry) or failed  # last: after the runs this pass archived
     try:
         state_path().parent.mkdir(parents=True, exist_ok=True)
         tmp = state_path().with_suffix(".tmp")
--- a/engine/muster/effects.py
+++ b/engine/muster/effects.py
@@ -85,6 +85,14 @@ def make_request(card, args, n):
         save_step(card, {"patch": {args["save_as"]: req["id"]}}, n)
 
 
+@effect("checked")
+def end_reviews(card, args, n):
+    """Archive the run's review cards, but those of the commit args["keep"] when given (cards.end_reviews)."""
+    from . import cards  # lazy: see the module docstring
+
+    cards.end_reviews(card, args.get("keep"))
+
+
 @effect("checked")
 def note_merged(card, args, n):
     """A pull request merged outside muster, recorded where states.build_fact reads it: each open or answered build
--- a/engine/muster/states.py
+++ b/engine/muster/states.py
@@ -585,6 +585,9 @@ def start(card, run):
     return {**run, "state": {"name": "launching", "since": time.time(), "count": 0, "next": None}}
 
 
+ENDS_REVIEWS = ("merged", "gone")  # a move to one of these ends every review card of the run: nothing is left to review (#434)
+
+
 def legal(name, to):
     return any(row[:2] in ((name, to), ("any", to)) for row in MOVES) or (name, to) in DIFFERS_MOVES
 
@@ -595,6 +598,8 @@ def move(card, to, args=None, effects=(), wait=0):
     no stored state (its effects ran, nothing recorded). Raises launcher.LaunchFailure when the lock stays busy."""
     from . import runs  # lazy: see told_path
 
+    if to in ENDS_REVIEWS:  # here, not in each caller: one that names no effect ends them too, and a run with no stored state
+        effects = [*effects, "end_reviews"]
     if not (runs.run_dir(card) / "run.json").is_file():  # no lock: launch_lock would make the folder
         for name in effects:
             EFFECTS[name][1](card, args or {}, 0)
```

**Step 4. Say it in the reference.**

```diff
--- a/docs/muster/reference.md
+++ b/docs/muster/reference.md
@@ -463,6 +463,7 @@ Each run is tracked on Muster's Hermes kanban board.
   `muster links: {...}` comment names the issue, pane and worktree.
 - **Wait card:** opened each time the agent waits for you, archived once you answer.
 - **Review cards:** wake your Hermes agent, one per design version and one per revised pull request head.
+  The card of a pull request head ends (it is archived) when its run is merged or archived.
 - **Cleanup warnings:** see [cleanup](#cleanup).
 - **Activate cards:** one per merged commit with something left to activate; see
   [activation after merge](#activation-after-merge).
@@ -492,6 +493,7 @@ Your Hermes agent never runs `recover`; it tells you when the retry is yours.
 
 `hermes muster cleanup` runs every 5 minutes and touches only workspaces Muster recorded: issue
 worktrees, ad-hoc runs and analysis workspaces. Cleanup never discards anything it has not preserved.
+It also archives the review cards of a run whose run card is archived.
 
 - **Finished work:** a worktree is removed, and its branch kept, once its pull requests are merged and
   every pane has been quiet for 30 minutes (agents idle or done, no job running in a shell). On Orca, quiet is
```

**Step 5.** Run the Verify command again (about two minutes). All tests pass. Commit.

**Verify:** `bash scripts/test-engine.sh tests/test_review_end.py tests/test_state_walk.py tests/test_cleanup.py`

## Task 3
**A newer commit ends the old request and the old review cards**

**Exists because:** #408: the old request ends only after the new review card is posted, so a board that refuses the card leaves a Merge button for an old commit. And #434: the review card of the older commit stays.

**Model:** sonnet

A **review card** is a small board card that wakes the coordinator (the agent that reviews finished work) to review one commit of a run's pull request. Its key is `review:<run card>:<commit>`, or `review:<run card>:<commit>:<cycle>` when the same commit is reviewed once more. It is `done` from the moment it is posted, so only an archive takes it off the list of reviews that wait.

A **move** (`states.move` in `engine/muster/states.py`) changes a run's stored state. It first saves the move, then runs its **effects** (named functions in `engine/muster/effects.py`). When an effect fails, the next flush (the pass that runs each minute) tries it again. So an effect marked `checked` must be safe to run twice. A run with no stored state runs the effects and saves nothing.

**Files:** `engine/muster/effects.py`, `engine/muster/decisions.py`, `docs/muster/reference.md`, `engine/tests/test_review_end.py`, `engine/tests/test_runs.py`, `engine/tests/test_outside_push.py`.

**Takes (there already):** `cards.end_reviews(run_card, keep=None)` archives the run's review cards, but not those of the commit `keep`. The effect `end_reviews` calls it with `args["keep"]`. The effects `end_request` (ends the requests in `args["end"]`) and `touch` (writes the activity file `args["name"]`). `cards.post(purpose, run_card, key, title, body, text)` returns `(card, True when it is new)`.

**Gives:** the effect `post_review`, which posts `args["review"]`, a dict of `key`, `title`, `body` and `text`. `decisions.superseded(run_card, head)` ends the review cards of the run's other commits and never raises. `decisions.review_card` keeps its arguments and its return value, and can now raise `core.LaunchError` when the move is saved and not finished.

**Pattern to follow:** `recommend` in `decisions.py`, which passes its request to `states.move` and lets the effect make it.

**The order, and why there are two:**
- **The run has a saved move** (stored `revising`, or `recommended` with every open build request out of date). Order: end the old request, post the card, write the time, end the older cards. A card the board refused is posted by the next flush, from the saved move.
- **No saved move** (a run with no stored state, or another state). Today's order stays: the card first, then the old request. Here the open request is the only thing that makes the next check try again.
- Both callers of `review_card` that can meet the new error, `rereview` and `conflicts.py`, already catch `core.LaunchError`. In `obsolete`, the old request may now be ended though the card is not posted. So it reads the request again, and keeps it open only when it is still open.

**Rules for this task:** change only the files named here. Add no dependency. Put no AI attribution in the commit (`AGENTS.md`). In a diff below, `-` lines go, `+` lines come, and the other lines show the place. The code is complete: use it as written. Before you commit, run `engine/.venv/bin/ruff check engine/muster engine/tests`; it must print `All checks passed!`.

**Step 1. Write the failing tests** in `engine/tests/test_review_end.py`:

```diff
--- a/engine/tests/test_review_end.py
+++ b/engine/tests/test_review_end.py
@@ -5,6 +5,7 @@ through muster's own code, over the fake board and the fake GitHub of tests/test
 import muster.cards as cards
 import muster.cleanup as cleanup
 import muster.core as core
+import muster.decisions as decisions
 import muster.inbox as inbox
 import muster.runs as runs
 import muster.states as states
@@ -113,3 +114,60 @@ def test_cleanup_ends_the_review_cards_of_a_run_already_archived(revised, capsys
     assert cleanup.end_left_reviews(dry=True) is False and live(revised, "t_gone") == ["review:t_gone:h2"]
     assert cleanup.end_left_reviews(dry=False) is False
     assert live(revised, "t_gone") == [] and len(live(revised, CARD)) == len(live(revised, "t_unknown")) == 1
+
+
+# -- a newer commit --------------------------------------------------------------------------------------------------
+
+def test_recommending_a_newer_commit_ends_the_older_review_card(ship, tmp_path):
+    outside_push(ship, tmp_path)
+    ship["gh"].prs[PR]["headRefOid"] = "h3"
+    args = recommend_args(ship, tmp_path)
+    args.head = "h3"
+    assert decisions.recommend(args) == 0 and states.stored(ship["card"])["name"] == "recommended"
+    assert listed(ship["card"]) == [] and live(ship["board"], ship["card"]) == []
+
+
+def test_a_revision_ends_the_older_review_card_and_keeps_its_own(ship, tmp_path, monkeypatch):
+    import muster.publish as publish
+
+    sent_back_run(ship, tmp_path)
+    review_card(ship["card"], "h0")
+    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)
+    ship["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None))
+    stop_hook(ship, monkeypatch)
+    assert state_of(ship["card"]) == "finished" and live(ship["board"], ship["card"]) == [f"review:{ship['card']}:h2"]
+
+
+def test_a_second_review_of_the_same_commit_keeps_its_card(ship, tmp_path):
+    """The key of a commit reviewed once more ends in the cycle: only its commit is compared."""
+    sent_back_run(ship, tmp_path)
+    review_card(ship["card"], "h0")
+    decisions.review_card(ship["card"], decisions.run_of(ship["card"]), PR, "h1", 2, "Sent back.", again=True)
+    assert state_of(ship["card"]) == "finished" and live(ship["board"], ship["card"]) == [f"review:{ship['card']}:h1:2"]
+    assert listed(ship["card"]) == ["h1"]  # the request sent back at h1 does not cover the second review
+
+
+def test_the_old_request_ends_though_the_board_refuses_the_new_card(ship, tmp_path):
+    """#408: nobody can tap a merge of h1 while the pull request is at h2, and the saved move posts the card later."""
+    finished_run(ship)
+    req = recommend(ship, tmp_path)
+    ship["gh"].prs[PR]["headRefOid"] = "h2"
+    ship["board"]["fail"]["create"] = 1
+    assert inbox.stale(req).startswith("Not shown: stale: PR moved")
+    assert decisions.load(req["id"])["status"] == "stale" and live(ship["board"], ship["card"]) == []
+    states.settle(ship["card"], states.board())  # the next flush
+    assert state_of(ship["card"]) == "finished" and listed(ship["card"]) == ["h2"]
+
+
+def test_a_busy_run_keeps_the_old_request_open(ship, tmp_path, monkeypatch):
+    """No move was saved, so the open request is still what makes the next check try again."""
+    from tests import steps
+
+    finished_run(ship)
+    req = recommend(ship, tmp_path)
+    ship["gh"].prs[PR]["headRefOid"] = "h2"
+    monkeypatch.setattr(decisions, "TAP_WAIT", 0)
+    with steps.elsewhere(runs.run_dir(ship["card"])):
+        assert inbox.stale(req) is None
+    assert decisions.load(req["id"])["status"] == "open"
+    assert inbox.stale(req) and listed(ship["card"]) == ["h2"]
```

Two older tests expect the old card to stay on the board. That is the fault, so change what they expect:

```diff
--- a/engine/tests/test_outside_push.py
+++ b/engine/tests/test_outside_push.py
@@ -97,7 +97,7 @@ def test_a_second_push_after_the_recommendation_is_re_reviewed_too(outside):
     decisions.create("build", CARD, head=first)
     push(outside, "again")
     runs.flush()
-    assert review_cards(board) == {"t_wait1": "done", "t_wait2": "done"}
+    assert review_cards(board) == {"t_wait1": "archived", "t_wait2": "done"}  # the older commit's card ended (#434)
 
 
 def test_no_new_push_reads_neither_the_board_nor_the_pull_request(outside):
--- a/engine/tests/test_runs.py
+++ b/engine/tests/test_runs.py
@@ -1197,7 +1197,7 @@ def test_two_send_back_cycles_make_two_cards_with_two_keys(revised, monkeypatch)
     fire(monkeypatch, "stop")
     keys = [c[c.index("--idempotency-key") + 1] for c in calls(revised, "create")]
     assert keys == [f"review:{CARD}:abc", f"review:{CARD}:def"]
-    assert review_cards(revised) == {"t_wait1": "done", "t_wait2": "done"}
+    assert review_cards(revised) == {"t_wait1": "archived", "t_wait2": "done"}  # the older commit's card ended (#434)
     assert "cycle 3" in calls(revised, "create")[1][calls(revised, "create")[1].index("--body") + 1]
 
 
```

Run the Verify command. Four of the five new tests fail, and so do the changed ones. `test_a_busy_run_keeps_the_old_request_open` passes already: it guards the order that must stay.

**Step 2. Write the code.**

```diff
--- a/engine/muster/decisions.py
+++ b/engine/muster/decisions.py
@@ -291,31 +291,49 @@ def rereview(run_card, run=None, again=False):
 
 
 def review_card(run_card, run, url, head, cycle, why, again=False):
-    """The card that wakes the coordinator to review a finished run's new head; the build requests for older ones end.
-    Its idempotency key holds the head, so a repeat makes nothing new. again: a head already reviewed, reviewed once
-    more: the key holds the review cycle too, else the first review's card is found and none is made."""
-    card, ended = cards.post(
-        cards.WAKE, run_card, f"review:{run_card}:{head}" + (f":{cycle}" if again else ""), f"{short(run)}: {progress.pr_name(url)} revised",
-        f"{why} run card {run_card} | {url} | head {head} | review cycle {cycle}\n{core.PROVENANCE}",
-        f"🔍 {progress.pr_name(url)} updated · {who()} is re-reviewing it. Nothing to decide yet; nothing is merged or "
-        f"deployed. {url}")
+    """The card that wakes the coordinator to review a finished run's new head; the build requests for older ones end,
+    and so do the review cards of older ones. Its idempotency key holds the head, so a repeat makes nothing new. again: a
+    head already reviewed, reviewed once more: the key holds the review cycle too, else the first review's card is found
+    and none is made. LaunchError when the run's move was saved and not finished: the next flush finishes it."""
+    review = {
+        "key": f"review:{run_card}:{head}" + (f":{cycle}" if again else ""),
+        "title": f"{short(run)}: {progress.pr_name(url)} revised",
+        "body": f"{why} run card {run_card} | {url} | head {head} | review cycle {cycle}\n{core.PROVENANCE}",
+        "text": f"🔍 {progress.pr_name(url)} updated · {who()} is re-reviewing it. Nothing to decide yet; nothing is merged or "
+                f"deployed. {url}"}
     builds = [r for r in for_run_card(run_card, "build") if r["status"] == "open"]
     stale = [[r["id"], ["open"], "stale", {"outcome": f"Superseded: the pull request has new commits; {who()} reviews "
                                                       "them next."}]
              for r in builds if r.get("head") != head]  # a recommendation for this head is the current one: keep it
     name = (states.stored(run_card) or {}).get("name")
     if name == "revising" or name == "recommended" and stale and len(stale) == len(builds):
-        # the move to finished: a replay after the card was made still touches review, which ends the revision
-        states.move(run_card, "finished", {"end": stale, "name": "review", "url": url, "at": time.time()},
-                    ["touch", "end_request"], TAP_WAIT)
-        return card
+        # the old request ends first (#408): the saved move posts the card again when the board refused it
+        if not states.move(run_card, "finished", {"end": stale, "review": review, "name": "review", "url": url,
+                                                  "at": time.time(), "keep": head},
+                           ["end_request", "post_review", "touch", "end_reviews"], TAP_WAIT):
+            raise core.LaunchError("the move to finished is saved and not finished; the next flush tries it again")
+        return cards.post(cards.WAKE, run_card, **review)[0]  # the key finds the card the move made
+    # no saved move: the card first, for the open request is what makes the next check try again
+    card, ended = cards.post(cards.WAKE, run_card, **review)
     if ended:
         progress.touch(run_card, "review", url)  # only when the card is made: a replay keeps "since"
     for rid, froms, to, fields in stale:
         transition(rid, tuple(froms), to, **fields)
+    superseded(run_card, head)
     return card
 
 
+def superseded(run_card, head):
+    """`head` is the commit under review or recommended now: the review cards of the run's other commits end. Never
+    raises: one the board kept ends with the run's next move that ends them."""
+    from . import runs  # runs imports events, which imports decisions
+
+    try:
+        cards.end_reviews(run_card, head)
+    except runs.ERRORS as caught:
+        core.log("decisions", f"{run_card}: review cards of older commits not ended: {caught}")
+
+
 # -- recommend: the coordinator's review of a finished build becomes a `build` request ------------------
 
 LABELS = {"merge": "Merge {pr}", "send-back": "Send back…", "nothing": "Leave PR open"}  # "…": the human types it
@@ -387,7 +405,8 @@ def obsolete(req):
                             "The pull request moved: a commit was pushed with no send-back.")
             except (OSError, ValueError, core.CommandError, core.LaunchError) as caught:  # kept open: the next check
                 core.log("decisions", f"{req['id']}: no review card for the moved head yet: {caught}")
-                return None
+                if load(req["id"])["status"] == "open":  # else the saved move ended it, and posts the card at the next flush
+                    return None
         if why and req["run"].get("kind") == "full-access":
             from . import track  # lazy: track imports this module
 
@@ -626,6 +645,7 @@ def recommend(args):
             return 1
         req = for_run_card(args.run_card, "build")[0]
     stale_others(args.run_card, ("build",), req["id"], "superseded by a newer recommendation")
+    superseded(args.run_card, args.head)
     print(req["id"])
     return 0
 
--- a/engine/muster/effects.py
+++ b/engine/muster/effects.py
@@ -85,6 +85,14 @@ def make_request(card, args, n):
         save_step(card, {"patch": {args["save_as"]: req["id"]}}, n)
 
 
+@effect("checked")
+def post_review(card, args, n):
+    """The review card args["review"] (cards.post's key, title, body and text): its key finds the one an earlier try made."""
+    from . import cards  # lazy: see the module docstring
+
+    cards.post(cards.WAKE, card, **args["review"])
+
+
 @effect("checked")
 def end_reviews(card, args, n):
     """Archive the run's review cards, but those of the commit args["keep"] when given (cards.end_reviews)."""
```

**Step 3. Say it in the reference.**

```diff
--- a/docs/muster/reference.md
+++ b/docs/muster/reference.md
@@ -463,7 +463,8 @@ Each run is tracked on Muster's Hermes kanban board.
   `muster links: {...}` comment names the issue, pane and worktree.
 - **Wait card:** opened each time the agent waits for you, archived once you answer.
 - **Review cards:** wake your Hermes agent, one per design version and one per revised pull request head.
-  The card of a pull request head ends (it is archived) when its run is merged or archived.
+  The card of a pull request head ends (it is archived) when its run is merged or archived, and
+  when a newer head is up for review or recommended.
 - **Cleanup warnings:** see [cleanup](#cleanup).
 - **Activate cards:** one per merged commit with something left to activate; see
   [activation after merge](#activation-after-merge).
```

**Step 4.** Run the Verify command again. All tests pass. Commit.

**Verify:** `bash scripts/test-engine.sh tests/test_review_end.py tests/test_outside_push.py tests/test_runs.py tests/test_revision_retry.py tests/test_moves_requests.py tests/test_state_walk.py`

## Task 4
**A revision ends when its new commit already has a review card**

**Exists because:** #409: the revision ends only when the review card is new. When the card exists already, the run goes on waiting for a revision that is there.

**Model:** sonnet

A **revision** is the work an agent does after a person sends a pull request back. While it is due, the activity file `revision` is newer than the file `review`. `sendback.state(progress.mtimes(<card>))` returns something while it is due, and `None` when not.

A **review card** is a small board card that wakes the coordinator (the agent that reviews finished work) to review one commit of a run's pull request. Its key is `review:<run card>:<commit>`, or `review:<run card>:<commit>:<cycle>` when the same commit is reviewed once more. It is `done` from the moment it is posted, so only an archive takes it off the list of reviews that wait.

A **move** (`states.move` in `engine/muster/states.py`) changes a run's stored state. It first saves the move, then runs its **effects** (named functions in `engine/muster/effects.py`). When an effect fails, the next flush (the pass that runs each minute) tries it again. So an effect marked `checked` must be safe to run twice. A run with no stored state runs the effects and saves nothing.

**Files:** `engine/muster/decisions.py`, `engine/tests/test_review_end.py`.

**Takes (there already):** `decisions.rereview`, which `adhoc.revised` and the agent's Stop event call when the branch has a new commit; `decisions.review_card`, whose last part is for runs with no saved move; `events.moved(card, from states, to, args, effects)`; the effect `close_wait`; `adhoc.wait_says(<run folder>, adhoc.STALLED)`, true when the open question is "the revision stalled".

**Gives:** no new name.

**Two cases:**
- **No stored state.** `review_card` writes `review` only for a new card. It must also write it when a revision is due. A repeat with no revision due must not write it, or the time of the review would move.
- **Stored as `asking`.** The agent did not get the nudge, so muster asked the person what to do. Then the new commit came. `review_card` ends a revision only from `revising`, so the run stays at `asking`. `asking` to `revising` is a legal move, so `rereview` makes it first and closes the question. It does so only for the "stalled" question: any other open question still waits for its answer. This fault is there with a new card too, so the test has both cases.

**When the board fails while the question is read or closed:** `events.moved` and `adhoc.wait_says` raise `core.CommandError`. `rereview` must not let it out: its callers want `(None, why)`. So it turns only that error into a `core.LaunchError`, which it catches already, and returns a `why` that starts with `decisions.BUSY_RUN`. `adhoc.revised` then waits for the next flush and asks the person nothing new. That flush finishes the saved move first (`states.settle`), and then the revision ends. A move that fails too many times is told to the person by `states.finish`, as any other move. Do not catch `core.CommandError` around `review_card`: callers rely on that error to try again.

**Rules for this task:** change only the files named here. Add no dependency. Put no AI attribution in the commit (`AGENTS.md`). In a diff below, `-` lines go, `+` lines come, and the other lines show the place. The code is complete: use it as written. Before you commit, run `engine/.venv/bin/ruff check engine/muster engine/tests`; it must print `All checks passed!`.

**Step 1. Write the failing tests** in `engine/tests/test_review_end.py`:

```diff
--- a/engine/tests/test_review_end.py
+++ b/engine/tests/test_review_end.py
@@ -1,13 +1,18 @@
 """A review card ends with its run, with a newer commit, and with its revision (#434 #408 #409). Each test drives a real move
 through muster's own code, over the fake board and the fake GitHub of tests/test_state_walk.py."""
+import time
 
+import pytest
 
+import muster.adhoc as adhoc
 import muster.cards as cards
 import muster.cleanup as cleanup
 import muster.core as core
 import muster.decisions as decisions
 import muster.inbox as inbox
+import muster.progress as progress
 import muster.runs as runs
+import muster.sendback as sendback
 import muster.states as states
 import muster.status as status
 from tests.test_pipeline_branch import br  # noqa: F401 - fixture
@@ -171,3 +176,78 @@ def test_a_busy_run_keeps_the_old_request_open(ship, tmp_path, monkeypatch):
         assert inbox.stale(req) is None
     assert decisions.load(req["id"])["status"] == "open"
     assert inbox.stale(req) and listed(ship["card"]) == ["h2"]
+
+
+# -- a revision whose new commit has a review card already (#409) ------------------------------------------------------
+
+def due(card):
+    """The send-back reached the agent, as the real send records it: a revision is due."""
+    progress.activity(card).mkdir(parents=True, exist_ok=True)
+    progress.touch(card, "revision")
+    time.sleep(0.02)  # the next file time must be later
+    assert sendback.state(progress.mtimes(card)) is not None
+
+
+def test_a_run_with_no_stored_state_ends_its_revision_at_a_review_card_that_exists(revised, monkeypatch):
+    assert states.stored(CARD) is None
+    review_card(CARD, "abc")
+    due(CARD)
+    fire(monkeypatch, "stop")
+    assert sendback.state(progress.mtimes(CARD)) is None
+
+
+def test_a_repeated_stop_does_not_move_the_review_time(revised, monkeypatch):
+    due(CARD)
+    fire(monkeypatch, "stop")
+    since = progress.mtimes(CARD)["review"]
+    time.sleep(0.02)
+    fire(monkeypatch, "stop")
+    assert progress.mtimes(CARD)["review"] == since
+
+
+def stalled_and_asked(p, tmp_path, monkeypatch):
+    """Stored asking: the nudge did not reach the agent, so the human was asked. Returns the branch's head, in a list."""
+    import muster.publish as publish
+
+    sent_back_run(p, tmp_path)
+    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)
+    stop_hook(p, monkeypatch)
+    heads = ["h1"]
+    monkeypatch.setattr(adhoc, "IDLE_AFTER", 0)
+    monkeypatch.setattr(adhoc, "branch_heads", lambda run: (["git"], heads[0], heads[0]))
+    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text: "Not sent: the agent's session is gone")
+    p["world"].agents[run(p)["pane"]]["agent_status"] = "idle"
+    for _ in range(3):  # the clock, the nudge, the question
+        adhoc.revised(run(p))
+    assert state_of(p["card"]) == states.stored(p["card"])["name"] == "asking"
+    return heads
+
+
+@pytest.mark.parametrize("posted", [True, False], ids=["card-exists", "card-new"])
+def test_a_stalled_revision_that_asks_ends_at_its_new_commit(ship, tmp_path, monkeypatch, posted):
+    heads = stalled_and_asked(ship, tmp_path, monkeypatch)
+    if posted:
+        review_card(ship["card"])
+    heads[0] = "h2"
+    ship["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None))
+    adhoc.revised(run(ship))
+    assert state_of(ship["card"]) == states.stored(ship["card"])["name"] == "finished"
+    assert runs.wait_card(runs.run_dir(ship["card"])) is None
+    assert sendback.state(progress.mtimes(ship["card"])) is None and listed(ship["card"]) == ["h2"]
+
+
+@pytest.mark.parametrize("verb", ["show", "archive"])
+def test_a_stalled_question_the_board_does_not_close_is_tried_again(ship, tmp_path, monkeypatch, verb):
+    """The board fails while the question is read (show) or closed (archive): rereview says why and raises nothing, and
+    the next flush ends the revision."""
+    heads = stalled_and_asked(ship, tmp_path, monkeypatch)
+    heads[0] = "h2"
+    ship["verify"] += [({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None)] * 2
+    ship["board"]["fail"][verb] = 1
+    card, why = decisions.rereview(ship["card"], run(ship))
+    assert card is None and why.startswith(decisions.BUSY_RUN)
+    assert states.stored(ship["card"])["name"] == "asking" and listed(ship["card"]) == []
+    states.settle(ship["card"], states.board())  # the next flush: a saved move first, then the look at the revision
+    adhoc.revised(run(ship))
+    assert states.stored(ship["card"])["name"] == "finished" and listed(ship["card"]) == ["h2"]
+    assert runs.wait_card(runs.run_dir(ship["card"])) is None
```

Run the Verify command. Five tests fail: the one with no stored state, both cases of the stalled revision, and both cases of the board that fails. `test_a_repeated_stop_does_not_move_the_review_time` passes already and must go on passing.

**Step 2. Write the code.**

```diff
--- a/engine/muster/decisions.py
+++ b/engine/muster/decisions.py
@@ -264,7 +264,7 @@ def rereview(run_card, run=None, again=False):
     again: the agent was nudged and stopped again with no new commit, so the revision ends with a review card for the
     head that was sent back (states.MOVES revising to finished).
     """
-    from . import adhoc  # adhoc imports events, which imports decisions
+    from . import adhoc, runs  # adhoc imports events, which imports decisions
 
     sent = sendback.delivered(for_run_card(run_card, "feedback"))
     if not sent:  # an outside push with no send-back gets its review card from obsolete()
@@ -284,8 +284,14 @@ def rereview(run_card, run=None, again=False):
     else:
         why, more = "Revised after a send-back.", {}
     try:
+        if (states.stored(run_card) or {}).get("name") == "asking":
+            try:  # the revision the human was asked about is there now: its question ends, and the review ends the revision
+                if adhoc.wait_says(runs.run_dir(run_card), adhoc.STALLED):
+                    events.moved(run_card, ("asking",), "revising", {"event": "review"}, ["close_wait"])
+            except core.CommandError as caught:  # the board did not answer: a saved move is finished by the next flush
+                raise core.LaunchError(f"the stalled question is not closed yet: {caught}") from caught
         return review_card(run_card, run, pr["url"], head, 1 + len(sent), why, **more), None
-    except core.LaunchError as caught:  # the run's lock is busy: the next pass looks again
+    except core.LaunchError as caught:  # the run's lock is busy, or its move is not finished: the next pass looks again
         core.log("decisions", f"rereview {run_card}: {caught}")
         return None, f"{BUSY_RUN}: {caught}"
 
@@ -315,8 +321,8 @@ def review_card(run_card, run, url, head, cycle, why, again=False):
         return cards.post(cards.WAKE, run_card, **review)[0]  # the key finds the card the move made
     # no saved move: the card first, for the open request is what makes the next check try again
     card, ended = cards.post(cards.WAKE, run_card, **review)
-    if ended:
-        progress.touch(run_card, "review", url)  # only when the card is made: a replay keeps "since"
+    if ended or sendback.state(progress.mtimes(run_card)) is not None:  # a replay keeps "since", but a revision due ends (#409)
+        progress.touch(run_card, "review", url)
     for rid, froms, to, fields in stale:
         transition(rid, tuple(froms), to, **fields)
     superseded(run_card, head)
```

**Step 3.** Run the Verify command again. All tests pass. Commit.

**Verify:** `bash scripts/test-engine.sh tests/test_review_end.py tests/test_runs.py tests/test_revision_retry.py tests/test_state_walk.py`

## Task 5
**The status line and Home do not advise a merge while the checks failed**

**Exists because:** #437: the failed check is shown, but the advice beside it still says "merge".

**Model:** sonnet

The coordinator's advice is saved in a build request as `recommended` (`merge`, `send-back` or `nothing`) and as a bold line in its text, `**<name> recommends merging it.**`. The last reading of the checks is saved apart from it. `decisions.checks_of(req)` gives it: `result` is `passed`, `running`, or a sentence. The sentence comes from `release.checks` in `engine/muster/release.py`, and it is one of two kinds: `the check ci did not pass`, or a merge state such as `GitHub's merge state is BEHIND`.

**Only a failed check takes the advice back.** A merge state (`BEHIND`: the base branch has newer commits; `DIRTY`: a conflict; `DRAFT`) says nothing against the work, and it can come and go. The line still shows it, as today, and the advice stays. `BLOCKED` and `UNKNOWN` are saved as `running`, so they never take it back.

**Change only what is shown.** The saved `recommended` value and the saved text stay: other code reads them, and the advice must come back when the checks pass.

**Files:** `engine/muster/release.py`, `engine/muster/decisions.py`, `engine/muster/inbox.py`, `engine/muster/progress.py`, `docs/muster/reference.md`, `engine/tests/test_review_end.py`, `engine/tests/test_release.py`, `engine/tests/test_progress.py`.

**Takes:** `decisions.checks_of(req)`; `decisions.LEADS["merge"]`, the words of the bold line; `checks_tail` in `progress.py`, which already adds the failed check to the line.

**Gives:**
- `release.failed_check(result)`: true only for the sentence of a check that failed. It sits beside `release.checks`, which writes that sentence, so the two stay alike. `test_checks_reads_githubs_own_state` checks them together.
- `decisions.held_off(req)`: the failed check that speaks against a saved `merge`, else `None` (other advice, no reading, passed, still running, or only a merge state).
- `decisions.advised(req)`: the request as a person is shown it. With a failed check it is a copy with `recommended` set to `None` and the bold line changed. Else it is the same request.
- `decisions.NOT_YET`: the words `don't merge yet`.

**Pattern to follow:** `checks_of` in the same file: a small reader with no GitHub call.

Both Homes need no change. They print the `recommended`, the text and the status line that the engine gives them. The Merge button stays, because `actions` and `choices` do not change: the person can still merge.

**Rules for this task:** change only the files named here. Add no dependency. Put no AI attribution in the commit (`AGENTS.md`). In a diff below, `-` lines go, `+` lines come, and the other lines show the place. The code is complete: use it as written. Before you commit, run `engine/.venv/bin/ruff check engine/muster engine/tests`; it must print `All checks passed!`.

**Step 1. Write the failing tests** in `engine/tests/test_review_end.py`:

```diff
--- a/engine/tests/test_review_end.py
+++ b/engine/tests/test_review_end.py
@@ -1,5 +1,6 @@
 """A review card ends with its run, with a newer commit, and with its revision (#434 #408 #409). Each test drives a real move
 through muster's own code, over the fake board and the fake GitHub of tests/test_state_walk.py."""
+import json
 import time
 
 import pytest
@@ -251,3 +252,71 @@ def test_a_stalled_question_the_board_does_not_close_is_tried_again(ship, tmp_pa
     adhoc.revised(run(ship))
     assert states.stored(ship["card"])["name"] == "finished" and listed(ship["card"]) == ["h2"]
     assert runs.wait_card(runs.run_dir(ship["card"])) is None
+
+
+# -- the advice follows the checks (#437) ------------------------------------------------------------------------------
+
+def recommended_then(p, tmp_path, change):
+    """Recommended for merge, then `change` happens on GitHub and muster reads the checks. The request's id."""
+    finished_run(p)
+    req = recommend(p, tmp_path)
+    change(p)
+    runs.flush()
+    inbox.sweep()  # reads the checks, as each flush of a standalone muster does
+    return req["id"]
+
+
+def cancelled_checks(p, tmp_path):
+    from tests.test_github_walk import checks_cancelled  # lazy: that module imports test_state_walk
+
+    return recommended_then(p, tmp_path, checks_cancelled)
+
+
+def shown(card):
+    """(the run's status line, its request as `muster status` prints it)."""
+    got = states.check(card, states.board(), time.time(), None, confirm=False)
+    waits = progress.needs(decisions.open_requests()).get(card, [])
+    [req] = inbox.requests()
+    return progress.state(card, time.time(), waits, None, False, got=got)[1], req
+
+
+def test_a_failed_check_takes_the_advice_to_merge_back(ship, tmp_path):
+    rid = cancelled_checks(ship, tmp_path)
+    line, req = shown(ship["card"])
+    assert line.endswith(" · reviewed: don't merge yet · the check ci did not pass")
+    assert req["recommended"] is None and req["actions"][0] == "merge"  # no main button, and the human can still merge
+    text = req["questions"][0]["text"]
+    assert ("**Don't merge it yet:** the check ci did not pass. Coordinator recommended merging it before that."
+            in text.splitlines()) and "recommends merging" not in text
+    saved = decisions.load(rid)
+    assert saved["recommended"] == "merge" and "**Coordinator recommends merging it.**" in saved["questions"][0]["text"]
+
+
+def test_the_advice_to_merge_comes_back_when_the_checks_pass(ship, tmp_path):
+    rid = cancelled_checks(ship, tmp_path)
+    saved = json.loads(decisions.checks_path(decisions.load(rid)).read_text())
+    for result in ("passed", "running"):
+        core.save_json(decisions.checks_path(decisions.load(rid)), {**saved, "result": result})
+        line, req = shown(ship["card"])
+        assert "reviewed: merge" in line and req["recommended"] == "merge"
+        assert "**Coordinator recommends merging it.**" in req["questions"][0]["text"]
+
+
+@pytest.mark.parametrize("merge_state", ["BEHIND", "DIRTY", "BLOCKED", "UNKNOWN"])
+def test_a_merge_state_is_no_failed_check_and_keeps_the_advice(ship, tmp_path, merge_state):
+    """GitHub holds the merge, but no check failed: the line may say so, and the advice stays."""
+    rid = recommended_then(ship, tmp_path, lambda p: p["gh"].prs[PR].update(mergeStateStatus=merge_state))
+    said = {"BEHIND": "GitHub's merge state is BEHIND", "DIRTY": "GitHub's merge state is DIRTY"}.get(merge_state, "running")
+    assert decisions.checks_of(decisions.load(rid))["result"] == said
+    line, req = shown(ship["card"])
+    assert "reviewed: merge · " in line and req["recommended"] == "merge"
+    assert "**Coordinator recommends merging it.**" in req["questions"][0]["text"]
+
+
+def test_other_advice_is_shown_as_saved_whatever_the_checks_say(ship, tmp_path):
+    finished_run(ship)
+    req = recommend(ship, tmp_path, "send-back", feedback="Rename x.")
+    core.save_json(decisions.checks_path(req), {"head": "h1", "result": "the check ci did not pass", "at": time.time()})
+    assert decisions.advised(decisions.load(req["id"])) == decisions.load(req["id"])
+    line, req = shown(ship["card"])
+    assert "reviewed: send-back · the check ci did not pass" in line and req["recommended"] == "send-back"
```

In `engine/tests/test_release.py`, one more line in the test that holds every answer of `release.checks`:

```diff
--- a/engine/tests/test_release.py
+++ b/engine/tests/test_release.py
@@ -228,6 +228,7 @@ def test_checks_reads_githubs_own_state(state, rollup, word, why):
         assert got[1] == why
     else:
         assert got[1]
+    assert release.failed_check(got[1]) is (why is not ... and bool(why) and why.startswith("the check "))
 
 
 def test_changed_lists_every_path_and_refuses_a_short_list(gh):
```

One older test expects the old words. Change it in `engine/tests/test_progress.py`:

```diff
--- a/engine/tests/test_progress.py
+++ b/engine/tests/test_progress.py
@@ -496,13 +496,13 @@ def test_recommended_says_a_check_that_did_not_pass(monkeypatch):
     monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [req])
     got = ("recommended", "human", None, {"build": "open"}, 0.0)
     for result, at, tail, key in (
-            ("the check engine did not pass", NOW, " · reviewed: merge · the check engine did not pass",
+            ("the check engine did not pass", NOW, " · reviewed: don't merge yet · the check engine did not pass",
              ":the check engine did not pass"),
             ("running", NOW, " · reviewed: merge · checks running", ":running"),
             ("passed", NOW, " · reviewed: merge", ":passed"),
             (None, NOW, " · reviewed: merge", ":None"),
             ("the check engine did not pass", NOW - 900,
-             f" · reviewed: merge · the check engine did not pass (read {progress.hm(NOW - 900)})", None)):
+             f" · reviewed: don't merge yet · the check engine did not pass (read {progress.hm(NOW - 900)})", None)):
         monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: (
             {"head": "abc", "result": result, "at": at} if result else None))
         k, text, _ = told(got)
```

Run the Verify command. The two changed tests and two of the new ones fail. `test_the_advice_to_merge_comes_back_when_the_checks_pass` and `test_a_merge_state_is_no_failed_check_and_keeps_the_advice` pass already: they guard the words that must stay. The second one fails if `held_off` takes every sentence for a failed check.

**Step 2. Write the code.**

```diff
--- a/engine/muster/decisions.py
+++ b/engine/muster/decisions.py
@@ -456,6 +456,33 @@ def checks_of(req):
     return {"head": got["head"], "result": got["result"], "at": got.get("at", 0)}
 
 
+NOT_YET = "don't merge yet"  # the advice shown for a saved merge whose checks did not pass
+
+
+def held_off(req):
+    """The failed check that speaks against the request's saved advice to merge ("the check ci did not pass"), else None:
+    other advice, no reading, checks that passed or still run, or only a merge state (release.failed_check)."""
+    from . import release  # lazy: release imports decisions
+
+    if req.get("kind") != "build" or req.get("recommended") != "merge":
+        return None
+    result = (checks_of(req) or {}).get("result")
+    return result if release.failed_check(result) else None
+
+
+def advised(req):
+    """The request as a person is shown it: while a check of it failed, it recommends no button and its text
+    says not to merge yet (#437). A copy: the saved `recommended` and text stay, for withdrawable and for the day the
+    checks pass. Every surface reads it: inbox.requests (both Homes) and the channels."""
+    why = held_off(req)
+    if why is None:
+        return req
+    lead = re.compile(re.escape(f"**{LEADS['merge']}**").replace(re.escape("{who}"), "(.+?)"), re.MULTILINE)
+    return {**req, "recommended": None, "questions": [
+        {**q, "text": lead.sub(lambda m: f"**Don't merge it yet:** {why}. {m[1]} recommended merging it before that.",
+                               q["text"], count=1)} for q in req.get("questions") or []]}
+
+
 def reading(req, pr, now=None):
     """Save what GitHub says of the request's head's checks now. pr is one read of the pull request with headRefOid
     and CHECK_FIELDS in it. The saved reading, or None when the pull request is at another head (nothing saved)."""
--- a/engine/muster/inbox.py
+++ b/engine/muster/inbox.py
@@ -50,11 +50,11 @@ def requests():
         keep = slots(r, cover)
         if r["status"] != "open" or r.get("questions") and not keep:
             continue
-        choices = r.get("choices") or []
+        choices, shown = r.get("choices") or [], decisions.advised(r)
         out.append({"id": r["id"], "kind": r["kind"], "run_card": r["run_card"], "run": r.get("run"),
-                    "questions": [r["questions"][n] for n in keep],
+                    "questions": [shown["questions"][n] for n in keep],
                     "choices": [choices[n] for n in keep] if r.get("questions") else choices,
-                    "actions": r.get("actions"), "recommended": r.get("recommended"), "card": r.get("card"),
+                    "actions": r.get("actions"), "recommended": shown.get("recommended"), "card": r.get("card"),
                     "tool": r.get("tool"), "checks": decisions.checks_of(r), "release": r.get("release"),
                     **({"with": "the run's orchestrator"} if r.get("holder") else {})})
         if cover:
--- a/engine/muster/progress.py
+++ b/engine/muster/progress.py
@@ -348,6 +348,7 @@ def told(got, run_card, now, waits, m, read, rel, who):
     """(key, text, final) for a run the state table places (states.check's tuple `got`): its words follow the table's
     state and who acts, not file times. A pair the table lacks gets the state's name and its one-line reason."""
     from . import (
+        decisions,  # lazy: decisions imports progress
         release,  # lazy: release imports decisions, which imports progress
         states,  # lazy: states imports this module's neighbours
     )
@@ -365,6 +366,8 @@ def told(got, run_card, now, waits, m, read, rel, who):
     req = build_request(run_card)
     rec = (req or {}).get("recommended")
     c, tail = checks_tail(req, now)
+    if req and decisions.held_off(req):
+        rec = decisions.NOT_YET  # shown only: the saved advice stays (decisions.advised)
     reviewed = (f" · reviewed: {rec}" if rec else "") + tail
     if actor == "human" and decision and state in HELD_BY_OTHERS:
         return f"{state}:{len(waits)}:{first}", decision, False
--- a/engine/muster/release.py
+++ b/engine/muster/release.py
@@ -56,6 +56,12 @@ def checks(pr):
     return "no", f"GitHub's merge state is {state}"
 
 
+def failed_check(result):
+    """Whether a saved reading's result is the sentence checks() gives for a check that failed. False for its other "no",
+    a merge state such as BEHIND or DIRTY: that holds the merge and says nothing against the work."""
+    return bool(result) and result.startswith("the check ") and result.endswith(" did not pass")
+
+
 def reviewer_verdict(run):
     """The pipeline's saved verdict for this run's card ({"head", "clean"}), or None: not a pipeline run, or one that
     did not finish its branch review."""
```

**Step 3. Say it in the reference.**

```diff
--- a/docs/muster/reference.md
+++ b/docs/muster/reference.md
@@ -605,6 +605,9 @@ A `design-needed` entry (keys `run_card`, `card`, `repo`, `issue` and `title`) i
 design: write it with the human, then `muster launch --design FILE --issue N` on the issue's card, `run_card`. It
 leaves the list once a run takes that card.
 
+A build request recommended for merge whose checks did not pass is listed with `recommended` null, and its text says
+not to merge it yet and why. The saved recommendation stays: it is listed again once the checks pass or run again.
+
 `answer` exits 0 when it recorded the answer and any action it triggered succeeded. It exits 1 when the request was
 already answered or ended, or when carrying it out failed, and 2 on a bad argument.
 
```

**Step 4.** Run the Verify command again. All tests pass. Commit.

**Verify:** `bash scripts/test-engine.sh tests/test_review_end.py tests/test_progress.py tests/test_inbox.py tests/test_decisions.py tests/test_status.py tests/test_release.py`

## Task 6
**The Slack card does not advise a merge while the checks failed**

**Exists because:** #437: a Slack card is posted once, so it goes on saying "recommends merging it" with a highlighted Merge button after the checks failed.

**Model:** sonnet

`decisions.held_off(req)` gives the sentence of a failed check that speaks against a saved advice to merge, else `None`. `decisions.advised(req)` gives the request as a person is shown it: with a failed check, a copy with `recommended` set to `None` and a text that starts `**Don't merge it yet:** …`. Both are there already. The saved request never changes.

**Files:** `engine/muster/channels/shared.py`, `engine/muster/channels/slack.py`, `engine/muster/channels/__init__.py`, `engine/muster/gateway.py`, `docs/muster/channels.md`, `engine/tests/test_slack.py`, `engine/tests/test_outside.py`.

**Takes:** the two functions above; `update(ts, blocks, text)` in `slack.py`, which edits one message and returns false when Slack refuses; `CHANNEL.durable_prompts`, true for Slack and false for Telegram; `gateway.obsolete(req)`, which reads a build request's pull request, and so its checks, at most once every `shared.CHECK_EVERY` seconds.

**Gives:** `slack.refresh(req)`, which shows every message of an open request again with its buttons and returns true when each edit took. `gateway.readvise(req)`, which calls it when the reading changed.

**Pattern to follow:** `outcome` in `slack.py`, which edits every message of a request.

**Limits to keep:**
- Edit only when the failed check changed. A merge state such as `BEHIND` is no failed check, so it edits nothing. The last one shown is kept in memory, so a restart edits each open card once more, with the same content.
- Read the request again just before the edit. A person can answer while GitHub is being read, and an answered card must not get its buttons back.
- An edit Slack refused is tried at the next read.
- Telegram's posted cards are not edited, because their buttons do not outlive an edit. Its status message already carries the advice. A Telegram card posted after the failure has the new words, through `shared.render`.

**Rules for this task:** change only the files named here. Add no dependency. Put no AI attribution in the commit (`AGENTS.md`). In a diff below, `-` lines go, `+` lines come, and the other lines show the place. The code is complete: use it as written. Before you commit, run `engine/.venv/bin/ruff check engine/muster engine/tests`; it must print `All checks passed!`.

**Step 1. Write the failing tests** at the end of `engine/tests/test_slack.py`:

```diff
--- a/engine/tests/test_slack.py
+++ b/engine/tests/test_slack.py
@@ -1282,3 +1282,83 @@ def test_a_failed_detail_post_still_posts_the_decision_card(channel):
     asyncio.run(gateway.scan())
     (card,) = channel.client.posts
     assert any(b["type"] == "actions" for b in card["blocks"]) and decisions.load(req["id"])["presented"]["messages"]
+
+
+# -- a build card's advice follows its checks (#437) ------------------------------------------------------------------
+
+def merge_card():
+    req = build_request("Looks good.")
+    text = "**🟡 PR #9 · Fix it**\n**Ella recommends merging it.**\n\nLooks good."
+    return decisions.update(req["id"], recommended="merge", head="abc", questions=[{**req["questions"][0], "text": text}])
+
+
+def checks_read(req, result):
+    core.save_json(decisions.checks_path(req), {"head": "abc", "result": result, "at": time.time()})
+
+
+def rescan(monkeypatch):
+    """One scan whose last read of the pull request is old."""
+    monkeypatch.setattr(gateway.S, "vetted", {})
+    asyncio.run(gateway.scan())
+
+
+def shown_by(message):
+    """(the card's text, the labels of its highlighted buttons) of one Slack message."""
+    text = "\n".join(b["text"]["text"] for b in message["blocks"] if b["type"] == "section")
+    return text, [e["text"]["text"] for b in message["blocks"] if b["type"] == "actions" for e in b["elements"]
+                  if e.get("style") == "primary"]
+
+
+def test_a_posted_build_card_stops_advising_a_merge_when_its_checks_fail_and_advises_it_again_when_they_pass(
+        channel, monkeypatch):
+    req = merge_card()
+    rescan(monkeypatch)
+    [post] = channel.client.posts
+    assert "recommends merging it" in shown_by(post)[0] and len(shown_by(post)[1]) == 1
+    checks_read(req, "the check ci did not pass")
+    rescan(monkeypatch)
+    rescan(monkeypatch)  # the same reading: no second edit
+    [edit] = channel.client.updates
+    text, primary = shown_by(edit)
+    assert "Don't merge it yet:" in text and "the check ci did not pass" in text and "recommends merging" not in text
+    assert primary == [] and any(b["type"] == "actions" for b in edit["blocks"])  # every button is still there
+    checks_read(req, "passed")
+    rescan(monkeypatch)
+    assert "recommends merging it" in shown_by(channel.client.updates[-1])[0] and len(channel.client.updates) == 2
+    checks_read(req, "GitHub's merge state is BEHIND")  # no check failed: the card stays as it is
+    rescan(monkeypatch)
+    assert len(channel.client.updates) == 2
+    assert decisions.load(req["id"])["recommended"] == "merge" and len(channel.client.posts) == 1
+
+
+def test_a_build_card_first_posted_after_its_checks_failed_does_not_advise_a_merge(channel, monkeypatch):
+    checks_read(merge_card(), "the check ci did not pass")
+    rescan(monkeypatch)
+    rescan(monkeypatch)
+    [post] = channel.client.posts
+    assert "Don't merge it yet:" in shown_by(post)[0] and shown_by(post)[1] == [] and channel.client.updates == []
+    assert "recommends merging" not in post["text"]  # the notification's words
+
+
+def test_an_edit_slack_refused_is_tried_at_the_next_read(channel, monkeypatch):
+    req = merge_card()
+    rescan(monkeypatch)
+    checks_read(req, "the check ci did not pass")
+    channel.client.fail["chat_update"] = ["ratelimited"]
+    rescan(monkeypatch)
+    assert channel.client.updates == []
+    rescan(monkeypatch)
+    assert len(channel.client.updates) == 1
+
+
+def test_a_card_answered_while_its_checks_are_read_does_not_get_its_buttons_back(channel, monkeypatch):
+    req = merge_card()
+    rescan(monkeypatch)
+
+    def tapped_meanwhile(r):
+        checks_read(r, "the check ci did not pass")
+        decisions.transition(r["id"], ("open",), "answered", answer={"action": "nothing"})
+    monkeypatch.setattr(decisions, "obsolete", tapped_meanwhile)
+    monkeypatch.setattr(gateway.S, "vetted", {})
+    assert asyncio.run(gateway.obsolete(decisions.load(req["id"]))) is False
+    assert channel.client.updates == []
```

One older test in `engine/tests/test_outside.py` calls `gateway.obsolete` with no channel set. A gateway that runs always has one, and `obsolete` now asks it. Give the test a channel:

```diff
--- a/engine/tests/test_outside.py
+++ b/engine/tests/test_outside.py
@@ -1,6 +1,7 @@
 """states.outside: changes no step of muster's made, read once a flush (a hand Archive, the pull request merged or closed
 on GitHub)."""
 import asyncio
+from types import SimpleNamespace
 
 import muster.core as core
 import muster.decisions as decisions
@@ -122,7 +123,8 @@ def test_a_refused_tap_then_a_hand_merge_is_not_muster_s_merge(skipped):
     assert release.tapped(card) is True
 
 
-def test_a_closed_pull_request_keeps_the_card_open_for_the_gateway_too(ship, tmp_path):
+def test_a_closed_pull_request_keeps_the_card_open_for_the_gateway_too(ship, tmp_path, monkeypatch):
+    monkeypatch.setattr(gateway, "CHANNEL", SimpleNamespace(durable_prompts=False))  # a gateway that runs has one
     finished_run(ship)
     req = recommend(ship, tmp_path)
     card = ship["card"]
```

Run the Verify command. The first three new tests fail. The last one passes already, because nothing edits a card yet; it guards the second limit above once the code is in.

**Step 2. Write the code.**

```diff
--- a/engine/muster/channels/__init__.py
+++ b/engine/muster/channels/__init__.py
@@ -14,6 +14,7 @@ tests/test_channels.py is its test):
 - `async present(req, meta, questions) -> Sent`: post only the question indexes given.
 - `async present_approval(req, meta) -> Sent`. `Sent = {"messages": {str(n): [new ids]}, "failure": str | None}`.
 - `async outcome(req) -> bool`: edit every message of an ended request to `req["outcome"]`.
+- `async refresh(req) -> bool`: durable prompts only: an open request's messages again as it reads now, controls kept.
 - `async edit(chat, mid, text)`: a message's text in place of its controls (a superseded message, or an approval
   question a design review stands in for).
 - `release(rid)`, `release_ended(live)`, `track(req)`: the in-process state of a request (no-ops on Slack).
--- a/engine/muster/channels/shared.py
+++ b/engine/muster/channels/shared.py
@@ -68,7 +68,7 @@ def plain(text):
 
 def fallback(req, n):
     """A message's notification and screen-reader text: its first lines, never a whole review."""
-    first = plain(core.display(req["questions"][n]["text"], prose=True)).strip().split("\n\n")[0]
+    first = plain(core.display(decisions.advised(req)["questions"][n]["text"], prose=True)).strip().split("\n\n")[0]
     if decisions.approval_slot(req) == n:
         first = plain(lead(req, n)).split("\n")[0]
     return (first if req["kind"] != "question" or decisions.approval_slot(req) == n else f"{title(req)}: {first}")[:300]
@@ -187,6 +187,7 @@ def lead(req, n):
 def render(req, n, *, cap, label_max, tail, number_multi=True):
     """Question n's message text, at most `cap` characters; `tail` is the channel's hint lines. The text names only
     what the buttons (see `buttons`) lack."""
+    req = decisions.advised(req)  # the advice as the checks read now
     q, question = req["questions"][n], core.display(req["questions"][n]["text"], prose=True)
     head = [h for h in [lead(req, n)] if h]
     tail = list(tail)
--- a/engine/muster/channels/slack.py
+++ b/engine/muster/channels/slack.py
@@ -175,6 +175,7 @@ def typed(req):
 def blocks(req, n):
     """Question n as its own message: the text, its choices and an input for free text. Each block_id carries the
     request and the question, so a tap or a typed answer names exactly what it answers."""
+    req = decisions.advised(req)  # no primary Merge button while a check of it failed
     rid, q, choices = req["id"], req["questions"][n], req["choices"][n]
     multi = bool(q.get("multi"))
     if len(choices) > (MULTI_MAX if multi else CHOICES_MAX):
@@ -353,6 +354,16 @@ async def present_approval(req, meta):
     return {"messages": {"0": [ts]}, "failure": None}
 
 
+async def refresh(req):
+    """Every message of an open build card shown again from the request as it reads now, its buttons kept: the advice on
+    it changed. True when every update took."""
+    ok = True
+    for n, ids in ((req.get("presented") or {}).get("messages") or {}).items():
+        for ts in ids:
+            ok = await update(ts, blocks(req, int(n)), shared.fallback(req, int(n))) and ok
+    return ok
+
+
 async def outcome(req):
     """Every message of an ended request shows its outcome in place of its inputs. True when every update took."""
     presented = req.get("presented") or {}
--- a/engine/muster/gateway.py
+++ b/engine/muster/gateway.py
@@ -35,6 +35,7 @@ class State:
         self.edit_failed = set()
         self.swept = False
         self.vetted = {}  # build or feedback request id -> clock() of the last read of its pull request
+        self.advice = {}  # build request id -> the check reading its card was shown with (decisions.held_off)
         self.covered = set()  # (run_card, proposal) of each open design review: it stands in for that approval question
         self.final = set()  # run cards whose status message is final: never read again this boot
 
@@ -279,6 +280,23 @@ async def offer(req):
     await presented(rid, messages, sent["failure"])
 
 
+async def readvise(req):
+    """A build card already posted says "recommends merging" after its checks failed, or not to merge after they passed:
+    shown again when that reading changed (#437). What it was shown with is kept in memory only, so a restart shows it
+    once more. Only on a channel whose prompts outlive an edit; Telegram's status message says it there."""
+    if req["kind"] != "build" or not CHANNEL.durable_prompts:
+        return
+    rid, why = req["id"], await asyncio.to_thread(decisions.held_off, req)
+    if rid in S.advice and S.advice[rid] == why:
+        return  # shown already
+    req = await asyncio.to_thread(decisions.load, rid)  # again: a tap during the read of GitHub must not get its buttons back
+    if req["status"] != "open":
+        return
+    if (req.get("presented") or {}).get("messages") and not await CHANNEL.refresh(req):
+        return  # refused: the next read of its checks tries again
+    S.advice[rid] = why
+
+
 def pinned(req):
     return json.dumps(req.get("proposal"), sort_keys=True)
 
@@ -319,6 +337,7 @@ async def obsolete(req):
     S.vetted[rid] = shared.clock()
     why = await asyncio.to_thread(decisions.obsolete, req)
     if not why:
+        await readvise(req)  # the checks were read just now
         return False
     await asyncio.to_thread(decisions.transition, rid, ("open",), "stale", outcome=f"Not shown: {why}")
     CHANNEL.release(rid)
```

**Step 3. Say it in the channel guide.**

```diff
--- a/docs/muster/channels.md
+++ b/docs/muster/channels.md
@@ -32,6 +32,8 @@ on the question's own message.
   If a file cannot be attached, the card says so and still works. On Slack the card ends with a short row,
   `📎 Full review · Design v3`, linking each file. Slack has no setting an app can use to collapse a file's
   preview; you can hide previews of uploaded files under Preferences → Messages & media.
+  While the checks of a pull request recommended for merge did not pass, the Slack card says not to merge it yet and
+  highlights no button. Every button still works, and the recommendation comes back once the checks pass.
 
 You can also answer any question in the pane; the first answer wins. After you answer, each message is
 edited to say what happened, such as "Answer sent to the builder" or "Answered in the pane". "Sent" means
```

**Step 4.** Run the Verify command again. All tests pass. Commit.

**Verify:** `bash scripts/test-engine.sh tests/test_slack.py tests/test_gateway.py tests/test_channels.py tests/test_channel_host.py tests/test_outside.py`

## Not in this plan

- **Telegram cards already posted** keep their words. The design names Home, Slack and the status line.
- **Design cards** (`design:<run card>:…`) are not ended. The design is about review cards of commits.
- **The rule that lets muster merge by itself** (`release.merge_rule`) reads the checks on its own and does not change.
- **The saved `recommended` value** does not change, so nothing that reads it changes.

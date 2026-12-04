# Notice cards: one module posts them

**Goal:** muster's eight notice cards are posted by one module, `engine/muster/cards.py`, and a cleanup warning whose subscription failed is no longer left on the board (jasonrr/forge#274).

**Design:** `docs/decisions/2026-12-04-notice-cards.md`

**Branch:** `chore/notice-cards`

**Verify the whole feature:** `bash scripts/test-engine.sh`. On a machine whose Hermes lacks `plugins/platforms/telegram/telegram_media_flood.py`, three tests of `tests/test_hermes_private.py` fail on `main` too.

Every diff below was applied in this order on `d5243a1` and tested. Each step has the command that applies its diff. When `main` has moved and a diff no longer applies, make the same edits by hand. The tests run in `engine/.venv`: when `bash scripts/test-engine.sh` finds no Python with pytest, run `cd engine && uv sync` once.

Followed: `docs/decisions/2026-12-03-send-back-module.md` (a small module that other modules import), `docs/decisions/2026-11-21-standalone-muster.md` (`core.kanban` is the one way to the board), and from `docs/learnings.md`: a create with a used key returns only a card that is not archived, and a notice that the status message already carries is subscribed `wake`.

## Task 1

**`cards.py`: post a card, read it back, and keep pings out of closed topics**

**Exists because:** the eight callers have no shared place for these steps, so three of them skip the read-back.

**Model:** haiku

**Files:** `engine/muster/cards.py` (new), `engine/tests/test_notice_cards.py` (new), `engine/muster/events.py`, `docs/muster/architecture.md`. `engine/tests/test_cards.py` already exists and tests decision cards: leave it.

**Interfaces:** gives `cards.post(purpose, ledger, key, title, body, text, made=None)`, which returns `(card id, whether this call ended it)`, and the purposes `cards.WAKE`, `cards.TELL`, `cards.TELL_AND_WAKE` and `cards.ASK`. `status` and `expect` move here from `events`, which still offers both names.

**Steps:**

1. Add the test file and run the Verify command. It fails: there is no module `cards`.

Apply it from the worktree root:

```bash
awk '/^## /{t=($0=="## Task 1")} t&&/^````diff$/{n++;p=(n==1);next} /^````$/{p=0} p' docs/plans/2026-12-04-notice-cards.md | git apply
```

````diff
diff --git a/engine/tests/test_notice_cards.py b/engine/tests/test_notice_cards.py
new file mode 100644
index 0000000..3934438
--- /dev/null
+++ b/engine/tests/test_notice_cards.py
@@ -0,0 +1,87 @@
+"""cards: posting a small board card about a run, on the real file ledger
+(docs/decisions/2026-12-04-notice-cards.md)."""
+
+import json
+import subprocess
+import sys
+from pathlib import Path
+
+import pytest
+
+from muster import cards, config, conversation, core
+
+
+@pytest.fixture(autouse=True)
+def home(standalone_home):
+    config.load_file()  # the file ledger, under MUSTER_HOME
+    return standalone_home
+
+
+def post(purpose=cards.ASK, ledger="t_1", key="k", **more):
+    return cards.post(purpose, ledger, key, "Title", "Body", "Text", **more)
+
+
+def subs(card):
+    return [(s["delivery_mode"], s["thread_id"]) for s in json.loads(core.kanban("notify-list", card, "--json"))]
+
+
+def topic(**fields):
+    conversation.update("t_1", platform="telegram", thread_id="790", **fields)
+
+
+@pytest.mark.parametrize("purpose, mode, end", [(cards.WAKE, "wake", "done"), (cards.TELL, "notify", "done"),
+                                                (cards.TELL_AND_WAKE, "notify+wake", "done"),
+                                                (cards.ASK, "notify+wake", "blocked")])
+def test_a_purpose_says_who_hears_and_how_the_card_ends(purpose, mode, end):
+    card, ended = post(purpose)
+    task = json.loads(core.kanban("show", card, "--json"))["task"]
+    assert ended and (task["status"], task["title"], task["created_by"]) == (end, "Title", "muster")
+    assert task["block_kind"] == ("needs_input" if end == "blocked" else None)
+    assert subs(card) == [(mode, None)]
+
+
+def test_a_replay_finds_the_card_and_leaves_it_alone():
+    card, _ = post()
+    assert post() == (card, False)
+
+
+def test_a_card_whose_subscription_failed_is_known_and_ended_by_the_next_try(monkeypatch):
+    made, subscribe = [], core.subscribe
+
+    def fails(card, ledger=None):
+        raise core.LaunchError("the notify+wake subscription did not read back")
+
+    monkeypatch.setattr(core, "subscribe", fails)
+    with pytest.raises(core.LaunchError):
+        post(made=made.append)
+    monkeypatch.setattr(core, "subscribe", subscribe)
+    assert cards.status(made[0]) == "ready"
+    assert post() == (made[0], True)
+
+
+def test_a_card_that_does_not_read_back_as_ended_raises(monkeypatch):
+    kanban = core.kanban
+    monkeypatch.setattr(core, "kanban", lambda verb, *a: "" if verb == "block" else kanban(verb, *a))
+    with pytest.raises(core.CommandError, match="k: card t_.* read back ready, wanted blocked"):
+        post()
+
+
+@pytest.mark.parametrize("purpose, fields, thread", [
+    (cards.ASK, {"state": "open"}, "790"),
+    (cards.ASK, {"state": "open", "resolved_at": 1.0}, None),
+    (cards.TELL, {"state": "closing"}, None),
+    (cards.TELL_AND_WAKE, {"state": "closed"}, None),
+    (cards.WAKE, {"state": "closed"}, "790")])  # no ping to refuse: the coordinator's turn stays in the run's thread
+def test_a_ping_never_goes_to_a_closed_topic(purpose, fields, thread):
+    topic(**fields)
+    assert [t for _, t in subs(post(purpose)[0])] == [thread]
+
+
+def test_a_card_about_no_run_goes_to_the_main_chat():
+    assert subs(post(ledger=None)[0]) == [("notify+wake", None)]
+
+
+@pytest.mark.parametrize("module", ["cards", "events", "decisions", "intake", "hold", "cleanup", "release",
+                                    "conflicts"])
+def test_each_module_imports_first_with_no_cycle(module):
+    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)
````

2. Add the module, move the two functions and name the module in the manual.

Apply it from the worktree root:

```bash
awk '/^## /{t=($0=="## Task 1")} t&&/^````diff$/{n++;p=(n==2);next} /^````$/{p=0} p' docs/plans/2026-12-04-notice-cards.md | git apply
```

````diff
diff --git a/docs/muster/architecture.md b/docs/muster/architecture.md
index ea261b5..4b1758f 100644
--- a/docs/muster/architecture.md
+++ b/docs/muster/architecture.md
@@ -59,6 +59,7 @@ The three processes share no memory. They communicate only through files under `
 | `cli` | The `hermes muster` subcommands and which module runs each |
 | `config` | Settings, their validation, the prompt files, and `data_dir()` |
 | `core` | Shared plumbing: the files muster writes, the data paths, the one subprocess seam (`run`, which tests replace), `kanban()`, the environment, the board check, the chat target and `subscribe()`, and `save_json` |
+| `cards` | The small board cards muster posts about a run: who hears of one, how it ends, and what a repeat does. Not the wait card (`events`) or a run's own card |
 | `launcher` | The launch engine both routes use: the launch record (`plan`), `ensure` and its worktree, tab, agent and prompt steps, the launch lock, the prompt-seen evidence, and launch-failure reporting and `recoverable` |
 | `intake` | The issue route: approval rules, the issue brief, the card, `launch`, `recover_card`, `intake` and `tick`, plus `recover`, which dispatches `hermes muster recover` for every kind of card |
 | `hold` | Duplicate holds: a cheap model judges an automatic approval before it launches |
diff --git a/engine/muster/cards.py b/engine/muster/cards.py
new file mode 100644
index 0000000..99d929f
--- /dev/null
+++ b/engine/muster/cards.py
@@ -0,0 +1,50 @@
+"""cards: the one way muster posts a small board card about a run. Every step that follows the create is safe to
+repeat, and lives here only. The wait card (events.open_wait) and a run's own card are not posted here."""
+
+import json
+
+from . import conversation, core
+
+# A purpose says who hears of the card and how it ends. No mode: core.subscribe's own, notify+wake.
+WAKE, TELL, TELL_AND_WAKE, ASK = "wake", "tell", "tell-and-wake", "ask"
+PURPOSES = {WAKE: ({"mode": "wake"}, "done"),  # the coordinator alone: the run's status message tells the human
+            TELL: ({"mode": "notify"}, "done"),  # the human alone
+            TELL_AND_WAKE: ({}, "done"),
+            ASK: ({}, "blocked")}  # the human must act
+
+
+def status(card):
+    return json.loads(core.kanban("show", card, "--json"))["task"]["status"]
+
+
+def expect(card, want, event):
+    got = status(card)
+    if got != want:
+        raise core.CommandError(f"{event}: card {card} read back {got}, wanted {want}")
+
+
+def where(ledger):
+    """The ledger whose conversation gets a ping, or None for the main chat: a closed topic may refuse it."""
+    ref = (conversation.load(ledger) if ledger else None) or {}
+    return None if ref.get("resolved_at") or ref.get("state") in ("closing", "closed") else ledger
+
+
+def post(purpose, ledger, key, title, body, text, made=None):
+    """Post a card about the run `ledger` (None: about no run) and end it with `text`: (its id, whether this call ended
+    it). The key finds the card an earlier try made, and one that is no longer ready is left alone. `made` gets the id
+    before anyone is subscribed, for a caller that must know a card whose next step failed. Raises when a step fails or
+    the card does not read back as ended: call again with the same key."""
+    mode, end = PURPOSES[purpose]
+    card = json.loads(core.kanban("create", "--body", body, "--idempotency-key", key, "--created-by", core.CREATED_BY,
+                                  "--json", "--", title))
+    if made:
+        made(card["id"])
+    if card["status"] != "ready":
+        return card["id"], False
+    core.subscribe(card["id"], ledger if purpose == WAKE else where(ledger), **mode)
+    if end == "done":
+        core.kanban("complete", card["id"], "--summary", text)
+    else:
+        core.kanban("block", "--kind", "needs_input", card["id"], text)
+    expect(card["id"], end, key)
+    return card["id"], True
diff --git a/engine/muster/events.py b/engine/muster/events.py
index 00d879c..f3f6844 100644
--- a/engine/muster/events.py
+++ b/engine/muster/events.py
@@ -51,6 +51,7 @@ import time
 from pathlib import Path
 
 from . import bridge, claude, config, core, decisions, launcher, progress
+from .cards import expect, status  # this module's callers read them here
 
 STALE_CLAIM = 120  # s: an empty wait marker this old is from a hook killed at its 30 s timeout
 PR_URL = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/\d+")
@@ -74,16 +75,6 @@ def context(cwd):
     return (git_dir, json.loads(path.read_text())) if path.is_file() else None
 
 
-def status(card):
-    return json.loads(core.kanban("show", card, "--json"))["task"]["status"]
-
-
-def expect(card, want, event):
-    got = status(card)
-    if got != want:
-        raise core.CommandError(f"{event}: card {card} read back {got}, wanted {want}")
-
-
 class Unfinished(core.CommandError):
     """A revised build that is not a finished pull request yet: told to the agent once, never retried."""
 
````

**Verify:** `bash scripts/test-engine.sh tests/test_notice_cards.py tests/test_events.py tests/test_gateway.py`

## Task 2

**Seven callers post through `cards.post`**

**Exists because:** until the callers use the module, each still has its own copy of the steps.

**Model:** haiku

**Files:** `events.py`, `decisions.py`, `intake.py`, `conflicts.py`, `release.py` and `hold.py` in `engine/muster/`, and `test_hold.py` and `test_release.py` in `engine/tests/`.

**Interfaces:** needs Task 1 committed. Takes `cards.post(purpose, ledger, key, title, body, text, made=None)` from `engine/muster/cards.py`. It returns `(card id, whether this call ended it)`. `decisions.review_card` still returns the card's id. No text on any card changes.

**Steps:**

1. Change the tests: the hold reminder is now blocked as `needs_input`, and a release notice is read back. Run `bash scripts/test-engine.sh tests/test_hold.py tests/test_release.py`. Two tests fail: `test_a_gone_agent_gets_one_notice_and_no_delivery` and `test_a_notice_whose_card_does_not_read_back_as_done_is_not_taken`.

Apply it from the worktree root:

```bash
awk '/^## /{t=($0=="## Task 2")} t&&/^````diff$/{n++;p=(n==1);next} /^````$/{p=0} p' docs/plans/2026-12-04-notice-cards.md | git apply
```

````diff
diff --git a/engine/tests/test_hold.py b/engine/tests/test_hold.py
index 2917738..4da6766 100644
--- a/engine/tests/test_hold.py
+++ b/engine/tests/test_hold.py
@@ -385,7 +385,7 @@ def test_a_gone_agent_gets_one_notice_and_no_delivery(fake):
     tick()
     tick()
     notices = [c for c in fake.cards.values() if c["title"].startswith("Still held: radicalcandorai#494")]
-    assert len(notices) == 1 and "is gone" in notices[0]["body"] and notices[0]["blocks"] == [None]
+    assert len(notices) == 1 and "is gone" in notices[0]["body"] and notices[0]["blocks"] == ["needs_input"]
     assert len(fake.prompts(fake.pane(493))) == 1
 
 
diff --git a/engine/tests/test_release.py b/engine/tests/test_release.py
index abf981a..ba626db 100644
--- a/engine/tests/test_release.py
+++ b/engine/tests/test_release.py
@@ -418,6 +418,13 @@ def test_a_rule_that_cannot_be_read_keeps_waiting_until_the_hour_is_up(acts, mon
         assert req["rule"]["why"] == "the rule could not be checked (gh: HTTP 401)"
 
 
+def test_a_notice_whose_card_does_not_read_back_as_done_is_not_taken(home, monkeypatch):
+    monkeypatch.setattr(core, "subscribe", lambda card, ledger=None: None)
+    board = {"create": {"id": "t_n", "status": "ready"}, "show": {"task": {"status": "ready"}}}
+    monkeypatch.setattr(core, "kanban", lambda verb, *a: json.dumps(board.get(verb, {})))
+    assert release.notice("t_1", "k", "T", "line") is False
+
+
 def test_a_notice_says_whether_the_board_took_it(home, monkeypatch):
     monkeypatch.setattr(core, "subscribe", lambda card, ledger=None: None)
     monkeypatch.setattr(core, "kanban", lambda *a: json.dumps({"id": "t_n", "status": "done"}))
````

2. Switch the callers.

Apply it from the worktree root:

```bash
awk '/^## /{t=($0=="## Task 2")} t&&/^````diff$/{n++;p=(n==2);next} /^````$/{p=0} p' docs/plans/2026-12-04-notice-cards.md | git apply
```

````diff
diff --git a/engine/muster/conflicts.py b/engine/muster/conflicts.py
index 62b1163..4211fa7 100644
--- a/engine/muster/conflicts.py
+++ b/engine/muster/conflicts.py
@@ -5,11 +5,10 @@ review has passed. Nothing is merged in the finished run's worktree, and the con
 """
 
 import contextlib
-import json
 import time
 from pathlib import Path
 
-from . import (adhoc, config, core, decisions, events, hosts, launcher, pipeline, progress, publish, pulls, runs,
+from . import (adhoc, cards, config, core, decisions, events, hosts, launcher, pipeline, progress, publish, pulls, runs,
                sendback, status)
 
 LOOK = 300  # s between two looks at one run's pull request
@@ -193,14 +192,12 @@ def land(run, state):
     decisions.review_card(lands["card"], finished, lands["pr"], state["merge"], cycle, "Its merge conflicts are resolved.")
     # The review card only wakes an agent. This one only pings the human, who may have no agent there.
     pr = progress.pr_name(lands["pr"])
-    card = json.loads(core.kanban(
-        "create", "--body", f"Merge conflicts resolved. ledger {lands['card']} | {lands['pr']}\n{core.PROVENANCE}",
-        "--idempotency-key", f"landed:{lands['card']}:{state['merge']}", "--created-by", core.CREATED_BY, "--json", "--",
-        f"{decisions.short(finished)}: {pr} can merge again"))
-    if card["status"] == "ready":
-        core.subscribe(card["id"], lands["card"], mode="notify")
-        core.kanban("complete", card["id"], "--summary", f"✅ {pr} can merge again: its conflicts with {run['base']} are "
-                                                         f"resolved. Read the new version before you merge it. {lands['pr']}")
+    cards.post(
+        cards.TELL, lands["card"], f"landed:{lands['card']}:{state['merge']}",
+        f"{decisions.short(finished)}: {pr} can merge again",
+        f"Merge conflicts resolved. ledger {lands['card']} | {lands['pr']}\n{core.PROVENANCE}",
+        f"✅ {pr} can merge again: its conflicts with {run['base']} are resolved. Read the new version before you merge "
+        f"it. {lands['pr']}")
     end(run, state, landed=True)
 
 
diff --git a/engine/muster/decisions.py b/engine/muster/decisions.py
index 1a71d0b..33adce2 100644
--- a/engine/muster/decisions.py
+++ b/engine/muster/decisions.py
@@ -19,7 +19,7 @@ import sys
 import time
 from pathlib import Path
 
-from . import config, core, events, hosts, launcher, progress, sendback
+from . import cards, config, core, events, hosts, launcher, progress, sendback
 from .sendback import DELIVERED
 
 OPEN = ("open", "answered", "executing")
@@ -268,20 +268,18 @@ def rereview(ledger, run=None):
 def review_card(ledger, run, url, head, cycle, why):
     """The card that wakes the coordinator to review a finished run's new head; the build requests for older ones end.
     Its idempotency key holds the head, so a repeat makes nothing new."""
-    card = json.loads(core.kanban(
-        "create", "--body", f"{why} ledger {ledger} | {url} | head {head} | review cycle {cycle}\n" + core.PROVENANCE,
-        "--idempotency-key", f"review:{ledger}:{head}", "--created-by", core.CREATED_BY, "--json", "--", f"{short(run)}: {progress.pr_name(url)} revised"))
-    if card["status"] == "ready":
-        core.subscribe(card["id"], ledger, mode="wake")  # no ping: the status message says the re-review started
-        core.kanban("complete", card["id"], "--summary", f"🔍 {progress.pr_name(url)} updated · {who()} is "
-                    f"re-reviewing it. Nothing to decide yet; nothing is merged or deployed. {url}")
-        events.expect(card["id"], "done", "rereview")
+    card, ended = cards.post(
+        cards.WAKE, ledger, f"review:{ledger}:{head}", f"{short(run)}: {progress.pr_name(url)} revised",
+        f"{why} ledger {ledger} | {url} | head {head} | review cycle {cycle}\n{core.PROVENANCE}",
+        f"🔍 {progress.pr_name(url)} updated · {who()} is re-reviewing it. Nothing to decide yet; nothing is merged or "
+        f"deployed. {url}")
+    if ended:
         progress.touch(ledger, "review", url)  # only when the card is made: a replay keeps "since"
     for old in for_ledger(ledger, "build"):  # a recommendation for this head is the current one: keep it
         if old["status"] == "open" and old.get("head") != head:
             transition(old["id"], ("open",), "stale", outcome="Superseded: the pull request has new commits; "
                                                                f"{who()} reviews them next.")
-    return card["id"]
+    return card
 
 
 # -- recommend: the coordinator's review of a finished build becomes a `build` request ------------------
@@ -1205,8 +1203,6 @@ def handoff(ledger, repo, number, head):
     unless there is nothing to activate, and record the kind for the status line. Safe to repeat, from either process:
     the card's idempotency key is the head, and the lock keeps the gateway and cron from both blocking it. Returns the
     kind."""
-    from . import conversation
-
     kind, text, url = activation_for(ledger, repo, number, head)
     if kind == "none":
         progress.touch(ledger, "activation", "none")
@@ -1214,19 +1210,12 @@ def handoff(ledger, repo, number, head):
     builds = for_ledger(ledger, "build")
     run = next((r["run"] for r in builds if r.get("run")), None) or {"title": "", "repo": repo, "card": ledger}
     with locked(f"activate-{ledger}"):
-        card = json.loads(core.kanban(
-            "create", "--body", f"Activation handoff. ledger {ledger} | {url} | head {head}\n{text}\n{core.PROVENANCE}",
-            "--idempotency-key", f"muster-activate:{ledger}:{head}", "--created-by", core.CREATED_BY, "--json",
-            "--", f"Activate · {short(run)} ({progress.pr_name(url)})"))
-        if card["status"] == "ready":
-            ref = conversation.load(ledger) or {}
-            # in the run's thread while it is open; a closed one may refuse the ping, so the main chat then
-            core.subscribe(card["id"], ledger if ref.get("state") == "open" and not ref.get("resolved_at") else None)
+        card, _ = cards.post(
+            cards.ASK, ledger, f"muster-activate:{ledger}:{head}", f"Activate · {short(run)} ({progress.pr_name(url)})",
+            f"Activation handoff. ledger {ledger} | {url} | head {head}\n{text}\n{core.PROVENANCE}",
             # the alert shows only this reason, so "steps" carries the link on its own line ("unknown" names it already)
-            reason = text.replace("\n", f"\n{url}\n", 1) if kind == "steps" else text
-            core.kanban("block", "--kind", "needs_input", card["id"], reason)  # never "-": "Merged;" or "Activation …"
-            events.expect(card["id"], "blocked", "activation handoff")
-    progress.touch(ledger, "activation", f"{kind} {card['id']}")
+            text.replace("\n", f"\n{url}\n", 1) if kind == "steps" else text)
+    progress.touch(ledger, "activation", f"{kind} {card}")
     return kind
 
 
diff --git a/engine/muster/events.py b/engine/muster/events.py
index f3f6844..e8c5009 100644
--- a/engine/muster/events.py
+++ b/engine/muster/events.py
@@ -50,7 +50,7 @@ import sys
 import time
 from pathlib import Path
 
-from . import bridge, claude, config, core, decisions, launcher, progress
+from . import bridge, cards, claude, config, core, decisions, launcher, progress
 from .cards import expect, status  # this module's callers read them here
 
 STALE_CLAIM = 120  # s: an empty wait marker this old is from a hook killed at its 30 s timeout
@@ -254,16 +254,11 @@ def review(ledger, proposal, title=None):
     """
     head, n = heading(proposal), proposal["version"]
     who = config.settings.get("coordinator_name") or "Coordinator"
-    card = json.loads(core.kanban(
-        "create", "--body", f"Design review; {core.REVIEW_CUE}. ledger {ledger} | {head}\n{core.PROVENANCE}"
-        + attached(ledger, proposal),
-        "--idempotency-key", f"design:{ledger}:v{n}:{proposal['sha']}", "--created-by",
-        core.CREATED_BY, "--json", "--", f"{title or ledger}: design v{n} review"))
-    if card["status"] == "ready":
-        core.subscribe(card["id"], ledger, mode="wake")
-        core.kanban("complete", card["id"], "--summary", f"🔍 {who} is reviewing design v{n}. Nothing to decide yet.")
-        expect(card["id"], "done", "design")
-    return f"design: {head} review card {card['id']}"
+    card, _ = cards.post(
+        cards.WAKE, ledger, f"design:{ledger}:v{n}:{proposal['sha']}", f"{title or ledger}: design v{n} review",
+        f"Design review; {core.REVIEW_CUE}. ledger {ledger} | {head}\n{core.PROVENANCE}" + attached(ledger, proposal),
+        f"🔍 {who} is reviewing design v{n}. Nothing to decide yet.")
+    return f"design: {head} review card {card}"
 
 
 def enqueue(card, event, detail, payload, pin=None, **issue):
diff --git a/engine/muster/hold.py b/engine/muster/hold.py
index 902de2b..f803d16 100644
--- a/engine/muster/hold.py
+++ b/engine/muster/hold.py
@@ -25,7 +25,7 @@ import shlex
 import time
 from pathlib import Path
 
-from . import config, conversation, core, events, hosts, intake, launcher
+from . import cards, config, conversation, core, events, hosts, intake, launcher
 
 TASK = "muster_dedupe"
 LIVE = 10  # newest live runs a new issue is compared with
@@ -249,14 +249,9 @@ def remind(rec, why):
     text = (f"{rec['repo']}#{rec['issue']} is held as a possible duplicate and was not dispatched (held card "
             f"{rec['card']}): {why}. Release it with `{shlex.join([*core.muster_cmd(), 'recover', rec['card']])}`, or close "
             f"the issue if it is a duplicate. This is the only reminder.")
-    made = json.loads(core.kanban(
-        "create", "--body", f"{text}\n{core.PROVENANCE}", "--idempotency-key", f"muster-hold-reminder:{rec['card']}",
-        "--created-by", core.CREATED_BY, "--json", "--",
-        f"Still held: {config.repos()[rec['repo']][1]}#{rec['issue']} not dispatched"))
-    if made.get("status") == "ready":
-        core.subscribe(made["id"], rec["card"])
-        core.kanban("block", "--", made["id"], text)
-    rec["reminder"] = made["id"]
+    rec["reminder"], _ = cards.post(
+        cards.ASK, rec["card"], f"muster-hold-reminder:{rec['card']}",
+        f"Still held: {config.repos()[rec['repo']][1]}#{rec['issue']} not dispatched", f"{text}\n{core.PROVENANCE}", text)
     save(rec)
 
 
diff --git a/engine/muster/intake.py b/engine/muster/intake.py
index 6d33faf..0249009 100644
--- a/engine/muster/intake.py
+++ b/engine/muster/intake.py
@@ -21,7 +21,7 @@ import time
 import urllib.parse
 from pathlib import Path
 
-from . import config, core, launcher
+from . import cards, config, core, launcher
 
 
 def approval(events):
@@ -439,7 +439,7 @@ def hand_off_bug(repo, issue, card, event=None):
 def need_design(repo, issue, card, event):
     """A labelled issue that is not a bug needs a design, and a design is a conversation. Record it, and wake the
     coordinator with a card of its own, as events.review does for a design version. Safe to repeat."""
-    from . import events, runs
+    from . import runs
 
     number, short, directory = issue["number"], config.repos()[repo][1], core.intake_dir() / card
     record = {"card": card, "repo": repo, "issue": number, "title": issue["title"], "event": event["id"], "cue": None}
@@ -449,15 +449,10 @@ def need_design(repo, issue, card, event):
             core.save_json(directory / NEEDED, record)
             launcher.topic(card, repo, issue["title"], issue=number)
             core.subscribe(card, card)  # first, so a failure below blocks a card that pings the human
-            cue = json.loads(core.kanban(
-                "create", "--body", f"{cue_text} ledger {card} | https://github.com/{repo}/issues/{number}\n"
-                + core.PROVENANCE, "--idempotency-key", f"design-needed:{card}", "--created-by", core.CREATED_BY,
-                "--json", "--", f"{short}#{number}: design needed"))
-            core.save_json(directory / NEEDED, {**record, "cue": cue["id"]})
-            if cue["status"] == "ready":
-                core.subscribe(cue["id"], card, mode="wake")
-                core.kanban("complete", cue["id"], "--summary", cue_text[:200])
-                events.expect(cue["id"], "done", "design-needed")
+            cards.post(
+                cards.WAKE, card, f"design-needed:{card}", f"{short}#{number}: design needed",
+                f"{cue_text} ledger {card} | https://github.com/{repo}/issues/{number}\n{core.PROVENANCE}",
+                cue_text[:200], made=lambda cue: core.save_json(directory / NEEDED, {**record, "cue": cue}))
     except runs.ERRORS as error:
         return hand_off_failed(repo, number, card, "design-needed card", error)
     print(f"{repo}#{number} task {card}: design needed")
diff --git a/engine/muster/release.py b/engine/muster/release.py
index acedc50..64bac5c 100644
--- a/engine/muster/release.py
+++ b/engine/muster/release.py
@@ -10,7 +10,7 @@ import os
 import shlex
 import time
 
-from . import adhoc, config, core, decisions, launcher, orchestrator, progress, publish, pulls, runs, status
+from . import adhoc, cards, config, core, decisions, launcher, orchestrator, progress, publish, pulls, runs, status
 
 GREEN = ("SUCCESS", "NEUTRAL", "SKIPPED")  # a finished check that holds no merge
 CLEAN = ("CLEAN", "HAS_HOOKS")  # GitHub's merge state for "nothing holds this merge". The tap also takes UNSTABLE
@@ -115,16 +115,12 @@ WAIT_MAX = 60 * 60  # s a by-itself merge may wait for its checks before the hum
 def notice(ledger, key, title, line):
     """Tell the human one thing that needs no answer: a small card, subscribed, completed with the line, as
     decisions.rereview tells them a revision arrived. The key makes a replay find the same card. Never raises.
-    Unlike rereview it subscribes with the default mode (notify and wake) and expects no event: no status message
-    said this, so the human is pinged and the coordinator is woken to say it in one sentence. True once the board has
-    the card: a caller that must tell the human tries again on its next pass when it is False."""
+    Unlike rereview it pings the human too: no status message said this, and the coordinator is woken to say it in one
+    sentence. True once the board has the card: a caller that must tell the human tries again on its next pass when it
+    is False."""
     try:
-        card = json.loads(core.kanban("create", "--body", f"{line}\nledger {ledger}\n{core.PROVENANCE}",
-                                      "--idempotency-key", f"notice:{ledger}:{key}", "--created-by", core.CREATED_BY,
-                                      "--json", "--", title))
-        if card["status"] == "ready":
-            core.subscribe(card["id"], ledger)
-            core.kanban("complete", card["id"], "--summary", line[:200])
+        cards.post(cards.TELL_AND_WAKE, ledger, f"notice:{ledger}:{key}", title,
+                   f"{line}\nledger {ledger}\n{core.PROVENANCE}", line[:200])
         return True
     except runs.ERRORS as error:
         runs.log(f"{ledger} notice {key}: {error}")
````

**Verify:** `bash scripts/test-engine.sh tests/test_hold.py tests/test_release.py tests/test_conflicts.py tests/test_decisions.py tests/test_events.py tests/test_core.py tests/test_runs.py tests/test_inbox.py tests/test_pipeline_bug.py tests/test_revision_retry.py tests/test_progress.py`

## Task 3

**Cleanup warnings post through `cards.post`, and one whose subscription failed is kept track of**

**Exists because:** when the subscription fails, cleanup forgets the card it made, and nothing ever archives it (jasonrr/forge#274).

**Model:** haiku

**Files:** `engine/muster/cleanup.py`, `engine/tests/test_cleanup.py`.

**Interfaces:** needs Task 1 committed. Takes `cards.post` from `engine/muster/cards.py`. Its `made` argument gets the card's id before anyone is subscribed. An entry in cleanup's `warned` record can now hold `"unsent": true`: the next pass tries the same card again. Entries written before this change have no such key, which means sent.

**Steps:**

1. Add the two tests and run the Verify command. `test_a_warning_whose_subscription_failed_is_archived_once_its_state_changes` fails. The overdue test passes before and after: it holds the retry in place.

Apply it from the worktree root:

```bash
awk '/^## /{t=($0=="## Task 3")} t&&/^````diff$/{n++;p=(n==1);next} /^````$/{p=0} p' docs/plans/2026-12-04-notice-cards.md | git apply
```

````diff
diff --git a/engine/tests/test_cleanup.py b/engine/tests/test_cleanup.py
index a489646..212065c 100644
--- a/engine/tests/test_cleanup.py
+++ b/engine/tests/test_cleanup.py
@@ -543,6 +543,23 @@ def test_a_warning_whose_subscription_does_not_read_back_is_retried(world, monke
     assert sum(world.blocks.values()) == 1
 
 
+def unread(card, ledger=None):
+    raise core.LaunchError("the notify+wake subscription did not read back")
+
+
+def test_a_warning_whose_subscription_failed_is_archived_once_its_state_changes(world, monkeypatch):
+    """Issue #274: its card was not kept, so it stayed on the board as ready for good."""
+    world.status = "UU a.py\n"
+    monkeypatch.setattr(core, "subscribe", unread)
+    window(world)
+    [card] = world.cards
+    assert world.cards[card]["status"] == "ready"
+    world.status = ""
+    tick(world, 5)
+    assert world.cards[card]["status"] == "archived"
+
+
+
 # 7b. agent scaffolding copied from the main checkout --------------------------------
 
 HOOKS = '{{"hooks": {{"PostToolUse": [{{"command": "{root}/.codex/hooks/post-edit-checks.sh"}}]}}}}'
@@ -1647,6 +1664,19 @@ def test_a_blocked_worktree_is_escalated_once_a_day_after_resolution(world):
     assert topic()["state"] == "closing"  # never reopened
 
 
+def test_an_overdue_card_whose_subscription_failed_is_tried_again_not_replaced(world, monkeypatch):
+    resolvable(world)
+    world.agent_status["wR:p2"] = "working"
+    assert main([]) == 0
+    subscribe = core.subscribe
+    monkeypatch.setattr(core, "subscribe", unread)
+    assert tick(world, 60 * 25) == 1
+    [card] = overdue_cards(world)
+    monkeypatch.setattr(core, "subscribe", subscribe)
+    assert tick(world, 5) == 0
+    assert list(overdue_cards(world)) == [card] and world.cards[card]["status"] == "blocked"
+
+
 def test_a_new_blocker_replaces_the_overdue_card_and_a_cleared_one_archives_it(world):
     resolvable(world)
     world.agent_status["wR:p2"] = "working"
````

2. Change `cleanup.py`.

Apply it from the worktree root:

```bash
awk '/^## /{t=($0=="## Task 3")} t&&/^````diff$/{n++;p=(n==2);next} /^````$/{p=0} p' docs/plans/2026-12-04-notice-cards.md | git apply
```

````diff
diff --git a/engine/muster/cleanup.py b/engine/muster/cleanup.py
index 000b244..16d355e 100644
--- a/engine/muster/cleanup.py
+++ b/engine/muster/cleanup.py
@@ -90,7 +90,7 @@ import traceback
 from datetime import datetime
 from pathlib import Path
 
-from . import config, conversation, core, decisions, events, hosts, launcher, pi, release, runs
+from . import cards, config, conversation, core, decisions, events, hosts, launcher, pi, release, runs
 from .hosts import NotReady
 
 
@@ -539,11 +539,11 @@ def analysis(rec):
     return fingerprint(record=rec, seen=host.quiet(rec["workspace"])), None, None
 
 
-def escalate(link, reason, signature, ledger=None, stranded=False, overdue=False):
-    """Open (or find) this state's warning card, subscribed notify+wake and blocked once. Its id. `stranded`: the
-    run's pull requests all closed unmerged, so the question is whether to retire it, not what to do with work.
-    `overdue`: the run's work resolved a day ago and `reason` still keeps its worktree. A resolved run's card goes to
-    the main chat: its topic stays closed."""
+def escalate(link, reason, signature, made, ledger=None, stranded=False, overdue=False):
+    """Open (or find) this state's warning card, subscribed notify+wake and blocked once. Its id, which `made` also gets
+    before the card is subscribed. `stranded`: the run's pull requests all closed unmerged, so the question is whether
+    to retire it, not what to do with work. `overdue`: the run's work resolved a day ago and `reason` still keeps its
+    worktree. A resolved run's card goes to the main chat: its topic stays closed."""
     where = (f"workspace {link.get('workspace')} | {link.get('repo')} {link.get('branch')} | "
              f"worktree {link.get('worktree')}")
     name = str(link.get("repo")).split("/")[-1]
@@ -579,15 +579,20 @@ def escalate(link, reason, signature, ledger=None, stranded=False, overdue=False
         title, block = f"Workspace kept · unsaved work in {name}", (
             f"Cleanup kept this workspace: {reason}. No pull request from its branch is open.\n{choices}\n{KEEP}\n"
             f"Herdr workspace: {link['workspace']}.")
-    card = json.loads(core.kanban(
-        "create", "--body", f"{body}\n{ASK_LINE}\n{core.PROVENANCE}",
-        "--idempotency-key", f"muster-cleanup:{signature}", "--created-by", "muster-cleanup", "--json",
-        "--", title))["id"]
-    if events.status(card) == "ready":
-        core.subscribe(card, None if resolved(ledger) else ledger)  # in the run's open topic, when it has one
-        core.kanban("block", "--kind", "needs_input", card, block)
-        events.expect(card, "blocked", "cleanup warning")
-    return card
+    return cards.post(cards.ASK, ledger, f"muster-cleanup:{signature}", title, f"{body}\n{ASK_LINE}\n{core.PROVENANCE}",
+                      block, made=made)[0]
+
+
+def unsent(warned, key, entry):
+    """escalate's `made`: the warning is kept before anyone is subscribed, so a card whose subscription failed is still
+    archived when its state changes (forget). `unsent` until escalate returns: the next pass tries the same card."""
+    return lambda card: warned.update({key: {**entry, "card": card, "unsent": True}})
+
+
+def sent(warned, key, signature):
+    """Whether the human already has this exact warning."""
+    held = warned.get(key, {})
+    return held.get("sig") == signature and not held.get("unsent")
 
 
 def step(target, state, dry):
@@ -629,13 +634,14 @@ def step(target, state, dry):
         return False
     if warning:
         reason, signature, *kind = warning
-        if warned.get(key, {}).get("sig") == signature:
-            return False  # the human already has this exact state
+        if sent(warned, key, signature):
+            return False
         if dry:
             say(f"{name}: would warn the human: {reason}")
             return False
         try:
-            card = escalate(target["link"], reason, signature, ledger_of(target), stranded=bool(kind))
+            card = escalate(target["link"], reason, signature, unsent(warned, key, {"sig": signature}),
+                            ledger_of(target), stranded=bool(kind))
         except FAILURES as error:
             say(f"{name}: kept, {reason}; warning failed: {error}")
             trace(error)
@@ -700,16 +706,17 @@ def overdue(target, why, warned, dry):
     if not at or clock() - at < OVERDUE:
         return False
     signature = digest([key, "overdue", why])
-    if warned.get(key, {}).get("sig") == signature:
-        return False  # the human already has this blocker
+    if sent(warned, key, signature):
+        return False
     if dry:
         say(f"{name}: would warn the human: worktree kept a day after its work resolved: {why}")
         return False
-    if key in warned:
+    if key in warned and warned[key]["sig"] != signature:  # the same one is unsent: escalate finds its card
         forget(name, key, warned)
     try:
         link = {**(provenance(ledger) or {}), **target.get("link", {})}
-        card = escalate(link, why, signature, ledger, overdue=True)
+        card = escalate(link, why, signature, unsent(warned, key, {"sig": signature, "overdue": True}), ledger,
+                        overdue=True)
     except FAILURES as error:
         say(f"{name}: escalating the kept worktree failed: {error}")
         trace(error)
````

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_cleanup_herdr_core.py tests/test_cleanup_orca.py`

## Not in this plan

The wait card (`events.open_wait`), the runs' own cards, and `launcher.card_status`, a copy of `cards.status`. The design says why. The pull request closes jasonrr/forge#274.

Accepted in the plan's review, both rare and both possible before this change: a card whose topic closes between a failed try and the next one is subscribed in both places, and a cleanup pass killed before it saves its state forgets a warning it just made.

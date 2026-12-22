# Web Home redesign, stage 1: the Wrapping up state

**Goal:** a Full access run no longer reads "Your move" while its agent's helpers or its checks still run. The engine gives the run state `wrapping`, and web Home draws it, and a ready pull request whose checks still run, as "Wrapping up" in In progress.

**Design:** `docs/decisions/2026-12-22-home-redesign.md`

**Branch:** `feat/home-redesign`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_track_sessions.py tests/test_track_rows.py tests/test_track_walk.py tests/test_track_sweep.py tests/test_track_merge.py -n 0 && node --test home/model.test.js home/design.test.js home/track.test.js home/engine-answer.test.js && bash hooks/glossary.test.sh`

This plan is stage 1 of the design (its item 5). The other stages (feedback, Home list, Track and peek, activity strip, Floor) each get a plan of their own.

Facts every task relies on, verified on Claude Code 2.1.355 on 2026-12-22:

- The input of a `Stop` hook carries `background_tasks`, a list. An entry is `{"id", "type", "status", "description", …}`. A background subagent that still runs is `{"type": "subagent", "status": "running", "agent_type": "general-purpose"}`. A background shell command is `{"type": "shell", "status": "running", "command": "sleep 40"}`.
- When a background subagent ends, the session wakes by itself with a `UserPromptSubmit`, and the `Stop` of that turn has `"background_tasks": []`.
- `hooks/track.sh` sends the hook's whole input JSON to `muster hook stop` (it only adds `at`, `agent`, `pid`, `address`), so `background_tasks` reaches `track.hooked` with no change to the hook script. Do not change `hooks/track.sh`.
- Events of a subagent (`agent_id` set) are already dropped on every route (`hooks/track.sh`, `muster/events.py` `hook`, `muster/relay.py` `hook_track`). Do not change that.

Followed: `docs/learnings.md` "terminal-chat (PR #739)" (before a plan reuses a guard function, check that its state list holds every state the new command must act on: Task 2 adds `wrapping` to `REPLY`), "terminal-chat-follow-ups (PR #755)" (a second surface takes the engine's word as a key and never maps the run state again: Task 4 keys on `run_state` and `actor`), "ended-session-row (PR #664)" (a check that looks only at busy states misses an agent that stopped first and ended after: `wrapping` looks only at sessions that are not `gone`); `docs/decisions/2026-12-16-pi-subagent-status.md` (a settled parent with active children remains Working: pi already holds its Stop, so pi sends no `background_tasks` and is unchanged here).

Engine tests need `engine/.venv` (made once by `cd engine && uv sync`). They run inside `engine/` through `bash scripts/test-engine.sh tests/<file> -n 0`. Never run pytest from the repository root.

## Task 1
**A Stop records how many helpers still run**

**Exists because:** without it the engine cannot tell a turn that ended with reviewers still running from a turn that ended for good, and calls both "the agent stopped and waits for your message".

**Model:** sonnet

**Files:** `engine/tests/contract/hooks/stop-background.json` (new), `engine/muster/track.py` (`hooked`, one new function `helpers`), `engine/tests/test_track_sessions.py`.

**Interfaces:** gives Task 2 two session file keys, both present only on a session whose state is `stopped` because of a `stop` event and absent otherwise: `stop_at` (a float, the time of that Stop) and `helpers` (an int greater than 0; absent when no helper runs). A session that is `stopped` by a session end, or by a denied dialog, has neither. Takes nothing.

**Steps, test first:**

1. Write `engine/tests/contract/hooks/stop-background.json` with exactly this content:

```json
{
  "source": "Captured from Claude Code 2.1.355 on 2026-12-22 with a Stop hook that saved its input. Paths, ids and model fields are cut. \"subagent\": a turn that ended while a background subagent ran. \"shell\": the same with a background shell command. \"after\": the Stop of the turn that the finished subagent woke (a UserPromptSubmit came first).",
  "subagent": {
    "session_id": "s1",
    "cwd": "/work/track",
    "hook_event_name": "Stop",
    "stop_hook_active": false,
    "last_assistant_message": "started",
    "background_tasks": [
      {
        "id": "aaefdc24450870044",
        "type": "subagent",
        "status": "running",
        "description": "Sleep 25 seconds",
        "agent_type": "general-purpose"
      }
    ],
    "session_crons": []
  },
  "shell": {
    "session_id": "s1",
    "cwd": "/work/track",
    "hook_event_name": "Stop",
    "stop_hook_active": false,
    "last_assistant_message": "The background job is running (`sleep 40",
    "background_tasks": [
      {
        "id": "bngcwdlo6",
        "type": "shell",
        "status": "running",
        "description": "Run sleep 40 in the background",
        "command": "sleep 40"
      }
    ],
    "session_crons": []
  },
  "after": {
    "session_id": "s1",
    "cwd": "/work/track",
    "hook_event_name": "Stop",
    "stop_hook_active": false,
    "last_assistant_message": "The background subagent has finished. It",
    "background_tasks": [],
    "session_crons": []
  }
}
```

2. In `engine/tests/test_track_sessions.py`, beside `test_stop_and_session_end_stop`, add these tests. They use the module's own `card` fixture and `hook` and `saved` helpers, as that test does. `hook(monkeypatch, card, "stop", **payload)` passes payload keys through.

```python
STOPS = json.loads((Path(__file__).parent / "contract/hooks/stop-background.json").read_text())


def test_stop_counts_the_helpers_that_still_run(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=STOPS["subagent"]["background_tasks"])
    assert saved(card)["state"] == "stopped" and saved(card)["helpers"] == 1
    assert saved(card)["stop_at"] == saved(card)["at"]


def test_a_background_shell_is_no_helper(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=STOPS["shell"]["background_tasks"])
    assert "helpers" not in saved(card) and "stop_at" in saved(card)


def test_the_next_prompt_and_the_next_stop_clear_the_helpers(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=STOPS["subagent"]["background_tasks"])
    hook(monkeypatch, card, "prompt", prompt="<agent-message>done</agent-message>")
    assert saved(card)["state"] == "working" and "helpers" not in saved(card) and "stop_at" not in saved(card)
    hook(monkeypatch, card, "stop", background_tasks=STOPS["after"]["background_tasks"])
    assert saved(card)["state"] == "stopped" and "helpers" not in saved(card)


def test_a_stop_with_a_bad_task_list_counts_none(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks={"type": "subagent", "status": "running"})
    assert "helpers" not in saved(card)
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=["x", {"type": "subagent", "status": "completed"}, None])
    assert "helpers" not in saved(card)


def test_session_end_clears_the_helpers(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=STOPS["subagent"]["background_tasks"])
    hook(monkeypatch, card, "session-end")
    assert "helpers" not in saved(card) and "stop_at" not in saved(card)
```

Add `from pathlib import Path` to the module's imports if it is not there. If a later hook in one test is ignored because its time is not newer (`hooked` drops an event whose `at` is older than the saved one), pass rising `at=` values (`at=1.0`, `at=2.0`, …) in that test's `hook` calls. Run the file and see the new tests fail.

3. In `engine/muster/track.py`, add above `hooked`:

```python
def helpers(payload):
    """How many helpers of the session still run at its Stop: the background subagents among Claude Code's
    background_tasks whose status is running (tests/contract/hooks/stop-background.json). Any other agent kind sends
    no such key: 0."""
    tasks = payload.get("background_tasks")
    if not isinstance(tasks, list):
        return 0
    # ponytail: only the type a real payload showed. A background shell is left out on purpose (a dev server never
    # ends and would hold the row at Wrapping up); add another type when a captured payload shows it wakes the agent.
    return sum(1 for task in tasks if isinstance(task, dict) and task.get("status") == "running"
               and task.get("type") == "subagent")
```

4. In `hooked`, change the three places that set the session's state at the end of the function. The `else` of the `event == "prompt"` branch becomes:

```python
            else:  # ponytail: a parallel tool that ends between a held ask and its request's creation ends it early
                saved.update(state="working", ask=None, gone=False)
                saved.pop("helpers", None)
                saved.pop("stop_at", None)
```

The `stop` and `session-end` branches become:

```python
        elif event == "stop":
            if not (saved["state"] == "asking" and ask and ask.get("nowait")):
                saved["state"] = "stopped"
                saved["stop_at"] = at
                saved.pop("helpers", None)
                if count := helpers(payload):
                    saved["helpers"] = count
        elif event == "session-end":
            saved.update(state="stopped", ask=None)
            saved.pop("helpers", None)
            saved.pop("stop_at", None)
```

`at` is the local variable `hooked` already has (the event's time). Change nothing else in `hooked`.

5. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the lines you wrote.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sessions.py -n 0`

## Task 2
**The run state `wrapping`**

**Exists because:** a stored helper count changes nothing until `track.answer` gives a row for it; without that row Home still shows "Your move" and then flips back to the agent.

**Model:** sonnet

**Files:** `engine/muster/track.py` (`ROWS`, `busy`, `answer`, `REPLY`, one new function `wrapping`), `engine/tests/test_track_rows.py`, `engine/tests/test_track_walk.py`, `engine/tests/test_track_merge.py`, `docs/muster/reference.md`, `docs/surfaces.md`.

**Interfaces:** takes from Task 1 the session keys `stop_at` (a float: the time of the `stop` event that stopped the session; absent on a session stopped any other way) and `helpers` (an int greater than 0, else absent). Gives Task 3 and Task 4 this row of `track.answer` and of `muster status --json`: `state` and `run_state` `"wrapping"`, `actor` `"nobody"`, `why` one of `"1 helper still running"`, `"<n> helpers still running"`, `"reading the pull request"`. `muster status --json` keeps `"api": 3`: `status.ours` copies the state through and needs no change.

**Steps, test first:**

1. In `engine/tests/test_track_rows.py` add these tests. They use the module's `run` fixture and its `session`, `pr` and `got` helpers and the constant `NOW`. `session(name, state="stopped", age=10, **fields)` writes a session file whose `at` is `NOW - age`; `pr(state, **fields)` writes `pr.json` with `at: NOW`.

```python
def test_wrapping_while_helpers_run(run):
    session("s1", helpers=3, stop_at=NOW - 10)
    assert got(run) == ("wrapping", "nobody", "3 helpers still running")
    session("s1", helpers=1, stop_at=NOW - 10)
    assert got(run)[2] == "1 helper still running"
    session("s1", helpers=1, age=track.QUIET + 60, stop_at=NOW - track.QUIET - 60)  # reviewers take longer than QUIET
    assert got(run)[0] == "wrapping"


def test_wrapping_wins_over_a_ready_pull_request(run):
    pr("ready")
    session("s1", helpers=2, stop_at=NOW - 10)
    assert got(run)[:2] == ("wrapping", "nobody")


def test_wrapping_ends_by_itself(run):
    # a helper that never reported: the row does not stay for ever
    session("s1", helpers=2, age=track.WRAP + 1, stop_at=NOW - track.WRAP - 1)
    assert got(run)[0] != "wrapping"


def test_a_question_and_a_working_session_win_over_wrapping(run):
    session("s1", helpers=2, stop_at=NOW - 10)
    session("s2", state="working")
    assert got(run)[0] == "working"
    session("s2", state="asking", ask={"kind": "question", "text": "which?"})
    assert got(run)[:2] == ("asking", "human")


def test_a_gone_session_does_not_wrap(run):
    session("s1", helpers=2, stop_at=NOW - 10, gone=True)
    assert got(run)[0] != "wrapping"


def test_wrapping_while_the_pull_request_reading_is_older_than_the_stop(run, monkeypatch):
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    session("s1", age=10, stop_at=NOW - 10)
    pr("draft", at=NOW - 60)
    assert got(run) == ("wrapping", "nobody", "reading the pull request")
    pr("draft", at=NOW - 60, tried=NOW - 5)  # a read was tried after the Stop and failed: the old reading stands
    assert got(run)[:2] == ("waiting", "human")
    pr("draft", at=NOW - 5)
    assert got(run)[:2] == ("waiting", "human")
    session("s1", age=track.QUIET + 1, stop_at=NOW - track.QUIET - 1)  # no read came: the rule gives way after QUIET
    pr("draft", at=NOW - track.QUIET - 60)
    assert got(run)[0] != "wrapping"


def test_a_session_that_stopped_without_a_stop_event_does_not_wrap(run, monkeypatch):
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    session("s1", age=10)  # a session end or a denied dialog: stopped, with no stop_at
    pr("draft", at=NOW - 60)
    assert got(run)[:2] == ("waiting", "human")
    session("s1", age=10, helpers=2)
    assert got(run)[:2] == ("waiting", "human")


def test_no_wrapping_for_the_reading_where_github_is_not_asked(run, monkeypatch):
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    session("s1", age=10, stop_at=NOW - 10)
    pr("draft", at=NOW - 60)
    assert got(run)[:2] == ("waiting", "human")


def test_busy_while_helpers_run(run):
    session("s1", helpers=1, stop_at=NOW - 10)
    assert track.busy(CARD, NOW)
    session("s1", stop_at=NOW - 10)
    assert not track.busy(CARD, NOW)


def test_a_reply_can_be_sent_while_wrapping():
    assert "wrapping" in track.REPLY
```

The module ends with `assert SEEN == {state for state, _ in track.ROWS}`; these tests make `wrapping` seen. Run the file and see the new tests fail.

2. In `engine/tests/test_track_walk.py` the last test, `test_every_row_was_walked`, asserts `SEEN == set(track.ROWS)`, where `seen(card, state, actor)` records each pair. Add this test directly above `test_every_row_was_walked`. Every name it uses (`config`, `core`, `cli`, `sh`, `real_git`, `hook`, `seen`) is already in that module:

```python
def test_a_turn_that_ends_with_helpers_running_wraps_up(standalone_home, tmp_path, monkeypatch, capsys):
    config.load_file()
    monkeypatch.setattr(core, "run", lambda argv, env=None, **kw: "[]" if argv[0] == "gh" else real_git(argv))
    main, wt = tmp_path / "clone", tmp_path / "wt"
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/x", str(wt))
    assert cli.standalone(["track", "--cwd", str(wt)]) == 0
    card = capsys.readouterr().out.strip()
    hook(monkeypatch, wt, "prompt", "s1")
    seen(card, "working", "session")
    hook(monkeypatch, wt, "stop", "s1", background_tasks=[{"id": "a1", "type": "subagent", "status": "running"}])
    seen(card, "wrapping", "nobody")
    hook(monkeypatch, wt, "prompt", "s1")
    seen(card, "working", "session")
    hook(monkeypatch, wt, "stop", "s1", background_tasks=[])
    seen(card, "waiting", "human")
```

   In `engine/tests/test_track_merge.py`, the test `test_untracked_work_after_same_head_stops_never_becomes_a_revision_review` calls `track.hooked` with a `stop` whose time is newer than the saved pull request reading, so with step 3 its run would read `wrapping` and the sweep would make no Merge request. In that test's `payload`, set `"at": time.time() - 100`, so each Stop is older than the reading. Change nothing else there.

3. In `engine/muster/track.py`:

   a. In `ROWS`, add `("wrapping", "nobody")` directly after `("working", "session")`.

   b. Add above `busy` (and below the constants `QUIET` and `IDLE`):

```python
WRAP = 3600  # how long helpers that never report hold a run at wrapping: longer than a branch review takes


def wrapping(session, now, pr=None):
    """Why a live session whose turn ended (a stop event: hooked keeps its time in stop_at) is not the human's move
    yet, or None. Its helpers still run (the count Claude Code gave at that Stop), for at most WRAP. Or, with pr (the
    saved reading): GitHub was not read or tried since the Stop, so the reading may be of the pull request before
    this turn; that gives way after QUIET. A session stopped any other way (its end, a denied dialog) has no stop_at."""
    from . import decisions  # lazy: decisions imports runs

    at = session.get("stop_at")
    if session.get("gone") or session.get("state") != "stopped" or not at:
        return None
    count = session.get("helpers") or 0
    if count and now - at < WRAP:
        return f"{count} helper{'' if count == 1 else 's'} still running"
    if (pr is not None and decisions.ASK_GITHUB and now - at < QUIET
            and max(pr.get("at") or 0, pr.get("tried") or 0) < at):
        return "reading the pull request"
    return None
```

   c. `busy` becomes (the merge of a ready pull request is refused while helpers run, through `decisions.unready`, which calls `busy`):

```python
def busy(card, now):
    """True while an agent of the run is at work on it: a live session that asks, one that worked within QUIET, or
    one that stopped with helpers still running."""
    return any(s.get("state") == "asking" or (s.get("state") == "working" and now - (s.get("at") or 0) < QUIET)
               or (wrapping(s, now) or "").endswith("still running") for s in sessions(card) if not s.get("gone"))
```

   d. In `answer`, add one branch directly after the `elif any(s.get("state") == "working" …` branch and before `elif pr.get("state") == "ready":`:

```python
    elif held := next((why for why in (wrapping(s, now, pr) for s in live) if why), None):
        state, why = "wrapping", held
```

   e. `REPLY` becomes `("waiting", "working", "wrapping", "idle", "ready")`: the session's turn has ended, so it takes a message as a waiting one does. `interrupt_to` builds its list from `REPLY`; leave it as it is: its own check `state not in ("working", "quiet")` already refuses a `wrapping` run, and no turn runs that a Stop could end.

4. Three document lines. In `docs/muster/reference.md`, in the sentence that lists a Full access run's rows ("first row that holds: … `working` (session; a live session worked in the last 15 min), `ready` …"), insert after the `working` row and before `ready` this text: `wrapping` (nobody; a live session's turn ended and its helpers still run, as Claude Code's `background_tasks` said at the Stop, for at most an hour, or GitHub was not read since the Stop; `reply` is true). Set the word wrapping and the two other code words in backticks as the rows beside it are. In the same file, the table row of `muster reply` says it is refused "at any run state but `waiting`, `working`, `idle`": add `wrapping` to that list. In `docs/surfaces.md`, in the line that starts "The values of `state`:", add `wrapping` after `waiting`.

5. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the lines you wrote.

**Verify:** `bash scripts/test-engine.sh tests/test_track_rows.py tests/test_track_walk.py tests/test_track_sessions.py tests/test_track_merge.py -n 0`

## Task 3
**A Stop reads the pull request at once**

**Exists because:** the saved pull request reading is up to about 4 minutes old (the sweep reads it each 180 s), so after a turn that marked the pull request ready the run reads "the agent stopped and waits for your message" until the next sweep, and then changes again.

**Model:** sonnet

**Files:** `engine/muster/track.py` (one new function `read_at_stop`), `engine/muster/events.py` (`hook`), `engine/tests/test_track_sweep.py`.

**Interfaces:** takes `track.read_pr(run, now, force=False, presence=None)` as it is, and the `wrapping` row of Task 2 (its `why` "reading the pull request" holds while neither `at` nor `tried` of `runs/<card>/pr.json` is newer than the session's `stop_at`; this task makes that a few seconds). Gives nothing to a later task.

**Steps, test first:**

1. Read `engine/tests/test_track_sweep.py`: `test_no_pull_request` and the tests beside it show the module's `Gh()` fake, how it is installed, and how a run with a worktree is made there. Add two tests with the same fixtures and fake:

   - `test_a_stop_reads_the_pull_request_at_once`: with `decisions.ASK_GITHUB` true (`monkeypatch.setattr`) and the fake answering one open pull request that is not a draft for the run's branch, save a reading that the sweep would still call fresh: `before = time.time(); core.save_json(runs.run_dir(card) / "pr.json", {"at": before - 60, "state": "draft", "number": 7, "url": "u", "head": "h", "done": 0, "total": 0})`. Call `track.read_at_stop(card)`. Assert `track.pr_of(card)["state"] == "ready"` and `track.pr_of(card)["at"] >= before`. This proves the read is forced inside the 180 s in which `read_pr` would otherwise keep the old reading.
   - `test_a_stop_whose_read_fails_changes_no_state`: save the same older reading, make the fake raise `core.CommandError` (as the module's own failed-read test does), call `track.read_at_stop(card)`; assert it returns None, raises nothing, `track.pr_of(card)["state"] == "draft"` and `track.pr_of(card)["tried"] >= before`.

   Run the file and see them fail (`read_at_stop` does not exist).

2. In `engine/muster/track.py`, add directly below `read_pr`:

```python
def read_at_stop(card):
    """A session of the run ended its turn: read its pull request now, whatever the age of the saved reading, so the
    row says how the pull request stands after this turn and not before it (answer's "reading the pull request" holds
    until then). Under the run's lock, as the sweep reads it, waiting out a sweep that holds it; the time of the
    reading is taken after the wait, so it is never older than the Stop. Never raises: a hook never fails the agent."""
    from . import decisions  # lazy: decisions imports runs

    try:
        with launcher.launch_lock(runs.run_dir(card), wait=decisions.CHECKS_WAIT + 2):
            run = runs.load(card)
            if is_ours(run) and not (run.get("retired") or {}).get("archived"):
                read_pr(run, time.time(), force=True)
    except Exception as error:  # noqa: BLE001 - a hook-fed record can be anything
        runs.log(f"{card} read at stop: {error}")
```

   `sweep` in the same file takes the same lock around `runs.load`, `is_ours` and `read_pr`: if one of those names has another call shape there, use the one `sweep` uses. `launch_lock(directory, wait=0)` tries again every 0.2 s for `wait` seconds while another process holds the lock, and then raises, which the `except` turns into a log line.

3. In `engine/muster/events.py`, in `hook` (not in `_full_access_hook`: on Orca, herdr and tmux that one runs inside the pane's binding lock, and a GitHub read there would make the pane's next hook wait), replace the function's last line

```python
    return bridge.wait(result[0], result[1], payload, session=result[2]) if result else 0
```

   with

```python
    if event == "stop":  # outside the binding lock above: this read takes seconds
        try:
            found = context(cwd)
            if found and found[1].get("kind") == track.KIND:
                track.read_at_stop(found[1]["card"])
        except (OSError, ValueError) as caught:  # an unreadable links file or no git: a hook never fails the agent
            log(f"read at stop: {' '.join(str(caught).split())}")
    return bridge.wait(result[0], result[1], payload, session=result[2]) if result else 0
```

   `context`, `log` and `track.KIND` are the names `_full_access_hook` in the same module already uses. Every early `return 0` in `hook` (an event that is not this run's, a subagent's event, a binding that does not match) stays before this block, so such an event reads nothing. The hook script runs in the background (`hooks/track.sh`), and `read_pr` waits at most `decisions.CHECKS_WAIT` (8 s) for GitHub, so the agent never waits for this.

4. In `engine/tests/test_track_sessions.py` add one test beside `test_stop_and_session_end_stop`, with that module's `card` fixture and `hook` helper:

```python
def test_a_stop_event_reads_the_pull_request(monkeypatch, card):
    read = []
    monkeypatch.setattr(track, "read_at_stop", read.append)
    hook(monkeypatch, card, "prompt", prompt="go")
    assert read == []
    hook(monkeypatch, card, "stop")
    assert read == [card["card"]]
```

5. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the lines you wrote.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_track_sessions.py -n 0`

## Task 4
**Web Home draws Wrapping up**

**Exists because:** Home labels every row that waits on nobody "Agent's move · An agent is working", so a run whose agent has stopped and whose checks or helpers still run reads as if an agent were typing.

**Model:** sonnet

**Files:** `home/design.js`, `home/model.js` (`toneOf`, `headline`), `home/page.js` (one CSS rule), `home/model.test.js`, `GLOSSARY.md`, `home/AGENTS.md`, and `mockups/home-redesign/v-kit2/` (added to git as it is, no edit).

**Interfaces:** takes from Task 2 the engine's row `run_state: "wrapping"`, `actor: "nobody"`, and the row the engine already gives, `run_state: "ready"`, `actor: "nobody"` (a ready pull request whose Merge request is not made yet or whose checks are unread or still run). In `home/model.js` a run object carries them as `runState` and `actor`, and `kind: "full-access"`. Gives nothing to a later task.

**Steps, test first:**

1. In `home/model.test.js`, find the test whose name starts "full access: the actor decides the group" and the tests of `toneOf` and of the headline below it (search `toneOf(`). Beside them add one test, written with the helper the full access tests there use: `covTr({ prs: [OPEN] }, { ...FA, runState, actor })` makes a track with a Full access run and sets its `group` (`FA` holds `kind: "full-access"`; for the Sandboxed case pass `kind: "sandboxed"` after `...FA`):

   - a run `{ runState: "wrapping", actor: "nobody" }` is in group `flight`, `toneOf` gives `"wrap"`, and `trackState(t).label === "Wrapping up"` and `trackState(t).headline === "Wrapping up"`;
   - a run `{ runState: "ready", actor: "nobody" }` gives the same tone, label and headline;
   - a run `{ runState: "ready", actor: "human" }` gives tone `"you"`;
   - a run `{ runState: "working", actor: "session" }`, and one `{ runState: "quiet", actor: "nobody" }`, give tone `"work"` as before;
   - a Sandboxed run (`kind: "sandboxed"`) with `{ runState: "ready", actor: "nobody" }` keeps tone `"work"`;
   - `homeRow("flight", t)` of the `wrapping` track has `tone: "idle"` and `icon: "circle-dashed"` (no spinner: no agent's turn runs), and of the `working` track still has `tone: "working"` and `icon: "loader"`.

   Name it `"full access: a run that wraps up has its own tone"`. Run `node --test home/model.test.js` and see it fail.

2. `home/design.js`: the two lines become

```js
export const TONES = ["you", "work", "wrap", "stop", "done", "idle"];
export const TONE_LABEL = { you: "Your move", work: "Agent's move", wrap: "Wrapping up", stop: "Stuck", done: "Done", idle: "Nobody is working" };
```

3. `home/model.js`: above `toneOf` add

```js
// The engine's two rows of a Full access run whose agent has stopped and whose helpers or checks still run: not the person's move yet, and no agent's turn.
const wraps = (r) => covered(r) && r.kind === "full-access" && r.actor === "nobody" && (r.runState === "wrapping" || r.runState === "ready");
```

   In `toneOf`, after the line that returns `"stop"`, add `if (t.group === "flight" && wraps(t.run)) return "wrap";`. In `headline`, directly before the line `if (tone === "work") {`, add `if (tone === "wrap") return "Wrapping up";`. The row's text below the headline is the engine's own `why` (for example "3 helpers still running"), which `runLine` already shows: change nothing there.

   In `homeRow`, in the `if (it.run) {` branch, the returned object sets `tone: ask ? "blocked" : busy ? "working" : "idle", icon: ask ? "circle-help" : busy ? "loader" : "circle"`. Add `const wrap = !ask && wraps(it.run);` on the line before the `return`, and change those two keys to `tone: ask ? "blocked" : wrap ? "idle" : busy ? "working" : "idle", icon: ask ? "circle-help" : wrap ? "circle-dashed" : busy ? "loader" : "circle"`. (`wraps` is a module-level `const`, so `homeRow` can use it although it stands further down the file.)

4. `home/page.js`: in the CSS line that holds `.t-you{--c:var(--you)}.t-work{--c:var(--link)}`, add `.t-wrap{--c:var(--muted)}` after `.t-work{…}`. Then search `home/app/views.js`, `home/page.js` and `home/model.js` for every other place that names the tone `"work"` or the class `t-work` (`grep -n '"work"\|t-work' home/*.js home/app/*.js`): `LANE_TONE`, `GROUP_TONE`, `AGENT_TONE`, the checks fact and `CHECKS` stay as they are (they are not about a run's row). If a place switches on a row's or a rail's tone and would draw nothing for `"wrap"`, give it the `"work"` drawing without the spinning animation.

5. `GLOSSARY.md`: read the entry `**Run state**:` and the entries near it for the format. Add one entry after the `**Run state**` entry's list:

```markdown
**Wrapping up**:
What Home says of a Full access run whose agent has ended its turn while its helpers (background agents it started, such as reviewers) or its pull request's checks still run. It is not the person's move yet, and it ends without a tap: when the helpers report, when the checks end, or after an hour at most for helpers that never report. The engine's rows for it are `wrapping` and a `ready` row that nobody acts on.
```

6. `home/AGENTS.md`: at the end of the last paragraph of the file (the one that starts "Home cards and the Track rail draw loop phase"), add the sentences: `A Full access run whose engine row is `wrapping`, or `ready` with the actor `nobody`, has the tone `wrap` ("Wrapping up") in In progress: `wraps` in `model.js` keys on the engine's two words and works nothing out. Home holds no timer for it.`

7. Run `node home/layout-check.mjs` (the rule of `home/AGENTS.md` after any change to the CSS). It needs Google Chrome; if it cannot start a browser, say so in your report and go on.

8. `git add mockups/home-redesign/v-kit2` (the design names it as the reference for the later stages). Add no other folder under `mockups/`.

**Verify:** `node --test home/model.test.js home/design.test.js home/track.test.js home/engine-answer.test.js`

## Not in this plan

- The other stages of the design: feedback on a tap, the new Home list and rail, the Track page and peek, the activity strip, the Floor. Each gets its own plan.
- A background shell command, or any background task type but `subagent`, as a helper. Left out on purpose (the `ponytail:` comment in `helpers`).
- Accepted limits: helpers that never report hold a run at `wrapping` for one hour (`WRAP`), then the row goes on as if they had ended. A refused Merge tap marks the pull request reading old (`track.reread`), so within 15 minutes of a Stop the row can read "reading the pull request" again until the next sweep (about a minute).
- Codex and omp: they send no `background_tasks`. For them only the pull request rules apply (Task 3, and the engine's existing `ready` row that Task 4 draws).
- A Sandboxed run's rows (`engine/muster/states.py`) are not touched. The design's open question about a Sandboxed row that flickers stays open.
- `hooks/track.sh`, `hooks/hooks.json` and `hooks/claude-hooks.json` are not changed: no new hook event is registered.
- The mockup folders other than `mockups/home-redesign/v-kit2` are not committed.

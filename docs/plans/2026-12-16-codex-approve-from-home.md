# Approve a Codex command from Home

Goal: a row of Home whose Full access run has a Codex agent stopped at its approval dialog gets Answer. Its block has Allow and Deny. A tap runs `muster approve <card> --expect <id> --allow|--deny`. `<id>` names the exact command Home showed. The engine presses one key (`y` or `esc`) only when the agent still asks for that command and the terminal's screen shows that command's dialog.

**Design:** `docs/decisions/2026-12-16-codex-approve-from-home.md`

Branch: `feat/codex-approve-from-home`

Verify the whole feature: `bash scripts/test-engine.sh && node --test herdr/mods/forge/*.test.js && node --test home/*.test.js && bash hooks/glossary.test.sh`

Facts measured live on 2026-12-16 (codex-cli 0.178.0, hc 0.1.23, herdr 0.9.5), which every task may rely on:

- Codex's approval dialog, as `hc read <terminal>` prints it (two spaces of indent, blank lines between parts):

  ```
    Would you like to run the following command?

    Environment: local

    Reason: Do you approve running exactly `touch spike-two.txt && echo done-two` outside the sandbox?

    $ touch spike-two.txt && echo done-two

  › 1. Yes, proceed (y)
    2. Yes, and don't ask again for commands that start with `touch spike-two.txt` (p)
    3. No, and tell Codex what to do differently (esc)

    Press enter to confirm or esc to cancel
  ```
- `hc keys <terminal> y --json` approves: the command runs. `hc keys <terminal> esc --json` denies: Codex prints "Conversation interrupted" and is idle within 3 s. Both print JSON such as `{"status":"blocked","turn":1}` and exit 0.
- After the `esc`, `hc send` of a text is taken by Codex as its next prompt (the open question of the design: proved, so Deny sends the reason).
- `herdr agent send-keys <TARGET> <KEY>...` is herdr's command for the same ("Use esc as the canonical Escape key name"). Not run live: herdr the TUI was not in use.
- The session file of a Codex approval (written by `track.hooked` from the `ask` event) holds `state: "asking"`, `agent: "codex"`, `address: {multiplexer, pane}` and `ask: {kind: "approval", text: "Bash: <command>", options: [], nowait: false, tool, sha}` with no `held` key. `ask.text` is `redact.secrets(f"{tool}: {detail}")[:300]` (`ask_of` in `engine/muster/track.py`).

Followed: `docs/decisions/2026-12-09-full-access-engine-record.md` (its line 72 rule is replaced for this one case by the screen guard, as the design says), `docs/decisions/2026-12-13-home-engine-actions.md` (an engine action lives in `actions.js`; the row walk), `docs/decisions/2026-12-14-agent-cannot-answer-a-permission-request.md`, `docs/learnings.md` lines 797 (strip control characters from typed text) and 209 (never trust herdr's screen-read status: this plan reads the screen text itself and matches the command).

One deviation from the design's words: `rowAction` gives `ask: "approve"` (a third value), not `"answer"`, so that each Home can tell the block to draw without looking at the requests. The button's label is still "Answer".

Two rules of this plan that the design did not have, both from the plan's review. (1) Every tap carries the id of the command Home drew (`approve.id`, the ask's `sha`: a hash of the tool and its whole input), and nothing is pressed when the agent asks for another command by then: a page can be minutes old. (2) A command whose text the engine cut at 300 characters gets no Allow and Deny (its `approve` key is null): Home could show only its start, and the person would approve an end they never saw.

A fresh worktree has no `engine/.venv`: before the first engine test run `[ -f .worktree-bootstrapped ] || (cd engine && uv sync)`.

Engine rules: `engine/AGENTS.md`. Never run pytest from the repository root: use `bash scripts/test-engine.sh <file>` with paths relative to `engine/`. Use no word that `bash hooks/glossary.test.sh` retires (in `engine/` and `docs/muster/`, the bare word "card" is retired: write `<card>` in backticks or "the run's id").

## Task 1
**A multiplexer can press one named key**

**Exists because:** the engine has no way to press a single key; `prompt` and `queue` paste text and press Enter, which in a dialog picks a wrong option.

**Model:** sonnet

**Files:** `engine/muster/multiplexers/herdr_core.py`, `engine/muster/multiplexers/herdr.py`, `engine/muster/multiplexers/__init__.py` (docstring only), `engine/tests/fake_herdr_core.py`, `engine/tests/test_herdr_core.py`, `engine/tests/test_multiplexers.py`.

**Interface given:** `press(pane_id, key) -> None` in the modules `herdr_core` and `herdr`. `key` is a key name both CLIs know (`"y"`, `"esc"`). It raises `core.CommandError` when the CLI fails. `orca.py` and `relay.py` get no `press`: a caller finds it with `getattr(mux, "press", None)`, as `pipeline.lost` finds the optional `screen`.

**Steps, test first:**

1. In `engine/tests/fake_herdr_core.py`, `HcWorld.hc_cmd` raises `AssertionError(argv)` for an unknown verb. Add a `keys` verb beside `send`: it appends the key names (the arguments after the terminal, without `--json`) to a new list `self.pressed` (set to `[]` in `__init__`) as one tuple `(terminal, *keys)` and returns `'{"status":"blocked","turn":1}'`; for a terminal the world does not have it fails the way the `send` verb does for a missing terminal.
2. In `engine/tests/test_herdr_core.py`, following `test_prompt_delivers_with_turn_proof`, add:

   ```python
   def test_press_sends_one_named_key(w):
       w.hc_live(w.clone, "muster/7", "run-x")
       assert herdr_core.press("run-x", "esc") is None
       assert w.pressed == [("run-x", "esc")]
       assert w.calls[-1] == ["hc", "keys", "run-x", "esc", "--json"]
   ```
3. In `engine/tests/test_multiplexers.py`, beside the test that fakes `herdr.result` for `queue`, add:

   ```python
   def test_herdr_press_is_send_keys(monkeypatch):
       seen = []
       monkeypatch.setattr(core, "run", lambda argv, **kw: seen.append(argv) or "")
       assert herdr.press("p_1", "y") is None
       assert seen == [["herdr", "agent", "send-keys", "p_1", "y"]]


   def test_only_the_two_herdr_modules_press(monkeypatch):
       from muster.multiplexers import herdr_core, orca, relay
       assert callable(herdr.press) and callable(herdr_core.press)
       assert not hasattr(orca, "press") and not hasattr(relay, "press")
   ```
   That file imports `core` and `herdr` inside each test (`import muster.core as core`, `import muster.multiplexers.herdr as herdr`, as its queue test does): do the same at the top of each new test.
4. Run both test files: the new tests fail (no `press`).
5. Implement. In `herdr_core.py`, after `queue`:

   ```python
   def press(pane_id, key):
       """Press one named key (y, esc) in a terminal: `hc keys`. Unlike send it pastes nothing and presses no Enter."""
       core.run(["hc", "keys", pane_id, key, "--json"], timeout=10)
   ```
   In `herdr.py`, after `queue`:

   ```python
   def press(pane_id, key):
       """Press one named key (y, esc) in an agent's pane: `herdr agent send-keys`."""
       core.run(["herdr", "agent", "send-keys", pane_id, key])
   ```
   `herdr_core.screen` passes the same keyword: `core.run(["hc", "read", pane_id], timeout=10)`. Before you write them, check both command lines against `hc keys --help` and `herdr agent send-keys --help` (the root `AGENTS.md` rule for any multiplexer flag); if herdr is not installed, say so in the report.
6. In the docstring at the head of `engine/muster/multiplexers/__init__.py`, after the line about the optional `screen(pane) -> text`, add one line in the same style: `press(pane, key)`: optional; presses one named key (`y`, `esc`) and pastes nothing. Only `muster approve` calls it, after it read `screen`. herdr-core and herdr have it; a multiplexer without it is never asked.

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_core.py tests/test_multiplexers.py`

## Task 2
**The engine says when a run has a Codex approval that a key can answer**

**Exists because:** Home must not decide by itself when a key press is safe; without an engine key it would have to read session files or guess from the state text.

**Model:** sonnet

**Files:** `engine/muster/track.py`, `engine/muster/status.py`, `engine/tests/test_track_approve.py` (new), `engine/tests/test_track_reply.py` (one assertion), `engine/tests/test_status.py` (one assertion), `engine/tests/contract/status/files.json`, `engine/tests/contract/status/release.json`, `engine/tests/contract/status/unknown-api.json` (only if its runs carry a `reply` key), `herdr/mods/forge/contract.test.js` (the `RUN` list), `docs/muster/reference.md`.

**Interface taken:** `press` of Task 1 and the optional `screen` the multiplexer modules already have (only their existence, through `getattr`).

**Interface given:**
- `track.approve_of(run, now) -> dict | None`: the session file (a dict) of the run's Codex session whose approval dialog a key can answer, else None.
- In `muster status --json`, every run has a new key `approve`, placed directly before `reply`: `null`, or `{"text": "<the ask's text>", "id": "<the ask's sha>"}`. A Sandboxed run always has `null`. `id` is the `sha` that `ask_of` already saves in the session file (`fingerprint(tool, tool_input)`): it names the tool and its whole input, so two different commands never share it.

**Steps, test first:**

1. New file `engine/tests/test_track_approve.py`. Copy from the head of `engine/tests/test_track_reply.py`: its imports (with the `# noqa: F401` fixture imports `board, clone` from `tests.test_runs` and `tree` from `tests.test_track`, and `hook` from `tests.test_track_sessions`), `ADDRESS`, the whole `card` fixture (it is defined in that file, takes `standalone_home, board, tree`, and calls `config.load_file()` and `track.make`) and the `snap` helper. Do not copy its `Fake` class or its `fake` fixture. The hook helper saves the payload's `agent` in the session file (`track.hooked` reads `payload.get("agent")`), and a `PostToolUse` of the same tool and input ends a Codex ask (its `sha` matches). Add:

   ```python
   class Mux:
       """A multiplexer that can read a screen and press a key."""
       def __init__(self):
           self.shown, self.pressed, self.prompts, self.raises, self.blocked, self.alive = "", [], [], None, 0, True

       def agent(self, pane):
           return {"pane": pane, "agent_status": "blocked"} if self.alive else None

       def screen(self, pane):
           return self.shown

       def press(self, pane, key):
           if self.raises:
               raise self.raises
           self.pressed.append((pane, key))

       def prompt(self, pane, text):
           if self.blocked:
               self.blocked -= 1
               raise multiplexers.Blocked("dialog")
           self.prompts.append((pane, text))


   @pytest.fixture
   def mux(monkeypatch, card):
       m = Mux()
       monkeypatch.setattr(multiplexers, "get", lambda name: m)
       return m


   def asks(monkeypatch, card, command="touch x", agent="codex", **extra):
       hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", agent=agent, address=ADDRESS, **extra)
       hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", agent=agent,
            tool_input={"command": command, "description": "why"}, address=ADDRESS, **extra)


   def of(card):
       return track.approve_of(runs.load(card["card"]), time.time())


   def test_a_codex_approval_with_a_terminal_can_be_answered(card, mux, monkeypatch):
       asks(monkeypatch, card)
       ask = of(card)["ask"]
       assert ask["text"] == "Bash: touch x" and isinstance(ask["sha"], str) and ask["sha"]
       run = snap(card)
       assert run["approve"] == {"text": "Bash: touch x", "id": ask["sha"]} and run["reply"] is False
       assert list(run)[-4:] == ["approve", "reply", "problems", "worktree_own"]


   def test_no_approval_no_key(card, mux, monkeypatch):
       assert of(card) is None and snap(card)["approve"] is None      # no session at all
       hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", agent="codex", address=ADDRESS)
       assert of(card) is None                                        # working
       hook(monkeypatch, card, "stop", agent="codex", address=ADDRESS)
       assert of(card) is None and snap(card)["approve"] is None      # waiting


   def test_only_codex(card, mux, monkeypatch):
       asks(monkeypatch, card, agent="claude")
       assert of(card) is None


   def test_a_session_with_no_terminal_address(card, mux, monkeypatch):
       hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", agent="codex",
            tool_input={"command": "touch x"})
       assert of(card) is None


   def test_a_multiplexer_that_cannot_press(card, monkeypatch):
       class NoPress:
           def screen(self, pane):
               return ""
       monkeypatch.setattr(multiplexers, "get", lambda name: NoPress())
       asks(monkeypatch, card)
       assert of(card) is None and snap(card)["approve"] is None


   def test_an_unknown_multiplexer_name(card, monkeypatch):
       asks(monkeypatch, card)
       def boom(name):
           raise config.ConfigError("no such multiplexer")
       monkeypatch.setattr(multiplexers, "get", boom)
       assert of(card) is None


   def test_a_command_too_long_to_show_whole(card, mux, monkeypatch):
       asks(monkeypatch, card, command="echo " + "a" * 400)   # the ask's text is cut at 300 characters
       assert of(card) is None and snap(card)["approve"] is None


   def test_two_commands_have_two_ids(card, mux, monkeypatch):
       asks(monkeypatch, card, command="touch x")
       first = snap(card)["approve"]["id"]
       asks(monkeypatch, card, command="touch y")
       assert snap(card)["approve"] == {"text": "Bash: touch y", "id": of(card)["ask"]["sha"]} and snap(card)["approve"]["id"] != first


   def test_the_tools_own_end_closes_it(card, mux, monkeypatch):
       asks(monkeypatch, card)
       hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", agent="codex",
            tool_input={"command": "touch x"}, address=ADDRESS)
       assert of(card) is None
   ```
   If `config.ConfigError` is not where `multiplexers.get` takes its error from, import the class `multiplexers/__init__.py` raises (`raise ConfigError(...)` in `get`) from the module that file imports it from. If the `hook` helper needs a `session_id`, it has a default: pass none.
2. In `engine/tests/test_track_reply.py`, `test_waiting_takes_a_prompt` asserts `list(snap(card))[-3:] == ["reply", "problems", "worktree_own"]`: it still holds. Add to that test: `assert snap(card)["approve"] is None`. In `engine/tests/test_status.py` one test asserts the last eight keys of a run (`list(run)[-8:] == ["run_state", "problem", "actor", "why", "kind", "reply", "problems", "worktree_own"]`): change it to the last nine, with `"approve"` between `"kind"` and `"reply"`. Search `engine/tests` for any other assertion on that key order (`rg -n '"reply", "problems"' engine/tests`) and change it the same way.
3. Run `bash scripts/test-engine.sh tests/test_track_approve.py`: it fails (no `approve_of`).
4. In `engine/muster/track.py`, directly after `reply_to`, add:

   ```python
   def approve_of(run, now):
       """The Codex session whose open approval dialog a key can answer (`muster approve`), or None. Codex's
       PermissionRequest hook only reports (hooks/track.sh: a held hook hides Codex's own prompt), so there is no
       request to answer: the dialog is answered by one key in its terminal. Only a multiplexer that can read the
       screen and press a key qualifies (design docs/decisions/2026-12-16-codex-approve-from-home.md)."""
       from . import multiplexers  # lazy, as in gone()

       if answer(run, now)["state"] != "asking":
           return None
       asking = next((s for s in sessions(run["card"]) if not s.get("gone") and s.get("state") == "asking"), None)  # the session answer() names
       ask, address = (asking or {}).get("ask") or {}, (asking or {}).get("address")
       text, sha = ask.get("text"), ask.get("sha")
       if (asking is None or asking.get("agent") != "codex" or ask.get("kind") != "approval" or ask.get("held")
               or not isinstance(text, str) or len(text) >= ASK_CUT  # cut: Home could show only its start
               or not isinstance(sha, str) or not sha or not isinstance(address, dict)
               or not isinstance(address.get("multiplexer"), str) or not isinstance(address.get("pane"), str)):
           return None
       try:
           mux = multiplexers.get(address["multiplexer"])
       except Exception:  # noqa: BLE001 - a multiplexer name this engine does not know
           return None
       return asking if callable(getattr(mux, "press", None)) and callable(getattr(mux, "screen", None)) else None
   ```
   `answer` in the same file finds its `asking` session with the same expression (`live = [s for s in found if not s.get("gone")]`, then the first with `state == "asking"`). `approve_of` has no check of `decisions.open_requests`, on purpose: a Codex approval makes no request. Also in this step: `ask_of` cuts with the literal `[:300]` twice. Add the module constant `ASK_CUT = 300  # an ask's text is cut to this many characters` above `ask_of` and use it in both cuts and in `approve_of`.
5. In `engine/muster/status.py`: in `ours`, before the `return`, add `approving = track.approve_of(rec, now)`, and in the returned dict put `"approve": {"text": approving["ask"]["text"], "id": approving["ask"]["sha"]} if approving else None,` directly before `"reply"`. In `entry` (the Sandboxed run's dict, which ends `"kind": "sandboxed", "reply": False}`) put `"approve": None,` directly before `"reply"`. If any other function in `status.py` builds a run dict with a `"reply"` key, give it `"approve": None` before it too.
6. Contract. In `herdr/mods/forge/contract.test.js`, the list `RUN`: insert `"approve"` directly before `"reply"`. In `engine/tests/contract/status/files.json` and `release.json` (and `unknown-api.json` if its runs have `"reply"`), add `"approve": null,` directly before every run's `"reply"` key, keeping the file's formatting. `engine/tests/test_contract.py` rebuilds these worlds and compares shapes, so every run there must print `null`: none of its worlds has a Codex approval.
7. `docs/muster/reference.md`, the long sentence that lists the run keys ("… and `kind` (…) and `reply` (true when `muster reply` would send now …)"): insert, between the `kind` part and the `reply` part, " and `approve` (null, or `{"text", "id"}` when a Codex agent of a Full access run shows its approval dialog in a terminal of the Herdr desktop app or herdr, where `muster approve` can press the key; `text` is the tool and its whole command, and a command too long to show whole (300 characters with the tool's name) gives null; `id` names that exact command and goes back as `--expect`; Home shows Allow and Deny when it is set)". The exact place: directly before the words " and `reply` (true when".

**Verify:** `bash scripts/test-engine.sh tests/test_track_approve.py tests/test_track_reply.py tests/test_status.py tests/test_contract.py && node --test herdr/mods/forge/contract.test.js`

## Task 3
**`muster approve <card> --expect <id> --allow | --deny [--message <text>]`**

**Exists because:** the key press and its guard must be one engine command: a Home that pressed the key itself could approve a different command than the one it showed.

**Model:** sonnet

**Files:** `engine/muster/track.py`, `engine/muster/cli.py`, `engine/tests/test_cli.py` (its `WIRED` table), `engine/tests/test_track_approve.py` (the file Task 2 made: add tests, change none), `docs/muster/reference.md`.

**Interface taken:** `track.approve_of(run, now)` (Task 2): a session dict with `["address"]["multiplexer"]`, `["address"]["pane"]`, `["ask"]["text"]` (never cut) and `["ask"]["sha"]`, or None. `mux.agent(pane)` gives a dict, or None when no agent is in the pane. `alive(pid, started)` in `track.py`. `mux.screen(pane) -> text`, `mux.press(pane, key)` (Task 1), `mux.prompt(pane, text)` which raises `multiplexers.Blocked` while a dialog is open. The test file's `Mux` class, `mux` fixture and `asks` helper.

**Interface given:** the command. It prints exactly one line on stdout and returns 0 only for the lines marked (0):
- `Allowed.` (0)
- `Denied.` (0)
- `Denied. The reason was sent to the agent.` (0)
- `Denied. The reason was not sent: use Reply` (1)
- `Not sent: an agent cannot approve a command; the person does it in Home or in the agent's terminal` (1)
- `Not sent: this is not a Full access run` (1)
- `Not sent: the agent has no approval open that Home can answer` (1)
- `Not sent: the agent asks for another command now. Look again before you answer` (1)
- `Not sent: the agent's session is gone` (1)
- `Not sent: the agent's terminal does not show this approval now. Look at the agent's terminal` (1)
- `Delivery could not be confirmed: look at the agent's terminal` (1)

**Steps, test first:**

1. Append to `engine/tests/test_track_approve.py`:

   ```python
   DIALOG = """
     Would you like to run the following command?

     Environment: local

     Reason: May I run $ this?

     $ {command}

   › 1. Yes, proceed (y)
     2. Yes, and don't ask again for commands that start with `touch` (p)
     3. No, and tell Codex what to do differently (esc)

     Press enter to confirm or esc to cancel
   """


   def tap(card, *flags, expect=None):
       expect = expect if expect is not None else ((of(card) or {}).get("ask") or {}).get("sha") or "none"
       return cli.standalone(["approve", card["card"], "--expect", expect, *flags])


   @pytest.fixture(autouse=True)
   def no_agent(monkeypatch):
       monkeypatch.delenv("MUSTER_PANE", raising=False)
       monkeypatch.delenv("MUSTER_RELAY", raising=False)
       monkeypatch.setattr(time, "sleep", lambda s: None)


   def test_allow_presses_y(card, mux, monkeypatch, capsys):
       asks(monkeypatch, card)
       mux.shown = "old lines\n" + DIALOG.format(command="touch x")
       assert tap(card, "--allow") == 0
       assert mux.pressed == [("t1", "y")] and mux.prompts == []
       assert capsys.readouterr().out.strip() == "Allowed."


   def test_deny_presses_esc(card, mux, monkeypatch, capsys):
       asks(monkeypatch, card)
       mux.shown = DIALOG.format(command="touch x")
       assert tap(card, "--deny") == 0
       assert mux.pressed == [("t1", "esc")] and mux.prompts == []
       assert capsys.readouterr().out.strip() == "Denied."


   def test_deny_sends_the_reason_once_the_dialog_is_gone(card, mux, monkeypatch, capsys):
       asks(monkeypatch, card)
       mux.shown, mux.blocked = DIALOG.format(command="touch x"), 2
       assert tap(card, "--deny", "--message", "  use\x1b mv\n instead ") == 0
       assert mux.pressed == [("t1", "esc")] and mux.prompts == [("t1", "use mv instead")]
       assert capsys.readouterr().out.strip() == "Denied. The reason was sent to the agent."


   def test_a_reason_that_never_gets_in(card, mux, monkeypatch, capsys):
       asks(monkeypatch, card)
       mux.shown, mux.blocked = DIALOG.format(command="touch x"), 99
       assert tap(card, "--deny", "--message", "no") == 1
       assert mux.pressed == [("t1", "esc")] and mux.prompts == []
       assert capsys.readouterr().out.strip() == "Denied. The reason was not sent: use Reply"


   def test_a_long_command_wraps_on_the_screen(card, mux, monkeypatch):
       command = "git add docs/a.md docs/b.md && git commit -m 'plan: x' && git push -u origin HEAD"
       asks(monkeypatch, card, command=command)
       mux.shown = DIALOG.format(command=command.replace(" && ", " &&\n  "))
       assert tap(card, "--allow") == 0 and mux.pressed == [("t1", "y")]


   @pytest.mark.parametrize("screen", [
       "",                                                        # nothing
       "› Ask Codex to do anything",                              # the dialog was answered in the terminal
       DIALOG.format(command="touch x && rm -rf y"),              # another command that starts the same
       DIALOG.format(command="touch y"),                          # another command
       DIALOG.format(command="touch x").replace("Yes, proceed (y)", "Yes"),  # not the dialog this code knows
       DIALOG.format(command="touch x") + DIALOG.format(command="touch y"),  # an older dialog above a newer one
       DIALOG.format(command="touchx"),                           # white space removed, it would read the same
   ])
   def test_the_guard_presses_nothing(screen, card, mux, monkeypatch, capsys):
       asks(monkeypatch, card)
       mux.shown = screen
       assert tap(card, "--allow") == 1 and tap(card, "--deny") == 1
       assert mux.pressed == []
       assert capsys.readouterr().out.splitlines() == ["Not sent: the agent's terminal does not show this approval now. Look at the agent's terminal"] * 2


   def test_a_dollar_inside_the_command(card, mux, monkeypatch):
       command = "awk '{print $ 1}' a.txt"
       asks(monkeypatch, card, command=command)
       mux.shown = DIALOG.format(command=command)
       assert tap(card, "--allow") == 0 and mux.pressed == [("t1", "y")]


   def test_a_tap_for_a_command_the_agent_no_longer_asks(card, mux, monkeypatch, capsys):
       asks(monkeypatch, card, command="touch x")
       old = of(card)["ask"]["sha"]                      # what a page drawn now would send back
       asks(monkeypatch, card, command="rm -rf y")       # the agent asks for another command; the page is still open
       mux.shown = DIALOG.format(command="rm -rf y")     # and the terminal shows that newer dialog
       assert tap(card, "--allow", expect=old) == 1 and mux.pressed == []
       assert capsys.readouterr().out.strip() == "Not sent: the agent asks for another command now. Look again before you answer"


   def test_the_session_is_gone(card, mux, monkeypatch, capsys):
       asks(monkeypatch, card)
       mux.shown, mux.alive = DIALOG.format(command="touch x"), False
       assert tap(card, "--allow") == 1 and mux.pressed == []
       assert capsys.readouterr().out.strip() == "Not sent: the agent's session is gone"


   def test_refusals(card, mux, monkeypatch, capsys):
       assert tap(card, "--allow") == 1
       assert capsys.readouterr().out.strip() == "Not sent: the agent has no approval open that Home can answer"
       assert cli.standalone(["approve", "t_nope", "--expect", "x", "--allow"]) == 1
       assert capsys.readouterr().out.strip() == "Not sent: this is not a Full access run"
       asks(monkeypatch, card)
       mux.shown = DIALOG.format(command="touch x")
       monkeypatch.setenv("MUSTER_RELAY", "abc")
       assert tap(card, "--allow") == 1 and mux.pressed == []
       assert capsys.readouterr().out.startswith("Not sent: an agent cannot approve a command")
       monkeypatch.delenv("MUSTER_RELAY")
       mux.raises = core.CommandError("boom")
       assert tap(card, "--allow") == 1
       assert capsys.readouterr().out.strip() == "Delivery could not be confirmed: look at the agent's terminal"


   def test_allow_or_deny_is_required(card, mux):
       with pytest.raises(SystemExit):
           tap(card)
       with pytest.raises(SystemExit):
           tap(card, "--allow", "--deny")
       with pytest.raises(SystemExit):
           cli.standalone(["approve", card["card"], "--allow"])   # no --expect
   ```
   `cli.standalone` does not catch argparse's `SystemExit`, so a usage error raises it.
2. Run `bash scripts/test-engine.sh tests/test_track_approve.py`: the new tests fail.
3. In `engine/muster/track.py`:

   a. `reply` cleans its text with two lines (a generator `words = (...)` and `text = " ".join(...)`, under the comment "one line: a newline pasted into a terminal can submit half a message; no control character …"). Move them, with that comment, into a module function directly above `reply` and call it from `reply` (`text = one_line(args.text)`):

   ```python
   def one_line(text):
       # one line: a newline pasted into a terminal can submit half a message; no control character (ESC ends a bracketed
       # paste early, Ctrl-C interrupts the agent)
       words = ("".join(ch for ch in word if ch >= " " and not "\x7f" <= ch <= "\x9f") for word in (text or "").split())
       return " ".join(word for word in words if word)
   ```
   b. Directly after `approve_of`, add (`re` must be imported at the head of the file; add `import re` if it is not):

   ```python
   # Codex 0.178's approval dialog as its terminal shows it (seen live, 2026-12-16): this heading, lines of text, "$ <command>",
   # then the options, the first of which is PROCEED. Another Codex with other words reads as "not shown": nothing is pressed.
   DIALOG, PROCEED = "Would you like to run the following command?", "Yes, proceed (y)"


   def shown(screen, text):
       """Whether the terminal's last approval dialog is for exactly the command the ask names (text: "<tool>: <command>",
       never cut: approve_of gives no cut text). The command is what stands between the first line that starts with "$ "
       and the first option. Line ends and the spaces around them are ignored, because the terminal wraps a long command;
       spaces inside a line are kept, so "touch x" is not "touchx"."""
       tail = screen[screen.rfind(DIALOG):] if DIALOG in screen else ""
       end = tail.find(PROCEED)
       first = re.search(r"(?m)^[ \t]*\$ ", tail[:end]) if end > 0 else None
       want = text.split(": ", 1)[1] if ": " in text else ""
       if first is None or not want.strip():
           return False
       body = re.sub(r"›?\s*1\.\s*$", "", tail[first.end():end])  # less the first option's own "› 1."
       flat = lambda t: " ".join(part.strip() for part in t.strip().splitlines() if part.strip())  # noqa: E731
       return flat(body) == flat(want) or flat(body).replace(" ", "") == flat(want).replace(" ", "") and "\n" in body.strip()


   def approve(args):
       """`muster approve <card> --expect <id> --allow | --deny [--message <text>]`: answer the approval dialog of the run's Codex
       agent with one key in its terminal (y, or esc), only when the agent still asks for the command Home drew (--expect: the
       id from the status's approve key) and the terminal's screen shows the dialog for that command.
       Prints one line for Home; 0 when the key was pressed (and, with a reason, the reason was sent)."""
       from . import multiplexers  # lazy, as in gone()

       os.environ.pop("HC_TERMINAL_ID", None)  # inside an hc terminal, `hc send` wraps the reason in <hc from="…">

       def say(line, code=1):
           print(line)
           return code

       if core.agent_calling():  # as inbox.answer refuses a permission request: the person approves, never an agent
           return say("Not sent: an agent cannot approve a command; the person does it in Home or in the agent's terminal")
       try:
           run = runs.load(args.card)
       except (OSError, ValueError):  # no run.json, or a broken one
           run = None
       if not isinstance(run, dict) or not is_ours(run):
           return say("Not sent: this is not a Full access run")
       target = approve_of(run, time.time())
       if target is None:
           return say("Not sent: the agent has no approval open that Home can answer")
       if target["ask"]["sha"] != args.expect:  # the page that was tapped drew another command (a page can be minutes old)
           return say("Not sent: the agent asks for another command now. Look again before you answer")
       pane = target["address"]["pane"]
       if not alive(target.get("pid"), target.get("started")):  # as reply: an agent in that pane now would be another one (#465)
           return say("Not sent: the agent's session is gone")
       try:
           mux = multiplexers.get(target["address"]["multiplexer"])
           if mux.agent(pane) is None:
               return say("Not sent: the agent's session is gone")
           if not shown(mux.screen(pane), target["ask"]["text"]):
               return say("Not sent: the agent's terminal does not show this approval now. Look at the agent's terminal")
           # ponytail: the dialog can change between the read and the key (a person answers it in the terminal in that
           # instant); the multiplexers have no "press only if the screen is still this" call.
           mux.press(pane, "y" if args.allow else "esc")
       except Exception as error:  # noqa: BLE001 - core.CommandError, or a multiplexer name this engine does not know
           core.log("track", f"{args.card} approve: {' '.join(str(error).split())}")
           return say("Delivery could not be confirmed: look at the agent's terminal")
       if args.allow:
           return say("Allowed.", 0)
       reason = one_line(args.message)
       if not reason:
           return say("Denied.", 0)
       for _ in range(10):  # Codex closes the dialog a moment after the key; until then the multiplexer refuses the text
           try:
               mux.prompt(pane, reason)
               return say("Denied. The reason was sent to the agent.", 0)
           except multiplexers.Blocked:
               time.sleep(0.5)
           except Exception as error:  # noqa: BLE001 - as above
               core.log("track", f"{args.card} approve reason: {' '.join(str(error).split())}")
               break
       return say("Denied. The reason was not sent: use Reply")
   ```
   `reply` catches the same two errors around the same `runs.load` call. About the last line of `shown`: a command on one screen line must equal the ask's command with its spaces (so `touchx` is not `touch x`); only when the terminal wrapped the command over several lines may the comparison ignore spaces, because a wrap can fall where there was no space. Keep that line as written and make `test_a_long_command_wraps_on_the_screen` and the `touchx` case of `test_the_guard_presses_nothing` both pass. A command that itself holds a line that starts with `$ `, or whose text `redact.secrets` changed, is refused ("does not show this approval now"): that is the safe side, and the person answers in the terminal.
4. In `engine/muster/cli.py`: add `"approve": ("track", "approve"),` to `SUBCOMMANDS` beside `"reply"`, and after the `reply` parser:

   ```python
   p = sub.add_parser("approve", help="answer the approval dialog of a Full access run's Codex agent with one key")
   p.add_argument("card")
   p.add_argument("--expect", required=True, help="the id of the command Home drew: the status's approve.id")
   how = p.add_mutually_exclusive_group(required=True)
   how.add_argument("--allow", action="store_true")
   how.add_argument("--deny", action="store_true")
   p.add_argument("--message", help="with --deny: the reason, sent to the agent as its next message")
   ```
   In `engine/tests/test_cli.py`, the table `WIRED` must equal `cli.SUBCOMMANDS`: add `"approve": "track.approve"` beside its `reply` entry, in that table's own form.
5. `docs/muster/reference.md`: in the commands table, directly under the row for `muster reply <card> --text <text>`, add a row in the same three-column shape: command `muster approve <card> --expect <id> --allow \| --deny [--message <text>]` (inside a table cell the bar is written `\|`), caller `Home`, and text: "Answers the approval dialog of a Full access run's Codex agent with one key in its terminal: `y` for `--allow`, `esc` for `--deny`. `--expect` is the `id` of the run's `approve` key as Home drew it: when the agent asks for another command by then, nothing is pressed. It then reads the terminal's screen and presses nothing unless the last dialog there is for exactly that command. With `--deny --message` the reason is then sent as the agent's next message. Prints one line: `Allowed.`, `Denied.` or `Denied. The reason was sent to the agent.` (exit 0), or `Denied. The reason was not sent: use Reply`, `Not sent: …` or `Delivery could not be confirmed: look at the agent's terminal` (exit 1). Refused for a calling agent, and unless the run's `approve` key is set (the Herdr desktop app and herdr only)."
6. Run the engine lint: `cd engine && uv run ruff check muster tests` and fix what it names in the lines this task added (leave any older finding as it is, and name it in the report).

**Verify:** `bash scripts/test-engine.sh tests/test_track_approve.py tests/test_track_reply.py tests/test_cli.py tests/test_surfaces_doc.py`

## Task 4
**Home's model, its engine action, and native Home's Allow and Deny**

**Exists because:** the row has no button today; and the row walk (`row-action.test.js`) fails a kind of row that one Home does not map, so the model, the action and native Home's mapping change together.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/actions.js`, `herdr/mods/forge/load.js` (one comment), `herdr/mods/forge/main.js`, `herdr/mods/forge/row-action.test.js`, `herdr/mods/forge/load.test.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/approve-block.test.js` (new), `herdr/mods/forge/AGENTS.md`. Read `herdr/mods/forge/AGENTS.md` first.

**Interface taken:** a run of `muster status --json` has `approve`: null or `{text, id}` (Task 2). The command `muster approve <card> --expect=<id> --allow` or `--deny [--message=<text>]` prints one line and exits 0 or 1 (Task 3).

**Interface given (Task 5 uses these):**
- `model.js`: a normalised run has `approve: {text, id} | null`. A Home row (`homeRow`) has `approve: {card, text, id} | null` beside its `reply`. `rowAction(...).ask` is `"answer"`, `"approve"`, `"reply"` or null, in that order of precedence. `export const approveArgv = (run, input)`.
- The loader core: `core.approve(card, input, { on, call })` with `input` = `{ expect, allow: true }` or `{ expect, deny: true, message }`, where `expect` is the `id` of the approval the surface drew; it gives `{ refused: <text> }` or `{ done: { text, bad } }`, as `reply` does.

**Steps, test first:**

1. `herdr/mods/forge/row-action.test.js`, in `CASES`, after "a Full access run that takes a Reply":

   ```js
   C("a Full access run whose Codex agent asks to approve a command", "needs", "run::t_apr:/r/forge", track({ path: "/w/apr", branch: "feat/apr", run: { card: "t_apr", state: "asking", runState: "asking", actor: "human", kind: "full-access", reply: false, approve: { text: "Bash: touch x", id: "s1" } }, agents: [{ address: "t9", status: "blocked" }] }), { ask: "approve", kind: "tab", label: "Open tab", web: focus("run::t_apr:/r/forge", "Open tab"), native: "Answer" }, { approve: { card: "t_apr", text: "Bash: touch x", id: "s1" } }),
   ```
   Web Home keeps the row's own step beside the block (the person away from the machine needs the button to the agent's tab when the engine says "look at the agent's terminal"), so `actOf` is not changed: it returns null only for `"answer"`. `kind`, `label` and `web` above are what the case "a run that owns its worktree" has for the same shape of item; if the walk gives this item another step (`rowStep` decides it from the item, and this task does not change `rowStep`), set all three to what the walk gives for the same item without `approve`.
2. `herdr/mods/forge/load.test.js`, after the test "reply: the command, its refusals and its printed line", with the same helpers (`engineOf`, `e.L`, `e.sent()`, `e.reads()`, `bad`):

   ```js
   test("approve: the command, its refusals and its printed line", async () => {
     const run = { card: "t_1", approve: { text: "Bash: touch x", id: "s1" } }, x = { expect: "s1" };
     let e = engineOf([], [run]);
     assert.deepEqual(await e.L.approve("t_1", { ...x, allow: true }, e.o), { done: { text: "done", bad: false } });
     assert.deepEqual(await e.L.approve("t_1", { ...x, deny: true, message: "  use mv " }, e.o), { done: { text: "done", bad: false } });
     assert.deepEqual(await e.L.approve("t_1", { ...x, deny: true, message: " " }, e.o), { done: { text: "done", bad: false } });
     assert.deepEqual(e.sent(), [["approve", "t_1", "--expect=s1", "--allow"], ["approve", "t_1", "--expect=s1", "--deny", "--message=use mv"], ["approve", "t_1", "--expect=s1", "--deny"]]);
     assert.deepEqual(e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 60000 }); assert.equal(e.reads(), 3);
     assert.deepEqual(await e.L.approve("t_1", x, e.o), { refused: "Allow or deny." });
     assert.deepEqual(await e.L.approve("t_1", { expect: "s0", allow: true }, e.o), { refused: "The agent asks for another command now. Look again before you answer." });
     assert.deepEqual(await e.L.approve("t_1", { allow: true }, e.o), { refused: "The agent asks for another command now. Look again before you answer." });
     assert.deepEqual(await e.L.approve("t_9", { ...x, allow: true }, e.o), { refused: "That approval is gone. Nothing was sent." });
     assert.equal(e.sent().length, 3); // no refusal ran a command
     e = engineOf([], [{ card: "t_1", approve: null }]);
     assert.deepEqual(await e.L.approve("t_1", { ...x, allow: true }, e.o), { refused: "That approval is gone. Nothing was sent." }); assert.deepEqual(e.sent(), []);
     e = engineOf([], [run], (cmd) => (cmd === "muster" ? { code: 1, stdout: "Not sent: look", stderr: "" } : bad));
     assert.deepEqual(await e.L.approve("t_1", { ...x, allow: true }, e.o), { done: { text: "Not sent: look", bad: true } });
   });
   ```
   The reply test beside it shows what `engine()` in `actions.js` gives for a printed line and an exit code (its helper `printed`); if a non-zero exit with a printed line gives another `text` than the line itself, assert what `printed` gives for `reply` in that case. Also in `load.test.js`, near the assertions that `main.js` calls `this.core.reply(` and never `replyArgv(`, add the same two for `this.core.approve(` and `approveArgv(`.
3. `herdr/mods/forge/model.test.js`: add one test, beside the test that checks `reply` on a normalised run (search the file for `reply: true`; it calls the file's own helper for a status object, near line 1269), that the normalising gives `approve: { text: "Bash: touch x", id: "s1" }` for a run with `approve: { text: "Bash: touch x", id: "s1", more: 1 }`, and `approve: null` for a run with `approve: null`, with no `approve` key, with `approve: "yes"`, and with `approve: { text: "Bash: touch x" }` (no id: an approval Home cannot name is not offered); and, with `const run = { card: "t_1", approve: { text: "t", id: "s1" } }`, that `approveArgv(run, { allow: true })` is `{ argv: ["approve", "t_1", "--expect=s1", "--allow"] }`, `approveArgv(run, { deny: true, message: " no " })` is `{ argv: ["approve", "t_1", "--expect=s1", "--deny", "--message=no"] }`, and `approveArgv(run, {})` is `{ error: "Allow or deny." }`.
4. New file `herdr/mods/forge/approve-block.test.js`. Read `herdr/mods/forge/answer-block.test.js` and `herdr/mods/forge/answer-line.test.js` first and build it with the same helpers from `fake-herdr.js` (`home`, `tap`, `walk`, `find`, `drawing`, `runRow`) and the same way those tests seed a run, type into a field, tap a button by its label and stand in for the `muster` command: every one of those moves has an example in those two files, and this file invents no new helper. The run is `runRow`'s (or those tests' own seed) with these keys set over it: `card: "t_apr", kind: "full-access", run_state: "asking", actor: "human", why: "the agent asks you to approve: Bash: touch x", reply: false, approve: { text: "Bash: touch x", id: "s1" }`. It proves, each as its own `test`:
   - the row's button is labelled "Answer"; a tap on it draws a block that holds the text "Permission", the text "Bash: touch x", a button "Allow", a button "Deny" and one field with the placeholder "reason, if you deny"; a second tap closes it;
   - a tap on Allow runs `muster` with `["approve", "t_apr", "--expect=s1", "--allow"]` exactly once, and the line the command printed ("Allowed.") is drawn under the row afterwards;
   - text typed into the field and a tap on Deny run `["approve", "t_apr", "--expect=s1", "--deny", "--message=<the text>"]`;
   - when the next status gives the run `approve: { text: "Bash: rm -rf y", id: "s2" }` while the block is open, the next render draws "Bash: rm -rf y", and a tap on Allow then sends `--expect=s2` (the id of the text that is drawn, never the id from when the block was opened);
   - when the next status has `approve: null` for the run, the next render draws no block and Home's keys work again (assert what `answer-block.test.js` asserts for a request that left: `ask.typing` is false and `ask.open` is null);
   - a render makes and releases no field (the rule `fake-herdr.js` enforces: the file's existing tests show how a broken rule fails).
5. Run `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js herdr/mods/forge/approve-block.test.js`: the new tests fail.
6. `herdr/mods/forge/model.js`:
   - where a run is normalised (`kind: str(r.kind), reply: r.reply === true,`), add after `reply`: `approve: r.approve && typeof r.approve === "object" && typeof r.approve.text === "string" && typeof r.approve.id === "string" && r.approve.id ? { text: r.approve.text, id: r.approve.id } : null,`
   - after `replyArgv`, add:

     ```js
     // The arguments of an approval (engine/muster/track.py approve): one key in the terminal of a Full access run's Codex agent. The engine's approve key says when; Home never decides that.
     // --expect: the id of the approval as the engine has it now; actions.js approve first checks it is the one the surface drew.
     export const approveArgv = (run, input) => { const base = ["approve", run.card, `--expect=${run.approve.id}`]; return input?.allow ? { argv: [...base, "--allow"] }
       : input?.deny ? { argv: [...base, "--deny", ...(String(input.message ?? "").trim() ? [`--message=${String(input.message).trim()}`] : [])] } : { error: "Allow or deny." }; };
     ```
   - in `homeRow`, the run row ends `reply: it.run.reply ? it.run.card : null`: add `, approve: it.run.approve ? { card: it.run.card, text: it.run.approve.text, id: it.run.approve.id } : null`.
   - in `rowAction`: `ask: row.requests?.length ? "answer" : row.approve ? "approve" : row.reply ? "reply" : null`, and in the comment above it name the new value: `"approve" (none, and its run's Codex agent shows an approval dialog a key can answer)`.
7. `herdr/mods/forge/actions.js`: import `approveArgv`; after `reply` add:

   ```js
   // One key for the approval dialog of a Full access run's Codex agent. The engine's approve key says when a key is safe, and the command reads the terminal's screen before it presses.
   async approve(card, input, { on = null, call } = {}) {
     const of = (this.musterOf(on)?.runs ?? []).find((r) => r.card === card);
     if (!of || !of.approve) return { refused: "That approval is gone. Nothing was sent." };
     const a = approveArgv(of, input);
     if (a.error) return { refused: a.error };
     if (of.approve.id !== input?.expect) return { refused: "The agent asks for another command now. Look again before you answer." }; // the surface drew another command
     return { done: await engine(this, A, a.argv, "approval", 60000, on, call) };
   },
   ```
   The order of the checks is the order the test in step 2 expects: no run or no `approve`, then neither allow nor deny, then another id. The engine checks the id again (`--expect`), because the engine's ask can change after this read. `engine`'s fourth argument is the word in its fallback lines ("the reply command exited 1", "The reply could not be sent: …"): this action passes `"approval"`. Update the comment above `printed` (`what: "answer" or "reply"`) and the comment in `load.js` that lists the engine actions (`answer, reply, archive, retry, pause, step`) to name `approve`.
8. Change nothing in `home/server.js` in this task: `actOf` keeps the row's step for an `"approve"` row (step 1 says why).
9. `herdr/mods/forge/main.js`, following the Reply code line for line (`toggleReply`, `sendReply`, `replyBlock`, and their use in `homeView` and in the render loop of `renderHome`):
   - `initAsk` and `closeAsk`: add `approve: null` to both objects (beside `reply: null`).
   - `toggleApprove(key, run, on, cx)`: as `toggleReply`, but it sets `{ open: key, card: run.card, approve: run }` and makes the field `this.ask.notes.approve = InputState.new({ placeholder: NOTES.permission })` with the same `focus` and `blur` handlers (`this.ask.typing = run.card`); it sets no `submit` handler (Enter in a permission's note sends nothing, as in `makeFields`).
   - `sendApprove(run, on, input, cx)`: as `sendReply` (the `busy` guard keyed by `run.card`, `say` sets `this.ask.said = { id: null, card: run.card, text, bad }`, `keysBack(run.card)` in `finally`), calling `this.core.approve(run.card, input, { on, call: callOf(cx) })` (`input` carries `expect`, see `approveBlock`); the catch says `The approval could not be sent: …`. It does not empty the field.
   - `approveBlock(run, shown, on)` (`shown` is the row's `approve`: `{ card, text, id }`; in the lines below, `text` is `shown.text`): a box built with the same chain as `requestBlock`'s `box` (`v_flex().gap(6).py(6).pl(32).pr(8).min_w(0).flex_none()`); a head with the caption "Permission" built with the same chain as `requestBlock`'s `head`; `Mono(text)`; while `this.ask.busy.has(run.card)` the same Spinner line "Sending…"; else a row with `Button("ap-allow", { label: "Allow", size: "sm", onClick })`, `Button("ap-deny", { label: "Deny", size: "sm", variant: "outline", onClick })` and `Field(this.ask.notes.approve)`; each `onClick` is `(_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendApprove(run, on, input, cx)); }` with `{ expect: shown.id, allow: true }` or `{ expect: shown.id, deny: true, message: this.ask.notes.approve?.value() }`: the id sent is the id of the text this render drew. It returns null when `this.ask.notes.approve` is missing, as `replyBlock` does for its field. The caption word comes from the same table `requestBlock` uses ("Permission"); add no new word in `main.js`.
   - `syncAsk(row)`: at its start, after `if (!this.ask.open) return;`, add `if (this.ask.approve) { if (!row || row.requests?.length || !row.approve) this.closeAsk(); return; }` (`closeAsk` sets `typing: false`; if the existing code gives Home's keys back another way when a block closes in a render, do the same here).
   - `homeView`, where `ask` is mapped: add, between the `"answer"` and the `"reply"` branch, `a.ask === "approve" ? { label: "Answer", go: (cx) => this.toggleApprove(row.key, it.run, it.on ?? null, cx) }`.
   - the render loop over a lane's rows (it has `const open = this.ask.open === r.key, reply = open ? this.ask.reply : null, reqs = open && !reply ? r.requests ?? [] : [];`): add `approve = open ? this.ask.approve : null`; make `reqs` empty when `approve` is set; extend `inBlock` so that for an open approve block it is `!said.id && said.card === approve.card`; and after the `if (reply) { … }` line add `if (approve && r.approve) { kids.push(this.approveBlock(approve, r.approve, r.on) ?? div()); if (inBlock) kids.push(this.askSaid()); }`. The text drawn and the id sent are the row's own (`r.approve`), which is the engine's newest.
   - Search `main.js` for `ask.reply`: today it is read only in `syncAsk`, in the Reply code and in that render loop. If you find another place that reads it to decide something, give `ask.approve` the same treatment there and name the place in the report.
10. `herdr/mods/forge/AGENTS.md`: in the paragraph that starts "A Full access run is covered", after the sentence about `reply: true` and `replyArgv`, add: "A run with an `approve` key (a Codex agent at its approval dialog, in a terminal where the engine can press a key) gets Answer with Allow and Deny, which the loader core's `approve` runs as `muster approve <card> --expect=<id> --allow|--deny` (`approveArgv` in `model.js`); a tap sends the id of the command that was drawn, the engine presses nothing when the agent asks for another by then, and it reads the terminal's screen before it presses. Home never decides when a key is safe." In the same file, where the engine actions are listed ("The engine actions are `answer`, `reply`, …"), add `approve`, and where `rowAction` is described ("Answer or Reply"), write "Answer, an approval or Reply".

**Verify:** `node --test herdr/mods/forge/*.test.js`

## Task 5
**Web Home draws Allow and Deny and posts them**

**Exists because:** web Home is the surface the human uses away from the machine, which is the reason for the feature; without this it would show nothing for the row.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js`, `home/approve.test.js` (new), `home/AGENTS.md`. Read `home/AGENTS.md` first.

**Interface taken (from Task 4, already in the tree):** a Home row has `approve: { card, text, id } | null`; `core.approve(card, input, { on: null, call })` with `input` `{ expect, allow: true }` or `{ expect, deny: true, message }` gives `{ refused }` or `{ done: { text, bad } }`, and refuses when `expect` is not the id of the run's approval now. `actOf` is unchanged: the row keeps its own step button (Open tab) beside the block.

**Steps, test first:**

1. New file `home/approve.test.js`, built as `home/reply.test.js` is (copy its `setup`, `rq`, `POST`, `musters`, and change the copied `setup`'s seeded run so that its defaults are `runState: "asking"`, `why: "the agent asks you to approve: Bash: touch <x>"`, `reply: false`, `approve: { text: "Bash: touch <x>", id: "s1" }`, and its stand-in command prints `Allowed.`):

   ```js
   test("a run with an approval shows Allow and Deny under its row; one without shows none", async () => {
     const a = setup();
     const b = (await a.app(rq())).body;
     assert.ok(b.includes('action="/approve"'));
     assert.ok(b.includes('<input type="hidden" name="card" value="f1">'));
     assert.ok(b.includes('<input type="hidden" name="expect" value="s1">'));
     assert.ok(b.includes("<code>Bash: touch &lt;x&gt;</code>"));
     assert.ok(b.includes('name="act" value="allow"') && b.includes('name="act" value="deny"') && b.includes('name="message"'));
     assert.ok(!b.includes('action="/reply"'));
     const n = setup({ approve: null });
     assert.ok(!(await n.app(rq())).body.includes('action="/approve"'));
   });

   test("POST /approve runs muster approve, redirects, and the next page shows the output", async () => {
     const { f, app } = setup();
     const r = await app(POST("/approve", "card=f1&expect=s1&act=allow&message=ignored"));
     assert.equal(r.status, 303);
     assert.equal(r.headers.location, "/");
     assert.deepEqual(musters(f).map((m) => m.args), [["approve", "f1", "--expect=s1", "--allow"]]);
     assert.ok((await app(rq())).body.includes("Allowed."));
   });

   test("Deny sends the reason; a form with no act sends nothing", async () => {
     const { f, app } = setup();
     await app(POST("/approve", "card=f1&expect=s1&act=deny&message=use mv"));
     assert.deepEqual(musters(f).map((m) => m.args), [["approve", "f1", "--expect=s1", "--deny", "--message=use mv"]]);
     const b = setup();
     await b.app(POST("/approve", "card=f1&expect=s1"));
     assert.equal(musters(b.f).length, 0);
   });

   test("a page drawn for another command sends nothing and says so", async () => {
     const { f, app } = setup();
     const r = await app(POST("/approve", "card=f1&expect=s0&act=allow")); // the page showed the command with id s0; the agent asks for s1 now
     assert.equal(musters(f).length, 0);
     assert.ok(((r.body ?? "") + (await app(rq())).body).includes("The agent asks for another command now. Look again before you answer."));
   });

   test("an approval that is gone runs nothing and says so", async () => {
     const { f, app } = setup({ approve: null });
     const r = await app(POST("/approve", "card=f1&expect=s1&act=allow"));
     assert.equal(musters(f).length, 0);
     assert.ok(r.status === 303 || r.status === 200);
     assert.ok(((r.body ?? "") + (await app(rq())).body).includes("That approval is gone. Nothing was sent."));
   });
   ```
   `musters` counts every `muster` call: if the fake core's refresh also runs `muster status`, filter to the calls whose first argument is `"approve"`, as needed to keep the assertions about the approve command exact. For the last test, assert the refusal the way `reply.test.js` asserts a refused reply (the `gone` path of `POST /reply`), keeping the "runs nothing" assertion.
2. Run `node --test home/approve.test.js`: it fails.
3. `home/page.js`, `askUnder`: between the requests branch and the `row.reply` branch add a branch for `row.approve` that returns

   ```js
   `<div class="ask"><div class="rq"><div class="cap"><b>${esc(CAPTION.permission)}</b></div><div><code>${esc(row.approve.text)}</code></div><form method="post" action="/approve"><input type="hidden" name="card" value="${esc(row.approve.card)}"><input type="hidden" name="expect" value="${esc(row.approve.id)}">${repoField(repo)}<button class="primary" name="act" value="allow">Allow</button><button class="outline" name="act" value="deny">Deny</button><input type="text" name="message" placeholder="reason, if you deny"></form></div></div>`
   ```
   It is the permission part of `requestBlock` in the same file with the run's id in place of a request's. `CAPTION` is the table `requestBlock` reads; if its `permission` entry is not "Permission", use the entry as it is. `askUnder` serves both Home and the Track page, and `repoField(repo)` carries the way back for both, so this one branch covers both pages. The block starts with `<div class="ask">`, as a request block does, so `rowHtml`'s layout treats it as one (it branches on `under.startsWith('<details class="reply"')`): change nothing there. Its text input stops the page's own reload while it is drawn (`typing` in `page.js`), as a permission request's input does; a page that is old by the time of the tap is what `expect` is for.
4. `home/server.js`: directly after the `POST /reply` handler add, in its shape:

   ```js
   if (method === "POST" && path === "/approve") return act(async () => {
     const how = form.get("act");
     const expect = form.get("expect") ?? "";
     const r = await core.approve(form.get("card"), how === "allow" ? { expect, allow: true } : how === "deny" ? { expect, deny: true, message: form.get("message") ?? "" } : { expect }, { on: null, call });
     if (r.refused) return gone(r.refused);
     said = r.done;
     return home;
   }, gone);
   ```
   The form sends only the run's id, the id of the command it drew and the tapped button; the loader core finds the run again in its own data and compares the id (the rule in `home/AGENTS.md`: a POST never trusts a command or an argument list from a form). In `home/server.test.js`: the loop that lists the server's POST paths (`/refresh`, `/next`, `/answer`, `/reply`, `/archive`, `/pause`) gets `/approve`, and the regular expression of argv builders the server may never name (`answerArgv|replyArgv|…`) gets `approveArgv`.
5. `home/AGENTS.md`: after the sentence "`POST /reply` sends a Full access run's id and the text; the loader core's `reply` finds the run again in its own data and runs `muster reply`." add: "`POST /approve` sends a Full access run's id, `expect` (the id of the command the page drew), `act` (`allow` or `deny`) and a reason; the loader core's `approve` finds the run again, sends nothing when the agent asks for another command by then, and runs `muster approve`, which checks the id again and reads the agent's terminal before it presses a key. It needs no release code and no confirm. Accepted: it answers one command the person sees on the page, the same person can already start an agent with any text, and a tap for a dialog that changed presses nothing." In the sentence "An answer, a Reply, an archive and a Try again all run in the loader core (…)" add the approval and `approve`.

**Verify:** `node --test home/*.test.js herdr/mods/forge/row-action.test.js`

## Task 6
**The live walk, and the records**

**Exists because:** every test above uses a stand-in screen; only a real Codex in a real terminal proves the dialog's words, the key names and the guard (the human's rule: a state rule ships with a walk through real code).

**Model:** sonnet

**Files:** `engine/tests/test_approve_live.py` (new), `docs/learnings.md`, `docs/decisions/2026-12-16-codex-approve-from-home.md` (its Open questions only), `AGENTS.md` (the repository root's), `GLOSSARY.md`.

**Interface taken:** `cli.standalone(["approve", <card>, "--allow" | "--deny", "--message", <text>])` (Task 3); `herdr_core.press` and `herdr_core.screen` (Task 1).

**Steps:**

1. New file `engine/tests/test_approve_live.py`, gated exactly as `engine/tests/test_herdr_core_live.py` is (its `pytestmark = pytest.mark.skipif(os.environ.get("HC_LIVE") != "1" or not (shutil.which("hc") or Path.home().joinpath(".local/bin/hc").exists()), reason=…)`; here the condition gets `or not shutil.which("codex")` and the reason says "Opt-in live Codex approval walk; set HC_LIVE=1 with the Herdr window open and Codex signed in"; and read how `engine/tests/test_kinds_live.py` keeps the real `CODEX_HOME` that `conftest.py` replaces: the live Codex needs the person's real login, so start it with that real `CODEX_HOME` in its environment). The one test, `test_the_walk_of_a_codex_approval`:
   - makes a scratch git repository under `~/.cache/muster-approve-live` with one linked worktree (the fixtures `board`, `clone`, `tree` that `test_track_reply.py` uses give a clone and a worktree in `tmp_path`: use them, and `track.make(tree["wt"])` for the run's id);
   - starts Codex in an hc terminal named `approve-live` in that worktree: `hc run --bg --no-notify --no-parent --name approve-live --cwd <worktree> --json -- codex --no-daemon -s read-only -a on-request "Run exactly this shell command and nothing else. Ask me for approval to run it outside the sandbox: touch live-one.txt && echo done-one"`; when the screen (`herdr_core.screen("approve-live")`) shows "Trust this folder?", presses `enter` with `herdr_core.press`; then waits, reading the screen each second for at most 90 s, until it holds "Would you like to run the following command?";
   - writes the session file the hook would write, through the real hook entry as the unit tests do: `hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", agent="codex", tool_input={"command": "touch live-one.txt && echo done-one"}, address={"multiplexer": "herdr-core", "pane": "approve-live"})`;
   - every `approve` call below passes `--expect` with the `sha` of the session's ask as it is at that moment (`track.approve_of(runs.load(card), time.time())["ask"]["sha"]`), unless the step says otherwise;
   - **a row for another command:** call the hook once more with `tool_input={"command": "touch other.txt"}` (the engine now believes the agent asks for that, while the terminal shows the first dialog); assert `approve --allow` returns 1, prints the "does not show this approval now" line, and the screen still holds the dialog. Then call the hook again with the true command;
   - **an old page:** `approve --expect not-the-id --allow` returns 1, prints the "asks for another command now" line, and the screen still holds the dialog;
   - **Deny with a reason:** `approve --deny --message "Do not run it. Instead run exactly: touch live-two.txt && echo done-two , and ask approval again."` returns 0 and prints "Denied. The reason was sent to the agent."; within 90 s the screen holds a new dialog whose command line is `$ touch live-two.txt && echo done-two`, and `live-one.txt` does not exist in the worktree;
   - **Allow:** the hook again with `tool_input={"command": "touch live-two.txt && echo done-two"}`; `approve --allow` returns 0 and prints "Allowed."; within 60 s `live-two.txt` exists in the worktree;
   - **a second tap:** `approve --allow` again returns 1 with the "does not show this approval now" line (the dialog is gone; the session file still says asking because no real hook runs here);
   - in a `finally`: `hc kill approve-live` then `hc rm approve-live`, each allowed to fail.
   Waits read the real condition in a loop with a deadline; no bare sleep stands for a state.
2. Run it live once, with the Herdr window open: `HC_LIVE=1 bash scripts/test-engine.sh tests/test_approve_live.py -n 0` (it calls a model: a few cents, about 2 minutes). It must pass. If Codex's words or keys differ from "Facts measured live" at the head of this plan, the fix belongs in `DIALOG`, `PROCEED` and `shown` in `engine/muster/track.py` with a changed unit test in `engine/tests/test_track_approve.py`; say so in the report as a deviation. If the live run cannot be made (no Herdr window, no Codex login), do not claim it: report "live walk not run" and why.
3. While that Codex terminal is open in step 2, note one more fact for the record: after a Deny with no reason, does a real forge hook event end the ask? This walk cannot see it (it writes the session file itself). Do not guess: leave it to the item under "Not in this plan".
4. `docs/learnings.md`: append these lines at the end of the file, after one blank line, exactly as they are inside this fence:

   ```markdown
   ## codex-approve-from-home (2026-12-16)

   - Codex hides its own approval prompt while its PermissionRequest hook waits → a held hook cannot answer it from Home; one key in its terminal can (`y`, `esc`), and only after the engine read the screen and matched the whole command, because a key into a changed dialog approves another command.
   - An action that answers "what the agent asks now" from a page that can be minutes old approves a command the person never saw → the tap carries the id of what was drawn (`--expect`), and the engine compares it before it acts. The same holds for a text the engine cut: what cannot be shown whole is not offered.
   - A screen match by "the command is somewhere in the dialog" passes a longer command that starts the same (`touch x` and `touch x && rm -rf y`) → compare the whole command of the last dialog.
   - Text sent from inside an hc terminal arrives wrapped as `<hc from="…">` → pop HC_TERMINAL_ID before a send, as `muster reply` does (seen again in the 2026-12-16 spike).
   ```
5. `docs/decisions/2026-12-16-codex-approve-from-home.md`, section **Open questions**: replace the first bullet with "Does Codex take text sent right after Esc as its next prompt? Yes (proved live on 2026-12-16, codex-cli 0.178.0, and by `engine/tests/test_approve_live.py`): Deny sends the reason." Leave the rest of the file as it is.
6. The root `AGENTS.md`, in the bullet about `hooks/track.sh`, after the sentence that ends "…which it holds in the foreground (`muster hook permission`) and where it prints the decision Home's tap gave.", add: "A Codex approval is not held (Codex hides its prompt while a hook waits): Home answers it with `muster approve <card> --expect <id> --allow|--deny`, which presses one key in the agent's terminal after it checked that the agent still asks for the command Home drew and read the screen (the Herdr desktop app and herdr only; design `docs/decisions/2026-12-16-codex-approve-from-home.md`)."
7. `GLOSSARY.md`: in the entry **Action** ("What a tap on a row of Home does: an answer, a Reply, an archive, a Pause or the start of an agent."), add "an approval" after "a Reply,". Directly after the **Reply** entry add, in the same form: "**Approval**: Allow or Deny for the command a Codex agent of a Full access run asks to run. Home sends it as one key to the agent's terminal, and it is not an answer to a request." Then run `bash hooks/glossary.test.sh`.

**Verify:** `bash scripts/test-engine.sh tests/test_approve_live.py && bash hooks/glossary.test.sh && grep -q 'codex-approve-from-home (2026-12-16)' docs/learnings.md && grep -q 'muster approve' AGENTS.md`

## Not in this plan

- Orca and relay sessions: no single-key command (Orca), no terminal (relay). Their rows keep Open tab only (the human's choice).
- "Always allow" (Codex's option `p`).
- A session file that stays `asking` after a Deny with no reason, or after Esc in the terminal, until Codex's next event: it is the behaviour of today's terminal Esc too. A tap then presses nothing (the guard). If the build sees the row stay "asks you to approve" for more than a minute after a real Deny, open an issue `[p2] A Codex approval denied with Esc still reads as asking in Home` with what was seen; do not fix it here.
- A Codex dialog for a tool other than a shell command (a patch): its ask text is the tool's JSON, which the screen does not show, so the guard refuses and the person answers in the terminal.
- A command of about 294 characters or more (its text is cut), and a command whose text the engine's secret redaction changed: no Allow and Deny from Home, or a refusal; the person answers in the terminal.
- herdr the TUI: its `press` is built from `herdr agent send-keys --help` and unit-tested, but the live walk covers only the Herdr desktop app. If nobody can run it live in herdr before the merge, the pull request's text says so.

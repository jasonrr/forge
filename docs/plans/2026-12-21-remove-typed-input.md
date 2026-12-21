# Stage 3c-engine: the engine types nothing into an agent's terminal (its last typed routes, their fakes, gate rows and docs go)

Goal: after this plan, no code path in the engine types text or presses a key in an agent's terminal, apart from Orca's start line (`orca.start_agent`'s `exec env …`, because Orca has no start by argument list). Every engine typed route that stage 3b left without a caller is deleted, together with its safety code, its fake models, its tests, its gate rows and every engine doc sentence that describes it; and the engine's `muster analysis-start` starts Claude in a herdr analysis workspace with herdr's `layout.apply`, so the agent is the pane's own program. The coordinate skill (an engine file) sends every message with `muster message` and starts every analysis agent with `muster analysis-start`. The forge side of stage 3c (`harness.py herdr-start`, the start-argument probes, the multiplexer files and their `TYPED` test, Home, the design's "What still types") is plan Stage 3c-forge, built after this one.

**Design:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

Branch: `chore/remove-typed-input`

Whole-feature verify: `bash scripts/test-engine.sh && node --test home/*.test.js && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

## What every task must know

- **Repository and order.** The repository is `/Users/jasonrosoff/Code/forge`. This branch starts from `main` as it is now (`1df6f048` or later), after the engine plan of stage 3b, `docs/plans/2026-12-21-codex-by-server.md` (`feat/codex-by-server`), merged. It does not wait for the forge-side plan of stage 3b (PR #831).

  First check that the engine half of 3b landed. If any of these checks fails, stop and report "stage 3b has not landed":
  - `grep -q '^TAKES = ' engine/muster/agent_inbox.py`
  - `grep -q '^def deliver' engine/muster/agent_inbox.py`
  - `grep -q 'if not by_inbox:  # stage 3b' engine/muster/launcher.py`

  Read `AGENTS.md`, then `engine/AGENTS.md` for any change under `engine/`. This plan names code by function, test and phrase, never by line number. The engine side was read at `1df6f048` (main, after the engine half of 3b).
- **Files.** This plan changes files under `engine/`, plus `GLOSSARY.md`, `docs/muster/`, `skills/coordinate/SKILL.md` (the copy), `docs/learnings.md` and its record lines in the design. It never edits `AGENTS.md`, `home/`, `multiplexers/`, `hooks/`, any other skill, or the design's text outside `## Deviations`: those are plan Stage 3c-forge's.
- **Never trust a candidate list.** Every deletion step starts with the grep it names, which proves that no caller is left. If the grep shows a line the step did not expect, do not delete that name. Keep it, and add one line to the task's deviation record: "kept `<name>`: called by `<file>:<function>`".
- **Rules from `AGENTS.md`:**
  - The forge side and the engine never import each other.
  - Write the test first, run it, and see it fail.
  - Use `GLOSSARY.md` words. Say "run", never "card", in new prose. Say "multiplexer", never "host". Never say "mailbox". `bash hooks/glossary.test.sh <path>` checks one file.
  - Engine lint: `cd engine && .venv/bin/ruff check muster tests`. Imports are in isort order, with none left unused after a deletion.
  - `skills/coordinate/SKILL.md` is a byte copy of `engine/skills/coordinate/SKILL.md`. Edit the engine file, copy it, and check with `bash hooks/standards.test.sh`.
- **Each task ends with the whole suite green:**
  - `bash scripts/test-engine.sh`
  - `node --test home/*.test.js`
  - `bash hooks/multiplexers.test.sh`, `bash hooks/track.test.sh`, `bash hooks/standards.test.sh`, `bash hooks/glossary.test.sh`, `bash hooks/session-start.test.sh`, `bash hooks/back-out.test.sh`
  - `node --test hooks/inbox.test.mjs`
- **What stays, because it is not typed input to an agent:**
  - The relay's `prompt` and `queue` (`engine/muster/multiplexers/relay.py`). These are ACP calls with no terminal (design `docs/decisions/2026-12-14-acp-relay.md`). Their dispatch stays in `track.reply` and `decisions._send`, behind a relay check.
  - Orca's start line (`orca.start_agent`'s `terminal send … --enter`), reached from `launcher.take_agent` and, for `muster analysis-start`, from `track.analysis_start`. Forge's own Orca starts: `orca agent launch` for claude, pi and omp, and the one Codex `orca terminal create --command` line.
  - Orca's startup-file helpers in `launcher` (`startup_path`, `startup_reference`, `verify_startup`, `publish_startup`, `startup_contract`, `check_startup`). After 3b, the startup reference is the Orca Codex start argument.
  - A person's own typing, including the live tests that stand in for that person.
- **Record line.** After each task's own commit, append one line at the end of `## Deviations` in the design and commit it alone as `Record stage 3c-engine task <N>`:

  `- Stage 3c-engine T<N> commit <short sha> — deviation: <what differed from this task's text, or none> — not fixed: <what is left, or none>`
- **Learnings followed** (`docs/learnings.md`):
  - "muster: agent-inbox": search skills and docs for typed routes, not only code.
  - "agent-inbox-claude": a fake world changes only after its callers.
  - "direct-start-herdr": walk every identity check when a tree changes; ask what a lookup answers when the thing is gone; repeat a live start case.
  - "direct-start-herdr-app": compare environments by key names only.
  - "codex-server-client": a socket path that exists is no proof of a live server.
- **Decisions followed:**
  - the human's decisions on the stage 3c reviews (2026-12-21): a stated feature is never cut (the herdr analysis start stays), one early live task decides each kind's start argument, and a send-back to a session that cannot take it waits instead of ending;
  - the design (six operations, origin, the three Codex conditions, Migration);
  - `docs/decisions/2026-12-16-codex-approve-from-home.md`;
  - `docs/decisions/2026-12-17-terminal-chat.md` (the chat gate);
  - `docs/decisions/2026-12-14-acp-relay.md`;
  - `docs/decisions/2026-11-29-symlink-proof.md` (skill copies).

## Task 1

**The gate: the engine's Codex conditions hold**

- **Exists because:** the design deletes the typed Codex route only when conditions (a), (b) and (c) hold. The engine side of them is the 3b operations record; if it ends "Result: partial", one of them was not shown, so nothing may be deleted.
- **Model:** haiku
- **Files:** none (the gate changes no file; its record line goes in the design's `## Deviations`, as every task's does)
- **Interfaces taken/given:**
  - Takes the operations record: `engine/tests/contract/inbox/README.md`, section `## Live proof, codex by its server` (3b engine T13; its own `Result:` line, `Result: pass` at 1df6f048).
  - Not gates: `engine/tests/contract/launch/codex-server-start.md` ends "Result: partial — a left server on tmux and Orca, where the pane goes with the screen": on tmux and Orca the server goes with its pane, so that case cannot occur there. The stage 3a record `## Live proof, codex client` ends `Result: partial` (allow not shown); 3b T13's approve case re-proved allow. The `- Stage 3b T13 ` line has no `Result:`; its "not fixed" items are listed under "Not shown" in the operations record. The forge record (the design's `- Stage 3b-forge T10 ` line) is plan Stage 3c-forge's gate, not this one's.
  - Gives Tasks 2-7 leave to delete. Its record line, `- Stage 3c-engine T1 `, is the marker plan Stage 3c-forge checks for.
- **Steps:**
  1. Run the gate, from the repository root:

     ```bash
     ops=$(sed -n '/^## Live proof, codex by its server$/,/^## /p' engine/tests/contract/inbox/README.md | grep -E '^Result: ') &&
       test "$ops" = 'Result: pass'
     ```

     It exits 0 only when the operations section has exactly one `Result:` line and it is `Result: pass`. A `Result: partial — …` or a missing line exits 1: stop the whole build, commit nothing, and report to the coordinator what the record says was not shown.
  2. Run the three precondition checks of "What every task must know". Write the record line (deviation: none, unless a check said otherwise) and commit it alone.

**Verify:** `test "$(sed -n '/^## Live proof, codex by its server$/,/^## /p' engine/tests/contract/inbox/README.md | grep -E '^Result: ')" = 'Result: pass' && grep -q '^- Stage 3c-engine T1 ' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

## Task 2

**`track`, `status` and `chat`: no typed reply, Stop or message path, and no key route**

- **Exists because:** after 3b, a session file with no agent kind still reaches typed dispatch:
  - `track.reply`'s `mux.prompt`/`mux.queue`;
  - `track.interrupt`'s `mux.interrupt` behind `chat.INTERRUPT`;
  - `track.message`'s Orca branch.

  The old key route's helpers `wrapped`, `shown`, `MARGIN` and `DIALOG`/`PROCEED`/`FOOTER` in `track.py` have no caller since 3b's `approve` went to Codex's server (`agent_inbox.deliver("codex", …, "approve", …)`); `many_lines` serves only the typed reply; `chat.LINES` (`{("herdr-core", "omp")}`) and `chat.INTERRUPT` (empty) serve only the typed reply and Stop. Status would still claim typed lines.
- **Model:** sonnet
- **Files:**
  - `engine/muster/track.py`, `engine/muster/status.py`, `engine/muster/chat.py`
  - `engine/tests/test_track_reply.py`, `test_track_interrupt.py`, `test_track_walk.py`, `test_chat.py`, `test_chat_gate.py`
  - `engine/tests/contract/chat/gate.json`
- **Interfaces taken/given:**
  - Takes 3b's `by_inbox` (TAKES), `no_server`, `agent_inbox.usable(record, kind)` and `deliver`.
  - Gives `track.no_inbox(session)`: `NO_INBOX` for any non-relay session that cannot take a message by its inbox or server, including one with no agent kind. `None` for relay.
  - After this task, `reply` reaches `mux.prompt`/`mux.queue` for relay only, and `interrupt` and `message` reach no multiplexer.
  - Pattern: 3b T12's removal of Codex rows from the chat gate.
- **Steps, test first:**
  1. Run the census. Both commands run from `engine`.
     - `grep -rnE 'track\.(many_lines|MARGIN|DIALOG|PROCEED|FOOTER|shown|wrapped)\b|chat\.(LINES|INTERRUPT)\b|setattr\(chat, "(LINES|INTERRUPT)"' muster tests --include=*.py` and `grep -nE '\b(many_lines|MARGIN|DIALOG|PROCEED|FOOTER|shown|wrapped)\b' muster/track.py`

       Expected (1df6f048): `muster/status.py` (`chat_of`), `tests/test_track_reply.py` (`track.many_lines` in `test_many_lines_keeps_words_apart_at_a_tab_and_breaks_at_a_unicode_separator`, and `monkeypatch.setattr(chat, "LINES", …)` / `monkeypatch.setattr(chat, "INTERRUPT", …)` in the six tests listed in step 2), `tests/test_chat.py` (`test_gate_matches`), and in `muster/track.py` only the definitions, the comment above `DIALOG`, `many_lines` in `reply`, `chat.LINES` in `reply`, `chat.INTERRUPT` in `interrupt_to`, `wrapped(` inside `shown`, and the word "shown" in prose (a docstring near `reply_to`: not the function, leave it). A bare `DIALOG` elsewhere (`claude.py`, `codex.py`, `pi.py`, `omp.py`, `core.py`, `adhoc.py`, `test_kinds.py`, the live tests' "Hooks need review") is another name: the adapters' dialog flag. It stays.
     - `grep -nE 'mux\.(prompt|queue|interrupt|press|screen|width)\(|orca\.prompt\(|\bwrapped\(|\bshown\(' muster/track.py`

       Expected:
       - `mux.queue(` and `mux.prompt(` in `reply`;
       - `mux.interrupt(` in `interrupt`;
       - `orca.prompt(` in `message`;
       - `def wrapped(`, `def shown(` and `rows = wrapped(` inside `shown`.

       Any `mux.press`, `mux.screen` or `mux.width` means 3b T12 has not landed: stop.
  2. Tests:
     - In `tests/test_track_reply.py`, using the file's own helpers (`hook`, imported from `tests.test_track_sessions`; `send`, `said`, `snap`, `TMUX`; `multiplexers` is imported), add the test below.

       ```python
       def test_a_session_with_no_agent_kind_gets_no_message_and_says_why(card, monkeypatch, capsys):
           """Stage 3c: nothing is typed into a terminal, so a session file from before the hooks named the agent takes nothing."""
           monkeypatch.setattr(multiplexers, "get", lambda name: pytest.fail(f"asked the {name} multiplexer"))
           hook(monkeypatch, card, "stop", address=TMUX)  # no agent key
           chat = snap(card)["chat"]
           assert chat["reply_why"] == track.NO_INBOX and chat["lines"] is False and chat["interrupt"] is False
           assert send(card) == 1 and said(capsys) == track.NO_INBOX
       ```

       Then sort the tests that reach the typed route. `grep -n '^def test_.*\bfake\b' tests/test_track_reply.py` lists every test that takes the file's `Fake` multiplexer (it records `prompt` and `queue`); those whose session names no `agent` reach the typed reply, and so does every test that patches `chat.LINES` or `chat.INTERRUPT` (`test_a_picture_is_named_on_its_own_line_where_lines_are_kept`, `test_a_pasting_multiplexer_keeps_the_lines`, `test_a_queued_reply_keeps_the_lines`, `test_without_the_gate_the_lines_join`, `test_only_blank_lines_is_empty`, `test_status_names_the_chat_of_a_terminal_session`). The relay tests (`test_a_relay_gets_the_paths_not_the_named_text`, `test_a_relay_of_older_code_is_not_sent_pictures`, `test_status_names_no_chat_for_a_relay_session`, `test_moved_relay_cannot_take_reply_from_old_track`, `test_a_relay_that_holds_pi_stays_on_the_relay`) keep the fake: the relay still takes `prompt` and `queue`. Delete `test_many_lines_keeps_words_apart_at_a_tab_and_breaks_at_a_unicode_separator`. For the others:
       - Delete it when its point is typed text: lines kept by a paste, a picture on its own line where lines are kept, a queued reply that keeps lines, lines joined without the gate.
       - Re-point it to `agent="pi"` with the file's inbox stand-in (the `box` fixture and the `pi(monkeypatch, card, event, **box.keys)` helper) when its point is something else: a reply to its own session, following the session's state, a moved-on chat that sends nothing, an agent that cannot send the person's reply, a reply that names its session, only blank lines being empty, a dialog or a gone agent taking nothing.
       - `test_status_names_the_chat_of_a_terminal_session` becomes: a session with no agent kind has `"lines": False, "interrupt": False` and `reply_why` `track.NO_INBOX`.

       The deviation line lists each verdict.
     - In `tests/test_track_interrupt.py`, add:

       ```python
       def test_a_session_with_no_agent_kind_is_not_stopped_and_says_why(card, fake, monkeypatch, capsys):
           working(monkeypatch, card, agent=None, codex=None)
           check(capsys, fake, 1, track.NO_INBOX, stop(card))
       ```

     - `tests/test_track_approve.py` calls neither `track.shown` nor `track.wrapped` (the census shows no hit there): nothing to delete.
     - `tests/test_track_walk.py`: its `Mux` records typed `prompt`/`queue`, its sessions name no agent, and its `replies` helper asserts what was typed; the run row's `reply` now follows `no_inbox`, so `seen(card, "working", "session")["reply"] is True` would turn false. The walk gets its own inbox stand-in, and does not use `test_track_reply.py`'s `card`-based `box`/`pi()`:
       - add `from tests.test_decisions import Inbox` (a live file inbox: `keys` holds `inbox` and `outbox`, `seen` lists each command without its id, `answer` is what it writes back; `over.set()` stops it);
       - in each walk, `box = Inbox(tmp_path / "box")` before its first `hook(...)`, and `box.over.set(); box.thread.join()` at its end (in a `try`/`finally`);
       - every `hook(monkeypatch, wt, event, session, …)` call that starts or continues the walk's session also passes `agent="pi", **box.keys`;
       - `replies(mux, card, typed)` becomes `replies(box, card, expected)`: it runs `cli.standalone(["reply", card, "--text", "go on"])` as before and asserts `[c["text"] for c in box.seen if c["op"] in ("start", "follow_up")][-1:] == (["go on"] if expected else [])`; each caller passes `True` where it passed `"prompt"` or `"queue"`, and `False` where it passed `None`;
       - delete `Mux` and its patch of `multiplexers.get` when nothing else uses them (`grep -n 'Mux\|mux' tests/test_track_walk.py`).
       Keep every `seen(...)` check: the walk still drives every move.
     - In `tests/test_chat.py`, delete `test_gate_matches`, and its `gate` helper when `grep -n 'gate(' tests/test_chat.py` shows no other caller.
     - In `tests/test_chat_gate.py`, delete `TYPED` and `STEPS`, and make `test_gate_shape`:

       ```python
       def test_gate_shape():
           gate = json.loads((DIR / "gate.json").read_text())
           assert {"session-id", "notes"} <= set(gate) and "multiplexers" not in gate  # stage 3c: no typed text or stop key to prove
           assert set(gate["session-id"]) == KINDS
           assert set(gate["session-id"].values()) <= {"pass", "fail", "not-run"}
           assert isinstance(gate["notes"], str) and gate["notes"].strip()
       ```

     Run the five test files and see the new tests fail.
  3. In `contract/chat/gate.json`:
     - Remove the `"multiplexers"` key.
     - Keep `session-id` (read by `test_gate_shape`) and `children` (read by `test_chat_gate.test_children_gate` and `test_chat.test_children_gate_matches`).
     - Append to `notes`: ` <today> (stage 3c): no multiplexer has a typed message or stop key for any kind, so the multiplexers rows are gone (design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md, What still types); the facts above stay as the record.`
  4. In `muster/track.py`:
     - Delete `many_lines`, the comment block above `DIALOG, PROCEED, FOOTER`, that line, `MARGIN`, `wrapped` and `shown`.
     - The `# ponytail:` comment above `REPLY` ends "then only the multiplexer's own refusal (Blocked) stops the text": make it end "then the agent's inbox or server refuses the text" (`multiplexers.Blocked` goes in Task 5).
     - Replace `no_inbox` with:

       ```python
       def no_inbox(session):
           """NO_INBOX when the session's agent cannot take a message or a Stop now: its kind has an inbox or its own server
           and none is live, or its kind takes none (a session file from before the hooks named the agent). Nothing is ever
           typed into a terminal (stage 3c). None for a relay session: the relay holds its agents."""
           if not session or session["address"]["multiplexer"] == "relay":
               return None
           return NO_INBOX if not by_inbox(session) or not agent_inbox.usable(session, session.get("agent")) else None
       ```

     - `reply`:
       - Docstring: "put the human's text in the inbox of the run's agent (claude, pi, omp) or send it through its own app-server (codex), or to a relay agent by ACP; nothing is typed".
       - Replace the `lines = …` and `if lines:` lines with `if inbox: text = args.text.strip()`.
       - Call `pictures.named(text, images, inbox)`.
       - Change the `target is None` line's "or its session has no terminal to type into" to "or its session cannot take a message". First `grep -rn 'no terminal to type into' engine home`: at 1df6f048 it shows `muster/track.py` and `tests/test_track_reply.py`; update each.
       - In the non-inbox part, set `binding = {"expected_track": run["worktree"]}`, deleting the orca/tmux `expected_agent` branch. Keep the relay pictures branch and the `mux.queue`/`mux.prompt` calls (relay only now: `no_inbox` refused every other session).
       - Delete `except multiplexers.Blocked:`.
     - `interrupt_to`: delete its lazy `from . import chat, multiplexers`, and replace everything after `if not proven: return target` with:

       ```python
           if not by_inbox(target):  # nothing is pressed in a terminal; a relay turn stops by `muster relay cancel`
               return None
           return target if agent_inbox.usable(target, target.get("agent")) and not no_server(target) else None
       ```

     - `interrupt`:
       - Docstring: "stop the run's working agent's turn by its inbox, or through its own app-server (codex)".
       - Delete `inbox = by_inbox(target)`, `mux`, `now`, the two `not inbox and …` checks, `mux.interrupt(pane)` and `except multiplexers.Blocked`. Keep the inbox/server body as the only path.
       - Delete `pane = target["address"]["pane"]` (no use is left: ruff F841), and make the lazy import `from . import chat  # lazy, as in gone(); chat imports track` (`multiplexers` is unused: F401; `chat.session_of` still uses `chat`).
     - `message`:
       - Take the `not inbox and launch.get("multiplexer") != "orca" or` part out of the refusal, and put `if not inbox: return refuse(NO_INBOX.rstrip("."))` before it; the refusal's text is always "this is not the recorded run's running agent".
       - Delete the Orca `else:` branch (`orca.agent`, `same_incarnation`), `orca.prompt`, `except multiplexers.Blocked` and `from .multiplexers import orca`.
       - The envelope is always `"Sent at the human's request. "…`.
       - Docstring: "by the inbox or own app-server of the agent; nothing is typed".
     - Remove imports that are now unused (ruff).
  5. `muster/status.py` `chat_of`: delete `pair`. The values become `"lines": inbox` and `"interrupt": inbox and why is None and not track.no_server(s)`. Docstring: "…whether it takes a message now (reply_why: why it takes none)".
  6. `muster/chat.py`: delete `LINES`, `INTERRUPT` and the comment above them.
  7. Run the verify, ruff and the whole suite. Commit as "No typed reply, Stop or message in track; the chat gate's typed rows go", then write the record line.

**Verify:** `bash scripts/test-engine.sh tests/test_track_reply.py tests/test_track_interrupt.py tests/test_track_approve.py tests/test_track_walk.py tests/test_chat.py tests/test_chat_gate.py tests/test_status.py`

## Task 3

**`decisions` and `launcher`: no typed send-back, nudge, question or brief**

- **Exists because:** after 3b, three typed calls remain:
  - `decisions.type_prompt` still calls `multiplexer.prompt` for a run whose agent kind is not in `TAKES`;
  - `decisions._send` still calls `mux.prompt` for a Full access session with no agent kind;
  - `launcher.send_prompt` keeps `multiplexer.prompt`, `receipt_wait`, `binding` and `orca.AcceptedWithoutTurn` behind 3b's refusal.

  The last one blocks Task 5 from deleting `AcceptedWithoutTurn`.
- **Model:** sonnet
- **Files:**
  - `engine/muster/decisions.py`, `engine/muster/launcher.py`
  - `engine/tests/test_decisions.py`, `engine/tests/test_launch.py`, `engine/tests/test_launch_orca.py`, `engine/tests/test_blocked_request.py`, `engine/tests/test_stopping.py`
- **Interfaces taken/given:**
  - Takes `track.NO_INBOX`, `decisions._inbox_of` (3b T11) and `agent_inbox.usable`.
  - Gives:
    - `type_prompt` answers `"Not sent: This agent has no inbox. Restart this agent"` for a run whose kind takes no inbox and no server;
    - `_send` sends nothing to a session that cannot take it (no agent kind, or no live inbox or server), and keeps the request waiting (`answered`, phase `waiting`) with the reason `"Not sent yet: This agent has no inbox. Restart this agent"`, as the busy case waits: once the same session can take it (its next hook event names its kind and a live inbox), the next flush delivers it; a session that ended or was replaced ends the request as before. Nothing was sent, so "never resend" holds;
    - the relay branch of `_send` and `wait_for_prompt` stay.
- **Steps, test first:**
  1. Census, run from `engine`:
     - `grep -nE 'multiplexer\.prompt|mux\.prompt|receipt_wait|AcceptedWithoutTurn|multiplexers\.Blocked|wait_for_prompt' muster/decisions.py muster/launcher.py`

       Expected:
       - `type_prompt`'s `multiplexer.prompt(`;
       - `_send`'s `mux.prompt(` and `except multiplexers.Blocked`;
       - `wait_for_prompt`'s `def` and its two uses;
       - in `send_prompt`: `multiplexer.prompt(target…`, the `receipt_wait` lines, `orca.AcceptedWithoutTurn` and `except multiplexers.Blocked`.
     - `grep -n '^TAKES = ' muster/agent_inbox.py` must include `"codex"`.
     - `grep -rn 'receipt_wait\|AcceptedWithoutTurn' tests` must be empty (it is at 1df6f048). Otherwise delete each hit's test here and list it.
     - `grep -rn '"_inbox_of", lambda run: None' tests` shows the three tests 3b T11 kept on the typed route "which stage 3c deletes with this test": `test_blocked_request.py` `test_an_answer_that_repeats_an_earlier_prompt_is_still_typed` and `test_a_kill_after_the_pane_took_the_answer_finishes_the_move_without_typing_again`, and `test_stopping.py` `test_stop_during_orchestrator_prompt_lookup_preserves_its_session`. Delete them. Any other test that the suite then fails because its run's `agent_kind` takes no inbox goes by this rule, and the deviation line lists each verdict:
       - In `tests/test_decisions.py`, the `world` fixture's run (`RUN`) names no `agent_kind`, so a send-back there now waits. Delete `test_the_herdr_prompt_call_is_the_documented_one` (it asserts the typed argv `["herdr", "agent", "prompt", "p_1", …]`), `test_a_herdr_error_that_did_deliver_is_still_sent` and any other test whose point is the typed call, its error or its hook evidence (`world.prompt_error`, `world.delivers`). Re-point every other failing `world` test to `inbox_world` (the file's claude, pi and omp roles with a live inbox stand-in) and assert `[c["text"] for c in box.seen if c["op"] == "follow_up"]` where it asserted `world.prompts`.
       - In any other file: delete a test whose point is typed text; re-point any other to an inbox kind.
  2. Add to `tests/test_decisions.py` (import `multiplexers` if missing):

     ```python
     def test_a_run_whose_agent_takes_no_inbox_is_never_typed_to(monkeypatch, tmp_path):
         monkeypatch.setattr(multiplexers, "of", lambda run: pytest.fail("a multiplexer was asked"))
         run = {"evidence_dir": str(tmp_path), "agent_kind": None, "pane": "w1:p1", "card": "t_1"}
         assert decisions.type_prompt("r1", run, "go on") == "Not sent: This agent has no inbox. Restart this agent"
     ```

     Add, after `test_a_send_back_to_a_full_access_session_uses_that_sessions_inbox` (it uses `world`, `box` and the file's `inbox`, `state`, `wire_of`, `feedback`, `track` and `stopping`):

     ```python
     def test_a_send_back_to_a_session_with_no_agent_kind_waits_and_types_nothing(world, box, monkeypatch):
         """Stage 3c: nothing is typed. The answer waits, with why, until the same session can take it by its inbox."""
         world.run_dict.update(kind="full-access", pane=None, agent_kind=None)
         session = {"session": world.session, "address": {"pane": "p_1", "multiplexer": "herdr"}, "agent": None,
                    "pid": 123, "started": "original"}  # a session file from before the hooks named the agent
         identity = {"pane": "p_1", "multiplexer": "herdr", "pid": 123, "started": "original"}
         monkeypatch.setattr(track, "branch_refusal", lambda run: None)
         monkeypatch.setattr(track, "record_presence", lambda card: "available")
         monkeypatch.setattr(track, "delivery_sessions", lambda card: [session])
         monkeypatch.setattr(track, "alive", lambda pid, started: True)
         monkeypatch.setattr(stopping, "session_identity", lambda rec: identity)
         monkeypatch.setattr(stopping, "same_session", lambda rec, saved: saved == identity)
         rid = feedback(world, {"action": "send"})
         decisions.execute(rid)
         inbox.sweep()
         req = decisions.load(rid)
         assert req["status"] == "answered" and req["delivery"]["phase"] == "waiting"
         assert req["delivery"]["reason"] == "Not sent yet: This agent has no inbox. Restart this agent"
         assert world.prompts == [] and box.seen == []
         session.update(agent="pi", **box.keys)  # the same session's next hook event names the agent and its inbox
         inbox.sweep()
         assert state(rid) == ("done", decisions.DELIVERED)
         assert box.seen == [{"op": "follow_up", "origin": "human", "text": wire_of(rid), "session": world.session}]
     ```

     In `test_a_send_back_to_a_full_access_session_uses_that_sessions_inbox`, the `else:` branch (a session with an agent kind and no live inbox) becomes the same wait and later delivery:

     ```python
         else:
             req = decisions.load(rid)
             assert req["status"] == "answered" and req["delivery"]["phase"] == "waiting" and box.seen == []
             assert req["delivery"]["reason"] == "Not sent yet: This agent has no inbox. Restart this agent"
             session.update(box.keys)  # the same session's next hook event names its live inbox
             inbox.sweep()
             assert state(rid) == ("done", decisions.DELIVERED)
             assert box.seen == [{"op": "follow_up", "origin": "human", "text": wire_of(rid), "session": world.session}]
     ```

     Re-point `test_full_access_feedback_uses_the_request_session_even_without_run_pane` (3b T11 set its session to `"agent": None`) to a pi session with the inbox stand-in. Its point stays: the request's own session is used, an away worktree waits, and a replaced or reset session ends it. Replace the whole test with:

     ```python
     @pytest.mark.parametrize("replace", [False, True, "parallel", "reset"])
     def test_full_access_feedback_uses_the_request_session_even_without_run_pane(world, box, monkeypatch, replace):
         world.run_dict.update(kind="full-access", pane=None)
         presence = ["unavailable"]  # the worktree is away first, so the answer waits
         checks = []

         def read_worktree(card):
             checks.append("worktree")
             return presence[0]

         def same_session(rec, saved):
             checks.append("session")
             return saved in (identity, other_identity)

         monkeypatch.setattr(track, "branch_refusal", lambda run: None)
         monkeypatch.setattr(track, "record_presence", read_worktree)
         session = {"session": world.session, "address": {"pane": "p_1", "multiplexer": "herdr"},
                    "agent": "pi", "pid": 123, "started": "original", **box.keys}
         newer = {**session, "session": "unrelated", "pid": 456, "at": time.time()}
         world.agent.update(agent="pi", name="original", cwd=world.run_dict["worktree"], agent_status="working")
         identity = {"pane": "p_1", "multiplexer": "herdr", "pid": 123, "started": "original"}
         monkeypatch.setattr(track, "delivery_sessions", lambda card: [session, newer])
         monkeypatch.setattr(track, "alive", lambda pid, started: True)
         parallel = {**newer, "address": {**newer["address"], "pane": "p_2"}, "started": "parallel"}
         other_identity = {**identity, "pane": "p_2", "pid": 456, "started": "parallel"}
         monkeypatch.setattr(stopping, "session_identity", lambda rec: identity if rec["pane"] == "p_1" else other_identity)
         monkeypatch.setattr(stopping, "same_session", same_session)
         rid = feedback(world, {"action": "send"})
         decisions.execute(rid)
         req = decisions.load(rid)
         assert req["delivery"]["phase"] == "waiting" and req["delivery"]["target"]["session"] == world.session
         inbox.sweep()
         assert decisions.load(rid)["delivery"]["phase"] == "waiting" and box.seen == []
         presence[0] = "available"
         if replace == "parallel":
             monkeypatch.setattr(track, "delivery_sessions", lambda card: [session, parallel])
         elif replace == "reset":
             launcher.session_ended(world.evidence, {"session_id": world.session})
         elif replace:
             monkeypatch.setattr(track, "delivery_sessions", lambda card: [{**session, "session": "replacement"}])
         inbox.sweep()
         req = decisions.load(rid)
         invalid = replace in (True, "reset")
         assert req["delivery"]["phase"] == ("failed" if invalid else "delivered")
         assert world.prompts == []
         assert box.seen == ([] if invalid else [{"op": "follow_up", "origin": "human", "text": wire_of(rid),
                                                   "session": world.session}])
         if not invalid:
             assert checks[-1] == "session"
     ```

     Run and see the new tests fail.
  3. `decisions.type_prompt`:
     - Add `track` to its lazy import (`from . import stopping, track`).
     - Replace everything from `multiplexer = multiplexers.of(run)` to the end of the `except core.CommandError` block with:

       ```python
               return "Not sent: " + track.NO_INBOX.rstrip(".")  # nothing is typed into a terminal (stage 3c)
       ```

       This line is inside `if not launcher.seen(...)`, after the inbox branch. The last line stays: `wait_for_prompt` now only settles a text already seen.
     - Docstring: "A claude, pi or omp agent takes it by its inbox and a Codex by its own app-server, at work or not, with origin saying whose words it is; a run whose agent kind takes neither gets NO_INBOX. Nothing is typed. None once it was delivered, else why not. Text with a receipt (at or after `since`) is never sent again. run carries evidence_dir."
  4. `decisions._send`, right after `by_inbox = _inbox_of(now) is not None`, add (`track` and `update` are already in reach: `from . import adhoc, stopping, track` at its top, `update` in this module):

     ```python
             if target["multiplexer"] != "relay" and not (by_inbox and agent_inbox.usable(now, now["agent_kind"])):
                 # Nothing is typed into a terminal (stage 3c). Nothing was sent, so the answer waits, with why, as for a busy
                 # agent, until the same session can take it; a session that ended or was replaced ends it above.
                 waiting = "Not sent yet: " + track.NO_INBOX.rstrip(".")
                 if delivery.get("reason") != waiting:
                     update(rid, delivery={**delivery, "reason": waiting})
                 return
     ```

     The `if not by_inbox:` block after it now runs for a relay session only; keep it.

     In the send part, set `binding = {"expected_track": run["worktree"]}` (delete the orca `expected_agent` branch) and delete `except multiplexers.Blocked`. The relay branch and `wait_for_prompt` stay.
  5. `launcher.send_prompt`, below 3b's `if not by_inbox:` refusal:
     - delete `binding`, `receipt_wait`, `deadline` and `target`;
     - the call becomes `state = prompt_by_inbox(rec, directory)`;
     - keep the `wrapped_herdr` ownership checks before and after, with `multiplexer.agent(rec["name"])` in place of `target`;
     - delete `if not by_inbox and state not in ("working", "blocked")` and `except multiplexers.Blocked`;
     - in `except core.CommandError`, `state = delivered(rec, directory)`.

     Keep `rec["prompt"]["terminal"] = agent.get("terminal")` (recovery reads it). Keep `from .multiplexers import orca`, because `orca.SUBMIT_WAIT` is still read.
  6. Run the verify, ruff and the whole suite. Commit as "No typed send-back, nudge, question or brief", then write the record line.

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_blocked_request.py tests/test_stopping.py tests/test_send_back_follows.py tests/test_launch.py tests/test_launch_orca.py tests/test_launch_herdr_core.py tests/test_multiplexer_relay.py`

## Task 4

**The tmux adapter types nothing**

- **Exists because:** `tmux.guarded_send`, `no_dialog`, `send_message`, `prompt` and `queue` (in `engine/muster/multiplexers/tmux.py`, between `same_incarnation` and `kind`) still type into a pane with `send-keys`, and the `queue` mode comment on `PROVEN` still names a typed route.
- **Model:** sonnet
- **Files:**
  - `engine/muster/multiplexers/tmux.py`
  - `engine/tests/test_tmux_gate.py`, `engine/tests/test_tmux.py`, `engine/tests/test_tmux_live.py`
- **Interfaces taken/given:**
  - Takes Tasks 2-3: every dynamic `prompt` and `queue` call is relay-gated.
  - Gives a tmux module with no typed member. `launch_direct`, `analysis_start` (`respawn-pane`) and `PROVEN` (plain, role) stay.
- **Steps, test first:**
  1. Census, run from `engine`:
     - `grep -rnE 'tmux\.(prompt|queue|guarded_send|no_dialog|send_message)\b|"queue"\)' muster tests --include=*.py | grep -v '^muster/multiplexers/tmux.py:'`

       Then `grep -rnE 'setattr\(tmux, "(prompt|queue|guarded_send|no_dialog|send_message)"' tests`: expected only `tests/test_tmux_gate.py` (`test_a_proven_kind_starts_with_its_brief_and_types_nothing`).

       Expected for the first: only lines in `tests/test_tmux_gate.py`, `tests/test_tmux.py` and `tests/test_tmux_live.py`; `tests/test_track_walk.py`'s `replies(mux, card, "queue")` is gone after Task 2 (a bare `"queue"` elsewhere is the Codex server's `codex queue`, the messaging gate's operation name or the relay's fakes: not this route).
     - `grep -rnE '(mux|multiplexer)\.(prompt|queue)\(' muster`

       Expected: only `track.reply` and `decisions._send`, each after a relay check (Tasks 2-3).
  2. In `tests/test_tmux_gate.py`, add:

     ```python
     def test_tmux_types_nothing_into_an_agent():
         """Stage 3c: a message reaches an agent on tmux by its inbox or Codex's server; the pane takes only its start."""
         assert not [name for name in ("prompt", "queue", "guarded_send", "no_dialog", "send_message") if hasattr(tmux, name)]
         assert {mode for _, mode in tmux.PROVEN} <= {"plain", "role"}
     ```

     Then:
     - Delete `test_a_claude_message_on_tmux_is_not_a_typed_queue`, `test_a_message_needs_a_proven_kind_and_no_open_dialog`, `test_an_uncertain_message_is_not_sent_twice`, and the `guarded_send` patch (`pytest.fail("typed into a pane")`) in the `world` fixture.
     - In `test_an_empty_gate_keeps_every_route_shut`, delete both the `tmux.prompt` block and the `tmux.queue` block (the two `with pytest.raises(Refused, …)` blocks).
     - In `test_a_proven_kind_starts_with_its_brief_and_types_nothing`, delete `monkeypatch.setattr(tmux, "prompt", lambda *args, **kwargs: pytest.fail("tmux.prompt called"))` (the census pattern does not match a `setattr(tmux, "prompt"` string; `test_tmux_types_nothing_into_an_agent` holds the same).
     - In `test_the_gate_is_exactly_the_recorded_evidence`, drop `if mode != "queue"`.
     - In `test_tmux.py`, delete `test_delivery_refuses_without_provider_proof`, `test_guarded_send_refuses_replaced_or_synchronized_pane` and `test_guarded_send_refuses_wrong_agent_and_shell`.
     - In `test_tmux_live.py`, delete `test_guarded_send_refuses_synchronized_window`, `test_guarded_send_refuses_replacement_at_write` and `test_guarded_send_submit_replacement_is_uncertain`. `test_live_plain_prompt` and `test_live_role` only spy on `guarded_send` (`sends`, asserted empty): delete the spy, `real_send`, the `sends == []` checks and, in `test_live_plain_prompt`, the `(kind, "queue")` entry of its patched `PROVEN`; keep the tests.

     - After these deletions, remove the imports ruff then reports unused (F401): at 1df6f048 that is `Refused` and `core` in `tests/test_tmux_gate.py` and `Refused` in `tests/test_tmux.py` (`Unknown` stays used there).

     Run and see the new test fail.
  3. In `tmux.py`:
     - Delete `guarded_send`, `no_dialog`, `send_message`, `prompt` and `queue`.
     - The `PROVEN` comment becomes `# mode: plain or role (the brief as the start argument); nothing is typed to a running agent`.
     - Remove imports that are now unused.
  4. Run the verify, ruff and the whole suite. Commit as "The tmux adapter types nothing", then write the record line.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux_gate.py tests/test_tmux.py tests/test_launch_tmux.py`

## Task 5

**Orca, herdr and herdr-core type and press nothing; the fakes' typed commands fail**

- **Exists because:** after Tasks 2-4, these functions have no caller but still type or press keys:
  - `orca.guarded_send`, `AcceptedWithoutTurn`, `prompt`, `queue`, `interrupt` (`terminal send`);
  - `herdr.prompt`, `queue`, `press`, `interrupt` (`agent prompt`, `agent send-keys`);
  - `herdr_core.send`, `SEND_WAIT`, `press`, `interrupt`, `width`, `prompt`, `queue` (`hc send`, `hc keys`, `hc interrupt`).

  `herdr.screen` and `herdr_core.screen` read a screen and type nothing, and each has a caller in its own module (`herdr.ready` and `herdr.quiet`; `herdr_core.start_agent`, which raises with the screen's last lines): they stay.
  - `multiplexers.Blocked`, which only those functions raise.

  The fakes would still take a typed message quietly.
- **Model:** sonnet
- **Files:**
  - `engine/muster/multiplexers/orca.py`, `herdr.py`, `herdr_core.py`, `__init__.py`
  - `engine/tests/fake_orca.py`, `fake_herdr.py`, `fake_herdr_core.py`
  - `engine/tests/test_multiplexers.py`, `test_orca.py`, `test_orca_live.py`, `test_herdr_core.py`, `test_herdr_core_live.py`, `test_launch.py`, `test_launch_orca.py`, `test_launch_herdr_core.py`
- **Interfaces taken/given:**
  - Takes Tasks 2-4.
  - Gives terminal multiplexers with no typed member.
  - The `fake_*` knobs that each fake's `take` reads, which `tests/fake_inbox.py` calls (`world.take`), stay: `fake_orca.send_mode`, `fake_herdr.prompt`, `fake_herdr_core.hc_send`. So does `fake_orca.typed`, which records Orca's start line and is read by `test_launch_orca.py` (`w.typed`).
- **Steps, test first:**
  1. Census, run from `engine`:
     - `grep -rnE '\b(orca|herdr|herdr_core|mux|multiplexer)\.(prompt|queue|press|interrupt|width|guarded_send|send)\(|AcceptedWithoutTurn|multiplexers\.Blocked|\bBlocked,' muster | grep -vE '^muster/multiplexers/(orca|herdr|herdr_core|__init__)\.py:'`

       Expected: only the relay-gated `mux.prompt(`/`mux.queue(` in `track.reply` and `mux.prompt(` in `decisions._send`. ("Blocked" alone is also the word of a request kind, in `adhoc.py`, `decisions.py`, `effects.py` and `states.py`: not this class.)
     - The same for `tests`, which also catches a member passed or patched by name: `grep -rnE '\b(orca|herdr|herdr_core)\.(prompt|queue|press|interrupt|width|guarded_send|send|AcceptedWithoutTurn)\b|setattr\((orca|herdr|herdr_core), "(prompt|queue|press|interrupt|width|guarded_send|send)"|multiplexers\.Blocked' tests`

       Expected (1df6f048), besides the candidates in step 2: `tests/test_launch.py` (the `untyped` fixture's `monkeypatch.setattr(herdr, "prompt", …)`), `tests/test_herdr_core_live.py` (`herdr_core.prompt` and `multiplexers.Blocked` in `test_a_live_run_end_to_end`), `tests/test_orca_live.py` (`orca.prompt` in `test_live_adapter_prompt_hooks` and in `test_orca_codex_startup_file`), and `tests/test_orca.py`'s three `@pytest.mark.parametrize("send", [orca.prompt, orca.queue])` tests. A live test is skipped offline, so only this grep shows it.
     - Inside the adapters: `grep -nE '\b(send|guarded_send|press|interrupt|width|prompt|queue)\(' muster/multiplexers/orca.py muster/multiplexers/herdr.py muster/multiplexers/herdr_core.py` must show only the deleted functions calling each other (`orca.prompt`/`queue` → `guarded_send`; `herdr_core.prompt`/`queue` → `send`). `orca.start_agent`'s start line is `result("terminal", "send", …)`, which this pattern does not match: find it with `grep -n '"terminal", "send"' muster/multiplexers/orca.py` (it stays).
     - `grep -n 'take' tests/fake_inbox.py` shows only `world.take(...)` calls. The knobs are read inside each fake's own `take`: `grep -n 'def take' -A12 tests/fake_orca.py tests/fake_herdr.py tests/fake_herdr_core.py` shows `send_mode` (`fake_orca`), `prompt` (`fake_herdr`) and `hc_send` (`fake_herdr_core`). Those stay.
  2. In `tests/test_multiplexers.py` (import `multiplexers` if missing), add:

     ```python
     TYPED = ("prompt", "queue", "press", "interrupt", "width", "guarded_send", "send", "no_dialog", "send_message",
              "AcceptedWithoutTurn")


     def test_no_terminal_multiplexer_types_into_an_agent():
         """Stage 3c: nothing is typed or pressed in an agent's terminal; only the relay (ACP, no terminal) has prompt and queue."""
         for name in ("herdr", "orca", "herdr-core", "tmux"):
             assert not [member for member in TYPED if hasattr(multiplexers.get(name), member)], name
         assert not hasattr(multiplexers, "Blocked")
     ```

     Delete each test whose subject is a deleted function, and list them in the deviation line. Candidates at 1df6f048 (`grep -nE '\.(prompt|queue|press|interrupt|width|guarded_send)\(|multiplexers\.Blocked' tests/test_multiplexers.py tests/test_orca.py tests/test_orca_live.py tests/test_herdr_core.py tests/test_launch_orca.py`):
     - `test_multiplexers.py`: `test_herdr_queue_sends_one_prompt_with_no_wait_and_a_blocked_agent_is_refused`, `test_herdr_press_is_send_keys`, `test_only_the_two_herdr_modules_press`, `test_herdr_interrupt_is_escape_for_a_working_agent_only`, `test_orca_interrupt_sends_the_interrupt_flag_to_a_working_agent_only`, `test_only_herdr_herdr_core_and_orca_interrupt`;
     - `test_orca.py`: `test_a_waiting_agent_reads_blocked_and_refuses_a_prompt`, `test_a_proven_prompt_is_delivered_even_if_orca_still_reads_done`, `test_a_proven_prompt_that_lands_on_a_dialog_is_delivered_and_blocked`, `test_a_prompt_without_turn_proof_is_unproven`, `test_a_delivered_prompt_stays_delivered_if_the_state_read_fails`, `test_a_prompt_into_a_bare_shell_sends_nothing`, `test_queue_types_one_prompt_with_no_wait`, `test_queue_on_a_dialog_raises_blocked`, `test_queue_into_a_bare_shell_sends_nothing`, `test_queue_unknown_receipt_is_not_replayed`; `test_nested_agent_refuses_delivery`, `test_replacement_at_write_boundary_never_receives_prompt` and `test_discovery_replacement_refuses_original_observation` (each `@pytest.mark.parametrize("send", [orca.prompt, orca.queue])`, which fails at collection once `orca.prompt` is gone); and three whose subject is something else, which keep that subject with `orca.agent`/`orca.live` in place of the prompt: `test_after_a_restart_the_pane_is_unknown_not_gone`, `test_a_pane_key_with_a_stale_tab_and_leaf_does_not_match_its_title`, `test_a_terminal_handle_is_an_address`. These three are the only listed `test_orca.py` tests that survive;
     - `test_herdr_core.py`: `test_prompt_delivers_with_turn_proof`, `test_press_sends_one_named_key`, the four `test_interrupt_*`, `test_width_is_the_terminals_columns`, `test_prompt_reports_blocked_when_the_turn_stops_at_a_dialog`, `test_prompt_on_a_dialog_raises_blocked_and_sends_nothing`, `test_prompt_without_turn_proof_is_unproven`, `test_prompt_to_a_bare_shell_or_a_stale_status_types_nothing`, the three `test_queue_*`; keep its `start_agent` tests;
     - `test_orca_live.py`: `test_live_guarded_prompt_queue_and_exit`; `test_live_adapter_prompt_hooks`, `test_orca_codex_startup_file` and `test_messaging_reference_and_initial_argument` lose their `orca.prompt`/`orca.guarded_send` steps (delete a test that has nothing else left);
     - `test_herdr_core_live.py` `test_a_live_run_end_to_end`: delete its `herdr_core.prompt` step and the `multiplexers.Blocked` it catches (the run's later messages go by the inbox, which the test's other steps already cover); delete the test only if nothing else is left;
     - `test_launch.py`, the `untyped` fixture: delete `monkeypatch.setattr(herdr, "prompt", …)` (the fake's typed verb now raises by itself, step 4);
     - `test_launch_orca.py` `test_targeted_reregistration_refuses_unproven_checkout`: drop the `orca.prompt(old, "do not send")` lambda from its list.

     A test that only used one of them to set up state sets the fake's knob instead. Run and see the new test fail.
  3. Adapters:
     - `orca.py`: delete `guarded_send`, `AcceptedWithoutTurn`, `prompt`, `queue`, `interrupt` and the `Blocked` import. `SUBMIT_WAIT` and `start_agent` stay.
     - `herdr.py`: delete `prompt`, `queue`, `press`, `interrupt` and the `Blocked` import. `screen` stays (`ready`, `quiet`).
     - `herdr_core.py`: delete `send`, `SEND_WAIT`, `press`, `interrupt`, `width`, `prompt`, `queue` and the `Blocked` import. `screen` stays (`start_agent`).
     - `__init__.py`:
       - Delete the docstring items `prompt`, `queue`, `interrupt`, `press` and `width` (keep `screen` if it is listed: herdr and herdr-core keep it), and add: "- relay only: `prompt(pane, text, …)` and `queue(pane, text, …)` send by ACP (muster.multiplexers.relay). No terminal multiplexer has them: nothing is typed into an agent's terminal (design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md, What still types)."
       - In "What needs a terminal", drop `prompt` and `queue` from the lists.
       - Delete `class Blocked` once `grep -rnE 'multiplexers\.Blocked|\bBlocked[,)(]|import .*\bBlocked\b' muster` shows only that class.
  4. Fakes:
     - `fake_orca.orca`, `terminal send` to a handle in `orca_agents`: replace the branch with `raise AssertionError(f"typed into an agent: {text[:80]}")`. A `--interrupt` send raises the same. The shell branch (the start line) stays.
     - `fake_herdr.dispatch`: the `agent prompt` verb (and an `agent send-keys` verb, if one is there; none is at 1df6f048) raises `AssertionError("typed into an agent")`. Delete `submit`, which only that verb calls.
     - `fake_herdr_core.hc_cmd`: `keys`, `interrupt` and `send` to a live agent raise `AssertionError("typed into an agent")`. Delete `pressed`, `interrupted` and `interrupt_outcome`.
     - Fix each knob's comment to say it now gives the inbox stand-in's outcome.
  5. Run the verify, ruff and the whole suite. Commit as "Orca, herdr and herdr-core type and press nothing", then write the record line.

**Verify:** `bash scripts/test-engine.sh tests/test_multiplexers.py tests/test_orca.py tests/test_herdr_core.py tests/test_launch_orca.py tests/test_launch_herdr_core.py tests/test_launch.py tests/test_cleanup_orca.py`

## Task 6

**`muster analysis-start` starts Claude in a herdr analysis workspace with nothing typed**

- **Exists because:** the coordinate skill says "On herdr, start it the way you always have": the coordinator types a start line into the shell pane that `muster open` made. This task takes that typing out of the skill, and a stated feature is never cut, so the engine must start the agent there. `track.analysis_start` handles only tmux (`tmux.analysis_start`) and Orca (`orca.start_agent`). The herdr adapter already starts an agent with nothing typed (`herdr.start_agent`: one `layout.apply`, the ownership rule, `ready`). The skill is a copy of an engine file and cannot call forge's `harness.py`, so the start lives in the engine.
- **Model:** sonnet
- **Files:**
  - `engine/muster/track.py`, `engine/muster/cli.py`
  - `engine/tests/test_herdr_start.py`
  - `engine/skills/coordinate/SKILL.md`, `skills/coordinate/SKILL.md`
- **Interfaces taken/given:**
  - Takes `herdr.start_agent(name, kind, pane_id, argv, env, *, workspace, path, tab, save_pane)` and the analysis record of `cleanup.open_one` (`kind`, `multiplexer`, `workspace`, `label`, `cwd`, `terminal`, `pane`).
  - Gives `muster analysis-start <terminal>` for a herdr record: a new tab labelled `analysis` in the recorded workspace whose one pane, labelled with the record's `terminal`, runs `claude` as its own program in the record's `cwd` (`start_line(["claude"], [])`). The record's `pane` becomes that pane. A second call finds the same pane by the ownership rule and starts nothing new. Exit 0 prints "Claude started in the analysis terminal."; a failure prints "Analysis start could not be confirmed: <error>" and exits 1, as for Orca.
  - The shell pane `muster open` made stays as it is and closes with the workspace (cleanup closes the workspace, `herdr.close_argv`).
  - Pattern: the tmux branch of `analysis_start` (it saves the new pane in the record).
  - The test lives in `tests/test_herdr_start.py`, not `tests/test_orca.py` (where `analysis_start` is tested today): only that file has the herdr world fixture (`world`, `tests.fake_herdr.World`) and already imports `track`.
- **Steps, test first:**
  1. Census, run from `engine`: `grep -rn 'analysis_start\|analysis-start' muster tests`. Expected (1df6f048): `muster/track.py` (`analysis_start`), `muster/cli.py` (the command table and its help), `muster/multiplexers/tmux.py`, `tests/test_cli.py`, `tests/test_orca.py` (`test_analysis_start_uses_recorded_raw_handle`), `tests/test_cleanup_tmux.py` and `tests/test_tmux_live.py`.
  2. In `tests/test_herdr_start.py`, add:

     ```python
     def test_analysis_start_makes_claude_the_own_program_of_a_new_tab_in_the_recorded_workspace(world, monkeypatch, tmp_path):
         """Stage 3c: the coordinator types no start line into a herdr analysis pane; the engine starts Claude there."""
         import json
         from argparse import Namespace

         from muster import cleanup
         from tests import fake_herdr

         monkeypatch.setitem(fake_herdr.AGENTS, "claude", ("claude-code", ["claude"], "claude"))  # a plain claude line
         owned = tmp_path / "owned"
         owned.mkdir()
         monkeypatch.setattr(cleanup, "owned_dir", lambda: owned)
         monkeypatch.delenv("MUSTER_PANE", raising=False)
         record = {"kind": "analysis", "multiplexer": "herdr", "workspace": world.workspace, "label": "notes",
                   "cwd": world.path, "terminal": "term_7", "pane": "shell-pane", "created": 1}
         (owned / "term_7.json").write_text(json.dumps(record))
         assert track.analysis_start(Namespace(terminal="term_7")) == 0
         assert [a["root"]["command"] for a in world.applied] == [multiplexers.start_line(["claude"], [])]
         assert world.applied[0]["tab_label"] == "analysis" and world.applied[0]["root"]["label"] == "term_7"
         pane = json.loads((owned / "term_7.json").read_text())["pane"]
         assert herdr.agent(pane)["name"] == "term_7"
         assert track.analysis_start(Namespace(terminal="term_7")) == 0  # the same pane: nothing new is made
         assert len(world.applied) == 1
         assert not [c for c in world.calls if isinstance(c, list) and c[:3] in TYPED]
     ```

     Run `bash scripts/test-engine.sh tests/test_herdr_start.py` and see it fail (`analysis_start` reads a herdr record as Orca's and fails).
  3. In `muster/track.py` `analysis_start`, right after the tmux branch's `return 0` (inside the `try`), add:

     ```python
             if record.get("multiplexer") == "herdr":  # a new tab whose own program is Claude: nothing is typed (stage 3c)
                 from .multiplexers import herdr

                 def save(pane):
                     record["pane"] = pane
                     core.save_json(cleanup.owned_dir() / f"{handle}.json", record)

                 herdr.start_agent(handle, "claude", None, ["claude"], [], workspace=record["workspace"],
                                   path=record["cwd"], tab="analysis", save_pane=save)
                 print("Claude started in the analysis terminal.")
                 return 0
     ```

     `pane_id` is `None`: `start_agent` finds a pane of this launch by its label (the record's `terminal`) and path (`labelled`), so a second call waits on that agent and makes no second one. A workspace that is gone makes `layout.apply` fail with herdr's code, which the existing `except runs.ERRORS` prints.
     Docstring of `analysis_start`: "Start Claude in a recorded analysis workspace: on Orca and tmux in the exact recorded terminal's empty shell, on herdr in a new tab whose own program is Claude. Nothing is typed after Orca's start line."
  4. In `muster/cli.py`, the `analysis-start` help becomes `"start Claude in a recorded analysis workspace (Orca, tmux or herdr)"`.
  5. In `engine/skills/coordinate/SKILL.md` (at 1df6f048, byte-equal to `skills/coordinate/SKILL.md`):
     - In `## Analysis workspace (no pull request)`, replace these four lines (as wrapped at 1df6f048):

       ```text
       It prints the record as JSON (`workspace`, `pane`, `terminal`). Start the agent in that `pane`. On herdr, start it the way you always
       have. On Orca or tmux the record has `"multiplexer": "orca"` or `"tmux"`. Run `muster analysis-start <terminal>` with its
       `terminal` field. It proves that the recorded terminal still has an empty shell and replaces the shell with Claude.
       If the command fails, tell the human what it said; never retry a start whose delivery is uncertain.
       ```

       with:

       ```text
       It prints the record as JSON (`workspace`, `pane`, `terminal`). On herdr, Orca or tmux the record has `"multiplexer": "herdr"`,
       `"orca"` or `"tmux"`. Run `muster analysis-start <terminal>` with its `terminal` field. On Orca or tmux it proves that the
       recorded terminal still has an empty shell and replaces the shell with Claude; on herdr it opens a new tab in the recorded
       workspace whose own program is Claude. Never type a start line into the pane yourself.
       If the command fails, tell the human what it said; never retry a start whose delivery is uncertain.
       ```
     - Copy the file byte for byte to `skills/coordinate/SKILL.md`.
  6. Run the verify, ruff and the whole suite. Commit as "muster analysis-start starts Claude on herdr with nothing typed", then write the record line. Not shown live: unit tests with the fake herdr world show this start; the record line says "not shown live".

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_start.py tests/test_orca.py tests/test_cli.py tests/test_cleanup_tmux.py && bash hooks/standards.test.sh`

## Task 7

**Docs, `engine/AGENTS.md`, the coordinate skill and engine comments stop saying an agent is typed to; then the records**

- **Exists because:** several docs, instruction files and comments still describe typing:
  - `GLOSSARY.md`, **Reply**, says a Reply "is typed into the agent's terminal";
  - `docs/muster/reference.md` (the `muster reply`, `muster approve`, `muster interrupt` and `muster analysis-start` rows, the debugger's note, the coordinator's message and the `approve` key of the status) and `docs/muster/setup.md` (**Questions**) describe typed replies, a stop key, a pressed approve key, the herdr, Orca and herdr-core Codex message commands, and an analysis start for Orca or tmux only. 3b T12 left the `muster approve` row to the forge side, and 3b-forge did not take it;
  - `engine/AGENTS.md`: "## Orca terminal delivery" (accepted queue, nested agent), "## Herdr start" (Orca's typed line has no "What still types" pointer, and "`multiplexers/herdr.md` keeps `herdr agent start`", false after plan Stage 3c-forge), and "## tmux ownership" ("Prompt, queue and roles open only for …");
  - code: comments and docstrings in `engine/muster/launcher.py`, `engine/muster/adhoc.py` and `engine/muster/multiplexers/herdr.py`;
  - `engine/skills/coordinate/SKILL.md` still types a Codex message on herdr (`herdr agent prompt`) and herdr-core (`hc send --wait`), and its Orca steps describe the typed route. Neither 3b plan took it.
- **Model:** sonnet
- **Files:** `GLOSSARY.md`, `docs/muster/reference.md`, `docs/muster/setup.md`, `docs/muster/architecture.md`, `engine/AGENTS.md`, `engine/muster/launcher.py`, `engine/muster/adhoc.py`, `engine/muster/multiplexers/herdr.py`, `engine/skills/coordinate/SKILL.md`, `skills/coordinate/SKILL.md`, `docs/learnings.md`
- **Interfaces taken/given:** describes Tasks 2-6. Find each sentence by its old words (`grep -nF`). If the old words are gone, apply the rule in step 8 to what is there. `tests/test_tmux_gate.py::test_engine_agents_rules_match_the_gate` needs "PROVEN" to stay in engine/AGENTS.md's "## tmux ownership". Gives plan Stage 3c-forge a coordinate skill that its `TYPED` check in `hooks/multiplexers.test.sh` (which reads `engine/skills/coordinate/SKILL.md`) accepts: after step 14 the skill holds no `herdr agent prompt|send-keys|start`, `hc send|keys|interrupt`, `orca terminal send` or `--task` line, and its one `hc run` line keeps `--no-parent`. The engine/AGENTS.md sentences of step 10 name plan Stage 3c-forge's `herdr-start` and the design's "What still types", which that plan writes.
- **Steps:**
  1. `GLOSSARY.md`, **Reply**: replace "It is typed into the agent's terminal as its next prompt, and it is not an answer to a request." with "It reaches the agent by its inbox (claude, pi, omp) or its own app-server (codex) as its next prompt, never typed into its terminal, and it is not an answer to a request."
  2. `reference.md`, `muster reply` row:
     - "Types the human's text into the terminal of a Full access run's Codex agent (one line: each run of white space becomes one space); only Codex is typed to. A claude, pi or omp agent takes it as a message in its inbox instead, never typed:" becomes "Sends the human's text to a Full access run's agent: a claude, pi or omp agent takes it as a message in its inbox, a Codex agent through its own app-server; nothing is typed:".
     - "anything else is refused and nothing is typed" becomes "anything else is refused and nothing is sent".
     - "Keeps the message's lines where `engine/tests/contract/chat/gate.json` proves a paste of many lines; else one line." becomes "Keeps the message's lines."
  3. `reference.md`, `muster interrupt` row:
     - "Presses the stop key of a Full access run's working agent (a claude, pi or omp agent gets an `interrupt` command by its inbox, for the turn that runs when the command starts); refused when a dialog is open or Stop is not proven for that terminal (`gate.json`)." becomes "Stops the turn of a Full access run's working agent by its inbox (claude, pi, omp) or its own app-server (codex), for the turn that runs when the command starts; refused when a dialog is open, and for a Codex started by hand (no server of its own)."
     - "presses nothing" becomes "stops nothing".
  4. `reference.md`, the `muster approve` row: replace its text from "Answers the approval dialog of a Full access run's Codex agent with one key in its terminal" up to and not including "With `--deny --message` the reason is then sent as the agent's next message." with "Answers the pending approval of a Full access run's Codex agent through the agent's own app-server: allow with `--allow`, deny with `--deny`, only for exactly the command Home drew. `--expect` is the `id` of the run's `approve` key as Home drew it: when the agent asks for another command by then, nothing is answered, and the server answers only when exactly one pending approval has that command. Nothing is typed or pressed." Then replace "`--message` with `--allow` is refused before any key" with "`--message` with `--allow` is refused first", and "unless the run's `approve` key is set (the Herdr desktop app and herdr only)" with "for a Codex started by hand (no server of its own), and unless the run's `approve` key is set".
  5. `reference.md`:
     - In the debugger's note, "your words are typed into its pane" becomes "your words reach it by its inbox or, for Codex, its own app-server".
     - In the coordinator's paragraph, "which it delivers through the run's multiplexer, or for claude, pi and omp by the agent's inbox (`muster message`) (for Codex: herdr `agent prompt`, Orca `terminal send --wait-submit`, herdr-core `hc send --wait`)" becomes "which it delivers once with `muster message`, by the agent's inbox (claude, pi, omp) or its own app-server (codex)".
     - In the status's `approve` key, "when a Codex agent of a Full access run shows its approval dialog in a terminal of the Herdr desktop app or herdr, where `muster approve` can press the key" becomes "when a Codex agent of a Full access run with its own app-server asks to run a command, which `muster approve` answers through that server".
  6. `setup.md`, **Questions**:
     - "the answer is typed into its pane (Codex), or for a claude, pi or omp role sent to its inbox" becomes "the answer goes to its inbox (claude, pi, omp) or its own app-server (codex)".
     - "the answer is typed into the pane (a claude, pi or omp agent gets it by its inbox instead), by you or by the coordinator agent when you ask it to send it" becomes "the answer reaches the agent by its inbox or, for Codex, its own app-server, from Home or from the coordinator agent when you ask it to send it".
     - "is typed into the pane by muster (a claude, pi or omp agent gets it by its inbox instead)" becomes "reaches the agent by its inbox or, for Codex, its own app-server".
  7. `architecture.md`, **Agent launch**: "and sends the brief as the first prompt" becomes "and gives the brief as the agent's start argument or by its inbox (Orca types one start line; nothing is typed after it)".
  8. Run the grep below. For each hit that says the engine or forge types, presses or sends keys to an agent, write what Tasks 2-6 made true. Leave a person's typing, Orca's start line and history.

     `grep -nE 'typed|types into|type into|press(es)? (one|a|the) key|stop key|send-keys|agent prompt|hc send|terminal send|wait-submit|chat\.(LINES|INTERRUPT)' GLOSSARY.md docs/muster/*.md`

     Known keepers (1df6f048 wording): `GLOSSARY.md` **Inbox** ("without typed input"), `setup.md` "one typed with `--model`" (a model name), `reference.md` "a typed note" (twice, a person's note to a debugger), "a typed reply is refused" in `reference.md` (a person's reply to a request with no send-back choice), and "The coordinator agent never types into a pane on its own" (true).
  9. Run the grep below and list every hit:

     `grep -nE 'typed|types into|type into|press(es)? (one|a|the) key|stop key|guarded send|send-keys|agent prompt|hc send|terminal send|wait-submit|queue\)|accepted queue|gate.json. there has a pass' engine/AGENTS.md`
  10. `engine/AGENTS.md`:
     - In "## Orca terminal delivery" (it has no sentence about a guarded send at 1df6f048), delete "A native refusal, a dialog, an accepted queue and uncertain prompt delivery are distinct outcomes.", and "A Full access agent nested under an interactive shell cannot take engine messages until agent ownership is proven.".
     - In "## Herdr start", the sentence "Orca keeps its typed `exec env …` start line (design `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, Open question 3)." gets "; it is a start that still types (design, What still types)" before its full stop.
     - In "## Herdr start", "`multiplexers/herdr.md` keeps `herdr agent start`: it is the skills' own start in the person's pane, not an engine start." becomes "`multiplexers/herdr.md` starts every agent with `multiplexers/harness.py herdr-start`, which sends the same `layout.apply` (the forge side does not import this module)."
     - "## Agent inbox" has no "Only Codex keeps typed routes" at 1df6f048 (3b's **Scope** bullet replaced it): nothing to delete there.
     - In "## tmux ownership", "Prompt, queue and roles open only for the `(kind, mode)` entries of `PROVEN`" becomes "Roles open only for the `(kind, mode)` entries of `PROVEN`". Keep "PROVEN".
     - Add one sentence under "## Agent inbox": "No terminal multiplexer module has `prompt`, `queue`, `press`, `interrupt` or `width` (the relay's ACP `prompt` and `queue` aside; herdr and herdr-core keep `screen`, which only reads); `tests/test_multiplexers.py::test_no_terminal_multiplexer_types_into_an_agent` holds it."
  11. Run the step 9 grep again. What is left must be a person's typing, Orca's start line or history. List the keepers in the deviation line.
  12. `docs/muster/reference.md`, the `muster analysis-start <terminal>` row: "Starts Claude in the verified empty shell of an Orca or tmux analysis terminal opened by `muster open`, replacing that shell." becomes "Starts Claude in an analysis workspace opened by `muster open`: on Orca or tmux in the verified empty shell of its terminal, replacing that shell; on herdr in a new tab of the workspace whose own program is Claude (Task 6)."
  13. Code comments. Find them with `grep -nE 'typed into|typed\b|type into|types into|Esc in the terminal|agent prompt --wait|hc send. types' engine/muster/launcher.py engine/muster/adhoc.py engine/muster/multiplexers/herdr.py`, and change:
     - `engine/muster/launcher.py`: the module docstring's "a trusted herdr worktree, a tab, the agent started with no task, then the brief" → "a trusted worktree, then the agent started as its terminal's own program, with the brief as its start argument or by its inbox; nothing is typed after Orca's start line"; the comment that names "`agent prompt --wait` for codex on herdr" says instead that Codex takes its brief as its start argument on every multiplexer; delete the comment "How `hc send` types a prompt sent from inside an hc terminal …" with its constant when `grep -rn` shows no reader of that constant left (else keep both and list it). "a person's /new and a typed prompt", "so a typed brief could answer one" (history) and the stage 3b refusal's words stay.
     - `engine/muster/adhoc.py`: `catch_up`'s "Before a send-back is typed" → "Before a send-back is sent"; the docstrings that say "words are typed into the pane (answer_blocked)" and "words are typed into the pane while the run is still asking" say "words go to the agent by its inbox or its own app-server"; "a prompt typed in the pane" and "a typed answer" (a person's typing) and "one typed with --model" stay.
     - `engine/muster/multiplexers/herdr.py`: the module docstring "a trusted worktree, a tab made with the agent in it (nothing typed), then the brief." → "a trusted worktree and a tab made with the agent in it; nothing is typed (the brief is the start argument or goes by the agent's inbox)." The `START_WAIT` comment ("herdr agent start --timeout 120000 before stage 4b") is history: it stays. `press`, `interrupt` and their docstrings are gone after Task 5.
     - `docs/surfaces.md` ("with either a choice or typed reply": the person's reply) and `engine/README.md` ("Watch it or type into it directly": the person) say what a person types: they stay. List them as keepers.
  14. In `engine/skills/coordinate/SKILL.md` (at 1df6f048, byte-equal to `skills/coordinate/SKILL.md`):
     - In `## Message a running agent`, replace from the paragraph that begins "When the row's `agent` is `claude`, `pi` or `omp`, on every multiplexer:" (it ends "The steps below are for `codex`.") through the herdr steps, the tmux sentence, the Orca steps and the herdr-core steps, up to and not including "This covers only a message the human asked for.", with:

       > For any `agent` (`claude`, `codex`, `pi` or `omp`), on every multiplexer: write the human's words to a file with your file tool or a quoted heredoc (`<<'EOF'`), never `echo`, and deliver it once with `muster message <run> --file <message file>`, where `<run>` is the row's `card`. The agent takes it by its inbox (claude, pi, omp) or its own app-server (codex). Exit 0 means that the agent accepted it, nothing more. A refusal means nothing was sent: tell the human its words ("This agent has no inbox. Restart this agent." for an agent started before its kind had one). If delivery could not be confirmed, tell the human to look at the agent's terminal. Never type into its terminal, send keys, interrupt or relaunch, and never retry an uncertain delivery. A message that begins with `/` runs as a command only while the agent is idle.
     - In the line "Never open a coding pane by hand (`herdr worktree create`, `herdr agent start`, …", replace `herdr agent start` with "herdr's own agent start" (unquoted), so the line matches no `TYPED` command.
     - In the "never" list, replace the two lines

       ```text
       - type into or read-and-mirror the terminal pane, or start, stop or prompt any agent, except to deliver a
         message the human explicitly asked you to send (Message a running agent, above);
       ```

       with

       ```text
       - type into or read-and-mirror the terminal pane, or start, stop or prompt any agent, except to deliver a
         message the human explicitly asked you to send, once, with `muster message` and never through the pane
         (Message a running agent, above), or to start an analysis agent with `muster analysis-start`;
       ```
     - Copy the file byte for byte to `skills/coordinate/SKILL.md`.
     - Check that plan Stage 3c-forge's `TYPED` check will accept the skill. Both commands below print nothing:

       ```bash
       grep -nE -- 'herdr agent (prompt|send-keys|start)|herdr pane (run|send-text|send-keys)|hc (send|keys|interrupt)( |`|$)|orca (terminal send|orchestration send)|orca terminal create [^`]*--command|tmux send-keys|herdr-app do [^`]*--task|herdr-app do terminal\.(send_key|paste|paste_image)' engine/skills/coordinate/SKILL.md
       grep -nE 'hc run ' engine/skills/coordinate/SKILL.md | grep -vE -- '--no-notify|--no-parent'
       ```
  15. Records. Append `## remove-typed-input-engine (PR #<n>, <date>)` to `docs/learnings.md`, in the file's "finding → rule" form: what each task's census found, any kept candidate (from the deviation lines), and that the herdr analysis start (Task 6) was shown by unit tests with the fake herdr world and not shown live. Check that `## Deviations` holds one `- Stage 3c-engine T<N>` line for each N = 1..6.
  16. Run `bash hooks/glossary.test.sh` on each changed doc, `bash hooks/standards.test.sh`, `node --test home/*.test.js`, `bash scripts/test-engine.sh tests/test_tmux_gate.py`, ruff and the whole suite. Commit as "Docs and comments: nothing is typed to an agent", then write the record line; its deviation part lists the keepers of steps 8, 11 and 13.

**Verify:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && bash scripts/test-engine.sh tests/test_tmux_gate.py && grep -q '^## remove-typed-input-engine (PR #' docs/learnings.md && test "$(grep -c '^- Stage 3c-engine T' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md)" -ge 6 && ! grep -nE 'herdr agent prompt|hc send' engine/skills/coordinate/SKILL.md && ! grep -nE 'Types the human|stop key|press the key|one key in its terminal|only Codex is typed|herdr .agent prompt|keeps its typed routes|Only Codex keeps typed|guarded send|presses one key' GLOSSARY.md docs/muster/*.md engine/AGENTS.md`

## Not in this plan

These candidates still have a caller, so they stay:
- **Relay `prompt` and `queue`** (`engine/muster/multiplexers/relay.py`, ACP with no terminal). The relay-gated `mux.prompt`/`mux.queue` in `track.reply` and `mux.prompt` in `decisions._send` call them.
- **`decisions.wait_for_prompt`.** Called by `decisions._send`'s relay branch and by `type_prompt`'s already-seen path.
- **The `--resend` path.** `muster recover --resend` (`intake.recover` → `adhoc.recover` → `launcher.ensure`/`send_prompt`) resends a brief by the inbox after a person's choice. It never types.
- **Launcher's Orca startup helpers** (`startup_path`, `startup_reference`, `verify_startup`, `publish_startup`, `startup_contract`, `check_startup`). `ensure` and `send_prompt` use them, and the reference is Orca Codex's start argument.
- **Orca's start line.** `orca.start_agent`'s `terminal send … --enter`, called through `launcher.take_agent` (`multiplexer.start_agent`) and by `track.analysis_start` for Orca. `orca.SUBMIT_WAIT` is read by `launcher.prompt_by_inbox` and `launcher.send_prompt` (the deadline they give `wait_for_receipt`).
- **`herdr.screen` and `herdr_core.screen`.** They read a screen; `herdr.ready`, `herdr.quiet` and `herdr_core.start_agent` call them.
- **Not typing at all:** `tmux.analysis_start` (`respawn-pane`), `track.one_line` (`reply`, `approve --message`), and `send_prompt`'s `wrapped_herdr` ownership checks.
- **Fake knobs.** `fake_orca.typed` (records Orca's start line; read by `test_launch_orca.py`), `fake_orca.send_mode`, `fake_herdr.prompt` and `fake_herdr_core.hc_send` (read by each fake's `take`, which `tests/fake_inbox.py` calls).
- **The adapters' `DIALOG` flag** (`claude.py`, `codex.py`, `pi.py`, `omp.py`; read by `adhoc.py` and `test_kinds.py`): another name than `track.DIALOG`.
- **History rows.**
  - `contract/launch/gate.json`, all rows including the orca/herdr `native` ones and the observations that mention queue. Read by `tests/test_launch_gate.py` and `test_tmux_gate.py::test_the_gate_is_exactly_the_recorded_evidence`.
  - `contract/messaging/gate.json` and its README. Every row is read by `tests/test_messaging_gate.py`.
  - The chat gate's `session-id` and `children` (read by `test_chat_gate.py` and `test_chat.py::test_children_gate_matches`), and its `proved` and `notes` text as the record.
- **The person stand-ins' typing.** `multiplexers/pairs_live.py` (`type`, `answer`) and `/new` in `engine/tests/test_codex_by_server_live.py`.
- **`except multiplexers.Refused` in `track.reply` and `track.message`.** The relay's `wait_for_inbox` still raises `Refused`, so the handlers keep a raiser; they stay.
- **Orca's start by argument list.** Upstream, as the design asks.
- **Plan Stage 3c-forge** (branch `chore/remove-typed-input-forge`, built after this plan's PR and PR #831 merge): `multiplexers/harness.py herdr-start`; the live start-argument probes for claude, pi and omp; the multiplexer files and the `TYPED` check in `hooks/multiplexers.test.sh`; Home's `open`; `AGENTS.md`, `home/AGENTS.md` and `home/model.js` prose; the design's "What still types" section and the closing records; the live Codex proof on herdr TUI. Forge's Orca starts (`orca agent launch --prompt`, the one Codex `orca terminal create --command` line) and the first prompts of any kind whose start argument is not shown are that plan's.

# Scrub the records and comments of the typed route

**Goal:** no text, name or dead code in the repository describes typing into an agent's terminal as a live route. No behaviour changes. Closes #833.

**Design:** `docs/decisions/2026-12-21-scrub-typed-input.md`

**Branch:** `chore/scrub-typed-input`

**Verify the whole feature:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && bash hooks/multiplexers.test.sh && bash hooks/track.test.sh && node --test home/*.test.js && (cd engine && uv run ruff check muster tests) && bash scripts/test-engine.sh`

**Background for every task.** Forge and muster (the engine, `engine/`) no longer type into a running agent's terminal. A message, a send-back, a Stop and an approval go by the agent's inbox (claude, pi, omp: a command file) or by Codex's own app-server. An approval of a Codex is answered by its exact command; no key is pressed and no screen is read. What still types: Orca's start lines, and a person. The record of that change is `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (read its "What still types" before you edit). Line numbers below are from commit d6531380; find each place by the quoted words, and if the words are not in the file, skip that item and say so in your report. A person's own typing ("the human typed in the pane", Home's text box, Enter in a web form) is not stale: leave it. Use the words of `GLOSSARY.md`. Commit messages and the pull request carry no AI attribution. Followed: the stage pull requests #834 and #836, which corrected text in the same files in the same way (see `git show 930d582e`).

## Task 1
**Agent rules, the glossary, the manual and Home's comments say what is true now**

**Exists because:** #833: a reader of these texts looks for a key press or a typed message that no longer exists.

**Model:** sonnet

**Files:** `AGENTS.md`, `engine/AGENTS.md`, `home/AGENTS.md`, `GLOSSARY.md`, `docs/muster/setup.md`, `docs/muster/reference.md`, `home/actions.js` (comments only). No interface changes.

**Steps:**

1. `AGENTS.md`, the bullet that starts "The Orca adapter passes resolved models" (line 11). Replace the sentence that starts "The private startup file passed all four live Codex normal and interrupted-recovery cases" with: "Since stage 3b the startup reference is the Codex screen's start argument, and nothing is typed after Orca's start line." Replace the sentence "Earlier normal role delivery-unknown and intermittent native tab Unknown before sends remain recorded; the tab failure did not recur in the instrumented gate and its cause is unresolved." with "An intermittent native tab Unknown remains recorded; it did not recur in the instrumented gate and its cause is unresolved." Leave the rest of the bullet.
2. `AGENTS.md`, the bullet that starts "tmux standalone return reports never use terminal input" (line 39). Change "engine prompt delivery and roles on tmux open only for the `(kind, mode)` entries of `PROVEN` in `engine/muster/multiplexers/tmux.py` (plain for claude, codex, pi and omp; role for all four; no queue)" to "engine starts and roles on tmux open only for the `(kind, mode)` entries of `PROVEN` in `engine/muster/multiplexers/tmux.py` (plain for claude, codex, pi and omp; role for all four)".
3. `engine/AGENTS.md`, under "## Orca terminal delivery": change "bind recovery and role prompts to their original terminal" to "bind recovery to the original terminal".
4. `home/AGENTS.md` line 5: change "a second one is refused and types nothing" to "a second one is refused and sends nothing".
5. `home/AGENTS.md` line 23 ("The engine checks it again after the terminal lookup") and `docs/muster/reference.md` line 52 ("looking up the terminal", in the `--expect-ask` sentence): read `reply` in `engine/muster/track.py` and find where `--expect-ask` is checked the second time. Name in both texts the step the code does there (for example "after it finds the agent's session"). If the code does look up a terminal there, leave both texts and say so in your report.
6. `GLOSSARY.md` line 151 (the entry **Agent inbox**): change "of a running pi or omp session" to "of a running claude, pi or omp session".
7. `docs/muster/setup.md` line 177: change "it types nothing into a detached terminal or one with no agent" to "it sends nothing to a detached terminal or one with no agent" (keep the line wrap tidy).
8. `docs/muster/setup.md` lines 179 to 182, the bullet that starts "Muster replaces the verified launch shell with the agent.": replace the whole bullet with: "- Muster replaces the verified launch shell with the agent. The start requires the exact terminal incarnation; agents nested under an interactive shell and legacy encoded pane addresses without saved incarnation proof are refused. Use the agent's terminal in that case. After the start line nothing is typed: a message goes by the agent's inbox or, for Codex, its own app-server."
9. `home/actions.js`: replace the comment above `async interrupt(` ("One Esc for the agent of a chat that runs in a terminal. …") with "// Stop for the agent of a chat that runs in a terminal, sent by its inbox or its own app-server (muster interrupt). The engine's interrupt flag says when it is safe; Home never decides that by itself." Replace the comment above `async approve(` ("One key for the approval dialog …") with "// An answer to the approval a Full access run's Codex agent asks for, sent through its own app-server by the exact command (muster approve --expect). No key is pressed and no screen is read. The engine's approve id says when it can be answered."

**Verify:** `sh -c '! grep -nE "screen before it presses|One Esc for the agent of a chat" home/actions.js && ! grep -n "when the brief was still typed" AGENTS.md && ! grep -n "of a running pi or omp session" GLOSSARY.md && ! grep -n "An accepted queue is sufficient" docs/muster/setup.md && bash hooks/glossary.test.sh && node --test home/*.test.js'`

## Task 2
**Engine comments, docstrings and one message say what is true now**

**Exists because:** a comment that says "typed" beside code that sends by the inbox misleads the next change to that code; the message "Nothing was pressed" names a key press that no longer exists.

**Model:** sonnet

**Files:** `engine/muster/launcher.py`, `engine/muster/decisions.py`, `engine/muster/multiplexers/__init__.py`, `engine/muster/multiplexers/orca.py`, `engine/muster/multiplexers/herdr.py`, `engine/muster/multiplexers/herdr_core.py`, `engine/muster/pictures.py`, `engine/muster/track.py`, `engine/muster/runs.py`, `engine/muster/adhoc.py`, `engine/tests/test_track_approve.py`, `engine/tests/test_track_interrupt.py`, `engine/tests/test_send_back_follows.py`, `engine/tests/contract/inbox/README.md`, `docs/muster/reference.md`. Rules: `engine/AGENTS.md`. Comments, docstrings, test names and one message string only: change no logic. Keep each line within the file's line length (ruff).

**Steps:**

1. Message. `engine/muster/track.py` line 431: change the string "Not sent: a message goes only with --deny. Nothing was pressed" to "Not sent: a message goes only with --deny. Nothing was sent". Change the same string in `engine/tests/test_track_approve.py` (line 201) and in `docs/muster/reference.md` (line 53). Then `grep -rn "Nothing was pressed" engine home docs/muster --exclude-dir=.venv --exclude-dir=node_modules` and change every other copy there. Leave `docs/decisions/` and `docs/plans/` alone: they quote the old words as a record.
2. `engine/muster/track.py` line 423 docstring: "the status's approve key" becomes "the status's approve id".
3. `engine/muster/launcher.py` lines 47 to 52, the block comment "# --- The pane launch, shared with ad-hoc runs": delete the sentence "A timeout or agent_prompt_stalled does not prove nothing arrived (herdr's agent-automation.mdx): the evidence is read before anything is sent again, and an unknown is never resent without a person's --resend." and put in its place "An uncertain delivery stays uncertain: the evidence is read before anything is sent again, and an unknown is never resent without a person's --resend."
4. `engine/muster/launcher.py`, the docstring of `take_tmux` (lines 594 to 595): replace it with `"""The agent as the pane's own process. On a proven route its start argument is the brief: nothing is typed, so no dialog can take it as an answer."""`.
5. `engine/muster/decisions.py` line 2006: "as for a typed one" becomes "as for a busy one".
6. `engine/muster/multiplexers/__init__.py` lines 38 to 42: the comment "A multiplexer whose agents are not processes in a terminal it can type into" becomes one that gives the real reason a relay lacks `open_tab`, `screen` and `start_agent`: it has no pane to start or read. Line 80, the `Refused` docstring ("The multiplexer could not prove safe delivery and sent nothing."): replace with "A start or an inbox send was refused, and nothing was sent." In the comment above `ZSH = "/bin/zsh"` (lines 88 to 90), change "as the typed line's shell did" to "as the old typed start line's shell did". In the docstring of `start_line` (lines 96 to 99), delete the words ", as\n    typed before" inside the first parenthesis and the words " as the typed\n    line's shell did" after "expands"; keep "Nothing is typed." and re-wrap the lines. Leave `clean_env` line 83 ("the shell the line is typed into"): Orca still types its start line.
7. `engine/muster/multiplexers/orca.py` lines 1 and 9 ("Claude typed into it", "Claude is typed into a shell"): say that only the start line is typed into the shell and that messages go by the agent's inbox or its own server. At `SUBMIT_WAIT = 30` (line 47) add or correct the comment: it is the seconds to wait for a startup receipt; keep the name.
8. `engine/muster/multiplexers/orca.py` line 45, `herdr.py` line 39, `herdr_core.py` line 42, the `START_WAIT` comments that name "herdr's start --timeout 120000" or "agent start … before stage 4b": say that it is the engine's own wait for the agent to be ready after the direct start.
9. `engine/muster/pictures.py` line 105 ("neither may be typed into a terminal"): say that control characters are kept out of messages and logs.
10. `engine/muster/runs.py` line 415: "a typed answer reaches the pane" becomes "an answer reaches the agent". `engine/muster/adhoc.py` lines 246 and 713: "as a typed answer does" becomes "as an answer does", "the agent saw a typed answer" becomes "the agent saw the answer". In `adhoc.py` line 688 leave "a prompt typed in the pane" (that is a person) and change "a typed answer the agent already saw ends sent" to "an answer the agent already saw ends sent".
11. Rename these tests, and change no assertion. `engine/tests/test_track_approve.py`: `test_no_approval_no_key` → `test_no_approval_no_answer`; `test_a_stale_approval_does_not_press_a_key_for_an_unavailable_run` → `test_a_stale_approval_sends_no_answer_for_an_unavailable_run`; `test_native_move_during_approval_presses_nothing` → `test_native_move_during_approval_sends_nothing`. `engine/tests/test_track_interrupt.py`: `test_a_stop_of_a_chat_that_moved_on_presses_nothing` → `test_a_stop_of_a_chat_that_moved_on_sends_nothing`; `test_native_move_during_interrupt_selection_presses_nothing` → `test_native_move_during_interrupt_selection_sends_nothing`. `engine/tests/test_send_back_follows.py`: in the docstring at line 22 "the moment the prompt is typed" → "the moment the prompt is sent"; `test_the_worktree_is_at_the_pushed_commit_when_the_prompt_is_typed` → `…_when_the_prompt_is_sent`; `test_the_worktree_follows_in_any_state_the_send_types_into` → `test_the_worktree_follows_in_any_state_the_send_reaches`; rename the local variable `typed` to `sent` everywhere in that file.
12. `engine/tests/contract/inbox/README.md` line 3 ("stage 3a adds the client … which no caller uses yet") and line 53 ("Stage 3b's callers reach it through `agent_inbox.deliver`"): put both in the present tense: every caller reaches the client through `agent_inbox.deliver`.

**Verify:** `sh -c '! grep -rn "Nothing was pressed" engine/muster engine/tests docs/muster home && ! grep -n "agent_prompt_stalled does not prove" engine/muster/launcher.py && (cd engine && uv run ruff check muster tests) && bash scripts/test-engine.sh tests/test_track_approve.py tests/test_track_interrupt.py tests/test_send_back_follows.py'`

## Task 3
**Names that say "typed" for something that types nothing**

**Exists because:** `decisions.type_prompt` has the docstring "Nothing is typed", and a reader of its five callers still believes the engine types.

**Model:** sonnet

**Files:** `engine/muster/decisions.py`, `engine/muster/adhoc.py`, `engine/muster/pipeline.py`, and the tests `engine/tests/test_blocked_request.py`, `test_decisions.py`, `test_orchestrator_build.py`, `test_orchestrator_hold.py`, `test_orchestrator_root.py`, `test_outside_push.py`, `test_review_end.py`, `test_revision_retry.py`, `test_role_runs.py`, `test_state_walk.py`, `test_launch.py`. Rules: `engine/AGENTS.md`. Interface given to neighbours: `decisions.give_prompt`, same arguments and return value as `decisions.type_prompt` today.

**Steps:**

1. Check that the name is free: `grep -rn "give_prompt" engine` prints nothing. If it prints a line, stop and report.
2. Rename `type_prompt` to `give_prompt` in every file under `engine/muster` and `engine/tests` (definition, calls, `monkeypatch.setattr(decisions, "type_prompt", …)`, comments). Do not edit files under `docs/`: old decisions keep the old name.
3. `engine/tests/test_launch.py`: rename the fixture `untyped` (line 885) to `inbox_agent` in its definition and in every test that takes it.
4. `engine/tests/test_blocked_request.py`: rename the fixture `typed` (line 51) to `sent` in its definition and in every use. Rename `test_a_typed_answer_reaches_the_pane_and_the_run_goes_back_to_work` to `test_an_answer_reaches_the_agent_and_the_run_goes_back_to_work` and `test_stop_archives_the_run_and_types_nothing` to `test_stop_archives_the_run_and_sends_nothing`. Leave the other test names and the comments "the human typed in the pane" and "marks the typed words": they are a person's words.

**Verify:** `sh -c '! grep -rn "type_prompt" engine/muster engine/tests && ! grep -n "untyped" engine/tests/test_launch.py && (cd engine && uv run ruff check muster tests) && bash scripts/test-engine.sh tests/test_blocked_request.py tests/test_decisions.py tests/test_launch.py'`

## Task 4
**Code and assertions that nothing uses**

**Exists because:** a branch that is always true and a set that is always empty read as if a typed route or a report socket could still exist.

**Model:** sonnet

**Files:** `engine/muster/launcher.py`, `engine/tests/test_launch.py`, `multiplexers/pairs_live.py`. No interface changes, no behaviour change.

**Steps:**

1. `engine/muster/launcher.py`, in `send_prompt` near line 1038: after `if not by_inbox: … raise LaunchFailure(...)`, the next statement is `if by_inbox:`, which is always true there. Remove that `if` line and move its body one level left; keep its comment ("before "sending" is saved: a Stop or a kill in this wait has sent nothing") above the `try`. In the comment of the first `if` and in its message, leave the words as they are (the message "a brief is never typed" is held by tests).
2. `engine/tests/test_launch.py`: `engine/tests/fake_herdr.py` raises on `agent prompt` and on `send-keys` (read it near line 283 to confirm; if it does not raise, skip this step and report). So `not herdr_calls(world, "agent", "prompt")` and `not herdr_calls(world, "pane", "send-text")` check nothing. In `test_codex_takes_its_brief_as_the_start_argument_and_nothing_is_typed` delete the line `assert not herdr_calls(world, "agent", "prompt") and not herdr_calls(world, "pane", "send-text")`. In `test_no_brief_is_typed_to_an_agent_started_without_it` change the last line to `assert caught.value.kind == "refused"`. If `herdr_calls` then has no other use in the file, remove its definition or import (ruff will say).
3. `multiplexers/pairs_live.py`: `self.sockets` (lines 331, 368, 427 to 428, 441) collected the report socket of pi and omp (`/tmp/fx-…/s`). pi and omp now have a file inbox and make no socket (`pi/extensions/track.ts`, `reportInbox`). The folder `/tmp/fx-…` that `pi/extensions/track.ts` still makes (`mkdtempSync("/tmp/fx-")`) holds the inbox folders `in` and `out`, and no socket named `s`: that is expected. Confirm that no socket is made: `grep -nE "createServer|\.listen\(" pi/extensions/track.ts engine/muster/pi_events.ts` prints nothing. If it prints a line, stop and report. Else delete the attribute, the line that fills it, the loop over it near line 427, and its part of the `gone` list at line 441 (keep `self.tmp`, `str(self.folders)` and `*self.servers`).

**Verify:** `sh -c '! grep -n "self.sockets" multiplexers/pairs_live.py && ! grep -nE "^[[:space:]]+if by_inbox:" engine/muster/launcher.py && python3 -m py_compile multiplexers/pairs_live.py && (cd engine && uv run ruff check muster tests) && bash scripts/test-engine.sh tests/test_launch.py'`

## Task 5
**Delete the learnings of the typed route, mark the partly retired decisions, correct the citations**

**Exists because:** ten learnings give rules for screen matching, key presses and typed startup text that no code does any more, and 15 decisions describe the typed route in part; a deletion shifts the line numbers that other files cite.

**Model:** sonnet

**Files:** `docs/learnings.md`, `docs/decisions/*.md` (the files named below), `engine/tests/contract/inbox/README.md` (one citation), `scripts/install.py` (one comment), `AGENTS.md`. Delete no decision file.

**Steps, in this order:**

1. **Delete these ten lines of `docs/learnings.md`.** Each is one bullet on one line. Find each by its first words and delete the whole line. (Old line number, first words.)
   - 174 "- Starting the agent with the task in its argv → the brief is lost or mangled"
   - 1190 "- Codex hides its own approval prompt while its PermissionRequest hook waits"
   - 1192 "- A screen match by \"the command is somewhere in the dialog\""
   - 1195 "- A screen match that drops spaces to undo a terminal's line wrap"
   - 1196 "- Codex's dialog shows a line break of the command and its own wrap as the same thing"
   - 1197 "- A check of the screen and a key press are two commands in every multiplexer here"
   - 1198 "- A screen parser that finds a dialog by its words"
   - 1199 "- Text the model writes in the same dialog (Codex's `Reason:`)"
   - 1281 "- A worktree read between checking an approval dialog and pressing its key"
   - 1651 "- muster: Orca can accept long startup text into the Codex input box without submitting it"

   Delete no other learning: the others that name typing still explain code that stays (the "sending" state, receipts, control characters, the `<hc from>` wrapper, Stop at a dialog). If a `## ` section then has no bullet left, stop and report (none should: the section `## codex-approve-from-home (2026-12-16)` keeps old lines 1189, 1191, 1193 and 1194).
2. **Correct each citation of a `docs/learnings.md` line number.** The rule for an old number n: n < 174 stays; 175 to 1189 becomes n − 1; 1191 becomes 1189; 1193 and 1194 become n − 3; 1200 to 1280 becomes n − 8; 1282 to 1650 becomes n − 9; 1652 and above becomes n − 10. The known citations and their new numbers:
   - `docs/decisions/2026-12-13-home-engine-actions.md` line 3: 41, 479, 690, 884, 885 → 41, 478, 689, 883, 884
   - `docs/decisions/2026-12-14-acp-relay.md` line 7: "lines 174, 175, 243, 447, 797" → "lines 174, 242, 446, 796 (a fifth, on starting an agent with no task, was removed on 2026-12-21 with the typed route)". Old 175 is new 174.
   - `docs/decisions/2026-12-14-acp-relay.md` line 28: 514 → 513
   - `docs/decisions/2026-12-12-one-run-record-no-cards.md` line 3: 141, 236, 491, 510, 633, 719 → 141, 235, 490, 509, 632, 718
   - `docs/decisions/2026-12-13-home-action-follow-ups.md` line 3: 479, 884 and 959 → 478, 883 and 958
   - `docs/decisions/2026-12-15-forge-keys-web-home.md` line 9: 978 → 977
   - `docs/decisions/2026-12-12-web-home-track-page.md` line 7: 479 → 478
   - `docs/decisions/2026-12-08-check-name-escaped-in-status-line.md` lines 7 and 15: `learnings.md:285` → `learnings.md:284`
   - `docs/decisions/2026-12-13-facts-in-fields.md` line 3: 268, 665, 667, 911, 917, 919 and 944 → 267, 664, 666, 910, 916, 918 and 943
   - `docs/decisions/2026-12-06-web-home.md` line 7: 46, 479 → 46, 478
   - `scripts/install.py` line 738 (a comment): `learnings.md:722` → `learnings.md:721`
   - `engine/tests/contract/inbox/README.md` line 38: "learnings :1336" → "learnings :1327"
   - Unchanged (below 174): `docs/decisions/2026-12-15-web-home-live-and-edit.md` line 49 (121), `home/load.test.js` line 323 (41), `herdr/mods/forge-show/main.js` line 63 (14).

   Then search for citations this list missed: `grep -rnE "learnings[ .md\`]*[: ]+(lines? )?[0-9]{2,4}" . --exclude-dir=.git --exclude-dir=.venv --exclude-dir=node_modules --exclude-dir=worktrees --exclude-dir=plans` and apply the rule to each number that is a line number of `docs/learnings.md` (not a PR number, a date or a line of another file). Check by eye: `git show HEAD:docs/learnings.md | sed -n '479p;884p;978p;1336p'` and `sed -n '478p;883p;977p;1327p' docs/learnings.md` must print the same four lines.
3. **Mark the partly retired decisions.** In each of the 15 files below (all under `docs/decisions/`), insert after the title line (line 1, `# …`) one blank line and then one line of this shape, with the file's own text in place of WHAT, and plain backticks around the path:

   > Superseded in part (2026-12-21): WHAT Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

   - `2026-12-11-type-only-into-a-ready-agent.md`: "item 1, the block list of `type_prompt` and `adhoc.catch_up` for typed text. Item 2 (`claude.asked_by_shell`) stays."
   - `2026-12-04-sendback-delivery-confirmed.md`: "the send-back typed with `hc send`. Why `launcher.prompt_seen` unwraps `<hc from>` and pasted-content wrappers stays."
   - `2026-12-16-codex-approve-from-home.md`: "the key press and the screen read. The contract of `muster approve` stays: the id is a hash of the whole input, a command cut at 300 characters gets no Approve, Allow carries no message."
   - `2026-12-19-orca-startup.md`: "the typed short reference to the startup file and the receipt wait after a typed send. The private startup file stays."
   - `2026-12-19-harness-messaging.md`: "the ranking of typed multiplexer delivery. The agent inbox replaces it."
   - `2026-12-17-terminal-chat.md`: "Reply and Stop by typed text and keys (`hc interrupt`, `herdr agent send-keys`, `orca terminal send --interrupt`). Reading the agent's session file as the chat stays."
   - `2026-12-14-acp-relay.md`: "the Problem's statement that a Reply is typed into the agent's terminal. The relay stays."
   - `2026-12-19-tmux-harness-parity.md`: "the private Unix socket for pi and omp reports. A file inbox replaces it."
   - `2026-12-18-multiplexer-adapters-2.md`: "item 2, the guards of typed prompt and queue delivery."
   - `2026-11-19-herdr-core-host.md`: "Delivery: `start_agent` types a start line and `prompt` is `hc send --wait`. The start is `hc run -- <argv>` now."
   - `2026-11-12-orca-host.md`: "the typed prompt and queue. Orca's typed start line stays."
   - `2026-11-29-agent-kinds.md`: "the verdict typed into the pane and the typed launch line on herdr-core."
   - `2026-12-16-answer-delivery.md`: "the retry until the agent is ready and the typed queue. An answer kept until the same session accepts it stays."
   - `2026-12-11-blocked-coder-gets-a-request.md`: "the answer typed into the agent's pane (`decisions.type_prompt`, now `decisions.give_prompt`, which sends by the inbox)."
   - `2026-12-10-one-stored-run-state.md`: "the effect-table row \"Type into an agent's pane\". An inbox send is the effect now, and an uncertain one stays uncertain."

   If a file's line 1 is not a `# ` title, put the line at the very top, followed by a blank line.
4. **`docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`**, section "## What still types": add one bullet after the bullet "**Orca's start line of a Codex that forge starts.**": "- **The show picker's pick.** `show.mjs pick` sends a person's pick of a `choice` or `confirm` block with `hc send` (`show/show.mjs`, `pick`). It was missed in stage 3c. Issue #839 moves it to the inbox." In the paragraph after the list, change "Every first prompt in the Herdr app and on herdr TUI is the start argument" to "Every first prompt of a forge-side start in the Herdr app and on herdr TUI is the start argument (a session the engine starts takes its first prompt by its inbox for claude, pi and omp)". Before you write the second change, confirm it against the comment at `engine/muster/launcher.py` lines 47 to 50 and against `multiplexers/herdr-app.md` "### Agent"; if either disagrees, leave the sentence and report.
5. **`AGENTS.md`**, the bullet that starts "Records are one set:": append: " A learning that gives a rule only for a removed route may be deleted (`docs/decisions/2026-12-21-scrub-typed-input.md`); a decision retired in part keeps its text and gets one line `> Superseded in part (<date>): …` under its title. Cite a learning by its words or its section heading, not by a line number: a deletion shifts the numbers."

**Verify:** `sh -c '! grep -n "start the agent empty, then prompt" docs/learnings.md && ! grep -n "A screen parser that finds a dialog by its words" docs/learnings.md && [ "$(grep -l "^> Superseded in part (2026-12-21)" docs/decisions/*.md | wc -l)" -eq 15 ] && grep -q "#839" docs/decisions/2026-12-20-agent-inbox-no-typed-input.md && grep -q "lines 41, 478, 689, 883, 884" docs/decisions/2026-12-13-home-engine-actions.md && grep -q "learnings :1327" engine/tests/contract/inbox/README.md && bash hooks/glossary.test.sh && node --test home/*.test.js'`

## Not in this plan

List these in the pull request body under "Left as is, for the human": each has a live caller or guards something that stays, so removing it changes behaviour.

- `PROVEN` and `proven()` in `engine/muster/multiplexers/tmux.py`: all eight pairs are in the set, so the gate never refuses.
- `launcher.HC_SENT`: `prompt_seen` still unwraps it.
- `typed_line()` in `engine/tests/test_herdr_core_start.py`: an oracle against the deleted typed line; `engine/AGENTS.md` names it.
- `engine/tests/test_herdr_live.py` line 263: a live test (`HERDR_LIVE=1`) that still calls `herdr agent prompt`.
- `pipeline.lost` and the `screen` readers of herdr and herdr-core: they read a screen to guess state.
- The branch in `engine/muster/multiplexers/herdr.py` for a tab "from before stage 4b".
- `world.submitted` and `on_submit` in the engine's test fakes: names from the typed submit.
- `relay.py` strips `CLAUDE_CODE_MESSAGING_SOCKET` from the environment; the Claude socket route is gone.
- The show picker: issue #839.
- `engine/docs/plans/` and the mockup folders: an archive and pictures.

The pull request body says "Closes #833".

# A chat in web Home for an agent in a terminal

Slug: `terminal-chat`. Branch: `feat/design-a-way-to-view-chat-and-interact-c`.

## Problem

Web Home shows a chat only for a relay session. For a Full access session in a terminal (the Herdr desktop app, herdr, Orca), Home shows the state and sends a one-line Reply. The person cannot read what the agent said, cannot send more than one line, and cannot stop a turn, unless they open the terminal.

## Chosen approach

**The agent's own session file is the chat.** Claude, Codex, pi and omp each write a JSONL session file. The engine reads it; nothing is copied to the data dir (this follows the cut "a copy of the conversation on disk" in `2026-12-14-acp-relay.md`). The agent stays in its terminal and the terminal stays the one writer.

**Engine: `muster chat watch <run>`.** It finds the run's chat session (`chat.session_of`; first written as "the newest live session record", see Deviations), finds that session's file by the session id (Claude `~/.claude/projects/*/<id>.jsonl`, Codex `~/.codex/sessions/**/rollout-*-<id>.jsonl`, pi `~/.pi/agent/sessions/*/*_<id>.jsonl`, omp `~/.omp/agent/sessions/*/*_<id>.jsonl`), and prints one JSON line for each message and tool call **in the event shape `muster relay watch` prints** (`update` events with `user_message_chunk`, `agent_message_chunk`, `tool_call`, plus `state`). One small function for each file format (pi and omp share one). It starts with the last 200 events, then follows the file (a read each second; no new package). It leaves out sub-agent lines and strips hc's `<hc from="…">` wrapper from a user message. A line it does not know is skipped. No file found: one `notice` event that says so.

**Web Home: the same Chat tab.** A Track page whose run is Full access on a terminal multiplexer gets the Chat tab. `GET /chat/events` runs `muster chat watch` in place of `muster relay watch`; `chat-page.js` draws the pieces unchanged, with the same `esc` and `markdown` rules and the same stream limits. **A request is answered beside the chat, for relay and terminal sessions alike.** The Track page's rail already draws the open request's Answer block at its top (`under` in `trackPage`), and `live.js` already swaps the rail on the Chat tab. So a permission or a question is answered there in one tap, with no trip to Home: the block is `requestBlock`, which already draws a permission (Allow, Deny, a reason), a question with its choices, a typed answer, and a set of questions. The log shows one plain row ("Claude asks to run a command. Answer at the right."). On a narrow screen (under 820 px) the rail is already a strip at the top of the page, above the tabs, and it holds the same block: this is today's layout (`question-phone.png`). One CSS fix: there the block takes the full width under the headline (today it is squeezed beside it). The relay's in-log request card keeps its buttons (omp's permission has no engine request and is answered only there); the first answer wins, as today.

**Sending is `muster reply`, widened.** `one_line` keeps newlines and still removes every other control character, so a message of many lines arrives as one prompt (the multiplexers paste it). All of Reply's guards stay: the pid and start time, the agent exists, and nothing is sent while a request or dialog is open. While the agent works, the message is typed and the agent takes it (as `queue` does today). The row's Reply box and the chat box are the same action.

**Stop is new: `muster interrupt <run>`.** Same guards as Reply, then the multiplexer's new `interrupt`: `hc interrupt` (Herdr app), `herdr agent send-keys <pane> esc`, `orca terminal send --interrupt`. It is refused when the agent is not working, and when a request or dialog is open (Esc there denies the dialog). Home: `POST /chat/stop`, no confirm, no release code. Accepted: it ends one turn, loses no work, and the same person can already type into that agent.

**Shown with its reason, never hidden.** Send and Stop are always drawn. When one cannot run (a dialog is open, the agent is gone, the multiplexer has no proof for it), it is off and one line says why. The states are a table in `home/model.js`, and a test walks every state through the real route in the same pull request.

**Spike, 2026-12-17, Herdr app (hc 0.1.23), live:** Claude 2.1.351, Codex 0.178 and omp 19.7 each took a two-line message as one prompt, took a second message sent mid-turn, and stopped on `hc interrupt` (`outcome: stopped`). pi 1.10 took the two-line message as one prompt; its model login failed in the test folder, so mid-turn send and Stop are not proven for pi. All four session files were read. A send while Codex showed a start dialog returned `started: false` and no message arrived.

**Gate: the plan's first task** proves, live: (1) each kind's session id in the run record is the id in its file name; (2) pi takes a mid-turn send and Stop; (3) many lines, mid-turn send and Stop on herdr and on Orca. A proof that fails turns that control off for that agent or multiplexer, with its reason on the page. It does not stop the build.

**Mockups** are real pages, drawn by `home/page.js` and `home/chat-page.js` from sample events: `docs/decisions/2026-12-17-terminal-chat-mockup/working.html` and `asking.html` (with `.png` pictures, and `working-phone.png` and `question-phone.png` at 390 px; `make.mjs` draws them again). The Chat tab is the first tab, as for a relay session. The terminal chat has no End session and no Restart: the terminal owns the agent.

`GLOSSARY.md`: **Relay** loses "web Home's Chat tab shows them" as its own mark; **Chat tab** is the chat of a Full access session, relay or terminal. This reverses one cut of `2026-12-14-acp-relay.md` ("a chat for sessions started by hand in a terminal") for sessions that have a run.

## Cut and why

- **Reading the terminal screen.** Raw text, and only what is on screen.
- **Moving the session into the relay.** The agent would leave its terminal.
- **A session with no run** (started by hand outside a linked worktree, or with routing off). No record names its session id. Deferred: #731.
- **A popover for the request.** The rail already holds the Answer block; a popover is a second place for the same form.
- **Sub-agent messages, pictures, thinking text, model pickers.** Nothing breaks without them.
- **History before the last 200 events.** It is in the terminal. Ceiling: a very long file is read from its end only.
- **Secret removal on the stream.** Same accepted risk as the relay chat (`docs/learnings.md`, #607).
- **Sandboxed role runs.** Another kind of run; not asked for.

## Open questions

- A session file format is not a public contract. A new agent version can change it; the reader then skips lines and the chat goes thin. One contract test for each format holds a real sample.

## Deviations
- T1 commit a3092e85 — deviation: Orca proved for claude (all pass); herdr not reachable (not-run); pi mid-turn and interrupt not-run (no provider key), pi sample cut from an older session without the ALPHA/BETA order; pi and omp session-id not-run (no records); Claude sample is Code Mode's wrapped tool call; account ids scrubbed from the codex sample after review — not fixed: none
- T2 commit d86b0475 — deviation: Codex tool calls are custom_tool_call (raw string input), handled with function_call; pi tested on what its older sample holds, not the ALPHA/BETA order; review left three p3 edges (non-dict block drops a Claude row, multi-part Codex user text joined without a separator, raw Codex input in a title) — not fixed: none
- T3 commit dc6d0a09 — deviation: q numbered after the 200 cut; the found file path is kept; after review the loop reads the file before the gone check so an ended session's last lines show — not fixed: none
- T4 commit 81c0ad6c — deviation: after review a tab becomes four spaces, a vertical tab or form feed a space, and U+2028/U+2029 a line break in many_lines (they joined words before) — not fixed: none
- T5 commit fc4ef7d3 — deviation: reply_to takes states, and interrupt_to adds quiet (REPLY leaves it out); orca.interrupt added (the gate proves it for claude); herdr and orca raise Blocked for a missing agent; after review the docstring says only herdr-core confirms a stop; the claude sample lost its usage block (it held a retired word) — not fixed: none
- T6 commit 5a652551 — deviation: chat_of helper in status.py; docs/surfaces.md gained a Chat paragraph (it never described reply or approve); files_world writes a session id so the fixture gets the object; after review the agent is read with get — not fixed: none
- T7 commit 29bd62df — deviation: termOf reads run.runState (the model's state is the lane state); server.js imports the model's chatState as termState; after review an ended relay no longer hides the terminal chat (a live relay still wins) — not fixed: none
- T8 commit 4970fa6e — deviation: chat.test.js page stub reads dataset from HTML; the Track test runs idle (with runState working the page drew no request); after review the stream place carries reply so a status piece keeps Send off for reply false (server.js, which the task left alone) — not fixed: none
- T9 commit 033a88c3 — deviation: the interrupt row lists --session; learnings went under the terminal-chat heading (no newer muster: section); after review the relay-only sentences of home/AGENTS.md say so, and load.test.js holds interrupt in the actions list — not fixed: none
- after the merge (#740 to #744, one pull request) — deviation: a chat is of one session, picked by pane and not as "the newest": the pane whose session was seen first (a session record keeps `first`), and in it the oldest session whose process still runs, else the one seen last; a session that ended has no chat, and one that ended while its process runs on (/clear) still keeps its pane; `--session` makes Reply and Stop act on that session by its own state and its own open requests (`track.answer` takes `only`); the chat's state and whether it takes a message are the engine's (`chat.state_of`, the status keys `chat.state` and `chat.reply`), and Home's own table from the run state is deleted, so a nowait ask leaves Send on; the row's Reply box stays the run's (it reaches the session that asks, else the one seen last), so with two agents in one worktree it can reach another agent than the chat's Send; Codex reports no pid, so a child of a Codex agent still takes the chat while it is the session seen last (a dead Codex must never hold the chat of the agent after it, and only a process tells the two apart); each stream connection draws the chat from nothing, because a piece's id counts from its connection's start; one Send for a chat at a time, in the page and in the server; `muster reply` and `muster interrupt` refuse an agent — not fixed: none
- review commit 538de26b, 8aef10d4 — deviation: the Claude reader shows queued_command attachments; tool titles are redacted before the 120-character cut; the stream reads reply fresh per piece; <task-notification> and <skill text are skipped; the textarea restores its normal placeholder from data-ph — not fixed: https://github.com/jasonrr/forge/issues/740 https://github.com/jasonrr/forge/issues/741 https://github.com/jasonrr/forge/issues/742 https://github.com/jasonrr/forge/issues/743 https://github.com/jasonrr/forge/issues/744

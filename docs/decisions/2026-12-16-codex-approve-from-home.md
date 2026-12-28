# Approve a Codex command from Home (#450)

> Superseded in part (2026-12-28): the complete redacted command is shown for Approve; see `docs/decisions/2026-12-28-long-approvals.md`.

> Superseded in part (2026-12-21): the key press and the screen read. The contract of `muster approve` stays: the id is a hash of the whole input, a command cut at 300 characters gets no Approve, Allow carries no message. Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

## Problem

A Codex agent of a Full access run stops at its approval dialog ("Would you like to run the following command?"). Home's row says "The agent asks you to approve: Bash: …" and offers only Open tab: no Answer, no Reply. Seen live on 2026-12-16 (run `t_129eb4a6`, `fix/home-reconnect-retry`).

Both gaps are by design of `docs/decisions/2026-12-09-full-access-engine-record.md`:

- No Answer: `hooks/track.sh` does not hold a Codex `PermissionRequest` (Codex hides its own prompt while a hook waits), so the engine has no request. The session file only says `state: asking`, `ask: {kind: "approval", text, tool, sha}`.
- No Reply: `track.reply_to` (`muster/track.py`) refuses while a dialog is open, because typed text picks an option.

That design deferred this as #450 and ruled "nothing is ever typed into an open dialog" (its line 72). The human now wants to approve from Home, from anywhere.

## Chosen approach

Home shows Answer on such a row. Its block is the Permission block Home already draws for Claude: the command, **Allow**, **Deny**, and the note field "reason, if you deny". A tap presses one key in the Codex terminal through the multiplexer. The hook still only reports, so the terminal's own prompt stays usable. Decided with the human on 2026-12-16:

1. **The guard replaces the old rule for this one case.** Before any key, the engine reads the terminal's screen (`screen` of the multiplexer) and presses only when the screen shows Codex's approval dialog and the same command the session file's ask names. Otherwise it presses nothing and prints "Not sent: look at the agent's terminal". Text is still never sent into an open dialog.
2. **Allow presses `y`. Deny presses `esc`.** No "always allow" (`p`).
3. **A deny reason is sent after the Esc**, as the next message (the path Reply uses), only if the build proves with a live Codex session that Codex takes it as the next prompt. If the proof fails, Deny presses Esc only, the note field is not drawn for a Codex approval, and the human uses Reply.
4. **Only where a single key can be pressed:** the Herdr desktop app (`hc keys <t> <key>`) and herdr (`herdr agent send-keys <pane> <key>`). Each of those two multiplexer modules gets one new method that presses one named key. An Orca or relay session keeps today's row (Open tab only).

Choices made without asking, for the human to approve:

- **No second copy of state.** The engine makes no request record. `muster status --json` gives the run a new key `approve`: null, or `{text, id}` when the run's asking session is Codex, its ask is `kind: approval` and not held, and its address is one of the two multiplexers above. One new command, `muster approve <card> --expect <id> --allow | --deny [--message <text>]`, does the guard and the key press and prints one line for Home, as `muster reply` does. It refuses a calling agent, as `decisions answer` does for a permission (`docs/decisions/2026-12-14-agent-cannot-answer-a-permission-request.md`).
- **A tap names the command it saw** (added by the plan's review, 2026-12-16). `id` is the ask's hash of the tool and its whole input. Home sends it back as `--expect`, and the engine presses nothing when the agent asks for another command by then: a page can be minutes old. A command whose text the engine cut (300 characters) gets `approve: null`: Home could show only its start.
- **Home decides nothing.** `rowAction` in `herdr/mods/forge/model.js` gives `ask: "answer"` when the run has `approve`; a new argv builder sits beside `replyArgv`; the engine action goes in `actions.js`; both Homes draw the existing Permission block from `approve.text`. `row-action.test.js` gets the asking row. The status contract fixtures (`engine/tests/contract/status/`) get the new key.
- **After a press, the engine changes no state.** Codex's own next event ends the ask (the tool's PostToolUse after Allow; the next prompt or Stop after Deny). Home reads the engine again, as after any action.
- **The build walks it live** (the human's rule: a state rule ships with a walk): a real Codex session in an `hc` terminal, Allow, Deny, Deny with a reason, and a stale row (the dialog answered in the terminal first, then a tap: nothing pressed).
- Exact screen words to match and the exact key names are measured in the build against the installed Codex and `hc keys --help` / `herdr agent send-keys --help`, not taken from this file.

Followed: `docs/decisions/2026-12-09-full-access-engine-record.md`, `docs/decisions/2026-12-13-home-engine-actions.md`, `herdr/mods/forge/AGENTS.md`, `engine/AGENTS.md`.

## Cut and why

- Holding the Codex hook: it hides the terminal prompt.
- "Always allow" (`p`): the human chose two buttons.
- Orca and relay: no single-key command (Orca), no terminal (relay). Grey buttons with a reason there: the human chose Open tab only.
- A request record with heartbeats for the Codex ask: a second copy of the session file, and nothing breaks without it.
- Approvals for a Claude subagent's dialog or another pi extension's dialog: a different case (#451 covers pi).

## Open questions

- Does Codex take text sent right after Esc as its next prompt? Yes (proved live on 2026-12-16, codex-cli 0.178.0, and by `engine/tests/test_approve_live.py`): Deny sends the reason.
- If Codex changes its dialog words, the guard refuses every tap. The refusal line tells the human to use the terminal; nothing is logged beyond that.

## Changed after review (#697, #699, #698; 2026-12-16)

- **Deny presses `n`, not `esc`.** The read of the screen and the key are two commands, and neither `hc` nor herdr has a "press only if the screen is still this" call (both API schemas read). When the person answers the dialog in the terminal in that instant, a late `esc` interrupts Codex's turn. A late letter only lands in Codex's message box. Codex 0.178 takes `n` as its "No" (seen live; the live walk holds it). The instant itself stays: only a multiplexer call that checks and presses in one step could remove it. A late letter stays in the message box, so it comes first in the next message that is sent (a deny reason, or the person's next prompt).
- **The dialog must be open and last.** The guard also wants the dialog's footer line as the screen's last line. An answered dialog with newer output below it is not answered again.
- **The command is matched as Codex draws it.** The old guard ignored line ends, and dropped all spaces when the command spanned lines. So a command that differed by one space at a wrap, or by a line break in place of a space, matched. Measured live: Codex wraps at spaces, 4 columns short of the terminal's width; a word longer than a line starts a line of its own and is cut at the width; a line break in the command is a new line that looks like a wrap. The guard now draws the ask's command the same way at the terminal's width (`cols` of `hc get`) and wants the same lines. herdr gives no pane's width (its layout's width was one more than the pane's columns), so there a wrapped command is refused and the person answers in the terminal.
- **Only the dialog's own lines mark it.** Codex draws every line of a command 2 columns in, and only the chosen option's mark stands at column 0. The guard takes the first heading, the first `$ ` line after it and the last `› 1. Yes, proceed (y)` line. A command that holds the dialog's words only makes the block longer, and a longer block matches nothing. The model writes the dialog's reason, so a line of the reason can start with `$ ` and stand as the start. So an asked command with a second line that starts with `$ ` is refused: then a match proves the block starts at the command's own first line. When the person moved the choice off option 1 in the terminal, nothing is pressed. A pane too narrow to draw in (4 columns or fewer) is refused.
- **What the screen cannot settle.** Two commands that Codex draws as the very same lines from the first `$ ` line to the options (a line break exactly where a wrap would fall, or a space exactly at the cut of a long word). A person who looks at the terminal cannot tell them apart either, and it needs the session file to be one ask behind the terminal. Accepted, and written here so that it is not filed again.
- **`--allow --message` is refused** before any key. Home never sends it.

## Deviations
- T1 commit b5d312f3 — deviation: none — not fixed: none
- T2 commit 16cbdca9 — deviation: test_status.py had a second key-order assertion ([-9] release → [-10]) the task did not name; changed the same way — not fixed: none
- T3 commit 54587228 — deviation: none (review p3s left for review-branch: dialog-not-last-on-screen guard, --allow drops --message silently) — not fixed: none
- T4 commit 09f751d9 — deviation: caption table hoisted to module-level CAPTIONS in main.js so approveBlock reuses Permission; load.test.js action lists gained approve — not fixed: none
- T5 commit 6d8ee070 — deviation: home/approve.test.js keeps only muster calls whose first argument is approve (allowed by the task) — not fixed: none
- review commit 7ff72afc — deviation: `shown` marks the dialog by its own lines (first heading, first `$ ` line, last `› 1.` line) and refuses a pane of 4 columns or fewer, after review of PR #705 found that dialog words inside a command split the block and that a narrow width hung the wrap — not fixed: none
- review commit 8bf38c02 — deviation: an asked command with a later line that starts with `$ ` is refused, after the re-review showed that the reason's text could stand as the block's start — not fixed: none
- T6 commit a3691769 — deviation: live walk passes Codex's "Hooks need review" dialog (option 3) for a new worktree path, which the plan did not name; live walk run and passed twice (builder and orchestrator) — not fixed: none

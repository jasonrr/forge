# Agent harnesses, hooks, and inboxes

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## forge-owned-guidance (PR #8, 2026-11-01)

- A worktree fallback written as one shell line ending in `cd "$WT"` → harnesses that run each command in a fresh process (Codex) lose the cd; say "run later commands in $WT" explicitly. Also: the rtk-wrapped `grep` in this shell miscounts patterns containing `$`; run verify greps with /usr/bin/grep.
- `.trim()` on a subprocess path is not `$(...)`: bash strips only trailing newlines, so a TS port must use `.replace(/
+$/, "")`, or parity breaks on paths that end in whitespace.

## forge-show (PR #53, 2026-11-21)

- A hooks-module tool answered from a `tool.call` hook never reaches `tool.check`, so its permission guard is dead code → serve a registered tool from `tool.run`, and prove the guard with a run that must be refused (`claude --plugin-dir . --debug-file <f> -p …`, then grep the log for `tool.check`).

## omp-show (PR #58, 2026-11-28)

- A plan fact recorded as "both hosts: `before_agent_start` returns `{systemPrompt}`" without the type → omp passes `string[]` blocks, a template literal joined them with commas on every turn, and string-only test fakes passed; when a handler runs in two hosts, probe the event's shape in each host and give the test one fake per shape.
- `pi -p` and `omp -p` can hang on an open stdin, and `pi -p` does not exit after a blocked tool call → run headless probes with `</dev/null` and a time limit.

## omp-extension-files (2026-11-28)

- `package.json` `pi.extensions` naming a directory → omp expands an installed plugin's directory with `.mjs` and `.cjs` too (configured directories take only `.ts`/`.js`), so a `*.test.mjs` beside the extensions loads as one and warns at every start. List each extension file; a test pins the list. Check a loader rule against the code path for that install type, not a neighbouring one.

## muster: muster (PR #1, 2026-10-07)

- `hermes plugins validate` uses a RecordingContext whose get_config returns the default, so it never sees Hermes rejecting a plugin setting key whose first segment is reserved (`model`, `plugins`, `security`, `settings`; hermes_cli/plugins_state.py) → every command crashed under real Hermes; only a temp-HERMES_HOME run of the real CLI caught it (setting renamed `agent_model`).
- Hand-mirroring a host path resolver (board db) missed profiles, the `HERMES_KANBAN_DB` pin and slug normalisation → when code runs inside the host process, import the host's resolver instead of copying it.

## muster: 2026-10-07 carried from rc-intake docs/learnings.md

- A hermes call without `HERMES_HOME` set → it reads another home's board; set it before any `hermes` call. Do not pin `HERMES_KANBAN_HOME` to it: hermes shares one board root across profiles (`kanban_home()`), so pinning forks the board away from the gateway; ask `hermes_cli.kanban_db.kanban_db_path` for the db path.
- A hook that can fail the agent → the agent stalls on a hook error; every fallible step goes inside the retry/log net, exit 0 (only `done` with no context exits 1).
- A Notification hook matcher that includes `idle_prompt` → a wait card for every idle ping; exclude it.
- A hook that opens a wait card without reading the ledger first → a wait card on a finished or blocked ledger; read the ledger first.
- Judging a prompt delivered by the call returning → a brief that never arrived looks sent; save "sending" before the prompt call and judge delivery by herdr state + `completion_seq` + the UserPromptSubmit hook's sha256.

## muster: proposal snapshots (issue #14, 2026-10-08)

- A command the agent runs from its own shell, routed through the hook entry point (`hook propose`) → it reads stdin like a hook and hangs on the pane's tty until the 30 s timeout; exempt agent-run events (`done`, `propose`) from the stdin read in both `events.hook` and `adhoc.hook`.
- A PreToolUse gate keyed on the tool payload alone (`tool_name` + `tool_input`) → PostToolUse carries the same payload, so the answered question's close was denied and its wait card stayed open; gate on the hook event (`notification` = PreToolUse here), not on the payload.

## muster: actionable decisions (issue #17, 2026-10-08)

- Answering a Claude dialog by keystrokes (Escape + prompt) → fragile and interrupts work; a `PermissionRequest` hook runs in parallel with the pane's dialog and its `updatedInput.answers` answers an AskUserQuestion natively (verified live, also under `--permission-mode auto`), so answer through the hook and let whichever side answers first win.
- A `PermissionRequest` hook that exits 2 (argparse on an unknown subcommand, an older plugin) → Claude reads it as a deny; register it as `<cmd> permission || exit 0` so any failure leaves the dialog to the pane.
- PostToolUse's `tool_input` for an AskUserQuestion gains `answers` and other fields → a fingerprint of the whole input never matches the PermissionRequest's; fingerprint `questions` only.
- A subagent's permission prompt (payload carries `agent_id`, `agent_type`) → Claude shows its dialog only after the PermissionRequest hook returns (2.1.295), so herdr never shows the pane blocked and a bridge that waits for `blocked` drops it; skip that check for subagents, and hold one only while the gateway is up.
- Trusting that SIGTERM for a pane-answered AskUserQuestion too → none came (2.1.302): the bridge's hook heartbeated for 5 h, the request stayed `open`, and every topic reopen asked it again (#42). The host's own evidence is the AskUserQuestion's PostToolUse/PostToolUseFailure, or the next UserPromptSubmit; `bridge.settle` ends the request from those.
- An "Allow session" button sent back as `updatedPermissions` (a session `addRules` for the exact Bash command) → Claude asked again for the identical command, with or without an ask rule. Claude's own "Yes, and always allow access to <dir>" did not stop the next `touch` there either (2.1.295). So the card offers only Allow once and Deny; never offer a scope Claude does not honour.

## muster: labelled buttons (issue #22, 2026-10-09)

- Hashing the UserPromptSubmit `prompt` as delivery evidence → Claude Code hands a long paste to the hook wrapped as `\n\n<pasted_content id="…">\n…\n</pasted_content id="…">\n`, so a delivered send-back never matched and muster offered retries while Claude worked on it; record the hash of the text inside that exact wrapper too, and test with a fake that wraps as Claude does.

## muster: duplicate error reports (issue #34, 2026-10-16)

- A herdr prompt to an idle agent with a muster wait card open → the prompt hook takes it as the human's answer and closes the wait; deliver only when no `muster-wait` marker and no queued event exist in that run.

## muster: channels design (issue #40, 2026-10-17)

- The Hermes docs say plugin platform factories run before core handlers, and the 2026-10-08 decision planned a Slack guard on that → in the Slack adapter source, core `hermes_clarify_*`/`hermes_approve_*` listeners are registered first and Bolt runs only the first match, so a plugin cannot narrow who answers Hermes's own Slack prompts; muster's Slack prompts use muster-owned action ids, and claims about precedence are checked in the adapter source, not the docs.

## muster: human-directed-agent-messages (2026-10-20)

- A blanket "never prompt any agent" in a skill, written to keep review feedback behind the human's tap → the coordinator read it as "no mid-run delivery exists" and refused a message the human asked for; scope a prohibition to the thing it guards (its own feedback, approvals) and name the allowed path.
- zsh's `echo` turns a JSON `\n` escape back into a newline → check single-line encoded text with `printf '%s'`, not `echo`.

## muster: configurable-operating-profile (2026-10-22)

- Treating "which profile muster runs under" as a value muster could route to → Hermes loads each plugin, its `config.yaml` settings and its `plugin_data_dir` per profile home (`hermes_cli/plugins.py` `_plugin_managers_by_home`), so the only safe setting confirms the loading profile; naming another would split config from state. The plugin settings form also has only static `choices`, so a profile picker is a text field. Name the profile from the home (`get_active_profile_name`), as the gateway names itself to its notifier, not `current_profile_name`, which an env pin can override.
- `core.hermes_home()` now returns the served profile's home under a multiplexed gateway → anything read from it (the Telegram DM fallback's `TELEGRAM_HOME_CHANNEL` in `.env`) is that profile's, not the host's; a test that overrides the home must give that home its own `.env` or a set `notify_chat_id`.

## muster: clarify-attempt-text-response (2026-11-19)

- A Hermes name with no leading underscore (`resolve_text_response_for_session`) was still deleted without notice, because it was never on Hermes's published plugin list (`website/docs/developer-guide/plugins/public-api.md`) → check a name against that list, not its underscore, before relying on it; the other clarify calls muster makes (`register`, `wait_for_response`, `get_pending_for_session`, `clear_session`, `attempt_text_response`) are unlisted too.

## muster: role-contracts (2026-11-28)

- In `dontAsk`, Claude Code refuses Bash commands its safety check flags (long compound commands, ones setting `PYTHONPATH`), even inside an allowed sandbox path, and `claude -p` probes with short commands all pass → a role whose only write path is the shell can fail on how the model phrases one command; test roles with a real interactive pane, not only `-p`.

## muster: agent-kinds (PR #112, 2026-11-29)

- A harness's first start in a new worktree can show a dialog the host reports as "no agent" (Codex: "Trust this folder?") → the launch times out as "not ready"; start it with the folder already trusted, and test a first launch live, not only in a folder the harness has seen.
- An agent with its own question UI (Codex) will use it unless the brief forbids it → the host keeps saying "working" and no card opens; the brief must name the one way to ask.
- A harness that binds extensions again in each sub-agent (omp) sends the sub-agent's events as the run's → check `ctx.agent.kind` before trusting an extension event.

## short-turn-marker (2026-11-30)

- A role's hooks write markers only into an `activity` folder that `progress.launched` makes after `send_prompt` → a turn that ends within seconds of its brief lost its `prompt`/`stop` markers and `pipeline.turn_ended` fell back to the ten-minute IDLE_AFTER; make the folder before the brief is sent.

## stopped-revisions-and-levels (PR #220, 2026-12-02)

- `.claude/dev-loop.md` can be tracked, so a rule read from the worktree's copy is a rule the branch under review wrote → read a permission from main (`hooks/level.sh`).

## one-dev-loop-reader (PR #251, 2026-12-03)

- Claude Code replaces `$1` in skill text with a skill argument, so plan's shell function ran `dir=--decide` → put no positional parameter in a skill's shell block.
- macOS `tr` in a UTF-8 locale stops at a byte that is not UTF-8 and the rest of the file is lost → run `LC_ALL=C tr` on text a person wrote.

## full-access-engine-record (PR #454, 2026-12-09)

- An extension hands a detached child its payload through a stdin pipe → omp exits right after its last event, before the pipe is written, and the child reads nothing; pass the payload as an argument, and prove a hook with a real `-p` run, not only unit tests.
- A hook script stamps the event time itself in a background child → two events sent close together can be stamped out of order; stamp the time where the event happens and keep a given one.

## full-access-engine-record-2 (PR #461, 2026-12-09)

- A held Claude `PermissionRequest` hook whose stderr is still an open pipe → Claude 2.1.340 ignores the decision it prints (the dialog stays); `hooks/track.sh` starts with `exec 2>/dev/null`.
- Claude 2.1.340 sends no SIGTERM to a held hook when the dialog is answered in the terminal (an earlier note says 2.1.295 did) → a request must also end from the agent's own events: a PostToolUse of the same tool and input, or a Stop, of that session (`bridge.settle`).
- `muster track` makes no run in a repository with no `origin` remote, and `hooks/track.sh` then leaves a 10 minute `forge-no-track-*` marker in `$TMPDIR` → a scratch repo for a live proof needs an `origin` URL, and a retry needs the marker deleted.
- Text typed into a terminal from Home → strip control characters, not only newlines: ESC can end a bracketed paste and Ctrl-C interrupts the agent.

## full-access-answer-reply-stale (2026-12-09)

- An approval denied in Claude's terminal fires no hook at all (no PostToolUse, PostToolUseFailure or PermissionDenied; hooks reference), and the running call is not in the transcript yet → the only evidence is a later tool that started after the dialog opened: event time less `duration_ms` (which leaves out the dialog) after the request's `created_at` (`bridge.started_at`).
- Claude runs a hook command through bash, which execs it → in `hooks/track.sh`, `$PPID` is the claude process (seen live, 2.1.340); pi's `send` goes through `bash -c`, so `pi/extensions/track.ts` sends its own `process.pid`.
- `hooks/hooks.json` is shared with Codex, and Codex 0.175 knows no `PostToolUseFailure` (not in its binary) → check a Claude-only event against Codex before adding it to that file (PR #466 dropped it).

## parallel-approvals (2026-12-10)

- A denied Claude approval (Esc or "No") interrupts the whole turn: no hook fires, its parallel calls are dropped, no later tool starts and no Stop comes (seen live, 2.1.341) → a tool that ends or starts while a request is open is always a parallel one, never evidence of a denial; end a request only on the PostToolUse of its own tool and input, and on the next UserPromptSubmit (#457, #467). This corrects the "later tool" bullet above.
- Another PreToolUse hook that rewrites a command (rtk turned `ls` into `rtk ls`) → PreToolUse carries the input before the rewrite, while PermissionRequest and PostToolUse carry it after (seen live, 2.1.341); so tie a PostToolUse to its PermissionRequest by tool and input, and never a PreToolUse's `tool_use_id` by input.
- Home's Deny goes back as a hook decision, and Claude then goes on with the turn (unlike a denial in the terminal) → a held ask must end when its request ends, not only on its own tool's event (review of PR #475).
- A Claude-only hook event → put it in `hooks/claude-hooks.json`, which `.claude-plugin/plugin.json`'s `hooks` field names; Claude loads it beside `hooks/hooks.json` (seen live, 2.1.341), and Codex's manifest names no hooks file, so Codex never reads it.
- A request that goes stale is not a closed dialog ("Expired in the chat", a muster error) → only a delivered answer or the pane's own evidence means the dialog is gone (#476).
- The three sources of "the dialog ended" for a Full access approval (seen live, 2.1.341, through hooks/track.sh): SIGTERM to the held hook within 0.1 s (a denial in the terminal, Esc or No: exact), the held hook's own exit (an answer from Home: exact), and the dialog's own PostToolUse (an allow in the terminal: the one inferred case, which keeps the row until the tool ends). An allow sends the hook nothing; when Claude dies, track.sh's parent watch ends muster within 2 s. Do not change these rules again unless a fault is seen twice in real use (comment above `bridge.settle`).
- A SIGTERM to the held hook from track.sh's parent watch (Claude crashed) looks like a denial → check the agent's pid before marking the session stopped, or gone() never finds the dead agent; and never stamp a newer `at` on a session from a side path, or `hooked` drops the agent's next real event (review of PR #475).
- Claude Code's PermissionRequest hook payload has no `tool_use_id` (PreToolUse and PostToolUse have one; seen live, 2.1.346) → an allow in the terminal can only be inferred from a PostToolUse, so the limits below stay until the host gives that field. Live proof for #506 on 2026-12-11 (2.1.346, scratch linked worktree, forge's real `hooks/track.sh`, own `MUSTER_HOME`): the wrong reading is "asking" for some seconds, until the turn ends (Stop or the next prompt); Reply is still refused while a request is open (`track.reply_to`). Fixed only when the host gives an exact signal; the rule above `bridge.settle` stays.

  | was | produced live | what was seen | how long the wrong reading lasts |
  |---|---|---|---|
  | #476 | 0 of 2: could not be made | standalone muster has no chat timeout, and the 24 h deadline counts in the held hook's own clock (no saved time to set back) | — |
  | #477 | 2 of 2 (4 of 4) | an allow 0.07 s after the request: the #464 guard (`AFTER`) skips its PostToolUse, the request ends at Stop ("Ended: the builder moved on"); an allow after 2.5 s ends "Answered in the pane" | the rest of the turn (7 s) |
  | #478 | 2 of 2 | the plan dialog is the only one with an edit (`ctrl+g`; `tab` on Bash or Write only adds a note): an edited plan's PostToolUse has the edited plan. An unedited plan approval was the same 3 of 3: its PostToolUse input was `{}` | the rest of the turn |
  | #479 parallel | 0 of 2: could not be made | Claude ran the parallel reads before it showed the dialog, so none ended between the ask and its request | — |
  | #479 subagent | 2 of 2 | a subagent's dialog denied with No (its hook already returned: no SIGTERM, no event) | until the next prompt (about 6 s) |
  | #487 | 2 of 2, with the saved times set back 2 days | an Esc read "idle for 2 days" | until the next event; fixed: `track.closed` saves its own time as `closed`, and `track.answer` counts the age from it |

## approval-dialog-limits (PR #523, 2026-12-11)

- A second time saved beside an old one on the same record (`closed` beside `at` in a session file) → every reader of the old time still reads the old one: the age was fixed first, and the review found `newest` and then `status`'s `updated_at` still on `at`; add one helper (`track.seen`) and grep every reader of the old field in the same change.

## codex-hooks-modules (PR #608, 2026-12-14)

- a key that only Claude Code reads (`modules`) was put in `hooks/hooks.json`, the file Codex reads too → Codex refused the whole file (it knows only `description` and `hooks`), so no forge hook ran in Codex from 2026-11-21, and nothing failed: `codex exec` printed one warning line and the ACP adapter showed nothing. A file two harnesses parse holds only what both know, and a change to it is checked in each harness, not only in the one it was made for. `hooks/list` of `codex app-server` lists what Codex loaded, with no model call.
- the first text of this bullet said the warning showed "only" in `hooks/list`, from the one probe that had been run → two reviewers ran `codex exec` and saw it there too; a sentence with "only" or "never" in a record needs the probe that looked elsewhere.

## track-moved-session (PR #668, 2026-12-16)

- A pi, omp or Codex session moves into a worktree with `cd`, and its events go on naming its first folder (only Claude's `EnterWorktree` changes the `cwd` an event carries) → `hooks/track.sh` saw the main checkout and made no run, so Home drew the working agent with no engine status and the age of the branch's last commit; a rule that keys on a session's folder must also read the `forge.track` label.

## merge-button-only-when-mergeable (PR #677, 2026-12-16)

- muster: a new branch in `inbox.answer` that sends a note to the agent was placed before the open and stale checks → a note on an answered request reached the agent's terminal. A branch that acts goes after the guards that every answer passes.
## codex-approve-from-home (2026-12-16)

- An action that answers "what the agent asks now" from a page that can be minutes old approves a command the person never saw → the tap carries the id of what was drawn (`--expect`), and the engine compares it before it acts. The same holds for a text the engine cut: what cannot be shown whole is not offered.
- Codex shows a "Hooks need review" dialog the first time it runs in a new worktree path → a live walk that starts Codex in a fresh scratch repo must pass that dialog first (option 3, continue without trusting), or it waits on the wrong dialog.

## pi-ask-user-to-forge-ask (PR #692, 2026-12-16)

- A pi agent with a second question tool installed (`ask_user` of pi-ask-user) picked it over `forge_ask`, whatever the routing block says → its dialog is `ctx.ui.custom`, with no title and no handle, so Home showed "a question" and only Open tab; refuse the call in `tool_call` with a reason that names `forge_ask`, since words in a prompt do not hold.
- Sending an agent from one tool to another by a refused call → check the other tool is active (`pi.getActiveTools`), and say in the reason what the other tool cannot take (object options, a free-text answer), or the agent is left with no way to ask.

## merge-release-consistency (PR #706, 2026-12-16)

- Review sessions can stop at Codex's hook trust prompt before running any probe → disabling hooks for the read-only review session lets it run without changing hook trust.

## codex-ask-title (2026-12-16)

- muster: Codex's `request_user_input_async` names a question's text `title`, and `request_user_input` names it `question` → `track.ask_of` read only `question`, so Home showed "The agent asks you a question" with no text; read a real rollout (`~/.codex/sessions`) for a tool's argument names, never the other tool's.

## answer-delivery (PR #716, 2026-12-16)

- Session identity on a terminal record cannot detect a conversation reset inside the same process. Trace prompt and reset evidence through each native hook and the Sandboxed event drain before setting the files in scope.
- A filed prompt serves both dialog settlement and receipt capture. Validate and attach its session before either consumer so the dialog and the receipt have the same owner.

## pi-subagent-status (PR #722, 2026-12-16)

- Pi's brand-new startup already contains model_change and thinking_level_change entries → getEntryCount is not evidence of recovered conversation history; probe the native startup before using it to select a conservative restored-session status.
- Pi subagent result delivery and native process-terminal proof are separate observations → a completion notification must not erase a pending or unknown exit observation; retain the veto until matching observed proof arrives, even when the native fleet count is zero.

## terminal-chat (PR #739, 2026-12-17)

- A real Claude session line copied as a contract sample carried `service_tier` in its `usage` block, and `hooks/glossary.test.sh` matched the retired word `tier` there → drop `usage` and other fields the reader never reads when cutting an agent's session file into a sample.
- muster: the Codex scratch run showed `Hook failed: plugin contents changed` on every turn → hooks of a plugin are not trusted in a scratch folder; do not read that line as a failure of the chat or Stop proof.
- muster: pi's mid-turn send and interrupt, and `session` for kinds pi and omp, stayed `not-run` in `gate.json` (no session record of kind pi or omp exists unless the track hook wrote one in a linked worktree with routing on) → a live proof for those kinds needs a record made by a real tracked run first.
- muster: `hc interrupt` at an open permission dialog (Claude, Herdr app) printed `{"key":"esc","outcome":"stopped"}`, closed the dialog and denied the command → Stop at a dialog is a denial, so the engine refuses it while a dialog is open and Home answers the request instead.
- muster: a message queued with `hc send` while Claude counted, then `hc interrupt` → the queued text was neither dropped nor left in the input box; it was sent as its own user message after `[Request interrupted by user]` and answered → Stop does not clear the queue, so say so where Stop is drawn.
- A message sent to Claude mid-turn is written as an `attachment` row (type `queued_command`), not a user row, and the Task 1 samples sent every message between turns → a reader's samples need a message sent mid-turn, since that is how Home's messages usually arrive.
- A tool title was cut to its display length before `redact` ran, so a cut could split a secret past the finder's pattern → redact the whole text first, then cut.

## terminal-chat-follow-ups (PR #755, 2026-12-17)

- "The newest session" was worked out again in each place that needed the chat's session (the watch, status, Reply, Stop) → a child agent's first event moved all four to another session and the chat said the agent ended. Pick the session in one function and pass its id to the verbs, which then judge that session by its own state.
- The first fix picked "the live session seen first" → review showed a dead Codex (no pid, no SessionEnd) then held the chat of the next agent in its pane, and Send typed into that agent. "Newest" and "first" both fail; in one pane only a running process tells a child from the next agent. Ask what proves the fact before a rule is built on it.
- The second fix kept an ended session as a pane's last resort (to show a resumed session before its first prompt) → an ended Codex session kept Send on, and the text went to the next agent in the pane. A session that said it ended gets nothing typed into it; a resumed one shows again at its first event.
- `--session` was compared only after a target was found, and the watch took no session at all → a page drawn for one session could type into, stop or follow the next. A verb that acts for a page takes the id the page showed and checks it first, before any other rule.
- A new verb that types into another agent's terminal (`reply`, `interrupt`) was added without the `core.agent_calling()` check its relay twin has → when a verb gets a second transport, copy its caller check with it.

## home-small (PR #765, 2026-12-17)

- A nowait ask has no tool fingerprint → the old tool-completion branch cleared it during unrelated work; retain it until actual input and clear retained state when terminal/process identity changes.
- omp 19.7.1 still contains a legacy pi XML parser but emits a different user skill template → verify the invocation producer at the installed pinned revision, not a matching parser found in its binary.

## muster: relay-chat-wrong-agent (PR #762, 2026-12-17)

- A terminal chat takes its session identity from the engine cache, while a relay chat takes its identity from the multiplexer listing → refreshing only multiplexer data leaves an idle terminal stream attached to its old session; share the page engine read with chat streams.
- A hook that lacks native proof is not proof that a binding became optional → retain the recorded ownership requirement, and use the existing relay epoch in ephemeral message and permission ids so old taps cannot target a restarted lifetime.
- A Return command that uses ROOT from an earlier tool call can leave ownership unchanged → resolve main from Git in the same command and stop before binding when Git fails.

## background-agent-progress (PR #776, 2026-12-18)

- A design named a file for a working child from samples of finished children (pi's `_meta.json`) → that file is written only when the child ends; prove a "while it works" fact with a child that sleeps, before the design names the file.
- A forked Codex child's rollout file starts with a copy of its parent's lines (a second `session_meta`, then the parent's calls up to `spawn_agent`) → a reader of child files shows the parent's old calls under the child's name; drop a child call whose id the main file already gave.
- `json.loads` on a line of 200 000 `[` raises `RecursionError`, which is not a `ValueError` → a reader of agent-written lines that catches only `ValueError` stops; catch both.
- A reader of agent-written folders checked only that a file resolves inside the agent's sessions folder → a symlink to another session's file in the same folder passed, and its lines would show in this chat; compare the resolved path with the path itself (`resolve() == real / relative_to(root)`), so no link is followed at all.
- A child's id came from a file or folder name and went into an event id with no redaction → a name an agent chose is agent text; redact every string that leaves, ids too.
## adapter-launch-conformance (PR #799, 2026-12-18)

- Reviewer startup hit Codex's changed-hook trust prompt before reading its brief → restart only the affected read-only reviewer with the session-local hooks feature disabled; leave trust settings untouched.

## harness-messaging (PR #808, 2026-12-19)

- muster: A Codex queue can return success and the original shared-server thread can record a receipt while its assistant acknowledgement is missing → require independently matching receipt, acknowledgement and native completed turn for delivery credit.
- muster: Replacing a Codex TUI in a pane leaves its shared-server thread addressable in the observed control → check the desired conversation lifecycle before treating a stale terminal address as refused.
- muster: A probe counted serialized transcript substrings instead of actual response items → require exact role-specific event content and native turn order; an acknowledgement in the sent report cannot be credited as independent proof.
- muster: A real queue send left a visible Codex permission dialog unchanged and produced a receipt after the operator resolved it → preserve the ordinary operator interaction, and keep receipt and completion evidence separate from tool acceptance.
- muster: A scratch socket path derived from pytest's temporary folder exceeded macOS Unix socket length → use a private short temporary directory and register cleanup before spawning the server.

- muster: The native omp mesh routes by PID within a daemon-wide room regardless of project → prove a private daemon endpoint and original process/session binding before discovery or send.
- muster: Exact hook receipts may coexist with a missing distinct response → retain input acceptance, session-matching Stop and response as separate evidence, and stop the measured control after its two failures.
- muster: An external controller can reattach to a private Codex thread or interrupt an active interactive TUI on the same server → retain the exact thread and process identity, and do not transfer that result to an embedded daemonless process or Home ownership.

- muster: A group leader can exit while a descendant ignores SIGTERM → verify termination of the owned private process group and private socket server before deleting scratch credentials.
- muster: An evidence coverage check that matches only a kind or outcome can accept a controller result in place of a native peer operation → bind direction, execution mode, native transport and successful acceptance evidence, with mutation checks.
- muster: Native RPC JSON decoding and assertion rewriting can expose raw provider diagnostics on mismatch → fail with a sanitized message without raw exception or comparison values.


## codex-dispatcher-pairs (PR #817, 2026-12-20)

- One pass rule for four harnesses failed Claude for doing its native thing → write down how each harness delivers before the pass rule, and let the owner choose an exception for one harness.
- A stand-in operator may only decline a Claude dialog → Claude then often explains the declined command beside its ACK, so an exact ACK after a decline is a weak test of delivery.

## muster: agent-inbox (2026-12-20)

- omp's `sendUserMessage` promise resolves only when the turn ends → the reader never awaits it; it answers `ok` once the call was made without throwing.
- A Unix socket fails inside a role's wall (`EPERM`), and a file inbox works → a role reads `IN` (read-only, outside the writes) and writes `OUT` in its cache; no socket, no wall exception.
- A poll loop that rereads `IN` answers the same command twice after a reload or a slow pass → an in-memory taken set (names added before the first `await`), a skip when `OUT/<id>.json` already exists, and a 30 s stale rule that never answers an old command.
- A reader that keeps its `MUSTER_INBOX` and `MUSTER_OUTBOX` in the environment lets a child pi open a second reader on the same folders → the reader deletes both from `process.env` after it opens.
- `ready.json` has `"started": null` inside a role, because the wall refuses `ps` → the sender checks only that the pid is alive there; a plain session also checks the start text.
- `/tmp` is a link to `/private/tmp` on a Mac and the extension reports the real path → compare paths after `realpath`, and keep no `/private/` path in a gate row.
- A human start whose text is `/skill:<name>` is not expanded by pi or omp → the model sees the raw text and reads the skill itself; a name the harness lacks gets no skill.
- The wall attacks (create in `IN`, rename `IN`, swap the run's `inbox-N`, write outside the writes) all failed after every operation in four live sessions → keep them in the live test, run after each operation, not once at the start.
- A plan named `ps` for a process inside the role wall, and the wall refuses it → run each command of a contract inside the real wall before the plan is fixed, not only the transport.
- One shared contract test took the module as a parameter and still built every reader from the first module, so the second copy was never tested → break the second copy on purpose once, and see its test fail.
- Each side had a stand-in for the other, and the real sender refused the real reader's address (`/tmp` is a link) → one test must join the real sender and the real reader.
- The plan listed the engine's callers and missed two that also typed: a send-back to a Full access run and the coordinate skill's own commands → for "no typed input", search the skills and the docs too, not only the code.
- A role writes the cache of its whole run, so an early session can leave files where a later one looks → clear a new session's folder before its first start.

## agent-inbox-claude (PR #826, 2026-12-20)

- A plan that adds a second Claude Code hooks module to a plugin → Claude Code 2.1.353 refuses it (one module per plugin, one unmatched hook per event); plan one entry module (`hooks/forge.js`) that imports the parts and registers each shared event once.
- A plan that moves a kind from typed delivery to the inbox → every fake world that starts that kind by default (fake_herdr, fake_orca, fake_herdr_core, test_runs.machine) breaks (1,650 tests for claude); plan the fake-world inbox stand-in as its own task before the flip.
- `$.prompt.submit` refuses a text that begins with `/` ("would run a command as the user") → a person's `/name` from Home goes through `$.command.run`, and only while the agent is idle.
- A `$.prompt.submit` with `wait: false` resolves only when the turn ends → never await a submit in a poll pass; answer after a short race and let the call run on.
- A mod's `session.start` does not fire again after `/clear`, and the session id changes → read `$.session.id()` at each use (the live run saw `ready.json` take the new id).
- The classic `UserPromptSubmit` hook gets the bare text of a framed `$.prompt.submit` (not "The <plugin> plugin sent a message: ...") → a check of the prompt hook compares the bare text.
- Claude's trust dialog for a scratch git folder under `/tmp` ("Trust this folder?" or "Trust this repository?") has "No, exit" as its first choice → a live test that may trust its own folder moves the selection down before Enter; Enter alone ends the session.
- A role started with `--setting-sources ""` loads no project skill, so a person's `/skill` there fails → a live proof of a command in a role brings its skill in a plugin folder of the test's own.
- haiku ran "sleep 20" in the background unless told otherwise, and the finished background command started a turn of its own later → a live test that needs a busy turn says "in the foreground", or a later case meets a turn it did not start.
- A link planted at `ready.json.tmp` in a fresh Claude role's outbox kept the unwalled reader from opening → a new role session's outbox is emptied before its settings are written, for every kind whose reader writes there.
- A system prompt section that a hooks module adds after the session's first prompt did not reach the model (it quoted the section only when the reader opened before the first prompt) → decide a section before the first prompt, or expect it only after `/clear` or a compaction.
- Claude draws a message that waits behind an open permission dialog above that dialog, and the running tool's clock counts → a whole-pane equality check during a Claude dialog fails by the inbox too; compare from the dialog's top rule down, or choose another rule.
- An inbox reader that answers only after a turn starts keeps its taken set in memory → a plugin reload in that window delivers the prompt again; mark a command taken in OUT before delivering it.

## codex-server-client (PR #829, 2026-12-20)

- muster: under `--remote` the app-server runs the hooks, not the TUI (every hook command's parent pid was the server's) → a check of a hook's parent process expects the server's pid.
- muster: "Hooks need review" opened at the start of every role session with `--remote`, and not in a Full access one, so the hooks of a role with a server were never seen to run → stage 3b must settle this dialog before a role depends on its hooks.
- muster: `kill -9` of a Codex app-server left the listen link and the real socket file too (not a dangling link, as the plan said) → a path that exists is no live server; connect and check the pid and start time. The client then answers "no live agent at this inbox".
- muster: the TUI reconnected by itself to a new server at the same path and loaded its old thread there, about 1 s later → the thread id outlives the server; a check right after a server start sees "not loaded", so wait for the TUI before the first message, and record the new pid and start.
- muster: Codex 0.179.0 loads two threads after the first prompt of one TUI → `thread/loaded/list` does not say which one the person sees; take the thread id from the session's own hooks or rollout.
- muster: a second client that asks for the pending approvals (`thread/resume`) and leaves without an answer did not end the approval or its dialog → reading a pending approval by `thread/resume` is safe. A first command approval carries no `approvalId` key at all, so its id is `itemId`.
- muster: `thread/queue/add` works in 0.179.0 though the schema file does not list it; a text queued so, before an interrupt, waited until a later turn had ended → a live test with a queued text drains the queue before it counts replies.
- muster: the client needs the new package `websockets` → an installed muster gets it by `forge update` or `uv tool install --editable engine --reinstall`; do that before stage 3b imports the client, or every command that imports it fails.
- `websockets` 17.4 matched the plan's reading of its source in every name and argument → reading the installed package's source at plan time saved a fix round.
- A live check that a model "never answers PERSON" failed because the person's own message may get that answer → tie each reply to the message before it, then judge only the replies to the messages under test.
- A wall probe that counts any failure as "held" also passes when `curl` or `python3` is missing → require the wall's own error text, and run a control that gets through.
- A text with a lone surrogate passed the length check and then raised from `encode()` in some operations and not in others → check that a text is whole characters once, where every operation reads it, before any connection.
## codex-by-server (PR #832, 2026-12-21)

- muster: the plan took the command of Codex's PermissionRequest hook and the command of its server for one string, and every unit test used one string for both. Live, the server holds the whole shell line (`/bin/zsh -lc '…'`) and the hook only the script, so each Approve would have been refused → when two sources name one thing, read both live once before a check compares them, and give the test's stand-in each source's own shape.
- muster: a server killed with SIGKILL stayed in `ps` as `<defunct>` with its start time, because the Codex screen does not reap it → "same pid and same start time" does not prove that a child of a live process still runs; look at its command line too.
- muster: the plan's live case used `approval_policy="untrusted"`, which Codex 0.179.0 refuses at start → run each config value a plan names once against the installed version.
- muster: the plan gave `hooks/track.sh` as the hook command of an engine launch, but the engine passes its own event names (`prompt`), and its panes set `MUSTER_PANE`, at which the script leaves → when a rig joins two hook systems, check the event names and the variables each one stops at.
- muster: macOS's TMPDIR is too long for a Codex socket (104 bytes), so tests that made their socket folder there failed → a test makes its socket folder directly in `/tmp`, as `relay.sockets()` does.
- muster: a second start of one launch uses the same socket path, and the first server removes the link at that path as it ends, which could be the new server's → end the old server, wait until it is gone, and forget its pid before the new one starts.
- muster: a person who resumes a session by hand has no server, but the session file still named the old one → an event that names no server drops the saved address, so the message goes by `codex queue`.
- muster: a sibling launch that is still starting has a prompt receipt before its record names its session, so its thread looked like a newer thread of this launch → compare a receipt's text with the briefs of the other launches too, not only their sessions.
- muster: when the brief became the start argument, 11 older tests waited for a receipt that their fake world gave only for a sent prompt → a fake world gives every evidence the real start gives, in the same change that moves the evidence.
- muster: "the start failed" was read as "the brief reached nobody", but a program can take its brief and then exit → before a start is forgotten so it can run again, read the receipts of that start.
- muster: "the hook named no server" was read as "there is no server", but one failed `ps` in the hook gives the same event → drop a saved address only on proof that the process it names is gone.

## codex-server-start-forge (PR #831, 2026-12-21)

- Codex trusts a plugin's hooks by the plugin's content, so each forge release opened "Hooks need review" in every Codex that forge started, and its first prompt waited there (28 live cases) → a Codex started by forge gets `--dangerously-bypass-hook-trust` (the human's decision); one started by hand still asks.
- A dead dispatcher's address gave "outcome uncertain", because `ps` exits 1 for a missing process and that error was read as a failed send → catch the errors of the check before a send apart from those of the send; only the send can be uncertain. The unit tests gave the check a ready answer, so only the live replacement case showed it.
- Plugin hooks do run under the start helper's own server: `UserPromptSubmit`, `PostToolUse` and `Stop` were seen in the Herdr app and in herdr, each with the `codex` key (socket, pid, start time).
- A Codex dispatcher told to "wait" called its own sleep tool for 12 hours, and a queued report waits until the turn ends → tell a dispatcher to end its turn.
- `hc ls` and `herdr agent get` both show `codex` for a Codex behind the start helper.
- In the Herdr app the Codex screen is the terminal's own program, so its server ends with it. In a herdr pane the shell stays, and so does the server, with parent pid 1: a report to it was refused with "the Codex of this address has ended", and the next start of the helper ended it and removed its folder.
- A server that ends with its pane leaves its empty `/tmp/fcx.*` folder with the log until the system cleans `/tmp`.
- `test_stop_group_kills_remaining_owned_descendant` failed once in a full parallel run with live agents beside it, and passed 8 of 8 times alone → a kill-and-look test can meet a killed process that is not reaped yet when the machine is busy.
- A small model copied a command with nested quoting wrong → give a test agent a command that is quoted only once.

## state-truth (PR #863, 2026-12-22)

- A rule "drop every event of a helper" on three routes also dropped the one event that needs the person (its PermissionRequest) → the row said "Wrapping up" beside an open dialog. When a filter drops a whole class of events, list which of them the person must see, and keep the rule in one function that every route calls (now `track.helper_hooked`).
- muster: Codex 0.179.0 goes on in the same turn after a `decline` through its app-server, and no hook reports the decline (the next hook was the next tool, 2 s later); after Escape in its screen no hook came for 45 s → an answer that the engine itself delivered is the only proof that the dialog closed, so the delivery ends the question (`track.answered`).
- muster: Claude Code 2.1.356 showed a background helper's permission dialog on the idle parent's terminal 20 to 40 s after its hook returned, and after a decline sent no PostToolUse for the command; with Code Mode on, the helper's PostToolUse names the outer `REPL` call, not `Bash` → the fingerprint of the asked command cannot close a helper's question there. It ends when the helper ends and wakes its parent (a prompt).
- A state that one event opens needs an event that closes it on the same route → the first fix let a helper's question in on every route, and beside a working parent nothing closed it: the row asked for the rest of the turn (review p1). Before a new event may open a state, name the event that ends it in each case, and take the event only where one exists.
- A hook that may make a run (`muster track --cwd`, `recover_link`) got a new kind of caller (a helper, whose folder can be a worktree of its own) → the helper's event could have made a run for that folder. When an event of a new source passes a filter, read every side effect behind the filter, not only the one the fix wants.
- A line written to the event log to mirror a mark ("stop" when a gone mark is taken back) was written without the state that the mirrored line depends on (an ended session, a Stop beside helpers) → a wait that nothing closes. A mirror line follows the same conditions as the line it stands for.

## helper-question-ends (PR #870, 2026-12-22)

- muster: a helper's question was kept in the parent's own slot (`state`, `ask`) → the parent's prompt ended it and the parent's work could not show beside it, so it was let in only while the parent was idle. A question that another actor opens gets a slot of its own, keyed by that actor (`helper_asks` by `agent_id`), and one reader (`track.sessions`) lays it over the state.
- muster: no event says that a helper's permission dialog closed; its next event of any kind, and its SubagentStop, prove that it went on → after an Allow of a long command the row still asks until that command ends. A Stop of the parent that names no running helper drops every helper's question, so a SubagentStop that never comes leaves none open.
- A new branch of `track.hooked` was put before the check that drops a late event (`at < saved["at"]`) → a helper's question from before a Stop or a session end, landing late, opened again. A branch that returns early still needs its own rule for an event that lands late; here the time at which every helper's question last ended (`helper_end`).
- A line "answer" was written to the event log when the last helper's question ended, with no look at the parent's own open dialog → the log's wait ended while the row still asked. A writer of a shared log line checks every state that the line speaks for.
- `for task in tasks if isinstance(tasks, list)` in a generator filters each item and still iterates `None` → every Stop raised, and the hook's catch hid it; only the tests of the log showed it. Make the list first, then iterate.

## never-ask-at-auto-or-yolo (PR #883, 2026-12-23)

- `permissions.denyInsteadOfPrompting` still calls the `PermissionRequest` hook and waits for it, and takes `AskUserQuestion` out of the session → a held hook then hangs the agent, and the agent cannot ask the person; deny in the hook instead (Claude Code 2.1.357).
- a live Claude started with `--plugin-dir <worktree>` writes `tsconfig.json` and `.claude-plugin/types/` into that worktree → remove both after the proof, before a commit.
- a session can lack `AskUserQuestion` (claude-agent-acp takes it away from a client that announces no `elicitation.form`; see `## relay-question-tool`) → a text that tells the agent to ask with it must also say what to do without it.

## phase-from-latest-skill (PR #888, 2026-12-23)

- A track can hold several open agents (the plan agent stays open to get the build agent's report), and the chat's rule "the first agent has it" was used for the phase too → Home said Plan while the build was at task 5 of 5. Before you reuse a pick of "the run's session", ask what the other open sessions say.
- A pick of "the latest" that leaves out what it cannot prove (an ended session, a relay with no record, two sessions with no pid) falls back to the older answer, which is the fault again → keep such a one in the comparison with the answer "not known".
## start-work-pictures (PR #902, 2026-12-23)

- A skill that tells an agent to open a file that a line of text names → say whose text counts. An issue on a public repository is written by anyone, and the agent would describe a private file in public.

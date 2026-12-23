# Run lifecycle, decisions, and cleanup

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## issue-cleanup (#38, 2026-11-07)

- A `null` introduced for "unknown" reaches every renderer of the field, not only the one the issue named → grep all readers before relying on one formatter to drop it.

## muster: hardening (issue #7, 2026-10-07)

- Free text passed as an argparse positional after options (`kanban block --kind K <card> <reason>`) → a reason starting with `--kind=` is parsed as the option and the block fails with exit 2; put `--` before the positionals whenever any of them is agent- or human-written.

## muster: 2026-10-07 carried from rc-intake docs/learnings.md

- Removing a worktree without checking the pane's agent state yourself → a live agent loses its checkout; check state before `worktree remove`.
- Idle judged from a clock or a single sample → false idle; idle is a persisted first-seen time of an unchanged fingerprint.
- Trusting `kanban show --json` for the block kind → it lacks `block_kind`; read it from the board sqlite read-only.
- Treating an untrusted-path `agent_not_ready` as a failure → a retry loop on a question only a person can answer; it is a person-wait.

## muster: issue-run outbox (issue #5, 2026-10-07)

- Saving an event only after its delivery failed (the design the issue proposed) → a hook killed mid-move still loses it; save first, deliver from the outbox, and make every move read state first so a replay never repeats one.
- A routing check on "the directory exists" (`intake.recover`: `runs/<card>/` means an ad-hoc run) → it misroutes as soon as another kind writes there (issue cards' outboxes); key on the record file (`run.json`), not its directory.

## muster: actionable decisions (issue #17, 2026-10-08)

- Switching a card to the `wake` delivery mode → Hermes sends no ping at all; make it conditional on muster being able to page the human itself (platform, bridge hook in the pane's settings, a fresh gateway heartbeat), or idle and old-pane waits go silent.
- A plain message to a Telegram group bot in privacy mode → never reaches the gateway (only replies to the bot, @mentions and commands do); after "Other", send a `ForceReply(selective=True)` that mentions the human, so their phone opens a reply bound to the question.
- A kanban wake is an internal event and skips `pre_gateway_dispatch` → a plugin cannot swallow the woken agent's commentary there; skip the wake (no subscription when muster pages itself) and have the skill reply a bare `[SILENT]`, which Hermes drops on internal turns, when it has nothing new.
- muster rebuilt Hermes surfaces it could have reused: heartbeat, lock, typed-answer parser, clarify bookkeeping and settle tracking. It also shipped permission prompts as numbered clarify buttons over JSON, because Hermes's approval card was "private". A simplicity review against Hermes's source cut them. Two cuts were reverted on purpose: the narrow tap/reply authorization (talking to the Hermes agent is not permission to approve) and the outcome edits (the human must see whether an answer arrived). Rule in AGENTS.md: approved surfaces first, unavoidable private use in `muster/hermes_private.py`, tracked upstream (#20).

## muster: outcome labels (issue #21, 2026-10-09)

- A ✓ label written right after the PermissionRequest hook prints its answer → it confirms the stdout write, not that Claude applied it (the pane can win, or Claude can exit, at the same moment); label what muster knows ("Sent to Claude") and keep ✓ for outcomes muster verified.

## muster: run topics (issue #24, 2026-10-09)

- Hermes's Telegram sends retry a gone thread without it (to General), and `SendResult` does not say which thread a message landed in → muster cannot tell from a send that a topic was deleted; probe the topic itself (`reopen_forum_topic`: TOPIC_NOT_MODIFIED when open, "thread not found" when deleted), and never answer a muster message found outside its topic.
- A subscription with `--chat-type forum` → the coordinator's wake gets session `…:forum:<chat>:<thread>` while the human's replies in that topic are `…:group:…` (the adapter builds inbound sources with "group"); keep the configured chat_type and add only `--thread-id`.
- Presenting a request the moment its new topic exists, then running the repair that re-presents the run's open requests → the prompt was sent twice; hold presentation until the repair for that thread has run.

## muster: labelled buttons (issue #22, 2026-10-09)

- Putting option labels on buttons cut to a phone-safe width → two labels sharing a long prefix (`… us-east-1` / `… us-west-2`) or a blank label give buttons the human cannot tell apart, which Hermes's numbered buttons never did; number the buttons (and their body lines) whenever plain labels would collide or be blank.
- A topic name built from the readable title alone (`app#24 Fix it`) → two runs with the same title match the same topic-created notice and can adopt each other's topic; end every name with the ledger id and ignore a notice that matches more than one run.
- Hermes's `create_handoff_thread` returns None for every failure, including a timeout after Telegram made the topic → a retry on None can make a second topic; call create once per destination and, without the notice, fall back rather than retry.
- A repair that writes "done" after a loop that logs and skips failed card subscriptions → the coordinator's wake stays on the dead topic with no retry; keep the unmoved cards, retry them, and mark done only when notify-list shows each one at the new destination and not the old.

## muster: retired run topics (issue #28, 2026-10-10)

- A topic retired only by the step that removes the worktree (cleanup's `conversation.finish`) → a ledger archived by hand, or a workspace removed by hand, left its topic `open`, and the deleted-topic probe made a new one when the human deleted it; gate every create and reopen on a fresh board read of the ledger (`archived` → delete, never recreate), and write `closed`/`deleted` only after Telegram confirms the call.
- Treating "no such task" from `hermes kanban show` as archived → a gateway pointed at the wrong board (or HERMES_HOME) would read every run as gone and delete every topic; delete only on an explicit `archived`.

## muster: duplicate error reports (issue #34, 2026-10-16)

- A first design keyed duplicates on arrival time (60 min window) → it holds every unrelated report in the window and still cannot tell one incident from two; the human redirected to a cheap model judgment through Hermes's own `ctx.llm` + `register_auxiliary_task`, with the live run's agent making the final call.
- Blocking a held card `--kind needs_input`, then unblocking it on release → the run's own later `needs_input` block sends the card to triage (same-kind re-block); hold with a generic block.

## muster: finished runs with a vanished worktree (issue #33, 2026-10-16)

- Cleanup found runs only through worktrees that still exist, and retired a topic only after a removal it made itself → a `done` run whose checkout vanished another way (#480) was never seen again, and the gateway's probe kept its topic open forever; reconcile from the durable records (conversation.json, launch.json, run.json) by path, not only from herdr's listing.
- Wrapping an existing locked helper (`retire` takes `launcher.launch_lock`, non-blocking per open file) inside the same lock → the run refuses itself as "busy"; split the body out so one lock covers the recheck and the write.

## muster: topic lifecycle (t_b9615602, 2026-10-16)

- A conversation closed only as a side effect of deleting a resource (`cleanup.remove` -> `conversation.finish`) → every resource blocker (dirty tree, child process, ownership mismatch, stale request) kept a finished run's topic open; close on the work's own end (the merge) and let resource checks gate only the removal.
- A "liveness probe" built from a mutating call (`reopen_forum_topic` on an in-memory timer) → it undid every human close and fired again on each restart; with no read API, detect a gone topic from evidence a send already leaves (a prompt that fell back to General), never by changing the thing checked.

## muster: channels design (issue #40, 2026-10-17)

- A "durable prompts" skip rule written as "every question has a saved message" → a permission request has no questions, so it read as fully shown and would never be presented; define the slots per request kind.

## muster: channels implementation (issue #43, 2026-10-17)

- A follow-up step after a terminal state (unsubscribing a `deleted` run's cards), gated on a new field → every older record lacks the field; gate on `unsubscribed is False`, not falsiness, or each old deleted reference would be stepped again.

## muster: run progress (issue #46, 2026-10-17)

- Ordering "review-ready" against the newest tool event → the agent's own `hook done` runs in a Bash tool whose PostToolUse lands after it, so the run would never read ready; order it against the next human prompt (a send-back), not tool events.
- A "never repost" guard written as `saved.get("lost_thread") == thread` → with no topics the thread is `None`, so every main-chat run matched and was never posted (caught by the plan attack); compare a stored `{"thread": …}` record, never a bare value that may be None.

## muster: undoable cleanup (t_b8907f9d, 2026-10-18)

- Backing up a checkout with `git stash push -u` → it rewrites the working tree and the stash stack every worktree shares; build the same three-parent commit with `commit-tree` from trees written through temporary `GIT_INDEX_FILE`s, so `git stash apply --index` restores it and nothing live is touched.
- `git bundle create` given a bare commit id → it silently leaves that commit out; name it with a ref (deleted right after), and verify by fetching the bundle into an empty repository, never by `bundle verify` alone.
- `git init` on an existing directory → succeeds and reuses it; a restore command that must not overwrite starts with `mkdir`.
- A file flagged assume-unchanged or skip-worktree → `git status`, `git add -u` and `git worktree remove`'s dirty check all skip its edits, so a backup built from them verifies yet misses them; read the flags with `git ls-files -v` (lowercase tag or `S`) and keep the checkout (issue #49).

## muster: clear-decision-messages (2026-10-19)

- Making a tap act at once (one-tap send-back) → requests already on screen were created under the old rules (their card never showed the feedback), so the new fast path would have sent text the human never saw; gate the new behavior on a field only new requests carry (`hints`) and keep the old confirmation for the rest.

## muster: slack-working-and-review-order (2026-10-20)

- A coordinator review woken by a kanban card in a Slack thread → Hermes posts its tool-activity bubble at the coordinator's first tool call, so Muster's finished review always lands below it (Slack orders replies by post time), and `display.platforms.slack.cleanup_progress` likely never fires for these turns (an authority-admitted wake replies through `session_ingress.deliver_response`, which skips the post-delivery callbacks); lead to the review from the thread parent instead of trying to reorder replies.
- Adding a field to the Slack thread parent that appears after the status line was edited (the review's permalink) → `gateway.scan` runs `progress_pass` before it presents requests and `progress.due` only re-edits on new text, so the parent would never show it; refresh the parent where the field is saved.

## muster: markdown-decision-attachments (2026-10-20)

- Trusting Hermes's public `adapter.send_document` result → on a failed upload both the Slack and Telegram adapters post a "couldn't send file" notice and return that notice's `success=True`, so a caller would claim a file the human never got; Slack uploads through Bolt's `files_upload_v2` (it raises), Telegram through `hermes_private.send_document` with an `on_error` that returns the failure.
- Expecting a permalink from `files_upload_v2` → `files.completeUploadExternal` answers only `{id, title}` per file; ask `files_info` for the permalink, and say "the files in this thread" without it.
- Recording only which files a Telegram card got → a deleted topic remade by the repair re-presents the card in the new topic, which then said "the Markdown files above" over none; record the topic with the files and send them again when the card's topic differs.

## muster: slack-acceptance (2026-10-20)

- The "slack-working-and-review-order" guess that `cleanup_progress` never fires for wake turns → wrong: against a real gateway the coordinator's bubble is posted and deleted within a second of its turn; the stale reply that stays is the notifier's "🔍 … is reviewing" ping, on both the design and the PR path.

## muster: stale-review-notices (2026-10-20)

- A card subscribed `notify+wake` → Hermes's notifier posts its completion as a thread reply that Muster never gets an id for, so it can never be retired. For a notice the status message already carries, subscribe `wake` (Hermes still wakes the coordinator with the summary as handoff), and switch a long-lived card's mode in place with `notify-subscribe` naming only its row key and `--delivery-mode` (last-write-wins).

## muster: hermes-update-2026-11-01 (PR #72, 2026-11-01)

- muster's cards bypass Hermes's `_ask_human`/`clarify_tool`, so they missed `agent.redact.redact_approval_display` (all secret shapes, hidden characters shown) → `core.display` applies it at render; requests keep raw labels because answers map back by index. `tests/fake_hermes.py` replaces `agent.redact` wholesale, so a new function muster calls there must be added to the fake or the Telegram gateway tests fail silently in a background handler.
- A card has a second text besides its blocks: `shared.fallback` builds the notification/screen-reader text from the raw question → redacting only `render`/`buttons` left the secret in the push notification; any display rule must cover `fallback` too.

## muster: activate-alert-pr-link (2026-11-14)

- A link saved only in a card's body (the Activate card's "ledger … | <url> | head …") never reaches the human: Hermes's needs-input alert shows just the title and the block reason → anything the human must act on from the alert goes in the block reason.

## muster: standalone-muster (PR #89, 2026-11-21)

- argparse with `exit_on_error=False` still calls `error()` for missing args but raises `ArgumentError` for a bad `choices=` value → a parser meant to raise one error type needs both the `error()` override and an `ArgumentError` catch.
- A CLI answer path built on `decisions.answer_part` must skip "duplicate" slots as the channels do, and the channels' "covered Approval" rule lives only in `gateway.S.covered` (memory) → any new decision surface has to re-derive it from `decisions.approval_slot`; a public helper in decisions.py would stop the drift.
- Standalone `runs.acked` returning True made `runs.flush` mark a run `closed` the moment its card was done, and the plan used "not closed" as "review pending" → under Hermes `closed` meant "the wake was delivered"; when a backend has no notifier, a delivery flag cannot stand in for "reviewed". Key a review queue on the review artifact (a build request), not on delivery state.
- A file-per-record store keyed by a CLI argument (`ledger.load(card)`) was a path traversal until review → validate ids against the generator's shape at the one load function, the way `inbox.ID` guards request ids.

## muster: role-pipeline (PR #102, 2026-11-28)

- A walled coder told only "git add fails" concluded it could not remove a tracked file → say what muster does with each kind of change (edits, new files, deletions), not only what the role cannot do.
- A transition saved in two steps (index, then step) left states no step function expects → one save per transition, sessions started by a function the next flush can call again.
- A human's Skip was recorded only by the action it led to → a crash or a failed publish between the two un-did the answer; save the answer as state the step reads, then act.

## muster: stuck-runs-visible (issues 95 and 96, 2026-11-29)

- A check that reads the host each flush opened its card the moment the host said "blocked" → it pre-empted the agent's own hook, whose questions and buttons were then lost; a second signal for the same event waits one flush for the first.
- "Not blocked" was computed as the absence of "blocked" → a vanished pane read as recovered and archived the only card; act only on a positive reading.
- A list that hides a slot and an answer that counts slots derived "which slots" separately → the human's choice was dropped as a duplicate while the command reported success; one function gives the slots to both.

## muster: codex-roles (PR #120, 2026-11-29)

- A shell helper with a short timeout moves a slow command to the background and returns nothing → give `muster tick` and other slow commands an explicit timeout.

## handoff-fixes (PR #122, 2026-11-29)

- A handed-off pipeline's first run on a repository meets everything no plan listed: the repo in `repos`, a `role_prepare` entry, write access for the publishing login, a test runner that finds a Python inside the wall → check each before the first launch, and run one throwaway task first.

## fewer-stops (PR #153, 2026-11-30)

- A new path that lets work go on without a person (parking findings) was planned without tracing who reads "nothing blocking" downstream → the by-itself merge rule's clean verdict would have merged a parked p2 untapped; all three branch lenses found it. When a change removes a stop, list every reader of the state that stop used to guard.
- Two loops that share one counter (failed checks and fix rounds) → a rule keyed on the counter (park at the limit) fired for findings that never had a fix round. Key a new rule on the fact it means (a recheck happened), not on the shared count.

## muster: home-stale-runs (2026-12-01)

- muster: cleanup's `settle()` walked only `conversation.every()` (runs with a chat topic) → on a machine with no chat channel no finished run was ever retired, `status --json` kept every old run, and Forge Home showed weeks of merged work as In progress and stale blocked runs as Needs you. It now walks every run record too.
- muster: `status --json` lists only open decision requests (answered and executing ones vanish) → a surface cannot tell from status alone whether archiving a run is safe (an answered by-itself merge still runs on an archived card); Home offers Archive only on runs the engine itself marked blocked.

## muster: blocked revision (PR #169, 2026-12-01)

- A send-back leaves the ledger card done, and `adhoc.reconcile` (the idle page) runs only while it is ready → anything a revision needs a human for must open its own wait in `deliver()`'s done branch, or it is only a log line (issue 161).
- A pipeline run's prompt closes no wait card (the pipeline owns its own), and a finished pipeline keeps its coder pane for send-backs → a wait opened from `deliver()` on such a run needs its own close, or its marker swallows every later wait.
- A file that remembers which card muster opened is lost by one failed `block` or `archive` between the two writes → ask the board instead: the card's block comment already says what opened it, and a retry reads the same answer.

## muster: orchestrator (2026-12-01)

- A prompt submitted in any pane of a run ends every open question of that run (`bridge.settle`, called by `adhoc.handle` with no `keep`) → a second agent muster prompts in the same run (the orchestrator) would end the very question it was given. Keep a question the run itself holds out of `decisions.open_requests`, which every channel, status and `bridge.settle` read, rather than patching each reader.
- A run whose card completes is marked closed by the flush, which never calls `advance` for it again (`runs.flush`) → whatever a run must do at its end (close a pane, post a comment, ask one more question) goes before `adhoc.complete`, not in `advance`'s finished branch.
- `ensure_sessions` made every session it delivered the run's own pane (`run["launch"]`), the one a send-back reaches → a session that is not a step's must be kept out of it, or a send-back types into the wrong agent.

## orchestrator (PR #173, 2026-12-01)

- Several sessions sharing one per-run hook marker (the Stop mtime, the session-end event) → a new role's session can end another role's turn; give a new session kind its own marker before it ships (issue #174 is the remaining case).

## decide-together (PR #188, 2026-12-01)

- A build controller that awaits the Agent tool in a script loop → the tool returns at launch, not at the end, so every review and fix round started at once on one tree; dispatch one agent per turn and wait for its notification.

## muster: plan-review-recheck (2026-12-01)

- A pipeline flag saved one write before the goto that clears the step's sessions → a restart in that gap reads the old sessions under the new flag. Decide what a step reads from the sessions it has, not from a flag saved beside them.

## stopped-revisions-and-levels (PR #220, 2026-12-02)

- After a send-back the ledger card stays `done`, so every check that runs only while it is `ready` is silent for a revision → a new page or clock for a first build needs its twin in `adhoc.revised`.
- A wait card closes on an event from the pane, and a merge sends none → whatever ends a run from outside the pane needs its own close in the flush.
- A run has one wait card for every kind of wait, and an open one swallows the next → code that closes it must first read what opened it (`adhoc.wait_says`), or it drops a real question.
- macOS opens `.Claude/x` as `.claude/x`, but `git ls-files` matches case → ask git with `:(icase)` when the answer guards a file that is then read from disk.

## muster: plain-handed-up-questions (2026-12-02)

A question handed to the human reads in this order: the reason, "My pick" (the orchestrator's only), then Details. Answer text is cut at a word, never mid-word.
- Filtering a shown question by a text prefix ("Muster would pick") → strips agent-written paragraphs the human must see whole; remove muster's own paragraph by identity, never by matching text.
- Capping redacted text to its pre-redaction length → a silent mid-sentence cut that can flip meaning; redact first, then cap at a word boundary.
- A send-back that asks a shut-in coder to merge main or push → the coder blocks with no question (#222).

## muster: merge-conflicts (PR #230, 2026-12-03)

- A half-done merge kept in a worktree someone else uses → three reviews, three new ways to strand the run; make the conflicted merge an ordinary commit (`git merge-tree --write-tree`, `git commit-tree`) in a copy, and no state is left to repair.
- A fix that depends on the coordinator → a machine or channel with no agent gets nothing; muster's own roles are the only agents every run has.
- A wait card closed by one check and opened by another → the same ping every few minutes; the check that closes it must know who still waits.

## muster: cleanup-tracebacks (PR #246, 2026-12-03)

- muster: an `except` that turns an error into `NotReady` (cleanup's `owner_free`) → the handlers that print a traceback never see the original error; call `trace(error)` before the new raise.

## hand-off-clean-up (2026-12-03)

- `muster launch` returns when the first role has its brief, but the plan and design are committed only when the first coder ends (`--plan`) or the plan is accepted (`--design`) → a draft removed after the launch is on no branch yet; the run folder's copy is the safe one, so the engine compares with that and removes the draft itself (`take_drafts`).

## notice-cards (PR #299, 2026-12-04)

- A caller that saves a card's id only after the post returns loses the card when a later step fails → save the id when the card is made, with a mark that it is not sent yet.

## glossary-hidden (PR #310, 2026-12-05)

- A plan that dictates a migration script by hand drops paths the earlier script covered (`profiles/*` in decide-to-mode.sh) → a plan for a state-rewrite script lists the earlier script's paths and its skip-a-bad-file rule as requirements.

## paused-needs-branch (PR #330, 2026-12-05)

- A test fixture that adds only a body to an issue meant to read as paused → it does not count, because the paused test needs the label or a `Paused:` title as well; give fixtures every field the predicate reads.
- A skill that restates a predicate from code in its own words (here `pausedBranch`) → it drops a clause (the branch-name check) and the two disagree; when a plan copies a predicate into a skill, copy every clause or point at the code.

## one-run-state (PR #390, 2026-12-07)

- A plan had new flush code read the whole board with `status.cards()` → in the tests that drive real flushes (not standalone, a fake `core.kanban`, no Hermes database) that read raises, and the first fix put those eight test modules on a skip list, which turned the new check off exactly where it mattered. Before a plan adds a board read to the flush, name how the flush tests' fake board answers it.
- A time limit on a state was measured from the run's own files → a release that moves several changes at once writes only the repo's release record, so an older change read as stuck while its deploy was fine. When a limit is "unchanged for N minutes", list every record a healthy step in that state writes, and count them all.
- A "nobody acts" limit was put on a state by its name alone → a role run that ends in a report, and a run with no pull request to review, were told as stuck. A limit belongs to "who must act next", so first prove that somebody has something to do.
- The plan's code table left out four moves and two limits that the design's table had → the reviewer who compared the two tables found them, the reviewers of single tasks could not. When a plan transcribes an approved table, add a test or a review step that compares the two.
- Tests proved each state and no move → 24 of 37 moves had no test, three approved moves were ones the code never makes, and four reviews that read the code missed it. A table of states and moves ships, in the same pull request, with a walk that drives real code through every move and a test that fails when a move has no walk.
- Walks called the last function of a pass (cleanup.retire) instead of the pass → seven walks stayed green with the pass's rules broken. A walk enters where the engine enters (the flush, the tap, the CLI verb), and its review mutates the engine to see the walk fail.
- A known difference marked xfail counted as covered, and xfail swallowed a broken setup → the coverage test was green for moves nobody made. Keep covered and known-different in separate lists, each difference with an issue, and narrow xfail to the one assertion.
- A table change added a new mix for a state and a walk into it, and no walk out of it → the next normal step (the human answers) was an illegal move by the table. After any table change, walk every move out of the new mix too.

## run-state-five (PR #407, 2026-12-08)

- A fix written against a state table can itself make a move the table does not list (enrolling a stopped run made finished-skipped -> merged) → run the state check (conftest) on every probe, not only on the walk, and re-review each fix round.
- A refusal the table asks for (recommend while revising) can remove the only way out of a state → for every move you block, name the move that still leaves the state, or the run is stuck.
- "Nudged" is not "the nudge arrived": a flag saved before a delivery that can fail makes the next step act on a message the agent never got → save the flag after the delivery is confirmed.

## one-answer-who-must-act (PR #440, 2026-12-08)

- A test of an open question on a covered pipeline run builds the run unlaunched → the table reads it as launching and hides the question; launch it and save the request id in the pipeline state, as a real run does.
- A plan that moves who-acts onto the state table must also carry the open requests the table does not read (permission, a role question, a send-back retry) and the design still under review → else the actor and words say someone else works while a request waits; route both through one function that status and the words share.
- A status read that may call GitHub needs a total time budget under its slowest reader's timeout (Home: 20 s) → a per-call cap times a count can pass it.

## full-access-engine-record (PR #454, 2026-12-09)

- A rule "make no new request while any request at this head exists" fixes a churn loop → it also blocks the honest case (a stale request after draft and back); hold back only on live statuses, and end a request in a way that refreshes the reading it was made from.

## full-access-engine-record-2 (PR #461, 2026-12-09)

- A chat channel's own approval timeout is a second deadline beside `bridge.poll`'s → a rule that a kind never expires must also hold in `bridge.deliver`, where a timeout answer arrives.

## one-stored-run-state (PR #482, 2026-12-10)
- A plan that makes one function the only writer of a key (`runs.patch` refuses `state`) must first grep for every current writer of that key name → `relaunch` and `ensure_sessions` already saved a different `state` (a launch outcome string), and the builder had to drop it mid-task.
- A move spec that says what a once effect does when it is cut off must also say what it does when it raises → the plan left it open, and the builder chose at most once (`lost`), not a retry.
- A plan that turns "the step's writes" into effects must check where each write really runs → `file_unfixed` was planned inside conclude but runs in `fix()` at the round limit, and the planned effect list named six effects no move of the task used.
- A plan step that says "check each pair against MOVES and DIFFERS; stop and ask on a miss" must be run while planning, not left to the build → Task 4 found three moves the code makes in neither table, and the build waited on the human mid-way.
- A crash walk made from the move table finds what hand-picked kill points miss → it found a launch that stored `working` before `launched` was saved and a merge left outside its move; write that walk first, before converting steps to moves.
- A design that says "the stored state is written and compared" needs a plan task for the compare in production code, not only in tests → no task had it, and the branch review found it missing.
- A new id shape for requests must be checked against every validator of request ids before it is chosen → `<card>-m<n>` failed the 16-hex checks of inbox, Slack and Telegram; a hash of it in the old shape changed one place.

## one-run-id (PR #481, 2026-12-10)

- A fallback match by PR number defaulted the row's repository to the run's own → it matched any repository's PR with that number; a number match needs the row's repository known independently.

## one-stored-run-state PR 3 (PR #491, 2026-12-10)

- The plan moved "chosen merge, waiting for checks" from deciding-merge to merging in STATES, but the code makes deciding-merge > merging only when the merge request exists → fix the read (build_fact) to match where the code moves, and check a table change against the step's real call order before you plan it.
- Comparing stored and read state in conftest found a real step with no move (adhoc.stalled opening a wait card) and a sweep that changed records under a stored state (inbox.stale on a closed pull request) → the compare is worth its cost; plan a human decision for each record change outside a move.
- A human's rule put in one caller (inbox.stale) missed the other caller of the same check (gateway's obsolete) → put a rule in the shared function every caller routes through, and grep callers before you place it.
- A flush step that reads the stored state, then calls GitHub, then moves, races a tap that finishes in between → re-read the stored state under the run's lock after any slow outside call and act only when it is unchanged.

## a-failure-that-repeats-tells-the-human (PR #498, 2026-12-11)

- A strict xfail probe whose setup never reaches the failing call still "fails" as expected → the conclude probe of the fail-forever walk called publish.ready 0 times on main, and its docstring said 10. A probe's fixture should assert it reached the call (as ticking and accepting do) before the probe is trusted.
- A row matched by a substring of its text (clear's part) catches a neighbour ("move " is inside "remove ") → a move that worked cleared the worktree removal row. Match a row by the start of its text when its text starts with a fixed name.
- A rule that clears a row when its target is "not seen" clears it on every gap in the listing → clear on the fact itself (the worktree folder is gone from disk), stored with the count.

## engine-sees-hand-merge-ended (PR #508, 2026-12-11)

- A plan step conditional on a move that `tests/test_state_walk.py` lists in `NOT_WALKED` (here `deciding-merge > stopped`, #386) is moot → check `NOT_WALKED` while planning and drop the step, instead of leaving the coder to find it.

## blocked-coder-gets-a-request (PR #516, 2026-12-11)

- Delivery evidence keyed on the sha of the text, with no time bound, is safe for text muster writes (it carries a head or a version) but not for a human's bare words → bound it by the request's creation time whenever the typed text is the human's own.
- An option label a human might type ("Stop") is read as a tap by `gateway.shape` → give a destructive option a label nobody types as an answer ("Stop the run").
- An "orchestrator first" hand-off needs a step that reads the orchestrator's answer; after a pipeline's step `finished` nothing does, and a held request is hidden from every channel → check who reads an answer before holding a request for an agent.

## one-run-record-no-cards (PR #541, 2026-12-12)

- A new record file beside an existing one of the same kind (`start-needed.json` beside `needed.json`) → every function that looks for the first by its name (`issue_card`, `started_run`) must look for the second too; search the constant of the old record and answer for each reader.

## one-run-record-no-cards-2 (PR #547, 2026-12-12)

- `is_file()` and then `stat()` of a file that another process archives → a test that fails one time in 20; stat once and suppress `FileNotFoundError`.
- A new step put before the step that finishes a cut-off move (`states.carry` before `states.settle`) → the pending move of a run archived by hand was dropped and its effects never ran; a new flush step that moves a run goes after `settle`, with a flush test that has `next` set.
- A plan that gives an end of a run the effect `close_sessions` alone → the orchestrator's pane stayed open, because it is no step's session; copy the whole end of a sibling path (`leave`, `halt`), not only its effects.
- A read that moves to another record (the card's `archived` to the stored state) → texts in other files (`cleanup.py`, `lands.py`) went on telling the person to do the old thing, which then did nothing; with the read, search each text that tells a person how to cause it.
- A view worked out from two stored facts (the state name and the block) gives a wrong answer while only one of them is written (`stopped` with no block stood "ended") → decide from the fact that a move always writes, and let the other one only add to it.
- A check on the stored name alone (`name == "gone"`) misses a run archived with no stored state → ask `states.standing` at each place that refuses a tap.

## one-run-record-no-cards-3 (PR #549, 2026-12-12)

- A plan that moves a fact from a card to a record and names only the main place that ended the card (`end_reviews` on a move) → a recommendation for a newer commit left the old review listed; list every caller of the function that archives the card, and end the record in each.
- A request id made from a signature (`move_rid` way) finds an ANSWERED request again when the same state comes back, and its old answer then silences the new question → skip every ended request (stale and done) when the next id is made, and test: answer, clean, same state again.
- A signature made from `git status` and HEAD holds no file content and no index flag → what decides the choices of a question (here: can the work be preserved) goes into its signature too.
- A one-time carry that is tried again after a busy record → its second try overwrote what the first one had carried and what had ended since; write a key only when the record does not have it, and let an ended fact stay as `null`, not as a missing key.
- A button that ends a run and promises a later act (remove the workspace) → an open request of that run blocked the act for good while the button's own request said done; for each such promise, list every check that can refuse the later act, and test the button with one of each open.

## one-run-record-no-cards-4 (PR #551, 2026-12-12)

- A one-time carry that leaves a field of the new record empty (`key=""`) → the code that compares that field took the carried wait for another one and told the person twice; for each field of a carried record, list who compares it, and test the carry followed by that caller.
- A carry that takes every failed read for "the card is lost" and then deletes its source → one busy board loses the fact for good; only "no such task" is a lost card, any other error keeps the source for the next flush.
- A carry placed after the step that finishes cut-off moves → the move found nothing to close and the carry opened it again; carry first what a saved move can act on.
- A new record that ends with its run → the plan named one move to `gone` (`cleanup.retired`) and two others (`states.carry`, `states.outside`) left it open; search for each `"gone"` in a move.

## cleanup-no-warning-for-a-live-run (PR #557, 2026-12-12)

- A warning in `cleanup.coding` is also what stops the removal (`step` removes a worktree with no warning and no gate) and what holds the answer Keep it → a first fix that took the warning away lost both; leave the warning as it is and decide in `step` whether to ask.
- A request ended only after a check → the check stops early at a busy pane, so a run that worked again kept its old request, and a tap archived it; end it before the check, and look at the run again when the answer is acted on.

## one-run-record-no-cards-5 (PR #553, 2026-12-13)

- A plan that deletes a surface and searches only for its name (`hermes`, `telegram`) → the promises it kept stayed in the text ("messages you", "wakes the coordinator", "pings the human"); search also for what the surface did, in skills, manuals, Home and comments.
- A plan that deletes a module and lists the names to move → helpers in other modules whose only caller was that module stayed as dead code (`progress.due`, `decisions.reconcile`); after such a delete, list each function that only tests still call.

## one-run-record-no-cards-6 (PR #564, 2026-12-13)

- A fake board that raised on a read hid an engine fault: the effect `end_reviews` failed in the release tests, so the move to `merged` stayed cut off and the state check skipped the run; with the card read gone, 9 tests failed on an older gap (a run enrolled after its deploy ended stayed `merged`) → a plan that deletes a card command says which fakes raise on it, and expects the state check to look at more runs after the deletion.
- A plan that wrote the new sentence of a manual from memory ("`root-cause.md` is in the worktree, the row says it is recorded") → both halves were false, and a deleted card had been the only text that named the file; for each fact a deleted text told, read where the code keeps it and what the row prints before you write the new sentence.
- A task that greps the manual for the words "card" and "notice" → four promises of a deleted notice stayed, because they say "tells you" and "you are told"; list the verbs of a deleted message (tell, say, show, ask) beside its nouns.

## one-run-record-no-cards-7 (PR #567, 2026-12-13)

- A plan written through a tool that eats backslashes lost the one in two patterns (`t_w+` for `t_\w+`, `/s*` for `/\s*`) → the second would have made a guard that can never fail; read each regular expression of a finished plan back from the file, and see each new guard fail once.
- A new glossary pattern for a word that stays in one compound ("card file") → it hit the plan's own new sentences; run the pattern over the plan's replacement texts before the plan is approved.
- A task that replaces a word in a comment ("reads the board") → the new comment said something the code does not do ("reads GitHub"); read the function that the comment names, and delete a comment whose reason is gone.
- A one-time read of old records is cheap to prove on real ones: copy each `run.json`, `cards/` and `intake/*/*.json` to a scratch `MUSTER_HOME` with outside commands refused, and compare each run before and after (111 runs here); copy by name, because `runs/` holds gigabytes of work files.
- A read that replaces a key lookup (one answer) by a search over files sorted by path → the first folder name won, not the record that matters; when two records can match, say in the plan which one wins, and test it with the other one first in the sort.

## facts-in-fields (PR #586, 2026-12-13)

- A one-time step over saved files caught a file that does not parse (`ValueError`, `TypeError`, `AttributeError`) but not one that parses and lacks a key its own writer needs (`KeyError` in `decisions.save`) → that one file would have stopped the step for every record after it, at every flush. In a loop over saved records, list what the write raises too, and put a record that parses but has no keys in the test.
- The state walk with other words did not see `pipeline.stop` read a header again: no walk leaves behind the request that a crash made → a walk proves only the readers it reaches. Put each kind of reader back once, and where no walk fails, check the source in a test (`tests/test_facts_owned.py`).
- The one-time step read requests, `checks.json` and the steps record, but not a move that was cut off: `run.json` `state.next.args` holds the fields of requests not yet made or ended, and `states.finish` runs them as they were saved → when a request gets a new field, grep the writers of `args["request"]` and `args["end"]` too.
- The fix for that failed on 51 of this machine's real runs (`run.json` `state` was a string there, an old launch outcome), and every test passed; only the log of the proof on copied real records showed it → run the proof again after each change to a one-time step, read its log as well as its output, and read a run's state through `states.stored`.

## facts-in-fields-2 (PR #587, 2026-12-13)

- The one-time step called a note with no mark and no `note_by` in a saved patch the human's → a patch holds only the keys that changed, so newer code leaves `note_by` out when the author is the same. When a one-time step reads a patch, read the record it patches too: a key that is missing there can mean "unchanged", not "old".
- The step wrote the steps record and then the move that patches it, and the move's reading looks at the steps record → a crash between the two writes would have changed what the next run reads. Write the record that is read last, and test the step with each write failing once.
- A comment said "whole or not at all, as save_json writes", but the code had no fsync → a power cut could have left an empty `findings.jsonl` beside a written marker. Call the shared writer; do not copy its idea.

## facts-in-fields-3 (PR #588, 2026-12-13)

- The new tests held the first reader of each code, and a check broken on purpose at a second reader (`adhoc.revised`, the merge's read after `UNKNOWN`) left every test green → when a function returns a code, list the places that take it, break each one once, and add a test where nothing fails.

## agent-cannot-answer-a-permission-request (PR #616, 2026-12-14)

- A new refusal keyed on an agent's environment variable (`MUSTER_RELAY`) → the suite's own tests that answer as the person fail when the build itself runs in a relay; clear the new variable in `engine/tests/conftest.py` and `scripts/test-engine.sh` in the same change, first.
- A refusal keyed on the caller's environment → any surface that runs the CLI from its own process (web Home's `/answer`) answers for the agent anyway; list every surface that runs the command before calling a check a lock.
## ended-session-row (PR #664, 2026-12-15)

- muster: a check that asks "is the agent gone" only for sessions in a busy state (`gone()` asked for `working` and `asking`) never sees an agent that stopped first and ended after → the run reads "waits for your message" and takes a Reply no agent gets; ask for every state in which the agent can end, and wait for quiet only where another event can still come.
- An engine command that ends a run (`muster archive` on a Full access run) is no way out until a surface offers it → when a state has the human as its actor, check that Home gives that row a button that ends it.
- muster: a mark set from one answer of the multiplexer (`gone`) that only an agent's event can take back sticks for an agent that sends no events (one that waits at its prompt) → when a check moves from "once, after quiet" to "at once", make it follow the answer both ways at each sweep.
- muster: "an agent answers in the pane" is not "this session's agent answers": a later agent in the same pane took an ended session's mark back, and a Reply could reach it → a check that brings a session back must also see the session's own process (`alive(pid, started)`), and a session with no known process keeps its mark.

## muster: revising stands ended (2026-12-16)

- `states.standing` reads a run that revises after a send-back (stored `revising`, or `asking` with a revision due) as `ended` → a check that keys only on `active`/`blocked` treats a working agent as finished; `states.holds_worktree` is the one check that knows (#559).
## cleanup-live-run (2026-12-16)

- muster: `cleanup.step` read `live()` only on the warning path, and `coding()` clears the warning when preserve() can keep the work → a live run whose pull request merged lost its workspace. A guard that must hold for every removal goes right before `remove()`, not inside one branch.
- muster: cleanup asked "does this run still hold its worktree" in three places with three tests (cleanup.live, the removal guard, answered) → a stopped run's merged worktree that could not be backed up stayed for ever with no request (#674). One question gets one function in states (holds_worktree), and tests/test_cleanup_walk.py drives every stored state through it.
## merge-button-only-when-mergeable (PR #677, 2026-12-16)

- muster: a refusal written for a tap (`--choice`) missed the same answer typed as a note, because `decisions.shape` counts a note equal to a label as that choice → a guard on a choice checks every input that `shape` maps to it, in the engine and in Home.
- muster: a typed note on a Full access run's Merge request went down the Sandboxed send-back path, found no pane, was lost and ended the request → a path written for one kind of run must be checked for the other kind before a new screen leans on it.

## secret-masking (2026-12-16)

- A secret pattern that starts with \b misses a token right after an escape a repr writes (\n, \x0b): the escape ends in a letter, so there is no word break → redact.GITHUB also starts after those escapes.
- A masked label can match two raw choices (two tokens that differ only in the secret) → decisions.shown numbers a repeat " (2)", so each shown label maps back to one choice.
## stop-run (PR #715, 2026-12-16)

- muster: placing a Stop check before merge readback interrupts recovery → read GitHub before deciding whether cancellation permits another action.
- muster: a Stop can persist while an admitted completion holds the run lock → settle that accepted Stop even when the completed move would now make a new Stop ineligible.
- muster: a pipeline answer can be accepted before its requested shutdown succeeds → record the answer's checked outcome after session closure and pull request readback, using the originating request ID for replay.

## revision-ended-status (PR #719, 2026-12-16)

- muster: closing a revision's wait leaves its blocked activity facts intact → end the revision and held question in the same replayable state move.
- muster: queued PR-ending evidence can outlive a reopening or a newer question → re-read closure and compare current evidence under the run lock before applying cleanup.

## pipeline-stuck-work (PR #723, 2026-12-16)

- Session-bound hook evidence can be absent after a new prompt → readiness clocks must also reset against the recorded prompt timestamp, including the orchestrator; missing identity is a fallback, never permission to reuse an old idle clock. Audit deep conflict/crash fixtures too: shared Stop helpers otherwise never reach their intended failure injection.
- Reusing a brief during a targeted Restart → receipt hashes must also be bounded by the replacement prompt time, or a dead session can falsely confirm its send.
- Restarting only one reviewer bypasses whole-step cleanup → clear only its generated output before reserving the replacement, and never clear again after that record is saved.

## stops-states-and-rechecks (PR #729, 2026-12-17)

- A table keyed by one thing (the stop's code) when the behaviour also depends on a second (the step) → the plan's first table could not be built; one resolver over both (`pipeline.actions`) is what made text and action agree. Find every key the behaviour turns on before drawing the table.
- "Do the step again with what is there" (`answered` alone, next flush) is not the same at every step → at the plan review the flush counts sessions again and can start a reviewer, so `again` accepts the plan in the same call. Trace the next flush for each step before one action serves all.
- A new end of a run (Skip at the last step) reached an old state (finished-skipped) whose readers assumed "a draft, plan on the branch" → Merge, the recommend text, a status label, the manual and a crash replay each said something untrue. When a state gets a new way in, grep every reader of the state and of the fact behind it (`skipped`), not only the move.
- Two failures counted under one back-off key (`gh ready` for the ready call and for the read back) → four of one and one of the other asked the human early. One key per thing that can fail.
- A words function that reads a saved field (`state["code"]`) which its caller has not saved yet → every blocked stop would have raised. Pass the value; do not read the record inside the function that is about to write it.
- A walk whose expected value comes from the function under test (`actions`) proves text and action agree, not that either is right → the per-step tests still carry what each stop should do.

## one-rule-for-what-blocks (PR #748, 2026-12-17)

- muster: a step decides what kind of step it was from a text that the same step overwrites when it sends work back (`task["fix"]["feedback"]`, `plan_recheck`) → a crash between that save and the `goto` makes the repeat read the same review with the next round's rule, and an open p2 passes as a note. A fact about a session goes on the session's record when `begin` starts it; and list every place that makes or replaces a session record (the quiet Restart rebuilt one without the new key).
- muster: a field an agent writes that turns blocking on (`of`) was dropped when it was badly written → the finding failed open, as a note. A field that says "this still blocks" must block when it is present and cannot be read: drop only on the side that asks more of the work, never less.
- muster: a new "goes on" path (a plan at its round limit) left a saved key set on purpose so a repeated flush still matched its sessions → a later early return (`accept_plan` calling `plan_fix`) inherited the stale key and the next review was a recheck of an old list. When a key is left set across a call, read every early return of that call.
- muster: a plan task changed a function's signature (`blocking(findings)` → `blocking(findings, kind)`) and its Verify named six test files, not the seventh that called it → the suite was red for one commit. A task that changes a signature greps `tests/` for every caller and names each file in its Verify.
- muster: the walk of every (review, finding) pair passed on its first run, and each real fault of this branch was on a path beside the walk (a crash repeat, a restarted session, a refused accept, a run from before the change) → a walk proves the table, not the repeats. A plan for a stateful rule lists, beside the walk, the repeat of each step after a crash and a run that started under the old code.
## skill-doc-text (PR #759, 2026-12-17)

- The engine and GitHub prove different reasons a worktree track is finished → a successful read from one cannot replace a failed read from the other; require every applicable reader, and distinguish an absent optional engine from a configured engine that failed.
- A successful status command can omit unreadable run records or failed rows → consumers must not assume its run list proves completeness; the unchanged engine boundary is tracked in #763.
## muster: engine-lose-work (PR #764, 2026-12-17)

- tomlkit arrays include standalone comment groups with Null values → collecting comments by value-not-None alone duplicates them on every configure save; distinguish actual value groups and test repeated saves plus shrinking to empty.
- O_NOFOLLOW protects only the final path component, and opening with O_TRUNC destroys bytes before fstat can refuse a hard link → traverse relative parents by descriptor and validate the opened regular, single-link inode before any write.

## state-names (PR #761, 2026-12-17)
## muster: state names (PR #761, 2026-12-17)

- A first-read carry that requires a free launch lock → a status read can hide an active run or fail; preview the renamed values while busy and persist before replay under the lock.
- A blocked run can advance to recommended or merged after work ends → cleanup must retain the stopped step or durable skipped facts, rather than check only the original terminal state.
- Progress keys can come from release.words before the resolved branch → trace every producer, including a release with no live check, when renaming an outward key.
- Removing a kind exemption → exercise its continuation after Fix it too; debugger identity survives into the ordinary build and merge rows.
- A registered crash walk covers one path for its state pair. Use direct tests for other kinds and for both Leave it answer routes.
- An automatic child or native hook can mutate its parent outside the usual flush path → trace parent effects and delivery commit points as well as the run step.
- Publishing saved issue evidence needs its own approval because the experiment exposed credentials in some shell forms. The state and hold fixes ship with the existing Leave it behavior, and #385 stays open for a separate design.

- Moving a request before its durable intent to preserve a mid-read hold → creates an orphan on crash; save the existing intent after the final hold check and before making the request visible.
## engine-small (PR #768, 2026-12-17)

- A --design run publishes through accept_plan, while --plan uses commit_plan → a publication check must cover both paths and older plan_link evidence; retained copies alone cannot prove a document was unpublished.
- Sharing a flush snapshot across runs → a later synchronous wait write can be absent from it; keep the shared stable reads and recheck the wait immediately before an idle nudge.

## muster: remove run hold (2026-12-17)

- Building #389’s stop before its required two weeks without false alarms → an advisory check acquired a broad hold before its evidence existed; restore report-only checking and park #389.
- Three fix rounds where the hold caused its own failures → stop adding exceptions; Jason chose deletion, preserving the unmerged work on `fix/hold-escapes`.

- Removing a broad hold can also remove a useful existing critical section → retain the cleanup run lock across eligibility and archive, without any mismatch predicate, so recovery cannot restart a run between them.

## record-facts-only (PR #772, 2026-12-17)

- Pending answer projection before the existing state comparison can hide a real mismatch → retain advisory comparison precedence and project actor/reason together from the same snapshot.
- Completion can clear a request before the final run save → derive finishing activity from the existing completion journal as well as the request, with no extra saved flag.

- Invalid optional observation shapes can block the question before rendering unknowns → normalize their shape at the snapshot boundary too.
- Not live fallback belongs to the merged carrier rather than a new debugger → plan and test that owner’s actual kernel moves, not only Root cause’s asking moves.


## record-it-dead-ends (PR #773, 2026-12-17)

- An invalid saved issue is not a valid publication destination → use the own-repository new-issue path at the shared publisher, including legacy frozen targets, and reject nonpositive issue numbers before launch.
- Counting only publication failures leaves local completion retrying forever → apply the existing failure records and TRIES cap around the whole fallback action, and derive both paths’ words through recording().
- A request’s selected facts may fail to save before a retry is counted → recognize the existing failure counter for projection and Recover instead of requiring the later publication record.

## pi-role-login (PR #774, 2026-12-18)

- muster: a new refusal at a session start (`write`) with no twin in the check before the card (`check_role`) → the run gets a card and a worktree, then blocks, on every start for a credential that can never pass. Put each start-time refusal in the early check too.
## delivered-answer-lines (PR #785, 2026-12-18)

- A status list that keeps "the latest outcome per scope" where each standalone question is its own scope → the list grows by one entry with each answer for the life of the run; list only the outcomes that ask the person to act.

## cleanup-idle-sandboxed-codex (issue #819, 2026-12-20)

- muster: the file helper was not Codex's only child: after its first tool call Codex 0.179.0 also keeps `codex-code-mode-host` open, with or without a wall, and it was still there after 4 idle minutes → prove a "this agent is idle" check live after a turn that used a tool, not only on a fresh agent (#821).
- muster: Codex's JavaScript cell can outlive its turn, but Codex 0.179.0 runs the commands it asks for only in a turn → a process that stays open is no proof of work; test it with a delayed command, and run the same command with the turn open as the control.
- muster: a Codex sub-agent works on after the main turn ended while Herdr, the Herdr app and Orca all say done or idle, with no process of its own → "the agent is idle" covers one conversation; test an idle check with a sub-agent too.

## muster: run-cache-cleanup (PR #847, 2026-12-21)

- A plan gave `not os.path.lexists(path)` as the proof that a worktree is gone → it is also true for an unmounted disk and an unreadable parent, and the code would then delete. `cleanup.gone()` in the same file already asks for proof; before a new delete rule, look for the module's own test of the same fact.

## home-redesign (PR #849, 2026-12-22)

- A plan added a read of GitHub under the run's lock to every Stop and checked only the readers that wait for the lock → `muster archive`, which does not wait, was refused for seconds after each turn. When a lock is held more often or for longer, list every taker with `wait=0`.

## start-work-pictures (PR #902, 2026-12-23)

- A walk of the state map that never loads slowly and has one repository → its table of steps looks complete and is not. A value that moves between dialogs needs a slow walk and a walk with two repositories.

# A Full access run has an engine record

> Superseded in part (2026-12-26): cleanup never ends an agent of this kind. `muster flush` ends an idle relay after its run is archived and its worktree is removed (`serve.end_removed`).

> Superseded in part (2026-12-25): tracking consent is independent of routing; absent `tracking:` retains the former routing-based default.

> Superseded in part (2026-12-23): a hook that only reports. A Claude's Stop with a plain-text question is blocked once, so that the agent asks it in its dialog (`hooks/AGENTS.md`).

Issue #439. Builds on `docs/decisions/2026-12-08-one-answer-who-must-act.md` (PR #440), which made the engine the one place to ask who must act on a Sandboxed run and cut this part. Also read: `docs/decisions/2026-12-06-worktree-from-the-start.md` (a track's worktree), `docs/decisions/2026-11-29-forge-muster-merge.md` (the old builder, which this does not bring back: muster starts no agent here).

## Problem

Full access work has no engine record. Home decides its group by its own rules, from the terminal's status and the pull request (`herdr/mods/forge/model.js` `group()`, the branch for a track that is not `covered()`). That is the fault class PR #440 removed for Sandboxed runs: more than one place decides who must act. The human's principle holds here too: the engine must know the status of a run, and when it lacks a fact it must have a way to get it.

## Chosen approach

**The principle.** For a track with a record, `muster status --json` answers `run_state`, `actor` and `why`, and Home prints them. Home's own rules stay only for a track with no record.

1. **A run, of kind Full access.** The glossary's Run becomes "one piece of work that the engine follows from start to end, Sandboxed or Full access". `status` prints one list; each run has `kind`: `sandboxed` or `full-access`. One run for each linked worktree; every session in that worktree reports to it.
2. **Born by the first hook event.** New command `muster track --cwd <dir>` makes the card, `runs/<card>/run.json` (`kind: full-access`, repo, clone, branch, base, worktree) and `<git dir>/muster-card.json`, the link that `events.context()` already reads. It is idempotent, and it does nothing outside a linked worktree or in a repository whose dev-loop file on main lacks `routing: on`. Forge's hook calls it when a hook event finds no link. So a track from before this change, one made by Home's Start work, and a session opened by hand all get a record, with no change to a skill. The main checkout never gets one.
3. **The agent tells the engine.** Forge's own hooks (`hooks/hooks.json` for Claude Code and Codex, the pi/omp extension) send `muster hook <event>` for: prompt and tool events (working), turn end (stopped), a question dialog or an approval that is open (asking) and closed. A hook only reports: it prints no decision, never waits, and exits 0 when muster is not installed or anything fails. It saves, per session id, the last event and the terminal's address (`$HC_TERMINAL_ID`, the herdr pane, the Orca handle). Events proved by a spike on 2026-12-09 with real sessions (claude 2.1.340, codex 0.174.0, pi 1.7.0, omp 19.4.x):

   | Signal | Claude | Codex | pi | omp |
   |---|---|---|---|---|
   | working | UserPromptSubmit, PreToolUse | same | agent_start, tool_execution_start | same |
   | turn ended | Stop | Stop | agent_settled | session_stop |
   | question dialog | PermissionRequest with tool AskUserQuestion; PostToolUse closes | PreToolUse of request_user_input, then Stop | ui_prompt_start / ui_prompt_end | tool_call `ask` / tool_result |
   | approval | PermissionRequest | PermissionRequest | not tested | tool_approval_requested / _resolved |
   | plain-text question, death | no event | no event | no event | no event |

   Codex's question tool does not wait: the question is followed by Stop, so the run stays `asking` until the next prompt event. A hook must never wait in Claude's PreToolUse (it hides the dialog). The build proves each event again with a real session of each agent; a signal that does not fire falls back to the stopped words.
4. **One prompt line.** `hooks/routing.md` gets one line: when you need an answer from the human, ask with your question dialog tool. The spike: with the line each agent used its dialog 3 times of 3; without it Claude, Codex and omp 0 of 3. A plain-text question stays possible and reads as stopped.
5. **The engine reads the pull request.** The sweep (`inbox.sweep`, each minute) reads the open pull request of the run's branch with the read PR #440 added, and saves draft/ready/merged/closed, the checklist count and the checks. `status` makes the read itself when the reading is missing or older than 3 minutes, as it does for checks.
6. **The rows** (in `states.py`, with `WHY` lines; kind Full access only):

   | State | When | Actor | Home group |
   |---|---|---|---|
   | working | any session's last event is work | session | In progress |
   | asking | any session has an open question or approval; wins over working | human | Needs you |
   | waiting | every session stopped, under 24 h ago | human: "the agent stopped and waits for your message" | Needs you |
   | idle | waiting for 24 h with no event | none | In progress |
   | ended-session | working, no event for 15 min, and the multiplexer says the terminal's agent is gone | human: "the agent's session ended" | Needs you |
   | quiet | the same, but no multiplexer or no address | none: "quiet for N min" | In progress |
   | ready | pull request ready, not draft, every session stopped | human, with Merge | Needs you |
   | merged | pull request merged | cleanup | Done |
   | ended | pull request closed unmerged with the worktree gone, or the worktree gone | none | Done |

   A draft pull request adds "N of M tasks done" to `why`. A ready pull request while a session works is `working` ("the agent reviews PR #n"): the engine does not need the mode.
7. **Merge from Home.** At `ready` the engine makes the build request itself (today only `recommend` makes one). The tap runs the existing `_merge`: same repository and branch, head unchanged, GitHub says it can merge, squash merge. A check that failed or still runs blocks the tap and names the check. It demands no review record: review is /forge:review-branch's job.
8. **Reply and Answer from Home.** A second spike on 2026-12-09 proved each way in with real sessions; a way that failed is not built.
   - **Reply (all four agents).** A text box in Home sends the human's text to the agent's terminal through the multiplexer, as `decisions.type_prompt` does for a Sandboxed run, with the address the hook saved. Proved: a stopped agent takes it as the next prompt; an agent that works queues it (omp interrupts its turn). Home offers Reply only when the engine's state says no dialog is open (`waiting`, `working`, `idle`, and Codex's question, which does not wait and takes the text as its answer). The engine's own state decides this, never the multiplexer's status: with pi's dialog open the multiplexer said "working", and sent text picked the wrong option. The sender must not run with `HC_TERMINAL_ID` set (hc then wraps the text in a tag).
   - **Answer a question dialog.** Claude: the PermissionRequest hook for tool AskUserQuestion waits for the tap and returns it (the format `bridge.wait` prints today). omp: forge's extension closes the built-in ask with `pi.sendUserMessage(answer, {deliverAs: "steer"})` and must drop a pending answer when the ask's `tool_result` arrives (a late answer otherwise starts a new turn). pi: its dialog events carry no answer, so forge's pi extension registers its own ask tool that races `ctx.ui.select(..., {signal})` against the answer, and the prompt line of point 4 names that tool for pi. In all three the human's own dialog stays on screen, and the local answer wins; a late answer from Home is ignored.
   - **Answer an approval.** Claude: the same hook, allow or deny with a message. omp: `ctx.resolveToolApproval(approvalId, "once" | "deny")`. Both proved with the local dialog usable and the local answer winning. omp's two calls were read from its binary, not from a document, so the build proves them again and the extension checks that they exist before it offers the button.
   - **Not built.** Codex approvals from Home: its PermissionRequest hook can decide, but the local prompt is hidden while the hook waits, so the hook only reports and the human approves in the terminal. pi approvals: pi has none of its own. Another extension's dialog in pi (such as pi-ask-user): no way in; Home shows the question and opens the terminal.
9. **Ends.** `muster launch` on a branch ends that branch's Full access run, so Home shows one row. Cleanup of a Full access run only ends the record: it never touches the worktree, the branch or the terminal.
10. **Home.** `covered()` is already true for a run with `run_state`, so the PR #440 path prints these runs. No new rule in `model.js` beyond the Merge and Answer buttons reading requests as they do now.
11. **Proof.** The state walk (`engine/tests/test_state_walk.py`) drives every new row through real code in the same pull request; contract fixtures carry a Full access run; `model.test.js` and web Home tests cover the groups.

Mockup (Home):

    NEEDS YOU
      Full access engine record   PR #451 is ready: the merge is your decision · checks passed   [Merge]
      Fix web Home tap            the agent asks you: Which color? (Red · Blue)                   [Red] [Blue] [Open]
      Send-back walk              the agent stopped and waits for your message                    [Reply] [Open]
    IN PROGRESS
      One answer follow-up        an agent is working · 3 of 7 tasks done
      Old glossary idea           idle for 2 days
    DONE
      Check name escaped          merged · PR #449

**The cost, accepted by the human on 2026-12-09.** This is a second copy of state for Full access work: the conversation and GitHub hold the truth, and the engine holds a copy that hooks keep fresh. Each forge session runs a short hook on each event. A record whose hooks stop goes to quiet, ended-session or idle, never stays working. Codex shows "Hooks need review" one time after each change to forge's hook file.

## Cut and why

- A record for work outside a linked worktree, or in a repository without `routing: on`: nothing names it a track. Home keeps its rules for it, and for a machine with no muster (`AGENTS.md`: the forge side works with no engine installed).
- An engine read of the terminal for working/asking: the hooks give it on every multiplexer and on none. The multiplexer is asked one thing only: is the agent gone.
- Chat messages for a Full access run: the multiplexer notifies already, and one at each turn end is noise.
- Keys pressed in a terminal to answer a dialog: it worked 3 of 3 for pi, but text sent to an open dialog picked a wrong option or approved a command in three agents, so nothing is ever typed into an open dialog.
- Release tracking after a Full access merge: the run ends at merged; a Sandboxed run keeps its Release request. (No longer so since `docs/decisions/2026-12-14-full-access-release.md`: the release is followed, and the run stays until it is settled.)
- A review gate on Merge: the engine cannot see /forge:review-branch, and a guess would be a second decider.
- The mode in the record: ready + working covers yolo without it.

## Open questions

Deferred, each with an issue: Codex approvals from Home, where the waiting hook hides the local prompt (#450); a dialog of another pi extension (#451); chat messages for asking and ready (#452); release tracking for a Full access merge (#453).

## Deviations

Choices the plan made beyond the design (plan `docs/plans/2026-12-09-full-access-engine-record.md`):
- The check for `routing: on` is in forge's hook script, not in `muster track`: `hooks/dev-loop.sh` is the one reader of the dev-loop file, and the engine imports nothing from the forge side.
- The state of a Full access run is worked out in a new module `engine/muster/track.py`, from files, each time it is asked. It does not go through `states.STATES`, `states.MOVES` or `states.check()` (those are the Sandboxed table; `check()` goes on returning None for this kind). The rows are data in `track.ROWS`.
- `idle` and `quiet` print the actor `"nobody"` (a new value: the work is not over, and no one acts now). Home groups by actor only, and a null actor means Done, so these two rows need a value that is not null.
- The hook reports `PostToolUse`, not `PreToolUse`, as work, and does not register `PostToolUseFailure`: Codex reads the same `hooks/hooks.json` and has no such event.
- Merge for this kind demands a checks reading of `passed` (the design: a failed or running check blocks the tap), which is stricter than the Sandboxed merge, and it makes no Release request (the design cut release tracking).
- A merged run stays on the board (state `merged`, Done) until its worktree is removed; then the sweep archives its card. Engine cleanup never touches this kind.
- The rows are checked in an order that differs from the design's table: `ready` comes before `ended-session` and `quiet`, and only the newest session can make those two rows hold, so one dead or interrupted session can never hide a ready pull request.

Build:
- T1 commit ec41967 — deviation: the CLI test calls `cli.standalone([...])` (`cli.main` takes a parsed Namespace, not argv); the tests use real git in a `tree` fixture, not the `clone` fixture (its fake git breaks a real worktree); an unreadable link file is treated as none and made again (review p2). A p3 left as is: when the link is lost and the branch card is ours, `make` rewrites `run.json` whole; later state lives in `sessions/` and `pr.json`, not in `run.json` — not fixed: none
- T2 commit 5e3a2c5 — deviation: a nowait (PostToolUse) ask is always kind `question`, also with no question text; non-string options are dropped; a session id over 200 characters is hashed like one with `/` or `..`; `tests/test_cli.py` WIRED gained `track` (missed by T1) — not fixed: none
- T3 commit 8475879 — deviation: `model.test.js` and two `test_status.py` assertions changed (outside the file list) for the new last key `kind` and the third run in `files.json`; `ended` holds for a run with no worktree path; an ask with no text prints "the agent asks you a question" — not fixed: none
- T4 commit 410d1ab — deviation: the tests fake the multiplexer with a small `Mux` on `multiplexers.get`, not `HcWorld`; a failed archive stays in the sweep until it is done (review p2); a merged reading is never read from GitHub again; one `worktree_gone` helper serves `answer` and `sweep` — not fixed: none
- T5 commit c5defd5 — deviation: the refusal for a failed check uses the reading's own words ("the check lint did not pass"); for this kind every failed tap hands back one fresh card, and `ask_merge` makes no new request while any request of the card carries the same head (no chat post each minute) — not fixed: none
- T6 commit cbaae36 — deviation: the plan's verify named `tests/test_adhoc.py`, which does not exist; ran `tests/test_runs.py` and the launch suites in its place; the holder check uses `track.worktree_gone` — not fixed: none
- T7 commit 0bcb340 — deviation: a branch muster does not link gets one `muster track` call and no `hook` call (the test checks that); with `routing` not on the script also leaves the 10-minute `muster-no-track` marker, so a linked worktree in such a repository does not run `dev-loop.sh` on each tool call; the PR body carries the Codex line of step 4 — not fixed: none
- T8 commit 6c6ceda — deviation: `show.test.mjs` (outside the file list) lists `track.ts` among the extensions; the real-agent proof showed omp sent no `hook stop`: omp exits right after `session_stop`, before the payload pipe was written, so the payload now goes in as an argument; the extension stamps `at` at the event and `track.sh` keeps a given `at` — not fixed: none
- T9 commit 35bae44 — deviation: the escape test is in `home/server.test.js` and builds its row with `tracks()` and `homeRow()` — not fixed: none
- T10 commit 3f48335 — deviation: none — not fixed: none
- T11 commit 3eaf96d — deviation: `ended` is read with `track.answer` on a second record (`feat/y`, no pull request, worktree removed): after a merge the first record reads `merged` until its card is archived; the launch story is its own test (the files backend and the board `launch_run` needs cannot share a fixture); that test calls `track.make` directly — not fixed: none
- review commit 26f8f99 — deviation: a Merge request is held back at a head only by an open, answered, executing or done request; for this kind only a checks, merge-state, read or `gh pr merge` failure hands back a card; the UNKNOWN re-read asks for the checks; a PostToolUse of another tool keeps asking at most once; `run.json` has `made` and a PR closed before it is ignored; `track.sh`'s marker lives in `$TMPDIR` — not fixed: https://github.com/jasonrr/forge/issues/455 https://github.com/jasonrr/forge/issues/456 https://github.com/jasonrr/forge/issues/458
- review commit e4f3380 — deviation: a request of this kind that ends with no card (in `_merge` and in `obsolete`) marks `pr.json` old, so the next sweep reads GitHub again (`track.reread`) — not fixed: https://github.com/jasonrr/forge/issues/457 https://github.com/jasonrr/forge/issues/459
- review commit 0579248 — deviation: `test_states_are_the_rows` skips under pytest-xdist (CI runs `-n auto`; each worker has its own `SEEN`), as `test_track_walk.py` does — not fixed: none
- T1 commit 000946e — deviation: herdr's queue is tested by stubbing `herdr.result` (no herdr fake for `agent prompt`); live: hc + Claude (haiku) running `sleep 25` took a queued text after its turn, no interrupt; with `HC_TERMINAL_ID` set hc wraps the text in `<hc from=…>` tags; not proved: herdr TUI (no herdr server running), Orca (no Orca terminal open) — not fixed: none
- T2 commit cba48ff — deviation: `test_track_reply.py` has its own `card` fixture on the standalone home (the imported one stored the run under Hermes's data dir, where `muster reply` could not find it); the walk's `s1` events carry an address — not fixed: none
- T3 commit cdf4576 — deviation: no change to `gateway.scan` (Hermes's gateway reads another decisions folder than standalone muster); tests take `standalone_home` and keep only stdout lines that start with `{` — not fixed: none
- T4 commits 7a79341 e5bf8a7 e5e75c3 — deviation: `hooks/track.sh` starts with `exec 2>/dev/null` (Claude 2.1.340 ignored a held decision while stderr was a pipe); Claude sends no SIGTERM when a dialog is answered in the terminal, so a permission request records `tool_sha` (a hash of tool name and input) and `bridge.settle` ends it on that session's PostToolUse of the same tool, and a Stop ends that session's open question and permission requests; live (Claude haiku in hc): AskUserQuestion answered from Home with --choice, approval --allow and --deny --message, approval and question answered in the terminal (request gone, no hook left), Codex approval shown at once with no request — not fixed: none
- T5 commit 0172a83 — deviation: one `on` handler per event (its `run` returns a 4-element result to hold, 2 to report: the test fake keeps one handler per event); `sendUserMessage` is read at event time; an ask with no `toolCallId` is only reported; live (omp 19.4.9, haiku, hc): ask answered from Home and in the terminal, approval --allow, --deny, and answered in the terminal — not fixed: none
- T6 commit fb547ee — deviation: the held payload is built with `base("PermissionRequest", ctx)`; live (pi 1.7.0, gemini-3.5-flash, only this worktree's extensions): forge_ask answered from Home with --choice and in the terminal, and chosen unprompted in 3 of 3 sessions — not fixed: none
- T7 commits 801a2c7 c791320 — deviation: `renderHome`'s reset of `ask.typing` has a branch for a Reply block (clears it when the row is gone, has no `reply` or has requests); `sendReply` resets focus in `finally` like `sendAnswer`; a row with requests draws them, not the Reply field; not proved: Reply drawn and sent in a running Herdr (no unit test reaches `main.js`) — not fixed: none
- T8 commit eb8f5bd — deviation: none; not proved: `POST /reply` against a real server and a real Full access run (tests use the fake core and exec) — not fixed: none

Choices the plan of point 8 made beyond the design (plan `docs/plans/2026-12-09-full-access-engine-record-2.md`):
- Reply is the command `muster reply <card> --text <text>` and a last key `reply` on every run of `status --json`, not a request.
- No Reply at `ready`, `quiet`, `ended-session`, `merged` or `ended`.
- A Reply is refused while the run has an open question or permission request, whatever the session file says.
- A new multiplexer function `queue(pane, text)` for an agent that works; Orca's `find` and `agent` take a terminal handle.
- Point 3's "never waits" now has one exception: the held `PermissionRequest` of every agent but Codex.
- No deny after 10 minutes for this kind.
- A subagent's permission prompt is reported, not held.
- A request records its session, and a prompt event ends only its own session's requests.
- pi's ask tool is named `forge_ask`.
- The Reply text is put on one line.
- `hooks/track.sh` starts with `exec 2>/dev/null` (Claude 2.1.340 ignored a held decision while the hook's stderr was a pipe).
- Claude 2.1.340 sends no SIGTERM when a dialog is answered in the terminal, so a permission request records `tool_sha` (a hash of tool name and input) and `bridge.settle` ends it on that session's PostToolUse of the same tool and input; a Stop ends that session's open question and permission requests.
- T9 commit 0794811 — deviation: the reference's `kind` row is reworded so `reply` is the last key — not fixed: none
- review commit 20b54ae — deviation: a Reply drops control characters; a chat timeout answer to a Full access permission request prints nothing and ends the request stale — not fixed: https://github.com/jasonrr/forge/issues/462 https://github.com/jasonrr/forge/issues/463 https://github.com/jasonrr/forge/issues/464 https://github.com/jasonrr/forge/issues/465

## Historical revision completion (#412)

Issue #412 described the old Full access revision route: after a send-back, two stops at the same head could make a review due even with newly untracked files, because `adhoc.verify` ignored them. This decision's implementation (PR #454) introduced the separate hook-fed Full access lifecycle; PR #541 subsequently deleted the old builder. `runs.flush` skips the Sandboxed revision/reconcile route for both Full access records and old records without a role or pipeline. Full access stops update session activity; `track.sweep` offers a Merge request for a ready pull request with every session stopped. That request offers only Merge and carries no recommendation or revision review. It does not certify that local files were committed: review remains the agent's job, and Merge concerns the published pull request.

The native-Git regression in `engine/tests/test_track_merge.py` follows a working Full access session through new untracked files and repeated same-head stops. It checks that the files and HEAD stay intact, no revision review or stored revision state appears, and the one request remains Merge-only with no recommendation. This is evidence for the previously removed path, not a new production fix or a change to `adhoc.verify`.

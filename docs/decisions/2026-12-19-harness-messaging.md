# Harness messaging across execution modes

Approved by Jason on 2026-12-19 for the capability spike and design. Branch `feat/harness-messaging`.

## Problem

A terminal can outlive its agent. A report typed into an approval dialog can choose an answer. In #804, tmux 3.8a woke a separate `wait-for` client while the dispatcher received nothing. Orca accepted a long Codex prompt that stayed in the composer (#104). Herdr reported a stalled wait after omp completed a turn (#105). Forge needs evidence that the intended session handled a message.

## Chosen approach

Multiplexer adapters own workspaces, terminals, process identity, focus and cleanup. Harness adapters identify the conversation and expose initial prompts, replies, queueing, interruption and completion reports independently. Choose by harness, execution mode and transport. Prefer proven native messaging, then the existing ACP relay for sessions it owns, then verified multiplexer delivery. If no safe return path exists, choose in-session work before dispatch. Standalone skills must work without muster.

**Spike first.** These are candidates to test, not claims of support.

| Harness | Interactive terminal | One-shot worker | Persistent headless |
|---|---|---|---|
| Claude Code | ListAgents and SendMessage | claude -p | Agent SDK |
| Codex | codex queue, shared server and --no-daemon separately | codex exec | App Server |
| pi | Existing Forge extension | pi -p | RPC |
| omp | Cross-instance messaging | omp -p | RPC |

1. Start with #804 in disposable checkouts on isolated tmux sockets. Register cleanup before launch. Launch a real worker, let the dispatcher return control, then send the exact report from `skills/plan/SKILL.md` with a unique slug. Require one matching receipt and a distinct response from the original conversation without polling, terminal input or manual wake-up. An idle notification alone fails. Test done, blocked and failed exits, including the permitted final update after a blocked merge.
2. Test sending and receiving separately for each cell. An idle recipient must wake. A busy recipient must handle the queued report once after its turn. With an approval open, verify no selection or draft change, then have the operator resolve it normally and verify automatic delivery. Replace the recipient in the same pane and prove the successor receives nothing. Interrupt delivery after acceptance and verify no duplicate on recovery. Test interruption of a working turn separately from message delivery.
3. Compare short and long multiline messages for exact content. Test one-shot workers sending before exit, receiving while alive and returning structured output and exit status to their owning caller. Verify the caller retains the result after exit. Test mixed harnesses in each direction. Reproduce Orca Codex submission and plain pi readiness (#104), and compare Herdr omp waits with matching hooks (#105).
4. Record sanitized versions, modes, sender and recipient identities, transport, payload hash, ordered observations, cleanup and pass/fail/not-run per capability. Keep acceptance, turn start and completion distinct. Use `engine/tests/live_helpers.py` and the launch and chat evidence patterns in `engine/tests/contract/`. No result transfers across modes, directions or hosts. Keep #804 gated on live proof.

Follow the ACP relay decision (2026-12-14), terminal chat and relay chat ownership decisions (2026-12-17), multiplexer adapters 2 (2026-12-18) and `docs/learnings.md` on delivery receipts.

## Cut and why

| Cut | Cost avoided and reason to reconsider |
|---|---|
| New messaging daemon | Installation and lifecycle failures. Revisit if native paths and extensions cannot deliver reliably. |
| Universal broker | Hides different receipt semantics. Revisit if adapters duplicate routing or delivery logic. |
| Duplicate session database | Conflicting ownership records. Revisit if native identities cannot address the original session. |
| Automatic retry after uncertain delivery | A lost receipt can duplicate work. Revisit only with proven idempotency. |
| Mandatory muster installation | Breaks standalone use. Revisit only with an explicit distribution change. |
| Rewriting working adapters | Risks regressions during discovery. Require equivalent live coverage and measurable improvement first. |
| Custom pi transport | Adds infrastructure before testing the existing extension. Revisit if it cannot receive across sessions. |

Bring any necessary extra machinery back for approval with its trade-off. Keep the functional requirements.

## Open questions

Can Codex wake the exact daemonless session? Which Claude permission settings allow unattended delivery? Can pi receive externally without another process? Does omp preserve dialogs? Which mixed pairs work in each direction? Answer these in the spike before enabling a path.

## Evidence so far

The versioned observations and reproduction commands are in `engine/tests/contract/messaging/`. The spike is incomplete. These results apply only to their recorded execution mode, direction and machine.

- The operator authenticated an isolated Claude home. The pinned tmux helper returned exit 1 on both recipient launches, so the helper control stopped after its second failure. The operator's existing sessions were not used. A new direct isolated login and operator trust established two distinct recipients. ListAgents omitted their exact session UUIDs; filtered Claude agents CLI independently bound the scratch UUIDs, PIDs and unique names, which appeared as native peer aliases. A fresh worker issued two SendMessage calls despite the one-send instruction and no recipient receipt. That control stopped and direct native delivery, permission policies and replacement/refusal remain unproven. Bare print lacked an API key and the inspected default SDK resolution paths contained no Agent SDK.
- A direct Codex application server with two scratch tmux clients accepted an externally queued report and recorded one exact original inbound message, but the expected acknowledgement and turn completion were not established. Separate pi workers produced exact receipt and ACK counts for blocked, blocked→done and blocked→failed outcomes, although the native event positions and full sequence status retention were not verified. A fresh busy pi worker produced one exact report and ACK after the initial turn completed. A separate omp worker sent a blocked report and verified the ordered original receipt and ACK, successful command status, completed turn and zero peer receipt through ten seconds. A witnessed pi worker also queued a report while Codex held a real approval: the captured pane stayed byte-identical, there was no receipt while held, and a matching report and ACK completed after the operator resolved the dialog. The first direct `--no-daemon` readiness probe did not establish the initial turns; a fresh gpt-6.3-astra probe completed both and a separate server wrote exact report and ACK into the original UUID transcript. The original embedded recipient process was not independently proven to handle it, so the exact daemonless wake remains unproven. The pinned helper's Codex launch was not run because it bypasses approvals and sandboxing and cannot select daemon mode.
- Direct Codex App Server, pi RPC and omp RPC controller prompts each completed two ordinary turns in one original conversation. The second omp settled event was not observed. These controls prove an owning RPC caller can start turns. A separate direct Codex App Server active-command interruption returned native interrupted status, followed by exact recovery turns in the original and a separate idle peer; a simultaneous active peer was not tested. Reconnect and independent peer delivery into the stdio sessions remain unproven. Codex exec and post-trust Claude print with JSON output returned exact requested structured results to their callers with exit zero. Two pi print attempts returned exit zero without exact JSON, and one omp print attempt exited nonzero. The separate pi interrupted print control did not prove an active model turn before SIGINT. An active pi RPC follow-up produced exact user and assistant events after release; a separate pi RPC abort produced native aborted and recovery events, without correlated abort acknowledgement or peer isolation. A real Codex exec inbound control accepted a separate queue but original native stdout had no receipt; its separate outbound worker attempted two failed commands despite the one-send instruction and was stopped.
- Pi's process-local follow-up and triggerTurn APIs produced local receipt and additional turn events, without matching assistant acknowledgement. The installed Forge extension's inspected callback is local. The omp mesh source and an isolated discovery endpoint were not established from the installed binary and help, so peer discovery was not attempted. A direct interactive pi worker did return an exact done report and two fresh interactive workers completed a blocked→failed sequence in order with exactly two report events, latest failed, and no peer receipt. An earlier interactive blocked→done attempt stopped at trust-related text; a fresh resumed interactive sequence passed both exact native turns, retained latest done and had no third or peer delivery. A native interactive omp sender initially reached sign-in despite the staged credential; after the operator authenticated a fresh disposable session it completed one exact done report and ACK to the original shared Codex thread, peer zero after ten seconds. Worker tool evidence matched serialized native event text and status zero, not structural argument equality. The remaining mixed paths are unproven.
- Existing #104 and #105 findings are recorded in `docs/learnings.md` under PRs #799 and #805. The operator pointed out that those probes were already run during the tmux work. The repeated native Herdr omp control again saw an accepted original foreground identity and a stalled native prompt wait despite a distinct reply. It added no new messaging capability. The short/long Orca comparison and the full native/plain/wrapped matrix have not been rerun here.

## Web Home (#338)

Web Home already starts interactive terminal sessions via its Herdr desktop adapter from its local server. `home/server.js` selects `herdr-app` or `relay`, `home/adapter.js` delegates `openAgent`, and `home/herdr-app.js` uses Codex `--no-daemon` and optional pi `--provider`/`--model`. The existing local adapter tests passed 36 cases. `home/relay.js` provides a distinct persistent headless route and excludes Codex while its hook gate fails. There is no tmux adapter in Home today.

The scratch shared-server Codex probe establishes an external address with an explicit endpoint and original thread, and the mixed worker cases show a fresh sender can use that address successfully. Pinned-helper standalone launch, reconnect of a discarded headless connection, stale-thread refusal, approval and interruption remain unproven for Home. The ordinary RPC controls depend on their connected stdio owner. A fresh outside-tmux caller subsequently queued one exact blocked report to a shared-server Codex thread, with exact original ACK and no peer receipt. The same-pane replacement test failed refusal: the old app-server thread remained addressable and handled the report after the original TUI was replaced, while the successor received nothing. Home must bind the intended conversation and explicitly decide how the terminal ownership boundary maps onto persistent thread lifetime before adding a tmux path. Keep the implementation and UI in #338; no production change was made in this spike.

## Outstanding cases

The complete idle/busy/approval/outcome sequence, replacement, lost acknowledgement, multiline byte comparison, and interrupt matrix is outstanding. One-shot pushed reports and inbound/refusal after exit, direct headless reconnect/disconnect, the remaining directed mixed pairs and the complete fresh-caller Home ownership check still need evidence. No route meets the full #804 standalone gate. #104 and #105 remain open. These are open evidence requirements, and no implementation or issue closure is authorized by an isolated passing case.

## Deviations

- T1 commit 59d38210 — deviation: the pinned launcher failed twice before ownership could be established; its control stopped as required. Direct native Claude discovery bound two scratch session identities, but the worker violated the single-send requirement and no report arrived. Negative capability result only; remaining interactive scenarios have no established viable Claude route. T1 scoped verification passed (22 passed, 4 opt-in skips). Not fixed: none from this evidence task.
- The approved work order remains on the draft PR with its incomplete tasks unticked. The pinned helper control stopped after two actual launch failures; direct native tests and mode-isolated controls supplied partial evidence without claiming standalone support. The operator asked to reuse the previously run #104/#105 findings rather than repeat existing observations. The new length comparison remains unmeasured because it would require the existing fixture's separate trust interaction.
- review commit 59d38210 — deviation: strengthened offline evidence checks to match reconstructed synthetic report bytes and reject an ACK embedded in input, and suppressed raw provider values from failed live probe assertions. Scoped re-review passed; not fixed: none from these review findings. The branch gate remains blocked on the incomplete approved matrix.

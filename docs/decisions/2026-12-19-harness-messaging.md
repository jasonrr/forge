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

# Multiplexer adapters for Orca, Herdr, tmux and Rex

Approved by Jason on 2026-12-18.

## Problem

A checkout survives a change of Orca repo ID. A terminal can outlive its agent. An agent can outlive a window. Conflating them can deliver a prompt to a shell, hide a live run or prevent cleanup.

## Chosen approach

Keep standalone skills, muster modules and Web Home adapters. Share behavioral tests and examples. Deliver in eight PRs.

1. **Identity and observation** (#89, #91, #665). Separate machine, Git checkout, terminal and agent invocation. Resolve changed workspace IDs only after proving checkout ownership. Use titles only for launch recovery. Distinguish present, absent and unknown. Preserve state on unknown, withhold unsafe actions and suppress repeated identical diagnostics.
2. **Delivery and models** (#87, #211). Pass mapped models to Orca. Cover prompt, queue and coordinator instructions. Require agent-directed delivery or a verified agent-owned terminal that cannot return to a shell. Test exit and replacement during delivery.
3. **Launch and conformance** (#104, #105). Separate native launch from exact argv with clean environment and sandbox wrapper. Prove detection and behavior per multiplexer, kind and mode. Extend the chat gate precedent with recorded fixtures and live checks distinguishing pass, fail and untested.
4. **Track binding** (#671). Resolve checkout in hooks and Home, validate the same process across shell visits and release on explicit return. Prefer native metadata and existing run records.
5. **tmux**. Use Git worktrees, socket and pane ID, direct argv, hooks and native metadata. Test server restart, pane reuse and process exit in an isolated server.
6. **Web Home** (#338). Compose adapters including Orca and Herdr TUI. Qualify addresses by machine and adapter. Route actions and events to their owner. Test simultaneous adapters.
7. **Rex**. Verify server, execution host and block identity, direct launch with --shell=none and native Program Status Protocol alongside hooks.
8. **Multiple machines** (#636). Aggregate remote work in Web Home. Prove isolation with identical terminal IDs on different machines.

Follow docs/learnings.md on Orca version skew, the 2026-11-12 Orca host, 2026-12-02 multiplexer adapters and 2026-12-17 terminal chat decisions. Keep capabilities independent, including focus, events, interrupt, screen, approvals and queue.

## Revised tmux approach for PR #804

Approved on 2026-12-18. A pane disappeared between native reads and tmux returned empty fields for a missing target. Assemble each pane observation from one filtered list-panes response. Preserve the server and process start checks and revalidate at each action. A successful empty result means absent. An observation error leaves ownership unknown.

Keep the fresh native address for Full access launches and check it against the reporter before using it. Use discovery only to resolve missing or stale context. Prepare once and start once. Recover from saved identity only when the original process can be proved. A pane option survives respawn, so it cannot authorize adoption on its own.

Use tmux for terminal identity and lifetime. Existing agent hooks establish activity and turn receipts. Test the exit boundary with a controlled process, without racing a sleep. Keep the current records and direct execution. No control-mode service.

## Cut and why

Existing modules and records suffice. Skip a universal service, plugin registry, new config language and identity database. Standalone skills must work without muster.

## Open questions

Live checks must establish Orca delivery guarantees, wrapped agent detection and Rex process identity. Choose remote transport in step 8.

## Deviations

- T1 commit 6561eb00 — deviation: none — not fixed: none
- T2 commit 6c380133 — deviation: approved conflict cleanup caller and regression tests to prevent forced Git removal after a stale native address; require saved run ownership for targeted lookup after re-registration — not fixed: none
- T3 commit 399e0d82 — deviation: approved launcher change passes native terminal-creation evidence for fresh multi-pane startup; missing agent observation in a mixed workspace without exact process evidence remains unknown — not fixed: none
- review commit 61dcf3c4 — deviation: native diagnostics memory ties each recovered terminal to its login PID, replacing the ambiguous checkout shell census and preserving mixed-pane crash recovery — not fixed: none

## PR 2 deviations (#797)

- T1 commit 6db3a4dc — deviation: none — not fixed: none
- T2 commits ab6f7833, b2d3ae1b — deviation: use exec env to bypass Orca shell functions and establish direct process ownership; quiet now recognizes direct agent roots while refusing their running shell children. CLI/runtime 1.4.312 live scratch proved exec PID/start continuity, closure after exit and failed exec, refusal of writes to the old handle, distinct replacement handle and configured Codex/Claude/pi/omp detection. Native same-pane respawn was unavailable; same-title replacement was checked. Scoped suite 120 passed, 3 skipped; live suite 3 passed — not fixed: none
- T3 commits 2123dbd7, 4be2f0c3, dce1b454 — deviation: pipeline caller carries the original role terminal incarnation; launcher saves it at creation/adoption and verifies it through recovery. Unsafe nested agents and legacy encoded panes without proof refuse before typing. Native direct Claude prompt delivery returned input_accepted/provider unsupported, so only accepted queue and hook-proven turn start can settle delivery; mismatched terminal with unbound hook receipt stays uncertain. Live scratch queue delivered multiline text, exit/replacement at write refused canary, bare-shell mail queued without notice, senderless mail refused. Native turn_started receipt covered by fake. Scoped 369 passed before final launch guard, re-review 135 passed/4 skipped; live 4 passed — not fixed: none
- T4 commit d729bc4a — deviation: add minimal run-addressed muster message and recorded raw-handle analysis-start commands because the prior coordinator bypassed the guard for prompts and analysis startup. Existing standalone native reports remain available; earlier scratch mail proof observed no bare-shell notice. Manual and agent instructions updated. Scoped 193 passed and both hook checks passed — not fixed: none

## PR 3 deviations (#799)

- T1 commits 11e31a38 through 58e47158 — deviation: isolated live probes record Codex Orca plain and role pass; pi plain dialog, pi role and omp plain uncertain delivery, omp role interrupted; Herdr pi plain receipt and hooks passed, native response attribution incomplete, role multiple foreground processes; omp prompt stalled or role readiness absent. Scratch credential isolation and cleanup regressions fixed in task review. Results remain scoped to recorded evidence — not fixed: #104, #105 (remaining work in this PR)
- T2 commits 2528eb2c, 48097c5b, 54b75b8b — deviation: require expected kind, original terminal incarnation and ownership at startup readiness and launcher adoption after timeout. Live Codex plain and role take_agent startup/recovery, guarded prompt receipts, exit and role write boundary passed (2 passed); full ensure path and pi/omp re-probes remain outstanding. Scoped 155 passed, 10 skipped; task review clean — not fixed: #104
- T3 commit 9b61c89f — deviation: isolated Herdr 0.9.5 pi role foreground showed node running srt and a direct pi child in the checkout, but native process-info lacked full argv and the detected agent had no assigned name. Safe ownership and recovery could not be proved for the wrapped launch. Omp did not reach ready detection. Reverted experimental unproved runtime start path; no role pairs enabled. Scoped 151 passed, 7 skipped; task review clean — not fixed: #105
- T4 commits 05835cbe, 05941ebc — deviation: no newly evidenced role pair to enable; gate/runtime comparison enforces existing policy, direct and intake refusals covered, guidance reflects live evidence. Codex Orca role already allowed. Scoped 422 engine and 185 Home tests passed; lint and task review clean — not fixed: #104, #105

## PR 4 deviations (#801)

- T1 commits 1ce1c1e1, d8d3c757 — deviation: credential-free scratch probes observed pi, omp and Codex foreground in Herdr 0.9.5 and login → zsh → CLI in Orca 1.4.312; Orca pi owner lookup passed. Codex hook-wrapper ancestry and replacement race covered by simulated process trees; live hook-wrapper and replacement race remain unproved. Scoped 156 passed, 17 skipped — not fixed: none
- T2 commits 0527df0c, b05630cf — deviation: one authoritative owner-addressed binding in the existing data directory at track-bindings/<hash>.json, beside runs so run scans exclude it. No duplicate binding or extra main run. Forge's existing routing reader remains at the hook and skill boundary; native events revalidate owner, path and timestamp under the binding lock before writes. Scoped 226 passed including events — not fixed: none
- T3 commits 6395da3a, 4ffcb7d8 — deviation: existing pi/omp payloads already carry process.pid, so no extension change required. Native resolution precedes linked-worktree filtering, bound hook repair uses the engine lock and original nonce, and skill instructions use the one Forge routing reader with an absolute path. Shell checks and 39 pi tests passed; native Codex wrapper test is simulated — not fixed: none
- T4 commits d3ce044a, 6aee4e95, fed27a5b, 7e6bbae3 — deviation: session events retain owner proof and binding time; native unbound writes and creation also revalidate under the same lock. Dedicated status, chat, held answer, reply, approve, interrupt and sweep regressions exercise stale ownership. Live scratch Herdr pi/omp and Orca pi/omp native A→B→main passed with synthetic session events; Orca direct-exec login wrapper required a narrow foreground exception, proved with pi. Codex owner disappeared before bind in empty-home startup on both adapters; actual model hooks and action delivery unproved. Combined scope 573 passed, 17 skipped, lint clean — not fixed: none
- review commit 10410cda — deviation: explicit moves into opted-out checkouts now release the same binding without creating a run or writing to that checkout. Explicit return uses the verified current main checkout, including a separate Git directory. Existing initial linked-worktree binding with a separate Git directory remains unsupported when Git cannot locate the main checkout. Both review blockers fixed and re-review clean — not fixed: none

## PR 5 deviations (#804)

- T1 commit 6ba2209e — deviation: live tmux 3.8a expands literal hashes in -c paths and can leave a socket after shutdown; use escaped hashes in the probe and recorded server identity for absence. Scoped 34 passed, lint clean, review clean. Workspace-level launch recovery follows in T2 — not fixed: none
- T2 commits f3973caf, 8b08084b — deviation: native command list records origin and the saved launch intent precedes creation; uncertain lost replies refuse because creation-time start proof is unavailable. Direct exec uses a mode-0600 environment file consumed by the child; recovery removes only the verified file. Scoped 140 passed and affected cleanup/conflicts/stopping 387 passed, lint clean. Isolated fake Codex, analysis and nondefault-socket cleanup verified. Hook-proven readiness and prompt delivery remain integration work in T3/T4. Native creation and option write are not transactional; same-origin proof during that interval is unproved. Config sentinel updated for newly registered tmux — not fixed: none
- Revised T3 commits 9b6abff8, 5e36d1ba, 4082f88f — deviation: native conditional list-panes format emits a complete target row or server identity for other rows, permitting proven absence from one response. Empty/unreachable results require affirmative server loss; controlled Python exit replaces timed fixture and removes the Node dependency reproduced with restricted PATH. Scoped 45 passed and lint clean; reviewer finding on empty pane lists fixed and re-review clean — not fixed: none
- Revised T4 commits 66865a3d, 536dceae — deviation: live scratch tests prove actual child tmux address (missing/stale inherited variables) and clean role isolation, stale outer context and authenticated A→B→main binding and control revocation. Native detection validates hints first and bounds ancestor discovery; background report captures reporter ancestry and start time before forking. Hook suite and scoped 306 engine tests passed, lint and targeted review clean. Dedicated live delayed-child and PID reuse races remain unproved beyond shared tests — not fixed: none
- Revised T5 commit c3b501ea — deviation: prepare fixed prompt/hash/hook before native creation and persist pane and terminal immediately after verified origin; recovery verifies original session, checkout and foreground owner, repairs missing Stop identity, and refuses intent-only recovery. Pipeline top-level and session launch records saved atomically using the existing run lock. Scoped 176 passed, lint and targeted review clean — not fixed: none
- Revised T6 commit 04f87747 — deviation: native guard proved literal byte delivery and refusal on synchronization/replacement, including submit uncertainty; standalone primitive has no production caller until provider evidence exists. Credential-free native startup and plain ensure probes for Claude, Codex, pi and omp did not establish readiness plus an owning turn receipt. Role ensure probes not run because credential-backed role staging was unavailable; all four normal role entrances refuse. Chat prompt/queue, interrupt/approval and receipt settlement remain refused or unknown for tmux pending evidence. Scoped 445 passed, lint and targeted review clean — not fixed: none
- Revised T7 commits 03b2d5ff, 052c136d, 8b72fb24, 2a82e100 — deviation: standalone Python stdlib helper implements native direct ownership, dispatch and guarded reports without muster; scratch stand-ins proved direct launch, input, synchronization and replacement refusal, stale-context discovery and close. Analysis uses filename-safe session name plus saved full pane identity; isolated fake Claude startup and guarded close passed. Setup offers tmux explicitly; engine delivery remains gated. Scoped 289 engine tests and all specified shell/installer checks passed, lint clean. Review fixed stale native fallback and origin validation; re-review clean. Real provider standalone sessions and full crash during analysis respawn persistence remain unproved — not fixed: none

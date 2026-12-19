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

## Interactive follow-up deviations (#805)

- T1 commits ebd3cf02, bca6c298 — deviation: removed automatic trust acceptance, added operator observation and guaranteed cleanup on interrupted observation. Plain hook tool/stop markers lack session identity; distinct reply matching may reject decorated terminal output. Scoped 12 passed, 24 live skipped; lint clean — not fixed: #104, #105 (live checks pending)
- T1 follow-up 4263eb02 — deviation: whole-engine verification caught isolated runpy import of the probe module; moved the helper import to the live entry point. Whole engine, Ruff and 185 Home model tests passed on rerun. Operator confirmation is pending, so no live cases have run — not fixed: #104, #105
- T2 commits 274c4e08 through 1cabce93 — deviation: Codex plain and public ensure with operator submission of buffered startup prompt passed; exactly one engine send and recovery from matching hooks. Automatic long startup submission remains unresolved. pi plain startup failed, then exact owned handle and guarded response verified with matching hooks. omp plain and pi role passed. omp role required matching native addon HOME and a session-only credential encryption correction approved by Jason (27a9d6a9, T3), then passed. Scoped 173 passed, 10 skipped; task review clean — not fixed: #104 (automatic Codex startup submission and pi plain startup timing)
- T3 commits 27a9d6a9 through 98001b6e — deviation: Jason approved session-only omp credential encryption disable after 19.7.1 OS-vault encryption proved incompatible with the sandbox. Synthetic credential native import and srt export passed, with one unsealed row and no operator-store mutation; witnessed Orca omp role then passed. Herdr direct and production wrapped startup confirmed exact srt wrapper, native shell PID, child, name and persisted same-session recovery for pi and omp. Native pane actions return non-JSON acknowledgments; fixed via existing command path and re-proved both. Pi native/plain/role passed. Omp native wait failed despite witnessed reply; plain and role matched hooks and reply despite stalled native wait. Both roles enforce read/write boundaries; replacement during uncertain delivery refuses receipt recovery offline. Role eligibility now enabled on both terminal hosts. Scoped 479 passed, 7 skipped, lint clean — not fixed: #104 (automatic long Codex prompt submission, pi plain startup timing), #105 (omp native wait receipt)
- review commits 530660c7 and 0aa6923e — deviation: preserve the original empty-shell incarnation before direct exec to recover an interrupted wrapped launch. An uncertain interruption before exec still refuses replay. Deliver by Herdr's unique live agent name, whose name clears on replacement, with immediate pre- and post-send identity checks. No native expected-PID submission option exists; native name semantics are the guard. Both p1 findings fixed; scoped re-review 217 passed — not fixed: #104, #105 above

## Plain pi recovery (#812)

- T1 commits 3855ca9b and 1da0544f — deviation: the witnessed run used the existing disposable clone and an access-only profile without renewal, driving launcher.ensure directly. The opt-in adapter test now follows the same saved-launch recovery path. It was checked offline only. The operator cleared project trust after the initial readiness refusal. Recovery sent once, with a matching receipt, distinct reply and same-session Stop. Reload did not send again. No launcher change was needed. Remaining uncertainty about intermittent Orca visibility and unattended startup stays in #104.

# Keep Orca prompts out of shells and honor mapped models (#87, #211)

**Design:** `docs/decisions/2026-12-18-multiplexer-adapters-2.md`

Branch `feat/orca-delivery-models`. PR 2 of the approved sequence. Whole verification `bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests)`.

Follow docs/learnings.md (Orca CLI/runtime skew, #87 and terminal chat), the 2026-12-02 multiplexer adapters, 2026-12-11 ready agent and 2026-12-17 terminal chat decisions. On Dec 18 both Orca CLI and runtime reported 1.4.312. Recheck locally before live tests. Use disposable terminals in scratch worktrees only. Keep evidence in the existing decision's deviations or docs/learnings.md and update affected AGENTS.md and manual facts. Preserve standalone skills. Include directly affected callers, fixtures and tests for each task.

## Task 1
**Pass the selected model through native terminal launch (#211)**

**Exists because:** multiplexers/orca.md drops mapped Codex, pi and omp models.

**Model:** sonnet

**Files:** multiplexers/orca.md, hooks/multiplexers.test.sh, docs/learnings.md.

**Interfaces:** Consume the skill's resolved model like multiplexers/herdr-app.md. Preserve native terminal launch, installed kind check, permissions and return address.

**Steps, test first:** Extend the existing shell contract test to catch the Claude-only restriction and require the resolved model for all four kinds. Check orca agent launch --help, installed and models. Use --model only with a selection, including provider/id for pi where required. Preserve no-model start and unmapped defaults. Keep the identical model on --retry-launch with the original operation ID. Never retry a refused model as an unqualified launch. In scratch, verify actual provider selection on Codex, pi and omp with valid explicit mappings, checking effective model rather than receipt alone. Record versions, results and any unverified cells. Keep unmapped cases covered.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 2
**Make the launched agent own its terminal through exit (#87)**

**Exists because:** start_agent currently leaves an interactive login shell behind the agent. A later message can execute there.

**Model:** sonnet

**Files:** engine/muster/multiplexers/orca.py, engine/muster/launcher.py, engine/tests/{fake_orca,test_orca,test_launch_orca,test_orca_live}.py.

**Interfaces:** Keep start_agent argv, clean, env, creation, sandbox and readiness semantics. Follow fresh_shell and observed_empty_shells for exact terminal evidence.

**Steps, test first:** First prove the native lifecycle in an isolated scratch terminal using a harmless short-lived executable. Check login PID, pane, PTY, runtime handle and process start before and after exec and exit. Prove a late write to the original handle cannot reach a shell or replacement. Check a respawn and failed exec separately. Test plain, exported env and clean wrapped launches in fake_orca, with quoted argv and crash recovery. Replace the verified launch shell using exec (including exec env -i for clean launches) where live evidence confirms this works. Preserve the wrapper and environment allowlist. Reuse the native diagnostics memory mapping and existing process proof to distinguish actual ownership from an agent nested under an interactive shell. Never infer it from title, kind or an earlier launch alone. Capture live checks in test_orca_live using its opt-in scratch pattern. No extra process or store.

**Verify:** `bash scripts/test-engine.sh tests/test_orca.py tests/test_launch_orca.py tests/test_orca_live.py`

## Task 3
**Protect every engine message and preserve delivery outcomes (#87)**

**Exists because:** both prompt and queue write untrusted text after an agent check, including to pre-existing Full access terminals.

**Model:** sonnet

**Files:** engine/muster/{multiplexers/orca,multiplexers/__init__,launcher,track,decisions}.py, engine/tests/{fake_orca,test_orca,test_launch_orca,test_orca_live,test_track_reply,test_decisions}.py, engine/tests/contract/chat/gate.json and matching chat checks if evidence changes.

**Interfaces:** Audit launcher prompt, track question answer and reply, decisions revision and answer, including encoded panes and raw handles. Preserve relay expected_track, existing session and process checks, dialog refusal, uncertain delivery and turn_started semantics.

**Steps, test first:** Add deterministic exit and same-pane replacement at the write boundary for prompt and queue. Cover stale discovery, disconnected targets, mixed panes, nested shells, wrapper exits, rejected prompts, multiline replies, successful queue and uncertain receipt without replay. Use one shared guarded delivery path resolving the exact intended incarnation. Require verified agent-owned terminal with lifetime-bound handle or proven agent-directed transport. A second lookup, escaping or --wait-submit alone cannot prevent execution. Orca 1.4.312 agent send refuses terminal agents. Check native mail behavior including wake notices before using it. Preserve safe delivery for eligible existing agents. Where proof is unavailable, explicitly refuse before typing and give an actionable safe path. Keep refusal distinct from a dialog, an accepted queue and an unknown outcome, including in recovery. Preserve interrupt behavior. Prove successful delivery, queue, exit and replacement on live scratch terminals with harmless canaries. Run ORCA_LIVE=1 bash scripts/test-engine.sh tests/test_orca_live.py separately. Record observed limits and do not claim unverified support.

**Verify:** `bash scripts/test-engine.sh tests/test_orca.py tests/test_launch_orca.py tests/test_track_reply.py tests/test_decisions.py`

## Task 4
**Route coordinator messages through the same safe delivery path (#87)**

**Exists because:** engine/skills/coordinate/SKILL.md directs a second raw terminal write that bypasses engine protection.

**Model:** sonnet

**Files:** engine/skills/coordinate/SKILL.md and skills/coordinate/SKILL.md, engine/muster/{cli,track,multiplexers/orca}.py, engine/tests/{test_cli,test_orca,test_track_reply}.py, hooks/standards.test.sh, multiplexers/orca.md and hooks/multiplexers.test.sh for return-address checks if needed.

**Interfaces:** Preserve the coordinator envelope, exact run and checkout ownership and one-shot delivery. muster reply currently targets Full access only. Keep standalone dispatch independent of engine installation.

**Steps, test first:** Add a contract check preventing direct raw envelope typing in coordinator instructions and a test for successful and refused delivery to a running Orca run. Follow existing CLI command routing, sharing the guarded prompt path across eligible run types. Reuse an existing command if it supports the target, otherwise expose the minimal run-addressed command needed for the coordinator. Preserve analysis launch under a verified shell with agent ownership. Keep reports distinct from prompts, verify orchestration mail cannot type executable notices to a bare shell and avoid any unsafe fallback. Update engine source and copy to skills as hooks/standards.test.sh requires. Run both hook tests and the engine CLI tests.

**Verify:** `bash hooks/standards.test.sh && bash hooks/multiplexers.test.sh && bash scripts/test-engine.sh tests/test_cli.py tests/test_orca.py tests/test_track_reply.py`

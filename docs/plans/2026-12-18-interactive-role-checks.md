# Confirm Orca and Herdr TUI role launches interactively with Jason (#104, #105)

**Design:** `docs/decisions/2026-12-18-multiplexer-adapters-2.md`

Branch `fix/interactive-role-checks`. Dedicated follow-up to PR 3, separate from tmux. Whole verification `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test home/model.test.js` plus witnessed live checks below.

Follow docs/learnings.md for PRs #797, #799 and #801, decisions 2026-11-29-agent-kinds, 2026-12-18-pi-role-login and 2026-12-17-terminal-chat. The controller owns the live walkthrough with Jason. Run one case at a time and expose the actual scratch terminal so he can see it before it closes. Use a question dialog for his observations and decisions. Never auto-accept trust, permissions or sign-in. Do not ask for credential values. Keep ordinary coding and test work moving without unnecessary questions. Use isolated scratch resources and no global setting changes. No tests against the tmux build. Never replay an uncertain prompt.

## Task 1
**Check the live harness before blaming either host**

**Exists because:** A sandboxed role can emit events the test never consumes. A credential failure in a previous probe printed a truncated token in a pytest argument.

**Model:** sonnet

**Files:** engine/tests/{test_herdr_live,test_orca_live,test_launch_gate,test_kinds_live}.py and their shared test helpers as needed.

**Interfaces:** Follow events.drain with a valid scratch run or the event inspection in test_kinds_live.py. Use pi.carried and omp.carry only through supported credential paths.

**Steps, test first:** With fake canaries prove failed credential setup prints no token even via traceback or assertion repr. Register cleanup before staging, suppress credential-bearing traceback at source and use --tb=no without locals for live probes until proven. Do not log raw screens, environment or auth objects. Test matching prompt hash, session, tool and Stop from actual sandbox event payloads. Reject stale, mismatched or missing events and echoed prompt as reply. Compare plain hook path against srt cache/events. Reproduce any harness defect before correcting it. Allow existing provider/model choices consistently across hosts and keep host CLI environment separate. Support interactive observation before teardown using existing test facilities.

**Verify:** `bash scripts/test-engine.sh tests/test_launch_gate.py tests/test_orca_live.py tests/test_herdr_live.py tests/test_kinds_live.py`

## Task 2
**Walk Orca native and engine paths with Jason (#104)**

**Exists because:** A blocked dialog, unsupported provider and missing receipt can each look like a failed delivery.

**Model:** sonnet

**Files:** engine/tests/{test_orca_live,test_launch_orca,test_orca,test_launch_gate}.py, engine/tests/contract/launch/gate.json, engine/muster/{launcher,multiplexers/orca}.py only for demonstrated defects.

**Interfaces:** Preserve #797 guarded delivery and original terminal proof. Use launcher.ensure through the existing public path including recovery.

**Steps, test first:** Controller shows the disposable Orca worktree and terminal handle to Jason. Use ORCA_LIVE=1 with the focused adapter test serially, one kind and mode at a time. Match CLI and runtime versions. Compare pi and omp with the previously working openai-codex/gpt-6-luna where available, varying one factor at a time. Observe dialogs with Jason before sending. Distinguish visible receipt, actual response, sandbox events, hooks and turn completion. Finish Codex ensure coverage. Verify role write boundaries, no duplicate turn on recovery and cleanup. Add failing regression for each proven Forge defect before fixing. Record sanitized evidence and any minimal native-only reproduction.

**Verify:** `bash scripts/test-engine.sh tests/test_orca.py tests/test_launch_orca.py tests/test_launch_gate.py tests/test_orca_live.py`

## Task 3
**Walk wrapped Herdr TUI launches with Jason and apply proven gates (#105)**

**Exists because:** The current test assumes a single foreground process named after the agent even under srt. A visible child alone cannot prove ownership or recovery.

**Model:** sonnet

**Files:** engine/tests/{test_herdr_live,test_role_runs,test_launch,test_launch_gate,test_kinds,test_runs,fake_herdr}.py, engine/tests/contract/launch/gate.json, engine/muster/{multiplexers/herdr,multiplexers/__init__,launcher,roles,pi,omp}.py, affected docs, AGENTS.md and directly affected callers/tests for either host.

**Interfaces:** Follow multiplexers.wrapped and herdr.session, foreground_processes, launcher.is_ours, roles.multiplexer_refusal and existing gate checks.

**Steps, test first:** Controller runs HERDR_LIVE=1 with KINDS_LIVE_MODEL_PI and KINDS_LIVE_MODEL_OMP for the matched provider. Use a unique named session, show Jason how to attach before probing and keep it visible during confirmation. Compare native, plain and wrapped roles. Verify process tree, exact wrapper, pane, name, checkout and kind, guarded prompt and hook outcomes. Check native agent explain/get and rename per --help. Distinguish a valid foreground group from unrelated processes. Test replacement and restart refusal before enabling support. Verify sandbox restrictions. Fix evidenced gaps with regression tests. Apply new pi/omp gates only to proven combinations on either host. Record limitations honestly in learnings and the gate. Never relax production safeguards merely to pass a probe. If an upstream limit remains, provide the minimal credential-free reproduction and leave that issue open.

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_live.py tests/test_role_runs.py tests/test_launch.py tests/test_launch_gate.py tests/test_kinds.py tests/test_runs.py`

# Fix the small engine issue batch in one pull request

**Design:** `docs/decisions/2026-12-17-status-completeness.md`
Branch: `fix/engine-small`. Mode: yolo. Work in this existing assigned worktree.
Whole verification: `bash scripts/test-engine.sh`; `cd engine && uv run ruff check muster tests`; `node --test home/*.test.js`; affected hook contracts.
Read each issue whole (gh issue view N --comments plus body). Captures: /tmp/engine-small-issues/N.json. Each bug requires a test observed failing first, caller audit and same-kind faults in touched code fixed. #585 migration deletion is authorized. One PR; rebase origin/main before merge. Add separate Closes #N lines for fully resolved issues; explain superseded parts with cited decisions in issue comments. No new issues to defer same-kind faults.
Research: follows existing status records, Home musterEntry, launcher delivered early return, core.run BaseException cleanup, relay writer thread, runs.flush loop. Prior art: 2026-12-12-one-run-record-no-cards, 2026-12-13-facts-in-fields, 2026-12-03-merge-conflicts, 2026-12-14-acp-relay. Read current code after merged #762/#764.

## Task 1
**Bound relay output and isolate adapter environment (#611 #618 #617)**
**Exists because:** a nonreading adapter exhausts memory, Orca hooks leak pane identity, relative CODEX_HOME resolves in wrong cwd.
**Model:** sonnet
**Files:** engine/muster/relay.py, engine/tests/test_relay.py, engine/tests/test_relay_live.py, engine/tests/test_kinds_live.py; focused non-live import-time environment tests.
**Interfaces:** send_rpc and cancellation must remain bounded in time, including full queue; all adapter launches use TERMINAL_VARS.
**Steps, test first:** audit send/writer/cancel callers. Reproduce saturation without reader; use bounded stdlib queue and existing failure path, report overflow without deadlocking cancellation. Test then strip ORCA_PANE_KEY, ORCA_AGENT_HOOK_ROOT, ORCA_AGENT_HOOK_PORT. Resolve both REAL_CODEX_HOME reads using os.path.abspath; test relative environment without paid live adapter. Follow fake adapter tests.
**Verify:** `bash scripts/test-engine.sh tests/test_relay.py tests/test_relay_live.py tests/test_kinds_live.py`

## Task 2
**Preserve install identity, signals and startup dialogs (#97 #189 #162 #109)**
**Exists because:** hooks call another install, CLI termination leaves children, startup dialogs appear ended or retry.
**Model:** sonnet
**Files:** engine/muster/config.py, engine/muster/cli.py, engine/muster/launcher.py, engine/muster/multiplexers/herdr_core.py, engine/muster/pipeline.py; their existing tests test_config.py, test_cli.py, test_core.py, test_herdr_core.py, test_launch_herdr_core.py, test_pipeline_steps.py and pipeline walk tests if required.
**Interfaces:** preserve core.muster_cmd argv and delivered ensure no-op; restore signal handlers after cli.main.
**Steps, test first:** audit all callers; test absolute running muster path beating PATH and non-muster argv fallback. Removed muster_cli is superseded by one-run-record-no-cards: comment on #97, do not recreate it. CLI-scoped SIGHUP/SIGTERM raising handler uses core.run BaseException group cleanup; prove with real child. Proven foreground agent without status becomes blocked startup dialog at launch and subsequent observation, never auto-retried; shell must not match. Reuse runs/program proof and pipeline dialog Stop. Delete #109's two unreachable delivered refusals; test delivered ensure stays no-op.
**Verify:** `bash scripts/test-engine.sh tests/test_config.py tests/test_cli.py tests/test_core.py tests/test_herdr_core.py tests/test_launch_herdr_core.py tests/test_pipeline_steps.py`

## Task 3
**Finish relabel and draft handling (#137 #278)**
**Exists because:** archived kept branch blocks relabel, consumed design silently vanishes, archive hides draft location, Home hides or duplicates design-needed issues.
**Model:** sonnet
**Files:** engine/muster/intake.py, engine/muster/adhoc.py, engine/muster/cleanup.py, engine/muster/inbox.py, engine/muster/states.py, engine/muster/status.py for the lasting retained-draft notice; home/model.js, home/load.js, home/adapter.js only if draft content loading requires it; existing tests covering these functions.
**Interfaces:** read home/AGENTS.md; preserve draft rows, closed(text), launch_run and archive contracts.
**Steps, test first:** test kept local branch with archived holder; choose fresh branch with existing naming pattern, no rejected-commit adoption. #137 hold/triage superseded by one-run-record-no-cards: explain in issue comment. Test all three deferring closing-reference examples; repair parser preserving real Closes references. Load uncommitted draft design text through existing loader; feed Issue references into built so draft replaces needed row. Explicit named missing design must fail visibly; audit launch callers. Archive uncommitted plan/design names preserved location; test both #278 cases through actual entry points.
**Verify:** `bash scripts/test-engine.sh tests/test_core.py tests/test_cleanup.py tests/test_cli.py && node --test home/*.test.js`

## Task 4
**Stop ended-PR polling and share flush requests (#259)**
**Exists because:** merged PRs get stale re-review requests and needless remote conflict reads.
**Model:** sonnet
**Files:** engine/muster/runs.py, engine/muster/adhoc.py, engine/muster/conflicts.py, engine/muster/states.py, engine/muster/decisions.py if grouping requires; existing test_sendback.py, test_conflicts.py, test_core.py, test_runs.py, test_github_walk.py, test_flush_concurrency.py, test_outside_push.py and existing signature-only test fakes.
**Interfaces:** preserve reopened PR policy in states.outside; run.closed means ended session, not ended PR.
**Steps, test first:** reproduce merged re-review and repeat conflict reads. Reuse authoritative terminal PR evidence from current records/states.outside to suppress looks; test reopened policy. Read request files once per flush, pass grouped requests to revised instead of per-run for_run_card; update all callers/fakes. Follow sendback.covered and conflicts seen patterns.
**Verify:** `bash scripts/test-engine.sh tests/test_sendback.py tests/test_conflicts.py tests/test_core.py tests/test_flush_concurrency.py`

## Task 5
**Delete completed fact migrations (#585)**
**Exists because:** Jason confirmed new fields on every machine; obsolete words readers must go.
**Model:** sonnet
**Files:** engine/muster/decisions.py, engine/muster/states.py, engine/muster/pipeline.py, engine/muster/runs.py; engine/tests/test_carry_facts.py, engine/tests/test_facts_owned.py, engine/tests/test_flush_concurrency.py.
**Interfaces:** current structured-field readers unchanged.
**Steps, test first:** tighten facts-owned expectations to zero migration readers, observe failure. Delete both carry_facts functions, calls/markers, old_request, old_move, old_reading, old_question, old_move_2, states.old_problem, pipeline.old_steps, old_findings, OLD_BY_ORCH and migration-only helpers/imports. Delete migration tests as explicitly authorized; clean stale monkeypatch names; rg every deleted symbol.
**Verify:** `bash scripts/test-engine.sh tests/test_facts_owned.py tests/test_flush_concurrency.py`

## Task 6
**Implement approved status completeness (#763)**
**Exists because:** unreadable missing row looks like proof no run owns worktree.
**Model:** sonnet
**Files:** engine/AGENTS.md, docs/muster/reference.md, engine/muster/status.py, direct ownership readers relay.py, release.py, conflicts.py, track.py and adhoc.py where audit proves absence authorizes ownership; skills/{start,debug,brainstorm,plan}/SKILL.md; home/model.js and health renderer if required; status, Home and hook/skill contract tests.
**Interfaces:** approved complete and omitted additive fields, exit 0 and readable rows; Home warning with buttons and actions kept as Jason instructed; only skills and engine absence-based ownership consumers stop on explicit false.
**Steps, test first:** read design. Reproduce unreadable and projection failures/disappearance; collect per-read omissions without global state; complete true for complete empty/success, false for partial; archived filtering not an error. Audit every status.records caller and status --json shell reader for ownership inference. Preserve command errors and stop on false before using absence. Home singular/plural health line, recovery removes warning, buttons stay. Follow snapshot/musterEntry tests and #759 reader-success checks.
**Verify:** `bash scripts/test-engine.sh tests/test_status.py && node --test home/*.test.js && bash hooks/back-out.test.sh`

## Task 7
**Bound stalled relay watchers (same-kind #611 audit finding)**
**Exists because:** watch sockets have no write timeout and unbounded duplicate event queues grow when a client stops reading; Jason requires same-kind faults in touched files fixed here.
**Model:** sonnet
**Files:** engine/muster/relay.py, engine/muster/serve.py, engine/tests/test_relay.py, engine/tests/test_serve.py.
**Interfaces:** idle watch stays connected, late watch receives complete replay; healthy watchers and cancel/end remain responsive.
**Steps, test first:** reproduce stalled socket watch with full buffer and event production. Bound live watcher queues; disconnect overflowing watcher without blocking relay lock, no idle read timeout. Take replay snapshot and register live watcher under one lock; replay from watch thread instead of preloading bounded queue. Audit emit, finish and cleanup for nonblocking shutdown and already-removed watchers. Preserve whole-session history; cap duplicate per-client backlog. Test healthy watcher, replay beyond cap, cancel/end after overflow. Bound socket writes through the existing request timeout in relay and forwarding server; idle select loops remain unlimited and healthy final events drain. No config/dependency.
**Verify:** `bash scripts/test-engine.sh tests/test_relay.py tests/test_serve.py`

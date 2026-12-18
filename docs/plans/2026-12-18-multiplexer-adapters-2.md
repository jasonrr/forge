# Preserve Orca checkout and agent identity across relaunch, re-registration and disconnect

**Design:** `docs/decisions/2026-12-18-multiplexer-adapters-2.md`

Branch `feat/multiplexer-adapters-2`. First PR only. Whole verification `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests)`.

Follow docs/learnings.md on Orca version skew and headless titles, docs/decisions/2026-11-12-orca-host.md, 2026-12-16-one-rule-for-a-runs-worktree.md and 2026-12-16-stop-run.md. Preserve existing record formats and other adapters.

## Task 1
**Separate targeted lookup from crash recovery (#91)**

**Exists because:** find matches an unrelated closing terminal by title even with a known pane key.

**Model:** sonnet

**Files:** engine/muster/multiplexers/orca.py, engine/muster/launcher.py, engine/tests/{fake_orca,test_orca,test_launch_orca}.py.

**Interfaces:** Keep pane keys and Full access handles exact. Scope title recovery to the intended checkout before an address is saved.

**Steps, test first:** Revise test_orca stale-key fallback and duplicate-title expectations. Simulate old and new same-title terminals during rapid relaunch, a reused title after exit, and a title matching a handle. Exercise launcher.take_pane and open_tab as well as find. Follow orca.session matching own or recordedPaneKey. A known address never falls back to a name. Exclude positively stale candidates during launch recovery, refuse genuinely ambiguous candidates and preserve headless crash recovery in test_launch_orca. Check close and send cannot reach a replacement.

**Verify:** `bash scripts/test-engine.sh tests/test_orca.py tests/test_launch_orca.py`

## Task 2
**Resolve a changed Orca repo ID from a proven checkout (#89)**

**Exists because:** A re-added clone strands cleanup and makes a running agent appear absent.

**Model:** sonnet

**Files:** engine/muster/{multiplexers/orca,cleanup,launcher,adhoc}.py, engine/tests/{fake_orca,test_cleanup_orca,test_launch_orca,test_orca}.py.

**Interfaces:** Use one Orca resolution rule for recorded and current workspace addresses. Keep other adapters' strict matching.

**Steps, test first:** Extend test_cleanup_orca and test_launch_orca with a changed repo ID, same verified linked checkout and exact live pane. Cover changed branch, recreated checkout, ambiguous clone and another ID change between checks. Follow orca.worktrees and existing Git ownership checks. Resolve the current native address only with matching clone, canonical checkout, branch and available durable ownership evidence. Refuse uncertain ownership or replacement. Apply consistently to targeted reads, launcher workspace comparisons and adhoc reconciliation. Keep cleanup.coding quiet evidence, fingerprints, warnings and locked recheck consistent with the address actually passed to remove_argv. Restart quiet observation on change. Never remove on path alone.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup_orca.py tests/test_launch_orca.py tests/test_orca.py tests/test_cleanup.py`

## Task 3
**Keep hidden or orphaned agents distinct from ended sessions (#665)**

**Exists because:** An incomplete worktree ps result can mark a live session gone and repeated orphan errors flood the log.

**Model:** sonnet

**Files:** engine/muster/{multiplexers/__init__,multiplexers/orca,track,adhoc}.py, engine/tests/{fake_orca,test_orca,test_track_sweep,test_launch_orca}.py.

**Interfaces:** Follow the multiplexer contract for agent and the uncertainty semantics of session. Support raw Full access handles as well as encoded pane keys. Keep readiness separate from presence.

**Steps, test first:** Extend test_track_sweep disappearance and recovery cases with repeated hidden, orphaned, incomplete and recovered observations, real exit and replacement. Keep a known live terminal missing from a partial agent list unknown unless absence is proven. Preserve track.gone state and adhoc reconciliation on uncertainty. Treat expected uncertainty without repeated error logs, retain actionable failures. Preserve PID and start checks, known empty shell launch behavior and existing Stop refusal without incarnation evidence. Document semantics in the contract. Check the live Orca CLI and app versions and distinguish GUI and headless evidence in review. Report unverified behavior honestly.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_orca.py tests/test_launch_orca.py tests/test_track_reply.py`

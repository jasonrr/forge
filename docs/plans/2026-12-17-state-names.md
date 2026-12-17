# State names and checks, with #385 split out

**Design:** `docs/decisions/2026-12-17-stops-states-and-rechecks.md`
Branch: `feat/state-names`
Whole-feature verification: `MUSTER_HOME="$(mktemp -d)" bash scripts/test-engine.sh --basetemp "$(mktemp -d)" && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js && bash hooks/glossary.test.sh`

Jason approved this scope on 2026-12-17: PR #761 fixes only #375 #376 #387 #389 #411. Keep main’s Leave it behavior. Do not implement #385, change its choices, publish issue evidence, or alter redaction. The complete previous head is backed up at remote branch `feat/state-names-with-385` (9a420cd3), without a PR. Leave #385 and #728 open. No access or modifications to `~/.muster`; all tests use an isolated MUSTER_HOME and a private pytest basetemp.

Follows existing `pipeline.load`/`runs.carry_steps`, `states.move`/`finish` and `states.record`/`clear`, Home `runs` normalization, and the real `test_state_walk` fixture patterns. The stored-state kernel excludes Full access, per the approved 2026-12-10 stored-state decision. Unpublished experimental #385 journals are not migrated.

## Task 1
**Remove #385 while retaining the five state fixes**

**Exists because:** the state renames/checks can ship independently of issue publication and its unresolved credential handling.
**Model:** opus
**Files:** affected `engine/muster/` and `engine/tests/` files in the current branch diff; `home/model.js` and existing model/contract tests only if needed for retained state compatibility. No docs edits by the implementation task.
**Interfaces:** work step deciding-merge; completed work step null (stopped stays stopped); progress merged with legacy Home compatibility. Main Leave it choices, root_kind behavior, orchestrator permissions, release outcomes and absent recorded implementation remain. Conflict/deploy-debugger checks and #389’s existing-problem hold cover only the stored-state kernel.
**Steps, test first:**
1. Restore main’s question/carry/golden tests and Leave it choice hunks in the mixed release contract fixture that expect Leave it; run them against the current branch and confirm the intended mismatch. Preserve tests for old steps, busy read previews, ended skipped work after merge, merged status, C/D checks, and holds.
2. Restore main entirely for effects.py, redact.py, orchestrator.py, cli.py, track.py and their #385-only tests/fixtures. In mixed pipeline/decisions/states files retain the renames/migration, generic holds and necessary null-step distinctions; remove Record/Dismiss choices, publication payloads, new issue effects, open-choice upgrade, deferred move/admission, and terminal Stop alterations. Main recorded/unbuilt and main Stop settlement remain.
3. Reconstruct release.py from main behavior plus only #376’s merged progress key and generic #389 holds. Keep main Leave it settlement, old fallback/branch/rollback behavior and no publication replay or admission fields. Keep generic hold checks at actual release/deploy/rollback writes and candidate selection, safe existing-run locking and isolated unrelated read errors; preserve pending journals and unrelated work. Do not keep guards needed only for issue publication.
4. Restore main inbox archive/answer semantics except generic #389 stale/sweep holds, bridge.py stored-state delivery, parent conflicts and cleanup guards. Preserve main’s Full access hook behavior; only the stored-state native delivery path takes the added hold lock. Remove #385-only tests and retain minimal generic regressions (parent conflict, journal-before-PATCH hold, native hook deferral, deploy/cleanup read races).
5. Build #411’s two Not live-to-gone walks through actual main Leave it answers: fallback release.settle_failed, debugger pipeline.act. No Record/Dismiss walk, new fallback move, or optional rollback refactor. Restore main’s #385 NOT_WALKED/known-unbuilt declarations. Keep C/D launch/quiet Restart/Stop/archive/conflict landing and D Fix it build checks, including legitimate D merge/skipped rows. The crash harness registers one function per pair: retain pair-level coverage through every kill point, and test both real answer routes directly without claiming both have separate crash replay.
6. Grep every caller and ensure final diff contains no #385 effect, redaction change, new answer choice, publication replay, or stale recorded implementation. Confirm effects.py and redact.py are identical to main. Do not modify persistent experimental data or add a migration.
**Verify:** `MUSTER_HOME="$(mktemp -d)" bash scripts/test-engine.sh --basetemp "$(mktemp -d)"` (includes generic branch regressions, cleanup/inbox and move crash replay). Retain unenrolled carrier and unreadable candidate/ancestry isolation tests.

## Task 2
**Keep only the reduced work’s records and PR scope**

**Exists because:** the PR must close only the five shipped issues and leave #385’s design/approval separate.
**Model:** sonnet
**Files:** `AGENTS.md`, `GLOSSARY.md`, `docs/muster/reference.md`, `docs/surfaces.md`, `docs/decisions/2026-12-17-stops-states-and-rechecks.md`, `docs/learnings.md`, this plan and the PR body.
**Steps, test first:** restore #385-only documentation to main; retain null steps, merged key, C/D checks and generic hold facts. Replace experimental publication deviations/learnings with the reduced scope and backup reference. Retain the plan until review gate passes, then remove it. PR body has Closes lines for #375 #376 #387 #389 #411 only; no closing reference to #385 or #728. After review, rebase, full tests/lint and green CI, merge #761. Then write a separate #385 design on a new branch and request Jason’s approval; no implementation.
**Verify:** `bash hooks/glossary.test.sh`

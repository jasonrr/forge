# Scope track checks and shorten Home feedback
**Design:** `docs/decisions/2026-12-24-scope-tests.md`
Branch feat/does-it-make-sense-to-have-every-track-r
Verify with bash scripts/ci-scope.test.sh, node --test home/*.test.js and node home/layout-check.mjs --require. Follow docs/learnings/tests.md on focused tasks, off-list rename failures and Home skill contracts. Preserve the December 4 and 11 CI and release decisions.

## Task 1
**Bound Home fault searches and timer waits**
**Exists because:** The walker replays every path even for faults it already found. Timer tests sleep for seconds.
**Model:** sonnet
Files home/states.test.js, home/app.test.js, home/server.test.js. Test first with a small walker probe proving the expected fault stops exploration and a same-name fault with the wrong reason does not. Extend walk's existing until support to match name and reason as needed for deliberate faults, including Start and Track. Preserve full liveness proofs, normal state counts and every assertion. Use node:test mock timers for idle replacement and mockup navigation waits where reliable, retain actual IO. Follow home/docs/lists.md state map and existing fake clocks. Keep default full coverage. Focused PR command in Task 3 omits states.test.js except on relevant state or shared changes.
**Verify:** `node --test home/states.test.js home/app.test.js home/server.test.js`

## Task 2
**Run independent browser checks**
**Exists because:** Chrome serializes the viewport matrix and the long interaction walk.
**Model:** sonnet
Files home/layout-check.mjs, home/docs/design.md. First confirm invalid --part fails with usage, then provide --part layout and --part interactions. Keep no argument running both, --shots and --require. Follow existing PAGES/SIZES and Chrome cleanup. Separate after the width sweep, ensuring fresh interaction fixtures, server and browser state. Avoid duplicate width-independent checks where demonstrably redundant. Preserve all distinct assertions. Run both parts independently and compare with default including shots and a negative assertion per part.
**Verify:** `node home/layout-check.mjs --require --part interactions`

## Task 3
**Scope local review and CI to the change**
**Exists because:** Intermediate pushes currently launch seven jobs and unrelated suites.
**Model:** sonnet
Files AGENTS.md, home/AGENTS.md, .github/workflows/ci.yml, scripts/ci-scope.sh and scripts/ci-scope.test.sh. Test first in scratch git repositories following scripts/publish.test.sh. Use actual PR base to head diff, no rename detection, test unusual paths and missing base (full coverage). Keep cheap standards/glossary checks for every PR. Only a draft adding its own plan in docs/plans gets cheap checks alone. Cover final plan removal, no-plan drafts, ready PRs, docs, Home, engine, shared, cross-component and unknown changes, main and manual full in tests. Follow existing CI checkout and matrix. Run affected component suites for finished changes, including Home contracts for engine fixtures and skills, focused Home Node tests without states.test.js for unrelated Home edits, full state tests on state dependencies, shared changes and main. Parallelize Node and both browser parts from Task 2. Subscribe to opened, synchronize, reopened and ready_for_review. A manual ready with plan still present must run affected checks. Keep ready events in their own concurrency group and skip duplicate suites when the plan is already absent so a normal ready cannot cancel or repeat final checks. Test event wiring, docs/muster/setup.md and docs/surfaces.md install checks, engine/tests/contract/states/rows.json state coverage. Keep all existing main/manual checks, concurrency and release behavior. Keep the local commands documented, define the repo's full local suite by changed components, preserve local-only checks and full fallback. Verify with actionlint and actual PR CI.
**Verify:** `bash scripts/ci-scope.test.sh`

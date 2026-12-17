# End duplicate relay pi questions and retain native defaults

**Design:** `docs/decisions/2026-12-17-relay-turns.md`
Branch: `fix/relay-turns`
Whole feature verify: `node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && node --test home/*.test.js`

## Task 1
**Use one ACP question path in relay pi and preserve Needs you rows**

**Exists because:** answering the duplicate held hook leaves the ACP question open; removing it alone hides the question on covered Full access Home rows.
**Model:** sonnet
**Files:** pi/extensions/track.ts, pi/extensions/track.test.mjs, home/model.js, home/model.test.js, home/relay.test.js. Interfaces: MUSTER_RELAY is the existing relay marker; ctx.ui.select is the native ACP dialog; relayMux.look maps relay registry blocked to an agent with mux relay and explicit track; tracks/group/homeRow draw the row. Read home/AGENTS.md first.
**Steps, test first:** Follow the forge_ask tests in track.test.mjs and covTr covered-run fixtures in model.test.js. Add failing tests showing a relay forge_ask calls select but never sender.hold; exercise answer, closed dialog, interruption and successive questions. Restore the environment in finally and keep terminal/subagent behavior tested. Add failing covered Full access Home row test with a blocked relay and no held request: lane needs, blocked tone, human-needed text. Ensure working/idle after answer leaves that presentation; blocked terminals still do not override covered state; settled/merged/release/unavailable rows retain precedence. Reuse existing relay adapter mapping and ownership filters; no extra request store or correlation protocol. Skip sender.hold only for relay forge_ask. For active Full access Home rows use blocked relay evidence to show needing-human state consistently in group, row tone and text, preserving lifecycle precedence. Audit every caller of changed helpers. Follow ownership design 2026-12-17-relay-chat-wrong-agent.md and docs/learnings.md relay sections: native status is not ownership proof, existing explicit binding chooses the owning agent. #749 was closed after native and ACP read-only startup probes selected the same model; add no default resolver. Do not change engine code or contract live-pass claims.
**Verify:** `node --experimental-strip-types --no-warnings --test pi/extensions/track.test.mjs && node --test home/model.test.js home/relay.test.js`

## Controller clarifications

Use existing covered/runLive/MERGED_RUN/unavailable predicates for lifecycle precedence. Only active covered Full access runs may gain ACP waiting presentation. Exclude stop, unavailable, MERGED_RUN states and merged PRs; retain delivery precedence. Other kinds and blocked terminals remain engine-controlled. Preserve an engine-human state's more specific reason. Test working/quiet, engine-human, settled and merged/releasing/live cases.

Task 1 also verifies late answers and unrelated concurrent tool completion using existing relay tests: unrelated tool completion cannot close a question; answer closes it and late answer is refused. Do not claim synthetic tests as live contract passes. Controller runs full forge tests and hook/standards/glossary checks, reviews, rebases origin/main and waits for final-head CI. Per AGENTS.md, skip the local full engine suite if engine diff is empty; CI runs full engine suite and Ruff. Stop if engine production changes become necessary.

# Track Full access progress independently of automatic skill selection

**Design:** `docs/decisions/2026-12-25-independent-tracking.md`

Branch `feat/design-and-build-a-settings-page-for-for`. Verify with `bash hooks/track.test.sh && bash hooks/session-start.test.sh && bash hooks/multiplexers.test.sh && bash hooks/back-out.test.sh`.

## Task 1
**Separate tracking consent from automatic routing across hooks and setup**

**Exists because:** Full access progress, questions and native bindings disappear when automatic skill selection is off.

**Model:** sonnet

**Files and interfaces:** Add hooks/tracking.sh (bash, no stdout, exit 0 only if tracking enabled). Update hooks/track.sh, hooks/{track,session-start,multiplexers}.test.sh, multiplexers/{herdr,orca,tmux}.md, skills/setup/SKILL.md, skills/README.md, hooks/{README,AGENTS}.md, README.md, engine/AGENTS.md, docs/muster/reference.md, docs/review-lenses.md and docs/decisions/2026-12-09-full-access-engine-record.md. Read folder rules first. Follow 2026-12-03-one-dev-loop-reader and 2026-12-09-full-access-engine-record. Apply harnesses lessons on main and negative markers, multiplexer lessons on verified owners, tests lessons on fake muster first.

**Steps:**
1. Extend scratch tests first. Cover all four pairs, legacy on/off, missing file, malformed tracking, feature branch unable to override main. With routing off and tracking on assert actual fake hook calls, Claude Stop question retry and bound owner reporting. With the opposite pair assert no report or retry but routing context still emitted. Keep missing-card backoff. Replace disabled-marker expectation with immediate off to on on same checkout. Require all three native Track instructions use the helper.
2. In the helper capture the output of bash on sibling dev-loop.sh, refusing errors. Exact tracking: on enables, any malformed or conflicting tracking setting disables. Only absent tracking falls back to the old exact routing: on match. Keep hooks/session-start.sh and pi/extensions/routing.ts unchanged, as both only inject instructions. pi/extensions/track.ts already calls track.sh. Replace both routing checks in track.sh with that helper from the same checkout as before. Remove caching of disabled settings, retain a distinct backoff marker for failed card creation so an old marker cannot suppress a new opt-in. Keep every existing ownership and permission check.
3. Replace routing checks in Herdr TUI, Orca and tmux Track and return instructions with the helper by absolute plugin path, bind on success and release otherwise. Keep desktop and relay identity handling. Update setup for separate consent on new repos and independent edits on existing ones, materializing prior effective tracking before routing changes. Document defaults, both opt-outs, and supersession per AGENTS.md. Leave Settings mockup untouched.

**Verify:** `bash hooks/track.test.sh && bash hooks/session-start.test.sh && bash hooks/multiplexers.test.sh && bash hooks/back-out.test.sh`

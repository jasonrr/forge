# Expose CI fallback, migration and mark ordering gaps

**Design:** `docs/decisions/2026-12-26-audit-install-contracts.md`
Branch `feat/audit-install-contracts`
Verify with `bash scripts/ci-scope.test.sh && bash scripts/renames/builder-model.test.sh && node --test herdr/mods/forge-open/open-mark.test.js`.

## Task 1
**Exercise supported paths independently**

**Exists because:** Five isolated faults passed the existing tests by using fallback, missing inputs or equal-width numbers.
**Model:** sonnet
**Files and interfaces:** scripts/ci-scope.test.sh, scripts/renames/builder-model.test.sh and herdr/mods/forge-open/open-mark.test.js.
**Steps:** Follow the scope test's check and expect. Move push and workflow_dispatch probes to the docs-only commit using main HEAD and preserve missing history separately. Check hooks/track.sh and multiplexers/herdr.md independently for forge home. Before migration try valid repo then invalid path, require exit 2 and cmp unchanged bytes. Exercise both dev-loop.md and tally-dev-loop.md, retaining idempotence, symlink and backup checks. Use marks 9 and 10 in both orders in openMarks and the focus test, preserving first sight. Follow December 24 scope, December 4 rename and December 16 Open agent decisions. Lead repeats disposable faults and records results.
**Verify:** `bash scripts/ci-scope.test.sh && bash scripts/renames/builder-model.test.sh && node --test herdr/mods/forge-open/open-mark.test.js`

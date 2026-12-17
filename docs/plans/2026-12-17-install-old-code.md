# Fix installer paths, interpreters, validation and old Home code

**Design:** `docs/decisions/2026-12-17-install-old-code.md`
Branch: fix/install-old-code
Whole verification: scripts shell suites, python3 scripts/install.test.py, node --test home/*.test.js, bash scripts/test-engine.sh and engine ruff.

## Task 1
**Stable installed Herdr paths (#655)**

**Exists because:** Removing an installation worktree breaks keys and mod links.
**Model:** sonnet
**Files/interfaces:** scripts/install-herdr-mod.sh and scripts/install-herdr-mod.test.sh; persisted mod symlinks and keys.json argv, existing legacy retirement and --watch.
Follow scripts/web-home.sh common git directory resolution and docs/learnings.md forge-keys-web-home. Test first in scratch git main plus linked worktree: install from worktree, remove it, verify keys and both mod links use existing main files. Preserve standalone copied-script fixtures and retire owned old links from the invoking checkout as well as stable checkout. Ignore caller Git environment selecting another repo. Resolve each mod path and the web-home.sh key path independently when its main-checkout main.js or script exists. Keep --watch startup behavior unchanged unless its persistent path needs correction. Include --watch source path where needed. Update existing expectations to stable paths.
**Verify:** `bash scripts/install-herdr-mod.test.sh`

## Task 2
**Downloaded Bash installers (#622)**

**Exists because:** sh forces downloaded Bash programs into a different interpreter mode.
**Model:** sonnet
**Files/interfaces:** scripts/install.py installer(m,url) and scripts/install.test.py Fake Machine tests; all installer() callers retain download-failure semantics.
Write a failing test asserting a successful download runs via bash and a nonzero script exit remains failure. Replace sh with bash once in installer(). Follow existing installer_broken_download_runs_nothing test.
**Verify:** `python3 scripts/install.test.py`

## Task 3
**Busy dry-run is not a validation pass (#624)**

**Exists because:** Both installer validation callers accept 0 and 1 even when no settings were checked.
**Model:** sonnet
**Files/interfaces:** engine/muster/intake.py tick(args), engine/tests/test_core.py, scripts/install.py last_check docstring, scripts/install.test.py. Read engine/AGENTS.md. Tick busy dry-run returns 2 with a clear stderr message; normal busy tick remains 0. Both installer checks reject 2 already.
Extend held-lock test first to assert dry-run returns 2, reports busy/not checked and invokes nothing; normal tick remains 0. Add installer regression assertions covering both settings and final check with the busy output. Trace tick callers and keep timer behavior. Update last_check docstring to cover busy too.
**Verify:** `bash scripts/test-engine.sh tests/test_core.py && python3 scripts/install.test.py`

## Task 4
**Home warns about changed server code (#429)**

**Exists because:** A persistent server otherwise silently runs old imports after a merge.
**Model:** sonnet
**Files/interfaces:** home/server.js, home/page.js if needed, focused home tests and home/AGENTS.md. Read home/AGENTS.md. Follow existing readFileSync, page warning styles and live draw/check patterns. Capture source contents at module startup: recursively enumerate all regular files under home/ except *.test.js and AGENTS.md, plus hooks/dev-loop.sh. Detect additions, removals and changed contents by comparing sorted paths and contents against that baseline; unrelated checkout changes must not warn. Keep the checker injectable for tests. Source removal/read failure must warn too. Include visible escaped warning and launchd/manual restart guidance on Home and Track (including Chat); ensure live digest detects the warning and swaps preserve it without restarting or clearing fields. Keep it inside swapped main content/rail as required by live.js. Use content rather than modification times to avoid false warnings from touch. Guidance says: on the server machine, for launchd run `launchctl kickstart -k gui/$(id -u)/com.forge.home`; for a manually started server, stop and rerun its original command. Do not attempt install-mode detection. No dependency, restart or extra timer.
Test first: unchanged code quiet, content change/deletion warns, unrelated changes quiet, live stream emits changed, Home and Track render guidance. Existing five-second page stream check should deliver warnings to already-open pages. Document restart guidance and behavior in home/AGENTS.md.
**Verify:** `node --test home/*.test.js`

# Pick models and Start work defaults per repo
**Design:** `docs/decisions/2027-01-01-repo-models.md`
Branch feat/settings-features-show-available-models
Verify with node --test home/*.test.js and node home/layout-check.mjs --require.
Follow Dec 3 one-dev-loop-reader, Dec 2 agent models, Dec 17 Home harness model pickers and Dec 25 Home settings decisions. Check menu reachability per docs/learnings/home.md.

## Task 1
**Offer harness model lists in repo setup and editing**

**Exists because:** Add repo omits mappings and existing text fields require exact IDs.
**Model:** sonnet
Files in home/ are model-list.js and its test, server.js, api.test.js and server.test.js, app/settings.js, settings-page.js and its test, layout-check.mjs, AGENTS.md and docs under home/docs.
Test first with fixture commands and route checks. Add GET /api/settings/models?kind= under normal Home access only returning {models: string[]} or a safe error. Use bounded short-lived child commands outside repo cwd, fixed allowlist, no shell or raw stderr. Verified locally: codex app-server stdio initialize then model/list (visible data[].id, follow nextCursor), pi --no-extensions --list-models (provider and model columns), omp models --no-extensions --json (models[].selector). Test unavailable, malformed, total deadline, repeated cursors, cumulative output cap, nonzero exit and partial output. Follow home/api.test.js settings fixtures and server.js settings JSON and app/settings.js mappings, reuse existing repo edits in Add repo and Models & review. Native selects on demand with Harness default, saved values and Custom entry even on failure, Claude names explained. Preserve sandbox fields. Test changing multiple mappings, no stale responses overwriting edits, add and edit review/save, desktop and phone reachability with in-memory layout fixtures. Run node home/layout-check.mjs --require.
**Verify:** `node --test home/model-list.test.js home/api.test.js home/settings-page.test.js`

## Task 2
**Save and apply repo defaults for Full access**

**Exists because:** Machine settings cannot choose a different harness and location for each repo.
**Model:** sonnet
Files in home/ are repo-settings.js, server.js, model.js, load.js, settings.js, settings-page.js, app/{settings,logic,main,views}.js, corresponding tests including assistant.test.js, api.test.js, start.test.js, states.test.js and app.test.js, layout-check.mjs, AGENTS.md and home/docs.
Test first personal and shared round trips, clearing, invalid values, Start API and startFill. Follow repo-settings.js names and choices for start-harness (claude/codex/pi/omp) and start-place (terminal/forge using actual Home keys), blank inherits. Use field and shared controls in Add repo and Models & review with readable preview. Read existing core.devLoop text in server.js startData flow. Apply the same repo defaults to Full access startWork when inputs are omitted (Assistant proposals per home/docs/start.md). Test approval, unavailable refusal and retry without altering offer checks. Preserve explicit launch inputs and Sandboxed. For Full access each remembered explicit browser choice wins independently over repo then machine defaults. Keep unavailable choices blocked pending reselection even for missing kinds, without silently swapping. Test first start, changing only place then changing repo harness, changing only harness, incompatible and removed choices, sandbox and no defaults, repo isolation, repeat fetch and model reset. Exercise both forms in layout-check with in-memory writes and run node home/layout-check.mjs --require.
**Verify:** `node --test home/repo-settings.test.js home/assistant.test.js home/start.test.js home/api.test.js home/settings-page.test.js home/app.test.js`

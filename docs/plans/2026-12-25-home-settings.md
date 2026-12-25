# Configure Forge from Home
**Design:** `docs/decisions/2026-12-25-home-settings.md`

Branch `feat/home-settings`. Verify with `bash scripts/test-engine.sh tests/test_settings.py && node --test home/*.test.js && node home/layout-check.mjs --require`. Use docs/decisions/2026-12-25-home-settings-mockup/settings.html for all fields and copy, excluding the mockup index. Read applicable AGENTS and Home docs. Never touch live configuration or publish fixture changes. Follow docs/learnings/home.md on refresh, clipped menus and error visibility and docs/learnings/harnesses.md on reading main.

## Task 1
**Read and update standalone settings through the engine**

**Exists because:** Home must work before a config exists and cannot import engine code.

**Model:** sonnet

**Files and interfaces:** engine/muster/{cli,configure,settings}.py, engine/tests/test_settings.py and docs/muster/reference.md. Add standalone `muster settings` before load_file like configure. Read JSON via stdin. {} reads. {version,values,check?:true} validates changed keys and saves unless checking. Return JSON {version,values,exists,repos:[{slug,path,base}],user:{login,id}|null} with all effective DEFAULTS, absolute clone paths, nullable base, gh_user for first setup. Errors {error,stale?:true} exit nonzero. No code or secrets. The machine fields are config.DEFAULTS keyed exactly as today.

**Steps:** Test temporary homes first. Follow 2026-12-02-muster-configure. Use config and configure helpers for current values, comment preservation, validation, gh_user. Allow known fields only, handle retired board without rewriting it. Strictly check types, duplicate repos, nested entries, domain and model syntax and required fields including first repo. Validate before any write, reject stale versions including changes during validation, coordinate configure and settings writers via one shared save function with a native lock during final re-read, backup and atomic replacement. Preserve a unique backup and test a second save arriving at publication. Document that unrelated external editors do not honor the lock. Prove preservation of unrelated comments/unknown refusals, multiple bots and repo arrays, no code exposure, check-only, missing settings, invalid input and concurrent edits.

**Verify:** `bash scripts/test-engine.sh tests/test_settings.py tests/test_configure.py`

## Task 2
**Connect local checkouts and publish reviewed settings**

**Exists because:** New and already shared repos need different save paths and no checkout edits may leak into a PR.

**Model:** sonnet

**Files and interfaces:** home/repo-settings.js and home/repo-settings.test.js. Export repoSettings(A,script) with async inspect({path,slug,clone}), clone({slug,path}), read(path), save({path,version,values,share}). inspect resolves a local clone or checks a GitHub slug and unused target path for clone, returning {slug,path,base} (GitHub default). clone does gh repo clone and returns inspected checkout. read returns {version,shared,values} with routing, tracking ('on'/'off'), mode, 'build-with', 'build-model', icon, 'codex-models','pi-models','omp-models' (strings as on disk), lenses (editable lines of Markdown). save accepts partial values and returns {pr?:url,branch?:string}, errors throw Error with plain messages and code STALE on conflicts. A.exec(cmd,args,{cwd,input}), A.home(), script is the absolute hooks/dev-loop.sh. Use node fs for local files. No server changes. Allow hooks/dev-loop.sh and hooks/session-start.test.sh to expose and test the reader-selected source path and ref, default output unchanged. Distinguish PR base (reader ref, often origin/main) from GitHub default and configured base, testing a divergent default.

**Steps:** Start with scratch local git tests and stub gh. Verify actual root, GitHub remote and identity with gh, safe unoccupied destination, handle linked checkout. Match hooks/dev-loop.sh (2026-12-03-one-dev-loop-reader) including legacy names and docs/review-lenses.md priority, tracking per Dec 25. Preserve unknown Markdown, distinguish absent settings from defaults, validate single-line enums and mappings, prevent injection via lenses, symlink writes, overwriting untracked changes and stale main. Ignore personal file and scratch entries locally using Git info/exclude. Publish team changes via gh or git with isolated index, no checkout switch or user staging, no force. Handle failed PR after branch push with recovery link. If tracked settings already exist never shadow them, show pending changes until merged. Verify both paths, failure messages and fixtures including stale versions and other files unchanged.

**Verify:** `node --test home/repo-settings.test.js`

## Task 3
**Serve settings and protect sensitive changes**

**Exists because:** Repo registration, service preferences and release policy need server-owned validation and confirmations.

**Model:** opus

**Files and interfaces:** home/{settings,service-settings,server,page,adapter,load,model,update}.js and related tests, scripts/install-home.sh and test if needed, home/docs/server-and-safety.md. GET /api/settings returns engine Task 1 fields plus {folders:[path],service:{port,allow,name,links,multiplexer,enabled},machine}, with empty state for missing config. GET /api/settings/repo?path= returns Task 2 read for known root. POST /settings accepts URLSearchParams field data holding JSON {action,...} and returns JSON {ok:true,...} or {ok:false,error,stale?}. Actions inspect {path,slug,clone}, add {path,slug,clone,base,values,share,version,approver_login,multiplexer}, repo {path,version,values,share}, general {version,values}, checkout {slug,version,path,base,role_prepare,reviewer_model}, release {slug,version,values}, service {service,previous}. add uses Task 2 values. checkout and release accept unprefixed per-repo strings, blank clears. Return {pr?,path?,location?} as relevant. Record exact contract for UI in home/AGENTS.md. Use Task 1 via A.exec and Task 2 module. No client work here. For a shared file during add, offer to keep it without proposing changes. T2 save must preserve existing choices unless edited explicitly. Never expose raw config or secret values in errors.

**Steps:** Test routes with fakes first. Reuse Home server gate, JSON responses, restart controls, force discovery and invalidate caches after save. Limit writes to allowlisted fields per action. Resolve GitHub account IDs for approver/bots. Validate slug, clone, branch, paths, enum and command inputs on server. Register clone and first config together, report partial outcomes truthfully, support local Forge settings if engine absent. Scope edits to named repo only. Protect release changes using a short-lived in-memory pending form referenced by an opaque id, scriptless release-origin GET review and POST checkCode only, revalidate scope/version and display every change. No code on app origin, no weakening CSP. Guard against bypass through base/clone changes on deploying repos. Follow Dec 23 release-return and Dec 18 client. Include scripts/install.py and scripts/install.test.py for preservation across installer reruns if needed. For installed Home reuse launchd installation and Tailscale Serve with confirmed restart, validate ports, links and access, preserve other service settings and handle failures. Test via injected commands only. Show disabled reason on manual servers. Test tampering, missing config, cache refresh, cross-origin refusal, stale edits, first setup, scoped changes, protected saves, service changes, restart failures. Follow Dec 23 Home update: launchd kills children at bootout. Re-read the native plist on launch if using kickstart, keep both Tailscale forwards in sync without overwriting unrelated services.

**Verify:** `node --test home/settings.test.js home/server.test.js`

## Task 4
**Build the responsive Settings page and check the complete user journey**

**Exists because:** Every approved setting must be understandable and editable in Home without commands.

**Model:** opus

**Files and interfaces:** home/app/{settings,main,views,logic,icons}.js, home/{settings-page,page,server,model,update,load,layout-check}.js or .mjs as appropriate, home tests, fixtures, docs, README and AGENTS. Use Task 3 API contract in home/AGENTS.md. No additional dependencies. Follow approved mockup, home/docs/design.md and keys.md, Dec 24 filter decision and existing Preact/htm shell.

**Steps:** Write test first. Make Settings reachable on desktop, slim rail and phone. Render all 19 previews as real interactions including General settings, bots, mappings, paths, sandbox, browser theme, Home service, each repo tab, independent tracking/routing, lenses, GitHub and local setup, reviews, protected handoff, stale conflict resolution, pending PRs, errors and success to Start work. Use distinct explanations for each choice. Never present internal engine names in UI copy including existing warnings, offline and release errors. Keep user text intact. Preserve drafts on errors, guard unsaved navigation, label inputs, test keyboard, light/dark and mobile. Exercise actual browser on seeded server using scratch fixtures and stub external writes. Verify no overflow and working controls, inspect screenshots, update docs. Hand off a repeatable local preview for human review. No merge.

**Verify:** `node --test home/settings-page.test.js home/app.test.js && node home/layout-check.mjs --require`

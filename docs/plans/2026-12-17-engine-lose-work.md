# Preserve engine work

**Design:** `docs/decisions/2026-12-17-engine-lose-work.md`
Branch: `fix/engine-lose-work`; mode: yolo.
Whole verification: `bash scripts/test-engine.sh`; lint: `cd engine && uv run ruff check muster tests`.
Jason approved this design through dispatcher t3zk on 2026-12-17. Read AGENTS.md and engine/AGENTS.md. Each fix requires observed failing regression tests before production edits. Read original issues and comments; audit all callers and same-kind faults in touched files. No attribution in commits. Explicit git add paths only.

## Task 1
**Preserve configuration settings (#257)**

**Exists because:** configure loses comments and unknown model names, defaults to an incompatible model after kind changes and crashes on malformed untouched settings.
**Model:** sonnet
**Files:** engine/muster/configure.py, engine/muster/config.py, engine/tests/test_configure.py, engine/tests/test_config.py as needed.
**Interfaces:** retain apply, with_names, problem, ask_all and main signatures. Follow existing tomlkit use and test_configure's fake questioner; 2026-12-02-muster-configure.md promises preservation.
**Steps, test first:** Read #257 and originals #213–216 with comments. Regress comments inside changed arrays, changed agent_kind's model default, unknown per-agent names during known-name updates, and clone_root=5 with implicit repo paths. Preserve array trivia with tomlkit, retain unknown names, blank model default only on kind change, and validate types at the existing boundary before defaults crash. Preserve first-run configure with incomplete settings and Save anyway for semantically invalid but correctly typed settings. Add tests before fixing same-kind faults. Commit explicit paths.
**Verify:** `bash scripts/test-engine.sh tests/test_configure.py tests/test_config.py`

## Task 2
**Preserve live work and dry-run clocks in cleanup (#90 #92 #93)**

**Exists because:** cleanup overlooks outside cwd processes, modifies clocks in dry runs and settles using the globally configured multiplexer.
**Model:** sonnet
**Files:** engine/muster/cleanup.py, engine/muster/multiplexers/herdr_core.py, herdr.py and orca.py in that same folder if sharing process scans; engine/tests/test_cleanup.py, test_cleanup_herdr_core.py, test_cleanup_orca.py, test_herdr_core.py, test_cleanup_walk.py and test_cleanup's helper fixtures as needed.
**Interfaces:** keep run_once, vanished and quiet contracts. Follow Orca cwd_pids/process-tree behavior and existing run-multiplexer resolution. No new cleanup policy. Follow 2026-12-11-ask-git-before-ending-terminals-for-removal.md and 2026-12-16-one-rule-for-a-runs-worktree.md.
**Steps, test first:** Read each issue with comments. Test that dry runs leave old state bytes unchanged and create no file; vanished uses the run's multiplexer after configuration changes; processes outside known terminal trees block quiet even with no terminals, including descendant cwd folders. Failed cwd evidence is NotReady. Reuse Orca's existing scan, exempt known terminal trees already judged by existing logic, preserve all existing busy evidence. Audit default herdr's equivalent blind spot and fix same-kind fault. Do not change removal ordering or worktree hold semantics. Commit explicit paths.
**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_cleanup_herdr_core.py tests/test_cleanup_orca.py tests/test_herdr_core.py tests/test_cleanup_walk.py`

## Task 3
**Publish documents without replacing live edits (#262)**

**Exists because:** unsafe reads hang or escape the clone, Unicode errors recur on flush, and overwrite/finally publication loses edits on process death.
**Model:** opus
**Files:** engine/muster/adhoc.py, pipeline.py, publish.py; engine/tests/test_pipeline_runs.py, test_pipeline_design.py, test_pipeline_branch.py, test_pipeline_text.py, test_roles.py, test_role_runs.py, test_publish.py as needed.
**Interfaces:** retain launch_run, read_design, commit_plan and record contracts. Follow pipeline._read_file and publish.git_of/repo_only_env/guard/refuse_merged. 2026-11-29-handoff-fixes.md requires launch-text initial commits and session edits in task review; docs/learnings.md forbids following agent links when reading text for humans.
**Steps, test first:** Read #262 and #102/#103/#123 with comments and all callers. Regress FIFO, final/parent links, outside-clone plan/design, invalid UTF-8, and interrupted initial publication preserving exact live bytes, including symlink replacements. Launch refuses before cards; bug-report shell-relative behavior stays explicit. Use a temporary native Git index initialized from HEAD; stage launch copies as blobs without replacing live paths, then use existing guarded publication. Scope alternate index explicitly to relevant Git calls, never global os.environ or gh. For retry detection, identify this run’s initial document commit by a native Git commit-message body line `Muster-Plan: <card>` and verify its included paths, regular modes and launch blob entries. Search only branch ancestry. An exact matching snapshot without this run marker is not proof. Once found, only push/relink rather than staging the documents again. This is metadata on the existing commit, not a second store. Handle an empty included set without creating a meaningless marker commit. Do not use ahead alone or HEAD alone as proof. Test commit-before-push followed by a later commit changing those documents, and a pre-existing unrelated ahead commit, including a historical launch-text snapshot that predates this run. Use Git history rather than a new durable marker. Preserve unrelated normal-index staged work and leave its document entries consistent with the new HEAD without reading live files. Cover ignored files, missing files, existing ahead commits, retry and actual Git behavior (pipeline mocks alone are insufficient). Route invalid live document text to existing human-blocking path. No journal/new durable state. Stop for Jason if temporary-index integration needs a different design. Commit explicit paths.
**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_runs.py tests/test_pipeline_design.py tests/test_pipeline_branch.py tests/test_pipeline_text.py tests/test_roles.py tests/test_role_runs.py tests/test_publish.py`

## Task 4
**Measure Claude writable-path replacement (#113)**

**Exists because:** srt refusal does not prove native Claude Edit/Write refusal at a new role session.
**Model:** sonnet
**Files:** engine/muster/adhoc.py; engine/tests/test_role_runs.py, test_role_sandbox.py, test_roles_live.py only if the probe demonstrates a fix; docs/decisions/2026-12-17-engine-lose-work.md for proof.
**Interfaces:** actual claude.role_settings and sandbox.profile in isolated temporary folders. Follow 2026-12-03-claude-shared-sandbox-profile.md and role live tests.
**Steps, test first:** Read #113 with comments. Before fixing, swap writable cache for a link to another isolated folder; start real Claude with generated role settings, dontAsk and role tools, attempt Bash and native Edit/Write, inspect target bytes. Repeat cache/tmp and scratch with fresh isolated case folders/sessions. Generate a contract naming only the case worktree/cache/scratch, writes cache and scratch, locked worktree, no network, tools Bash/Read/Write/Edit; use claude.role_settings. Inspect claude --help and use its print mode with generated settings and dontAsk, never bypass permissions. Include a regular writable folder control; explicitly request Bash, Write and Edit attempts. Capture tool-result output, not just model conclusions. Record command, tool results and versions. If all refuse, close issue with that proof and no guard. If a write succeeds, write failing role_prepare tests, then refuse linked writable paths at shared role_prepare before mkdir/settings/prepare for every kind. Cover every exposed writable folder, rerun live proof. If authentication/service availability prevents proof, report blocked rather than close. No speculative wall change. Commit explicit paths.
**Verify:** `bash scripts/test-engine.sh tests/test_role_runs.py tests/test_role_sandbox.py`

# Give Home a general assistant and a coordinator chat for each Sandboxed run

**Design:** `docs/decisions/2026-12-25-forge-assistant.md`

Branch `feat/no-chat-or-messaging-is-avilable-for-a-s`. Whole feature check: `bash scripts/test-engine.sh && python3 scripts/install.test.py && node --test home/*.test.js && node home/layout-check.mjs --require`.
Follow the decisions linked by the design, browser-terminal-install-step (#985), and docs/learnings subjects relay (session ownership), sandbox (trusted clone), releases-and-github (installer checks) and home (stale writes). No automatic approval or new login service. Use the tested native ACP flags, prove with offline fixtures. Read AGENTS.md for each area.

## Task 1
**Install and configure the private assistant**
**Exists because:** A user's coding agent may have personal credentials and no native ACP.
**Model:** opus
**Files:** scripts/install.py, scripts/install.test.py, engine/muster/{config,settings,configure}.py and corresponding tests, home/{settings,app/settings}.js and settings tests, setup docs.
**Interfaces:** config.toml assistant_enabled bool (absent false), assistant_model string provider/model, assistant_access string list of runs, github, tests, browser, web. Binary at config.home()/assistant/bin/pi, private PI_CODING_AGENT_DIR config.home()/assistant/agent. Settings never read or send secrets. Follow installer terminal Part and machineFields.
**Steps, test first:** Cover missing, existing, unsupported, declined, checksum failure and settings roundtrip. Default offer enabled on Darwin arm64. Pin official pi-bolt-v1.7.2 pi-bolt-darwin-arm64.tar.xz SHA256 e1513c66b9900cfdff4791bf5a8b469f8ae14612a03d4906e11c4d3f4e52d3c9. Keep release assets intact, isolate login, guide provider and model selection, verify private provider login and permissions before enabling, test interrupted upgrades and recovery, honor noninteractive checks and preserve previous install if unavailable. Use existing setup and Home general settings with model and access, fail closed on malformed input. Existing installs without config keep working. Show recovery guidance.
**Verify:** `python3 scripts/install.test.py && node --test home/settings-page.test.js && bash scripts/test-engine.sh tests/test_assistant_settings.py`

## Task 2
**Resume isolated conversations through the relay**
**Exists because:** Current sessions require a worktree and can replace a worker.
**Model:** opus
**Files:** engine/muster/{relay,serve,cli,assistant}.py, engine/tests/test_assistant.py, relay tests and packaging as needed.
**Interfaces:** muster assistant open <general|run_card> returns JSON with id on success and clear refusal otherwise. assistant.open_chat(scope) returns dict with ok and id or why. Registry identifies assistant scope separately. Provide assistant.info(scope) and muster assistant info <scope> for Home availability without starting. Use config assistant_enabled, assistant_model, assistant_access and private binary and agent paths from setup. Stable assistant id, reuse relay send/watch/cancel, prevent other relay mutations, isolate registry from ordinary listings/cleanup. Load sibling assistant.js extension when present for Task 3.
**Steps, test first:** Prove invalid and Full access scopes refused, general and two run chats distinct, concurrent opens yield one relay, clean cwd and env even after restart, no inherited credentials, restored native history, errors and blank session recovery. Follow serve.launch and Relay.open_session with mode auto, explicit --mode acp --no-builtin-tools -ne --no-mcp -nc -ns -np, dedicated private cwd per scope outside repos. No fallback to unrestricted pi. Ensure configured model and isolated credentials, disable implicit commands and unrelated project loading. Use existing idle lifecycle or allow idle exit without losing history. Detect changes and keep old configuration from authorizing tools. Provide trusted scope to extension via environment. Document interface.
**Verify:** `bash scripts/test-engine.sh tests/test_assistant.py`

## Task 3
**Give the assistant scoped tools and wake it for due reviews**
**Exists because:** Messages alone cannot inspect issues, run tests or perform a review when nobody has Home open.
**Model:** opus
**Files:** engine/muster/assistant*.py and assistant.js, cli.py, runs.py, progress.py, states.py, pyproject.toml, engine/tests/test_assistant_tools.py and affected tests, docs/muster.
**Interfaces:** Task 2 assistant.open_chat(scope), relay send/watch and clean launch env. Register only custom extension tools, invoking a trusted host handler which checks current config and scope on every action. Use existing muster commands. No arbitrary host shell or decision answer. Use the approved model, config paths and assistant_access names runs, github, tests, browser, web.
**Steps, test first:** Exercise access revocation, isolation, sample successful and blocked tool calls, repeated flush and interrupted/new-head reviews. Read run facts and connected issues/PR evidence on demand. Deliver explicit user instructions once via track.message with acceptance/refusal/uncertainty. Keep untrusted worker text from authorizing action. Run requested tests on a disposable repo snapshot using existing sandbox and bounded output, browser checks in separate profile and public web lookup when enabled. Report unavailable checks clearly. Do not start a run. After flush locks, inspect inbox.reviews build entries only. Wake the right chat once per outstanding review while active, resume after restart, skip disabled or busy sessions, show waiting vs active vs failure. Probe a changed head between review and write, relying on the existing recommendation lock and merge checks. Recheck exact PR/head/cycle before recording via decisions.recommend with review, summary and activation, respect existing merge rules. Avoid blocking the sweep and silently looping failed reviews. Prove extension is packaged, and probe native ACP with local fixture if available.
**Verify:** `bash scripts/test-engine.sh tests/test_assistant_tools.py tests/test_assistant.py`

## Task 4
**Integrate Assistant and Sandboxed Chat into Home**
**Exists because:** Home still shows no live chat after workers finish.
**Model:** opus
**Files:** home server.js, relay.js, model.js, load.js, page.js, app modules, fake.js, layout-check.mjs, tests including assistant.test.js, Home docs.
**Interfaces:** muster assistant info/open general or run card, relay watch/send/cancel with server-resolved id, assistant config from settings. Follow server chatOf, POST origin and lock checks and app chat rendering.
**Steps, test first:** Test general and per-run routing, identity checks on stale streams across switches and stale or spoofed posts, unavailable config and Full access unchanged. Implement approved mockups including fourth desktop and mobile view after Done this week, separate Start work, 18px footer icons aligned, general chat without repo, run Chat even when worker gone, review links to existing decision, settings and test results. Keep filters and list keyboard handling out of chat. Reuse chat transcript, compose, stream and errors. No write on GET, no trusting client scope, no assistant mutation of worker relay. Exercise real seeded browser interactions on desktop and phone including disabled state, reconnect and switching conversations. Update tests and docs.
**Verify:** `node --test home/assistant.test.js home/app.test.js && node home/layout-check.mjs --require`

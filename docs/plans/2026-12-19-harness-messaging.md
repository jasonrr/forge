# Prove which harnesses can deliver reports to the original conversation

**Design:** `docs/decisions/2026-12-19-harness-messaging.md`

Branch `feat/harness-messaging`. Evidence-only spike. Whole verification `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js && bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh`. Run offline with live switches unset. Read engine/AGENTS.md. Use cd engine && uv sync if needed. No edits to #804 or product behavior. Tasks 1–6 cover the approved spike. Task 7 uses the same probes to answer the Web Home follow-up, keeping UI and implementation in #338.

**Instructions included verbatim with each task**

Follow docs/decisions/2026-12-19-harness-messaging.md, the 2026-12-14 ACP relay, 2026-12-17 terminal chat and relay chat wrong agent, 2026-12-18 multiplexer adapters 2 decisions and docs/learnings.md on #797, #799 and #805. Place reproducible steps and versioned sanitized observations under engine/tests/contract/messaging/. Use test_messaging_gate.py for offline validation. Keep manual native steps in README.md when scripting would require a new bridge. Automate only repeatable checks in test_messaging_live.py, opt-in via MESSAGING_LIVE=1 bash scripts/test-engine.sh -s tests/test_messaging_live.py. Default collection must make no host contact. No new daemon, dependencies, transport, runtime store, credentials workflow or global settings. No blanket grants. Exception to all instructions to use the pinned launcher: never run its Codex launch, which hardcodes approval and sandbox bypass and cannot select daemon mode. Record that helper route as blocked (not-run, precise reason). Exercise normal Codex and --no-daemon independently by direct argv in scratch tmux with ordinary approvals, including mixed and external cases. Never label this an #804 standalone pass. Do not patch or impersonate the helper. Check other launch arguments before use.

Run the actual probes separately from Verify. Use local disposable sessions, unique checkouts, isolated hosts and only synthetic data. Reject targets outside the scratch run. Pre-register cleanup for every resource, bound waits (150 seconds per turn, following test_relay_live.py) and verify teardown on failure or interruption. Never stop shared services. Use existing logins safely, redact IDs, paths, prompts and secrets from saved evidence and failures. Follow tests/live_helpers.py observe_cleanup and stage_credentials. Ask the operator through the question dialog for real approval interactions, never answer on their behalf. Complete independent cases while waiting. Record pass, fail or not-run separately by direction and operation. A missing prerequisite needs a concrete reason, an attempted unsupported operation is a failure. No wholesale not-run completion. Report outstanding human-dependent cases as blocked. Summarize counts, exact commands and remaining limitations after each task.

Interactive cases for every viable route: prove the sender can target exactly one scratch recipient among two same-kind sessions. Send the skills/plan/SKILL.md report for done, blocked and failed with unique slugs. Also run blocked→done and blocked→failed with one slug per sequence. Require a distinct receipt and reply for each outcome in order, final status retained, no third delivery. Use (slug, outcome) for duplicate detection. Test idle after control returns, busy (acknowledge once after the current turn), an open approval with unchanged draft and selection then automatic receipt after normal operator resolution, same-pane replacement with no successor delivery, and lost sender acknowledgement after acceptance with no retry. Compare short and long multiline payloads byte for byte. Test interrupt separately on a working turn, never on a dialog. Use independent native session events or transcripts plus a distinct response. Record sender acceptance, queue, receipt, turn start and completion separately. Never count echo, notification, status or transport success alone. No terminal input for delivery, polling to wake an agent, manual wake-up or replay. Stop a self-failing control after two live failures. Use git show of #804 at 3e8467421992afe685e16d41945ed86278e388ad for read-only extraction of the standalone helper and fixture reference. No dependency on a sibling worktree.

Evidence rules for every task. Use one row per (host, transport, sender kind and mode, recipient kind and mode, operation, scenario, slug, outcome being reported) with versions and result. Use synthetic aliases only. For normal delivery require ordered send, matching inbound event, then one assistant reply ACK-<reversed-slug>-<outcome>. Distinguish any transport acceptance from the inbound event. Use an unguessable random suffix absent from the initial dispatcher instructions. Keep reports one line. Separately send a short two-line message and 4096 ASCII characters including line breaks with a unique token and compare received bytes by digest. Observe to turn completion plus 10 seconds for duplicate or successor delivery, recording the window. For refusal require explicit rejection and zero receipt on either session. A timeout alone is inconclusive. For interrupt require original active turn, cancellation event, then idle without affecting another turn. For caller capture require exit and verified result. Missing prerequisites are not-run, failed expectations or inconclusive attempts fail with the reason. Skip inapplicable scenarios explicitly. No fabricated evidence.

Use temporary homes with absolute executable paths or a PATH containing the installed binaries. Use the repo's existing safe test login patterns only, never copy a real home or expose the user's sessions to the probes. If identity cannot be isolated, record why. Use a scratch-only marker file created by the test controller after the intended state is observed to release a test-only worker barrier (bounded wait, never wake the recipient). Simulate lost acknowledgement by discarding the real send result at the sender boundary, then reconstruct delivery solely from recipient events. No resends.

## Task 1
**Prove a standalone tmux return and define its evidence**

**Exists because:** A signal or an accepted send can leave the dispatcher unaware of the outcome.

**Model:** sonnet

**Files:** engine/tests/contract/messaging/{gate.json,README.md}, engine/tests/{test_messaging_gate,test_messaging_live}.py.

**Interfaces:** Follow engine/tests/test_{chat,launch}_gate.py, tests/live_helpers.py and tests/test_tmux_live.py make_server at #804. Use only the external helper CLI from that PR for standalone launch, passed by absolute path via MESSAGING_TMUX_HELPER. Export with `git show 3e8467421992afe685e16d41945ed86278e388ad:multiplexers/tmux.py` from the Forge root to a fresh temporary file outside the checkout. Check revision and record it. Engine never imports Forge.

**Steps, test first:** Reject echo, missing or wrong recipient, duplicates, late replacement, reordered and missing events, false acceptance, leaked canaries and incomplete cleanup in offline tests. Use one JSON list of observations. Require case, sender and receiver kind/mode/version, host/version, transport, operation, outcome, sanitized reason, cleanup and ordered events. Use per-case aliases for session and process, a generated slug and SHA-256 of synthetic text. A delivery pass requires matching original recipient, exact content, and one distinct assistant acknowledgement derived from the slug that is absent from input. Keep independent results for other operations. Provide the reusable case procedure in README.md including the exact report shape copied from skills/plan/SKILL.md and safe reproduction commands.

First attempt a real Claude Code dispatcher and worker using ListAgents and SendMessage addressed to the exact session ID. Start a private tmux server with -S under a fresh temporary directory and -f /dev/null. Use the helper's detect <kind> <dispatcher-agent-pid> from the dispatcher, launch <socket> <absolute-checkout> <kind> <model-or-empty> <brief> and observe <address-json> as separate argv via python3. Observe checks process and pane only. Bind the original session independently via provider events. Never use its send command. A controller may reproduce the skill's launch once with the verified dispatcher address. Separately verify the real dispatcher can supply that address and initiate the launch before calling it a standalone pass. Hold worker at a test barrier until dispatcher has returned control. Release without interacting with recipient. Compare default-to-default with default-to-explicit-inbound-hold on a separate recipient, using only disposable session settings. Record actual modes. Check differing permission policies without changing global defaults. Record held, refused and expired messages. Idle notifications alone fail. Apply the full interactive cases in the shared instructions. A failed transport is a valid finding. Continue independent probes.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py tests/test_messaging_live.py tests/test_chat_gate.py tests/test_launch_gate.py`

## Task 2
**Test Codex, pi and omp returns from separate tmux sessions**

**Exists because:** A daemonless thread, a local extension callback and a peer on another process have different reachability.

**Model:** sonnet

**Files:** engine/tests/contract/messaging/{gate.json,README.md}, engine/tests/{test_messaging_gate,test_messaging_live}.py.

**Interfaces:** Follow engine/muster/track.py reply_to, engine/muster/chat.py session readers, pi/extensions/track.ts sendUserMessage and the T1 procedure in contract/messaging/README.md. Use the same pinned helper and private server setup for every standalone claim.

**Steps, test first:** Add failing coverage checks for each interactive harness and separate Codex shared-server and --no-daemon recipients. Check codex queue --help and installed server options. Probe codex queue against the original UUID and exact server endpoint. Check idle consumption without --resume first. Never resume a real thread or count a new process as original delivery. For pi test followUp and triggerTurn locally as controls via a scratch pi -e extension following the installed extensions.md, never modify installed extensions, then look for an existing external route with the installed extension. Never use steer to answer a dialog or add a custom transport. For omp use the installed version of packages/coding-agent/src/irc/{mesh-protocol,mesh-link}.ts and task/settings.ts as references for peer discovery. Check task.crossInstance and the existing daemon's agents module. Bind agent://<pid> to the correct start and session, refuse stale targets. Avoid changes to daemon or global settings. Test full interactive cases on viable paths. Where the pinned helper cannot establish ownership, record that separately from independent harness tests. No standalone pass without the helper and real worker.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py tests/test_messaging_live.py tests/test_chat_gate.py tests/test_track_reply.py`

## Task 3
**Measure one-shot workers in both directions**

**Exists because:** A final result can reach the caller even if the worker cannot receive a later message.

**Model:** sonnet

**Files:** engine/tests/contract/messaging/{gate.json,README.md}, engine/tests/{test_messaging_gate,test_messaging_live}.py.

**Interfaces:** Follow engine/tests/test_kinds_live.py print_mode, engine/muster/pi_events.ts input vs before_agent_start, and test_launch_gate.py ordered evidence.

**Steps, test first:** Require four separate results per kind for outbound report before exit, inbound while alive, caller capture after exit and refusal after exit. Run claude -p (also compare bare mode), codex exec, pi -p and omp -p with disposable sessions. Use a same-kind live peer as inbound sender. Expect a single JSON result containing the unique slug and done outcome plus exit zero. On cancellation require nonzero exit or signal and no completion credit. Apply the shared long payload and identity checks where supported. Hold a harmless turn open at a controlled barrier for inbound tests. Test Claude permission holds, Codex embedded server isolation, pi extension availability and omp print-mode peer visibility. Test outbound to a persistent same-kind interactive recipient. Have the owning caller retain a synthetic structured result and exit status across normal exit and forced interruption. Reject partial or malformed output as completion. Test a late message only against an isolated stale address with no automatic resume. Never equate collected stdout with a pushed report.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py tests/test_messaging_live.py tests/test_kinds_live.py tests/test_launch_gate.py`

## Task 4
**Exercise persistent headless conversations**

**Exists because:** A controller owning an RPC stream may be the only caller that can initiate a turn.

**Model:** sonnet

**Files:** engine/tests/contract/messaging/{gate.json,README.md}, engine/tests/{test_messaging_gate,test_messaging_live}.py.

**Interfaces:** Follow engine/tests/test_relay_live.py Live and run_kind for lifecycle and engine/muster/multiplexers/relay.py for ACP controls. Use installed provider SDK or documented protocol clients, with independent evidence for each.

**Steps, test first:** Fail offline checks if controller input, external peer delivery or ACP are conflated. Use a single live Claude Agent SDK conversation, Codex App Server thread, pi RPC and omp RPC session respectively across two turns. Confirm stable session identity, distinguish ordinary prompt, follow-up while busy, interrupt and recovery after a client-only disconnect while retaining the server process and original thread ID. Where stdio closure terminates the process, record that limitation and test a later fresh session as replacement, never as reconnect. Apply shared busy, idle, lost-ack and replacement cases to persistent routes. Test external worker return to the same idle session separately from controller requests. Probe outbound to an interactive peer. Run existing RELAY_LIVE=1 checks separately for ACP as a baseline using bash scripts/test-engine.sh --tb=no tests/test_relay_live.py with stdout and stderr suppressed and only case status retained. Use existing relay.call or CLI only for relay interaction. No server left running. Do not install a missing SDK or infer its result from ACP.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py tests/test_messaging_live.py tests/test_relay_gate.py tests/test_relay_live.py tests/test_multiplexer_relay.py`

## Task 5
**Check all directed mixed-harness returns**

**Exists because:** A recipient can expose a public CLI even when the reverse route requires a private peer tool.

**Model:** sonnet

**Files:** engine/tests/contract/messaging/{gate.json,README.md}, engine/tests/{test_messaging_gate,test_messaging_live}.py.

**Interfaces:** Follow engine/tests/test_chat_gate.py explicit pair coverage and the standalone case procedure in contract/messaging/README.md. Use the exact recipient modes and mechanisms established in the interactive tasks.

**Steps, test first:** Fail on a missing direction or a reversed duplicate. Cover all twelve ordered pairs of different interactive kinds from claude, codex, pi and omp on scratch tmux, separating both Codex receiver configurations (15 configurations total, shared-server Codex as sender). Use a real worker as sender through the recipient's documented interface. A test driver injecting on behalf of the worker proves only controller access. For unavailable routes record the exact missing prerequisite. For viable routes run the interactive cases. Record one-shot or persistent mixed paths separately if exercised, never generalize interactive results.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py tests/test_messaging_live.py tests/test_chat_gate.py`

## Task 6
**Reproduce Orca and Herdr failures**

**Exists because:** A delayed start, an unsubmitted draft and a lost receipt require different remedies.

**Model:** sonnet

**Files:** engine/tests/contract/messaging/{gate.json,README.md}, engine/tests/{test_messaging_gate,test_messaging_live}.py, engine/tests/{test_orca_live,test_herdr_live}.py and engine/tests/live_helpers.py if needed, docs/decisions/2026-12-19-harness-messaging.md.

**Interfaces:** Follow test_orca_live.py test_live_adapter_prompt_hooks, test_herdr_live.py test_interactive_launch, engine/muster/launcher.py first_prompt_session and delivered, and docs/learnings.md on #805. Preserve existing launch and chat gates.

**Steps, test first:** Reject treating a buffered draft or manual submit as automatic delivery and a stalled wait as proof of non-delivery. For #104 compare short Codex text, 999 and 1001 ASCII characters measured on the final transmitted payload and the actual startup envelope in separate fresh terminals under the same model, role and settings. Add an opt-in MESSAGING_LIVE=1 parameterized observation-only test using the existing Orca fixture. Leave existing interactive recovery tests intact. Never prompt for Enter on buffered text in the automatic cases. Capture safe receipt stages, enteredAt or withheldFor if available and matching hook evidence. Compare a short file reference and native initial argument using synthetic text only. For plain pi compare worktree ps and terminal wait --for tui-idle with first verified ownership and later matching hooks. For #105 compare native, plain and wrapped omp on a named isolated Herdr TUI server, native wait and session-bound hook evidence. Use ORCA_LIVE=1 or HERDR_LIVE=1 separately with LIVE_OBSERVE=1 and bash scripts/test-engine.sh -s on the named test functions and specific cases only. Honor their KINDS_LIVE_MODEL_* settings. Keep secrets out of failed assertions.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py tests/test_messaging_live.py tests/test_launch_gate.py tests/test_chat_gate.py tests/test_orca_live.py tests/test_herdr_live.py tests/test_startup_prompt.py`

## Task 7
**Check whether Web Home can own an interactive session from outside tmux**

**Exists because:** A worker reporting to another agent does not prove a web server can start, address and continue a conversation.

**Model:** sonnet

**Files:** engine/tests/contract/messaging/{gate.json,README.md}, engine/tests/{test_messaging_gate,test_messaging_live}.py, docs/decisions/2026-12-19-harness-messaging.md.

**Interfaces:** Read home/AGENTS.md, home/server.js multiplexer selection (herdr-app or relay only), home/adapter.js openAgent, home/{herdr-app,relay}.js open and home/load.js, plus engine/muster/{track,chat}.py reply and session readers. Keep this a capability check for #338. No changes to Home or production adapters. Preserve home/relay.js exclusion of Codex while hooks-fire fails.

**Steps, test first:** Require distinct evidence for agent-to-agent and external-controller routes. Run the Home adapter tests for existing local launch behavior. From a clean scratch caller outside tmux with terminal and relay selectors unset, use the pinned helper's launch on a disposable socket with the same absolute folder, executable, model and initial task as a Home open where representable. Check home/herdr-app.js argv separately via direct scratch launches including Codex --no-daemon and pi --provider with --model. Record unsupported flags as helper limitations. For each kind, capture the actual address and session identity. Read the first answer, discard the caller connection and in-memory session objects, then use a fresh caller with only the exact recorded address and original identity, deliver a distinct follow-up from the external caller without terminal typing and check a second answer in that session. Test refusal after replacement. Record whether chat, reply, queue, interrupt and approval handling are available separately. If the route requires an interactive sender or cannot meet Home’s ownership checks, document the barrier. Report needed Home changes in the decision with the distinction between existing Home behavior and scratch results. Do not claim browser support from these checks.

Test completeness against all approved scenarios. Summarize results and limitations in the decision, explicitly answering each open question with evidence or the precise blocker. Identify which routes meet #804, which need in-session execution, and what remains open for #104 and #105. Report unproven blockers to the dispatcher. No production changes, closing issues, merging #804 or release.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py tests/test_messaging_live.py tests/test_chat.py tests/test_track_reply.py && node --test home/adapter.test.js home/herdr-app.test.js home/relay.test.js`

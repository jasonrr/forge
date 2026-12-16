# Fix Home reconnect refresh and long recovery in one PR

**Design:** `docs/decisions/2026-12-16-home-reconnect-retry.md`
Branch: fix/home-reconnect-retry
Whole verification: Forge CI commands in .github/workflows/ci.yml, scripts/test-engine.sh, engine Ruff.

## Task 1
**Refresh after a stream reconnect**
- **Exists because:** missed changes otherwise remain invisible forever.
- **Model:** sonnet
- **Files/interfaces:** home/live.js and home/live.test.js; existing EventSource open and swap().
- **Steps, test first:** test first open makes no fetch, subsequent opens fetch without changed, a busy field is retained, and reconnect during fetch coalesces. Watch fail, then remember whether the stream opened before and call swap() on later opens. Follow the existing changed listener and vm page tests.
**Verify:** `node --test home/live.test.js`

## Task 2
**Detach recovery while retaining its existing locks**
- **Exists because:** Herdr exec caps commands at ten minutes, so a larger UI timeout cannot work.
- **Model:** sonnet
- **Files/interfaces:** engine/muster/cli.py and intake.py; engine/tests/test_cli.py and a new test_background_recover.py; herdr/mods/forge/model.js, actions.js, model.test.js, load.test.js, home/answer.test.js, both Home AGENTS.md files, docs/muster/ CLI docs if needed.
- **Steps, test first:** add CLI --background (only for launch-failed, no resend/adopt/state); test prompt return while child is gated, child holds both existing locks so repeat returns refusal, child survives parent exit, standard streams detach, child exit/failure reaches normal recovery and log, invalid/busy/missing run and fork failure return error without losing locks. Follow launcher.launch_lock and serve.spawn's session/stdio/log setup, using os.fork after acquiring the run and tick locks nonblocking so their file descriptions remain held by the child. The child's thread retains the reentrant launch lock bookkeeping. Child calls adhoc.recover directly; never call intake.recover, which would reacquire tick and deadlock. Check incompatible flags before locks; under both locks reread states.name_of(card) and require launch-failed. Pre-open core.log_path('recover') before fork (log mkdir like serve.spawn); print its path with the acknowledgement. Acknowledgement means the worker was created, not that setup/launch succeeded. Child setup/recovery exceptions go to launcher.report_failure and the log, then exit 1. Tests use real fork with filesystem gates and os.waitpid cleanup, mock only adhoc.recover for gate/completion, plus monkeypatch os.fork to raise for spawn failure. Flush redirected output before os._exit. Parent returns a truthful acknowledgement; no new persistent state. Foreground recover remains unchanged. Home retryArgv adds --background, retry uses a 30000 ms command timeout, RETRY.done says recovery is being tried and Home will show its outcome. Update affected assertions and docs. Existing guards and authoritative rereads remain. Prior art: docs/decisions/2026-12-15-home-retry-failed-launch.md; docs/learnings.md on prepare rerunning and process-group timeouts. Do not change states.py's launch-failed → working contract.
**Verify:** `bash scripts/test-engine.sh tests/test_cli.py tests/test_background_recover.py && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js home/answer.test.js`

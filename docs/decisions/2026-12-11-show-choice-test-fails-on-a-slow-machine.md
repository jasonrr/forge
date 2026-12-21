# Root cause: A show tool test fails on a slow CI machine

> Moved (2026-12-21): the show tool is now jasonrr/show.

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script does not show the CI machine itself. It makes the test's fake `ack` slow on purpose (3.5 s) and runs the real test.

# Root cause: the test's fake answer runs inside a call with a fixed 3-second limit

**Decision first:** the fault is in the test fake, not in the product limit. Change the fake so that it does not start a new `node`.

## The wait that runs out

`show/show.mjs:564`, in `askHelper`:

    try { sh(['herdr-app', 'do', 'mod.open', '--name', 'forge-show'], { timeout: 3000 }) } catch { return false }

- What it waits for: the `herdr-app do mod.open` command to end.
- In the test, `herdr-app` is a fake shell script (`show/show.test.mjs:120`, from `rig`). For `mod.open` it runs `ack` (`show/show.test.mjs:294`).
- `ack` is a second Node.js program (`show/show.test.mjs:123`, `#!/usr/bin/env node`). It writes `ack.json`.
- So in the test, the whole "helper answers" step happens inside the 3000 ms limit of the `mod.open` call.
- When the `node` start of `ack` takes more than about 3 s, the limit kills the call. `askHelper` returns `false`.
- Then `open` (`show/show.mjs:620-629`) sets `floatsOpen = false`. The view has only a choice block, so `open` prints `{"deny":"forge show could not open the question window ..."}` with exit 0. The test reads `.result` and gets `undefined`. That is the CI error at line 298.

## Why a slow machine loses

- The limit is a fixed 3000 ms. No setting changes it. `FORGE_SHOW_ACK_MS` changes only the next wait (the `ack.json` loop at

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/sh
# Run from the worktree root. Runs the real, unchanged test "open asks a choice in a floating window",
# but makes the test's fake `ack` (a separate node start) take 3.5 s, as a slow CI machine can.
# Exits non-zero while the test depends on how fast that node start is.
here=$(cd "$(dirname "$0")" && pwd)
NODE_OPTIONS="--require $here/slow-ack.cjs" SLOW_ACK_MS="${SLOW_ACK_MS:-3500}" \
  node --test --test-name-pattern='^open asks a choice in a floating window$' show/show.test.mjs
~~~~

## A note from the run's orchestrator

Change only the test fake. In show/show.test.mjs, make the fake `ack` a shell script that runs `cp "$FORGE_SHOW_DIR/request.json" "$FORGE_SHOW_DIR/ack.json"` instead of a `#!/usr/bin/env node` program. Do it in both `rig` (line 123) and `watchRig` (line 791) in the same PR. Do not change the 3000 ms `mod.open` limit in show/show.mjs. Run `node --test show/*.test.mjs` to show all pass.

## Deviations

- T1 commit 1721141 — deviation: none — not fixed: none

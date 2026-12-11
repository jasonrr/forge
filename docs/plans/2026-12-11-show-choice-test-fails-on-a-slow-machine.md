# Plan: the show choice test passes on a slow machine

**Goal:** the test `open asks a choice in a floating window` stops failing when a `node` start is slow. The fix changes only the test's fake `ack`. The 3000 ms `mod.open` limit in `show/show.mjs` stays as it is.

**Design:** `docs/decisions/2026-12-11-show-choice-test-fails-on-a-slow-machine.md`

**Branch:** `fix/show-choice-test-fails-on-a-slow-machine`

**Verify the whole fix:** `node --test show/*.test.mjs` (about 45 s; 130 tests pass: the 129 on `main` plus the new one).

## Why this fix, and not other options

- **Does it need to exist?** Yes. CI fails at `show/show.test.mjs:298` when the fake `ack` (a new `node` process) takes more than about 3 s to start. That start runs inside the `mod.open` call, which has a fixed 3000 ms limit (`show/show.mjs:564`, in `askHelper`).
- **Does a suitable implementation exist?** Yes: the shell's `cp`. `askHelper` reads only `.id` from `ack.json` (`show/show.mjs:566`). `request.json` already holds that `id`. So `cp request.json ack.json` is a full answer, and it starts no `node`.
- **Options compared:**
  - Shell `cp` in the fake (chosen). No new code to own. No dependency. No product change. It removes the slow step, so no time limit is involved.
  - A setting for the `mod.open` limit. This adds product code only to serve a test. The design rejects it.
  - A larger limit. This only moves the edge. The design rejects it, and the orchestrator says "do not change the 3000 ms limit".
  - No new package helps here. The fix is one shell line in a test fixture.
- **What I inspected:** `show/show.mjs:30-31` (`env()` puts `FORGE_SHOW_PATH_FIRST` first on `PATH`; `sh()`), `show/show.mjs:557-570` (`askHelper`), `show/show.mjs:600-630` (`open`, the `!floatsOpen` deny), `show/show.test.mjs:75` (`open`), `:115-128` (`rig`), `:291-303` (the failing test), `:779-800` (`watchRig`), the debugger's `repro.sh`, `slow-ack.cjs` and `root-cause.md`.
- **Checked on a copy of `show/` in the run's scratch folder:**
  - The new test from Task 1, with the old node `ack`: fails in 3.5 s with `{"deny":"forge show could not open the question window ..."}`. That is the CI error.
  - With the `cp` fake: the new test passes in about 0.5 s. `node --test show/show.test.mjs`: 81 of 81 pass.
  - The design's script (`NODE_OPTIONS="--require slow-ack.cjs"` with a 3.5 s slow `ack`, then the real test): it passes after the fix. No `node` program named `ack` starts any more.

**Followed from `docs/learnings.md`:**
- Test with the glob `node --test show/*.test.mjs`, never `show/`. Node 22 reads a folder as a file.
- "When a design states a property, the plan needs a test that names it." The new test names the slow `node` start.
- "Same fault: fix in the PR." `watchRig` has the same node `ack` in the same `mod.open` call. Task 1 fixes both through one helper.

**Followed from `docs/decisions/`:** the design above. No other decision file covers `show/show.test.mjs` fakes.

## Task 1

**The fake helper answers with a shell `cp`, and a test holds it with a slow `node`**

**Exists because:** the fake `ack` in `rig` and in `watchRig` is a `#!/usr/bin/env node` program. It runs inside the 3000 ms `mod.open` call. On a slow machine its `node` start passes that limit, and `open asks a choice in a floating window` fails.

**Model:** `haiku`. The task holds the complete code.

**Files:** `show/show.test.mjs` only. Do not change `show/show.mjs`. Do not change the `timeout: 3000` on the `mod.open` call at `show/show.mjs:564`.

**Interfaces:**
- New top-level test helper `fakeAck(bin)`. It writes an executable `ack` into the folder `bin`.
- `rig` (near line 115) and `watchRig` (near line 782) call `fakeAck(bin)`. Their return values do not change.
- Tests that call `ack` through the fake `herdr-app` (for example `acks` and `'if [ "$2" = mod.open ]; then ack; fi'`) do not change.

**Pattern followed:** the `fake` helper inside `rig` writes a `#!/bin/sh` script and sets mode `0o755`. `fakeAck` does the same, at the top level, so both rigs share it.

### Steps (test first)

1. Add the failing test. Put it directly after the test `open asks a choice in a floating window` (near line 303), before `open writes a snapshot per question`:

   ```js
   // A slow machine can take more than 3 s to start node. The fake herdr-app runs ack inside the 3000 ms mod.open call,
   // so a fake ack that starts node fails there. The node below is a stand-in for that slow start.
   test('open asks a choice in a floating window when a new node start is slow', () => {
     const t = rig('if [ "$2" = mod.open ]; then ack; fi')
     t.theme()
     const bin = t.env.FORGE_SHOW_PATH_FIRST
     writeFileSync(join(bin, 'node'), `#!/bin/sh\nsleep 4\nexec '${process.execPath}' "$@"\n`)
     chmodSync(join(bin, 'node'), 0o755)
     const r = open(choice, t.env)
     assert.equal(r.status, 0, r.stderr)
     assert.match(JSON.parse(r.stdout).result ?? r.stdout, /^Asked in a floating window/)
   })
   ```

   Why this works: `show.mjs` puts `FORGE_SHOW_PATH_FIRST` (the rig's `bin`) first on `PATH` for the commands it runs (`show/show.mjs:30`). So `#!/usr/bin/env node` in the old `ack` finds this slow `node`. The test itself starts `show.mjs` with its own `PATH`, so `show.mjs` is not slowed.

2. Run `node --test show/show.test.mjs > "$TMPDIR/show-test.txt" 2>&1; echo $?` and read the file. The new test must fail with `{"deny":"forge show could not open the question window ...`. All other tests pass.

3. Add the helper directly above `const rig = (herdrBody) => {` (near line 115):

   ```js
   // The helper's answer: askHelper reads only ack.json's id. A shell cp, not a node program, because the fake herdr-app runs
   // it inside the 3000 ms mod.open call, and a node start can take longer than that on a slow machine.
   const fakeAck = (bin) => { writeFileSync(join(bin, 'ack'), '#!/bin/sh\ncp "$FORGE_SHOW_DIR/request.json" "$FORGE_SHOW_DIR/ack.json"\n'); chmodSync(join(bin, 'ack'), 0o755) }
   ```

   The string uses single quotes. So `$FORGE_SHOW_DIR` reaches the shell as written, and `\n` becomes a new line.

4. In `rig`, replace these two lines:

   ```js
     writeFileSync(join(bin, 'ack'), `#!/usr/bin/env node\nconst fs = require('fs'), d = process.env.FORGE_SHOW_DIR\nfs.writeFileSync(d + '/ack.json', JSON.stringify({ id: JSON.parse(fs.readFileSync(d + '/request.json')).id }))\n`)
     chmodSync(join(bin, 'ack'), 0o755)
   ```

   with:

   ```js
     fakeAck(bin)
   ```

5. In `watchRig`, replace the same two lines (they are identical there) with `fakeAck(bin)`. After this step, `grep -c "usr/bin/env node" show/show.test.mjs` prints `0`.

6. Run `node --test show/show.test.mjs > "$TMPDIR/show-test.txt" 2>&1; echo $?` and read the file. It prints `0`. All tests pass, the new one in about 0.5 s.

7. Run the whole show suite: `node --test show/*.test.mjs > "$TMPDIR/show-all.txt" 2>&1; echo $?`. It prints `0`.

**Verify:** `node --test show/show.test.mjs`

# Fix show tool edges

**Design:** `docs/decisions/2026-12-17-show-tool-edges.md`
Branch: fix/show-tool-edges. Whole verify: `node --test show/*.test.mjs`.

## Task 1
**Mirror uncertainty and picture copying (#76, #254)**

**Exists because:** unknown hc answers replace live mirrors, and slow/repeated picture copies prevent opening.
**Model:** sonnet
**Files:** show/show.mjs, show/show.test.mjs. Interfaces: preserve CLI/localPictures callers and runs tri-state.
**Steps, test first:** Follow watchRig/mirrorRig/localPictures tests and docs/decisions/2026-11-29-show-local-window.md. Regressions first for unknown duplicate/recovery/readiness guards, readiness before slow picture copy, unchanged picture reuse, overwrite at same path even on unchanged page version, failed-copy retry. Only definite no replaces known mirrors; unknown recovery retries. Start browser after HTML/version copying before picture transfers. Use asynchronous bounded child execution, per-mirror path+remote size/time cache, existing content names/version hashes. Use remote stat -f with size and mtime on macOS, falling back to stat -c on Linux; validate the reply and test both fixtures. Stat before and after copying, caching only when both metadata replies agree; changed-during-copy bytes must retry. Failed stats/copies retry; no overlapping sync or stale publication. Preserve hide/quit behavior. Audit callers. Do not modify pageFolder/open/serve/helper.
**Verify:** `node --test show/show.test.mjs`

## Task 2
**Staging cleanup (#71)**

**Exists because:** final cleanup overrides publication success and abandoned staging remains forever.
**Model:** sonnet
**Files:** show/show.mjs, show/show.test.mjs. Interfaces: pageFolder result/deny unchanged; append cleanup warnings to successful result.
**Steps, test first:** Follow existing fs fault injection, rollback and hard-link fallback tests. Regressions for post-publication rm failure, later unchanged-page cleanup, dead disposable vs live staging, legacy uncertain folders and failed rollback preservation. Use a metadata JSON file inside each new staging directory: pid and phase. Write phase staging before preparing files (originals untouched), phase publishing before first rename, phase committed after final rename, and phase restored only after complete successful rollback. Dead-owner staging/committed/restored is disposable; publishing, missing/malformed metadata and failed rollback remain preserved. A metadata write failure must never mark publishing work safe. A cleanup failure after committed stays a warning. Only ESRCH proves owner dead. Never discard uncertain backups, including legacy .write-*; report retained paths. Cleanup must run on unchanged pages, preserve original failure, and allow stale-picture cleanup after successful publication. Keep no-write-on-denied-read behavior. Audit writeFolder/pageFolder callers. No dependency or general transaction framework.
**Verify:** `node --test show/show.test.mjs`

## Task 3
**Older review findings (#54)**

**Exists because:** refused updates change visible pages, refresh repeats git and blocks, helper ack races close, cancelled questions retain snapshots.
**Model:** sonnet
**Files:** show/show.mjs, show/show.test.mjs, herdr/mods/forge-show/main.js, helper tests under show/ if needed; docs/review-lenses.md only to reconcile approved helper retry with former at-most-once invariant.
**Interfaces:** preserve hooks/pi CLI and pageFolder synchronous diff behavior. Herdr open never executes slow diffs.
**Steps, test first:** Follow rig, buildPage/due and snapshot tests and docs/decisions/2026-11-21-forge-show.md. Test refused update after failing log split leaves previous JSON/html/version unchanged and closes newly created terminals. Pass an optional expected stamp as the final CLI argument to newly split serve/log processes; before starting browser or reading a log block, asynchronously wait for public JSON to have that stamp, with a bounded 60-second timeout and no command execution while waiting. Existing callers with no expected stamp keep working. Parent closes these new terminals on failure. Render proposed initial HTML in memory (no commands), complete required pane actions, then publish HTML/version/JSON; restore previous bytes if publication fails. New consumers start only after JSON publication. Audit publication order so an existing serve does not observe new JSON until HTML exists. Clone pane maps; report irreversible closes honestly and validate pane.close error replies. Test concurrent refresh, cached diff once per view, stale completion discard and responsiveness. Run due commands asynchronously in parallel with existing timeout/output cap, no overlapping ticks; cache repo diffs with data; keep pageFolder synchronous run/error behavior. Helper lock: replace age-only stale removal with owner PID proof (only ESRCH allows reclaim), so retry cannot expire a live lock; tolerate existing legacy locks conservatively and test overlapping delayed calls. Helper: use approved one retry on ack timeout under lock, test missing-first-ack recovery and preserve command-failure behavior; adjust lens invariant to this approved exception. Remove redundant float key/width/height fallbacks while validating malformed entries. Test real numbered pick CLI with valid/cancelled/out-of-range input by forcing fzf spawn failure. Use async picker child so signals can clean up; test SIGTERM/SIGHUP and EOF cleanup without sending, killing owned child. Keep hard-kill pruning. Do not restrict local image access: original design explicitly accepts it. Account for all seven findings in #54 comment at completion. Audit every caller and child lifetime.
**Verify:** `node --test show/show.test.mjs`

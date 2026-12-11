# Home shows only the engine's answer for a run the engine knows

**Design:** `docs/decisions/2026-12-11-home-shows-the-engine-answer.md`

Goal: for a run with a run state (`covered()` in `herdr/mods/forge/model.js`), Home takes its group, words and merged state only from the engine's `actor`, `why`/`text` and `run_state`; Home's own pull request lookups for runs (`runMerged`, `prsWithRuns`, `withRanCards`) are deleted.

Branch: `feat/home-shows-the-engine-answer`

Commits: one commit per task, message in plain words, with no AI attribution of any kind (root `AGENTS.md`, Commits and PRs). Between Task 2 and Task 3, `engine-answer.test.js` fails (it still calls `runMerged`): expected; each task's Verify names only its own files.

Whole-feature verify: `node --test herdr/mods/forge/*.test.js && node --test home/*.test.js`

Follows: `docs/decisions/2026-12-08-one-answer-who-must-act.md` point 3 (Home prints; rules that read the pull request stay only for a track with no run state), and the walk `herdr/mods/forge/engine-answer.test.js` (its Table 2 is the deletion list). Rules: `herdr/mods/forge/AGENTS.md` (model.js is pure logic; load.js holds loading rules, imports only model.js) and `home/AGENTS.md` (web Home imports load.js and model.js, so run `node --test home/*.test.js` after a change to either). Fact used: since PR #491, `engine/muster/states.py` `outside()` moves a run at `recommended`, `finished`, `finished-skipped` or `revising` to `merged` when its pull request merged on GitHub; a covered run whose pull request merged therefore has a run state in the set below.

## Task 1

**model.js prints the engine's merged state and words for a covered run**

- **Exists because:** `over()`, `tracks()`, `chip()`, `homeRow()` and `homeGroups()` decide a covered run's lane and merged state from the pull request, so Home disagrees with `muster status --json` (walk todo "finished, nobody acts"; #427, #428, #416), and a held release still looks undecided (#430).
- **Model:** sonnet
- **Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`.
- **Interfaces:** run objects are the ones `runs()` in model.js makes (`runState`, `actor`, `why`, `text`, `pr`, `title`, `at` in seconds, `release: {branch, state, deploy}`). Nothing exported changes name except the new export `MERGED_RUN`.

Steps, test first. Add these tests to `herdr/mods/forge/model.test.js` (use its existing helpers and the shape of the existing `tracks`/`homeGroups`/`homeRow`/`chip` tests near them; import `MERGED_RUN` too). Each must fail before the change:

1. `tracks()`: a worktree on branch `feat/x` with an OPEN, non-draft PR #5 in `prs`, and a covered run on that branch (`runState: "finished"`, `actor: null`, `pr` the PR's url, `state: "finished"`) → the track keeps `t.run` (not null) and `t.group === "done"`.
2. `tracks()`: same worktree, PR list says OPEN, covered run `runState: "merged"`, `actor: "cleanup"` → `t.merged === true`; with `runState: "recommended"`, `actor: "human"` and a PR list that says MERGED → `t.merged === false`.
3. `chip()` of a track with no working/blocked agent, `merged: true` and a covered run with `runState: "live"` → `"live"`.
4. `homeRow("done", it)` for a track item whose covered run has `why: "merged"` and whose `pr.state` is `"MERGED"` → meta contains `merged` from `why`; with `why: "live"` → meta contains `live` and not the word `merged`.
5. `homeGroups()` with no repos tracks and `muster: { "": { runs: [covered run, runState "merged", actor "cleanup", pr "https://github.com/o/r/pull/9", title "Fix it", at: now/1000 - 60, branch "muster/9", repo "o/r"], requests: [] } }` → one Done item; `homeRow("done", item)` has `ref: "#9"`, `title: "Fix it"`, `url` the PR url. The same run with `at` older than `DONE_WINDOW_MS` → no item anywhere. A covered run with `runState: "gone"`, `actor: null` → no item.
6. `homeGroups()`: a covered run `runState: "merged"`, `actor: "human"` whose PR url is in the `merged` search rows and with an open question request that has no `release` → it is under Needs you (the old `mergedPrs` rule hid it).
7. `homeRow` of a covered run under Needs you whose `release.state` is `"held"`: meta contains `held for later`, also when the row is a multi-change release row (`requests` holds a request with `release: {ask: "waiting", branch: "production", changes: [two changes]}`).

Implementation in `herdr/mods/forge/model.js`:

- After `RUN_SETTLED` (line 86) add:
  `export const MERGED_RUN = new Set(["merged", "not-released", "releasing", "live", "not-live"]); // run states that say the run's pull request merged (states.py)`
- Line 85: replace `over` with
  `const over = (r, pr = null) => (covered(r) ? !runLive(r) && !pr : r.state === "finished"); // a run that ended claims no track: an old-builder run that finished; a covered run nobody acts on, unless the track has a pull request (then the pull request test of tracks() says whether it is this track's)`
  `runLive` is defined at line 90, after `over`: move `over` below `runLive` (both are `const` arrow functions, used only later at call time, so either order works; keep it next to `runLive` for reading). Callers: `tracks()` line 368 calls `over(r, pr)`; the drafts check in `homeGroups()` (line 486) keeps `!over(t.run)` (no pr: a covered run nobody acts on does not hide a new draft of the same slug).
  Add a test: a worktree on `muster/9` with no PR in `prs`, and a covered run on that branch with `runState: "live"`, `actor: "cleanup"`, `pr` set → `t.run === null` (an earlier run on a reused branch name). And: a draft with the same slug as a track whose covered run has `actor: null` is still drawn.
- `tracks()` (lines 365–376): compute the run before `t` (move the IIFE body of line 368 into `const run = …;` above `const t`, unchanged), set `run,` in `t`, and set
  `merged: covered(run) ? MERGED_RUN.has(run.runState) : pr?.state === "MERGED",`
  and change line 376 to `if (t.merged && pr?.mergedAt) t.at = …` (pr may be open or null now).
- `chip()` (line 140): order is lead agent blocked/working, then `covered(t.run) ? t.run.runState`, then `t.merged ? "merged"`, then `t.run ? t.run.state`, then `a?.status ?? "no agent"`.
- `homeRow()` Done lane (line 560): the words are `covered(it.run) ? it.run.why || it.run.text : "merged"` (the `it.pr?.state !== "MERGED"` test goes).
- `homeRow()` run branch (lines 562–567): add `const held = it.run.release?.state === "held" ? releaseWord("held") : null;` and use `meta(held, ...carries)` for the release row and `meta(...runLine(it), held)` otherwise. Check in `engine/muster/release.py` (`public()`) that a held change gives `release.state` `"held"` in status; if it gives another word, use that word and say so in the commit.
- `homeGroups()` run loop (line 494): a covered run is decided by `runLive` and `MERGED_RUN` only (a covered run that nobody acts on and whose pull request did not merge this week is not drawn, even with an open request: its actor says nobody must act):
  ```js
  const ended = covered(run) && !runLive(run) && !(MERGED_RUN.has(run.runState) && now - run.at * 1000 < DONE_WINDOW_MS); // a covered run: its actor; Done only when its pull request merged, this week
  if (shown.has(spot(m, run)) || ended || (!covered(run) && ((RUN_SETTLED.has(run.state) && !asks(st.requests, run).length) || (run.pr && mergedPrs.some((x) => samePr(x, { url: run.pr, card: run.card })) && !asks(st.requests, run).some(releaseAsk))))) continue;
  ```
  Then reorder the rest of the loop body so the duplicate filter runs before the push (else the filter removes the new item itself, since `runPr` matches its own url):
  ```js
  shown.add(spot(m, run));
  if (run.pr) {
    seenPr.push({ url: run.pr, card: run.card }); // its gh search row is not drawn a second time
    items.done = items.done.filter((it) => it.path || !runPr(it.pr, run, it.repository?.nameWithOwner ?? repos.find((r) => r.root === it.root)?.nwo)); // nor the PR-only row of a worktree that is gone
  }
  const here = …, at = …; // unchanged line 496
  const shipped = covered(run) && MERGED_RUN.has(run.runState) && run.pr; // the engine says its pull request merged
  const t = { path: null, branch: run.branch, slug: run.branch.replace(/^[^/]+\//, ""), design: null, plan: null,
    pr: shipped ? { url: run.pr, number: Number(prNumber(run.pr)) || null, title: run.title ?? humanize(run.branch.replace(/^[^/]+\//, "")), state: "MERGED" } : null,
    agents: [], issues: [], at: run.at, ahead: null, merged: !!shipped, release: run.release?.state ?? null,
    run, requests: asks(st.requests, run), progress: { done: 0, total: 0 }, repo: (run.repo ?? at?.root ?? "").split("/").pop(), root: at?.root ?? null, on: m || null };
  t.group = group(t);
  items[t.group === "hold" ? "flight" : t.group].push(t);
  ```
  `group()` (line 115) returns `needs`/`flight`/`done` from `actor` alone for a covered run and reads nothing else, so `merged` and `pr` do not change its lane. Test 5 must also assert `homeRow("done", item).meta` contains `releaseWord("live")` when the run's `release.state` is `"live"`.
  For a track (a worktree) whose covered run is merged but whose PR list has no copy of the run's pull request, `t.pr` stays null and the Done row has no ref or link: accepted (the run's worktree is still there; Remove worktree is its next step).
- Update comments that describe the deleted rules.

**Verify:** `node --test herdr/mods/forge/model.test.js`

## Task 2

**load.js stops asking GitHub about each run's pull request**

- **Exists because:** with Task 1, a covered run's merged state comes from `run_state`; `runMerged` and `prsWithRuns` are a second answer that goes stale after a restart (#428), only updates on a Home refresh (#416), and hides failures behind a cache (#415).
- **Model:** sonnet
- **Files:** `herdr/mods/forge/load.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/model.js`, `herdr/mods/forge/load.test.js`, `herdr/mods/forge/model.test.js`.
- **Interfaces:** takes `MERGED_RUN` behaviour from Task 1. `createLoader()` loses the methods `runMerged` and `prsWithRuns`; model.js loses the export `withRanCards`.

Steps, test first:

1. In `herdr/mods/forge/load.test.js` delete, by name, the two tests whose names start "runMerged:" and the two whose names start "prsWithRuns:". Extend the test "refreshHome returns its result and saves Home; a new loader seeds from it" (line 227): before its refresh, put in the muster cache (key `MUSTER` from `./load.js`, value `{ ...musterEntry("@@files 0\n" + JSON.stringify(status) + "\n"), at: Date.now() }` as `engine-answer.test.js` `place()` does) a status with one covered run that has `pr: "https://github.com/o/r/pull/7"`; make the adapter's `exec` record each call's argv (wrap the one the test already uses); after the refresh assert that no recorded argv contains both `"pr"` and `"view"`, and that `typeof L.runMerged === "undefined" && typeof L.prsWithRuns === "undefined"`. It fails before the change. Run `grep -n "homeErr\|could not read a run" herdr/mods/forge/*.test.js home/*.test.js` and update any assertion of the deleted warning.
2. In `herdr/mods/forge/model.test.js` delete the test "withRanCards: …" (line 774) and `withRanCards` from the import on line 7.

Implementation:

- `load.js`: delete `runMerged()` with its comment (lines 118–133) and `prsWithRuns()` with its comment (lines 134–142). In `refreshHome` (lines 207–210): delete the `runMerged` call; `this.found = { assigned: …, paused: …, merged: merged ?? this.found.merged.filter((p) => !p.run) }` (the filter drops rows a Home saved before this change); `this.homeErr = [assigned, paused, merged].includes(null) ? "gh search unavailable — Up next/Done may be stale" : null;`. In `homeModel()` (line 247) pass `prs: data.prs`. Drop `withRanCards` and any import that is now unused from the import on line 3.
- `main.js:227`: `prs: this.data.prs`.
- `main.js:736` (the track pane's PR tab): print `tr.merged ? "merged" : tr.pr.state.toLowerCase()` in place of `tr.pr.state.toLowerCase()`, so a run the engine says merged does not read "open" there.
- After the deletes, remove names from load.js's import on line 3 that load.js no longer uses (check each of `withRanCards`, `samePr`, `sameRepo`, `DONE_WINDOW_MS` with grep in load.js), and delete any load.js constant or helper (`oneByOne`, `DAY`) only if grep shows no other use.
- `model.js`: delete `withRanCards` (line 464).
- `grep -rn "runMerged\|prsWithRuns\|withRanCards\|run-pr" --exclude-dir=engine --exclude-dir=.git .` prints only `engine-answer.test.js` lines and files under `docs/` (Task 3 changes the test).

**Verify:** `node --test herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js home/*.test.js`

## Task 3

**The Home answer walk passes with no todo**

- **Exists because:** the walk is the proof the design names: its two todo cases must pass and its tables must say what the code now does, and the closed issues need a case each.
- **Model:** sonnet
- **Files:** `herdr/mods/forge/engine-answer.test.js`.
- **Interfaces:** uses `createLoader`, `homeModel`, `homeRow` as they are after Tasks 1 and 2.

Steps:

1. `place()`: delete the `runPr` parameter, its cache line (line 81) and the `runMerged` call (line 85); `L.found = { assigned: [], paused: [], merged: [] }`; return `{ lane, row, item: it }` (the homeGroups item) in place of `{ lane, row }`, and `{ lane: "hidden", row: null, item: null }`. Delete the `runPr:` key from the case worlds of "merged, a held release waits for your decision (#430)" and "merged, the GitHub lookup fails after a cached answer of open". Keep `ghFails` (exec throws): with no lookup left it proves a failing GitHub changes nothing.
2. Remove the `todo` from case "finished, nobody acts, its pull request open and not a draft" (it must pass). Remove the `todo` from `release.json t_rel1` (the fifth entry of `FIXTURES`): the human's brief says both todo cases must pass. If `t_rel1` still fails, the cause is that `group()` puts a run with no run state and an open request under Needs you while its fixture `actor` is null: then, for a case whose fixture run has no `run_state`, skip the not-Needs-you assertion, with the comment "no run state: Home's own rule, by design docs/decisions/2026-12-11-home-shows-the-engine-answer.md". No `todo:` may remain in the file.
3. Add two cases with `hand()` (total 16; change the "at most 14" test to 16). Give `CASES` entries an optional `check({ lane, item })` function, called after the lane assertions when present. (a) "merged run, its worktree's PR list still open: the track is merged (#416)": run `{ card: "t_h8", branch: "feat/merged-open-list", state: "merged:done", text: "✅ PR #63 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(63).url }`, world `{ worktree: true, prs: [pr(63, { headRefName: "feat/merged-open-list" })] }`, check: `assert.equal(item.merged, true)`. (b) "merged run, gh fails, no worktree: Done from the engine (#415)": run `{ card: "t_h9", branch: "muster/64", state: "merged:done", text: "✅ PR #64 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(64).url, title: "Change 64" }`, world `{ ghFails: true }`, check: `assert.equal(lane, "done"); assert.equal(item.pr.url, pr(64).url)`. `hand()` passes extra world keys through, so add `check` as a fifth argument of `hand()` and of the fixture entries.
4. Rewrite the header: Table 1 gets the two new rows and every result `agrees` (t_rel1: `Home's own rule`). Table 2: mark rows model.js:85 (over, now only for a run nobody acts on with no pull request on the track), model.js:484,488 (mergedPrs hide rule, now only for a run with no run state), model.js:554 (Done words), model.js:140 (chip), load.js:121-131 (runMerged) and load.js:135-140 (prsWithRuns) as `deleted for a covered run` with the reason "since PR #491 states.outside() moves a run whose pull request merged to merged"; rows model.js:368, model.js:364,374 and model.js:116-123 as `kept`. Replace "rules removable: 4 of 9" with "rules deleted for a covered run: 6 of 9". Delete the sentence saying #415, #416 and #441 are quoted nowhere.

**Verify:** `node --test herdr/mods/forge/engine-answer.test.js`

## Not in this plan

Engine changes; runs with no run state (they keep Home's rules); a shared cache (#340).

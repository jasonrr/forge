# Plan: a new worktree on a reused branch name is not merged (#504)

Goal: a new worktree made on a branch name that an earlier, merged run used shows as new work. It does not show as Done, and it does not offer "Remove worktree". The engine adds one status key, `worktree_own`, to each run in `muster status --json`. Home lets a run with a run state (and the merged pull request matched to that run) claim a worktree only when the key is true.

**Design:** `docs/decisions/2026-12-11-new-worktree-on-a-reused-branch-is-not-merged.md`

Branch: `fix/new-worktree-on-a-reused-branch-is-not-merged`

Verify the whole feature: `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py tests/test_track_reply.py && node --test herdr/mods/forge/*.test.js home/*.test.js`

Issue: Closes #504

## What I read, and why the plan writes code

- The design, with its note from the human: choice B. The engine adds `worktree_own`. It reuses the check the engine already has. Home adds no cache and no rule of its own.
- `herdr/mods/forge/model.js`: `tracks()` (lines 359-396), `over()` (line 92), `runFor()` (line 99), `runs()` (line 179, which refuses any status whose `api` is not 3), `runPr()` (line 472), `homeGroups()` (line 473).
- The card marks the engine already writes and reads, in a worktree's git dir:
  - `muster-launch-owner.json` (`launcher.OWNER_FILE`). Every launch writes it with `owner` = the run's card, right after it makes the worktree and before the agent opens (`engine/muster/launcher.py:313-314` and `:341`; the card is the owner, `engine/muster/adhoc.py:893`, `engine/muster/intake.py:227`, `engine/muster/pipeline.py:661`). `launcher.owner_of(path)` (`engine/muster/launcher.py:263`) reads it, and `take_worktree` compares `owner.get("owner") == rec["owner"]` (`:321`).
  - `muster-card.json` (`core.CARD_FILE`). A Full access run writes it with `card` in the same lock that makes the run's record (`engine/muster/track.py:356-374`), and `track.make` reads `known["card"]` (`:327-335`). Issue runs write it too, with `card` (`engine/muster/intake.py:174`, `:200`).
  - Both marks exist since the engine's first commit (`825bd44`, 2026-10-07). So no run with a run state predates them.
  - `git worktree remove` deletes the worktree's git dir. So a new worktree at the same path starts with no mark. A new Full access run there writes a new card (`engine/muster/track.py:356-363`, #456, #484).
- `engine/muster/core.py`: `run()` (line 226) has a default timeout of 300 s. `core.limited(seconds)` (line 217) caps every `run()` inside it; `engine/muster/effects.py:26` uses it.
- `engine/muster/status.py`: `snapshot()` builds each run row from `entry()` or `ours()`, then adds `problems`.
- Tests: `engine/tests/test_status.py`, `engine/tests/test_contract.py` (compares only the shape of the fixtures with what the engine prints), `engine/tests/test_track_reply.py:71` (pins the last two keys), `engine/tests/contract/status/*.json`, `herdr/mods/forge/contract.test.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/engine-answer.test.js`, `home/*.test.js`.
- Records followed: `docs/decisions/2026-12-11-home-shows-the-engine-answer.md` (a covered run takes the engine's answer; one walk case per issue closed), `docs/decisions/2026-12-11-home-shows-engine-problems.md` (a new walk case raises the walk's cap by one), `docs/decisions/2026-12-09-full-access-engine-record.md` (the Full access card mark). `docs/learnings.md` line 51: the commit-time test is the "accepted ceiling" that this issue shows is too weak.
- I applied every edit below to a copy of the repository and ran the tests. Engine: `tests/test_status.py tests/test_contract.py` pass (65 tests). The whole engine suite fails only `tests/test_track_reply.py:71` (Task 1 step 2 fixes it) and a git-only test that needs a real checkout. Home: `node --test herdr/mods/forge/*.test.js home/*.test.js` passes (280 pass, 0 fail, 3 skipped). With the Home edits applied, no existing JS test needed a change.

Options compared:

- A new package: none. No package can know which muster card owns a worktree. Only the engine's own marks say that.
- Git alone (`git worktree list`, commit ancestry): it cannot tell an old run's worktree from a new one at the same path on the same branch. The design says this ("No fact Home reads today can tell the two worktrees apart in every case").
- Reuse the engine's marks (picked, and the human chose it): one small function in `engine/muster/status.py` calls `launcher.owner_of` and reads `core.CARD_FILE`, the same two checks `take_worktree` and `track.make` do. It adds one `git rev-parse` per run whose worktree folder exists, capped at 5 s by `core.limited`. It adds no dependency, no file and no state. Home reads one more key.

An engine older than this change prints no `worktree_own`. The `muster` on PATH and the Hermes plugin ship apart from Home, so this happens. Home then reads the key as unknown (`null`), not as false, and keeps today's rules for that run. If Home read a missing key as false, every live run of an older engine would leave its worktree, and the worktree would offer Start next to a working agent. The human's rule ("only when it is true") applies to every engine that prints the key. Home adds no rule of its own: a missing key keeps the rules Home has today.

## Task 1

**The engine prints worktree_own for each run**

- **Exists because:** without it, Home has no fact that tells a new worktree on a reused branch name from the old run's worktree, so the old merged run claims the new worktree (#504).
- **Model:** `sonnet`
- **Files:** `engine/muster/status.py`, `engine/tests/test_status.py`, `engine/tests/test_track_reply.py`, `engine/tests/contract/status/files.json`, `engine/tests/contract/status/hermes.json`, `engine/tests/contract/status/release.json`, `herdr/mods/forge/contract.test.js`, `docs/muster/reference.md`.
- **Interfaces:** gives each object in `runs` of `muster status --json` a new last key, `worktree_own` (a boolean), after `problems`. Both backends print it (the files backend and `hermes muster`): both use `status.snapshot()`. Takes `launcher.owner_of(path)` and `launcher.OWNER_FILE` (`engine/muster/launcher.py`), `core.CARD_FILE`, `core.limited` and `core.LIMIT` (`engine/muster/core.py`). Task 2 reads the key.
- **Pattern:** the lazy import inside a function that `status.py` already uses (`from . import pipeline, release` in `entry()`; `from . import states` in `snapshot()`): `launcher` imports `states`, and `states` imports `status`. `with core.limited(TIMEOUT):` in `engine/muster/effects.py:26` caps an outside call. The real-git worktree set-up of the `tree` fixture in `engine/tests/test_track.py`. Engine rules: `engine/AGENTS.md` (the test must pass inside a sandbox: it uses only local git in `tmp_path`).

Steps, test first:

1. In `engine/tests/test_status.py`, add `import subprocess` to the imports (after `import sqlite3`). Then add these tests at the end of the file. They fail now, because `status.worktree_own` and `status.OWN_WAIT` do not exist and the run rows have no `worktree_own` key.

   ```python
   def real_worktree(tmp_path):
       """A real clone with a linked worktree on feat/x at tmp_path/wt. Returns (clone, worktree, the worktree's git dir)."""
       main, wt = tmp_path / "clone", tmp_path / "wt"
       subprocess.run(["git", "init", "-q", "-b", "main", str(main)], check=True)
       subprocess.run(["git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i"],
                      check=True)
       subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", "-b", "feat/x", str(wt)], check=True)
       return main, wt.resolve(), main / ".git" / "worktrees" / "wt"


   def test_worktree_own_is_true_only_when_the_worktree_s_card_mark_names_the_run(home, tmp_path):
       _, wt, git_dir = real_worktree(tmp_path)
       assert status.worktree_own("t_a", str(wt)) is False  # no mark: a worktree no run made
       core.save_json(git_dir / launcher.OWNER_FILE, {"owner": "t_a", "branch": "feat/x"})  # a launch's mark
       assert status.worktree_own("t_a", str(wt)) is True
       assert status.worktree_own("t_b", str(wt)) is False
       (git_dir / launcher.OWNER_FILE).unlink()
       (git_dir / core.CARD_FILE).write_text(json.dumps({"card": "t_b", "kind": "full-access"}))  # a Full access run's mark
       assert status.worktree_own("t_b", str(wt)) is True
       assert status.worktree_own("t_a", str(wt)) is False
       (git_dir / core.CARD_FILE).write_text('{"card": "t_')  # a torn mark names no card
       assert status.worktree_own("t_b", str(wt)) is False
       assert status.worktree_own("t_a", str(tmp_path / "gone")) is False
       assert status.worktree_own("t_a", None) is False


   def test_worktree_own_gives_its_git_call_a_short_limit(home, tmp_path, monkeypatch):
       """Home polls status: a worktree whose git hangs (a dead mount, a lock) costs at most OWN_WAIT s, then reads false."""
       _, wt, _ = real_worktree(tmp_path)
       seen = []

       def hung(path):
           seen.append(core.LIMIT.get())
           raise core.CommandError("git -C x: no answer in 5 s")

       monkeypatch.setattr(launcher, "owner_of", hung)
       assert status.worktree_own("t_a", str(wt)) is False
       assert seen == [status.OWN_WAIT] and status.OWN_WAIT <= 5


   def test_a_new_worktree_on_the_reused_branch_name_is_not_the_old_run_s(home, tmp_path):
       """#504: the old run's worktree is removed, and a new one is made at the same path on the same branch."""
       main, wt, git_dir = real_worktree(tmp_path)
       full_access_run(FULL, tree=str(wt))
       (git_dir / core.CARD_FILE).write_text(json.dumps({"card": FULL, "kind": "full-access"}))
       assert one(FULL)["worktree_own"] is True
       subprocess.run(["git", "-C", str(main), "worktree", "remove", "--force", str(wt)], check=True)
       subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", str(wt), "feat/x"], check=True)
       assert one(FULL)["worktree_own"] is False
       assert list(one(FULL))[-2:] == ["problems", "worktree_own"]
   ```

2. Three tests pin key positions counted from the end. The new last key moves them by one. Change exactly these three lines; I found no other (I ran the whole engine suite with the change):
   - `engine/tests/test_status.py`, in `test_a_run_has_a_release_key_that_is_null_until_it_merged_in_a_repo_that_deploys`: change `assert list(run)[-8] == "release" and run["release"] is None` to `assert list(run)[-9] == "release" and run["release"] is None`.
   - `engine/tests/test_status.py`, in `test_a_working_run_has_a_state_and_no_problem`: change `assert list(run)[-7:] == ["run_state", "problem", "actor", "why", "kind", "reply", "problems"]` to `assert list(run)[-8:] == ["run_state", "problem", "actor", "why", "kind", "reply", "problems", "worktree_own"]`.
   - `engine/tests/test_track_reply.py` line 71, in `test_waiting_takes_a_prompt`: change `list(snap(card))[-2:] == ["reply", "problems"]` to `list(snap(card))[-3:] == ["reply", "problems", "worktree_own"]`.

3. In `engine/muster/status.py`:

   a. Add `from pathlib import Path` after `import time`.

   b. After the `LASTING = ...` line, add:

   ```python
   OWN_WAIT = 5  # seconds the git call of worktree_own may take: Home polls status, so a hung worktree must not stall it
   ```

   c. Add this function after `unchecked()`:

   ```python
   def worktree_own(card, path):
       """True when the run's recorded worktree exists and its git dir's card mark names this card: the launch's owner
       mark (launcher.OWNER_FILE, the check launcher.take_worktree makes) or a Full access run's link (core.CARD_FILE,
       the check track.make makes). `git worktree remove` deletes the git dir, so a new worktree on a reused branch name,
       even at the same path, has neither mark for the old card (#504). Its one git call takes at most OWN_WAIT s."""
       from . import launcher  # lazy: launcher imports states, and states imports status

       if not path or not Path(path).is_dir():
           return False
       try:
           with core.limited(OWN_WAIT):
               git_dir, owner = launcher.owner_of(path)
       except (core.CommandError, OSError, ValueError):
           return False
       if isinstance(owner, dict) and owner.get("owner") == card:
           return True
       try:
           link = json.loads((git_dir / core.CARD_FILE).read_text())
       except (OSError, ValueError):
           return False
       return isinstance(link, dict) and link.get("card") == card
   ```

   d. In `snapshot()`, replace:

   ```python
           try:
               found.append({**entry(card, rec, file, now, waits, board, requests), "problems": rec.get("problems") or []})
   ```

   with:

   ```python
           try:
               got = entry(card, rec, file, now, waits, board, requests)
               found.append({**got, "problems": rec.get("problems") or [], "worktree_own": worktree_own(card, got["worktree"])})
   ```

   Do not name the variable `row`: `snapshot()` already defines a function `row`.

4. In `engine/tests/contract/status/files.json`, `engine/tests/contract/status/hermes.json` and `engine/tests/contract/status/release.json`, every run object ends with the line `      "problems": []` (six spaces). There are 7 such lines (3, 1 and 3). Replace each of them with these two lines:

   ```
         "problems": [],
         "worktree_own": false
   ```

   Do not touch the top-level `"problems"` key (two spaces of indent). False is right: no fixture's worktree path exists. `test_status_fixtures_have_the_shape_the_engine_prints` in `engine/tests/test_contract.py` compares only the shape (a bool), so it needs no edit.

5. In `herdr/mods/forge/contract.test.js`, in the test `status: the fixtures carry the version and the keys Home reads`, add `"worktree_own"` as the last item of the `RUN` array (after `"problems"`). In the same test, add this line inside the `for (const r of s.runs)` loop, after the `assert.ok(typeof r.locked_in === "boolean" ...)` line:

   ```js
         assert.equal(typeof r.worktree_own, "boolean", name);
   ```

6. In `docs/muster/reference.md`, in the `muster status --json` item (line 607), replace the words `` and `reply` (the last key: true when `muster reply` would send now, otherwise false; Home shows Reply when it is true). `` with:

   ```
   and `reply` (true when `muster reply` would send now, otherwise false; Home shows Reply when it is true), then `problems`, then `worktree_own` (the last key: true when the run's recorded `worktree` exists and its git dir's card mark names this run's card, either the launch's `muster-launch-owner.json` or a Full access run's `muster-card.json`; otherwise false. Its one git call takes at most 5 s. Home lets a run with a `run_state`, and the merged pull request matched to that run, claim a worktree only when it is true; a status with no `worktree_own` key keeps Home's earlier rules). 
   ```

7. Run `cd engine && uv run ruff check muster tests` and fix what it reports.

**Verify:** `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py tests/test_track_reply.py && node --test herdr/mods/forge/contract.test.js`

## Task 2

**Home lets a run claim a worktree only when the engine says it owns it**

- **Exists because:** without it, `tracks()` gives a new worktree on a reused branch name the old run and its merged pull request by commit time alone, so the new worktree shows Done and offers "Remove worktree" (#504).
- **Model:** `sonnet`
- **Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/engine-answer.test.js`, `herdr/mods/forge/AGENTS.md`.
- **Interfaces:** takes the status key `worktree_own` (a boolean, the last key of each run in `muster status --json`; true when the run's recorded worktree exists and its git dir's card mark names the run's card). An engine older than this change does not print it. `runs()` gives each run a new field `worktreeOwn`: `true` or `false` when the status prints a boolean, else `null` (unknown). `tracks()` keeps its inputs and outputs. A run object built by hand with no `worktreeOwn` field (as many tests do) counts as unknown. Web Home (`home/`) imports `model.js`, so its tests must still pass.
- **Pattern:** `lockedIn: r.locked_in === true` and `reply: r.reply === true` in `runs()` read one status key each. `runPr()` in `model.js` matches a pull request to a run. Walk cases are added with `hand(...)` in `engine-answer.test.js`, one per issue, and each new case raises the walk's cap by one (as `docs/decisions/2026-12-11-home-shows-engine-problems.md` did). Read `herdr/mods/forge/AGENTS.md` first. Home adds no cache and no rule of its own: it keeps `over()` and `stale()` as they are and adds only the `worktree_own` gate.

Why a missing key is unknown, not false: the `muster` on PATH and the Hermes plugin ship apart from Home. If Home read a missing key as false, every live run of an older engine would leave its worktree, and that worktree would offer Start next to a working agent. So a missing key keeps the rules Home has today. Every engine that prints the key gets the human's rule: claim only when it is true.

Steps, test first:

1. In `herdr/mods/forge/model.test.js`, add these two tests just before the test `runLive: a run whose agent is or may be at work owns its worktree; ended, turn, reviewed and finished do not`. `runs`, `tracks` and `nextStep` are already imported in this file (`nextStep` comes from the `import { draftArgs, removeTask, nextStep, ... }` line; imports are hoisted), so add no import.

   ```js
   test("runs: worktree_own is true or false only when the status prints a boolean; an older engine that leaves it out gives null", () => {
     const own = (v) => runs({ api: 3, runs: [{ card: "t_1", branch: "feat/x", worktree_own: v }], requests: [] }, "files").runs[0].worktreeOwn;
     assert.equal(own(true), true); assert.equal(own(false), false); assert.equal(own(undefined), null); assert.equal(own("yes"), null);
   });
   test("a new worktree on a reused branch name is not the old run's: no run, no merged pull request, no Remove worktree (#504)", () => {
     const path = "/wt/forge/feat-x", url = "https://github.com/o/r/pull/9";
     const merged = Date.parse("2026-12-01T10:00:00Z") / 1000, now = Date.parse("2026-12-02T10:00:00Z");
     const oldRun = { backend: "files", card: "t_old", repo: "o/r", clone: "/r", branch: "feat/x", worktree: path, kind: "full-access", state: "live", runState: "live",
       actor: null, why: "live", text: "", pr: url, title: "X", at: merged + 3600, release: null, worktreeOwn: false }; // the engine touched the run after the merge
     const oldPr = { id: "PR_9", number: 9, url, state: "MERGED", headRefName: "feat/x", mergedAt: new Date(merged * 1000).toISOString(), body: "", title: "X" };
     const track = (head, run = oldRun) => tracks({ worktrees: [{ path: "/r", branch: "main", main: true }, { path, branch: "feat/x", main: false }],
       prs: [oldPr], runs: [run], requests: [], agents: [], ages: { [path]: head }, ahead: { [path]: 0 }, now, root: "/r", nwo: "o/r" })[0];
     for (const head of [merged, merged + 600]) { // HEAD is the old run's own squash commit; HEAD is a newer main tip, still older than the run's last activity
       const t = track(head);
       assert.equal(t.run, null, String(head)); assert.equal(t.pr, null); assert.equal(t.merged, false);
       assert.notEqual(t.group, "done"); assert.notEqual(nextStep(t).kind, "remove");
     }
     const mine = track(merged, { ...oldRun, worktreeOwn: true }); // the same facts, and the engine says the worktree is the run's
     assert.equal(mine.run.card, "t_old"); assert.equal(mine.pr.number, 9); assert.equal(mine.merged, true); assert.equal(nextStep(mine).kind, "remove");
     const older = track(merged, { ...oldRun, worktreeOwn: null }); // an engine older than worktree_own: today's rules, unchanged
     assert.equal(older.run.card, "t_old"); assert.equal(older.merged, true);
   });
   ```

   Run `node --test herdr/mods/forge/model.test.js`: the two new tests fail.

2. In `herdr/mods/forge/engine-answer.test.js`:

   a. Change the import `import { musterEntry, homeRow } from "./model.js";` to `import { musterEntry, homeRow, nextStep } from "./model.js";`.

   b. Add this walk case just before the case `hand("working, the engine reports a failure on its card: one row under Needs you", ...)`:

   ```js
   hand("a new worktree on a reused branch name: the old merged run does not claim it (#504)",
     { card: "t_h12", branch: "feat/reused", state: "merged:done", text: "✅ PR #67 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(67).url, worktree_own: false },
     { worktree: true, prs: [pr(67, { headRefName: "feat/reused", state: "MERGED", mergedAt: "2026-12-09T10:00:00Z" })] },
     ({ all }) => {
       const tree = all.filter((x) => x.item.path && x.item.branch === "feat/reused"); // the new worktree's row
       assert.equal(tree.length, 1); assert.notEqual(tree[0].lane, "done");
       assert.equal(tree[0].item.run, null); assert.equal(tree[0].item.pr, null); assert.equal(tree[0].item.merged, false);
       assert.notEqual(nextStep(tree[0].item).kind, "remove");
     });
   ```

   Which row the check reads: `place()` walks the lanes in the order needs, flight, planned, done, and stops at the first item whose `run.card` is `t_h12` or whose branch is `feat/reused` with a path. `all` holds every item up to and including that one. I ran this case with the fix: `place()` stops at the worktree's row (lane `flight`, `path` `/r/wt/reused`, no run), before any Done row. So the check finds the worktree's row in `all`. If `tree.length` is 0, `place()` stopped first at a row of the old run: that means the fix still lets the old run reach the worktree's lane. Fix `model.js`, not the test.

   c. Do not change the `run` helper. Its runs have no `worktree_own` key, so Home reads them as unknown and keeps today's rules. The other cases pass unchanged (I ran them).

   d. Change `test("the walk holds at most 18 cases", () => assert.ok(CASES.length <= 18, String(CASES.length)));` to `test("the walk holds at most 19 cases", () => assert.ok(CASES.length <= 19, String(CASES.length)));`.

   e. In the header comment, change `the cases by hand add 11.` to `the cases by hand add 12.`. In Table 1, add this row after the row `| merged run, its bot pull request in no list: one row, on the worktree | agrees  | -     |`:

   ```
   // | a new worktree on a reused branch name: the old merged run does not claim it | agrees | #504 |
   ```

   Run `node --test herdr/mods/forge/engine-answer.test.js`: the new case fails (the worktree's row is under Done and has the old run).

3. In `herdr/mods/forge/model.js`:

   a. In `runs()`, on the line that starts `kind: str(r.kind), reply: r.reply === true,`, add this after `reply: r.reply === true,`:

   ```js
    worktreeOwn: typeof r.worktree_own === "boolean" ? r.worktree_own : null,
   ```

   Above `export function runs(status, backend) {`, after the comment line `// lockedIn: only an explicit true counts, ...`, add:

   ```js
   // worktreeOwn: the engine's worktree_own when it prints a boolean; null when it prints none (an engine older than #504), which keeps the rules tracks() had before.
   ```

   b. After the `const over = ...` line (line 92), add:

   ```js
   // A run with a run state claims a worktree only when the engine says that worktree's git dir names its card (status key worktree_own, #504):
   // a new worktree on a reused branch name is not the old run's, whatever the commit times say. null (an engine that prints no worktree_own) and a run with no run state keep the rules below.
   const claims = (r) => !covered(r) || r.worktreeOwn !== false;
   ```

   c. In `tracks()`, after the `const stale = ...` line and before the `const pr = ...` line, add:

   ```js
       const disowned = (p) => (input.runs ?? []).some((r) => covered(r) && !claims(r) && runPr(p, r, input.nwo)) && !(input.runs ?? []).some((r) => covered(r) && claims(r) && runPr(p, r, input.nwo)); // the merged pull request of a run that does not own this worktree: an earlier track that reused the branch name
   ```

   It must come before `const pr`: `pr` uses it. Then change the `const pr = ...` line so the merged pull request also needs `!disowned(p)`:

   ```js
       const pr = w.branch ? mine.find((p) => p.state === "OPEN") ?? mine.find((p) => p.state === "MERGED" && !stale(p) && !disowned(p)) ?? null : null; // a paused track's closed draft PR is history, not state
   ```

   Keep the comment that follows `stale` as it is. In the `const run = ...` line, change `runFor(input.runs, { root: input.root, nwo: input.nwo }, w.branch)` to `runFor((input.runs ?? []).filter(claims), { root: input.root, nwo: input.nwo }, w.branch)`. Change nothing else on that line. `runPr` and `prNumber` are declared later in the file; that is fine, because `tracks()` runs after the module has loaded.

4. Run `node --test herdr/mods/forge/*.test.js home/*.test.js`. All tests pass; no existing test needs a change. (I ran this with steps 1-3 applied: 280 pass, 0 fail, 3 skipped. Tests such as `covered run nobody acts on, its bot pull request in no list: ...` in `model.test.js` build runs with no `worktreeOwn`; those count as unknown and keep today's rules.) If a test fails, do not add `worktreeOwn` to it and do not change an assertion: compare your `model.js` with step 3.

5. In `herdr/mods/forge/AGENTS.md`, in the second paragraph, after the sentence that ends `the engine's `reply` key does.`, add: ``A run with a `run_state`, and the merged pull request matched to it, claims a worktree only when the engine's `worktree_own` key is true (`claims` in `model.js`, #504); a status with no `worktree_own` key (an older engine) keeps the earlier rules. Home keeps no rule of its own for that.``

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/engine-answer.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js home/server.test.js home/reply.test.js home/adapter.test.js home/answer.test.js home/backlog.test.js home/herdr-app.test.js home/start.test.js`

## Not in this plan

- `over()` and `stale()` stay as they are. With `worktree_own`, they no longer decide the #504 case for an engine that prints the key, but the human asked for no Home rule change beyond the gate. They still serve a status with no `worktree_own`. Removing them is its own change.
- A launch writes its owner mark right after the multiplexer makes the worktree (`engine/muster/launcher.py:313-314`). For that short time the run reads `worktree_own: false` and shows as its own row. The next status read shows it on its worktree. The agent has not opened yet in that time.

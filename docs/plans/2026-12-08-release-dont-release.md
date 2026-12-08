# Don't release: close a Release request for good

Goal: the standing Release request ("Release what is waiting") gets a second choice, `Don't release`, that closes it and does not bring it back for those changes; Home's needs-you row for a release that carries several changes names them all.

**Design:** `docs/decisions/2026-12-08-release-dont-release.md`

Branch: `feat/release-dont-release`

Whole-feature verify: `bash scripts/test-engine.sh tests/test_release.py tests/test_states.py tests/test_state_walk.py && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js && node --test home/*.test.js && bash hooks/glossary.test.sh`

Followed: `docs/decisions/2026-12-07-one-run-state.md` (states table and walks), `docs/decisions/2026-12-04-ci-and-production-releases.md`, `docs/learnings.md` one-run-state lines (a table change ships with a walk through real code, entered where the engine enters: the pass and the tap).

## Task 1

**Engine: the Don't release choice, the `unreleased` change state and the `not-released` run state**

- **Exists because:** the standing request has only `Release now`, so it can never be closed without releasing.
- **Model:** `sonnet`
- **Files:** `engine/muster/release.py`, `engine/muster/states.py`, `engine/tests/test_release.py`, `engine/tests/test_states.py`, `engine/tests/test_state_walk.py`.
- **Interfaces given:** request choice label `Don't release` (constant `release.DONT`); change state `"unreleased"` in the repo's release record; `muster status --json` run `release.state` can be `"unreleased"` (`public()` passes it through unchanged); run state `not-released`.

Run every command from the worktree root. `bash scripts/test-engine.sh` changes into `engine/` itself, so its test paths are relative to `engine/` (`tests/test_release.py`). Never run pytest from the repo root.

### Steps, test first

1. In `engine/tests/test_release.py` (helpers `merged_and_asked`, `held`, `answer`, `changes`, `opened` at about lines 470-495; fixture `shipped`):
   - Update `test_hold_for_later_collects_into_one_standing_request`: `first["choices"] == [["Release now", "Don't release"]]`, and the last assertion becomes `text.endswith("This moves production to main as of PR #9.")`.
   - Add `test_dont_release_closes_the_standing_request_and_it_stays_closed`: `held(shipped, "t_1", 7)`; `held(shipped, "t_2", 9, "Import CSV")`; `rid = release.load("o/r")["standing"]`; `answer(rid, release.DONT)`; `release.releases()`. Assert: `decisions.load(rid)["status"] == "done"` and its `outcome` starts with `"Not released"`; `changes()[7]["state"] == changes()[9]["state"] == "unreleased"`; `release.load("o/r")["standing"] is None`; `shipped["gh"].branches["production"]` is unchanged from before the tap (read it before the tap); then `release.releases()` again and assert `release.load("o/r")["standing"] is None` and no open request has `release.ask == "waiting"` (`opened()`).
   - Add `test_the_next_merge_asks_again_and_a_release_carries_the_unreleased`: as above up to the Don't release tap and its pass; then `rid = merged_and_asked(shipped, "t_3", 11, "Search")`; assert `{"c7", "c9"} <= {e["sha"] for e in decisions.load(rid)["release"]["changes"]}` (`ask()` lists every commit between production and the new one, through `waiting()`; nothing here filters by state); `answer(rid, release.NOW)`; `release.releases()`; assert `changes()[7]["state"] == changes()[9]["state"] == changes()[11]["state"] == "deploying"`.
   - Add `test_a_refused_release_leaves_unreleased_changes_unreleased` (the refusal is made as in `test_a_refused_move_holds_the_changes_and_says_why`, about line 917): `held(shipped, "t_1", 7)`; `answer(release.load("o/r")["standing"], release.DONT)`; `release.releases()`; `rid = merged_and_asked(shipped, "t_2", 9, "Import CSV")`; `shipped.branches["production"] = ["c0", "hotfix"]` (production has a commit main does not, so the move is refused); `answer(rid, release.NOW)`; `release.releases()`. Assert `patches(shipped) == []`, `changes()[9]["state"] == "held"` and `changes()[7]["state"] == "unreleased"`.
   - Add `test_dont_release_also_closes_a_held_change_the_list_left_out`: `held(shipped, "t_1", 7)`; edit the saved record so a second change is `held` but not named in the standing request: `rec = release.load("o/r"); rec["changes"].append({**rec["changes"][0], "card": "t_x", "number": 8, "sha": "c8", "title": "Hand release"}); release.save(rec)` (its commit is already on production, so a compare never lists it); answer the standing request `release.DONT`; `release.releases()`. Assert both changes are `unreleased` and `release.load("o/r")["standing"] is None` after one more `release.releases()`.
2. In `engine/tests/test_states.py`: `test_change_fact` (about line 306) adds the case `("unreleased", "unreleased")`; `test_a_state_that_is_not_an_end_names_who_acts_next` (line ~61) expects `{"gone", "stopped", "recorded", "dismissed", "not-released"}` (nobody acts on a not-released run; a later release or cleanup moves it).
3. In `engine/tests/test_state_walk.py` (fixture `rship`, helpers `release_asked`, `state_of`; follow `test_merged_to_releasing` and, for a second run and pull request, `test_not_live_to_live`):
   - `@walks("merged", "not-released")` `test_merged_to_not_released`: `req = release_asked(rship, tmp_path)`; answer `release.LATER` with `decisions.transition(req["id"], ("open",), "answered", answer={"q": release.LATER})`; `release.releases()`; take the standing request id from `release.load("o/r")["standing"]`, answer it `release.DONT` the same way; `release.releases()`; assert `state_of(rship["card"]) == "not-released"`.
   - `@walks("not-released", "releasing")` `test_not_released_to_releasing(rship, tmp_path, monkeypatch)`: reach `not-released` as above. Then add a second run exactly as `test_not_live_to_live` (line ~804) does, from `import muster.progress as progress` through `rship["gh"].merge(2, "Fix it")` (the `fix` dict, the two `monkeypatch.setattr` lines for `status.records` and `status.cards`, the two `progress.touch` calls with `FIX`). Then `release.releases()`; `[req] = [r for r in decisions.for_run_card("t_fix", "question") if r["status"] == "open"]`; answer it `release.NOW`; `release.releases()`. Assert `release.load("o/r")["deploy"]["sha"] == "c2"` and `state_of(rship["card"]) == "releasing"` (production moved past the first run's commit `c1`, so its unreleased change is carried).
   - `@walks("not-released", "gone")` `test_not_released_to_gone`: reach `not-released` as above, then retire the run with the cleanup pass exactly as `test_live_to_gone` (line ~962) does from its `live` start; assert `state_of(rship["card"]) == "gone"`.
4. Run the verify; it fails.
5. `engine/muster/release.py`:
   - Line ~131: `HEADER, NOW, LATER, DONT = "Release", "Release now", "Hold for later", "Don't release"`.
   - `standing()` (~354): text ends `f"\n\nThis moves {rec['branch']} to {rec['base']} as of PR #{newest['number']}."` (drop " To keep holding, do nothing."). `options` gets a second entry `{"label": DONT, "description": "Nothing is released. This request closes and does not come back for these changes."}`; `choices` becomes `[[NOW, DONT]]`.
   - `settle_standing()` (~443): before the `else` branch add:
     ```python
     elif value == DONT:
         for c in rec["changes"]:  # every held change: a newer standing request replaces this one, so the human saw them all
             if c["state"] == "held":
                 c.update(state="unreleased", decision=None)
         save(rec)  # saved before the request ends: a replay after a crash finds nothing held and ends it the same way
         decisions.transition(req["id"], ("answered",), "done", outcome=NOT_RELEASED)
         rec["standing"] = None
         save(rec)
         return
     ```
     with `NOT_RELEASED = "Not released\nIt closes. The next merge asks again, and lists these too."` beside `HELD` (~396). The `else` outcome becomes `"Not understood\nTap Release now or Don't release."`.
   - `WAITING` (~468) becomes `("merged", "asked", "held", "unreleased")`, so `upto` and `begin_deploy` carry them in a later release. Leave `OWNED` as it is (cleanup may remove the worktree).
   - `refuse()` (~577): skip `unreleased` changes in the loop (`if c["state"] == "unreleased": continue` first), so a refused release leaves them as they were and makes no new run-state move.
   - `words()` (~1096): after the `held` branch add `if state == "unreleased": return f"unreleased:{sha}", f"⏸ {pr} merged · not released", False`.
6. `engine/muster/states.py`:
   - `FACTS["change"]` (~19) adds `"unreleased"` after `"waiting"`.
   - `CHANGE` (~145) adds `"unreleased": "unreleased"`.
   - `STATES`: after the `merged` row add `row("not-released", None, None, {"card": HELD, "step": AFTER, "change": ("unreleased",)})`.
   - `MOVES`: after `("merged", "releasing", ...)` add `("merged", "not-released", "A Don't release tap on the standing request. After: the change is unreleased and no standing request names it.")` and `("not-released", "releasing", "A later release moved the deploy branch past its commit. After: the change is deploying.")`. With the other `... -> gone` moves (~128-134) add `("not-released", "gone", "The cleanup pass's own rules.")`.
7. Run the verify. Also run `cd engine && uv run ruff check muster tests`. If the conftest state check reports another observed move, add the move it names only if this task's tap makes it; otherwise report it.

**Verify:** `bash scripts/test-engine.sh tests/test_release.py tests/test_states.py tests/test_state_walk.py`

## Task 2

**Docs and glossary for Don't release**

- **Exists because:** the manual and the glossary say the standing request has one choice and list no `unreleased` / `not-released` state; agents read these to explain Home.
- **Model:** `haiku`
- **Files:** `docs/muster/reference.md`, `docs/muster/setup.md`, `GLOSSARY.md`.
- **Interfaces taken:** from Task 1: choice `Don't release`, change state `unreleased`, run state `not-released`.

### Steps

1. `docs/muster/reference.md`:
   - In the release record paragraph (~235-240), in the list of change states, after `held` add: ``unreleased` (the human tapped Don't release; the next release carries it)`.
   - In the Release requests table (~427-439), the "Changes are held (\"Release what is waiting\")" row: replace "To keep holding, do nothing" with nothing more than its `Release now` text, and add a row right under it: `| | | \`Don't release\` | Releases nothing. The request closes and does not come back for those changes. The next merge asks again and lists them |` (match the column count of the rows around it).
2. `docs/muster/setup.md` (~404-406): replace "with one choice, `Release now`. To keep holding, do nothing." with "with two choices, `Release now` and `Don't release`. `Don't release` closes it for those changes: nothing comes back until the next merge, whose request lists them too."
3. `GLOSSARY.md`, **Run state** list: after the `- merged:` line add `- not-released: the human tapped Don't release on the held changes; nobody acts next, and the next release carries it.`

**Verify:** `grep -q "Don't release" docs/muster/reference.md && grep -q "Don't release" docs/muster/setup.md && grep -q "^- not-released:" GLOSSARY.md && ! grep -q "To keep holding, do nothing" docs/muster/reference.md docs/muster/setup.md && bash hooks/glossary.test.sh`

## Task 3

**Home: the needs-you row names every change a release carries, and knows `unreleased`**

- **Exists because:** the row takes its title from the newest change's pull request only, so on 2026-12-08 two hand-merged commits in the release were invisible; and Home has no word for an `unreleased` run.
- **Model:** `sonnet`
- **Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`.
- **Interfaces taken:** a request's `release` is normalized at `model.js` ~187 as `{ ask, branch, changes }`, each change `{ number, title, sha }` from the engine (`number` null for a commit with no pull request). Run `release.state` may be `"unreleased"` (Task 1). Web Home (`home/page.js` `rowHtml`) draws `homeRow`'s `title` and `meta` and one button per choice, so it needs no change.

### Steps, test first

1. In `herdr/mods/forge/model.test.js`, next to the test "release: a merged PR with no worktree is one row…" (~898), using `mergedHome` (~881) and `ASK`:
   - Test "release: a release request with several changes names them all": `run = { state: "waiting", release: { branch: "production", state: "held", deploy: null } }`; requests `[{ ...ASK, run_card: "t_5", release: { ask: "waiting", branch: "production", changes: [{ number: null, title: "Ruff in CI for the engine (#394) (#399)", sha: "11dad1bbdb" }, { number: null, title: "Blame skips the engine lint cleanup (#400) (#403)", sha: "9e1a40c6f7" }, { number: 404, title: "A check for a test defined twice in one engine test file", sha: "d599b669" }] } }]`. Assert one row, lane `needs`, `title === "Release 3 changes to production"`, and `meta === "r · 11dad1b Ruff in CI for the engine (#394) (#399) · 9e1a40c Blame skips the engine lint cleanup (#400) (#403) · PR #404 A check for a test defined twice in one engine test file"`.
   - Same test, a second case: `ask: "waiting"` with one change gets the same `title` and `meta` as the same `mergedHome` call whose request has no `changes` (compute that row in the test and compare; the title is `"Faster list"`).
   - Same test, a third case: `ask: "release"` with two changes gets `"Release 2 changes to production"`.
   - In "release: a Done row keeps its word…" (~890) add `["finished", "unreleased"]` to the list of pairs; it expects `releaseWord("unreleased")` to be `"not released"`.
2. Run the verify; it fails.
3. `herdr/mods/forge/model.js`:
   - `releaseWord` (~84): add `unreleased: "not released"`.
   - `archivable` (~225): add `"unreleased"` to the list of settled release states.
   - `RUN_SETTLED` (~82): add `"unreleased"` (the engine's progress key `unreleased:<sha>` makes the run's `state` read `unreleased`, as `held:<sha>` reads `held`). Add a test beside the `held` case of "release: a Done row keeps its word…": a run with `state: "unreleased", release: { branch: "production", state: "unreleased", deploy: null }` is one `done` row, worktree there or gone.
   - In `homeRow`'s run branch (~541-545), before the `return`:
     ```js
     const rel = it.requests?.find((q) => q.release && ["waiting", "release"].includes(q.release.ask) && (q.release.changes?.length ?? 0) > 1)?.release;
     const carries = rel ? rel.changes.map((c) => c.number != null ? `PR #${c.number} ${c.title}` : `${String(c.sha).slice(0, 7)} ${c.title}`) : null;
     ```
     and in the returned object use `title: rel ? `Release ${rel.changes.length} changes to ${rel.branch}` : (it.pr?.title ?? it.run.title ?? title)` and `meta: rel ? meta(...carries) : meta(...runLine(it))`. Everything else in that return stays. The "Your decision … since" text is left out on purpose for these rows: the design's mockup names only the changes. (`meta` already puts the repo first and joins with " · "; the native and web views cut a long line when drawn.)
4. Run the verify. Also run `node --test home/*.test.js` (web Home imports `model.js`).

**Verify:** `node --test herdr/mods/forge/model.test.js && node --test home/*.test.js`

## Not in this plan

- Don't release on the one-change request (it has Hold for later).
- Rebase: PR #414 also edits `herdr/mods/forge/model.js` (`tracks()`, not `homeRow`); rebase on `main` before review if it has merged.

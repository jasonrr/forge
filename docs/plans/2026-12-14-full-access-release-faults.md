# Four release faults of a Full access run (#590, #591, #592, #593)

**Goal:** a Full access worktree that merges more than one pull request loses no Release request, a held change gives way to the newer pull request, and a Sandboxed launch does not end a run whose release is not settled.

**Design:** `docs/decisions/2026-12-14-full-access-release-faults.md`

**Branch:** `fix/full-access-release-faults`

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && bash hooks/glossary.test.sh`

**For every task.** Paths are from the worktree root. Engine rules: `engine/AGENTS.md`. When `engine/.venv` is missing, run `cd engine && uv sync` once. Run engine tests only with `bash scripts/test-engine.sh tests/<file>`, never pytest from the root. No new record, no stored state for a Full access run, no new step in the flush. Use the words of `GLOSSARY.md` in new text (say "run" and "request"; the identifier `card` stays in code). A test must fail before the change and pass after it: run it before you change the code and say what it printed.

**Followed.** `docs/decisions/2026-12-14-full-access-release.md` (one change for each run; `track.unsettled`). `docs/learnings.md` :29 (a pull request picked by state lets a branch name that is used again take an old merged one: keep the `closed_before` filter on every new pick), :870 (a read that replaces "merged is final" must be bounded: here it is made only directly before a run is retired), :1009 (test a "one request" rule with three runs), :1010 (when a list can become empty, read each place that takes its first entry). Test patterns: `engine/tests/test_track_sweep.py` (`Gh`, `pull`, `make`, `saved_pr`, the fixture `deploys`, `ended`), `engine/tests/test_track_walk.py` (the fixture `ships` :279, `ReleaseGh.opens`/`.merge`, `tap`, `builds`, `passes`, `asked`, `remove`, `seen`, `ends`, and the walk `test_a_second_pull_request_of_the_worktree_is_released_after_the_first` :372), `engine/tests/test_release.py` (`full_access` :458, `shipped`, `changes`, `opened`, `held` :544, `deploy_run` :1711; a release refused for CI: `gh.ci["c<n>"] = [deploy_run(conclusion="failure")]` before the answer, as near :1097).

## Task 1
**The reading names the newest merged pull request**

**Exists because:** `track.read_pr` saves one pull request, and an open one wins, so a merged one beside it is unknown to every reader (#591). Tasks 3 and 4 need the name.

**Model:** sonnet

**Files:** `engine/muster/track.py`, `engine/tests/test_track_sweep.py`, `docs/muster/architecture.md` (the row for `pr.json`, near :100).

**Gives:** the key `last_merged` in `runs/<id>/pr.json`, and `track.merged_of(pr)`.

**Steps, test first:**
1. Tests in `engine/tests/test_track_sweep.py` (use `Gh`, `pull`, `make`, `saved_pr`):
   - open #5 and merged #3 of the branch: the reading is #5 (as today) and `last_merged == {"number": 3, "url": <the url of #3>}`;
   - only merged #3: the reading is #3, state `merged`, and `last_merged` names #3;
   - merged #3 and merged #7: `last_merged` names the one that merged last (by `mergedAt`; give `pull` the field), also when that is the lower number;
   - no merged pull request (none at all, or one draft): the reading has **no** key `last_merged` (the asserts on a whole reading at :69-:70 and in the draft test at :73-:79 stay as they are);
   - a merged pull request that `closed_before` filters out (closed before the run's `made`) is not `last_merged`;
   - a read that fails keeps the saved `last_merged` (the `{**saved, "tried": now}` write; the test of a failed read is near :142), and `track.reread` keeps it;
   - `track.merged_of`: a reading with `last_merged` gives that dict; a reading with no such key and state `merged` gives `{"number": <its number>, "url": <its url>}` (a reading saved before this change); any other reading, and `{"state": "none"}`, gives `None`.
2. In `read_pr`, after `ours` is made: the entry of `ours` whose `state` is `"MERGED"` that merged last (`max` by `(p.get("mergedAt") or "", p["number"])`; `mergedAt` is in `pulls.FIELDS`). When there is one, `got` gains `"last_merged": {"number": ..., "url": ...}`. The pick does not change.
3. Add `merged_of(pr)` beside `pr_of`, with a one-line docstring that says why the second branch exists (a reading saved before the key).
4. In `docs/muster/architecture.md`, the row for `pr.json` names `last_merged` in the style of the row.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py`

## Task 2
**A held change gives way to the run's newer merged pull request**

**Exists because:** `release.merged_own` keeps the newer merged pull request out while the run's change is `held`, so after a refused release the one Release request offers a change that is refused each time (#590). The human decided on 2026-12-14 that the newer one replaces the held one.

**Model:** opus

**Files:** `engine/muster/release.py` (`merged_own`, its docstring), `engine/tests/test_release.py`, `engine/tests/test_track_walk.py`.

**Steps, test first:**
1. `engine/tests/test_release.py` :498, `test_a_second_pull_request_of_a_full_access_run_waits_until_the_first_is_settled`: the parameter `("held", False)` becomes `("held", True)`. Rename the test so that its name is still true (a second pull request waits while the first is merged, asked about or deploying).
2. A new test there with three runs (learning :1009): `t_1` is a Full access run (`full_access` :458) whose change #7 a refused release held: `shipped.ci["c7"] = [deploy_run(conclusion="failure")]`, then the request of #7 answered with `release.NOW` (`answer`), then `release.releases()`, as the tests near :1085-:1112 do; assert `changes()[7]["state"] == "held"` before you go on. `t_2` and `t_3` each have a held change (`held` :544). Then #9 of `t_1` merges and `release.releases()` runs. Assert: the changes of `t_1` are only #9; exactly one release request is open for the repository (`opened()`); it is #9's (`req["release"]["sha"]` is #9's commit) and its `release.changes` hold the commits of #7 and of the other held changes; no request that names only #7 is open. The entry of #7's commit reads as the code words a commit with no change: add no code for its words.
   A third test: the standing request of the held #7 is answered `release.NOW` **before** `release.releases()` reads the merge of #9. After the pass: nothing was released by that tap (`patches(shipped) == []`), that request is done with the "Out of date" outcome of `settle_standing`, and one open request asks about #9.
   A fourth test: a held #7 with a saved decision (`changes()[7]["decision"] == "release"`, written into the record) is **not** replaced by a merged #9 (step 4).
3. A walk in `engine/tests/test_track_walk.py` with `ships`, as issue #590 tells it: tap Merge on #3; `passes`; make CI fail on `c3`; `asked(card, release.NOW)`; `passes`; the row's words are the held words of `release.words` (`⏸ PR #3 merged · held for later`). Then `s["gh"].opens(5)`, `passes`, `s["gh"].merge(5, "Change 5")`, CI passes on `c5`, `passes` until the record is still. Assert: the changes are `[(5, "asked")]`; one open release question for the run, and its text names PR #5; `asked(card, release.NOW)` is not refused, and after the deploy run (`s["gh"].runs["c5"] = [deploy_run()]`) the row reads live with "PR #5". Do the same once more with `remove(s)` before #5's release is answered: the run is not retired until the release is settled (`ends(s, True)` after it).
4. In `merged_own`, `old["state"] == "held"` becomes `old["state"] == "held" and old["decision"]`: a held change gives way, but not while a tap on it is being performed (`settle_standing` saved `decision`; `newest_held` reads the same field). The rule is then: no enrolment when the run is retired or its reading names no merged pull request; none when the run's change is that same pull request, is held with a saved decision, or `owns(card)`. Write the docstring to say that: a second pull request waits while the first is merged, asked about, deploying or not live and not answered, and takes the place of one that is settled or held.
5. Read `discover`'s replace code (:323-:326), `ask`, `roll_up` and `standing` for what a held change that leaves the record does to the standing request, to `rec["refused"]` and to `rec["deploy"]["cards"]` (learning :1010). When a test of step 2 or 3 shows a request left open for the old change, or two open requests, fix it in the function that owns that list, and say so in your report as a deviation. Do not change what an asked or deploying change does.

**Verify:** `bash scripts/test-engine.sh tests/test_release.py tests/test_track_walk.py`

## Task 3
**A merged pull request is taken in while an open one is the pick**

**Exists because:** with #3 merged and #5 open before the next read, the reading says #5, `release.merged_own` sees no merge, and #3 gets no Release request (#591).

**Model:** sonnet

**Files:** `engine/muster/release.py` (`merged_own`), `engine/muster/track.py` (the last line of `unsettled`), `engine/tests/test_release.py`, `engine/tests/test_track_walk.py`.

**Takes:** `track.merged_of` (Task 1), `merged_own` as Task 2 left it.

**Steps, test first:**
1. `engine/tests/test_release.py`: with `full_access(shipped, "t_1", 5, state="ready")`, then its `pr.json` written again by hand with `last_merged` for #3 (`core.save_json(runs.run_dir("t_1") / "pr.json", {...})`: `full_access` cannot write the key), and #3 merged on the fake GitHub (`shipped.merge(3, ...)`), `release.releases()` enrols #3 and asks about it; a second `release.releases()` changes nothing (the change is that same pull request). A reading with no `last_merged` and state `merged` (as `full_access` writes it) is enrolled as today.
2. A walk in `engine/tests/test_track_walk.py` with `ships`, as issue #591 tells it: `s["gh"].merge(3, "Change 3")` (a merge on GitHub, no tap) and `s["gh"].opens(5)` with no `passes` between them, then `passes`. Assert: the changes are `[(3, "asked")]`; one open release question for the run, naming PR #3; the row is PR #5's (`run["pr"].endswith("/5")` and `run["release"] is None`, as the walk at :372 asserts for the same state). Then the same with `remove(s)` directly after `opens(5)`: the run is not retired, and the row reads "PR #3" with the human as actor.
3. `merged_own`: `merged = track.merged_of(pr)`; `None` when the run is retired or `merged` is `None`; `None` when `old` and (`old["number"] == merged["number"]` or `owns(card)`); else `merged["url"]`.
4. `track.unsettled`, its last line only: `merged = merged_of(pr)`, and the line returns `release.owns(card) or bool(merged and release.awaited(card, run["repo"], merged["number"]))`. Leave the forced read above it as it is (Task 4 changes it).
5. `grep -n '"merged"' engine/muster/release.py engine/muster/track.py engine/muster/status.py engine/muster/cleanup.py`: of the lines that test a reading's state, change no other reader. `track.answer`, `track.change_of` and `track.read_pr` keep the reading's own state (the row is the pick's row). Name in your report any reader that you think is wrong, and do not change it.

**Verify:** `bash scripts/test-engine.sh tests/test_release.py tests/test_track_walk.py tests/test_track_sweep.py`

## Task 4
**GitHub is read once more before a run with no worktree is retired**

**Exists because:** a saved reading that says `merged` is final once the worktree is gone, so a pull request that opened and merged after the last read is never seen and the run is retired (#592). The read must not take in a younger run's pull request (the guard).

**Model:** opus

**Files:** `engine/muster/track.py` (`unsettled`, `read_pr`, a new `younger`), `engine/muster/release.py` (a new `follows`, used by `awaited`), `engine/tests/test_track_sweep.py`, `engine/tests/test_track_walk.py`.

**Takes:** `track.merged_of` (Task 1), `unsettled`'s last line (Task 3).

**Steps, test first:**
1. Tests in `engine/tests/test_track_sweep.py` (fixture `deploys`, `ended`, `Gh` and its `calls`):
   - a run whose worktree is gone, whose reading is merged #3, and whose change #3 is settled (state `unreleased` in the record, as the test at :220-:228 writes it at :225-:227): GitHub now lists merged #3 and merged #9 → the sweep does not retire it, the reading says #9, `gh.calls` rose by one;
   - the same, and GitHub lists only #3 → retired, after exactly one more call;
   - the same, and GitHub fails → not retired; the next sweep with GitHub working retires it;
   - a repository with no `deploy_branch` → retired with no call (as today);
   - while the change is not settled (`asked`) → no call (the test at :220-:228 keeps its `gh.calls == 1` at :223; its last line, `ended(NOW + 120)`, stays true and now makes one more call, so add `gh.calls == 2` there);
   - the guard: a second Full access run of the same repository and branch with a later `made` (`make(<another id>, <another path>, made=...)`: `make` takes the run's fields as keywords; give both runs a `made`) → the older run is retired with **no** call, with a merged reading and with a draft reading; a second run with an **earlier** `made`, or of another branch, changes nothing.
2. A walk in `engine/tests/test_track_walk.py` with `ships`, as issue #592 tells it: release #3 until its row is live. Then `s["gh"].opens(9)`, `s["gh"].merge(9, "Change 9")` and `remove(s)` with no `passes` between them. `passes`: the run is not retired; after the passes that the record needs, the changes are `[(9, "asked")]` and the row names PR #9. `asked(card, release.NOW)`, the deploy run, live, then `ends(s, True)`.
3. `release.follows(repo)`: true when the repository has a release record (`every()`) and `config.repo_value("release_rule", slug) != "never"`. `awaited` calls it for that part and gives the same answers as today.
4. `track.younger(card, run)`: true when `records()` holds another run with the same repository (lower case), the same `branch` and a `made` greater than this run's (`or 0` for a missing one; an equal `made` is not younger). A younger run whose retirement is not finished still counts: the read is skipped, which is the safe side.
5. `read_pr`: its test `saved.get("state") == "merged" and worktree_gone(run)` gains `and not force`.
6. `unsettled`, in this order: (a) when `release.owns(card)` or the reading's `merged_of` is `release.awaited` → `True`, no read; (b) else, when `release.follows(run["repo"])`, the reading's `at` is not `now`, and not `younger(card, run)` → `read_pr(run, now, force=True)`; when it asked GitHub and the reading's `at` is still not `now` (the read failed) → `True`; else the answer of (a) for the new reading; (c) else `False`. Write its docstring again to say this, that a run in a repository that releases now waits for one read of GitHub before it is retired (while GitHub cannot be read it stays, as a row in Done), and the cut test of the guard in one sentence: without it the older run takes in the pull request that the younger run merged (one commit, two changes, two rows).
7. `sweep` does not change. Check that `decisions.ASK_GITHUB = False` (most tests) still gives the answer of (a) with no read: `read_pr` returns `(saved, 0)`.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_track_walk.py tests/test_release.py`

## Task 5
**A Sandboxed launch is refused while the branch's Full access run waits for its release**

**Exists because:** `adhoc.launch_run` ends a Full access run whose worktree is gone and never asks `track.unsettled`, so the row of a release that is not settled goes, or a merged change is never asked about (#593). The human decided on 2026-12-14: refuse the launch.

**Model:** sonnet

**Files:** `engine/muster/adhoc.py` (`launch_run`, the loop near :944 and the `LaunchError` below it), `engine/tests/test_track_launch.py`, `engine/tests/test_track_walk.py`, `docs/muster/reference.md` only when it lists this refusal's words (`grep -n "already has run" docs/muster/*.md`).

**Takes:** `track.unsettled(card, run, now)` (Task 4).

**Steps, test first:**
1. `engine/tests/test_track_launch.py` (pattern :16-:38, `full_access`, `launch(clone)`): with `track.unsettled` made to answer `True` (`monkeypatch.setattr`), `launch(clone)` raises `core.LaunchError` whose text matches `"already has run " + CARD` and holds the words `release` and `new branch`; the run is not retired. With `unsettled` answering `False`, the test at :16 holds as today.
2. A walk in `engine/tests/test_track_walk.py` that drives `adhoc.launch_run` itself (the call at :226 and the fixtures `board, clone, srt` of :210) in a repository that releases: keep the fixtures `board, clone, srt` (do not use `ships`: it replaces `adhoc.launch_run`). Give the clone's repository a deploy branch with `config.settings.update(deploy_branch=[f"{<the clone's repo>}=production"])`, as `deploys` in `test_track_sweep.py` (:206-:212) does, and write its release record with no change for the run (`rec = release.load(<repo>)`, `core.save_json(release.path(<repo>), rec)`, the way `test_track_sweep.py` :224-:227 writes one). Make a Full access run on the branch that the launch will ask for (as :210-:222 does), write its `pr.json` as a merged pull request (`{"at": <now>, "state": "merged", "number": 3, "url": ...}`), and remove its worktree. `decisions.ASK_GITHUB` stays as the fixture has it (false), so no read is made. Assert: the launch raises `core.LaunchError` with those words; the run is not retired and is still in `status.snapshot()["runs"]`. Then settle the release: write a change for the run with the state `unreleased` into the record (`rec["changes"] = [{"card": <id>, "number": 3, "sha": "c3", "state": "unreleased"}]`, as :225-:227 of `test_track_sweep.py`); the same launch now works, and the old run's `retired["reason"]` is `"a Sandboxed run took the branch"`.
3. `launch_run`: the loop's test gains `and not track.unsettled(held, run, time.time())`. In the `if held:` below it, when the holder is a Full access run whose worktree is gone, the message is `f"{repo} {branch} already has run {held} (Full access): the release of its merged pull request is not settled, or GitHub could not be asked; answer the Release request, or use a new branch"`; every other holder keeps today's message.
4. `track.unsettled` can read GitHub once (at most `decisions.CHECKS_WAIT`, 8 s) under `launch.lock`. That is accepted: it is the same question the sweep asks, and a launch that skipped the read could end a run whose merge was not read yet. Say it in a comment on the loop's line.
5. `grep -rn "already has run\|muster recover" engine skills docs herdr home hooks`: every test and text that matches the old words must still hold (the new message keeps the start `already has run <id>`); change a text only when it quotes the whole old message for this case.

**Verify:** `bash scripts/test-engine.sh tests/test_track_launch.py tests/test_track_walk.py`

## Task 6
**The verdicts on ideas 4 to 7 are in the repository**

**Exists because:** the human said on 2026-12-14 that the verdicts go in with this pull request, so that a later architecture review does not name the same four ideas again. The file is written and not tracked.

**Model:** haiku

**Files:** `docs/decisions/2026-12-14-architecture-review-verdicts.md` (it exists in the worktree; change no word of it).

**Steps:**
1. `git add docs/decisions/2026-12-14-architecture-review-verdicts.md` and commit it with the message `Record why ideas 4 to 7 of the architecture review are not built`. No attribution line of any kind in the commit message.

**Verify:** `git ls-files --error-unmatch docs/decisions/2026-12-14-architecture-review-verdicts.md && bash hooks/glossary.test.sh docs/decisions/2026-12-14-architecture-review-verdicts.md`

## Not in this plan

- More than one change for a run in the release record; a newer pull request in place of a change that is asked about; a reading that lists every pull request; issue #563. The design's "Cut and why" says why.
- A held change that the run's newer pull request replaces when that newer one is not merged into the record's base (it is then `closed` in the record): this needs the repository's base in the settings to change between the two merges. Not guarded.
- A limit on how long a run waits for GitHub before it is retired: it would need a stored time. The run stays as a row in Done until one read works.
- The pull request closes #590, #591, #592 and #593.

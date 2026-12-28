# The end of a run's life, in the engine and in Home

## Problem

Issues #1020 to #1024 (all from the review of PR #1019) each name one way a Full access run ends badly. A review of the code on `main` at 63679f68 and of one week of run records (9 runs, all Full access) found that they share four root causes, and found about twenty more paths. The code was traced; nothing was reproduced live.

1. **Liveness is a yes/no guess.** A failed `ps`, a nested `claude -p` in the pane, a reused pane or a missing pid each read as "gone", or as "alive for ever". (#1020, #1021, #1022, plus four new paths.)
2. **Six rules pick "the session that decides the row".** `answer`, `status`, `report_facts`, `asking`, `reply_to` and `chat.session_of` each choose their own. (#1024, and wider: `updated_at` too.)
3. **`merged` and `unavailable` are checked before "is an agent alive or asking".** A live agent or an open question is then hidden. Seen in the records: `feat/home-app-icon` read `merged` for 14 hours while its agent asked about three fixes that never reached main.
4. **Archive and retire do not check, and do not finish.** Archive never looks at sessions. An archived worktree swallows every later session, so no row ever shows it. Home promises things the engine does not do. (#1023, and wider.)

Also seen in the records: three merged rows that nothing removes (one for 7 days), a run retired 17 seconds into its agent's turn because the agent removed its own worktree, and a merged PR (#1010) whose stored reading still says `ready`.

## Chosen approach

Five pull requests, each its own plan and track. 0 comes first, so the fixes can be checked against its record. 1, 2 and 3 each stand alone, in that order. 4 comes after 2 and 3, since it reads their new states.

### PR 0 — A write-only journal of state changes (engine)

Jason approved this on 2026-12-28. The review could not confirm or rule out the #1022 flip-flop, see a run's state just before it retired, or see any PR reading but the last. Row state is recomputed on each read and never stored.

- One append-only file of JSON lines for each run. First check whether the lines belong in the run's existing `prompt-seen.jsonl`.
- A line when `gone` is set or cleared, with the reason (pid dead, owner mismatch, `ps` failed).
- A line when a session ends, and when a run retires, with the row state just before and the count of live sessions.
- A line when the PR reading changes.
- A line when the sweep's computed row state differs from the last one it logged.
- Writers are the sweep and the hooks. A status read never writes.
- **Nothing reads it to show state.** It is a log for people and for tests.
- **It must not slow or fail a hook.** A line is written only when something changes, so most hook events write nothing. Each line is one `write` to a file opened with `O_APPEND`: no lock, no read first, and every error is swallowed. Planning measures that write in the hook path. Only if it shows up there does the write move to a detached process; a hook is a short process, so a background thread could be cut off before it writes.
- No rotation: the file lives and dies with its run folder.
- Test: each kind of line is written once, and a journal that cannot be opened changes no hook result.

### PR 1 — Liveness has three answers: alive, dead, unknown (engine)

- `alive` in `track.py` and the two owner checks (`multiplexers/__init__.py:368`, `herdr_core.py:125`) answer "unknown" when `ps` fails. Unknown never sets `gone`. Closes #1022.
- A live saved pid counts before the pane owner check, so a nested agent does not end its parent.
- The sweep checks the process of a quiet working session too. Closes #1020.
- `ask` and `stop` clear `gone`, as prompt and tool events already do.
- `hooks/track.sh` sends the Codex pid whenever `reporter_proven` is true. Closes #1021 for new sessions. (Claude, pi and omp always send one.)
- A session with no pid and no address counts as alive for 24 hours after its last event, then as ended. This is the rule for old session files.
- A session that ran `/clear` and whose process lives still counts as present.
- The liveness check gives its reason from its own reading, and `why_not_alive` (added in PR 0 for the journal) is removed. Closes #1034. A `ps` that fails inside the multiplexer's owner lookup is logged as `ps-failed`, not `owner`.
- Each new answer writes its journal line: a check that came back "unknown" is logged once when it starts and once when it ends, not on each sweep.
- One test for each bullet.

### PR 2 — One deciding session, and a live agent outranks a merged PR (engine)

- One function returns the deciding session. `answer`, `status.py`, `report_facts.py` and `updated_at` all use it. Closes #1024.
- In `answer`, asking and working are checked before `merged` and `unavailable`. A merged run with a live agent reads `asking` or `working`, with the merge named in `why`.
- A git timeout reads `unknown`, not `unavailable`. Archive is not offered on it.
- A closed PR is named in `why`.
- `merged` on a Full access run names `human` as the actor, not `cleanup`: cleanup never touches these runs.
- When no `muster flush` has run for a while, a Full access row says so, as a pipeline row already does (`status.py:232`). Today a killed agent then reads `waiting` for ever, with no hint why.
- `docs/muster/reference.md` is brought in line.

### PR 3 — Archive and retire check first and finish what they start (engine)

- `owns_link` and `make` refuse a retired run. A new session in an archived worktree makes a new run.
- `end` refuses a Full access run with a live session, under the run lock, with the `open-agent` problem that Sandboxed runs already get.
- The sweep finishes a half-written archive.
- Before a run retires as "worktree gone", its PR is read once more, so a merge is recorded. Archive also runs the release check (`unsettled`).
- `read_pr` never writes an older reading over a newer one.
- The hook path uses the existing `track.moved`, so `git worktree move` keeps the run.
- A run whose worktree is removed while its agent is alive (seen on 2026-12-25): the sweep ends the agent (its relay, or the session marked ended), logs that in the journal, then retires the run. Jason approved this rule on 2026-12-28. Archive by hand still refuses, as above, because there the folder exists.
- A worktree removed and added again at the same path makes a new run. Today the old run, read as `unavailable`, takes the new worktree's row in Home (`home/model.js` `unavailableFor` matches by path) and `load.js` refuses actions there until the old run is archived.
- Sandboxed: a Stop that cannot confirm its session stops blocking Archive after the adapter fails three times.
- Verify first, and fix only if real: a hand-merged PR missed while a Sandboxed run is working (`states.py:1075`).

### PR 4 — Home says what happened and always offers a way out (Home)

- The Archive text says what happens for a Full access run: the row leaves, the folder stays. Success shows a message. Closes #1023.
- An archived worktree's row says "archived" and offers Remove worktree beside Start.
- A dead agent with a PR that cannot merge offers Archive.
- `quiet` reads "Quiet for 40 min", not "An agent is working".
- A worktree whose run was omitted offers no Start.
- A commit after the merge no longer splits the track into two rows when `worktree_own` is true.
- The git worktree list is re-read when the engine retires a run, so no ghost row.
- The single-row Remove worktree asks first, with the same warning as the bulk one.
- A merged row whose folder has uncommitted files says so and offers a way on. Today Remove worktree is refused (`actions.js:58`) and nothing else is offered.
- A row that reads "Worktree unavailable" offers Archive only when it has no open request (`model.js` `archivable`).
- Home loads closed PRs too, so the `why` that PR 2 adds for a closed PR can be shown. Today it loads only open and merged ones.

### Notes for the plans of PRs 1 to 4

Written after PR 0 merged (#1031), from what its build and review found.

- **One plan and one track for each pull request,** started in the forge repository. A session started in another repository shows on the wrong row (#1027).
- **Check PR 1 against real lines first.** After the engine has run with the journal for a day, look in `<data dir>/runs/<id>/journal.jsonl` for a `gone` line set and then cleared on one session, and for `"why": ["ps-failed"]`. That is the evidence for #1022 that the records could not give before.
- **Facts about the code:**
  - A status read writes `pr.json` with no lock (`status.snapshot` → `track.fill` → `track.read_pr`). No journal line may be written from `read_pr`, `fill` or `answer`.
  - The sweep takes back a `gone` mark only on a session that is stopped and is the run's own. On any other session only a prompt or tool event clears it.
  - `answer` gives `ended` only for a removed worktree with nothing merged. Such a run can be kept for several sweeps (`unsettled`).
  - `hooks/track.sh` already runs `muster hook` in the background, except a held `PermissionRequest`. One journal write takes about 19 microseconds.
  - Every Full access retire goes through `track.end`; its callers are the sweep, Archive (`inbox.py`) and `track.carry`.
- **Test recipes for `engine/tests/test_track_sweep.py`:**
  - `sweep_with` fixes GitHub to an empty `Gh()` and the time to `NOW`. For a PR, set `core.run` to `Gh(prs)` and call `track.sweep(t)`.
  - A second sweep reads the PR again only at `NOW + decisions.CHECKS_OLD` or later.
  - With a ready PR the sweep calls `decisions.read_checks`, which `Gh` refuses: stub it.
  - `status.snapshot` runs `git log` through `core.run`: stub `status.worktree_own` and `status.commit_times`, as `test_status_asks_github_at_most_once_for_everything` does.
  - The file fakes `track.start_time` for every test, so no test reaches the real `ps`.
  - The `run` fixture's worktree is `home` itself. To remove a worktree, make the run at `home / "wt"` and `rmdir` it.
- **A test that a failed side write "changes nothing" must assert the line written after it,** not only the saved file. Three such tests in PR 0 passed with the write made to raise.
- **Deviations below:** each build puts a line `PR <n> (#<number>):` before its own bullets, since every plan numbers its tasks from T1.

## Cut and why

- **The journal does not replace today's state.** Whether a pid lives, a worktree exists or a PR is merged must be looked at each time; the journal records what was seen. Reading it to decide `gone` or retire is a later design, if the record shows it is needed.
- **Cleanup does not start removing merged Full access worktrees.** It would widen what cleanup deletes. PR 2 fixes the label instead, and removal stays with the person.
- **Nine orphan `decisions/*.lock` files**: no visible effect.
- **An untracked, locked worktree in `radicalcandorwebsite`**: cause unknown, not an end-of-life fault.

## Open questions

None. Jason approved the design on 2026-12-28 as written: merged Full access rows get the label fix and removal stays with the person, and the figure for a session that nothing can check is 24 hours.

## Deviations

PR 0 (#1031):

- T1 commit 2672f3e1 — deviation: the tests make only the run folder with a small fixture of their own, not the whole run that `test_track_sweep.py` makes, since the journal needs no more — not fixed: none
- T2 commits 45e4bd43, cbd459d5 — deviation: the sweep asks the pane for its agent only when the session owns the track, which is what the old one-line test did; a test fix from review checks the end line too — not fixed: none
- T3 commits 1f699f68, 9959bab9 — deviation: the five listed cases are three tests; a test fix from review checks that the event line after the journal write is still written — not fixed: none
- T4 commits 0ab3eff4, 424d8c01 — deviation: the release test shows only that `not-released` is logged, in a sweep that also retires the run, because an unreleased change does not hold a removed worktree; a run held for days by a release is covered by no test — not fixed: none
- T5 commits 49be751f, 4e6d99ac — deviation: the journal lines in `end` are guarded, so a session file that is not an object cannot stop an Archive (found in review); the second-call and counting cases are in one test — not fixed: none
- T6 commit 9a3c86f1 — deviation: none; this three-line docs change had no reviewer of its own and is read by the branch review — not fixed: none
- review commit e84fb24c — deviation: the sweep logs the `ended` row state for a run that is kept after its worktree is removed (the plan skipped every `ended`); a retire whose sessions cannot be counted is logged with no count — not fixed: https://github.com/jasonrr/forge/issues/1034

PR 1 (#1047):

- T1 commit aa1df428 — deviation: a successful empty process listing stays valid for callers such as Herdr cleanup. Failed commands still give an unknown reading — not fixed: none
- T2 commit 51497576 — deviation: numeric payload preservation is tested on the relay because a native binding supplies its own proven owner — not fixed: none

PR 2 (#1045):

- T1 commits 1e6a0efa, 6b603194 — deviation: a ready PR keeps background command activity even when Merge is available, so reports can agree with a stuck row without probing the worktree — not fixed: none
- T2 commits 53ee40fa, 0cc68920 — deviation: the release walk now dates the flush lock with its simulated clock so the five-minute warning reflects elapsed test time — not fixed: https://github.com/jasonrr/forge/issues/1048

PR 3 (#1046):

- T1 commit 76480235, cd72ffae, 5c3dfca2 — deviation: existing adhoc caller already checks presence — not fixed: none
- T2 commit d14875ed, 7bf46e27 — deviation: none — not fixed: none
- T3 commit 2428cae7, e207a12d, 6b6b15d9 — deviation: updated the hook fixture to include its run and reused the Stop lock for hook admission — not fixed: none
- T4 commit 4f35f3a6, ca59cd61 — deviation: only pre-close identity failures count because an adapter close error can leave a confirmed session live — not fixed: none
- T5 commit ec86fb0c — deviation: existing pipeline guard stops later work once the merged move clears the step — not fixed: none
- review commit c8417695 — deviation: the release pass leaves working pipelines to the merge check that ends sessions, and a failed Full access recording directs the person to recovery while release holds Archive — not fixed: none

PR 4 (#1049):

- T1 commits 08e9080f, 4299c957 — deviation: retirement rereads just the Git worktree list and retries after overlapping refreshes. Closed PRs use separate aliases in the open PR query to preserve its limit — not fixed: none
- T2 commits e101d28b, c0045c41 — deviation: the engine exposes no gone flag in status. Home offers Archive for a stuck Merge without a reply, chat or approval and leaves the final live-session check to the engine. Dirty worktrees point to Terminal or Open agent — not fixed: none
- review commits a8e46e47, f8d51e8d — deviation: single removal checks the folder and agent identities again. Closed PRs are read by number to cover reused branches with many closures — not fixed: none

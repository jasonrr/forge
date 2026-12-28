# The end of a run's life, in the engine and in Home

## Problem

Issues #1020 to #1024 (all from the review of PR #1019) each name one way a Full access run ends badly. A review of the code on `main` at 63679f68 and of one week of run records (9 runs, all Full access) found that they share four root causes, and found about twenty more paths. The code was traced; nothing was reproduced live.

1. **Liveness is a yes/no guess.** A failed `ps`, a nested `claude -p` in the pane, a reused pane or a missing pid each read as "gone", or as "alive for ever". (#1020, #1021, #1022, plus four new paths.)
2. **Six rules pick "the session that decides the row".** `answer`, `status`, `report_facts`, `asking`, `reply_to` and `chat.session_of` each choose their own. (#1024, and wider: `updated_at` too.)
3. **`merged` and `unavailable` are checked before "is an agent alive or asking".** A live agent or an open question is then hidden. Seen in the records: `feat/home-app-icon` read `merged` for 14 hours while its agent asked about three fixes that never reached main.
4. **Archive and retire do not check, and do not finish.** Archive never looks at sessions. An archived worktree swallows every later session, so no row ever shows it. Home promises things the engine does not do. (#1023, and wider.)

Also seen in the records: three merged rows that nothing removes (one for 7 days), a run retired 17 seconds into its agent's turn because the agent removed its own worktree, and a merged PR (#1010) whose stored reading still says `ready`.

## Chosen approach

Five pull requests. 0 comes first, so the fixes can be checked against its record. 1, 2 and 3 each stand alone, in that order. 4 comes after 2 and 3, since it reads their new states.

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
- One test for each bullet.

### PR 2 — One deciding session, and a live agent outranks a merged PR (engine)

- One function returns the deciding session. `answer`, `status.py`, `report_facts.py` and `updated_at` all use it. Closes #1024.
- In `answer`, asking and working are checked before `merged` and `unavailable`. A merged run with a live agent reads `asking` or `working`, with the merge named in `why`.
- A git timeout reads `unknown`, not `unavailable`. Archive is not offered on it.
- A closed PR is named in `why`.
- `merged` on a Full access run names `human` as the actor, not `cleanup`: cleanup never touches these runs.
- `docs/muster/reference.md` is brought in line.

### PR 3 — Archive and retire check first and finish what they start (engine)

- `owns_link` and `make` refuse a retired run. A new session in an archived worktree makes a new run.
- `end` refuses a Full access run with a live session, under the run lock, with the `open-agent` problem that Sandboxed runs already get.
- The sweep finishes a half-written archive.
- Before a run retires as "worktree gone", its PR is read once more, so a merge is recorded. Archive also runs the release check (`unsettled`).
- `read_pr` never writes an older reading over a newer one.
- The hook path uses the existing `track.moved`, so `git worktree move` keeps the run.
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

## Cut and why

- **The journal does not replace today's state.** Whether a pid lives, a worktree exists or a PR is merged must be looked at each time; the journal records what was seen. Reading it to decide `gone` or retire is a later design, if the record shows it is needed.
- **Cleanup does not start removing merged Full access worktrees.** It would widen what cleanup deletes. PR 2 fixes the label instead, and removal stays with the person.
- **Nine orphan `decisions/*.lock` files**: no visible effect.
- **An untracked, locked worktree in `radicalcandorwebsite`**: cause unknown, not an end-of-life fault.

## Open questions

None. Jason approved the design on 2026-12-28 as written: merged Full access rows get the label fix and removal stays with the person, and the figure for a session that nothing can check is 24 hours.

## Deviations

- T1 commit 2672f3e1 — deviation: the tests make only the run folder with a small fixture of their own, not the whole run that `test_track_sweep.py` makes, since the journal needs no more — not fixed: none
- T2 commits 45e4bd43, cbd459d5 — deviation: the sweep asks the pane for its agent only when the session owns the track, which is what the old one-line test did; a test fix from review checks the end line too — not fixed: none
- T3 commits 1f699f68, 9959bab9 — deviation: the five listed cases are three tests; a test fix from review checks that the event line after the journal write is still written — not fixed: none
- T4 commits 0ab3eff4, 424d8c01 — deviation: the release test shows only that `not-released` is logged, in a sweep that also retires the run, because an unreleased change does not hold a removed worktree; a run held for days by a release is covered by no test — not fixed: none
- T5 commits 49be751f, 4e6d99ac — deviation: the journal lines in `end` are guarded, so a session file that is not an object cannot stop an Archive (found in review); the second-call and counting cases are in one test — not fixed: none
- T6 commit 9a3c86f1 — deviation: none; this three-line docs change had no reviewer of its own and is read by the branch review — not fixed: none
- review commit e84fb24c — deviation: the sweep logs the `ended` row state for a run that is kept after its worktree is removed (the plan skipped every `ended`); a retire whose sessions cannot be counted is logged with no count — not fixed: https://github.com/jasonrr/forge/issues/1034

# One answer for who must act

Engine paths are relative to `engine/`. Follows `2026-12-07-one-run-state.md` (the state table) and `2026-12-08-run-state-five.md`; row words follow point 7 of `2026-11-29-forge-muster-merge.md`.

## Problem

Four places each decide who must act on a Sandboxed run, from the same facts, and they disagree:

- `muster/states.py` `check()` returns `(state, actor, problem, facts, age)`. `actor` is who acts next. `muster/status.py` `entry()` prints only `run_state` and drops `actor`.
- `muster/progress.py` `state()` makes the run's status words (`state`, `text`) from file times by a first-match ladder. It never reads the table.
- `herdr/mods/forge/model.js` `group()` and `runLine()` decide the Home group from `run.state` (the progress key), the requests, the terminal status and the pull request. They never read `run_state`.
- A build request keeps `recommended` and its `head`, and Home prints `reviewed: merge` whatever the checks of that head say.

On 2026-12-08 real runs showed: "no question open" while a question was open (#425); a yolo run's question, which the run's own agent answers, under Needs you (#426); "Coordinator is reviewing" under Needs you (#427); a merged run In progress (#428); "reviewed: merge" after CI was cancelled (#437). Each fix so far changed one place and left the others.

## Chosen approach

**The principle (the human's, 2026-12-08):** the engine is the one place to ask for the status of a run. The engine must know it. No surface may need another source to know it. When the engine does not have a fact it needs at the time it is asked, it gets the fact itself.

So the table is the one place that decides, and every other place prints.

1. **The engine prints the answer.** `status.entry()` adds two keys to each run, under the same `api` number 3: `actor` and `why`. `actor` is one of `human`, `agent`, `session`, `coordinator`, `engine`, `cleanup` or null, and names who really acts now, so two rows are refined by a fact the table already has: at `asking` it is `agent` when the fact `ask` is `agent`; at `recommended` it is `engine` when the build request is `waiting` (the merge rule answered). `why` is one short line for that state. A new function in `states.py` returns both; `check()`'s return does not change.
2. **The words come from the table.** `progress.state()` keeps its signature and its three returns, but its ladder goes: the key is the run state, and the text is that state's words plus the detail the files give (a time, "last activity 3 min ago", the release words, the count of open questions). There is one sentence per state, so a text cannot name a state the table did not give. A run the table does not cover (the old builder: no `pipeline`, no `role`) keeps today's ladder until phase 8 deletes that builder; its `actor` is null.
3. **Home prints.** For a track whose run has `run_state`, `group()` reads `actor` only: `human` is Needs you; null or `cleanup` is Done (an end state, or live and waiting only for cleanup); all else is In progress. For such a track Home reads no terminal status and no pull request state to pick the group. `runLine()` prints `why` in place of its own step and ask rules. `RUN_FLIGHT`, `runLive` and the chip read `run_state` and `actor`. The rules that read the terminal and the pull request stay, but only for a track with no such run (Full access work has no engine record, by the human's choice on 2026-12-08). `status` goes on printing `state` and `text`.
4. **The engine reads the checks.** The sweep (`inbox.sweep`, run by `muster flush` each minute) already reads each open build request's pull request from GitHub (`inbox.stale` calls `decisions.obsolete`, which runs `gh pr view` with `PR_FIELDS`). That same read also asks for `mergeStateStatus` and `statusCheckRollup`, and `release.checks()` (it exists) turns them into green, wait or no. The sweep saves the result as `{head, result, at}` in the run's folder (`runs/<card>/checks.json`; not on the request file, whose time the state check reads as the run's last change), and `status` prints it on the request as `checks`, where `result` is `passed`, `running`, or the name of the check that did not pass. It is written again on each sweep, so it is a reading with its time, not a decision. `status` prints it on the request and in the run's `why`, only when its `head` is the request's head; Home and the chat words print that and neither reads GitHub for it. When `status` is asked and a run at `recommended` has no reading for the request's head, or the reading is older than 3 minutes (the sweep is not running), `status` makes that one read itself and saves it, so the engine can always answer. With the sweep running, `status` makes no network call. When GitHub cannot be read, the last reading stays and the words give its time. `actor` stays `human`: with a failed check the human still decides.
5. **Proof.** The walk of the state table (PR #390) asserts `actor` and the words at every state it reaches. The contract fixtures in `tests/contract/status/` gain the two keys, and `model.test.js` holds one case per `actor` value and the two refined rows.

### Home rows

    Before
    Needs you
      ● fix/verify-output-kept   sandboxed run · task 3 of 5 · 🟡 Your decision: Pipeline question · since 14:02     (mode yolo: the agent answers)
      ● fix/home-close-async     sandboxed run · 🔍 Bean is reviewing PR #421 · nothing to decide yet
      ● fix/verify-output-kept   sandboxed run · PR #424 open · Bean reviewed it · reviewed: merge                     (CI was cancelled)

    After
    Needs you
      ● fix/verify-output-kept   sandboxed run · Your decision: merge PR #424 · reviewed: merge · the check engine did not pass
    In progress
      ◐ fix/verify-output-kept   sandboxed run · task 3 of 5 · the run's own agent is answering a question · since 14:02
      ◐ fix/home-close-async     sandboxed run · Bean is reviewing PR #421

## Cut and why

- An engine record for Full access work: a second copy of state and a new run kind; the human chose to keep Home's guess for those tracks.
- Cancelling a verdict when checks fail: the reading beside the verdict shows the same thing with no new move in the table.
- A GitHub call on every `status`: Home reads `status` each minute, so each call would wait on GitHub once per reviewed run. `status` reads GitHub only when the sweep's reading is missing or old.
- Home reading the checks from GitHub itself: Home is an optional surface, and the check result is part of the run's status (the human's choice on 2026-12-08).
- A new `api` number: the keys are added, none is removed.
- #430, #431, #433 (Hold row, plan rounds, page refresh) and #436, #438 (send back): other causes, their own issues.

## Open questions

- Deferred, issue #439: an engine record for Full access work, designed on top of this once it is proved in real runs.

## Deviations
- T1 commit b2e3043 — deviation: none — not fixed: none
- T2 commit e2c859c — deviation: test_status.py release-key index moved from -3 to -5 for the two new keys — not fixed: none
- T3 commit 978638a, edf0368 — deviation: test_status.py and files.json first run made launched with its request in the pipeline state so an open question reads asking; model.test.js expects asking — not fixed: none
- T4 commit 0c86ac2 — deviation: cards() inner variable comments renamed shown_comments; tests/acceptance/test_lifecycle.py not run locally (Hermes deps missing), left to CI — not fixed: none
- T5 commit 76bba3e — deviation: sweep test in test_inbox.py (the file that calls inbox.sweep); test_decisions World.pr gains statusCheckRollup; reference.md notes status --json may save checks.json — not fixed: none
- T6 commit dcbe2ab, 3f92142 — deviation: review fix: the Done row of a covered run says merged only when its pull request merged, else the engine words — not fixed: none
- T7 commit 35b8801, 1a655ef — deviation: test_the_walk_saw_who_acts skips under pytest-xdist (CI runs -n auto; SEEN is per process), so only the serial run checks the coverage — not fixed: none
- review commit 4c03bba — deviation: progress.who_acts, one function beside states.acts, refines the actor from open requests (human when progress.needs lists any; coordinator for a design under review; cleanup for a merged run without its own Release request); status reads at most one GitHub checks reading per call; obsolete reads again without check fields when the combined read fails — not fixed: https://github.com/jasonrr/forge/issues/441 https://github.com/jasonrr/forge/issues/442 https://github.com/jasonrr/forge/issues/443

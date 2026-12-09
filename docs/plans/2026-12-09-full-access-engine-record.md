# A Full access run has an engine record: the record, the states, Home and Merge

**Design:** `docs/decisions/2026-12-09-full-access-engine-record.md`

**Goal:** a Full access track in a linked worktree gets an engine run of kind full-access. Forge's hooks report its sessions. `muster status --json` prints `kind`, `run_state`, `actor`, `why` for it, Home prints them, and a ready pull request gets a Merge request. This plan builds the design's points 1 to 7 and 9 to 11. Point 8 (Reply and Answer from Home) is its own plan after this one is merged; see the last section.

**Branch:** `feat/full-access-engine-record`

**Verify the whole feature:** `bash scripts/test-engine.sh && bash hooks/track.test.sh && bash hooks/session-start.test.sh && bash hooks/glossary.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js && node --test home/*.test.js && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs`

**Read first (every task):** `engine/AGENTS.md` for any change under `engine/`; `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` for Task 9. Never run pytest from the repository root: use `bash scripts/test-engine.sh <files>`. No AI attribution in commits.

**Followed:** `docs/decisions/2026-12-08-one-answer-who-must-act.md` (status prints actor and why; checks reading in `runs/<card>/checks.json`; bounded GitHub reads from status). Learnings: a hook must exit 0 and never block the agent (`docs/learnings.md` :169, :201); a status read that may call GitHub needs a budget under Home's 20 s (:762); read real gh JSON before writing a fake (:191); a walk enters where the engine enters (:725); cleanup must walk every run record (:503); sessions that share one marker end each other's turn, so one file per session (:528).

**Choices this plan makes beyond the design (each is small; the build records them under `## Deviations` in the design file):**

1. The check for `routing: on` is in forge's hook script, not in `muster track`: `hooks/dev-loop.sh` is the one reader of the dev-loop file, and the engine imports nothing from the forge side.
2. The state of a Full access run is worked out in a new module `engine/muster/track.py`, from files, each time it is asked. It does not go through `states.STATES`, `states.MOVES` or `states.check()` (those are the Sandboxed table; `check()` goes on returning None for this kind). The rows are data in `track.ROWS`.
3. `idle` and `quiet` print the actor `"nobody"` (a new value: the work is not over, and no one acts now). Home groups by actor only, and a null actor means Done, so these two rows need a value that is not null.
4. The hook reports `PostToolUse`, not `PreToolUse`, as work, and does not register `PostToolUseFailure`: Codex reads the same `hooks/hooks.json` and has no such event.
5. Merge for this kind demands a checks reading of `passed` (the design: a failed or running check blocks the tap), which is stricter than the Sandboxed merge, and it makes no Release request (the design cut release tracking).
6. A merged run stays on the board (state `merged`, Done) until its worktree is removed; then the sweep archives its card. Engine cleanup never touches this kind.
7. The rows are checked in an order that differs from the design's table: `ready` comes before `ended-session` and `quiet`, and only the newest session can make those two rows hold, so one dead or interrupted session can never hide a ready pull request.

## Task 1
**`muster track` makes the record**

**Exists because:** with no record the engine has nothing to answer from; every later task reads this record.

**Model:** sonnet

**Files:** new `engine/muster/track.py`; `engine/muster/cli.py`; `engine/muster/runs.py`; new `engine/tests/test_track.py`.

**Interfaces given:** `track.KIND = "full-access"`; `track.track(args)` (CLI entry, `args.cwd`) returns 0 always and prints the card id when a record exists or was made; `track.make(cwd) -> card | None`; `track.is_ours(run) -> bool` (`run.get("kind") == KIND`); `track.session_dir(card) -> Path` (`runs.run_dir(card) / "sessions"`).

**Steps, test first:**

1. Tests in `engine/tests/test_track.py`, with the `board` and `clone` fixtures of `engine/tests/test_runs.py` (import them as `test_state_walk.py` does) and a linked worktree made with `git -C <clone> worktree add -b feat/x <tmp>/wt`:
   - `make(<worktree>)` returns a card; `runs.load(card)` equals `{"card", "repo", "clone", "branch": "feat/x", "base", "title": "feat/x", "kind": "full-access", "worktree": <worktree toplevel>, "launch": {"clone", "branch", "base", "path": <worktree toplevel>}}`; `<git dir of the worktree>/muster-card.json` holds `{"card", "repo", "title", "worktree", "base", "branch", "kind": "full-access"}` and no `"issue"` key; `runs/<card>/sessions/` exists.
   - A second `make` returns the same card and makes no second card.
   - `make(<the main checkout>)` returns None and makes no card. A directory that is no git repository: None. A detached HEAD: None.
   - When `adhoc.branch_holder(repo, "feat/x")` names a run that is not of this kind (write a `run.json` for a Sandboxed run on that branch), `make` returns None.
   - `runs.flush()` with this record present calls neither `adhoc.end_wait` nor `adhoc.reconcile` nor `pipeline.advance` for it (monkeypatch them to raise).
   - `cli.main(["track", "--cwd", <worktree>])` prints the card and returns 0; with a broken cwd it prints nothing and returns 0.
2. `track.make(cwd)`:
   - `top = git -C cwd rev-parse --show-toplevel`, `git_dir = git -C cwd rev-parse --absolute-git-dir`, `common = git -C cwd rev-parse --path-format=absolute --git-common-dir` (use `core.run`; any `core.CommandError` returns None). `git_dir == common` means the main checkout: return None. `clone = dirname(common)`.
   - If `git_dir / core.CARD_FILE` is a file whose JSON has `kind == KIND` and whose card has a `run.json`: return that card. If it is a file of another kind (an issue run's link): return None.
   - `branch = git -C cwd branch --show-current`; empty: None. `repo` from `adhoc.ORIGIN.search(git -C clone remote get-url origin)` exactly as `adhoc.launch_run` does (about `adhoc.py:761`); no match: None. `base = launcher.base_of(clone, None)` as `launch_run` does (about `:771`).
   - Under the lock `launch_run` uses (`runs.runs_dir() / "launch.lock"`, `fcntl.LOCK_EX`, about `adhoc.py:838`): `held = adhoc.branch_holder(repo, branch)`. If held and `runs.load(held)` is ours: reuse that card. If held and not ours: return None. Else `core.kanban("create", "--body", f"full access run {repo} {branch}\n{core.PROVENANCE}", "--idempotency-key", f"track:{repo}:{branch}", "--created-by", core.CREATED_BY, "--json", "--", branch)` and take `id`.
   - `core.save_json` the run.json above, `mkdir(parents=True, exist_ok=True)` the sessions directory, `core.save_json(git_dir / core.CARD_FILE, link)`. Return the card.
3. `track.track(args)`: `try: card = make(args.cwd)`; print the card when not None; `except Exception as error`: `core.log("track", ...)`. Always return 0 (learning :169: a hook must not fail the agent).
4. `cli.py`: add `"track": ("track", "track")` to `SUBCOMMANDS` and a parser `sub.add_parser("track", help="make the record of a Full access run for a linked worktree")` with `--cwd` required, beside the `open` parser (about `cli.py:86`).
5. `runs.flush` (about `runs.py:297`): right after the `run.json` file check, `if track.is_ours(load(card)): continue` (import `track` lazily inside the function, as `states` is imported there). Task 4 adds this kind's own sweep.

**Verify:** `bash scripts/test-engine.sh tests/test_track.py`

## Task 2
**The hook events of a session reach the record**

**Exists because:** without them the engine cannot tell working from asking from stopped.

**Model:** sonnet

**Files:** `engine/muster/track.py`; `engine/muster/events.py`; `engine/muster/cli.py`; new `engine/tests/test_track_sessions.py`.

**Interfaces taken:** Task 1's `KIND`, `session_dir`, the link file with `"kind": "full-access"`. **Given:** `track.hooked(link, event, payload) -> 0`; one file per session `runs/<card>/sessions/<session id>.json` = `{"state": "working"|"asking"|"stopped", "at": <float seconds>, "agent": str|None, "address": {"multiplexer": str, "pane": str}|None, "ask": {"kind": "question"|"approval", "text": str, "options": [str], "nowait": bool, "tool": str|None}|None, "gone": bool}`; `track.sessions(card) -> list[dict]` (unreadable files skipped).

**Steps, test first:**

1. Tests (use the `hook(monkeypatch, event, **payload)` helper pattern of `engine/tests/test_events.py:89`, with `cwd` set to the worktree of a record made by `track.make`):
   - `prompt` with `hook_event_name: "UserPromptSubmit"`, `session_id: "s1"` writes `s1.json` with state `working`.
   - `ask` with `hook_event_name: "PermissionRequest"`, `tool_name: "AskUserQuestion"`, `tool_input: {"questions": [{"question": "Which color?", "options": [{"label": "Red"}, {"label": "Blue"}]}]}` gives state `asking` and `ask == {"kind": "question", "text": "Which color?", "options": ["Red", "Blue"], "nowait": False, "tool": "AskUserQuestion"}`.
   - `ask` with `PermissionRequest` and `tool_name: "Bash"`, `tool_input: {"command": "touch x"}` gives `ask.kind == "approval"` and `ask.text == "Bash: touch x"`.
   - `ask` with `hook_event_name: "PostToolUse"` and `tool_name: "request_user_input_async"` (Codex) gives `asking` with `nowait: True`; a following `stop` leaves it `asking`; a following `prompt` makes it `working` and clears `ask`.
   - `ask` with a ready-made `ask: {"kind": "question", "text": "T", "options": []}` in the payload (pi and omp send this) is saved as given, with `nowait: False` unless the payload says True, and `tool: None`.
   - `stop` after `asking` (`nowait` False) gives `stopped`. `session-end` gives `stopped`.
   - An event whose `payload["at"]` is older than the file's `at` changes nothing (the forge hook runs in the background, so events can land out of order). An event with no `at` uses `time.time()`.
   - `payload["address"] = {"multiplexer": "herdr-core", "pane": "t22q"}` and `payload["agent"] = "claude"` are saved; an event without them keeps the saved ones.
   - `ask.text` is passed through `redact.secrets` (`engine/muster/redact.py:110`; `engine/AGENTS.md` names this module as the one way to hide secrets) before it is saved: a command `curl -H "Authorization: Bearer sk-ant-abc123…"` (use a secret shape that the tests of `redact` already use) is not in the session file.
   - The ask of a `PermissionRequest` saves `ask.tool` = the payload's `tool_name`. While a session is `asking` with `ask.tool` set, a `prompt` event whose `hook_event_name` is `PostToolUse` and whose `tool_name` is another tool changes nothing but `at` (a parallel tool ended; the dialog is still open); one with the same `tool_name`, or a `UserPromptSubmit`, gives `working`. An ask with no `tool` is ended by any `prompt` event.
   - Two `track.hooked` calls for one session that overlap cannot lose an update: the load, the compare and the save happen under `fcntl.flock` on `<session id>.json.lock` (test: hold the lock in the test, start `hooked` in a thread, assert it has not saved, release, assert it saved).
   - A payload with no `session_id` uses the id `"unknown"`. A session id with `/` or `..` is replaced by its sha256 hex (it becomes a file name).
   - For this kind of link `events.hook` never calls `bridge.wait`, `bridge.settle`, `progress.hooked` or `events.open_wait` (monkeypatch each to raise), and returns 0 also when `track.hooked` raises.
   - A card-less `ask` outside any muster worktree returns 0 and prints nothing.
2. `cli.py`: add `"ask"` to the `hook` parser's `choices` (about `cli.py:59`).
3. `events.hook` (about `events.py:483-504`): right after `git_dir, link = found`, `if link.get("kind") == track.KIND:` call `track.hooked(link, event, payload)` inside `try/except Exception` (log with `log(...)`) and `return 0`. The event `ask` is not in `AGENT_RUN`, so its stdin is read as for `prompt`, and a card-less `ask` outside a muster worktree already returns 0 at the `found is None` branch (`claude.ignore` only drops a `session-end` with reason `clear`). For a link that is NOT of this kind, the event `ask` returns 0 and does nothing.
4. `track.hooked`: load the session file (default `{"state": "stopped", "at": 0, "agent": None, "address": None, "ask": None, "gone": False}`); `at = float(payload.get("at") or time.time())`; if `at < saved["at"]` return 0. Then by event: `prompt` → `working`, `ask = None`, `gone = False`; `ask` → `asking` with the ask built as the tests say (`text` cut to 300 characters; options from `tool_input.questions[0].options[].label`; `nowait` True exactly when `hook_event_name == "PostToolUse"` or the payload's own `ask.nowait` is True); `stop` → `stopped` unless `state == "asking" and ask["nowait"]`; `session-end` → `stopped`, `ask = None`; any other event: no change. Save with `core.save_json`.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sessions.py`

## Task 3
**The rows, and `status` prints them**

**Exists because:** this is the one answer: state, actor and why for a Full access run, from the engine.

**Model:** sonnet

**Files:** `engine/muster/track.py`; `engine/muster/status.py`; `engine/tests/test_track_rows.py` (new); `engine/tests/test_status.py` and `engine/tests/contract/status/*.json` (the new key); `herdr/mods/forge/contract.test.js` (the `RUN` list, line 76); `docs/muster/reference.md` (the status keys, about lines 600-610).

**Interfaces taken:** `track.sessions(card)` (Task 2). `track.pr_of(card)` does not exist yet: this task adds it as a reader only: it returns the JSON of `runs/<card>/pr.json` or `{"state": "none"}` when the file is missing or unreadable (Task 4 writes the file: `{"at", "state": "none"|"draft"|"ready"|"merged"|"closed", "number", "url", "head", "done", "total"}`). **Given:** `track.ROWS`; `track.answer(run, now) -> {"state", "actor", "why", "text"}`.

**Steps, test first:**

1. `track.ROWS` is this table as a tuple of `(state, actor)`, and `answer` picks the first that holds, in this order. "Newest session" is the session file with the greatest `at`; with no session file, the run counts as one `stopped` session whose `at` is the `run.json` file's mtime. `QUIET = 900`, `IDLE = 86400`.

   | # | state | actor | holds when | why |
   |---|---|---|---|---|
   | 1 | `merged` | `cleanup` | pr state is `merged` | `merged · PR #<n>` |
   | 2 | `ended` | None | the path `run["worktree"]` is not a directory | `ended` |
   | 3 | `asking` | `human` | any session is `asking` and not `gone` | `the agent asks you: <ask.text>`; for `ask.kind == "approval"`: `the agent asks you to approve: <ask.text>` |
   | 4 | `working` | `session` | any session is `working`, not `gone`, and its `at` is under 900 s old | pr `ready`: `the agent reviews PR #<n>`; else `an agent is working` |
   | 5 | `ready` | `human` | pr state is `ready` | `PR #<n> is ready: the merge is your decision` |
   | 6 | `ended-session` | `human` | the newest session is `gone` (it was `working` or `asking` when its agent went away) | `the agent's session ended` |
   | 7 | `idle` | `nobody` | the newest session's `at` is 86400 s old or more | `idle for <N> days` (`1 day` for N = 1) |
   | 8 | `quiet` | `nobody` | the newest session is `working` (so 900 s old or more, or row 4 held) | `quiet for <N> min` |
   | 9 | `waiting` | `human` | none of the above | `the agent stopped and waits for your message` |

   So a `gone` session, or one that never sent `stop`, cannot hide a ready pull request (row 5 is above rows 6 and 8), and it stops counting as soon as another session has a later `at`. When pr state is `draft` and `total > 0`, append ` · <done> of <total> tasks done` to the why of rows 4, 7, 8 and 9. For row 5 append the check words that PR #444 gave a Sandboxed run: `progress.checks_tail(progress.build_request(card), now)[1]` (`engine/muster/progress.py`; it is the empty string for no request, no reading or a passed reading, else ` · checks running` or ` · <check name>`). `text` is `why` with its first letter in upper case. Values from outside (an ask text, a check name) are printed as they are: each chat channel escapes at its own print (PR #445, `engine/muster/channels/shared.py`), and Home escapes in its own renderer.
2. Tests in `engine/tests/test_track_rows.py`: one test for each row and each appended part, writing session files and `pr.json` by hand and calling `track.answer(run, now)` with a fixed `now`; one test that the set of states `answer` can return equals `{state for state, _ in track.ROWS}`; these with two sessions: (one `stopped`, one `asking`) give `asking`; (one `stopped`, one fresh `working`) give `working`; (one `gone`, one fresh `working`) give `working`; (an older one `gone`, a newer one `stopped`) give `waiting`, not `ended-session`; (one `working` and 1000 s old, pr `ready`) give `ready`; (an `asking` one that is `gone` and newest) give `ended-session`.
3. `status.entry()` (`status.py:50-90`): after `launch` is read, `if track.is_ours(rec):` build the entry without `states.check`, `progress.who_acts`, `progress.state` or `conversation.load`: `a = track.answer(rec, now)`; the same keys in the same order as today, with `"multiplexer": None`, `"agent"`: the `agent` of the newest session or None, `"locked_in": False`, `"role": None`, `"state": a["state"]`, `"text": a["text"]`, `"step": None`, `"tasks"`: `{"done", "total"}` from pr.json when `total > 0` else None (match the shape the Sandboxed branch prints for `tasks`), `"pr"`: the pr url or None, `"title": rec.get("title") or ""`, `"updated_at"`: `int(max(the newest session's at, the run.json file's mtime))`, `"release": None`, `"run_state": a["state"]`, `"problem": None`, `"actor": a["actor"]`, `"why": a["why"]`.
4. Every entry (both kinds) gets a last key `"kind"`: `"full-access"` for ours, else `"sandboxed"` when `rec.get("pipeline") or rec.get("role")`, else `None` (the old builder and issue runs). Add `"kind"` as the last item of `RUN` in `herdr/mods/forge/contract.test.js:76`, add the key to each run in `engine/tests/contract/status/{files,hermes,release}.json` (these fixtures are kept by hand; `engine/tests/test_contract.py:90-99` compares shapes), and add one Full access run to `test_status.files_world` and to `files.json`. That file's contract test asserts `locked_in || r.role === null`: the new run has `locked_in: false, role: null`.
5. `docs/muster/reference.md`: in the status keys, document `kind`, the actor value `nobody` ("the work is not over and no one acts now"), and change "null when no state fits or the run has full access" to say that a Full access run prints the states of `track.ROWS`, with the table above.

**Verify:** `bash scripts/test-engine.sh tests/test_track_rows.py tests/test_status.py tests/test_contract.py && node --test herdr/mods/forge/contract.test.js`

## Task 4
**The engine reads the pull request, and asks if a quiet agent is gone**

**Exists because:** draft, ready, merged and a dead session are facts no hook reports; the engine must get them itself (the design's principle).

**Model:** sonnet

**Files:** `engine/muster/track.py`; `engine/muster/runs.py`; `engine/muster/status.py`; `engine/muster/cleanup.py`; new `engine/tests/test_track_sweep.py`; `docs/surfaces.md` (the note PR #440 added on what `status` may read: add these reads).

**Interfaces taken:** Tasks 1-3. **Given:** `track.read_pr(run, now, force=False) -> (reading, asked: int)`; `track.sweep(now=None)`; `track.fill(now, most)`; `track.end(card, reason)`.

**Steps, test first:**

1. First read the real JSON (learning :191): run `gh pr list --repo jasonrr/forge --head main --state all --limit 3 --json number,url,state,isDraft,headRefOid,body` once by hand when the network is there, and shape the fake on it; with no network, shape it on `FakeGh` in `engine/tests/test_release.py:47`.
2. Tests, with gh faked as `test_release.FakeGh` does and `decisions.ASK_GITHUB` set True inside the test (the autouse fixture `no_checks_on_status` in `engine/tests/conftest.py:111` sets it False):
   - No pull request for the branch: `pr.json` = `{"at": now, "state": "none"}`.
   - An open draft with body lines `- [x] T1` and `- [ ] T2`: `state: "draft", done: 1, total: 2`, with `number`, `url`, `head`.
   - Open and not draft: `ready`. `MERGED`: `merged`. `CLOSED` only: `closed`. An open one wins over older merged or closed ones; else the newest by number.
   - A pull request from a fork (`isCrossRepository: true`) or to another base with the same branch name is ignored: with only such ones the state is `none`.
   - A reading under 180 s old (`decisions.CHECKS_OLD`) is returned with `asked == 0` and no gh call, unless `force` is True. With `ASK_GITHUB` False: no gh call, the saved reading or `{"state": "none"}`. A gh failure keeps the old reading and saves `"tried": now` so the next 180 s make no call.
   - `sweep`: a `working` or `asking` session 900 s old with `address {"multiplexer": "herdr-core", "pane": "t1"}` and a fake multiplexer whose `agent("t1")` returns None gets `gone: True`; one whose `agent` returns a dict stays; no address: no multiplexer call; a multiplexer error: no change. A session under 900 s old: no multiplexer call. Install the fake multiplexer the way `engine/tests/test_herdr_core.py` does (`HcWorld` of `engine/tests/fake_herdr_core.py`); the adapter's `agent(target)` returns None when the terminal or its agent is gone and a dict when it is there (`engine/muster/multiplexers/herdr_core.py:218`).
   - `sweep`: the worktree directory is gone: the card is archived, `run.json` gets `"retired": {"archived": True, "reason": "worktree gone"}`, and the run is no longer in `status.snapshot()["runs"]`.
   - `sweep` raises nothing when one run's files are broken, and still handles the next run.
   - `status.snapshot()` with two Full access runs whose readings are old, and one Sandboxed build request whose checks reading is old, makes at most one gh call in all (learning :762: the whole status read stays under Home's 20 s) and no multiplexer call.
   - `runs.flush()` calls `track.sweep` on both backends (monkeypatch `config.standalone` both ways).
   - `cleanup.run_once(dry=False)` with a Full access record present leaves its worktree, its branch and its record as they are.
3. `read_pr`: follow `decisions.read_checks` (`decisions.py:409-429`) for the fresh-reading and `ASK_GITHUB` rules and `decisions.view` (`:312`) for how gh is run with a timeout of `decisions.CHECKS_WAIT` seconds: `gh pr list --repo <run.repo> --head <run.branch> --state all --limit 10 --json number,url,state,isDraft,headRefOid,headRefName,baseRefName,isCrossRepository,body`. `--head` matches a branch name only, so keep only pull requests with `headRefName == run["branch"]`, `baseRefName == run["base"]` and `isCrossRepository` false (a fork's pull request from a branch of the same name must never read as this run's), then pick as the tests say. Count tasks with the pattern Home uses (`herdr/mods/forge/model.js:18`): lines matching `^- \[[ xX]\] T\d+\b`. Save to `runs/<card>/pr.json` by writing a temporary file and `os.replace` (as PR #440 did for `checks.json`).
4. `sweep`: for each `runs/*/run.json` of this kind whose card is not archived (`launcher.card_status`, as `adhoc.branch_holder` does), each in its own `try/except Exception` with `runs.log`: `read_pr`; the gone check for each session that is `working` or `asking`, not yet `gone`, 900 s old or more and has an address (`multiplexers.get(address["multiplexer"]).agent(address["pane"])`, `engine/muster/multiplexers/__init__.py:84`; None means gone: save `gone: True` under the session's lock of Task 2; a raise, as the orca adapter can, is "no change"); if the worktree is not a directory, `end(card, "worktree gone")`. `end(card, reason)` does exactly this, in order: `cleanup.mark_retired(card, reason)` (`cleanup.py:822`), `decisions.stale_others(card, ("build",), None, "the run ended")` (`decisions.py:189`: `stale_others(run_card, kinds, keep, why)`), `core.kanban("archive", card)` unless `launcher.card_status(card) == "archived"`, `cleanup.mark_retired(card, reason, archived=True)`. Do not call `cleanup.retired` (it comments on the card and forgets pi credentials). It removes nothing on disk outside `runs/<card>/`: never the worktree, the branch or a terminal (design point 9).
5. `runs.flush`: call `track.sweep()` beside `states.sweep()` (about `runs.py:331`), in its own `try/except Exception` with `log`.
6. `status.snapshot`: make `fill_checks(now)` return its `asked` count (it counts it already, `status.py:93-104`), then call `track.fill(now, most=decisions.CHECKS_MOST - asked)`: `read_pr` for runs of this kind until `most` calls asked GitHub (`most <= 0`: none). One budget for both fills. No multiplexer call from status (the sweep does it; with no sweep the run reads `quiet`).
7. `cleanup.py` walks every `runs/*/run.json` (about `:890` and `:1061`): make both walks skip a record of this kind.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_cleanup.py tests/test_status.py`

## Task 5
**A ready pull request gets a Merge request, and the tap merges**

**Exists because:** without it Home says "the merge is your decision" and offers nothing to tap.

**Model:** sonnet

**Files:** `engine/muster/track.py`; `engine/muster/decisions.py`; new `engine/tests/test_track_merge.py`.

**Interfaces taken:** `track.answer`, `track.pr_of`, `track.read_pr`, `track.sweep`. Read `decisions.recommend` (`:486-573`), `create` (`:64`), `obsolete` (`:337-368`), `run_of` (`:218-230`), `_merge` (`:1049-1163`), `refusal` (`:317`), `reading`/`checks_of` (`:387-407`), `stale_others`, and `inbox.requests()` (`inbox.py:43`) before writing.

**Steps, test first:**

1. Tests (gh faked as in `test_release.py`; follow `test_merge_revalidates_then_squash_merges_pinned_to_the_head…` at `engine/tests/test_decisions.py:489` and its `world` fixture at `:246` for how a tap is driven to `decisions.execute(rid)` (`decisions.py:719`); that fixture replaces `decisions.run_of`, so the tests of this task that prove step 2 must not use that replacement):
   - `sweep` with state `ready` and no open build request for the card makes one: `kind: "build"`, `run_card`, `run: {"repo", "branch", "base", "kind": "full-access"}`, `head` and `pr` (the url) from `pr.json`, `base`, `actions: ["merge"]`, `choices: [[label]]` with `label = decisions.LABELS["merge"].format(pr=progress.pr_name(url))` (as `recommend` builds it, `decisions.py:539-540`), `recommended: None`, `hints: [f"• {label}: puts it into {base} now, as it stands."]`, `questions: [{"text": f"{progress.pr_name(url)} is ready. Merge it?", "header": "Build", "multi": False, "options": [{"label": label, "description": ""}]}]`, `review: ""`, `summary: ""`, `feedback: None`, `activation: None`, `cycle: 1`, `proposal: None`, `wait: None`. A second sweep makes no second request. `inbox.requests()` lists it with the keys Home reads (`id, kind, run_card, run, questions, choices, actions, recommended, card, tool, checks, release`), and answering it through `inbox.answer` with `--choice <label>` reaches `decisions.execute` with `answer.action == "merge"`.
   - State not `ready` (a session works; the pull request is a draft): no request is made.
   - The head moved: the old request goes stale and a new one is made for the new head; `decisions.review_card` is never called for a run of this kind (monkeypatch it to raise) — guard the moved-head branch of `obsolete` (`:351-358`) with `req["run"].get("kind") != "full-access"`.
   - Merged or closed: the open request goes stale through `obsolete` as it does today.
   - The tap, checks reading `passed`, GitHub `mergeStateStatus: CLEAN`: gh is called with `pr merge <url> --squash --match-head-commit <head>`; the request ends `done`; `pr.json` reads `merged` after the tap (`track.read_pr(run, now, force=True)`); `decisions.activate` is not called and no release request exists afterwards.
   - The tap with a reading that is `running` or a failed check name, or with no reading: no `gh pr merge` call, the request is refused with words that name the check (`"Not merged: checks running"`, `"Not merged: <check> did not pass"`, `"Not merged: the checks were not read yet"`) and can be tapped again, the way `_merge`'s `stop(..., refused=True)` leaves a request.
   - The tap when `refusal` finds the pull request is a draft again, or at another head: refused with `refusal`'s words.
2. `decisions.run_of`: for a `run.json` of this kind return `{"repo", "branch", "base", "worktree": run["worktree"], "pane": None, "title", "evidence_dir": str(run_dir), "kind": "full-access", "card": run_card, "multiplexer": None, "agent_kind": None}` (today it reads `run["launch"]["pane"]`, which this record lacks).
3. `track.sweep`: after `read_pr`, when `answer(run, now)["state"] == "ready"` and no open, answered or executing build request of the card has `head == pr["head"]`: `decisions.create("build", card, ...)` with the fields above, then `decisions.stale_others(card, ("build",), req["id"], "superseded by a newer head")`.
4. `decisions._merge` (`:1049`), only when `run["kind"] == "full-access"`: (a) add `statusCheckRollup` to the `fields` it reads (its list has `mergeStateStatus` but not the rollup); (b) after the `MERGEABLE` check and before `gh pr merge`, take `result = reading(req, pr)["result"]` (`decisions.py:395`; it saves the reading too) and, unless it is `"passed"`, `stop(<the words of the test above>, refused=True)` and return; (c) on `MERGED` use `transition(rid, ("executing",), "done", outcome=...)` with a plain outcome text `"Merged PR #<n>"` and no `activate()` / `merged()` call. The other branches need no guard: `skipped_pipeline` is None for a run that is no pipeline, and `by_rule` and `rule` are unset for a tap on a request this plan makes. Keep the read-back loop, `unconfirmed` and `QUEUED` as they are. Change nothing for other kinds: the whole of `tests/test_decisions.py` and `tests/test_release.py` must still pass.

**Verify:** `bash scripts/test-engine.sh tests/test_track_merge.py tests/test_decisions.py tests/test_release.py tests/test_inbox.py`

## Task 6
**A Sandboxed launch ends the Full access record of its branch**

**Exists because:** a track that goes Sandboxed would show two rows in Home, and `launch_run` refuses a branch that another run holds.

**Model:** sonnet

**Files:** `engine/muster/adhoc.py`; new `engine/tests/test_track_launch.py`.

**Steps, test first:**

1. Tests in `engine/tests/test_track_launch.py`: with a Full access record on `feat/x` (and its worktree removed with `git worktree remove`, as the skills do before a launch), `adhoc.launch_run(clone, "feat/x", ...)` (drive it as the launch tests in `engine/tests/test_adhoc.py` do) succeeds, the Full access card is archived with `retired.reason == "a Sandboxed run took the branch"`, and `status.snapshot()["runs"]` has one run for the branch. With the Full access worktree still there, the record is not ended, and the launch fails as it does today for a branch that a run holds.
2. In `launch_run`, inside the `launch.lock` block before `branch_holder` is read (about `adhoc.py:845`): `held = branch_holder(repo, branch)`; if held and `track.is_ours(runs.load(held))` and its `worktree` is not a directory: `track.end(held, "a Sandboxed run took the branch")`. Then go on as today (`branch_holder` now finds no holder, since it skips archived cards).

**Verify:** `bash scripts/test-engine.sh tests/test_track_launch.py tests/test_adhoc.py`

## Task 7
**Forge's hook script reports Claude Code and Codex sessions**

**Exists because:** nothing sends the events of Task 2 from a person's own session today; `hooks/hooks.json` has only `SessionStart`.

**Model:** sonnet

**Files:** new `hooks/track.sh` (executable); `hooks/hooks.json`; new `hooks/track.test.sh`; `AGENTS.md` (add `bash hooks/track.test.sh` to the Test line, and one sentence on what the hook does).

**Interfaces given to Task 8:** `bash hooks/track.sh <Event>` with the payload JSON on stdin, where `<Event>` is one of `UserPromptSubmit`, `PostToolUse`, `PermissionRequest`, `Stop`, `SessionEnd`, `Ask`. It prints nothing, exits 0 always, and returns before muster runs.

**Steps, test first:**

1. `hooks/track.test.sh`, in the style of `hooks/session-start.test.sh` (`mktemp -d`, `GIT_CEILING_DIRECTORIES`, a `trap` that removes it): a scratch repository with one commit and `.claude/dev-loop.md` holding `routing: on` committed on its main branch, a linked worktree, and a fake `muster` first on `PATH` that appends its arguments and its stdin to a log file, and for `track` writes `<git dir>/muster-card.json` of the cwd it was given. Because the script works in the background, each case waits up to 5 s for the log (a loop of `sleep 0.1`); a case that expects no call waits 1 s and then checks that the log is empty. Cases:
   - In the worktree, `UserPromptSubmit` with `{"cwd": <worktree>, "session_id": "s1"}`: the log shows `track --cwd <worktree>`, then `hook prompt` with a payload that has `at` (a number), `session_id`, `cwd` and `agent: "claude"`.
   - A second event: no second `track` call (the link file exists).
   - `Stop` → `hook stop`. `SessionEnd` → `hook session-end`. `PermissionRequest` → `hook ask` with the payload unchanged but for the added keys. `PostToolUse` with `tool_name: "request_user_input_async"` → `hook ask`; with `tool_name: "Bash"` → `hook prompt`. `Ask` → `hook ask`.
   - A payload with `turn_id` gives `agent: "codex"`; a payload that already has `agent` keeps it.
   - `HC_TERMINAL_ID=t9` gives `address: {"multiplexer": "herdr-core", "pane": "t9"}`; else `HERDR_ENV=1` with `HERDR_PANE_ID=p1` gives `{"multiplexer": "herdr", "pane": "p1"}`; else `ORCA_TERMINAL_HANDLE=h` gives `{"multiplexer": "orca", "pane": "h"}`; none: no `address` key. (Order as `multiplexers/README.md` Detect. The test must unset all four variables first: it may itself run inside a multiplexer.)
   - In a linked worktree whose `muster-card.json` has no `kind` (write `{"card": "t_x", "issue": 7}`: an issue run's or a Sandboxed run's own worktree, with a person's own session in it): muster is never called, neither `track` nor `hook`. A person's prompt must never reach another run's hook entry.
   - When the fake `muster track` writes no link file (a branch that a Sandboxed run holds): no `hook` call; the file `<git dir>/muster-no-track` exists; a second event within 10 minutes calls neither `dev-loop.sh` nor `muster` (check the log).
   - In the main checkout: muster is never called. With `routing: off` and no link file: never called. With `MUSTER_PANE=1`: never called (a Sandboxed agent's pane already reports through its own hooks). With no `muster` on `PATH`, and with no `jq`: exit 0, nothing printed.
   - In every case stdout and stderr of the script are empty and the exit code is 0.
2. `hooks/track.sh`:

   ```bash
   #!/usr/bin/env bash
   # Reports a session's events to muster for a Full access run. Prints nothing, never fails, never waits.
   event="${1:-}"
   [ -z "${MUSTER_PANE:-}" ] || exit 0
   command -v muster >/dev/null 2>&1 && command -v jq >/dev/null 2>&1 || exit 0
   payload="$(cat)"
   here="$(cd "$(dirname "$0")" && pwd)"
   payload="$(jq -c --arg hc "${HC_TERMINAL_ID:-}" --arg he "${HERDR_ENV:-}" --arg hp "${HERDR_PANE_ID:-}" --arg orca "${ORCA_TERMINAL_HANDLE:-}" '
     .at = now
     | .agent = (.agent // (if has("turn_id") then "codex" else "claude" end))
     | if $hc != "" then .address = {multiplexer: "herdr-core", pane: $hc}
       elif $he == "1" and $hp != "" then .address = {multiplexer: "herdr", pane: $hp}
       elif $orca != "" then .address = {multiplexer: "orca", pane: $orca} else . end' <<<"$payload" 2>/dev/null)" || exit 0
   [ -n "$payload" ] || exit 0
   (
     cwd="$(jq -r '.cwd // empty' <<<"$payload")"; [ -n "$cwd" ] || cwd="$PWD"
     gd="$(git -C "$cwd" rev-parse --absolute-git-dir 2>/dev/null)" || exit 0
     common="$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || exit 0
     [ "$gd" != "$common" ] || exit 0
     if [ ! -f "$gd/muster-card.json" ]; then
       [ -z "$(find "$gd/muster-no-track" -mmin -10 2>/dev/null)" ] || exit 0
       (cd "$cwd" && bash "$here/dev-loop.sh" 2>/dev/null) | grep -q '^routing: on$' || exit 0
       muster track --cwd "$cwd"
       [ -f "$gd/muster-card.json" ] || { : > "$gd/muster-no-track"; exit 0; }
     fi
     jq -e '.kind == "full-access"' "$gd/muster-card.json" >/dev/null 2>&1 || exit 0
     case "$event" in
       UserPromptSubmit) to=prompt ;;
       PostToolUse) case "$(jq -r '.tool_name // empty' <<<"$payload")" in request_user_input*) to=ask ;; *) to=prompt ;; esac ;;
       PermissionRequest|Ask) to=ask ;;
       Stop) to=stop ;;
       SessionEnd) to=session-end ;;
       *) exit 0 ;;
     esac
     muster hook "$to" <<<"$payload"
   ) >/dev/null 2>&1 </dev/null &
   exit 0
   ```

   The subshell must not hold the caller's stdout open (the redirects do that); the here-string still feeds `muster hook` its payload. `.at = now` is taken before the background step so Task 2 can drop an event that lands late. If `shellcheck` or the test shows a fault in this script, fix the script and keep the behaviour the test cases state.
3. `hooks/hooks.json`: keep `modules` and `SessionStart` as they are, and add `UserPromptSubmit`, `PostToolUse`, `PermissionRequest`, `Stop` and `SessionEnd`, each one entry `{"hooks": [{"type": "command", "command": "\"${CLAUDE_PLUGIN_ROOT}/hooks/track.sh\" <Event>"}]}` (no `matcher`, so every tool). Do not register `PreToolUse` or `PostToolUseFailure`. The `PermissionRequest` hook prints no decision, so the person's own prompt goes on as before (proved for Claude and Codex on 2026-12-09). Add to `hooks/track.test.sh` a check that `jq -e` reads `hooks/hooks.json` and that it names exactly these six events.
4. In the pull request body add this line, as learning :83 asks for a file Codex reads: "Not tested from this branch: Codex reads `hooks/hooks.json` after the release and shows Hooks need review once."

**Verify:** `bash hooks/track.test.sh && bash hooks/session-start.test.sh && bash hooks/multiplexers.test.sh`

## Task 8
**The pi and omp extension reports the same events**

**Exists because:** pi and omp run no `hooks/hooks.json`; without this their sessions have no record.

**Model:** sonnet

**Files:** new `pi/extensions/track.ts`; `package.json` (the `pi.extensions` list); new `pi/extensions/track.test.mjs`; `AGENTS.md` (name the third extension where the two are named).

**Interfaces taken:** Task 7's `hooks/track.sh <Event>`. The pattern to copy, not import (the forge side never imports the engine): `engine/muster/pi_events.ts` (how it spawns a detached command with the payload on stdin and a kill timeout, how it skips `ctx.agent.kind === "sub"`, and its event names). omp is detected as `pi/extensions/show.ts:47` does: `Boolean((pi as any).arktype)`.

**Event shapes, as real sessions sent them on 2026-12-09 (pi 1.7.0, omp 19.4.9); the fakes in the test use exactly these:**

- pi `ui_prompt_start`: `{type: "ui_prompt_start", reason: "ui_prompt", kind: "select"|"confirm"|"input"|"editor"|"custom", title?: string}` (a dialog of another extension came with `kind: "custom"` and no title); `ui_prompt_end`: the same keys.
- pi `session_shutdown`: `{type: "session_shutdown", reason: "quit"}`.
- omp `tool_call` for a question: `{type: "tool_call", toolName: "ask", toolCallId, input: {html: "<form>\n  <fieldset>\n    <legend>Which color do you prefer?</legend>\n    <label><input type=\"radio\" name=\"color\" value=\"Red\" checked> Red</label>…</fieldset>\n</form>"}}`.
- omp `tool_approval_requested`: `{type, sessionId, approvalId, toolName: "bash", toolCallId, approvalMode: "always-ask", prompt: {full: "Allow tool: bash\nCommand: touch o7e.txt", compact, session}, answerable: true}`; `tool_approval_resolved`: `{type, sessionId, approvalId, toolCallId, toolName, approved: true, by: "extension"|…}`.
- omp never sent `agent_settled` or `ui_prompt_start`; its turn end is `session_stop`.

**Steps, test first:**

1. `pi/extensions/track.test.mjs` in the pattern of `pi/extensions/show.test.mjs` (a `fakePi()` that collects `on` handlers; import the factory from `./track.ts`). The extension exports `const sender = { send(event, payload) {...} }` and calls `sender.send`, so the test replaces `sender.send` and records `(event, payload)` pairs without a process. Cases, for plain pi and for omp (fake `pi.arktype = {}`):
   - pi `input` `{text}` → `("UserPromptSubmit", {hook_event_name: "UserPromptSubmit", session_id, cwd, agent: "pi"})`; omp sends it from `before_agent_start` and has `agent: "omp"`.
   - `tool_result` → `("PostToolUse", {hook_event_name: "PostToolUse", tool_name: e.toolName, ...})`.
   - pi `agent_settled` → `("Stop", ...)`; omp `session_stop` → `("Stop", ...)`.
   - `session_shutdown`: pi with `reason: "quit"` → `("SessionEnd", ...)`, any other reason sends nothing; omp always sends it.
   - pi `ui_prompt_start` `{kind: "select", title: "Which color?"}` → `("Ask", {hook_event_name: "Ask", ask: {kind: "question", text: "Which color?", options: []}})` (no title: `text: "a question"`); `ui_prompt_end` → `("UserPromptSubmit", {hook_event_name: "UserPromptSubmit"})` (the answer ends the asking; `track.sh` maps it to `prompt`).
   - omp `tool_call` with `toolName: "ask"` → `("Ask", {ask: {kind: "question", text, options: []}})`, where `text` is the text of the first `<legend>…</legend>` in `e.input.html` with its tags removed, else `"a question"`; any other `tool_call` sends nothing.
   - omp `tool_approval_requested` `{toolName: "bash", prompt: {full: "Allow tool: bash\nCommand: touch x.txt"}}` → `("Ask", {ask: {kind: "approval", text: "Allow tool: bash Command: touch x.txt", options: []}})`; `tool_approval_resolved` → `("UserPromptSubmit", {...})`.
   - `ctx.agent.kind === "sub"`: nothing is sent. A handler that throws inside is caught: the agent never sees an error.
   - `session_id` comes from `ctx.sessionManager?.getSessionId?.()` and `cwd` from `ctx.cwd` (as `pi_events.ts:47-62`).
2. `track.ts`: the default export registers the handlers above; `sender.send` spawns `bash <plugin root>/hooks/track.sh <Event>` (the root from `import.meta.url`, as `pi/extensions/routing.ts` finds `hooks/routing.md`), detached and unref'd, stdout and stderr ignored, the payload JSON written to stdin, killed after 30 s, every error swallowed. No handler returns a value (returning one can block or change a tool call in pi).
3. `package.json`: add `"pi/extensions/track.ts"` to `pi.extensions`.
4. Check that the file loads: `node --experimental-strip-types --input-type=module -e 'await import(new URL("pi/extensions/track.ts", "file://" + process.cwd() + "/"))'`.
5. A proof with real agents, outside Verify (the design asks for it; skip an agent that is not installed and say so in the pull request body): in a scratch repository with a linked worktree, with a fake `muster` first on `PATH` that logs its arguments and stdin (as `hooks/track.test.sh` makes one) and a `.claude/dev-loop.md` with `routing: on` on its main branch, run `pi -e <repo>/pi/extensions/track.ts -p "run ls, then say done"` and the same with `omp`, each started through `zsh -lic '…'` so it has the login environment. The log must show `hook prompt` and `hook stop` for each. Put the two log excerpts in the pull request body.

**Verify:** `node --experimental-strip-types --no-warnings --test pi/extensions/track.test.mjs pi/extensions/show.test.mjs`

## Task 9
**Home prints a Full access run**

**Exists because:** Home labels every covered run that is not locked in "not locked in", and puts an unknown actor under Done; `idle` and `quiet` would show as Done.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`; `herdr/mods/forge/model.test.js`; `home/*.test.js` only where a fixture needs the new key. Read `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` first.

**Steps, test first:**

1. Tests in `model.test.js` (follow the tests PR #440 added for `covered()` runs):
   - `runs()` keeps `kind` from status (`r.kind`).
   - A track whose run has `kind: "full-access"`: `runLine` is `["full access", r0.text || r0.why]` (the engine's words already hold the task count for a draft, so the count is not printed a second time); a Sandboxed run still starts with `"sandboxed run"`; a run with `kind: null` and not locked in still starts with `"not locked in"`.
   - Actor `nobody` → the In progress group (`flight`); `human` → Needs you; `session` → In progress; `cleanup` and null → Done. For a Full access run these hold whatever the terminal's status and the pull request say (give the track a `blocked` agent and an open ready pull request, and state `working`/actor `session`: the group is `flight`).
   - `runLive` is true for actor `nobody`; `ownsTree(r, true)` is false for a Full access run with state `merged` (the person may remove the worktree).
   - In `home/*.test.js` (follow a test there that renders a run row): a Full access run whose `why` is `the agent asks you: <b>x</b> & [a](http://b)` renders with `&lt;b&gt;` in the page's HTML and no live tag or link (`home/page.js` escapes with `esc(`; this test holds it for the new text from outside).
   - A Full access run with state `ready` and a build request whose `actions` is `["merge"]`: the row carries the request, and `isMerge` is true for its choice (the Merge button and its confirm step already exist: `model.js:254-258`, `main.js:316-332`, `home/server.js:96-122`).
2. `model.js`: add `"nobody"` to `ACTS` (line 84) with a comment that it means in progress with no one acting; `runs()` maps `kind`; `runLine` as the tests say. Change no rule of the branch for a track that is not `covered()`: it stays for work with no record and for a machine with no muster.
3. Run the web Home tests: it imports `model.js`.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js && node --test home/*.test.js`

## Task 10
**The prompt line, the glossary and the manual**

**Exists because:** without the line Claude, Codex and omp asked in plain text 3 times of 3, which no event reports; and the glossary says a run is Sandboxed work only.

**Model:** sonnet

**Files:** `hooks/routing.md`; `hooks/session-start.test.sh`; `GLOSSARY.md`; `docs/muster/reference.md` (the `track` command and the `ask` hook event); `docs/muster/architecture.md` (the table row for `<git dir>/muster-card.json`, about line 110: it is now also the link of a Full access run; and the files `runs/<card>/sessions/*.json`, `runs/<card>/pr.json`); `herdr/mods/forge/AGENTS.md` (one sentence: a Full access run is covered, Home's own rules stay for a track with no record).

**Steps, test first:**

1. `hooks/session-start.test.sh`: add an assertion, in the style of its `jq -e '.hookSpecificOutput.additionalContext | test(...)'` lines, that the context contains `question dialog tool`. Run it: it fails.
2. `hooks/routing.md`: inside the `<dev-loop>` block, after the line that begins "Trivial one-file changes", add exactly: `When you need an answer from the human, ask with your question dialog tool (AskUserQuestion, request_user_input, ask), not in plain text: a plain-text question shows only as a stopped agent.` `pi/extensions/routing.ts` reads the same file, so no other copy changes (the invariant: `routing.md` is the single copy).
3. `GLOSSARY.md`: the **Run** entry becomes `One piece of work that the engine follows from start to end. A Sandboxed run is done by Sandboxed agents, and a person or the coordinator starts it. A Full access run is a track's work in the person's own session, and its record starts with the first hook event in the track's worktree.` Keep its `_Avoid_` line. In **Run state** (about line 26) change "Where a Sandboxed run is" to "Where a run is". Run `bash hooks/glossary.test.sh`.
4. The manual files as listed above, in the manual's own style (short facts, exact names).

**Verify:** `bash hooks/session-start.test.sh && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

## Task 11
**The walk: every row through real code**

**Exists because:** a state rule that only unit tests reach has shipped broken before (issues #436, #438); the design's point 11 and the repository's rule ask for a walk in the same pull request.

**Model:** sonnet

**Files:** new `engine/tests/test_track_walk.py`.

**Steps:**

1. Follow `engine/tests/test_state_walk.py` for the fixtures (`from tests.test_runs import board, clone  # noqa: F401`; `FakeGh` from `tests.test_release`, extended in this file, or in a small helper that Task 4's tests share, to answer `gh pr list --head` from a list the test changes: add a draft, mark it ready, merge it; the fake multiplexer as in Task 4) and its rule that a walk enters where the engine enters (learning :725). Entries allowed in this file: `cli.main(["track", "--cwd", ...])`, `events.hook(...)` with a payload on stdin (the helper of `test_events.py:89`), `runs.flush()`, `inbox.answer(...)` for the tap, `adhoc.launch_run`, and reading through `status.snapshot()`. Never write a session file, `pr.json` or a request by hand here, and never call `track.answer` directly, except where step 3 says so. Time moves by monkeypatching `time.time`. `decisions.ASK_GITHUB` is True in this file.
2. A module-level `SEEN = set()` and a helper `seen(card)` that takes the run from `status.snapshot()`, asserts `kind == "full-access"`, `run_state == state`, that `(run_state, actor)` is in `track.ROWS`, that `why` and `text` are not empty, adds the state to `SEEN` and returns the run.
3. One story (one test function, or several that share a module fixture and run in file order), in steps that each end with `seen(card)` and an assertion of the expected state and actor:
   - `track` in a fresh linked worktree, then a `prompt` event → `working`/`session`.
   - An `ask` event (AskUserQuestion payload) → `asking`/`human`, and `why` holds the question text. A `prompt` event → `working`.
   - `stop` → `waiting`/`human`. Time + 86400 s → `idle`/`nobody`.
   - A `prompt` event, then time + 900 s with no address → `quiet`/`nobody`. Then the first session's `stop`, a `prompt` event from a second session with an address whose fake multiplexer says the agent is gone, time + 900 s, `runs.flush()` → `ended-session`/`human`.
   - A fresh `prompt` then `stop` from a third session → `waiting` (the gone session no longer counts); FakeGh gains an open draft pull request with a checklist; time + 180 s; `runs.flush()` → `waiting` with "1 of 2 tasks done" in `why`.
   - The pull request becomes ready while a session works (a `prompt` event, time + 180 s, `runs.flush()`): `working` with "reviews PR" in `why` and no build request. `stop`, `runs.flush()` → `ready`/`human`, and `snapshot()["requests"]` has one build request with `actions == ["merge"]`.
   - The tap with the checks `running` is refused and names the checks; with the checks `passed` it merges (FakeGh records `pr merge`), `runs.flush()` → `merged`/`cleanup`, and no release request exists.
   - The worktree is removed (`git worktree remove --force` in the scratch clone), `runs.flush()`: the run is gone from `snapshot()["runs"]` and `runs.load(card)["retired"]["reason"] == "worktree gone"`. Row `ended` is the one row status never prints for long (the same sweep archives the card), so here, and only here, call `track.answer(runs.load(card), now)` directly, assert state `ended` and actor None, and add `"ended"` to `SEEN`.
   - A second record on another branch whose worktree is removed, then `adhoc.launch_run` on that branch: one run for the branch in `snapshot()["runs"]`, and it is not of kind `full-access`.
4. A last test, `test_every_row_was_walked`: `assert SEEN == {state for state, _ in track.ROWS}`. Skip it under pytest-xdist exactly as `test_the_walk_saw_who_acts` does (`engine/tests/test_state_walk.py:1168-1170`): `if os.environ.get("PYTEST_XDIST_WORKER"): pytest.skip("SEEN is per process under pytest-xdist")`.
5. If a step shows a bug in Tasks 1 to 6, fix the engine code in this task and say so in the task's commit message.

**Verify:** `bash scripts/test-engine.sh tests/test_track_walk.py tests/test_state_walk.py`

## Not in this plan

- **Design point 8, Reply and Answer from Home** (a text reply through the multiplexer for all four agents; an answer to a dialog or an approval for Claude, omp, and pi with forge's own ask tool). It is a second plan on a second branch after this one is merged, because it stands on what this plan saves (each session's `address` and `ask`, the state `asking`) and its two omp calls come from no document. Until then Home shows the question and the person answers in the terminal.
- Under Hermes the Merge request of Task 5 is shown in the chat channel like any request; issue #452 holds the chat question.
- Issues #450, #451, #452, #453 (deferred in the design).
- Spike evidence, if still on this machine: `/private/tmp/claude-501/s/873596209512/scratchpad/spike-hooks/` (event logs and the test extensions `pi-ext.ts`, `omp-ext.ts`). The plan does not depend on it.

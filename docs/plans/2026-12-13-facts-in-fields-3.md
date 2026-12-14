# Facts in fields, pull request 3: a reason has a code

**Design:** `docs/decisions/2026-12-13-facts-in-fields.md`

**Goal:** no engine code learns a fact from the words of a reason that a function returns. `decisions.refusal` and `decisions.rereview` give a code with the sentence, and `decisions.closed` and `adhoc.py` read the code. This is item 5 of the design's "Chosen approach", under the rule of its items 1 and 2. It is the last of the three pull requests. Pull requests 1 (#586) and 2 (#587) are merged: their code and their tests are the pattern.

**Branch:** `feat/facts-in-fields-3`

**Whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/contract.test.js && bash hooks/glossary.test.sh`

Paths are from the worktree root. Run every command from there. Never run pytest from the repository root: the engine suite is `bash scripts/test-engine.sh [pytest arguments]` (it needs `engine/.venv`: `cd engine && uv sync`). Line numbers are those at `main` (48f0e9db); find each place by its text. This plan is short on purpose (the human's choice, 2026-12-13): it names every file, name, value and test, and the coder writes the code once. Read `AGENTS.md`, `engine/AGENTS.md` and `GLOSSARY.md` first; say "request", never "card", in new text.

## What is known

- A reason is never saved and read again: `closed()` and `adhoc.py` test a reason in the same call that made it. So there are no old records to fix, and this pull request has no one-time step and no marker. Check it once with `grep -n "closed(\|rereview(" engine/muster/*.py`: if a reason from `refusal` or `rereview` is saved in a record or in a move's args and tested later, stop and report it.
- `muster status --json` prints no code and no reason of these two functions. Nothing under `herdr/`, `home/`, `hooks/` or `skills/` changes.
- Followed: `engine/tests/test_facts_owned.py` (`WORDS_READ`: a pattern of words that code once read, with the files that may still name it) and `engine/tests/test_state_walk_words.py` (the walk with other words). `docs/learnings.md`, sections "facts-in-fields (PR #586)" and "facts-in-fields-2 (PR #587)".

## Task 1
**A refusal has a code, and closed() reads it**

**Exists because:** `decisions.closed` (`engine/muster/decisions.py` :1263) looks for the words `" is CLOSED"` in a sentence made for a person; a change of that sentence would end a Build request that the human decided to keep.

**Model:** opus

**Files:** `engine/muster/decisions.py`, `engine/tests/test_outside.py`, `engine/tests/test_facts_owned.py`, `engine/tests/test_state_walk_words.py`, and each test file that the change of the return value breaks.

**Interfaces:**
- `decisions.REFUSALS = ("closed", "other")`: the codes of a refusal. `closed`: the pull request's state is `CLOSED`. `other`: every other reason.
- `decisions.NOT_OPEN = "{url} is {state}, not OPEN"`: the sentence for a pull request that is not open, as a template, so a test can put other words there.
- `decisions.refusal(run, url, pr, head, draft_ok=False)` returns the pair `(code, why)`: `(None, None)` when the pull request is the run's own open one at `head`, else a code of `REFUSALS` and the sentence it returns today. The sentences do not change.
- `decisions.closed(req, code)` takes the code: true when `code == "closed"` and the run has a stored state.

### Step 1: the failing tests

1. In `engine/tests/test_outside.py`, after `test_a_closed_pull_request_keeps_the_request_open` (:104), add `test_a_closed_pull_request_keeps_the_request_open_with_other_words(ship, tmp_path, monkeypatch)`: the same steps, with `monkeypatch.setattr(decisions, "NOT_OPEN", "Other words {url} {state}")` first, and at its end `assert decisions.refusal(...)[0] == "closed"` for that closed pull request (take the arguments from the request, as `obsolete` does). It fails before the change (`NOT_OPEN` does not exist, so the `setattr` raises) and passes after.
2. In `engine/tests/test_facts_owned.py`, add to `WORDS_READ`: `"a refusal's words": (re.compile(r"""["'] is CLOSED["']"""), {})`, with a comment that names `decisions.closed` as the reader of the code. It fails before the change.
3. In `engine/tests/test_state_walk_words.py`, in the fixture `other_words`, add `monkeypatch.setattr(decisions, "NOT_OPEN", OTHER + ": {url} {state}")`. If a walk then fails, a reader still reads those words: fix that reader, never the walk.

### Step 2: the implementation

In `engine/muster/decisions.py`:
- Add `REFUSALS` and `NOT_OPEN` above `refusal` (:421). Change `refusal` to return the pair. Its docstring says what the pair is.
- Change `closed` (:1263) to take the code. No code in `engine/muster/` may hold the words `" is CLOSED"` after this.
- Change every caller of `refusal` to take the pair, `code, why = refusal(...)`: `obsolete` (:457, :459, :477), the `recommend` command (:908), the send-back (:1234, :1240), and the merge (:1328, :1352, :1364). Where the sentence was used as a truth value or put into a text, use `why` as before. A pair is always true, so no caller may test the whole return value.
- `obsolete` :459 is such a test today (`and not refusal(...)`, the run's own pull request at a head pushed from outside): it becomes a test of the second value (`refusal(...)[1] is None`). Find the test that covers a head pushed from outside (`grep -n "moved\|outside" engine/tests/test_decisions.py engine/tests/test_outside.py`), and check that it fails when :459 is left as it is; if no test fails, add one beside it.
- `obsolete` :477 and the send-back :1240 call `closed(req, code)`. The texts made from `why` there (:1241) stay.
- `obsolete` :483 makes the same sentence a second time (`f"{req['pr']} is {pr.get('state')}, not OPEN"`): make it from `NOT_OPEN` too, so the sentence has one source.
- In the merge, the inner function `stop(why, refused=False)` (:1304) calls `closed(req, why)` two times. Give it a third argument `code=None`, test `closed(req, code)` once, before `why` gets its "reopen" words, and use that one result in both places. Each of :1328, :1352 and :1364 sets `code` and `why` together, so the code is never that of an earlier read. Pass the code only at the call that passes `refusal`'s sentence (`stop(why, code=code)`, about :1385). The other calls of `stop` pass words of another source (an exception, GitHub's merge error, the merge rule's reason) and no code: such a text no longer gets the "reopen" words if it happens to hold `" is CLOSED"`, and that is intended.
- Find every other caller and every test double with `grep -rn "refusal(\|\"refusal\"" engine/muster engine/tests` (`roles.multiplexer_refusal` and the `refusal` key of `tests/test_pipeline_loop.py` are other things: leave them). `tests/test_moves_requests.py` :138 replaces `decisions.refusal` with a function that raises: it stays as it is.

Run the Verify command, then `(cd engine && uv run ruff check muster tests)`.

**Verify:** `bash scripts/test-engine.sh tests/test_outside.py tests/test_decisions.py tests/test_moves_requests.py tests/test_track_merge.py tests/test_kinds.py tests/test_pipeline_branch.py tests/test_facts_owned.py tests/test_state_walk_words.py -q`

## Task 2
**A re-review that cannot start has a code, and adhoc.py reads it**

**Exists because:** `adhoc.py` (:265, :427) tests `why.startswith(decisions.BUSY_RUN)` to know that the run's lock was busy; that is a fact read from the first words of a sentence.

**Model:** sonnet

**Files:** `engine/muster/decisions.py`, `engine/muster/adhoc.py`, `engine/tests/test_review_end.py`, `engine/tests/test_revision_retry.py`, `engine/tests/test_facts_owned.py`.

**Interfaces:**
- `decisions.rereview(run_card, run=None, again=False)` (:308) returns three values, `(review, code, why)`: `(review, None, None)` when a review is due; `(None, None, None)` when no send-back was delivered; `(None, "busy", why)` when the run's lock is held or its move is not finished (the `core.LaunchError` branch, :343); `(None, "wait", why)` for every other reason (the worktree is gone, `adhoc.verify` gave a reason, no new commits). The sentences do not change. `decisions.BUSY_RUN` stays: it is the words of the busy sentence.
- `decisions.REREVIEWS = ("busy", "wait")`: the codes, beside `BUSY_RUN` (:1043).
- `adhoc.py` :262 and :421 take the three values; :265 and :427 test `code == "busy"` (and :265 `code != "busy"`), never the sentence.

### Step 1: the failing tests

1. `engine/tests/test_review_end.py` :254-:256: take three values, and assert `code == "busy"` in place of `why.startswith(decisions.BUSY_RUN)`.
2. `engine/tests/test_revision_retry.py` :148, :166, :286: each stand-in for `decisions.rereview` returns three values. At :286 give the code `"wait"`. Add one test beside it: a stand-in that returns `(None, "busy", "Other words")` for a `stalled` event asks the human nothing (the next flush looks again), and one that returns `(None, "wait", decisions.BUSY_RUN + ": x")` does ask. It follows the test at :286 for how a stalled event is made and how the question is found. Both fail before the change.
3. In `engine/tests/test_facts_owned.py`, add to `WORDS_READ`: `"the busy words of a re-review": (re.compile(r"startswith\((?:decisions\.)?BUSY_RUN"), {})`. It fails before the change.

### Step 2: the implementation

Change `rereview` and its two callers in `adhoc.py` as the interfaces say. Find every other caller and test double with `grep -rn "rereview(\|\"rereview\"" engine/muster engine/tests` (`tests/test_no_card_read.py` :163 names the function only: it stays). Run the Verify command, then `(cd engine && uv run ruff check muster tests)`.

**Verify:** `bash scripts/test-engine.sh tests/test_review_end.py tests/test_revision_retry.py tests/test_no_card_read.py tests/test_conflicts.py tests/test_facts_owned.py tests/test_state_walk_words.py -q`

## Task 3
**Two more reasons get a code: a checkout that cannot be kept, and a file that is not there**

**Exists because:** the review of this plan found the same fault in two more places: `cleanup.ask` (`engine/muster/cleanup.py` :598) looks for the words `"cannot preserve"` in a reason to decide if it offers "Back up and remove", and `pipeline.blocked_note` (`engine/muster/pipeline.py` :264) tests `why.startswith("no ")` to know that no note file is there. A change of either sentence would offer to remove work that cannot be backed up, or show a missing note as a fault. The human's rule (2026-12-13): the same problem gets the same treatment, in the same design.

**Model:** opus

**Files:** `engine/muster/cleanup.py`, `engine/muster/pipeline.py`, `engine/tests/test_cleanup.py`, `engine/tests/test_orchestrator_files.py`, `engine/tests/test_facts_owned.py`.

**Interfaces:**
- `cleanup.ask(link, reason, signature, run_card=None, preservable=True)`: `preservable` says if cleanup can back up the work. It offers "Back up and remove" only when `preservable and removable(run_card)`. The caller knows the fact where `unpreservable()` (:327, called at :527) gave a reason or None: carry that fact (a boolean, or the name `hard` it already has) beside the reason to the two calls of `ask` (:752, :758). The sentences of `unpreservable` do not change.
- If the reason reaches `ask` from a saved record of an earlier pass, and not from the same pass that called `unpreservable`, the fact must be saved in that record beside the reason, with no reader of the words left. If that needs a one-time step for old records, stop and report it: this plan has none.
- `pipeline._read_file(path, cap, what)` (:236) returns three values, `(bytes, None, None)` or `(None, code, why)` with the code `"missing"` (no regular file: no file, a link, a FIFO) or `"big"` (over the cap). Its five callers (:262, :279, :310, :364, :1638) take three values; only `blocked_note` reads the code (`code == "missing"`: no note). The sentences do not change.

### Step 1: the failing tests

1. `engine/tests/test_cleanup.py`: beside the test at :765 (it replaces `cleanup.unpreservable` with a function that returns `"cannot preserve: b.py is marked assume-unchanged"` and expects the choices `[["Keep it"]]`), add the same test with the returned sentence `"Other words: b.py"`: the choices are still `[["Keep it"]]`. It fails before the change.
2. `engine/tests/test_orchestrator_files.py`: beside the tests at :122-:129, add one that replaces `pipeline._read_file` with a function that returns `(None, "missing", "Other words")` and expects `pipeline.blocked_note(walls) is None`, and one with `(None, "big", "no words")` that expects the sentence back. Both fail before the change.
3. `engine/tests/test_facts_owned.py`, in `WORDS_READ`: `"the words of a checkout that cannot be kept": (re.compile(r"""["']cannot preserve["'] (?:not )?in """), {})` and `"the first word of a file's reason": (re.compile(r"""why\.startswith\(["']no ["']\)"""), {})`. Both fail before the change.

### Step 2: the implementation

Change the two places as the interfaces say. Find every caller and test double with `grep -rn "\bask(\|unpreservable\|_read_file(" engine/muster/cleanup.py engine/muster/pipeline.py engine/tests`. Run the Verify command, then `(cd engine && uv run ruff check muster tests)`.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_orchestrator_files.py tests/test_pipeline_loop.py tests/test_pipeline_design.py tests/test_orchestrator_answer.py tests/test_facts_owned.py -q`

## Task 4
**The readers of an older muster's records say what they are**

**Exists because:** the design keeps three readers of words (its "Cut and why": the records of an older muster have no fields) and says each gets a comment; without it the next reader of the code takes them for a fault of the rule, or copies them.

**Model:** sonnet

**Files:** `engine/muster/events.py`, `engine/muster/carries.py`, `engine/muster/pipeline.py`. Comments only: no code changes.

**Interfaces:** none.

### Step 1: the comments

Put this comment, on a line of its own, directly above each of the three places (shorten nothing; wrap it to the line length of `engine/pyproject.toml`):

`# A one-time reader of an older muster's record, which has no field for this: it reads the words (kept by docs/decisions/2026-12-13-facts-in-fields.md, "Cut and why"). New code saves a field and reads that.`

1. `engine/muster/events.py`: above the statement that starts `opened = ("stalled" if adhoc.STALLED in text` (about :109).
2. `engine/muster/carries.py`: above the line `if key.startswith("muster-activate:") and len(parts) == 3 and c.get("status") == "blocked":` (about :78), whose body tests `reason.startswith("Activation unknown")`.
3. `engine/muster/pipeline.py`: above the statement that starts `refused = state["code"] == "publish" if "code" in state else (` (find it with `grep -n 'stopped by a muster that saved no code' engine/muster/pipeline.py`).

Then run `(cd engine && uv run ruff check muster tests)`.

**Verify:** `test "$(grep -c "A one-time reader of an older muster's record" engine/muster/events.py engine/muster/carries.py engine/muster/pipeline.py | grep -c ':1$')" = 3`

## Not in this plan

- Issue #453 (the release of a Full access merge): its own design, written after this pull request. The human's answers are on the issue.
- Issue #563 and issue #585 (the deletion of the one-time steps of pull requests 1 and 2).
- `decisions.BUSY_TAP`: no code reads its words (a test compares a saved outcome with the constant itself).
- `states.old_problem` (`engine/muster/states.py` :944-:948) reads the words of an old problem row: it is the one-time reader of pull request 2, and issue #585 deletes it.
- The design's item 5 names only `refusal` and `rereview`. Task 3's two places are the same fault, found by the review of this plan: the build writes them under "Deviations" in the design file.
- The manual (`docs/muster/`) names neither function: no change there. The build adds its lines to `docs/learnings.md` and to the design's "Deviations".
- No gap after the pull: nothing saved changes shape, so this pull request needs no `muster flush` and rewrites no record.

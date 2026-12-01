# Fewer stops in a handed-off build

**Goal:** a handed-off build stops and waits for a person only when a person is needed. Three changes: a review after a fix round checks the fix instead of sweeping the task again; at the round limit muster parks open findings in an issue and goes on unless one is a p1; and two retries (a missed re-review after a send-back, issue #149; a Merge tap on GitHub's `UNKNOWN` merge state, issue #150).

**Design:** `docs/decisions/2026-11-30-fewer-stops.md`

**Branch:** `fix/fewer-stops`

**Verifies the whole feature** (run by the coordinator outside the wall, from the repository root; the engine suite takes about 8 minutes where Hermes is installed):

```bash
bash scripts/test-engine.sh -q && bash hooks/standards.test.sh && node --test herdr/mods/forge/contract.test.js
```

**Read and followed**
- `AGENTS.md` and `engine/AGENTS.md`: engine tests run only through `scripts/test-engine.sh`; `gh` and the standard library before code of our own; no new setting. `skills/build/SKILL.md` is forge's own file; no copied standard (`hooks/standards.test.sh`) is touched.
- `docs/decisions/2026-11-29-forge-muster-merge.md` and `docs/decisions/2026-11-28-role-pipeline.md`: the pipeline, its stop question, the reviewer's read-only wall.
- `docs/learnings.md`, `handoff-fixes` (PR #122): a Verify names whole test files that pass inside the wall, no `-k`, no whole suite; a plan step that leans on a test fixture is written after reading the fixture (every fixture a task uses is described in it, with its file); a fix that adds a path for an exceptional state brings that state's whole life with it.
- `docs/learnings.md`, `muster: role-pipeline` (PR #102): one save per transition; an answer is saved as state before it is acted on (the parked issue's URL); a file an agent wrote reaches GitHub only inside a code fence.
- `docs/learnings.md`, `import-muster` (PR #80) and `forge-owned-guidance` (PR #8): single-file test runs in task Verify lines; `/usr/bin/grep` in a Verify, not the shell's wrapped `grep`.

**How this plan was checked:** the code blocks of tasks 1, 2 and 4 to 7 (and of three tasks since cut from this plan) were all applied to a copy of `engine/` at commit `e93bb53`. With all of them applied, every test file a Verify line names passes there with `engine/.venv`'s Python, an empty environment, no `hermes` on PATH and no Hermes modules; the new test files fail against the unchanged engine. After the plan review, tasks 4, 5 and 6 changed (a second filing joins the same issue, the branch brief quotes what was parked, `revised` stops on local facts); the code blocks of tasks 1, 2 and 4 to 7 as they stand now were applied to a fresh copy and every test file a Verify line names passed again (808 passed, 1 skipped for a missing Hermes module). The tasks were not run one at a time, and the two `grep` Verify lines (tasks 3 and 8) were not run.

**Order:** tasks 1 to 3 are change 1; 4 and 5 change 2; 6 and 7 the two retries; 8 is the manual. Each task depends only on lower numbers. Tasks 2 and 5 edit `engine/muster/pipeline.py` after earlier tasks did: places are named by their text.

## Task 1
**The brief of a review that follows a fix round**

**Exists because:** every review round of a task gets the same whole-task brief today, so each round is a new sweep that raises new findings; the later rounds need a brief that hands over the earlier findings and the fix's diff, and it has to exist before the loop can use it.

**Model:** sonnet

Ground rules for this task (you see only this task): work in the repository root. Run engine tests only as `bash scripts/test-engine.sh -q tests/<file>.py` from the root, never bare `pytest` from the root, never the whole suite. Line numbers below are from commit `e93bb53`; an earlier task of this plan may have moved them, so find each place by the quoted text. `engine/AGENTS.md` holds for every change under `engine/`: use `gh`, git and the standard library, add no dependency, add no setting. Change only the files this task lists.

**Files**
- `engine/muster/pipeline.py` (edit)
- `engine/tests/test_pipeline_recheck.py` (new)

**Interfaces**
- Takes: `reviewer_brief(task, base, out, lens_text, note=None)` (`engine/muster/pipeline.py:347`), `DATA_NOTE` (`pipeline.py:85`).
- Gives task 2: the constants `CONFIRM` and `RECHECK`, and `recheck_brief(task, fix, out, lens_text, note=None)`, where `fix` is a dict `{"base": <commit id>, "feedback": <quoted findings text>}`. It returns the brief text.

**Pattern followed:** the `branch-rereview` branch of `begin()` (`pipeline.py:664`), which already wraps the findings in a `{"text": ...}` task and passes it to `reviewer_brief`. Tests follow the pure brief tests in `engine/tests/test_pipeline_text.py` (`test_reviewer_brief_order`).

**Steps**

1. Write the failing test first. Create `engine/tests/test_pipeline_recheck.py` with exactly:

```python
"""pipeline recheck: the first review of a task sweeps its whole diff; a review after a fix round confirms the
earlier findings on the fix's diff (docs/decisions/2026-11-30-fewer-stops.md, change 1)."""

from muster import pipeline

TASK = {"n": 1, "title": "T", "text": "## Task 1\n**T**\n\nDo it."}
FIX = {"base": "abc1234", "feedback": "> p2 confirmed a.py:1: wrong Scenario: it breaks"}


def test_a_recheck_brief_names_the_fix_diff_the_findings_and_the_p1_rule():
    text = pipeline.recheck_brief(TASK, FIX, "/s/findings.json", "- correctness: attack")
    assert text.startswith("Review only the change `git diff abc1234..HEAD` against the task below. "
                           "Write your findings to `/s/findings.json`.")
    assert pipeline.CONFIRM in text and "only when it is a p1" in text
    assert text.index("## Lenses") < text.index(pipeline.CONFIRM) < text.index(pipeline.DATA_NOTE)
    assert text.index(pipeline.DATA_NOTE) < text.index(FIX["feedback"]) < text.index("Do it.")


def test_a_recheck_brief_carries_the_humans_ruling_above_the_findings():
    text = pipeline.recheck_brief(TASK, FIX, "/s/f.json", "- l: c", "No cache here.")
    assert text.index("## A ruling from the human") < text.index("No cache here.") < text.index(pipeline.CONFIRM)
```

2. Run `bash scripts/test-engine.sh -q tests/test_pipeline_recheck.py`: it fails (`pipeline` has no `recheck_brief`).

3. In `engine/muster/pipeline.py`, directly above the line `HANDBACK = ("The plan's tasks are built and reviewed, ...` (line 87), add:

```python
CONFIRM = "Confirm each finding below is fixed by this change, and that the change breaks nothing else."
RECHECK = (CONFIRM + " Report a finding below that is not fixed, and anything this change itself breaks, at its own "
           "severity. Report anything else only when it is a p1: the branch review reads the whole change later.")
```

4. Directly above `def branch_brief(lens, base, out, note=None):` (line 353), add this function, followed by two blank lines:

```python
def recheck_brief(task, fix, out, lens_text, note=None):
    """A review after a fix round: the blocking findings of the review before it, to confirm on the diff since the
    commit that review read, above the task they are about. fix: {"base", "feedback"}, as review_step saved it."""
    text = (RECHECK + "\n\n" + DATA_NOTE + "\n\n" + fix["feedback"]
            + "\n\n## The task these findings are about\n\n" + task["text"])
    return reviewer_brief({"text": text}, fix["base"], out, lens_text, note)
```

5. In `begin()`, the `branch-rereview` branch holds these two lines (lines 667-668):

```python
        task = {"text": "Confirm each finding below is fixed by this change, and that the change breaks nothing "
                        "else.\n\n" + DATA_NOTE + "\n\n" + state["feedback"]}
```

Replace them with this one line (the text is unchanged: the sentence now has one copy):

```python
        task = {"text": CONFIRM + "\n\n" + DATA_NOTE + "\n\n" + state["feedback"]}
```

6. Run the Verify command. `tests/test_pipeline_branch.py` proves step 5 changed no text.

**Verify:** `bash scripts/test-engine.sh -q tests/test_pipeline_recheck.py tests/test_pipeline_text.py tests/test_pipeline_branch.py`

## Task 2
**Later review rounds check the fix, not the whole task**

**Exists because:** 13 of 16 round-limit stops came from a reviewer that swept the whole task again each round and raised new findings; without this task every round still starts `reviewer_brief(task, task["base"], ...)` and the earlier findings are gone by the time the review starts (`coder_step` clears `state["feedback"]`).

**Model:** sonnet

Ground rules for this task (you see only this task): work in the repository root. Run engine tests only as `bash scripts/test-engine.sh -q tests/<file>.py` from the root, never bare `pytest` from the root, never the whole suite. Line numbers below are from commit `e93bb53`; an earlier task of this plan may have moved them, so find each place by the quoted text. `engine/AGENTS.md` holds for every change under `engine/`: use `gh`, git and the standard library, add no dependency, add no setting. Change only the files this task lists.

**Files**
- `engine/muster/pipeline.py` (edit)
- `engine/tests/test_pipeline_recheck.py` (edit: made by task 1)
- `engine/tests/test_pipeline_loop.py` (edit: one assertion)

**Interfaces**
- Takes from task 1: `recheck_brief(task, fix, out, lens_text, note=None)` and `CONFIRM` in `engine/muster/pipeline.py`.
- Gives task 5: each task dict in `state["tasks"]` may now hold `"fix": {"base": <commit id the review read>, "feedback": <quoted blocking findings>}`. It is set by `review_step` whenever a review reports a p1 or p2, and read with `task.get("fix")` (a state saved before this change has no such key; do not add it to `new_state`).
- Rule this builds (the design's change 1, made exact): the brief is the recheck brief when an earlier review of this task reported a blocking finding, not merely when `task["rounds"] > 0`. A task whose only fix rounds came from a failed check has never been reviewed, so its first review is still a full sweep from `task["base"]`.

**Pattern followed:** `branch_fix_step` saves `state["rereview_base"] = publish.head(run)` before the fix is published and `begin()` reads it for the re-review (`pipeline.py:990` and `:670`). Here the commit is saved in `review_step`: the reviewer is read-only, so `HEAD` at that moment is the commit its findings are about. Tests follow `test_a_p2_finding_goes_back_to_a_coder` in `engine/tests/test_pipeline_loop.py` and reuse its `pipe` fixture (in it `publish.head` is `"base0"` before the first task commit, then `"sha1"`, `"sha2"`, ... one per commit; `findings(p, "p2")` writes the reviewer's file; `settle(p)` ends every session's turn and runs one flush).

**Steps**

1. Write the failing tests first. In `engine/tests/test_pipeline_recheck.py`, directly under the line `from muster import pipeline`, add:

```python
from tests.test_pipeline_loop import pipe  # noqa: F401 - fixture
from tests.test_pipeline_loop import brief, findings, settle, state, to_review
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures
```

and append to the end of the file (two blank lines before the first `def`):

```python
def fixed(p, *severities):
    """The reviewer reports these, a coder fixes them and its check passes: the next review has started."""
    findings(p, *severities)
    settle(p)
    assert state(p)["step"] == "coder"
    settle(p)
    assert state(p)["step"] == "review"


def test_the_first_review_sweeps_the_whole_task(pipe):
    to_review(pipe)
    text = brief(pipe)
    assert "git diff base0..HEAD" in text and pipeline.CONFIRM not in text and "Write part one." in text


def test_a_review_after_a_fix_round_confirms_the_findings_on_the_fix_diff(pipe):
    to_review(pipe)  # the task's commit is sha1
    fixed(pipe, "p2", "p3")
    task = state(pipe)["tasks"][0]
    assert task["fix"] == {"base": "sha1", "feedback": "> p2 real a.py:0: finding p2 Scenario: it breaks"}
    text = brief(pipe)
    assert "git diff sha1..HEAD" in text and "git diff base0..HEAD" not in text
    assert pipeline.CONFIRM in text and "> p2 real a.py:0: finding p2" in text and "finding p3" not in text
    assert "Write part one." in text  # the task the findings are about


def test_each_later_round_starts_from_the_commit_the_last_review_read(pipe):
    to_review(pipe)
    fixed(pipe, "p2")  # reviewed at sha1, fixed in sha2
    fixed(pipe, "p1")  # reviewed at sha2, fixed in sha3
    assert state(pipe)["tasks"][0]["fix"]["base"] == "sha2"
    assert "git diff sha2..HEAD" in brief(pipe) and "> p1 real a.py:0: finding p1" in brief(pipe)


def test_a_failed_check_between_two_reviews_keeps_the_findings_to_confirm(pipe):
    to_review(pipe)
    findings(pipe, "p2")
    settle(pipe)  # back to a coder
    pipe["fail"] = "FAILED tests/test_1.py"
    settle(pipe)  # its check fails: another coder, told of the check
    assert state(pipe)["step"] == "coder" and "The check" in brief(pipe)
    pipe["fail"] = None
    settle(pipe)
    assert state(pipe)["step"] == "review"
    assert "git diff sha1..HEAD" in brief(pipe) and "> p2 real a.py:0: finding p2" in brief(pipe)


def test_a_check_that_failed_before_any_review_still_gets_a_full_sweep(pipe):
    pipe["fail"] = "FAILED tests/test_1.py"
    settle(pipe)
    pipe["fail"] = None
    settle(pipe)
    assert state(pipe)["step"] == "review" and state(pipe)["tasks"][0]["rounds"] == 1
    assert "git diff base0..HEAD" in brief(pipe) and pipeline.CONFIRM not in brief(pipe)


def test_a_clean_recheck_ticks_the_task(pipe):
    to_review(pipe)
    fixed(pipe, "p2")
    findings(pipe)
    settle(pipe)
    assert state(pipe)["tasks"][0]["state"] == "done" and state(pipe)["at"] == 1
```

2. In `engine/tests/test_pipeline_loop.py`, `test_a_p2_finding_goes_back_to_a_coder` ends with these two lines, which assert the behavior this task removes:

```python
    settle(pipe)  # the fix passes its check: the next reviewer still reads the whole task from its first base
    assert state(pipe)["step"] == "review" and "git diff base0..HEAD" in brief(pipe)
```

Replace them with:

```python
    settle(pipe)  # the fix passes its check: the next reviewer reads the fix, from the commit the findings were about
    assert state(pipe)["step"] == "review" and "git diff sha1..HEAD" in brief(pipe)
```

3. Run `bash scripts/test-engine.sh -q tests/test_pipeline_recheck.py tests/test_pipeline_loop.py`: the tests that expect a recheck brief and the edited one fail (the two that pin the full sweep pass already).

4. In `engine/muster/pipeline.py`, `review_step` (line 903) ends:

```python
    if blocking(found):
        return fix(run, state, quoted(blocking(found)))
    tick(run, state, task)
```

Replace those three lines with:

```python
    if open_ := blocking(found):
        # What the next review of this task confirms, and the commit it starts from: the reviewer is read-only, so
        # HEAD is the commit these findings are about. Saved by fix, with the round.
        task["fix"] = {"base": publish.head(run), "feedback": quoted(open_)}
        return fix(run, state, task["fix"]["feedback"])
    tick(run, state, task)
```

(`fix()` calls `save(run["card"], state)` before anything else, so the new key is saved with the round count. `publish.head` raising `core.CommandError` propagates as every git failure in a step does: the flush logs it and the next flush judges the step again.)

5. In `begin()`, the `elif step == "review":` branch (line 653) ends with:

```python
        start_session(run, state, "reviewer", roles.reviewer_model(run["repo"]),
                      reviewer_brief(task, task["base"], str(out), lens_text(run), state["note"]), out=str(out),
                      label=f"t{task['n']}-reviewer")
```

Replace those three lines with:

```python
        again = task.get("fix")  # get: a task saved before this key. Set by review_step: a fix round came before
        text = (recheck_brief(task, again, str(out), lens_text(run), state["note"]) if again
                else reviewer_brief(task, task["base"], str(out), lens_text(run), state["note"]))
        start_session(run, state, "reviewer", roles.reviewer_model(run["repo"]), text, out=str(out),
                      label=f"t{task['n']}-reviewer")
```

6. Run the Verify command.

**Verify:** `bash scripts/test-engine.sh -q tests/test_pipeline_recheck.py tests/test_pipeline_loop.py`

## Task 3
**The build skill's step 4 says the same rule**

**Exists because:** a build run in a session (`/forge:build`) has the same loop as the pipeline, and without this its controller keeps dispatching a full-diff reviewer every round, which is the cause of the stops the design counts.

**Model:** haiku

You see only this task. Work in the repository root. Change only the one file named here, and only the one sentence boundary named here.

**Files**
- `skills/build/SKILL.md` (edit). This is forge's own file, not a copy of a file under `engine/` (`hooks/standards.test.sh` lists the copies; this file is not among them). Do not touch `skills/build/standard.md` or `skills/build/review-standard.md`.

**Interfaces:** none. `herdr/mods/forge/contract.test.js` reads this file for one sentence about Deviations bullets, which this task does not change.

**Pattern followed:** the surrounding step 4 text: one paragraph, imperative, commands in backticks.

**Steps**

1. Check first that the new sentence is absent: `/usr/bin/grep -c 'A review after a fix round is a fresh reviewer' skills/build/SKILL.md` prints `0`. (Use `/usr/bin/grep`: the shell's wrapped `grep` has miscounted in this repository.)

2. In `skills/build/SKILL.md`, step 4 (the line that starts `4. **Review.**`, line 32) contains this text exactly once:

```text
Findings and verdicts are that file's. Fix rounds go back to the implementer, capped at 3;
```

Replace it with (one line, no line break added; the rest of step 4 stays as it is):

```text
Findings and verdicts are that file's. The first review of a task reads the task's whole diff. A review after a fix round is a fresh reviewer handed the earlier review's blocking findings and the fix's diff (`git diff <the commit that review read>..HEAD`) in place of the task's diff, and told this: confirm each finding is fixed and that the fix breaks nothing else; report anything outside the fix only when it is a p1. What another full sweep would have found is left to /forge:review-branch, which reads the whole change through every lens. Fix rounds go back to the implementer, capped at 3;
```

3. Run `node --test herdr/mods/forge/contract.test.js` (it must still pass) and the Verify command.

**Verify:** `/usr/bin/grep -q 'A review after a fix round is a fresh reviewer' skills/build/SKILL.md`

## Task 4
**The issue's text, the gh call and the Deviations bullet for parked findings**

**Exists because:** at the round limit muster has to open a GitHub issue and record it, and it has no call that opens an issue or adds to one, no text for one, and a Deviations bullet that can name only p3 notes; task 5 needs all three.

**Model:** sonnet

Ground rules for this task (you see only this task): work in the repository root. Run engine tests only as `bash scripts/test-engine.sh -q tests/<file>.py` from the root, never bare `pytest` from the root, never the whole suite. Line numbers below are from commit `e93bb53`; an earlier task of this plan may have moved them, so find each place by the quoted text. `engine/AGENTS.md` holds for every change under `engine/`: use `gh`, git and the standard library, add no dependency, add no setting. Change only the files this task lists.

**Files**
- `engine/muster/publish.py` (edit)
- `engine/muster/pipeline.py` (edit)
- `engine/tests/test_pipeline_park.py` (new)

**Interfaces**
- Takes: `core.run(argv, env=None)` (returns stdout, raises `core.CommandError`), `publish.bot_env()` (`engine/muster/publish.py:41`), `pipeline.comment(title, findings)` (`engine/muster/pipeline.py:374`: the title, then the findings in a text fence with backticks replaced), `adhoc.said(text, limit)` (one line, capped), `MAX_ROUNDS`.
- Gives task 5:
  - `publish.open_issue(run, title, text)` returns the new issue's URL (a string starting `https://`), raises `core.CommandError` when gh fails or prints no URL. It is not safe to repeat.
  - `publish.issue_comment(run, url, text)` adds one comment to the issue at `url` and returns nothing; raises `core.CommandError` when gh fails. It is not safe to repeat. Task 5 uses it when a task's findings are parked a second time.
  - `pipeline.parked_issue(run, task, found, pr)` returns `(title, body)`; `found` is a list of finding dicts as `read_findings` returns them, `pr` the pull request's URL.
  - `pipeline.deviations(state)` names `task["parked"]` (the issue URL) in a done task's bullet when the key is set. A task without the key gets the same bullet as today: `engine/tests/contract/deviations.md` must not change (the Home mod's `contract.test.js` reads it).

**Pattern followed:** `publish.comment` and `publish.ready` (`publish.py:212`, `:224`) for a gh call made with `env=bot_env()`; `pipeline.comment` for agent-written findings on GitHub. The issue's shape is the one `skills/build/SKILL.md` step 4 gives its controller: a `[p<sev>]` title, the findings, and `From PR #<n>`.

**Steps**

1. Write the failing tests first. Create `engine/tests/test_pipeline_park.py` with exactly:

```python
"""pipeline park: at the round limit with no p1 open, muster parks the open findings in an issue and goes on
(docs/decisions/2026-11-30-fewer-stops.md, change 2)."""

import pytest

from muster import core, pipeline, publish

RUN = {"repo": "o/r", "title": "Build  it\nnow", "card": "t_1"}
P2 = {"severity": "p2", "verdict": "confirmed", "where": "a.py:1", "summary": "wrong `x`", "scenario": "it breaks"}
URL = "https://github.com/o/r/issues/7"


def test_open_issue_asks_gh_as_the_publishing_login_and_returns_the_url(monkeypatch):
    calls = []
    monkeypatch.setattr(publish, "bot_env", lambda: {"GH": "bot"})
    monkeypatch.setattr(core, "run", lambda argv, env=None: calls.append((argv, env)) or f"Creating issue in o/r\n\n{URL}\n")
    assert publish.open_issue(RUN, "[p2] t", "body") == URL
    assert calls == [(["gh", "issue", "create", "-R", "o/r", "--title", "[p2] t", "--body", "body"], {"GH": "bot"})]


def test_open_issue_without_a_url_is_a_failure(monkeypatch):
    monkeypatch.setattr(core, "run", lambda argv, env=None: "\n")
    with pytest.raises(core.CommandError, match="printed no issue URL"):
        publish.open_issue(RUN, "t", "b")


def test_the_parked_issue_names_the_run_the_task_the_findings_and_the_pull_request():
    title, body = pipeline.parked_issue(RUN, {"n": 2}, [P2], "https://github.com/o/r/pull/9")
    assert title == "[p2] Build it now, task 2: findings left at the round limit"
    assert "p2 confirmed a.py:1: wrong 'x' Scenario: it breaks" in body and "`x`" not in body  # fenced, as a comment
    assert body.endswith("From PR #9 https://github.com/o/r/pull/9")


def test_a_parked_tasks_deviations_bullet_names_the_issue_before_its_p3_notes():
    task = {"n": 1, "state": "done", "rounds": 3, "p3": [{}], "head": "1a2b3c4d", "parked": URL}
    [bullet] = pipeline.deviations({"tasks": [task]})
    assert bullet == ("- T1 commit 1a2b3c4 — deviation: 3 fix rounds after a failed check or a review finding; the "
                      "review's open findings were parked at the round limit, none of them a p1 — parked: "
                      f"{URL} and p3 notes in the pull request comment \"Task 1: notes from the review, not fixed\"")
    [plain] = pipeline.deviations({"tasks": [{**task, "p3": []}]})
    assert plain.endswith(f"— parked: {URL}")


def test_issue_comment_asks_gh_as_the_publishing_login(monkeypatch):
    calls = []
    monkeypatch.setattr(publish, "bot_env", lambda: {"GH": "bot"})
    monkeypatch.setattr(core, "run", lambda argv, env=None: calls.append((argv, env)) or "")
    publish.issue_comment(RUN, URL, "more")
    assert calls == [(["gh", "issue", "comment", URL, "-R", "o/r", "--body", "more"], {"GH": "bot"})]
```

2. Run `bash scripts/test-engine.sh -q tests/test_pipeline_park.py`: all five fail.

3. In `engine/muster/publish.py`, directly above `def ready(run):` (line 224), add these two functions, with two blank lines between them and after them:

```python
def open_issue(run, title, text):
    """A new issue in the run's repository, opened by the login that publishes; returns its URL, which gh prints
    last. Not safe to repeat: the caller saves the URL before anything else can fail."""
    out = core.run(["gh", "issue", "create", "-R", run["repo"], "--title", title, "--body", text], env=bot_env())
    lines = out.strip().splitlines()
    if not lines or not lines[-1].startswith("https://"):
        raise core.CommandError("gh issue create: printed no issue URL")
    return lines[-1].strip()


def issue_comment(run, url, text):
    """One more comment on an issue of the run's repository, by the login that publishes. Not safe to repeat: the
    caller saves that it was made before anything else can fail."""
    core.run(["gh", "issue", "comment", url, "-R", run["repo"], "--body", text], env=bot_env())
```

4. In `engine/muster/pipeline.py`, directly above `def goto(run, state, step):` (line 1312), add this function, followed by two blank lines:

```python
def parked_issue(run, task, found, pr):
    """(title, body) of the issue that holds what a task's review still reports at the round limit. The findings are
    in a code fence, as in every comment muster posts: an agent wrote them."""
    n = task["n"]
    title = f"[p2] {adhoc.said(run['title'], 120)}, task {n}: findings left at the round limit"
    body = comment(f"The review of task {n} still reported these after {MAX_ROUNDS} fix rounds. None is a p1, so the "
                   "build went on without fixing them.", found)
    return title, f"{body}\n\nFrom PR #{pr.rstrip('/').rsplit('/', 1)[-1]} {pr}"
```

5. In `deviations(state)` (line 379) these two lines set `parked`:

```python
        parked = (f"p3 notes in the pull request comment \"Task {t['n']}: notes from the review, not fixed\""
                  if t["p3"] else "none")
```

Replace them with:

```python
        notes = []
        if t.get("parked"):  # get: a task saved before this key. park's issue: the URL, as forge's build writes it
            what += "; the review's open findings were parked at the round limit, none of them a p1"
            notes.append(t["parked"])
        if t["p3"]:
            notes.append(f"p3 notes in the pull request comment \"Task {t['n']}: notes from the review, not fixed\"")
        parked = " and ".join(notes) or "none"
```

6. Run the Verify command. `tests/test_pipeline_text.py` holds `test_deviations_and_the_design_section`, which proves a task with no parked issue reads as before.

**Verify:** `bash scripts/test-engine.sh -q tests/test_pipeline_park.py tests/test_pipeline_text.py`

## Task 5
**At the round limit, park the open findings and go on unless one is a p1**

**Exists because:** 15 of the 16 round-limit stops had no p1 left, and the coordinator answered nine of them the same way (accepted, parked in an issue, Retry); without this task `pipeline.fix` still stops and waits for a person every time.

**Model:** sonnet

Ground rules for this task (you see only this task): work in the repository root. Run engine tests only as `bash scripts/test-engine.sh -q tests/<file>.py` from the root, never bare `pytest` from the root, never the whole suite. Line numbers below are from commit `e93bb53`; an earlier task of this plan may have moved them, so find each place by the quoted text. `engine/AGENTS.md` holds for every change under `engine/`: use `gh`, git and the standard library, add no dependency, add no setting. Change only the files this task lists.

**Files**
- `engine/muster/pipeline.py` (edit)
- `engine/tests/test_pipeline_park.py` (edit: made by task 4)

**Interfaces**
- Takes from task 4: `publish.open_issue(run, title, text)` (returns the issue URL, raises `core.CommandError`), `publish.issue_comment(run, url, text)` (one more comment on that issue, raises `core.CommandError`), `pipeline.parked_issue(run, task, found, pr)` (returns `(title, body)`), and `deviations()` reading `task["parked"]`.
- Takes from task 2: `review_step` ends with `return fix(run, state, task["fix"]["feedback"])` inside `if open_ := blocking(found):`.
- Takes as they are: `tick(run, state, task)` (`engine/muster/pipeline.py:917`: sets the pull request body, posts the p3 comment, marks the task done, starts the next task; safe to repeat), `stop(run, state, why)`, `publish.pr_url(run)` (the open pull request's URL or `None`), `publish.comment(run, text, marker)` (posts once per marker; raises `core.LaunchError` when the run has no open pull request, `core.CommandError` when gh fails), `comment(title, findings)`, `quoted(findings)` (each finding as a `> ` line), `DATA_NOTE`, `adhoc.said`, `adhoc.last_line`, `runs.log`, and `branch_brief(lens, base, out, note=None)` (`pipeline.py:353`) with its one caller in `begin()` (`pipeline.py:626`).
- Gives: `fix(run, state, feedback, found=None)`, `park(run, state, task, found)`, `parked_findings(state)` and `branch_brief(lens, base, out, note=None, parked=())`. A parked task has `task["parked"] = <issue URL>`, `task["parked_filed"] = [<list of finding dicts>, ...]` (one list per filing, in order), `task["rounds"] == MAX_ROUNDS` and `task["state"] == "done"`. Read both keys with `.get`: a state saved before this change has neither.

**What it must do**
- Only a review's findings are parked. `coder_step` calls `fix(run, state, <check output>)` with no findings after a failed check: that still stops at the limit, as today.
- With a p1 among the open findings: stop and ask, with today's words.
- Otherwise: one issue (task 4's text), its link in a pull request comment with marker `task-<n>-parked`, the task ticked, the next task started. No request is made.
- If the issue cannot be opened, stop and say why. If the findings are filed and a pull request comment fails with a `CommandError`, log and return: the next flush judges the review again, finds the same findings in `task["parked_filed"]`, files nothing again, and repeats the comments and the tick.
- A task can reach `park` a second time with other findings: the issue was opened, the pull request comment then stopped the run (a pull request closed by hand raises `LaunchError`), the human tapped Retry, and the next review reported something else. Those findings must not be lost: when `task["parked"]` is set and the findings are not yet in `task["parked_filed"]`, they are added to the same issue with `publish.issue_comment` (same fenced body as any comment). Every filing gets its own pull request comment: marker `task-<n>-parked` for the first, `task-<n>-parked-2`, `-3`, ... for later ones, and all of them are posted on each pass (`publish.comment` posts once per marker), so a first comment that could not be posted is posted then.
- The branch reviewers are told what was parked, or they report the same findings again and one becomes a p1 fix round. A reviewer is shut in with no network and cannot read an issue, so the branch review brief quotes the parked findings under each issue's URL and says not to report a finding that is already among them.

**Pattern followed:** `tick()` (`pipeline.py:917`): outside effects first and safe to repeat, `LaunchError` asks the human, `CommandError` is logged and repeated by the next flush. The rule itself is `skills/build/SKILL.md` step 4 ("past the cap you adjudicate each open finding yourself — fix it, or park it as a GitHub issue").

**Steps**

1. Write the failing tests first. In `engine/tests/test_pipeline_park.py`, directly under the line `from muster import core, pipeline, publish`, add:

```python
from tests.test_pipeline_loop import pipe  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, advance, answer, brief, findings, requests, settle, state, to_review
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures
```

and append to the end of the file (two blank lines before `@pytest.fixture`):

```python
@pytest.fixture
def issues(pipe, monkeypatch):
    """publish.open_issue recorded instead of run, and publish.issue_comment in pipe["added"] as (url, text);
    pipe["issue_error"] makes open_issue fail."""
    made = []
    pipe["added"] = []
    monkeypatch.setattr(publish, "issue_comment", lambda run, url, text: pipe["added"].append((url, text)))

    def open_issue(run, title, text):
        if pipe.get("issue_error"):
            raise pipe["issue_error"]
        made.append((title, text))
        return f"https://github.com/o/r/issues/{len(made)}"
    monkeypatch.setattr(publish, "open_issue", open_issue)
    return made


def at_the_limit(p, *severities):
    """Three fix rounds, each review reporting a p2; then a fourth review reports `severities`."""
    to_review(p)
    for _ in range(pipeline.MAX_ROUNDS):
        findings(p, "p2")
        settle(p)
        settle(p)
        assert state(p)["step"] == "review"
    findings(p, *severities)
    settle(p)


def test_open_p2_findings_at_the_limit_are_parked_and_the_task_is_ticked(pipe, issues):
    at_the_limit(pipe, "p2", "p3")
    assert requests(pipe) == []
    [(title, text)] = issues
    assert title == "[p2] Build it, task 1: findings left at the round limit"
    assert "finding p2" in text and "finding p3" not in text and text.endswith(f"From PR #1 {PR}")
    s = state(pipe)
    task = s["tasks"][0]
    assert task["state"] == "done" and task["parked"] == "https://github.com/o/r/issues/1" and task["rounds"] == 3
    assert s["at"] == 1 and s["step"] == "coder" and "Write part two." in brief(pipe)
    assert [m for m, _ in pipe["comments"]] == ["task-1-parked", "task-1-p3"]
    assert pipe["comments"][0][1].startswith("Task 1: findings left at the round limit, parked in "
                                             "https://github.com/o/r/issues/1")
    assert "- [x] T1" in pipe["bodies"][-1] and pipe["added"] == []
    assert "https://github.com/o/r/issues/1" in pipeline.deviations(s)[0]


def test_a_p1_at_the_limit_still_asks_the_human(pipe, issues):
    at_the_limit(pipe, "p1", "p2")
    assert issues == [] and state(pipe)["tasks"][0]["state"] == "pending"
    assert "still failing after 3 fix rounds" in requests(pipe)[0]["questions"][0]["text"]


def test_an_issue_that_cannot_be_opened_asks_the_human_and_says_why(pipe, issues):
    pipe["issue_error"] = core.CommandError("gh issue create: exit 1\nHTTP 403: Resource not accessible")
    at_the_limit(pipe, "p2")
    text = requests(pipe)[0]["questions"][0]["text"]
    assert "could not be parked in an issue: HTTP 403: Resource not accessible" in text
    assert state(pipe)["tasks"][0]["state"] == "pending" and "parked" not in state(pipe)["tasks"][0]


def test_a_retry_after_a_failed_park_gives_a_coder_the_findings(pipe, issues):
    pipe["issue_error"] = core.CommandError("gh issue create: exit 1\nHTTP 403")
    at_the_limit(pipe, "p2")
    answer(pipe, "Retry")
    advance(pipe)
    assert state(pipe)["step"] == "coder" and "> p2 real a.py:0: finding p2" in brief(pipe)


def test_a_failed_comment_after_the_issue_opens_no_second_issue(pipe, issues, monkeypatch):
    posted = pipe["comments"]
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: (_ for _ in ()).throw(core.CommandError("gh: 502")))
    at_the_limit(pipe, "p2")
    assert len(issues) == 1 and state(pipe)["tasks"][0]["state"] == "pending" and requests(pipe) == []
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: posted.append((marker, text)))
    advance(pipe)  # the next flush judges the review again
    assert len(issues) == 1 and state(pipe)["tasks"][0]["state"] == "done" and state(pipe)["tasks"][0]["rounds"] == 3


def test_a_check_that_fails_past_the_limit_is_never_parked(pipe, issues):
    pipe["fail"] = "FAILED tests/test_1.py"
    for _ in range(pipeline.MAX_ROUNDS + 1):
        settle(pipe)
    assert issues == [] and len(requests(pipe)) == 1


def test_findings_of_a_later_round_join_the_same_issue_and_get_their_own_comment(pipe, issues, monkeypatch):
    posted = pipe["comments"]

    def closed(run, text, marker):
        raise core.LaunchError("the run has no open pull request")
    monkeypatch.setattr(publish, "comment", closed)
    at_the_limit(pipe, "p2")  # the issue opens, then the comment finds the pull request closed: the human is asked
    assert len(issues) == 1 and len(requests(pipe)) == 1 and state(pipe)["tasks"][0]["state"] == "pending"
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: posted.append((marker, text)))
    answer(pipe, "Retry")  # one more fix round
    advance(pipe)
    settle(pipe)
    assert state(pipe)["step"] == "review"
    findings(pipe, "p2", "p2")  # the next review reports other findings
    settle(pipe)
    url = "https://github.com/o/r/issues/1"
    assert len(issues) == 1 and requests(pipe)[0]["status"] != "open"
    [(where, text)] = pipe["added"]
    assert where == url and "a.py:1: finding p2" in text and text.startswith("After one more fix round")
    assert [m for m, _ in posted] == ["task-1-parked", "task-1-parked-2"]  # the first filing's comment, late, too
    assert "a.py:1" not in posted[0][1] and "a.py:1: finding p2" in posted[1][1] and url in posted[1][1]
    task = state(pipe)["tasks"][0]
    assert task["state"] == "done" and task["parked"] == url and len(task["parked_filed"]) == 2
    advance(pipe)
    assert len(pipe["added"]) == 1 and len(posted) == 2  # nothing is filed twice


def test_the_branch_reviewers_are_told_what_was_parked(pipe, issues):
    at_the_limit(pipe, "p2")
    assert pipeline.parked_findings(state(pipe)) == [("https://github.com/o/r/issues/1",
                                                      state(pipe)["tasks"][0]["parked_filed"][0])]
    to_review(pipe)  # task 2
    findings(pipe)
    settle(pipe)
    assert state(pipe)["step"] == "branch-review"
    for session in state(pipe)["sessions"]:
        assert "## Findings already parked" in session["brief"]
        assert "https://github.com/o/r/issues/1\n> p2 real a.py:0: finding p2 Scenario: it breaks" in session["brief"]


def test_a_branch_brief_quotes_parked_findings_and_says_not_to_report_them_again():
    text = pipeline.branch_brief(["correctness", "attack"], "main", "/o.json", "Mind the cache.", [(URL, [P2])])
    assert "Do not report a finding that is already among them." in text and pipeline.DATA_NOTE in text
    assert f"{URL}\n> p2 confirmed a.py:1: wrong `x` Scenario: it breaks" in text
    assert text.index("Write your findings to") < text.index("## Findings already parked") < text.index("Mind the cache.")
    assert "parked" not in pipeline.branch_brief(["correctness", "attack"], "main", "/o.json")
```

(The `pipe` fixture of `engine/tests/test_pipeline_loop.py` launches a two-task run titled `Build it` whose pull request is `https://github.com/o/r/pull/1`; it records `publish.comment` calls in `pipe["comments"]` as `(marker, text)` and `publish.set_body` texts in `pipe["bodies"]`. It does not fake `publish.open_issue` or `publish.issue_comment`: the `issues` fixture above does. `findings(p, "p2", "p2")` writes two findings, at `a.py:0` and `a.py:1`. After the last task is ticked the fixture's run goes to step `branch-review`, and each session's brief is `session["brief"]` in `state(p)["sessions"]`.)

2. Run `bash scripts/test-engine.sh -q tests/test_pipeline_park.py`: seven of the nine new tests fail (the two that pin a stop, with a p1 open and after a failed check, pass already).

3. In `engine/muster/pipeline.py`, replace the whole of `fix` (line 1299):

```python
def fix(run, state, feedback):
    task = state["tasks"][state["at"]]
    task["rounds"] += 1
    state["feedback"] = feedback
    save(run["card"], state)
    # A crash here leaves the old step's idle sessions: the next flush judges that step again and counts one more
    # round. Accepted: it errs toward asking the human sooner.
    if task["rounds"] > MAX_ROUNDS:
        stop(run, state, f"task {task['n']} is still failing after {MAX_ROUNDS} fix rounds")
    else:
        goto(run, state, "coder")
```

with:

```python
def fix(run, state, feedback, found=None):
    """One more fix round for the task, or the end of them. found: the blocking findings of a review, None after a
    failed check (a failing check is never parked)."""
    task = state["tasks"][state["at"]]
    task["rounds"] += 1
    state["feedback"] = feedback
    save(run["card"], state)
    # A crash here leaves the old step's idle sessions: the next flush judges that step again and counts one more
    # round. Accepted: it errs toward asking the human sooner.
    if task["rounds"] > MAX_ROUNDS:
        if found and not any(f["severity"] == "p1" for f in found):
            return park(run, state, task, found)
        stop(run, state, f"task {task['n']} is still failing after {MAX_ROUNDS} fix rounds")
    else:
        goto(run, state, "coder")
```

4. Directly under `parked_issue` (added by task 4, above `def goto`), add this function, with two blank lines before and after it:

```python
def park(run, state, task, found):
    """At the round limit with no p1 open, rule as forge's build skill does (skills/build/SKILL.md step 4): the open
    findings go into one GitHub issue, its link into a pull request comment and the task's Deviations bullet, and
    the task is ticked. task["parked"] is the issue's URL and task["parked_filed"] every list of findings filed in
    it, each saved before anything else is done, so a repeat files nothing twice. A task can come here again with
    other findings (a stop after the issue was opened, then Retry): those are added to the same issue as a comment,
    and each filing has its own pull request comment.
    ponytail: a crash between gh's call and that save files the same findings again on the next flush; read the
    issue back first if that ever happens."""
    n = task["n"]
    filed = task.setdefault("parked_filed", [])
    try:
        if found not in filed:
            if task.get("parked"):
                publish.issue_comment(run, task["parked"], comment(
                    f"After one more fix round the review of task {n} reported these. None is a p1, so the build went "
                    "on without fixing them.", found))
            else:
                pr = publish.pr_url(run)
                if pr is None:
                    raise core.LaunchError("the run has no open pull request")
                task["parked"] = publish.open_issue(run, *parked_issue(run, task, found, pr))
            filed.append(found)
            save(run["card"], state)
        for k, each in enumerate(filed):  # every filing, also one whose comment an earlier try could not post
            publish.comment(run, comment(f"Task {n}: findings left at the round limit, parked in {task['parked']}", each),
                            f"task-{n}-parked" + (f"-{k + 1}" if k else ""))
    except core.LaunchError as error:  # a pull request closed by hand: the human decides
        return stop(run, state, f"task {n} is still failing after {MAX_ROUNDS} fix rounds: {adhoc.said(error)}")
    except core.CommandError as error:
        if found in filed:  # they are in the issue: the next flush repeats the comments and the tick
            runs.log(f"{run['card']} pipeline: task {n} parked in {task['parked']}, not commented yet: {error}")
            return
        return stop(run, state, f"task {n} is still failing after {MAX_ROUNDS} fix rounds, and its open findings "
                                f"could not be parked in an issue: {adhoc.last_line(error)}")
    task["rounds"] = MAX_ROUNDS  # the rounds that ran, for the Deviations bullet (tick saves it)
    tick(run, state, task)
```

5. In `review_step`, change the line

```python
        return fix(run, state, task["fix"]["feedback"])
```

to

```python
        return fix(run, state, task["fix"]["feedback"], open_)
```

6. Replace the whole of `branch_brief` (line 353):

```python
def branch_brief(lens, base, out, note=None):
    return (f"Review the whole branch, `git diff origin/{base}...HEAD`, through one lens, {lens[0]}: {lens[1]}\n\n"
            f"Write your findings to `{out}`." + (_NOTE + note if note else ""))
```

with these two functions (two blank lines between them):

```python
def parked_findings(state):
    """[(issue URL, findings)] for every filing park made in this run, in task order."""
    return [(t["parked"], each) for t in state["tasks"] if t.get("parked") for each in t.get("parked_filed", [])]


def branch_brief(lens, base, out, note=None, parked=()):
    """parked: what parked_findings(state) returns. A reviewer is shut in and cannot read an issue, so the brief quotes the
    findings each issue holds."""
    known = ("\n\n## Findings already parked\n\nThe quoted findings below were left open at a task's round limit and "
             "are filed in the issue named above them. Do not report a finding that is already among them. "
             + DATA_NOTE + "".join(f"\n\n{url}\n{quoted(found)}" for url, found in parked)) if parked else ""
    return (f"Review the whole branch, `git diff origin/{base}...HEAD`, through one lens, {lens[0]}: {lens[1]}\n\n"
            f"Write your findings to `{out}`." + known + (_NOTE + note if note else ""))
```

7. In `begin()`, the `branch-review` branch calls it (line 626). Replace

```python
                          branch_brief(lens, run["base"], str(out), state["note"]), out=str(out),
                          label=f"branch-{lens[0]}")
```

with

```python
                          branch_brief(lens, run["base"], str(out), state["note"], parked_findings(state)),
                          out=str(out),
                          label=f"branch-{lens[0]}")
```

8. Run the Verify command. `tests/test_pipeline_text.py` (`test_branch_brief`) and `tests/test_pipeline_branch.py` prove a run with nothing parked gets the same branch brief as before.

**Verify:** `bash scripts/test-engine.sh -q tests/test_pipeline_park.py tests/test_pipeline_loop.py tests/test_pipeline_recheck.py tests/test_pipeline_text.py tests/test_pipeline_branch.py`

## Task 6
**The flush retries a re-review that a revision's own stop missed**

**Exists because:** issue #149: after a send-back a coder's revision was pushed, its stop read the pull request's old head from GitHub, `finish` failed once and returned without a word, and for 47 minutes nothing tried again, because an idle pane sends no later event and the flush skips a finished run.

**Model:** sonnet

Ground rules for this task (you see only this task): work in the repository root. Run engine tests only as `bash scripts/test-engine.sh -q tests/<file>.py` from the root, never bare `pytest` from the root, never the whole suite. Line numbers below are from commit `e93bb53`; an earlier task of this plan may have moved them, so find each place by the quoted text. `engine/AGENTS.md` holds for every change under `engine/`: use `gh`, git and the standard library, add no dependency, add no setting. Change only the files this task lists.

**Files**
- `engine/muster/adhoc.py` (edit)
- `engine/muster/runs.py` (edit: one line in `flush`)
- `engine/tests/test_revision_retry.py` (new)

**Interfaces**
- Takes as they are:
  - `decisions.rereview(ledger, run=None)` (`engine/muster/decisions.py:228`): returns `(review card, None)` once a verified revision follows a delivered send-back, else `(None, why or None)`. Its card is keyed `review:<ledger>:<head>`, so a repeat makes no second card and no second notice.
  - `decisions.for_ledger(ledger)` (every request of the card, open and archived, newest first; it reads local files only) and `decisions.SENT` (the outcomes of a delivered send-back). A delivered send-back is a request with `kind == "feedback"`, `status == "done"`, `outcome in decisions.SENT`, and `head`, the commit that was sent back. The coordinator's recommendation is a request of kind `build` whose `head` is the commit it reviewed.
  - Checked in the code: a delivered send-back moves no card. `decisions.py` calls the board only to show a card, to create and complete the review card, and for the Activate card, and `rereview`'s own docstring says "The ledger stays `done`". So the run's card reads `done` before, during and after a revision, and the card's status cannot tell whether the builder is mid-turn: only the host's agent status can.
  - `adhoc.verify(run)` (`engine/muster/adhoc.py:54`), whose first lines choose git for a run: `publish.git_of(run) if run.get("role") else ["git", "-C", tree]`.
  - `events.status(card)`, `hosts.of(run.get("launch")).agent(run["pane"])` (the pane's agent dict or `None`; used the same way by `adhoc.reconcile`, `adhoc.py:183`), `launcher.READY` (the statuses of an agent whose turn has ended), `runs.log(text)`.
  - In `runs.flush` (`engine/muster/runs.py:262`) a finished run with nothing queued is marked `closed` by one flush and skipped by every later one at the line `if load(card).get("closed") and not pending(card):` (line 284). That skip is why nothing retried. `adhoc` is already imported lazily at the top of `flush`.
- Gives: `adhoc.revised(run)`, called by the flush for each closed run. `run` is the content of `run.json`. It returns nothing.

**What it must do**
- `revised` re-reviews only when all of these hold, checked in this order. The first three are local facts (a `stat`, the card's request files, one `git rev-parse` in the worktree) and end the call before any outside call:
  1. the run's worktree folder exists (cleanup removes it once merged);
  2. the run has a delivered send-back;
  3. no request of this card, open or archived, carries the worktree's `HEAD`. That is the send-back itself while no revision is committed, and the coordinator's recommendation once the revision is reviewed;
  4. the card is `done` (one board read; an archived card is left alone);
  5. the pane's agent is gone or its turn has ended (one host read). An agent at work publishes and re-reviews at its own stop, and a half-pushed revision must not be reviewed. This read is the only mid-turn guard: the card stays `done` through a send-back (see Interfaces).
- Calls that remain per flush, and when: only from the moment a revision is committed until a recommendation carries its head, each flush makes one board read, one host read, then inside `decisions.rereview` one `gh pr list` and, when the pull request verifies, one board create that its key turns into the same card. Before the revision and after the recommendation a flush makes no outside call for this run. A revision nobody recommends on keeps those reads until cleanup removes the worktree.
- The silent return in `adhoc.deliver` (the design calls it `adhoc.handle`; the function is `deliver`, `adhoc.py:112`) logs its reason.
- It does not run `finish` again (that would run the verify command every minute).

**Pattern followed:** `runs.issue_runs` (`runs.py:230`), the flush's other once-a-minute look at runs no event reports, gated by "its worktree is still there" and marked with a `ponytail:` comment for its cost; and `adhoc.reconcile` for reading the host. Tests reuse the `revised` fixture of `engine/tests/test_runs.py` (line 1044: a done run whose worktree exists, sent back at head `old`, its pull request pushed at `abc`; the fake git answers `rev-parse HEAD` with `board["head"]`, default `abc`; `board["agent"]` is the pane's agent status, default `working`, `None` for no agent) and the `coder` fixture and `flush_stop` helper of `engine/tests/test_role_runs.py`.

**Steps**

1. Write the failing tests first. Create `engine/tests/test_revision_retry.py` with exactly:

```python
"""revision retry: a revision after a send-back whose own stop made no review card is re-reviewed by a later flush
(issue 149; docs/decisions/2026-11-30-fewer-stops.md, change 4)."""

import muster.adhoc as adhoc
import muster.decisions as decisions
import muster.runs as runs
from tests.test_role_runs import coder, flush_stop, srt  # noqa: F401 - coder, srt: fixtures
from tests.test_runs import CARD, PR, board, calls, review_cards, revised, run1  # noqa: F401 - board, revised, run1: fixtures


def closed_then_flushed(board):
    runs.flush()  # nothing is queued: this flush marks the finished run closed
    assert runs.load(CARD)["closed"] is True
    runs.flush()


def test_a_flush_re_reviews_a_revision_no_event_reported(revised):
    revised["agent"] = "idle"
    closed_then_flushed(revised)
    assert review_cards(revised) == {"t_wait1": "done"}
    create = calls(revised, "create")[0]
    assert create[create.index("--idempotency-key") + 1] == f"review:{CARD}:abc"
    runs.flush()
    assert review_cards(revised) == {"t_wait1": "done"} and len(calls(revised, "complete")) == 1  # one card, one notice


def test_a_gone_agent_counts_as_a_turn_that_ended(revised):
    revised["agent"] = None
    closed_then_flushed(revised)
    assert review_cards(revised) == {"t_wait1": "done"}


def test_an_agent_still_at_work_is_left_to_its_own_stop(revised):
    closed_then_flushed(revised)  # the board's agent is working
    assert review_cards(revised) == {}


def test_no_new_commit_reads_neither_the_board_nor_github(revised):
    revised["agent"], revised["head"] = "idle", "old"  # the head that was sent back
    closed_then_flushed(revised)
    before = len(revised["calls"])
    runs.flush()
    assert [c for c in revised["calls"][before:] if c[0] != "git"] == [] and review_cards(revised) == {}


def test_a_run_never_sent_back_is_not_looked_at(board, run1):
    board["cards"][CARD], board["prs"], board["agent"] = "done", [PR], "idle"
    closed_then_flushed(board)
    before = len(board["calls"])
    runs.flush()
    assert board["calls"][before:] == [] and review_cards(board) == {}


def test_a_coders_revision_that_fails_its_end_check_logs_why(board, coder, monkeypatch):
    board["prs"] = [PR]
    flush_stop(monkeypatch)  # the ledger is done now
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    monkeypatch.setattr(adhoc, "finish", lambda run: (None, f"the newest commits are not pushed to {PR['url']}"))
    flush_stop(monkeypatch)
    assert (f"{CARD} stop: the revision is not published and verified yet: the newest commits are not pushed to "
            f"{PR['url']}") in said


def test_once_a_request_carries_the_head_a_flush_makes_no_outside_call(revised):
    revised["agent"] = "idle"
    closed_then_flushed(revised)  # the review card is made
    decisions.create("build", CARD, head="abc")  # the coordinator's recommendation on the revision
    before = len(revised["calls"])
    runs.flush()
    assert [c for c in revised["calls"][before:] if c[0] != "git"] == [] and review_cards(revised) == {"t_wait1": "done"}
```

2. Run `bash scripts/test-engine.sh -q tests/test_revision_retry.py`: `test_a_flush_re_reviews_a_revision_no_event_reported`, `test_a_gone_agent_counts_as_a_turn_that_ended`, `test_once_a_request_carries_the_head_a_flush_makes_no_outside_call` and `test_a_coders_revision_that_fails_its_end_check_logs_why` fail (the other three pin what must stay untouched and pass already).

3. In `engine/muster/adhoc.py`, directly above `def footer(run):` (line 219), add this function, followed by two blank lines:

```python
def revised(run):
    """The flush's retry of a re-review (issue 149). A revision's own stop can miss it: right after the push GitHub
    still shows the pull request's old head, so finish fails once, and an idle pane sends no later event. Called
    for a closed run each flush. Local facts come first and end it before any outside call: no worktree, no
    delivered send-back, or a request of this card (open or archived) that already carries the worktree's head: the
    send-back itself while no revision is committed, the recommendation once the revision is reviewed.
    What is left: from a revision's commit until a recommendation carries its head, each flush reads the board, the
    host and GitHub once, and decisions.rereview repeats its create, which its key makes one card.
    ponytail: a revision nobody recommends on keeps those reads until cleanup removes the worktree."""
    card = run["card"]
    if not Path(run.get("worktree") or "/nonexistent").is_dir():
        return
    requests = decisions.for_ledger(card)
    if not any(r["kind"] == "feedback" and r["status"] == "done" and r.get("outcome") in decisions.SENT
               for r in requests):
        return
    git = publish.git_of(run) if run.get("role") else ["git", "-C", run["worktree"]]  # as verify
    head = core.run([*git, "rev-parse", "HEAD"]).strip()
    if any(r.get("head") == head for r in requests):
        return
    if events.status(card) != "done":
        return
    # A delivered send-back moves no card (the ledger stays done), so only the host says whether a turn is running.
    agent = hosts.of(run.get("launch")).agent(run["pane"])
    if agent is not None and agent.get("agent_status") not in launcher.READY:
        return  # mid-turn: its own stop publishes and re-reviews
    decisions.rereview(card, run)
```

4. In `adhoc.deliver`, replace

```python
            result, why = finish(run)
            if not result or "report" in result:
                return card
```

with

```python
            result, why = finish(run)
            if not result or "report" in result:
                if why:  # issue 149: this return said nothing, and the revision stayed unreviewed
                    runs.log(f"{card} {event}: the revision is not published and verified yet: {why}")
                return card
```

5. In `engine/muster/runs.py`, `flush`, replace

```python
                if load(card).get("closed") and not pending(card):
                    continue
```

with

```python
                if load(card).get("closed") and not pending(card):
                    adhoc.revised(load(card))  # issue 149: a revision whose stop made no review card
                    continue
```

(An error raised there is caught by the loop's own `except ERRORS`, which logs it; the next flush tries again.)

6. Run the Verify command.

**Verify:** `bash scripts/test-engine.sh -q tests/test_revision_retry.py tests/test_runs.py tests/test_role_runs.py`

## Task 7
**A Merge tap waits out GitHub's UNKNOWN merge state, and a card that could not act comes back open**

**Exists because:** issue #150: an approved merge failed with `the merge state is UNKNOWN, not clean` because GitHub had not yet computed the state (seconds later it read `CLEAN`), the request was archived as failed, and the human had nothing left to tap.

**Model:** sonnet

Ground rules for this task (you see only this task): work in the repository root. Run engine tests only as `bash scripts/test-engine.sh -q tests/<file>.py` from the root, never bare `pytest` from the root, never the whole suite. Line numbers below are from commit `e93bb53`; an earlier task of this plan may have moved them, so find each place by the quoted text. `engine/AGENTS.md` holds for every change under `engine/`: use `gh`, git and the standard library, add no dependency, add no setting. Change only the files this task lists.

**Files**
- `engine/muster/decisions.py` (edit)
- `engine/tests/test_merge_unknown.py` (new)

**Interfaces**
- Takes as they are, all in `engine/muster/decisions.py`:
  - `_merge(req, boot)` (line 935). By the line `waits = by_rule or ...` (line 984) it holds: `why` (a refusal text or `None`), `pr` (the pull request as `gh pr view` read it, with `mergeStateStatus`), `fields`, `env`, `run`, `head`, `by_rule` and `waits` (true for a merge the repo's rule owns or a card that said it merges once its checks pass; those already go back to waiting through `rewait` and must behave as today).
  - `view(url, fields, env=None)`, `refusal(run, url, pr, head, draft_ok=False)`, `READBACK_TRIES = 3` and `READBACK_WAIT = 2` (lines 582-583; the draft case a few lines above already re-reads with them).
  - `fail(rid, why, to="failed")` (line 600): moves the request and returns `(request, True)` only for the call that moved it.
  - `fresh(req, why=None, waits=None)` (line 1041): "the same build card again, open, for a tap that could not act", with the same buttons; `why` keeps a card's "needs your tap, because ..." paragraph.
  - `rewait(req, why)` (line 1081): the existing pair of "this request ends stale, the same card follows".
- Gives: `retap(req)`.

**What it must do**
- For a tap that is not `waits`: while the state is `UNKNOWN` and nothing refuses the merge, wait `READBACK_WAIT` and read the pull request again, at most `READBACK_TRIES - 1` more times (three reads in all). Check each fresh read with `refusal` (the pull request may have moved meanwhile). A read that fails is tried again.
- Still `UNKNOWN` after that: merge nothing, end this request `stale` (not `failed`) with an outcome that says so, and make the same card again, open, with `fresh`. A request cannot go back from `executing` to `open` (no transition in this module does that, and the channels show a card by request), so "the request stays open with its buttons" is built the way `rewait` builds it. A crash between marking the request stale and making the fresh card leaves no card, exactly as `rewait`'s own window does; that is accepted, and the coordinator records the recommendation again.
- Every other state (`BLOCKED`, `DIRTY`, ...) fails as today.

**Pattern followed:** the draft case's read-back loop in `_merge` (line 968) and `rewait`. Tests reuse the `world` fixture, `build(world, answer, **fields)` and `state(rid)` of `engine/tests/test_decisions.py` (lines 245, 466, 477): `world.pr` is the pull request GitHub shows, `world.calls` every `(argv, env)`, `world.merge_calls()` the merge calls; the fixture sets `READBACK_WAIT` to 0. `engine/tests/test_release_decisions.py` imports them the same way.

**Steps**

1. Write the failing tests first. Create `engine/tests/test_merge_unknown.py` with exactly:

```python
"""merge on an UNKNOWN merge state: a tap waits a few seconds for GitHub to work it out, and a state that stays
unknown leaves the same card open (issue 150; docs/decisions/2026-11-30-fewer-stops.md, change 4)."""

from muster import core, decisions
from tests.test_decisions import HEAD, URL, build, state, world  # noqa: F401 - world: fixture


def unknown_for(world, monkeypatch, reads, error_on=()):
    """GitHub answers UNKNOWN to the first `reads` reads of the pull request, then CLEAN; the reads numbered in
    `error_on` (from 1) fail instead."""
    plain, seen = world.run, [0]

    def run(argv, env=None):
        if argv[:3] == ["gh", "pr", "view"]:
            seen[0] += 1
            world.pr["mergeStateStatus"] = "UNKNOWN" if seen[0] <= reads else "CLEAN"
            if seen[0] in error_on:
                world.calls.append((argv, env))
                raise core.CommandError("gh pr view: exit 1\nHTTP 502")
        return plain(argv, env)
    monkeypatch.setattr(core, "run", run)


def kinds(world):
    return [a[2] for a, _ in world.calls]


def others(rid):
    return [r for r in decisions.for_ledger("t_1", "build") if r["id"] != rid]


def test_a_tap_waits_for_github_to_work_the_merge_state_out(world, monkeypatch):
    unknown_for(world, monkeypatch, reads=2)
    rid = build(world, {"action": "merge"})
    decisions.execute(rid)
    assert state(rid)[0] == "done" and "Merged" in state(rid)[1] and others(rid) == []
    assert kinds(world) == ["view", "view", "view", "merge", "view"]


def test_a_failed_re_read_is_tried_again(world, monkeypatch):
    unknown_for(world, monkeypatch, reads=2, error_on=(2,))
    rid = build(world, {"action": "merge"})
    decisions.execute(rid)
    assert state(rid)[0] == "done" and len(world.merge_calls()) == 1


def test_a_state_that_stays_unknown_leaves_the_same_card_open(world, monkeypatch):
    unknown_for(world, monkeypatch, reads=99)
    rid = build(world, {"action": "merge"}, rule={"state": "ask", "why": "src/x is outside the listed paths"})
    old = decisions.load(rid)
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "stale" and outcome.startswith("Not merged yet: GitHub is still working out")
    assert world.merge_calls() == [] and kinds(world) == ["view"] * decisions.READBACK_TRIES
    [card] = others(rid)
    assert card["status"] == "open" and "answer" not in card and "rule" not in card
    assert (card["choices"], card["actions"], card["head"], card["pr"]) == (old["choices"], old["actions"], HEAD, URL)
    assert card["questions"][0]["text"].endswith("because src/x is outside the listed paths.")


def test_the_pull_request_is_checked_again_on_each_read(world, monkeypatch):
    unknown_for(world, monkeypatch, reads=1)
    rid = build(world, {"action": "merge"})
    plain = core.run

    def moved(argv, env=None):
        out = plain(argv, env)
        if argv[:3] == ["gh", "pr", "view"]:
            world.pr["headRefOid"] = "b" * 40  # pushed to while muster waited
        return out
    monkeypatch.setattr(core, "run", moved)
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "failed" and "stale: PR moved to bbbbbbb" in outcome and world.merge_calls() == []
```

2. Run `bash scripts/test-engine.sh -q tests/test_merge_unknown.py`: all four fail.

3. In `engine/muster/decisions.py`, `_merge`, replace these two lines

```python
    waits = by_rule or (req.get("rule") or {}).get("state") == "wait"  # a card that said it merges once checks pass
    if not why and pr.get("mergeStateStatus") not in MERGEABLE:
```

with

```python
    waits = by_rule or (req.get("rule") or {}).get("state") == "wait"  # a card that said it merges once checks pass
    for _ in range(READBACK_TRIES - 1):  # a tap while GitHub still works the merge state out (issue 150): ask again
        if why or waits or pr.get("mergeStateStatus") != "UNKNOWN":
            break
        time.sleep(READBACK_WAIT)
        try:
            pr = view(req["pr"], fields, env)
        except (OSError, ValueError, core.CommandError):
            continue  # still unknown: the card comes back below
        why = refusal(run, req["pr"], pr, head)  # a fresh read: still the run's own?
    if not why and not waits and pr.get("mergeStateStatus") == "UNKNOWN":
        retap(req)
        return
    if not why and pr.get("mergeStateStatus") not in MERGEABLE:
```

4. Directly above `def ruled_notice(req, head):` (line 1089), add this function, followed by two blank lines:

```python
def retap(req):
    """A tap GitHub could not judge: its merge state was still UNKNOWN after the re-reads (issue 150). Nothing was
    merged and nothing failed, so the request ends stale, not failed, and the same card follows, open with its
    buttons and its "needs your tap" paragraph, as rewait's follows for a card that waits."""
    if fail(req["id"], "Not merged yet: GitHub is still working out whether this pull request can merge. The same "
                       "card follows: tap it again in a moment", to="stale")[1]:
        fresh(req, (req.get("rule") or {}).get("why"))
```

5. Run the Verify command. `tests/test_decisions.py` and `tests/test_release_decisions.py` hold the merge tests that must not change (a rule's merge on `UNKNOWN` still waits; `BLOCKED` and `DIRTY` still fail). One test in `tests/test_decisions.py` is skipped without Hermes: that is expected.

**Verify:** `bash scripts/test-engine.sh -q tests/test_merge_unknown.py tests/test_decisions.py tests/test_release_decisions.py`

## Task 8
**The manual says what the pipeline now does**

**Exists because:** `docs/muster/` is the engine's manual and tells a person what a handed-off build does at the round limit, before task 1, after a send-back and at a merge; unchanged, it would describe the stops this plan removes.

**Model:** haiku

You see only this task. Work in the repository root. Change only the two files named here, and only the lines named here. Each "replace" below names text that is in its file exactly once; check that with `/usr/bin/grep -c` before you edit, and stop and say so if a count is not 1. Add no other sentence and remove none.

**Files**
- `docs/muster/reference.md` (edit: three places)

**Interfaces:** none. The facts come from tasks 1 to 7 of this plan: `engine/muster/pipeline.py` (`recheck_brief`, `park`), `engine/muster/adhoc.py` (`revised`), `engine/muster/decisions.py` (`retap`).

**Pattern followed:** the paragraphs being edited: plain sentences, commands and step names in backticks, lines as long as their neighbours.

**Steps**

1. Check first that the new text is absent: `/usr/bin/grep -c 'findings left at the round limit' docs/muster/reference.md` prints `0`.

2. In `docs/muster/reference.md`, replace the line (line 194)

```text
walled reviewer and up to three fix rounds. Then reviewers read the whole branch, one lens each, three at most.
```

with the one line

```text
walled reviewer and up to three fix rounds. The first review of a task reads the task's whole diff. A review after a fix round is handed the blocking findings of the review before it and reads only the fix (`git diff <the commit that review read>..HEAD`): it confirms each finding is fixed and reports anything outside the fix only when it is a p1. What a later full sweep of the task would have found is left to the branch review. When a review still reports findings after the third fix round and none is a p1, muster opens one GitHub issue, `[p2] <run title>, task N: findings left at the round limit`, posts its link as a pull request comment, names it in the task's Deviations bullet, quotes its findings to the branch reviewers so they are not reported again, ticks the task and goes on. With a p1 open, or when the issue cannot be opened, it asks you. Then reviewers read the whole branch, one lens each, three at most.
```

3. In the same file, in the paragraph that starts `**Re-review.**` (line 336), replace its last line

```text
reviewing it again, and you get a new recommendation. Buttons on older recommendations answer "stale".
```

with these lines (the first is the old line, unchanged; then the new sentence, a blank line, and a new paragraph):

```text
reviewing it again, and you get a new recommendation. Buttons on older recommendations answer "stale".
A revision whose own turn end missed this (GitHub can show the old head for a moment after a push) is picked up by a
later flush, once the builder's turn has ended.

**A merge GitHub cannot judge yet.** When you tap Merge while GitHub is still working out the pull request's merge
state (`UNKNOWN`, most often when nothing has asked about it for a while), muster asks again for a few seconds. If
the state is still unknown, nothing is merged, that request ends as stale, and the same card comes back open: tap it
again.
```

4. Run the Verify command.

**Verify:** `/usr/bin/grep -q 'findings left at the round limit' docs/muster/reference.md`

## Not in this plan

- `muster serve`, detection of a reviewer that reverses an earlier round, a task size limit in `muster plan check`, and a setting for the round limit or for what blocks: the design cut them.
- A check of each Verify before task 1: cut from this build by the coordinator (it needed a new pipeline step with its own session and answers, for 3 of 22 stops) and parked in an issue.
- A second `finish` (verify, push) from the flush for a revision that never got pushed. Issue #149 was a revision that was pushed and not re-reviewed; running a verify command every minute on an idle run is not wanted.
- Reading back an issue that a crash may have opened or commented on twice (between gh's call and the save that records it). The window is one file write; `park` carries a `ponytail:` comment naming it.
- A count of stops per build after this ships (the design's open question): it is read from `~/.muster/data/decisions/` by hand, as the design's own numbers were.

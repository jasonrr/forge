# Plan: status shows the plan's fix round, and plan notes are kept

**Goal:** A person who looks at a run sees which fix round its plan is in, for example `plan fix round 2 of 3`. The small notes (p3) of a plan review reach the pull request after a recheck and after a Skip.

**Design:** `docs/decisions/2026-12-11-status-shows-the-plan-round.md`

**Branch:** `fix/status-shows-the-plan-round`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_status_plan_round.py tests/test_plan_notes.py`

**The design's script:** it is the `~~~~sh` block in the design. It must pass after task 2. To run it from the repository root:

```sh
awk '/^~~~~sh$/{p=1;next} /^~~~~$/{p=0} p' docs/decisions/2026-12-11-status-shows-the-plan-round.md > "$TMPDIR/repro.sh"; bash "$TMPDIR/repro.sh"
```

**Does this need to exist?** Yes. The engine saves both facts, but no person sees them. The design's script shows both faults.

**Own code or a package:** own code, about 45 lines in two files that exist. It uses only `json` from Python and records the engine already writes. The choices for the notes were:

| Choice | Fit | Cost to keep |
|---|---|---|
| Read `findings.jsonl` (chosen) | Covers the recheck, the Skip and runs that are in progress now. The design says no new record or state is needed. | Two small functions, `plan_lenses` and `plan_notes`. |
| Save the p3 notes in the run's state, as `review_step` does with `task["p3"]` | Covers the recheck and the Skip, but not notes found before the update. | A new state key, which the design rules out. |
| A package that reads JSON lines | Reads lines only. It does not know where the last full review starts. | A new dependency and lockfile change, to replace one `json.loads`. |

There was no network for this plan, so no package was compared online.

**Followed:**

- `docs/learnings.md`, section "muster: plan-review-recheck": after a fix round, one recheck reviewer reads the plan. Decide from what a step has, not from a flag saved beside it. So `plan_notes` looks at the sessions to learn if the last review was a recheck.
- `docs/decisions/2026-11-30-fewer-stops.md`: `findings.jsonl` holds the findings of every round.
- `docs/decisions/2026-12-08-why-carries-the-check-result.md`: a fact that a person needs goes in the engine's words, so each Home shows it with no change of its own.
- `engine/AGENTS.md`: tests must pass with and without Hermes.

**The full root cause:** the design's copy is cut at "Bug 2". This plan used the uncut `root-cause.md` and `trial.patch` of the run. Every caution in them that the code needs is written in the tasks below.

**For the pull request:** it fixes #431. It fixes only one item of #195. Do not write "Closes #195" unless a person checked the other items of that issue.

**Order:** 1, then 2. Neither needs the other's code. All code below ran in a scratch copy: the new tests failed before the change and passed after it.

## Task 1
**The run's status text says the plan's fix round (#431)**

**Exists because:** without it, a run whose plan goes back for fixes says only "Working", and a person cannot tell round 1 from round 3.

**Model:** sonnet

**Files:** `engine/muster/status.py`, `engine/tests/test_status_plan_round.py` (new), `docs/muster/reference.md`.

**Interfaces:** Takes three things that exist in `engine/muster/pipeline.py`: `PLAN_STEPS` (`("plan", "plan-review")`), `MAX_ROUNDS` (3), and the state keys `plan_rounds` and `plan_rounds_allowed`. Gives nothing to task 2. It adds words to the `text` value of `muster status --json`. It adds no key.

**What to know first:**

- `entry()` in `engine/muster/status.py` makes one run's row. It loads the run's record as `state` and takes `step` from it. For a run with no pipeline, `step` stays `None` and `state` does not exist, so test `step` first.
- Follow the pattern in the same function: `text += f" · …"` adds the `muster flush` words and then the problem.
- `plan_rounds` counts fixes, not plans. It is 0 for the first plan. Say nothing then.
- A Retry at the limit allows one more round. It sets `plan_rounds` and `plan_rounds_allowed` both to 4. So read the limit from `plan_rounds_allowed`, and use `MAX_ROUNDS` when that key is missing.
- An older muster stopped a plan at the limit with `plan_rounds` at 4 and no `plan_rounds_allowed`. It counted one round that never ran (`retry()` in `pipeline.py` says so). `min` keeps "4 of 3" off the screen.
- Home (`runLine` in `herdr/mods/forge/model.js`) shows the engine's text as it is, and leaves out the step. So the words must hold "plan". Do not change Home.

**Step 1. Write the failing tests.** Make `engine/tests/test_status_plan_round.py`:

```python
"""status says which fix round a run's plan is in (#431): a plan has no tasks to count yet."""

import pytest

from tests import steps
from tests.test_status import home, launch, one, pipeline_run  # noqa: F401 - home is a fixture

CID = "t_plan1"


def text_of(**state):
    pipeline_run(CID)
    launch(CID)
    steps.save(CID, {"design": "x.md", "tasks": [], **state})
    return one(CID)["text"]


@pytest.mark.parametrize("step", ["plan", "plan-review"])
def test_a_plan_in_a_fix_round_says_the_round_and_the_limit(home, step):  # noqa: F811
    assert text_of(step=step, plan_rounds=2).endswith(" · plan fix round 2 of 3")


def test_a_retry_at_the_limit_raises_the_limit_it_says(home):  # noqa: F811
    assert text_of(step="plan", plan_rounds=4, plan_rounds_allowed=4).endswith(" · plan fix round 4 of 4")


def test_a_round_an_older_muster_counted_and_never_ran_is_not_said(home):  # noqa: F811
    assert text_of(step="plan-review", plan_rounds=4).endswith(" · plan fix round 3 of 3")


@pytest.mark.parametrize("state", [
    {"step": "plan", "plan_rounds": 0},  # the first plan
    {"step": "plan-review"},  # a record saved before the key existed
    {"step": "coder", "plan_rounds": 2, "tasks": [{"state": "pending"}]},  # the plan is accepted: the tasks count
])
def test_no_fix_round_is_said_for_a_first_plan_or_after_the_plan(home, state):  # noqa: F811
    assert "plan fix round" not in text_of(**state)
```

Run `bash scripts/test-engine.sh tests/test_status_plan_round.py` from the repository root. Four tests fail, because the text has no round. The three cases that say nothing pass already; they guard the fix.

**Step 2. Add the words.** In `engine/muster/status.py`, in `entry()`, find these two lines (they are there once):

```python
    if problem:
        text += f" · {problem}"
```

Put these lines directly above them:

```python
    if step in pipeline.PLAN_STEPS and (n := state.get("plan_rounds", 0)):  # 0: the first plan, no fix round yet
        allowed = state.get("plan_rounds_allowed", pipeline.MAX_ROUNDS)  # a Retry at the limit allows one more
        text += f" · plan fix round {min(n, allowed)} of {allowed}"  # min: an older muster counted a round that never ran
```

`pipeline` is already imported at the top of `entry()`. Add no import.

**Step 3. Say it in the manual.** In `docs/muster/reference.md`, in the paragraph that starts "`--design <file>` takes an approved design", find this line:

```text
read it side by side. Findings that block send the plan back to a new planner, for up to three fix rounds. After a fix
```

Replace it with these two lines:

```text
read it side by side. Findings that block send the plan back to a new planner, for up to three fix rounds. In a fix
round, the run's `text` in `muster status --json` says, for example, `plan fix round 2 of 3`. After a fix
```

**Step 4. Run the tests again.** All seven pass. Then run `bash scripts/test-engine.sh tests/test_status.py`: it must pass too, and no file under `engine/tests/contract/` changes.

**Verify:** `bash scripts/test-engine.sh tests/test_status_plan_round.py`

## Task 2
**The plan review's p3 notes are posted after a recheck and a Skip (#195)**

**Exists because:** without it, a p3 note of the full plan review is lost when the plan had a fix round or the human skipped the review. `accept_plan` posts only the list of the last review, and a Skip gives it an empty list.

**Model:** sonnet

**Files:** `engine/muster/pipeline.py`, `engine/tests/test_plan_notes.py` (new), `docs/muster/reference.md`.

**Interfaces:** Adds two functions to `engine/muster/pipeline.py`. `plan_lenses(state)` returns the lenses (the reviewers' subjects) of the plan review that the run's sessions hold. `plan_notes(run, state, found)` returns a list of p3 findings. Its arguments are the same three that `accept_plan(run, state, found)` gets. `accept_plan` keeps its arguments, so its three callers that pass `[]` (in `plan_review_step`, `skip` and `retry`) do not change. Takes nothing from task 1.

**What to know first:**

- A "p3" is a small note that does not block the plan. p1 and p2 block it. A "recheck" is the shorter review, by one reviewer, after the plan was fixed. A full review has two reviewers.
- `keep()` in `engine/muster/pipeline.py` adds one line to `findings.jsonl` in the run's folder for each review: `{"at", "step", "task", "findings"}`. A plan review has `"step": "plan-review"`. Nothing reads that file today.
- A finding is a dict with `severity`, `verdict`, `where`, `summary` and `scenario`. `lens_findings()` puts the reviewer's name before each summary: `[recheck] ` for a recheck, `[ambiguity] ` or `[adversary] ` for a full review.
- The run's sessions stay in `state["sessions"]` until `goto` starts the next step. So `accept_plan` can still see them, after a Skip too. A recheck has one session, with the tab `plan-recheck`. Each session's `out` is the file its reviewer wrote. `begin()` deletes an old `out` file before a new reviewer starts.
- The engine starts a recheck only after a review that blocked the plan. After a review that did not block, the only way back to a review is a failed accept or a Retry, and then both reviewers read the plan again.
- The pattern to follow is `review_step()` in the same file. After a recheck of a task it keeps the earlier p3 notes and adds only new ones.

**Rules for the reading:**

- Always use the last review's own p3 notes. They are in `found`. After a Skip, `found` is empty, so read the sessions' `out` files with `lens_findings`. This does not need `findings.jsonl`, because `keep()` can fail to write its line, on a full disk for example.
- If the last review was a full review, post only its own notes, even when it has none. An older note can be about a plan that no longer exists.
- If the last review was a recheck, read `findings.jsonl` from the end back to the last full review, and stop there.
- Stop before an earlier review that did not block. A full review came after it, and the line of that full review was lost.
- Do not read the file line by line. A full disk can cut a line before its newline, and the next record then sits on the same row. Split the text at `{"at": `, which starts each record. Those characters cannot occur inside a record's text, because JSON writes a quote there as `\"`. Pass over a record that is cut short.
- Post each note once. A step that muster repeats after a crash writes its line twice.
- When the file cannot be read, post the last review's own notes.
- The line number in an old note can be wrong after the plan changed. Post the note as it is.

**Step 1. Write the failing tests.** Make `engine/tests/test_plan_notes.py`:

```python
"""The p3 notes of a plan's reviews reach the pull request when a recheck or a Skip accepts the plan (#195)."""

import pytest

import muster.core as core
import muster.pipeline as pipeline
import muster.publish as publish
import muster.runs as runs
from tests.test_pipeline_design import dz, env, planned, reviewed  # noqa: F401 - dz and env are fixtures
from tests.test_pipeline_loop import advance, answer, requests, run, settle, state
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures


def record(p):
    return runs.run_dir(p["card"]) / "findings.jsonl"


def notes(p):
    """The texts of the plan review's comments, once the plan is accepted."""
    assert state(p)["step"] == "coder"
    return [text for marker, text in p["comments"] if marker == "plan-review"]


def noted(p):
    [text] = notes(p)
    return text


def skipped(p):
    assert len(requests(p)) == 1
    answer(p, "Skip")
    advance(p)


def full_review_then_failed_accept(p):
    """A full review with a p3 note and nothing that blocks; the accept fails, so a planner writes the plan again."""
    planned(p)
    stray = pipeline.plan_path(run(p), state(p)).with_name("stray.md")
    stray.write_text("x")  # accept_plan refuses it
    reviewed(p, ("p3",), ())
    assert state(p)["step"] == "plan"
    stray.unlink()
    planned(p)
    assert len(state(p)["sessions"]) == 2  # a full review again


def test_a_note_of_the_full_review_is_posted_after_a_clean_recheck(dz):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    reviewed(dz, ())
    assert "[ambiguity] finding p3" in noted(dz) and "finding p1" not in noted(dz)


def test_a_note_is_posted_when_the_human_skips_at_the_round_limit(dz):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    for _ in range(pipeline.MAX_ROUNDS):
        planned(dz)
        reviewed(dz, ("p1",))
    skipped(dz)
    assert "[ambiguity] finding p3" in noted(dz)


def test_a_note_of_a_full_review_is_posted_when_the_accept_stops_and_the_human_skips(dz, monkeypatch):  # noqa: F811
    real = publish.publish

    def refused(*args, **kwargs):
        raise core.CommandError("git push: exit 1\nrejected")
    planned(dz)
    monkeypatch.setattr(publish, "publish", refused)
    reviewed(dz, ("p3",), ())
    monkeypatch.setattr(publish, "publish", real)
    skipped(dz)
    assert "[ambiguity] finding p3" in noted(dz)


@pytest.mark.parametrize("skip", [False, True])
def test_the_last_reviews_notes_are_posted_when_their_line_was_not_kept(dz, monkeypatch, skip):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    for _ in range(pipeline.MAX_ROUNDS - 1 if skip else 0):
        planned(dz)
        reviewed(dz, ("p1",))
    planned(dz)
    monkeypatch.setattr(pipeline, "keep", lambda run, state, found: None)  # the disk is full
    reviewed(dz, ("p1", "p3") if skip else ("p3",))
    if skip:
        skipped(dz)
    assert "[ambiguity] finding p3" in noted(dz) and "[recheck] finding p3" in noted(dz)


def test_the_last_reviews_notes_are_posted_when_the_record_cannot_be_read(dz):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    record(dz).unlink()
    record(dz).mkdir()  # neither read nor written
    reviewed(dz, ("p3",))
    assert "[recheck] finding p3" in noted(dz)


@pytest.mark.parametrize("cut", [1, 20])  # only the newline is lost; the end of the record is lost too
def test_a_line_cut_short_does_not_hide_the_next_one(dz, cut):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    reviewed(dz, ("p1",))
    record(dz).write_text(record(dz).read_text()[:-cut])  # a full disk: the next record lands on the same row
    planned(dz)
    reviewed(dz, ("p1", "p3"))
    assert len(record(dz).read_text().splitlines()) == 2  # three reviews
    planned(dz)
    reviewed(dz, ())
    assert "[ambiguity] finding p3" in noted(dz) and "[recheck] finding p3" in noted(dz)


def test_a_repeated_step_posts_each_note_once(dz, monkeypatch):  # noqa: F811
    real = pipeline.keep

    def twice(run, state, found):
        real(run, state, found)
        real(run, state, found)
    monkeypatch.setattr(pipeline, "keep", twice)
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    reviewed(dz, ("p3",))
    assert noted(dz).count("[ambiguity] finding p3") == 1 and noted(dz).count("[recheck] finding p3") == 1


def test_a_clean_full_review_posts_no_note_of_an_older_plan(dz):  # noqa: F811
    full_review_then_failed_accept(dz)
    reviewed(dz, (), ())
    assert notes(dz) == []


def test_a_skipped_full_review_posts_no_note_of_an_older_plan(dz):  # noqa: F811
    full_review_then_failed_accept(dz)
    settle(dz)  # the reviewers left no findings files
    skipped(dz)
    assert notes(dz) == []


def test_a_full_review_whose_line_was_lost_does_not_open_the_way_to_an_older_plan(dz, monkeypatch):  # noqa: F811
    full_review_then_failed_accept(dz)
    with monkeypatch.context() as m:
        m.setattr(pipeline, "keep", lambda run, state, found: None)  # the disk is full
        reviewed(dz, ("p1",), ())
    planned(dz)
    reviewed(dz, ())
    assert notes(dz) == []
```

Run `bash scripts/test-engine.sh tests/test_plan_notes.py` from the repository root. Eight of the twelve tests fail, because the notes are not posted. Four pass already and guard what works now: `test_the_last_reviews_notes_are_posted_when_the_record_cannot_be_read` and the three tests whose names say `older_plan`.

**Step 2. Add the two functions.** In `engine/muster/pipeline.py`, put `plan_lenses` directly above `def plan_review_step(run, state):`, with two empty lines before and after it:

```python
def plan_lenses(state):
    """The lenses of the plan review state["sessions"] hold. By the sessions, not by plan_recheck: a crash after plan_fix
    saved it, before goto cleared the two reviewers, must read both again."""
    return [["recheck", ""]] if [rec.get("tab") for rec in state["sessions"]] == ["plan-recheck"] else PLAN_LENSES
```

In `plan_review_step`, replace these four lines (they are there once):

```python
    # By the sessions, not by plan_recheck: a crash after plan_fix saved it, before goto cleared the two reviewers,
    # must read both again.
    rechecked = [rec.get("tab") for rec in state["sessions"]] == ["plan-recheck"]
    if (found := round_findings(run, state, [["recheck", ""]] if rechecked else PLAN_LENSES)) is None:
```

with:

```python
    if (found := round_findings(run, state, plan_lenses(state))) is None:
```

Then put `plan_notes` directly above `def accept_plan(run, state, found):`, with two empty lines before and after it:

```python
def plan_notes(run, state, found):
    """The p3 notes to post with the accepted plan, each once, oldest first. The last review's own come from found, or
    from its sessions' files after a Skip, which brings no list. A full review stands alone: an older note can be about
    an older plan. A recheck does not report the earlier notes again: findings.jsonl holds them, back to the last full
    review."""
    lenses = plan_lenses(state)
    own = found or lens_findings(lenses, state["sessions"])[0] or []
    rounds, text, start = [own], "", '{"at": '  # start: how keep begins a record; JSON escapes a quote inside a text
    if lenses is not PLAN_LENSES:
        try:
            text = (runs.run_dir(run["card"]) / "findings.jsonl").read_text()
        except (OSError, ValueError) as error:  # a side record: the last review's own notes are still posted
            runs.log(f"{run['card']} pipeline: earlier plan notes not read: {error}")
    for part in reversed(text.split(start)[1:]):  # not by line: a full disk can cut one before its newline
        try:
            kept = json.loads(start + part)
        except ValueError:  # cut short by a full disk
            continue
        if kept["step"] != "plan-review" or kept["findings"] == own:
            continue
        if not blocking(kept["findings"]):  # a full review came after it, and its record was lost
            break
        rounds.insert(0, kept["findings"])
        if any(not f["summary"].startswith("[recheck] ") for f in kept["findings"]):  # the last full review
            break
    notes = []
    for f in (f for each in rounds for f in each):
        if f["severity"] == "p3" and f not in notes:  # a step repeated after a crash writes its record twice
            notes.append(f)
    return notes
```

`json`, `runs`, `blocking` and `lens_findings` are already in that file. Add no import.

**Step 3. Use it.** In `accept_plan`, replace this line (it is there once):

```python
        if p3s := [f for f in found if f["severity"] == "p3"]:
```

with:

```python
        if p3s := plan_notes(run, state, found):
```

Leave the next line, `publish.comment(...)`, as it is. It posts once for each run, so a repeated accept does not post twice.

**Step 4. Correct the words of `keep`.** Its docstring says that the pull request comment holds only the last round. Replace the first line of the docstring:

```python
    """Add this round's findings to the run's findings.jsonl: the comment on the pull request holds only the last round.
```

with:

```python
    """Add this round's findings to the run's findings.jsonl: the comment on the pull request does not hold every round.
    plan_notes reads the plan reviews back.
```

**Step 5. Say it in the manual.** In `docs/muster/reference.md`, in the paragraph that starts "`--design <file>` takes an approved design", find this line:

```text
`--plan`. You approve the design, not the plan. A stuck plan asks once with Retry, Skip and Stop; at the plan review, Skip
```

Replace it with these two lines:

```text
`--plan`. The p3 notes since the last full review go in one pull request comment, after a recheck or a Skip too. You
approve the design, not the plan. A stuck plan asks once with Retry, Skip and Stop; at the plan review, Skip
```

**Step 6. Run the tests again.** All twelve pass. Then run `bash scripts/test-engine.sh tests/test_pipeline_design.py tests/test_pipeline_rounds.py tests/test_fail_forever_walk.py`: they must pass too.

**Verify:** `bash scripts/test-engine.sh tests/test_plan_notes.py`

## Not in this plan

- The other items of issue #195. The run was given only the one about lost plan notes.
- A change to Home. It shows the engine's text already.

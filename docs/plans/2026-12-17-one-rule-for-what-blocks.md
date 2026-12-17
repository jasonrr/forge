# One rule for what blocks a review (pull request 3 of 3 for #728; fixes #432 and #265)

**Goal:** every severity rule of the pipeline is one row of one table, `BLOCKS`. A review after a fix round (a recheck) blocks only on an earlier finding that is not fixed, or on a new p1. A new p2 or p3 from a recheck is a note: it does not block, and it goes to the next agent that works on the real code and to that work's reviewer. The six small items of #265 that are still true are fixed.

**Design:** `docs/decisions/2026-12-17-stops-states-and-rechecks.md`

This plan builds section 3 of the design. Section 1 is merged (#729). Section 2 is another plan.

**Branch:** `feat/one-rule-for-what-blocks`

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js`

**Rules for every task.** Paths are relative to `engine/` unless they start `docs/` or `home/`. Run test files with `bash scripts/test-engine.sh tests/<file>.py` from the repository root (never pytest from the root). Lint: `cd engine && uv run ruff check muster tests`. Use the words of `GLOSSARY.md`; `bash hooks/glossary.test.sh <path>` checks a file. No AI attribution in a commit message. Line numbers are of commit 6b9ea1e4; find the code by the quoted text when a line moved.

**Followed:** `docs/decisions/2026-11-30-fewer-stops.md` (round 1 sweeps, later rounds confirm; at a task's round limit with no p1 the open findings are filed in an issue and the run goes on; three rounds stay), `2026-11-30-compounding-runs.md` (each round's findings are kept in `findings.jsonl`), `2026-12-11-status-shows-the-plan-round.md` (`plan_rounds` and `plan_rounds_allowed` stay; a full review's p3 notes are still posted after a clean recheck), `2026-12-13-facts-in-fields.md` (a decision reads a field, never words). `docs/learnings.md`: "fewer-stops (PR #153)" (list every reader of "nothing blocking" before a finding is let through: the clean verdict), "plan-review-recheck" (a step reads what kind of review it was from its sessions, not from a flag: `plan_lenses`), "stops-states-and-rechecks (PR #729)" (find every reader of a thing before it gets a new way in; one key for one thing; a function does not read from the record a value its caller has not saved yet).

**How a review works today (context for every task).** In `muster/pipeline.py`: `read_findings` (:376) reads a reviewer's JSON file and keeps five keys of each finding (`severity`, `verdict`, `where`, `summary`, `scenario`), sorted by severity. `blocking(findings)` (:533) is "p1 or p2". The plan review (`plan_review_step`, :1277) and the task review (`review_step`, :1438) send the work back when `blocking(found)` is not empty, on a first review and on a recheck alike. The feedback is `quoted(findings)` (:542): one line `> p2 confirmed a.py:3: summary Scenario: ...` for each. A recheck is one reviewer: for a plan, `begin` (:974) starts it when `state["plan_recheck"]` is set, with `plan_recheck_brief` (:620), and `plan_lenses(state)` (:1271) says a review was a recheck when its sessions are exactly the tab `plan-recheck`; for a task, when `task.get("fix")` is set, with `recheck_brief` (:636) and the text `RECHECK` (:196). The branch review (`branch_review_step`, :1479) blocks on p1 only and saves `state["blocking"]`, the count of p1 and p2, which the clean verdict reads (:1787). The branch re-review blocks on nothing. `fix` (:1935) at a task's round limit files the open findings when none is a p1 (`file_unfixed`). `task["p3"]` holds a task's notes, and `tick` (:1453) posts them as a pull request comment. `plan_notes` (:1306) gathers a plan's p3 notes for one comment.

**Decided in the plan review (do not reopen).** (1) A note is closed when the next reviewer that gets it does not report it again: the human approved "does not block, goes to the reviewer". The clean verdict does not count notes. A note that a branch reviewer reports again as a p2 makes the verdict not clean, as any branch p2 does. (2) A run that is in a fix round when this code starts has a feedback with no numbers. Its recheck keeps the old rule (p1 and p2 block): `review_kind` below. (3) An `of` that names no line of the feedback is dropped, and so is every `of` in a first review. (4) A human's Skip at a `plan-rounds` stop carries nothing, as today.

## Task 1
**`BLOCKS` holds every severity rule**

**Exists because:** the rule is written in six places (`blocking`, the branch review's p1 test, `fix` at the limit, the verdict's count, `plan_notes`, the notes of a task), so a change to one misses the others; #432 needs the recheck to differ, which would be a seventh.

**Model:** sonnet

**Files:** `muster/pipeline.py`, new `tests/test_blocks.py`.

**Interfaces given to Task 2 and 3:** `BLOCKS`, `blocking(findings, kind)`, `notes_of(findings, kind)`.

**Steps, test first:**

1. New `tests/test_blocks.py`: (a) `pipeline.BLOCKS` has exactly the keys `first`, `recheck`, `branch`, `branch-recheck`, `limit`, `clean`; (b) `pipeline.blocking([p1, p2, p3], "first")` gives the p1 and the p2, `"branch"` and `"limit"` give the p1, `"branch-recheck"` gives nothing, `"clean"` gives the p1 and the p2, and `pipeline.notes_of([p1, p2, p3], "first")` gives the p3 (build the three findings with the shape `{"severity": s, "verdict": "confirmed", "where": "a.py:1", "summary": "x", "scenario": "y"}`); (c) an AST walk of `muster/pipeline.py`: no `ast.Compare` node has an operand (its `left` or one of its `comparators`) that is a string constant equal to `"p1"`, `"p2"` or `"p3"`, or a tuple, list or set that holds one. Nothing else is checked: a subscript key (`task["p3"]`), a dict (`BLOCKS`, `CAPPED`), `_SEVERITY` and a call argument (`CAPPED.get(name, "p1")`) are not comparisons and pass. Prove the walk with a string of source that holds `f["severity"] == "p1"` and one that holds `f["severity"] in ("p1", "p2")`: it fails both. Run: (c) fails on the real file (lines 534, 1333, 1444, 1489, 1943 at commit 6b9ea1e4).
2. In `pipeline.py`, replace `blocking` (:533):

```python
# What blocks, by the kind of review. The one place a severity decides anything: tests/test_blocks.py fails on a
# severity compared anywhere else. first: a plan's or a task's first review. recheck: a review after a fix round (Task 2
# adds the earlier findings that are not fixed). branch: the branch review. branch-recheck: the review after the
# branch fix, which only reports. limit: what stops a task at its round limit, where the rest is filed. clean: what
# keeps the reviewer's verdict from being clean (the merge rule reads it).
BLOCKS = {"first": ("p1", "p2"), "recheck": ("p1", "p2"), "branch": ("p1",), "branch-recheck": (), "limit": ("p1",),
          "clean": ("p1", "p2")}


def blocking(findings, kind):
    return [f for f in findings if f["severity"] in BLOCKS[kind]]


def notes_of(findings, kind):
    """The findings of a review of this kind that are kept as notes: what does not block."""
    held = blocking(findings, kind)
    return [f for f in findings if f not in held]
```

   `"recheck": ("p1", "p2")` keeps today's behaviour in this task; Task 2 changes it.
3. Convert each reader, changing no behaviour:
   - `plan_review_step` (:1282, :1284): `blocking(found, "first")` at both.
   - `review_step` (:1444): `task["p3"] = earlier + [f for f in notes_of(found, "first") if f not in earlier]`; (:1445) `blocking(found, "first")`.
   - `branch_review_step`: `p1s = blocking(found, "branch")` (:1489), and where it saves `state["blocking"]`, `len(blocking(found, "clean"))`.
   - `fix` (:1943): `not blocking(found, "limit")` in place of the `any(... == "p1")` test.
   - `plan_notes`: (:1326) `if not blocking(kept["findings"], "first")`; (:1333) `if not blocking([f], "first") and f not in notes`.
   - `branch_rereview_step`: no call, and the comment `# BLOCKS["branch-recheck"]: nothing blocks here`.
   - Any other comparison the walk still finds: when it decides what blocks, use `blocking`; when it is something else, stop and report it.

**Verify:** `bash scripts/test-engine.sh tests/test_blocks.py tests/test_pipeline_loop.py tests/test_pipeline_design.py tests/test_pipeline_branch.py tests/test_plan_notes.py tests/test_pipeline_unfixed.py tests/test_pipeline_recheck.py`

## Task 2
**A recheck blocks on what is not fixed and on a new p1; the rest is a note**

**Exists because:** a recheck may report "anything the revision itself breaks, at its own severity", and a p2 blocks, so each fix round can open a new p2 about its own new text: #432, three rounds and 40 minutes for a five-task fix.

**Model:** opus

**Files:** `muster/pipeline.py`, `prompts/role-reviewer.md`, `tests/test_pipeline_recheck.py`, `tests/test_pipeline_design.py`, `tests/test_pipeline_text.py`, `tests/test_pipeline_loop.py` (its `findings` helper), `tests/test_blocks.py`, `tests/test_plan_notes.py`.

**Interfaces taken:** `BLOCKS`, `blocking(findings, kind)`, `notes_of` (Task 1). **Given to Task 3:** `numbered(findings)`; `review_kind(feedback, found)`; a finding may hold `"of": <int>`; `state["plan_carried"]` (a list of findings); a task's `task["p3"]` may hold p2 findings.

**The rule.** The feedback a recheck gets is a numbered list. The reviewer marks a finding of that list that is still not fixed with `"of": <its number>`. In a recheck: a finding with `of` blocks, whatever its severity; a finding without `of` blocks only when it is a p1; every other finding is a note. Muster applies this, not the brief. A reviewer that leaves `of` off an unfixed finding turns it into a note, and Task 3 hands every note to the next reviewer, so it is looked at again on the real code.

**Test helpers.** The helpers that write a reviewer's file (`findings` in `tests/test_pipeline_loop.py` :166-175, used by the other pipeline test files; `reviewed` in `tests/test_pipeline_branch.py` :97-104) write five keys. Give `findings` one optional keyword `extra=None`: a dict merged into each finding it writes (`extra={"of": 1}`). Change nothing else of it.

**Steps, test first:**

1. Tests (write, run, see them fail):
   - `tests/test_blocks.py`: `blocking([p2_with_of, p2_plain, p3_with_of, p1_plain], "recheck")` gives the two with `of` and the p1; `notes_of` of the same gives the plain p2. `review_kind("> 1. p2 confirmed a.py:1: x", found)` gives `"recheck"` and keeps `"of": 1`, and drops `"of": 2` from a finding (no line 2). `review_kind("> p2 confirmed a.py:1: x", found)` (no number: an old run) gives `"first"`. `review_kind(None, found)` gives `"first"` and drops every `of`.
   - `tests/test_pipeline_recheck.py` (task recheck; copy the setup of its existing tests): after a first review with one p2 and a fix round, the recheck brief contains `> 1. p2 ` and `pipeline.RECHECK_RULE`; a recheck file with one new p2 (no `of`) ticks the task, and `task["p3"]` holds that p2; a recheck with a p2 and `extra={"of": 1}` sends the task back for another round; a recheck with a new p1 sends it back; a recheck whose saved `task["fix"]["feedback"]` was set by hand to the old form (`pipeline.quoted([...])`, no numbers) and whose file has a p2 with no `of` sends the task back (the old rule).
   - `tests/test_pipeline_design.py` (plan recheck; its recheck tests are at :726-783): the same cases for the plan: a new p2 with no `of` accepts the plan and `state["plan_carried"]` holds it; `of` sends it back and `state["plan_recheck"]` starts `> 1. `; a new p1 sends it back; a first plan review resets `state["plan_carried"]` to `[]`. And `plan_recheck_brief(...)` contains `pipeline.RECHECK_RULE`.
   - `tests/test_pipeline_text.py` (the `read_findings` tests, :102-128): `"of": 2` is kept as the int 2; `"of": "2"` is kept as 2; `"of": 0`, `-1`, `"x"`, `2.5`, `true`, `"²"` and a string of 5000 digits are dropped (no key), and the file is still read with its findings.
   - Two tests assert the old words `"only when it is a p1"`: `tests/test_pipeline_recheck.py` :24 and `tests/test_pipeline_design.py` :736. Change each to `pipeline.RECHECK_RULE in <the text>`.
2. `read_findings` (:376): after the five keys, keep `of` as an int when `type(raw) is int and raw >= 1`, or when `isinstance(raw, str) and raw.isascii() and raw.isdecimal() and len(raw) <= 4 and int(raw) >= 1`; else leave the key out. Never raise for it. Nothing else about the file's validity changes.
3. `BLOCKS["recheck"] = ("p1",)`, and:

```python
def blocking(findings, kind):
    """The findings that send the work back in a review of this kind. In a recheck, an earlier finding that is not
    fixed (the reviewer gave its number as "of") blocks whatever its severity."""
    return [f for f in findings if f["severity"] in BLOCKS[kind] or (kind == "recheck" and f.get("of"))]


def numbered(findings):
    """quoted, with each line's number: the list a recheck confirms, and what "of" names."""
    return "\n".join(f"> {n}. {_line(f)}" for n, f in enumerate(findings, 1))


def review_kind(feedback, found):
    """The kind of a task's or a plan's review, "first" or "recheck", from the feedback its reviewer was given (None:
    a first review). It drops from found each "of" that names no line of that feedback. A feedback with no numbers is
    from a run that was in a fix round before the list had them: its recheck keeps the old rule, "first"."""
    count = len(re.findall(r"(?m)^> \d+\. ", feedback or ""))
    for f in found:
        if f.get("of", 0) > count:
            del f["of"]
    return "recheck" if count else "first"
```

   Read `quoted` (:542) first and build `numbered` from the same per-finding text it uses (if it has no `_line` helper, take one out of it). `import re` when the module does not have it.
4. One text for both rechecks. Replace the tail of `RECHECK` (:196) and the sentences of `plan_recheck_brief` (:620-625) that say what to report with one constant:

```python
RECHECK_RULE = ('For a finding below that is not fixed, report it again with `"of": <its number>`: it sends the work '
                "back. Report anything else you find at its own severity, with no `of`: a p1 sends the work back; a "
                "p2 or a p3 does not, and is passed on as a note to the next reviewer.")
RECHECK = CONFIRM + " " + RECHECK_RULE
```

   `plan_recheck_brief` keeps its first sentences (which plan, which design, the copy the last review read, compare the two) and its end, with `RECHECK_RULE` between.
5. `prompts/role-reviewer.md`, after the bullet on severity and verdict (:29-30), add one bullet: "- `of`: only when your brief lists numbered findings to confirm. For a finding of that list that is not fixed, add `\"of\": <its number>`. Leave it out of every other finding."
6. `review_step` (:1438) becomes:

```python
    rechecked = task.get("fix") is not None
    kind = review_kind(task["fix"]["feedback"] if rechecked else None, found)
    earlier = task.get("p3", []) if rechecked else []
    open_ = blocking(found, kind)
    # "p3" is the key's old name: it holds every note of this task's reviews, a recheck's p2 too
    task["p3"] = earlier + [f for f in notes_of(found, kind) if f not in earlier]
    if open_:
        task["fix"] = {"base": publish.head(run), "feedback": numbered(open_)}
        return fix(run, state, task["fix"]["feedback"], open_ if rechecked else None)
    tick(run, state, task)
```

   Keep the two comments that are there. In `deviations` (:691 and the lines after it) the words "p3 notes" become "notes".
7. `plan_review_step` (:1277), after the `plan_skipped` lines, becomes:

```python
    lenses = plan_lenses(state)
    if (found := round_findings(run, state, lenses)) is None:
        return
    rechecked = lenses is not PLAN_LENSES
    kind = review_kind(state.get("plan_recheck") if rechecked else None, found)
    open_ = blocking(found, kind)
    carried = list(state.get("plan_carried") or []) if rechecked else []  # a full review starts the notes again
    # A recheck's notes that would block a first review (a p2): Task 3 hands them to each task's coder and reviewer.
    state["plan_carried"] = carried + [f for f in notes_of(found, kind) if blocking([f], "first") and f not in carried]
    if open_:
        state["plan_recheck"] = numbered(open_)
        shutil.copyfile(plan_path(run, state), runs.run_dir(run["card"]) / "scratch" / REVIEWED)
        return plan_fix(run, state, state["plan_recheck"])
    state["plan_recheck"] = None  # the findings are fixed: a failed accept's fix round gets a full review
    accept_plan(run, state, found)
```

   The step saves nothing itself, as today: `plan_fix` and `accept_plan` save. A flush that repeats the step reads the same files and gets the same lists. No code sets a default for `plan_carried`: every reader uses `state.get("plan_carried") or []`.
8. `plan_notes` (:1326): `if not (blocking(kept["findings"], "first") or blocking(kept["findings"], "recheck"))` (a round sent the plan back under either rule). Its note test stays `not blocking([f], "first")` (p3s): Task 3 adds the carried findings to the comment.

**Verify:** `bash scripts/test-engine.sh tests/test_blocks.py tests/test_pipeline_recheck.py tests/test_pipeline_design.py tests/test_plan_notes.py tests/test_pipeline_loop.py tests/test_pipeline_text.py tests/test_pipeline_unfixed.py tests/test_pipeline_rounds.py`

## Task 3
**A note reaches the next agent and its reviewer, and a plan at its round limit with no p1 goes on**

**Exists because:** a note that only sits in a pull request comment is read by no agent, so "does not block" would mean "dropped"; the human approved the rule on the condition that the note goes to the reviewer of the real code. And a plan whose recheck still has a p2 open at the round limit stops and asks, where a task in the same place goes on.

**Model:** sonnet

**Files:** `muster/pipeline.py`, `tests/test_pipeline_design.py`, `tests/test_pipeline_loop.py`, `tests/test_pipeline_branch.py`, `tests/test_plan_notes.py`.

**Interfaces taken:** `state["plan_carried"]`, `task["p3"]` holding p2 notes, `blocking`, `notes_of`, `quoted`, `numbered`, `review_kind`, and `plan_review_step` as Task 2 left it (Tasks 1 and 2).

**Steps, test first:**

1. Tests (write, run, see them fail). To put a state in place, save it by hand (`steps.save(card, state)` as the pipeline tests do) after the fixture that builds the run; no fixture makes these states.
   - `tests/test_pipeline_design.py`: with `state["plan_carried"]` holding one p2 and an accepted plan of two tasks, the brief of each task's coder (task 1 and task 2) contains the heading `## Notes from earlier reviews` and the finding's line, and the brief of each task's first reviewer contains `## Notes from the plan review` and the line. A recheck's brief has no such heading. A plan with no carried note has neither heading. The comment `accept_plan` posts ("Plan review: notes, not fixed") holds the carried p2 after the p3 notes, once.
   - `tests/test_pipeline_loop.py`: a task in a fix round whose `task["p3"]` holds a p2 note: its coder's brief has `## Notes from earlier reviews` with that line. A p3 note alone gives no heading.
   - `tests/test_pipeline_design.py`: a plan at its round limit (reach it as `tests/test_pipeline_rounds.py` :60-68 does, or save `plan_rounds = pipeline.MAX_ROUNDS`) whose recheck has one p2 with `of`: the plan is accepted, the run is at step `coder`, there is no request, and `state["plan_carried"]` holds that finding. The same with a p1: the run stops with code `plan-rounds`, as today. A first review at the limit that blocks still stops. And: at the limit with the p2 and `of`, when the accept returns early (patch `states.due` to give False for `"gh plan link"`), the saved state still has `plan_recheck` set and the step is still `plan-review` (the next flush must not start two more reviewers).
   - `tests/test_pipeline_branch.py`: with a done task whose `task["p3"]` holds a p2 note, each branch reviewer's brief contains the heading `## Notes left by the task reviews` and the line; with only p3 notes, or none, it has no such heading.
2. Brief builders, in `pipeline.py`. One helper, used four times:

```python
def _carried(title, rule, findings):
    """A brief's section of notes handed on from an earlier review, or ""."""
    return f"\n\n## {title}\n\n{rule} {DATA_NOTE}\n\n{quoted(findings)}" if findings else ""
```

   - `coder_brief(task, feedback=None, note=None, by=None, carried=())`: append `_carried("Notes from earlier reviews", "Reviewers left these, and no work was sent back for them. Where one applies to your task, handle it.", carried)`.
   - `reviewer_brief(task, base, out, lens_text, note=None, by=None, carried=())`: append, before `## The task`, `_carried("Notes from the plan review", "The plan's reviewers left these, and the plan was not changed for them. Check each against this change: one that applies to this task and still holds is a finding, at its own severity. Leave out one that is about another task.", carried)`. `recheck_brief` gets no such keyword.
   - `branch_brief(lens, base, out, note=None, unfixed=(), by=None, carried=())`: append `_carried("Notes left by the task reviews", "A task's reviewer found these after a fix round, and they sent no work back. Check each against the branch: one that still holds is a finding, at its own severity.", carried)`.
   - In `begin` (:957-1030). `p2s = lambda found: [f for f in found if blocking([f], "first")]` (a note that would block a first review). The `coder` step, for every task and every round: `carried=(state.get("plan_carried") or []) + p2s(task.get("p3", []))`. The `review` step when it is a first review (no `task.get("fix")`), for every task: `carried=state.get("plan_carried") or []`. The `branch-review` step: `carried=p2s([f for t in state["tasks"] for f in t.get("p3", [])])`. No other caller of `coder_brief` passes it (the `branch-fix` step at :1021, `adhoc.py` :882).
3. `accept_plan`'s comment (:1374): `p3s = plan_notes(run, state, found); p3s += [f for f in state.get("plan_carried") or [] if f not in p3s]`, then post as today when the list is not empty.
4. `plan_review_step`, the plan at its limit. Replace `if open_:` of Task 2 with:

```python
    at_limit = state.get("plan_rounds", 0) >= state.get("plan_rounds_allowed", MAX_ROUNDS)
    if open_ and not (rechecked and at_limit and not blocking(open_, "limit")):
        ...  # the three lines as they are
    if open_:  # a recheck at the round limit with no p1 open: as a task there, the run goes on. A task's open findings
        # are filed; a plan's go to each task's coder and reviewer, who check them against the real code.
        state["plan_carried"] += [f for f in open_ if f not in state["plan_carried"]]
        runs.log(f"{run['card']} pipeline: the plan goes on at its round limit, {len(open_)} open findings carried")
    else:
        state["plan_recheck"] = None  # the findings are fixed: a failed accept's fix round gets a full review
    accept_plan(run, state, found)
```

   In the go-on case `state["plan_recheck"]` is not cleared here: `accept_plan` clears it in the save that moves the run to `coder`, and until then a repeated flush must still see one recheck session as complete (`advance` :1106 reads it). No issue is filed for a plan.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_design.py tests/test_pipeline_loop.py tests/test_pipeline_branch.py tests/test_plan_notes.py tests/test_pipeline_recheck.py tests/test_pipeline_rounds.py tests/test_blocks.py`

## Task 4
**A walk of every kind of review and every kind of finding**

**Exists because:** the rule is a table (`BLOCKS`) with a special case (`of`), and its whole point is where a finding goes next; a later change can let a finding go nowhere, and no test of one step would see it.

**Model:** sonnet

**Files:** new `tests/test_review_walk.py`. A fault the walk finds is fixed in `muster/pipeline.py` in this task and named in the commit message.

**Interfaces taken:** everything of Tasks 1 to 3, and the `extra=` keyword of the `findings` helper (Task 2). Fixtures imported from the pipeline tests as `tests/test_stop_walk.py` imports them (copy that file's import block and its `# noqa: F401` marks).

**Steps:**

1. `pytestmark = pytest.mark.xdist_group("review_walk")`. `CASES`: every pair of a review (`plan-first`, `plan-recheck`, `plan-recheck-at-limit`, `task-first`, `task-recheck`, `task-recheck-at-limit`, `branch`, `branch-recheck`) and a finding (`p1`, `p2`, `p3`; for the two first reviews and the four recheck reviews of a plan or a task also `p2-of` and `p3-of`: a finding with `"of": 1`). The branch reviews write their file as `reviewed` in `tests/test_pipeline_branch.py` does. For the at-limit task cases, filing must be allowed: set the run up as `tests/test_pipeline_unfixed.py` does for a filed finding.
2. The places a finding can be, each with one check the walk has as a function: `back` (a fix round started: the step is the writer's again and the feedback holds the finding's summary); `asked` (an open request with code `plan-rounds` or `task-rounds`); `carried` (in `state["plan_carried"]`, and in the next coder's brief and the next first reviewer's brief); `filed` (an issue through the fake `gh`, and the task ticked); `task-note` (in `task["p3"]`); `branch-brief` (in the branch reviewers' brief, once the run is driven there); `plan-comment` (in the "Plan review: notes" comment); `reported` (in the branch review's comment, and the run goes on). `EXPECT[(review, finding)]` is the set of places:
   - `{back}`: `plan-first` p1, p2, p2-of; `plan-recheck` p1, p2-of, p3-of; `task-first` p1, p2, p2-of; `task-recheck` p1, p2-of, p3-of; `branch` p1.
   - `{asked}`: `plan-recheck-at-limit` p1; `task-recheck-at-limit` p1.
   - `{carried, plan-comment}`: `plan-recheck` p2; `plan-recheck-at-limit` p2, p2-of, p3-of.
   - `{filed}`: `task-recheck-at-limit` p2-of, p3-of.
   - `{task-note, branch-brief}`: `task-recheck` p2; `task-recheck-at-limit` p2.
   - `{task-note}`: `task-first` p3, p3-of; `task-recheck` p3; `task-recheck-at-limit` p3.
   - `{plan-comment}`: `plan-first` p3, p3-of; `plan-recheck` p3; `plan-recheck-at-limit` p3.
   - `{reported}`: `branch` p2, p3; `branch-recheck` p1, p2, p3. For `branch` p2 also assert `state["blocking"] == 1` (the verdict is not clean).
   One parametrized test drives a real run to the review, writes the one finding, advances, and asserts that the finding is in each place of its set and in no other place. Where the live code gives another answer than this table, stop and report it; do not change the table to fit.
3. `test_every_case_has_places`: every pair of `CASES` is a key of `EXPECT`, no set is empty, and no key of `EXPECT` is outside `CASES`.

**Verify:** `bash scripts/test-engine.sh tests/test_review_walk.py`

## Task 5
**Three small faults of the checks and the lenses**

**Exists because:** a Verify command that ends in a `#` comment comments out every check joined after it, so later tasks' checks do not run at the branch fix and the last step (#265 a); a lenses file with one lens starts one branch reviewer where the design says two or three (#265 b); `roles.reviewer_model` and `roles.prepare_command` each repeat the loop that `config.repo_value` is (#265 c).

**Model:** sonnet

**Files:** `muster/pipeline.py`, `muster/roles.py`, `tests/test_pipeline_branch.py`, `tests/test_roles.py`.

**Steps, test first:**

1. Tests: (a) in `tests/test_pipeline_branch.py`: `joined = pipeline.joined_checks(["true # x", "touch ran"])`, `subprocess.run(["bash", "-c", joined], cwd=tmp_path, check=True)`, assert `(tmp_path / "ran").exists()`. It fails (no such function). (b) with a lenses file of one lens (`correctness`), `finish_tasks` gives `state["lenses"]` two lenses: that one and the first of `DEFAULT_LENSES` with another name; a file with two or more lenses is unchanged; no file is unchanged (the three defaults). (c) in `tests/test_roles.py`, for `roles.reviewer_model` and `roles.prepare_command`: a repo with an entry, a repo with none, a repo name in another case, and an entry with an empty value when the config allows one (`tests/test_config.py` :200 says whether). Write (c) first and run it on the code as it is: it passes, and it holds the results the change must keep.
2. `set_verify` (:1037): a helper `def joined_checks(verifies): return " && ".join(f"( {v}\n)" for v in verifies)` with the comment `# the newline: a Verify that ends in a # comment must not swallow the bracket and the checks after it`, and `set_verify` uses it. Fix the three tests that assert the old exact string (`tests/test_pipeline_branch.py` :176 :196 :445).
3. `finish_tasks` (:2062): after `every = lenses(review_lenses(run))`, `if len(every) == 1: every += [next(lens for lens in DEFAULT_LENSES if lens[0] != every[0][0])]`, with the comment `# a branch review has two or three reviewers`. Do not change `lenses()`: `home/contract.test.js` reads the same cases.
4. `roles.py`: `reviewer_model` (:149) and `prepare_command` (:178) call `config.repo_value` (`muster/config.py` :179) in place of their own loop. Keep each docstring. Every case of test (c) keeps its result; where `repo_value` cannot give a function's result for a case, leave that function as it is and say so in the commit message.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_branch.py tests/test_roles.py tests/test_role_runs.py`

## Task 6
**Three small faults of launch and merge**

**Exists because:** a launch on a branch that already has a Sandboxed run, with no network, says it cannot push, not that the run exists (#265 e); when completing a run after its merge fails, only a log line says so and the run stays blocked with no word to the human (#265 f); the fresh request that follows a refused Send back on a run with no agent offers Send back again, so each refusal makes another request that will be refused (#265 h).

**Model:** sonnet

**Files:** `muster/adhoc.py`, `muster/decisions.py`, `tests/test_runs.py`, `tests/test_decisions.py`.

**Steps, test first:**

1. Tests: (a) `tests/test_runs.py` (the "already has run" test is near :579; the helper `launch(clone)` is at :413): launch a second run on a branch that a Sandboxed run holds, with `publish.can_push` patched to raise `core.CommandError("network")`: the error says "already has run", and the fake was not called. (b) `tests/test_decisions.py`: make `adhoc.complete` raise `core.CommandError("x")` inside `complete_skipped` after a merge: `states.record(card)["problems"]` holds one row of kind `failing` whose text names the merge and the error; the merge is still recorded as merged. (c) `tests/test_decisions.py` near :367 (a typed reply to a skipped pipeline's request is refused with a fresh request): in the fresh request, `"send-back"` is not in `actions`, no label of `choices[0]` and no option of `questions[0]` starts with "Send back", and `hints` has as many lines as `actions` and none starts `"• Send back"`. If (c) passes before any change (`recommend` at :1102 already leaves send-back out of a skipped pipeline's request), write no code for step 4, keep the test, and report that.
2. `adhoc.launch_run` (:801): under `launch.lock` (:964-987) the last `raise` says `already has run {held} (...)`. Before the first of the calls `intake.issue_data` (:892) and `publish.can_push` (:897), add: `held = branch_holder(repo, branch)`, and when `held and not track.is_ours(runs.load(held))` raise the same `LaunchError` as that last `raise` (take its text into one small function both use). A Full access holder is not refused here: the loop under the lock may retire it. The check under the lock stays: it is the one that decides. If `repo` or `branch` is not known yet at that line, stop and report.
3. `decisions.complete_skipped` (:1668): in the `except`, after the log line, `states.failed(req["run_card"], "complete after merge", <the caught error>, "the pull request is merged; look at the run, then archive it", tries=1)`. Read `states.failed` (`muster/states.py` :877): with `tries=1` the first failure writes the `failing` row.
4. `decisions.fresh_request` (:1684), only when step 1 (c) failed: after `fields` is built, when `skipped_pipeline(req["run_card"])` is true and `"send-back"` is in `fields.get("actions", [])`: `i = fields["actions"].index("send-back")`; build new lists without index `i` for `actions`, for each list of `choices`, and for `hints` when it is there with the same length (`recommend` builds the three in one order, :1100-1139); when `recommended` is `"send-back"`, it becomes the first action left. Do it before the `reruled` call, and read `reruled` and `make_request` for how `questions` gets its options: when they come from `choices`, nothing more is needed; when `questions` holds its own copy, drop the option with the removed label there too. Change no list of `req` in place.

**Verify:** `bash scripts/test-engine.sh tests/test_runs.py tests/test_decisions.py tests/test_moves_requests.py`

## Task 7
**The manual says the new rule**

**Exists because:** `docs/muster/reference.md` tells the human that a recheck "reports anything outside the fix only when it is a p1" and says nothing of notes, of a plan that goes on at its limit, or that a hand edit of a draft pull request's description is replaced (#265 d).

**Model:** sonnet

**Files:** `docs/muster/reference.md`.

**Steps:**

1. Read `BLOCKS`, `blocking`, `notes_of`, `review_kind`, `RECHECK_RULE`, `plan_review_step`, `review_step`, `_carried` and `begin` in `engine/muster/pipeline.py` as they are after Task 3. Find the passages by their text (at commit 6b9ea1e4: the plan review and its rounds at :193-198 and :247-253; grep "only when it is a p1" and "checklist" for the others). Rewrite them so that they say: what blocks at each kind of review, as one short table from `BLOCKS` (name `pipeline.BLOCKS` in `engine/muster/pipeline.py` as the one copy); a recheck sends work back for an earlier finding that is not fixed and for a new p1, and passes a new p2 or p3 on as a note; where a note goes (a plan's p2: to each task's coder and first reviewer, and the plan review's comment; a task's: to the task's comment, and a p2 to that task's later coder and to the branch reviewers); a note that the next reviewer does not report again is closed; a plan at its round limit with no p1 open goes on with its open findings carried to the tasks; a task at its round limit with no p1 open files them in an issue, as before. Add one sentence where the draft pull request's checklist is described: muster writes the description again at each task, so a hand edit of it is replaced; put notes in a comment.
2. `bash hooks/glossary.test.sh docs/muster/reference.md` passes.

**Verify:** `grep -q "pipeline.BLOCKS" docs/muster/reference.md && grep -q "a hand edit" docs/muster/reference.md && bash hooks/glossary.test.sh docs/muster/reference.md`

## Not in this plan

- Section 2 of the design (state names, Record it and Dismiss it, the check for conflict and debugger runs, the hold): its own plan.
- #265's "may ping the human twice": it cannot happen since the cards went (`docs/decisions/2026-12-12-one-run-record-no-cards.md`).
- Only p1 blocks a first plan review: cut by the design.

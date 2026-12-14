# Facts in fields, pull request 2: problems and the pipeline record

**Design:** `docs/decisions/2026-12-13-facts-in-fields.md`

**Goal:** the engine reads no fact from words it wrote for a person, for a run's problems and for its steps record. A problem row always keeps `key`, and a `failing` row keeps `what`; `states.failed`, `states.problem`, `states.clear` and the told key find a row by its kind with `what` or `key`, never by its text. The steps record (run.json's `"pipeline_state"`) keeps `note_by` beside `note` (the invisible mark `BY_ORCH` goes) and `choice` beside `decision`; a finding in `findings.jsonl` keeps `lens`; a held question keeps `again` beside `own_pick`. Each field is saved in the same write as its words, and the words are made from it. Old records get the fields once, from the engine itself, in a step with its own marker. This plan covers only item 4 of the design's "Chosen approach" (pull request 2), under the rule of items 1 and 2. Pull request 1 (#586, commit faaed794) is merged: its code is the pattern here.

**Branch:** `feat/facts-in-fields-2`

**Whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/contract.test.js && bash hooks/glossary.test.sh`

Paths are from the worktree root. Run every command from there. Never run pytest from the repository root: the engine suite is `bash scripts/test-engine.sh [pytest arguments]` (it needs `engine/.venv`: `cd engine && uv sync`). Each quoted old text below matches exactly once in its file at the start of its task (the line numbers are those at `main`; an earlier task can move them, so find each by its text). The tasks are in dependency order: run them in order. Every edit and every Verify command of this plan was run, in order, on a copy of the engine at `main`: each Verify failed before its task and passed after it, the whole engine suite passed after Task 6, and `ruff check muster tests` was clean.

## The names (every task repeats the ones it needs)

The module that owns a record owns its facts (design item 2): one function saves each field and makes the words from it, and one reads it.

| Fact | Owner | Saves the field and makes the words | Reads it |
|---|---|---|---|
| a problem row's `key` (every row) and `what` (a `failing` row: the outside command, or `move`; a refused row of `outside()`: `OUTSIDE_ROW`) | `engine/muster/states.py` | `problem(card, kind, text, redo=None, key=None, what=None)` (`failed` and `finish` call it) | `same(p, kind, what=None, key=None)`, used by `problem` and `clear(card, kind, what=None, key=None)` |
| `note_by` (`orchestrator` or `human`) beside the steps record's `note` | `engine/muster/pipeline.py` | `retry` | `note_by(state)`; the briefs take it as `by` |
| `choice` (`retry`, `skip`, `stop`, `fix`, `leave`, `roll-back`, `note`) beside `decision` | `engine/muster/pipeline.py` | `answer` (with `choice_of(run, state, value)`, the one reader of an answer's words, which are input) and `stop`; option labels are made from `LABELS` | `chosen(state)` |
| a finding's `lens` in `findings.jsonl` | `engine/muster/pipeline.py` | `lens_findings` (the summary's `[name] ` is made from it) | `lens_of(finding)` |
| a held question's `again` beside `own_pick` | `engine/muster/decisions.py` (the request), written through `decisions.asked(..., again=...)` by `pipeline.stop` | `pipeline.stop` | `decisions.hand_up`, which passes it to `orchestrator.lines(..., again=...)` |

The one-time step: `decisions.carry_facts_2()`, marker `decisions.FACTS_CARRIED_2 = "facts-carried-2"`, called by `runs.flush` right after `decisions.carry_facts()`. The code that reads the old words: `states.old_problem`, `pipeline.old_steps` (with `pipeline.OLD_BY_ORCH`), `pipeline.old_findings`, `decisions.old_question` and `decisions.old_move_2`. Issue #585 deletes them with `carry_facts`.

`tests/test_facts_owned.py` holds the keys whose names no other record uses: `note_by` and `lens` are free (`grep -rn '"note_by"\|"lens"' engine/muster` prints nothing at `main`). `choice` (each `orchestrator.jsonl` line, `pipeline.py` :327, :2370), `again` (`decisions.py` :332, `adhoc.py` :262), `what` (`intake.py` :301) and `key` are used by other records, so review checks those by eye.

## Patterns and records followed

- Pull request 1 (#586): `decisions.carry_facts`, `old_request`, `old_move`, `old_reading` (`engine/muster/decisions.py` :557-:675) and `engine/tests/test_carry_facts.py` are the pattern of the one-time step and its tests; `engine/tests/test_facts_owned.py` and `engine/tests/test_state_walk_words.py` are the guard and the walk this plan extends.
- `docs/learnings.md` :990-:995 (PR #586): a loop over saved records catches `KeyError` from the write too, and its test has a record that parses with no keys (:992); where no walk reaches a reader, count the readers in the source (:993); grep the writers of every saved move's args (:994); run the proof on copied real records and read its log too, and read a run's state through `states.stored` (:995).
- The design's "Deviations" section: `carry_facts` also rewrites a move cut off before the update (`old_move`); the gap before the first flush has more effects than the design named, so the pull request body says what to do.
- `engine/muster/states.py` `keep`, `write_state` and `save_record`: every write of run.json's `state` and `problems` happens under `states.lock(card)`; `carry_facts_2` writes the same way.
- `docs/decisions/2026-12-12-one-run-record-no-cards.md`: no fact has a second copy, and old records stay readable (here: they are made readable once, by the engine).

## Where the live code did not match the design's words

- The design's line numbers are from before pull request 1. Every place is cited here at `main` (faaed794).
- The design says the readers find a row "by `kind` with `what` or `key`". The live code finds three more kinds of rows by their words: `outside()` clears its refused rows by the words "outside muster" (`states.py` :996, :1007), and `finish` clears a move's failing row by its first word `move ` and every gh row at a run's end by `gh ` (:771, :773). Chosen: a move's failing row keeps `what: "move"`, a refused row of `outside()` keeps `what: OUTSIDE_ROW` (`"pull request"`), and at a run's end `finish` clears each failing row whose `what` starts with `gh ` (the same test on the same name that it already makes on the keys of `tries`, :774).
- `notify` (:584-:586) compared a differs row's text with the new text to replace the row. Chosen: `problem` itself keeps one row per key and replaces its text in place (as `failed` already did, :826-:830), so `notify` no longer reads the text. The row keeps the `at` of its first record; before, a changed differs row got a new `at`. Two refused rows of `outside()` (a newer pull request, then a closed one) are now one row, its text replaced; a quiet row of a new quiet spell keeps its row too. One thing changes for the person: when `outside()` says a second, different thing of the same pull request, the row's text changes and the person is not told again (before, the new text was a new row with a new key, and it was told). Accepted: the row in Home shows the new text, and both texts end with the same thing to do (archive the run, or reopen the pull request).
- `again` is a key of a request's question, as `own_pick` is (`decisions.asked` :63, `decisions.hand_up` :74), not of the steps record: so `decisions.py` reads it, and `pipeline.stop` passes it through `decisions.asked` without naming the key.
- `orchestrator.lines` still removes muster's own pick paragraph by its exact words (`body.endswith("\n\n" + own)`, `orchestrator.py` :65): that is the swap of an exact text muster made, as `decisions.advised` swaps its lead after pull request 1, and no fact is read from it. Only `AGAIN in own` (:67) is a fact read from words, and it goes.
- `choice`: the labels of a Pipeline and a Root cause question are made from one table, `pipeline.LABELS`; `orchestrator.PIPELINE` and `orchestrator.TABLE` (`orchestrator.py` :9-:15) still hold the same labels as the words the run's orchestrator may answer with (input, matched by `pipeline.read_answer`). `orchestrator.py` imports nothing, so it cannot read `LABELS`. A change of a label in `LABELS` alone makes the orchestrator's answer fall to the human, never a wrong move.
- `choice` is not cleared by `answered()`: its patch (`pipeline.py` :2212) keeps its shape, so no saved move changes shape for it. `choice` is only read while `decision` is set, and every writer of `decision` writes `choice` in the same update (`answer`, `stop`).

## Saved args (decision 5) and `muster status --json` (decision 6)

What a cut-off move (run.json `state.next.args`, replayed by `states.finish`) can hold, from a grep of every writer:
- `clear`'s `part` and `start`: `clear` is no effect (`effects.py` registers `set_blocked`, `end_request`, `make_request`, `post_review`, `end_reviews`, `note_merged`, `merge_request`, `open_wait`, `close_wait`, `touch`, `save_step`, `close_sessions`), so no saved args hold them.
- A problem row: no effect writes one; `finish` writes them directly. A `lost` row's `redo` holds args, not the other way, and a lost row is only made for a `once` effect: none exists (`grep -rn 'effect("once")' engine/muster` prints nothing).
- The steps record: yes. `pipeline.move` (`pipeline.py` :1005-:1015) saves every key of the steps record a step changed into `args["patch"]` for `save_step`, so a patch can hold `note` (with the old mark) and `decision`. `decisions.old_move_2` adds `note_by` and `choice` there through `pipeline.old_steps`.
- A request: `pipeline.stop`'s `make_request` (`pipeline.py` :1982-:1986) saves the question with `own_pick` in `args["request"]`. `old_move_2` adds `again` there through `old_question`.
- `findings.jsonl` is in no args.

`muster status --json`: the top-level `problems` list prints only `card`, `kind`, `text` and `at` of each row (`status.run_problems`, `status.py` :165-:166), so the new keys never reach it; Home reads only that list (`herdr/mods/forge/model.js` :221). Each run's own `problems` is printed whole (`status.py` :193): Task 1 leaves `what` out of it, so its keys stay `kind`, `text`, `at`, `redo` and `key`, the keys a row could already have (`key` was already printed on the rows that had one; now every row has it). The fixtures in `engine/tests/contract/status/` hold empty `problems` lists for each run, so `node --test herdr/mods/forge/contract.test.js` is unchanged. Each open request's questions are printed whole too (`inbox.py` :41), so a held Pipeline question now prints `again` beside `own_pick`; Home reads only `text`, `multi` and `options` of a question (`herdr/mods/forge/model.js` :214), and the fixtures hold no such question. Nothing under `herdr/`, `home/`, `hooks/` or `skills/` changes.

## Task 1

**A problem row keeps its key, and a failing row its what**

**Exists because:** `states.failed`, `states.worked`, `states.clear`, `states.finish`, `states.outside` and `states.notify` find a problem row by its text (`p["text"].startswith(f"{what} ")`, `part in p["text"]`, `p["text"] != text`), so a change of wording, or a command whose name starts with another's ("gh tick" and "gh tick two"), clears or keeps the wrong row.

**Model:** sonnet

**Files:** `engine/muster/states.py`, `engine/muster/status.py`; tests `engine/tests/test_tries.py`, `engine/tests/test_move.py`, `engine/tests/test_outside.py`, `engine/tests/test_facts_owned.py`, `engine/tests/test_state_walk_words.py`. The tests that build a problem row by hand (`test_status.py` :569, `test_tries.py` `run_json`) only read what status prints of it, so they stay as they are.

**Interfaces:** gives `states.same(p, kind, what=None, key=None)`, `states.problem(card, kind, text, redo=None, key=None, what=None)` (every row it saves has `key`: the `key` given, else `f"problem:{kind}:{what or text}"`; with `what` the row also keeps `what`), `states.clear(card, kind, what=None, key=None)` (the `part` and `start` arguments are gone; no caller outside `states.py` passed them: `adhoc.py` :1150, :1151, :1167, `runs.py` :217 and `inbox.py` :360 pass only the kind), and `states.OUTSIDE_ROW = "pull request"`. Task 6 reads old rows into this shape. In `engine/tests/test_facts_owned.py` it starts `WORDS_READ`, which Tasks 2, 3 and 5 extend; in `engine/tests/test_state_walk_words.py` it imports `muster.states`, which Task 4 uses.

### Step 1: the failing tests

In `engine/tests/test_tries.py` (line 55 at `main`), replace:

```python
    key = f"problem:failing:{failing()[0]['text']}"
```

with:

```python
    key = failing()[0]["key"]
    assert key == "problem:failing:gh tick"  # made from its what: a new error text changes the text, never the key
```

In `engine/tests/test_tries.py` (line 180 at `main`), replace:

```python
def test_a_gh_row_ends_with_the_run(run):
    fail(5)
    assert len(failing()) == 1
    assert states.move(CARD, "gone", {}, ()) is True
    assert failing() == [] and "gh tick" not in (runs.load(CARD).get("tries") or {})
```

with:

```python
def test_a_gh_row_ends_with_the_run(run):
    fail(5)
    assert len(failing()) == 1
    assert states.move(CARD, "gone", {}, ()) is True
    assert failing() == [] and "gh tick" not in (runs.load(CARD).get("tries") or {})


def test_every_row_keeps_a_key_and_a_failing_row_its_what(run):
    states.problem(CARD, "refused", "x")
    fail(1, tries=1)
    rows = {p["kind"]: p for p in states.record(CARD)["problems"]}
    assert rows["refused"]["key"] == "problem:refused:x" and "what" not in rows["refused"]
    assert rows["failing"]["what"] == "gh tick" and rows["failing"]["key"] == "problem:failing:gh tick"
    assert states.told(CARD) == {"problem:refused:x", "problem:failing:gh tick"}


def test_a_row_is_found_by_its_what_never_by_its_text(run):
    """The text of "gh tick two"'s row starts with "gh tick ": a reading of the words took it for "gh tick"'s."""
    fail(1, what="gh tick", tries=1)
    fail(1, what="gh tick two", tries=1)
    states.worked(CARD, "gh tick")
    assert [p["what"] for p in failing()] == ["gh tick two"]


def test_clear_finds_rows_by_what_or_key(run):
    fail(1, what="gh tick", tries=1)
    fail(1, what="gh ready", tries=1)
    states.problem(CARD, "orphan", "gone", key="state:X:orphan")
    states.clear(CARD, "failing", what="gh ready")
    assert [p["what"] for p in failing()] == ["gh tick"]
    states.clear(CARD, "orphan", key="state:Y:orphan")
    assert [p["kind"] for p in states.record(CARD)["problems"]] == ["failing", "orphan"]
    states.clear(CARD, "orphan", key="state:X:orphan")
    assert [p["kind"] for p in states.record(CARD)["problems"]] == ["failing"]
    assert states.told(CARD) == {"problem:failing:gh tick"}


def test_the_same_key_keeps_one_row_with_the_newer_text(run):
    states.problem(CARD, "differs", "stored asking", key="state:X:differs")
    states.problem(CARD, "differs", "stored working", key="state:X:differs")
    [row] = [p for p in states.record(CARD)["problems"] if p["kind"] == "differs"]
    assert row["text"] == "stored working" and states.told(CARD) == {"state:X:differs"}
```

In `engine/tests/test_move.py` (line 226 at `main`), replace:

```python
    [row] = got["runs"]
    assert [q["kind"] for q in row["problems"]] == ["refused"]
```

with:

```python
    [row] = got["runs"]
    assert [q["kind"] for q in row["problems"]] == ["refused"]


def test_status_prints_a_runs_rows_without_what(standalone_home):
    config.load_file()
    from tests.test_status import adhoc_run

    adhoc_run(CARD, role="coder")
    with steps.lock(CARD):
        runs.save_key(CARD, "state", {"name": "launching", "since": 0, "count": 0, "next": None})
    states.failed(CARD, "gh tick", "boom", "do x", tries=1)
    assert [p["what"] for p in runs.load(CARD)["problems"]] == ["gh tick"]  # saved
    [row] = status.snapshot()["runs"]
    assert [sorted(p) for p in row["problems"]] == [["at", "key", "kind", "text"]]  # what is not printed
```

In `engine/tests/test_outside.py` (line 39 at `main`), replace:

```python
    refused = [p for p in runs.load(card)["problems"] if p["kind"] == "refused"]
    assert [p["text"] for p in refused] == [
```

with:

```python
    refused = [p for p in runs.load(card)["problems"] if p["kind"] == "refused"]
    assert [p["what"] for p in refused] == [states.OUTSIDE_ROW]  # clear() finds it by its what, not its words
    assert [p["text"] for p in refused] == [
```

In `engine/tests/test_facts_owned.py` (line 49 at `main`), replace:

```python
def test_no_other_code_reads_a_questions_header():
    found = {path.relative_to(ROOT).as_posix(): len(HEADER_READ.findall(path.read_text()))
             for path in sorted(ROOT.rglob("*.py"))}
    assert {name: n for name, n in found.items() if n} == HEADER_READERS
```

with:

```python
def test_no_other_code_reads_a_questions_header():
    found = {path.relative_to(ROOT).as_posix(): len(HEADER_READ.findall(path.read_text()))
             for path in sorted(ROOT.rglob("*.py"))}
    assert {name: n for name, n in found.items() if n} == HEADER_READERS


# Words for a person that the engine read as a fact, where no walk with other words reaches the reader: each pattern,
# with the files that may still name it. Those are only the one-time readers that issue #585 deletes.
WORDS_READ = {
    "a problem row's text": (re.compile(r"""\[["']text["']\]\.startswith|in p\[["']text["']\]"""), {}),  # what or key
}


@pytest.mark.parametrize("words", WORDS_READ)
def test_no_code_reads_these_words(words):
    pattern, allowed = WORDS_READ[words]
    found = {path.relative_to(ROOT).as_posix(): len(pattern.findall(path.read_text()))
             for path in sorted(ROOT.rglob("*.py"))}
    assert {name: n for name, n in found.items() if n} == allowed
```

In `engine/tests/test_state_walk_words.py` (line 12 at `main`), replace:

```python
import muster.sendback as sendback
from tests.test_state_walk import *
```

with:

```python
import muster.sendback as sendback
import muster.states as states
from tests.test_state_walk import *
```

In `engine/tests/test_state_walk_words.py` (line 28 at `main`), replace:

```python
    monkeypatch.setattr(orchestrator, "HANDED_UP", f"{OTHER}, handed up: ")
```

with:

```python
    monkeypatch.setattr(orchestrator, "HANDED_UP", f"{OTHER}, handed up: ")
    monkeypatch.setattr(states, "OUTSIDE", f"{OTHER}: outside")  # the words of a problem outside muster
```

The new tests fail before the implementation: `what` is no key of a row, `clear` takes no `what`, the source still reads a row's text, and `worked("gh tick")` clears the row of "gh tick two".

### Step 2: the implementation

In `engine/muster/states.py` (line 824 at `main`), replace:

```python
                found = record(card).get("problems") or []
                old = [p for p in found if p["kind"] == "failing" and p["text"].startswith(f"{what} ")]
                if not any(p["text"] == text for p in old):
                    if old:  # the same failure with a new error text: one row, the text replaced
                        save_record(card, "problems", [
                            {**p, "text": text, "key": p.get("key") or f"problem:failing:{p['text']}"} if p is old[0] else p
                            for p in found])
                    else:
                        problem(card, "failing", text)
```

with:

```python
                problem(card, "failing", text, what=what)  # found by its what: a new error text replaces the text
```

In `engine/muster/states.py` (line 853 at `main`), replace:

```python
        if what not in (rec.get("tries") or {}) and not any(
                p["kind"] == "failing" and p["text"].startswith(f"{what} ") for p in rec.get("problems") or []):
            return
```

with:

```python
        if what not in (rec.get("tries") or {}) and not any(
                p["kind"] == "failing" and p.get("what") == what for p in rec.get("problems") or []):
            return
```

In `engine/muster/states.py` (line 860 at `main`), replace:

```python
            clear(card, "failing", start=f"{what} ")
```

with:

```python
            clear(card, "failing", what=what)
```

In `engine/muster/states.py` (line 868 at `main`), replace:

```python
def problem(card, kind, text, redo=None, key=None):
    """Record a run problem once in run.json's problems, and its key in told() (status reads both, #392). Never raises
    after the record."""
    assert kind in PROBLEMS, kind
    with lock(card):
        found = record(card).get("problems") or []
        k = key or f"problem:{kind}:{text}"
        mine = next((p for p in found if p["kind"] == kind and p["text"] == text), None)
        if mine is None:
            save_record(card, "problems", [*found, {"kind": kind, "text": text, "at": time.time(),
                                                    **({"redo": redo} if redo else {}), **({"key": key} if key else {})}])
        elif (mine.get("key") or k) in told(card):
            return  # recorded and told; the key of a recorded row that could not be written is written again
```

with:

```python
def same(p, kind, what=None, key=None):
    """Whether the problem row p is of kind and, for each one given, has this what and this key. A row is never found by
    its text: those are words for a person (docs/decisions/2026-12-13-facts-in-fields.md)."""
    return p["kind"] == kind and (what is None or p.get("what") == what) and (key is None or p.get("key") == key)


def problem(card, kind, text, redo=None, key=None, what=None):
    """Record a run problem once in run.json's problems, and its key in told() (status reads both, #392). Every row
    keeps its key: key, or one made from the kind and what or else the text. what: the outside command a failing row
    names (failed), "move" for a move's (finish), OUTSIDE_ROW for outside()'s. A row is found by its kind with its what,
    or else with its key: the same problem keeps one row, its text replaced in place. Never raises after the record."""
    assert kind in PROBLEMS, kind
    with lock(card):
        found = record(card).get("problems") or []
        k = key or f"problem:{kind}:{what or text}"
        mine = next((p for p in found if same(p, kind, what, None if what else k)), None)
        if mine is None:
            save_record(card, "problems", [*found, {"kind": kind, "text": text, "at": time.time(), "key": k,
                                                    **({"what": what} if what else {}),
                                                    **({"redo": redo} if redo else {})}])
        else:
            if mine["text"] != text:  # the same problem, said anew: one row
                save_record(card, "problems", [{**p, "text": text} if p is mine else p for p in found])
            k = mine.get("key", k)
            if k in told(card):
                return  # recorded and told; the key of a recorded row that could not be written is written again
```

In `engine/muster/states.py` (line 895 at `main`), replace:

```python
def clear(card, kind, part="", start=""):
    """Remove the run problems of one kind (whose text holds part), and their keys from told(): the same problem
    again is told again (start: the text must also begin with it). A card with a run.json also loses the rows an earlier problems.json held."""
    from . import core, runs  # lazy: see told_path

    def drop(found):
        hit = [p for p in found if p["kind"] == kind and part in p["text"] and p["text"].startswith(start)]
        return hit, [p for p in found if p not in hit]
```

with:

```python
def clear(card, kind, what=None, key=None):
    """Remove the run problems of one kind (with this what, and this key, for each one given: same), and their keys
    from told(): the same problem again is told again. A run with a run.json also loses the rows an earlier
    problems.json held."""
    from . import core, runs  # lazy: see told_path

    def drop(found):
        hit = [p for p in found if same(p, kind, what, key)]
        return hit, [p for p in found if p not in hit]
```

In `engine/muster/states.py` (line 920 at `main`), replace:

```python
        if gone := {p.get("key") or f"problem:{kind}:{p['text']}" for p in hit}:
```

with:

```python
        if gone := {p["key"] for p in hit if p.get("key")}:
```

In `engine/muster/states.py` (line 767 at `main`), replace:

```python
                    problem(card, "failing", f"move {pending['n']} to {pending['to']} failed {pending['tries']} times, last "
                                             f"{pending['error']}; muster recover {card} tries it again")
```

with:

```python
                    problem(card, "failing", f"move {pending['n']} to {pending['to']} failed {pending['tries']} times, last "
                                             f"{pending['error']}; muster recover {card} tries it again", what="move")
```

In `engine/muster/states.py` (line 771 at `main`), replace:

```python
        clear(card, "failing", start="move ")
        if next((s["actor"] for s in STATES if s["name"] == pending["to"]), "") is None:  # a run's end: no gh call will mend its rows
            clear(card, "failing", start="gh ")
```

with:

```python
        clear(card, "failing", what="move")
        if next((s["actor"] for s in STATES if s["name"] == pending["to"]), "") is None:  # a run's end: no gh call will mend its rows
            gh = {p.get("what") for p in record(card).get("problems") or [] if str(p.get("what")).startswith("gh ")}
            for what in sorted(gh):  # each gh command's failing row, found by its what
                clear(card, "failing", what=what)
```

In `engine/muster/states.py` (line 584 at `main`), replace:

```python
            text = f"{title}. {line}"
            if problem == "differs" and any(p["kind"] == problem and p["text"] != text for p in record(card).get("problems") or []):
                clear(card, problem)  # the stored name changed and the records still do not fit: one row, the newer
            return record_problem(card, problem, text, key=k)
```

with:

```python
            # the stored name changed and the records still do not fit: the row of the same key, its text replaced
            return record_problem(card, problem, f"{title}. {line}", key=k)
```

In `engine/muster/states.py` (line 950 at `main`), replace:

```python
OUTSIDE = "outside muster"  # in the text of each problem outside() records
```

with:

```python
OUTSIDE = "outside muster"  # words in the text of each problem outside() records
OUTSIDE_ROW = "pull request"  # the what of each refused row outside() records: clear() finds the rows by it
```

In `engine/muster/states.py` (line 996 at `main`), replace: It is in the file 2 times: replace every one (replace-all).

```python
clear(card, "refused", OUTSIDE)
```

with:

```python
clear(card, "refused", what=OUTSIDE_ROW)
```

In `engine/muster/states.py` (line 1002 at `main`), replace:

```python
            problem(card, "refused", f"pull request {newest['number']} {newest['state']} {OUTSIDE}: a newer pull request is "
                                     "on the branch; archive the run")
```

with:

```python
            problem(card, "refused", f"pull request {newest['number']} {newest['state']} {OUTSIDE}: a newer pull request is "
                                     "on the branch; archive the run", what=OUTSIDE_ROW)
```

In `engine/muster/states.py` (line 1005 at `main`), replace:

```python
            problem(card, "refused", f"pull request {number} CLOSED {OUTSIDE}: reopen the pull request or archive the run")
```

with:

```python
            problem(card, "refused", f"pull request {number} CLOSED {OUTSIDE}: reopen the pull request or archive the run",
                    what=OUTSIDE_ROW)
```

In `engine/muster/status.py` (line 193 at `main`), replace:

```python
            found.append({**entry(card, rec, file, now, waits, requests), "problems": rec.get("problems") or []})
```

with:

```python
            rows = [{k: v for k, v in p.items() if k != "what"} for p in rec.get("problems") or []]  # printed as before
            found.append({**entry(card, rec, file, now, waits, requests), "problems": rows})
```

Run the Verify command: every test passes. Run `(cd engine && uv run ruff check muster tests)` too.

**Verify:** `bash scripts/test-engine.sh tests/test_tries.py tests/test_move.py tests/test_outside.py tests/test_states.py tests/test_stored_state.py tests/test_quiet_run.py tests/test_status.py tests/test_fail_forever_walk.py tests/test_archive.py tests/test_facts_owned.py tests/test_state_walk_words.py -q`

## Task 2

**A finding keeps its lens**

**Exists because:** `pipeline.plan_notes` (`pipeline.py` :1196) tells a recheck from a full review by the words `"[recheck] "` at the start of a summary, words made for a person in the pull request comment.

**Model:** sonnet

**Files:** `engine/muster/pipeline.py`; tests `engine/tests/test_pipeline_loop.py`, `engine/tests/test_facts_owned.py`.

**Interfaces:** gives `pipeline.lens_of(finding)` (`finding.get("lens")`); `lens_findings` saves `"lens": name` on each finding, beside the summary `[name] ...` it already makes. Task 6 adds `lens` to older records of `findings.jsonl`. In `engine/tests/test_facts_owned.py` it turns `KEYS` into a dict of key to owner file, which Task 3 extends.

### Step 1: the failing tests

In `engine/tests/test_pipeline_loop.py` (line 843 at `main`), replace:

```python
    assert [f["summary"] for f in pipeline.round_findings(run(pipe), s, [["simplicity", ""]])] == ["[simplicity] finding p3"]
```

with:

```python
    lensed = pipeline.round_findings(run(pipe), s, [["simplicity", ""]])
    assert [(f["summary"], pipeline.lens_of(f)) for f in lensed] == [("[simplicity] finding p3", "simplicity")]
```

In `engine/tests/test_facts_owned.py` (line 12 at `main`), replace:

```python
KEYS = ("handed_up", "advised_by", "verdict")
```

with:

```python
KEYS = {"handed_up": "decisions.py", "advised_by": "decisions.py", "verdict": "decisions.py",
        "lens": "pipeline.py"}  # key: the file of the module that owns it
```

In `engine/tests/test_facts_owned.py` (line 1 at `main`), replace:

```python
"""The module that owns a record owns its facts (docs/decisions/2026-12-13-facts-in-fields.md, item 2). A key whose name
is its own is named in quotes only in decisions.py, where one function saves it and one reads it. OTHER_RECORDS counts
the places where another record has a key of the same name, so a new use fails."""
```

with:

```python
"""The module that owns a record owns its facts (docs/decisions/2026-12-13-facts-in-fields.md, item 2). A key whose name
is its own is named in quotes only in its owner (KEYS), where one function saves it and one reads it. OTHER_RECORDS
counts the places where another record has a key of the same name, so a new use fails."""
```

In `engine/tests/test_facts_owned.py` (line 33 at `main`), replace:

```python
@pytest.mark.parametrize("key", KEYS)
def test_only_decisions_names_the_key(key):
    got = named(key)
    assert "decisions.py" in got  # its owner saves and reads it
    assert {name: n for name, n in got.items() if name != "decisions.py"} == {
        name: n for (name, k), n in OTHER_RECORDS.items() if k == key}
```

with:

```python
@pytest.mark.parametrize("key", KEYS)
def test_only_the_owner_names_the_key(key):
    got = named(key)
    assert KEYS[key] in got  # its owner saves and reads it
    assert {name: n for name, n in got.items() if name != KEYS[key]} == {
        name: n for (name, k), n in OTHER_RECORDS.items() if k == key}
```

In `engine/tests/test_facts_owned.py` (text Task 1 added), replace:

```python
    "a problem row's text": (re.compile(r"""\[["']text["']\]\.startswith|in p\[["']text["']\]"""), {}),  # what or key
}
```

with:

```python
    "a problem row's text": (re.compile(r"""\[["']text["']\]\.startswith|in p\[["']text["']\]"""), {}),  # what or key
    "a lens in a summary": (re.compile(r"\[recheck\]"), {}),  # pipeline.lens_of
}
```

Run the Verify command: the `lens` key test and `test_round_findings_stops_or_keeps_and_returns_the_findings` fail (`lens_of` does not exist).

### Step 2: the implementation

In `engine/muster/pipeline.py` (line 1371 at `main`), replace:

```python
        found += [{**f, "severity": max(f["severity"], CAPPED.get(name, "p1")), "summary": f"[{name}] {f['summary']}"}
                  for f in some]
    return found, None
```

with:

```python
        found += [{**f, "severity": max(f["severity"], CAPPED.get(name, "p1")), "summary": f"[{name}] {f['summary']}",
                   "lens": name} for f in some]
    return found, None


def lens_of(finding):
    """The lens a finding was made through (lens_findings saves it with the summary that names it), or None."""
    return finding.get("lens")
```

In `engine/muster/pipeline.py` (line 1196 at `main`), replace:

```python
        if any(not f["summary"].startswith("[recheck] ") for f in kept["findings"]):  # the last full review
```

with:

```python
        if any(lens_of(f) != "recheck" for f in kept["findings"]):  # the last full review
```

In `engine/muster/pipeline.py` (line 1364 at `main`), replace:

```python
    """(every session's findings in lens order, each summary prefixed with its lens, None), or (None, why)."""
```

with:

```python
    """(every session's findings in lens order, each with its lens and a summary that names it, None), or (None, why)."""
```

Run the Verify command: every test passes. Run `(cd engine && uv run ruff check muster tests)` too.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_loop.py tests/test_plan_notes.py tests/test_pipeline_design.py tests/test_pipeline_unfixed.py tests/test_facts_owned.py -q`

## Task 3

**A note keeps who wrote it in note_by**

**Exists because:** `pipeline._note` (`pipeline.py` :134-:136) learns that the run's orchestrator wrote a note from an invisible first character (`BY_ORCH`, :117) inside the note's words.

**Model:** sonnet

**Files:** `engine/muster/pipeline.py`; tests `engine/tests/test_orchestrator_answer.py`, `engine/tests/test_facts_owned.py`.

**Interfaces:** gives `pipeline.note_by(state)` (`state.get("note_by")`: `"orchestrator"`, `"human"` or None) and a last argument `by=None` on `coder_brief`, `planner_brief`, `plan_review_brief`, `plan_recheck_brief`, `reviewer_brief`, `recheck_brief` and `branch_brief` (the tests that call them with a note and no `by`, `test_pipeline_design.py` :178, :186, `test_pipeline_recheck.py` :30, `test_pipeline_unfixed.py` :347, read the human's head, as before). `retry` saves `note_by` with `note`; `new_state` starts it at None. `pipeline.BY_ORCH` is deleted; Task 6 adds `pipeline.OLD_BY_ORCH` for the one-time step only.

### Step 1: the failing tests

In `engine/tests/test_orchestrator_answer.py` (line 74 at `main`), replace:

```python
    assert state(auto)["note"] == pipeline.BY_ORCH + "use the fixture in conftest"
```

with:

```python
    assert (state(auto)["note"], pipeline.note_by(state(auto))) == ("use the fixture in conftest", "orchestrator")
```

In `engine/tests/test_orchestrator_answer.py` (line 367 at `main`), replace:

```python
    brief = pipeline.coder_brief(state(auto)["tasks"][0], None, note)
```

with:

```python
    brief = pipeline.coder_brief(state(auto)["tasks"][0], None, note, pipeline.note_by(state(auto)))
```

In `engine/tests/test_orchestrator_answer.py` (line 386 at `main`), replace:

```python
def test_the_card_of_a_skip_the_orchestrator_chose_names_it(auto):
```

with:

```python
def test_a_brief_names_who_wrote_the_note_from_note_by():
    assert "## A note from the run's orchestrator\n\nx" in pipeline.coder_brief({"text": "T"}, None, "x", "orchestrator")
    assert "## A note from the human\n\nx" in pipeline.coder_brief({"text": "T"}, None, "x", "human")
    assert "## A note from the human\n\nx" in pipeline.coder_brief({"text": "T"}, None, "x")


def test_the_card_of_a_skip_the_orchestrator_chose_names_it(auto):
```

In `engine/tests/test_facts_owned.py` (text Task 2 added), replace:

```python
        "lens": "pipeline.py"}  # key: the file of the module that owns it
```

with:

```python
        "lens": "pipeline.py", "note_by": "pipeline.py"}  # key: the file of the module that owns it
```

In `engine/tests/test_facts_owned.py` (text Task 2 added), replace:

```python
    "a lens in a summary": (re.compile(r"\[recheck\]"), {}),  # pipeline.lens_of
}
```

with:

```python
    "a lens in a summary": (re.compile(r"\[recheck\]"), {}),  # pipeline.lens_of
    "the mark of a note": (re.compile(r"\\u2063|\u2063"), {}),  # pipeline.note_by
}
```

Run the Verify command: the new tests fail (`note_by` does not exist, `coder_brief` takes no fourth argument, the source still holds the mark).

### Step 2: the implementation

In `engine/muster/pipeline.py` (line 117 at `main`), replace:

```python
BY_ORCH = "\u2063"  # leads a note the run's orchestrator wrote (an invisible separator), so the briefs name it
WHO = "the run's orchestrator"
```

with:

```python
WHO = "the run's orchestrator"
```

In `engine/muster/pipeline.py` (line 134 at `main`), replace:

```python
def _note(head, note):
    """head and note, the head naming the run's orchestrator when it wrote the note."""
    return head.replace("the human", WHO) + note[1:] if note.startswith(BY_ORCH) else head + note
```

with:

```python
def _note(head, note, by=None):
    """head and note, the head naming the run's orchestrator when it wrote the note (by, the steps record's note_by)."""
    return (head.replace("the human", WHO) if by == "orchestrator" else head) + note


def note_by(state):
    """Who wrote the steps record's note: "orchestrator" (the run's orchestrator) or "human"; retry saves it with the
    note. None for a record with no note."""
    return state.get("note_by")
```

In `engine/muster/pipeline.py` (line 522 at `main`), replace:

```python
def coder_brief(task, feedback=None, note=None):
    return task["text"] + _must_fix("task", feedback) + (_note(_NOTE, note) if note else "")


def planner_brief(name, feedback=None, note=None):
    return (f"Write the implementation plan for the approved design `docs/decisions/{name}` to `docs/plans/{name}`. "
            "Build every requirement the design states; cut none." + _must_fix("plan", feedback)
            + (_note(_NOTE, note) if note else ""))


def plan_review_brief(lens, name, out, lens_text, note=None):
```

with:

```python
def coder_brief(task, feedback=None, note=None, by=None):
    return task["text"] + _must_fix("task", feedback) + (_note(_NOTE, note, by) if note else "")


def planner_brief(name, feedback=None, note=None, by=None):
    return (f"Write the implementation plan for the approved design `docs/decisions/{name}` to `docs/plans/{name}`. "
            "Build every requirement the design states; cut none." + _must_fix("plan", feedback)
            + (_note(_NOTE, note, by) if note else ""))


def plan_review_brief(lens, name, out, lens_text, note=None, by=None):
```

In `engine/muster/pipeline.py` (line 538 at `main`), replace:

```python
    return text + (_note(_NOTE, note) if note else "")


REVIEWED
```

with:

```python
    return text + (_note(_NOTE, note, by) if note else "")


REVIEWED
```

In `engine/muster/pipeline.py` (line 544 at `main`), replace:

```python
def plan_recheck_brief(name, feedback, reviewed, out, note=None):
```

with:

```python
def plan_recheck_brief(name, feedback, reviewed, out, note=None, by=None):
```

In `engine/muster/pipeline.py` (line 551 at `main`), replace:

```python
            + DATA_NOTE + "\n\n" + feedback + (_note(_NOTE, note) if note else ""))
```

with:

```python
            + DATA_NOTE + "\n\n" + feedback + (_note(_NOTE, note, by) if note else ""))
```

In `engine/muster/pipeline.py` (line 554 at `main`), replace:

```python
def reviewer_brief(task, base, out, lens_text, note=None):
```

with:

```python
def reviewer_brief(task, base, out, lens_text, note=None, by=None):
```

In `engine/muster/pipeline.py` (line 556 at `main`), replace:

```python
(_note(_RULING, note) + _RULING_HOLDS if note else "")
```

with:

```python
(_note(_RULING, note, by) + _RULING_HOLDS if note else "")
```

In `engine/muster/pipeline.py` (line 560 at `main`), replace:

```python
def recheck_brief(task, fix, out, lens_text, note=None):
```

with:

```python
def recheck_brief(task, fix, out, lens_text, note=None, by=None):
```

In `engine/muster/pipeline.py` (line 565 at `main`), replace:

```python
    return reviewer_brief({"text": text}, fix["base"], out, lens_text, note)
```

with:

```python
    return reviewer_brief({"text": text}, fix["base"], out, lens_text, note, by)
```

In `engine/muster/pipeline.py` (line 573 at `main`), replace:

```python
def branch_brief(lens, base, out, note=None, unfixed=()):
```

with:

```python
def branch_brief(lens, base, out, note=None, unfixed=(), by=None):
```

In `engine/muster/pipeline.py` (line 581 at `main`), replace:

```python
            f"Write your findings to `{out}`." + known + (_note(_NOTE, note) if note else ""))
```

with:

```python
            f"Write your findings to `{out}`." + known + (_note(_NOTE, note, by) if note else ""))
```

In `engine/muster/pipeline.py` (line 877 at `main`), replace:

```python
                          branch_brief(lens, run["base"], str(out), state["note"], unfixed_findings(state)),
```

with:

```python
                          branch_brief(lens, run["base"], str(out), state["note"], unfixed_findings(state), note_by(state)),
```

In `engine/muster/pipeline.py` (line 887 at `main`), replace:

```python
                                             str(out), state["note"]),
```

with:

```python
                                             str(out), state["note"], note_by(state)),
```

In `engine/muster/pipeline.py` (line 895 at `main`), replace:

```python
                          plan_review_brief(lens, state["design"], str(out), lens_text(run), state["note"]),
```

with:

```python
                          plan_review_brief(lens, state["design"], str(out), lens_text(run), state["note"], note_by(state)),
```

In `engine/muster/pipeline.py` (line 904 at `main`), replace:

```python
        start_session(run, state, "debugger", "opus", text + (_note(_NOTE, state["note"]) if state["note"] else ""),
```

with:

```python
        start_session(run, state, "debugger", "opus",
                      text + (_note(_NOTE, state["note"], note_by(state)) if state["note"] else ""),
```

In `engine/muster/pipeline.py` (line 908 at `main`), replace:

```python
        start_session(run, state, "planner", PLANNER_MODEL, planner_brief(state["design"], state["feedback"], state["note"]),
```

with:

```python
        start_session(run, state, "planner", PLANNER_MODEL,
                      planner_brief(state["design"], state["feedback"], state["note"], note_by(state)),
```

In `engine/muster/pipeline.py` (line 912 at `main`), replace:

```python
        start_session(run, state, "coder", task["model"], coder_brief(task, state["feedback"], state["note"]),
```

with:

```python
        start_session(run, state, "coder", task["model"], coder_brief(task, state["feedback"], state["note"], note_by(state)),
```

In `engine/muster/pipeline.py` (line 919 at `main`), replace:

```python
        text = (recheck_brief(task, again, str(out), lens_text(run), state["note"]) if again
                else reviewer_brief(task, task["base"], str(out), lens_text(run), state["note"]))
```

with:

```python
        text = (recheck_brief(task, again, str(out), lens_text(run), state["note"], note_by(state)) if again
                else reviewer_brief(task, task["base"], str(out), lens_text(run), state["note"], note_by(state)))
```

In `engine/muster/pipeline.py` (line 925 at `main`), replace:

```python
        start_session(run, state, "coder", FIX_MODEL, coder_brief({"text": FIX_TEXT}, state["feedback"], state["note"]),
```

with:

```python
        start_session(run, state, "coder", FIX_MODEL,
                      coder_brief({"text": FIX_TEXT}, state["feedback"], state["note"], note_by(state)),
```

In `engine/muster/pipeline.py` (line 932 at `main`), replace:

```python
                      reviewer_brief(task, state["rereview_base"], str(out), lens_text(run), state["note"]),
```

with:

```python
                      reviewer_brief(task, state["rereview_base"], str(out), lens_text(run), state["note"], note_by(state)),
```

In `engine/muster/pipeline.py` (line 671 at `main`), replace:

```python
            "note": None,
            "request": None,
```

with:

```python
            "note": None, "note_by": None,
            "request": None,
```

In `engine/muster/pipeline.py` (line 2180 at `main`), replace:

```python
        state["note"] = (BY_ORCH if state.get("by") == "orchestrator" else "") + adhoc.said(decision, 2000)
```

with:

```python
        state["note"] = adhoc.said(decision, 2000)
        state["note_by"] = "orchestrator" if state.get("by") == "orchestrator" else "human"  # saved with the note
```

Run the Verify command: every test passes. Run `(cd engine && uv run ruff check muster tests)` too.

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_answer.py tests/test_pipeline_design.py tests/test_pipeline_recheck.py tests/test_pipeline_unfixed.py tests/test_pipeline_loop.py tests/test_facts_owned.py -q`

## Task 4

**An answer keeps its choice**

**Exists because:** `pipeline.act`, `retry` and `fix_it` (`pipeline.py` :2082-:2083, :2179, :2199, :1730) learn what the human chose by reading the label of the tapped option again (`kind`, `root_kind`, `"roll back"`), so a change of a label's words turns a Stop into a Retry with a note.

**Model:** opus

**Files:** `engine/muster/pipeline.py`; tests `engine/tests/test_pipeline_bug.py`, `engine/tests/test_pipeline_loop.py`, `engine/tests/test_state_walk_words.py`. `test_pipeline_loop.py` :516, :681 and :704 save a steps record with `decision` alone, by hand: each now saves `choice` with it, as `answer` does (`grep -rn '"decision"\] = ' engine/tests` lists only those three and `test_release.py`, whose `decision` is a key of another record).

**Interfaces:** gives `pipeline.LABELS` (choice to label), `pipeline.ROOT_CHOICES = ("fix", "leave", "roll-back")` (it was the list of two labels; `pipeline.CHOICES` is deleted, and its one test reader, `test_pipeline_loop.py` :391-:392, reads `LABELS`), `pipeline.choice_of(run, state, value)` and `pipeline.chosen(state)` (`state["choice"]`). `answer` saves `choice` in the same update as `decision`; `stop` saves `choice="retry"` with its own Retry. `kind` and `root_kind` stay: they read typed words, which are input, and `choice_of` and `apply_answer` (the orchestrator's note, also input) call them. Task 6 calls `choice_of` to read old decisions.

`choice_of` keeps every reading `act` made: a label of a Root cause option is read only at the root-cause step, a label of a Pipeline option only at the others; typed words go through `kind` (a Pipeline step) or `root_kind` (the root-cause step) exactly as before; `roll-back` only for a run with a `deploy` (a run that looks into a failed release), else the words are a note, as `root_kind("Roll back")` gave. The walk with other words (`test_state_walk_words.py`) now replaces each label, and the walk's answer helper taps the new label, as a person taps what the request shows.

### Step 1: the failing tests

In `engine/tests/test_pipeline_bug.py` (line 457 at `main`), replace:

```python
def test_a_bug_run_with_no_deploy_stops_as_before(bug, monkeypatch):
    monkeypatch.setattr(release, "unfound", lambda d, why: pytest.fail("no release to tell"))
    p = bug
    settle(p)
    answer(p, "Stop")
    advance(p)
    assert state(p)["step"] == "stopped"
```

with:

```python
def test_a_bug_run_with_no_deploy_stops_as_before(bug, monkeypatch):
    monkeypatch.setattr(release, "unfound", lambda d, why: pytest.fail("no release to tell"))
    p = bug
    settle(p)
    answer(p, "Stop")
    advance(p)
    assert state(p)["step"] == "stopped"


@pytest.mark.parametrize("step, value, deploy, want", [
    ("coder", "Retry", None, "retry"), ("coder", "Skip", None, "skip"), ("coder", "Stop the pipeline", None, "stop"),
    ("coder", " stop ", None, "stop"), ("coder", "Retry.", None, "note"), ("coder", "Leave it", None, "note"),
    ("root-cause", "Fix it", None, "fix"), ("root-cause", "leave.", None, "leave"), ("root-cause", "Skip", None, "leave"),
    ("root-cause", "Roll back", None, "note"), ("root-cause", "Roll back", {"repo": "o/r"}, "roll-back"),
    ("root-cause", "rollback!", {"repo": "o/r"}, "roll-back"), ("root-cause", "use the cache", None, "note")])
def test_choice_of_reads_a_tapped_label_or_typed_words(step, value, deploy, want):
    assert pipeline.choice_of({"deploy": deploy}, {"step": step}, value) == want


def test_a_tapped_option_is_its_choice_whatever_its_words(monkeypatch):
    monkeypatch.setattr(pipeline, "LABELS", {k: f"Other words: {k}" for k in pipeline.LABELS})
    assert pipeline.choice_of({}, {"step": "coder"}, "Other words: stop") == "stop"
    assert pipeline.choice_of({}, {"step": "root-cause"}, "Other words: leave") == "leave"
    assert pipeline.choice_of({}, {"step": "coder"}, "Stop the pipeline") == "stop"  # typed words are still read


def test_the_steps_record_keeps_the_choice_of_the_answer(bug):
    asked(bug)
    answer(bug, "Leave it")
    advance(bug)
    assert state(bug)["choice"] == "leave" and state(bug)["step"] == "left"
```

In `engine/tests/test_pipeline_loop.py` (line 391 at `main`), replace:

```python
    assert req["held"] and req["status"] == "open" and req["choices"] == [pipeline.CHOICES]
    assert [o["label"] for o in req["questions"][0]["options"]] == pipeline.CHOICES
```

with:

```python
    labels = [pipeline.LABELS[c] for c in ("retry", "skip", "stop")]
    assert req["held"] and req["status"] == "open" and req["choices"] == [labels]
    assert [o["label"] for o in req["questions"][0]["options"]] == labels
```

In `engine/tests/test_pipeline_loop.py` (line 514 at `main`), replace:

```python
    decisions.transition(rid, ("answered",), "done", outcome="Retrying")
    s = state(pipe)
    s["decision"] = "Retry"
    steps.save(pipe["card"], s)
```

with:

```python
    decisions.transition(rid, ("answered",), "done", outcome="Retrying")
    s = state(pipe)
    s["decision"], s["choice"] = "Retry", "retry"  # answer saves both in one write
    steps.save(pipe["card"], s)
```

In `engine/tests/test_pipeline_loop.py` (line 681 at `main`), replace:

```python
    s["decision"] = "Retry"  # saved, then a crash before decisions.transition
```

with:

```python
    s["decision"], s["choice"] = "Retry", "retry"  # saved, then a crash before decisions.transition
```

In `engine/tests/test_pipeline_loop.py` (line 704 at `main`), replace:

```python
    s["decision"] = "Stop the pipeline"
    steps.save(pipe["card"], s)
```

with:

```python
    s["decision"], s["choice"] = "Stop the pipeline", "stop"
    steps.save(pipe["card"], s)
```

In `engine/tests/test_state_walk_words.py` (line 1 at `main`), replace:

```python
"""The state walk again, with other words: each outcome, header and hand-up line that muster writes for a person on a
request is replaced, and every walk must still end where the table says.
```

with:

```python
"""The state walk again, with other words: each outcome, header and hand-up line that muster writes for a person on a
request, each label of a Pipeline or Root cause choice, and the words of a problem outside muster are replaced, and
every walk must still end where the table says. A tap gives the label the request shows, so each walk's answer is
the new label.
```

In `engine/tests/test_state_walk_words.py` (text Task 1 added), replace:

```python
import muster.orchestrator as orchestrator
import muster.release as release
import muster.sendback as sendback
import muster.states as states
from tests.test_state_walk import *
```

with:

```python
import muster.orchestrator as orchestrator
import muster.pipeline as pipeline
import muster.release as release
import muster.sendback as sendback
import muster.states as states
import tests.test_state_walk as walk
from tests.test_state_walk import *
```

In `engine/tests/test_state_walk_words.py` (text Task 1 added), replace:

```python
    monkeypatch.setattr(states, "OUTSIDE", f"{OTHER}: outside")  # the words of a problem outside muster
```

with:

```python
    monkeypatch.setattr(states, "OUTSIDE", f"{OTHER}: outside")  # the words of a problem outside muster
    said = dict(pipeline.LABELS)  # a walk taps the label a person reads; it is now the other words
    monkeypatch.setattr(pipeline, "LABELS", {choice: f"{OTHER}: {choice}" for choice in said})
    tapped = {label: pipeline.LABELS[choice] for choice, label in said.items()}
    answer = walk.answer
    monkeypatch.setattr(walk, "answer", lambda p, value: answer(p, tapped.get(value, value)))
```

In `engine/tests/test_state_walk_words.py` (line 36 at `main`), replace:

```python
    assert release.question.__defaults__[0] is None  # the header is read at the call, so the new words reach it
```

with:

```python
    assert release.question.__defaults__[0] is None  # the header is read at the call, so the new words reach it
    assert pipeline.LABELS["stop"].startswith(OTHER) and states.OUTSIDE.startswith(OTHER)
    assert pipeline.choice_of({}, {"step": "coder"}, pipeline.LABELS["stop"]) == "stop"
```

Run the Verify command: the new tests fail (`LABELS` and `choice_of` do not exist), and every walk of `test_state_walk_words.py` errors in its fixture.

### Step 2: the implementation

In `engine/muster/pipeline.py` (line 57 at `main`), replace:

```python
CHOICES = ["Retry", "Skip", "Stop the pipeline"]
```

with:

```python
# Each choice of a Pipeline or Root cause question -> its option's label. Code reads the choice (choice_of, chosen); a
# person reads the label made from it.
LABELS = {"retry": "Retry", "skip": "Skip", "stop": "Stop the pipeline", "fix": "Fix it", "leave": "Leave it",
          "roll-back": "Roll back"}
```

In `engine/muster/pipeline.py` (line 74 at `main`), replace:

```python
ROOT_CHOICES = ["Fix it", "Leave it"]
```

with:

```python
ROOT_CHOICES = ("fix", "leave", "roll-back")  # the choices of a Root cause question; the others are a Pipeline question's
```

In `engine/muster/pipeline.py` (line 1665 at `main`), replace:

```python
            options = [{"label": "Roll back", "description": (
```

with:

```python
            options = [{"label": LABELS["roll-back"], "description": (
```

In `engine/muster/pipeline.py` (line 1669 at `main`), replace:

```python
            options += [{"label": "Fix it", "description": "Muster plans a fix from this cause, builds it and opens a "
```

with:

```python
            options += [{"label": LABELS["fix"], "description": "Muster plans a fix from this cause, builds it and opens a "
```

In `engine/muster/pipeline.py` (line 1672 at `main`), replace:

```python
                        {"label": "Leave it", "description": "End here. Nothing is built."}]
```

with:

```python
                        {"label": LABELS["leave"], "description": "End here. Nothing is built."}]
```

In `engine/muster/pipeline.py` (line 1679 at `main`), replace:

```python
                "choices": [(["Roll back"] if back else []) + ROOT_CHOICES], **released}}
```

with:

```python
                "choices": [[o["label"] for o in options]], **released}}
```

In `engine/muster/pipeline.py` (line 1957 at `main`), replace:

```python
            state.update(why=why, code=code, unpushed=unpushed, decision="Retry", retried=[*spent, mark])
```

with:

```python
            state.update(why=why, code=code, unpushed=unpushed, decision=LABELS["retry"], choice="retry",
                         retried=[*spent, mark])
```

In `engine/muster/pipeline.py` (line 1974 at `main`), replace:

```python
        options = [{"label": "Retry", "description": RETRY_SAYS},
                   {"label": "Skip",
```

with:

```python
        options = [{"label": LABELS["retry"], "description": RETRY_SAYS},
                   {"label": LABELS["skip"],
```

In `engine/muster/pipeline.py` (line 1978 at `main`), replace:

```python
                   {"label": "Stop the pipeline", "description": lands.stop_says(run, STOP_SAYS)}]
```

with:

```python
                   {"label": LABELS["stop"], "description": lands.stop_says(run, STOP_SAYS)}]
```

In `engine/muster/pipeline.py` (line 2024 at `main`), replace:

```python
    return {"choice": "Fix it" if asking["ask"] == "root-cause" else "Retry", "note": value, "reason": reason}
```

with:

```python
    return {"choice": LABELS["fix"] if asking["ask"] == "root-cause" else LABELS["retry"], "note": value, "reason": reason}
```

In `engine/muster/pipeline.py` (line 2067 at `main`), replace:

```python
    state.update(decision=values[0], by=req.get("answered_by"))
```

with:

```python
    state.update(decision=values[0], choice=choice_of(run, state, values[0]), by=req.get("answered_by"))
```

In `engine/muster/pipeline.py` (line 2075 at `main`), replace:

```python
    return {"skip": "skip", "stop": "stop", "stop the pipeline": "stop", "retry": "retry"}.get(word, "note")
```

with:

```python
    return {"skip": "skip", "stop": "stop", "stop the pipeline": "stop", "retry": "retry"}.get(word, "note")


def choice_of(run, state, value):
    """The choice an answer is, worked out once where the answer comes in (answer saves it beside decision): a tapped
    option by its label (LABELS), else the words typed in its place, read as kind and root_kind read them. note: typed
    words that are no choice, a retry or a fix with that note. roll-back only for a run that looks into a failed
    release, the only one that offers it: elsewhere the words are a note."""
    root = state["step"] == "root-cause"
    got = next((c for c, label in LABELS.items() if label == value and (c in ROOT_CHOICES) == root), None)
    if got is None:
        word = value.strip().lower().rstrip(".!? ")
        got = "roll-back" if root and word in ("roll back", "rollback") else root_kind(value) if root else kind(value)
    return "note" if got == "roll-back" and not run.get("deploy") else got


def chosen(state):
    """The choice of the answer the steps record holds (choice_of saved it with decision): a key of LABELS, or note."""
    return state["choice"]
```

In `engine/muster/pipeline.py` (line 2082 at `main`), replace:

```python
    word = root_kind(state["decision"]) if root else kind(state["decision"])
    if root and run.get("deploy") and state["decision"].strip().lower().rstrip(".!? ") in ("roll back", "rollback"):
        from . import release  # lazy: release imports adhoc
```

with:

```python
    word = chosen(state)
    if word == "roll-back":  # choice_of gives it only to a run that looks into a failed release
        from . import release  # lazy: release imports adhoc
```

In `engine/muster/pipeline.py` (line 2179 at `main`), replace:

```python
    if kind(decision) != "retry":
```

with:

```python
    if chosen(state) != "retry":
```

In `engine/muster/pipeline.py` (line 2199 at `main`), replace:

```python
    if kind(decision) == "retry" and step in ("coder", "branch-fix") and refused:
```

with:

```python
    if chosen(state) == "retry" and step in ("coder", "branch-fix") and refused:
```

In `engine/muster/pipeline.py` (line 1730 at `main`), replace:

```python
    note = adhoc.said(state["decision"], 2000) if root_kind(state["decision"]) == "note" else None
```

with:

```python
    note = adhoc.said(state["decision"], 2000) if chosen(state) == "note" else None
```

In `engine/muster/pipeline.py` (line 2404 at `main`), replace:

```python
    if note and ((asking["ask"] == "pipeline" and value == "Retry" and kind(note) == "note")
                 or (asking["ask"] == "root-cause" and value == "Fix it" and root_kind(note) == "note")):
```

with:

```python
    if note and ((asking["ask"] == "pipeline" and value == LABELS["retry"] and kind(note) == "note")
                 or (asking["ask"] == "root-cause" and value == LABELS["fix"] and root_kind(note) == "note")):
```

In `engine/muster/pipeline.py` (line 672 at `main`), replace:

```python
"code": None, "decision": None, "idle_since": None,
```

with:

```python
"code": None, "decision": None, "choice": None, "idle_since": None,
```

Run the Verify command: every test passes. Run `(cd engine && uv run ruff check muster tests)` too.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_bug.py tests/test_pipeline_loop.py tests/test_orchestrator_answer.py tests/test_orchestrator_hold.py tests/test_pipeline_no_waits.py tests/test_moves_pipeline.py tests/test_pipeline_questions.py tests/test_conflicts.py tests/test_state_walk.py tests/test_state_walk_words.py -q`

## Task 5

**A held question keeps again**

**Exists because:** `orchestrator.lines` (`orchestrator.py` :67) decides to keep the advice "it already failed again" by looking for its words in muster's own pick (`AGAIN in own`).

**Model:** sonnet

**Files:** `engine/muster/orchestrator.py`, `engine/muster/decisions.py`, `engine/muster/pipeline.py`; tests `engine/tests/test_orchestrator_answer.py`, `engine/tests/test_pipeline_questions.py`, `engine/tests/test_facts_owned.py`, `engine/tests/test_state_walk_words.py`.

**Interfaces:** `orchestrator.lines(why, answer=None, body=None, own=None, again=False)`; `pipeline.stop` saves `again` (True or False) on its question through `decisions.asked(..., again=again)`; `decisions.hand_up` passes `first.get("again")`. A Root cause question has no `again`. Task 6 adds `again: true` to older questions whose pick holds the advice.

### Step 1: the failing tests

In `engine/tests/test_orchestrator_answer.py` (line 396 at `main`), replace:

```python
    said = orchestrator.lines("why", {"lean": "Skip"}, f"Stopped.\n\n{agent}\n\n{own}", own)
    assert agent in said and own not in said
    assert "look at the agent's tab first" in said
```

with:

```python
    said = orchestrator.lines("why", {"lean": "Skip"}, f"Stopped.\n\n{agent}\n\n{own}", own, again=True)
    assert agent in said and own not in said
    assert "look at the agent's tab first" in said
    # the advice is kept by the question's again, never by the words of the pick
    assert "look at the agent's tab first" not in orchestrator.lines("why", {"lean": "Skip"}, f"Stopped.\n\n{own}", own)
```

In `engine/tests/test_pipeline_questions.py` (line 77 at `main`), replace:

```python
    text = text_of(pipe)
    assert "look at the agent's tab first" in text and "(muster already retried this step once)" in text
```

with:

```python
    text = text_of(pipe)
    assert "look at the agent's tab first" in text and "(muster already retried this step once)" in text
    assert requests(pipe)[0]["questions"][0]["again"] is True  # hand_up keeps the advice by it
```

In `engine/tests/test_facts_owned.py` (text Task 3 added), replace:

```python
    "the mark of a note": (re.compile(r"\\u2063|\u2063"), {}),  # pipeline.note_by
}
```

with:

```python
    "the mark of a note": (re.compile(r"\\u2063|\u2063"), {}),  # pipeline.note_by
    "the advice in a pick": (re.compile(r"\bAGAIN in\b"), {}),  # a question's again
}
```

In `engine/tests/test_state_walk_words.py` (text Task 1 added), replace:

```python
    monkeypatch.setattr(states, "OUTSIDE", f"{OTHER}: outside")  # the words of a problem outside muster
```

with:

```python
    monkeypatch.setattr(states, "OUTSIDE", f"{OTHER}: outside")  # the words of a problem outside muster
    monkeypatch.setattr(orchestrator, "AGAIN", f"{OTHER}: it failed again.")  # the advice in muster's own pick
```

Run the Verify command: the new asserts fail (`again` is no key of the question, `lines` takes no `again`, and the source still reads `AGAIN in`).

### Step 2: the implementation

In `engine/muster/orchestrator.py` (line 51 at `main`), replace:

```python
def lines(why, answer=None, body=None, own=None):
```

with:

```python
def lines(why, answer=None, body=None, own=None, again=False):
```

In `engine/muster/orchestrator.py` (line 56 at `main`), replace:

```python
    removed, since body also holds agents' text, shown whole."""
```

with:

```python
    removed, since body also holds agents' text, shown whole. again: the question keeps again (pipeline.stop saves it
    when the step already failed after its one fresh try): the advice of AGAIN is kept above the details."""
```

In `engine/muster/orchestrator.py` (line 67 at `main`), replace:

```python
            if AGAIN in own:  # advice, not only a pick: kept
```

with:

```python
            if again:  # advice, not only a pick: kept
```

In `engine/muster/decisions.py` (line 78 at `main`), replace:

```python
    text = orchestrator.lines(why, ans, first["text"], first.get("own_pick"))
```

with:

```python
    text = orchestrator.lines(why, ans, first["text"], first.get("own_pick"), first.get("again"))
```

In `engine/muster/decisions.py` (line 64 at `main`), replace:

```python
    """The ask of a request that muster makes, and its one question, whose header is made from the ask. more: other keys
    of the question (own_pick)."""
```

with:

```python
    """The ask of a request that muster makes, and its one question, whose header is made from the ask. more: other keys
    of the question (own_pick, and again, which hand_up reads)."""
```

In `engine/muster/pipeline.py` (line 1985 at `main`), replace:

```python
            **decisions.asked("pipeline", text, options, own_pick=pick),
```

with:

```python
            **decisions.asked("pipeline", text, options, own_pick=pick, again=again),
```

Run the Verify command: every test passes. Run `(cd engine && uv run ruff check muster tests)` too.

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_answer.py tests/test_pipeline_questions.py tests/test_orchestrator_hold.py tests/test_decisions.py tests/test_facts_owned.py tests/test_state_walk_words.py -q`

## Task 6

**Old records get the new fields once, from the engine**

**Exists because:** without it every record saved before the pull (problem rows, steps records, held questions, `findings.jsonl`, and a move cut off before the update) lacks the fields that Tasks 1 to 5 read, and no reader falls back to the words.

**Model:** opus

**Files:** `engine/muster/decisions.py`, `engine/muster/states.py`, `engine/muster/pipeline.py`, `engine/muster/runs.py`; tests `engine/tests/test_carry_facts.py`, `engine/tests/test_facts_owned.py`.

**Interfaces:** gives `decisions.FACTS_CARRIED_2`, `decisions.carry_facts_2()`, `decisions.old_question(req)`, `decisions.old_move_2(pending, run, steps)`, `states.old_problem(row)`, `pipeline.OLD_BY_ORCH`, `pipeline.old_steps(record, run, step=None)` and `pipeline.old_findings(text)`; `runs.flush` calls `carry_facts_2` right after `carry_facts`, before the loop over the runs. It uses `states.OUTSIDE_ROW` (Task 1), `pipeline.lens_of` (Task 2), `pipeline.note_by` (Task 3), `pipeline.choice_of` and `pipeline.chosen` (Task 4).

The step copies `carry_facts` (pull request 1) and has its own marker, `facts-carried-2`: machines already have `facts-carried`, and the step must run there too. It writes a key only into a record that lacks it (a key that is there, null too, is newer than the words); the one value it changes is a note led by the old mark, which loses the mark as it gets `note_by`. Each file is tried on its own: a request file, and in each run folder `problems.json`, `run.json` and `findings.jsonl`. A file that does not parse (`ValueError`, which includes a file that is not UTF-8, `TypeError`, `AttributeError`; for a request also `KeyError`, which `decisions.save` raises for a file with no status, learning :992) is logged in `<data dir>/logs/decisions.log` and skipped for good, and stops no other file. Only an `OSError` or a busy run lock (`launcher.LaunchFailure`) leaves the marker unwritten, so the next flush tries again. A run's state is read through `states.stored` (learning :995). `findings.jsonl` is rewritten under the run's lock (`keep` appends to it under that lock, from the flush) through a temporary file and a rename, so it is whole or not at all; its records are split as `plan_notes` splits them, and a record a full disk cut short is kept as it is. Only a plan review's findings get `lens` (the only ones `plan_notes` reads); a task review's summary is the agent's own words and gets none.

### Step 1: the failing tests

In `engine/tests/test_carry_facts.py` (line 5 at `main`), replace:

```python
from muster import config, core, decisions, launcher, orchestrator, runs, sendback, states
```

with:

```python
from muster import config, core, decisions, launcher, orchestrator, pipeline, runs, sendback, states
```

In `engine/tests/test_carry_facts.py` (line 182 at `main`), replace:

```python
    monkeypatch.setattr(decisions, "carry_facts", fails)
    runs.flush()
    assert calls == [1] and "carry of the facts kept in words: disk full" in runs.log_path().read_text()
```

with:

```python
    monkeypatch.setattr(decisions, "carry_facts", fails)
    runs.flush()
    assert calls == [1] and "carry of the facts kept in words: disk full" in runs.log_path().read_text()


# -- carry_facts_2: problem rows, held questions, steps records, moves cut off and findings.jsonl


def marker_2():
    return config.data_dir() / decisions.FACTS_CARRIED_2


def with_rows(run_id, rows):
    run_with(run_id)
    core.save_json(runs.run_dir(run_id) / "run.json", {**runs.load(run_id), "problems": rows})


def test_a_record_of_another_shape_is_left_as_it_is():
    """A string or a dict where a list is expected is not written back as a list of its parts, and a row with no kind
    gets no key."""
    assert decisions.old_question({"questions": "abc"}) == {}
    assert decisions.old_question({"questions": {"text": "x"}}) == {}
    assert pipeline.old_findings('{"at": 1, "step": "plan-review", "findings": "[a] x"}\n') is None
    assert states.old_problem({"text": "x", "at": 1}) == {}


OWN = f"Muster would pick Retry: {pipeline.retry_because('session', again=True)}"  # the pick of a second stop


def test_old_problem_rows_get_key_and_what():
    rows = [{"kind": "failing", "text": "gh tick keeps failing: boom; do x", "at": 1},
            {"kind": "failing", "text": "move 3 to working failed 5 times, last save_step: x keeps failing: y; muster "
                                        "recover t_1 tries it again", "at": 1},
            {"kind": "refused", "text": f"pull request 7 CLOSED {states.OUTSIDE}: reopen the pull request or archive "
                                        "the run", "at": 1},
            {"kind": "refused", "text": "launching > merged", "at": 1},
            {"kind": "quiet", "text": "working, but quiet", "at": 1, "key": "state:t_1:working:stuck"}]
    with_rows("t_1", rows)
    runs.run_dir("t_2").mkdir(parents=True)
    core.save_json(runs.run_dir("t_2") / "problems.json",
                   {"problems": [{"kind": "failing", "text": "gh ready keeps failing: x; y", "at": 1}]})
    decisions.carry_facts_2()
    assert [(p["key"], p.get("what")) for p in runs.load("t_1")["problems"]] == [
        (f"problem:failing:{rows[0]['text']}", "gh tick"), (f"problem:failing:{rows[1]['text']}", "move"),
        (f"problem:refused:{rows[2]['text']}", states.OUTSIDE_ROW), ("problem:refused:launching > merged", None),
        ("state:t_1:working:stuck", None)]
    [extra] = read(runs.run_dir("t_2") / "problems.json")["problems"]
    assert (extra["key"], extra["what"]) == ("problem:failing:gh ready keeps failing: x; y", "gh ready")
    assert marker_2().exists()
    states.worked("t_1", "gh tick")  # a carried row is found by its what
    assert [p.get("what") for p in runs.load("t_1")["problems"]][0] == "move"


def test_old_steps_records_get_note_by_and_choice():
    mark = pipeline.OLD_BY_ORCH
    records = {  # run id: (the old steps record, the keys the step adds or changes)
        "t_1": ({"step": "coder", "note": mark + "use the fixture", "decision": "Stop the pipeline"},
                {"note": "use the fixture", "note_by": "orchestrator", "choice": "stop"}),
        "t_2": ({"step": "coder", "note": "typed by a person", "decision": "Retry"}, {"note_by": "human", "choice": "retry"}),
        "t_3": ({"step": "root-cause", "note": None, "decision": "Leave it"}, {"choice": "leave"}),
        "t_4": ({"step": "root-cause", "decision": "rollback"}, {"choice": "note"}),  # no release: a note, as act read it
        "t_5": ({"step": "coder", "note": None, "decision": None}, {}),
        "t_6": ({"step": "coder", "note": mark + "x", "note_by": "human", "decision": "Skip", "choice": "retry"}, {}),
    }
    for run_id, (steps, _) in records.items():
        run_with(run_id)
        core.save_json(runs.run_dir(run_id) / "run.json", {**runs.load(run_id), "pipeline_state": steps})
    run_with("t_7")
    core.save_json(runs.run_dir("t_7") / "run.json", {**runs.load("t_7"), "deploy": {"repo": "o/r"},
                                                      "pipeline_state": {"step": "root-cause", "decision": "Roll back"}})
    decisions.carry_facts_2()
    for run_id, (steps, added) in records.items():
        assert runs.load(run_id)["pipeline_state"] == {**steps, **added}, run_id
    assert runs.load("t_7")["pipeline_state"]["choice"] == "roll-back"
    assert marker_2().exists()


def test_old_held_questions_get_again():
    plain = f"Muster would pick Retry: {pipeline.retry_because('session')}"
    a = old("a1", kind="question", status="open", held=True, questions=[{"text": OWN, "own_pick": OWN, "header": "Pipeline"}])
    b = old("b1", kind="question", status="open", held=True,
            questions=[{"text": plain, "own_pick": plain, "header": "Pipeline"}])
    c = old("c1", kind="question", status="done", held=True,
            questions=[{"text": OWN, "own_pick": OWN, "again": False, "header": "Pipeline"}])
    decisions.carry_facts_2()
    assert read(a)["questions"][0]["again"] is True
    assert "again" not in read(b)["questions"][0] and read(c)["questions"][0]["again"] is False


def test_a_move_cut_off_before_the_update_ends_with_note_by_choice_and_again():
    """A move saved in run.json with its effects not yet run: finish() replays its args, so they get the fields too."""
    request = {"kind": "question", "status": "open", "held": True, "ask": "pipeline", "wait": None,
               "questions": [{"text": f"Stopped.\n\n{OWN}", "own_pick": OWN, "header": "Pipeline", "multi": False,
                              "options": []}]}
    pending = {"to": "asking", "args": {"patch": {"note": pipeline.OLD_BY_ORCH + "use it", "decision": "Skip"},
                                        "request": request},
               "effects": ["save_step", "make_request"], "n": 2, "done": [], "tries": 0, "error": None}
    run_with("t_1", {"n": 1, "header": "Pipeline", "ask": "pipeline"})
    saved = {"name": "working", "since": 1, "count": 1, "next": pending}
    core.save_json(runs.run_dir("t_1") / "run.json", {**runs.load("t_1"), "state": saved})
    decisions.carry_facts_2()
    args = states.stored("t_1")["next"]["args"]
    assert args["patch"] == {"note": "use it", "note_by": "orchestrator", "decision": "Skip", "choice": "skip"}
    assert args["request"]["questions"][0]["again"] is True
    states.settle("t_1")
    assert states.stored("t_1")["next"] is None and pipeline.note_by(pipeline.load("t_1")) == "orchestrator"
    assert [r["questions"][0]["again"] for r in decisions.for_run_card("t_1", "question")] == [True]


def test_old_findings_get_their_lens_and_a_cut_record_is_kept():
    run_with("t_1")

    def line(step, *summaries):
        return json.dumps({"at": 1, "step": step, "task": None, "findings": [
            {"severity": "p3", "where": "x", "summary": s, "scenario": "y"} for s in summaries]})

    cut = line("plan-review", "[recheck] e")[:-5]  # a full disk cut it
    path = runs.run_dir("t_1") / "findings.jsonl"
    path.write_text("\n".join([line("plan-review", "[ambiguity] a", "[adversary] b"), line("plan-review", "[recheck] c"),
                                line("review", "[not a lens] d"), cut]))  # a task review: the agent's own words
    decisions.carry_facts_2()
    text = path.read_text()
    kept = [json.loads(x) for x in text.splitlines()[:3]]
    assert [[pipeline.lens_of(f) for f in k["findings"]] for k in kept] == [["ambiguity", "adversary"], ["recheck"], [None]]
    assert text.endswith("\n" + cut) and marker_2().exists()


def test_a_file_that_does_not_parse_is_logged_and_stops_no_other():
    with_rows("t_1", [{"kind": "refused", "text": "x", "at": 1}])
    (runs.run_dir("t_1") / "findings.jsonl").write_bytes(b"\xff\xfe")  # not UTF-8
    (runs.run_dir("t_1") / "problems.json").write_text("{oops")
    runs.run_dir("t_2").mkdir(parents=True)
    (runs.run_dir("t_2") / "run.json").write_text("[1, 2")
    decisions.root().mkdir(parents=True, exist_ok=True)
    (decisions.root() / "bad.json").write_text("{oops")
    (decisions.root() / "a-no-status.json").write_text(json.dumps({"kind": "question", "questions": [{"own_pick": OWN}]}))
    decisions.carry_facts_2()
    assert runs.load("t_1")["problems"][0]["key"] == "problem:refused:x"  # the bad files beside it did not stop it
    logged = core.log_path("decisions").read_text()
    for name in ("bad.json", "a-no-status.json", "t_1/findings.jsonl", "t_1/problems.json", "t_2/run.json"):
        assert f"carry_facts_2: {name}" in logged, name
    assert marker_2().exists()


def test_a_busy_run_leaves_no_second_marker(monkeypatch):
    with_rows("t_1", [{"kind": "refused", "text": "x", "at": 1}])

    def busy(run_id, wait=0):
        raise launcher.LaunchFailure("busy", "the run's lock is held")

    monkeypatch.setattr(states, "lock", busy)
    decisions.carry_facts_2()
    assert "key" not in runs.load("t_1")["problems"][0] and not marker_2().exists()


def test_it_runs_where_the_first_marker_is_and_a_second_run_changes_nothing():
    marker().parent.mkdir(parents=True, exist_ok=True)
    marker().write_text("")  # pull request 1's step ran on this machine already
    with_rows("t_1", [{"kind": "refused", "text": "x", "at": 1}])
    path = runs.run_dir("t_1") / "run.json"
    decisions.carry_facts_2()
    first = path.read_bytes()
    assert runs.load("t_1")["problems"][0]["key"] == "problem:refused:x"
    marker_2().unlink()
    decisions.carry_facts_2()  # with no marker it runs again, and every key is there: it writes nothing
    assert path.read_bytes() == first and marker_2().exists()


def test_the_flush_runs_the_second_step_and_its_failure_never_stops_the_flush(monkeypatch):
    calls = []

    def fails():
        calls.append(1)
        raise OSError("disk full")

    monkeypatch.setattr(decisions, "carry_facts_2", fails)
    runs.flush()
    assert calls == [1] and "carry of the facts kept in words, 2: disk full" in runs.log_path().read_text()
```

In `engine/tests/test_facts_owned.py` (text Tasks 3 and 5 added), replace:

```python
    "the mark of a note": (re.compile(r"\\u2063|\u2063"), {}),  # pipeline.note_by
    "the advice in a pick": (re.compile(r"\bAGAIN in\b"), {}),  # a question's again
}
```

with:

```python
    "the mark of a note": (re.compile(r"\\u2063|\u2063"), {"pipeline.py": 1}),  # pipeline.note_by; OLD_BY_ORCH
    "the advice in a pick": (re.compile(r"\bAGAIN in\b"), {"decisions.py": 1}),  # a question's again; old_question
}
```

Run the Verify command: the new tests fail (`carry_facts_2` does not exist), and so do the two counts of `test_facts_owned.py` that now allow the one-time readers.

### Step 2: the implementation

In `engine/muster/decisions.py` (line 557 at `main`), replace:

```python
# -- the one-time step: facts that older records kept only in words become fields (issue #585 deletes it) ---------
```

with:

```python
# -- the one-time steps: facts that older records kept only in words become fields. Issue #585 deletes them: carry_facts,
# old_request, old_move, old_reading, carry_facts_2, old_question, old_move_2, states.old_problem, pipeline.old_steps,
# pipeline.old_findings and pipeline.OLD_BY_ORCH ------------------------------------------------------------------
```

In `engine/muster/decisions.py` (line 673 at `main`), replace:

```python
        out["failed"] = result[len(OLD_FAILED[0]):-len(OLD_FAILED[1])] if named else None
    return out
```

with:

```python
        out["failed"] = result[len(OLD_FAILED[0]):-len(OLD_FAILED[1])] if named else None
    return out


FACTS_CARRIED_2 = "facts-carried-2"  # <data dir>/facts-carried-2: carry_facts_2() ran on every record


def carry_facts_2():
    """Once for a data dir, apart from carry_facts and its marker, which machines already have (pull request 2 of
    docs/decisions/2026-12-13-facts-in-fields.md): the facts of problem rows, held questions, steps records and
    findings that older records kept only in words are written as fields. This, old_question, old_move_2,
    states.old_problem, pipeline.old_steps and pipeline.old_findings are the only code that reads those words.

    The rules of carry_facts: a key is written only into a record that lacks it; the marker is written only when every
    record that can be read was done (an OSError or a busy run lock leaves none, and the next flush tries again); a
    file that does not parse is logged and skipped, holds nothing, and stops no other file. Requests (decisions/ and
    decisions/archive/): a held question's again (old_question). In each run's folder: the problem rows of
    problems.json and run.json, key and what (states.old_problem); run.json's steps record ("pipeline_state"), note_by
    and choice (pipeline.old_steps); a move that was cut off (run.json "state", next), the patch of the steps record
    and the request its args hold (old_move_2); findings.jsonl, each finding's lens (pipeline.old_findings)."""
    from . import pipeline, runs  # lazy: runs imports events, which imports this module; pipeline imports this one

    marker = config.data_dir() / FACTS_CARRIED_2
    if marker.exists():
        return
    done = True
    for path in [*sorted(root().glob("*.json")), *sorted((root() / "archive").glob("*.json"))]:
        try:
            with locked(path.stem):
                req = load(path.stem)
                more = old_question(req)
                if more:
                    save({**req, **more})
        except (ValueError, KeyError, TypeError, AttributeError) as caught:  # it does not parse, or is no request: skipped for good
            core.log("decisions", f"carry_facts_2: {path.name}: {caught}")
        except OSError as caught:
            core.log("decisions", f"carry_facts_2: {path.name}: {caught}")
            done = False
    folders = sorted(p for p in runs.runs_dir().iterdir() if p.is_dir()) if runs.runs_dir().is_dir() else []
    for folder in folders:
        card = folder.name
        extra, found = states.extra_path(card), folder / "findings.jsonl"
        for name in ("problems.json", "run.json", "findings.jsonl"):
            try:
                if name == "problems.json" and extra.is_file():
                    with states.lock(card):
                        got = json.loads(extra.read_text())
                        rows = got.get("problems") or []
                        more = [{**p, **states.old_problem(p)} for p in rows]
                        if more != rows:
                            core.save_json(extra, {**got, "problems": more})
                elif name == "run.json" and (folder / name).is_file():
                    with states.lock(card):
                        run = runs.load(card)
                        rows = run.get("problems") or []
                        more = [{**p, **states.old_problem(p)} for p in rows]
                        if more != rows:
                            states.save_record(card, "problems", more)
                        steps = run.get("pipeline_state") if isinstance(run.get("pipeline_state"), dict) else {}
                        if steps and pipeline.old_steps(steps, run):
                            runs.save_steps(card, {**steps, **pipeline.old_steps(steps, run)})
                        pending = old_move_2((states.stored(card) or {}).get("next"), run, steps)
                        if pending:
                            states.write_state(card, next=pending)
                elif name == "findings.jsonl" and found.is_file():
                    with states.lock(card):  # keep() appends to it under this lock
                        text = pipeline.old_findings(found.read_text())
                        if text is not None:
                            temp = found.with_name("findings.jsonl.carry")
                            temp.write_text(text)
                            temp.replace(found)  # whole or not at all, as save_json writes
            except (ValueError, TypeError, AttributeError) as caught:  # it does not parse: skipped for good
                core.log("decisions", f"carry_facts_2: {card}/{name}: {caught}")
            except (OSError, launcher.LaunchFailure) as caught:
                core.log("decisions", f"carry_facts_2: {card}/{name}: {caught}")
                done = False
    if done:
        marker.write_text("")


def old_question(req):
    """again of an older question whose own_pick holds orchestrator.AGAIN, the advice muster gave once the step had
    failed after its one fresh try, for each question that lacks it (carry_facts_2). {} when none lacks it."""
    questions = req.get("questions") or []
    if not isinstance(questions, list):  # another shape: left as it is
        return {}
    more = [{**q, "again": True} if isinstance(q, dict) and "again" not in q
            and orchestrator.AGAIN in (q.get("own_pick") or "") else q for q in questions]
    return {"questions": more} if more != questions else {}


def old_move_2(pending, run, steps):
    """A saved move (run.json "state", next) whose args make a question with no again (old_question) or patch the steps
    record with a note or a decision that has no note_by or choice (pipeline.old_steps; steps: the record it patches),
    with those added, because finish() runs the args as they were saved (carry_facts_2). None when there is none, or it
    lacks nothing."""
    from . import pipeline  # lazy: pipeline imports this module

    args = (pending or {}).get("args") or {}
    more = dict(args)
    if isinstance(args.get("request"), dict):
        more["request"] = {**args["request"], **old_question(args["request"])}
    if isinstance(args.get("patch"), dict):
        more["patch"] = {**args["patch"], **pipeline.old_steps(args["patch"], run, steps.get("step"))}
    return None if more == args else {**pending, "args": more}
```

In `engine/muster/states.py` (line 923 at `main`), replace:

```python
            else:
                told_path(card).unlink(missing_ok=True)


def settle(card):
```

with:

```python
            else:
                told_path(card).unlink(missing_ok=True)


def old_problem(row):
    """key and what of an older problem row, for each key it lacks (decisions.carry_facts_2): the key told() holds for
    it, made from its kind and text as every reader made it then; a failing row's what, "move" for finish()'s or the
    outside command its text starts with for failed()'s; OUTSIDE_ROW for a refused row of outside(). {} when it lacks
    none."""
    if not isinstance(row, dict) or not isinstance(row.get("text"), str) or not isinstance(row.get("kind"), str):
        return {}  # no row of a known shape: left as it is
    out, kind, text = {}, row["kind"], row["text"]
    if "key" not in row:
        out["key"] = f"problem:{kind}:{text}"
    if "what" not in row:
        if kind == "failing" and text.startswith("move ") and " failed " in text:
            out["what"] = "move"
        elif kind == "failing" and " keeps failing: " in text:
            out["what"] = text.split(" keeps failing: ", 1)[0]
        elif kind == "refused" and f" {OUTSIDE}" in text:
            out["what"] = OUTSIDE_ROW
    return out


def settle(card):
```

In `engine/muster/pipeline.py` (text Task 4 added), replace:

```python
def chosen(state):
    """The choice of the answer the steps record holds (choice_of saved it with decision): a key of LABELS, or note."""
    return state["choice"]
```

with:

```python
def chosen(state):
    """The choice of the answer the steps record holds (choice_of saved it with decision): a key of LABELS, or note."""
    return state["choice"]


# The one-time step's readers of the old words of the steps record and of findings.jsonl (decisions.carry_facts_2).
# Issue #585 deletes them.
OLD_BY_ORCH = "\u2063"  # led a note the run's orchestrator wrote (an invisible separator), before note_by was saved


def old_steps(record, run, step=None):
    """note_by and choice of an older steps record (run.json "pipeline_state"), or of a saved patch of one (step: the
    step of the record it patches), for each key it lacks: a note led by OLD_BY_ORCH loses that mark and is the run's
    orchestrator's, any other note is the human's; a saved decision gets the choice choice_of reads in it, which is
    what act read in it then. {} when it lacks none."""
    out, note, decision = {}, record.get("note"), record.get("decision")
    if isinstance(note, str) and "note_by" not in record:
        if note.startswith(OLD_BY_ORCH):
            out.update(note=note[len(OLD_BY_ORCH):], note_by="orchestrator")
        else:
            out["note_by"] = "human"
    if isinstance(decision, str) and decision and "choice" not in record:
        out["choice"] = choice_of(run, {"step": record.get("step", step)}, decision)
    return out


def old_findings(text):
    """findings.jsonl with lens added to each finding of a plan review that lacks it, from the "[name] " its summary
    starts with (lens_findings wrote it so before it saved lens), or None when none lacks it. The records are split as
    plan_notes splits them; a part that does not parse (a full disk cut it) is kept as it is."""
    start, changed = '{"at": ', False
    parts = text.split(start)
    out = [parts[0]]
    for part in parts[1:]:
        try:
            kept = json.loads(start + part)
        except ValueError:
            out.append(start + part)
            continue
        found = kept.get("findings") if kept.get("step") == "plan-review" else None
        found = found if isinstance(found, list) else None  # another shape: left as it is
        more = [{**f, "lens": f["summary"][1:f["summary"].index("] ")]} if isinstance(f, dict) and "lens" not in f
                and isinstance(f.get("summary"), str) and f["summary"].startswith("[") and "] " in f["summary"] else f
                for f in found or []]
        if found and more != found:
            out.append(json.dumps({**kept, "findings": more}) + part[len(part.rstrip()):])
            changed = True
        else:
            out.append(start + part)
    return "".join(out) if changed else None
```

In `engine/muster/runs.py` (line 295 at `main`), replace:

```python
        try:  # once, before the loop: the facts that older records kept only in words become fields
            decisions.carry_facts()
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the facts kept in words: {error}")
```

with:

```python
        try:  # once, before the loop: the facts that older records kept only in words become fields
            decisions.carry_facts()
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the facts kept in words: {error}")
        try:  # once, apart from carry_facts: the facts of problem rows, steps records and findings
            decisions.carry_facts_2()
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the facts kept in words, 2: {error}")
```

Run the Verify command: every test passes. Run `(cd engine && uv run ruff check muster tests)` too.

**Verify:** `bash scripts/test-engine.sh tests/test_carry_facts.py tests/test_runs.py tests/test_carry_cards.py tests/test_tries.py tests/test_facts_owned.py -q`

## Task 7

**The proof on this machine's real records**

**Exists because:** the tests build each old record by hand; only real records show a shape nobody thought of (learning :995: pull request 1's carry failed on 51 real runs, and only the log of this proof showed it).

**Model:** sonnet

**Files:** none in the repository. The script writes only a scratch folder.

**Interfaces:** it runs `decisions.carry_facts_2` (Task 6) and reads `pipeline.OLD_BY_ORCH`, `pipeline.kind`, `pipeline.root_kind`, `pipeline.lens_of`, `orchestrator.AGAIN` and `status.run_problems`.

### Step 1: run it

Run this once, by hand, from the worktree root, on the machine that runs muster, outside any sandbox. It needs `engine/.venv` (`cd engine && uv sync`). The Verify line below only checks that the step's tests still pass: the proof is the output of this script. It reads `~/.muster/data` (or `$MUSTER_HOME/data`) and writes only a scratch folder. It copies the requests, the marker `facts-carried` of pull request 1, and in each run folder `run.json`, `problems.json`, `findings.jsonl` and `state-told` by name (`runs/` also holds gigabytes of work files). It runs the step on the copy with every outside command refused (`env -i`, `PATH=/nonexistent`), compares each record before and after, checks that each new `choice` is what `act` read in the old words, that each `lens` is the one its summary names and each `again` has the advice in its pick, prints every line the step wrote under the scratch data dir's `logs/`, checks that what `muster status --json` prints of the problems (`status.run_problems`) did not change, checks both markers, then runs the step a second time with its marker removed and shows it changes nothing.

```bash
cd engine
SRC="${MUSTER_HOME:-$HOME/.muster}/data"
SCRATCH=$(mktemp -d "${TMPDIR:-/tmp}/facts-proof-2.XXXXXX")
mkdir -p "$SCRATCH/home/data/runs"
cp -R "$SRC/decisions" "$SCRATCH/home/data/decisions"
if [ -f "$SRC/facts-carried" ]; then cp "$SRC/facts-carried" "$SCRATCH/home/data/facts-carried"; fi
for dir in "$SRC"/runs/*/; do
  id=$(basename "$dir")
  mkdir -p "$SCRATCH/home/data/runs/$id"
  for name in run.json problems.json findings.jsonl state-told; do
    if [ -f "$dir$name" ]; then cp "$dir$name" "$SCRATCH/home/data/runs/$id/$name"; fi
  done
done
cat > "$SCRATCH/compare.py" <<'EOF'
"""carry_facts_2 on a copy of real records: each record before and after, every line the step logged, the problems
that status prints, then a second run that must change nothing."""
import json

from muster import config, decisions, orchestrator, pipeline, status

data = config.data_dir()
ADDED = {".problems[].key", ".problems[].what", ".pipeline_state.note_by", ".pipeline_state.choice",
         ".state.next.args.patch.note_by", ".state.next.args.patch.choice", ".questions[].again",
         ".state.next.args.request.questions[].again", ".findings[].lens"}
NOTES = {".pipeline_state.note", ".state.next.args.patch.note"}  # the mark is taken off a note of the orchestrator


def snapshot():
    files = [*data.glob("decisions/*.json"), *data.glob("decisions/archive/*.json"), *data.glob("runs/*/run.json"),
             *data.glob("runs/*/problems.json"), *data.glob("runs/*/findings.jsonl")]
    return {p.relative_to(data).as_posix(): p.read_bytes() for p in files}


def logged():
    return {p.name: p.read_text(errors="replace") for p in sorted(data.glob("logs/*.log"))}


def records(name, raw):
    """The records of one file: one for a .json file, one per record of findings.jsonl, split as plan_notes splits it
    (None for a record a full disk cut short)."""
    if not name.endswith(".jsonl"):
        return [json.loads(raw)]
    out = []
    for part in raw.decode().split('{"at": ')[1:]:
        try:
            out.append(json.loads('{"at": ' + part))
        except ValueError:
            out.append(None)
    return out


def diff(old, new, path=""):
    """Every difference of two JSON values: (path, "added", None, value) or (path, "changed", old, new)."""
    if isinstance(old, dict) and isinstance(new, dict):
        got = [(f"{path}.{k}", "added", None, new[k]) for k in new if k not in old]
        got += [(f"{path}.{k}", "removed", old[k], None) for k in old if k not in new]
        return got + [d for k in old if k in new for d in diff(old[k], new[k], f"{path}.{k}")]
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        return [d for a, b in zip(old, new) for d in diff(a, b, f"{path}[]")]
    return [] if old == new else [(path, "changed", old, new)]


def act_read(steps, run):
    """What act read in a saved decision before choice was saved."""
    said, root = steps["decision"], steps.get("step") == "root-cause"
    if root and run.get("deploy") and said.strip().lower().rstrip(".!? ") in ("roll back", "rollback"):
        return "roll-back"
    return pipeline.root_kind(said) if root else pipeline.kind(said)


def shown():
    try:
        return sorted(json.dumps(p, sort_keys=True) for p in status.run_problems())
    except Exception as error:  # noqa: BLE001 - say it, and go on
        return [f"status.run_problems failed: {error}"]


before, logs, problems = snapshot(), logged(), shown()
decisions.carry_facts_2()
after = snapshot()
counts, odd = {}, []
for name, raw in before.items():
    try:
        olds, news = records(name, raw), records(name, after[name])
    except ValueError:
        odd.append(f"{name}: does not parse")
        continue
    if len(olds) != len(news):
        odd.append(f"{name}: {len(olds)} records before, {len(news)} after")
        continue
    for old, new in zip(olds, news):
        for path, what, was, now in diff(old, new):
            if what == "added" and path in ADDED:
                counts[f"{path}={now}" if path.endswith(("what", "choice", "note_by", "lens")) else path] = counts.get(
                    f"{path}={now}" if path.endswith(("what", "choice", "note_by", "lens")) else path, 0) + 1
            elif what == "changed" and path in NOTES and was == pipeline.OLD_BY_ORCH + now:
                counts[f"{path}: the mark taken off"] = counts.get(f"{path}: the mark taken off", 0) + 1
            else:
                odd.append(f"{name}: {path} {what}: {str(was)[:60]!r} -> {str(now)[:60]!r}")
        if name.endswith("run.json") and isinstance(new, dict) and isinstance(new.get("pipeline_state"), dict):
            steps = new["pipeline_state"]
            if isinstance(steps.get("decision"), str) and steps["decision"] and steps.get("choice") != act_read(steps, new):
                odd.append(f"{name}: choice {steps.get('choice')} where act read {act_read(steps, new)}")
        if name.endswith(".jsonl") and isinstance(new, dict):
            for f in new.get("findings") or []:
                if pipeline.lens_of(f) and not f["summary"].startswith(f"[{pipeline.lens_of(f)}] "):
                    odd.append(f"{name}: lens {pipeline.lens_of(f)} for {f['summary'][:40]!r}")
        if name.startswith("decisions/") and isinstance(new, dict):
            for q in new.get("questions") or []:
                if q.get("again") is True and orchestrator.AGAIN not in (q.get("own_pick") or ""):
                    odd.append(f"{name}: again with no such advice in its pick")
print(json.dumps(counts, indent=1, sort_keys=True))
print("\n".join(odd) or "no difference but the new fields")
for log, text in logged().items():
    for line in text[len(logs.get(log, "")):].splitlines():
        print(f"logged in {log}: {line}")
print("what status prints of the problems is the same:", shown() == problems)
print("markers:", (data / decisions.FACTS_CARRIED).exists(), (data / decisions.FACTS_CARRIED_2).exists())
(data / decisions.FACTS_CARRIED_2).unlink(missing_ok=True)
again = logged()
decisions.carry_facts_2()
print("the second run changed:", [n for n, raw in snapshot().items() if after.get(n) != raw] or "nothing")
for log, text in logged().items():
    for line in text[len(again.get(log, "")):].splitlines():
        print(f"logged in {log} by the second run: {line}")
EOF
env -i HOME="$SCRATCH" PATH=/nonexistent MUSTER_HOME="$SCRATCH/home" PYTHONPATH="$PWD" "$PWD/.venv/bin/python" "$SCRATCH/compare.py"
```

What it must print: the counts of the added keys; "no difference but the new fields"; no line that starts "logged in"; "what status prints of the problems is the same: True"; "markers: True True" (the first is `True` on a machine where pull request 1's step ran); "the second run changed: nothing". Any other line is a fault: stop and report it, fix the one-time step, and run the proof again (learning :995). Put the whole output in the pull request body. Then `rm -rf "$SCRATCH"`.

On 2026-12-13 the script, run against this plan's code on this machine's records, printed:

```text
{
 ".findings[].lens=adversary": 131,
 ".findings[].lens=ambiguity": 94,
 ".findings[].lens=recheck": 26,
 ".pipeline_state.note: the mark taken off": 1,
 ".pipeline_state.note_by=orchestrator": 1,
 ".problems[].key": 1,
 ".problems[].what=pull request": 1
}
no difference but the new fields
what status prints of the problems is the same: True
markers: True True
the second run changed: nothing
```

The records change every day, so the counts will differ; the other lines must not.

**Verify:** `bash scripts/test-engine.sh tests/test_carry_facts.py tests/test_runs.py -q`

## Task 8

**The manual says where the new facts are kept**

**Exists because:** `docs/muster/reference.md` lists what a pipeline run's `run.json` and `findings.jsonl` hold, and `docs/muster/architecture.md` lists what each module owns; both would be out of date.

**Model:** haiku

**Files:** `docs/muster/reference.md`, `docs/muster/architecture.md`.

**Interfaces:** none. The names it writes: `key`, `what` (Task 1), `lens` (Task 2), `note_by` (Task 3), `choice` (Task 4), `again` (Task 5), `carry_facts_2` and `facts-carried-2` (Task 6).

### Step 1: the check

Run the Verify command first: it passes now and must still pass after the edit (in `docs/muster` the word for a request, outside backticks, is "request", never the retired word for it).

### Step 2: the edit

In `docs/muster/reference.md` (line 230 at `main`), replace:

```markdown
sessions and the open request; `"state"`: the stored run state, with `"problems"`;
```

with:

```markdown
sessions and the open request, with the answer to it: `decision` (its words), `choice` (`retry`, `skip`, `stop`, `fix`, `leave`, `roll-back` or `note`, which the engine reads) and, beside a `note`, `note_by` (`orchestrator` or `human`); `"state"`: the stored run state, with `"problems"` (each row keeps `kind`, `text`, `at` and `key`, the key it is told by, and a `failing` row also keeps `what`, the outside command, which `status` does not print);
```

In `docs/muster/reference.md` (line 232 at `main`), replace:

```markdown
round: the time, the step, the task and the findings)
```

with:

```markdown
round: the time, the step, the task and the findings; a finding of a review through lenses keeps its `lens`)
```

In `docs/muster/architecture.md` (line 73 at `main`), replace:

```markdown
`carry_facts` runs once per data dir and writes those fields into older records from their words (issue #585 deletes it) |
```

with:

```markdown
`carry_facts` runs once per data dir and writes those fields into older records from their words; `carry_facts_2` (its marker is `facts-carried-2`) does the same for problem rows, held questions (`again`), steps records (`note_by`, `choice`) and `findings.jsonl` (`lens`). Issue #585 deletes both |
```

In `docs/muster/architecture.md` (line 76 at `main`), replace:

```markdown
| `states` | The table of a Sandboxed run's states and moves, and the check that tells the human when a run's records do not fit its stored state or nobody acts |
```

with:

```markdown
| `states` | The table of a Sandboxed run's states and moves, and the check that tells the human when a run's records do not fit its stored state or nobody acts. It owns the facts of a run problem: each row keeps `key`, and a `failing` row `what`; `problem` saves them, and `clear` finds a row by its kind with `what` or `key`, never by its text |
```

**Verify:** `bash hooks/glossary.test.sh docs/muster`

## Not in this plan

- Pull request 3 of the design: reasons that functions return (a code beside the sentence in `decisions.refusal` and `decisions.rereview`; `decisions.closed` and `adhoc.py` :265, :427 read the code).
- Issue #453: the release of a Full access merge, its own design, built after pull request 3.
- Issue #563: the result of a release for a Sandboxed run that is gone.
- Issue #585: the deletion of the one-time steps, now `decisions.carry_facts`, `old_request`, `old_move`, `old_reading`, `carry_facts_2`, `old_question`, `old_move_2`, `states.old_problem`, `pipeline.old_steps`, `pipeline.old_findings` and `pipeline.OLD_BY_ORCH`, once both markers are on every machine that runs muster. Task 6 names them in the comment above them; the issue needs a comment that adds the new names.
- `docs/learnings.md`: the build adds its lines, not this plan.
- The gap between the pull and the first flush, for this pull request's fields. The step runs at the top of the first flush after the pull, before its loop over the runs, so every reader inside a flush reads carried records. A command that runs before that flush (at most one timer tick), or a process that started before the pull and writes after it, reads or writes an old record. Each new reader then does this:
  - `states.problem` finds a failing row by `what` and any other row by `key`: an old row has neither, so the same problem gets a second row beside it, and is told a second time. After the flush both rows have the same `what`, and the next `worked` or `clear` removes both.
  - `states.clear`, `states.worked`, `finish` and `outside` find nothing in an old row: it stays until the next clear after the flush. A gh row of a run that ends in the gap stays for good: its `tries` are dropped, so `worked` is never called for it again. `clear` removes no told key of an old row: its key stays in `state-told`, which only says the problem was told once.
  - `pipeline.note_by`: a note of the orchestrator saved before the pull shows the invisible mark and is called the human's, in a brief written in the gap. Words only.
  - `pipeline.chosen`: a steps record whose `decision` was saved before the pull and not yet acted on (a crash between `answer` and `act`) raises `KeyError` in `act`; the flush logs it for that run and goes on, and the next flush acts on it after the step. No move is made on a wrong choice.
  - `pipeline.lens_of`: `plan_notes` reads an old plan review record with no `lens` as a full review and stops there, so the p3 notes of the reviews before it are not posted with a plan accepted in the gap.
  - `decisions.hand_up`: a question made before the pull and handed up in the gap loses the advice "it already failed again" with muster's pick. Words only.
  - A process of the older code that writes after the step ran (the marker is written) leaves a record with no field for good: a problem row it records, a note it saves, an answer it saves.
  So the pull request body must say: let no step of a run be in progress (no tap being carried out, no `muster recover`, no flush running), pull, then run `muster flush` once on each machine.

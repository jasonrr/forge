# A blocked revision must not read "revisions pending"

**Goal:** When a coder is blocked on a revision, its run says that it needs the human. Today it says "revisions pending", and Home shows it as running (jasonrr/forge#226).

**Design:** `docs/decisions/2026-12-02-blocked-revision-state.md`

**Branch:** `fix/blocked-revision-state`

**Verify the whole feature:** the Verify command of Task 1. It runs the design's script, then the tests.

**Need and prior art.** The fix must exist: the design's script fails today. It needs no new module and no new package. It reuses two things:

- The run's `activity` folder. Muster writes one small file there for each thing it sees, with `progress.touch`. `progress.state` already reads them all.
- The `waiting` state. Home already shows it as "needs you" (`runLive` and `homeRow` in `herdr/mods/forge/model.js`).

Other options cost more or are wrong:

- Read the wait marker (the `muster-wait` file) in `state()`. Any wait card makes that file, so an old card of another kind would read as a block.
- Ask the board what each card says. That is one more command for each status read.
- Use the "Turn ended" line for every turn that ended. A good revision would then read as idle until muster publishes it.
- Match wait cards to runs in `model.js`. Chat status messages would stay wrong.

**Records followed:** `docs/learnings.md`, sections "muster: run progress" and "muster: blocked revision"; `docs/decisions/2026-11-29-forge-muster-merge.md` (a surface reads `state` as the part of the key before the first colon).

## Task 1

**A blocked revision reads as waiting for the human**

**Exists because:** without it, a blocked coder looks like a working coder, so no one knows to help it.

**Model:** sonnet

**Files:**

- `engine/muster/adhoc.py`: one line in `deliver()`
- `engine/muster/progress.py`: the "revision" rule in `state()`, and one line in the module's docstring
- `engine/tests/test_blocked_revision.py`: new
- `docs/muster/channels.md`: one new row in the "Run status" table

Read `AGENTS.md` and `engine/AGENTS.md` first. Commit messages carry no AI attribution.

**Interfaces:** `progress.state(ledger, now, waits, ref, archived)` keeps its arguments and its `(key, text, final)` result. `status --json` gives the part of `key` before the first colon as `state`. `waiting` is already a known value there, so no surface changes. New: the file `activity/blocked` in the run's folder. Only its time matters.

**Background.** `state()` returns the first rule that matches. After a send-back, the "revision" rule matches until a new review exists. A blocked coder makes no new review, so the rule matches until a person acts.

When a coder ends a revision's turn, `deliver()` in `adhoc.py` looks for its blocked note (`BLOCKED.md`). If there is one, `deliver()` opens a wait card (the card muster opens when an agent needs a person), unless one is already open. That card has no request, so the `waits` argument of `state()` is empty. This task makes `deliver()` also record the note, and makes `state()` read that record.

Two cases must keep the "revisions pending" line:

- The coder ended its turn with no note. Muster has yet to check, publish and review the work.
- Another kind of wait card is open, such as an old question. So do not read the wait marker (`muster-wait`) in `state()`.

**Step 1: write the failing tests.** Create `engine/tests/test_blocked_revision.py`:

```python
"""blocked revision: only the coder's own blocked note makes a sent-back run read as waiting for the human (issue 226)."""

import os
import time

import pytest

from muster import core, progress, runs
from tests.test_role_runs import coder, flush_stop, srt  # noqa: F401 - coder, srt: fixtures
from tests.test_runs import CARD, PR, board, fire, run1  # noqa: F401 - board, run1: fixtures


def state():
    return progress.state(CARD, time.time(), [], None, False)[0].rsplit(":", 1)[0]


@pytest.fixture
def note(board, coder, monkeypatch):  # noqa: F811 - board, coder: fixtures
    """The path of the blocked note of a coder that was sent back and worked since. Its revision has no new review."""
    monkeypatch.setattr(core, "display", lambda text, prose=False: text)  # the real one needs Hermes
    progress.activity(CARD).mkdir(parents=True)
    board["prs"] = [PR]
    flush_stop(monkeypatch)  # the ledger is done now
    board["prs"] = []  # so no later stop verifies: muster has not published the revision yet
    for kind, ago in (("stop", 100), ("review", 90), ("recommended", 80), ("prompt", 60), ("revision", 60), ("tool", 30)):
        progress.touch(CARD, kind)
        os.utime(progress.activity(CARD) / kind, (time.time() - ago,) * 2)
    assert state() == "revision"
    return coder["tree"] / "BLOCKED.md"


def test_a_coder_blocked_on_a_revision_needs_the_human_until_it_works_again(note, monkeypatch):
    note.write_text("I cannot edit the pull request body\n")
    flush_stop(monkeypatch)
    assert state() == "waiting:blocked"
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")  # the human answered in the pane
    assert state() == "revision"


def test_a_revision_that_ended_with_no_note_reads_revision_until_it_is_reviewed(note, monkeypatch):
    fire(monkeypatch, "stop")
    assert state() == "revision"  # the stop is saved, and muster has not handled it yet
    runs.drain(CARD)
    assert state() == "revision"  # handled, and not published


def test_another_kinds_open_wait_card_is_not_a_block(note, monkeypatch):
    fire(monkeypatch, "notification", message="Which table?")
    flush_stop(monkeypatch)
    wait = runs.wait_card(runs.run_dir(CARD))
    assert wait and state() == "revision"
    note.write_text("I cannot edit the pull request body\n")
    flush_stop(monkeypatch)
    assert state() == "waiting:blocked"
    note.unlink()
    flush_stop(monkeypatch)
    assert runs.wait_card(runs.run_dir(CARD)) == wait and state() == "revision"
```

Run `bash scripts/test-engine.sh tests/test_blocked_revision.py`. The first and third tests must fail, because the state is still `revision`. The second test passes already: it guards the first of the two cases above.

**Step 2: record the note.** In `deliver()` in `engine/muster/adhoc.py`, find the comment that starts `# Issue 161: the ledger is done, so no idle page follows`. Add the `progress.touch` line between that comment and `events.open_wait`:

```python
                    # Issue 161: the ledger is done, so no idle page follows (reconcile). The role's own note is a
                    # wait, as on a first build's idle page. One card: a later event finds the marker.
                    progress.touch(card, "blocked")  # progress.state reads it
                    events.open_wait(directory, as_link(run),
```

**Step 3: read the record.** In `state()` in `engine/muster/progress.py`, add two lines and a comment at the top of the "revision" rule:

```python
    if m.get("revision", 0) > max(review, m.get("proposal", 0)):
        if latest < stop <= m.get("blocked", 0):  # this turn's end left a note; its wait card is no open request
            return f"waiting:blocked:{stop}", f"🟡 Your decision: the builder is blocked · since {hm(stop)}", False
        return (f"revision:{m['revision']}",
```

Leave the rest of the rule as it is. `latest < stop` means the coder has not worked since its turn ended. `stop <= blocked` means the note belongs to that turn's end, not to an older one.

In the docstring at the top of the same file, add this line directly below the line that starts `  revision  the human's feedback`:

```text
  blocked   the role ended a revision's turn with a blocked note (BLOCKED.md): adhoc.deliver
```

**Step 4: add the line to the manual.** In the "Run status" table of `docs/muster/channels.md`, add this row directly below the row that starts `| Feedback delivered 15:10`:

```markdown
| Your decision: the builder is blocked · since 15:18 | The builder stopped on your send-back and needs your help. `BLOCKED.md` in the run's worktree says why. |
```

Name the file, not the wait card. If an older wait card is still open, muster opens no second one, and the old card does not say why the builder is blocked.

**Step 5: run the Verify command below.** Its first part is the script from the design. The script must print `OK: the stuck run no longer reads` and exit 0. When `node` is installed, it must also print `tone blocked | icon circle-help`.

Do not add `tests/test_revision_retry.py` to the check. Four of its tests need Hermes, and they fail without it, with or without this change.

**Verify:** `bash -c "$(awk '/^~~~~sh$/{f=1;next} /^~~~~$/{f=0} f' docs/decisions/2026-12-02-blocked-revision-state.md)" && bash scripts/test-engine.sh tests/test_blocked_revision.py tests/test_progress.py tests/test_status.py tests/test_role_runs.py`

## Not in this plan

- A first build that is blocked. It never reaches the "revision" rule, and the design does not report a fault there.
- The blocked note on an older wait card that is still open. The design's fault is the run's state, and the manual row says where the note is.
- Runs of the old builder. They write no `BLOCKED.md`.
- The short time between the coder's stop and muster's next check. The run reads "revisions pending" until muster has read the note.

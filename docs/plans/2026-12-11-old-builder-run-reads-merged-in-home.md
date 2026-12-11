# Plan: an old-builder run whose pull request merged reads merged in Home (#501)

**Goal:** cleanup also resolves a done run that has no conversation file. Then `muster status --json` says `finished` · "PR #N merged" for it, and Home stops drawing it under In progress.

**Design:** `docs/decisions/2026-12-11-old-builder-run-reads-merged-in-home.md`

**Branch:** `fix/old-builder-run-reads-merged-in-home`

**Verify the whole feature (from the worktree root):**
`cd engine && .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_progress.py tests/test_status.py tests/test_states.py tests/test_cleanup.py && cd .. && node --test herdr/mods/forge/engine-answer.test.js`

**What the design asks (the orchestrator's note, choice A), and where each part is built:**

| Part of the design | Task |
|---|---|
| Record the resolve where `progress.state` reads it (and where the state table's `review` fact reads it, so the row agrees with itself) | 1 |
| `cleanup.resolve` also resolves a done run with no conversation file, when its newest PR merged and none is open | 2 |
| Keep the same steps: the activation handoff, the stale requests, the release hold | 2 |
| A run with no `workspace` in its record (`provenance` returns None): say it in the cleanup output, do not fail | 2 |
| An engine test like the probe, with and without a conversation file | 2 (and the status test in 1) |
| A walk case in `herdr/mods/forge/engine-answer.test.js` | 3 |
| Update the line in `docs/decisions/2026-12-11-home-shows-the-engine-answer.md` that says this row is lost | 3 |
| Keep the fix in the engine: no Home code change, no `runMerged` | 1–3 change no Home code |

**Does this need to exist, and does it exist already?** Yes, it must exist: without it, `progress.state` never says "merged" for a run with no conversation file. Standalone always turns `notify_topics` off (`engine/muster/config.py:89`), so every standalone old-builder run is hit. The parts exist already, and this plan reuses them. No new package fits: the fact is internal engine state.

- The resolve steps: `cleanup.resolve` (`engine/muster/cleanup.py:1020-1072`). They run unchanged. Only the loop, two guards for a run with no topic, and the last record change.
- Finding every run, with or without a conversation file: `cleanup.settle` (`engine/muster/cleanup.py:972-982`) already unions `conversation.every()` with the `run.json` and `launch.json` records and skips Full access runs (`ours_file`). Task 2 copies that loop. This follows `docs/learnings.md` line 247: reconcile from the durable records, not from one source.
- Where to record: the run's activity folder (`engine/muster/progress.py:1-20`, `activity()`, `touch()`, `mtimes()`). It is per run, cleanup is its only writer for this kind, and `progress.state` already reads it. `states.read` (`engine/muster/states.py:272`) reads the same fact for the state table's `review` fact, so Task 1 changes it too. Rejected options:
  - Write a conversation file with `resolved_at`. Rejected: a conversation file means "this run has a topic". `settle` skips a reference whose `state` is not open or closed (`cleanup.py:983`), so the run would never retire. The gateway and the channels read every reference too.
  - Write `resolved_at` into `progress.json`. Rejected: the gateway writes that file with a read-merge-write and no lock (`progress.save`, `gateway.py:175-199`). A cleanup write in another process can be lost.
- Which pull request is the run's: `pull_requests()` finds pull requests by branch name only (`cleanup.py:490`). A reused branch name can show an older run's merged pull request. The worktree fix for this (#504, commit 4a305cb, `status.worktree_own`) reads the worktree's owner mark, and a done run with no worktree has none. The run's own `review` activity record holds the url of the pull request it verified (`progress.py` docstring: written by `events.move done`, `adhoc.complete`, `decisions.rereview`). Task 2 resolves a run with no topic only when its newest pull request is that one. A run with a topic keeps today's rule (see `## Not in this plan`).
- Home: no change (the design says so). `docs/learnings.md` line 257 (close on the work's own end, the merge) is the rule `resolve` already follows; this plan extends it to runs with no topic.

Decisions and learnings followed: `docs/decisions/2026-12-11-home-shows-the-engine-answer.md` (the walk, Home's own rule for a run with no run state), `docs/decisions/2026-12-08-one-answer-who-must-act.md` (Home shows the engine's answer), `docs/learnings.md` lines 247 and 257.

A fact the human must know: Home builds its Done rows for a run with no run state from GitHub searches with `--author @me` (`herdr/mods/forge/load.js:101`, `load.js:177`). A bot-made pull request is not in them. So after this fix the run leaves In progress, but Home draws no Done row for it when it has no worktree. The design forbids a Home change, so Task 3 records this in the decision line. It does not hide it.

I applied every task below to a scratch copy and ran it. Each new test fails before its task and passes after. Every existing test in `tests/test_progress.py`, `tests/test_status.py`, `tests/test_states.py` and `tests/test_cleanup.py` passes unchanged after all three tasks.

## Task 1

**The engine reads a recorded merge for a run with no conversation file**

**Exists because:** `progress.state` (`engine/muster/progress.py:226`) and `states.read` (`engine/muster/states.py:272`) read a merge only from the conversation file's `resolved_at`. A run with no conversation file has no place where cleanup can record the merge. If only `progress.state` read a new record, a pipeline run with no topic would print "finished · PR merged" while its state table still says the coordinator reviews it.

**Model:** `sonnet`

**Files:**
- `engine/muster/progress.py` (three new functions, one changed condition in `state`, the module docstring)
- `engine/muster/states.py` (one changed line in `read`)
- `engine/tests/test_progress.py` (three new tests)
- `engine/tests/test_status.py` (one new test)
- `engine/tests/test_states.py` (one new test)

**Interfaces it gives (Task 2 calls all three):**
- `progress.mark_resolved(run_card, at)`: writes the activity file `resolved` with the text `str(at)`. Makes the activity folder when it is missing. Raises `OSError` when the write fails.
- `progress.resolved_at(run_card, ref=None)`: `ref["resolved_at"]` when the conversation reference has it, else the float in the activity file `resolved`, else `None`. It never raises.
- `progress.reviewed_pr(run_card)`: the pull request number in the run's `review` activity record (the url ends `/pull/<n>`), else `None`. It never raises.

**Pattern it follows:** the activity files in `engine/muster/progress.py` (`activity()`, `touch()`, the `read()` helper inside `state()`, the `pr_name()` regex).

**Steps, test first:**

1. Add these tests to `engine/tests/test_progress.py`, after `test_finished_only_once_the_work_resolved` (about line 182). They use the file's own helpers `launched`, `at`, `state`, `NOW` and the run card `L`.

```python
def test_a_run_with_no_topic_reads_finished_once_cleanup_recorded_the_merge():
    """#501: with topics off a run has no conversation file; cleanup records the merge in its activity folder."""
    launched()
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert progress.resolved_at(L) is None and state()[0] != "finished"
    progress.mark_resolved(L, 5)
    assert progress.resolved_at(L) == 5
    assert state() == ("finished", "✅ Finished · PR #9 merged", True)
    assert progress.resolved_at(L, {"state": "closing", "resolved_at": 7}) == 7  # a topic's own time wins


def test_the_resolved_record_makes_a_missing_activity_folder():
    assert not progress.activity(L).is_dir()
    progress.mark_resolved(L, 5)
    assert progress.resolved_at(L) == 5


def test_the_reviewed_pull_request_is_read_from_the_review_record():
    assert progress.reviewed_pr(L) is None
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert progress.reviewed_pr(L) == 9
    at("review", NOW - 60, "")
    assert progress.reviewed_pr(L) is None
```

2. Add this test to `engine/tests/test_status.py`, after `test_a_role_run_is_locked_in_and_the_old_builder_is_not` (about line 336). It uses the file's helpers `home`, `card`, `adhoc_run`, `one` and the run card `OLD`. The file already imports `time`, `progress` and `runs`.

```python
def test_an_old_builder_run_whose_merge_cleanup_recorded_prints_finished(home):
    """#501: the row Home reads. No run state, no topic; cleanup recorded the merge."""
    card(OLD, "done")
    adhoc_run(OLD)
    progress.launched(OLD, runs.run_dir(OLD), "x")
    progress.touch(OLD, "review", "https://github.com/jasonrr/forge/pull/70")
    assert one(OLD)["state"] != "finished"
    progress.mark_resolved(OLD, time.time())
    run = one(OLD)
    assert (run["run_state"], run["actor"], run["why"]) == (None, None, None)
    assert (run["state"], run["text"]) == ("finished", "✅ Finished · PR #70 merged")
```

3. Add this test to `engine/tests/test_states.py`, after `test_review_is_due_with_a_review_file_unless_resolved` (about line 310). It uses the file's helpers `home`, `piped` and `facts_of`.

```python
def test_review_is_not_due_once_cleanup_recorded_the_merge_of_a_run_with_no_topic(home):
    """#501: a run with no conversation file has its merge recorded in its activity folder (progress.mark_resolved)."""
    cid = piped()
    d = progress.activity(cid)
    d.mkdir(parents=True)
    (d / "review").write_text("")
    assert facts_of(cid)["review"] == "due"
    progress.mark_resolved(cid, 1)
    assert facts_of(cid)["review"] == "none"
```

4. Run the Verify command. The five new tests fail with `AttributeError: module 'muster.progress' has no attribute ...`.

5. In `engine/muster/progress.py`, add these three functions after `mtimes()` (about line 146, before `def hm`). `re` is already imported.

```python
def mark_resolved(run_card, at):
    """Record that the work of a run with no conversation reference resolved at `at` (cleanup.resolve, issue #501).
    A run with a topic records `resolved_at` in its conversation file instead. Makes the activity folder: a run from
    before the activity files has none. Raises OSError; the caller reports it."""
    directory = activity(run_card)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "resolved").write_text(str(at))


def resolved_at(run_card, ref=None):
    """When cleanup saw the run's work resolve: its conversation reference's `resolved_at`, else the `resolved`
    activity record (mark_resolved), else None. Never raises."""
    if (ref or {}).get("resolved_at"):
        return ref["resolved_at"]
    try:
        return float((activity(run_card) / "resolved").read_text())
    except (OSError, ValueError):
        return None


def reviewed_pr(run_card):
    """The number of the pull request the run's `review` record names (the one its run verified), or None. Never
    raises. cleanup.resolve reads it so a reused branch name does not hand a run an older run's merge (#501)."""
    try:
        found = re.search(r"/pull/(\d+)", (activity(run_card) / "review").read_text())
    except OSError:
        return None
    return int(found.group(1)) if found else None
```

6. In `progress.state` (about line 226), change only the condition of this line:

```python
    if ref.get("resolved_at") and not (rel and waits):  # cleanup saw the merge; a human's close of the topic is not this
```

to:

```python
    if resolved_at(run_card, ref) and not (rel and waits):  # cleanup saw the merge; a human's close of the topic is not this
```

Keep the comment and the body of the `if` as they are.

7. In `states.read` in `engine/muster/states.py` (line 272), change:

```python
            "resolved": bool((conversation.load(card) or {}).get("resolved_at")),
```

to:

```python
            "resolved": bool(progress.resolved_at(card, conversation.load(card))),
```

`progress` is already in the lazy `from . import (...)` list at the top of `read`.

8. In the module docstring of `engine/muster/progress.py`:
   - Add this line to the list of kinds, after the `blocked` line:
     `  resolved  cleanup.resolve: the work of a run with no conversation reference resolved (text: the time)`
   - Change "Only `launched` makes the directory" to "Only `launched` and `resolved` make the directory".

9. Run the Verify command. All tests pass.

**Verify:** `cd engine && .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_progress.py tests/test_status.py tests/test_states.py`

## Task 2

**Cleanup resolves a done, merged run that has no conversation file**

**Exists because:** `cleanup.resolve` loops only over `conversation.every()` (`engine/muster/cleanup.py:1026`). A run with no conversation file (always so in standalone) never gets its merge recorded, its stale build requests never end, and `muster status` says "PR open" for it forever.

**Model:** `sonnet`

**Files:**
- `engine/muster/cleanup.py` (`resolve()`, the import list, the module docstring)
- `engine/tests/test_cleanup.py` (one helper split, new tests)

**Interfaces it takes:** `progress.mark_resolved(run_card, at)`, `progress.resolved_at(run_card, ref=None)` and `progress.reviewed_pr(run_card)` from Task 1 (`engine/muster/progress.py`). If they are missing, write them first, after `mtimes()`, exactly as below:

```python
def mark_resolved(run_card, at):
    directory = activity(run_card)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "resolved").write_text(str(at))


def resolved_at(run_card, ref=None):
    if (ref or {}).get("resolved_at"):
        return ref["resolved_at"]
    try:
        return float((activity(run_card) / "resolved").read_text())
    except (OSError, ValueError):
        return None


def reviewed_pr(run_card):
    try:
        found = re.search(r"/pull/(\d+)", (activity(run_card) / "review").read_text())
    except OSError:
        return None
    return int(found.group(1)) if found else None
```

**Patterns it follows:**
- The loop over every run with or without a conversation reference: `cleanup.settle` (`engine/muster/cleanup.py:972-982`): `refs | recorded`, sorted, Full access runs skipped with `ours_file`.
- Silence on a wet pass for a run with no conversation reference that cleanup cannot place: `settle` (`cleanup.py:1000-1002`) says "kept, no record names its worktree" only for a run with a reference, because cron runs a pass every five minutes. Task 2 says its no-workspace line and its reused-branch line on a dry run (`muster cleanup --dry-run`) only, for the same reason.
- The tests: the "resolved work" tests in `engine/tests/test_cleanup.py` (from about line 1490: `resolvable`, `topic`, `activate_cards`), and the tests that call `cleanup.resolve(False)` directly (about line 2077).

**Steps, test first:**

1. In `engine/tests/test_cleanup.py`, split the helper `resolvable` (about line 1494) so a test can build the same run with no conversation file. Replace the whole `resolvable` function with these two:

```python
def resolvable(world, state="open"):
    """Issue 15's run, its run card done, its PR merged, its worktree still checked out, its topic in `state`."""
    from muster import conversation
    without_topic(world, reviewed=None)
    conversation.update("t_1", state=state, chat_id="c", thread_id="790", cards=[])


def without_topic(world, reviewed=16):
    """resolvable()'s run with no conversation reference: topics off, as always in standalone (#501). Its `review`
    activity record names PR #`reviewed`, as a verified completion writes it (None: no record)."""
    from muster import progress
    core.save_json(core.intake_dir() / "t_1" / "launch.json", {
        "card": "t_1", "repo": REPO, "issue": 15, "event": 7, "launch": {
            "clone": str(world.clone), "branch": world.branch, "base": "main", "path": world.path,
            "workspace": "wR", "pane": "wR:p2", "step": "done"}})
    world.cards["t_1"] = {"status": "done", "comments": []}
    if reviewed is not None:
        progress.activity("t_1").mkdir(parents=True, exist_ok=True)
        (progress.activity("t_1") / "review").write_text(f"https://github.com/{REPO}/pull/{reviewed}")
```

`resolvable` makes the same run as before: `reviewed=None` writes no `review` record.

2. Add these tests after `test_a_merged_run_its_release_pass_has_not_enrolled_keeps_its_topic` (about line 2096). Before step 4, these fail: the no-topic case of the first test, the handoff test, the release test, the once-only test, the no-workspace test and the reused-branch test. The topic case of the first test and the not-done test pass before and after; they guard against a wrong record.

```python
# #501: a run with no conversation file resolves too ---------------------------------------------------------------

def merge_seen(run_card="t_1"):
    """What the run's status message says: progress.state, as status.entry calls it."""
    from muster import conversation, progress
    return progress.state(run_card, BASE, [], conversation.load(run_card), False)


@pytest.mark.parametrize("with_topic", [True, False])
def test_a_merged_done_run_reads_finished_with_or_without_a_conversation_file(world, with_topic):
    from muster import conversation, progress
    (resolvable if with_topic else without_topic)(world)
    assert cleanup.resolve(False) is False
    key, text, final = merge_seen()
    assert key == "finished" and final is True and "merged" in text  # the words after "merged" follow the activation
    assert progress.resolved_at("t_1", conversation.load("t_1")) == BASE
    assert (conversation.load("t_1") is None) is (not with_topic)  # no conversation file is made


def test_a_run_with_no_topic_gets_the_same_handoff_and_its_saved_approvals_end(world, capsys):
    without_topic(world)
    ids = {kind: decisions.create(kind, "t_1")["id"] for kind in ("build", "feedback", "design", "question")}
    assert cleanup.resolve(False) is False
    got = {kind: decisions.load(rid)["status"] for kind, rid in ids.items()}
    assert got == {"build": "stale", "feedback": "stale", "design": "stale", "question": "open"}
    assert len(activate_cards(world)) == 1
    assert "t_1: work resolved, PR #16 merged; activation" in capsys.readouterr().out


def test_a_run_with_no_topic_waits_for_its_release(world, monkeypatch, capsys):
    from muster import progress, release
    without_topic(world)
    monkeypatch.setattr(release, "awaited", lambda run_card, repo: True)
    monkeypatch.setattr(decisions, "handoff", lambda *a: "none")
    assert cleanup.resolve(False) is False
    assert progress.resolved_at("t_1") is None
    assert "t_1: PR #16 merged; recorded once its release is settled" in capsys.readouterr().out


def test_a_run_with_no_topic_resolves_once_and_a_dry_run_records_nothing(world, capsys):
    from muster import progress
    without_topic(world)
    assert cleanup.resolve(True) is False
    assert progress.resolved_at("t_1") is None and activate_cards(world) == {}
    assert "t_1: would resolve: PR #16 merged; would record it (no topic)" in capsys.readouterr().out
    assert cleanup.resolve(False) is False
    assert "t_1: work resolved, PR #16 merged" in capsys.readouterr().out
    world.t[0] += 300
    assert cleanup.resolve(False) is False
    assert "t_1:" not in capsys.readouterr().out  # the second pass skips it, silently
    assert progress.resolved_at("t_1") == BASE  # the first pass's time stays
    [card] = activate_cards(world)
    assert world.blocks[card] == 1


@pytest.mark.parametrize("status", ["ready", "blocked", "archived"])
def test_a_run_with_no_topic_resolves_only_when_its_card_is_done(world, status):
    from muster import progress
    without_topic(world)
    world.cards["t_1"]["status"] = status
    assert cleanup.resolve(False) is False
    assert progress.resolved_at("t_1") is None


def test_a_run_with_no_topic_and_no_workspace_in_its_record_is_said_on_a_dry_run_and_does_not_fail(world, capsys):
    from muster import progress
    without_topic(world)
    rec = json.loads((core.intake_dir() / "t_1" / "launch.json").read_text())
    del rec["launch"]["workspace"]
    core.save_json(core.intake_dir() / "t_1" / "launch.json", rec)
    assert cleanup.resolve(True) is False
    assert "t_1: would not resolve: no record names its workspace" in capsys.readouterr().out
    assert cleanup.resolve(False) is False
    assert cleanup.resolve(False) is False
    assert "t_1:" not in capsys.readouterr().out  # cron's pass every five minutes says nothing, as settle() does
    assert progress.resolved_at("t_1") is None


def test_a_reused_branch_name_does_not_hand_a_run_with_no_topic_an_older_runs_merge(world, capsys):
    """Run A merged PR #16 from this branch; run t_1 reused the branch name and verified PR #12, or none."""
    from muster import progress
    without_topic(world, reviewed=12)
    assert cleanup.resolve(True) is False
    assert "t_1: would not resolve: PR #16 is not the pull request this run verified" in capsys.readouterr().out
    assert cleanup.resolve(False) is False
    assert progress.resolved_at("t_1") is None and activate_cards(world) == {}
    (progress.activity("t_1") / "review").unlink()
    calls = len(world.calls)
    assert cleanup.resolve(False) is False
    assert progress.resolved_at("t_1") is None
    assert not any(c[:2] == ["gh", "api"] for c in world.calls[calls:])  # no verified pull request: no GitHub call
```

3. Run the Verify command. The six tests named in step 2 fail: nothing records the merge of a run with no topic.

4. In `engine/muster/cleanup.py`, add `progress,` to the `from . import (...)` list (line 93), after `pi,` and before `release,`. `progress` does not import `cleanup`, so there is no import loop.

5. Replace the whole `resolve` function (about lines 1020-1072, up to `def coding_target`) with this. The steps from `decisions.handoff` to the release check are the same as now. New: the loop, the skip of a run with no topic that is recorded or retired, the verified-pull-request guard, the dry-run lines and the final record.

```python
def resolve(dry):
    """Resolve every run whose work is done: its run card reads done and the newest pull request from its branch
    merged, none open. Nothing about its worktree holds this. The merge's activation handoff comes first (also for a
    merge made outside the Merge button), then its open build, feedback and design requests end, so no saved
    approval outlives the work. A run with a conversation reference gets `resolved_at` and its topic closes. A run
    with none (topics off, always so in standalone: issue #501) gets the `resolved` activity record
    (progress.mark_resolved), which progress.state and states.read read the same way; its newest pull request must be
    the one its own `review` record names, so a reused branch name never hands it an older run's merge. True on a
    failure."""
    failed = False
    refs = {ref["run_card"]: ref for ref in conversation.every()}
    recorded = {f.parent.name for f in [*runs.runs_dir().glob("*/run.json"), *core.intake_dir().glob("*/launch.json")]
                if not ours_file(f)}  # as settle(): track.end ends a Full access run
    for run_card in sorted(refs.keys() | recorded):
        ref = refs.get(run_card)
        try:
            if ref is None:
                if progress.resolved_at(run_card) or retirement_complete(run_card):
                    continue  # recorded already, or retired: nothing left to resolve
            elif ref.get("resolved_at"):
                if ref.get("state") == "open" and not ref.get("resumed") and not dry:
                    conversation.finish(run_card)  # reopened for a late request, or remade: closed again
                    say(f"{run_card}: work resolved earlier; its topic closes again")
                continue
            elif ref.get("state") not in ("open", "closing", "closed", "fallback"):
                continue
            if run_card_status(run_card) != "done":
                continue  # running, archived (the gateway retires it) or unknown
            verified = progress.reviewed_pr(run_card) if ref is None else None
            if ref is None and verified is None:
                continue  # no pull request this run verified: nothing of its own can have merged, no GitHub call
            link = provenance(run_card)
            if link is None:
                if ref is None and dry:  # a wet pass runs every five minutes: it stays silent, as settle() does
                    say(f"{run_card}: would not resolve: no record names its workspace, so cleanup cannot find its "
                        f"pull request")
                continue
            prs = pull_requests(link["repo"], link["branch"])
            newest = max(prs, key=lambda pr: pr["number"]) if prs else None
            if not newest or not newest.get("merged_at") or any(pr.get("state") == "open" for pr in prs):
                continue  # in review, or closed unmerged: the human's call
            if ref is None and newest["number"] != verified:
                if dry:  # a reused branch name: the merge is another run's
                    say(f"{run_card}: would not resolve: PR #{newest['number']} is not the pull request this run "
                        f"verified")
                continue
            if dry:
                say(f"{run_card}: would resolve: PR #{newest['number']} merged; "
                    + ("would close its topic" if ref is not None else "would record it (no topic)"))
                continue
            try:  # before its requests end: a merge outside the Merge button gets the same handoff, read from them
                kind = decisions.handoff(run_card, link["repo"], newest["number"], newest["head"]["sha"])
            except Exception as error:  # noqa: BLE001 - unresolved, retried next pass
                say(f"{run_card}: not resolved yet, activation handoff failed: {error}")
                trace(error)
                failed = True
                continue
            for req in decisions.for_run_card(run_card):
                if req["kind"] in ("build", "feedback", "design") and req["status"] == "open":
                    decisions.transition(req["id"], ("open",), "stale",
                                         outcome=f"The work is resolved: PR #{newest['number']} merged")
            if release.owns(run_card) or release.awaited(run_card, link["repo"]):
                say(f"{run_card}: PR #{newest['number']} merged; "
                    + ("its topic stays open until its release is settled" if ref is not None
                       else "recorded once its release is settled"))
                continue
            if ref is None:
                progress.mark_resolved(run_card, clock())
                say(f"{run_card}: work resolved, PR #{newest['number']} merged; activation {kind}; no topic to close, "
                    f"its worktree is cleaned up separately")
                continue
            conversation.update(run_card, resolved_at=clock())
            conversation.finish(run_card)
            say(f"{run_card}: work resolved, PR #{newest['number']} merged; activation {kind}; its topic closes, its "
                f"worktree is cleaned up separately")
        except NotReady as why:
            say(f"{run_card}: not resolved yet, {why}")
        except FAILURES as error:
            say(f"{run_card}: resolve check failed: {error}")
            trace(error)
            failed = True
    return failed
```

   Notes for the coder:
   - A run with a conversation reference takes exactly the old path, with the old output lines. Only a run with no reference takes the new branches.
   - A `provenance` of None for a run with no topic is said on a dry run, and is never a failure: `failed` stays False. A wet pass says nothing for it. Cron runs a wet pass every five minutes, and a done run with no workspace never resolves, so a line on each wet pass would repeat for as long as the run stays done. The human sees it with `muster cleanup --dry-run`.
   - A run with a run state (a pipeline run) and no topic also resolves now. That is the design's rule ("a done run that has no conversation file"). Task 1 made `states.read` read the same record, so its state table and its status text agree.
   - Every existing test in `engine/tests/test_cleanup.py` passes unchanged with this function (I ran it in a scratch copy). If an existing test fails, that is a fault in this change: fix the change, not the test. If you cannot find the fault, stop and report the test's name and its failure.

6. In the module docstring of `engine/muster/cleanup.py` (about line 49), after the sentence that ends "and its topic closes (conversation.finish), whatever is left of its worktree: the checks below gate only the removal.", add this sentence: "A run with no conversation reference (topics off, always so in standalone) gets the same steps when its newest pull request is the one its `review` activity record names; its merge is recorded in its activity folder (progress.mark_resolved), which its status reads (issue #501)."

7. Run the Verify command. Every test in the file passes.

**Verify:** `cd engine && .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_cleanup.py`

## Task 3

**Home's walk holds the #501 case, and the decision says what Home now shows**

**Exists because:** the design asks for a walk case that proves Home does not put the run under In progress once the engine prints `finished`. It also asks to update the line in `docs/decisions/2026-12-11-home-shows-the-engine-answer.md` that says this row is lost. That line is wrong after Tasks 1 and 2.

**Model:** `sonnet`

**Files:**
- `herdr/mods/forge/engine-answer.test.js` (one case, the case cap, the header comment)
- `docs/decisions/2026-12-11-home-shows-the-engine-answer.md` (one line under `## Cut and why`)

No Home code changes (`model.js`, `load.js` stay as they are). Do not bring back `runMerged`.

**Interfaces it takes:** the status row the engine prints after Tasks 1 and 2 for an old-builder run whose merge cleanup recorded: `state` `"finished"`, `text` `"✅ Finished · PR #70 merged"`, `run_state` null, `actor` null, `why` null, `locked_in` false. `engine/tests/test_status.py::test_an_old_builder_run_whose_merge_cleanup_recorded_prints_finished` (Task 1) asserts this row.

**Pattern it follows:** the `hand(...)` cases in `herdr/mods/forge/engine-answer.test.js` (for example the #504 case added in commit 4a305cb, which also raised the cap by one).

**Steps, test first:**

1. In `herdr/mods/forge/engine-answer.test.js`, add this case after the #504 case and before the "working, the engine reports a failure on its card" case (about line 147):

```js
hand("an old-builder run, its bot pull request merged, no worktree: not under In progress (#501)",
  { card: "t_h13", branch: "muster/70", state: "finished", text: "✅ Finished · PR #70 merged", run_state: null, actor: null, why: null, pr: pr(70).url, title: "Change 70", locked_in: false, updated_at: Math.floor(Date.now() / 1000) },
  { prs: [] },
  ({ lane, all }) => {
    assert.equal(lane, "hidden"); // Home's own rule for a run with no run state: a settled run with no request draws no row of its own
    assert.ok(!all.some((x) => x.lane === "flight" && x.item.run?.card === "t_h13"));
  });
```

   The same run as the engine printed it before the fix (`state: "reviewed"`, `text: "PR #70 open"`) lands in the `flight` lane, In progress: the case then fails with `'flight' !== 'hidden'`. That is the #501 failure. (I ran both inputs in a scratch copy.)

2. Run `node --test herdr/mods/forge/engine-answer.test.js`. The test "the walk holds at most 19 cases" fails: there are now 20 cases.

3. Change that test to:

```js
test("the walk holds at most 20 cases", () => assert.ok(CASES.length <= 20, String(CASES.length)));
```

4. In the header comment of the same file:
   - Change "the cases by hand add 12." to "the cases by hand add 13."
   - In Table 1, add this row after the #504 row:
     `// | an old-builder run, its bot pull request merged, no worktree: not under In progress | agrees | #501 |`

5. In `docs/decisions/2026-12-11-home-shows-the-engine-answer.md`, under `## Cut and why` (line 41), replace this line:

```
- A run with no run state (the old builder, Hermes runs like `t_220`): keeps Home's rules but loses `runMerged`. Its worktree still reads merged from the repo's merged PR list; only a Done row with no worktree for its bot-made PR is lost. Phase 8 deletes the old builder.
```

with:

```
- A run with no run state (the old builder, Hermes runs like `t_220`): keeps Home's rules but loses `runMerged`. Its worktree still reads merged from the repo's merged PR list. Since #501, cleanup records the merge of a done run that has no conversation file too, so the engine prints `finished` · "PR #N merged" for it and Home no longer draws it under In progress (walk case #501). Home still draws no Done row for its bot-made PR when it has no worktree: Home's merged searches list only the human's own pull requests (`--author @me`). Phase 8 deletes the old builder.
```

6. Run the Verify command. It passes.

**Verify:** `node --test herdr/mods/forge/engine-answer.test.js && grep -q "#501" herdr/mods/forge/engine-answer.test.js && grep -q "Since #501, cleanup records the merge" docs/decisions/2026-12-11-home-shows-the-engine-answer.md`

## Not in this plan

- `cleanup.resolved()` and `cleanup.overdue()` (`engine/muster/cleanup.py:764-790`) still read only the conversation file. So a run with no topic gets no "worktree kept a day after its work resolved" warning card. The design does not ask for it. Adding it would start new warning cards in the main chat for every standalone run. It is a separate decision.
- A run with a topic keeps today's branch-only rule for its newest pull request. The reused-branch hazard there is older than this change, and this plan does not widen it. Adding the `review` guard to topic runs changes when their topics close, so it is a separate decision.
- A done run with no topic and no `review` record (a run from before the activity files, or one that never verified a pull request) is not resolved. Cleanup cannot tell its merge from another run's on the same branch name.
- The repro script in the design names `home-repro.mjs` and `engine_probe/test_old_builder_merge_probe.py`, which are not in the repository. Task 2's parametrized test (with and without a conversation file) and Task 3's walk case take their place.

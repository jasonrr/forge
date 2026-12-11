# Plan: a live run reads live after cleanup

**Goal:** A Sandboxed run whose release has settled keeps the same row in `muster status` after cleanup records its merge. Today the row changes from "✅ Live · PR #521 on production" to "✅ PR #521 merged · activation not verified at merge". The run's chat message must still end at the same time, as it does today, and a closed Slack thread must keep the run's last line.

**Design:** `docs/decisions/2026-12-11-a-live-run-reads-live-after-cleanup.md`

**Branch:** `fix/a-live-run-reads-live-after-cleanup`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_status.py tests/test_progress.py tests/test_states.py tests/test_gateway.py tests/test_slack.py`

## Why this way

- **Does it need to exist?** Yes. One row disagrees with itself: `run_state` and `release` say `live`, but `state` and `text` say `finished`.
- **Does the code exist already?** Yes. `told()` in `engine/muster/progress.py` already has the right words for each stored state. `release.words()` in `engine/muster/release.py` already has the release words. An earlier rule in `progress.state()` stops the run before it gets to `told()`.
- **Choice: one more condition on that rule.** It adds no function, no record and no dependency.
- **The chat gateway reads the same answer.** `engine/muster/gateway.py` also calls `progress.state()`. It uses the `final` flag to stop reading a run. The old rule gave `final` as true. `told()` gives false for a run that is not released or held. With the condition alone, the gateway would read such a run on every scan until the run is archived. So Task 1 keeps `final` true, and Task 2 makes the gateway save it when the words did not change.
- **Slack shows the last line only for the key `finished`.** The key is now `live:…`, `not-released:…` or another state, so the closed thread would say only "Closed". Task 2 removes that check on the key. This also repairs a fault of today: a live run that the gateway marked final before cleanup already closes as "Closed".
- **Not chosen: give these runs the key `finished` again.** `muster status` prints the first part of the key as `state`, so the fault would come back.
- **Not chosen: plain `not covered`.** In a trial, a merged run with no release lost its line that points at the Activate card.
- **Not chosen: do not write cleanup's record.** `muster/states.py` and old-builder runs read that record (issue #501).
- **Not chosen: a package.** The fault is the order of this repository's own rules. No package applies, so no outside search was made.

Trial in a scratch copy, with the exact code below: 13 new tests fail before the fix. With Task 1 alone, the 4 new tests of Task 2 still fail. With both tasks, `test_status.py`, `test_progress.py`, `test_gateway.py`, `test_slack.py`, `test_states.py`, `test_cleanup.py`, `test_release.py`, `test_state_walk.py` and `test_cards.py` pass (1041 tests), `ruff` passes, and the design's script prints "fixed".

Records followed:

- `docs/decisions/2026-12-07-one-run-state.md`: the stored state picks a Sandboxed run's words. This plan changes no state and no move, so it needs no new walk test.
- `docs/decisions/2026-12-11-old-builder-run-reads-merged-in-home.md`: a run with no run state still reads "finished" from cleanup's record.
- `docs/learnings.md` was searched for this code. No entry applies.

## Task 1

**Cleanup's merge record no longer hides a run's release words**

**Exists because:** without it, a run that is live, not live, not released or held reads "finished" in `muster status` as soon as cleanup records its merge.

**Model:** haiku (the task holds the complete code)

**Files:**

- `engine/tests/test_status.py` (add tests at the end)
- `engine/tests/test_progress.py` (add one test at the end)
- `engine/muster/progress.py` (two places in `state()`, near lines 257 and 265)

**Interfaces:** `progress.state(run_card, now, waits, ref, archived, got=None)` still returns `(key, text, final)`.

- `status.entry()` prints the first part of `key` as `state`, and `text` as `text`.
- `gateway.show_progress()` stops reading a run when `final` is true. Task 2 changes that function. It needs this task's result: `final` is true for a run whose release is settled and whose merge cleanup recorded, with the key and the text of its own state.

**Background you need:**

- `progress.state()` tests its rules in order, and the first match wins.
- `covered` is true when the run has a run state. `said` holds the release words, or `None` when the run has no release words.
- `told()` picks the words for a run state. Its `final` is false for a run that is not released or held.
- `progress.mark_resolved(card, time)` writes cleanup's record, the file `activity/resolved`. A run with a chat topic has `resolved_at` in its conversation reference (`ref`) instead. `resolved_at(run_card, ref)` reads both.
- `cleanup.resolve` writes the record only after the release is settled, so `release.owns(card)` is false then. It is true again if a later release takes the change.
- Follow the pattern of `test_an_old_builder_run_whose_merge_cleanup_recorded_prints_finished` in `engine/tests/test_status.py`: read the row with `one(card)`, call `mark_resolved`, then read the row again.

**Step 1: write the failing tests.** Add this code at the end of `engine/tests/test_status.py`, after two blank lines. The file already has every import and helper that it uses (`card`, `adhoc_run`, `one`, `steps`, `PIPE`).

```python
def merged_run(name, change_state=None, deploy=None):
    """A Sandboxed run in the stored state `name` whose pull request #70 merged with steps to activate. With
    `change_state`, its repo's real release record holds its change in that state; with None there is no record."""
    repo, url = "jasonrr/forge", "https://github.com/jasonrr/forge/pull/70"
    card(PIPE, "done")
    adhoc_run(PIPE, pipeline=True, role="coder", launched=True, worktree="/w/gone",
              state={"name": name, "since": time.time(), "count": 1, "next": None})
    steps.save(PIPE, {"step": "finished", "pr": url, "tasks": []})
    progress.launched(PIPE, runs.run_dir(PIPE), "x")
    progress.touch(PIPE, "review", url)
    progress.touch(PIPE, "activation", "steps t_act1")
    req = decisions.create("build", PIPE, run={"repo": repo, "branch": "feat/x", "base": "main"}, pr=url, head="a" * 40)
    decisions.transition(req["id"], ("open",), "done", outcome="✅ Merged\nMerged into main.")
    if change_state is None:
        return
    config.settings.update(repos=[f"{repo}=/c/forge"], deploy_branch=[f"{repo}=production"])
    rec = release.load(repo)
    rec.update(branch="production", base="main",
               deploy=deploy and {"sha": "c70", "cards": [PIPE], "branch": "production", **deploy},
               changes=[{"card": PIPE, "number": 70, "sha": "c70", "state": change_state, "title": "T", "request": None,
                         "decision": None, "merged_at": "2026-12-11T21:00:00Z", "live_at": time.time()}])
    core.save_json(release.path(repo), rec)


@pytest.mark.parametrize("name, change_state, deploy, text", [
    ("live", "live", {"state": "live"}, "✅ Live · PR #70 on production · checked "),
    ("not-released", "unreleased", None, "⏸ PR #70 merged · not released"),
    ("not-live", "not-live", {"state": "left"}, "⚠️ Not live · PR #70 on production"),
    ("merged", "held", None, "✅ PR #70 merged"),
])
def test_cleanup_s_record_does_not_change_the_row_of_a_run_with_a_release(home, name, change_state, deploy, text):
    """Cleanup records the merge once the release is settled. The row keeps the words of the run's stored state."""
    merged_run(name, change_state, deploy)
    assert not release.owns(PIPE)  # settled, so cleanup.resolve goes on to write its record
    before = one(PIPE)
    progress.mark_resolved(PIPE, time.time())
    after = one(PIPE)
    assert (before["state"], before["run_state"]) == (name, name) and before["text"].startswith(text)
    assert [after[k] for k in ("state", "run_state", "text")] == [before[k] for k in ("state", "run_state", "text")]


def test_a_merged_run_with_no_release_still_points_at_its_activate_card_after_cleanup(home):
    merged_run("merged")
    assert one(PIPE)["release"] is None
    progress.mark_resolved(PIPE, time.time())
    run = one(PIPE)
    assert (run["run_state"], run["state"]) == ("merged", "finished")
    assert run["text"] == "✅ PR #70 merged · activation not verified at merge; current state on its Activate card"
```

Add this code at the end of `engine/tests/test_progress.py`, after two blank lines. The file already has `released_change`, `launched`, `L` and `NOW`.

```python
@pytest.mark.parametrize("name, actor, change, key, final", [
    ("live", None, released_change("live", "live", live_at=NOW - 60), "live:live:c7", True),
    ("not-released", None, released_change("unreleased"), "not-released:unreleased:c7", True),
    ("not-live", "human", released_change("not-live", "left"), "not-live:not-live:left:c7", True),
    ("merged", "human", released_change("held"), "merged:done", True),
    ("releasing", "engine", released_change("deploying", "following"), "releasing:deploying:following:c7", False),
])
def test_cleanup_s_record_ends_the_message_of_a_run_whose_release_is_settled(monkeypatch, name, actor, change, key, final):
    """The gateway stops reading a run once its line is final. A release that moves again is not settled: not final."""
    launched()
    monkeypatch.setattr(release, "of", lambda run_card: change)
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    got = (name, actor, None, {}, 0.0)
    before = progress.state(L, NOW, [], None, False, got=got)
    after = progress.state(L, NOW, [], {"state": "closing", "resolved_at": 5}, False, got=got)
    assert before[2] is (name in ("live", "not-live"))
    assert after == (key, before[1], final)
```

**Step 2: see them fail.** Run `bash scripts/test-engine.sh tests/test_status.py tests/test_progress.py` from the worktree root. Never run pytest from the root itself.

Expect exactly 9 failures: 4 in `test_cleanup_s_record_does_not_change_the_row_of_a_run_with_a_release`, and 5 in `test_cleanup_s_record_ends_the_message_of_a_run_whose_release_is_settled`. Each shows `'finished'` in place of the run's state. `test_a_merged_run_with_no_release_still_points_at_its_activate_card_after_cleanup` passes already: it guards a row that must not change.

**Step 3: make the fix.** In `engine/muster/progress.py`, in `state()`, replace this line:

```python
    if resolved_at(run_card, ref) and not (rel and waits):  # cleanup saw the merge; a human's close of the topic is not this
```

with these lines:

```python
    resolved = resolved_at(run_card, ref) and not (rel and waits)  # cleanup saw the merge; a human's close of the topic is not this
    if resolved and not (covered and said):  # a covered run with release words keeps them: told(), below
```

Keep the lines below it as they are, down to these two lines of the same function:

```python
    if covered:
        return told(got, run_card, now, waits, m, read, rel, who)
```

Replace those two lines with:

```python
    if covered:
        key, text, final = told(got, run_card, now, waits, m, read, rel, who)
        # cleanup's record ends the message, as it does above, unless the release moves again
        return key, text, final or bool(resolved and not release.owns(run_card))
```

`release` is already imported above, inside `state()`. Do not write plain `not covered`: a merged run with no release must keep its Activate card line. Do not change `told()` or `release.words()`. A held release reads "✅ PR #70 merged" before and after cleanup, and those words stay.

**Step 4: see them pass.** Run the Verify command below. Then run the lint: `(cd engine && .venv/bin/python -m ruff check --no-cache muster tests)`. Expect "All checks passed!".

**Step 5: run the design's script.** It must stop showing the failure. Run this from the worktree root:

```sh
sed -n '/^~~~~sh$/,/^~~~~$/p' docs/decisions/2026-12-11-a-live-run-reads-live-after-cleanup.md | sed '1d;$d' > "${TMPDIR:-/tmp}/live-repro.sh"
bash "${TMPDIR:-/tmp}/live-repro.sh"
```

Expect exit 0 and the last line `repro: fixed, a live run reads live after cleanup`. Exit 2 means that the script could not run its test. It does not mean that the bug is there.

**Verify:** `bash scripts/test-engine.sh tests/test_status.py tests/test_progress.py tests/test_states.py`

## Task 2

**The chat message of a settled run still ends, and its closed Slack thread keeps the last line**

**Exists because:** without it, the gateway reads a run that is not released or held on every scan until the run is archived, and the closed Slack thread of a live, not released or held run says only "Closed".

**Model:** sonnet

**Files:**

- `engine/tests/test_gateway.py` (add one test at the end)
- `engine/tests/test_slack.py` (add one test)
- `engine/muster/gateway.py` (`show_progress()`, near line 172)
- `engine/muster/channels/slack.py` (`parent_line()`, near line 615)
- `docs/muster/channels.md` (one sentence, near line 125)

**Interfaces:**

- Takes from Task 1, which must be in the code already: `progress.state()` returns `final` as true for a run whose release is settled and whose merge cleanup recorded. The key is the run's own state, such as `live:live:c9` or `not-released:unreleased:c9`. It is no longer `finished`.
- Gives nothing new. `progress.tracked()` still leaves out each run whose saved `progress.json` has `final`.

**Background you need:**

- The gateway is the process that keeps one chat message per run. On each scan, `show_progress()` gets `(key, text, final)` and compares it with the saved message.
- `progress.due()` is false when the key and the text did not change. A run that is not released has the same key and text before and after cleanup's record. Only `final` changes. Today the function returns at that point, so it never saves `final`.
- When the words are the same, no edit is necessary. Telegram can refuse an edit that changes nothing.
- A refused final edit must still be tried again. The saved key and text are then the old ones, so the new condition does not catch it. `test_a_refused_final_edit_is_retried_on_the_same_message_even_after_a_restart` guards this.
- On Slack, the thread's first message (the parent) carries the run's line. When the thread closes, `close()` writes `parent_line(ref, "done")`. That shows the saved final line only when the saved key is `finished`.

**Step 1: write the failing tests.** Add this code at the end of `engine/tests/test_gateway.py`, after two blank lines. The file already has `opened`, `launched`, `statuses`, `forum`, `run`, `P` and `NOW`.

```python
def test_cleanup_s_record_ends_the_scan_of_a_run_not_released_with_no_second_edit(forum, monkeypatch):
    """The words stay the same when cleanup records the merge, so only the final mark is saved."""
    from muster import release, states, status
    change = {"card": P, "number": 9, "sha": "c9", "state": "unreleased", "branch": "production", "base": "main",
              "deploy": None}
    monkeypatch.setattr(release, "of", lambda run_card: change if run_card == P else None)
    monkeypatch.setattr(states, "check", lambda *a: ("not-released", None, None, {}, 0.0))
    monkeypatch.setattr(status, "cards", lambda comments=True: [])
    monkeypatch.setattr(shared, "now", lambda: NOW)
    opened(forum, run_card=P)
    launched()
    run(gateway.scan())
    assert statuses(forum.adapter)[0][1].endswith("⏸ PR #9 merged · not released")
    assert P in progress.tracked()
    edits = len(forum.adapter.edits)
    conversation.update(P, resolved_at=NOW, state="closing")
    run(gateway.scan())
    assert progress.load(P)["final"] is True and P not in progress.tracked()
    assert len(forum.adapter.edits) == edits and len(statuses(forum.adapter)) == 1
```

In `engine/tests/test_slack.py`, add this code directly above `def test_without_a_thread_one_channel_message_is_posted_then_edited`. Keep two blank lines between the tests. The file already has `threads`, `opened`, `launched`, `tick`, `P` and `NOW`.

```python
@pytest.mark.parametrize("name, actor, fields, line", [
    ("live", None, {"state": "live", "live_at": NOW}, "✅ Live · PR #9 on production · checked "),
    ("not-released", None, {"state": "unreleased"}, "⏸ PR #9 merged · not released"),
    ("merged", "human", {"state": "held"}, "✅ PR #9 merged"),
])
def test_a_closed_threads_parent_keeps_the_final_line_of_its_release(threads, monkeypatch, name, actor, fields, line):
    """Cleanup closes the thread once the release is settled. Its parent says where the release ended, not "Closed"."""
    from muster import release, states, status
    change = {"card": P, "number": 9, "sha": "c9", "branch": "production", "base": "main", "deploy": None, **fields}
    monkeypatch.setattr(release, "of", lambda run_card: change if run_card == P else None)
    now_at = ["working", "session"]
    monkeypatch.setattr(states, "check", lambda *a: (*now_at, None, {}, 0.0))
    monkeypatch.setattr(status, "cards", lambda comments=True: [])
    opened(threads, run_card=P)
    launched(940)
    progress.touch(P, "review", "https://github.com/o/r/pull/9")
    tick(threads)  # shown once before its release ended: a run first seen at its final line gets no first post
    now_at[:] = [name, actor]
    tick(threads)
    assert f"\n{line}" in threads.client.updates[-1]["text"]
    updates = len(threads.client.updates)
    conversation.update(P, resolved_at=1000, state="closing")
    tick(threads)
    assert conversation.load(P)["state"] == "closed" and P not in progress.tracked()
    assert len(threads.client.updates) == updates + 1 and f"\n{line}" in threads.client.updates[-1]["text"]
```

**Step 2: see them fail.** Run `bash scripts/test-engine.sh tests/test_gateway.py tests/test_slack.py` from the worktree root. Never run pytest from the root itself. Expect exactly 4 failures: the new gateway test, and the 3 cases of the new Slack test.

**Step 3: save the final mark in the gateway.** In `engine/muster/gateway.py`, in `show_progress()`, replace these lines:

```python
    if not (posting or progress.due(saved, key, text, now)):
        return
    if posting and final:  # archived or finished before it was ever shown here: nothing worth a first post
```

with these lines:

```python
    if not (posting or final or progress.due(saved, key, text, now)):
        return
    # Final before it was ever shown here (nothing worth a first post), or the words shown already are the final ones.
    if final and (posting or (saved.get("key"), saved.get("text")) == (key, text)):
```

Keep the three lines below them (save `final=True`, add to `S.final`, return) as they are.

**Step 4: keep the last line on Slack.** In `engine/muster/channels/slack.py`, in `parent_line()`, replace this line:

```python
        elif status == "done" and saved.get("final") and saved.get("key") == "finished":
```

with this line:

```python
        elif status == "done" and saved.get("final"):
```

In the same function's docstring, replace these lines:

```python
    parent write keeps it; a final line never shows under "running" (a reopened thread is not finished). Done shows
    the final line when it is a finish ("✅ PR #9 merged · activation not verified at merge; …")."""
```

with these lines:

```python
    parent write keeps it; a final line never shows under "running" (a reopened thread is not finished). Done shows
    the final line ("✅ PR #9 merged · activation not verified at merge; …", "✅ Live · PR #9 on production · …")."""
```

**Step 5: correct the user's page.** In `docs/muster/channels.md`, in the "**Threads** (`notify_topics: true`)" item, replace these lines:

```text
  the title, the run's state and the issue link, then its final line ("✅ PR #<n> merged · activation not
  verified at merge; …") or "Archived". Muster
```

with these lines:

```text
  the title, the run's state and the issue link, then its final line ("✅ PR #<n> merged · activation not
  verified at merge; …", or where its release ended, such as "✅ Live · PR #<n> on production · …") or
  "Archived". Muster
```

**Step 6: see them pass.** Run the Verify command below. Then run the lint: `(cd engine && .venv/bin/python -m ruff check --no-cache muster tests)`. Expect "All checks passed!".

**Verify:** `bash scripts/test-engine.sh tests/test_gateway.py tests/test_slack.py tests/test_progress.py`

## Not in this plan

- The words for a held release. The design says this is a separate fault.
- `docs/muster/reference.md` and the line table in `docs/muster/channels.md`. They describe the "merged · activation not verified" line, which is still correct for a run with no release. The table has no release lines today, and the design does not ask for them.

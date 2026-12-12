# Plan: the old builder and the issue run are deleted, and a label can say "start needed" (pull request 1 of 3)

**Goal:** muster has two kinds of run after this pull request: a Sandboxed run and a Full access run. The old builder, the issue run, the old builder's design flow, duplicate holds and the fallback ladder of `progress.state` are deleted (phase 8 of `docs/decisions/2026-11-29-forge-muster-merge.md`). A labelled issue whose agent kind cannot be shut in starts nothing: it becomes a "start needed" row with the button "Start it with Full access" in Home and web Home (point 4 of the design). Cards are not changed here: that is pull requests 2 and 3, each with its own plan.

**Design:** `docs/decisions/2026-12-12-one-run-record-no-cards.md`

**Branch:** `feat/one-run-record-no-cards`

**Verify the whole feature:** `bash scripts/test-engine.sh -q && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js home/*.test.js && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

**Before this ships:** no issue run, no run with no role, no open duplicate hold and no open request of kind `design` may be live: this pull request stops serving them. The human's machine has none (checked 2026-12-12: `muster status --json` lists 4 Full access runs and 1 Sandboxed run; no `held.json`; no open request).

**Patterns and records followed:** the "start needed" record follows `intake.need_design` and its row in `inbox.reviews` (`engine/muster/intake.py`, `engine/muster/inbox.py`), and Home's `designStep` (`herdr/mods/forge/model.js`). The deletion list is phase 8 of `docs/decisions/2026-11-29-forge-muster-merge.md`. `docs/decisions/2026-12-10-one-stored-run-state.md`: only `states.move` writes a state, so no task here writes one. `docs/learnings.md` ("muster:" sections): a hook never fails the agent; a shell-run hook event must not read stdin. Tasks are in dependency order: each one leaves the suite green.

## Task 1
**Duplicate holds are deleted**

**Exists because:** the judge of a duplicate hold is a Hermes model call, so with no Hermes every hold fails at once and the issue starts as usual; the code (`hold.py`, 466 lines) guards nothing. Issue #540 keeps the question of a judge with no Hermes.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Change nothing outside the files this task names, except a test or a caller that stops working because of a deletion this task names.
- Words. The *old builder* is a run that `muster launch --brief` started with no `--role`: no role, no pipeline, no stored state. An *issue run* is the old builder on a labelled issue: its record is `intake/<card>/launch.json` and it has no `runs/<card>/run.json`. Both kinds are deleted by this plan. These kinds stay and must work as before: a Sandboxed run (a `run.json` with `role`, started with `--role`, `--plan`, `--design` or `--bug`) and a Full access run (`engine/muster/track.py`).
- The word *design* also names things that stay: `muster launch --design`, the design file of a pipeline (`engine/muster/pipeline.py`), the `design-needed` row and record (`intake.need_design`), `engine/prompts/standards/design.md`. Do not touch them.
- Do not change `engine/muster/cleanup.py`, `engine/muster/states.py` or `engine/muster/effects.py`. If a step seems to need that, stop and report.
- Old records stay on disk (`intake/*/launch.json`, `intake/*/held.json`, a `run.json` with no `role`). Code that only reads them where this task says so stays.
- After you delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that is on this task's delete list goes. A caller that is not on the list and that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Prompts. `engine/tests/test_prompts.py` has the test `test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`. When it names a file under `engine/prompts/` that no code reads after your deletion, delete that file, its golden file under `engine/tests/golden/` and its entry in `render` in that test file. Delete a function of `engine/muster/config.py` or `engine/muster/core.py` only when `rg` shows that no code calls it now.
- Tests. Never weaken an assert on behaviour that stays. Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- The guard file is `engine/tests/test_gone.py`. The first task that needs it makes it with this head, and each task adds one test to it first and sees it fail:

```python
"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]
```

- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/hold.py` (deleted), `engine/muster/intake.py`, `engine/muster/events.py`, `engine/muster/cli.py`, `engine/prompts/duplicate-report.md` and `engine/prompts/duplicate-classifier.md` (deleted), `engine/tests/test_hold.py` (deleted), `engine/tests/test_gone.py` (new), and the tests named below.

**Interfaces:** gives `intake.records()`, `intake.resolved(repo, number, event_id)` and `intake.archive(card)` (moved from `hold.py`, bodies unchanged). Task 4 changes `intake.intake()` after you.

**Steps, test first:**

1. Make `engine/tests/test_gone.py` with the head from the rules, and add:

```python
def test_duplicate_holds_are_gone():
    assert not (ROOT / "muster" / "hold.py").exists()
    assert has("events", "duplicate") == []
    assert has("intake", "records", "resolved", "archive") == ["records", "resolved", "archive"]
    assert not (ROOT / "prompts" / "duplicate-report.md").exists()
    assert not (ROOT / "prompts" / "duplicate-classifier.md").exists()
```

   Run it: it fails.
2. Move three functions from `hold.py` into `intake.py`, with their bodies unchanged: `records` (it reads `launch.json` and `held.json` records; write the file name as the string `"held.json"` where it used the constant `HELD`), `resolved` and `archive` (`archive` needs `from . import events` inside the function: `events` imports `intake`'s neighbours lazily, follow how `intake.issue_run` imports it). `records` needs only `core` and `json`, `resolved` calls `records`, and `archive` calls `events.status` and `core.kanban`: move no other name of `hold.py`. They stay because old records on disk still say that an approval event ended (a closed hold, a retired issue run): without `resolved` a tick would start that issue again.
3. In `intake.py` (line numbers are those of the file before your change; run `bash scripts/test-engine.sh tests/test_core.py -q` after this step: every test that names no hold still passes):
   - `close_needed`: call `archive(...)` where it calls `hold.archive(...)`, and remove its `from . import hold`.
   - `recover` (about lines 436-442): delete the seven lines from `from . import hold` to the `return 1` of its `except` (the release of a hold). The line `return recover_card(args.card, args.resend, args.adopt)` stays.
   - `intake()` (the `hold.` names are at about lines 505, 511, 541, 552-555, 569-570 and 577-593): remove `from . import hold`; `failed = hold.sweep(repo, dry)` becomes `failed = False`; `hold.resolved(` becomes `resolved(`; delete the block `if dry and auto and hold.live(repo): ... continue`; delete `if hold.path(task["id"]).is_file(): continue` and its comment; delete the lines from `unjudged = None` to the `continue` after `print(f"... held: possible duplicate ...")`; delete the block `if unjudged: ...` (its `print` and its `core.kanban("comment", ...)`). The call `launched = start_issue(repo, issue, task["id"], event, auto)` stays. Fix the docstring: it names no hold now.
4. In `events.py`: delete the function `duplicate`; in `hook` delete the two `duplicate` branches (the one under `if args.card:` and `if event == "duplicate": return duplicate(...)`); remove `"duplicate"` from `AGENT_RUN`.
5. In `cli.py`: remove `"duplicate"` from `AGENT_RUN` (line 7) and from the `choices` of the `hook` event; delete the `verdict` argument; the help of `url` loses its `duplicate` part; fix the comment near line 136.
6. Delete `engine/muster/hold.py`, the two prompt files, `engine/tests/test_hold.py` (all of it: 33 tests and its helpers), and the golden files `engine/tests/golden/duplicate-classifier.txt`, `duplicate-classifier-input.txt`, `duplicate-report.txt` with their entries in `render` of `engine/tests/test_prompts.py` (and its `hold` import, and the `hold.wire` part of `test_the_standalone_briefs_tell_the_agent_to_run_muster`).
7. Other tests:
   - `engine/tests/test_fail_forever_walk.py`: delete the fixture `holding` and the test `test_hold_reminder_read_back_fails`, the import `from tests.test_hold import fake`, and the docstring lines that name the hold reminder.
   - `engine/tests/test_operating_profile.py`: remove the `hold` import and the `hold.message` part of `test_hooks_subscriptions_and_recover_text_carry_the_profile`.
   - `engine/tests/test_notice_cards.py` `test_each_module_imports_first_with_no_cycle`: drop `"hold"` from its list.
   - `engine/tests/test_cli.py`: delete `test_hook_duplicate_takes_only_same_or_different`; drop the `hook duplicate` rows and cases from `test_parser_accepts` and `test_main_hook_bug_never_fails_the_agent_but_done_says_so`.
   - `engine/tests/test_cleanup.py` `test_a_done_run_whose_worktree_is_gone_is_retired_once` and any other test there that calls `hold.resolved`: call `intake.resolved` (same arguments). Change nothing else in that file.
   - `engine/tests/test_events.py`: delete each test that runs the `duplicate` hook event or calls `events.duplicate` or `hold.` names. Keep the others.
   - `engine/tests/test_core.py`: a test that patches or reads `hold.` names: when it tests a hold, delete it; when it only stubs a hold away, remove the stub.
8. Add to `engine/tests/test_core.py` one test that an old record still ends its approval event (data on disk): write `core.intake_dir() / "t_old" / "launch.json"` with `{"repo": REPO, "issue": 397, "event": 407, "retired": {"at": 1}}` and assert `intake.resolved(REPO, 397, 407) is True` and `intake.resolved(REPO, 397, 408) is False`. Use the fixture the file's other tests use for a data folder (read the nearest test that writes under `core.intake_dir()`).

9. Say in the commit message: a hold that was open before this change (a `held.json` with no closed resolution) is released by no command now; archive its card by hand and put the label on the issue again. The human's machine has none (checked 2026-12-12).

**Verify:** `bash scripts/test-engine.sh tests/test_gone.py tests/test_core.py tests/test_prompts.py tests/test_cli.py tests/test_fail_forever_walk.py tests/test_operating_profile.py tests/test_notice_cards.py tests/test_cleanup.py tests/test_events.py -q && (cd engine && uv run ruff check muster tests)`

## Task 2
**The old builder's design flow is deleted**

**Exists because:** the flow (the agent runs `hook propose`, the coordinator records `recommend-design`, a `design` request answers the agent's approval question) only works for an agent that is not shut in, which is the old builder; a shut-in agent cannot run `muster`. Designs are written with the human in a conversation and a run starts from the approved file (`--design`).

**Model:** opus

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Change nothing outside the files this task names, except a test or a caller that stops working because of a deletion this task names.
- Words. The *old builder* is a run that `muster launch --brief` started with no `--role`: no role, no pipeline, no stored state. An *issue run* is the old builder on a labelled issue: its record is `intake/<card>/launch.json` and it has no `runs/<card>/run.json`. Both kinds are deleted by this plan. These kinds stay and must work as before: a Sandboxed run (a `run.json` with `role`, started with `--role`, `--plan`, `--design` or `--bug`) and a Full access run (`engine/muster/track.py`).
- The word *design* also names things that stay: `muster launch --design`, the design file of a pipeline (`engine/muster/pipeline.py`), the `design-needed` row and record (`intake.need_design`), `engine/prompts/standards/design.md`. Do not touch them.
- Do not change `engine/muster/cleanup.py`, `engine/muster/states.py` or `engine/muster/effects.py`. If a step seems to need that, stop and report.
- Old records stay on disk (`intake/*/launch.json`, `intake/*/held.json`, a `run.json` with no `role`). Code that only reads them where this task says so stays.
- After you delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that is on this task's delete list goes. A caller that is not on the list and that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Prompts. `engine/tests/test_prompts.py` has the test `test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`. When it names a file under `engine/prompts/` that no code reads after your deletion, delete that file, its golden file under `engine/tests/golden/` and its entry in `render` in that test file. Delete a function of `engine/muster/config.py` or `engine/muster/core.py` only when `rg` shows that no code calls it now.
- Tests. Never weaken an assert on behaviour that stays. Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- The guard file is `engine/tests/test_gone.py`. The first task that needs it makes it with this head, and each task adds one test to it first and sees it fail:

```python
"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]
```

- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/decisions.py`, `events.py`, `adhoc.py`, `runs.py`, `inbox.py`, `progress.py`, `core.py`, `cli.py`, `gateway.py`, `channels/shared.py`, `channels/slack.py`, `channels/telegram.py` (all under `engine/muster/`); prompts `design-reply-approve.md`, `design-reply-revise.md`, `design-review-cue.md` (deleted); `docs/surfaces.md`; `engine/skills/coordinate/SKILL.md` and its copy `skills/coordinate/SKILL.md`; `engine/tests/test_gone.py` and the tests named below.

**Interfaces:** after this task no code makes a proposal, a `design:` review card or a request of kind `design`. `events.open_wait` keeps its parameter `proposal` and `events.enqueue` keeps `pin`: both are always `None` now and stay, unused, with the comment `# always None since the design flow went; pull request 2 removes it with the wait card`. Do not remove them from callers, from saved entries or from `bridge.py`.

**Steps, test first:**

1. Add to `engine/tests/test_gone.py` and see it fail:

```python
def test_the_old_builders_design_flow_is_gone():
    assert has("decisions", "recommend_design", "design_card", "settle_design", "_design", "_answer_approval",
               "_give", "_type_design", "_design_done", "DESIGN_LABELS") == []
    assert has("events", "propose", "review", "proposals", "versions", "post_proposal", "attached", "disarm",
               "heading", "gate", "unsaved") == []
    assert has("inbox", "covered") == []
    assert has("core", "REVIEW_CUE") == []
    for name in ("design-reply-approve", "design-reply-revise", "design-review-cue"):
        assert not (ROOT / "prompts" / f"{name}.md").exists()
    from muster import cli
    assert "recommend-design" not in cli.SUBCOMMANDS
```

   Run it: it fails.
2. `cli.py`: remove the `"recommend-design"` entry of `SUBCOMMANDS` and its parser (`sub.add_parser("recommend-design", ...)` and its arguments), `"propose"` from `AGENT_RUN` and from the `hook` event `choices`, and the `propose` part of the `url` help.
3. `decisions.py`: delete everything of the `design` request: the block that starts at the comment `# -- recommend-design:` and ends after `recommend_design` (`DESIGN_LABELS`, `DESIGN_SEND_BACK`, `DESIGN_LEADS`, `DESIGN_CHOICE`, `design_card`, `recommend_design`); `_design`, `words`, `approval_part`, `answered`, `_answer_approval`, `_give`, `settle_design`, `DESIGN_FIELDS`, `_type_design`, `_design_done`, and `_stale` when only they call it; the arm `if req["kind"] == "design": _design(req, boot)` in `_execute`; the design arm of the recovery of an `executing` request (near the end of the file, it calls `_type_design` or `_answer_approval`). `approval_slot` stays (a Full access question can hold an Approval question). `summary_of` stays.
4. `events.py`: delete `proposals`, `versions`, `heading`, `attached`, `post_proposal`, `review`, `disarm`, `propose`, `gate`, `unsaved`. Add `NO_APPROVAL = "This run takes no approval request. Go on with the work. If you cannot go on, write your question to BLOCKED.md and stop."`. In `open_wait` remove the three uses of the proposal (`+ attached(link["card"], proposal)` in the body, the `seen` text, the `disarm` call); the parameter stays as the Interfaces line says. `PROPOSAL_MAX`, `PREVIEW_MAX` and `PR_URL` stay: kept code reads them (`events.asked`, `decisions.read_text`, `decisions.py` about line 374). In `move` (Task 3 deletes that function) delete the arms that call `post_proposal` and `review` (its events `proposal` and `design`), so that no deleted name is called. In `hook`, in the part after the Full access block (Task 3 deletes that part): delete `if event == "propose": return propose(...)`; replace the block from `try: pin, why = gate(...)` to its `return deny(why)` with the four lines below; and in the `try` around `enqueue` delete the inner `except` that calls `unsaved` (the `enqueue` call stays, not wrapped).

```python
    pin = None  # always None since the design flow went
    if event == "notification" and claude.approval(payload):
        log(f"{event} card {card}: approval request denied: {NO_APPROVAL}")
        return deny(NO_APPROVAL)
```

5. `adhoc.py`:
   - `hook`: delete the block `if event == "propose": ...`.
   - `handle`: replace the block from `try: pin, why = events.gate(...)` to its `return events.deny(why)` with:

```python
        if event == "notification" and claude.approval(payload):  # denied before, too: no proposal could be saved
            runs.log(f"{card} hook {event}: approval request denied: {events.NO_APPROVAL}")
            return events.deny(events.NO_APPROVAL)
```

     In the lines after it: `bridge.write_pin(runs.run_dir(card), pin)` becomes `bridge.write_pin(runs.run_dir(card), None)`, and the `try/except` around `events.enqueue(card, event, claude.detail(payload), payload, pin)` becomes the one call `events.enqueue(card, event, claude.detail(payload), payload)`.
   - `deliver`: delete the two blocks `if event == "proposal": ...` and `if event == "design": ...`.
6. `runs.py` (near line 258): `if entry["event"] in ("stop", "design")` loses `"design"`. `core.py`: delete `REVIEW_CUE`.
7. `inbox.py`: delete `covered` and each use of it (in the code that lists and answers the slots of a question, near lines 24-33 and 264); in `reviews` delete the branch `if key.startswith("design:"):` (the next `elif` becomes `if`) and fix its docstring; delete the block at about line 148 that tests `r["kind"] == "design"`; in `sweep` delete the arm that calls `decisions.settle_design` and drop `"design"` from the two tuples `("build", "feedback", "design")`.
8. `progress.py`: in `needs` delete the set `designs`, the block `if slot in left: ... left.remove(slot)` (with `m = mtimes(...)`) and the `design v...` arm of the `else` (a request that is not a question is a permission, a feedback or a build); fix its docstring. In `told` delete the arm `if state == "asking" and actor == "coordinator": ...`. In `who_acts` delete the block `if state == "asking" and actor == "human" and not waits: ... return "coordinator"`. Remove `proposal` and `recommend_design` from the header comment. Do not change the long ladder at the end of `state` (Task 7).
9. `gateway.py` and `channels/`: remove every arm for the kind `design` (`gateway.py` about lines 96, 104, 110, 325-326, 435; `shared.py` 93-157, where one arm reads `events.proposals`; `slack.py` 143, 161, 225, 607; `telegram.py` 294). After it `rg -n '"design"' engine/muster/gateway.py engine/muster/channels` prints nothing. A function that only served a design request goes whole.
10. Delete the three prompt files and the golden files `design-approve.txt`, `design-revise.txt`, `design-revise-typed.txt`, `design-review-cue.txt` (`engine/tests/golden/`) with their `render` entries, and the golden files `engine/tests/golden/cards/design-*.txt`. `design-needed-cue` stays.
11. `docs/surfaces.md`: remove `recommend-design` (`engine/tests/test_surfaces_doc.py`: drop `"recommend-design"` from `NEEDED`). `engine/skills/coordinate/SKILL.md`: remove `muster recommend-design` from the description line (line 3) and delete the steps that review a design version and record it (the text around `muster recommend-design <run card id> --proposal`, about line 316, and each line that sends the reader there). Then `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md` and run `bash hooks/standards.test.sh`.
12. Tests. The tables in this task were made by reading the tests, not by running them, before Task 1 changed anything. Line numbers are from then: find a test by its name. DELETE: the subject of the test is deleted. PORT: the subject stays and only its vehicle is deleted: keep the asserts on the kept behaviour, change the vehicle as the row says. EDIT: a small change. A row about a thing this task does not delete belongs to another task: leave that test as it is. When a table and the steps of this task disagree, the steps win: say so in your report. In `engine/tests/test_decisions.py` the rows at lines 120-155, 840 and 885 (`run_of`, `RUN`, `wire_of`, the adhoc suffix) belong to Task 3. More rows, not in the tables:
   - `engine/tests/test_events.py`: delete each test that calls `propose(`, `events.propose`, `events.review`, `events.proposals`, `events.versions`, reads the `armed` file, or asserts the text "No proposal is saved". Keep the others (Task 3). Add one test there: a `notification` hook with an approval payload is denied with `events.NO_APPROVAL` (follow the nearest test that asserts a denied approval request for how to build the payload).
   - `engine/tests/test_runs.py`: delete `test_a_design_wake_that_keeps_failing_leaves_the_backstop_on`, `test_an_ad_hoc_proposal_is_a_run_card_comment_and_the_next_ask_carries_it`, `test_an_ad_hoc_propose_without_a_run_fails_loudly`, `test_an_ad_hoc_approval_requests_posttooluse_closes_its_wait`, `test_an_ad_hoc_approval_request_whose_outbox_save_fails_is_denied_and_keeps_its_proposal`. Change `test_an_ad_hoc_approval_request_without_a_saved_proposal_is_denied` to assert the denial text `events.NO_APPROVAL` (rename it `test_an_approval_request_of_a_run_is_denied`).
   - `engine/tests/test_progress.py`: delete `test_an_approval_under_review_alone_reads_reviewing_not_needs_your_decision`, `test_a_bundled_approval_counts_only_its_other_questions_while_under_review`, `test_the_open_design_review_is_the_decision_not_the_approval_it_answers`, `test_an_approval_already_reviewed_with_no_review_card_open_needs_your_decision`, `test_a_design_the_coordinator_has_not_reviewed_is_the_coordinators`; port `test_a_separate_question_or_permission_still_needs_your_decision_while_a_plan_is_reviewed` to assert only that `progress.needs` gives `["question", "permission"]` for an open question and an open permission (no proposal, no `state()` call). `PIN` goes when unused.
   - `engine/tests/test_cli.py`: delete `test_recommend_design_takes_its_choices_and_dispatches_to_decisions`; remove `"recommend-design"` from `WIRED`, from `test_a_bug_in_a_subcommand_reaches_the_caller_not_swallowed` and from the words that `test_every_registered_skill_is_inside_the_plugin_folder_and_covers_the_coordinator_commands` needs; drop the `hook propose` rows.
   - `engine/tests/test_kanban_contract.py` `test_a_comment_and_a_create_body_read_back_whole_from_show_json`: its docstring names `events.post_proposal`: name `events.open_wait`.
   - `engine/tests/test_operating_profile.py` `test_an_unknown_other_or_malformed_profile_is_refused`: drop the `hook propose` parameter.
   - `engine/tests/acceptance/test_lifecycle.py` (it runs only with `MUSTER_ACCEPTANCE=1`): delete `test_design_approve`, `test_design_send_back`, `test_design_late_recommendation`, `test_design_v2_while_v1_is_open` and the helpers `propose`, `asks`, `checkpoint_b`, `to_design_card`, `files` when no other test uses them.
   - In the gateway and channel table, the eight tests of `engine/tests/test_gateway.py` that it lists as PORT all make their request with the helper `tg_design` (a design request and its proposal file): delete all eight, do not port them. They are `test_telegram_says_a_failed_document_and_a_restart_sends_only_the_missing_one`, `test_telegram_never_lets_a_local_write_failure_hide_the_card`, `test_telegram_sends_a_file_a_crash_left_unsent`, `test_telegram_shows_an_upload_error_redacted`, `test_telegram_hides_a_secret_hermes_does_not_know_in_an_upload_error`, `test_telegram_keeps_the_detail_message_of_a_request_made_before_documents`, `test_telegram_sends_the_files_again_in_a_recreated_topic`, `test_telegram_says_files_it_could_not_send_to_a_recreated_topic`. They prove how Telegram sends the documents of a design request; that kind of request is gone, and the Telegram surface is deleted in pull request 3 (design, point 1).

**Table: engine/tests/test_decisions.py**

| Line | Name | Verdict |
|---|---|---|
| 120 | show (helper) | unused once the two run_of tests below go |
| 125 | test_run_of_issue_run_takes_the_newest_links_comment | DELETE (the `muster links:` branch of `run_of` is issue-only) |
| 137 | test_run_of_issue_run_without_branch_falls_back_to_the_prefix | DELETE |
| 143 | test_run_of_without_any_run_raises | EDIT: no kanban stub needed if `run_of` stops reading comments |
| 155 | RUN | EDIT: `"kind": "adhoc"` (the issue kind and `build-revision-issue.md` go) |
| 840 | wire_of | EDIT: default `kind="adhoc"`, drop the "hook done" tail |
| 885 | test_an_adhoc_run_gets_the_adhoc_suffix | DELETE (redundant once adhoc is the default) |
| 1282 | save_versions | DELETE (also imported by test_cards) |
| 1290 | design_args | DELETE (also imported by test_cards) |
| 1303 | test_recommend_design_refuses_anything_but_the_newest_version_as_saved | DELETE |
| 1310 | test_recommend_design_creates_a_request_bound_to_the_version | DELETE |
| 1327 | test_judgment_marks_no_choice_and_a_newer_review_stales_the_older | DELETE |
| 1338-1366 | PIN, HEADING, approval, design, APPROVE, REVISE, APPROVED, BOTH, settle, delivered | DELETE |
| 1377 | test_a_tap_answers_the_approval_question_that_carries_the_reviewed_version | DELETE |
| 1397 | test_leave_pending_leaves_the_approval_question_open | DELETE |
| 1405 | test_a_tap_before_the_builder_asks_is_kept_and_given_once_it_asks | DELETE |
| 1420 | test_a_newer_version_cancels_a_tap_the_builder_never_asked_for | DELETE |
| 1434 | test_a_bundled_approval_gets_only_its_part_and_the_other_answer_survives | DELETE |
| 1452 | test_a_human_answer_in_between_stands_and_is_never_retargeted | DELETE |
| 1467 | test_a_question_that_ended_before_the_tap_is_not_answered_again | DELETE |
| 1484 | test_a_question_answered_between_scans_ends_an_early_tap_and_a_later_one_gets_nothing | DELETE |
| 1505 | test_a_question_asked_after_an_early_tap_that_ended_unanswered_ends_it_undelivered | DELETE |
| 1520 | test_a_question_that_ends_before_delivery_says_nothing_was_approved | DELETE |
| 1528 | test_send_back_without_revisions_sends_nothing | DELETE |
| 1534 | test_recover_a_design_tap_answers_once | DELETE |
| 1545 | test_recovery_acts_only_on_the_question_it_chose | DELETE |
| 1557 | test_a_cancelled_question_holding_a_part_is_a_failed_delivery_not_superseded | DELETE |
| 1567 | test_recovery_answers_the_chosen_question_when_it_is_still_open | DELETE |
| 1574 | test_an_earlier_question_answered_alike_does_not_count_as_this_taps_answer | DELETE |
| 1584 | test_recommend_design_refuses_a_version_the_human_already_answered | DELETE |
| 1802 | test_revisions_and_what_each_button_does_survive_a_cap_that_cuts_the_review | DELETE |
| 1816 | test_a_concurrent_step_that_gave_this_reply_is_not_mistaken_for_a_human_answer | DELETE |
| 1828 | test_an_abandoned_ask_with_an_undelivered_part_does_not_block_a_later_tap | DELETE |
| 1839 | test_a_long_review_without_a_summary_is_refused_so_no_card_carries_it_whole | EDIT: drop the `recommend_design` half |
| 1851 | test_a_cards_documents_are_the_pinned_proposal_and_the_whole_review | EDIT: keep the build-documents half; take `slug` from the build request |
| 1874 | typed_design | DELETE |
| 1887 | retries | DELETE |
| 1891 | test_a_design_approval_is_typed_into_a_pane_without_an_ask_dialog | DELETE |
| 1902 | test_a_typed_verdict_to_a_busy_or_gone_agent_offers_a_retry | DELETE |
| 1920 | test_a_typed_verdict_for_a_replaced_version_is_not_sent | DELETE |
| 1928 | test_a_claude_design_approval_still_waits_for_its_question | DELETE |
| 1934 | test_an_interrupted_typed_verdict_never_types_again_on_recovery | DELETE |
| 1945 | test_an_interrupted_typed_verdict_the_hook_saw_is_finished_as_delivered | DELETE |
| 1954 | test_a_typed_revision_to_a_busy_builder_is_what_the_retry_carries | DELETE |
| 1969 | stamp | DELETE |
| 1976 | test_a_pane_answer_before_the_review_request_existed_stops_the_typed_verdict | DELETE |
| 1987 | test_a_typed_verdict_with_no_prompt_since_the_proposal_is_typed | DELETE |
| 1994 | test_a_second_round_verdict_is_typed_after_the_earlier_revise_prompt | DELETE |
| 2004 | test_a_typed_verdict_after_the_pane_answered_the_builder_is_not_typed | DELETE |
| 2012 | test_a_verdict_the_hook_saw_is_delivered_even_when_a_newer_version_came_before_recover | DELETE |

- These tests pass unchanged once `wire_of` defaults to adhoc: 707, 858, 869, 892, 899, 998, and 1232/1238 through `executing_send`.
- After the deletions, check whether the `events` and `hashlib` imports are still used.

**Table: engine/tests/test_cards.py (the test_status_lines row belongs to Task 7)**

| Line | Name | Verdict |
|---|---|---|
| 14 | import of design_args, save_versions | EDIT: remove |
| 25, 28 | DESIGN, REVISIONS | unused after the edits |
| 50 | cards fixture | EDIT: drop the `design` helper |
| 101 | test_decision_cards | EDIT: drop the design-approve/design-revise cards and their golden files |
| 121 | test_settled_cards | EDIT: drop the design loop (131-142) and golden `design-approved.txt`, `design-revisions-sent.txt` |
| 151 | test_status_lines | DELETE (ladder and proposal) with golden `status-lines.txt`, or PORT to `progress.told` lines |
| 169 | test_the_builders_approval_question_while_the_design_is_reviewed | DELETE with golden `design-reviewing-question.txt` |
| 180 | test_decisions_with_their_markdown_files_on_both_platforms | DELETE with golden `design-files-slack.txt`, `design-files-telegram.txt`, `design-files-failed-slack.txt` |

**Table: engine/tests/test_inbox.py**

Delete: 189 test_a_design_card_without_a_request_is_a_review_until_one_exists, 198 test_a_superseded_design_card_is_not_a_review, 204 test_a_design_the_builder_was_asked_directly_is_not_a_review, 334 test_an_approval_a_design_request_covers_is_hidden_and_refused, 343 test_a_covered_approval_is_left_out_and_the_other_questions_are_answered, 376 test_a_covered_approval_in_any_position_is_left_out, 387 test_after_the_design_is_decided_only_the_unanswered_slots_are_listed_and_answered_once, 521 test_sweep_settles_an_executing_design.

- Unused afterwards: `PROPOSAL` (12), `approval` (325), `three` (362), `listed` (371) and the `events` import.
- The permission path stays covered by test_a_permission_deny_with_a_message_reads_back (79) and test_allow_on_a_question_is_refused (89).

**Table: gateway and channel tests (the rows about `"kind": "issue"`, launch.json and `STATES` belong to Tasks 3 and 7)**

There is no `test_telegram*.py`. test_channels, test_channel_host, test_gateway_scans and test_gateway_readiness are untouched.

**tests/test_gateway.py**
- `ask` (63) and `_flush_question` (724): EDIT `"kind": "issue"` → `"adhoc"`.
- EDIT: 130 test_an_open_request_is_presented_once (drop `proposal=`), 932 test_an_answered_build_feedback_or_design_request_is_executed_on_the_pool_with_this_boot (drop `d`), 1025 test_the_first_scan_recovers_executing_requests_of_an_older_boot_once (drop the design request).
- PORT: 2093 test_outside_text_in_the_status_message_is_never_a_link (run.json with issue and title, not launch.json).
- `tg_design` (2237): DELETE.
- DELETE: 2276 test_telegram_attaches_a_design_and_its_review_in_the_runs_topic, 2368 test_telegram_does_not_reread_the_design_once_every_file_arrived, 2389 test_telegram_points_the_approval_at_the_review_and_a_restart_never_brings_it_back.
- PORT to a build request whose review needs a file. I did not verify each one; this is the file-upload behaviour build reviews share: 2297, 2323, 2336, 2346, 2357, 2382, 2444, 2470.

**tests/test_slack.py**
- `STATES` (818) and 833 test_the_diamond_marks_the_working_state_and_no_other drive the ladder: PORT through `got=` states, or DELETE.
- PORT to a run.json record: 952 test_a_parent_headline_is_the_short_title_the_state_and_a_native_issue_link, 1204 test_five_parents_scan_without_opening_a_thread.
- DELETE: 1015, 1030 `edited_plan`, 1038, 1106 `reviewing_plan`, 1112 `approval_ask`, 1118 `design_card`, 1139, 1173, 1187.
- EDIT: 1238 test_an_open_review_is_linked_from_the_thread_parent_above_the_activity (drop the "design-review" param).

**Verify:** `bash scripts/test-engine.sh tests/test_gone.py tests/test_decisions.py tests/test_cards.py tests/test_inbox.py tests/test_events.py tests/test_runs.py tests/test_progress.py tests/test_cli.py tests/test_prompts.py tests/test_surfaces_doc.py tests/test_gateway.py tests/test_slack.py tests/test_operating_profile.py -q && (cd engine && uv run ruff check muster tests)`

## Task 3
**The issue run's hooks and poll are deleted**

**Exists because:** an issue run is served by its own hook path (`events.hook` with no `--card`, `events.replay`, `hook done`) and its own poll (`runs.issue_runs`): a third hook path and a fourth place that decides a state, for a kind of run that Task 4 stops starting.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Change nothing outside the files this task names, except a test or a caller that stops working because of a deletion this task names.
- Words. The *old builder* is a run that `muster launch --brief` started with no `--role`: no role, no pipeline, no stored state. An *issue run* is the old builder on a labelled issue: its record is `intake/<card>/launch.json` and it has no `runs/<card>/run.json`. Both kinds are deleted by this plan. These kinds stay and must work as before: a Sandboxed run (a `run.json` with `role`, started with `--role`, `--plan`, `--design` or `--bug`) and a Full access run (`engine/muster/track.py`).
- The word *design* also names things that stay: `muster launch --design`, the design file of a pipeline (`engine/muster/pipeline.py`), the `design-needed` row and record (`intake.need_design`), `engine/prompts/standards/design.md`. Do not touch them.
- Do not change `engine/muster/cleanup.py`, `engine/muster/states.py` or `engine/muster/effects.py`. If a step seems to need that, stop and report.
- Old records stay on disk (`intake/*/launch.json`, `intake/*/held.json`, a `run.json` with no `role`). Code that only reads them where this task says so stays.
- After you delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that is on this task's delete list goes. A caller that is not on the list and that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Prompts. `engine/tests/test_prompts.py` has the test `test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`. When it names a file under `engine/prompts/` that no code reads after your deletion, delete that file, its golden file under `engine/tests/golden/` and its entry in `render` in that test file. Delete a function of `engine/muster/config.py` or `engine/muster/core.py` only when `rg` shows that no code calls it now.
- Tests. Never weaken an assert on behaviour that stays. Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- The guard file is `engine/tests/test_gone.py`. The first task that needs it makes it with this head, and each task adds one test to it first and sees it fail:

```python
"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]
```

- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/events.py`, `runs.py`, `adhoc.py` (`hook` only), `status.py`, `decisions.py` (`run_of` and the revision text), `cli.py`, the adapters `claude.py`, `codex.py`, `pi.py`, `omp.py` (the attribute `SESSION_END` only); prompt `build-revision-issue.md` (deleted); `engine/tests/contract/status/hermes.json`; `engine/tests/test_gone.py` and the tests named below. Do not change `engine/muster/intake.py` (Task 4) or `engine/muster/progress.py` (Task 7).

**Interfaces:** `muster hook <event>` takes the events `notification`, `prompt`, `session-end`, `stop`, `permission`, `ask` and no other argument but `--card` and `--orchestrator`. With no `--card` it serves a Full access run only. `intake.launch` still exists after this task and nothing serves the run it starts: Task 4 deletes it. An issue run that is live when this ships is no longer shown or served; the human's machine has none (checked 2026-12-12 with `muster status --json`).

**Steps, test first:**

1. Add to `engine/tests/test_gone.py` (add `import argparse` and `import pytest` at the top) and see it fail:

```python
def test_the_issue_runs_hooks_and_poll_are_gone():
    assert has("events", "replay", "move", "AGENT_RUN") == []
    assert has("runs", "issue_runs") == []
    assert not (ROOT / "prompts" / "build-revision-issue.md").exists()
    from muster import cli
    assert not hasattr(cli, "AGENT_RUN")
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    with pytest.raises(SystemExit):
        parser.parse_args(["hook", "done", "https://github.com/o/r/pull/1"])
```

2. `events.py`, function `hook`. Tasks 1 and 2 changed this function before you: find the Full access block with `rg -n "session_name" engine/muster/events.py`. Everything between the new head and that block, and everything after the block, is deleted. The function becomes exactly this head, followed by the body of the Full access block as it is today (from `session = track.session_name(payload)` to its `return bridge.wait(...) if held else 0`), with its indent reduced by one level:

```python
def hook(args):
    if args.card:
        from . import adhoc  # lazy: adhoc imports events at the top of the module
        return adhoc.hook(args)
    event = args.event
    payload = claude.payload(event, sys.stdin.read())
    if claude.ignore(event, payload):
        return 0  # /clear ends a session, but the agent keeps working in the same pane
    core.prepare_env()
    try:
        found = context(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError) as caught:  # an unreadable links file or no git: a hook never fails the agent
        log(f"{event}: {' '.join(str(caught).split())}")
        return 0
    if found is None:
        return 0
    git_dir, link = found
    if link.get("kind") != track.KIND:
        return 0  # the worktree of an issue run from before: that kind of run is deleted, and its hooks do nothing
    # a Full access run: every event is reported; its own agent's dialog is also held
```

   Everything of the old function after the Full access block is deleted (the `ask`, `stop`, `permission`, `prompt`, `done` handling of an issue run, the outbox and the drain).
3. `events.py`, the rest: delete `move`, `replay` and `AGENT_RUN`. `PR_URL`, `PROPOSAL_MAX` and `PREVIEW_MAX` stay (`decisions.py` and `events.asked` read them). In `where` and `muster_pages` delete the branch that serves a link with an `"issue"` key (`adhoc.as_link` removes that key from every run's link, so the branch has no caller left). In `enqueue` remove `**issue` when no caller passes `git_dir=` or `link=` now. `context`, `open_wait`, `close_wait`, `moved`, `drain`, `take`, `walled`, `blocked`, `deny`, `status` stay.
4. `adhoc.py` `hook`: delete the block `if event == "done": ...`.
5. `cli.py`: the `hook` event `choices` are `["notification", "prompt", "session-end", "stop", "permission", "ask"]`; delete the `url` argument and `AGENT_RUN`; where `main` treats an `AGENT_RUN` event differently (near the comment "`done`, `propose` and `duplicate` are run by the pane agent"), keep only what every hook event gets: a hook never fails the agent.
6. `runs.py`: delete `issue_runs` and its call in `flush`. In `flush`, a folder with no `run.json` is skipped: the lines `if pending(card): drain(card)` under `if not (directory / "run.json").is_file():` go, the `continue` stays. In `drain`, the expression `adhoc.deliver(run, entry) if run else events.replay(entry)`: a card with no run record delivers nothing: return at once with the value the function returns when it delivered nothing (read its docstring), with no log and without touching the saved files. After the change of `flush`, only the hook of a run that has a record calls `drain`. `multiplexer_block` and `enqueue` lose `**issue` when no caller passes it. Fix the module docstring (lines 5 and 10 name `events.replay`).
7. `status.py` `records`: read `runs/*/run.json` only (drop the `intake/*/launch.json` glob) and delete code that only a `launch.json` record reached. Fix the docstring.
8. `decisions.py`: `run_of` finds a run by its `run.json` only: delete the branch that reads the newest `muster links:` comment of the card and the branch-prefix fallback; with no `run.json` it raises as it does today when it finds nothing. In the text of a send-back (about line 1625) the tail is always the ad-hoc one (`build-revision-ad-hoc`): delete the `build-revision-issue` arm, the prompt file and the golden file `engine/tests/golden/revision-issue.txt` with its `render` entry. Where a request's run kind is chosen by `"issue" in link` (`rg -n '"issue"' engine/muster/bridge.py engine/muster/decisions.py`), the kind is always `"adhoc"` now: keep the field and write the constant.
9. Adapters: delete the attribute `SESSION_END` from each adapter when `rg -n SESSION_END engine/muster` shows no reader left. `DIALOG` and `ASKED_BY_SHELL` stay.
10. Tests. The tables in this task were made by reading the tests, not by running them, before Task 1 changed anything. Line numbers are from then: find a test by its name. DELETE: the subject of the test is deleted. PORT: the subject stays and only its vehicle is deleted: keep the asserts on the kept behaviour, change the vehicle as the row says. EDIT: a small change. A row about a thing this task does not delete belongs to another task: leave that test as it is. When a table and the steps of this task disagree, the steps win: say so in your report. More rows, not in the tables:
   - `engine/tests/test_events.py`: add `test_a_hook_in_an_old_issue_worktree_does_nothing`: with the fixture link of the file (a link with `"issue"` and no `"kind"`), `events.hook` for `stop` and for `notification` returns 0 and makes no `hermes kanban` call.
   - `engine/tests/test_runs.py`: delete the fixture `issue_run`, the helper `flag_of` and the tests `test_an_issue_run_on_codex_whose_agent_left_is_ended_by_the_multiplexer_check`, `test_an_open_wait_holds_off_the_codex_gone_agent_check`, `test_a_recover_keeps_the_multiplexer_check_flag`, `test_the_multiplexer_check_skips_an_issue_run_that_is_not_live`, `test_a_done_hook_on_a_run_is_refused_without_reading_stdin_or_queueing`. Port these seven, which test `runs.multiplexer_block` (it stays; `adhoc.reconcile` calls it): `test_a_logged_out_issue_run_is_blocked_with_the_multiplexers_reason_on_the_second_flush_and_unblocked_after`, `test_a_gone_pane_or_an_unknown_status_is_no_news_the_block_card_stays`, `test_a_hook_one_flush_late_opens_its_own_card_and_the_sighting_is_dropped`, `test_a_block_the_human_closed_while_the_multiplexer_still_shows_it_is_not_paged_again`, `test_the_multiplexers_reason_is_one_capped_displayed_line_without_a_doubled_stop`, `test_a_block_a_hook_reported_is_not_reported_twice_nor_closed_by_the_multiplexer_check`, `test_standalone_a_logged_out_run_shows_under_blocked_in_decisions_list`. New vehicle: the fixture `run1` with `board["agent"] = "blocked"` through `runs.flush`; the flag is `run.json`'s `multiplexer_blocked`. Rename "issue run" to "run" in their names. In this task `run1` is still a run with no role: that is correct here, Task 6 changes the fixture.
   - `engine/tests/test_cli.py`: drop the `hook done <url>` row of `test_parser_accepts`; in `test_main_config_error` use `["hook", "stop"]` where it used `["hook", "done"]` only if the test still holds for a hook event, else drop that case; in `test_main_hook_bug_never_fails_the_agent_but_done_says_so` drop the `done` cases and rename it `test_main_hook_bug_never_fails_the_agent`.
   - `engine/tests/test_status.py`: delete `test_an_issue_run_is_read_from_intake` and the helper `issue_run`. In `hermes_world` replace `issue_run("t_220")` with a Sandboxed run made the way `files_world` makes its Sandboxed run with a role and a stored state. Then make `engine/tests/contract/status/hermes.json` match: `test_status_fixtures_have_the_shape_the_engine_prints` (`engine/tests/test_contract.py`) compares the shape of the world's output and `(locked_in, role, state, step)` of each run with the file; write the world's output for that run into the file (keep the other entries and the key order).
   - `engine/tests/test_decisions.py`: delete `test_run_of_issue_run_takes_the_newest_links_comment` and `test_run_of_issue_run_without_branch_falls_back_to_the_prefix` and the helper `show` when unused; `test_run_of_without_any_run_raises` needs no kanban stub; `RUN` gets `"kind": "adhoc"`; `wire_of` defaults to `kind="adhoc"` and loses the "hook done" tail; delete `test_an_adhoc_run_gets_the_adhoc_suffix` (the default covers it).
   - `engine/tests/test_bridge.py` `test_question_request_is_created_with_everything_the_plan_lists` and `engine/tests/test_gateway.py` (the helpers `ask` and `_flush_question`): the run kind is `"adhoc"`.

**Table: engine/tests/test_events.py (Task 1 deleted the duplicate tests and Task 2 the proposal tests already)**

**Context.** The `board` fixture's `LINKS` carries `"issue"`, and the `hook()`, `done()` and `ns()` helpers call `events.hook` with no `--card`, so they drive the deleted issue run.

**Why the issue-key EDITs are needed.** `adhoc.as_link` strips `"issue"`. After the change, the issue branches of `events.where` and `events.muster_pages` (which read the intake-dir settings) are dead code.

**PORT (14).** Call `events.open_wait` or `events.close_wait` directly with a run link, as line 465 does: `{k: v for k, v in LINKS.items() if k != "issue"} | {"branch": "fix/x"}`. Or use `test_runs.fire` on a run.
- 122 `test_a_long_question_is_kept_whole`
- 135 `test_a_question_that_starts_like_a_flag_is_passed_as_the_reason`
- 141 `test_a_second_wait_while_one_is_open_makes_no_card`
- 337 `test_a_wait_card_whose_subscribe_failed_is_recorded_and_finished_by_the_next_wait`
- 347 `test_a_wait_card_whose_block_failed_is_archived_when_the_agent_resumes`
- 356 `test_a_block_the_board_ignored_is_read_back_and_logged_not_taken_for_done`
- 364 `test_an_archive_the_board_ignored_is_read_back_and_keeps_the_wait_open_for_a_retry`
- 393 `test_two_racing_notifications_open_one_wait_card`
- 411 `test_a_question_after_done_still_pages`
- 419 `test_no_wait_card_once_the_run_card_is_archived`
- 426 `test_a_wait_opens_while_the_run_card_is_blocked`
- 559 `test_a_stale_empty_wait_marker_is_replaced_and_a_fresh_one_is_left`
- 981 `test_permission_goes_to_the_bridge_before_any_board_call`: vehicle is `adhoc.hook` with event `"permission"` on a `run.json` run; assert `bridge.wait(run_dir, as_link(run), payload)`. Nothing else tests the `--card` permission path.
- 1085 `test_a_permission_prompt_hook_reaches_open_wait_as_bridged`: same vehicle, with `settings.json` in the run directory.

**EDIT (6), plus the `bridge_ready` helper (line 1027).** In `bridge_ready`, drop the `"issue"` branch and always write `git_dir/settings.json`. Then:
- 475 `test_a_wait_card_takes_the_human_title_from_its_links`: use a link without `"issue"`.
- 1044 `test_a_bridged_wait_with_everything_in_place_takes_no_subscription`: drop the `ad_hoc=False` parameter.
- 1051 `test_an_ask_is_paged_by_muster_without_the_bridged_flag`: use the run link.
- 1058 `test_each_missing_condition_keeps_notify_wake`: use the run link, and for "no settings" unlink `git_dir/settings.json`.
- 1071 `test_slack_pages_the_human_itself_too`: use the run link.
- 1078 `test_a_wait_without_a_bridged_question_stays_notify_wake_with_everything_in_place`: use the run link.

**DELETE (the other 90).** Lines 108, 129, 147, 158, 168, 176, 181, 191, 207, 216, 223, 230, 238, 246, 252, 259, 266, 277, 283, 290, 297, 307, 313, 323, 330, 376, 384, 402, 432, 439, 449, 481, 490, 502, 512, 527, 533, 543, 570, 574, 585, 591, 602, 611, 619, 629, 636, 641, 650, 677, 693, 714, 738, 746, 757, 765, 773, 784, 793, 803, 808, 814, 825, 832, 847, 854, 870, 885, 894, 901, 911, 927, 936, 947, 970, 990, 996, 1008, 1119, 1136, 1147, 1157, 1165, 1173, 1179, 1195, 1204, 1214, 1222, 1232.
- They test the issue-run hook, done, replay, propose, the armed-proposal gate and the pin, the issue-run re-review and `intake.links`.
- The kept equivalents live in `test_runs`: 302 (prompt closes the wait), 320 (empty marker), 1149-1238 (re-review) and 1257 (settle).
- The non-proposal gate checks (open wait card, unsent question) have no test left after this. The current tests that exercise them, 870, 885 and 936, are built on proposals. If you want them kept, write new tests through `adhoc.hook`.

**Helpers and imports that become unused:** `hook`, `ns`, `done`, `moves`, `propose`, `ask`, `sha`, `completes`, `denied`, `activity`, `verified`, `REVIEWED`, `REVISED`, `ASK`, the `hashlib`/`progress`/`intake` imports, and the board fixture's `gh pr view` arm and `"head"` key.

**Table: engine/tests/test_kinds.py**

- 842 `test_each_adapter_states_its_multiplexers_and_events`: EDIT to drop the `SESSION_END` assertion. `runs.issue_runs` (`runs.py:342`) is the only reader of `SESSION_END`.
- `DIALOG` stays: `adhoc.py:1325` still reads it.

**Verify:** `bash scripts/test-engine.sh tests/test_gone.py tests/test_events.py tests/test_runs.py tests/test_cli.py tests/test_status.py tests/test_contract.py tests/test_decisions.py tests/test_bridge.py tests/test_gateway.py tests/test_kinds.py tests/test_prompts.py -q && (cd engine && uv run ruff check muster tests)`

## Task 4
**A label whose agent cannot be shut in makes a "start needed" record, and the issue launch is deleted**

**Exists because:** today a labelled issue starts the old builder when the configured agent kind cannot be shut in (for example pi or omp on Orca). The design's point 4: such a label starts nothing, and the human gets a row with the reason and one button that opens a Full access agent. The engine opens no agent itself.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Change nothing outside the files this task names, except a test or a caller that stops working because of a deletion this task names.
- Words. The *old builder* is a run that `muster launch --brief` started with no `--role`: no role, no pipeline, no stored state. An *issue run* is the old builder on a labelled issue: its record is `intake/<card>/launch.json` and it has no `runs/<card>/run.json`. Both kinds are deleted by this plan. These kinds stay and must work as before: a Sandboxed run (a `run.json` with `role`, started with `--role`, `--plan`, `--design` or `--bug`) and a Full access run (`engine/muster/track.py`).
- The word *design* also names things that stay: `muster launch --design`, the design file of a pipeline (`engine/muster/pipeline.py`), the `design-needed` row and record (`intake.need_design`), `engine/prompts/standards/design.md`. Do not touch them.
- Do not change `engine/muster/cleanup.py`, `engine/muster/states.py` or `engine/muster/effects.py`. If a step seems to need that, stop and report.
- Old records stay on disk (`intake/*/launch.json`, `intake/*/held.json`, a `run.json` with no `role`). Code that only reads them where this task says so stays.
- After you delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that is on this task's delete list goes. A caller that is not on the list and that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Prompts. `engine/tests/test_prompts.py` has the test `test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`. When it names a file under `engine/prompts/` that no code reads after your deletion, delete that file, its golden file under `engine/tests/golden/` and its entry in `render` in that test file. Delete a function of `engine/muster/config.py` or `engine/muster/core.py` only when `rg` shows that no code calls it now.
- Tests. Never weaken an assert on behaviour that stays. Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- The guard file is `engine/tests/test_gone.py`. The first task that needs it makes it with this head, and each task adds one test to it first and sees it fail:

```python
"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]
```

- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/intake.py`, `engine/muster/inbox.py`, `engine/prompts/issue-dispatch.md` (deleted; and what the orphan rule names), `engine/tests/test_core.py`, `engine/tests/test_inbox.py`, `engine/tests/test_runs.py` (one test), `engine/tests/test_status.py` and `engine/tests/contract/status/files.json` (one row), `engine/tests/test_gone.py`.

**Interfaces:** gives the record `<intake dir>/<card>/start-needed.json` = `{"card", "repo", "issue", "title", "event", "reason"}` and the row of `inbox.reviews` (so of `muster status --json` and `muster decisions list --json`, under `reviews`): `{"kind": "start-needed", "run_card": <card>, "card": <card>, "repo": <owner/name>, "issue": <number>, "title": <text>, "reason": <text>}`. Task 5 reads that row in Home. The row goes when the label is removed or the issue closes (the tick closes the record), when the agent kind can be shut in again (the next tick starts a run), or when a live Sandboxed run names the issue. A Full access track does not remove it in the engine: its record names no issue. Home hides the row while an open pull request of a track closes the issue.

**Steps, test first:**

1. Add to `engine/tests/test_gone.py` and see it fail:

```python
def test_the_issue_launch_is_gone():
    assert has("intake", "launch", "relaunch", "recover_card", "brief", "links", "intake_known") == []
    assert has("intake", "need_start", "start_needed", "unwalled_reason") == ["need_start", "start_needed", "unwalled_reason"]
    assert not (ROOT / "prompts" / "issue-dispatch.md").exists()
```

2. In `engine/tests/test_core.py`: delete the autouse fixture `old_route`. In the helper `start_run` replace `monkeypatch.setattr(intake, "sandboxed", lambda: True)` with `monkeypatch.setattr(intake, "unwalled_reason", lambda: None)`. Add these tests next to `test_a_labelled_bug_is_started_with_the_issue_as_data` and see them fail:

```python
def test_a_label_whose_agent_cannot_be_shut_in_starts_nothing_and_records_start_needed(tmp_path, monkeypatch, capsys):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    monkeypatch.setattr(intake, "unwalled_reason", lambda: "omp cannot be shut in on Orca")
    assert tick() == 0
    assert not any(c[0] == "launch_run" for c in calls)
    assert not any(isinstance(c, list) and c[:3] == ["herdr", "agent", "start"] for c in calls)
    record = json.loads((core.intake_dir() / "t_abc123" / "start-needed.json").read_text())
    assert (record["repo"], record["issue"], record["reason"]) == (REPO, 397, "omp cannot be shut in on Orca")
    assert "start needed: omp cannot be shut in on Orca" in capsys.readouterr().out
    assert tick() == 0  # a second tick comes to need_start again: the same record, and it is not said again
    out = capsys.readouterr().out
    assert "start needed" not in out and "card exists" not in out


def test_a_start_needed_record_goes_when_a_run_can_take_the_issue(tmp_path, monkeypatch):
    calls = []
    start_run(tmp_path, monkeypatch, calls, labels=("bug",))
    monkeypatch.setattr(intake, "unwalled_reason", lambda: "omp cannot be shut in on Orca")
    assert tick() == 0
    monkeypatch.setattr(intake, "unwalled_reason", lambda: None)  # the agent kind was changed
    assert tick() == 0
    assert [c for c in calls if c[0] == "launch_run"]
    assert not (core.intake_dir() / "t_abc123" / "start-needed.json").exists()
```

   The second tick reaches `start_issue` again: the card exists, is `ready`, and has no `launch.json`, no `run.json` and no settled design-needed record, so the condition in `intake()` that prints `card exists` is false. `start_run(tmp_path, monkeypatch, calls, launch=None, **world)` passes `labels=`, `subs=` and `card_age=` on to `fake_world`. If the second tick prints `card exists` in your run, the fake world answered the create of the card differently: read `fake_world` and fix the world of the test (as `test_a_second_tick_leaves_a_waiting_design_needed_card_alone` sets it), not the code.
3. `intake.py`, new code (put it where `sandboxed` and `needed` are):

```python
START_NEEDED = "start-needed.json"  # <intake dir>/<card>/start-needed.json: a labelled issue no Sandboxed run can take (need_start)


def unwalled_reason():
    """Why a labelled issue cannot start a Sandboxed run with the configured agent kind, or None when it can."""
    from . import roles

    kind = config.settings["agent_kind"]
    if kind not in roles.ROLE_KINDS:
        return f"{kind} cannot be shut in: only {', '.join(roles.ROLE_KINDS)} can"
    refusal = roles.multiplexer_refusal(kind)
    return " ".join(str(refusal).split()) if refusal else None


def sandboxed():
    """True when the configured agent kind can be shut in on this multiplexer: a labelled issue then starts a Sandboxed run."""
    return unwalled_reason() is None


def start_needed(card):
    """The card's "start needed" record, or None."""
    try:
        return json.loads((core.intake_dir() / card / START_NEEDED).read_text())
    except (OSError, ValueError):
        return None


def need_start(repo, issue, card, event, reason):
    """A labelled issue whose agent kind cannot be shut in starts nothing, and the engine opens no Full access agent. Record
    it: inbox.reviews lists the record as a row of kind start-needed, and Home shows it with the button "Start it with Full
    access". Safe to repeat: the same record is saved and said once."""
    number, path = issue["number"], core.intake_dir() / card / START_NEEDED
    record = {"card": card, "repo": repo, "issue": number, "title": issue["title"], "event": event["id"], "reason": reason}
    if start_needed(card) != record:
        path.parent.mkdir(parents=True, exist_ok=True)
        core.save_json(path, record)
        print(f"{repo}#{number} task {card}: start needed: {reason}")
    return True


def start_issue(repo, issue, card, event, auto=None):
    """Start what a newly approved issue gets: True from the route that took it, None after blocking the card."""
    reason = unwalled_reason()
    if reason:
        started = need_start(repo, issue, card, event, reason)
    else:
        (core.intake_dir() / card / START_NEEDED).unlink(missing_ok=True)  # the agent kind changed since: a run takes it now
        started = (start_bug_run(repo, issue, card, event) if auto or is_bug(issue)
                   else need_design(repo, issue, card, event))
    if started:
        replace_needed(repo, issue["number"], card)
    return started
```

   These replace the old `sandboxed` and `start_issue`.
4. `intake.py`, changes:
   - `replace_needed` and the loop in `intake()` that closes a "design needed" record whose issue left the list: both read `*/needed.json` today; make each read both file names (`for name in (NEEDED, START_NEEDED): for file in sorted(core.intake_dir().glob(f"*/{name}"))`). In their `print` lines say `design-needed card` for `NEEDED` and `start-needed record` for `START_NEEDED`. `close_needed` works for both (a start-needed record has no `cue`).
   - `intake()`, the dry-run lines: replace the two blocks `if dry and sandboxed(): ...` and `if dry: ... would launch ...` with:

```python
            if dry:
                reason = unwalled_reason()
                what = (f"ask you to start it with Full access ({reason})" if reason
                        else "start a bug run" if auto or is_bug(issue) else "ask for a design")
                print(f"{repo}#{number} would {what}{' (automatic)' if auto else ''}: {repo}#{number}@{event['id']}")
                continue
```

   - `intake()`, after `launched = start_issue(...)`: keep `if launched is None: failed = True` and delete the rest of that tail (`if launched is True: continue`, `state, pane = launched` and its `print`). The condition that skips a card that exists keeps its `launch.json` clause: it reads an old record. Fix the docstrings of `intake` and of the module: no pane is started here.
   - `recover`: replace `return recover_card(args.card, args.resend, args.adopt)` with:

```python
        print(f"muster recover: {args.card}: no run record (runs/{args.card}/run.json); an issue run from before is not "
              f"resumed: put the label on the issue again", file=sys.stderr)
        return 1
```

   - Delete `brief`, `intake_known`, `links`, `relaunch`, `step_of`, `launch`, `recover_card`, and a helper that only they used. `card_argv`, `approved_by` (when `card_argv` uses it), `issue_card`, `issue_data`, `timeline`, `approve`, `records`, `resolved`, `archive`, `started_run`, `issue_run`, `waiting`, `needed`, `need_design`, `start_bug_run`, `start_failed` stay.
5. `inbox.py` `reviews`: after the `for card in cards:` loop and before `return found`:

```python
    for file in sorted(core.intake_dir().glob(f"*/{intake.START_NEEDED}")):  # no card stands for this row: the record is the row
        rec = intake.start_needed(file.parent.name)
        if (rec and not (config.data_dir() / "runs" / rec["card"] / "run.json").is_file()
                and not intake.issue_run(rec["repo"], rec["issue"])):
            found.append({"kind": "start-needed", "run_card": rec["card"], "card": rec["card"], "repo": rec["repo"],
                          "issue": rec["issue"], "title": rec["title"], "reason": rec["reason"]})
```

   `inbox.py` imports `core` and `config` at the top, and `reviews` already imports `intake` inside the function: add no import. Add the kind to the docstring. In `engine/tests/test_inbox.py` add two tests: a saved record gives exactly that row; a record whose issue a live run already names (a `run.json` with the same `repo` and `issue` and a card that is `ready`) gives none. Follow how the file's tests of the `design-needed` row or of `reviews` build the cards and the data folder.
6. `engine/tests/test_core.py`: do the table below. The tables in this task were made by reading the tests, not by running them, before Task 1 changed anything. Line numbers are from then: find a test by its name. DELETE: the subject of the test is deleted. PORT: the subject stays and only its vehicle is deleted: keep the asserts on the kept behaviour, change the vehicle as the row says. EDIT: a small change. A row about a thing this task does not delete belongs to another task: leave that test as it is. When a table and the steps of this task disagree, the steps win: say so in your report. Where a row says PORT to `tests/test_runs.py` for the base-branch tests (`launched_base`): port only when `rg -n "base_of|origin/HEAD" engine/tests --glob "!test_core.py"` shows no test of the same case for `adhoc.launch_run`; else delete and name the covering test in the commit message. The table's last line asks for one new test: step 2 has it.
7. `engine/tests/test_runs.py` `test_core_recover_dispatches_to_runs`: drop the `intake.recover_card` stub and the `t_issue` half, and assert that `recover` of a card with no `run.json` returns 1.
8. The contract fixture: in `engine/tests/test_status.py` `files_world` save one record with `core.save_json(core.intake_dir() / "t_5eed0001" / "start-needed.json", {"card": "t_5eed0001", "repo": "o/r", "issue": 541, "title": "Fix the label parser", "event": 9, "reason": "omp cannot be shut in on Orca"})` (make the folder first), and add the row `{"kind": "start-needed", "run_card": "t_5eed0001", "card": "t_5eed0001", "repo": "o/r", "issue": 541, "title": "Fix the label parser", "reason": "omp cannot be shut in on Orca"}` to `reviews` in `engine/tests/contract/status/files.json`. `tests/test_contract.py` then passes; so must `node --test herdr/mods/forge/contract.test.js herdr/mods/forge/model.test.js`.
9. Prompts: delete `engine/prompts/issue-dispatch.md` and the golden files `issue-bug-human-bot.txt`, `issue-feature-auto-nonote.txt`, `issue-feature-human-nobot.txt` with their `render` entries; then the orphan rule. In `engine/tests/test_prompts.py` delete `test_the_workflow_override_replaces_the_bundled_workflow_in_the_brief` when `intake.brief` was its only subject, and remove the `intake.brief` parts of `test_both_briefs_carry_the_dependency_setup_section`, `test_the_standalone_briefs_tell_the_agent_to_run_muster` and `test_a_kind_without_an_ask_dialog_asks_by_hook_notification` (their `adhoc.footer` parts stay until Task 6).

**Table: engine/tests/test_core.py**

| Line | Name | Verdict |
|---|---|---|
| 28 | `old_route` (autouse fixture) | DELETE |
| 155 | `test_the_brief_names_bug_or_feature_and_never_carries_issue_text` | DELETE |
| 170 | `test_the_brief_without_a_bot_names_no_login` | DELETE |
| 175 | `test_brief_has_workflow_and_no_tally` | DELETE |
| 182 | `test_brief_keeps_forbidden_list` | DELETE |
| 188 | `test_the_brief_carries_the_production_note_or_says_there_is_none` | DELETE |
| 196 | `test_both_briefs_carry_the_note_and_the_activation_rule` | DELETE (`intake.brief` and `adhoc.footer` both go) |
| 282 | `test_an_approved_issue_gets_one_card_one_subscription_and_one_agent_pane` | PORT: `start_run(..., labels=("bug",))`; keep one `create`, no `--assignee`/`dispatch`, the subscribe flags, "#5 skipped", no "#6" |
| 351 | `launched_base` (helper) | DELETE |
| 363 | `test_a_repo_whose_default_branch_is_master_launches_from_master` | PORT to `test_runs` `launch(clone)` (`adhoc.launch_run` uses `launcher.base_of` with the configured base, `adhoc.py:934`) |
| 372 | `test_an_at_base_suffix_wins_over_origin_head` | PORT, as above |
| 381 | `test_an_unset_origin_head_is_set_from_the_remote_once` | PORT, as above |
| 388 | `test_no_origin_head_and_no_suffix_launches_from_main_and_records_why` | PORT, as above |
| 396 | `test_an_existing_card_launches_nothing` | DELETE (covered by 1181) |
| 406 | `test_a_ready_card_a_killed_tick_left_without_a_launch_is_launched` | PORT: `start_run(card_age=60, labels=("bug",))`; assert `launch_run` called once |
| 428 | `test_dry_run_prints_what_would_launch_and_writes_nothing` | PORT: move its "no create, only gh/kanban calls" assertions into 1222 |
| 437 | `test_a_failed_launch_step_blocks_the_card_with_the_step_and_exits_one` | DELETE (1212 covers it) |
| 450 | `test_an_existing_worktree_for_the_branch_blocks_instead_of_launching_a_second_pane` | DELETE |
| 461 | `test_a_subscription_that_does_not_read_back_blocks_the_card` | PORT: `start_run(subs=[])`; assert `t_abc123` blocked |
| 477 | `test_cards_subscribe_the_configured_group_with_the_configured_user` | PORT: `start_run(labels=("bug",), subs=[group sub])` |
| 490 | `test_a_group_subscription_that_reads_back_as_a_dm_blocks_the_card` | PORT, same vehicle |
| 499 | `test_a_missing_telegram_home_blocks_the_card_without_printing_env` | PORT, same vehicle |
| 508 | `test_an_assigned_card_on_readback_blocks_instead_of_launching` | DELETE (the readback exists only in `intake.launch`) |
| 517 | `test_a_missing_bot_gh_config_blocks_the_card` | DELETE |
| 571 | `test_a_failing_repository_is_reported_and_the_rest_still_run` | PORT: `start_run`; assert the "design needed" line instead of "pane w1:p2" |
| 592 | `test_one_issue_with_a_failing_timeline_is_named_and_the_next_issue_still_runs` | PORT, same |
| 603 | `test_the_card_is_subscribed_before_its_readback_so_a_readback_failure_still_pings` | DELETE |
| 612 | `test_a_readback_with_no_task_blocks_the_card` | DELETE |
| 622 | `test_a_block_that_itself_fails_is_printed_for_the_cron_log` | DELETE (`start_failed` suppresses the error) |
| 637, 642, 651 | `pane_envs`, `test_pane_env_with_bot`, `test_pane_env_without_bot` | DELETE (pane env stays covered by `test_runs` 747) |
| 659 | `assert_auto_mode` (helper) | DELETE |
| 669, 715 | `Recovery`, `failed` | DELETE |
| 720, 733, 750, 757, 764 | `test_recover_resumes_under_the_same_approval_and_unblocks_once`, `test_recover_refuses_a_revoked_or_superseded_manual_approval`, `test_recover_refuses_an_issue_whose_branch_already_has_a_pull_request`, `test_recover_refuses_a_session_that_ended_after_its_launch`, `test_recover_waits_behind_a_concurrent_one_and_sends_nothing_twice` | DELETE |
| 771 | `test_recover_of_a_card_without_a_launch_record_says_how_to_relaunch` | EDIT: assert the new refusal text for a card with no `run.json` |
| 778 | `test_recover_of_a_record_without_a_launch_says_so_without_a_traceback` | DELETE |
| 785 | `test_a_new_label_reuses_the_checkout_an_earlier_card_of_the_issue_left` | DELETE (`intake_known`) |
| 802 | `test_a_left_over_branch_with_no_commits_relaunches_from_current_main` | DELETE |
| 810 | `test_pane_env_expands_a_tilde_gh_config_dir` | EDIT: drop the `intake.brief` line |
| 958 | `test_an_automatic_brief_and_card_say_the_bot_approved_it` | EDIT: drop the brief half, keep the `card_argv` half |
| 987 | `test_a_bot_approved_issue_launches_as_a_bug_attributed_to_the_bot` | PORT: `start_run` plus `bot_world`; assert `launch_run` got `bug=pipeline.BUG_FROM_ISSUE` and the create body has "Label event 407." |
| 1001 | `test_dry_run_says_an_issue_would_launch_automatically` | PORT: expect "would start a bug run (automatic)" |
| 1014 | `test_recover_of_an_automatic_launch_keeps_the_bot_attribution` | DELETE |
| 1023 | `test_recover_refuses_an_automatic_launch_a_human_relabeled` | DELETE |
| 1029 | `test_an_issue_launch_asks_for_its_topic_before_subscribing_in_it` | PORT: `start_run(labels=("bug",))`; `start_bug_run` also calls topic, then subscribe |
| 1114 | `test_the_old_builders_brief_file_never_holds_issue_text` | DELETE |

- **Helpers that become unused:** the `steps` import and `assert_auto_mode`. `fake_world`, `blocks`, `bot_world`, `GROUP` and `use_group` stay because the PORTs use them.
- **Add one new test:** with `sandboxed()` False, a label writes a "start needed" record and starts nothing.

**Verify:** `bash scripts/test-engine.sh tests/test_gone.py tests/test_core.py tests/test_inbox.py tests/test_runs.py tests/test_status.py tests/test_contract.py tests/test_prompts.py -q && (cd engine && uv run ruff check muster tests)`

## Task 5
**Home, web Home and the coordinate skill show "start needed"**

**Exists because:** Task 4 makes the row; with no surface the human never learns that a labelled issue waits, or why. The engine opens no Full access agent, so the button is Home's.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Change nothing outside the files this task names, except a test or a caller that stops working because of a deletion this task names.
- Words. The *old builder* is a run that `muster launch --brief` started with no `--role`: no role, no pipeline, no stored state. An *issue run* is the old builder on a labelled issue: its record is `intake/<card>/launch.json` and it has no `runs/<card>/run.json`. Both kinds are deleted by this plan. These kinds stay and must work as before: a Sandboxed run (a `run.json` with `role`, started with `--role`, `--plan`, `--design` or `--bug`) and a Full access run (`engine/muster/track.py`).
- The word *design* also names things that stay: `muster launch --design`, the design file of a pipeline (`engine/muster/pipeline.py`), the `design-needed` row and record (`intake.need_design`), `engine/prompts/standards/design.md`. Do not touch them.
- Do not change `engine/muster/cleanup.py`, `engine/muster/states.py` or `engine/muster/effects.py`. If a step seems to need that, stop and report.
- Old records stay on disk (`intake/*/launch.json`, `intake/*/held.json`, a `run.json` with no `role`). Code that only reads them where this task says so stays.
- After you delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that is on this task's delete list goes. A caller that is not on the list and that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Prompts. `engine/tests/test_prompts.py` has the test `test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`. When it names a file under `engine/prompts/` that no code reads after your deletion, delete that file, its golden file under `engine/tests/golden/` and its entry in `render` in that test file. Delete a function of `engine/muster/config.py` or `engine/muster/core.py` only when `rg` shows that no code calls it now.
- Tests. Never weaken an assert on behaviour that stays. Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- The guard file is `engine/tests/test_gone.py`. The first task that needs it makes it with this head, and each task adds one test to it first and sees it fail:

```python
"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]
```

- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Before you change a file:** read `herdr/mods/forge/AGENTS.md` (for `herdr/mods/forge/`) and `home/AGENTS.md` (for `home/`), as the repository's `AGENTS.md` says.

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/AGENTS.md`, `home/AGENTS.md`, `engine/skills/coordinate/SKILL.md` and its copy `skills/coordinate/SKILL.md`.

**Interfaces:** takes the row of `reviews` in `muster status --json`: `{"kind": "start-needed", "run_card", "card", "repo", "issue", "title", "reason"}` (Task 4). It follows the "design needed" row, which has the same fields without `reason` and the kind `design-needed`: `model.js` keeps such rows as `needed`, `homeGroups` puts them in Needs you, `homeRow` draws them, `designStep(it)` gives the button, `main.js` `designStart` and `home/server.js` open the agent.

**Steps, test first:**

1. `herdr/mods/forge/model.test.js`: the test `design needed: only that review kind is kept, ...` expects `st.needed` entries: they gain `kind: "design-needed"` and `reason: ""`. Then add, next to it, and see it fail:

```js
test("start needed: the row says why no Sandboxed run can start, and its button starts the issue with Full access", () => {
  const row = { kind: "start-needed", run_card: "t_9", card: "t_9", repo: "o/r", issue: 541, title: "Fix the label parser", reason: "omp cannot be shut in on Orca" };
  const st = runs({ api: 3, runs: [], requests: [], reviews: [row] }, "files");
  assert.deepEqual(st.needed, [{ backend: "files", kind: "start-needed", card: "t_9", run_card: "t_9", repo: "o/r", issue: 541, title: "Fix the label parser", reason: "omp cannot be shut in on Orca" }]);
  const g = homeGroups({ repos: [{ root: "/c/r", on: null, nwo: "o/r", tracks: [] }], assigned: [], muster: { "": { runs: [], requests: [], needed: st.needed } } });
  const [it] = g.find((x) => x.key === "needs").items;
  assert.equal(homeRow("needs", it).meta, "r · omp cannot be shut in on Orca");
  assert.deepEqual(designStep(it), { label: "Start it with Full access", task: { skill: "start", args: "#541 --build-with full-access" } });
  assert.equal(designStep({ needed: { ...st.needed[0], kind: "design-needed" } }).label, "Write the design");
});
```

   Import `designStep` in the test file when it is not imported yet. The shapes of `repos` and `muster` and the `r · ` start of `meta` are those of the design-needed test above it.
2. `model.js`:
   - In `runs`, the line `const needed = list(status.reviews).filter((v) => v?.kind === "design-needed" && ...`: accept both kinds (`(v?.kind === "design-needed" || v?.kind === "start-needed")`) and add to the mapped object `kind: v.kind` (after `backend`) and `reason: str(v.reason) ?? ""` (last).
   - `designStep` becomes:

```js
export const designStep = (it) => it.needed.kind === "start-needed"
  ? { label: "Start it with Full access", task: { skill: "start", args: `#${it.needed.issue} --build-with full-access` } } // no --mode: the repository's dev-loop file names the mode
  : { label: "Write the design", task: { skill: "brainstorm", args: designArgs(it.needed.issue) } };
```

   - `homeRow`, the `if (it.needed)` line: its `meta(...)` becomes `meta(it.needed.kind === "start-needed" ? (it.needed.reason || "no Sandboxed run can start") : "needs a design before it can be built")`.
3. `main.js` `designStart(it)` and `home/server.js` call `designStep(it)` and need no code change. Fix the comment at the end of `designStart`: for a start-needed row the agent starts the issue with /forge:start and Full access.
4. One line each in `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` where the "design needed" row or `designStep` is described (`rg -n -i "design needed|designStep|Write the design" herdr/mods/forge/AGENTS.md home/AGENTS.md`): a row of kind `start-needed` is drawn the same way, says the engine's reason, and its button "Start it with Full access" opens an agent on the issue with /forge:start. When neither file describes the row, add the line to `herdr/mods/forge/AGENTS.md` only, under what Start work starts.
5. `engine/skills/coordinate/SKILL.md`: after the paragraph that starts `**A "design needed" card.**` (about line 72) add this paragraph, then `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`:

```text
**A "start needed" row.** A row of kind `start-needed` under `reviews` is a labelled issue that no sandboxed run can take: its `reason` says why (the agent kind cannot be shut in on this multiplexer). Nothing was started. Tell the human the issue and the reason, and that Home has the button "Start it with Full access". Start nothing yourself. When the human asks you to start it, start work on the issue in a conversation that has full access. The row goes when the label is removed, when the issue closes, or when a sandboxed run takes the issue. Home hides it while a pull request that closes the issue is open.
```

   Write the paragraph into the file as it stands here.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js home/*.test.js && bash hooks/standards.test.sh`

## Task 6
**A launch with no role is refused, and the code for a run with no role is deleted**

**Exists because:** `muster launch --brief` with no `--role` is the old builder: an agent that is not shut in, with no stored state, no verify inside a wall and no publish by muster. Every surface already starts a small job with `--role coder --verify` (Home's `runArgv`, the skills: "Never pass `--brief` without `--role`").

**Model:** opus

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Change nothing outside the files this task names, except a test or a caller that stops working because of a deletion this task names.
- Words. The *old builder* is a run that `muster launch --brief` started with no `--role`: no role, no pipeline, no stored state. An *issue run* is the old builder on a labelled issue: its record is `intake/<card>/launch.json` and it has no `runs/<card>/run.json`. Both kinds are deleted by this plan. These kinds stay and must work as before: a Sandboxed run (a `run.json` with `role`, started with `--role`, `--plan`, `--design` or `--bug`) and a Full access run (`engine/muster/track.py`).
- The word *design* also names things that stay: `muster launch --design`, the design file of a pipeline (`engine/muster/pipeline.py`), the `design-needed` row and record (`intake.need_design`), `engine/prompts/standards/design.md`. Do not touch them.
- Do not change `engine/muster/cleanup.py`, `engine/muster/states.py` or `engine/muster/effects.py`. If a step seems to need that, stop and report.
- Old records stay on disk (`intake/*/launch.json`, `intake/*/held.json`, a `run.json` with no `role`). Code that only reads them where this task says so stays.
- After you delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that is on this task's delete list goes. A caller that is not on the list and that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Prompts. `engine/tests/test_prompts.py` has the test `test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`. When it names a file under `engine/prompts/` that no code reads after your deletion, delete that file, its golden file under `engine/tests/golden/` and its entry in `render` in that test file. Delete a function of `engine/muster/config.py` or `engine/muster/core.py` only when `rg` shows that no code calls it now.
- Tests. Never weaken an assert on behaviour that stays. Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- The guard file is `engine/tests/test_gone.py`. The first task that needs it makes it with this head, and each task adds one test to it first and sees it fail:

```python
"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]
```

- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/adhoc.py`, `engine/muster/runs.py` (one guard in `flush`), `engine/muster/cli.py` (help text), `engine/muster/core.py` (`ask_text`), prompts `ad-hoc-run.md`, `ask-the-human.md`, `ask-the-human-plain.md` (deleted, and what the orphan rule names: expect `dependency-setup.md`, `no-production-note.md`, `activation-handoff.md`, `builder-workflow.md` and `config.production_note`, `config.workflow_text`, `config.workflow_path` with the setting `workflow_prompt_file`, each only when `rg` shows no reader left), `engine/tests/acceptance/test_lifecycle.py` (deleted), `engine/tests/contract/status/files.json`, `engine/tests/test_gone.py` and the tests named below.

**Interfaces:** `adhoc.launch_run(...)` raises `core.LaunchError` when it is given none of `role`, `plan`, `design`, `bug`, `tasks` (`conflicts.notice` in `engine/muster/conflicts.py` starts the fix run of a merge conflict with `tasks=` and `lands=` and no role: it must still start). Every run that muster works on has `run["role"]` (a pipeline run sets `"coder"` or `"debugger"` itself). An old `run.json` with no `role` and no `pipeline` can still be on disk: the flush skips it.

**Steps, test first:**

1. Add to `engine/tests/test_gone.py` and see it fail:

```python
def test_a_run_with_no_role_is_gone():
    from muster import adhoc, core
    with pytest.raises(core.LaunchError, match="--brief needs --role"):
        adhoc.launch_run("/nowhere", "fix/x", "T", "/nowhere/brief.md")
    try:  # conflicts.notice gives tasks and no role: it fails later, on the clone that does not exist, never on the role
        adhoc.launch_run("/nowhere", "fix/x", "T", None, tasks=[{"verify": "true", "model": "sonnet"}], lands={})
    except Exception as error:  # noqa: BLE001 - any later failure will do
        assert "--brief needs --role" not in str(error)
    assert has("adhoc", "footer") == [] and has("core", "ask_text") == []
    for name in ("ad-hoc-run", "ask-the-human", "ask-the-human-plain"):
        assert not (ROOT / "prompts" / f"{name}.md").exists()
```

   `import pytest` is at the top of the file since Task 3: add it when it is missing. The refusal must come before `launch_run` reads the clone or the brief (the test gives paths that do not exist).
2. `adhoc.launch_run`: as the first statements of the function body (before any read of `clone`), add:

```python
    if not (role or plan or design or tasks or bug is not None):  # tasks: conflicts.notice starts its fix run with them
        raise core.LaunchError("--brief needs --role coder or --role debugger: muster starts no run without a role")
```

   Then simplify what this makes constant in `launch_run` and in the code it calls: `role` is always set after the block that gives a `--plan`, `--design` or `--bug` run its role, so `if role:` blocks lose their test and their else-arms (about lines 884-887, 910-920, 936, 945, 1042-1044, 1056-1058 before Task 1), and the error `--verify needs --role` can no longer be reached: delete it.
3. `adhoc.py`, the arms for a run with no role. Each place tests `run.get("role")` (or a local `role`): keep the role arm, delete the other. The places (line numbers from before Task 1; find them with `rg -n 'get\("role"\)|if role|else footer|verify\(run\)' engine/muster/adhoc.py`):
   - `verify` (about line 78): the whole function, when `rg` shows that only `deliver`'s no-role arm called it. `complete` stays when a caller is left.
   - `end_wait` (about line 126): `if not over and (run.get("role") or run.get("pipeline") or not wait_says(marker.parent, IDLE)): return` becomes `if not over: return`; the `if not over: runs.enqueue(card, "stop", ...)` after it can then never run: delete it. Fix the docstring (the idle page of an ad-hoc run with no role is gone). `wait_says` goes when unused.
   - the notes tuple (about line 192): always `(STALLED, note_text(run["role"]))`.
   - `deliver` (about lines 277-312): `if role:` under `if run_card_status == "done":` loses its test; `pr, why = finish(run) if role else verify(run)` becomes `pr, why = finish(run)`. The `idle` and `session-end` handling after it stays (a role run is paged when idle, `states.py` says so).
   - the two `publish.git_of(run) if run.get("role") else [...]` expressions (about lines 85 and 391) and the `env=... if run.get("role") else None` (about 415) and the `if run.get("role"):` at about 411.
   - `footer` (about line 522): delete it; where the launch text is built (about line 814) the footer is always `role_footer(run, contract)` and `role_prepare` always runs.
   - the relaunch env (about line 1276): always `role_env(...)`.
   - `handle` (about line 1366): `if runs.load(card).get("role"): return 0` then `runs.drain(card)` becomes `return 0` with the same comment (the flush delivers; the `runs.drain(card)` line goes).
   - the module docstring: `--role` is required with `--brief`.
   Do not change `reconcile` except where one of the expressions above is inside it.
4. `runs.py` `flush`: right after the `if track.is_ours(load(card)): continue` lines add:

```python
                if not (load(card).get("role") or load(card).get("pipeline")):
                    continue  # a record of the old builder (a run with no role): that kind is deleted, nothing is done for it
```

   Add to `engine/tests/test_runs.py` one test: a `run.json` with no `role` and no `pipeline` and a queued `stop` event: `runs.flush` makes no `hermes kanban` move for it and does not raise.
5. `adhoc.recover`: right after its check that `run.json` exists (the `return 1` of "no run"), add:

```python
    if not (runs.load(card).get("role") or runs.load(card).get("pipeline")):  # a record of the old builder
        print(f"recover {card}: a run with no role is not resumed: muster starts no such run now", file=sys.stderr)
        return 1
```

   and one test in `engine/tests/test_runs.py`: `adhoc.recover` of a card whose `run.json` has no `role` and no `pipeline` returns 1 and makes no `hermes kanban` move.
5b. `cli.py`: the help of `--role` ends "required with --brief" where it said "default: the unwalled builder"; the help of `launch` is "start a Sandboxed run". `core.py`: delete `ask_text`; fix the comments that name `ask-the-human-plain.md` in `engine/muster/codex.py` (line 8) and `engine/muster/claude.py` (about lines 125-141): they say that an agent of a kind with no ask dialog may run an ask command from its shell, and that `ASKED_BY_SHELL` still filters it.
6. Delete the three prompt files, the golden file `engine/tests/golden/ad-hoc-footer.txt` with its `render` entry, then apply the orphan rule.
7. `engine/tests/test_runs.py`, the fixture. `RUN` is a run with no role, and about 90 tests use it through `run1` or the helper `launch`. Make it a role run: add `"role": "coder"` and `"verify": "pytest -q"` to `RUN` and what a role run's record needs (read `adhoc.finish`, `roles.resolve` and how `engine/tests/test_role_runs.py` builds its runs: it imports `RUN`, `run1`, `board`, `clone`, `fire` from this file and adds the role; its fixture `srt` fakes the sandbox). The helper `launch` of `test_runs.py` passes `role="coder", verify="pytest -q"` and needs the `srt` fixture: move `srt` into `test_runs.py` and import it from there in `test_role_runs.py`. Then run the file and sort each failing test by this rule, and write the result as a table in the commit message (test, verdict, covering test):
   - It asserts behaviour that a role run also has (a wait card opens and closes, an event is saved and acked, a re-review, a recover, a block by the multiplexer): make it pass for the role run, without weakening its asserts.
   - It asserts the path that only a run with no role had (`verify` by `gh pr list` at a stop, the idle page that closes with its pull request, the footer text, a run "from before launch records"): delete it when `engine/tests/test_role_runs.py` or `engine/tests/test_pipeline*.py` has a test of the same event for a role run (name it in the table); else rewrite it for the role run's path (`finish`).
   When you cannot tell: a failing test that asserts `verify`, a `gh pr list` read at the stop of a first build, the idle page, the footer, or a run from before launch records is deleted; every other failing test is ported. The seven multiplexer tests that Task 3 ported must pass with the role fixture too. The row for `test_an_archived_runs_ended_pull_request_keeps_its_revision_clock` (PORT: as a role run) is still to do.
   The table below is a first reading. The tables in this task were made by reading the tests, not by running them, before Task 1 changed anything. Line numbers are from then: find a test by its name. DELETE: the subject of the test is deleted. PORT: the subject stays and only its vehicle is deleted: keep the asserts on the kept behaviour, change the vehicle as the row says. EDIT: a small change. A row about a thing this task does not delete belongs to another task: leave that test as it is. When a table and the steps of this task disagree, the steps win: say so in your report. Its rows about `issue_run` and about proposals were done in Tasks 2 and 3.
8. Other tests:
   - `engine/tests/test_role_runs.py`: `test_verify_without_a_role_is_refused` asserts the new refusal (`--brief needs --role`); `test_a_role_brief_ends_with_the_roles_own_footer` loses its `ad-hoc-run.md` line; `test_a_launch_with_no_role_is_unchanged` becomes `test_a_launch_with_no_role_is_refused` (`launch_run` with no role, plan, design or bug raises `LaunchError` and makes no card).
   - `engine/tests/test_track_walk.py` `test_a_removed_worktree_ends_and_a_sandboxed_launch_takes_the_branch`: its launch (about line 225) starts a kept kind: `role="coder", verify="true"` with the `srt` fixture.
   - `engine/tests/test_pipeline_bug.py` `test_a_run_tied_to_an_issue_pages_as_any_ad_hoc_run_does`: fix the docstring only.
   - `engine/tests/test_cli.py`: `test_parser_accepts` and `test_launch_takes_an_agent_kind_for_one_run` pass unchanged when the parser still takes `--brief` alone (the refusal is in `launch_run`); change them only if they run the launch.
   - `engine/tests/test_prompts.py`: delete `test_both_briefs_carry_the_dependency_setup_section`, `test_a_kind_without_an_ask_dialog_asks_by_hook_notification` and `test_the_standalone_briefs_tell_the_agent_to_run_muster` when nothing of them is left to assert; `test_a_placeholder_without_a_value_raises` uses a prompt that still exists and has a placeholder (`design-needed-cue`).
   - `engine/tests/test_status.py`: see the table (the rows for `hermes_world` and `test_an_issue_run_is_read_from_intake` were done in Task 3; the rows at lines 337, 423 and 460 belong to Task 7). After `files_world`'s `OLD` is a role run with a stored state, make `engine/tests/contract/status/files.json` match the world's output for that run (as `tests/test_contract.py` compares it) and run `node --test herdr/mods/forge/contract.test.js herdr/mods/forge/model.test.js`.
   - `engine/tests/acceptance/test_lifecycle.py`: delete the file. Every test in it starts its run with `muster launch --brief` and no role under a real `hermes gateway`, it runs only with `MUSTER_ACCEPTANCE=1`, and the Hermes chat surface it tests is deleted in pull request 3 (design, point 1). Remove what only it used from `engine/tests/acceptance/conftest.py` and `engine/tests/acceptance/README.md` (its name in `collect_ignore_glob` too); `test_gate.py`, `test_shim.py`, `test_kit.py` and `test_preflight.py` stay and must pass.

**Table: engine/tests/test_runs.py**

**Context.** The run fixtures are no-role ad-hoc runs: `RUN` has no `"role"` and `launch()` calls `launch_run` with no role. Once the no-role arms are deleted, both must change.

- **EDIT, fixtures:**
  - `RUN`/`run1`: add `"role": "coder"` plus a `"verify"` command. Completion now goes through `adhoc.finish`, so stub `publish.*` and `sandbox.check`, or reuse `test_role_runs`' srt fixture.
  - `revised` (line 1136) follows from that.
  - The `launch` helper (line 551) passes `role="coder"` and needs the sandbox fixture.
- **EDIT, follows `run1`:** 164-367, 387, 406, 484-518, 760, 778, 786, 799, 812, 899, 951, 973, 982, 990, 1042, 1149-1276, 1434, 1482.
- **EDIT, follows the `launch` helper:** 555, 576, 586, 619, 628, 690, 702, 710, 720, 747, 771, 820, 835, 844, 866, 878, 888, 938, 946, 1246. Also 639 and 683, which call `launch_run` without a role.
- **EDIT, individual:**
  - 612 `test_issue_is_refused_for_a_brief_alone_and_for_a_debugger`: drop the `None` parameter.
  - 726 `test_the_launch_entry_exits_one_on_a_refused_launch` and 733 `test_the_launch_entry_prints_the_run_and_defaults_the_model`: add `role="coder"` to the Namespace, or assert the new "needs --role" refusal.
  - 957 `test_core_recover_dispatches_to_runs`: drop the `intake.recover_card` stub and the `t_issue` half.
- **DELETE (21):**
  - 380 `test_a_design_wake_that_keeps_failing_leaves_the_backstop_on`
  - 419 `closed_under_the_idle_page` (helper)
  - 439 `test_a_reopened_pull_request_is_paged_again`
  - 453 `test_a_failed_github_read_delays_the_page_of_a_reopened_pull_request`
  - 463 `test_an_old_pull_request_of_a_reused_branch_name_does_not_hold_the_idle_page`
  - 602 `test_launch_brief_is_the_callers_text_plus_the_run_footer`
  - 742 `test_a_done_hook_on_a_run_is_refused_without_reading_stdin_or_queueing`
  - 905 `test_a_run_from_before_launch_records_needs_adopt_and_reuses_its_worktree`
  - 923 `test_a_run_from_before_launch_records_is_planned_on_herdr_whatever_the_multiplexer_setting`
  - 1055 `test_an_ad_hoc_proposal_is_a_run_card_comment_and_the_next_ask_carries_it`
  - 1073 `test_an_ad_hoc_propose_without_a_run_fails_loudly`
  - 1080 `test_an_ad_hoc_approval_request_without_a_saved_proposal_is_denied`
  - 1088 `test_an_ad_hoc_approval_requests_posttooluse_closes_its_wait`
  - 1100 `test_an_ad_hoc_approval_request_whose_outbox_save_fails_is_denied_and_keeps_its_proposal`
  - 1288 `issue_run` (fixture)
  - 1318 `flag_of` (helper)
  - 1339 `test_an_issue_run_on_codex_whose_agent_left_is_ended_by_the_multiplexer_check`
  - 1349 `test_an_open_wait_holds_off_the_codex_gone_agent_check`
  - 1400 `test_a_recover_keeps_the_multiplexer_check_flag`
  - 1423 `test_the_multiplexer_check_skips_an_issue_run_that_is_not_live`
- **PORT (8).** These test `runs.multiplexer_block`, which only `issue_run` exercises today. Vehicle: a `run1` role run with `board["agent"] = "blocked"` through `runs.flush`, which reaches `adhoc.reconcile`; the flag lives in `run.json["multiplexer_blocked"]`.
  - 1322 `test_a_logged_out_issue_run_is_blocked_with_the_multiplexers_reason_on_the_second_flush_and_unblocked_after`
  - 1359 `test_a_gone_pane_or_an_unknown_status_is_no_news_the_block_card_stays`
  - 1368 `test_a_hook_one_flush_late_opens_its_own_card_and_the_sighting_is_dropped`
  - 1377 `test_a_block_the_human_closed_while_the_multiplexer_still_shows_it_is_not_paged_again`
  - 1390 `test_the_multiplexers_reason_is_one_capped_displayed_line_without_a_doubled_stop`
  - 1413 `test_a_block_a_hook_reported_is_not_reported_twice_nor_closed_by_the_multiplexer_check`
  - 1446 `test_standalone_a_logged_out_run_shows_under_blocked_in_decisions_list`: use a `run.json` run, not `intake/launch.json`.
  - 474 `test_an_archived_runs_ended_pull_request_keeps_its_revision_clock`: as a role run.
- **Untouched:** 677 (`intake.sandboxed` stays), the walled tests 1522-1782, 1795, 1804, 997-1035, 659, 667 and 651, about 35 in all.

**Table: engine/tests/test_status.py**

| Line | Name | Verdict |
|---|---|---|
| 79 | issue_run (helper) | unused after the edits |
| 162 | test_a_full_access_run_prints_the_rows_and_every_run_a_kind | EDIT: give OLD `role="coder"` (OLD is a no-role run) |
| 179 | files_world | EDIT: OLD → a role run with stored state; regenerate `contract/status/files.json` |
| 197 | hermes_world | PORT: replace `issue_run("t_220")` with `adhoc_run(..., role=...)` or `full_access_run`; regenerate `contract/status/hermes.json` |
| 328 | test_a_role_run_is_locked_in_and_the_old_builder_is_not | EDIT: drop the OLD half |
| 337 | test_an_old_builder_run_whose_merge_cleanup_recorded_prints_finished | DELETE |
| 350 | test_an_issue_run_is_read_from_intake | DELETE |
| 374 | test_decisions_list_and_launch_carry_the_api | EDIT: add `--role coder --verify x` to the launch argv |
| 423 | test_a_run_that_is_not_covered_has_no_actor | DELETE (no uncovered run kind remains) |
| 460 | test_a_full_access_run_has_no_state | DELETE (it is really a no-role run) |

In the engine, `status.py:35-37` globs `launch.json`.

**Verify:** `bash scripts/test-engine.sh tests/test_gone.py tests/test_runs.py tests/test_role_runs.py tests/test_track_walk.py tests/test_pipeline_bug.py tests/test_cli.py tests/test_prompts.py tests/test_status.py tests/test_contract.py tests/acceptance -q && (cd engine && uv run ruff check muster tests)`

## Task 7
**The fallback ladder of progress.state is deleted**

**Exists because:** `progress.state` works out words for a run with no stored state from the times of its activity files (about 45 lines of rules: launched, received, working, quiet, turn, reviewing, review, revision, ended). That is a second place that decides a state. Only the old builder needed it: every run muster starts now has a stored state, and a Full access run gets its words from `track.answer`.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Change nothing outside the files this task names, except a test or a caller that stops working because of a deletion this task names.
- Words. The *old builder* is a run that `muster launch --brief` started with no `--role`: no role, no pipeline, no stored state. An *issue run* is the old builder on a labelled issue: its record is `intake/<card>/launch.json` and it has no `runs/<card>/run.json`. Both kinds are deleted by this plan. These kinds stay and must work as before: a Sandboxed run (a `run.json` with `role`, started with `--role`, `--plan`, `--design` or `--bug`) and a Full access run (`engine/muster/track.py`).
- The word *design* also names things that stay: `muster launch --design`, the design file of a pipeline (`engine/muster/pipeline.py`), the `design-needed` row and record (`intake.need_design`), `engine/prompts/standards/design.md`. Do not touch them.
- Do not change `engine/muster/cleanup.py`, `engine/muster/states.py` or `engine/muster/effects.py`. If a step seems to need that, stop and report.
- Old records stay on disk (`intake/*/launch.json`, `intake/*/held.json`, a `run.json` with no `role`). Code that only reads them where this task says so stays.
- After you delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that is on this task's delete list goes. A caller that is not on the list and that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Prompts. `engine/tests/test_prompts.py` has the test `test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`. When it names a file under `engine/prompts/` that no code reads after your deletion, delete that file, its golden file under `engine/tests/golden/` and its entry in `render` in that test file. Delete a function of `engine/muster/config.py` or `engine/muster/core.py` only when `rg` shows that no code calls it now.
- Tests. Never weaken an assert on behaviour that stays. Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- The guard file is `engine/tests/test_gone.py`. The first task that needs it makes it with this head, and each task adds one test to it first and sees it fail:

```python
"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]
```

- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/progress.py`, `engine/muster/status.py` (one tuple), `herdr/mods/forge/model.js` (one word), `engine/tests/test_progress.py`, `engine/tests/test_status.py`, `engine/tests/test_cards.py`, `engine/tests/test_slack.py`, `engine/tests/golden/cards/status-lines.txt` (deleted), `engine/tests/test_gone.py`.

**Interfaces:** `progress.state(run_card, now, waits, ref, archived, got=None)` keeps its signature and its return `(key, text, final)`. For a run the state table places (`got` with a state name) nothing changes. For any other run it returns, in this order: `archived`, the release words, `finished` (all three as today), then `waiting:...` when a request is open, else `("unread", "No stored state for this run", False)`.

**Steps, test first:**

1. Add to `engine/tests/test_gone.py` and see it fail:

```python
def test_the_fallback_ladder_is_gone():
    import inspect
    from muster import progress
    source = inspect.getsource(progress.state)
    for word in ('"turn"', '"launched"', '"received"', '"quiet"', "reviewing:", "revision:", "sendback.state"):
        assert word not in source, word
```

2. `progress.state`: everything up to and including the block `if covered: ... return key, text, final or ...` stays as it is. Replace everything after that block, to the end of the function, with:

```python
    # No stored state: a record from before every run had one, or a run whose records cannot be read (its problem row says
    # so). Its words are not worked out from the activity files: only an open request is said.
    if waits:
        first, counts = min(t for t, _ in waits), collections.Counter(w for _, w in waits)
        what = ", ".join(w if n == 1 else f"{n} {w}s" for w, n in counts.items())
        return f"waiting:{len(waits)}:{first}", f"🟡 Your decision: {what} · since {hm(first)}", False
    return "unread", "No stored state for this run", False
```

   (The `if waits:` arm is today's, unchanged.) Remove what is unused now in `progress.py` (`rg` each name before you delete it: the `sendback` and `launcher` imports, `QUIET`, `WORKING`, `ago` stay when `told` or another function uses them). Fix the docstring of `state` and the list of activity files at the top of the module.
3. `engine/muster/status.py` (about line 109): in the tuple `("launched", "turn", "launching", "merging", "releasing", "working", "revising")` replace `"launched", "turn"` with `"unread"`: a pipeline run whose state is not read keeps the words "nothing has run muster flush".
3b. `herdr/mods/forge/model.js` line 81, `RUN_FLIGHT`: remove `"reviewing"` only (no key starts with it now). Leave the other names. `node --test herdr/mods/forge/model.test.js` must pass; fix a test that fed `state: "reviewing"`.
4. Tests. The tables in this task were made by reading the tests, not by running them, before Task 1 changed anything. Line numbers are from then: find a test by its name. DELETE: the subject of the test is deleted. PORT: the subject stays and only its vehicle is deleted: keep the asserts on the kept behaviour, change the vehicle as the row says. EDIT: a small change. A row about a thing this task does not delete belongs to another task: leave that test as it is. When a table and the steps of this task disagree, the steps win: say so in your report. The rows about proposals were done in Task 2 and are not in the table. More rows:
   - `engine/tests/test_progress.py`: add `test_a_run_with_no_stored_state_says_only_that_and_an_open_request`: `progress.state(card, now, [], {}, False)` (with the fixtures of the nearest test in the file that calls `progress.state` with no `got`) returns `("unread", "No stored state for this run", False)`, and with `waits=[(100.0, "question")]` its key starts with `waiting:1:`.
   - `engine/tests/test_status.py`: delete `test_an_old_builder_run_whose_merge_cleanup_recorded_prints_finished` only when another test of the file or of `test_progress.py` asserts `finished` after cleanup recorded the merge (`test_a_run_with_no_topic_reads_finished_once_cleanup_recorded_the_merge` does: name it); delete `test_a_full_access_run_has_no_state` (its run is a run with no role, not a Full access run); change `test_a_run_that_is_not_covered_has_no_actor` to assert that such a run prints `"state": "unread"` and `"actor": None`.
   - `engine/tests/test_cards.py`: delete `test_status_lines` and its golden file `engine/tests/golden/cards/status-lines.txt` (the words of a placed run are tested in `test_progress.py` through `told`).
   - `engine/tests/test_slack.py`: `STATES` and `test_the_diamond_marks_the_working_state_and_no_other` feed ladder states. Build each case with `got=` as `test_state_uses_the_table_for_a_covered_run` in `test_progress.py` does (for example `got=("working", "agent", None, {}, 0.0)`); drop a case whose words only the ladder made. Keep the assert that only the working state gets the diamond.

**Table: engine/tests/test_progress.py**

The ladder means `progress.state` with `got=None` past the `covered` branch.

| Line | Test | Verdict |
|---|---|---|
| 40 | test_launch_without_confirmed_receipt_says_so | DELETE |
| 47 | test_a_verified_review_outranks_a_missing_receipt | DELETE |
| 54 | test_a_turn_end_outranks_a_missing_receipt | DELETE |
| 61 | test_a_prompt_that_is_not_the_brief_confirms_nothing | DELETE |
| 68 | test_confirmed_receipt_without_a_tool_is_not_called_tool_activity | DELETE |
| 77 | test_a_later_prompt_does_not_move_the_receipt_time | DELETE |
| 89 | test_working_shows_the_last_tool_time_and_its_age | DELETE |
| 98 | test_a_long_running_build_with_fresh_activity_is_still_working | DELETE |
| 105 | test_silence_is_unknown_never_a_failure | DELETE |
| 114 | test_no_tool_for_long_after_receipt_is_quiet_too | DELETE |
| 121 | test_an_open_question_stays_waiting_whatever_tool_finishes | DELETE |
| 130 | test_once_the_request_ends_the_message_shows_activity_again | DELETE |
| 137 | test_review_ready_until_a_send_back_arrives | DELETE |
| 152 | test_an_empty_review_file_still_reads | DELETE |
| 159 | test_a_turn_end_with_nothing_open_says_the_agent_waits_at_its_prompt | DELETE |
| 168 | test_session_end | DELETE |
| 176 | test_finished_only_once_the_work_resolved | EDIT: drop the first assert (`== "launched"`) |
| 184 | test_a_run_with_no_topic_reads_finished_once_cleanup_recorded_the_merge | EDIT: the `!= "finished"` pre-check depends on what state returns with no ladder |
| 350 | test_delivered_feedback_reads_revision_pending_until_the_revision_is_reviewed | DELETE (the ladder) |
| 365 | test_a_decision_outlives_the_builders_session | DELETE |
| 414 | test_an_open_request_still_outranks_the_release | EDIT: pass `got=("asking","human",None,{},0.0)` and assert the text starts with "🟡 Your decision" |
| 512 | test_state_uses_the_table_for_a_covered_run | EDIT: drop the two `got=None`/illegal asserts that expect "turn" |

- `PIN` (line 296) becomes unused. `ask()` stays.
- In the engine, `needs()`'s design/proposal handling (`progress.py:190-214`), `told`'s proposal arm (`:375-376`) and `who_acts`' proposal arm (`:443`) become dead. Their only writer was `events.propose`.

**Verify:** `bash scripts/test-engine.sh tests/test_gone.py tests/test_progress.py tests/test_status.py tests/test_cards.py tests/test_slack.py tests/test_runs.py tests/test_role_runs.py -q && (cd engine && uv run ruff check muster tests)`

## Task 8
**The manual, the glossary and AGENTS.md say what is true now**

**Exists because:** the manual and the skills still teach `muster launch --brief` alone, `hook done`, `hook propose`, `recommend-design`, duplicate holds and the issue run; an agent that reads them runs commands that are gone.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Change nothing outside the files this task names, except a test or a caller that stops working because of a deletion this task names.
- Words. The *old builder* is a run that `muster launch --brief` started with no `--role`: no role, no pipeline, no stored state. An *issue run* is the old builder on a labelled issue: its record is `intake/<card>/launch.json` and it has no `runs/<card>/run.json`. Both kinds are deleted by this plan. These kinds stay and must work as before: a Sandboxed run (a `run.json` with `role`, started with `--role`, `--plan`, `--design` or `--bug`) and a Full access run (`engine/muster/track.py`).
- The word *design* also names things that stay: `muster launch --design`, the design file of a pipeline (`engine/muster/pipeline.py`), the `design-needed` row and record (`intake.need_design`), `engine/prompts/standards/design.md`. Do not touch them.
- Do not change `engine/muster/cleanup.py`, `engine/muster/states.py` or `engine/muster/effects.py`. If a step seems to need that, stop and report.
- Old records stay on disk (`intake/*/launch.json`, `intake/*/held.json`, a `run.json` with no `role`). Code that only reads them where this task says so stays.
- After you delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that is on this task's delete list goes. A caller that is not on the list and that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Prompts. `engine/tests/test_prompts.py` has the test `test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`. When it names a file under `engine/prompts/` that no code reads after your deletion, delete that file, its golden file under `engine/tests/golden/` and its entry in `render` in that test file. Delete a function of `engine/muster/config.py` or `engine/muster/core.py` only when `rg` shows that no code calls it now.
- Tests. Never weaken an assert on behaviour that stays. Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- The guard file is `engine/tests/test_gone.py`. The first task that needs it makes it with this head, and each task adds one test to it first and sees it fail:

```python
"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]
```

- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `GLOSSARY.md`, `AGENTS.md`, `docs/surfaces.md`, `docs/muster/setup.md`, `docs/muster/architecture.md`, `docs/muster/reference.md`, `docs/muster/design.md`, `engine/README.md`, `engine/prompts/README.md`, `engine/skills/coordinate/SKILL.md` with its copy `skills/coordinate/SKILL.md`, and any other file that the search of step 1 finds under `docs/muster`, `skills`, `engine/skills`. No code and no test changes. Do not edit files under `docs/decisions/`, `docs/plans/`, `engine/docs/plans/` or `docs/learnings.md`: they are records.

**Interfaces:** none.

**Steps:**

1. Run `rg -n -i "old builder|unwalled builder|issue run|recommend-design|duplicate hold|held report|hook propose|hook done|hook duplicate|issue-dispatch|ad-hoc-run|builder-workflow|ask-the-human" GLOSSARY.md docs/surfaces.md docs/muster engine/README.md engine/prompts/README.md skills engine/skills`. Rewrite each hit to these facts, in the words of `GLOSSARY.md` and in short plain sentences:
   - There are two kinds of run: a Sandboxed run (the engine does its steps; started with `--plan`, `--design`, `--bug`, or `--brief` with `--role coder --verify <command>` or `--role debugger`) and a Full access run (the engine only watches). `muster launch --brief` with no `--role` is refused.
   - A labelled issue: a bug starts a bug run; any other issue gets a "design needed" row; when the configured agent kind cannot be shut in on the multiplexer, nothing starts and the issue gets a "start needed" row (kind `start-needed` under `reviews` of `muster status --json` and `muster decisions list --json`, fields `run_card`, `card`, `repo`, `issue`, `title`, `reason`) with the button "Start it with Full access" in Home and web Home. The record is `intake/<card>/start-needed.json`.
   - `muster hook` takes the events `notification`, `prompt`, `session-end`, `stop`, `permission`, `ask`. A run is finished by its pull request, never by a command of the agent. There is no `recommend-design`: a design is written with the human and a run starts from the approved file.
   - There are no duplicate holds: issue #540 keeps the question.
   - `muster recover <card>` needs a run record (`runs/<card>/run.json`).
   - A run with no stored state prints the state `unread`.
   - The "start needed" row goes when the label is removed, the issue closes, or a Sandboxed run takes the issue; Home hides it while a pull request that closes the issue is open.
   - A text that says old records (`launch.json`, `held.json`) can still be on disk stays true: keep it.
   Where a whole section only describes a deleted thing, delete the section and the links to it.
2. `GLOSSARY.md`: the entry `**Issue run, brief run, plan run, design run**` (about line 73) and any entry for the old builder: say what exists now (a brief run always has a role; an issue run and the old builder are deleted kinds, and their old records can still be on disk). Do not add a word to the `RETIRED` list of `hooks/glossary.test.sh`.
3. `AGENTS.md` (the repository's): its glossary bullet ends with "The engine still uses `activation` ... and, in the old builder that phase 8 deletes, `builder`." Phase 8 is done by this pull request: run `rg -n -i "builder" engine/muster engine/prompts` and write what is true (which names still hold the word, or that none does). Change nothing else in that file.
4. When `engine/skills/coordinate/SKILL.md` changed: `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.

**Verify:** `bash -c '! rg -n "recommend-design|hook propose|hook done|hook duplicate|unwalled builder" AGENTS.md GLOSSARY.md docs/surfaces.md docs/muster engine/README.md engine/prompts/README.md skills engine/skills && bash hooks/glossary.test.sh && bash hooks/standards.test.sh'`

## Not in this plan

- `engine/muster/cleanup.py` and `engine/tests/test_cleanup.py`. Cleanup still finds the worktree of an old issue run by its `muster-card.json` and still reads `intake/<card>/launch.json`, so a worktree that an issue run left on disk is still removed. Its two checks that only an issue worktree reached (the line `Closes #N`, the retire of a run whose issue closed as not planned) have no new caller. The plan of pull request 2 deletes that part, when it changes what cleanup reads of a card.
- `states.py`: `check` and `adopt` still leave a `run.json` with no role and no pipeline out of the state table. Such records are old data on disk.
- The `proposal` parameter of `events.open_wait` and the `pin` of `events.enqueue` and of a question request stay, always `None`: pull request 2 removes them with the wait card.
- `RUN_FLIGHT` in `herdr/mods/forge/model.js` keeps its other names.
- The Hermes chat surface (`gateway.py`, `channels/`), cards, `files_backend.py` and the board: pull requests 2 and 3 of the design.
- No file is added to `docs/learnings.md` here: /forge:review-branch writes it.
- No code closes a hold, a `design` request or an issue run that was open before this pull request (see "Before this ships"). No code makes a Full access track remove a "start needed" row: that needs the track record to name its issue, which the design does not ask for.

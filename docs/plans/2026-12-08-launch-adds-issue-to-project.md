# A launch adds the issue to the GitHub Project

**Goal:** when a GitHub Project is configured, a run that starts for an issue adds the issue to the Project
(when it is not an item yet) and then sets its Status. Today an issue that is not an item only gets the note
`not in Project #<n>` and stays off the board (issue #405).

**Design:** `docs/decisions/2026-12-08-launch-adds-issue-to-project.md`

**Branch:** `feat/p3-muster-launch-an-issue-that-is-not-in`

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && bash hooks/glossary.test.sh`

Followed: `docs/learnings.md`, "muster: Project status (issue #3, 2026-10-08)": read the real `gh` JSON before
writing a fake. Done on 2026-12-08 against a live Project: `gh project item-add <number> --owner <owner> --url
<issue url> --format json` prints one JSON object with the keys `body`, `id`, `title`, `type`, `url`. For an
issue that is already an item it prints the same `id` that `gh project item-list` gives, and adds nothing.
Rules for `engine/`: `engine/AGENTS.md` (use `gh` before code of our own).

## Task 1
**project_status adds the issue with item-add, then sets Status**

**Exists because:** an issue that is not an item of the configured Project stays off the board when its run starts, and an issue past the first 300 items does too.

**Model:** sonnet

**Files:**
- `engine/muster/intake.py`: function `project_status(repo, number)` only.
- `engine/tests/test_core.py`: the fake `gh` in `fake_world`, the `PROJECT` constant, and the tests under the comment `# --- the GitHub Project status move ---`.
- `docs/muster/setup.md`: the paragraph under the table of the heading `### GitHub Project status (optional)`.

**Interfaces:** `project_status(repo, number)` keeps its signature and its callers (`project_moved` in the same
file, and the tick's issue launch in the same file). It still returns `None` when no Project is configured,
`"field/option not found"`, or the Status value (for example `"In Progress"`). It no longer returns any
`not in ...` string. It may still raise; both callers already turn an error into `project: failed: <why>`.
Change neither caller. `engine/muster/adhoc.py` reaches it only through `intake.project_moved` and needs no change. `engine/tests/test_pipeline_bug.py` replaces `project_status` with a stub and needs no change.

**Steps, test first:**

1. In `engine/tests/test_core.py`, in the `PROJECT` constant, replace the whole `"item-list": {...}` entry (three items) with:

   ```python
       "item-add": {"id": "I_397", "type": "Issue", "title": "t", "body": "",
                    "url": f"https://github.com/{REPO}/issues/397"},
   ```

   The fake `gh` in `fake_world` needs no change: for every `gh project` call except `item-edit` it asserts
   `argv[3:6] == ["5", "--owner", "jasonrr"]` and `argv[-2:] == ["--format", "json"]`, then returns
   `json.dumps(project[argv[2]])`. The new call fits that shape, and a call of `item-list` now fails with `KeyError`.

2. In `test_a_launch_moves_the_issue_to_in_progress_with_the_resolved_ids`, replace these two adjacent lines
   `item_list = next(c for c in calls if c[:3] == ["gh", "project", "item-list"])` and
   `assert item_list[item_list.index("-L") + 1] == "300"` with:

   ```python
       [add] = [c for c in calls if c[:3] == ["gh", "project", "item-add"]]
       assert add[6:8] == ["--url", f"https://github.com/{REPO}/issues/397"]
       assert not [c for c in calls if c[:3] == ["gh", "project", "item-list"]]
   ```

3. Delete `test_an_issue_not_in_the_project_is_noted_and_the_launch_goes_on` and
   `test_an_issue_past_the_300_item_cap_is_not_called_absent`. In the place of the first, add:

   ```python
   def test_an_issue_not_in_the_project_is_added_then_moved(tmp_path, monkeypatch, project_on):
       calls = []
       added = {**PROJECT, "item-add": {**PROJECT["item-add"], "id": "I_new"}}
       monkeypatch.setattr(core, "run", fake_world(tmp_path, calls, project=added)[0])
       assert tick() == 0
       [edit] = [c for c in calls if c[:3] == ["gh", "project", "item-edit"]]
       assert edit[edit.index("--id") + 1] == "I_new"
       assert project_comments(calls) == ["project: In Progress"]
       assert [c for c in calls if c[:3] == ["herdr", "agent", "prompt"]] and not blocks(calls)
   ```

4. In `test_an_unknown_field_or_option_is_noted_never_a_crash`, after the line
   `assert not [c for c in calls if c[:3] == ["gh", "project", "item-edit"]]`, add:

   ```python
       assert not [c for c in calls if c[:3] == ["gh", "project", "item-add"]]
   ```

5. In `test_a_failing_gh_project_is_one_card_line_and_never_blocks`, change `item-list` to `item-add` in both
   places (the `fail_on` lambda and the `startswith` string), so the string is
   `"project: failed: gh project item-add: exit 1"`.

6. Run `bash scripts/test-engine.sh tests/test_core.py` and see the changed tests fail (the code still calls `item-list`).

7. In `engine/muster/intake.py`, in `project_status`, replace everything from the line
   `# ponytail: the first 300 items only, ...` to the end of the function with:

   ```python
       # item-add prints the item, new or already there (GitHub's add is safe to repeat), so the items are not searched.
       url = f"https://github.com/{repo}/issues/{number}"
       item = json.loads(core.run(["gh", "project", "item-add", *where, "--url", url, "--format", "json"]))
       core.run(["gh", "project", "item-edit", "--project-id", project["id"], "--id", item["id"],
                 "--field-id", field["id"], "--single-select-option-id", option["id"]])
       return s["project_status_value"]
   ```

   The lines above it (settings, `where`, `project`, `fields`, `field`, `option`, the `field/option not found`
   return) stay as they are. Change the function's docstring to:

   ```python
       """Add the issue to the configured GitHub Project when it is not an item, and set its Status; one line saying
       what happened, or None when unset. Ids are resolved every launch, never hard-coded."""
   ```

8. In `docs/muster/setup.md`, under `### GitHub Project status (optional)`, replace the paragraph that starts
   "The move happens once" and ends "`gh auth refresh -s project`." with:

   ```markdown
   The move happens once, after the brief is delivered, and is never retried or allowed to block a launch.
   An issue that is not yet an item of the Project is added to it first. The outcome is one card comment,
   such as `project: In Progress` or `project: failed: <why>`. The `gh` login the tick uses needs the
   `project` scope: `gh auth refresh -s project`.
   ```

9. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the lines you changed.

**Verify:** `bash scripts/test-engine.sh tests/test_core.py tests/test_pipeline_bug.py`

## Not in this plan

- A setting that turns the add off, and a different rule for manual and automatic runs: cut in the design.

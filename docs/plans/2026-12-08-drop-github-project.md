# muster drops the GitHub Project

**Goal:** delete muster's GitHub Project feature: no run reads or writes a GitHub Project, and the four
`project_*` settings no longer exist (issue #405).

**Design:** `docs/decisions/2026-12-08-drop-github-project.md`

**Branch:** `feat/p3-muster-launch-an-issue-that-is-not-in`

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

Followed: `engine/AGENTS.md` (rules for every change under `engine/`); `docs/decisions/2026-10-07-muster-plugin.md`
(its cut list already named the Project status move). `docs/learnings.md` section "muster: Project status" stays:
it is history.

## Task 1
**Delete the GitHub Project status move and its settings**

**Exists because:** the human does not want muster tied to a GitHub Project; while the code stays, a launch for an issue still calls `gh project` and prints `project: ...` lines.

**Model:** sonnet

**Files:**
- `engine/muster/intake.py`, `engine/muster/adhoc.py`, `engine/muster/config.py`, `engine/plugin.yaml`
- `engine/tests/test_core.py`, `engine/tests/test_config.py`, `engine/tests/test_pipeline_bug.py`
- `docs/muster/setup.md`, `docs/muster/reference.md`

**Interfaces:** removed and given to nobody: `intake.project_status`, `intake.project_moved`, and the settings
`project_owner`, `project_number`, `project_status_field`, `project_status_value`. Nothing replaces them.
`engine/tests/test_core.py` may hold uncommitted edits from an earlier, abandoned task, all inside the section
this task deletes: delete the section whatever its present text is.

**Steps, test first:**

1. In `engine/tests/test_config.py`, delete the two tests `test_require_rejects_a_half_set_project` and
   `test_require_passes_with_no_project_or_a_whole_one`, each with its `@pytest.mark.parametrize` decorator.
   In their place add:

   ```python
   def test_a_project_setting_is_no_longer_a_setting(tmp_path, monkeypatch):
       monkeypatch.setenv("MUSTER_HOME", str(tmp_path))
       monkeypatch.setattr(config, "standalone", config.standalone)  # load_file turns it on; this puts it back
       (tmp_path / "config.toml").write_text('project_owner = "o"\nproject_number = 5\n')
       with pytest.raises(config.ConfigError, match="unknown settings .*project_number.*project_owner"):
           config.load_file()
   ```

2. Run `bash scripts/test-engine.sh tests/test_config.py` and see the new test fail (the keys are still known).

3. In `engine/muster/config.py`: in `DEFAULTS`, delete the four lines for `"project_owner"`, `"project_number"`,
   `"project_status_field"` and `"project_status_value"`. In `require()`, delete these six lines:

   ```python
       number = settings["project_number"]
       if settings["project_owner"] or number:  # half a Project would print a gh error on every card
           if not isinstance(number, int) or isinstance(number, bool) or number <= 0:
               missing.append("project_number")
           missing += [k for k in ("project_owner", "project_status_field", "project_status_value")
                       if not isinstance(settings[k], str) or not settings[k].strip()]
   ```

4. In `engine/plugin.yaml`, delete the four lines that start `  project_owner:`, `  project_number:`,
   `  project_status_field:` and `  project_status_value:`.

5. In `engine/muster/intake.py`: delete the whole functions `project_status(repo, number)` and
   `project_moved(repo, number, card)`. In the function that holds the line `at["step"] = "links"`, delete
   the block after the `core.kanban("comment", card, f"{core.LINKS_PREFIX} " + ...)` line that starts with the
   comment `# Never fails the launch: what happened is one card comment and one log line.` and ends with
   `core.kanban("comment", card, f"project: {moved}")` (nine lines: the comment, `try`, `moved = project_status(repo, number)`,
   `except`, `moved = f"failed: ..."`, `if moved:`, `print(...)`, `with contextlib.suppress(...)`, `core.kanban(...)`).
   Keep whatever follows that block.

6. In `engine/muster/adhoc.py`, delete these two lines (they are just before `return run`):

   ```python
       if issue is not None:
           intake.project_moved(repo, issue, card)
   ```

7. In `engine/tests/test_core.py`: delete everything from the comment line
   `# --- the GitHub Project status move ---...` up to, and not including, the line
   `def test_an_issue_launch_asks_for_its_topic_before_subscribing_in_it(tmp_path, monkeypatch):`
   (the `PROJECT` constant, `project_comments`, the `project_on` fixture and every test between), and keep two
   blank lines before that `def`. In `fake_world`: remove the parameter `project=None` from the signature, and
   delete this block:

   ```python
           if argv[:2] == ["gh", "project"] and project is not None:
               if argv[2] == "item-edit":
                   return ""
               assert argv[3:6] == ["5", "--owner", "jasonrr"] and argv[-2:] == ["--format", "json"]
               return json.dumps(project[argv[2]])
   ```

   The `raise AssertionError(argv)` after it stays, so any `gh project` call now fails a test.

8. In `engine/tests/test_pipeline_bug.py`, delete the whole test
   `test_a_run_tied_to_an_issue_moves_it_in_the_project_and_never_fails_for_it`.

9. In `docs/muster/setup.md`, delete the section from the heading `### GitHub Project status (optional)` up to,
   and not including, the heading `### Using Orca`. In `docs/muster/reference.md`, delete the sentence
   `The configured GitHub Project's Status is set as for an issue run.` and keep the paragraph's other text.

10. Run `grep -rn "project_status\|project_moved\|project_owner\|project_number\|gh\", \"project" engine/muster engine/tests engine/plugin.yaml docs/muster`.
    The only hits allowed are in the new test of step 1. Then run `cd engine && uv run ruff check muster tests`
    and fix what it reports (an import that is now unused, for example).

**Verify:** `bash scripts/test-engine.sh tests/test_config.py tests/test_core.py tests/test_pipeline_bug.py`

## Not in this plan

- A special message for an old `config.toml` that holds a `project_*` key: the existing unknown-settings error names the keys.

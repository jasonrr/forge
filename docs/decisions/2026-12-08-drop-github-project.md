# muster drops the GitHub Project

Issue: #405. Approved by Jason on 2026-12-08, in his words: "what I actually want is to drop the dependency on
the project. Muster already defines which repos are acceptable." He then chose "Remove it all". This replaces
the first design of this branch (add the issue to the Project), which he rejected.

## Problem

muster has an optional feature: when `project_owner` and `project_number` are set, a run that starts for an
issue sets the issue's Status in that GitHub Project. An issue that is not an item of the Project only gets a
note (`not in Project #<n>`), seen on 2026-12-07 with issue #402. Jason does not want muster tied to a Project
at all. The `repos` setting already says which repositories muster works on, and the Project never was a gate.

## Chosen approach

Delete the feature. No run reads or writes a GitHub Project.

- `engine/muster/intake.py`: delete `project_status` and `project_moved`, and the block in the tick's issue
  launch that calls `project_status`.
- `engine/muster/adhoc.py`: delete the call of `intake.project_moved`.
- `engine/muster/config.py` and `engine/plugin.yaml`: delete the four settings `project_owner`,
  `project_number`, `project_status_field`, `project_status_value`, and their check in `config.require()`.
- Tests: delete the Project tests and the fake `gh project` answers. Add one test: a `config.toml` that still
  holds a `project_*` key is refused as an unknown setting.
- Docs: delete the section "GitHub Project status (optional)" of `docs/muster/setup.md` and the Project
  sentence of `docs/muster/reference.md`.

A choice made without asking: an old standalone `config.toml` with a `project_*` key is refused at start
with the existing error `unknown settings [...]`, the same as any other unknown key. No special case is
added. Jason's own `~/.muster/config.toml` had these keys; they were removed on 2026-12-08, before the merge
(backup: `~/.muster/config.toml.before-drop-project`). A Hermes install ignores extra keys (`config.load`
reads only known keys), so nothing breaks there.

Followed: `docs/decisions/2026-10-07-muster-plugin.md`, whose cut list already named the Project status move.

## Cut and why

- Adding the issue to the Project with `gh project item-add`: the first design, rejected by Jason.
- Keeping the feature for automatic runs only: Jason chose to remove it all.
- A message that tells the reader how to move off the old settings: the unknown-settings error names the keys.

## Open questions

None.

## Deviations

- T1 commit bed5f3f — deviation: none (the reviewer's one p3, a lost blank line in `docs/muster/reference.md`, fixed in a follow-up commit) — not fixed: none

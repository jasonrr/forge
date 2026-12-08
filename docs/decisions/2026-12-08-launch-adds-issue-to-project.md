# A launch adds the issue to the GitHub Project

Issue: #405. Approved by Jason on 2026-12-08 (he chose "Add it, then set Status").

## Problem

When a GitHub Project is configured (`project_owner`, `project_number`), a run that starts for an issue sets
the issue's Status there. `project_status` in `engine/muster/intake.py` finds the issue's item with
`gh project item-list -L 300`. When the issue is not an item of the Project, it returns
`not in Project #<n>`, and the issue stays off the board. Seen on 2026-12-07 with issue #402: the run
worked, and the board never showed it. An issue past the first 300 items gets the same result.

## Chosen approach

In `project_status`, replace the `item-list` search with one call:

    gh project item-add <number> --owner <owner> --url https://github.com/<repo>/issues/<n> --format json

Its JSON output has the item's `id`. GitHub's add is safe to repeat: for an issue that is already an item it
returns that item. Then `item-edit` sets the Status with that id, as now.

- It applies to both callers of `project_status`: the tick's issue launch and `project_moved`
  (`muster launch --issue`, called from `engine/muster/adhoc.py`). One code path.
- The field/option check stays before the add, so an unknown field or option adds nothing.
- A failure still never blocks a launch: both callers already turn an error into one line,
  `project: failed: <why>`. Nothing changes there.
- The two "not in Project" results and the 300-item `ponytail:` comment are deleted.
- Tests in `engine/tests/test_core.py`: the fake `gh` answers `item-add`; the two "not in" tests become
  one test that an issue not on the board is added and then moved; the failing-`gh` test fails on
  `item-add`; the first test asserts the `item-add` call in place of the `item-list` one.
- `docs/muster/setup.md`, "GitHub Project status": say the issue is added when it is not an item, and
  remove `project: not in Project #<n>` and the 300-item sentence.

Followed: `docs/decisions/2026-10-07-muster-plugin.md` (the Project move is optional and never blocks).

## Cut and why

- A setting to turn the add off: nobody asked for it. An empty `project_owner` already turns the feature off.
- A different rule for manual and automatic runs: two code paths for no stated need.
- Paging `item-list` past 300: the add makes the search unnecessary.

## Open questions

None.

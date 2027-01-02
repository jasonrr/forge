# Keep Home's local status clear when a linked machine is not read

## Problem

`unsure` in `home/app/logic.js` gives one answer for two different cases: a read of this machine failed (`countKnown` is false), and a linked machine (`--link`) is not read in full. So when `mbp-dev` is asleep and this machine is read well, an empty Home says "Can't tell if an agent is at work", each repository heading says "Can't tell", and the counts turn to "?" or vanish. The line that names the machine is already there (`machineSays`); the rest of the page hides what Home does know.

This replaces one choice of PR 3 in `2026-12-25-web-home-rex-adapter.md` ("a machine that is not read in full makes the counts and empty states say Can't tell"). Its reason still holds: no text may say that nothing is there when Home cannot know. The new texts hold it by naming their scope. Lesson followed (`docs/learnings/home.md`): when a state gets a new way to be unknown, walk every text that says "nothing".

## Chosen approach

Split the two cases. `unsure(home)` keeps only this machine's failures, and every "Can't tell" text stays as it is for them. A new `partial(home)` in `logic.js` is true when a linked machine has `why`, `note`, `reading` or `old`. A local failure wins over it. When only `partial` is true:

| Place | Now | New |
| --- | --- | --- |
| Repository heading with no work (List and Floor) | Can't tell | Idle on this machine |
| By status, nothing waits | Can't tell: the work of mbp-dev is not known | Nothing on this machine needs you. |
| By status, nobody works | the same | No agent is working on this machine. |
| Only what needs me, empty | Can't tell what needs you. | Nothing on this machine needs you. |
| Done, empty | Can't tell what was merged this week. | Nothing from this machine was merged this week. (with the repository: "… was merged in forge this week.") |
| A search or a filter with no row | Can't tell if an agent is at work. | No tracks on this machine match "x" / No track on this machine matches. (with its Clear button) |
| Needs you, rail and repository-picker counts, result line, Floor's "this week" | ?, none, or a bare number | The known number with a plus: 0+, 2+ |

The hover text of a count with a plus is "Counts may leave out work of mbp-dev" (kept old rows are counted, so "is not counted" would be wrong). A heading of a repository that is not on this machine has only rows of other machines; with no work among them it keeps "Can't tell".

The notice stays one line for each machine above the list, in every view, and blocks nothing. When nothing of that machine was ever read it ends "Its activity is not available." in place of "Its work is not shown.". With kept rows it still says "Its rows are old: last read 5m ago.", and those rows keep their "old" mark.

    ⚠ Can't read mbp-dev: it did not answer in time. Its activity is not available.

    forge        Idle on this machine      [Start work]
    hermes       1 working
      Ring the bell                        Working

Nothing is stored: the next good read (a read is due every 15 s) gives plain counts and texts, and no notice.

The change is in `logic.js`, the places in `views.js` that draw a count, `WHERE_DATA` in `states.js`, and `home/docs/lists.md`. The layout check draws an unread machine too. Tests: an unread machine with an empty and an active local view, filters, kept old rows, a local failure together with an unread machine, and the reconnection.

## Cut and why

- A Try again button in the notice: Home reads the machine again by itself, and Refresh is there.
- Any change to `machines.js`, the server or the API: the page already has all it needs.
- A new notice component or style: the line exists.

## Open questions

None.

## Deviations

- T1 commit 6d51295d — deviation: the hover text is "Counts may leave out work of mbp-dev", because kept old rows are counted; on a phone a long repository name is cut sooner beside "Idle on this machine" — not fixed: none
- review commit 5189d905 — deviation: a heading with no folder here says "Can't tell" only when all its rows are of other machines; the unread machine has a layout walk of its own, because a Refresh in the seeded Home ends in a failed local read — not fixed: none

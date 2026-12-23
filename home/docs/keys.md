# Web Home: keys, selection and title

Paths are from the repository root. The root `AGENTS.md` applies too.

## The keys

Keys: `homeKey` in `app/logic.js` is the rule (pure, tested in `app.test.js`), and `onKey` in `app/main.js` listens. It works on the three lists, also with no rows, and not under a dialog; with a track that is alone only Escape and r do something.

Space opens the selected row's track beside the list and closes it again; j and k take an open peek along; Escape closes a toast first, then the innermost open thing: an agent menu, the open part of a row, the track. When a track closes, its row has the focus and is the selected one.

After a click or a focus in a track the keys that scroll (`SCROLLS`) scroll it and do not move the selection (`reading`): its `.tpane`, `.tfx` and `.clog` have `tabindex=-1` for that.

j and k move the selection from anywhere but a text field. On the Floor they go line by line, column by column, and h, l and the arrows to the sides go to the nearest row on that side, first in the same line; f is the switch List or Floor where it is drawn.

A text field has every key but Escape, which leaves it (`typing`; the Backlog's search box keeps the focus, and Escape clears its text); a text that waits in a field without the focus blocks no key, because it is kept.

The tabs of a track are a tablist (`onTabKey` in `main.js`: the arrows, Home and End open the tab they reach).

Each row of `views.js` (`ListRow`, `IssueRow`, `DoneRow`) has `data-row` (its key) and `data-lane`. Enter presses the row's `data-do`, o its `data-out` link, n the `data-start` link.

Enter never runs in the Done lane and never presses Archive, Try again or a `nokey` button ("Remove worktree", and Done on a Make it live row); a focused link or button keeps its own Enter and Space (but Space on the title of the selected row is the row's: it opens and closes the peek), and a focused summary, select or text field all its keys but Escape (the Backlog's search box too, which holds no new data back).

## The selection

The selection is `sessionStorage["forge.cur"]`; the app marks the row again after each draw (`mark`).

With a track open beside the list the selected row is that track's (`selectedOf`), so Enter never acts on another one than the person looks at.

If the remembered row is absent from new data, no row is selected until it returns or the person moves the selection. Enter and o do nothing without a selected row.

## Tokens of the Floor and controls of a row

A token of the Floor (`Token` in `views.js`) is made of the parts that `ListRow` has (`Title`, `Quiet`, `Act`, `Open`), so a change of a row's facts, buttons or forms is one change.

Its open part (`.fopen`) stands under its line, as a column is too narrow for a question, and has the row's `data-row`, so a typed text is the same in both; `rowEls` in `main.js` leaves it out.

A token has no strip, no time and no big button (only a release has its button drawn): the one button and the chevron take the place of the plan count on the token that is selected, open, under the pointer or has the focus, so Enter, a pointer and Tab all find them.

The second click of a double click presses no button of a row that came under the pointer with the first one (`hit` in `main.js`).

On a machine with a touch screen the controls of a token take a tap on 36 px of height.

A control of a row stands over the title's covering link (`.hact` has the `z-index`); rule u of the layout check taps the middle of each one.

The field that a person types in keeps the focus and its place when List and Floor swap (`keepPlace` in `main.js`).

## Enter and confirms

- Enter in a text box presses its form's first button: Deny stands before Allow in the HTML, and the CSS draws Allow first.
- A confirm that comes while the confirm of another tap is open does not take its place (`confirmWaits`): its tap says that it asks first, and nothing ran.
- A confirm can open after a tap on another row, so its text starts with the name of its run or request (`actions.js`); a release text names its branch.

## The title

Title: `titleOf` in `logic.js` (the page and the repository filter, with the Needs-you count before it). While the count is not known (`countKnown` in the JSON) the app keeps the last known one; a title is set also while a busy field holds the new data back.

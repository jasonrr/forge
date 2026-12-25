# Web Home: keys, selection and title

Paths are from the repository root. The root `AGENTS.md` applies too.

## The keys

Keys: `homeKey` in `app/logic.js` is the rule (pure, tested in `app.test.js`), and `onKey` in `app/main.js` listens. It works on the three lists, also with no rows, and not under a dialog; a track that is alone also has the direct view, tab, theme, rail and guide keys where available.

Space opens the selected row's track beside the list (on the Floor, over its right end) and closes it again; j and k take an open peek along; Escape closes a toast first, then the innermost open thing: an agent menu, the open part of a row, the track. When a track closes, its row has the focus and is the selected one.

After a click or a focus in a track the keys that scroll (`SCROLLS`) scroll it and do not move the selection (`reading`): its `.tpane`, `.tfx` and `.clog` have `tabindex=-1` for that.

j and k move the selection from anywhere but a text field. On the Floor they go line by line, column by column, and h, l and the arrows to the sides go to the nearest row on that side, first in the same line; f is the switch List or Floor where it is drawn.

A text field keeps its keys while focused. Escape leaves the field. In a search box with text it first clears the text.

`/` focuses search on each list. Enter finishes a track search in the current view or submits an issue search on Backlog. While a repository or filter picker is open the browser keeps focus there. Escape closes the picker and restores focus to its button.

Enter and o do nothing without a selected row. Enter never runs in the Done lane and never presses Archive, Try again or a `nokey` button ("Remove worktree", and Done on a Make it live row); a focused link or button keeps its own Enter and Space (but Space on the title of the selected row is the row's: it opens and closes the peek), and a focused summary, select or text field all its keys but Escape (the Backlog's search box too, which holds no new data back).

Escape closes the Update box, and the focus goes back to the button that opened it; when the box opened by itself, to the page's heading. The second click of a double click does not close it (`hit` in `main.js`).

The guide opens with `?` or Shortcuts in the rail, and Escape restores focus. Its hints follow the controls available in the current view. `1`, `2`, and `3` open Home, Backlog, and Done this week; `[` and `]` move between loaded track tabs; `x` expands a peek; `g`, `t`, and `\` switch grouping, theme, and rail when their controls are available. Fields, menus, dialogs, browser modifiers, composition, and held action keys keep their usual behavior.

## The selection

The selection is `sessionStorage["forge.cur"]`; the app marks the row again after each draw (`mark`).

With a track open beside the list the selected row is that track's (`selectedOf`), so Enter never acts on another one than the person looks at.

If the remembered row is absent from new data, no row is selected until it returns or the person moves the selection.

## Tokens of the Floor and controls of a row

A token of the Floor (`Token` in `views.js`) is made of the parts that `ListRow` has (`Title`, `Quiet`, `Act`, `Open`), so a change of a row's facts, buttons or forms is one change.

Its open part (`.fopen`) stands under its line, as a column is too narrow for a question, and has the row's `data-row`, so a typed text is the same in both; `rowEls` in `main.js` leaves it out.

A token has no strip, no time and no big button (only a release has its button drawn): the one button and the chevron take the place of the plan count on the token that is selected, open, under the pointer or has the focus, so Enter, a pointer and Tab all find them.

The words of `.fst .hpn` ("no phase", a plan's count) are not drawn where they do not fit, never cut to a letter. Beside a token's button the status word is drawn whole or not at all, never cut to a letter; the button shrinks with an ellipsis only when it has no room beside the glyph. The list beside a peek goes back to its start for a token of the first column, so the line's head is in sight again.

The second click of a double click presses nothing and picks no choice (a link, a button, a field or a label) in a row or a peek that came under the pointer with the first one, and nothing that moved under the pointer after a click on the rail's button (`hit` in `main.js`).

On a machine with a touch screen the controls of a token take a tap on 36 px of height.

A control of a row stands over the title's covering link (`.hact` has the `z-index`); rule u of the layout check taps the middle of each one.

The field that a person types in keeps the focus and its place when List and Floor swap (`keepPlace` in `main.js`).

## Enter and confirms

- Enter in a text box presses its form's first button: Deny stands before Allow in the HTML, and the CSS draws Allow first.
- A confirm that comes while the confirm of another tap is open does not take its place (`confirmWaits`): its tap says that it asks first, and nothing ran.
- A confirm can open after a tap on another row, so its text starts with the name of its run or request (`actions.js`); a release text names its branch.

## The title

While the count is not known (`countKnown` in the JSON) the app keeps the last known one; a title is set also while a busy field holds the new data back.

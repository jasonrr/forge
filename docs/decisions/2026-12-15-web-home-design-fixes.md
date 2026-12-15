# Web Home design fixes: the confirm window, the loading line, tool calls in the chat, the line after an answer, the Answer block, and the Save bar of the edit form

Follows `docs/decisions/2026-12-06-web-home.md`, `2026-12-12-web-home-track-page.md` and `2026-12-15-web-home-live-and-edit.md`. Jason picked each fix from a mockup on 2026-12-15.

## Problem

Jason used web Home in the terminal browser and found six places that read badly.

1. **The confirm window with a release code.** `confirmPage` in `home/page.js` puts the form (label, field, hint, button) inside the row that holds Cancel. `form` is `inline-flex`, so the field, the hint and Release now are squeezed in one uneven row, and Cancel sits alone above them.
2. **"Showing the last data. New data is loading. Reload".** `homePage` and `trackPage` draw this line whenever `core.refreshing` is true. The page now swaps itself (`home/live.js`), so the line comes and goes, moves the lanes down, and tells the person nothing they must act on.
3. **Tool calls in the Chat tab.** `groupHtml` in `home/chat-page.js` makes the closed line of a group from every tool's full title, joined with commas. A title is the whole command (a Python heredoc, a long shell line), so one group fills the screen.
4. **The line after an answer.** `engine` in `herdr/mods/forge/load.js` gives back what `muster` printed (`printed`), and `toastOf` makes that the toast's title. After an answer that worked, the toast says only `answered`. Both Homes show it.
5. **The Answer block with several questions.** `requestBlock` in `home/page.js` puts every question and every choice in one form, and `form` is `inline-flex` (the same cause as 1). So a question starts on the line of the last question's choices, and the Answer button sits after the last choice. The text that explains a choice (`x.hints`) is not drawn at all there; with one question it is only a `title`, which a phone never shows.
6. **The edit form of a design or a plan.** `trackPage` draws the text box and then Cancel and Save in one form, and `form` is `inline-flex` (the same cause as 1 and 5). So the buttons sit beside the text box, and Save is off the screen.

## Chosen approach

1. **Confirm window.** One column, for every confirm page (Release now, Roll back, Archive, End session):

```
┌ Confirm ──────────────────────── ✕ ┐
│ Release now? This moves production │
│ and starts the deploy.             │
│                                    │
│ Release code                       │
│ [________________________________] │
│ Only you know this code. A tap     │
│ without it releases nothing.       │
│                                    │
│             [Cancel] [Release now] │
└────────────────────────────────────┘
```

   The form is the column: the text, then (with `code`) the label above a field of full width and the hint under it, then one row at the bottom right with Cancel and the submit button. Cancel stays a link. No field, hidden value or check changes; only the HTML order and CSS.

2. **Loading line.** Remove the line from both pages. While `refreshing` is true, the first thing in `<main>` is an empty hidden mark (`<i id="loading" hidden></i>`), and CSS turns the Refresh icon in the header (`body:has(#loading)` on the icon, with the `spin` animation that `page.js` already has). `live.js` swaps what is inside `<main>`, so the icon starts and stops with no change to the script. The Track page has a Refresh icon too and gets the same mark, inside its rail, because on the Chat tab `live.js` swaps only the rail and the tab bar. The icon is found by a class (`rf`), because `home/backlog.test.js` holds that the Backlog page never has the word `refresh` in it. The "Reload" link goes: the page swaps itself, and with no script it loads itself again each minute as before.

3. **Tool calls.** In `groupHtml`:

```
▸ 2 tool calls · node --test home/*.test.js 2>&1 | grep…      ✓
```
   open:
```
▾ 2 tool calls
   ▸ node --test home/*.test.js 2>&1 | grep -B2…   completed ✓
   ▸ node --test home/*.test.js 2>&1 | grep -E…    completed ✓
```
   The closed line is the count, then the first line of the last tool's title, cut to one line with an ellipsis by CSS; a running group says "Running" and that same one line. Each row is a `<details>`: its summary is the first line of the title on one line (as `.trow .tg` does now), with the status and its icon; open, it shows the whole title in the `.cmd` box (fixed width, `white-space: pre`, scrolls sideways, at most about 12 lines high, then scrolls). A row whose title is one short line is still a `<details>`: one shape, no rule about length. Every value still goes through `esc`. The piece ids (`g-N`) do not change. `chat.js` replaces a piece by id and keeps the group open when it was open, but not a row inside it: an open row closes when its group is drawn again while tools run. Accepted: it stays open once the group is done.

4. **The line after an answer.** `muster decisions answer` prints `<status>: <outcome>`, and only the status word (`answered`) when there is no outcome yet. In the loader core, when the command worked (`bad` is false), the line starts with Home's own words, made in `model.js`: `Answered: <label>`, where the label is the picked choice's label (several questions: the labels joined with ", "), `Allowed` or `Denied` for a permission, and `a note` for typed text. A printed text that is only one lower-case word (the status) is dropped. Any other printed text is kept after it, on one line: `Answered: Merge · Merged.` (a leading `<status>: ` is cut). When the command failed, nothing changes: the toast says "That failed" with the engine's text. Both Homes get this, because both read `load.js`. A Reply is not changed: `muster reply` already prints one line made for Home.

5. **Answer block.** The form of a request with several questions, or one with `multi`, is a column:

```
Question  AskUserQuestion

1. Confirm window: is the stacked layout in the mockup right?
  ( ) Yes, stacked (Recommended)
      As the mockup shows. All confirm windows get the same bottom row.
  ( ) Other
      I tell you what I want in the text box.

2. The line 'Showing the last data...': what replaces it?
  ( ) Spin the Refresh icon (Recommended)
      Remove the line. The Refresh icon turns while data loads.
  ( ) Remove it, show nothing
  ...
                                                        [Answer]
```

   Each question is a block of its own with space above it. Each choice is one line of full width (the whole line is the label, so a tap anywhere on it picks), with its hint under the label in the muted colour when it has one. Answer is alone at the bottom right. A request with one question keeps its row of buttons, and each button that has a hint gets the hint as a muted line under the row of buttons, as "<label>: <hint>". No field name or value changes, so `POST /answer` does not change.
6. **Edit form.** The form is a column. Cancel and Save are in a bar above the text box, at the right, and the bar stays at the top of the edit area while the text scrolls (`position: sticky`). Save is the primary button. Jason asked for a bar that stays at the top or the bottom; the top is taken because a phone's keyboard covers the bottom.

Tests: `home/*.test.js` for the edit form's order, the Answer block's order and its hints, the confirm page's order, the missing line and the `#loading` mark, and the group's HTML (a title with a newline and with `<`); `herdr/mods/forge/load.test.js` and `model.test.js` for the new lines. After the merge: `launchctl kickstart -k gui/$(id -u)/com.forge.home`, and Jason looks at the six places.

## Cut and why

- **Keeping an open tool row open while its group changes.** It needs state in `chat.js`. The full command is readable once the group is done.
- **A new line after a Reply.** `muster reply` prints a line written for Home (`engine/muster/track.py`), so it does not have the fault.
- **Showing a tool's output.** Not asked; the relay's events would need more reading.
- **A new look for native Home's confirm.** It has its own second tap and does not have this fault.

## Open questions

None!

## Deviations
- T1 commit 734c5297 — deviation: answeredLine moved above the comment of answerArgv (the coder put it between that comment and its function); native Home tests keep LINE where the fake fails or for Reply — not fixed: none
- T2 commit 158e46f1 — deviation: confirmPage no longer calls post() for the no-code case: the one form draws its own hidden inputs — not fixed: none
- T3 commit 815c2eb4 — deviation: none — not fixed: none
- T4 commit 19ebad63 — deviation: none — not fixed: none
- T5 commit 334c31c3 — deviation: none — not fixed: none
- T6 commit 64f4074f — deviation: none — not fixed: none

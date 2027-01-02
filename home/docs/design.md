# Web Home: design

Paths are from the repository root. The root `AGENTS.md` applies too.

## Theme and CSS

Only the shell loads scripts: `/app/theme.js`, a plain script in its head that sets `data-theme` on `<html>` from `localStorage["forge.theme"]` before the first paint, and `/app/main.js`; the confirm and release pages have none (see the lock in [Server and safety](server-and-safety.md)) and follow the system's theme.

A colour has its light and its dark value in one `light-dark()` (`COLORS` in `design.js`, `:root` in `page.js`), never in a `prefers-color-scheme` rule, which would not follow the switch.

`light-dark()` needs Chrome 123, Safari 17.5 or Firefox 120: `themed` in `design.js` writes the light values plain first and the pairs inside `@supports`, so an older browser gets the light page.

The size and tone tokens in `design.js` and the icons in `app/icons.js` and `vendor/lucide.json` are covered by `THIRD_PARTY_NOTICES.md`.

## Motion

Motion: `home/app/motion.js` is the one place that moves a row, a token, a peek, a dialog or an open part; the knob of a switch, a toast, a spinner and a loading bar have their own CSS. `update` in `main.js` keeps what is on the screen (`look`) before a draw, and a layout effect runs `play` after it. The new state is always drawn at once; a motion only shows the way there, with `Element.animate`, only `transform` and `opacity`, under 250 ms (`TIME`), never on the first draw and never with `prefers-reduced-motion`. A row or a token moves (`movesOf`) only when new data changed a group or a column at the same address and width; new data that comes while it moves takes it on from where it is. A changed icon changes over, and the newest bar of a strip grows (`grownFrom`). A peek slides in and out, and a dialog and the open part of a row ease in, only when they were not there before. The one motion of a track without an end is the glow of the current phase's chevron while an agent works (`horb`, `hglow` in `page.js`) with the bars of its icon, or the turning hand of the wrap-up icon (`.p-t`, `hspin`). What has gone is drawn once more as `.ghost`, outside `#app`, with no tap and no focus.

## List filters

The toolbar sits outside the scrolling list. Its native dialogs open in the top layer so the list and peek cannot clip them. On a phone the dialogs are scrollable sheets with their lower edge above the keyboard (`--kb`). The glass filter row is 46 px high with 44 px targets, an 8 px gap, then the 48 px views and Start work. The list leaves that height plus the safe area at the end.

## Layout check

By default `node home/layout-check.mjs` runs both parts in order. Use `--part layout` for the pages at each screen size and the width sweep, or `--part interactions` for the walks that follow it. Each part starts a fresh server and Chrome profile, so they can run in parallel. Use `--require` to fail if Chrome is missing and `--shots <dir>` to keep screenshots.

The filter walk taps the pickers, searches a repository, chooses and removes a phase, checks Escape and Back, and checks search above a simulated phone keyboard. It also verifies the live issue count and both ways to clear a submitted issue query.

Layout: `node home/layout-check.mjs` draws the pages from a seeded server in headless Chrome at 390 px and 1280 px, at 844 x 390 px (a phone held sideways) and 1280 x 500 px (a low window), and fails on sideways overflow, text nearer than 16 px to a phone's edge, an empty gap in an open row, a dialog that does not fill a phone screen, a list whose end is under the phone's bars, a target of a list under 44 px on a phone, closed rows of a phone that are not of one height, a pull request with no link, two texts or controls of a row that lie over each other at any width from 360 to 1800 px in steps of 40, an issue list of Start work too low to use, something drawn over a control of Start work, a control of Start work under 44 px on a phone, a menu of Start work whose arrow is not on the line of its words where the browser draws menus as `base-select` (the terminal browser does), a menu of the chat box that does not open above its button, pictures of Start work that are not uploaded or reach outside the dialog, or a fixed element outside the screen, a row that opens on a phone and hides rows of another group or its own title, a stuck heading with no row of its group under it, a token of the Floor that is not in its column or lies over its neighbour, a control of a row that a tap on its middle does not hit, a repository with no Start work at its name, a Floor that does not hold five repositories in 1650 x 900 px, a Floor column under 145 px, a Floor that is narrower beside a peek than without one, a selected token that is not in sight beside the peek, a token's button outside its token or with cut words from 1336 px, a rail's button that is wrong in one of its states, and on the chat a picture that does not load or is wider than its message, a thumb row not above the box or outside the 16 px margins, a control for pictures under 32 px, a key row of the chat box that is wider than the form or wraps, a chat log under 120 px high or a reply box that is not on the screen (also at 390 x 500 px, a phone with its keyboard up), and on a phone any target of a track under 44 px (it draws a real 2400 x 1600 px PNG from a temporary folder); its walk of the compact track header fails when the header and the tabs are not on one row, when the header keeps room it does not use, when the status line and the way back are not at the left of the full page, when a tab of the full page is cut off or cannot be tapped, a tab label touches another or is nearer than 16 px to a phone's right edge, a count shows or hides at the wrong width, a tab does not open through a fold and an unfold, or when the yellow dot and Close are not at the right of the side panel; its walk of Start work, on a wide screen and on a phone with a faked keyboard, fails when a place or an agent that is off does not say why, or a place that is off does not look off, when the picked issue has no plate, when closing does not give the focus back, when the button does not say what is missing or is not above the keyboard, and when a refusal or a close loses the text; run it after any change to the CSS (`--shots <dir>` keeps the pictures).

Chat cards: `.paper` gives every card its padding, and a kind may set another. The interactions part draws each kind of Assistant card and its ended states at both widths, and fails when text or a control is nearer than 8 px to the card’s edge.

## Settings

Settings keeps the section rail and the current article independently scrollable. At 760 px and below a native menu in the header replaces the rail, repository tabs wrap, and fields move under their labels. The layout check exercises the light and dark themes, section widths, keyboard editing, stale saves and first setup through the selected repo in Start work.

Track uses the approved compact layout in `docs/decisions/2026-12-28-compact-track.md`: 330 px Overview at 860 px track width, labeled bottom navigation and scrollable sheets below it, with the question after Chat or first without it. Below 860 px, the Working activity graph occupies 75% of its available header space; the status details remain expandable.

The Home and Settings viewport grids apply the top safe-area inset once at every width, including the rail. Zero inset leaves their ordinary spacing intact.

Track's composer and navigation use the Home glass treatment, with opaque surfaces when reduced transparency or higher contrast is requested. The chat log scrolls behind them and reserves room at the end for both controls.

# Make it easier for the Floor to show

Issue #933. Followed: `docs/decisions/2026-12-22-home-redesign.md` (the Floor is a switch on Home, shown only with room; the peek is 410 px), `home/AGENTS.md` (the lists, the keys, the state map), and the `home-floor` lessons in `docs/learnings/home.md` (check a new control in the peek and at each width; a state table ships with its walk).

## Problem

The Floor is rarely on screen.

- Its switch shows only from a window of 1336 px (`FLOOR` 1280 + the 56 px rail).
- An open peek takes 410 px from it, so below 1746 px the Floor turns into the list while a track is open. In a usual window every peek ends the Floor.
- The rail goes to icons only by a rule of width. The person cannot make it narrow.

## Chosen approach

Jason chose 1 to 3 in a question round. The numbers in 3 and the rules in 4 are my choices.

1. **The peek lies over the Floor.** While the Floor is drawn, the track (410 px, the same component) is laid over the right edge of the list's area, with a shadow on its left. The Floor stays drawn at its full width under it. The Floor's area scrolls sideways (410 px of clear space at its right end while a peek is open), and the selected token is scrolled into view, clear of the peek, when the peek opens and when j, k, h, l move it. The list keeps the peek beside it as today. Space, Escape, a title's click and `Open full page` do what they do today.
2. **A button collapses the rail.** A button at the rail's head switches it between full (232 px) and icons only (56 px, the present `SLIM`). The choice is this browser's (`localStorage["forge.rail"]`), not the address's. It is drawn from 900 px up; a phone has no rail. Where a width rule already forces icons (the list with a peek under 1280 px, the Floor under 1512 px), the button is drawn, disabled, with the reason as its title ("No room for the full rail at this width").
3. **The Floor needs less room.** The Floor is offered from `PEEK_MIN`, a window of 1100 px: `FLOOR` becomes 1044, so each of the six columns has at least 145 px (172 px for the repository's head). A peek takes no room from it any more, so `drawnOf` no longer subtracts 410, and `WIDTHS` has one threshold. If the layout check finds two texts of a token over each other at 145 px, the plan raises `FLOOR` to the least width that is clean and says the number.
4. **What follows from it.** With the Floor drawn, the Group switch is not there (as today); a peek no longer changes List or Floor or the grouping. `home/states.js` table 3 changes: the step "open or close the peek" changes `peek` only, and `WHERE.width` gets the new thresholds; `states.test.js` walks it. `home/layout-check.mjs` gets the new widths (1099 no Floor, 1100 Floor, 1100 Floor with a peek over it, the token in the last column visible beside the peek, the column floor of 145 px, the rail button in each state). `home/AGENTS.md` says the new rules.

```
1336 px window, Floor, peek open on "Fix login"
┌──┬──────────────────────────────────┬─────────────────┐
│F │ Home   View [List|FLOOR]         │ Fix login     x │
│» │        Design  Plan  Build  Revi │ Overview Chat   │
│⌂³│ forge  ▢ a     ▢ b   ▣Fix   ▢ d  │ Needs you:      │
│☰ │ show          ▢ e           ▢ f  │ Merge?  [Merge] │
│✓ │ muster ▢ g                       │                 │
│  │  ← the Floor scrolls under it →  │ [Reply.......]  │
└──┴──────────────────────────────────┴─────────────────┘

The rail: full (232 px)      icons (56 px)
┌──────────────┐             ┌──┐
│ F Forge   «  │             │F │
│ ⌂ Home     3 │             │» │
│ ☰ Backlog 12 │             │⌂³│
│ ✓ Done     5 │             │☰ │
│ Repos        │             │✓ │
│  forge       │             └──┘
└──────────────┘
```

## Cut and why

- Hiding the rail fully (0 px): gains 56 px and needs a second place for the views. Not chosen.
- A key for the rail button: nothing breaks without it.
- The peek over the list too: the list has room beside the peek; only the Floor lost its place.
- A click outside the peek to close it: Space and Escape do it, and a click on another token must move the peek.
- The rail choice in the address: it is a taste of the browser, like the theme.

## Open questions

None.

## Deviations

- T1 commit ce77037c — deviation: the check that the rule "each column of a drawn Floor has room" can fail uses `drawnOf(s.at, s.width + FLOOR + 56)`, not the plan's `+ 1044` (the width is 0 in a small window, so `+ 1044` drew no Floor) — not fixed: none
- T2 commits 3f9cef50, 9ed6d708, 69464e66 — deviation: after a picture at 1100 px Jason confirmed 1044 for `FLOOR` and asked that the words "no phase" of a token are not drawn where they do not fit (`.fst .hpn` wraps out of its one line); two walks set the seed's c9 to the merge phase and back, because the seed has no track in a right-hand column; rule u of the layout check scrolls a control to the middle sideways too; the open part of a token is `min(820px, 100cqw - 196px)` wide beside a peek; the peek's shadow is `#0008`; a token's button shrinks with an ellipsis only after its status word has no room left ("Open…" at 145 px) — not fixed: none
- T3 commits 055648f5, ad607a62 — deviation: the layout check's `size()` waits one frame after a resize, because the rail's width now follows a redraw at a crossed width and not CSS alone; the two cases with a track are in `home/app.test.js`; with the rail icons only, a track alone (`/track`) shows no links to the other machines, as under 900 px today (review p3, kept: the narrow rail has no room for them and that page has no list to put them under) — not fixed: none
- T4 commit ec157d00 — deviation: none; the task had no review of its own, /forge:review-branch reads it — not fixed: none
- review — deviation: the Floor has one threshold (1100 px); `WIDTHS` also holds the rail's two (1280 and 1512 px), which `railOf` needs — not fixed: none
- review commit e37f1044 — deviation: a token of the first column scrolls the Floor back to its heads beside a peek (`scroll-margin-left`); the rail is in state table 3 with its step and walk; beside a peek only the long hint of the Floor is hidden; the double-click guard holds for labels and fields; the status word of a token with a button is whole or not drawn; one walk of the layout check puts its token in the Merge column with a merge request, because setting the phase never moved it — not fixed: none

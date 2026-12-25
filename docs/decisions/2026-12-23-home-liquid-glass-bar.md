# The phone's two bars in web Home are lower and made of tinted glass

> Superseded in part (2026-12-24): The glass filter row is 46 px high and opens pickers. Search replaces both bars while typing. See [Filter the current view in Home](2026-12-24-home-filter-toolbar.md).

## Problem

On a phone (under 640 px) web Home has two floating bars: the filter row, and the three views with the round Start work button. Together they are 112 px high, plus the space under them. They are opaque, and a fade behind them hides the list before it reaches them. Jason wants them lower, and like tinted liquid glass: the list that scrolls behind them stays visible. The example is the Superhuman app on an iPhone.

## Chosen approach

CSS only: the phone block of `LIST_CSS` in `home/page.js` and new colour pairs in `COLORS` in `home/design.js`. The markup, the drag and wheel scroll and the edge fade of the filter row (`watchBar` in `home/app/main.js`) stay.

| | Now | New |
|---|---|---|
| Filter row | 48 px | 36 px |
| Gap | 8 px | 8 px |
| Views | 56 px | 48 px |
| Start work button | 54 px, raised key | 48 px, flat glass, in line with the views |
| Both bars | 112 px | 92 px |
| Space under them | `max(12px, safe area)` | `max(12px, safe area - 14px)` |

- **Glass.** The filter row, the views and the round button each get a tint of the plate colour (dark `#272a27` at 70%, light `#e6e8e4` at 60%), `backdrop-filter: blur(8px) saturate(180%)` with its `-webkit-` form for Safari 17.5, a 0.5 px light rim that is brighter at the top, and a small shadow. The glass stands on the element itself, not on a pseudo-element.
- **No fade.** `.hbar::before` goes. The list runs to the bottom of the screen, also between and under the bars. A tap in the gaps around the bars does nothing, so a tap that just misses a bar never presses a button of the list behind it.
- **Selected view** is a see-through light or dark layer, not a solid colour. The count badges keep their solid colour, so the small numbers stay readable.
- **Words stay readable.** Text and icons on the bars use the full ink colour. The tint is the clearest that keeps 4.5:1 when a yellow button or solid text is right behind a word (calculated in dark: 4.84 for the yellow count on a yellow button, 5.11 for text on text; light is higher). A yellow count right over one solid area of the text colour is lower (calculated: 4.04 dark, 2.52 light) and is accepted: blurred letters are never one solid area. A test in `home/design.test.js` holds this calculation.
- **Targets stay 44 px.** The filter links are 44 px high and reach 4 px over and under their 36 px row. Each view is 40 px high and reaches 4 px over and under itself, to the edges of its 48 px bar. Rule m of `home/layout-check.mjs` measures this.
- **What follows the height:** `--bars` (the list's end and scroll padding) and the place of toasts and the New data pill.
- **Off state.** When Start work is off, the round button keeps the look and the reason of a button that is off.
- **Less transparency.** With `prefers-reduced-transparency: reduce` or `prefers-contrast: more` the bars are solid plate colour with no blur. Safari on the iPhone knows only the second one (Increase Contrast).

A prototype of this CSS was drawn on Home's seeded pages in headless Chrome at 390 px, dark and light. It showed the sizes above. It also showed a very faint sharp copy of the text under the blur.

Check before merge: `node home/layout-check.mjs`, `node --test home/*.test.js`, and a look on a real iPhone in Safari. If the faint sharp copy also shows there, Jason picks what to do: more blur or more tint changes the look.

## Cut and why

- **Bent light at the edges (real refraction).** It needs an SVG filter in `backdrop-filter`, which Safari does not draw. On the iPhone nothing would show.
- **Glass on the top bar, toasts and dialogs.** Nobody asked, and no list scrolls behind the top bar.
- **Bars that hide on scroll.** The lower bars solve the height.
- **A setting for the tint.** One value that is readable is enough.

## Open questions

None.

## Deviations

- T1 commit 03c49f21, 885ab45d — deviation: two additions from the task review. The focus ring of a filter link is drawn 7 px inside the link, because the lower row no longer clips it, and the contrast test also checks that the bars' CSS uses the colours it measures — not fixed: none
- review — deviation: a tap in the gaps around the bars does nothing (it went to the list in the approved design). Jason decided this after the review found that a near miss could press Allow (https://github.com/jasonrr/forge/issues/895). Two sentences above were also corrected: how far a view reaches, and the contrast of a yellow count over solid text — not fixed: none

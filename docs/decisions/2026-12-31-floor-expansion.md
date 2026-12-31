# Connect a Floor card to its expanded details

## Problem

A Working card opens a yellow panel unrelated to its column. Row action styles stretch the reply buttons and leave the text low.

## Chosen approach

Use the approved [six-position mockup](2026-12-31-floor-expansion-mockup/floor.html). Keep one panel under the repository line. Its tint and top border match the open card. A triangle in the same color points up from the border at the center of that card's column. Center the contents at up to 820 px and keep them reachable beside the peek. Within a stack the pointer stays put. The tint and up chevron identify the open card and its full title heads the panel. Keep the keyboard selection independent.

Preserve the shared reply bar's native sizing in Floor and List. Follow the December 23 Floor and December 27 Home row decisions and the Home lessons on browser geometry, focus and touch.

## Cut and why

No second stripe on the panel, connecting line across other cards, extra controls or new state. The mockup's sample cards illustrate existing controls.

## Open questions

None.

## Deviations

- T1 commits f4dcf243, 1b82cbb3 — deviation: none — not fixed: none

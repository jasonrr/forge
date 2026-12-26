# Put phone controls in the Home header menu

## Problem

Settings, Shortcuts, Update, Refresh, the theme switch and links to other machines take several rows below the last repo. A busy list puts them far away. See #1006.

## Chosen approach

Use A in [the phone mockups](2026-12-26-mobile-home-controls-mockup/options.html). On phone list pages put a labeled ••• button beside the count, even when there are no results. Open the same kind of native bottom sheet as the Dec 24 filter toolbar. Show Settings and Shortcuts, then Update and Refresh in two columns, followed by the theme switch and any machine links. Close with ×, Escape or a tap outside. Return focus to •••, including after Update and Shortcuts. Keep the Dec 23 Update warning action, desktop rail, tablet links, filters and bottom navigation. Follow the Home learnings on checking actual phone layouts and long names.

## Cut and why

B needs a permanent row and C keeps the whole grid on screen. Neither ships. Reuse existing actions and dialog handling.

## Open questions

None.

## Deviations

- T1 commit f3f1e6ec — deviation: none — not fixed: none

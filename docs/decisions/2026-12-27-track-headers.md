# Track titles, progress and attached tabs

> Superseded in part (2026-12-28): Track opens on Chat when available and uses compact Overview and bottom sheets instead of attached tabs. [Decision](2026-12-28-compact-track.md).

## Problem

In Peek, the phase bars looked like the tab underline. Finding the title, the current step and the next action required scanning differently in each view.

## Chosen approach

Jason approved A in [phase-options.html](2026-12-27-track-headers-mockup/phase-options.html). Use its title-first hierarchy, left status stripes on List rows, Floor tokens and track headers, consistent List button widths, six phase chevrons in List and both track sizes, and attached tabs. Show the current phase name beside the compact progress graphic and within the labeled one. Keep the plan count (done/total) on rows and tokens and add it to the track header when available. Floor columns already show phase. Preserve existing facts, icons, actions, accessibility, responsive behavior, themes and motion. Example data and comparison controls stay in the mockup.

Earlier studies in the same folder were compare.html, track-first.html and detail-tabs.html. Follow the Home redesign (2026-12-22) and Floor widths (2026-12-23), including the home-floor lesson about testing narrow tokens and the 410 px Peek separately.

## Cut and why

No new view setting or data model. Each surface has the phase, status and plan facts it needs. The example chat and sidebar only show the headers in context.

## Open questions

None.

## Deviations

- T1 commits 69378d9a, 87839c0d, 407ff832, 7713ed7b — deviation: also updated home/docs/keys.md because it described the count disappearing on selection. Phone titles and updates align at their centers to keep a consistent row height. — not fixed: none

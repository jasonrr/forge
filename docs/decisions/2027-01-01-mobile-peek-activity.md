# Activity in mobile and Peek headers

## Problem

Checking recent activity interrupts Chat on phones and in Peek. Overview duplicates the links in the bottom bar.

## Chosen approach

See [mobile](2027-01-01-mobile-peek-activity-mockup/mobile.html) and [Peek](2027-01-01-mobile-peek-activity-mockup/peek.html). Compare the [three header states](2027-01-01-mobile-peek-activity-mockup/states.html). Below 860 px of track width, replace the Working icon and label with the two-hour activity graph in the same row. Use 75% of the space previously available to the graph, leaving the rest as a gap before the count. Bottom-align the graph, progress text and phase chevrons. Keep Working accessible to screen readers and show the time and activity details on tap. With no activity data, keep Working visible. Needs you, Done and other statuses keep their normal labels and controls with no graph.

Remove Overview from the bottom bar. Keep Chat when available, then Design, Plan, PR and Terminal.

Without Chat, open on the track card and keep questions and actions reachable. Closing a sheet or following an old Overview link returns to Chat or that card. Preserve drafts and scroll position. Keep the wide sidebar unchanged.

Follow the Dec 28 compact Track and Dec 29 sidebar content decisions and the Home lesson on testing Peek separately from phones.

## Cut and why

Skip a separate activity sheet and toggle. The header already folds when reading. A card alone would hide activity whenever there is no card.

## Open questions

None. Jason approved the revised previews.

## Deviations

- T1 commits 15862bf2, 913dc00f, 6311fe82, 2030b9b6 and eccc6ed0 — deviation: long status text wraps below the activity row so the graph stays visible. The card uses the existing track actions when Chat is unavailable. No outstanding implementation findings.

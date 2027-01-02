# Open Track on Chat with a compact Overview
> Superseded in part (2027-01-01): [Mobile and Peek activity](2027-01-01-mobile-peek-activity.md) removes Overview from narrow navigation and puts activity in the Working row. The wide sidebar stays.

## Problem

Overview and Chat repeat facts, yet checking the current task interrupts the conversation. The attached tabs use space above every view and put phone controls out of reach.

## Chosen approach

Jason approved [the six scenarios](2026-12-28-compact-track-mockup/states.html), refining [the original layout](2026-12-28-compact-track-mockup/detail.html). Ship their visual details including icons, colors, typography, spacing and positions. The six scenarios take precedence. Keep Home themes, the title and phase hierarchy from Dec 27, and the Dec 24 reading room behavior.

Default to Chat when available. On wide screens put the activity, plan tasks, document and terminal links, PR checks, linked issues and run details in the compact right Overview. Other views take the main area with a way back to Chat. On phones and narrow Peek use Home's floating bottom bar with labeled icons. One sheet opens at a time with its own scroll, short for empty states and expandable for reading. Keep the conversation, position and draft when returning. With no Chat lead with Overview. Keep explicit links, navigation, editing, terminal, warnings and actions.

A pending question appears once after the conversation or first in Overview without Chat. Use full-width choices, free reply and the yellow Needs you shortcut even inside sheets. Preserve approval and multiple-question behavior. Follow the Dec 26 phone controls and Home lessons on 360 px touch, 410 px Peek, long questions and controls staying reachable.

## Cut and why

Remove Recent work at Jason's request. Keep activity. The scenario switches, sample data and inactive controls are for comparison only.

## Open questions

None.

## Deviations

- T1 commits 420d2e13, 617f89bc — deviation: removed the unused commit summary in home/model.js along with Recent work. Kept the live agent controls, activity legend and accessible touch sizes. Background plan read errors appear with Overview, including in its phone sheet. — not fixed: none
- review commit 58d3c93f — deviation: none — not fixed: none

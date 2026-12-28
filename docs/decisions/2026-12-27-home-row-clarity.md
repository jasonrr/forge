# Make Home rows easier to scan

## Problem

A row can repeat the same question, status, or PR. Two Review buttons have different effects. A PR can read as ready while checks run. The expansion control consumes a column even on rows without details. At phone and intermediate widths buttons jump, and a question can look like a separate row.

## Chosen approach

Jason approved [the compact mockup](2026-12-27-home-row-clarity-mockup/rows.html). Apply its hierarchy and wording to Home List, Floor, Backlog and Done. Examples illustrate different data, without changing which actions are offered.

- One primary action. Review PR opens the PR tab, Start review starts the agent. Answer…, Allow…, Reply… and Details… expand directly. Only when there is more, make the status and small chevron one accessible disclosure. Show it pointing up to close. Keep track links, remote links, keys, forms, drafts, safety checks and secondary actions.
- One flush highlight connects the header, question and controls. Keep the title aligned. Show information once, preserving full explanations, warnings, links, checks, phase, progress, activity, issue, branch, place, model and age as space permits. Show adverse Done outcomes. Say Waiting for checks during a pending merge check, with no misleading ready text or active Merge. Remove the Floor hint.
- Slim 30 px button faces, 44 px tap areas in the list and on phones. Center actions beside title and branch on phones and in the row on wider screens. Keep Floor compact, with the selected token and open part connected. Reuse existing tokens and responsive layout.
- Follow the 2026-12-22 Home redesign and 2026-12-23 Floor decision, and home-floor lessons about focus, touch and data-open. Check all 13 lane/status pairs plus sparse and busy rows at phone, intermediate and desktop widths.

## Cut and why

No hover-only controls, extra menus, new state or engine changes. The existing facts and disclosure mechanism suffice.

## Open questions

None.

## Deviations

- T1 commits d3ffcfd4, 52b5ac3c — deviation: none — not fixed: none
- T2 commit 06c36b82 — deviation: none — not fixed: none

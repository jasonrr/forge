# Show available and active work on Track
> Superseded in part (2027-01-01): [Mobile and Peek activity](2027-01-01-mobile-peek-activity.md) removes Overview from narrow navigation and puts activity in the Working row. The wide sidebar stays.

## Problem

Opening each panel to discover whether it has content interrupts Chat. Terminal repeats the harness and model.

## Chosen approach

Jason approved [the matching markers](2026-12-29-sidebar-content-mockup/markers.html) including removal of the activity legend. Keep the activity chart, times and accessible detail. Follow Dec 28 compact Track and Dec 29 Track glass, with the Home touch and Peek lessons.

Show Design, Plan, PR, Terminal in that order on Overview and after Chat (when present) and Overview on mobile. For the first three use a hollow circle when empty, solid when available and green ◔ during activity. Keep empty labels muted even during activity. Give links accessible status. Use actual working design and planning phases, PR review or running checks and identifiable live edits. Never infer a specific edit from generic work. Keep counts, tasks, PR facts and checks, clickable empty panels and Terminal access.

## Cut and why

Remove repeated Terminal details and extra status words. The mockup key and scenarios are illustrative. No extra polling.

## Open questions

None.

## Deviations

- T1 commit a5dc754c — deviation: reflected Chat's existing replay readiness in home/app/chat.js to suppress markers from old events during reconnect. All planned behavior is covered. No outstanding issues.

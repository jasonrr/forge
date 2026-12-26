# Filter the current view in Home

> Superseded in part (2026-12-26): phone Home controls moved to the header sheet.

## Problem

Listing repos in the rail makes them look like destinations. Search only has a place in Backlog.

## Chosen approach

Keep Home, Backlog and Done this week in the rail or bottom navigation with counts across repos. Keep the repo when changing views as today. On desktop put All repos, Needs you on Home, Filter and search above results. Keep grouping and List/Floor in the header. Show the filtered count, removable selections and Clear all. Clear search keeps other filters.

Use one glass row above phone navigation. Keep only the title, logo and count at the top. Open bottom sheets for the searchable repo list with working and needs counts and for filters, with grouping separate inside the sheet. Put Update in the footer. Search replaces both bars just above the keyboard. Done keeps the query visible in the row. A chosen phase like Build can be removed there. Preserve the view's controls with long names and at narrow widths.

Home filters by phase, status, where work runs and pull request. Search tracks on Home (including Floor) and Done. Keep Backlog's issue search, author and repo labels. Keep URL navigation, typed drafts, partial data warnings, keyboard access and existing Start work scope. Follow the phone glass decision of Dec 23 and the Home learnings on popup clipping and phone reachability.

## Cut and why

No new destinations, saved searches or query language. Ordinary text and field choices cover the approved states.

## Open questions

None.

## Deviations

- T1 commit d8ea2630 + 237ed08d — deviation: none — not fixed: none
- T2 commit 25e9b734 + 60fd5fbd + afa6cce4 — deviation: wait for the Update animation to finish before measuring its final position because a timed check caught it mid-motion — not fixed: none
- review commit ef896c3c — deviation: none — not fixed: none

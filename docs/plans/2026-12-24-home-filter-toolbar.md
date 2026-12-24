# Filter the current view in Forge Home
**Design:** `docs/decisions/2026-12-24-home-filter-toolbar.md`
Branch `feat/i-m-still-not-happy-with-the-filter-ui-o`
Verify with `node --test home/*.test.js && node home/layout-check.mjs --require`.

## Task 1
**Filter tracks before grouping**
**Exists because:** The list, Floor and keyboard must agree which rows are present.
**Model:** sonnet
**Files:** home/app/logic.js, home/list.test.js, home/app.test.js, home/states.js, home/states.test.js.
**Steps, test first:** Test placeOf/placeHref round trips, combinations and clear, counts and no match on screenOf. Follow the December 22 Home redesign's rowsOf, matches and screenOf. Use optional URL fields q on Home and Done and phase, status, runsIn, pr on Home. Expose filter choices and labels from row facts, including PR presence, via a shared helper. Match words in title, branch, repo and issue/PR numbers. Filter before grouping, omit empty groups when narrowed. Preserve Needs you, unknown, failed and loading states. No match offers clear search or filters. Preserve shape, grouping, peek, tab and repo through filter edits. Switching views carries repo but drops view-specific filters. Leave Backlog's q/by/label handling to Find. Keep global counts from unfiltered rows. Record the transitions in WHERE_STEPS and test representative changes without multiplying the walk. Follow the Home lesson on comparing query values.
**Verify:** `node --test home/list.test.js home/app.test.js home/states.test.js`

## Task 2
**Put filters above desktop results and above phone navigation**
**Exists because:** Repo links in the rail read as destinations and controls at the top of a phone are out of reach.
**Model:** sonnet
**Files:** home/app/{views,main,logic,icons}.js, home/page.js, home/design.js, home/{app,list,design,states}.test.js, home/layout-check.mjs, home/docs/{lists,design,keys}.md and supersession notes in the affected docs/decisions.
**Steps, test first:** Replace obsolete rail, strip and scrolling tests with toolbar assertions and Chrome walks. Follow Lists, ViewBar, Find, main.js viewport and keyboard handling, Dec 23 glass, Update and Dec 24 shortcuts decisions. In both layouts keep view counts global via countOf with null repo and result counts scoped, keeping needsSay and uncertainty. Use task 1 place fields and choices, leave Start and row forms scoped correctly. Wide header retains grouping, List/Floor and Start. Replace repo navigation and Needs strip with All repos picker (search, icons and both counts), Needs you toggle on Home, Filter menu and live search with / shortcut. Show selected filters, remove individually or clear all retaining grouping. Done gets repo and search. Preserve Backlog author, labels and issue search including Enter and failed reads, clearing repo-specific labels on repo change.
Phone title and count only beside logo. Glass row above existing navigation with repo, Needs you, + Filter, search. Show removable selections and compact overflow. Open accessible bottom sheets with grouping separate and clear all. Update in footer. While typing replace bars with query, clear and Done above keyboard, retaining visible editable query after Done. Preserve drafts, focus, Back, keyboard controls and refresh behavior. Remove retired scroll code and CSS. Follow Home lessons on clipped popups, hidden phone controls and stale results. Walk real taps, Escape, keyboard typing, search and no results, sheet reachability, changes across widths, long names, short viewport, Floor and peek. Check Enter stays on Home or Done and both Backlog search clear actions preserve by and label when q is present. Keep the Needs you shortcut to Home from other phone views. Update docs.
**Verify:** `node --test home/list.test.js home/app.test.js home/design.test.js home/states.test.js && node home/layout-check.mjs --require`

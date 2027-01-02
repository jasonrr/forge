# Replace the mobile and Peek Overview tab with inline activity

**Design:** `docs/decisions/2027-01-01-mobile-peek-activity.md`

Branch `feat/remove-overview-tab-from-mobile-peek-vie`

Verify with `node --test home/app.test.js home/track.test.js && node home/layout-check.mjs --require`.

## Task 1
**Put activity in the narrow status row and retire the Overview tab**

**Exists because:** Removing the tab alone loses the graph and leaves no selected tab or usable return path on tracks without Chat.

**Model:** sonnet

**Files:** home/app/{views,main,logic}.js, home/page.js, home/{app,track,focus}.test.js, home/layout-check.mjs, home/docs/{track-page,keys,design}.md. Keep the API and wide Overview intact. Follow Dec 28 compact Track, Dec 29 sidebar content and Track glass, and Home's lesson on checking the actual 410 px Peek.

**Steps, test first:**
1. Change the tab expectations in app.test.js and add Working, absent activity, Needs you, Done and other status checks. Prove failure. Replace obsolete narrow Overview browser expectations with Chat/return tests and check 360/390 mobile and 410 Peek plus wide. Assert graph visibility, 75% of available width, aligned bottoms, accessible Working, five-minute details on tap and no duplicate graph. Exercise draft retention, existing questions, non-Chat return, legacy links and keyboard navigation.
2. Reuse Strip's Trace and buckets in Track, keeping Working accessible. Use the 860 px track container, not viewport width. Replace only the Working icon and label when data exists. Keep status detail expandable, counts, chevrons and compact header. Leave other states, wide layout and Assistant alone.
3. Remove Overview from Tabs. Resolve old narrow Overview links to Chat when available, else the existing card surface with no duplicate Overview list or chart. Keep actions, errors, Needs you, close, Escape, focus and tab entry usable even when none selected. Preserve mounted chat, scroll and drafts. Keep wide sidebar, explicit wide links and chat-only tracks working. Update affected docs and run the browser walk.

**Verify:** `node --test home/app.test.js home/track.test.js && node home/layout-check.mjs --require`

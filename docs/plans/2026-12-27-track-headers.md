# Make track progress and actions easy to scan across Home

**Design:** `docs/decisions/2026-12-27-track-headers.md`
Branch `feat/i-d-like-to-work-on-the-ui-for-the-peek`
Whole check `node --test home/*.test.js && node home/layout-check.mjs --require`

## Task 1
**Carry title-first status, chevrons and attached tabs across Home**
**Exists because:** inconsistent progress symbols and competing underlines obscure which phase and tab are active.
**Model:** sonnet
**Files:** home/app/views.js, home/page.js, home/list.test.js, home/app.test.js, home/layout-check.mjs and affected descriptions in home/docs/{lists,design,track-page}.md.
**Interfaces:** reuse ListRow/Lamps, Token, Track/Phases and Tabs, existing t.plan.done/total, t.status.group, statusWords, phaseWord, PHASES and design.js tokens. No API or navigation changes.
**Steps, test first:**
1. Extend List and Track render tests for explicit row status, Floor title before status, persistent counts (including zero and absent plan), track header counts even with a question and phase/current semantics. Add browser assertions for chevron shape on both surfaces, attached active tab, equal List button widths, Floor count with selection and a visible 0/Y in List beside Peek at 1100px. Keep the count in the compact grid even where the Plan column used to disappear. Retain existing motion, keyboard, phone, pointer and overflow coverage.
2. Match A in docs/decisions/2026-12-27-track-headers-mockup/phase-options.html. Put titles first, branch and update below where space permits. Align status/phase and compact six chevrons, preserve facts, icons, links, action semantics and grouping. Normalize List action widths including rows lacking a disclosure. Add left status stripes without masking selection on rows, Floor tokens and Track headers. Keep Floor X/Y visible alongside controls, including at 145px. Preserve release and no-phase handling.
3. Share chevron styling across .hph and .tph using CSS clip-path with compact and labeled sizes, status colors, completed and future steps and reduced motion. Show plan progress in Track when available. Style existing tabs to meet the content surface with no underline and retain accessible focus and overflow. Keep low Chat and compact behavior and both themes.
4. Follow 2026-12-22-home-redesign, 2026-12-23-make-it-easier-for-the-floor-to-show-the and 2026-12-24-track-reading-room, plus the home-floor lesson in docs/learnings/home.md. Inspect seeded shots in List, Floor, 410px Peek and wide Track. Run the existing width and interactions walks, preserving 44px touch targets, wrapping glow and the 120px Chat minimum.
**Verify:** `node --test home/list.test.js home/app.test.js && node home/layout-check.mjs --require`

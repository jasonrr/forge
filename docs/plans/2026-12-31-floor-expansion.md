# Connect the expanded Floor panel to its card

**Design:** `docs/decisions/2026-12-31-floor-expansion.md`

Branch `feat/the-input-bar-doesn-t-render-correctly-i`. Verify with `node home/layout-check.mjs --require`. The shared reply bar fix and its test are already in fba743f3.

## Task 1
**Match the open card and point to its column**

**Exists because:** The yellow fallback and left-aligned narrow panel obscure which card opened it.
**Model:** sonnet
**Files:** home/app/views.js, home/page.js, home/layout-check.mjs, home/list.test.js. Keep Floor's keyed .fopen[data-row], Open and Token interfaces, drafts and keyboard behavior. Follow the December 23 Floor peek and December 27 Home row clarity decisions, Home lessons on focus, touch and browser geometry and the approved six-position mockup.

1. First extend the existing Floor browser walk to fail on a missing or misaligned pointer, wrong status tint or border and moving content. Exercise stacked cards, including switching between two with the same status, and check the first and last columns, wide and narrow Floor and sideways peek scroll. Use the existing fixture or temporary DOM probes like the selected-token sweep. Keep the existing whole(.fopen) and reply tests. Confirm failure before editing production.
2. In Floor wrap the keyed content in a full-width panel spanning grid columns 2/-1. Reuse the --stripe status map for that line via :has(.fon.g-…) (avoid g-* on .fline as it recolors sibling statuses), tint the panel like .ftok.fon and give it only the matching top border. Center .fopen at up to 820px, retaining sticky left placement and width beside the peek. Place a noninteractive CSS triangle at the bottom of .fcell:has(.fon), centered on the card with the 8px/18px slot insets accounted for. Keep the border touching its base even on tall lines. No inline styles, new state or JS measurements. Exclude .fon from both light and dark token hover backgrounds and verify with real mouse hover in both themes. Check the .fon tint and up chevron distinguish the exact card while the pointer tracks its column.
3. Check the seeded layout visually in Chrome and run node --test home/list.test.js. Keep unrelated controls and the reply fix intact.

**Verify:** `node home/layout-check.mjs --require --part interactions`

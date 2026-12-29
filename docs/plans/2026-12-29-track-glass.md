# Clear the system status bar and float Track controls over content

**Design:** `docs/decisions/2026-12-29-track-glass.md`
Branch: `$(git branch --show-current)`
Verify the feature with `node home/layout-check.mjs --require`.

## Task 1
**Respect the top safe area across Web Home and compact the Track status**

**Exists because:** The main grids start at zero on iPad and a top-aligned 44px summary consumes a second line.
**Model:** sonnet
**Files:** home/page.js, home/settings-page.js, home/app/views.js, home/layout-check.mjs, home/docs/design.md, home/docs/track-page.md.
**Interfaces:** Keep the existing viewport, keyboard height, Track status data, native details and fitLine observer. Follow the Dec 28 compact Track decision and Home inset and focus lessons.
1. In the interactions walk use Emulation.setSafeAreaInsetsOverride and reset it. Check tablet portrait and landscape and phone, Home rail, Track, Assistant and Settings stay below the inset without page overflow or double padding. Check zero inset too. Tighten the wrapping status test for one visual line, alignment, accessible 44px summary hit, full-width expansion and collapse. Watch it fail.
2. Apply env(safe-area-inset-top) once inside the shared viewport grids as for existing side insets, independent of width. Check fixed dialogs and preserve existing keyboard and bottom spacing. Center the closed status and borrow hit space like .tjump without blocking adjacent controls. Let expanded detail use the row width, preserve progress, long lines, focus and Needs you. Check narrow Peek and low height. Hit-test the summary and Needs you at their centers. Update relevant docs.
**Verify:** `node home/layout-check.mjs --part interactions --require`

## Task 2
**Float Track controls and center the existing metadata below the input**

**Exists because:** The transcript cannot scroll behind the control surfaces and metadata above the input collides with scrolling messages.
**Model:** sonnet
**Files:** home/page.js, home/chat-page.js, home/app/chat.js, home/app/main.js, home/layout-check.mjs, home/design.test.js, home/chat-page.test.js, home/docs/design.md, home/docs/track-page.md.
**Interfaces:** Preserve the Track and Assistant mount, chat ids, existing forms, tabs, scroll owners, keyboard, pending replies and reconnect behavior. Follow Dec 23 Home glass and Dec 28 compact Track and the narrow Peek and focus lessons.
1. Test first in the interactions walk. Replace obsolete assumptions about empty space below the field and nonoverlap with checks for actual glass, transcript behind both bars, centered muted 11px metadata below the shell, reconnect on one line, reachable end content and tabs. Watch the checks fail.
2. Reuse .hfilter/.hviews glass including contrast and reduced transparency fallbacks on Track shell and bottom tabs. Remove opaque backing, blur behind the label, keep gaps clear. Reorder existing .chatmeta. Allow scroll under controls while leaving enough end space for the last message, sheets, questions and actions. Account for variable composer height, tall question thresholds in chat.js and main.js, jump to latest and saved scroll. Preserve wide Overview and Assistant behavior. Check 360px phone, 410px Peek, short keyboard window, focus rings, attachments and low height. Hit-test final question actions and check scroll restoration after keyboard and composer resize. Update relevant docs and tests.
**Verify:** `node home/layout-check.mjs --part interactions --require`

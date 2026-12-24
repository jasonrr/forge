# Navigate Home and change preferences from the keyboard

**Design:** `docs/decisions/2026-12-24-home-shortcuts.md`
Branch `feat/add-keyboard-shortcuts-so-it-s-easier-to`
Check with `node --test home/*.test.js && node home/layout-check.mjs`.

## Task 1
**Add direct shortcuts and show the available keys in a guide**

**Exists because:** The rail hides hints when narrow and the track tabs need focus. The guide and key handling must agree.

**Model:** sonnet

Follow docs/decisions/2026-12-24-home-shortcuts.md for the exact layout and bindings, December 22 Home redesign stage 4 T5 and December 23 Floor decision. Follow docs/learnings/home.md on field ownership, repeat and real browser keys.

1. In home/app.test.js first fail on the new homeKey results, typing and repeat guards and context-specific guide contents. In home/layout-check.mjs extend the keyboard walk with actual keys for all new bindings. Check search and chat typing, menu/dialog ownership, Escape and restored focus, no work action, view URLs, changed controls, disabled rail, tab wrap and same tab after expansion. Exercise wide, slim and phone layouts. Check fallback focus after an opener disappears and preservation of document drafts across tabs. Interrupt help with a delayed confirm and separately an Update popup. Check just one dialog is exposed, focus follows it, the confirm remains usable and Escape dismisses the right dialog.
2. Extend home/app/logic.js homeKey and home/app/main.js onKey after existing guards. Reuse VIEWS rail links (add data attributes in home/app/views.js), onTabKey wrap with replace, Open full page and Group and Theme and enabled visible rail controls. Use the approved keys. Preserve modifier, composition, repeat, scrolling and field behavior. No new storage.
3. In home/app/views.js and home/app/main.js reuse UpdateBox dialog pattern, inert page, close and focus restoration for ? and a rail footer button with accessible name even in slim mode. Derive hints from available actions, including width, frame and loaded tabs. Avoid competing dialogs if a confirm or Update arrives or history changes. Use home/page.js tokens for layout, keep phone and low windows scrollable. Update home/docs/keys.md with availability.
4. Run node home/layout-check.mjs and verify the guide fits, including at 410 px peek width. Run node --test home/*.test.js.

**Verify:** `node --test home/app.test.js`

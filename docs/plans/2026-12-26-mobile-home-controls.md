# Move phone Home controls to a header menu

**Design:** `docs/decisions/2026-12-26-mobile-home-controls.md`

Branch `feat/come-up-with-a-better-way-to-handle-the`. Verify with `node --test home/list.test.js && node home/layout-check.mjs --require`.

## Task 1
**Put the existing phone controls in a header sheet**

**Exists because:** Reaching the controls currently means scrolling past every repo.
**Model:** sonnet

Files under home/ are app/views.js, app/main.js, page.js, list.test.js, layout-check.mjs, AGENTS.md, docs/lists.md and where needed app.test.js, settings-page.test.js, docs/design.md and docs/keys.md. Add the supersession line under the title in docs/decisions/2026-12-24-home-filter-toolbar.md and 2026-12-23-home-update-button.md.

1. First change list.test.js to assert an accessible dialog trigger in Lists' htop and all six controls in the named Picker, including optional links and scoped Refresh. Cover no work and Backlog and Done. Preserve rail, tablet links and warning assertions. Run and see failure.
2. Follow the Dec 24 filter toolbar's Picker and data-picker outside hasWork. Share Foot actions, keeping only machine links at the list foot for 640–899px. Follow A in the design, phone only below 640px. Use existing theme tokens, 44px targets and scrollable sheet. Handle long names and absent counts. Keep desktop and tablet unchanged.
3. Scope openPicker's search reset to the repo search so hidden refresh inputs cannot lose data or affect links. Reuse the native dismissal and dialogOn handling. Return focus to the trigger after Shortcuts and the Dec 23 Update dialog. Close the sheet when resizing out of phone width. Preserve theme switching, refresh scope, navigation and keyboard shortcuts.
4. Follow the Home learning about checking phone visibility. Adapt the existing Update browser walk to open the sheet on phones and select Update within it, test focus after dismissal and Shortcuts, check visible controls, theme and Refresh, resize and narrow width overflow. Keep the desktop and early click checks. Correct the Settings location in home/AGENTS.md and document the revised phone behavior in home/docs/lists.md.

**Verify:** `node --test home/list.test.js && node home/layout-check.mjs --require`

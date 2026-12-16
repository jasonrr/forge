# Retire native Home

## Problem

[#633](https://github.com/jasonrr/forge/issues/633) calls for one Home after a daily-use trial in the terminal browser inside Herdr. The operator confirmed that the trial passed and approved removal on 2026-12-16. The keyboard shortcuts, Needs-you count in the page title, links to separate Homes on other machines, and agent picker shipped in #659. The trial is acceptance of that behavior, not proof that the previously recorded remote/phone blank frames are fixed.

This follows `2026-12-15-forge-keys-web-home.md`, `2026-12-15-web-home-native-gaps.md`, `2026-12-13-home-engine-actions.md`, and the `show-pane-remote` learning in `docs/learnings.md`.

## Chosen approach

- Delete the native Home mod and its drawing-only tests. Move its loader, model, actions, design tokens, Web Home's icons and applicable notices to `home/`. Keep the shared behavior tests and engine contract fixtures, and retain the Web Home assertions of the row-action test. Update imports, CI and agent instructions; do not change the Home routes, engine contract, or the independent `forge-show` and `forge-open` mods. `forge-open` is the docked listener from #703; cross-machine Open agent no longer depends on native Home or an open Forge tab.
- Fresh Herdr installs link `forge-show` and `forge-open`, not native Home, and still set up the three existing Web Home shortcuts (Home, Start work, and Track). On an explicit installer rerun, unlink only an old `mods/forge` symlink verified to point at the former native mod path in that Forge checkout, even if the target no longer exists. Preserve foreign links, real directories, custom bindings and saved layouts. Keep the existing guidance for hiding an obsolete docked block. The updater reports any legacy install that needs migration without changing machine settings; the publish check validates both surviving mods.
- Prove fresh install and upgrade in scratch homes, including preservation of custom bindings and mods. Run the Web Home, contract, installer, updater and release checks. Smoke-test the same Home, Start work and Track shortcuts inside Herdr after refreshing the local service. Document how to restore the old mod from an older checkout if needed. Close #633 when the change lands.

## Cut and why

- No replacement view or toggle: the existing Web Home is the replacement. No new cross-machine aggregation or badge integration: per-machine links and the page-title count passed the trial. No attempt to fix Herdr's remote rendering in this removal.
- No automatic layout edits or updater unlink: an explicit installer rerun can retire the checkout's own symlink, and the operator decides what to do with any obsolete docked block or custom setup.

## Open questions

None for this removal. #636 remains separate; this change does not claim that Web Home aggregates other machines into one page.

## Deviations

- T1 commit 19d4cdb4 — deviation: validate the legacy parent before resolving it so Python and Bash agree on an untraversable path — not fixed: #694 (baseline Pi fixture inherits `PI_PACKAGE_DIR`; the full suite passes with that variable unset for the test process).
- T2 commit fc110a49 — deviation: kept Web Home contract/action coverage under home/; docs/surfaces.md is outside the file list — not fixed: #696.
- T3 commit a03abd11 — deviation: advisory probes allow the existing read-only uv inventory call and record no mutation — not fixed: none.
- review commit 5a8e21c7 — deviation: move a verified legacy entry into private same-filesystem isolation, delete only the matching isolated link, and preserve/report an unexpected replacement for recovery — not fixed: none.
- review commit 98605541 — deviation: reconcile with main and keep the `forge-open` docked listener, tests and installer/update/release wiring from #703 when retiring native Home — not fixed: none.

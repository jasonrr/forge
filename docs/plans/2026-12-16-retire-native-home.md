# Retire native Home

**Design:** `docs/decisions/2026-12-16-retire-native-home.md`
**Branch:** `chore/retire-native-home`
**Issue:** #633 (use `Closes #633` in the draft PR body).
**Verify:** `node --test home/*.test.js && python3 home/save-document.test.py && bash scripts/install-home.test.sh && bash scripts/install-herdr-mod.test.sh && bash scripts/web-home.test.sh && python3 scripts/install.test.py && bash scripts/publish.test.sh && bash hooks/glossary.test.sh && bash hooks/standards.test.sh && bash hooks/multiplexers.test.sh`

Follows the split in `docs/decisions/2026-12-15-web-home-native-gaps.md`, the key ownership rules in `2026-12-15-forge-keys-web-home.md`, and the engine action rules in `2026-12-13-home-engine-actions.md`. The daily-use trial passed; the remote blank-frame retest is #691, not part of this change. #636 already tracks aggregation.

## Task 1
**Retire the owned legacy link on an explicit installer run**

**Exists because:** A dangling native mod symlink breaks an existing Herdr install; treating the old mod like any other installed mod can overwrite a user's configuration or skip the migration.
**Model:** sonnet
**Files:** `scripts/install-herdr-mod.sh`, `scripts/install-herdr-mod.test.sh`, `scripts/install.py`, `scripts/install.test.py`.

1. Extend the shell scratch-home tests first. Fresh install links only `forge-show` and installs the existing Web Home keys. Upgrade unlinks a dangling relative or absolute `mods/forge` pointing into this checkout's old `herdr/mods/forge`, keeps its configured Web Home URL and custom keys, reports any visible obsolete block, and does not rewrite layout files. Separately prove a foreign symlink (including a direct link to the target of a substituted source symlink) and a real directory are left intact; rerunning is harmless. Exercise a `..` relative target under an aliased `mods` parent in both the shell test and Python probe, and show the owned link is retired even with no `node` on PATH. Use a scratch copy of the installer and minimal `forge-show/main.js` if needed to make the old target genuinely absent while the checkout still has native code.
2. Preserve existing `forge-show` linking and `--watch` behavior. For `mods/forge`, treat missing entry as no-op; call `readlink` only for a symlink and resolve relative targets from the symlink's actual parent. On both sides compare the canonical parent plus the literal leaf, never dereferencing the retired leaf itself. The expected identity is this checkout's `herdr/mods` parent plus `forge` even if the leaf does not exist. Unlink just the entry on match, before the existing Node gate; tell the operator when a foreign/custom entry is left alone. Keep the keys block and its existing ownership rules; never hide blocks or edit layouts. Follow the scratch HOME and key fixtures in `scripts/install-herdr-mod.test.sh`.
3. In `mods_check`, inspect `forge-show` by the existing check and require the installer step when an owned legacy link still exists even if `forge-show` is already right; a foreign link or directory must not make an otherwise installed system repeat a migration. Follow the parent-only normalization pattern in `scripts/forge_update.py:link_name` and use the `Machine` seam in the existing Python tests (`mods_check` tests and the shared `MODS` fixture). No changes to the updater in this task.

**Verify:** `bash scripts/install-herdr-mod.test.sh && python3 scripts/install.test.py`

## Task 2
**Move the Home core, then remove native drawing and its release check**

**Exists because:** Web Home imports the native directory for logic and reads SVGs at render time, so deleting native drawing without relocating those dependencies and their tests breaks Web Home.
**Model:** sonnet
**Files:** `herdr/mods/forge/`, `home/`, `.github/workflows/ci.yml`, `.gitignore`, `scripts/publish.sh`, `scripts/publish.test.sh`, `scripts/web-home.sh`, `AGENTS.md`, `README.md`, `skills/start/SKILL.md`, `show/AGENTS.md` (reference only). Historical decision records stay unchanged.

1. Use the existing contract and row-action tests as the regression checks: move `contract.test.js`, `design.test.js`, `engine-answer.test.js`, `load.test.js`, `model.test.js`, `save-doc.test.js` and the shared plus Web assertions of `row-action.test.js` into `home/`; remove native-only assertions from those files (including static reads of `main.js` and `ui.js`), not shared behavior assertions. Update relative fixture paths to `../engine/tests/contract` and other repository-root paths to `../…`. Keep the test of the Web Home row/action map exhaustive. Before wiring assets, add a render assertion using the existing test server/fake that reads the real SVG in a Home row. Add a shell publish-test assertion for the one surviving `herdr-app check` (`herdr/mods/forge-show`).
2. Move `actions.js`, `load.js`, `model.js`, `design.js`, the SVGs Web Home uses (literal icon calls in `home/page.js` and `rowCard` icon names in `model.js`), and their notices into `home/`. Update imports to same-directory modules, and update `home/page.js`'s SVG URL to `./icons/`. Keep the applicable notice text for retained assets/design code, not the now-deleted `ui.js`. Delete the native manifest/entrypoint/UI, fake Herdr harness, native-only icons/tests/agent files. No change to `forge-show`, Web routes, model semantics, engine fixtures or contract format.
3. Drop the old native glob from CI; `home/*.test.js` now includes the moved tests. Remove the obsolete native `herdr-app check`, keep the `forge-show` check. Update current docs/test commands and live path references (`AGENTS.md`, `home/AGENTS.md`, `README.md`, relevant skill and command comments); add operator-facing instructions to restart Web Home before using it after the upgrade (`launchctl kickstart -k gui/$(id -u)/com.forge.home` for the launchd install), then rerun the explicit installer for the legacy link. The first update can use the old in-memory reporter; the explicit installer or a fresh `forge update --check` from the updated checkout is the confirmation. Preserve the rollback instruction to reinstall from an older checkout and show its old block. Remove obsolete native generated-file ignore rules. The references in `engine/tests/test_contract.py` and `test_surfaces_doc.py` are explanatory, not runtime paths; leave the engine and its fixtures untouched. Follow `home/AGENTS.md` and the contract rules in the retained tests; do not weaken shared assertions to get a pass.

**Verify:** `node --test home/{contract,design,engine-answer,load,model,row-action,save-doc,server}.test.js && bash scripts/publish.test.sh && bash hooks/glossary.test.sh`

## Task 3
**Report legacy installs without mutating settings in Forge Update**

**Exists because:** Forge Update currently reports a linked native mod as installed and current even after its source disappears; it must point users to the explicit installer migration instead.
**Model:** sonnet
**Files:** `scripts/forge_update.py`, `scripts/install.test.py`.

1. Test the advisory on an owned dangling relative link, on a foreign symlink and on a real directory; no native entry means no advisory. Test that entries are left untouched and otherwise successful check and update modes still succeed for each case. In the source-change fixture replace `herdr/mods/forge/model.js` with `home/model.js` and keep `show/cli.mjs`, so both positive reporting checks survive. Keep the existing assertions for `forge-show`, Web Home and muster reporting. Follow the scratch filesystem and alias cases near the `checkout_mods` tests in `scripts/install.test.py`.
2. Drop native Home from `MOD_PATHS`; `HOME_PATHS` is now `("home/",)`. Keep `checkout_mods` reporting of `forge-show` unchanged. If `mods/forge` is present (including a dangling symlink), report the explicit `scripts/install-herdr-mod.sh` migration for the owned link, or that a foreign/custom entry is left alone. Use the file's parent-only `link_name` and `m.readlink` seam (canonical parent plus literal leaf, as described for the installer); do not change config, restart anything, or turn an otherwise successful update into an error because a retired mod entry exists. Do not reuse the name `forge` to mean `forge-show`.

**Verify:** `python3 scripts/install.test.py`

## Before review

Run the header verification command. On the operator's machine, smoke-test Home, Start work and Track in Herdr against the new Web Home, with an explicit safe refresh of the Web Home service or a separately served scratch copy. Do not submit start/track actions or change the operator's shortcuts, layouts, installed mod links or service without an explicit choice; the scratch-home tests prove the installer migration. If the live smoke cannot be run, say exactly what remains unverified. The PR closes #633, not #636 or #691.

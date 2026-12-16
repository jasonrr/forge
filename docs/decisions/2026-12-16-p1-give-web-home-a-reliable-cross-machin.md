# Web Home: "Open agent" works across machines with no Forge tab shown

Issue #700. Blocks #633 and PR #693 (retire native Home).

## Problem

Web Home's "Open agent" must show the agent in the Herdr window the person looks at, and that window is often on another machine than web Home's server. `herdr-app do agent.focus` reaches only the Herdr window of the machine it runs on. So #689 added a mark: `focus` in `home/herdr-app.js` writes the label `forge.open=<milliseconds>` on the agent's terminal, and native Home (`followOpen` in `herdr/mods/forge/main.js`, `openMarks` in `model.js`) looks each second in every Herdr window and runs `agent.focus` there.

That listener lives in native Home's view. A mod copy starts the first time it shows, so after each Herdr restart the person must show the Forge tab one time. And PR #693 deletes native Home, which deletes the listener. `forge-show` is `place: none` and has the same lifecycle, so it is no home for it.

Checked on 2026-12-16 (herdr-app 0.1.21, hc 0.1.23): `herdr-app commands`, `hc --help`, `hc schema` and `~/.config/herdr-app/herdr.d.ts` have no command or request that shows an agent in every attached window. The human sent the request to Herdr's maker after #689; no answer yet.

Followed: `docs/decisions/2026-12-16-web-home-agent-link.md`, `home/AGENTS.md`, `herdr/mods/forge/AGENTS.md`, `~/.config/herdr-app/AGENTS.md` (the installed Herdr guide: "A copy starts the first time it shows, then stays alive while its block is in the layout"; "The first time Herdr sees a folder, it docks one copy per mod.json into the shown layout").

## Chosen approach

The human chose this on 2026-12-16: a small listener mod that Herdr starts with the window, until Herdr has a built-in way.

1. **A new mod `herdr/mods/forge-open/`** with `mod.json` `{ "place": "bottom", "size": 1 }` and a `main.js` whose view draws an empty 1 px strip. Its `init` starts `cx.timer.every(1000)` and does what `followOpen` does today: `openMarks(seen, terminals())`, then for the newest new mark `run("agent.focus", { terminal })` and `exec("open", ["-b", "dev.herdr.app"])`, all inside try/catch, and nothing under `checking()`. Herdr docks the mod into the shown layout the first time it sees the folder, and a block in the layout that is shown starts with the window. So no tab and no manual step.
2. **`openMarks` gets a copy in the new mod** (`herdr/mods/forge-open/marks.js`, with `open-mark.test.js` copied beside it and added to the test list in the root `AGENTS.md`). A choice made without asking: a copy, not an import across mod folders, because each mod is its own symlink under `~/.config/herdr-app/mods/` and PR #693 moves or deletes `herdr/mods/forge/model.js`. #693 then deletes the old copy with native Home.
3. **Native Home's listener stays in this change.** The issue says not to remove it before the replacement works. Two listeners in one window run `agent.focus` on the same terminal twice, which changes nothing. PR #693 removes native Home's one after the human's look in 6.
4. **Web Home is unchanged.** `focus` in `home/herdr-app.js` still writes the label and still runs the local `agent.focus`, so a person at the server's machine is served as today. The label's rules stay (nothing clears it; a terminal's first sight only remembers).
5. **Install.** `scripts/install-herdr-mod.sh` links `forge-open` with `forge` and `forge-show` (its loop), and its test takes the third mod. Whatever runs `herdr-app check` on the mods before a release checks this one too. `home/AGENTS.md` and `herdr/mods/forge/AGENTS.md` name the new listener.
6. **Proof first, then the human's look.** First task of the build, on the build machine, before any other code: link a scratch copy of the mod, see with `herdr-app status` and `herdr-app shot` that it is docked and its timer runs with no Forge tab shown (write a label with `hc label <t> forge.open=<ms>` and see `"agent"` change in `herdr-app status`). If Herdr does not dock it, or does not start it, or the strip looks wrong in the shot, stop and report; do not build a different mount. The agent never restarts the person's Herdr. After the merge the human does the look the issue asks for: on the viewing Mac, pull, run `scripts/install-herdr-mod.sh`, quit and open Herdr, show no Forge tab, tap "Open agent" in web Home on the other machine. The active Herdr window selects the agent; a second Herdr window on another space is not moved to a wrong agent; a tap at the server's machine works as before.
7. **When Herdr ships its own command,** the label, the mod and `marks.js` go. That is a later change.

Cut test for the mod: without it, retiring native Home breaks "Open agent" for a person on another machine, and today the action fails after each Herdr restart until the Forge tab is shown.

Accepted: a 1 px strip at the bottom of the layout on each machine that has the mod. Any program on the machine can set the label and so move the window, as before.

## Cut and why

- **Waiting for Herdr with no code.** #693 stays blocked for an unknown time.
- **A helper tab per window, or a kept overlay window** (`openOverlay` with `keep`). A tab must be made by hand; a kept window is a visible box and closes for good with one Esc or click.
- **The show watcher (`show.mjs watch`).** It is opt-in and not on every viewing machine.
- **Edits to the person's layout file by the installer.** Herdr's own first-sight docking does it; a shipped layout that is edited is moved aside at the next start.
- **A second request to Herdr.** Already sent.

## Open questions

None. The unknown (does Herdr start a docked 1 px block with the window, in a shipped and in a personal layout) is the proof in 6.

## Deviations

- T1 commit 44c74381, 29806060 — deviation: .gitignore lists the files herdr-app check writes in herdr/mods/forge-open/ (review p3) — not fixed: none
- T2 commit 456f1b9e — deviation: the Proof section follows Deviations (Deviations was made by T1, before it); no reviewer subagent, as the proof is measured live and the build agent checked its verify, the removed link and the shot — not fixed: none
- T3 commit 9c937bcd — deviation: none — not fixed: none
- T4 commit bc899f24 — deviation: none — not fixed: none
- review commit a2511c64 — deviation: README.md names the forge-open mod that the installer links (review p3; the plan's Task 4 named only the AGENTS.md files) — not fixed: https://github.com/jasonrr/forge/issues/704

## Proof

Run on 2026-12-16 in Herdr herdr-app 0.1.21, layout `main-plus` (personal: `installed.json` lists no `layout:main-plus`), with a scratch copy that read the label `forge.openproof`.

- Docked: yes (`~/.config/herdr-app/layouts/main-plus.json` line 203 names `"mod": "forge-open"`; the shot shows no visible bar, border or moved pane at the bottom edge: the status bar sits where it did before, so the 1 px strip is not seen)
- Timer acted: yes (agent before `t3xx`, terminal labelled `t3vg` with `forge.openproof`, agent after 3 s `t3vg`; put back to `t3xx` and the label removed)
- Recorded in: `layouts/main-plus.json` (a personal layout file: the block is in its list of mods) and `seen.json` (the list of mod names Herdr has already docked, which is why it docks a folder only the first time)
- After the link was removed: layout `main-plus`, errors `[]`, bottom edge unchanged in the shot (the block is still named in `main-plus.json`; the mod has no folder, so it does nothing)
- Linked again: the mod acted again with no restart (agent `t3xx` to `t3vg` 3 s after a new label value, then put back, label removed)
- Not checked: a Herdr restart (the agent never restarts the person's Herdr), so it is not proved that the block is still there after a start, above all when it is recorded in a shipped layout's file. The human's look after the merge covers it.

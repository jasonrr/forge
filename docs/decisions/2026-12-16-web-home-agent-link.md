# Web Home: "Open agent" reaches the Herdr window the person looks at

> Superseded in part (2026-12-23): outside Herdr, "Open agent" opens the track's Chat tab (docs/decisions/2026-12-23-open-agent-in-the-message-bar.md).

## Problem

A row of web Home whose track has an agent has a button to that agent ("Open tab" or "Answer"; for a relay agent a link to its Chat tab). The human reported on 2026-12-16 that the button does nothing.

**Root cause (reproduced 2026-12-16).** Web Home runs on the machine `MBP-Dev`. `POST /focus` runs `herdr-app do agent.focus --terminal <t>` there (`focus` in `home/herdr-app.js`), and that works: a tap sent with `curl` to the live server answered 303 and `herdr-app status` on `MBP-Dev` went from `"agent": "t3w6"` to `"agent": "t3w7"`. But the human looks at the Herdr app on another Mac, which shows `MBP-Dev`'s terminals over ssh. `herdr-app do` talks only to the Herdr window of the machine it runs on, so the window the human looks at never hears of the tap. The same happens from any browser (a terminal-browser on `MBP-Dev`, Chrome on the Mac): the browser's place does not matter, the place of web Home's server does. `docs/decisions/2026-12-06-web-home.md` said it: "a browser on another device cannot show a Herdr window."

Checked and ruled out: Herdr has no address a browser can open (`Info.plist` has no `CFBundleURLTypes`), and `herdr-app commands` and `hc --help` have no command that shows an agent in every window attached to a machine.

Followed: `docs/decisions/2026-12-06-web-home.md`, `docs/decisions/2026-12-15-web-home-native-gaps.md`, `home/AGENTS.md`, `herdr/mods/forge/AGENTS.md`, `~/.config/herdr-app/herdr.d.ts` (the mod API).

## Chosen approach

The human chose this on 2026-12-16: forge's own mod carries the tap to each Herdr window, and Herdr's maker is asked for a built-in way.

1. **Web Home leaves a mark.** After the `agent.focus` it runs today (kept: it serves a person who sits at the server's machine), `focus` in `home/herdr-app.js` also runs `hc label <address> forge.open=<milliseconds now>` (`key=value`, checked against `hc label --help`). The label lives on the terminal in herdr-core, which every attached Herdr app reads. A failure of either command alone is not an error when the other worked; when both fail the tap says so as today.
2. **The forge mod in each Herdr window acts on the mark.** A Home view of the mod (`herdr/mods/forge/main.js`, the tab "Forge") looks at the mod API's `terminals()` once a second with `cx.timer.every` and keeps, in memory, the last `forge.open` value it saw for each terminal. The first time it sees a terminal it only remembers the value and does nothing, so an old mark never moves a window that just opened. When a value changes, it runs `run("agent.focus", { terminal: <address as terminals() gives it> })` and then `exec("open", ["-b", "dev.herdr.app"])` on its own machine, so the Herdr window comes in front of a browser (the bundle id is in `~/Applications/Herdr.app/Contents/Info.plist`; a failure of `open` is ignored). The rule "which marks are new" is one pure function in `model.js` with a test; `main.js` only calls Herdr.
   - Checked in Herdr on `MBP-Dev` on 2026-12-16 with a scratch mod: `terminals()` gave a changed label within about a second; a timer of a view ran while its tab was not the shown one and while the screen was locked, but `render` did not run then, so the look is a timer and not a render; a tab that was never shown had not run `init`. So the mark works once the Home tab has been shown one time since Herdr started. Not checked (the agent cannot see that Mac): a terminal of another machine, whose address has a `<machine>/` prefix in `terminals()`.
   - Only the Home view looks. A track pane, Start and Backlog do not, so one tap is one `agent.focus` per Herdr window with Home open.
   - Nothing clears the label and it has no time limit: two Herdr windows (the one on `MBP-Dev` and the one on the Mac) both read it, and the one that cleared it first would hide it from the other. It is one label per terminal, written again by each tap.
   - The name is `forge.open`, after the button's word; "show" is the show tool's word in `GLOSSARY.md`.
   - Accepted: any program on the machine can set the label with `hc label` and so move the person's Herdr window to a terminal. An agent there can already run `herdr-app do agent.focus`.
   - Cut test: without the mark and the look, the button does nothing for a person whose Herdr window is on another machine, which is the reported bug.
3. **One label on the button: "Open agent".** The human asked for it. Every button or link that goes to an agent says "Open agent", whether the agent works or asks, in Herdr (the button) or a relay agent (the link to its Chat tab). `nextStep` in `model.js`: both `focus` steps get the label. In web Home a `tab` step is drawn only when `agentOf` found an agent, so there it says "Open agent" too. Native Home (a choice made without asking, for one word in both Homes): its buttons in `main.js` say "Open agent" when they run `agent.focus` and keep "Open tab" when they go to a pane or a space with no agent. The "Answer" button of a row with an open request (`ask: "answer"`) keeps its word. `row-action.test.js`, `model.test.js` and `home/focus.test.js` take the new word.
4. **The human's look, after the merge.** No test can open Herdr, and the agent cannot see the human's Mac. A look before the merge would need the branch in two checkouts on two machines (web Home's server on `MBP-Dev` and the mod on the Mac), so it comes after: on `MBP-Dev`, `git -C ~/Code/forge pull --ff-only origin main && launchctl kickstart -k gui/$(id -u)/com.forge.home`; on the Mac, `git pull --ff-only origin main` in the checkout that `readlink ~/.config/herdr-app/mods/forge` names, then close and open the "Forge" tab. Then a tap on "Open agent" in web Home brings the Herdr window on the Mac to the front on the agent. If it does not, that is a new bug report.
5. **Ask Herdr.** The agent writes the text of a request to Herdr's maker (a command that shows an agent in every attached window, or an address a browser can open). The human sends it from their own Herdr with `herdr-app feedback`. When Herdr has it, the label and the watcher go.

## Cut and why

- **A link to copy or bookmark (`GET /focus`).** The human has no use for it, and it would be an action without the lock's `Origin` check.
- **An address handler of our own on the Mac, or ssh from the server back to the Mac.** A new process or a new credential for what a label and the loaded mod already do.
- **Clearing the label, or a time limit on it.** See 2.

## Open questions

None.

## Deviations
- T1 commit c1b73c60 — deviation: none — not fixed: none
- T2 commit 9701d91c — deviation: home/AGENTS.md: the plan put the new sentence inside the sentence that ends 'or nothing, and row-action.test.js walks every kind of row through it'; moved after it (review p3, fixed) — not fixed: none
- T3 commit ca6280f3 — deviation: OPEN_LOOK and followOpen moved so they no longer split the comments of STEP_TAPS and loadTrackLabels (review p3 x2, fixed; the plan named the spot) — not fixed: none
- review commit 91b8241a — deviation: `followOpen` body in try/catch, with a test, so a throw from Herdr in the timer loses one look only (review p2) — not fixed: none

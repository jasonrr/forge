# Update and restart Forge from Home

> Superseded in part (2026-12-26): phone Home controls moved to the header sheet.

> Superseded in part (2026-12-24): On a phone Update moved to the list footer. See [Filter the current view in Home](2026-12-24-home-filter-toolbar.md).

Date: 2026-12-23. Status: approved (Jason picked "One smart button", "Leave them running" and "No, only when I open it").

## Problem

To run the latest code, a person must open a terminal for `forge update` and then `forge restart`. Home's "different code" warning only names the command. A person who steers from a phone cannot do it.

## Chosen approach

One control, **Update**, in the foot of Home's side bar (on a phone: an icon in the top line). The "different code" warning gets the same control. It opens a box for the machine that serves this Home:

    Update Forge on this machine
    New code is ready: 2c6b177 → 6fbf37b
    Will update  Forge, Home, muster, pi, omp
    By hand      Codex: preserve its local Git refs first
    Up to date   Claude Code
    Agents keep running.
                     [ Cancel ] [ Update and restart ]

- **Check.** The box runs `forge update --check` (about 3 s) and sorts its `<state>: <part> (<detail>)` lines into the three groups. An unknown state goes under By hand with its words unchanged, never dropped. Exit 1 is normal (one manual part gives it), so the lines decide, not the exit code. No readable line is a failed check, with its message.
- **The button** says **Update and restart** when the check has an `available:` line, else **Restart**. When the Forge checkout is refused, the button is **Restart**, the box says why on top, and names the files when the checkout is not clean (`forge_update.py` says only "working tree is not clean" today).
- **The tap** runs, in order: `forge update` (only for Update and restart), `forge restart relay` (in the person's login shell, so new agents keep its environment), a start check, then Home's restart. The POST answers at once, and the box asks `GET /api/update` each second for the step: a phone browser gives up on a request of minutes. The box says "can take 1 to 5 minutes" and can be closed while the work goes on. A part that fails does not stop the others, as in the command.
- **Home restarts last**, after its answer is sent: launchd ends Home's child processes with it, and plain `forge restart` does Home first. Home runs `forge restart home` for this.
- **The start check** loads the new `home/server.js` in a child process, without listening (`scripts/install-home.sh` already loads it so). If it fails, Home is not restarted and the box says so. Threat: a broken `main` stops Home, and the person has no terminal to repair it.
- **After the restart** the app sees another server start (an id made at each start), reloads the page and shows the result once: "Forge is updated to 6fbf37b", with the By hand parts. The result crosses the reload as a kept toast (`sessionStorage`). Typed answers, chat texts and edits are kept across a reload already; a Start work text and pictures that wait in a chat are not, so with one of them the box asks the person to load the page again. If Home does not answer in 60 s, the page says so and names the log, `~/Library/Logs/forge-home.log`.
- **Which command.** Home runs `scripts/forge` of its own checkout by full path, never bare `forge` (Foundry has one). No form value reaches a command line.
- **Restart needs launchd** (`XPC_SERVICE_NAME` is `com.forge.home`). A Home started by hand shows the box with its button disabled and the reason beside it.
- **Other taps.** An update is refused while an `act` action runs, and holds `act` until it ends. Before the first restart it refuses new POSTs and waits for those on their way: a restart would cut their commands off.
- **Safety.** No release code: it only fast-forwards to the official `main` and `production`, which are merged already, and the same person can already start an agent with any text. The lock (Host, Origin, tailnet login) holds as for each POST. `/release` does not get the route.
- **`.gitignore`** gets `engine/muster/claude_inbox/tsconfig.json`. Claude Code writes that file, and today it blocks each update on Jason's Mac. `herdr/mods/forge-open/jsconfig.json` is there for the same reason.

Followed: `2026-12-16-forge-update.md`, `2026-12-18-forge-restart.md` (it left a Home button to a separate design: this one), `2026-12-17-install-old-code.md` (no restart without a tap), and "unusable action: shown with its reason".

## Cut and why

- A dot when new code is ready, and an automatic update: the person chose a check on open.
- Restarting relay agents: they keep running; `forge restart --agents` stays.
- Updating other machines: each linked Home has its own button.
- A log or history of updates: the result line and Home's log are enough.

## Open questions

None.

## Deviations

- T1 commit 9a9c5800 — deviation: none; the 3-line change was reviewed by the build itself, with no separate reviewer — not fixed: none
- T2 commit 9c69fd15 — deviation: after its review, a part that fails with words only on stderr is named, and a reason keeps parentheses that do not hold all of it — not fixed: none
- T3 commit c62fcc0d — deviation: a shut gate also refuses a check, and the answer to a start names the server that does the work — not fixed: none
- T4 commit 44355f5f — deviation: Update has a line of its own in the rail's foot, because its word did not fit beside the theme switch; the layout check waits for a redraw after each resize — not fixed: none
- review commits 65b1df54 and 9e3b91ac — deviation: `muster serve` restarts through the login shell; the start check uses the name Home was started by, not one installed node version; `forge update --check` compares the commits of show; a failed part is no green result; parts that wait for a refused checkout are named; focus after a double click and after Back — not fixed: none

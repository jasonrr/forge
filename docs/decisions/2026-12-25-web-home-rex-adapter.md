# Web Home adapters: Rex, the other terminal multiplexers, and other machines

> Superseded in part (2027-01-01): a linked machine that is not read no longer makes the counts and empty states say "Can't tell"; see 2027-01-01-scope-unread-machine-status.md.

Finishes `docs/decisions/2026-12-18-multiplexer-adapters-2.md`: its step 6 (Web Home, #338), the Web Home part of step 7 (Rex) and step 8 (machines, #636). Three pull requests, in this order, each with its own plan.

## Problem

Web Home (`home/`) knows two programs: the Herdr desktop app and the relay. `nodeAdapter` in `home/adapter.js` takes exactly one `mux` and one `also`. An agent in Rex, tmux, Orca or the Herdr TUI has no row of its own, no Open agent button, and Start work cannot open there. Focus always goes to the Herdr app, and only the first multiplexer's event stream is read. A person with work on two machines needs two pages.

## Chosen approach

**PR 1: any number of adapters, and Rex.**

- `nodeAdapter` takes a list of multiplexer files. Each file has a `name` and the same five functions (`look`, `kinds`, `open`, `focus`, `events`), as `home/herdr-app.js` has now.
- Every agent row carries `mux`, the name of its adapter. The server takes it from its own row, as it takes the address (the form of `POST /focus` carries neither), and gives the action to that adapter only. An unknown name is refused. Two adapters with the same address never mix (a test holds this).
- Open agent is off only when the row's own program does not answer, with that program's reason. Today it follows the Herdr app alone, so a Rex row would be off whenever no Herdr window is open.
- In a browser outside Herdr, Open agent of a Herdr row leads to the chat, as today. For a Rex row it leads to the chat when the track has one, else it brings the block to the front on the Mac.
- `list` shows a block when its own program is one agent, also when that agent has child programs (a language server, an MCP server). `owned` in the helper refuses those children, which is right before a close and too strict for a list: 3 of 4 running Claudes failed it in the plan review.
- Each adapter keeps its own last good list: a list that could not be read is not "no agents". All event streams are followed, not the first one.
- The three places of Start stay: Terminal, In Forge, Sandboxed. Terminal is one terminal multiplexer for each server: the one muster's `multiplexer` setting names when Home has a file for it (`herdr-core` means the Herdr app), else the Herdr app. No new setting. The Terminal text names that program, and its `off` reason too.
- `home/rex.js` holds no Rex rule of its own. It calls the forge helper `multiplexers/rex.py`, which gets three commands: `list` (the agent blocks as JSON: address, kind, folder, status from the Program Status Protocol), `launch` (a start with no dispatcher block: `rex new --shell=none --env PATH --env REX_SERVER=…`, the task as the start argument after `--`, a Codex through `multiplexers/codex-start.sh`) and `focus` (identity check, then `rex focus`). `events` is `rex events --json`, used only as "something changed".
- Rules kept from `docs/decisions/2026-12-25-build-the-rex-multiplexer-adapter.md`: every call has `--autostart=false`, so Home never starts a Rex server; server, host and block identity are checked before each action; a block of another host is not listed; nothing is typed.
- A row's track comes from `muster track --resolve --multiplexer rex` when muster is installed, else from the block's folder.

**PR 2: tmux, Orca and the Herdr TUI.** One file each, same shape. tmux calls `multiplexers/tmux.py` (same three new commands). Orca and the Herdr TUI call their own CLI, each flag checked against `--help` first. Start offers a kind in a place only when its plain row passes in `engine/tests/contract/launch/gate.json` for that multiplexer; any other kind is shown, off, with the reason "not proven there". A test runs all adapters at once with equal addresses.

**PR 3: other machines.** Each machine runs its own Home. A server reads `GET /api/home` of each `--link <name>=<address>` it already has and adds those rows, marked with the machine's name. A row of another machine draws no form: its title and buttons are links to that row on its own Home, so every action runs on the owner and no lock control changes. A link that cannot be read shows one line with the reason and keeps its last rows, marked old. Tailscale Serve sets `Tailscale-User-Login` only for a device a user owns, not a tagged one (documented: https://tailscale.com/kb/1312/serve; to check here), so the reading server passes the other Home's allow list as the person. A test holds two Homes with equal terminal ids apart.

```
forge   Rex adapter in Home        Working   [Open agent]
forge   Fix the importer   · studio          (link: opens on studio's Home)
```

Followed: learnings `home.md` (check every place alike; a list that failed is not empty; a stream reads current values) and `multiplexers.md` (save the intent before a launch, never replay an uncertain one; compare identity before a close).

## Cut and why

- A place in Start for each multiplexer: one server uses one terminal program, and muster's setting already names it.
- Close and read-screen in the adapter: Home has neither for the Herdr app. Chat and reply already go through the engine on every multiplexer.
- Actions sent from one Home to another, and `hc exec --on`: a link is enough, and it keeps the Origin check whole. `hc exec` works for Herdr only.
- Step 3's live checks (#104, #105) stay issues: they wait for a Herdr release, and need no design.
- #980 (leftovers after a Rex restart) stays its own issue.

## Open questions

1. Does `rex focus <block>` bring the Rex window to the front when the caller is outside Rex, and on which client? Not checked: on 2026-12-25 the person said yes to one check, and no Rex server ran. Open agent for Rex ships live. If the window does not come forward, that is a fault to fix, with its own issue. Still open: the person's Rex was not running on 2026-12-25, so `rex focus` from outside Rex is not checked. To check it, with an agent in Rex, the person runs `python3 multiplexers/rex.py list` and then `python3 multiplexers/rex.py focus '<address>' <kind>`.
2. Does `rex events` report a change of program status, or only sessions? If only sessions, rows change at the 5 s sync. Answered on 2026-12-25 on a private server: `rex events --json`, as Home runs it, reports no change of program status. A block that reported `working` and then `blocked` (OSC 7501) gave only `session_created`, and `client_connected` and `client_disconnected` for each `block inspect` of the check. So Rex rows change at the 5 s sync: the 5 s timer reads Rex (`polled`). `rex events --all --json` does send them, as `session_event` > `block_event` `program_status_changed`, with every client that joins or leaves; Home does not use `--all`.
3. Which Orca and Herdr TUI commands focus a terminal from outside? PR 2 reads their help first. Answered on 2026-12-25 from `--help` and `man tmux` (tmux 3.8a, Orca 1.4.316, herdr 0.9.5), not run on the person's terminals: Orca: `orca terminal switch --terminal <handle>` (`terminal focus` is its alias) asks an Orca window to show the terminal. Herdr TUI: `herdr agent focus <pane id or agent name>`. tmux: `switch-client -c <client> -t <pane id>` changes session, window and pane.

   Not proven live: Orca's start and switch; that a terminal's `handle` is still its `$ORCA_TERMINAL_HANDLE` after an Orca restart; the agent rows of `orca worktree ps`, which held none on 2026-12-25; for the Herdr TUI, a real Claude or Codex as herdr detects it. Seen with herdr 0.9.5 in a named session with a fake pi: `agent list`, `agent get`, `pane list`, `workspace create` and `herdr-start` gave the fields `herdr.js` reads; statuses idle, working and blocked were seen (the last two only as reported by `herdr pane report-agent`); after a server restart the same pane id had another `terminal_id`; with no terminal attached, `agent focus` still answers ok and nothing is seen.

Known limits of Orca: a task that ends in newlines loses those, and a submodule gets the sentence that Orca does not know the repository.

4. Does Tailscale Serve set `Tailscale-User-Login` only for a device a user owns? Yes. Answered on 2026-12-25. Documented: https://tailscale.com/kb/1312/serve. Read in the source of the installed version (1.106.7, `addTailscaleIdentityHeaders` in `ipn/ipnlocal/serve.go`): Serve deletes the header from what a client sends, and sets it only when the sender's node is not tagged. Run here against the person's other Home: a GET from this machine, which a user owns, gave 200; the same GET with a forged login gave 200 too, so the forged value did not reach Home; the tailnet port with no Serve before it gave 403. Not run: a GET from a tagged machine, because the only one was offline.

## Deviations

- T1 commit 349c7074, 9c5240ed — deviation: `look()` keeps no `spaces` (nothing reads it); `follow` has no 5 s retry timer now, an ended stream starts again at the next `sync`; `stream()` holds the lines that come before the first listener (a slow file lost the first line of another) — not fixed: none
- T2 commit 381be93a, 43b68762, b645eeed — deviation: a `program_status` record with no owner is skipped, and `ps` lines with non-UTF-8 text or U+2028 are read (each made `list` fail for as long as it was there); `tmux.command` has an optional `errors`; `list` checks the server identity again after the walk — not fixed: none
- T3 commit 8d224a90, d6a7a695 — deviation: `events` drops the `client_connected` and `client_disconnected` lines of `rex events`, because the helper's own calls cause them and each look made the next one; a `launch` exit other than 0, 1 or 2 is also an uncertain start — not fixed: none
- T4 commit 44a8c4cb and the settings text after it — deviation: the setting is read in `serve()`, so an app test runs no `muster`; an off Rex button keeps `raise`, so a browser outside Herdr shows Rex's own reason; the Settings text of the multiplexer says that Rex is also the Terminal program — not fixed: none
- T5 commit 5d967501, 97c788ed and the timer fix after it — deviation: code was added, because the 5 s timer read no agents, so a Rex status would have waited 60 s or more: a file with `polled` (Rex) is read on that timer (`A.poll()`), and a read that lands after a later one changes nothing — not fixed: none
- review commit 6f20d92a — deviation: a Rex start that is not confirmed holds its button for a minute and is not told as "did not start"; a failed read of muster's settings changes no terminal (the plan said the Herdr app); a read waits 2 s at most for a Rex that hangs; the off sentence is "Rex does not answer on this machine.", because a failed list is not "no server"; an agent at mode ask starts with `env -u FORGE_NEVER_ASK` — not fixed: none

## Deviations of PR 2

- T1 commit 3b8a5416 — deviation: none — not fixed: none
- T2 commit 2cbdaf81 — deviation: the track page shows `unknown` as `open` too; new server tests are in `home/start.test.js` — not fixed: none (three p3 of its review go to T7: a draft's Sandboxed start, `home/docs/lists.md`, `home/docs/start.md`)
- T3 commit f7381579, 0deb4a6b, and the length refusal after it — deviation: tmux changed a multi-line task (indents, `# …` lines, backslash-newline) that went through `if-shell` as `shlex.join` text, also in the older `launch-selected` and `launch-worker`, so `tmux_words` quotes every word; the length limit is 16,200 bytes of that text, for the older starts too; a server with no session is an empty list and takes a start — not fixed: none
- T4 commit 1babe8af — deviation: none — not fixed: none (`docs/muster/reference.md` goes to T7)
- T5 commit 06096917 and the `KINDS` list after it — deviation: none — not fixed: none (known limits: a task that ends in newlines loses those in Orca, because `$(cat …)` drops them; a submodule gets the sentence that Orca does not know the repository)
- T6 commit 221f096d and the link fix after it — deviation: `open` compares the resolved folder, or each start through a link made one more workspace — not fixed: none
- T7 commit 60795695, 5d7fe6f6 and the wording after them — deviation: the Settings text also says that In Forge keeps the Herdr app; with a draft, a kind that is not proven in a terminal counts as installed for Sandboxed — not fixed: none
- review commit 45e012e0, dc0abe01 — deviation: an agent keeps its last known track while muster cannot prove its owner (a new exit 3 of `track --resolve`; the hook treats it as 2), also in Rex; an agent that Home started in Orca and Orca never listed is a row with status `unknown` while its terminal is open; a command before the start that runs out of time is a plain failure, not a lost start; the task file of a failed Orca start is removed after 10 minutes — not fixed: none

## Deviations of PR 3

- PR 3: T1 commit 2afeec17, 7a2b249f — deviation: a Done row is known by its repository and pull request, not by its address: two changes of one release share the address of the deploy — not fixed: none
- PR 3: T2 commit 8ac30925 — deviation: none — not fixed: none
- PR 3: T3 commit c678a30e, a420e12c — deviation: a machine that is not read in full makes the counts and empty states say "Can't tell"; a row with no track page there (a release, a cleanup) leads to the list it is in on that Home, because no address opens such a row; the machine's name stands after the title and never shrinks away; `countOf` drops a filter for a repository that Home does not know — not fixed: none
- PR 3: T4 commit 32674560 — deviation: none. Live run on 2026-12-25, read only, against the person's other Home: its 2 open tracks and 1 of its 101 Done rows came (this Home has the other 100), and a row's address answered with the same track there — not fixed: none
- PR 3: review commit 886b8705 — deviation: rows of a Home that answers while it reads GitHub are "old" until the next read; a Done row whose answer did not arrive is never left out; the filters, the search and Group are there when only another machine has work — not fixed: none

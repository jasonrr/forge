# Web Home

Web Home is a local web server (`home/server.js`, Node, no packages and no build step). It shows each repository's forge work (worktrees, designs, plans, pull requests, issues) together with the engine's runs and requests, and sends a person's actions to `muster` and to the terminal multiplexer.

```mermaid
flowchart LR
  browser[Browser]
  server[server.js]
  loader[Loader<br/>load.js]
  actions[Actions<br/>actions.js]
  muster[muster]
  gh[gh and git]
  mux[Multiplexer]
  browser <--> server
  server --> loader
  server --> actions
  loader --> muster
  loader --> gh
  actions --> muster
  actions --> mux
```

| In the diagram | What it is |
|---|---|
| Browser | The pages are a Preact app (`home/app/`) that needs JavaScript. It reads JSON from `/api/home`, `/api/backlog`, `/api/start` and `/api/track`, and follows `/events` for changes. |
| `server.js` | Serves the pages and the API, checks the lock (see "Who may use it"), and finds each request's row again in its own data before it acts. |
| Loader | Reads `muster status --json`, runs `gh` for pull requests and issues (cached for 60 seconds), and runs `git` for worktrees. `adapter.js` runs the commands. |
| Actions | Build one `muster` command line for each action (table below), start an agent, or remove a worktree with `git`. |
| `muster` | The engine. Home reads its status every 5 seconds while a page is open. |
| Multiplexer | The Herdr desktop app (`herdr-app.js`), the relay (`relay.js`), Rex (`rex.js`), tmux (`tmux.js`), Orca (`orca.js`) and the Herdr TUI (`herdr.js`); the agents of all are listed. `--multiplexer` (`herdr-app` or `relay`) picks where Start work opens an agent by default. The Terminal place is the one muster's `multiplexer` setting names ([Start](docs/start.md)), else the Herdr app. |

Without `muster` set up on the machine (no `muster` command, or no `config.toml` in `$MUSTER_HOME`, default `~/.muster`), Home shows no runs and no requests. Worktrees, designs, plans, pull requests and issues still come from `git` and `gh`, and Start work shows Sandboxed as off, with the reason.

## What a person sees

| Place | What it shows |
|---|---|
| Home | Every track that is not finished, grouped by repository or by status: Needs you (Answer, Review, Merge, Release, Other), Stuck, Wrapping up, Working and Idle. Each row shows its phase, its plan, the last two hours of activity, its issue, where it runs, its pull request, and one button. |
| Done this week | The person's pull requests, and runs, that were merged in the last 7 days. |
| Assistant | A general conversation about connected projects, with test results and a link to Settings. |
| Backlog | The open issues of one repository or of all, with search and filters. |
| Repos | A filter for all three lists, in the rail or, on a phone, above the view bar. |
| Start work | A dialog that starts an agent or a run from a draft, an issue or a brief. It asks the repository, what to do, where it works (Terminal, In Forge or Sandboxed), how much it may decide, and the agent. Pictures can be added to it, by its button, by paste or by drop. |
| Track page | One track in tabs: Design, Plan, PR, Chat and Issues. A design or plan can be edited and saved. A rail beside the tabs shows the track's state. |
| Chat | A Full access agent's conversation or a Sandboxed run's Assistant conversation, with the transcript, Send, Stop, and pictures. |

## Settings

Open **Settings** in the rail or at the bottom of a list on a phone. Use **Add repo** to pick a discovered checkout, enter its folder on the machine running Home or clone from GitHub. On first setup, choose who can approve work with a GitHub label and where automated runs open. Review the setup before adding the repo. **Start work** then opens with that repo selected.

A new checkout starts with progress and questions visible in Home. Automatic skill selection starts off. These switches are independent. Existing settings stay in place until you edit them. Personal changes stay in the checkout. Choose **Everyone using Forge in this repo** to review the settings to share and open a pull request. Shared changes apply after merge.

General settings apply to the machine, except for the theme, which belongs to this browser. Changes to the Home service require a restart. Check the address before confirming it. When the saved settings have changed, **Compare changes** lets you choose the saved value or your own edit before saving again.

## Notifications

Home can tell an iPhone (iOS 18.4 or later, with Home on the Home Screen) or a Mac (Safari 18.5 or later) that an agent waits, also with Home closed. Open Home at its Tailscale address on that device and turn on **Notifications on this device** under **Settings**, **Home**. **Send a test** shows if they arrive.

A question, a permission request, an agent that waits and a pull request that is ready to merge each ring once. An agent that only stopped does not. The message says only what kind of thing waits. A tap opens it in Home, so Tailscale must be on to answer.

- A command that you allow in the terminal and that runs for more than about 10 seconds can still ring: the agent does not tell Forge of the answer before the command ends.
- The machine that runs Home must be awake and online to send. What still waits is sent when it wakes.
- Each machine's Home is turned on by itself.
- A Mac that also shows iPhone notifications can show two.

## Actions

| Action | What it runs |
|---|---|
| Answer a request | `muster decisions answer <id>` with the chosen label, `--allow` or `--deny` |
| Reply to an agent | `muster reply <card>` |
| Stop an agent's turn | `muster interrupt <card>` |
| Allow or deny a Codex command | `muster approve <card> --expect <id>` |
| Archive a run | `muster archive <card>` |
| Stop a Sandboxed run | `muster stop <card>` |
| Try a failed launch again | `muster recover <card> --background` |
| Mark an activation done | `muster activated <run> --unverified` |
| Start a Sandboxed run | `muster launch` with `--design`, `--plan`, `--brief` or `--bug` |
| Relay chat: send, stop, force, unqueue, answer, restart, end | `muster relay send`, `cancel`, `force`, `unqueue`, `answer`, `restart`, `end` |
| Remove worktree, Remove worktrees… | `git worktree remove` and `git branch -d`, never with force, then `muster relay end` for the track's agents in Forge |
| Start work, Pause, a row's next step | Opens an agent through the multiplexer with the matching skill |
| Open agent | Inside Herdr, sets the label `forge.open` on the agent's terminal and runs `agent.focus`. In another browser, opens the track's Chat tab, or is disabled with its reason when there is no live chat. For a Rex, tmux, Orca or Herdr TUI agent, shows it in that program on the Mac (in another browser, only when there is no live chat) |
| Save a design or plan | Writes the file in the track's worktree, through `save-document.py` (needs `python3`) |
| Check the release code | `muster release-code check` |

## Who may use it

Every port listens on `127.0.0.1` only. Another device reaches Home through `tailscale serve` on the tailnet port, and each request there must carry a `Tailscale-User-Login` from the `--allow` list. A login on that list can do everything you can in Home, except for actions that require the release code. Changes to merge and release rules and to a deploying checkout also need the code on the separate review page. Release now and Roll back are answered only on a separate port, on a page that runs no script, and need the release code that `muster configure` sets. The full list of controls and the threat each one stops is in [`home/docs/server-and-safety.md`](docs/server-and-safety.md) and in "Web Home" in [`docs/surfaces.md`](../docs/surfaces.md).

## Run and test

```sh
bash scripts/install-home.sh          # macOS: starts Home at login as the launchd agent com.forge.home
node home/server.js --port 8801       # run it by hand
node --test home/*.test.js            # tests
node home/layout-check.mjs            # draws the pages in headless Chrome and checks the layout
```

`install-home.sh` takes `--allow <tailscale login>`, `--port`, `--name`, `--multiplexer herdr-app|relay` and `--link <name>=<address>`; `--remove` takes the agent out. After a change to the code, restart the server with `forge restart home`.

`--link` shows the work of another machine's Home here too: each of its rows is a link that opens on that machine. This machine must be one that your Tailscale account owns, and that account must be on the other Home's `--allow` list. To see this machine's work there, give the other Home a `--link` to this one.

The Update button does this from the browser: it checks for new code, then runs `forge update` and restarts `muster serve` and Home, and the page loads again. It works only in the Home that launchd started; another one says why it cannot.

## Links

- [`home/AGENTS.md`](AGENTS.md): rules for agents that change Home
- [`docs/surfaces.md`](../docs/surfaces.md): the contract between a surface and the engine
- [`docs/decisions/2026-12-06-web-home.md`](../docs/decisions/2026-12-06-web-home.md): the design
- [`herdr/mods/`](../herdr/mods/): the Herdr mod that shows an agent in Herdr

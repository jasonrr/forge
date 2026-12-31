# Install and update

For the report and development skills alone, [install the plugin for your agent](#install-by-hand).

## Install

For the full Mac installation, use a terminal with Git and Python 3.9 or newer. Run this from any folder after the package installer reaches production.

```bash
installer=$(mktemp) &&
  curl -q -fsS https://raw.githubusercontent.com/jasonrr/forge/production/scripts/forge_package.py -o "$installer" &&
  python3 -I "$installer"
```

The installer reads the production commit and downloads its archive to `~/.local/share/forge/app`. It leaves existing settings in place. Run the command again to finish setup or change your choices. If you already have a developer checkout, use `bash scripts/install.sh` there instead. Commands below naming relative paths run from that checkout or the installed app directory. For an editable developer installation, keep the main checkout where it is.

It installs uv when it is missing. Then it asks:

- which agents you use: Claude Code, Codex, pi, omp;
- which terminal integrations to use (Herdr desktop, herdr TUI, Orca, Rex or tmux). Leave this empty for the relay. A saved destination stays selected unless you confirm a change. Choose relay in muster configure for Full access without a terminal multiplexer. Sandboxed roles require a compatible terminal integration.
- whether you want web Home;
- when you pick the Herdr desktop app, tmux or the herdr TUI, whether you want [a terminal in the browser](#a-terminal-in-the-browser-optional);
- whether you want Sandboxed runs;
- on a Mac with Apple silicon, whether to set up the [Forge assistant](#forge-assistant-optional), offered on by default;
- when you pick the Herdr desktop app, whether you want [show](#show-optional).

It lists each part as done or missing, asks once, and installs the missing parts. It can stop for a sign-in, for muster's settings, or for the password of the browser terminal. muster and its three timers are always on the list. You can run it again at any time.

`bash scripts/install.sh --check` prints the list for the agents and multiplexers already on the machine and installs none of the parts. It still installs uv when that is missing.

## Forge assistant (optional)

Setup installs the pinned Pi-Bolt 1.7.2 distribution on Macs with Apple silicon. It checks the archive before replacing the active install. The binary is under `$MUSTER_HOME/assistant/bin/pi` and its private provider login is under `$MUSTER_HOME/assistant/agent` (`MUSTER_HOME` defaults to `~/.muster`). Your coding agent keeps its own install and login.

For a project report, ask Assistant how a connected repository is doing. **Local project** (`project`) is opt-in and reads Git branches, worktrees, changed paths and recent commit subjects, without reading untracked file contents. **Forge runs** adds saved decisions, reviews and release results. **GitHub** permits targeted issue, pull request, check and patch reads. You can grant each separately. Run chats only see their own run records. A report never starts work or answers a decision.

Enter the exact model ID in `provider/model` form. Setup asks for the provider’s sign-in or API key in the private terminal session. Select which capabilities to grant. Setup verifies the model with a short, tool-free request before enabling the assistant. If the download, sign-in or model check fails, rerun setup on that machine. To pick a different provider, rerun setup, accept the offer to change the assistant’s provider, model or access, and enter the new model ID. Home’s **Settings → Agents & models → Assistant** lets you change the model and access or disable the assistant. Home Settings never asks for a provider credential.

## Install by hand

For a first report, install your agent's plugin below and open your own project. Try `$forge:report` (Codex), `/forge:report` (Claude Code) or `/skill:report` (pi and omp). If the skill isn't listed, check the plugin version and open a fresh session without stopping existing work. No Forge checkout or routing opt-in is required. Existing project settings still apply.

Git and Python 3.9+ give the local inventory. Without Python the agent can only list the branch and checkouts. A signed-in `gh` adds GitHub evidence. Ask for local results only to skip GitHub. Like other conversation content, file names and selected evidence are visible to your agent provider. No live deployment check runs.

| Harness | Commands | Branch |
|---|---|---|
| Claude Code | `claude plugin marketplace add jasonrr/forge`<br/>`claude plugin install forge@forge` | `production` |
| Codex | `codex plugin marketplace add jasonrr/forge@production`<br/>`codex plugin add forge@forge` | `production` |
| omp | `omp plugin marketplace add jasonrr/forge`<br/>`omp plugin install forge@forge` | `production` |
| pi | `pi install git:github.com/jasonrr/forge` | `main` |

**Codex.** If the forge marketplace was added without `@production`, run `codex plugin marketplace remove forge` first. Codex does not run a plugin's hooks until you trust them: accept forge's hooks when Codex asks, or routing stays off.

**New machine.** Run the commands above for each harness. Codex keeps the marketplace, the installed plugin and your trust in its hooks in `~/.codex/config.toml` on each machine, so it needs both commands and the trust step again. Claude Code records its marketplace and plugin in `~/.claude/settings.json`, and pi records the package in `~/.pi/agent/settings.json`.

The settings of a repository are in its `.claude/dev-loop.md`. A committed file comes with the clone. An ignored one does not, so run `/forge:setup` in that repository again.

To change a setting for one piece of work, add it after the forge command, for example `--mode ask` or `--build-model sonnet`, or say it.

## Update

Run `~/.local/bin/forge update --check` to preview. Packaged Home, muster and the Herdr mod follow production. The updater unpacks the new archive before switching directories and prints where it kept the previous files. If the download fails, the original installation stays in use. A developer checkout continues to follow main. Agent plugins keep their own update channels. Restart only the parts you want to reload.


`forge update` updates the forge parts already installed on this machine. It installs no missing tools and does not publish a release.

`bash scripts/install.sh` links the `forge` command at `~/.local/bin/forge`. If it reports that this path already exists, stop: the file there is another program, and the installer does not replace it. Foundry also has a command named `forge`, and its `forge update` does something else, so do not run plain `forge` to update forge.

This shell function checks that the command is forge's before it runs it. Define it and preview the update:

    forge_update() (
        refuse() { echo 'Not a verified Forge launcher; stop.' >&2; exit 1; }
        launcher="$HOME/.local/bin/forge"
        [ -L "$launcher" ] && target=$(readlink "$launcher") || refuse
        case "$target" in /*/scripts/forge) ;; *) refuse ;; esac
        [ ! -L "$target" ] && [ -f "$target" ] && [ -x "$target" ] &&
            grep -Fxq '# forge-updater: jasonrr/forge' "$target" || refuse
        exec "$launcher" update "$@"
    )
    forge_update --check

To apply the update, run `forge_update` in the same shell.

| Exit code | Meaning |
|---|---|
| `0` | Every installed part is current, or was updated and checked. |
| `1` | An update is available, a part needs a manual step, or a part could not be checked. |
| `2` | The arguments are wrong. |

The output names the manual steps and reloads that are left. The command does not restart terminal programs. Restarting Orca's service yourself ends its terminals.

If the link is missing, preview from a checkout: `bash "/path/to/Forge checkout/scripts/forge" update --check`.

### omp reports "working tree is not clean"

An older omp install can report `manual: omp (working tree is not clean)`. omp rewrote two links in it, `engine/skills/coordinate/design.md` and `engine/skills/coordinate/standard.md`, to point into its temporary install folder. These files are no longer links, so one upgrade of the user install ends the report.

The upgrade replaces the user plugin cache and the forge marketplace checkout. Check all of these first:

- The rewritten links are the only changes in the user plugin cache. Neither it nor the forge marketplace checkout holds local work to keep, including ignored or untracked files and unpublished commits.
- No other forge plugin cache exists in the active omp profile. Even an upgrade with user scope can overwrite the cache of a different version.
- No omp project has forge installed or uses the user plugin cache.

If you cannot confirm all of them, stop. Otherwise run, in the shell that has `forge_update`:

    omp plugin marketplace update forge && omp plugin upgrade forge@forge --scope=user
    forge_update --check

## Restart

`"$HOME/.local/bin/forge" restart` restarts web Home (the launchd agent `com.forge.home`) and `muster serve`, so that both load the code now on disk. Relay agents keep running. It also ends each idle Forge Assistant: its next message opens the same chat with the new tools. One that is not idle is skipped and named in the output.

| Arguments | What it restarts |
|---|---|
| `restart home` | Web Home only. |
| `restart relay` | `muster serve` and each idle Forge Assistant. |
| `restart --agents` | Both, and each idle relay agent. |
| `restart relay --agents` | `muster serve`, each idle Forge Assistant and each idle relay agent. |

`restart home --agents` is refused, because `--agents` is about relay agents.

A restarted relay agent keeps its chat. One that still works in the background (a subagent, a command), or that has a process forge cannot tell is at rest (such as a local MCP server), is skipped, and the line says what it found. An agent that is not idle is skipped and named in the output, so that you can run the command again later. Run `--agents` in your own shell: it is refused inside an agent that muster started.

## Web Home

On macOS, with Node installed:

    bash scripts/install-home.sh

It installs web Home as a launchd agent that starts at login, at `http://127.0.0.1:8801`.

| Option | What it does |
|---|---|
| `--port <n>` | Uses another port. |
| `--multiplexer herdr-app\|relay` | Sets where web Home starts agents. |
| `--allow <login>[,<login>]` | Lets these Tailscale logins use web Home from other devices. Each login can do what you can: start agents, send messages to your agents and answer requests, merges included. Only Release now and Roll back also need the release code. The script prints the `tailscale serve` commands to run. |
| `--name <tailnet name>` | Gives this machine's tailnet name, when the script cannot read it. |
| `--link <name>=<address>` | Adds a link to another web Home. |
| `--remove` | Removes the launchd agent. |

A run of the script replaces the earlier options, so give all of them each time.

Web Home finds repositories from the multiplexer on its own machine and in `~/.forge/worktrees` and `~/.herdr/worktrees`. To add another, write its path in `~/.config/herdr-app/forge-repos`, one on each line. `#` comments and `~` are allowed.

It shows runs when `muster` is set up on the same machine.

## A terminal in the browser (optional)

An agent sometimes needs you at a terminal: `sudo` asks for your password, or a login opens a prompt. The agent then starts the command in a terminal of its own and asks you on Home to finish it there (`/forge:terminal`). With this setup the request has a link that opens that terminal in a browser, also on your phone. Without it you open the terminal in your multiplexer.

`bash scripts/install.sh` offers this step. When you say yes, it installs `ttyd` with Homebrew, asks you to choose a password, keeps `ttyd` running for the multiplexer that starts new work, and writes the address. It shares the address with your other devices when web Home is shared with them. The browser asks for the name `forge` and your password.

| File | What it holds |
|---|---|
| `~/.forge/person-terminal-credential` | `forge:<password>`, which only you can read. To change the password, delete the file and run the script again. |
| `~/.forge/person-terminal.sh` | The `ttyd` line. The launchd agent `com.forge.person-terminal` runs it. |
| `~/.forge/person-terminal` | The address of each multiplexer's terminal. |

To remove it, run these two lines (the second only when the port is shared), then delete the multiplexer's line in `~/.forge/person-terminal`:

    launchctl bootout gui/$(id -u)/com.forge.person-terminal; rm ~/Library/LaunchAgents/com.forge.person-terminal.plist
    tailscale serve --https=<port> off

The rest of this section gives the same steps by hand. Use them for a second multiplexer. If you already run `ttyd` by hand on the same port, stop it before you run the script. The script replaces a `person-terminal.sh` that you wrote yourself.

Forge does not serve the terminal. [ttyd](https://github.com/tsl0922/ttyd) does, with your multiplexer's own attach command:

    brew install ttyd

| Multiplexer | Keep this running | Line in `~/.forge/person-terminal` |
|---|---|---|
| Herdr desktop app | `ttyd -W -O -a -d 3 -c forge:<password> -i 127.0.0.1 -p 7681 sh -c 'exec hc attach -- "$1"' sh` | `herdr-app <address>` |
| tmux | `env -u TMUX ttyd -W -O -a -d 3 -c forge:<password> -i 127.0.0.1 -p 7682 sh -c 'exec tmux attach -t "$1"' sh` | `tmux <address>` |
| herdr | `ttyd -W -O -d 3 -c forge:<password> -i 127.0.0.1 -p 7683 herdr`, started in a terminal outside herdr (the link opens herdr, not the one tab) | `herdr <address>` |
| Orca | None. Finish the command in the Orca app. | None |
| Rex | None. Finish the command in Rex. | None |

`-W` lets you type. `-c` sets a name and a password that you choose: the browser asks for them the first time. `-O` and the password together keep another web page in your browser out of your terminals: never leave either out. `-a` lets the link name the terminal, and the `sh -c … sh` form gives the attach command that one name and nothing else from the link. `-d 3` keeps your password out of the log: without it `ttyd` prints the password, in base64 (a code that anyone can read back), each time it starts.

`<address>` has no `/` at the end. On this machine only, it is `http://127.0.0.1:<port>`. For your other devices, run this once for each port you use, as for web Home, and write `https://<this machine's tailnet name>:<port>` instead:

    tailscale serve --bg --https=<port> http://127.0.0.1:<port>

Whoever has the address and the password can type in every terminal of that multiplexer, your agents' too.

Checked on 25 December 2026 with ttyd 1.7.7 on `127.0.0.1`: the link and typing for the Herdr desktop app and tmux with the lines above, that `-O` refuses another origin, and that a request with no password gets a 401. Through `tailscale serve`, checked for the Herdr desktop app: the password, the link and typing work, and another origin is refused.

## Herdr mod

For the Herdr desktop app:

    bash scripts/install-herdr-mod.sh

It links forge's Herdr mod and adds three keys, which open web Home in `terminal-browser`:

| Key | Page |
|---|---|
| ⌘⇧H | Home |
| ⌘⇧N | Start work |
| ⌘⇧J | The Track page of the current folder |

It does not replace a key you already use. The keys need Node to install, and Herdr must have run once.

The keys open `http://127.0.0.1:8801`. When web Home runs on another machine, add `--home-url https://<tailnet name>:8802`. A later run without `--home-url` keeps the address.

Install the mod on the machine where you use Herdr. `forge-open` is a 1 px strip at the bottom of the window. It lets **Open agent** in web Home inside Herdr (opened with the Forge keys) show that agent in this window, also when web Home runs on another machine.

## OpenMausBot

On the machine that runs [OpenMausBot](https://github.com/milind-soni/OpenMausBot):

    bash scripts/install-openmausbot-skill.sh --pack

It links the skills that start and watch runs into `~/.claude/skills`.

| Option | What it does |
|---|---|
| `--pack` | Required. Links `forge-muster` and `forge-coordinate`, the skills to start and watch runs. |
| `--into <folder>` | Links into this folder instead, for one bot. |

Read [docs/surfaces.md](surfaces.md) before you use `--pack`: it says which bots must not have it.

## Show (optional)

Show draws charts, tables and pages beside an agent in the Herdr desktop app. It is a separate repository, [jasonrr/show](https://github.com/jasonrr/show), and forge works without it. `bash scripts/install.sh` offers it when you pick the Herdr desktop app. It clones the repository to `~/.local/share/show` and runs its `install.sh`. `forge update` pulls that folder and runs `install.sh` again. The repository's README says how to use it.

## Engine

    uv tool install --editable engine

This installs the `muster` command from the checkout. Its settings and timers are in [engine/README.md](../engine/README.md).

## Removing a packaged installation

Finish any runs you want to keep before unloading services. Check the target of each link and the programs in each launch agent first. Leave entries owned by other installations alone.

1. From `~/.local/share/forge/app`, use `bash scripts/install-home.sh --remove` if this copy manages Home. Remove any browser terminal and Tailscale shares separately as described above.
2. For each installed Forge timer (`com.forge.muster-tick`, `com.forge.muster-flush`, `com.forge.muster-cleanup`), use `launchctl bootout gui/$(id -u)/LABEL` with its actual label, then remove its corresponding plist under `~/Library/LaunchAgents`.
3. If the uv tool points at this package and no other project depends on it, use `uv tool uninstall hermes-muster`. Remove the `~/.local/bin/forge` and Herdr mod links only when they point into this package. Remove only the Forge entries you added to Herdr keys. Agent plugins have their own uninstall controls.
4. Move the app directory to the Trash. Inspect any previous versions under `~/.local/share/forge/previous-*` before discarding them. Keep the parent directory, shared tools and your muster data.

# One install script for a machine

Date: 2026-12-14. Status: approved (Jason, 2026-12-15: "go ahead").

## Problem

Getting forge and muster running on a machine is many separate steps spread over `README.md` and `docs/muster/setup.md`, and they assume the tools are already there: an agent, a multiplexer, `uv`, `node`, `gh`. Nothing installs those, nothing asks which agents and multiplexers the person wants, and nothing says what a machine still lacks. On 2026-12-14 Jason's Mac had the plugins, both Herdr mods and web Home (set to `--multiplexer relay`), but no `muster`, no `~/.muster/config.toml`, no relay adapters, no timers, no `srt`, no tailnet share of web Home's port, and a Claude Code plugin 134 commits behind `production`.

The script must take a Mac with only a checkout to a machine where forge and muster fully run, for the agents (Claude Code, Codex, pi, omp) and the multiplexers (herdr TUI, herdr-core, Orca) the person picks (Jason, 2026-12-14).

Followed: `docs/decisions/2026-12-02-muster-configure.md` (questionary; no questions without a terminal), `2026-12-06-web-home.md`, `2026-12-14-acp-relay.md`, and the learning that `codex plugin marketplace upgrade` alone leaves the installed plugin old.

## Chosen approach

**Two files.** `scripts/install.sh` is the one command a person runs. It is a few lines of bash: it installs `uv` with uv's own installer when missing, then runs `uv run scripts/install.py` with its arguments. `scripts/install.py` is everything else: one Python file whose inline script metadata (PEP 723) names `questionary`, the package `muster configure` asks with. It lives on the forge side and imports nothing from `engine/`; every part is a command it runs. macOS only: on another system `install.sh` prints one line and exits 2.

**No Homebrew** (Jason, 2026-12-15): the script puts nothing on the machine that forge does not need. Each tool comes from its own installer:

| Tool | Installer |
|---|---|
| uv | `https://astral.sh/uv/install.sh` |
| Claude Code | `https://claude.ai/install.sh` |
| Codex | `https://chatgpt.com/codex/install.sh` |
| pi | `https://pi.dev/install.sh` (Jason, 2026-12-14) |
| omp | `https://omp.sh/install` |
| herdr TUI | `https://herdr.dev/install.sh` |
| Herdr desktop app and `hc` | `https://releases.herdr.dev/app/install.sh` (Jason, 2026-12-14) |
| terminal-browser | `https://terminal-browser.sh/install` |
| fzf | `git clone --depth 1 https://github.com/junegunn/fzf` into `~/.local/share/forge/fzf`, then its own `install --bin`, and `fzf` linked into `~/.local/bin` |

The eight links answered with a shell script on 2026-12-15. The script downloads an installer to a temporary file and runs it with `sh`, so a broken download never runs half a script, and the person sees the installer's own output.

Three tools have no installer of their own, so `install.py` fetches each one's official release itself, one download each from a fixed place, with no GitHub API and no login. This is the cost of no Homebrew: three small download-and-unpack steps that are ours to keep working. `git` cannot fetch a release file, and building from source would need Go and a compiler on the machine.

| Tool | From | To |
|---|---|---|
| node (with npm) | the latest LTS `darwin-arm64` tarball of `nodejs.org/dist`, checked against its `SHASUMS256.txt` | `~/.local/share/forge/node`, with `node`, `npm` and `npx` linked into `~/.local/bin` |
| gh | `https://github.com/cli/cli/releases/latest` redirects to the newest tag; the zip is `gh_<version>_macOS_<arch>.zip` under that tag's download folder, checked against the release's checksums file | `~/.local/bin/gh` |
| Orca | `https://github.com/stablyai/orca/releases/latest/download/orca-macos-arm64.dmg` (a fixed link to the newest) | mounted, `Orca.app` copied to `/Applications`, unmounted |

An Intel Mac gets the `x64` file where the vendor has one; the Herdr app has none, and its installer says so. `git` is not installed: a checkout means it is there. `npm i -g` puts its commands in the node folder's `bin`, so the script links each one it installs (the adapters, `srt`) into `~/.local/bin`. `~/.local/bin` is first on the script's own `PATH`; uv's installer adds it to the person's shell profile.

**Three questions, then a list, then the work.**

```
$ bash scripts/install.sh
? Which agents will you use? (space to tick, enter to go)
 ❯ ◉ Claude Code   installed, signed in
   ◉ Codex         installed, signed in
   ◯ pi            installed
   ◯ omp           not installed
? Which multiplexers will you use?
 ❯ ◉ Herdr desktop app (herdr-core)   installed
   ◯ herdr TUI                        installed
   ◯ Orca                             not installed
? Which one starts new work?  Herdr desktop app (herdr-core)
? Web Home, to see and drive work from a browser or phone?  Yes
? Sandboxed runs (agents shut in, with no network)?  No

Forge on this machine

  done     uv, node, gh (signed in as jasonrr)
  done     Claude Code 2.1.337, signed in
  old      Forge plugin in Claude Code (5b2c7ddc, production is e83191e6)
  done     Codex 0.177.4, signed in; forge plugin
  done     Herdr desktop app, hc 0.1.23; mods forge, forge-show; terminal-browser, fzf
  missing  muster command
  missing  muster settings (~/.muster/config.toml)
  missing  Timers: tick, flush, cleanup
  done     Web Home (port 8801)
  missing  Relay adapter: claude-agent-acp 0.117.1
  missing  Web Home on the tailnet (port 8802)

? Do these 6 things now?  Yes

Update the forge plugin in Claude Code ... done
Install muster ... done
Write muster's settings ...
  (muster configure's questions, with the answers above already filled in)
Add the three timers ... done
Install the relay adapter ... done
Share web Home on the tailnet ... done
Check: muster tick --dry-run ... ok

Forge is fully running. Restart Claude Code, or run /reload-plugins.
```

Each question shows what is on the machine and starts with it ticked. On a second run the answers of the first are the defaults (they are read back from the machine and from `~/.muster/config.toml`, not saved in a file of the script's own). The list holds only parts the answers call for. One yes starts the work; No ends the script with nothing changed.

**The parts.** Each has a check and an action, and runs in this order. A part that is done is skipped.

| Part | When | Done when | Action |
|---|---|---|---|
| `node`, `gh` | always | on `PATH` | fetched as above |
| gh sign-in | always | `gh auth status` exits 0 | `gh auth login`, with the terminal handed over |
| Each picked agent | picked | on `PATH` | its own installer, as above |
| Each picked agent's sign-in | picked | the agent's own status command says so | that agent's login command, with the terminal handed over, then the check again |
| Forge plugin in each picked agent | picked | installed, and current where the agent can say (Claude Code: its version is `origin/production`'s commit) | README's install commands; Codex gets the marketplace upgrade and `codex plugin add forge@forge` |
| herdr TUI | picked | `herdr --version` >= 0.9.3 | its own installer |
| Orca | picked | `orca` found, and its service installed | fetched as above, then `orca serve service install` |
| Herdr desktop app | picked | `hc --version` >= 0.1.20 and `herdr-app` found | its own installer; then `terminal-browser` (its installer) and `fzf` (its installer), and `scripts/install-herdr-mod.sh` |
| muster command | always | on `PATH` and reading prompts from this checkout | `uv tool install --editable engine` (`--reinstall` when it points elsewhere) |
| muster settings | always | `muster tick --dry-run` exits 0, and `multiplexer` and `agent_kind` equal the answers | writes `multiplexer` and `agent_kind` from the answers with `muster configure`'s own flags if it has them, else runs `muster configure` with the terminal handed over (the plan reads `configure.py` and says which) |
| Timers | always | three launchd agents are loaded | writes `com.forge.muster-tick`, `-flush` (each 60 s) and `-cleanup` (300 s) to `~/Library/LaunchAgents` with the shell's `PATH` and `HOME`, as `install-home.sh` does, and loads them |
| Web Home | web Home: yes | `com.forge.home` is loaded | `scripts/install-home.sh`; `--multiplexer` is `herdr-app` when the Herdr desktop app is picked, else `relay`; the allow login is the plist's own, else asked |
| Relay adapters | web Home: yes | `npm ls -g` shows the adapter of each picked agent at its version | `npm i -g` of each (omp needs none; Codex's is installed but Codex is not offered on the relay). Versions are constants in the script; a test holds them equal to `docs/muster/setup.md` |
| Web Home on the tailnet | web Home: yes, and `tailscale` is there | `tailscale serve status` lists the port | `tailscale serve --bg --https=<port+1> http://127.0.0.1:<port+1>`. With no Tailscale the part is shown as "cannot": Tailscale on a Mac is a system app from its own download page or the App Store, and the script names the page. Web Home still runs on this machine without it |
| srt | Sandboxed runs: yes | `srt` on `PATH` | `npm install -g @anthropic-ai/sandbox-runtime@0.0.83` |

The relay is never offered as the multiplexer that starts new work: it comes with web Home (Jason, 2026-12-14). A machine with none of the three multiplexers picked is refused at the question.

**When a part fails** it prints its command and what the command said. Parts that need it are skipped and named; the others still run; the script exits 1 at the end. Running it again picks up where it stopped. After the work it runs `muster tick --dry-run` and prints its output when that fails.

**Flags.** `--check` prints the list for what is on the machine and exits 0 when nothing is missing for the installed agents and multiplexers, else 1; with no terminal the script does the same. Nothing else.

**Tests.** One file that gives the checks fake command output and holds the list and the ordered commands they produce for three machines: bare, this Mac on 2026-12-14, and complete. The adapter-version check against `setup.md`. `README.md` and `docs/muster/setup.md` name the script first and keep the manual steps.

## Cut and why

- **A `muster setup` command:** the engine may not touch forge-side files (`AGENTS.md`), and questionary would only be there after a first manual step.
- **Linux:** nobody runs forge on Linux today, and `install-home.sh` and the Herdr app are macOS only (Jason, 2026-12-14).
- **Its own copy of muster's settings questions:** `muster configure` asks them.
- **Uninstall:** each part has its own undo. Add it when someone asks.
- **Homebrew:** it is a package manager the person may not want, and forge does not need it (Jason, 2026-12-15).
- **Installing Tailscale:** it needs an administrator password and a system extension. The script says where to get it.
- **A node version manager (fnm, nvm):** one more tool on the machine; a plain node folder is enough.
- **Hermes:** not needed for forge or muster to run.
- **A saved answers file:** the machine itself says what was picked.

## Open questions

None.

## Deviations

- T1 commit c9d0fa4d, 1468a336 — deviation: `Machine.run` decodes with `errors="replace"` (review: non-UTF-8 output raised, against "never raises"); the test sets `sys.dont_write_bytecode`; `install.sh` lines 10 and 12 stay over 120 characters, verbatim from the plan — not fixed: none
- T2 commit ef8f2e10 — deviation: `omp auth export` writes ~17 KB of text to stderr after its JSON, and `Machine.run` joins the two, so `parsed()` and the omp check read only the leading JSON value (`raw_decode`); found by a real `--check` — not fixed: none
- T3 commit 6411b094 — deviation: none (review p3s, as the plan prescribes them: a half-copied Orca.app is not repaired, the dmg stays in the temporary folder, `m.run` acts print no reason when they fail) — not fixed: none
- T4 commit 5fb81e13 — deviation: none (review p3, as the plan prescribes it: with no `config.toml` and the answers herdr and claude, the settings row reads done and `muster configure` never runs, so a new machine can read fully running with no repository named) — not fixed: none
- T5 commit 5fc21f77 — deviation: `npm_global` returns what `linked` returns (Task 2's rule), not always true. Left as the plan's act and test say, against its "an installed web Home keeps the multiplexer" line: a web Home that is not loaded is set up again with the multiplexer the answers give, and `install-home.sh` works out `--origin` again from `tailscale status`. Review p3s on the plan's own form: `npm_has` is a plain substring match; it does not look at the link in `~/.local/bin` — not fixed: none
- T6 commit 4fbbf79f, 9e6a7343, 4a44af2a — deviation: each login effect sets only its own status (the plan's one row for all five would sign in Claude Code at `gh auth login` and break its own order check); the design's Mac answers yes and runs to `Forge is fully running.` (review p2: answering no proved nothing ran), with an effect for `claude plugin marketplace update` — not fixed: none
- review commit 03dd7237 — deviation: the crontab counts only when it holds all three of `muster tick`, `flush` and `cleanup` (the plan read `muster tick` alone as all three timers); the Codex plugin install runs `codex plugin marketplace upgrade forge` between `add` and `plugin add`, as the design and `docs/learnings.md:8` ask; the settings check passes only on `muster tick --dry-run` exit 0 or 1, not on 127 with no muster. The T4 line above is stale: with no `config.toml`, `muster tick --dry-run` exits 2, so the settings row reads missing and `muster configure` runs — not fixed: https://github.com/jasonrr/forge/issues/622, https://github.com/jasonrr/forge/issues/623, https://github.com/jasonrr/forge/issues/624

# Plan: one install script for a machine

**Goal:** `bash scripts/install.sh` takes a Mac that has only a checkout of this repository to a machine where forge and muster fully run, for the agents and multiplexers the person picks. It checks every part, shows what is done and what is missing, and does the missing parts after one yes.

**Design:** `docs/decisions/2026-12-14-install-script.md`

**Branch:** `feat/install-script`. The worktree already exists; work in it.

**Whole-feature verify:** `python3 scripts/install.test.py && bash hooks/glossary.test.sh`

**Read and followed:**

- `engine/muster/configure.py:76-100` (`class Questions`: questionary imported inside the class, a `None` answer raises `KeyboardInterrupt`) and `:112-115` (no terminal, no questions). `engine/tests/test_configure.py:43-61` (`class Script`: a fake with the same methods that pops scripted answers and records what was asked). The script copies both shapes; it imports nothing from `engine/`.
- `scripts/install-home.sh:47-75`: the XML escaper, the plist it writes, and the `bootout` / wait on `print` / `bootstrap` sequence. The timers follow it. No `StartInterval` plist exists in the repository yet.
- `scripts/publish.sh:23-38`: the only place with plugin update and detection commands (`codex plugin list -m forge`, `omp plugin list --json`). `README.md:18-37`: the install commands.
- `docs/learnings.md:8` (Codex: `marketplace upgrade` alone leaves the plugin old; `codex plugin add forge@forge` must run again), `:154` (read the live crontab before adding timers), `:307` and `:444` (`core.prepare_env` puts `~/.local/bin` first on `PATH`, so every command the script installs must be reachable there), `:722` (a timer's folder is the home folder), `:1026` (never assume the plugin is installed in an agent: check each).
- `engine/muster/core.py:181-184`: the `PATH` muster builds for itself: `~/.local/bin`, `/opt/homebrew/bin`, Orca's `bin`, `/usr/sbin`. So `node`, `npm`, the relay's adapters and `srt` must be linked into `~/.local/bin`.
- `engine/muster/relay.py:29` (`PINNED`) and `docs/muster/setup.md:146-148,205`: the adapter and `srt` versions.
- `.github/workflows/ci.yml`: the `forge` job is Linux with node only, no uv. So the test runs on plain `python3` with the standard library, on Linux too, and never needs `questionary`.
- `hooks/glossary.test.sh` checks `scripts/`, `README.md`, `docs/muster/` and `AGENTS.md`. In new text and names never write: `level`, `tier`, `host` (say multiplexer), `hand off` in any form, `park`, `shelve`, `builder`, `implementer`, `card`, `ledger`, `backend`, `board`, `kanban`.

**What the plan settles that the design left open:**

- `muster configure` takes no flags (`engine/muster/cli.py:149`), so the settings part prints which multiplexer and agent to pick and then gives the terminal to `muster configure`.
- The settings part is done when `muster tick --dry-run` does not exit 2 (2 is "no or bad settings"; 1 is a repository or network failure) and `config.toml` names the picked multiplexer and one of the picked agents. The check at the very end of the run still wants exit 0.
- A machine whose `crontab -l` already holds `muster tick` has its timers: the timers part reads as done, and no launchd timer is added beside it.
- A part can be optional (the tailnet share, when Tailscale is not there): its "cannot" is shown and does not make the script exit 1. A row is **settled** when its state is `done`, or `cannot` on an optional part. "Fully running" means every row is settled.
- An installed web Home keeps the multiplexer, port and allowed login it has: the person set them. Its row says which multiplexer it opens agents on. Only a new install takes `herdr-app` or `relay` from the answers.
- `muster configure` writes no line for a setting left at its default (`engine/muster/configure.py:123-124`; the defaults are `multiplexer = "herdr"` and `agent_kind = "claude"`), so a missing line reads as the default.
- The last check fails only on exit 2 (no or bad settings). Exit 1 means muster ran and one repository or issue had a problem (a network failure, a missing clone): its output is printed as a warning and the install still counts as finished.
- The checks `muster tick --dry-run` (settings) and `claude plugin list` reach the network and take a few seconds each. That is accepted: the list must be true.
- pi's sign-in is read from `~/.pi/agent/auth.json`, as `engine/muster/pi.py:157-172` reads it; an expired login there still reads as signed in (`pi auth check` needs a provider name the script does not have).
- The test file is `scripts/install.test.py`, run as `python3 scripts/install.test.py`: plain asserts, standard library only, Python 3.9 syntax (macOS's own `python3`). `scripts/install.py` therefore also keeps to Python 3.9 syntax and imports `questionary` only inside `class Questions`.
- All downloads were checked on 2026-12-15: every link and file name in this plan answered 200.

**For every task:** code and comments in the repository's plain style (short functions, a one-line docstring each, lines up to 120 characters). Python 3.9 syntax only (no `match`, no `X | Y` types). No new files beyond the ones a task names. The script must never print a credential: output of `omp auth export` is parsed and dropped. The word `hand` alone (`Machine.hand`) is fine for the glossary test; never follow it with `off`. Where a task says "prints", it means the `out` it was given when it has one, else bare `print`; the tests capture `sys.stdout`.

## Task 1
**The skeleton: the seam to the machine, the questions, the list and the work loop**

**Exists because:** every later task adds parts to this frame; without one seam to the machine nothing in the script can be tested without really installing things.

**Model:** `sonnet`

**Files:** create `scripts/install.sh`, `scripts/install.py`, `scripts/install.test.py`.

**Interfaces it gives** (later tasks add to `PARTS` and to the test file, and change none of these):

`scripts/install.sh`, complete:

```bash
#!/usr/bin/env bash
# Installs everything forge and muster need on this Mac. It installs uv when missing, then runs install.py.
# Usage: bash scripts/install.sh [--check]
set -euo pipefail
[ "$(uname -s)" = Darwin ] || { echo "install.sh: this script is for macOS" >&2; exit 2; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null; then
  t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
  curl -fsSL -o "$t/uv.sh" https://astral.sh/uv/install.sh || { echo "install.sh: could not download uv's installer" >&2; exit 1; }
  sh "$t/uv.sh"
  command -v uv >/dev/null || { echo "install.sh: uv is still not on the PATH; open a new terminal and run this again" >&2; exit 1; }
fi
uv run --script "$here/install.py" "$@"
```

`scripts/install.py` starts with exactly:

```python
#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["questionary>=2"]
# ///
"""Install everything forge and muster need on this Mac (docs/decisions/2026-12-14-install-script.md).

It checks each part, shows what is done and what is missing, and does the missing parts after one yes.
Every part is a command it runs: it imports nothing from engine/. questionary is imported only inside Questions.
"""
```

and holds:

- `AGENTS = (("claude", "Claude Code"), ("codex", "Codex"), ("pi", "pi"), ("omp", "omp"))` and `MULTIPLEXERS = (("herdr-core", "Herdr desktop app (herdr-core)"), ("herdr", "herdr TUI"), ("orca", "Orca"))`. The keys are muster's own values for `agent_kind` and `multiplexer`.
- `class Machine`: the only code that touches the machine. Attributes: `home` (`Path.home()`), `bin` (`home/".local/bin"`), `share` (`home/".local/share/forge"`), `uid` (`os.getuid()`), `arch` (`"arm64"` when `os.uname().machine` is `arm64`/`aarch64` or `sysctl -n hw.optional.arm64` prints `1`, else `"x64"`), `root` (the main checkout: the parent of `git -C <folder of install.py> rev-parse --path-format=absolute --git-common-dir`, as `scripts/install-home.sh:34` does). Methods:
  - `which(name)`: `shutil.which(name)` or `None`.
  - `run(argv, timeout=120, cwd=None)`: runs with output captured, returns `(exit code, stdout + stderr as text)`; `(127, "")` on `OSError`, `(124, "")` on a timeout. Never raises.
  - `hand(argv, cwd=None)`: runs with the terminal given to the command (no capture), returns its exit code, `127` on `OSError`.
  - `read(path)`: the file's text, or `None` when it is missing or unreadable. `write(path, text)`: makes the parent folders, writes the file.
  - `exists(path)`, `readlink(path)` (the link's target as a string, or `None`), `link(src, dst) -> bool` (makes `dst`'s parent; with nothing at `dst`, or a symlink there, makes `dst` a symlink to `src` and returns true; a real file or folder at `dst` is left alone and the return is false: the script never replaces a program it did not link).
  - `memo`: an empty dict, for a check's answer that must be asked only once in a run (Task 2 uses it).
  - When the `git` call for `root` fails, `root` is the parent of the folder `install.py` is in.
  - `fetch(url, dest)`: `self.run(["curl", "-fsSL", "-o", str(dest), url], timeout=900)[0] == 0`.
  - `sha256(path)`: hex digest of the file. `tmp()`: `tempfile.mkdtemp(prefix="forge-install.")`. `env(name)`: `os.environ.get(name)`.
- `class Questions`: as `engine/muster/configure.py:76-100`, with four methods: `text(message, default="")`, `select(message, choices, default)`, `confirm(message, default)`, `checkbox(message, choices, ticked)`. For `select` and `checkbox`, `choices` is a list of `(value, label)` pairs; `default` is a value, `ticked` a list of values; `select` returns the picked value and `checkbox` the list of ticked values (`questionary.Choice(title=label, value=value, checked=value in ticked)`).
- `out`: wherever a function below takes `out`, it is a callable given one string, one line; `main` passes `print`.
- `class Part`: `Part(key, title, when, check, act, needs=(), optional=False)`. `when(a) -> bool` says whether the answers call for the part. `check(m, a) -> (state, detail)` with `state` one of `"done"`, `"old"`, `"missing"`, `"cannot"`; `detail` is the words shown in the list. `act(m, a, ask) -> bool` does the part and returns whether its commands worked. `needs` names the keys of parts this one cannot run without.
- `PARTS = []`: the parts in the order they run. This task leaves it empty.
- `survey(m) -> dict`: what is on the machine, as default answers: `{"agents": [...], "multiplexers": [...], "starts": str or None, "home": bool, "sandboxed": bool}`. An agent is there when `m.which(key)`. `herdr` is there when `m.which("herdr")`; `orca` when `orca_bin(m)` is not `None`; `herdr-core` when `m.which("hc")`. `orca_bin(m)` returns `m.which("orca")`, else `"/Applications/Orca.app/Contents/Resources/bin/orca"` when that exists, else `None`. `starts` is the `multiplexer` value of muster's settings when it is one of the three keys, else `None`. `home` is whether `m.home/"Library/LaunchAgents/com.forge.home.plist"` exists. `sandboxed` is `bool(m.which("srt"))`.
- `settings_path(m)`: `Path(m.env("MUSTER_HOME") or m.home/".muster") / "config.toml"`. `setting(m, name)`: the value of the line `name = "value"` in that file (regex `^name\s*=\s*"([^"]*)"`, multiline), or `None`. No TOML library.
- `ask_answers(m, ask, found) -> dict`: five questions, in this order and with exactly these messages, each starting from `found`: `ask.checkbox("Which agents will you use?", ...)`, `ask.checkbox("Which multiplexers will you use?", ...)`, `ask.select("Which one starts new work?", ...)`, `ask.confirm("Web Home, to see and drive work from a browser or phone?", found["home"])`, `ask.confirm("Sandboxed runs (agents shut in, with no network)?", found["sandboxed"])`. An agent's or multiplexer's label is its name, three spaces, then `installed` or `not installed`. An empty agents or multiplexers answer prints `Pick at least one.` and asks again. "Which one starts new work?" is a `select` over the picked multiplexers and is skipped (its answer is the one picked) when only one is picked; its default is `found["starts"]` when picked, else the first picked in `MULTIPLEXERS` order.
- `listing(m, a) -> list of (part, state, detail)` for each part of `PARTS` whose `when(a)` is true. `show(rows, out)` prints `Forge on this machine`, a blank line, and one line per row: two spaces, the state padded to 9 characters, the detail.
- `work(m, a, ask, out) -> set of keys that did not end done`. For each part of `PARTS` with `when(a)`, in order: check it again now (an earlier part may have changed the machine). `done`: nothing. `cannot`: print `<title> ... cannot: <detail>`, and add its key to the set unless the part is `optional`. A part with a `needs` key in the set: print `<title> ... skipped: needs <title of that part>`, add its key. Otherwise print `<title> ...`, call `act`, check again; when `act` returned false or the state is not `done`, print `<title> ... failed: <detail>` and add the key; else print `<title> ... done`.
- `main(argv, ask=None, m=None) -> int`: `m = m or Machine()`; put `m.bin` first on `os.environ["PATH"]`. A row is settled when its state is `done`, or its part is optional and its state is `cannot`. With `--check` in `argv`, or when `ask is None and not sys.stdin.isatty()`: the answers are `survey(m)` (with `starts` falling back to the first multiplexer found, in `MULTIPLEXERS` order; with none found it stays `None`), print the list, return 0 when every row is settled, else 1. Any other argument: print `usage: install.sh [--check]` to stderr, return 2. Otherwise `ask = ask or Questions()`; ask; print the list; when every row is settled print `Forge is fully running.` and return 0 (no question, no work, no last check); `ask.confirm("Do these <n> things now?", True)` (n = rows whose state is `missing` or `old`; when n is 0 because the only unsettled rows are `cannot`, skip the question and go to `work`, which prints why each cannot be done); on no, return 0 with nothing changed; else `work`, then the last check of Task 4 (this task: nothing), then `Forge is fully running.` (plus ` Restart Claude Code, or run /reload-plugins.` when `claude` is picked) and 0, or `Not finished: <titles of the parts in the set, comma separated>. Run this again after fixing them.` and 1. `KeyboardInterrupt` returns 130. The file ends with `if __name__ == "__main__": sys.exit(main(sys.argv[1:]))`.

**Steps, test first:**

1. Write `scripts/install.test.py`. It loads `install.py` with `importlib.util.spec_from_file_location("install", <path beside the test>)`, and defines:
   - `class Fake`: a stand-in for `Machine` with the same attributes and methods. `Fake(bins=(), runs=None, files=None, links=None, arch="arm64")`. `home` is `Path("/h")`, `bin` is `Path("/h/.local/bin")`, `share` is `Path("/h/.local/share/forge")`, `root` is `Path("/repo")`, `uid` is `501`. `bins` is kept as a set; `runs`, `files`, `links` as dicts (empty when not given); and these start empty: `calls = []`, `effects = {}`, `broken = set()`, `sums = {}`, `environ = {}`, `memo = {}`.
     - `which(name)` returns `"/bin/" + name` when `name` is in `bins`, else `None`.
     - Every key of `runs` and `effects` is a tuple of strings that is matched as a prefix of the command's `argv` (all strings; the longest matching prefix wins). `("tar",)` matches every `tar` command.
     - `run(argv, ...)` appends `("run", tuple(argv))` to `calls`; then, when a key of `effects` matches, calls `effects[key](self, tuple(argv))`; then returns the matching `runs` entry, else `(1, "")`. The lookup in `runs` happens after the effect, so an effect can set the result.
     - `hand(argv, ...)` appends `("hand", tuple(argv))`, calls the matching effect the same way, and returns the int the effect returned, or 0 when it returned `None` or nothing matched.
     - An effect is a callable `(fake, argv)` that changes `bins`, `files`, `runs` or `links` to stand for what the real command does.
     - `ok(*prefixes)`: sets `runs[prefix] = (0, "")` for each. A test that expects an act to succeed calls it with every command prefix the act runs and that has no other entry.
     - `fetch(url, dest)` appends `("fetch", url)`, sets `self.fetched = url`, and returns `url not in self.broken`.
     - `read`, `write`, `exists`, `readlink` work on `files` (path string to text) and `links` (path string to target string); `exists` is true for a key of either. `link(src, dst)`: false when `str(dst)` is a key of `files`; else sets `links[str(dst)] = str(src)`, adds `Path(dst).name` to `bins` when `dst`'s parent is `/h/.local/bin`, and returns true.
     - `sha256(path)` returns `self.sums.get(str(path), "0" * 64)`. `tmp()` returns `"/tmp/t"`. `env(name)` returns `self.environ.get(name)`.
   - `class Script`: as `engine/tests/test_configure.py:43-61`, with `text`, `select`, `confirm`, `checkbox`; it records every message in `asked` and pops the next scripted answer. The answers are one queue whatever the method, so a test lists them in the order the script asks.
   - A `test(name)` decorator that collects functions, and at the bottom a loop that runs each, prints `ok <name>`, and after all prints `install.test.py: OK`. An assert that fails stops the file with a traceback (exit 1).
   - Tests for this task: `survey` on a bare `Fake` (no agents, no multiplexers, `home` false); `survey` with `claude` and `hc` in `bins` and a settings file naming `multiplexer = "herdr-core"`; `ask_answers` asks again on an empty agents answer and skips "Which one starts new work?" when one multiplexer is picked; `work` with three stand-in parts put in `PARTS` by the test (restore `PARTS` afterwards): one that fails, one that needs it (must print `skipped: needs` and never call its `act`), one optional `cannot` (must not be in the returned set); with `PARTS` holding one done part and one optional `cannot` part, `main([], ask, m)` returns 0, prints `Forge is fully running.` and asks no question whose message starts `Do these`; `main(["--check"], m=Fake())` returns 0 with `PARTS` empty and asks nothing; `main(["--nope"], m=Fake())` returns 2; `Fake.link` returns false and changes nothing when the destination is a key of `files`.
2. Run it: it fails (no `install.py`).
3. Write `scripts/install.sh` and `scripts/install.py` as above. `chmod +x` both.
4. Run the test until it passes. Run `bash -n scripts/install.sh`.

**Verify:** `python3 scripts/install.test.py`

## Task 2
**The base tools and the agents: node, gh, each picked agent, its sign-in and its forge plugin**

**Exists because:** without these nothing else can be installed (npm comes with node, muster needs gh signed in) and an agent with no sign-in or no forge plugin cannot do forge work.

**Model:** `sonnet`

**Files:** `scripts/install.py`, `scripts/install.test.py`. Read both first: `Machine`, `Part`, `PARTS`, `Fake` and `Script` are there (Task 1) and are not changed.

**Interfaces it gives:** `installer(m, url) -> bool` and `linked(m, name, src) -> bool`, used by later tasks; `installed(m, agent) -> bool` and `signed_in(m, agent) -> bool`; the parts below appended to `PARTS` in this order.

- `installer(m, url)`: `dest = Path(m.tmp())/"install.sh"`; return `m.fetch(url, dest) and m.hand(["sh", str(dest)]) == 0`. A failed download never runs anything.
- `linked(m, name, src)`: when `m.link(src, m.bin/name)` is false, print `<m.bin/name> is a real file, not a link: move it away and run this again` and return false; else true. An act that links returns false when `linked` does.
- `installed(m, agent)`: `bool(m.which(agent))`. `signed_in(m, agent)`: the table under **Sign-in** below. The `<agent>-signin` check and the labels of `ask_answers` both call these two.

| key | title | when | done when | act |
|---|---|---|---|---|
| `node` | `Install node` | always | `m.which("node")` and `m.which("npm")` and `version(m.run(["node", "--version"])[1]) >= (22,)`; state `old` when node is there with a lower version (web Home and forge's tests need node 22 or later); detail `node <version>`, or `node` when missing | below |
| `gh` | `Install gh` | always | `m.which("gh")`; detail `gh` | below |
| `gh-signin` | `Sign in to GitHub` | always; needs `gh` | `m.run(["gh", "auth", "status"])[0] == 0`; detail `gh, signed in` | `m.hand(["gh", "auth", "login"]) == 0` |
| `<agent>` | `Install <name>` | agent picked | `m.which(<agent>)`; detail `<name>` | `installer(m, url)` |
| `<agent>-signin` | `Sign in to <name>` | agent picked; needs `<agent>` | below | below |
| `<agent>-plugin` | `Install the forge plugin in <name>` | agent picked; needs `<agent>` | below | below |

`version(text)` is a helper this task writes: the first match of `\d+(\.\d+)*` in `text` as a tuple of ints (`"v26.15.0"` gives `(26, 15, 0)`), or `()` with no match. Task 3 uses it too.

"Agent picked" means the agent's key is in `a["agents"]`. One part per row per agent, made in a loop over `AGENTS`; the order in `PARTS` is `node`, `gh`, `gh-signin`, then for each agent its three parts. A part that is not done has state `missing` with the same detail, unless a row says otherwise.

Agent installer links: `claude` `https://claude.ai/install.sh`, `codex` `https://chatgpt.com/codex/install.sh`, `pi` `https://pi.dev/install.sh`, `omp` `https://omp.sh/install`.

**node, act:**
1. `index = Path(m.tmp())/"index.json"`; `m.fetch("https://nodejs.org/dist/index.json", index)`; parse `m.read(index)` as JSON; the version is the `version` of the first entry whose `lts` is truthy (for example `v26.15.0`). Any failure returns false.
2. `name = "node-%s-darwin-%s" % (version, m.arch)` (`m.arch` is `arm64` or `x64`). Fetch `https://nodejs.org/dist/<version>/<name>.tar.gz` and `https://nodejs.org/dist/<version>/SHASUMS256.txt` into the temporary folder.
3. The sums file has lines `<64 hex>  <file name>`. When the line for `<name>.tar.gz` is missing or its hex is not `m.sha256(<tarball>)`, return false.
4. Unpack beside the old folder first, so a failed unpack leaves a working node in place: `m.run(["mkdir", "-p", str(m.share)])`, `m.run(["rm", "-rf", str(m.share/name)])`, `m.run(["tar", "-xzf", <tarball>, "-C", str(m.share)], timeout=300)`. A non-zero exit of `mkdir` or `tar` returns false. Only then `m.run(["rm", "-rf", str(m.share/"node")])` and `m.run(["mv", str(m.share/name), str(m.share/"node")])`; a non-zero `mv` returns false.
5. `linked(m, n, m.share/"node"/"bin"/n)` for `n` in `node`, `npm`, `npx`; return false when one of them does, else true.

**gh, act:**
1. `code, out = m.run(["curl", "-sI", "-o", "/dev/null", "-w", "%{redirect_url}", "https://github.com/cli/cli/releases/latest"])`. `out` ends with `/tag/v<version>` (for example `.../releases/tag/v2.107.0`); take `<version>` with the regex `/tag/v([0-9][0-9.]*)$` on `out.strip()`. No match returns false.
2. `arch = "arm64" if m.arch == "arm64" else "amd64"`; `name = "gh_%s_macOS_%s" % (version, arch)`; `base = "https://github.com/cli/cli/releases/download/v%s/" % version`. Fetch `base + name + ".zip"` and `base + "gh_%s_checksums.txt" % version`.
3. Check the sha256 as for node (line for `<name>.zip`). A mismatch returns false.
4. `m.run(["unzip", "-q", "-o", <zip>, "-d", str(m.share)])` (it makes the folder `<m.share>/<name>`); then `m.run(["rm", "-rf", str(m.share/"gh")])`, `m.run(["mv", str(m.share/name), str(m.share/"gh")])`. A non-zero `unzip` or `mv` returns false. Return `linked(m, "gh", m.share/"gh"/"bin"/"gh")`.

**Sign-in, per agent:**

| agent | signed in when | act |
|---|---|---|
| `claude` | `m.run(["claude", "auth", "status"])` exits 0, and when its output parses as a JSON object, that object's `loggedIn` is true (output that is not JSON: the exit code alone) | `m.hand(["claude", "auth", "login"]) == 0` |
| `codex` | `m.run(["codex", "login", "status"])[0] == 0` | `m.hand(["codex", "login"]) == 0` |
| `omp` | `m.run(["omp", "auth", "export"])` exits 0 and its output parses as JSON with a non-empty `credentials` list. This command prints every stored credential, so: the answer (a bool only) is kept in `m.memo["omp-signed-in"]` and the command runs at most once until the act; the output is bound to one local name inside `signed_in` and goes nowhere else, never to `print`, a detail or an error. | `m.memo.pop("omp-signed-in", None)`, then `m.hand(["omp", "login"]) == 0` |
| `pi` | `m.read(m.home/".pi/agent/auth.json")` parses as a non-empty JSON object | `provider = ask.text("Which provider does pi sign in to? (for example anthropic)")`; blank returns false; else `m.hand(["pi", "auth", "login", provider]) == 0` |

Detail: `<name>, signed in` when done, `<name>, not signed in` when missing. When the agent is not on the `PATH` the state is `missing` with the detail `<name>, not signed in`, and the check runs none of the commands above (its `needs` keeps the act from running before the install).

Also change the agent labels of the first question (`ask_answers`, Task 1): the name, three spaces, then `installed, signed in` when `installed` and `signed_in`, `installed` when only `installed`, else `not installed`.

**Forge plugin, per agent:**

| agent | installed when | install (each must exit 0, except where noted) | update |
|---|---|---|---|
| `claude` | the output of `m.run(["claude", "plugin", "list"], timeout=60)` contains `forge@forge` | `claude plugin marketplace add jasonrr/forge` (its exit code is ignored: it fails when the marketplace is already added), `claude plugin install forge@forge` | state `old` when `<hex>` is not the start of the commit `production` names. `<hex>` is the first match of `Version:\s*([0-9a-f]{7,40})` in the text after `forge@forge` and before the next blank line (real output, 2026-12-15: a line `  ❯ forge@forge`, then `    Version: 5b2c7ddcdbc9`, then `    Scope: user`, then `    Status: ✔ enabled`, then a blank line). The commit: `m.run(["git", "ls-remote", "https://github.com/jasonrr/forge", "refs/heads/production"])`, first word, compared over the length of `<hex>`. When `ls-remote` fails, or there is no `Version:` line, the state is `done`. Detail for `old`: `Forge plugin in Claude Code (<hex>, production is <first 8 of the commit>)`. Act for `old`: `claude plugin marketplace update forge`, `claude plugin update forge@forge` |
| `codex` | `m.run(["codex", "plugin", "list", "-m", "forge"])` has a line matching `^forge@forge\s+installed` (the `-m forge` matters: without it Codex reads its remote marketplaces for minutes) | `codex plugin marketplace add jasonrr/forge@production` (exit code ignored), `codex plugin add forge@forge` | none |
| `omp` | the output of `m.run(["omp", "plugin", "list", "--json"])` parses as JSON and one entry of its `marketplace` list has `"id": "forge@forge"` | `omp plugin marketplace add jasonrr/forge` (exit code ignored), `omp plugin install forge@forge` | none |
| `pi` | `m.read(m.home/".pi/agent/settings.json")` contains `git:github.com/jasonrr/forge` | `pi install git:github.com/jasonrr/forge` | none |

Detail: `Forge plugin in <name>`. All these commands are `m.run` with `timeout=300`, not `m.hand`. The act of a plugin part calls its own check first: for `old` it runs the update commands, for `missing` the install commands; it returns whether the last command exited 0.

**Steps, test first:**

1. Add tests to `scripts/install.test.py`, each on a `Fake`:
   - `version("v26.15.0") == (26, 15, 0)`, `version("herdr 0.9.5") == (0, 9, 5)`, `version("nope") == ()`. The node check is `old` when `node --version` prints `v18.20.0` and `done` for `v22.1.0`.
   - node: on a `Fake` with `fake.ok(("mkdir",), ("rm",), ("tar",), ("mv",))`, `files["/tmp/t/index.json"]` and `files["/tmp/t/SHASUMS256.txt"]` set, and `sums["/tmp/t/node-v26.15.0-darwin-arm64.tar.gz"]` set to the hex the sums file names (the act fetches into `m.tmp()`, which is `/tmp/t`; `Fake.fetch` writes no file, so the test puts the two text files there first), so `index.json` holds `[{"version": "v27.0.0", "lts": false}, {"version": "v26.15.0", "lts": "Lithium"}]` and the sums file names `node-v26.15.0-darwin-arm64.tar.gz` with the hash `Fake.sums` gives the tarball, the act returns true, fetched `https://nodejs.org/dist/v26.15.0/node-v26.15.0-darwin-arm64.tar.gz`, and linked `/h/.local/bin/node`, `npm` and `npx`. With a wrong hash it returns false, links nothing and runs no `rm`. When the `tar` run returns 1 it returns false and never ran `("rm", "-rf", "/h/.local/share/forge/node")`. With `arch="x64"` it fetches `...-darwin-x64.tar.gz`. With `files["/h/.local/bin/node"]` set (a real file) it returns false.
   - gh: with `runs[("curl", "-sI")] = (0, "https://github.com/cli/cli/releases/tag/v2.107.0")`, `fake.ok(("unzip",), ("rm",), ("mv",))`, `files["/tmp/t/gh_2.107.0_checksums.txt"]` and the matching `sums` entry for `/tmp/t/gh_2.107.0_macOS_arm64.zip`, it fetches `.../download/v2.107.0/gh_2.107.0_macOS_arm64.zip`, returns true and `links["/h/.local/bin/gh"]` is `/h/.local/share/forge/gh/bin/gh`; with `arch="x64"`, `..._macOS_amd64.zip`; a wrong hash returns false and runs no `unzip`.
   - `installer`: a URL in `fake.broken` returns false and no `("hand", ...)` call is recorded.
   - sign-in: the omp check is done for `{"credentials": [{"provider": "anthropic", "key": "SECRET-TOKEN"}]}`, missing for `{"credentials": []}` and for output that is not JSON; calling the omp check three times records one `("run", ("omp", "auth", "export"))` call; a whole `main` run on a machine with omp picked and signed in prints no `SECRET-TOKEN`; the claude check is missing when `auth status` exits 0 and prints `{"loggedIn": false}`; the pi act with a blank provider returns false and hands nothing.
   - plugin: the claude check is `old` for a list output holding `forge@forge` then `Version: 5b2c7ddcdbc9` when `ls-remote` prints `e83191e6aaaa...<40 hex>\trefs/heads/production`, and `done` when the version is the first 12 characters of that commit; the codex check is `missing` when the list output is `forge@forge   available`; the codex act runs `("codex", "plugin", "add", "forge@forge")`.
   - `listing` with answers `{"agents": ["claude"], ...}` holds no `codex`, `pi` or `omp` part.
2. Run it: the new tests fail.
3. Write the parts.
4. Run the test until it passes.

**Verify:** `python3 scripts/install.test.py`

## Task 3
**The multiplexers: the herdr TUI, Orca with its service, and the Herdr desktop app with what forge needs in it**

**Exists because:** muster starts every run in a multiplexer; a picked multiplexer that is missing or too old makes every run fail at its start.

**Model:** `sonnet`

**Files:** `scripts/install.py`, `scripts/install.test.py`. Read both first: `Machine`, `Part`, `PARTS`, `installer(m, url)`, `linked(m, name, src)`, `orca_bin(m)`, `Fake` and `Script` exist and are not changed.

**Interfaces it takes:** `version(text) -> tuple of ints` (Task 2; `()` when the text has no version). **It gives** the parts below, appended to `PARTS` after the agents' parts, in this order. "`herdr` picked" means `"herdr" in a["multiplexers"]`, and so for `orca` and `herdr-core`. A detail shows the version only when there is one: `herdr TUI 0.9.5`, or `herdr TUI` when missing. A tool that is there but prints no version reads as `old`.

| key | title | when | done when | act |
|---|---|---|---|---|
| `herdr` | `Install the herdr TUI` | `herdr` picked | `version(m.run(["herdr", "--version"])[1]) >= (0, 9, 3)`; state `old` when herdr is there with a lower version; detail `herdr TUI <version>` | `installer(m, "https://herdr.dev/install.sh")` |
| `orca` | `Install Orca` | `orca` picked | `orca_bin(m)` is not `None`; detail `Orca` | below |
| `orca-service` | `Install Orca's service` | `orca` picked; needs `orca` | `m.exists(m.home/"Library/LaunchAgents/com.stablyai.orca.serve.plist")` (the label `orca serve service install` makes: `docs/muster/setup.md:173`, `docs/learnings.md:570`); detail `Orca's service` | `m.run([orca_bin(m), "serve", "service", "install"])[0] == 0` |
| `herdr-core` | `Install the Herdr desktop app` | `herdr-core` picked | `version(m.run(["hc", "--version"])[1]) >= (0, 1, 20)` and (`m.which("herdr-app")` or `/Applications/Herdr.app` exists or `m.home/"Applications/Herdr.app"` exists); `old` when `hc` is there with a lower version; detail `Herdr desktop app, hc <version>` | `installer(m, "https://releases.herdr.dev/app/install.sh")` |
| `terminal-browser` | `Install terminal-browser` | `herdr-core` picked | `m.which("terminal-browser")`; detail `terminal-browser` | `installer(m, "https://terminal-browser.sh/install")` |
| `fzf` | `Install fzf` | `herdr-core` picked | `m.which("fzf")`; detail `fzf` | below |
| `herdr-mods` | `Link the Herdr mods` | `herdr-core` picked; needs `herdr-core` | for both `forge` and `forge-show`: `m.readlink(<mods>/<mod>) == str(m.root/"herdr/mods"/<mod>)`, where `<mods>` is `Path(m.env("HERDR_APP_HOME") or m.home/".config/herdr-app")/"mods"`; detail `Herdr mods: forge, forge-show` | `m.run(["bash", str(m.root/"scripts/install-herdr-mod.sh")])[0] == 0` |

**Orca, act:**
0. When `/Applications/Orca.app` exists (an Orca the check did not recognise, perhaps running), copy nothing: print `Orca.app is already in /Applications; update it from Orca itself` and return false.
1. `name = "orca-macos-%s.dmg" % m.arch` (`arm64` or `x64`); `dmg = Path(m.tmp())/name`; `m.fetch("https://github.com/stablyai/orca/releases/latest/download/" + name, dmg)`. Failure returns false.
2. `mnt = Path(m.tmp())/"mnt"`; `m.run(["mkdir", "-p", str(mnt)])`; `m.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mnt), str(dmg)], timeout=300)`. Non-zero returns false.
3. `copied = m.run(["cp", "-R", str(mnt/"Orca.app"), "/Applications/"], timeout=300)[0] == 0`.
4. Always `m.run(["hdiutil", "detach", str(mnt)])`. Return `copied`.

**fzf, act:**
1. `dest = m.share/"fzf"`. When `dest` does not exist: `m.run(["git", "clone", "--depth", "1", "https://github.com/junegunn/fzf", str(dest)], timeout=300)`; non-zero returns false.
2. `m.run([str(dest/"install"), "--bin"], timeout=300)`; non-zero returns false. (`--bin` downloads the binary only and writes no shell files.)
3. Return `linked(m, "fzf", dest/"bin"/"fzf")`.

**Steps, test first:**

1. Add tests (an act test that must succeed first calls `fake.ok(...)` with each command prefix the act runs: `("mkdir",)`, `("hdiutil",)`, `("cp",)` for Orca; `("git", "clone")` and `("/h/.local/share/forge/fzf/install",)` for fzf): the `herdr` check is `old` for `herdr 0.9.2` and `done` for `herdr 0.9.3`; the `herdr-core` check is `missing` with `hc 0.1.23` and no app anywhere, `done` when `/h/Applications/Herdr.app` exists, `old` for `hc 0.1.19`; the Orca act with `arch="x64"` fetches `.../latest/download/orca-macos-x64.dmg`, and when the `cp` run returns 1 (with `hdiutil` returning 0) the act returns false and still ran `("hdiutil", "detach", ...)`; with `files["/Applications/Orca.app"]` set the act returns false and fetches nothing; the fzf act skips the clone when `/h/.local/share/forge/fzf` exists and links `/h/.local/bin/fzf`; the `herdr-mods` check is `missing` when the `forge` link points at another folder; `listing` for answers with only `herdr` picked holds none of the `orca*`, `herdr-core`, `terminal-browser`, `fzf`, `herdr-mods` parts.
2. Run it: the new tests fail.
3. Write the parts.
4. Run the test until it passes.

**Verify:** `python3 scripts/install.test.py`

## Task 4
**muster: the command, its settings, the three timers and the last check**

**Exists because:** without the `muster` command, its settings and its timers no run starts, moves on or is cleaned up; this was the whole gap on the machine the design describes.

**Model:** `sonnet`

**Files:** `scripts/install.py`, `scripts/install.test.py`. Read both first: `Machine`, `Part`, `PARTS`, `settings_path(m)`, `setting(m, name)`, `main`, `Fake` and `Script` exist; only `main` is changed, as step 4 says.

**Interfaces it gives:** `plist(label, args, env, extra) -> str`, used by nothing else but tested; `last_check(m, out) -> bool`; the parts below, appended to `PARTS` after the multiplexers' parts.

| key | title | when | done when | act |
|---|---|---|---|---|
| `muster` | `Install muster` | always | below; detail `muster command` | below |
| `muster-settings` | `Write muster's settings` | always; needs `muster`, `gh-signin` | `a["starts"]` is not `None`, and `m.run(["muster", "tick", "--dry-run"], timeout=180)[0] != 2`, and (`setting(m, "multiplexer") or "herdr"`) `== a["starts"]`, and (`setting(m, "agent_kind") or "claude"`) is in `a["agents"]`. The two `or` defaults are muster's own: `muster configure` writes no line for a setting left at its default. Detail `muster settings (<settings_path(m)>)` | below |
| `timers` | `Add the three timers` | always; needs `muster`, `muster-settings` (a timer with no settings only fills its log with refusals) | below; detail `Timers: tick, flush, cleanup` | below |

**muster, done when:** `m.which("muster")` and the install reads this checkout. To see which checkout: `code, out = m.run(["uv", "tool", "dir"])`; `py = Path(out.strip())/"hermes-muster"/"bin"/"python"`; `m.run([str(py), "-c", "from muster import config; print(config.PROMPTS)"])[1].strip() == str(m.root/"engine"/"prompts")` (the method of `scripts/check-engine-install.sh:16-18`). `muster` on the `PATH` but reading another folder is state `old`, detail `muster command (reads another checkout)`. **Act:** `m.run(["uv", "tool", "install", "--editable", str(m.root/"engine")] + (["--reinstall"] if m.which("muster") else []), timeout=600)[0] == 0`.

**muster-settings, act:** when (`setting(m, "multiplexer") or "herdr"`) is not `a["starts"]`, or (`setting(m, "agent_kind") or "claude"`) is not in `a["agents"]`, print `When it asks, pick multiplexer "<a["starts"]>" and agent_kind "<first of a["agents"]>".`; then return `m.hand(["muster", "configure"]) == 0`. (`muster configure` takes no flags, `engine/muster/cli.py:149`; it asks its own questions, shows the current values and writes the file.)

**timers:** three launchd agents, written as `scripts/install-home.sh:47-75` writes `com.forge.home`:

| label | arguments | every |
|---|---|---|
| `com.forge.muster-tick` | `<muster>`, `tick` | 60 s |
| `com.forge.muster-flush` | `<muster>`, `flush` | 60 s |
| `com.forge.muster-cleanup` | `<muster>`, `cleanup` | 300 s |

`<muster>` is `m.which("muster")` (an absolute path).

`plist(label, args, env, extra)` returns the XML text: the same header lines as `install-home.sh:53-55`, `Label`, `ProgramArguments` (one `<string>` per argument), `EnvironmentVariables` (one key and string per `env` item), then `extra` as given, then `</dict></plist>`. Every value passes through an escaper that replaces `&`, `<` and `>` (`&` first). For a timer: `env` is `PATH` (the script's own `os.environ["PATH"]`), `HOME` (`str(m.home)`) and `MUSTER_HOME` when `m.env("MUSTER_HOME")` is set; `extra` is `<key>StartInterval</key><integer>N</integer><key>RunAtLoad</key><false/><key>WorkingDirectory</key><string>HOMEDIR</string><key>StandardOutPath</key><string>LOG</string><key>StandardErrorPath</key><string>LOG</string>` with `N` the seconds of the table, `HOMEDIR` = `str(m.home)` (escaped), and `LOG` (escaped) = `m.home/"Library/Logs"/("forge-" + <label's last part, for example muster-tick> + ".log")`. The working folder is the home folder because muster's sandbox runtime refuses some writes when started elsewhere (`docs/learnings.md:722`).

**Done when:** a line of the output of `m.run(["crontab", "-l"])` that does not start with `#` (after leading spaces) contains `muster tick` (detail then `Timers: tick, flush, cleanup (in your crontab)`: a machine timed by cron gets no second set), or for all three labels `m.run(["launchctl", "print", "gui/%d/%s" % (m.uid, label)])[0] == 0` and the plist file exists at `m.home/"Library/LaunchAgents"/(label + ".plist")`.

**Act**, for each label: `m.write(<plist path>, plist(...))`; `m.run(["launchctl", "bootout", "gui/<uid>/<label>"])` (exit code ignored); up to 10 times: stop when `launchctl print gui/<uid>/<label>` exits non-zero, else `time.sleep(0.3)`; `m.run(["launchctl", "bootstrap", "gui/<uid>", <plist path>])`, and a non-zero exit returns false. Wrap the sleep in a module function `pause(seconds)` so the test replaces it.

**`last_check(m, out)`:** `code, text = m.run(["muster", "tick", "--dry-run"], timeout=180)`. `code == 0`: `out("Check: muster tick --dry-run ... ok")`, return true. `code == 1` (muster ran; a repository or an issue had a problem): `out("Check: muster tick --dry-run ... muster runs, with a problem to look at:")`, then `out(text)`, return true. Any other code: `out("Check: muster tick --dry-run ... failed")`, then `out(text)`, return false.

**Steps, test first:**

1. Add tests (for the `muster` check the test sets `runs[("uv", "tool", "dir")] = (0, "/t\n")` and `runs[("/t/hermes-muster/bin/python",)] = (0, <the path>)`): the `muster` check is `missing` with no `muster`, `old` when the python run prints `/other/engine/prompts`, `done` when it prints `/repo/engine/prompts`; the act adds `--reinstall` only when `muster` is on the `PATH`. The `muster-settings` check is `missing` when `tick --dry-run` returns 2; `missing` when it returns 0 but the file says `multiplexer = "herdr"` and the answer is `herdr-core`; `done` when it returns 1 (a repository failure is not a settings problem) with matching settings; `done` when the file has no `agent_kind` line and `claude` is picked; `done` when the file has no `multiplexer` line and the answer is `herdr`; `missing` when `a["starts"]` is `None`. `plist("a&b", ["/x/muster", "tick"], {"PATH": "/a:<b>"}, "")` contains `a&amp;b`, `<string>/x/muster</string>` and `/a:&lt;b&gt;`. The `timers` check is `done` when `crontab -l` prints `* * * * * muster tick`, and its detail ends `(in your crontab)`; not done when it prints only `# * * * * * muster tick`; `missing` when one of the three `launchctl print` runs returns 1. The `timers` act (with `pause` replaced by a function that does nothing, and `launchctl print` returning 1) writes three files under `/h/Library/LaunchAgents/`, the cleanup one holds `<integer>300</integer>`, each holds `<key>WorkingDirectory</key><string>/h</string>`, and three `("launchctl", "bootstrap", "gui/501", ...)` runs are recorded (the test sets `runs[("launchctl", "bootstrap")] = (0, "")`). `last_check` returns true for 0, true for 1 with the command's output printed, and false for 2.
2. Run it: the new tests fail.
3. Write the parts, `plist`, `pause` and `last_check`.
4. In `main`, after `work` (so never on the shortcut where every row was settled before the question): when `muster-settings` is not in the returned set, call `last_check(m, print)`; a false result adds the words `the last check` to the names printed in `Not finished: ...` and makes the return 1. Add a test with `PARTS` replaced by two stand-in parts, one done and one `missing` whose act makes it done (so `work` runs): with `runs[("muster", "tick", "--dry-run")] = (2, "no settings")`, `main` returns 1 and prints `the last check`; with `(1, "x: gh failed")`, `main` returns 0 and prints `x: gh failed`.
5. Run the test until it passes.

**Verify:** `python3 scripts/install.test.py`

## Task 5
**Web Home, the relay's adapters, the tailnet share and srt**

**Exists because:** web Home's Start work opens agents on the relay, which runs nothing without the adapter of each agent, and a Sandboxed run is refused without `srt`.

**Model:** `sonnet`

**Files:** `scripts/install.py`, `scripts/install.test.py`. Read both first: `Machine`, `Part`, `PARTS`, `linked(m, name, src)`, `Fake` and `Script` exist and are not changed.

**Interfaces it gives:** `ADAPTERS` and `SRT` constants (Task 6's test reads them); `npm_global(m, package, version, command) -> bool`; the parts below, appended to `PARTS` after `timers`.

```python
# The relay's adapter of each agent: (npm package, version, command). omp needs none (`omp --mode acp`).
ADAPTERS = {
    "claude": ("@agentclientprotocol/claude-agent-acp", "0.117.1", "claude-agent-acp"),
    "codex": ("@agentclientprotocol/codex-acp", "2.15.0", "codex-acp"),
    "pi": ("pi-acp", "0.0.36", "pi-acp"),
}
SRT = ("@anthropic-ai/sandbox-runtime", "0.0.83", "srt")
```

- `npm_has(m, package, version)`: `("%s@%s" % (package, version))` is in the output of `m.run(["npm", "ls", "-g", "--depth=0"])`.
- `npm_global(m, package, version, command)`: `m.run(["npm", "i", "-g", "%s@%s" % (package, version)], timeout=600)`; non-zero returns false. Then `prefix = m.run(["npm", "prefix", "-g"])[1].strip()`; when `m.bin/command` is not `Path(prefix)/"bin"/command`, `linked(m, command, Path(prefix)/"bin"/command)` (muster looks in `~/.local/bin`, not in npm's folder; `engine/muster/core.py:181-184`). Return true.
- `home_args(m)`: the strings of the `ProgramArguments` array of `m.home/"Library/LaunchAgents/com.forge.home.plist"`, or `[]` with no file. The file has a newline after `<array>` and after each string, so: take the text between `<key>ProgramArguments</key>` and the first `</array>` after it, then every `re.findall(r"<string>(.*?)</string>", that, re.S)`, each with `&lt;` and `&gt;` turned back first and `&amp;` last. `home_arg(m, flag)`: the string after `flag` in that list, or `None`.

| key | title | when | done when | act |
|---|---|---|---|---|
| `home` | `Install web Home` | `a["home"]`; needs `node` | `m.run(["launchctl", "print", "gui/%d/com.forge.home" % m.uid])[0] == 0`; detail when done `Web Home (port <home_arg(m, "--port") or 8801>, opens agents on <the relay when home_arg(m, "--multiplexer") is "relay", else the Herdr desktop app>)`, when missing `Web Home` | below |
| `adapter-<agent>` | `Install the relay's adapter for <name>` | `a["home"]` and the agent picked and the agent in `ADAPTERS`; needs `node` | `npm_has(...)`; detail `Relay adapter: <command> <version>` | `npm_global(m, *ADAPTERS[agent])` |
| `tailnet` | `Share web Home on the tailnet` | `a["home"]`; needs `home`; optional | below | below |
| `srt` | `Install srt` | `a["sandboxed"]`; needs `node` | `m.which("srt")`; detail `srt, for Sandboxed runs` | `npm_global(m, *SRT)` |

**home, act:** `args = ["bash", str(m.root/"scripts/install-home.sh"), "--multiplexer", "herdr-app" if "herdr-core" in a["multiplexers"] else "relay"]`. The act runs only for a web Home that is not loaded. It still keeps what an old plist file holds: `allow = home_arg(m, "--allow")` (kept, with no question); when that is `None` and `m.which("tailscale")`: `allow = ask.text("Tailscale login that may open web Home from your other devices (blank: this machine only)")`. A non-blank `allow` adds `["--allow", allow]`. An existing `--port` is kept with `["--port", <it>]`. Return `m.run(args, timeout=120)[0] == 0`. (`install-home.sh` writes the plist and loads it, and with `--allow` reads the tailnet name from `tailscale status`.)

**tailnet:** `port = int(home_arg(m, "--port") or 8801) + 1`.
- With no `tailscale` on the `PATH`: state `cannot`, detail `Web Home on the tailnet: the tailscale command is not on the PATH (https://tailscale.com/download). Web Home still runs on this machine.`
- Else, with `home_arg(m, "--allow")` being `None` (no plist yet, or one with no `--allow`): state `cannot`, detail `Web Home on the tailnet: web Home is set for this machine only`.
- Done when the output of `m.run(["tailscale", "serve", "status"])` contains `":%d" % port`; detail `Web Home on the tailnet (port <port>)`. Else `missing`, same detail.
- Act: `m.run(["tailscale", "serve", "--bg", "--https=%d" % port, "http://127.0.0.1:%d" % port])[0] == 0` (the command `install-home.sh:79` prints).

**Steps, test first:**

1. Add tests (the plist text in these tests is written as `scripts/install-home.sh:52-71` writes it, one `<string>` per line): `home_args` on a plist text holding `--port`, `8801`, `--multiplexer`, `relay`, `--allow`, `a&amp;b@example.com` returns those strings with `a&b@example.com`; the `home` act with `herdr-core` picked and that plist runs `install-home.sh` with `--multiplexer herdr-app --allow a&b@example.com --port 8801` and asks nothing; with no plist and `tailscale` in `bins` it asks once, and a blank answer adds no `--allow`; with no plist and no `tailscale` it asks nothing. `listing` with `home` true and agents `claude` and `omp` holds `adapter-claude` and no `adapter-omp`; with `home` false it holds no `home`, `adapter-*` or `tailnet` part. `npm_global` links `/h/.local/bin/pi-acp` to `<prefix>/bin/pi-acp` when `npm prefix -g` prints `/h/.local/share/forge/node`, and returns false without linking when `npm i` returns 1. The `home` detail of a loaded web Home whose plist says `--multiplexer relay` ends `opens agents on the relay)`, and the row is `done` even when `herdr-core` is picked. The `tailnet` check is `cannot` with no `tailscale`, `cannot` when the plist has no `--allow`, `done` when `serve status` prints a line holding `:8802`, and `missing` when it prints only a line without a port. With the `tailnet` part `cannot` and every other part done, `main` returns 0 and asks no `Do these` question. The `srt` part is in `listing` only when `a["sandboxed"]`.
2. Run it: the new tests fail.
3. Write the constants, helpers and parts.
4. Run the test until it passes.

**Verify:** `python3 scripts/install.test.py`

## Task 6
**Three whole machines, the versions held to the manual, the manuals and CI**

**Exists because:** each earlier test proves one part alone; nothing yet proves the parts in order on a bare machine, nothing keeps the adapter versions in step with the manual, and nobody can find the script.

**Model:** `sonnet`

**Files:** `scripts/install.test.py`, `README.md`, `docs/muster/setup.md`, `AGENTS.md`, `.github/workflows/ci.yml`. `scripts/install.py` only if a whole-machine test finds a defect in it.

**Steps, test first:**

1. Add to `scripts/install.test.py`:
   - A helper `effects_for(fake, multiplexer, agent)` that fills `fake.effects` and `fake.runs` so each command the script runs changes the fake as the real one would. `Fake` itself is not changed: its `run` and `hand` already call effects (Task 1). First `fake.ok(("mkdir",), ("rm",), ("tar",), ("mv",), ("unzip",), ("hdiutil",), ("git", "clone"), ("launchctl", "bootout"))`, set `runs[("curl", "-sI")] = (0, "https://github.com/cli/cli/releases/tag/v2.107.0")`, `runs[("npm", "prefix", "-g")] = (0, "/h/.local/share/forge/node\n")`, `runs[("uv", "tool", "dir")] = (0, "/t\n")`, and put in `files` the node `index.json`, the node and gh sums files under `/tmp/t/` with `sums` entries that match them (as Task 2's tests do). Then one effect per row (each also sets its own `runs` entry to `(0, "")` unless the row says otherwise):

     | command prefix | effect |
     |---|---|
     | `("sh", "/tmp/t/install.sh")` (a hand) | by `fake.fetched`: `https://claude.ai/install.sh` adds `claude` to `bins`; `https://chatgpt.com/codex/install.sh` adds `codex`; `https://pi.dev/install.sh` adds `pi`; `https://omp.sh/install` adds `omp`; `https://herdr.dev/install.sh` adds `herdr` and sets `runs[("herdr", "--version")] = (0, "herdr 0.9.5")`; `https://releases.herdr.dev/app/install.sh` adds `hc` and `herdr-app` and sets `runs[("hc", "--version")] = (0, "hc 0.1.23")`; `https://terminal-browser.sh/install` adds `terminal-browser`. (Seven links: uv's is run by `install.sh`, not by `install.py`.) |
     | the node act's `("mv",)` and gh's | nothing more: `Fake.link` puts `node`, `npm`, `npx`, `gh` in `bins`. Also set `runs[("node", "--version")] = (0, "v26.15.0")` from the start. |
     | `("gh", "auth", "login")`, `("claude", "auth", "login")`, `("codex", "login")`, `("omp", "login")`, `("pi", "auth", "login")` (hands) | set `runs[("gh", "auth", "status")]`, `runs[("claude", "auth", "status")]`, `runs[("codex", "login", "status")]` to `(0, "")`; `runs[("omp", "auth", "export")]` to `(0, '{"credentials": [{"provider": "x"}]}')`; `files["/h/.pi/agent/auth.json"]` to `'{"x": {}}'` |
     | `("claude", "plugin", "install")`, `("claude", "plugin", "update")` | `runs[("claude", "plugin", "list")] = (0, "  ❯ forge@forge\n    Version: e83191e6aaaa\n\n")`; and from the start `runs[("git", "ls-remote")] = (0, "e83191e6aaaa" + "0" * 28 + "\trefs/heads/production\n")` |
     | `("codex", "plugin", "add")` | `runs[("codex", "plugin", "list")] = (0, "forge@forge  installed, enabled\n")` |
     | `("omp", "plugin", "install")` | `runs[("omp", "plugin", "list")] = (0, '{"marketplace": [{"id": "forge@forge"}]}')` |
     | `("pi", "install")` | `files["/h/.pi/agent/settings.json"] = '{"packages": ["git:github.com/jasonrr/forge"]}'` |
     | `("cp", "-R")` | `files["/Applications/Orca.app/Contents/Resources/bin/orca"] = ""` |
     | `("/Applications/Orca.app/Contents/Resources/bin/orca", "serve", "service", "install")` | `files["/h/Library/LaunchAgents/com.stablyai.orca.serve.plist"] = ""` |
     | `("/h/.local/share/forge/fzf/install",)` | nothing more (`Fake.link` adds `fzf`) |
     | `("bash", "/repo/scripts/install-herdr-mod.sh")` | `links["/h/.config/herdr-app/mods/forge"] = "/repo/herdr/mods/forge"` and the same for `forge-show` |
     | `("uv", "tool", "install")` | adds `muster` to `bins`; `runs[("/t/hermes-muster/bin/python",)] = (0, "/repo/engine/prompts\n")`; `runs[("muster", "tick", "--dry-run")] = (2, "muster: no settings file")` |
     | `("muster", "configure")` (a hand) | `files["/h/.muster/config.toml"] = 'multiplexer = "%s"\nagent_kind = "%s"\n' % (multiplexer, agent)`; `runs[("muster", "tick", "--dry-run")] = (0, "")` |
     | `("launchctl", "bootstrap")` | `label` is the file name of `argv[-1]` without `.plist`; `runs[("launchctl", "print", "gui/501/" + label)] = (0, "")` |
     | `("bash", "/repo/scripts/install-home.sh")` | writes `files["/h/Library/LaunchAgents/com.forge.home.plist"]` in the shape of `scripts/install-home.sh:52-71` with `ProgramArguments` = `/bin/node`, `/repo/home/server.js`, `--port`, the given port or `8801`, then `--multiplexer` and `--allow` with their values as given in `argv`; `runs[("launchctl", "print", "gui/501/com.forge.home")] = (0, "")` |
     | `("npm", "i", "-g")` | appends `argv[-1]` and a newline to the output of `runs[("npm", "ls", "-g")]` (start it as `(0, "")`) |
     | `("tailscale", "serve", "--bg")` | `runs[("tailscale", "serve", "status")] = (0, "https://m.example.ts.net:8802 (tailnet only)\n")` |

     From the start `pause` is replaced by a function that does nothing, and `runs[("crontab", "-l")]` is left unset (exit 1: no crontab).
   - Scripted answers are one queue in the order asked: agents, multiplexers, "Which one starts new work?" (only when two or more multiplexers are picked), web Home, Sandboxed runs, "Do these N things now?", and then each `ask.text` of an act in run order (pi's provider in `pi-signin`; the allowed login in `home`).
   - **Bare machine:** a `Fake` with only `git`, `curl`, `uv`, `tar`, `unzip` and `tailscale` in `bins`; answers: agents `claude` and `omp`, multiplexers `herdr-core` and `orca`, starts `herdr-core`, web Home yes with allow `me@example.com`, Sandboxed yes, then yes to "Do these N things now?". Assert `main` returns 0, the last line printed is `Forge is fully running. Restart Claude Code, or run /reload-plugins.`, and that the index in `fake.calls` of the first call matching each of these rises down the list (a `fetch` is matched by its whole URL, a `run` or `hand` by an argv prefix): fetch `https://nodejs.org/dist/index.json`; run `("curl", "-sI")`; hand `("gh", "auth", "login")`; fetch `https://claude.ai/install.sh`; hand `("claude", "auth", "login")`; run `("claude", "plugin", "install")`; fetch `https://omp.sh/install`; fetch `https://github.com/stablyai/orca/releases/latest/download/orca-macos-arm64.dmg`; run `("/Applications/Orca.app/Contents/Resources/bin/orca", "serve", "service", "install")`; fetch `https://releases.herdr.dev/app/install.sh`; run `("bash", "/repo/scripts/install-herdr-mod.sh")`; run `("uv", "tool", "install")`; hand `("muster", "configure")`; run `("launchctl", "bootstrap")`; run `("bash", "/repo/scripts/install-home.sh")`; run `("npm", "i", "-g", "@agentclientprotocol/claude-agent-acp@0.117.1")`; run `("tailscale", "serve", "--bg")`; run `("npm", "i", "-g", "@anthropic-ai/sandbox-runtime@0.0.83")`. Assert no call has an element containing `codex`, `pi-acp` or `herdr.dev/install.sh`.
   - **The Mac of the design (2026-12-14):** a `Fake` with every tool, agent and multiplexer present and signed in, plugins in all four with Claude Code's `old`, the mods linked, web Home loaded with `--port 8801 --multiplexer relay --allow me@example.com`, and no `muster`, no settings file, no timers, no adapters, no `srt`, `serve status` without port 8802. Answers: agents `claude` and `codex`, multiplexer `herdr-core`, web Home yes, Sandboxed no. Assert the rows of `listing` that are not `done` have details that start with exactly these, in this order: `Forge plugin in Claude Code` (state `old`), `muster command`, `muster settings`, `Timers`, `Relay adapter: claude-agent-acp`, `Relay adapter: codex-acp`, `Web Home on the tailnet`; that the web Home row is `done` and its detail ends `opens agents on the relay)`; that the question asked is `Do these 7 things now?`; and that `main` returns 0.
   - **Complete machine:** every part done. Assert `main` returns 0, prints `Forge is fully running.`, asks no "Do these" question and records no `hand` call. Assert `main(["--check"])` on it returns 0, and on the bare machine returns 1 and asks nothing.
   - **A failure does not stop the rest:** the bare machine with the Orca link in `fake.broken`. Assert `main` returns 1, the output holds `Install Orca ... failed` and `Install Orca's service ... skipped: needs Install Orca`, and `uv tool install` still ran.
   - **Versions held to the manual and to the relay:** read `docs/muster/setup.md` (path from the test file's folder: `../docs/muster/setup.md`) and assert it contains `npm i -g <package>@<version>` for each entry of `install.ADAPTERS` and `npm install -g <package>@<version>` for `install.SRT`. Read `../engine/muster/relay.py` as text (a read, not an import), take the dict literal after `PINNED = ` on its line with `ast.literal_eval`, and assert it equals `{command: version}` of `install.ADAPTERS`.
2. Run it. Fix in `scripts/install.py` only what these tests prove wrong, and say in the commit message what that was.
3. `README.md`: at the top of `## Install`, before the per-agent commands, add:

   ```markdown
   On a Mac, one command installs everything forge and muster need, for the agents and multiplexers you pick, and can be run again at any time to see what is missing:

       bash scripts/install.sh

   It asks which agents (Claude Code, Codex, pi, omp) and multiplexers (the Herdr desktop app, the herdr TUI, Orca) you use, whether you want web Home and Sandboxed runs, shows what is done and what is missing, and does the rest after one yes. `bash scripts/install.sh --check` only shows the list. It uses each tool's own installer and no package manager. The steps below are the same work by hand.
   ```
4. `docs/muster/setup.md`: under `## Standalone`, before step 1, add: ``On a Mac, `bash scripts/install.sh` from a checkout does every step below and installs what is missing (see the [README](../../README.md#install)). The steps are the same work by hand.``
5. `AGENTS.md`: in the line that starts `- Engine rules are`, after ``Script tests: `bash scripts/test-engine.test.sh`, `bash scripts/publish.test.sh`, `bash scripts/install-herdr-mod.test.sh` `` add ``, `python3 scripts/install.test.py` ``. Add one bullet after the `- Web Home:` bullet:

   ```markdown
   - Install script: `scripts/install.sh` installs uv when missing and runs `scripts/install.py` (a uv script; `questionary` is its one package), which installs everything forge and muster need on a Mac for the picked agents and multiplexers (design `docs/decisions/2026-12-14-install-script.md`). It is forge-side: it imports nothing from `engine/` and runs every part as a command. `class Machine` is its one seam to the machine, and `scripts/install.test.py` (plain `python3`, standard library, Python 3.9 syntax, no questionary) passes a stand-in for it. Its adapter and `srt` versions are constants that the test holds equal to `docs/muster/setup.md`: change both together, with `PINNED` in `engine/muster/relay.py`. A new tool to install is a new `Part` in `PARTS`, in run order.
   ```
6. `.github/workflows/ci.yml`: in the `forge` job, after the line `- run: bash scripts/install-herdr-mod.test.sh`, add `- run: python3 scripts/install.test.py` with the same indentation.
7. Run `python3 scripts/install.test.py` and `bash hooks/glossary.test.sh`; both must pass. If the glossary test names a word in a file this plan made, reword it (the header of this plan lists the words).

**Verify:** `python3 scripts/install.test.py && bash hooks/glossary.test.sh`

## Not in this plan

- Running the script for real on Jason's Mac. That is the acceptance after the merge, by him: the build never installs anything on the machine it runs on. The coder runs only `python3 scripts/install.test.py`, `bash -n scripts/install.sh` and `uv run --script scripts/install.py --check` (which only reads).
- Linux, an uninstall, a `muster setup` command, installing Tailscale, Homebrew, a node version manager, Hermes (the design's cuts).

# Web Home: tmux, Orca and the Herdr TUI (PR 2 of 3)

Goal: Web Home lists, shows and starts agents in tmux, Orca and the Herdr TUI, each through a file of its own.

**Design:** `docs/decisions/2026-12-25-web-home-rex-adapter.md`

Branch: `feat/web-home-terminal-adapters`. This plan is only the section "PR 2: tmux, Orca and the Herdr TUI". PR 3 (other machines) is built at the same time on `feat/web-home-other-machines` and changes some of the same files under `home/`: keep a change to a shared file small, and build nothing of it.

Whole feature: `nice -n 10 node --test home/*.test.js && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash scripts/test-engine.sh tests/test_cli.py tests/test_track.py`

Every agent of this work gets this paragraph in its brief: This machine must stay responsive: run one heavy command at a time (test suites, home/layout-check.mjs, headless Chrome), with nice -n 10, and close every Chrome you start. Before a heavy command, check that the other run has none going, and wait if it has.

Rules for every task:

- Never act on the person's own terminals. tmux: only a server in a scratch `TMUX_TMPDIR`. Orca: only commands that read. Herdr TUI: only a named session, as task 6 says.
- Nothing types into an agent's terminal. The one typed line is Orca's start line, into a new terminal (`multiplexers/orca.md`).
- Read `home/AGENTS.md` and `home/docs/server-and-safety.md` before a change under `home/`. Remove no control of the lock.
- Check each flag of `tmux`, `orca` or `herdr` against its `--help` (tmux: `man tmux`).

Facts, checked on 2026-12-25 (tmux 3.8a, Orca 1.4.316, herdr 0.9.5):

- Open question 3. Orca: `orca terminal switch --terminal <handle>` (`terminal focus` is its alias) asks an Orca window to show the terminal. Herdr TUI: `herdr agent focus <pane id or agent name>`. tmux: `switch-client -c <client> -t <pane id>` changes session, window and pane. From `--help` and `man tmux`; not run on the person's terminals.
- `herdr agent list` with no server exits 1 with `{"error":{"code":"server_not_running",…}}` and starts none. `tmux -N` starts none.
- `orca terminal list` rows hold `handle, tabId, leafId, worktreePath, executionHostId, connected, orphaned`. `orca worktree ps` rows hold `agents[]` with `paneKey` (`<tabId>:<leafId>`), `agentType`, `state`. Each takes 0.1 to 0.2 s. `--environment local` keeps a call on this machine's Orca.
- tmux has no status for an agent, and herdr can answer `unknown`.
- None of the three has a command that streams changes, so all three are `polled`.
- The `plain` rows that pass in `engine/tests/contract/launch/gate.json`: orca codex, pi, omp; herdr pi, omp; tmux and rex all four.

Followed: `docs/decisions/2026-12-25-build-the-rex-multiplexer-adapter.md`, `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, and in `docs/learnings/` "a list that failed is not empty", "never replay an uncertain launch", "compare identity before an action", "put the rule in one helper".

## Task 1
**One shared file for what the terminal files have in common, and a slow program holds up no other**

**Exists because:** `home/rex.js` holds the start line, the track lookup and the helper calls that three more files need, and copies drift. `poll()` in `home/adapter.js` reads all polled files as one read, so an Orca that hangs would stop the Rex rows from changing.

**Model:** sonnet

**Files:** new `home/terminal.js`, new `home/terminal.test.js`, `home/rex.js`, `home/adapter.js`, `home/adapter.test.js`. `home/rex.test.js` must pass unchanged, except for a test of the new field `where`.

**Interfaces given** (`home/terminal.js`):

```js
// What the terminal files share: the kinds each program is proven to start, the start line, an agent's track, and the file of a program that has a helper.
import { fileURLToPath } from "node:url";
import { agentKinds } from "./herdr-app.js";

const START = fileURLToPath(new URL("../multiplexers/codex-start.sh", import.meta.url)); // a Codex with an app-server of its own
// The kinds whose plain row passes in engine/tests/contract/launch/gate.json (terminal.test.js holds both equal). Without it Start offers a kind nobody saw start there.
export const PROVEN = { tmux: ["claude", "codex", "pi", "omp"], rex: ["claude", "codex", "pi", "omp"], orca: ["codex", "pi", "omp"], herdr: ["pi", "omp"] };
export const kindOf = (argv) => argv[0]?.split("/").pop();
const notProven = (name) => `${name} is not proven there. Pick another agent or another place.`;

// The kinds of this machine; one that is installed and not proven in that program counts as not installed there, with why.
export async function kindsIn(mux, exec, env) {
  return (await agentKinds(exec, env))?.map((k) => (!k.installed || PROVEN[mux].includes(k.key) ? k : { ...k, installed: false, why: notProven(k.name) })) ?? null;
}
// Before anything is made. A caller with no list of kinds falls back to Claude, so the list alone is no gate.
export function mustStart(mux, argv, label) {
  const kind = kindOf(argv);
  if (!PROVEN[mux].includes(kind)) throw new Error(`${label} starts only ${PROVEN[mux].join(", ").replace(/, ([^,]*)$/, " and $1")}.`);
  return kind;
}
// A terminal gets its server's environment, so an agent that may ask has FORGE_NEVER_ASK taken out.
export const startLine = ({ argv, task, mode }) => ["env", ...(mode ? ["FORGE_NEVER_ASK=1"] : ["-u", "FORGE_NEVER_ASK"]), ...(kindOf(argv) === "codex" ? ["sh", START] : []), ...argv, ...(typeof task === "string" && task !== "" ? ["--", task] : [])];
// The worktree that muster bound to this terminal, or "". pid: the agent's process, when the file knows it.
export async function trackOf(exec, mux, { address, kind, pid }) {
  try {
    const r = await exec("muster", ["track", "--resolve", "--multiplexer", mux, "--pane", address, "--agent", kind, ...(pid ? ["--reporter", String(pid)] : [])]);
    return r.code === 0 ? r.stdout.trim() : "";
  } catch { return ""; } // no muster
}
// { address, kind, cwd, status, pid? } of a program → the rows of look().
// ponytail: one muster call per agent per read, all at once; one call for all bindings if it gets slow
export async function rowsOf(exec, mux, list) {
  const tracks = await Promise.all(list.map((a) => trackOf(exec, mux, a)));
  return list.map((a, i) => ({ address: a.address, status: a.status, key: a.kind, cwd: a.cwd, ...(tracks[i] ? { track: tracks[i] } : {}) }));
}
export const unsure = (label) => Object.assign(new Error(`${label} did not confirm the start. Look in ${label} before you start it again.`), { uncertain: true });
```

and `helperMux({ name, label, helper, where }, exec, env)`: the body `rexMux` has today (`look`, `kinds`, `open`, `focus`), for a program whose rules are in `multiplexers/<helper>` with the commands `list`, `launch` and `focus`. It returns a multiplexer file: `name`, `place: "terminal"`, `off: "<label> does not answer on this machine."`, `where` (such as `"a Rex block"`), `says: "Opens in <where> on your Mac. Has your tools and logins. You can also chat with it here."`, `polled: true`, the four functions, and `events` giving null. It exposes `isUp()` for `rexMux`. `rexMux(exec, env)` is `helperMux` with its own `events` (and the noise filter, which stays in `rex.js`).

**Steps, test first:**

1. `home/terminal.test.js`: for each key of `PROVEN`, the list equals the kinds in `engine/tests/contract/launch/gate.json` under that key whose `plain.result` is `"pass"` (sorted); `kindsIn("orca", …)` with all four installed gives Claude `installed: false` and the `why` sentence, and a kind that is not installed gets no `why`; `mustStart("herdr", ["codex"], "Herdr")` throws `Herdr starts only pi and omp.`; `startLine` with and without a mode, for a Codex, and with a task that starts with `-`; `trackOf` leaves out `--reporter` with no pid.
2. Move the code. Keep the sentence `Rex starts only claude, codex, pi and omp.` and every command line that `home/rex.test.js` asserts.
3. `home/adapter.test.js`, failing first: two polled files, the first one's second `look()` never settles; `await A.poll()` twice still gives the second file's new status, within `wait`, and the first file is not read twice at once. A page's `look()` in that state also ends within `wait`.
4. In `home/adapter.js` make `read` work on one file and keep the running read and "was read once" for each file name:

```js
  const read = async (m) => {
    const now = await m.look().catch(() => null);
    if (now?.agents) kept.set(m.name, now.agents); // a list that could not be read keeps the last one
    up.set(m.name, !!now?.up);
    dirs.set(m.name, now?.folders ?? []);
    if (now?.relays) relays = now.relays;
  };
  const polling = new Map(), polled = new Set(); // by file name: the read that runs, and the files that were read once
  const pollOne = (m) => {
    if (!polling.has(m.name)) polling.set(m.name, read(m).finally(() => { polling.delete(m.name); polled.add(m.name); }));
    if (!polled.has(m.name)) return polling.get(m.name);
    let timer;
    return Promise.race([polling.get(m.name), new Promise((r) => { timer = setTimeout(r, wait); })]).finally(() => clearTimeout(timer));
  };
  const poll = async () => { await Promise.all(muxes.filter((m) => m.polled).map(pollOne)); };
  const look = async () => { await Promise.all([...muxes.filter((m) => !m.polled).map(read), poll()]); };
```

   Keep the reasons that the comments there give now: a polled file is never read twice at once, and a page waits `wait` ms at most for one that hangs.

**Verify:** `node --test home/terminal.test.js home/rex.test.js home/adapter.test.js home/watch.test.js home/herdr-app.test.js`

## Task 2
**An agent whose status nobody knows, and a kind that is not proven, in the rows and in Start**

**Exists because:** tmux tells no status. Shown as idle, a working agent's row would offer "Review" or "Resume", and that tap starts a second agent in the same worktree; it would also never offer Open agent. And the design wants a kind that is not proven shown, off, with that reason, while Start today leaves out a kind that no place can start.

**Model:** sonnet

**Files:** `home/model.js`, `home/server.js`, `home/model.test.js`, `home/row-action.test.js`, `home/start.test.js`, `home/server.test.js`. Read `home/docs/lists.md` first. Keep the change to `home/server.js` small: another branch changes it too.

**Interfaces taken:** an agent row can have `status: "unknown"`. A kind from `kinds()` can have `installed: false` with `why` (a sentence).

**Steps, test first:**

1. `home/model.js`: `lead` picks blocked, then working, then `unknown`, then the first. `nextStep` gives the focus step (Open agent, `address`, `mux`) for `unknown` too, also on a merged track (an agent is still open there). Where the status is a word for a person (`reason`, `chip` and the row text `agent ${a.status}`), `unknown` reads `open`. Groups do not change: an unknown agent is not work and asks nothing. Tests: a track with one unknown agent has the Open agent step and never "Start", "Plan", "Build", "Resume" or "Review"; an idle and an unknown agent on one track: the step goes to the unknown one; a blocked one still wins; the words.
2. `atWork` in `home/server.js` (a second tap after a minute) counts `unknown` as at work: nobody can say it stopped. Test beside the one that has the clock at 61 s.
3. Start. `openerOf` also gives `unproven`: the kinds of that place with a `why`. For the server's own place they come from `core.agentList(null)`, else from `A.kindsOf(how)`. `placesOf` lists, for each of the two places, `sand.kinds` and then every kind in an `unproven` list that is not in it; a kind this place cannot start has `off`: its `why` when this place gave one, else `notHere(how, name)`. The Sandboxed place does not change. `POST /start` with such a kind is refused with the same sentence as `GET /api/start` gave, field `kind`, and opens nothing. Tests: Terminal with Claude unproven and In Forge with Claude installed; Claude unproven and in no other place: it is still shown, off; the refusal.
4. A place that is up and can start none of the installed kinds, because each is unproven (Orca or the Herdr TUI with only Claude). Add to `home/model.js`: `export const NONE_PROVEN = "No agent on this machine is proven to start there. Pick another place in Start work.";`. `openerOf` gives it as the place's `off` when `kinds` is empty and `unproven` is not (else `NO_KIND`, as now), so `POST /start` refuses with that sentence. The row buttons follow the same rule: today `rowActs` passes `up: A.up()`, so a tap would fall back to Claude (`?? CLAUDE` in `home/load.js`) and always fail. Make one function in `home/server.js` that gives why the server's own place can open no agent now, or null: its `off` when it is down, `NONE_PROVEN` when its known list has unproven kinds and no installed one, else null. `rowActs`, `POST /next` and Pause use it where they use `A.up()` and the place's `off` today (`grep -n "A.up()" home/server.js`). "Remove worktree" opens no agent, so an empty track keeps it, live, also beside a step that is off, and `POST /next` runs it then: `removeAct` draws it today only beside a live step. A row never falls back to another place: the button is off with the reason. A list that is not known yet changes nothing. When some kind can start there, a row's button starts one of those, as it does today for a kind that is not installed. Tests: `GET /api/home` with only Claude, unproven, draws the row's step off with that sentence; `POST /next` is refused and `openAgent` is not called; an empty track there still offers Remove worktree and its POST runs; Open agent of a row stays live.

**Verify:** `node --test home/model.test.js home/row-action.test.js home/start.test.js home/server.test.js home/api.test.js home/states.test.js`

## Task 3
**The forge tmux helper gets `list`, `launch` and `focus`**

**Exists because:** every tmux ownership rule is in `multiplexers/tmux.py`, but its starts need a dispatcher or start a server of their own, and it can neither list nor show an agent. Without these commands `home/tmux.js` would copy the rules.

**Model:** sonnet

**Files:** `multiplexers/tmux.py`, `multiplexers/tmux_test.py`, `multiplexers/rex.py` (it takes the moved functions back by name). Read `multiplexers/AGENTS.md` first. Follow `agents`, `start`, `focus` and `main` of `multiplexers/rex.py`. Never touch the person's tmux server: a live test sets `TMUX_TMPDIR` to a scratch folder with a short path under `/tmp`, takes `TMUX` out of the environment, and ends that server in `finally`.

**Interfaces given** (`python3 multiplexers/tmux.py …`):

- `list`: one JSON line, exit 0: `{"up":true,"agents":[{"address":"tmux:<row>","kind":"pi","cwd":"/abs","status":"unknown","pid":123}]}`. `<row>` is compact JSON (`separators=(',', ':')`) with the keys in the order `observe` gives them (`socket, server_pid, server_started, pane_id, pid, started`), because muster keys a binding by that exact text. Listed: each live pane whose own program is exactly one of the four kinds (`program_is`). A shell with an agent typed into it is not listed, as in Rex. `status` is always `unknown`: tmux has none. No server, or no `tmux` command: `{"up":false,"agents":[]}`, exit 0. Any other failure: exit 1, one line on stderr, nothing on stdout. A pane that ends during the walk is left out; a server that changed during the walk is a failure.
- `launch CWD KIND ARGV_JSON` (three arguments; the old `launch` has five and stays): a new detached session on the running server whose pane's own program is that command line. Prints `tmux:<row>`, exit 0. Exit 1: refused before anything was made (bad kind, folder or JSON, no server, too long). Exit 2: the pane may be running; never tried again.
- `focus ADDRESS KIND`: exit 0, or 1 with one line of why.

**Steps, test first:**

1. Move `processes`, `within` and `program_is` from `rex.py` to `tmux.py` and leave `processes = tmux.processes` and so on in `rex.py`, so `rex_test.py` passes unchanged. Leave `owned` in both files as it is.
2. The read: one command, with no `-S`, so tmux itself picks the server (`TMUX`, else the default socket):

```python
PANES = '\t'.join(('#{socket_path}', '#{pid}', '#{pane_id}', '#{pane_pid}', '#{pane_dead}', '#{pane_current_path}'))

def panes():
    """The panes of the server that tmux itself picks, each once; None when no server runs. Never starts one (-N)."""
    try:  # -u: with no UTF-8 locale (Home under launchd) tmux writes _ for each other letter of a path
        done = subprocess.run(['tmux', '-u', '-N', '-f', '/dev/null', 'list-panes', '-a', '-F', PANES],
                              capture_output=True, encoding='utf-8', errors='replace', timeout=10)
    except FileNotFoundError:
        return None
    if done.returncode:
        if re.search(r'no server running|No such file or directory|Connection refused', done.stderr):
            return None
        raise ValueError('pane list')
    rows = {}
    for line in done.stdout.split('\n'):
        if line:
            socket, server, pane, pid, dead, cwd = line.split('\t', 5)
            if dead == '0':
                rows[pane] = (socket, int(server), pane, int(pid), cwd)  # a window linked into two sessions lists twice
    return list(rows.values())
```

   The socket text must be the one `$TMUX` has in a pane of that server (the live test compares them), or no binding is found.
3. `launch`: give the body of today's `launch` a parameter for the ready-made command line, one for the test it waits for, and one for `-e PATH=<the caller's PATH>` on `new-session`; do not copy it. The new command passes `selected` (from `select_server` of the socket the read gave), so a server that went away is not started again, and waits for `program_is` and an unchanged `observe`, not for `owned` (a Claude with an MCP server child never passes `owned`). A native text over 15,000 bytes is refused before anything is made (exit 1) with `tmux: the task is too long to start in tmux` (tmux refuses a command over 16,384 bytes). Measure the whole native text that goes to `if-shell`, with the `-e PATH=…` in it, not the task alone. The wait goes by the kind, 35 s for a codex and 5 s for the others: the command line starts with `env`, so today's test `args[0] == 'sh'` would give a Codex 5 s. Today's callers keep their behaviour and their exit codes.
4. `focus`: `observe` gives the same row and `program_is` holds, else `tmux: identity changed`. Then `list-clients -F '#{client_control_mode}\t#{client_activity}\t#{client_name}'`, leave out control clients, take the one with the latest activity and run `switch-client -c <name> -t <pane id>`. No client: `tmux: no terminal shows this tmux server now; run: tmux attach`.
5. Tests with fakes for each sentence above, among them: a codex line that starts with `env` and shows its kind only after 8 s (a fake clock) is confirmed; a PATH of 4,500 bytes with a task of 11,990 bytes exits 1 and runs no `new-session`. Then one live class (skipped with no `tmux`), with a fake `pi` that is a link to `/bin/sleep` as `rex_test.py` has: `launch` in a folder with a non-ASCII name, `list` holds exactly that pane with its folder, also with `LC_ALL=C`; its socket equals the first field of `$TMUX` in a pane; `focus` with no client says so; with a client attached through a `pty` (`pty.fork`, `tmux attach`), `focus` of a pane in another session changes what `list-clients -F '#{pane_id}'` gives; `list` after `kill-server` gives `up` false and starts nothing.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 4
**`muster track --resolve` answers for a caller that knows no process**

**Exists because:** an agent that moved into a worktree is on that track only by its binding, and the command needs `--reporter`, a pid. Orca and the Herdr TUI list agents with no pid, so without this their rows would stay on the folder where the terminal started.

**Model:** sonnet

**Files:** `engine/muster/track.py` (the `args.resolve` branch near L1426), `engine/tests/test_cli.py`, `engine/tests/test_track.py`. Read `engine/AGENTS.md` first.

**Interface given:** `muster track --resolve --multiplexer <m> --pane <p> --agent <k>` with no `--reporter` first looks for the binding file (`binding_path`): none is exit 1 at once, with no owner lookup, because Home asks for each agent every 5 s and most have no binding. With a file it looks the owner up with `multiplexers.get(m).track_owner(p, k)` (its `reporter` is already optional) and passes it as `owner` to `resolve_binding`. No owner found, or a lookup that raises: exit 2, and with no reporter nothing is written to the log (it would grow by a line each 5 s). Nothing else changes: `--bind` and `--release` with no reporter are still refused, and so is a hook event with none (`native_owner` stays strict). An unknown or missing multiplexer, pane or agent gives exit 2: check these first, before the binding file.

**Steps, test first:** a resolve with no reporter and no binding exits 1 and calls no `track_owner`; one whose lookup raises exits 2 and logs nothing; `--multiplexer nope` with no reporter exits 2; a resolve with no reporter finds the binding of the same owner, and exits 1 when another process owns the terminal now; `--bind` with no reporter still exits 2; a resolve with a reporter is unchanged. Then the change, and `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_cli.py tests/test_track.py`

## Task 5
**`home/tmux.js` and `home/orca.js`**

**Exists because:** Home has no file that lists, opens or starts an agent in tmux or Orca.

**Model:** sonnet

**Files:** new `home/tmux.js`, `home/tmux.test.js`, `home/orca.js`, `home/orca.test.js`. Follow `home/rex.js` and the `fx` fake in `home/rex.test.js`. Take `helperMux`, `kindsIn`, `mustStart`, `startLine`, `rowsOf` and `unsure` from `home/terminal.js` (task 1). In a live look, run only Orca commands that read.

**tmux:** `export const tmuxMux = (exec, env) => helperMux({ name: "tmux", label: "tmux", helper: "tmux.py", where: "a tmux session" }, exec, env);` Test its name, sentences, that a `list` with status `unknown` passes through, and that `open` calls `launch <folder> <kind> <json>` once.

**Orca:** `export function orcaMux(exec, env = {}, { fs, pause } = {})`: `fs` defaults to `mkdtemp` and `writeFile` of `node:fs/promises`, `pause(ms)` to a timer. `name: "orca"`, `place: "terminal"`, `off: "Orca does not answer on this machine."`, `where: "an Orca terminal"`, `says` as the other files, `polled: true`, `events` gives null, `kinds` is `kindsIn("orca", exec, env)`.

- One function runs Orca: `exec("orca", [...args, "--environment", "local", "--json"], { timeout: 10000 })`, gives `.result` when the exit code is 0 and `ok` is true, else throws with `.error.message` and `code: .error.code`. `--environment local`: `ORCA_ENVIRONMENT` could name another machine.
- `look`: `terminal list --limit 10000` and `worktree ps --limit 10000` together. Either fails: ask `status` (read its JSON whatever the exit code). `ENOENT`, or an answer with `result.app.running` false and `result.runtime.reachable` false, means Orca is not running: `{ up: false, agents: [], folders: [], spaces: [] }`, or a row of an Orca that was quit would say working for ever. Any other failure: the same with `agents: null`. Either is `truncated`: `agents: null`, `up: true`. An agent is a `worktrees[].agents[]` entry with `agentType` claude, codex, pi or omp whose `paneKey` is `<tabId>:<leafId>` of a terminal that is `connected`, not `orphaned` and has `executionHostId` `"local"`; a chat has no terminal and is left out. `address` is the terminal's `handle` (muster's binding uses it), `cwd` its `worktreePath`, `status` from `{ working: "working", blocked: "blocked", waiting: "blocked", idle: "idle", done: "idle" }`, anything else `unknown`. Rows by `rowsOf(exec, "orca", …)` with no pid. `folders` as `helperMux` makes them.
- `focus(address)`: `terminal switch --terminal <address>`. A handle is never given to a second terminal, so a stale one is refused by Orca. A result with `navigated: false` throws `Orca has no window that can show it. Open Orca, then try again.`
- `open({ folder, argv, task, mode })`, in this order: `mustStart("orca", argv, "Orca")`; the main checkout from `git -C <folder> rev-parse --path-format=absolute --git-common-dir` (its parent folder); `repo show --repo path:<main>`: code `repo_not_found` throws `Orca does not know this repository. Add it in Orca, then start again.` and adds nothing; when `folder` is not the main checkout, `repo set --repo path:<main> --external-worktree-visibility show` (a checkout that git made is hidden from every Orca command without it; the engine does the same in `open_tab` of `engine/muster/multiplexers/orca.py`); `worktree show --worktree path:<folder>` once a second for 60 s while the code is `selector_not_found` (Orca finds a new checkout after about 16 s), then throw `Orca did not find the new worktree. Nothing started.`; then one `terminal create --worktree path:<folder> --command <line>` with `timeout: 30000`. Any failure of that last call throws `unsure("Orca")`: it is never run again. Gives `{ folder, address: result.terminal.handle }`; no handle in the answer is `unsure` too.
- `<line>`: Orca types it into the new terminal's shell, so the task is never in it. Write the task to `task` (mode 0600) in a new `mkdtemp` folder under `tmpdir()`. The line is `startLine({ argv, mode })`, each word in single quotes (a `'` inside as `'\''`), and with a task then `-- "$(cat '<file>'; rm -rf '<its folder>')"`. A test runs such a line with `sh -c`, with a fake program in place of the agent, and a task with quotes, `$HOME`, backticks, a newline and a leading `-`: the program gets the exact text and the folder is gone.

Tests for each bullet with the fake, among them: no command holds `terminal send`; a failed `terminal create` ran once; the wait ends at 60 `pause` calls; a Claude is refused and runs nothing.

**Verify:** `node --test home/tmux.test.js home/orca.test.js home/terminal.test.js`

## Task 6
**`home/herdr.js`: the Herdr TUI**

**Exists because:** Home knows only the Herdr desktop app; the terminal version of Herdr is another server with its own command, `herdr`.

**Model:** sonnet

**Files:** new `home/herdr.js`, `home/herdr.test.js`. Follow `home/rex.js`; take `kindsIn`, `mustStart`, `startLine`, `rowsOf` and `unsure` from `home/terminal.js` (task 1). The start goes through `multiplexers/harness.py herdr-start <workspace> <cwd> <label> -- <argv>…`, which exists: it prints the pane id; exit 1 is refused with nothing made, exit 2 is uncertain.

**Interface given:** `export function herdrMux(exec, env = {})`: `name: "herdr"`, `place: "terminal"`, `off: "No Herdr server runs in a terminal on this machine."`, `where: "a pane of Herdr in the terminal"`, `says` as the other files, `polled: true`, `events` gives null, `kinds` is `kindsIn("herdr", exec, env)`.

- One function runs `exec("herdr", args, { timeout: 10000 })` and reads the JSON from stdout, or from stderr when stdout is empty: `.result`, else a throw with `.error.message` and `code: .error.code`.
- `look`: `agent list`. Code `server_not_running`, or `ENOENT` (no such command): `{ up: false, agents: [], folders: [], spaces: [] }`. Any other failure: `agents: null`, `up: false`. Rows: `agent` one of the four kinds, `address` the `pane_id`, `cwd` the `foreground_cwd` or else `cwd`, `status` from `agent_status`: `working`, `blocked`, `idle`, `done` → `idle`, anything else `unknown`. It keeps each row's `terminal_id`.
- `focus(address)`: a restarted server can give a pane id again, so first `agent get <address>` must have the `terminal_id` of the last good look, else throw `That agent is not in Herdr now.` Then `agent focus <address>`.
- `open`: `mustStart("herdr", argv, "Herdr")`; the workspace is the `workspace_id` of the first `pane list` pane whose `cwd` is `folder`, else `workspace create --cwd <folder> --label <its last part> --no-focus` → `.result.workspace.workspace_id`; then one `python3 <harness.py> herdr-start <workspace> <folder> forge-<kind>-<8 hex> -- <startLine words>`. Exit 0: `{ folder, address: <stdout> }`. Exit 1: throw its stderr; a workspace made for it stays and the next try finds it. Anything else: `unsure("Herdr")`. Never a second call.

**Steps, test first:** the fake-based tests for each bullet, then one live look in a named session, never the default one and never with guessed variables. `<own>` and `<name>` are `forge-home-probe`:

```bash
export TMUX_TMPDIR=$(mktemp -d /tmp/fhp.XXXX); unset TMUX   # a tmux server of its own
herdr --session <name> status   # read-only: the socket must be under ~/.config/herdr/sessions/<name>/
tmux -L <own> -f /dev/null new-session -d 'env -u HERDR_ENV herdr --session <name>'
herdr session list              # the default session stays stopped
herdr --session <name> …        # agent list, workspace create, pane list, agent get, agent focus
herdr session stop <name>; herdr session delete <name>; tmux -L <own> kill-server; rm -rf "$TMUX_TMPDIR"
```

Put a fake `pi` (a small script named `pi` that sleeps) in the pane with `harness.py herdr-start --session <name> …`. Run no real agent. Check the shape of each answer that `herdr.js` reads, and write what came, or what could not be seen (herdr may not detect a fake agent), in the report. Then detach the client (`tmux -L <own> detach-client` does not do it: end the `herdr` client process that this probe started) and run `agent focus` once more: when herdr says that no client is attached, `focus` gives that as its error; when it answers ok, the documents say that nothing is seen with no terminal attached. End the session also when a step failed.

**Verify:** `node --test home/herdr.test.js home/terminal.test.js`

## Task 7
**The server loads all six files, muster's setting names each terminal, and the documents say so**

**Exists because:** without the wiring the new files are never loaded, and `pickTerminal` sends every name but `rex` to the Herdr app.

**Model:** sonnet

**Files:** `home/server.js`, `home/settings.js`, `home/herdr-app.js` (the field `where`), `home/fake.js`, `home/app/settings.js`, tests `home/server.test.js`, `home/adapter.test.js`, `home/start.test.js`, `home/settings.test.js`; `home/docs/start.md`, `home/docs/track-page.md`, `home/docs/server-and-safety.md`, `home/README.md`, `multiplexers/AGENTS.md`, `docs/decisions/2026-12-25-web-home-rex-adapter.md`. Keep the change to `home/server.js` small: another branch changes it too.

**Steps, test first:**

1. `muxes()` gives `[app, relay, rex, tmux, orca, herdr]`, with `relay` first for `--multiplexer relay`. The flag keeps its two values.
2. `pickTerminal`: `rex`, `tmux`, `orca` and `herdr` name their own file; `herdr-core` and `relay` the Herdr app. `"herdr"` is also the engine's default value, so `multiplexerOf` gives null when `muster settings` says `exists: false` (no settings file): then nobody chose it and the Herdr app stays. A settings file with no `multiplexer` line reads as `herdr`, and Terminal is then the Herdr TUI: muster opens its own runs there too, and `home/docs/start.md` says so. Change the test at `home/server.test.js` L386-396 to that table, and add the `exists: false` case.
3. `startedText` says `It runs in ${A.terminal().where} on this machine.` `herdr-app.js` gets `where: "a Herdr pane"`, and the fake terminal too.
4. The Settings text of "Terminal multiplexer" in `home/app/settings.js`: `Where automated runs open. A terminal agent that you start in Home opens there too. Existing sessions stay where they are.`
5. In `home/adapter.test.js`, all adapters at once: `nodeAdapter` over `muxes(undefined, exec, env)` with one fake `exec` in which every program lists one agent with the address `same`. The six rows come back with their six names; `A.focus("same", name)` runs only that program's focus command, for each of the six (the relay refuses and runs nothing); one program that fails leaves the other five rows and its own last one, and only its own `offOf` gives a reason; an unknown name is refused. And in `home/start.test.js`, with Orca as the terminal: Claude is shown off with the "not proven there" sentence.
6. Documents. `home/docs/start.md`: six files, `where`, `home/terminal.js` and `PROVEN`, the setting's table, what `unknown` does. `home/docs/track-page.md`: what Open agent does in each program; for tmux and the Herdr TUI it changes what an attached terminal shows and does not bring that terminal's window forward. `home/docs/server-and-safety.md`: the polled files. `multiplexers/AGENTS.md`: `tmux.py list`, `launch` with three arguments, `focus`. The design: answer open question 3 with the facts at the top of this plan, and say what is not proven live (Orca's start and switch; that a terminal's `handle` is still its `$ORCA_TERMINAL_HANDLE` after an Orca restart; the agent rows of `worktree ps`, which held none on 2026-12-25; what task 6 could not see). `home/load.test.js` matches sentences of these documents: run it. Use the words of `GLOSSARY.md`.

**Verify:** `node --test home/server.test.js home/adapter.test.js home/start.test.js home/settings.test.js home/settings-page.test.js home/load.test.js home/api.test.js home/focus.test.js && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

## Not in this plan

PR 3 (rows of linked Homes); an agent typed into a plain shell pane of tmux (the approved presence rule leaves it out, as in Rex); Claude on Orca, and Claude and Codex on the Herdr TUI (no plain row in the gate); #104, #105 and #980.

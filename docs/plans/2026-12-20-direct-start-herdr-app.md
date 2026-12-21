# Plan: the engine starts an agent in the Herdr app directly, with no typed start line

**Goal:** In the Herdr desktop app (multiplexer `herdr-core`), the engine makes the agent's terminal with the agent already running in it, in one `hc run … -- <argv>` call. No start line is typed. While the agent runs, it is the terminal's foreground. After it exits, a login shell stays, as it does today. The environment the agent sees is the same as the one the typed line gave. Orca and herdr TUI keep their typed start. The first prompt does not change.

**Design:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

Branch: `feat/direct-start-herdr-app`

Whole-feature verify: `bash hooks/multiplexers.test.sh && bash scripts/test-engine.sh`

Records followed:
- The design's "## Deviations" for stages 1 and 2. The plan gaps found live there were:
  - a path through the `/tmp` link;
  - `ps` refused inside the role wall;
  - fake worlds that had to change before the flip;
  - docs and skills that still said "typed".
- `docs/decisions/2026-11-19-herdr-core-host.md`: the adapter's shapes and its live check.
- `docs/learnings.md`, sections "agent-inbox-claude (PR #826)" and "muster: agent-inbox". The rules taken from them:
  - plan the fake-world change as its own task before the flip;
  - search docs and skills, not only code;
  - keep scratch folders out of `/tmp`;
  - break a new check once on purpose.

## What every task must know

- **The adapter (verified in code at ac9b7e33).** `engine/muster/multiplexers/herdr_core.py`:
  - `send` (:74) is `hc send … -- <pane> <text>`. It is the in-repo pattern for putting `--` before positionals.
  - `get` (:88) returns None for a terminal whose state is not `live`.
  - `open_tab` (:195) makes a login shell with `hc run --bg --no-parent --outlive-parent --keep --name <title> --cwd <path> --label muster.path=<workspace>`, then labels it `herdr.space=<id>`. A live terminal of that name in another workspace raises (:199-202). One in this workspace is reused and labelled into a space if it has none (:203-207).
  - `shape` (:221), `session` (:243) and `quiet` (:352) read `.foreground`.
  - `start_agent` (:291) types `env K=V <argv>` (or `clean_env(env) + " " + <argv>` for a role) with `send`, then waits up to `START_WAIT` (120 s) for `READY` or `blocked`.
  - `end_step` (:399) is the shell step that ends and removes a terminal: `hc kill` then `hc rm`, and a terminal hc no longer knows counts as removed.
  - `open_workspace` (:425) calls `open_tab` for an analysis shell.
  - Every `hc(*args)` call (:70) puts `--json` LAST. After a `--` it would reach the program, so an `hc run` that has an argv must be built by hand with `--json` before `--`.
- **The launcher (verified in code).** `engine/muster/launcher.py`:
  - `take_pane` (:504) calls `multiplexer.open_tab(rec["workspace"], rec["path"], rec["tab"], env, rec["name"])` (:539).
  - `take_agent` (:672) calls `multiplexer.start_agent(rec["name"], kind, rec["pane"], adapter.command(…), env, clean=rec.get("tools") is not None, **options)` (:708-710). It adds multiplexer-specific keywords to `options` just before that call (herdr TUI: `options.update(checkout=…, shell=…, save_shell=…)` at :702-706).
  - `ensure` (:983) treats only tmux as direct (:1000). herdr-core keeps the `take_pane` then `take_agent` order.
  - On herdr-core a checkout's workspace equals its path (`worktrees` :49, `create_worktree` :54).
- **The clean environment (verified in code).** `engine/muster/multiplexers/__init__.py`:
  - `BASICS = ("PATH", "HOME", "TERM", "LANG")` (:73).
  - `clean_env(env)` (:93) returns `env -i PATH="$PATH" HOME="$HOME" TERM="$TERM" LANG="$LANG" <quoted pairs>`. The shell the line is typed into expands those names.
  - With an argv there is no shell before `env -i`. So this plan keeps the expansion INSIDE the wrapper's own login shell, as the typed line had it: the wrapper script is `clean_env(()) + ' "$@"; exec "$0" -li'` and the pairs and the agent argv follow as arguments.
  - Do not copy `take_tmux`'s `os.environ` approach (:598-600). tmux has no login shell, and herdr-core's agents always got the login shell's values.
- **`hc run` (verified by `hc run --help`, hc 0.1.23, herdr-app 0.1.21, 2026-12-20).**
  - Usage is `hc run [OPTIONS] [ARGV]...`. With no argv it starts a shell.
  - `--keep`, in the help's words: "Recover a lost terminal in place using its OSC 7577 resume command, if available, or a shell". So a lost terminal comes back as the agent's own resume command or as a shell, never as the stored argv. The plan keeps `--keep`.
  - `--name` is "unique among live terminals". A finished terminal keeps its name, so `start_agent` removes a finished terminal of the run's name (`end_step` takes a name too) before it makes a new one.
  - There is no `--env` flag. `env [-i] K=V … prog args` given as the argv works (live 2026-12-20).
  - The argv is started byte-exact as the terminal's own process, with no shell (live 2026-12-20): 6,000 bytes through `hc run`, and 60,000 bytes through `herdr-app do space.new --argv`. 60 KB through `hc run` is not tried yet; Task 5 tries it.
  - `--` before the argv is clap's end of options. `hc send` already takes it (:76). Task 5 shows it live for `hc run`.
- **The wrapper (verified live 2026-12-20).** `/bin/zsh -lic '"$@"; exec "$0" -li' /bin/zsh <program…>` is the app's own wrapper for `space.new --argv`.
  - The terminal pid is that zsh.
  - While the program runs, `hc get` `.foreground` is the program (pid and argv). The program is a depth-1 child of the zsh, as under today's typed shell.
  - When the program exits, the zsh execs `/bin/zsh -li`. The terminal stays `live` with `.foreground` = that shell and `.foreground.pid` = the terminal pid. The exit code is lost.
  - For about 1 s after creation `.foreground` is absent. A start check must wait through that and never read it as "no agent".
  - While the wrapper reads its rc files, the foreground is the wrapper zsh itself. Its argv holds the script that ends with `"$@"; exec "$0" -li`.
- **The decided recovery rules (human, live probes and review, 2026-12-20).** `start_agent` looks up the run's name:
  - no live terminal: run `end_step(<name>)` first (it removes a finished terminal of that name; one hc does not know counts as removed), then make the terminal with the agent;
  - it runs the agent, or it is still starting (no foreground yet, or the wrapper zsh): make nothing, and wait;
  - its foreground is a shell AND that shell's pid is the terminal pid AND it is not the wrapper (the agent exited, or a shell made before this change) AND that shell has no child process: end it with `end_step` and make it again with the agent;
  - the same shell with any child process (a job a person left, `npm run dev &`): raise "has a shell with work in it"; nothing is killed and nothing starts;
  - it belongs to another workspace, or runs anything else: raise, as today.
  - While `start_agent` waits, a foreground that is the terminal's own shell (not the wrapper) on two readings in a row means the agent exited at start: raise with the last three lines of the screen, and leave the terminal for the person to read.
- **The other readers (review, 2026-12-20).** `session` reads a terminal with no foreground yet, or with the wrapper as its foreground, as unknown `(None, None)`, never as gone `(False, None)`. `quiet` raises NotReady for it.
- **Out of scope (human decision).**
  - The first prompt stays where stages 1 and 2 put it. Claude, pi and omp take it by the inbox. Codex keeps its typed prompt until stage 3.
  - Orca keeps `exec env …`. Read from its source: it writes the start command to the shell's pty, and `orca terminal create --command` is typed.
  - herdr TUI keeps `herdr agent start` and `herdr pane run`. Its `layout.apply` has a pane `command` but no CLI, and no live test was run.
- **Forge side (verified live 2026-12-20).** `multiplexers/herdr-app.md` "### Agent" and `home/herdr-app.js` already start an agent with `--argv … --task …`, and `--task` is a start argument, not typed. No sentence in `multiplexers/herdr-app.md` says otherwise (checked with grep). Nothing changes there.
- **Tests that pin the typed start (verified in code).**
  - `engine/tests/test_launch_herdr_core.py` (:44-91).
  - `engine/tests/test_herdr_core.py`: `open_tab` tests :87-142; `start_agent` tests :219-266; :614-621, :731-746; other `open_tab` uses at :401, :507, :657, :677.
  - `engine/tests/fake_herdr_core.py`: `hc run` :159-165 and the typed start in `hc send` :199-205.
  - `engine/tests/test_role_runs.py`: the `hc_clone` docstring :652 and the test at :710-716 read `world.typed`.
  - `engine/tests/test_herdr_core_live.py` (:98, :110, :135, :137).
  - `engine/tests/contract/launch/gate.json` has no herdr-core key, and `tests/test_launch_gate.py` :16 fixes its keys. This plan adds no gate rows (see Not in this plan).
- **Live tests for herdr-core are gated by `HC_LIVE=1`** (`engine/tests/test_herdr_core_live.py` :21-24). Their scratch folder is `~/.cache/muster-hc-live`, never `/tmp` (on a Mac `/tmp` is a link).
- **Words.** Use GLOSSARY.md words. Never write "walled", "host", "card" or "tier" in new text; say "the role's wall", "multiplexer", "run".

## Task 1

**The fake Herdr app core starts a program given to `hc run`**

**Exists because:** Task 2 makes every herdr-core launch in the fake worlds call `hc run … -- <argv>`. Today's fake would take that argv as part of the options and fail about every herdr-core test at once. The fake must model the direct start first (learning: plan the fake-world change as its own task before the flip).

**Model:** sonnet

**Files:**
- `engine/tests/fake_herdr_core.py`
- `engine/tests/test_herdr_core.py` (one new test)

**Interfaces taken/given:**
- Gives `HcWorld.hc_runs`: a list of each program argv given to `hc run`.
- Gives `HcWorld.hc_fg_late` (int, default 0): how many `hc get`s a terminal made with a program answers with no `foreground` key.
- Gives `HcWorld.hc_exit(address)`: the agent exited, and a login shell is the terminal's own process.
- Takes the existing `term`, `hc_claude`, `shown`, `hc_restart`, `fake_inbox.started(made, where, words)` (tests/fake_inbox.py :21) and `AGENTS` (tests/fake_herdr.py).

**Steps, test first:**

1. Write this failing test in `engine/tests/test_herdr_core.py`, after `test_the_fake_answers_like_the_live_check`. Add `from tests.fake_herdr import AGENTS` to the imports.

```python
def test_the_fake_starts_a_program_given_to_hc_run_as_the_terminals_own(w):
    """Live 2026-12-20: hc run starts argv as the terminal's own process; for about 1 s hc get has no foreground; after
    the program exits, the app's wrapper execs a login shell, which is then the terminal's own foreground."""
    w.hc_fg_late = 1
    program = ["/bin/zsh", "-lic", '"$@"; exec "$0" -li', "/bin/zsh", "claude"]
    run = ["hc", "run", "--bg", "--no-parent", "--outlive-parent", "--keep", "--name", "a", "--cwd", "/x", "--json"]
    address = json.loads(core.run([*run, "--", *program]))["address"]
    assert w.hc_runs == [program] and w.typed == []
    assert "foreground" not in json.loads(core.run(["hc", "get", "a", "--json"]))
    fg = json.loads(core.run(["hc", "get", "a", "--json"]))["foreground"]
    assert fg["argv"] == list(AGENTS[w.kind][1]) and fg["pid"] != w.hc[address]["pid"]
    w.hc_exit(address)
    fg = json.loads(core.run(["hc", "get", "a", "--json"]))["foreground"]
    assert fg["argv"] == ["/bin/zsh", "-li"] and fg["pid"] == w.hc[address]["pid"]
    with pytest.raises(AssertionError):  # --json after -- would be the program's argument
        core.run(["hc", "run", "--bg", "--no-parent", "--outlive-parent", "--keep", "--name", "b", "--cwd", "/x",
                  "--", "claude", "--json"])
```

   The last assertion works as written: the fixture's `run` only calls `world.handle`, which calls `dispatch` and then `hc_cmd` and catches nothing, so the fake's AssertionError reaches the test.

2. Run `bash scripts/test-engine.sh tests/test_herdr_core.py`. It fails: there is no `hc_fg_late`.

3. Change `HcWorld` in `engine/tests/fake_herdr_core.py`:
   - In `__init__`, after `self.booting = {}`, add:
     - `self.hc_runs = []` with the comment "# each program argv given to `hc run` (none for a bare shell)";
     - `self.hc_fg_late = 0` with the comment "# `hc get`s a terminal made with a program answers with no foreground (live: about 1 s)";
     - `self.fg_late = {}` with the comment "# address -> such `hc get`s left".
   - In `term`, add `"argv": None` to the terminal dict.
   - In `hc_restart`, add `argv=None` to the `t.update(...)`.
   - Add this method after `hc_claude`:

```python
    def hc_exit(self, address):
        """The agent exited: the app's wrapper execs a login shell, the terminal's own process; hc keeps the status."""
        t = self.hc[address]
        for pid in [p for p, (ppid, _) in self.procs.items() if ppid == t["pid"]]:
            del self.procs[pid]
        t.update(foreground=None, argv=["/bin/zsh", "-li"])
```

   - In `shown`, change the first line to `out = {k: v for k, v in t.items() if k not in ("foreground", "argv")}`. Before the `booting` check, add:

```python
        if self.fg_late.get(t["address"]):
            self.fg_late[t["address"]] -= 1
            return out | {"cols": 200}  # live: no foreground key for about 1 s after hc run
```

   - In `shown`, change the shell's argv to `t["argv"] or ["/bin/zsh", "-l"]`. A terminal still in the wrapper shows the wrapper; one whose agent exited shows `/bin/zsh -li`.
   - In `hc_cmd`, do the `--` cut once, for every verb, so a word `--json` after `--` (a program's or a text's) is never dropped. Replace the three lines from `assert "--json" in argv, argv` to `verb = args[0]` and the whole `if verb == "run":` block (:156-165) with:

```python
        cut = argv.index("--") if "--" in argv else len(argv)
        assert "--json" in argv[:cut], argv  # after `--` it would be the program's or the text's own word
        args, rest = [a for a in argv[1:cut] if a != "--json"], argv[cut + 1:]
        verb = args[0]
        if verb == "run":
            assert {"--bg", "--no-parent", "--outlive-parent", "--keep"} <= set(args), argv
            name, cwd = args[args.index("--name") + 1], args[args.index("--cwd") + 1]
            if any(t["name"] == name and t["state"] == "live" for t in self.hc.values()):
                fail(argv, "name_taken")
            labels = dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a == "--label")
            address = self.term(name, cwd, labels)
            if rest:  # hc starts it as the terminal's own process (live 2026-12-20): nothing is typed
                self.hc_runs.append(rest)
                self.hc[address]["argv"] = rest
                self.fg_late[address] = self.hc_fg_late
                fake_inbox.started(self, address, rest)
                if self.hc_start != "none":
                    self.hc_claude(address, self.hc_start)
            return json.dumps(self.row(self.hc[address]))
```

   - In the `send` branch, replace its first two lines (`cut = args.index("--")` and `opts, (target, text) = args[1:cut], args[cut + 1:]`) with `opts, (target, text) = args[1:], rest`. `hc send --wait --timeout 10 --json -- <pane> <text>` still works: its `--json` is before `--` (`test_the_fake_answers_like_the_live_check` sends one).
   - The `read` branch stays above the cut: `hc read <pane>` has no `--json`.

4. Keep the typed branch in `send` (:199-205) as it is. Task 2 removes it. Run the test file again. Then run `bash scripts/test-engine.sh` once to see the whole suite is still green (`AcceptanceWorld` and the role-run worlds build on `HcWorld`).

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_core.py`

## Task 2

**herdr-core makes the agent's terminal with the agent in it: no start line is typed**

**Exists because:** Without this task the Herdr app adapter still types `env … <argv>` into a shell (`start_agent` :291-310). That is the typed terminal input the design removes. A typed line can also race a shell's rc files and answer a dialog.

**Model:** sonnet

**Files:**
- `engine/muster/multiplexers/herdr_core.py`
- `engine/muster/launcher.py` (one `options.update` in `take_agent`)
- `engine/muster/multiplexers/__init__.py` (contract docstring lines :17 and :26 only)
- `engine/tests/fake_herdr_core.py` (the typed branch becomes an assertion)
- `engine/tests/test_herdr_core.py`
- `engine/tests/test_launch_herdr_core.py`
- `engine/tests/test_role_runs.py`
- `engine/tests/test_herdr_core_live.py` (call sites only; not run here)

**Interfaces taken/given:**
- Gives `herdr_core.start_line(argv, env, clean=False) -> list[str]`. Task 3 compares it with the old typed line.
- Gives `herdr_core.create(workspace, path, title, argv=()) -> title`: today's `open_tab` body. With no argv it makes a login shell.
- Gives `herdr_core.start_agent(name, kind_, pane_id, argv, env, clean=False, *, workspace, path)`. `workspace` and `path` are required keyword-only arguments, with no defaults: `create` needs both. Every herdr-core caller passes them: `launcher.take_agent` (step 7), every test in step 1 and step 2, and the live test (step 10). `track.py:791` calls Orca's `start_agent`, not this one.
- Gives `herdr_core.mine(found, workspace, title)` and `herdr_core.own_shell(t)`.
- Gives `herdr_core.AFTER` (the wrapper's script tail).
- Takes Task 1's `HcWorld.hc_runs`, `hc_fg_late`, `hc_exit`.
- `launcher.take_agent` passes `workspace=rec["workspace"], path=rec["path"]` for herdr-core. This follows the herdr TUI `options.update(...)` pattern at launcher.py :702-706.

**Steps, test first:**

1. **Rewrite the start tests in `engine/tests/test_herdr_core.py` (:219-266) so they fail now.** In each one, drop the `open_tab` line and call `herdr_core.start_agent(…, workspace=path, path=path)`.
   - `test_start_agent_makes_the_terminal_with_env_and_claude_and_types_nothing`:
     - `w.hc_runs == [herdr_core.start_line(["claude", "--model", "opus"], ["A=1"])]`
     - `w.typed == []`
     - the one `calls(w, "hc", "run")[0]` has `--json` before `--`, `--name run-x`, `--cwd <path>` and `muster.path=<path>`
     - `herdr_core.agent("run-x")["agent_status"] == "idle"`
   - `test_a_clean_start_puts_env_minus_i_inside_the_wrapper`:
     - `w.hc_runs[0][:2] == ["/bin/zsh", "-lic"]`
     - `w.hc_runs[0][2] == multiplexers.clean_env(()) + ' "$@"; exec "$0" -li'`
     - `w.hc_runs[0][3:] == ["/bin/zsh", "A=1", "claude", "--model", "opus"]`
   - `test_start_agent_returns_at_a_trust_dialog`: unchanged apart from the call.
   - `test_start_agent_waits_for_an_agent_already_running_without_a_new_terminal`: first set `w.hc_late = 2`, then call `w.hc_live(w.clone, "muster/7", "run-x")` (`hc_claude` reads `hc_late` when it is called, so the order matters), then `start_agent`. Then `calls(w, "hc", "run") == []` and `calls(w, "hc", "kill") == []`.
   - `test_start_agent_waits_through_no_foreground_and_the_wrapper`: `w.hc_fg_late = 2`, `w.hc_start = "none"`. Make the terminal with `herdr_core.create(path, path, "run-x", herdr_core.start_line(["claude"], []))`. Monkeypatch `herdr_core.sleep` to call `w.hc_claude(address, "idle")` once. Then `start_agent` returns, makes no second `hc run` and no `hc kill`.
   - `test_start_agent_makes_a_shell_only_terminal_again_with_the_agent` (the empty-shell case):
     - `old = w.term("run-x", path, {"muster.path": path})`, then `start_agent(…)`;
     - `old not in w.hc`, `len(w.hc_runs) == 1`, the new terminal's agent is idle;
     - the same holds after `w.hc_exit(address)` of a terminal made with the agent.
   - Add `test_start_agent_starts_nothing_over_a_shell_with_work_in_it`:
     - `old = w.term("run-x", path, {"muster.path": path})`; `w.pid += 1`; `w.procs[w.pid] = (w.hc[old]["pid"], "npm run dev")`;
     - `start_agent(…)` raises `core.CommandError` matching `has a shell with work in it \(npm run dev\); nothing started`;
     - `calls(w, "hc", "kill") == []`, `w.hc_runs == []`, `w.hc[old]["state"] == "live"`.
   - Add `test_start_agent_removes_a_finished_terminal_of_its_name_first`:
     - `herdr_core.start_agent("run-x", "claude", "run-x", ["claude"], [], workspace=path, path=path)`; `old = w.find("run-x")["address"]`;
     - `w.end(w.hc[old])` (the fake's finished terminal: `hc get` answers `state: finished`, so `get` reads None);
     - `start_agent(…)` again with the same arguments;
     - `old not in w.hc` (the `end_step` before `create` ran `hc rm` on it), `len(w.hc_runs) == 2`, `herdr_core.agent("run-x")["agent_status"] == "idle"`.
   - Add `test_start_agent_raises_with_the_screen_when_the_agent_exits_at_start`:
     - `w.hc_start = "none"`; monkeypatch `herdr_core.sleep` to call `w.hc_exit(w.find("run-x")["address"])` the first time and nothing later;
     - `start_agent("run-x", "claude", "run-x", ["claude"], [], workspace=path, path=path)` raises `core.CommandError` matching `claude exited at start in run-x: screen of t`;
     - the terminal is still live (`w.find("run-x")["state"] == "live"`) and `calls(w, "hc", "kill") == []`.
   - Add `test_a_failed_hc_run_keeps_no_env_pair_in_its_message`. Add `import os` and `from muster.core import run as real_run` to the imports (bound at import, before the fixture replaces `core.run`):

```python
def test_a_failed_hc_run_keeps_no_env_pair_in_its_message(w, monkeypatch, tmp_path):
    """hc run's argv holds the env pairs; an hc that echoes its arguments on failure must not put them in the error."""
    fake = tmp_path / "bin" / "hc"
    fake.parent.mkdir()
    fake.write_text('#!/bin/sh\necho "$@" >&2\necho \'{"error": {"kind": "spawn_failed", "message": "x"}}\' >&2\nexit 2\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:{os.environ['PATH']}")
    fallback = core.run
    monkeypatch.setattr(core, "run", lambda argv, **kw: real_run(argv) if argv[:2] == ["hc", "run"] else fallback(argv, **kw))
    path = checkout(w)
    with pytest.raises(core.CommandError) as e:
        herdr_core.create(path, path, "run-x", herdr_core.start_line(["claude"], ["SECRET=xyz"]))
    text = str(e.value)
    assert "hc run failed for run-x" in text and "exit 2" in text and "spawn_failed" in text and "xyz" not in text
```

   - `test_start_agent_starts_nothing_in_a_pane_running_something_else`: the vim case. It raises `already runs vim`. Nothing is killed and nothing runs.
   - Add a case where the foreground is a shell whose pid is not the terminal pid (`{"argv": ["/bin/zsh"], "pid": 999}`). It raises `already runs /bin/zsh`.
   - `test_start_agent_refuses_a_terminal_of_another_workspace`: `w.term("run-x", "/other", {"muster.path": "/other"})`. It raises `belongs to /other`, and `calls(w, "hc", "kill") == []`.
   - `test_start_agent_times_out`: `w.hc_start = "none"`. The wrapper stays the foreground, so it still fails with "was not ready in run-x within 120 s".
   - Add one test each for the other readers. In both, `late` 1 is the second or so with no foreground, `late` 0 the wrapper still reading its rc files. Set `w.fg_late` after `create`: its `hc label` reads the terminal once.

```python
@pytest.mark.parametrize("late", [1, 0])
def test_session_reads_a_starting_terminal_as_unknown_not_gone(w, late):
    path = checkout(w)
    w.hc_start = "none"
    herdr_core.create(path, path, "run-x", herdr_core.start_line(["claude"], []))
    w.fg_late[w.find("run-x")["address"]] = late
    assert herdr_core.session({"pane": "run-x", "name": "run-x", "path": path}, recheck=True) == (None, None)


@pytest.mark.parametrize("late", [1, 0])
def test_quiet_waits_on_a_terminal_whose_agent_is_starting(w, late):
    path = checkout(w)
    w.hc_start = "none"
    herdr_core.create(path, path, "run-x", herdr_core.start_line(["claude"], []))
    w.fg_late[w.find("run-x")["address"]] = late
    with pytest.raises(NotReady, match="its agent is starting"):
        herdr_core.quiet(path)
```

2. **Move the space tests to `create` and pin that `open_tab` makes nothing.**
   - In :87-135, replace `herdr_core.open_tab(path, path, "run", [], "run-x")` with `herdr_core.create(path, path, "run-x")` and rename `test_open_tab_*` to `test_create_*`.
   - Keep `test_open_tab_refuses_a_name_live_in_another_workspace` (:138).
   - Add `test_open_tab_makes_no_terminal`: `herdr_core.open_tab(path, path, "run", [], "run-x") == "run-x"` and `calls(w, "hc", "run") == []`.
   - At :401, :507, :657 and :677, a test that needs a shell calls `create(path, path, "run-x")`.
   - At :614-621, :731-746 and every other `open_tab` + `start_agent` pair, drop the `open_tab` line and pass `workspace=path, path=path` (for `hc_live` terminals, the path `hc_live` returned).

3. **Change `engine/tests/test_launch_herdr_core.py`.**
   - Delete `import shlex` (line 1). Its only use is line 61, which this step rewrites, and ruff's F401 would fail step 11.
   - `STEPS`: rename `"tab"` to `"start"` (still `argv[:2] == ["hc", "run"]`: the terminal is made with the agent) and delete `"typing"`.
   - :44: rename to `test_a_fresh_launch_starts_claude_with_its_terminal_then_delivers_the_brief`. Assert `"--permission-mode" in w.hc_runs[0]` and `w.typed == []`.
   - :55: rename to `test_each_kind_starts_with_its_terminal_and_env_and_is_found_anywhere_in_the_foreground`. Assert `w.hc_runs == [herdr_core.start_line(adapter.command("opus", HOOK, rec["settings"], cwd=rec["path"]), ["GH_TOKEN=", *kind_env(rec)])]` and `w.typed == []`.
   - In `crash_then_recover`: `len(w.hc_runs) == 1` replaces `len(w.typed) == 1`.
   - Replace `test_a_crash_after_tab_recovers_it` and `test_a_crash_after_typing_recovers_it` with `test_a_crash_after_hc_run_meets_a_booting_agent_and_waits` (`w.hc_late = 3`, `w.hc_fg_late = 2`, `crash_then_recover(w, STEPS["start"])`).
   - `test_a_crash_after_hc_run_with_no_window_then_a_window_gets_a_space` uses `STEPS["start"]`.
   - Add:

   `new_rec` (tests/test_launch.py :47) plans branch `fix/x` and name `run-x`, and its `path` is set at once (`launcher.plan`: `worktree_path(clone, branch)`); `workspace` is None until the checkout is made, and on herdr-core it then equals `path`. So each test makes the record first and reads its name and path from it:

```python
def test_an_agent_gone_before_recovery_leaves_a_shell_that_is_made_again(w):
    rec = new_rec(w)
    w.crash_after = STEPS["start"]
    with pytest.raises(KeyboardInterrupt):
        ensure(w, rec)
    old = w.find(rec["name"])["address"]
    w.hc_exit(old)
    ensure(w, last(w))
    assert old not in w.hc and len(w.hc_runs) == 2 and w.typed == []
    assert len(w.submitted) == 1


def test_a_shell_left_from_before_this_change_is_made_again_with_the_agent(w):
    rec = new_rec(w)
    old = w.term(rec["name"], rec["path"], {"muster.path": rec["path"]})
    assert ensure(w, rec) == "working"
    assert old not in w.hc and len(w.hc_runs) == 1 and w.typed == []
```

4. **Change `engine/tests/test_role_runs.py`.**
   - :652: the docstring says "hc starts the line as the terminal's program, so a role's srt wrapper works".
   - :710: rename to `test_a_pi_or_omp_role_starts_inside_srt_with_its_sessions_agent_dir_and_events_folder`. Read `[argv] = machine["world"].hc_runs`. Assert `argv[:2] == ["/bin/zsh", "-lic"]` and `argv[2].startswith("env -i ")`. Use `words = argv[4:]` in place of `shlex.split(line)` and drop the `words[:2] == ["env", "-i"]` part. Keep the other assertions.

5. **Run the three files and see them fail.**

6. **Implement in `engine/muster/multiplexers/herdr_core.py`.**
   - Module docstring line 1-2: "a git checkout, an hc terminal named after the agent and made with it as its program (nothing typed), the first prompt by the agent's inbox (Codex: `hc send --wait`)".
   - Add after `clock, sleep = …` (line 43). That is above `session` (:243) and `quiet` (:352), which use `starting` and `own_shell` too:

```python
# The app's own wrapper for `herdr-app do space.new --argv` (live 2026-12-20): zsh runs the program, then becomes a login
# shell when it exits, so the terminal stays live with a shell, as the typed line's shell did. Its pid is the terminal's;
# the program is its depth-1 child and hc's foreground while it runs.
ZSH = "/bin/zsh"
AFTER = '"$@"; exec "$0" -li'


def start_line(argv, env, clean=False):
    """The argv `hc run` starts: the agent under the app's wrapper with env's pairs (`env K=V …`, as typed before), or
    when clean `env -i` with clean_env's names, which the wrapper's own login shell expands as the typed line's shell
    did, then env's pairs. Nothing is typed. The pairs are in this argv, so an error must never quote it."""
    if clean:
        return [ZSH, "-lic", f"{clean_env(())} {AFTER}", ZSH, *env, *argv]
    return [ZSH, "-lic", AFTER, ZSH, *(["env", *env] if env else []), *argv]


def starting(argv):
    """The wrapper zsh before it has started the program (it reads its rc files): a start in progress."""
    return any(a.endswith(AFTER) for a in argv)


def own_shell(t):
    """The terminal's foreground is a shell whose pid is the terminal's own: no program runs in it."""
    fg = (t or {}).get("foreground") or {}
    argv = fg.get("argv") or []
    return bool(argv) and program(argv[0]) in SHELLS and fg.get("pid") == (t or {}).get("pid")
```

   - Add `mine` above `open_tab`. Its message is today's text (:201-202) unchanged; `test_start_agent_refuses_a_terminal_of_another_workspace` and the test at :138 match "belongs to /other".

```python
def mine(found, workspace, title):
    """Raise when found, the live terminal named title, belongs to another workspace. None, or one of this workspace,
    passes."""
    if found and labels(found).get(LABEL) != workspace:
        raise core.CommandError(f"herdr-core: a live terminal named {title} belongs to "
                                f"{labels(found).get(LABEL) or 'something muster did not start'}")
```

   - Replace `open_tab` (:195-212) with `create` and a new `open_tab`. `create` is today's body with `mine`, an optional argv after `--`, and an `hc run` failure whose message keeps no argv. `core.run` names only `argv[:3]` (`hc run --bg`) and the exit code on its first line, then hc's stderr; hc's stderr may echo the argv with the env pairs, so only the first line and hc's error kind are kept:

```python
def create(workspace, path, title, argv=()):
    """The terminal named title in the checkout, in the checkout's space: argv as its program (start_line), else a login
    shell. A live terminal of that name in this workspace (a crash after create) is kept, and labelled into a space if
    it has none yet. One of another workspace raises."""
    found = get(title)
    mine(found, workspace, title)
    where = labels(found or {}).get("herdr.space") or space(path)
    if found:
        if where and labels(found).get("herdr.space") != where:
            hc("label", title, f"herdr.space={where}")
        return title
    try:
        core.run(["hc", "run", "--bg", "--no-parent", "--outlive-parent", "--keep", "--name", title, "--cwd", path,
                  "--label", f"{LABEL}={workspace}", "--json", *(["--", *argv] if argv else [])])
    except core.CommandError as error:  # hc's stderr may echo the argv, and the argv holds the env pairs
        first = (str(error).splitlines() or [""])[0]
        raise core.CommandError(f"herdr-core: hc run failed for {title}: {first} ({kind(error) or 'no error kind'})") from None
    if where:
        hc("label", title, f"herdr.space={where}")  # the shape checked live, the same call as the reuse path
    return title


def open_tab(workspace, path, label, env, title):
    """The agent's terminal name. Nothing is made here: start_agent makes the terminal with the agent as its program, so
    no line is typed. A live terminal of that name in another workspace raises now. env, label: unused."""
    mine(get(title), workspace, title)
    return title
```

   - In `session` (:243-256), replace the four lines from `foreground = terminal.get("foreground") or {}` to the `return False, None` under the shell check with the lines below. Its callers read `(None, None)` as unknown and `(False, None)` as gone: `stopping.same_session` returns None (uncertain) for `present is None` with no identity, and `pipeline_quiet` raises "absence is unconfirmed" for any `present` that is not False. So a start in progress is never taken for a gone agent.

```python
    foreground = terminal.get("foreground") or {}
    argv = foreground.get("argv") or []
    if not argv or starting(argv):
        return None, None  # no foreground yet, or the wrapper still reads its rc files: a start in progress, unknown
    if own_shell(terminal):
        return False, None
```

   - In `quiet`, right after `status, fg = t.get("status") or {}, t.get("foreground") or {}` (:373), add the lines below. In the fake, a shell terminal always has a foreground (`shown` gives the shell when `foreground` is None); only a terminal made with a program has none, for `hc_fg_late` readings. So the rule takes in both cases.

```python
        if not fg or starting(fg.get("argv") or []):
            raise NotReady(f"terminal {address}: its agent is starting")
```

   - `open_workspace` (:425) calls `create(cwd, cwd, name)`.
   - Replace `start_agent` (:291-320) whole:

```python
def start_agent(name, kind_, pane_id, argv, env, clean=False, *, workspace, path):
    """Make the terminal pane_id with the agent as its own program (start_line, one `hc run`): nothing is typed. Then
    wait until hc shows the agent ready or at a dialog (herdr's start contract). With no live terminal of that name, a
    finished one is removed first (hc names are unique among live terminals only). A live one that runs the agent (a
    crash after hc run, an agent still booting), shows no foreground yet, or runs the wrapper still starting, gets
    nothing new and is waited on. One whose foreground is its own shell with no child (the agent exited, or a shell
    made before this change) is ended and made again with the agent. A shell with a child, anything else in it, or a
    terminal of another workspace raises. An agent that exits during the wait raises with the screen's last lines."""
    t = get(pane_id)
    mine(t, workspace, pane_id)
    if t is None:
        core.run(["sh", "-c", end_step(pane_id)])  # a finished terminal of that name is removed: --keep must not recover it
    running = ((t or {}).get("foreground") or {}).get("argv") or []
    if starting(running):
        running = []  # the wrapper still reads its rc files: wait on it
    elif own_shell(t):
        work = under(t["pid"], processes())
        if work:
            raise core.CommandError(f"herdr-core: {pane_id} has a shell with work in it ({work[0][2][:80]}); "
                                    "nothing started")
        core.run(["sh", "-c", end_step(t["address"])])  # nothing runs in it: make it again with the agent
        running = []
    if running and not runs(running, kind_):
        raise core.CommandError(f"herdr-core: {pane_id} already runs {' '.join(running)[:80]}; nothing started")
    create(workspace, path, pane_id, start_line(argv, env, clean))
    deadline = clock() + START_WAIT
    now, shells = None, 0
    while clock() < deadline:
        t = get(pane_id)
        now = shape(t)
        if now and now["agent_status"] in (*READY, "blocked") and not now.get("startup_dialog"):
            return
        fg = (t or {}).get("foreground") or {}
        # Two readings in a row step over the moment with no foreground and the wrapper's exec.
        shells = shells + 1 if own_shell(t) and not starting(fg.get("argv") or []) else 0
        if shells == 2:  # the agent exited at start; the terminal stays for the person to read
            lines = [line.strip() for line in screen(pane_id).splitlines() if line.strip()]
            raise core.CommandError(f"herdr-core: {kind_} exited at start in {pane_id}: {' / '.join(lines[-3:])[:200]}")
        sleep(1)
    if now and now.get("agent_status") == "blocked":
        return
    raise core.CommandError(f"herdr-core: {kind_} was not ready in {pane_id} within {START_WAIT} s")
```

   - `shlex` stays imported: `end_step` and `remove_argv` still use it.

7. **Add this to `engine/muster/launcher.py` `take_agent`**, right after the `if multiplexer.NAME == "orca": options["expected_terminal"] = …` lines (:700-701):

```python
        if multiplexer.NAME == "herdr-core":
            options.update(workspace=rec["workspace"], path=rec["path"])  # its start makes the terminal with the agent
```

8. **Change the contract docstring in `engine/muster/multiplexers/__init__.py`.**
   - :17 ends: "; herdr-core makes none: its start_agent makes the terminal with the agent".
   - :26 adds: "herdr-core takes workspace and path too and makes the terminal with the agent as its program, typing nothing".

9. **Change the fake's `send`** in `engine/tests/fake_herdr_core.py` (:199-205). Replace the typed branch with `raise AssertionError(f"typed into a shell: {text[:80]}")`. Nothing types a start line into an hc shell any more.

10. **Change the call sites in `engine/tests/test_herdr_core_live.py`.**
    - :98: `pane = herdr_core.create(PATH, PATH, NAME)`.
    - :110: add `workspace=PATH, path=PATH`. The shell is then made again with Claude, so read `address` again after the start if it is used.
    - :135 and :137: use `herdr_core.create(PATH, PATH, NAME)`.

11. **Run the three files.** Then run `bash scripts/test-engine.sh` and `cd engine && uv run ruff check muster tests` before the commit (if rule I flags the new imports in `test_herdr_core.py`, `uv run ruff check --fix muster tests` sorts them). Every launch now runs one `sh -c` `end_step` before its `hc run`, so a test that counts `sh` calls sees one more. Any other test that read `world.typed` for a herdr-core start changes the same way; name each in the report.

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_core.py tests/test_launch_herdr_core.py tests/test_role_runs.py`

## Task 3

**The direct start gives each agent kind the argv and environment the typed line gave**

**Exists because:** Unit tests compare lists and never run a shell. A wrong quote, or an `env -i` whose `$PATH` nobody expands, would pass them and start every role with an empty `PATH` (the human asked for this comparison, plain and role, for each kind).

**Model:** sonnet

**Files:**
- `engine/tests/test_herdr_core_start.py` (new)

**Interfaces taken/given:**
- Takes `herdr_core.start_line` (Task 2), `multiplexers.clean_env` and `BASICS`, and each kind's `command` (`muster/claude.py` :117, `muster/codex.py` :159, `muster/pi.py` :325, `muster/omp.py` :209).
- Pattern: `tests/test_tmux_gate.py` `World`, a stand-in program on `PATH` that saves its arguments.
- Gives nothing.

**Steps, test first:**

1. Write the file. It runs real processes: no hc and no network. It skips where `/bin/zsh` is missing (CI is `ubuntu-latest`).

```python
"""The Herdr app start (herdr_core.start_line) gives each agent the argv and environment the typed start line gave.
Real processes: /bin/zsh runs both, and a stand-in for each agent program saves what it got. No hc, no network.
One known difference: a typed line went through the person's zsh aliases and precmd hooks; the direct start does not."""
import json
import os
import shlex
import subprocess
import sys

import pytest

from muster import core, multiplexers
from muster.multiplexers import clean_env, herdr_core

pytestmark = pytest.mark.skipif(not os.path.exists("/bin/zsh"), reason="needs /bin/zsh (the Herdr app's shell)")
KINDS = ("claude", "codex", "pi", "omp")
HOOK = ["muster", "hook", "--card", "t_card"]
PAIRS = ["GH_TOKEN=", "MUSTER_HOOK=muster hook --card 't 1'", "ODD=a \"b\" `c` $d\nnext"]


def typed_line(argv, env, clean):
    """The line herdr_core.start_agent typed before stage 4 (ac9b7e33), kept as the record this test compares with."""
    line = " ".join(shlex.quote(a) for a in argv)
    if clean:
        return clean_env(env) + " " + line
    if env:
        return "env " + " ".join(shlex.quote(pair) for pair in env) + " " + line
    return line


@pytest.fixture
def world(tmp_path):
    bin_, home, out = tmp_path / "bin", tmp_path / "home", tmp_path / "seen.json"
    bin_.mkdir()
    home.mkdir()
    (home / ".zshrc").write_text("")  # no new-user dialog on Linux; both sides read the same rc files
    for name in (*KINDS, "srt"):
        p = bin_ / name
        p.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                     f"json.dump({{'argv': sys.argv[1:], 'env': dict(os.environ)}}, open({str(out)!r}, 'w'))\n")
        p.chmod(0o755)
    env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(home), "TERM": "xterm-256color", "LANG": "en_US.UTF-8",
           "FROM_THE_TERMINAL": "kept by a plain start, dropped by a clean one"}
    return tmp_path, env, out


def seen(argv, env, cwd, out):
    """What the stand-in saved. The exit code is not checked: the direct side ends in the wrapper's `exec "$0" -li`,
    an interactive zsh that reads EOF at once, and its exit code says nothing about the start."""
    out.unlink(missing_ok=True)
    done = subprocess.run(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                          check=False)
    if not out.exists():
        pytest.fail(f"the stand-in saved nothing; stderr: {done.stderr[-2000:]}")
    got = json.loads(out.read_text())
    got["env"].pop("_", None)
    return got


def command(kind, mode, settings):
    """The kind's real command line; a role's wrapper part comes from its settings file, as write() saves it."""
    if mode == "role" and kind != "claude":
        saved = (["-c", 'sandbox_mode="read-only"'] if kind == "codex"
                 else ["srt", "--settings", str(settings.with_suffix(".srt.json")), "--", kind, "-e", "x.ts"])
        settings.write_text(json.dumps({"argv": saved}))
    return core.adapter(kind).command("haiku", HOOK, settings, None if mode == "plain" else ["Read"],
                                      cwd=str(settings.parent))


@pytest.mark.parametrize("mode", ["plain", "role"])
@pytest.mark.parametrize("kind", KINDS)
def test_the_direct_start_gives_what_the_typed_line_gave(world, kind, mode):
    tmp, env, out = world
    argv, clean = command(kind, mode, tmp / "settings.json"), mode == "role"
    before = seen(["/bin/zsh", "-lic", typed_line(argv, PAIRS, clean)], env, tmp, out)
    after = seen(herdr_core.start_line(argv, PAIRS, clean), env, tmp, out)
    assert after == before
    assert after["argv"] == argv[1:]
    assert ("FROM_THE_TERMINAL" in after["env"]) is not clean
    if clean:
        assert set(after["env"]) - {"PWD", "SHLVL"} <= {*multiplexers.BASICS, *(p.split("=", 1)[0] for p in PAIRS)}
        assert after["env"]["PATH"]  # expanded by the wrapper's login shell, not passed as the text $PATH
```

2. Run it. It must pass on a Mac. Then break `start_line` once on purpose (drop `clean_env(())` from the clean script), see the role cases fail, and put it back (learning: break the check once). If a case fails for a real reason, fix `start_line` in `herdr_core.py` and record it as a deviation. The typed simulation `zsh -lic <line>` stands for today's line typed into hc's interactive login shell; say so in the report.

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_core_start.py`

## Task 4

**Manuals say the Herdr app start types nothing**

**Exists because:** Agents read `engine/AGENTS.md` and `docs/muster/` before they change the engine. Left as they are, the manuals describe a typed start and an open terminal before the agent, so the next change rebuilds the typed path (learning: docs that still said "typed" were missed twice).

**Model:** haiku

**Files:**
- `engine/AGENTS.md`
- `docs/muster/architecture.md`

**Interfaces taken/given:** Takes the names `start_line`, `create`, `start_agent`, `open_tab` and `AFTER` from Task 2, and the live gate `HC_LIVE=1` from Task 5. Gives nothing to code.

**Steps, test first:**

1. Run the Verify command. It fails: there is no `## Herdr app start` heading.

2. In `engine/AGENTS.md`, add this section between `## Orca terminal delivery` and `## Agent inbox`:

```markdown
## Herdr app start

The herdr-core adapter types no start line. `start_agent` makes the agent's terminal with one `hc run … --json -- <argv>` (`start_line` in `muster/multiplexers/herdr_core.py`): the agent runs under the app's own wrapper `/bin/zsh -lic '"$@"; exec "$0" -li' /bin/zsh`, so while it runs it is the terminal's foreground, and when it exits a login shell stays, as before. A role start puts `env -i` with `clean_env`'s names inside that script, so the wrapper's login shell expands them as the typed line's shell did (`tests/test_herdr_core_start.py` holds both equal for each kind). `open_tab` makes no terminal on herdr-core. A live terminal of the run's name that runs the agent, shows no foreground yet or runs the wrapper is waited on; one whose foreground is its own shell with no child process is ended and made again with the agent, and a finished one of that name is removed first; a shell with a child, or anything else, raises. An agent that exits at start raises with the screen's last lines. The wrapper is zsh, so a program found only through another shell's rc files (fish, bash) is not found. A typed line went through the person's zsh aliases and precmd hooks; the direct start does not. Orca keeps its typed `exec env …` start line and herdr TUI keeps `herdr agent start` (design `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, Open question 3). Live proof: `HC_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_core_live.py -n 0`.
```

3. In `docs/muster/architecture.md` :12, replace "opens a terminal, starts Claude with no task, and sends the brief as the first prompt" with "opens a terminal and starts the agent in it with no task (on herdr-core the terminal is made with the agent as its program, so nothing is typed), and sends the brief as the first prompt".

4. Run `grep -rn -i "typ" multiplexers/herdr-app.md` and check that no line says the Herdr app's start or `--task` is typed. The expected hit is line 33 ("never types into your terminal"): it is about the return report, not the start, and it stays. Change nothing there unless one does. In that case, check each flag against `herdr-app do space.new --help` first, and record it as a deviation.

**Verify:** `grep -q '^## Herdr app start' engine/AGENTS.md && bash hooks/glossary.test.sh engine/AGENTS.md docs/muster/architecture.md && bash hooks/multiplexers.test.sh`

## Task 5

**Live proof in the real Herdr app**

**Exists because:** The fake cannot show five things: that real hc accepts `--` and a 60 KB argument; that the real foreground is the agent; that a shell stays after exit; that the replacement works; and that the environment equals the typed line's inside a real hc terminal. Stages 1 and 2 found their plan gaps only live.

**Model:** sonnet

**Files:**
- `engine/tests/test_herdr_core_live.py`
- `engine/tests/contract/launch/herdr-core-direct.md` (new: the live run's record; `tests/test_launch_gate.py` reads only `gate.json` in that folder)

**Interfaces taken/given:** Takes `herdr_core.create`, `start_line`, `start_agent`, `get`, `agent`, `close_tab` and `end_step` (Task 2), and `muster.claude.command` (`muster/claude.py` :117). Gives the observations that Task 6 records.

**Steps, test first:**

1. **Change the gate.** Replace the module `pytestmark` (:21-24) with a decorator `LIVE = pytest.mark.skipif(…same condition…)`, as `tests/test_agent_inbox_live.py` :26 does. Put `@LIVE` on every live test, including the two that exist.

2. **Write one offline test, not marked `LIVE`. It fails first.**

```python
def payload():
    """60,000 bytes with every character a shell would read: quotes, backticks, $, backslashes and new lines."""
    unit = "a'b\"c`d$e\\f\ng h;i|j&k*l(m)n{o}p<q>r#s~t!u?"
    return (unit * (60000 // len(unit) + 1))[:60000]


def test_the_live_payload_holds_every_shell_character_and_is_60_kb():
    text = payload()
    assert len(text.encode()) == 60000 and all(c in text for c in "'\"`$\\\n;|&*(){}<>#~!?")
```

3. **Add the live tests.** Add `import secrets`, `import signal` and `import sys`. Each test first calls `herdr_core.create_worktree(clone, BRANCH, "main", PATH, "live")`, as the existing tests do (:96, :133): the autouse `leftovers` fixture removes the checkout before and after each test, and neither `create` nor `start_agent` makes it. Each uses a unique name `f"muster-live-{secrets.token_hex(3)}"`, works under `~/.cache/muster-hc-live` (never `/tmp`), and removes only its own terminals with `herdr_core.close_tab`. In every case, monkeypatch `herdr_core.send` to `pytest.fail("typed into a terminal")` (to show the start types nothing). The control terminal in step 3c uses `core.run(["hc", "send", …])`, never `herdr_core.send`.

   a. **`test_claude_starts_directly_plain_and_as_a_role`**, parametrized `mode` in plain, role:
      - Before the start: `sh("/bin/zsh", "-lic", "command -v claude")` must exit 0. Else `pytest.skip("claude is not found by /bin/zsh -lic: the wrapper is zsh")`.
      - argv: `claude.command("haiku", [], settings, None if mode == "plain" else ["Read"], cwd=PATH)`, with `settings` a file `{}` in `ROOT`.
      - `herdr_core.start_agent(name, "claude", name, argv, ["FORGE_LIVE=1"], clean=mode == "role", workspace=PATH, path=PATH)`.
      - If the agent is `blocked` at the trust dialog: read `hc read <name>`; press `hc keys <name> down` until a line matches `❯ Yes, I trust this (folder|repository)` (learning: "No, exit" is the first choice); press `enter`; wait until `herdr_core.agent(name)["agent_status"]` is in `READY`.
      - Assert:
        - `hc get` `.foreground.argv == argv`;
        - `.foreground.pid != .pid`;
        - `ps -o ppid= -p <foreground pid>` is the terminal pid (on the Mac, outside any wall);
        - `herdr_core.session(...)` is not used.
      - Then `os.kill(foreground pid, signal.SIGTERM)`. Wait up to 10 s until `.foreground.argv[0]` is `/bin/zsh` and `.foreground.pid == .pid`. Assert `state == "live"` and `herdr_core.agent(name) is None`.
      - Recovery: call `start_agent` again with the same arguments. Assert the terminal's `address` changed, the old address is not live, and the new foreground is the agent.

   b. **`test_a_60_kb_argument_passes_byte_exact`:** `herdr_core.create(PATH, PATH, name, herdr_core.start_line([sys.executable, "-c", "import hashlib,sys; open(sys.argv[1],'w').write(hashlib.sha256(sys.argv[2].encode()).hexdigest())", out, payload()], [], False))`. Wait for `out`. Assert the digest equals `hashlib.sha256(payload().encode()).hexdigest()`. If hc refuses it, record the largest size that passes (halve until one passes) and fail with it. Do not change code: herdr-core briefs go by the inbox, not argv.

   c. **`test_the_environment_equals_the_typed_lines_in_a_real_terminal`**, parametrized plain and role. Both sides run the same stand-in with the same pairs; the role case passes `clean=True` to both:

```python
STAND_IN = "import json,os,sys; json.dump(dict(os.environ), open(sys.argv[1],'w'))"
LIVE_PAIRS = ["GH_TOKEN=", "FORGE_LIVE=1", "ODD=a b"]


def saved(path, seconds=30):
    """The stand-in's dump, once it is whole."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            time.sleep(0.5)
    pytest.fail(f"nothing whole in {path} after {seconds} s")


@LIVE
@pytest.mark.parametrize("mode", ["plain", "role"])
def test_the_environment_equals_the_typed_lines_in_a_real_terminal(clone, monkeypatch, mode):
    from tests.test_herdr_core_start import typed_line

    herdr_core.create_worktree(clone, BRANCH, "main", PATH, "live")
    monkeypatch.setattr(herdr_core, "send", lambda *a, **k: pytest.fail("typed into a terminal"))
    clean = mode == "role"
    ctrl, new = f"muster-live-{secrets.token_hex(3)}", f"muster-live-{secrets.token_hex(3)}"
    files = {ctrl: ROOT / f"{ctrl}.json", new: ROOT / f"{new}.json"}
    try:
        herdr_core.create(PATH, PATH, ctrl)
        core.run(["hc", "send", "--json", "--", ctrl,
                  typed_line([sys.executable, "-c", STAND_IN, str(files[ctrl])], LIVE_PAIRS, clean)])
        herdr_core.create(PATH, PATH, new,
                          herdr_core.start_line([sys.executable, "-c", STAND_IN, str(files[new])], LIVE_PAIRS, clean))
        before, after = saved(files[ctrl]), saved(files[new])
        marks = {ctrl, new, herdr_core.get(ctrl)["address"], herdr_core.get(new)["address"]}
    finally:
        for name, path in files.items():
            herdr_core.close_tab(name)
            path.unlink(missing_ok=True)
    dropped = sorted(k for k in {*before, *after} if k in ("_", "SHLVL", "OLDPWD")
                     or any(m in str(d.get(k, "")) for m in marks for d in (before, after)))
    assert ({k: v for k, v in after.items() if k not in dropped} == {k: v for k, v in before.items() if k not in dropped}
            ), f"dropped {dropped}\nbefore {before}\nafter {after}"
```

   d. **`test_a_finished_terminal_of_the_name_is_made_again_with_the_agent`:**
      - `herdr_core.start_agent(name, "claude", name, ["claude", "--model", "haiku"], [], workspace=PATH, path=PATH)`. It returns at the trust dialog (`blocked`), as the existing end-to-end test shows.
      - `old = herdr_core.get(name)`; `os.kill(old["pid"], signal.SIGKILL)` (the terminal's own pid: the wrapper zsh). Wait up to 10 s until `herdr_core.get(name) is None` (the terminal is finished). If hc instead brings it back live with a shell, record that in the live file and go on: `start_agent` then takes the own-shell path.
      - Call `start_agent` again with the same arguments. Assert `herdr_core.get(name)["address"] != old["address"]`, its state is `live`, and `multiplexers.runs(<its .foreground.argv>, "claude")`.

4. **Run it live:** `HC_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_core_live.py -n 0`, with the Herdr window open.
   - A failure that is a code defect is fixed in `herdr_core.py` in this task and named as a deviation.
   - This run needs the Herdr app and network, so it is not the Verify.
   - Write the result to the new file `engine/tests/contract/launch/herdr-core-direct.md`:
     - the date;
     - versions: `hc --version`, `herdr-app --version`, `claude --version`;
     - one line per live case with `pass` or `fail` (and `skip` with its reason);
     - the 60 KB outcome, or the largest size that passed;
     - a last line that is exactly `Result: pass`, or `Result: partial — <cases not shown>`.
   - If the live run cannot run (no Herdr window), the file says `Result: partial — <the reason>`, and the task's report names it under "needs human".

**Verify:** `grep -q 'def test_the_live_payload' engine/tests/test_herdr_core_live.py && bash scripts/test-engine.sh tests/test_herdr_core_live.py`

## Task 6

**Records: learnings, deviations, and Open question 3 answered with the live proof**

**Exists because:** The design names stage 4 and its open question. Without the records, the next stage cannot see that the Herdr app now starts directly while Orca and herdr TUI still type, or what the live run showed.

**Model:** sonnet

**Files:**
- `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (ONLY the answer of Open question 3 and the end of `## Deviations`)
- `docs/learnings.md`

**Interfaces taken/given:** Takes each task's commits and reported deviations, and Task 5's live record `engine/tests/contract/launch/herdr-core-direct.md`. Gives nothing to code.

**Steps, test first:**

1. Run the Verify command. It fails.

2. In the design, append an answer to Open question 3 (:85), on the same item after its text: "Answer (2026-12-20, stage 4):".
   - The Herdr app can: `hc run … -- <argv>` under the app's own wrapper. Give the live results of Task 5 with versions:
     - the foreground is the agent;
     - a shell stays after exit;
     - the replacement works;
     - the environment is equal, plain and role;
     - the 60 KB result, or the size that passed.
   - Orca cannot: it writes the start command to the shell's pty; `orca terminal create --command` is typed; `agent launch --prompt` has no argv. It keeps `exec env …`.
   - herdr TUI is not shown: `layout.apply` has a pane `command` but no CLI, and no live test ran without the human's yes. It keeps `herdr agent start` and `herdr pane run`.
   - The first prompt stays on the inbox (claude, pi, omp), and Codex keeps its typed prompt until stage 3.

3. Append one line per task to the end of `## Deviations`, in the existing shape: `- Stage 4 T<n> commit <sha> — deviation: <what differed from this plan, or none> — not fixed: <issue link or none>`. Write six lines, T1 to T6. The T6 line has no sha yet, so it says `- Stage 4 T6 commit (this one) — deviation: … — not fixed: …`. The T5 line names any live failure and its fix, and the `Result:` line of `engine/tests/contract/launch/herdr-core-direct.md`.

4. In `docs/learnings.md`, add a section `## direct-start-herdr-app (PR #<n>, 2026-12-20)` with one line per lesson, in the `<what happened> → <rule>` shape. Include at least:
   - the 1 s with no foreground after `hc run`;
   - the wrapper zsh as the foreground while it reads its rc files;
   - `--json` placed after `--` reaching the program;
   - any live surprise from Task 5.

5. Run `bash hooks/glossary.test.sh` (whole repository) once before the commit.

**Verify:** `test "$(grep -c '^- Stage 4 T' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md)" -ge 6 && grep -q '^## direct-start-herdr-app' docs/learnings.md && grep -q '^Result: ' engine/tests/contract/launch/herdr-core-direct.md`

## Not in this plan

- **Orca (`engine/muster/multiplexers/orca.py`)** keeps its typed `exec env …` start line. It cannot start a program directly.
- **herdr TUI (`engine/muster/multiplexers/herdr.py`)** keeps `herdr agent start` and `herdr pane run`. A live test of `layout.apply` needs the human's yes, because a test server must not touch the person's saved workspaces.
- **The first prompt in argv.** Claude, pi and omp take it by the inbox. Codex keeps its typed prompt until stage 3.
- **Launch gate rows for herdr-core.** `tests/contract/launch/gate.json` opens routes per kind and mode. The direct start is one behaviour for every kind, held by `tests/test_herdr_core_start.py` and the launch tests. A herdr-core key would also mean changing `tests/test_launch_gate.py` :16 for no new proof.
- **`take_pane`'s note "recorded pane … is gone; opening a new tab".** On herdr-core it can now appear after a crash between `take_pane` and `take_agent`, because no terminal exists yet. It is harmless (`open_tab` makes nothing and is safe to repeat). Change its words only if a person finds it misleading.
- **What the app does with a kept terminal after its own restart.** The `--keep` help text says it comes back with the agent's resume command or a shell. No live case restarts the Herdr app or its core: it is the person's running app.
- **GLOSSARY.md "Agent inbox"** still says "pi or omp" after stage 2. That belongs to stage 2's records, not here.
- **`multiplexers/herdr-app.md` and `home/herdr-app.js`** already start with `--argv … --task …`, and no sentence says the task is typed.

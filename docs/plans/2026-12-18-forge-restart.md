# forge restart

Goal: one command, `forge restart [home|relay] [--agents]`, restarts web Home (launchd agent `com.forge.home`) and `muster serve`, and with `--agents` every idle relay agent, so nobody has to remember `launchctl kickstart …` or kill `muster serve` by hand.

**Design:** `docs/decisions/2026-12-18-forge-restart.md`

Branch: `feat/forge-restart`

Whole-feature verify: `python3 scripts/install.test.py && node --test home/*.test.js && bash scripts/test-engine.sh tests/test_serve.py && bash hooks/glossary.test.sh && (cd engine && uv run ruff check muster tests)`

Records followed: `docs/decisions/2026-12-16-forge-update.md` (the launcher, `Machine`, an update restarts nothing live); `docs/decisions/2026-12-14-acp-relay.md` (serve keeps no state, a relay is its own process); `docs/learnings.md` line 1327 (never stop a process by name: the socket gives the listener's pid), line 1328 (one lock before stopping a shared server), line 1318 (a long-running engine process drops a request field it does not know), line 1042 (a serve restart must not close chats). Rules for every task: `AGENTS.md`; `engine/AGENTS.md` for tasks 1 and 2 (the socket protocol is private to `muster/relay.py` and `muster/serve.py`; never run pytest from the repository root). No AI attribution in any commit message.

## Task 1
**`muster serve --restart` stops the running server and starts a new one**

- **Exists because:** nothing stops `muster serve` today but a kill by hand, and the forge side must not import the engine, so it needs a command to run.
- **Model:** sonnet
- **Files:** `engine/muster/relay.py`, `engine/muster/serve.py`, `engine/muster/cli.py`, `engine/tests/test_serve.py`, `docs/muster/reference.md`.
- **Interface given:** the command `muster serve --restart`: prints nothing and exits 0 when a new server answers a ping; prints one line with the reason and exits 1 otherwise. Task 3 runs it.
- **Pattern followed:** `start_again` in `engine/muster/relay.py` (the `serve-restart` lock, then `stop_server()`, then `call`, which starts a server when none is up). Tests follow `old_then_new` and `test_the_server_process_is_found_from_its_socket_and_never_this_process` in `engine/tests/test_serve.py`: in the `world` fixture the server is a thread of the test process, so the real `stop_server` refuses there ("runs in this process"); a test monkeypatches `relay.stop_server` with a function that calls `world.stop_server()`.

Steps, test first:

1. In `engine/tests/test_serve.py`, after `test_a_restarted_server_answers_for_a_relay_started_before`, add three tests:
   - `test_serve_restart_stops_the_server_and_starts_a_new_one(world, monkeypatch)`: `relay.call({"op": "ping"})` first (one server in `world.server`); `monkeypatch.setattr(relay, "stop_server", world.stop_server)`; `assert relay.restart_server() == 0`; keep `old = world.server[0]` before the call; after it `len(world.server) == 1`, `world.server[0] is not old` (`World.stop_server` clears the list, and `World.spawn` appends the new server's thread) and `relay.call({"op": "ping"}) == {"ok": True}`.
   - `test_serve_restart_with_no_server_starts_one(world)`: no ping first; `assert relay.restart_server() == 0`; a ping then answers. (The real `stop_server` raises `FileNotFoundError` or `ConnectionRefusedError` from `server_pid` when nothing listens; the function treats both as "none up".)
   - `test_serve_restart_says_why_when_the_old_server_stays(world, monkeypatch, capsys)`: ping first; patch `relay.stop_server` to raise `core.CommandError("process 1 did not stop")`; `assert relay.restart_server() == 1`; `"did not stop" in capsys.readouterr().out`; `len(world.server) == 1`.
2. In `engine/muster/relay.py`, after `start_again`, add:

   ```python
   def restart_server(args=None):
       """muster serve --restart: end the running server, if one is up, and start one with this code. Relays are their
       own processes and keep running. Under the lock start_again takes, so two restarts never stop each other's server."""
       core.lock_path("serve-restart").parent.mkdir(parents=True, exist_ok=True)
       lock = os.open(core.lock_path("serve-restart"), os.O_CREAT | os.O_RDWR, 0o600)
       try:
           fcntl.flock(lock, fcntl.LOCK_EX)
           try:
               stop_server()
           except (FileNotFoundError, ConnectionRefusedError):
               pass  # no server is up
           call({"op": "ping"})  # starts one
       except (OSError, core.CommandError) as error:
           print(f"muster serve was not started again: {error}")
           return 1
       finally:
           os.close(lock)
       return 0
   ```

   `FileNotFoundError` and `ConnectionRefusedError` are subclasses of `OSError`; the inner `except` must stay inside so they are caught first.
3. `engine/muster/cli.py` line 33 maps `"serve": ("serve", "serve")`, so `muster serve` calls `serve.serve(args)` with the parsed arguments. In `engine/muster/serve.py`, first lines of `serve(args=None)`'s body, after the docstring: `if getattr(args, "restart", False): return relay.restart_server()` (two lines). `serve.py` already imports `relay`.
4. In `engine/muster/cli.py`, the line (near line 150) `sub.add_parser("serve", help="the process that starts relays and carries requests to them")` gains `.add_argument("--restart", action="store_true", help="end the running server and start a new one; relays keep running")` (the pattern of `.add_argument("--dry-run", action="store_true")` near line 39).
5. In `docs/muster/reference.md`, in the `muster serve` row (line 24), after the sentence "It keeps the code it started with." add: "`muster serve --restart` ends the running one and starts a new one with the installed code; relays keep running."
6. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the lines you added.

**Verify:** `bash scripts/test-engine.sh tests/test_serve.py`

## Task 2
**`muster relay restart <id> --idle` restarts a running relay only when it is idle**

- **Exists because:** `muster relay restart` refuses a running relay and `muster relay end` deletes the relay's record (`serve.end` unlinks `<id>.json`), so a caller outside the engine cannot restart a running agent and keep its chat.
- **Model:** sonnet
- **Files:** `engine/muster/relay.py`, `engine/muster/serve.py`, `engine/muster/cli.py`, `engine/tests/test_serve.py`, `docs/muster/reference.md`.
- **Interface given:** `muster relay restart <id> --idle` exits 0 and prints nothing when the relay was idle and runs again with the same id and session. It prints `not idle` and exits 1 when the relay is running but in a turn, starting, or holding waiting messages; the relay keeps running. Every other refusal prints its own reason, exit 1. Without `--idle` nothing changes. Task 3 runs it and matches the exact text `not idle`.
- **Pattern followed:** `serve.end` (ask the relay's socket, then wait with `reap()` up to `END_WAIT`), `serve.restart`, and `Relay.handle` in `relay.py` (the `op == "end"` branch). Tests follow `test_restart_loads_the_old_session_and_ends_a_live_agent_group` (uses `world.argvs`, `wait_state`, `started(repo)`).

Steps, test first:

1. In `engine/tests/test_serve.py`, after `test_start_passes_the_model_and_restart_keeps_it`, add:
   - `test_restart_idle_restarts_a_running_idle_relay_and_keeps_its_record(world, repo)`: `id = started(repo)`; `wait_state(id, "idle")`; `before = relay.registry(id)`; `assert relay.call({"op": "restart", "id": id, "idle": True}, timeout=30) == {"ok": True, "id": id}`; `wait_state(id, "idle")`; `len(world.argvs) == 2`; the last `world.argvs` entry has `--id` = `id` and `--load` = `before["session"]`; `relay.registry(id)` is not None at the end.
   - `test_restart_idle_refuses_a_relay_in_a_turn_and_leaves_it_running(world, repo)`: `id = started(repo)`; `assert relay.call({"op": "send", "id": id, "text": "ASK"})["ok"]` (the fake agent `engine/tests/fake_acp.py` asks for a permission on the text `ASK`, as in `test_a_request_is_answered_with_the_once_option` of `engine/tests/test_relay.py`); `wait_state(id, "blocked")`; then `relay.call({"op": "restart", "id": id, "idle": True}) == {"ok": False, "why": "not idle"}`; `len(world.argvs)` is unchanged (no second relay was started), `relay.registry(id)["state"] == "blocked"`, and `relay.call({"op": "send", "id": id, "text": "more"})["ok"]` (the relay still takes requests: it did not set `ending`). In the `world` fixture a relay is a thread of the test process, so its `pid` is the test's own and proves nothing.
   - `test_restart_idle_refuses_from_the_record_before_it_asks_the_relay(world, repo, monkeypatch)`: an idle running relay; rewrite its registry file with `state` = `"working"` (`core.save_json(relay.folder() / (id + ".json"), {**relay.registry(id), "state": "working"})`), and in a second pass with `state` `"idle"` and `"queued": 1`; each time the call answers `{"ok": False, "why": "not idle"}`, `len(world.argvs) == 1`, and a `send` to the relay still answers ok. This is the guard for a relay that runs code from before this change (learning 1318).
   - In the existing `test_restart_loads_the_old_session_and_ends_a_live_agent_group` the last assert (`still running: end it first` without `idle`) stays as it is: it is the test that the old refusal did not change.
2. `engine/muster/relay.py`, `Relay.handle`, the branch `if op == "end":` becomes:

   ```python
            if op == "end":
                if request.get("idle") and (self.state != "idle" or self.queue):
                    return no(NOT_IDLE)
                self.ending = True
                return {"ok": True}
   ```

   and beside `TRACK_CHANGED = …` add `NOT_IDLE = "not idle"`. The check is inside `with self.lock:`, so a turn cannot start between the check and `self.ending = True`. `self.queue` is checked too: a relay can be `idle` with messages waiting (`next_queued` holds them while `branch_refusal()` is true), and `finish()` drops the queue.
3. `engine/muster/serve.py`:
   - `Handler.handle`: `return self.reply(restart(entry, request.get("expected_track")))` becomes `return self.reply(restart(entry, request.get("expected_track"), bool(request.get("idle"))))`.
   - `def restart(entry, expected_track=None):` becomes `def restart(entry, expected_track=None, idle=False):`, and its two lines

     ```python
        if track.alive(entry.get("pid"), entry.get("started")):
            return no("still running: end it first")
     ```

     become

     ```python
        running = track.alive(entry.get("pid"), entry.get("started"))
        if running and not idle:
            return no("still running: end it first")
     ```

     and further down, inside the `try:` that holds the folder lock, between the `folder_busy` refusal (`if why: return no(why)`) and `if ours(entry.get("agent_pgid"), entry.get("at")):`, add:

     ```python
            if running:  # last: every refusal above leaves the relay running
                why = end_idle(entry, expected_track)
                if why:
                    return no(why)
                entry = relay.registry(entry["id"]) or entry  # the session the relay saved as it ended
     ```

     The end must be the last step before `launch`: `check_folder`, the track checks, `folder_lock` and `folder_busy` can each refuse, and a relay ended before a refusal would stay ended. `folder_busy(top, id)` skips the relay's own id, so a running relay does not block its own restart. When a relay ends, its `finish()` saves the registry file with `state` `gone` and its `session`, and the file is written before the socket goes; nothing deletes it here (only `serve.end` does).

   - Add above `restart`:

     ```python
     def end_idle(entry, expected_track=None):
         """End a running relay that is idle and keep its registry file, for restart. None, or why it still runs. The
         recorded state is read first: a relay with code from before the idle check ends whatever it is doing."""
         id = entry["id"]
         if entry.get("state") != "idle" or entry.get("queued"):  # the only guard for a relay with older code
             return relay.NOT_IDLE
         request = {"op": "end", "idle": True}
         if expected_track is not None:
             request["expected_track"] = expected_track
         try:
             answer = relay.ask(sock(id), request)
         except core.CommandError as error:
             return str(error)
         if not answer.get("ok"):
             return answer.get("why") or "the relay refused to end"
         stop = clock() + END_WAIT
         while track.alive(entry.get("pid"), entry.get("started")) and sock(id).exists():  # as end() waits: the file is written before the socket goes
             if clock() >= stop:
                 return "the relay did not end"
             reap()  # a relay that is our child stays a zombie, and so alive, until it is polled
             sleep(0.05)
         return None
     ```

     The kill of a left-over agent group (`ours(...)`, which checks the group is this relay's agent; in the tests the agent is the real `fake_acp.py` subprocess, as in `test_restart_loads_the_old_session_and_ends_a_live_agent_group`) and `launch` with `entry.get("session")` run unchanged after it. `wait_socket` already ignores the old relay's registry file through `began`.
4. `engine/muster/cli.py`, in the loop that adds `watch … restart` (near line 129), after `p.add_argument("--track", …)`: `if name == "restart": p.add_argument("--idle", action="store_true", help="restart a running relay too, when it is idle; refused with: not idle")`. `engine/muster/relay.py`, in the function `verb` only (not the other `expected_track` line near line 956): after its two `expected_track` lines (`if command in ("send", "answer", "cancel", "end", "unqueue", "restart") and args.track is not None:` and the line under it) add `if command == "restart" and args.idle: request["idle"] = True`.
5. `docs/muster/reference.md`, the `muster relay restart <id>` row (line 33): the command cell becomes `muster relay restart <id> [--idle]`, and its text gains: "With `--idle` it also restarts a running relay, only when that relay is idle: the relay ends, keeps its record and its chat, and starts again; a relay in a turn answers `not idle` and keeps running."
6. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the lines you added.

**Verify:** `bash scripts/test-engine.sh tests/test_serve.py`

## Task 3
**`forge restart [home|relay] [--agents]` in the launcher**

- **Exists because:** this is the command the person asked for; without it they still type `launchctl kickstart -k gui/$(id -u)/com.forge.home` and kill serve by hand.
- **Model:** sonnet
- **Files:** `scripts/forge_update.py`, `scripts/install.test.py`, `README.md`, `skills/update/SKILL.md`. `scripts/forge` (the bash launcher) needs no change: it passes every argument to `forge_update.py`.
- **Interfaces taken:** `muster serve --restart` (task 1) and `muster relay restart <id> --idle` with the refusal text `not idle` (task 2); `muster relay list --json` prints `{"relays": [{"id", "kind", "cwd", "track", "state", …}]}` with `state` one of `starting|idle|working|blocked|gone` or null. The muster relay commands print a refusal's reason on stdout and exit 1.
- **Facts about `Machine` (`scripts/forge_update.py` lines 57-116):** `m.run(argv, timeout=120, cwd=None)` returns `(returncode, stdout)`; stderr is dropped; `(127, "")` on OSError, `(124, "")` on timeout. `m.which(name)` returns an absolute path or `None`. `m.uid` is the user id. No allowlist restricts commands. `launchctl print gui/<uid>/com.forge.home` exits 0 when the agent is loaded (`checkout_home`, lines 438-462, is the pattern for the service name and `cwd=Path("/")`).
- **Tests:** plain functions with `@test` in `scripts/install.test.py`; `load_updater()` loads the module; `class Fake` (lines 35-65) is the stand-in: `Fake(bins=…, runs={tuple_prefix: (status, text)})`, `m.calls` records `("run", argv)`, an unmatched command answers `(1, "")`, `uid` is 501, `which(name)` gives `"/bin/" + name` for a name in `bins`. Read `Fake` first and use its real constructor arguments. Model test: `update_cli_and_ref_lookup` (lines 1530-1553), including `patch.object(u, "Machine", side_effect=AssertionError("constructed before parsing"))` around the argument cases.

Steps, test first:

1. Add these tests to `scripts/install.test.py`, after `update_cli_and_ref_lookup`. `H` is `"gui/501/com.forge.home"`; `rows` collects `out`:
   - `restart_usage`: under the `Machine` patch above, `main(["restart", "--help"])` is 0 and prints `USAGE`; `["restart", "both"]`, `["restart", "home", "relay"]`, `["restart", "home", "--agents"]`, `["restart", "--agents", "--agents"]` are each 2 with `USAGE`. With `patch.dict(os.environ, {"MUSTER_RELAY": "r1"})`, `["restart", "--agents"]` is 2 and the rows hold `USAGE` and a line containing `--agents cannot run inside an agent`; the same with `MUSTER_PANE`. With `MUSTER_RELAY` set, `["restart"]` (no `--agents`) is not refused. Clear both variables (`patch.dict(os.environ)` then `os.environ.pop("MUSTER_RELAY", None)` and the same for `MUSTER_PANE`) in every other test of this task, because the suite may itself run inside an agent. `restart` reads `os.environ`, not `Fake.environ`.
   - `restart_both`: `Fake` with `muster` and `launchctl` in `bins` and `m.ok(("launchctl", "print", H), ("launchctl", "kickstart", "-k", H), ("/bin/muster", "serve", "--restart"))` → `main(["restart"], m, rows.append) == 0`, rows == `["restarted: Web Home (com.forge.home)", "restarted: muster serve (relays keep running)"]`, and the run calls are exactly print, kickstart, serve --restart in that order (no `relay list`).
   - `restart_one_part`: `["restart", "home"]` runs no muster command; `["restart", "relay"]` runs no launchctl command.
   - `restart_not_installed_and_failures_keep_going`: `launchctl print` answers `(113, "")` and `muster` is not in `bins` → exit 1, rows == `["not installed: Web Home (run scripts/install-home.sh, or stop and start your own server)", "not installed: muster"]`, kickstart never run. Then print 0 but kickstart `(5, "")`, and serve --restart `(1, "muster serve was not started again: process 9 did not stop\n")` → exit 1, rows == `["failed: Web Home (launchctl kickstart exit 5)", "failed: muster serve (muster serve was not started again: process 9 did not stop)"]`.
   - `restart_agents`: `relay list --json` answers 0 with five relays: `a1` idle (kind `claude`, `track` `/w/feat-one`, cwd `/w/feat-one/sub`), `b2` working (kind `omp`, track null, cwd `/w/feat-two`), `c3` gone, `d4` idle (kind `claude`, track null, cwd `/w/feat-four`) whose restart answers `(1, "not idle\n")`, `e5` idle (kind `pi`, track null, cwd `/w/feat-five`) whose restart answers `(1, "a relay already runs in this folder: zz\n")`. `Fake.run` answers by the longest tuple prefix in `runs`, so key each answer by its whole command, such as `("/bin/muster", "relay", "restart", "d4", "--idle")`. `main(["restart", "relay", "--agents"])` → exit 1 (because of `e5` only), rows ==
     ```
     restarted: muster serve
     restarted: relay a1 (claude, feat-one)
     skipped: relay b2 (omp, feat-two; not idle, run again when it is idle)
     skipped: relay d4 (claude, feat-four; not idle, run again when it is idle)
     failed: relay e5 (a relay already runs in this folder: zz); if it ended, start it again: muster relay restart e5
     ```
     and the restart commands run are exactly `["/bin/muster", "relay", "restart", <id>, "--idle"]` for a1, d4, e5 (none for b2 or c3). The same list without `e5` → exit 0. `relay list` answering `(1, "")` or text that is not JSON → exit 1 with the row `failed: relay agents (muster relay list --json could not be read)` after `restarted: muster serve`. When `serve --restart` fails, no `relay list` runs. `main(["restart", "--agents"])` also restarts Home first.
   - In `update_checkout_integrations_links_and_home` (lines 1783-1810) the asserted hint text changes (step 4): every assert there on the text `launchctl kickstart -k gui/501/com.forge.home` in `rows` (lines 1796 and 1809) asserts `forge restart home` in `rows` instead; line 1806 (`"kickstart" not in rows` when the agent is unloaded) becomes `"forge restart" not in rows`; line 1800 (an update never runs a kickstart command, read from `m.calls`) stays as it is. In `installed_forge_launcher_smoke` (near lines 3878-3880) the expected usage text for `update --help` and `update --bad` becomes the new first usage line if the test compares more than a substring; read it and keep it passing.
2. `scripts/forge_update.py`: `USAGE` becomes

   ```python
   USAGE = ("usage: forge update [--check]\n"
            "       forge restart [home|relay] [--agents]\n"
            "  restart: web Home (home) and muster serve (relay), or the one named; relay agents keep running.\n"
            "  --agents: also restart each relay agent that is idle; one that is not idle is skipped.")
   ```

3. Add above `main`:

   ```python
   def last_line(text):
       lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
       return lines[-1] if lines else ""


   def restart_home(m, out):
       service = f"gui/{m.uid}/com.forge.home"
       if m.run(["launchctl", "print", service], cwd=Path("/"))[0] != 0:
           out("not installed: Web Home (run scripts/install-home.sh, or stop and start your own server)")
           return False
       status, _ = m.run(["launchctl", "kickstart", "-k", service], cwd=Path("/"))
       if status != 0:
           out(f"failed: Web Home (launchctl kickstart exit {status})")  # Machine.run keeps no stderr
           return False
       out("restarted: Web Home (com.forge.home)")
       return True


   def restart_agents(m, muster, out):
       """Restart each idle relay agent. The engine checks idle again itself: its refusal "not idle" is a skip."""
       status, text = m.run([muster, "relay", "list", "--json"])
       try:
           relays = json.loads(text)["relays"] if status == 0 else None
       except (ValueError, KeyError, TypeError):
           relays = None
       if not isinstance(relays, list):
           out("failed: relay agents (muster relay list --json could not be read)")
           return False
       ok = True
       for relay in relays:
           if not isinstance(relay, dict) or relay.get("state") == "gone" or not isinstance(relay.get("id"), str):
               continue
           id = relay["id"]
           folder = Path(str(relay.get("track") or relay.get("cwd") or "")).name
           name = f"relay {id} ({relay.get('kind')}, {folder}"
           skipped = f"skipped: {name}; not idle, run again when it is idle)"
           if relay.get("state") != "idle":
               out(skipped)
               continue
           status, text = m.run([muster, "relay", "restart", id, "--idle"])
           if status == 0:
               out(f"restarted: {name})")
           elif last_line(text) == "not idle":
               out(skipped)
           else:
               out(f"failed: relay {id} ({last_line(text) or f'exit {status}'}); "
                   f"if it ended, start it again: muster relay restart {id}")
               ok = False
       return ok


   def restart_relay(m, out, agents):
       muster = m.which("muster")
       if muster is None:
           out("not installed: muster")
           return False
       status, text = m.run([muster, "serve", "--restart"])
       if status != 0:
           out(f"failed: muster serve ({last_line(text) or f'exit {status}'})")
           return False
       out("restarted: muster serve" + ("" if agents else " (relays keep running)"))
       return restart_agents(m, muster, out) if agents else True


   def restart(argv, m, out):
       """forge restart [home|relay] [--agents]. Every named part is tried, also after one failed."""
       agents = "--agents" in argv
       names = [arg for arg in argv if arg != "--agents"]
       inside = agents and (os.environ.get("MUSTER_RELAY") or os.environ.get("MUSTER_PANE"))
       if names not in ([], ["home"], ["relay"]) or argv.count("--agents") > 1 or (agents and names == ["home"]) or inside:
           out(USAGE)
           if inside:
               out("forge restart: --agents cannot run inside an agent; run it in your own shell")
           return 2
       m = Machine() if m is None else m
       done = [restart_home(m, out)] if names != ["relay"] else []
       if names != ["home"]:
           done.append(restart_relay(m, out, agents))
       return 0 if all(done) else 1
   ```

   Check that `json`, `os` and `Path` are already imported at the top of the file; add an import only when one is missing. In `main`, after the existing `--help` branch and before the `argv not in (["update"], …)` check, add:

   ```python
       if argv == ["restart", "--help"]:
           out(USAGE)
           return 0
       if argv[:1] == ["restart"]:
           return restart(argv[1:], m, out)
   ```

   `restart` takes no update lock: it changes no file.
4. In `checkout_home`, the line `out(f"  If Web Home still uses old code, restart it manually: launchctl kickstart -k {service}")` becomes `out("  If Web Home still uses old code, restart it: forge restart home")`. In `uv_receipt`'s `report` (near line 666) the text `existing muster serve and relay processes keep their imports` becomes `existing muster serve and relay processes keep their imports until forge restart relay (add --agents for idle relay agents)`; search `scripts/install.test.py` for `keep their imports` and update each asserted string the same way.
5. `README.md`: after the paragraph that starts "The update covers Forge integrations already installed on this machine" (line 68) add the paragraph:

   > `forge restart` restarts web Home (the launchd agent `com.forge.home`) and `muster serve`, so both load the code now on disk. `forge restart home` or `forge restart relay` restarts one. Relay agents keep running. `forge restart --agents` (or `forge restart relay --agents`) also restarts each relay agent that is idle and keeps its chat; an agent that is not idle (in a turn, or with a message waiting) is skipped, and the command names it so you can run it again later. Run it with the launcher's full path, as for the update: `"$HOME/.local/bin/forge" restart`.

   On line 95 ("Upgrading from the old docked Home"), "run `launchctl kickstart -k gui/$(id -u)/com.forge.home`" becomes "run `"$HOME/.local/bin/forge" restart home` (or `launchctl kickstart -k gui/$(id -u)/com.forge.home`)".
6. `skills/update/SKILL.md`, last paragraph: after the sentence "Report what changed or could not be checked or updated, and any manual reloads the command lists." add: "When web Home or `muster serve` still runs old code and the user asks for a restart, run `"$HOME/.local/bin/forge" restart` (`home` or `relay` for one); add `--agents` only when the user asks to restart relay agents, and never from inside a relay agent." Then run `bash hooks/multiplexers.test.sh` (a skill must name no multiplexer command; this text names none) and `bash hooks/glossary.test.sh`.

**Verify:** `python3 scripts/install.test.py`

## Task 4
**Home's "different code" warning and Home's rules name `forge restart home`**

- **Exists because:** the warning in web Home is where the person reads the restart command; it still shows only the long launchctl line.
- **Model:** sonnet
- **Files:** `home/page.js`, `home/events.test.js`, `home/track.test.js`, `home/AGENTS.md`, `AGENTS.md`.
- **Interface taken:** the command `forge restart home` (task 3). No code interface.

Steps, test first:

1. `home/events.test.js` (lines 169-170, test "code changes reach open Home and Track streams and render restart guidance") and `home/track.test.js` (lines 267-268): add an assert beside each existing `launchctl kickstart` assert that the same text matches `/forge restart home/` (in `track.test.js`: `/<aside class="rail">[\s\S]*forge restart home/`). Keep the existing asserts. Run `node --test home/events.test.js home/track.test.js`: the new asserts fail.
2. `home/page.js` line 331, `codeWarning`: the note's text becomes exactly: `Home is running different code than its checkout. Restart Home on the server machine: run forge restart home (for launchd; the same as launchctl kickstart -k gui/$(id -u)/com.forge.home); for a manually started server, stop and rerun its original command.` Change nothing else on the line.
3. `home/AGENTS.md`: on line 53, "restart the server so it loads the new code and assets: `launchctl kickstart -k gui/$(id -u)/com.forge.home` for the launchd install" becomes "restart the server so it loads the new code and assets: `forge restart home` (`launchctl kickstart -k gui/$(id -u)/com.forge.home`) for the launchd install". On line 55, "restart a launchd install with `launchctl kickstart -k gui/$(id -u)/com.forge.home`" becomes "restart a launchd install with `forge restart home` (`launchctl kickstart -k gui/$(id -u)/com.forge.home`)".
4. Root `AGENTS.md`: in the bullet that starts "- Install script:", append at its end: " `forge restart [home|relay] [--agents]` (the launcher, `scripts/forge_update.py`) restarts web Home's launchd agent and `muster serve` (`muster serve --restart`); `--agents` also restarts each idle relay agent (`muster relay restart <id> --idle`), and skips one that is not idle (design `docs/decisions/2026-12-18-forge-restart.md`)."
5. Run `bash hooks/glossary.test.sh`.

**Verify:** `node --test home/events.test.js home/track.test.js`

## Not in this plan

Restarting an agent that is in a turn; `forge update` restarting anything by itself; a restart button in Home; Orca's service and the Herdr core; Linux/systemd. Reasons are in the design's **Cut and why**.

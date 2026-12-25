# Rex multiplexer adapter

**Goal:** forge skills and muster can open, observe and close an agent in Rex, and each agent kind opens in muster only after its live check passed.

**Design:** `docs/decisions/2026-12-25-build-the-rex-multiplexer-adapter.md`

**Branch:** `feat/build-the-rex-multiplexer-adapter`

**Verify the whole feature:** `bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && bash hooks/track.test.sh && node --test hooks/inbox.test.mjs && python3 scripts/install.test.py && bash scripts/test-engine.sh`

The last part, the whole engine suite, takes about 2 minutes in parallel; start it in the background and wait for it.

Followed: the tmux adapter on both sides (`multiplexers/tmux.py`, `engine/muster/multiplexers/tmux.py`, `take_tmux` in `engine/muster/launcher.py`); `docs/decisions/2026-12-18-multiplexer-adapters-2.md` (PR 5 deviations); `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`; the sections "tmux-adapter", "tmux-harness-parity", "tmux-codex-role", "remove-typed-input" and "one-run-id" of `docs/learnings/multiplexers.md`. External evidence is in the design (Rex docs, and facts verified here). Two facts found after approval: a Rex session stays after its program exits, and labels are not unique. So each session that forge or muster makes gets a label of its own (`forge-<kind>-<8 hex>`, `muster-<hash>`), every command targets full IDs, and a close also ends each session that has such a label and no block left. The address keeps the six fields of the design. Both sides write the address the same way: `json.dumps` with the keys in the order `server, instance_id, host_id, block_id, pid, started` and `separators=(",", ":")`; `server` is the `endpoint` string of `whoami`, unchanged.

## Task 1
**Forge helper `multiplexers/rex.py`**

**Exists because:** without it a skill has no way to prove that it is in a Rex block, start a worker there with no typed input, or close only its own block.

**Model:** `sonnet`

**Files:** new `multiplexers/rex.py`, new `multiplexers/rex_test.py`. Gives the CLI that Task 2's `rex.md` names. Imports nothing from `engine/`; standard library only.

Rex facts for this task (verified on Rex 1.0.1, 2026-12-25; `rex help <command>` prints the rest):
- Every call uses full IDs (`session:<uuid>`, `block:<uuid>`). Labels are not unique: two sessions with one label make a label target exit 3.
- `rex --autostart=false -S <endpoint> whoami --json` → `{"endpoint","pid","instance_id","host_id","started_at",…}`. With no `-S`, `rex` uses `$REX_SERVER`, else the person's own local server. Exit 4: no server.
- `rex -S <endpoint> new <label> --shell=none -c <dir> --json -- <argv…>` → `{"session_id","initial_windows":[{"window_id","block_ids":["block:…"]}]}`. A program that cannot start exits 1 and makes no session.
- Exit 3 from `block inspect` or from `block call` means the block is gone (absent), when `whoami` just answered with the saved `instance_id`. Pass `--short=false` to every `ls` and `block ls` call so IDs are whole.
- `rex --autostart=false -S <endpoint> block call -b <block_id> process` → `{"child":{"pid","name","path","argv0","cwd"},"foreground":{…same keys…},"last_exit":…}`. Exit 3: the block is gone.
- `… block call -b <block_id> program_status` → `{"records":[{"state","kind"?,"msg"?,"app","owner":{"pid","name"}}]}`; states: idle, working, blocked, done, error.
- `… block inspect <block_id> --json` → `{"session_id","block":{"block_id","host_id","label",…}}`. `… block ls -s <session_id> --json` → `{"blocks":[{"block_id","host_id","label",…}]}` (`--json` needs `-s`). `… ls --json` → `{"sessions":[{"session_id","label"}]}`.
- `… block close <block_id>` exits 0. `… kill <session_id>` ends a session. A session stays listed after its program exits.
- Inside a block the environment has `REX_BLOCK=block:<uuid>` (and `REX_SERVER` only on some servers).
- A private server for tests: `rex server run --listen unix://<dir>/s --state-dir <dir>/state --restore=false --config /dev/null` (foreground; stop with `rex --autostart=false -S unix://<dir>/s server stop`). Keep `<dir>` short: a Unix socket path is at most 104 bytes on macOS.
- `msg` and `title` in a `program_status` record are base64 of UTF-8 text.
- With `--shell=none` the program gets the Rex server's environment, not the caller's. `--env PATH` on `rex new` or `rex run` copies the caller's `PATH` into the new block, so the agent's program is found.
- A session is found by its label only through `ls --json`: exactly one session with that label, else unknown.
- Forbidden everywhere (they type into a terminal): `rex send`, `rex send-key`, `rex block send`, `rex block send-key`, `rex block call … write`.

**Steps, test first.** Copy the structure of `multiplexers/tmux.py` (`command` :27, `start_time` :34, `detect` :324, `owned` :360, `guarded` :399, `descends` :440, `launch` :468, `main` :562) and the test style of `multiplexers/tmux_test.py` (`unittest`, module loaded with `importlib`, `command` patched with `side_effect` lists; copy `test_launch_tells_a_claude_its_mode`, `test_launch_diagnostics_are_fixed`, `test_cli_launch_failure_redacts_inputs`, `test_launch_waits_for_a_starting_agent`).

1. Write `rex_test.py` first, with these cases against a patched `rex.command`: an address round trip; `observe` returns the row for a live block, `None` for exit 3 from the same `instance_id`, and raises for exit 4, for a changed `instance_id`, for malformed JSON and for a block whose `host_id` differs from the server's; `detect` refuses when `REX_BLOCK` is unset, when the reporter does not descend from the block's child, and when the child is not the agent kind; `launch` builds the argv below for each kind and mode, never contains a forbidden command, and raises `LaunchUncertain` with a fixed text; `close` refuses a changed row and verifies absence afterwards; a nested agent (a second process of an agent kind in the block's foreground group) makes `owned` refuse; the row that `launch` prints goes through `observe` and `close` unchanged (six fields, nothing more); the printed address equals this literal for the fixture row: `{"server":"unix:///tmp/r/s","instance_id":"i","host_id":"h","block_id":"block:01a2ad95-7d80-7261-bb46-06ba2206bef4","pid":7,"started":"Fri Dec 25 14:00:00 2026"}`; a `rex new` that times out or prints bad JSON raises `LaunchUncertain` that names the session label; every CLI failure prints a fixed line that echoes no input and exits 1. Add one live class that skips unless `shutil.which("rex")`: it starts a private server (facts above) in a `tempfile.mkdtemp(dir="/tmp")` folder, sets `REX_SERVER`, launches `/bin/sleep 600` through `launch_argv`, checks `observe`, closes, checks absence and that `ls --json` lists no `forge-` session, and stops the server in `addCleanup`. The private server is started with `env={"PATH": "/usr/bin:/bin", "HOME": …}` plus the folder of `rex`, so the test proves that the caller's `PATH` reaches the block.
2. Implement `rex.py`:
   - `command(*args, env=None, deadline=None)`: `subprocess.run(["rex", "--autostart=false", *args], capture_output=True, text=True, timeout≤10)`; returns the completed process. `start_time(pid)`: as tmux.py (`ps -o lstart=` with `LC_ALL=C TZ=UTC0`).
   - `server(endpoint=None)` → `{"server","instance_id","host_id"}` from `whoami --json` (`-S endpoint` when given).
   - `observe(row)` → the row `{"server","instance_id","host_id","block_id","pid","started"}`, `None` (absent), or raises `ValueError("rex: <fixed stage>")` (unknown). One `whoami` then one `block inspect` (for `host_id`) then one `block call process`; absent only when `whoami` succeeded with the saved `instance_id` and `block inspect` or the block call exits 3, or the child's pid or start time differs from the row.
   - `detect(kind, reporter)`: needs `$REX_BLOCK`; builds the row from `server()`, the block's `process.child` and `start_time`; returns it only when `owned` passes, else `None`.
   - `owned(row, kind, reporter=None)`: the child is the agent of that kind (its `argv0`/`name`, or node, bun or python running it, as `tmux.py owned` decides), the reporter descends from the child's pid, the child is the only member of its foreground process group except Claude's `caffeinate` child or one Codex server that matches `OWN_SERVER` (copy that rule and its helpers from `tmux.py owned` :360-397; read the group with `ps` wide output), and a second `observe` returns the same row.
   - `launch(endpoint, cwd, kind, model, brief, *, mode=None)`: the argv is `[kind]`, `--dangerously-bypass-approvals-and-sandbox` for codex, `--model <model>` when non-empty, `--`, the brief; codex gets the prefix `sh <this folder>/codex-start.sh`; claude gets the prefix `env FORGE_NEVER_ASK=1` at mode auto or yolo and `env -u FORGE_NEVER_ASK` at ask (same order as `tmux.py launch`). It runs `launch_argv(endpoint, cwd, argv, label)`, which calls `rex --autostart=false -S <endpoint> new <label> --shell=none --env PATH -c <cwd> --json -- <argv>` with the label `forge-<kind>-<8 hex>`. Then poll `owned` every 50 ms for 5 s (35 s for codex). It returns the six-field row. Every failure from the `rex new` call on (a timeout and bad JSON too) raises `LaunchUncertain("<label>; <fixed stage>")`; never retry.
   - `guarded(row, kind)`: `observe` + `owned`, then `block close <block_id>`, then `observe` must return `None`; then `sweep()`: for each session of `ls --json` whose label matches `^forge-(claude|codex|pi|omp)-[0-9a-f]{8}$` and whose `block ls -s <session_id> --json` lists no block, `kill <session_id>` (a failure of the sweep is ignored). A block that is already absent counts as closed, and the sweep still runs. Any other doubt raises "close uncertain".
   - `main()`: `detect <kind> <pid>` prints the row JSON; `observe <row-json>` prints `live`; `launch-worker <dispatcher-row-json> <dispatcher-kind> <return-address-json> <absolute-checkout> <worker-kind> <model-or-empty> <brief> [--mode <mode>]` verifies the dispatcher (`observe`, `owned`, and `harness.py validate`'s rule as `tmux.py verify_dispatcher` does) before and after, and prints the child row JSON; `close <row-json> <kind>` prints nothing; `send` is always refused. `--mode` is recognised by argument count, as `tmux.py` :564. Exit 0 or 1 only.

**Verify:** `PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/rex_test.py`

## Task 2
**Adapter file `multiplexers/rex.md`, Detect, and the Claude return-address tool**

**Exists because:** skills read only the adapter file and `README.md`; without them no skill finds Rex, and a Claude in Rex has no `forge_return_address` tool, so a worker could not report.

**Model:** `sonnet`

**Files:** new `multiplexers/rex.md`; `multiplexers/README.md`; `multiplexers/AGENTS.md`; `hooks/multiplexers.test.sh`; `engine/muster/claude_inbox/hooks/inbox.js` and its byte-equal copy `hooks/inbox.js`; `hooks/inbox.test.mjs`. Takes the CLI of `multiplexers/rex.py` from Task 1: `detect <kind> <pid>`, `launch-worker <dispatcher-row-json> <dispatcher-kind> <return-address-json> <absolute-checkout> <worker-kind> <model-or-empty> <brief> [--mode <mode>]`, `observe <row-json>`, `close <row-json> <kind>`.

**Steps, test first.**

1. In `hooks/multiplexers.test.sh`: set `ADAPTERS=(herdr-app herdr orca rex relay tmux)`; add `rex` and `REX_BLOCK` to both alternations of `FORBIDDEN` (:12); add `rex` to the Track loop (:56, needs `--bind` and `git rev-parse --show-toplevel`), to the `Claude at auto or yolo` loop (:83), and to the two loops at :98 and :104 (needs `harness.py report`, `forge_return_address`, `multiplexers/codex-start.sh`, `harness.py address codex`); add `|rex (block )?(send|send-key)|rex block call [^\`]*write` to `TYPED` (:146); after the `tmux_test.py` line (:165) add `PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/rex_test.py`. Run it: it fails.
2. Write `multiplexers/rex.md` with exactly these headings once each, in this order: `## Detect`, `## Open work`, `### Checkout`, `### Agent`, `## Return address`, `## Close`, `### A space you opened`, `### The space you are in`, `## One check`, `## Track`. Model the words on `multiplexers/tmux.md` (its claude/codex/pi/omp `launch-worker` paragraphs and its `harness.py report` Return address paragraph) and on `multiplexers/orca.md` :75-79 for Track. Content:
   - Detect: run `python3 <plugin>/multiplexers/rex.py detect <agent-kind> <agent-pid>` when `$REX_BLOCK` is set; keep its JSON as the address; a non-zero exit means this session is not in Rex: go on with the next item of Detect in `README.md`. Claude, pi and omp get the return address from the `forge_return_address` tool; codex from `python3 <plugin>/multiplexers/harness.py address codex`.
   - Checkout: the caller gives the path (the skill's ordinary Git checkout). One paragraph that starts `From a skill that is already in the track's worktree:` and says to use that checkout and make no other.
   - Agent: the `launch-worker` line with each argument separate; `<mode>` as **Claude at auto or yolo** in `README.md` says; a Codex worker runs through `multiplexers/codex-start.sh`; a brief over 12,000 bytes goes in a file in the checkout; never retry a failed launch; record the printed child address for the dispatch log.
   - Return address: the brief holds the return address JSON and the absolute helper path; the child's last action on every exit path is `python3 <plugin>/multiplexers/harness.py report <address-json> "<the report line>"`; exit 2 is uncertain and is never sent again.
   - A space you opened: `python3 <plugin>/multiplexers/rex.py close <child-address> <child-kind>`, then the ordinary `git worktree remove` without force; preserve work on any refusal. The space you are in: nothing to close; say so.
   - One check: `python3 <plugin>/multiplexers/rex.py observe <child-address>` once.
   - Track: as orca.md, with `muster track <--bind or --release> --multiplexer rex --pane "rex:<the Detect address JSON>" --agent <your-agent-kind> --reporter <agent-pid> --cwd "$(git rev-parse --show-toplevel)"`.
3. `multiplexers/README.md`: a table row between Orca and ACP relay (`| Rex | `multiplexers/rex.md` | `multiplexers/rex.py detect` proves ownership | Yes |`); in the Detect preamble, after the tmux sentences: when `$REX_BLOCK` is set and tmux was not proved, run `python3 <plugin>/multiplexers/rex.py detect <agent-kind> <agent-pid>`; a successful proof selects Rex, also over inherited tmux, Herdr and Orca variables (a Rex server passes its own environment to its blocks); when it refuses, do what the text says today (work in this session when tmux variables are present and unproved, else go on with the list). Change the sentence "If tmux variables are present and tmux ownership cannot be proved, work in this session" to allow that Rex check first. Add a list item after Orca: "Verified Rex (the check above) → `multiplexers/rex.md`"; renumber the list; one Helpers line for `multiplexers/rex.py`. `multiplexers/AGENTS.md`: add Rex to the Detect order sentence, `rex --help` to the "verify any flag" rule, and a short "Rex" section: address fields, full IDs only, nothing typed.
4. In `engine/muster/claude_inbox/hooks/inbox.js` `inMultiplexer` (:177) add `$.env.get('REX_BLOCK')` as one more literal alternative; copy the file to `hooks/inbox.js` (`cp`); add `REX_BLOCK` to the name list in `hooks/inbox.test.mjs` :211 and one case that the tool is registered with only `REX_BLOCK` set.

**Verify:** `bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && node --test hooks/inbox.test.mjs`

## Task 3
**Engine module `muster/multiplexers/rex.py`**

**Exists because:** muster picks a multiplexer by module name; without the module no run can live in Rex.

**Model:** `sonnet`

**Files:** new `engine/muster/multiplexers/rex.py`; new `engine/tests/test_rex.py`; `engine/muster/multiplexers/__init__.py` (`NAMES` :53 and the docstring's first lines); `engine/tests/test_multiplexers.py` (:22 error text, :42 list of terminal modules, and a `test_rex_is_a_multiplexer` copied from :107). Gives Task 4 these names: `NAME`, `FIELDS`, `PROVEN`, `proven`, `key`, `parse`, `endpoint`, `observe`, `pane`, `live`, `terminal_identity`, `same_incarnation`, `kind`, `panes`, `agent`, `role_agent`, `track_owner`, `discover`, `session`, `launch_direct`, `recover_direct`, `verify_origin`, `open_workspace`, `analysis_check`, `analysis_start`, `analysis_gone`, `quiet`, `close_argv`, `close_tab`, `remove_argv`, and the four worktree functions.

Rex facts for this task (verified on Rex 1.0.1, 2026-12-25; `rex help <command>` prints the rest):
- Every call uses full IDs (`session:<uuid>`, `block:<uuid>`). Labels are not unique: two sessions with one label make a label target exit 3.
- `rex --autostart=false -S <endpoint> whoami --json` → `{"endpoint","pid","instance_id","host_id","started_at",…}`. With no `-S`, `rex` uses `$REX_SERVER`, else the person's own local server. Exit 4: no server.
- `rex -S <endpoint> new <label> --shell=none -c <dir> --json -- <argv…>` → `{"session_id","initial_windows":[{"window_id","block_ids":["block:…"]}]}`. A program that cannot start exits 1 and makes no session.
- Exit 3 from `block inspect` or from `block call` means the block is gone (absent), when `whoami` just answered with the saved `instance_id`. Pass `--short=false` to every `ls` and `block ls` call so IDs are whole.
- `rex --autostart=false -S <endpoint> block call -b <block_id> process` → `{"child":{"pid","name","path","argv0","cwd"},"foreground":{…same keys…},"last_exit":…}`. Exit 3: the block is gone.
- `… block call -b <block_id> program_status` → `{"records":[{"state","kind"?,"msg"?,"app","owner":{"pid","name"}}]}`; states: idle, working, blocked, done, error.
- `… block inspect <block_id> --json` → `{"session_id","block":{"block_id","host_id","label",…}}`. `… block ls -s <session_id> --json` → `{"blocks":[{"block_id","host_id","label",…}]}` (`--json` needs `-s`). `… ls --json` → `{"sessions":[{"session_id","label"}]}`.
- `… block close <block_id>` exits 0. `… kill <session_id>` ends a session. A session stays listed after its program exits.
- Inside a block the environment has `REX_BLOCK=block:<uuid>` (and `REX_SERVER` only on some servers).
- A private server for tests: `rex server run --listen unix://<dir>/s --state-dir <dir>/state --restore=false --config /dev/null` (foreground; stop with `rex --autostart=false -S unix://<dir>/s server stop`). Keep `<dir>` short: a Unix socket path is at most 104 bytes on macOS.
- `msg` and `title` in a `program_status` record are base64 of UTF-8 text.
- With `--shell=none` the program gets the Rex server's environment, not the caller's. `--env PATH` on `rex new` or `rex run` copies the caller's `PATH` into the new block, so the agent's program is found.
- A session is found by its label only through `ls --json`: exactly one session with that label, else unknown.
- Forbidden everywhere (they type into a terminal): `rex send`, `rex send-key`, `rex block send`, `rex block send-key`, `rex block call … write`.

**Steps, test first.** The contract is the docstring of `engine/muster/multiplexers/__init__.py` :1-43. Copy `engine/muster/multiplexers/tmux.py` function by function (same signatures, same raise rules) and `engine/tests/test_tmux.py` (monkeypatch `native`, `processes`, `track.start_time`).

1. Write `tests/test_rex.py` first: address round trip and refusal of extra or missing keys; `observe` absent (exit 3 with the same `instance_id`; changed child pid or start time), unknown (`Unknown` on exit 4 unless `server_gone`, on other exit codes, on malformed JSON, on a foreign `host_id`), present; `agent` fills `agent_status` from a `program_status` record whose `owner.pid` is the agent's pid or a descendant (`error` maps to `blocked` with `reason`; `blocked` adds `reason` "<kind>: <msg decoded from base64>"), and `"unknown"` with no such record; `session` returns `(True, identity)`, `(False, None)`, `(None, None)`; `recover_direct` adopts only the exact saved launch; `quiet` raises `NotReady` for a live agent block; `close_tab` verifies absence and ends the saved session by ID; a finished agent (block absent) still gets its empty `muster-` session ended by `close_tab`; `key(row)` equals `"rex:"` + the literal `{"server":"unix:///tmp/r/s","instance_id":"i","host_id":"h","block_id":"block:01a2ad95-7d80-7261-bb46-06ba2206bef4","pid":7,"started":"Fri Dec 25 14:00:00 2026"}`; `discover` and every observation pass `--autostart=false`; no forbidden command in any `native` call.
2. Implement:
   - `NAME = "rex"`; `FIELDS = ("server","instance_id","host_id","block_id","pid","started")`; `PROVEN = frozenset()`; `proven(kind, mode)`. Address `"rex:" + compact JSON`; `key(row)`, `parse(address)` as tmux.py :58-76 (validate `block_id` against `^block:[0-9a-f-]{36}$` and `server` against `^unix:///`).
   - `endpoint(autostart=False)`: always the `endpoint` field of `rex whoami --json` (`rex` itself reads `$REX_SERVER`), never the variable's own spelling, so that the forge helper and the engine write the same `server` string. Only the launch path (`launcher.take_tmux`, Task 4) and `open_workspace` call it with `autostart=True` (then `whoami` runs without `--autostart=false` and may start the person's server, as `tmux new-session` does); `discover`, `panes` and every other reader never start a server. `native(endpoint, *args)`: `core.run(["rex", "--autostart=false", "-S", endpoint, *args], timeout=10, …)` in the style of tmux.py :79; it returns exit code and output so that exit 3 and 4 stay apart.
   - `server_gone(endpoint)`: true only when the socket file of the endpoint does not exist, or a `socket.AF_UNIX` connect to it raises `ConnectionRefusedError` or `FileNotFoundError`. A timeout or any other error is false (unknown). A server that answers with another `instance_id` than the address makes the block absent: an `instance_id` is one server process, so this needs no saved state and works in a new muster process after a restart of Rex. `observe(endpoint, block_id, *, proof=None)` by the rules of the tests; one `whoami`, one `block inspect`, one `block call process`. The row has the six `FIELDS` and every other key that `tmux.py observe` (:133-201) returns and `launcher.take_tmux` (:643-683) reads; read both and fill each key from these sources: `pane_id` is the block ID, `name` is the block's own label (`block.label` of `block inspect`), `origin` is the label of the block's session (`block inspect` gives `session_id`, `ls --json --short=false` gives its label), `cwd` and `workspace_id` are `process.child.cwd`, the command is `process.child.path` and `argv0`, the foreground is `process.foreground`.
   - `worktree_path`, `worktrees`, `create_worktree`, `open_worktree`: reuse `herdr_core`'s as tmux.py :32-35.
   - `launch_direct(endpoint, cwd, argv, *, session=None, name=None)` → the block ID, from `rex -S <endpoint> new <session> --shell=none --env PATH -c <cwd> --json -- <argv>` (`session` is the session's label), then `rex --autostart=false -S <endpoint> block rename <block_id> <name>` so that the block's label is the run's name (`launcher.take_tmux` requires `row["name"] == rec["name"]`, :647). The two calls are not one step: a block whose label is still `shell` is not adopted. `verify_origin(row)` gets only the row: its `origin` matches `^muster-[0-9a-f]+$` or the analysis label pattern, and exactly one session on `row["server"]` has that label. `recover_direct` also requires `origin == rec["rex_intent"]["session"]`. `recover_direct(rec)`: from `rec["rex_intent"]` (`{"session","server","env_file"}`, the same keys as `tmux_intent` with `server` for `socket`) and `rec["terminal"]`, by the rules of tmux.py :381-401; an intent with no saved pane raises `Unknown` ("uncertain") and never starts again.
   - `panes(workspace)`: for each session of `ls --json`, each block of `block ls -s`, keep those whose `process.child.cwd` is the checkout. `kind`, `agent`, `role_agent`, `track_owner`, `discover(kind, reporter)` (from `$REX_BLOCK`, then the same ownership proof), `session`, `quiet`, `remove_argv` as tmux.py.
   - `close_tab(address)`: guarded `block close` (a block already absent counts as closed), verify absence, then `sweep(endpoint)`: `kill <session_id>` for each session whose label matches `^muster-[0-9a-f]+$` or the analysis label pattern and that has no block left; "not found" from `kill` counts as ended; a failed sweep is logged and never fails the close. Known limit, to state in the module docstring: a run whose agent ended by itself is not closed by `close_tab` (`stopping.close_session` skips an absent pane), so its empty session stays until the next close on that server sweeps it. `open_workspace(cwd, label)`, `analysis_check`, `analysis_start`, `analysis_gone`, `close_argv`: as tmux.py :409-507, with a Rex session of one login-shell block (`rex new <label> -c <cwd> --json`, no `--shell=none`) and, for `analysis_start`, a new block `rex run -s <session_id> --shell=none --env PATH -c <cwd> --focus=false --json -- claude …` beside the shell (nothing typed into the shell). The record keeps the session label; `close_argv` returns `["rex", "--autostart=false", "-S", <endpoint>, "kill", <session_id>]` for the whole session (shell and Claude block), and `analysis_gone` is true only when no session has that label. `analysis_check` and `close_argv` work from that label: a Claude block that is already absent is accepted while exactly one session has the recorded label, so a workspace whose Claude exited can still be closed. For an analysis record, `analysis_check` lists every block of the recorded session, whatever its cwd, and raises `NotReady` when a block other than the recorded Claude block is not an idle shell (its program is not in `SHELLS`, or it has a child process); `tests/test_rex.py` has that case (a shell that left the folder and runs a command keeps the session). Resolve `claude` with `shutil.which` as tmux.py `analysis_start` does.
3. Add `"rex"` to `NAMES` and fix the three places in `tests/test_multiplexers.py`.

**Verify:** `bash scripts/test-engine.sh tests/test_rex.py tests/test_multiplexers.py`

## Task 4
**Engine wiring: launch, gate, track, cleanup, settings**

**Exists because:** the module alone is never called: the launcher, roles, track, cleanup and the settings each list the multiplexers they know, and Claude and Codex roles would open on Rex with no proof (`roles.multiplexer_refusal` checks `PROVEN` for tmux only).

**Model:** `opus`

**Files:** `engine/muster/launcher.py`, `roles.py`, `events.py`, `track.py`, `cleanup.py`, `conflicts.py`, `cli.py`, `configure.py`, `config.py` (comment); `engine/tests/contract/launch/gate.json`; new `engine/tests/test_launch_rex.py`, `engine/tests/test_rex_gate.py`, `engine/tests/test_cleanup_rex.py`; `engine/tests/test_launch_gate.py` (:15-18), `test_track.py` (:461), `test_track_sessions.py` (:623), `test_track_reply.py` (:914), `test_configure.py` (:225), `test_config.py` (:104). Takes the Task 3 names. Gives Task 5 `muster track --detect --multiplexer rex` and Task 7 the gate.

**Steps, test first.**

1. Tests first. `tests/test_launch_rex.py` is `tests/test_launch_tmux.py` for Rex (intent saved before creation; the env file is mode 0600 and consumed; no secret and no brief in any `rex` argv except the start file reference; an uncertain start is never replaced; `--resend` refused; with a kind that is not in `PROVEN`, `ensure` raises `LaunchFailure("refused", …)` and makes no checkout, no session and no file; the generated start script, run for real with a fake agent program, gives the agent the block's own `REX_BLOCK` and a `REX_SERVER`, and none inherited from muster's process). One test in `tests/test_launch_rex.py` drives `launcher.take_tmux` for a Rex record with the real `rex` module and only its `native`, `processes` and `track.start_time` faked, up to a saved pane. New `tests/test_cleanup_rex.py`, a copy of `tests/test_cleanup_tmux.py`: a live agent block gives `NotReady` and keeps the checkout; after its exit the checkout is removable and the record is dropped. `tests/test_rex_gate.py` copies `tests/test_tmux_gate.py` :275 (`PROVEN` equals the passing `plain` and `role` rows of the `rex` key). In `gate.json` add a `rex` key shaped like `tmux`: for each of claude, codex, pi, omp the rows `native`, `plain`, `role`, each `{"result":"not-run","version":"rex 1.0.1","observation":"Not run yet.","mode":"<row>"}`. Update `test_launch_gate.py` :15-18 to require the key `rex` with the four kinds, and add `rex` to the parametrized lists of the other test files.
2. `launcher.py`: make the tmux start serve both. Rename nothing public; add `DIRECT = ("tmux", "rex")` and use it at :790, :865-910, :1031-1056 and :1124-1172 wherever `NAME == "tmux"` now decides (keep `("orca", "tmux")` sites as `("orca", *DIRECT)`). In `take_tmux` (:595-683) take the per-multiplexer parts from the module: the intent key (`tmux_intent` or `rex_intent`), `multiplexer.socket_path()` or `multiplexer.endpoint(autostart=True)` (with no Rex server running, this starts the person's server before the intent is saved, as `tmux new-session` starts tmux), and the result of `launch_direct` (both return the new pane or block ID). For Rex the saved environment never holds a name that starts `REX_` (drop them from `inherited`). For a plain run (`rec.get("tools") is None`, the same condition as tmux's line) the start script (:634-642, the `python -c` child) then copies `REX_BLOCK`, `REX_BIN_DIR` and `REX_SERVER` from its own `os.environ` (the new block's), and sets `REX_SERVER` to the intent's endpoint when the block has none; this takes the place of tmux's `TMUX` and `TMUX_PANE` line (:640). A role gets none of them, as a tmux role gets no `TMUX`. In `ensure` (:1124), before `take_worktree`, a record of a `DIRECT` module whose `(kind, mode)` is not proven raises `LaunchFailure("refused", "<multiplexer> has no proven start for <kind> <mode>")` for Rex only (tmux keeps today's behaviour: every tmux row is proven). At :1033 the prefix test `("orca:", "tmux:")` gets `"rex:"`. `tmux_proven` becomes a check of the record's own module (`multiplexers.of(rec).proven(kind, mode)`).
3. `roles.py` :98-111: use `PROVEN` for every module that has `proven` (tmux and rex). `events.py` :198: add `rex` to `native`. `track.py`: :53, :1099, :1305 add `rex`; :756-761 call `multiplexers.get(name).analysis_start`; :1374-1378 `--detect` calls the named module's `discover` (`--multiplexer`, default tmux as today). `cleanup.py` :542, :575, :1229, :1287 and `conflicts.py` :272: the tmux branch covers `DIRECT`. `cli.py` :102 choices add `rex`; :117 help text. `configure.py` :15 add `rex`.
4. Run the whole tmux set too: nothing in it may change.

**Verify:** `bash scripts/test-engine.sh tests/test_launch_rex.py tests/test_cleanup_rex.py tests/test_rex_gate.py tests/test_launch_gate.py tests/test_launch_tmux.py tests/test_cleanup_tmux.py tests/test_tmux_gate.py tests/test_track.py tests/test_track_sessions.py tests/test_track_reply.py tests/test_configure.py tests/test_config.py tests/test_multiplexers.py`

## Task 5
**Track hook reports a Rex address**

**Exists because:** `hooks/track.sh` builds each agent event's address from environment variables and knows no Rex, so Home would show no agent of a Rex block on its track.

**Model:** `sonnet`

**Files:** `hooks/track.sh` (:47-56, :124-135, :179), `hooks/track.test.sh` (:20-21 fake `--detect`, :187-188), `hooks/AGENTS.md` (:13, :35 prose). Takes `muster track --detect --multiplexer rex --agent <kind> --reporter <pid>` from Task 4, which prints the `rex:` address or exits non-zero.

**Steps, test first.** Read "Track hook" in `hooks/AGENTS.md` first.

1. In `hooks/track.test.sh` add cases beside "tmux beats stale orca": with `REX_BLOCK` set and a fake `muster track --detect` that prints a `rex:{…}` address, the event has `multiplexer: "rex"` and that pane; with `REX_BLOCK` set and `--detect` failing, the event has no Rex address and falls back as today; with `TMUX` and `REX_BLOCK` both set, tmux is tried first and Rex only when tmux's detect fails; `MUSTER_RELAY` wins over both.
2. In `hooks/track.sh` add the Rex override directly after the tmux override (:124-134), same shape: only when `MUSTER_RELAY` is empty, `REX_BLOCK` is set and tmux did not prove; check the reporter's start time, run `muster track --detect --multiplexer rex --agent "$kind" --reporter "$native_reporter"`, check the start time again, then set `{multiplexer:"rex", pane:$pane}`. The tmux block's branch for a failed tmux detect (:131, the `elif` that returns 0 when no other multiplexer variable is set) must not return while `REX_BLOCK` is set: try Rex first, and keep that silent return when Rex fails too. Add `rex` to the `reporter_proven` skip (:135) and to the `--resolve` list (:179).

**Verify:** `bash hooks/track.test.sh`

## Task 6
**Installer offers Rex**

**Exists because:** `scripts/install.py` reads `there[key]` for every multiplexer, and a person who picks Rex needs `rex` installed and `multiplexer = "rex"` written.

**Model:** `sonnet`

**Files:** `scripts/install.py` (:23, :219, :674-676), `scripts/install.test.py` (:833-839), `docs/install.md` (:14). Read `scripts/AGENTS.md` first.

**Steps, test first.**

1. In `scripts/install.test.py` add `rex_only_installed_when_selected`, a copy of `tmux_only_installed_when_selected` (:833) with `rex`, and register it where that test is registered.
2. In `scripts/install.py`: add `("rex", "Rex")` after Orca in `MULTIPLEXERS`; add `"rex": m.which("rex")` to `there`; add after the tmux part: `Part("rex", "Install Rex", multiplexer("rex"), lambda m, a: present("rex", m.which("rex")), lambda m, a, ask: m.run(["brew", "install", "--cask", "rex-app"], timeout=600)[0] == 0)`. Existing defaults do not change: Rex is offered, never preselected.
3. `docs/install.md` :14: name Rex in the list.

**Verify:** `python3 scripts/install.test.py`

## Task 7
**Live checks, and the gate from their results**

**Exists because:** the design opens a `(kind, mode)` only after its live check passed; without this task muster refuses every start on Rex.

**Model:** `sonnet`

**Files:** new `engine/tests/test_rex_live.py`; `engine/tests/test_rex_gate.py` (one test); `engine/tests/contract/launch/gate.json` (the `rex` key); `engine/muster/multiplexers/rex.py` (`PROVEN` only); `docs/decisions/2026-12-25-build-the-rex-multiplexer-adapter.md` (append a `## Deviations` section with the three answers). Needs network and the installed logins of claude, codex, pi and omp: run it in a Full access session, one test process at a time (`-n 0`), niced.

Rex facts for this task (verified on Rex 1.0.1, 2026-12-25; `rex help <command>` prints the rest):
- Every call uses full IDs (`session:<uuid>`, `block:<uuid>`). Labels are not unique: two sessions with one label make a label target exit 3.
- `rex --autostart=false -S <endpoint> whoami --json` → `{"endpoint","pid","instance_id","host_id","started_at",…}`. With no `-S`, `rex` uses `$REX_SERVER`, else the person's own local server. Exit 4: no server.
- `rex -S <endpoint> new <label> --shell=none -c <dir> --json -- <argv…>` → `{"session_id","initial_windows":[{"window_id","block_ids":["block:…"]}]}`. A program that cannot start exits 1 and makes no session.
- Exit 3 from `block inspect` or from `block call` means the block is gone (absent), when `whoami` just answered with the saved `instance_id`. Pass `--short=false` to every `ls` and `block ls` call so IDs are whole.
- `rex --autostart=false -S <endpoint> block call -b <block_id> process` → `{"child":{"pid","name","path","argv0","cwd"},"foreground":{…same keys…},"last_exit":…}`. Exit 3: the block is gone.
- `… block call -b <block_id> program_status` → `{"records":[{"state","kind"?,"msg"?,"app","owner":{"pid","name"}}]}`; states: idle, working, blocked, done, error.
- `… block inspect <block_id> --json` → `{"session_id","block":{"block_id","host_id","label",…}}`. `… block ls -s <session_id> --json` → `{"blocks":[{"block_id","host_id","label",…}]}` (`--json` needs `-s`). `… ls --json` → `{"sessions":[{"session_id","label"}]}`.
- `… block close <block_id>` exits 0. `… kill <session_id>` ends a session. A session stays listed after its program exits.
- Inside a block the environment has `REX_BLOCK=block:<uuid>` (and `REX_SERVER` only on some servers).
- A private server for tests: `rex server run --listen unix://<dir>/s --state-dir <dir>/state --restore=false --config /dev/null` (foreground; stop with `rex --autostart=false -S unix://<dir>/s server stop`). Keep `<dir>` short: a Unix socket path is at most 104 bytes on macOS.
- `msg` and `title` in a `program_status` record are base64 of UTF-8 text.
- With `--shell=none` the program gets the Rex server's environment, not the caller's. `--env PATH` on `rex new` or `rex run` copies the caller's `PATH` into the new block, so the agent's program is found.
- A session is found by its label only through `ls --json`: exactly one session with that label, else unknown.
- Forbidden everywhere (they type into a terminal): `rex send`, `rex send-key`, `rex block send`, `rex block send-key`, `rex block call … write`.

**Steps.**

1. Write `tests/test_rex_live.py` as `tests/test_tmux_live.py` (:14-41 fixture, :402 gating, `test_live_plain_prompt` :409, `test_live_role` :519): the fixture skips when `rex` is missing, makes a `/tmp` temp folder and a scratch clone, starts the private server, sets `REX_SERVER` for the test, and stops the server in a finalizer. Tests that run wherever `rex` exists (stand-in programs, no model): direct launch gives a block whose child is the argv; exit of the child gives absent; a second server instance on the same socket path gives absent or unknown, never present; `close_tab` leaves no block and no session; an OSC 7501 report (`printf '\\033]7501;state=blocked:kind=question:app=x\\033\\\\'`) from the child shows in `agent()` with its decoded `msg` (send `msg=<base64 of "Apply?">`); a server stopped and started again on the same socket, read from a new Python process, gives absent for the old address; `open_workspace`, `analysis_start` with a stand-in for claude, then the `close_argv` command leave no session. Also add to `tests/test_rex_gate.py` the test `test_no_rex_row_is_not_run`: every `plain` and `role` row of the `rex` key has the result `pass` or `fail`. Tests behind `REX_LIVE=1` (real agents, parametrized over claude, codex, pi, omp): plain start with the prompt as start argument, hook receipt, Stop and one reply of a token; role start with the sandbox wrapper and the read and write boundary. On an ownership failure print the whole process tree.
2. Run `REX_LIVE=1 nice bash scripts/test-engine.sh tests/test_rex_live.py -n 0`. A failed case gets one second attempt, no more.
A case that could not run (no login for that kind) is recorded as `fail` with the reason, never `not-run`.
3. Forge side, each kind once, on the private server started with `PATH=/usr/bin:/bin`: run `python3 multiplexers/rex.py`'s `launch` function (through a short `python3 -c`) with the real agent and the brief "Reply with the word ready.", then `observe` (must print `live`), then `close`, then check that `rex ls --json` lists no `forge-` session. Write each kind's result in the design's `## Deviations`.
4. Write each result into `gate.json` (`pass` or `fail` for `plain` and `role`; the `native` row is `pass` when the kind stayed the block's direct child in the plain test, else `fail`; `version` is what `rex version` and the agent's `--version` print; the observation names no user name and no home path; a role `pass` contains the words "role argv"). Set `PROVEN` to exactly the passing `plain` and `role` rows. In your report list every kind and mode that failed, with the test's last lines. An empty `PROVEN` is not success: report the task as blocked.
5. Append to the design `## Deviations`: for each kind whether it stays the block's direct child under `--shell=none` (plain, role); which kinds sent OSC 7501 by themselves; whether a block of the person's default server has `REX_SERVER` (read it with `rex run --shell=none --wait -- /usr/bin/env` only if the person's default server already runs: `rex --autostart=false whoami` exits 0; else write "not checked: no default server ran").

**Verify:** `bash scripts/test-engine.sh tests/test_rex_live.py tests/test_rex_gate.py tests/test_launch_gate.py -n 0`

## Task 8
**Documents and the agent rules**

**Exists because:** an agent that changes Rex code later reads `engine/AGENTS.md` and the manual; without the rules there it would type into a block or widen the gate.

**Model:** `sonnet`

**Files:** `engine/AGENTS.md` (new section `## Rex ownership`); `engine/tests/test_rex_gate.py` (one test); `docs/muster/setup.md` (:96, :121, :141, new "Using Rex" after "Using tmux"), `docs/muster/reference.md` (:39, :49-51, :112), `docs/muster/architecture.md` (:137, :154), `docs/surfaces.md` (:144), `README.md` (:31, :82), `engine/README.md` (:56), root `AGENTS.md` (:12 mentions), `engine/skills/coordinate/SKILL.md` (:125-126) and its copy `skills/coordinate/SKILL.md` (read "Shared files" in `skills/AGENTS.md`: edit the source, then copy); `skills/setup/SKILL.md` (:62); `docs/learnings/multiplexers.md` (one section `## rex-adapter`).

**Steps, test first.**

1. In `tests/test_rex_gate.py` add a test copied from `tests/test_tmux_gate.py` :377: `engine/AGENTS.md` has the heading `## Rex ownership` and that section has the word `PROVEN`. It fails.
2. Write `## Rex ownership` (model: "## tmux ownership"): the address fields; full IDs, never labels; absent only from the same `instance_id`; the first prompt is the start argument and nothing is typed; starts open only for `PROVEN`, held equal to `gate.json`; the saved `session_id` ends the session; live proofs run with `REX_LIVE=1 bash scripts/test-engine.sh tests/test_rex_live.py -n 0`.
3. Add Rex beside each tmux mention in the listed documents, in the words of `GLOSSARY.md` (use "multiplexer", "block" only as Rex's own word with one explanation). "Using Rex" in `docs/muster/setup.md`: install (`brew install --cask rex-app`), `multiplexer = "rex"`, what opens (the `PROVEN` rows after Task 7), what does not (remote hosts, Web Home).
4. `docs/learnings/multiplexers.md` `## rex-adapter`: Rex labels are not unique, so use full IDs; a Rex session outlives its program, so save its ID and end it; `rex block ls --json` needs `-s`.

**Verify:** `bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash scripts/test-engine.sh tests/test_rex_gate.py tests/test_surfaces_doc.py`

## Not in this plan

Web Home adapter for Rex; remote hosts; `rex skill setup`; a pair gate; a Reviewers heading; Lua scripts and `rex events` waiters. The design's "Cut and why" gives the reasons.

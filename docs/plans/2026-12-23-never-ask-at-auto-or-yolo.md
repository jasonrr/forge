# Never ask for a permission at mode auto or yolo

**Goal:** a Claude agent that forge or the relay starts at mode `auto` or `yolo` never opens a permission dialog, and still can ask the person a real question (#880).

**Design:** `docs/decisions/2026-12-23-never-ask-at-auto-or-yolo.md`

**Branch:** `fix/never-ask-at-auto-or-yolo-880`

**Whole-feature verify:** `bash hooks/track.test.sh && bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh && python3 multiplexers/tmux_test.py && node --test home/*.test.js && nice -n 10 bash scripts/test-engine.sh -n 2`

**Machine rule, strict, for every agent:** run ONE heavy command at a time. Run the engine suite with `-n 2` at most, under `nice -n 10`. No background loops.

**The contract between the tasks:** the environment variable `FORGE_NEVER_ASK` with the value `1`. Any other value, or none, means "as before".

**Prior art followed:** `docs/learnings.md`: "Pass an agent's env as `env K=V <agent>`"; "`muster serve` keeps the environment of the shell that started it and gives it to every agent" (so `SESSION_VARS`); "clear the new variable in `engine/tests/conftest.py` and `scripts/test-engine.sh` in the same change"; "stderr is still an open pipe → Claude 2.1.340 ignores the decision it prints". `docs/decisions/2026-12-14-acp-relay.md` ("The held `PermissionRequest` hook and ACP's `session/request_permission` arrive together"). `docs/decisions/2026-12-17-home-harness-model-pickers.md` (how `relay start --model` was added).

## Task 1

**The hook denies at once when the agent never asks**

- **Exists because:** `hooks/track.sh` holds a `PermissionRequest` and reports it, so the row goes to Needs you for a dialog that ends by itself.
- **Model:** sonnet
- **Files:** `hooks/track.sh`, `hooks/track.test.sh`, new `engine/tests/contract/hooks/permission-auto.json`.
- **Interfaces:** reads `FORGE_NEVER_ASK` from its environment. Tasks 2, 3 and 4 set it.
- **Steps, test first:**
  1. Write the fixture: the payload that Claude Code 2.1.357 sent in auto mode, with neutral paths. Look at `engine/tests/contract/hooks/permission-background.json` for the shape of a fixture there, and keep the same outer keys when it has some. The payload: `{"session_id":"6a5f32d5-155b-4b44-8adf-e1b8529129c3","transcript_path":"/p/s.jsonl","cwd":"/w","prompt_id":"3d4932e8-0a31-439c-85cb-35cb5697264f","permission_mode":"auto","effort":{"level":"medium"},"model":"claude-sonnet-5-6","hook_event_name":"PermissionRequest","tool_name":"Bash","tool_input":{"command":"touch /w/x"}}`. A helper's payload has the key `agent_id` too. Note in it: with `permissions.denyInsteadOfPrompting` on, this event is still sent, and Claude waits for the hook.
  2. In `hooks/track.test.sh` add `FORGE_NEVER_ASK` to the `unset` line at the top. After the existing `EXIT2=1 held PermissionRequest` line add cases, with the file's helpers `held` and `none`, `$w` and `$dec`:
     - `FORGE_NEVER_ASK=1 held PermissionRequest` with the fixture's payload and `cwd` set to `$w`: `jq -e` on `$held_out` finds `.hookSpecificOutput.hookEventName=="PermissionRequest"`, `.hookSpecificOutput.decision.behavior=="deny"` and a non-empty `.hookSpecificOutput.decision.message`; `$log` is empty after `sleep 1`.
     - the same with `"agent_id":"child"` in the payload: the same denial, and an empty log.
     - the same with `cwd` set to `$main` (no linked worktree): the same denial.
     - `tool_name` `AskUserQuestion`, and again `ExitPlanMode`: `$held_out` is `$dec` and the log's first line is `hook permission`, as with no variable.
     - `"agent":"pi"` with `tool_name` `Bash`: `$held_out` is `$dec`. A payload with `"turn_id":"x"` (Codex): `fire` reports `hook ask` and prints nothing.
     - `FORGE_NEVER_ASK=0` with the fixture's payload: `$held_out` is `$dec`.
     - `permission_mode` `default`, `acceptEdits`, `plan`, and no such key: `$held_out` is `$dec`. `bypassPermissions` and `dontAsk`: the denial.
  3. In `hooks/track.sh`, move the line `payload="$(cat)"` to directly after `event="${1:-}"`, and add after it, before the `MUSTER_PANE` line:

```bash
# An agent that forge or the relay started at mode auto or yolo never asks for a permission (#880): Claude's auto mode
# opens a dialog that denies itself after 2 minutes, and no key of the payload tells it from one that waits for ever.
# So say no at once and report nothing. A question to the person (AskUserQuestion, a plan) is no permission: it goes on.
# Only in a permission mode that decides by itself: in the others Claude asks for ordinary work, and a no would stop it.
if [ "$event" = PermissionRequest ] && [ "${FORGE_NEVER_ASK:-}" = 1 ]; then
  no="$(jq -c --arg m "Denied by forge: this agent runs at mode auto or yolo, so nobody is asked for a permission. The command did not run. Do not retry it, and do not get the same effect another way. Go on with the rest of the work. If the work cannot go on without it, ask the person with AskUserQuestion; a subagent has no such tool and reports the denial to its parent." '
    select((.agent // (if has("turn_id") then "codex" else "claude" end)) == "claude")
    | select(.permission_mode as $p | ["auto", "bypassPermissions", "dontAsk"] | index($p))
    | select((.tool_name // "") as $t | $t != "" and $t != "AskUserQuestion" and $t != "ExitPlanMode")
    | {hookSpecificOutput: {hookEventName: "PermissionRequest", decision: {behavior: "deny", message: $m}}}' <<<"$payload")"
  [ -z "$no" ] || { printf '%s\n' "$no"; exit 0; }
fi
```

  4. Update the comment at the top of the file: it says that the script prints nothing with one exception; name this second one.

**Verify:** `bash hooks/track.test.sh`

## Task 2

**The relay takes a mode, keeps it, and rejects a permission request**

- **Exists because:** a relay agent has no other way to learn its mode, and `session/request_permission` reaches the relay beside the hook, so Home would still show Needs you.
- **Model:** sonnet
- **Files:** `engine/muster/relay.py`, `engine/muster/serve.py`, `engine/muster/cli.py`, `engine/tests/test_relay.py`, `engine/tests/test_serve.py`, `engine/tests/fake_acp.py`, `engine/tests/conftest.py`, `scripts/test-engine.sh`, `docs/muster/reference.md`.
- **Interfaces:** gives `muster relay start --kind K --cwd D [--model M] [--mode ask|auto|yolo]` to Task 3. Sets `FORGE_NEVER_ASK=1` for the hook of Task 1. The engine imports nothing from the forge side.
- **Steps, test first:**
  1. `engine/tests/conftest.py`: `os.environ.pop("FORGE_NEVER_ASK", None)` beside the two pops that are there. `scripts/test-engine.sh`: add `-u FORGE_NEVER_ASK` to its last line.
  2. Tests in `test_serve.py`, each a copy in shape of the `--model` test named: (a) as `test_start_passes_the_model_and_restart_keeps_it`: a start with `"mode": "yolo"` runs `relay run` with `--mode yolo`, the registry holds `"mode": "yolo"`, and a restart of a dead entry with `mode="yolo"` passes `--mode yolo` again; a dead entry with no `mode` key passes no `--mode`. (b) as `test_the_start_command_sends_the_resolved_path`: `--mode auto` puts `"mode": "auto"` in the request; `--mode ask` and no flag put no `mode` key in it, so an older server still starts it.
  3. Tests in `test_relay.py`, as `test_a_request_is_answered_with_the_once_option`: for a relay of kind `claude` with mode `yolo`, and again `auto`, a request whose `toolCall` has `"name": "Bash"` gets `reject_once` at once, no `request` event is emitted and the state is never `blocked`. The request is shown as before when: the mode is `ask` or none; the kind is `pi`; the name is `AskUserQuestion` or `ExitPlanMode`; the `toolCall` has no `name`. A request with no `reject_once` option gets the outcome `cancelled`. The same request is shown as before when the session's permission mode is `default`, and rejected again after a `current_mode_update` to `auto`. `fake_acp.py` finds its words with a substring test, so do not use a word that has `ASK` in it: add a branch of its own for a text that starts with `PERMIT ` and holds JSON, `PERMIT {"name": "Bash", "options": [...]}` (both keys optional; no `options` means `PLAIN`), and one for `MODE <id>`, which sends a `session/update` with `{"sessionUpdate": "current_mode_update", "currentModeId": "<id>"}`. Let its `session/new` and `session/load` answers carry `"modes": {"currentModeId": "auto"}` (claude-agent-acp sends that; check that no other test breaks, else send it only for a kind or flag of its own). Its `ENV` answer prints a fixed list of names: add `FORGE_NEVER_ASK` at the end. The `start` fixture of `test_relay.py` fixes `"kind": "fake"`: use `kw.pop("kind", "fake")`. One more test: the adapter's environment has `FORGE_NEVER_ASK=1` for claude at yolo, and has no `FORGE_NEVER_ASK` at `ask`, even when the relay's own environment holds it. Look in `test_relay.py` for the test that reads the adapter's environment (`SESSION_VARS`) and copy it.
  4. `relay.py`: add `"FORGE_NEVER_ASK"` to `SESSION_VARS`. Add `QUESTIONS = ("AskUserQuestion", "ExitPlanMode")`, `DECIDES = ("auto", "bypassPermissions", "dontAsk")` (Claude's permission modes that decide by themselves; in the others it asks for ordinary work, and a no would stop it) and the engine's one rule:

```python
def never_asks(kind, mode):
    """Whether an agent of this kind at this mode is never asked about: a Claude at auto or yolo (#880). Its hook
    (forge's hooks/track.sh) reads FORGE_NEVER_ASK and denies; the other kinds do not ask at all."""
    return kind == "claude" and mode in ("auto", "yolo")
```

     Also keep the session's permission mode, `self.permission_mode = None` in `__init__`: set it, with the lock held, in `open_session` from `result.modes.currentModeId` of the `session/new` or `session/load` answer, and in `updated` when `update.get("sessionUpdate") == "current_mode_update"` from `currentModeId`. Do not return early there: `updated` goes on as now.
  5. `Relay.__init__`, `serve_one` and `run` take `mode=None` as a last keyword; `save` and the "is not installed" entry in `run` write `"mode": self.mode` (`args.mode`). In `start`, after `env["MUSTER_RELAY"]`: `if never_asks(self.kind, self.mode): env["FORGE_NEVER_ASK"] = "1"`.
  6. `permission`: first in the `with self.lock` block:

```python
            if (never_asks(self.kind, self.mode) and self.permission_mode in DECIDES
                    and tool.get("name") and tool["name"] not in QUESTIONS):
                option = next((o["optionId"] for o in options if o.get("kind") == "reject_once"), None)
                self.send_rpc({"id": rpc, "result": {"outcome":
                    {"outcome": "selected", "optionId": option} if option else {"outcome": "cancelled"}}})
                return  # nobody is asked: no event, so the row stays Working
```

  7. `serve.py`: `"mode"` in `START_KEYS`; `launch(..., mode=None)` adds `["--mode", mode]` when given; `start` passes `request.get("mode")` after it refused a value that is not `ask`, `auto`, `yolo` or None; `restart` passes `entry.get("mode")` beside `model=entry.get("model")`. An older server answers `OLD_SERVER_SAYS` to the new key, and `relay.verb` then starts a new server: that path exists.
  8. `cli.py`: `--mode` with `choices=["ask", "auto", "yolo"]` on `relay run` and `relay start`. `relay.verb`: for `start`, `if args.mode in ("auto", "yolo"): request["mode"] = args.mode`.
  9. `docs/muster/reference.md`: add the flag where `muster relay start` and `muster relay run` are described, with one sentence: at `auto` or `yolo` a Claude agent is not asked about a permission; it is denied at once.

**Verify:** `bash scripts/test-engine.sh tests/test_relay.py tests/test_serve.py`

## Task 3

**Web Home starts a Claude with its mode**

- **Exists because:** Home's Start work, its row steps, Pause and the conflict agent start Claude with no mode in its environment, so those agents would still ask.
- **Model:** sonnet
- **Files:** `home/model.js`, `home/load.js`, `home/actions.js`, `home/server.js`, `home/adapter.js`, `home/herdr-app.js`, `home/relay.js`, and the tests `home/model.test.js`, `home/load.test.js`, `home/herdr-app.test.js`, `home/relay.test.js`. Read `home/AGENTS.md` first.
- **Interfaces:** takes `muster relay start --mode` from Task 2. `A.openAgent({ folder, on, argv, task, how, mode })` and each adapter's `open({ folder, argv, task, mode })`: `mode` is `"auto"` or `"yolo"` and is there only when the agent never asks; else the key is absent.
- **Steps, test first:**
  1. `model.test.js`, then `model.js` beside `modeOf`: `export const neverAsks = (key, mode) => key === "claude" && (mode === "auto" || mode === "yolo");` with a one-line comment that names #880.
  2. `load.test.js` (copy the `openAgent` cases near lines 454 and 830, with `fake` and its `opened[]`): claude with `mode: "yolo"` opens with `mode: "yolo"`; with `mode: "ask"` and a dev-loop text that says `mode: yolo` opens with no `mode` key; with no `mode` and `loop: "mode: auto"` opens with `mode: "auto"`; with no `mode`, no `loop` and a `script`, the dev-loop text is read and used; a text that cannot be read gives no `mode` key and the agent still opens; pi and codex with `mode: "yolo"` open with no `mode` key.
  3. `load.js` `openAgent`: a new option `mode = null`. Then:

```js
      const reads = agent.key === "claude" ? mode === null : model && MAPPED.includes(agent.key);
      const lines = loop ?? (reads && script ? await this.devLoopText(path, on, script) : null); // loop: the text the caller checked the pick against, so no second read can map the name to another model
      const at = mode ?? modeOf(lines ?? "");
```

     and pass `...(neverAsks(agent.key, at) ? { mode: at } : {})` to `A.openAgent`. Update the comment above the function: `mode` is the mode the person picked; null: the dev-loop file's.
  4. `server.js`: both `core.openAgent` calls of `/start` pass `mode`. `actions.js` `pause` and `step` pass `script` and `loop` already: no change, unless a test shows that one does not arrive. The conflict agent in `load.js` (`Resolve the conflict markers`): give its function a `script` option, pass it to `openAgent`, and pass it from its caller in `server.js`, which has `script`.
  5. `adapter.js`: `openAgent` forwards `mode` to `open` when it is there.
  6. `herdr-app.test.js`, then `herdr-app.js` `open`: with `mode` the argv in `--argv` starts `["env","FORGE_NEVER_ASK=1",…]`, before the agent's own argv; without it the argv is unchanged. Compute `codex` and `own` from `argv[0]` before the prefix is added.
  7. `relay.test.js`, then `relay.js` `open`: with `mode` add `"--mode", mode` after `--model`; without it the command is unchanged.

**Verify:** `node --test home/model.test.js home/load.test.js home/herdr-app.test.js home/relay.test.js home/start.test.js home/events.test.js home/contract.test.js`

## Task 4

**The multiplexers start a Claude with its mode**

- **Exists because:** /forge:start, /forge:plan and /forge:review-branch start Claude agents by the multiplexer files and by `tmux.py`, and those starts say nothing of the mode.
- **Model:** sonnet
- **Files:** `multiplexers/README.md`, `multiplexers/herdr-app.md`, `multiplexers/herdr.md`, `multiplexers/orca.md`, `multiplexers/tmux.md`, `multiplexers/tmux.py`, `multiplexers/tmux_test.py`, `hooks/multiplexers.test.sh`, `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.
- **Interfaces:** sets `FORGE_NEVER_ASK=1` for the hook of Task 1. The skills are not edited: each knows its mode, and reads `multiplexers/README.md` first.
- **Steps, test first:**
  1. `tmux_test.py` (copy `test_launch_success_unchanged`, `test_selected_launch_preserves_all_worker_arguments` and `test_launch_worker_launches_once_after_two_checks`): `launch(..., mode='yolo')` of a claude gives `['env', 'FORGE_NEVER_ASK=1', 'claude', …]`; a claude at `mode='ask'` gives `['env', '-u', 'FORGE_NEVER_ASK', 'claude', …]` (a tmux server that a never-ask agent started passes the variable on); `mode=None` and the kinds codex, pi and omp give the argv of today; `launch`, `launch-selected` and `launch-worker` take `--mode <mode>` as two last arguments; a mode that is not ask, auto or yolo is refused before anything starts; a call with no `--mode` works as before, also when its brief is the text `--mode`.
  2. `tmux.py`: `launch(..., *, remote=None, mode=None)`. After `args` is complete: `if kind == 'claude' and mode in ('auto', 'yolo'): args = ['env', 'FORGE_NEVER_ASK=1', *args]`, and for a claude at `ask` `['env', '-u', 'FORGE_NEVER_ASK', *args]`, with a comment that names #880. In `main`, for these three commands only, take the last two arguments off when `sys.argv[-2] == '--mode'` and the length is the command's own length plus 2, then use the existing length checks. `env` execs the agent, so `owned` sees the same process as before.
  3. `hooks/multiplexers.test.sh`: add a check that each of `herdr-app.md`, `herdr.md`, `orca.md` and `tmux.md` names `Claude at auto or yolo`, and that `multiplexers/README.md` has that heading and the text `FORGE_NEVER_ASK=1`. Follow the way the file checks headings now, and put the new heading where its check of headings allows it.
  4. `multiplexers/README.md`, new section `## Claude at auto or yolo`: "Know the mode before you start an agent: what the human said, else the `--mode` or `mode:` line you were given, else the `mode:` line that `bash <plugin>/hooks/dev-loop.sh` prints, else `ask`. At mode `auto` or `yolo`, start every Claude agent (a build agent, a reviewer, the agent of /forge:start) with `env FORGE_NEVER_ASK=1` in front of `claude`. In an argv JSON these are two elements, `"env","FORGE_NEVER_ASK=1"`, before `"claude"`. Forge's hook then denies each permission at once, so no dialog waits for the person. It does so only while Claude's own permission mode is auto, bypassPermissions or dontAsk: in another mode Claude asks for ordinary work, and those requests stay as they are. The agent can still ask a question with AskUserQuestion. A command that matches one of the person's own `permissions.ask` rules is denied too. At mode `ask`, and for codex, pi and omp, add nothing."
  5. `herdr-app.md` (**Agent**, its "From /forge:start" paragraph, **Reviewers**) and `herdr.md` (**Agent**, **Reviewers**): after the claude command, one sentence: "At mode `auto` or `yolo`, put the prefix of **Claude at auto or yolo** in `README.md` in front of it." Leave the existing argv text as it is: `home/contract.test.js` reads it.
  6. `tmux.md`: add `--mode <mode>` to the `launch-worker` and `launch-selected` lines, and point to the section.
  7. `orca.md`: `orca agent launch` takes no environment and no agent arguments (checked with `--help`, Orca 1.4.316). So at `auto` or `yolo` a claude starts as codex does there: `orca terminal create --worktree "path:<checkout>" --command 'env FORGE_NEVER_ASK=1 claude --model <resolved-model> -- "Read .forge-brief.md in this folder, delete it, then follow it."' --json`; the handle is `.result.terminal.handle`; leave `--model` out with no resolved model; from /forge:start use `.forge-start.txt` as the codex paragraph does. Say that Orca's own setting for new agents does not apply to this start, and that Claude takes its permission mode from the person's own Claude settings. At `ask`, and for pi and omp, `orca agent launch` stays. Do the same for a reviewer if `orca.md` starts reviewers, by a pointer to that line. `hooks/multiplexers.test.sh` refuses a typed start line that is not in its `ALLOWED_TYPED`, where each line must be in the files exactly once: write the claude line once, on its own indented line and without `--model`, say in words that `--model <resolved-model>` goes after `claude`, and add that exact line to `ALLOWED_TYPED`. Add the line to the list "What still types" in `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (about lines 90 to 95), which says now that claude on Orca starts only with `orca agent launch`.

**Verify:** `python3 multiplexers/tmux_test.py && bash hooks/multiplexers.test.sh && node --test home/contract.test.js`

## Task 5

**The documents, and the live proof**

- **Exists because:** the owner asked that the docs say what these modes deny, and for one live run that shows it.
- **Model:** sonnet
- **Files:** `AGENTS.md`, `home/AGENTS.md`, `hooks/README.md`, `skills/README.md`, `docs/decisions/2026-12-22-home-redesign.md`, `docs/learnings.md`, `engine/tests/contract/hooks/permission-auto.json`.
- **Interfaces:** none.
- **Steps:**
  1. `AGENTS.md`, in the bullet of `hooks/track.sh`, after the text about the held `PermissionRequest`: a Claude with `FORGE_NEVER_ASK=1` (set for each Claude that Home, a multiplexer file, `tmux.py` or `muster relay start --mode` starts at `auto` or `yolo`) gets a denial at once and nothing is reported; `AskUserQuestion` and `ExitPlanMode` are held as before; name the design file. `home/AGENTS.md`: one sentence where it describes `openAgent` or the adapters. `hooks/README.md`: the row of `track.sh`.
  2. `skills/README.md`, the row `mode` of the settings table: add "At `auto` and `yolo` a Claude agent that forge starts is never asked about a permission: the command is denied at once, also one that matches your own `permissions.ask` rules. It can still ask you a question."
  3. `docs/decisions/2026-12-22-home-redesign.md`, under item 5, one line: "Amended 2026-12-23 (#880): a Claude that forge starts at `auto` or `yolo` is never asked about a permission, so its row does not go to Needs you for a dialog that ends by itself. See `docs/decisions/2026-12-23-never-ask-at-auto-or-yolo.md`."
  4. `docs/learnings.md`, a new dated heading `## never-ask-at-auto-or-yolo (2026-12-23)`, one bullet a line: "`permissions.denyInsteadOfPrompting` still calls the `PermissionRequest` hook and waits for it, and takes `AskUserQuestion` out of the session → a held hook then hangs the agent, and the agent cannot ask the person; deny in the hook instead (Claude Code 2.1.357)."
  5. `GLOSSARY.md` and `hooks/routing.md` need no change: no word is new, and the routing block says nothing of permission prompts. Check both and say so in the report.
  6. **Live proof** (the build session does this itself, not a coder; one agent at a time; a cheap model). Start each with a scratch settings file that has `{"permissions":{"ask":["Bash(touch *)"]}}`, passed with `--settings`, and ask it to run `touch <scratch>/x`, then to start one subagent that does the same, then to call AskUserQuestion once:
     - a Claude started with `env FORGE_NEVER_ASK=1` in this branch's worktree, with this branch's plugin (`--plugin-dir <worktree>`): both commands are denied at once with forge's message, `muster status --json` never shows the run waiting for them, and the question's dialog opens;
     - a relay started with `muster relay start --mode yolo` from this branch's engine on a scratch `MUSTER_HOME`: `muster relay watch` prints no `request` event, and the agent goes on with its turn after the denial. `relay start` takes no `--settings`: put the `permissions.ask` rule in `.claude/settings.local.json` of a scratch git repository and start it there. Record which text the agent reads, forge's message or the adapter's "User refused permission to run tool". If it is the adapter's, write that in the design file;
     - one start through the Herdr desktop app, `herdr-app do space.new --folder <this worktree> --argv '["env","FORGE_NEVER_ASK=1","claude","--model","haiku","--","Say DONE."]' --focus false`: `hc ls --json` shows its `.agent` as claude or claude-code, which Home needs. Then end only that terminal and that space;
     - the Orca start line of Task 4, once, in this worktree, if `orca status --json` says Orca runs: the terminal shows Claude and the first prompt arrives. Close only that terminal.
     Write what was seen, with the versions, in the notes of `engine/tests/contract/hooks/permission-auto.json`. If something cannot run, write that; do not write that it passed.

**Verify:** `bash hooks/glossary.test.sh && bash hooks/track.test.sh && python3 -m json.tool engine/tests/contract/hooks/permission-auto.json`

## Not in this plan

- A state rule. Nothing new is reported to the engine, so `tests/test_state_walk.py` and `tests/test_track_walk.py` stay as they are.
- Codex, pi and omp.
- A Claude that a person starts by hand.

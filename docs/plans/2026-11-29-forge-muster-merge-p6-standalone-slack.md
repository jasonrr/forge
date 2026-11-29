# Plan: Slack without Hermes (`muster serve`)

> **Gated. Do not dispatch this plan until the human approves the trade-off below.**
>
> What is added: one always-on process on the machine (`muster serve`, kept alive by launchd or systemd), a Slack app of its own with a bot token and an app-level token stored on the machine (in the environment or in `$MUSTER_HOME/slack.env`, mode 600, readable by any agent that runs as you and is not shut in, as Hermes's tokens are today), and a second implementation of the channel host, which `engine/AGENTS.md` forbids until its rule is edited. What it buys: on a machine with no Hermes, a request arrives in Slack as a card with buttons, only an approver's tap counts, each run has its own thread with one status line, and every card is edited to its outcome. What stays Hermes-only: Telegram, the duplicate check before an automatic launch, the kanban board, cron, and a coordinator that is woken by itself. Without Hermes nothing wakes a reviewer: a finished build waits until the person's own session or bot reviews it, using the `coordinate` skill, and the thread says so once.
>
> Approval is recorded in this file, because a shut-in coder is handed one task and no dispatch brief. When the human says yes, the human, or the session they said it to, puts the date into the line below. An agent building this plan never does. Task 1 stops while it reads `YYYY-MM-DD`.
>
> Phase 6 approved by the human on YYYY-MM-DD

**Goal:** A machine with muster and no Hermes serves muster's existing Slack channel from one foreground process.

**Design:** `docs/decisions/2026-11-29-forge-muster-merge.md`, point 6: the last two bullets ("Channel host", "Slack without Hermes") and the first row of "Who may answer".

**Branch:** `feat/muster-serve`

**Depends on:** phase 5 (`docs/surfaces.md`, the channel host list and its test), through it phase 1b (`engine/` is edited only in forge, the manual is `docs/muster/`, muster's decisions are in `docs/decisions/`), and the human's separate yes. It consumes nothing from the agent-kinds work (phases A1 to A3).

**Verify (whole phase):** `bash scripts/test-engine.sh tests/test_serve.py tests/test_slack.py tests/test_gateway.py tests/test_channels.py tests/test_channel_host.py tests/test_conversation.py tests/test_core.py tests/test_standalone.py tests/test_standalone_e2e.py tests/test_inbox.py tests/test_cli.py tests/test_config.py tests/test_surfaces_doc.py && bash hooks/session-start.test.sh && node --test herdr/mods/forge/model.test.js && node --test show/*.test.mjs`

## Research

Roadmap items map to tasks like this. Item 1 (`muster serve`) is tasks 1 and 2: the rule must change before the code that breaks it exists. Item 2 (scan loop and pings) is tasks 3, 4, 5 and 6, split because each fixes one separate thing that is false or unsafe without Hermes. Item 3 (running it) is task 2 (tokens, settings, lock) and task 8 (units, docs). Item 4 (acceptance, live run) is task 7 and the Live run section.

Engine paths are written `engine/<path>` and were read in the clone at the same `<path>`, at `1d2616c`. The cutover brings agent-kinds pull request 1, which moves lines in `core.py` and `config.py` by a few. Where a step names a line, find it by the code it quotes. Hermes paths are under `~/.hermes/hermes-agent/`. Engine tests run from the repository root as `bash scripts/test-engine.sh <pytest args>` (phase 1). Its default `-k` is replaced by one the caller gives.

- **What the Slack channel takes from its host.** Four `ctx` members and the factory's two arguments: `ctx.register_platform_handler("slack", factory)` and `ctx.register_slack_action_handler(ACTIONS, on_action)` (`engine/muster/channels/slack.py:62-67`), `ctx.get_config` (`engine/muster/gateway.py:49`, `engine/muster/config.py:55-57`), `ctx.spawn_task` (`engine/muster/gateway.py:63`, `:385`, `engine/muster/channels/slack.py:414`, `engine/muster/channels/shared.py:49`), then `factory(app, adapter)`, which keeps `app.client` and `adapter` (`slack.py:70-85`). `adapter` is used once, for `format_message`, and the code already falls back when it is missing (`slack.py:115-116`). Phase 5's plan lists these in a docstring section "The host" in `engine/muster/channels/__init__.py` and tests them in `engine/tests/test_channel_host.py`.
- **How Hermes supplies them**, which `serve` copies call for call: `get_config` (`hermes_cli/plugins.py:266`), `spawn_task` (`:425`), `register_slack_action_handler` (`:812`), `register_platform_handler` (`:831`). The Slack adapter builds `AsyncApp(token=...)` (`plugins/platforms/slack/adapter.py:1806`), wires each action through a wrapper named `(ack, body, action)` because Bolt fills listener arguments by name and passes `None` for a name it does not know (`adapter.py:1701-1720`), starts `AsyncSocketModeHandler(app, app_token).start_async()` as a task (`:1234-1236`) and stops with `close_async()` (`:1261`). Imports: `adapter.py:19-21`. Hermes pins `slack-bolt==1.30.0`, `slack-sdk==3.45.0`, `aiohttp==3.14.5` (`pyproject.toml:275-280`). `engine/pyproject.toml` has no dependencies today.
- **Bolt and the socket client, read at Hermes's pins** (`slack_bolt` 1.30.0 and `slack_sdk` 3.45.0, in uv's cache, not run). `AsyncApp(token=...)` makes its own `AsyncWebClient`. `app.action(constraints)` takes a string or a compiled pattern and returns a decorator. `AsyncSocketModeHandler(app, app_token)` has `start_async()`, which connects and then sleeps for ever, and `close_async()` (`slack_bolt/adapter/socket_mode/async_base_handler.py`). The client reconnects by itself after a drop, and retries a refused connect every 10 seconds without end (`slack_sdk/socket_mode/aiohttp/__init__.py`, `connect`). So a wrong token never ends the process, and `serve` checks both tokens before it wires anything. Slack hands each tap to one connection of an app, so `serve` needs a Slack app of its own, never the one a Hermes gateway runs.
- **Taps, typed answers, threads, files, status and outcomes are shared channel code and are not rewritten.** Authorization: `slack.py:422-437` (channel equals `notify_chat_id`, user in `core.approvers()`, `engine/muster/core.py:225-230`). A typed answer is the card's own input block, which arrives as a `muster_text` block action (`slack.py:200-203`, `:476-477`). `slack.reply` returns `None` (`slack.py:404-406`), so `serve` subscribes to no message events and needs no `pre_gateway_dispatch` equivalent (`engine/muster/gateway.py:397-408`). Files: `slack.py:251-282`. Status: `gateway.py:127-178`, `slack.py:629-665`. Outcome edits, also for a request answered elsewhere: `gateway.py:102-103`, `:114-124`, `:181-193`.
- **Locks follow `tick`.** `core.lock_path(name)` is `<data dir>/logs/<name>.lock` (`engine/muster/core.py:109-111`), taken with `flock(LOCK_EX | LOCK_NB)` (`engine/muster/intake.py:425-431`). `flush` has `flush.lock` (`engine/muster/runs.py:261-265`) and its sweep has `sweep.lock` (`engine/muster/inbox.py:176-187`).
- **One key from an env file, never printed:** `core.telegram_home` (`engine/muster/core.py:208-215`).
- **A standalone subcommand:** the `SUBCOMMANDS` table and `setup` (`engine/muster/cli.py:8-20`, `:23-88`), and `main` turning a `ConfigError` into exit 2 (`cli.py:98-111`). Refusals: `inbox.fail` and the two guards in `inbox.answer` (`engine/muster/inbox.py:19-21`, `:227-230`). `load_file` already refuses an unknown key (`engine/muster/config.py:78-80`), so a token typed into `config.toml` is an error today.
- **Tests:** the fake Bolt client and block-action bodies (`engine/tests/fake_slack.py`), the Slack fixture (`engine/tests/test_slack.py:19-36`), the standalone home fixture (`engine/tests/conftest.py:55-67`).
- **Acceptance today** runs a real `hermes gateway run` child against Hermes's own Slack stand-in (`engine/tests/acceptance/conftest.py:129-160`, `engine/tests/acceptance/hermes_kit.py:49-59`). The stand-in is reached through a `sitecustomize` shim keyed on `HERMES_STANDIN_SLACK_API` (`tests/fakes/platforms/slack_shim/sitecustomize.py` in Hermes), which patches `slack_sdk` in any process, and muster's own shim chains to it (`engine/tests/acceptance/shim/sitecustomize.py:16-17`).
- **What a handed-off run can put in front of the person.** Every run this phase is proven with is handed off, and a role cannot ask. Each role's tool list is `Bash`, `Read`, `Write`, `Glob`, `Grep`, with `Edit` for the two writers (`engine/muster/roles.py:16`, `:32`, `:46`, `:59`), so no role has the ask tool. A role starts with `--permission-mode dontAsk` and that tool list (`engine/muster/claude.py:77-78`), and its settings set `denyInsteadOfPrompting` (`claude.py:65`). So a handed-off run raises no question card from the ask tool and no permission card. What it does raise:
  - **A pipeline stop** (`--plan` and `--design` runs). `pipeline.stop` creates one `question` request with `held=True` and `wait=None`. Its text is "The pipeline for <title> stopped at <where>.", the reason, and "Retry, skip, stop, or type a note to retry with it." Its choices are `Retry`, `Skip` and `Stop the pipeline` (`engine/muster/pipeline.py:24`, `:855-881`). Reasons include the first line of a role's `BLOCKED.md` (`engine/muster/adhoc.py:279-287`, `pipeline.py:624-625`), a session that ended or shows a dialog (`pipeline.py:496-503`), the fix-round limit (`pipeline.py:800-801`) and a failed publish. The flush reads the answer. A label acts, and any other text is a note to retry with (`pipeline.py:922-933`). The request then ends with the outcome `Retrying`, `Skipped`, `Stopped` or `Retrying with your note` (`pipeline.py:25`). `pipeline.page` also opens a blocked wait card for the same stop (`pipeline.py:885-893`), and the request does not name it. Task 5 must not post that card as a second message.
  - **The build request**, after `muster recommend`: `Merge PR #n`, `Send back…` (or `Send back with this feedback` when the review carries feedback) and `Leave PR open` (`engine/muster/decisions.py:255-256`, `:388-391`).
  - **A blocked card and no request**, for a small job (`--role coder --verify`) that does not finish. `adhoc.finish` returns a why: the role's blocked note, a failed verify command or a failed publish (`adhoc.py:290-330`). After ten idle minutes the flush opens a wait card that reads "The agent has been idle for 10 minutes and is not finished: <why>." (`adhoc.py:46`, `:149-150`, `:205-206`). A session that ended blocks the run's own card (`adhoc.py:152-158`). Task 5's notice is how these reach Slack.

  The old builder's question and permission cards can still occur until phase 8, from a labelled issue or from a kind that has no roles yet. `serve` presents them through the same shared code, and one in-process test covers that (task 2). No acceptance test and no Live run step depends on them.
- **Words on those cards today.** A pipeline stop is a `question`, so `slack.body` adds "Typing here answers the builder; a thread reply goes to the coordinator." to it (`slack.py:141-142`, shown because `shared.hints` is true for every question, `engine/muster/channels/shared.py:144-147`). A handed-off run has no builder. Task 4 owns that sentence and changes it. The rest of a stop card avoids the word: its lead is the run's title (`shared.lead`), a tap edits it to `Answered: <label>` (`slack.py:463-464`), and its outcome is one of the four words above. "Answer sent to the builder" (`decisions.py:29`) is written only when a pane's hook takes the answer (`engine/muster/bridge.py:195`), which never happens for a held request. The build card, the thread's first status line and three status texts do say "builder" (`decisions.py:27`, `:393-394`, `slack.py:36`, `:170`, `engine/muster/progress.py:228`, `:243`, `:245`). They are shared with Hermes and pinned by golden cards, so they are listed under "Not in this phase".

What each Hermes-provided thing becomes under `muster serve`:

| Hermes provides | Used at | `muster serve` supplies |
|---|---|---|
| The Bolt app and `app.client` | `slack.py:70-85` | Its own `AsyncApp(token=<bot token>)` over Socket Mode (task 2) |
| Action handler registration | `slack.py:66` | `Host.register_slack_action_handler`, wired with `app.action` (task 2) |
| `spawn_task` | `gateway.py:63`, `:385` | `Host.spawn_task`: `create_task`, a strong reference, cancel on stop (task 2) |
| Settings | `config.py:55-57` | `Host.get_config` over `config.toml`, already loaded by `load_file` (task 2) |
| `pre_gateway_dispatch` | `gateway.py:397` | Nothing: Slack's `reply` takes no message (`slack.py:404-406`) |
| Gateway-up status | `engine/muster/decisions.py:37-62`, `engine/muster/conversation.py:138` | The serve lock, probed by `serve.running()` (tasks 2 and 4) |
| Boot recovery of half-done requests | `gateway.py:90-98` | The flush's sweep, which already knows a live `cli:<pid>` (task 3) |
| The kanban notifier's pings and coordinator wakes | `core.py:249-268`, `engine/muster/runs.py:94-103` | One notice per review due and per blocked card. No wake: the person's own session or bot reviews, using the `coordinate` skill (task 5) |
| Secret redaction and hidden-character display | `core.py:141-151` | A fallback with the common token shapes (task 6) |
| `adapter.format_message` | `slack.py:115` | Nothing: the existing fallback converts `**bold**` only |
| Cron | `engine/scripts/muster-flush.sh` | Nothing new: the crontab lines standalone already needs |

## Task 1
**Record the approval and change the rule**

**Exists because:** `engine/AGENTS.md` says "No other Hermes feature may be reimplemented". Every later task breaks that rule, so a reviewer following the file would reject the branch.

**Model:** haiku

**Files:** `engine/AGENTS.md`, `docs/decisions/2026-11-29-forge-muster-merge.md`, `docs/decisions/2026-11-21-standalone-muster.md`

**Interfaces:** Consumes the approval line of this file's gate block. Produces the rule that tasks 2, 5 and 6 cite.

**Steps:**
1. Stop condition. Read the gate block at the top of this plan file on the branch. If its last line still reads `Phase 6 approved by the human on YYYY-MM-DD`, or is missing, stop and report. Write no file, and never write the date yourself. Use that date as DATE below.
2. In `engine/AGENTS.md`, section "Two backends", change "It is the one approved reimplementation of Hermes features." to "It is the first approved reimplementation of Hermes features." Replace the last bullet ("No other Hermes feature may be reimplemented.") with these two bullets, keeping the path style that file has by then (phase 1b edits its paths):

   ```
   - The standalone channel host (`muster/serve.py`) is the second, by decision `docs/decisions/2026-11-29-forge-muster-merge.md` point 6, approved by the human on DATE. It supplies only the host members listed in `muster/channels/__init__.py` and serves Slack only. Two fallbacks come with it and run only without Hermes: the redaction in `core.display` and the notices in `serve.py`. The channel modules stay shared: `serve.py` holds no card, button or authorization code.
   - No other Hermes feature may be reimplemented. Telegram, the duplicate check, cron and the kanban board stay Hermes's.
   ```
3. In the merge design, under "## Decided by the human (2026-11-29)", append: ``- DATE: standalone Slack approved. Trade-off accepted: an always-on `muster serve`, its own Slack tokens on the machine, a second channel host.``
4. In `docs/decisions/2026-11-21-standalone-muster.md`, insert after the "Cut and why" list (before "Open questions") this paragraph. Do not edit the cuts themselves. They are the record.

   ```
   Reversed in part on DATE by `docs/decisions/2026-11-29-forge-muster-merge.md` point 6. "Telegram and Slack without Hermes": Slack is added, because the stated condition arrived (muster with no Hermes, chat buttons wanted). Telegram stays cut. "A daemon": `muster serve` is one, because a tap needs a listener. `tick`, `flush` and `cleanup` stay one-shot. "Secret redaction standalone": its reason was that text went to the local harness and not to a chat. With `muster serve` it goes to a chat, so `core.display` redacts without Hermes too.
   ```

**Verify:** `grep -Eq '^> Phase 6 approved by the human on 20[0-9]{2}-[0-9]{2}-[0-9]{2}$' docs/plans/2026-11-29-forge-muster-merge-p6-standalone-slack.md && grep -q 'muster/serve.py' engine/AGENTS.md && grep -q 'standalone Slack approved' docs/decisions/2026-11-29-forge-muster-merge.md && grep -q 'Reversed in part' docs/decisions/2026-11-21-standalone-muster.md`

## Task 2
**The host and the `serve` command**

**Exists because:** without a process that holds a Socket Mode connection, no tap reaches muster and no card is posted. Standalone decisions stay command-line only.

**Model:** sonnet

**Files:** new `engine/muster/serve.py`, new `engine/tests/test_serve.py`, `engine/muster/cli.py`, `engine/tests/test_cli.py`, `engine/muster/channels/__init__.py`, `engine/pyproject.toml`

**Interfaces:** Consumes phase 5's host list (the "The host" docstring section of `engine/muster/channels/__init__.py`) and its test `engine/tests/test_channel_host.py`, plus `gateway.setup`, `slack.validate`, `inbox.fail`, `core.lock_path`. Produces `serve.Host`, `serve.tokens()`, `serve.lock()`, `serve.running()` (task 4), `serve.run(app, handler, stop)` (tasks 3, 5, 7) and the `muster serve` subcommand (tasks 7, 8).

**Steps:**
1. **[UNVERIFIED]** The host list and its test are taken from phase 5's plan (its task that writes `engine/tests/test_channel_host.py`), not from merged code. Before any code, open both files. The list must name `ctx.get_config(key, default)`, `ctx.spawn_task(coro, name=None)`, `ctx.register_platform_handler` (the host calls `factory(app, adapter)`, and `adapter` may be None) and `ctx.register_slack_action_handler`. If it names another `ctx.` member, add it to `Host` with the same signature. The `app.client` bullet is met by Bolt's `AsyncApp`, the `client.*` bullets by its `AsyncWebClient`, `serve` passes `None` for the adapter, and the `event.*` and `source.*` bullets serve `gateway.on_dispatch`, which `serve` never calls. In that docstring, replace the sentence "Hermes's gateway is the only one today." with "Two hosts exist: Hermes's gateway, and `muster/serve.py` for Slack without Hermes." Change no bullet: the test reads them.
2. The Bolt names below were read in the pinned versions (Research), not run. After step 7, `python3 -c "from slack_bolt.async_app import AsyncApp; from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler"` must exit 0 in an environment with the extra. If the resolver picked a version where a name differs, follow the installed one and say so in Deviations.
3. Write the failing tests in `engine/tests/test_serve.py`. Use `standalone_home`, write `notify_platform = "slack"`, `notify_chat_id = "C1"`, `notify_user_id = "U1"`, `notify_chat_type = "group"` into its `config.toml`, call `config.load_file()`, and monkeypatch `shared.SCAN_EVERY` to `0.01`, `gateway.S` to `gateway.State()`, `slack.T` to `slack.State()`, `decisions.obsolete` to return `None` (as `tests/test_slack.py:19-36`). `gateway.setup` and `slack.factory` write module state, so also `monkeypatch.setattr` each of these first and let pytest restore them: `shared.CTX`, `shared.configured`, `shared.checked`, `gateway.CHANNEL`, `gateway.BOOT`, and `core.prepare_env` to a no-op. Two local fakes: `BoltApp(fake_slack.App)`, which takes `token=None`, whose `action(constraint)` returns a decorator that appends `(constraint, fn)` to `self.listeners`, and whose client gains `async auth_test()` and `async apps_connections_open(app_token)`. And `Handler(app, app_token)` with `async start_async()` that waits forever and `async close_async()` that sets `self.closed = True`.
   - `test_host_has_every_listed_ctx_member`: every name matched by ``re.findall(r"^- `ctx\.(\w+)", channels.__doc__, re.M)`` (the bullets, as phase 5's test reads them) is an attribute of `serve.Host`, and the list is not empty.
   - `test_tokens_come_from_the_environment_then_the_file`
   - `test_a_token_file_others_can_read_is_refused` (mode `0o644` raises `ConfigError` naming `chmod 600`)
   - `test_missing_tokens_name_the_variables_and_show_no_value`
   - `test_serve_refuses_under_hermes_in_a_pane_and_on_telegram` (three calls of `serve.main`, each returns 2)
   - `test_bad_slack_settings_are_refused_before_any_connection` (`notify_user_id = ""` returns 2 and names the key)
   - `test_a_second_serve_is_refused` (hold `serve.lock()`, then `serve.lock(tries=1)` is `None` and `serve.running()` is `True`. After closing it, `running()` is `False`, also while another probe holds the lock shared)
   - `test_the_listener_takes_bolts_argument_names` (`inspect.signature(serve.listener(cb))` is `ack, body, action`)
   - `test_run_wires_the_channel_and_an_approvers_tap_answers`: create a pipeline stop request with a local helper `stopped(ledger="led1")`, which calls `decisions.create("question", ledger, held=True, wait=None, run={"repo": "o/r", "pane": None, "kind": "adhoc", "branch": "feat/x"}, questions=[...], choices=[pipeline.CHOICES])` with the header `pipeline.QUESTION_HEADER` and the three options, as `pipeline.stop` does (`pipeline.py:871-879`). Start `serve.run(app, handler, stop)` as a task, wait until `app.client.posts` holds the card, call the one registered listener with `fake_slack.body("U1", "C1", f"mu:{rid}:0:choices", "muster_choice_0", value=f"{rid}|0|0")` and a `fake_slack.Ack`, assert `decisions.load(rid)["status"] == "answered"` and that its one answer value is `"Retry"`, set `stop`, await the task, assert it returned 0, `handler.closed` is true and no task is left pending.
   - `test_a_typed_note_answers_a_stop_through_the_listener`: the same request, answered with `fake_slack.body("U1", "C1", f"mu:{rid}:0:text", "muster_text", value="use the other test file")`. The one answer value is that text and `pipeline.kind` of it is `"note"`.
   - `test_a_tap_from_someone_else_is_refused_through_the_listener` (the same request, user `U9`: one ephemeral "Not authorized", the request still `open`)
   - `test_serve_still_presents_the_old_builders_cards`: the only test of this phase for cards a handed-off run cannot raise. Under `serve.run`, a question made as `tests/test_slack.py:42-47` makes it (not held) and a permission request made as `tests/test_slack.py:370-372` makes it are each posted, the first with a `muster_choice_0` button and the second with `muster_allow` and `muster_deny`.
   - `test_a_refused_token_stops_before_any_post` (`serve.forever` with `auth_test` raising `fake_slack.ApiError("invalid_auth")` returns 2, the message names `SLACK_BOT_TOKEN` and `invalid_auth` and holds no token value, and nothing was posted. An error with no `.response` returns 1)
   - In `engine/tests/test_cli.py`, add `["serve"]` to the cases of `test_parser_accepts`.
4. Write `engine/muster/serve.py` (two blank lines between top-level definitions, as the package's other modules):

   ```python
   """serve: the standalone channel host (`muster serve`). One foreground process that gives muster's Slack channel
   what the Hermes gateway gives it: a Bolt Socket Mode app and its client, action handler registration, settings and
   a task spawner that keeps its tasks. The cards, the buttons and who may tap are muster.channels.slack, unchanged.
   The second approved reimplementation of a Hermes feature (AGENTS.md, "Two backends")."""

   import asyncio
   import fcntl
   import os
   import signal
   import stat
   import time

   from . import config, core, gateway, inbox
   from .channels import slack

   TOKENS = ("SLACK_BOT_TOKEN", "SLACK_APP_TOKEN")  # the names Hermes reads: one Slack app guide fits both hosts

   class Host:
       """The host a channel may use (muster.channels, "The host"), without Hermes."""

       def __init__(self):
           self.factories, self.actions, self.tasks = [], [], set()

       def get_config(self, key, default=None):
           return config.settings.get(key, default)  # config.load_file() read config.toml before any command runs

       def register_platform_handler(self, platform, factory):
           self.factories.append((platform, factory))

       def register_slack_action_handler(self, action_id, callback):
           self.actions.append((action_id, callback))

       def spawn_task(self, coro, *, name=None):
           task = asyncio.get_running_loop().create_task(coro, name=name)
           self.tasks.add(task)  # the loop keeps only a weak reference
           task.add_done_callback(self.tasks.discard)
           return task

   def tokens():
       """(bot token, app-level token): from the environment, else <home>/slack.env (KEY=value lines), which must be
       your own regular file with mode 600. Raises ConfigError naming what is missing. No value is ever printed."""
       found = {key: os.environ.get(key, "").strip() for key in TOKENS}
       path = config.home() / "slack.env"
       if not all(found.values()) and path.exists():
           info = path.stat()
           if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
               raise config.ConfigError(f"muster: {path} must be your own file with mode 600 (chmod 600 {path})")
           for line in path.read_text().splitlines():
               key, eq, value = line.partition("=")
               if eq and key.strip() in TOKENS and not found[key.strip()]:
                   found[key.strip()] = value.strip().strip("\"'")
       missing = [key for key in TOKENS if not found[key]]
       if missing:
           raise config.ConfigError(f"muster: set {', '.join(missing)} in the environment or in {path} (mode 600)")
       return found["SLACK_BOT_TOKEN"], found["SLACK_APP_TOKEN"]

   def lock(tries=5, how=fcntl.LOCK_EX):
       """The serve lock, held (an open file under an exclusive flock), or None when another serve holds it. A few
       tries: a launch's probe (`running`) shares it for an instant."""
       path = core.lock_path("serve")
       path.parent.mkdir(parents=True, exist_ok=True)
       for attempt in range(tries):
           handle = open(path, "a")
           try:
               fcntl.flock(handle, how | fcntl.LOCK_NB)
               return handle
           except BlockingIOError:
               handle.close()
               if attempt < tries - 1:
                   time.sleep(0.2)
       return None

   def running():
       """True while a `muster serve` holds the lock. A shared lock: two launches probing at once do not see each other."""
       handle = lock(tries=1, how=fcntl.LOCK_SH)
       if handle is None:
           return True
       handle.close()
       return False

   def listener(callback):
       async def wrapped(ack, body, action):  # Bolt fills a listener's arguments by name: these three, exactly
           await callback(ack, body, action)
       return wrapped

   async def run(app, handler, stop):
       """Wire the configured channel on `app`, start the scan, serve until `stop` is set or the socket task ends,
       then stop in order: tasks cancelled, socket closed. 0 after a requested stop, else 1 (rare: the socket client
       reconnects by itself). A decision still executing in a worker thread (a merge) is not cut short: asyncio.run
       joins the thread before the process exits. If the process is killed instead, the flush's sweep recovers it."""
       host = Host()
       gateway.setup(host)  # shared.CTX = host, CHANNEL = slack, slack.register(host)
       if not host.factories:
           raise config.ConfigError("muster: the Slack channel did not register; see logs/gateway.log in the data dir")
       for action_id, callback in host.actions:
           app.action(action_id)(listener(callback))
       for _, factory in host.factories:
           factory(app, None)  # slack.factory keeps app.client and starts the scan through host.spawn_task
       socket = host.spawn_task(handler.start_async(), name="muster:socket")
       waiter = asyncio.ensure_future(stop.wait())
       try:
           await asyncio.wait({socket, waiter}, return_when=asyncio.FIRST_COMPLETED)
       finally:
           tasks = {*host.tasks, socket, waiter}  # socket by name: a task that ended has left host.tasks
           for task in tasks:
               task.cancel()
           await asyncio.gather(*tasks, return_exceptions=True)
           try:
               await handler.close_async()
           except Exception as caught:  # noqa: BLE001 - the exit code must still say why serve stopped
               core.log("gateway", f"serve: closing the socket: {caught}")
       return 0 if stop.is_set() else 1

   async def forever(bot, app_token, App, Handler):
       stop = asyncio.Event()
       for sig in (signal.SIGINT, signal.SIGTERM):
           asyncio.get_running_loop().add_signal_handler(sig, stop.set)
       app = App(token=bot)
       # The socket client retries a refused connect without end, so a wrong token would look like a running serve.
       # Both are checked first. apps.connections.open is the call the socket itself makes.
       for name, check in (("SLACK_BOT_TOKEN", app.client.auth_test),
                           ("SLACK_APP_TOKEN", lambda: app.client.apps_connections_open(app_token=app_token))):
           try:
               await check()
           except Exception as caught:  # noqa: BLE001 - Slack's error code or the network error, never a token
               refused = getattr(caught, "response", None) is not None
               return inbox.fail(f"muster: Slack did not accept {name}: {slack.error_of(caught)}", 2 if refused else 1)
       return await run(app, Handler(app, app_token), stop)

   def main(args):
       """`muster serve`: 0 after SIGINT or SIGTERM, 1 when another serve runs, Slack cannot be reached or the socket
       ended, 2 on bad setup or a token Slack refuses."""
       if not config.standalone:
           return inbox.fail("the Hermes gateway serves the channel here; muster serve is for muster without Hermes")
       if os.environ.get("MUSTER_PANE"):
           return inbox.fail("a builder pane cannot serve the channel")
       if config.settings["notify_platform"] != "slack":
           return inbox.fail('muster serve needs notify_platform = "slack" in config.toml; Telegram needs Hermes')
       problems = slack.validate(config.settings)
       if problems:
           return inbox.fail(f"muster: set {', '.join(problems)} in {config.home() / 'config.toml'}")
       bot, app_token = tokens()  # a ConfigError is printed by cli.main, exit 2
       try:
           from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler
           from slack_bolt.async_app import AsyncApp
       except ImportError:
           return inbox.fail("muster serve needs slack_bolt: install the engine with its slack extra (docs/muster/channels.md)")
       held = lock()
       if held is None:
           return inbox.fail("another muster serve is running", 1)
       with held:
           return asyncio.run(forever(bot, app_token, AsyncApp, AsyncSocketModeHandler))
   ```
5. Why `get_config` can read `config.settings`: `slack.factory` and `shared.ensure_config` call `config.load(ctx)` (`slack.py:73`, `shared.py:31-38`), which copies every key back through `ctx.get_config` (`config.py:55-57`). Reading the loaded settings makes that a no-op and keeps what `load_file` decided.
6. In `engine/muster/cli.py`: add `"serve": ("serve", "main"),` to `SUBCOMMANDS` (`cli.py:8-20`) and, in `setup`, `sub.add_parser("serve", help="serve the Slack channel until stopped (standalone only; docs/muster/channels.md)")`.
7. In `engine/pyproject.toml`, under `[project]`, add the first runtime dependencies, optional, with Hermes's pins as floors. `serve.py` imports `slack_bolt` only inside `main`, so the ordinary suite and every other command run without it.

   ```toml
   [project.optional-dependencies]
   slack = ["slack-bolt>=1.30,<2", "slack-sdk>=3.45,<4", "aiohttp>=3.14,<4"]
   ```

**Verify:** `bash scripts/test-engine.sh tests/test_serve.py tests/test_cli.py tests/test_channel_host.py`

## Task 3
**One recovery when a command and the server can both execute**

**Exists because:** under Hermes only the gateway executes a decision, so its boot recovery (`gateway.py:90-98`) treats every `executing` request from another boot as dead. Standalone, `muster decisions answer` stays allowed while `serve` runs (`inbox.py:227-228`, and Home's buttons in phase 4 use it). A `serve` that starts during a command-line merge would run `decisions.recover` on it and mark it "interrupted; not merged" while `gh pr merge` is still running (`engine/muster/decisions.py:1008-1020`).

**Model:** sonnet

**Files:** `engine/muster/gateway.py`, `engine/muster/serve.py`, `engine/tests/test_serve.py`

**Interfaces:** Consumes `inbox.sweep` and `inbox.running` (`inbox.py:159-208`) unchanged. Produces the rule task 8 documents: `flush` and `serve` may both run, and the flush's sweep is the only recovery.

**Steps:**
1. Failing tests in `engine/tests/test_serve.py`:
   - `test_a_standalone_scan_does_not_recover_a_live_command_line_answer`: with `config.standalone` true, create a build request, move it to `executing` with `executing_boot=f"cli:{os.getpid()}"`, monkeypatch `decisions.recover` and `decisions.execute` to record calls, set `gateway.CHANNEL` to a `Durable` imported from `tests.test_channels` (and `gateway.S`, `shared.CTX` as its `durable` fixture does, `tests/test_channels.py:32-89`), run `asyncio.run(gateway.scan())` once, assert neither was called.
   - `test_serve_names_its_boot_so_the_flush_can_recover_it`: inside `serve.run`, `gateway.BOOT` equals `f"cli:{os.getpid()}"`. Then a request left `executing` with a `cli:<pid>` of a process that has exited is passed to `decisions.recover` by `inbox.sweep()`.
   - `test_under_hermes_the_scan_still_recovers` (the existing behaviour, `config.standalone` false).
   - `test_a_tap_after_a_command_line_answer_changes_nothing`: answer a presented build request as `inbox.answer` does (`decisions.answer_part`, then `executing` with `executing_boot=f"cli:{os.getpid()}"`), then tap its button through the listener. One ephemeral saying it ended, `decisions.execute` not called, the request unchanged.
2. `engine/muster/gateway.py`, the once-per-boot block of `scan` (`if not S.recovered:`, `:90-98`): keep `S.recovered = True`, and make its loop `for req in reqs:` read `for req in ([] if config.standalone else reqs):` with the comment `# standalone: the flush's sweep is the one recovery (inbox.sweep); it knows a live cli:<pid>`. A request tapped just before `serve` died stays `answered` until the next flush executes it.
3. `engine/muster/serve.py`, first line of `run` after `host = Host()`: `gateway.BOOT = f"cli:{os.getpid()}"  # inbox.running reads it: a flush recovers what a dead serve left executing`. Tests restore `gateway.BOOT` with `monkeypatch.setattr`.
4. Change nothing in `runs.flush` or `inbox.sweep` (`runs.py:288-291`). They keep `flush.lock` and `sweep.lock`. Two executors are safe because every execution starts with a move from `answered` to `executing` under the request's flock (`decisions.py:101-110`, `:567`, `:599`, `:783`, `:968`), and a design step is "safe to repeat, and from a stale copy" (`decisions.py:630-636`).

**Verify:** `bash scripts/test-engine.sh tests/test_serve.py tests/test_gateway.py tests/test_inbox.py`

## Task 4
**Run threads without Hermes**

**Exists because:** `load_file` forces `notify_topics` off (`engine/muster/config.py:83`), so every run's cards and status line would land at the top of one channel. And a launch asks "is the gateway up" through `decisions.gateway_up()`, which is always true standalone (`decisions.py:43-44`): with threads on and `serve` stopped, every `muster launch` would wait 45 seconds (`engine/muster/conversation.py:30`, `:138-148`). And a pipeline stop card tells the person that typing "answers the builder" and that a thread reply "goes to the coordinator" (`slack.py:141-142`). A handed-off run has no builder, and without Hermes nobody reads the thread.

**Model:** sonnet

**Files:** `engine/muster/config.py`, `engine/muster/conversation.py`, `engine/muster/channels/slack.py`, `engine/tests/test_standalone.py`, `engine/tests/test_conversation.py`, `engine/tests/test_slack.py`, `engine/tests/test_serve.py`

**Interfaces:** Consumes `serve.running()` from task 2. Produces: `notify_topics = true` is honoured standalone when `notify_platform = "slack"`.

**Steps:**
1. Failing tests:
   - `engine/tests/test_standalone.py::test_load_file_keeps_notify_topics_for_slack_only` (true with `notify_platform = "slack"`, still false with the default platform).
   - `engine/tests/test_conversation.py::test_standalone_falls_back_at_once_when_serve_is_not_running` (the reference is `fallback`, `why` is `muster serve is not running`, and the call returns in under 1 second).
   - `engine/tests/test_conversation.py::test_standalone_asks_for_a_thread_when_serve_runs` (hold `serve.lock()`, a thread flips the reference to `open`, `request` returns it).
   - `engine/tests/test_slack.py::test_a_pipeline_stop_card_names_no_builder`: a held question (`decisions.create("question", ..., held=True, wait=None, ...)`, as `pipeline.py:871-879`). Under Hermes its card text ends "A thread reply goes to the coordinator." Standalone it ends "Thread replies are not read." In both, the card's blocks hold no "builder".
   - `engine/tests/test_slack.py::test_a_standalone_question_card_promises_no_reader_in_the_thread`: a question that is not held, standalone. Its card says "Typing here answers the agent; thread replies are not read." and holds no "builder" and no "coordinator".
   - `engine/tests/test_serve.py::test_an_archived_run_retires_its_thread_on_the_files_ledger`: on `standalone_home`, create a card through `core.kanban`, `core.subscribe(card, card)`, save an `open` conversation reference, archive the card, call `slack.steps()` until the reference is `deleted` with `unsubscribed` true. This proves `shared.archived` and `shared.unsubscribe_cards` (`engine/muster/channels/shared.py:249-258`, `:281-293`) on the files ledger, whose two errors ("no such subscription", "no such task", `engine/muster/ledger.py:38-44`, `:157-162`) both hold the "no such" that `unsubscribe_cards` matches.
2. `config.py:83` (`settings["notify_topics"] = False  # no chat exists standalone`) becomes `if settings["notify_platform"] != "slack": settings["notify_topics"] = False  # standalone: only muster serve makes threads`.
3. In `conversation.request`, the `if not decisions.gateway_up():` line and its `return` (`conversation.py:138-139`) become the lines below, with `serve` imported inside the function as `decisions` is at `:132` (`serve` imports `gateway`, which imports `conversation`):

   ```python
           up, host = (serve.running(), "muster serve") if config.standalone else (decisions.gateway_up(), "the Hermes gateway")
           if not up:
               return update(ledger, **{**base, "state": "fallback", "why": f"{host} is not running"})
   ```
4. In `slack.body`, the two lines that add the sentence (`slack.py:141-142`) become the lines below. Under Hermes a question that is not held keeps today's sentence to the letter, so the golden card `engine/tests/golden/cards/design-reviewing-question.txt` does not change. A held question is asked by muster itself (`pipeline.stop`), and its own text already says what typing does.

   ```python
       if req["kind"] == "question":
           thread = "thread replies are not read" if config.standalone else "a thread reply goes to the coordinator"
           if req.get("held"):  # asked by muster itself (pipeline.stop): no agent waits on the words
               tail += f" {thread[0].upper()}{thread[1:]}."
           else:
               tail += f" Typing here answers the {'agent' if config.standalone else 'builder'}; {thread}."
   ```

**Verify:** `bash scripts/test-engine.sh tests/test_standalone.py tests/test_conversation.py tests/test_slack.py tests/test_serve.py tests/test_channel_host.py`

## Task 5
**Notices in place of the notifier's pings**

**Exists because:** Hermes's kanban notifier pings the human and wakes the coordinator on every card event (`engine/muster/core.py:249-268`). Standalone, the notify verbs only store a row (`engine/muster/ledger.py:145-154`) and `runs.acked` returns true (`engine/muster/runs.py:102-103`). So a finished build shows "Coordinator is reviewing PR #9 · nothing to decide yet" (`engine/muster/progress.py:239-240`) while nothing reviews it, and a failed launch or an Activate card is never seen in Slack.

**Model:** sonnet

**Files:** `engine/muster/serve.py`, `engine/tests/test_serve.py`

**Interfaces:** Consumes `inbox.reviews`, `inbox.blocked` (`engine/muster/inbox.py:83-115`), `ledger.cards` (`engine/muster/ledger.py:51`), `conversation.every`, `conversation.target`, `slack.post` (`slack.py:209`), `slack.section` (`slack.py:119`). Produces one extra task in `serve.run`. No coordinator is woken: the reviewer is the person's own session or bot, using the `coordinate` skill (phase 3), which reads the same `reviews` list from `muster decisions list` or `muster status --json`.

**Steps:**
1. Failing tests in `engine/tests/test_serve.py`:
   - `test_a_ready_for_review_notice_is_posted_once_in_the_runs_thread`. A person reads this text, so the test also asserts it holds "ready for review" and "Ask your agent to review it", and holds none of `muster`, `coordinate`, `decisions` and a backtick.
   - `test_a_blocked_card_is_posted_on_its_second_sighting`
   - `test_a_wait_card_with_an_open_request_is_not_posted`
   - `test_a_pipeline_stop_is_one_message_not_two`: a held request with `wait=None` for a run whose wait marker (`core.WAIT_KIND` in its run folder) names a blocked card, as `pipeline.page` leaves it. Two passes post nothing for that card. After the request is closed and the card is still blocked, the third and fourth passes post it once.
   - `test_a_notice_is_not_posted_again_after_a_restart` (the saved keys survive a new process)
   - `test_a_notice_slack_refused_is_tried_again` (a post that raises `fake_slack.ApiError` goes out on the next pass. One that raises with no `.response` does not)

   A review is due for a card made with `core.kanban("create", "x", "--idempotency-key", f"review:{ledger}:{head}")` (`inbox.reviews`, `inbox.py:101-107`). Reset `serve.SIGHTED` with `monkeypatch.setattr`.
2. Add to `engine/muster/serve.py` (new imports: `json`, then `conversation`, `decisions`, `ledger`, `runs` from the package and `shared` from `.channels`):

   ```python
   NOTICE_EVERY = shared.CHECK_EVERY  # s between notice passes
   SIGHTED = set()  # blocked-card keys seen on the last pass: a notice goes out on the second sighting

   def owner(card):
       """The run whose conversation lists `card` (conversation.add_card), or None: its notice goes in that thread."""
       return next((ref["ledger"] for ref in conversation.every()
                    if card == ref["ledger"] or card in ref.get("cards", [])), None)

   def due():
       """[(key, ledger or None, text, wait for a second sighting)]: what Hermes's notifier would have pinged, as
       `muster decisions list` reports it. A blocked wait card that belongs to an open request is left out: that
       request's own card is the ping."""
       cards = [c for c in ledger.cards(config.settings["board"]) if c["status"] != "archived"]
       events = {c["id"]: c["events"] for c in cards}
       asked = decisions.open_requests()
       # A pipeline's stop names no wait card (pipeline.stop: wait=None). Its run's wait marker does (pipeline.page).
       waits = ({r.get("wait") for r in asked}
                | {runs.wait_card(runs.run_dir(r["ledger"])) for r in asked if r.get("held")})
       out = []
       for r in inbox.reviews(cards):
           what = f"design {r['proposal'].split(':')[0]}" if r["kind"] == "design" else "the finished build"
           out.append((f"review:{r['kind']}:{r['ledger']}:{r.get('proposal') or r.get('head') or ''}", r["ledger"],
                       f"🔎 A finished piece of work is ready for review: {what}. Nothing here reviews it by itself. "
                       "Ask your agent to review it.", False))
       for b in inbox.blocked(cards):
           if b["card"] not in waits:
               out.append((f"blocked:{b['card']}:{events[b['card']]}", owner(b["card"]),
                           f"⚠️ {b['title']}: {core.display(b['reason'], prose=True)}", True))
       return out

   async def notices():
       """One pass: each due notice posted once. Its key is saved before the post, so a post Slack never answered is
       not repeated (as the status message, gateway.show_progress). A post Slack refused is tried on the next pass."""
       global SIGHTED
       path = config.data_dir() / "serve" / "noticed.json"
       found = await asyncio.to_thread(due)
       keys = {key for key, *_ in found}
       seen = (set(json.loads(path.read_text())) if path.is_file() else set()) & keys
       for key, run, text, twice in found:
           if key in seen or (twice and key not in SIGHTED):
               continue
           seen.add(key)
           await asyncio.to_thread(core.save_json, path, sorted(seen))
           thread = (await asyncio.to_thread(conversation.target, run))["thread_id"] if run else None
           try:
               await slack.post([slack.section(text)], text, {"thread_id": thread} if thread else None)
           except Exception as caught:  # noqa: BLE001
               if getattr(caught, "response", None) is None:
                   raise  # no answer from Slack: the post may have landed
               seen.discard(key)
               await asyncio.to_thread(core.save_json, path, sorted(seen))
               core.log("gateway", f"notice {key}: {slack.error_of(caught)}")
       SIGHTED = keys

   async def notices_loop():
       while True:
           try:
               await notices()
           except Exception as caught:  # noqa: BLE001 - one failed pass must not end the loop
               core.log("gateway", f"notices: {caught}")
           await asyncio.sleep(NOTICE_EVERY)
   ```
3. In `run`, after the factories loop: `host.spawn_task(notices_loop(), name="muster:notices")`.
4. Phase 9's notices, only when `engine/muster/release.py` exists on the branch. Run `test -f engine/muster/release.py`. If it fails, skip this step and say so in Deviations: "Not in this phase" covers it. If it passes, `serve` carries those notices as Hermes's notifier does, from the completed card. Phase 9's `release.notice(ledger, key, title, line)` makes a card with the key `notice:<ledger>:<key>`, the line as the first line of its body, and completes it. Design point 11 shows three: `✅ Merged by itself`, `✅ Live` and `⚠️ Not live`. **[UNVERIFIED]**: this was read in phase 9's plan (its task 2), not in merged code. First run `grep -n "notice:" engine/muster/release.py` and read `notice`. If the key or the body's first line differs, follow the code and say so in Deviations. The body is read, not the summary: the files ledger does not keep a completion's summary (`engine/muster/ledger.py:186-188`).
   - Failing test `test_a_completed_notice_card_is_posted_once_in_its_runs_thread`: call `release.notice("led1", "live:c9", "Demo: live", "✅ Live · PR #9 Demo · released to production 14:02 · checked 14:09")` on `standalone_home`. One pass posts that line in the thread of `led1`. A second pass and a pass after a restart post nothing. Archiving the card and running a pass posts nothing. The text passes through `core.display`.
   - In `due()`, before `return out`:

     ```python
       for c in cards:  # phase 9's notices (release.notice): a completed card, its line first in the body
           if c["status"] == "done" and (c.get("key") or "").startswith("notice:"):
               out.append((f"notice:{c['id']}", c["key"].split(":", 2)[1],
                           core.display(c["body"].split("\n", 1)[0], prose=True), False))
     ```
   - `serve.py` adds no wording of its own here and imports nothing from `release`. The lines are phase 9's, and its golden cards check that they name no product and no command.

**Verify:** `bash scripts/test-engine.sh tests/test_serve.py -k "notice or blocked_card or wait_card or one_message"`

## Task 6
**Redaction when cards reach a shared channel**

**Exists because:** without Hermes, `core.display` redacts GitHub token shapes only (`engine/muster/core.py:138-150`). The standalone design cut more because "it goes to the local harness that already ran the command, not to a chat". With `serve`, text an agent wrote reaches a channel. A pipeline stop card shows the first line of a role's `BLOCKED.md` or the last line of a failed command (`pipeline.py:624-625`, `:866-869`), and a notice shows a blocked card's reason (task 5). Until phase 8 the old builder's permission card also shows its command verbatim (`slack.py:314-328`). A line holding an API (application programming interface) key, or one with a right-to-left override that hides what it says, would be posted as written.

**Model:** sonnet

**Files:** `engine/muster/core.py`, `engine/tests/test_core.py`

**Interfaces:** `core.display(text, prose=False)` keeps its signature and its Hermes path. Only the branch taken when Hermes cannot be imported and `config.standalone` is true changes.

**Steps:**
1. Failing tests in `engine/tests/test_core.py`, each with `config.standalone` true and `agent` unimportable (as `engine/tests/test_standalone_e2e.py:21-22`):
   - `test_standalone_display_redacts_common_token_shapes` (one case each: `sk-` plus 20 characters, a `ghp_` token, `xoxb-` and `xapp-1-` tokens, `AKIA` plus 16, `Bearer` plus 20 characters, a private key block)
   - `test_standalone_display_leaves_ordinary_words` (`scikit-learn`, `sk-learn`, `task-runner`, a 40-character git hash)
   - `test_standalone_display_shows_hidden_characters_in_a_command` (U+202E and U+200B become `⟨U+202E⟩` and `⟨U+200B⟩`)
   - `test_standalone_prose_keeps_emoji_joiners_and_shows_bidi_controls` (U+200D stays, U+202E is shown)
2. In `engine/muster/core.py`, add `import unicodedata`, then beside `SECRET` (`core.py:138`):

   ```python
   # Without Hermes: the common token shapes of Hermes's own list (agent/redact.py _PREFIX_PATTERNS), a bearer token and
   # a private key block. Hermes's redactor does more; this is the floor for a card in a shared channel.
   CHAT_SECRET = re.compile(
       r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
       r"|(?i:\bbearer\s+)[A-Za-z0-9._~+/=-]{16,}"
       r"|(?<![A-Za-z0-9_-])(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,}"
       r"|xapp-\d+-[A-Za-z0-9-]{10,}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[A-Za-z0-9_-]{30,}|AKIA[A-Z0-9]{16}"
       r"|sk_(?:live|test)_[A-Za-z0-9]{10,}|rk_live_[A-Za-z0-9]{10,}|hf_[A-Za-z0-9]{10,}|npm_[A-Za-z0-9]{10,}"
       r"|pypi-[A-Za-z0-9_-]{10,})(?![A-Za-z0-9_-])", re.S)
   BIDI = {*range(0x202A, 0x202F), *range(0x2066, 0x206A), 0x200E, 0x200F, 0x061C}

   def visible(text, prose):
       """Hidden characters shown as ⟨U+XXXX⟩, so a card shows the command that runs: every format or control
       character in a command, the direction controls only in prose (an emoji's joiner stays). Newline and tab stay."""
       def hidden(c):
           return ord(c) in BIDI if prose else c not in "\n\t" and unicodedata.category(c) in ("Cf", "Cc")
       return "".join(f"⟨U+{ord(c):04X}⟩" if hidden(c) else c for c in text)
   ```
   Then change the fallback's return (`core.py:150`) to `return visible(CHAT_SECRET.sub("[redacted]", SECRET.sub("[redacted]", text)), prose)`. The two levels mirror Hermes's `sanitize_command_for_display(text, prose=...)` (`agent/redact.py:954-963`).
3. Run `bash scripts/test-engine.sh tests/test_standalone.py tests/test_standalone_e2e.py tests/test_cards.py`. Update a test that pinned the old pass-through text only when its new output is the redaction above.

**Verify:** `bash scripts/test-engine.sh tests/test_core.py tests/test_standalone.py tests/test_standalone_e2e.py`

## Task 7
**Acceptance: a real `muster serve` against the Slack stand-in**

**Exists because:** the in-process tests use a fake client, so they cannot show that real Bolt delivers a Socket Mode tap to the listener, that the tokens authenticate, or that a second process answering from the command line gets the card edited. The existing harness was built because those gaps were real for the Hermes host (`engine/docs/plans/2026-10-20-slack-acceptance-design.md`, section 1).

**Model:** opus

**Files:** new `engine/tests/acceptance/serve_rig.py`, new `engine/tests/acceptance/test_serve_lifecycle.py`, `engine/tests/acceptance/conftest.py`, `engine/tests/acceptance/shim/sitecustomize.py`, `engine/tests/acceptance/README.md`

**Interfaces:** Consumes the `muster serve` command, Hermes's test kit through `tests/acceptance/hermes_kit.py` (`SlackStandin`, `SLACK_SHIM`, `wait_until`), the world server (`tests/acceptance/world.py`) and the shim (`tests/acceptance/shim/sitecustomize.py`). Produces the offline proof the Live run repeats on real Slack.

**Steps:**
1. Build the test interpreter as `engine/tests/acceptance/README.md:7-16` says. It syncs Hermes's project with `--extra slack`, so `slack_bolt` is present. This harness imports Hermes's own test code (`hermes_kit.py:20`), so it runs only on a machine with a Hermes checkout. That is a test-time need, not a run-time one. Say so in the README. The interpreter and the checkout are outside the worktree and building it needs the network. In a shut-in run, build it before dispatch and list `~/.cache/muster-acceptance` and `~/.hermes/hermes-agent` in `sandbox_reads`.
2. `serve_rig.py`: a `ServeRig(root)` with no Hermes process. It writes `root/muster-home/config.toml` (the settings of `conftest.py:141-143` without `board`, plus `host = "herdr"`, written as `tests/conftest.py:66` writes them), starts `kit.SlackStandin()`, an `AcceptanceWorld` and `W.serve`, writes the refusing `herdr`, `orca`, `hc`, `herdr-app` and `gh` stubs as `conftest.scripts` does (`conftest.py:101-114`), and builds one environment from nothing, with no inherited variable: `HOME=root/user`, `MUSTER_HOME`, `PATH=<root/user/.local/bin>:/usr/bin:/bin`, `TMPDIR`, `TZ=UTC`, `PYTHONPATH=<SHIM>:<REPO>`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, `MUSTER_CHAIN_SITECUSTOMIZE=kit.SLACK_SHIM`, `HERMES_STANDIN_SLACK_API=standin.api_base`, `SLACK_BOT_TOKEN=standin.bot_token`, `SLACK_APP_TOKEN=standin.app_token`, `MUSTER_UNDER_TEST=REPO`, `MUSTER_WORLD_SOCK`, `MUSTER_JOURNAL`, `MUSTER_MARKERS`, and the dead proxy with `NO_PROXY` exactly as `conftest.py:31-35` and `:157`. Methods: `muster(*argv, payload=None)` runs `[sys.executable, "-c", "import sys; from muster.cli import standalone; sys.exit(standalone(sys.argv[1:]))", *argv]` in that environment. `start()` runs the same with `serve` as a `Popen` in its own session, output to `root/serve.log`, and waits until `standin.socket_count() > 0`. `stop()` sends SIGTERM and returns the exit code.
3. **[UNVERIFIED]** That Hermes's stand-in accepts a Bolt app that is not Hermes's adapter. The shim patches `slack_sdk`'s client classes, not Hermes, and the stand-in checks only the two tokens (`tests/fakes/platforms/slack_standin.py:124-131` in Hermes), so it should. Write `test_serve_connects_to_the_stand_in` first (start, `socket_count() > 0`, stop returns 0, the log holds no `slack.com`). If it fails, stop and report before writing the other tests.
4. What a handed-off run needs from the world. A role launch refuses when `srt` is not on PATH (`adhoc.py:417-419`). Every check a role run makes goes through `sandbox.run`, which is `core.run([srt, "--settings", <file>, "--", ...])` (`engine/muster/sandbox.py:57`). The shim sends only the tools in its `WORLD` tuple to the world and refuses the rest (`shim/sitecustomize.py:21`, `:43-46`). So:
   - Add `"srt"` to `WORLD`. Nothing under the Hermes rig calls it, so `test_lifecycle.py` is unchanged.
   - Write an `srt` stub beside the other stubs of step 2, so `shutil.which` finds it.
   - In `serve_rig.py` add `ServeWorld(AcceptanceWorld)`. Its `dispatch` answers these before it calls `super().dispatch`: an `srt` call with empty output, or with an error while the test has set `world.verify_fails`. The git calls of `engine/muster/publish.py:74-137` that `AcceptanceWorld` does not model: `status --porcelain`, `add`, `reset`, `commit` and `push` with empty output, `diff --cached --name-only` with one file name, `diff --cached --raw` with empty output, `rev-list --count` with `1`, `config user.name` and `config user.email` with a name. And `gh pr create` (`publish.py:139`), which sets `world.pr` to the test's `PR` and prints it. Match a git call by its subcommand word, not by position: these calls start with `publish.git_of(run)` (`publish.py:21`), not with `git -C <path>` as `world.py:44-47` expects.
   - `ServeRig` starts this world in place of the `AcceptanceWorld` of step 2.

   **[UNVERIFIED]** that this list is complete. It was read from `publish.py`, `adhoc.py:229-259` and `adhoc.py:290-330`, not run. Write `test_a_handed_off_launch_gets_through_in_the_rig` before the tests of step 5: a brief file, `rig.muster("launch", "--cwd", <clone>, "--branch", "chore/x", "--title", "Demo", "--brief", <file>, "--role", "coder", "--verify", "true")` exits 0 and prints a card, then a `stop` hook and one `muster flush` leave the card `done` and `world.pr` set, and the journal holds no refused entry. When a call is refused, model it in `ServeWorld` only if it is a git, gh or srt call made by `publish.py`, `adhoc.py`, `pipeline.py` or `sandbox.py`. Stop and report for anything else.
5. `test_serve_lifecycle.py`, importing the helpers of `test_lifecycle.py` that only read the rig (`parent`, `replies`, `card`, `button`, `text_input`, `message`, `settle`, `merges`). So `ServeRig` has `standin`, `world`, `root`, `settings`, `entries()` and `marks()` as `conftest.Rig` does. `launch`, `hook` and `works` call `hermes muster` and start the old builder: write them again here over `rig.muster(...)`, with runs under `muster-home/data/runs`. Two launches only. `small_job(rig)` is the launch of step 4. `planned(rig)` writes a two-task plan (the shape of `PLAN` in `tests/test_pipeline_loop.py:24-45`) into the clone and runs `rig.muster("launch", ..., "--plan", <path in the clone>)`, since the plan is read from the clone (`adhoc.py:406-407`). No test starts a run with plain `--brief`, and none sends a question or a permission hook: a handed-off run cannot raise them (Research). A helper `stops(rig)` brings a `planned` run to a pipeline stop: one `muster flush`, then the world reports the role's pane gone (clear `rig.world.agents`, the dict `test_lifecycle.py:300-301` edits), then one more `muster flush`, which ends in `pipeline.stop` with "a session ended before its step was done" (`pipeline.py:496-498`). Each test stays under 40 seconds and the file under 300:
   - `test_a_pipeline_stop_is_answered_by_a_tap`: after `stops`, the thread parent exists and one reply carries buttons. Its text holds "stopped at task 1" and no "builder", and its buttons are `Retry`, `Skip` and `Stop the pipeline`. A tap on `Stop the pipeline` by `OTHER` gets the "Not authorized" ephemeral and changes nothing. A tap by `APPROVER` edits the card to `Answered: Stop the pipeline`. After one `muster flush` the card is edited to `Stopped` within three scans, and `muster decisions list --json` shows the run's card blocked with "The pipeline was stopped by the human" (`pipeline.py:971-976`).
   - `test_a_pipeline_stop_is_answered_by_a_typed_note`: after `stops`, answer with `standin.block_action(APPROVER, CHANNEL, ts, {**text_input(card), "value": "use the other test file"})`. The card is edited to `Answered: use the other test file`. After one `muster flush` it reads `Retrying with your note` within three scans, no request is open, and the run's card is not blocked.
   - `test_a_small_job_reaches_a_merge_by_tap`: `small_job`, the `stop` hook and one `muster flush`, as step 4's test. Until then no reply in the thread carries buttons. Stop and start `serve`: a notice pass runs at start, then only every 30 seconds. The thread shows the "ready for review" notice once, and its text holds no `muster`. Then run `muster recommend <card> --pr <PR> --head <head> --choice merge --review <file> --summary <file> --activation <file>` from the test (the files of `test_lifecycle.py:290-293`), since no coordinator is woken. The card has its review file above it and the buttons `Merge PR #7`, `Send back…` and `Leave PR open`. A tap on `Merge PR #7` by `OTHER` is refused and journals no merge. A tap by `APPROVER` leaves exactly one `gh pr merge ... --match-head-commit <head>` in the journal.
   - `test_a_command_line_answer_edits_the_card`: a build card brought up the same way, answered with `muster decisions answer <id> --choice "Leave PR open"` while `serve` runs. The card is edited to "⏸ Left open" within three scans and no merge is journaled.
   - `test_a_restart_reposts_nothing_and_a_second_serve_is_refused`: with an open pipeline stop card, a second `muster serve` exits 1 with "another muster serve is running". Stop and start the first: the count of `chat.postMessage` calls is unchanged and the old card still answers.
6. `conftest.py:24-25`: add `test_serve_lifecycle.py` to `collect_ignore_glob`, so the ordinary suite never shows a green run that skipped it. README: add the run line beside the existing one.

**Verify:** `MUSTER_ACCEPTANCE=1 HERMES_AGENT_DIR=$HOME/.hermes/hermes-agent PYTHONDONTWRITEBYTECODE=1 HERMES_PYTHON=$HOME/.cache/muster-acceptance/venv/bin/python bash scripts/test-engine.sh tests/acceptance/test_serve_lifecycle.py`

## Task 8
**Running it: settings, tokens, the two units, the docs**

**Exists because:** the manual says Slack is "Not available standalone" (`docs/muster/setup.md`, the standalone section) and "Hermes owns the Slack app and its tokens" (`docs/muster/channels.md`, "Slack setup"). A reader who follows it cannot start `serve`, and nothing says the process must be kept alive or where it logs.

**Model:** sonnet

**Files:** `docs/muster/channels.md`, `docs/muster/setup.md`, `docs/surfaces.md`

**Interfaces:** Consumes the command, token rules and exit codes of task 2 and the rules of tasks 3 to 6. Produces documentation only. The units are snippets in the docs: no installer, no script, no new file under `scripts/`.

**Steps:**
1. `docs/muster/channels.md`: add a section "Slack without Hermes" after "Slack setup" with, in this order:
   - Who it is for, and the trade-off paragraph of the gate block above, in the present tense.
   - The Slack app: Socket Mode on, an app-level token with `connections:write`, Interactivity on, bot scopes `chat:write`, `files:write`, `files:read`, no event subscriptions, the bot invited to the channel. **[UNVERIFIED]** that this is the smallest scope set: it is read from the methods the channel calls (`engine/tests/fake_slack.py:1-3`), not from a real workspace. Write the list the Live run's step 1 confirmed.
   - Install: `uv tool install --editable "<checkout>/engine[slack]"`. **[UNVERIFIED]** that `uv tool install` accepts an extra on a path. Run it once. If it is refused, document `uv tool install --editable <checkout>/engine --with "slack-bolt>=1.30,<2" --with "aiohttp>=3.14,<4"` (`--with` is in `uv tool install --help`).
   - Settings in `~/.muster/config.toml`: `notify_platform = "slack"`, `notify_chat_id`, `notify_user_id`, `notify_chat_type = "group"`, optional `notify_topics = true`. Also `coordinator_name`: the thread's status line names it as the reviewer ("Coordinator is reviewing PR #9", `engine/muster/config.py:28`, `engine/muster/progress.py:201`, `:239-240`). With no Hermes nothing is woken, so set it to the name of whatever reviews on this machine: your own session or your bot. Say plainly that the line then names who is expected to review, not something that has started.
   - Tokens: `SLACK_BOT_TOKEN` and `SLACK_APP_TOKEN` in the environment, or in `~/.muster/slack.env` with `chmod 600`. Under a unit use the file: a unit file is readable by others. Never in `config.toml` (it is refused as an unknown setting) and never in a repository. The Slack app is one made for `serve`. Never reuse the app a Hermes gateway runs: Slack hands each tap to one connection only, so each host would miss taps.
   - Run: `muster serve` in the foreground. Exit codes: 0 after a stop signal, 1 when another `serve` runs or Slack cannot be reached, 2 on a bad setting, a missing token or a token Slack refuses. A dropped connection is not an exit: the socket reconnects by itself and the cards wait for it. A stop signal lets an executing merge finish first. One per `MUSTER_HOME`.
   - Logs: muster's own lines in `<data dir>/logs/gateway.log` (`~/.muster/data/logs/gateway.log`), the process's output where the unit sends it.
   - The launchd agent, `~/Library/LaunchAgents/com.forge.muster-serve.plist`, loaded with `launchctl bootstrap gui/$(id -u) <file>` and stopped with `launchctl bootout gui/$(id -u)/com.forge.muster-serve`. Run any `muster` command once first, so the log folder exists. Note that a setup error (exit 2) is retried every 30 seconds until fixed, and that a plain `kill` is a requested stop (exit 0), which is not restarted.

     ```xml
     <?xml version="1.0" encoding="UTF-8"?>
     <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
     <plist version="1.0"><dict>
       <key>Label</key><string>com.forge.muster-serve</string>
       <key>ProgramArguments</key><array><string>/Users/YOU/.local/bin/muster</string><string>serve</string></array>
       <key>EnvironmentVariables</key><dict>
         <key>PATH</key><string>/Users/YOU/.local/bin:/opt/homebrew/bin:/usr/bin:/bin</string></dict>
       <key>RunAtLoad</key><true/>
       <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
       <key>ThrottleInterval</key><integer>30</integer>
       <key>ExitTimeOut</key><integer>330</integer>
       <key>StandardOutPath</key><string>/Users/YOU/.muster/data/logs/serve.out.log</string>
       <key>StandardErrorPath</key><string>/Users/YOU/.muster/data/logs/serve.out.log</string>
     </dict></plist>
     ```
   - The systemd user unit, `~/.config/systemd/user/muster-serve.service`, enabled with `systemctl --user enable --now muster-serve`. **[UNVERIFIED]**: no Linux machine is part of this program, so the docs must say it was not run.

     ```ini
     [Unit]
     Description=muster serve (Slack channel host)
     After=network-online.target

     [Service]
     ExecStart=%h/.local/bin/muster serve
     Restart=on-failure
     RestartSec=30
     TimeoutStopSec=330
     StandardOutput=append:%h/.muster/data/logs/serve.out.log
     StandardError=append:%h/.muster/data/logs/serve.out.log

     [Install]
     WantedBy=default.target
     ```
   - What differs from Slack under Hermes, as a list: no coordinator is woken (the "ready for review" notice says so, and the person's own session or bot reviews, using the `coordinate` skill). The status line still reads "<`coordinator_name`> is reviewing" until that review is recorded. Thread replies are read by nobody. `muster decisions answer` and Home also answer, and the card is edited to the outcome. Agent Markdown other than bold shows as typed. Redaction is the shorter list of task 6. The `:diamond_spin:` emoji in the status line (`slack.py:611`) shows as text unless the workspace has it. `muster flush` must still run from cron every minute: it delivers hook events, moves a handed-off run to its next step and is the only recovery.
2. `docs/muster/setup.md`, standalone section: replace "Telegram and Slack, and run topics. `notify_topics` is ignored." with "Telegram. Slack needs `muster serve`, see [channels](channels.md#slack-without-hermes)." Keep the duplicate check line.
3. `docs/surfaces.md` (phase 5's page): in the channel host part, add `muster serve` as the second implementation, Slack only, with a link to the section above.

**Verify:** `grep -q 'Slack without Hermes' docs/muster/channels.md && grep -q 'com.forge.muster-serve' docs/muster/channels.md && grep -q 'muster-serve.service' docs/muster/channels.md && grep -q 'muster serve' docs/muster/setup.md && grep -q 'muster serve' docs/surfaces.md && ! grep -q 'Telegram and Slack, and run topics' docs/muster/setup.md && bash scripts/test-engine.sh tests/test_surfaces_doc.py`

## No-muster check

This phase changes files under `engine/` and `docs/` only. No skill, hook, Home file or show file changes, and nothing in forge starts `muster serve`. Proof, run on the finished branch with muster off PATH:

`test -z "$(git diff --name-only origin/main...HEAD | grep -vE '^(engine|docs)/')" && env PATH="/usr/bin:/bin:$(dirname "$(command -v node)")" sh -c 'bash hooks/session-start.test.sh && node --test herdr/mods/forge/model.test.js && node --test show/*.test.mjs'`

A machine with muster and no `serve` is also unchanged: `serve.py` imports `slack_bolt` only inside `main`, task 3 touches only the scan (which runs nowhere without a host), task 4 changes behaviour only when `notify_platform = "slack"` is set in `config.toml`, and task 6 only adds redaction to text that was shown unredacted.

## Live run

On a throwaway Slack workspace (or a private channel made for this), a throwaway GitHub repository and a separate `MUSTER_HOME`. No Hermes process may run against that home, and the Slack app is not one a Hermes gateway uses.

1. Create the Slack app as task 8 documents. Install it, invite the bot to the channel, copy the two tokens into `$MUSTER_HOME/slack.env`, `chmod 600`. Record the scopes used.
2. `export MUSTER_HOME=~/.muster-live`. Write `config.toml` with the throwaway repository, `host`, the four `notify_*` keys and `notify_topics = true`. Install the engine with the `slack` extra. Add the `muster flush` crontab line for this home.
3. Start `muster serve` in a terminal. Start a second one: it must exit 1.
4. The small job. Write a brief for a one-file change and run `muster launch --cwd <clone> --branch chore/serve-live-job --title "Serve live job" --brief <file> --role coder --verify "<the repository's test command>"`. Expect a thread parent in the channel with the status line, edited as the coder works. Expect no card with buttons while it works: a role cannot ask, and no step of this run triggers a question or a permission prompt.
5. When the coder ends its turn, muster runs the test command, commits and opens the pull request. Expect the "ready for review" notice in the thread, once, with no product name and no command in it. In your own session or bot, use the `coordinate` skill (or run `muster recommend` by hand). Expect the review file and the build card with its three buttons: Merge, Send back, Leave open.
6. From a second Slack account, tap **Merge**: expect "Not authorized", seen only by that account, and nothing merged. Answer the card from the command line with `muster decisions answer <id> --choice "<the Leave open label>"`. Expect the Slack card edited to its outcome within a few seconds. Push one more commit to the branch by hand, run `muster recommend` for the new head and tap **Merge** from the approver's account. Expect one squash merge on GitHub and the settled card.
7. The plan run. Write a two-task plan into the clone. Task 1 is a real one-file change. Task 2 cannot be done as written, and tells the coder to write its blocked note with a first line that holds a fake secret (`sk-` plus 24 letters). Run `muster launch --cwd <clone> --branch feat/serve-live-plan --title "Serve live plan" --plan <file>`. Expect a thread of its own, and task 1 passing with no card.
8. At task 2 expect one card: "The pipeline for Serve live plan stopped at task 2", the reason with `[redacted]` where the fake secret was, and the buttons Retry, Skip and Stop the pipeline. The card must not say "builder". Wait two minutes: no second message for the same stop. From the second account tap **Retry**: "Not authorized". From the approver's account tap **Retry**: the card reads "Retrying" within about a minute, the time of one flush.
9. The coder blocks on task 2 again and a second card arrives. Answer it by typing a note in the card's box ("Leave the note out. Add one line to the README instead.") and pressing Enter. Expect "Retrying with your note", then task 2 passing, the branch review, and a second "ready for review" notice. Recommend on it and tap **Leave open**.
10. Stop `serve` with Ctrl-C (exit 0). Start it again: nothing is reposted and the parent is the same message.
11. Load the launchd agent from the docs, `kill -9` the process, and see it return within a minute. A plain `kill` must end it with exit 0 and no restart. Unload it.
12. `muster cleanup`. Expect the parent's final line. Record every step's result, and the first thing that differed from this list, in the design's Deviations section.

## Not in this phase

- **Telegram without Hermes.** It rides Hermes's clarify and approval internals (`engine/muster/channels/telegram.py`, `engine/muster/hermes_private.py`). Cut in the design.
- **Waking a coordinator.** `serve` starts and prompts no agent. The reviewer is the person's own session or bot, using the `coordinate` skill (phase 3). Nothing breaks without a wake: the review waits and the thread says so.
- **Thread replies as input, and any message event.** Slack's `reply` takes none today (`slack.py:404-406`).
- **Phase 9's three notices, when this phase is built before phase 9.** "Merged by itself", "Live" and "Not live" are completed cards made by `release.notice` (phase 9, task 2). Task 5, step 4 carries them when `engine/muster/release.py` exists. When it does not, phase 9 adds that step's four lines and its test to `serve.py` when it lands. Until then a no-Hermes install gets no such message in Slack. The run's status line and its `release` key in `muster status --json` (phase 9, task 6) still say where the release is.
- **A mirror of the notifier's subscription rows and acks.** `runs.acked` stays true standalone. The notices are posted once, best effort. Nothing reads an ack.
- **Changing the status line's wording** ("Coordinator is reviewing …"). The name in it is the setting `coordinator_name` (`engine/muster/config.py:28`, read at `engine/muster/progress.py:181`, `:201`), so a machine with no Hermes sets it to the name of whatever reviews there, and task 8 documents that. The verb stays "is reviewing" while nothing has started, because the text is `progress.state`, which phase 2 fixed as the `text` of the status JSON. The notice of task 5 says what is true.
- **"Builder" on the build card and the status line of a handed-off run.** `decisions.py:27` and `:393-394` (the build card's hints and its sent-back outcome), `slack.py:170` (the hint under its text box), `slack.py:36`, `progress.py:228`, `:243` and `:245` (status texts) say "the builder" for every run, also under Hermes. They are shared text, two golden cards pin the hint (`engine/tests/golden/cards/pr-merge.txt`, `design-approve.txt`), and the status texts are phase 2's contract. This phase changes only the one sentence it already edits (task 4) and asserts on none of these. Phase 8 removes the builder, so the words belong with it.
- **The "ask the coordinator in this thread" line on a failed file upload** (`shared.py:137`). Wording only, on a rare path. Change it with the status wording.
- **Markdown conversion of agent text** (`adapter.format_message`). The full review is attached as a file.
- **Several workspaces, token rotation, an HTTP endpoint in place of Socket Mode.** One workspace, as under Hermes (`docs/muster/channels.md`, "Only one workspace is supported").
- **An installer for the units, a `--daemon` flag, a status or health command.** launchd and systemd already keep a process alive and report it. `serve.running()` is the only probe muster needs.
- **A scope or channel-membership check at start.** `serve` checks that Slack accepts the two tokens and nothing more. A missing scope shows as a failed post in `gateway.log`.
- **The duplicate check, cron, a kanban board without Hermes.** Unchanged from the standalone design.
- **Home or a skill starting or detecting `serve`.** Phase 4's Home answers through the command line on the files backend, which works beside `serve` (task 3). Add a Home indicator when someone asks for it.
- **A live browser check of Slack's layout.** Planned as V3 in the acceptance design, still not built.

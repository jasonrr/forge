"""channels: where muster talks to the human, one module per platform, picked by `notify_platform`'s name.

A channel module is a peer of the others and never imports muster.gateway; the neutral helpers and the answer hub
they share are in muster.channels.shared. The contract every channel module meets (docstring only, no base class;
tests/test_channels.py is its test):

- `name`: Hermes's platform name. `durable_prompts`: True when a sent prompt stays answerable across a gateway
  restart (Slack: muster reads the request file on each tap), False when each boot presents open requests again
  (Telegram: Hermes keeps its prompts in memory).
- `register(ctx) -> bool`: wire the Hermes surfaces; False when this Hermes lacks them.
- `validate(settings) -> list[str]`: the names of missing or invalid settings; `config.require` joins them.
- `home() -> str`: the chat used when `notify_chat_id` is empty.
- `async destination(req) -> (ready, meta)`: where the request's run talks now, lifecycle-aware.
- `async present(req, meta, questions) -> Sent`: post only the question indexes given.
- `async present_approval(req, meta) -> Sent`. `Sent = {"messages": {str(n): [new ids]}, "failure": str | None}`.
- `async outcome(req) -> bool`: edit every message of an ended request to `req["outcome"]`.
- `async refresh(req) -> bool`: durable prompts only: an open request's messages again as it reads now, controls kept.
- `async edit(chat, mid, text)`: a message's text in place of its controls (a superseded message, or an approval
  question a design review stands in for).
- `release(rid)`, `release_ended(live)`, `track(req)`: the in-process state of a request (no-ops on Slack).
- `async reply(event) -> dict | None`: pre_gateway_dispatch; {"action": "skip"} when muster took the message.
- `async steps()`: one lifecycle pass over the conversations (topics, threads).
- `async show(run_card, line, saved) -> dict | None | False`: the run's one status message (muster.progress): post
  it once or edit it; {mid, thread} once shown, None when it cannot be shown yet (nothing sent), False when the
  platform refused (tried again after progress.RETRY). Raises only when a post's outcome is unknown.
  `line` and the run's name are outside text (check names, issue titles): the channel escapes them for its markup.

The host: what runs a channel. Hermes's gateway is the only one today. These are the only members of the host that
muster.gateway, muster.channels.shared and muster.channels.slack may use (tests/test_channel_host.py scans the three
files and fails on any other). A second host supplies exactly these.

- `ctx.get_config(key, default)`: one muster setting (also what config.load(ctx) calls).
- `ctx.spawn_task(coro, name=None)`: run a coroutine as a task on the host's loop; the host cancels it on unload.
  Returns that task as an asyncio.Task does: `done()` is False until it ends, and `get_loop()` is the loop object it
  runs on. muster keeps its scan's task and starts another on a connect when it is done or on another loop.
- `ctx.register_platform_handler("slack", factory)`: the host calls `factory(app, adapter)` on each connect, on its
  loop. `adapter` may be None.
- `ctx.register_slack_action_handler(pattern, callback)`: the host calls `callback(ack, body, action)` for each
  block action whose action_id matches; body is Slack's block_actions payload unchanged.
- `app.client`: Slack's AsyncWebClient holding the bot token, which muster never reads. Nothing else of app is used.
- `client.chat_postMessage(**kw)`: Slack's AsyncWebClient method, called with keywords and answering as slack_sdk
  does; a failure Slack answered raises with Slack's error code in `.response["error"]`. A call Slack never answered
  (a timeout, a dropped connection) raises without `.response` (absent or None): the post may have landed, and muster
  does not post a run's status message again after one. The next five are the same.
- `client.chat_update(**kw)`
- `client.chat_postEphemeral(**kw)`
- `client.chat_getPermalink(channel=, message_ts=)`
- `client.files_upload_v2(**kw)`
- `client.files_info(file=)`
- `adapter.format_message(text)`: optional; Markdown to Slack mrkdwn. Without it muster converts its own bold only.
- `event.source`: who sent the message handed to gateway.on_dispatch (Hermes's pre_gateway_dispatch hook).
- `event.text`: that message's text.
- `source.platform`: the platform's name, or an object whose `.value` is the name.

Not in the host: Telegram uses more of Hermes (ctx.register_telegram_handler, tools.clarify_gateway, tools.approval,
the adapter's send, edit_message, send_exec_approval and bot, and the private names in muster/hermes_private.py), so
it runs on Hermes only. Outside these three files muster also reaches Hermes for the run card and its notifier
(core.kanban, core.subscribe), the profile and paths (core.operating_profile), redaction (core.display) and gateway
readiness (decisions.gateway_up); a second host answers those in core and decisions, not here.
"""

import importlib

from ..config import ConfigError

NAMES = ("telegram", "slack")


def get(name):
    if name not in NAMES:
        raise ConfigError(f"muster: notify_platform {name!r} is not one of {', '.join(NAMES)}")
    return importlib.import_module(f"{__name__}.{name}")

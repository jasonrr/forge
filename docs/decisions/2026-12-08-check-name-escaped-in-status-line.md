# Root cause: jasonrr/forge#443

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script does not show Telegram drawing a link. It shows that the raw `[x](url)` reaches Hermes's `adapter.send` / `edit_message`. Hermes's real adapter is not readable inside this run's walls. That it turns Markdown into Telegram MarkdownV2 comes from `docs/learnings.md:285`.

# Root cause: Telegram's status message sends outside text with no escaping (#443)

**Decision:** fix it in `engine/muster/channels/telegram.py` `show()`. Escape the whole status text there before it goes to Hermes. Do not fix it in `progress.told()`.

## Cause

`telegram.show()` (`engine/muster/channels/telegram.py:476-497`) builds `text = f"{progress.name(...)}\n{line}"` at line 487. It hands that text unchanged to `T.adapter.edit_message` (line 250, through `edit()`) and `T.adapter.send` (line 492). Hermes's `adapter.send` converts Markdown to MarkdownV2 (`docs/learnings.md:285`). So any `[x](url)` in the text is sent as a live link.

Slack's `show()` escapes the same text in its own module: `slack.headline()` (`engine/muster/channels/slack.py:602-613`) runs the title and the line through `shared.slack_text`. `slack.mrkdwn()` (`slack.py:107-116`) also breaks links with `.replace("](", "]​(")`. Telegram has no matching step. That is the only difference between the two paths.

Every channel gets its text from one caller: `gateway.show_progress` → `CHANNEL.show(run_card, text, saved)` (`engine/muster/gateway.py:194`). But each platform has its own markup, so the escape has to be done inside each chan

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Repro for jasonrr/forge#443. Run from the worktree root. Exits non-zero while outside text (a check name, an issue
# title) reaches Telegram's status message unescaped. Copies engine/ to a scratch folder (the worktree is read-only
# for this run), adds the test there, and runs it with the engine's own Python.
set -uo pipefail
root=$(pwd)
here="$(cd "$(dirname "$0")" && pwd)"
work="${TMPDIR:-/tmp}/repro-443"
rm -rf "$work"; mkdir -p "$work"
rsync -a --exclude .venv --exclude .pytest_cache --exclude __pycache__ "$root/engine/" "$work/engine/"
cp "$here/test_repro_443.py" "$work/engine/tests/test_repro_443.py"
py="${HERMES_PYTHON:-$root/engine/.venv/bin/python}"
cd "$work/engine" && env -u MUSTER_PANE "$py" -m pytest -q -p no:cacheprovider tests/test_repro_443.py
~~~~

## A note from the run's orchestrator

Escape in telegram.show() on the whole text (title line and status line), not in progress.told(): Slack and the saved progress text read told() too. Reuse the link break slack.mrkdwn already uses ("](" to "]\u200b(", slack.py:113); moving it into one shared helper that both call is fine. Do not use MarkdownV2 escaping (telegram.helpers.escape_markdown): Hermes takes plain Markdown and converts it, so the marks would show. Add a test with the fake Hermes adapter for the first post, the edit, and an issue title. Add one sentence to the channel contract (channels/__init__.py, show) that line is outside text the channel must escape. In the PR, say that Hermes's real converter was not read here, so whether **, _ or a backtick in a name also needs escaping is still open.

## Still open

Hermes's real Markdown converter was not readable in this run, so whether `**`, `_` or a backtick in a check name or issue title also needs escaping is still open. This fix breaks only `[x](url)` links.

## Deviations

- T1 commit 8bcbb79 — deviation: none — not fixed: none
- T2 commit 22c91ff — deviation: none — not fixed: none

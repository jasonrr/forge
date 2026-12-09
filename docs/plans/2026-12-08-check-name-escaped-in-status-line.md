# Telegram's status message breaks links in outside text (#443)

**Goal:** a check name or an issue title that holds `[x](url)` shows as plain text in Telegram's status message. Today it is sent as a live link. Telegram's `show()` now breaks every Markdown link in the whole status text (title line and status line) before the text goes to Hermes. It uses the same zero-width-space break that Slack's `mrkdwn()` already uses, moved into one shared helper.

**Design:** `docs/decisions/2026-12-08-check-name-escaped-in-status-line.md`

**Branch:** `fix/check-name-escaped-in-status-line`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_slack.py tests/test_gateway.py tests/test_channels.py tests/test_channel_host.py && (cd engine && .venv/bin/python -m ruff check muster tests)`

Rules for every task:

- Paths are relative to the repository root. Read `engine/AGENTS.md` before you change engine code.
- Run engine tests only with `bash scripts/test-engine.sh <files>`. The paths after it are relative to `engine/`, for example `tests/test_slack.py`. Never run pytest from the repository root.
- Lint must pass after each task: `cd engine && .venv/bin/python -m ruff check muster tests`.
- The zero-width space: in every code block below, it is written as the six visible characters `\u200b` (a Python string escape). Type exactly those six characters. Never paste a real invisible character into a file. `engine/muster/channels/slack.py:113` already writes it this way.
- Do not change `progress.told()` or `progress.name()`. Slack and the saved progress text read them too. The escape belongs in each channel, because each platform has its own markup.
- Do not use MarkdownV2 escaping (`telegram.helpers.escape_markdown`). Hermes takes plain Markdown and converts it, so the escape marks would show to people.
- Followed records: `docs/learnings.md:284-285` (Slack: escape with `shared.slack_text` first, then convert; Telegram: only an `adapter.send` message gets Hermes's MarkdownV2 conversion, which is why the status message needs this). `docs/decisions/2026-10-08-decision-channels.md` (the channel contract in `engine/muster/channels/__init__.py`).

What was checked before choosing custom code: the fix is one `str.replace` that the repo already owns (`engine/muster/channels/slack.py:113`). No library is needed. `telegram.helpers.escape_markdown` from python-telegram-bot is wrong here: it escapes for MarkdownV2, but Hermes converts plain Markdown, so its backslashes would show. The plan moves the existing replace into one shared function, so the two channels cannot drift apart. The planner ran the full change in a scratch copy: the new Telegram test fails before the fix and passes after it, and `tests/test_slack.py`, `tests/test_gateway.py`, `tests/test_channels.py`, `tests/test_channel_host.py` and ruff all pass.

## Task 1
**One shared link break, used by Slack**

**Exists because:** Telegram needs the same link break that Slack's `mrkdwn()` has inline; a second copy of the replace in `telegram.py` could drift from Slack's.

**Model:** haiku

**Files:** `engine/muster/channels/shared.py`, `engine/muster/channels/slack.py`, `engine/tests/test_slack.py`

**Gives to Task 2:** `shared.unlink(s) -> str`. It returns `str(s)` with every `"]("` replaced by `"]\u200b("` (Python escape `\u200b`: a zero-width space after the `]`). The text reads the same to a person, but Hermes's Markdown converter no longer sees a link.

**Steps, test first:**

1. In `engine/tests/test_slack.py`, add this test right after `test_agent_markdown_links_cannot_ping_mention_or_disguise_a_link` (about line 1208). `shared` is already imported at the top of the file. Type `\u200b` as six visible characters.

```python
def test_unlink_breaks_every_markdown_link_and_keeps_the_words():
    out = shared.unlink("[a](https://x.example) and [b](!here)")
    assert "](" not in out
    assert out == "[a]\u200b(https://x.example) and [b]\u200b(!here)"
    assert shared.unlink("no link [here] (x)") == "no link [here] (x)"
    assert shared.unlink(443) == "443"
```

2. Run `bash scripts/test-engine.sh tests/test_slack.py`. The new test fails with `AttributeError: module 'muster.channels.shared' has no attribute 'unlink'`.

3. In `engine/muster/channels/shared.py`, add this function right after `slack_text()` (about line 243), before the `# -- conversation lifecycle guards` comment. Keep two blank lines around it.

```python
def unlink(s):
    """Outside text with every Markdown link broken: a zero-width space after "]" stops "[x](url)" from becoming a
    link when Hermes converts the Markdown (Slack mrkdwn, Telegram MarkdownV2). The text reads the same."""
    return str(s).replace("](", "]\u200b(")
```

4. In `engine/muster/channels/slack.py`, in `mrkdwn()` (about line 113), change this line (search for `.replace("](", "]\u200b(")`)

```python
    escaped = shared.slack_text(text).replace("](", "]\u200b(")
```

to

```python
    escaped = shared.unlink(shared.slack_text(text))
```

Keep the comment above that line as it is. The existing test `test_agent_markdown_links_cannot_ping_mention_or_disguise_a_link` proves that Slack still breaks links.

5. Run the tests and lint again. All pass. Run `perl -CSD -ne 'print "$ARGV:$.\n" if /\x{200B}/; close ARGV if eof' engine/muster/channels/*.py engine/tests/*.py`. It prints nothing: no real invisible character is in a file.

**Verify:** `bash scripts/test-engine.sh tests/test_slack.py tests/test_channel_host.py`

## Task 2
**Telegram's status message breaks links in the title and the line**

**Exists because:** `telegram.show()` (`engine/muster/channels/telegram.py:487`) sends `f"{progress.name(...)}\n{line}"` unchanged to `T.adapter.send` and `T.adapter.edit_message`; Hermes turns any `[x](url)` from a check name or an issue title into a live link (#443).

**Model:** sonnet

**Files:** `engine/muster/channels/telegram.py`, `engine/muster/channels/__init__.py`, `engine/tests/test_gateway.py`, `docs/decisions/2026-12-08-check-name-escaped-in-status-line.md`

**Takes from Task 1:** `shared.unlink(s) -> str` in `engine/muster/channels/shared.py`. If it is missing, add it exactly as below before you start, right after `slack_text()`. Type `\u200b` as six visible characters.

```python
def unlink(s):
    """Outside text with every Markdown link broken: a zero-width space after "]" stops "[x](url)" from becoming a
    link when Hermes converts the Markdown (Slack mrkdwn, Telegram MarkdownV2). The text reads the same."""
    return str(s).replace("](", "]\u200b(")
```

**Pattern followed:** Slack escapes the same two parts in its own module: `slack.headline()` (`engine/muster/channels/slack.py:602-613`) and `slack.mrkdwn()` (`slack.py:107-116`). Telegram gets the matching step in its own `show()`. The test follows the status-message tests in `engine/tests/test_gateway.py` (section `# -- the run's status message (#46)`, about line 1994). They use the fake Hermes adapter `tests/fake_hermes.py` `Adapter`: `send()` appends `(chat, text, thread)` to `.notes`, and `edit_message()` appends `(chat, mid, text)` to `.edits`.

**Steps, test first:**

1. In `engine/tests/test_gateway.py`, add this test inside the status-message section, right after `test_a_question_shows_waiting_at_once_below_nothing_and_its_answer_ends_it` (about line 2090). `config`, `core`, `progress`, `telegram`, `run` and `P` are already in scope there. The autouse `hermes` fixture installs the fake adapter. Type `\u200b` as six visible characters.

```python
def test_outside_text_in_the_status_message_is_never_a_link(monkeypatch):
    """#443: an issue title and a check name reach Telegram with every Markdown link broken, on the first post and
    on each edit; Hermes's Markdown conversion would make them live links."""
    monkeypatch.setitem(config.settings, "repos", ["o/r"])
    core.save_json(core.intake_dir() / P / "launch.json",
                   {"card": P, "repo": "o/r", "issue": 443, "title": "Fix [title](https://evil.example)"})
    line = "PR #9 · checks failed: [check](https://evil.example)"
    shown = run(telegram.show(P, line, {}))
    [(_, first, _)] = telegram.T.adapter.notes
    title, status = first.split("\n")
    assert "](" not in first
    assert "[title]\u200b(https://evil.example)" in title  # the issue title: still readable, no longer a link
    assert status == "PR #9 · checks failed: [check]\u200b(https://evil.example)"
    assert run(telegram.show(P, line, shown)) == shown
    [(_, mid, edited)] = telegram.T.adapter.edits
    assert mid == shown["mid"] and edited == first
```

2. Run `bash scripts/test-engine.sh tests/test_gateway.py`. The new test fails on `assert "](" not in first`. The planner saw this failure in a scratch copy; the text was `Fix [title](https://evil.example) · #443\nPR #9 · checks failed: [check](https://evil.example)`.

3. In `engine/muster/channels/telegram.py`, in `show()` (about line 487), change

```python
    text = f"{await asyncio.to_thread(progress.name, run_card, ref)}\n{line}"
```

to

```python
    # The title and the line hold outside text (an issue title, a check name); Hermes converts Markdown, so every
    # "[x](url)" is broken first (#443). Whether **, _ or ` in a name also need escaping is open: Hermes's
    # converter was not read.
    text = shared.unlink(f"{await asyncio.to_thread(progress.name, run_card, ref)}\n{line}")
```

The same `text` goes to both `edit()` and `T.adapter.send`, so the first post and every edit are covered. `shared` is already imported in `telegram.py` (line 33).

4. In `engine/muster/channels/__init__.py`, the `show` bullet of the channel contract (about lines 22-24) ends with `Raises only when a post's outcome is unknown.` Add this sentence after it, on the same bullet, wrapped at 120 characters like the lines around it:

```
`line` and the run's name are outside text (check names, issue titles): the channel escapes them for its markup.
```

5. The design asks the pull request to say that one question is still open. Muster writes the pull request body itself, so a final message does not reach it; the design file does, because it stays in the pull request's diff. At the end of `docs/decisions/2026-12-08-check-name-escaped-in-status-line.md`, add a blank line, then a heading line that is exactly `## Still open` (two `#` marks, a space, then the words), then a blank line, then this paragraph. Change nothing else in that file.

```markdown
Hermes's real Markdown converter was not readable in this run, so whether `**`, `_` or a backtick in a check name or issue title also needs escaping is still open. This fix breaks only `[x](url)` links.
```

6. Run the tests and lint again. All pass. The existing status-message tests still pass: their names and lines hold no `](`. Run `perl -CSD -ne 'print "$ARGV:$.\n" if /\x{200B}/; close ARGV if eof' engine/muster/channels/*.py engine/tests/*.py`. It prints nothing.

**Verify:** `bash scripts/test-engine.sh tests/test_gateway.py tests/test_channels.py tests/test_channel_host.py && grep -q '^## Still open$' docs/decisions/2026-12-08-check-name-escaped-in-status-line.md`

## Not in this plan

- Escaping `**`, `_` or a backtick in the status message. The design leaves this open, because Hermes's converter could not be read. Task 2 says so in a code comment and in the design's `## Still open` section, which the pull request's diff shows.

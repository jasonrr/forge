# Make the "Make it live" card legible

## Problem

A Sandboxed run that merged leaves a row in Home's Needs you lane: the engine's `<run>:activation` row. Its card is hard to read and its words are not explained.

- Home draws the row's text as one grey paragraph (`rowCard` in `home/model.js` puts `problem.text` in `card.text`; `views.js` draws it in one `<p class="why">`). Line breaks are lost, the pull request address is plain text, and `code` is not drawn as code. A handoff of 1500 characters with five parts (Merge triggers, Steps, Who, Verify live, Rollback) reads as one block.
- The engine's words are "Activate · <run> (PR #N)" and "Merged; activation not verified." A person does not know what "activate" means or what to do.

Followed: `GLOSSARY.md` (Activation), `home/AGENTS.md` (`POST /activated`, the markdown rules), `docs/decisions/2026-12-12-one-run-record-no-cards.md`.

## Chosen approach

The human approved the title, the first line, the button and this layout from a mockup:

```
● Your move
Make it live · DBAPIError... (PR #736)                          [ Done ]
Merged. Not confirmed live. Follow the steps below.   Open PR #736 ↗

Merge triggers  nothing. Verified: bot-service-deploy.yml runs on ...
Steps           1) Deploy bot-service as usual: push the `canary` tag, then promote-canary.
                No new setting, secret, migration or dependency.
Who             Jason (or whoever runs bot-service deploys)
Verify live     `gcloud run revisions list ...` shows a new revision serving traffic.
Rollback        promote the previous revision in Cloud Run, or revert the PR and redeploy.
```

**Engine words** (`engine/muster/decisions.py`, `engine/muster/progress.py`). Only words a person reads change. The code, the record key `activation`, the command `muster activated` and the row id `<run>:activation` keep their names.

- Title, in `handoff`: `Make it live · <run> (PR #N)`.
- First line, in `activation_for` for kind `steps`: `Merged. Not confirmed live. Follow the steps below.` It never says "not live": a merge can deploy by itself, and the engine knows only that nobody checked.
- The same fault in the other strings a person reads gets the same words: the Merge outcome in `merged` ("Not confirmed live: its steps are in its Make it live row under blocked."; the `pending` and `unknown` lines likewise say "not confirmed live" and "Make it live row") and the final status line in `progress.py` ("not confirmed live at merge; current state in its Make it live row").
- The button stays `Done`, and its confirm text stays.

**Home layout** (`home/model.js`, `home/page.js` or `server.js`, `home/app/views.js`, the CSS in `page.js`). One rule for every problem card, not only this row: the card carries the problem's text as safe HTML made by `markdownLines` (the existing function that draws a request's question: no HTML, no picture, only http(s) links, a newline is a line break), and `views.js` draws it with the existing `Markdown` component in place of the plain `<p>`. That gives line breaks, a link for the pull request address and `code` as code.

On top of that, a pure function in `model.js` splits a text into parts before `markdownLines` runs: a part starts at each of the labels `Merge triggers:`, `Steps:`, `Who:`, `Verify live:`, `Rollback:` (at the start of a line or after a sentence end), so a handoff written as one run-on paragraph is still drawn one label per line. Text before the first label stays as it is. A text with none of the labels is one part. The card draws labelled parts as a two-column list (label, value); on a narrow screen the label sits above its value. The split is for drawing only: the confirm digest of `POST /activated` still covers the engine's text unchanged.

**Refinements found while planning.** `markdownLines` would change the engine's words (a `*` or `_` in a command is read as emphasis, a `#` line as a heading) and makes no link of a bare address. So a problem's text has a renderer of its own, `markdownPlain` in `home/markdown.js`: line breaks, code, lists and http(s) links only. The pull request's own line is drawn as the link "Open PR #N". All five labels split only at the start of a line or after the end of a sentence. Done stays at the top of a long card. A problem card keeps its repository label as its small first line. The rows and messages for a merge with no reviewed handoff ("Activation unknown: …") start "Merged. Not confirmed live, and no reviewed steps: …" (the Merge outcome: "Not confirmed live, and no reviewed steps: …"); "check before activating" becomes "check before you follow the steps". "Nothing to activate" keeps its words. `docs/muster/reference.md` quotes the strings and changes with them.

**Coordinator's handoff** (`engine/skills/coordinate/SKILL.md`, then copy to `skills/coordinate/`): the activation handoff is written one label per line, in the order Merge triggers, Steps, Who, Verify live, Rollback.

**Records.** `GLOSSARY.md` Activation gains one sentence: a card names it "Make it live" and "not confirmed live". `home/AGENTS.md` says "Make it live row" where it says "Activate row", and names the split function and that a problem's text is a third use of `markdownLines`.

**Choice made without asking:** a row recorded before this change keeps its stored title ("Activate · …") and first line. Home's new layout applies to it at once. It leaves when the person taps Done.

**Tests.** Engine: the strings in `tests/test_decisions.py`, `test_activation.py`, `test_cleanup.py`, `test_status.py`, `test_progress.py`, `test_carry_cards.py`. Home: fixtures in `api.test.js`, `answer.test.js`, `row-action.test.js`; a new `model.test.js` case for the split (labels on lines, a run-on paragraph, a text with no label, a label word inside a sentence value); a `markdown.test.js`-style check that a problem's HTML lets no HTML or non-http link through; `node home/layout-check.mjs` with a seeded activation row of 1500 characters at 390 px and 1280 px. `bash hooks/standards.test.sh` and `bash hooks/glossary.test.sh`.

## Cut and why

- No rename of `activation` in code, commands, record keys or the glossary entry's name. Nothing a person reads on the card needs it, and the root `AGENTS.md` says removing the word is its own design.
- No "tap Release" in the first line. This card has no Release button, and a repository can have no Release rule.
- No fold ("More") for the details. The human approved the open layout.
- No rewrite of rows already recorded (see the choice above): a second copy of the words at read time, for rows that end at the next tap.
- No structured handoff fields in the record. The labels are split from text when drawn; a schema would change `muster recommend --activation` and every stored record.

## Open questions

None.

## Deviations

- T1 commit 39f64e8e — deviation: one assertion in `engine/tests/test_activation.py` changed too; the plan's "Do not change" list named the file, but its line 57 asserts what `handoff` now writes — not fixed: none
- T2 commit a7b563e7, 7aafc8df — deviation: `markdownPlain` also turns off markdown-it's `escape`, `entity` and `strikethrough` rules (they took backslashes out of commands), and the label split steps over a code span on one line; two rare p3 edges stay by choice (a label inside a double-backtick span splits; a stray backtick hides a label on its line, as markdown pairs it too) — not fixed: none
- T3 commit bcd28095, a468dbe4 — deviation: the narrow card's `.wtop` also gets `flex-wrap:nowrap` (a long fenced command widened the page at 390 px), and the layout check has a second seeded row for it — not fixed: none
- T4 commit 51c69899, plus a follow-up commit — deviation: the comments and test names under `home/` that said "Activate row" say "Make it live row" too — not fixed: none
- review commit 0bd6dc68, plus two follow-up commits on `handoffParts` — deviation: only the engine's own second line (a `https://github.com/…/pull/N` address) becomes "Open PR #N"; a link's text is shown as written, not decoded; words on a fence's opening line are drawn; the label split first hides code line by line (`hideCode`), so a label inside a fenced block does not split; CRLF is read as a newline. Rare fences that markdown reads another way (nested list markers, 4 spaces of indent, an unclosed fence in a list item) can leave later labels undrawn as rows; no text is lost — not fixed: none

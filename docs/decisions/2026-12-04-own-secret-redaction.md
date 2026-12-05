# muster hides secrets with its own function

## Problem

`core.display` (`engine/muster/core.py`) hides secrets in agent-written text before muster shows it on a card. It imports Hermes's `agent.redact.redact_approval_display`. This gives two faults (issue #290):

- Standalone muster has no Hermes. `display` then hides GitHub token shapes only (`core.SECRET`). Other secrets can reach a card.
- With no Hermes and `config.standalone` false, `display` raises. That is the state of every sandboxed run, so 78 tests fail there with `No module named 'agent'`: `tests/test_bridge.py`, `test_cards.py`, `test_conflicts.py`, `test_outside_push.py`, `test_revision_retry.py`, `test_slack.py`. On 4 December 2026 this stopped three handed-off runs.

Hermes's function is about 2,000 lines plus five helper modules, so a copy is too big to keep. The package detect-secrets was tried and missed OpenAI, Anthropic and npm keys. The human chose the rule file of gitleaks (MIT): one data file with 222 secret shapes. It is already in the repo, unchanged, as `engine/muster/gitleaks.toml`, with its notice in `engine/THIRD_PARTY_NOTICES.md`. Do not edit that file.

## Chosen approach

1. **`engine/muster/redact.py`** (new, standard library only; it imports nothing from muster, so any module may import it).
   - It reads `gitleaks.toml` beside it with `tomllib`, once, on first use.
   - Each rule's `regex` is Go syntax. 199 of the 222 compile in Python as they are. The other 23 have `(?i)` in the middle of the pattern, which Go lets apply to the rest of the enclosing group. Rewrite those when loading so they mean the same in Python (a scoped `(?i:...)` to the end of that group). All 222 must compile: a test fails if one does not.
   - A rule applies as gitleaks applies it: skip the rule when it has `keywords` and none is in the lower-cased text; the secret is the rule's `secretGroup`, else the first capture group that matched, else the whole match; when the rule has `entropy`, the secret's Shannon entropy must be at least that number.
   - Two shapes gitleaks lacks, as muster's own patterns: a password in a URL (`scheme://user:password@host`) and `core.SECRET`'s GitHub shapes.
   - `secrets(text)` returns the text with each secret replaced by `[redacted]`.
   - `display(text, prose=False)` is `secrets(text)` and then hidden characters made visible: control characters, zero-width characters and bidi controls become a visible escape such as `\u202e`. A newline and a tab stay as they are.
2. **`core.display`** calls `redact.display` first, always, in both backends. Then, when `agent.redact` imports, it passes the result through Hermes's `redact_approval_display(..., force=True, prose=prose)` as today. When the import fails it returns muster's result. It no longer raises with Hermes absent. Accepted: under Hermes a broken Hermes import now leaves muster's own protection instead of an error.
3. **`hermes_private`'s Telegram error text** gets `redact.secrets` first, then Hermes's `redact_sensitive_text` as today.
4. **Tests.** `tests/test_redact.py` passes with no Hermes: every rule compiles; one sample each of a GitHub, OpenAI, Anthropic, npm, Slack and AWS key, a private key block, a JWT and a URL password is hidden; a commit id, a git command line and a file path come back unchanged; hidden characters are shown. A test that asserts Hermes's exact mask text asserts instead that the secret is absent, so it holds with and without Hermes. The six files above pass with Hermes hidden: `cd engine && env -u MUSTER_PANE HERMES_AGENT_DIR=/nonexistent .venv/bin/python -m pytest -q tests/test_bridge.py tests/test_cards.py tests/test_conflicts.py tests/test_outside_push.py tests/test_revision_retry.py tests/test_slack.py`. They pass with Hermes too (CI has it).
5. **Packaging.** `gitleaks.toml` must be in an installed copy that is not editable: add it under `[tool.setuptools.package-data]` in `engine/pyproject.toml`.
6. **Rules and records.** `engine/AGENTS.md` says "No other Hermes feature may be reimplemented." Change it: `muster/redact.py` is the second approved one, by this decision, because muster's cards must be safe with no Hermes. Say there who keeps the shapes current: nobody on a schedule; `engine/THIRD_PARTY_NOTICES.md` says how to replace the file. Add a line to `docs/learnings.md` (a `muster:` section) that a sandboxed run has no Hermes, so a test must not need it.

Inside the sandbox there is no network and no Hermes. Every Verify must pass in that state.

## Cut and why

- A copy of Hermes's whole module: about 2,000 lines to keep current by hand.
- A new package: detect-secrets is not good enough, and the standard library reads the rule file.
- gitleaks allowlists and stop words: they stop false alarms in a code scan. On a card, a word hidden by mistake costs little.
- A script or a schedule that updates the rule file: replacing one file by hand is enough.
- Moving the other `core.SECRET.sub` callers (logs and outcomes in `hold.py`, `release.py`, `events.py`, `decisions.py`, `cleanup.py`, `core.run`) to the new function: not what stopped the runs. A later change can do it in one line each.
- A setting that turns the function off.
- A pattern for a cut private key (a `BEGIN` marker with no `END` marker). Such a key stays visible. This is an accepted limit. Each fix found new layouts, and one version ran for 26 minutes on one input.
- Hiding a key block that has other text in it. A block is hidden, as one `[redacted]`, only when nothing but key text stands between its `BEGIN` and `END` markers: base64 lines, empty lines and header lines. A block with other text in it stays visible, so an approval card shows each command in it. A key in such a block stays visible too. This is an accepted limit.
- A rule of muster's own for the value of an `Authorization` header: each new version of the rule had new faults. The gitleaks rules hide an `Authorization` key only in some curl commands, or when the key has a known shape. Any other `Authorization` key stays visible in standalone muster. This is an accepted limit. Under Hermes, Hermes's function on top hides it.

## Open questions

None.

## Deviations

- T1 commit 526fa69 — deviation: 4 fix rounds after a failed check or a review finding; the review's open findings were parked at the round limit, none of them a p1 — parked: https://github.com/jasonrr/forge/issues/304 and p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit 1822a47 — deviation: 1 fix round after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- T3 commit 5b409d0 — deviation: none — parked: none
- T4 commit 60d2543 — deviation: none — parked: p3 notes in the pull request comment "Task 4: notes from the review, not fixed"

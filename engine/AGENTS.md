# hermes-muster: agent rules

## Hermes is one host

muster's goal is to write as little standalone code as possible. Reuse Hermes, so muster inherits what Hermes builds next.

- **Use Hermes's approved surfaces and APIs.** These are the plugin context, the documented hooks, `register_*` handlers, adapter methods, the `tools.*` services and `hermes kanban`. Use them even when our own version would be shorter or nicer. Before building any UI, queue, timeout, retry, state or message format, find the Hermes feature that already does it and use that.
- **Go further only when the approved surface makes the feature impossible.** Then:
  1. Put the workaround in `muster/hermes_private.py`, the only module that may touch a private Hermes name (a leading underscore, or internal state). Give each workaround a comment naming the Hermes file and line it relies on, and the upstream issue or PR that would make it unnecessary.
  2. Propose official support upstream: draft an issue or PR for Hermes describing the public API muster needs. Ask the human before filing anything; never file it unasked.
  3. Add a test that fails loudly when the private shape changes, rather than degrading silently.
- **Prefer the host's native feature everywhere.** That means Claude Code hooks and settings, herdr's CLI, `gh` and the standard library, before code of our own.
- **Never cut a stated requirement because the clean API is missing.** Build it on a segregated workaround and say so.

## Two backends

- muster has two backends, chosen by `config.standalone`. `hermes muster` uses Hermes. `muster` alone uses files.
- The files backend (`muster/files_backend.py`, `muster/inbox.py`) exists by decision `docs/decisions/2026-11-21-standalone-muster.md`. It is the first of two approved reimplementations of Hermes features.
- `files_backend.py` must pass `tests/test_kanban_contract.py` on both params. The hermes param runs only with `KANBAN_LIVE=1` (`publish.sh` sets it only when `files_backend.py`, `core.py` or that test changed since the last release); set it yourself after changing `files_backend.py`, `core.kanban` or the Hermes version.
- `muster/redact.py` is the second, by decision `docs/decisions/2026-12-04-own-secret-redaction.md`: muster's cards must be safe with no Hermes. Nobody keeps its secret shapes current on a schedule. `engine/THIRD_PARTY_NOTICES.md` says how to replace the rule file.
- No other Hermes feature may be reimplemented.

## Tests inside a sandbox

- The suite must pass with a Hermes checkout (CI, the human's machine) and without one. A Sandboxed run hides Hermes, so no check inside it can run with Hermes. CI is the check with Hermes.
- With Hermes, `core.display` masks a secret with Hermes's redactor (`***`). Without it, muster's own redactor gives `[redacted]`. A test never asserts one literal mask: it compares with what `core.display` or the redactor in use returns, or it accepts both.
- A test that needs the Hermes checkout skips when the checkout cannot be read, as `tests/test_hermes_private.py` does.
- A test that binds a Unix socket or a local port skips when the bind is refused with a permission error.

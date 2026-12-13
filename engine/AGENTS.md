# muster: agent rules

## Prefer the host's native feature

- **Prefer the host's native feature everywhere.** That means Claude Code hooks and settings, the multiplexer's own commands (herdr, Orca, `hc`), `gh` and the standard library, before code of our own.
- **Never cut a stated requirement because a clean API is missing.** Build it on a workaround kept in one place and say so.

## One store

- muster keeps its records in files under the data dir (`<home>/data`).
- `muster/carries.py` reads the card files an older muster left, once; nothing writes a card. `muster/inbox.py` lists and answers requests; it exists by decision `docs/decisions/2026-11-21-standalone-muster.md`.
- `muster/redact.py` is muster's own secret redaction, by decision `docs/decisions/2026-12-04-own-secret-redaction.md`: what muster shows must be safe. Nobody keeps its secret shapes current on a schedule. `engine/THIRD_PARTY_NOTICES.md` says how to replace the rule file.

## Tests inside a sandbox

- A test that binds a Unix socket or a local port skips when the bind is refused with a permission error.

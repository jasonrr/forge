# Pick models and Start work defaults per repo

## Problem

Add repo omits model choices. Models & review requires exact names. Start work lacks repo defaults for the harness and where Full access opens.

## Chosen approach

Use the same controls in both forms, saved through the existing personal or shared repo settings.

    Default harness       [ Codex    ▾ ]
    Full access opens in  [ In Forge ▾ ]
    Claude Code uses the four names directly.
    ▾ Codex
      haiku    [ gpt-5.4-mini    ▾ ]
      sonnet   [ gpt-5.4         ▾ ]
      opus     [ Harness default ▾ ]
      fable    [ Harness default ▾ ]
    ▸ Pi
    ▸ omp

List models on demand via short-lived commands on the Home machine. Verified here with [Codex model/list](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md), pi --no-extensions --list-models and omp models --no-extensions --json. Keep provider prefixes for pi and omp. Keep saved values, Custom entry and Harness default even if a list fails.

Each explicit browser choice for this repo wins over its corresponding default. Changing location alone keeps following the repo harness. Unavailable choices require a new pick. Preserve Sandboxed behavior. Follow the Dec 2 agent models, Dec 17 Home harness model pickers and Dec 25 Home settings decisions and the Home lesson on menu reachability.

## Cut and why

No second store, hardcoded catalog, background service or changes to running sessions. The installed commands supply lists and existing settings and browser storage hold the choices.

## Open questions

None.

## Deviations

- T1 commit 3f8db7a0 — deviation: accept nested provider IDs and tilde aliases returned by the installed harnesses — not fixed: none
- T2 commit 2f8017a3 — deviation: 931e198c and follow-ups 68308ca2 and 26adbb7b include access transitions and browser fixture isolation — not fixed: none

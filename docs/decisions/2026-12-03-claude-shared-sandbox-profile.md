# Claude's sandbox settings come from the shared profile

Issues: #244, #203. Approved by the human on 2026-12-03.

## Problem

A role's contract (`roles.resolve`) is turned into sandbox settings twice. `sandbox.profile` does it for muster's own commands, and `pi.profile` builds on it for pi and omp. `claude.role_settings` writes the same file and network rules again. The fix for #199 (allow the mach service `com.apple.SystemConfiguration.configd`) went into `sandbox.profile` only, so Claude roles never got it (#203).

## Chosen approach

`claude.role_settings` builds its `sandbox` block from `sandbox.profile(contract)` and adds Claude's own four switches: `enabled`, `failIfUnavailable`, `allowUnsandboxedCommands: false`, `autoAllowBashIfSandboxed`. The permission rules, the hooks and `launch_args` do not change. `sandbox.py` imports only `config` and `core`, so `claude.py` can import it.

Two keys are new in Claude's block:

- `network.allowMachLookup`: a Claude role's commands can read the Mac's proxy settings, as pi and omp roles can. Cut test: without it a `uv` command can wait for ever on that lookup (#199).
- `network.deniedDomains: []`: no effect.

Measured on 2026-12-03 with Claude Code 2.1.336, `claude -p` and the settings `role_settings` writes:

- Claude Code accepts every key of the shared profile. With the network closed, `pypi.org` was still refused.
- `scutil --proxy` in the Bash tool printed an empty dictionary before, and the real proxy settings with `allowMachLookup`. So the key works.
- `uv pip compile` did not hang, with or without the key, in Claude's sandbox or in srt 0.0.83. The hang of #199 is intermittent (`docs/learnings.md`). The change removes its known cause; the hang itself was not seen in a Claude role.

The pull request closes #244 and #203.

Followed: `docs/decisions/2026-11-28-role-contracts.md` (one contract, three layers) and the srt and uv section of `docs/learnings.md`.

## Cut and why

- Codex: it has its own permission system, so it keeps its own translation (`codex.py`).
- A new shared builder or base class: `sandbox.profile` already is one.
- A live test for the mach service: the hang does not reproduce on demand, and the unit test of the exact settings fails if the key goes missing.

## Open questions

None.

## Deviations

- T1 commit 21f5895 — deviation: none — parked: none

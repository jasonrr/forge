# An agent cannot answer a permission request

Issue #602, from the review of PR #600. Follows `docs/decisions/2026-12-14-acp-relay.md` (the relay strips the terminal variables, `MUSTER_PANE` among them, and sets `MUSTER_RELAY`) and the "A muster pane" row of `docs/decisions/2026-11-29-forge-muster-merge.md`.

## Problem

`muster decisions answer` refuses only when `MUSTER_PANE` is set (`engine/muster/inbox.py`, `answer`). Only a Sandboxed pane has `MUSTER_PANE` (`engine/muster/launcher.py`). A Full access session's held permission prompt becomes a `permission` request through `hooks/track.sh` → `muster hook permission`. So an agent in a relay (`MUSTER_RELAY` set) can run `muster decisions answer <id> --allow` and approve its own tool call. A Full access agent in a terminal can do the same today. `muster relay answer` already refuses an agent (`person_only` in `engine/muster/relay.py`), so the relay's own path is closed and this one is not.

A Full access agent must still answer other requests: Release now (`AGENTS.md`, Shipping) and a question when the human tells it to. It must still run `muster activated` (the escalation skill verifies and records an activation) and `muster archive` on the human's request.

## Chosen approach

- One rule: **a permission request is the person's.** `muster decisions answer` refuses a request of kind `permission` when the caller is an agent: `MUSTER_PANE` or `MUSTER_RELAY` is set. The words: `an agent cannot answer a permission request; the person answers it in Home or in the agent's terminal`. Exit 1. Both `--allow` and `--deny` are refused (one rule, nothing to explain).
- `MUSTER_PANE` keeps refusing every answer, as today.
- Every other kind (question, build, cleanup, a Release request) stays open to a Full access agent, in a relay or a terminal.
- `muster activated` and `muster archive` are not changed: both are acts a Full access agent does for the human.
- The check is one helper, `core.agent_calling()` (`MUSTER_PANE` or `MUSTER_RELAY` is set; in `core.py`, which both modules already import), and `relay.person_only` uses it too, so the two places that know "an agent is calling" are one.
- Test: in `engine/tests/`, with `MUSTER_RELAY` set, answering a `permission` request fails with those words and leaves it open; answering a Release request with `--choice 'Release now'` still works; with neither variable set, the permission answer still works.

## Cut and why

- Refusing `activated` and `archive` for a relay agent (the issue names them): both are legitimate Full access acts; no concrete harm a Full access agent cannot already do in a terminal.
- Telling a terminal Full access agent apart from the human (for example by `CLAUDECODE=1`, which Claude Code sets in its shell): the human can also run `muster` from Claude Code's `!` prompt, and Codex, pi and omp have no checked marker. See Open questions.
- Any token, signature or second process to prove the caller is a person: fails the cut test; the operator's own machine is the only threat it covers.

## Open questions

- Should a terminal Full access agent be refused too, by `CLAUDECODE=1` (Claude only)? Default: no, this design covers the relay only, as the issue asks.

## Deviations

- T1 commit 6e510557 — deviation: added after plan review; the suite clears MUSTER_RELAY too, since this build runs in a relay — not fixed: none
- T2 commit b5303c96 — deviation: none — not fixed: none
- review commit 293fc2c9 — deviation: docs/surfaces.md, engine/README.md and docs/muster/reference.md name the relay refusal (not in the plan) — not fixed: https://github.com/jasonrr/forge/issues/619

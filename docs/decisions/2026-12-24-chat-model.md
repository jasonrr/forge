# Show the session model in Chat

## Problem

A terminal chat names the agent and where it runs but leaves out the model. A relay model update can replace the agent name.

## Chosen approach

Approved inline above the message field in Track and peek.

    claude · Sonnet 5.6 · terminal
    codex · gpt-5.4 · 32% of context
    claude · terminal

Use the latest model reported by the parent session. Keep the agent, terminal marker and context percentage when available. Omit unknown fields, including a model outside the terminal reader’s initial 2 MiB until the session reports it again. Format recognizable Claude IDs for reading and preserve other model names. Use the existing terminal session reader and session info updates. Follow Terminal chat (17 Dec), Web Home chat (23 Dec), the client cache decision (24 Dec) and Home lessons on escaping event data and checking narrow layouts.

## Cut and why

A second row costs transcript space. No new picker, polling or saved model setting is needed to display session data.

## Open questions

None.

## Deviations

- T1 commit 32ee1e03 — deviation: none — not fixed: none

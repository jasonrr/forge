# Keep a Codex question open until delivery (#976)

## Problem

The relay closed the card when it queued a message. Removing that message left the person unable to answer the card. We reproduced the refusal with the fake Codex agent.

## Chosen approach

Option 2, approved 26 December 2026. Close an untouched nonblocking question when the relay starts the turn for a message accepted while the question was open. This is the relay's delivery boundary. ACP gives us no proof that the agent understood the message. Removing the message leaves the card usable. Keep partial answers and questions opened after Send. Allow Force send during work beside a nonblocking question. Blocking requests and approvals still prevent interruption.

## Scope

Plain chat still counts as an answer, so a message sent just after an unseen question appears can close it. Requiring an explicit Reply would change that behavior. The separate track row still acknowledges a send as in #973. This decision covers the relay card and Force send.

## Deviations

- T1 commit d7f619e5 — deviation: none — not fixed: none

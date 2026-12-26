# Force send a queued message (#962)

> Superseded in part (2026-12-26): Force send is available while the agent works beside a nonblocking question. Blocking requests still prevent it. [Decision #976](2026-12-26-relay-question-delivery.md)

## Problem

An urgent correction in Home can wait behind an entire turn and other messages. Stop alone sends the oldest message next.

## Chosen approach

Approved 24 December 2026, in Track and peek.

```
2  Check the failing test first.   [Force send] [×]
3  Update the README too.         [Force send] [×]
   Working…
╭─────────────────────────────────────────────────╮
│ +  Reply to Codex…                          [■] │
╰─────────────────────────────────────────────────╯
```

Only offer Force send on a relay message with a queue token. Disable it outside active work and during questions and approvals. Recheck under the relay lock, including track and token. A stale tap must never stop another turn after the message left the queue. Ask the relay to cancel the running turn once and send the selected message next, keeping its pictures and the relative order of all others. Keep the original bubble. Prefix only the agent prompt with “Address this first, then continue the interrupted work unless this message changes the plan.” This requests continuation without guaranteeing it. Keep Stop and Remove.

Follow the ACP relay (14 Dec), Home chat (23 Dec) and agent inbox (20 Dec) decisions. The relay learnings on failed writes and harness lessons on interrupting dialogs apply here.

## Cut and why

Separate stop and resend calls race with normal delivery. Use the existing queue and turn completion. Terminal inboxes provide no removable queue token. No new queue, typed input or automatic retry.

## Open questions

None.

## Deviations

- T1 commit f79a78a2, af2fe710 — deviation: review added a check that a second Stop answers a new request before Codex recovery — not fixed: none
- T2 commit 3d192449 — deviation: the browser check introduces and removes a queued message during the phone walk so the other screens keep their existing content — not fixed: none

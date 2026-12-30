# Track Stop and worker messages

> Superseded in part (2026-12-30): Both Assistant chats show the proposed worker message and require Send. See [Assistant actions](2026-12-30-assistant-actions.md).

## Problem

On Overview, Stop sits in the working status card while the messaging action sits at the bottom. Sandboxed run chat rejects ordinary requests to contact the worker unless the person uses a particular phrase.

## Chosen approach

Put the existing Stop and Retry stop actions in the Track foot alongside Message the assistant when the foot is shown. In Chat, the composer retains its own controls.

The assistant interprets natural language in Sandboxed run chat. For a request to contact the worker, the existing chat permission card shows the exact message and asks the person to Send or Cancel. The host selects the current run and sends at most once after a tap. Status questions can use recorded activity. General chat retains its existing messaging behavior. Follow the Forge Assistant decision for delivery outcomes and the relay's one-time permission pattern.

```text
Overview foot  [Message the assistant] [Stop]

Send to this run’s worker?
Are you blocked? What’s left to verify on mobile?
[Cancel] [Send]
```

## Cut and why

Use the existing worker inbox and chat permission card. There is no new delivery transport or wording the person has to remember.

## Open questions

None.

## Deviations

- T1 commit 9b1f6c67 — deviation: keep Stop reachable in short windows and retain the existing Chat card fallback where the foot is hidden — not fixed: none
- T2 commit d5737394 — deviation: none — not fixed: none
- review commit 257ed93a — deviation: preserve application-owned permission cards through ACP updates and check the approval caller’s process group at the engine server — not fixed: none

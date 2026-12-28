# Track Stop and worker messages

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

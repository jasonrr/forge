# Forge Assistant proposes a start and waits for a tap

> Superseded in part (2026-12-30): Both Assistant chats require approval of the stored proposal, including for typed commands. See [Assistant actions](2026-12-30-assistant-actions.md).

## Problem

A person can start work from Assistant chat only with the exact `Start Full access in owner/repo: <brief>` command. When they ask in their own words, the assistant cannot help.

## Chosen approach

When a person asks for work in plain words in the general chat, the assistant calls a new tool, `forge_propose_start`, with a repo, a run type and a brief. The tool starts nothing. It checks the values, and Home draws them as a card in the chat:

    You       Can you get someone to fix the broken Safari login in forge?
    Forge     Here is what I would start.
      ┌──────────────────────────────────────────────────────┐
      │ Start this work?                                     │
      │ Repo   jasonrr/forge                                 │
      │ Type   Full access                                   │
      │ Brief  Fix the login page in Safari                  │
      │        The button does nothing after a wrong code.   │
      │                               [ Not now ]  [ Start ] │
      └──────────────────────────────────────────────────────┘

After Start, the buttons give way to "Started" and the chat shows the usual outcome with **View in Home**. The card ships as drawn, in Home's existing question-card style, on desktop and phone.

- **Only a tap confirms.** Start sends the existing exact command, built from the text on the card, through the existing chat route. It gets the same Start action, defaults and duplicate checks as today. The assistant has no way to press it.
- **The typed exact command does not change.** It starts at once, with no card.
- **Brief.** The first line is the title. `#123` (an open issue) and `draft <slug>` work as in the command. The card shows the whole brief, never a shortened one. To change something, the person says so and gets a new card.
- **Repo.** It must be a connected repo. When it is unclear, the assistant asks. A refusal from the tool lists the connected repos.
- **Run type.** What the person said, else the `build-with:` line of the repo's dev-loop file on main, else Full access.
- **One open card.** A new proposal replaces the old one. A replaced, declined or used card has no buttons.
- **A card starts work once,** also from a second tab or after the 60 seconds that the duplicate check holds. A start that was refused leaves the card open, so the person can fix the cause and tap again. An uncertain start closes the card and is never retried.
- **Lifetime.** The open card lives in the relay's memory. The assistant process does not exit for idleness while a card is open. If the process ends for another reason, such as `forge restart`, the card ends too and the person asks again.
- **Access.** The tool uses the existing `runs` access setting. It works in general chat only, not in a run's chat.

Issue, web and repo text that the assistant reads could push it to propose something bad. The control is the card: the person sees everything that will be sent before it is sent.

This extends [Start Forge work from Assistant chat](2026-12-25-allow-the-assistant-to-start-forge-runs.md), whose cut of a model tool stands for launching: this tool only proposes. It follows the [Assistant decision](2026-12-25-forge-assistant.md), the [Start rules](../../home/docs/start.md), and the [Home lessons](../learnings/home.md) on second taps, uncertain replies and sending exactly what was shown.

## Cut and why

- Typing "yes" to confirm: a "yes" can answer another question in the chat and start work by mistake. The assistant points to the Start button.
- Editing fields on the card, and mode, model or picture choices: a new message or the Start work form covers them.
- Saving proposals to disk: asking again is cheap.

## Open questions

None.

## Deviations

- T1 commit e8c6b247 — deviation: a start proposed by a turn that has ended is refused, also when the next turn runs — not fixed: none
- T2 commit 52ff1c9c — deviation: Start uses the primary button style; the run type says so when the repository's own line could not be read; an unanswered take opens the offer again — not fixed: none
- review commit ffdb211a — deviation: a start that is being launched keeps its own outcome when a newer one is proposed (refused then reads as replaced); Send and Stop work while a tapped start opens its agent; a long brief is refused before redaction; an unanswered outcome is said twice — not fixed: none
- review commit 53566d45 — deviation: each tapped start keeps its own outcome, also when a second one is tapped while the first opens — not fixed: none

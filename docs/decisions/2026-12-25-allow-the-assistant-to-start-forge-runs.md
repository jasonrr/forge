# Start Forge work from Assistant chat

> Superseded in part (2026-12-30): Both Assistant chats require approval of the stored proposal, including for typed commands. See [Assistant actions](2026-12-30-assistant-actions.md).

## Problem

A person discussing work with Forge Assistant has to switch to Start work and enter the repo and task again.

## Chosen approach

In Home's general Assistant chat, a person can send `Start Full access in owner/repo: <brief>` or `Start Sandboxed in owner/repo: <brief>`. An exact `#123` selects an open issue. `draft <slug>` selects an existing design or plan in Home. The first line of a brief is its title. Home recognizes this request at the human chat entry point and uses the same Start action, defaults, and duplicate checks as the Start work form. The connected repo is selected by its GitHub name. Sending the request authorizes the start.

Full access opens the usual track. Sandboxed starts a run directly from an existing draft or opens the usual intake agent for a new brief or issue. Existing design approval still applies. The chat shows which of these happened, or says why the start was refused or could not be confirmed, with a link to the track or repo in Home when available. An uncertain result is never retried automatically.

Example in the existing chat layout:

    You       Start Sandboxed in jasonrr/forge: #985
    Forge     Opened an intake agent for #985. View in Home.

This follows the [Assistant decision](2026-12-25-forge-assistant.md), [Start rules](../../home/docs/start.md), and [Home lessons on ambiguous replies](../learnings/home.md).

## Cut and why

A model tool would require a new route back into Home's launcher. The existing chat entry point and Start action are sufficient. The Start work form remains available for custom launch settings.

## Open questions

None.

## Deviations

- T1 commit d63ddaf7 — deviation: none — not fixed: none
- review commit bcb9c9ee — deviation: Home shows the launch outcome in a notification when the chat has closed — not fixed: none

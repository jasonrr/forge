# Codex runs on the relay again

> Superseded in part (2026-12-26): The relay closes an untouched nonblocking question when it starts the queued message’s turn, provided the question was open at Send. The row still acknowledges Send immediately. [Decision #976](2026-12-26-relay-question-delivery.md)

> Superseded in part (2026-12-25): a question of `request_user_input_async` no longer stays open until it is answered on its card. A message from the person answers it: the relay closes it when it takes the message, also while the message waits in the queue, and `muster reply` and `muster relay send` end the row's question then. A form the person began to answer on its card stays open (#973).

Date: 2026-12-23. Followed: `docs/decisions/2026-12-14-acp-relay.md` (Codex left out of the relay's kinds), `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (the hook trust decision for a Codex in a terminal).

## Problem

Web Home did not offer Codex on the relay, because no hook event of it reached muster. The cause was not found on 2026-12-14. There were two, one behind the other:

1. **Hook trust.** Codex trusts one exact copy of a plugin. It also updates plugins by itself when it starts. So after each forge release a relay Codex ended forge's hooks with `plugin contents changed; hook approval required`, and the ACP client heard nothing. Saved trust was gone 7 seconds after it was saved, when a new release came in.
2. **No process id.** The relay takes a hook event only with the pid of its agent. Codex's payload names none, and `hooks/track.sh` added one only for Claude.

And a question of Codex got an empty answer (#909), because the relay did not announce that it can show a form.

## Chosen approach

- The relay starts codex-acp with `bypass_hook_trust` in `CODEX_CONFIG`. The human decided this on 2026-12-23, after a live test with the check on and off. Cost, told to the human first: hooks checked into a repository (`.codex/`) run too without Codex asking. That is already so for a Codex that forge starts in a terminal.
- `hooks/track.sh` gives a relay Codex's event the pid of the app-server that ran the hook. The relay still checks the pid, its start time and the session.
- The relay announces the form for Codex, and shows each question with its choices. A form of an MCP server is still declined.
- A question of `request_user_input_async` stays open after its turn. Its answer starts a turn that no prompt asked for, so the relay reads the thread's status and shows that turn as working.

## Cut and why

- **Saving the trust in `forge update` or `scripts/publish.sh`.** Codex updates the plugin by itself, so the trust can be gone while an agent works.
- **Saving the trust at each start of a relay Codex.** The same update can come some seconds after the start.
- **A text answer to a question with no choices.** Home has no such field for a relay question. The question is shown as a notice, and the person sends a message. The relay does not decline a late one, because codex-acp words a decline as "The user declined to answer this question."

## Deviations

- review commit d331b875 and the one after it — deviation: a form that Home cannot show is closed with an error and not declined; the relay is working, not blocked, while Codex works beside a late question; a new app-server of the same session may report once the old one is gone; a second Stop ends a turn whose end Codex never tells — not fixed: none

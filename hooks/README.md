# Hooks and pi extensions

`hooks/` and `pi/extensions/` hold the code that a harness runs at session events. Claude Code and Codex run it through `hooks.json` (and, for Claude Code only, `claude-hooks.json`); pi and omp load the three files in `pi/extensions/`. The code adds the routing block to a session, reports the session's events to muster and reads messages that muster sends to a running session.

```mermaid
flowchart LR
  cc[Claude Code, Codex<br/>event] --> track[track.sh]
  pi[pi, omp<br/>event] --> trackts[track.ts]
  trackts --> track
  track --> muster[muster track<br/>muster hook]
  sender[muster] --> inbox[Inbox file]
  inbox --> reader[inbox.js: Claude Code<br/>track.ts: pi, omp]
  reader --> session[Agent session]
```

The inbox is for Claude Code, pi and omp. Codex receives a message through its own app-server. Neither path types into a terminal. The details are in "Agent inbox" in [`hooks/AGENTS.md`](AGENTS.md).

## Files

| File | Runs when | What it does |
|---|---|---|
| `hooks/hooks.json` | Read by Claude Code and Codex. | Runs `session-start.sh` on SessionStart, and `track.sh` on UserPromptSubmit, PostToolUse, PermissionRequest, Stop and SessionEnd. |
| `hooks/claude-hooks.json` | Read by Claude Code only (`.claude-plugin/plugin.json` names it). | Loads `forge.js` as the plugin's hooks module and runs `track.sh` on PostToolUseFailure. It is separate because Codex refuses a hooks file with keys other than `description` and `hooks`. |
| `hooks/session-start.sh` | SessionStart of Claude Code and Codex. | Prints the routing block as session context when the dev-loop file says `routing: on`, with one line naming the mode when it is `auto` or `yolo`. |
| `hooks/dev-loop.sh` | Called by `session-start.sh`, `tracking.sh`, `pi/extensions/routing.ts`, the skills and web Home. | Prints the dev-loop file as the main branch has it, or nothing. |
| `hooks/pr-tasks.sh` | Called by the build skill. | Lists the unticked task boxes of the branch's open pull request, or ticks one. |
| `hooks/routing.md` | Never run. | The routing block: which skill an agent runs for which kind of request. `session-start.sh` and `routing.ts` read it. |
| `hooks/track.sh` | Each event in `hooks.json`, and PostToolUseFailure. `track.ts` calls it for pi and omp. | Reports the event to `muster track` and `muster hook`. See below. With `FORGE_NEVER_ASK=1` it denies a Claude `PermissionRequest` at once and reports nothing. It also blocks a Claude's plain-text question once. |
| `hooks/forge.js` | Claude Code loads it from `claude-hooks.json`. | The one hooks module of the plugin. Registers `session.start` and `prompt.compose` once and calls `inbox.js`. |
| `hooks/inbox.js` | Called by `forge.js`. | Reads command files from the session's inbox folder and writes answers to its outbox folder. It opens when `<CLAUDE_PLUGIN_DATA>/inbox/<pid>/in` exists, which `track.sh` or the tool `forge_return_address` makes. A copy of `engine/muster/claude_inbox/hooks/inbox.js`. |
| `pi/extensions/routing.ts` | pi and omp, before each agent turn. | Adds the routing block to the system prompt when the dev-loop file says `routing: on`, with the same mode line. |
| `pi/extensions/track.ts` | pi and omp, at their events. | Reports them through `track.sh`, holds permission requests for web Home's answer, and reads the inbox. Registers the tool `forge_return_address`, and in pi `forge_ask`. In pi it refuses an `ask_user` call with one question and choices, and names `forge_ask` in its reason. |

`package.json` lists the two extensions, and pi and omp load them from that list.

## When events are reported

`track.sh` reports only from a linked worktree of a repository whose tracking is enabled (`tracking: on`; when absent, exact `routing: on`). It reports nothing when `muster` or `jq` is missing (the denial below needs only `jq`). It always exits 0, runs in the background and prints nothing, with three exceptions. With `FORGE_NEVER_ASK=1`, a Claude permission request in the permission mode auto, bypassPermissions or dontAsk (not `AskUserQuestion` or `ExitPlanMode`) is denied at once, in every folder. And a `PermissionRequest` of any agent but Codex is held in the foreground (`muster hook permission`) until Home's answer, and prints that decision. On a Full access run, the `Stop` of a Claude whose message ends with a plain-text question is blocked once, and not reported, so that the agent asks it in its dialog and Home shows the options. Codex's approval prompt is not held; Home answers it through the agent's app-server. The address of the pane comes from `MUSTER_RELAY` first, then from the Herdr desktop app, herdr, Orca or tmux.

## Tests

```bash
bash hooks/session-start.test.sh
bash hooks/track.test.sh
bash hooks/multiplexers.test.sh
bash hooks/glossary.test.sh
bash hooks/back-out.test.sh
bash hooks/pr-tasks.test.sh
bash hooks/standards.test.sh
node --test hooks/inbox.test.mjs
node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs
node --experimental-strip-types --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))'
```

The last command loads `routing.ts` to check that its path to `routing.md` is right.

## Links

- [`hooks/AGENTS.md`](AGENTS.md): the rules for `track.sh`, `routing.md` and the agent inbox.
- [`skills/README.md`](../skills/README.md)
- [`multiplexers/README.md`](../multiplexers/README.md)
- [`engine/README.md`](../engine/README.md)

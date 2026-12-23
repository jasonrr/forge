# Never ask for a permission at mode auto or yolo

> Superseded in part (2026-12-23): a relay session of Claude has `AskUserQuestion` now, because the relay announces `elicitation.form` (#898).

Issue #880. The owner approved this on 2026-12-23, in a dialog, after the live test below.

## Problem

A Full access run goes to Needs you for about 2 minutes and goes back by itself. Claude Code in auto mode opens a real permission dialog when it cannot read a command safely, and closes it with a denial after 120 s. The payload of the `PermissionRequest` hook does not tell this dialog from one that waits without end. The owner's decision: "Never ask at auto or yolo."

## What was tested (Claude Code 2.1.357, claude-agent-acp 0.117.1, auto mode, 2026-12-23)

- `permissions.denyInsteadOfPrompting: true` denies the permission, for the agent and for a helper. But Claude Code still calls the `PermissionRequest` hook and waits for it: a hook that slept 20 s delayed the denial by 20 s. And the tool `AskUserQuestion` is gone from the session, so the agent cannot ask the person anything in a dialog.
- A `PermissionRequest` hook that prints a deny decision denies at once, for the agent and for a helper. The agent reads the hook's message. `AskUserQuestion` stays, and its dialog opens.
- Through the relay, `session/request_permission` reaches the relay beside the hook. Its `toolCall.name` is the tool's name (`Bash`), and its options are `allow_once` and `reject_once`.
- An environment variable of the agent reaches its hooks.

## Chosen approach

Forge's hook says no. The setting is not used.

- A Claude that forge or the relay starts at mode `auto` or `yolo` gets `FORGE_NEVER_ASK=1` in its environment. Each side decides it in one place from the mode: the forge side in `home/model.js`, `multiplexers/tmux.py` and the rule in `multiplexers/README.md`; the engine in `engine/muster/relay.py`. Neither side imports the other.
- With that variable, `hooks/track.sh` answers a Claude `PermissionRequest` at once with a denial and reports nothing. So the row stays Working. This holds for a helper too, and in every folder.
- Both say no only while Claude's own permission mode is `auto`, `bypassPermissions` or `dontAsk`. In another mode (`default`, `acceptEdits`, `plan`) Claude asks for ordinary work, and a denial of each request would stop the agent. There the requests stay as they were.
- `AskUserQuestion` and `ExitPlanMode` are questions to the person, not permissions. They stay as they are at every mode. A relay session has no `AskUserQuestion` (claude-agent-acp 0.117.1 takes it away, with or without this change), so there the denial tells the agent to say in its last message what was denied.
- The relay takes `--mode`, keeps it over a Restart, sets the variable, and rejects such a request itself. It never allows one. When the relay's answer comes before the hook's, the agent reads the adapter's text "User refused permission to run tool" in place of forge's message; the turn goes on in both cases (seen live 2026-12-23, `engine/tests/contract/hooks/permission-auto.json`). A permission stays the person's to give; here nobody gives it.
- Mode `ask` stays as it was. So does an agent that a person started by hand: it has no variable.

**Accepted:** a command that matches one of the person's own `permissions.ask` rules is also denied at once at these modes. And on Orca, a Claude at these modes does not get Orca's own setting for new agents, because `orca agent launch` takes no environment. So that start line gives Claude its mode itself, `--permission-mode auto`, which wins over the person's `defaultMode` (the owner's decision of 2026-12-23, https://github.com/jasonrr/forge/issues/885). Where Claude cannot use auto mode (`disableAutoMode` in its settings), it still asks. `muster analysis-start` has no forge mode, so it counts as `ask` and gets no flag; the engine's run starts already pass a permission mode.

**Not changed:** Codex starts with `--dangerously-bypass-approvals-and-sandbox`, omp approves by itself, and forge passes pi no approval flag. The engine's Sandboxed Claude roles keep `denyInsteadOfPrompting`: a role must not ask anything.

## Alternatives

- **Claude's own setting.** Rejected by the owner: it takes the question tool away, and the hook must change in any case.
- **The hook reads the mode from the dev-loop file.** Rejected: a mode given at launch wins over the file, and an agent that a person started by hand would be denied too.

## Deviations

- T1 commit 27f03a30 — deviation: none; one more test case (`MUSTER_PANE` set) after the review — not fixed: none
- T2 commit 4cc747f2 — deviation: `muster relay list` leaves `mode` out, because the contract fixture of web Home fixes its keys; the denial message now also serves an agent with no `AskUserQuestion` (the review read in claude-agent-acp 0.117.1 that a relay session has none) — not fixed: none
- T3 commits 99770475, 31162c3a — deviation: tests added in `home/start.test.js`, `home/doc.test.js` and `home/save-doc.test.js`, so a call that drops `mode` or `script` fails — not fixed: none
- T4 commit ec62cf4e — deviation: `orca.md` starts no reviewers, so it has no reviewer pointer. Accepted, as the plan says "add nothing" at `ask`: a herdr, Herdr app or Orca server that was itself started from the shell of a never-ask Claude could pass the variable on to an agent at `ask`; only `tmux.py` clears it — not fixed: none
- T5 commit ebeb2586 — deviation: the Orca start was proved in the workspace `muster-live`, because Orca does not know this worktree; a second relay run without the hook showed the adapter's own text; a relay session has no `AskUserQuestion`, so the documents say that — not fixed: none
- review commit f7b8e397 — deviation: the relay keeps a permission mode that it read before the session answer; `AGENTS.md` says how Orca starts a never-ask Claude — not fixed: https://github.com/jasonrr/forge/issues/885 (Orca's own permission setting), https://github.com/jasonrr/forge/issues/884 (a test that can fail by chance, not of this branch)

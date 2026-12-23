# ACP relay

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## acp-relay (PR #600, 2026-12-14)
- a live gate's recipe assumed forge was installed and current in every agent on the build machine → omp had no plugin and pi's copy had no `track.ts`, so two kinds could not run until the worktree's extension was loaded for the probe; a plan with a live gate names how to check each agent's install first
- a scratch repository for a hook test had no `origin` → `muster track` makes no run without a GitHub-shaped remote and the hook looks dead; the recipe for a scratch repository adds `git remote add origin https://github.com/<owner>/<name>.git`
- a gate cell had three values (`pass`, `fail`, `n/a`) and `n/a` meant one thing → omp's "the agent asks, but nothing is held for Home" fitted none and stopped the build for a decision; a gate's values cover "the order does not exist for this kind"
- the plan said "`start` in a folder that has a live relay is refused" and named no lock → two starts at once both passed the check; a plan's "only one" rule names the lock that holds across the check and the act
- a client helper asked again after any failed request → a send or an answer the server had acted on could be done twice; a retry is written only for the failure that proves nothing was sent
- the plan gave a request two answers (Allow, Deny) and kept one option id for each kind → a question from pi or omp, whose answers are all `allow_once`, sent its last answer on a tap that showed none of them; a plan for an agent's request reads what each adapter sends for a question, not only for a permission, and draws what the person picks.
- secret removal was written for each event of a stream → a token split over two chunks passed; the review's fix (redact the text so far for each chunk) cost seconds on a long reply and still showed parts → removal on a live stream needs text held back, which is a design with a cost, not a review fix (issue #607). The owner accepted the risk (2026-12-14): only the person past web Home's lock sees the chat, and the agent's own session file holds the same text. Do not add a buffer to `muster relay watch` without a new decision.
- a socket folder was put under `tempfile.gettempdir()` → a shell with another TMPDIR looked in another folder, could not reach the server and could not start one; a place that every client must find is never taken from the environment.
- `end` waited for the pid to go and the relay was the server's own child → the ended child stayed a zombie, the wait ran out and the registry file stayed (10 of 10); a wait on a child's end polls the child, or waits on a file the child removes last.

## relay-live-codex-home (PR #615, 2026-12-14)

- muster: conftest's autouse sandbox points `CODEX_HOME` at a folder that does not exist → a live test that runs the real Codex must read the real home at import and set it back (`test_kinds_live.py`, `test_relay_live.py`), or codex-acp exits 1 before the agent starts.
## muster: relay-folder-is-the-worktree (PR #612, 2026-12-14)

- `git rev-parse --is-inside-work-tree` exits 0 inside `.git` and prints `false` → a check on its exit code alone lets a folder through that has no toplevel; read its output.
- A session that itself runs on a relay has `MUSTER_RELAY` set → `muster relay answer` refuses it, and `test_the_answer_command_sends_a_choice_or_a_boolean` fails there; run the engine suite with `env -u MUSTER_RELAY -u MUSTER_PANE`.
## relay-writer-thread (PR #610, 2026-12-14)

- A test that waits for a state that lasts only milliseconds (`wait_state(id, "working")` on a turn that ends at once) fails on a busy machine → wait on the event that ends it (`events(run, turn_done)`), not on a state seen by polling.

## home-harness-model-pickers (PR #730, 2026-12-17)

- A new request field that a long-running engine process (muster serve) must read is dropped silently by the copy still running from before the update → a feature that adds a field to a serve request needs a restart on update or a refusal when the field is lost.
## home-model-pick-follow-ups (2026-12-17)

- A client that restarts a shared server after an old answer → a second client with the same old answer stops the new server. Take one lock and ask again before stopping anything.
## relay-chat-follows-moved-session (PR #751, 2026-12-17)

- A relay's registry `cwd` is its start folder, and Home found a track's chat by it; a session that makes a new worktree for new work (#718) left its chat on the finished track's row → find an agent's track from the run its session reports to (`relay.tracks`), never from the folder it started in.
- The first fix took the newest report that carried the relay's id, and a child agent (`claude -p`, `codex exec`) inherits `MUSTER_RELAY` → an id an agent's environment hands down names a family of processes; match the session id the relay itself holds.
- `tracks()` skipped an ended session and named a worktree that was removed → a lookup that places a chat must say where an ended agent last was, and must check that the place is still there.
## omp-relay-auto-approve (2026-12-17)

- muster: omp in a terminal never asks (its approval mode is yolo), but `omp --mode acp` asks before each shell command (measured, omp 19.7.1: a `session/request_permission` for `echo`) → a relay omp stopped at every command. The relay now starts it with `--auto-approve` (measured: no request), as a role's omp starts. A new agent kind behind the relay needs its own approval probe: the terminal's behaviour proves nothing about ACP mode.
- muster: omp's `--auto-approve` forces its approval mode to yolo, so it also overrides a stricter `tools.approvalMode` in the person's own omp config; a `prompt` or `deny` rule for one tool still applies (review of PR #750, omp 19.7.1) → `docs/muster/setup.md` says so. omp in ACP mode turns a default yolo into always-ask, so the relay cannot tell a default from a choice.

## relay-chat-wrong-agent (PR #762, 2026-12-17)

## relay-turns (PR #767, 2026-12-17)

- A native UI bridge can create an ACP permission distinct from a tool's held hook request; aborting that UI locally need not cancel ACP → relay forge_ask uses the native ACP answer path alone, and Home projects its blocked state for active Full access rows.
- A global npm pi install can differ from the managed pi on PATH → compare native RPC and ACP startup through the actual executable before duplicating default-model selection.
- Delivery history retains delivered and failed terminal outcomes → a current-question indicator must distinguish unresolved delivery precedence from completed history.

## engine-small (PR #768, 2026-12-17)

- Bounding an asynchronous write queue without propagating enqueue refusal → callers report successful sends or permissions that were dropped; test saturation through public actions as well as shutdown.
- A queue sentinel cannot interrupt a socket send already blocked in the kernel → bound the actual write at each forwarding hop, and keep idle select loops independent of that write deadline.

## relay-chat-slow-replay (2026-12-18)

- muster: slow CPU work moved into the relay's process, first under its lock and then in a watcher's thread (redaction: 38 s for 1 MB of base64) → both stall a send, a hook and an answer, because Python runs one thread at a time; a hook gives up after 2 s. Keep such work in the reader's own process, and time the worst input before it goes anywhere requests wait.

## forge-restart (PR #787, 2026-12-18)

- muster: a Claude session that never had a message has no file, so `session/load` answers "Resource not found" → anything that ends and reloads a relay must start a new session for one with no message yet (the registry's `blank`); `turns` cannot say it, because it starts at 0 again after each restart. The fake agent loads any session, so only a probe with the real adapter found it
- muster: a relay agent that reads `idle` can still have background work → a plan that ends idle agents must say what it does with that work (#788)

## web-home-client-app-5 (PR #796, 2026-12-18)

- A new key in a request to a relay is ignored by a relay that started before it, which answers ok; relays stay up for days → a plan that adds a key to the socket request also adds a key to the registry file, and `relay.call` refuses when it is missing, as `track_version` does.

## web-home-client-app-7 (PR #802, 2026-12-18)

- Code called by the relay's reader loop that writes a file can raise on a full disk, and that ends the chat → each new file write there returns "dropped" on `OSError`, with a test.

## never-ask-at-auto-or-yolo (PR #883, 2026-12-23)

- the relay's start thread writes a fact from the session answer while its reader thread already takes updates → an older value can replace a newer one; write the answer's value only when no update came first.

## restart-lock-and-off-reason (PR #891, 2026-12-23)

- muster: a relay removes its socket before it frees its lock → a restart that waits only for the socket can start the new relay too early, and it ends at once; wait for the lock, the last thing a process lets go.

## relay-question-tool (issue #898, 2026-12-23)

- muster: claude-agent-acp drops `AskUserQuestion` when the client's `initialize` does not announce `elicitation.form`, and says nothing → the agent asks in plain text, and Home shows only "the agent stopped and waits for your message". With it announced, the question comes as `elicitation/create` beside the `PermissionRequest` hook; an answer to either ends the other (`$/cancel_request`). So when an adapter seems to lack a tool, read what it asks of the client's capabilities first.
- muster: with `elicitation.form` announced, an MCP server's own form comes by the same method and can use the same field names → it would pass as the agent's question; only the agent's form has a `toolCallId`, so ask for that.

## relay-codex-hooks (2026-12-23)

- Codex updates its plugins by itself when it starts, and its hook trust is for one exact copy → a trust saved by a script was gone 7 seconds later, and the hooks ended with an error that an ACP client never sees. Set `APP_SERVER_LOGS` to a folder for codex-acp and read `hook/completed` there.
- A probe for "do the hooks fire" ran in a scratch repository with no GitHub remote, where `muster track` makes no run and says nothing → it could not pass. Run the step by hand in the scratch first, and only then blame the agent.
- codex-acp words a decline or a cancel of a late question as "The user declined to answer this question." → a client that cannot show a question must answer with an error, which tells the agent nothing.

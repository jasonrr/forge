# muster: agent rules

## Prefer the host's native feature

- **Prefer the host's native feature everywhere.** That means Claude Code hooks and settings, the multiplexer's own commands (herdr, Orca, `hc`), `gh` and the standard library, before code of our own.
- **Never cut a stated requirement because a clean API is missing.** Build it on a workaround kept in one place and say so.

## One store

- muster keeps its records in files under the data dir (`<home>/data`).
- `muster/carries.py` reads the card files an older muster left, once; nothing writes a card. `muster/inbox.py` lists and answers requests; it exists by decision `docs/decisions/2026-11-21-standalone-muster.md`.
- `muster/redact.py` is muster's own secret redaction, by decision `docs/decisions/2026-12-04-own-secret-redaction.md`: what muster shows must be safe. Nobody keeps its secret shapes current on a schedule. `engine/THIRD_PARTY_NOTICES.md` says how to replace the rule file.

## The relay

- The socket protocol is private to `muster/relay.py` and `muster/serve.py`. Every other caller uses `relay.call` or a `muster relay` command.
- Sockets live in `relay.sockets()`, a short folder of its own under `/tmp` (never `TMPDIR`: every shell must find the same folder; its owner, mode and type are checked), because a Unix socket path is at most 104 bytes on macOS and a data dir can be longer. Registry files stay in the data dir.
- `muster relay watch` prints a tool call with only what Home draws (`slim`: its id, title, kind and status) and redacts the rest in its own process. Never redact in the relay's process: 1 MB of base64 takes 38 s, Python runs one thread at a time, and a send, a hook and an answer then wait. Home needing more of a tool call is a new key in `TOOL_KEYS`, with a timed replay of a long real chat.
- The session lives in the relay's memory, and on disk only in the agent's own session file. Design: `docs/decisions/2026-12-14-acp-relay.md`.

## Tests inside a sandbox

- A test that binds a Unix socket or a local port skips when the bind is refused with a permission error.

## Status completeness

`muster status --json` keeps API 3 and exits 0 for partial reads. `complete` is false and `omitted` lists redacted diagnostics when a run could not be read or projected; readable rows remain. An empty successful scan is complete. Ownership readers must not infer absence from an explicitly incomplete scan.

## Orca terminal delivery

Orca launches replace a verified empty shell with the agent (or known sandbox wrapper), using `exec env` for an inherited environment and `exec env -i` for a clean one. The saved native PTY and incarnation bind recovery and role prompts to their original terminal. All engine text delivery to Codex uses `multiplexers/orca.py`'s guarded send (Claude, pi and omp take their text by their inbox, see Agent inbox), which requires a connected, writable agent-owned terminal and writes to its exact handle. A native refusal, a dialog, an accepted queue and uncertain prompt delivery are distinct outcomes. Never replay an uncertain send. A Full access agent nested under an interactive shell cannot take engine messages until agent ownership is proven. The coordinator uses `muster message` for a recorded Orca run and `muster analysis-start` for the raw handle returned by `muster open`.

New Orca Codex launches freeze the full startup envelope beside the original session settings (startup.md or startup-N.md, mode 0400). Sandboxed sessions reopen only their own file. Recovery validates its path and digest and settles uncertain delivery only from exact post-send receipt and original terminal/session identity. Never replay it automatically. Existing inline launches keep their saved text.

## Herdr app start

The herdr-core adapter types no start line. `start_agent` makes the agent's terminal with one `hc run … --json -- <argv>` (`start_line` in `muster/multiplexers/herdr_core.py`): the agent runs under the app's own wrapper `/bin/zsh -lic '"$@"; exec "$0" -li' /bin/zsh`, so while it runs it is the terminal's foreground, and when it exits a login shell stays, as before. A role start puts `env -i` with `clean_env`'s names inside that script, so the wrapper's login shell expands them as the typed line's shell did (`tests/test_herdr_core_start.py` holds both equal for each kind). The env pairs are arguments of that argv for as long as the agent runs, visible in `ps`, so a pair must never hold a secret. `open_tab` makes no terminal on herdr-core; it labels a live terminal of this workspace into a space if it has none, and a failed label is logged and never fails a launch. A live terminal of the run's name that runs the agent, shows no foreground yet or runs the wrapper is waited on; one whose foreground is its own shell with no child process is ended and made again with the agent, and a finished one of that name in this workspace is removed first; a shell with a child, or anything else, raises. An agent that exits at start raises with the screen's last lines. The wrapper is zsh, so a program found only through another shell's rc files (fish, bash) is not found. A typed line went through the person's zsh aliases and precmd hooks; the direct start does not. Orca keeps its typed `exec env …` start line and herdr TUI keeps `herdr agent start` (design `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, Open question 3). Live proof: `HC_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_core_live.py -n 0`.

## Agent inbox

Design `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`; wire `tests/contract/inbox/README.md`; sender `muster/agent_inbox.py` (`muster/inbox.py` is something else: the request inbox of `muster decisions`).

- **Origins.** Each message says who sends it: `human` (the person's words, through Home or `muster reply`, and the first prompt of a session that muster starts, which is the agent's user prompt on every kind), `worker` (a report line of a worker, keeps the report-shape check) or `coordinator` (labelled, approves nothing). The reader labels the last two for the model; only `human` arrives as the person's words.
- **No resend, uncertain stays uncertain.** `send` returns `ok`, `refused` or `uncertain`; it never sends a command twice, and a caller must not retry it. A command whose answer did not come in 10 s may still run.
- **`OUT` is untrusted in a role.** The walled agent can write its own `OUT`, so an answer is only its claim and gives no authority. `agent_inbox.read` opens an answer without following links or blocking and caps its size. `IN` carries the authority.
- **A pi or omp role's inbox is read-only to the role and outside its writes** (`<run>/inbox-N`, listed only in `allowRead`); its `OUT` is `<run>/cache/outbox-N`. **A Claude role can neither read nor write its two folders** (`<run>/inbox-N`, `<run>/outbox-N`): Claude's reader runs in the claude process, outside the wall, so a walled agent that could write `OUT` could plant a link there and make the reader write through it. `tests/test_agent_inbox_live.py` attacks the wall after every operation: it cannot create a file in `IN`, rename `IN`, swap the run's `inbox-N`, or write outside the writes.
- **Scope.** claude, pi and omp. Only Codex keeps typed routes (its queue and guarded send) until stage 3.
- **Claude's reader is one hooks module with a copy.** The source is `muster/claude_inbox/hooks/inbox.js`; `hooks/inbox.js` is a byte-equal copy for the forge plugin, held by `bash hooks/standards.test.sh` (edit the source, then copy). Claude Code loads one hooks module per plugin, so `hooks/claude-hooks.json` names only `./forge.js` (`hooks/forge.js`), which imports `show.js` and `inbox.js` and registers `session.start` and `prompt.compose` once, calling both.
- **Engine mode and forge mode.** The file is in engine mode when `$.plugin.root` ends with `/claude_inbox`: its folders are `MUSTER_INBOX` and `MUSTER_OUTBOX`, it opens at `session.start` (with either unset it opens nothing) and registers no tool. In forge mode the inbox is `<CLAUDE_PLUGIN_DATA>/inbox/<pid>` with the folders `in` and `out`, whatever `MUSTER_INBOX` holds, so a Claude that has both copies has two readers on two inboxes.
- **The forge copy opens only when asked.** It makes no folder and runs no command at `session.start`. It opens when the folder `<CLAUDE_PLUGIN_DATA>/inbox/<pid>/in` exists, which `hooks/track.sh` makes after its `routing: on` check, or the tool `forge_return_address` makes for a dispatch. `hooks/track.sh` reports `inbox` and `outbox` in a Claude event once `out/ready.json` exists, and `track.hooked` stores them.
- **A human text that begins with `/` runs as a command only while the agent is idle** (`$.prompt.submit` refuses it, `$.command.run` runs it). Steer is supported only in `auto` mode: in `dontAsk` the model did not act on a steer.

## tmux ownership

The tmux adapter records the native socket, server, pane and process incarnation. Prompt, queue and roles open only for the `(kind, mode)` entries of `PROVEN` in `muster/multiplexers/tmux.py`, which `tests/test_tmux_gate.py` holds equal to `tests/contract/launch/gate.json`. The first prompt is the agent's start argument, never typed (for claude, pi and omp too: only their later messages use the inbox on tmux). A typed message to a running Codex agent needs the `queue` proof and a dialog-free state from the session's own events. An uncertain delivery is never replayed, and a brief is never sent again on tmux. A pane has one agent; the one process with an agent's name that does not count is the file helper of a walled Codex (`codex_file_helper` in `muster/multiplexers/__init__.py`: Codex's direct child, that exact command). The cleanup check (`quiet`) of herdr, herdr-core and orca skips that child and Codex's `codex-code-mode-host` (`codex_idle_child`), and no other Codex child. Any wider exception is the human's decision. Live proofs run with `TMUX_LIVE=1`. `muster analysis-start` uses the filename-safe terminal from `muster open` and verifies the recorded pane before starting Claude.

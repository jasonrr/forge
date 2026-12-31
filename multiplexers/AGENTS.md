# Multiplexers: agent rules

Paths are from the repository root. The root `AGENTS.md` applies too.

## Before a change

Verify any `hc`/`herdr`/`herdr-app`/`orca` flag against `--help` or `--skill`, and any `rex` flag against `rex --help` (`rex help <command>`), before changing a file under `multiplexers/`.

Also read "Agent inbox" in `hooks/AGENTS.md` before you change how `multiplexers/harness.py` sends a message.

## The multiplexer files

- The Detect of `multiplexers/README.md` first takes a proven tmux pane, then a proven Rex block (`$REX_BLOCK`, `multiplexers/rex.py detect`, `rex.md`); else it picks `multiplexers/herdr-app.md` (`$HC_TERMINAL_ID`), then `herdr.md` (`HERDR_ENV=1`), then `orca.md` (`$ORCA_TERMINAL_HANDLE`), then the windowless `relay.md` (`$MUSTER_RELAY`), else none.
- A multiplexer is one file with the same headings; `bash hooks/multiplexers.test.sh` holds the headings and fails on a multiplexer command in a skill.
- `bash hooks/multiplexers.test.sh` fails on a typed command in a multiplexer file or the coordinate skill, and on herdr every forge start is `multiplexers/harness.py herdr-start`.
- `## A command for the person` is in every multiplexer file, and `skills/terminal/SKILL.md` holds its steps (design `docs/decisions/2026-12-25-person-runs-a-command.md`). Its Orca start line is the third entry of `ALLOWED_TYPED` in `hooks/multiplexers.test.sh`: Orca types it into a new terminal of its own, never into an agent's. The Herdr app and tmux lines were run on 2026-12-25; the herdr, Orca and Rex sections say "Not proven live".

## Rex

- An address is the JSON `server`, `instance_id`, `host_id`, `block_id`, `pid`, `started` (`FIELDS` in `multiplexers/rex.py`).
- IDs are kept and passed in full, never shortened.
- Nothing is typed into a Rex terminal: the first prompt is a start argument, and a report goes by `harness.py report`.
- Every call passes `--autostart=false`, so the helper never starts a Rex server.
- `rex.py list`, `launch` and `focus` are for Web Home (`home/terminal.js`, for `home/rex.js`), a caller outside a block. `list` and `focus` judge an agent by presence (`program_is`: the block's own program, whatever child programs it has); `owned` stays the rule before a close.
- `list` leaves out shell blocks and blocks of another host, and exits 1 on any failed read, so a partial list is never given.
- `launch` exit 2 means the start is uncertain: the block may be running, so it is never tried again.
- `close` after a restart of the Rex server (same `host_id`, new `instance_id`): Rex restores the block with its id and session, and an idle shell in it. `close` ends it without the `owned` rule, but only in a `forge-<kind>-<hex>` session of the given kind and only while it holds that idle shell or an ended program; a block that is already gone is success. A loop of shell builtins has no child process, so it reads as idle, as in the engine's sweep, and what a person typed in that shell before goes with it. `observe` still refuses the old address.
- A `$REX_BLOCK` that Rex cannot prove means work in this session: Detect goes on to no other multiplexer, because their variables may be inherited from the Rex server.

## Track bindings

The session does the multiplexer file's optional `## Track` heading: in Orca and Herdr TUI it uses `muster track --bind` for an opted-in checkout and `muster track --release` for an opted-out checkout, suppressing the previous binding without creating a run there. In the Herdr desktop app it sets the `forge.track` path and `forge.track-owner` proof together. In the relay it runs `muster relay track <id> --cwd <checkout>`. These bindings persist through shell visits. An explicit return binds the main checkout, releasing ownership of the linked worktree even when the terminal started there.

## Orca starts

The Orca adapter passes resolved models to native terminal launches for Claude, Codex, pi and omp. (On the forge side a Claude at `auto` or `yolo` starts with the typed `orca terminal create` line of `multiplexers/orca.md`, because `orca agent launch` takes no environment. That line also passes `--permission-mode auto`, because Orca's own permission setting does not reach it.)

## tmux standalone

- `tmux.py list`, `launch CWD KIND ARGV_JSON` (three arguments; exit 2 means the start is uncertain, so it is never tried again) and `focus` are for Web Home (`home/terminal.js`, for `home/tmux.js`).
- Words that go to tmux through `if-shell` are quoted by `tmux_words`: in single quotes tmux changes a multi-line word (it strips indents, drops `# ...` lines and joins at backslash-newline).
- tmux refuses a command over 16,384 bytes, so a start over 16,200 bytes of that quoted text is refused before anything is made.
- tmux standalone return reports never use terminal input. Shared-server Codex reports address the original conversation on its verified native endpoint even after pane replacement. The standalone helper pins the resolved Unix socket path, device and inode at capture, checks the original endpoint, server incarnation and native peer PID before each report, and queues through the pinned path. The CLI reconnects separately, so validation and connection are not atomic.
- A new worker may use an explicitly selected, verified existing tmux server without dispatcher pane proof in that mode only; retain ordinary auto-detection, child identity, guarded close and no-force cleanup. Selected Codex workers use the verified pinned app-server socket with a fresh conversation, explicit Codex `--cd` worker checkout and bounded startup observation of unchanged strict direct ownership. Authenticated scratch cases proved the remote tool checkout, requested Full access policy/model, fresh distinct thread and exact receipt.
- Guarded TUI close requires a terminal report, exact worker-thread settlement and complete checkout inactivity because the shared server may keep that conversation alive. The conditional standalone `codex-settled` check uses an explicitly supplied existing Node ws client and an independently identified worker thread on the pinned endpoint; native reads were demonstrated in the authenticated fixtures, including a successful standalone settlement snapshot while an unrelated original approval was active, with alias refusal checked offline (`node --test multiplexers/tmux-settlement.test.mjs`). Preserve the pane and checkout when evidence is missing or ambiguous, and preserve a blocked worker pending its final update or explicit abandonment. Never infer the explicit selection from inherited variables or create a Track binding for an unverified dispatcher pane. Other unproved return paths work in-session before dispatch.
- Selected shared-server Codex authenticated scratch receipt passed idle outcomes, both sequences, busy and original-pane replacement; held tool-approval safety and exact post-resolution receipt passed; the cleanup-only fixture identified an additional same-checkout idle loaded thread absent from saved lists, proved native ephemeral with its history and queue RPCs unsupported; the approved reader requires two exact idle ephemeral metadata reads for additional unlisted ephemeral threads and retains worker terminal history and all non-ephemeral checks; the final authenticated cleanup fixture passed actual standalone settlement before guarded close and again before no-force checkout removal, with the original client and server surviving.
- The harness-neutral helper `multiplexers/harness.py` (address, validate, report) works from any multiplexer.
- The pair gate `PAIRS` in `multiplexers/tmux.py` (every worker kind with a claude, codex, pi or omp dispatcher; a codex dispatcher with its own server) is held equal to the messaging gate by `multiplexers/tmux_test.py`, and `multiplexers/pairs_live.py` runs the live cases. The pi and omp inbox (`reportInbox` and its reader) lives in `pi/extensions/track.ts`. The installer offers tmux explicitly, keeping existing defaults.

## A Codex that forge starts

- A Codex that the forge side starts (Home's Start work, the multiplexer files, `tmux.py launch`) runs through `multiplexers/codex-start.sh`. It starts `codex app-server [the -c pairs of its arguments] --listen unix:///tmp/fcx.<random>/s` and then `exec codex --remote <that socket> <the given arguments>`, without `--no-daemon` before `--` (Codex refuses it with `--remote`); a first prompt always follows `--`. The helper also gives the screen `--dangerously-bypass-hook-trust`, once, as the engine gives its own Codex agents: so such a Codex does not show "Hooks need review" after a change of the forge plugin, and hooks checked into the repository (`.codex/`) run too without Codex asking. A Codex on the relay has that check off too (`bypass_hook_trust` in `CODEX_CONFIG`, `codex_config` in `engine/muster/relay.py`; design `docs/decisions/2026-12-23-relay-codex-hooks.md`). A Codex started by hand still shows the dialog.
- So the server is the Codex's own child in its foreground group, and a sender reaches it with no typed input (`harness.py address codex`, `harness.py report`). A server of its own has one of two socket shapes: `/tmp/fcx.<random>/s` from the start helper, and `/tmp/muster-<uid>-<8 hex>/codex-<16 hex>.sock` from the engine (`relay.sockets()`). The one-pane checks accept exactly that one server (`owned` and `OWN_SERVER` in `multiplexers/tmux.py`; the Track walk in `multiplexers/herdr-app.md`), and nothing else. The hook of such a Codex (`hooks/track.sh`) passes exactly one such server hop and reports its address as `codex` (`socket`, `pid`, `started`).
- When the screen ends and the pane's shell stays, the server stays with parent pid 1: a sender refuses it ("the Codex of this address has ended"), and the next start of the helper ends every such server on an fcx socket and removes its folder.
- A Codex not started by forge's start helper or the engine has no address of this kind, and a refusal says why.
- Test: `bash multiplexers/codex-start.test.sh`, `bash hooks/track.test.sh`.

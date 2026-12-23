# Sandbox isolation and SRT

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## muster: role-contracts (2026-11-28)

- `diff.ignoreSubmodules=all`, set so muster's git starts nothing inside a directory an agent made, also hides staged gitlinks from `git diff --cached --raw` → the nested-repository refusal never fired, and its unit test passed only because it fed a faked `--raw` string. A check that must see gitlinks passes `--ignore-submodules=none` on the command line; test it against a real nested repository.
- Muster reads files an agent wrote (`BLOCKED.md`, report files) with the operator's reach, which is wider than the agent's → an agent can symlink a file it cannot read and have muster paste its first line into a chat. Never follow a symlink when reading agent-written text that leaves the machine.
- `srt` refuses a blocked HTTP request with its proxy's own `403` (`X-Proxy-Error: blocked-by-allowlist`), and `curl -s` exits 0 on any HTTP reply → the live attack "internet by address" reported an escape that was a refusal. A network attack must use `curl -f` (or check the status code and remote IP) before "it answered" counts as "it got out".
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` in a session's settings `env` forces the permission mode back to default (Claude Code 2.1.332 prints "Permission mode forced to default" only on stderr), and the Bash tool then lost `GIT_CONFIG_GLOBAL` → an interactive role pane prompted and paged the human, and `claude -p` (where a prompt silently becomes a denial) hid it from the live test. Pair `dontAsk` with `permissions.denyInsteadOfPrompting` and assert the warning is absent.

## muster: role-pane-path-and-dialog (2026-11-28)

- The operator's shell PATH held another project's `.venv/bin` (`python`, `pyright-langserver`) inside the home folder → in a role pane `python` resolved there and was unreadable behind the wall, and the language server on PATH is what made Claude Code offer its pyright plugin. Look at what the pane's inherited PATH actually resolves before blaming the wall or the prompt.
- Putting the worktree's tool folders on the pane's own PATH also changes how the pane finds `claude` → a repo whose dependencies ship `node_modules/.bin/claude` would start that binary, unsandboxed. Change the PATH of the agent's commands only (Claude Code's `CLAUDE_ENV_FILE`), never the PATH that launches the agent.
- A role-only `CLAUDE_CONFIG_DIR` looked like the way to give roles their own Claude Code config, but the macOS Keychain sign-in belongs to the default config folder → `claude -p` there answers "Not logged in". Probe sign-in before designing around a separate config folder.

## muster: role-clean-env (2026-11-28)

- On herdr-core a variable exported in the shell that runs `muster launch` never reaches the pane even without `env -i` (hc starts its own login shell; a probe terminal showed `MUSTER_MARKER` absent), while what the operator's rc files export does (`OPENAI_API_KEY` set in a plain hc shell) → a live "marker" check for env leaks must look at names the pane's own shell exports, not one set in the launching shell, or it passes before the fix too.
- Claude Code adds its own variables to every Bash command (`CLAUDE_CODE_*`, `AI_AGENT`, `GIT_EDITOR`, `SHELL`, `TMPDIR`) and its sandbox adds proxy and `GIT_CONFIG_*` ones, so a role command's `env` is longer than the allowlist muster passes → compare an `env | cut -d= -f1` list against the operator's own exported names, not against the allowlist.

## muster: role-pipeline (PR #102, 2026-11-28)

- An exclude pathspec naming a path the repo ignores makes `git add` refuse the whole stage → build such lists from what git reports now, not from a list saved earlier, and test staging against a real repository.
- An unfamiliar repo stops the first role session at Claude Code's trust dialog → the first run in a new repo needs a person at the pane once.
- A reviewer's output file was opened with a plain `open` and parsed with `json.loads` → a FIFO or 60,000 brackets from one misled agent froze or aborted the flush for every run; a file an agent wrote is opened non-blocking, size-checked, and parsed with RecursionError caught.
- A wall that allows a folder allows every file in it → the role's wall is not the commit's filter; muster checks the staged paths against what the step may produce before it commits.

## muster: codex-roles (PR #120, 2026-11-29)

- A harness that saves its login by rename (Codex `auth.json`) cannot share it through a symlink in a per-run home → the copy goes stale or signs the original out; read how the login is written before designing a per-run home.
- A value read from the environment at several moments of one run (`CODEX_HOME`) differs between the launch shell, cron and recover → the pane, the wall and the server list disagree; decide it once at launch and save it on the run.
- Resolving a writable path to its real path turns a folder the agent can replace with a link into a write grant on the link's target → refuse a writable path that is itself a link before resolving anything.
- A fix for one review finding introduced a worse one (the real-path rule) → a fix to a wall gets its own re-review with a live probe, every time.

## handoff-fixes (PR #122, 2026-11-29)

- A role's command check on top of the OS wall adds refusals and no protection: 28 of 47 role sessions had harmless shell lines refused in `dontAsk`, and a brief that forbids "another spelling" turns each refusal into a check that never ran → allow `Bash` by rule and let the sandbox confine it; prove both halves with a real run (the line runs; `touch ~/x` still fails).

## codex-interactive-sandbox (2026-12-01)

- An interactive Codex launch passed only `--no-daemon` (the mod forwarded Herdr's program `run` unchanged; the start and plan skills spelled the same argv) → Codex's default `workspace-write` sandbox kept the network off and the worktree's git directory read-only, so every `gh` call and commit asked for approval. `--no-daemon` is about the background server only. All three paths now add `--dangerously-bypass-approvals-and-sandbox`, as the engine's plain run does; `engine/tests/contract/agents.json` holds the argv and `contract.test.js` checks both skills and `launchArgv` against it.
- Herdr's programs.json can change the `run` of the built-in `codex` key, not only add new keys → appending a flag by key alone breaks or overrides the person's own command (Codex 0.171 exits on the bypass beside `--yolo`, `-a` or `--approve-for-me`, and the bypass silently beats `--sandbox read-only`). `launchArgv` adds nothing when the run already sets a sandbox, an approval policy or a profile.

## muster: timeout-kills-group (2026-12-01)

- core.run's timeout killed only the program it started → under srt, the sandboxed bash and uv lived on holding the worktree's .venv lock, so every `muster recover` hung on that lock and timed out again. A command now runs in its own process group, and a timeout kills the group.
- uv inside srt can hang for good in its first network setup (a SystemConfiguration lookup that never answers; intermittent, seen 2026-12-01 with uv 0.13.9, srt 0.0.83) → a role_prepare that downloads can stall at random. A retry with a warm cache passes.
- After a group kill, waiting on the pipes (communicate) still hangs when a grandchild left the group with setsid and keeps them open → wait on the process (proc.wait()), never on its output.
- role_prepare runs again on recover, over what the failed run left → a prepare command must be safe to run twice (`uv venv --clear`, not `uv venv`).

## muster: srt and uv (issue #199, 2026-12-02)

- A role_prepare `uv sync` inside srt hung until the launch gave up ("no answer in 300 s"), while `curl` to the same host through the same wall answered in 0.3 s → uv's HTTP client asks macOS for its proxy settings (`SCDynamicStoreCreateWithOptions`, mach service `com.apple.SystemConfiguration.configd`) and srt's Seatbelt profile blocks that lookup by waiting, not by failing. `sandbox.profile` allows that one service, for srt and (since #244) for Claude Code's own sandbox, which takes the same keys. When a tool hangs inside the wall and works outside it, `sample <pid>` names the blocked call.

## muster: merge-conflicts (PR #230, 2026-12-03)

- `role_prepare` runs with a network → run it on the base's files when the branch holds code nobody has merged.

## muster: own-secret-redaction (2026-12-04)

- Tests that needed Hermes's `agent.redact` failed in each sandboxed run and stopped three of them → a sandboxed run has no Hermes, so a test must not need it. Check with `HERMES_AGENT_DIR=/nonexistent`.

## muster: srt-tmpdir (2026-12-06)

- srt sets the walled command's TMPDIR to $CLAUDE_CODE_TMPDIR, else /tmp/claude, and nothing creates /tmp/claude (Claude Code now uses /tmp/claude-<uid>) → every verify command that makes a temp file fails inside the wall with "mkdtemp ... No such file or directory" while it passes outside; muster/sandbox.py env() and the pi and omp role_env name CLAUDE_CODE_TMPDIR.
- Inside the srt wall on macOS a bare `mktemp -d` (or `-t x`) ignores TMPDIR and writes to /var/folders/.../T, which the wall does not allow → a verify command must write temp files with `mktemp -d "$TMPDIR/x.XXXXXX"`, Python tempfile or Node mkdtemp.

## muster: srt-start-folder (2026-12-06)

- srt denies writes to `.git/hooks` (and its other built-in paths) under the folder srt itself starts in, not under the walled command's folder, and muster started srt in its own folder: the home folder under cron → a verify command that makes a git repository in its temp folder (`~/.muster/data/runs/<card>/cache/tmp`) failed in every flush with "cannot copy ... .git/hooks/...: Operation not permitted" (pytest prints that on stdout, so the card said only "srt: exit 1"), and passed by hand from any folder that is not above the run folder; `muster/sandbox.py` run() now starts srt in the worktree, as the pane does. To reproduce a flush failure by hand, `cd ~` first.

## lfs-status-in-sandbox (2026-12-15)

- A git command inside the wall on a repository with Git LFS files → for a file git must hash again, the LFS clean filter writes under the clone's `.git/lfs/tmp`, the wall refuses it and git exits 128 (radicalcandorai#723: the launch failed at role_prepare's untracked list). Turn the filter off for that command (`-c filter.lfs.process= -c filter.lfs.clean= -c filter.lfs.required=false`) when only the untracked lines are read.

## pi-role-login (PR #774, 2026-12-18)

- muster: pi stops using a login's access token 5 minutes before it runs out, and a session entry with an empty `refresh` cannot renew → a minimum taken from omp (10 minutes) would have promised a role 5 minutes. Read the harness's own cut-off before you reuse another harness's number.

## interactive-role-checks (PR #805, 2026-12-18)

- muster: omp 19.7.1 encrypts new credential stores using the OS vault by default → configure the disposable role import and runtime consistently to carry only the short-lived credential without vault dependency; preserve operator store settings.

## codex-server-client (PR #829, 2026-12-20)

- muster: a Codex app-server with the role's wall and a `codex --remote` TUI with Full access flags → the wall was off for the thread: the TUI's own flags override the server's. The TUI alone with the wall held, and the wall on both held → stage 3b puts the wall flags on the TUI always, and on the server too.

## muster: uv-certs-in-the-wall (2026-12-21)

- A tool inside the wall gets a new version from Homebrew, and the new version asks a macOS service that the wall does not reach (uv 0.14: trustd, for certificates) → every sandboxed launch fails at `role_prepare` with an error that names the server, not the wall (`invalid peer certificate: OSStatus -26276`). Reproduce the one command inside `srt` with the run's own `prepare.srt.json` before you look at the network. Prefer a setting of the tool (`UV_TLS_CA_STORE=bundled` in `sandbox.env`) over a new Mach service in the wall.

## home-activity (PR #854, 2026-12-22)

- A plan gives a new git read of a Sandboxed run as `git -C <worktree>` → the worktree's .git file chooses the git config of a command outside the wall; read the clone (it holds the same branches) or use `publish.git_of`, and give `git log` `--no-show-signature`, because `log.showSignature` starts the gpg program even with `--format=%ct`.

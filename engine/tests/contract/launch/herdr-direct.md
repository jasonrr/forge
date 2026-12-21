# herdr TUI direct start: live record

Date: 2026-12-20
Versions: herdr 0.9.5, Claude Code 2.1.353, pi 1.10.0, omp 19.8.6 (pi and omp role runs used KINDS_LIVE_MODEL_PI/OMP=openai-codex/gpt-6-luna; no prompt was sent)
Run: `HERDR_LIVE=1 KINDS_LIVE_MODEL_PI=openai-codex/gpt-6-luna KINDS_LIVE_MODEL_OMP=openai-codex/gpt-6-luna bash scripts/test-engine.sh tests/test_herdr_direct_live.py -n 0 -s` (8 passed; run four times, the last three with all 8 passing after the PWD finding below)

Each case ran in its own isolated named herdr session (`herdr_session`); after every run `herdr session list` showed only the default session's unchanged line and no tmux server of the test stayed.

- test_claude_starts_directly_is_named_and_a_finished_pane_is_made_again[plain]: pass (Claude left at its trust dialog, not accepted; every assertion holds with it `blocked`)
- test_claude_starts_directly_is_named_and_a_finished_pane_is_made_again[role]: pass (same)
- test_a_60_kb_argument_passes_byte_exact: pass (sha256 equal through layout.apply)
- test_the_environment_equals_herdrs_typed_lines_in_a_real_pane[plain]: pass, no key name differs (PER_PANE ignored: _, SHLVL, OLDPWD, HERDR_PANE_ID, HERDR_TAB_ID, P9K_TTY, _P9K_TTY, _P9K_SSH_TTY; PATH compared)
- test_the_environment_equals_herdrs_typed_lines_in_a_real_pane[role]: pass, differs in exactly LOGNAME and PWD (see Things only a live run shows)
- test_a_pi_or_omp_role_starts_directly_through_the_launcher[pi]: pass (start, saved identity, srt wrapper plus agent child proven, second take_agent recovers the same identity)
- test_a_pi_or_omp_role_starts_directly_through_the_launcher[omp]: pass (same)
- test_what_herdr_keeps_on_disk_and_after_a_restart: pass (see below)

Things only a live run shows:
- (i) `shell_pid` is the start wrapper: its command begins `/bin/zsh -lic "$@"; exec "$0" -li /bin/zsh env FORGE_LIVE=1` (plain) or `/bin/zsh -lic env -i PATH="$PATH" HOME="$HOME" TERM="$TERM"` (role). The agent (claude) is the one foreground process and its parent pid is `shell_pid`.
- (ii) herdr found the claude agent by itself, then `herdr agent rename` set the run's name. The agent record's keys: agent, agent_status, cwd, focused, foreground_cwd, name, pane_id, revision, state_change_seq, tab_id, terminal_id, workspace_id. At the trust dialog `agent_status` is `blocked` (asserted). Before the rename the agent has no name: its record has no key `name` at all (read in a separate isolated session, with `claude` made by `layout.apply` under the same wrapper; there `agent_status` was `unknown` for about 3 s, then `idle`).
- (iii) `herdr pane get`'s `cwd` equals the launch's path (the checkout, under /private/var/...), so the ownership rule's cwd test holds.
- (iv) After SIGTERM of the agent the pane stays with a login shell. The foreground passes through transient processes before settling: `stty -icanon`, `/usr/libexec/path_helper -s` with `/bin/zsh -li`, then `/bin/zsh -li` alone. `own_shell` waited through these (until it was true), and a second start closed the old pane (`pane get` of it: gone) and made a new pane with the named agent.
- (v) `herdr status server --json` has the key `socket` (a path under ~/.config/herdr/sessions/<name>/ for a named session; ~/.config/herdr/herdr.sock for the default, with status not_running). Its keys, read from a running named session: capabilities, compatible, endpoint_compatible, protocol, restart_needed, running, server_binary_stale, session, socket, status, version.
- (vi) Role environment: the typed control runs under a middle `zsh -f`, which sets LOGNAME and PWD itself; the direct role start has neither. PWD's value in the control equals the checkout path (same as the cwd), so a program that needs it can read the cwd. LOGNAME is the known, recorded difference (`tests/test_herdr_core_start.py`); PWD is new here, same cause. Neither was added to PER_PANE.

- (vii) While an agent exits, `herdr pane process-info` has no key `foreground_processes` for a moment (a KeyError in one run of six); the engine now reads that as an empty foreground (`herdr.process_info`). In that second the foreground was also seen as `stty`, `path_helper`, a second `zsh`, or a shell with a `claude` agent record not yet dropped. After both fixes the start-again and restart cases passed 24 runs of 24.

Records of the last case (the named session's own files, then a stop and start of that session):
- Session files holding the canary value: none. Session files holding the argv (a word of it, the settings path): none.
- After the stop and start: the workspace "live" came back with a pane labelled `live-disk` (and its root pane); no claude agent was listed (0) and no process had FORGE_CANARY in its command. So the pane's command was not run again as a second agent; the pane came back without the agent, at a new login shell, and the ownership rule finds it again by its label and path. While that shell reads its rc files it looks like other work for a second or two, and one reading was refused ("already runs zsh"); a refusal now stands only after 10 s of refusals (`multiplexers.settled`), and the answer is "remake" (asserted).

Deviations:
- The role environment case asserts differ == ["LOGNAME", "PWD"], not ["LOGNAME"], because PWD also differs (above).
- A transient `stty -icanon` foreground after the agent exit passed the first run's `own_shell` wait; no code change needed.
- The Claude trust dialog was not accepted.

Result: pass

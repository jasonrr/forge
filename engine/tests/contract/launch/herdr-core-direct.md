# herdr-core direct start: live record

Date: 2026-12-20
Versions: hc 0.1.23, herdr-app 0.1.21, Claude Code 2.1.353
Run: `HC_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_core_live.py -n 0` (9 passed)

- test_a_live_run_end_to_end: pass
- test_a_killed_name_can_be_reused: pass
- test_claude_starts_directly_plain_and_as_a_role[plain]: pass (Claude left at its trust dialog, `blocked`; not accepted)
- test_claude_starts_directly_plain_and_as_a_role[role]: pass (same)
- test_a_60_kb_argument_passes_byte_exact: pass; hc takes 60,000 bytes after `--` byte-exact (sha256 equal)
- test_the_environment_equals_the_typed_lines_in_a_real_terminal[plain]: pass, after ignoring per-terminal names: HC_SCOPE, OSC7577_TOKEN, and the prompt plugin's tty names (P9K_TTY, _P9K_TTY, _P9K_SSH_TTY, set only by the interactive typed shell)
- test_the_environment_equals_the_typed_lines_in_a_real_terminal[role]: pass
- test_a_finished_terminal_of_the_name_is_made_again_with_the_agent: pass; SIGKILL of the wrapper zsh did not finish the terminal: hc kept it live, same name, with a new `/bin/zsh -l` shell (--keep recovery), so start_agent took the own-shell path

Things only a live run shows:
- (i) After the agent exits, `hc get` shows `status: None` and the foreground is `/bin/zsh -li` with the terminal's pid: the old agent status is not kept.
- (ii) The login shell that stays has no child processes (`pgrep -P` empty) on this machine, with the person's oh-my-zsh and prompt plugin, so the recovery is not refused.
- (iii) In the first 2 s after `hc run`: the terminal is `live` at once; the first reading (about 60 ms) has no foreground; from about 400 ms the foreground is the program (`sleep 30`) in a probe with a fast program. (The wrapper zsh as foreground while it reads rc files did not show in this probe; the code still waits through it.)

Deviation: the Claude trust dialog was not accepted (it writes a lasting trust entry in the person's own Claude config), so no case reaches a ready prompt; every assertion holds with Claude `blocked`.

Result: pass

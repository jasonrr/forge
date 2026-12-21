# Codex start with its server: live record

Date: 2026-12-21
Versions: codex-cli 0.179.0 (model gpt-6-luna), tmux 3.8a, herdr 0.9.5, hc 0.1.23, herdr-app 0.1.21, Orca 1.4.316
Run: `CODEX_START_LIVE=1 bash scripts/test-engine.sh tests/test_codex_start_live.py -n 0` (8 cases, run one at a time with `-k`; each passed the first time, and tmux plain passed a second time after a change to the test's cleanup; 18 model turns in all)

Each case is one `launcher.ensure` in a scratch clone (Orca: the scratch clone of `tests/test_orca_live.py`), with a scratch HOME and CODEX_HOME that held a copy of the login file only. Plain is `tools=None`, role is `tools=["Read"]`.

The six asserts:
1. `ensure` returns `working`, `prompt.initial` is true, `prompt.session` is set, and nothing is typed after the start.
2. The multiplexer names the agent `codex`.
3. One hook receipt of the brief, and no "Hooks need review" dialog.
4. `rec["codex"]` has `socket`, `pid` and `started`, and the start time of that pid matches.
5. Idle: the multiplexer names the screen (the server's parent) and the workspace is quiet. In a tool call (`sleep 5`, sent by `agent_inbox.deliver` as a follow_up): `quiet` refuses while the sleep runs. After the turn it is quiet again.
6. TERM to the screen only: the server stays with parent 1, `usable` is false, inspect is `("refused", "no live agent at this inbox")`, and `stopping.close_session` ends the server and its link is gone.

| Multiplexer | Mode | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tmux | plain | pass, 0 typed | pass | pass | pass | pass (a) | left server not shown (c); the rest pass |
| tmux | role | pass, 0 typed | pass | pass | pass | pass (a) | left server not shown (c); the rest pass |
| herdr | plain | pass, 0 typed | pass | pass | pass | pass: "pane w3:p2 runs in the background: sleep 5" | pass: alive, parent 1; gone after close_session |
| herdr | role | pass, 0 typed | pass | pass | pass | pass: "pane w3:p2 runs in the background: sleep 5" | pass: alive, parent 1; gone after close_session |
| herdr-core | plain | pass, 0 typed | pass | pass | pass | pass: "terminal t4q6 runs in the background: sleep 5" | pass: alive, parent 1; gone after close_session |
| herdr-core | role | pass, 0 typed | pass | pass | pass | pass: "terminal t4q7 runs in the background: sleep 5" | pass: alive, parent 1; gone after close_session |
| Orca | plain | pass, 1 typed: its start line | pass | pass | pass | pass (b) | left server not shown (c); the rest pass |
| Orca | role | pass, 1 typed: its start line | pass | pass | pass | pass (b) | left server not shown (c); the rest pass |

- (a) tmux: idle is the ownership check (`tmux.track_owner` names one codex). `tmux.quiet` refuses every pane that has an agent, idle or not, so its refusal in the tool call ("tmux: pane is busy or its activity is unknown") says nothing about the sleep.
- (b) Orca: `orca.session` never names a process (it returns no identity by design), so the screen is named by `orca.track_owner`. In the tool call `quiet` refused by Orca's agent state ("codex is working"), before it read the processes.
- (c) See the next section.

The left server, as seen on each:
- herdr and herdr-core: the pane stays with the wrapper's login shell when the screen ends. The server lived on with parent 1. `close_session` ended it.
- tmux: the screen is the pane's own process. The pane went with it, and the server had ended by the first look, 2 s later. No server was left.
- Orca: the start line is `exec env …`, so the terminal went with the screen, and the server had ended by the first look, 2 s later. No server was left. The probe of 2026-12-21 saw a left server under an Orca pane's shell; a start by the engine leaves no such shell.
- On tmux and Orca `close_session` therefore had no live server to end; it returned without an error, and the link was gone.

Not shown:
- A left server on tmux and Orca, and its end by `close_session` there: the pane goes with the screen.
- A herdr-core space in the person's window: the test makes the terminal with no space (`herdr_core.space` replaced), so it touches nothing in the window.

No case showed a dialog. After the runs: no process, terminal, worktree or scratch home of the test was left, and `herdr session list` showed only the default session, stopped, as before.

Result: partial — a left server on tmux and Orca, where the pane goes with the screen

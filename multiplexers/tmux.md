# tmux

## Detect

Use the standalone helper named in `multiplexers/README.md`. Pass the actual agent process PID. Keep its JSON output as the physical address. The ordinary detection check requires a directly executing foreground agent.

The approved shared-server Codex return candidate requires `python3 <plugin>/multiplexers/tmux.py codex-address` from the originating tool context. It captures the exact conversation UUID, its owning explicit Unix app-server endpoint and the resolved socket path, device and inode. Capture and later validation require native process-owned socket evidence and a bounded, no-data connection whose kernel peer PID matches the app-server. A daemonless, default or unproved endpoint, missing or mismatched thread identity, or other unproved harness return route requires work in this session before creating a checkout or dispatching.

Use the verified physical socket from ordinary Detect when available. For shared-server Codex alone, a human can instead explicitly select an existing absolute tmux socket for a new worker, even when the TUI is outside the tool process tree. Run `python3 <plugin>/multiplexers/tmux.py select-server <absolute-tmux-socket>` and retain the returned server JSON. Do not select a socket from inherited `TMUX`/`TMUX_PANE` or a default. If the selection is absent, stale, ambiguous or unverifiable, work in this session. A valid but wrong explicitly selected server will receive the worker; confirm the intended socket before dispatch. The selected shared-server Codex path has authenticated idle outcomes, sequence, busy and conversation replacement receipt evidence. The held tool-approval gate remains open.

## Open work

### Checkout

Use the skill's ordinary Git checkout creation only after both the Codex return address and tmux server identity are verified. With either unavailable, work in-session.

From a skill that is already in the track's worktree: use that checkout; do not create another.

### Agent

Run `python3 <plugin>/multiplexers/tmux.py launch-selected <server-json> <codex-address-json> <absolute-checkout> <kind> <model-or-empty> <brief>` with each argument passed separately. The helper revalidates both addresses and starts a direct worker in a new session on the selected existing server. It returns the full child pane address. Supported worker kinds are `claude`, `codex`, `pi`, and `omp`. Resolve the model from the dev-loop file's corresponding model mapping; pass an empty string for the provider default. Claude uses its selected model. Selected Codex starts a fresh conversation using `--remote` on the verified pinned app-server socket path and passes the absolute worker checkout via Codex’s `--cd` argument, and requests sandbox and approval bypass as in the other Full access adapters. Its startup allows up to two seconds for the unchanged strict foreground ownership check to pass, sampling every 50 ms while the same selected server, pane, process incarnation and native creation origin are observed. Identity change or timeout refuses launch. Authenticated scratch cases proved remote tool checkout, requested Full access policy/model, distinct fresh conversation and exact receipt after ordinary native trust confirmation. If the worker asks for trust, only the operator may make that native choice for the intended checkout; the helper never selects it. Do not retry if launch fails: its outcome may be uncertain. Record the child address and kind, and put the separate conversation address into the brief.

## Return address

Include the exact Codex conversation JSON and absolute helper path in the brief. The child's last action on every exit path is `python3 <plugin>/multiplexers/tmux.py codex-report <codex-address-json> "<slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | not fixed: <issues or none> | needs human: <one line or none>"`. Use the same address for the permitted final update after a blocked report. An original Codex pane may close or be replaced; the original conversation on the original endpoint remains the recipient. Reports queue once via the captured resolved path after revalidating the original endpoint and socket identity. The native CLI opens a separate connection, so the check and queue cannot be atomic if the resolved path itself is replaced. Queue acceptance does not establish exact receipt or a distinct response. If a result is uncertain, tell the human and stop without resending. Never use terminal input to report.

## Close

### A space you opened

After the skill's gates pass, `python3 <plugin>/multiplexers/tmux.py close <child-address> <child-kind>`. It refuses a changed owner. For a remote Codex worker, require a terminal report and native read-only proof of a settled worker thread before closing the verified TUI. On the verified endpoint, use `thread/list` filtered by the exact worker checkout with every page read, and `thread/read` with `includeTurns` for the exact worker thread to verify terminal turns and no active work against that checkout. The live fixtures used these reads before and after guarded close. If the exact worker or complete native evidence is unavailable, preserve its pane and checkout and report uncertainty. Closing the TUI leaves the shared app-server running and may leave a remote turn or conversation alive. Confirm checkout inactivity before removal, then use the skill's normal no-force Git back-out checks.

### The space you are in

Return to the main checkout and use ordinary `git worktree remove` without force after the skill's gates pass. Tell the person to close the terminal session.

## One check

Run `python3 <plugin>/multiplexers/tmux.py observe <child-address>` once; a missing or uncertain result is not proof that the agent finished. Do not resend a report on uncertainty.

## Track

Apply this step only to a verified physical pane. An explicit server selection for a new worker never authorizes tracking or any action on an unverified dispatcher pane. When muster is installed, read the dev-loop file using the absolute `hooks/dev-loop.sh` path from this plugin. Select `--bind` if its output contains the exact line `routing: on`, otherwise `--release`. Run `muster track <mode> --multiplexer tmux --pane "tmux:<original-address>" --agent <kind> --reporter <agent-pid> --cwd "$(git rev-parse --show-toplevel)"`. Stop the move if it fails. If muster is absent, continue without tracking. On explicit return, resolve the main checkout from `git rev-parse --path-format=absolute --git-common-dir`, move there, and bind or release the main checkout according to its routing setting when that pane is verified. A shell visit is not an explicit return.

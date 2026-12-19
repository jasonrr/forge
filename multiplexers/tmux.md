# tmux

## Detect

Use the standalone helper named in `multiplexers/README.md`. Pass the actual agent process PID, not a shell or helper PID. Keep its JSON output as the original address. If proof fails, work in this session before creating a checkout or dispatching. The helper requires a directly executing foreground agent; shell-backed panes are not eligible.

## Open work

### Checkout

Use the skill's ordinary Git checkout creation. Do this only after Detect proved a safe return address.

From a skill that is already in the track's worktree: use that checkout; do not create another.

### Agent

Run `python3 <plugin>/multiplexers/tmux.py launch <absolute-socket> <absolute-checkout> <kind> <model-or-empty> <brief>` with each argument passed separately. Use the original address's socket. The helper starts a direct process in a new session with the brief as an argument and returns its JSON address. Supported kinds are `claude`, `codex`, `pi`, and `omp`. Resolve the model from the dev-loop file's corresponding model mapping; pass an empty string for the provider default. Claude uses its selected model. Codex starts with its sandbox and approvals bypassed as in the other full-access adapters. Do not retry if launch fails: its outcome may be uncertain. Record both addresses and the kind.

## Return address

Include the original JSON address, original agent kind and absolute helper path in the brief. The child's last action on every exit path is `python3 <plugin>/multiplexers/tmux.py send <original-address> <original-kind> "<slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | not fixed: <issues or none> | needs human: <one line or none>"`. Pass each argument separately. The native guard checks the original server and pane and refuses synchronized panes; failure after a write is uncertain and must not be retried. Native input acceptance does not prove provider receipt.

## Close

### A space you opened

After the skill's gates pass, `python3 <plugin>/multiplexers/tmux.py close <child-address> <child-kind>`. It refuses a changed owner. Remove the checkout only with the skill's normal no-force Git back-out checks; preserve work on any refusal.

### The space you are in

Return to the main checkout and use ordinary `git worktree remove` without force after the skill's gates pass. Tell the person to close the terminal session.

## One check

Run `python3 <plugin>/multiplexers/tmux.py observe <child-address>` once; a missing or uncertain result is not proof that the agent finished. Do not resend a report on uncertainty.

## Track

When muster is installed, read the dev-loop file using the absolute `hooks/dev-loop.sh` path from this plugin. Select `--bind` if its output contains the exact line `routing: on`, otherwise `--release`. Run `muster track <mode> --multiplexer tmux --pane "tmux:<original-address>" --agent <kind> --reporter <agent-pid> --cwd "$(git rev-parse --show-toplevel)"`. Stop the move if it fails. If muster is absent, continue without tracking. On explicit return, resolve the main checkout from `git rev-parse --path-format=absolute --git-common-dir`, move there, and bind or release the main checkout according to its routing setting. A shell visit is not an explicit return.

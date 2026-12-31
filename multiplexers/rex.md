# Rex

Checked against Rex CLI 1.0.1. `multiplexers/rex.py` is the helper for every Rex call here; it never starts a Rex server, and nothing is typed into a terminal.

## Detect

When `$REX_BLOCK` is set, run `python3 <plugin>/multiplexers/rex.py detect <agent-kind> <agent-pid>`. The kind is `claude`, `codex`, `pi` or `omp`; as the PID pass the agent's own process, or for a Codex any process of its own tool's process chain, such as `$$` of the shell its shell tool runs. Keep the JSON it prints as this session's address. Pass each JSON argument in single quotes: in double quotes or bare, the shell removes the quotes inside it. When `$REX_BLOCK` is set and Rex is not proved, work in this session: a non-zero exit proves nothing, and do not try the next multiplexer of the list in `README.md`. A proven tmux pane still wins, because `README.md` tries tmux before Rex.

Detection needs the agent to be the block's own program. An agent typed into a shell block is not detected, and works in its session.

A claude, pi or omp dispatcher gets its return address from the `forge_return_address` tool (in Claude Code its full name is `mcp__forge__forge_return_address`). A codex dispatcher runs `python3 <plugin>/multiplexers/harness.py address codex` (exit 1 prints `address refused: <reason>`). With no return address, work in this session and tell the human why.

## Open work

### Checkout

The skill gives the path: its ordinary Git checkout of the new branch. Make it only after Detect passed and you hold the return address.

From a skill that is already in the track's worktree: use that checkout and make no other.

### Agent

Run, with each argument separate:

    python3 <plugin>/multiplexers/rex.py launch-worker '<dispatcher-address-json>' <dispatcher-kind> '<return-address-json>' <absolute-checkout> <worker-kind> <model-or-empty> <brief> --mode <mode>

`<mode>` is `ask`, `auto` or `yolo`, as **Claude at auto or yolo** in `README.md` says; the helper gives a Claude worker its prefix. The worker kinds are `claude`, `codex`, `pi` and `omp`. Resolve the model from the dev-loop file's mapping for that kind; pass an empty string for the agent's own default. The helper checks the dispatcher's address and return address again and starts the worker in a new session on the dispatcher's own Rex server. A Codex worker runs through `multiplexers/codex-start.sh`, with an app-server of its own (the start waits up to 35 s). A brief over 12,000 bytes goes in a file in the checkout, and the brief then tells the worker to read it. Do not retry a failed launch: its outcome may be uncertain, so tell the human the session the error names. Record the printed child address and kind for the skill's dispatch log.

## Return address

The brief holds the return address JSON and the absolute helper path. The child's last action on every exit path is `python3 <plugin>/multiplexers/harness.py report '<address-json>' "<the report line>"`. Exit 2 means the outcome is uncertain: tell the human and never send again. Exit 1 with `report not sent` means the line does not have the report's shape: nothing was sent, so correct the line and run the command again. Any other exit 1 means refused (a stale or replaced dispatcher): tell the human. Use the same address for the one permitted final update after `blocked`.

## Close

### A space you opened

After the skill's gates pass and a terminal report (a `blocked` report never authorizes close), run `python3 <plugin>/multiplexers/rex.py close '<child-address-json>' <child-kind>`, then the ordinary `git worktree remove` without force. After a restart of the Rex server the same command closes the worker's restored block, when it holds only an idle shell. If either refuses, preserve the work and tell the human.

### The space you are in

There is nothing to close in Rex: say so. Return to the main checkout, use the ordinary `git worktree remove` without force after the skill's gates pass, and tell the person they can close the terminal.

## One check

Run `python3 <plugin>/multiplexers/rex.py observe '<child-address-json>'` once. It prints `live` when the same worker is still there. A non-zero exit is not proof that the agent finished. Never send it input.

## Track

After moving into a worktree, resolve `../../hooks/tracking.sh` relative to this skill's `SKILL.md` to an absolute path. From the chosen checkout, run that absolute script path with bash. If muster is installed, use `--bind` when it succeeds, otherwise use `--release`. Run `muster track <mode> --multiplexer rex --pane 'rex:<the Detect address JSON>' --agent <your-agent-kind> --reporter <agent-pid> --cwd "$(git rev-parse --show-toplevel)"`. Use `claude`, `codex`, `pi`, or `omp` for your agent kind. If muster is absent, continue without binding. If the command fails, tell the person which checkout could not be bound or released and stop the move.

On explicit return, from the main checkout verify `git rev-parse --absolute-git-dir` equals `git rev-parse --path-format=absolute --git-common-dir`, then set `ROOT=$(git rev-parse --show-toplevel)`. If the check fails, stop and tell the person. Run the same reader from `"$ROOT"` and select `--bind` or `--release` as above, using `--cwd "$ROOT"`. If the command fails, tell the person why. A shell visit does not move the binding.

## A command for the person

Not proven live. There is no Link line: the person finishes the command in Rex, in the block labelled `<name>`. Every call passes `--autostart=false`, and the block id is kept and passed in full.

- **Start:** `rex --autostart=false run --keep-open --focus=false --label <name> -c <folder> --json -- sh -c 'trap : INT; <command>; echo "exit=$?"'`. The command is the new block's own program, and nothing is typed. The creation result holds the block id. The `trap` keeps the `exit=` line after ctrl+c.
- **Read:** `rex --autostart=false capture -b <block-id>`: the output, then `exit=<code>` at the end of a line. Without it the command still waits.
- **End:** `rex --autostart=false block close <block-id>`. Only this block.

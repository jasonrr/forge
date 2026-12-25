# ACP relay

## Detect

`[ -n "$MUSTER_RELAY" ]` after the terminal multiplexers. The relay has no window. Work in this session.

## Open work

### Checkout

The caller gives the path. Use the skill's own checkout step and move into the worktree in this session.

From a skill that is already in the track's worktree: use the existing checkout.

### Agent

Continue inline in this session.

## Return address

There is no dispatch address.

## Close

### A space you opened

There is no space to close.

### The space you are in

After moving back to the main checkout and doing the clearing line under **Track**, run `git -C "$ROOT" worktree remove "$WT"`. Use the skill's clean checkout and branch checks.

## One check

There is no dispatched agent to check.

## Track

After moving into the track's worktree, run `muster relay track "$MUSTER_RELAY" --cwd "$(git rev-parse --show-toplevel)"`. If the move is refused, tell the person which track the command could not bind and why.

On explicit return to the main checkout, run `common=$(git rev-parse --path-format=absolute --git-common-dir) && ROOT=$(dirname "$common") && muster relay track "$MUSTER_RELAY" --cwd "$ROOT"`. A shell visit alone does not move the binding.

## A command for the person

The relay has no terminal, so there is no Start line: the person runs the command by hand.

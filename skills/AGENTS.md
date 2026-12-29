# Skills: agent rules

Paths are from the repository root. The root `AGENTS.md` applies too.

## Multiplexers in a skill

`skills/*/SKILL.md` — the twelve skills. They hold no multiplexer's commands: each reads `multiplexers/README.md`. The Detect order, and the test that fails on a multiplexer command in a skill: `multiplexers/AGENTS.md`. Inside the desktop-app branch, `herdr-app status` failing (a connected machine with no Herdr window) means work in-session: no dispatch, no space close.

## Model names

In Codex, pi or omp a model name (`haiku`, `sonnet`, `opus`, `fable`) maps through the dev-loop file's `codex-models:`, `pi-models:` or `omp-models:` line (`<name>=<model>` separated by spaces); with none, the agent starts with its own default model.

## The track's worktree

/forge:start resolves issue numbers against the checkout's `origin` and stops on a foreign issue URL before checking or creating a worktree. Start that issue from a session opened in its own repository.

/forge:brainstorm and /forge:plan, started in the main checkout, first make the track's worktree at `.claude/worktrees/<slug>` and move the session into it in the same conversation (`## Where you are` in each; design `docs/decisions/2026-12-06-worktree-from-the-start.md`), and plan's Dispatch moves it back to the main checkout once the build agent has started, so that agent is the only one on the track, unless the work is known to be Sandboxed.

A session already in a linked worktree works in place, except when the engine's run of that worktree is on another branch, or the branch's pull request is merged with no commit since: the track is finished, and brainstorm, plan, debug and start then make a new worktree as if started in the main checkout (the engine keeps one run for a worktree, so a second branch there shows on no Home row).

/forge:debug makes the same worktree later: before the first change it means to keep, not at the start (`## Before the first change`; design `docs/decisions/2026-12-06-debug-worktree-before-the-fix.md`).

A design's mockup folder (`docs/decisions/<design-stem>-mockup/`) moves and is committed with the design in every skill, and a command that looks for the design lists only files directly in `docs/decisions`.

What the `## Track` heading of a multiplexer file does: `multiplexers/AGENTS.md`.

## Shared files

Shared files: `bash hooks/standards.test.sh`. Each `skills/*/standard.md` and `skills/*/review-standard.md`, and the three files of `skills/coordinate/`, is a copy of a file under `engine/` (`docs/decisions/2026-11-29-symlink-proof.md` says `copy`). Edit the source under `engine/`, then copy it again; this test fails until it is.

The report reader and its guidance come from `engine/muster/report.py` and `engine/muster/report.md`. Copy them to `scripts/report.py` and `skills/report/standard.md` after editing. Keep the reader standalone for Python 3.9+.

## Does a step still help?

`bash scripts/eval.sh` runs past tasks with a loop step on or off. Only when a person asks: `evals/AGENTS.md`.

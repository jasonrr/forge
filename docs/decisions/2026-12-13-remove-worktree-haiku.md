# The agent that removes a worktree runs on haiku

> Superseded in part (2026-12-23): Home runs the two git commands itself and starts no agent (#915). The model names of the ▾ menus stay.

## Problem

"Remove worktree" on a merged track's row sometimes starts an agent. Native Home does so when the worktree has changes or no space; web Home always does. The agent runs two git commands (`removeTask` in `herdr/mods/forge/model.js`), but it starts with its own default model, which is usually the most expensive one.

## Chosen approach

1. The "remove" step that `nextStep` makes in `model.js` carries `model: "haiku"`. Both Homes pass it to the loader core's `openAgent` (`load.js`), together with the path of `hooks/dev-loop.sh`, which each already has.
2. The meaning of "haiku" is the skills' rule (`docs/decisions/2026-12-02-agent-models.md`):
   - `claude`: `--model haiku`.
   - `codex`, `pi`, `omp`: the model that the repository's `<kind>-models:` line gives `haiku`. `openAgent` reads the file through `hooks/dev-loop.sh` on the machine where the repository is, as `devLoop` does, and only for these three kinds.
   - No line, no `haiku` entry, a failed read, or any other kind of agent: no model is passed, and the agent starts as it does today. A failed read never stops the removal.
3. A pure function in `model.js` puts the model in the agent's command line. It takes out a model the command already names (`-m`, `--model`, and pi's and omp's `--provider`) and adds `--model <model>`. Codex refuses `--model` given twice (checked 2026-12-13), and web Home's pi command already names a provider and a model. A command that starts another program first (`ollama launch claude`) is the person's own and stays as it is.
4. Choice: which agent starts does not change. It is the track's agent, else the most-picked installed one.
5. Tests: the command line for each kind, with and without a line and with a model already there (`model.test.js`); `openAgent` with a model, and with a read that fails (`load.test.js`); the removal from web Home (`home/start.test.js`) and from native Home. Every other start keeps its command line.

This replaces one line of `2026-12-02-agent-models.md`, "Home passes no model for any agent", for this one step only.

Followed: `2026-11-28-agent-picker.md` (no agent menu on Remove worktree) and `2026-12-03-one-dev-loop-reader.md`.

## Cut and why

- A setting for the removal model: nobody asked to change it, and the `<kind>-models:` line already decides what haiku means.
- A cheaper model for Pause or other starts: not asked.
- Removal with no agent: a worktree with changes needs a reader that can say why git refused. A separate design if wanted.

## Open questions

None.

## Deviations

- T1 commit 0526cddd — deviation: the task's own review is the branch review, because the branch has one task and both would read the same diff — not fixed: none
- review commit 1a5b2663 — deviation: `withModel` changes only a command that starts claude, codex, pi or omp itself; the plan changed a wrapper command too, and could break it — not fixed: none

# The engine takes the draft it was handed

## Problem

A hand-off starts from a plan or design that is an untracked file in the main checkout. `muster launch` copies it into the run's folder, and the run commits it to its branch much later. The file left in the main checkout would block the pull that brings the merged one back, so something must remove it. Today that is the caller: four skills and coordinate run a shell line after the launch, and Home sweeps on its refresh (#269). Each has to work out, from outside, when removing is safe, and each fix found new edges (#128, #129, #252, #270, #271).

## Chosen approach

The engine removes the draft, because it already holds the copy. `engine/muster/adhoc.py` gets one function, called in two places: at the end of a successful `launch_run`, and at the end of a successful `recover` of a pipeline run. For each of `run["plan"]` and `run["design"]` in `run["clone"]`, it deletes the file when all of these hold:

- Its text equals the run folder's copy (`plan.md`, `design.md`), both read as text, so line endings do not count.
- git does not track it (`git ls-files --error-unmatch` fails).
- git does not ignore it (`git check-ignore` fails).

Anything else stays, with no message. A file that cannot be read or removed is written to the log and never fails the launch. A launch that failed removes nothing: the draft goes when `muster recover` works. There is no early commit: the branch gets its commits when it does today.

**When a run is stopped** before it has a pull request, the only copy is in the run's folder. The card that `pipeline.halt` blocks ("The pipeline was stopped by …") then also says where: `The design is saved in <run folder>/design.md.` (and the plan, when there is one). Cleanup keeps run folders.

**Removed:**

- Home: `SWEEP_SCRIPT`, `sweepDrafts`, `HANDED`, `openHanded`, `handing`, and their tests. `handOff` launches, opens the track pane and closes the dialog. Home then writes nothing to a repository.
- Skills: the `jq … rm` line and the bullet that explains it, in start, brainstorm, plan and debug, and the same text in `engine/skills/coordinate/SKILL.md` (then copy it to `skills/coordinate/`).
- `AGENTS.md`: the sentence on Home's sweep. `docs/muster/reference.md` says what launch removes.

Tests (`engine/tests`): an unchanged draft goes; an edited, tracked or ignored one stays; a failed launch keeps it and recover then removes it; the stop text names the copy only with no pull request.

Closes #270 and #271. Followed: `2026-11-29-forge-muster-merge.md` point 3, whose "the caller deletes exactly those paths" this replaces.

## Cut and why

- **Committing the draft at launch:** the run folder already keeps it safe, and it would change the order the plan commit and task 1's base depend on.
- **Remembering a hand-off whose dialog was closed:** it only opened a track pane, which Home's row opens with one click.
- **Support for an older engine with newer skills:** the draft stays in the checkout until the engine is updated. Nothing is lost.

## Open questions

None.

## Deviations

- one commit, no plan file: the code was complete once its approach had been checked — deviation: one `git ls-files --others --exclude-standard` answers "neither tracked nor ignored", so a failed git keeps the draft — parked: none
- review — deviation: a run that ends with every task skipped and no pull request also names the saved copy — parked: https://github.com/jasonrr/forge/issues/278

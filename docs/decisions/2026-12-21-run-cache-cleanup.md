# A retired run keeps no temp folders

Issue: #846.

## Problem

The muster data folder grows without limit. On the human's machine `~/.muster/data` is 27 GB with 4.8 million files; `runs/` holds nearly all of them, for 278 runs. A scan of the folder takes minutes.

Cause: a Sandboxed run's roles write their temp files into the run's own folder. `TMPDIR` is `<run>/cache/tmp` (`muster/sandbox.py` `env`, `muster/adhoc.py` `role_env`, and the pairs in `codex.py`, `pi.py`, `omp.py`), tool caches are under `<run>/cache` (`XDG_CACHE_HOME`, `npm_config_cache`, `uv`), and the tests a role runs leave their folders there (one run: 111,694 files in `cache/pytest-of-root`). `<run>/scratch` holds the review findings files and whatever the agent put there (up to 19,000 files in one run). Cleanup removes a run's worktree and retires the run, and nothing ever removes `cache` or `scratch`: no code in `muster/cleanup.py`, `muster/runs.py` or `muster/stopping.py` names them. Measured 2026-12-21: 66 run folders hold a `cache` of 2,000 files or more, and every one of them is retired (`run.json` `"retired": {"archived": true}`) with its worktree gone.

Followed: `engine/AGENTS.md`, the top comment of `muster/cleanup.py` (when a worktree is removed, and that work is preserved in a bundle first), `docs/review-lenses.md` (channel-safety: cleanup loses no work).

## Chosen approach

One rule: **a retired run has no temp folders.** The human chose its three parts (2026-12-21):

1. **When:** as soon as the run's retirement is complete, with no waiting time. That means two things together, both checked before the run's launch lock and again under it: `cleanup.retirement_complete(run_card)` is true (`run.json` `retired.archived` is true), and the worktree that the run's record names is gone from disk. Retirement alone is not enough (found by the plan's review): `settle` retires every run whose state is `gone` with no look at its worktree, so an archived or stopped run is retired while its worktree, and maybe its agent, still live. A run whose record names no worktree is never swept.
2. **What:** `<run>/cache` goes whole. In `<run>/scratch`, the entries directly in it whose name starts with `findings` stay (`findings*.json`, `findings*.probe.md`: why a review said what it said). Every other entry goes. A `--role debugger` run (`run.json` `role` is `debugger`) keeps its whole `scratch`: its result (`root-cause.md`, `repro.sh`) is there, the human is told to read it there, and the script may need the files beside it (a refinement found while planning). Nothing else in the run folder is touched: `run.json`, `findings.jsonl`, `outbox/`, `inbox-N`, `outbox-N`, `sessions`, the settings files and the activity records stay.
3. **Old runs:** no command and no migration. The rule is by state, not by event, so the first cleanup pass after the release removes the folders of the runs that are retired already.

**Where.** A new step in `muster/cleanup.py`, run in each cleanup pass after `settle` (which retires runs), over every run folder with a `run.json` whose retirement is complete, Sandboxed or Full access alike (`track.end` and `muster archive` set the same mark). For each run that still has a `cache` folder or a `scratch` entry to remove:

- It holds the run's launch lock (`run_card_lock`), as `settle` does, and checks `retirement_complete` again under it.
- It takes no last events from `<run>/cache/events`. `runs.flush` takes them each minute while the run lives (`events.drain`), and an event of a run that is archived moves nothing; calling the reader on a retired run could raise a new problem on a run that is gone.
- Everything in the two folders was written by a walled agent, so it is hostile. The removal opens the run folder (which no role can write) and works by descriptor (`dir_fd`), so no path is resolved a second time and a folder swapped for a link is never followed. A `cache` or `scratch` that is itself a link is unlinked. A folder a tool left unreadable or read-only is made the owner's first, so it does not fail every pass.
- A failure (a file that cannot be removed) is said in the pass's log as the other steps say theirs, the rest of the run's folder is left, the pass goes on with the next run and tries this one again next time. It never fails or blocks another step of cleanup.
- A dry pass (`dry`) removes nothing and says, per run, what it would remove.
- A run with nothing left to remove costs one check and says nothing, so the pass stays quiet every five minutes.

**Tests** (`engine/tests/test_cleanup.py`, in the style of `test_a_done_run_whose_worktree_is_gone_is_retired_once`): a retired run loses `cache` and keeps `findings*` in `scratch`, `run.json` and `findings.jsonl`; a run that is not retired, or retired but not archived, keeps both folders; a `cache` that is a link to a folder outside the run is unlinked and the outside folder keeps its files; a link inside `cache` to an outside file leaves that file; a dry pass removes nothing; a second pass does nothing; a failure on one run does not stop the next. `docs/muster/reference.md` gets one sentence where it describes a run's `scratch` and cache folders.

## Cut and why

- **A waiting time after retirement** (the human chose none): nothing reads the folders after retirement.
- **A command for the old folders** (the human chose the automatic pass).
- **Limiting growth while a run is live** (a three-day run held 200,000 files). It is another problem: the files are in use, and a live run's `TMPDIR` cannot be emptied under it. Not built.
- **A cap on how many runs one pass sweeps.** The first pass removes about 4.8 million files and may take some minutes; later passes remove one run's worth. See the open question.

## Open questions

None. Answered while planning: `muster cleanup` is started by cron or launchd each five minutes and takes a non-blocking lock (`cleanup.cleanup`), so a pass that starts while the long first pass runs returns at once and nothing is cut off. No cap.

## Deviations

- T1 commit 85fbadd4, f297b8f5 — deviation: "gone from disk" is the existing `gone()` (the parent folder must be there), not `os.path.lexists`, so an unmounted disk or an unreadable parent keeps the folders; a `scratch` that is a file is removed, not an error in every pass; a tree deeper than the open-file limit is kept and said in each pass (a comment in `_clear` names the limit) — not fixed: none
- review commit 4424f4a1 — deviation: none in behaviour, a retired word in a comment replaced — not fixed: none. Accepted as designed: a file with the macOS lock flag (`uchg`) keeps the run's folders, and each pass says which folder; a dry pass that would retire a run says that and not also the sweep

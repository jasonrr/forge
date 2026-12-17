Decision: copy

# Whether a harness reads a symlink inside a skill folder

Phase 3 of the forge and muster merge shares files between `skills/<name>/` and `engine/`. The plan allowed a link only when all four harnesses were proven, through a real install, to read a linked file and a linked `SKILL.md`. No harness was probed: a probe replaces the installed forge plugin on a machine where sessions are running on it. The plan says `copy` is always safe, so the shared files are regular copies, and `hooks/standards.test.sh` holds each copy equal to its source under `engine/`.

| Harness | Result |
|---|---|
| Claude Code 2.1.332 | not checked |
| Codex 0.171.0 | not checked |
| pi 1.7.0 | not checked |
| omp 19.3.0 | not checked |

Keep the copies even when a harness can read symlinks. omp 19.7.1 rewrites tracked links to absolute paths in its temporary install directory, then removes that directory. `hooks/standards.test.sh` requires regular files so the installed copies stay readable and `forge update` can still refuse a dirty cache.

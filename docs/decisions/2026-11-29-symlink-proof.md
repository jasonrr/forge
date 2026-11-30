Decision: copy

# Whether a harness reads a symlink inside a skill folder

Phase 3 of the forge and muster merge shares files between `skills/<name>/` and `engine/`. The plan allowed a link only when all four harnesses were proven, through a real install, to read a linked file and a linked `SKILL.md`. No harness was probed: a probe replaces the installed forge plugin on a machine where sessions are running on it. The plan says `copy` is always safe, so the shared files are regular copies, and `hooks/standards.test.sh` holds each copy equal to its source under `engine/`.

| Harness | Result |
|---|---|
| Claude Code 2.1.332 | not checked |
| Codex 0.171.0 | not checked |
| pi 1.7.0 | not checked |
| omp 19.3.0 | not checked |

To move to links later: run the probe in the phase 3 plan's task 1, change line 1 to `Decision: link`, and replace each copy with a link. The test passes either way.

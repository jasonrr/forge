# Brief: drive the forge and muster merge

You are the driver for a multi-phase build. Jason talks to you directly in this terminal. You coordinate. For phases that can be handed off, you hand them to muster and do not write the code yourself.

## Read first
All in `~/.herdr/worktrees/forge/feat-forge-muster-merge/docs/` (branch `feat/forge-muster-merge`, draft pull request jasonrr/forge#79, docs only):
- `decisions/2026-11-29-forge-muster-merge.md`: the design. Jason has approved it.
- `plans/2026-11-29-forge-muster-merge.md`: the roadmap. Order, dependencies, rules for every phase, what the human does.
- `plans/2026-11-29-forge-muster-merge-p<N>-….md`: one plan per phase.

## State on this machine (checked 2026-11-29)
- `~/Code/forge` is on `main`, up to date.
- Standalone `muster` (files backend) is installed and current: `muster launch` has `--plan`, `--design`, `--role`, `--verify`, `--agent`. `srt`, `gh` (logged in as jasonrr) and `claude` are present. Leave the Hermes plugin for profile `bean` alone.
- A1 (hermes-muster#112, agent kinds) has merged. hermes-muster#82 is still open. hermes-muster#120 (Codex roles) is an open draft: the roadmap expects that work in forge after the cutover, so raise it with Jason before phase 1b.
- muster has one unrelated blocked card, `t_90cdd7cf`. Do not touch it.

## What to do
1. **Phase 1** (`…-p1-one-repo.md`): do it yourself, with Jason, following `/forge:build` on branch `chore/import-muster`. It needs `gh` and the network and cannot be handed off. Merge with `gh pr merge --merge`, never squash: the plan says why. Stop and ask Jason before merging.
2. **Phase 1b** (`…-p1b-cutover.md`): it has a human gate. Do not start until Jason says go in this terminal.
3. **Phase 2 onward**: hand each phase off with `muster launch --cwd ~/Code/forge --branch <the plan's branch> --title "<title>" --plan <absolute path to the plan>`. Check `muster launch --help` and `~/Code/hermes-muster/docs/` for the exact contract first. Then watch with `muster decisions list`, review the finished build as the coordinator (`muster recommend …`), and bring Jason the merge decision. The roadmap says which tasks and phases are done together instead (phase 4, and tasks 1 and 7 of phase 3).
4. After each phase merges, run its "Live run" section with Jason and record deviations in the design file's Deviations section.

The point of handing off is to exercise muster on real work. When muster does something wrong or awkward, write it down in `docs/plans/muster-findings.md` on the docs branch (what happened, the command, what you expected) and tell Jason. Do not work around muster silently.

## Rules
- The plans were written against code read on 2026-11-29 and carry `[UNVERIFIED]` items, each with a check-first step. Do the check before the step.
- One phase at a time unless the roadmap says two can run together. Every phase ends with its live run before the next starts.
- Never merge, close a pull request, delete a repo or change the Hermes install without Jason's yes.
- No AI attribution in commits or pull requests: no `Co-Authored-By`, no "Generated with", no session URL.
- Words Jason reads are plain: "work on it together", "hand it off", "shut in". 

Start by reading the roadmap and the phase 1 plan, then tell Jason in a few lines what phase 1 will do and ask for his go.

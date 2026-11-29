# Plan: Forge and muster as one product (roadmap)

Design: `docs/decisions/2026-11-29-forge-muster-merge.md`.

This file is the order of work. It is not itself a buildable plan. Each phase is one branch and one pull request,
and has its own plan file beside this one, in forge's format. The task lists live in those files only.

The design has two ways to work: together (an agent in your conversation, reading forge's skills) and handed off
(muster runs it, shut in, step by step). Each plan below can be built either way, except where "Rules" says
otherwise.

| Phase | Plan file (`2026-11-29-forge-muster-merge-…`) | Branch | Depends on |
|---|---|---|---|
| A1 | none here: `hermes-muster#112`, kinds and plain runs (its plan is on that branch) | `feat/agent-kinds` | nothing |
| 1 | `p1-one-repo.md` | `chore/import-muster` | nothing |
| 1b | `p1b-cutover.md` | `chore/muster-cutover` | 1; `hermes-muster` has nothing open (`#112` and `#82` merged or closed); the human's go |
| 2 | `p2-contract.md` | `feat/loop-contract` | 1b |
| A2 | not written yet: Codex roles and model tiers, from `docs/decisions/2026-11-29-agent-kinds.md` | `feat/codex-roles` | 1b, and A1's live run |
| A3 | not written yet: pi and omp roles, from the same design | `feat/pi-omp-roles` | A2's live run |
| 3 | `p3-skills-on-engine.md` | `feat/skills-on-engine` | 2 |
| 4 | `p4-home.md` | `feat/home-muster` | 2 |
| 7 | `p7-issues-and-bugs.md` | `feat/handoff-issues-bugs` | 3, and 4 for its Home task (task 7) |
| 9 | `p9-merge-release-live.md` | `feat/merge-release-live` | 7 (the bug flow and its quoting), and 4 for its Home task (task 7) |
| 5 | `p5-surfaces.md` | `feat/surfaces` | 3 |
| 6 | `p6-standalone-slack.md` | `feat/muster-serve` | 5, **and the human's separate yes** |
| 8 | `p8-retire-builder.md` | `chore/retire-builder` | 7, A2 and A3, each with its live run |

```
 A1 agent kinds, plain runs (hermes-muster#112) ──┐
 1 import ────────────────────────────────────────┴─ 1b cutover ──┬── 2 contract ──┬── 3 rules and skills ──┬── 7 issues and bugs ──┬── 9 merge, release, live check (its Home task also needs 4)
                                                                  │                │                        └── 5 surfaces ── 6 Slack without Hermes (gated)
                                                                  │                └── 4 Home                                       │
                                                                  └── A2 Codex roles, tiers ── A3 pi and omp roles ─────────────────┴── 8 retire the old builder
```

- Phase 1 can start today. It edits nothing under `engine/`.
- Phases 3 and 4 touch disjoint files (`skills/`, `hooks/`, `engine/prompts/`, `engine/skills/`,
  `engine/__init__.py` against `herdr/mods/forge/`) and can be built at the same time. So can 7 and 5, once 4
  has merged: phase 7's last task draws the "design needed" row in Home.
- Phases are numbered in the order they were planned, not the order they run: 7 comes before 5 and 6 can, and
  9 can start as soon as 7 and 4 have merged.
- **Phases 8 and 9 do not block each other.** Phase 9 needs nothing phase 8 does, and phase 8's gate does not
  name phase 9. Both edit `engine/muster/decisions.py`, `status.py`, `progress.py` and the status fixtures.
  Phase 9 adds code there (`recommend`, `_merge`, `merged`, one state branch, one run key). Phase 8 deletes
  code and rewrites words. The safe order is 9, then 8: phase 8 waits for A2 and A3 anyway, its deletions name
  functions phase 9 does not touch, and its word test then covers phase 9's strings. If 8 merges first, phase 9
  is reviewed again before dispatch: two strings its steps quote have changed (the merge hint ends "Nothing is
  deployed.", and "the builder" reads "the agent"), and issue runs have no `launch.json` any more. Whichever
  merges second rebases and runs its whole Verify again.
- **A2 and A3 have no plan file on purpose.** The agent-kinds design plans each pull request after the one before
  has had its live run. `/forge:plan` writes each from that design when its turn comes. A2 carries one change
  from this design: `model_tiers` keyed by kind. Until they land, handing off is Claude Code only.

## Rules for every phase

- **The no-muster invariant.** After every phase, on a machine with no `muster` on PATH, forge's own tests pass
  and every skill and Home view behaves as before the phase. Each plan has a "No-muster check" section. The one
  intended exception is in phase 2: the unified lens list and finding shape change the skills everywhere.
- **Words.** Anything a person reads says "work on it together", "hand it off", "shut in" or "locked in". The
  words "ad hoc", "supervised" and "walled" appear in no skill, prompt, Home label, chat card or manual page.
  Code and command names keep their names.
- **Each phase ends with a live run** on a throwaway repository from a separate `MUSTER_HOME`, recorded in the
  design's Deviations section. A phase whose live run has not happened is not done.
- **One design for every phase.** The design is committed with phase 1. In later phases the branch adds no
  design, so the build and review-branch skills would not find one: each phase's brief names
  `docs/decisions/2026-11-29-forge-muster-merge.md` as the file that takes its Deviations bullets.
- **The old builder is left alone until phase 8.** No phase before it edits `engine/prompts/builder-workflow.md`,
  the issue or ad-hoc brief prompts, or what plain `muster launch --brief` does. No phase offers it to a person.
- **A2 and A3 each add their kind to `ROLE_KINDS`** in `herdr/mods/forge/model.js` once phase 4 has merged, or
  Home does not offer a hand-off for that kind. Once phase 7 has merged they also add it to `roles.KINDS` in
  `engine/muster/roles.py`, or a labelled issue for that kind gets a blocked card.
- **Phases 1, 1b and 4 are built together with an agent, not handed off.** 1 and 1b need `gh` and the network.
  Phase 4 is proven in the live Herdr app.
- **Phase 3: tasks 1 and 7 are done together.** They need a person and the network (harness installs, the live
  run). Tasks 2 to 6 can be handed off.
- **Both backends on one machine.** Home starts new work on the files backend, because that is where it can
  answer. A session's skill asks which one.
- **Phase 9: tasks 1 to 6, 8 and 9 can be handed off. Task 7 is done together.** It is proven in the live
  Herdr app, as phase 4 is. Its live run needs a person, the network and a throwaway GitHub repository with a
  real Actions workflow.
- **Merge method.** Phases 1 and 1b, and every sync pull request, are merged with `gh pr merge --merge`, never
  squashed and never with muster's Merge button: a squash destroys the imported history. Every other phase is
  squashed as usual.
- **Engine tests** run as `bash scripts/test-engine.sh <pytest args>` (phase 1 adds it). On a machine whose
  Hermes has no pytest, set `HERMES_PYTHON` to an interpreter that has it.
- **The engine's rules still apply inside `engine/`:** `engine/AGENTS.md` (Hermes is one host; private Hermes
  names only in `hermes_private.py`; the two ledgers pass one contract test). Phase 6 alone changes that rule.
- **`[UNVERIFIED]` items.** Each plan marks what its author could not check and puts a verifying step first in
  the task that depends on it. A task whose check fails stops and asks; it does not guess.
- **Each plan is reviewed again before dispatch** (the plan skill's two reviewers) when an earlier phase's
  Deviations changed an interface it consumes. The shared interfaces are: the status JSON, the launch JSON's
  `plan` and `design` paths, `engine/tests/contract/` fixtures including `agents.json`, `muster plan check`,
  the standards files, `engine/skills/coordinate`, `--bug` and `--issue`, the channel host list, and phase 9's
  `release` key on a run and on a request with its five state values.
- **Version:** every phase but 1 is a `minor` release (a changed config, brief or review contract, a new skill
  or command); phase 1 is `patch`.

## What each phase delivers

| Phase | Exit |
|---|---|
| A1 | The old builder runs on Codex, pi and omp beside Claude Code; `muster launch --agent` |
| A2 | Codex roles, so Codex work can be handed off; `model_tiers`, keyed by kind |
| A3 | pi and omp roles |
| 1 | `engine/` is muster with its history; a sync script; `scripts/test-engine.sh` in `publish.sh`; standalone and Hermes installs from the new place proven in scratch homes; nothing behaves differently |
| 1b | Last sync; one set of records and `docs/muster/`; one version; the old repository points here and is archived; installs on mbp-dev moved |
| 2 | Every shared format has a fixture read by a Python test and a Node test; `muster status --json`, `muster plan check`, `"api": 1`; the checklist, lens, plan-carry, plan-removal, Deviations and branch-type drifts are closed |
| 3 | One copy of each rule in `engine/prompts/standards/`; `coordinate` ships with the plugin and with Hermes; the brainstorm, plan, debug and start skills can hand work off, in the design's words |
| 4 | Home shows handed-off work and open requests beside tracks, answers requests on the files backend, and starts work either way |
| 7 | A bug can be handed off (`--bug`); a labelled bug or feature issue takes a handed-off route; issue text reaches shut-in roles as quoted data |
| 9 | A repo can set rules so work merges by itself, is released to its deploy branch and is checked live. A release asks per change and keeps one standing request for held work. A failed release goes to a debugger and comes back as Roll back, Fix it or Leave it. A repo that sets no rule behaves as before |
| 5 | `docs/surfaces.md`; the OpenMausBot skill pack; the channel host list with its test; Hermes set up from the new path; the design's open questions 2 and 3 confirmed on mbp-dev |
| 6 | `muster serve`: Slack cards, taps, typed replies, the status message and notices with no Hermes |
| 8 | The old builder, its prompts and plain `--brief` are gone; every run muster starts is shut in; `muster recommend-design` and the permission answers go with it; no card, status line or manual page uses a retired word |

## What the human does

- Approve the design.
- Accept or refuse, once, that shut-in Codex, pi and omp roles hold a model credential (design point 9).
- Phase 1 and 1b pull requests: merge with a merge commit; accept or refuse the kept `Claude-Session:` trailers.
- Phase 1b: say go, archive `hermes-muster`, reinstall on mbp-dev.
- Phase 3, task 1: run the per-harness symlink check where a harness needs a human at the keyboard.
- Phase 5: the checks on mbp-dev that need OpenMausBot running.
- Phase 6: approve or refuse the trade-off before anything is built, by writing the approval date into that
  plan's gate block.
- Phase 8: say go. It removes a way of working that exists today.
- Phase 9: nothing more to approve (design point 11 is approved). Make the throwaway repository with its
  deploy workflow, and do the live run's step 0 on it before task 3 is dispatched. Set the rules for the repos
  that should use them. In the live run, tap Release now, Hold for later and Roll back yourself.
- Every phase: the live run's decisions, and the merge.

## What done means for the whole program

- A person can start the same task together with an agent, or hand it off, from a session, from Home, from Slack
  through Hermes, or from an OpenMausBot bot, with Claude Code, Codex, pi or omp, and the pull request,
  checklist and findings look the same.
- Every run muster starts is shut in.
- A repo that sets its rules has work merged, released and checked live without the human, and a failed
  release comes back as one request. A repo that sets none behaves as it does today.
- There is one copy of the design, review, plan, implementer and debug rules.
- `hermes-muster` is archived and points here.
- On a machine with no muster, forge is unchanged, apart from the lens list and finding shape of phase 2.

# Glossary renames: the code and the text use the glossary's words

## Problem

`GLOSSARY.md` (merged in #305) gives each of the project's words one meaning and lists the words to avoid. The docs, the skills, Home and the engine still use the avoided words. People and agents read the code, so an old name in the code comes back in every new text and new name. Two cases are worse than a synonym: in the engine, `ledger.py` is the files backend while the variable `ledger` (about 650 uses) is the id of a run card, and the build skill calls the pull request checklist "the ledger". Forge has no other users (0 stars, forks and watchers on 4 December 2026), so old names need not keep working.

## Chosen approach

Rename in text and in code, one word for each pull request, each with its own plan written after the one before it is merged (the engine changes every day, so a plan written early goes stale). Each pull request is a mechanical rename with no change in behaviour; the existing suites are the check.

Clean break: a name that is typed or saved is renamed too, and the old name stops working. A pull request that renames a saved name carries one script under `scripts/` that rewrites the saved files on a machine (dev-loop files, `~/.muster/config.toml`, the engine's data folder), and says in its body when to run it. A pull request that renames a field of `status --json` raises the surface API number and changes Home and the contract fixtures in `engine/tests/contract/` in the same pull request.

The guard: `hooks/glossary.test.sh`, one list of retired words, grows by one word in each pull request and fails when the word is found in code or text. It skips `docs/decisions/`, `docs/learnings.md`, `engine/docs/plans/`, `docs/plans/` and the `_Avoid_` lines of `GLOSSARY.md`. CI runs it and `AGENTS.md` lists it. It follows the retired-words tests in `herdr/mods/forge/model.test.js` and `herdr/mods/forge/contract.test.js`. Those two stay where they are until their words (ad hoc, supervised, walled, grade) get a step of their own: the engine still uses them.

Order, cheapest first, with the names that people type or save:

1. shelve → pause. `/forge:shelve` → `/forge:pause`; the issue label `shelved` → `paused`; the issue title `Shelved: <slug>` → `Paused: <slug>`. This pull request also adds the guard, and corrects the glossary: "board" is the right word for the Hermes kanban board and stays in the code; it is wrong only as a word for a backend.
2. level → mode. `decide:` → `mode:`; `--decide` → `--mode`. The values ask, auto and yolo stay.
3. parked page → hidden page (show: the `parks` command → `hidden`, and its saved files).
4. model word, tier → model name. `model_tiers` → `model_names`. The `<kind>-models:` lines stay.
5. hand off → start a run. `--hand-off` → `--sandboxed`; `build-with: together | handed-off` → `build-with: full-access | sandboxed`.
6. builder → coder, for what phase 8 of `2026-11-29-forge-muster-merge.md` does not delete. `builder-model:` → `build-model:` (it is the model of a Full access build session, which is not the coder role).
7. host → multiplexer in the engine. `engine/muster/hosts/` → `engine/muster/multiplexers/`; the `host` field of status and of saved launch records → `multiplexer`.
8. ledger. `engine/muster/ledger.py` → `files_backend.py`; the variable, the saved request field and the status field `ledger` → `run_card`; `<data dir>/ledger/` → `<data dir>/cards/`. After this the only ledger is the build checklist.
9. A last sweep of text: "Release card" → "Release request", "ledger card" → "run card", Home's lane names in `README.md`, and what the guard still finds.

Followed: `2026-12-03-one-dev-loop-reader.md` (`hooks/dev-loop.sh` stays the one reader, so a renamed setting changes there and in its callers), `2026-11-29-symlink-proof.md` (edit the source under `engine/`, copy it again, `bash hooks/standards.test.sh`), `2026-12-02-multiplexer-adapters.md`, and `docs/surfaces.md` (surface API 1, another number is refused).

## Cut and why

- Old names that keep working beside the new ones: no user needs them, and they keep the old words in the code.
- A table that maps code names to glossary words: it is a second vocabulary.
- Edits to `docs/decisions/`, `docs/learnings.md` and the archived plans: they are records of the past.
- Renames inside the old builder's path: phase 8 deletes it.
- "board" in the engine: it names Hermes's own kanban board.
- Activation: the glossary dropped the word, but the feature exists. Removing it is a change in behaviour and needs its own design.
- "review" and "kind" with no subject: too common a word for a mechanical test; left to review.

## Open questions

- None that blocks the first pull request. Each later plan confirms its typed and saved names against the code at that time.

## Deviations
- T1 commit efbc855 — deviation: none — not fixed: none
- T2 commit 67dd38c — deviation: none — not fixed: none
- T3 commit 1538448 — deviation: none — not fixed: none
- T1 commit 385af5b — deviation: none — not fixed: none
- T2 commit b6a6f60 — deviation: also reworded "module-level" in engine/muster/config.py (the guard catches it) — not fixed: none
- T3 commit f87eab0 — deviation: none — not fixed: none
- T4 commit 5a8aad1 — deviation: none — not fixed: none
- review commit 67c00c7 — deviation: the skills check `grep -qw -- --mode` (whole word: `--mode` also matched an old muster's `--model`); decide-to-mode.sh follows a symlinked dev-loop file, keeps an existing .bak, refuses a missing repository path (exit 2), skips an unparsable run.json, and also rewrites Hermes profiles; skills/build says "The mode is the `mode` setting." — not fixed: none
- review commit e3490f3 — deviation: decide-to-mode.sh stops on a failed write and skips a run.json that is not an object — not fixed: none
- T1 commit 3e1ca6e, 1a629e0 — deviation: test regexes `terminal\.park` became `terminal.park` (unescaped dot) so the guard's `(^|[^l])\.park` pattern lets them pass; past-tense "hid" fixed after review — not fixed: none
- T2 commit 5f50af6 — deviation: none — not fixed: none
- T3 commit 23ba7f7 — deviation: skills/build "a finding you had to park" became "a finding you had to leave not fixed" (not named in the plan, same rule) — not fixed: none
- review commit 735571e — deviation: scripts/renames/parked.sh also rewrites named Hermes profiles' runs, skips a pipeline.json it cannot read, and skips a show record whose new name is taken — not fixed: https://github.com/jasonrr/forge/issues/311 https://github.com/jasonrr/forge/issues/312
- step 4 T1 commit 5efeb5a, 60524b2 — deviation: the "same name twice" error now says the plan's words (the first commit said "names a name twice") — not fixed: none
- step 4 T2 commit 47b5411 — deviation: none — not fixed: none
- T1 commit d001c69 — deviation: engine/tests/test_prompts.py no longer bans the word "sandboxed" in standards and role prompts, since GLOSSARY.md makes Sandboxed a project word and the plan puts "in a sandboxed run" in plan-format.md — not fixed: none
- T2 commit 63ffe96 — deviation: none — not fixed: none
- T3 commit e25a5e7 — deviation: the test of the old line build-with: together splits the string as "build-with: to" + "gether", since the guard still saw the plan's split — not fixed: none
- review commit 041c603 — deviation: the rename script also rewrites a dev-loop line with Windows line ends, and leaves a card folder alone when it holds both handed.json and started.json — not fixed: https://github.com/jasonrr/forge/issues/318
- T1 commit 8e259eb (fix c05f8d6) — deviation: none — not fixed: none
- T2 commit 96affc4 — deviation: gateway.py is unchanged (every hit is old-builder-only); sendback.DELIVERED keeps "builder" because it is a saved outcome compared through SENT; docs/muster/architecture.md says "The old builder also runs" — not fixed: https://github.com/jasonrr/forge/issues/320
- step 7 T1 commit ec5dd31 (fix f55ba5a) — deviation: test_gateway's "gateway host" (a channel's host) was renamed by mistake and put back; leftover "host" words in test names and comments of test_runs.py, runs.py, launcher.py and decisions.py go to T2 — not fixed: none
- step 7 T2 commit a2f37f7 — deviation: also renamed the T1 leftovers (test names, comments, the log text "multiplexer check", "the multiplexer cannot show"); engine/tests/contract/agents.json's "api" became 2 too (test_contract pins it to core.API); docs/muster/setup.md "the herdr TUI host starts" became "the herdr TUI starts" — not fixed: none
- step 7 review commit 9475cdd — deviation: host.sh also migrates runs/*/pipeline.json (sessions, orchestrator) and decision requests (decisions/, decisions/archive/), renames an indented config.toml line, and keeps a new key already present — not fixed: https://github.com/jasonrr/forge/issues/322 https://github.com/jasonrr/forge/issues/323
- step 8 T1 commit d92f97a — deviation: none — not fixed: none
- step 8 T2 commit d9e1d02 (fix 6f1ea4c) — deviation: review fixes: plain "run card's" in comments, the inbox hints say <run card>, docs/surfaces.md "for the backend", scripts/renames/ledger.sh closes and fsyncs as core.save_json does — not fixed: none
- step 8 T3 commit a7827de — deviation: docs/surfaces.md's Version 3 sentence says "the field that names the run card" (the guard scans that file); setup.md and architecture.md "real-Hermes ledger contract" and "settings, ledger and decisions" became "kanban contract" and "cards" — not fixed: none
- step 8 review commit a82af3a — deviation: openmausbot/forge-muster/SKILL.md now refuses an api other than 3 (it said 1); docs/surfaces.md says the number is 3 now; scripts/renames/ledger.sh names a ledger/ folder it cannot remove; AGENTS.md says the guard always checks SCOPED on its paths — not fixed: https://github.com/jasonrr/forge/issues/326
- T1 (step 9, PR #328) commit 052e155 — deviation: none — parked: none
- T1 commit 313c756 — deviation: the homeGroups test's issue 6 also got the label `paused` (the plan gave it only a body, which the paused filter does not count); the "ordinary issue" sentence went at the end of the paused-track bullet in skills/start — parked: none
- review commit ff10987 — deviation: skills/start now gives one definition of a paused issue that includes pausedBranch's branch-name check (the plan's wording left it out, so the skill could close as resumed an issue Home shows as ordinary) — parked: https://github.com/jasonrr/forge/issues/331 https://github.com/jasonrr/forge/issues/332

# Glossary renames, step 9: the last sweep of text

**Goal:** the last texts that use a word the glossary avoids are corrected: "Release card" and the names of Home's lanes in the README. Step 9 of the design (its other item, "ledger card", was done in step 8).

**Design:** `docs/decisions/2026-12-04-glossary-renames.md`

**Branch:** `chore/glossary-last-sweep`

**For the pull request body:** say that this is text only, that it is the last of the nine steps, and that these avoided words are still in the code and are not part of the design's nine steps: `activation` (the feature exists; its removal needs its own design), "builder" in the engine's old builder (phase 8 of `docs/decisions/2026-11-29-forge-muster-merge.md` deletes it), and the words that the older tests of retired words still hold (ad hoc, supervised, walled, grade).

**Whole-feature verify:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && bash scripts/test-engine.sh tests/test_cards.py`

## Task 1
**"Release request" and Home's lane names**

**Exists because:** `AGENTS.md` tells every agent to look for "the open Release card", and the README names Home's lanes with four words that Home does not show.

**Model:** sonnet

**Files:** `hooks/glossary.test.sh`, `AGENTS.md`, `README.md`, `engine/tests/test_cards.py`.

**The rename rule.** `GLOSSARY.md`: a **Request** is a question for a person, with answers to pick from (_Avoid_: decision, card, Release card); the **Release request** asks a person whether to release merged changes (_Avoid_: Release card); a **Lane** is one group of work on Home: Needs you, In progress, Up next or Done this week. Do not edit `GLOSSARY.md`. No behaviour changes.

Steps:
1. `hooks/glossary.test.sh`: add one entry to the `RETIRED=(...)` list, exactly `'release[ _-]?cards?([^a-z]|$)'`, as the last entry before the closing bracket. Then run `bash hooks/glossary.test.sh`: it must fail now, on `AGENTS.md` and on `engine/tests/test_cards.py` only.
2. `AGENTS.md`, section **Shipping**, the paragraph that starts "When the user says": "lists the open Release card under `requests`" → "lists the open Release request under `requests`"; "while a Release card is open" → "while a Release request is open"; "only when there is no card to tap" → "only when there is no Release request to answer" (the verb "tap" in "tap Release now" and "the tap is refused" stays). In the same paragraph, where a status that muster shows is called "the board" ("so the board knows the release", "the board went on showing"), write "muster" ("so muster knows the release", "muster went on showing"); these are the only two uses of "board" in `AGENTS.md`. In the bullet that starts `- \`GLOSSARY.md\` holds the project's words`, replace its whole last sentence (it starts "Older docs and code still use some avoided words" and ends "a rename is its own change."; an earlier step may already have removed a word from its list) with: "The engine still uses `activation` (the feature exists; removing it is its own design) and, in the old builder that phase 8 deletes, `builder`."
3. `README.md`, the sentence about Home that lists its groups as "(waiting on you, in flight including drafts on main, planned, done)" → "(Needs you, In progress including drafts on main, Up next, Done this week)". The names come from `HOME_GROUPS` in `herdr/mods/forge/model.js`. In the later paragraph that starts "When muster, the engine", "A Done row" → "A row under Done this week"; "Needs you" there is already right. Change no other sentence.
4. `engine/tests/test_cards.py`: the test name `test_release_cards` → `test_release_requests` (the name only: it is the one hit of the guard under `engine/`; the golden files keep their names).
5. Run `bash hooks/glossary.test.sh`: correct any hit that is left, by the rule.

**Verify:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && bash scripts/test-engine.sh tests/test_cards.py`

## Not in this plan

- The removal of the activation feature, and phase 8 (the old builder).
- Issue #308 (a paused track needs its `Branch:` line): its own pull request.
- "board" and "card" in the engine's comments and in `skills/coordinate/`: "board" there is Hermes's kanban board, which the design keeps.

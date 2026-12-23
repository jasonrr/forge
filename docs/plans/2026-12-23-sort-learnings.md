# Remove old lessons with proof and approval (PR 2 of #913)

**Goal:** lessons that a test or the code already holds, that are about removed code, or that repeat another lesson leave `docs/learnings/*.md`, after a person approved the exact list. Branch review keeps each subject file near 15 KB from now on.

**Design:** `docs/decisions/2026-12-23-sort-learnings.md`

**Branch:** `feat/agents-must-read-310-kb-of-old-lessons-a-2`

**Verify the whole feature:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && bash hooks/multiplexers.test.sh && node --test home/load.test.js`

Followed: the design's section "PR 2: remove old lessons with proof and approval"; `docs/decisions/2026-12-21-scrub-typed-input.md` (precedent: a lesson for a removed route may be deleted); the lesson in `docs/learnings/plans-and-reviews.md` "when a doc task deletes a claim, grep for the claim's evidence before accepting the deletion". No file under `engine/` changes, so the engine suite is skipped (root `AGENTS.md`, "Engine rules").

Input made before this plan (on this machine, outside the repository): `/tmp/forge-913/marks.json` holds every lesson (1,179) with `subj`, `mark` (`keep`, `held`, `removed-code`, `repeat`), `head`, `line`, `text`, `proof`, `bytes`. Thirteen helpers made the marks. `/tmp/forge-913/verdict-1.tsv` to `verdict-4.tsv` hold a second helper's verdict for each of the 137 non-`keep` rows: `R<n>\tconfirm|reject\treason`, where `R<n>` is the 1-based position among the non-`keep` rows of `marks.json` in file order. Only a row with `confirm` is proposed for removal (121 confirm, 16 reject). `/tmp/forge-913/check-removed.py` reads `/tmp/forge-913/approved.json` (a JSON list of approved R numbers) and fails unless exactly the approved lessons are gone from `docs/learnings/`.

## Task 1
**Branch review keeps a subject file near 15 KB**

**Exists because:** without a rule that removes, the files grow again after this cleanup; the design gives this duty to branch review and forbids a CI size failure.

**Model:** sonnet

**Files:** `skills/review-branch/SKILL.md`, and one sentence each in `skills/build/SKILL.md` and `skills/debug/SKILL.md` (all three are sources, not copies: `hooks/standards.test.sh` holds no copy of them).

**Steps:**
1. In `skills/review-branch/SKILL.md`, step `1. **Learnings.**` has two sub-bullets. Add a third sub-bullet after the one that starts "If `docs/learnings.md` has a `## Subjects` heading", with exactly this text:

   `   - A subject file aims at 15 KB at most. When the file you would write in is larger (`wc -c`), first make room in that file: join lessons that say the same rule into one bullet, or remove a lesson that a test or a refusal now holds, or that gives a rule only for code that is gone. Never remove a lesson that code or a test cites: `git grep` its distinctive words outside `docs/` first. Name the proof for each in the pull request body (a commit message is lost in a squash merge). This is a rule of this review and no test: a file over the target fails nothing, so two merges at once never block a release.`
2. A joined bullet is new text, so the count of new lessons would charge it against the limit of three. In each of `skills/review-branch/SKILL.md`, `skills/build/SKILL.md` and `skills/debug/SKILL.md` (the three hold the same counting rule and must go on saying the same), find the sentence that starts "Moves and bullets no longer present do not add to the count" and put this sentence directly after it: "A bullet that joins two or more base bullets, all removed from the same file, does not add to the count either." Change nothing else in build and debug.
3. Commit the three skill files by their paths and push.

**Verify:** `grep -q 'A subject file aims at 15 KB at most' skills/review-branch/SKILL.md && [ "$(grep -l 'does not add to the count either' skills/review-branch/SKILL.md skills/build/SKILL.md skills/debug/SKILL.md | wc -l)" -eq 3 ] && bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh skills/review-branch/SKILL.md`

## Task 2
**The removal list, for a person to approve**

**Exists because:** the design says a person sees and approves the exact list before anything is deleted; a list only in a scratch folder cannot be read from the pull request.

**Model:** sonnet

**Files:** new `docs/plans/2026-12-23-sort-learnings-removals.md`. No file under `docs/learnings/` changes in this task.

**Steps:**
1. Read `/tmp/forge-913/marks.json` and the four verdict files. Take the non-`keep` rows in file order, number them `R1`…`R137`, and keep those whose verdict is `confirm`. Stop as blocked unless the four verdict files together hold exactly one row for each of `R1` to `R137`.
2. Write the list file. First a table: for each subject, bytes now (`wc -c` of the file), lessons now, lessons to remove, bytes after (bytes now minus the `bytes` of the removed rows). In an entry, `<heading>` is the field `head`, the proof is the field `proof`, and every line of a `text` with more than one line starts with `> `. Then one `### <subject>.md` section for each subject, and under it one entry for each removal, in file order:

   ```
   **R<n>** · <mark> · under "<heading>"
   > <the whole lesson text>

   Proof: <the first helper's proof>. Second check: <the verdict's reason>.
   ```
3. At the end, a section `### Not removed after the second check` with one line for each rejected row: `R<n>`, subject, first 60 characters, the reason.
4. Commit the file by its path and push. A draft pull request for this branch is open by now (/forge:build opens it with its first commit); if `gh pr list --head "$(git branch --show-current)"` shows none, make it with `gh pr create --draft --base main`.

**Verify:** `test -s docs/plans/2026-12-23-sort-learnings-removals.md && grep -q '^### Not removed after the second check' docs/plans/2026-12-23-sort-learnings-removals.md && git diff --quiet origin/main...HEAD -- docs/learnings && [ "$(grep -c '^\*\*R' docs/plans/2026-12-23-sort-learnings-removals.md)" -eq 121 ]`


## Task 3
**Delete the approved lessons**

**Exists because:** this is the change the pull request is for. It starts only after the person answered the question below; with no approval this task does not run and the build stops as blocked.

**Model:** sonnet

**Files:** `docs/learnings/*.md`; delete `docs/plans/2026-12-23-sort-learnings-removals.md`; `docs/decisions/2026-12-23-sort-learnings.md` (one Deviations line).

**Steps:**
1. Before anything: ask the person with the question dialog tool (`AskUserQuestion` in Claude Code; a coder that has no such tool stops as blocked and the build session asks), "Remove the lessons on this list?", with the address of the list file in the draft pull request, the count and the bytes removed for each subject, and the answers "Remove all on the list", "Remove all but these (name the R numbers)" and "Remove none". Delete nothing before the answer. Write the approved R numbers as a JSON list to `/tmp/forge-913/approved.json` (`[]` for "Remove none"). On "Remove none", skip steps 2 to 5 and do step 6.
2. Put the approved list in the pull request body (R number, subject, first 60 characters, mark), so it stays after the list file is gone.
3. For each approved row, delete exactly the lesson's lines from its subject file: the lines of `text` in `marks.json`, found again by exact text (the `line` field is only a hint; a row whose text is no longer found exactly once is skipped and reported). Delete the blank line that then stands doubled. When a `## ` heading is left with no lesson under it, delete the heading too. Do not delete the two headings that were already empty before this task: `relay-chat-wrong-agent` in `relay.md` and `state-names` in `runs.md`.
4. Check each citation still finds its lesson (`git grep -n -F` for the quoted words in `docs/learnings/`): '`codex plugin marketplace upgrade` only refreshes', 'muster: srt-start-folder', 'show-pane-graphics-race', 'Herdr\'s `agent_status` is read off the screen' (the lessons hold backticks, so quote each phrase in single quotes for the shell and run each search once BEFORE step 3 too: a phrase that finds nothing before the deletion is a wrong phrase, not a wrong deletion), "A denied Claude approval", "muster: actionable decisions", "a queued merge that GitHub drops", "Stop at a dialog is a denial". A miss means a wrong deletion: restore that lesson.
5. Do not edit root `AGENTS.md`: part 3 of #913 rewrites it in another pull request, and the design file already allows these deletions.
6. Late arrivals: `grep '^- ' docs/learnings.md | grep -v '^- \['` must print nothing (an open branch can have added a lesson to the old flat file); move each line it prints into the subject file that fits, under its own heading.
7. After the last merge or rebase on `origin/main` and before the pull request is marked ready, run this task's Verify again: `merge=union` on `docs/learnings/*.md` can bring a deleted lesson back without a conflict.
8. `git rm docs/plans/2026-12-23-sort-learnings-removals.md`. Append to `## Deviations` of the design file one line with the count removed and the count the second check rejected. Commit every changed file by its path and push.

**Verify:** `test ! -e docs/plans/2026-12-23-sort-learnings-removals.md && python3 /tmp/forge-913/check-removed.py && bash hooks/glossary.test.sh`

## Not in this plan
- Parts 3 and 4 of #913 (the two `AGENTS.md` maps) are their own pull requests.
- No lesson is rewritten or joined here. The marks reach about one tenth of the bytes; the 15 KB target is reached over time by Task 1's rule.

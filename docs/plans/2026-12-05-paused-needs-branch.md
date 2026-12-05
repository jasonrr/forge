# A paused track needs its Branch line (issue #308)

**Goal:** an issue counts as a paused track only when its body has the line `Branch: \`<branch>\`` that `/forge:pause` writes. The label `paused` or a title `Paused: …` alone is an ordinary issue. The person chose this fix for issue #308 on 5 December 2026 (the label is a common word; a repository can use it for "on hold").

**Design:** `docs/decisions/2026-12-04-glossary-renames.md`

**Branch:** `fix/paused-needs-branch`

**For the pull request body:** "Closes #308". Say what changes for a person: an issue with the label `paused` and no `Branch:` line now shows on Home as an ordinary issue (Start, not Resume), and `/forge:start` does not close it as resumed.

**Whole-feature verify:** `bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && node --check herdr/mods/forge/main.js`

## Task 1
**Home and `/forge:start` ask for the Branch line**

**Exists because:** Home lists any issue with the label `paused` as a track to resume, and `/forge:start` closes such an issue with "Resumed on branch …" even when no branch exists.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/model.test.js`, `skills/start/SKILL.md`. Ignore the **Design:** line of this plan's header (the plan format needs one): this is a bug fix, and `gh issue view 308` holds its story.

Facts: `pausedBranch(issue)` in `model.js` returns the branch only when the issue has the label `paused` or a title that starts `Paused:` AND its body holds `Branch: \`x\`` with a safe name; else `null`. It is the one test to use: "paused" means `pausedBranch(issue) !== null`. `skills/pause/SKILL.md` always writes that line at the start of a line of the body, so a real paused track is not affected: do not change that skill. `main.js` has no behaviour test (`node --check` reads its syntax only), so read each of its edits two times. New prose must not hold a retired word (`bash hooks/glossary.test.sh` lists them; use "pause", never the older words for it).

Steps, test first:
1. `herdr/mods/forge/model.test.js`. Beside the test "branchFor: a Branch: line counts only on a paused issue" add assertions that `pausedBranch` gives `null` for: the label `paused` with no `Branch:` line; a title `Paused: x` with no such line; the label `paused` with a body that only quotes the words in the middle of a line (`"see Branch: \`release/2.0\` for details"`). In the `homeGroups` test that gives `paused: [issue(6)]`: give that issue a body, `{ ...issue(6), body: "Paused from track x\nBranch: \`feat/x\` (pushed)." }`, and keep its expectation (`paused` is `true`); add `{ ...issue(8), labels: [{ name: "paused" }] }` to `paused` only and assert that number 8 is in no lane; add `{ ...issue(9), labels: [{ name: "paused" }] }` to both `paused` and `assigned` and assert that it is an ordinary Up next row (`paused` is `false`). Run `node --test herdr/mods/forge/model.test.js`: the new assertions fail.
2. `herdr/mods/forge/model.js`. In `pausedBranch`, anchor the expression to the start of a line: `/Branch: \`([^\`\s]+)\`/` → `/^Branch: \`([^\`\s]+)\`/m`. In `homeGroups` (the loop that takes the rows of the `paused` list first and marks each as paused): a row from the `paused` list is marked paused only when `pausedBranch(row) !== null`; a row from that list with no branch is skipped there (so it is in Up next only when the `assigned` list also has it, as an ordinary row). The sort and the meta word need no edit: they follow the flag. In the comment above `homeGroups` that lists the fields of a search row, add `body` for the paused rows.
3. `herdr/mods/forge/main.js`. (a) The search `"s:paused"` must fetch the body and keep little of it: leave the shared constant `issueFields` as it is; give this search the fields `issueFields + ",body"`; give its `cachedGh` call a `map` that replaces each row's body with only its pause line, `body: /^Branch: \`[^\`\s]+\`.*$/m.exec(row.body ?? "")?.[0] ?? ""` (read `cachedGh` for how a `map` is given; the cache is saved to disk, and whole bodies made it too large once); rename the cache key `"s:paused"` → `"s:paused2"` in every place (a row saved under the old key has no body and would read as not paused), with a one-line comment that says so; correct the comment beside `issueFields` ("no body" is now true for every search but this one). (b) Replace each test of the label alone with `pausedBranch(i) !== null`: `git grep -n -E 'includes\("paused"\)|name === "paused"' -- herdr/mods/forge/main.js` lists three lines (the filter that hides paused issues from the Backlog lane, the list behind the heading "PAUSED WORK — a branch is waiting", and the filter of the backlog rows); after the change it prints nothing. An issue with the label and no line is then an ordinary Backlog row: that is the intent. (c) In the Start dialog's footer, the test `/Branch: \`/.test(sel.body ?? "")` that adds "(resumes the paused branch)" → `pausedBranch(sel) !== null`. The action text (`it.paused ? "Resume" : "Start"`) follows `homeGroups` and needs no change. A title `Paused: x` without the label is never fetched by the search: no change for that case.
4. `skills/start/SKILL.md`. In the sentence "The issue is a paused track (title starts `Paused:` or it carries the `paused` label)" → "(title starts `Paused:` or it carries the `paused` label, and a line of its body starts `Branch: \`<branch>\``)"; add after that sentence: "With no such line it is an ordinary issue: do not close it and do not say that you resume." Where the skill says "a **paused** issue's body (the `paused` label or a `Paused:` title) names it" add the same condition in the same words, so that the skill has one definition. The other sentences that say "a paused track" or "a paused issue" follow that definition and need no edit.
5. Run the Verify line.

**Verify:** `bash hooks/glossary.test.sh skills herdr && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && node --check herdr/mods/forge/main.js`

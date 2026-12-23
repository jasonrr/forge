# Give agents a short map to the rules they need

Approved in [#913](https://github.com/jasonrr/forge/issues/913) on 2026-12-23, part 1 of #912. This records the approved sequence; this branch implements PR 1 only.

Agents should read only what their job needs. Keep old lessons out of the working files once a person has reviewed the evidence for removing them. On the branch's starting commit (`bf050eec`), `docs/learnings.md` is 315,060 bytes and 2,087 lines, with 1,172 bullet starts under 310 headings. `AGENTS.md` is 31,746 bytes; `home/AGENTS.md` is 73,264 bytes. Build and branch review have been adding one lesson per surprise without a stopping rule.

## PR 1: limit new lessons and sort the existing ones

- Build, branch review and debug first hold a lesson in a test or a refusal, then in a comment next to the code if that is the best place, and only as a last resort in a lesson of at most two sentences. At most three new lessons across the whole PR; zero is normal.
- Move existing lessons verbatim into nine subjects: Home, runs, releases and GitHub, relay, multiplexers, harnesses, sandbox, tests, and plans and reviews. Keep their origin headings and associated examples. No lesson is removed in this PR.
- Keep `docs/learnings.md` as a short index, one line per subject naming when to read it. The skills accept both an indexed archive and a single file used by another repository. Designers, planners and debuggers open the index and only the subjects their work touches. Edit the standards under `engine/prompts/standards/` and refresh the regular copies, following [the copy decision](2026-11-29-symlink-proof.md).
- Cite lessons by words or heading, not line numbers. Use Git's existing `merge=union` for `docs/learnings/*.md`. Review additions to the old file on open branches near merge; PR 2 also catches late arrivals.

## PR 2: remove old lessons with proof and approval

Helpers mark each lesson: keep, already held by a test or code, about removed code, or a repeat. Each mark names its evidence. A person sees and approves the exact removal list before anything is deleted. Git history keeps the text. Aim for at most 15 KB per subject; when one is over, branch review joins or removes lessons before adding one. This is a rule, not a CI size failure: concurrent merges must not block a release. The [scrub decision](2026-12-21-scrub-typed-input.md) is precedent for removing lessons on a retired route, not permission to remove anything in PR 1.

## PR 3: make root AGENTS.md a map

Move details first, without cuts, to `hooks/AGENTS.md`, `multiplexers/AGENTS.md`, `skills/AGENTS.md`, `scripts/AGENTS.md`, and the existing `engine/AGENTS.md`. The root keeps what Forge is, what to read before changing a part, test commands, commit rules, and shipping. Aim for 8 KB; a test fails above 12 KB and tells the reader where to move text. Any cuts are separate commits.

## PR 4: make home/AGENTS.md a map

Keep a short map and one file each for server and safety, lists, Track page, Start, keys, and design. Remove text that only repeats the code.

Before and after each of PR 3 and PR 4, a fresh agent answers the same ten questions. A new wrong answer stops the merge. Update any affected checks in the same PR (`home/load.test.js`, `engine/tests/test_tmux_gate.py` and `hooks/glossary.test.sh` were flagged in the issue).

## Out of scope

No database, search tool or scheduled job; no rewrites of old decisions. Behavior tests remain with #910. The removal list is the decision still owed by a person.

## Deviations

- T1 commit ea1e3dda — deviation: none — not fixed: none
- T2 commit 67f96ae7 — deviation: #917 merged during the build, so the losslessness check used the updated flat file at `7befc0b8` and preserved its three new lessons; also replaced a numeric citation in the inbox contract README — not fixed: none
- PR 2, T1 commit 91c9edb7 — deviation: the per-task review added three limits to the rule (how much room to make, add nothing when no removal can be proved, the proof goes in a pull request comment); a joined bullet does not count toward the limit of three, in all three skills — not fixed: none
- PR 2, T2 commit 91374dfc — deviation: none; 13 helpers marked 1,179 lessons, a second check kept 121 of 137 proposed removals — not fixed: none
- PR 2, T3 commit aa260373 — deviation: none; 121 lessons removed after a person approved the list, the second check rejected 16 more — not fixed: none
- PR 2, review commit 39b0efda — deviation: the 15 KB rule also says that a join keeps every rule and condition, that "held" needs a test that was read, and that a merge of the base branch can bring a removed lesson back; one kept lesson lost a pointer to a removed one — not fixed: none (the root `AGENTS.md` sentence on which learnings may be deleted is widened in #930)

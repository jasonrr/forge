# Plans and reviews

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## forge-owned-guidance (PR #8, 2026-11-01)

- Plan code mirrored bash `[ -f ]` with `statSync(p, { throwIfNoEntry: false })` → that only suppresses ENOENT, so EACCES/ENOTDIR throw; a TS port of a shell test needs a try/catch-false, and the parity test should include an unsearchable `.claude`.

## herdr-work-panel (PR #11, 2026-11-02)

- A plan step that copies from a live user folder (~/.config/herdr-app/mods/forge) → the operator may delete it mid-build, and deleting the folder also deletes the install symlink placed there; plans should vendor the source into the repo at plan time and verify the symlink at each later task, not only in Task 1.
- A plan that reuses an instance field across tasks (`this.base` = git base ref in Task 3, the editor's merge base in Task 5) → a later task silently clobbers state an earlier task's render reads; grep the plan for every `this.<field>` assignment before handing out tasks.

## forge-home (PR #29, 2026-11-06)

- A plan live check that requires clicking inside a mod dialog (choose a mode, type, press Start) has no CLI path: herdr-app do can open the dialog but not click in it → write such checks as a CLI proxy of the same commands, or plan them for the human.
- The plan routed main-checkout drafts through /forge:start, but start only reads artifacts on the branch it creates, and an untracked draft never reaches that branch → before a plan hands a file path to a skill, read that skill's routing for where it looks; /forge:plan is the only skill that moves main-checkout drafts.
- A review-fix pass that changes load order (progressive render) can expose state that was only consistent at the end of the old sequence (Done before meBy) → re-review a fix with the question "what was only true after the old last step?"

## plans-off-main (PR #41, 2026-11-19)

- `git diff --name-only base...HEAD -- docs/plans` lists deleted and edited files, not just added ones → every "the branch's plan/design" lookup needs `--diff-filter=A`; this PR's own diff (adding one plan, deleting five) named six files and `git rm` failed atomically.
- A routing rule that infers "the build already ran" from where changed files live (outside `docs/`) misfires both ways (a README edit, a docs-only build) → route on a recorded fact instead: the shelf's Stage and Done line.
- Plan files once shipped skill text verbatim with unquoted `$(basename "$PWD")` paths → test any copy-paste shell block in a throwaway repo with a space in its name and a non-`main` default branch before shipping.

## command-center (PR #47, 2026-11-20)

- A plan that embeds class-method code inside an indented markdown list → implementers paste it with the list's extra indent; strip the list indent from code blocks in plans, or tell the implementer to match the class's indent.

## forge-show (PR #53, 2026-11-21)

- "Reloads only when content changed" was in the design but the version was a timestamp, and no test held it → when a design states a property, the plan needs a test that names it.

## show-in-openmausbot (PR #55, 2026-11-23)

- A plan that pastes a near-copy of an existing write routine (writePage → pageFolder) → review flags drift; plan a shared helper up front.

## omp-show (PR #58, 2026-11-28)

- A plan's loader check that greps the debug log for the file name (`show\.js`) when the log names the module by plugin (`hooks module forge@inline loaded`) → the check can only come back "not run"; grep for the line the loader actually prints, and prove the module with a call that reaches it (a command view that must be denied).
- A plan that pastes the ask wording into a second module while exporting the command check from the first → review flags the drift anyway; when a rule is exported to keep one copy, export the strings that go with it too.
- A bug copied from an existing file (`routing.ts` had the same string-only prompt handling on `main`) → "follows the existing pattern" is not evidence the pattern works in a host it was never run in.

## show-local-window (PR #73, 2026-11-29)

- A plan probe that fakes a header window's mirror with `sh -c 'echo …; sleep'` → the header's own kept-window guard (`check(mirror, ["mirror", serve])`) says "no" and closes the window at once, and closing an overlay window removes its terminal; a probe for a view with a self-check must satisfy that check (here argv `sh -c … sh mirror <serve>`).

## import-muster (PR #80, 2026-11-29)

- The worktree bootstrap only runs when a session starts in the worktree, and a controller that entered it with `EnterWorktree` never triggers it → the per-task reviews saw a clean tree and missed what the branch reviewers (fresh sessions) hit at once.
- A worktree-isolated Claude Code session refuses compound shell lines that name git (`a && git …`, `sh -c`, `git -C`) → a plan's one-line Verify cannot run as written there; put it in a script file or run the parts one by one.

## muster: muster (PR #1, 2026-10-07)

- A contract test file that mixes modules (test_kanban_contract imported rc_intake and rc_run) cannot port whole in the first module's task → assign each test to the task that ports the module it imports, or it silently drops.

## muster: design review (issue #36, 2026-10-16)

- A side effect riding on an event the agent waits for (the coordinator's wake inside the `proposal` delivery) → its failure kept the version from arming, and as a queued entry it would stop the queue and switch off `reconcile`'s backstops; give it its own outbox event that `drain`, `reconcile` and cleanup's owner check step past (`runs.owned`).
- A one-tap action whose payload another agent wrote (Send back's revisions) → the human would send words they never saw, labelled as theirs; put the payload on the message itself, capped so the cut never reaches it.

## muster: clarify-code-organization (2026-10-19)

- Moving functions between modules keyed by bare name → `launch`, `recover`, `relaunch`, `note` and `log` exist in both core and runs, so a name-keyed map rewrites intake's own `launch()` calls to `adhoc.launch`; key every move by (source module, name), and qualify only references that resolve to a module global (symtable), never locals that share the name (`run`, `plan`).

## muster: activation-after-merge (2026-10-21)

- A prompt edit committed straight to main without `MUSTER_REGOLD=1` (1296583, c459877) → main carried two failing tests (`test_brief_keeps_forbidden_list`, the prompt goldens) until the next prompt change; regenerate the goldens and fix the needles in the same commit as any prompt edit.

## muster: orca-host (PR #73, 2026-11-12)

- A reviewer's "fail closed" fix on a lookup every launch makes (raise on any orphaned terminal) turns a rare crash-window miss into a stall of all launches after a routine restart → before applying an invariant fix, check how often its trigger state occurs on the hot path.

## muster: standalone-muster (PR #89, 2026-11-21)

- A second implementation of a Hermes CLI (the file ledger) matched the contract test but diverged on untested fallbacks (thread-less subscription matching, #90) → name the CLI's fallback rules in the plan, or the contract test, when cloning a CLI.

## muster: role-pipeline (PR #102, 2026-11-28)

- A plan's Verify line named a test file whose tests hang (`tests/test_bridge.py`, the SIGTERM tests) → the implementer's run never ended; a Verify command must be one the planner has run to its end, with the suite's standing `-k` filter.

## muster-cutover (PR #84, 2026-11-29)

- A branch that moves old files into `docs/decisions/` makes `git diff --diff-filter=A -- docs/decisions` list all of them as added (the pathspec hides where the renames came from) → the review skill's "the design this branch adds" lookup and Home's design link pick a wrong file on such a branch; name the design by hand there.

## handoff-fixes (PR #122, 2026-11-29)

- A human's ruling given at a stop that the next reviewer never sees → each fresh reviewer re-argues the same line against the plan's literal words. A ruling must be in the reviewer's brief, above the task, and said to hold.
- A "fix" that adds a merge path for an exceptional state (a skipped pipeline's draft) brings that state's whole life with it: what the card offers, what GitHub reports just after "ready", who completes the card → three of the branch review's four p2 came from that one task. Count those before adding the path; the per-task reviewer sees only the diff.
- Plan steps that say what to change in a fake ("pop from the front", "the fake that answers git") without reading the fixture → the two plan reviewers found a blocker and five wrong guesses. Read the fixture a test step leans on before writing the step.
- A commit made with `git commit -- <paths>` while another agent edits the same file commits that agent's half-done edit too → when two agents share a tree, give them disjoint files, not just disjoint commits.

## forge-muster-merge-p4-home (PR #127, 2026-11-30)

- A plan written before the phases it depends on merged (its `[UNVERIFIED]` items name another branch's plan) → its kind lists and line references go stale as those land (here Codex roles); rerun the plan review against the merged code before building, not only the ambiguity pass.
- A cheap implementer removed a true sentence from AGENTS.md because it believed the test it names did not exist → when a doc task deletes a claim, grep for the claim's evidence before accepting the deletion.

## fewer-stops (PR #153, 2026-11-30)

- Sonnet implementers skipped the failing-first run twice when the brief only listed it as a step → say in the dispatch brief to run it before writing code and to put its output in the report. After that it ran every time.

## orchestrator (PR #173, 2026-12-01)

- An implementer brief that only cites the standard's "test first" line → sonnet implementers wrote tests and code in one pass on T2 and T3; an explicit "paste the failing output before production code" line in the brief fixed it from T4 on.
- Per-task reviews that each read one task's diff passed every task clean, and the branch review still found three p1s, all in crash/replay windows between saves and side effects (build_done, rewait, a shared Stop marker) → a plan that adds a new step with a side effect (a merge, a card completion) should name its replay test per save point, not leave it to review.

## decide-together (PR #188, 2026-12-01)

- `.claude/dev-loop.md` is tracked in this repo, though AGENTS.md and the skills call it gitignored → a rule that reads the level from "the dev-loop file here" lets a branch set its own level; check `git ls-files .claude` before trusting a config file as the operator's (#191).

## muster: plan-review-recheck (2026-12-01)

- Plan review started two fresh full-lens reviewers every round, with no word of the last findings → each round could raise new blocking findings and a sound plan used up its three rounds (RC-Data-Tools#244). Rounds after a fix are now one recheck reviewer, as a task's review is.

## multiplexer-adapters (PR #198, 2026-12-02)

- A plan's shared rules section does not reach an implementer who is given one task → each task must say to read that section, or the brief must paste it.

## agent-models (PR #200, 2026-12-02)

- A skill that reads a new line from the gitignored dev-loop file inherits whatever seeding that skill does: build and review-branch copy the file into a fresh worktree, plan does not → a new dev-loop line read by plan is silently absent in a /forge:start worktree (issue #204).

## dev-loop-main-ref (PR #273, 2026-12-03)

- `git rev-parse` fails in the same way for "no repository" and "git refuses this one" → match the text "not a git repository (or any" under `LC_ALL=C` before you read a file as one no branch can write.

## engine-takes-the-draft (PR #277, 2026-12-04)

- A caller that must guess when a file is safe to delete gets a new edge with each fix → let the side that holds the copy delete the original.

## notice-cards (PR #299, 2026-12-04)

- A plan with a blank line between `## Task N` and its bold title → the checklist command in /forge:build reads the title from the next line and writes empty titles. Put the title directly under the heading.

## glossary-renames (PR #306, 2026-12-05)

- A guard script that runs `git grep` inside `if` reads exit 128 (bad regex, bad path) as "no match" → it prints OK having checked nothing; a guard test must fail on an exit above 1 (#307).

## glossary-mode (PR #309, 2026-12-05)

- A capability probe with `grep -q -- --<flag>` matches any longer flag with that prefix (`--mode` in `--model`), and argparse then reads the new flag as an abbreviation of the old one → probe a flag with `grep -qw`.
- A one-time rewrite script that uses `sed -i` silently fails on a symlink on macOS, and an `&&` list hides the failure from `set -e` → write through the link (`sed > tmp; cat tmp > f`) on its own lines, and test the script on a symlink, a broken file and a missing path.

## glossary-hidden (PR #310, 2026-12-05)

- A guard regex that allows a word only after one letter (`(^|[^l])\.park` keeps `terminal.park`) also catches the escaped form `terminal\.park` in test regexes → plan the guard pattern against every spelling in tests, or the builder rewrites the tests to dodge it.

## glossary-model-name (PR #313, 2026-12-05)

- A plan's "For the pull request body" line → build makes the body from the task checklist only, so the note was missing until review; add it when the draft PR is opened.
- A guard pattern that spares one API's `tier:` key → it also spares the retired `model_tiers:` in YAML; retire the whole old setting name as its own entry.
- A one-time key rename script → check whether the new key is already there, or a person who set it by hand gets a file that no longer loads.

## glossary-start-a-run (PR #317, 2026-12-05)
- A rename that brings in a new project word (Sandboxed) can collide with an older banned-word test (`engine/tests/test_prompts.py` banned "sandboxed") → grep the tests for ban lists of the new word when planning a rename.
- A clean-break rename of saved file names and keys leaves a window between merge and the migration script where timers read the new names only (duplicate run, wrong hold state) → a plan for such a rename names stopping the muster timers before the pull, in its PR note.

## glossary-coder (PR #319, 2026-12-05)

- A rename plan that lists the saved texts to keep (ANSWER_SENT, the choice label) missed sendback.DELIVERED, which is compared through SENT → before planning a rename of user text, grep every tuple or set that saved outcomes are compared against, and list each member.

## glossary-multiplexer (PR #321, 2026-12-05)

- A rename script listed only the record files the plan named (run.json, launch.json, workspaces) → the branch review found pipeline.json sessions and decision requests also carry the key; before writing a migration, grep every writer of the key into saved data.

## glossary-run-card (PR #324, 2026-12-05)
- A surface API number is also pinned in prose skills (openmausbot/forge-muster/SKILL.md said 1 while the engine said 2) → the plan's API-number grep must cover openmausbot/, or the bot refuses every status after a bump.
- A rename script run after the new engine started finds files in both the old and new folder (a fresh .lock) → it must say what it leaves instead of removing the old folder silently.

## glossary-last-sweep (PR #328, 2026-12-05)

- A review diff written into the worktree (`.review.diff`) holds the retired words it removes → `bash hooks/glossary.test.sh` fails on it for every reviewer; write the diff outside the tree (the scratchpad) or delete it before a reviewer runs the guard.

## agent-docs (PR #337, 2026-12-05)

- A sharper end condition in a role prompt that names a way out (a section for parts left out) → it contradicts the brief the engine puts above it ("cut none"), and nothing in the engine reads that section; check each new prompt sentence against every brief the engine sends that role (`planner_brief`, the release brief of the debugger).
- A demand in a role prompt that the engine does not check (a script that must fail) → a role that cannot meet it inside its sandbox fakes it or blocks; say in the same sentence what to do when it cannot be met.

## web-home (PR #347, 2026-12-06)

- In Code Mode the Agent tool returns at once with async_launched, so a script that awaits it does not wait for the coder → a build's coder and reviewer ran side by side; wait on a report file that the subagent writes last, with a shell loop (a file-exists poll in the script counts as script time and ran into the 600 s limit).
- The plan's home/AGENTS.md text names three lock controls, but server.js also checks the Host on the local port (against DNS rebinding) → a later agent that trusts the list could remove that check; the next change to home/AGENTS.md should name it.

## one-run-state (PR #390, 2026-12-07)

- The plan's check "no existing test ends in an illegal mix" ran only where a test calls `runs.flush` → it covered about 24 real runs and passed with nothing to say; looking after every `pipeline.advance` gave 1,264 looks and the first real evidence. Before trusting a zero, count what was looked at.

## engine-ruff-in-ci (PR #399, 2026-12-07)

- A step a plan marks "after the merge (not a task)" lives only in the plan, and review-branch removes the plan before the merge → open its GitHub issue at plan time, not at review (#400).

## full-access-engine-record (PR #454, 2026-12-09)

- A plan names `cli.main([...argv])` for a CLI test → `cli.main` takes a parsed Namespace and a context; a CLI test calls `cli.standalone([...])`.
- A per-task fix of a finding is reviewed only by that task's reviewer → three of the branch review's p2s were regressions from such fixes; a fix that changes a rule of the merge path wants the channel-safety lens before the branch review.

## full-access-engine-record-2 (PR #461, 2026-12-09)

- A coder brief that says "prove with real sessions" without saying how → the coder calls it out of scope; give the scratch repo, the muster wrapper on this branch's engine with its own `MUSTER_HOME`, and the hc commands.

## one-run-id (PR #481, 2026-12-10)

- Review triage filed the rest of this PR's own fault as new issues → the PR closed 4 and opened 4, and was sent back; a repeat of the same fault in the same files is fixed on the branch.

## one-run-record-no-cards (PR #541, 2026-12-12)

- A plan that names a test table by line number, read before any task ran → after the first task no number holds and the coder picks by name; write the test name first and leave the numbers out.
- A deletion plan that lists the places to change in one file → the branches in sibling files that the deletion makes unreachable (`conflicts.unrest`, `recover` of an old record, `launcher.other_prompt_since`) stay behind; end each deletion task with a search for arms that test the deleted fact.
- Two tables marked tests DELETE that also proved kept behaviour (a cut preview, a settle that breaks) → for each deleted test, name the kept line it runs, or port it.
- A task that deletes a fallback and verifies with the test files it names → three other files fed the same fallback and failed only in the full suite; give a deletion task the full suite as its Verify.

## one-run-record-no-cards-3 (PR #549, 2026-12-12)

- A change of what the coordinator skill tells an agent to read → the old steps in other paragraphs ("read the card", "a completed review card") went on saying the opposite; after such a change, search the whole skill for each card name.

## full-access-release (PR #589, 2026-12-14)

- A general fix ("the branch holds it, so it is released") broke two tests that keep the opposite on purpose → read the tests and the manual of a shared function before a rule is added to it.

## full-access-release-faults (PR #594, 2026-12-14)

- The plan turned the design's "walk with a younger run" into unit tests, and only the branch review saw it → compare the plan's tests with the design's check list, line by line, before the build.

## acp-relay (PR #600, 2026-12-14)
- a task that adds a subcommand named `cli.py` and not `tests/test_cli.py` → the `WIRED` table there lists every subcommand and failed; a plan that adds a `SUBCOMMANDS` entry names that test file
- three reviewers in their own terminals found four p1 that ten per-task reviews had passed, each in the join between tasks (the relay's options and the chat's buttons, a restart and the registry, a load's replay and the chat's pieces) → per-task review does not replace the branch review; a plan lists the joins it wants probed.

## install-script (PR #621, 2026-12-15)

- A plan's general rule ("an installed web Home keeps its multiplexer") and the same plan's act and test for that part (`--multiplexer` from the answers) disagreed → when a plan settles a rule, check every task that touches it says the same, and write the test from the rule.

## dispatch-leaves-worktree (2026-12-15)

- A skill step that moves the session ("leave the worktree") makes every later sentence that assumes where the session is wrong ("that is already so unless a launch failed") → when a step changes where the session is, search the skill for each sentence that states or assumes the place, and fix them in the same change.

## merge-button-only-when-mergeable (PR #677, 2026-12-16)

- A plan's Verify grep for a name the branch added (`^HELD = ` in release.py) also matched a constant of the same name that main already has → a revert check greps for the branch's own name in the one file it was added to, or compares the tree with the merge base.

## harness-env-and-xdist-loadgroup (PR #708, 2026-12-16)

- Ownership evidence recorded in a first pass can be repointed by the installer before the link is created → re-read it at the moment of the write; the re-read→link window is inherent without a shared lock, the same one `scripts/install-herdr-mod.sh` has between its `readlink` and `ln -s` (PR #708 review).
## stop-run (PR #715, 2026-12-16)

- muster: a new command also changes the exact dispatch table in `tests/test_cli.py` → include that file in the command's scoped verification.

## home-harness-model-pickers (PR #730, 2026-12-17)

- A plan step that names an anchor passage ("from X to Y") in a file an earlier task also edits goes stale → name the passage by its first words only, or let one task own the file.

## engine-small (PR #768, 2026-12-17)

- A newly merged ownership reader can bypass a completeness-aware display → audit the rebased callers too; release carrier holds and locks need the same unreadable-record protection.

## pi-role-login (PR #774, 2026-12-18)

- A plan step said "after the `print(f\"--- {kind} exit ...\")` line" in a file where two functions have that line → the coder put the block in the wrong function and two live runs passed without the new check. Name the function and quote a line that is in it only once.

## web-home-client-app (PR #789, 2026-12-18)

- A plan step gave an instruction and then withdrew it with "Instead" in the same step → delete the old instruction from the plan, so that a coder cannot follow both.

## web-home-client-app-3 (PR #793, 2026-12-18)

- A plan that gives a page's link a new parameter named two callers; a third (the page a refused `POST /doc` draws) kept the old button → list each caller of the drawing function in the plan, the refusal pages too.

## research-external-prior-art-before-choos (PR #814, 2026-12-19)

- A standard under `engine/prompts/standards/` has engine tests that read its words (`tests/test_prompts.py` finds the design sections by their first bold name) → a plan that changes a standard names `bash scripts/test-engine.sh tests/test_prompts.py` in its Verify, not only the hook tests.

## remove-typed-input-engine (PR #834, 2026-12-21)

- muster: deleting the tests of a typed route also deleted the only tests of paths that stay (the relay branches of `track.reply` and `decisions._send`, the Orca startup file and the role wall live proofs); each task's reviewer found it, the suite did not → before a test of a deleted route goes, name what else it holds, and move that to a test of its own first.
- muster: the plan named a grep and its expected hits before each deletion, and no unexpected caller turned up in five tasks; only `HC_SENT` still had a reader and stayed → give every deletion step its grep and its expected answer.
- muster: the docs, the coordinate skill and the comments still said "typed" after the code stopped → search skills, docs and comments for the old route in the same task as the code, by the old words (`grep -nF`), and leave a person's typing, Orca's start line and history.

## scrub-typed-input (PR #840, 2026-12-21)

- A plan's list of line-number citations written from a search misses the ends of ranges (`479-480, 503-504` was listed as `479`) → check a renumbering with a script that compares the text of each old line with the text of its new line, ranges included.
- A plan's Verify `! grep -rn "<old name>" engine/tests` also reads `__pycache__` and fails on an old `.pyc` after a correct rename → use `git grep` for "the old name is gone".

## readme-rewrite (PR #841, 2026-12-21)

- A rewrite brief that lists the strings a test holds → the writer changed only a few words around them (`docs/surfaces.md`) and stale facts stayed. Say in the brief that everything outside those strings must be restated and checked, and name the paragraphs.
- A present document used as the source for a rewrite → its false statements come along (which multiplexers take a pi or omp role, who draws the Track page, how long a permission request waits). A review of prose must compare each statement with the code, not with the old text.
- A short true sentence about a safeguard ("backs up unsaved work first", "lets these logins open web Home") → a person relies on more than the code gives. Name what the safeguard leaves out in the same place (files git ignores; a login can also answer a merge).
- A Mermaid node id that is a reserved word (`call`) → the diagram counts and reads well in review but does not draw. Draw each block before the pull request is ready.

## activate-card-legible (PR #845, 2026-12-21)

- A plan's "Do not change" list named a test file that asserts the engine's fresh output beside its stored samples → the task's own Verify could not pass; grep each protected test for assertions on what the changed function returns before listing it.

## muster: run-cache-cleanup (PR #847, 2026-12-21)

- The plan's Verify for an engine change was the engine tests and ruff only → a comment with a retired word passed them and turned the pull request's `forge` check red. Put `bash hooks/glossary.test.sh` in the Verify of any change that adds text.

## home-redesign-2 (PR #850, 2026-12-22)

- A plan's zero-context diff that only inserts lines is placed by its line number alone (`git apply --unidiff-zero`) → a small fix between two tasks moved the file, and the block landed inside another test with no error. Give an insert-only block a context line, or apply it by the text it follows.

## home-track (PR #875, 2026-12-22)

- A new design replaced parts of an older one and only the new file said so → a reader of the old file believes it. The task that adds a design also puts the `Superseded in part` line in the old one.

## phase-from-latest-skill (PR #888, 2026-12-23)

- Two readers of one format, where only one skips blank lines (`pipeline.parse` in the engine, `planTasks` in Home) → a plan that `muster plan check` passed had tasks with no name in Home. Put each form that one reader accepts in the shared fixture (`engine/tests/contract/plan/valid.md`).

## start-work-pictures (PR #902, 2026-12-23)

- A plan with an empty line between `## Task N` and its bold title → `muster plan check` prints the titles and passes, but the checklist of the pull request, which reads the very next line, gets empty titles. Put the title directly under the heading.

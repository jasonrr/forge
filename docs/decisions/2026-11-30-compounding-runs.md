# Runs that leave the next run better off

**Problem**

A handed-off run learns things and keeps none of them. No role prompt and no standard names `docs/learnings.md` or past decisions, so a shut-in planner writes without them and no role writes to them. Only the skills used when working together do. Phases 3, 5, 7 and 9 of the forge and muster merge were handed off on 2026-11-30 and added nothing to the learnings file, while the driver wrote nine findings by hand (`docs/plans/muster-findings.md` on `feat/forge-muster-merge`, 13 to 21). The same runs showed what the missing knowledge costs: 11 of 23 tasks reached the three-round limit with only p2 edges left and each needed a typed ruling; three kinds of check could not pass inside the lock and each cost a stop; every plan needed a review and a rewrite against the current code before it could be handed off; a role that lost its connection sat idle for twenty minutes unseen.

The learnings file is also weak as the only store: 482 lines, added to at the end, and useful only if someone reads it.

**Chosen approach**

1. **Read.** One sentence in `engine/prompts/standards/design.md` and `plan-format.md`: before writing, read `docs/learnings.md` and the decisions in `docs/decisions/` that touch the same files, and say in the plan which ones were followed. One copy, so a session and a shut-in planner both get it.
2. **Write, at the end of a run.** The pipeline's last step already removes the plan and records deviations. It gains one fresh agent that reads the run's own record (each stop and the ruling given, each fix round's findings, each blocked note, each failed check) and writes, in the pull request, the learnings the run earned. The human reads them at the merge, as with any other change. A coder in the middle of a task does not write them: it cannot tell what will last.
3. **Two homes.** What is true of the repository ("this test needs a `hermes` to exist") goes to the repository's learnings file. What is true of the tooling ("the reviewer ran the whole suite") is not the repository's to keep: the same agent lists it for the coordinator, who files it as an issue on forge, because its fix is a prompt, a standard or a check.
4. **A learning becomes a check when it can.** In order: a refusal in `muster plan check`, a line in a standard, a note. First refusals, each from a stop that happened: a Verify with a `-k` filter; a Verify that runs a whole suite with no file named; a shell test under Verify whose script calls `mktemp` with no template.
5. **Fixes from the same runs** (each is a finding, numbered as in the findings file):
   - 18: at the round limit, when every open finding is p2 or p3, the pipeline writes them to the pull request and goes on by itself; the pull request is marked ready only when no p1 is open. Today this needs a typed ruling each time.
   - 17: a role sitting at its prompt with no turn in progress for more than a few minutes is sent its brief again once, then the pipeline stops with a question.
   - A plan is reviewed against the current code before `muster launch --plan` accepts it, by the two reviewers the plan skill already names. Today only `--design` runs get this, and every plan of this program needed it.
   - 21: one Deviations file per phase or pull request, not one shared file every branch appends to.
   - Keep each round's findings in the run's folder. Today only the last round's survive (as a pull request comment), so nobody can tell a fixer that failed the same finding twice from a reviewer that found a new edge each round, and the end-of-run step in 2 needs exactly this record.
   - A stronger fixer is not the answer. In phase 9 each task's coder and its fix rounds ran on the model the plan named: all seven `opus` tasks used all three rounds, and two of the five `sonnet` tasks did. Only the branch fix and the reviewers are fixed at `sonnet` (`FIX_TIER`, `reviewer_model`).
   - A run moves only when something runs `muster flush`. A role's end of turn reaches muster at once (the log line `stop: delivered`), and nothing acts on it until the next flush. With no flusher, a run sits and its status still reads "waiting for the builder to start", as four did for ten minutes in phase 9's live run. Two changes: the end-of-turn event advances its own run, with the timer kept as the backstop; and status says when the last flush was, and says so plainly when none has run for a few minutes.
   - A turn that ends within a few seconds of its brief is not seen for ten minutes. The end-of-turn hook writes its marker only when the run's `activity` folder exists (`progress.touch`), and that folder is made after the brief is sent (`launched`). A six-second turn ends first, the marker is skipped, and the pipeline falls back to `IDLE_AFTER`. Seen on every one-line task of phase 9's live run. Fixed in v0.14.1 (#142): the folder is made before the brief is sent; a live one-line task then moved on in 49 seconds.
   - 19: the coordinate skill says to run the whole suite outside the lock before recommending a merge.

**Cut and why**

- **A memory store, embeddings or a database of learnings.** Nothing breaks without it: the files are in the repository, a planner can read them, and checks carry what must not be missed.
- **Roles writing learnings as they go.** The run's record already holds what happened; one agent at the end sees all of it.
- **Rewriting the learnings file into topics now.** Worth doing once the end-of-run step exists and shows what is actually reread.

**Open questions**

1. Should the end-of-run learnings be a commit on the branch (as Deviations are) or a comment the human accepts into the file? A commit is simpler and is reviewed with the pull request.
2. Does "p2 does not block after the limit" apply to every repository, or is it a setting? A setting is a second copy of a rule; the default proposed here is one behaviour for all.
3. Where do tooling findings go when the repository being built is not forge: an issue on forge, or the coordinator's chat only?

**Decided by the human (2026-11-30)**

Build the small fixes now and leave the rest for later.

- **Built now:** point 1 (designers and planners read learnings and decisions); point 4's three refusals, in `pipeline.parse`, so `muster plan check`, `muster launch --plan` and a shut-in planner's plan all meet them; each round's findings kept in the run's folder as `findings.jsonl`; and status saying when nothing has run `muster flush` for five minutes, in the run's own text, so every surface shows it with no new field.
- **Already shipped:** the short-turn marker (v0.14.1) and the coordinate skill's whole-suite line (v0.14.2).
- **Later:** the end-of-run step (2 and 3), going on by itself past p2 findings (18), sending a brief again to a stalled role (17), plan review before `launch --plan`, one Deviations file per phase (21), and the end-of-turn event advancing its own run. Going on past p2 findings may matter less once the kept findings show what the rounds were spent on.

## Deviations

- No plan file: four changes of a few lines each, built in one session and reviewed on the pull request.
- "Status says when the last flush was" became a clause in the run's text, only for a handed-off run that is waiting on muster (dispatched, or its turn ended) and only after five minutes. A new field would have changed the surface contract and Home.
- A home that was never flushed says nothing: there is no file to read the time from.

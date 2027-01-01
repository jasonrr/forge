# Forge

Forge is a development loop for work done with coding agents: a person starts work, agents build and review it, and the person decides. This glossary holds the words the project uses for its own concepts.

## Language

### Work

**Track**:
One piece of work in one worktree, with its design, plan, pull request and issues.

**Worktree unavailable**:
A Full access run's worktree cannot be read or verified and Git has not proven it was removed. The run stays until its original worktree returns, Git confirms removal, or the person archives it.

**Run**:
One piece of work that the engine follows from start to end. A Sandboxed run is done by Sandboxed agents, and a person or the coordinator starts it. A Full access run is a track's work in the person's own session, and its record starts with the first hook event in the track's worktree.
_Avoid_: hand off, hand-off, handed-off work, card, run card, ledger card

**Brief**:
The written task that a person gives to an agent.

**Pipeline run**:
A run that the engine moves through its steps by itself.

**Step**:
One stage of a pipeline run, such as plan, review or conclude. In a behaviour test: one part of a loop skill that the run can leave out, such as plan review.

**Move**:
The one change of a Sandboxed run's stored state from one row of the move table to another, made by `states.move` with its effects.

**Effect**:
One write a move makes outside the stored state, such as a request or the run's block; each is checked (safe to run twice) or once.

**Run problem**:
A row under `problems` in `muster status --json` that tells the human a run needs them: a refused or failing move, a lost effect, a stored state that differs from its records. A `differs` row reports a mismatch and stops no work. A check that finds the records fit again clears it.
_Avoid_: notice card

**Standing**:
How a Sandboxed run stands, worked out from its stored state: active (its own steps go on), ended (its steps ended and its pull request stands), blocked (a person must act, or work was skipped: `run.json` `"blocked"`) or gone. Nothing stores it.

**Run state**:
Where a run is, stored in run.json and changed only by a move; its records are the check. One of:

- launching: the run's record exists and the brief has not reached the agent yet.
- launch-failed: the launch raised and the run is blocked.
- working: a role works on a step, or the engine is between two steps.
- asking: the run waits for the answer to a question it asked, or its role ended blocked.
- stopped: a person stopped the run; its sessions are closed and its work is kept.
- recorded: a Root cause or Not live answer published engine check facts in an issue and ended without starting a fix.
- dismissed: a Root cause or Not live answer ended without publishing facts or starting a fix.
- deciding-merge: at mode yolo the work is clean and the run's own agent decides whether to merge.
- finished: the pull request is ready and no recommendation is open.
- finished-skipped: the run ended with a task or a review skipped, or with its last step not finished. Its block text says how the pull request stands.
- recommended: a build request is open for the pull request's head.
- revising: a send-back reached the agent and no new head was reviewed yet.
- merging: the engine is merging the pull request.
- merged: GitHub merged the pull request and it is not released yet.
- not-released: the human tapped Don't release on a request that lists the change; nobody acts next, and the next release carries it.
- releasing: the deploy branch moved and muster follows the deploy.
- live: the release reached the installs.
- not-live: the deploy or the live check failed.
- gone: the run ended for good: a person archived it, or cleanup did.

The pipeline writes a null step when its work ends. A stopped pipeline keeps the step `stopped`.

**Wrapping up**:
What Home says of a run that waits for something that ends without a tap. For a Full access run: its agent has ended its turn while its helpers (background agents it started, such as reviewers), its background commands (such as a test run) or its pull request's checks still run, or while muster has not read the pull request since the turn ended. It does not need the person yet, and it ends without a tap: when the helpers report and the commands end, after an hour at most for those that never do, or when GitHub's answer about the pull request and its checks is read. A background command never hides a Merge that the person can tap. For a Sandboxed run: its merge is recommended and the checks still run. For both: it merged, and its release waits for CI. The engine's rows for it are `wrapping`, and a `ready`, a `recommended` or a `merged` row that nobody acts on.

**Ledger**:
The checklist in a draft pull request that records which tasks of a build are done.

**Decision**:
A written record in the repository of a design that a person approved, or of a root cause that was found.
_Avoid_: decision for a request or for the mode

**Stop**:
A halt of a run that asks the person what to do next. Only a run stops.

**Design**:
The written proposal that a person approves before a plan.

**Plan**:
The list of tasks that builds an approved design.

**Mockup**:
A file that shows how a changed screen or terminal UI will look, kept in the folder `docs/decisions/<design file name without .md>-mockup/` beside its design.

**Brief run, plan run, design run, bug run**:
A run, named by what it started from. A brief run always has a role. The issue run and the old builder (a brief run with no role, not shut in) are deleted kinds; their old records can still be on disk.
_Avoid_: ad-hoc run

**Fix round**:
One pass in which the coder answers the blocking findings of a review.

**Send-back**:
A person's feedback on a finished pull request, given to the agent of that run.

**Revision**:
The work an agent does after a send-back.

**Pause**:
To set a track aside so that it can start again later.
_Avoid_: shelve, park, stop

### What a person sees

**Reply**:
Text the human sends from Home to the agent of a Full access run. It reaches the agent by its inbox (claude, pi, omp) or its own app-server (codex) as its next prompt, never typed into its terminal, and it is not an answer to a request.

**Approval**:
Allow or Deny for the command a Codex agent of a Full access run asks to run. Home sends it to the agent's own app-server, never as a key in its terminal, and it is not an answer to a request.

**Request**:
A question for a person, with answers to pick from.
_Avoid_: decision, card, Release card, review card

**Offer**:
A start that Forge Assistant proposes in the general chat, with its repository, its run type and its brief. It starts nothing until the person taps Start. One is open at a time.

**Wait**:
The request that says an agent in a run waits for a person, and what opened it.
_Avoid_: wait card

**Action**:
What a tap on a row of Home does: an answer, a Reply, an approval, an archive, a Pause or the start of an agent.

**Rail**:
The column of a track's state beside its tab on Home's track page.

**Toast**:
A message that comes up over the page. A refusal stays until closed.

**Tone**:
One of you, work, wrap, stop, done or idle: who a piece of work waits for. Their names are Needs you, Working, Wrapping up, Stuck, Done and Idle.

### Agents

**Role**:
A contract that limits what an agent may touch during a run.

**Agent kind**:
The agent program that does the work: Claude, Codex, pi or omp.
_Avoid_: kind with no subject

**Coder**:
The role that writes code in a run.
_Avoid_: builder, implementer, controller

**Model name**:
A short name for a model: haiku, sonnet, opus or fable. Each agent kind maps it to one of its own models.
_Avoid_: model word, tier

**Coordinator**:
The agent that talks with the person, starts runs and recommends. It does not build.

**Orchestrator**:
The agent that answers the questions of one run for the person, within the mode.

**Agent inbox**:
The two folders of a running claude, pi or omp session: command files go in, answer files come out. It is how a message, a send-back, a Stop and the first prompt reach that agent without typed input. It is not the request inbox (`muster/inbox.py`, the list of requests that wait for a person).
_Avoid_: mailbox, message queue

### Settings

**Mode**:
How much an agent may decide without the person: ask, auto or yolo.
_Avoid_: level, decide setting

**Full access**:
Work that an agent does in the person's own session, with the person's own permissions.
_Avoid_: together, Work on it together

**Sandboxed**:
Work that agents do in a run, shut in by their roles.
_Avoid_: walled, supervised, Hand it off

**Dev-loop file**:
The file in a repository that holds its settings for the loop.
_Avoid_: tally file

### Surfaces

**Surface**:
Anything a person uses to start work, watch it and decide.

**Home**:
The surface that shows the work of every repository, served in a browser by Web Home.

**Web Home**:
Home in a browser, served by one machine.

**Track page**:
The page of web Home that shows one track.

**Floor**:
The view of web Home for a wide window: a line for each repository, a column for each phase, and the tracks of the list in it.

**Lane**:
One group of rows in the data behind Home: Needs you, In progress, Up next or Done this week. Home's lists draw them by repository or by status.

**Channel**:
A surface that is a chat with buttons.

**Multiplexer**:
A program that holds many agents: in terminals (Herdr, Orca) or over ACP (the relay).
_Avoid_: host

**Relay**:
The multiplexer that holds an agent over ACP with no terminal: one `muster relay run` process for each session, started through `muster serve` and listed from its registry files. Only Full access sessions run on it. Shown to a person as "In Forge".

**Chat tab**:
The tab of web Home's Track page that shows what the agent of a Full access session says and takes a message for it: a relay session over ACP, a terminal session from the agent's own session file.

**Adapter**:
What connects forge to one multiplexer: its file under `multiplexers/`, which the skills read, the object that Home's loader core is given, and web Home's file for that multiplexer in `home/`.

**Data dir**:
The folder `<home>/data` where the engine keeps its records, one file each: the runs (`runs/<id>/run.json`), the requests and the intake records. The engine makes each run's id.
_Avoid_: backend, files backend, board, kanban, store, activity store, ledger

### Review

**Review**:
A check of work by an agent that did not do the work. Always said with its subject: plan review, task review, branch review or design review.
_Avoid_: review with no subject

**Approving review**:
A review on GitHub that a login gives a pull request, for a base branch that requires one. The `review_rule` setting is about this, not about a check by an agent.

**Lens**:
One angle from which a reviewer reads a change.

**Finding**:
One claim that a reviewer makes about a change. A finding that is not fixed in the change becomes an issue.
_Avoid_: parked finding

**Note**:
A review finding that does not send the work back. It is posted in a pull request comment and handed to the next coder and reviewer.

**Recheck**:
A review after a fix round: one reviewer confirms the numbered findings of the review before it.

**p1, p2, p3**:
The severity of a finding: p1 blocks the merge, p2 is an edge case, p3 is tidiness.

**Behaviour test**:
A past task of this repository that a real agent does again, graded on what became of its known bug: fixed, reported or missed.

### Release

**Activation**:
The steps needed after a merge to make a change usable, with evidence that those steps passed. The engine keeps an activation row when these steps are not verified; a release moves the deploy branch and follows its deploy separately. Home names that row "Make it live", and the engine's words for it are "not confirmed live".

**Release**:
The act that sends merged changes to the installs.
_Avoid_: ship, publish

**Release request**:
The request that asks a person whether to release merged changes.
_Avoid_: Release card

**Unready request**:
An open request whose acting choice (Merge, Release now) cannot work now. The engine says so in its `unready` key, with the reason; a surface draws that button disabled.
_Avoid_: blocked request (blocked is how a run stands), disabled request.

**Release code**:
The code a person types before a Release on web Home.

**Live**:
The state of a release that reached the installs.

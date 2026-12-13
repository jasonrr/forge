# Forge

Forge is a development loop for work done with coding agents: a person starts work, agents build and review it, and the person decides. This glossary holds the words the project uses for its own concepts.

## Language

### Work

**Track**:
One piece of work in one worktree, with its design, plan, pull request and issues.

**Run**:
One piece of work that the engine follows from start to end. A Sandboxed run is done by Sandboxed agents, and a person or the coordinator starts it. A Full access run is a track's work in the person's own session, and its record starts with the first hook event in the track's worktree.
_Avoid_: hand off, hand-off, handed-off work

**Brief**:
The written task that a person gives to an agent.

**Pipeline run**:
A run that the engine moves through its steps by itself.

**Step**:
One stage of a pipeline run, such as plan, review or conclude.

**Move**:
The one change of a Sandboxed run's stored state from one row of the move table to another, made by `states.move` with its effects.

**Effect**:
One write a move makes outside the stored state, such as a request or the run card's status; each is checked (safe to run twice) or once.

**Run problem**:
A row under `problems` in `muster status --json` that tells the human a run needs them: a refused or failing move, a lost effect, a stored state that differs from its records.

**Standing**:
How a Sandboxed run stands, worked out from its stored state: active (its own steps go on), ended (its steps ended and its pull request stands), blocked (a person must act, or work was skipped: `run.json` `"blocked"`) or gone. Nothing stores it.

**Run state**:
Where a run is, stored in run.json and changed only by a move; its records are the check. One of:

- launching: the run's record exists and the brief has not reached the agent yet.
- launch-failed: the launch raised and the run is blocked.
- working: a role works on a step, or the engine is between two steps.
- asking: the run waits for the answer to a question it asked, or its role ended blocked.
- stopped: a person stopped the run; its sessions are closed and its work is kept.
- recorded: a debug run ended with its root cause written on an issue and nothing built.
- dismissed: a debug run ended with nothing built and nothing recorded.
- deciding-merge: at mode yolo the work is clean and the run's own agent decides whether to merge.
- finished: the pull request is ready and no recommendation is open.
- finished-skipped: the run ended with a task or a review skipped, and the pull request stays a draft.
- recommended: a build request is open for the pull request's head.
- revising: a send-back reached the agent and no new head was reviewed yet.
- merging: the engine is merging the pull request.
- merged: GitHub merged the pull request and it is not released yet.
- not-released: the human tapped Don't release on a request that lists the change; nobody acts next, and the next release carries it.
- releasing: the deploy branch moved and muster follows the deploy.
- live: the release reached the installs.
- not-live: the deploy or the live check failed.
- gone: the run ended for good: a person archived it, or cleanup did.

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
Text the human sends from Home to the agent of a Full access run. It is typed into the agent's terminal as its next prompt, and it is not an answer to a request.

**Request**:
A question for a person, with answers to pick from.
_Avoid_: decision, card, Release card

**Card**:
A file on the board that a run's id comes from. It tells and asks no one, and it is archived when its run ends.

**Run card**:
The card that a run's id comes from.
_Avoid_: ledger card

**Review card**:
The sign that a design version or a changed pull request is ready for review. No new one is written.

**Wait**:
The request that says an agent in a run waits for a person, and what opened it.

**Wait card**:
The card on the board that copies a wait. No new one is written.

**Notice card**:
A short message about a run that needs no answer. No new one is written.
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
The surface that shows the work of every repository. It is drawn in Herdr, and in a browser by web Home.

**Web Home**:
Home in a browser, served by one machine.

**Track page**:
The page of web Home that shows one track.

**Lane**:
One group of work on Home: Needs you, In progress, Up next or Done this week.

**Channel**:
A surface that is a chat with buttons.

**Multiplexer**:
A terminal program that holds the terminals of many agents, such as Herdr or Orca.
_Avoid_: host

**Adapter**:
What connects forge to one multiplexer: its file under `multiplexers/`, which the skills read, the object that Home's loader core is given, and web Home's file for that multiplexer in `home/`.

**Backend**:
Where the engine keeps its runs and cards: the files backend, files under the data dir.
_Avoid_: store, activity store, ledger

**Board**:
The board of cards, one file for each card, in the files backend. The engine writes a card only to make a run's id, and archives it.
_Avoid_: board for a backend in general

### Review

**Review**:
A check of work by an agent that did not do the work. Always said with its subject: plan review, task review, branch review or design review.
_Avoid_: review with no subject

**Lens**:
One angle from which a reviewer reads a change.

**Finding**:
One claim that a reviewer makes about a change. A finding that is not fixed in the change becomes an issue.
_Avoid_: parked finding

**p1, p2, p3**:
The severity of a finding: p1 blocks the merge, p2 is an edge case, p3 is tidiness.

### Release

**Release**:
The act that sends merged changes to the installs.
_Avoid_: ship, publish

**Release request**:
The request that asks a person whether to release merged changes.
_Avoid_: Release card

**Live**:
The state of a release that reached the installs.

### Show

**Page**:
A drawing that the show tool puts beside a session.

**Hidden page**:
A page that is not shown where it was made, because a window on another machine shows it.
_Avoid_: parked page

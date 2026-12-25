# Design

This page gives the reasons for the main choices in muster, the Python engine in `engine/`, and what each choice costs. [Architecture](architecture.md) describes the code, and [setup](setup.md) and [reference](reference.md) cover settings and commands.

```mermaid
flowchart LR
  person([Person])
  surface[Surface]
  engine[muster engine]
  role[Sandboxed role]
  worktree[(Worktree)]
  github[(GitHub)]
  person -->|answers requests| surface
  surface -->|passes answers| engine
  person -->|labels issues| github
  engine -->|starts, stops| role
  role -->|changes files| worktree
  engine -->|commits| worktree
  engine -->|pushes, merges| github
```

| In the diagram | What it can do |
|---|---|
| Person | Starts work, approves a design, answers requests and decides merges. |
| Surface | Shows runs and requests, and runs `muster` commands. Web Home, a coordinator agent and a shell are surfaces. |
| muster engine | Starts roles, runs the test command, commits, pushes, opens the pull request and merges it after the decision. |
| Sandboxed role | Reads and writes the files that its contract names. It has no GitHub login. Only a coder changes code; a planner writes the plan, and a reviewer or debugger writes a report outside the worktree. |
| Worktree | The checkout of the run's branch. |
| GitHub | Holds the issues, the branch and the pull request. |
| Full access agent (not drawn) | Runs as you, with your logins. muster records its work and does not limit it. |

## Agents run in a folder of their own

Each run has its own git worktree and branch, so runs do not change each other's files. The worktree has the repository's own instructions, tests and history, and a person who starts an agent there without muster has the same ones. muster also reads review rules from the repository: `docs/review-lenses.md` on the base branch.

**Cost:** dependencies must be installed in each worktree (the `role_prepare` setting), worktrees must be cleaned up, and two finished branches can conflict. muster starts a run to resolve such a conflict.

## The workflow comes with muster

A repository may have no written process, so muster has one: an approved design, a plan, tests written first, and reviews by an agent that did not write the code. The text for each role is in `prompts/`. Forge's skills use the same standards, so work in a person's session follows the same rules.

**Cost:** no setting replaces this workflow for one repository. A repository can have its own review lenses, reviewer model, command that installs dependencies, and merge and release rules.

## Agents run in terminals

muster starts the ordinary terminal program of Claude Code, Codex, pi or omp in a multiplexer pane. The agent uses the login that the program already has, which can be a subscription. A person can watch the agent in its pane and take over there.

**Cost:** a Sandboxed run needs a multiplexer with terminals: the herdr TUI (the default), the Herdr desktop app, Orca, tmux or Rex. Each has a module of its own in `muster/multiplexers/`, and each agent has one in `muster/`, to keep in step with new versions of those programs. The relay holds an agent with no terminal, for Full access work only.

## Messages go to an inbox

A message to a running agent is a file in its inbox folder (Claude Code, pi, omp) or a request to its app-server (Codex). The agent's program confirms that it accepted the message, and the message says whether a person, a worker or a coordinator sent it. In Full access that sender is a label and no proof: any program that runs as you can write to an inbox.
**Cost:** an agent that was started without an inbox cannot get a message. If no confirmation arrives, muster reports the result as uncertain and does not send again, because a second copy could repeat the work.

## The operating system limits a role

An instruction in a prompt does not enforce a limit, so a role runs in a macOS sandbox. It cannot read your home folder or muster's own files, except its own run's files and the paths in `sandbox_reads`, and it writes only to the folders in its contract (`muster/roles.py`).

**Cost:** Sandboxed runs need macOS and `srt`, Anthropic's sandbox runtime. A role's commands reach no network host, except that a reviewer can reach servers on this machine. Dependencies are installed by a separate command, `role_prepare`, which can reach only the hosts in `role_prepare_domains`. A role can still read the rest of the disk, and a pi or omp role can read the credential it runs on. [Security and disclosure](reference.md#security-and-disclosure) has the details.

## muster commits and publishes

A role cannot write to the git directory. muster runs the test command in the sandbox itself, then commits, pushes and opens the pull request. A coder's report that the tests pass is not enough to publish its work.

**Cost:** a change that passes only with a network or with files outside the sandbox cannot be published by a run.

## The person decides merges

The reviews are done by agents, so by default a person makes the last check. A finished pull request becomes a request with three answers: merge it, send feedback or leave it open. muster merges the commit that was reviewed; if the branch has changed since, GitHub refuses the merge. Questions about stuck work also become requests, so a person can answer without opening the agent's terminal.

**Cost:** work waits until the person answers. Two settings remove the wait: `merge_rule` for a repository and `--mode yolo` for a run. Both need a clean review of the branch's newest commit and no failed or running check. `merge_rule` also needs every changed file to be inside `merge_paths`, and `--mode yolo` needs at least one check that passed. Otherwise the person is asked.

## GitHub identity limits what a role can do

muster uses GitHub identity in three places:

- **Starting work from an issue:** muster checks which account applied the label. Only the configured approver counts, or a bot listed in `auto_approvers` for its own issues.
- **Publishing:** a role has no GitHub login. muster pushes and opens pull requests with your `gh` login, or with the one in `gh_config_dir`. With a separate login, GitHub's permissions and branch rules for that account apply to what a run publishes.
- **Merging:** muster merges with your own `gh` login, not the one in `gh_config_dir`.

**Cost:** a separate login is one more account to set up. It does not limit a Full access agent, which runs as you and can use your logins.

## Records are files

muster keeps runs and requests in files under one folder and needs no database. Most commands read the files, act and end, so a crash loses no state held in memory, and any program that can run a command can use muster. The relay is the exception: an agent without a terminal needs a process that holds it, and `muster serve` stays up to start and find those processes.

**Cost:** a run moves on only when `muster flush` runs, so a step can wait up to about 30 seconds. Processes must take file locks before they write.

## A run stores its state

The state of a Sandboxed run is one field in `run.json`. Earlier versions worked it out from several records, and a crash between two writes left records that did not agree. Now `states.move` saves the change it is about to make, makes it, then saves the new state. The next flush completes a change that was cut off.

**Cost:** each new state or change needs a row in the table in `muster/states.py`. The stored state can differ from the records, for example after a change made by hand, so each flush compares them and reports a mismatch. A Full access run has no stored state: a person's own agent does its steps.

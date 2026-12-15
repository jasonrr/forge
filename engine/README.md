# Muster

Muster is one command, `muster`. It coordinates subscription-backed coding agents in visible terminal
sessions. You start work from a GitHub issue or an ad-hoc request, follow it in the herdr TUI, Orca or the Herdr app, and answer its
questions in Home, in web Home or with `muster decisions`. A coordinator agent reviews the result; you decide whether to merge.

## Install, configure and time it

```bash
uv tool install --editable <checkout>/engine   # the one install
muster configure                               # writes ~/.muster/config.toml; $MUSTER_HOME moves it
muster tick --dry-run                          # checks the setup, launches nothing
```

Then time three commands yourself, with cron or launchd: `muster tick` and `muster flush` each minute, and `muster cleanup` each
five minutes. [Setup](../docs/muster/setup.md#standalone) has the crontab, the requirements and every setting.

## Why use it

- **Use the subscription you already pay for.** Each run is an ordinary interactive Claude Code session,
  so it draws on your Claude plan rather than billing you per API call. How much work that covers depends
  on your plan, your workload and its usage limits.
- **See and take over the work.** The herdr TUI (or Orca, or the Herdr app) keeps each agent in an ordinary terminal pane. Watch it or
  type into it directly, rather than relying only on the factory's status reports.
- **Keep project knowledge with the code.** Agents use the repository's instructions, history and
  tooling, alongside Muster's default workflow. Improvements committed there travel with the repository
  and remain useful when you work without Muster.
- **No leftovers.** Finished worktrees are removed, and unsaved work is backed up first.

The design favors repository-owned practice and a clear human-facing orchestration layer. It is an
opinion, not a claim that every project should work this way. See [why this design](../docs/muster/design.md) for
the rationale, today's hybrid and the intended direction.

Muster runs four agents: **Claude Code** (the default), **Codex**, **pi** and **omp**. Each run is a plain terminal pane (herdr TUI,
Orca or the Herdr app) started with the `agent_kind` setting or `--agent`. Claude Code is the most complete; the others
are in [Codex, pi and omp](../docs/muster/setup.md#codex-pi-and-omp).

## How a run goes

1. **You start it:** label a GitHub issue (`agent-ready` by default), or ask your coordinator agent for the work.
2. **Muster launches it:** a new git worktree and a terminal pane (herdr TUI, Orca or the Herdr app), Claude Code with a brief, and a run record
   (the engine makes its id).
3. **The agent asks you:** questions and permission prompts arrive in Home, web Home and `muster decisions list`. A feature starts from a design you approved with your coordinator.
4. **It opens one pull request.** The coordinator agent reviews it and recommends merge or send-back.
5. **You decide:** Merge, send feedback to the agent, or leave it open.
6. **You activate it:** a merge is not activation. A `blocked` row gives you the checked steps to install or
   deploy the change (including any change outside the pull request), how to check it is live, and how to roll
   it back. Run them, or ask the coordinator agent to.
7. **Muster cleans up** the worktree after the merge.

To install and configure Muster, see [setup](../docs/muster/setup.md).

## Start work

### From a GitHub issue

Use this for work you have already written up. Apply the approval label (`agent-ready` by default) to an issue in a configured
repository. Only the GitHub account you configured as the approver can start work this way; a label from
anyone else is refused.

Within a minute Muster looks at the issue. A bug starts a Sandboxed bug run on branch `muster/<issue number>` (the prefix is configurable): a debugger finds the root cause. Any other issue gets a "design needed" row: write the design with your coordinator, and a run starts from the approved file. When the configured agent kind cannot be shut in on your multiplexer, nothing starts and the issue gets a "start needed" row, with the button "Start it with Full access" in Home.

A monitoring bot, such as an error tracker, can also start work on its own issues:
see [automatic approvals](../docs/muster/setup.md#automatic-approvals).

### Ask for it (ad-hoc run)

Use an ad-hoc run when you want a coding agent to do something now, without first writing and labeling a
GitHub issue. Tell your coordinator agent what you want and in which repository:

> Start a muster run in ~/Code/app: add a `--json` flag to `app export`. Keep the text output as it is.

The coordinator agent writes your request into a brief and launches the run. A new branch (`feat/…`,
`fix/…`, `chore/…` or `deps/…`), worktree and pane open, and the coordinator agent tells you the run's id. Questions
and permission prompts arrive as for any run.

A request that starts a run needs something written: a plan, an approved design, a bug report, or a brief with `--role coder --verify <command>` or `--role debugger`. A brief with no `--role` is refused. You review one pull request into the
repository's base branch.

Command and flags: [`muster launch`](../docs/muster/reference.md#ad-hoc-runs).

### Research without a pull request

Ask your coordinator agent for research or analysis in a terminal pane (herdr TUI, Orca or the Herdr app), and it opens an analysis workspace. No
run tracks it, and cleanup closes it once it has been quiet for 30 minutes, without deleting any file.
See [analysis workspaces](../docs/muster/reference.md#analysis-workspaces).

## From another harness

Claude Code, Codex and MausBot can direct muster: any harness that can run a shell command can. See [setup](../docs/muster/setup.md#standalone).

- Start a run with `muster launch`.
- Poll `muster decisions list --json` for questions, permission prompts and work awaiting review.
- Answer with `muster decisions answer`.
- Review a finished build with `muster recommend`.

The coordinator skill is `coordinate`, shipped with the forge plugin: install forge in the harness. Nothing is
copied into `~/.claude/skills`. Remove any `escalation`, `dispatch` or `review-standard` folder you linked there by hand.

## What you decide

Every decision is a request with buttons in Home or web Home, and `muster decisions answer` answers it; you can also answer in the pane.

- **Questions** from the agent: tap an option or answer in your own words.
- **Permission prompts:** Allow once or Deny. Nothing is allowed for a whole session, and an unanswered
  prompt is denied.
- **Designs:** you write a design with your coordinator agent, which then starts the run. No code is written for a
  feature before you agree on the design.
- **Pull requests:** the coordinator agent reviews the build and says what a merge triggers and what is left
  after it. Merge, send feedback to the same agent, or leave it open. A merge is a squash of exactly the
  reviewed commit, made with your own `gh` login.
- **Activation:** after a merge, the run's activation row holds the steps. Merging authorizes none of them; your
  agent runs them only when you ask, and records the result as verified or as reported by you. See
  [activation after merge](../docs/muster/reference.md#activation-after-merge).

Each run also has a one-line `text`, in Home and in `muster status --json`, that shows whether it is working, quiet or waiting
for you.

## Cleanup

Muster removes a worktree once its pull request is merged and its panes have been quiet for 30 minutes.
The branch is kept. Uncommitted or unpushed work is backed up first, and a worktree whose state cannot be
backed up faithfully is kept, with a request telling you why. See [cleanup](../docs/muster/reference.md#cleanup).

If a launch fails, the run's row says why; fix the cause and run `muster recover <card>`. See
[recovery](../docs/muster/reference.md#recovery).

## Safety

- **You are the control.** Nothing merges, releases or rolls back without your tap unless the repository's
  settings say `by-itself` for that step (`merge_rule`, `release_rule`, `rollback_rule`), and the coordinator agent
  only recommends. When the deploy branch is the base branch, the merge is the release. A repository that sets
  no rule and no deploy branch behaves as before. See
  [merge, release and the live check](../docs/muster/setup.md#merge-release-and-the-live-check).
- **A Full access run is not sandboxed.** Its agent runs as you and muster only watches it. A Sandboxed run is shut in by the operating system.
- **GitHub access is configurable.** An agent uses your `gh` login by default; `gh_config_dir` can
  give it a restricted identity. GitHub permissions constrain that identity's repository operations,
  not the agent's local access. Merges use your own login, on your explicit decision or by a rule you set.
- **Issue text is data.** It never enters the agent's instructions.
- **Only you answer.** A request is answered in Home, in web Home or with `muster decisions answer`, or by you at the dialog in the agent's pane. An agent in a pane cannot run `muster decisions answer`, an agent in a relay cannot answer a permission request with it, and the coordinator agent answers only when you ask it to.
- **On error, nothing is allowed.** A permission prompt Muster cannot handle falls back to the pane's own
  dialog.

Full list of what Muster reads, writes and registers: [security and disclosure](../docs/muster/reference.md#security-and-disclosure).

## Documentation

- [Setup](../docs/muster/setup.md): requirements, install, every setting.
- [Reference](../docs/muster/reference.md): commands, run details, run ids, recovery, cleanup, prompts, security.

## Development

```bash
cd engine && uv sync        # once: makes engine/.venv
bash scripts/test-engine.sh   # from the repository root; it runs pytest inside engine/
```

The script runs pytest with `engine/.venv` and exits 1 when that has no pytest.

For how the code is organized, which process runs what, and where state lives, read
[`docs/muster/architecture.md`](../docs/muster/architecture.md).

The tests are fully mocked: `tests/fake_herdr.py` stands in for `herdr` and `gh`, and `tests/fake_orca.py` stands in for `orca`. The rules for changes under `engine/` are in [`AGENTS.md`](AGENTS.md).

## Repository docs

- [`docs/muster/architecture.md`](../docs/muster/architecture.md): the module map, the two processes, where state lives,
  and how to trace a launch or a hook.
- [`docs/learnings.md`](../docs/learnings.md): lessons from past work. Agents read it before planning.
- [`docs/review-lenses.md`](../docs/review-lenses.md): the lenses this repository's reviewers use.
- [`docs/plans/`](docs/plans/README.md) and [`docs/decisions/`](../docs/decisions/): historical
  designs and decisions, not descriptions of current behavior.

## License

MIT. See `LICENSE`.

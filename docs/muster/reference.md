# Muster reference

Code paths in this file (`muster/`, `prompts/`, `tests/`, `scripts/`) are relative to `engine/` in `jasonrr/forge`.

Details behind the [README](../../engine/README.md): commands, the rules each step follows, cards, recovery,
cleanup, prompts and what Muster touches on your machine. For installation see [setup](setup.md); for
chat behavior see [channels](channels.md).

- [Commands](#commands)
- [Starting work](#starting-work): [issue runs](#issue-runs), [ad-hoc runs](#ad-hoc-runs),
  [analysis workspaces](#analysis-workspaces), [duplicate reports](#duplicate-reports)
- [During a run](#during-a-run): [how the builder works](#how-the-builder-works),
  [questions and permissions](#questions-and-permission-prompts), [design approval](#design-approval),
  [build review and merge](#build-review-and-merge)
- [Cards](#cards) · [Recovery](#recovery) · [Cleanup](#cleanup) · [Prompts](#prompts) ·
  [Security and disclosure](#security-and-disclosure) · [Decisions (standalone)](#decisions-standalone)

## Commands

You run few of these by hand. Cron runs `tick`, `cleanup` and `flush`; your Hermes agent runs `launch`,
`open`, `recommend` and `recommend-design`; the agent and its hooks run `hook`. `recover` is yours.

| Command | Run by | What it does |
|---|---|---|
| `hermes muster tick [--dry-run]` | cron, every minute | Starts newly approved issues. `--dry-run` checks the setup and launches nothing. |
| `hermes muster launch --cwd <dir> [--branch <type>/<name>] --title "<title>" --brief <file> [--base <branch>] [--model <model>] [--agent claude|codex|pi|omp] [--role coder|debugger] [--verify "<command>"] [--plan <file> | --design <file> | --bug <file>] [--issue <n>] [--mode ask|auto|yolo]` | Hermes agent | Starts an [ad-hoc run](#ad-hoc-runs). `--brief`, `--plan`, `--design` and `--bug` are alternatives: give one of the four. `--branch` may be left out only with `--issue`. `--mode` goes with `--plan`, `--design` or `--bug`. |
| `hermes muster open --cwd <dir> --label "<label>"` | Hermes agent | Opens an [analysis workspace](#analysis-workspaces). |
| `hermes muster recover <card> [--resend] [--adopt]` | you | Retries a failed launch. See [recovery](#recovery). |
| `hermes muster cleanup [--dry-run]` | cron, every 5 minutes | Removes finished workspaces. `--dry-run` reports what it would do. |
| `hermes muster flush` | cron, every minute | Delivers hook events a pane could not deliver itself. |
| `hermes muster recommend <run card> --pr <url> --head <sha> --choice merge\|send-back\|nothing --review <file> --activation <file> [--summary <file>] [--feedback <file>]` | Hermes agent | Records the build review you decide on, with its checked activation handoff. |
| `hermes muster recommend-design <run card> --proposal v<n>:<sha> --choice approve\|revise\|judgment --review <file> [--summary <file>] [--feedback <file>]` | Hermes agent | Records the design review you decide on. |
| `muster track --cwd <dir>` | forge's hook | Makes the record of a Full access run for a linked worktree (kind `full-access`) and prints its card; makes nothing outside a linked worktree. Always exits 0. Forge's hook script runs it only where `routing: on`. |
| `hermes muster hook <event> [--card <card>]` | agent and its hooks | Events: `notification`, `prompt`, `stop`, `session-end`, `permission`, `ask` (hooks; `ask` marks a Full access session as asking: a `PermissionRequest`, a `request_user_input` tool call that ended, or a dialog or approval that the pi or omp extension saw open); `done <PR url>`, `propose <file>`, `duplicate <n> same\|different` (builder). |
| `muster reply <card> --text <text>` | Home | Types the human's text into the terminal of a Full access run's agent (one line: each run of white space becomes one space). Prints one line: `Sent to the agent.`, `Sent to the agent. It works now and takes the message when its turn ends.` (both exit 0), or `Not sent: …` / `Delivery could not be confirmed: look at the agent's terminal` (exit 1). Refused while the run has an open question or permission request, or at any run state but `waiting`, `working`, `idle` and Codex's question. |

To read any card: `hermes kanban --board <board> show <card> --json`.

## Starting work

### Issue runs

1. The approver applies `label` (default `agent-ready`) to an issue in a configured repository.
2. Within a minute, `tick` checks the issue's timeline: the newest event for the label must come from
   `approver_login` with `approver_id`. A label applied or re-applied by anyone else refuses the issue.
   Each approving label event makes one run card, so re-applying the label later starts a new run.
3. Muster creates a worktree (herdr's, Orca's or herdr-core's) on branch `<branch_prefix><issue number>`, cut from the base branch,
   starts the run's agent (Claude Code, Codex, pi or omp; `agent_kind`) in it, and submits the brief as its first prompt. Issue text never enters the brief:
   the builder reads the issue with `gh` and treats it as data.
   Muster installs no dependencies, in this route or the ad-hoc one. The brief's "Dependency setup" section
   makes setup the builder's job: it finds the repository's own setup, waits for a run already going in the
   background (a post-checkout or SessionStart hook's) instead of starting a second, confirms it succeeded
   before a test or build needs it, and asks you about a failure as setup trouble, not as a finding. A
   repository whose post-checkout hook installs synchronously still holds up `herdr worktree create` until
   that hook ends, because herdr runs git, and with it the hook, before it answers.
4. The builder comments "Picked up by muster." on the issue and works it.
5. It opens one pull request whose body ends with `Closes #<n>`, then runs `hermes muster hook done <PR url>`.
   Muster accepts it only if `gh` names the run's branch as the pull request's head. The run card is
   completed, and your Hermes agent [reviews the build](#build-review-and-merge).

Issues opened by a bot listed in `auto_approvers` can be approved by that bot; see
[setup](setup.md#automatic-approvals). A bot re-applying `label` starts a new run, as yours does;
re-applying only its own label does not. When no entry matches, only you can approve.

Steps 3 to 5 are the old builder's route. With an agent kind that has roles (`claude` or `codex`), a labelled issue
starts a sandboxed run instead, shut in:

- A bug (the `bug_label`, or an automatic approval) gets a `--bug` run on the issue's own card, with the issue as
  quoted data: a debugger finds the root cause, then the coordinator leaves it or hands the fix on.
- Any other issue starts nothing. Muster records it in `<intake dir>/<card>/needed.json` and opens a "design
  needed" card (key `design-needed:<card>`) that wakes the coordinator, which tells you. Write the design with the
  coordinator, then it runs `muster launch --design FILE --issue N` on the issue's card.
- The approval rule, the card key, the tick lock and the duplicate hold are unchanged: who may label is still the
  control.
- A tick skips an issue whose card already has a launch record, a run, or a "design needed" record whose cue card
  was sent; a record a killed tick left half done is finished by the next tick. It skips an issue that a live run
  (card ready or blocked) already names before making any card. A run whose card is done does not mute a deliberate
  relabel: while that run still holds the issue's branch, the new bug run gets its own, `fix/issue-<n>-<card>`.
- A label event that a run was started under never starts another, whatever became of that run (done, retired by
  cleanup, archived): only a new label event does. That is a bug run (`<intake dir>/<card>/started.json`), or a design
  run that took the event's "design needed" record (`<intake dir>/<card>/needed.json`, `launch --design --issue`).
- A "design needed" record whose issue left the open labelled list, and that no run took, is closed: both cards
  archived, the record removed. So is an older record of the same issue when a relabel starts a bug run or opens a
  newer record.
- The issue's card is subscribed before anything else is tried, so a block on it reaches you.
- A failed run start blocks the issue's card, and the block says how to retry: `muster recover <card>` when the run
  was registered, otherwise remove the label, wait one tick (which closes a "design needed" record), and apply it
  again, which is a new label event and so a new card.

### Ad-hoc runs

Your Hermes agent's `muster:coordinate` skill writes your request to a brief file and runs
`hermes muster launch`. The details:

- **Branch:** must match `(feat|fix|chore|deps)/<name>`, with a name of lowercase letters, digits, `.`,
  `_` and `-`. Each branch can be used for one run only.
- **Base:** `--base`, else the repository's `@base` in `repos`, else origin's default branch.
- **Model:** `--model`, else `agent_model`; for a role or pipeline on a kind other than claude, `haiku`/`sonnet`/`opus` go through `model_names` (an entry for that agent, `codex:sonnet=…`, wins over one for every agent).
- **Agent:** `--agent`, else `agent_kind`. A role (`--role`, `--plan`, `--design`, `--bug`) on pi or omp needs the multiplexer herdr-core, `role_agent_domains`, a provider/model, and a credential for that provider in the harness's own store (omp: a login or an API key; pi: an API key); otherwise it is refused before any card.
- **Output:** the run as JSON (exit 0), or the reason on stderr (exit 1). A failed step blocks the card;
  the retry is yours with `recover`.
- **Brief:** your brief, then a footer naming the card, branch and base, the same "ask the human" and
  "how to work" text issue runs get, and the rule never to push to the base, merge, deploy or force-push.
  A brief that already states the approach and scope counts as the approved design.
- **Completion:** the builder does not report it. Each time its turn ends, Muster checks GitHub. The run
  is finished when exactly one open or merged, non-draft pull request goes from the branch
  (never a fork's branch of the same name) into the base, its head is the worktree's HEAD, and no tracked
  file has uncommitted changes. If the builder sits idle for 10 minutes without that, a wait card tells you.
  That card closes when its pull request closes. If you reopen the pull request and the builder is still idle, a new
  card tells you within about 10 minutes.

#### Roles

`--role coder --verify "<command>"`: the agent can read and write its worktree and nothing else, has no network
and no GitHub login. When it ends a turn, the next flush (within a minute) stages what it changed, then runs the
verify command inside the same wall. If it passes, muster commits what was staged, pushes the branch and opens the
pull request; the card then completes as any run's. If it fails, nothing is published and nothing tells the agent:
you are paged after ten idle minutes with the line of the command's output that says why it failed (secrets
hidden). The page names `<data dir>/runs/<card>/verify.log`, which holds the command's whole stdout and stderr
(GitHub tokens hidden). A pipeline's check writes the same file.

`--role debugger`: the agent cannot change the worktree and has no Edit tool (on Claude Code, pi and omp; on Codex the profile alone walls file edits); file writes reach only its
`scratch` and cache folders. It is finished when
`root-cause.md` and `repro.sh` exist in the run's `scratch` folder (`<data dir>/runs/<card>/scratch`); the card
completes with the report's path. No pull request is made. Its worktree and branch stay until you remove them.
The agent wrote `repro.sh`: read it before you run it.

A role pane's Claude starts with nothing inherited from your terminal: no variable your shell or its rc files export
reaches it or its commands. Its environment is `PATH`, `HOME`, `TERM` and `LANG` from the pane's shell, muster's
own (`MUSTER_HOME` or `HERMES_HOME`, `MUSTER_PANE`), empty `GH_TOKEN` and `GITHUB_TOKEN`, git pointed away from
your config (`GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1`), and caches and config in the run's own folder
(`XDG_CACHE_HOME`, `XDG_CONFIG_HOME`, `npm_config_cache`), plus what Claude Code and its sandbox set themselves.
On Claude Code, every shell command the agent runs has the worktree's `.venv/bin` and `node_modules/.bin` first on `PATH`, in the
order the verify command has them, so a command finds the same program in the pane and in muster's check. Muster
writes that `export` to `<data dir>/runs/<card>/env.sh` and passes it as Claude Code's `CLAUDE_ENV_FILE`, which
Claude Code runs before each Bash command. Claude itself is still found on the pane shell's `PATH`, so a
`claude` that the repo's dependencies install cannot replace it. Claude's sign-in is read
from the macOS Keychain, so none of it has to be exported. `env.sh` also sets `TMPDIR` to the run's `cache/tmp`, so a Claude role's commands have a temp folder inside the wall. A Codex role pane also gets `TMPDIR` (the run's `cache/tmp`) and `CODEX_HOME`. `CLAUDE_ENV_FILE` is Claude Code's alone: a Codex role is told to run the worktree's tools by path. A pi or omp role pane gets `TMPDIR`, `MUSTER_EVENTS` and its session's agent directory (`PI_CODING_AGENT_DIR`; omp also `PI_CONFIG_DIR`), and pi `PI_OFFLINE=1` and `PI_SKIP_VERSION_CHECK=1`; it is told to run the worktree's tools by path.

`--role reviewer` is not a launch flag; only a pipeline run starts one. It has the debugger's wall (reads the
worktree and git, writes only its `scratch` and cache folders, no network, no Edit tool) plus loopback: it can
reach every port this machine serves on loopback, also a server running outside the wall. Its model is
`reviewer_model` (default `sonnet`, per repo, see [setup](setup.md#roles)).

`--role planner` is not a launch flag either; a `--design` run starts one. It reads the worktree and git and writes
only `docs/plans/` and its `scratch` and cache folders. It has no network, loopback included. It writes the plan
the design calls for and no code.

What the wall does not cover:

- A role can read the disk outside your home folder and muster's own folders. Anything a coder can read can end up
  in the commit muster pushes.
- Muster publishes every change that `.gitignore` does not cover, except paths that were untracked before the
  agent started and what the verify command left untracked. A file the agent creates and the repo does not ignore is in the pull request.
- A role cannot ask you a question. It writes `BLOCKED.md` (worktree root for a coder, `scratch` for a debugger)
  and stops. A blocked coder's note opens a question with the whole note, which Home or `muster decisions answer`
  answers: your words are typed into its pane, and `Stop the run` archives it. A debugger's note pages you after ten
  idle minutes with its first line.
- The verify command must finish within 300 seconds. On a timeout muster stops the runtime; a process the command
  left behind may keep running inside the wall.
- Muster commits what was staged before the check. A coder still working while the check runs can make the
  commit differ from what was checked. Review the pull request.
- The push uses HTTPS with the bot's `gh` login. A clone whose `origin` is an SSH URL pushes with your own SSH
  key instead, as a builder's push does. Git LFS is not supported in a role run.
- Removing a finished run's worktree (cleanup) runs git in it with no extra guard: it relies on the wall having
  kept the worktree's `.git` file intact.
- Issue runs (the label) have no roles yet.
- A pi or omp role can read the credential it runs on (the harness needs it in its process) and could write it into a file it commits: an omp login's access token, which expires and cannot be renewed from inside, or an API key; use a scoped key. Its event files are untrusted: muster reads only an event name, a prompt and a session end's reason from them.
- A pi or omp role has a terminal (`allowPty`), and srt opens `/dev/ptmx` and every `/dev/ttys*` for reading and writing with it, so a shut-in pi or omp role could write into another terminal window of yours. Nothing stops that.

#### Pipeline runs

`--bug <file>` starts a run for a bug report. A debugger that is shut in finds the root cause, and one request with the
header `Root cause` shows it to you: it takes `Fix it`, `Leave it` or a typed note. `Leave it` ends the run with
nothing built. `Fix it`, or a note, makes the root cause the design, and the run goes on as `--design` does.

`--issue <n>` ties a run to an open issue; it goes with `--design`, `--plan`, `--bug` or `--role coder`. Every
pull request body of the run ends `Closes #<n>`, so the merge closes the issue. `--branch` may be left out: the
branch is then `<branch_prefix><n>`. The run takes the issue's open "design needed" card when there is one (a done
or archived card is not open); the launch is refused if that card already has a run, or if another run that is not
archived holds the branch. With
`--bug`, the issue's text and comments are quoted to the debugger after the report, read once at launch; no other
start is given issue text.

`--design <file>` takes an approved design (`docs/decisions/<file>.md`) and starts with two steps before the
task loop. `plan`: a walled planner writes `docs/plans/<file>` in the worktree. `plan-review`: two walled reviewers
read it side by side. Findings that block send the plan back to a new planner, for up to three fix rounds. In a fix
round, the run's `text` in `muster status --json` says, for example, `plan fix round 2 of 3`. After a fix
round, one reviewer rechecks the revised plan: it confirms those findings are fixed and reports anything else only when
the revision broke it or it is a p1, as a task's review does after its fix round. When the
plan holds, muster commits the design and the plan, opens the draft pull request, and the tasks run as with
`--plan`. The p3 notes since the last full review go in one pull request comment, after a recheck or a Skip too. You
approve the design, not the plan. A stuck plan asks once with Retry, Skip and Stop; at the plan review, Skip
accepts the plan as written (the pull request then stays a draft); with no plan yet, Skip ends the run as Stop does.

`--plan <file>` takes a plan in forge's format: each `## Task N` has a Model and a Verify command, and a task with
no Verify is refused before any card exists. Muster's first commit, `plan: <name>`, holds the plan and the design its
header names (the line ``**Design:** `docs/decisions/<file>.md` ``, when that file is in the clone and matches the
base's copy). It pushes and opens the draft pull request before task 1's check has run, and the checklist links each
task to the plan. The launch JSON gains `plan` and `design`, the paths on the branch.
When a `--plan` or `--design` launch (or its `recover`) has worked, muster removes those files from the clone. A file
that git tracks or ignores, or that was edited since, stays. The run's folder keeps a copy, and a run stopped before it
has a pull request says where. A file `.gitignore` covers is
not committed: an ignored plan is not linked, and the Deviations bullets for an ignored design are a pull request
comment. A launch is refused when the plan or the design is on the base with different text. An edit task 1's coder
makes to either file is not in that first commit; it is in task 1's own commit, where its reviewer sees it.
Muster, not an agent, runs the loop (`muster/pipeline.py`). Per task:
a walled coder, muster's check and commit (the first push opens a draft pull request whose body is a checklist), a
walled reviewer and up to three fix rounds. The first review of a task reads the task's whole diff. A review after a fix round is handed the blocking findings of the review before it and reads only the fix (`git diff <the commit that review read>..HEAD`): it confirms each finding is fixed and reports anything outside the fix only when it is a p1. What a later full sweep of the task would have found is left to the branch review. When a review still reports findings after the third fix round and none is a p1, muster opens one GitHub issue, `[p2] <run title>, task N: findings left at the round limit`, posts its link as a pull request comment, names it in the task's Deviations bullet, quotes its findings to the branch reviewers so they are not reported again, ticks the task and goes on. With a p1 open, or when the issue cannot be opened, it asks you. Then reviewers read the whole branch, one lens each, three at most.
Every lens in `docs/review-lenses.md` is read; with more than three, the first three in file order run and the
findings comment names the rest on a line `Lenses not run: <names>`. A repo with no lens file gets correctness,
invariants and simplicity, and simplicity findings rank no higher than p2. The per-task reviewer's default leaves simplicity out, since a p2 there
sends the task back. One fix round follows for p1 findings.
Findings are posted as pull request comments. At the end muster removes the plan from the branch when the branch added
it, and writes one `- T<n> commit <hash> — deviation: … — not fixed: …` bullet per task, plus one for the review's fix
round, under `## Deviations` in the design (as one pull request comment when the run has no design file in the
worktree). It commits only those paths as `Remove the plan; record deviations`, then marks the pull request ready. It gives GitHub a few seconds to show the push before it checks the pull request, and it asks you instead of recording when the plan or the design has changes that are not committed; Skip there leaves the pull request a draft on a blocked card that says the record was not made, and skips no review. The
card completes like any build; a coder session stays open so a send-back still works. A run with skipped work does
none of this: its pull request stays a draft with its plan. It can still be recommended for merge: `muster recommend` accepts that draft, the card says what was skipped and that the plan file is still on the branch, and Merge marks the pull request ready before it merges. It cannot be sent back: no agent is left, so its card has no send-back choice and a typed reply is refused (a fresh card follows). Merge waits for GitHub to settle the merge state after the ready mark, and completes the run's card once the pull request is merged. If git or the push fails while muster records this (someone
else pushed to the branch, say), muster asks you instead of retrying on its own.

A stop that is a session's or the network's trouble, not the work's, is retried once before muster asks you: a session
that did not start or ended before its step was done, a reviewer or debugger that left no usable result, and a failed
publish. The retry is what the Retry button does, it is written to the flush log, and a second failure of the same
step in the same task asks you and says the step was already retried. A dialog in a session, a blocked role and the
round limit with a p1 open still ask at once. A session whose turn ended is acted on by the next flush; when its
harness reported no turn end, muster takes it as ended at the second flush that shows it idle, when no tool ran in between: about a
minute after its stop. Standalone `muster flush` flushes, waits 30 seconds and flushes again, so a once-a-minute timer checks every half
minute; `muster flush --once` does not. A Claude Code session whose screen shows its own "Waiting for API response · will retry in" line
at two flushes in a row has lost its connection while its multiplexer still shows it working: muster replaces it under the same one-retry rule
(on herdr and herdr-core: the multiplexers muster reads a screen from; measured on herdr-core). A pi or omp session sends a heartbeat every 10 seconds while its model streams or a tool runs; one its multiplexer shows working, with none for a minute, has lost its connection too (measured on omp). A failed publish of the final record is not retried: it asks.

A stuck step (three rounds used, a `BLOCKED.md`, a failure a retry will not fix) opens one request to you with
**Retry**, **Skip** and **Stop the pipeline**. After "publishing failed" on a task or on the branch fix, Retry checks and publishes the same work again and starts no agent (unless there was nothing to publish); typed text still starts a fresh one. Typed text is a retry with that text as a note. The note is in every later brief of that task until the task ends or is skipped, and its reviewer is told that the note holds where it and the task differ.
Skip leaves the pull request a draft and blocks the card with what was skipped. Answer it where you answer any
question (chat, or `muster decisions`).

**An orchestrator that decides for you.** `--mode ask` (the default, and every run before this) starts none. At `auto` the first question about stuck work (a role blocked, a task or the branch still failing after its rounds, a coder that changed nothing, a pull request not finished) starts one more agent, shut in like the others, in its own tab, until the run ends. It is given each question in `<run>/orchestrator/question-<n>.md` and answers in `answer-<n>.json`. Muster checks its choice and, when the mode allows it, answers the request as a tap would, with `by: orchestrator` and its reason in the request's audit trail. You are not asked while it holds a question. You are asked, with its lines above the question, when it chooses "ask", chooses what the mode does not allow, writes a file muster cannot use, does not answer within 10 minutes, shows a dialog in its tab, its session fails twice, or it already answered that step of that task twice. Your own answer wins whenever it comes first. At `yolo` it also answers a plan still failing its review, the root cause (Fix it or Leave it; never Roll back, and never for a release that is not live), and the finished pull request: it merges only when the pull request has checks and every one passed, the branch review was clean at that commit and the change stays inside `merge_paths` when the repo sets them, through the same merge a tap makes; it sends back once per run; a merge is not a release. A session or the network failing twice, a dialog, an unpublished final record, Roll back, Release and Not live stay yours at every mode.

A pipeline run keeps these in `<data dir>/runs/<card>/`: `run.json` (`"pipeline_state"`: the task list, the current step, the
sessions and the open request; `"state"`: the stored run state, with `"problems"`; `muster recover <card> --state <name>` names a run's stored state, and a read run takes only the name its records read), `plan.md` (the plan as given or, for `--design`, as accepted), `design.md` (the design: for `--design`, and for `--plan` when its header names one in the clone), `settings-<n>.json` (the Claude Code settings of
session `n`), `scratch/findings*.json` (what each reviewer wrote last) and `findings.jsonl` (every round's findings, one line a
round: the time, the step, the task and the findings), `orchestrator/` (its questions and answers) and `orchestrator.jsonl` (one line per answer or hand-up). The answers are posted as one pull request comment when the run ends.

A repo that names a deploy branch has one record, `<data dir>/release/<owner>__<name>.json`. Its keys are `repo`,
`branch` (the deploy branch), `base`, `since` (when the rules were first read), `live` (the last commit checked live),
`standing` (the request for held changes), `moving` (a branch move under way), `deploy` (the last release and how it
ended), `refused` (why the last move was refused) and `changes`, plus `declined` (the commits a Don't release answer
was shown, emptied when the deploy branch changes), and `reverted` and `reverts` after a roll back. Each
change has a `state`: `merged`, `asked`, `held`, `unreleased` (the human tapped Don't release; the next release
carries it), `deploying`, `live`, `released` (no live check), `not-live`, `rolled-back`, `never` (this repo does not
release it) or `closed` (the run ended with nothing merged to release).

### Analysis workspaces

For research that ends in no pull request, your Hermes agent runs
`hermes muster open --cwd <dir> --label "<short label>"`. It opens a herdr workspace that Muster records
and prints `workspace`, `pane` and `terminal` as JSON. No card tracks it. Cleanup closes it after every
pane has been quiet for 30 minutes; closing deletes no file. On Orca, `open` adds the folder to Orca and
opens a terminal titled `muster-…` in it, then prints the same three fields. Closing closes only that terminal;
Orca's CLI cannot remove a folder project, so the folder stays listed in Orca.

### Duplicate reports

Error trackers often file several issues for one incident. Before an automatic approval launches, Muster
makes one model call through Hermes (auxiliary task `muster_dedupe`) comparing the issue with the
repository's live issue runs. The model can only name one of those runs, or none.

- **No duplicate, or any failure** (no model, timeout, unusable answer): the issue launches normally. A
  failure is noted on its card ("dedupe check failed").
- **Possible duplicate:** the issue's card is blocked with "Possible duplicate of …; not dispatched" and
  gets no worktree. Once the live run's agent is idle with no question open, Muster hands it the
  question. The agent decides:
  - **Same incident:** it comments on the report, adds `Closes #<n>` to its own pull request, and runs
    `hermes muster hook duplicate <n> same`. When that pull request merges, GitHub closes the report and
    the held card is archived.
  - **Different incident:** it runs `hermes muster hook duplicate <n> different`, and the next tick
    launches the report after checking its approval again.
- **You can decide instead:** `hermes muster recover <held card>` launches the report; closing the issue
  drops it. A reopened issue is not dispatched again on its old approval.
- **Notices:** the block pings you once, and at most one more card follows if the live agent is gone or
  nothing was answered within 24 hours.

Issues you labeled yourself are never checked.

## During a run

Each flush checks every Sandboxed run against the table of run states in `engine/muster/states.py` (the only copy). A run whose records fit no state, or that stays in a state past its limit with nobody to act, gets one notice card. muster repairs nothing. After any change to a state or a move, run `bash scripts/test-engine.sh tests/test_state_walk.py -v`: it drives a real run through every move of the table.

### How the builder works

Every brief includes the house workflow, [`prompts/builder-workflow.md`](../../engine/prompts/builder-workflow.md),
unless `workflow_prompt_file` replaces it:

- **Bugs:** reproduce, find the root cause, write a failing test, fix at the source. An architectural or
  multi-file fix is handled like a feature.
- **Features:** read the code, then write a short design: problem, approach, what was cut and why, open
  questions. **You approve the design** before any code is written.
- **Plan:** after approval, the builder writes a step-by-step plan to `docs/plans/YYYY-MM-DD-<slug>.md`
  and a fresh sub-agent attacks it until it holds. You are not asked to approve the plan.
- **Build:** tests first. A sub-agent reviews each task, and a fresh one reviews the whole branch, using
  the repository's `docs/review-lenses.md` if it has one.
- **Pull request:** one. Its body lists every review finding with severity, verdict and outcome, the
  probe log, the test and lint commands run, and any deviation from the plan.
- Trivial one-file changes skip the design and the plan.

### Questions and permission prompts

A Claude Code builder asks with its AskUserQuestion tool, because a plain-text question pings no one. A Codex, pi or omp
builder has no dialog muster can answer, so it asks by running `hook notification` with the question as a here-document.
Each pane's hooks call `hermes muster hook`: Claude Code's settings file, Codex's `-c hooks.…` flags, or the extension
that pi and omp load. When a dialog waits for you, Muster opens
a wait card and records a decision request under `<data dir>/decisions/`, and the gateway shows it to you.
Answer in chat or in the pane; the first answer wins.

- **Permission prompts** are decided once each; there is no "allow for the session". An unanswered prompt
  is denied and the builder is told why. A subagent's prompt works the same way and names the subagent;
  while Muster waits, the pane cannot answer it.
- **Full access runs:** `muster hook permission` from a Full access worktree holds the dialog as a request on the run's card (kind `question` or `permission`) until Home or the pane answers. There is no deny after 10 minutes: the hook waits as long as a question does, then ends with no output. A subagent's prompt is reported, not held.
- **Fail closed:** if anything goes wrong, such as the gateway being down, the hook makes no decision and
  the pane's own dialog decides. Muster never allows anything on error.
- **When Muster cannot deliver a question itself,** the wait card pings you the ordinary Hermes way.
- Every request keeps an audit trail of its status changes with times and results.

`<data dir>` is `$HERMES_HOME/plugin-data/muster`.

### Design approval

1. The builder writes its whole design to a file and runs `hermes muster hook propose <file>` (an ad-hoc
   builder adds `--card <card>`). Each distinct text becomes the next version, `Proposal v<n> <sha>`,
   saved as a card comment and as `<data dir>/runs/<run card>/proposals/v<n>.md`. Earlier versions are
   kept. A proposal is capped at 48 KB, and GitHub tokens in it are redacted.
2. The builder asks with AskUserQuestion, with the header `Approval`. Muster refuses that question, and
   tells the builder why, if no version has been saved, the saved version was already put to you, or
   another wait card is open.
3. Each version wakes your Hermes agent to review it. You get its review, the full design, and a card with
   **Approve design v<n>**, **Send revisions to builder** and **Leave pending**. Until the review
   arrives, the builder's question says your agent is reviewing; you can still approve without its review.
4. One decision is made per version. A tap made before the builder asks is kept and given to it when it
   asks about that version; a newer version cancels it. If you answered the builder's question first,
   that answer stands. A tap never acts on another version.

Your Hermes agent cannot answer the builder's question itself.

### Build review and merge

When the pull request is ready, the run's status message says "<coordinator> is reviewing PR #<n> · nothing
to decide yet" (no separate ping). Your Hermes agent reads the diff, the surrounding code, the checks, the agent's review log and
the production note, and records one recommendation: merge, send back, or nothing. It also checks the
pull request's `## Activation` section against the diff and records the checked handoff. You get its full
review, then a decision card whose summary (at most 900 characters) says what a merge triggers ("Merge
triggers: …") and what is left after it ("After merge: …").

- **Leave PR open** records your choice.
- **Merge** first re-checks that the pull request is still the run's own (same branch, base and
  repository, not a fork or, unless the pipeline finished with skipped work, a draft), that its head is the reviewed commit, and that GitHub reports it
  mergeable (`mergeStateStatus` CLEAN, HAS_HOOKS or UNSTABLE). Required checks are GitHub's call, so
  without branch protection a red check does not block it. Muster then runs
  `gh pr merge --squash --match-head-commit <sha>` with **your own** `gh` login, not the bot's, and reads
  back MERGED before saying it merged. A merge never implies a deploy: the message says "Activation not
  verified" (or "Nothing to activate: …"), never that the change is live. The read-back also names the head
  GitHub merged: if a newer commit was pushed and merged elsewhere meanwhile, the message says it was not the
  reviewed commit, and activation follows that head (usually "Activation unknown").
- **Review feedback…** shows the proposed revision instructions. Send them, add your own words, or start
  your words with `replace:` to replace them. They go to the same agent in the same pane and count as
  sent only once the pane confirms they arrived; a busy or absent agent gets nothing, and you get
  **Retry**.

**Re-review.** After a send-back, the agent pushes a revision (an issue builder runs `hook done` again).
Once the pull request is clean and non-draft at a new head, the status message says your agent is
reviewing it again, and you get a new recommendation. Buttons on older recommendations answer "stale".
A revision whose own turn end missed this (GitHub can show the old head for a moment after a push) is picked up by a
later flush, once the agent's turn has ended.
So is a push to an ad-hoc run's branch from another checkout: once the agent is not at work, muster moves the run's
worktree forward to the pushed commit. It does not follow a branch whose history was rewritten (a force push), and it
does not overwrite an uncommitted change or an ignored file: it logs the reason and leaves the worktree as it is.
An agent of an ad-hoc run that stays stopped for 10 minutes before its revision is finished is prompted once, with the
reason. If it stops for another 10 minutes, a wait card tells you.

**After the pull request.** When an ad-hoc run's pull request is merged or closed, the wait card opened before that closes.

**Merge conflicts.** When a finished run's open pull request conflicts with its base, muster resolves it without being
asked. The flush looks at each such pull request every 5 minutes. It starts a new run with its own card and worktree, where
a shut-in coder resolves the merge and a shut-in reviewer reads the resolution. The repository's `role_prepare` command
runs on the base's files there, not on the conflicted ones. The check is the finished run's own, plus no conflict marker
left; a run with no check command gets only the marker check. After the review, muster pushes one merge commit to the pull
request, tells you that it can merge again, and has it reviewed as after any revision. It never merges the pull request
into its base.

The finished run's own worktree is not touched. Muster waits while its agent works, while a send-back is under way, and
while that worktree has changes or commits that are not on the pull request. When anything but a working agent has held a
conflict up for an hour, a wait card on the finished run says what. A run that is refused (no `srt`, no push permission)
says so at once. A draft is left alone, and so is a pull request that you chose to leave open at that commit.

A stuck run asks **Retry** or **Stop the pipeline**. Stop leaves the pull request as it was, saves what the run changed as
`discarded-<time>.patch` in the run's folder and removes its worktree; archive the stopped run's card to have muster try
again. When someone pushes, merges or closes the pull request meanwhile, or you leave it open, the run ends the same way
and asks nothing. In `run.json`, `lands` names the pull request, its branch, and the two commits merged. Runs started from
an issue by the poller get none of this: their builder can merge and push itself.

**A merge GitHub cannot judge yet.** When you tap Merge while GitHub is still working out the pull request's merge
state (`UNKNOWN`, most often when nothing has asked about it for a while), muster asks again for a few seconds. If
the state is still unknown, nothing is merged, that request ends as stale, and the same card comes back open: tap it
again.

### Activation after merge

A merge is not activation. Each repository installs or deploys differently, and some steps live outside the
pull request (a Hermes setting, a cron script, a gateway restart). So the work carries a handoff:

1. **The builder prepares it.** Every brief asks for a `## Activation` section in the pull request body:
   what a merge triggers, ordered steps (including changes outside the pull request, with exact config text and
   secrets named, never given), who runs each, a live check with its expected output, and rollback; or
   "Nothing to activate: <why>". The builder never runs a step.
2. **Your Hermes agent checks it** against the diff, the production note and the repository's docs, and records
   the checked version with `--activation` (`none: <why>` needs a reason; a bare `none:` is refused). A
   missing or wrong section is a reason to send the build back.
3. **Every merge Muster learns of gets it:** your Merge tap, a merge found after a restart, and a merge made on
   GitHub or by hand, which cleanup finds. If a reviewed handoff matches the merged commit, an **Activate card**
   carries it; if none matches, the card says "Activation unknown" and points to the agent's unreviewed
   section. A matching `none` makes no card. One card per merged commit, however often Muster sees the merge.
4. **The card is the current record.** It pings you with the steps (in the run's thread while that is open,
   else the main chat) and stays blocked on the board, so `hermes kanban list --board muster` shows everything
   merged but not verified. The run's final status line is history: "✅ PR #9 merged · activation not verified
   at merge; current state on its Activate card".
5. **You decide.** Run the steps yourself, or ask your Hermes agent to; that request authorizes only that
   card's steps, and it shows a config change as a diff before writing it. When you say it is done, it runs the
   card's live check, comments the evidence and completes the card "✅ Active · verified: …", or "Reported done
   by you · not verified: …" when it could not check. It never activates anything on its own.

Limits: cleanup finds merges made outside the Merge button only for runs with a topic or thread
(`notify_topics: true`). Once a run is archived, its cards' thread subscriptions end, so completing an Activate
card after that may not ping; your Hermes agent's reply is the notice.

A repo with [release rules](setup.md#merge-release-and-the-live-check) changes nothing here: the Activate card is
unchanged, and a live check does not complete it.

### Release requests

A repo that names a `deploy_branch` can ask you these. Each is a question on the run's card, answered where you answer
other questions (the channel, or `muster decisions answer`). The coordinator never answers them. See
[merge, release and the live check](setup.md#merge-release-and-the-live-check) for the rules behind them.

Only one release request is open at a time for a repository and its deploy branch. A newer merge's request lists the
older and held changes. Their requests close as `Out of date`, and a tap on a closed request releases nothing.

| Header | When | Answer | What it does |
|---|---|---|---|
| `Release` | A change merged and `release_rule` is `ask-me` | `Release now` | Fast-forwards the deploy branch to that change's merge commit, releasing everything merged before it. Refused when that commit's CI run failed, was cancelled, still runs or does not exist |
| | | `Don't release` | Releases nothing. The request closes, and no request follows for the changes it lists. A later release carries them. A request made by an older muster shows `Hold for later` instead: its changes join the standing request |
| `Release` | Changes are held, for example after a refused release ("Release what is waiting") | `Release now` | Releases up to the newest change the request names |
| | | `Don't release` | Releases nothing. The request closes and does not come back for those changes. A later release carries them |
| `Root cause` | The debugger found why a release is not live | `Roll back` | The third choice, listed first, while that release can still be rolled back: reverts it, then releases and checks the revert. Nothing is built |
| | | `Fix it`, or a typed note | Plans and builds a fix from the root cause |
| | | `Leave it` | Ends there. The run stays not live |
| `Not live` | No debugger could start, or it found no cause | `Roll back` | As above. Not offered once a roll back has started |
| | | `Leave it` | Changes nothing. A roll back already started goes on |

## Cards

Each run is tracked on Muster's Hermes kanban board.

- **Run card:** the record of one run. Blocked when the launch fails or the session
  ends without a pull request; completed when the pull request is done. An issue run's
  `muster links: {...}` comment names the issue, pane and worktree.
- **Wait card:** opened each time the agent waits for you, archived once you answer.
- **Review cards:** wake your Hermes agent, one per design version and one per revised pull request head.
  The card of a pull request head ends (it is archived) when its run is merged or archived, and
  when a newer head is up for review or recommended.
- **Cleanup warnings:** see [cleanup](#cleanup).
- **Activate cards:** one per merged commit with something left to activate; see
  [activation after merge](#activation-after-merge).

Cards that should reach you are subscribed `notify+wake`: the gateway pings you, then gives your Hermes
agent a turn. Review starts are subscribed `wake` (a turn, no ping), since the status message already says the
review started: the review cards, and the run card once it completes with an open pull request. A run card that
blocks is switched back to `notify+wake` first, so a block always pings. Your Hermes agent never types into a pane on its own, answers the agent, moves a card or
merges; it tells you what happened and recommends. The exceptions are a message you ask it to send to a
running agent, which it delivers through the run's multiplexer (herdr `agent prompt`, Orca `terminal send --wait-submit`, herdr-core `hc send --wait`), and completing an Activate card when you say the
activation is done or ask it to carry it out. Its instructions are the skills `muster:coordinate`
and `muster:review`.

## Recovery

If a launch failed ("The coding agent did not start", "did not become ready", "its first prompt may not
have arrived", "The launch was refused"), fix the cause and run `hermes muster recover <run card>`.

- **"May not have arrived":** look at the pane first. Add `--resend` only if the pane shows no brief.
- **A branch with commits ahead of the base, or a worktree Muster did not make:** add `--adopt` to let the
  agent work on it as it is. A reused checkout's existing work is kept.
- **Never relaunch the same work on a new branch.**

Your Hermes agent never runs `recover`; it tells you when the retry is yours.

## Cleanup

`hermes muster cleanup` runs every 5 minutes and touches only workspaces Muster recorded: issue
worktrees, ad-hoc runs and analysis workspaces. Cleanup never discards anything it has not preserved.
It also archives the review cards of a run whose run card is archived.

- **Finished work:** a worktree is removed, and its branch kept, once its pull requests are merged and
  every pane has been quiet for 30 minutes (agents idle or done, no job running in a shell). On Orca, quiet is
  judged by agent state, the screen and the processes whose working directory is the checkout. A detached
  terminal keeps the worktree, and so does any shell other than Orca's own terminal shells (your own terminal
  app, for one) or any other process in the checkout.
- **Unsaved work is backed up first:** uncommitted or untracked files, local commits, or a HEAD past the
  merged head. Cleanup writes a git bundle of the history plus a commit of the index, tracked files and
  untracked non-ignored files, verifies it, and saves it under `<data dir>/backups/cleanup/<time>-<name>/`
  with a `manifest.json` holding the `restore` command. Ignored files (`.env`, build output,
  dependencies) are never read or kept. Backups are never deleted automatically.
- **What keeps a worktree:** state a backup cannot capture faithfully (a merge in progress, an
  intent-to-add entry, a nested repository, submodules, index flags hiding edits), an open decision
  request, an undelivered event, or any failed or incomplete check.
- **Work that ended without a merge:** removed under the same checks once its run card is archived and
  no pull request from its branch is open.
- **Retiring runs:** a run whose issue was closed as not planned or duplicate, with no open pull request,
  or whose run card is done and worktree already gone, gets a "retired" comment and its run card is archived.

**Warnings that ask you:**

- *"Workspace kept · pull request closed in <repo>":* the pull requests closed unmerged while the issue
  stays open. Archive the run card to end the run and let cleanup remove the workspace (the branch is kept),
  or keep it as the card explains.
- *"Workspace kept · unsaved work in <repo>":* unsaved work and no open pull request. Commit, push and
  open a pull request, or archive the run card so cleanup backs up the work and removes the workspace. Work
  that cannot be preserved you resolve first.
- *"Work finished · workspace kept in <repo>":* a resolved run's worktree is still there a day later. The
  card names the blocker and the safe next step, and is replaced or archived as the blocker changes.
  Archive it to keep the worktree.

When you remove the worktree by hand, the next cleanup archives its warning card. If the folder that held the worktree
is gone too, or its disk is not mounted, the card stays: archive it yourself when you no longer need it.

Your Hermes agent never pushes, commits, discards or removes anything for you.

## Prompts

Every instruction Muster gives an agent or a model is a file in [`prompts/`](../../engine/prompts/README.md):

- **Issue builder:** `launch-envelope.md` wraps `issue-dispatch.md`, which includes `ask-the-human.md`,
  `dependency-setup.md`, `builder-workflow.md`, the production note (or `no-production-note.md`) and `activation-handoff.md`. `reused-worktree.md` is
  added when a launch reuses a checkout with work in it.
- **Ad-hoc builder:** `launch-envelope.md` wraps your brief plus `ad-hoc-run.md`, which includes the same
  `ask-the-human.md`, `dependency-setup.md`, `builder-workflow.md`, production note and `activation-handoff.md`.
- **Later in a run:** `build-revision.md` (with `build-revision-issue.md` or `build-revision-ad-hoc.md`),
  `revision-nudge.md`, `design-reply-approve.md`, `design-reply-revise.md` and `duplicate-report.md`.
- **Your Hermes agent:** `skills/coordinate/SKILL.md`, `prompts/standards/review.md` and
  `prompts/standards/design.md` are the skills `muster:coordinate`, `muster:review` and `muster:design`. `design-review-cue.md` and
  `cleanup-warning-cue.md` route a card's wake to the right skill.
- **Model:** `duplicate-classifier.md`.
- **Roles:** `role-coder.md`, `role-debugger.md`, `role-planner.md` or `role-reviewer.md` follows your brief in place of `ad-hoc-run.md`.

`workflow_prompt_file` is the only override; change the others by editing their files.
[`prompts/README.md`](../../engine/prompts/README.md) lists each file's consumer, placeholders and untrusted text.

## Security and disclosure

- **Shells out to** `gh`, `git`, `herdr`, `orca`, `hc` or `herdr-app`, `lsof` and `hermes`. **Reads** GitHub issues and timelines, the board's
  sqlite database (read-only), `$HERMES_HOME/.env` for the DM chat id, and the production notes.
- **Writes** kanban cards, worktrees under `worktrees`, state and per-pane hook settings under
  `$HERMES_HOME/plugin-data/muster/` (Claude Code's settings file; Codex's hooks are command-line flags and pi and omp load
  `muster/pi_events.ts`, a role a copy of it in its session's folder). Your global agent config is not changed.
- **The builder is not sandboxed.** It is interactive, runs as you, and starts with
  `--permission-mode auto`, so it runs most tools without asking. Its brief forbids pushing to the base
  branch, merging, approving, deploying, force-pushing, editing `.github/`, CI, deployment config, secrets,
  lockfiles or agent-instruction files, and adding dependencies. Issue text is treated as data.
- **Your review is the control.** It merges on your tap, or by the
  repo's rule when you set one, always as a squash pinned to the reviewed commit with your own `gh` login. It moves
  the deploy branch on your answer or by the repo's rule. It never runs a deploy itself. A roll back's revert pull
  request, which muster makes, is squash-merged pinned to the commit muster pushed. The rules are
  [off by default](setup.md#merge-release-and-the-live-check).
- **In the gateway,** Muster scans `<data dir>/decisions/` every 2 seconds and registers only the selected
  platform's handlers: on Telegram, callback guards and a `pre_gateway_dispatch` hook that swallows only
  your replies to its own messages; on Slack, handlers for its own `muster_*` buttons and inputs. With
  `notify_topics` it creates, closes, reopens (only for new work) and, for archived runs, deletes
  Telegram forum topics in the notify group, and reads Telegram's topic notices there. On Slack it posts
  and updates one thread parent per run and deletes nothing.

## Decisions (standalone)

The `muster` command (no Hermes) shows and answers requests from the command line. Under `hermes muster` these
commands refuse: answer in your chat channel. An agent pane cannot run `answer` or `card`.

- `muster decisions list [--json]` lists the open requests, the work that awaits a review, and the blocked cards.
  A question the run's orchestrator holds is not sent to any channel or page until it is handed to you. `muster decisions list` and `muster status` show it, marked as with the run's orchestrator, and `muster decisions answer` answers it: the first answer wins, yours included. It is handed to you when the orchestrator has not answered in 10 minutes.
- `muster decisions show <id>` prints one request as JSON. An id is 16 lowercase hex characters.
- `muster decisions answer <id> ...` answers one request:
  - a question: `--choice <label>` once per question (a multi-select takes a JSON array), or `--text <words>` for a
    single question. Write `--text=<words>` when the words start with `-`.
  - a permission prompt: `--allow`, or `--deny [--message <reason>]`.
- `muster card <args>` runs any `hermes kanban` verb on the run card (the coordinator mostly needs `show`, `comment` and `complete`), as `hermes kanban --board <board>` would.

`list --json` prints one object:

```json
{
  "api": 1,
  "requests": [{"id": "...", "kind": "question|permission|build|feedback|design", "run_card": "<card>", "run": "...",
                "questions": [], "choices": [], "actions": null, "recommended": null, "card": "...", "tool": null}],
  "reviews": [{"kind": "design|build|design-needed", "run_card": "<card>", "proposal": "v<n>:<sha>", "head": "<sha>",
               "card": "<card>", "repo": "owner/name", "issue": 7, "title": "..."}],
  "blocked": [{"card": "...", "title": "...", "block_kind": "...", "reason": "..."}]
}
```

A `reviews` entry is work no request covers yet. The calling agent reviews it and runs `muster recommend-design` (a
design) or `muster recommend` (a build); that opens the request a person answers. A design request decides its
version's Approval question, so answer the design request, not the question.
A `design-needed` entry (keys `run_card`, `card`, `repo`, `issue` and `title`) is a labelled issue that waits for a
design: write it with the human, then `muster launch --design FILE --issue N` on the issue's card, `run_card`. It
leaves the list once a run takes that card.

A build request recommended for merge whose checks did not pass is listed with `recommended` null, and its text says
not to merge it yet and why. The saved recommendation stays: it is listed again once the checks pass or run again.

`answer` exits 0 when it recorded the answer and any action it triggered succeeded. It exits 1 when the request was
already answered or ended, or when carrying it out failed, and 2 on a bad argument.

Two more commands serve a surface. The JSON from `status`, `decisions list --json`, `plan check --json` and `launch`
carries `"api": 1`.

- `muster status --json` prints every live run and what waits on a person, and changes no card or request (it saves one file, `runs/<card>/checks.json`, a reviewed pull request's checks reading). The
  top-mode keys are `api`, `backend` (`files`, or `hermes` from `hermes muster status --json`), `runs`, `requests`,
  `reviews` and `blocked`. Each backend lists only its own runs. A run's keys are `card`, `repo`, `clone`, `branch`,
  `base`, `worktree`, `multiplexer`, `agent`, `locked_in`, `role`, `state`, `text`, `step`, `tasks`, `pr`, `title`,
  `updated_at` (never older than the run's last state move), `release`, `run_state` (the run's state from `engine/muster/states.py`; null when no state fits; a Full access run prints the states of `track.ROWS`, below) and `problem` (one line, or null), `actor` (who must act now: `human`, `agent`, `session`, `coordinator`, `engine`, `cleanup`, `nobody` (the work is not over and no one acts now) or null; `human` is the only value that waits on the person) and `why` (one short line for the state and the actor; at `recommended` it ends with the same check words as `text`: ` · checks running` or the failed check, plus `(read HH:MM)` when the reading is 10 minutes old or more; null when the state table does not cover the run) and `kind` (`full-access`, `sandboxed`, or null for the old builder and issue runs) and `reply` (true when `muster reply` would send now, otherwise false; Home shows Reply when it is true), then `problems`, then `worktree_own` (the last key: true when the run's recorded `worktree` exists and its git dir's card mark names this run's card, either the launch's `muster-launch-owner.json` or a Full access run's `muster-card.json`; otherwise false. Its one git call takes at most 5 s. Home lets a run with a `run_state`, and the merged pull request matched to that run, claim a worktree only when it is true; a status with no `worktree_own` key keeps Home's earlier rules). A Full access run's state is worked out from its session files and `runs/<card>/pr.json`, first row that holds: `merged` (cleanup; the pull request is merged), `ended` (null; the worktree is gone), `asking` (human; a live session asks), `working` (session; a live session worked in the last 15 min), `ready` (human; the pull request is ready), `ended-session` (human; the newest session's agent went away), `idle` (nobody; the newest session is a day old or more), `quiet` (nobody; the newest session was working and went quiet), `waiting` (human; the agent stopped). A request belongs to the run whose `card` equals the request's `run_card`.
  `release` is null, or `branch`, `sha`, `state`, `deploy` (the deploy run's URL) and `live_at` for a merged change in
  a repo that names a deploy branch. Such a run adds the `state` values `held`, `deploying`, `live`, `not-live` and
  `rolled-back`; one released with no live check reads `finished`. A request carries `release` too: `ask`, `repo`,
  `branch`, `sha` and `changes`, or null. A request also carries `checks`, between `tool` and `release`: null, or `head`, `result` (`passed`, `running`, or the sentence for the failure) and `at` (seconds) for a reviewed pull request's checks. The reading is kept in `runs/<card>/checks.json`, read by the sweep each minute or by `status` when none or an old one is saved.
  A bug run adds the `step` values `debug`, `root-cause` and `left`. A run adds the `step` value `build` (at yolo, the run's orchestrator reviews the finished pull request).
- `muster plan check <file> [--json]` exits 0 when the plan is valid, 1 when it is refused, and 2 when the file
  could not be read. It also refuses what stopped earlier runs: a Verify with a `-k` filter, a Verify that runs a
  whole suite with no test file named, and a `mktemp` with no template anywhere in the plan.


# Skills

A skill is a Markdown file of instructions, `SKILL.md`, that an agent harness loads when the person or the routing block names it. Forge has twelve, one folder each under `skills/`. Four of them are the steps of the loop: brainstorm, plan, build and review-branch. The skills hold no multiplexer commands: a skill that uses a multiplexer reads [`multiplexers/README.md`](../multiplexers/README.md) to find the commands of the one it runs in.

```mermaid
flowchart LR
  start[start]
  brainstorm[brainstorm]
  plan[plan]
  build[build]
  review[review-branch]
  merge([Merge])
  start --> brainstorm
  brainstorm -->|design file| plan
  plan -->|plan file| build
  build -->|pull request| review
  review --> merge
```

`start` can also go straight to `plan`, `build`, `review-branch` or `debug`, by what already exists for the work.

## The skills

| Skill | Takes | Leaves behind | Asks the person |
|---|---|---|---|
| `report` | A project folder, defaulting to the current one. | A read-only judgment on progress and where to focus next, with proof on request. | Which repository or remote, when ambiguous. |
| `start` | An issue number or URL, or a short brief, with optional flags (`--mode`, `--sandboxed`, `--agent`, `--<setting> <value>`). | Nothing of its own. It reads the issue and the branch, says its route in one line and runs debug, brainstorm, plan or build. A paused branch is resumed. In a multiplexer with a window it starts an agent in a new worktree to run the skill. | Where the work runs (Full access or Sandboxed), for a small job, when a run can start. |
| `brainstorm` | A request. | A design file in `docs/decisions/`, not committed: build commits it. Started in the main checkout, it first makes the track's worktree and branch under `.claude/worktrees/<slug>`. | The design's questions, in rounds; approval of the design; then where the work runs. |
| `plan` | An approved design file. | A plan file in `docs/plans/`. Started in the main checkout, it first makes the worktree. In a multiplexer with a window it can start a build agent in the worktree. | At mode `ask`, whether to start a build agent or build in the session, and the build model. |
| `build` | A plan file. | Commits for each task, and a draft pull request whose body is a checklist with one line for each task. Each task is implemented by a subagent and reviewed by another. When every box is ticked, build runs review-branch. | At mode `ask`, to confirm a plan it found itself. |
| `review-branch` | An open pull request. | One comment with every finding and its verdict, fixes pushed to the pull request, optional learnings in a subject file or flat `docs/learnings.md`, deviations noted in the design file, and the plan file removed from the branch. | At mode `ask`: mark the pull request ready, merge it, or leave it. At mode `yolo` it merges once the tests, lint and review pass. |
| `debug` | A bug, a failing test or unexpected behaviour. | The root cause. A small fix is made on the worktree's branch, test first, then pushed with a pull request and reviewed with review-branch. A larger fix goes to plan. Follow-ups become GitHub issues. | Where the work runs, when a run can start; whether to go on when the bug does not reproduce on `main`. |
| `pause` | The track's worktree. | A `Paused: <slug>` issue with the label `paused` and where the work stopped. The work is committed and pushed, the draft pull request is closed unmerged, the worktree is removed and the branch stays. `/forge:start` on that issue resumes it. | Waits for the person when the worktree holds an ignored file that is not regenerable. |
| `setup` | The repository. | `.claude/dev-loop.md` in the main checkout (see Settings). | Routing on or off, the build model, the models of Codex, pi and omp, where the work runs first (only when `muster status --json` works), the mode, the reviewer lenses, and whether to ignore the file in git or commit it. |
| `update` | A request to check or update forge on this machine. | The integrations on this machine updated by the installed `forge` launcher: `forge update --check` previews, `forge update` applies. It publishes no release. | Nothing; it applies updates only when asked. |
| `terminal` | A command needs the person at a terminal: a sudo password, a login. | The command run in a terminal of its own, a request on Home that links to it, and its result read by the agent. | The person finishes the command in its terminal, then answers. |
| `coordinate` | A design, a plan, a small job with a test command, or a bug, to run Sandboxed. | A run started with `muster launch`. It then watches `muster status --json`, explains rows and requests, records one recommendation with `muster recommend` for each finished run, and sends messages to a running agent when asked. | Approval of the design in the person's own words, and where the work runs. |

## Names in each harness

| Harness | Name of the plan skill |
|---|---|
| Claude Code | `/forge:plan` |
| Codex | `$forge:plan` |
| pi and omp | `/skill:plan` |

The other skills follow the same pattern.

## Settings

`.claude/dev-loop.md` holds one `name: value` setting on each line. `hooks/dev-loop.sh` prints it as the repository's main branch has it, never the branch's own copy. A setting comes from the first of these that gives one: what the person said in the conversation, `--<name> <value>` after the skill's arguments, a `<name>: <value>` line in a brief, then the file.

| Setting | Values | Meaning |
|---|---|---|
| `routing` | `on` or `off` | `on` makes the session hook add the routing block (`hooks/routing.md`). |
| `tracking` | `on` or `off` | `on` lets hooks report Full access activity to Home independently of routing. |
| `mode` | `ask`, `auto`, `yolo` | How much an agent decides without the person. At `auto` and `yolo` a Claude agent that forge starts is never asked about a permission: the command is denied at once, also one that matches your own `permissions.ask` rules. In a terminal it can still ask you a question. This holds while Claude's own permission mode is auto, bypassPermissions or dontAsk. |
| `build-with` | `full-access`, `sandboxed` | The answer offered first to "Where does it work?". Written only when muster works. |
| `build-model` | a model name | The model of the build agent that plan starts. |
| `codex-models`, `pi-models`, `omp-models` | `<name>=<model>` entries separated by spaces | What `haiku`, `sonnet`, `opus` and `fable` mean in that harness. A missing line or name means the agent's own default model. |
| `icon` | `box`, `book-open`, `layers`, `hammer`, `chart-column`, `leaf`, `app-window`, `key-round`, `flask-conical`, `blend`, `anchor`, `funnel` | The icon of the repository in web Home. With no line, or another name, the name of the repository's folder picks one. |

The file can also hold a `## Lenses` section of reviewer lenses for review-branch. The skill `setup` writes the file and says how to undo it: `rm .claude/dev-loop.md`; `routing: off` stops routing and `tracking: off` stops tracking. When `tracking:` is absent, exact `routing: on` enables tracking for older files. Malformed or conflicting tracking settings disable it.

## Copies

These files are copies of files under `engine/`. Edit the source, copy it again, and run `bash hooks/standards.test.sh`, which fails when a copy differs.

| Copy | Source |
|---|---|
| `skills/brainstorm/standard.md`, `skills/coordinate/design.md` | `engine/prompts/standards/design.md` |
| `skills/review-branch/standard.md`, `skills/build/review-standard.md`, `skills/plan/review-standard.md`, `skills/coordinate/standard.md` | `engine/prompts/standards/review.md` |
| `skills/build/standard.md` | `engine/prompts/standards/implement.md` |
| `skills/plan/standard.md` | `engine/prompts/standards/plan-format.md` |
| `skills/report/standard.md` | `engine/muster/report.md` |
| `scripts/report.py` | `engine/muster/report.py` |
| `skills/debug/standard.md` | `engine/prompts/standards/debug.md` |
| `skills/coordinate/SKILL.md` | `engine/skills/coordinate/SKILL.md` |
| `hooks/inbox.js` | `engine/muster/claude_inbox/hooks/inbox.js` |

`engine/skills/coordinate/standard.md` and `engine/skills/coordinate/design.md` are copies of `review.md` and `design.md` in the same way.

## Links

- [Root README](../README.md)
- [`skills/AGENTS.md`](AGENTS.md): rules for agents that change the skills.
- [GLOSSARY.md](../GLOSSARY.md)

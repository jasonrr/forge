# muster prompts

All instruction text that muster gives an agent or model is in this folder, one file per purpose.
Edit the file to change the prompt; nothing else holds a copy.

- **Placeholders.** `$name` is data that the code fills in once, when the prompt is assembled. That data is never read
  as template text, so braces, backticks or `$` inside issue text, feedback or paths stay literal. To write a literal
  `$` in a prompt, type `$$`. If a placeholder has no value, or a file is missing, assembly raises an error before
  anything is sent: a launch fails before its agent starts. `$standard_<name>` is filled from `standards/<name>.md`
  (`_` for `-`), as data. `$plain_words` and `$blocked_note` are filled from `plain-words.md` and `blocked-note.md`
  (`PARTIALS` in `muster/config.py`): text that several role prompts share.
- **Framing.** Blank lines at the start and end of a file are trimmed. The code adds the newlines that join one prompt
  to another, so an editor that trims trailing whitespace changes nothing that is sent.
- **Skills.** `engine/skills/coordinate/SKILL.md`, `standards/review.md` and `standards/design.md` are registered as
  Hermes skills (`ctx.register_skill`, in `__init__.py`). Hermes serves the file whole.
- **Overrides.** `workflow_prompt_file` replaces `builder-workflow.md`. No other prompt has an override.

## Inventory

Trust: **coordinator** = the Hermes agent the human talks to. **agent** = the coding agent in a terminal pane, of any role.
**builder** = the old builder's agent (a run with no role). **model** = the cheap `ctx.llm` call. Text marked *untrusted* is data that the prompt itself tells the reader is
never to be taken as instructions.

| File | Read by | Consumer | Dynamic inputs |
|---|---|---|---|
| `design-review-cue.md` | coordinator | `core.REVIEW_CUE`: end of a design-review card's summary, which routes the wake to the skill | none |
| `design-needed-cue.md` | coordinator | `intake.need_design`: the cue card's body and its completion summary | `$repo`, `$number` |
| `cleanup-warning-cue.md` | coordinator | `cleanup.ASK_LINE`: a line in a cleanup-warning card's body | none |
| `issue-dispatch.md` | builder | `intake.brief`: the whole brief for a labeled issue | `$repo` `$number` `$branch` `$base` `$kind` (bug/feature) `$muster` (the command: `<hermes> muster` or `muster`); `$approved_by` and `$bot`: identity sentences computed in code; `$workflow`: `builder-workflow.md` or the override; `$ask`: `ask-the-human.md`; `$setup`: `dependency-setup.md`; `$production`: the repo's production note or `no-production-note.md`, then `activation-handoff.md`. Issue text never enters it. |
| `ask-the-human.md` | builder | "Asking the human" in the issue brief and the ad-hoc footer: questions and the proposal rule | `$hook`: `<muster command> hook`, with `--card <card>` for an ad-hoc run |
| `ask-the-human-plain.md` | builder | "Asking the human" for an agent without an ask dialog (Codex, pi, omp; adapter DIALOG), via `core.ask_text` | `$hook`, as for `ask-the-human.md` |
| `dependency-setup.md` | builder | "Dependency setup" in the issue brief and the ad-hoc footer: Muster installs nothing, so the builder finds the repo's setup, waits for a background run instead of starting a second, verifies it, and reports a failure as setup trouble | none |
| `builder-workflow.md` | builder | "How to work" in the issue brief and the ad-hoc footer | none |
| `no-production-note.md` | builder | `config.production_note` when the repo has no note | none |
| `activation-handoff.md` | builder | `config.production_note`: the `## Activation` section every pull request carries, in both briefs | none |
| `ad-hoc-run.md` | builder | `adhoc.footer`: appended to a human's ad-hoc brief (that brief is the human's own text) | `$card` `$repo` `$branch` `$base`; `$workflow`, `$ask`, `$setup` and `$production` as in the issue brief |
| `reused-worktree.md` | agent | `launcher.reuse_note`: appended when a launch reuses a checkout that has work in it | `$commits` `$uncommitted` |
| `launch-envelope.md` | agent | `launcher.startup_prompt`: the first prompt, around the brief | `$brief`: the whole brief, JSON-encoded |
| `build-revision.md` | agent | `decisions.wire_text`: a send-back the human authorized | `$request` `$cycle`; `$feedback`: the feedback plus its tail, JSON-encoded (the pull request and issue stay untrusted) |
| `build-revision-issue.md` | builder | the tail of `build-revision` for an issue run | `$muster` `$pr` |
| `build-revision-ad-hoc.md` | agent | the tail of `build-revision` for an ad-hoc run | none |
| `revision-nudge.md` | agent | `adhoc.stalled`: the one prompt to an agent that stopped before its revision was finished | `$request`; `$why`: why it is not published, JSON-encoded |
| `design-reply-approve.md` | builder | `decisions._design`: the answer to the approval question on Approve | `$proposal` (`Proposal v<n> <sha>`). Keep the first word `Approve`: `decisions.words()` reads it on records from before `action` was saved. |
| `design-reply-revise.md` | builder | the answer on Send revisions | `$proposal`; `$revisions`: the human's revisions |
| `duplicate-report.md` | agent | `hold.wire`: a possible duplicate, sent to the live run's agent | `$number` `$repo` `$muster`; `$data`: JSON with the report and the model's reason (*untrusted*) |
| `duplicate-classifier.md` | model | `hold.judge`: instructions to the duplicate judge | none; the issues go separately as JSON input (*untrusted*) |
| `merge-conflicts.md` | agent (coder and reviewer roles) | `conflicts.notice`: the one task of a conflict run | `$pr` `$base`; `$head` and `$theirs`: the two commits merged; `$conflicts`: git's conflict messages, quoted (*untrusted*) |
| `role-coder.md` | agent (coder role) | `adhoc.role_footer`: follows the caller's brief in a `--role coder` run, in place of `ad-hoc-run.md` | `$card`, `$repo`, `$branch`, `$base`, `$cache`, `$verify` (the caller's command), `$command_check` |
| `role-planner.md` | agent (planner role) | `adhoc.role_footer`: follows the brief of a pipeline's plan session | `$card`, `$repo`, `$branch`, `$base`, `$cache`, `$scratch`, `$command_check` |
| `role-reviewer.md` | agent (reviewer role) | `adhoc.role_footer`: follows the brief of a pipeline's review session | `$card`, `$repo`, `$branch`, `$base`, `$cache`, `$scratch`, `$command_check` |
| `role-debugger.md` | agent (debugger role) | `adhoc.role_footer`: follows the caller's brief in a `--role debugger` run, in place of `ad-hoc-run.md` | `$card`, `$repo`, `$branch`, `$base`, `$cache`, `$scratch`, `$command_check` |
| `role-tool-paths.md` | agent (non-claude roles) | `adhoc.role_footer`: fills `$command_check` of every role prompt for a kind other than claude | none |
| `standards/review.md` | role agents and forge's skills | the `$standard_*` placeholder of its role prompt, and the `skills/*/standard.md` copies | none |
| `standards/plan-format.md` | role agents and forge's skills | the `$standard_*` placeholder of its role prompt, and the `skills/*/standard.md` copies | none |
| `standards/implement.md` | role agents and forge's skills | the `$standard_*` placeholder of its role prompt, and the `skills/*/standard.md` copies | none |
| `standards/debug.md` | role agents and forge's skills | the `$standard_*` placeholder of its role prompt, and the `skills/*/standard.md` copies | none |
| `standards/design.md` | forge's brainstorm skill and the coordinator | the `skills/brainstorm/standard.md` copy, and the `design.md` beside the coordinate skill (a link in `engine/skills/coordinate/`, a copy in `skills/coordinate/`) | none |

Not prompts, so they stay in code: hook refusal reasons the agent sees (`events.py`, `bridge.py`), card titles and
bodies, status and progress messages, button labels, logs and commit text.

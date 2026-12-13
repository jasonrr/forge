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
- **Skills.** `engine/skills/coordinate/SKILL.md` is the coordinator's skill. `standards/review.md` and `standards/design.md`
  are copied beside it as `standard.md` and `design.md` (and into `skills/coordinate/`); `bash hooks/standards.test.sh` fails until the copies match.
- **Overrides.** No prompt has an override.

## Inventory

Trust: **coordinator** = the agent the human talks to, running the `coordinate` skill. **agent** = the coding agent in a terminal pane, of any role.
Text marked *untrusted* is data that the prompt itself tells the reader is
never to be taken as instructions.

| File | Read by | Consumer | Dynamic inputs |
|---|---|---|---|
| `design-needed-cue.md` | coordinator | `intake.need_design`: the cue card's body and its completion summary | `$repo`, `$number` |
| `cleanup-warning-cue.md` | coordinator | `cleanup.ASK_LINE`: a line in a cleanup-warning card's body | none |
| `reused-worktree.md` | agent | `launcher.reuse_note`: appended when a launch reuses a checkout that has work in it | `$commits` `$uncommitted` |
| `launch-envelope.md` | agent | `launcher.startup_prompt`: the first prompt, around the brief | `$brief`: the whole brief, JSON-encoded |
| `build-revision.md` | agent | `decisions.wire_text`: a send-back the human authorized | `$request` `$cycle`; `$feedback`: the feedback plus its tail, JSON-encoded (the pull request and issue stay untrusted) |
| `build-revision-ad-hoc.md` | agent | the tail of `build-revision` for an ad-hoc run | none |
| `revision-nudge.md` | agent | `adhoc.stalled`: the one prompt to an agent that stopped before its revision was finished | `$request`; `$why`: why it is not published, JSON-encoded |
| `merge-conflicts.md` | agent (coder and reviewer roles) | `conflicts.notice`: the one task of a conflict run | `$pr` `$base`; `$head` and `$theirs`: the two commits merged; `$conflicts`: git's conflict messages, quoted (*untrusted*) |
| `role-coder.md` | agent (coder role) | `adhoc.role_footer`: follows the caller's brief in a `--role coder` run | `$card`, `$repo`, `$branch`, `$base`, `$cache`, `$verify` (the caller's command), `$command_check` |
| `role-planner.md` | agent (planner role) | `adhoc.role_footer`: follows the brief of a pipeline's plan session | `$card`, `$repo`, `$branch`, `$base`, `$cache`, `$scratch`, `$command_check` |
| `role-reviewer.md` | agent (reviewer role) | `adhoc.role_footer`: follows the brief of a pipeline's review session | `$card`, `$repo`, `$branch`, `$base`, `$cache`, `$scratch`, `$command_check` |
| `role-debugger.md` | agent (debugger role) | `adhoc.role_footer`: follows the caller's brief in a `--role debugger` run | `$card`, `$repo`, `$branch`, `$base`, `$cache`, `$scratch`, `$command_check` |
| `role-tool-paths.md` | agent (non-claude roles) | `adhoc.role_footer`: fills `$command_check` of every role prompt for a kind other than claude | none |
| `standards/review.md` | role agents and forge's skills | the `$standard_*` placeholder of its role prompt, and the `skills/*/standard.md` copies | none |
| `standards/plan-format.md` | role agents and forge's skills | the `$standard_*` placeholder of its role prompt, and the `skills/*/standard.md` copies | none |
| `standards/implement.md` | role agents and forge's skills | the `$standard_*` placeholder of its role prompt, and the `skills/*/standard.md` copies | none |
| `standards/debug.md` | role agents and forge's skills | the `$standard_*` placeholder of its role prompt, and the `skills/*/standard.md` copies | none |
| `standards/design.md` | forge's brainstorm skill and the coordinator | the `skills/brainstorm/standard.md` copy, and the `design.md` beside the coordinate skill (a link in `engine/skills/coordinate/`, a copy in `skills/coordinate/`) | none |

Not prompts, so they stay in code: hook refusal reasons the agent sees (`events.py`, `bridge.py`), card titles and
bodies, status and progress messages, button labels, logs and commit text.

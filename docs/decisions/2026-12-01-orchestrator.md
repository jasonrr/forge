# An orchestrator that decides for you during a run

## Problem

Jason's goal, 2026-12-01: no pane should stop or wait for more than 60 seconds. After v0.17.5 the mechanical waits are under a minute; what is left is a pipeline run waiting on a person. A fixed default answer would guess. Jason, 2026-12-01: "Each run starts an agent that has orchestration responsibilities (could still be sandboxed) and the ability to decide things for you during the run. It could have levels similar to regular agents: always ask, auto, and yolo."

His three choices the same day: one orchestrator per run to start ("might allow us to learn some things that would be missed by an orchestrator running just once per question. So let's keep the possibility of running once per question in the design"); in yolo it may merge when checks and review pass; the level is a repo default that a launch can override.

A pipeline run (`muster launch --plan | --design | --bug`) asks a person only two kinds of question, both held `question` requests: **Pipeline** (`pipeline.stop`: Retry / Skip / Stop the pipeline / a typed note) and **Root cause** (`pipeline.ask_root_cause`: Fix it / Leave it / Roll back). Its roles never ask in a dialog: they write `BLOCKED.md`. After it ends (`conclude_step`, `adhoc.complete`) a coordinator's `muster recommend` makes the **Build** request (merge / send back / nothing). Design approval and a builder's own questions belong to the old builder, which phase 8 deletes: out of scope.

Followed: `docs/decisions/2026-12-01-no-waits.md`, `docs/decisions/2026-11-30-fewer-stops.md`.

## Chosen approach

**1. A fifth role, `orchestrator`** (`roles.ROLES`, `prompts/role-orchestrator.md`). Shut in like a reviewer: tools Bash, Read, Write, Glob, Grep; reads the worktree, git, the cache, the scratch folder (the findings and root cause) and its own folder; writes only its own folder `<run>/orchestrator/`; no network. No other role reads or writes that folder. Cut test: without its own folder a reviewer or coder could write the answer that skips its own failing task. Model: opus tier.

**2. One session per run, started at the first question.** `pipeline.json` gets `orchestrator`: its session record, kept apart from `sessions` (those are closed at each step). It is started the first time a question it may answer opens, so a run that never asks pays nothing, and it stays until the run closes. It is prompted only when a question opens: it does not watch between questions.

**3. A question in a file, an answer in a file.** For each question muster writes `orchestrator/question-<n>.md` (the request's own text and choices, where the run stopped, the plan task, the role's blocked reason, the last check output, and the paths of the plan, design and findings) and prompts the session with its path (`host.prompt`, as `decisions.type_prompt` does). The orchestrator writes `orchestrator/answer-<n>.json`: `{"choice": ..., "note": ..., "reason": ..., "remembered": ...}`. `choice` is one of the request's choices or `"ask"` (hand it to the human). `remembered` says what it used from earlier in the run that the files did not give it: that is the evidence for per-run against per-question. muster reads the file as it reads findings (`_read_file`: no links, regular file, size cap, cleaned strings).

**4. muster holds the authority.** The request is created as today, but the human is not paged while the orchestrator has it. At the flush after the orchestrator's turn ends, muster checks the choice against the level's table below and, when allowed, saves it through `decisions.answer_part` with `by: orchestrator` and the reason in the request's audit trail; `pipeline.answer` and `act` then run unchanged. The human is paged, with the orchestrator's reason when there is one, when: the choice is `ask`, not allowed at this level, or the file is unusable; the orchestrator's session failed twice (the one-retry rule and the hang checks apply to it as to any session; a replacement gets the files and loses the memory); or it has already answered this step of this task twice. Cut test for that cap: without it "Retry" can loop for ever on the subscription. A human's answer wins whenever it comes first (already true: first answer wins). Every answer is appended to `<run>/orchestrator.jsonl` and listed in the run's last message.

**5. Levels.** `muster launch --decide ask|auto|yolo`, stored in `run.json`; absent is `ask`, which is today's behaviour and starts no orchestrator. The repo default is a `decide:` line in the dev-loop file, read by the skills and by Home beside `build-with:` and passed as the flag (the engine reads no dev-loop file).

| Question | ask | auto | yolo |
|---|---|---|---|
| Pipeline: the work is stuck (the coder changed nothing, a task or the branch still failing after its rounds, a role is blocked, the pull request is not finished) | human | orchestrator | orchestrator |
| Pipeline: the plan is still failing after its rounds | human | human | orchestrator |
| Root cause: Fix it / Leave it | human | human | orchestrator |
| Build: merge / send back / leave open | human | human | orchestrator |
| Pipeline: a session or the network failed twice, a session shows a dialog, the final record is unpublished | human | human | human |
| Root cause: Roll back; every Release and Not live request | human | human | human |

The class of a Pipeline question is read from muster's own words before the first colon of the reason, as `RETRIED` is. (Changed in #239: both are read from the stop's reason code.)

**6. Yolo's build review and merge.** When the run ends with a pull request and a clean verdict, muster asks the orchestrator the Build question (the diff, the checks, the findings). `merge` is carried out by `decisions._merge` as a tap is (the same pull request, the reviewed head, the human's own `gh` login), and additionally only when every check in `statusCheckRollup` passed (`release.checks`) and `state["verdict"]` is clean at that head; otherwise the human is asked. `send back` goes to the standby coder as a tap's does, once per run; a second goes to the human. A merge is not a release: release rules are unchanged.

**7. Every question says what is stuck and why, specifically.** Jason: "it should be as descriptive as possible. A role is blocked is not clear ... it should say specifically what is blocked and why." Three changes:

- A role's `BLOCKED.md` has four labelled lines, asked for in every role prompt: **Doing** (the task or step, in its own words), **Stuck on** (the exact file, command or decision), **Need** (what would unblock it), **Tried** (what it already tried). A note without them is still shown whole.
- The Pipeline question names the work, not the machinery: "Task 3 of 7, *Add the export button*: the agent writing the code stopped. Stuck on: ... Need: ... Tried: ..." in place of "the coder is blocked: ...". The same for the other stops: which task, which check command and its last lines of output, which findings are still open.
- A question the orchestrator hands up adds its own lines above the choices: what it looked at, why it could not answer, and which choice it would lean to, if any. Its words are cleaned and capped as findings are, and marked as the orchestrator's.

- **Everything a human reads is in simple words.** Jason, the same day: "this has to be in plain English a human being is reading this it should be very clear about the choices and what it's expecting the human to do", following his ELI5 output style. One new file, `engine/prompts/plain-words.md`, holds the rules. Every role prompt includes it for `BLOCKED.md`, and the orchestrator prompt includes it for its lines. A role cannot read the style file in the home folder, so the engine keeps its own copy. The rules: small words; short sentences; one idea in each sentence; explain a big word right after it; only what the reader needs; exact paths and commands. A question has three parts in this order: what happened, what the human must decide, and the choices. There are three choices at most. Each choice says what will happen next. The question says which choice the writer would pick. (Changed in PR #219: the order is now the decision in one sentence, then what happened, then the choices and the pick.) muster's own question texts and choice descriptions (`pipeline.stop`, `ask_root_cause`, `SKIP_SAYS`) are rewritten the same way.

Cut test: without it the human has to open the run's files to learn what is being asked, which is the wait this design is meant to remove.

**What this adds, as a trade-off:** one more role, one more pane per run that asked something, one more folder and one log file per run, and a rule that a model's answer can stand in for yours inside a run. In return a run at `auto` stops for you only when the orchestrator hands a question up or the machinery failed twice. The risk at `auto` is a wrong Skip that later tasks build on; the pull request stays a draft, so nothing merges on it. The risk at `yolo` is a merge you did not read; it needs green checks, a clean branch review and the orchestrator's own review first.

The coordinator's rule is unchanged: it prepares and recommends, and only the human's tap or request acts. The orchestrator is a different role, exists only in a run launched above `ask`, and `docs/muster/reference.md` and `skills/coordinate` say so where they say "only the human".

## Cut and why

- **One orchestrator per question** (a fresh session each time, no memory). Kept open: the question and answer files are the whole interface, so it is the same code with "start a fresh session" in place of "prompt the live one". Decide from `remembered` after some builds.
- **Watching between questions** (reading the panes, stepping in unasked). Nothing asks for it yet, and a watcher is a pane that spends tokens while nothing is wrong.
- **Recording a Build recommendation at `auto`**, so the human's card comes reviewed without a coordinator. Useful, not asked for.
- **Answering the old builder's design approval and its own questions.** Phase 8 deletes the old builder.
- **A level per kind of question.** Three levels first.

## Open questions

Settled by Jason, 2026-12-01: two orchestrator answers per step of a task, then the human; at `yolo` a merge also respects the repo's `merge_paths` when it sets one; at `auto` the orchestrator reads a blocked role's note first and hands it to the human when the role needs something only the human has. Jason answered each open question and asked for item 7; taken as his go-ahead.

None open.

## Deviations
- T1 commit b62f76a — deviation: none — parked: none
- T2 commit 20e5848 — deviation: `test_prompts.py` needed `runs` added to its `muster` import, because the new test calls `runs.run_dir`. Separately, the tests were written alongside the code, not run failing first (see above). — parked: none
- T3 commit 80c8076 — deviation: none. Beyond the task text I only wrote the tests, using `Path` imported at module top and the assertion `"> > E assert 1 == 2"`. — parked: none
- T4 commit d5a33ee — deviation: two `# noqa: F401` comments in the test header, on `import muster.orchestrator` and the `tests.test_pipeline_loop` import. Without them the unused imports `orchestrator`, `PR` and `advance` show as lint errors, and they stay for Tasks 5, 6 and 9 to import from here. — parked: none
- T5 commit 7f31e87 — deviation: none — parked: none
- T6 commit 6f8b54f — deviation: none beyond the above (brief file absent, line numbers shifted, edit applied in place) — parked: none
- T7 commit 03e6edb — deviation: I also updated five more test assertions that checked old text the new wording replaced. They are in `test_pipeline_loop.py` (Skip description), `test_pipeline_branch.py` (branch-fix stop, Skip description after a refused record push) and `test_pipeline_design.py` (plan-review stop text, plan-step Skip descriptions). The task said these assertions would keep passing as written, but the new `SKIP_SAYS` and `what_stopped` texts change them. — parked: none
- T8 commit 05e3bf8 — deviation: added a `by="rule"` default to three existing test fakes of `release.merge_rule` (in `test_release_decisions.py`, `test_cards.py` and `test_release.py`), because `_merge` now passes `by=` and their old signatures raised a TypeError — parked: none
- T9 commit 90d0706 — deviation: none — parked: none
- T10 commit 2920226 — deviation: Added `this.decide = null` at two existing reset points in `main.js`, and `.forge-brief.md` was already absent. — parked: none
- T11 commit 29fcbcb — deviation: line 87's trailing "Never recommend an answer unless the human asks what you think." is kept after the new text; the brief did not say to drop it. — parked: none
- review commit c1b177f — deviation: the branch review's fixes: the Build outcome is saved before the card completes, a rewaited orchestrator merge keeps its answerer, an open orchestrator turn never ends a step session's turn, a yolo merge needs a check that passed (not only skipped), page keys on the request's holder, a missing question file is rewritten, and texts name the orchestrator when it answered — parked: https://github.com/jasonrr/forge/issues/174 https://github.com/jasonrr/forge/issues/175 https://github.com/jasonrr/forge/issues/176 https://github.com/jasonrr/forge/issues/177 https://github.com/jasonrr/forge/issues/178 https://github.com/jasonrr/forge/issues/179 https://github.com/jasonrr/forge/issues/180 https://github.com/jasonrr/forge/issues/181 https://github.com/jasonrr/forge/issues/182 https://github.com/jasonrr/forge/issues/183 https://github.com/jasonrr/forge/issues/184
- review commit 595c6d6 — deviation: re-review leftovers: a question whose put died is asked again in a live session, the open mark is saved with the session record, the recommend card names who skipped — parked: none
- review commits 9e83d79 c0dd1f5 3858dcf — deviation: at the dispatcher's request, two parked findings fixed before merge: the orchestrator's session end never finishes a step (a --orchestrator hook flag; for pi and omp the extension stamps the session-end file and events.take drops it), and a role's blocked note is redacted before it reaches a question or a chat — parked: none (closes #174 #181)

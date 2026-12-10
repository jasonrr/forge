# Plan: Forge and muster merge, phase 2: the contract

**Goal:** Every format forge and the engine share has a fixture under `engine/tests/contract/` that a Python test and a Node test both read, `muster status --json` and `muster plan check` exist, and the drifts in the design's table are closed.

**Design:** `docs/decisions/2026-11-29-forge-muster-merge.md`. This phase builds point 3 (the contract: fixtures both sides test, and its gaps, including a `--plan` launch that carries its design) and point 5 (surface API v1: `status --json` with `locked_in`, `plan check`, `"api": 1`). It builds the `agents.json` fixture that point 9 names.

**Branch:** `feat/loop-contract`

**Depends on:** Phase 1b (the cutover). From it on `engine/` is edited only in forge, so every task here edits it freely. The cutover's last sync brought agent-kinds pull request A1 (`hermes-muster#112`): `engine/muster/codex.py`, `pi.py`, `omp.py`, `core.adapter(kind)`, `core.kind_of(rec)` and the `kind` key on the launch record. Phase 1b also moved the engine manual to `docs/muster/` and muster's own lens file to `engine/tests/golden/review-lenses.md`.

**Verify (whole phase):** `bash hooks/session-start.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && bash scripts/test-engine.sh -rs`

`scripts/test-engine.sh` changes into `engine/` and runs `"$py" -m pytest -q` plus the given arguments, with no filter. `$py` is the first of `$HERMES_PYTHON`, Hermes's `.venv`, Hermes's `venv` and `engine/.venv/bin/python` that can import pytest. The whole suite takes about 7 minutes where the real `hermes` CLI is installed. Inside muster's shut-in roles there is no Hermes: the interpreter is `engine/.venv` (made by the repo's `role_prepare`, `cd engine && uv sync`), and the tests that need Hermes skip there. So the coordinator runs the whole suite outside a role before recommending a merge.

Engine paths are written `engine/<path>`. Every engine line number in this plan predates the cutover and has moved, so each is for orientation only. Each one sits beside the name of the function, test or string it points at: find that name with `grep -n` before editing. Before task 1, run `ls engine/muster/codex.py docs/muster/reference.md engine/tests/golden/review-lenses.md`. If one is missing, phase 1b is not finished: stop and say so.

## Research

Roadmap order is kept, with one task added: eight tasks. The constant `core.API = 1` lands in task 1, not task 5, because `plan check --json` prints it. Task 8 is new: a `--plan` run carries its plan and its design to the branch, so work done together and work handed off leave the same record. It comes last because it uses task 6's `publish.stage_paths`.

Existing patterns the tasks follow:

- **Fixtures read by both sides of a seam.** `engine/tests/test_kanban_contract.py:21-52` runs one test body against the real `hermes kanban` and the files ledger, and skips with a printed reason when Hermes is absent (`:38-39`). Task 5's Hermes test uses its `k` fixture.
- **Plan format.** `pipeline.parse` (`engine/muster/pipeline.py:83-115`) wants `^## Task (\d+)$` outside code fences (`:48`, `:62-75`), tasks numbered 1..N (`:95-96`), a `**title**` on the first non-blank line after the heading (`:99-101`), `**Model:**` one of haiku, sonnet, opus with sonnet as default (`:103-105`), and a `**Verify:**` whose last occurrence wins and whose first code span is the command (`:106-112`). It raises `core.LaunchError` with the five messages at `:94`, `:96`, `:101`, `:105`, `:112`. Forge's reader is `planTasks` (`herdr/mods/forge/model.js:42-52`): heading `^## Task (\d+)\s*$`, title on the next line, no fence handling. The plan skill forbids a heading inside a fence (`skills/plan/SKILL.md:14`), so the shared fixture has none. The engine's own fence tests stay (`engine/tests/test_pipeline_text.py:31-36`).
- **Checklist. The two writers disagree today.** Forge's build writes `- [ ] T<n> — <title> (<link>)` (`skills/build/SKILL.md:18`) and ticks it with `sed "s/^- \[ \] T$N /- [x] T$N /"` (`skills/build/SKILL.md:36`). `progress()` counts `^- \[[ xX]\] T\d+\b` (`herdr/mods/forge/model.js:18-21`) and `planTasks` ticks from `^- \[[xX]\] T(\d+)\b` (`:43`). The pipeline writes `- [x] Task 1: \`title\`` (`engine/muster/pipeline.py:231-243`). `T\d+` does not match `Task 1`, so Home shows 0 of 0 for every pipeline pull request. Task 2 changes the pipeline's writer. `model.js` is not edited in this phase.
- **Findings.** `read_findings` (`engine/muster/pipeline.py:158-181`) wants `{"findings": [...]}`, each entry a dict with `severity` in p1, p2, p3 (`:52`, `:172`), keeps `verdict`, `where`, `summary`, `scenario` as cleaned strings cut to 500 characters (`:175-178`), sorts by severity and keeps 50 (`:180-181`). Any other shape returns `(None, "the findings file is not in the asked shape")` (`:163`). `_line` renders `<severity> <verdict> <where>: <summary> Scenario: <scenario>` (`:188-190`) and `comment` wraps the lines in a `text` fence with backticks turned into `'` (`:246-248`). The reviewer role is told `confirmed` or `plausible` (`engine/prompts/role-reviewer.md:23-28`). Forge's wording is "severity, verdict, `file:line`, the failure scenario" with CONFIRMED or PLAUSIBLE (`skills/review-branch/SKILL.md:39`).
- **Lenses.** `pipeline.lenses` (`engine/muster/pipeline.py:118-126`) reads `- name: charter` lines under `## Lenses` (`:51`) and returns `found[:3]`, else `DEFAULT_LENSES` (`:44-45`: correctness, invariants). Muster's own lens file has four lenses with simplicity last, so simplicity is never run on a branch. Per-task and plan reviews already get the whole file as text (`lens_text`, `:376-380`). Only the branch review splits by lens (`finish_tasks`, `:837-843`, and `begin`, `:383-395`). Forge's defaults are correctness, invariants, simplicity capped at p2 (`skills/review-branch/SKILL.md:22`). `PLAN_LENSES` (`:35-43`) are the plan review's two fixed lenses and do not change.
- **Conclude.** `conclude_step` (`engine/muster/pipeline.py:767-785`) calls `publish.ready` then `adhoc.verify` then `adhoc.complete`. It never touches the plan or the design. Forge's bullet is `- T<n> commit <hash> — deviation: <what left the plan and why, or none> — parked: <issue urls or none>` (`skills/build/SKILL.md:36`), the review's is `- review commit <hash> — deviation: … — parked: …`, a lone `None.` is dropped when a bullet is added, and the plan is removed only when the branch added it (`skills/review-branch/SKILL.md:46-47`). Muster commits through `publish.stage` (`git add -A`, `engine/muster/publish.py:79-104`) and `publish.publish` (`:127-141`). The planner's commit may hold only the plan and the design (`accept_plan`, `engine/muster/pipeline.py:589-595`).
- **Which files a handed-off run has.** A `--design` run saves the design as `<run folder>/design.md` and `place_design` (`engine/muster/pipeline.py:328-339`) writes it into the worktree before the first session (`ensure_sessions`, `:301-302`). The planner writes `docs/plans/<design name>` and `accept_plan` commits both as `plan: <name>` (`:598`). A `--plan` run reads the plan from the clone (`engine/muster/adhoc.py:405-408`), keeps only an audit copy (`<run folder>/plan.md`, `:476`), and puts neither the plan nor the design on the branch. Forge's build commits both first (`skills/build/SKILL.md:14`). Task 8 makes a `--plan` run do the same.
- **CLI.** Subcommands are a name to `(module, function)` table (`engine/muster/cli.py:8-20`). Nested subparsers follow `decisions` (`:75-78`). `main` loads the config first and returns 2 on `ConfigError` (`:98-116`). `muster` always uses the files backend (`:91-95`, `engine/muster/config.py:65-70`). `hermes muster` uses Hermes.
- **Status sources.** Old-builder, role and pipeline runs are `<data>/runs/<card>/run.json` (`engine/muster/adhoc.py:466-479`). The record gets `role` only for a single role run (`:470-471`) and `pipeline: True` only for a `--plan` or `--design` run (`:472-473`). A plain `--brief` run, which is the old builder, has neither key. Issue runs are `<data>/intake/<card>/launch.json` (`engine/muster/intake.py:224-234`, `engine/muster/core.py:86-88`) and have neither key: they are old-builder runs until phase 7. Both files hold `repo`, `title` and a `launch` record with `clone, branch, base, path, host` (`launcher.plan`, `engine/muster/launcher.py:122-134`). `progress.state(ledger, now, waits, ref, archived)` returns `(key, text, final)` and the key carries a suffix after a colon for some states (`engine/muster/progress.py:195-253`). The gateway computes `waits` with `progress.needs(decisions.open_requests())` and `ref` with `conversation.load` (`engine/muster/gateway.py:130-146`). `inbox.requests`, `reviews` and `blocked` are backend-neutral functions of the open requests and a card list (`engine/muster/inbox.py:43-115`). Only `list_` is files-only (`:120-122`).
- **Cards on Hermes.** `hermes kanban list --json` rows carry no idempotency key and no `block_kind` (`~/.hermes/hermes-agent/hermes_cli/kanban_output.py:16-22`), and `list` writes to the board (`kanban.py:424-425`, `recompute_ready`). `inbox.reviews` needs the key (`engine/muster/inbox.py:89`) and `inbox.blocked` needs `block_kind`. The engine already reads the board database read-only for exactly such fields (`engine/muster/launcher.py:474-483`, `engine/muster/runs.py:83-91`). The `tasks` table has `id, title, status, created_at, idempotency_key, block_kind` (`hermes_cli/kanban_db.py:777-799`, `:870`). Comments come from `kanban show --json`, which only reads (`kanban.py:474-500`, `engine/muster/decisions.py:200-203`). Hermes stores a block's reason as the comment `BLOCKED: <reason>` (`_commented`, `kanban.py:973-979`). The files ledger stores the bare reason (`engine/muster/ledger.py:134`).
- **Branch types.** `adhoc.BRANCH` is `(feat|fix|chore|deps)/[a-z0-9][a-z0-9._-]*` (`engine/muster/adhoc.py:47`, enforced at `:397-398`). Issue runs use `branch_prefix` plus the issue number, default `muster/` (`engine/muster/config.py:22`). Home derives a slug from any `<x>/<y>` branch (`herdr/mods/forge/model.js:117`) and enforces no type list. `branchFor` only produces `fix/` or `feat/` (`:162-167`). The one place forge names the list is `skills/plan/SKILL.md:14` (`type ∈ feat|fix|chore`).
- **Agent kinds.** Forge: the four kind keys `claude`, `codex`, `pi`, `omp` are named in `taskFor` (`herdr/mods/forge/model.js:80-86`), which gives any other key plain words. `pickAgent` (`:89-93`) picks by the same key. The plan skill gives hc an argv for claude, pi and codex (`skills/plan/SKILL.md:46`. It dispatches no other kind). Engine, on main since the cutover: `config.KINDS = ("claude", "codex", "pi", "omp")` (`muster/config.py`), `core.adapter(kind)` returns the module `muster/<kind>.py` (`muster/core.py`), each with `command(model, hook_cmd, settings, tools=None, cwd=None)` returning an argv list whose first item is the kind's name, and `core.kind_of(rec)` returns `rec["kind"]` or `"claude"` (`muster/core.py`). Codex roles and `model_tiers` (`config.settings["model_tiers"]`, `roles.tier`) are on main too. hc's `claude-code` name maps through `herdr_core.APPS` (`engine/muster/hosts/herdr_core.py:36`, `:136-139`). The engine's argv differs from forge's on purpose: it adds hooks and permission flags, and has no `--no-daemon` and no `--provider`. `omp` with no arguments starts its terminal UI (`omp --help`, 19.3). How a kind is told to run a skill stays in `taskFor` alone: the engine starts no skills (design point 3).
- **Node test pattern.** `herdr/mods/forge/model.test.js:1-7` (`node:test`, `node:assert/strict`, `readFileSync`, imports from `./model.js`). A test already reads a skill file by a path relative to the test file: `readFileSync(new URL("../../../skills/start/SKILL.md", import.meta.url), "utf8")` (`herdr/mods/forge/model.test.js:340`). The fixtures are read the same way. `scripts/publish.sh` lists the test commands after its tag check. It runs neither `model.test.js` nor any contract test today.

## Task 1
**Fixture folder, plan fixtures, and `muster plan check`**

**Exists because:** only muster refuses a task with no Verify. A plan written together with an agent is found invalid only when `muster launch --plan` refuses it, after hand-off.
**Model:** `sonnet`
**Files:** new `engine/tests/contract/plan/valid.md`, `valid.tasks.json`, `invalid-no-tasks.md`, `invalid-numbering.md`, `invalid-no-title.md`, `invalid-model.md`, `invalid-no-verify.md`, `invalid.json`. New `engine/tests/test_contract.py`, `herdr/mods/forge/contract.test.js`. Changed `engine/muster/core.py`, `engine/muster/pipeline.py`, `engine/muster/cli.py`, `engine/tests/test_cli.py`, `skills/plan/SKILL.md`, `scripts/publish.sh`, `AGENTS.md`.
**Interfaces:** produces `core.API` (tasks 4 and 5), the two test files every later task appends to, and `muster plan check <file> [--json]` with exit codes 0 valid, 1 refused, 2 could not check (phase 3's hand-off task and phase 5's `docs/surfaces.md` cite them). A plan with sections after its last task is valid: `parse` ends a task at any `## ` heading outside a fence.
**Steps:**
1. Write the fixtures. `valid.md` is the text below with the four-space indent removed. `valid.tasks.json` is `[{"n": 1, "title": "Add the parser", "model": "haiku", "verify": "pytest -q tests/test_parser.py"}, {"n": 2, "title": "Wire the flag", "model": "opus", "verify": "make test"}]`.

```text
    # Plan: a valid plan

    **Goal:** prove the format.

    ## Task 1
    **Add the parser**

    - **Exists because:** the fixture needs a first task.
    - **Model:** `haiku`
    - **Verify:** `pytest -q tests/test_parser.py`

    ## Task 2
    **Wire the flag**

    **Model:** opus
    **Verify:** run `make test` and read the output

    ## Not a task
    Text after the tasks.
```

2. Write the five invalid plans, each the smallest text that triggers one message, and `invalid.json` mapping file name to message: `{"invalid-no-tasks.md": "the plan has no ## Task N heading", "invalid-numbering.md": "tasks must be numbered 1..N in order", "invalid-no-title.md": "Task 1 has no **title** line", "invalid-model.md": "Task 1: model gpt is not one of haiku, sonnet, opus", "invalid-no-verify.md": "Task 2 has no Verify command"}`. `invalid-numbering.md` has valid tasks headed 1 and 3. `invalid-no-title.md` has a plain `Add the parser` line under the heading. `invalid-model.md` has `**Model:** gpt`. `invalid-no-verify.md` has a valid task 1 and a task 2 with no Verify line.
3. Failing Python tests in `engine/tests/test_contract.py`:

```python
"""The formats forge and the engine share. Each fixture in tests/contract/ is read here and by
herdr/mods/forge/contract.test.js: a change to one side that the other cannot read fails a suite."""
import json
import re
from pathlib import Path

import pytest

from muster import cli, core, pipeline

CONTRACT = Path(__file__).resolve().parent / "contract"
FIELDS = ("n", "title", "model", "verify")


def test_plan_valid_fixture_parses_to_its_tasks():
    want = json.loads((CONTRACT / "plan" / "valid.tasks.json").read_text())
    got = pipeline.parse((CONTRACT / "plan" / "valid.md").read_text())
    assert [{k: t[k] for k in FIELDS} for t in got] == want


@pytest.mark.parametrize("name, message", sorted(json.loads((CONTRACT / "plan" / "invalid.json").read_text()).items()))
def test_plan_invalid_fixtures_are_refused(name, message):
    with pytest.raises(core.LaunchError, match=re.escape(message)):
        pipeline.parse((CONTRACT / "plan" / name).read_text())


def test_plan_check_exit_codes(standalone_home, capsys, tmp_path):
    valid, want = str(CONTRACT / "plan" / "valid.md"), json.loads((CONTRACT / "plan" / "valid.tasks.json").read_text())
    assert cli.standalone(["plan", "check", valid]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Task 1: Add the parser [haiku] verify: pytest -q tests/test_parser.py",
        "Task 2: Wire the flag [opus] verify: make test", "ok: 2 tasks"]
    assert cli.standalone(["plan", "check", "--json", valid]) == 0
    assert json.loads(capsys.readouterr().out) == {"api": 1, "tasks": want}
    assert cli.standalone(["plan", "check", str(CONTRACT / "plan" / "invalid-no-verify.md")]) == 1
    assert "muster plan check: Task 2 has no Verify command" in capsys.readouterr().err
    assert cli.standalone(["plan", "check", str(tmp_path / "missing.md")]) == 2
```

`standalone_home` is a fixture in `engine/tests/conftest.py` (find it with `grep -n standalone_home engine/tests/conftest.py`). Add `["plan", "check", "x.md"]` and `["plan", "check", "--json", "x.md"]` to the parametrize list of `test_parser_accepts` (`engine/tests/test_cli.py:42`).
4. Failing Node test, new `herdr/mods/forge/contract.test.js`:

```js
// The formats forge and the engine share, read from engine/tests/contract/ (engine/tests/test_contract.py reads the same files).
// Tests only: model.js imports nothing. Paths are relative to this file, as model.test.js reads skills/start/SKILL.md.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { planTasks } from "./model.js";

const fixture = (...p) => readFileSync(new URL(`../../../engine/tests/contract/${p.join("/")}`, import.meta.url), "utf8");
const skill = (name) => readFileSync(new URL(`../../../skills/${name}/SKILL.md`, import.meta.url), "utf8");

test("plan: planTasks reads the valid fixture as the engine does", () => {
  const want = JSON.parse(fixture("plan", "valid.tasks.json")).map((t) => ({ n: t.n, title: t.title, done: false }));
  assert.deepEqual(planTasks(fixture("plan", "valid.md"), null), want);
});

test("plan: the plan skill checks the plan with muster when muster is installed", () => {
  const text = skill("plan");
  assert.match(text, /command -v muster/);
  assert.match(text, /muster plan check "\$ROOT\/docs\/plans\/<plan-file>"/);
});
```

Later tasks add names to the `./model.js` import as they need them.
5. `engine/muster/core.py`: after `LINKS_PREFIX` (`:24`) add `API = 1  # surface API version, in every --json output (docs/decisions/2026-11-29-forge-muster-merge.md point 5)`.
6. `engine/muster/pipeline.py`: add `import sys` to the imports (`:8-14`) and this function after `read_plan` (`:147-155`):

```python
def check(args):
    """`muster plan check <file>`: the plan as the pipeline would read it. 0 valid, 1 refused, 2 the file could not be read."""
    text, why = read_plan(Path(args.file).expanduser())
    if why:
        print(f"muster plan check: {args.file}: {why}", file=sys.stderr)
        return 2
    try:
        tasks = parse(text)
    except core.LaunchError as error:
        print(f"muster plan check: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"api": core.API, "tasks": [{k: t[k] for k in ("n", "title", "model", "verify")} for t in tasks]}))
        return 0
    for t in tasks:
        print(f"Task {t['n']}: {t['title']} [{t['model']}] verify: {t['verify']}")
    print(f"ok: {len(tasks)} task{'' if len(tasks) == 1 else 's'}")
    return 0
```

7. `engine/muster/cli.py`: add `"plan": ("pipeline", "check"),` to `SUBCOMMANDS` (`:8-20`). In `setup`, after the `decisions` block (`:75-86`):

```python
    p = sub.add_parser("plan", help="read a plan file as the pipeline would")
    plan = p.add_subparsers(dest="plan_command", required=True)
    p = plan.add_parser("check", help="exit 0 when `launch --plan` would accept the file, 1 with the reason when not")
    p.add_argument("file")
    p.add_argument("--json", action="store_true")
```

A machine with `muster` on PATH and no settings file gets exit 2 from `main` (its `except config.ConfigError`, `:109-111`). That is the "could not check" code.
8. `skills/plan/SKILL.md`, section "Before handing off": insert this paragraph before the sentence that starts "First reread the plan yourself" (`:36`):

> **When muster is installed** (`command -v muster >/dev/null 2>&1`), run `muster plan check "$ROOT/docs/plans/<plan-file>"` first. Exit 1 prints why a muster pipeline would refuse the plan (a task with no `**Verify:**` command, a model that is not haiku, sonnet or opus, a heading out of order): that is a plan defect, fix it and run the check again. Any other non-zero exit means the check could not run (no muster settings file, or the file could not be read): say so in one line and go on. Without muster, skip this step.

9. `scripts/publish.sh`: after the `node --test show/*.test.mjs` line add the line `node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`. The script ran neither file before. `AGENTS.md` (`CLAUDE.md` only includes it): in the Test bullet, after the mod model command add "Contract fixtures: `node --test herdr/mods/forge/contract.test.js` (reads `engine/tests/contract/`)."

**Verify:** `bash scripts/test-engine.sh tests/test_contract.py tests/test_cli.py -k "plan or parser" && node --test herdr/mods/forge/contract.test.js && grep -q 'model.test.js herdr/mods/forge/contract.test.js' scripts/publish.sh`

## Task 2
**Checklist fixtures and one checklist line shape**

**Exists because:** the pipeline writes `- [x] Task 1: …`, which `progress()` and `planTasks` do not count, so Home shows no progress for a handed-off run and forge's tick command cannot tick the line. The body's first line also says "walled", a word the design keeps out of anything a person reads.
**Model:** `sonnet`
**Files:** new `engine/tests/contract/checklist/cases.json`. Changed `engine/muster/pipeline.py`, `engine/tests/test_contract.py`, `engine/tests/test_pipeline_text.py`, `engine/tests/test_pipeline_loop.py`, `herdr/mods/forge/contract.test.js`.
**Interfaces:** consumes task 1's two test files. Produces the line shape `- [ ] T<n> — <title>` for work done together and work handed off. Phase 4 reads progress for handed-off runs with the unchanged `progress()`.
**Steps:**
1. Write `cases.json`, a list of two cases:

```json
[{"name": "pipeline", "writer": "pipeline",
  "tasks": [{"n": 1, "title": "Add the parser", "state": "done"}, {"n": 2, "title": "Wire the `flag`", "state": "skipped"}, {"n": 3, "title": "Docs", "state": "pending"}],
  "body": "Handed off. Each task was written by a coder that is shut in, tested and committed, then checked by a reviewer that is shut in.\n\n- [x] T1 — `Add the parser`\n- [ ] T2 — `Wire the flag` (skipped by the human; commits made before the skip remain)\n- [ ] T3 — `Docs`",
  "progress": {"done": 1, "total": 3}, "ticked": [1]},
 {"name": "forge build", "writer": "build",
  "body": "Plan: docs/plans/2026-11-29-x.md\n\n- [x] T1 — Add the parser (https://github.com/o/r/blob/abc/docs/plans/2026-11-29-x.md#task-1)\n- [X] T2 — Wire the flag (https://github.com/o/r/blob/abc/docs/plans/2026-11-29-x.md#task-2)\n- [ ] T3 — Docs (https://github.com/o/r/blob/abc/docs/plans/2026-11-29-x.md#task-3)\n\nAfter merge:\n- [ ] run the installer\n",
  "progress": {"done": 2, "total": 3}, "ticked": [1, 2]}]
```

2. Failing Python test in `engine/tests/test_contract.py`:

```python
def test_checklist_pipeline_writer_matches_the_fixture():
    cases = json.loads((CONTRACT / "checklist" / "cases.json").read_text())
    for case in (c for c in cases if c["writer"] == "pipeline"):
        assert pipeline.checklist(case["tasks"]) == case["body"]
```

3. Failing Node test (add `progress` to the `./model.js` import):

```js
test("checklist: progress and planTasks read every writer's body", () => {
  const plan = "## Task 1\n**a**\n\n## Task 2\n**b**\n\n## Task 3\n**c**\n";
  for (const c of JSON.parse(fixture("checklist", "cases.json"))) {
    assert.deepEqual(progress(c.body), c.progress, c.name);
    assert.deepEqual(planTasks(plan, c.body).filter((t) => t.done).map((t) => t.n), c.ticked, c.name);
  }
});

test("checklist: the build skill still writes and ticks the fixture's line shape", () => {
  const text = skill("build");
  assert.ok(text.includes('echo "- [$box] T$n — $title'));
  assert.ok(text.includes('sed "s/^- \\[ \\] T$N /- [x] T$N /"'));
});
```

4. `engine/muster/pipeline.py`, `checklist` (`:231-243`): replace the three `lines.append` calls. `f"- [x] Task {t['n']}: {title}"` becomes `f"- [x] T{t['n']} — {title}"`. The skipped line becomes `f"- [ ] T{t['n']} — {title} (skipped by the human; commits made before the skip remain)"`. The pending line becomes `f"- [ ] T{t['n']} — {title}"`. Nothing else changes: commit messages stay `Task {n}: {title}` (`:645`) and the p3 comment title stays (`:673`).
   In the same function replace the `head` string (`:232-233`) with `head = "Handed off. Each task was written by a coder that is shut in, tested and committed, then checked by a reviewer that is shut in."`. A person reads this line on the pull request, so it uses the design's words and names no product. One test asserts the old sentence: in `engine/tests/test_pipeline_text.py`, `test_checklist`, change `lines[0].startswith("Built by a muster pipeline:")` to `lines[0].startswith("Handed off. ")` (find it with `grep -n "Built by" engine/tests/test_pipeline_text.py`).
5. Update the tests that assert the old shape, each found by its test name. In `engine/tests/test_pipeline_text.py`: `test_checklist` (each expected line's `Task N:` becomes `T<n> —`, so `- [x] Task 1: …` is `- [x] T1 — …`, and the other two lines likewise) and `test_a_checklist_title_is_a_code_span_a_backtick_cannot_end` (its expected line starts `- [x] T1 — `). In `engine/tests/test_pipeline_loop.py`: `test_a_p3_only_review_ticks_the_task_and_starts_the_next` (its assert on `pipe["bodies"][-1]` looks for `- [x] T1 — `, then the title as a code span, and `- [ ] T2`). Do not touch the two asserts on the `Task N: …` commit message, `test_a_passing_check_commits_and_starts_the_reviewer_in_a_new_tab` and `test_the_last_tick_calls_finish_tasks_once`.
6. Run `grep -rn "Task {t\['n'\]}:\|\] Task " engine/muster engine/prompts` and confirm no reader of the old line remains. A pull request opened by a pipeline before this change keeps its old body and reads 0 of 0 in Home, as it does today.

**Verify:** `bash scripts/test-engine.sh tests/test_contract.py tests/test_pipeline_text.py tests/test_pipeline_loop.py && node --test herdr/mods/forge/contract.test.js`

## Task 3
**Findings and lenses fixtures, one default lens list, every lens read**

**Exists because:** the two sides run different default lenses, and the pipeline silently drops every lens after the third (simplicity, in muster's own file) with no trace on the pull request.
**Model:** `sonnet`
**Files:** new `engine/tests/contract/findings/valid.json`, `valid.comment.txt`, `invalid.json`, `engine/tests/contract/lenses/four.md`, `none.md`, `cases.json`. Changed `engine/muster/pipeline.py`, `engine/tests/test_contract.py`, `engine/tests/test_pipeline_text.py`, `engine/tests/test_pipeline_branch.py`, `engine/tests/test_pipeline_loop.py`, `engine/tests/test_pipeline_design.py`, `skills/review-branch/SKILL.md`, `docs/muster/reference.md`, `herdr/mods/forge/contract.test.js`.
**Interfaces:** produces `pipeline.BRANCH_REVIEWERS`, `pipeline.CAPPED`, state key `lenses_left`, and the comment line `Lenses not run: <names>`, the same words in the engine's comment and in the skill. Phase 3 moves the default list and the finding shape into `engine/prompts/standards/review.md`, repoints the Node asserts below at it, and keeps these fixtures as its test.
**Steps:**
1. Fixtures. `findings/valid.json`: `{"findings": [{"severity": "p2", "verdict": "plausible", "where": "src/a.py:10", "summary": "empty input is not handled", "scenario": "an empty list, then an IndexError"}, {"severity": "p1", "verdict": "confirmed", "where": "src/b.py:42", "summary": "the retry loses the note", "scenario": "a second Retry, then the note is gone"}]}`. `findings/valid.comment.txt` (no trailing newline) is `Branch review`, a blank line, a line of three backticks followed by `text`, `p1 confirmed src/b.py:42: the retry loses the note Scenario: a second Retry, then the note is gone`, `p2 plausible src/a.py:10: empty input is not handled Scenario: an empty list, then an IndexError`, and a closing line of three backticks. `findings/invalid.json` is a list of bodies that must be refused: `["{", [], {"findings": {}}, {"findings": [1]}, {"findings": [{"severity": "p0"}]}, {"findings": [{}]}]`. `lenses/four.md` has a `## Lenses` section with `- correctness: attack logic.`, `- invariants: the documented rules.`, `- channel-safety: only approvers act.`, `- simplicity: prefer deletion. Capped at p2.`, then `## Other` with `- ignored: not a lens.`. `lenses/none.md` is `# Review lenses` and one prose line. `lenses/cases.json`: `{"default": ["correctness", "invariants", "simplicity"], "capped": {"simplicity": "p2"}, "max_branch_reviewers": 3, "files": {"four.md": {"names": ["correctness", "invariants", "channel-safety", "simplicity"], "run": ["correctness", "invariants", "channel-safety"], "left": ["simplicity"]}, "none.md": {"names": ["correctness", "invariants", "simplicity"], "run": ["correctness", "invariants", "simplicity"], "left": []}}}`.
2. Failing Python tests in `engine/tests/test_contract.py`:

```python
def test_findings_fixture_reads_and_renders(tmp_path):
    got, why = pipeline.read_findings(str(CONTRACT / "findings" / "valid.json"))
    assert why is None and [set(f) for f in got] == [{"severity", "verdict", "where", "summary", "scenario"}] * 2
    assert pipeline.comment("Branch review", got) == (CONTRACT / "findings" / "valid.comment.txt").read_text()
    for n, body in enumerate(json.loads((CONTRACT / "findings" / "invalid.json").read_text())):
        path = tmp_path / f"{n}.json"
        path.write_text(body if isinstance(body, str) else json.dumps(body))
        assert pipeline.read_findings(str(path)) == (None, "the findings file is not in the asked shape")


def test_lenses_fixture_every_lens_is_read_and_three_are_run():
    cases = json.loads((CONTRACT / "lenses" / "cases.json").read_text())
    assert [name for name, _ in pipeline.DEFAULT_LENSES] == cases["default"]
    assert pipeline.CAPPED == cases["capped"] and pipeline.BRANCH_REVIEWERS == cases["max_branch_reviewers"]
    for name, want in cases["files"].items():
        every = [lens[0] for lens in pipeline.lenses((CONTRACT / "lenses" / name).read_text())]
        assert every == want["names"]
        assert every[:pipeline.BRANCH_REVIEWERS] == want["run"] and every[pipeline.BRANCH_REVIEWERS:] == want["left"]
```

3. Failing engine tests in `engine/tests/test_pipeline_branch.py`. Add `test_lenses_past_the_third_are_named_in_the_comment`: set `br["lens"]` to `(Path(__file__).parent / "contract" / "lenses" / "four.md").read_text()`, call `built(br)`, assert `state(br)["lenses_left"] == ["simplicity"]` and three sessions, call `reviewed(br, (), (), ())`, and assert `br["comments"][0][1].startswith("Branch review\n\nLenses not run: simplicity\n\n")`. Add `test_a_simplicity_p1_is_capped_at_p2`: with `br["lens"] = None`, `built(br)`, `reviewed(br, (), (), ("p1",))`, assert the step is `conclude` (no `branch-fix`) and `"p2 real b.py:0: [simplicity] branch p1"` is in the comment. Helpers are at `engine/tests/test_pipeline_branch.py:46-73`.
4. Failing Node tests:

```js
test("lenses: the review skill holds the one default list and the three-reviewer rule", () => {
  const cases = JSON.parse(fixture("lenses", "cases.json")), text = skill("review-branch");
  const at = cases.default.map((name) => text.indexOf(`**${name}**`));
  assert.ok(at.every((i) => i >= 0) && at.every((i, n) => n === 0 || i > at[n - 1]), "default lenses, in order");
  assert.match(text, /at most three/);
  assert.match(text, /Lenses not run: /);
  assert.match(text, /cap at p2/);
});

test("findings: the review skill names every field of a finding and the engine's verdict words", () => {
  const text = skill("review-branch"), f = JSON.parse(fixture("findings", "valid.json")).findings;
  assert.ok(text.includes("`<severity> <verdict> <file:line>: <summary> Scenario: <scenario>`"));
  for (const word of new Set(f.flatMap((x) => [x.severity, x.verdict]))) assert.match(text, new RegExp(word, "i"));
});
```

5. `engine/muster/pipeline.py`:
   - `DEFAULT_LENSES` (`:44-45`) gains a third entry: `["simplicity", "over-engineering and code that fails the repo's cut test; prefer deletion and an existing feature. Its findings cap at p2."]`.
   - After it add `BRANCH_REVIEWERS = 3  # reviewers one branch review starts; later lenses are named in its comment, not run` and `CAPPED = {"simplicity": "p2"}  # a lens whose findings never rank above this`.
   - `lenses` (`:118-126`): the docstring loses "at most 3" and the return becomes `return found or [list(lens) for lens in DEFAULT_LENSES]`.
   - `new_state` (`:263-268`) gains `"lenses_left": []`.
   - `finish_tasks` (`:842`): replace `state["lenses"] = lenses(review_lenses(run))` with `every = lenses(review_lenses(run))` and `state["lenses"], state["lenses_left"] = every[:BRANCH_REVIEWERS], [name for name, _ in every[BRANCH_REVIEWERS:]]`.
   - `lens_findings` (`:702-710`): the appended entry becomes `{**f, "severity": max(f["severity"], CAPPED.get(name, "p1")), "summary": f"[{name}] {f['summary']}"}`. Severities are the strings p1, p2, p3, so `max` is the lower rank. `PLAN_LENSES` names are not in `CAPPED`.
   - `branch_review_step` (its `publish.comment` call, `:692`): build the title first. `left = state.get("lenses_left") or []`, `title = "Branch review" + (f"\n\nLenses not run: {', '.join(left)}" if left else "")`, then `publish.comment(run, comment(title, found), "branch-review")`. `state.get` keeps a run started before this change working.
6. Update tests that assert the old behaviour. `test_lenses_from_the_real_file_and_defaults` in `engine/tests/test_pipeline_text.py` reads `golden/review-lenses.md` since phase 1b: its expected names become `["correctness", "invariants", "channel-safety", "simplicity"]`. In `engine/tests/test_pipeline_branch.py`, the parametrize above `test_the_last_tick_starts_one_reviewer_per_lens` (`:76-79`): the `None` case expects `["correctness", "invariants", "simplicity"]`, and the golden-file case keeps its three names. In the `br` fixture (`:25-28`) change `lens=None` to `lens="## Lenses\n- correctness: attack\n- invariants: rules\n"` so the tests that write two findings files (`to_conclude`, `:70-73`, and its callers) still have two reviewers. Run the file and fix any remaining count that assumed two default reviewers.
7. `skills/review-branch/SKILL.md:22`: replace the paragraph's first two sentences ("Dispatch 2–3 fresh subagents … cap at p2).") with: "Dispatch one fresh subagent per lens on `sonnet`, at most three, with an explicit model on every dispatch. Read every lens in the lens file. When it holds more than three, run the first three in file order and name the rest in the findings comment on a line `Lenses not run: <names>`. Default lenses, when the repo has none: **correctness**, **invariants** (the charter is the repo's documented frozen contracts), **simplicity** (its findings cap at p2)." Keep the sentence about security and data integrity and append "An added lens counts toward the three." In `:39`, after "Post all findings as **one** PR comment (…):" replace "per finding, severity, verdict, `file:line`, the failure scenario, and" with "one line per finding, `<severity> <verdict> <file:line>: <summary> Scenario: <scenario>` (severity p1, p2 or p3, verdict CONFIRMED or PLAUSIBLE), and".
8. Two more test files break on the third default lens, and neither is in the steps above. In `engine/tests/test_pipeline_loop.py`, `test_finish_tasks_moves_to_the_branch_phase` patches `review_lenses` to `None` and asserts `len(s["lenses"]) == 2`: change `== 2` to `== 3`. In `engine/tests/test_pipeline_design.py` the fake base has no lens file, so the branch review now starts three reviewers, and a third whose findings file is never written stops the pipeline with "left no usable findings". Only one call there reviews the branch: the `reviewed(dz, (), ())` right after `assert state(dz)["step"] == "branch-review"` (find it with `grep -n branch-review`; the test ends with the card blocked and the step `finished`). It becomes `reviewed(dz, (), (), ())`. Every other `reviewed(dz, …)` call in that file reviews a plan with `PLAN_LENSES` and stays. This one edit is smaller than patching `review_lenses` in `env`, so take it.
9. `docs/muster/reference.md`, section "Pipeline runs", the `--plan` paragraph: the sentences from "Then reviewers read the whole branch, one lens each" to "with one fix round for p1 findings." become: "Then reviewers read the whole branch, one lens each, three at most. Every lens in `docs/review-lenses.md` is read; with more than three, the first three in file order run and the findings comment names the rest on a line `Lenses not run: <names>`. A repo with no lens file gets correctness, invariants and simplicity, and simplicity findings rank no higher than p2. One fix round follows for p1 findings."

**Verify:** `bash scripts/test-engine.sh tests/test_contract.py tests/test_pipeline_text.py tests/test_pipeline_branch.py tests/test_pipeline_loop.py tests/test_pipeline_design.py && node --test herdr/mods/forge/contract.test.js`

## Task 4
**`agents.json` and its two tests**

**Exists because:** the names of the agent kinds live in `taskFor` and `pickAgent` in forge, in `herdr_core.APPS`, in the plan skill's prose and in the engine's four adapters. Without one table a kind added on one side is silently missing on the other, and Home would offer an agent the engine cannot start.
**Model:** `haiku`
**Files:** new `engine/tests/contract/agents.json`. Changed `engine/tests/test_contract.py`, `herdr/mods/forge/contract.test.js`.
**Interfaces:** consumes pull request A1's `config.KINDS`, `core.adapter(kind).command(...)` and `core.kind_of`. Produces `agents.json`: per kind, its name (the key), the host's names for it (`hc_app` is hc's, `herdr_key` is Herdr's program key) and the start argv (`argv`). Phase 4 reads `herdr_key` and the kind names. No run-time code reads `agents.json`: `model.js` imports nothing and `engine/pyproject.toml:15` packages only `muster`. `argv` is what forge's plan skill hands hc to start a builder of that kind. The engine's adapters build their own argv and share only the program name with it. The fixture holds no skill-call syntax.
**Steps:**
1. Write `agents.json`:

```json
{"api": 1,
 "kinds": {
  "claude": {"hc_app": "claude-code", "herdr_key": "claude", "argv": ["claude", "--model", "{model}"]},
  "codex": {"hc_app": "codex", "herdr_key": "codex", "argv": ["codex", "--no-daemon"]},
  "pi": {"hc_app": "pi", "herdr_key": "pi", "argv": ["pi", "--provider", "{provider}", "--model", "{model}"]},
  "omp": {"hc_app": "omp", "herdr_key": "omp", "argv": ["omp"]}}}
```

Sources: `herdr_key` from `herdr/mods/forge/model.js:80-86`. `hc_app` from `engine/muster/hosts/herdr_core.py:36`: only `claude-code` differs from the kind's name. `argv` for claude, pi and codex from `skills/plan/SKILL.md:46`. The plan skill dispatches no omp builder, so the omp `argv` is the bare program, which starts its terminal UI in the current folder.
2. Failing Python test, the adapters' side:

```python
def test_agents_table_matches_the_adapters_and_the_host_names():
    from muster import config
    from muster.hosts import herdr_core

    table = json.loads((CONTRACT / "agents.json").read_text())
    assert table["api"] == core.API and tuple(table["kinds"]) == config.KINDS
    for kind, row in table["kinds"].items():
        assert set(row) == {"hc_app", "herdr_key", "argv"}, kind
        assert herdr_core.APPS.get(row["hc_app"], row["hc_app"]) == kind
        argv = core.adapter(kind).command("m", ["muster", "hook"], "/tmp/settings.json")
        assert argv[0] == row["argv"][0] == kind, (kind, argv)
        assert core.kind_of({"kind": kind}) == kind
    assert core.kind_of({}) == "claude"
```

The adapter check compares the program name only. The engine's argv adds hooks, permission flags and an extension, and it has neither `--no-daemon` nor `--provider`: those two are forge's hc dispatch flags (`skills/plan/SKILL.md:46`). Do not add them to an adapter here.
3. Failing Node test, `pickAgent` and the kind keys in `model.js` (add `taskFor`, `pickAgent` to the import):

```js
test("agents: pickAgent, the kind keys in model.js and the plan skill agree with agents.json", () => {
  const table = JSON.parse(fixture("agents.json")), plan = skill("plan");
  assert.deepEqual(Object.keys(table.kinds), ["claude", "codex", "pi", "omp"]);
  const plain = taskFor("not-a-kind", "start");
  for (const [kind, row] of Object.entries(table.kinds)) {
    assert.deepEqual(Object.keys(row), ["hc_app", "herdr_key", "argv"], kind);
    assert.equal(row.argv[0], kind);
    assert.notEqual(taskFor(row.herdr_key, "start"), plain, `${kind} is a kind key in model.js`);
    assert.equal(pickAgent([{ key: "zz", installed: true }, { key: row.herdr_key, installed: true }], [{ key: row.herdr_key, status: "idle" }]).key, row.herdr_key);
  }
  const shown = (argv) => JSON.stringify(argv).replace("{model}", (argv[0] === "pi" ? "<PI_MODEL>" : "<chosen-builder-model>")).replace("{provider}", "<PI_PROVIDER>");
  for (const kind of ["claude", "pi", "codex"]) assert.ok(plan.includes(shown(table.kinds[kind].argv)), kind);
});
```

`taskFor` gives a key it does not know plain words, so a different answer shows the key is one `model.js` names. The test does not record what `taskFor` returns: that syntax is Home's alone.
4. Run the Node test. It passes with no change to `model.js`. If it fails, the fixture is wrong, not `model.js`.

**Verify:** `bash scripts/test-engine.sh tests/test_contract.py -k agents && node --test herdr/mods/forge/contract.test.js`

## Task 5
**`muster status --json` on both backends, and `"api": 1` in every JSON output**

**Exists because:** a surface has no single read of runs and waiting decisions. Home would have to read muster's data folder itself, and no surface can tell a changed output shape from a broken one.
**Model:** `sonnet`
**Files:** new `engine/muster/status.py`, `engine/tests/test_status.py`, `engine/tests/contract/status/files.json`, `hermes.json`, `unknown-api.json`. Changed `engine/muster/cli.py`, `engine/muster/inbox.py`, `engine/muster/adhoc.py`, `engine/tests/test_contract.py`, `engine/tests/test_kanban_contract.py`, `engine/tests/test_cli.py`, `herdr/mods/forge/contract.test.js`, `docs/muster/reference.md`.
**Interfaces:** consumes `core.API` (task 1) and `core.kind_of` (pull request A1). Produces `status.snapshot(now=None)`, `status.main(args)`, `status.cards()`, the three status fixtures (phase 4 reads them) and the top-level keys `api, backend, runs, requests, reviews, blocked`. A request belongs to the run whose `card` equals the request's `ledger`. Each backend lists only its own runs: `muster status --json` is the files backend and `hermes muster status --json` the Hermes one. A surface that wants both calls both and tags each run with the backend that printed it.
**Steps:**
1. Field sources. Every run key of the design's sample, in this order (`title` comes after `pr`, as in the sample, in `status.entry()` below and in the Node `RUN` list):

| Key | Source |
|---|---|
| `card` | the run folder's name |
| `repo` | the record (`run.json` or `launch.json`) |
| `clone`, `branch`, `base` | the record's `launch` (`engine/muster/launcher.py:132-133`). An issue run has them only there |
| `worktree` | `record["worktree"]` when set (`engine/muster/pipeline.py:293`), else `launch["path"]` |
| `host` | `launch["host"]`, else `"herdr"` (`engine/muster/adhoc.py:381`) |
| `agent` | `core.kind_of(launch)`: the launch record's `kind`, else `"claude"` |
| `locked_in` | `bool(record.get("pipeline") or record.get("role"))`. True for a pipeline run and a single role run. False only for the old builder: a plain `--brief` run or an issue run, whose records have neither key (`engine/muster/adhoc.py:470-473`, `engine/muster/intake.py:224-234`) |
| `role` | `record["role"]` for a single role run, else `null` (a pipeline run's record says `coder` for every step, `engine/muster/adhoc.py:407`, so it is not shown) |
| `state`, `text` | `progress.state`. `state` is the key up to its first colon. `text` is unchanged, emoji included |
| `step`, `tasks` | `pipeline.json` (`engine/muster/pipeline.py:255-268`) for a pipeline run, else `null` |
| `pr` | the pipeline state's `pr`, else the text of the `review` activity file (`engine/muster/progress.py:9`), else `null` |
| `title` | the record's `title`, else `""` |
| `updated_at` | the newest activity mtime, else the record file's mtime, as an integer |

A run is listed when its card is on the board and not archived, the same filter `inbox.list_` uses (`engine/muster/inbox.py:121`).
2. Fixtures. `status/files.json` is the `status --json` sample in the design's point 5 with these changes: set `"text": "🟡 Your decision: question · since 14:02"`, add a second run after it, a run of the old builder (`"card": "t_c0b1c2d3"`, branch `fix/lens-cap`, `"locked_in": false`, `"role": null`, `"state": "launched"`, `"text": "Dispatched 14:00 · waiting for the builder to start"`, `"step": null`, `"tasks": null`, `"pr": null`), one request `{"id": "0123456789abcdef", "kind": "question", "ledger": "t_ad4cb79d", "run": {"repo": "jasonrr/forge", "pane": "p1", "kind": "adhoc", "branch": "feat/status-json"}, "questions": [{"text": "Retry?", "header": "Pipeline", "multi": false, "options": [{"label": "Retry", "description": ""}]}], "choices": [["Retry", "Skip", "Stop the pipeline"]], "actions": null, "recommended": null, "card": null, "tool": null}`, and one blocked entry `{"card": "t_5e6f7a8b", "title": "Lens cap", "block_kind": "capability", "reason": "launch failed at pane: no window"}`. `reviews` stays `[]`. The first run keeps the sample's `"locked_in": true, "role": null`. Runs are printed in card id order, runs from `runs/` before issue runs, so the second card's id must sort after the first. `status/hermes.json`: `"backend": "hermes"`, one run (`"card": "t_220"`, `"branch": "muster/12"`, `"locked_in": false`, `"role": null`, `"step": null`, `"tasks": null`, `"pr": null`, `"state": "working"`), and empty `requests`, `reviews`, `blocked`. `status/unknown-api.json` is `files.json` with `"api": 2`. The `"kind": "adhoc"` inside the request is the engine's stored value and is not shown to a person.
3. Failing unit tests, new `engine/tests/test_status.py`, on the `home` pattern of `engine/tests/test_inbox.py:12-15` (`standalone_home` then `config.load_file()`). Build the world with the real writers: a card with `ledger.save(config.settings["board"], {...})` using the record shape in `ledger.create` (`engine/muster/ledger.py:123-125`) and a fixed id, `core.save_json(runs.run_dir(card) / "run.json", {...})`, `pipeline.save(card, {...})`, `decisions.create("question", card, held=True, wait=None, run={...}, questions=[...], choices=[...])` as `pipeline.stop` does (`engine/muster/pipeline.py:871-879`), and `core.save_json(core.intake_dir() / card / "launch.json", {...})` for an issue run. Tests:
   - `test_a_pipeline_run_is_locked_in_with_step_and_tasks`: record has `pipeline: True, role: "coder"`, state has `step: "review"`, three tasks with one `done`, `pr: "u"`. Expect `locked_in is True`, `role is None`, `step == "review"`, `tasks == {"done": 1, "total": 3}`, `pr == "u"`.
   - `test_an_open_question_makes_the_state_waiting_without_a_suffix`: expect `state == "waiting"` and `text.startswith("🟡 Your decision: question")`.
   - `test_a_role_run_is_locked_in_and_the_old_builder_is_not`: `role: "debugger"` gives `locked_in is True` and `role == "debugger"`. Neither key gives `locked_in is False` and `role is None`.
   - `test_an_issue_run_is_read_from_intake`: a `launch.json` with `repo`, `title` and a `launch` holding `clone, branch, base, path, host` gives `branch == "muster/12"`, `locked_in is False`, `worktree == launch["path"]`.
   - `test_an_archived_or_unreadable_run_is_left_out`: one card with `status: "archived"`, one `run.json` holding `{not json`. Expect neither in `runs` and exit 0.
   - `test_status_prints_one_object_with_the_api`: `cli.standalone(["status", "--json"]) == 0` and the output's keys are exactly `["api", "backend", "runs", "requests", "reviews", "blocked"]` with `api == 1`, `backend == "files"`.
   - `test_decisions_list_and_launch_carry_the_api`: the first key of the `decisions list --json` output is `api`, with value 1. For launch, monkeypatch `adhoc.launch_run` to return `{"card": "t_1"}`, run `cli.standalone(["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--brief", "b.md"])` and assert the output is `{"api": 1, "card": "t_1"}`.
4. Failing contract test in `engine/tests/test_contract.py`. It compares shapes, since ids and times differ per run:

```python
def shape(value):
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [shape(v) for v in value]
    return {type(None): "null", bool: "bool", int: "number", float: "number", str: "string"}[type(value)]


def test_status_fixtures_have_the_shape_the_engine_prints(standalone_home, monkeypatch):
    from tests.test_status import files_world, hermes_world

    for name, world in (("files.json", files_world), ("hermes.json", hermes_world)):
        want = json.loads((CONTRACT / "status" / name).read_text())
        got = world(monkeypatch)
        assert shape(got) == shape(want), name
        assert [(r["locked_in"], r["role"], r["state"], r["step"]) for r in got["runs"]] == [(r["locked_in"], r["role"], r["state"], r["step"]) for r in want["runs"]]
    assert json.loads((CONTRACT / "status" / "unknown-api.json").read_text())["api"] != core.API
```

`files_world(monkeypatch)` and `hermes_world(monkeypatch)` live in `engine/tests/test_status.py`. Each calls `status.snapshot(now)` on a world that holds exactly what its fixture shows: the same number of runs, requests, blocked cards, options and choices, a string where the fixture has a string and `None` where it has `null`. `files_world` calls `config.load_file()` first. `hermes_world` runs second: it sets `config.standalone` to `False` with `monkeypatch.setattr`, and replaces `status.cards` with a function returning `[{"id": "t_220", "title": "T", "status": "ready", "key": None, "block_kind": None, "comments": []}]`, because no Hermes runs in the unit suite. Its run is an issue run (`launch.json`). It needs `progress.touch("t_220", "launched", json.dumps({"dir": <d>, "sha256": "x"}))`, then `progress.touch("t_220", "tool")`, and `launcher.seen_at` patched to return `now`, so the state is `working` (the last return of `progress.state`).
5. Failing Hermes test in `engine/tests/test_kanban_contract.py`, on its `k` fixture (`:21-52`), so both ledgers answer `status.cards()` alike: create a card with `--idempotency-key design:t_1:v1:abc`, block it with `--kind capability` and the reason `why`, create and archive a second card. For the `hermes` param put the folder of `HERMES` first on `PATH` with `monkeypatch.setenv` (`status.cards` runs `hermes kanban show`), set `config.settings["board"]` to `muster`, and let `core.board_db()` find the throwaway home (`engine/muster/core.py:124-135`). Assert `status.cards()` returns one entry with `key == "design:t_1:v1:abc"`, `status == "blocked"`, `block_kind == "capability"` and `comments[-1]["body"] == "why"` on both params.
6. Failing Node test, so phase 4 starts from fixtures a test already reads:

```js
test("status: the fixtures carry the version and the keys Home reads", () => {
  const RUN = ["card", "repo", "clone", "branch", "base", "worktree", "host", "agent", "locked_in", "role", "state", "text", "step", "tasks", "pr", "title", "updated_at"];
  const kinds = Object.keys(JSON.parse(fixture("agents.json")).kinds);
  for (const name of ["files.json", "hermes.json"]) {
    const s = JSON.parse(fixture("status", name));
    assert.deepEqual(Object.keys(s), ["api", "backend", "runs", "requests", "reviews", "blocked"], name);
    assert.equal(s.api, 1);
    for (const r of s.runs) {
      assert.deepEqual(Object.keys(r), RUN, name);
      assert.ok(typeof r.locked_in === "boolean" && (r.locked_in || r.role === null) && kinds.includes(r.agent) && !r.state.includes(":"));
    }
  }
  assert.notEqual(JSON.parse(fixture("status", "unknown-api.json")).api, 1);
});
```

7. New `engine/muster/status.py`:

```python
"""status: one read-only picture of every live run and of what waits on a person, for any surface (surface API v1).
Nothing here moves a card, answers a request or starts a process that writes."""

import contextlib
import json
import sqlite3
import time

from . import config, conversation, core, decisions, inbox, progress, runs


def cards():
    """Every card that is not archived, as inbox.reviews and inbox.blocked read one: id, title, status, key,
    block_kind, comments. Under Hermes the key and the block kind are read from the board db, read-only, as
    launcher.block_kind does: `kanban list --json` carries neither, and it writes to the board."""
    if config.standalone:
        from . import ledger

        return [c for c in ledger.cards(config.settings["board"]) if c["status"] != "archived"]
    with contextlib.closing(sqlite3.connect(f"file:{core.board_db()}?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT id, title, status, idempotency_key, block_kind FROM tasks "
                          "WHERE status != 'archived' ORDER BY created_at").fetchall()
    found = []
    for card, title, status, key, kind in rows:
        comments = []
        if status == "blocked":  # Hermes writes a block's reason as "BLOCKED: <reason>"; the files ledger writes it bare
            shown = json.loads(core.kanban("show", card, "--json"))["comments"]
            comments = [{**c, "body": c["body"].removeprefix("BLOCKED: ")} for c in shown]
        found.append({"id": card, "title": title, "status": status, "key": key, "block_kind": kind, "comments": comments})
    return found


def records():
    """(card, record, file) of every run: runs/<card>/run.json (old builder, role, pipeline), then intake/<card>/launch.json
    (issue runs). An unreadable record is skipped: one bad file must not hide every other run."""
    for file in [*sorted(runs.runs_dir().glob("*/run.json")), *sorted(core.intake_dir().glob("*/launch.json"))]:
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get("repo") and isinstance(rec.get("launch"), dict):
            yield file.parent.name, rec, file


def entry(card, rec, file, now, waits):
    from . import pipeline  # lazy, as runs.flush imports it: pipeline imports adhoc at module level

    launch, step, tasks, pr = rec["launch"], None, None, None
    if rec.get("pipeline"):
        state = pipeline.load(card)
        step, pr = state["step"], state.get("pr")
        tasks = {"done": sum(t["state"] == "done" for t in state["tasks"]), "total": len(state["tasks"])}
    times = progress.mtimes(card)
    if pr is None and "review" in times:
        pr = (progress.activity(card) / "review").read_text().strip() or None
    key, text, _ = progress.state(card, now, waits.get(card, []), conversation.load(card), False)
    return {"card": card, "repo": rec["repo"], "clone": launch.get("clone"), "branch": launch.get("branch"),
            "base": launch.get("base"), "worktree": rec.get("worktree") or launch.get("path"),
            "host": launch.get("host") or "herdr", "agent": core.kind_of(launch),
            "locked_in": bool(rec.get("pipeline") or rec.get("role")),  # false only for the old builder
            "role": None if rec.get("pipeline") else rec.get("role"), "state": key.split(":", 1)[0], "text": text,
            "step": step, "tasks": tasks, "pr": pr, "title": rec.get("title") or "",
            "updated_at": int(max(times.values(), default=file.stat().st_mtime))}


def snapshot(now=None):
    now = time.time() if now is None else now
    live = cards()
    known, waits, found = {c["id"] for c in live}, progress.needs(decisions.open_requests()), []
    for card, rec, file in records():
        if card not in known:
            continue
        try:
            found.append(entry(card, rec, file, now, waits))
        except runs.ERRORS as error:
            runs.log(f"{card} status: {error}")
    return {"api": core.API, "backend": "files" if config.standalone else "hermes", "runs": found,
            "requests": inbox.requests(), "reviews": inbox.reviews(live), "blocked": inbox.blocked(live)}


def main(args):
    core.prepare_env()
    print(json.dumps(snapshot()))
    return 0
```

`status.cards()` reads Hermes's kanban `tasks` table with SQL outside `muster/hermes_private.py`. This extends the exception the engine already has for read-only board queries: `block_kind` in `engine/muster/launcher.py` and `last_event` in `engine/muster/runs.py` both open the board database with `mode=ro` for a field `kanban show --json` lacks. The Hermes-param test of step 5 in `engine/tests/test_kanban_contract.py` is the loud check for the table shape: a Hermes release that renames a column fails it. That test skips inside a shut-in role (no `hermes` there), so the coordinator runs it outside.

`core.kind_of` is the reader of the launch record's `kind` key. A record written before agent kinds has none and reads `claude`. Under Hermes each blocked card costs one `hermes kanban show` call, which is the approved surface for comments. `--json` is accepted and the output is always JSON: no surface reads a text form.
8. `engine/muster/cli.py`: add `"status": ("status", "main"),` to `SUBCOMMANDS` and `sub.add_parser("status", help="every live run and what waits on a person, as one JSON object").add_argument("--json", action="store_true")` in `setup`. Add `["status", "--json"]` to `test_parser_accepts`.
9. `engine/muster/inbox.py:119`: `out = {"api": core.API, "requests": requests()}`. `adhoc.launch`, its `print(json.dumps(run))` line (find it with `grep -n 'print(json.dumps(run' engine/muster/adhoc.py`; it is near `:571`): `print(json.dumps({"api": core.API, **run}))`. The key is added at print time only and never saved to `run.json`. No test asserts either whole object. The one whole-object assert, `engine/tests/test_pipeline_runs.py:172`, is `recover`'s output, which is not changed.
10. Manual: in `docs/muster/reference.md`, add `"api": 1,` as the first key of the `list --json` object (the fenced object under "`list --json` prints one object") and one bullet each for `muster status --json` (the top-level keys and the run keys) and `muster plan check <file> [--json]` (the three exit codes).

**Verify:** `bash scripts/test-engine.sh -rs tests/test_status.py tests/test_contract.py tests/test_kanban_contract.py tests/test_inbox.py tests/test_cli.py tests/test_standalone_e2e.py && node --test herdr/mods/forge/contract.test.js`

## Task 6
**The pipeline removes the plan and writes the Deviations bullets before the pull request is ready**

**Exists because:** a handed-off run sends its plan to `main` and leaves no Deviations record, while forge's review removes the plan and both forge skills write the bullets (`docs/decisions/2026-11-19-plans-off-main.md`).
**Model:** `sonnet`
**Files:** new `engine/tests/contract/deviations.md`. Changed `engine/muster/pipeline.py`, `engine/muster/publish.py`, `engine/tests/test_pipeline_branch.py`, `engine/tests/test_pipeline_loop.py`, `engine/tests/test_pipeline_text.py`, `engine/tests/test_publish.py`, `engine/tests/test_pipeline_design.py`, `engine/tests/test_contract.py`, `docs/muster/reference.md`, `herdr/mods/forge/contract.test.js`.
**Interfaces:** consumes the conclude flow (`conclude_step`, `engine/muster/pipeline.py:767-785`). Reads the run keys `plan` and `design` (paths on the branch, set by task 8) and falls back to `state["design"]`, so it is complete for `--design` runs before task 8 lands. Produces state key `fix_head`, task key `head`, and the functions `pipeline.deviations`, `pipeline.with_deviations`, `pipeline.record`, `publish.added`, `publish.stage_paths`.
**Steps:**
1. Rules, each from forge's skills:
   - The two paths. The plan is `run["plan"]`, else `docs/plans/<state["design"]>`. The design is `run["design"]`, else `docs/decisions/<state["design"]>`. A run with neither key and no `state["design"]` has neither path.
   - The plan is removed only when the branch added it (`skills/review-branch/SKILL.md:47`), in every pipeline run.
   - Bullets go under `## Deviations` in the design when the run has one and the file is in the worktree. Otherwise the same bullets are posted as one pull request comment with marker `deviations`, through `publish.comment` (`engine/muster/publish.py:163-172`), the place the pipeline already puts review notes.
   - The commit holds those two paths and nothing else, staged by path. This keeps the planner rule (only the plan and the design, `accept_plan`, `engine/muster/pipeline.py:589-595`) true for this commit too.
   - A run with skipped work never reaches this code: its pull request stays a draft with its plan (`conclude_step`, `:771-774`).
2. Fixture `engine/tests/contract/deviations.md`: a design tail as the pipeline leaves it, ending with one newline. Lines: `## Deviations`, a blank line, `- T1 commit 1a2b3c4 — deviation: none — parked: none`, `- T2 commit 5d6e7f8 — deviation: 2 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"`, `- review commit 9a8b7c6 — deviation: one fix round for the branch review's p1 findings — parked: none`.
3. Failing tests.
   - `engine/tests/test_pipeline_text.py`, `test_deviations_and_the_design_section`: with `state = {"tasks": [{"n": 1, "state": "done", "rounds": 0, "p3": [], "head": "1a2b3c4d"}, {"n": 2, "state": "done", "rounds": 2, "p3": [{}], "head": "5d6e7f80"}], "fix_head": "9a8b7c6d"}`, `pipeline.deviations(state)` equals the fixture's three bullet lines. `pipeline.with_deviations("# D\n\ntext\n", bullets)` ends with the fixture's text. `with_deviations("# D\n\n## Deviations\n\nNone.\n\n## Later\nx\n", bullets)` drops `None.`, keeps `## Later` after the bullets, and applied twice returns the same text.
   - `engine/tests/test_contract.py`, `test_deviations_fixture_is_what_the_pipeline_writes`: the three bullets from the same state equal the fixture's bullet lines.
   - `engine/tests/test_publish.py`, `test_stage_paths_names_only_the_given_paths` and `test_added_asks_git_for_files_the_branch_added`, on that file's `argvs(git, …)` helper (`:173-174`): `stage_paths(RUN, ["docs/plans/x.md"], ["docs/decisions/x.md"])` runs `git … rm -q -- docs/plans/x.md` then `git … add -- docs/decisions/x.md` and never `add -A`. `added(RUN, "docs/plans/x.md")` runs `diff --name-only --diff-filter=A origin/<base>...HEAD -- docs/plans/x.md`.
   - `engine/tests/test_pipeline_branch.py`, `test_the_plan_leaves_and_the_design_gets_its_bullets_before_ready`: make the `pipe` run look like a `--design` run. First create `Path(run(br)["worktree"]) / "docs" / "decisions"` with `mkdir(parents=True, exist_ok=True)` and write `x.md` in it with `# D\n`, then set `s = state(br)`, `s["design"] = "x.md"`, `pipeline.save(br["card"], s)`. Patch `publish.added` to return `True` (the `fakes` recording `stage_paths` stays). Then `to_conclude(br)`, `passing(br)`, `settle(br)`. Assert `br["staged"][-1] == (["docs/plans/x.md"], ["docs/decisions/x.md"])`, `"stage_paths"` comes before `"ready"` in `br["calls"]`, the design file now holds `- T1 commit ` and `- T2 commit `, and the last commit message in `br["commits"]` is `Remove the plan; record deviations`. Repeat with no state key and `run.json` saved with `plan = "docs/plans/p.md"` and `design = "docs/decisions/x.md"`: the `br["staged"][-1]` is `(["docs/plans/p.md"], ["docs/decisions/x.md"])`.
   - Same file, `test_a_run_with_no_design_file_posts_the_bullets_as_a_comment`: no design file, `publish.added` returns `False`. Assert a comment with marker `deviations` whose text starts `Deviations\n\n- T1 commit `, and `br["ready"] == 1`.
   - Same file, `test_a_replayed_conclude_writes_no_second_bullet`: run the first test's flow, then set the step back to `conclude` as `test_a_crash_between_complete_and_the_save_finishes` does (`:245-250`) with the card `ready`, settle again, and assert each bullet appears once in the design file.
4. Node test in `herdr/mods/forge/contract.test.js`:

```js
test("deviations: the pipeline's bullets have the shape the build and review skills write", () => {
  const bullets = fixture("deviations.md").split("\n").filter((l) => l.startsWith("- "));
  assert.equal(bullets.length, 3);
  for (const b of bullets) assert.match(b, /^- (T\d+|review) commit [0-9a-f]{7,40} — deviation: .+ — parked: .+$/);
  assert.ok(skill("build").includes("`- T<n> commit <hash> — deviation: <what left the plan and why, or none> — parked: <issue urls or none>`"));
  assert.ok(skill("review-branch").includes("`- review commit <hash> — deviation: <what changed and why> — parked: <issue urls or none>`"));
});
```

5. `engine/muster/publish.py`, after `stage` (`:79-104`):

```python
def added(run, path):
    """Whether this branch added `path`: it is in HEAD and not on origin/<base>. Forge's rule for the plan it removes."""
    return bool(core.run([*git_of(run), "diff", "--name-only", "--diff-filter=A", f"origin/{run['base']}...HEAD",
                          "--", path], env=repo_only_env()).strip())


def stage_paths(run, remove=(), add=()):
    """Stage exactly these paths, never `add -A`: `remove` leaves the branch, `add` is taken as the worktree has it."""
    git = git_of(run)
    for path in remove:
        core.run([*git, "rm", "-q", "--", path], env=repo_only_env())
    if add:
        core.run([*git, "add", "--", *add], env=repo_only_env())
```

6. `engine/muster/pipeline.py`:
   - `new_state` (`:263-268`) adds `"fix_head": None`.
   - `tick` (`:679`): before `task["state"] = "done"` add `task["head"] = publish.head(run)`. The reviewer is read-only, so HEAD is the task's last commit.
   - `branch_fix_step` (`:742`): before `goto(run, state, "branch-rereview")` add `state["fix_head"] = publish.head(run)`.
   - Add after `comment` (`:246-248`):

```python
def deviations(state):
    """The design's Deviations bullets in forge's shape (skills/build step 5, skills/review-branch gate step 2)."""
    out = []
    for t in (t for t in state["tasks"] if t["state"] == "done"):
        what = "none" if not t["rounds"] else (f"{t['rounds']} fix round{'' if t['rounds'] == 1 else 's'} after a failed "
                                               "check or a review finding")
        parked = (f"p3 notes in the pull request comment \"Task {t['n']}: notes from the review, not fixed\""
                  if t["p3"] else "none")
        out.append(f"- T{t['n']} commit {(t.get('head') or 'unknown')[:7]} — deviation: {what} — parked: {parked}")
    if state.get("fix_head"):
        out.append(f"- review commit {state['fix_head'][:7]} — deviation: one fix round for the branch review's p1 "
                   "findings — parked: none")
    return out


def with_deviations(text, bullets):
    """The design's text with each bullet once under ## Deviations: the section is made at the end when missing, and
    a lone "None." goes once there is a bullet."""
    lines = text.rstrip("\n").split("\n")
    if "## Deviations" not in lines:
        lines += ["", "## Deviations"]
    start = lines.index("## Deviations") + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    body = [s for s in lines[start:end] if s.strip() and s.strip() != "None."]
    body += [b for b in bullets if b not in body]
    return "\n".join(lines[:start] + [""] + body + ([""] + lines[end:] if lines[end:] else [])) + "\n"
```

   - Add before `conclude_step` (`:773`):

```python
def record(run, state):
    """Before the pull request is ready: the plan leaves the branch and the design gets its Deviations bullets, in one
    commit of those two paths. Safe to repeat: a removed plan is no longer added by the branch, and a bullet already
    in the file is not written again. With no design file in the worktree the bullets are a pull request comment."""
    old = state.get("design")  # a --design run names both files by the design's file name
    plan = run.get("plan") or (f"docs/plans/{old}" if old else None)
    design = run.get("design") or (f"docs/decisions/{old}" if old else None)
    bullets, worktree = deviations(state), Path(run["worktree"])
    publish.guard(run)
    publish.refuse_merged(run)
    remove = [plan] if plan and publish.added(run, plan) else []
    target, add = (worktree / design if design else None), []
    if target and target.is_file() and not target.is_symlink() and target.resolve().is_relative_to(worktree.resolve()):
        target.write_text(with_deviations(target.read_text(), bullets))  # muster's own process, never through a link out
        add = [design]
    else:
        publish.comment(run, "Deviations\n\n" + "\n".join(bullets), "deviations")
    if remove or add:  # a run with neither file has nothing to commit: its bullets are the comment above
        publish.stage_paths(run, remove, add)
        publish.publish(run, message="Remove the plan; record deviations", draft=True, pr_body=checklist(state["tasks"]))
```

   - `conclude_step` (its `try`, `:776-779`): the `try` body becomes `record(run, state)` then `publish.ready(run)`. The existing `except core.LaunchError` already asks the human. A `core.CommandError` propagates and the next flush repeats the step, as for `ready` today. `publish.publish` commits only when something is staged (`engine/muster/publish.py:129-134`), so a repeat with nothing to do makes no commit.
7. Extend the `fakes` helper (`engine/tests/test_pipeline_loop.py`, the `publish` fakes beside `guard` and `commit`) so every existing conclude test runs without a real git. Add `"staged": []` to the dict `p`, and next to the other `publish` fakes:

```python
    def stage_paths(run, remove=(), add=()):  # publish.stage_paths(run, remove=(), add=()), as step 5 defines it
        p["calls"].append("stage_paths")
        p["staged"].append((list(remove), list(add)))
    monkeypatch.setattr(publish, "added", lambda run, path: False)
    monkeypatch.setattr(publish, "stage_paths", stage_paths)
```

`p["staged"]` is then a list of `(remove, add)` pairs, one per call, and `"stage_paths"` is in `p["calls"]` for each. Task 8's test reads both. The `env` fixture of `engine/tests/test_pipeline_design.py` already uses `p["staged"]` for something else, the file names its fake index holds. Rename that one to `p["indexed"]` in `env` (find them with `grep -n '"staged"\|staged=' engine/tests/test_pipeline_design.py`: the `p.update(...)` call and the fakes `fake_run`, `stage` and `commit`), or its fakes and the new one would share one list. Tests that read `Path(run(br)["worktree"]) / "docs" / "decisions"` create that folder first with `mkdir(parents=True, exist_ok=True)` when the fake host does not.

The `pipe` run has no design file, so every test that reaches a finished conclude now also records one `deviations` comment and no extra commit. Update the asserts that count comments after a finished conclude (`engine/tests/test_pipeline_branch.py` has one: find it with `grep -n comments engine/tests/test_pipeline_branch.py`) to expect it or to filter by marker.
8. `docs/muster/reference.md`, section "Pipeline runs", the `--plan` paragraph: the sentence "At the end muster marks the pull request ready and the card completes like any build; a coder session stays open so a send-back still works." becomes: "At the end muster removes the plan from the branch when the branch added it, and writes one `- T<n> commit <hash> — deviation: … — parked: …` bullet per task, plus one for the review's fix round, under `## Deviations` in the design (as one pull request comment when the run has no design file in the worktree). It commits only those paths as `Remove the plan; record deviations`, then marks the pull request ready, and the card completes like any build; a coder session stays open so a send-back still works. A run with skipped work does none of this: its pull request stays a draft with its plan."

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_branch.py tests/test_pipeline_text.py tests/test_pipeline_loop.py tests/test_pipeline_design.py tests/test_publish.py tests/test_contract.py && node --test herdr/mods/forge/contract.test.js`

## Task 7
**Branch types are `feat|fix|chore|deps` everywhere**

**Exists because:** `muster launch` accepts `deps/<name>` and the plan skill tells the planner the type must be feat, fix or chore. Phase 4 joins runs to tracks by `(repo, branch)`, so Home must keep reading `deps/` and `muster/<n>` branches.
**Model:** `haiku`
**Files:** new `engine/tests/contract/branches.json`. Changed `engine/tests/test_contract.py`, `herdr/mods/forge/contract.test.js`, `skills/plan/SKILL.md`.
**Interfaces:** consumes `adhoc.BRANCH` (`engine/muster/adhoc.py:47`) and `tracks()` (`herdr/mods/forge/model.js:106-139`). Produces the fixture phase 4's join tests reuse.
**Steps:**
1. `branches.json`: `{"types": ["feat", "fix", "chore", "deps"], "valid": ["feat/status-json", "fix/login-500s", "chore/import-muster", "deps/bump-node-22"], "invalid": ["feature/x", "muster/12", "feat/", "feat/Upper"], "issue_run": {"branch": "muster/12", "slug": "12"}}`.
2. Python test:

```python
def test_branch_types_match_the_fixture():
    from muster import adhoc

    table = json.loads((CONTRACT / "branches.json").read_text())
    assert adhoc.BRANCH.pattern.startswith("(" + "|".join(table["types"]) + ")/")
    assert all(adhoc.BRANCH.fullmatch(b) for b in table["valid"])
    assert not any(adhoc.BRANCH.fullmatch(b) for b in table["invalid"])
```

3. Node test (add `tracks` to the import). It fails on the skill line until step 4:

```js
test("branches: Home reads every type and an issue run's branch, and the plan skill names the same types", () => {
  const table = JSON.parse(fixture("branches.json"));
  const all = [...table.valid, table.issue_run.branch];
  const worktrees = [{ path: "/r", branch: "main", main: true }, ...all.map((b, i) => ({ path: `/w/${i}`, branch: b, main: false }))];
  const got = tracks({ worktrees });
  assert.deepEqual(got.map((t) => t.branch), all);
  assert.deepEqual(got.map((t) => t.slug), all.map((b) => b.replace(/^[^/]+\//, "")));
  assert.equal(got.at(-1).slug, table.issue_run.slug);
  assert.ok(skill("plan").includes(`type ∈ ${table.types.join("|")}`));
});
```

4. `skills/plan/SKILL.md:14`: change `type ∈ feat|fix|chore` to `type ∈ feat|fix|chore|deps`. No change to `model.js` or `skills/start`: `branchFor` keeps producing `fix/` for a bug and `feat/` otherwise (`herdr/mods/forge/model.js:162-167`, mirrored at `skills/start/SKILL.md:17`), and both accept any branch that already exists.
5. `skills/plan/SKILL.md`, the same paragraph (`:14`): its sentence "Header: goal, design file path, branch name (`<type>/<slug>`, type ∈ feat|fix|chore|deps), and the verification command for the whole feature." becomes "Header: the goal; the design as one line of exactly this shape, ``**Design:** `docs/decisions/<file>.md` ``, above the first `##` heading (`muster launch --plan` reads that line to carry the design); the branch name (`<type>/<slug>`, type ∈ feat|fix|chore|deps); and the verification command for the whole feature." The line shape is the one task 8's `pipeline.design_of` matches (a path under `docs/decisions/` ending in `.md`, backticks optional). Add the Node assert beside step 3's test:

```js
test("plan skill: the header names the design on one line the engine can read", () => {
  const text = skill("plan");
  assert.ok(text.includes("**Design:** `docs/decisions/<file>.md`"));
  assert.match(text, /\*\*Design:\*\* `docs\/decisions\/<file>\.md`/);
});
```

The assert fails until this edit is made.

**Verify:** `bash scripts/test-engine.sh tests/test_contract.py -k branch && node --test herdr/mods/forge/contract.test.js`

## Task 8
**A `--plan` run carries its plan and the design it names in a first commit `plan: <name>`**

**Exists because:** work handed off must leave the same record as work done together. Forge's build commits the plan and the design first (`skills/build/SKILL.md:14`) and `accept_plan` does it for a `--design` run. A `--plan` run puts neither on the branch, so its checklist links nowhere and its Deviations bullets have no design to go into.
**Model:** `sonnet`
**Files:** changed `engine/muster/adhoc.py`, `engine/muster/pipeline.py`, `engine/muster/publish.py`, `engine/tests/test_pipeline_design.py`, `engine/tests/test_pipeline_loop.py`, `engine/tests/test_pipeline_text.py`, `engine/tests/test_publish.py`, `docs/muster/reference.md`.
**Interfaces:** consumes `publish.stage_paths` and `pipeline.record` (task 6) and `checklist` (task 2). Produces two keys in `run.json`, so in the launch JSON: `"plan": "docs/plans/<file>"` on every `--plan` run, and `"design": "docs/decisions/<file>"` on a `--design` run and on a `--plan` run whose header names a design that is in the clone. Each is a path on the branch. `design` is set even when the design is already committed on `main`. So once the launch JSON is back, a caller (phase 3's skills, phase 4's Home) deletes each of those paths, relative to the clone, from the main checkout only when git does not track it there: `git -C <clone> ls-files --error-unmatch <path>` fails. A tracked file is left alone. Also produces state keys `plan_committed` and `plan_link`, and `pipeline.design_of`, `pipeline.place_docs`, `pipeline.commit_plan`, `publish.staged`. The header line a plan names its design with is `**Design:** docs/decisions/<file>.md`, with or without backticks around the path. Task 7 puts that shape into the plan skill; phase 3 writes it into `standards/plan-format.md`.
**Steps:**
1. Rules.
   - The plan's file name must match `adhoc.DESIGN_NAME` (`engine/muster/adhoc.py:49`). A launch with another name is refused before any card with `the plan's file name must be plain and end in .md`.
   - The design is the first line before the first `## ` heading that matches `_DESIGN` (step 3), when `<clone>/docs/decisions/<name>` is a file. `adhoc.read_design` reads it, so an empty or oversized one refuses the launch before any card. A plan that names no design, or one that is not in the clone, launches with the plan only.
   - Muster keeps its own copies (`<run folder>/plan.md`, `design.md`). They are written into the worktree before the first session when absent, and written again just before the commit, so a session's edit never reaches the `plan:` commit.
   - The commit is made in `coder_step` before task 1's base is recorded. So task 1's review diff does not hold the two files, and "the coder changed nothing" (`:647-648`) still fires for task 1: the limit an earlier draft accepted does not arise.
   - When the base already holds both files unchanged, nothing is staged and no commit is made.
   - After the commit, each checklist line links its task as forge's does: ` (https://github.com/<repo>/blob/<sha>/<plan path>#task-<n>)` after the title.
   - Intended: `commit_plan` pushes and opens the draft pull request with only the `plan: <name>` commit, before task 1's check has passed. Forge's build does the same (`skills/build/SKILL.md`, "First commit, then the draft PR"), so a run stopped at task 1 leaves a draft holding the plan and the design, which is the record a person needs to pick the work up.
   - A `--plan` launch refuses when the design its header names differs from `origin/<base>`'s copy, with the `--design` wording, so the plan commit never replaces a newer design.
2. Failing tests.
   - `engine/tests/test_pipeline_text.py`, `test_design_of_reads_the_plan_header`: ``design_of("# Plan: x\n\n**Design:** `docs/decisions/d.md`. More words.\n\n## Task 1\n")`` is `"d.md"`. It is `None` for a plan with no such line, for one whose `**Design:**` line comes after the first `## ` heading, and for the path `docs/decisions/../x.md`. `test_checklist_links_each_task`: `pipeline.checklist([{"n": 1, "title": "A", "state": "done"}, {"n": 2, "title": "B", "state": "skipped"}], "https://github.com/o/r/blob/abc/docs/plans/x.md").split("\n")[2:]` is ``["- [x] T1 — `A` (https://github.com/o/r/blob/abc/docs/plans/x.md#task-1)", "- [ ] T2 — `B` (https://github.com/o/r/blob/abc/docs/plans/x.md#task-2) (skipped by the human; commits made before the skip remain)"]``.
   - `engine/tests/test_publish.py`, `test_staged_reads_the_index`: `publish.staged(RUN)` runs `diff --cached --name-only` and is `True` only when it prints a path.
   - `engine/tests/test_pipeline_design.py`, `test_a_plan_run_commits_its_plan_and_design_first(env, tmp_path)`: use that file's `env` fixture (the `pipe` fakes plus its fake git) as `p = env`, not a second `fakes` call. `settle` is already in that file's import from `tests.test_pipeline_loop` (check the import line, and add `settle` only if it is missing). Write `DESIGN` to `Path(p["clone"]["path"]) / "docs" / "decisions" / "d.md"`, write `tmp_path / "plan.md"` holding ``"**Design:** `docs/decisions/d.md`\n\n" + PLAN``, and launch it with `adhoc.launch_run(p["clone"]["path"], "fix/y", "Build it", None, plan=str(plan_file))` as the `pipe` fixture does (the file's own `launch(p, design=None)` helper is for `--design` only). Assert the returned run has `plan == "docs/plans/plan.md"` and `design == "docs/decisions/d.md"`, and both files are in the worktree. Overwrite the worktree's plan with `x`, then `settle(p)`. Assert `p["plan_commits"]` has one entry with message `plan: plan`, `p["staged"] == [([], ["docs/plans/plan.md", "docs/decisions/d.md"])]` (task 6's recording `stage_paths`) with `"stage_paths"` before the plan commit's `"publish"` in `p["calls"]`, the worktree's plan holds the launched text again, the state has `plan_committed` and a `plan_link` ending `/docs/plans/plan.md`, and the task commit that follows is `Task 1: Do part one`. A second `settle` adds no plan commit.
   - Same file: a launch on `fix/z` whose header names `docs/decisions/missing.md` returns a run with `plan` and no `design` key. A launch with the plan file named `my plan.md` raises `core.LaunchError` and makes no card. `test_a_design_launches_a_planner` also asserts the run's `design == "docs/decisions/" + NAME`.
   - Same file, failing test for the stale-design refusal, `test_a_plan_launch_refuses_a_design_that_differs_from_the_base(env, tmp_path)`: write `DESIGN` to the clone's `docs/decisions/d.md` and the plan with its `**Design:**` header as above, set `env["origin"] = DESIGN + "newer\n"` (what the fake `git show origin/main:…` returns), and launch on `fix/w`. Expect `core.LaunchError` matching `docs/decisions/d.md on origin/main differs from the file given: push the approved version first` and `not calls(env["board"], "create")`. Then set `env["origin"] = DESIGN` and expect the launch to succeed with `design == "docs/decisions/d.md"`. It mirrors `test_a_design_that_differs_from_the_one_on_the_base_is_refused`.
3. Code.
   - `engine/muster/pipeline.py`: after `_LENS` (`:51`) add `_DESIGN = re.compile(r"^\*\*Design:\*\*\s*`?docs/decisions/([A-Za-z0-9][A-Za-z0-9._-]*\.md)`?")`. After `parse` add `design_of(text)`: for each line of `text.splitlines()`, return `None` at the first line that starts with `## `, return `m.group(1)` at the first line `_DESIGN` matches, and return `None` at the end.
   - `engine/muster/adhoc.py`, `launch_run`. Anchor every edit on its text, not a line number. Before the `if plan:` / `elif design:` chain add `design_name = design_text = None`: the `--design` check further down tests `design_name`, and a `--plan` launch now sets it too. In the `if plan:` branch, before the plan is read, add `plan_name = Path(plan).name` and the name check of step 1. After the line `tasks = pipeline.parse(plan_text)` add `named = pipeline.design_of(plan_text)` and `if named and (clone / "docs" / "decisions" / named).is_file(): design_name, design_text = read_design(clone, f"docs/decisions/{named}")`.
   - Compare that design with the base's copy, as `--design` does. The block under the comment `# the worktree is cut from the base` reads `origin/{base}:docs/decisions/{design_name}` and raises `core.LaunchError(f"docs/decisions/{design_name} on origin/{base} differs from the file given: push the approved version first")` when the two differ. `base` is chosen after the `if plan:` branch, so the new check lives in that block: change its guard from `if design:` to `if design_name:` for the `git show` comparison, and keep the `docs/plans/{design_name} is already on origin` check under `if design:`, since a `--plan` run brings its own plan. Without the comparison `commit_plan` could overwrite a newer design on the branch with a stale local copy.
   - In the `if plan or design:` block (find `run["pipeline"] = True`) the `new_state` call stays as it is. `if plan:` also sets `run["plan"] = f"docs/plans/{plan_name}"` next to its audit-copy write. Replace the `else:` that writes `design.md` with a separate `if design_name:` holding `run["design"] = f"docs/decisions/{design_name}"` and that `write_text` line. All of it stays before `run.json` is written.
   - `publish.py`, after `stage_paths`: `staged(run)` returns `bool(core.run([*git_of(run), "diff", "--cached", "--name-only"], env=repo_only_env()).strip())`.
   - `checklist(tasks, link=None)`: when `link` is set, each of the three lines gets `f" ({link}#task-{t['n']})"` right after `{title}`. Every caller passes `state.get("plan_link")`: `coder_step`, `tick`, `branch_fix_step`, `skip`, and task 6's `record`. `accept_plan` keeps `checklist(tasks)` for its `publish.publish` call, then sets `state["plan_link"] = f"https://github.com/{run['repo']}/blob/{publish.head(run)}/docs/plans/{name}"` and calls `publish.set_body(run, checklist(tasks, state["plan_link"]))` before its p3 comment.
   - `ensure_sessions`, inner `prepare` (`:301-302`): after the `if state.get("design"):` block add `elif run.get("plan"): place_docs(run, rec["path"])`.
   - `coder_step` (`:626-634`): before its first `try`, add `try: commit_plan(run, state)` with `except (core.LaunchError, core.CommandError) as error: return stop(run, state, f"publishing failed: {adhoc.last_line(error)}")`.
   - Add after `place_design`:

```python
def place_docs(run, worktree, fresh=False):
    """A --plan run's plan and design in the worktree, from muster's own copies in the run folder. fresh: write them
    again, so the plan commit holds what was launched, not a session's edit. Never through a link out."""
    worktree, directory = Path(worktree), runs.run_dir(run["card"])
    for key, copy in (("plan", "plan.md"), ("design", "design.md")):
        if not run.get(key):
            continue
        target = worktree / run[key]
        if target.is_symlink() or not target.parent.resolve().is_relative_to(worktree.resolve()):
            raise core.LaunchError(f"{run[key]} leaves the worktree")
        target.parent.mkdir(parents=True, exist_ok=True)
        if fresh or not target.exists():
            target.write_text((directory / copy).read_text())


def commit_plan(run, state):
    """A --plan run's first commit, `plan: <name>`: the plan and the design its header names and nothing else, as
    accept_plan makes it for a --design run. Safe to repeat: nothing staged makes no commit."""
    if state.get("plan_committed") or not run.get("plan"):
        return
    publish.guard(run)
    publish.refuse_merged(run)
    place_docs(run, run["worktree"], fresh=True)
    publish.stage_paths(run, add=[run[key] for key in ("plan", "design") if run.get(key)])
    if publish.staged(run):
        publish.publish(run, message=f"plan: {Path(run['plan']).stem}"[:72], draft=True,
                        pr_body=checklist(state["tasks"]))
    link = f"https://github.com/{run['repo']}/blob/{publish.head(run)}/{run['plan']}"
    state.update(plan_committed=True, plan_link=link, pr=publish.pr_url(run))
    save(run["card"], state)
    if state["pr"]:
        publish.set_body(run, checklist(state["tasks"], link))
```

4. `fakes` (`engine/tests/test_pipeline_loop.py:47-91`): add `"plan_commits": []` to `p`, fake `publish.staged` to return `True`, and make the fake `commit` append a message that starts `plan: ` to `p["plan_commits"]` and return before it touches `p["commits"]` or `p["head"]`. The existing asserts on task commits then stand. In `engine/tests/test_pipeline_design.py`, `env` replaces `publish.publish` with its own `commit` that takes the `plan: ` messages itself, so `fakes`'s commit is never reached for them: make it append the message to `p["plan_commits"]` first. (`p["staged"]` in that file is already renamed `p["indexed"]` by task 6, so it does not clash with the recording `stage_paths`.) Run the five pipeline test files and fix the asserts that compare a body with `pipeline.checklist(tasks)` (they now pass the state's `plan_link`) or count `p["bodies"]`.
5. `docs/muster/reference.md`, section "Pipeline runs". In the `--plan` paragraph, after the sentence that ends "is refused before any card exists.", add: "Muster's first commit, `plan: <name>`, holds the plan and the design its header names (the line ``**Design:** `docs/decisions/<file>.md` ``, when that file is in the clone and matches the base's copy). It pushes and opens the draft pull request before task 1's check has run, and the checklist links each task to the plan. The launch JSON gains `plan` and `design`, the paths on the branch." In the last paragraph, "`design.md` (the design, `--design` runs only)" becomes "`design.md` (the design: for `--design`, and for `--plan` when its header names one in the clone)".

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_design.py tests/test_pipeline_loop.py tests/test_pipeline_branch.py tests/test_pipeline_runs.py tests/test_pipeline_text.py tests/test_publish.py tests/test_contract.py`

## No-muster check

Run on the finished branch:

`env PATH="$(dirname "$(command -v node)"):/usr/bin:/bin" sh -c '! command -v muster && bash hooks/session-start.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js' && git diff --quiet origin/main...HEAD -- herdr/mods/forge/model.js herdr/mods/forge/main.js herdr/mods/forge-show hooks pi show`

It proves three things. Forge's own tests pass with no `muster` on PATH, since the Node contract tests read fixture files and never run the engine. No Home, hook, pi or show source changed in this phase. And the forge-side changes are three skill text edits, listed here:

- `skills/plan/SKILL.md`: the `muster plan check` paragraph is behind `command -v muster`, and says to skip the step without it. The type list gains `deps`, and the header's design line has one stated shape.
- `skills/review-branch/SKILL.md`: the lens rule and the one-line finding shape. These two apply without muster. They are the design's point 3 ("both sides read every lens", "at most three reviewers and says which lenses it left out") and its findings row. Forge's default lens list itself does not change: it was already correctness, invariants, simplicity capped at p2.

## Live run

On a throwaway GitHub repository, from a separate `MUSTER_HOME`, on the herdr-core host. Record each result as a Deviations bullet in the design.

1. `export MUSTER_HOME=$(mktemp -d)`. Write `$MUSTER_HOME/config.toml` with the throwaway repo in `repos` and `host = "herdr-core"`. Install the engine from this branch: `uv tool install --editable engine --force`.
2. In the throwaway clone, commit a `docs/review-lenses.md` with four lenses, simplicity last, and push it to `main`.
3. `muster plan check engine/tests/contract/plan/valid.md` prints `ok: 2 tasks` and exits 0. `muster plan check engine/tests/contract/plan/invalid-no-verify.md` exits 1 with `Task 2 has no Verify command`.
4. Write a short approved design to the clone as `docs/decisions/2026-11-29-live.md` with two small requirements. Run `muster launch --cwd <clone> --branch deps/live-contract --title "Live contract" --design docs/decisions/2026-11-29-live.md`. The output's first key is `"api": 1` and it holds `"design": "docs/decisions/2026-11-29-live.md"`.
5. Run `muster flush` once a minute (or a crontab line). While it runs, `muster status --json | jq '.runs[0] | {locked_in, role, step, tasks, state, pr}'` shows `"locked_in": true`, `"role": null`, a moving `step`, and `tasks.done` rising.
6. Once the draft pull request exists, `gh pr view <n> --json body -q .body` shows lines `- [x] T1 — …`. Open Herdr Home on the clone: the track for `deps/live-contract` shows `1 of N` progress, which it did not before this phase.
7. When the branch review posts, the comment's second paragraph is `Lenses not run: simplicity`.
8. When the run finishes: `gh pr view <n> --json isDraft -q .isDraft` is `false`, `git ls-tree -r --name-only origin/deps/live-contract -- docs/plans` prints nothing, and `git show origin/deps/live-contract:docs/decisions/2026-11-29-live.md` ends with a `## Deviations` section holding one `- T<n> commit` bullet per task.
9. A `--plan` launch carries its plan and design. In the clone write, uncommitted, `docs/decisions/2026-11-29-live2.md` and a one-task `docs/plans/2026-11-29-live2.md` whose header has the line ``**Design:** `docs/decisions/2026-11-29-live2.md` ``. Run `muster launch --cwd <clone> --branch chore/live-carry --title "Live carry" --plan docs/plans/2026-11-29-live2.md`. The output holds `"plan": "docs/plans/2026-11-29-live2.md"` and `"design": "docs/decisions/2026-11-29-live2.md"`. The branch's first commit is `plan: 2026-11-29-live2` with exactly those two files, and the pull request body's line links `#task-1`. When the run finishes, the design on the branch ends with one `- T1 commit` bullet and the branch has no `docs/plans` file.
10. Hermes backend: on a scratch `HERMES_HOME` with the plugin installed from this branch (phase 1's install proof), `hermes muster status --json | jq .backend` prints `"hermes"`, and the whole-phase Verify line shows `tests/test_kanban_contract.py` not skipped.

## Not in this phase

- **`engine/prompts/standards/` (design, review, plan-format, implement, debug)**, the skills reading them, **the probe log a review with no findings must leave**, and **the `coordinate` skill**: phase 3. This phase leaves the default lens list and the finding shape written once per side, held equal by the fixtures.
- **The brainstorm, plan, debug and start skills asking "How do you want to hand this over?"**, and **the caller removing the draft plan and design from the main checkout** once the launch JSON is back (it deletes each path in its `plan` and `design` keys only when git does not track it: `git ls-files --error-unmatch <path>` fails): phase 3 for the skills, phase 4 for Home.
- **A surface reading both backends and showing the union**: phases 4 and 5. Here each backend's `status` lists only its own runs.
- **Home reading `status --json`, joining runs to tracks, refusing an unknown `api`, the "handed off" and "not locked in" row words, and `ROLE_KINDS`**: phase 4. This phase only ships the fixtures and a test that reads them.
- **`muster launch --bug` and `--issue`, the "design needed" card under `reviews`, and labelled issues taking the handed-off route**: phase 7. Until then an issue run is an old-builder run and reads `"locked_in": false`.
- **Deleting the old builder, its prompts and plain `--brief`**: phase 8. This phase does not edit them. After phase 8 no run reads `"locked_in": false`.
- **Model tiers in `agents.json`**: not here. `model_tiers` is on main already and is a setting, not a fixture; `agents.json` names kinds only.
- **`engine/muster/kinds.py`, `kinds.skill_call` and skill-call syntax in `agents.json`**: cut by the design (point 3: the engine starts no skills).
- **The `grade` key in the status JSON**: cut by the design. `locked_in` replaces it (point 5).
- **`muster tier`, a per-kind tier lookup for skills, and reviewer panes that follow the session's kind**: cut by the design ("Cut and why").
- **Any `MUSTER_PANE` skill environment**: cut by the design (point 4).
- **`docs/surfaces.md`**: phase 5. This phase adds the two commands to the engine reference only.
- **`"api": 1` on `muster recover` and `muster decisions show`**: cut. `show` prints the stored request file as it is, and `recover`'s object is read by no surface in the design. Add it when a surface parses one.
- **A text form of `muster status`**: cut. Nothing reads it, and `decisions list` already prints the human-readable lines.
- **A JavaScript lens-file or findings parser**: cut. No forge code parses either, since the skills read them as prose. A parser used only by a test would be dead code.
- **`planTasks` skipping code fences, and a `deps/` branch from a labelled issue in `branchFor`**: cut. The plan format forbids a fenced heading, and nothing asks for an issue label that means `deps`.
- **`muster wait`, a daemon, a push channel**: the design cuts them (point 5). Phase 5 keeps `muster wait` as a conditional task.

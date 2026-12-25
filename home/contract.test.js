// The formats forge and the engine share, read from engine/tests/contract/ (engine/tests/test_contract.py reads the same files).
// Tests only: model.js imports nothing. Paths are relative to this file, as model.test.js reads skills/start/SKILL.md.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pickAgent, planTasks, progress, taskFor, tracks, launchArgv, runs } from "./model.js";

const fixture = (...p) => readFileSync(new URL(`../engine/tests/contract/${p.join("/")}`, import.meta.url), "utf8");
const skill = (name) => readFileSync(new URL(`../skills/${name}/SKILL.md`, import.meta.url), "utf8");
const standard = (name, file = "standard.md") => readFileSync(new URL(`../skills/${name}/${file}`, import.meta.url), "utf8");
const adapter = (name) => readFileSync(new URL(`../multiplexers/${name}.md`, import.meta.url), "utf8");

test("plan: planTasks reads the valid fixture as the engine does", () => {
  const want = JSON.parse(fixture("plan", "valid.tasks.json")).map((t) => ({ n: t.n, title: t.title, done: false }));
  assert.deepEqual(planTasks(fixture("plan", "valid.md"), null), want);
});

test("plan: the plan skill checks the plan with muster when muster is installed", () => {
  const text = skill("plan");
  assert.match(text, /command -v muster/);
  assert.match(text, /muster plan check "\$HERE\/docs\/plans\/<plan-file>"/);
  // The step is a paragraph, not a bullet, so it sets HERE in its own command: unset, the check reads a wrong path and is skipped.
  assert.match(text, /`HERE=\$\(git rev-parse --show-toplevel\); muster plan check "\$HERE/);
});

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
  assert.ok(text.includes("`bash ../../hooks/pr-tasks.sh tick <n>`"));
  const script = readFileSync(new URL("../hooks/pr-tasks.sh", import.meta.url), "utf8");
  assert.ok(script.includes('sed "s/^- \\[ \\] T$n /- [x] T$n /"'));
});

test("lenses: the review skill holds the one default list and the three-reviewer rule", () => {
  const cases = JSON.parse(fixture("lenses", "cases.json")), text = standard("review-branch");
  const at = cases.default.map((name) => text.indexOf(`**${name}**`));
  assert.ok(at.every((i) => i >= 0) && at.every((i, n) => n === 0 || i > at[n - 1]), "default lenses, in order");
  assert.match(text, /at most three/);
  assert.match(text, /Lenses not run: /);
  assert.match(text, /cap at p2/);
});

test("findings: the review skill names every field of a finding and the engine's verdict words", () => {
  const text = standard("review-branch"), f = JSON.parse(fixture("findings", "valid.json")).findings;
  assert.ok(text.includes("`<severity> <verdict> <file:line>: <summary> Scenario: <scenario>`"));
  for (const word of new Set(f.flatMap((x) => [x.severity, x.verdict]))) assert.match(text, new RegExp(word, "i"));
});

test("agents: pickAgent, the kind keys in model.js and the plan skill agree with agents.json", () => {
  const table = JSON.parse(fixture("agents.json"));
  assert.deepEqual(Object.keys(table.kinds), ["claude", "codex", "pi", "omp"]);
  const plain = taskFor("not-a-kind", "start");
  for (const [kind, row] of Object.entries(table.kinds)) {
    assert.deepEqual(Object.keys(row), ["hc_app", "herdr_key", "argv"], kind);
    assert.equal(row.argv[0], kind);
    assert.notEqual(taskFor(row.herdr_key, "start"), plain, `${kind} is a kind key in model.js`);
    assert.equal(pickAgent([{ key: "zz", installed: true }, { key: row.herdr_key, installed: true }], [{ key: row.herdr_key, status: "idle" }]).key, row.herdr_key);
  }
  const shown = (argv) => JSON.stringify(argv).replace("{model}", (argv[0] === "pi" ? "<PI_MODEL>" : "<chosen-build-model>")).replace("{provider}", "<PI_PROVIDER>");
  for (const kind of ["claude", "pi", "codex"]) assert.ok(adapter("herdr-app").includes(shown(table.kinds[kind].argv)), kind);
  // #166: an interactive Codex session is unconfined on every launch path (start skill, plan skill, Home's buttons), as the engine's plain run is.
  assert.ok(table.kinds.codex.argv.includes("--dangerously-bypass-approvals-and-sandbox"));
  assert.ok(adapter("herdr-app").includes(shown(table.kinds.codex.argv)), "start, in herdr-app.md");
  assert.ok(adapter("herdr").includes('codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox'), "herdr: Codex starts with its own server and its sandbox off");
  assert.deepEqual(launchArgv({ key: "codex", run: ["codex", "--no-daemon"] }), table.kinds.codex.argv);
});

test("status: the fixtures carry the version and the keys Home reads", () => {
  const REQ_TAIL = ["unready", "tool", "checks", "release"];
  const RUN = ["card", "repo", "clone", "branch", "base", "worktree", "pane", "multiplexer", "agent", "locked_in", "role", "state", "text", "step", "tasks", "pr", "title", "updated_at", "activity", "release", "run_state", "problem", "actor", "why", "kind", "chat", "approve", "reply", "problems", "worktree_own"];
  const kinds = Object.keys(JSON.parse(fixture("agents.json")).kinds);
  for (const name of ["files.json", "release.json"]) {
    const s = JSON.parse(fixture("status", name));
    assert.deepEqual(Object.keys(s), ["api", "backend", "runs", "complete", "omitted", "requests", "reviews", "blocked", "problems", "releases", "repos"], name);
    assert.equal(s.api, 3);
    for (const q of s.requests) assert.deepEqual(Object.keys(q).filter((k) => REQ_TAIL.includes(k)).slice(-4), REQ_TAIL, name);
    for (const q of s.requests) assert.equal(Object.keys(q).at(-1), "release", name);
    for (const r of s.runs) {
      assert.deepEqual(Object.keys(r).filter((key) => !["can_stop", "stop", "stop_pr", "worktree_presence"].includes(key)), RUN, name);
      if ("can_stop" in r) assert.equal(r.can_stop, true, name);
      if (r.kind === "full-access") {
        assert.ok(["available", "unavailable", "removed"].includes(r.worktree_presence), name);
        assert.equal(r.worktree_own, r.worktree_presence === "available", name);
      }
      assert.ok(typeof r.locked_in === "boolean" && (r.locked_in || r.role === null) && kinds.includes(r.agent) && !r.state.includes(":"));
      assert.equal(typeof r.worktree_own, "boolean", name);
      assert.deepEqual(Object.keys(r.activity), ["step", "end", "tools", "failed", "waiting", "commits"], name);
      for (const key of ["tools", "failed", "waiting", "commits"]) assert.equal(r.activity[key].length, 24, name);
    }
  }
  assert.notEqual(JSON.parse(fixture("status", "unknown-api.json")).api, 3);
});

test("status: Home preserves every question on the run's optional ask", () => {
  const status = JSON.parse(fixture("status", "files.json"));
  const ask = JSON.parse(fixture("status", "nowait-ask.json"));
  status.runs.at(-1).ask = ask;
  assert.deepEqual(runs(status, "files").runs.at(-1).ask, ask);

});

test("status: Home normalizes resolved merges from older engines and preserves a ready pull request", () => {
  for (const { name, status, state, runState } of JSON.parse(fixture("status", "merge-cases.json"))) {
    const parsed = runs({ api: 3, runs: [{ card: "t_merge", branch: "feat/x", ...status }] }, "files").runs[0];
    assert.deepEqual([parsed.state, parsed.runState, parsed.text], [state, runState, status.text], name);
  }
});

test("deviations: the pipeline's bullets have the shape the build and review skills write", () => {
  const bullets = fixture("deviations.md").split("\n").filter((l) => l.startsWith("- "));
  assert.equal(bullets.length, 3);
  for (const b of bullets) assert.match(b, /^- (T\d+|review) commit [0-9a-f]{7,40} — deviation: .+ — not fixed: .+$/);
  assert.ok(skill("build").includes("`- T<n> commit <hash> — deviation: <what left the plan and why, or none> — not fixed: <issue urls or none>`"));
  assert.ok(skill("review-branch").includes("`- review commit <hash> — deviation: <what changed and why> — not fixed: <issue urls or none>`"));
});

test("branches: Home reads every type and an issue run's branch, and the plan skill names the same types", () => {
  const table = JSON.parse(fixture("branches.json"));
  const all = [...table.valid, table.issue_run.branch];
  const worktrees = [{ path: "/r", branch: "main", main: true }, ...all.map((b, i) => ({ path: `/w/${i}`, branch: b, main: false }))];
  const got = tracks({ worktrees });
  assert.deepEqual(got.map((t) => t.branch), all);
  assert.deepEqual(got.map((t) => t.slug), all.map((b) => b.replace(/^[^/]+\//, "")));
  assert.equal(got.at(-1).slug, table.issue_run.slug);
  assert.ok(standard("plan").includes(`type ∈ ${table.types.join("|")}`));
});

test("the skills carry the mockup folder with the design", () => {
  const rule = readFileSync(new URL("../engine/prompts/standards/design.md", import.meta.url), "utf8");
  assert.match(rule, /docs\/decisions\/<design file name without \.md>-mockup\//);
  assert.doesNotMatch(rule, /ASCII mockups with realistic data/);
  for (const name of ["brainstorm", "plan", "build"]) assert.match(skill(name), /<design-stem>-mockup/, name);
  assert.match(readFileSync(new URL("../engine/skills/coordinate/SKILL.md", import.meta.url), "utf8"), /-mockup\//);
  const out = '[ ! -d docs/decisions/<design-stem>-mockup ] || mv -n docs/decisions/<design-stem>-mockup "$ROOT/docs/decisions/"';
  const bringIn = '[ ! -d "$ROOT/docs/decisions/<design-stem>-mockup" ] || mv -n "$ROOT/docs/decisions/<design-stem>-mockup" docs/decisions/';
  // One command: a second tool call has no ROOT, and mv would target /docs/decisions/.
  assert.ok(skill("brainstorm").includes(`mv -n docs/decisions/<design-file> "$ROOT/docs/decisions/" && { ${out}; }\``), "brainstorm");
  assert.match(skill("build"), /`ROOT=[^`]*; WT=[^`]*"\$WT\/docs\/decisions\/"; \[ ! -d "\$ROOT\/docs\/decisions\/<design-stem>-mockup"[^`]*`/, "build one command");
  assert.ok(skill("plan").includes(out) && skill("plan").includes(bringIn), "plan");
  assert.ok(skill("build").includes('[ ! -d "$ROOT/docs/decisions/<design-stem>-mockup" ] || mv "$ROOT/docs/decisions/<design-stem>-mockup" "$WT/docs/decisions/"'), "build");
  assert.ok(skill("build").includes("git add docs/decisions/<design-stem>-mockup"), "build commit");
  const filter = " | grep -E '^docs/(decisions|plans)/[^/]*\\.md$'";
  for (const [name, command] of [
    ["start", "git -c core.quotePath=false diff --name-only --diff-filter=A origin/main...HEAD -- docs/decisions docs/plans"],
    ["start", "git -c core.quotePath=false ls-files --others --exclude-standard docs/decisions docs/plans"],
    ["review-branch", "git -c core.quotePath=false diff --name-only --diff-filter=A origin/main...HEAD -- docs/decisions"],
    ["pause", "git -c core.quotePath=false diff --name-only --diff-filter=A origin/main...HEAD -- docs/decisions"],
  ]) assert.ok(skill(name).includes(command + filter), `${name}: ${command}`);
  assert.ok(skill("plan").includes("a path inside a `-mockup` folder is not a design"), "plan list");
});

test("plan skill: the header names the design on one line the engine can read", () => {
  const text = standard("plan");
  assert.ok(text.includes("**Design:** `docs/decisions/<file>.md`"));
  assert.match(text, /\*\*Design:\*\* `docs\/decisions\/<file>\.md`/);
});

test("herdr review: the brief reaches the pane as a file, never as a shell argument", () => {
  // The brief carries standard.md, whose backticks a shell would run inside double quotes.
  const text = skill("review-branch");
  assert.ok(!text.includes('"<brief>"'));
  assert.ok(adapter("herdr").includes('harness.py herdr-start <ws-id> "$TREE" review-<n> -- <agent>'));
  assert.ok(adapter("herdr").includes('-- "Read .review-<n>.md in this folder, delete it, then follow it."'));
});

const HAND = ["brainstorm", "plan", "debug", "start"];
const handing = (name) => {
  const text = skill(name), at = text.indexOf("\n## Starting a run\n");
  assert.ok(at >= 0, `${name} has no Starting a run section`);
  const rest = text.slice(at + 1), end = rest.indexOf("\n## ", 1);
  return (end < 0 ? rest : rest.slice(0, end)).trimEnd();
};

test("run start: the four skills hold one identical Starting a run section, in the design's words", () => {
  const first = handing(HAND[0]);
  for (const name of HAND.slice(1)) assert.equal(handing(name), first, name);
  for (const words of [
    "Where does it work?",
    "**Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.",
    "**Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask. Each step is tested and checked by a second agent before the next one starts.",
    "muster status --json", "the answer the `build-with` setting names", "../../hooks/dev-loop.sh", "--mode <mode>",
    "**Check.** Run `muster status --json >/dev/null 2>&1`",
    // mode: the mode and the flags /forge:start passes on
    "**The mode.**", "after the arguments of the forge skill you were started with", "a line `<name>: <value>` in your brief", "Ask nothing when you were started with `--sandboxed`",
    "At `auto` or `yolo`, ask nothing either", "Add `--agent <kind>` when you were started with `--agent <kind>`", "nothing on this machine can start a run now",
  ]) assert.ok(first.includes(words), words);
  // Brainstorm, plan and debug start a run from a track's worktree too: only start's small job needs the main checkout.
  assert.doesNotMatch(first, /from a worktree/);
  // The engine removes the drafts it took (take_drafts): no skill removes a file after a launch.
  for (const name of [...HAND, "coordinate"]) assert.doesNotMatch(skill(name), /rm -f --/, name);
  assert.ok(skill("start").includes("it must be new: when it already exists locally or on `origin`"));
  // A track's own worktree may hold the name a run would take.
  assert.ok(first.includes("use the first free `<branch>-2` to `-9`"));
});

// full-access-sandboxed: the skills name the question and its answers as Home's Start window does.
const OLD_ANSWERS = /How do you want to hand this over|work(ing)? on it together|hand-over question/i;
const LOWER = /full access/; // case-sensitive: "Full access" is the name of an answer, never a verb phrase
test("full-access-sandboxed: no skill names the old question or its old answers", () => {
  for (const name of [...HAND, "setup", "coordinate"]) for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(skill(name), rx, name);
  assert.ok(skill("coordinate").includes('Offer "Full access" only when you are a session that can build in that checkout with forge\'s skills.'), "coordinate keeps the guard");
  assert.doesNotMatch(readFileSync(new URL("../README.md", import.meta.url), "utf8"), /hand this over|hand the work over/i, "README.md");
  const routing = readFileSync(new URL("../hooks/routing.md", import.meta.url), "utf8");
  for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(routing, rx, "hooks/routing.md");
  assert.ok(routing.includes('the answer to "Where does it work?" that the `build-with:` line names'), "hooks/routing.md");
  assert.ok(skill("setup").includes('when a skill asks "Where does it work?": **Full access** (the default) or **Sandboxed**'));
});

test("run start: each skill starts from its own written thing, and none sends a brief without a role", () => {
  assert.ok(skill("brainstorm").includes("--design docs/decisions/<design-file>"));
  assert.ok(skill("plan").includes("--plan docs/plans/<plan-file>"));
  assert.ok(skill("debug").includes('--bug "$REPORT"') && skill("debug").includes('--brief "$REPORT" --role debugger'));
  assert.ok(skill("start").includes('--brief "$BRIEF" --role coder --verify "$VERIFY"'));
  for (const name of HAND) for (const line of skill(name).split("\n")) if (line.includes("--brief")) assert.ok(line.includes("--role"), `${name}: ${line}`);
  assert.ok(skill("setup").includes("`build-with: full-access` or `build-with: sandboxed`"));
  assert.ok(skill("coordinate").includes("--mode <mode>"));
  // A shell variable does not outlast one tool call, so it is set in the call that launches.
  assert.ok(skill("debug").includes("`REPORT=<that path>`") && skill("start").includes("`BRIEF=<that path>`"));
  for (const name of ["debug", "start"]) assert.doesNotMatch(skill(name), /(REPORT|BRIEF)=\$\(mktemp\)/, name);
});

test("mode: the ask points of plan, build, review-branch and debug read the mode, in one order written once", () => {
  assert.ok(skill("plan").includes("ask neither question: take Dispatch with the default build model"));
  assert.equal(skill("plan").split("the line `mode: <mode>` (always, `mode: ask` too: main's dev-loop file must not win over the mode you were given)").length, 2); // the one Dispatch brief, ask too
  assert.ok(skill("build").includes("when exactly one plan was found, take it"));
  const rb = skill("review-branch"), routing = readFileSync(new URL("../hooks/routing.md", import.meta.url), "utf8");
  for (const w of ["run `gh pr ready <n>`, then `gh pr merge <n> --squash --match-head-commit <counted-head-sha>`", "statusCheckRollup",
    "or the merge does not happen for any reason", "do not try another way: do as `auto`"]) assert.ok(rb.includes(w), w);
  assert.ok(skill("debug").includes("or you were started with `--sandboxed`"));
  const order = "A setting (`mode`, `build-with`, `build-model`, a `<kind>-models` or `routing`) is the first of these: what the human said in this conversation; `--<name> <value>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `<name>: <value>` in your brief, which counts as the human's words; the first line `<name>: <value>` that `bash ../../hooks/dev-loop.sh` prints (the path is relative to the directory this SKILL.md is in; run it from inside the repository), which is the dev-loop file on main, never this branch's own. A mode that is anything else, or nothing, is `ask`.";
  for (const name of ["start", "brainstorm", "plan", "debug", "build", "review-branch"]) assert.ok(skill(name).includes(order), name);
  assert.ok(skill("build").includes("The mode is the `mode` setting. " + order));
  assert.ok(routing.includes(order.slice(order.indexOf("A setting ("), order.indexOf("the first line")) + "the line `<name>: <value>` of the dev-loop file on main (`.claude/dev-loop.md`), never this branch's own, whose mode the line after this block names. A mode that is anything else, or nothing, is `ask`. When the human says `routing: off`, ignore this block for this session."), "hooks/routing.md");
  assert.ok(routing.includes("the merge follows /forge:review-branch's gate") && !routing.includes("no p1 open"), "routing.md points to the gate");
});

test("mode: /forge:start takes the mode and the sandboxed flag, and starts a run from the main checkout", () => {
  const text = skill("start");
  for (const w of ["## Flags", "`--mode ask|auto|yolo`, `--sandboxed` and `--agent <kind>`", "the brief always carries the line `mode: <mode>`, `ask` too", "never a dropped `--sandboxed`", "drop `--sandboxed` (see **Flags**)", "A small job takes no mode",
    "verbatim, less any flag you dropped",
    "**Started with `--sandboxed`** (check this before you make any worktree)", "with no worktree and no new space", "The flags you were given hold for that skill too."]) assert.ok(text.includes(w), w);
  assert.ok(text.indexOf("**Started with `--sandboxed`**") < text.indexOf("**A small job can run Sandboxed instead**"));
});

test("mode: setup asks the mode and writes the exact line", () => {
  const text = skill("setup");
  for (const w of ["How much may an agent decide without you?", "**Ask** (default). It asks you each question.",
    "**Auto.** It takes the usual answer for small questions. The design and the merge stay yours.", "**Yolo.** It also merges when the tests and the review pass.",
    "`mode: ask`, `mode: auto` or `mode: yolo`", "    mode: ask\n"]) assert.ok(text.includes(w), w);
});

test("words: no skill uses a word the design bans", () => {
  for (const name of [...HAND, "build", "review-branch", "setup", "pause", "coordinate"])
    assert.doesNotMatch(skill(name), /\b(supervised|walled|grade|ad[ -]hoc)\b/i, name); // "sandboxed" is no longer retired (decide-together design); the skills still say "shut in"
});

const MODELS = "In Codex, pi or omp, a model name (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that name, with `<kind>` = `codex`, `pi` or `omp`: `bash ../../hooks/dev-loop.sh | grep -m1 '^<kind>-models:'` (the path is relative to the directory this SKILL.md is in) prints that line, and after the colon it holds entries `<name>=<model>` separated by spaces. When the line or the name is missing, pass no model, as before.";
test("agent-models: plan, build and review-branch map a model name through the agent's line, in one sentence", () => {
  for (const name of ["plan", "build", "review-branch"]) assert.equal(skill(name).split(MODELS).length, 2, name);
  const rb = adapter("herdr-app");
  for (const w of ["`-m <sonnet's model>`", "`pi --model <sonnet's model>`", "`omp --model <sonnet's model>`"]) assert.ok(rb.includes(w), w);
  const plan = adapter("herdr-app");
  for (const w of ["`\"-m\",\"<build model>\"`", "`[\"pi\",\"--model\",\"<build model>\"]`", "`[\"omp\",\"--model\",\"<build model>\"]`"]) assert.ok(plan.includes(w), w);
});

test("agent-models: plan reads build settings through the one reader", () => {
  const plan = skill("plan");
  assert.ok(plan.includes("bash ../../hooks/dev-loop.sh | grep -E '^(build-model|codex-models|pi-models|omp-models): '"));
  assert.ok(plan.indexOf("bash ../../hooks/dev-loop.sh | grep -E '^(build-model|codex-models|pi-models|omp-models): '") < plan.indexOf(MODELS));
  assert.ok(!plan.includes("find_model_config"));
  const prompt = plan.slice(plan.indexOf("- **In a multiplexer with a window:**"), plan.indexOf("  - **Dispatch:**"));
  assert.ok(prompt.includes("Use the printed `build-model:` value as the default."));
  const dispatch = plan.slice(plan.indexOf("  - **Dispatch:**"), plan.indexOf("  - **Inline:**"));
  for (const phrase of ["the printed `build-model:` value at `auto` or `yolo`", "where the file reads a `<kind>-models:` line, use the printed one"]) assert.ok(dispatch.includes(phrase), phrase);
  for (const name of ["herdr-app", "herdr"]) for (const phrase of ["pi line maps the build-model answer", "codex line maps the build-model answer", "`<kind>-models:` line, as the skill says"]) assert.ok(adapter(name).includes(phrase), `${name}: ${phrase}`);
});

test("one reader: no skill searches for the dev-loop file itself, and none copies it", () => {
  for (const name of ["start", "brainstorm", "plan", "debug", "build", "review-branch"]) {
    assert.doesNotMatch(skill(name), /for f in dev-loop\.md|for name in dev-loop\.md|grep '\^build-with:'` in/, name);
    assert.doesNotMatch(skill(name), /\$[0-9]/, `${name}: Claude Code replaces $1 in skill text with an argument`);
  }
});

test("agent-models: setup asks the other agents' models and writes one line each", () => {
  const s = skill("setup");
  for (const w of ["## 3a. Models for Codex, pi and omp", "`codex-models:`", "`pi-models:`", "`omp-models:`", "`<name>=<model>`", "provider/model"]) assert.ok(s.includes(w), w);
  assert.ok(!s.includes("other agent kinds launch bare"));
});

test("worktree from the start: brainstorm makes the track's worktree first, in this conversation", () => {
  const text = skill("brainstorm");
  assert.ok(text.indexOf("\n## Where you are\n") > 0 && text.indexOf("\n## Where you are\n") < text.indexOf("\n## Process\n"));
  const where = text.slice(text.indexOf("\n## Where you are\n"), text.indexOf("\n## Process\n"));
  for (const phrase of [
    'git -C "$ROOT" worktree add --no-track -b <branch> "$WT" origin/main',
    "call it with `path` set to the value of `$WT`, never with `name`",
    "open no space and start no agent",
    "When that file has a `## Track` heading, do it",
    "**Started with `--sandboxed`, or the `build-with` setting is `sandboxed`:** make no worktree",
  ]) assert.ok(where.includes(phrase), phrase);
  assert.doesNotMatch(text, /in the main checkout \(today's date/); // the design goes where the session is
  assert.match(text, /mv -n docs\/decisions\/<design-file> "\$ROOT\/docs\/decisions\/"/); // a Sandboxed launch reads the main checkout
  assert.match(text, /Only when the answer to "Where does it work\?" is \*\*Sandboxed\*\*, and immediately before the launch command/);
});

test("worktree from the start: plan makes the track's worktree first, writes the plan there and makes no second one", () => {
  const text = skill("plan");
  const at = text.indexOf("\n## Where you are\n");
  assert.ok(at > 0 && at < text.indexOf("\n## The plan (file)\n"));
  const where = text.slice(at, text.indexOf("\n## The plan (file)\n"));
  for (const phrase of [
    'git -C "$ROOT" worktree add --no-track -b <branch> "$WT" origin/main',
    "call it with `path` set to the value of `$WT`, never with `name`",
    "open no space and start no agent",
    "When that file has a `## Track` heading, do it",
    "**Started with `--sandboxed`, or the `build-with` setting is `sandboxed`:** make no worktree",
    '[ ! -f "$ROOT/docs/decisions/<design-file>" ] || mv -n "$ROOT/docs/decisions/<design-file>" docs/decisions/',
    "**The design is in another linked worktree:** that worktree is the track's. Make none",
    "**Bring the drafts in.**",
    "**Back in the worktree.**",
  ]) assert.ok(where.includes(phrase), phrase);
  assert.doesNotMatch(text, /Author the plan as `\$ROOT/);
  const dispatch = text.slice(text.indexOf("  - **Dispatch:**"), text.indexOf("  - **Inline:**"));
  assert.ok(dispatch.includes("From a skill that is already in the track's worktree:"));
  assert.doesNotMatch(dispatch, /mv "\$ROOT\/docs\/plans/); // the files are already in the worktree
  const inline = text.slice(text.indexOf("  - **Inline:**"), text.indexOf("  - **Defer:**"));
  assert.doesNotMatch(inline, /EnterWorktree|worktree add/);
  assert.match(text, /mv -n docs\/plans\/<plan-file> "\$ROOT\/docs\/plans\/"/); // a Sandboxed launch reads the main checkout
  assert.match(text, /Only when the answer to "Where does it work\?" is \*\*Sandboxed\*\*, and immediately before the launch command/);
  assert.doesNotMatch(text.slice(0, text.indexOf("\n---\n", 4)), /moved into the build's worktree|into its own worktree/); // the front matter says what plan does now
});

test("worktree from the start: debug makes the track's worktree before its first change, not at the start", () => {
  const text = skill("debug");
  const at = text.indexOf("\n## Before the first change\n");
  assert.ok(at > text.indexOf("\n## Find the cause\n") && at < text.indexOf("\n## Fix and exit\n"));
  const section = text.slice(at, text.indexOf("\n## Fix and exit\n"));
  for (const phrase of [
    "Find the cause where you are",
    "before the first change you mean to keep",
    "**`HERE` ≠ `ROOT`:** you are in the track's worktree. First check that its track is not finished",
    "select(.worktree == $w and .worktree_own == true and .branch != $b)", // a worktree whose run is on another branch is not this work's
    "Only when every applicable reader succeeds and none reports a finished track, work in place",
    'git -C "$ROOT" worktree add --no-track -b fix/<slug> "$WT" origin/main',
    "call it with `path` set to the value of `$WT`, never with `name`",
    "open no space and start no agent",
    "When that file has a `## Track` heading, do it",
    "Take out only what you added, by hand",
    "never restore a whole file",
    "If they say to go no further, the worktree has nothing in it",
  ]) assert.ok(section.includes(phrase), phrase);
  assert.doesNotMatch(text, /on a branch that is not the default branch/); // the fix is always on fix/<slug> now
});

test("skill text fixes: model requirements follow the harness and provider mappings are explicit", () => {
  for (const name of ["build", "review-branch"]) {
    assert.ok(skill(name).includes("In Claude Code's Agent tool"), name);
    assert.ok(skill(name).includes("When the line or the name is missing, pass no model"), name);
  }
  assert.ok(skill("setup").includes("For pi and omp, require `provider/model`"));
  assert.ok(skill("setup").includes("ask again before writing"));
});

test("a blank finished-track check needs every applicable reader", () => {
  for (const name of ["brainstorm", "plan", "debug", "start"]) {
    assert.ok(skill(name).includes("If either applicable reader fails, stop"), name);
    assert.ok(skill(name).includes("without suppressing stderr"), name);
  }
});

test("the surface contract defines activation and describes Web Home's boundaries", () => {
  const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
  assert.ok(read("GLOSSARY.md").includes("**Activation**:"));
  const text = read("docs/surfaces.md");
  for (const words of ["### Web Home", "Tailscale-User-Login", "Origin", "release code", "GET /events"]) assert.ok(text.includes(words), words);
  assert.ok(!text.includes("herdr/mods/forge/"));
  assert.ok(!text.includes("| Herdr Home | None added"));
});

test("an open brainstorm question lets the person type an answer", () => {
  assert.ok(skill("brainstorm").includes("For an open question, offer your recommended answer and let the person type their own answer."));
});

test("Sandboxed questions and finished work appear in Home; coordinators check when asked", () => {
  const words = "It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask.";
  const paths = ["brainstorm", "plan", "start", "debug", "coordinate"].map((name) => `skills/${name}/SKILL.md`);
  paths.push("engine/skills/coordinate/SKILL.md", "home/server.js", "docs/surfaces.md", "README.md");
  for (const path of paths) {
    const text = readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
    assert.ok(text.includes(words), path);
    assert.ok(!text.includes("messages you"), path);
  }
  assert.ok(skill("coordinate").includes("Nothing wakes you."));
  assert.doesNotMatch(skill("coordinate"), /the human is paged|the run reports itself|nobody hears when it ends/);
});

test("start: the skill and Home make a worktree in the same folder", () => {
  assert.ok(skill("start").includes('P="$HOME/.forge/worktrees/$(basename "$ROOT")/<branch with / replaced by ->"'));
  assert.ok(readFileSync(new URL("./load.js", import.meta.url), "utf8").includes('/.forge/worktrees/${repoName}/${branch.replace('));
});
test("herdr: each worktree create names forge's folder", () => {
  const made = adapter("herdr").match(/`herdr worktree create --cwd [^`]*`/g);
  assert.equal(made.length, 2);
  assert.ok(made[0].includes('--path "$HOME/.forge/worktrees/$(basename "<repo-root>")/<type>-<slug>"'));
  assert.ok(made[1].includes('--path "$P"')); // the Path step of skills/start/SKILL.md
});

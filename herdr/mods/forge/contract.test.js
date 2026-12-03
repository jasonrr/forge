// The formats forge and the engine share, read from engine/tests/contract/ (engine/tests/test_contract.py reads the same files).
// Tests only: model.js imports nothing. Paths are relative to this file, as model.test.js reads skills/start/SKILL.md.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pickAgent, planTasks, progress, taskFor, tracks, launchArgv } from "./model.js";

const fixture = (...p) => readFileSync(new URL(`../../../engine/tests/contract/${p.join("/")}`, import.meta.url), "utf8");
const skill = (name) => readFileSync(new URL(`../../../skills/${name}/SKILL.md`, import.meta.url), "utf8");
const standard = (name, file = "standard.md") => readFileSync(new URL(`../../../skills/${name}/${file}`, import.meta.url), "utf8");
const adapter = (name) => readFileSync(new URL(`../../../multiplexers/${name}.md`, import.meta.url), "utf8");

test("plan: planTasks reads the valid fixture as the engine does", () => {
  const want = JSON.parse(fixture("plan", "valid.tasks.json")).map((t) => ({ n: t.n, title: t.title, done: false }));
  assert.deepEqual(planTasks(fixture("plan", "valid.md"), null), want);
});

test("plan: the plan skill checks the plan with muster when muster is installed", () => {
  const text = skill("plan");
  assert.match(text, /command -v muster/);
  assert.match(text, /muster plan check "\$ROOT\/docs\/plans\/<plan-file>"/);
  // The step is a paragraph, not a bullet, so it sets ROOT in its own command: unset, the check exits 2 and is skipped.
  assert.match(text, /`ROOT=\$\(dirname [^`]*; muster plan check "\$ROOT/);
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
  assert.ok(text.includes('sed "s/^- \\[ \\] T$N /- [x] T$N /"'));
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
  const shown = (argv) => JSON.stringify(argv).replace("{model}", (argv[0] === "pi" ? "<PI_MODEL>" : "<chosen-builder-model>")).replace("{provider}", "<PI_PROVIDER>");
  for (const kind of ["claude", "pi", "codex"]) assert.ok(adapter("herdr-app").includes(shown(table.kinds[kind].argv)), kind);
  // #166: an interactive Codex session is unconfined on every launch path (start skill, plan skill, Home's buttons), as the engine's plain run is.
  assert.ok(table.kinds.codex.argv.includes("--dangerously-bypass-approvals-and-sandbox"));
  assert.ok(adapter("herdr-app").includes(shown(table.kinds.codex.argv)), "start, in herdr-app.md");
  for (const words of ["codex gets `-- --dangerously-bypass-approvals-and-sandbox`", "**codex** → `-- --dangerously-bypass-approvals-and-sandbox`"]) assert.ok(adapter("herdr").includes(words), words);
  assert.deepEqual(launchArgv({ key: "codex", run: ["codex", "--no-daemon"] }), table.kinds.codex.argv);
});

test("status: the fixtures carry the version and the keys Home reads", () => {
  const RUN = ["card", "repo", "clone", "branch", "base", "worktree", "host", "agent", "locked_in", "role", "state", "text", "step", "tasks", "pr", "title", "updated_at", "release"];
  const kinds = Object.keys(JSON.parse(fixture("agents.json")).kinds);
  for (const name of ["files.json", "hermes.json", "release.json"]) {
    const s = JSON.parse(fixture("status", name));
    assert.deepEqual(Object.keys(s), ["api", "backend", "runs", "requests", "reviews", "blocked"], name);
    assert.equal(s.api, 1);
    for (const q of s.requests) assert.equal(Object.keys(q).at(-1), "release", name);
    for (const r of s.runs) {
      assert.deepEqual(Object.keys(r), RUN, name);
      assert.ok(typeof r.locked_in === "boolean" && (r.locked_in || r.role === null) && kinds.includes(r.agent) && !r.state.includes(":"));
    }
  }
  assert.notEqual(JSON.parse(fixture("status", "unknown-api.json")).api, 1);
});

test("deviations: the pipeline's bullets have the shape the build and review skills write", () => {
  const bullets = fixture("deviations.md").split("\n").filter((l) => l.startsWith("- "));
  assert.equal(bullets.length, 3);
  for (const b of bullets) assert.match(b, /^- (T\d+|review) commit [0-9a-f]{7,40} — deviation: .+ — parked: .+$/);
  assert.ok(skill("build").includes("`- T<n> commit <hash> — deviation: <what left the plan and why, or none> — parked: <issue urls or none>`"));
  assert.ok(skill("review-branch").includes("`- review commit <hash> — deviation: <what changed and why> — parked: <issue urls or none>`"));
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

test("plan skill: the header names the design on one line the engine can read", () => {
  const text = standard("plan");
  assert.ok(text.includes("**Design:** `docs/decisions/<file>.md`"));
  assert.match(text, /\*\*Design:\*\* `docs\/decisions\/<file>\.md`/);
});

test("herdr review: the brief reaches the pane as a file, never as a shell argument", () => {
  // The brief carries standard.md, whose backticks a shell would run inside double quotes.
  const text = skill("review-branch");
  assert.ok(!text.includes('"<brief>"'));
  assert.ok(adapter("herdr").includes('herdr agent prompt <pane-id> "Read <TREE>/.review-<n>.md, delete it, then follow it."'));
});

const HAND = ["brainstorm", "plan", "debug", "start"];
const handing = (name) => {
  const text = skill(name), at = text.indexOf("\n## Handing off\n");
  assert.ok(at >= 0, `${name} has no Handing off section`);
  const rest = text.slice(at + 1), end = rest.indexOf("\n## ", 1);
  return (end < 0 ? rest : rest.slice(0, end)).trimEnd();
};

test("hand-off: the four skills hold one identical Handing off section, in the design's words", () => {
  const first = handing(HAND[0]);
  for (const name of HAND.slice(1)) assert.equal(handing(name), first, name);
  for (const words of [
    "Where does it work?",
    "**Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.",
    "**Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave, and messages you when it has a question and when the work is ready to look at. Each step is tested and checked by a second agent before the next one starts.",
    "muster status --json", "hermes muster status --json", "grep '^build-with:'", "../../hooks/level.sh", "--decide <level>", "ls-files --error-unmatch",
    "**Check.** Run `muster status --json >/dev/null 2>&1`",
    // decide-together: the level and the flags /forge:start passes on
    "**The level.**", "after the arguments of the forge skill you were started with", "a line `decide: <level>` in your brief", "Ask nothing when you were started with `--hand-off`",
    "At `auto` or `yolo`, ask nothing either", "Add `--agent <kind>` when you were started with `--agent <kind>`", "nothing on this machine can take a hand-off now",
  ]) assert.ok(first.includes(words), words);
  // Brainstorm, plan and debug hand off from a track's worktree too: only start's small job needs the main checkout.
  assert.doesNotMatch(first, /from a worktree/);
  // The launch also prints a path git ignores, which its commit does not carry: that copy must not be removed.
  assert.ok(first.includes('check-ignore -q -- "$p" || rm -f -- "${ROOT:?}/${p:?}"'));
  assert.ok(skill("start").includes("it must be new: when it already exists locally or on `origin`"));
  // The coordinator removes drafts too, and a track's own worktree may hold the name a hand-off would take.
  assert.ok(skill("coordinate").includes('check-ignore -q -- "$p" || rm -f -- "<clone>/$p"'));
  assert.ok(first.includes("use the first free `<branch>-2` to `-9`"));
});

// full-access-sandboxed: the skills name the question and its answers as Home's Start window does.
const OLD_ANSWERS = /How do you want to hand this over|work(ing)? on it together|\*\*Hand it off[.*:]|(picks|offer) "Hand it off"|hand-over question/i;
const LOWER = /full access/; // case-sensitive: "Full access" is the name of an answer, never a verb phrase
test("full-access-sandboxed: no skill names the old question or its old answers", () => {
  for (const name of [...HAND, "setup", "coordinate"]) for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(skill(name), rx, name);
  assert.ok(skill("coordinate").includes('Offer "Full access" only when you are a session that can build in that checkout with forge\'s skills.'), "coordinate keeps the guard");
  assert.doesNotMatch(readFileSync(new URL("../../../README.md", import.meta.url), "utf8"), /hand this over|hand the work over/i, "README.md");
  const routing = readFileSync(new URL("../../../hooks/routing.md", import.meta.url), "utf8");
  for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(routing, rx, "hooks/routing.md");
  assert.ok(routing.includes('the answer to "Where does it work?" that the `build-with:` line names'), "hooks/routing.md");
  assert.ok(skill("setup").includes('when a skill asks "Where does it work?": **Full access** (the default) or **Sandboxed**'));
});

test("hand-off: each skill starts from its own written thing, and none sends a brief without a role", () => {
  assert.ok(skill("brainstorm").includes("--design docs/decisions/<design-file>"));
  assert.ok(skill("plan").includes("--plan docs/plans/<plan-file>"));
  assert.ok(skill("debug").includes('--bug "$REPORT"') && skill("debug").includes('--brief "$REPORT" --role debugger'));
  assert.ok(skill("start").includes('--brief "$BRIEF" --role coder --verify "$VERIFY"'));
  for (const name of HAND) for (const line of skill(name).split("\n")) if (line.includes("--brief")) assert.ok(line.includes("--role"), `${name}: ${line}`);
  assert.ok(skill("setup").includes("`build-with: together` or `build-with: handed-off`"));
  assert.ok(skill("coordinate").includes("--decide <level>"));
  // A shell variable does not outlast one tool call, so it is set in the call that launches.
  assert.ok(skill("debug").includes("`REPORT=<that path>`") && skill("start").includes("`BRIEF=<that path>`"));
  for (const name of ["debug", "start"]) assert.doesNotMatch(skill(name), /(REPORT|BRIEF)=\$\(mktemp\)/, name);
});

test("decide-together: the ask points of plan, build, review-branch and debug read the level, in one order written once", () => {
  assert.ok(skill("plan").includes("ask neither question: take Dispatch with the default builder model"));
  assert.equal(skill("plan").split("the line `decide: <level>` (always, `decide: ask` too: the builder's copy of the dev-loop file must not win over the level you were given)").length, 2); // the one Dispatch brief, ask too
  assert.ok(skill("build").includes("when exactly one plan was found, take it"));
  const rb = skill("review-branch"), routing = readFileSync(new URL("../../../hooks/routing.md", import.meta.url), "utf8");
  for (const w of ["run `gh pr ready <n>`, then `gh pr merge <n> --squash --match-head-commit \"$(git rev-parse HEAD)\"`", "statusCheckRollup",
    "or the merge does not happen for any reason", "do not try another way: do as `auto`"]) assert.ok(rb.includes(w), w);
  assert.ok(skill("debug").includes("or you were started with `--hand-off`"));
  const order = "The level is the first of these: a level the human said in this conversation; `--decide <level>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `decide: <level>` in your brief, which counts as the human's words; the level `bash ../../hooks/level.sh` prints (the path is relative to the directory this SKILL.md is in; run it from inside the repository), which is the `decide:` line of the dev-loop file on main, never this branch's own. Anything else, or nothing, is `ask`.";
  for (const name of ["start", "brainstorm", "plan", "debug", "build", "review-branch"]) assert.ok(skill(name).includes(order), name);
  assert.ok(routing.includes(order.slice(0, order.indexOf("the level `bash")) + "the line after this block that names this repository's level, which is the `decide:` line of the dev-loop file on main, never this branch's own. Anything else, or nothing, is `ask`."), "hooks/routing.md");
  assert.ok(routing.includes("the merge follows /forge:review-branch's gate") && !routing.includes("no p1 open"), "routing.md points to the gate");
});

test("decide-together: /forge:start takes the level and the hand-off flags, and hands off from the main checkout", () => {
  const text = skill("start");
  for (const w of ["## Flags", "`--decide ask|auto|yolo`, `--hand-off` and `--agent <kind>`", "the brief always carries the line `decide: <level>`, `ask` too", "never a dropped `--hand-off`", "drop `--hand-off` (see **Flags**)", "A small job takes no level",
    "verbatim, less any flag you dropped",
    "**Started with `--hand-off`** (check this before you make any worktree)", "with no worktree and no new space", "The flags you were given hold for that skill too."]) assert.ok(text.includes(w), w);
  assert.ok(text.indexOf("**Started with `--hand-off`**") < text.indexOf("**A small job can be handed off instead**"));
});

test("decide-together: setup asks the level and writes the exact line", () => {
  const text = skill("setup");
  for (const w of ["How much may an agent decide without you?", "**Ask** (default). It asks you each question.",
    "**Auto.** It takes the usual answer for small questions. The design and the merge stay yours.", "**Yolo.** It also merges when the tests and the review pass.",
    "`decide: ask`, `decide: auto` or `decide: yolo`", "    decide: ask\n"]) assert.ok(text.includes(w), w);
});

test("words: no skill uses a word the design bans", () => {
  for (const name of [...HAND, "build", "review-branch", "setup", "shelve", "coordinate"])
    assert.doesNotMatch(skill(name), /\b(supervised|walled|grade|ad[ -]hoc)\b/i, name); // "sandboxed" is no longer retired (decide-together design); the skills still say "shut in"
});

const MODELS = "In Codex, pi or omp, a model word (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that word, with `<kind>` = `codex`, `pi` or `omp`: `grep -m1 '^<kind>-models:'` prints that line, and after the colon it holds words `<word>=<model>` separated by spaces. When the line or the word is missing, pass no model, as before.";
test("agent-models: plan, build and review-branch map a model word through the agent's line, in one sentence", () => {
  for (const name of ["plan", "build", "review-branch"]) assert.equal(skill(name).split(MODELS).length, 2, name);
  const rb = adapter("herdr-app");
  for (const w of ["`-m <sonnet's model>`", "`pi --model <sonnet's model>`", "`omp --model <sonnet's model>`"]) assert.ok(rb.includes(w), w);
  const plan = adapter("herdr-app");
  for (const w of ["`\"-m\",\"<builder model>\"`", "`[\"pi\",\"--model\",\"<builder model>\"]`", "`[\"omp\",\"--model\",\"<builder model>\"]`"]) assert.ok(plan.includes(w), w);
});

test("agent-models: plan reads builder settings from one worktree-first file", () => {
  const plan = skill("plan");
  const block = plan.match(/\*\*Read builder settings\.\*\*[^\n]*\n\n```bash\n([\s\S]*?)\n```/);
  assert.ok(block, "builder settings Bash block exists");
  const at = plan.indexOf(block[0]);
  assert.ok(at < plan.indexOf(MODELS));
  const prompt = plan.slice(plan.indexOf("- **In a multiplexer with a window:**"), plan.indexOf("  - **Dispatch:**"));
  assert.ok(prompt.includes("Use the printed `builder-model:` value as the default."));
  const dispatch = plan.slice(plan.indexOf("  - **Dispatch:**"), plan.indexOf("  - **Inline:**"));
  for (const phrase of ["the printed `builder-model:` value at `auto` or `yolo`", "where the file reads a `<kind>-models:` line, use the printed one"]) assert.ok(dispatch.includes(phrase), phrase);
  for (const name of ["herdr-app", "herdr"]) for (const phrase of ["pi line maps the builder-model answer", "codex line maps the builder-model answer", "`<kind>-models:` line, as the skill says"]) assert.ok(adapter(name).includes(phrase), `${name}: ${phrase}`);
  const dir = mkdtempSync(join(tmpdir(), "forge-plan-"));
  try {
    const main = join(dir, "main checkout"), linked = join(dir, "linked worktree");
    for (const root of [main, linked]) mkdirSync(join(root, ".claude"), { recursive: true });
    const cwd = join(linked, "subfolder"); mkdirSync(cwd);
    const file = (root, name) => join(root, ".claude", name);
    const current = "dev-loop.md", legacy = "tally-dev-loop.md";
    const settings = (word) => `builder-model: ${word}\ncodex-models: ${word}=codex-${word}\npi-models: ${word}=pi-${word}\nomp-models: ${word}=omp-${word}\n`;
    const run = (expected) => {
      const git = `git() {\n  case "$*" in\n    "rev-parse --show-toplevel") printf '%s\\n' "$FIXTURE_LINKED" ;;\n    "rev-parse --path-format=absolute --git-common-dir") printf '%s/.git\\n' "$FIXTURE_MAIN" ;;\n    *) printf 'unexpected git arguments: %s\\n' "$*" >&2; return 1 ;;\n  esac\n}\n`;
      const r = spawnSync("bash", ["-eu", "-c", git + block[1]], { cwd, encoding: "utf8", env: { ...process.env, FIXTURE_MAIN: main, FIXTURE_LINKED: linked } });
      assert.equal(r.status, 0, r.stderr); assert.equal(r.stderr, ""); assert.equal(r.stdout, expected);
    };
    writeFileSync(file(main, current), settings("sonnet")); run(settings("sonnet"));
    rmSync(file(main, current)); writeFileSync(file(main, legacy), settings("fable")); run(settings("fable"));
    writeFileSync(file(main, current), settings("sonnet")); run(settings("sonnet"));
    assert.deepEqual(readdirSync(join(linked, ".claude")), []);
    writeFileSync(file(linked, legacy), settings("haiku")); run(settings("haiku"));
    writeFileSync(file(linked, current), settings("opus")); run(settings("opus"));
    writeFileSync(file(linked, current), "pi-models: opus=local\n"); run("builder-model: opus\npi-models: opus=local\n");
    writeFileSync(file(linked, current), "builder-model: sonnet\npi-models: opus=local\n"); run("builder-model: sonnet\npi-models: opus=local\n");
    for (const root of [main, linked]) for (const name of [current, legacy]) rmSync(file(root, name));
    run("builder-model: opus\n");
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("agent-models: setup asks the other agents' models and writes one line each", () => {
  const s = skill("setup");
  for (const w of ["## 3a. Models for Codex, pi and omp", "`codex-models:`", "`pi-models:`", "`omp-models:`", "`<word>=<model>`", "provider/model"]) assert.ok(s.includes(w), w);
  assert.ok(!s.includes("other agent kinds launch bare"));
});

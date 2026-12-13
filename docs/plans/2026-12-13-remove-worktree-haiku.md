# Plan: the agent that removes a worktree runs on haiku

Goal: when "Remove worktree" in Home starts an agent, that agent starts on the model that `haiku` means for its kind.

**Design:** `docs/decisions/2026-12-13-remove-worktree-haiku.md`

Branch: `feat/remove-worktree-haiku`

Verify the whole feature: `node --test herdr/mods/forge/*.test.js home/*.test.js`

Followed: `docs/decisions/2026-12-02-agent-models.md` (what a model name means), `docs/decisions/2026-12-03-one-dev-loop-reader.md` (only `hooks/dev-loop.sh` reads the dev-loop file), `docs/decisions/2026-11-28-agent-picker.md`, and the `launchArgv` learning in `docs/learnings.md` (a program's `run` can be the person's own).

## Task 1

**The remove step names haiku, and openAgent turns the name into the agent's model**

**Exists because:** without it, two git commands run on the agent's default model, usually the most expensive one.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/load.js`, `herdr/mods/forge/main.js`, `home/server.js`, `herdr/mods/forge/AGENTS.md`; tests `herdr/mods/forge/model.test.js`, `herdr/mods/forge/load.test.js`, `herdr/mods/forge/row-action.test.js`, `home/start.test.js`.

**Interfaces:** `modelFor(key, name, text)` gives a model or null. `withModel(argv, model)` gives a new argv. `openAgent(path, task, { agent, on, track, model, script })` in `load.js`: `model` is a model name or null, `script` is the path of `hooks/dev-loop.sh`. A step of kind `remove` has `model: "haiku"`; no other step has `model`.

**Steps, test first.** Write the tests, see them fail, then write the code.

1. `model.test.js`, at the end (the file already imports `test` and `assert`):

```js
import { modelFor, withModel } from "./model.js";
test("modelFor: Claude takes the name, codex, pi and omp their line, anything else nothing", () => {
  const text = "mode: yolo\ncodex-models: haiku=gpt-6-luna opus=gpt-6.2-sol\nomp-models: sonnet=openai/x\npi-models: haiku=\n";
  assert.equal(modelFor("claude", "haiku", null), "haiku");
  assert.equal(modelFor("codex", "haiku", text), "gpt-6-luna");
  assert.equal(modelFor("omp", "haiku", text), null); // a line with no haiku
  assert.equal(modelFor("pi", "haiku", text), null); // an empty entry
  assert.equal(modelFor("pi", "haiku", "pi-models: haiku=a/b\npi-models: haiku=c/d"), "a/b"); // the first line decides
  assert.equal(modelFor("codex", "haiku", null), null);
  assert.equal(modelFor("claude-alt", "haiku", text), null);
});
test("withModel: one model in the command, and the run it was given is unchanged", () => {
  assert.deepEqual(withModel(["claude"], "haiku"), ["claude", "--model", "haiku"]);
  assert.deepEqual(withModel(["codex", "--no-daemon", "-m", "a"], "b"), ["codex", "--no-daemon", "--model", "b"]);
  assert.deepEqual(withModel(["codex", "--model=a", "--yolo"], "b"), ["codex", "--yolo", "--model", "b"]);
  assert.deepEqual(withModel(["codex", "-ma", "--yolo"], "b"), ["codex", "--yolo", "--model", "b"]);
  const run = ["pi", "--provider", "p", "--model", "a"];
  assert.deepEqual(withModel(run, "q/b"), ["pi", "--model", "q/b"]); assert.equal(run.length, 5);
  assert.equal(withModel(run, null), run);
});
```

   In the existing test "nextStep: pr, focus, remove, agent", add `assert.equal(s.model, "haiku");` after the line that checks `s.task` against `removeTask(m)`.

2. `load.test.js`, after the test "openAgent: Claude when no kinds, …":

```js
test("openAgent with a model name: the kind's model, and a failed read still opens", async () => {
  const codex = { key: "codex", run: ["codex", "--no-daemon"] }, plain = model.launchArgv(codex), o = { agent: codex, model: "haiku", script: "/s.sh", on: "mini" };
  const f = fake((cmd) => (cmd === "cat" ? ok("echo") : ok("codex-models: haiku=luna\n"))), L = createLoader(f.A);
  await L.openAgent("/r", "t", o);
  assert.deepEqual(f.opened[0].argv, [...plain, "--model", "luna"]);
  assert.equal(f.calls[1].opts.cwd, "/r"); assert.equal(f.calls[1].opts.on, "mini");
  await L.openAgent("/r", "t", { ...o, model: null }); assert.deepEqual(f.opened[1].argv, plain); assert.equal(f.calls.length, 2); // no model name: nothing is read
  await L.openAgent("/r", "t", { ...o, agent: load.CLAUDE }); assert.deepEqual(f.opened[2].argv, ["claude", "--model", "haiku"]); assert.equal(f.calls.length, 2); // Claude has no line to read
  for (const run of [boom, () => bad]) { const g = fake(run); await createLoader(g.A).openAgent("/r", "t", o); assert.deepEqual(g.opened[0].argv, plain); }
});
```

3. `home/start.test.js`, after the test "POST /next refuses when the row now shows another step". The track in `seed` gets a merged pull request. If the row does not become "Remove worktree" with this data, read `tracks()` in `model.js` and shape the pull request as it wants; do not change `tracks()`.

```js
test("Remove worktree starts its agent on haiku; another step names no model", async () => {
  const { f, app } = setup();
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.deepEqual(f.opened[0].argv, ["claude"]);
  const g = setup(), at = new Date().toISOString();
  g.f.core.repos[0].data.prs = [{ number: 5, title: "X", url: "https://github.com/o/forge/pull/5", state: "MERGED", isDraft: false, headRefName: "feat/x", mergedAt: at, updatedAt: at, body: "" }];
  await g.app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Remove worktree" }));
  assert.deepEqual(g.f.opened[0].argv, ["claude", "--model", "haiku"]); assert.equal(g.f.opened[0].folder, "/r/forge");
});
```

4. `row-action.test.js`, at the end (`home` from `fake-herdr.js` runs the real `main.js`):

```js
test("native Home: the agent that removes a worktree starts on haiku", async () => {
  const v = home({ runs: [], requests: [] }), c = CASES.find((x) => x.name === "a merged track"), opened = [];
  v.h.data = { worktrees: [] }; v.h.core.openAgent = async (...a) => { opened.push(a); };
  await v.h.stepAct(rowAction(c.lane, c.row, here).step, c.row.item, null).go();
  assert.equal(opened[0][0], "/r/forge"); assert.equal(opened[0][2].model, "haiku"); assert.match(opened[0][2].script, /hooks\/dev-loop\.sh$/);
});
```

5. `model.js`, after `launchArgv`:

```js
// The model that a model name (haiku, sonnet, opus, fable) means for an agent, by its program key: Claude takes the name itself; codex, pi and omp take what
// the dev-loop file's `<kind>-models:` line gives it (text: what hooks/dev-loop.sh printed). null: pass no model, and the agent starts with its own.
export const MAPPED = ["codex", "pi", "omp"];
export function modelFor(key, name, text) {
  if (key === "claude") return name;
  if (!MAPPED.includes(key)) return null;
  const line = new RegExp(`^${key}-models:(.*)$`, "m").exec(text ?? "")?.[1] ?? "";
  return line.trim().split(/\s+/).find((w) => w.startsWith(`${name}=`))?.slice(name.length + 1) || null;
}
// The command with this model in place of one it already names: Codex refuses --model given twice, and a pi run can name a provider and a model.
export function withModel(argv, model) {
  if (!model) return argv;
  const named = /^(-m|--(model|provider)(=|$))/, kept = argv.filter((a, i) => !named.test(a) && !/^(-m|--model|--provider)$/.test(argv[i - 1] ?? ""));
  return [...kept, "--model", model];
}
```

   In `nextStep`: `if (t.merged) return { kind: "remove", label: "Remove worktree", task: removeTask(t), model: "haiku" }; // two git commands: the cheapest model does them`

6. `load.js`: add `modelFor, withModel, MAPPED` to the import from `./model.js`. Split the read out of `devLoop`, and use it in `openAgent`. Keep the comment that is above `devLoop` above `devLoopText`; keep the comment above `openAgent` and add the line shown.

```js
    async devLoopText(root, on, scriptPath) {
      const script = await A.exec("cat", [scriptPath]).catch(() => null);
      const r = script?.code === 0 ? await A.exec("bash", ["-c", script.stdout], { cwd: root, on, timeout: 20000 }).catch(() => null) : null;
      return r?.code === 0 ? r.stdout : null;
    },
    async devLoop(root, on, scriptPath) {
      const text = await this.devLoopText(root, on, scriptPath);
      return text === null ? null : { buildWith: buildWith(text), fileMode: modeOf(text) };
    },
    // model: a model name (haiku), or null for the agent's own model. script: the path of hooks/dev-loop.sh, read only for a kind whose models the dev-loop file names.
    async openAgent(path, task, { agent = null, on = null, track = null, model = null, script = null } = {}) {
      agent ??= pickAgent(this.agentList(on) ?? await A.agentKinds(on).catch(() => null), track?.agents) ?? CLAUDE;
      const text = typeof task === "string" ? task : taskFor(agent.key, task.skill, task.args);
      const lines = model && script && MAPPED.includes(agent.key) ? await this.devLoopText(path, on, script) : null;
      return A.openAgent({ folder: path, on, argv: withModel(launchArgv(agent), model && modelFor(agent.key, model, lines)), task: text });
    },
```

7. `main.js`: move the script path of `loadBuildWith` into a method and use it in both places:

```js
  devLoopScript() { return `${appHome()}/mods/forge/../../../hooks/dev-loop.sh`; } // mods/forge is a link into the forge checkout
  openAgent(path, task, { agent = null, on = this.on, track = null, model = null } = {}) { return this.core.openAgent(path, task, { agent, on, track, model, script: this.devLoopScript() }); }
```

   In `next()`, the remove branch's call becomes `this.openAgent(ctx.root, s.task, { on: ctx.on, track: t, model: s.model })`. Herdr's own dialog stays as it is.

8. `home/server.js`, `POST /next`: `core.openAgent(folder, s.task, { on: null, model: s.model, script, ...(s.kind === "design" ? {} : { track: it }) })`.

9. `herdr/mods/forge/AGENTS.md`, after the sentence that ends "and in that walk.": `A step can name a model (\`model: "haiku"\` on the remove step): \`openAgent\` in \`load.js\` turns the name into the agent's own model with \`modelFor\`, and starts the agent with no model when the dev-loop file gives none.`

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/row-action.test.js home/start.test.js`

## Not in this plan

A model for any other start, a setting for this model, and a removal with no agent.

# Plan: agent picker and per-agent skill commands in the Herdr mod

- **Goal:** every agent the forge Herdr mod launches gets forge's skill call in its own syntax, and every launch button has a ▾ to pick the agent (default: the agent already on the track, else Herdr's most-picked installed one).
- **Design:** `docs/decisions/2026-11-28-agent-picker.md`
- **Branch:** `feat/agent-picker`
- **Verify (whole feature):** `node --test herdr/mods/forge/model.test.js && herdr-app check "$PWD/herdr/mods/forge"`, then Task 3's live checks.

Facts this plan rests on (cite them; don't re-derive):
- `knownAgents({ on })` returns `(Program & { run: string[]; installed: boolean })[]`, most picked first (`herdr/mods/forge/gpui-kit.d.ts:22399`). `Program.key` is the programs.json table key (`"claude"`, `"codex"`, `"pi"`, `"omp"`, …). `AgentInfo.program: Program` (`gpui-kit.d.ts:22538-22560`) uses the same keys.
- Skill syntax per harness (harnessnotes.com/skills/invocation, checked 2026-11-22): Claude Code `/plugin:skill args`; Codex `$plugin:skill args`; pi `/skill:name args` (unknown names reach the model unchanged). For omp, its binary contains `/skill:` commands and it lists forge's skills by bare name (`start`, `plan`, …). Task 3 (c) checks it live. If that check fails, move `"omp"` out of `taskFor`'s pi branch, so omp gets the plain-words fallback, and change the omp assertion in Task 1's test to `"Use the forge plan skill: docs/decisions/x.md"`.
- The per-machine `shared()` cache of `knownAgents` follows `~/.config/herdr-app/mods/new-menu/main.js:29-40`, which does `this.agents = await knownAgents({ on: machine }); setShared(KNOWN, { ...shared(KNOWN), [where]: this.agents });` with `where = machine ?? ""`. Write it only when the list changed, as `saveHome` does (main.js:282-285, `JSON.stringify` compare). `knownAgents` caches its own install check for a minute (`~/.config/herdr-app/AGENTS.md`, programs.json section), so one call per refresh is cheap.
- Remote exec rule: one exec at a time per remote machine (`docs/learnings.md:33`; `main.js:201`, `:227-229`, `:269`). knownAgents runs a check in that machine's shell, so it is loaded inside the existing sequential per-machine steps, and never for a machine Home already knows is unreachable (`unreachable`, main.js:240-243). `knownAgents` documents no timeout, so asking a down machine could hold Home's refresh.
- `Popover` comes from `"gpui-base"`: the module starts at `gpui-kit.d.ts:20681`, and the export, with its doc, is at `:21146-21160`. Construct it with `Popover.new(id)` (components are `new(id)`, `:20716-20719`). Slots `.content(el)` (`:639-662`) and `.trigger(el)` (`:679-687`). Control it with `.open(bool)` and `.on_open_change((open, cx) => …)` (`:941-951`, `:1198-1212`). It owns outside-press and Escape dismissal, and defaults to the `top_left` anchor (`:1222-1232`). No mod uses it yet; the nearest working anchored surface is the `Popup` in `~/.config/herdr-app/frame/settings/main.js:415-434`. If Popover fails the live check in Task 3, switch to that pattern: `Popup.new(id, trigger).when(open, el => el.content(menu))`, with the trigger's `on_click` toggling `this.menu`.
- Every button calls `/forge:start` and only labels vary (`docs/learnings.md:18`). This plan keeps that and changes only the syntax.
- `herdr-app check` passes a mod whose render throws a ReferenceError (`docs/learnings.md:39`): grep every new symbol against the import lines, and prove the change with a live render.

## Task 1
**`taskFor` and `pickAgent` in model.js**

- **Exists because:** the skill syntax and the default-agent rule must be pure and unit-tested. main.js can't run under `node --test` (it imports `herdr`).
- **Model:** haiku. The code is complete below.
- **Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`.
- **Produces:** `taskFor(key, skill, args = "") → string` and `pickAgent(list, agents = []) → entry | null`. Task 2 consumes both.

Steps:
1. Add `taskFor, pickAgent` to the second `import { … } from "./model.js"` line of `model.test.js`, then append these tests:
   ```js
   test("taskFor: each harness's skill syntax; any other agent gets plain words", () => {
     assert.equal(taskFor("claude", "start", "#42"), "/forge:start #42");
     assert.equal(taskFor("codex", "start", "#42"), "$forge:start #42");
     assert.equal(taskFor("pi", "shelve"), "/skill:shelve");
     assert.equal(taskFor("omp", "plan", "docs/decisions/x.md"), "/skill:plan docs/decisions/x.md");
     assert.equal(taskFor("cursor", "start", "#42"), "Use the forge start skill: #42");
     assert.equal(taskFor("cursor", "shelve"), "Use the forge shelve skill.");
     assert.equal(taskFor("claude", "start", "Fix login\n\nthe brief"), "/forge:start Fix login\n\nthe brief");
   });

   test("pickAgent: the track's agent when installed, else the most-picked installed, else null", () => {
     const list = [{ key: "codex", installed: false, run: ["codex", "--no-daemon"] }, { key: "claude", installed: true, run: ["claude"] }, { key: "pi", installed: true, run: ["pi"] }];
     assert.equal(pickAgent(list, [{ key: "pi", status: "idle" }]).key, "pi");
     assert.equal(pickAgent(list, [{ key: "claude", status: "idle" }, { key: "pi", status: "blocked" }]).key, "pi"); // the lead agent (blocked first) decides
     assert.equal(pickAgent(list, [{ key: "codex", status: "idle" }]).key, "claude"); // the track's agent is not installed here
     assert.equal(pickAgent(list, [{ key: null, status: "idle" }]).key, "claude");
     assert.equal(pickAgent(list).key, "claude");
     assert.equal(pickAgent(null), null);
     assert.equal(pickAgent([{ key: "pi", installed: false, run: ["pi"] }]), null);
   });
   ```
   Run `node --test herdr/mods/forge/model.test.js`. It must fail: `taskFor` and `pickAgent` don't exist yet.
2. In `model.js`, directly after `export function chip(t) { … }` (model.js:76), add:
   ```js
   // The first message that runs forge skill `skill` in an agent, by its Herdr program key (knownAgents / AgentInfo.program):
   // Claude Code runs plugin skills as /plugin:skill, Codex as $plugin:skill, pi and omp as /skill:name. Any other agent, custom programs.json
   // keys such as claude-alt included, gets plain words, which it matches to the skill's description.
   export function taskFor(key, skill, args = "") {
     const tail = args ? ` ${args}` : "";
     if (key === "claude") return `/forge:${skill}${tail}`;
     if (key === "codex") return `$forge:${skill}${tail}`;
     if (key === "pi" || key === "omp") return `/skill:${skill}${tail}`;
     return `Use the forge ${skill} skill${args ? `: ${args}` : "."}`;
   }
   // The agent a launch defaults to: the one on the track (its lead first, as the row's chip picks it), when this machine has it installed;
   // else Herdr's most-picked installed one (knownAgents is ordered that way); null when nothing is installed or the list is unknown.
   export function pickAgent(list, agents = []) {
     const ok = (list ?? []).filter((a) => a.installed);
     for (const a of [lead({ agents }), ...agents]) { const m = a && ok.find((x) => x.key === a.key); if (m) return m; }
     return ok[0] ?? null;
   }
   ```
   `lead` is defined at model.js:64 and takes `{ agents }`.
3. Rerun the tests.

- **Verify:** `node --test herdr/mods/forge/model.test.js` (all pass).

## Task 2
**main.js: per-agent tasks and a default agent for every launch**

- **Exists because:** today `openAgent` sends a Claude Code slash command to whatever agent it starts, and ignores which agent is already on the track.
- **Model:** sonnet.
- **Files:** `herdr/mods/forge/main.js`.
- **Consumes:** Task 1's `taskFor` and `pickAgent`.
- **Produces, for Task 3:**
  - `this.agentList(on)`.
  - `openAgent(path, task, { agent, on, track })`.
  - A `pick: { on, track }` field on the `next()` default result (the `/forge:start` launch) and on every `draftStart()` result. Remove worktree gets none (step 8).
  - `go(cx, agent)` for those results.
  - `shelve(t, agent)` and `start(cx, picked)`.

Line numbers are from `main.js` at the plan's base. Match on the quoted text, not the numbers. Where a step says "replace X with Y", replace only the quoted substring X: most of these lines carry closing parens for the enclosing element after it, and those stay.

Steps:
1. **Imports.** Add `pickAgent, taskFor` to the `./model.js` import (main.js:8).
2. **Module constants.** After `const ISSUE_ARGS = …` (main.js:41), add:
   ```js
   const AGENTS = "forge.agents"; // shared.json: each machine's knownAgents() list, keyed by machine ("" = this computer)
   const CLAUDE = { key: "claude", name: "Claude Code", run: ["claude"], installed: true }; // the last resort when no list names an installed agent (the mod's launch before the picker)
   // One machine's agents as the track model joins them (by cwd); key: the Herdr program each runs, for model.js pickAgent.
   const agentRows = (on) => { const ps = panes(); return agentsOn(agents(), spaces(), on).map((a) => ({ address: a.address, status: a.status, key: a.program?.key ?? null, cwd: ps.find((p) => p.pane === a.pane)?.cwd ?? null })); };
   ```
3. **Use `agentRows` in both places.**
   - In `homeModel()` (main.js:307-314), delete `const ps = panes();` and replace the `const ag = agentsOn(…).map(…)` line with `const ag = agentRows(on);`.
   - Replace `live()`'s body (main.js:325-329) with `return tracks({ ...this.data, agents: agentRows(this.on) });`, and keep its comment.
4. **Menu state.** In `init`, append `this.menu = null;` to the line `this.filter = "all"; this.shown = 50; this.error = null;` (main.js:48), with comment `// the launch menu open in this copy (an agentMenu id), one at a time`.
5. **Load the agent list in `refresh(cx)`.** Directly after the `const me = (await this.cachedGh(\`me:…` line (main.js:166) and before `if (seq !== this.seq) return;`, add:
   ```js
   await this.loadAgents(on); // after gh, never beside it: one exec at a time on a remote
   ```
6. **Load the agent list in `refreshHome`, after Home's data is drawn.** Directly after the `this.homeIssues(cx); // a repo the snapshot did not know yet` and `cx.notify();` lines (main.js:272-273), and before `this.warmIssues(…)`, add:
   ```js
   const asked = new Set(); // each machine's agent list, one machine at a time and after Home's data is drawn; a machine that did not answer is not asked (knownAgents has no timeout)
   for (const r of out) { const m = r.on ?? null; if (asked.has(m) || (m && unreachable.has(m)) || r.error?.startsWith("can't reach")) continue; asked.add(m); await this.loadAgents(m); }
   cx.notify();
   ```
   It goes before `warmIssues` because that call is not awaited, and its gh calls must not overlap a remote `knownAgents` check.
7. **Rewrite the launch functions.** Replace the comment line `// Harness-agnostic: the agent is Herdr's most-picked …` and `openAgent` (main.js:361-366) with:
   ```js
   // Each machine's knownAgents() list (most picked first) in shared(), so every view and copy draws its launch menus at once. Written only on a change; a failed check keeps the last list.
   async loadAgents(on) {
     try { const v = await knownAgents({ on }), all = shared(AGENTS) ?? {}; if (JSON.stringify(all[on ?? ""]) !== JSON.stringify(v)) setShared(AGENTS, { ...all, [on ?? ""]: v }); } catch {}
   }
   agentList(on) { return shared(AGENTS)?.[on ?? ""] ?? null; }
   // An agent tab at path. task: prose, sent as is, or { skill, args }, written in the agent's own skill syntax (model.js taskFor).
   // agent: the knownAgents entry the person picked; else the one on track, else Herdr's most-picked installed one (model.js pickAgent), else claude (also when the check fails).
   async openAgent(path, task, { agent = null, on = this.on, track = null } = {}) {
     agent ??= pickAgent(this.agentList(on) ?? await knownAgents({ on }).catch(() => null), track?.agents) ?? CLAUDE;
     const text = typeof task === "string" ? task : taskFor(agent.key, task.skill, task.args);
     const space = this.spaceAt(path, on);
     if (space) run("tab.new", { space: space.id, argv: agent.run, task: text }); else run("space.new", { folder: path, machine: on ?? "", argv: agent.run, task: text });
   }
   ```
8. **`next()`** (main.js:376-389):
   - The `Remove worktree` return: leave it without `pick`. Its `go` usually opens Herdr's own Remove worktree dialog (which can `--force`), so a ▾ there would ignore the pick. Change only its `this.openAgent(ctx.root, \`This branch is merged. …\`, undefined, ctx.on)` to `this.openAgent(ctx.root, \`This branch is merged. …\`, { on: ctx.on, track: t })`. Keep the prose unchanged.
   - Replace the last return with:
     ```js
     return { label: nextLabel(t), pick: { on: ctx.on, track: t }, go: (_cx, agent) => this.openAgent(t.path, { skill: "start" }, { agent, on: ctx.on, track: t }) };
     ```
9. **`draftStart` and `shelve`** (main.js:390-394): keep `draftStart`'s comment, and replace the bodies with:
   ```js
   draftStart(d, root, on) { // /forge:plan moves the uncommitted draft into a fresh worktree; /forge:start would not see it there
     const args = d.plan ? `${d.design ?? d.plan} — the plan ${d.plan} is already written: skip authoring and go straight to the hand-off` : d.design;
     return { label: d.plan ? "Dispatch" : "Plan", pick: { on, track: null }, go: (_cx, agent) => this.openAgent(root, { skill: "plan", args }, { agent, on }) };
   }
   shelve(t, agent = null) { this.openAgent(t.path, { skill: "shelve" }, { agent, track: t }); }
   ```
10. **`save()`'s conflict branch** (main.js:629): change `this.openAgent(tr.path, \`Resolve the conflict markers …\`)` to `this.openAgent(tr.path, \`Resolve the conflict markers …\`, { track: tr })`, with the prose unchanged.
11. **Track pane Brainstorm/Plan button** (main.js:665): change `() => this.openAgent(tr.path, "/forge:start")` to `() => this.openAgent(tr.path, { skill: "start" }, { track: tr })`. Task 3 adds its menu.
12. **`start(cx)`** (main.js:744-783):
    - The signature becomes `async start(cx, picked = null) {`.
    - Replace the `const argv = (await knownAgents({ on: this.on }))…` line with:
      ```js
      const list = await knownAgents({ on: this.on }); // before worktree add: an unreachable machine fails here, not after the worktree exists. Runs even when an agent was picked: it is the reachability check
      const agent = picked ?? pickAgent(list) ?? CLAUDE; // picked: the agent chosen from the Start button's menu
      ```
    - Replace the `const task = issue ? …` line with:
      ```js
      const task = { skill: "start", args: issue ? `#${issue.number}` : `${title}${extra ? `\n\n${extra}` : ""}${this.alsoIssue ? "\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls." : ""}` };
      ```
    - Replace `await this.openAgent(path, task, argv);` with `await this.openAgent(path, task, { agent });`.
13. **Grep checks:**
    - `grep -nE '"/forge:|\`/forge:' herdr/mods/forge/main.js` must print nothing. Every task is now `{ skill, args }` or prose. The remaining `/forge:` mentions are in `//` comments (main.js:387, :390, :743), which this pattern does not match.
    - `grep -n 'openAgent(' herdr/mods/forge/main.js`: every call passes at most three arguments, the third an object.
    - `grep -nE 'pickAgent|taskFor|agentRows' herdr/mods/forge/main.js`: both model functions appear in the import line.

- **Verify:** `node --test herdr/mods/forge/model.test.js && herdr-app check "$PWD/herdr/mods/forge"`, plus the three greps in step 13.

## Task 3
**The ▾ agent menu on every launch button, and the README**

- **Exists because:** the owner asked for a way to change the agent on every button that starts one. Task 2 alone only changes the default.
- **Model:** sonnet.
- **Files:** `herdr/mods/forge/main.js`, `README.md`.
- **Consumes:** Task 2's `agentList`, `pick`, `go(cx, agent)`, `shelve(t, agent)`, `start(cx, picked)`, `this.menu`, and Task 1's `pickAgent`.

Steps:
1. **Import.** Add `Popover` to the `"gpui-base"` import (main.js:5).
2. **The menu helper.** After `button(…)` (main.js:397-402), add:
   ```js
   // The ▾ beside a launch button: names the agent the launch defaults to (the track's, else the most-picked installed); its menu lists that
   // machine's installed agents, and picking one launches with it: go(cx, agent). [] for a button that launches nothing (no pick) or while the
   // machine's list is still loading: the button alone then launches as before (openAgent picks the default itself).
   agentMenu(id, pick, go) {
     const list = pick ? (this.agentList(pick.on) ?? []).filter((a) => a.installed) : [], def = pickAgent(list, pick?.track?.agents);
     if (!def) return [];
     const k = tokens();
     const item = (a) => h_flex().id(`${id}-i-${a.key}`).px(8).py(5).gap(8).items_center().rounded(RADIUS.sm).cursor_pointer().hover((s) => s.bg(k.accent))
       .child(div().w(12).text_color(k.mutedFg).child(a.key === def.key ? "✓" : ""))
       .child(div().whitespace_nowrap().child(a.name))
       .on_click((_e, cx) => { cx.stop_propagation(); this.menu = null; cx.notify(); go(cx, a); });
     const menu = v_flex().p(4).min_w(160).rounded(RADIUS.md).border_1().border_color(k.border).bg(k.popover).text_size(TEXT.sm).text_color(k.foreground).children(list.map(item));
     return [div().id(`${id}-w`).flex_none()
       .on_mouse_down("left", (_e, cx) => cx.stop_propagation()).on_click((_e, cx) => cx.stop_propagation()) // a press here is not a press on the row behind it (a Home row jumps to its space)
       .child(Popover.new(id).open(this.menu === id).on_open_change((open, cx) => { this.menu = open ? id : null; cx.notify(); })
         .trigger(Button(`${id}-t`, { label: def.key, iconRight: "chevron-down", size: "sm", variant: "ghost", tooltip: "Run with another agent" }))
         .content(menu))];
   }
   ```
   `tokens`, `RADIUS`, `TEXT` and `Button` are already imported from `./ui.js` (main.js:9), and `chevron-down` exists in `herdr/mods/forge/icons/`. Some facts the code relies on:
   - **The label** is the agent's key (`claude`), which is short enough for a row. The menu shows full names.
   - **No ▾** appears when the list is loaded but nothing is installed: `openAgent` then falls back to `CLAUDE`, as the mod did before.
   - **The Start overlay's list** loads through its own `refresh(cx)`: `init` runs `refresh` for the `start` route (main.js:69-72), and Task 2 step 5 loads the list there.
   - **The wrapper's press guard** matters on Home, where the ▾ sits inside the row (`x-${r.key}` actions, main.js:477), and a press that reaches the row jumps to its space.
3. **Wire it beside each launch button.** Each change below adds `.children(this.agentMenu(…))` right after the existing button, in the same flex row.
   - **Home row actions** (main.js:477-479): after the `.when(r.act, (e) => e.child(Button(\`a-${r.key}\`, …)))` call, add `.children(this.agentMenu(\`m-${r.key}\`, r.act?.pick, r.act?.go))`. It goes inside the `actions` row, the same row that already guards the press for the row's own button.
   - **Track rail NEXT** (main.js:698): replace `.child(this.button(t, "rnx", nx.label, nx.go, true))` inside the NEXT `v_flex` with `.child(h_flex().gap(4).items_center().child(this.button(t, "rnx", nx.label, nx.go, true)).children(this.agentMenu("m-rnx", nx.pick, nx.go)))`.
   - **Track slim header** (main.js:717): replace `.child(h_flex().flex_none().child(this.button(t, "rnx", nx.label, nx.go, true)))` with `.child(h_flex().flex_none().gap(4).items_center().child(this.button(t, "rnx", nx.label, nx.go, true)).children(this.agentMenu("m-rnx", nx.pick, nx.go)))`.
   - **Track Brainstorm/Plan** (main.js:665): put `const begin = (_cx, agent) => this.openAgent(tr.path, { skill: "start" }, { agent, track: tr });` at the top of `doc`. Then replace `.child(this.button(t, \`mk-${key}\`, key === "design" ? "Brainstorm" : "Plan", () => this.openAgent(tr.path, { skill: "start" }, { track: tr }), true))` with `.child(h_flex().gap(4).items_center().child(this.button(t, \`mk-${key}\`, key === "design" ? "Brainstorm" : "Plan", begin, true)).children(this.agentMenu(\`m-mk-${key}\`, { on: this.on, track: tr }, begin)))`.
   - **Track Shelve** (main.js:713): replace `.when(!tr.merged, (e) => e.child(this.button(t, "shelve", "Shelve → issue", () => this.shelve(tr))))` with `.when(!tr.merged, (e) => e.child(this.button(t, "shelve", "Shelve → issue", () => this.shelve(tr))).children(this.agentMenu("m-shelve", { on: this.on, track: tr }, (_cx, a) => this.shelve(tr, a))))`.
   - **Draft rows in the no-track pane** (main.js:648): after `.child(this.button(t, \`ds-${d.slug}\`, ds.label, ds.go, true))`, add `.children(this.agentMenu(\`m-ds-${d.slug}\`, ds.pick, ds.go))`.
   - **Start dialog footer** (main.js:840): replace the whole line `        .when(!picking, (e) => e.child(this.button(t, "go", this.mode === "issue" ? (sel ? \`Start from #${sel.number}\` : "Start") : "Start", (cx) => { if (!this.busy?.endsWith("…")) cx.spawn((cx) => this.start(cx)); }, true))));` with:
     ```js
             .when(!picking, (e) => e.child(this.button(t, "go", this.mode === "issue" ? (sel ? `Start from #${sel.number}` : "Start") : "Start", (cx) => { if (!this.busy?.endsWith("…")) cx.spawn((cx) => this.start(cx)); }, true))
               .children(this.agentMenu("m-go", { on: this.on, track: null }, (cx, a) => { if (!this.busy?.endsWith("…")) cx.spawn((cx) => this.start(cx, a)); }))));
     ```
     The last four `)` close, in order, `agentMenu`, `.children`, `.when`, and the footer's outer `.child(h_flex()…` from main.js:837.
4. **README.md:45.** Replace the sentence `Start work and Shelve run \`/forge:start\` and \`/forge:shelve\` in an agent tab.` with:
   `Start work and Shelve run forge's start and shelve skills in an agent tab, in that agent's own syntax (\`/forge:start\` in Claude Code, \`$forge:start\` in Codex, \`/skill:start\` in pi and omp). The ▾ beside every button that starts an agent picks which one; it defaults to the agent already on that track, else Herdr's most-picked installed agent.`
5. **Static checks:**
   - `grep -n 'Popover' herdr/mods/forge/main.js` shows the import line.
   - `grep -c 'agentMenu(' herdr/mods/forge/main.js` prints 8: one definition and seven call sites (Home row, rail NEXT, slim NEXT, Brainstorm/Plan, Shelve, draft rows, Start). `-c` counts lines, so keep each call on its own line and no `agentMenu(` in comments.
6. **Live render.** Plan for the person to drive the clicks (`docs/learnings.md:41`):
   - Set `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")` and `WT=$PWD`. Point the installed mod at this worktree with `ln -sfn "$WT/herdr/mods/forge" "$HOME/.config/herdr-app/mods/forge"`. **On every exit path of this task**, restore it with `ln -sfn "$ROOT/herdr/mods/forge" "$HOME/.config/herdr-app/mods/forge"`.
   - Close any open Forge Home tab; a mounted copy keeps old code (`docs/learnings.md:40`). Then:
     - `herdr-app do tab.new '{"name":"Forge","mod":"forge","props":{"view":"home"}}'`
     - `herdr-app shot "$TMPDIR/forge-home.png"`, and view it: each track/draft row with a launch action shows `<agent key> ▾`.
     - Close the Start dialog if it is open (`mod.open` toggles it), then `herdr-app do mod.open '{"name":"forge"}'` (the Start dialog).
     - `herdr-app shot "$TMPDIR/forge-start.png"`: the footer shows `<agent key> ▾` beside Start.
     - `herdr-app status` reports no errors.
   - Ask the person to:
     - (a) click the ▾ on a Home row, on a track pane's NEXT button and in the Start dialog. Each opens a menu of installed agents with a ✓ on the default, and the menu does not cover its own ▾. If it does, try `.anchor("bottom_left")` on the Popover and reshoot. A press on the Home row's ▾ must not jump to the row's space.
     - (b) pick Codex (if installed). The new tab runs `codex --no-daemon` with first message `$forge:start`.
     - (c) pick omp (if installed). The first message is `/skill:start` and the start skill runs. This closes the design's open question; if it fails, apply the omp fallback in the facts at the top, rerun the model tests, and say so in the PR.
     - (d) press Escape and click outside an open menu. Both close it.
   - If Popover throws or never opens, switch to the `Popup` pattern in the facts at the top, and redo this step.

- **Verify:** `node --test herdr/mods/forge/model.test.js && herdr-app check "$PWD/herdr/mods/forge"`, the step 5 greps, the two shots, and the person's answers to (a)–(d).

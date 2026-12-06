# Worktree from the start

**Goal:** /forge:brainstorm and /forge:plan, started in the main checkout, make the track's worktree first and move the session into it, in the same conversation. In the Herdr desktop app the session then puts the label `forge.track=<worktree path>` on its terminal, and both Homes (the Herdr mod and web Home) show the session on that track.

**Design:** `docs/decisions/2026-12-06-worktree-from-the-start.md`

**Branch:** `feat/worktree-from-the-start`

**Verify the whole feature:** `bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js home/*.test.js`

No file under `engine/` changes, so the engine suite is not part of this plan.

**Followed:** `docs/decisions/2026-12-02-multiplexer-adapters.md` (one file per multiplexer; an optional heading like `## Reviewers`), `docs/decisions/2026-12-06-web-home.md` (adapters give rows, `model.js` holds the logic), `skills/start/SKILL.md` "Where you are" (the `ROOT`/`HERE` test), `docs/learnings.md` show-pane-remote (`hc ls --json` terminals carry little; `hc get` each address) and its line "one exec at a time on a remote".

**Facts checked on 2026-12-06, on this machine (Herdr desktop app, Claude Code):**

- After `EnterWorktree`, `hc get <terminal> --json` still gives `cwd` as the main checkout. Herdr does not see the move.
- `hc label <terminal> forge.track=/some/path` sets a label; `hc get <terminal> --json` returns it as `.labels["forge.track"]`; `hc label <terminal> forge.track=` removes it. `hc ls --json` prints no labels.
- `git worktree add --no-track -b chore/x .claude/worktrees/x origin/main` and then `EnterWorktree` with `path` set to that folder moves the session there, and the branch is exactly `chore/x`. `EnterWorktree` with `name` makes its own branch name (`worktree-<name>`), so this plan never uses `name`.
- An untracked design or plan file inside a linked worktree already shows on that worktree's track (`REPO_SCRIPT` in `herdr/mods/forge/model.js` lists `git ls-files --others` for each linked worktree). So no loader change is needed for the files.

**Two places where this plan differs from the design, and why:**

- The design says `model.js` does not change. It changes by one small function and one line in `tracks()`: that is the one place both Homes share, and the only place that knows the worktrees, which the label must be checked against.
- The design file was corrected on 2026-12-06 to say both of these, so the record matches.
- The design's open question (issue #354, a Sandboxed run reads drafts from the main checkout) is answered in Tasks 5 and 6: a session that knows at the start that the work is Sandboxed makes no worktree; a session that learns it later moves the drafts back to the main checkout before the launch.

**Words:** use `GLOSSARY.md`. `bash hooks/glossary.test.sh` fails on retired words. In skill text never write `Full access` in lower case, and never the words `level`, `host`, `tier`, `hand off`, `together`, `builder`, `controller`, `walled`, `supervised`.

## Task 1
**tracks() uses a terminal's track label as the agent's folder**

**Exists because:** Herdr reports the main checkout as the folder of a session that moved into a worktree, so `tracks()` puts that agent on no track. Both Homes call `tracks()`, so this is the one shared fix.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`.

**Interfaces:** an agent row is `{ address, status, key, cwd }` today. It may now also carry `track`: a string (the value of the terminal's `forge.track` label) or null/absent. Tasks 2 and 3 fill it. This task gives a new export `labelTrack(worktrees, track)` that Task 3 imports. A worktree object is `{ path, branch, main }` (`main` true for the main checkout).

**Steps, test first:**

1. In `herdr/mods/forge/model.test.js`, add `labelTrack` to the import line from `./model.js` that already lists `tracks, agentsOn, takenIssues`, and add this test after the test named `"tracks tolerates missing prs and agents"`:

```js
test("tracks: a terminal's forge.track label wins over its folder, when it names a linked worktree", () => {
  const worktrees = [{ path: "/r", branch: "main", main: true }, { path: "/r/.claude/worktrees/a", branch: "feat/a", main: false }];
  const moved = { address: "t1", status: "working", key: "claude", cwd: "/r", track: "/r/.claude/worktrees/a" };
  const stale = { address: "t2", status: "idle", key: "claude", cwd: "/r", track: "/r/.claude/worktrees/gone" };
  const mainLabel = { address: "t3", status: "idle", key: "claude", cwd: "/r/.claude/worktrees/a", track: "/r" };
  const plain = { address: "t4", status: "idle", key: "claude", cwd: "/r/.claude/worktrees/a/src" };
  const [t] = tracks({ worktrees, agents: [moved, stale, mainLabel, plain] });
  assert.deepEqual(t.agents.map((a) => a.address), ["t1", "t3", "t4"]); // t2: its label names no worktree, so its folder (the main checkout) decides
  assert.equal(labelTrack(worktrees, "/r/.claude/worktrees/a"), "/r/.claude/worktrees/a");
  assert.equal(labelTrack(worktrees, "/r"), null); // the main checkout is not a track
  assert.equal(labelTrack(worktrees, "/r/.claude/worktrees/gone"), null);
  assert.equal(labelTrack(worktrees, null), null);
  assert.equal(labelTrack(undefined, "/x"), null);
});
```

2. Run `node --test herdr/mods/forge/model.test.js`: it fails (no export `labelTrack`).
3. In `herdr/mods/forge/model.js`, directly above `export function tracks(input) {`, add:

```js
// A terminal's forge.track label (docs/decisions/2026-12-06-worktree-from-the-start.md): the worktree a session moved into while Herdr still
// reports its first folder. It counts only when it names a linked worktree of this repository; a label left on a removed worktree counts for nothing.
export const labelTrack = (worktrees, track) => (track && (worktrees ?? []).some((w) => !w.main && w.path === track) ? track : null);
```

4. In `tracks()`, replace the line

```js
      agents: (input.agents ?? []).filter((a) => a.cwd && under(a.cwd, w.path)),
```

with

```js
      agents: (input.agents ?? []).filter((a) => { const f = labelTrack(input.worktrees, a.track) ?? a.cwd; return f && under(f, w.path); }),
```

5. Run the test again: it passes, and every other test in the file still passes.

**Verify:** `node --test herdr/mods/forge/model.test.js`

## Task 2
**Web Home reads the forge.track label of each agent terminal**

**Exists because:** web Home builds its agent rows from `hc ls --json`, which prints no labels, so a session that moved into a worktree shows under the main checkout.

**Model:** sonnet

**Files:** `home/herdr-app.js`, `home/herdr-app.test.js`, `home/AGENTS.md`. Read `home/AGENTS.md` first.

**Interfaces:** `look()` returns `{ up, agents, folders, spaces }`. Each agent row gains `track` only when the terminal has a non-empty `forge.track` label (the key is absent otherwise, so the existing `deepEqual` tests hold). Task 1's `tracks()` reads `track`. The command line is `hc get <address> --json`; its output is one JSON object with a `labels` object. `home/AGENTS.md` says to check a command line against `hc --help` before you add it: run `hc get --help` and confirm `--json` is listed; if `hc` is not installed where you work, say so in your report and go on (it was checked on 2026-12-06).

**Steps, test first:**

1. In `home/herdr-app.test.js`, add after the test `"look reads agents, folders, spaces"`:

```js
test("look gives an agent its terminal's forge.track label", async () => {
  const f = fx(base({ "hc get t2f --json": { stdout: '{"address":"t2f","cwd":"/path","labels":{"forge.track":"/path/.claude/worktrees/a","where":"a / b"}}' } }));
  const r = await herdrApp(f.exec).look();
  assert.deepEqual(r.agents, [{ address: "t2f", status: "working", key: "claude", cwd: "/path", track: "/path/.claude/worktrees/a" }]);
  assert.deepEqual(f.calls.filter((c) => c[0] === "hc" && c[1] === "get"), [["hc", "get", "t2f", "--json"]]); // only live local agent terminals are asked: not the shell, the remote one or the finished one
});

test("look: no label, an empty label or a failed hc get leaves the row as it was", async () => {
  for (const v of [{ stdout: '{"labels":{}}' }, { stdout: '{"labels":{"forge.track":""}}' }, { code: 3 }, new Error("no hc"), { stdout: "not json" }]) {
    const r = await herdrApp(fx(base({ "hc get": v })).exec).look();
    assert.deepEqual(r.agents, [{ address: "t2f", status: "working", key: "claude", cwd: "/path" }]);
  }
});
```

2. Run `node --test home/herdr-app.test.js`: the first new test fails.
3. In `home/herdr-app.js`, inside `look()`, after the line that sets `const spaces = ...` and before `return {`, add:

```js
      const agents = [];
      for (const t of here.filter((t) => KEYS[t.agent])) { // ponytail: one hc get per agent terminal, in turn: hc ls --json prints no labels. If that gets slow, ask hc for a listing with labels.
        const track = (await json(exec("hc", ["get", t.address, "--json"])))?.labels?.["forge.track"]; // the worktree a session moved into (multiplexers/herdr-app.md, Track)
        agents.push({ address: t.address, status: t.status ?? "idle", key: KEYS[t.agent], cwd: t.cwd, ...(typeof track === "string" && track ? { track } : {}) });
      }
```

   and in the returned object replace the whole `agents: here.filter(...).map(...)` entry with `agents,`. The existing `json` helper at the top of the file already turns a thrown error, a non-zero code or bad JSON into null.
4. In `home/AGENTS.md`, at the end of the first paragraph (the one that starts `\`home/\` is web Home`), add this sentence: `\`look\` asks \`hc get <address> --json\` for each agent terminal and puts its \`forge.track\` label on the row as \`track\`: a session that moved into a worktree keeps its first folder for Herdr, and \`tracks()\` in \`model.js\` uses the label in its place.`
5. Run `node --test home/*.test.js`: all pass.

**Verify:** `node --test home/herdr-app.test.js home/adapter.test.js home/server.test.js`

## Task 3
**The Herdr mod reads the forge.track label**

**Exists because:** the mod's track pane (opened with a key in a space) finds its track from the terminal's folder, which stays the main checkout after a session moves; it then shows no track. Its rows have the same fault.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/AGENTS.md`. Read `herdr/mods/forge/AGENTS.md` first. Needs Task 1 (`labelTrack`).

**Interfaces:** takes `labelTrack(worktrees, track)` from `./model.js`. `exec(command, args, { on, timeout })` from `"herdr"` resolves `{ code, stdout }` and rejects when the program cannot run. `agents()` rows have `address`, `pane`, `tab`, `space`. `main.js` has no unit test of its own: tests read its text (see the test `"Start dialog: no file fields, ..."` in `model.test.js` for the pattern).

**Steps, test first:**

1. In `herdr/mods/forge/model.test.js`, add at the end of the file:

```js
test("main.js reads each local agent terminal's forge.track label and uses it for rows and for the key-opened track pane", () => {
  const main = readFileSync(new URL("./main.js", import.meta.url), "utf8");
  assert.match(main, /exec\("hc", \["get", a\.address, "--json"\]/);
  assert.match(main, /labels\?\.\["forge\.track"\]/);
  assert.match(main, /agentRows\(on, view\.trackLabels\)/);
  assert.match(main, /agentRows\(this\.on, this\.trackLabels\)/);
  assert.match(main, /trackFor\(this\.data\.worktrees, this\.here\?\.cwd\) \?\? labelTrack\(this\.data\.worktrees, this\.trackLabels\[this\.here\?\.agent\]\)/);
  assert.equal((main.match(/await this\.loadTrackLabels\(/g) ?? []).length, 2); // refresh() and refreshHome()
});
```

   (`readFileSync` is already imported in that file.)
2. Run `node --test herdr/mods/forge/model.test.js`: the new test fails.
3. In `herdr/mods/forge/main.js`:
   - Add `labelTrack` to the names imported from `"./model.js"`.
   - In `location()`, replace the `return` line with these three lines, so the place also names the agent whose pane the folder came from (else one in the same tab, else one in the active space):

```js
  const src = pane?.terminal ? pane : sibling ?? inSpace ?? null; // the pane the folder came from
  const ags = agents(), near = ags.find((a) => src && a.pane === src.pane) ?? ags.find((a) => f?.tab && a.tab === f.tab) ?? ags.find((a) => a.space === space.id);
  return { cwd: term || sibling?.cwd || inSpace?.cwd || f?.cwd || space.folder, machine: space.machine ?? null, agent: near?.address ?? null };
```

   - Replace the `agentRows` definition with (one new parameter, one new key):

```js
const agentRows = (on, labels = {}) => { const ps = panes(); return agentsOn(agents(), spaces(), on).map((a) => ({ address: a.address, status: a.status, key: a.program?.key ?? null, cwd: ps.find((p) => p.pane === a.pane)?.cwd ?? null, track: labels[a.address] ?? null })); };
```

   - In `herdrAdapter`, replace `agents: (on) => agentRows(on),` with `agents: (on) => agentRows(on, view.trackLabels),`.
   - In `init`, on the line after `this.core = createLoader(herdrAdapter(this));`, add `this.trackLabels = {}; // terminal address -> its forge.track label, local terminals only (loadTrackLabels)`.
   - Add this method to the class, directly above `live() {`:

```js
  // forge.track: the worktree a session moved into while Herdr still reports its first folder (multiplexers/herdr-app.md, Track).
  // ponytail: local terminals only, one hc get per agent, in turn; a remote session's label is not read (web Home is one machine too). If it gets slow, ask hc for a listing with labels.
  async loadTrackLabels(on) {
    if (on || this.labelsBusy) return; // one pass at a time: refresh() and refreshHome() both call this
    this.labelsBusy = true;
    try {
      const next = {};
      for (const a of agentsOn(agents(), spaces(), null)) {
        try { const r = await exec("hc", ["get", a.address, "--json"], { timeout: 10000 }); next[a.address] = r.code === 0 ? JSON.parse(r.stdout).labels?.["forge.track"] ?? null : this.trackLabels[a.address] ?? null; }
        catch { next[a.address] = this.trackLabels[a.address] ?? null; } // hc could not run, or bad JSON: keep the last answer
      }
      this.trackLabels = next;
    } finally { this.labelsBusy = false; }
  }
```

   - In `live()`, replace `agents: agentRows(this.on)` with `agents: agentRows(this.on, this.trackLabels)`.
   - In `trackPath()`, replace the line `this.pinned = trackFor(this.data.worktrees, this.here?.cwd) ?? null;` with `this.pinned = trackFor(this.data.worktrees, this.here?.cwd) ?? labelTrack(this.data.worktrees, this.trackLabels[this.here?.agent]) ?? null;`. (While `pinned` is null the method asks again on each call, so the pane finds its track once the labels are loaded.)
   - In `refresh(cx)`, directly before the line `await this.core.loadAgentKinds(on, callOf(cx));`, add `await this.loadTrackLabels(on); cx.notify();`.
   - In `refreshHome(cx)`, directly after the line `try { r = await this.core.refreshHome(callOf(cx), () => this.hereRepo()); }` and its `finally` line, add a new line: `await this.loadTrackLabels(null); cx.notify();`.
   - If any other call of `agentRows(` exists in the file, give it `this.trackLabels` (or `view.trackLabels`) as the second argument too.
4. In `herdr/mods/forge/AGENTS.md`, at the end of the second paragraph (the one that starts `` `herdr/mods/forge/ui.js` and `icons/` `` and ends `` reads the fixtures in `engine/tests/contract/`. ``), add this sentence: `A session that moved into a worktree keeps its first folder for Herdr, so \`main.js\` reads each local agent terminal's \`forge.track\` label with \`hc get\` (\`loadTrackLabels\`) and gives it to the agent row as \`track\`; \`labelTrack\` and \`tracks()\` in \`model.js\` use it in place of the folder.`
5. Run `node --check herdr/mods/forge/main.js` (it must print nothing), then the tests.

**Verify:** `node --check herdr/mods/forge/main.js && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js`

## Task 4
**The Herdr desktop app file gets a Track heading**

**Exists because:** skills may name no multiplexer command (`hooks/multiplexers.test.sh`), so the label command needs a home in `multiplexers/herdr-app.md`, and a dispatch into a worktree that already exists needs its `### Checkout` to say so.

**Model:** sonnet

**Files:** `multiplexers/herdr-app.md`, `multiplexers/herdr.md`, `multiplexers/orca.md`, `multiplexers/README.md`, `hooks/multiplexers.test.sh`. The root `AGENTS.md` says to verify a flag against `--help` before a change under `multiplexers/`: the flags below were checked on 2026-12-06 (`hc label --help`, `herdr worktree open --help` on herdr 0.9.5, `orca agent launch --help`); where the program is installed, run the same `--help` again and say in your report if a flag is gone.

**Interfaces:** gives Tasks 5 and 6 two things they refer to by name: the optional heading `## Track` in a multiplexer file, and, under `### Checkout`, a paragraph that starts `From a skill that is already in the track's worktree:`. All three files get the `### Checkout` paragraph, so Dispatch keeps working in herdr and Orca; only the Herdr desktop app gets `## Track`. A file with no `## Track` means "nothing to do".

**Steps, test first:**

1. In `hooks/multiplexers.test.sh`, directly above the final `echo "multiplexers.test.sh: OK"` line, add:

```bash
# Track is optional (as Reviewers is): at most once in a file, and the Herdr desktop app has it, with the paragraph a skill needs to dispatch into a worktree that exists.
for name in "${ADAPTERS[@]}"; do
  n=$(grep -cxF -- "## Track" "multiplexers/$name.md" || true)
  [ "$n" -le 1 ] || fail "multiplexers/$name.md: heading '## Track' appears $n times, want 0 or 1"
done
[ "$(grep -cxF -- "## Track" multiplexers/herdr-app.md || true)" = 1 ] || fail "multiplexers/herdr-app.md lacks '## Track'"
grep -qF -- 'forge.track=' multiplexers/herdr-app.md || fail "multiplexers/herdr-app.md: Track does not set the forge.track label"
grep -qF -- 'forge.track=`' multiplexers/herdr-app.md || fail "multiplexers/herdr-app.md: Track does not say how to clear the label"
for name in "${ADAPTERS[@]}"; do
  [ "$(grep -cF -- "From a skill that is already in the track's worktree:" "multiplexers/$name.md" || true)" = 1 ] || fail "multiplexers/$name.md: Checkout needs one paragraph for a worktree that exists"
done
grep -qF -- '**Track**, optional,' multiplexers/README.md || fail "multiplexers/README.md does not describe Track"
```

2. Run `bash hooks/multiplexers.test.sh`: it fails.
3. In `multiplexers/herdr-app.md`, under `### Checkout`, after the paragraph that starts `From /forge:start:`, add this paragraph:

```
From a skill that is already in the track's worktree: the checkout exists, so skip this heading. `<path>` under **Agent** is that worktree.
```

4. In `multiplexers/herdr.md`, under `### Checkout`, after the paragraph that starts `From /forge:start:`, add this paragraph:

```
From a skill that is already in the track's worktree: the checkout exists, so make none. Open it as a workspace: `herdr worktree open --cwd "$ROOT" --path "<worktree path>" --no-focus` (flags checked against `herdr worktree open --help`, herdr 0.9.5, on 2026-12-06; not proven live). The pane id is `.result.root_pane.pane_id` of its output and the workspace id is `.result.workspace.workspace_id`. If it fails, or its output has no pane id, do not dispatch: tell the skill what it printed, and the skill builds in this session.
```

   In `multiplexers/orca.md`, under `### Checkout`, after the paragraph that starts `From /forge:start:`, add this paragraph:

```
From a skill that is already in the track's worktree: the checkout exists, so make none; `<checkout>` under **Agent** is that worktree. Not proven live for a worktree that git made and Orca did not: if the launch under **Agent** is refused, do not launch again: tell the skill what Orca said, and the skill builds in this session.
```

   Then, at the very end of `multiplexers/herdr-app.md`, add:

```
## Track

A session that moves into a worktree keeps its terminal's first folder for Herdr (checked 2026-12-06: after the move, `hc get` still gives the main checkout as `cwd`). So put the worktree's path on the terminal as a label: `hc label "$HC_TERMINAL_ID" forge.track="<worktree path>"` (`key=value`, checked against `hc label --help`; it works with no window too). Both Homes read this label and show the session on that worktree's track. A label that names no linked worktree counts for nothing. A label that names a worktree the session has left is wrong, so when the session moves back to the main checkout, clear it: `hc label "$HC_TERMINAL_ID" forge.track=` (`key=` removes a label).
```

5. In `multiplexers/README.md`, in the first paragraph, directly after the sentence that starts `**Reviewers**, optional,`, add: ` **Track**, optional, tells the multiplexer which worktree a session moved into, when the multiplexer cannot see the move; a file without it means there is nothing to do.`
6. Run `bash hooks/multiplexers.test.sh`: it prints `multiplexers.test.sh: OK`.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 5
**Brainstorm makes the track's worktree first**

**Exists because:** this is the request: a brainstorm started in the main checkout leaves its draft there and has no track.

**Model:** sonnet

**Files:** `skills/brainstorm/SKILL.md`, `hooks/multiplexers.test.sh`, `herdr/mods/forge/contract.test.js`. Needs Task 4. Do not change `skills/brainstorm/standard.md` (it is a copy of an engine file) and do not change anything inside the `## Starting a run` section (a test holds it identical in four skills, and it must not contain the words `from a worktree`).

**Interfaces:** refers to `## Track` in the multiplexer file (Task 4). Task 6 reuses the wording of the `## Where you are` section written here.

**Steps, test first:**

1. In `hooks/multiplexers.test.sh`, change `SKILLS=(plan start pause review-branch)` to `SKILLS=(plan start pause review-branch brainstorm)`.
2. In `herdr/mods/forge/contract.test.js`, add at the end of the file (`skill(name)` there returns the text of `skills/<name>/SKILL.md`):

```js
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
  assert.match(text, /mv docs\/decisions\/<design-file> "\$ROOT\/docs\/decisions\/"/); // a Sandboxed launch reads the main checkout
  assert.match(text, /Only when the answer to "Where does it work\?" is \*\*Sandboxed\*\*, and immediately before the launch command/);
});
```

3. Run `bash hooks/multiplexers.test.sh` and `node --test herdr/mods/forge/contract.test.js`: both fail.
4. In `skills/brainstorm/SKILL.md`, insert this section between the line `Goal: an approved design ...` paragraph and `## Process`:

```
## Where you are

Do this first, before you read the code or ask anything. `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`; `HERE=$(git rev-parse --show-toplevel)`.

- **`HERE` ≠ `ROOT`:** you are in the track's worktree. Work in place, whatever the branch is called. Never make another.
- **Started with `--sandboxed`, or the `build-with` setting is `sandboxed`:** make no worktree (**The mode** under **Starting a run** below says where a setting comes from). The run makes its own, and the design goes in the main checkout, where the launch reads it.
- **Otherwise** make the track's worktree and move this session into it. The conversation stays here: open no space and start no agent. Each command below sets its own `ROOT`.
  - `<slug>` is a short kebab-case name for the work, at most 40 characters, made from the request as it was given (you have not read the code yet, and that is fine); the design file and the branch both use it. `<branch>` is `feat/<slug>`, or `fix/<slug>`, `chore/<slug>` or `deps/<slug>` when the work is one of those. The branch must be new. It is free when `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>` exits 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/<branch>` exits 2. Exit 0 from either means it is taken: use the first free `<slug>-2` to `<slug>-9` (the slug and the branch both take the number), and if all are taken, ask the human for another name. Any other exit: say so and go no further.
  - Make it, in one command (a shell variable is gone by your next tool call): `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b <branch> "$WT" origin/main && echo "$WT"`. It prints the worktree path: keep it, as text, for the steps below. If it fails, say why and go no further.
  - **Move in.** With `EnterWorktree`: call it with `path` set to the value of `$WT`, never with `name` (a name makes a second worktree on a branch of its own). Without it (Codex, pi, omp): `cd` to that path, and pass it as the working directory where `cd` doesn't persist between commands.
  - **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. When that file has a `## Track` heading, do it with the worktree path. No multiplexer, or a file with no `## Track`: there is nothing to do.
  - Tell the human in one line: the worktree path and the branch.
```

5. In the `## Output` section, replace the sentences from `Write the design to` up to and including `as the feature's decision record.` with:

```
Write the design to `docs/decisions/YYYY-MM-DD-<slug>.md` in the checkout you are in (today's date; `<slug>` is the one from **Where you are**, or a short kebab-case name when that step made no worktree): the track's worktree, or the main checkout when **Where you are** made none. `mkdir -p docs/decisions` first. Do **not** commit it: /forge:build commits it in the worktree as the feature's decision record.
```

6. In the same section, in the paragraph that starts `Once the human has approved the design`, add this as the last sentences of that paragraph (after `one line, not a pitch.`):

```
Only when the answer to "Where does it work?" is **Sandboxed**, and immediately before the launch command of **Starting a run** (never for **Full access**, and never when no run can start): the launch reads the design from the main checkout, so when you are in a worktree, first move it there. Run in the worktree: `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); mkdir -p "$ROOT/docs/decisions" && mv docs/decisions/<design-file> "$ROOT/docs/decisions/"`. If a `mv` fails, say so and do not launch. Then, only when **Where you are** made that worktree in this conversation and `git status --porcelain` in it prints nothing: note its path and its branch (`git branch --show-current`), move this session back to the main checkout (`ExitWorktree` with `keep`, or `cd` to it), do the clearing line of your multiplexer file's `## Track` when it has that heading, then `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); git -C "$ROOT" worktree remove "<that path>" && git -C "$ROOT" branch -d <that branch>` (never `--force`, never `-D`), so the run can take the branch name; if either refuses, leave it and say so. A worktree you did not make stays, and you stay in it: say in one line that its drafts moved to the main checkout for the run. If the launch then fails and the human wants the work done in a conversation, the drafts must come back first: /forge:plan's **Where you are** makes the worktree again when it is gone and brings the design in.
```

7. Run both tests again: they pass. Run `bash hooks/glossary.test.sh skills/brainstorm/SKILL.md`: it passes.

**Verify:** `bash hooks/multiplexers.test.sh && node --test herdr/mods/forge/contract.test.js`

## Task 6
**Plan makes the track's worktree first and builds in it**

**Exists because:** a plan started in the main checkout (typed by hand, or from Home's draft row) writes its file there, and today plan makes a second worktree at the build even when it is already in one.

**Model:** sonnet

**Files:** `skills/plan/SKILL.md`, `herdr/mods/forge/contract.test.js`, `AGENTS.md` (repository root). Needs Tasks 4 and 5. Do not change `skills/plan/standard.md`, `skills/plan/review-standard.md`, or anything inside `## Starting a run`. Keep these strings in the skill exactly as they are, because tests read them: `- **In a multiplexer with a window:**`, `  - **Dispatch:**`, `  - **Inline:**`, `ask neither question: take Dispatch with the default build model`, `Use the printed \`build-model:\` value as the default.`, `the printed \`build-model:\` value at \`auto\` or \`yolo\``, `where the file reads a \`<kind>-models:\` line, use the printed one`, the pointer sentence that starts `**Multiplexer.** Read \`multiplexers/README.md\``, the `mode: <mode>` brief phrase (exactly once), and `--plan docs/plans/<plan-file>`.

**Interfaces:** refers to `## Track` and to the `### Checkout` paragraph `From a skill that is already in the track's worktree:` (Task 4). /forge:build is not changed: in a linked worktree it works in place and its first commit takes the uncommitted plan and design from that worktree.

**Steps, test first:**

1. In `herdr/mods/forge/contract.test.js`, in the test `"plan: the plan skill checks the plan with muster when muster is installed"`, replace the two `muster plan check` assertions and the comment between them with:

```js
  assert.match(text, /muster plan check "\$HERE\/docs\/plans\/<plan-file>"/);
  // The step is a paragraph, not a bullet, so it sets HERE in its own command: unset, the check reads a wrong path and is skipped.
  assert.match(text, /`HERE=\$\(git rev-parse --show-toplevel\); muster plan check "\$HERE/);
```

   and add at the end of the file:

```js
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
    '[ ! -f "$ROOT/docs/decisions/<design-file>" ] || mv "$ROOT/docs/decisions/<design-file>" docs/decisions/',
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
  assert.match(text, /mv docs\/plans\/<plan-file> "\$ROOT\/docs\/plans\/"/); // a Sandboxed launch reads the main checkout
  assert.match(text, /Only when the answer to "Where does it work\?" is \*\*Sandboxed\*\*, and immediately before the launch command/);
  assert.doesNotMatch(text.slice(0, text.indexOf("\n---\n", 4)), /moved into the build's worktree|into its own worktree/); // the front matter says what plan does now
});
```

2. Run `node --test herdr/mods/forge/contract.test.js`: it fails.
3. In `skills/plan/SKILL.md`, replace the front matter's `description:` line with: `description: Turn an approved design into an executable plan — authored as docs/plans/YYYY-MM-DD-<slug>.md in the track's worktree, which it makes first when started in the main checkout; in a multiplexer (the Herdr app, herdr, Orca), can dispatch a build agent into that worktree. Use after /forge:brainstorm, once a design file exists.` Then replace the paragraph that starts `A design is required input:` with:

```
A design is required input: an uncommitted `docs/decisions/YYYY-MM-DD-<slug>.md` in this checkout, in the main one, or in another linked worktree, where /forge:brainstorm leaves it (`git worktree list --porcelain | sed -n 's/^worktree //p' | while IFS= read -r w; do git -C "$w" status --porcelain docs/decisions | sed "s|^|$w: |"; done` lists each with its checkout), or one the user names. If none exists, run /forge:brainstorm first — do not write a plan from a cold request.
```

4. Directly after that paragraph, and before `## The plan (file)`, insert:

```
## Where you are

Do this once you know the design file, and before anything else. `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`; `HERE=$(git rev-parse --show-toplevel)`.

- **`HERE` ≠ `ROOT`:** you are in the track's worktree. Work in place, whatever the branch is called. Never make another.
- **The design is in another linked worktree:** that worktree is the track's. Make none: move this session into it, as **Move in** and the multiplexer step of the **Otherwise** bullet say, with its path.
- **Started with `--sandboxed`, or the `build-with` setting is `sandboxed`:** make no worktree (**The mode** under **Starting a run** below says where a setting comes from). The run makes its own, and the plan goes in the main checkout, where the launch reads it.
- **Otherwise** make the track's worktree and move this session into it. The conversation stays here: open no space and start no agent. Each command below sets its own `ROOT`.
  - `<slug>` is the design file's slug, and `<branch>` is `<type>/<slug>` (type ∈ feat|fix|chore|deps, as the work is). The branch must be new. It is free when `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>` exits 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/<branch>` exits 2. Exit 0 from either means it is taken: use the first free `<slug>-2` to `<slug>-9` (the slug and the branch both take the number), and if all are taken, ask the human for another name. Any other exit: say so and go no further.
  - Make it, in one command (a shell variable is gone by your next tool call): `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b <branch> "$WT" origin/main && echo "$WT"`. It prints the worktree path: keep it, as text, for the steps below. If it fails, say why and go no further.
  - **Move in.** With `EnterWorktree`: call it with `path` set to the value of `$WT`, never with `name` (a name makes a second worktree on a branch of its own). Without it (Codex, pi, omp): `cd` to that path, and pass it as the working directory where `cd` doesn't persist between commands.
  - **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. When that file has a `## Track` heading, do it with the worktree path. No multiplexer, or a file with no `## Track`: there is nothing to do.
  - Tell the human in one line: the worktree path and the branch.

**Bring the drafts in.** Then, in a worktree, bring in the drafts that are still in the main checkout (a design that brainstorm wrote there, a plan from an earlier session, drafts that a failed launch left there). Move, not copy: a copy left behind blocks the `git pull` that later brings the committed file to main. Run in the worktree: `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); mkdir -p docs/decisions docs/plans; [ ! -f "$ROOT/docs/decisions/<design-file>" ] || mv "$ROOT/docs/decisions/<design-file>" docs/decisions/; [ ! -f "$ROOT/docs/plans/<plan-file>" ] || mv "$ROOT/docs/plans/<plan-file>" docs/plans/` (`<plan-file>` has the design's basename). It does nothing when both are already here. If a `mv` fails, say so and go no further.

**Back in the worktree.** The build below needs this session in the track's worktree with both drafts in it. That is already so unless a launch failed. When you are in the main checkout at that point, make the worktree as the **Otherwise** bullet says; then, in either case, do **Bring the drafts in** again.
```

5. In `## The plan (file)`, replace the first sentence (from `Author the plan as` to `(\`mkdir -p "$ROOT/docs/plans"\`).`) with:

```
Author the plan as `docs/plans/YYYY-MM-DD-<slug>.md` in the checkout you are in after **Where you are** (the track's worktree; the main checkout only when that step made none) — today's date, the design's `<slug>` — uncommitted (`mkdir -p docs/plans`).
```

   In the same paragraph, replace `/forge:build commits this file and the design file as its first commit in the worktree;` with `/forge:build commits this file and the design file as its first commit in this worktree;`, and keep the last sentence about `ROOT` as it is.
6. In `## Before the build`, in the first paragraph, replace `run \`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); muster plan check "$ROOT/docs/plans/<plan-file>"\` first` with `run \`HERE=$(git rev-parse --show-toplevel); muster plan check "$HERE/docs/plans/<plan-file>"\` first`.
7. In the paragraph that starts `**First, go to Starting a run below**`, add this as the last sentences of that paragraph (after `so fix it first.`):

```
Only when the answer to "Where does it work?" is **Sandboxed**, and immediately before the launch command of **Starting a run** (never for **Full access**, and never when no run can start): the launch reads the plan and the design from the main checkout, so when you are in a worktree, first move them there. Run in the worktree: `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); mkdir -p "$ROOT/docs/plans" "$ROOT/docs/decisions" && mv docs/plans/<plan-file> "$ROOT/docs/plans/" && { [ ! -f docs/decisions/<design-file> ] || mv docs/decisions/<design-file> "$ROOT/docs/decisions/"; }`. If a `mv` fails, say so and do not launch. Then, only when **Where you are** made that worktree in this conversation and `git status --porcelain` in it prints nothing: note its path and its branch (`git branch --show-current`), move this session back to the main checkout (`ExitWorktree` with `keep`, or `cd` to it), do the clearing line of your multiplexer file's `## Track` when it has that heading, then `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); git -C "$ROOT" worktree remove "<that path>" && git -C "$ROOT" branch -d <that branch>` (never `--force`, never `-D`), so the run can take the branch name; if either refuses, leave it and say so. A worktree you did not make stays, and you stay in it: say in one line that its drafts moved to the main checkout for the run. If the launch then fails and the human wants the work done in a conversation, the drafts must come back first: **Back in the worktree** below does that. The launch's `<branch>` stays the branch in the plan's header (when that name is still held, **Starting a run** takes the next free one).
```

8. In the paragraph that starts `**Multiplexer.** Read`, replace the sentence `Do that file's **Open work**, giving it the title, the slug and the branch \`<type>/<slug>\`, in the **Dispatch** bullet below.` with `The **Dispatch** bullet below uses that file's **Open work**.` Keep the rest of the paragraph.
9. In the bullet `- **In a multiplexer with a window:**`, replace `First: dispatch to a new worktree / build inline here / defer.` with `First: dispatch a build agent into this worktree / build inline here / defer.`
10. Replace the whole `  - **Dispatch:**` bullet with the text below. It is the old bullet with three changes: no `### Checkout` is run, no file is moved, and a multiplexer file that cannot open an agent on a worktree that exists means Inline.

```
  - **Dispatch:** preserve the caller's CLI *family*; take the model from the build-model answer, never from the caller's session. Your kind is the agent you are: the file's `### Agent` starts with how to read it, when the multiplexer can tell you. The build-model answer is the answer to the question above at `ask`, and the printed `build-model:` value at `auto` or `yolo`; where the file reads a `<kind>-models:` line, use the printed one. Before you make anything, read the file's `### Agent` and check it can start your kind (for pi, with both values it needs); when it cannot, do not dispatch: say why and offer Inline. `WT=$(git rev-parse --show-toplevel)` is the track's worktree you are in, and the plan and the design are already in it: make no checkout and move no file. Under the file's `### Checkout`, find the paragraph that starts "From a skill that is already in the track's worktree:" and do what it says; a file with no such paragraph cannot open an agent on a worktree that exists: do not dispatch, say so in one line and take **Inline**; the same when the paragraph's own command fails. After a failed launch, do **Back in the worktree** (under **Where you are**) first. Write the brief, self-contained and with no session history: the checkout path, the branch (`git branch --show-current`), the plan file path inside the checkout (`docs/plans/<plan-file>`), the whole-feature verify command, "run <build> on `docs/plans/<plan-file>` through completion", the line `mode: <mode>` (always, `mode: ask` too: main's dev-loop file must not win over the mode you were given), a line `<name>: <value>` for each other setting the human gave, and the file's `## Return address` block with your own address filled in. In the brief, `<build>` is how the build session's agent calls the skill: `/forge:build` for claude, `$forge:build` for codex, `/skill:build` for pi and omp. The brief carries the return address and report line from **Dispatch contract** below — a dispatch without one is the bug this contract exists to prevent. Build owns the rest (first commit + draft PR, implement task-by-task, open the PR, run review-branch, push fixes). Do the file's `### Agent` with that kind, model and brief. Write the `.claude/dispatch-log.md` line (below), then step back — say so; the space's agent owns the build and talks to the user directly (no polling; see **Dispatch contract**). Change no file in this worktree while that agent works in it.
```

    Note for the coder: the old bullet has the literal text `$forge:build`; a test forbids `$` followed by a digit only, so this is fine.
11. Replace the whole `  - **Inline:**` bullet with:

```
  - **Inline:** you are already in the track's worktree, with the plan and the design in it: go on to /forge:build in this session. After a failed launch, do **Back in the worktree** (under **Where you are**) first.
```

12. Replace the whole `  - **Defer:**` bullet with:

```
  - **Defer:** go no further; the plan and design files stay uncommitted in this worktree — say so, with its path. Do not `git stash` them (the stash stack is shared across worktrees); leave them, or commit them on this branch if the user asks.
```

13. Replace the whole `- **No multiplexer:**` bullet with:

```
- **No multiplexer:** go on to /forge:build in this session, in the worktree you are in. After a failed launch, do **Back in the worktree** (under **Where you are**) first.
```

14. In `## Dispatch contract`, in the paragraph that starts `**Cleanup rule — destructive`, directly before the sentence `Never \`--force\`, never \`-D\`.`, add: `When this session is itself in the checkout that the close removes, move it back to the main checkout first (\`ExitWorktree\` with \`keep\`, or \`cd\` to it), and do the clearing line of your multiplexer file's \`## Track\` when it has that heading.`
15. In the repository root `AGENTS.md`, at the end of the bullet that starts `- \`skills/*/SKILL.md\` — the six skills.`, add: ` /forge:brainstorm and /forge:plan, started in the main checkout, first make the track's worktree at \`.claude/worktrees/<slug>\` and move the session into it in the same conversation (\`## Where you are\` in each; design \`docs/decisions/2026-12-06-worktree-from-the-start.md\`), unless the work is known to be Sandboxed. Herdr does not see that move, so the session does the multiplexer file's optional \`## Track\` heading: in the Herdr desktop app it puts the label \`forge.track=<worktree path>\` on its terminal, and both Homes read it.`
16. Run `node --test herdr/mods/forge/contract.test.js`, `bash hooks/multiplexers.test.sh` and `bash hooks/glossary.test.sh`: all pass.

**Verify:** `bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh && node --test herdr/mods/forge/contract.test.js`

## Not in this plan

- /forge:debug, and a `## Track` heading for herdr or Orca: the design cut them. Dispatch in herdr and Orca is kept (Task 4), but its new paragraph is not proven live there: on a failure the skill builds in the session.
- A brainstorm that ends with no approved design leaves its worktree and branch. Home's Remove worktree takes it away; nothing here does.
- After a Sandboxed answer, `git branch -d` can refuse (local `main` behind `origin/main`). The branch then stays and the run takes the next free name, as **Starting a run** already does.
- Start work from Home for a track whose only session moved in place: Home finds no space whose folder is the worktree, so it opens a new space there. That is what it does for any track with no space.
- /forge:pause from a session that moved in place: the Herdr desktop app's "The space you are in" finds no space whose folder is the worktree, so it skips the close and says so. That is correct: the space belongs to the main checkout.
- The worktree bootstrap hook does not run for a session that entered with `EnterWorktree` (`docs/learnings.md`, import-muster). This repository has no install step, so nothing is added for it.

## After merge

- The skills run from the installed plugin, which follows `production`: the change is live after a release and `/reload-plugins`.
- Web Home keeps old code until `launchctl kickstart -k gui/$(id -u)/com.forge.home`.
- Live check, once, in the Herdr desktop app: in a space on the main checkout run `hc label "$HC_TERMINAL_ID" forge.track=<path of a linked worktree>`, open the track pane with its key in that space, and confirm it shows that track. This is the one thing no test here covers: that the mod's `exec` finds `hc`.

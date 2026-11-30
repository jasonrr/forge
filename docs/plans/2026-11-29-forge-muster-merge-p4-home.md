# Plan: Home shows handed-off work and starts work either way

**Goal:** Home shows handed-off work and open requests beside tracks, answers requests on the files backend, and asks the one question when work starts: work on it together, or hand it off. A machine without muster sees no change.

**Design:** `docs/decisions/2026-11-29-forge-muster-merge.md`. This phase builds point 7 ("Forge as the front end": Home and Start work, not its Skills table). It reads the status JSON and uses the launch commands of point 5 ("Surface API v1"). It uses the two answers and their words from point 1. This file takes the phase's Deviations bullets.

**Branch:** `feat/home-muster`

**Depends on:** phase 2 (`feat/loop-contract`) merged, which follows the cutover (1b): `muster status --json` with `locked_in`, `"api": 1` on the status and launch output, the launch JSON's `plan` and `design` paths, the fixtures under `engine/tests/contract/`, and agent-kinds A1 in `engine/` (`muster launch --agent`). Not phase 3: Home only reads the `build-with:` line phase 3's setup skill writes, and no line means "Work on it together". Not phase 7: Home draws the bug report choice and passes `--issue` only on a machine whose `muster launch --help` names those flags. Handing off on pi or omp needs A3; Codex roles have landed. The build machine needs the Herdr desktop app (`herdr-app` on PATH). Tasks 3 to 6 are proven in the live app, so build this plan together with an agent. Do not hand it off (the roadmap's rule for phase 4).

**Verify (whole phase):** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && herdr-app check herdr/mods/forge`

## Research

Paths are in `herdr/mods/forge/` unless they say otherwise. Engine paths were read in the `hermes-muster` clone and live under `engine/` after phase 1. Herdr's API is in `~/.config/herdr-app/herdr.d.ts` and `gpui-kit.d.ts`.

- **Pure model, tested with Node.** `model.js` imports nothing from Herdr (`model.js:1-2`). Its tests read repo files by relative URL (`model.test.js:340`) and run a real script in a temp folder (the REPO_SCRIPT test).
- **One exec funnel per tool, cached for every view.** `gh()` (`main.js:83`) and `cachedGh` (`main.js:89-97`). `exec` rejects when it cannot start (`herdr.d.ts:10-14`). What a timeout does is not documented, so the status script always exits 0 and any other outcome changes nothing.
- **One script, one parser.** `REPO_SCRIPT` prints `@@name` sections and `parseRepo` reads them (`model.js:296-338`). The status read copies that shape.
- **Paint first, refresh behind.** Snapshots in `shared()` (`main.js:99-112`). Per-machine work runs one machine at a time after the data is drawn (`main.js:279-280`, `main.js:182`).
- **One health indicator.** `errs` in `homeView` (`main.js:498`), drawn at `main.js:558-560`. A failed source also freezes the dock badge (`syncBadge`, `main.js:471-476`).
- **Rows are data, the action is attached.** `homeRow` (`model.js:260-275`), `act` (`main.js:481-485`), one action slot per row (`main.js:514-517`).
- **Starting work today.** `start()` (`main.js:784-824`), `openAgent` (`main.js:378-383`), `agentMenu` (`main.js:423-441`), `draftStart` (`main.js:407-410`). A mod tab is `tab.new {name, mod, props}` (`main.js:534`). `pane.split` takes an explicit `pane` (`~/.config/herdr-app/AGENTS.md:596`). Temp files go under `${appHome()}/data/` with `mkdir` and `writeFile` (`main.js:659-661`). `writeTextFile` has no `on` option, so it writes on this computer only (`herdr.d.ts:30-32`). `readTextFile` and `exec` take `on` (`herdr.d.ts:14`, `:29`).
- **Design kit.** `ui.js` has `Button` (with a `destructive` variant, `ui.js:98`), `SectionHeader`, `Kbd`, `Mono`, `Spinner`. It has no text field, no radio and no confirm. `AGENTS.md:14` says to add a missing piece there.
- **Status.** Phase 2's `status --json` has the top-level keys `api, backend, runs, requests, reviews, blocked`. A run has `locked_in`: true for a pipeline run and for a single role run (`role` then names the role), false only for a run of the old builder (design point 5). The fixtures are `engine/tests/contract/status/files.json` (a pipeline run that waits, an old-builder run, one request on the first run's card), `status/hermes.json` (one issue run of the old builder) and `status/unknown-api.json`. `engine/tests/contract/agents.json` is `{"api": 1, "kinds": {"<kind>": {"hc_app", "herdr_key", "argv"}}}`. `blocked` lists the cards a failed launch or setup blocked (`files.json`: `blocked: [{card, title, block_kind, reason}]`); the run's own state text still reads as waiting to start.
- **Requests.** `status.requests` is `inbox.requests()` (`engine/muster/inbox.py:43-61`). `questions` and `choices` hold only what is still unanswered. `ledger` is the run's card id. For a permission, `card` is `{command, why}` (`engine/muster/bridge.py:80-83`), not a card id. A build or design request has one question whose text is the review card, `choices: [[labels]]` and `actions` in the same order, recommended first (`engine/muster/decisions.py:423-424` and `:460`).
- **Answering** (`engine/muster/inbox.py:226-277`, `engine/muster/cli.py:84-91`). A permission takes `--allow` or `--deny [--message]`. Any other kind takes `--choice` once per listed question, in order, each a listed label (a multi-select takes a JSON array), or `--text` when one question is listed. Typed text on a build or design request sends it back with those words. The command prints `<status>: <outcome>` and exits 0. It exits 1 with a line for "already answered or ended", a stale request or a failed effect, and 2 with the reason on stderr for a refusal. It is refused on the Hermes backend (`inbox.py:227-228`). A Merge runs inside the command (`inbox.py:273-274`).
- **Handing off** (`engine/muster/cli.py:32-48`, `engine/muster/adhoc.py:394-559` and `:580-599`). A hand-off starts from something written, one of four (design point 5): `--design <file>`, `--plan <file>`, `--brief <file> --role coder --verify "<test command>"`, and `--bug <file>` once phase 7 has landed. `--plan` and `--design` are read relative to the clone (`adhoc.py:423`, `:566`) and take no `--role`, `--verify` or `--model` (`adhoc.py:583-585`). `--brief` is read relative to the process, so an absolute path works (`adhoc.py:444`). The engine keeps its own copy of the brief (`caller-brief.md`, `adhoc.py:537`). `--role coder` is refused without `--verify` (`adhoc.py:434-435`), and any role needs `srt` on PATH (`adhoc.py:438-440`). The branch must match `(feat|fix|chore|deps)/[a-z0-9][a-z0-9._-]*` (`adhoc.py:47`). A second launch on a branch that has a run is refused (`adhoc.py:518-520`), and so is a branch that already has commits (`engine/muster/launcher.py:258-260`). A refusal prints `muster launch: <reason>` on stderr and exits 1 (`adhoc.py:587`, `:596`). The printed JSON is the run record: the worktree is `launch.path`, and `worktree` at the top level once the pane is open (`adhoc.py:363` and `:367`). `launch` takes `--agent <claude|codex|pi|omp>` (`cli.py:42`). `--agent` refuses `--role`, `--plan` and `--design` for pi and omp (`adhoc.py:415`), and a Codex role run is refused when the repo ships `.codex` on its base (`adhoc.py:477-479`). Home shows that line as it comes. `launch --help` is plain argparse and prints before any settings are read (`cli.py:103-128`: `standalone()` parses before `main()` loads settings).
- **What phase 7 adds, by its plan.** `--bug <file>` is read like `--brief` (an absolute path works). A `--bug` run is a pipeline run (`locked_in: true`, steps `debug`, `root-cause`, then as a `--design` run). Its "Fix it / Leave it" request is an ordinary question request that `--choice` or `--text` answers. `--issue <n>` goes with any of the four starts, records the issue on the run and ends the pull request body with `Closes #n`. Phase 7 makes one change under `herdr/mods/forge/`: its task 7 draws a `reviews` entry of kind `design-needed` as a row with a "Write the design" button. Nothing in this plan needs a change for `--bug` or `--issue`.
- **Backends.** `muster` is always the files backend, with settings at `${MUSTER_HOME:-~/.muster}/config.toml` (`engine/muster/config.py:61-71`). `hermes muster` is always the Hermes backend, installed at `$HERMES_HOME/plugins/muster` (`~/.hermes/hermes-agent/hermes_cli/plugins_cmd.py:262-266`). One machine can have both. Home reads both, shows the union, and tags every run and request with its backend. Home starts new work on the files backend when it answers, because that is where Home can answer (the roadmap's rule).
- **The repo's preselected answer.** The exact line `build-with: together|handed-off` in `.claude/dev-loop.md`, else `.claude/tally-dev-loop.md` (the first file that exists decides, as `hooks/session-start.sh:10-16`). Home stores no default of its own (design point 7).
- **Words.** A person reads "Work on it together", "Hand it off", "handed off", "shut in", "locked in" and "by itself". No label, button, message or row says "ad hoc", "supervised", "walled", "sandboxed" or "grade", and none names muster. Code, comments, command lines and the README's setup sentence may name it. The engine's own text is shown as it comes: a run's state text, a request's card, the last line of a refusal.

### The design's two mockups (verbatim)

```
 Needs you
 ● forge   feat/status-json   handed off · task 3 of 5 · Your decision: question   [Answer ▾]  [Open tab]
     "The plan's Verify names tests/test_bridge.py, which hangs. Retry without it?"
     ( Retry )  ( Skip the task )  ( Stop )   or type a note: [____________________]
 ● forge   fix/lens-cap       handed off · PR #214 open · reviewed: merge   [Merge] [Send back] [Open PR]

 In progress
 ◐ forge   feat/agent-table   handed off · task 1 of 4 · coder · last activity 2 min ago   [Open tab]
 ◐ charter fix/login-loop     claude working                                                [Open tab]
```

```
 Start work                                        forge ▾
 ( ) From an issue   #212 Status JSON for surfaces
 (•) From scratch    Title [ Cap the lens list at three      ]
                     Brief [ Branch reviewers read every lens…]

 How do you want to hand this over?
 (•) Work on it together   It works in a tab here and asks you as it goes.
 ( ) Hand it off           It works by itself, shut in with a copy of the code, and
                           messages you when it has a question or the work is ready.

     What it starts from   (•) An approved design  [ docs/decisions/2026-11-29-lens-cap.md ]
                           ( ) A plan              [                                      ]
                           ( ) This brief, and a test command  [ node --test show/*.test.mjs ]
                           ( ) This brief, as a bug report

 Agent  [ claude ▾ ]                                [ Cancel ]  [ Start ]
```

Where this plan draws them differently:

- **Choices on the row.** A row has one action slot. A build request's Merge and Send back are drawn in the request block under the row, like a question's choices. The row's action is **Answer ▾**, which opens the block. **Open PR** is the row's existing link button.
- **The state text is the engine's own, whole** (`🟡 Your decision: PR #214 · since 14:02`, `Working · last activity 2 min ago`). The recommendation is a last segment, `reviewed: merge`.
- **A file is a text field.** The kit has no select. The design field and the plan field are each filled with the repo's first draft of that kind. The repo switch (`forge ▾`) is not added: Start already picks a repo first when none is focused (`main.js:844`, `:854-856`).
- **Issue or scratch** stay the two tabs they are today (`main.js:830`, `:857`). **`Agent [ claude ▾ ]`** stays the split button on Start (`main.js:881-882`). Its menu starts at once with the agent picked. So "Hand it off" is drawn for the agent the button names, and a pick of another agent that cannot take a hand-off is refused with a line of words.
- **The two starts that send "this brief" are drawn on From scratch only.** From an issue has no brief field, and issue text reaches a role only through phase 7's code.
- **"claude working".** Rows without a run keep today's text. A row with no run is work done together and says nothing extra.

## Task 1
**Read the status of both backends as plain data**
**Exists because:** without a normaliser every view would read raw engine JSON, a status with another API number would be drawn as if it were version 1, and a machine with both backends would show only the first that answered.
**Model:** sonnet
**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`
**Interfaces:** Consumes the fixtures `engine/tests/contract/status/files.json`, `status/hermes.json`, `status/unknown-api.json` and `engine/tests/contract/agents.json` (`kinds.<kind>.herdr_key`). Produces for Tasks 2 to 6: `MUSTER_SCRIPT`, `runs(status, backend)`, `musterEntry(stdout, prev)` (the stored entry `{ files?, hermes? }`), `musterView(entry)` (`{ backends, runs, requests, has, starts }` or null), `musterErrors(entry)`, `kindFor(key)`, `musterCmd(backend, args)`. Every run and request carries `backend: "files" | "hermes"`. A run carries `lockedIn` (a boolean) and `role`. `has` lists which of `bug` and `issue` the launch help of the files backend (the one Home starts work on) names, and `starts` is true when that backend answers. A run also carries `blocked`: the engine's reason its launch or setup failed, else null.

**Steps:**

1. Read the three status fixtures and `agents.json`; they matched these tests on 2026-11-30. Confirm: top-level keys `api, backend, runs, requests, reviews, blocked`. `runs[].state` is a bare word. `runs[].locked_in` is a boolean. `files.json` holds, in this order, a run with `locked_in: true` in state `waiting` with `step` and `tasks`, then a run with `locked_in: false`, and one request whose `ledger` is the first run's `card`. `hermes.json` holds one run. `agents.json` is `{"api": 1, "kinds": {...}}` and has `kinds.<kind>.herdr_key`. If a name or key differs, use the file's and say so in the commit.
2. Add `runs, musterEntry, musterView, musterErrors, kindFor, musterCmd, MUSTER_SCRIPT` to the second import line of `model.test.js` (`model.test.js:8`). Add these failing tests at the end of the file:

```js
const fx = (name) => JSON.parse(readFileSync(new URL(`../../../engine/tests/contract/${name}`, import.meta.url), "utf8"));
test("runs: a status fixture as plain data, tagged with its backend; another API number is refused", () => {
  const s = runs(fx("status/files.json"), "files");
  assert.equal(s.ok, true); assert.deepEqual(s.runs.map((r) => r.lockedIn), [true, false]);
  const w = s.runs.find((r) => r.lockedIn);
  assert.equal(w.backend, "files"); assert.equal(w.state, "waiting"); assert.ok(w.tasks.total > 0); assert.ok(w.step); assert.ok(w.at > 0);
  assert.equal(s.requests.length, 1); assert.equal(s.requests[0].backend, "files"); assert.equal(s.requests[0].ledger, w.card);
  assert.equal(runs(fx("status/hermes.json"), "hermes").runs[0].backend, "hermes");
  const bad = runs(fx("status/unknown-api.json"), "files");
  assert.equal(bad.ok, false); assert.match(bad.error, /surface API 2.*update forge/);
});
test("runs: a raw progress key is cut to its word, an archived run is dropped, only an explicit locked_in is shut in, a blocked card gives its run the reason, garbage is refused", () => {
  const run = { card: "t_1", repo: "me/r", clone: "/r", branch: "feat/x", state: "waiting:1:1764424920", text: "Your decision: question" };
  const s = runs({ api: 1, runs: [run, { ...run, card: "t_2", state: "archived" }, { branch: "feat/y" }, { ...run, card: "t_3", locked_in: true, role: "debugger" }], requests: [{ id: "a".repeat(16) }], blocked: [{ card: "t_3", reason: "launch failed at pane: no window" }] }, "files");
  assert.deepEqual(s.runs.map((r) => [r.card, r.state, r.lockedIn, r.role, r.tasks]), [["t_1", "waiting", false, null, null], ["t_3", "waiting", true, "debugger", null]]);
  assert.deepEqual(s.requests, []);
  assert.deepEqual(s.runs.map((r) => r.blocked), [null, "launch failed at pane: no window"]); // only the run whose card is in `blocked` gets the reason
  assert.equal(runs(null, "files").ok, false); assert.equal(runs("x", "files").ok, false);
});
test("musterEntry: a section per backend, the union for the views, the launch flags, a failure or a status with no JSON keeps the last runs, only Hermes answering starts nothing, nothing configured is null", () => {
  const sec = (b, code, body) => `@@${b} ${code}\n${body}\n`, files = JSON.stringify(fx("status/files.json")), hermes = JSON.stringify(fx("status/hermes.json"));
  assert.equal(musterEntry(""), null); assert.equal(musterView(null), null); assert.deepEqual(musterErrors(null), []);
  const both = musterEntry(sec("files", 0, `a warning line\n${files}`) + sec("hermes", 0, hermes) + "@@hermes-has bug\n");
  assert.deepEqual(musterView(both).backends, ["files", "hermes"]); assert.equal(musterView(both).runs.length, 3); assert.deepEqual(musterErrors(both), []);
  assert.deepEqual(musterView(both).has, []); // Home starts new work on files, and that one named neither flag
  const hOnly = musterEntry(sec("files", 2, "boom") + sec("hermes", 0, hermes)); // only Hermes answers: its runs show, Home starts nothing
  assert.equal(musterView(both).starts, true); assert.equal(musterView(hOnly).starts, false); assert.deepEqual(musterView(hOnly).has, []);
  assert.deepEqual(musterView(musterEntry(sec("files", 0, files) + "@@files-has bug\n@@files-has issue\n")).has, ["bug", "issue"]);
  const failed = musterEntry(sec("files", 2, "muster: /h/config.toml: unknown settings ['x']"), both); // no hermes section: its plugin is gone
  assert.deepEqual(musterView(failed).backends, ["files"]); assert.equal(musterView(failed).runs.length, 2);
  assert.deepEqual(musterErrors(failed), ["hand-off: /h/config.toml: unknown settings ['x']"]);
  const mute = musterEntry(sec("files", 0, "no JSON here"), both); // exit 0 with no JSON line keeps the last runs like a failure
  assert.equal(musterView(mute).runs.length, 2); assert.deepEqual(musterErrors(mute), ["hand-off: status printed no JSON"]);
  assert.equal(musterEntry(sec("hermes", 2, "invalid choice: 'muster'")), null); // a hermes that never answered here is silent
  assert.deepEqual(musterErrors(musterEntry(sec("hermes", 1, "boom"), both)), ["hand-off through Hermes: boom"]);
  const old = musterEntry(sec("files", 0, JSON.stringify(fx("status/unknown-api.json"))), both);
  assert.equal(musterView(old), null); assert.match(musterErrors(old)[0], /^hand-off: it speaks surface API 2/);
});
test("MUSTER_SCRIPT: runs against a stand-in engine, reads its status and the flags its launch help names; silent with none set up", () => {
  const dir = realpathSync(mkdtempSync(`${tmpdir()}/forge-muster-`)), env = { PATH: `${dir}/bin:/usr/bin:/bin`, HOME: dir, MUSTER_HOME: `${dir}/home`, HERMES_HOME: `${dir}/none` };
  try {
    mkdirSync(`${dir}/bin`); mkdirSync(`${dir}/home`);
    assert.equal(execFileSync("sh", ["-c", MUSTER_SCRIPT], { env, encoding: "utf8" }), ""); // no command, no settings file
    writeFileSync(`${dir}/bin/muster`, `#!/bin/sh\ncase "$1 $2" in "status --json") echo 'a warning'; echo '{"api": 1, "runs": [], "requests": []}';; "launch --help") echo 'usage: muster launch [--bug BUG] [--agent {claude}]';; *) exit 9;; esac\n`, { mode: 0o755 });
    assert.equal(execFileSync("sh", ["-c", MUSTER_SCRIPT], { env, encoding: "utf8" }), ""); // the command without its settings file
    writeFileSync(`${dir}/home/config.toml`, "");
    const v = musterView(musterEntry(execFileSync("sh", ["-c", MUSTER_SCRIPT], { env, encoding: "utf8" })));
    assert.deepEqual([v.backends, v.runs, v.has], [["files"], [], ["bug"]]);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
test("kindFor and musterCmd: Herdr's agent key as the engine's kind; the program per backend", () => {
  for (const [kind, v] of Object.entries(fx("agents.json").kinds)) assert.equal(kindFor(v.herdr_key), kind);
  assert.equal(kindFor("claude-alt"), null); assert.equal(kindFor("constructor"), null); assert.equal(kindFor(null), null);
  assert.deepEqual(musterCmd("files", ["status", "--json"]), ["muster", ["status", "--json"]]);
  assert.deepEqual(musterCmd("hermes", ["launch"]), ["hermes", ["muster", "launch"]]);
});
```
3. Add to `model.js`, after `pickAgent` (`model.js:89-93`):

```js
// --- the hand-off engine (muster). Surface API v1: `status --json` from each backend a machine has. Another API number is refused, never guessed at.
export const MUSTER_API = 1;
const BACKENDS = ["files", "hermes"]; // `muster` is always the files backend, `hermes muster` always the Hermes one. A machine can have both
// One exec per machine. Per configured backend: "@@<backend> <exit code>" then what `status --json` printed, then one "@@<backend>-has <flag>"
// line for each of --bug and --issue that its `launch --help` names (they arrive with phase 7). Nothing configured prints nothing.
// Configured: the command plus its settings file (files), the command plus the installed plugin's folder (hermes). Always exits 0.
export const MUSTER_SCRIPT = `one() { n=$1; shift; out=$("$@" status --json 2>&1); printf '@@%s %s\\n%s\\n' "$n" "$?" "$out"
  h=$("$@" launch --help 2>/dev/null); for f in bug issue; do case $h in *--$f*) printf '@@%s-has %s\\n' "$n" "$f";; esac; done; }
command -v muster >/dev/null 2>&1 && [ -f "\${MUSTER_HOME:-$HOME/.muster}/config.toml" ] && one files muster
command -v hermes >/dev/null 2>&1 && [ -d "\${HERMES_HOME:-$HOME/.hermes}/plugins/muster" ] && one hermes hermes muster
exit 0`;
// One backend's status as plain data, every run and request tagged with that backend. { ok: false, error }: this Forge cannot read it.
// lockedIn: only an explicit true counts, so a status that leaves the key out is never shown as shut in.
export function runs(status, backend) {
  if (!status || typeof status !== "object") return { ok: false, error: "status printed no JSON object" };
  if (status.api !== MUSTER_API) return { ok: false, error: `it speaks surface API ${status.api ?? "?"} and this Forge reads ${MUSTER_API}: update forge` };
  const str = (v) => (typeof v === "string" && v ? v : null), list = (v) => (Array.isArray(v) ? v : []);
  const why = new Map(list(status.blocked).filter((b) => b && str(b.card)).map((b) => [b.card, str(b.reason) ?? "blocked"])); // card -> why its launch or setup failed
  const rs = list(status.runs).filter((r) => r && str(r.card) && str(r.branch)).map((r) => ({
    backend, card: r.card, repo: str(r.repo), clone: str(r.clone), branch: r.branch, worktree: str(r.worktree), agent: str(r.agent),
    lockedIn: r.locked_in === true, role: str(r.role),
    state: String(r.state ?? "").split(":")[0], text: str(r.text) ?? "", step: str(r.step),
    tasks: r.tasks?.total > 0 ? { done: Number(r.tasks.done) || 0, total: Number(r.tasks.total) } : null,
    pr: str(r.pr), title: str(r.title), at: Number(r.updated_at) || 0, blocked: why.get(r.card) ?? null,
  })).filter((r) => r.state !== "archived"); // its card is gone: a branch that reuses the name is a new track
  const qs = list(status.requests).filter((q) => q && str(q.id) && str(q.ledger)).map((q) => ({
    backend, id: q.id, kind: q.kind, ledger: q.ledger, // ledger: the run's card. `card` is a permission's {command, why}, not an id
    questions: list(q.questions).map((x) => ({ text: String(x.text ?? ""), multi: !!x.multi, hints: list(x.options).map((o) => String(o?.description ?? "")) })),
    choices: list(q.choices), actions: q.actions ?? null, recommended: q.recommended ?? null, card: q.card ?? null, tool: q.tool?.name ?? null, note: q.note ?? null,
  }));
  return { ok: true, runs: rs, requests: qs };
}
// MUSTER_SCRIPT's stdout and the entry stored before, as the next entry { files?, hermes? }. null: no backend is configured here.
// Exit 0: the last line that opens with "{" is the status, and `has` lists the launch flags that backend named. A failure keeps that
// backend's last runs and adds `error` (stale beats empty); so does a code-0 section whose JSON does not parse. A hermes that fails and never answered here is left out: its plugin may be
// installed and switched off, and an engine that is not set up is silent.
export function musterEntry(out, prev = null) {
  const next = {}, has = {}, parts = (out ?? "").split(/^@@/m).slice(1).map((p) => p.split("\n").filter(Boolean));
  for (const [head] of parts) { const m = /^(files|hermes)-has (\w+)$/.exec(head); if (m) (has[m[1]] ??= []).push(m[2]); }
  for (const [head, ...body] of parts) {
    const [b, code] = head.split(" ");
    if (!BACKENDS.includes(b)) continue;
    const { error: _was, ...last } = prev?.[b] ?? { ok: false };
    if (code === "0") { try { next[b] = { ...runs(JSON.parse(body.reverse().find((l) => l.startsWith("{"))), b), has: has[b] ?? [] }; } catch { next[b] = { ...last, error: "status printed no JSON" }; } continue; }
    if (b === "hermes" && !prev?.hermes) continue;
    next[b] = { ...last, error: (body.pop() ?? `status exited ${code}`).replace(/^muster: /, "") };
  }
  return Object.keys(next).length ? next : null;
}
// What the views read: the runs and requests of every backend that answered, which did, and the launch flags of the files backend, the one
// Home starts new work on because that is where Home can answer. starts: it answers. A machine where only Hermes answers shows its runs
// read-only and starts nothing from Home. null: none answered.
export function musterView(entry) {
  const ok = BACKENDS.filter((b) => entry?.[b]?.ok);
  return ok.length ? { backends: ok, runs: ok.flatMap((b) => entry[b].runs), requests: ok.flatMap((b) => entry[b].requests), has: entry.files?.ok ? entry.files.has ?? [] : [], starts: entry.files?.ok === true } : null;
}
// Each configured backend whose last read failed, for the health indicator. A person reads these, so they name what failed, not the product.
export const musterErrors = (entry) => BACKENDS.filter((b) => entry?.[b]?.error).map((b) => `${b === "hermes" ? "hand-off through Hermes" : "hand-off"}: ${entry[b].error}`);
// A Herdr program key (knownAgents) as the kind `launch --agent` takes; null: the engine cannot start it (a custom key such as claude-alt).
const KINDS = { claude: "claude", codex: "codex", pi: "pi", omp: "omp" };
export const kindFor = (key) => (Object.hasOwn(KINDS, key) ? KINDS[key] : null);
// The program and arguments of an engine subcommand on a run's own backend.
export const musterCmd = (backend, args) => (backend === "hermes" ? ["hermes", ["muster", ...args]] : ["muster", args]);
```

**Verify:** `grep -q "export function musterEntry" herdr/mods/forge/model.js && node --test herdr/mods/forge/model.test.js`

## Task 2
**Join runs to tracks: group, reason, chip, rows**
**Exists because:** without the join a handed-off run is invisible on Home, and a run that waits on the human stays under "In progress".
**Model:** sonnet
**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`
**Interfaces:** Consumes Task 1's runs and requests. `tracks(input)` gains optional `input.runs`, `input.requests`, `input.root`, `input.nwo`. Each track gains `run` (or null) and `requests` (an array). `homeGroups` gains optional `muster`: a map from machine key (`on ?? ""`) to `{ runs, requests }`. A `homeRow` row for a run carries `requests`. Produces `runFor` and `runLine` for Tasks 4 and 6.

**The join, exactly.** A run belongs to a track when `run.branch === track.branch` and the repo is the same: `run.clone === root`, else, when no run on that branch has that clone, `run.repo` equals the entry's `nwo` ignoring case. Among several such runs (a re-launch leaves the older one listed) the newest `at` wins. `run.worktree` is never compared with `track.path`: a host may put the checkout anywhere. A request belongs to a run when `request.ledger === run.card` and both have the same `backend`. The newest run of a repo and branch that no track shows becomes a row with `path: null`, so its requests still show. An issue run on `muster/<n>` joins like any other.

**The label, exactly.** A run's line starts with `handed off` when `lockedIn` is true, else with `not locked in` (a run of the old builder). A row with no run gains no word. Then `blocked: <reason>` when the engine blocked the run's launch or setup, then `task n of m`, then the step (else the role) while nothing waits on the human and nothing is blocked, then the engine's state text, then `reviewed: <choice>` when a request carries a recommendation.

**Steps:**

1. Edit no existing assertion in `model.test.js`. Add `runFor, runLine` to its import. Add these failing tests. The last one passes already: it is the guard for the design's words, and every later task's Verify runs it.

```js
const RUN = { backend: "files", card: "t_1", repo: "Me/R", clone: "/r", branch: "feat/ring", worktree: "/elsewhere/ring", agent: "claude", lockedIn: true, role: null, state: "working", text: "Working · last activity 2 min ago", step: "coder", tasks: { done: 0, total: 4 }, pr: null, blocked: null, title: "Ring", at: 5 };
const ASK = { backend: "files", id: "a".repeat(16), kind: "question", ledger: "t_1", questions: [{ text: "Retry?", multi: false, hints: [] }], choices: [["Retry", "Skip"]], actions: null, recommended: null, card: null, tool: null, note: null };
test("runFor: same branch and the same clone, else the same GitHub name; the newest of several; the worktree path is not compared", () => {
  assert.equal(runFor([RUN], { root: "/r", nwo: null }, "feat/ring"), RUN);
  assert.equal(runFor([RUN], { root: "/other", nwo: "me/r" }, "feat/ring"), RUN);
  assert.equal(runFor([RUN], { root: "/other", nwo: "me/else" }, "feat/ring"), null);
  assert.equal(runFor([RUN], { root: "/r", nwo: "me/r" }, "feat/x"), null);
  assert.equal(runFor([{ ...RUN, card: "t_2", clone: "/other" }, RUN], { root: "/r", nwo: "me/r" }, "feat/ring"), RUN);
  assert.equal(runFor([{ ...RUN, card: "t_0", at: 1 }, RUN], { root: "/r", nwo: null }, "feat/ring"), RUN);
  assert.equal(runFor([{ ...RUN, branch: "muster/12" }], { root: "/r", nwo: null }, "muster/12").branch, "muster/12");
  assert.equal(runFor(undefined, { root: "/r", nwo: null }, "feat/ring"), null);
});
test("tracks with a run: a request or `waiting` needs you, a working run is in flight, the reason says handed off and the chip its state", () => {
  const tr = (over) => tracks(input({ root: "/r", nwo: "me/r", ...over })).find((t) => t.branch === "feat/ring");
  const fly = tr({ runs: [RUN] });
  assert.equal(fly.run.card, "t_1"); assert.deepEqual(fly.requests, []); assert.equal(fly.group, "flight"); assert.equal(chip(fly), "working");
  assert.equal(fly.reason, "handed off · task 2 of 2 · coder · Working · last activity 2 min ago"); // the PR checklist (1 of 2 ticked) leads
  assert.equal(tr({ runs: [{ ...RUN, state: "quiet" }], requests: [ASK] }).group, "needs");
  assert.deepEqual(tr({ runs: [RUN], requests: [{ ...ASK, backend: "hermes" }] }).requests, []); // the same card id on the other backend is another run's
  assert.equal(tr({ runs: [{ ...RUN, state: "waiting" }] }).group, "needs");
  assert.equal(tr({ runs: [{ ...RUN, blocked: "launch failed at pane: no window" }] }).group, "needs"); // a blocked launch needs you even while the state text says working
  assert.equal(tr({ runs: [{ ...RUN, state: "waiting" }], prs: [{ ...input().prs[0], state: "MERGED" }] }).group, "done");
  assert.equal(tr({ runs: [{ ...RUN, state: "turn" }] }).group, "hold");
});
test("runLine: handed off or not locked in, the task, the step or role, the engine's text, the recommendation", () => {
  const bare = { requests: [], progress: { done: 0, total: 0 } };
  assert.equal(runLine({ ...bare, run: RUN }).join(" · "), "handed off · task 1 of 4 · coder · Working · last activity 2 min ago");
  assert.equal(runLine({ ...bare, run: { ...RUN, role: "debugger", step: null, tasks: null } }).join(" · "), "handed off · debugger · Working · last activity 2 min ago");
  assert.equal(runLine({ ...bare, run: { ...RUN, state: "waiting", text: "🟡 Your decision: question · since 14:02", tasks: { done: 2, total: 5 } } }).join(" · "), "handed off · task 3 of 5 · 🟡 Your decision: question · since 14:02");
  assert.equal(runLine({ ...bare, run: { ...RUN, tasks: null, blocked: "launch failed at pane: no window" } }).join(" · "), "handed off · blocked: launch failed at pane: no window · Working · last activity 2 min ago"); // blocked follows the first segment and the step is dropped
  assert.equal(runLine({ ...bare, run: { ...RUN, lockedIn: false, step: null, tasks: null, state: "waiting", text: "🟡 Your decision: PR #214 · since 14:02" }, requests: [{ ...ASK, kind: "build", recommended: "merge" }] }).join(" · "), "not locked in · 🟡 Your decision: PR #214 · since 14:02 · reviewed: merge");
});
test("no engine: tracks, homeGroups and homeRow give the same result with runs absent, null or empty", () => {
  const plain = tracks(input()).map(({ run, requests, ...t }) => t);
  for (const over of [{ runs: null }, { runs: [], requests: [] }]) assert.deepEqual(tracks(input(over)).map(({ run, requests, ...t }) => t), plain);
  const repos = [{ root: "/r", on: null, nwo: "me/r", tracks: tracks(input()), drafts: [] }];
  assert.deepEqual(homeGroups({ repos, muster: {}, now: 1e12 }), homeGroups({ repos, now: 1e12 }));
  for (const g of homeGroups({ repos })) for (const it of g.items) assert.equal("requests" in homeRow(g.key, it), false);
});
test("homeGroups and homeRow with runs: a run no track shows is a row of its own, an older run on a shown branch is not; its draft is hidden", () => {
  const repos = [{ root: "/r", on: null, nwo: "me/r", tracks: tracks(input({ root: "/r", nwo: "me/r", runs: [RUN] })), drafts: [{ slug: "ring", design: "docs/decisions/2026-11-01-ring.md", plan: null }] }];
  const stray = { ...RUN, card: "t_9", repo: "me/far", clone: "/far", branch: "fix/far", state: "waiting", text: "Your decision: question", tasks: null, step: null, title: "Far" };
  const g = homeGroups({ repos, muster: { "": { runs: [{ ...RUN, card: "t_0", at: 1 }, RUN, stray, { ...stray, card: "t_7", at: 1 }, { ...stray, card: "t_8", branch: "fix/gone", state: "finished" }], requests: [{ ...ASK, ledger: "t_9" }] } } });
  const needs = g.find((x) => x.key === "needs").items, flight = g.find((x) => x.key === "flight").items;
  assert.deepEqual(needs.map((i) => [i.path, i.run.card, i.repo, i.root]), [[null, "t_9", "far", null]]);
  assert.deepEqual(flight.filter((i) => i.run || i.draft).map((i) => i.run?.card), ["t_1"]); assert.equal(flight[0].run.card, "t_1");
  const row = homeRow("needs", needs[0], 1e12);
  assert.deepEqual([row.key, row.tone, row.icon, row.title, row.meta, row.requests.length], ["run::t_9", "blocked", "circle-help", "Far", "far · handed off · Your decision: question", 1]);
  const fl = homeRow("flight", flight[0], 1e12);
  assert.deepEqual([fl.tone, fl.meta], ["working", "r · handed off · task 2 of 2 · coder · Working · last activity 2 min ago"]);
});
test("words a person reads: the mod never says ad hoc, supervised, walled, sandboxed or grade", () => {
  for (const f of ["model.js", "main.js", "ui.js"]) assert.doesNotMatch(readFileSync(new URL(`./${f}`, import.meta.url), "utf8"), /\b(ad[ -]hoc|supervised|walled|sandboxed|grades?)\b/i, f);
});
```
2. In `model.js`, add above `group` (`model.js:54`):

```js
const RUN_FLIGHT = new Set(["working", "quiet", "launched", "received", "reviewing", "review", "revision"]); // engine states that mean work is going on. `waiting` needs the human. turn, ended, reviewed, finished decide nothing here
const sameRepo = (a, b) => !!a && !!b && a.toLowerCase() === b.toLowerCase();
const asks = (requests, run) => (requests ?? []).filter((q) => q.ledger === run.card && q.backend === run.backend);
// The engine's run of a track: the newest run on the same branch in the same repo (the run's clone is this checkout, else its GitHub name is this repo's).
// Neither side stores the other's ids (merge design, point 3). ponytail: two clones of one repo that each hold the branch both claim a run whose clone is neither.
export function runFor(list, { root, nwo }, branch) {
  const same = (list ?? []).filter((r) => r.branch === branch).sort((a, b) => b.at - a.at); // a re-launch leaves the older run listed
  return same.find((r) => r.clone === root) ?? same.find((r) => sameRepo(r.repo, nwo)) ?? null;
}
// What a row says about a run, as the segments of one line, in the merge design's words (point 7): "handed off", or "not locked in" for a run
// of the old builder; blocked: the engine's reason when the launch or setup failed; task n of m (the PR checklist first, else the pipeline's
// count); the step or role while nothing waits on the human and nothing is blocked; the engine's own state text; then the coordinator's recommendation.
export function runLine(t) {
  const r = t.run, p = t.progress?.total ? t.progress : r.tasks, ask = t.requests?.length || r.state === "waiting";
  const rec = (t.requests ?? []).find((q) => q.recommended)?.recommended;
  return [r.lockedIn ? "handed off" : "not locked in", r.blocked ? `blocked: ${r.blocked}` : null, p?.total ? `task ${Math.min(p.done + 1, p.total)} of ${p.total}` : null,
    ask || r.blocked ? null : r.step ?? r.role, r.text, rec ? `reviewed: ${rec}` : null].filter(Boolean);
}
```
3. Replace `group` (`model.js:54-61`) with:

```js
function group(t) {
  const st = t.agents.map((a) => a.status), merged = t.pr?.state === "MERGED";
  if (st.includes("blocked")) return "needs";
  if (!merged && (t.requests?.length || t.run?.state === "waiting" || t.run?.blocked)) return "needs"; // handed off: an open request on the run's card, its own "your decision" state, or a launch the engine blocked
  if (t.pr?.state === "OPEN" && !t.pr.isDraft) return "needs";
  if (st.includes("working")) return "flight";
  if (merged) return "done";
  return RUN_FLIGHT.has(t.run?.state) ? "flight" : "hold";
}
```
4. `reason` (`model.js:65`): add as its first line `if (t.run) return runLine(t).join(" · ");`. `chip` (`model.js:76`): put the run before the last fallback, `… : t.merged ? "merged" : t.run ? t.run.state : a?.status ?? "no agent"`. The chip is a one-word pill, so it shows the run's `state`. The reason shows its `text`.
5. `tracks` (`model.js:106-124`): add `run: w.branch ? runFor(input.runs, { root: input.root, nwo: input.nwo }, w.branch) : null,` to the track literal. Before the `t.group = group(t)` line (`model.js:124`) add `t.requests = t.run ? asks(input.requests, t.run) : [];`. Keep the order `group`, `progress`, `reason`: `reason` reads `t.progress`.
6. `homeGroups` (`model.js:210`): add `muster = {}` to the parameters. In the drafts loop (`model.js:222`) skip a draft whose slug the track of a live run carries: `if (r.tracks.some((t) => t.run && t.run.state !== "finished" && t.slug === d.slug)) continue;`. Right after a hand-off the main checkout's draft file is removed by `clearCarried`, and the draft leaves at the next git read (ponytail: up to a minute, or at once on `r`). After the repos loop add:

```js
  const spot = (m, run) => `${m}\n${(run.repo ?? run.clone ?? "").toLowerCase()}\n${run.branch}`;
  const shown = new Set(repos.flatMap((r) => r.tracks.filter((t) => t.run).map((t) => spot(r.on ?? "", t.run))));
  for (const [m, st] of Object.entries(muster ?? {})) for (const run of [...(st?.runs ?? [])].sort((a, b) => b.at - a.at)) { // newest first
    if (shown.has(spot(m, run)) || run.state === "finished") continue; // a track or a newer run already shows this branch. Finished with no worktree: Done comes from gh
    shown.add(spot(m, run));
    const at = repos.find((r) => (r.on ?? "") === m && (r.root === run.clone || sameRepo(r.nwo, run.repo)));
    const t = { path: null, branch: run.branch, slug: run.branch.replace(/^[^/]+\//, ""), design: null, plan: null, pr: null, agents: [], issues: [], at: run.at, ahead: null, merged: false,
      run, requests: asks(st.requests, run), progress: { done: 0, total: 0 }, repo: (run.repo ?? at?.root ?? "").split("/").pop(), root: at?.root ?? null, on: m || null };
    t.group = group(t);
    items[t.group === "hold" ? "flight" : t.group].push(t);
  }
```
7. `homeRow` (`model.js:267-269`): after the `if (lane === "done")` line add:

```js
  if (it.run) {
    const ask = it.requests?.length || it.run.state === "waiting" || it.run.blocked, busy = RUN_FLIGHT.has(it.run.state);
    return { key: it.path ? key : `run:${it.on ?? ""}:${it.run.card}`, lane, dense: false, tone: ask ? "blocked" : busy ? "working" : "idle", icon: ask ? "circle-help" : busy ? "loader" : "circle",
      ref: null, title: it.pr?.title ?? it.run.title ?? title, meta: meta(...runLine(it)), url: url ?? it.run.pr, requests: it.requests ?? [] };
  }
```
   A request on a Hermes run is drawn read-only (Task 4): its block is the caption plus the chat line.

**Verify:** `grep -q "export function runFor" herdr/mods/forge/model.js && node --test herdr/mods/forge/model.test.js`

## Task 3
**Load both backends per machine and show a configured one that fails**
**Exists because:** Tasks 1 and 2 are dead code until `main.js` runs the script and hands the result to the model.
**Model:** sonnet
**Files:** `herdr/mods/forge/main.js`
**Interfaces:** Consumes `MUSTER_SCRIPT`, `musterEntry`, `musterView`, `musterErrors` (Task 1) and the new `tracks` and `homeGroups` inputs (Task 2). Produces for Tasks 4 to 6: `shared("forge.muster.<machine>")` holding `{ at, files?, hermes? }`, `this.musterOf(on)` (Task 1's `musterView` of that entry) and `this.loadMuster(on, cx, force = false)`.

**Steps:**

1. `[UNVERIFIED]` Two things about the engine's output were not seen. Run each command where it is installed, before writing code. First, `muster status --json` and `hermes muster status --json` each print the status as one line. `musterEntry` reads the last line that opens with `{`, so other lines around it are fine. If the status spans lines, stop and report it to phase 2. Second, `muster launch --help` and `hermes muster launch --help` each exit 0, print the launch flags and change nothing. If the Hermes one does not, say so in the commit: the flag lines are then missing for that backend and nothing else changes.
2. `main.js` has no unit test. This task's proof is the model suite, the mod check, and items 1, 9 and 10 of "Live run". Add no fake test.
3. Add `MUSTER_SCRIPT, musterEntry, musterView, musterErrors` to the `./model.js` import (`main.js:8`). Add beside `AGENTS` (`main.js:42`): `const MUSTER = "forge.muster."; // shared.json, per machine ("" = this computer): { at, files?, hermes? } (model.js musterEntry)`.
4. Add next to `loadAgents` (`main.js:369`):

```js
  // One status read per machine per GH_TTL for every forge view (the cachedGh rule). The script always exits 0, so a rejected exec,
  // a timeout or any other code is "unknown" and changes nothing. No section at all: no engine here, and a stored entry is cleared.
  async loadMuster(on, cx, force = false) {
    const k = MUSTER + (on ?? ""), hit = shared(k), now = Date.now();
    if (hit && !force && !this.force && now - hit.at < GH_TTL - 1000) return;
    const r = await exec("sh", ["-c", MUSTER_SCRIPT], { on, timeout: 60000 }).catch(() => null);
    if (r?.code !== 0) return;
    const next = musterEntry(r.stdout, hit);
    if (next) setShared(k, { ...next, at: now }); else if (hit) setShared(k, null); else return;
    cx.notify();
  }
  musterOf(on) { return musterView(shared(MUSTER + (on ?? ""))); }
```
5. Call it. In `refreshHome`'s per-machine loop (`main.js:280`), after `await this.loadAgents(m, cx);`, add `await this.loadMuster(m, cx);`. In `refresh`, after `await this.loadAgents(on, cx);` (`main.js:182`), add `await this.loadMuster(on, cx);`. There is no folder watch: a new request shows at the next 60-second refresh, or at once on Home's `r`.
6. Feed the model. `homeModel` (`main.js:316-322`): with `const mu = this.musterOf(on)`, pass `runs: mu?.runs, requests: mu?.requests, root, nwo: data.nwo` into `tracks(...)`. Give `homeGroups` a `muster` map: `Object.fromEntries([...new Set(this.repos.map((r) => r.on ?? ""))].map((m) => [m, this.musterOf(m || null)]).filter(([, v]) => v))`. `live()` (`main.js:333-335`): the same four inputs with `this.on`, `this.root`, `this.data.nwo`.
7. Health indicator. Keep `errs` in `homeView` (`main.js:498`) for git and gh exactly as today. Beside it return the hand-off lines, once per distinct machine key, as `musterErrs`:

```js
    const musterErrs = [...new Set(this.repos.map((r) => r.on ?? ""))].flatMap((m) => musterErrors(shared(MUSTER + m)).map((e) => (m ? `${e} @ ${m}` : e)));
```
   The indicator (`main.js:558-560`) draws `errs` and `musterErrs` together. `syncBadge` (`main.js:471-476`) and `renderHome`'s badge guard keep reading `errs` only, so a hand-off error never freezes the dock badge. A machine with no entry adds nothing. The lines read `hand-off: <the engine's message>`.
8. Update the header comment (`main.js:2-3`). Replace the "Stored state: …" sentence that ends line 2 with: "Stored state: only the shared gh cache, each machine's agent list and each machine's last hand-off status (shared()); everything else is derived". Line 3 ("// from git worktrees, the docs on each branch, gh PRs/issues and the host's agents.") is unchanged.

**Verify:** `grep -q "async loadMuster" herdr/mods/forge/main.js && node --test herdr/mods/forge/model.test.js && herdr-app check herdr/mods/forge`

## Task 4
**Needs-you request rows: choices, a typed note, answer, a confirm before Merge, read-only on Hermes**
**Exists because:** without it Home shows that a run waits but the human must leave Home to answer, and a Merge could run from one stray click.
**Model:** sonnet
**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/ui.js`, `herdr/mods/forge/main.js`
**Interfaces:** Consumes row `requests` (Task 2), `loadMuster` (Task 3), `musterCmd` (Task 1). Produces `answerArgv(req, input)`, `isMerge(req, j)`, the kit's `Field(state)`, and `this.initAsk()`, `this.toggleAsk(key, reqs, on, cx)`, `this.requestBlock(q, on)`, `this.askSaid()` for Task 6.

**Steps:**

1. `[UNVERIFIED]` Three things about the app were not seen live. Check each as soon as the first block draws (step 7), before the rest builds on it. First, `TextView.markdown` inside a height-capped box in a scrolling list. Today it is only used as a full pane (`main.js:709`). If it does not clip, show the first 6 lines of the text in a plain `div`. Second, the chord spelling `escape` in `e.keystroke`. Use the spelling the app reports. Third, whether an `Input` that stops being drawn fires `blur`. `sendAnswer` resets `typing` either way.
2. Add `answerArgv, isMerge` to the test import. Add this failing test:

```js
test("answerArgv: the exact `decisions answer` arguments per kind", () => {
  const id = "a".repeat(16), base = ["decisions", "answer", id], perm = { id, kind: "permission", questions: [] };
  const q = (n) => ({ id, kind: "question", questions: Array.from({ length: n }, () => ({ text: "?", multi: false })), choices: [] });
  assert.deepEqual(answerArgv(perm, { allow: true }).argv, [...base, "--allow"]);
  assert.deepEqual(answerArgv(perm, { deny: true, message: " no " }).argv, [...base, "--deny", "--message=no"]);
  assert.deepEqual(answerArgv(perm, { deny: true }).argv, [...base, "--deny"]);
  assert.deepEqual(answerArgv(q(1), { picks: ["Retry"] }).argv, [...base, "--choice=Retry"]);
  assert.deepEqual(answerArgv(q(2), { picks: ["A", ["B", "C"]] }).argv, [...base, "--choice=A", '--choice=["B","C"]']);
  assert.deepEqual(answerArgv(q(1), { text: " -v first " }).argv, [...base, "--text=-v first"]);
  assert.match(answerArgv(q(2), { text: "x" }).error, /one question/); assert.match(answerArgv(q(2), { picks: ["A"] }).error, /each of the 2/);
  const sparse = []; sparse[1] = "B"; assert.match(answerArgv(q(2), { picks: sparse }).error, /each of the 2/);
  assert.match(answerArgv(q(1), { picks: [[]] }).error, /Pick/); assert.match(answerArgv(q(1), { text: "  " }).error, /Type/);
  assert.equal(isMerge({ kind: "build", actions: ["merge", "send-back", "nothing"] }, 0), true);
  assert.equal(isMerge({ kind: "build", actions: ["send-back", "merge", "nothing"] }, 0), false);
  assert.equal(isMerge({ kind: "question", actions: null }, 0), false);
});
```
3. Add to `model.js` after `musterCmd`:

```js
// The arguments of one answer (engine/muster/inbox.py answer): a permission takes --allow or --deny [--message]; any other kind takes --choice once per
// listed question, in order (a multi-select's value is a JSON array of labels), or --text when it lists one question. `=` keeps a value that starts with "-".
// input: { allow } | { deny, message? } | { text } | { picks: [label | [labels]] }. Returns { argv } or { error }: the words the row shows.
export function answerArgv(req, input) {
  const base = ["decisions", "answer", req.id], n = req.questions.length;
  if (req.kind === "permission") {
    if (input.allow) return { argv: [...base, "--allow"] };
    return input.deny ? { argv: [...base, "--deny", ...(input.message?.trim() ? [`--message=${input.message.trim()}`] : [])] } : { error: "Allow or deny." };
  }
  if (input.text != null) {
    if (!input.text.trim()) return { error: "Type a note first." };
    return n === 1 ? { argv: [...base, `--text=${input.text.trim()}`] } : { error: "A typed note answers one question; this request has several. Pick a choice for each." };
  }
  const picks = Array.from({ length: n }, (_, i) => (input.picks ?? [])[i]); // a sparse array has holes: they read as unpicked
  if (picks.some((p) => p == null || (Array.isArray(p) && !p.length))) return { error: n === 1 ? "Pick a choice." : `Pick a choice for each of the ${n} questions.` };
  return { argv: [...base, ...picks.map((p) => `--choice=${Array.isArray(p) ? JSON.stringify(p) : p}`)] };
}
// Merge is the one answer that cannot be taken back: Home asks before it runs.
export const isMerge = (req, j) => req.kind === "build" && req.actions?.[j] === "merge";
```
4. Kit piece. Add to `ui.js`, importing `Input` from `gpui-base` beside `h_flex` (`ui.js:5`). It is the frame `main.js:592` and `main.js:860` draw inline today:

```js
/** The frame around an Input: the kit's text field. */
export function Field(state, { h = 28 } = {}) {
  const k = tokens();
  return div().h(h).px(8).flex().flex_1().min_w(0).items_center().rounded(RADIUS.md).border_1().border_color(k.input).bg(k.canvas)
    .on_mouse_down("left", (_e, cx) => cx.stop_propagation()).child(Input.new(state).h_full().w_full().text_size(TEXT.sm));
}
```
5. State and sending. Add the imports `Field` (from `./ui.js`) and `answerArgv, isMerge, musterCmd` (from `./model.js`). Call `this.initAsk()` in Home's `init` branch (`main.js:59-61`) and in `initDetail` (`main.js:612`). An `InputState` may only be made in `init` or an event handler (`InputState` in `gpui-kit.d.ts`, near line 21382), so a request's note field is made when its block opens. `focus`, `blur` and `submit` are `InputState` events (`InputState` in `gpui-kit.d.ts`, near line 21405). A note field exists only for a files-backend request that takes typed text: a permission (the reason for a deny) or a request with one listed question.

```js
  initAsk() { this.ask = { open: null, on: null, notes: {}, picks: {}, busy: null, said: null, confirm: null, typing: false }; }
  // Opens or closes the request blocks under `key` (a Home row's key, or "rail" in a track pane).
  toggleAsk(key, reqs, on, cx) {
    const open = this.ask.open === key;
    for (const s of Object.values(this.ask.notes)) s.release();
    Object.assign(this.ask, { open: open ? null : key, on, notes: {}, picks: {}, said: null, confirm: null, typing: false });
    if (!open) for (const q of reqs) if (q.backend === "files" && (q.kind === "permission" || q.questions.length === 1)) {
      const s = this.ask.notes[q.id] = InputState.new({ placeholder: q.kind === "permission" ? "reason, if you deny" : q.kind === "question" ? "or type an answer" : "or type what to change: it is sent back" });
      s.on("focus", () => { this.ask.typing = true; }); s.on("blur", () => { this.ask.typing = false; });
      s.on("submit", (_e, cx) => { if (q.kind !== "permission") cx.spawn((cx) => this.sendAnswer(q, on, { text: s.value() }, cx)); });
    }
    cx.notify();
  }
  // Runs one answer on the files backend (no button is drawn for a hermes request). What the engine printed stays under the row while its
  // block is open: after a success, a failed merge or "already answered or ended" the request itself is gone from the next status.
  async sendAnswer(q, on, input, cx) {
    const a = answerArgv(q, input), say = (text, bad) => { this.ask.said = { text, bad }; };
    if (a.error) { say(a.error, true); cx.notify(); return; }
    this.ask.busy = q.id; this.ask.confirm = null; cx.notify();
    try {
      const [cmd, args] = musterCmd("files", a.argv), r = await exec(cmd, args, { on, timeout: 120000 }); // a Merge runs `gh pr merge` inside this call
      say([r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the answer command exited ${r.code}`, r.code !== 0);
    } catch (e) { say(`The answer could not be sent: ${e?.message ?? e}`, true); }
    finally { this.ask.busy = null; this.ask.typing = false; this.keys?.focus(); await this.loadMuster(on, cx, true); cx.notify(); } // the focused note field may vanish with the answered request without a blur: give the keys back
  }
  // The last answer's line, drawn under the open blocks: in tokens().blocked when `bad`, else muted. null: nothing was sent yet.
  askSaid() { const s = this.ask.said, k = tokens(); return s ? div().pl(32).py(2).text_size(TEXT.sm).text_color(s.bad ? k.blocked : k.mutedFg).child(s.text) : null; }
```
6. `requestBlock(q, on)` returns one element, built from the kit (`Button` size `sm`, `Field`, `Mono`, `Spinner`, `tokens`):
   - A caption: `{ question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back" }[q.kind]`, plus `q.tool` for a permission. `q.note` is one muted line when present.
   - When `q.backend === "hermes"`: the caption, the question texts, and one muted line, "Answer in your chat channel. A question or a permission prompt can also be answered in the agent's tab." No button and no field.
   - Permission: `Mono(q.card?.command)` and `q.card?.why`. Buttons **Allow** (`{ allow: true }`) and **Deny** (`{ deny: true, message: this.ask.notes[q.id]?.value() }`), then the note field.
   - Any other kind, per listed question `i`: ``TextView.markdown(`rq-${q.id}-${i}`, q.questions[i].text)`` inside `div().max_h(180).overflow_hidden()`, then a wrapping `h_flex` with one `Button` per label in `q.choices[i]`, tooltip `q.questions[i].hints[j]` when not empty. Variant `default` for the recommended one (`q.recommended && q.actions?.[j] === q.recommended`), else `outline`.
   - One question and not `multi`: a click on choice `j` calls `sendAnswer(q, on, { picks: [label] }, cx)`. When `isMerge(q, j)`, the click instead sets `this.ask.confirm = q.id`. While that is set the block shows, in place of the choices, the line "Merge now, as it stands? Nothing is deployed.", a `Button` of variant `destructive` with the choice's label that sends, and a ghost **Cancel** that clears `this.ask.confirm`. Under the choices: the note field and a **Send note** button calling `sendAnswer(q, on, { text: note.value() }, cx)`.
   - Several questions, or `multi`: a click on a choice does `(this.ask.picks[q.id] ??= [])[i] = label`, or, for a `multi` question, toggles the label in the array `((this.ask.picks[q.id] ??= [])[i] ??= [])`. A picked button is variant `secondary`. One **Answer** button sends `{ picks: this.ask.picks[q.id] }`.
   - The note field is `Field(this.ask.notes[q.id])`, drawn only when that state exists.
   - While `this.ask.busy === q.id`: a `Spinner` and "Sending…" in place of the buttons.
7. Home rows. In `homeView`'s row map (`main.js:488`), build `const row = homeRow(g.key, it, now)` first and put `on: it.on ?? null` on every row. A row with `it.run` never runs `this.next()`: that would start a second agent in the engine's worktree. For a run row, build the Open tab action: when `lead(it)` is an agent, `{ label: "Open tab", go: () => run("agent.focus", { terminal: lead(it).address }) }`; else, when a pane on that machine's spaces has `cwd === it.run.worktree` (found as `openTrack` finds it: `this.spaceAt(it.run.worktree, it.on)`, then `panes()`), `{ label: "Open tab", go: () => run("pane.focus", { pane }) }` (`pane.focus {pane | terminal}` is documented at `~/.config/herdr-app/AGENTS.md:598`); else no Open tab (null). A stray run row (`path` null) uses the same rule. With `row.requests?.length`, `act` is `{ label: "Answer", go: (cx) => this.toggleAsk(row.key, row.requests, it.on ?? null, cx) }` and `tab` is the Open tab action. With none, `act` is the Open tab action (null when there is none) and `tab` is null. In `rowEl` (`main.js:514-517`) draw `r.tab` as a second ghost `Button` and give the Answer button `iconRight: "chevron-down"`. In the lane loop (`main.js:545`), after `kids.push(rowEl(r))`, when `this.ask.open === r.key`, push `this.requestBlock(q, r.on)` for each of `r.requests ?? []`, indented with `pl(32)`, then `this.askSaid()` when it is not null, even when the row's requests are gone.
8. Keys. In `homeKey` after the menu guard (`main.js:451`) add `if (this.ask.typing) return false;` and `if (this.ask.open && e.keystroke === "escape") { this.toggleAsk(this.ask.open, [], this.ask.on, cx); this.keys.focus(); return true; }`. Enter already runs the row's action (`main.js:460`), which now opens or closes the block.
9. Dock badge. No code. The badge is the Needs-you row count (`main.js:473`). It counts rows, not requests.

**Verify:** `grep -q "requestBlock(q" herdr/mods/forge/main.js && node --test herdr/mods/forge/model.test.js && herdr-app check herdr/mods/forge`

## Task 5
**Start work asks the one question and hands off through the engine**
**Exists because:** without it work can be handed off only from a shell or a chat, and Home would make a second worktree beside the one the engine makes.
**Model:** sonnet
**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/ui.js`, `herdr/mods/forge/main.js`
**Interfaces:** Consumes `musterOf`, `loadMuster` (Task 3), `kindFor`, `musterCmd` and the view's `has` (Task 1), `Field` (Task 4), `muster launch --agent` (A1), the launch JSON's worktree (`worktree`, else `launch.path`) and its `plan` and `design` keys (phase 2: clone-relative paths, present only for what the engine carried to the branch), and the dev-loop line `build-with: together|handed-off` (phase 3). Produces `canHandOff`, `HAND_OVER`, `WAYS`, `buildWith`, `startsFrom`, `docFor`, `handOffGap`, `handOffArgv`, the kit's `Radio`, and `this.handOff(cx, opts)`, `this.wayNow(agent)`, `this.startAgent()` for Task 6. No shared key is added.

**The dialog, exactly.** The question and its block are drawn only when "Hand it off" can be offered: the files backend answers on that machine (`this.musterOf(on)?.starts`) and the kind of the agent the Start button names is in `ROLE_KINDS`. Otherwise nothing is drawn, not a greyed choice, and Start is as it is today. Under "Hand it off" sits "What it starts from" with one choice per row: an approved design (a file field), a plan (a file field), and on From scratch also this brief and a test command (a command field) and, when that machine's launch help names `--bug`, this brief as a bug report. The answer picked first is the repo's `build-with:` line, else "Work on it together". A click on a start also picks "Hand it off". When the picked start has nothing usable the block says why in one muted line, and Start refuses with the same line.

**The four launches.** Home adds `--agent <kind>` to each, and `--issue <n>` for a start from an issue when that machine's launch help names `--issue`.

| What it starts from | Arguments after `launch --cwd <root> --branch <branch> --title=<title>` |
|---|---|
| An approved design | `--design docs/decisions/<file>.md` |
| A plan | `--plan docs/plans/<file>.md` |
| This brief, and a test command | `--brief <brief file> --role coder --verify=<command>` |
| This brief, as a bug report | `--bug <brief file>` |

**The brief file.** For the last two rows Home writes the title, a blank line and the Brief field's text to a file and passes its absolute path. On this computer the file is `~/.config/herdr-app/data/forge-briefs/<ms>.md`, written with `mkdir` and `writeFile` as `save()` writes its merge files (`main.js:659-661`). On a connected machine `writeTextFile` cannot reach, so one `sh` call through `exec(…, { on })` writes `${TMPDIR:-/tmp}/forge-briefs/<ms>.md` there and prints the path. The engine keeps its own copy, so Home removes the file when the launch is back, whatever its result. A handed-off brief never carries the "Also open a GitHub issue" line: a role cannot reach GitHub.

**Steps:**

1. `[UNVERIFIED]` These things were not seen. Check the first before writing code. Check each of the next three as soon as the code it names runs, before the rest builds on it.
   - Which kinds have roles. Run `grep -n 'only for now' engine/muster/adhoc.py`; it names the kinds that have roles. `ROLE_KINDS` (step 3) is exactly those kinds.
   - A multi-line argument through `exec(…, { on })`. On a connected machine, call `writeBrief` once from a probe with a two-line text and `cat` the file. If the newline is lost, pass the text base64-encoded and decode it in the `sh` line.
   - That the terminal the engine's `herdr-core` host opens shows in `panes()` with `cwd` equal to the worktree when the launch returns (`engine/muster/hosts/herdr_core.py:169-187`). If it does not, `openTrack` already falls back to a tab.
   - That the question and its block fit the 720 px dialog (`main.js:15`) on From an issue with an issue picked. If the list above them is squeezed to nothing, draw "What it starts from" only while "Hand it off" is picked, and say so in the commit.
   - `--bug` and `--issue` do not exist before phase 7, and their behaviour here was read in phase 7's plan. Nothing can check them at build time: the bug choice is not drawn and `--issue` is not passed until the launch help names them. Live run item 12 proves both once phase 7 has merged.
2. Add `canHandOff, HAND_OVER, WAYS, buildWith, startsFrom, docFor, handOffGap, handOffArgv` to the test import. Add these failing tests:

```js
test("Start: when Hand it off is drawn, the question's words, the repo's preselected answer, what a hand-off starts from", () => {
  for (const kind of ["claude", "codex"]) assert.equal(canHandOff({ muster: true, kind }), true);
  for (const no of [{ muster: false, kind: "claude" }, { muster: true, kind: "pi" }, { muster: true, kind: null }]) assert.equal(canHandOff(no), false);
  assert.equal(HAND_OVER, "How do you want to hand this over?");
  assert.deepEqual(WAYS.map(([key, label]) => [key, label]), [["together", "Work on it together"], ["handed-off", "Hand it off"]]);
  assert.equal(buildWith("# dev loop\nrouting: on\nbuild-with: handed-off\n"), "handed-off"); assert.equal(buildWith("build-with: together"), "together");
  assert.equal(buildWith("build-with: handed-off please\n"), null); assert.equal(buildWith("build-with: walled\n"), null); assert.equal(buildWith(null), null);
  assert.deepEqual(startsFrom().map((c) => c.label), ["An approved design", "A plan"]); // From an issue: there is no brief to send
  assert.deepEqual(startsFrom({ scratch: true }).map((c) => c.key), ["design", "plan", "job"]);
  assert.deepEqual(startsFrom({ scratch: true, bug: true }).map((c) => c.label), ["An approved design", "A plan", "This brief, and a test command", "This brief, as a bug report"]);
  assert.deepEqual(startsFrom({ bug: true }).map((c) => c.key), ["design", "plan"]);
});
test("a hand-off's input and its launch arguments: one shape per start", () => {
  assert.equal(docFor("plan", " ./docs/plans/2026-11-29-x.md "), "docs/plans/2026-11-29-x.md"); assert.equal(docFor("design", "docs/decisions/x.md"), "docs/decisions/x.md");
  for (const [from, p] of [["design", "docs/plans/x.md"], ["plan", "README.md"], ["plan", "docs/plans/a/b.md"], ["design", null], ["job", "docs/plans/x.md"]]) assert.equal(docFor(from, p), null);
  assert.equal(handOffGap({ from: "design", file: "docs/decisions/x.md" }), null); assert.match(handOffGap({ from: "design", file: "" }), /write the design together first/);
  assert.match(handOffGap({ from: "plan", file: "docs/decisions/x.md" }), /^Name the plan/); assert.match(handOffGap({ from: "job", verify: " " }), /test command/);
  assert.equal(handOffGap({ from: "job", verify: "node --test" }), null); assert.equal(handOffGap({ from: "bug" }), null);
  const base = { root: "/r", branch: "feat/x", title: "X", kind: "claude" }, head = ["launch", "--cwd", "/r", "--branch", "feat/x", "--title=X"];
  assert.deepEqual(handOffArgv({ ...base, from: "design", file: "docs/decisions/x.md" }), [...head, "--design", "docs/decisions/x.md", "--agent", "claude"]);
  assert.deepEqual(handOffArgv({ ...base, from: "plan", file: "docs/plans/x.md", issue: 42 }), [...head, "--plan", "docs/plans/x.md", "--agent", "claude", "--issue", "42"]);
  assert.deepEqual(handOffArgv({ ...base, from: "job", file: "/tmp/b.md", verify: " node --test show/*.test.mjs " }), [...head, "--brief", "/tmp/b.md", "--role", "coder", "--verify=node --test show/*.test.mjs", "--agent", "claude"]);
  assert.deepEqual(handOffArgv({ ...base, from: "bug", file: "/tmp/b.md" }), [...head, "--bug", "/tmp/b.md", "--agent", "claude"]);
});
```
3. Add to `model.js` after `isMerge`:

```js
// Kinds that have locked-in roles today: the engine refuses --role, --plan and --design for any other (engine/muster/adhoc.py). A3 adds pi and omp.
const ROLE_KINDS = new Set(["claude", "codex"]);
// Whether "Hand it off" is drawn: an engine answers on that machine and the agent's kind has roles. False: Start is exactly as before.
export const canHandOff = ({ muster, kind }) => !!muster && ROLE_KINDS.has(kind);
// The one question every surface asks and its two answers, in the merge design's words (point 7): [key, label, what happens].
export const HAND_OVER = "How do you want to hand this over?";
export const WAYS = [["together", "Work on it together", "It works in a tab here and asks you as it goes."],
  ["handed-off", "Hand it off", "It works by itself, shut in with a copy of the code, and messages you when it has a question or the work is ready."]];
// The answer a repo preselects: the exact line `build-with: together|handed-off` of its dev-loop file (the setup skill writes it); null when absent.
export const buildWith = (text) => /^build-with: (together|handed-off)$/m.exec(text ?? "")?.[1] ?? null;
// What a hand-off starts from. The two that send the brief need the Brief field (From scratch). The bug report needs an engine whose launch takes --bug.
export function startsFrom({ scratch = false, bug = false } = {}) {
  return [["design", "An approved design"], ["plan", "A plan"], ...(scratch ? [["job", "This brief, and a test command"]] : []),
    ...(scratch && bug ? [["bug", "This brief, as a bug report"]] : [])].map(([key, label]) => ({ key, label }));
}
// A design or plan as the engine takes it: the path relative to the clone, under docs/decisions or docs/plans. null: not one.
export function docFor(from, path) {
  const p = (path ?? "").trim().replace(/^\.\//, ""), dir = { design: "decisions", plan: "plans" }[from];
  return dir && new RegExp(`^docs/${dir}/[^/]+\\.md$`).test(p) ? p : null;
}
// Why a hand-off cannot start yet, in the dialog's words; null: it can. A hand-off starts from something written.
export function handOffGap({ from, file, verify }) {
  if (from === "design" || from === "plan") return docFor(from, file) ? null : `Name ${from === "design" ? "the approved design (docs/decisions/….md)" : "the plan (docs/plans/….md)"}. With nothing written yet, write the design together first.`;
  return from === "job" && !(verify ?? "").trim() ? "Type the test command that must pass." : null;
}
// `launch` arguments of a hand-off (merge design, point 5), one shape per start. file: the design or plan relative to the clone, or the brief
// file's absolute path. `=` keeps a title or a test command that starts with "-". issue: its number, only when that engine's launch takes --issue.
export function handOffArgv({ root, branch, title, from, file, verify = "", kind, issue = null }) {
  const start = { design: ["--design", file], plan: ["--plan", file], job: ["--brief", file, "--role", "coder", `--verify=${verify.trim()}`], bug: ["--bug", file] }[from];
  return ["launch", "--cwd", root, "--branch", branch, `--title=${title}`, ...start, "--agent", kind, ...(issue ? ["--issue", String(issue)] : [])];
}
```
4. Kit piece. Add to `ui.js`. The dot is the one `main.js:836` draws inline:

```js
/** One option of a single choice: a dot and its label, `w` px wide when given. Add what follows it (a hint, a field) with .child(). */
export function Radio(id, { label, checked = false, w, onClick } = {}) {
  const k = tokens();
  const text = div().flex_none().text_size(TEXT.base).child(label);
  const el = h_flex().id(id).gap(8).items_center().min_w(0).cursor_pointer()
    .child(div().w(12).h(12).flex_none().rounded(6).border(1.5).border_color(checked ? k.ring : k.idle).bg(checked ? k.ring : "#00000000"))
    .child(w ? text.w(w) : text);
  return onClick ? el.on_click((e, cx) => onClick(e, cx)) : el;
}
```
5. State. `initStart` (`main.js:769-775`): add `this.wayPick = null; this.from = null; this.buildWith = null; this.draft = null; this.docsSet = false; this.bwFor = null; this.designDoc = InputState.new({ placeholder: "docs/decisions/….md" }); this.planDoc = InputState.new({ placeholder: "docs/plans/….md" }); this.verify = InputState.new({ placeholder: "the test command that must pass" }); for (const s of [this.designDoc, this.planDoc, this.verify]) s.on("change", (_e, cx) => { this.busy = null; cx.notify(); }); this.fillDocs();` (Task 6 then sets `this.draft` from props). Every change or click handler added in this task clears `this.busy`, so a stale refusal line goes away. In `refresh`, after `this.saveRepo(...)` (`main.js:176`), add `if (this.route() === "start") this.fillDocs();`. At the end of `refresh`, after `await this.loadMuster(on, cx);`, add `if (this.route() === "start") await this.loadBuildWith(root, on, cx);`. Add `kindFor, musterCmd, canHandOff, HAND_OVER, WAYS, buildWith, startsFrom, docFor, handOffGap, handOffArgv` to the model import and `Radio, Field` to the kit import, where not there yet. Change the comment at `main.js:366` to name `clearCarried` as the one exception to "never the panel's bookkeeping". Add these methods:

```js
  // The answer a repo preselects, read once per repo: .claude/dev-loop.md, else .claude/tally-dev-loop.md (the first that exists decides, as the routing hook).
  async loadBuildWith(root, on, cx) {
    if (this.bwFor === root) return; this.bwFor = root; this.buildWith = null;
    for (const f of ["dev-loop.md", "tally-dev-loop.md"]) { const t = await readTextFile(`${root}/.claude/${f}`, { on }).catch(() => null); if (t != null) { this.buildWith = buildWith(t); break; } }
    cx.notify();
  }
  // Each file field takes the repo's first draft of its kind, once; a draft plan makes "A plan" the start that is picked first.
  fillDocs() {
    const ds = this.data.drafts ?? [], design = ds.find((d) => d.design)?.design, plan = ds.find((d) => d.plan)?.plan;
    if (this.docsSet || !(design || plan)) return; this.docsSet = true;
    if (design) this.designDoc.set_value(design);
    if (plan) { this.planDoc.set_value(plan); this.from ??= "plan"; }
  }
  startAgent() { return pickAgent(this.agentList(this.on)) ?? CLAUDE; } // the agent the Start button names
  // The answer Start runs with `agent`. offer: "Hand it off" is drawn (the files backend answers on this machine and the agent's kind has roles).
  // key: the person's pick, else the repo's build-with line, else together; handed-off only while it is offered.
  // refused: the question was drawn for the Start button's agent with Hand it off picked (by the person or the repo's line), and another agent
  // whose kind has no roles was picked from the ▾.
  wayNow(agent = this.startAgent()) {
    const starts = this.musterOf(this.on)?.starts, want = this.wayPick ?? this.buildWith ?? "together";
    const offer = canHandOff({ muster: starts, kind: kindFor(agent.key) });
    return { offer, key: offer && want === "handed-off" ? "handed-off" : "together", refused: !offer && want === "handed-off" && canHandOff({ muster: starts, kind: kindFor(this.startAgent().key) }) };
  }
  // The starts the dialog draws now, and the one that is picked (the first when the pick is no longer drawn).
  fromNow() {
    const list = startsFrom({ scratch: this.mode === "scratch", bug: !!this.musterOf(this.on)?.has.includes("bug") });
    return { list, from: list.some((c) => c.key === this.from) ? this.from : list[0].key };
  }
  // What a hand-off from the dialog starts from, for handOff(): the file, or the brief's text, and `gap`: why it cannot start yet.
  handOffInput() {
    const { from } = this.fromNow(), typed = from === "design" ? this.designDoc.value() : from === "plan" ? this.planDoc.value() : null, verify = this.verify.value();
    const extra = this.brief.value().trim(), brief = from === "job" || from === "bug" ? `${this.title.value().trim()}${extra ? `\n\n${extra}` : ""}\n` : null;
    return { from, file: docFor(from, typed), verify, brief, gap: handOffGap({ from, file: typed, verify }) };
  }
  // A hand-off: the engine makes the worktree (through its host), the card and the pane, so Home makes none. Home writes the brief file when
  // the start sends one, opens the track pane on the worktree the launch names, and removes the drafts the launch carried to the branch.
  // It always runs on files, where Home can answer: with only Hermes answering, no hand-off is offered.
  async handOff(cx, { from, file = null, verify = "", brief = null, branch, title, issue = null, agent, draft = null }) {
    const m = this.musterOf(this.on), say = (s) => { this.busy = s; cx.notify(); };
    if (!m?.starts) return say("Nothing on this machine can take a hand-off now. Choose Work on it together.");
    let tmp = null;
    try {
      if (brief != null) file = tmp = await this.writeBrief(brief);
      say("Handing it off…");
      const [cmd, args] = musterCmd("files", handOffArgv({ root: this.root, branch, title, from, file, verify, kind: kindFor(agent.key), issue: issue && m.has.includes("issue") ? issue.number : null }));
      const r = await exec(cmd, args, { cwd: this.root, on: this.on, timeout: 600000 }); // it returns once the first role has its brief
      if (r.code !== 0) return say((r.stderr || r.stdout || "The hand-off failed.").trim().split("\n").pop().replace(/^muster launch: /, "")); // nothing is removed
      const run = JSON.parse(r.stdout.trim().split("\n").pop()), wt = run.worktree ?? run.launch?.path;
      const left = await this.clearCarried(run, draft);
      await this.loadMuster(this.on, cx, true);
      if (wt) this.openTrack(wt, branch);
      if (left) return say(left);
      this.dismiss();
    } finally { if (tmp) exec("rm", ["-f", tmp], { on: this.on }).catch(() => {}); } // the engine keeps its own copy of the brief
  }
  // After a hand-off the main checkout gives up what the launch carried to the branch (merge design, point 3): the launch JSON's `plan` and
  // `design` paths, each only when git does not track it (`git ls-files --error-unmatch` fails). The launch names a design that is already
  // committed on main too, and that file stays. Returns null, or the words to show when something stays behind. The one repo write Home makes itself.
  async clearCarried(run, draft) {
    const files = [run.plan, run.design].filter((f) => typeof f === "string" && f);
    const sh = 'for f; do git ls-files --error-unmatch -- "$f" >/dev/null 2>&1 || { rm -f -- "$f" && printf "%s\\n" "$f"; } || exit 1; done';
    const r = files.length ? await exec("sh", ["-c", sh, "sh", ...files], { cwd: this.root, on: this.on }).catch(() => null) : { code: 0, stdout: "" };
    if (r?.code !== 0) return `Handed off, but ${files.join(" and ")} could not be removed from the main checkout.`;
    const gone = (r.stdout ?? "").split("\n").filter(Boolean), kept = draft ? [draft.plan, draft.design].filter((f) => f && !gone.includes(f)) : [];
    return kept.length ? `Handed off. ${kept.join(" and ")} stayed in the main checkout.` : null;
  }
  // The brief as a file on the machine the engine runs on, by absolute path. This computer: under the app's data folder, as save() keeps
  // its merge files. A connected machine: writeTextFile has no `on`, so one sh call writes it under that machine's temp folder.
  async writeBrief(text) {
    const name = `${Date.now()}.md`;
    if (!this.on) { const dir = `${appHome()}/data/forge-briefs`; await mkdir(dir, { recursive: true }); await writeFile(`${dir}/${name}`, text); return `${dir}/${name}`; }
    const r = await exec("sh", ["-c", 'd="${TMPDIR:-/tmp}/forge-briefs" && mkdir -p "$d" && printf %s "$2" > "$d/$1" && printf %s "$d/$1"', "sh", name, text], { on: this.on });
    if (r.code !== 0 || !r.stdout) throw new Error(`The brief could not be written on ${this.on}.`);
    return r.stdout;
  }
  // The track pane beside the pane the hand-off opened. With no Herdr space on that worktree (another host), a tab of its own.
  openTrack(wt, name) {
    const p = { view: "track", track: wt, root: this.root, on: this.on }, sp = this.spaceAt(wt, this.on), tabs = new Set((sp?.tabs ?? []).map((tb) => tb.id));
    const pane = sp ? panes().find((x) => tabs.has(x.tab) && x.terminal && x.cwd === wt)?.pane : null;
    if (pane) { run("space.select", { id: sp.id }); run("pane.split", { direction: "right", pane, mod: "forge", props: p }); }
    else run("tab.new", { name, mod: "forge", props: p });
  }
```
   A file git tracks is never removed: a design already committed on main, or a draft that was staged with `git add`. `this.draft` is set by Task 6 and is undefined until then.
6. `renderStart` (`main.js:826-883`). Add these lines before the `footer` constant (`main.js:849`), which reads `handed`:

```js
    const k = tokens(), now = this.wayNow(), fr = this.fromNow(), handed = now.key === "handed-off", gap = handed && !this.draft ? this.handOffInput().gap : null;
    const fields = { design: this.designDoc, plan: this.planDoc, job: this.verify };
    const muted = (text) => div().text_size(TEXT.sm).text_color(k.mutedFg).child(text);
    const way = ([key, label, hint]) => Radio(`way-${key}`, { label, w: 140, checked: now.key === key, onClick: (_e, cx) => { this.wayPick = key; this.busy = null; cx.notify(); } }).child(muted(hint).flex_1().min_w(0));
    const from = (c) => { const el = Radio(`from-${c.key}`, { label: c.label, w: 220, checked: fr.from === c.key, onClick: (_e, cx) => { this.from = c.key; this.wayPick = "handed-off"; this.busy = null; cx.notify(); } }); return fields[c.key] ? el.child(Field(fields[c.key])) : el; };
    const question = !now.offer ? null : v_flex().px(16).py(10).gap(6).flex_none().border_t(1).border_color(t.border)
      .child(div().font_medium().child(HAND_OVER))
      .children(WAYS.map(way))
      .child(this.draft ? muted(`What it starts from: ${this.draft.plan ? `the plan ${this.draft.plan}` : `the approved design ${this.draft.design}`}`).pl(20)
        : v_flex().pl(20).gap(4).child(muted("What it starts from")).children(fr.list.map(from)).when(gap, (e) => e.child(muted(gap))));
```
   Then:
   - Draw it between the mode bodies and the footer row (`main.js:878`): `.when(!picking && question, (el) => el.child(question))`. It appears once this machine's status has been read: at once when Home has read it, else after the dialog's first refresh.
   - The `footer` constant (`main.js:849-851`): when `handed` and not `picking`, the text is "Handed off: it gets its own copy of the code and works by itself."
   - From an issue, the last line of the picked issue's panel (`main.js:869`): when `handed`, "Handed off, it starts from the design or plan below. The issue's text is not sent." Otherwise the line is as today.
   - From scratch, the "Also open an issue" row (`main.js:875-877`) is drawn only when not `handed`.
7. `start()` (`main.js:784-824`). Keep the agent check, the fetch and the branch collision loop: they serve a hand-off too. The shelf block does not: the engine refuses a branch that already has commits, and Home fetches nothing for a hand-off. Change the busy text at `main.js:791` to "Checking the branch…". After the `const agent = …` line (`main.js:793`) add:

```js
      const way = this.wayNow(agent), h = way.key === "handed-off" ? this.handOffInput() : null;
      if (way.refused || h?.gap) { this.busy = way.refused ? "That agent cannot take a hand-off yet. Pick another, or choose Work on it together." : h.gap; cx.notify(); return; }
```
   Right after the branch collision loop (the block ending "are all taken — pick another title.") and before `let exists = await has(branch);` insert `if (h) return await this.handOff(cx, { ...h, branch, title, issue, agent });` and, on the next line, `this.busy = "Creating worktree…"; cx.notify();`. The existing `catch` (`main.js:823`) shows what `handOff` throws. A hand-off on a shelved issue's branch is refused by the engine, because the branch has commits, and the dialog shows that line.

**Verify:** `grep -q "handOffArgv(" herdr/mods/forge/main.js && node --test herdr/mods/forge/model.test.js && herdr-app check herdr/mods/forge`

## Task 6
**Draft rows and the track pane: the same question on Dispatch, requests in the rail**
**Exists because:** without it a written design or plan can be handed off only from a shell, and a track pane on a handed-off run shows a question but cannot answer it.
**Model:** sonnet
**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/main.js`
**Interfaces:** Consumes `handOff`, `wayNow`, `startAgent` and the `question` block (Task 5), `canHandOff`, `kindFor` (Tasks 5 and 1), `requestBlock`, `toggleAsk`, `askSaid`, `initAsk` (Task 4), and the track's `run`, `requests` and `reason` (Task 2). Produces `draftBranch`. Start gains the prop `draft: { slug, design, plan }`.

**Steps:**

1. Add `draftBranch` to the test import. Add this failing test:

```js
test("a draft's hand-off: the branch its plan names, else feat/<slug>", () => {
  assert.equal(draftBranch("# Plan: X\n\n**Branch:** `fix/lens-cap`\n", "lens-cap"), "fix/lens-cap");
  assert.equal(draftBranch("Branch: `deps/bump-node`", "x"), "deps/bump-node");
  assert.equal(draftBranch("**Branch:** `Feature/Bad Name`", "lens-cap"), "feat/lens-cap");
  assert.equal(draftBranch(null, "lens-cap"), "feat/lens-cap");
});
```
2. Add to `model.js` after `handOffArgv`:

```js
// The branch a draft's run takes: the one its plan's header names (the engine's branch rule, engine/muster/adhoc.py BRANCH), else feat/<slug>.
export function draftBranch(planText, slug) {
  return /^\**Branch:?\**:?\s*`((?:feat|fix|chore|deps)\/[a-z0-9][a-z0-9._-]*)`/m.exec(planText ?? "")?.[1] ?? `feat/${slug}`;
}
```
3. `openStart` (`main.js:391`) takes a fourth parameter `draft = null` and passes it in `props`. Add `draftAct(d, root, on)`. With `const ds = this.draftStart(d, root, on)` and `const agent = pickAgent(this.agentList(on)) ?? CLAUDE`: when `canHandOff({ muster: this.musterOf(on)?.starts, kind: kindFor(agent.key) })` it returns `{ label: ds.label, pick: null, go: () => this.openStart(null, root, on, { slug: d.slug, design: d.design, plan: d.plan }) }`, else `ds` unchanged (`main.js:407-410`). Use `draftAct` in `homeView`'s `act` (`main.js:483`) and in the track pane's draft list (`main.js:682`). So a draft's button asks the question only where a hand-off can be offered. A draft with a design and no plan asks it too: handed off, a role writes the plan from the design.
4. Start in draft mode (`props().draft` set). `initStart` sets `this.draft = props().draft ?? null`. `renderStart` draws, in place of the two tabs and their bodies, one line: `` `Draft · ${humanize(d.slug)} · ${d.plan ?? d.design}` ``. The `question` block already draws a draft's one start as a line (Task 5). The footer and the Start button are as in Task 5. `start()` begins with `if (this.draft) return this.startDraft(cx, picked);`. Import `humanize, draftBranch` from `./model.js`. Add:

```js
  async startDraft(cx, picked) {
    const d = this.draft, agent = picked ?? this.startAgent(), way = this.wayNow(agent);
    if (way.refused) { this.busy = "That agent cannot take a hand-off yet. Pick another, or choose Work on it together."; cx.notify(); return; }
    try {
      if (way.key === "together") { await this.draftStart(d, this.root, this.on).go(cx, agent); this.dismiss(); return; }
      this.busy = "Reading the draft…"; cx.notify();
      const branch = draftBranch(d.plan ? await readTextFile(`${this.root}/${d.plan}`, { on: this.on }) : null, d.slug);
      await this.handOff(cx, { from: d.plan ? "plan" : "design", file: d.plan ?? d.design, branch, title: humanize(d.slug), agent, draft: d });
    } catch (e) { this.busy = String(e?.message ?? e); cx.notify(); }
  }
```
   "Work on it together" runs exactly what the row's button ran before (`draftStart`). A branch that already has a run is refused by the engine, and the line it prints is shown. The person then names another branch in the plan's header.
5. Track pane rail (`main.js:736-743`). The run's step and state text already reach the rail through `tr.reason` under "WAITING ON" (Task 2), and the slim line at `main.js:755-756`. Add one section after "WAITING ON", drawn only when `tr.requests.length` or `this.ask.open === "rail"`: the caption "REQUESTS" in the rail's caption style, a `Button` "Answer" that calls `this.toggleAsk("rail", tr.requests, this.on, cx)`, and, while `this.ask.open === "rail"`, `this.requestBlock(q, this.on)` per request and then `this.askSaid()`. `initDetail` already calls `initAsk` (Task 4). Below 720 px the rail is hidden (`main.js:735`): the slim line shows the reason, and the requests are answered on Home.

**Verify:** `grep -q "async startDraft" herdr/mods/forge/main.js && node --test herdr/mods/forge/model.test.js && herdr-app check herdr/mods/forge`

## Task 7
**Docs: what Home does with handed-off work**
**Exists because:** the README and the agent rules say Home reads git, gh and agents only. That is wrong after Tasks 3 to 6, and the next agent would build on it.
**Model:** haiku
**Files:** `README.md`, `AGENTS.md`
**Interfaces:** None. `scripts/install-herdr-mod.sh` does not change: no key and no mod is added.

**Steps:**

1. `README.md`, after the paragraph that starts "Home also shows the backlog" (`README.md:47`), add this paragraph: "When muster, the engine that runs handed-off work, is set up on a machine (`muster` on PATH with `~/.muster/config.toml`, the Hermes plugin, or both), Home also reads `muster status --json` and `hermes muster status --json` there once a minute. Work you handed off shows on its track's row as "handed off", with its step and state. When it waits on you it moves to Needs you, and **Answer** opens its question, permission prompt or review with the choices as buttons and a field for a typed note. Merge asks first. Work started through Hermes is read-only here: answer in your chat channel or in the agent's tab. **Start work** and a draft's button then ask how you want to hand the work over. Work on it together: an agent works in a tab and asks you as it goes, as before. Hand it off: it works by itself, shut in with a copy of the code, and messages you when it has a question or the work is ready. A hand-off starts from an approved design, a plan, or your brief and a test command. It is offered for an agent kind that has locked-in roles, which is Claude Code and Codex today. The answer picked first is the repo's `build-with:` line in `.claude/dev-loop.md`. After a hand-off the draft files it took leave the main checkout. Without muster none of this appears."
2. `AGENTS.md`, in the bullet that starts "`herdr/mods/forge/ui.js` and `icons/`" (`AGENTS.md:14`), append: "`Field` and `Radio` in `ui.js` are forge's own, not from cockpit. Home reads the engine only through `status --json` of each backend (`MUSTER_SCRIPT` and `musterEntry` in `model.js`, surface API 1, another number is refused) and runs `muster` or `hermes muster` by each run's backend. Its last status per machine is cached under `forge.muster.<machine>` in `shared()`. Home starts no run that is not locked in: Start work hands off with `--design`, `--plan`, `--brief --role coder --verify` or `--bug` (`handOffArgv`), and offers it only for a kind in `ROLE_KINDS`, and starts new work only on the files backend (a machine where only Hermes answers shows its runs read-only and offers no hand-off). It stores no default: the answer picked first is the dev-loop file's `build-with:` line. No label names muster, and `model.test.js` fails on the words the design retired. `model.test.js` reads the fixtures in `engine/tests/contract/`."

**Verify:** `grep -q "hermes muster status --json" README.md && grep -q "forge.muster" AGENTS.md && ! grep "hermes muster status --json" README.md | grep -qiE "ad hoc|supervised|walled|sandboxed" && node --test herdr/mods/forge/model.test.js && herdr-app check herdr/mods/forge`

## No-muster check

- **By test.** Task 2's "no engine" test pins the model, and no existing assertion in `model.test.js` is edited. `musterEntry("")` is null, and the stand-in test runs the script with no engine and reads no output (Task 1). `canHandOff({ muster: false })` is false (Task 5).
- **By construction in `main.js`.** Every new branch reads `this.musterOf(on)`, which is null until a backend has answered on that machine. With no configured backend the script prints nothing, so nothing is written to `shared()` and nothing reaches the health indicator. A Hermes plugin that is installed and has never answered is also silent. A machine where only Hermes answers shows its runs but offers no hand-off: `musterOf(on).starts` is false, so the question is not drawn and `draftAct` returns `draftStart` unchanged. `wayNow().offer` is then false, so the question is not drawn, `start()` runs the old code, and a `build-with:` line is ignored. `draftAct` returns `draftStart` unchanged.
- **By hand, once, before the pull request is ready.** Start Herdr from a shell whose PATH has `git` and `gh` but no `muster` and no `hermes`. Open Home, a track pane, the backlog and Start work. Expected: no warning about a hand-off, no "How do you want to hand this over?" question, a draft's Dispatch opens an agent tab with the plan skill, and `~/.config/herdr-app/shared.json` has no `forge.muster.` key.

## Live run

On a throwaway GitHub repository with a separate `MUSTER_HOME` (files backend, host `herdr-core`), with the mod linked by `scripts/install-herdr-mod.sh`. Home's commands must see that `MUSTER_HOME`: start Herdr from a shell that exports it, and check with item 1 that Home lists the scratch home's runs and none of the real one's. Record each result in the design's Deviations section. Items 2 to 8 are also the manual checks for the UI that no unit test can prove.

1. With the engine set up and no run, Home looks as before. Add an unknown key to the settings file: within a minute the health indicator shows `hand-off: …` with the engine's message. Remove it: the warning clears.
2. Start work, From scratch, with Claude Code on the Start button. The dialog matches the design's mockup: the question, the two answers in its words, and "What it starts from" with three choices (no bug report before phase 7). Pick **Hand it off** and "This brief, and a test command", type a command, Start. Expected: Home runs no `git worktree add`, the launch is `--brief <file> --role coder --verify=… --agent claude`, a card exists, a space on the worktree holds the role's pane with the track pane beside it, a row "handed off · coder · …" is under In progress, and `~/.config/herdr-app/data/forge-briefs/` is empty again. Open Start again and pick pi from the ▾ with Hand it off picked: nothing starts and the line says that agent cannot take a hand-off yet. With pi as the agent the button names, the question is not drawn at all.
3. Put a draft design and a draft plan in the main checkout, with a task whose Verify fails. On the draft's row, **Dispatch**: the dialog asks the question. Pick **Hand it off**. Expected: `launch --plan … --agent claude` runs, the paths the launch JSON names as `plan` and `design` leave the main checkout, and a row "handed off · task 1 of N · coder · …" shows. When the task fails, within a minute, or at once on `r`, the row is under Needs you and the dock badge counts it. **Answer** opens the block with Retry, Skip and Stop. Click a choice: "Sending…", then the printed status line stays under the row and the row leaves Needs you. Repeat with a typed note that starts with `-`. Answer one request from a shell first, then click in Home: the line reads "already answered or ended".
4. Hand off a draft that has a design and no plan: the launch is `--design …`, the design leaves the main checkout, and the row's step is the planner's. From Start work, hand off a design that is already committed on main: the file stays, and `git status` in the main checkout is clean. Dispatch another draft with **Work on it together**: an agent tab opens with the plan skill, as before this phase.
5. From a shell, not from Home, start a run of the old builder with a plain `--brief`. Expected: its row says "not locked in". Trigger a permission prompt in it twice. **Allow** once, **Deny** with a reason once. Check the agent got each.
6. Record a build recommendation with `muster recommend … --choice merge`. Expected: a Review block with the recommended button filled and the row ending "reviewed: merge". Click Merge: the confirm line and the red button show. Cancel: nothing merges. Click Merge again and confirm: the pull request merges and the row moves to Done. Repeat on a pull request that cannot merge: the "failed: …" line stays under the row.
7. Open a track pane on a run with an open request. The rail shows REQUESTS, and answering there works.
8. Keyboard: `j`, `k`, Enter on a request row opens the block, Escape closes it, and typing `r` in the note does not refresh. Put `build-with: handed-off` in the repo's dev-loop file and open Start work: Hand it off is picked. With "An approved design" picked and its field empty, the block says to write the design together first, and Start refuses with the same line. Name a file under `docs/decisions/`: the line goes.
9. Hermes backend (a machine with the plugin): rows show, the block is read-only with the chat line, Open tab works, and Start work does not draw the question.
10. Both backends on one machine, a run on each: both rows show, the files run's request has buttons and the Hermes run's has none, and a new hand-off from Home is a files run.
11. A connected machine with the engine: items 2 and 3 again from the local window. The brief file is written under that machine's temp folder and is gone after the launch.
12. Once phase 7 has merged (before that, skip this item and say so in Deviations): the fourth choice "This brief, as a bug report" is drawn on From scratch and starts `--bug <file>`. Its row shows "handed off" with the step `debug`, then the "Fix it" and "Leave it" request with a note field. A hand-off from an issue passes `--issue <n>`, and the pull request body ends `Closes #n`.
13. The by-hand no-muster check above.

## Not in this phase

- **A third way to start (a brief that tells an agent in an engine pane to run a forge skill), `briefFor`, `draftBrief`, and moving draft files into such a run's worktree:** cut by the design.
- **A plain `--brief` launch from Home:** cut by the design. No surface offers the old builder. Home shows such a run as "not locked in" when one exists.
- **A greyed choice with its reason, `grades`, and a `disabled` radio:** cut by the design. What cannot be offered is not drawn.
- **`grade` on a run and on a row:** cut by the design. The status has `locked_in`, and a row says "handed off" or "not locked in".
- **The agent's kind on a run's row (`coder (codex)`):** cut by the design. Its mockup shows the step alone.
- **`muster status --json`, `"api": 1`, the `plan` and `design` keys of the launch JSON, the fixtures:** phase 2.
- **The skills' own hand-offs, the `coordinate` skill, writing `build-with:`:** phase 3.
- **`--bug` and `--issue` in the engine, and issue text in a role's brief:** phase 7. Home needs no change for the two flags then: it reads the launch help.
- **Finding a root cause only (`--role debugger`) from Home:** the design gives that to `skills/debug` (phase 3). Home shows such a run when one exists.
- **`docs/surfaces.md`, with Home listed as the panel:** phase 5.
- **Handing off on pi or omp:** agent-kinds A3 adds each to `ROLE_KINDS`. Until then the question is not drawn for those agents.
- **A watch on the decisions folder, and `data_dir`:** cut in the design. Home polls once a minute.
- **Choosing the backend of a new hand-off when both answer:** Home starts on files, where it can answer.
- **Answering from Home on the Hermes backend:** cut in the design ("Cut and why").
- **The `reviews` list of the status JSON:** not drawn in this phase. Reviews are the coordinator's work (the `coordinate` skill, phase 3). The `blocked` list is drawn: a run whose card it names shows `blocked: <reason>` on its row, under Needs you. One exception comes later: phase 7, task 7 draws a `reviews` entry of kind `design-needed` as a row with a "Write the design" button.
- **Removing the permission branch of `answerArgv` and the "not locked in" label:** phase 8. Both serve only runs of the old builder, which lasts until then.
- **A select component, a repo switcher in Start, issue-or-scratch radios, an agent field that picks without starting, a button per other draft beside the file fields:** see the mockup notes in Research. A draft's own row hands that draft off.
- **New words for the engine's own text (a state text, a request's card, a refusal):** not Home's. Home shows it as it comes.

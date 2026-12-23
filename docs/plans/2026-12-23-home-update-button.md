# Update and restart Forge from Home

**Goal:** a person updates and restarts this machine's Forge from Web Home, with no terminal.

**Design:** `docs/decisions/2026-12-23-home-update-button.md`

**Branch:** `feat/add-update-local-install-upgrade-and-res`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs && python3 scripts/install.test.py && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

Followed: `docs/decisions/2026-12-16-forge-update.md`, `docs/decisions/2026-12-18-forge-restart.md`, `docs/decisions/2026-12-17-install-old-code.md`; `docs/learnings/home.md` (a reload must not drop typed text; a disabled button has its reason beside it; one retry loop, never one for each reader; a second tap while the first runs gets the first one's result); `docs/learnings/releases-and-github.md` (a pre-check runs the server's own code; the updater can exit 1 and be fine). Outside sources: none needed. launchd sets `XPC_SERVICE_NAME` to the agent's label, and `kickstart -k` restarts it (both verified on this machine).

Rules for every task: no AI attribution in a commit. Never run `forge update` or `forge restart`, and never touch launchd: the tests use stand-ins. Simple English in text a person sees. Touch only the files the task names.

## Task 1
**The updater names the files that make a checkout not clean**

- **Exists because:** the box must say which file blocks the update. Today the line says only "working tree is not clean", and one file that Claude Code writes blocks every update on the user's machine.
- **Model:** haiku
- **Files:** `scripts/forge_update.py`, `scripts/install.test.py`, `.gitignore`.
- **Interfaces:** gives Task 2 the line `manual: Forge checkout (working tree is not clean: a.txt, b.txt, c.txt and 2 more)`.

Steps:

1. In `scripts/install.test.py`, find the assertion `assert not ok and "working tree is not clean" in rows, rows` (it follows `(m.snapshot / "unrelated").touch()`) and make it `assert not ok and "working tree is not clean: .codex-marketplace-install.json, unrelated)" in rows, rows`. Run `python3 scripts/install.test.py`: it fails there.
2. In `guarded_git_status` in `scripts/forge_update.py`, replace `return "manual", "working tree is not clean"` with:

```python
        names = [line[3:] for line in text.splitlines()]
        more = f" and {len(names) - 3} more" if len(names) > 3 else ""
        return "manual", f"working tree is not clean: {', '.join(names[:3])}{more}"
```

3. In `.gitignore`, under the line `herdr/mods/forge-open/herdr.d.ts`, add `engine/muster/claude_inbox/tsconfig.json`.
4. Run the test again: it passes. Commit: `The updater names the files that make a checkout not clean`.

**Verify:** `python3 scripts/install.test.py && git check-ignore -q engine/muster/claude_inbox/tsconfig.json`

## Task 2
**`home/update.js`: check, update and restart, as a module with no HTTP**

- **Exists because:** the order of the steps (Home last, after other actions ended and the new code was tried) and the reading of the updater's lines are the risk of this feature, and a test needs them without a server.
- **Model:** sonnet
- **Files:** new `home/update.js`, new `home/update.test.js`.
- **Interfaces:** takes `exec(cmd, args, { timeout })` with the behaviour of `run` in `home/adapter.js`: resolves `{ code, stdout, stderr }` for any exit code, rejects on a timeout or when the command cannot start. Gives Task 3 `makeUpdate(...)` and `startedByLaunchd(...)`. Gives Task 4 the shapes of `state()` and `check()`.

The updater prints lines `<state>: <part> (<detail>)`, some with more words after the parenthesis, a few with no state, and one indented hint. Exit code 1 is normal (one manual part gives it).

Steps:

1. Write `home/update.test.js` first (`node:test`, `node:assert/strict`), with these tests:
   - `checked` of the text below gives `{ refused: null, from: "2c6b177", to: "6fbf37b", now: null, update: true, will: ["Forge checkout", "Web Home", "muster", "pi", "show"], hand: ["Codex: preserve them first", "Restart pi to load it."], same: ["Claude Code"] }`:

```text
available: Forge checkout (2c6b177ffebc → 6fbf37b5346f; ancestry requires a fetch)
pending: Web Home (loaded; source changes unknown)
  If Web Home still uses old code, restart it: forge restart home
pending: muster (editable source); existing muster serve processes keep their imports (add --agents for idle ones)
current: Claude Code (6fbf37b5346f)
manual: Codex (preserve them first)
available: pi (2c6b177ffebc → 6fbf37b5346f)
observed: pi CLI (1.11.0)
not installed: relay adapter x
installed: show (forge update pulls it)
Restart pi to load it.
```

   - A refused checkout: `manual: Forge checkout (working tree is not clean: a.json)`, `blocked: Web Home (loaded)`, `available: pi (a → b)` gives `refused: "working tree is not clean: a.json"`, `update: false`, `will: []`, `hand: []`.
   - All current: `current: Forge checkout (6fbf37b5346f)` and `installed: show (…)` gives `update: false`, `will: []`, `now: "6fbf37b"`, `same: ["Forge checkout"]`.
   - An unknown state is kept: `advisory: legacy native Home (remove it)` gives `hand: ["legacy native Home: remove it"]`.
   - A text with no state line at all makes `checked` throw.
   - `start(true, gate)` runs, in this order: `forge update`, `gate.shut`, `forge restart relay`, the node start check, `forge restart home`. Assert the recorded order, and that when `restart home` runs `state().run.result.title` is `Forge is updated to 6fbf37b.` for an update that printed `updated: Forge checkout (2c6b177ffebc → 6fbf37b5346f)`.
   - `start(false, gate)` runs no `forge update`, and its title is `Home restarted.`
   - A start check with code 1: no `restart home`; `gate.open` was called; `state().run` has `done: true` and the title `The new Home code does not start, so Home was not restarted.`
   - `restart home` with code 1 and `failed: Web Home (launchctl kickstart exit 3)`: `done: true`, `gate.open` called, and `hand` holds `Web Home: launchctl kickstart exit 3`.
   - `forge update` that rejects: the restart still runs, and `hand` says that the update did not end.
   - An update that prints only `failed: Forge update lock (busy or unavailable)`, and one that prints nothing: the restart still runs, the title is `The update did not run. Home restarted.` and `bad` is true.
   - `restart home` with code 1 and `not installed: Web Home (run scripts/install-home.sh)`: `hand` holds that whole line.
   - `gate.shut` that rejects: `done: true` and `gate.open` called (the job never leaves Home shut).
   - Two calls of `check()` at once run the command once.
   - `startedByLaunchd({ XPC_SERVICE_NAME: "com.forge.home" }, 1)` is true; another name, no name, or another parent (`…, 4242`) is false.

   The fake `wait` resolves at once. For the case where `restart home` answers 0 and the process is still alive after the wait: `done: true`, title `Home did not restart.`

2. Write `home/update.js`:

```js
// Update and restart from Home: this checkout's own scripts/forge, one job at a time. Home restarts last, because launchd ends this process and every command it started with it.
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

const at = (path) => fileURLToPath(new URL(path, import.meta.url));
// Both: an agent or a server that Home started inherits the name, but its parent is not launchd.
export const startedByLaunchd = (env = process.env, parent = process.ppid) => env.XPC_SERVICE_NAME === "com.forge.home" && parent === 1;
const BY_HAND = "This Home was not started by launchd, so it cannot restart itself. Stop it, then run its command again.";

// The updater's lines, sorted. A state that is not known here goes to hand with its words, so nothing the updater says gets lost.
const MOVES = ["available", "pending", "installed"], SAME = ["current"], DONE = ["updated", "restarted"], QUIET = ["observed", "compatible", "not installed", "blocked", "skipped"]; // blocked: a part that waits for the checkout, whose own line says why
const CHECKOUT = "Forge checkout";
export function sorted(text) {
  const out = { moves: [], same: [], done: [], hand: [], checkout: null, any: false };
  for (const line of text.split("\n")) {
    if (!line.trim() || /^\s/.test(line)) continue; // indented: a hint about the line above, for a terminal
    const m = /^([a-z][a-z ]*): ([^(;]+)(.*)$/.exec(line);
    if (!m) { out.hand.push(line); continue; }
    const state = m[1], name = m[2].trim(), why = m[3].trim().replace(/^\((.*)\)$/, "$1");
    out.any = true;
    if (name === CHECKOUT) out.checkout = { state, why };
    if (MOVES.includes(state)) out.moves.push({ state, name });
    else if (SAME.includes(state)) out.same.push(name);
    else if (DONE.includes(state)) out.done.push(name);
    else if (!QUIET.includes(state) && name !== CHECKOUT) out.hand.push(why ? `${name}: ${why}` : name);
  }
  return out;
}
const shas = (why) => (/([0-9a-f]{7,40}) → ([0-9a-f]{7,40})/.exec(why ?? "") ?? []).slice(1).map((s) => s.slice(0, 7));

// What `forge update --check` found. update: the button can update something.
export function checked(text) {
  const { moves, same, hand, checkout, any } = sorted(text);
  if (!any) throw new Error("The check gave no answer that Home can read.");
  const refused = checkout && !["available", "current"].includes(checkout.state) ? checkout.why || checkout.state : null;
  const update = !refused && moves.some((m) => m.state === "available"), [from = null, to = null] = checkout?.state === "available" ? shas(checkout.why) : [];
  return { refused, from, to, now: checkout?.state === "current" ? checkout.why.slice(0, 7) : null, update, will: update ? moves.map((m) => m.name) : [], hand, same };
}

const updatedTo = (text) => {
  const { done, hand, checkout } = sorted(text), to = checkout?.state === "updated" ? shas(checkout.why)[1] : null;
  if (checkout && !["updated", "current"].includes(checkout.state)) return { title: "Forge's own code was not updated. Home restarted.", hand: [checkout.why || checkout.state, ...hand], bad: true };
  if (!checkout) return { title: "The update did not run. Home restarted.", hand, bad: true }; // another update holds the lock, or the launcher found no Python
  return { title: to ? `Forge is updated to ${to}.` : done.length ? `Updated: ${done.join(", ")}.` : "Nothing was updated. Home restarted.", hand, bad: false };
};

// exec: the adapter's run. launchd: true when this process is the launchd agent.
export function makeUpdate({ exec, launchd = startedByLaunchd(), forge = at("../scripts/forge"), server = at("./server.js"), node = process.execPath, wait = (ms) => new Promise((r) => setTimeout(r, ms)) }) {
  const boot = randomUUID(), off = launchd ? null : BY_HAND; // boot: another one tells a page that Home restarted
  let run = null, checking = null; // run: { step, done, title, hand, bad, result }
  const job = async (update, gate) => {
    let result = { title: "Home restarted.", hand: [], bad: false };
    const step = (text) => { run = { ...run, step: text }; };
    const stop = (title, more = []) => { run = { step: null, done: true, title, hand: [...more, ...result.hand], bad: true, result: null }; gate.open(); };
    try {
      if (update) {
        step("Updating Forge…");
        try { result = updatedTo((await exec(forge, ["update"], { timeout: 20 * 60000 })).stdout); } catch { result = { title: "The update did not end. Home restarted.", hand: ["Forge: the update did not end; open this box again to see what is left"], bad: true }; }
      }
      step("Waiting for other actions to end…");
      await gate.shut();
      step("Restarting muster serve…");
      try { result.hand.push(...sorted((await exec(forge, ["restart", "relay"], { timeout: 120000 })).stdout).hand); } catch { result.hand.push("muster serve: the restart did not end"); }
      step("Trying the new Home code…");
      const tried = await exec(node, ["--input-type=module", "-e", "await import(process.argv[2]);", "--", "try", server], { timeout: 30000 }).catch(() => null);
      if (tried?.code !== 0) return stop("The new Home code does not start, so Home was not restarted.");
      run = { ...run, step: "Restarting Home…", result };
      await wait(3000); // each open page asks once a second: it has the result before Home goes
      const r = await exec(forge, ["restart", "home"], { timeout: 30000 }).catch(() => null);
      if (r?.code !== 0) { const out = r?.stdout ?? "", { hand } = sorted(out); return stop("Home did not restart.", hand.length ? hand : out.split("\n").filter((l) => l.trim())); }
      await wait(30000); // launchd ends this process long before
      stop("Home did not restart.");
    } catch (e) { stop("Home did not restart.", [String(e?.message ?? e)]); }
  };
  return {
    state: () => ({ boot, off, run }),
    check: () => (checking ??= exec(forge, ["update", "--check"], { timeout: 45000 }).then((r) => checked(r.stdout), () => { throw new Error("The check did not end. Try again."); }).finally(() => { checking = null; })),
    running: () => !!run && !run.done,
    // gate: shut() refuses new actions and waits for those on their way; open() ends that. The caller has checked off and running().
    start(update, gate) { run = { step: update ? "Updating Forge…" : "Restarting…", done: false, title: null, hand: [], bad: false, result: null }; return job(update, gate); },
  };
}
```

3. Run the tests until they pass. Commit: `home/update.js checks, updates and restarts this machine's Forge`.

**Verify:** `node --test home/update.test.js`

## Task 3
**The server routes: `GET /api/update` and `POST /update`**

- **Exists because:** the app needs the check, the start and the step over HTTP under the same lock as every tap, and a restart must not cut off an answer or a merge that is on its way.
- **Model:** sonnet
- **Files:** `home/server.js`, `home/server.test.js`, `home/docs/server-and-safety.md`.
- **Interfaces:** takes from `home/update.js`: `makeUpdate({ exec })` with `state()` → `{ boot, off, run }`, `check()` → a promise of the check or a rejection with a message for the person, `running()`, `start(update, { shut, open })`. Gives the app:
  - `GET /api/update` → `{ boot, off, run }`; `run` is null or `{ step, done, title, hand, bad, result }`, `result` is null or `{ title, hand, bad }`.
  - `POST /update` with `act=check` → `{ ok: true, check }` or `{ ok: false, said }`; with `act=update` or `act=restart` → `{ ok: true }` or `{ ok: false, said }`.

Steps:

1. Tests in `home/server.test.js`, with its own `rq` and `mk` (`mk(f, { update })` passes a stand-in). A stand-in: `{ state: () => ({ boot: "b1", off: null, run: null }), check: async () => ({ update: true }), running: () => false, start(what, gate) { … } }`. A POST needs `headers: { accept: "application/json" }`, and `form: new URLSearchParams("act=check")`.
   - `GET /api/update` gives the state; with no `update` option it gives `{ boot: null, off: <a text>, run: null }`.
   - `act=check` gives the check; a rejected check gives `ok: false` with its message in `said`.
   - `act=update` starts with `true`, `act=restart` with `false`; an unknown `act` starts nothing and gives `ok: false`.
   - With `off` set: `ok: false`, `said` is that text, and nothing starts.
   - While `running()` is true: `ok: true`, and no second start, also after `gate.shut()`.
   - While an `act` action runs (a `/refresh` whose load is held open, or a `/start`, as an existing test does it): `ok: false` with "Another action is running. Wait, then try again."
   - After a start, `/refresh` is refused with that same text until `gate.open()`.
   - `gate.shut()` resolves only after a POST that was on its way has its answer (hold a `/reply` open through the fake's `run`). While shut, a JSON POST gives status 200 with `ok: false`, a `said` and a `toast` whose title is `Home is restarting. Nothing ran.`, a POST without the JSON header gives 503, and a POST with `release: true` gives 503. `GET /api/update` still answers. After `gate.open()` a POST works again.
   - A release request for `/update` or `/api/update` is a 404 (the release origin has only its own routes).
2. In `home/server.js`:
   - Import `makeUpdate` from `./update.js`. Add `update = null` to the options of `createApp`.
   - Beside `act` in `createApp`:

```js
  // An update restarts Home, which ends every command that Home started. So it holds act from its start, and before the restart it lets no POST in and waits for those on their way.
  let posts = 0, shut = false;
  const gate = {
    async shut() { shut = true; while (posts > 0) await new Promise((r) => setTimeout(r, 50)); },
    open() { shut = false; busy = false; },
  };
  const RESTARTS = "Home is restarting. Nothing ran.";
```

   - Replace the returned function (`return async (req) => { if (req.method !== "POST" || …`) with one that counts, and keep its present body as `const answer = async (req) => { … }`. `/update` passes a shut gate: while a run is on it only answers `ok`, so a second device follows the same work:

```js
  return async (req) => {
    if (req.method !== "POST") return answer(req);
    if (shut && req.path !== "/update") return !req.release && wantsJson(req)
      ? { status: 200, headers: JSON_HEAD, body: JSON.stringify({ ok: false, said: RESTARTS, toast: { tone: "stop", title: RESTARTS, text: "Try again when Home is back.", sticky: false } }) }
      : { status: 503, headers: { "content-type": "text/plain; charset=utf-8" }, body: RESTARTS };
    posts++; try { return await answer(req); } finally { posts--; }
  };
```

   - In `route`, beside `/refresh`:

```js
    if (method === "GET" && path === "/api/update") return { status: 200, headers: JSON_HEAD, body: JSON.stringify(update ? update.state() : { boot: null, off: "This Home cannot update itself.", run: null }) };
    if (method === "POST" && path === "/update") {
      const says = (body) => ({ status: 200, headers: JSON_HEAD, body: JSON.stringify(body) }), no = (said) => says({ ok: false, said }), what = form.get("act");
      if (!update) return no("This Home cannot update itself.");
      if (what === "check") return update.check().then((check) => says({ ok: true, check }), (e) => no(e.message));
      if (what !== "update" && what !== "restart") return no("Nothing ran.");
      if (update.state().off) return no(update.state().off);
      if (update.running()) return says({ ok: true }); // a second tap, or another device: the same work
      if (busy) return no("Another action is running. Wait, then try again.");
      busy = true;
      update.start(what === "update", gate);
      return says({ ok: true });
    }
```

     No value of the form reaches a command line. The job of `update.start` never rejects.
   - In `serve`, where it makes the app: pass `update: makeUpdate({ exec: run })` (`run` is imported from `./adapter.js` already).
3. In `home/docs/server-and-safety.md`, add a section `## Update and restart` after `## Stop a sandboxed run`, in the style of that file: what the two routes do; the order (update, no new POST and wait, `muster serve`, a try of the new code, Home last) with its reason; that the start check stops a broken `main` from taking Home away from a person with no terminal; `scripts/forge` by full path, never bare `forge`; no release code, because it only moves this machine to merged code and the same person can start an agent with any text; not on the release origin; launchd only (`XPC_SERVICE_NAME` and the parent process). In the section "What holds a second tap", say in one sentence that an update holds `act` until it ends.
4. Run the tests. Commit: `Home answers GET /api/update and POST /update`.

**Verify:** `node --test home/server.test.js home/api.test.js home/events.test.js home/load.test.js home/release-code.test.js`

## Task 4
**The Update button and its box in the app**

- **Exists because:** this is what the person taps. A command with no button is what exists today.
- **Model:** sonnet
- **Files:** `home/app/icons.js`, `home/THIRD_PARTY_NOTICES.md`, `home/app/logic.js`, `home/app/views.js`, `home/app/main.js`, `home/page.js`, `home/layout-check.mjs`, `home/app.test.js`, `home/list.test.js`, `home/docs/lists.md`, `home/docs/keys.md`, `home/README.md`, `README.md`.
- **Interfaces:** takes the two routes of `home/server.js`: `GET /api/update` → `{ boot, off, run }` (`run`: null or `{ step, done, title, hand, bad, result }`; `result`: null or `{ title, hand, bad }`), and `POST /update` with `act` = `check` (`{ ok, check }` or `{ ok: false, said }`), `update` or `restart` (`{ ok }` or `{ ok: false, said }`). `check` is `{ refused, from, to, now, update, will, hand, same }`: `refused`, `from`, `to`, `now` are a text or null, `update` a boolean, the last three lists of texts. `boot` changes when Home restarts.

Read first: `home/docs/design.md`, `home/docs/keys.md`, and in `home/app/main.js` the functions `closeDialog`, `dialogOn`, `focusBack`, `send`, `onClick` and the effect with the comment "behind a dialog nothing takes the focus or a tap".

Steps:

1. Tests first. In `home/app.test.js`: `startDrafts().any()` is false when new, true after a `keep` with a text, false again after `ran`; and, with the vnode walk that file uses for `Confirm`, `UpdateBox` in each phase:
   - `ready` with an update: the text `New code is ready: 2c6b177 → 6fbf37b`, the rows Will update, By hand and Up to date (a row with nothing in it is not drawn), a button `Update and restart` with `data-update="update"`.
   - `ready` and refused: `Cannot update: <why>`, and the button is `Restart` with `data-update="restart"`.
   - `ready` with nothing new: `No new code is ready (6fbf37b).` and `Restart`.
   - `off` set: the button is disabled, its `aria-describedby` names the element that says why.
   - `running`: the step in an element with `aria-live="polite"`, a `Close` link, no main button.
   - `failed` with `boot: null`: no main button. With a boot and no check: `Restart`. With a boot and a check whose `update` is true (the tap was refused): `Update and restart`, so a retry still updates.
   - `reload`: a button `data-update="reload"`.

   In `home/list.test.js`: the rail's foot and `.htop` each have one `button[data-update=open]` with the accessible name `Update Forge`; the code warning has one too. Existing assertions there about the warning's text still hold.
2. `home/app/icons.js`: add `"circle-arrow-up"` with the inner markup `<circle cx="12" cy="12" r="10"/><path d="m16 12-4-4-4 4"/><path d="M12 16V8"/>`, escaped as its neighbours are. Add its name in `home/THIRD_PARTY_NOTICES.md` in a line of its own under the list of Lucide icons: `- Taken from Lucide itself, with the paths unchanged, for the Update button: `circle-arrow-up`.`
3. `home/app/logic.js`: in `startDrafts`, add `any: () => [...kept.values()].some(has),`. 
4. `home/app/views.js`:

```js
// Opens the Update box. words: also the word, where there is room.
const UpdateButton = ({ cls, words = false }) => html`<button type="button" class=${cls} data-update="open" title="Update Forge on this machine" aria-label="Update Forge"><${Icon} name="circle-arrow-up" />${words ? html`<span class="tx">Update</span>` : null}</button>`;
```

   - In `Foot`, inside `.hfl` before `Refresh`: `<${UpdateButton} cls="icon hup" words=${true} />`.
   - In `Lists`, in `header.htop` as its last element: `<${UpdateButton} cls="icon hup" />`.
   - `CodeWarning` becomes ``html`<div data-code-warning hidden=${!changed}><p class="note">${CODE_CHANGED} <button type="button" class="btn" data-update="open" aria-label="Update Forge">Update or restart</button></p></div>` ``.
   - The box, beside `Confirm`:

```js
// Update and restart this machine's Forge. box: { phase, check, step, said, hand, off, boot }; main.js moves it. phase: checking, ready, running, failed, or reload (Home runs again, and a Start work text would be lost by a reload).
const UPDATE_ACTS = { update: "Update and restart", restart: "Restart", reload: "Load the page again" };
export const UpdateBox = ({ box: { phase, check: c = null, step = "", said = "", hand = [], off = null, boot = null }, back }) => {
  const ready = phase === "ready", act = phase === "reload" ? "reload" : phase === "failed" || ready ? (boot === null ? null : c?.update ? "update" : "restart") : null, why = act && act !== "reload" ? off : null;
  const head = phase === "checking" ? "Looking for new code…" : phase === "running" ? step : !ready ? said : c.refused ? "Cannot update: " + c.refused : c.from ? `New code is ready: ${c.from} → ${c.to}` : c.update ? "New versions are ready." : `No new code is ready${c.now ? ` (${c.now})` : ""}.`;
  const rows = [["Will update", ready ? c.will : []], ["By hand", ready ? c.hand : hand], ["Up to date", ready ? c.same : []]].filter(([, list]) => list.length);
  const hint = phase === "running" ? "This can take 1 to 5 minutes. You can close this box: the work goes on." : phase === "reload" ? "Start work has a text that was not sent. Loading the page again drops it." : act ? "Agents keep running. Home is away for some seconds." : null;
  return html`<a class="shade" href=${back} aria-label="Close" data-close></a><div class="dlg small" role="dialog" aria-modal="true" aria-label="Update Forge on this machine"><header class="bar"><h1>Update Forge on this machine</h1><span class="grow"></span><a href=${back} class="btn secondary" aria-label="Close" data-close>✕</a></header><div class="pad confirm upd"><p aria-live="polite">${head}</p>${rows.length ? html`<dl class="rkv">${rows.map(([name, list]) => html`<dt>${name}</dt><dd>${name === "By hand" ? list.map((t) => html`<p>${t}</p>`) : list.join(", ")}</dd>`)}</dl>` : null}${hint ? html`<p class="hint">${hint}</p>` : null}${why ? html`<p class="hint" id="noupdate">${why}</p>` : null}<div class="line"><span class="grow"></span><a href=${back} class="btn secondary" data-close>${phase === "running" || phase === "reload" ? "Close" : "Cancel"}</a>${act ? html`<button type="button" class="primary" data-update=${act} disabled=${!!why} aria-describedby=${why ? "noupdate" : null}>${UPDATE_ACTS[act]}</button>` : null}</div></div></div>`;
};
```

5. `home/app/main.js`:
   - Add `UpdateBox` to the import from `./views.js` (also in `home/app.test.js`).
   - `state` gets `box: null` (say in the comment above it what it is). `App` reads `box` from the state and draws `<${UpdateBox} box=${box} back=${hrefOf(route)} />` when `box?.open`, beside `Confirm`.
   - `dialogOn` takes `box` too: `!!confirm || !!box?.open || route.page === "start"`; `App` passes it. `closeDialog`: after the confirm's line, `if (state.box?.open) return update({ box: { ...state.box, open: false } });`.
   - Every other use of `dialogOn` and `state.confirm` keeps its meaning. `onPaste` and `onDrag` need no change (a Start dialog is not under the box).
   - The code, near `closeDialog` (it uses `send`, `say`, `drafts`, `UNREACHED`):

```js
// The Update box. It asks the server for the step each second, one loop at a time, also while it is closed: a request of minutes would be cut off by a phone's browser, and the server that began the work is not the one that ends it.
const HOME_LOG = "~/Library/Logs/forge-home.log", SECOND = 1000;
let askedU = 0, polling = false;
const box = (patch) => update({ box: { ...state.box, ...patch } });
const updateState = async () => { try { const r = await fetch("/api/update", { headers: JSON_HEAD, signal: AbortSignal.timeout(3000) }); return r.status === 200 ? await r.json() : null; } catch { return null; } };
const openUpdate = async () => {
  if (state.box?.phase === "running" || state.box?.phase === "reload") return box({ open: true });
  const n = ++askedU;
  update({ box: { open: true, phase: "checking" } });
  const now = await updateState();
  if (n !== askedU) return;
  if (!now) return box({ phase: "failed", said: UNREACHED });
  if (now.run && !now.run.done) return watchUpdate(now.boot, now.run.step);
  const r = await send("/update", [["act", "check"]], crypto.randomUUID());
  if (n !== askedU) return;
  box({ boot: now.boot, off: now.off, ...(r.ok ? { phase: "ready", check: r.check } : { phase: "failed", said: r.said ?? r.toast?.title }) });
};
const runUpdate = async (act) => {
  const { boot } = state.box;
  askedU++;
  box({ phase: "running", step: act === "update" ? "Updating Forge…" : "Restarting…", hand: [] });
  const r = await send("/update", [["act", act]], crypto.randomUUID());
  if (!r.ok && !r.lost) return box({ phase: "failed", said: r.said ?? r.toast?.title });
  watchUpdate(boot, state.box.step); // lost: the answer did not come, so the loop finds out what runs
};
const watchUpdate = async (boot, step) => {
  box({ phase: "running", step, boot });
  if (polling) return;
  polling = true;
  try {
    let result = null, missed = 0;
    for (;;) {
      const now = await updateState();
      if (now && now.boot !== boot) return restarted(result);
      if (now) {
        missed = 0;
        if (!now.run) return popUp({ phase: "failed", said: "Nothing ran. Try again." });
        if (now.run.done) return popUp({ phase: "failed", said: now.run.title, hand: now.run.hand });
        result = now.run.result ?? result;
        if (now.run.step !== state.box.step) box({ step: now.run.step });
      } else if (++missed >= 60) return popUp({ phase: "failed", boot: null, said: "Home does not answer. On its machine, look at " + HOME_LOG + "." });
      else if (missed === 2) box({ step: "Waiting for Home…" });
      await new Promise((r) => setTimeout(r, SECOND));
    }
  } finally { polling = false; }
};
// Another server answers. The page loads again for the new code of the app. Its toast is a sticky one, which a reload keeps, as it keeps what was typed in a row, on a track and in a chat (savedMap); only a Start work text is lost.
const restarted = (result) => {
  const { title, hand, bad } = result ?? { title: "Home restarted. Open Update to see what is left.", hand: [], bad: true }; // no result: this page slept while the work ended
  if (drafts.any()) return popUp({ phase: "reload", said: title, hand });
  say({ tone: bad ? "stop" : "done", title, text: hand.length ? "By hand: " + hand.join(" · ") : "", sticky: true });
  location.reload();
};
```

     `popUp` opens the box by itself, but never over a confirm or an open Start dialog:

```js
const popUp = (patch) => {
  if (!state.confirm && state.route.page !== "start") return box({ ...patch, open: true });
  box(patch);
  say({ tone: "stop", title: patch.said, text: [patch.phase === "reload" ? "Load the page again when your text is sent." : "", ...(patch.hand ?? [])].filter(Boolean).join(" · "), sticky: true });
};
```

     `watchUpdate` and `restarted` are `const`: they are used only after the module ran, so their order does not matter.
   - `onClick`: before the line for `button[data-open]`, take `const up = e.target.closest("button[data-update]")`; when there is one: `open` → `opener = up; return openUpdate();`, `reload` → `return location.reload();`, else `return runUpdate(up.dataset.update);`.
   - The dialog effect: add `let boxOpen = false;` beside `startOpen`, and in the effect after `inert` is set: `if (boxOpen && !box?.open) focusBack(); boxOpen = !!box?.open;` (`box` here is the state read by `App`). Add `box?.open` and `box?.phase` to its dependencies, so that a button that went with its phase gives the focus to the dialog's close button. With the box and Start sharing `opener`, one opened by itself has none: `focusBack` then takes the heading, which is right.
6. `home/page.js` CSS, in the list styles beside `.hfoot .rf` and in the media rules that are named:
   - `.hup` in the foot: `width:auto;height:28px;padding:0 6px;gap:6px;color:var(--f-mid)`, hover as `.rf`. `SLIM` hides `.hrail .tx`, so the narrow rail shows only the icon. Check that the wide rail (232 px) has room for the theme switch, Update and Refresh in one line; when it has not, drop `words` there and keep the icon.
   - `.htop .hup{display:none}`; between 640 and 899 px and up the rail has it. In `@media(max-width:639px)`: `.htop .hup{display:inline-flex;flex:none;width:44px;height:44px}` and `.hlist>.hfoot .hup{display:none}`.
   - `.upd dd{margin:0;overflow-wrap:anywhere}`, `.upd p{overflow-wrap:anywhere}`.
   - `.note [data-update]{margin-left:8px}` (an inline button wraps by itself).
   - No `style` attribute, no inline style (the page's content policy blocks it).
7. `home/layout-check.mjs`: pass a stand-in `update` to its `createApp` (state `{ boot: "b1", off: null, run: null }`; a check with `from`, `to`, four names in `will`, one long `hand` text with a long path in it, and one name in `same`; `running: () => false`; `start() {}`). Right after the loop `for (const width of [1650, 1280, 1100, 1099, 390])` add a walk at 1280 and at 390 px wide (set with `Emulation.setDeviceMetricsOverride`, keys with `Input.dispatchKeyEvent`, as the walks beside it do): load `/`, click the `button[data-update=open]` that is drawn (`offsetParent !== null`), wait for `.dlg [data-update=update]`, run the same `inPage` rules on it with the label `update`, take the screenshot when `--shots` is given, press Escape, and check that no `.dlg` is left and that the focus is on the button that opened it.
8. Docs, one short paragraph each: `home/docs/lists.md` (where the button is, and the phases of the box), `home/docs/keys.md` (Escape closes the box; the focus goes back), `home/README.md` after its text about `forge restart home`, and the root `README.md` after its line about `/forge:update` (Home's Update button does the same with no terminal).
9. Run the tests and `node home/layout-check.mjs --shots <a temporary folder>`, and look at the two pictures. Commit: `Home has an Update button that updates and restarts this machine's Forge`.

**Verify:** `node --test home/*.test.js && node home/layout-check.mjs`

## Not in this plan

A dot for new code, automatic updates, a restart of relay agents, and updates of other machines (the design's Cut list). The first use on the user's machine needs one `git pull` by hand: Home there has no button yet.

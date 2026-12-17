# Web Home: pick the agent kind and the model

Goal: Web Home's Start page shows every installed agent kind and lets the person pick a model of that kind; the ▾ menu on a step button and on Pause starts the step with one tap on an agent kind and model; a Home that runs on the relay passes the model on.

**Design:** `docs/decisions/2026-12-17-home-harness-model-pickers.md`

Branch: `feat/home-harness-model-pickers`

Verify the whole feature: `node --test home/*.test.js && env -u MUSTER_RELAY -u MUSTER_PANE bash scripts/test-engine.sh tests/test_relay.py tests/test_serve.py tests/test_relay_gate.py && bash hooks/glossary.test.sh`

Records followed: `docs/decisions/2026-12-02-agent-models.md` (model names, `<kind>-models:` lines), `2026-12-15-web-home-native-gaps.md` (the bare ▾), `2026-12-14-acp-relay.md` (pinned adapters, probes recorded in `gate.json`), `2026-12-13-remove-worktree-haiku.md`; `docs/learnings.md` lines 707 (radios, no `<select>`), 1038 (read what each adapter sends), 1043 (probe the joins: options, restart, registry), 1047 (engine tests run with `env -u MUSTER_RELAY -u MUSTER_PANE`).

Words: say "agent kind" and "model name" (GLOSSARY.md), never "harness" or "tier", in code, comments and page text. Before any change under `home/` read `home/AGENTS.md`; before any change under `engine/` read `engine/AGENTS.md`. No AI attribution in commits.

Line numbers in this plan are from the commit the branch started on; an earlier task moves them, so find each place by the quoted name or text. The tasks run in order, one at a time: each needs the ones before it (Tasks 4 and 5 change the same files).

Two terms used below. A **model name** is haiku, sonnet, opus or fable. A **model** is what an agent kind is started with: for Claude Code the model name itself, for codex, pi and omp the value its `<kind>-models:` line maps the name to (`omp-models: opus=openai-codex/gpt-6.2-sol`).

## Task 1
**The relay takes a model**

**Exists because:** `muster relay start` has no way to name a model, so a Home on the relay always starts the agent's default.

**Model:** sonnet

**Files:** `engine/muster/cli.py`, `engine/muster/relay.py`, `engine/muster/serve.py`, `engine/tests/fake_acp.py`, `engine/tests/test_relay.py`, `engine/tests/test_serve.py`, `engine/tests/contract/relay/list.json`, `docs/muster/reference.md`.

**Interface given:** `muster relay start --kind K --cwd D [--model M]` and `muster relay run --id I --kind K --cwd D [--load S] [--model M]`. `M` is passed to the agent as it is (no mapping in the engine). The registry file of a relay holds `"model": M` or `null`. `relay.adapter_argv(kind, model)` returns the argv list of the agent's adapter (Task 2 calls it).

**Steps, test first:**

1. In `engine/tests/fake_acp.py`, where it answers `session/set_mode` with `{}`, add `session/set_config_option`: answer the error `{"code": -32602, "message": "Invalid value for config option model: bad"}` when `params["value"] == "bad"`, else the result `{"configOptions": []}`. Give no answer at all when `params["value"] == "deaf"`. Keep the last `params` it was sent in a module-level `last_model_call = None`, and make the fake answer a later prompt that contains the word `MODEL` with the JSON of those params (or `none` when it got no such call); follow how the keyword `ENV` is handled there.
2. In `engine/tests/test_relay.py` add three tests, following `test_load_replays_the_old_session` (the `start(**kw)` fixture passes extra keyword arguments to `relay.serve_one`):
   - `test_a_model_is_set_once_the_session_exists`: `start(model="opus")`; a `MODEL` prompt answers with params equal to `{"sessionId": "s1", "configId": "model", "value": "opus"}`; the registry file has `"model": "opus"`; no `notice` event.
   - `test_a_refused_model_is_a_notice_and_the_relay_goes_on`: `start(model="bad")`; one `notice` event whose text is `model bad was not set: Invalid value for config option model: bad`; the relay reaches `idle`.
   - `test_no_model_sends_no_config_call`: `start()`; a `MODEL` prompt answers `none`; the registry file has `"model": None`.
   - `test_a_model_call_with_no_answer_is_a_notice_and_the_relay_goes_on`: `monkeypatch.setattr(relay, "MODEL_WAIT", 0.2)`, then `start(model="deaf")`; one `notice` event whose text is `model deaf was not set: the agent did not answer`; the relay reaches `idle`.
3. In `engine/tests/test_serve.py`: `World.thread_relay` builds `opts`, a dict from flag to value, out of the spawned `relay run` argv (it reads the words after `run` in pairs, so every flag must stay two words); extend its `kwargs` with `"model": opts.get("--model")`. Add `test_start_passes_the_model_and_restart_keeps_it`: a start request with `model="opus"` spawns an argv that holds `--model` followed by `opus`; after a restart of that relay (follow `test_restart_loads_the_old_session…` at line 174) the new argv holds both `--load` and `--model` followed by `opus`. Extend `test_the_start_command_sends_the_resolved_path` (line 227): with `--model opus` the request dict has `model == "opus"`; with no flag it has `model is None`. In the same file a test asserts `all(set(e) == set(listed[0]) for e in fixture)` against `engine/tests/contract/relay/list.json`: add `"model": null` after `"agent_pgid"` in every entry of that fixture, so the fixture and a real registry file keep the same keys.
4. Implement:
   - `cli.py` (the relay `run` and `start` parsers, lines 99-106): `p.add_argument("--model", default=None, help="the model the agent starts with; the agent's own when not given")` on both.
   - `relay.py` `verb` (line 633): for `start`, `request.update(kind=args.kind, cwd=…, model=args.model)` (keep the existing `cwd` expression).
   - `serve.py`: `start(request)` (line 150) reads `request.get("model")` and passes it to `launch`; `launch(id, kind, cwd, load=None, model=None)` (line 85) adds `argv += ["--model", model]` when `model`; `restart(entry)` (line 178) passes `model=entry.get("model")`.
   - `relay.py`: add the module constant `MODEL_BY_FLAG = ("omp",)  # these take the model on the command line, the others through session/set_config_option` beside `MODE` (line 30). `serve_one(id, kind, cwd, argv, load=None, strip=(), model=None)` and `Relay.__init__(self, id, kind, cwd, argv, load, strip, model=None)` keep `self.model`. `save` (line 219) and the missing-adapter registry dict in `run` (line 597) both write `"model"`. Add `def adapter_argv(kind, model=None)` that returns `[*ADAPTERS[kind], f"--model={model}"]` when `model` and `kind in MODEL_BY_FLAG`, else `list(ADAPTERS[kind])` (each `ADAPTERS` value is a list of argv words). `run(args)` (line 585) sets `argv = adapter_argv(args.kind, args.model)` in place of `argv = ADAPTERS[args.kind]` and passes `model=args.model` to `serve_one`. Add `MODEL_WAIT = 10  # seconds the model call may take: a model never stops a start` beside `START_WAIT`.
   - `open_session`, right after the `MODE` block (line 532) and in the same shape, for a new session and a loaded one alike:
```python
if self.model and self.kind not in MODEL_BY_FLAG:
    why = None
    try:
        answer = self.call_wait("session/set_config_option", {"sessionId": session, "configId": "model", "value": self.model},
                                min(deadline, time.monotonic() + MODEL_WAIT))
        if answer and "error" in answer:
            why = (answer["error"] or {}).get("message") or "the agent refused it"
    except TimeoutError:
        why = "the agent did not answer"
    if why:
        with self.lock:
            self.emit("notice", text=f"model {self.model} was not set: {why}")
```
     `self.call_wait(method, params, deadline)` (line 270) returns the agent's answer dict and raises `TimeoutError` at the deadline; `session` and `deadline` are the names the `MODE` block beside it already uses. The `except` here keeps a silent agent from ending the start: without it the `TimeoutError` reaches the handler that kills the relay.
5. `docs/muster/reference.md` lines 25 and 34: add `[--model <model>]` to both commands, and one sentence to the `start` row: "`--model` names the model the agent starts with; a model the agent refuses is a notice in the chat and the agent starts with its own."

**Verify:** `env -u MUSTER_RELAY -u MUSTER_PANE bash scripts/test-engine.sh tests/test_relay.py tests/test_serve.py`

## Task 2
**Prove the model call against the three real adapters**

**Exists because:** the call in Task 1 was read from the adapters' code, not seen on the wire; `docs/learnings.md` line 1038 records that this difference has cost a release before.

**Model:** sonnet

**Files:** `engine/tests/test_relay_live.py`, `engine/tests/contract/relay/gate.json`, `engine/tests/test_relay_gate.py`.

**Interface taken:** Task 1's `serve_one(…, model=…)`, `MODEL_BY_FLAG` and the notice text `model <M> was not set: <why>`.

**Steps, test first:**

1. In `engine/tests/test_relay_gate.py` add `test_every_relay_kind_home_offers_records_its_model_probe`: for each of `claude`, `pi`, `omp` in `gate.json`, the key `"model"` is `"pass"`. It fails now. `gate.json` is one object whose keys are the four kinds (`claude`, `codex`, `pi`, `omp`); each value is an object like `{"chat-allows-first": "pass", "chat-denies": "n/a", "home-answers-first": "pass", "hooks-fire": "pass", "cancel": null, "notes": "<one string of prose>"}`.
2. In `engine/tests/test_relay_live.py` (opt-in with `RELAY_LIVE=1`; read `engine/tests/conftest.py` first for what it hides) give `Live(id, kind, cwd, load)` a `model=None` argument: it runs `relay.adapter_argv(kind, model)` as the argv and passes `model=model` to `serve_one`, as `relay.run` does, and add `test_the_model_is_set` with one case per kind: claude with `haiku`; omp with `openai-codex/gpt-6-luna`; pi with `<provider>/<model>` made from the first two columns of the first line after the header line that `pi --list-models` prints. Each case: the relay reaches `idle`, and no `notice` event text starts with `model `. Add a refusal case for claude with the model `no-such-model-x`: one notice that starts with `model no-such-model-x was not set:`, and the relay still reaches `idle`. Add a load case for claude: start with `haiku`, end it, start again with `load=<its session id>` and `model="haiku"`: `idle`, no model notice.
3. Run `RELAY_LIVE=1 env -u MUSTER_RELAY -u MUSTER_PANE bash scripts/test-engine.sh tests/test_relay_live.py` on this machine. It needs the three agents' logins and the network, so it is not this task's Verify. If it cannot run here (no network, a missing login, `pi --list-models` prints no model), leave `gate.json` as it is, stop and report what was missing: this task's Verify then fails, and that is the true state.
4. Record the result in `gate.json`: add `"model": "pass"` to `claude`, `pi` and `omp` and `"model": "n/a"` to `codex`, and append to each `notes` one sentence saying what was sent and what was seen, with the adapter's version and the date, in the style of the notes already there. Write `"pass"` only for a kind whose cases passed. If a case fails, do not change the call to make it pass: stop and report the adapter's exact answer.

**Verify:** `env -u MUSTER_RELAY -u MUSTER_PANE bash scripts/test-engine.sh tests/test_relay_gate.py`

## Task 3
**Home knows each agent kind's models, and its relay adapter passes one on**

**Exists because:** the page must list an agent kind's own models, and `open` in `home/relay.js` drops the model today.

**Model:** sonnet

**Files:** `home/model.js`, `home/model.test.js`, `home/relay.js`, `home/relay.test.js`, `home/load.js`, `home/load.test.js`.

**Interface given** (exported from `home/model.js`; put the first two right after `modelFor` at line 176, and `buildModel` right after `modeOf` at line 385, since it uses `setting`):

```js
// The model names an agent kind offers, each with the text the page shows for it: Claude Code its four names; codex, pi and omp the names on
// their <kind>-models: line, shown as the model each maps to without its provider. []: the kind offers none (no line, or an unknown kind).
export const MODEL_NAMES = ["haiku", "sonnet", "opus", "fable"];
export function modelsOf(key, text) {
  if (key === "claude") return MODEL_NAMES.map((name) => ({ name, label: name }));
  return MODEL_NAMES.map((name) => ({ name, model: modelFor(key, name, text) })).filter((m) => m.model).map(({ name, model }) => ({ name, label: model.split("/").pop() }));
}
// The dev-loop file's build-model, when it is a model name; else null.
export const buildModel = (text) => setting(text, "build-model", MODEL_NAMES);
```

`core.devLoop(root, on, script)` in `home/load.js` (line 268) returns `{ buildWith, fileMode, text }`: add `text`, the string `devLoopText` gave.

**Steps, test first:**

1. `home/model.test.js`, after the `modelFor` test at line 1319 and with the same kind of text literal: `modelsOf("claude", null)` is the four names with `label === name`; `modelsOf("omp", "omp-models: opus=openai-codex/gpt-6.2-sol haiku=openai-codex/gpt-6-luna\n")` deep-equals `[{ name: "haiku", label: "gpt-6-luna" }, { name: "opus", label: "gpt-6.2-sol" }]` (the order of `MODEL_NAMES`, not of the line); `modelsOf("pi", "omp-models: haiku=x\n")` is `[]`; `modelsOf("claude-alt", "omp-models: haiku=x\n")` is `[]`; `buildModel("build-model: opus\n")` is `"opus"`; `buildModel("build-model: gpt-9\n")` and `buildModel(null)` are `null`.
2. `home/relay.test.js` line 41 ("open: start, then send the task as one argument"): with `argv: ["claude", "--model", "opus"]` the first call is now `["muster", "relay", "start", "--kind", "claude", "--cwd", "/w", "--model", "opus"]`; add a case with `argv: ["claude"]` whose first call is `["muster", "relay", "start", "--kind", "claude", "--cwd", "/w"]`.
3. `home/load.test.js`, the test "devLoop: reads through cat then bash; a failed cat runs no bash" (line 341): its `deepEqual` expects `{ buildWith: model.buildWith(text), fileMode: model.modeOf(text), text }`.
4. Implement the three exports and the `text` field (`modelFor(key, name, text)` at line 177 returns the name itself for `claude`, the mapped model for `codex`, `pi` and `omp`, and `null` for an unknown key, a missing `<key>-models:` line or a name not on it). In `home/relay.js` `open` (line 36): `const i = argv.indexOf("--model"), model = i > 0 ? argv[i + 1] : null;` and add `...(model ? ["--model", model] : [])` to the end of the `relay start` arguments (`withModel` in `model.js` always writes the model as the two arguments `--model X`). Replace the comment above `open` with: `// The model of argv (withModel wrote it as --model X) goes to the relay; every other flag of argv is dropped.`

**Verify:** `node --test home/model.test.js home/relay.test.js home/load.test.js`

## Task 4
**Start page: a visible agent kind row and a model row**

**Exists because:** the agent menu at the foot of the Start dialog is cut off after its first line (`.dlg` has `overflow:hidden`), so only Claude Code can be picked there, and no model can be picked at all.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js`, `home/start.test.js`, `home/server.test.js`.

**Interfaces taken:** `modelsOf`, `buildModel` (Task 3, import them from `./model.js` where needed); `core.devLoop(root, null, script)` resolving to `{ buildWith, fileMode, text }` or `null` (Task 3); `core.openAgent(path, task, { agent, on, model, script })`, which already turns a model name into the agent kind's model when `script` is given (`home/load.js` line 275). `script` is the `createApp` option of that name in `server.js`.

**The form's new fields.** `agent` (as today, now radios in a `segs` row), `custom` (the empty string for Default, `1` for Custom), and one radio group per agent kind that offers models, named `model.<key>` (`model.claude`, `model.omp`), whose values are model names.

**Steps, test first:**

1. `home/start.test.js`. The fake seeds claude and codex as installed (`home/fake.js` line 63). `setup(over, run)` (line 8) makes the app with `script: "/x/dev-loop.sh"`; the dev-loop text is what the fake exec answers for `cat` and then `bash` (the test "openAgent with a model name: the kind's model, and a failed read still opens" in `home/load.test.js` shows the two answers). Find a test in this file that already gets a mode from the dev-loop file and fake the text the same way, with the lines `build-model: opus` and `codex-models: haiku=gpt-6-luna opus=gpt-6.2-sol` in the tests that need them. Change and add:
   - The test at line 238 ("Where and How much are segments…"): also assert the page holds `<input type="radio" name="agent" value="claude" checked>`, holds no `<details class="menu">`, holds `name="custom" value="" checked`, `name="model.claude" value="opus" checked` and `name="model.codex" value="opus" checked`, and holds the text `gpt-6.2-sol`.
   - New "an agent kind with no models line shows the reason": with no `codex-models` line the page holds no `name="model.codex"` and holds `Codex has no codex-models line in .claude/dev-loop.md. It starts with its own model.`
   - New "a draft shows why a Sandboxed run takes no model": GET /start with a draft holds `A Sandboxed run from a draft uses the engine's model.`; GET /start without a draft does not.
   - The tests at lines 205-223 (`keepsAll`, and the default for a value that is no choice): add `custom: "1"` and `"model.codex": "haiku"` to the typed input and expect `name="custom" value="1" checked` and `name="model.codex" value="haiku" checked`; `"model.codex": "x"` gives `name="model.codex" value="opus" checked` (the build-model).
   - New POST /start tests, following the test at line 249 (they assert `f.opened[0].argv`): `agent=claude&custom=1&model.claude=sonnet` opens `["claude", "--model", "sonnet"]`; `agent=codex&custom=1&model.codex=opus` opens an argv that ends with `"--model", "gpt-6.2-sol"`; `agent=claude&custom=&model.claude=sonnet` opens an argv with no `--model`; `agent=claude&custom=1&model.claude=gpt-9` opens nothing, and the page it leads to says `Claude Code has no model gpt-9.` and keeps the form's values; a Sandboxed start from a draft with `custom=1&model.claude=sonnet` records, in the fake's `f.calls`, a `muster launch` command with no `--model` word.
   - `home/server.test.js` line 642 ("GET /start still has its named agent menu with one radio checked"): rename it "GET /start has one agent kind radio checked"; it asserts exactly one `name="agent"` radio is `checked` and no `<details class="menu">`.
2. `home/page.js`:
   - In `agentMenu` (lines 246-250) delete the labelled form: the last `return` (the one with `<details class="menu">`, `id="ag…"` and the `:has(#ag…)` style) and the `def` parameter. The bare form (`agentMenu(kinds)`, the `<details class="menu pick">` one) and its use in `server.js` stay exactly as they are; Task 5 replaces them.
   - `startPage(view)` (it already reads `kinds`, `def`, the agent kind picked first, `draft` and `typed`, what a failed start sent, from `view`) takes two more view fields: `models` (an object from agent kind key to the list `modelsOf` gave) and `build` (a model name or `null`). Delete `const agents = agentMenu(kinds, def);` (line 269) and the `${agents}` after the Start button. Before the `<div class="sect line">` footer put one section, built from these parts (written here as a sketch; produce it with template strings as the rest of `startPage` does, every value through `esc`):
```
<div class="sect two">
  <div><h2>Run with</h2> segs(kinds.map((a) => [a.key, a.name, ""]), "agent", def.key) </div>
  <div class="mcol"><h2>Model</h2> segs([["", "Default", ""], ["1", "Custom", ""]], "custom", typed.custom === "1" ? "1" : "")
    for each kind a whose models[a.key] is not empty:  <div class="mk" data-k="KEY"> segs(models[a.key].map((m) => [m.name, m.label, ""]), "model." + a.key, PICKED) </div>
    for each kind a whose models[a.key] is empty:      <p class="mnone" data-k="KEY">NAME has no KEY-models line in .claude/dev-loop.md. It starts with its own model.</p>
    when view.draft is set:                            <p class="mdraft">A Sandboxed run from a draft uses the engine's model.</p>
  </div>
</div>
<style> the per-kind rules below </style>
```
     `segs(list, name, on)` (line 240) takes a list of `[value, label, hint]` and returns `<div class="seg">` with one radio per entry, the one whose value equals `on` checked. `KEY` and `NAME` are the kind's `key` and `name`. `PICKED` is `typed["model." + a.key]` when the kind offers that name, else `build` when the kind offers it, else the kind's first name. `segs` also writes a `seg-hint` paragraph and a style rule per entry; with the empty hint text they show nothing, and that is fine.
   - CSS. Static rules, added to the `CSS` string right after the `.seg-hint` rule (line 69):
```
.sect.two{display:grid;grid-template-columns:1fr 1fr;gap:6px 16px}.sect.two>div{display:flex;flex-direction:column;gap:6px;min-width:0}
.mk,.mnone,.mdraft{display:none}.mnone,.mdraft{margin:0;font-size:12px;color:var(--muted)}
form.start:has(input[name=way][value=sandboxed]:checked) .mdraft{display:block}
form.start:has(input[name=way][value=sandboxed]:checked):has(.mdraft) .mcol .seg{opacity:.45;pointer-events:none}
```
     In the `@media(max-width:520px)` block (line 115) add `.sect.two{grid-template-columns:1fr}`. The per-kind rules go in the `<style>` after the section, one set per kind, with `K` the escaped key:
```
form.start:has(input[name=agent][value="K"]:checked):has(input[name=custom][value="1"]:checked) .mk[data-k="K"]{display:block}
form.start:has(input[name=agent][value="K"]:checked) .mnone[data-k="K"]{display:block}
```
     and, only for a kind that offers no models: `form.start:has(input[name=agent][value="K"]:checked) .mcol>.seg{opacity:.45;pointer-events:none}`.
3. `home/server.js`:
   - GET /start (line 461), where `dl` is already awaited: `const text = dl?.text ?? null, models = Object.fromEntries(kinds.map((a) => [a.key, modelsOf(a.key, text)]));` and pass `models` and `build: buildModel(text)` in the `startPage` view.
   - POST /start (line 491), after `agent` is known and where `dl` is already awaited for the mode: `const name = form.get("custom") === "1" ? form.get("model." + agent.key) || null : null;`. When `name` is set and `modelsOf(agent.key, dl?.text ?? null)` has no entry with that name: `return back(agent.name + " has no model " + name + ".");` before anything is started. Pass `{ agent, on: null, model: name, script }` to both `core.openAgent` calls (the draft with Full access, and the issue or scratch start). `core.draftRun` gets no model.
4. Run `node --test home/*.test.js` and fix any other test that held the old Start menu.

**Verify:** `node --test home/start.test.js home/server.test.js`

## Task 5
**The ▾ menu starts the step with one tap on an agent kind and model**

**Exists because:** the ▾ holds radios that must be picked before the step button is pressed, which nobody can tell from the page, and it offers no model; in the Done lane the open menu is drawn under the next rows.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js`, `home/actions.js`, `home/home.js`, `home/live.js`, `home/start.test.js`, `home/track.test.js`, `home/live.test.js`.

**Interfaces taken:** `modelsOf` (Task 3); `core.devLoopText(root, on, script)` resolving to the dev-loop text or `null` (`home/load.js` line 263); `script`, the `createApp` option.

**The form's new field.** Each button of the menu is `<button name="pick" value="KEY:NAME">` (`NAME` empty for the agent kind's own model), inside the step's own form, so the browser sends `pick` only when that button was pressed. The step button itself sends no `pick`: the default agent kind with the step's own model, as today. A `pick` that names no installed kind, or a model name that kind does not offer, is refused (the design: the server "refuses any other value"). The `agent` field is no longer read by `/next` and `/pause`.

**Steps, test first:**

1. Tests. Where models matter, make the fake dev-loop output hold `codex-models: haiku=gpt-6-luna`.
   - `home/start.test.js` line 260 ("GET / puts the agent menu in the step's form only, and keeps the reload tag"): the `/next` form holds `<details class="menu pick">`, `<button name="pick" value="claude:">Default</button>`, `value="claude:opus"`, `value="codex:haiku"` and the text `gpt-6-luna`, and no `type="radio"`; the `/refresh`, `/archive`, `/retry` and `/focus` forms hold no menu; `name="forge-refresh"` is still in the page.
   - Line 269 ("with one installed agent kind there is no menu"): reverse it and rename it "with one installed agent kind the menu still offers its models": with only claude installed the `/next` form holds `<details class="menu pick">` and `value="claude:haiku"`.
   - Line 249 ("POST /next starts the agent the person picked, and the default for none or an unknown one"): `pick=codex:haiku` opens an argv that starts with `codex` and ends with `"--model", "gpt-6-luna"`; `pick=codex:` opens codex with no `--model`; `pick=codex:fable` (a name codex does not offer) and `pick=nope:` each open nothing, and the page they lead to says `That agent or model is not offered. Try again.`; no `pick` opens the default agent kind with no `--model`.
   - Line 175 ("Remove worktree starts its agent on haiku…"): unchanged with no `pick`; add `pick=claude:opus` on the same form, which opens `["claude", "--model", "opus"]`, and `pick=claude:`, which opens `["claude", "--model", "haiku"]`.
   - `home/track.test.js` line 333 ("Pause and the step on the Track page carry the agent menu with nothing picked"): both the `/next` and the `/pause` form hold `<details class="menu pick">` with `name="pick" value="claude:"` and `value="codex:"`, and no `type="radio"`. Line 342 ("Pause starts the agent the person picked…"): send `pick=codex:haiku` and expect an argv that starts with `codex` and ends with `"--model", "gpt-6-luna"`.
   - `home/live.test.js`: the fake `querySelector` keys on the exact string `"details.menu.pick[open], .pick input:checked"`; change that key to `"details.menu.pick[open]"` in the fake and wherever the test at line 86 ("a busy page swaps nothing and shows the New data pill") relies on it.
2. `home/page.js`: replace `agentMenu` and the comment block above it (lines 243-245) with:
```js
// The ▾ of a step and of Pause: a row per installed agent kind and a button per model it offers (rows: [{ key, name, models: [{ name, label }] }]).
// Each button starts the step at once with that kind and model; the step's own button starts the default kind. No radios: a form sent by the step
// button has no pick. No <select> either: each browser draws its own arrow on one.
// ponytail: the menu opens downward (.pop.down.r); a row at the foot of the page can need a scroll to see it.
export const pickMenu = (rows) => `<details class="menu pick"><summary class="btn icon" title="Run with another agent or model" aria-label="Run with another agent or model">${icon("chevron-down")}</summary><div class="pop down r grid">${rows.map((a) => `<b>${esc(a.name)}</b><span>${[{ name: "", label: "Default" }, ...a.models].map((m) => `<button name="pick" value="${esc(a.key + ":" + m.name)}">${esc(m.label)}</button>`).join("")}${a.models.length ? "" : `<i>no ${esc(a.key)}-models line</i>`}</span>`).join("")}</div></details>`;
```
   Update every import of `agentMenu` (`home/server.js` line 11) to `pickMenu`. CSS, added right after the `.pop` rules (line 43): `.pop.grid{display:grid;grid-template-columns:auto 1fr;gap:6px 12px;align-items:center;padding:10px 12px;min-width:0;width:max-content;max-width:calc(100vw - 24px)}.pop.grid b{font-size:12px;white-space:nowrap}.pop.grid span{display:flex;flex-wrap:wrap;gap:4px;align-items:center}.pop.grid button{height:26px;padding:0 8px;font-size:12px}.pop.grid i{font-style:normal;font-size:12px;color:var(--muted)}[data-row]:has(details.menu[open]){position:relative;z-index:3}` (the last rule is the Done lane fault: the open menu's row is lifted above the rows after it). In the `@media(pointer:coarse)` block (line 116) add `.pop.grid button{height:36px;font-size:14px}`. In the `@media(max-width:520px)` block (line 115) add `.pop.grid{position:fixed;left:12px;right:12px;top:auto;bottom:12px;width:auto;max-width:none}`: on a phone the menu is a sheet at the foot of the screen, because a grid that hangs from the ▾'s right edge would run off the left edge there. The `typing` regular expression (line 138) already leaves `<details class="menu pick">` out: keep it.
3. `home/server.js`, inside `createApp`:
   - A memo of the dev-loop text, because the rows are drawn by synchronous code:
```js
// ponytail: the dev-loop text of a repository is read again after 60 s, so a changed <kind>-models line shows in the ▾ up to a minute late. A file watch when that hurts.
const loops = new Map(); // root -> { at, text }
const loopText = async (root) => {
  const c = loops.get(root);
  if (c && Date.now() - c.at < 60000) return c.text;
  const text = root ? await core.devLoopText(root, null, script).catch(() => null) : null; // root: only ever hereOf(...)?.root, one of the server's own repositories
  loops.set(root, { at: Date.now(), text });
  return text;
};
```
   - `pick` (line 112) becomes `const pick = (text) => pickMenu(kindsNow().map((a) => ({ key: a.key, name: a.name, models: modelsOf(a.key, text) })));` (drawn also with one kind). Its callers are the three `pick()` calls: two in `actions` and one in `trackView` (the Pause form). Read the text inside the two functions that draw rows, so that every caller of them (the GET pages, the stream's `draw`, and POST `/doc`'s redraw) gets the same menu: at the top of `homeView` and of `trackView` add `const text = await loopText(here?.root ?? null);`, change `actions` to `const actions = (here, extra = {}, text = null) => (lane, row) => {…}` with `pick(text)` inside, call it as `actions(here, {}, text)` in `homeView` and `actions(here, extra, text)` in `trackView`, and use `pick(text)` for the Pause form. `here` always comes from `hereOf`, which gives only a repository in `core.repos`.
   - `picked` (line 113) is replaced by `pickedOf` (a new name: the GET `/backlog` handler has a local `picked`):
```js
// The agent kind and model name of the ▾ button that sent the form; { agent: null, model: null } for the step's own button or a value that is no choice (the loader core then picks).
// refused: the form named a kind that is not installed or a model name that kind does not offer.
const pickedOf = async (form, here) => {
  if (!form.has("pick")) return { agent: null, model: null };
  const [key, name = ""] = form.get("pick").split(":"), agent = kindsNow().find((a) => a.key === key) ?? null;
  if (!agent || (name && !modelsOf(agent.key, await loopText(here?.root ?? null)).some((m) => m.name === name))) return { refused: "That agent or model is not offered. Try again." };
  return { agent, model: name || null };
};
```
     POST `/next` and POST `/pause` (find both with `grep -n 'agent: picked(form)' home/server.js`) each do, right after their `const here = hereOf(form)` line, `const p = await pickedOf(form, here); if (p.refused) return gone(p.refused);` and pass `agent: p.agent, model: p.model, script` in the options of `core.step` and `core.pause` in place of `agent: picked(form)`. The form's `repo` value is never used as a path: `hereOf` maps it to one of the server's own repositories. `core` is the loader core; its `step` and `pause` are the functions in `home/actions.js` that step 4 changes.
4. `home/actions.js`: `step` (line 203) takes `model = null` in its options and opens with `model: model ?? s.model`; `pause` (line 193) takes `model = null` and `script = null` and calls `this.openAgent(it.path, { skill: "pause" }, { agent, on, track: it, model, script })`.
5. `home/home.js` line 78 and `home/live.js` line 10: drop `, .pick input:checked` from the selector; fix the comments at `home.js` line 13 and `live.js` line 9 where they name a picked menu.
6. Run `node --test home/*.test.js` and fix any other test that held the old menu's radios (`home/row-action.test.js` and `home/server.test.js` are the likely ones).

**Verify:** `node --test home/start.test.js home/track.test.js home/live.test.js home/home.test.js home/server.test.js`

## Task 6
**Pictures of every menu, and the notes for the next agent**

**Exists because:** both faults this work fixes (a menu cut off by the dialog, a menu drawn under the rows) pass every test in `home/`; only a look at the drawn page finds them.

**Model:** sonnet

**Files:** `home/AGENTS.md`. The pictures go to the pull request, not into the repository.

**Steps:**

1. If `/opt/homebrew/lib/node_modules/playwright` does not exist, stop and report: the pictures are this task. Start this branch's Home on a spare port (it also takes the next port, 8812, for the tailnet), beside the installed one and on the relay as the installed one runs: from the worktree root, `node home/server.js --port 8811 --multiplexer relay` in the background. If it refuses to start, read the installed service's arguments with `plutil -p "$HOME/Library/LaunchAgents/com.forge.home.plist"` and `home/AGENTS.md` for what each flag needs. Stop it by its process id when done. `<root>` below is the main checkout: `dirname "$(git rev-parse --path-format=absolute --git-common-dir)"`.
2. With Playwright (`require("/opt/homebrew/lib/node_modules/playwright")`, `chromium.launch()`; keep the script outside the repository), at 1280×800 and at 390×844, open: (a) `http://127.0.0.1:8811/start?repo=<root>`, and for each agent kind click its label in `form.start .sect.two` and then the `Custom` label; (b) `http://127.0.0.1:8811/?repo=<root>`, open the `Done this week` list (set `open` on the `<details>` around it) and open the first `details.menu.pick` in it; (c) the first `a[href^="/track"]` on Home whose page holds a `details.menu.pick`, and open that menu. In each state, for every `label` and `button` that is visible inside `form.start .sect.two` or inside the open `.pop.grid`: call `scrollIntoView({ block: "nearest" })`, then assert that `document.elementFromPoint` at the centre of its box is that element or inside it. Take a screenshot of each state.
3. A failed assertion is a fault to fix in the CSS of `home/page.js` (the Track rail is the likely place: under 820px wide the ▾ sits near the left edge); run `node --test home/*.test.js` again after a fix. A fix must leave the 1280×800 pictures of Home and Start as they are. If no such fix makes every button reachable, stop and report with the picture: the design names no second layout.
4. Save the screenshots in a folder outside the repository. In the pull request's description list each state, what was asserted and that it passed; give the human the pictures with the harness's file tool when it has one, else name the folder in the final report. Each picture gets one line that says where to look.
5. `home/AGENTS.md`: replace the passage that starts with the words "Agent picker:" and ends with the words "the loader core's own pick." with this text:

   Agent and model picker: `pickMenu` in `page.js` is the ▾ in each `/next` form and the Pause form: a row per installed agent kind and a button per model it offers (`modelsOf` in `model.js`, from the dev-loop file's `<kind>-models:` lines; the server keeps that text for 60 s, `loopText`). A button is `name="pick" value="<kind>:<model name>"` and starts the step at once; `/next` and `/pause` take only a kind in `kindsNow()` and a name that kind offers, a form with no `pick` is the loader core's own pick, and any other value is refused. `typing` leaves the menu out so Home keeps its reload tag, and an open menu holds a live swap back (`busy` in `live.js`). The Start page has no popup: its agent kinds and models are `segs` rows (`agent`, `custom`, `model.<kind>`), because a popup at the foot of the dialog is cut off by `.dlg`'s `overflow:hidden`. Under the relay the model reaches the agent through `muster relay start --model`.

**Verify:** `grep -q 'pickMenu' home/AGENTS.md && bash hooks/glossary.test.sh home/AGENTS.md`

## Not in this plan

A model list read from the adapter, a remembered pick, a model picker on Reply, Try again or the chat, Codex under the relay, and `--model` for a Sandboxed draft run: the design's **Cut and why** says why for each.

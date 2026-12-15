# Home says clearly whose move it is

Goal: both Homes (web `home/`, native `herdr/mods/forge/main.js`) show whose move each piece of work is, keep its state in view, show messages as toasts, and web Home gets a usable chat, scripts, and a typed code before a Release.

**Design:** `docs/decisions/2026-12-15-home-clarity-redesign.md`

Branch: `feat/home-clarity-redesign`

Verify the whole feature: `node --test herdr/mods/forge/*.test.js home/*.test.js && bash scripts/test-engine.sh tests/test_release_code.py tests/test_cli.py tests/test_configure.py && bash hooks/glossary.test.sh`

Rules for every task (each task is read alone, so each repeats what it needs, but these hold everywhere):

- Read `AGENTS.md`, and before a change under `home/` read `home/AGENTS.md`, under `herdr/mods/forge/` read `herdr/mods/forge/AGENTS.md`, under `engine/` read `engine/AGENTS.md`.
- The pictures and the CSS they were drawn with are in `docs/decisions/2026-12-15-home-clarity-redesign-mock/`. Open the PNG a task names with your Read tool and build to it. `m.css` there is the reference CSS; it is dark only and its class names are a sketch, not a contract.
- No build step, no new package. No AI attribution in a commit message.
- Use the words of `GLOSSARY.md`; `bash hooks/glossary.test.sh <path>` checks a file.
- Followed: `docs/decisions/2026-12-06-web-home.md` (the lock; `load.js` loads, `home/` draws; each form names `repo`), `2026-12-13-home-engine-actions.md` (engine actions run in the loader core), `2026-12-11-web-home-keeps-its-place.md`, `2026-12-02-muster-configure.md`; `docs/learnings.md` lines 23 and 115 (`min_w(0)`), 41 (a missing import throws only at render), 113-117 (Popover), 195 (a command that reads stdin hangs on a tty), 571 (a yes over a failed read), 969 (code after an await goes inside `cx.spawn`), 1030 (the `WIRED` table).

## Task 1
**The engine keeps a release code and checks one**

**Exists because:** web Home must check a typed code before a Release, and Jason sets and changes that code with `muster configure`; without this there is no code to check.

**Model:** sonnet

**Files:** `engine/muster/release_code.py` (new), `engine/muster/cli.py`, `engine/muster/configure.py`, `engine/tests/test_release_code.py` (new), `engine/tests/test_cli.py`, `engine/tests/test_configure.py`, `docs/muster/reference.md`, `docs/muster/setup.md`.

**Interfaces given:** the file `<muster home>/release-code` (`config.home() / "release-code"`), one line `scrypt$16384$8$1$<salt hex>$<hash hex>`; the command `muster release-code check`, which reads one line from stdin (the code, the trailing newline removed) and exits 0 when it matches, 1 when it does not, 2 when no code is set or stdin is a terminal, 3 when the check itself failed (so that a crash is never read as a wrong code). It prints nothing on 0 and 1. On 2 it prints `muster release-code check: no release code is set; run muster configure` (or `...: give the code on stdin` for a terminal) to stderr.

**Steps, test first:**

1. Write `engine/tests/test_release_code.py`, with the `standalone_home` fixture of `engine/tests/conftest.py` and `cli.standalone([...])` as `tests/test_contract.py::test_plan_check_exit_codes` does, stdin by `monkeypatch.setattr("sys.stdin", io.StringIO("..."))`. Tests: (a) with no file and stdin set to `io.StringIO("x\n")`, `cli.standalone(["release-code", "check"])` returns 2 and stderr names `muster configure` (`check` looks for the file before it reads stdin); (b) after `release_code.set_code("orchid-7")`, stdin `orchid-7\n` returns 0 and stdin `orchid-8\n` returns 1; (c) the file's mode is `0o600` and its text holds neither `orchid-7` nor a newline-free copy of it; (d) `set_code` twice with the same code writes two different lines (a new salt), and the second code replaces the first; (e) a file with a broken line returns 2; (g) stdin that is not valid UTF-8, or any error inside `check`, returns 3 and prints `muster release-code check: could not check the code` to stderr; (h) `set_code` leaves no `release-code.tmp` file behind; (f) `release-code check` works with no `config.toml` in the home.
2. Write `engine/muster/release_code.py`: `path()`, `set_code(code: str) -> None` (salt `os.urandom(16)`, `hashlib.scrypt(code.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)`; write the line to `release-code.tmp` beside it with `os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)` and `os.chmod(tmp, 0o600)`, then `os.replace(tmp, path)`, so a reader never sees half a line; make the home with `mkdir(parents=True, exist_ok=True)`), `matches(code: str) -> bool | None` (None: no file or a broken line; compare with `hmac.compare_digest`), and `check(args) -> int` as the interface says, in this order: no file or a broken line: 2; `sys.stdin.isatty()`: 2 (never read a terminal); read `sys.stdin.buffer.readline()` and decode it as strict UTF-8; compare. The whole body is inside `try/except Exception`, which returns 3.
3. In `engine/muster/cli.py`: add `"release-code": ("release_code", "check")` to `SUBCOMMANDS`, a parser `release-code` with the one subcommand `check` (the pattern of `plan check`, lines 127-131), and dispatch it in `standalone()` before `config.load_file()`, the way `configure` is, so it needs no `config.toml`. In `engine/tests/test_cli.py` add the entry to `WIRED` (line 90) and `["release-code", "check"]` to the `test_parser_accepts` list (line 19).
4. In `engine/muster/configure.py`: add `password(self, message)` to `Questions` (`questionary.password(message).unsafe_ask()` in the style of its `text` method). At the end of `ask_all`, ask `ask.password("release code for web Home's Release (6 characters or more): blank keeps the one there is")`; a non-blank answer shorter than 6 characters is asked again; put a non-blank answer in `values["release_code"]`. In `main`, pop `release_code` from the values before the `config.DEFAULTS` filter (line 130) and before the `if not values:` check that prints `nothing changed`, so it never reaches `config.toml` or its backup and a change of the code alone is not skipped. `main` today asks one confirm, `Write {path}?`: when a code was given, the confirm's message gains the line `release code: (changed)` (never the code). After a yes: when other values changed, write `config.toml` and its `.bak` as today; when only the code changed, skip `apply`, the `.bak` copy and the write of `config.toml`; in both cases call `release_code.set_code(code)` and print `release code set`. Return 0.
5. In `engine/tests/test_configure.py` (its `Script(*answers)` class; give `Script` a `password` method that returns the next answer): (a) a blank answer leaves no `release-code` file and the other steps behave as before; (b) answer `orchid-7` writes the file, `release_code.matches("orchid-7")` is True, and `config.toml` does not contain `orchid`; (c) only the code changed: no `config.toml.bak-*` file appears; (d) answers `abc` then `orchid-7` end with the code `orchid-7`. Every existing test there gets one more blank answer at the end of its script.
6. `docs/muster/reference.md` line 16 table: add the row `muster release-code check` (run by: web Home; reads a code on stdin; exit 0, 1 or 2). `docs/muster/setup.md` near line 27: one sentence that `muster configure` asks for the release code, that web Home asks for it before a Release, and that running `muster configure` again changes it.
7. Run `cd engine && uv run ruff check muster tests` and fix what it prints.

**Verify:** `bash scripts/test-engine.sh tests/test_release_code.py tests/test_cli.py tests/test_configure.py`

## Task 2
**Web Home can ask the engine if a code is right, and stops after five wrong ones**

**Exists because:** the server needs one function that checks a typed code without the code ever being an argument, and a script that guesses must be stopped; without this Task 3 has nothing to call.

**Model:** sonnet

**Files:** `home/adapter.js`, `home/release-code.js` (new), `home/release-code.test.js` (new), `home/adapter.test.js`.

**Interfaces taken:** `muster release-code check` (code on stdin; exit 0 right, 1 wrong, 2 none set). `run(cmd, args, {cwd, on, timeout})` in `home/adapter.js` line 11, which resolves `{code, stdout, stderr}` and today ends stdin at once (line 19: `child.stdin?.end();`).

**Interfaces given:** `run` takes a new option `input` (a string): `child.stdin?.end(input ?? undefined)`. `home/release-code.js` exports `makeCheck(exec, now = Date.now)`, which returns `async (code) => "ok" | "wrong" | "unset" | "locked" | "failed"`. The adapter object that `home/adapter.js` builds gains `checkCode`, made with `makeCheck` over its own `exec`.

**Steps, test first:**

1. `home/release-code.test.js` (plain `node:test`, a fake `exec` that records calls and returns a set `{code}`): (a) exit 0 gives `"ok"`, and the call was `exec("muster", ["release-code", "check"], { input: "orchid-7\n", timeout: 10000 })` (10 s: the limit for a machine under load; the hash itself takes well under a second): assert the code is in no element of the args; (b) exit 1 gives `"wrong"`; (c) exit 2 gives `"unset"`; (d) any other exit (3 is the engine's own "could not check"), or a throw, gives `"failed"` and does not count as a wrong code; (e) a code that is not a string, is empty, or holds a newline gives `"wrong"` and `exec` is not called and it does not count; (f) five `"wrong"` results inside 15 minutes: the sixth call gives `"locked"` without calling `exec`, even with the right code; with `now` moved 15 minutes and 1 ms past the fifth wrong one, the right code gives `"ok"`; (g) an `"ok"` empties the count of wrong ones.
2. Write `home/release-code.js`: keep the times of wrong results in an array in the closure; drop those older than `15 * 60 * 1000` ms at each call; `locked` when 5 remain. No `node:` import is needed.
3. `home/adapter.js`: the `input` option as above; add `checkCode: makeCheck(exec)` beside `digest` (line 36). In `home/adapter.test.js` add one test that `run("cat", [], { input: "abc" })` resolves with `stdout` `abc`. Add one test in `home/adapter.test.js` that the adapter object the server uses (`nodeAdapter()`, or the name `adapter.js` exports for it) has a function `checkCode`: the loader skips the code when an adapter has none, so web Home's adapter must never lose it. `home/fake.js` needs no change: `fakeCore` already records each call's `opts` (a test reads `calls[i].opts.input`) and spreads its `over` argument into the adapter (a test passes `{ checkCode }` there).

**Verify:** `node --test home/release-code.test.js home/adapter.test.js`

## Task 3
**A Release from web Home needs the code**

**Exists because:** this is the control that lets pages load scripts: without it a script in the page can tap Release now.

**Model:** sonnet

**Files:** `herdr/mods/forge/load.js`, `herdr/mods/forge/load.test.js`, `home/server.js`, `home/page.js`, `home/answer.test.js`, `home/fake.js`, `home/AGENTS.md`, `AGENTS.md`.

**Interfaces taken:** the adapter's optional `checkCode(code)` from Task 2 (`"ok" | "wrong" | "unset" | "locked" | "failed"`). `answer(id, input, { on, call, confirmed })` in `load.js` lines 375-393. A Release is a pick whose label is `"Release now"` on a request with a `release` field (`confirmOf`, `model.js` line 285; fixture `engine/tests/contract/status/release.json`).

**Interfaces given:** `answer` takes a new option `code` (a string or null). Its `confirm` result gains `code: true` when the pick is a Release and the adapter has `checkCode`. Native Home's adapter has no `checkCode`, so native Home asks for no code and nothing changes there.

**Steps, test first:**

1. `herdr/mods/forge/load.test.js` (follow its existing `answer` tests; their fake adapter is `fake(over)`, and `fake({ checkCode })` gives it the method): with a request `{ id: "rel1", kind: "question", run_card: "c1", questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]], release: { ask: "waiting", branch: "production", changes: [] } }` (the engine's real labels, `engine/muster/release.py` line 137): (a) adapter without `checkCode`: the first call gives a `confirm` whose `code` is undefined, the second call with the token runs the engine command (as today); (b) adapter with `checkCode`: first call gives `confirm.code === true`; (c) with the token and `checkCode` giving `"ok"`: the engine command runs once, and `checkCode` got the `code` option; (d) for each of `"wrong"`, `"unset"`, `"locked"`, `"failed"`: the result is `{ refused }` with the text below and the engine command did not run; (e) the pick `"Don't release"` on the same request never calls `checkCode`; (h) the input `{ text: "Release now" }` (a typed note) on this request gives `{ refused: "A release request takes a choice, not a note." }`, with and without `checkCode`, and no engine command runs: the engine reads a note that equals a choice's label as that choice (`decisions.shape`), and a note skips the confirm and the code; also `{ text: "anything" }` is refused the same way; (i) `checkCode` gives `"ok"` but the request changed while the check ran (make the fake `checkCode` change the fake engine's request before it answers): the result is the "That request changed" refusal or a new confirm, and no engine command runs; (f) a Merge request never calls `checkCode`; (g) a changed request (a token that no longer matches) gives the confirm again and does not call `checkCode`.
2. In `load.js` `answer`: first, right after `if (typeof input === "function") input = input(q);`, add `if (q.release && input.text != null) return { refused: "A release request takes a choice, not a note." };` (test h). Then, inside `if (input.picks) {...}`, after the two lines that return `refused`/`confirm` for a token (so the token is known to match), add: when `q.release && label === "Release now" && A.checkCode`, `const c = await A.checkCode(code);` and for a `c` that is not `"ok"` return `{ refused: RELEASE_CODE[c] }`; after an `"ok"`, read the engine again and compute the token again exactly as the lines above do (move those lines into a small inner function and call it twice), and when the request is gone or the token differs, return what those lines return (test i). Add `code: true` to the `confirm` object under the same condition. The texts, exported from `model.js` as `RELEASE_CODE` (import it in `load.js`): `wrong: "Wrong release code. Nothing was released."`, `unset: "No release code is set. Run muster configure to set one. Nothing was released."`, `locked: "Release is stopped for 15 minutes after 5 wrong codes. Nothing was released."`, `failed: "Could not check the release code. Nothing was released."`. `load.js` must still import nothing but `./model.js` (`load.test.js` lines 275-279).
3. `home/page.js` `confirmPage` (line 117): a new field `code` in its argument. When true, draw the form by hand in place of `post(...)`: the same hidden inputs as `post` makes from `fields`, then `<label>Release code <input type="password" name="code" autocomplete="off" required autofocus></label>`, a line "Only you know this code. A tap without it releases nothing.", and the submit button with `label`. Picture: `docs/decisions/2026-12-15-home-clarity-redesign-mock/f-release.png`.
4. `home/server.js` `POST /answer` (lines 228-244): pass `code: form.get("code")` in the options of `core.answer`, and `code: r.confirm.code === true` to `confirmPage`. The words `createHash` and `confirmOf` must not appear in `server.js` (`server.test.js` line 242).
5. `home/answer.test.js` (its helpers; `seed` in `home/fake.js` is one function: give it a second argument `{ release = false } = {}` that, when true, adds the request `rel1` of step 1 to the seeded engine status, so existing tests keep their data): (a) POST `/answer` with `id=rel1&pick=Release+now` draws a confirm page that contains `name="code"` and `autocomplete="off"`; (b) the second POST with `confirmed=<token>&code=orchid-7` and a fake `checkCode` that gives `"ok"` runs `muster` and redirects with 303; (c) with `"wrong"`: no `muster` answer command ran, and the next GET shows "Wrong release code. Nothing was released."; (d) the confirm page of a Merge contains no `name="code"`; (e) POST `/answer` with `id=rel1&text=Release+now` runs no `muster` command and the next GET shows "A release request takes a choice, not a note."; (f) the request block of `rel1` on Home has no `name="text"` input (in `requestBlock`, `page.js`, the `typed` form is left out when `q.release`).
6. Docs. `home/AGENTS.md`: add to the lock list one bullet: "A Release answer needs the release code (`muster configure` sets it; `muster release-code check` compares; `load.js` `answer` calls the adapter's `checkCode` after its fresh read; five wrong codes stop Release for 15 minutes). Threat: a script in the page, or a page that got past the Origin check, taps Release now. Accepted: a script already in the page reads the code while it is typed." Root `AGENTS.md`, the "Web Home" bullet: "its three controls" becomes "its controls".

**Verify:** `node --test herdr/mods/forge/load.test.js home/answer.test.js home/server.test.js`

## Task 4
**One file holds the sizes and tones of both Homes**

**Exists because:** the web CSS is a hand copy of `ui.js`'s numbers; with two copies the Homes drift, and Tasks 5 to 13 need one name for each tone.

**Model:** sonnet

**Files:** `herdr/mods/forge/design.js` (new), `herdr/mods/forge/design.test.js` (new), `herdr/mods/forge/ui.js`, `home/page.js`.

**Interfaces given:** `design.js`, with no import:

```js
export const RADIUS = { sm: 4, md: 6, lg: 8, xl: 12 };
export const TEXT = { xs: 11, sm: 12, base: 13, md: 14, lg: 15, xl: 18, xxl: 20 };
export const SPACE = { 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24 };
export const RAIL = { web: 340, native: 300, narrow: 820 };
export const TOAST_MS = 6000;
export const TONES = ["you", "work", "stop", "done", "idle"];
export const TONE_LABEL = { you: "Your move", work: "Agent's move", stop: "Stuck", done: "Done", idle: "Nobody is working" };
// The CSS custom properties web Home writes at :root, from the numbers above: --r-sm..--r-xl, --t-xs..--t-xxl, --s-1..--s-6, --rail.
export const cssVars = () => [...Object.entries(RADIUS).map(([k, v]) => `--r-${k}:${v}px`), ...Object.entries(TEXT).map(([k, v]) => `--t-${k}:${v}px`), ...Object.entries(SPACE).map(([k, v]) => `--s-${k}:${v}px`), `--rail:${RAIL.web}px`].join(";");
```

**Steps, test first:**

1. `design.test.js`: `cssVars()` contains `--r-md:6px`, `--t-base:13px`, `--t-xxl:20px`, `--s-4:16px`, `--rail:340px`; `TONES` has a `TONE_LABEL` for each; the file's text has no `import`.
2. Write `design.js` exactly as above.
3. `ui.js` lines 8-9: delete its own `RADIUS` and `TEXT` and write `export { RADIUS, TEXT } from "./design.js";` plus `import { RADIUS, TEXT } from "./design.js";` for its own use, so every importer of `ui.js` keeps working. Native body text stays `TEXT.base`.
4. `home/page.js`: `import { cssVars } from "../herdr/mods/forge/design.js";` (the way it reaches `model.js`, line 4) and put `${cssVars()};` first inside the `:root{...}` rule of `CSS` (line 27). Change nothing else in the CSS in this task.
5. Nothing to change in `scripts/install-herdr-mod.sh`: it links the whole mod folder, so the new file is installed with it.

**Verify:** `node --test herdr/mods/forge/design.test.js home/server.test.js herdr/mods/forge/answer-block.test.js`

## Task 5
**The model says what each screen shows: trackState, rowCard, toastOf, and a pull request's checks**

**Exists because:** both Homes must say the same words in the same order; with the words in each Home's drawing code they differ (today the web page and the native rail show different fields).

**Model:** opus

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/load.js`, `herdr/mods/forge/load.test.js`, `herdr/mods/forge/main.js` (only `renderBacklog`, to read its cell values from `backlogCells`).

**Interfaces taken:** a track item from `tracks()` (`model.js` lines 407-447): `{path, branch, slug, design, plan, pr, run, agents[], issues[], at, ahead, merged, requests[], group, progress:{done,total}, reason}`; `group` is `"needs" | "flight" | "done" | "hold"`. A run (`runs()`, lines 198-226) has `at`, `blocked`, `tasks`. `lead(t)`, `nextStep(t)`, `rowAction(lane,row,here)`, `releaseAsk(q)` (a private const at `model.js` line 99: use it inside `model.js`, do not export it), `age(sec, now)` (line 597), `humanize` (line 603), `TONE_LABEL` in `./design.js`. A core result is `{refused: string}`, `{done: {text, bad}}` or `{confirm}`.

**Interfaces given** (all exported from `model.js`, pure, no I/O; `model.js` may import only `./design.js`):

```js
// checksOf(rollup): gh's statusCheckRollup array -> counts, or null for no array or an empty one.
// An entry is {__typename:"CheckRun", status, conclusion} or a status context {state}.
// failed: conclusion FAILURE, TIMED_OUT, CANCELLED, ACTION_REQUIRED, STARTUP_FAILURE, or state FAILURE, ERROR.
// running: a CheckRun whose status is not COMPLETED, or state PENDING, EXPECTED. Everything else counts as passed (SUCCESS, NEUTRAL, SKIPPED).
checksOf(rollup) -> { passed, failed, running } | null
toneOf(t) -> "you" | "work" | "stop" | "done" | "idle"
trackState(t, { now = Date.now(), log = null, step = null } = {}) -> {
  tone, label,            // label: TONE_LABEL[tone]
  headline, text,         // text: t.reason
  since,                  // from d = age(max(t.run?.at ?? 0, t.at ?? 0), now / 1000): d === "now" ? "Last change just now" : "Last change " + d + " ago"; null when both times are 0 or age gives null. age(sec, now) at model.js line 597 gives "now", "4m", "2h", "3d" or null: read it for its units
  step,                   // opts.step === undefined: nextStep(t) when t.path, else null. opts.step === null: null. Else opts.step as given (rowAction's step)
  plan:  { done, total, current } | { empty: string },   // current: the title of the first open task when the caller passed tasks, else null
  pr:    { number, state: "Draft" | "Open" | "Merged", ahead, checks, review } | { empty: string },
  agents: [{ address, status, tone }] ,                  // [] allowed; emptyAgents is the line to show then
  emptyAgents: "No agent is on this track.",
  commit: { subject, when, hash, more } | { empty: string },   // log: [{hash, subject, when}] newest first (the shape of web Home's detail.log; native Home maps its own rows to it, Task 11). From log[0]; more: log.length - 1; log [] -> { empty: EMPTY.commit }; log null -> { empty: "Could not read the commits." }
}
rowCard(lane, row, { now } = {}) -> { tone, label, title, text, facts: [{ text, tone? }] }   // for a row with row.item; null for a row without one
toastOf(result) -> { tone: "stop" | "done", title, text, sticky } | null
EMPTY  // the words of every empty place, below
// One backlog issue as the cells both Homes show. i: an issue as the loader gives it (number, title, body, url, labels, author, createdAt).
backlogCells(i, { me = null, now = Date.now() } = {}) -> { ref: "#713", url, title, sub, labels: [string], from, by, age }
```

The rules, which the tests pin:

- `toneOf(t, lane = null)`: `t.run?.blocked` -> `"stop"`; else `t.group === "needs"` -> `"you"`; `"flight"` -> `"work"`; `"done"` -> `"done"`; `"hold"` -> `"idle"`. An item with no `group` (only `tracks()` sets it: a design-needed issue, a kept workspace and a run with a problem are Home rows whose item has none, `model.js` lines 561-572) takes its tone from the lane's key: the Needs you lane -> `"you"`, the In progress lane -> `"work"`, the Done lane -> `"done"`, anything else `"idle"`. Read `homeLanes` for the real lane keys. `rowCard` calls `toneOf(row.item, lane.key)`; for an item with no `group` its headline rules are not used: the card shows `label`, `title` and `text` only.
- `headline`: `stop`: "The run is blocked". `you`, in this order: a request with `release` and `releaseAsk`: "Release it"; any request: "Answer the request" (or "Answer N requests" for N > 1); `lead(t)?.status === "blocked"`: "The agent asked you something"; an open pull request that is not a draft: `"Review PR #" + t.pr.number`; else "Your move". `work`: with `t.progress?.total` and `done < total`: `"Building task " + (done + 1) + " of " + total`; else (no count, or every task done, as in a review) "An agent is working". `done`: with `t.pr`: `"Merged as PR #" + number`; else "Done". `idle`: `"Next: " + nextStep(t).label` when `t.path`, else "Nobody is working".
- `pr.state`: `t.merged` -> "Merged"; `t.pr.isDraft` -> "Draft"; else "Open". `checks`: `t.pr.checks ?? null` (the loader puts it there, below). `review`: `{ APPROVED: "Approved", CHANGES_REQUESTED: "Changes asked", REVIEW_REQUIRED: "Review asked" }[t.pr.reviewDecision] ?? null`. `ahead`: `t.ahead`.
- `agents[].tone`: `blocked` -> `"you"`, `working` -> `"work"`, `done` -> `"done"`, anything else `"idle"`.
- `rowCard.facts`, in this order, each left out when it has no data: `{text: it.repo}`; `{text: "PR #" + n + (isDraft ? " draft" : "")}`; checks: failed > 0 -> `{text: failed + " checks failed", tone: "stop"}`, else running > 0 -> `{text: running + " checks running", tone: "work"}`, else passed > 0 -> `{text: passed + " checks passed", tone: "done"}`; `{text: done + " of " + total + " tasks", progress: {done, total}}`; `{text: since}`. `title`: `row.title`. `text`: `row.item.reason ?? row.meta`.
- `toastOf`: `{refused}` -> `{tone:"stop", title:"That did not run", text: refused, sticky: true}`; `{done:{text,bad}}` -> bad: `{tone:"stop", title:"That failed", text, sticky:true}`, else `{tone:"done", title: text, text:"", sticky:false}`; a plain `{text, bad}` (the server's `said`) is read the same way as `done`; `{confirm}`, null or anything else -> null.
- `EMPTY = { needs: "Nothing waits on you.", done: "Nothing merged this week yet.", flightTitle: "No work is running", flightText: "Start an agent on an issue from the backlog, or give it a brief.", chatTitle: "No message yet", chatText: (kind) => `Tell ${kind} what to do on this track.`, plan: "No plan yet. The agent writes one after the design.", pr: "None yet. The build step opens it.", commit: "No commit on this branch yet.", tab: { design: ["No design on this branch yet", "The design step asks you its questions, then writes the file to docs/decisions/."], plan: ["No plan yet", "A plan comes after an approved design."], pr: ["No pull request yet", "The build step opens a draft when it starts."], issues: ["No issue is linked to this track", "An issue is linked when the track starts from it, or when the pull request says Closes #n."] }, backlog: (q, label) => `No issue matches${q ? ` "${q}"` : ""}${label ? ` with ${label}` : ""}` }`.
- `backlogCells`: move into it, unchanged, the values that native Home's Backlog row computes today in `main.js` `renderBacklog` (the `row` function that starts near line 698): `sub` is the line under the title (from the issue's body), `labels` is `labelNames(i)`, `from` is `issueFrom(i)`'s text or null, `by` is what the BY cell says ("agent" for `isAgentIssue(i)`, "you" when `i.author?.login === me`, else the author's login), `age` is the AGE cell's text. Read that function first and keep its words exactly. Also export `BACKLOG_FILTERS = [["all", "All"], ["agent", "Created by agents"], ["yours", "Yours"]]` and `backlogPass(i, filter, me)` (the `pass` function of `renderBacklog`, line 689), and make `main.js` `renderBacklog` read its cell values, its filter list and its `pass` from these three (import them on its `./model.js` line); its drawing does not change. Tests: one issue by an agent with a "From review of PR #709" body, one by `me`, one by another login, each cell checked; `backlogPass` for the three filters.
- `tabStep(t, tab, step)` -> the step to draw as a button in an empty tab, or null. It is `step` only when `step?.kind === "agent"` and (`tab === "design"` and `!t.design`, or `tab === "plan"` and `!t.plan` and `t.design`). In every other case null: the tab shows words and no button. (`nextStep` gives kind `"agent"` only when no agent is working or blocked and the track is not merged; that is the safe rule the design names, today at `main.js` line 833.)

**Steps, test first:**

1. In `model.test.js` (flat `test()` calls; the `input(over)` helper at line 50 builds a `tracks()` input; `fx(name)` at line 548 reads `engine/tests/contract/<name>`): one test for each rule above, with at least: `toneOf` for the five groups, including a run with `blocked` set inside group `needs`; each `headline` branch (use `fx("status/release.json")` for the release request); `checksOf` for a mix `[{__typename:"CheckRun",status:"COMPLETED",conclusion:"SUCCESS"},{__typename:"CheckRun",status:"IN_PROGRESS",conclusion:null},{context:"ci",state:"FAILURE"}]` -> `{passed:1,failed:1,running:1}`, `[]` -> null, `undefined` -> null; `trackState` of a track with no plan, no pull request, no agents and `log: []` gives the `EMPTY` lines and `emptyAgents`; `since` is null when `t.at` and the run's `at` are 0; `rowCard` facts order and the three checks facts; `rowCard` over the rows of `homeLanes` built from a status with a cleanup request and a design-needed issue (`fx("status/...")` fixtures; pick the ones that hold them): each such row in the Needs you lane has tone `you` and label "Your move", never "Nobody is working"; `since` for a change 30 seconds ago is "Last change just now"; `work` with 5 of 5 tasks done has the headline "An agent is working"; `toastOf` for each input; `tabStep` for: step kind `agent` on an empty design tab (the step), kind `focus` (null), kind `remove` (null), the plan tab with no design (null), the pr and issues tabs (null).
2. Write the functions in `model.js`, after `rowAction`. Every new export that `main.js` calls must be imported there (`load.test.js` lines 282-312 fail on a bare word that is not imported). In this task `main.js` changes only in `renderBacklog` (`backlogCells`, `BACKLOG_FILTERS`, `backlogPass`); add no other call there.
3. The loader. `load.js` line 6: `PR_FIELDS` gains `,statusCheckRollup,reviewDecision`. In `slimPr` (`model.js` line 487), which is the one place both pull request lists pass through (`load.js` lines 119-122), replace the array: the slim object gets `checks: checksOf(p.statusCheckRollup)` and no `statusCheckRollup` key, so the shared cache holds three numbers and not every check. Test in `model.test.js`: `slimPr` of a pull request with a rollup has `checks` and no `statusCheckRollup`; in `load.test.js`, the `gh pr list` argument string contains `statusCheckRollup` and `reviewDecision`.
4. Run `node --test herdr/mods/forge/*.test.js home/*.test.js`: nothing else may change behaviour in this task.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js herdr/mods/forge/row-action.test.js`

## Task 6
**Web pages load a script, and a message is a toast**

**Exists because:** an error today is one 12 px line that the next load removes; and the later web tasks need a script on pages that had none (allowed now that Task 3 guards Release).

**Model:** sonnet

**Files:** `home/home.js` (new, an ES module, the browser script of every page), `home/home.test.js` (new), `home/server.js`, `home/page.js`, `home/chat.js`, `home/chat-page.js`, `home/server.test.js`, `home/track.test.js`, `home/reply.test.js`, `home/chat.test.js`, `home/chat-page.test.js`.

**Interfaces taken:** `toastOf` from `model.js` (Task 5): `{tone: "stop" | "done", title, text, sticky} | null`. The server's one `said = {text, bad}` (`server.js` lines 71, 83-85, 139-140, 149-150), drawn once by `saidLine` (`page.js` line 155) and then cleared. `/chat.js` is served at `server.js` line 153. The CSP string (`server.js` line 32) stays exactly `frame-ancestors 'self'; script-src 'self'`.

**Interfaces given:** `GET /home.js` serves `home/home.js` with `content-type: text/javascript; charset=utf-8` (same shape as the `/chat.js` route). `layout(title, body, head)` (`page.js` line 75) gains a fourth parameter `framed = false` and puts `<script type="module" src="/home.js"></script>` in the head unless `framed` is true. `homePage`, `trackPage` and `backlogPage` pass the `framed` value they already have (a page fetched with `frame=1` sits behind a window and takes no clicks); `dialog` pages (confirm, Start work, Backlog's own window) always have the script. `toasts(list)` in `page.js` draws `<div class="toasts" id="toasts" aria-live="polite">` with one `<output class="toast t-stop|t-done" data-sticky="1|0" data-key="<title + text>">` each: `<b>title</b><p>text</p><a class="x" href="<this page>" aria-label="Close">` (the link makes the close work with no script: the page loads again and the toast was shown once). `home.js` exports the pure functions `keep(stored, shown, closedKey)` and `TOAST_KEY = "forge.toasts"`, and on load: reads sticky toasts kept in `sessionStorage[TOAST_KEY]`, draws those not already on the page into `#toasts`, stores every sticky toast on the page, removes a non-sticky toast after 6000 ms, and on a click on `.toast .x` prevents the navigation, removes that toast and removes it from storage. Its page code first sets `document.documentElement.dataset.toasts = "1"`. It listens for the document event `forge-toast` (`detail: {tone, title, text, sticky}`) and draws that toast the same way; each text goes in with `textContent`, never `innerHTML`.

**Steps, test first:**

1. `home/home.test.js`: import `keep` from `./home.js` (the module must not touch `document`, `window` or `sessionStorage` at import time when `globalThis.document` is undefined: put the page code in `if (typeof document !== "undefined") {...}`). `keep(stored, shown, closedKey)` returns the list to store: `stored` plus the sticky ones of `shown`, no key twice, without `closedKey`. Tests: a sticky toast is kept; a non-sticky one is not; the same key is kept once; a closed key is gone; `stored` that is not an array counts as empty.
2. `server.test.js`: `GET /home.js` is 200 with the JavaScript content type and the CSP header; the Home page contains `<script type="module" src="/home.js"></script>` and no script tag without `src` (replace the assertion at line 72, `!r.body.includes("<script")`, with `!/<script(?![^>]*src=)/.test(r.body)`, the regex `chat-page.test.js` line 163 uses); a page fetched with `frame=1` has no script tag. `track.test.js` line 40: the same replacement. A POST that is refused, then the next GET: the body contains `class="toast t-stop"` and `data-sticky="1"` and the refusal text (replace `reply.test.js` line 43, `<p class="said bad">no pane</p>`, with a check for `class="toast t-stop"` and `no pane`).
3. `page.js`: replace every `saidLine(...)` (in `homePage`, `trackPage` and `startPage`, line 161) with `toasts([toastOf(said)].filter(Boolean))`, placed after `</main>` on Home and the track page and at the end of the window's content on Start work; then delete `saidLine`. CSS for `.toasts` and `.toast` from `m.css` (bottom left, `@starting-style` for the entry, `transition-delay: calc(sibling-index() * 60ms)`), with the tone colours from the existing `--blocked` and `--done` properties. Picture: `docs/decisions/2026-12-15-home-clarity-redesign-mock/a-track-rail.png` (bottom left).
4. `home/chat.js` is a classic script that `chat.test.js` runs in a `vm` context with one listener per event type; keep it classic. Where it writes a failure to `#said` (lines 30-41), also do `document.dispatchEvent?.(new CustomEvent("forge-toast", { detail: { tone: "stop", title: "That did not run", text, sticky: true } }))` guarded by `typeof CustomEvent !== "undefined"`, and leave the `#said` paragraph hidden only when `document.documentElement?.dataset?.toasts === "1"`, which `home.js` sets when its page code has run; when it is not set (the module did not load), `#said` shows the text as today, so a failure is never silent. Add to `chat.test.js` one test that a refused send dispatches `forge-toast` when the fake document has `dispatchEvent` and `CustomEvent` is defined in the context, and that the existing `#said` tests still pass without them.
5. `home/AGENTS.md` line 5 and the CSP bullet: say that every page loads `/home.js` (an ES module) and the Chat tab also loads `/chat.js`; that no script is inline and none comes from elsewhere; and that every form still works with no script.

**Verify:** `node --test home/home.test.js home/server.test.js home/track.test.js home/reply.test.js home/chat.test.js home/chat-page.test.js`

## Task 7
**The web track page keeps its state in a rail**

**Exists because:** today Agents and Activity are drawn after the tab content, so on the Chat tab the state of the track is off the screen.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js` (only where it calls `trackPage`), `home/track.test.js`.

**Interfaces taken:** `trackState(t, { now, log, step })`, `tabStep(t, tab, step)`, `EMPTY` (Task 5, `model.js`); `TONE_LABEL`, `cssVars` (`design.js`, Task 4); `trackPage({ place, row, detail, acts, under, framed, refreshing, said, relay })` (`page.js` lines 221-247), where `detail.log` is the commits `[{hash, subject, when}]` or null, `acts` is the HTML of the step and Pause forms and `under` the HTML of the requests or the Reply form. In `home/server.js` (lines 146-149) `acts` is today `actions(here, extra)(lane, row)` plus the Pause form in one string.

**Steps, test first:**

1. Open `docs/decisions/2026-12-15-home-clarity-redesign-mock/a-track-rail.png`, `a-track-phone.png`, `k-track-empty.png` and the four `m-tab-empty-*.png`.
2. `track.test.js`, new tests on the page of the seeded track: (a) the HTML has `<aside class="rail"` and, inside it in this order, the tone label (`Your move`, `Agent's move`, `Stuck`, `Done` or `Nobody is working`), the headline, `it.reason`, the forms `action="/next"` and `action="/pause"`, the words "Plan", "Pull request", "Agents", "Latest commit"; (b) `<aside class="rail"` comes after the tab content in the HTML and both are inside one `<div class="split">`; (c) a track with no plan, pull request, agent or commit shows `EMPTY.plan`, `EMPTY.pr`, "No agent is on this track." and `EMPTY.commit`; (d) checks `{passed: 14, failed: 0, running: 1}` on the pull request draw "14 passed" and "1 running"; (e) the empty design tab of a track whose step kind is `agent` holds a second `action="/next"` form, and the empty pr and issues tabs hold none; with a working agent on the track the empty design tab holds none; (f) the hidden inputs of every form are still `id, repo, track, tab` in that order (line 92). Update the old assertions the new layout changes: line 39 (`forge · feat/x`, `Plan 1/2`, `PR #12 (draft)`, `Issues (1)`) and line 64 (`no design on this branch yet` becomes `EMPTY.tab.design[0]`); keep every assertion about forms, links and escaping.
3. `trackPage`: the body becomes `bar`, then `<main class="track"><div class="split"><div class="twork">` (tabs, then the tab content in `<div class="tpane">`) `</div><aside class="rail">` ... `</aside></div></main>`. The rail, top to bottom, from `trackState(it, { log: detail.log, step })`: a `<section class="rstate">` with `<span class="rtone t-${tone}">${label}</span>`, `<h2>${headline}</h2>`, `<p>${text}</p>`, the `since` line, then `under` (requests or Reply) and `acts`; then sections Plan (segments: one `<i>` per task, class `d` for done and `n` for the first open one, then `current`), Pull request (a `<dl>`: number and state with "N commits ahead of main" when `ahead` is a number; Checks; Review; a row is left out when its value is null), Agents (address, status, a tone dot), Latest commit (subject, when, hash, and the other commits in `<details><summary>All N commits</summary>`). An `{empty}` value draws its line in `class="rnone"`. Every value goes through `esc`.
4. Empty tabs: `EMPTY.tab[tab]` as `<div class="invite"><h3>${[0]}</h3><p>${[1]}</p>...`, and when `tabStep(it, tab, step)` gives a step, the same form the rail's step button uses To get there, `server.js` (line 148) keeps the two strings apart: `const stepForm = actions(here, extra)(lane, row)` and the Pause form as now, and calls `trackPage({ ..., acts: stepForm + pause, stepForm, step: rowAction(lane, row, here).step })` (`rowAction` is already imported in `server.js`). `trackPage` passes `step` to `trackState(it, { log: detail.log, step })` and to `tabStep(it, tab, step)`; when `tabStep` gives a step it draws `stepForm` in the empty tab, so the two buttons are one action. When `stepForm` is the text "Started" (a tap is remembered), the empty tab shows that text and no button.
5. CSS in `page.js` `CSS`, from `m.css`: `body` on the track page is a grid of the bar and the rest with `height:100dvh; overflow:hidden`; `.track{container:track/inline-size}`; `.split{display:grid;grid-template-columns:minmax(0,1fr) var(--rail)}`; `.twork` is a grid of the tabs and `.tpane`, and `.tpane` scrolls inside itself with `overscroll-behavior:contain`; `.rail{overflow:auto;overscroll-behavior:contain}`; `@container track (max-width:820px)`: one column, the rail first, only its `.rstate` shown as a strip (tone, headline, first button; the sentence, the since line and the other sections hidden); the tab strip has `overflow-x:auto;scroll-snap-type:x proximity`; `@view-transition{navigation:auto}`; `@supports (container-type: scroll-state)`: the strip is `position:sticky;top:0` and hides (translate) while `@container scroll-state(scrolled: bottom)`. Tone colours: `.t-you` `--you` (new: `light-dark(#a16207, #f5c542)`), `.t-work` the existing `--link`, `.t-stop` `--blocked`, `.t-done` `--done`, `.t-idle` `--muted`. The mock's class names collide with classes the page already has (`.state`, `.tone`, `.log`, `.hint`, `.card`, `.list` exist in `page.js` or `chat-page.js`). Use these names for the new parts and no others: `.split`, `.twork`, `.tpane`, `.rail`, `.rstate`, `.rtone` (with `.t-you`, `.t-work`, `.t-stop`, `.t-done`, `.t-idle`), `.rsegs`, `.rkv`, `.rnone`, `.invite`. The tests of step 2 then look for `<section class="rstate">` and `<span class="rtone t-...">`. For any further class you need, `grep -n "\\.<name>[{ ,:.]" home/page.js home/chat-page.js` must print nothing before you add it. Keep the light theme: every new colour is a custom property with both values.
6. Start the server against the fake data or the real one (`node home/server.js --port 8899` from the worktree; stop it after) and look at `/track?...` at 1400 px and 500 px wide in a browser screenshot when you can; say in your report if you could not.

**Verify:** `node --test home/track.test.js home/server.test.js home/answer.test.js`

## Task 8
**Web Home draws work as cards, and empty lanes say what to do**

**Exists because:** a Home row today is a title and a grey line of words joined by dots; the reason and the facts that tell whose move it is are small or missing.

**Model:** sonnet

**Files:** `home/page.js`, `home/home.js`, `home/home.test.js`, `home/server.test.js`, `home/track.test.js`, `home/answer.test.js`, `home/reply.test.js`, `home/start.test.js`.

**Interfaces taken:** `rowCard(lane, row, { now })` -> `{tone, label, title, text, facts:[{text, tone?, progress?}]}` or null, and `EMPTY` (Task 5). `rowHtml(view, lane, row)` and `laneHtml(view, lane)` (`page.js` lines 124-150), `askUnder` (line 121), `view.actions(lane,row)`.

**Steps, test first:**

1. Open `docs/decisions/2026-12-15-home-clarity-redesign-mock/home.png` and `j-home-empty.png`.
2. Tests (in `server.test.js`, with its `rq()` and `mk(f)` helpers): (a) a row in the Needs you and In progress lanes is `<article class="wcard` with the tone label, the title, the reason and each fact's text; (b) the title link is still exactly `<a href="/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x" class="t">Feature x</a>` (`track.test.js` line 31) and there is still one `href="/track?` per track (line 32); (c) a row whose action is a Reply draws `<details class="reply"><summary class="btn">Reply</summary>` with the form inside. The form is in the HTML, so extend `typing()`'s rule: a text input inside a `details.reply` does not stop the server from sending the reload tag (test both ways: Home with only Reply cards has the tag, Home with an open request has none). So that a Reply being typed is never lost to that reload, `home/home.js` (the page's module, Task 6) exports the pure function `holdReload(anyOpen, hasText)` -> true when a `details.reply` is open or one of its inputs holds text, and its page code, on each `toggle` of a `details.reply` and each `input` inside one, removes the `meta[http-equiv=refresh]` element while `holdReload` is true and puts it back (the same element) when it is false. With no script the reload can still close an open Reply: say so in a comment at `typing()`. Test `holdReload` in `home/home.test.js`; (d) an empty Needs you lane draws `EMPTY.needs` (replace line 79, "All clear. Nothing is waiting on you."); an empty In progress lane draws `EMPTY.flightTitle`, `EMPTY.flightText` and a link to `/start?repo=...` with class `btn primary` when `view.up`; an empty Done lane draws `EMPTY.done`; (e) backlog and done rows stay `class="row dense"` with their title as written (a `[p2]` stays in the title; the pictures' small priority tag is not built), and `backlog.test.js` lines 29-30 must still pass.
3. Implement in `rowHtml` and `laneHtml`: cards only where `rowCard` gives one and the lane is not backlog or done. A fact with `progress` draws the segments before its text. A fact with `tone` gets class `t-<tone>`. The request block (`askUnder`) sits inside the card under a top border. The primary button of a card whose tone is `you` gets class `you` (yellow, `--you`); no other button on the page is yellow.
4. CSS from `m.css`. The class `.card` is taken in `page.js`: the new card is `<article class="wcard">` (so test (a) looks for `<article class="wcard`), with `container:wcard/inline-size`; under 520 px of card width the buttons go under the text.

**Verify:** `node --test home/server.test.js home/track.test.js home/answer.test.js home/reply.test.js home/backlog.test.js home/start.test.js home/home.test.js`

## Task 9
**The web chat scrolls in its own box, sends on a key, and folds tool calls**

**Exists because:** the page scrolls instead of the chat, no key sends a message, and each tool call is a card with a 24 px gap, so three tool calls fill a screen.

**Model:** sonnet

**Files:** `home/chat-page.js`, `home/chat.js`, `home/chat.test.js`, `home/chat-page.test.js`, `home/page.js` (only the place where `CHAT_CSS` is put in the page).

**Interfaces taken:** `pieces(s, event, place)` -> `[{id, html}]` over `chatState()` (`chat-page.js` lines 61-126; tools are kept in `s.tools` by `toolCallId` as `{id:"t-N", title, status, kind}`; `toolHtml(t)` at line 49). `chat.js` (41 lines): `draw` replaces the element with a known id by `outerHTML`, appends a new one, removes one whose html is empty. `chat.test.js` runs `chat.js` as a classic script in `vm.runInNewContext` with a fake document that keeps one listener per event type. `EMPTY.chatTitle`, `EMPTY.chatText(kind)` (Task 5).

**Steps, test first:**

1. Open `docs/decisions/2026-12-15-home-clarity-redesign-mock/a-track-rail.png`, `a-track-phone.png` and `k-track-empty.png`.
2. Grouping, in `chat-page.test.js`: feed `pieces` the events of two tool calls in a row, then an agent message, then one more tool call. (a) The first two give pieces with one shared id `g-1`; the html is `<details class="tools" id="g-1">` whose `<summary>` says "2 tool calls" with the two titles joined by ", "; while a call of the group is not finished the class list has `live` and the summary starts with "Running" and that call's title; (b) the third call is a new group `g-2`; (c) an update of the first call after the message still redraws `g-1`, not `g-2`; (d) no piece has an id `t-N` any more (update lines 47 and 57 that pin `t-N`); (e) inside the `<details>` each call is one line: title, status. A group never has the `open` attribute in the html.
3. Implement: `s.group` (the open group `{id, ids: []}` or null) is set to null inside the reset block at the top of `pieces()` (lines 63-69), under the same condition that ends a message or a thought, and only when the event is not a tool call or a tool call update. That block already leaves out `usage_update`, `session_info_update` and `available_commands_update`, which arrive between tool calls and must not split a group: add the test (f) that two tool calls with a `usage_update` between them are one group `g-1` that says "2 tool calls". a tool call with no open group starts `g-${++s.gn}`; each tool records its group id; each tool event emits the whole group's piece. Delete `toolHtml`'s card markup and the CSS it alone used; `chat-page.test.js` line 220's list of dead selectors must still be absent and `.jump` (line 221) must stay.
4. `chatTab` (line 143): `<div class="chatbox"><div id="chat" class="chat"></div>` is pinned by line 160 as `<div id="chat" class="chat"></div>`: keep that exact string, and wrap it: `<div class="chatbox"><div class="clog" id="log"><div class="invite" id="nomsg"><h3>${EMPTY.chatTitle}</h3><p>${EMPTY.chatText(relay.kind)}</p></div><div id="chat" class="chat"></div></div>` then the jump button and the composer `</div>`. CSS: `.chatbox{display:grid;grid-template-rows:minmax(0,1fr) auto;height:100%}`, `.clog{overflow-y:auto;overscroll-behavior:contain;scrollbar-gutter:stable}` (`.log` is taken), `#nomsg:has(+ .chat:not(:empty)){display:none}`, the composer no longer `position:sticky`; the textarea has `field-sizing:content;min-height:2lh;max-height:10lh`. Wrap all of `CHAT_CSS` in `@scope (.chatbox) { ... }` except its `:root` custom properties (the test near `chat-page.test.js` line 215 that each selector is declared once reads the rules with a regex that skips `@` rules: change it to take the `@scope (.chatbox) {` line and its closing brace off before it matches, so the check still covers every rule), and keep the string `[hidden]{display:none!important}` and a rule that starts with `.chat` in it (lines 167-169). Under the textarea draw the key switch: `<span class="keys" id="keys"><button type="button" data-send="enter" aria-pressed="true">Enter sends</button><button type="button" data-send="mod" aria-pressed="false">⌘ Enter sends</button></span>` and the hint "Shift Enter: new line"; `@media (pointer:coarse){.keys{display:none}}`.
5. `chat.js`, tests first in `chat.test.js` (extend its fake document; add `localStorage` and `matchMedia` to the context only in the new tests, and guard every use: `typeof localStorage !== "undefined"`): (a) scrolling reads and writes the element with id `log` when it exists, else `document.scrollingElement` (so the old scroll tests at lines 46-58 still pass unchanged); (b) one `keydown` listener on the document: on the textarea, key `Enter` without Shift, with the mode `enter`, when `event.isComposing` is false and `matchMedia("(pointer:coarse)").matches` is false, prevents the default and submits the form with `form.requestSubmit()`; with Shift it does nothing; with the mode `mod` only `Enter` with `metaKey` or `ctrlKey` submits; with a coarse pointer Enter never submits; an empty or all-space textarea never submits; (c) a click on a `[data-send]` button stores `localStorage["forge.send"]` (`enter` or `mod`) and sets `aria-pressed` on both; the stored value is read at start, default `enter`; (d) `draw` keeps a group open: when the element it replaces is a `<details>` with `open` true, the new element gets `open = true`. The fake document keeps one listener per type: add no second `submit` or `click` listener, extend the ones there are.
6. "Jump to latest" stays the script's (the `atBottom` logic), now on `#log`.

**Verify:** `node --test home/chat.test.js home/chat-page.test.js home/track.test.js`

## Task 10
**Backlog filters as you type, and Start work names what it starts**

**Exists because:** Backlog search is a link to a second page with the box, web Backlog shows less than native Home's Backlog (no text under the title, no From, no By, no filter by who made the issue), and Start work shows five radio lines with every description at once.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js` (the `by` filter of `/backlog`), `home/home.js`, `home/home.test.js`, `home/backlog.test.js`, `home/start.test.js`, `home/AGENTS.md`.

**Interfaces taken:** `backlogPage` (`page.js` line 185), `startPage` (line 159), `dialog` (line 114), `EMPTY.backlog(q, label)`, `backlogCells(i, { me, now })` -> `{ref, url, title, sub, labels, from, by, age}`, `BACKLOG_FILTERS`, `backlogPass(i, filter, me)` (Task 5), `home.js` (Task 6: an ES module whose page code runs only when `document` exists, and whose pure functions are exported and tested by import).

**Steps, test first:**

1. Open `docs/decisions/2026-12-15-home-clarity-redesign-mock/g-backlog.png` (the window, the search box and the chips; its columns are replaced by the ones below), `l-backlog-empty.png`, `h-start.png`. The columns are native Home's: read `renderBacklog` in `herdr/mods/forge/main.js` (lines 684-796) for their order and what drops when narrow.
2. Backlog, server side (`backlog.test.js`): the search box is always in the page: `<input type="search" name="q" value="..." placeholder="Search issues" data-filter="#bl">` inside a GET form to `/backlog` that carries `repo` and the picked label, so with no script Enter still searches (replace the assertions at lines 78, 81, 85 about the Search link and the `find=1` page; delete the `find=1` branch and its reload exception, and keep the rule that a page with this box has no reload tag: `typing()` must match `type="search"`, so the Backlog window never loads itself again and shows new issues only after a search, a filter tap or a manual reload: say that in `home/AGENTS.md` where it describes Backlog; update lines 66-83 to that). Each row is drawn from `backlogCells`: the issue link, the title with `sub` under it in the muted colour (one line, cut with an ellipsis), the labels as small tags, From, By, the age, and the Start or Resume link (the assertions at lines 29-30 stay). A header line names the columns: Issue, Title, Labels, From, By, Age. The list is a container (`container:bl/inline-size`): under 900 px the From column goes, under 640 px Labels and By go too (native Home's rule). A filter row of three links, All, Created by agents, Yours (`BACKLOG_FILTERS`), sends `by=all|agent|yours` (default `all`; the picked one has `aria-current="true"`); the server filters with `backlogPass(i, by, me)`, where `me` is `core.snap(here.root, null)?.data?.me ?? null` (`snap` in `load.js` line 87 gives `{ base, data }` and `data.me` is the GitHub login or null; `server.js` line 350 already calls `core.snap`). When `me` is null, draw no Yours link. `by` is carried by the search form, the label chips and the reload. Tests: the three filters; a row shows its `sub`, `from` and `by`; the header line. Each row has `data-text="<number> <title lower case> <sub lower case> <labels>"`. A label chip is a link that toggles that label (the picked one has `aria-current="true"` and links back to no label). No match on the server: `EMPTY.backlog(q, label)` in an `.invite` with the links "Clear the search" (the backlog with no `q` and no label) and "Start from a brief" (`/start?repo=...`) (replace line 41, "No issue matches.").
3. Backlog, script (`home.test.js`): export `matches(text, q)` from `home.js`: true when every word of `q` (split on spaces, lower case) is in `text`; an empty `q` matches all. Page code: on `input` in a `[data-filter]` box, set `hidden` on each row of the target whose `data-text` does not match, and show the `.invite` (drawn hidden by the server when there are rows) when none is left.
4. Start work (`start.test.js`): "Where does it work?" and "How much may it decide without you?" keep their radio inputs and names (the form's fields must not change: line 203 and the POST tests must pass unchanged), drawn as segments: `<div class="seg">` of `<label><input type="radio" ...><span>Full access</span></label>`; each description is a `<p class="seg-hint" data-for="<value>">` (`.hint` is taken) and CSS shows only the picked one: `.seg:has(input[value="x"]:checked) ~ .seg-hint[data-for="x"]` written out for each value. The Start button's text is "Start" from the server; `home.js` sets it to "Start on #614" when an issue radio is picked and back to "Start" on the brief tab (page code, no test beyond a pure `startLabel(issue)` -> `issue ? "Start on #" + issue : "Start"`).
5. Dialogs: `.dlg` gets `@starting-style{opacity:0;translate:0 8px}` with a 150 ms transition, and `overscroll-behavior:contain` on its scrolling body. The agent menu (`.pop`, a `<details>`) is placed with anchor positioning inside `@supports (anchor-name: --a)`: the summary has `anchor-name`, the menu `position-anchor` and `position-area: block-start span-inline-end`, `position-try-fallbacks: flip-block`; outside `@supports` its old absolute position stays.

**Verify:** `node --test home/backlog.test.js home/start.test.js home/home.test.js home/server.test.js`

## Task 11
**The native track pane draws the same rail**

**Exists because:** the native rail (220 px) shows agent addresses and commit hashes, and not the reason, the plan or the pull request that the model already has.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/ui.js`, `herdr/mods/forge/answer-rail.test.js`, `herdr/mods/forge/fake-herdr.js` (only if a test needs a new stand-in).

**Interfaces taken:** `trackState(t, { now, log, step })`, `tabStep(t, tab, step)`, `EMPTY` (`model.js`, Task 5); `RAIL`, `TEXT`, `TONE_LABEL` (`design.js`, Task 4). `renderDetail` (`main.js` lines 798-903): the rail at lines 866-880 (`v_flex().w(220)`, sections REQUESTS, NEXT STEP via `nextButton("rnx")`, AGENTS ON THIS TRACK, ACTIVITY from `this.log`), the slim bar at 889-892 (under `narrow(720)`), `nextButton` at 821, the empty doc tab at 833. Native Home is GPUI: elements are chained builders (`div().px(8)`), colours are hex strings from `tokens()`, there is no CSS.

**Steps, test first:**

1. Open `docs/decisions/2026-12-15-home-clarity-redesign-mock/i-native.png` (a likeness: Herdr keeps its theme colours and `TEXT.base` 13 px).
2. `answer-rail.test.js` runs the real `main.js` on `fake-herdr.js`; a test sees strings through `walk()` and elements by id through `find()`, never layout. Add tests: (a) the track pane of a track in group `needs` with one request shows, in this order, "Your move", the headline, the reason, then "Plan", "Pull request", "Agents", "Latest commit"; (b) a track with no plan, pull request, agent and commit shows `EMPTY.plan`, `EMPTY.pr`, "No agent is on this track.", `EMPTY.commit`; (c) checks `{passed: 3, failed: 1, running: 0}` show "1 failed"; (d) the words "WAITING ON", "NEXT STEP", "AGENTS ON THIS TRACK" and "ACTIVITY" are no longer drawn; (e) an empty design tab of a track whose step kind is `agent` holds the element with id `mk-design`, an empty pr tab holds no `mk-pr`, and both show `EMPTY.tab[...]`'s two lines; (f) every existing test of the Answer block in the rail still passes.
3. `ui.js`: add `Tone(tone, label)` (a 9 px dot and the label in the tone's colour: `you` -> `tokens().warning`, `work` -> `info`, `stop` -> `destructive`, `done` -> `success`, `idle` -> `mutedFg`) and `Segments(done, total)` (a row of `total` bars 6 px high, radius 3, the first `done` in `success`, the next one in `info`, the rest in `border`; `total` over 12 draws one bar filled in proportion).
4. `main.js`: import the new names from `./model.js`, `./design.js` and `./ui.js` on the existing import lines (learning line 41: a missing import throws only at render). The rail is `w(RAIL.native)`; its content comes from `trackState(tr, { log, step: act.step })` in the order of the test, where `log` is native Home's commit list mapped to the model's shape: `this.log` (line 761) is rows of `[hash, subject, when]` (git format `%h%x09%s%x09%cr`), or not set before the first read, so `const log = this.log ? this.log.map(([hash, subject, when]) => ({ hash, subject, when })) : null;`. Add test (g): a track pane with `this.log` of two rows shows the first row's subject and "All 2 commits"; section labels are sentence case at `TEXT.sm` in `mutedFg`; the requests block and `nextButton("rnx")` sit in the state section under the since line. Every text cell that can be long has `min_w(0)` and `truncate()` or wraps (learnings lines 23 and 115). The slim bar under `narrow(720)` draws `Tone`, the headline and `nextButton`. The empty tab draws `EMPTY.tab[key]` and the button only when `tabStep(tr, key, act.step)` gives a step (this replaces the condition at line 833 for all four tabs).
5. A render must not make or release a field (`herdr/mods/forge/AGENTS.md`): move nothing that calls `makeFields` or `freeFields`.

**Verify:** `node --test herdr/mods/forge/answer-rail.test.js herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/row-tap.test.js herdr/mods/forge/load.test.js`

## Task 12
**Native Home shows a message as a toast**

**Exists because:** a refusal is one truncated 11 px line (or a tooltip) that the next refresh removes, so a failed tap looks like nothing happened.

**Model:** sonnet

**Files:** `herdr/mods/forge/ui.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/fake-herdr.js`, `herdr/mods/forge/toast.test.js` (new), `herdr/mods/forge/AGENTS.md`.

**Interfaces taken:** `toastOf(result)` -> `{tone: "stop" | "done", title, text, sticky}` or null (`model.js`, Task 5); `TOAST_MS` (`design.js`). The message sinks in `main.js`: `stepErr` (set at lines 468 and 475, cleared at 133 and 184, drawn in the `warns` list at 613 and in `paneMsg` at 517-522), `archiveErr` (374-379, cleared at 184), `saveMsg` (768-795), the Start dialog's `this.busy`. One-shot waits are `cx.spawn(async (cx) => { await cx.sleep(n); ...; cx.notify(); })` (lines 91, 226); everything after an await is inside `cx.spawn` (learning line 969). Each view is its own copy of the mod, so toasts live on the view (`this.toasts`), not in `shared()`.

**Interfaces given:** `Toast(id, { tone, title, text, onClose })` in `ui.js`. On the view: `this.toast(result, cx)` adds `toastOf(result)` (ignores null; a toast with the same title and text as one already shown is not added twice), gives it an id, and for a non-sticky one starts the `TOAST_MS` wait that removes that id; `this.toastsEl()` draws the stack (bottom left of the view, newest last, at most 3 shown, each with a close button whose id is `toast-x-<id>`).

**Steps, test first:**

1. `fake-herdr.js`: give its `cx` (both the one of `drawing()` and the one of `tap()`) `sleep: (ms) => new Promise((r) => (globalThis.FAKE_HERDR.sleeps ??= []).push({ ms, go: r }))`, so a test decides when a wait ends.
2. `toast.test.js` (the pattern of `answer-line.test.js`): (a) a step that the core refuses (make the fake `step` give `{refused: "An agent already works in this worktree."}`) draws "That did not run" and the refusal text, and they are still drawn after a refresh render; (b) a tap on `toast-x-<id>` removes it; (c) a done result (`{done: {text: "Sent", bad: false}}`) draws "Sent", and after its recorded sleep of `TOAST_MS` is released and the view renders again, it is gone; (d) the same refusal twice draws one toast; (e) Escape with no open Answer block closes the newest toast.
3. `ui.js` `Toast`: a box with a 3 px left edge in the tone's colour (`stop` -> `destructive`, `done` -> `success`), title in semibold `TEXT.base`, text in `mutedFg` `TEXT.sm` that wraps (`min_w(0)`), and an icon button `x`.
4. `main.js`: route the sinks through `this.toast`: where `stepErr` and `archiveErr` are set, call `this.toast({ refused: text }, cx)`; delete `stepErr`, `archiveErr`, `paneMsg`'s refusal line and their clears at lines 133 and 184. `saveMsg` keeps its line for a save that is running, and its failure goes to a toast. The health line (673-675) stays one line, and a tap on it opens its full text as a sticky toast in place of the tooltip. Draw `this.toastsEl()` in `renderHome`, `renderDetail`, `renderBacklog` and `renderStart`.
5. `herdr/mods/forge/AGENTS.md`: replace the words about `stepErr`, `paneMsg` and "the next refresh clears it" with: a refusal or a done line is a toast (`this.toast`, `Toast` in `ui.js`); a refusal stays until closed; toasts belong to the view.

**Verify:** `node --test herdr/mods/forge/toast.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/answer-block.test.js herdr/mods/forge/row-action.test.js herdr/mods/forge/engine-answer.test.js`

## Task 13
**Native Home draws work as cards, with the same empty lanes**

**Exists because:** the native Home row shows a chip and a line of words joined by dots; it must say whose move it is the way web Home does, or the two Homes read differently.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/home-cards.test.js` (new), `herdr/mods/forge/row-tap.test.js`.

**Interfaces taken:** `rowCard(lane, row, { now })` -> `{tone, label, title, text, facts:[{text, tone?, progress?}]}` or null, `EMPTY` (`model.js`, Task 5); `Tone`, `Segments` (`ui.js`, Task 11). `renderHome` (`main.js` lines 612-682): a `SectionHeader` per lane, then rows (glyph, title, meta, a button group: the row's act, a tab button, Archive, an agent menu, an open-on-GitHub icon), with the Answer and Reply blocks under a row.

**Steps, test first:**

1. Open `docs/decisions/2026-12-15-home-clarity-redesign-mock/home.png` and `j-home-empty.png` (web pictures; native keeps Herdr's theme colours and its own button group).
2. `home-cards.test.js` (on `fake-herdr.js`, the pattern of `row-tap.test.js`): (a) a row of the Needs you lane draws, in order, the tone label, the title, the reason and each fact's text; (b) a backlog row and a done row draw no tone label; (c) an empty Needs you lane draws `EMPTY.needs`, an empty In progress lane draws `EMPTY.flightTitle`, `EMPTY.flightText` and a button with id `empty-start` that opens the Start dialog (`this.openStart`), an empty Done lane draws `EMPTY.done`; (d) every tap that `row-tap.test.js` and `row-action.test.js` check still works (a tap on the card opens the track, the buttons keep their ids).
3. Implement: a card is a `v_flex` with a 1 px border (`tokens().border`), radius `RADIUS.lg`, padding 12; a card whose tone is `you` has its border in `warning` at 45% (`alpha(c, "73")`). The row's existing button group stays at the right. Each long text cell has `min_w(0)`. Import `rowCard` and `EMPTY` on the `./model.js` import line.

**Verify:** `node --test herdr/mods/forge/home-cards.test.js herdr/mods/forge/row-tap.test.js herdr/mods/forge/row-action.test.js herdr/mods/forge/answer-block.test.js`

## Task 14
**The rules files say what is true now**

**Exists because:** the next agent reads `AGENTS.md` first; lines there still say that one script runs on one tab and that Home's UI is built from `ui.js` alone.

**Model:** sonnet

**Files:** `AGENTS.md`, `home/AGENTS.md`, `herdr/mods/forge/AGENTS.md`, `GLOSSARY.md`.

**Steps:**

1. `herdr/mods/forge/AGENTS.md`: after "Build Home's UI from it" add: sizes and tones come from `design.js` (`ui.js` and web Home's CSS both read it); what a screen says comes from `model.js` (`trackState` for the rail, `rowCard` for a Home card, `toastOf` for a message, `EMPTY` for an empty place, `tabStep` for the one button an empty tab may draw): add a word to a screen there, never in `main.js` or `home/page.js`.
2. `home/AGENTS.md`: the track page is two columns (the tab content and a rail drawn from `trackState`; one column with a strip when the track container is under 820 px); the chat log scrolls inside the tab; tool calls fold into groups (`g-N` pieces); the send key is the person's pick in `localStorage["forge.send"]`; Backlog's search box is always in the page (no `find=1` page). Remove sentences that these replace.
3. Root `AGENTS.md`: in the test list add `node --test herdr/mods/forge/design.test.js` beside the mod model line; in the Web Home bullet name the release code beside the lock.
4. `GLOSSARY.md`: add, in its format, `rail` (the column of a track's state), `toast` (a message that comes up over the page; a refusal stays until closed), `tone` (one of you, work, stop, done, idle: whose move a piece of work is), `release code` (the code a person types before a Release on web Home). Use no word on an `_Avoid_` line.
5. Run the three AGENTS files and `GLOSSARY.md` through `bash hooks/glossary.test.sh <path>`.

**Verify:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/*.test.js home/*.test.js`

## Not in this plan

Live update of Home with no page load, a PaintWorklet, CSS carousels, an authenticator code, a web view in Herdr, a chat tab in native Home: cut in the design, with the reasons there.

# Home's Start choice lives in model.js

**Goal:** Put the whole "Full access or Sandboxed" choice of Home's Start dialog in `herdr/mods/forge/model.js` (what is offered, what Start runs, when it refuses), so the view only draws the answer, and test the case where the picked agent cannot run sandboxed. Issue #238. No behaviour change.

**Design:** `docs/decisions/2026-12-04-home-start-choice.md`

**Branch:** `chore/home-start-choice`

**Verify the whole feature:** `node --check herdr/mods/forge/main.js && node --test herdr/mods/forge/model.test.js`

Facts the tasks rely on (read from main today):

- `wayNow(agent)` in `herdr/mods/forge/main.js` combines `canHandOff` and `wayOf` from `model.js`. Callers: `launch` (Full access / Sandboxed start), `startDraft`, and `renderStart` (`now.key`, `now.offer`).
- It returns `{ offer, key, refused }`. `offer`: the agent's kind can run sandboxed on this machine. `key`: `"handed-off"` only while offered and wanted, else `"together"`. `refused`: the question was drawn for the Start button's agent (`shown`), Sandboxed is wanted, and the agent picked from the menu has no roles.
- The refusal text "That agent cannot take a hand-off yet. Pick another, or choose Full access." is written twice in `main.js` (`launch`, `startDraft`).
- `draftAct` (main.js) calls `canHandOff` directly for a draft row's button; it already uses `model.js`, leave it.
- `model.test.js` fails on retired words and reads `main.js` source in "Start dialog: no file fields…" (it counts `startArgs(` calls: keep that at 2). No file in `docs/`, `AGENTS.md` or `engine/AGENTS.md` names `wayNow`.

## Task 1

**Add `startWay` and `REFUSED` to model.js, with tests**

**Exists because:** the rule sits in a view method no test can call; without this, the "picked agent cannot run sandboxed" case stays untested.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`. Follows the pattern of `canHandOff` and `wayOf` beside it (pure functions, tested in the "Start: who can take a hand-off…" and "Start: the two questions…" tests).

**Interfaces given:** `export const REFUSED` and `export function startWay({ muster, startKind, kind, pick = null, line = null })` returning `{ offer, key, refused }`. `muster`: the backend's `starts` (truthy or not). `startKind`: `kindFor` of the Start button's agent. `kind`: `kindFor` of the agent being started. `pick`: the person's pick (`wayPick`). `line`: the repo's `build-with` value (`buildWith(...)`).

Steps, test first:

1. In `model.test.js`, add `startWay, REFUSED` to the import from `./model.js`, then add a test "Start: the choice, and an agent that cannot run sandboxed". With `const on = { muster: true, startKind: "claude" }`:
   - `startWay({ ...on, kind: "claude", line: "handed-off" })` deep-equals `{ offer: true, key: "handed-off", refused: false }`.
   - `startWay({ ...on, kind: "claude" })` (no pick, no line) gives `{ offer: true, key: "together", refused: false }`; with `pick: "together", line: "handed-off"` the pick wins: key `"together"`; with `pick: "handed-off"` and no line: key `"handed-off"`.
   - The cannot-run-sandboxed case: `startWay({ ...on, kind: "gemini", line: "handed-off" })` gives `{ offer: false, key: "together", refused: true }`; the same with `pick: "handed-off"` and no line is refused too; with `pick: "together", line: "handed-off"` it is `{ offer: false, key: "together", refused: false }`.
   - The Start button's own agent cannot run sandboxed (no question drawn): `startWay({ muster: true, startKind: "gemini", kind: "claude", line: "handed-off" })` gives `{ offer: true, key: "together", refused: false }`; with `kind: "gemini"` it gives `{ offer: false, key: "together", refused: false }`.
   - No muster answering: `startWay({ muster: false, startKind: "claude", kind: "claude", line: "handed-off" })` and `muster: undefined` give `{ offer: false, key: "together", refused: false }`; `kind: null` likewise.
   - `assert.match(REFUSED, /^That agent cannot take a hand-off yet\. Pick another, or choose Full access\.$/)`.
2. Run the test: it fails (no export).
3. In `model.js`, right after `wayOf`, add (moving the rule text from `wayNow` unchanged):

```js
export const REFUSED = "That agent cannot take a hand-off yet. Pick another, or choose Full access.";
// The Start dialog's whole choice. offer: "Sandboxed" is drawn for `kind`. key: what Start runs (handed-off only while offered and wanted).
// refused: the question was drawn for the Start button's agent (startKind) with Sandboxed wanted, and `kind`, picked from the menu, has no roles.
export function startWay({ muster, startKind, kind, pick = null, line = null }) {
  const shown = canHandOff({ muster, kind: startKind });
  const want = shown ? wayOf(pick, line) : "together"; // no question drawn for the Start button's agent: always together
  const offer = canHandOff({ muster, kind });
  return { offer, key: offer && want === "handed-off" ? "handed-off" : "together", refused: !offer && want === "handed-off" && shown };
}
```

Keep: `canHandOff`, `wayOf`, `WAYS`, `WHERE` and every label as they are.

**Verify:** `node --test herdr/mods/forge/model.test.js`

## Task 2

**Make wayNow and the refusals read from model.js**

**Exists because:** without it `startWay` is dead code and the rule still lives in the view.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/model.test.js`.

**Interfaces taken:** `startWay`, `REFUSED` from Task 1.

Steps, test first:

1. In `model.test.js`, inside the test "Start dialog: no file fields, and a start from an issue or a brief always goes through /forge:start", add: `assert.doesNotMatch(main, /\bwayOf\(/); assert.doesNotMatch(main, /cannot take a hand-off/); assert.match(main, /startWay\(/);`. Run the test: it fails.
2. In `main.js`, change the `model.js` import line: add `startWay, REFUSED`, remove `wayOf` (no other use in `main.js`; `canHandOff` stays, `draftAct` uses it).
3. Replace the body of `wayNow` with:

```js
  wayNow(agent = this.startAgent()) {
    return startWay({ muster: this.musterOf(this.on)?.starts, startKind: kindFor(this.startAgent().key), kind: kindFor(agent.key), pick: this.wayPick, line: this.buildWith });
  }
```

   Keep the comment above it, shortened to point at `startWay` in `model.js`.
4. In `launch` and `startDraft`, replace the string literal in `if (way.refused) { this.busy = "…"; … }` with `REFUSED`. Change nothing else: `offer`, `key`, `refused` keep their names, so `renderStart` and the `startArgs(` count (2) are untouched.

Keep: every label, the order of the questions, and what Start runs for each answer.

**Verify:** `node --check herdr/mods/forge/main.js && node --test herdr/mods/forge/model.test.js`

## Not in this plan

- Docs: AGENTS.md's Home paragraph describes the labels and behaviour, which do not change, and no doc names `wayNow`; nothing becomes wrong, so no docs task.
- `draftAct`'s direct `canHandOff` call and `handOff`'s `m?.starts` check stay in `main.js`: they are not the Full-access-or-Sandboxed pick.

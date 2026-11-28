# Plan: forge show tells omp from plain pi by `pi.arktype`

- **Goal:** plain pi keeps its `tool_call` confirm even if it grows `pi.typebox`; a wrong host guess asks twice, never zero times. Issue #60.
- **Design:** `docs/decisions/2026-11-28-show-host-signal.md`
- **Branch:** `feat/p2-forge-show-in-plain-pi-the-command-ga` (the existing worktree branch made by /forge:start)
- **Verify (whole feature):** `node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs`

Evidence: omp 19.2.1's binary builds the extension API with `typebox`, `arktype` and `zod` side by side (`strings $(readlink -f $(which omp)) | grep -E '(typebox|arktype|zod)\s*[:=]'`); omp's extensions doc lists `pi.arktype` as "the omptype `type(...)` schema builder". Plain pi 1.7.0's `ExtensionAPI` (`~/.pi/agent/install/releases/1.7.0/node_modules/@earendil-works/pi-coding-agent/dist/core/extensions/types.d.ts`) has neither `typebox` nor `arktype`.

## Task 1
**Key the plain-pi `tool_call` gate on `pi.arktype`, with a regression test for #60**

- **Exists because:** with the gate keyed on `pi.typebox`, a plain pi that adds `pi.typebox` (its own schemas are TypeBox) drops the gate, and a view carrying a `command` runs with nobody asked.
- **Model:** `haiku` (the plan holds the complete code).
- **Files:** `pi/extensions/show.ts`, `pi/extensions/show.test.mjs`, `docs/decisions/2026-11-28-omp-show.md` (one phrase). No interfaces change: the registered tool, its `approval`, and the `tool_call` handler body stay as they are. Follows the existing fake-host pattern in `pi/extensions/show.test.mjs` (`fakePi`).

### Steps, test-first

1. In `pi/extensions/show.test.mjs`, replace `fakePi` (lines 7–14) so the fake omp carries `arktype` and `typebox` can be set alone:

```js
function fakePi({ omp, typebox = omp }) {
  const tools = []
  const handlers = {}
  const pi = { registerTool: (t) => tools.push(t), on: (name, h) => { handlers[name] = h } }
  if (typebox) pi.typebox = { Type: { Unsafe: (schema) => ({ unsafe: schema }) } } // omp's real shape: a module namespace
  if (omp) pi.arktype = () => {} // omp's omptype type(...) builder; plain pi has none
  factory(pi)
  return { tools, handlers }
}
```

2. Add this test directly after the test `'pi: plain JSON Schema, tool_call asks before commands and blocks without a UI'` (ends at the current line 57):

```js
test('a plain pi that grows pi.typebox still asks before commands (#60)', async () => {
  const { handlers } = fakePi({ omp: false, typebox: true })
  assert.equal(typeof handlers.tool_call, 'function')
  const call = (ctx) => handlers.tool_call({ toolName: 'show', input: { blocks: cmd } }, ctx)
  assert.equal((await call({ hasUI: false })).block, true)
  assert.equal(await call({ hasUI: true, ui: { confirm: async () => true } }), undefined)
})
```

3. Run the verify command below. Expect exactly the new test to fail (`handlers.tool_call` is `undefined`); every other test passes.

4. In `pi/extensions/show.ts`, replace lines 37–38:

```ts
  // Present in omp only (a module namespace, {Type, default}). If plain pi ever adds it, the tool_call gate below stops registering: revisit then.
  const typebox = (pi as any).typebox;
```

with:

```ts
  // omp injects arktype (its own omptype builder) and honours `approval`; plain pi has neither.
  // A wrong guess (omp dropping arktype) asks twice, or refuses when headless; never zero times: plain pi would have to add an omptype builder.
  // Not pi.typebox: plain pi's own schemas are TypeBox, so that is the field it could grow (#60).
  const omp = Boolean((pi as any).arktype);
  const typebox = (pi as any).typebox; // only for the parameters schema
```

5. In `pi/extensions/show.ts`, change the line `  if (!typebox) {` (line 66 before step 4, line 69 after it) to `  if (!omp) {`. Leave the `parameters: typebox ? typebox.Type.Unsafe(SPEC.inputSchema) : SPEC.inputSchema,` line unchanged.

6. In `docs/decisions/2026-11-28-omp-show.md` line 14, replace the phrase ``(only omp has `pi.typebox`)`` with ``(only omp injects `pi.arktype`; see 2026-11-28-show-host-signal.md)``. Change nothing else in that file.

7. Run the verify command: all tests pass, including the existing `'omp: native approval…'` test's `assert.equal(handlers.tool_call, undefined)` (its fake now carries `arktype`).

### Verify

`node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs`

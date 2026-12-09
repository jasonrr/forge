import { test, beforeEach, afterEach } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { SPEC } from '../../hooks/show.js'

const factory = (await import(new URL('./show.ts', import.meta.url))).default

function fakePi({ omp, typebox = omp }) {
  const tools = []
  const handlers = {}
  const pi = { registerTool: (t) => tools.push(t), on: (name, h) => { handlers[name] = h } }
  if (typebox) pi.typebox = { Type: { Unsafe: (schema) => ({ unsafe: schema }) } } // omp's real shape: a module namespace
  if (omp) pi.arktype = () => {} // omp's omptype type(...) builder; plain pi has none
  factory(pi)
  return { tools, handlers }
}
const md = [{ type: 'markdown', text: 'hi' }]
const cmd = [{ type: 'table', command: 'echo []' }]

beforeEach(() => {
  process.env.HC_TERMINAL_ID = 't1'
  process.env.FORGE_SHOW_DIR = mkdtempSync(join(tmpdir(), 'forge-show-pi-'))
})
afterEach(() => { rmSync(process.env.FORGE_SHOW_DIR, { recursive: true, force: true }) })

test('registers nothing outside the Herdr app', () => {
  delete process.env.HC_TERMINAL_ID
  const { tools, handlers } = fakePi({ omp: true })
  assert.equal(tools.length, 0)
  assert.deepEqual(Object.keys(handlers), [])
})

test('omp: native approval, read without commands, exec with them', () => {
  const { tools, handlers } = fakePi({ omp: true })
  const [tool] = tools
  assert.equal(tool.name, 'show')
  assert.equal(tool.loadMode, 'essential')
  assert.deepEqual(tool.parameters, { unsafe: SPEC.inputSchema })
  assert.equal(tool.approval({ blocks: md }), 'read')
  const asked = tool.approval({ blocks: cmd })
  assert.equal(asked.tier, 'exec')
  assert.equal(asked.policy, 'prompt')
  assert.match(asked.reason, /echo \[\]/)
  assert.match(asked.reason, /repeats every 60 s/)
  assert.equal(tool.approval({}).tier, 'exec')
  assert.equal(tool.approval({}).policy, 'prompt')
  assert.equal(handlers.tool_call, undefined)
})

test('pi: plain JSON Schema, tool_call asks before commands and blocks without a UI', async () => {
  const { tools, handlers } = fakePi({ omp: false })
  assert.equal(tools[0].parameters, SPEC.inputSchema)
  const call = (blocks, ctx, toolName = 'show') => handlers.tool_call({ toolName, input: { blocks } }, ctx)
  assert.equal(await call(md, { hasUI: false }), undefined)
  assert.equal(await call(cmd, { hasUI: true }, 'bash'), undefined)
  assert.equal((await call(cmd, { hasUI: false })).block, true)
  let asked
  const ui = (answer) => ({ hasUI: true, ui: { confirm: async (title, message) => { asked = message; return answer } } })
  assert.equal((await call(cmd, ui(false))).block, true)
  assert.match(asked, /echo \[\]/)
  assert.equal(await call(cmd, ui(true)), undefined)
  assert.equal((await handlers.tool_call({ toolName: 'show', input: {} }, { hasUI: false })).block, true)
})

test('a plain pi that grows pi.typebox still asks before commands (#60)', async () => {
  const { handlers } = fakePi({ omp: false, typebox: true })
  assert.equal(typeof handlers.tool_call, 'function')
  const call = (ctx) => handlers.tool_call({ toolName: 'show', input: { blocks: cmd } }, ctx)
  assert.equal((await call({ hasUI: false })).block, true)
  assert.equal(await call({ hasUI: true, ui: { confirm: async () => true } }), undefined)
})

test('the Drawing results section names show and is added once', async () => {
  const { handlers } = fakePi({ omp: false })
  const first = await handlers.before_agent_start({ systemPrompt: 'base' })
  assert.match(first.systemPrompt, /^base\n\n# Drawing results/)
  assert.match(first.systemPrompt, /with show in the pane/)
  assert.doesNotMatch(first.systemPrompt, /mcp__forge__show/)
  assert.equal(await handlers.before_agent_start({ systemPrompt: first.systemPrompt }), undefined)
})

test('omp passes the system prompt as blocks: append one, leave the rest', async () => {
  const { handlers } = fakePi({ omp: true })
  const blocks = ['one', 'two']
  const first = await handlers.before_agent_start({ systemPrompt: blocks })
  assert.ok(Array.isArray(first.systemPrompt))
  assert.equal(first.systemPrompt.length, 3)
  assert.deepEqual(first.systemPrompt.slice(0, 2), ['one', 'two'])
  assert.match(first.systemPrompt[2], /^# Drawing results/)
  assert.deepEqual(blocks, ['one', 'two'])
  assert.equal(await handlers.before_agent_start({ systemPrompt: first.systemPrompt }), undefined)
})

test('execute turns a deny from show.mjs into a thrown error', async () => {
  const { tools } = fakePi({ omp: false })
  await assert.rejects(
    tools[0].execute('id', { pane: 'p', title: 't', blocks: [{ type: 'nope' }] }, undefined, undefined, { cwd: process.cwd() }),
    (e) => e instanceof Error && e.message.length > 0 && !e.message.startsWith('forge show failed'),
  )
})

// omp scans a listed directory for .mjs too, so a directory entry would load this test file as an extension.
test('package.json lists each pi extension file, never the directory holding this test', async () => {
  const { readFileSync } = await import('node:fs')
  const pkg = JSON.parse(readFileSync(new URL('../../package.json', import.meta.url), 'utf8'))
  assert.deepEqual(pkg.pi.extensions, ['pi/extensions/routing.ts', 'pi/extensions/show.ts', 'pi/extensions/track.ts'])
})

import { EventEmitter } from 'node:events'
import { execFile, execFileSync } from 'node:child_process'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtemp, readdir, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { chmodSync, existsSync, mkdirSync, readFileSync, statSync, writeFileSync, unlinkSync } from 'node:fs'
import { randomBytes } from 'node:crypto'

// an agent's own session sets these, and the extension then acts on them; a test that needs one sets it itself
for (const name of ['MUSTER_AGENT', 'MUSTER_RELAY']) delete process.env[name]

const mod = await import(new URL('./track.ts', import.meta.url))
const factory = mod.default
const sender = mod.sender

function setup({ omp, api }) {
  const handlers = {}
  const pi = { ...api, on: (name, h) => { handlers[name] = h } }
  if (omp) pi.arktype = {}
  const sent = []
  const held = []
  const stops = { n: 0 }
  const tools = []
  pi.registerTool = (t) => { tools.push(t) }
  const real = sender.send
  const realHold = sender.hold
  sender.hold = (payload, done) => { held.push([payload, done]); return () => { stops.n += 1 } }
  // each payload carries the event's own time; the rest is compared exactly
  sender.send = (event, { at, ...payload }) => { assert.equal(typeof at, 'number'); sent.push([event, payload]) }
  factory(pi)
  const restore = () => { sender.send = real; sender.hold = realHold }
  return { handlers, sent, held, stops, tools, pi, restore }
}
const ctx = (extra = {}) => ({ cwd: '/w', sessionManager: { getSessionId: () => 's1' }, ...extra })

for (const omp of [false, true]) {
  test((omp ? 'omp' : 'pi') + ': Sandboxed prompt and reset files carry native session identity', async () => {
    const dir = await mkdtemp(join(tmpdir(), 'forge-events-'))
    const previous = { MUSTER_AGENT: process.env.MUSTER_AGENT, MUSTER_EVENTS: process.env.MUSTER_EVENTS }
    Object.assign(process.env, { MUSTER_AGENT: omp ? 'omp' : 'pi', MUSTER_EVENTS: dir })
    try {
      const { default: sandboxed } = await import(new URL('../../engine/muster/pi_events.ts?' + omp, import.meta.url))
      const handlers = {}
      sandboxed({ on: (name, handler) => { handlers[name] = handler } })
      await handlers[omp ? 'before_agent_start' : 'input'](omp ? { prompt: 'brief' } : { text: 'brief' }, ctx())
      if (omp) await handlers.session_switch({}, ctx({ sessionManager: { getSessionId: () => 's2' } }))
      else {
        await handlers.session_shutdown({ reason: 'reload' }, ctx())
        await handlers.session_shutdown({ reason: 'new' }, ctx())
      }
      const files = (await readdir(dir)).sort()
      assert.equal(files.length, 2)
      const [prompt, reset] = await Promise.all(files.map(async (name) => JSON.parse(await readFile(join(dir, name), 'utf8'))))
      assert.deepEqual(prompt, { hook_event_name: 'UserPromptSubmit', prompt: 'brief', session_id: 's1' })
      assert.equal(reset.session_id, 's1')
      assert.equal(reset.hook_event_name, 'SessionEnd')
      assert.equal(reset.reason, 'clear')
    } finally {
      for (const [name, value] of Object.entries(previous)) {
        if (value === undefined) delete process.env[name]
        else process.env[name] = value
      }
      await rm(dir, { recursive: true, force: true })
    }
  })
}

for (const omp of [false, true]) {
  const agent = omp ? 'omp' : 'pi'
  const base = (name) => ({ hook_event_name: name, session_id: 's1', cwd: '/w', agent, pid: process.pid })

  test(agent + ': prompt, tool, stop, shutdown', async () => {
    const { handlers, sent, restore } = setup({ omp })
    try {
      await handlers[omp ? 'before_agent_start' : 'input'](omp ? { prompt: 'hi' } : { text: 'hi' }, ctx())
      await handlers.tool_result({ toolName: 'bash' }, ctx())
      await handlers[omp ? 'session_stop' : 'agent_settled']({}, ctx())
      await handlers.session_shutdown({ reason: 'quit' }, ctx())
      await handlers.session_shutdown({ reason: 'new' }, ctx())
      if (!omp) await handlers.session_shutdown({ reason: 'reload' }, ctx())
      if (omp) await handlers.session_branch({}, ctx({ sessionManager: { getSessionId: () => 's2' } }))
      assert.deepEqual(sent.map((s) => s[0]), ['UserPromptSubmit', 'PostToolUse', 'Stop', 'SessionEnd', 'SessionEnd',
        ...(omp ? ['SessionEnd'] : [])])
      assert.deepEqual(sent.at(-1)[1], { ...base('SessionEnd'), reason: 'clear' })
      assert.deepEqual(sent[0][1], { ...base('UserPromptSubmit'), prompt: 'hi' })
      assert.equal(sent[1][1].tool_name, 'bash')
      assert.equal(sent[1][1].hook_event_name, 'PostToolUse')
      assert.deepEqual(sent[2][1], base('Stop'))
    } finally { restore() }
  })

  test(agent + ': sub agent sends nothing, a throw is caught', async () => {
    const { handlers, sent, restore } = setup({ omp })
    try {
      await handlers.tool_result({ toolName: 'bash' }, ctx({ agent: { kind: 'sub' } }))
      assert.equal(sent.length, 0)
      sender.send = () => { throw new Error('boom') }
      assert.equal(await handlers.tool_result({ toolName: 'bash' }, ctx()), undefined)
    } finally { restore() }
  })
}

test('pi: ui prompts', async () => {
  const { handlers, sent, restore } = setup({ omp: false })
  try {
    await handlers.ui_prompt_start({ kind: 'select', title: 'Which color?' }, ctx())
    await handlers.ui_prompt_start({ kind: 'custom' }, ctx())
    await handlers.ui_prompt_end({ kind: 'select' }, ctx())
    assert.deepEqual(sent[0], ['Ask', { hook_event_name: 'Ask', session_id: 's1', cwd: '/w', agent: 'pi', pid: process.pid, ask: { kind: 'question', text: 'Which color?', options: [] } }])
    assert.equal(sent[1][1].ask.text, 'a question')
    assert.deepEqual(sent[2], ['UserPromptSubmit', { hook_event_name: 'UserPromptSubmit', session_id: 's1', cwd: '/w', agent: 'pi', pid: process.pid }])
  } finally { restore() }
})

test('omp: ask tool and approvals', async () => {
  const { handlers, sent, restore, pi } = setup({ omp: true })
  try {
    pi.sendUserMessage = undefined
    const html = '<form>\n  <fieldset>\n    <legend>Which <b>color</b> do you prefer?</legend>\n  </fieldset>\n</form>'
    await handlers.tool_call({ toolName: 'ask', input: { html } }, ctx())
    await handlers.tool_call({ toolName: 'ask', input: {} }, ctx())
    await handlers.tool_call({ toolName: 'bash', input: {} }, ctx())
    await handlers.tool_approval_requested({ toolName: 'bash', prompt: { full: 'Allow tool: bash\nCommand: touch x.txt' } }, ctx())
    await handlers.tool_approval_resolved({ approved: true }, ctx())
    assert.equal(sent.length, 4)
    assert.deepEqual(sent[0][1].ask, { kind: 'question', text: 'Which color do you prefer?', options: [] })
    assert.equal(sent[1][1].ask.text, 'a question')
    assert.deepEqual(sent[2][1].ask, { kind: 'approval', text: 'Allow tool: bash Command: touch x.txt', options: [] })
    assert.equal(sent[3][0], 'UserPromptSubmit')
  } finally { restore() }
})


const radio = '<form>\n  <fieldset>\n    <legend>Which color do you prefer?</legend>\n    <label><input type="radio" name="color" value="Red" checked> Red</label>\n    <label><input type="radio" name="color" value="Blue"> Blue</label>\n  </fieldset>\n</form>'
const approval = { type: 'tool_approval_requested', approvalId: '2a2d30f6-1', toolName: 'bash', prompt: { full: 'Allow tool: bash\nCommand: touch o7e.txt' }, answerable: true }

test('omp: ask is held and answered by a steer message', async () => {
  const { handlers, sent, held, stops, pi, restore } = setup({ omp: true })
  try {
    const msgs = []
    pi.sendUserMessage = (...a) => { msgs.push(a) }
    await handlers.tool_call({ toolName: 'ask', toolCallId: 't1', input: { html: radio } }, ctx())
    assert.equal(sent.length, 0)
    const p = held[0][0]
    assert.equal(p.hook_event_name, 'PermissionRequest')
    assert.equal(p.agent, 'omp')
    assert.deepEqual(p.ask, { kind: 'question', text: 'Which color do you prefer?', options: ['Red', 'Blue'] })
    assert.equal(p.tool_name, 'AskUserQuestion')
    assert.deepEqual(p.tool_input.questions[0], { question: 'Which color do you prefer?', header: '', options: [{ label: 'Red', description: '' }, { label: 'Blue', description: '' }], multiSelect: false })
    held[0][1]({ behavior: 'allow', updatedInput: { answers: { 'Which color do you prefer?': 'Blue' } } })
    assert.deepEqual(msgs, [['My answer to your question: Blue', { deliverAs: 'steer' }]])
    held[0][1]({ behavior: 'allow', updatedInput: { answers: { q: 'Red' } } })
    assert.equal(msgs.length, 1)
    assert.equal(stops.n, 0)
  } finally { restore() }
})

test('omp: ask answered in the terminal stops the hold', async () => {
  const { handlers, sent, held, stops, pi, restore } = setup({ omp: true })
  try {
    const msgs = []
    pi.sendUserMessage = (...a) => { msgs.push(a) }
    await handlers.tool_call({ toolName: 'ask', toolCallId: 't1', input: { html: radio } }, ctx())
    await handlers.tool_result({ toolName: 'ask', toolCallId: 't1' }, ctx())
    assert.equal(stops.n, 1)
    held[0][1]({ behavior: 'allow', updatedInput: { answers: { q: 'Red' } } })
    assert.equal(msgs.length, 0)
    assert.equal(sent[0][0], 'PostToolUse')
  } finally { restore() }
})

test('omp: ask options only for one group of radios', async () => {
  const { handlers, held, pi, restore } = setup({ omp: true })
  try {
    pi.sendUserMessage = () => {}
    const two = '<fieldset><legend>A</legend><input type="radio" value="x"></fieldset><fieldset><legend>B</legend><input type="radio" value="y"></fieldset>'
    const text = '<fieldset><legend>A</legend><input type="text" name="n"></fieldset>'
    await handlers.tool_call({ toolName: 'ask', toolCallId: 'a', input: { html: two } }, ctx())
    await handlers.tool_call({ toolName: 'ask', toolCallId: 'b', input: { html: text } }, ctx())
    assert.deepEqual(held[0][0].ask.options, [])
    assert.deepEqual(held[1][0].ask.options, [])
  } finally { restore() }
})

test('omp: without sendUserMessage the ask is only reported', async () => {
  const { handlers, sent, held, restore } = setup({ omp: true })
  try {
    await handlers.tool_call({ toolName: 'ask', toolCallId: 't1', input: { html: radio } }, ctx())
    assert.equal(held.length, 0)
    assert.equal(sent[0][0], 'Ask')
  } finally { restore() }
})

test('omp: approval is held and resolved', async () => {
  const { handlers, sent, held, restore } = setup({ omp: true })
  try {
    const calls = []
    const c = ctx({ resolveToolApproval: (...a) => { calls.push(a); return true } })
    await handlers.tool_approval_requested(approval, c)
    assert.equal(sent.length, 0)
    const p = held[0][0]
    const text = 'Allow tool: bash Command: touch o7e.txt'
    assert.deepEqual(p.ask, { kind: 'approval', text, options: [] })
    assert.equal(p.tool_name, 'bash')
    assert.deepEqual(p.tool_input, { command: text })
    held[0][1]({ behavior: 'allow' })
    assert.deepEqual(calls, [['2a2d30f6-1', 'once']])
    await handlers.tool_approval_requested({ ...approval, approvalId: 'x2' }, c)
    held[1][1]({ behavior: 'deny', message: 'no' })
    assert.deepEqual(calls[1], ['x2', 'deny'])
    await handlers.tool_approval_requested({ ...approval, approvalId: 'x3' }, c)
    held[2][1]({ updatedInput: {} })
    assert.equal(calls.length, 2)
  } finally { restore() }
})

test('omp: approval answered in the terminal stops the hold', async () => {
  const { handlers, sent, held, stops, restore } = setup({ omp: true })
  try {
    const calls = []
    const c = ctx({ resolveToolApproval: (...a) => { calls.push(a); return true } })
    await handlers.tool_approval_requested(approval, c)
    await handlers.tool_approval_resolved({ approvalId: '2a2d30f6-1' }, c)
    assert.equal(stops.n, 1)
    held[0][1]({ behavior: 'allow' })
    assert.equal(calls.length, 0)
    assert.equal(sent[0][0], 'UserPromptSubmit')
  } finally { restore() }
})

test('omp: approval not answerable is only reported', async () => {
  const { handlers, sent, held, restore } = setup({ omp: true })
  try {
    const c = ctx({ resolveToolApproval: () => true })
    await handlers.tool_approval_requested({ ...approval, answerable: false }, c)
    await handlers.tool_approval_requested({ ...approval, approvalId: undefined }, c)
    await handlers.tool_approval_requested(approval, ctx())
    assert.equal(held.length, 0)
    assert.deepEqual(sent.map((s) => s[0]), ['Ask', 'Ask', 'Ask'])
  } finally { restore() }
})

test('omp: sub agent holds nothing; shutdown stops every hold; throws are caught', async () => {
  const { handlers, sent, held, stops, pi, restore } = setup({ omp: true })
  try {
    pi.sendUserMessage = () => { throw new Error('boom') }
    const c = ctx({ resolveToolApproval: () => { throw new Error('boom') } })
    await handlers.tool_call({ toolName: 'ask', toolCallId: 't', input: { html: radio } }, ctx({ agent: { kind: 'sub' } }))
    assert.equal(held.length + sent.length, 0)
    await handlers.tool_call({ toolName: 'ask', toolCallId: 't', input: { html: radio } }, ctx())
    await handlers.tool_approval_requested(approval, c)
    held[0][1]({ updatedInput: { answers: { q: 'Red' } } })
    held[1][1]({ behavior: 'allow' })
    await handlers.tool_call({ toolName: 'ask', toolCallId: 'u', input: { html: radio } }, ctx())
    await handlers.session_shutdown({}, ctx())
    assert.equal(stops.n, 1)
  } finally { restore() }
})

test('real sender.hold', { timeout: 5000 }, async () => {
  const { mkdtempSync, writeFileSync } = await import('node:fs')
  const { tmpdir } = await import('node:os')
  const dir = mkdtempSync(tmpdir() + '/hold-')
  const mk = (name, body) => { const f = dir + '/' + name; writeFileSync(f, body); return f }
  const real = sender.script
  // hold deliberately unrefs its child; the test runner needs a live handle while awaiting it.
  const keepAlive = setInterval(() => {}, 1000)
  try {
    sender.script = mk('allow.sh', 'cat >/dev/null\necho \'{"hookSpecificOutput":{"decision":{"behavior":"allow"}}}\'\n')
    const got = await new Promise((res) => { sender.hold({ cwd: dir }, res) })
    assert.deepEqual(got, { behavior: 'allow' })
    sender.script = mk('none.sh', 'cat >/dev/null\n')
    let called = false
    sender.hold({ cwd: dir }, () => { called = true })
    await new Promise((r) => setTimeout(r, 300))
    assert.equal(called, false)
    sender.script = mk('sleep.sh', 'sleep 30\n')
    const t0 = Date.now()
    const stop = sender.hold({ cwd: dir }, () => { called = true })
    await new Promise((r) => setTimeout(r, 100))
    stop()
    await new Promise((r) => setTimeout(r, 500))
    assert.ok(Date.now() - t0 < 2000)
    assert.equal(called, false)
  } finally { clearInterval(keepAlive); sender.script = real }
})

// forge_ask: pi's own ask tool that Home can answer
const askTool = (s) => s.tools.find((t) => t.name === 'forge_ask')
const askRun = (s, params, c) => askTool(s).execute('id', params, undefined, undefined, c)
const textOf = (r) => r.content[0].text
const Q = { question: 'Which color?', options: ['Red', 'Blue'] }

test('forge_ask: registered for plain pi only, a pi without registerTool does not throw', () => {
  const a = setup({ omp: false }); const b = setup({ omp: true })
  try {
    assert.deepEqual(a.tools.map((t) => t.name), ['forge_return_address', 'forge_ask'])
    assert.deepEqual(b.tools.map((t) => t.name), ['forge_return_address'])
    const handlers = {}
    assert.doesNotThrow(() => factory({ on: (n, h) => { handlers[n] = h } }))
    assert.equal(typeof handlers.input, 'function')
  } finally { a.restore(); b.restore() }
})

test('forge_ask: a local answer holds the ask and stops the hold', async () => {
  const s = setup({ omp: false })
  try {
    const r = await askRun(s, Q, ctx({ hasUI: true, ui: { select: async () => 'Red' } }))
    assert.equal(textOf(r), 'The human answered: Red')
    const p = s.held[0][0]
    assert.equal(p.hook_event_name, 'PermissionRequest'); assert.equal(p.agent, 'pi')
    assert.deepEqual({ ask: p.ask, tool_name: p.tool_name, tool_input: p.tool_input }, mod.questionPayload('Which color?', ['Red', 'Blue']))
    assert.equal(s.stops.n, 1)
  } finally { s.restore() }
})

test('forge_ask: Home answers while the dialog waits', async () => {
  const s = setup({ omp: false })
  try {
    const select = (_t, _o, { signal }) => new Promise((res) => signal.addEventListener('abort', () => res(undefined)))
    const run = askRun(s, Q, ctx({ hasUI: true, ui: { select } }))
    s.held[0][1]({ behavior: 'allow', updatedInput: { answers: { 'Which color?': 'Blue' } } })
    assert.equal(textOf(await run), 'The human answered: Blue')
    assert.equal(s.stops.n, 1)
  } finally { s.restore() }
})

test('forge_ask: closed with no answer; no UI; bad input', async () => {
  const s = setup({ omp: false })
  try {
    assert.equal(textOf(await askRun(s, Q, ctx({ hasUI: true, ui: { select: async () => undefined } }))), 'The human closed the question without an answer.')
    assert.match(textOf(await askRun(s, Q, ctx({ hasUI: false }))), /plain text/)
    assert.match(textOf(await askRun(s, { question: 'x', options: ['a'] }, ctx({ hasUI: true, ui: { select: async () => 'a' } }))), /two or more options/)
    assert.match(textOf(await askRun(s, { question: ' ', options: ['a', 'b'] }, ctx({ hasUI: true, ui: { select: async () => 'a' } }))), /two or more options/)
    assert.equal(s.held.length, 1) // only the first one held
  } finally { s.restore() }
})

test('forge_ask: its dialog is not reported twice; a sub agent holds nothing', async () => {
  const s = setup({ omp: false })
  try {
    let inside
    const select = async () => {
      await s.handlers.ui_prompt_start({ title: 'Which color?' }, ctx())
      await s.handlers.ui_prompt_end({}, ctx())
      inside = s.sent.length
      return 'Red'
    }
    await askRun(s, Q, ctx({ hasUI: true, ui: { select } }))
    assert.equal(inside, 0)
    await s.handlers.ui_prompt_start({ title: 'Later' }, ctx())
    assert.equal(s.sent.length, 1)
    const before = s.held.length
    const r = await askRun(s, Q, ctx({ hasUI: true, agent: { kind: 'sub' }, ui: { select: async () => 'Blue' } }))
    assert.equal(textOf(r), 'The human answered: Blue')
    assert.equal(s.held.length, before)
  } finally { s.restore() }
})

// ask_user (the package pi-ask-user): Home cannot answer its dialog
test('pi: ask_user with choices is sent to forge_ask; any other ask_user shows its question', async () => {
  const s = setup({ omp: false })
  try {
    const call = (input, c = ctx()) => s.handlers.tool_call({ toolName: 'ask_user', toolCallId: 'c1', input }, c)
    const blocked = await call({ question: 'Which color?', options: ['Red', { title: 'Blue' }] })
    assert.equal(blocked.block, true)
    assert.match(blocked.reason, /forge_ask/)
    assert.match(blocked.reason, /plain string/)
    s.pi.getActiveTools = () => ['read', 'ask_user'] // forge_ask turned off: nothing to send the agent to
    assert.equal(await call({ question: 'Which color?', options: ['Red', 'Blue'] }), undefined)
    s.pi.getActiveTools = () => ['forge_ask']
    assert.equal((await call({ question: 'Which color?', options: ['Red', 'Blue'] })).block, true)
    assert.equal(await s.handlers.tool_call({ toolName: 'bash', input: {} }, ctx()), undefined)
    for (const input of [{ question: 'Your name?' }, { question: 'Pick some', options: ['a', 'b'], allowMultiple: true }, { questions: [{ question: 'First of two?', options: ['a', 'b'] }] }]) {
      assert.equal(await call(input), undefined)
    }
    await s.handlers.ui_prompt_start({ kind: 'custom' }, ctx())
    assert.equal(s.sent.at(-1)[1].ask.text, 'First of two?')
    await s.handlers.tool_result({ toolName: 'ask_user' }, ctx())
    await s.handlers.ui_prompt_start({ kind: 'custom' }, ctx())
    assert.equal(s.sent.at(-1)[1].ask.text, 'a question')
    await call({ question: 'Aborted, so no tool_result?' })
    await s.handlers.ui_prompt_start({ kind: 'custom' }, ctx())
    await s.handlers.ui_prompt_end({ kind: 'custom' }, ctx())
    await s.handlers.ui_prompt_start({ kind: 'custom' }, ctx())
    assert.equal(s.sent.at(-1)[1].ask.text, 'a question')
    assert.equal(await call({ question: 'Which color?', options: ['Red', 'Blue'] }, ctx({ agent: { kind: 'sub' } })), undefined)
  } finally { s.restore() }
})

test('pi: with no forge_ask, ask_user is not blocked; omp blocks nothing', async () => {
  const handlers = {}
  mod.default({ on: (name, h) => { handlers[name] = h } })
  assert.equal(await handlers.tool_call({ toolName: 'ask_user', input: { question: 'Which?', options: ['a', 'b'] } }, ctx()), undefined)
  const s = setup({ omp: true })
  try {
    assert.equal(await s.handlers.tool_call({ toolName: 'ask_user', input: { question: 'Which?', options: ['a', 'b'] } }, ctx()), undefined)
  } finally { s.restore() }
})

const rpc = 'subagents:rpc:v1:'
function provider() {
  const bus = new EventEmitter()
  const events = {
    on(name, fn) { bus.on(name, fn); return () => bus.off(name, fn) },
    emit(name, value) { bus.emit(name, value) },
  }
  let clock = 0
  const native = { events, getAllTools: () => [{ name: 'subagent' }], active: 0, runs: [] }
  native.reply = (request, override) => {
    const { version, requestId, method, params } = request
    assert.deepEqual([version, method, params], [1, 'status', {}])
    events.emit(rpc + 'reply:' + requestId, { version, requestId, method, success: true,
      data: { fleet: { version: 1, totalActive: native.active, entries: [], omitted: native.active },
        asyncSnapshot: { kind: 'pi-subagents.async-status-snapshot', version: 1, generatedAt: clock++, runs: native.runs } },
      ...override })
  }
  native.handle = (request) => native.reply(request)
  events.on(rpc + 'request', (request) => native.handle(request))
  native.listeners = (name) => bus.listenerCount(name)
  return native
}
const flush = () => new Promise((resolve) => setImmediate(resolve))

for (const sandbox of [false, true]) {
  test(`pi ${sandbox ? 'sandbox' : 'tracking'}: native active child holds Stop through settlement`, async () => {
    const native = provider()
    const dir = await mkdtemp(join(tmpdir(), 'forge-child-'))
    const previous = process.env.MUSTER_EVENTS
    process.env.MUSTER_EVENTS = dir
    const s = setup({ omp: false, api: sandbox ? undefined : native })
    try {
      if (sandbox) {
        const { default: factory } = await import(new URL('../../engine/muster/pi_events.ts?child', import.meta.url))
        factory({ ...native, on: (name, handler) => { s.handlers[name] = handler } })
      }
      await s.handlers.session_start?.({ reason: 'new' }, ctx())
      native.active = 2
      native.events.emit('subagent:async-started', { id: 'child', sessionId: 's1' })
      await s.handlers.agent_settled({}, ctx())
      await flush()
      const names = async () => sandbox
        ? await Promise.all((await readdir(dir)).sort().map(async (file) => JSON.parse(await readFile(join(dir, file), 'utf8')).hook_event_name))
        : s.sent.map(([event]) => event)
      assert.deepEqual(await names(), ['SubagentActivity'])
      native.active = 1
      native.events.emit('subagent:jobs-changed', {})
      await flush()
      assert.deepEqual(await names(), ['SubagentActivity', 'SubagentActivity'])
      native.active = 0
      native.events.emit('subagent:async-complete', { runId: 'child', sessionId: 's1', state: 'complete', success: true })
      await flush()
      assert.deepEqual(await names(), ['SubagentActivity', 'SubagentActivity', 'Stop'])
    } finally {
      s.restore()
      if (previous === undefined) delete process.env.MUSTER_EVENTS
      else process.env.MUSTER_EVENTS = previous
      await rm(dir, { recursive: true, force: true })
    }
  })
}

test('pi: known process proof blocks zero, and only matching terminal evidence clears it', async () => {
  const native = provider()
  const s = setup({ omp: false, api: native })
  const event = (name, e) => native.events.emit(name, e)
  const proof = (state, runnerProcessInstanceId) => event('subagent:process-terminal', {
    runId: 'nested', state, runnerProcessInstanceId,
  })
  try {
    await s.handlers.session_start({ reason: 'new' }, ctx())
    event('subagent:async-started', { id: 'root', sessionId: 's1' })
    event('task:subagent:lifecycle', { id: 'nested', parentWorkflowRunId: 'root', status: 'started' })
    proof('pending', 'instance')
    await s.handlers.agent_settled({}, ctx())
    await flush()
    proof('unknown', 'instance')
    proof('not-started', 'instance')
    proof('observed', 'other-instance')
    event('subagent:async-complete', { runId: 'nested', state: 'failed', sessionId: 'foreign' })
    await flush()
    assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity'])
    proof('observed', 'instance')
    await flush()
    proof('unknown', 'instance') // a delayed weaker proof cannot undo an observed exit
    event('task:subagent:lifecycle', { id: 'nested', parentWorkflowRunId: 'root', status: 'started' })
    await s.handlers.agent_settled({}, ctx())
    await flush()
    assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity', 'Stop'])
    await s.handlers.agent_start({}, ctx())
    event('subagent:async-started', { id: 'cancelled', sessionId: 's1' })
    event('subagent:process-terminal', { runId: 'cancelled', state: 'unknown' })
    await s.handlers.agent_settled({}, ctx())
    await flush()
    event('subagent:async-complete', { runId: 'cancelled', state: 'stopped', sessionId: 's1' })
    await flush()
    assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity', 'Stop', 'SubagentActivity'])
    event('subagent:process-terminal', { runId: 'cancelled', state: 'observed' })
    await flush()
    assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity', 'Stop', 'SubagentActivity', 'Stop'])
  } finally { s.restore() }
})

for (const completion of ['async', 'failed', 'aborted']) {
  test(`pi: ${completion} completion preserves pending proof and accepts late proof`, async () => {
    const native = provider()
    const s = setup({ omp: false, api: native })
    const emit = (name, value) => native.events.emit(name, value)
    const proof = (state, childIndex = 0) => emit('subagent:process-terminal', {
      runId: 'child', runnerProcessInstanceId: 'instance', childIndex, state,
    })
    const complete = () => completion === 'async'
      ? emit('subagent:async-complete', { runId: 'child', sessionId: 's1', state: 'complete' })
      : emit('task:subagent:lifecycle', { id: 'child', sessionId: 's1', status: completion })
    try {
      await s.handlers.session_start({ reason: 'new' }, ctx())
      emit('subagent:async-started', { id: 'child', sessionId: 's1' })
      proof('pending')
      proof('unknown', 1)
      await s.handlers.agent_settled({}, ctx())
      await flush()
      complete()
      await flush()
      assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity'])
      proof('observed')
      await flush()
      assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity'])
      proof('observed', 1)
      await flush()
      proof('pending')
      proof('unknown', 1)
      await flush()
      assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity', 'Stop'])
      proof('unknown', 2)
      await flush()
      assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity', 'Stop', 'SubagentActivity'])
      proof('observed', 2)
      await flush()
      assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity', 'Stop', 'SubagentActivity', 'Stop'])
    } finally { s.restore() }
  })
}

test('pi: reload restores activity, deduplicates snapshots, and preserves lost proof uncertainty', async () => {
  const native = provider()
  const s = setup({ omp: false, api: native })
  try {
    await s.handlers.agent_settled({}, ctx())
    await flush()
    await s.handlers.session_shutdown({ reason: 'reload' }, ctx())
    native.active = 2
    native.runs = [{ id: 'child', state: 'running', updatedAt: 42 }]
    await s.handlers.session_start({ reason: 'reload' }, ctx())
    await flush()
    native.events.emit(rpc + 'ready', { session: { sessionId: 's1' } })
    native.events.emit('subagent:jobs-changed', {})
    await flush()
    assert.deepEqual(s.sent.map(([name]) => name), ['Stop', 'SubagentActivity'])
    native.runs[0].updatedAt++
    native.events.emit('subagent:jobs-changed', {})
    await flush()
    assert.deepEqual(s.sent.map(([name]) => name), ['Stop', 'SubagentActivity', 'SubagentActivity'])
    native.active = 0
    await s.handlers.input({ text: 'another turn' }, ctx())
    await s.handlers.agent_settled({}, ctx())
    await flush()
    assert.equal(s.sent.at(-1)[0], 'UserPromptSubmit')
    const fresh = ctx({ sessionManager: { getSessionId: () => 's2' } })
    await s.handlers.session_start({ reason: 'new' }, fresh)
    native.events.emit('subagent:async-started', { id: 'old', sessionId: 's1' })
    native.events.emit('subagent:process-terminal', { runId: 'old', state: 'unknown' })
    await s.handlers.agent_settled({}, fresh)
    await flush()
    assert.equal(s.sent.at(-1)[0], 'Stop')
    assert.equal(s.sent.at(-1)[1].session_id, 's2')
  } finally { s.restore() }
})

test('pi: a newer hint, parent resume, and shutdown invalidate stale settlement', async () => {
  const native = provider()
  const s = setup({ omp: false, api: native })
  const requests = []
  native.handle = (request) => requests.push(request)
  try {
    await s.handlers.session_start({ reason: 'new' }, ctx())
    await s.handlers.agent_settled({}, ctx())
    await flush()
    const old = requests.at(-1)
    native.events.emit('subagent:jobs-changed', {})
    native.events.emit('subagent:jobs-changed', {})
    await flush()
    const latest = requests.at(-1)
    assert.equal(requests.length, 3) // start, settle, one coalesced pair of hints
    native.reply(old)
    native.active = 2
    native.reply(latest)
    await flush()
    assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity'])
    native.active = 0
    native.events.emit('subagent:jobs-changed', {})
    await flush()
    await s.handlers.agent_start({}, ctx())
    native.reply(requests.at(-1))
    await flush()
    assert.equal(s.sent.length, 1)
    await s.handlers.agent_settled({}, ctx())
    await flush()
    const pending = requests.at(-1)
    await s.handlers.session_shutdown({ reason: 'reload' }, ctx())
    assert.equal(native.listeners(rpc + 'reply:' + pending.requestId), 0)
    assert.equal(native.listeners('subagent:jobs-changed'), 0)
    native.reply(pending)
    await flush()
    assert.equal(s.sent.length, 1)
  } finally { s.restore() }
})

test('pi: error, malformed status and timeout hold Stop with a single uncertainty observation', async () => {
  const native = provider()
  const s = setup({ omp: false, api: native })
  try {
    native.handle = (request) => native.reply(request, { success: false })
    await s.handlers.agent_settled({}, ctx())
    await flush()
    native.handle = (request) => native.reply(request, { data: { fleet: { version: 1, totalActive: -1 } } })
    native.events.emit('subagent:jobs-changed', {})
    await flush()
    let timed
    native.handle = (request) => { timed = request }
    native.events.emit('subagent:jobs-changed', {})
    await new Promise((resolve) => setTimeout(resolve, 1050))
    assert.equal(native.listeners(rpc + 'reply:' + timed.requestId), 0)
    assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity'])
    native.reply(timed)
    await flush()
    assert.equal(s.sent.length, 1)
    native.handle = (request) => native.reply(request)
    native.events.emit('subagent:jobs-changed', {})
    await flush()
    assert.deepEqual(s.sent.map(([name]) => name), ['SubagentActivity', 'Stop'])
  } finally { s.restore() }
})

test('pi: startup metadata does not make a fresh session uncertain', async () => {
  const native = provider()
  const s = setup({ omp: false, api: native })
  const startup = async (id, entries) => {
    const c = ctx({ sessionManager: { getSessionId: () => id, getEntryCount: () => entries.length, getEntries: () => entries } })
    await s.handlers.session_start({ reason: 'startup' }, c)
    await s.handlers.agent_settled({}, c)
    await flush()
  }
  try {
    const metadata = [{ type: 'model_change' }, { type: 'thinking_level_change' }]
    await startup('fresh', metadata)
    assert.deepEqual(s.sent.map(([name]) => name), ['Stop'])
    await startup('historical', [...metadata, { type: 'message', message: { role: 'user' } }])
    assert.deepEqual(s.sent.map(([name]) => name), ['Stop', 'SubagentActivity'])
    await startup('compacted', [...metadata, { type: 'compaction' }])
    assert.deepEqual(s.sent.map(([name]) => name), ['Stop', 'SubagentActivity', 'SubagentActivity'])
  } finally { s.restore() }
})

for (const omp of [false, true]) {
  test(`${omp ? "omp" : "pi"} recognizes its native invocation and checks Forge resource identity`, async () => {
    const { handlers, sent, restore } = setup({ omp });
    const skill = new URL("../../skills/plan/SKILL.md", import.meta.url).pathname;
    const prompt = (path) => omp
      ? `[IMPORTANT: User invoked the "plan" skill; follow its instructions. Full skill below.]\n\nbody\n\n---\n\n[Skill directory: ${path.replace(/\/SKILL\.md$/, "")}]\nResolve relative paths in this skill`
      : `<skill name="plan" location="${path}">\nReferences are relative to the directory.\n\nbody\n</skill>`;
    try {
      await handlers.before_agent_start({ prompt: prompt(skill) }, ctx());
      await handlers.before_agent_start({ prompt: prompt("/other/skills/plan/SKILL.md") }, ctx());
      await handlers.before_agent_start({ prompt: "mention " + prompt(skill) }, ctx());
      assert.deepEqual(sent.filter(([event]) => event === "SubagentActivity").map(([, p]) => p.skill_entry), ["plan", null]);
    } finally {
      restore();
    }
  });
}

test('forge_ask: relay uses only its native dialog', async () => {
  const old = process.env.MUSTER_RELAY; process.env.MUSTER_RELAY = 'relay'
  const s = setup({ omp: false })
  try {
    for (const answer of ['Red', undefined, 'Blue']) {
      const r = await askRun(s, Q, ctx({ hasUI: true, ui: { select: async () => answer } }))
      assert.match(textOf(r), answer ? new RegExp(answer) : /closed/)
    }
    assert.equal(s.held.length, 0)
  } finally { s.restore(); if (old === undefined) delete process.env.MUSTER_RELAY; else process.env.MUSTER_RELAY = old }
})

test('forge_ask: an already interrupted relay question receives an aborted signal', async () => {
  const old = process.env.MUSTER_RELAY; process.env.MUSTER_RELAY = 'relay'
  const s = setup({ omp: false }); const ac = new AbortController(); ac.abort()
  try {
    let aborted = false
    await askTool(s).execute('id', Q, ac.signal, undefined, ctx({ hasUI: true, ui: { select: async (_q, _o, options) => { aborted = options.signal.aborted } } }))
    assert.equal(aborted, true)
  } finally { s.restore(); if (old === undefined) delete process.env.MUSTER_RELAY; else process.env.MUSTER_RELAY = old }
})

test('forge_ask: interrupt aborts a waiting relay dialog', async () => {
  const old = process.env.MUSTER_RELAY; process.env.MUSTER_RELAY = 'relay'
  const s = setup({ omp: false }); const ac = new AbortController()
  try {
    const select = (_q, _o, { signal }) => new Promise((resolve) => signal.addEventListener('abort', () => resolve(undefined)))
    const pending = askTool(s).execute('id', Q, ac.signal, undefined, ctx({ hasUI: true, ui: { select } }))
    ac.abort()
    assert.match(textOf(await pending), /closed/)
    assert.equal(s.held.length, 0)
  } finally { s.restore(); if (old === undefined) delete process.env.MUSTER_RELAY; else process.env.MUSTER_RELAY = old }
})

const CASES = JSON.parse(readFileSync(new URL('../../engine/tests/contract/inbox/cases.json', import.meta.url), 'utf8')).reader
const REPORT = 'fxabcdefgh: done — PR #1 https://example.invalid/pr/1 | suite 0 OK | not fixed: none | needs human: none'

const fresh = (ms = Date.now()) => String(ms).padStart(13, '0') + '-' + randomBytes(4).toString('hex')

// A stand-in for pi: handlers by name, and every send recorded in the shapes of the contract fixture.
function harness({ busy = false, session = 's1' } = {}) {
  const calls = []
  const handlers = {}
  const pi = {
    on: (name, h) => { handlers[name] = h },
    sendUserMessage: (text, options) => { calls.push(['sendUserMessage', text, options ?? null]) },
    sendMessage: (message, options) => { calls.push(['sendMessage', message.customType, message.content, options ?? null]) },
  }
  const ctx = { isIdle: () => !busy, abort: async () => { calls.push(['abort']) }, sessionManager: { getSessionId: () => session } }
  return { calls, handlers, pi, ctx }
}

async function withInbox(run, { busy, session, kind = 'pi', deps, m = mod } = {}) {
  const dir = await mkdtemp(join(tmpdir(), 'fxt-'))
  mkdirSync(join(dir, 'in'))
  mkdirSync(join(dir, 'out'))
  const h = harness({ busy, session })
  const reader = m.inboxReader(h.pi, kind, join(dir, 'in'), join(dir, 'out'), deps)
  const write = (command, id = fresh()) => {
    writeFileSync(join(dir, 'in', id + '.json'), JSON.stringify({ id, ...command }))
    return id
  }
  const answer = (id) => JSON.parse(readFileSync(join(dir, 'out', id + '.json'), 'utf8'))
  try { await run({ dir, h, reader, write, answer }) } finally {
    reader.close()
    chmodSync(join(dir, 'in'), 0o755)
    await rm(dir, { recursive: true, force: true })
  }
}

function contract(name, m, skipHolding = false) {
  const swap = (v) => (typeof v === 'string' ? v.replace('<FROM_WORKER>', m.FROM_WORKER).replace('<FROM_COORDINATOR>', m.FROM_COORDINATOR) : v)
  for (const c of CASES) {
    if (skipHolding && c.holding) continue
    test('inbox contract (' + name + '): ' + c.name, async () => {
      await withInbox(async ({ h, reader, write, answer }) => {
        for (let i = 0; i < c.turn; i++) h.handlers.agent_start({}, h.ctx)
        if (c.holding) reader.setHolding(1)
        const command = { ...c.command, text: swap(c.command.text) }
        const id = write(command)
        await reader.tick(h.ctx)
        assert.deepEqual(h.calls, c.calls.map((call) => call.map(swap)))
        assert.deepEqual(answer(id), c.answer)
        assert.equal(existsSync(join(reader.address().inbox, 'in', id + '.json')), false)
      }, { busy: c.busy, session: c.session, m })
    })
  }
}
contract('track.ts', mod)
const engineMod = await import(new URL('../../engine/muster/pi_events.ts?inbox', import.meta.url))
contract('pi_events.ts', engineMod, true)

for (const [name, m] of [['track.ts', mod], ['pi_events.ts', engineMod]]) {
  test('inbox (' + name + '): where ps cannot run, as in a role, the inbox still opens with no start text', async () => {
    const saved = process.env.PATH
    process.env.PATH = '/nonexistent'
    try {
      await withInbox(async ({ dir, h, reader }) => {
        await reader.tick(h.ctx)
        assert.equal(JSON.parse(readFileSync(join(dir, 'out', 'ready.json'), 'utf8')).started, null)
      }, { m })
    } finally { process.env.PATH = saved }
  })
}

// #816 (pi 1.12.0): while /compact runs, isIdle() is false with no turn. pi then starts a turn for a sendMessage and
// refuses a sendUserMessage, whatever deliverAs says. omp 19.8.14 holds both by itself.
for (const [name, m] of [['track.ts', mod], ['pi_events.ts', engineMod]]) {
  test('inbox (' + name + '): pi gets what came during a compaction when it ends, one a pass, and only then the answer', async () => {
    const o = { busy: true }
    await withInbox(async ({ dir, h, reader, write, answer }) => {
      h.ctx.isIdle = () => !o.busy
      const at = Date.now()
      const human = write({ op: 'follow_up', origin: 'human', text: 'hello' }, fresh(at - 3))
      const report = write({ op: 'follow_up', origin: 'worker', text: REPORT }, fresh(at - 2))
      const steer = write({ op: 'steer', origin: 'human', text: 'now' }, fresh(at - 1))
      const answered = (id) => existsSync(join(dir, 'out', id + '.json'))
      await reader.tick(h.ctx)
      await reader.tick(h.ctx)
      assert.deepEqual(h.calls, [])
      assert.deepEqual([human, report].map(answered), [false, false]) // pi does not have them yet
      assert.deepEqual(answer(steer), { ok: false, refused: 'no turn runs' })
      o.busy = false
      const late = write({ op: 'follow_up', origin: 'human', text: 'late' }, fresh(at))
      await reader.tick(h.ctx)
      assert.deepEqual(h.calls, [['sendUserMessage', 'hello', { deliverAs: 'followUp' }]])
      assert.deepEqual([human, report, late].map(answered), [true, false, false])
      await reader.tick(h.ctx)
      await reader.tick(h.ctx)
      assert.deepEqual(h.calls.slice(1), [
        ['sendMessage', 'forge-report', m.FROM_WORKER + REPORT, { triggerTurn: true, deliverAs: 'followUp' }],
        ['sendUserMessage', 'late', { deliverAs: 'followUp' }],
      ])
      assert.deepEqual([human, report, late].map(answer), [{ ok: true }, { ok: true }, { ok: true }])
    }, { m })
  })

  test('inbox (' + name + '): a chat replaced during a compaction never says sent', async () => {
    const o = { busy: true, session: 's1' }
    await withInbox(async ({ dir, h, reader, write, answer }) => {
      h.ctx.isIdle = () => !o.busy
      h.ctx.sessionManager.getSessionId = () => o.session
      const given = write({ op: 'follow_up', origin: 'human', text: 'one', session: 's1' })
      const left = write({ op: 'follow_up', origin: 'human', text: 'two' })
      await reader.tick(h.ctx)
      reader.close() // /new: pi closes this reader, and the next one finds the commands
      Object.assign(o, { busy: false, session: 's2' })
      unlinkSync(join(dir, 'in', left + '.json')) // its sender stopped waiting
      const next = m.inboxReader(h.pi, 'pi', join(dir, 'in'), join(dir, 'out'))
      try {
        await next.tick(h.ctx)
        assert.deepEqual(h.calls, [])
        assert.deepEqual(answer(given), { ok: false, refused: 'another session' })
        assert.equal(existsSync(join(dir, 'out', left + '.json')), false)
      } finally { next.close() }
    }, { m })
  })

  test('inbox (' + name + '): a Stop that ends the compaction keeps the order', async () => {
    const o = { busy: true }
    await withInbox(async ({ h, reader, write }) => {
      h.ctx.isIdle = () => !o.busy
      h.ctx.abort = async () => { o.busy = false }
      write({ op: 'follow_up', origin: 'human', text: 'one' })
      await reader.tick(h.ctx)
      const at = Date.now()
      write({ op: 'interrupt', turn: 0 }, fresh(at))
      write({ op: 'follow_up', origin: 'human', text: 'two' }, fresh(at + 1))
      for (let i = 0; i < 3; i++) await reader.tick(h.ctx)
      assert.deepEqual(h.calls.map((c) => c[1]), ['one', 'two'])
    }, { m })
  })

  test('inbox (' + name + '): a sender that stopped waiting gets no late answer, and pi still gets the message', async () => {
    const o = { busy: true }
    await withInbox(async ({ dir, h, reader, write }) => {
      h.ctx.isIdle = () => !o.busy
      const id = write({ op: 'follow_up', origin: 'human', text: 'hello' })
      await reader.tick(h.ctx)
      unlinkSync(join(dir, 'in', id + '.json'))
      o.busy = false
      await reader.tick(h.ctx)
      assert.equal(h.calls.length, 1)
      assert.equal(existsSync(join(dir, 'out', id + '.json')), false)
    }, { m })
  })

  test('inbox (' + name + '): a compaction after a turn holds too, and a turn does not', async () => {
    await withInbox(async ({ h, reader, write }) => {
      h.handlers.agent_start({}, h.ctx)
      write({ op: 'follow_up', origin: 'human', text: 'in the turn' })
      await reader.tick(h.ctx)
      assert.equal(h.calls.length, 1)
      h.handlers.agent_settled({}, h.ctx)
      write({ op: 'follow_up', origin: 'human', text: 'in the compaction' })
      await reader.tick(h.ctx)
      assert.equal(h.calls.length, 1)
      h.handlers.agent_start({}, h.ctx) // the person's next prompt came first: queued into that turn
      await reader.tick(h.ctx)
      assert.deepEqual(h.calls[1], ['sendUserMessage', 'in the compaction', { deliverAs: 'followUp' }])
    }, { busy: true, m })
  })
}

test('inbox: omp holds a message during a compaction by itself, so it gets it at once', async () => {
  await withInbox(async ({ h, reader, write }) => {
    write({ op: 'follow_up', origin: 'worker', text: REPORT })
    await reader.tick(h.ctx)
    assert.equal(h.calls.length, 1)
  }, { busy: true, kind: 'omp' })
})

test('inbox: the two files carry the same constants', () => {
  assert.equal(engineMod.REPORT.source, mod.REPORT.source)
  assert.equal(engineMod.CONTROL.source, mod.CONTROL.source)
  assert.equal(engineMod.FROM_WORKER, mod.FROM_WORKER)
  assert.equal(engineMod.FROM_COORDINATOR, mod.FROM_COORDINATOR)
  assert.equal(engineMod.inboxReader.toString(), mod.inboxReader.toString())
})

async function engineFactory(env) {
  const key = Symbol.for('muster.inbox.dirs')
  delete globalThis[key]
  const saved = { MUSTER_INBOX: process.env.MUSTER_INBOX, MUSTER_OUTBOX: process.env.MUSTER_OUTBOX }
  delete process.env.MUSTER_INBOX; delete process.env.MUSTER_OUTBOX
  Object.assign(process.env, env)
  const handlers = {}
  const m = await import(new URL('../../engine/muster/pi_events.ts?factory' + Math.random(), import.meta.url))
  m.default({ on: (name, h) => { (handlers[name] ??= []).push(h) } })
  for (const h of handlers.session_start ?? []) await h({}, { isIdle: () => true, sessionManager: { getSessionId: () => 's1' } })
  const left = [process.env.MUSTER_INBOX, process.env.MUSTER_OUTBOX] // what a child process of the agent would see
  for (const k in saved) if (saved[k] === undefined) delete process.env[k]; else process.env[k] = saved[k]
  delete globalThis[key]
  return { handlers, left, inbox: m.inboxAddress() }
}

test('inbox (pi_events.ts): with the variables unset no reader opens', async () => {
  const { inbox } = await engineFactory({})
  assert.equal(inbox, null)
})

test('inbox (pi_events.ts): with both set it writes ready.json and clears the variables', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'fxe-'))
  mkdirSync(join(dir, 'in')); mkdirSync(join(dir, 'out'))
  const { handlers, left, inbox } = await engineFactory({ MUSTER_INBOX: join(dir, 'in'), MUSTER_OUTBOX: join(dir, 'out') })
  try {
    assert.equal(JSON.parse(readFileSync(join(dir, 'out', 'ready.json'), 'utf8')).pid, process.pid)
    assert.equal(inbox.inbox, dir)
    assert.deepEqual(left, [undefined, undefined])
  } finally {
    for (const h of handlers.session_shutdown) await h({ reason: 'quit' }, { sessionManager: { getSessionId: () => 's1' } })
    await rm(dir, { recursive: true, force: true })
  }
})

test('inbox: ready.json names this process and the session, and follows the session', async () => {
  await withInbox(async ({ dir, h, reader }) => {
    assert.equal(reader.address(), null)
    await reader.tick(h.ctx)
    await reader.ready
    const ready = JSON.parse(readFileSync(join(dir, 'out', 'ready.json'), 'utf8'))
    assert.deepEqual(Object.keys(ready).sort(), ['kind', 'pid', 'session', 'started'])
    assert.deepEqual([ready.kind, ready.session, ready.pid], ['pi', 's1', process.pid])
    assert.match(ready.started, /^\w{3} .*\d{4}$/)
    assert.deepEqual(reader.address(), { kind: 'pi', inbox: dir, pid: process.pid, started: ready.started })
    assert.equal(existsSync(join(dir, 'out', 'ready.json.tmp')), false)
    h.ctx.sessionManager.getSessionId = () => 's2'
    await reader.tick(h.ctx)
    assert.equal(JSON.parse(readFileSync(join(dir, 'out', 'ready.json'), 'utf8')).session, 's2')
  })
})

test('inbox: a command 31 seconds old gets no answer and no call', async () => {
  await withInbox(async ({ dir, h, reader, write }) => {
    const id = write({ op: 'start', origin: 'human', text: 'hello' }, fresh(Date.now() - 31000))
    await reader.tick(h.ctx)
    assert.equal(h.calls.length, 0)
    assert.equal(existsSync(join(dir, 'out', id + '.json')), false)
  })
})

test('inbox: a command already answered is not run again', async () => {
  await withInbox(async ({ dir, h, reader, write }) => {
    const id = fresh()
    writeFileSync(join(dir, 'out', id + '.json'), '{"ok":true}')
    write({ op: 'start', origin: 'human', text: 'hello' }, id)
    await reader.tick(h.ctx)
    assert.equal(h.calls.length, 0)
  })
})

test('inbox: a command whose file cannot be deleted runs once', async (t) => {
  if (process.getuid?.() === 0) return t.skip('root can write a read-only folder')
  await withInbox(async ({ dir, h, reader, write }) => {
    write({ op: 'start', origin: 'human', text: 'hello' })
    chmodSync(join(dir, 'in'), 0o555)
    await reader.tick(h.ctx)
    await reader.tick(h.ctx)
    assert.equal(h.calls.length, 1)
  })
})

test('inbox: two passes started together make one call', async () => {
  await withInbox(async ({ h, reader, write }) => {
    write({ op: 'start', origin: 'human', text: 'hello' })
    await Promise.all([reader.tick(h.ctx), reader.tick(h.ctx)])
    assert.equal(h.calls.length, 1)
  })
})

test('inbox: a start of 65537 characters is a bad command, 65536 is taken', async () => {
  await withInbox(async ({ h, reader, write, answer }) => {
    const big = write({ op: 'start', origin: 'human', text: 'x'.repeat(65537) })
    await reader.tick(h.ctx)
    assert.deepEqual(answer(big), { ok: false, refused: 'bad command' })
    assert.equal(h.calls.length, 0)
    const edge = write({ op: 'start', origin: 'human', text: 'x'.repeat(65536) })
    await reader.tick(h.ctx)
    assert.deepEqual(answer(edge), { ok: true })
  })
})

test('inbox: unreadable JSON is a bad command', async () => {
  await withInbox(async ({ dir, h, reader, answer }) => {
    const id = fresh()
    writeFileSync(join(dir, 'in', id + '.json'), 'not json')
    await reader.tick(h.ctx)
    assert.deepEqual(answer(id), { ok: false, refused: 'bad command' })
  })
})

const startText = (pid) => execFileSync('ps', ['-o', 'lstart=', '-p', String(pid)], { env: { ...process.env, LC_ALL: 'C', TZ: 'UTC0' }, encoding: 'utf8' }).trim()

test('inbox: a pid that another process got after a restart does not keep the reader closed', async () => {
  await withInbox(async ({ dir, h, reader }) => {
    await reader.tick(h.ctx)
    writeFileSync(join(dir, 'out', 'ready.json'), JSON.stringify({ kind: 'pi', session: 's0', pid: process.ppid, started: 'Mon Jan  1 00:00:00 2001' }))
    const next = mod.inboxReader(h.pi, 'pi', join(dir, 'in'), join(dir, 'out'))
    await next.tick(h.ctx)
    assert.equal(next.address().pid, process.pid)
    next.close()
  })
})

test('inbox: a reader does not open when another live process owns the folder', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'fxt-'))
  mkdirSync(join(dir, 'in'))
  mkdirSync(join(dir, 'out'))
  writeFileSync(join(dir, 'out', 'ready.json'), JSON.stringify({ kind: 'pi', session: 's0', pid: process.ppid, started: startText(process.ppid) }))
  const h = harness()
  const reader = mod.inboxReader(h.pi, 'pi', join(dir, 'in'), join(dir, 'out'))
  try {
    await reader.ready
    const id = fresh()
    writeFileSync(join(dir, 'in', id + '.json'), JSON.stringify({ id, op: 'start', origin: 'human', text: 'hello' }))
    await reader.tick(h.ctx)
    assert.equal(reader.address(), null)
    assert.equal(h.calls.length, 0)
    assert.equal(existsSync(join(dir, 'out', id + '.json')), false)
  } finally { reader.close(); await rm(dir, { recursive: true, force: true }) }
})

test('inbox: close stops the timer', async () => {
  await withInbox(async ({ h, reader, write }) => {
    reader.use(h.ctx)
    await new Promise((r) => setTimeout(r, 600)) // the timer alone opens the reader
    assert.notEqual(reader.address(), null)
    reader.close()
    assert.equal(reader.address(), null)
    write({ op: 'start', origin: 'human', text: 'hello' })
    await new Promise((r) => setTimeout(r, 600))
    assert.equal(h.calls.length, 0)
  })
})

for (const omp of [false, true]) {
  const agent = omp ? 'omp' : 'pi'
  test(agent + ': forge_return_address follows the folder of the process', async () => {
    const s = setup({ omp, api: { sendMessage: () => {} } })
    const tool = s.tools.find((x) => x.name === 'forge_return_address')
    const read = async () => textOf(await tool.execute('id', {}))
    const none = 'no report address: work in this session'
    const ui = ctx({ hasUI: true, isIdle: () => true })
    try {
      assert.equal(await read(), none)
      await s.handlers.session_start({ reason: 'startup' }, ctx({ hasUI: false }))
      assert.equal(await read(), none)
      await s.handlers.session_start({ reason: 'startup' }, ui)
      const first = JSON.parse(await read())
      assert.equal(first.kind, agent)
      assert.equal(first.pid, process.pid)
      assert.equal(statSync(first.inbox).mode & 0o777, 0o700)
      const helper = new URL('../../multiplexers/harness.py', import.meta.url).pathname
      const line = 'demo: done — PR #1 https://example.test/pr/1 | suite 1 OK | not fixed: none | needs human: none'
      const sent = await new Promise((done) => execFile('python3', [helper, 'report', JSON.stringify(first), line], { env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } }, (e, out, err) => done([e?.code ?? 0, out + err]))) // the real sender to the real reader
      assert.equal(sent[0], 0, sent[1])
      assert.equal(existsSync(join(first.inbox, 'in')) && existsSync(join(first.inbox, 'out')), true)
      assert.equal(JSON.parse(readFileSync(join(first.inbox, 'out', 'ready.json'), 'utf8')).kind, agent)
      await s.handlers[omp ? 'session_switch' : 'session_start']({}, ui)
      assert.equal(JSON.parse(await read()).inbox, first.inbox) // a reload keeps the folder
      const listeners = process.listeners('exit')
      await s.handlers.session_shutdown({ reason: omp ? 'quit' : 'reload' }, ui)
      assert.equal(await read(), none)
      assert.equal(existsSync(first.inbox), true)
      await s.handlers.session_start({ reason: 'reload' }, ui)
      assert.deepEqual(process.listeners('exit'), listeners) // one listener for one folder, however many reloads
      await s.handlers.session_shutdown({ reason: 'quit' }, ui)
      process.listeners('exit').at(-1).call(process)
      assert.equal(existsSync(first.inbox), false) // only the exit removes the folder
    } finally {
      await s.handlers.session_shutdown({ reason: 'quit' }, ui)
      s.restore()
    }
  })
}

test('every path in package.json pi.extensions exists', () => {
  const root = new URL('../../', import.meta.url)
  const pkg = JSON.parse(readFileSync(new URL('package.json', root), 'utf8'))
  assert.ok(pkg.pi.extensions.length > 0)
  for (const path of pkg.pi.extensions) assert.ok(existsSync(new URL(path, root)), path + ' is listed in package.json and missing')
})

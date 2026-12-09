import { test } from 'node:test'
import assert from 'node:assert/strict'

const mod = await import(new URL('./track.ts', import.meta.url))
const factory = mod.default
const sender = mod.sender

function setup({ omp }) {
  const handlers = {}
  const pi = { on: (name, h) => { handlers[name] = h } }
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
  const agent = omp ? 'omp' : 'pi'
  const base = (name) => ({ hook_event_name: name, session_id: 's1', cwd: '/w', agent })

  test(agent + ': prompt, tool, stop, shutdown', async () => {
    const { handlers, sent, restore } = setup({ omp })
    try {
      await handlers[omp ? 'before_agent_start' : 'input']({ text: 'hi', prompt: 'hi' }, ctx())
      await handlers.tool_result({ toolName: 'bash' }, ctx())
      await handlers[omp ? 'session_stop' : 'agent_settled']({}, ctx())
      await handlers.session_shutdown({ reason: 'quit' }, ctx())
      await handlers.session_shutdown({ reason: 'new' }, ctx())
      assert.deepEqual(sent.map((s) => s[0]), ['UserPromptSubmit', 'PostToolUse', 'Stop', 'SessionEnd', ...(omp ? ['SessionEnd'] : [])])
      assert.deepEqual(sent[0][1], base('UserPromptSubmit'))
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
    assert.deepEqual(sent[0], ['Ask', { hook_event_name: 'Ask', session_id: 's1', cwd: '/w', agent: 'pi', ask: { kind: 'question', text: 'Which color?', options: [] } }])
    assert.equal(sent[1][1].ask.text, 'a question')
    assert.deepEqual(sent[2], ['UserPromptSubmit', { hook_event_name: 'UserPromptSubmit', session_id: 's1', cwd: '/w', agent: 'pi' }])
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

test('real sender.hold', async () => {
  const { mkdtempSync, writeFileSync } = await import('node:fs')
  const { tmpdir } = await import('node:os')
  const dir = mkdtempSync(tmpdir() + '/hold-')
  const mk = (name, body) => { const f = dir + '/' + name; writeFileSync(f, body); return f }
  const real = sender.script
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
  } finally { sender.script = real }
})

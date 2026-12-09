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
  const real = sender.send
  // each payload carries the event's own time; the rest is compared exactly
  sender.send = (event, { at, ...payload }) => { assert.equal(typeof at, 'number'); sent.push([event, payload]) }
  factory(pi)
  const restore = () => { sender.send = real }
  return { handlers, sent, restore }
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
  const { handlers, sent, restore } = setup({ omp: true })
  try {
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

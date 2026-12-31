// The Claude inbox reader (hooks/inbox.js, a copy of engine/muster/claude_inbox/hooks/inbox.js) against a stand-in $.
import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import * as mod from '../engine/muster/claude_inbox/hooks/inbox.js'
import { register as forge } from './forge.js'

const ROOT = new URL('..', import.meta.url).pathname
const CASES = JSON.parse(fs.readFileSync(join(ROOT, 'engine/tests/contract/inbox/cases.json'), 'utf8')).claude_reader
const START = 'Sun Dec 20 10:00:00 2026'
const made = []
const tmp = () => { const d = fs.realpathSync(fs.mkdtempSync(join(tmpdir(), 'forge-inbox-'))); made.push(d); return d }
after(() => { for (const d of made) fs.rmSync(d, { recursive: true, force: true }) })
const never = () => new Promise(() => {})
const id = (ms = Date.now()) => ms + '-' + Math.floor(Math.random() * 0xffffffff).toString(16).padStart(8, '0')

// A stand-in $ with only what the module may use. o: {root, env, live: Set of live pids, killFails, rejects, session}
function stand(o = {}) {
  const data = o.data ?? tmp()
  const calls = [], runs = [], every = [], tools = []
  let slept = 0
  const live = o.live ?? new Set([4242])
  const sh = (argv) => { const r = spawnSync(argv[0], argv.slice(1), { encoding: 'utf8' }); return { exitCode: r.status, stdout: r.stdout, stderr: r.stderr } }
  const call = (name) => (arg) => { calls.push([name, arg]); o.onCall?.(name, arg); return o.rejects ? Promise.reject(new Error('no')) : never() }
  const $ = {
    plugin: { root: o.root ?? '/plugins/forge' },
    env: { get: async (name) => (o.env ?? {})[name] },
    fs: {
      read: async (p) => fs.readFileSync(p, 'utf8'),
      write: async (p, d) => { fs.writeFileSync(p, d) },
      list: async (p) => fs.readdirSync(p).map((name) => ({ name })),
      remove: async (p) => { fs.unlinkSync(p) },
      rename: async (a, b) => { fs.renameSync(a, b) },
      exists: async (p) => fs.existsSync(p),
    },
    process: {
      hookEnv: async () => ({ CLAUDE_PID: '4242', CLAUDE_PLUGIN_DATA: data }),
      run: async (argv, opts) => {
        runs.push(argv)
        if (argv[0] === 'ps') {
          const pid = Number(argv[argv.length - 1])
          return live.has(pid) ? { exitCode: 0, stdout: START + '\n', stderr: '' } : { exitCode: 1, stdout: '', stderr: '' }
        }
        if (argv[0] === 'kill') {
          if (o.killFails) throw new Error('could not run')
          const pid = Number(argv[2])
          return live.has(pid) ? { exitCode: 0, stdout: '', stderr: '' } : { exitCode: 1, stdout: '', stderr: 'kill: ' + pid + ': No such process\n' }
        }
        if (['mkdir', 'chmod', 'rm', '/bin/sh'].includes(argv[0])) return sh(argv)
        throw new Error('unexpected command ' + argv.join(' '))
      },
    },
    session: { id: async () => o.session ?? 's1' },
    prompt: { submit: call('prompt.submit') },
    command: { run: call('command.run') },
    turn: { abort: call('turn.abort') },
    clock: {
      sleep: (ms) => new Promise((resolve) => setImmediate(() => { slept += ms; resolve() })),
      every: (ms, fn) => { every.push([ms, fn]); return { cancel() {} } },
    },
    tool: { register: async (spec) => { tools.push(spec) } },
  }
  return { $, data, calls, runs, every, tools, live, slept: () => slept }
}

const folders = () => { const d = tmp(); fs.mkdirSync(d + '/in'); fs.mkdirSync(d + '/out'); return [d + '/in', d + '/out'] }
const put = (dir, cmd) => { fs.writeFileSync(join(dir, cmd.id + '.json'), JSON.stringify(cmd)); return cmd.id }
const answer = (out, i) => fs.existsSync(join(out, i + '.json')) ? JSON.parse(fs.readFileSync(join(out, i + '.json'), 'utf8')) : null
const fill = (v) => JSON.parse(JSON.stringify(v).replaceAll('<FROM_WORKER>', JSON.stringify(mod.FROM_WORKER).slice(1, -1)).replaceAll('<FROM_COORDINATOR>', JSON.stringify(mod.FROM_COORDINATOR).slice(1, -1)))

for (const c of CASES) {
  test('claude_reader: ' + c.name, async () => {
    const live = { status: c.status, waitingFor: c.waitingFor, mode: c.mode ?? undefined, turn: c.turn, turnId: 'T' }
    const s = stand({ session: c.session, rejects: c.rejects, onCall: (name) => { if (name === 'prompt.submit' && c.starts !== false) live.turn++ } })
    const [inDir, outDir] = folders()
    const reader = mod.inboxReader(s.$, live, inDir, outDir)
    assert.equal(await reader.start(), true)
    const i = put(inDir, { ...c.command, id: id() })
    await reader.tick()
    assert.deepEqual(s.calls, fill(c.calls))
    assert.deepEqual(answer(outDir, i), c.answer)
  })
}

const idle = () => ({ status: 'idle', waitingFor: null, mode: undefined, turn: 0, turnId: undefined })

test('a second tick does not run a taken command again', async () => {
  const s = stand({ onCall: () => {} })
  const [inDir, outDir] = folders()
  const live = { ...idle(), status: 'busy' }
  const r = mod.inboxReader(s.$, live, inDir, outDir)
  await r.start()
  const i = put(inDir, { id: id(), op: 'follow_up', origin: 'human', text: 'x' })
  await r.tick()
  fs.writeFileSync(join(inDir, i + '.json'), JSON.stringify({ id: i, op: 'follow_up', origin: 'human', text: 'x' }))
  fs.rmSync(join(outDir, i + '.json'))
  await r.tick()
  assert.equal(s.calls.length, 1)
})

test('a command whose answer exists is skipped; an old id is never answered', async () => {
  const s = stand()
  const [inDir, outDir] = folders()
  const r = mod.inboxReader(s.$, idle(), inDir, outDir)
  await r.start()
  const a = put(inDir, { id: id(), op: 'inspect' })
  fs.writeFileSync(join(outDir, a + '.json'), '{"ok":"before"}')
  const b = put(inDir, { id: id(Date.now() - 31_000), op: 'inspect' })
  await r.tick()
  assert.deepEqual(answer(outDir, a), { ok: 'before' })
  assert.equal(answer(outDir, b), null)
})

test('an idle start whose turn never starts does not hold the pass', async () => {
  const s = stand()
  const [inDir, outDir] = folders()
  const r = mod.inboxReader(s.$, idle(), inDir, outDir)
  await r.start()
  const now = Date.now()
  const a = put(inDir, { id: id(now), op: 'start', origin: 'human', text: 'x' })
  const b = put(inDir, { id: id(now + 1), op: 'inspect' })
  assert.ok(a < b)
  await r.tick()
  assert.ok(s.slept() < 5000, 'the pass waited ' + s.slept() + ' ms')
  assert.equal(answer(outDir, b).ok, true)
  while (s.slept() < 5300) await new Promise((resolve) => setImmediate(resolve))
  await new Promise((resolve) => setTimeout(resolve, 20))
  assert.equal(answer(outDir, a), null)
})

test('a new reader after a reload does not deliver a prompt the old one took', async () => {
  const s = stand()
  const [inDir, outDir] = folders()
  const a = mod.inboxReader(s.$, idle(), inDir, outDir)
  await a.start()
  const i = put(inDir, { id: id(), op: 'start', origin: 'human', text: 'x' })
  await a.tick()
  assert.equal(fs.existsSync(join(outDir, i + '.taken')), true)
  while (s.slept() < 5300) await new Promise((resolve) => setImmediate(resolve))
  await new Promise((resolve) => setTimeout(resolve, 20))
  assert.equal(answer(outDir, i), null)
  const b = mod.inboxReader(s.$, idle(), inDir, outDir)
  await b.start()
  await b.tick()
  assert.equal(s.calls.length, 1)
})

test('the taken marker goes when the answer is written', async () => {
  const s = stand()
  const [inDir, outDir] = folders()
  const r = mod.inboxReader(s.$, { ...idle(), status: 'busy' }, inDir, outDir)
  await r.start()
  const i = put(inDir, { id: id(), op: 'follow_up', origin: 'human', text: 'x' })
  await r.tick()
  assert.equal(answer(outDir, i).ok, true)
  assert.equal(fs.existsSync(join(outDir, i + '.taken')), false)
})

test('ready.json names the session and is rewritten when the id changes', async () => {
  const o = { session: 's1' }
  const s = stand(o)
  const [inDir, outDir] = folders()
  const r = mod.inboxReader(s.$, idle(), inDir, outDir)
  await r.start()
  const ready = () => JSON.parse(fs.readFileSync(join(outDir, 'ready.json'), 'utf8'))
  assert.deepEqual(ready(), { kind: 'claude', session: 's1', pid: 4242, started: START })
  o.session = 's2'
  await r.tick()
  assert.equal(ready().session, 's2')
})

for (const [name, other, opts, opens] of [
  ['another live pid with the same start text', 777, { live: new Set([4242, 777]) }, false],
  ['a dead pid', 777, {}, true],
  ['a pid that kill could not check', 777, { live: new Set([4242, 777]), killFails: true }, false],
]) {
  test('ready.json naming ' + name + (opens ? ' lets the reader open' : ' keeps it closed'), async () => {
    const s = stand(opts)
    const [inDir, outDir] = folders()
    fs.writeFileSync(join(outDir, 'ready.json'), JSON.stringify({ kind: 'claude', session: 'x', pid: other, started: START }))
    const r = mod.inboxReader(s.$, idle(), inDir, outDir)
    assert.equal(await r.start(), opens)
    assert.equal(r.isOpen(), opens)
  })
}

// register: handlers by event name
function registered(register = mod.register) {
  const h = {}
  register((name, a, b) => { assert.ok(!(name in h) || typeof a !== 'function', 'two hooks on ' + name); h[name] = typeof a === 'function' ? a : b; return { catch() {} } })
  const next = (e) => Promise.resolve(e)
  const fire = (name, $, e) => h[name]($, e, name === 'prompt.compose' ? async () => ({ sections: [] }) : next)
  return { h, fire }
}
const sections = async (fire, $) => (await fire('prompt.compose', $, {})).sections

test('forge mode: session.start makes nothing and runs nothing; the first prompt has the origin section (#827)', async () => {
  const s = stand({ env: { MUSTER_INBOX: '/x/in', MUSTER_OUTBOX: '/x/out' } })
  const { fire } = registered()
  await fire('session.start', s.$, {})
  assert.equal(fs.existsSync(s.data + '/inbox'), false)
  assert.deepEqual(s.runs, [])
  assert.deepEqual(await sections(fire, s.$), [mod.ORIGIN])
  assert.deepEqual(s.tools, [])
  assert.deepEqual(s.every.map(([ms]) => ms), [2000])
})

for (const name of ['HC_TERMINAL_ID', 'HERDR_ENV', 'ORCA_TERMINAL_HANDLE', 'TMUX', 'REX_BLOCK']) {
  test('forge mode registers the tool inside a multiplexer: ' + name, async () => {
    const s = stand({ env: { [name]: '1' } })
    const { fire } = registered()
    await fire('session.start', s.$, {})
    assert.deepEqual(s.tools.map((t) => t.name), ['forge_return_address'])
  })
}

test('forge mode opens when the folder appears, once; the section stays one and last', async () => {
  const s = stand()
  const { fire } = registered()
  await fire('session.start', s.$, {})
  fs.mkdirSync(s.data + '/inbox/4242/in', { recursive: true })
  fs.mkdirSync(s.data + '/inbox/4242/out')
  await s.every[0][1]()
  assert.ok(fs.existsSync(s.data + '/inbox/4242/out/ready.json'))
  const composed = await registered().h['prompt.compose'](s.$, {}, async () => ({ sections: [mod.ORIGIN, { id: 'other' }] }))
  assert.deepEqual(composed.sections.map((x) => x.id), ['other', 'forge:inbox-origin'])
  assert.equal(composed.sections.at(-1), mod.ORIGIN)
  await fire('session.start', s.$, {})
  assert.deepEqual(s.every.map(([ms]) => ms), [2000, 250])
})

for (const [name, opts, kept] of [
  ['removes a dead sibling', {}, false],
  ['keeps a live sibling', { live: new Set([4242, 999]) }, true],
  ['keeps a sibling kill could not check', { killFails: true }, true],
]) {
  test('the tool makes the folder and ' + name, async () => {
    const s = stand(opts)
    const { h, fire } = registered()
    await fire('session.start', s.$, {})
    fs.mkdirSync(s.data + '/inbox/999', { recursive: true })
    const done = await h['tool.run'](s.$, {}, (e) => e)
    const row = JSON.parse(done.result)
    assert.deepEqual(Object.keys(row).sort(), ['inbox', 'kind', 'pid', 'started'])
    assert.deepEqual(row, { kind: 'claude', inbox: s.data + '/inbox/4242', pid: 4242, started: START })
    for (const d of ['in', 'out']) assert.equal(fs.statSync(row.inbox + '/' + d).mode & 0o777, 0o700)
    assert.equal(fs.existsSync(s.data + '/inbox/999'), kept)
  })
}

test('the tool waits for an opening in progress and answers with the address', async () => {
  const s = stand()
  const { h, fire } = registered()
  await fire('session.start', s.$, {})
  fs.mkdirSync(s.data + '/inbox/4242/in', { recursive: true })
  fs.mkdirSync(s.data + '/inbox/4242/out')
  let release
  const gate = new Promise((resolve) => { release = resolve })
  const real = s.$.session.id
  s.$.session.id = async () => { await gate; return real() }
  const watching = s.every[0][1]()
  const tool = h['tool.run'](s.$, {}, (e) => e)
  await new Promise((resolve) => setTimeout(resolve, 20))
  release()
  await watching
  const done = await tool
  assert.equal(JSON.parse(done.result).pid, 4242)
})

test('engine mode opens on the two env folders, registers no tool and does not watch', async () => {
  const [inDir, outDir] = folders()
  const s = stand({ root: '/x/engine/muster/claude_inbox', env: { MUSTER_INBOX: inDir, MUSTER_OUTBOX: outDir, TMUX: '1' } })
  const { fire } = registered()
  await fire('session.start', s.$, {})
  assert.ok(fs.existsSync(outDir + '/ready.json'))
  assert.deepEqual(s.tools, [])
  assert.deepEqual(s.every.map(([ms]) => ms), [250])
})

test('engine mode with one folder unset opens nothing', async () => {
  const [inDir] = folders()
  const s = stand({ root: '/x/claude_inbox', env: { MUSTER_INBOX: inDir } })
  const { fire } = registered()
  await fire('session.start', s.$, {})
  assert.deepEqual(s.every, [])
})

test('events before the reader opens count', async () => {
  const [inDir, outDir] = folders()
  const s = stand({ root: '/x/claude_inbox', env: { MUSTER_INBOX: inDir, MUSTER_OUTBOX: outDir } })
  const { fire } = registered()
  await fire('turn.start', s.$, { turnId: 'A' })
  await fire('session.state', s.$, { status: 'busy' })
  await fire('session.start', s.$, {})
  const i = put(inDir, { id: id(), op: 'inspect' })
  await s.every[0][1]()
  assert.deepEqual(answer(outDir, i), { ok: true, session: 's1', state: 'busy', turn: 1, waiting: null })
})

for (const [reason, stays] of [['prompt_input_exit', false], ['logout', false], ['clear', true], ['resume', true], ['unload', true], ['other', true]]) {
  test('session.end ' + reason + (stays ? ' keeps' : ' removes') + ' the folder', async () => {
    const s = stand()
    const { h, fire } = registered()
    await fire('session.start', s.$, {})
    await h['tool.run'](s.$, {}, (e) => e)
    await fire('session.end', s.$, { reason })
    assert.equal(fs.existsSync(s.data + '/inbox/4242'), stays)
  })
}

test('the forge module calls the inbox on the events it hooks', async () => {
  const s = stand({ env: { HC_TERMINAL_ID: 't1' } })
  const { h } = registered(forge)
  let passed = 0
  await h['session.start'](s.$, {}, async (e) => { passed++; return e })
  assert.equal(passed, 1)
  assert.deepEqual(s.tools.map((t) => t.name), ['forge_return_address'])
  fs.mkdirSync(s.data + '/inbox/4242/in', { recursive: true })
  fs.mkdirSync(s.data + '/inbox/4242/out')
  await s.every[0][1]()
  const composed = await h['prompt.compose'](s.$, {}, async () => ({ sections: [] }))
  assert.deepEqual(composed.sections.map((x) => x.id), ['forge:inbox-origin'])
})

test('the forge copy is byte-equal to the engine source', () => {
  assert.ok(fs.readFileSync(join(ROOT, 'hooks/inbox.js')).equals(fs.readFileSync(join(ROOT, 'engine/muster/claude_inbox/hooks/inbox.js'))))
})

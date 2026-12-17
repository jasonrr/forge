import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const source = readFileSync(new URL('./show.mjs', import.meta.url), 'utf8').match(/function takeLock\(\) \{[\s\S]*?\n\}/)[0]
const run = (overrides) => {
  const calls = []
  const names = ['owner-99999999']
  const fs = {
    path: () => '/lock', join: (...v) => v.join('/'), process: { pid: 42, kill: () => { throw Object.assign(new Error('dead'), { code: 'ESRCH' }) } },
    Date: { now: (() => { let n = 0; return () => n += 6000 })() }, sleep: () => {},
    mkdirSync: () => { throw Object.assign(new Error('exists'), { code: 'EEXIST' }) },
    readdirSync: () => names, readFileSync: () => '99999999',
    put: () => {}, writeFileSync: () => {}, statSync: () => ({ mtimeMs: 0 }),
    rmSync: (p, o) => { calls.push([p, o]); if (o?.recursive) throw new Error('recursive deletion of contested lock') }, rmdirSync: () => { throw new Error('replacement lock is nonempty') },
    ...overrides,
  }
  const take = new Function(...Object.keys(fs), source + '; return takeLock')(...Object.values(fs))
  assert.throws(take)
  return calls
}
test('lock reclamation never recursively deletes a replacement owner', () => {
  const calls = run({})
  assert.ok(calls.some(([p]) => p === '/lock/owner-99999999'))
  assert.ok(calls.every(([, o]) => !o?.recursive))
})
test('owner write failure removes the fresh empty lock', () => {
  let removed = false
  run({ mkdirSync: () => {}, put: () => { throw new Error('disk full') }, writeFileSync: () => { throw new Error('disk full') }, rmdirSync: () => { removed = true } })
  assert.ok(removed)
})

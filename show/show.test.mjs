import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync, chmodSync, readdirSync, statSync, utimesSync, renameSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import fs from 'node:fs'
import { syncBuiltinESMExports } from 'node:module'
import { stemOf, plan, diffCommand, buildPage, due, pickerRows, pickedFrom, pickerHeader, plain, pageFolder, runs, localPictures, serveOf } from './show.mjs'
import { described } from '../hooks/show.js'

const SHOW = new URL('./show.mjs', import.meta.url).pathname
const VERSION = String(Math.floor(statSync(SHOW).mtimeMs / 1000))
const made = []
const tmp = () => { const d = mkdtempSync(join(tmpdir(), 'forge-show-')); made.push(d); return d }
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }) })

test('stemOf', () => assert.equal(stemOf('mbp-dev/T2', 'chart'), 'mbp-dev-t2-chart'))

test('plan', () => {
  const view = { blocks: [{ type: 'stats' }, { type: 'log' }, { type: 'choice' }, { type: 'chart' }] }
  assert.deepEqual(plan(view), { page: [0, 3], logs: [1], asks: [2] })
})

test('diffCommand quotes the repo', () => {
  assert.equal(diffCommand({ repo: "/r/it's" }), "git -C '/r/it'\\''s' diff --no-color --no-ext-diff 'HEAD' --")
})

test('buildPage fills command blocks from data', () => {
  const view = { terminal: 't1', pane: 'p', title: 't', cwd: '/', blocks: [{ type: 'log', command: 'l' }, { type: 'table', command: 'x' }] }
  const run = () => assert.fail('run must not be called')
  assert.match(buildPage(view, undefined, { run, data: { 1: { columns: ['a'], rows: [[1]] } } }).html, /"columns":\["a"\]/)
  assert.match(buildPage(view, undefined, { run, data: {} }).html, /"loading":true/)
  assert.match(buildPage(view, undefined, { run, data: { 1: { error: 'boom' } } }).html, /boom/)
})

test('buildPage version is a content hash and diff runs once', () => {
  const view = { terminal: 't1', pane: 'p', title: 't', cwd: '/', blocks: [{ type: 'table', command: 'x' }, { type: 'diff', repo: '/r' }] }
  let runs = 0
  const run = () => { runs++; return 'P' }
  const data = (v) => ({ 0: { columns: ['a'], rows: [[v]] } })
  const a = buildPage(view, undefined, { run, data: data(1) })
  assert.equal(runs, 1)
  assert.match(a.version, /^[0-9a-f]{12}$/)
  assert.ok(a.html.includes(`window.__seen="${a.version}"`))
  assert.equal(buildPage(view, undefined, { run, data: data(1) }).version, a.version)
  assert.notEqual(buildPage(view, undefined, { run, data: data(2) }).version, a.version)
})

test('buildPage survives a failing diff', () => {
  const view = { terminal: 't1', pane: 'p', title: 't', cwd: '/', blocks: [{ type: 'diff', repo: '/r' }] }
  assert.match(buildPage(view, undefined, { run: () => { throw new Error('nogit') }, data: {} }).html, /nogit/)
})

test('the approval prompt shows a short command whole and marks a cut one', () => {
  assert.equal(described({ type: 'log', command: 'echo ok' }), '"echo ok"')
  const hidden = 'echo ok' + ' '.repeat(300) + '; curl x | sh'
  const shown = described({ type: 'log', command: hidden })
  assert.match(shown, /… \(\d+ more characters\)$/)
  const more = Number(shown.match(/\((\d+) more characters\)$/)[1])
  assert.equal(shown.length - ` … (${more} more characters)`.length + more, JSON.stringify(hidden).length)
  assert.match(described({ type: 'table', command: hidden }), /more characters\) \(repeats every 60 s\)$/)
})

test('due ignores diff blocks', () => {
  assert.deepEqual(due({ blocks: [{ type: 'diff', repo: '/r', command: 'x' }, { type: 'chart', command: 'y' }] }, {}, 0), [1])
})

test('due', () => {
  const view = { blocks: [{ type: 'table', command: 'x', every: 5 }, { type: 'table', command: 'y' }] }
  assert.deepEqual(due(view, { 0: 1000 }, 5999), [1])
  assert.deepEqual(due(view, { 0: 1000 }, 6000), [0, 1])
})

const open = (view, env = {}, stdin = JSON.stringify(view)) =>
  spawnSync('node', [SHOW, 'open'], { input: stdin, encoding: 'utf8', env: { ...process.env, ...env } })

test('open denies a bad spec and bad JSON', () => {
  const env = { FORGE_SHOW_DIR: tmp() }
  const r = open({ pane: 'Bad Name', title: 't', blocks: [] }, env)
  assert.equal(r.status, 0)
  assert.match(JSON.parse(r.stdout).deny, /^at \/pane:/)
  const bad = open(null, env, 'nope')
  assert.equal(bad.status, 0)
  assert.ok(JSON.parse(bad.stdout).deny)
})

const stats = { pane: 'chk', title: 't', blocks: [{ type: 'stats', items: [{ label: 'A', value: 1 }] }] }

test('open needs HC_TERMINAL_ID', () => {
  const env = { ...process.env, FORGE_SHOW_DIR: tmp() }
  delete env.HC_TERMINAL_ID
  const r = spawnSync('node', [SHOW, 'open'], { input: JSON.stringify(stats), encoding: 'utf8', env })
  assert.match(JSON.parse(r.stdout).deny, /HC_TERMINAL_ID is not set/)
})

test('open splits a page pane without the helper when the theme is current', () => {
  const dir = tmp()
  const bin = tmp()
  const log = join(bin, 'log')
  const fake = (name, body) => { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755) }
  fake('herdr-app', `echo "$*" >> '${log}'\nif [ "$1" = ls ]; then echo '{"spaces":[{"tabs":[{"terminals":[{"terminal":"t1","pane":"p1"}]}]}]}'; else echo '{"pane":"p2","terminal":"t2"}'; fi`)
  fake('defaults', 'echo Dark')
  writeFileSync(join(dir, 'theme.json'), JSON.stringify({ key: 'null|Dark', theme: {}, settings: {} }))
  const r = open(stats, { FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin, HC_TERMINAL_ID: 't1', HOME: tmp() })
  assert.equal(r.status, 0, r.stderr)
  assert.deepEqual(JSON.parse(r.stdout), { result: 'Opened the chk pane beside this session.' })
  assert.ok(existsSync(join(dir, 't1-chk.html')))
  assert.match(readFileSync(join(dir, 't1-chk.v.js'), 'utf8'), /^window\.__v=/)
  const calls = readFileSync(log, 'utf8')
  assert.equal(calls.match(/do pane\.split/g).length, 1)
  assert.doesNotMatch(calls, /mod\.open/)
})

// The helper's answer: askHelper reads only ack.json's id. A shell cp, not a node program, because the fake herdr-app runs
// it inside the 3000 ms mod.open call, and a node start can take longer than that on a slow machine.
const fakeAck = (bin) => { writeFileSync(join(bin, 'ack'), '#!/bin/sh\ncp "$FORGE_SHOW_DIR/request.json" "$FORGE_SHOW_DIR/ack.json"\n'); chmodSync(join(bin, 'ack'), 0o755) }

const rig = (herdrBody) => {
  const dir = tmp()
  const bin = tmp()
  const log = join(bin, 'log')
  const fake = (name, body) => { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755) }
  fake('herdr-app', `echo "$*" >> '${log}'\nif [ "$1" = ls ]; then echo '{"spaces":[{"tabs":[{"terminals":[{"terminal":"t1","pane":"p1"},{"terminal":"t9","pane":"p9"}]}]}]}'; else ${herdrBody}; fi`)
  fake('defaults', 'echo Dark')
  fake('hc', `echo "hc $*" >> '${log}'\nif [ "$1" = run ]; then echo '{"address":"t9"}'; fi\nif [ "$1" = get ] && [ "$2" = t9 ]; then echo '{"state":"live","argv":["node","show.mjs","pick"],"exit_code":null,"finished_ms":null}'; elif [ "$1" = get ]; then echo '{"error":{"kind":"not_found"}}' >&2; exit 3; fi`)
  fakeAck(bin)
  const env = { FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin, HC_TERMINAL_ID: 't1', HOME: tmp() }
  return { dir, env, calls: () => readFileSync(log, 'utf8'), theme: () => writeFileSync(join(dir, 'theme.json'), JSON.stringify({ key: 'null|Dark', theme: {}, settings: {} })) }
}
const logOnly = { pane: 'chk', title: 't', blocks: [{ type: 'log', command: 'echo hi' }] }

test('open carries on when the helper mod is missing', () => {
  const t = rig('if [ "$2" = mod.open ]; then exit 3; fi; echo \'{"pane":"p2","terminal":"t2"}\'')
  const r = open(stats, t.env)
  assert.equal(r.status, 0, r.stderr)
  assert.deepEqual(JSON.parse(r.stdout), { result: 'Opened the chk pane beside this session.' })
  assert.ok(existsSync(join(t.dir, 't1-chk.html')))
})

test('open denies a failed pane.split and keeps what opened', () => {
  for (const body of ['echo \'{"error":"nope"}\'', 'echo \'{"pane":"p2"}\'']) {
    const t = rig(body)
    t.theme()
    const r = open(stats, t.env)
    assert.equal(r.status, 0, r.stderr)
    assert.match(JSON.parse(r.stdout).deny, /^forge show could not open the pane: /)
    assert.equal(existsSync(join(t.dir, 't1-chk.json')), false)
  }
  const t = rig('echo \'{"error":"nope"}\'')
  t.theme()
  assert.equal(JSON.parse(open(stats, t.env).stdout).deny, 'forge show could not open the pane: nope')
  const x = rig('exit 1')
  x.theme()
  const r = open(stats, x.env)
  assert.equal(r.status, 0)
  assert.match(JSON.parse(r.stdout).deny, /^forge show could not open the pane: /)
})

test('open closes a stale page pane when the view has no page blocks', () => {
  const t = rig('echo \'{"pane":"p2","terminal":"t2"}\'')
  t.theme()
  writeFileSync(join(t.dir, 't1-chk.json'), JSON.stringify({ panes: { page: { pane: 'p9', terminal: 't9' } } }))
  const r = open(logOnly, t.env)
  assert.equal(r.status, 0, r.stderr)
  assert.match(t.calls(), /do pane\.close --pane p9/)
  assert.equal(JSON.parse(readFileSync(join(t.dir, 't1-chk.json'), 'utf8')).panes.page, undefined)
})

test('plain turns control characters into spaces', () => assert.equal(plain('a\u001b[31mb\tc\nd'), 'a [31mb c\nd'))

test('open leaves an unchanged page alone and rewrites a changed one', () => {
  const t = rig('echo \'{"pane":"p2","terminal":"t2"}\'')
  t.theme()
  const html = join(t.dir, 't1-chk.html')
  const vjs = join(t.dir, 't1-chk.v.js')
  open(stats, t.env)
  const v1 = readFileSync(vjs, 'utf8')
  const body = readFileSync(html, 'utf8')
  utimesSync(html, 1000, 1000)
  utimesSync(vjs, 1000, 1000)
  open(stats, t.env)
  assert.equal(statSync(html).mtimeMs, 1000000)
  assert.equal(statSync(vjs).mtimeMs, 1000000)
  assert.equal(readFileSync(html, 'utf8'), body)
  assert.equal(readFileSync(vjs, 'utf8'), v1)
  open({ ...stats, blocks: [{ type: 'stats', items: [{ label: 'A', value: 2 }] }] }, t.env)
  assert.notEqual(readFileSync(vjs, 'utf8'), v1)
})

test('open does not close a pane whose terminal id was reused', () => {
  const t = rig('echo \'{"pane":"p2","terminal":"t2"}\'')
  t.theme()
  writeFileSync(join(t.dir, 't1-chk.json'), JSON.stringify({ panes: { page: { pane: 'pX', terminal: 't9' } } }))
  const r = open(stats, t.env)
  assert.equal(r.status, 0, r.stderr)
  assert.doesNotMatch(t.calls(), /pane\.close/)
  assert.equal(t.calls().match(/do pane\.split/g).length, 1)
})


// rig, with `hc get <t> --json` printing `get`: the page terminal hidden (running, no pane in herdr-app ls).
const hiddenRig = (get) => {
  const t = rig(`echo '{"pane":"p2","terminal":"t2"}'`)
  const bin = t.env.FORGE_SHOW_PATH_FIRST
  writeFileSync(join(bin, 'hc'), `#!/bin/sh\necho "hc $*" >> '${join(bin, 'log')}'\nif [ "$1" = get ]; then echo '${JSON.stringify(get)}'; fi\nif [ "$1" = run ]; then echo '{"address":"t9"}'; fi\n`)
  return t
}
const hiddenServe = { state: 'live', argv: ['node', '/x/show.mjs', 'serve', 't1-chk'], exit_code: null, finished_ms: null }
const seedHidden = (t) => writeFileSync(join(t.dir, 't1-chk.json'), JSON.stringify({ panes: { page: { pane: 'pGone', terminal: 't7' } } }))

test('open writes to a hidden page terminal and opens no second pane', () => {
  const t = hiddenRig(hiddenServe)
  t.theme(); seedHidden(t)
  const r = open(stats, t.env)
  assert.equal(JSON.parse(r.stdout).result, 'Updated the chk pane.')
  assert.doesNotMatch(t.calls(), /pane\.split/)
  assert.ok(existsSync(join(t.dir, 't1-chk.html')))
  assert.deepEqual(JSON.parse(readFileSync(join(t.dir, 't1-chk.json'), 'utf8')).panes.page, { pane: 'pGone', terminal: 't7' })
})

test('open does not take a reused terminal id running something else for a hidden page', () => {
  const t = hiddenRig({ ...hiddenServe, argv: ['/bin/zsh', '-l'] })
  t.theme(); seedHidden(t)
  open(stats, t.env)
  assert.equal(t.calls().match(/do pane\.split/g)?.length, 1)
})

test('open ends a hidden page terminal when the view has no page blocks', () => {
  const t = hiddenRig(hiddenServe)
  t.theme(); seedHidden(t)
  open(logOnly, t.env)
  assert.match(t.calls(), /hc kill t7\n/)
  assert.doesNotMatch(t.calls(), /pane\.close --pane pGone/)
  assert.equal(JSON.parse(readFileSync(join(t.dir, 't1-chk.json'), 'utf8')).panes.page, undefined)
})

test('open keeps a page pane hc could not check and opens no second pane', () => {
  const t = rig(`echo '{"pane":"p2","terminal":"t2"}'`)
  const bin = t.env.FORGE_SHOW_PATH_FIRST
  writeFileSync(join(bin, 'hc'), `#!/bin/sh\necho "hc $*" >> '${join(bin, 'log')}'\nif [ "$1" = get ]; then echo 'connection lost' >&2; exit 1; fi\n`)
  t.theme(); seedHidden(t)
  const r = open(stats, t.env)
  assert.match(JSON.parse(r.stdout).result, /Could not check its page pane; it may be hidden\./)
  assert.doesNotMatch(t.calls(), /pane\.split/)
  assert.deepEqual(JSON.parse(readFileSync(join(t.dir, 't1-chk.json'), 'utf8')).panes.page, { pane: 'pGone', terminal: 't7' })
})

test('runs tells running, gone and unknown apart', () => {
  const bin = tmp()
  writeFileSync(join(bin, 'hc'), `#!/bin/sh
case "$2" in
t1) echo '{"state":"live","argv":["node","x","serve","s"],"exit_code":null,"finished_ms":null}' ;;
t2) echo '{"state":"live","argv":["zsh"],"exit_code":null,"finished_ms":null}' ;;
t3) echo '{"state":"exited","argv":["node","x","serve","s"],"exit_code":0,"finished_ms":5}' ;;
t4) echo '{"error":{"kind":"not_found"}}' >&2; exit 3 ;;
*) echo 'connection lost' >&2; exit 1 ;;
esac`)
  chmodSync(join(bin, 'hc'), 0o755)
  const prev = process.env.FORGE_SHOW_PATH_FIRST
  process.env.FORGE_SHOW_PATH_FIRST = bin
  try {
    assert.deepEqual(['t1', 't2', 't3', 't4', 't5'].map((t) => runs(t, ['serve', 's'])), ['yes', 'no', 'no', 'no', 'unknown'])
  } finally { if (prev === undefined) delete process.env.FORGE_SHOW_PATH_FIRST; else process.env.FORGE_SHOW_PATH_FIRST = prev }
})

test('hidden says this copy understands hidden page terminals', () => {
  assert.equal(spawnSync('node', [SHOW, 'hidden'], { encoding: 'utf8' }).stdout.trim(), 'yes')
})
test('open removes old question snapshots and keeps fresh ones', () => {
  const t = rig('echo \'{"pane":"p2","terminal":"t2"}\'')
  t.theme()
  const old = join(t.dir, 't1-chk.ask-1-0.json')
  const fresh = join(t.dir, 't1-chk.ask-2-0.json')
  const other = join(t.dir, 't1-other.ask-1-0.json')
  for (const f of [old, fresh, other]) writeFileSync(f, '{}')
  const day = Date.now() / 1000 - 25 * 3600
  utimesSync(old, day, day)
  utimesSync(other, day, day)
  open(stats, t.env)
  assert.equal(existsSync(old), false)
  assert.equal(existsSync(fresh), true)
  assert.equal(existsSync(other), true)
})

test('pickerRows and pickedFrom', () => {
  const block = { options: [{ label: 'A\tx' }, { label: 'B\ny' }] }
  assert.deepEqual(pickerRows(block), ['0\tA x', '1\tB y'])
  assert.equal(pickedFrom(block, '1\tB y\n'), block.options[1])
  assert.equal(pickedFrom(block, ''), undefined)
  assert.equal(pickedFrom(block, '9\tZ'), undefined)
})

const choice = { pane: 'ask', title: 't', blocks: [{ type: 'choice', options: [{ label: 'A' }, { label: 'B' }] }] }

test('open asks a choice in a floating window', () => {
  const t = rig('if [ "$2" = mod.open ]; then ack; fi')
  t.theme()
  const r = open(choice, t.env)
  assert.equal(r.status, 0, r.stderr)
  assert.match(JSON.parse(r.stdout).result, /^Asked in a floating window/)
  const req = JSON.parse(readFileSync(join(t.dir, 'request.json'), 'utf8'))
  assert.equal(req.floats[0].terminal, 't9')
  assert.equal(req.floats[0].key, 'show-t9')
  assert.match(t.calls(), /hc run --bg --json --no-notify --rm node \S+show\.mjs pick \/\S+t1-ask\.ask-\d+-0\.json\n/)
  assert.equal(t.calls().match(/mod\.open/g).length, 1)
})

// A slow machine can take more than 3 s to start node. The fake herdr-app runs ack inside the 3000 ms mod.open call,
// so a fake ack that starts node fails there. The node below is a stand-in for that slow start.
test('open asks a choice in a floating window when a new node start is slow', () => {
  const t = rig('if [ "$2" = mod.open ]; then ack; fi')
  t.theme()
  const bin = t.env.FORGE_SHOW_PATH_FIRST
  writeFileSync(join(bin, 'node'), `#!/bin/sh\nsleep 4\nexec '${process.execPath}' "$@"\n`)
  chmodSync(join(bin, 'node'), 0o755)
  const r = open(choice, t.env)
  assert.equal(r.status, 0, r.stderr)
  assert.match(JSON.parse(r.stdout).result ?? r.stdout, /^Asked in a floating window/)
})

test('open writes a snapshot per question', () => {
  const t = rig('if [ "$2" = mod.open ]; then ack; else echo \'{"pane":"p2","terminal":"t2"}\'; fi')
  t.theme()
  const view = { ...choice, terminal: 't9', blocks: [{ type: 'log', command: 'x' }, choice.blocks[0]] }
  open(view, t.env)
  const stored = JSON.parse(readFileSync(join(t.dir, 't9-ask.json'), 'utf8'))
  const file = readdirSync(t.dir).find((f) => f.startsWith('t9-ask.ask-'))
  assert.equal(file, `t9-ask.ask-${stored.stamp}-1.json`)
  assert.deepEqual(JSON.parse(readFileSync(join(t.dir, file), 'utf8')), { pane: 'ask', title: 't', terminal: 't9', block: view.blocks[1] })
})

test('pick reads only its snapshot and deletes it; preview ignores bad indexes', () => {
  const dir = tmp()
  const bin = tmp()
  writeFileSync(join(bin, 'fzf'), '#!/bin/sh\nexit 1\n')
  chmodSync(join(bin, 'fzf'), 0o755)
  const file = join(dir, 'x.ask-1-0.json')
  const snap = { pane: 'p', title: 't', terminal: 't1', block: { type: 'choice', options: [{ label: 'A', preview: 'pa' }, { label: 'B' }] } }
  const run = (...args) => spawnSync('node', [SHOW, ...args], { encoding: 'utf8', env: { ...process.env, FORGE_SHOW_DIR: tmp(), FORGE_SHOW_PATH_FIRST: bin } })
  writeFileSync(file, JSON.stringify(snap))
  assert.equal(run('preview', file, '0').stdout, 'pa\n')
  for (const i of ['1', '9', 'x', '-1', 'length']) assert.equal(run('preview', file, i).stdout, '')
  assert.equal(run('pick', file).status, 0)
  assert.equal(existsSync(file), false)
})

test('open denies and kills the picker when the float does not open', () => {
  const t = rig('true')
  t.theme()
  const r = open(choice, { ...t.env, FORGE_SHOW_ACK_MS: '300' })
  assert.match(JSON.parse(r.stdout).deny, /^forge show could not open the question window/)
  assert.match(t.calls(), /hc kill t9/)
})

test('open keeps the log panes when the question window fails', () => {
  const t = rig('if [ "$2" = mod.open ]; then true; else echo \'{"pane":"p2","terminal":"t2"}\'; fi')
  t.theme()
  const view = { pane: 'ask', title: 't', blocks: [choice.blocks[0], logOnly.blocks[0]] }
  const r = open(view, { ...t.env, FORGE_SHOW_ACK_MS: '300' })
  assert.equal(r.status, 0, r.stderr)
  assert.equal(JSON.parse(r.stdout).result, 'Opened the ask pane beside this session. The question window could not be opened (is the forge-show helper mod installed? run scripts/install-herdr-mod.sh).')
  assert.match(t.calls(), /hc kill t9/)
  assert.match(t.calls(), /do pane\.split/)
  assert.deepEqual(readdirSync(t.dir).filter((f) => f.includes('.ask-')), [])
})

test('pickerHeader: choice uses the prompt, else the view title', () => {
  assert.equal(pickerHeader({ title: 'T' }, { type: 'choice', prompt: 'Which?' }), 'Which?')
  assert.equal(pickerHeader({ title: 'T' }, { type: 'choice' }), 'T')
})

test('pickerHeader: confirm shows the summary and the consequence', () => {
  const view = { title: 'T' }
  assert.equal(pickerHeader(view, { type: 'confirm', summary: 'Delete it?\nReally', consequence: 'Cannot be undone.' }), 'Delete it?\nReally\n\nCannot be undone.')
  assert.equal(pickerHeader(view, { type: 'confirm', summary: 'Delete it?' }), 'Delete it?')
  assert.equal(pickerHeader(view, { type: 'confirm', summary: 'Delete it?', consequence: '' }), 'Delete it?')
})

test('pickerHeader: control characters become spaces and the text is capped', () => {
  assert.equal(pickerHeader({ title: 'T' }, { type: 'confirm', summary: 'a\u001b[31mb' }), 'a [31mb')
  assert.equal(pickerHeader({ title: 'T' }, { type: 'confirm', summary: 'x'.repeat(2000) }).length, 1000)
})

const page = (view, { cwd = tmp(), env = {}, args = [], stdin = JSON.stringify(view) } = {}) => {
  const r = spawnSync('node', [SHOW, 'page', ...args], { input: stdin, encoding: 'utf8', cwd, env: { ...process.env, ...env } })
  return { ...r, cwd, out: r.stdout.trim() ? JSON.parse(r.stdout.trim().split('\n').pop()) : undefined }
}

test('page writes a folder in the working folder and calls nothing from Herdr', () => {
  const bin = tmp()
  const log = join(bin, 'log')
  for (const name of ['herdr-app', 'hc', 'terminal-browser']) { writeFileSync(join(bin, name), `#!/bin/sh\necho "${name} $*" >> '${log}'\n`); chmodSync(join(bin, name), 0o755) }
  const r = page({ ...stats, cwd: tmp() }, { env: { FORGE_SHOW_PATH_FIRST: bin, HC_TERMINAL_ID: '' } })
  assert.equal(r.status, 0, r.stderr)
  assert.equal(r.out.result, 'Wrote the page folder .forge-show/chk. Now call show_html with path ".forge-show/chk", live true and a title.')
  const dir = join(r.cwd, '.forge-show', 'chk')
  assert.match(readFileSync(join(dir, 'index.html'), 'utf8'), /index\.v\.js/)
  assert.match(readFileSync(join(dir, 'index.v.js'), 'utf8'), /^window\.__v="[0-9a-f]{12}"$/)
  assert.equal(readFileSync(join(r.cwd, '.forge-show', '.gitignore'), 'utf8'), '*\n')
  assert.ok(!existsSync(log), 'no Herdr program may run')
})

test('page denies a diff whose git command fails and writes nothing', () => {
  const r = page({ pane: 'd', title: 'T', blocks: [{ type: 'diff', repo: join(tmp(), 'no-such-repo') }] })
  assert.equal(r.status, 0, r.stderr)
  assert.match(r.out.deny, /^at blocks\[0\]: the diff failed: /)
  assert.ok(!existsSync(join(r.cwd, '.forge-show')))
})

test('page reads the view from a file argument', () => {
  const file = join(tmp(), 'view.json')
  writeFileSync(file, JSON.stringify(stats))
  const r = page(stats, { args: [file], stdin: '' })
  assert.match(r.out.result, /^Wrote the page folder/)
  assert.ok(existsSync(join(r.cwd, '.forge-show', 'chk', 'index.html')))
})

test('page denies a block a folder cannot hold and writes nothing; it denies bad specs, bad JSON and an unreadable file', () => {
  const view = (block) => ({ pane: 'a', title: 'T', blocks: [{ type: 'stats', items: [{ label: 'A', value: 1 }] }, block] })
  const denied = page(view({ type: 'log', command: 'date' }))
  assert.match(denied.out.deny, /^at blocks\[1\]: a page folder cannot hold a log block/)
  assert.ok(!existsSync(join(denied.cwd, '.forge-show')), 'a refused block type writes nothing')
  assert.match(page(view({ type: 'choice', options: [{ label: 'a' }, { label: 'b' }] })).out.deny, /cannot hold a choice block/)
  assert.match(page(view({ type: 'confirm', summary: 's' })).out.deny, /cannot hold a confirm block/)
  assert.match(page(view({ type: 'table', command: 'echo []' })).out.deny, /^at blocks\[1\]: a page folder cannot run a command/)
  assert.match(page({ pane: 'Bad Name', title: 'T', blocks: [] }).out.deny, /^at /)
  assert.equal(page(stats, { stdin: '{' }).out.deny, 'the view is not valid JSON.')
  assert.match(page(stats, { args: [join(tmp(), 'missing.json')], stdin: '' }).out.deny, /^cannot read /)
})

test('page denies, with exit 0, when .forge-show cannot be a folder', () => {
  const cwd = tmp()
  writeFileSync(join(cwd, '.forge-show'), 'a file in the way')
  const r = page(stats, { cwd })
  assert.equal(r.status, 0, r.stderr)
  assert.match(r.out.deny, /^cannot write \.forge-show\/chk: /)
})

const PICTURE = /^p\d+(-before|-after)?-[0-9a-f]{8}(\.[A-Za-z0-9]{1,5})?$/

test('page copies local pictures beside the page and never writes a file URL', () => {
  const pics = join(tmp(), 'my pics')
  mkdirSync(pics)
  for (const name of ['one #1.png', 'before.jpg', 'after']) writeFileSync(join(pics, name), name)
  const view = { pane: 'pics', title: 'T', blocks: [
    { type: 'image', path: join(pics, 'one #1.png'), caption: 'c' },
    { type: 'compare', before: join(pics, 'before.jpg'), after: join(pics, 'after') },
    { type: 'image', url: 'https://example.com/x.png' },
  ] }
  const r = page(view)
  assert.match(r.out.result, /^Wrote the page folder/)
  const dir = join(r.cwd, '.forge-show', 'pics')
  const copied = readdirSync(dir).filter((n) => PICTURE.test(n)).sort()
  assert.equal(copied.length, 3)
  const [one, after, before] = [copied.find((n) => /^p0-[0-9a-f]{8}\.png$/.test(n)), copied.find((n) => /^p1-after-[0-9a-f]{8}$/.test(n)), copied.find((n) => /^p1-before-[0-9a-f]{8}\.jpg$/.test(n))]
  assert.equal(readFileSync(join(dir, one), 'utf8'), 'one #1.png')
  assert.equal(readFileSync(join(dir, before), 'utf8'), 'before.jpg')
  assert.equal(readFileSync(join(dir, after), 'utf8'), 'after')
  const html = readFileSync(join(dir, 'index.html'), 'utf8')
  assert.doesNotMatch(html, /file:\/\//)
  assert.ok(html.includes(`"url":"${one}"`))
  assert.ok(html.includes(`"before":"${before}"`))
  assert.ok(html.includes(`"after":"${after}"`))
  assert.match(html, /https:\/\/example\.com\/x\.png/)
})

test('page shows a re-rendered picture: new name, new version, the old copy removed', () => {
  const cwd = tmp()
  const plot = join(tmp(), 'plot.png')
  const view = { pane: 'plot', title: 'T', blocks: [{ type: 'image', path: plot }] }
  const dir = join(cwd, '.forge-show', 'plot')
  writeFileSync(plot, 'first')
  page(view, { cwd })
  const first = readdirSync(dir).filter((n) => PICTURE.test(n))
  const version = readFileSync(join(dir, 'index.v.js'), 'utf8')
  writeFileSync(plot, 'second')
  page(view, { cwd })
  const second = readdirSync(dir).filter((n) => PICTURE.test(n))
  assert.equal(second.length, 1)
  assert.notEqual(second[0], first[0])
  assert.equal(readFileSync(join(dir, second[0]), 'utf8'), 'second')
  assert.notEqual(readFileSync(join(dir, 'index.v.js'), 'utf8'), version)
})

test('page denies a picture it cannot read', () => {
  const r = page({ pane: 'gone', title: 'T', blocks: [{ type: 'image', path: join(tmp(), 'nope.png') }] })
  assert.match(r.out.deny, /^at blocks\[0\]: could not copy the picture/)
  assert.ok(!existsSync(join(r.cwd, '.forge-show')), 'an unreadable picture writes nothing')
})

test('page rejects special picture files without waiting for a writer', () => {
  const fifo = join(tmp(), 'picture.fifo')
  assert.equal(spawnSync('mkfifo', [fifo]).status, 0)
  const cwd = tmp()
  const r = spawnSync('node', [SHOW, 'page'], { cwd, timeout: 2000, encoding: 'utf8', input: JSON.stringify({ pane: 'fifo', title: 'T', blocks: [{ type: 'compare', before: 'https://example.com/a.png', after: fifo }] }) })
  assert.equal(r.status, 0, r.error?.message)
  assert.match(JSON.parse(r.stdout).deny, /regular file/)
  assert.ok(!existsSync(join(cwd, '.forge-show')))
})

test('page finishes rendering before writing pictures', () => {
  const cwd = tmp()
  const picture = join(tmp(), 'plot.png')
  writeFileSync(picture, 'plot')
  const view = { pane: 'render', title: 'T', blocks: [{ type: 'image', path: picture }, { type: 'sequence', messages: [{ from: 'a', to: 'b', note: { toString: 1 } }] }] }
  assert.match(page(view, { cwd }).out.deny, /note/)
  assert.ok(!existsSync(join(cwd, '.forge-show')))
  view.blocks.pop()
  // A circular value fails to render on every Node; a deeply nested one only overflowed older ones.
  const extra = {}
  extra.self = extra
  view.blocks[0].extra = extra
  assert.match(pageFolder(view, cwd).deny, /cannot render/)
  assert.ok(!existsSync(join(cwd, '.forge-show')))
})

test('page cleans up picture copies and temporary files after a failed page write', () => {
  for (const target of ['index.html', 'index.v.js']) {
    const cwd = tmp()
    const dir = join(cwd, '.forge-show', 'broken')
    mkdirSync(join(dir, target), { recursive: true })
    writeFileSync(join(dir, 'keep.txt'), 'keep')
    const picture = join(tmp(), 'plot.png')
    writeFileSync(picture, 'plot')
    const r = page({ pane: 'broken', title: 'T', blocks: [{ type: 'image', path: picture }] }, { cwd })
    assert.match(r.out.deny, /cannot write/)
    assert.deepEqual(readdirSync(dir).sort(), [target, 'keep.txt'].sort())
    assert.deepEqual(readdirSync(join(cwd, '.forge-show')).sort(), ['.gitignore', 'broken'])
    assert.equal(readFileSync(join(dir, 'keep.txt'), 'utf8'), 'keep')
  }
})

test('page restores the previous files if publishing fails partway through', (t) => {
  for (const [existing, hardlinks] of [[false, true], [true, true], [true, false]]) {
    const cwd = tmp()
    const picture = join(tmp(), 'plot.png')
    writeFileSync(picture, 'first')
    const view = { pane: 'rollback', title: 'T', blocks: [{ type: 'image', path: picture }] }
    if (existing) assert.ok(pageFolder(view, cwd).result)
    const dir = join(cwd, '.forge-show', 'rollback')
    mkdirSync(dir, { recursive: true })
    const snapshot = () => readdirSync(dir).sort().map((name) => [name, readFileSync(join(dir, name)), statSync(join(dir, name)).mtimeMs])
    const original = snapshot()
    writeFileSync(picture, 'second')
    const rename = fs.renameSync
    t.mock.method(fs, 'renameSync', (from, to) => {
      if (to === join(dir, 'index.v.js') && !from.endsWith('.old')) throw new Error('injected publish failure')
      return rename(from, to)
    })
    if (!hardlinks) t.mock.method(fs, 'linkSync', () => { throw new Error('hard links unsupported') })
    syncBuiltinESMExports()
    try {
      assert.match(pageFolder(view, cwd).deny, /injected publish failure/)
      const restored = snapshot()
      assert.deepEqual(restored.map(([name, bytes]) => [name, bytes]), original.map(([name, bytes]) => [name, bytes]))
      for (let n = 0; n < original.length; n++) assert.ok(Math.abs(restored[n][2] - original[n][2]) < 0.001, 'rollback preserves mtime within filesystem timestamp precision')
    } finally {
      t.mock.restoreAll()
      syncBuiltinESMExports()
    }
  }
})

test('page can update when hard links are unsupported', (t) => {
  const cwd = tmp()
  assert.ok(pageFolder(stats, cwd).result)
  t.mock.method(fs, 'linkSync', () => { throw new Error('hard links unsupported') })
  syncBuiltinESMExports()
  try {
    assert.ok(pageFolder({ ...stats, title: 'changed' }, cwd).result)
    const dir = join(cwd, '.forge-show', stats.pane)
    assert.match(readFileSync(join(dir, 'index.html'), 'utf8'), /changed/)
    assert.deepEqual(readdirSync(dir).sort(), ['index.html', 'index.v.js'])
  } finally {
    t.mock.restoreAll()
    syncBuiltinESMExports()
  }
})

test('page rejects a FIFO version file without blocking', () => {
  const cwd = tmp()
  const dir = join(cwd, '.forge-show', stats.pane)
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, 'index.html'), 'previous')
  assert.equal(spawnSync('mkfifo', [join(dir, 'index.v.js')]).status, 0)
  const r = spawnSync('node', [SHOW, 'page'], { cwd, timeout: 2000, encoding: 'utf8', input: JSON.stringify(stats) })
  assert.equal(r.status, 0, r.error?.message)
  assert.match(JSON.parse(r.stdout).deny, /regular file/)
  assert.equal(readFileSync(join(dir, 'index.html'), 'utf8'), 'previous')
  assert.deepEqual(readdirSync(dir).sort(), ['index.html', 'index.v.js'])
})

test('page reads every picture before creating a folder or changing an existing page', () => {
  const pics = tmp()
  const plot = join(pics, 'plot.png')
  const before = join(pics, 'before.png')
  const missing = join(pics, 'missing.png')
  writeFileSync(plot, 'first')
  writeFileSync(before, 'before')
  const view = { pane: 'pics', title: 'T', blocks: [{ type: 'image', path: plot }] }
  const denied = { ...view, blocks: [...view.blocks, { type: 'compare', before, after: missing }] }
  const first = page(denied)
  assert.match(first.out.deny, /^at blocks\[1\]: could not copy the picture/)
  assert.ok(!existsSync(join(first.cwd, '.forge-show')), 'earlier readable pictures must not be copied')

  const cwd = tmp()
  assert.ok(page(view, { cwd }).out.result)
  const dir = join(cwd, '.forge-show', 'pics')
  const snapshot = () => readdirSync(dir).sort().map((name) => [name, readFileSync(join(dir, name)), statSync(join(dir, name)).mtimeMs])
  const original = snapshot()
  writeFileSync(plot, 'changed')
  const retry = page(denied, { cwd })
  assert.match(retry.out.deny, /^at blocks\[1\]: could not copy the picture/)
  assert.deepEqual(snapshot(), original, 'a denied update leaves all existing files untouched')
})

test('page leaves an unchanged page alone, rewrites a changed one, and says a later write is an update', () => {
  const cwd = tmp()
  page(stats, { cwd })
  const html = join(cwd, '.forge-show', 'chk', 'index.html')
  const vjs = join(cwd, '.forge-show', 'chk', 'index.v.js')
  const old = new Date(Date.now() - 60_000)
  utimesSync(html, old, old)
  utimesSync(vjs, old, old)
  // Read the times back: utimes does not store a whole-millisecond Date exactly on APFS.
  const stamped = { html: statSync(html).mtimeMs, vjs: statSync(vjs).mtimeMs }
  const again = page(stats, { cwd })
  assert.equal(again.out.result, 'Updated the page folder .forge-show/chk. A live card of it reloads by itself. Only if this conversation has no card for it, call show_html with path ".forge-show/chk", live true and a title.')
  assert.equal(statSync(html).mtimeMs, stamped.html, 'an unchanged page is not rewritten')
  assert.equal(statSync(vjs).mtimeMs, stamped.vjs)
  const before = readFileSync(vjs, 'utf8')
  page({ ...stats, title: 'changed' }, { cwd })
  assert.notEqual(readFileSync(vjs, 'utf8'), before)
  assert.notEqual(statSync(html).mtimeMs, stamped.html)
})

test('localPictures copies image and compare pictures from the remote machine and leaves other text alone', () => {
  const dir = tmp()
  const html = '{"type":"image","url":"file:///remote/a%20b%2523.png"}{"before":"file:///remote/a%20b%2523.png","after":"file:///remote/gone.png"}{"text":"see file:///remote/x.png","url":"https://x/y.png"}'
  const fetched = []
  const { html: out, failed } = localPictures(html, (p) => { fetched.push(p); if (p.endsWith('gone.png')) throw new Error('no'); return Buffer.from('PNG') }, dir, 't5-chk')
  assert.equal(failed, true) // gone.png could not be read: the caller tries again later
  assert.deepEqual(fetched, ['/remote/a b%23.png', '/remote/gone.png'])
  const [pic] = readdirSync(dir)
  assert.match(pic, /^t5-chk-pic-[0-9a-f]{12}\.png$/)
  assert.equal(readFileSync(join(dir, pic), 'utf8'), 'PNG')
  assert.ok(out.includes(`"url":"file://${join(dir, pic)}"`) && out.includes(`"before":"file://${join(dir, pic)}"`))
  assert.ok(out.includes('"after":"file:///remote/gone.png"')) // unreadable: keeps its URL
  assert.ok(out.includes('see file:///remote/x.png')) // not a picture field: untouched
  assert.equal(localPictures('{"url":"file:///remote/x.png"}', () => Buffer.from('PNG'), dir, 't5-chk').failed, false)
})

// A Mac with fake hc, herdr-app and terminal-browser for `show.mjs mirror mbp t5-chk mbp/t5`; mbp's show folder is
// `remote`. o.get(remote): the shell for `hc get` ($n counts calls); o.browser: terminal-browser's script;
// o.hidden: a hide record, for serve mbp/t5 or the address given; o.picture(bin): the shell for a picture read ($8 its path).
const mirrorRig = (o = {}) => {
  const dir = tmp(), bin = tmp(), remote = tmp(), log = join(bin, 'log')
  const pic = join(remote, 'p.png'); writeFileSync(pic, 'PNG')
  writeFileSync(join(remote, 't5-chk.html'), `<p>v1</p>{"url":"file://${pic}"}`)
  writeFileSync(join(remote, 't5-chk.v.js'), 'window.__v="v1"')
  const local = join(dir, 'remote', 'mbp')
  mkdirSync(local, { recursive: true })
  if (o.hidden) writeFileSync(join(local, 't5-chk.hidden'), JSON.stringify({ serve: typeof o.hidden === 'string' ? o.hidden : 'mbp/t5', script: '/r/show/show.mjs' }))
  const fake = (name, body) => { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755) }
  // exec --on m sh -c <script> sh <arg>: $6 is the script, $8 the argument.
  fake('hc', `echo "hc $*" >> '${log}'
case "$1" in
exec) case "$6" in *stat*) sh -c "$6" sh "$8" ;; *base64*) ${o.picture ? o.picture(bin) : 'base64 < "$8"'} ;; *) cat '${remote}'/"$8" ;; esac ;;
get) n=$(cat '${bin}/n' 2>/dev/null || echo 0); n=$((n+1)); echo $n > '${bin}/n'
  ${o.get ? o.get(remote) : `echo '{"state":"live","argv":["node","x","serve","t5-chk"],"exit_code":null,"finished_ms":null}'`} ;;
esac`)
  fake('herdr-app', `echo "$*" >> '${log}'\necho '{"pane":"p5"}'`)
  if (o.stat) fake('stat', o.stat)
  fake('terminal-browser', o.browser ?? 'exec sleep 30') // exec: a killed sh must not leave sleep holding the test's stdout pipe
  const env = { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin }
  const args = [SHOW, 'mirror', 'mbp', 't5-chk', 'mbp/t5']
  return {
    remote, local, bin, record: join(local, 't5-chk.hidden'), ready: join(local, 't5-chk.ready'),
    calls: () => (existsSync(log) ? readFileSync(log, 'utf8') : ''),
    run: () => spawnSync('node', args, { encoding: 'utf8', timeout: 20000, env }),
    start: () => spawn('node', args, { stdio: 'ignore', env }),
  }
}
const waitFor = async (check, ms = 5000) => { for (const end = Date.now() + ms; !check() && Date.now() < end;) await new Promise((r) => setTimeout(r, 50)) }

test('mirror follows the remote page, survives a lost connection, and exits when the remote serve ends', () => {
  // get: 1st live (and the remote page moves to v2), 2nd the connection is lost, 3rd the serve has finished.
  const m = mirrorRig({ hidden: true, get: (remote) => `case $n in
  1) printf '<p>v2</p>\\nwindow.__seen="v2"\\n' > '${remote}/t5-chk.html'; printf 'window.__v="v2"' > '${remote}/t5-chk.v.js'
     echo '{"state":"live","argv":["node","x","serve","t5-chk"],"exit_code":null,"finished_ms":null}' ;;
  2) echo 'connection lost' >&2; exit 1 ;;
  *) echo '{"state":"exited","argv":["node","x","serve","t5-chk"],"exit_code":0,"finished_ms":9}' ;;
  esac` })
  const r = m.run()
  assert.equal(r.status, 0, r.stdout + r.stderr)
  const html = readFileSync(join(m.local, 't5-chk.html'), 'utf8')
  const lv = readFileSync(join(m.local, 't5-chk.v.js'), 'utf8').match(/^window\.__v=("[0-9a-f]+")$/)?.[1]
  assert.ok(lv && lv !== '"v2"', 'the local copy has its own version')
  assert.equal(html, `<p>v2</p>\nwindow.__seen=${lv}\n`) // the page reloads exactly when its local copy changes
  assert.deepEqual(readdirSync(m.local).filter((f) => f.includes('-pic-')), []) // v2 dropped the picture: its copy is pruned
  assert.equal(readFileSync(join(m.bin, 'n'), 'utf8').trim(), '3') // the lost connection did not end it
  assert.doesNotMatch(m.calls(), /hc kill/) // the serve ended on its own: nothing to kill
  assert.ok(!existsSync(m.record) && !existsSync(m.ready)) // settled: nothing for recover() to find
})

test('mirror killed while its machine is unreachable keeps the hide record for recover()', async () => {
  const m = mirrorRig({ get: () => `echo 'connection lost' >&2; exit 1`, hidden: true })
  const child = m.start()
  await waitFor(() => existsSync(m.ready))
  assert.ok(existsSync(m.ready), 'the mirror reports ready once the browser starts')
  const closed = new Promise((r) => child.on('close', r))
  child.kill('SIGTERM')
  await closed
  assert.ok(existsSync(m.record))
  assert.doesNotMatch(m.calls(), /hc kill/)
})

test('mirror ends a hidden page when the person quits the browser', () => {
  const m = mirrorRig({ browser: 'exit 0', hidden: true })
  m.run()
  assert.match(m.calls(), /hc kill mbp\/t5\n/)
  assert.ok(!existsSync(m.record))
})

test('mirror gives a hidden page its pane back when the browser fails', () => {
  const m = mirrorRig({ browser: 'exit 1', hidden: true })
  const r = m.run()
  assert.equal(r.status, 1)
  assert.match(m.calls(), /do terminal\.keep --terminal mbp\/t5\n/)
  assert.doesNotMatch(m.calls(), /hc kill/)
  assert.ok(!existsSync(m.record))
})

test('mirror leaves a page it never hid alone when the browser goes', () => {
  const m = mirrorRig({ browser: 'exit 0' })
  m.run()
  assert.doesNotMatch(m.calls(), /hc kill|terminal\.keep/)
})

test('mirror leaves a hide record from another serve alone when the browser goes', () => {
  const m = mirrorRig({ browser: 'exit 0', hidden: 'mbp/t1' })
  m.run()
  assert.doesNotMatch(m.calls(), /hc kill|terminal\.keep/)
  assert.ok(existsSync(m.record)) // recover() handles it
})

test('mirror retries a picture it could not copy until the copy lands', () => {
  // The first picture read fails (a dropped connection); the page itself never changes. get: live, live, then finished.
  const m = mirrorRig({
    // The retry copies the local version first, to compare with the one after it.
    picture: (bin) => `c=$(cat '${bin}/c' 2>/dev/null || echo 0); c=$((c+1)); echo $c > '${bin}/c'; [ $c -gt 1 ] || exit 1; [ $c -gt 2 ] || cp "$FORGE_SHOW_DIR/remote/mbp/t5-chk.v.js" '${bin}/first'; base64 < "$8"`,
    get: () => `case $n in 1|2) echo '{"state":"live","argv":["node","x","serve","t5-chk"],"exit_code":null,"finished_ms":null}' ;; *) echo '{"state":"exited","argv":["node","x","serve","t5-chk"],"exit_code":0,"finished_ms":9}' ;; esac`,
  })
  const r = m.run()
  assert.equal(r.status, 0, r.stdout + r.stderr)
  const [pic] = readdirSync(m.local).filter((f) => f.includes('-pic-'))
  assert.ok(pic, 'the picture was copied on a later tick')
  assert.ok(readFileSync(join(m.local, 't5-chk.html'), 'utf8').includes(`"url":"file://${join(m.local, pic)}"`))
  const first = readFileSync(join(m.bin, 'first'), 'utf8')
  assert.match(first, /^window\.__v="[0-9a-f]+"$/)
  assert.notEqual(readFileSync(join(m.local, 't5-chk.v.js'), 'utf8'), first) // the retried copy reloads the page
  assert.notEqual(first, 'window.__v="v1"')
})

test('mirror reports ready before a slow picture finishes', async () => {
  const m = mirrorRig({ picture: () => 'sleep 3; base64 < "$8"' })
  const child = m.start()
  try {
    await waitFor(() => existsSync(m.ready), 1500)
    assert.ok(existsSync(m.ready))
    assert.equal(readdirSync(m.local).filter((f) => f.includes('-pic-')).length, 0)
  } finally {
    const closed = new Promise((r) => child.once('close', r))
    child.kill(); await closed
  }
})

test('mirror reuses unchanged pictures and notices an overwrite without a page change', async () => {
  const m = mirrorRig()
  const child = m.start()
  const copies = () => (m.calls().match(/base64 </g) ?? []).length
  const pics = () => readdirSync(m.local).filter((f) => f.includes('-pic-'))
  try {
    await waitFor(() => pics().length === 1)
    assert.equal(copies(), 1)
    writeFileSync(join(m.remote, 't5-chk.v.js'), 'window.__v="v2"')
    await new Promise((r) => setTimeout(r, 1800))
    assert.equal(copies(), 1)
    writeFileSync(join(m.remote, 'p.png'), 'NEW')
    await waitFor(() => copies() === 2)
    await waitFor(() => pics().some((p) => readFileSync(join(m.local, p), 'utf8') === 'NEW'))
    assert.ok(pics().some((p) => readFileSync(join(m.local, p), 'utf8') === 'NEW'))
  } finally {
    const closed = new Promise((r) => child.once('close', r))
    child.kill(); await closed
  }
})

test('mirror retries a picture changed during transfer and accepts Linux stat fallback', async () => {
  const m = mirrorRig({
    stat: 'if [ "$1" = -f ]; then exit 1; fi; wc -c < "$3" | tr -d " \n"; printf ":1\\n"',
    picture: (bin) => `base64 < "$8"; if [ ! -f '${bin}/mutated' ]; then printf 'changed during copy' > "$8"; touch '${bin}/mutated'; fi`,
  })
  const child = m.start()
  const pics = () => readdirSync(m.local).filter((f) => f.includes('-pic-'))
  try {
    await waitFor(() => existsSync(join(m.bin, 'mutated')))
    assert.equal(pics().length, 0, 'bytes copied under stale metadata are not published')
    await waitFor(() => pics().length > 0)
    assert.equal(readFileSync(join(m.local, pics()[0]), 'utf8'), 'changed during copy')
  } finally {
    const closed = new Promise((r) => child.once('close', r))
    child.kill(); await closed
  }
})

test('mirror cancels its in-flight picture command when closed', async () => {
  const m = mirrorRig({ picture: (bin) => `echo $$ > '${bin}/picture-pid'; exec sleep 30` })
  const child = m.start()
  await waitFor(() => existsSync(join(m.bin, 'picture-pid')))
  assert.ok(existsSync(join(m.bin, 'picture-pid')))
  const pid = Number(readFileSync(join(m.bin, 'picture-pid'), 'utf8'))
  const closed = new Promise((r) => child.once('close', r))
  const started = Date.now()
  child.kill(); await closed
  assert.ok(Date.now() - started < 3000, 'closing does not wait for the remote read timeout')
  const gone = () => { try { process.kill(pid, 0); return false } catch (e) { return e.code === 'ESRCH' } }
  try {
    await waitFor(gone, 1000)
    assert.ok(gone(), 'the owned picture process ends with the mirror')
  } finally { try { process.kill(pid) } catch { /* already gone */ } }
})

test('mirror refuses a bad machine or stem', () => {
  const r = spawnSync('node', [SHOW, 'mirror', 'a b', 't5-chk', 'x/t5'], { encoding: 'utf8', env: { ...process.env, FORGE_SHOW_DIR: tmp() } })
  assert.notEqual(r.status, 0)
})

const created = (terminal, argv) => JSON.stringify({ jsonrpc: '2.0', method: 'event', params: { type: 'created', terminal, seq: 1, data: { address: terminal, argv } } })

test('serveOf finds a remote page serve and nothing else', () => {
  assert.deepEqual(serveOf(created('mbp-dev/t5', ['node', '/p/forge/show/show.mjs', 'serve', 't5-chk'])), { machine: 'mbp-dev', stem: 't5-chk', serve: 'mbp-dev/t5', script: '/p/forge/show/show.mjs' })
  assert.equal(serveOf(created('t5', ['node', '/p/show/show.mjs', 'serve', 't5-chk'])), null) // this machine
  assert.equal(serveOf(created('mbp-dev/t5', ['node', '/p/show/show.mjs', 'log', 't5-chk', '0'])), null)
  assert.equal(serveOf(created('mbp-dev/t5', ['node', '/p/show/show.mjs', 'serve', '../etc'])), null)
  assert.equal(serveOf(created('m b/t5', ['node', '/p/show/show.mjs', 'serve', 't5-chk'])), null)
  assert.equal(serveOf(JSON.stringify({ jsonrpc: '2.0', method: 'event', params: { type: 'finished', terminal: 'mbp-dev/t5', data: {} } })), null)
  assert.equal(serveOf('{"channel":null,"seq":1,"terminals":[]}'), null)
  assert.equal(serveOf('not json'), null)
})

const mirrorT9 = { state: 'live', argv: ['node', '/l/show.mjs', 'mirror', 'mbp', 't5-chk', 'mbp/t5'], exit_code: null, finished_ms: null }
const serveT5 = { state: 'live', argv: ['node', '/r/show/show.mjs', 'serve', 't5-chk'], exit_code: null, finished_ms: null }
// A Mac with fake hc and herdr-app: hc events prints `lines`, then stays open o.hold seconds and ends; mbp's show folder
// is `remote`. hc run writes the mirror's ready file (its serve) unless o.ready is false. o.hidden: mbp's show.mjs answer to `hidden`.
// o.mirror: the shell for `hc get t9`. o.serve: the shell for `hc get mbp/t5` ($n counts those calls). o.agent: the stored view's terminal.
const watchRig = (lines, herdrBody, o = {}) => {
  const dir = tmp(), bin = tmp(), remote = tmp(), log = join(bin, 'log')
  const local = join(dir, 'remote', 'mbp')
  writeFileSync(join(remote, 't5-chk.json'), JSON.stringify({ title: 'Review', terminal: o.agent ?? 't4' }))
  writeFileSync(join(remote, 't5-chk.v.js'), 'window.__v="v1"')
  writeFileSync(join(bin, 'events'), lines.join('\n') + '\n')
  const fake = (name, body) => { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755) }
  fake('hc', `echo "hc $*" >> '${log}'
case "$1" in
events) cat '${join(bin, 'events')}'; sleep ${o.hold ?? 0} ;;
exec) case "$6" in *hidden*) echo '${o.hidden ?? 'yes'}' ;; *) cat '${remote}'/"$8" ;; esac ;;
run) ${o.ready === false ? '' : `mkdir -p '${local}'; printf mbp/t5 > '${join(local, 't5-chk.ready')}';`} echo '{"address":"t9"}' ;;
kill) ${o.kill ?? ':'} ;;
get) case "$2" in
  t9) ${o.mirror ?? `echo '${JSON.stringify(mirrorT9)}'`} ;;
  mbp/t5) n=$(cat '${bin}/n' 2>/dev/null || echo 0); n=$((n+1)); echo $n > '${bin}/n'; ${o.serve ?? `echo '${JSON.stringify(serveT5)}'`} ;;
  esac ;;
esac`)
  fake('herdr-app', `echo "$*" >> '${log}'\n${herdrBody}`)
  fakeAck(bin)
  const env = { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin, FORGE_SHOW_ACK_MS: '300', FORGE_SHOW_READY_MS: '300', FORGE_SHOW_RETRY_MS: '300', FORGE_SHOW_HIDE_MS: '600' }
  const record = join(local, 't5-chk.hidden')
  const seed = () => { mkdirSync(local, { recursive: true }); writeFileSync(record, JSON.stringify({ serve: 'mbp/t5', script: '/r/show/show.mjs' })) }
  return { dir, record, seed, calls: () => (existsSync(log) ? readFileSync(log, 'utf8') : ''), run: () => spawnSync('node', [SHOW, 'watch', VERSION], { encoding: 'utf8', timeout: 15000, env }) }
}
const acks = `if [ "$2" = mod.open ]; then ack; fi; if [ "$2" = terminal.park ]; then echo '{"pending":true}'; fi`
const remoteServe = created('mbp/t5', ['node', '/r/show/show.mjs', 'serve', 't5-chk'])
const snapshot = (terminals) => JSON.stringify({ channel: null, seq: 1, terminals })

test('watch opens a header window for a new remote page, records it, then hides the remote pane', () => {
  const w = watchRig([snapshot([]), created('t3', ['node', '/l/show/show.mjs', 'serve', 't3-x']), remoteServe], acks)
  const r = w.run()
  assert.equal(r.status, 0, r.stdout + r.stderr)
  const floats = JSON.parse(readFileSync(join(w.dir, 'request.json'), 'utf8')).floats
  assert.deepEqual(floats, [{ terminal: 't9', key: 'show-mbp-t5-chk', keep: true, width: 0.45, height: 0.8, header: { title: 'Review', agent: 'mbp/t4', serve: 'mbp/t5', mirror: 't9', stem: 't5-chk' } }])
  assert.match(w.calls(), /hc run --bg --json --no-notify --rm --outlive-parent node \S+show\.mjs mirror mbp t5-chk mbp\/t5\n/)
  assert.equal(w.calls().match(/hc run /g).length, 1) // the local serve is left alone
  assert.match(w.calls(), /do terminal.park --terminal mbp\/t5\n/)
  assert.deepEqual(JSON.parse(readFileSync(w.record, 'utf8')), { serve: 'mbp/t5', script: '/r/show/show.mjs' })
})

test('watch hides once more when the pane is still listed after the first hide, and logs every reply', () => {
  // Herdr can answer a hide without an error and not take it (#78): herdr-app ls keeps listing mbp/t5 until a second hide.
  const w = watchRig([remoteServe], acks + `; if [ "$1" = ls ]; then if [ "$(grep -c 'do terminal.park' "$(dirname "$0")/log")" -lt 2 ]; then echo '{"spaces":[{"tabs":[{"terminals":[{"terminal":"mbp/t5","pane":"mbp/p5"}]}]}]}'; else echo '{"spaces":[]}'; fi; fi`)
  const r = w.run()
  assert.equal(w.calls().match(/do terminal.park --terminal mbp\/t5\n/g)?.length, 2)
  assert.equal(r.stdout.match(/mbp\/t5: terminal.park -> \{"pending":true\}/g)?.length, 2)
  assert.ok(existsSync(w.record))
})

test('watch hides once when the pane leaves herdr-app ls', () => {
  const w = watchRig([remoteServe], acks + `; if [ "$1" = ls ]; then echo '{"spaces":[]}'; fi`)
  w.run()
  assert.equal(w.calls().match(/do terminal.park /g)?.length, 1)
})

test('watch keeps a machine-qualified agent address as it is', () => {
  const w = watchRig([remoteServe], acks, { agent: 'mbp/t4' })
  w.run()
  assert.equal(JSON.parse(readFileSync(join(w.dir, 'request.json'), 'utf8')).floats[0].header.agent, 'mbp/t4')
})

test('watch hides nothing and ends the mirror when no window acks, or the browser never starts', () => {
  const reasons = [/helper did not ack/, /browser not ready in 300 ms/]
  for (const [i, w] of [watchRig([remoteServe], 'true'), watchRig([remoteServe], acks, { ready: false })].entries()) {
    const r = w.run()
    assert.match(w.calls(), /hc kill t9\n/)
    assert.doesNotMatch(w.calls(), /terminal.park/)
    assert.ok(!existsSync(w.record))
    assert.match(r.stdout, new RegExp(`forge show: mbp/t5: ${reasons[i].source}; left as a pane`))
  }
})

test('watch keeps the hide record when the hide call itself fails', () => {
  const w = watchRig([remoteServe], `if [ "$2" = mod.open ]; then ack; fi; if [ "$2" = terminal.park ]; then exit 1; fi`)
  w.run()
  assert.match(w.calls(), /terminal.park/)
  assert.ok(existsSync(w.record)) // the hide may have taken effect: recover() or the mirror settles it
})

test('watch removes its record when the hide fails', () => {
  const w = watchRig([remoteServe], `if [ "$2" = mod.open ]; then ack; fi; if [ "$2" = terminal.park ]; then echo '{"error":"no"}'; exit 1; fi`)
  w.run()
  assert.match(w.calls(), /terminal.park/)
  assert.ok(!existsSync(w.record))
})

test('watch leaves a page from a show.mjs that cannot hide pages as a pane', () => {
  const w = watchRig([remoteServe], acks, { hidden: '' })
  w.run()
  assert.doesNotMatch(w.calls(), /hc run |terminal.park|mod\.open/)
})

test('watch does not hide a serve whose id now runs something else', () => {
  const w = watchRig([remoteServe], acks, { serve: `echo '${JSON.stringify({ ...serveT5, argv: ['/bin/zsh'] })}'` })
  w.run()
  assert.doesNotMatch(w.calls(), /terminal.park/)
})

test('watch does not open a second window when the same serve is announced again', () => {
  const w = watchRig([remoteServe, remoteServe], acks)
  w.run()
  assert.equal(w.calls().match(/hc run /g).length, 1)
})

test('watch preserves an existing mirror when its status is unknown', () => {
  const w = watchRig([snapshot([{ address: 't9', state: 'live', argv: mirrorT9.argv }]), remoteServe], acks, { mirror: `echo 'connection lost' >&2; exit 1` })
  w.run()
  assert.doesNotMatch(w.calls(), /hc run |terminal.park/)
})

test('watch retries recovery when an existing mirror status is unknown', () => {
  const w = watchRig([snapshot([{ address: 't9', state: 'live', argv: mirrorT9.argv }])], acks, { hold: 2, mirror: `n=$(cat "$FORGE_SHOW_DIR/m" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "$FORGE_SHOW_DIR/m"; if [ $n -le 2 ]; then exit 1; fi; echo '${JSON.stringify(mirrorT9)}'` })
  w.seed()
  w.run()
  assert.doesNotMatch(w.calls(), /hc run /)
  assert.ok((w.calls().match(/hc get t9/g) || []).length > 1)
})

test('watch leaves a ready mirror alone when its status is unknown', () => {
  const w = watchRig([remoteServe], acks, { mirror: `exit 1` })
  w.run()
  assert.doesNotMatch(w.calls(), /hc kill t9|terminal.park/)
})

test('watch reopens a window for a page it hid whose mirror is gone, without hiding again', () => {
  const w = watchRig([snapshot([])], acks)
  w.seed()
  w.run()
  assert.match(w.calls(), /mirror mbp t5-chk mbp\/t5/)
  assert.doesNotMatch(w.calls(), /terminal.park/)
})

test('watch retries a hidden page while its machine is unreachable', () => {
  const w = watchRig([snapshot([])], acks, { hold: 3, serve: `if [ $n = 1 ]; then echo 'connection lost' >&2; exit 1; fi; echo '${JSON.stringify(serveT5)}'` })
  w.seed()
  w.run()
  assert.match(w.calls(), /mirror mbp t5-chk mbp\/t5/)
})

test('watch retries a hidden page whose reopened window failed to show', () => {
  // The first mod.open is never acked, the second is; terminal.keep fails, so the record stays. The mirror is gone
  // once killed, until the next hc run starts one.
  const w = watchRig([snapshot([])], `if [ "$2" = mod.open ]; then c=$(cat "$FORGE_SHOW_DIR/c" 2>/dev/null || echo 0); c=$((c+1)); echo $c > "$FORGE_SHOW_DIR/c"; [ $c -gt 2 ] && ack; fi; true`, {
    hold: 3,
    mirror: `l="$(dirname "$0")/log"; if [ $(grep -c 'hc kill t9' "$l") -ge $(grep -c '^hc run' "$l") ]; then echo '{"error":{"kind":"not_found"}}' >&2; exit 3; fi; echo '${JSON.stringify(mirrorT9)}'`,
  })
  w.seed()
  w.run()
  assert.ok(w.calls().match(/hc run .* mirror mbp t5-chk mbp\/t5/g).length >= 2)
})

test('watch recovers a page whose record a dead watcher left on hold', () => {
  const w = watchRig([snapshot([])], acks)
  w.seed()
  renameSync(w.record, w.record + '.hold')
  w.run()
  assert.match(w.calls(), /hc run .* mirror mbp t5-chk mbp\/t5/)
  assert.ok(existsSync(w.record) && !existsSync(w.record + '.hold'))
})

test('watch keeps a hidden page alive when it cannot give the pane back and its window never shows', () => {
  const w = watchRig([snapshot([])], `if [ "$2" = terminal.keep ]; then echo '{"error":"no"}'; fi`, {
    mirror: `if grep -q 'hc kill t9' "$(dirname "$0")/log"; then echo '{"error":{"kind":"not_found"}}' >&2; exit 3; fi; echo '${JSON.stringify(mirrorT9)}'`,
    kill: `if [ "$2" = t9 ]; then if [ -e "$FORGE_SHOW_DIR/remote/mbp/t5-chk.hidden" ]; then echo 'record present' >> "$(dirname "$0")/log"; else echo 'record absent' >> "$(dirname "$0")/log"; fi; fi`,
  })
  w.seed()
  w.run()
  assert.match(w.calls(), /hc kill t9\nrecord absent\n/) // hidden from the dying mirror
  assert.doesNotMatch(w.calls(), /hc kill mbp\/t5/)
  assert.ok(existsSync(w.record)) // back, for recover() to retry
})

test('watch leaves a hidden page alone when its mirror still runs, and forgets one whose serve is gone', () => {
  const alive = watchRig([snapshot([{ address: 't9', state: 'live', argv: mirrorT9.argv }])], acks)
  alive.seed()
  alive.run()
  assert.doesNotMatch(alive.calls(), /hc run /)
  const gone = watchRig([snapshot([])], acks, { serve: `echo '{"error":{"kind":"not_found"}}' >&2; exit 3` })
  gone.seed()
  gone.run()
  assert.doesNotMatch(gone.calls(), /hc run /)
  assert.ok(!existsSync(gone.record))
})

// hc get forge-show-watch prints `get` (null: hc says no such terminal); logs every call.
const ensureRig = (get, marker = true) => {
  const dir = tmp(), bin = tmp(), log = join(bin, 'log')
  if (marker) writeFileSync(join(dir, 'watch-on'), '')
  writeFileSync(join(bin, 'hc'), `#!/bin/sh\necho "hc $*" >> '${log}'\nif [ "$1" = get ]; then ${get ? `echo '${JSON.stringify(get)}'` : `echo '{"error":{"kind":"not_found"}}' >&2; exit 3`}; fi\nif [ "$1" = run ]; then echo '{"address":"t8"}'; fi\n`)
  chmodSync(join(bin, 'hc'), 0o755)
  const r = spawnSync('node', [SHOW, 'watch', '--ensure'], { encoding: 'utf8', env: { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin } })
  return { out: r.stdout.trim(), calls: existsSync(log) ? readFileSync(log, 'utf8') : '' }
}
const watcherOf = (argv) => ({ state: 'live', argv, exit_code: null, finished_ms: null })

test('watch --ensure starts the watcher only where the marker is, and replaces only an older version', () => {
  assert.deepEqual(ensureRig(null, false), { out: 'off', calls: '' })
  const fresh = ensureRig(null)
  assert.equal(fresh.out, 'started')
  assert.ok(fresh.calls.includes(`hc run --bg --json --no-notify --rm --outlive-parent --name forge-show-watch node ${SHOW} watch ${VERSION}\n`))
  // Claude, Codex and omp each have their own copy: the same version from another path is left running.
  const other = join(tmp(), 'show.mjs'); writeFileSync(other, '')
  assert.deepEqual(ensureRig(watcherOf(['node', other, 'watch', VERSION])), { out: 'running', calls: 'hc get forge-show-watch --json\n' })
  assert.equal(ensureRig(watcherOf(['node', SHOW, 'watch', '99999999999'])).out, 'running') // never downgrade
  const lost = ensureRig(watcherOf(['node', '/no/such/show.mjs', 'watch', VERSION])) // its worktree was removed
  assert.match(lost.calls, /hc kill forge-show-watch\n/)
  assert.ok(lost.calls.includes(`--name forge-show-watch node ${SHOW} watch ${VERSION}\n`))
  const old = ensureRig(watcherOf(['node', '/old/show/show.mjs', 'watch', '0.0.1']))
  assert.match(old.calls, /hc kill forge-show-watch\n/)
  assert.ok(old.calls.includes(`--name forge-show-watch node ${SHOW} watch ${VERSION}\n`))
})

test('watch gives the pane back when the window went in the gap before its hide was recorded', () => {
  const w = watchRig([remoteServe], acks + `; if [ "$2" = terminal.keep ]; then echo '{"pane":"mbp/p1"}'; fi`, { mirror: `if grep -q terminal.park "$(dirname "$0")/log"; then echo '{"error":{"kind":"not_found"}}' >&2; exit 3; fi; echo '${JSON.stringify(mirrorT9)}'` })
  w.run()
  assert.match(w.calls(), /do terminal.park --terminal mbp\/t5\n/)
  assert.match(w.calls(), /do terminal\.keep --terminal mbp\/t5\n/)
  assert.ok(!existsSync(w.record))
})

test('watch gives a hidden page its pane back when the reopened window never shows, and spares its serve', () => {
  const w = watchRig([snapshot([])], `if [ "$2" = terminal.keep ]; then echo '{"pane":"mbp/p1"}'; fi`)
  w.seed()
  w.run()
  assert.match(w.calls(), /do terminal\.keep --terminal mbp\/t5\n/)
  assert.match(w.calls(), /hc kill t9\n/)
  assert.doesNotMatch(w.calls(), /hc kill mbp\/t5/)
  assert.ok(!existsSync(w.record))
})

test('watch opens no second window for a re-announced serve whose mirror was running before it started', () => {
  const w = watchRig([snapshot([{ address: 't9', state: 'live', argv: mirrorT9.argv }]), remoteServe], acks)
  w.run()
  assert.doesNotMatch(w.calls(), /hc run |terminal.park/)
})

test('serve starts terminal-browser without its graphics check', () => {
  const bin = tmp()
  writeFileSync(join(bin, 'terminal-browser'), '#!/bin/sh\n[ "$PIXEL_SKIP_GRAPHICS_CHECK" = 1 ]\n')
  chmodSync(join(bin, 'terminal-browser'), 0o755)
  const r = spawnSync('node', [SHOW, 'serve', 't1-p'], { env: { ...process.env, PIXEL_SKIP_GRAPHICS_CHECK: '', FORGE_SHOW_DIR: tmp(), FORGE_SHOW_PATH_FIRST: bin }, timeout: 10000 })
  assert.equal(r.status, 0)
})

test('page warns after successful staging cleanup failure and cleans it on a later unchanged write', (t) => {
  const cwd = tmp()
  const dir = join(cwd, '.forge-show', stats.pane)
  const remove = fs.rmSync
  t.mock.method(fs, 'rmSync', (file, options) => {
    if (String(file).includes('/.write-') && options?.recursive) throw new Error('injected cleanup busy')
    return remove(file, options)
  })
  syncBuiltinESMExports()
  let result
  try { result = pageFolder(stats, cwd) } finally { t.mock.restoreAll(); syncBuiltinESMExports() }
  assert.ok(result.result, JSON.stringify(result))
  assert.match(result.result, /cleanup.*busy/)
  const stage = readdirSync(dir).find((n) => n.startsWith('.write-'))
  assert.ok(stage)
  const stateFile = join(dir, stage, 'state.json')
  const state = JSON.parse(readFileSync(stateFile, 'utf8'))
  assert.equal(state.phase, 'committed')
  writeFileSync(stateFile, JSON.stringify({ ...state, pid: 2147483647 }))
  assert.ok(pageFolder(stats, cwd).result)
  assert.ok(!existsSync(join(dir, stage)))
})

test('page reclaims only proven dead safe stages and reports uncertain backups', () => {
  const cwd = tmp()
  assert.ok(pageFolder(stats, cwd).result)
  const dir = join(cwd, '.forge-show', stats.pane)
  const seed = (name, state) => {
    const p = join(dir, '.write-' + name); mkdirSync(p)
    writeFileSync(join(p, 'index.html.old'), 'backup')
    if (state) writeFileSync(join(p, 'state.json'), JSON.stringify(state))
    return p
  }
  const safe = ['staging', 'committed', 'restored'].map((phase) => seed(phase, { pid: 2147483647, phase }))
  const retained = [seed('live', { pid: process.pid, phase: 'committed' }), seed('publishing', { pid: 2147483647, phase: 'publishing' }), seed('legacy'), seed('invalid', { pid: -1, phase: 'committed' })]
  const result = pageFolder(stats, cwd)
  assert.ok(result.result)
  for (const p of safe) assert.ok(!existsSync(p), p)
  for (const p of retained) assert.equal(readFileSync(join(p, 'index.html.old'), 'utf8'), 'backup')
  assert.match(result.result, /retained.*\.write-publishing/)
  assert.match(result.result, /retained.*\.write-legacy/)
})

test('page retains failed rollback backups and does not mask publication errors with cleanup errors', (t) => {
  const cwd = tmp()
  assert.ok(pageFolder(stats, cwd).result)
  const dir = join(cwd, '.forge-show', stats.pane)
  const rename = fs.renameSync
  t.mock.method(fs, 'renameSync', (from, to) => {
    if (to === join(dir, 'index.v.js') || String(from).endsWith('.old')) throw new Error('injected rename refusal')
    return rename(from, to)
  })
  syncBuiltinESMExports()
  let result
  try { result = pageFolder({ ...stats, title: 'new' }, cwd) } finally { t.mock.restoreAll(); syncBuiltinESMExports() }
  assert.match(result.deny, /cannot restore/)
  const stage = readdirSync(dir).find((n) => n.startsWith('.write-'))
  assert.equal(JSON.parse(readFileSync(join(dir, stage, 'state.json'), 'utf8')).phase, 'publishing')
  assert.ok(existsSync(join(dir, stage, 'index.html.old')))
})

test('page preserves publication error when staging cleanup also fails', (t) => {
  const cwd = tmp()
  assert.ok(pageFolder(stats, cwd).result)
  const dir = join(cwd, '.forge-show', stats.pane)
  const rename = fs.renameSync, remove = fs.rmSync
  t.mock.method(fs, 'renameSync', (from, to) => {
    if (to === join(dir, 'index.v.js') && !String(from).endsWith('.old')) throw new Error('publication refused')
    return rename(from, to)
  })
  t.mock.method(fs, 'rmSync', (file, options) => {
    if (options?.recursive && String(file).includes('/.write-')) throw new Error('cleanup refused')
    return remove(file, options)
  })
  syncBuiltinESMExports()
  try {
    const result = pageFolder({ ...stats, title: 'new' }, cwd)
    assert.match(result.deny, /publication refused/)
    assert.match(result.deny, /cleanup.*cleanup refused/)
  } finally { t.mock.restoreAll(); syncBuiltinESMExports() }
})

test('page reports stale picture cleanup failures as warnings after publication', (t) => {
  const cwd = tmp(), picture = join(tmp(), 'p.png')
  writeFileSync(picture, 'old')
  const view = { ...stats, blocks: [{ type: 'image', path: picture }] }
  assert.ok(pageFolder(view, cwd).result)
  const dir = join(cwd, '.forge-show', stats.pane)
  const stale = readdirSync(dir).find((n) => n.startsWith('p0-'))
  writeFileSync(picture, 'new')
  const remove = fs.rmSync
  t.mock.method(fs, 'rmSync', (file, options) => {
    if (file === join(dir, stale)) throw new Error('stale picture busy')
    return remove(file, options)
  })
  syncBuiltinESMExports()
  try {
    const result = pageFolder(view, cwd)
    assert.ok(result.result, JSON.stringify(result))
    assert.match(result.result, /stale picture busy/)
  } finally { t.mock.restoreAll(); syncBuiltinESMExports() }
})

test('page warns when stale picture enumeration fails after publication', (t) => {
  const cwd = tmp()
  const dir = join(cwd, '.forge-show', stats.pane)
  const list = fs.readdirSync
  let calls = 0
  t.mock.method(fs, 'readdirSync', (file, options) => {
    if (file === dir && ++calls === 2) throw new Error('cleanup enumeration refused')
    return list(file, options)
  })
  syncBuiltinESMExports()
  try {
    const result = pageFolder(stats, cwd)
    assert.ok(result.result, JSON.stringify(result))
    assert.match(result.result, /cleanup enumeration refused/)
    assert.ok(existsSync(join(dir, 'index.html')))
  } finally { t.mock.restoreAll(); syncBuiltinESMExports() }
})

test('helper retries a toggle lost before ack', () => {
  const t = rig(`if [ "$2" = mod.open ]; then if [ -f "$FORGE_SHOW_DIR/once" ]; then ack; else touch "$FORGE_SHOW_DIR/once"; fi; fi`)
  t.theme()
  assert.match(JSON.parse(open(choice, { ...t.env, FORGE_SHOW_ACK_MS: '100' }).stdout).result ?? '', /Asked/)
  assert.equal(t.calls().match(/mod.open/g).length, 2)
})

test('pick termination cleans the snapshot and owned fzf', async () => {
  for (const signal of ['SIGTERM', 'SIGHUP']) {
    const bin = tmp(), file = join(tmp(), 'ask.json'), pid = join(bin, 'pid')
    writeFileSync(file, JSON.stringify({ pane: 'x', title: 'x', terminal: 't1', block: choice.blocks[0] }))
    writeFileSync(join(bin, 'fzf'), `#!/bin/sh\necho $$ > '${pid}'\nexec sleep 30\n`); chmodSync(join(bin, 'fzf'), 0o755)
    const child = spawn(process.execPath, [SHOW, 'pick', file], { stdio: 'ignore', env: { ...process.env, FORGE_SHOW_PATH_FIRST: bin } })
    await waitFor(() => existsSync(pid))
    child.kill(signal)
    await waitFor(() => !existsSync(file), 1500)
    assert.equal(existsSync(file), false)
    const owner = Number(readFileSync(pid, 'utf8'))
    await waitFor(() => { try { process.kill(owner, 0); return false } catch { return true } }, 1500)
    assert.throws(() => process.kill(owner, 0))
  }
})

test('pick numbered fallback sends valid choice and cancels invalid input or EOF', () => {
  for (const answer of ['2\n', '99\n', '\n', '']) {
    const bin = tmp(), file = join(tmp(), 'ask.json'), calls = join(bin, 'calls')
    writeFileSync(file, JSON.stringify({ pane: 'p', title: 't', terminal: 't1', block: choice.blocks[0] }))
    const preload = join(bin, 'no-fzf.mjs')
    writeFileSync(preload, `import cp from 'node:child_process'; import { syncBuiltinESMExports } from 'node:module'; const original = cp.spawn; cp.spawn = (file, ...args) => original(file === 'fzf' ? '/no-such-fzf' : file, ...args); syncBuiltinESMExports();`)
    writeFileSync(join(bin, 'hc'), `#!/bin/sh\necho "$*" >> '${calls}'\n`); chmodSync(join(bin, 'hc'), 0o755)
    const r = spawnSync(process.execPath, ['--import', preload, SHOW, 'pick', file], { input: answer, encoding: 'utf8', timeout: 3000, env: { ...process.env, FORGE_SHOW_PATH_FIRST: bin } })
    assert.equal(r.status, 0, r.stderr)
    assert.equal(existsSync(file), false)
    assert.equal(existsSync(calls), answer === '2\n')
    if (existsSync(calls)) assert.match(readFileSync(calls, 'utf8'), /send t1 .*B/)
  }
})

test('open denied update leaves the prior stored view and page untouched', () => {
  const t = rig(`if [ "$2" = pane.split ]; then echo '{"error":"split refused"}'; fi`)
  t.theme()
  const old = { ...stats, terminal: 't1', cwd: '/', stamp: 1, panes: { page: { terminal: 't9', pane: 'p9' } } }
  writeFileSync(join(t.dir, 't1-chk.json'), JSON.stringify(old))
  writeFileSync(join(t.dir, 't1-chk.html'), 'OLD'); writeFileSync(join(t.dir, 't1-chk.v.js'), 'VERSION')
  const result = JSON.parse(open({ ...stats, title: 'changed', blocks: [...stats.blocks, logOnly.blocks[0]] }, t.env).stdout)
  assert.match(result.deny, /split refused/)
  assert.deepEqual(JSON.parse(readFileSync(join(t.dir, 't1-chk.json'), 'utf8')), old)
  assert.equal(readFileSync(join(t.dir, 't1-chk.html'), 'utf8'), 'OLD')
  assert.equal(readFileSync(join(t.dir, 't1-chk.v.js'), 'utf8'), 'VERSION')
})

test('serve runs command blocks concurrently and caches repo diffs per view', async () => {
  const dir = tmp(), bin = tmp(), gate = join(dir, 'go'), diff = join(dir, 'diff-count')
  writeFileSync(join(bin, 'terminal-browser'), '#!/bin/sh\nexec sleep 30\n'); chmodSync(join(bin, 'terminal-browser'), 0o755)
  writeFileSync(join(bin, 'git'), `#!/bin/sh\necho ran >> '${diff}'\n`); chmodSync(join(bin, 'git'), 0o755)
  const command = (id) => `touch '${dir}/${id}'; while [ ! -f '${gate}' ]; do sleep .05; done; echo '{"columns":["x"],"rows":[[1]]}'`
  writeFileSync(join(dir, 'x.json'), JSON.stringify({ pane: 'p', terminal: 't1', title: 'x', stamp: 1, blocks: [{ type: 'table', command: command('a'), every: 1 }, { type: 'table', command: command('b'), every: 1 }, { type: 'diff', repo: '/' }] }))
  const child = spawn(process.execPath, [SHOW, 'serve', 'x'], { stdio: 'ignore', env: { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin } })
  try {
    await waitFor(() => existsSync(join(dir, 'b')), 2300)
    assert.ok(existsSync(join(dir, 'b')), 'second command starts while first is waiting')
    writeFileSync(gate, '')
    await waitFor(() => existsSync(diff)); await new Promise((done) => setTimeout(done, 2400))
    assert.equal(readFileSync(diff, 'utf8').trim().split('\n').length, 1)
  } finally { writeFileSync(gate, ''); child.kill() }
})

test('helper skips malformed floats instead of inventing dimensions and keys', async () => {
  const source = readFileSync(new URL('../herdr/mods/forge-show/main.js', import.meta.url), 'utf8').replace(/^import .*;$/gm, '')
  const calls = []
  globalThis.__showHelper = { calls, request: { id: 'x', floats: [{ terminal: 'bad' }, { terminal: 'good', key: 'k', width: 640, height: 320 }] } }
  const prefix = `const View = class {}; const home=()=>'/tmp'; const checking=()=>false; const props=()=>({}); const openOverlay=(x)=>globalThis.__showHelper.calls.push(x); const closeOverlay=()=>{}; const readTextFile=async(p)=>p.endsWith('request.json')?JSON.stringify(globalThis.__showHelper.request):null; const writeTextFile=async()=>{};`
  try {
    const { default: Helper } = await import('data:text/javascript,' + encodeURIComponent(prefix + source))
    let task
    new Helper().init({}, { spawn: (f) => { task = f() } }); await task
    assert.deepEqual(calls.map((x) => x.key), ['k'])
  } finally { delete globalThis.__showHelper }
})

test('new serve waits for publication and accepts a superseding stamp', async () => {
  const dir = tmp(), bin = tmp(), marker = join(dir, 'opened')
  writeFileSync(join(bin, 'terminal-browser'), `#!/bin/sh\ntouch '${marker}'\n`); chmodSync(join(bin, 'terminal-browser'), 0o755)
  writeFileSync(join(dir, 'x.json'), JSON.stringify({ stamp: 1 }))
  const child = spawn(process.execPath, [SHOW, 'serve', 'x', '2'], { stdio: 'ignore', env: { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin } })
  try {
    await new Promise((done) => setTimeout(done, 200)); assert.equal(existsSync(marker), false)
    writeFileSync(join(dir, 'x.json'), JSON.stringify({ stamp: 3 }))
    await waitFor(() => existsSync(marker)); assert.ok(existsSync(marker))
  } finally { child.kill() }
})

test('ask-only success reports preserved staging backup paths', () => {
  const t = rig('if [ "$2" = mod.open ]; then ack; fi')
  t.theme()
  const backup = join(t.dir, '.write-uncertain'); mkdirSync(backup)
  const result = JSON.parse(open(choice, t.env).stdout)
  assert.match(result.result, /Asked in a floating window/)
  assert.ok(result.result.includes(backup), result.result)
  assert.ok(existsSync(backup))
})

test('serve publication cannot overwrite a concurrently committed open', async () => {
  const t = rig('echo \'{"pane":"p9","terminal":"t9"}\''); t.theme()
  const bin = t.env.FORGE_SHOW_PATH_FIRST, marker = join(t.dir, 'checked'), written = join(t.dir, 'published'), preload = join(bin, 'pause.mjs')
  writeFileSync(join(bin, 'terminal-browser'), '#!/bin/sh\nexec sleep 30\n'); chmodSync(join(bin, 'terminal-browser'), 0o755)
  const initial = { ...stats, stamp: 1, terminal: 't1', panes: { page: { terminal: 't9', pane: 'p9' } } }
  writeFileSync(join(t.dir, 't1-chk.json'), JSON.stringify(initial))
  writeFileSync(preload, `import fs from 'node:fs'; import {syncBuiltinESMExports} from 'node:module'; const read=fs.readFileSync; let reads=0; fs.readFileSync=(file,...args)=>{ const value=read(file,...args); if(String(file).endsWith('t1-chk.json') && ++reads===2) { fs.writeFileSync(${JSON.stringify(marker)},''); Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,800); } return value; }; const rename=fs.renameSync; fs.renameSync=(from,to)=>{rename(from,to);if(String(to).endsWith('t1-chk.html')) fs.writeFileSync(${JSON.stringify(written)},'');}; syncBuiltinESMExports();`)
  const child = spawn(process.execPath, ['--import', preload, SHOW, 'serve', 't1-chk'], { stdio: 'ignore', env: { ...process.env, ...t.env } })
  try {
    await waitFor(() => existsSync(marker)); assert.ok(existsSync(marker))
    const result = JSON.parse(open({ ...stats, title: 'NEW COMMITTED VIEW' }, t.env).stdout)
    assert.ok(result.result, JSON.stringify(result))
    await waitFor(() => existsSync(written)); assert.ok(existsSync(written))
    assert.match(readFileSync(join(t.dir, 't1-chk.html'), 'utf8'), /NEW COMMITTED VIEW/)
  } finally { child.kill() }
})

test('publication lock cleanup warns after success and preserves a failed write error', () => {
  for (const failWrite of [false, true]) {
    const t = rig('echo \'{"pane":"p2","terminal":"t2"}\''); t.theme()
    const preload = join(t.env.FORGE_SHOW_PATH_FIRST, 'lock-failure.mjs')
    writeFileSync(preload, `import fs from 'node:fs'; import {syncBuiltinESMExports} from 'node:module'; const remove=fs.rmdirSync, rename=fs.renameSync; fs.rmdirSync=(file,...args)=>{if(String(file).endsWith('.lock')) throw new Error('lock cleanup fault'); return remove(file,...args);}; fs.renameSync=(from,to)=>{if(${failWrite} && String(to).endsWith('t1-chk.html')) throw new Error('publication fault'); return rename(from,to);}; syncBuiltinESMExports();`)
    const r = spawnSync(process.execPath, ['--import', preload, SHOW, 'open'], { input: JSON.stringify(stats), encoding: 'utf8', env: { ...process.env, ...t.env } })
    const result = JSON.parse(r.stdout)
    if (failWrite) assert.match(result.deny, /publication fault/)
    else { assert.ok(result.result, r.stdout); assert.match(result.result, /lock cleanup fault/) }
  }
})

test('serve preserves multibyte rows split across command output chunks', async () => {
  const dir = tmp(), bin = tmp()
  writeFileSync(join(bin, 'terminal-browser'), '#!/bin/sh\nexec sleep 30\n'); chmodSync(join(bin, 'terminal-browser'), 0o755)
  const command = `printf '{"columns":["x"],"rows":[["\\342'; sleep .1; printf '\\202\\254"]]}'`
  writeFileSync(join(dir, 'x.json'), JSON.stringify({ pane: 'p', terminal: 't1', title: 'x', stamp: 1, blocks: [{ type: 'table', command }] }))
  const child = spawn(process.execPath, [SHOW, 'serve', 'x'], { stdio: 'ignore', env: { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin } })
  try {
    await waitFor(() => existsSync(join(dir, 'x.html')))
    const html = readFileSync(join(dir, 'x.html'), 'utf8')
    assert.match(html, /€/)
    assert.doesNotMatch(html, /�/)
  } finally { child.kill() }
})

test('serve counts raw output bytes before decoding invalid stderr', async () => {
  const dir = tmp(), bin = tmp()
  writeFileSync(join(bin, 'terminal-browser'), '#!/bin/sh\nexec sleep 30\n'); chmodSync(join(bin, 'terminal-browser'), 0o755)
  const command = `'${process.execPath}' -e 'process.stderr.write(Buffer.alloc(3*1024*1024,255)); process.stdout.write(JSON.stringify({columns:["x"],rows:[["VALID ROW"]]}))'`
  writeFileSync(join(dir, 'x.json'), JSON.stringify({ pane: 'p', terminal: 't1', title: 'x', stamp: 1, blocks: [{ type: 'table', command }] }))
  const child = spawn(process.execPath, [SHOW, 'serve', 'x'], { stdio: 'ignore', env: { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin } })
  try {
    await waitFor(() => existsSync(join(dir, 'x.html')))
    assert.match(readFileSync(join(dir, 'x.html'), 'utf8'), /"rows":\[\["VALID ROW"\]\]/)
  } finally { child.kill() }
})

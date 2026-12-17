// forge show: turns a block list into a page pane and log panes beside a session in the Herdr desktop app.
//   open            reads one JSON view on stdin and prints one JSON line, {"result"} or {"deny"}
//   page [file]     writes the same page as a folder (.forge-show/<pane>/ in the working folder) and prints one JSON line
//   serve <stem>    the page pane's program: shows the page and keeps command blocks fresh
//   log <stem> <n>  a log pane's program
//   pick <file>     a floating window's program: asks the choice or confirm block in one snapshot file and sends the answer to the session
//   preview <file> <i>  prints the preview of option i in a pick snapshot file
//   hidden          prints yes: this copy's open understands hidden page terminals
//   watch <version> follows hc events and opens a local window for each new show page on another machine
//   watch --ensure  starts it where scripts/install-herdr-mod.sh --watch opted in
//   mirror <machine> <stem> <serve>  a remote show window's program: a local terminal-browser on a copy of that page
import { execFileSync, spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync, renameSync, mkdirSync, mkdtempSync, linkSync, copyFileSync, utimesSync, rmdirSync, rmSync, statSync, readdirSync, existsSync } from 'node:fs'
import { homedir } from 'node:os'
import { extname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { createInterface } from 'node:readline'
import { PAGE, specError, rowsFrom, answerText } from './blocks.mjs'
import { palette, pageBlocks, pageHtml, fileUrl } from './page.mjs'

const SELF = fileURLToPath(import.meta.url)
// FORGE_SHOW_DIR is for tests only: the helper mod always uses ~/.cache/forge/show.
const DIR = () => process.env.FORGE_SHOW_DIR || join(homedir(), '.cache/forge/show')
const path = (name) => join(DIR(), name)
const sleep = (ms) => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)
const read = (file) => JSON.parse(readFileSync(file, 'utf8'))
const first200 = (e) => String(e?.message ?? e).slice(0, 200)

// PIXEL_SKIP_GRAPHICS_CHECK: terminal-browser asks once, at its start, if the terminal draws pictures, and exits on a "no".
// Herdr says "no" until its window is on the new pane (about 0.1 s, or not before someone looks at that space).
const env = () => ({ ...process.env, PIXEL_SKIP_GRAPHICS_CHECK: '1', PATH: [process.env.FORGE_SHOW_PATH_FIRST, `${homedir()}/.local/bin`, '/opt/homebrew/bin', '/usr/local/bin', process.env.PATH].filter(Boolean).join(':') })
const sh = (argv, opts) => execFileSync(argv[0], argv.slice(1), { encoding: 'utf8', env: env(), timeout: 5000, ...opts })

const runShell = (command, cwd) => sh(['sh', '-c', command], { cwd, timeout: 20000, maxBuffer: 8 << 20 })
const herdr = (...args) => JSON.parse(sh(['herdr-app', 'do', ...args]))
const enter = () => new Promise((done) => { const input = createInterface({ input: process.stdin }); input.once('line', (line) => { done(line); input.close() }); input.once('close', () => done('')) })

export const stemOf = (terminal, pane) => terminal.toLowerCase().replace(/[^a-z0-9]/g, '-') + '-' + pane
export const shq = (text) => "'" + text.replace(/'/g, "'\\''") + "'"
export const pickerRows = (block) => block.options.map((o, i) => `${i}\t${o.label.replace(/[\t\r\n]/g, ' ')}`)
export const pickedFrom = (block, stdout) => block.options[Number.parseInt(stdout, 10)]
export const plain = (text) => String(text).replace(/[\u0000-\u0009\u000b-\u001f\u007f-\u009f]/g, ' ')
export const pickerHeader = (view, block) => {
  const text = block.type === 'confirm' ? block.summary + (typeof block.consequence === 'string' && block.consequence ? '\n\n' + block.consequence : '') : (block.prompt ?? view.title)
  return plain(text).slice(0, 1000)
}
export const diffCommand = (block) => 'git -C ' + shq(block.repo) + ' diff --no-color --no-ext-diff ' + shq(block.base ?? 'HEAD') + ' --'

export function plan(view) {
  const out = { page: [], logs: [], asks: [] }
  view.blocks.forEach((b, n) => {
    if (PAGE.includes(b.type)) out.page.push(n)
    else if (b.type === 'log') out.logs.push(n)
    else out.asks.push(n)
  })
  return out
}

function put(file, text) {
  const tmp = file + '.' + process.pid + '.tmp'
  try {
    writeFileSync(tmp, text)
    renameSync(tmp, file)
  } finally { rmSync(tmp, { force: true }) }
}

// `hc get` as JSON: { ok: terminal }, { gone: true } (hc says no such terminal), or {} (hc could not say).
function hcGet(t) {
  let out
  try { out = sh(['hc', 'get', t, '--json'], { stdio: ['ignore', 'pipe', 'pipe'] }) } catch (e) { out = String(e.stderr || e.stdout || '') }
  let g
  try { g = JSON.parse(out) } catch { return {} }
  if (g?.error) return g.error.kind === 'not_found' ? { gone: true } : {}
  return { ok: g }
}

// 'yes' while terminal t runs a program whose argv holds every word; 'no' once hc says it is gone, finished, or its id
// now runs something else (ids are reused); 'unknown' when hc could not say. Only 'no' may end or replace anything.
export function runs(t, words) {
  const r = hcGet(t)
  if (r.gone) return 'no'
  if (!r.ok) return 'unknown'
  const g = r.ok
  if (g.exit_code != null || g.finished_ms != null) return 'no'
  return g.state === 'live' && Array.isArray(g.argv) && words.every((w) => g.argv.includes(w)) ? 'yes' : 'no'
}

// Stage only changed files. Hard links preserve the old page without copying its bytes,
// so a failed rename can restore it even when the disk has no room for another write.
function cleanStages(dir) {
  const warnings = []
  for (const name of readdirSync(dir).filter((n) => n.startsWith('.write-'))) {
    const stage = join(dir, name)
    try {
      const state = read(join(stage, 'state.json'))
      if (!Number.isSafeInteger(state.pid) || state.pid <= 0) throw new Error('unknown owner')
      try { process.kill(state.pid, 0); continue } catch (e) { if (e.code !== 'ESRCH') throw e }
      if (!['staging', 'committed', 'restored'].includes(state.phase)) throw new Error('publication uncertain')
      rmSync(stage, { recursive: true, force: true })
    } catch (e) { warnings.push(`retained ${stage}: ${first200(e)}`) }
  }
  return warnings
}

function writeFolder(dir, files) {
  const warnings = cleanStages(dir)
  if (!files.size) return warnings
  const stage = mkdtempSync(join(dir, '.write-'))
  const saved = new Set()
  const written = []
  let recoverable = true
  const phase = (value) => put(join(stage, 'state.json'), JSON.stringify({ pid: process.pid, phase: value }))
  try {
    phase('staging')
    for (const [name, bytes] of files) {
      const target = join(dir, name)
      if (existsSync(target)) {
        if (!statSync(target).isFile()) throw new Error(`${name} must be a regular file`)
        const backup = join(stage, name + '.old')
        try { linkSync(target, backup) } catch {
          // ExFAT and some mounts do not support hard links.
          const times = statSync(target)
          copyFileSync(target, backup)
          utimesSync(backup, times.atimeMs / 1000, times.mtimeMs / 1000)
        }
        saved.add(name)
      }
      writeFileSync(join(stage, name), bytes)
    }
    phase('publishing')
    for (const name of files.keys()) {
      renameSync(join(stage, name), join(dir, name))
      written.push(name)
    }
  } catch (e) {
    for (const name of written.reverse()) {
      try {
        if (saved.has(name)) renameSync(join(stage, name + '.old'), join(dir, name))
        else rmSync(join(dir, name))
      } catch (restore) {
        recoverable = false
        e = new Error(`${first200(e)}; cannot restore ${name}: ${first200(restore)}; backups: ${stage}`)
      }
    }
    if (recoverable) {
      try { phase('restored'); rmSync(stage, { recursive: true, force: true }) } catch (cleanup) {
        e = new Error(`${first200(e)}; cleanup retained ${stage}: ${first200(cleanup)}`)
      }
    }
    throw e
  }
  try { phase('committed'); rmSync(stage, { recursive: true, force: true }) } catch (e) {
    warnings.push(`cleanup retained ${stage}: ${first200(e)}`)
  }
  return warnings
}

// The version is a hash of the page itself, so an unchanged page keeps its version and is not reloaded.
export function buildPage(view, themeFile, { run, data, stem }) {
  const pageOnly = []
  const extra = new Map()
  view.blocks.forEach((b, n) => {
    if (!PAGE.includes(b.type)) return
    if (b.type === 'diff' && b.repo && data[n]) extra.set(pageOnly.length, data[n])
    else if (b.type === 'diff' && b.repo && run) {
      try { extra.set(pageOnly.length, { patch: run(diffCommand(b), view.cwd) }) } catch (e) { extra.set(pageOnly.length, { error: first200(e) }) }
    } else if (b.command && data[n]) extra.set(pageOnly.length, data[n])
    pageOnly.push(b)
  })
  const blocks = pageBlocks(pageOnly, extra)
  const render = (version) => pageHtml({ stem: stem ?? stemOf(view.terminal, view.pane), title: view.title, blocks, palette: palette(themeFile), version })
  const version = createHash('sha1').update(render('')).digest('hex').slice(0, 12)
  return { version, html: render(version) }
}

export function due(view, lastRun, now) {
  const ids = []
  view.blocks.forEach((b, n) => {
    if (['table', 'chart'].includes(b.type) && b.command && (lastRun[n] === undefined || now - lastRun[n] >= (b.every ?? 60) * 1000)) ids.push(n)
  })
  return ids
}

function writePage(stem, view, data) {
  let themeFile
  try { themeFile = read(path('theme.json')) } catch { /* the page falls back to the default palette */ }
  writeStamped(path(stem), buildPage(view, themeFile, { data }))
}

// <base>.html and the <base>.v.js the page polls. An unchanged page is left alone, so nothing watching it reloads.
function writeStamped(base, { version, html }) {
  const stamp = 'window.__v=' + JSON.stringify(version)
  try { if (existsSync(base + '.html') && readFileSync(base + '.v.js', 'utf8') === stamp) return } catch { /* no version file yet */ }
  put(base + '.html', html)
  put(base + '.v.js', stamp)
}

const MACHINE = /^[A-Za-z0-9._-]+$/
const STEM = /^[a-z0-9-]{1,120}$/

// A file from forge's show folder on another Herdr machine, byte for byte; throws when it cannot be read.
export const remoteRead = (machine, name) => sh(['hc', 'exec', '--on', machine, 'sh', '-c', 'cat "$HOME/.cache/forge/show/$1"', 'sh', name], { timeout: 10000, maxBuffer: 32 << 20, stdio: ['ignore', 'pipe', 'pipe'] })

// A remote page's image and compare pictures are file:// URLs on that machine (page.mjs pageBlocks). Copy each beside
// the local page under a content name, and point those fields at the copy. One that cannot be read keeps its URL, and
// failed says so, so the caller tries again. Only the url/before/after fields: the same text inside markdown or a diff
// is content, not a picture.
export function localPictures(html, fetch, dir, prefix) {
  const copies = new Map()
  let failed = false
  const out = html.replace(/"(url|before|after)":"(file:\/\/\/[^"\\]+)"/g, (whole, key, url) => {
    if (!copies.has(url)) {
      let remote = null, local = null
      // decodeURIComponent is the inverse of page.mjs fileUrl; a malformed URL stays, shown broken as before.
      try { remote = decodeURIComponent(url.slice('file://'.length)) } catch { /* malformed */ }
      if (remote !== null) {
        try {
          const bytes = fetch(remote)
          const ext = /^\.[A-Za-z0-9]{1,5}$/.test(extname(remote)) ? extname(remote) : ''
          const name = `${prefix}-pic-${createHash('sha1').update(bytes).digest('hex').slice(0, 12)}${ext}`
          writeFileSync(join(dir, name), bytes)
          local = fileUrl(join(dir, name))
        } catch { failed = true }
      }
      copies.set(url, local)
    }
    return copies.get(url) ? `"${key}":"${copies.get(url)}"` : whole
  })
  return { html: out, failed }
}

// The program of a remote show window (show.mjs watch opens it): a local terminal-browser on a copy of the remote
// page, so its frames never cross Herdr's remote path, where each new frame can blank the pane.
// <stem>.ready: the browser started (the watcher hides the remote pane only then). <stem>.hidden: written by the
// watcher when it hides; removed here only once the page is settled, so recover() still finds a page left hidden.
async function mirror(machine, stem, serve) {
  if (!MACHINE.test(machine ?? '') || !STEM.test(stem ?? '') || typeof serve !== 'string') throw new Error('usage: show.mjs mirror <machine> <stem> <serve>')
  const dir = path(join('remote', machine))
  mkdirSync(dir, { recursive: true })
  const file = join(dir, stem + '.html')
  const record = join(dir, stem + '.hidden')
  const ready = join(dir, stem + '.ready')
  const requests = new Set()
  const remote = (script, arg) => new Promise((done, fail) => {
    if (ending) return fail(new Error('mirror ended'))
    const request = spawn('hc', ['exec', '--on', machine, 'sh', '-c', script, 'sh', arg], { env: env(), detached: true, stdio: ['ignore', 'pipe', 'ignore'] })
    const chunks = []
    let size = 0, error
    const stop = () => { try { process.kill(-request.pid, 'SIGTERM') } catch { /* already gone */ } }
    const timer = setTimeout(() => { error = new Error('remote read timed out'); stop() }, 20000)
    request.stdout.on('data', (chunk) => {
      size += chunk.length
      if (size > 64 << 20) { error = new Error('remote read exceeds output limit'); stop() }
      else chunks.push(chunk)
    })
    request.on('error', (e) => { error = e })
    request.on('close', (code) => {
      clearTimeout(timer)
      requests.delete(request)
      if (error || code !== 0) fail(error ?? new Error('remote read failed'))
      else done(Buffer.concat(chunks).toString('utf8'))
    })
    requests.add(request)
  })
  const metadata = async (p) => {
    const value = (await remote("if value=$(stat -f '%z:%Fm' \"$1\" 2>/dev/null); then printf '%s\\n' \"$value\"; else stat -c '%s:%y' \"$1\"; fi", p)).trim()
    if (!/^\d+:[^\r\n]+$/.test(value)) throw new Error('invalid picture metadata')
    return value
  }
  const cache = new Map()
  let stamp, source, child, ending = false, syncing = false
  const publish = (html) => {
    const lv = JSON.stringify(createHash('sha1').update(html).digest('hex').slice(0, 12))
    put(file, html.replace(/^window\.__seen=.*$/m, () => 'window.__seen=' + lv))
    put(join(dir, stem + '.v.js'), 'window.__v=' + lv)
    for (const f of readdirSync(dir)) if (f.startsWith(stem + '-pic-') && !html.includes(f)) rmSync(join(dir, f), { force: true })
  }
  const sync = async () => {
    if (syncing || ending) return
    syncing = true
    try {
      const v = await remote('cat "$HOME/.cache/forge/show/$1"', stem + '.v.js')
      if (v !== stamp) {
        source = await remote('cat "$HOME/.cache/forge/show/$1"', stem + '.html')
        stamp = v
      }
      const bytes = new Map()
      const paths = new Set()
      for (const match of source.matchAll(/"(?:url|before|after)":"(file:\/\/\/[^"\\]+)"/g)) {
        try { paths.add(decodeURIComponent(match[1].slice('file://'.length))) } catch { /* malformed URL */ }
      }
      for (const p of paths) {
        try {
          const before = await metadata(p)
          let entry = cache.get(p)
          if (entry?.meta !== before) {
            const data = Buffer.from(await remote('base64 < "$1"', p), 'base64')
            if (before !== await metadata(p)) continue // changed during transfer: retry next tick
            entry = { meta: before, data }
            cache.set(p, entry)
          }
          bytes.set(p, entry.data)
        } catch { /* failed reads are retried, including on an unchanged page */ }
      }
      if (ending || await remote('cat "$HOME/.cache/forge/show/$1"', stem + '.v.js') !== stamp) return
      const { html } = localPictures(source, (p) => {
        if (!bytes.has(p)) throw new Error('picture unavailable')
        return bytes.get(p)
      }, dir, stem)
      publish(html)
      for (const p of cache.keys()) if (!paths.has(p)) cache.delete(p)
    } finally { syncing = false }
  }
  // Every way out. ended: the serve finished. quit: the person quit the browser, or the mirror was killed; a page this
  // window hid is ended too, like Close. failed: the window cannot show the page; a hidden page gets its pane back.
  // A page this window never hid (no record, or a stale one for another serve) still has its pane: leave it be,
  // and leave another serve's record to recover().
  const mine = () => { try { return read(record).serve === serve } catch { return false } }
  const finish = (how, code = 0) => {
    if (ending) return
    ending = true
    for (const request of requests) try { process.kill(-request.pid, 'SIGTERM') } catch { /* already gone */ }
    try { if (readFileSync(ready, 'utf8') === serve) rmSync(ready) } catch { /* not there */ } // a newer mirror's is left
    try { child?.kill() } catch { /* already gone */ }
    const own = mine()
    let settled = how === 'ended' || !own
    if (!settled) {
      const s = runs(serve, ['serve', stem])
      if (s === 'no') settled = true
      else if (s === 'yes' && how === 'quit') try { sh(['hc', 'kill', serve]); settled = true } catch { /* left for recover() */ }
      else if (s === 'yes') try { settled = !herdr('terminal.keep', '--terminal', serve).error } catch { /* left for recover() */ }
    }
    if (settled && own) rmSync(record, { force: true })
    Promise.all([...requests].map((request) => new Promise((done) => request.once('close', done)))).then(() => process.exit(code))
  }
  try {
    stamp = remoteRead(machine, stem + '.v.js')
    source = remoteRead(machine, stem + '.html')
    publish(source)
  } catch (e) {
    console.log(`forge show: could not copy the page from ${machine}: ${first200(e)}`)
    await enter()
    return finish('failed', 1)
  }
  child = spawn('terminal-browser', ['open', file], { stdio: 'inherit', env: env() })
  child.on('spawn', () => { put(ready, serve); void sync().catch(() => {}) })
  child.on('exit', (code) => finish(code === 0 ? 'quit' : 'failed', code ?? 1))
  child.on('error', async () => {
    console.log(`forge show: terminal-browser is not installed (brew install …); the page is at ${file}`)
    await enter()
    finish('failed', 1)
  })
  process.on('SIGTERM', () => finish('quit'))
  process.on('SIGHUP', () => finish('quit'))
  setInterval(() => {
    if (runs(serve, ['serve', stem]) === 'no') return finish('ended') // ended, not merely unreachable
    void sync().catch(() => {}) // unreachable for now: try again next tick
  }, 1500)
}

const WATCHER = 'forge-show-watch'
// An install is a fresh checkout, so its files are newer than the last install's.
const VERSION = (() => { try { return String(Math.floor(statSync(new URL(import.meta.url)).mtimeMs / 1000)) } catch { return '0.0.0' } })()
const newer = (a, b) => {
  const x = String(a).split('.').map(Number), y = String(b).split('.').map(Number)
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0)
  return false
}

// A page pane's serve terminal on another machine: { machine, stem, serve, script }, or null.
function serveFrom(address, argv) {
  if (typeof address !== 'string' || !Array.isArray(argv)) return null
  const at = address.indexOf('/')
  const machine = address.slice(0, at)
  if (at <= 0 || !MACHINE.test(machine)) return null
  const i = argv.findIndex((a) => typeof a === 'string' && /(^|\/)show\.mjs$/.test(a))
  if (i < 0 || argv[i + 1] !== 'serve' || !STEM.test(String(argv[i + 2] ?? ''))) return null
  return { machine, stem: argv[i + 2], serve: address, script: argv[i] }
}

// The serve of a page that just opened on another machine, from one `hc events --json` line; null for anything else.
export function serveOf(line) {
  let m
  try { m = JSON.parse(line) } catch { return null }
  const p = m?.params
  if (m?.method !== 'event' || p?.type !== 'created') return null
  return serveFrom(p.terminal, p.data?.argv)
}

// The windows this watcher opened: "<machine>/<stem>" -> { serve, mirror }.
const opened = new Map()

// Opens the local window for one remote page. Once Herdr shows it and its browser runs, records the hide and hides the
// remote pane (its serve keeps refreshing the page). The record comes first, so a page is never hidden unrecorded.
// With no Herdr window here nothing is hidden, so the phone still gets the pane. Returns whether a window shows the page.
function mirrorFor({ machine, stem, serve, script }, { hidden = false } = {}) {
  const key = machine + '/' + stem
  const had = opened.get(key)
  if (had && runs(had.mirror, ['mirror', stem]) !== 'no') return had.serve === serve // announced again or status unknown
  // A show.mjs that cannot hide pages would split a second pane on its next update: leave that page as a pane.
  if (!hidden && sh(['hc', 'exec', '--on', machine, 'sh', '-c', 'exec node "$1" hidden', 'sh', script], { timeout: 10000, stdio: ['ignore', 'pipe', 'pipe'] }).trim() !== 'yes') {
    console.log(`forge show: ${serve}: its show.mjs cannot hide pages; left as a pane`)
    return false
  }
  let view = {}
  try { view = JSON.parse(remoteRead(machine, stem + '.json')) } catch { /* the header shows the stem */ }
  remoteRead(machine, stem + '.v.js') // no page there yet: nothing to mirror
  const dir = path(join('remote', machine))
  mkdirSync(dir, { recursive: true })
  const ready = join(dir, stem + '.ready')
  rmSync(ready, { force: true })
  const { address } = JSON.parse(sh(['hc', 'run', '--bg', '--json', '--no-notify', '--rm', '--outlive-parent', 'node', SELF, 'mirror', machine, stem, serve]))
  const agent = typeof view.terminal === 'string' ? (view.terminal.includes('/') ? view.terminal : machine + '/' + view.terminal) : null
  const header = { title: String(view.title ?? stem), agent, serve, mirror: address, stem }
  const acked = askHelper('', false, [{ terminal: address, key: `show-${machine}-${stem}`, keep: true, width: 0.45, height: 0.8, header }])
  const isReady = () => { try { return readFileSync(ready, 'utf8') === serve } catch { return false } }
  const wait = Number(process.env.FORGE_SHOW_READY_MS) || 5000
  for (const end = Date.now() + wait; acked && !isReady() && Date.now() < end; sleep(100));
  const status = runs(address, ['mirror', stem])
  if (acked && isReady() && status === 'unknown') { opened.set(key, { serve, mirror: address }); return false }
  const why = !acked ? 'helper did not ack' : !isReady() ? `browser not ready in ${wait} ms` : status !== 'yes' ? 'mirror not running' : null
  const record = join(dir, stem + '.hidden')
  if (why) {
    console.log(`forge show: ${serve}: ${why}; left as a pane`)
    // A hidden page gets its pane back first: with its record gone, the killed mirror leaves the serve alone.
    if (hidden) try { if (!herdr('terminal.keep', '--terminal', serve).error) rmSync(record, { force: true }) } catch { /* left for recover() */ }
    // Still hidden (no Herdr window to give the pane back to): hide the record while the mirror dies, or its quit
    // would end the serve; then put it back so recover() tries again.
    const hold = record + '.hold'
    let held = false
    if (hidden && existsSync(record)) try { renameSync(record, hold); held = true } catch { /* the mirror may settle it */ }
    try { sh(['hc', 'kill', address]) } catch { /* gone already */ }
    if (held) {
      for (const end = Date.now() + 3000; runs(address, ['mirror', stem]) !== 'no' && Date.now() < end; sleep(100));
      try { renameSync(hold, record) } catch { /* recover() cannot retry it */ }
    }
    return false
  }
  opened.set(key, { serve, mirror: address })
  if (hidden) return true
  if (runs(serve, ['serve', stem]) !== 'yes') return true // ended meanwhile, or its id now runs something else: never hide that
  put(record, JSON.stringify({ serve, script }))
  let reply = hide(serve)
  // Herdr can answer a hide without an error and not take it (#78): only the pane leaving herdr-app ls proves it.
  // Still listed after a short wait: hide once more. `listed` null (ls unreadable) proves nothing either way.
  if (!reply?.error) {
    for (const end = Date.now() + (Number(process.env.FORGE_SHOW_HIDE_MS) || 2000); listed(serve) === true && Date.now() < end; sleep(200));
    if (listed(serve) === true) reply = hide(serve)
  }
  if (reply?.error) { rmSync(record, { force: true }); return true }
  // The window went (quit, or failed) before the record was written, so its mirror did not settle the hide: give the
  // pane back here. Unsure: leave the record for recover().
  if (runs(address, ['mirror', stem]) !== 'no') return true
  try { if (!herdr('terminal.keep', '--terminal', serve).error) rmSync(record, { force: true }) } catch { /* left for recover() */ }
  return true
}

// One `terminal.park`, its reply logged: the parsed reply, a refusal (herdr-app prints it and exits 1) included, or
// undefined when unreadable (the hide may have taken effect).
function hide(serve) {
  let reply
  try { reply = herdr('terminal.park', '--terminal', serve) } catch (e) {
    try { reply = JSON.parse(e.stdout) } catch { /* unsure */ }
  }
  console.log(`forge show: ${serve}: terminal.park -> ${reply === undefined ? 'no readable reply' : JSON.stringify(reply)}`)
  return reply
}

// Whether terminal t has a pane in this machine's Herdr app (remote panes included); null when herdr-app ls cannot say.
function listed(t) {
  try { return terminalsOf(JSON.parse(sh(['herdr-app', 'ls'], { stdio: ['ignore', 'pipe', 'pipe'] }))).some((x) => x.terminal === t) } catch { return null }
}

// Pages this watcher hid whose window is gone (the mirror was killed hard, or could not settle them). Their serve
// runs with no pane anywhere, so nothing else would show them again. Returns how many are still unshown (their
// machine unreachable, or their window failed to open), to try again later.
function recover() {
  let unsure = 0
  let machines = []
  try { machines = readdirSync(path('remote')) } catch { return 0 }
  for (const machine of machines) {
    let names = []
    try { names = readdirSync(path(join('remote', machine))) } catch { continue }
    // A record still on hold was left by a watcher that died during the hold (mirrorFor runs synchronously here).
    for (const n of names.filter((n) => n.endsWith('.hidden.hold') && !names.includes(n.slice(0, -'.hold'.length)))) {
      try { renameSync(path(join('remote', machine, n)), path(join('remote', machine, n.slice(0, -'.hold'.length)))); names.push(n.slice(0, -'.hold'.length)) } catch { /* gone meanwhile */ }
    }
    for (const name of names.filter((n) => n.endsWith('.hidden'))) {
      const stem = name.slice(0, -'.hidden'.length)
      const file = path(join('remote', machine, name))
      let rec
      try { rec = read(file) } catch { continue }
      const key = machine + '/' + stem
      if (!MACHINE.test(machine) || !STEM.test(stem)) continue
      if (opened.has(key)) {
        const mirrorState = runs(opened.get(key).mirror, ['mirror', stem])
        if (mirrorState === 'unknown') { unsure++; continue }
        if (mirrorState === 'yes') continue
      }
      const state = runs(rec.serve, ['serve', stem])
      if (state === 'no') rmSync(file, { force: true })
      else if (state === 'unknown') unsure++
      else try { if (!mirrorFor({ machine, stem, serve: rec.serve, script: rec.script }, { hidden: true })) unsure++ } catch (e) { console.log(`forge show: ${rec.serve}: ${first200(e)}`); unsure++ }
    }
  }
  return unsure
}

// The Mac side of remote pages: follows every terminal change, local and remote, and mirrors each new remote page.
// Panes already open when it starts are left alone; pages it hid earlier are recovered, retrying while their
// machine is unreachable. Ends when hc events ends (only when the core ends, which also ends this terminal);
// session start and show calls start it again.
async function watch() {
  const child = spawn('hc', ['events', '--json'], { stdio: ['ignore', 'pipe', 'inherit'], env: env() })
  child.on('error', () => process.exit(1))
  child.on('close', (code) => process.exit(code ?? 1)) // close, not exit: every line is read first
  createInterface({ input: child.stdout }).on('line', (line) => {
    let m
    try { m = JSON.parse(line) } catch { return }
    if (Array.isArray(m?.terminals)) {
      for (const t of m.terminals) {
        const a = Array.isArray(t?.argv) ? t.argv : []
        const i = a.indexOf('mirror')
        if (t?.state === 'live' && i >= 0 && typeof t.address === 'string') opened.set(a[i + 1] + '/' + a[i + 2], { serve: a[i + 3], mirror: t.address })
      }
      const again = () => { if (recover() > 0) setTimeout(again, Number(process.env.FORGE_SHOW_RETRY_MS) || 15000) }
      return again()
    }
    const s = serveOf(line)
    if (s) try { mirrorFor(s) } catch (e) { console.log(`forge show: ${s.serve}: ${first200(e)}`) }
  })
}

// Starts the watcher on the one machine that opted in (scripts/install-herdr-mod.sh --watch writes the marker).
// Replaces a running one only when this copy's file is newer: Claude, Codex and omp each run their own copy, and
// replacing on any difference would make them kill each other's watcher. hc's unique --name stops two at once.
export function ensureWatcher() {
  if (!existsSync(path('watch-on'))) return 'off'
  const live = () => { const r = hcGet(WATCHER); return r.ok && r.ok.state === 'live' && r.ok.exit_code == null ? r.ok : null }
  const cur = live()
  if (cur) {
    const argv = Array.isArray(cur.argv) ? cur.argv : []
    const at = argv.indexOf('watch')
    // A watcher whose script is gone (its worktree removed) cannot start mirrors: replace it like an older one.
    if (!newer(VERSION, argv[at + 1] ?? '0.0.0') && typeof argv[at - 1] === 'string' && existsSync(argv[at - 1])) return 'running'
    try { sh(['hc', 'kill', WATCHER]) } catch { /* ended meanwhile */ }
    for (const end = Date.now() + 3000; live() && Date.now() < end; sleep(100));
  }
  sh(['hc', 'run', '--bg', '--json', '--no-notify', '--rm', '--outlive-parent', '--name', WATCHER, 'node', SELF, 'watch', VERSION])
  return 'started'
}

// A picture the card can load: copied beside index.html, because a chat card cannot read file:// URLs.
// Its name carries its content, so a picture rendered again under the same path changes the page and the live card reloads.
function bring(ref, name, pictures) {
  if (!ref.startsWith('/')) return ref
  if (!statSync(ref).isFile()) throw new Error('a picture must be a regular file')
  const bytes = readFileSync(ref)
  const ext = /^\.[A-Za-z0-9]{1,5}$/.test(extname(ref)) ? extname(ref) : ''
  const file = `${name}-${createHash('sha1').update(bytes).digest('hex').slice(0, 8)}${ext}`
  pictures.set(file, bytes)
  return file
}

// The OpenMausBot route: the same page as a folder for its show_html card. Nothing here calls Herdr or reads its theme.
// The folder is always in the process's working folder: show_html refuses a folder outside the bot's own.
export function pageFolder(view, cwd = process.cwd()) {
  const bad = specError(view)
  if (bad) return { deny: bad }
  const off = view.blocks.findIndex((b) => !PAGE.includes(b.type) || b.command)
  if (off >= 0) {
    const b = view.blocks[off]
    return { deny: `at blocks[${off}]: ` + (PAGE.includes(b.type) ? 'a page folder cannot run a command: run it yourself and pass columns and rows.' : `a page folder cannot hold a ${b.type} block (log, choice and confirm are Herdr only).`) }
  }
  const root = join(resolve(cwd), '.forge-show')
  const dir = join(root, view.pane)
  const rel = '.forge-show/' + view.pane
  const existed = existsSync(join(dir, 'index.html'))
  // Read every picture before writing anything: a denied read must leave the previous page untouched.
  const pictures = new Map()
  const blocks = []
  for (const [n, b] of view.blocks.entries()) {
    try {
      if (b.type === 'image' && typeof b.path === 'string') {
        const { path: from, ...rest } = b
        blocks.push({ ...rest, url: bring(from, 'p' + n, pictures) })
      } else if (b.type === 'compare') blocks.push({ ...b, before: bring(b.before, `p${n}-before`, pictures), after: bring(b.after, `p${n}-after`, pictures) })
      else blocks.push(b)
    } catch (e) { return { deny: `at blocks[${n}]: could not copy the picture: ${first200(e)}` } }
  }
  let rendered
  // The bot cannot see the card, so a diff whose git command fails is a deny, not an error card. Herdr's writePage keeps the card.
  const diffs = view.blocks.flatMap((b, n) => (b.type === 'diff' && b.repo ? [n] : []))
  let ran = 0
  let failed
  const run = (command, at) => {
    const n = diffs[ran++]
    try { return runShell(command, at) } catch (e) { failed ??= `at blocks[${n}]: the diff failed: ${first200(e)}`; throw e }
  }
  try {
    rendered = buildPage({ ...view, blocks, cwd: view.cwd ?? resolve(cwd) }, undefined, { run, data: {}, stem: 'index' })
  } catch (e) { return { deny: `cannot render ${rel}: ${first200(e)}` } }
  if (failed) return { deny: failed }
  let warnings = []
  try {
    mkdirSync(dir, { recursive: true })
    if (!existsSync(join(root, '.gitignore'))) put(join(root, '.gitignore'), '*\n')
    // Content names let an unchanged view leave the files alone, avoiding a live card reload.
    const files = new Map([...pictures].filter(([file]) => !existsSync(join(dir, file))))
    const stamp = 'window.__v=' + JSON.stringify(rendered.version)
    let unchanged = false
    try { unchanged = statSync(join(dir, 'index.html')).isFile() && statSync(join(dir, 'index.v.js')).isFile() && readFileSync(join(dir, 'index.v.js'), 'utf8') === stamp } catch { /* first write */ }
    if (!unchanged) {
      files.set('index.html', rendered.html)
      files.set('index.v.js', stamp)
    }
    warnings = writeFolder(dir, files)
    // Pictures an earlier version of this drawing used.
    let names = []
    try { names = readdirSync(dir) } catch (e) { warnings.push(`cleanup retained pictures in ${dir}: ${first200(e)}`) }
    for (const name of names) {
      if (/^p\d+(-before|-after)?-[0-9a-f]{8}(\.[A-Za-z0-9]{1,5})?$/.test(name) && !pictures.has(name)) {
        try { rmSync(join(dir, name), { force: true }) } catch (e) { warnings.push(`cleanup retained ${join(dir, name)}: ${first200(e)}`) }
      }
    }
  } catch (e) { return { deny: `cannot write ${rel}: ${first200(e)}` } }
  const show = `call show_html with path "${rel}", live true and a title.`
  return { result: (existed ? `Updated the page folder ${rel}. A live card of it reloads by itself. Only if this conversation has no card for it, ${show}` : `Wrote the page folder ${rel}. Now ${show}`) + (warnings.length ? ` Warning: ${warnings.join("; ")}` : "") }
}

function themeKey() {
  let theme = null
  try {
    const cfg = join(homedir(), '.config/herdr-app')
    const layout = read(join(cfg, 'shared.json')).layout ?? 'main'
    theme = read(join(cfg, 'layouts/.state', layout + '.json')).theme ?? null
  } catch { /* no readable theme: key on null */ }
  let mode = 'Light'
  try { mode = sh(['defaults', 'read', '-g', 'AppleInterfaceStyle'], { stdio: ['ignore', 'pipe', 'ignore'] }).trim() } catch { /* light mode has no value */ }
  // ponytail: a custom theme file edited in place is not noticed until the theme or appearance changes; add its mtime to the key if that bites.
  return JSON.stringify(theme) + '|' + mode
}

function takeLock(name = 'lock') {
  const lock = path(name)
  const candidate = mkdtempSync(path(name + '-' + process.pid + '-'))
  try {
    writeFileSync(join(candidate, 'owner-' + process.pid), '')
    for (const end = Date.now() + 10000; ; sleep(100)) {
      try { renameSync(candidate, lock); return lock } catch (e) {
        if (!['EEXIST', 'ENOTEMPTY'].includes(e.code) || Date.now() > end) throw e
        try {
          const names = readdirSync(lock)
          if (names.length !== 1 || !/^owner-[1-9][0-9]*$/.test(names[0])) continue
          const owner = names[0]
          const pid = Number(owner.slice(6))
          try { process.kill(pid, 0) } catch (gone) {
            if (gone.code === 'ESRCH') { rmSync(join(lock, owner)); rmdirSync(lock) }
          }
        } catch { /* unknown or replaced owner: leave it */ }
      }
    }
  } finally { rmSync(candidate, { recursive: true, force: true }) }
}

function releaseLock(lock) {
  rmSync(join(lock, 'owner-' + process.pid))
  rmdirSync(lock)
}

// why: mod.open is a toggle and request.json is one file, so two show calls at once would cancel each other without the lock.
// Returns whether the helper acknowledged in time; false also when the lock or the helper mod is unavailable.
function askHelper(key, theme, floats) {
  let lock
  try { lock = takeLock() } catch { return false }
  try {
    const id = process.pid + '-' + Date.now()
    put(path('request.json'), JSON.stringify({ id, key, theme, floats }))
    for (let attempt = 0; attempt < 2; attempt++) {
      try { sh(['herdr-app', 'do', 'mod.open', '--name', 'forge-show'], { timeout: 3000 }) } catch { return false }
      for (const end = Date.now() + (Number(process.env.FORGE_SHOW_ACK_MS) || 3000); Date.now() < end; sleep(100)) {
        try { if (read(path('ack.json')).id === id) return true } catch { /* not written yet */ }
      }
    }
    return false
  } finally { try { releaseLock(lock) } catch { /* another process cleared it as stale */ } }
}

const terminalsOf = (ls) => ls.spaces.flatMap((s) => s.tabs.flatMap((t) => t.terminals))

function split(direction, pane, argv) {
  const r = herdr('pane.split', '--direction', direction, '--pane', pane, '--argv', JSON.stringify(argv))
  if (r.error || typeof r.terminal !== 'string') throw new Error(r.error ?? 'pane.split returned no terminal')
  return r
}

function open(view) {
  const bad = specError(view)
  if (bad) return { deny: bad }
  const terminal = view.terminal ?? process.env.HC_TERMINAL_ID
  if (!terminal) return { deny: 'forge show needs the Herdr desktop app (HC_TERMINAL_ID is not set).' }
  let terminals = []
  try { terminals = terminalsOf(JSON.parse(sh(['herdr-app', 'ls']))) } catch { /* handled below */ }
  const me = terminals.find((t) => t.terminal === terminal)
  if (!me) return { deny: "forge show could not find this session's pane in the Herdr app." }
  try { ensureWatcher() } catch { /* the next session start or show call tries again */ }
  const { page, logs, asks } = plan(view)

  const stem = stemOf(terminal, view.pane)
  const cwd = view.cwd ?? process.cwd()
  const alive = (p) => p && terminals.some((t) => t.terminal === p.terminal && t.pane === p.pane)
  // A page terminal hidden by the Mac's watcher (show.mjs watch) runs with no pane, so it is not in herdr-app ls.
  // 'alive' (in ls), 'yes' (hidden), 'no' (none or gone), or 'unknown' (hc could not say: never replace or end it).
  const pageState = (p) => !p ? 'no' : alive(p) ? 'alive' : typeof p.terminal === 'string' ? runs(p.terminal, ['serve', stem]) : 'no'
  let panes = {}
  try { panes = { ...read(path(stem + '.json')).panes } } catch { /* first show of this pane */ }
  mkdirSync(DIR(), { recursive: true })
  // A person who closes a question window instead of answering leaves its snapshot behind.
  for (const name of readdirSync(DIR())) {
    if (!name.startsWith(stem + '.ask-') || !name.endsWith('.json')) continue
    try { if (Date.now() - statSync(path(name)).mtimeMs > 24 * 3600 * 1000) rmSync(path(name)) } catch { /* gone already */ }
  }
  const stored = { ...view, terminal, cwd, panes, stamp: Math.max(Date.now(), (() => { try { return Number(read(path(stem + '.json')).stamp) + 1 || 0 } catch { return 0 } })()) }

  const key = themeKey()
  let current = false
  try { current = read(path('theme.json')).key === key } catch { /* missing */ }
  const floats = []
  const snapshots = []
  let floatsOpen
  try {
    for (const n of asks) {
      const file = resolve(path(`${stem}.ask-${stored.stamp}-${n}.json`))
      put(file, JSON.stringify({ pane: view.pane, title: view.title, terminal, block: view.blocks[n] }))
      snapshots.push(file)
      const { address } = JSON.parse(sh(['hc', 'run', '--bg', '--json', '--no-notify', '--rm', 'node', SELF, 'pick', file]))
      floats.push({ terminal: address, key: 'show-' + address, width: 640, height: 320 })
    }
    const acked = current && !floats.length ? true : askHelper(key, !current, floats)
    floatsOpen = acked || !floats.length
    // A picker that died after being floated means the window never showed: hc get fails if its terminal is gone.
    for (const f of floats) sh(['hc', 'get', f.terminal], { stdio: 'ignore' })
  } catch { floatsOpen = false }
  let note = ''
  if (!floatsOpen) {
    for (const f of floats) try { sh(['hc', 'kill', f.terminal]) } catch { /* it may be gone already */ }
    for (const file of snapshots) rmSync(file, { force: true })
    if (!page.length && !logs.length) return { deny: 'forge show could not open the question window (is the forge-show helper mod installed? run scripts/install-herdr-mod.sh).' }
    note = ' The question window could not be opened (is the forge-show helper mod installed? run scripts/install-herdr-mod.sh).'
  }

  let opened = false
  const created = []
  try {
    const state = pageState(panes.page)
    if (page.length) {
      if (state === 'no') {
        panes.page = split(view.placement ?? 'right', me.pane, ['node', SELF, 'serve', stem, String(stored.stamp)])
        created.push(panes.page.terminal)
        opened = true
      } else if (state === 'unknown') note += ' Could not check its page pane; it may be hidden.'
    } else if (state === 'alive') {
      const closed = herdr('pane.close', '--pane', panes.page.pane)
      if (closed.error) throw new Error(closed.error)
      delete panes.page
    } else if (state === 'yes') {
      sh(['hc', 'kill', panes.page.terminal])
      delete panes.page
    }
    for (const k of Object.keys(panes).filter((k) => k.startsWith('log'))) {
      if (alive(panes[k])) { const closed = herdr('pane.close', '--pane', panes[k].pane); if (closed.error) throw new Error(closed.error) }
      delete panes[k]
    }
    for (const n of logs) {
      panes['log' + n] = split('down', me.pane, ['node', SELF, 'log', stem, String(n), String(stored.stamp)])
      created.push(panes['log' + n].terminal)
      opened = true
    }
    const publication = takeLock(stem + '.lock')
    try {
      const files = new Map()
      if (page.length) {
        let themeFile
        try { themeFile = read(path('theme.json')) } catch {}
        const rendered = buildPage(stored, themeFile, { data: {} })
        let unchanged = false
        try { unchanged = existsSync(path(stem + '.html')) && readFileSync(path(stem + '.v.js'), 'utf8') === 'window.__v=' + JSON.stringify(rendered.version) } catch {}
        if (!unchanged) { files.set(stem + '.html', rendered.html); files.set(stem + '.v.js', 'window.__v=' + JSON.stringify(rendered.version)) }
      }
      files.set(stem + '.json', JSON.stringify({ ...stored, panes }))
      const warnings = writeFolder(DIR(), files)
      if (warnings.length) note += ' Warning: ' + warnings.join('; ')
    } finally { try { releaseLock(publication) } catch (e) { note += ' Warning: publication lock cleanup: ' + first200(e) } }
  } catch (e) {
    for (const terminal of [...created, ...floats.map((f) => f.terminal)]) try { sh(['hc', 'kill', terminal]) } catch {}
    for (const file of snapshots) rmSync(file, { force: true })
    return { deny: `forge show could not open the pane: ${first200(e)}` }
  }
  if (!page.length && !logs.length) return { result: "Asked in a floating window; the answer arrives as the person's next message. They click the window first." + note }
  try { herdr('pane.focus', '--terminal', terminal) } catch { /* focus is a nicety */ }
  return { result: (opened ? `Opened the ${view.pane} pane beside this session.` : `Updated the ${view.pane} pane.`) + (asks.length && floatsOpen ? ' Also asked a question in a floating window.' : '') + note }
}

async function awaitView(stem, expected, latest = false) {
  if (expected === undefined) return
  for (const end = Date.now() + 60000; Date.now() < end;) {
    let stamp
    try { stamp = Number(read(path(stem + '.json')).stamp) } catch {}
    if (stamp >= Number(expected)) { if (!latest && stamp !== Number(expected)) throw new Error('view superseded'); return }
    await new Promise((done) => setTimeout(done, 50))
  }
  throw new Error('page publication timed out')
}

async function serve(stem, expected) {
  await awaitView(stem, expected, true)
  const file = path(stem + '.html')
  const child = spawn('terminal-browser', ['open', file], {
    stdio: 'inherit',
    env: env(),
  })
  child.on('exit', (code) => stop(code ?? 0))
  child.on('error', async () => {
    console.log(`forge show: terminal-browser is not installed (brew install …); the page is at ${file}`)
    await enter()
    process.exit(1)
  })
  let stamp, data = {}, lastRun = {}, busy = false
  const commands = new Set()
  let ending = false
  const stop = (code = 0) => {
    if (ending) return
    ending = true; child.kill()
    const waits = [...commands].map((command) => new Promise((done) => { command.once('close', done); try { process.kill(-command.pid, 'SIGKILL') } catch {} }))
    Promise.all(waits).then(() => process.exit(typeof code === 'number' ? code : 0))
  }
  process.on('SIGTERM', stop); process.on('SIGHUP', stop)
  const run = (command, cwd) => new Promise((done, fail) => {
    const proc = spawn('sh', ['-c', command], { cwd, env: env(), detached: true, stdio: ['ignore', 'pipe', 'pipe'] })
    commands.add(proc)
    proc.stdout.setEncoding('utf8'); proc.stderr.setEncoding('utf8')
    let output = '', stderr = '', size = 0, error
    const kill = (why) => { error = why; try { process.kill(-proc.pid, 'SIGKILL') } catch {} }
    const timer = setTimeout(() => kill(new Error('command timed out')), 20000)
    proc.stdout.on('data', (bytes) => { size += Buffer.byteLength(bytes); if (size > 8 << 20) kill(new Error('command output too large')); else output += bytes })
    proc.stderr.on('data', (bytes) => { stderr = (stderr + bytes).slice(0, 200); size += Buffer.byteLength(bytes); if (size > 8 << 20) kill(new Error('command output too large')) })
    proc.on('error', (e) => { error = e })
    proc.on('close', (code) => { clearTimeout(timer); commands.delete(proc); error || code !== 0 ? fail(error ?? new Error(stderr || 'command exited ' + code)) : done(output) })
  })
  const tick = async () => {
    if (busy || ending) return
    busy = true
    try {
      let view
      try { view = read(path(stem + '.json')) } catch { return }
      const changed = view.stamp !== stamp
      if (changed) { stamp = view.stamp; data = {}; lastRun = {} }
      const ids = due(view, lastRun, Date.now())
      view.blocks.forEach((b, n) => { if (b.type === 'diff' && b.repo && lastRun[n] === undefined) ids.push(n) })
      if (!ids.length && !changed) return
      await Promise.all(ids.map(async (id) => {
        const block = view.blocks[id]
        try {
          const output = await run(block.type === 'diff' ? diffCommand(block) : block.command, view.cwd)
          data[id] = block.type === 'diff' ? { patch: output } : rowsFrom(JSON.parse(output))
        } catch (e) { data[id] = { error: first200(e) } }
        lastRun[id] = Date.now()
      }))
      const publication = takeLock(stem + '.lock')
      try {
        try { if (read(path(stem + '.json')).stamp !== stamp) return } catch { return }
        writePage(stem, view, data)
      } finally { try { releaseLock(publication) } catch (e) { console.error('publication lock cleanup: ' + first200(e)) } }
    } finally { busy = false }
  }
  setInterval(() => { void tick().catch((e) => console.error(first200(e))) }, 1000)

}

async function log(stem, n, expected) {
  await awaitView(stem, expected)
  const view = read(path(stem + '.json'))
  const block = view.blocks[n]
  try { process.chdir(view.cwd) } catch { /* run from where we are */ }
  if (!block.every) {
    const r = spawnSync('sh', ['-c', block.command], { stdio: 'inherit' })
    console.log(`[exited ${r.status ?? r.signal}] press enter to close`)
    return enter()
  }
  for (;; sleep(block.every * 1000)) {
    const r = spawnSync('sh', ['-c', block.command], { encoding: 'utf8', timeout: 20000, maxBuffer: 8 << 20 })
    const out = (r.stdout ?? '').trimEnd().split('\n').slice(-(block.lines ?? 40)).join('\n')
    process.stdout.write('\x1b[2J\x1b[H' + out + '\n' + (r.stderr ?? '') + (r.error ? r.error.message + '\n' : ''))
  }
}

async function choose(block, header, preview, own) {
  const args = ['--reverse', '--delimiter=\t', '--with-nth=2..', '--header', header, ...(preview ? ['--preview', preview, '--preview-window', 'right,50%'] : [])]
  const r = await new Promise((done) => {
    const child = spawn('fzf', args, { stdio: ['pipe', 'pipe', 'inherit'], env: env() }); own(child)
    let stdout = '', error
    child.stdout.on('data', (bytes) => { stdout = (stdout + bytes).slice(0, 65536) })
    child.stdin.on('error', () => {})
    child.on('error', (e) => { error = e })
    child.on('close', (status) => { own(undefined); done({ status, stdout, error }) })
    child.stdin.end(pickerRows(block).join('\n'))
  })
  if (!r.error) return r.status === 0 ? pickedFrom(block, r.stdout) : undefined
  console.log(header)
  block.options.forEach((o, i) => console.log(`${i + 1}) ${plain(o.label)}`))
  const answer = (await enter()).trim()
  return /^\d+$/.test(answer) ? block.options[Number(answer) - 1] : undefined
}

async function pick(file) {
  const view = read(file)
  let child
  const cleanup = () => rmSync(file, { force: true })
  const stop = () => { cleanup(); if (child && child.exitCode === null) { child.once('close', () => process.exit(0)); child.kill() } else process.exit(0) }
  process.on('SIGTERM', stop); process.on('SIGHUP', stop)
  try {
    const block = view.block
    const confirm = block.type === 'confirm'
    const options = confirm ? [{ label: block.confirm_label ?? 'Confirm' }, { label: 'Cancel' }] : block.options
    const preview = !confirm && options.some((o) => o.preview) && 'node ' + shq(SELF) + ' preview ' + shq(file) + ' {1}'
    const chosen = await choose({ options }, pickerHeader(view, block), preview, (c) => { child = c })
    if (!chosen) return
    try { sh(['hc', 'send', view.terminal, answerText(view.pane, block, confirm ? { confirmed: chosen === options[0] } : chosen)]) } catch (e) {
      console.log(first200(e))
      await enter()
    }
  } finally { cleanup(); process.off('SIGTERM', stop); process.off('SIGHUP', stop) }
}

export async function main([cmd, ...args]) {
  if (cmd === 'open' || cmd === 'page') {
    const file = cmd === 'page' ? args[0] : undefined
    let text
    try { text = readFileSync(file || 0, 'utf8') } catch { return console.log(JSON.stringify({ deny: `cannot read ${file || 'the view on stdin'}.` })) }
    let view
    try { view = JSON.parse(text) } catch { return console.log(JSON.stringify({ deny: 'the view is not valid JSON.' })) }
    console.log(JSON.stringify(cmd === 'open' ? open(view) : pageFolder(view)))
  } else if (cmd === 'serve') await serve(args[0], args[1])
  else if (cmd === 'log') await log(args[0], Number(args[1]), args[2])
  else if (cmd === 'hidden') console.log('yes')
  else if (cmd === 'mirror') await mirror(args[0], args[1], args[2])
  else if (cmd === 'watch') { if (args[0] === '--ensure') console.log(ensureWatcher()); else await watch() }
  else if (cmd === 'pick') await pick(args[0])
  else if (cmd === 'preview') {
    const options = read(args[0]).block.options
    if (/^\d+$/.test(args[1]) && options[args[1]]?.preview) console.log(options[args[1]].preview)
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main(process.argv.slice(2)).catch((e) => { console.error(e?.message ?? e); process.exit(1) })
}

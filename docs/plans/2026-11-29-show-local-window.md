# Plan: show pages from remote machines in a local floating window

- **Goal:** a show page served on another Herdr machine (mbp-dev) shows on the Mac in a local floating window running terminal-browser, so hover, scroll and updates never flicker. The remote pane is parked.
- **Design:** `docs/decisions/2026-11-29-show-local-window.md`
- **Branch:** `feat/show-local-window`, already checked out at `~/.herdr/worktrees/forge/feat-show-local-window`. Run every command from there.
- **Whole-feature verify:** `node --test show/*.test.mjs && bash hooks/session-start.test.sh && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && node --experimental-strip-types --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))' && bash -n scripts/install-herdr-mod.sh && herdr-app check herdr/mods/forge-show`

## Facts this plan relies on (verified live on 2026-11-29; don't re-derive them)

- **Events:** `hc events --json` on the Mac prints one snapshot line (`{"channel":…,"seq":…,"terminals":[…]}`, each terminal with `address`, `argv`, `state`), then one JSON-RPC line per change, including terminals on other machines. A new remote terminal is `{"jsonrpc":"2.0","method":"event","params":{"type":"created","terminal":"mbp-dev/t121","seq":…,"data":{"address":"mbp-dev/t121","argv":["node","…/show.mjs","serve","<stem>"],…}}}`, where `data` is an object. `hc events` ends only when the core does.
- **Remote reads:** `hc exec --on <machine> sh -c 'cat "$HOME/.cache/forge/show/$1"' sh <name>` prints the remote file byte for byte (sha matched) in about 60 ms, and exits non-zero when cat fails. `sh -c 'base64 < "$1"' sh <path>` and `sh -c 'exec node "$1" parks' sh <script>` work the same way. `node` is on that PATH.
- **`hc get <t> --json`:**
  - A known terminal prints JSON on stdout with `state` (`"live"` while running), `argv`, `exit_code` and `finished_ms` (both `null` while it runs).
  - An unknown one exits 3 and prints `{"error":{"kind":"not_found",…}}` on **stderr**.
  - `<t>` may be an address (`t7`, `mbp-dev/t7`) or a terminal name (`hc --help`: "<t> is an address like t7 or t1b, or a name"), for `get`, `kill` and the rest.
- **`hc run`:**
  - `--name <n>` must be unique among live terminals (`hc run --help`), so a second `hc run --name forge-show-watch` fails while one runs.
  - A terminal started with `hc run` ends when its parent's program ends, unless it's given `--outlive-parent`.
- **Parking:** `herdr-app do terminal.park --terminal mbp-dev/tN` keeps the terminal running and removes its pane from both machines' `herdr-app ls`. It prints `{"pending":true,…}`.
- **Overlay layout:** an overlay `window` accepts `layout: { id, type: "column", children: [ { id, type: "block", size: { px: 28 }, content: { mod, props } }, { id, type: "block", content: { terminal } } ] }`. The mod block renders as a header above the terminal (probe screenshot). When the terminal ends, the window closes by itself. `overlay.close` can't target a window by name.
- **Giving a pane back:** `herdr-app do terminal.keep --terminal mbp-dev/tN` on a parked remote terminal gives it a pane again in its own space, and prints `{"pane":"mbp-dev/p…"}`. Parking a split pane (the show layout) removed it within 1 s.
- **The herdr mod API** is in `~/.config/herdr-app/herdr.d.ts` (outside the repo):
  - `hc(args)` → `Promise<{code, stdout, stderr}>` (`:4-8`, `:17`); `run(name, args)` (`:99`).
  - `OverlaySpec` (`:411-441`): `keep` reopens a kept window on next start; `closeOverlay(id)` (`:446`) keeps a kept window closed.
  - Mods of an overlay layout get `props().overlay`.
  - `theme()` (`:346`) returns colours by name: `foreground`, `muted`, `border`, `hover`, `chrome`, ….
  - `agent.focus {terminal}` shows an agent and switches space (`herdr-app commands`).
- **gpui** (`/Users/jasonrosoff/Code/forge/herdr/mods/forge-show/gpui-kit.d.ts`, gitignored; copy it into the worktree for hints): `rounded_md`, `text_xs`, `text_color`, `cursor_pointer`, `min_w`, `truncate`, `border_b_1`, `border_color`, `items_center`, `flex_1`, `size_full`, `h_flex` and `hover(fn)` (`:1316`) exist. Clickable elements carry `.id(...)`, as in `herdr/mods/forge/main.js:414-418`.
- **Agent addresses:** a stored view's `terminal` can already be machine-qualified (`blocks.mjs:137`; `stemOf('mbp-dev/T2', …)` test at `show.test.mjs:14`).
- **Doc files:** `CLAUDE.md` in this checkout is only `@AGENTS.md`. Repo docs live in `AGENTS.md` and `README.md`.

## Shared contracts

- **Floats in `request.json`** (forge-show helper): `{ terminal, key, width, height, keep?: boolean, header?: { title: string, agent: string|null, serve: string, mirror: string } }`. Without `header` the helper behaves exactly as today. `width`/`height` may be a share up to 1.
- **CLI:**
  - `node show/show.mjs parks` prints `yes`: this copy's `open` understands parked page terminals.
  - `node show/show.mjs mirror <machine> <stem> <serve>` runs a local terminal for one remote page. `<serve>` is the machine-qualified address of the remote serve terminal.
  - `node show/show.mjs watch <version>` is the watcher.
  - `node show/show.mjs watch --ensure` starts or replaces the watcher, prints `off|running|started` and exits.
- **Files** (`<DIR>` = `FORGE_SHOW_DIR` or `~/.cache/forge/show`, the same as `DIR()` in `show.mjs:18`):
  - `<DIR>/watch-on` is the marker.
  - `<DIR>/remote/<machine>/<stem>.html|.v.js|<stem>-pic-<hash>.<ext>` is the local copy of a remote page.
  - `<DIR>/remote/<machine>/<stem>.parked` holds `{serve, script}`. The watcher writes it just before parking a pane, and removes it if the park fails. The mirror removes it only once the page is settled (its serve ended, was ended, or got its pane back). `recover()` reopens a window for any record whose serve still runs without a mirror.
  - `<DIR>/remote/<machine>/<stem>.ready` is written by the mirror once terminal-browser has spawned. The watcher parks only after seeing it.
- **Watcher terminal name:** `forge-show-watch`. The version is `package.json`'s `version`.
- **`runs(t, words)` in `show.mjs`:**
  - `'yes'` while terminal `t` runs a program whose argv holds every word;
  - `'no'` when hc says it's gone, it has finished, or its id now runs something else;
  - `'unknown'` when hc couldn't say.

  The same three-way check, as `check()`, is in the forge-show mod.

## Task 1

**forge-show helper: header floats and the header view**

- **Exists because:** the watcher needs a window with Show workspace / Close above the page. Today the helper only floats a bare terminal (`herdr/mods/forge-show/main.js:23`).
- **Model:** sonnet
- **Files:** `herdr/mods/forge-show/main.js`
- **Produces:** the float contract above, and the header view, rendered when `props().header` is set.
- **Follows:** the float loop at `main.js:21-24`, and the button pattern at `herdr/mods/forge/main.js:414-418`:
  - `.id(...)`;
  - `on_mouse_down("left", … stop_propagation())` before `on_click`, because a press a window's mod doesn't stop drags the window.
- **Lifecycle names:** never name a View method `close`, since Herdr calls it as a lifecycle hook (`docs/learnings.md:14`). The Close action is `endPage`.

Steps (there are no unit tests for this mod; verification is live):

1. Replace everything below the file's header comment with the code below. Extend the comment with one sentence: "With `props().header` it is instead the header of a remote show window (show.mjs watch): the page title, Show workspace and Close."

```js
import { View, div, h_flex } from "gpui-kit";
import { checking, props, openOverlay, closeOverlay, readTextFile, writeTextFile, home, theme, settings, run, hc } from "herdr";
const DIR = `${home()}/.cache/forge/show`;
// writeTextFile(path, text, expected) rejects unless expected is the file's current content (null creates)
const put = async (path, text) => writeTextFile(path, text, await readTextFile(path));
// A remote show window (show.mjs watch): a header block above the local mirror terminal.
const layoutOf = (f) => {
  if (!f.header || typeof f.header !== "object") return { type: "block", content: { terminal: f.terminal } };
  return { id: "root", type: "column", children: [
    { id: "head", type: "block", size: { px: 28 }, content: { mod: "forge-show", props: { header: f.header } } },
    { id: "body", type: "block", content: { terminal: f.terminal } },
  ] };
};
// "yes" while terminal t runs a program whose argv holds every word; "no" once hc says it is gone, finished or
// reused; "unknown" when hc could not say (its machine unreachable). Same rule as show.mjs runs().
const check = async (t, words) => {
  let r;
  try { r = await hc(["get", String(t), "--json"]); } catch { return "unknown"; }
  let g;
  try { g = JSON.parse(r.code === 0 ? r.stdout : r.stderr); } catch { return "unknown"; }
  if (g?.error) return g.error.kind === "not_found" ? "no" : "unknown";
  if (g.exit_code != null || g.finished_ms != null) return "no";
  return g.state === "live" && Array.isArray(g.argv) && words.every((w) => g.argv.includes(w)) ? "yes" : "no";
};
// Close: the remote page first (like closing a local page pane), then the mirror. A machine that cannot be reached
// keeps the window: closing it would strand a parked page nobody can see.
const endPage = async (h) => {
  const serve = await check(h.serve, ["serve"]);
  if (serve === "unknown") return;
  if (serve === "yes" && (await hc(["kill", String(h.serve)])).code !== 0) return;
  if ((await check(h.mirror, ["mirror", h.serve])) === "yes") await hc(["kill", String(h.mirror)]);
  closeOverlay(props().overlay);
};
export default class ForgeShow extends View {
  init(_p, cx) {
    const h = props()?.header;
    if (h) {
      // A kept window reopens after a restart: its mirror may be gone, or its id reused by another program.
      cx.spawn(async () => { if (!checking() && (await check(h.mirror, ["mirror", h.serve])) === "no") closeOverlay(props().overlay); });
      return;
    }
    cx.spawn(async () => {
      if (checking()) return; // `herdr-app check` runs init() for real: don't act on a stale request.json
      let id = "";
      try {
        const req = JSON.parse((await readTextFile(`${DIR}/request.json`)) ?? "{}");
        id = String(req.id ?? "");
        if (req.theme) {
          try { await put(`${DIR}/theme.json`, JSON.stringify({ key: req.key ?? "", theme: theme(), settings: settings() })); } catch (e) { }
        }
        for (const f of Array.isArray(req.floats) ? req.floats : []) {
          if (typeof f?.terminal !== "string") continue;
          openOverlay({ kind: "window", key: String(f.key ?? f.terminal), keep: f.keep === true, layout: layoutOf(f), width: f.width ?? 640, height: f.height ?? 320 });
        }
      } catch (e) { /* a bad request draws nothing; the script falls back to its default palette */ }
      try { await put(`${DIR}/ack.json`, JSON.stringify({ id })); } catch (e) { }
      if (props()?.overlay) closeOverlay(props().overlay); // only this overlay, by its captured id (docs/learnings.md:14)
    });
  }
  render() {
    const h = props()?.header;
    if (!h) return div();
    const c = theme();
    const button = (id, label, act) => div().id(id).px(8).py(2).rounded_md().text_xs().text_color(c.foreground).cursor_pointer().hover((s) => s.bg(c.hover))
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((_e, cx) => { cx.stop_propagation(); Promise.resolve(act()).catch(() => {}); })
      .child(label);
    let row = h_flex().size_full().px(10).gap(6).items_center().bg(c.chrome).border_b_1().border_color(c.border)
      .child(div().flex_1().min_w(0).truncate().text_xs().text_color(c.muted).child(String(h.title ?? "")));
    if (typeof h.agent === "string") row = row.child(button("show-workspace", "Show workspace", () => run("agent.focus", { terminal: h.agent })));
    return row.child(button("show-close", "Close", () => endPage(h)));
  }
}
```

**Verify:**
- `herdr-app check herdr/mods/forge-show` passes.
- A `check` pass doesn't prove render (`docs/learnings.md:39`), so do the live render below. `~/.config/herdr-app/mods/forge-show` is a symlink to the main checkout; repoint it for the check and restore it after, even on failure. The helper re-reads its code on every `mod.open`.
  - If the window shows no header, restart Herdr and rerun before changing code (`docs/learnings.md:25`, `:40`).
  - Make no show calls while it runs: the probe writes `request.json` without the lock.

```bash
WT=~/.herdr/worktrees/forge/feat-show-local-window; L=~/.config/herdr-app/mods/forge-show; OLD=$(readlink "$L")
ln -sfn "$WT/herdr/mods/forge-show" "$L"
T=$(hc run --bg --json --no-notify --rm sh -c 'echo mirror-body; sleep 120' | jq -r .address)
mkdir -p ~/.cache/forge/show
printf '%s' "{\"id\":\"probe\",\"key\":\"\",\"theme\":false,\"floats\":[{\"terminal\":\"$T\",\"key\":\"show-probe\",\"keep\":false,\"width\":520,\"height\":300,\"header\":{\"title\":\"Probe page\",\"agent\":\"$HC_TERMINAL_ID\",\"serve\":\"$T\",\"mirror\":\"$T\"}}]}" > ~/.cache/forge/show/request.json
herdr-app do mod.open --name forge-show; sleep 2; herdr-app shot /tmp/forge-show-header.png; herdr-app status | jq -c .overlays
hc kill "$T"; sleep 2; herdr-app status | jq -c .overlays; ln -sfn "$OLD" "$L"
```

Expected:
- `overlays` lists `"layout"` while the probe runs, then `[]` after the kill.
- `/tmp/forge-show-header.png` shows a window headed "Probe page", with Show workspace and Close, above "mirror-body".
- Clicking the buttons and a restart with a kept window are human checks (`docs/learnings.md:41`); Task 6 lists them for the PR.

## Task 2

**Remote `show open`: a parked page terminal still counts as open; `parks`; `runs()`**

- **Exists because:** once the Mac parks the remote pane, it's missing from `herdr-app ls`. `alive()` (`show/show.mjs:268`) then says the page is gone, so the next show call would split a second pane and serve.
- **Model:** sonnet
- **Files:** `show/show.mjs`, `show/show.test.mjs`
- **Produces:** `hcGet`, `runs` (used by Tasks 3-4), the `parks` subcommand (used by Task 4), and parked handling in `open`.
- **Follows:** the `rig` helper (`show/show.test.mjs:101-113`) and the stale-pane tests at `:143` and `:174`.

Steps:

1. **Tests first.** Add `runs` to the import line at `show.test.mjs:9`, then add after the test at `:174`:

```js
// rig, with `hc get <t> --json` printing `get`: the page terminal parked (running, no pane in herdr-app ls).
const parkedRig = (get) => {
  const t = rig(`echo '{"pane":"p2","terminal":"t2"}'`)
  const bin = t.env.FORGE_SHOW_PATH_FIRST
  writeFileSync(join(bin, 'hc'), `#!/bin/sh\necho "hc $*" >> '${join(bin, 'log')}'\nif [ "$1" = get ]; then echo '${JSON.stringify(get)}'; fi\nif [ "$1" = run ]; then echo '{"address":"t9"}'; fi\n`)
  return t
}
const parkedServe = { state: 'live', argv: ['node', '/x/show.mjs', 'serve', 't1-chk'], exit_code: null, finished_ms: null }
const seedParked = (t) => writeFileSync(join(t.dir, 't1-chk.json'), JSON.stringify({ panes: { page: { pane: 'pGone', terminal: 't7' } } }))

test('open writes to a parked page terminal and opens no second pane', () => {
  const t = parkedRig(parkedServe)
  t.theme(); seedParked(t)
  const r = open(stats, t.env)
  assert.equal(JSON.parse(r.stdout).result, 'Updated the chk pane.')
  assert.doesNotMatch(t.calls(), /pane\.split/)
  assert.ok(existsSync(join(t.dir, 't1-chk.html')))
  assert.deepEqual(JSON.parse(readFileSync(join(t.dir, 't1-chk.json'), 'utf8')).panes.page, { pane: 'pGone', terminal: 't7' })
})

test('open does not take a reused terminal id running something else for a parked page', () => {
  const t = parkedRig({ ...parkedServe, argv: ['/bin/zsh', '-l'] })
  t.theme(); seedParked(t)
  open(stats, t.env)
  assert.equal(t.calls().match(/do pane\.split/g)?.length, 1)
})

test('open ends a parked page terminal when the view has no page blocks', () => {
  const t = parkedRig(parkedServe)
  t.theme(); seedParked(t)
  open(logOnly, t.env)
  assert.match(t.calls(), /hc kill t7\n/)
  assert.doesNotMatch(t.calls(), /pane\.close --pane pGone/)
  assert.equal(JSON.parse(readFileSync(join(t.dir, 't1-chk.json'), 'utf8')).panes.page, undefined)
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

test('parks says this copy understands parked page terminals', () => {
  assert.equal(spawnSync('node', [SHOW, 'parks'], { encoding: 'utf8' }).stdout.trim(), 'yes')
})
```

   Run `node --test show/*.test.mjs`. The reused-id test already passes; the others fail.

2. **Implement in `show/show.mjs`**, after `put` (`:52-58`):

```js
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
```

   In `open`, right after the `alive` line (`:268`). `stem` is declared at `:266`.

```js
  // A page terminal parked by the Mac's watcher (show.mjs watch) runs with no pane, so it is not in herdr-app ls.
  const parked = (p) => Boolean(p) && !alive(p) && typeof p.terminal === 'string' && runs(p.terminal, ['serve', stem]) === 'yes'
```

   Replace the page branch (`:309-318`) with:

```js
    if (page.length) {
      writePage(stem, stored, {})
      if (!alive(panes.page) && !parked(panes.page)) {
        panes.page = split(view.placement ?? 'right', me.pane, ['node', SELF, 'serve', stem])
        opened = true
      }
    } else if (alive(panes.page)) {
      herdr('pane.close', '--pane', panes.page.pane)
      delete panes.page
    } else if (parked(panes.page)) {
      sh(['hc', 'kill', panes.page.terminal])
      delete panes.page
    }
```

   In `main` (`:411-426`), add `else if (cmd === 'parks') console.log('yes')` before the `pick` branch.

   Existing tests are unaffected: the `rig` fake `hc get` prints nothing and exits 0, which parses as `{}`, so `runs` says `'unknown'` and `parked` is false.

**Verify:** `node --test show/*.test.mjs` (all pass).

## Task 3

**`show.mjs mirror`: a local copy of one remote page**

- **Exists because:** the floating window needs a local terminal-browser on a local file that stays in step with the remote page. A local terminal-browser is what removes the remote frames.
- **Model:** sonnet
- **Files:** `show/show.mjs`, `show/page.mjs` (export `fileUrl`), `show/show.test.mjs`
- **Consumes:** `runs` (Task 2), and the remote files written by `writeStamped` (`show.mjs:137-142`), where `.html` is written before `.v.js`.
- **Produces:** `remoteRead(machine, name)` (used by Task 4), `localPictures(html, fetch, dir, prefix)`, `mirror(...)`.
- **Follows:**
  - `serve()` (`show.mjs:337-367`) for the terminal-browser child and its error message;
  - `put()` (`:52`) for atomic writes;
  - `bring()` and `pageFolder`'s picture pruning (`:146-154`, `:200-202`) for content-named pictures.

Steps:

1. **Export `fileUrl`.** In `show/page.mjs:50`, change `const fileUrl =` to `export const fileUrl =`. Change `show.mjs:14` to `import { palette, pageBlocks, pageHtml, fileUrl } from './page.mjs'`.

2. **Tests first.** Add `localPictures` to the import at `show.test.mjs:9`.

```js
test('localPictures copies image and compare pictures from the remote machine and leaves other text alone', () => {
  const dir = tmp()
  const html = '{"type":"image","url":"file:///remote/a%20b%2523.png"}{"before":"file:///remote/a%20b%2523.png","after":"file:///remote/gone.png"}{"text":"see file:///remote/x.png","url":"https://x/y.png"}'
  const fetched = []
  const out = localPictures(html, (p) => { fetched.push(p); if (p.endsWith('gone.png')) throw new Error('no'); return Buffer.from('PNG') }, dir, 't5-chk')
  assert.deepEqual(fetched, ['/remote/a b%23.png', '/remote/gone.png'])
  const [pic] = readdirSync(dir)
  assert.match(pic, /^t5-chk-pic-[0-9a-f]{12}\.png$/)
  assert.equal(readFileSync(join(dir, pic), 'utf8'), 'PNG')
  assert.ok(out.includes(`"url":"file://${join(dir, pic)}"`) && out.includes(`"before":"file://${join(dir, pic)}"`))
  assert.ok(out.includes('"after":"file:///remote/gone.png"')) // unreadable: keeps its URL
  assert.ok(out.includes('see file:///remote/x.png')) // not a picture field: untouched
})

// A Mac with fake hc, herdr-app and terminal-browser for `show.mjs mirror mbp t5-chk mbp/t5`; mbp's show folder is
// `remote`. o.get(remote): the shell for `hc get` ($n counts calls); o.browser: terminal-browser's script; o.parked: a park record.
const mirrorRig = (o = {}) => {
  const dir = tmp(), bin = tmp(), remote = tmp(), log = join(bin, 'log')
  const pic = join(remote, 'p.png'); writeFileSync(pic, 'PNG')
  writeFileSync(join(remote, 't5-chk.html'), `<p>v1</p>{"url":"file://${pic}"}`)
  writeFileSync(join(remote, 't5-chk.v.js'), 'window.__v="v1"')
  const local = join(dir, 'remote', 'mbp')
  mkdirSync(local, { recursive: true })
  if (o.parked) writeFileSync(join(local, 't5-chk.parked'), JSON.stringify({ serve: 'mbp/t5', script: '/r/show/show.mjs' }))
  const fake = (name, body) => { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755) }
  // exec --on m sh -c <script> sh <arg>: $6 is the script, $8 the argument.
  fake('hc', `echo "hc $*" >> '${log}'
case "$1" in
exec) case "$6" in *base64*) base64 < "$8" ;; *) cat '${remote}'/"$8" ;; esac ;;
get) n=$(cat '${bin}/n' 2>/dev/null || echo 0); n=$((n+1)); echo $n > '${bin}/n'
  ${o.get ? o.get(remote) : `echo '{"state":"live","argv":["node","x","serve","t5-chk"],"exit_code":null,"finished_ms":null}'`} ;;
esac`)
  fake('herdr-app', `echo "$*" >> '${log}'\necho '{"pane":"p5"}'`)
  fake('terminal-browser', o.browser ?? 'exec sleep 30') // exec: a killed sh must not leave sleep holding the test's stdout pipe
  const env = { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin }
  const args = [SHOW, 'mirror', 'mbp', 't5-chk', 'mbp/t5']
  return {
    remote, local, bin, record: join(local, 't5-chk.parked'), ready: join(local, 't5-chk.ready'),
    calls: () => (existsSync(log) ? readFileSync(log, 'utf8') : ''),
    run: () => spawnSync('node', args, { encoding: 'utf8', timeout: 20000, env }),
    start: () => spawn('node', args, { stdio: 'ignore', env }),
  }
}
const waitFor = async (check, ms = 5000) => { for (const end = Date.now() + ms; !check() && Date.now() < end;) await new Promise((r) => setTimeout(r, 50)) }

test('mirror follows the remote page, survives a lost connection, and exits when the remote serve ends', () => {
  // get: 1st live (and the remote page moves to v2), 2nd the connection is lost, 3rd the serve has finished.
  const m = mirrorRig({ parked: true, get: (remote) => `case $n in
  1) printf '<p>v2</p>' > '${remote}/t5-chk.html'; printf 'window.__v="v2"' > '${remote}/t5-chk.v.js'
     echo '{"state":"live","argv":["node","x","serve","t5-chk"],"exit_code":null,"finished_ms":null}' ;;
  2) echo 'connection lost' >&2; exit 1 ;;
  *) echo '{"state":"exited","argv":["node","x","serve","t5-chk"],"exit_code":0,"finished_ms":9}' ;;
  esac` })
  const r = m.run()
  assert.equal(r.status, 0, r.stdout + r.stderr)
  assert.equal(readFileSync(join(m.local, 't5-chk.v.js'), 'utf8'), 'window.__v="v2"')
  assert.equal(readFileSync(join(m.local, 't5-chk.html'), 'utf8'), '<p>v2</p>')
  assert.deepEqual(readdirSync(m.local).filter((f) => f.includes('-pic-')), []) // v2 dropped the picture: its copy is pruned
  assert.equal(readFileSync(join(m.bin, 'n'), 'utf8').trim(), '3') // the lost connection did not end it
  assert.doesNotMatch(m.calls(), /hc kill/) // the serve ended on its own: nothing to kill
  assert.ok(!existsSync(m.record) && !existsSync(m.ready)) // settled: nothing for recover() to find
})

test('mirror killed while its machine is unreachable keeps the park record for recover()', async () => {
  const m = mirrorRig({ get: () => `echo 'connection lost' >&2; exit 1`, parked: true })
  const child = m.start()
  await waitFor(() => existsSync(m.ready))
  assert.ok(existsSync(m.ready), 'the mirror reports ready once the browser starts')
  const closed = new Promise((r) => child.on('close', r))
  child.kill('SIGTERM')
  await closed
  assert.ok(existsSync(m.record))
  assert.doesNotMatch(m.calls(), /hc kill/)
})

test('mirror ends a parked page when the person quits the browser', () => {
  const m = mirrorRig({ browser: 'exit 0', parked: true })
  m.run()
  assert.match(m.calls(), /hc kill mbp\/t5\n/)
  assert.ok(!existsSync(m.record))
})

test('mirror gives a parked page its pane back when the browser fails', () => {
  const m = mirrorRig({ browser: 'exit 1', parked: true })
  const r = m.run()
  assert.equal(r.status, 1)
  assert.match(m.calls(), /do terminal\.keep --terminal mbp\/t5\n/)
  assert.doesNotMatch(m.calls(), /hc kill/)
  assert.ok(!existsSync(m.record))
})

test('mirror leaves a page it never parked alone when the browser goes', () => {
  const m = mirrorRig({ browser: 'exit 0' })
  m.run()
  assert.doesNotMatch(m.calls(), /hc kill|terminal\.keep/)
})

test('mirror refuses a bad machine or stem', () => {
  const r = spawnSync('node', [SHOW, 'mirror', 'a b', 't5-chk', 'x/t5'], { encoding: 'utf8', env: { ...process.env, FORGE_SHOW_DIR: tmp() } })
  assert.notEqual(r.status, 0)
})
```

   Add `spawn` to the `node:child_process` import at `show.test.mjs:3`. Run the tests and watch them fail.

3. **Implement in `show/show.mjs`**, after `writeStamped`. `readdirSync`, `rmSync` and `existsSync` are already imported (`:8`).

```js
const MACHINE = /^[A-Za-z0-9._-]+$/
const STEM = /^[a-z0-9-]{1,120}$/

// A file from forge's show folder on another Herdr machine, byte for byte; throws when it cannot be read.
export const remoteRead = (machine, name) => sh(['hc', 'exec', '--on', machine, 'sh', '-c', 'cat "$HOME/.cache/forge/show/$1"', 'sh', name], { timeout: 10000, maxBuffer: 32 << 20 })

// A remote page's image and compare pictures are file:// URLs on that machine (page.mjs pageBlocks). Copy each beside
// the local page under a content name, and point those fields at the copy. One that cannot be read keeps its URL.
// Only the url/before/after fields: the same text inside markdown or a diff is content, not a picture.
export function localPictures(html, fetch, dir, prefix) {
  const copies = new Map()
  return html.replace(/"(url|before|after)":"(file:\/\/\/[^"\\]+)"/g, (whole, key, url) => {
    if (!copies.has(url)) {
      let local = null
      try {
        const remote = decodeURIComponent(url.slice('file://'.length)) // the inverse of page.mjs fileUrl
        const bytes = fetch(remote)
        const ext = /^\.[A-Za-z0-9]{1,5}$/.test(extname(remote)) ? extname(remote) : ''
        const name = `${prefix}-pic-${createHash('sha1').update(bytes).digest('hex').slice(0, 12)}${ext}`
        writeFileSync(join(dir, name), bytes)
        local = fileUrl(join(dir, name))
      } catch { /* unreadable or a malformed URL: the page shows it broken, as before */ }
      copies.set(url, local)
    }
    return copies.get(url) ? `"${key}":"${copies.get(url)}"` : whole
  })
}

// The program of a remote show window (show.mjs watch opens it): a local terminal-browser on a copy of the remote
// page, so its frames never cross Herdr's remote path, where each new frame can blank the pane.
// <stem>.ready: the browser started (the watcher parks the remote pane only then). <stem>.parked: written by the
// watcher when it parks; removed here only once the page is settled, so recover() still finds a page left parked.
async function mirror(machine, stem, serve) {
  if (!MACHINE.test(machine ?? '') || !STEM.test(stem ?? '') || typeof serve !== 'string') throw new Error('usage: show.mjs mirror <machine> <stem> <serve>')
  const dir = path(join('remote', machine))
  mkdirSync(dir, { recursive: true })
  const file = join(dir, stem + '.html')
  const record = join(dir, stem + '.parked')
  const ready = join(dir, stem + '.ready')
  const picture = (p) => Buffer.from(sh(['hc', 'exec', '--on', machine, 'sh', '-c', 'base64 < "$1"', 'sh', p], { timeout: 20000, maxBuffer: 64 << 20 }), 'base64')
  let stamp, child, ending = false
  // .v.js first: the .html read after it is at least as new, so the local page never sits on a stale copy.
  const sync = () => {
    const v = remoteRead(machine, stem + '.v.js')
    if (v === stamp) return
    const html = localPictures(remoteRead(machine, stem + '.html'), picture, dir, stem)
    put(file, html)
    put(join(dir, stem + '.v.js'), v)
    stamp = v
    for (const f of readdirSync(dir)) if (f.startsWith(stem + '-pic-') && !html.includes(f)) rmSync(join(dir, f), { force: true })
  }
  // Every way out. ended: the serve finished. quit: the person quit the browser, or the mirror was killed; a page this
  // window parked is ended too, like Close. failed: the window cannot show the page; a parked page gets its pane back.
  // A page never parked (no record) still has its pane: leave it be.
  const finish = (how, code = 0) => {
    if (ending) return
    ending = true
    rmSync(ready, { force: true })
    try { child?.kill() } catch { /* already gone */ }
    let settled = how === 'ended' || !existsSync(record)
    if (!settled) {
      const s = runs(serve, ['serve', stem])
      if (s === 'no') settled = true
      else if (s === 'yes' && how === 'quit') try { sh(['hc', 'kill', serve]); settled = true } catch { /* left for recover() */ }
      else if (s === 'yes') try { settled = !herdr('terminal.keep', '--terminal', serve).error } catch { /* left for recover() */ }
    }
    if (settled) rmSync(record, { force: true })
    process.exit(code)
  }
  try { sync() } catch (e) {
    console.log(`forge show: could not copy the page from ${machine}: ${first200(e)}`)
    await enter()
    return finish('failed', 1)
  }
  child = spawn('terminal-browser', ['open', file], { stdio: 'inherit', env: env() })
  child.on('spawn', () => put(ready, ''))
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
    try { sync() } catch { /* unreachable for now: try again next tick */ }
  }, 1500)
}
```

   - In `main`, add `else if (cmd === 'mirror') await mirror(args[0], args[1], args[2])` before the `pick` branch. The top-level `.catch` (`:429`) turns the usage error into exit 1.

**Verify:** `node --test show/*.test.mjs`

## Task 4

**`show.mjs watch`, `watch --ensure`, and recovery of parked pages**

- **Exists because:** the window must open by itself when an agent on another machine opens a page, and a page this feature parked must not stay invisible when its window dies.
- **Model:** sonnet
- **Files:** `show/show.mjs`, `show/show.test.mjs`
- **Consumes:**
  - `askHelper(key, theme, floats)` (`show.mjs:233-245`): `true` only when the helper acked, so with no Herdr window nothing is parked.
  - `runs` and `parks` (Task 2); `remoteRead` and `mirror` (Task 3); the float contract (Task 1).
- **Produces:** `serveFrom`, `serveOf`, `mirrorFor`, `recover`, `watch`, `ensureWatcher`, and the `ensureWatcher()` call in `open`.
- **Follows:** `open`'s `hc run --bg --json --no-notify --rm` (`:291`) and its check that a floated terminal still runs after the ack (`:297`). `--outlive-parent` is added because these terminals must outlive the agent or watcher that started them.

Steps:

1. **Tests first.** Add `serveOf` to the import at `:9`, and add `const VERSION = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')).version` near `SHOW` (`:10`).

```js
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
// is `remote`. hc run touches the mirror's ready file unless o.ready is false. o.parks: mbp's show.mjs answer to `parks`.
// o.serve: the shell for `hc get mbp/t5` ($n counts those calls). o.agent: the stored view's terminal.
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
exec) case "$6" in *parks*) echo '${o.parks ?? 'yes'}' ;; *) cat '${remote}'/"$8" ;; esac ;;
run) ${o.ready === false ? '' : `mkdir -p '${local}'; touch '${join(local, 't5-chk.ready')}';`} echo '{"address":"t9"}' ;;
get) case "$2" in
  t9) echo '${JSON.stringify(mirrorT9)}' ;;
  mbp/t5) n=$(cat '${bin}/n' 2>/dev/null || echo 0); n=$((n+1)); echo $n > '${bin}/n'; ${o.serve ?? `echo '${JSON.stringify(serveT5)}'`} ;;
  esac ;;
esac`)
  fake('herdr-app', `echo "$*" >> '${log}'\n${herdrBody}`)
  writeFileSync(join(bin, 'ack'), `#!/usr/bin/env node\nconst fs = require('fs'), d = process.env.FORGE_SHOW_DIR\nfs.writeFileSync(d + '/ack.json', JSON.stringify({ id: JSON.parse(fs.readFileSync(d + '/request.json')).id }))\n`)
  chmodSync(join(bin, 'ack'), 0o755)
  const env = { ...process.env, FORGE_SHOW_DIR: dir, FORGE_SHOW_PATH_FIRST: bin, FORGE_SHOW_ACK_MS: '300', FORGE_SHOW_READY_MS: '300', FORGE_SHOW_RETRY_MS: '300' }
  const record = join(local, 't5-chk.parked')
  const seed = () => { mkdirSync(local, { recursive: true }); writeFileSync(record, JSON.stringify({ serve: 'mbp/t5', script: '/r/show/show.mjs' })) }
  return { dir, record, seed, calls: () => (existsSync(log) ? readFileSync(log, 'utf8') : ''), run: () => spawnSync('node', [SHOW, 'watch', VERSION], { encoding: 'utf8', timeout: 15000, env }) }
}
const acks = `if [ "$2" = mod.open ]; then ack; fi; if [ "$2" = terminal.park ]; then echo '{"pending":true}'; fi`
const remoteServe = created('mbp/t5', ['node', '/r/show/show.mjs', 'serve', 't5-chk'])
const snapshot = (terminals) => JSON.stringify({ channel: null, seq: 1, terminals })

test('watch opens a header window for a new remote page, records it, then parks the remote pane', () => {
  const w = watchRig([snapshot([]), created('t3', ['node', '/l/show/show.mjs', 'serve', 't3-x']), remoteServe], acks)
  const r = w.run()
  assert.equal(r.status, 0, r.stdout + r.stderr)
  const floats = JSON.parse(readFileSync(join(w.dir, 'request.json'), 'utf8')).floats
  assert.deepEqual(floats, [{ terminal: 't9', key: 'show-mbp-t5-chk', keep: true, width: 0.45, height: 0.8, header: { title: 'Review', agent: 'mbp/t4', serve: 'mbp/t5', mirror: 't9' } }])
  assert.match(w.calls(), /hc run --bg --json --no-notify --rm --outlive-parent node \S+show\.mjs mirror mbp t5-chk mbp\/t5\n/)
  assert.equal(w.calls().match(/hc run /g).length, 1) // the local serve is left alone
  assert.match(w.calls(), /do terminal\.park --terminal mbp\/t5\n/)
  assert.deepEqual(JSON.parse(readFileSync(w.record, 'utf8')), { serve: 'mbp/t5', script: '/r/show/show.mjs' })
})

test('watch keeps a machine-qualified agent address as it is', () => {
  const w = watchRig([remoteServe], acks, { agent: 'mbp/t4' })
  w.run()
  assert.equal(JSON.parse(readFileSync(join(w.dir, 'request.json'), 'utf8')).floats[0].header.agent, 'mbp/t4')
})

test('watch parks nothing and ends the mirror when no window acks, or the browser never starts', () => {
  for (const w of [watchRig([remoteServe], 'true'), watchRig([remoteServe], acks, { ready: false })]) {
    w.run()
    assert.match(w.calls(), /hc kill t9\n/)
    assert.doesNotMatch(w.calls(), /terminal\.park/)
    assert.ok(!existsSync(w.record))
  }
})

test('watch removes its record when the park fails', () => {
  const w = watchRig([remoteServe], `if [ "$2" = mod.open ]; then ack; fi; if [ "$2" = terminal.park ]; then echo '{"error":"no"}'; fi`)
  w.run()
  assert.match(w.calls(), /terminal\.park/)
  assert.ok(!existsSync(w.record))
})

test('watch leaves a page from a show.mjs that predates parking as a pane', () => {
  const w = watchRig([remoteServe], acks, { parks: '' })
  w.run()
  assert.doesNotMatch(w.calls(), /hc run |terminal\.park|mod\.open/)
})

test('watch does not park a serve whose id now runs something else', () => {
  const w = watchRig([remoteServe], acks, { serve: `echo '${JSON.stringify({ ...serveT5, argv: ['/bin/zsh'] })}'` })
  w.run()
  assert.doesNotMatch(w.calls(), /terminal\.park/)
})

test('watch does not open a second window when the same serve is announced again', () => {
  const w = watchRig([remoteServe, remoteServe], acks)
  w.run()
  assert.equal(w.calls().match(/hc run /g).length, 1)
})

test('watch reopens a window for a page it parked whose mirror is gone, without parking again', () => {
  const w = watchRig([snapshot([])], acks)
  w.seed()
  w.run()
  assert.match(w.calls(), /mirror mbp t5-chk mbp\/t5/)
  assert.doesNotMatch(w.calls(), /terminal\.park/)
})

test('watch retries a parked page while its machine is unreachable', () => {
  const w = watchRig([snapshot([])], acks, { hold: 3, serve: `if [ $n = 1 ]; then echo 'connection lost' >&2; exit 1; fi; echo '${JSON.stringify(serveT5)}'` })
  w.seed()
  w.run()
  assert.match(w.calls(), /mirror mbp t5-chk mbp\/t5/)
})

test('watch leaves a parked page alone when its mirror still runs, and forgets one whose serve is gone', () => {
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
  assert.deepEqual(ensureRig(watcherOf(['node', '/other/copy/show/show.mjs', 'watch', VERSION])), { out: 'running', calls: 'hc get forge-show-watch --json\n' })
  assert.equal(ensureRig(watcherOf(['node', '/other/show.mjs', 'watch', '999.0.0'])).out, 'running') // never downgrade
  const old = ensureRig(watcherOf(['node', '/old/show/show.mjs', 'watch', '0.0.1']))
  assert.match(old.calls, /hc kill forge-show-watch\n/)
  assert.ok(old.calls.includes(`--name forge-show-watch node ${SHOW} watch ${VERSION}\n`))
})
```

   In the "older version" case the fake `hc get` keeps answering live after the kill, so `ensureWatcher`'s wait runs its full 3 s and then starts the new watcher anyway (`hc run` succeeds in the fake). Run them and watch them fail.

2. **Implement in `show/show.mjs`**, after `mirror`. The `FORGE_SHOW_READY_MS` and `FORGE_SHOW_RETRY_MS` knobs are for tests only, like `FORGE_SHOW_ACK_MS` (`:240`).

```js
const WATCHER = 'forge-show-watch'
const VERSION = (() => { try { return JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')).version } catch { return '0.0.0' } })()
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

// Opens the local window for one remote page. Once Herdr shows it and its browser runs, records the park and parks the
// remote pane (its serve keeps refreshing the page). The record comes first, so a page is never parked unrecorded.
// With no Herdr window here nothing is parked, so the phone still gets the pane.
function mirrorFor({ machine, stem, serve, script }, { parked = false } = {}) {
  const key = machine + '/' + stem
  const had = opened.get(key)
  if (had?.serve === serve && runs(had.mirror, ['mirror', stem]) === 'yes') return // announced again (a reconnect)
  // A show.mjs that predates parking would split a second pane on its next update: leave that page as a pane.
  if (!parked && sh(['hc', 'exec', '--on', machine, 'sh', '-c', 'exec node "$1" parks', 'sh', script], { timeout: 10000 }).trim() !== 'yes') {
    return console.log(`forge show: ${serve}: its show.mjs predates parking; left as a pane`)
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
  const header = { title: String(view.title ?? stem), agent, serve, mirror: address }
  let shown = askHelper('', false, [{ terminal: address, key: `show-${machine}-${stem}`, keep: true, width: 0.45, height: 0.8, header }])
  for (const end = Date.now() + (Number(process.env.FORGE_SHOW_READY_MS) || 5000); shown && !existsSync(ready) && Date.now() < end; sleep(100));
  shown = shown && existsSync(ready) && runs(address, ['mirror', stem]) === 'yes'
  if (!shown) { try { sh(['hc', 'kill', address]) } catch { /* gone already */ } return }
  opened.set(key, { serve, mirror: address })
  if (parked) return
  if (runs(serve, ['serve', stem]) !== 'yes') return // ended meanwhile, or its id now runs something else: never park that
  const record = join(dir, stem + '.parked')
  put(record, JSON.stringify({ serve, script }))
  let ok = false
  try { ok = !herdr('terminal.park', '--terminal', serve).error } catch { /* not parked */ }
  if (!ok) rmSync(record, { force: true })
}

// Pages this watcher parked whose window is gone (the mirror was killed hard, or could not settle them). Their serve
// runs with no pane anywhere, so nothing else would show them again. `mirrored`: "<machine>/<stem>" with a live
// mirror. Returns how many could not be checked (their machine unreachable), to try again later.
function recover(mirrored) {
  let unsure = 0
  let machines = []
  try { machines = readdirSync(path('remote')) } catch { return 0 }
  for (const machine of machines) {
    let names = []
    try { names = readdirSync(path(join('remote', machine))) } catch { continue }
    for (const name of names.filter((n) => n.endsWith('.parked'))) {
      const stem = name.slice(0, -'.parked'.length)
      const file = path(join('remote', machine, name))
      let rec
      try { rec = read(file) } catch { continue }
      const key = machine + '/' + stem
      if (!MACHINE.test(machine) || !STEM.test(stem) || mirrored.has(key)) continue
      if (opened.has(key) && runs(opened.get(key).mirror, ['mirror', stem]) === 'yes') continue
      const state = runs(rec.serve, ['serve', stem])
      if (state === 'no') rmSync(file, { force: true })
      else if (state === 'unknown') unsure++
      else try { mirrorFor({ machine, stem, serve: rec.serve, script: rec.script }, { parked: true }) } catch (e) { console.log(`forge show: ${rec.serve}: ${first200(e)}`) }
    }
  }
  return unsure
}

// The Mac side of remote pages: follows every terminal change, local and remote, and mirrors each new remote page.
// Panes already open when it starts are left alone; pages it parked earlier are recovered, retrying while their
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
      const mirrored = new Set()
      for (const t of m.terminals) {
        const a = Array.isArray(t?.argv) ? t.argv : []
        const i = a.indexOf('mirror')
        if (t?.state === 'live' && i >= 0) mirrored.add(a[i + 1] + '/' + a[i + 2])
      }
      const again = () => { if (recover(mirrored) > 0) setTimeout(again, Number(process.env.FORGE_SHOW_RETRY_MS) || 15000) }
      return again()
    }
    const s = serveOf(line)
    if (s) try { mirrorFor(s) } catch (e) { console.log(`forge show: ${s.serve}: ${first200(e)}`) }
  })
}

// Starts the watcher on the one machine that opted in (scripts/install-herdr-mod.sh --watch writes the marker).
// Replaces a running one only when this copy's forge is newer: Claude, Codex and omp each run their own copy, and
// replacing on any difference would make them kill each other's watcher. hc's unique --name stops two at once.
export function ensureWatcher() {
  if (!existsSync(path('watch-on'))) return 'off'
  const live = () => { const r = hcGet(WATCHER); return r.ok && r.ok.state === 'live' && r.ok.exit_code == null ? r.ok : null }
  const cur = live()
  if (cur) {
    const argv = Array.isArray(cur.argv) ? cur.argv : []
    if (!newer(VERSION, argv[argv.indexOf('watch') + 1] ?? '0.0.0')) return 'running'
    try { sh(['hc', 'kill', WATCHER]) } catch { /* ended meanwhile */ }
    for (const end = Date.now() + 3000; live() && Date.now() < end; sleep(100));
  }
  sh(['hc', 'run', '--bg', '--json', '--no-notify', '--rm', '--outlive-parent', '--name', WATCHER, 'node', SELF, 'watch', VERSION])
  return 'started'
}
```

   `read` (`:21`), `sleep` (`:20`), `path` (`:19`) and `herdr` (`:28`) are already defined, and `readFileSync` is already imported (`:8`).
   - **Retry test timing:** the `retries` test holds `hc events` open 3 s. The first `get mbp/t5` fails ('unknown'), and the retry 300 ms later gets live and mirrors.
   - **Repeat test:** the second announcement of the same serve finds `opened` holding that serve with a live mirror (the fake `get t9`), so it opens nothing.
3. **`main`:** add `else if (cmd === 'watch') { if (args[0] === '--ensure') console.log(ensureWatcher()); else await watch() }`.

4. **`open`:** directly after `if (!me) return { deny: … }` (`:263`), add the line below.

```js
  try { ensureWatcher() } catch { /* the next session start or show call tries again */ }
```

   - Nothing it spawns holds stdout, since `hc run --bg` returns at once. `hooks/show.js:75` and `show.ts` read only the last line.
   - Existing `open` tests have no marker in their temp `FORGE_SHOW_DIR`, so it returns `'off'` without calling `hc`, and the `pick` regex at `show.test.mjs:219` still matches.

5. **Header comment** (`show.mjs:1-5`): list every subcommand. Add `page` and `preview`, which are missing today, and these:
   - `parks`: "prints yes: this copy's open understands parked page terminals";
   - `watch <version>`: "follows hc events and opens a local window for each new show page on another machine";
   - `watch --ensure`: "starts it where scripts/install-herdr-mod.sh --watch opted in";
   - `mirror <machine> <stem> <serve>`: "a remote show window's program: a local terminal-browser on a copy of that page".

**Verify:** `node --test show/*.test.mjs`

## Task 5

**Keep the watcher running: install (opt-in), session start, pi/omp load**

- **Exists because:** `hc` terminals end on a core restart. Without restart points, mirroring silently stops until someone remembers to start it.
- **Model:** sonnet
- **Files:** `scripts/install-herdr-mod.sh`, `hooks/session-start.sh`, `hooks/session-start.test.sh`, `pi/extensions/show.ts`, `pi/extensions/show.test.mjs`
- **Follows:** the detach rule (all three fds redirected; placed before the early `exit 0` at `session-start.sh:20`, because every test captures output with `$(…)`), and the `${PATHS} exec node "$1"` spawn in `show.ts:17`.

Steps:

1. **`hooks/session-start.test.sh`, test first.**
   - Right after the line `t="$(mktemp -d)"; export GIT_CEILING_DIRECTORIES=…` (`:8`), add `export FORGE_SHOW_DIR="$t/show"; mkdir -p "$FORGE_SHOW_DIR"`. No case can then reach a real marker, and the existing trap removes `$t`.
   - Just before the final `echo "session-start.test.sh: OK"`, add:

```bash
# A machine that opted in to the show watcher: the hook starts `show.mjs watch --ensure` detached and prints nothing extra.
fake="$t/fakebin"; mkdir -p "$fake"; touch "$FORGE_SHOW_DIR/watch-on"
printf '#!/bin/sh\necho "$@" >> "%s/node.log"\n' "$fake" > "$fake/node"; chmod +x "$fake/node"
plain="$t/plain"; mkdir -p "$plain"
[ -z "$(PATH="$fake:$PATH" CLAUDE_PROJECT_DIR="$plain" bash "$here/session-start.sh")" ]
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -f "$fake/node.log" ] && break; sleep 0.2; done
grep -q 'show/show.mjs watch --ensure$' "$fake/node.log"
rm "$FORGE_SHOW_DIR/watch-on"
```

   Run it and watch it fail.

2. **`hooks/session-start.sh`:**
   - Insert before the `if [ -z "$cfg" ]` line (`:20`):

```bash
# The show watcher (show/show.mjs watch) shows other machines' show pages in local windows. Only on the machine that
# opted in (scripts/install-herdr-mod.sh --watch); detached with every fd closed, so it never holds up or adds output.
show_mjs="$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")/../show/show.mjs"
if [ -f "${FORGE_SHOW_DIR:-$HOME/.cache/forge/show}/watch-on" ] && command -v node >/dev/null 2>&1; then
  ( node "$show_mjs" watch --ensure </dev/null >/dev/null 2>&1 & )
fi
```

   - In the header comment, change "Silent no-op everywhere else" to "Silent everywhere else (it may start the show watcher where that was opted in; see below)".
   - The argument is `<hooks>/../show/show.mjs`, which ends in `show/show.mjs`, so the test's grep matches.

3. **`pi/extensions/show.ts`:** right after `if (!process.env.HC_TERMINAL_ID) return;` in the default function, add the block below, and import `existsSync` (`node:fs`), `homedir` (`node:os`) and `join` (`node:path`).

```ts
  // The show watcher (show.mjs watch), on the one machine that opted in. Detached: never holds up loading.
  if (existsSync(join(process.env.FORGE_SHOW_DIR || join(homedir(), ".cache/forge/show"), "watch-on"))) {
    spawn("sh", ["-c", `${PATHS} exec node "$1" watch --ensure`, "sh", SHOW], { stdio: "ignore", detached: true }).on("error", () => {}).unref();
  }
```

   In `pi/extensions/show.test.mjs`:
   - Extend the `beforeEach` at `:19` to also set `process.env.FORGE_SHOW_DIR = mkdtempSync(join(tmpdir(), 'forge-show-pi-'))`, adding those imports. Otherwise `factory(pi)` on a machine with the marker would replace the real watcher with this checkout's copy.
   - The spawn itself is wiring and stays untested; say so in the PR.

4. **`scripts/install-herdr-mod.sh`:** make the watcher opt-in.
   - After `set -euo pipefail`, add `watch=; [ "${1:-}" = --watch ] && watch=1`.
   - After the `command -v node … exit 0` line, add:

```bash
# --watch: this machine shows other machines' show pages in local floating windows (show/show.mjs watch). Use it on
# the machine you sit at, not on a box you reach over Herdr. To turn it off: rm ~/.cache/forge/show/watch-on; hc kill forge-show-watch
if [ -n "$watch" ]; then
  show_dir="${FORGE_SHOW_DIR:-$HOME/.cache/forge/show}"
  mkdir -p "$show_dir" && touch "$show_dir/watch-on"
  echo "install-herdr-mod: show watcher $(node "$(cd "$(dirname "$0")/.." && pwd)/show/show.mjs" watch --ensure || echo 'not started; the next session start tries again')"
fi
```

   - In the header comment, add: "`--watch` also turns on the show watcher: show pages from other machines open in local windows."

**Verify:** `bash hooks/session-start.test.sh && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash -n scripts/install-herdr-mod.sh`

## Task 6

**Docs and the live end-to-end check**

- **Exists because:** `AGENTS.md` and `README.md` describe show.mjs and the install script, and the release relies on them. A unit test can't prove the remote path stopped flickering.
- **Model:** sonnet
- **Files:** `AGENTS.md`, `README.md`, `docs/learnings.md`

Steps:

1. **`AGENTS.md:8`** (the `show/` bullet): change "`show.mjs` (CLI: `open`, `page`, `serve`, `log`, `pick`, `preview`)" to also list `parks`, `watch`, `mirror`. Add: "A page served on another machine opens on the machine running `show.mjs watch` (opted in by `scripts/install-herdr-mod.sh --watch`; restarted by session start, show calls and omp/pi load) as a local floating window with a forge-show header. The remote pane is parked, `open` treats a parked page terminal as open, and pages parked by a window that died hard reopen on the watcher's next start."

2. **`README.md`, `## Show` section:** add one paragraph: "Pages drawn by an agent on another machine flicker over Herdr's remote connection. On the Mac you sit at, run `bash scripts/install-herdr-mod.sh --watch`: each such page then opens in a local floating window (Show workspace jumps to its agent, Close ends it), and its remote pane is hidden. To turn it off: `rm ~/.cache/forge/show/watch-on; hc kill forge-show-watch`."

3. **Live check.** The whole-feature verify has to pass first.
   - The remote side needs this branch's `show.mjs` on mbp-dev.
   - No real `forge-show-watch` may run beside the test watcher, or each page is mirrored twice.
   - The remote pane must open while the Mac shows that space, or terminal-browser can fail its graphics check (`docs/learnings.md`, show-pane-remote).

```bash
WT=~/.herdr/worktrees/forge/feat-show-local-window; git -C "$WT" push -u origin feat/show-local-window
hc get forge-show-watch --json >/dev/null 2>&1 && { echo "a real watcher runs: stop and ask the human"; exit 1; }
hc exec --on mbp-dev sh -c 'rm -rf /tmp/forge-show-local && git clone -q --branch feat/show-local-window https://github.com/jasonrr/forge.git /tmp/forge-show-local && echo cloned'
L=~/.config/herdr-app/mods/forge-show; OLD=$(readlink "$L"); ln -sfn "$WT/herdr/mods/forge-show" "$L"
W=$(hc run --bg --json --no-notify --rm --outlive-parent --name forge-show-watch-test node "$WT/show/show.mjs" watch 0.0.0 | jq -r .address)
S=$(herdr-app do space.new --name show-e2e --machine mbp-dev --folder /tmp/forge-show-local); R=$(jq -r .terminal <<<"$S"); SID=$(jq -r .space <<<"$S"); sleep 2
hc send "$R" "printf '%s' '{\"pane\":\"e2e\",\"title\":\"E2E 1\",\"blocks\":[{\"type\":\"table\",\"columns\":[\"k\",\"v\"],\"rows\":[[\"a\",1]]},{\"type\":\"chart\",\"kind\":\"bar\",\"columns\":[\"k\",\"v\"],\"rows\":[[\"a\",1],[\"b\",2]]}]}' | node show/show.mjs open"
sleep 8; herdr-app status | jq -c .overlays; herdr-app shot /tmp/show-e2e.png
hc exec --on mbp-dev sh -c 'PATH=$HOME/.local/bin:$PATH herdr-app ls' | jq -c '[.spaces[] | select(.name=="show-e2e") | .tabs[].terminals[].terminal]'
```

   Expected:
   - `overlays` contains `"layout"`.
   - The shot shows the window headed "E2E 1", with the table and chart.
   - The `show-e2e` space on mbp-dev lists only the shell terminal (the bare id of `$R`): the page pane was parked.
   - If the remote serve ends right after it starts, the mirror window closes with it. Don't work around that: record it in learnings and report blocked, with `hc read` of the serve terminal.

   Then:
   - **Update:** send the same command with `"title":"E2E 2"` and wait 4 s.
     - `grep -c 'E2E 2' ~/.cache/forge/show/remote/mbp-dev/*-e2e.html` prints ≥ 1.
     - `hc ls --json | jq '[.[] | select((.address|startswith("mbp-dev/")) and ((.argv // []) | index("serve")) and ((.argv // []) | map(test("-e2e$")) | any))] | length'` prints 1: no second serve. (If `hc ls --json` is an object rather than an array, use `.terminals[]` in place of `.[]`.)
   - **Close by CLI proxy** (`docs/learnings.md:41`): `hc kill` the remote serve, wait 3 s, and expect `overlays` to be `[]` and no `*-e2e.parked` file left.
   - **Clean up, whatever happened:** `hc kill "$W"`, `herdr-app do space.close --id "$SID" --confirmed true`, `ln -sfn "$OLD" "$L"`, `hc exec --on mbp-dev rm -rf /tmp/forge-show-local`.

4. **Human checks** go into the PR body as unticked manual items:
   - Hovering and scrolling the window doesn't flicker.
   - Show workspace jumps to the remote agent.
   - Close ends the page, and with mbp-dev unreachable it leaves the window open.
   - Quitting terminal-browser in the window ends the page.
   - A restart of the Herdr app reopens the window, or closes it if its mirror is gone.
   - With the Mac window closed, the phone still gets the remote pane.
   - Codex runs the same `hooks/session-start.sh`; its background start is untested there.
   - The `show.ts` watcher spawn is untested wiring.

5. **`docs/learnings.md`:** append a bullet under `## show-pane-remote` for anything the live check showed that this plan didn't predict. If nothing surprised, add none.

**Verify:** the whole-feature verify command in the header, plus the live check above with every expected output observed.

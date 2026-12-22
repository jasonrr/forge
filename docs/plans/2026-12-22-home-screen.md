# Home as lists: the rail, the rows, the three views and their empty states

**Design:** `docs/decisions/2026-12-22-home-redesign.md`

**Goal:** Home, Backlog and Done this week are three lists in one shell. The rail has the views first and then the repositories, as a filter that each view keeps. Every track is one row with its phase, plan, activity and one button. Every empty view says why it is empty and what to do. It works in a light and a dark theme, by keyboard, and on a phone.

**Branch:** `feat/home-screen`, cut from `main` after the data part (the key `t` of a row, `icon` and `counts` of a repository, `home/states.js`) is merged.

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs --require && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

## How to use the code in this plan

Each task holds its complete code: a patch (a fence named `diff …`) and, for files with very long lines or for a deletion, a list of exact replacements (a fence named `js …`), which this code puts in. Each task gives the commands, and expects this file at `docs/plans/2026-12-22-home-screen.md`.

```js apply
import { readFileSync, writeFileSync } from "node:fs";
// Each edit is [file, old, new]: the old text is there once. Or [file, start, new, end]: from the start text up to the end text, which stays.
const apply = (edits) => {
  for (const [file, old, next, end] of edits) {
    const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
    if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
    writeFileSync(file, text.slice(0, at) + next + text.slice(to));
  }
};
```

They were applied in this order to `main` with the data part. After each task all of `node --test home/*.test.js` and `node home/layout-check.mjs --require` pass, and the app loads. If one does not apply because `main` moved, make the same change by hand and keep the tests as they are.

## Decisions and learnings followed

- `docs/decisions/2026-12-22-home-redesign.md` (the look, the groups, the state map) and the last mockup pass, whose measures are in the CSS below. `mockups/home-redesign/v-kit2/` in the repository is an older pass: where it differs from this plan, this plan is right.
- `docs/decisions/2026-12-18-web-home-client-app.md`: Preact with no build step, one app, the server keeps every rule.
- `home/AGENTS.md`: the lock and its controls stay as they are, no inline style or script, CSS from `/home.css`, a typed text is never replaced, the `New data` pill, `#page` stays the same element.
- `docs/learnings.md`, web-home-client-app-2: a style from a string is dropped by the CSP with no error, so each picture takes its colours from classes. web-home-client-app-3: ask `elementFromPoint` what a tap hits. web-home-client-app-4: name the races, and name where each old test's fact goes. home-clarity-redesign: look at the page in a browser, no string test sees layout.

## What proves that today's behaviour stays

| Behaviour | Test |
|---|---|
| Forms, their fields and confirm | `list.test.js` "ListRow: one button …"; `app.test.js` "Ask: …" and "answered: …"; the Merge walk of `layout-check.mjs` |
| Toasts | `app.test.js` "afterPost: …", "the toasts and the confirm" |
| New data pill | `app.test.js` "busy: …" |
| A typed text and a picked choice are never lost | `app.test.js` "typedOf: …"; the walk of `layout-check.mjs` |
| The look of a tap | `app.test.js` "taps: …"; `states.test.js` "a tap: …"; the walk of `layout-check.mjs` |

## Task 1
**The colours of both themes, and the theme set before the first paint**

**Exists because:** every later task draws with these colours; without the script in the head a person who picked the other theme sees a flash of the wrong one at each load.

**Model:** sonnet

**Files:** `home/design.test.js`, `home/app.test.js`, `home/AGENTS.md`, `home/app/theme.js`, `home/chat-page.js`, `home/design.js`, `home/page.js`, `home/server.js`

**Interfaces:** Takes nothing. Gives:
- `home/design.js`: `export const COLORS` (name -> `[light, dark]`) and in `cssVars()` one custom property `--f-<name>` for each, as `light-dark(<light>,<dark>)`. Names: rail, plate, hi, hov, tone, tone2, line, edge, off, ink, mid, mute, you, youl, yout, run, runt, red, cap, caph, wall, capt, pcap, pcaph, pwall, pt, slot, focus, shade.
- `home/design.js`: `themed(css)` gives the same rules with the light values plain, then the rules with `light-dark()` in an `@supports` block. A browser before Chrome 123, Safari 17.5 or Firefox 120 gets the light page. A second plain declaration of a variable is not enough: the browser takes the `light-dark()` one, and drops each colour that uses it.
- `home/app/theme.js`: a plain script (no module). It reads `localStorage["forge.theme"]` and sets `data-theme` (`light` or `dark`) on `<html>`. The shell loads it with `<script src="/app/theme.js">` before the stylesheets.
- `home/page.js`: `:root[data-theme=light]` and `:root[data-theme=dark]` set `color-scheme`, which every `light-dark()` follows. No attribute: the system's theme.

**Steps, test first:**

1. Notes. Pattern: `cssVars()` in `home/design.js` for the tokens, and the `APP_FILES` list in `home/server.js` for a served file. A script from Home's own origin passes the CSP (`script-src 'self'`); an inline one does not. A blocking script in the head runs before the first paint, so nothing flashes. The script catches a refused `localStorage`.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-1-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
```

```diff task-1-tests
diff --git a/home/app.test.js b/home/app.test.js
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -64,2 +64,12 @@
 
+test("the theme is set before the first paint: a plain script of Home's own, before the styles, and nothing inline", async () => {
+  const { body } = await app()(rq("/")), at = body.indexOf('<script src="/app/theme.js"></script>');
+  assert.ok(at > 0 && at < body.indexOf("<link") && at < body.indexOf("<body>")); // no async, defer or module: the browser waits for it
+  assert.doesNotMatch(body, /<script(?![^>]* src="\/)|<style| style=/);
+  const r = await app()(rq("/app/theme.js"));
+  assert.deepEqual([r.status, r.headers["content-type"]], [200, "text/javascript; charset=utf-8"]);
+  const theme = (getItem) => { const el = { dataset: {} }; new Function("localStorage", "document", r.body)({ getItem }, { documentElement: el }); return el.dataset.theme; };
+  assert.deepEqual([theme((k) => (k === "forge.theme" ? "dark" : null)), theme(() => "light"), theme(() => null), theme(() => "x"), theme(() => { throw new Error("refused"); })], ["dark", "light", undefined, undefined, undefined]);
+});
+
 test("routeOf and hrefOf: the app's addresses, there and back", () => {
diff --git a/home/design.test.js b/home/design.test.js
--- a/home/design.test.js
+++ b/home/design.test.js
@@ -3,3 +3,5 @@
 import { readFileSync } from "node:fs";
-import { cssVars, TONES, TONE_LABEL } from "./design.js";
+import { cssVars, themed, COLORS, TONES, TONE_LABEL } from "./design.js";
+import { CSS } from "./page.js";
+import { CHAT_CSS } from "./chat-page.js";
 
@@ -17 +19,26 @@
 });
+
+test("each colour of the lists is written once, for light and for dark, and follows color-scheme", () => {
+  const v = cssVars();
+  for (const [name, pair] of Object.entries(COLORS)) { assert.equal(pair.length, 2, name); assert.ok(v.includes(`--f-${name}:light-dark(${pair[0]},${pair[1]})`), name); }
+  for (const css of [CSS, CHAT_CSS]) assert.doesNotMatch(css, /prefers-color-scheme/); // a rule of its own would not follow the switch
+  assert.ok(CSS.includes(":root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}"));
+});
+
+test("a browser that does not know light-dark() gets the light page: each colour is plain first, and light-dark() stands only inside its @supports block", () => {
+  assert.equal(themed(":root{color-scheme:light dark;--a:light-dark(#fff,#000);--b:light-dark(var(--a),#1e1e21)}"), ":root{color-scheme:light;--a:#fff;--b:var(--a)}\n@supports(color:light-dark(#000,#fff)){:root{color-scheme:light dark;--a:light-dark(#fff,#000);--b:light-dark(var(--a),#1e1e21)}}");
+  for (const css of [CSS, CHAT_CSS]) {
+    const from = css.indexOf("@supports(color:light-dark(#000,#fff)){"), to = css.indexOf("}}", from), names = (s) => [...s.matchAll(/(--[\w-]+):/g)].map((m) => m[1]);
+    assert.ok(from > 0);
+    assert.doesNotMatch(css.slice(0, from) + css.slice(to), /light-dark\(/);
+    assert.deepEqual(names(css.slice(0, from)), names(css.slice(from, to)));
+  }
+  assert.ok(CSS.startsWith(":root{") && CSS.slice(0, CSS.indexOf("@supports")).includes("--f-ink:#191b1a;"));
+});
+
+test("the text colours can be read on each surface, in light and in dark (4.5 to 1)", () => {
+  const lum = (hex) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
+  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
+  for (const [text, on] of [["ink", ["rail", "plate", "hi", "tone"]], ["mid", ["rail", "plate", "hi", "tone"]], ["mute", ["rail", "plate", "hi"]], ["yout", ["rail", "plate"]], ["runt", ["rail", "plate"]], ["red", ["plate"]], ["pt", ["pcap"]], ["capt", ["cap"]]])
+    for (const s of on) for (const i of [0, 1]) assert.ok(ratio(COLORS[text][i], COLORS[s][i]) >= 4.5, `${text} on ${s} ${i ? "dark" : "light"}: ${ratio(COLORS[text][i], COLORS[s][i]).toFixed(2)}`);
+});
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-1-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
awk '/^```js (apply|task-1-code)$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | node --input-type=module
```

```diff task-1-code
diff --git a/home/app/theme.js b/home/app/theme.js
new file mode 100644
--- /dev/null
+++ b/home/app/theme.js
@@ -0,0 +1,2 @@
+// Runs before the page is painted: the shell loads it as a plain script in its head, so the theme a person picked is there at the first paint. With none, the CSS follows the system.
+try { const t = localStorage.getItem("forge.theme"); if (t === "light" || t === "dark") document.documentElement.dataset.theme = t; } catch { /* storage refused: the system's theme */ }
diff --git a/home/design.js b/home/design.js
--- a/home/design.js
+++ b/home/design.js
@@ -5,5 +5,15 @@
 const RAIL = 340;
+// The colours of the list views, [light, dark]. Three surface tones do the grouping (rail, plate, hi); any other colour is a state: you, run, red. cap: a key's top, wall: its side; p*: the yellow key.
+export const COLORS = {
+  rail: ["#d7dad5", "#1e201e"], plate: ["#e6e8e4", "#272a27"], hi: ["#f6f7f4", "#323632"], hov: ["#edefeb", "#2d302d"], tone: ["#dee1dc", "#3a3e3a"], tone2: ["#d2d6d0", "#454a45"], line: ["#ced2cc", "#393d39"], edge: ["#777e79", "#8b928c"], off: ["#aab1ab", "#565c57"],
+  ink: ["#191b1a", "#eef0eb"], mid: ["#383c39", "#cdd1cb"], mute: ["#525854", "#abb1ab"],
+  you: ["#ffc91f", "#ffc91f"], youl: ["#8f6800", "#ffc91f"], yout: ["#6d5000", "#ffd047"], run: ["#1c8657", "#4cc487"], runt: ["#0a5f40", "#74dca7"], red: ["#b3251a", "#ff705c"],
+  cap: ["#fdfdfb", "#4e544e"], caph: ["#ffffff", "#5a605a"], wall: ["#949b95", "#101110"], capt: ["#191b1a", "#f4f5f1"], pcap: ["#ffc91f", "#f5c01c"], pcaph: ["#ffd64f", "#ffcf3a"], pwall: ["#a87f00", "#7d5e00"], pt: ["#191b1a", "#17150c"],
+  slot: ["#7d847f", "#101110"], focus: ["#0b57c2", "#8dbcff"], shade: ["#191b1a40", "#000000bb"],
+};
+// light-dark() needs Chrome 123, Safari 17.5 or Firefox 120. An older browser would drop every colour that uses such a variable, so the light values stand first and the pairs come in an @supports block.
+export const themed = (css) => css.replace(/light-dark\(((?:var\([^)]*\)|[^,()])+),(?:var\([^)]*\)|[^()])+\)/g, "$1").replace(/color-scheme:[^;}]+/g, "color-scheme:light") + "\n@supports(color:light-dark(#000,#fff)){" + css + "}";
 export const TONES = ["you", "work", "wrap", "stop", "done", "idle"];
 export const TONE_LABEL = { you: "Needs you", work: "Working", wrap: "Wrapping up", stop: "Stuck", done: "Done", idle: "Nobody is working" };
-// The CSS custom properties web Home writes at :root, from the numbers above: --r-sm..--r-xl, --t-xs..--t-xxl, --s-1..--s-6, --rail.
-export const cssVars = () => [...Object.entries(RADIUS).map(([k, v]) => `--r-${k}:${v}px`), ...Object.entries(TEXT).map(([k, v]) => `--t-${k}:${v}px`), ...Object.entries(SPACE).map(([k, v]) => `--s-${k}:${v}px`), `--rail:${RAIL}px`].join(";");
+// The CSS custom properties web Home writes at :root, from the numbers above: --r-sm..--r-xl, --t-xs..--t-xxl, --s-1..--s-6, --rail, and --f-<name> for each colour, which follows color-scheme.
+export const cssVars = () => [...Object.entries(RADIUS).map(([k, v]) => `--r-${k}:${v}px`), ...Object.entries(TEXT).map(([k, v]) => `--t-${k}:${v}px`), ...Object.entries(SPACE).map(([k, v]) => `--s-${k}:${v}px`), `--rail:${RAIL}px`, ...Object.entries(COLORS).map(([k, [light, dark]]) => `--f-${k}:light-dark(${light},${dark})`)].join(";");
diff --git a/home/page.js b/home/page.js
--- a/home/page.js
+++ b/home/page.js
@@ -3,3 +3,3 @@
 import { markdown, markdownLines, markdownPlain } from "./markdown.js";
-import { cssVars } from "./design.js";
+import { cssVars, themed } from "./design.js";
 const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
@@ -23,4 +23,3 @@
   + `${AG(n)} .mcol:has(>.mnone${NTH(n)})>.seg{opacity:.45;pointer-events:none}`).join("");
-export const CSS = `:root{${cssVars()};color-scheme:light dark;--bg:#fff;--fg:#18181b;--muted:#71717a;--dim:#a1a1aa;--border:#e4e4e7;--input:#d4d4d8;--raised:#f4f4f5;--hover:#f4f4f5;--sel:#e4e4e7;--primary:#18181b;--primary-fg:#fafafa;--you:light-dark(#a16207,#f5c542);--blocked:#dc2626;--working:#b45309;--done:#16a34a;--link:#2563eb;--surface:#fafafa}
-@media(prefers-color-scheme:dark){:root{--bg:#161618;--fg:#e4e4e7;--muted:#a1a1aa;--dim:#71717a;--border:#2a2a2e;--input:#3f3f46;--raised:#27272a;--hover:#222226;--sel:#303036;--primary:#fafafa;--primary-fg:#18181b;--blocked:#f87171;--working:#e5c07b;--done:#86d38a;--link:#7ab7ff;--surface:#1e1e21}}
+export const CSS = `${themed(`:root{${cssVars()};color-scheme:light dark;--bg:light-dark(#fff,#161618);--fg:light-dark(#18181b,#e4e4e7);--muted:light-dark(#71717a,#a1a1aa);--dim:light-dark(#a1a1aa,#71717a);--border:light-dark(#e4e4e7,#2a2a2e);--input:light-dark(#d4d4d8,#3f3f46);--raised:light-dark(#f4f4f5,#27272a);--hover:light-dark(#f4f4f5,#222226);--sel:light-dark(#e4e4e7,#303036);--primary:light-dark(#18181b,#fafafa);--primary-fg:light-dark(#fafafa,#18181b);--you:light-dark(#a16207,#f5c542);--blocked:light-dark(#dc2626,#f87171);--working:light-dark(#b45309,#e5c07b);--done:light-dark(#16a34a,#86d38a);--link:light-dark(#2563eb,#7ab7ff);--surface:light-dark(#fafafa,#1e1e21)}:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}`)}
 *{box-sizing:border-box}body{margin:0;padding-left:env(safe-area-inset-left);padding-right:env(safe-area-inset-right);background:var(--bg);color:var(--fg);font:13px/1.4 system-ui,-apple-system,sans-serif}
diff --git a/home/server.js b/home/server.js
--- a/home/server.js
+++ b/home/server.js
@@ -131,3 +131,3 @@
 const SHELL = { "/": "Home", "/backlog": "Backlog", "/start": "Start work", "/track": "Track" }; // the app's shell: one page for each address, with its title
-const APP_FILES = ["icons.js", "logic.js", "taps.js", "chat.js", "views.js", "main.js"];
+const APP_FILES = ["theme.js", "icons.js", "logic.js", "taps.js", "chat.js", "views.js", "main.js"];
 export function createApp({ core, A, auto = true, script, watch = null, every = setInterval, never = clearInterval, links = [], changedCode = codeChanged, pictures = uploadsDir }) {
@@ -494,3 +494,3 @@
     }
-    if (method === "GET" && SHELL[path]) return { status: 200, body: layout(SHELL[path], '<div id="app"></div>', '<link rel="stylesheet" href="/chat.css"><script type="module" src="/app/main.js"></script>') }; // the app's shell: main.js draws the rest from GET /api/home, /api/backlog, /api/start and /api/track
+    if (method === "GET" && SHELL[path]) return { status: 200, body: layout(SHELL[path], '<div id="app"></div>', '<script src="/app/theme.js"></script><link rel="stylesheet" href="/chat.css"><script type="module" src="/app/main.js"></script>') }; // the app's shell: main.js draws the rest from GET /api/home, /api/backlog, /api/start and /api/track
     if (method === "GET" && path === "/events") {
```

```js task-1-code
apply([
  ["home/AGENTS.md","Only the shell loads a script (`/app/main.js`); the confirm and release pages have none (see the lock). ","Only the shell loads scripts: `/app/theme.js`, a plain script in its head that sets `data-theme` on `<html>` from `localStorage[\"forge.theme\"]` before the first paint, and `/app/main.js`; the confirm and release pages have none (see the lock) and follow the system's theme. A colour has its light and its dark value in one `light-dark()` (`COLORS` in `design.js`, `:root` in `page.js`), never in a `prefers-color-scheme` rule, which would not follow the switch. `light-dark()` needs Chrome 123, Safari 17.5 or Firefox 120: `themed` in `design.js` writes the light values plain first and the pairs inside `@supports`, so an older browser gets the light page. "],
  ["home/chat-page.js","import { chatMarkdown, pic } from \"./markdown.js\";\n","import { chatMarkdown, pic } from \"./markdown.js\";\nimport { themed } from \"./design.js\";\n"],
  ["home/chat-page.js","= \":root{--ok:#10b981;","= themed(\":root{--ok:light-dark(#10b981,#34d399);--fail:light-dark(#dc2626,#f87171);--failtx:light-dark(#b91c1c,#fca5a5);--oktx:light-dark(#047857,#6ee7b7);--warn:light-dark(#b45309,#fbbf24);--live:light-dark(#3b82f6,#60a5fa);--paper:light-dark(var(--bg),#1e1e21)}\") + \"","\\n.chatbox{display:grid;grid-t"],
]);
```

5. Run the Verify command, then `node --test home/*.test.js`: no test fails (one is a known `todo`). Run `node home/layout-check.mjs --require` too: exit 0.

**Verify:** `node --test home/design.test.js home/app.test.js`

## Task 2
**Three facts the screen needs from the server, and a line that says only what the agent does**

**Exists because:** the page cannot tell "the engine is down" from "nothing is running", has no link to a repository's issues, and a reload of `/done` is a 404. The line under a title says "full access", "task 2 of 6" and "blocked: true", which a column shows or nobody can use.

**Model:** sonnet

**Files:** `home/api.test.js`, `home/model.test.js`, `home/AGENTS.md`, `home/model.js`, `home/server.js`

**Interfaces:** Takes nothing. Gives:
- `GET /done` answers the app's shell, titled "Done this week".
- `GET /api/home` has `engineDown` (boolean): the engine's last read failed.
- `GET /api/backlog` has `issuesUrl`: the https address of the repository's issues, or null.
- `t.line` (`trackFacts` in `home/model.js`) is a run's reason without "full access", "sandboxed run", "not locked in", "task n of m" and a bare "blocked"; a real reason of a block stays, without its prefix. `runLine` and the Track page do not change.

**Steps, test first:**

1. Notes. Pattern: the fields beside them in `home/server.js`. The three facts are a pass-through of what the server already holds. Add no other server change in this plan.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-2-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
```

```diff task-2-tests
diff --git a/home/api.test.js b/home/api.test.js
--- a/home/api.test.js
+++ b/home/api.test.js
@@ -40,3 +40,3 @@
   const d = await home(app), t = rowOf(d, "run::f1:/r/forge").t, repo = { root: "/r/forge", label: "forge", icon: "hammer" };
-  assert.deepEqual(t, { repo, branch: "feat/x", status: { group: "work", sub: null }, title: "Full access run", line: "full access · it waits", phase: { at: 2, word: "Building" }, plan: null, issue: null, runs: { where: "forge", model: "opus" }, pr: null, last: t.last, activity });
+  assert.deepEqual(t, { repo, branch: "feat/x", status: { group: "work", sub: null }, title: "Full access run", line: "it waits", phase: { at: 2, word: "Building" }, plan: null, issue: null, runs: { where: "forge", model: "opus" }, pr: null, last: t.last, activity });
   assert.ok(Number.isInteger(t.last));
@@ -485,3 +485,3 @@
 
-test("GET /, /backlog and /start answer the app's shell with the page's title; /app is gone", async () => {
+test("GET /, /backlog, /done and /start answer the app's shell with the page's title; /app is gone", async () => {
   const { app } = setup();
@@ -489,3 +489,3 @@
   const shells = [];
-  for (const [path, title] of [["/", "Home"], ["/backlog", "Backlog"], ["/start", "Start work"]]) {
+  for (const [path, title] of [["/", "Home"], ["/backlog", "Backlog"], ["/done", "Done this week"], ["/start", "Start work"]]) {
     const r = await get(path);
@@ -652 +652,22 @@
 });
+
+test("GET /api/home says when the engine's last read failed, and only then: a list that is cut short is a warning", async () => {
+  const { f, app } = setup(), down = async () => { const d = JSON.parse((await app(rq({ path: "/api/home", query: new URLSearchParams("repo=/r/forge") }))).body); return [d.engineDown, d.warns.filter((w) => /^run/i.test(w)).length]; };
+  assert.deepEqual(await down(), [false, 0]);
+  const was = f.store.get("forge.muster.");
+  f.store.set("forge.muster.", { ...was, files: { ...was.files, omitted: 2 } });
+  assert.deepEqual(await down(), [false, 1]);
+  f.store.set("forge.muster.", { ...was, files: { ...was.files, ok: false, error: "status exited 1" } });
+  assert.deepEqual(await down(), [true, 1]);
+  f.store.delete("forge.muster.");
+  assert.deepEqual(await down(), [false, 0]); // no engine on this machine: Home works with git and gh
+});
+
+test("GET /api/backlog names the page of the repository's issues on GitHub, or null", async () => {
+  const { f, app } = blApp();
+  assert.equal((await backlog(app)).issuesUrl, null);
+  f.core.repos[0].data.repoUrl = "https://github.com/o/forge";
+  assert.equal((await backlog(app)).issuesUrl, "https://github.com/o/forge/issues");
+  f.core.repos[0].data.repoUrl = "http://git.example/o/forge";
+  assert.equal((await backlog(app)).issuesUrl, null);
+});
diff --git a/home/model.test.js b/home/model.test.js
--- a/home/model.test.js
+++ b/home/model.test.js
@@ -1604,2 +1604,8 @@
   assert.equal(trackFacts("needs", { title: "x", meta: "r · needs a design", item: { needed: {}, agents: [], issues: [4] } }).line, "r · needs a design");
+  // The line of a run says only what the agent does: no part that a column shows, no word of the engine's.
+  const line = (reason, run = {}) => of({ reason, run: { kind: "sandboxed", ...run } }).line;
+  assert.deepEqual([line("full access · Drawing three directions"), line("sandboxed run · blocked: tests failed 3 times · in CI · Working"), line("not locked in · blocked: true · task 2 of 6 · coder · Working"), line("sandboxed run · blocked: blocked"), line("full access")], ["Drawing three directions", "tests failed 3 times · in CI · Working", "coder · Working", "", ""]);
+  assert.equal(of({ reason: "blocked · task 2 of 6" }).line, "blocked · task 2 of 6"); // no run: the agent's own words
+  const real = { kind: "sandboxed", runState: "working", actor: "engine", lockedIn: true, blocked: null, tasks: { done: 1, total: 6 }, text: "Writing the guard" };
+  assert.equal(of({ reason: runLine({ run: real, requests: [] }).join(" · "), run: real }).line, "Writing the guard");
   assert.equal(trackFacts("backlog", { title: "i" }), null); assert.equal(trackFacts("planned", { title: "i", item: { issue: {} } }), null);
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-2-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
awk '/^```js (apply|task-2-code)$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | node --input-type=module
```

```diff task-2-code
diff --git a/home/model.js b/home/model.js
--- a/home/model.js
+++ b/home/model.js
@@ -679,2 +679,5 @@
 // The model is known only for a session in Forge that was started with one (`model` in `muster relay list --json`): the engine's status names no model.
+// line: what the agent does. A run's reason (runLine) goes without the parts that a column of the row shows, or that are the engine's own words; a real reason of a block stays, without its prefix.
+const SHOWN = new Set(["full access", "sandboxed run", "not locked in", "blocked: true", "blocked: blocked"]);
+const doingOf = (text) => text.split(" · ").filter((p) => !SHOWN.has(p) && !/^task \d+ of \d+$/.test(p)).map((p) => p.replace(/^blocked: /, "")).join(" · ");
 export function trackFacts(lane, row, { repo = null, relay = null } = {}) {
@@ -683,4 +686,5 @@
   const agents = it.agents ?? [], live = !!relay && relay.state !== "gone", p = it.progress?.total ? it.progress : r?.tasks, c = it.pr?.checks;
+  const said = it.reason ?? row.meta ?? "";
   const where = r?.lockedIn ? "sandbox" : live || agents.some((a) => a.mux === "relay") ? "forge" : agents.length || r?.chat ? "terminal" : null;
-  return { repo, branch: it.branch ?? null, status: statusOf(it, lane), title: row.title, line: it.problem?.text ?? it.reason ?? row.meta ?? "", phase: phaseAt(it), plan: p?.total ? { done: p.done, total: p.total } : null,
+  return { repo, branch: it.branch ?? null, status: statusOf(it, lane), title: row.title, line: it.problem?.text ?? (r ? doingOf(said) : said), phase: phaseAt(it), plan: p?.total ? { done: p.done, total: p.total } : null,
     issue: it.closes?.[0] ?? it.issues?.[0] ?? null, runs: { where, model: where === "forge" && live ? relay.model ?? null : null },
diff --git a/home/server.js b/home/server.js
--- a/home/server.js
+++ b/home/server.js
@@ -7,3 +7,3 @@
 import { fileURLToPath, pathToFileURL } from "node:url";
-import { createLoader, GH_TTL, CLAUDE } from "./load.js";
+import { createLoader, GH_TTL, CLAUDE, MUSTER } from "./load.js";
 import { nodeAdapter, run } from "./adapter.js";
@@ -130,3 +130,3 @@
 // The app's own files (GET /app/<name>.js): a name outside this list is 404, and a request path is never joined into a file path.
-const SHELL = { "/": "Home", "/backlog": "Backlog", "/start": "Start work", "/track": "Track" }; // the app's shell: one page for each address, with its title
+const SHELL = { "/": "Home", "/backlog": "Backlog", "/done": "Done this week", "/start": "Start work", "/track": "Track" }; // the app's shell: one page for each address, with its title
 const APP_FILES = ["theme.js", "icons.js", "logic.js", "taps.js", "chat.js", "views.js", "main.js"];
@@ -278,3 +278,3 @@
       title: homeTitle(view), countKnown: countKnown(view), here: here && { root: here.root, name: here.root.split("/").pop() }, repos: repos.map((r) => ({ ...r, counts: repoCounts(r.root, facts) })),
-      loaded: !!view.loaded, refreshing: !!view.refreshing, up: !!view.up, codeChanged: !!view.codeChanged, warns: [...view.errs, ...view.musterErrs], links: view.links,
+      loaded: !!view.loaded, refreshing: !!view.refreshing, up: !!view.up, codeChanged: !!view.codeChanged, warns: [...view.errs, ...view.musterErrs], engineDown: !!A.cache.get(MUSTER)?.files?.error, links: view.links,
       toasts: [toastOf(view.said)].filter(Boolean), picks: Object.fromEntries([...texts].map(([root, text]) => [root, pickRows(offered(text))])),
@@ -481,3 +481,3 @@
       return { status: 200, headers: JSON_HEAD, body: JSON.stringify({
-        here: { root: here.root, name: here.root.split("/").pop() }, repos: core.repos.map((r) => ({ root: r.root, label: repoLabel(r, core.repos) })), up, stale, by, q,
+        here: { root: here.root, name: here.root.split("/").pop() }, issuesUrl: httpsOnly(core.repos.find((r) => r.root === here.root)?.data.repoUrl + "/issues"), repos: core.repos.map((r) => ({ root: r.root, label: repoLabel(r, core.repos) })), up, stale, by, q,
         filters: BACKLOG_FILTERS.filter(([k]) => k !== "yours" || me).map(([key, label]) => ({ key, label, on: key === by })),
```

```js task-2-code
apply([
  ["home/AGENTS.md","`/backlog`, ","`/backlog`, `/done`, "],
  ["home/AGENTS.md","a row whose repository has no folder on this machine counts for none. ","a row whose repository has no folder on this machine counts for none. `engineDown` is true while the engine's last read failed (not for a list that is cut short, and not on a machine with no engine). `/api/backlog` has `issuesUrl`, the repository's issues on GitHub, or null. The `line` of `t` says only what the agent does: `trackFacts` takes a run's reason without \"full access\", \"sandboxed run\", \"not locked in\", \"task n of m\" and a bare \"blocked\", which the columns show; the Track page keeps the whole text (`runLine`). "],
]);
```

5. Run the Verify command, then `node --test home/*.test.js`: no test fails (one is a known `todo`). Run `node home/layout-check.mjs --require` too: exit 0.

**Verify:** `node --test home/api.test.js home/model.test.js`

## Task 3
**The rules of the lists, and the state map of where the person is**

**Exists because:** without one pure rule for each decision, the page and its test would each have their own, and a blank page or a wrong count would pass.

**Model:** opus, because the routing, filter and empty-state rules are what every later task and the walk rest on

**Files:** `home/list.test.js`, `home/states.test.js`, `home/AGENTS.md`, `home/app/icons.js`, `home/app/logic.js`, `home/states.js`

**Interfaces:** Takes from Task 2: `engineDown`, `issuesUrl`. Gives, from `home/app/logic.js` (all pure):
- A place is `{ view: "home"|"backlog"|"done", repo: root|null, group: "repo"|"status", needs: boolean }`. `placeOf(route)` and `placeHref(place, find = {})` turn an address into it and back (`/`, `/backlog`, `/done`; query `repo`, `group=status`, `needs=1`; `find` is the Backlog's `{ q, by, label }`). `toView(at, view)`, `toRepo(at, root)`, `toGroup(at)`, `toNeeds(at)` give the next place. `VIEWS`, `isList(page)`, `listRoute(href)`, `underOf(route, under)` (the last list's address), `themeOf(saved, dark)`.
- `filterOf(at, home)`, `rowsOf(home, view, repo)`, `needsMe(row)`, `talliesOf(home, repo)` -> `{ needs, working }`, `countOf(view, repo, home, backlogs)` -> number or null (not known).
- `screenOf(at, { home, backlogs, failed })` -> `{ kind: "rows", groups }` or one empty state `{ kind, title, text?, act?, link? }`. `backlogs` is root -> `GET /api/backlog`'s data or `"failed"`.
- `needsSay(n, home)` -> `[number, why or null]`: how many need the person, and what to say when Home cannot know (`countKnown` is false): `"2+"` or `"?"` with "Can't tell …" and the server's reason, the words of `laneSays` in `home/model.js`. `screenOf` then gives the state `unknown`, and no heading says that nothing is there.
- In the Backlog a repository whose issues could not be read is a group with `failed: true` and no rows. Only when none could be read is the whole page the state `unread`.
- `startOff(home, places)` -> why Start work is off, or null. An engine that does not answer turns nothing off: a Full access start needs none. `headOf(at, home)`, `titleOf(at, home, n)`.
- For a row: `buttonOf(row, repo)` -> `{ button: { kind: "post"|"link"|"open"|"off", label, … } | null, more }`, `iconOf(row)`, `phaseWord(phase)`, `whereOf(t)`, `ago(ms, now)`, `traceOf(activity, bars)` -> `{ width, paths: [[class, d]] }`.
- `home/app/icons.js`: `logo`, `list`, `check`, `v-home`, `v-backlog`, `v-done` and the states `s-*`. Their colours are classes (`p-y`, `p-r`, `p-g`, …), which Task 4 styles.
- `home/states.js`: `WHERE`, `WHERE_STEPS`, `WHERE_DATA` (table 3).

**Steps, test first:**

1. Notes. Pattern: tables 1 and 2 of `home/states.js` and the `walk` in `home/states.test.js`. The walk calls the same functions as the page. It visits 432 states and 3888 steps, and draws the 24 lists with 10 kinds of data through the real server (`createApp` with `fake.js`).
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-3-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
```

```diff task-3-tests
diff --git a/home/list.test.js b/home/list.test.js
new file mode 100644
--- /dev/null
+++ b/home/list.test.js
@@ -0,0 +1,89 @@
+// The list views: the rules of a row (logic.js) and what the components draw (views.js).
+import { test } from "node:test";
+import assert from "node:assert/strict";
+import { buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, startOff, screenOf, talliesOf, rowsOf } from "./app/logic.js";
+import { ICONS } from "./app/icons.js";
+
+const T = (group, sub = null, over = {}) => ({ repo: { root: "/r/a", label: "a", icon: "hammer" }, branch: "feat/x", status: { group, sub }, title: "X", line: "it waits", phase: null, plan: null, issue: null, runs: { where: null, model: null }, pr: null, last: null, activity: null, ...over });
+const ROW = (t, over = {}) => ({ key: "run::x", lane: "needs", root: "/r/a", title: "X", href: "/track?repo=%2Fr%2Fa&path=%2Fw%2Fx", url: null, urlLabel: "Open on GitHub", dense: false, ref: "", meta: "", icon: "circle", tone: null, card: { tone: "you", label: "Needs you", text: "", facts: [] }, deliveries: [], acts: [], ask: null, t, ...over });
+const Q = (over = {}) => ({ id: "q1", kind: "build", caption: "Review", tool: null, note: null, permission: null, typed: null, cleanup: null, questions: [{ html: "<p>Go?</p>", multi: false, choices: [{ label: "Merge", hint: "", rec: true, disabled: false }, { label: "Send back", hint: "", rec: false, disabled: false }] }], ...over });
+const NEXT = { label: "Start", post: "/next", fields: { key: "k", repo: "/r/a", step: "Start" }, pick: true }, STOP = { label: "Stop", post: "/stop", fields: { card: "c" }, nokey: true };
+
+test("buttonOf: a tap that needs no reading is the button itself, and the rest stands behind it", () => {
+  const of = (sub, over) => { const { button: b, more } = buttonOf(ROW(T("needs", sub), over), "/r/a"); return [b?.kind ?? null, b?.label ?? null, more]; };
+  assert.deepEqual(buttonOf(ROW(T("needs", "merge"), { ask: { requests: [Q()] } }), "/r/a"), { button: { kind: "post", label: "Merge", action: "/answer", fields: { id: "q1", repo: "/r/a" }, name: "pick", value: "Merge" }, more: true });
+  const off = Q(); off.questions[0].choices[0].disabled = true;
+  assert.deepEqual(of("merge", { ask: { requests: [off] } }), ["open", "Answer…", false]); // the choice that is recommended cannot run now
+  const release = Q({ kind: "question", questions: [{ html: "x", multi: false, choices: [{ label: "Release now", rec: false, disabled: false, href: "http://127.0.0.1:8803/release?id=q1" }, { label: "Don't release", disabled: false }] }] });
+  assert.deepEqual(buttonOf(ROW(T("needs", "release"), { ask: { requests: [release] } })).button, { kind: "link", label: "Release now", href: "http://127.0.0.1:8803/release?id=q1" }); // the release code is asked on its own page
+  assert.deepEqual(of("review", { ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), ["link", "Review", true]);
+  assert.equal(buttonOf(ROW(T("needs", "review"))).button.href, "/track?repo=%2Fr%2Fa&path=%2Fw%2Fx&tab=pr");
+});
+
+test("buttonOf: a question or a command is read before it is answered, so its button opens the row", () => {
+  const of = (ask, over = {}) => { const { button: b, more } = buttonOf(ROW(T("needs", "answer"), { ask, ...over }), "/r/a"); return [b?.kind, b?.label, more]; };
+  assert.deepEqual(of({ requests: [Q({ kind: "question" })] }), ["open", "Answer…", false]);
+  assert.deepEqual(of({ requests: [Q(), Q({ id: "q2" })] }), ["open", "Answer…", false]);
+  assert.deepEqual(of({ requests: [Q({ kind: "cleanup" })] }), ["open", "Answer…", false]);
+  assert.deepEqual(of({ requests: [Q({ kind: "permission", permission: { command: "rm x", why: null }, questions: [] })] }), ["open", "Allow…", false]);
+  assert.deepEqual(of({ approve: { card: "c", id: "s1", text: "ls" } }), ["open", "Allow…", false]);
+  assert.deepEqual(of({ reply: { card: "c", expectAsk: "a1", questions: [{ text: "A?", options: [] }] } }), ["open", "Answer…", false]);
+  assert.deepEqual(of({ reply: { card: "c", expectAsk: "", questions: [] } }, { acts: [NEXT] }), ["open", "Reply", false]);
+  assert.deepEqual(of({ noReply: { card: "c", why: "Its session ended." } }), ["off", "Reply", true]);
+  assert.deepEqual(of(null, { acts: [{ label: "Done", post: "/activated", fields: {}, nokey: true }] }), ["open", "Open", false]); // never the button that Enter must not press
+});
+
+test("buttonOf: a row that nobody waits for has its next step or none, and Stop, Archive, Try again and a Reply stand behind it", () => {
+  const of = (group, over) => { const { button: b, more } = buttonOf(ROW(T(group), over), "/r/a"); return [b?.kind ?? null, b?.label ?? null, more]; };
+  assert.deepEqual(of("idle", { acts: [NEXT] }), ["post", "Start", true]); // more: the agent menu
+  assert.deepEqual(buttonOf(ROW(T("idle"), { acts: [{ label: "Open agent", focus: { key: "k", repo: "/q" } }] }), "/r/a").button, { kind: "post", label: "Open agent", action: "/focus", fields: { key: "k", repo: "/q" } });
+  assert.deepEqual(of("idle", { acts: [{ label: "Start", cls: "btn", href: "/start?issue=7" }] }), ["link", "Start", false]);
+  assert.deepEqual(of("work", { acts: [STOP], ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), [null, null, true]);
+  assert.deepEqual(of("work", { acts: [{ label: "Started", done: true }] }), [null, null, false]);
+  assert.deepEqual(of("stuck", { acts: [{ label: "Try again", post: "/retry", fields: {} }, { label: "Archive", post: "/archive", fields: {} }] }), ["open", "Open", false]);
+  assert.deepEqual(of("work", { deliveries: ["Not delivered"] }), [null, null, true]);
+});
+
+test("a row's small texts: the phase in one word, where it runs, and how long ago", () => {
+  assert.deepEqual(["Designing", "Planning", "Building", "Debugging", "Reviewing", "Merging", "Merged", "Release", "Live"].map((word) => phaseWord({ at: 0, word })), ["Design", "Plan", "Build", "Debug", "Review", "Merge", "Merged", "Release", "Live"]);
+  assert.equal(phaseWord(null), "");
+  assert.deepEqual([whereOf({ runs: { where: "forge", model: "opus" } }), whereOf({ runs: { where: null, model: null } })], [{ place: "Forge", model: "opus" }, { place: "", model: "" }]);
+  const now = 1e12, min = 60000;
+  assert.deepEqual([null, now, now - 59 * min, now - 60 * min, now - 23 * 60 * min, now - 49 * 60 * min].map((t) => ago(t, now)), ["", "now", "59m", "1h", "23h", "2d"]);
+});
+
+test("traceOf: 24 buckets as bars, a cross for a failed tool, a tick for a commit, yellow where the run waited; no activity is a quiet line", () => {
+  const zero = () => Array(24).fill(0), a = { step: 300, end: 0, tools: zero(), failed: zero(), waiting: zero(), commits: zero() }, count = (t, k) => (Object.fromEntries(t.paths)[k]?.match(/M/g) ?? []).length;
+  const none = traceOf(null);
+  assert.deepEqual([none.width, none.paths.map(([k]) => k), count(none, "base")], [72, ["base"], 24]);
+  a.tools[4] = 9; a.tools[6] = 1; a.failed[4] = 1; a.commits[6] = 2; a.waiting[7] = 300; a.waiting[8] = 300; a.waiting[9] = 20;
+  const one = traceOf(a), two = traceOf(a, 2);
+  assert.deepEqual(["base", "work", "quiet", "wait", "failed", "commit"].map((k) => count(one, k)), [4, 2, 16, 1, 2, 1]); // a cross is two strokes
+  assert.deepEqual([two.width, count(two, "work"), count(two, "wait")], [144, 4, 1]);
+  for (const [, d] of [...one.paths, ...two.paths]) assert.doesNotMatch(d, /NaN|undefined/);
+});
+
+const HOME = (rows, over = {}) => ({ loaded: true, countKnown: !over.engineDown, engineDown: false, up: true, here: { root: "/r/a", name: "a" }, repos: [{ root: "/r/a", label: "a", icon: "hammer" }, { root: "/r/b", label: "b", icon: "leaf" }], links: [], warns: [], picks: {}, refreshing: false, codeChanged: false, lanes: [{ key: "needs", rows }], ...over });
+const AT = { view: "home", repo: null, group: "repo", needs: false };
+
+test("the groups: by status in the page's order, by repository with what needs the person first, and a row with no repository of Home's is never lost", () => {
+  const make = (key, group, sub, over) => ROW(T(group, sub, over), { key }), rows = [make("w", "work"), make("rel", "needs", "release"), make("s", "stuck"), make("i", "idle"), make("a", "needs", "answer"), make("v", "wrap"), make("lost", "needs", "other", { repo: null }), make("else", "work", null, { repo: { root: null, label: "far", icon: "box" } })], home = HOME(rows);
+  const by = (over) => screenOf({ ...AT, ...over }, { home }).groups.map((g) => [g.label, g.rows.map((r) => r.key).join(" ")]);
+  assert.deepEqual(by({ group: "status" }), [["Answer", "a"], ["Release", "rel"], ["Other", "lost"], ["Stuck", "s"], ["Wrapping up", "v"], ["Working", "w else"], ["Idle", "i"]]);
+  assert.deepEqual(by({}), [["a", "a rel s v w i"], ["b", ""], ["No repo", "lost"], ["far", "else"]]);
+  assert.deepEqual(by({ needs: true }), [["a", "a rel s"], ["No repo", "lost"]]);
+  assert.deepEqual(by({ repo: "/r/a", group: "status", needs: true }).map(([l]) => l), ["Answer", "Release", "Stuck"]);
+  assert.deepEqual([talliesOf(home), talliesOf(home, "/r/a"), rowsOf(home, "home").length], [{ needs: 4, working: 3 }, { needs: 3, working: 2 }, 8]);
+  for (const r of rows) if (iconOf(r)) assert.ok(iconOf(r) in ICONS, iconOf(r));
+});
+
+test("startOff: Start work is off with its reason when there is nothing to start in, or no place can open an agent; an engine that does not answer turns nothing off", () => {
+  const off = [{ key: "terminal", off: "No window." }, { key: "forge", off: "Relay is off." }];
+  assert.equal(startOff(HOME([])), null);
+  assert.equal(startOff(HOME([], { engineDown: true })), null); // a Full access start needs no engine
+  assert.equal(startOff(HOME([], { repos: [] })), "No repo to start work in");
+  assert.equal(startOff(null), "Home has not loaded yet");
+  assert.equal(startOff(HOME([], { up: false })), null); // the places are not read yet
+  assert.equal(startOff(HOME([], { up: false }), [off[0], { key: "forge", off: null }]), null);
+  assert.equal(startOff(HOME([], { up: false }), off), "No window. Relay is off.");
+});
diff --git a/home/states.test.js b/home/states.test.js
--- a/home/states.test.js
+++ b/home/states.test.js
@@ -7,4 +7,7 @@
 import { tapsOf } from "./app/taps.js";
-import { answered, unanswered } from "./app/logic.js";
-import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS } from "./states.js";
+import { answered, unanswered, routeOf, hrefOf, placeOf, placeHref, toView, toRepo, toGroup, toNeeds, listRoute, underOf, themeOf, screenOf, countOf, titleOf, headOf, needsMe, needsSay } from "./app/logic.js";
+import { createApp } from "./server.js";
+import { fakeCore, seed } from "./fake.js";
+import { emptyData } from "./load.js";
+import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS, WHERE, WHERE_STEPS, WHERE_DATA } from "./states.js";
 
@@ -249 +252,140 @@
 }
+
+// --- Table 3: where the person is ---
+// The world is what main.js keeps: the address, the last list (sessionStorage), the saved theme (localStorage) and the window. Each step calls the functions that main.js and the components call; a reload makes the world again from what a browser keeps.
+const place3 = () => ({ href: "/", under: "/", saved: null, width: "full" });
+const visit = (w, href) => { w.href = href; w.under = underOf(routeOf(href), w.under); };
+const at3 = (w) => placeOf(listRoute(w.under));
+const view3 = (w) => ({ page: { start: "start", track: "track" }[routeOf(w.href).page] ?? "list", ...at3(w), width: w.width, theme: themeOf(w.saved, false) });
+const onList = (v) => v.page === "list", moves = (f) => (w, p) => visit(w, placeHref(f(at3(w), p)));
+const only = (name) => (a, b) => { const can = WHERE_STEPS.find(([n]) => n === name)[1], bad = Object.keys(a).filter((k) => a[k] !== b[k] && !can.includes(k)); return bad.length ? "it changed " + bad : null; };
+const STEPS3 = [
+  { name: "pick a view", params: WHERE.view, can: onList, apply: moves(toView), wants: (a, b, p) => b.view === p && !b.needs },
+  { name: "pick a repository", params: WHERE.repo, can: onList, apply: moves(toRepo), wants: (a, b, p) => b.repo === p },
+  { name: "switch the grouping", params: [0], can: onList, apply: moves(toGroup), wants: (a, b) => b.group !== a.group },
+  { name: "switch what needs me", params: [0], can: onList, apply: moves(toNeeds), wants: (a, b) => b.view === "home" && b.needs !== a.needs },
+  { name: "resize", params: WHERE.width, apply: (w, p) => { w.width = p; }, wants: (a, b, p) => b.width === p },
+  { name: "flip the theme", params: [0], apply: (w) => { w.saved = themeOf(w.saved, false) === "dark" ? "light" : "dark"; }, wants: (a, b) => b.theme !== a.theme },
+  { name: "open Start work", params: [0], can: onList, apply: (w) => visit(w, hrefOf({ page: "start", params: { repo: "/r/b" } })), wants: (a, b) => b.page === "start" },
+  { name: "open a track", params: [0], can: onList, apply: (w) => visit(w, hrefOf({ page: "track", params: { repo: "/r/b", path: "/w/b" } })), wants: (a, b) => b.page === "track" },
+  { name: "come back", params: [0], can: (v) => !onList(v), apply: (w) => visit(w, hrefOf(listRoute(w.under))), wants: (a, b) => b.page === "list" },
+  { name: "reload", params: [0], apply: (w) => { const { href, under, saved, width } = JSON.parse(JSON.stringify(w)); Object.assign(w, { href, saved, width, under: underOf(routeOf(href), under) }); }, wants: () => true },
+].map((s) => ({ ...s, post: (a, b, p) => only(s.name)(a, b) ?? (s.wants(a, b, p) ? null : "it did not do it") }));
+const INVARIANTS3 = [
+  { name: "a value is one of the table's", holds: (v) => Object.entries(WHERE).every(([k, list]) => list.includes(v[k])) },
+  { name: "only Home shows only what needs me", holds: (v) => !v.needs || v.view === "home" },
+  { name: "the address of a list gives the same place", holds: ({ view, repo, group, needs }) => same(placeOf(routeOf(placeHref({ view, repo, group, needs }))), { view, repo, group, needs }) },
+];
+const LIVE3 = WHERE.view.map((v) => ({ name: `${v} can be reached with every repository`, by: STEPS3.map((s) => s.name), from: () => true, to: (x) => x.page === "list" && x.view === v && x.repo === null }));
+const seen3 = walk({ init: place3, view: view3, actions: STEPS3, invariants: INVARIANTS3, liveness: LIVE3 });
+
+test("where: no step breaks its rule, and the filter and the grouping survive each other step", () => assert.deepEqual(seen3.fails, []));
+
+test("where: the walk makes each step of the table and no other, and reaches each value", (t) => {
+  t.diagnostic(`${seen3.nodes.size} states, ${seen3.edges.length} steps`);
+  assert.deepEqual([...new Set(seen3.edges.map((e) => e.action))].sort(), WHERE_STEPS.map(([n]) => n).sort());
+  for (const [k, list] of Object.entries(WHERE)) assert.deepEqual(list.filter((x) => ![...seen3.nodes.values()].some((n) => n.view[k] === x)), [], k);
+  assert.equal(seen3.nodes.size, 3 * (2 + 1 + 1) * 3 * 2 * 3 * 2); // page, view with needs, repo, group, width, theme: every combination
+});
+
+test("where: the walk sees a defect: a view that forgets the filter", () => {
+  const broken = STEPS3.map((s) => (s.name === "pick a view" ? { ...s, apply: moves((at, v) => ({ ...toView(at, v), repo: null })) } : s));
+  assert.ok(walk({ init: place3, view: view3, actions: broken, invariants: INVARIANTS3, liveness: [] }).fails.some((f) => f.name === "postcondition: pick a view" && f.why === "it changed repo"));
+});
+
+// The data of each line of WHERE_DATA, as the server sends it: two repositories, /r/a and /r/b.
+const served = async (change = () => {}, repos = ["/r/a", "/r/b"]) => {
+  const f = fakeCore(); seed(f);
+  const files = f.store.get("forge.muster.").files, now = Math.floor(Date.now() / 1000), wt = (root) => "/w/" + root.at(-1);
+  Object.assign(files, { runs: [], requests: [] });
+  f.core.repos = repos.map((root) => ({ root, on: null, error: null, data: { ...emptyData(), nwo: "o/" + root.at(-1), repoUrl: "https://github.com/o/" + root.at(-1), worktrees: [{ path: root, branch: "main", main: true }] } }));
+  for (const root of repos) f.store.set(f.core.issuesKey(null, root), { at: Date.now(), data: [] });
+  const track = (root, merged = false) => { const d = f.core.repos.find((r) => r.root === root).data, path = wt(root) + (merged ? "m" : ""); d.worktrees.push({ path, branch: "feat/" + path.at(-1), main: false }); d.docs[path] = { design: null, plan: null, designText: null }; d.ages[path] = now; d.ahead[path] = 1;
+    if (merged) d.prs = [{ id: "P", number: 4, title: "Merged", body: "", url: "https://github.com/o/a/pull/4", isDraft: false, state: "MERGED", mergedAt: new Date().toISOString(), headRefName: "feat/" + path.at(-1) }]; };
+  await change({ f, files, track });
+  f.core.homeIssues = () => {}; // no read behind the answer: what is known here is what the case says
+  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" }), get = async (path, q) => JSON.parse((await app({ method: "GET", path, query: new URLSearchParams(q), form: new URLSearchParams(""), headers: {} })).body);
+  const home = await get("/api/home", {});
+  return { home, backlogs: Object.fromEntries(await Promise.all(home.repos.map(async (r) => [r.root, await get("/api/backlog", { repo: r.root })]))) };
+};
+const ISSUE = { number: 7, title: "Seven", url: "https://github.com/o/a/issues/7", createdAt: "2026-12-01T00:00:00Z", labels: [], author: null, body: "" };
+const nothing = await served(), DATA3 = {
+  "nothing read yet": {},
+  "the first read failed": { failed: true },
+  "no repositories": await served(() => {}, []),
+  "the engine is down": await served(({ files }) => Object.assign(files, { ok: false, error: "status exited 1" })),
+  "the issues are loading": { home: nothing.home, backlogs: {} },
+  "GitHub did not answer": { home: nothing.home, backlogs: { "/r/a": "failed", "/r/b": { ...nothing.backlogs["/r/b"], stale: true } } },
+  "one repository's issues failed": { home: nothing.home, backlogs: { "/r/a": { ...nothing.backlogs["/r/a"], total: 1, rows: [{ number: 7, title: "Seven" }] }, "/r/b": "failed" } },
+  "not known": await served(({ f }) => { f.core.homeErr = "gh failed"; }),
+  "nothing to show": nothing,
+  // /r/a has one of each; /r/b has nothing, so its filter is an idle repository.
+  rows: await served(({ f, files, track }) => { track("/r/a"); track("/r/a", true); f.store.set(f.core.issuesKey(null, "/r/a"), { at: Date.now(), data: [ISSUE] });
+    files.runs.push({ card: "c1", backend: "files", state: "reviewed", title: "Ring", repo: "o/a", clone: "/r/a", branch: "feat/ring", base: "main" });
+    files.requests.push({ id: "q1", kind: "question", backend: "files", run_card: "c1", questions: [{ text: "Retry?" }], choices: [["Retry", "Skip"]] }); }),
+};
+const lists = [...new Map([...seen3.nodes.values()].filter((n) => n.view.page === "list").map(({ view: { view, repo, group, needs } }) => [JSON.stringify([view, repo, group, needs]), { view, repo, group, needs }])).values()];
+
+test("where: every list with every data shows rows or exactly one empty state, never a blank page", () => {
+  assert.deepEqual(Object.keys(DATA3), Object.keys(WHERE_DATA));
+  assert.equal(lists.length, 24);
+  for (const [name, data] of Object.entries(DATA3)) for (const at of lists) {
+    const s = screenOf(at, data), what = `${name}, ${placeHref(at)}`;
+    if (s.kind === "rows") assert.ok(s.groups.some((g) => g.rows.length || g.failed), what);
+    else { assert.ok(s.title && !s.groups, what); if (s.kind !== "loading") assert.ok(s.act?.label && ["href", "again", "start"].filter((k) => k in s.act).length === 1, what); }
+    if (!at.repo && !at.needs) assert.equal(s.kind, WHERE_DATA[name][at.view] ?? "rows", what);
+  }
+});
+
+test("where: Home never says that nothing is there when it cannot know: it says Can't tell, with the server's reason", () => {
+  const { home, backlogs } = DATA3["not known"], at = { view: "home", repo: null, group: "repo", needs: false }, one = DATA3.rows.home;
+  assert.deepEqual([home.countKnown, home.warns], [false, ["gh failed"]]);
+  const says = (over, data = { home, backlogs }) => { const s = screenOf({ ...at, ...over }, data); return [s.title, s.text, s.act.label]; };
+  assert.deepEqual(says({}), ["Can't tell if an agent is at work.", "gh failed", "Try again"]);
+  assert.deepEqual(says({ repo: "/r/b" }), ["Can't tell if an agent is at work in b.", "gh failed", "Try again"]);
+  assert.deepEqual(says({ view: "done" }), ["Can't tell what was merged this week.", "gh failed", "Try again"]);
+  // Rows are there, and none of them waits: the rest may.
+  const part = { ...one, countKnown: false, warns: ["gh failed"], lanes: one.lanes.map((l) => (l.key === "needs" ? { ...l, rows: [] } : l)) };
+  assert.deepEqual(says({ needs: true }, { home: part }), ["Can't tell what needs you.", "gh failed", "Show all tracks"]);
+  assert.deepEqual(screenOf({ ...at, group: "status" }, { home: part }).groups.map((g) => g.none ?? null), ["Can't tell: gh failed", "Can't tell: gh failed", null]);
+  assert.deepEqual(screenOf(at, { home: part }).groups.map((g) => g.idle), ["Can't tell", "Can't tell"]);
+  assert.deepEqual([countOf("home", "/r/b", part), countOf("done", "/r/b", part), countOf("home", null, part)], [null, null, 1]); // no number is better than a wrong 0
+  assert.deepEqual([needsSay(0, part), needsSay(2, part), needsSay(0, one), needsSay(2, one)], [["?", "Can't tell what needs you: gh failed"], ["2+", "Can't tell if more needs you: gh failed"], ["0", null], ["2", null]]);
+});
+
+test("where: a repository whose issues could not be read is drawn with its name, never left out", () => {
+  const { home, backlogs } = DATA3["one repository's issues failed"], at = { view: "backlog", repo: null, group: "repo", needs: false }, says = (b) => screenOf(at, { home, backlogs: b }).groups?.map((g) => [g.label, g.rows.length, !!g.failed]);
+  assert.deepEqual(says(backlogs), [["a", 1, false], ["b", 0, true]]);
+  assert.deepEqual(says({ "/r/a": nothing.backlogs["/r/a"], "/r/b": { ...nothing.backlogs["/r/b"], stale: true } }), [["b", 0, true]]); // also when the others have none
+  assert.equal(screenOf({ ...at, repo: "/r/b" }, { home, backlogs }).title, "Home cannot read the issues of b.");
+});
+
+test("where: the empty states with a filter, and their words", () => {
+  const says = (name, over) => { const s = screenOf({ view: "home", repo: null, group: "repo", needs: false, ...over }, DATA3[name]); return [s.kind, s.title, s.text ?? null, s.act?.label ?? null, s.link?.label ?? null]; };
+  assert.deepEqual(says("rows", { repo: "/r/b" }), ["idle", "Nobody is working in b.", "A track shows here from its first prompt until it is live.", "Start work in b", null]);
+  assert.deepEqual(says("nothing to show", {}), ["first", "No agent is at work.", "Home shows each agent’s work in your repos, and what needs you.", "Start work", null]);
+  assert.deepEqual(says("rows", { view: "done", repo: "/r/b" }), ["nodone", "Nothing was merged in b this week.", "A track shows here after its change is merged and live.", "See what is running now", null]);
+  assert.deepEqual(says("nothing to show", { view: "done" }).slice(0, 2), ["nodone", "Nothing was merged this week."]);
+  assert.deepEqual(says("rows", { view: "backlog", repo: "/r/b" }), ["noissues", "No open issues in b.", "You can describe the work instead.", "Start work", "Open issues on GitHub"]);
+  assert.deepEqual(says("nothing to show", { view: "backlog" }), ["noissues", "No open issues in any repo.", "You can describe the work instead.", "Start work", null]);
+  assert.deepEqual(says("the engine is down", {}), ["engine", "Home cannot reach the engine.", "It is not running on your Mac, so Home cannot show what your agents are doing.", "Try again", null]);
+  assert.deepEqual(says("no repositories", {}), ["norepos", "No repos found.", "Home shows the repos in your forge-repos file, and that file lists none.", "Try again", null]);
+  assert.deepEqual(says("the issues are loading", { view: "backlog" }).slice(0, 2), ["loading", "Loading issues"]);
+  const { home, backlogs } = DATA3.rows, calm = { backlogs, home: { ...home, lanes: home.lanes.map((l) => (l.key === "needs" ? { ...l, rows: [] } : l)) } }, at = { view: "home", repo: null, group: "status", needs: false };
+  assert.deepEqual([screenOf({ ...at, needs: true }, calm).title, screenOf({ ...at, needs: true }, calm).act.href], ["Nothing needs you.", "/?group=status"]);
+  assert.deepEqual(screenOf(at, calm).groups.map((g) => [g.label, g.none ?? null]), [["Needs you", "Nothing needs you."], ["Working", "No agent is working."], ["Idle", null]]);
+  const none = screenOf({ ...at, view: "backlog" }, { home, backlogs: { "/r/a": { ...backlogs["/r/a"], rows: [], invite: "No issue matches \"x\"" }, "/r/b": backlogs["/r/b"] } });
+  assert.deepEqual([none.kind, none.title, none.act.label], ["nomatch", "No issue matches \"x\".", "Clear the search"]);
+});
+
+test("where: the count beside a view is the number of rows that its list shows for that filter, and the title names the filter", () => {
+  for (const [name, data] of Object.entries(DATA3)) for (const at of lists.filter((x) => !x.needs)) {
+    const s = screenOf(at, data), n = countOf(at.view, at.repo, data.home, data.backlogs), drawn = s.groups?.reduce((k, g) => k + g.rows.length, 0) ?? 0;
+    if (n !== null) assert.equal(n, drawn, `${name}, ${placeHref(at)}`); else assert.ok(!drawn || s.groups.some((g) => g.failed));
+  }
+  const { home } = DATA3.rows, label = { null: "", "/r/a": " · a", "/r/b": " · b" };
+  for (const at of lists) assert.equal(titleOf(at, home, 2), "(2) " + { home: "Home", backlog: "Backlog", done: "Done this week" }[at.view] + label[at.repo]);
+  assert.deepEqual([headOf({ view: "backlog", repo: "/r/gone" }, home), headOf({ view: "backlog", repo: "/x/new" }, null)], [{ view: "Backlog", repo: null }, { view: "Backlog", repo: "new" }]); // a repository Home does not know filters nothing; before the data the address is believed
+  const all = screenOf({ view: "home", repo: null, group: "repo", needs: true }, DATA3.rows);
+  assert.ok(all.groups.flatMap((g) => g.rows).every(needsMe));
+});
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-3-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
awk '/^```js (apply|task-3-code)$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | node --input-type=module
```

```diff task-3-code
diff --git a/home/app/icons.js b/home/app/icons.js
--- a/home/app/icons.js
+++ b/home/app/icons.js
@@ -27,2 +27,17 @@
   "triangle-alert": "<path d=\"m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3\"/><path d=\"M12 9v4\"/><path d=\"M12 17h.01\"/>",
+  // Forge's own: the logo, the views, and the states of a row (s-). A state's colours are classes of home.css (.p-y, .p-r, .p-g …): a style here would be refused by the CSP.
+  "logo": "<path transform=\"translate(0 3.2) scale(.8)\" fill=\"currentColor\" stroke=\"none\" d=\"M0 2h8V0h21v5.5c-4.5 0-7.5 2-7.5 5.5h2.5l2 11H8l2-11h2.5C12.5 6.5 7 4.5 0 4.5z\"/>",
+  "list": "<path d=\"M4 6h16M4 12h16M4 18h16\"/>",
+  "v-home": "<path d=\"M4 11l8-7 8 7v9H4z\"/>",
+  "v-backlog": "<path d=\"M4 13l3-8h10l3 8v6H4zM4 13h4.5l1.5 2.5h4l1.5-2.5H20\"/>",
+  "v-done": "<circle cx=\"12\" cy=\"12\" r=\"8\"/><path d=\"M8.5 12.2l2.5 2.5 4.5-5\"/>",
+  "check": "<path d=\"M5 12.8l4.5 4.6L19 7\"/>",
+  "s-you": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-y\" d=\"M2 1.5L14.5 8 2 14.5z\"/></g>",
+  "s-answer": "<g transform=\"scale(1.5)\" stroke=\"none\"><circle class=\"p-y\" cx=\"8\" cy=\"8\" r=\"6.7\"/><path class=\"p-k\" d=\"M5.9 6.5a2.1 2.1 0 1 1 3.2 1.8c-.7.4-1.1.8-1.1 1.5\"/><circle class=\"p-d\" cx=\"8\" cy=\"11.9\" r=\"1\"/></g>",
+  "s-review": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-y\" d=\"M.8 8C2.8 4.6 5.2 3 8 3s5.2 1.6 7.2 5c-2 3.4-4.4 5-7.2 5S2.8 11.4.8 8z\"/><circle class=\"p-d\" cx=\"8\" cy=\"8\" r=\"2.3\"/></g>",
+  "s-merge": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-l\" d=\"M4 4v8M4 5c0 3.5 3 4 7.5 4\"/><circle class=\"p-y\" cx=\"4\" cy=\"3.2\" r=\"2.3\"/><circle class=\"p-y\" cx=\"4\" cy=\"12.8\" r=\"2.3\"/><circle class=\"p-y\" cx=\"12.5\" cy=\"9\" r=\"2.3\"/></g>",
+  "s-release": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-y\" d=\"M8 1l6 6.3h-3.5V11h-5V7.3H2z\"/><path class=\"p-y\" d=\"M3 13h10v1.8H3z\"/></g>",
+  "s-stuck": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-r\" d=\"M5 .8h6L15.2 5v6L11 15.2H5L.8 11V5z\"/><path class=\"p-h\" d=\"M4 8h8\"/></g>",
+  "s-work": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-g p-1\" d=\"M2 5h3v8H2z\"/><path class=\"p-g p-2\" d=\"M6.5 2.5h3V13h-3z\"/><path class=\"p-g p-3\" d=\"M11 6h3v7h-3z\"/></g>",
+  "s-wrap": "<g transform=\"scale(1.5)\" stroke=\"none\"><circle class=\"p-o\" cx=\"8\" cy=\"8\" r=\"6.4\"/><path class=\"p-g p-t\" d=\"M8 8V3.2A4.8 4.8 0 0 1 12.8 8z\"/></g>",
 };
diff --git a/home/app/logic.js b/home/app/logic.js
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -6,3 +6,3 @@
 export const TRACK_PATH = "/track";
-const PAGES = { "/": "home", "/backlog": "backlog", "/start": "start", [TRACK_PATH]: "track" }, SELF = "http://home.invalid";
+const PAGES = { "/": "home", "/backlog": "backlog", "/done": "done", "/start": "start", [TRACK_PATH]: "track" }, SELF = "http://home.invalid";
 
@@ -172 +172,142 @@
 }
+
+// --- Where the person is: a view, a repository filter, a grouping and "only what needs me". The address holds all four; main.js, the components and the walk of states.test.js (table 3) use these functions and no others. ---
+export const VIEWS = [["home", "Home"], ["backlog", "Backlog"], ["done", "Done this week"]];
+export const isList = (page) => VIEWS.some(([v]) => v === page);
+// repo: a repository's root, or null for all. needs is Home's only.
+export const placeOf = ({ page, params = {} }) => ({ view: page, repo: params.repo ?? null, group: params.group === "status" ? "status" : "repo", needs: page === "home" && params.needs === "1" });
+// find: the Backlog's search, { q, by, label }: it stays while the view and the repository stay.
+export const placeHref = ({ view, repo, group, needs }, find = {}) => hrefOf({ page: view, params: { repo, group: group === "status" ? "status" : null, needs: needs && view === "home" ? "1" : null, ...find } });
+// The steps. The filter and the grouping survive a change of the view.
+export const toView = (at, view) => ({ ...at, view, needs: false });
+export const toRepo = (at, repo) => ({ ...at, repo });
+export const toGroup = (at) => ({ ...at, group: at.group === "repo" ? "status" : "repo" });
+export const toNeeds = (at) => ({ ...at, view: "home", needs: !at.needs }); // from another view it goes to Home with it on
+// The list under a dialog, and the one that a track goes back to: the address of the last list, which main.js keeps for the tab.
+export const listRoute = (href) => { const r = routeOf(href ?? "/"); return r && isList(r.page) ? r : { page: "home", params: {} }; };
+export const underOf = (route, under) => (isList(route.page) ? hrefOf({ page: route.page, params: { ...route.params, gone: null, auto: null } }) : under);
+export const themeOf = (saved, dark) => (saved === "light" || saved === "dark" ? saved : dark ? "dark" : "light");
+// The filter that holds: a repository that Home does not know (an old address) filters nothing.
+export const filterOf = (at, home) => (home?.loaded && !home.repos.some((r) => r.root === at.repo) ? null : at.repo);
+const nameOf = (root, home) => home?.repos.find((r) => r.root === root)?.label ?? root.split("/").pop();
+
+// The rows of a view, before the filter. A row with no `t` is only an issue: the Backlog has it.
+const LANES = { home: ["needs", "flight"], done: ["done"] };
+const lanesOf = (home, view) => (home?.lanes ?? []).filter((l) => LANES[view].includes(l.key)).flatMap((l) => l.rows).filter((r) => r.t);
+const inRepo = (rows, repo) => (repo ? rows.filter((r) => r.t.repo?.root === repo) : rows);
+export const rowsOf = (home, view, repo = null) => inRepo(lanesOf(home, view), repo);
+export const needsMe = ({ t }) => t.status.group === "needs" || t.status.group === "stuck";
+const atWork = ({ t }) => t.status.group === "work" || t.status.group === "wrap";
+export const talliesOf = (home, repo = null) => { const rows = rowsOf(home, "home", repo); return { needs: rows.filter(needsMe).length, working: rows.filter(atWork).length }; };
+const shownRepos = (home, repo) => (home?.repos ?? []).filter((r) => !repo || r.root === repo);
+// Why Home cannot know what is there (a gh that failed, a run list that is not complete), or null. Then no text says that nothing is.
+const unsure = (home) => (home?.loaded && !home.countKnown ? home.warns[0] ?? "a read failed" : null);
+// How many tracks need the person, as [number, what to say beside it or null]. n: talliesOf's.
+export const needsSay = (n, home) => { const why = unsure(home); return why === null ? [String(n), null] : n ? [n + "+", "Can't tell if more needs you: " + why] : ["?", "Can't tell what needs you: " + why]; };
+// The number beside a view in the rail, or null while it is not known. backlogs: root -> GET /api/backlog's data, or "failed"; a root with no entry is still loading.
+export function countOf(view, repo, home, backlogs = {}) {
+  if (!home) return null;
+  if (view !== "backlog") { const n = rowsOf(home, view, repo).length; return home.loaded && (n || home.countKnown) ? n : null; }
+  const all = shownRepos(home, repo).map((r) => backlogs[r.root]);
+  return all.length && all.every((b) => b?.total !== undefined && !b.stale) ? all.reduce((n, b) => n + b.total, 0) : null;
+}
+
+// The groups of Home by status, in their order: [key, heading, icon]. "Needs you" is its five sub-groups.
+const GROUPS = [["answer", "Answer", "s-answer"], ["review", "Review", "s-review"], ["merge", "Merge", "s-merge"], ["release", "Release", "s-release"], ["other", "Other", "s-you"], ["stuck", "Stuck", "s-stuck"], ["wrap", "Wrapping up", "s-wrap"], ["work", "Working", "s-work"], ["idle", "Idle", null]];
+const groupKey = ({ t: { status } }) => (status.group === "needs" ? status.sub ?? "other" : status.group === "done" ? "idle" : status.group);
+export const iconOf = (row) => GROUPS.find(([k]) => k === groupKey(row))?.[2] ?? null;
+// Inside a repository: what needs the person first (a release after the rest), then stuck, wrapping up, working, idle.
+const RANK = ["answer", "review", "merge", "other", "release", "stuck", "wrap", "work", "idle"];
+const ranked = (rows) => rows.map((r, i) => [RANK.indexOf(groupKey(r)), i, r]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(([, , r]) => r);
+const byStatus = (rows, needs, why) => {
+  const groups = GROUPS.map(([key, label, icon]) => ({ key, label, icon, rows: rows.filter((r) => groupKey(r) === key) })), mine = rows.some(needsMe);
+  return [...(mine || needs ? [] : [{ key: "needs", label: "Needs you", icon: "s-you", rows: [], none: why === null ? "Nothing needs you." : "Can't tell: " + why }]),
+    ...groups.map((g) => (g.key === "work" && !g.rows.length && !needs ? { ...g, none: why === null ? "No agent is working." : "Can't tell: " + why } : g)).filter((g) => g.rows.length || g.none)];
+};
+const byRepo = (rows, repos, needs, why) => { // idle: what a heading with no count says
+  const known = new Set(repos.map((r) => r.root)), other = rows.filter((r) => !known.has(r.t.repo?.root)), names = [...new Set(other.map((r) => r.t.repo?.label ?? "No repo"))];
+  return [...repos.map((r) => ({ key: r.root, root: r.root, label: r.label, icon: r.icon, rows: ranked(rows.filter((x) => x.t.repo?.root === r.root)) })),
+    ...names.map((label) => ({ key: "other:" + label, root: null, label, icon: null, rows: ranked(other.filter((r) => (r.t.repo?.label ?? "No repo") === label)) }))].filter((g) => g.rows.length || !needs)
+    .map((g) => ({ ...g, needs: g.rows.filter(needsMe).length, working: g.rows.filter(atWork).length, idle: why === null ? "Nobody is working" : "Can't tell" }));
+};
+
+// What the list of a view shows: { kind: "rows", groups } or one empty state, { kind, title, text?, act? }. The one place that decides it, so a page is never blank.
+// failed: the last read of Home's own data failed. act: { label, start } (Start work; start is a repository or null), { label, href } or { label, again }.
+const GONE = { kind: "engine", title: "Home cannot reach the engine.", text: "It is not running on your Mac, so Home cannot show what your agents are doing.", act: { label: "Try again", again: true } };
+export function screenOf(at, { home = null, backlogs = {}, failed = false }) {
+  if (!home) return failed ? GONE : { kind: "loading", title: "Loading" };
+  const repo = filterOf(at, home), known = repo && nameOf(repo, home);
+  if (!home.repos.length) return !home.loaded ? { kind: "loading", title: "Loading" } : home.engineDown ? GONE : { kind: "norepos", title: "No repos found.", text: "Home shows the repos in your forge-repos file, and that file lists none.", act: { label: "Try again", again: true } };
+  if (at.view === "backlog") {
+    const all = shownRepos(home, repo).map((r) => ({ ...r, b: backlogs[r.root] })), lost = (r) => r.b === "failed" || r.b.stale;
+    if (all.some((r) => !r.b)) return { kind: "loading", title: "Loading issues" };
+    if (all.every(lost)) return { kind: "unread", title: `Home cannot read the issues${known ? " of " + known : ""}.`, text: "GitHub did not answer, so Home cannot show what is open.", act: { label: "Try again", again: true } };
+    // failed: the issues of this repository could not be read. It is drawn with its name, never left out.
+    const groups = all.filter((r) => lost(r) || r.b.rows.length).map((r) => ({ key: r.root, root: r.root, label: r.label, icon: r.icon, failed: !!lost(r), rows: lost(r) ? [] : r.b.rows }));
+    if (groups.length) return { kind: "rows", groups };
+    const invite = all.find((r) => r.b.total)?.b.invite;
+    if (invite) return { kind: "nomatch", title: invite + ".", act: { label: "Clear the search", href: placeHref(at) } };
+    return { kind: "noissues", title: `No open issues in ${known ?? "any repo"}.`, text: "You can describe the work instead.", act: { label: "Start work", start: repo }, link: all.length === 1 && all[0].b.issuesUrl ? { label: "Open issues on GitHub", href: all[0].b.issuesUrl } : null };
+  }
+  const rows = rowsOf(home, at.view, repo), why = unsure(home), where = known ? ` in ${known}` : "", again = { label: "Try again", again: true };
+  if (!rows.length && !home.loaded) return { kind: "loading", title: "Loading" };
+  if (!rows.length && home.engineDown) return GONE;
+  if (!rows.length && why !== null) return { kind: "unknown", title: at.view === "done" ? `Can't tell what was merged${where} this week.` : `Can't tell if an agent is at work${where}.`, text: why, act: again };
+  if (at.view === "done") return rows.length ? { kind: "rows", groups: [{ key: "done", rows }] }
+    : { kind: "nodone", title: `Nothing was merged${where} this week.`, text: "A track shows here after its change is merged and live.", act: { label: "See what is running now", href: placeHref(toView(at, "home")) } };
+  if (!rows.length) return known ? { kind: "idle", title: `Nobody is working in ${known}.`, text: "A track shows here from its first prompt until it is live.", act: { label: "Start work in " + known, start: repo } }
+    : { kind: "first", title: "No agent is at work.", text: "Home shows each agent’s work in your repos, and what needs you.", act: { label: "Start work", start: null } };
+  const shown = at.needs ? rows.filter(needsMe) : rows;
+  if (!shown.length) return { kind: "quiet", ...(why === null ? { title: "Nothing needs you." } : { title: "Can't tell what needs you.", text: why }), act: { label: "Show all tracks", href: placeHref(toNeeds(at)) } };
+  return { kind: "rows", groups: at.group === "status" ? byStatus(shown, at.needs, why) : byRepo(shown, shownRepos(home, repo), at.needs, why) };
+}
+// Why Start work is off, or null. places: GET /api/start's, read only while the server's default place is down. An engine that does not answer turns nothing off: a Full access start needs none.
+export const startOff = (home, places = null) => (!home ? "Home has not loaded yet" : !home.repos.length ? "No repo to start work in"
+  : home.up || !places || places.some((p) => !p.off) ? null : places.map((p) => p.off).join(" "));
+
+// The heading of the page and the title of its tab. n: how many tracks need the person, when known.
+export const headOf = (at, home) => { const repo = filterOf(at, home); return { view: VIEWS.find(([v]) => v === at.view)[1], repo: repo && nameOf(repo, home) }; };
+export const titleOf = (at, home, n = 0) => { const { view, repo } = headOf(at, home); return (n ? `(${n}) ` : "") + view + (repo ? " · " + repo : ""); };
+
+// The one button of a row, and whether the rest stands behind the row's open part, which draws today's Ask and Acts.
+// kind: "post" ({ action, fields, name?, value? }), "link" ({ href }), "open" (opens the row: a question or a command must be read first) or "off" ({ why }). button null: none. more: the open part has something the button does not do.
+export function buttonOf(row, repo = "") {
+  const { requests, approve, reply, noReply } = row.ask ?? {}, step = row.acts.find((a) => !a.done && !a.nokey && !["/archive", "/retry"].includes(a.post)), rest = row.acts.filter((a) => !a.done && a !== step);
+  const said = !!row.card?.parts || row.deliveries.length > 0, mine = needsMe(row), open = (label) => ({ button: { kind: "open", label }, more: false });
+  if (requests) {
+    const [q] = requests, one = requests.length === 1 && !q.permission && q.kind !== "question" && q.kind !== "cleanup" && q.questions.length === 1 && !q.questions[0].multi, c = one ? q.questions[0].choices.find((x) => x.rec && !x.disabled) : null;
+    const release = requests.length === 1 && q.questions?.[0]?.choices.find((x) => x.href);
+    if (release) return { button: { kind: "link", label: release.label, href: release.href }, more: true };
+    if (c) return { button: { kind: "post", label: c.label, action: "/answer", fields: { id: q.id, repo }, name: "pick", value: c.label }, more: true };
+    return open(requests.every((x) => x.permission) ? "Allow…" : "Answer…");
+  }
+  if (approve) return open("Allow…");
+  if (reply?.questions.length) return open("Answer…");
+  if (row.t.status.sub === "review" && row.href) return { button: { kind: "link", label: "Review", href: hrefOf({ page: "track", params: { ...routeOf(row.href).params, tab: "pr" } }) }, more: true };
+  if (reply && mine) return open("Reply");
+  const more = rest.length > 0 || said || !!reply || !!noReply || !!step?.pick;
+  if (step) return { button: step.href ? { kind: "link", label: step.label, href: step.href } : { kind: "post", label: step.label, action: step.focus ? "/focus" : step.post, fields: { repo, ...(step.focus ?? step.fields) } }, more };
+  if (noReply && mine) return { button: { kind: "off", label: "Reply", why: noReply.why }, more: true };
+  return mine && more ? open("Open") : { button: null, more };
+}
+
+// A row's small texts.
+const SHORT = { Designing: "Design", Planning: "Plan", Building: "Build", Debugging: "Debug", Reviewing: "Review", Merging: "Merge" };
+export const phaseWord = (phase) => (phase ? SHORT[phase.word] ?? phase.word : "");
+const WHERE = { terminal: "Terminal", forge: "Forge", sandbox: "Sandbox" };
+export const whereOf = ({ runs }) => ({ place: WHERE[runs?.where] ?? "", model: runs?.model ?? "" });
+export const ago = (ms, now = Date.now()) => { if (!ms) return ""; const m = Math.max(0, Math.floor((now - ms) / 60000)); return m < 1 ? "now" : m < 60 ? m + "m" : m < 1440 ? Math.floor(m / 60) + "h" : Math.floor(m / 1440) + "d"; };
+// The activity strip as SVG path data. a: `t.activity` or null; bars: how many bars one bucket gets. A bar is 2 wide and 1 apart, the strip 20 high: marks in the top 5, bars in the lower 14. Yellow: the run waited for the person most of the bucket.
+export function traceOf(a, bars = 1) {
+  const n = 24, w = 3 * bars, p = { base: "", quiet: "", work: "", wait: "", commit: "", failed: "" }, top = a ? Math.max(4, ...a.tools) : 1;
+  const seen = a ? a.tools.findIndex((v, i) => v || a.waiting[i] || a.commits[i]) : -1; // before the first sign of life there is only the line
+  for (let i = 0; i < n; i++) {
+    const x = i * w, wait = !!a && a.waiting[i] >= a.step / 2, h = !a || seen < 0 || i < seen ? 1 : a.tools[i] ? Math.max(4, Math.round(14 * Math.sqrt(a.tools[i] / top))) : 3;
+    if (wait) { let j = i + 1; while (a.waiting[j] >= a.step / 2) j++; if (!(a.waiting[i - 1] >= a.step / 2)) p.wait += `M${x} 15h${(j - i) * w - 1}v5H${x}z`; } // one block for a wait of any length
+    else for (let b = 0; b < bars; b++) p[h === 1 ? "base" : a.tools[i] ? "work" : "quiet"] += `M${x + 3 * b} ${20 - h}h2v${h}h-2z`;
+    const c = Math.min(Math.max(x + w / 2, 3), n * w - 3);
+    if (a?.failed[i]) p.failed += `M${c - 2} .5l4 4M${c + 2} .5l-4 4`;
+    if (a?.commits[i]) p.commit += `M${a.failed[i] ? (c < n * w - 6 ? c + 3 : c - 5) : c - 1} 0h2v5h-2z`; // beside the cross of the same bucket
+  }
+  return { width: n * w, paths: Object.entries(p).filter(([, d]) => d) };
+}
diff --git a/home/states.js b/home/states.js
--- a/home/states.js
+++ b/home/states.js
@@ -147 +147,31 @@
 ];
+
+// --- Table 3: where the person is ---
+// page: a list, or what covers it (Start work is a dialog over it, a track is a page of its own). view, repo (null: all repositories), group and needs are the address's. width and theme are the window's: they change no list.
+export const WHERE = { page: ["list", "start", "track"], view: ["home", "backlog", "done"], repo: [null, "/r/a", "/r/b"], group: ["repo", "status"], needs: [false, true], width: ["full", "icons", "phone"], theme: ["light", "dark"] };
+// [step, what it can change, the rule]. Whatever else changes is a fault.
+export const WHERE_STEPS = [
+  ["pick a view", ["view", "needs"], "The filter and the grouping stay. Only Home has \"only what needs me\", so it goes off."],
+  ["pick a repository", ["repo"], "On each view, and it stays when the view changes."],
+  ["switch the grouping", ["group"], "Repo or Status."],
+  ["switch what needs me", ["view", "needs"], "From Backlog or Done it goes to Home with it on."],
+  ["resize", ["width"], "The same list in another layout."],
+  ["flip the theme", ["theme"], "Kept for the browser, not in the address."],
+  ["open Start work", ["page"], "A dialog over the list."],
+  ["open a track", ["page"], "A page of its own."],
+  ["come back", ["page"], "From a dialog or a track, to the list as it was."],
+  ["reload", [], "The address is the source, and the last list is kept for the tab."],
+];
+// What Home's data can be, and the empty state that each view then shows (null: rows). With a filter, and with "only what needs me", the words differ: states.test.js holds them.
+export const WHERE_DATA = {
+  "nothing read yet": { home: "loading", backlog: "loading", done: "loading" },
+  "the first read failed": { home: "engine", backlog: "engine", done: "engine" },
+  "no repositories": { home: "norepos", backlog: "norepos", done: "norepos" },
+  "the engine is down": { home: "engine", backlog: "noissues", done: "engine" },
+  "the issues are loading": { home: "first", backlog: "loading", done: "nodone" },
+  "GitHub did not answer": { home: "first", backlog: "unread", done: "nodone" },
+  "one repository's issues failed": { home: "first", backlog: null, done: "nodone" }, // that repository's heading says it
+  "not known": { home: "unknown", backlog: "noissues", done: "unknown" }, // a source failed (countKnown is false)
+  "nothing to show": { home: "first", backlog: "noissues", done: "nodone" },
+  rows: { home: null, backlog: null, done: null },
+};
```

```js task-3-code
apply([
  ["home/AGENTS.md","and the life of a tap (`TAP_STATES`, `TAP_STEPS`). ","the life of a tap (`TAP_STATES`, `TAP_STEPS`) and where the person is (`WHERE`, `WHERE_STEPS`, `WHERE_DATA`: the view, the repository filter, the grouping, only what needs me, the width and the theme, and the empty state of each view for each kind of data). "],
  ["home/AGENTS.md","A change to a status rule, a step of a tap or (later) a view rule changes the table and its walk in the same pull request. ","Where the person is, which rows and groups a view shows, its counts, its title and its one empty state are pure functions in `app/logic.js` (`placeOf` to `titleOf`; `screenOf` is the one place that picks an empty state, so no view is ever blank), and so is the one button of a row (`buttonOf`). A change to a status rule, a step of a tap or a view rule changes the table and its walk in the same pull request. "],
]);
```

5. Run the Verify command, then `node --test home/*.test.js`: no test fails (one is a known `todo`). Run `node home/layout-check.mjs --require` too: exit 0.

**Verify:** `node --test home/list.test.js home/states.test.js`

## Task 4
**A track as one row**

**Exists because:** Home shows a card for each track, which hides the phase, the plan and the activity; the lists need one dense line.

**Model:** sonnet

**Files:** `home/list.test.js`, `home/app/views.js`, `home/design.js`, `home/page.js`

**Interfaces:** Takes from Task 1 the `--f-*` colours, from Task 3 `buttonOf`, `iconOf`, `phaseWord`, `whereOf`, `ago`, `traceOf`, `needsMe`. Gives:
- `home/app/views.js`: `ListRow({ row, picks, repo = "", status = false, open = false, now })`, an `<li class="hrow g-<group>" data-row data-lane>`. The button that Enter presses has `data-do`, a button that opens the row has `data-open=<row key>`, the pull request's link has `data-out`. `.hpl` in the quiet line is the same link, shown where the PR column goes. `.hdl` in the quiet line says that an answer did not arrive (`deliveries`), so the closed row shows it.
- The open part, `.hopen`, is a named group that can take the focus. `Ask` takes `unfold`: the Reply box is there at once, and nothing gives it the focus.
- `home/page.js`: `LIST_CSS`, part of `CSS`. Class names start with `h`. A row must stand in an element with the class `hlist` (the container whose width decides the columns).
- `--f-body`, the lists' font, in `cssVars()`.

**Steps, test first:**

1. Notes. Pattern: `Row` in `home/app/views.js`. The open part draws today's `Ask` and `Acts` unchanged, so each form keeps its action, its hidden fields and the look of a tap (`taps.js`). While a row is open its own button is not drawn, so no form is on the page twice. Nothing uses `ListRow` yet: Home looks as before. On a phone every closed row has three lines: the title, the phase with the plan, and the facts with the strip at the right. The button and the chevron stand side by side over the first two, so a row with more than one action is not taller.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-4-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
```

```diff task-4-tests
diff --git a/home/list.test.js b/home/list.test.js
--- a/home/list.test.js
+++ b/home/list.test.js
@@ -5,2 +5,5 @@
 import { ICONS } from "./app/icons.js";
+import { ListRow, Icon, Markdown } from "./app/views.js";
+import { CSS } from "./page.js";
+import { html } from "./vendor/htm-preact.mjs";
 
@@ -89 +92,95 @@
 });
+
+// A vnode tree opened with plain calls: the components of the lists use no hook. Each node: { tag, key, props, kids }, or a text.
+const nodes = (v) => (v == null || typeof v === "boolean" ? [] : Array.isArray(v) ? v.flatMap(nodes) : typeof v !== "object" ? [String(v)]
+  : typeof v.type === "function" ? nodes(v.type(v.props)).map((n) => (v.type === Icon || v.type === Markdown ? { ...n, html: true } : n)) : [{ tag: v.type, key: v.key, props: v.props, kids: nodes(v.props.children) }]);
+const walk = (list) => list.flatMap((n) => (typeof n === "string" ? [] : [n, ...walk(n.kids)])), all = (v) => walk(nodes(v)), txt = (n) => (typeof n === "string" ? n : n.kids.map(txt).join(""));
+const has = (n, c) => String(n.props.class ?? "").split(" ").includes(c), one = (list, c) => { const found = list.filter((n) => has(n, c)); assert.equal(found.length, 1, c); return found[0]; };
+const fields = (form) => Object.fromEntries(walk(form.kids).filter((n) => n.tag === "input" && n.props.type === "hidden").map((n) => [n.props.name, n.props.value]));
+const draw = (row, props = {}) => all(html`<${ListRow} row=${row} repo="/r/a" now=${1e12} ...${props} />`);
+
+test("ListRow: the facts of a track in their columns", () => {
+  const t = T("work", null, { phase: { at: 2, word: "Building" }, plan: { done: 4, total: 7 }, issue: 105, runs: { where: "terminal", model: null }, pr: { number: 846, draft: true, checks: "failed" }, last: 1e12 - 22 * 60000, line: "Writing the guard\nmore" });
+  const list = draw(ROW(t, { url: "https://github.com/o/a/pull/846", ask: { reply: { card: "c", expectAsk: "", questions: [] } } }));
+  assert.deepEqual([list[0].tag, list[0].props["data-row"], list[0].props["data-lane"]], ["li", "run::x", "needs"]);
+  assert.deepEqual(["htt", "hbr", "hnt", "hpw", "hpn", "k-is", "k-ru", "k-pr", "k-la"].map((c) => txt(one(list, c)).trim()), ["X", "feat/x", "Writing the guard", "Build", "4/7", "#105", "Terminal", "#846 draft", "22m"]);
+  assert.deepEqual([one(list, "htt").props.href, one(list, "k-pr").props.href, one(list, "k-pr").props.target, one(list, "k-pr").props.rel], ["/track?repo=%2Fr%2Fa&path=%2Fw%2Fx", "https://github.com/o/a/pull/846", "_blank", "noreferrer"]);
+  assert.deepEqual(one(list, "hph").kids.map((i) => i.props.class), ["dn", "dn", "now g-work", null, null, null]);
+  assert.equal(one(list, "hph").props["aria-label"], "Building");
+  assert.ok(!list.some((n) => "style" in n.props)); // the CSP
+  const bare = draw(ROW(T("idle", null, { line: "" }), { href: null })); // nothing known: empty cells in the same columns
+  assert.deepEqual(["hpw", "hpn", "k-is", "k-ru", "k-pr", "k-la"].map((c) => txt(one(bare, c)).trim()), ["", "", "", "", "", ""]);
+  assert.equal(one(bare, "htt").tag, "span");
+  assert.equal(one(bare, "hac").props["aria-label"], "No activity in the last 2 hours");
+});
+
+test("ListRow: the pull request is also a link in the quiet line, for the widths where its column goes", () => {
+  const list = draw(ROW(T("work", null, { pr: { number: 846, draft: true, checks: null } }), { url: "https://github.com/o/a/pull/846" })), quiet = one(walk(one(list, "hsb").kids), "hpl");
+  assert.deepEqual([quiet.tag, quiet.props.href, quiet.props.target, quiet.props.rel, txt(quiet)], ["a", "https://github.com/o/a/pull/846", "_blank", "noreferrer", "#846 draft"]);
+  assert.ok(!draw(ROW(T("work"))).some((n) => has(n, "hpl")));
+  // Each rule that hides the column shows the link, and the phone has the column's own link in its last line.
+  for (const [rule] of CSS.matchAll(/@container hlist[^{]*\{(?:[^{}]*\{[^}]*\})*\}/g)) assert.equal(/\.k-pr\{display:none\}/.test(rule), rule.includes(".hpl{display:inline}"), rule.slice(0, 60));
+  assert.match(CSS, /\.hrow \.k-pr\{display:block\}/);
+});
+
+test("ListRow: an answer that did not arrive is said on the closed row, in its quiet line", () => {
+  for (const status of [false, true]) {
+    const said = one(walk(one(draw(ROW(T("needs", "answer"), { deliveries: ["Answer delivery failed · its session ended"] }), { status }), "hsb").kids), "hdl");
+    assert.deepEqual([txt(said), said.props.title, said.kids[0].tag], ["Answer delivery failed · its session ended", "Answer delivery failed · its session ended", "svg"]);
+  }
+  assert.ok(!draw(ROW(T("needs", "answer"))).some((n) => has(n, "hdl")));
+});
+
+test("ListRow: an opened row with a Reply shows its box at once and names its part, which main.js gives the focus", () => {
+  const open = draw(ROW(T("needs", "answer"), { ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), { open: true }), part = one(open, "hopen");
+  assert.deepEqual([part.props.tabindex, part.props.role, part.props["aria-label"]], ["-1", "group", "More for X"]);
+  assert.equal(open.find((n) => n.tag === "details").props.open, true);
+  assert.ok(!open.some((n) => "autofocus" in n.props));
+});
+
+test("ListRow: by status it names its repository; by repository it has the picture of its status", () => {
+  const row = ROW(T("needs", "merge"));
+  assert.equal(txt(one(draw(row, { status: true }), "hrn")), "a");
+  const own = draw(row);
+  assert.ok(!own.some((n) => has(n, "hrn")) && one(own, "hgl").tag === "svg");
+  assert.equal(one(draw(row, { status: true }), "hgl").tag, "span");
+  for (const g of ["work", "idle"]) assert.equal(one(draw(ROW(T(g))), "hgl").tag, "span", g);
+});
+
+test("ListRow: one button, with the fields its form has today; the rest is in the open part, today's Ask and Acts, and then the button is not drawn twice", () => {
+  const row = ROW(T("needs", "merge"), { ask: { requests: [Q({ typed: "or type what to change" })] }, acts: [STOP], deliveries: ["Not delivered"] });
+  const shut = draw(row), form = shut.filter((n) => n.tag === "form");
+  assert.deepEqual(form.map((f) => [f.props.method, f.props.action, fields(f)]), [["post", "/answer", { id: "q1", repo: "/r/a" }]]);
+  const b = shut.filter((n) => "data-do" in n.props);
+  assert.deepEqual(b.map((n) => [n.props.class, n.props.name, n.props.value, txt(n)]), [["hb pri", "pick", "Merge", "Merge"]]);
+  assert.deepEqual(shut.filter((n) => "data-open" in n.props).map((n) => [n.props.class, n.props["data-open"], n.props["aria-expanded"], n.props["aria-label"]]), [["hmore", "run::x", "false", "More for X"]]);
+  const open = draw(row, { open: true });
+  assert.ok(!open.some((n) => "data-do" in n.props));
+  assert.deepEqual(open.filter((n) => n.tag === "form").map((f) => f.props.action), ["/answer", "/answer", "/stop"]);
+  assert.deepEqual(open.filter((n) => n.props.name === "pick").map((n) => n.props.value), ["Merge", "Send back"]);
+  assert.ok(open.some((n) => has(n, "note") && txt(n) === "Not delivered"));
+  assert.equal(open.find((n) => n.props["data-open"]).props["aria-expanded"], "true");
+});
+
+test("ListRow: Answer… opens the row and posts nothing; a Reply that cannot run is drawn off with its reason; a stuck row's key is not yellow", () => {
+  const ask = draw(ROW(T("needs", "answer"), { ask: { requests: [Q({ kind: "question" })] } })), b = one(ask, "hb");
+  assert.deepEqual([b.tag, b.props.type, b.props.class, b.props["data-open"], txt(b)], ["button", "button", "hb pri", "run::x", "Answer…"]);
+  assert.ok(!ask.some((n) => n.tag === "form" || has(n, "hmore")));
+  const off = one(draw(ROW(T("needs", "answer"), { ask: { noReply: { card: "c", why: "Its session ended." } } })), "hb");
+  assert.deepEqual([off.props.disabled, off.props.title, "data-do" in off.props], [true, "Its session ended.", false]);
+  assert.equal(one(draw(ROW(T("stuck"), { ask: { reply: { card: "c", expectAsk: "", questions: [] } } })), "hb").props.class, "hb key");
+  const deny = draw(ROW(T("needs", "answer"), { ask: { approve: { card: "c", id: "s1", text: "ls" } } }), { open: true }).filter((n) => n.props.name === "act").map((n) => n.props.value);
+  assert.deepEqual(deny, ["deny", "allow"]); // Enter in the reason box presses Deny
+});
+
+test("ListRow: a problem's open part has its text and its steps, and its line only once", () => {
+  const card = { tone: "you", label: "Needs you", text: null, facts: [], parts: [{ label: null, html: "<p>Merged.</p>" }, { label: "Steps", html: "<p>restart</p>" }] };
+  const list = draw(ROW(T("needs", "other"), { card, acts: [{ label: "Done", post: "/activated", fields: { card: "p" }, nokey: true }] }), { open: true });
+  assert.ok(list.some((n) => has(n, "hand")) && !list.some((n) => n.tag === "p" && n.props.class === "why"));
+  assert.deepEqual(list.filter((n) => n.tag === "form").map((f) => f.props.action), ["/activated"]);
+  for (const n of list) if ("dangerouslySetInnerHTML" in n.props) assert.ok(n.html, n.tag);
+});
+
+test("the pictures of the states use only classes that home.css has, and no style of their own", () => {
+  for (const [name, svg] of Object.entries(ICONS)) { assert.doesNotMatch(svg, /style=/, name); for (const [, c] of svg.matchAll(/class="([^"]+)"/g)) for (const k of c.split(" ")) assert.ok(CSS.includes("." + k), name + " " + k); }
+});
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-4-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
awk '/^```js (apply|task-4-code)$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | node --input-type=module
```

```diff task-4-code
diff --git a/home/app/views.js b/home/app/views.js
--- a/home/app/views.js
+++ b/home/app/views.js
@@ -4,3 +4,3 @@
 import { ICONS, SVG_ATTRS } from "./icons.js";
-import { hrefOf, CODE_CHANGED } from "./logic.js";
+import { hrefOf, CODE_CHANGED, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, needsMe } from "./logic.js";
 import { Chat } from "./chat.js";
@@ -58,3 +58,4 @@
 // place: the fields that say where a tap comes back to: Home's repository, or a track's { repo, track, tab }.
-export const Ask = ({ ask, repo = "", place = { repo } }) => {
+// unfold: the Reply box is open from the start, as in an open row.
+export const Ask = ({ ask, repo = "", place = { repo }, unfold = false }) => {
   const { requests, approve, reply, noReply } = ask ?? {};
@@ -65,3 +66,3 @@
   const { questions } = reply, fields = { card: reply.card, ...place, expectAsk: reply.expectAsk };
-  if (!questions.length) return html`<details class="reply" key=${reply.card + ":" + reply.expectAsk}><summary class="btn">Reply</summary><${Post} action="/reply" fields=${fields}><${ReplyText} /></${Post}></details>`;
+  if (!questions.length) return html`<details class="reply" key=${reply.card + ":" + reply.expectAsk} open=${unfold || null}><summary class="btn">Reply</summary><${Post} action="/reply" fields=${fields}><${ReplyText} /></${Post}></details>`;
   const [one] = questions;
@@ -94,2 +95,33 @@
 
+// --- The list views. Class names start with h; their CSS is the last part of page.js. ---
+// The one button of a row (buttonOf in logic.js). data-do: what Enter presses. A button that opens the row has data-open, the row's key (main.js).
+const RowButton = ({ button: b, row }) => {
+  const cls = "hb " + (row.t.status.group === "needs" ? "pri" : row.t.status.group === "stuck" ? "key" : "flat");
+  return b.kind === "post" ? html`<${Post} action=${b.action} fields=${b.fields}><button class=${cls} name=${b.name} value=${b.value} data-do>${b.label}</button></${Post}>`
+    : b.kind === "link" ? html`<a class=${cls} href=${b.href} data-do>${b.label}</a>`
+    : b.kind === "off" ? html`<button type="button" class="hb flat" disabled title=${b.why}>${b.label}</button>`
+    : html`<button type="button" class=${cls} data-open=${row.key} aria-expanded="false" data-do>${b.label}</button>`;
+};
+// The six phases as lamps: done, now (in the colour of the row's status) and to come.
+const Lamps = ({ t: { phase, status } }) => (phase ? html`<span class="hph" role="img" aria-label=${phase.word} title=${phase.word}>${Array.from({ length: 6 }, (_, i) => html`<i class=${i < phase.at ? "dn" : i === phase.at ? "now g-" + status.group : null}></i>`)}</span>` : html`<span class="hph"></span>`);
+const Trace = ({ activity, bars }) => { const { width, paths } = traceOf(activity, bars); return html`<svg class=${"htr b" + bars} viewBox=${"0 0 " + width + " 20"} width=${width} height="20" aria-hidden="true">${paths.map(([k, d]) => html`<path key=${k} class=${"x-" + k} d=${d} />`)}</svg>`; };
+const sum = (list) => list.reduce((a, b) => a + b, 0), many = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
+const activitySays = (a) => (a ? `Last 2 hours: ${many(sum(a.tools), "tool")}, ${sum(a.failed)} failed, ${many(sum(a.commits), "commit")}` : "No activity in the last 2 hours");
+// An answer that did not arrive (deliveries): said on the closed row, with its words.
+const Undelivered = ({ texts }) => (texts.length ? html`<span class="hdl" title=${texts.join(" · ")}><${Icon} name="triangle-alert" /><span>${texts.join(" · ")}</span></span>` : null);
+const CHECKED = { passed: "passed", failed: "failed", running: "running" };
+
+// A track as one row. picks: home.picks of its repository. repo: the one its taps come back to. status: grouped by status, so the row names its repository. open: its open part is drawn, today's Ask and Acts.
+export const ListRow = ({ row, picks, repo = "", status = false, open = false, now }) => {
+  const { t } = row, { button, more } = buttonOf(row, repo), icon = status ? null : iconOf(row), where = whereOf(t), group = t.status.group, say = open && t.line && !row.card?.parts;
+  const title = row.href ? html`<a class="htt" href=${row.href}>${row.title}</a>` : html`<span class="htt">${row.title}</span>`;
+  const pr = () => (t.pr ? html`#${t.pr.number} <i class=${"c-" + t.pr.checks}>${t.pr.draft ? "draft" : CHECKED[t.pr.checks] ?? ""}</i>` : null), quiet = !row.deliveries.length;
+  return html`<li class=${"hrow g-" + group + (status ? " hst" : "") + (open ? " hon" : "")} data-row=${row.key} data-lane=${row.lane}>${icon && icon !== "s-work" ? html`<${Icon} name=${icon} cls="hgl" />` : html`<span class="hgl"></span>`}
+<div class="htc">${title}<div class="hsb">${status && t.repo ? html`<span class="hrn">${t.repo.label}</span>` : null}${row.url ? html`<a class="hpl" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel}>${pr() ?? "Link ↗"}</a>` : null}<${Undelivered} texts=${row.deliveries} />${quiet && !status && t.branch ? html`<span class="hbr">${t.branch}</span>` : null}${quiet ? html`<span class="hnt">${t.line.split("\n")[0]}</span>` : null}</div></div>
+<${Lamps} t=${t} /><span class="hpw">${phaseWord(t.phase)}</span><span class="hpn">${t.plan ? t.plan.done + "/" + t.plan.total : ""}</span><span class="hac" role="img" aria-label=${activitySays(t.activity)} title=${activitySays(t.activity)}><${Trace} activity=${t.activity} bars=${1} /><${Trace} activity=${t.activity} bars=${2} /></span>
+<span class="hmeta"><span class="hc k-is">${t.issue ? "#" + t.issue : ""}</span><span class="hc k-ru">${where.place ? html`${where.place} <i>${where.model}</i>` : null}</span>${row.url ? html`<a class="hc k-pr" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel} data-out>${pr() ?? "Link ↗"}</a>` : html`<span class="hc k-pr">${pr()}</span>`}<span class="hc k-la">${ago(t.last, now)}</span></span>
+<span class="hact">${button && !open ? html`<${RowButton} button=${button} row=${row} />` : null}${more || open ? html`<button type="button" class="hmore" data-open=${row.key} aria-expanded=${open ? "true" : "false"} aria-label=${(open ? "Close " : "More for ") + row.title}><${Icon} name="chevron-down" /></button>` : null}</span>${open
+    ? html`<div class="hopen" tabindex="-1" role="group" aria-label=${"More for " + row.title}>${say ? html`<p class="why">${t.line}</p>` : null}${row.card?.parts ? html`<${Parts} parts=${row.card.parts} />` : null}${row.deliveries.map((text) => html`<${Note} text=${text} />`)}${row.ask ? html`<${Ask} ask=${row.ask} repo=${repo} unfold=${true} />` : null}<${Acts} row=${row} picks=${picks} repo=${repo} you=${needsMe(row) && !row.ask} /></div>` : null}</li>`;
+};
+
 // hrefFor(root): the link of one repository. Nothing with one repository or none.
diff --git a/home/design.js b/home/design.js
--- a/home/design.js
+++ b/home/design.js
@@ -18,2 +18,2 @@
 // The CSS custom properties web Home writes at :root, from the numbers above: --r-sm..--r-xl, --t-xs..--t-xxl, --s-1..--s-6, --rail, and --f-<name> for each colour, which follows color-scheme.
-export const cssVars = () => [...Object.entries(RADIUS).map(([k, v]) => `--r-${k}:${v}px`), ...Object.entries(TEXT).map(([k, v]) => `--t-${k}:${v}px`), ...Object.entries(SPACE).map(([k, v]) => `--s-${k}:${v}px`), `--rail:${RAIL}px`, ...Object.entries(COLORS).map(([k, [light, dark]]) => `--f-${k}:light-dark(${light},${dark})`)].join(";");
+export const cssVars = () => [...Object.entries(RADIUS).map(([k, v]) => `--r-${k}:${v}px`), ...Object.entries(TEXT).map(([k, v]) => `--t-${k}:${v}px`), ...Object.entries(SPACE).map(([k, v]) => `--s-${k}:${v}px`), `--rail:${RAIL}px`, '--f-body:"Helvetica Neue",Helvetica,Arial,sans-serif', ...Object.entries(COLORS).map(([k, [light, dark]]) => `--f-${k}:light-dark(${light},${dark})`)].join(";");
diff --git a/home/page.js b/home/page.js
--- a/home/page.js
+++ b/home/page.js
@@ -14,2 +14,42 @@
 
+// The list views (Home, Backlog, Done this week) and their rail, from the colours of design.js. A keycap (.pri, .key) stands on a side wall and travels down when it is pressed; any other button is flat.
+// The columns of a row are one grid. As the list gets narrower a column goes, in this order: Issue, Runs in, Plan, the label over the activity strip, PR.
+const LIST_CSS = `
+.hb{display:inline-flex;align-items:center;justify-content:center;gap:7px;height:auto;min-height:30px;padding:0 13px;border:0;border-radius:4px;background:var(--f-tone);color:var(--f-ink);font:600 13px/1.2 var(--f-body);white-space:nowrap;text-decoration:none;cursor:pointer}.hb:hover{background:var(--f-tone2)}
+.hb.pri,.hb.key{font-weight:700;transform:translateY(-2px);transition:transform .06s,box-shadow .06s}
+.hb.key{background:var(--f-cap);color:var(--f-capt);box-shadow:0 0 0 1px var(--f-wall),0 4px 0 1px var(--f-wall)}.hb.key:hover{background:var(--f-caph)}.hb.key:active{transform:translateY(2px);box-shadow:0 0 0 1px var(--f-wall)}
+.hb.pri{background:var(--f-pcap);color:var(--f-pt);box-shadow:0 0 0 1px var(--f-pwall),0 4px 0 1px var(--f-pwall)}.hb.pri:hover{background:var(--f-pcaph)}.hb.pri:active{transform:translateY(2px);box-shadow:0 0 0 1px var(--f-pwall)}
+.hb:disabled{background:var(--f-tone);color:var(--f-mute);box-shadow:none;transform:none;opacity:1}.hb.going:disabled{background:none;color:var(--f-runt);font-size:11.5px}
+.p-y{fill:var(--f-you);stroke:var(--f-youl);stroke-width:1.3;stroke-linejoin:round}.p-d{fill:var(--f-pt)}.p-k{fill:none;stroke:var(--f-pt);stroke-width:1.6}.p-l{fill:none;stroke:var(--f-youl);stroke-width:1.8}.p-r{fill:var(--f-red)}.p-h{fill:none;stroke:var(--f-hi);stroke-width:2.6}.p-g{fill:var(--f-run)}.p-o{fill:none;stroke:var(--f-run);stroke-width:1.5}
+.p-1,.p-2,.p-3{transform-origin:8px 13px;animation:hlev 1.6s steps(3) infinite}.p-2{animation-delay:-.5s}.p-3{animation-delay:-1.1s}.p-t{transform-origin:8px 8px;animation:hspin 4.8s steps(8) infinite}@keyframes hlev{50%{transform:scaleY(.4)}}@keyframes hcyc{50%{background:var(--f-run)}}@keyframes horb{50%{opacity:.45}}@keyframes hspin{to{transform:rotate(1turn)}}
+.hrows{list-style:none;margin:0;padding:0}.hlist{container:hlist/inline-size}.hlist>*{--g:16px minmax(0,1fr) 70px 46px 28px 72px 36px 66px 58px 28px 112px}
+.hcols,.hrow{display:grid;align-items:center;column-gap:10px;grid-template-columns:var(--g);padding:0 8px 0 10px}.hcols{height:20px;font-size:12px;line-height:16px;color:var(--f-mute)}.hcols>*{white-space:nowrap;overflow:hidden}.hcols .k-ph{grid-column:span 2}.hcols .k-pl{text-align:right}
+.hrow{position:relative;z-index:0;min-height:43px;border-top:1px solid var(--f-line)}.hrow:first-child{border-color:transparent}.hrow:hover{background:var(--f-hov)}.hrow.cur,.hrow.hon{outline:0;background:var(--f-hi);border-color:transparent;border-radius:4px}.hrow:is(.cur,.hon)+.hrow{border-color:transparent}
+.hgl{width:16px;height:16px}.htc{min-width:0}.htt{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500;font-size:13.5px;line-height:18px;text-decoration:none}a.htt::after{content:"";position:absolute;inset:0}a.htt:focus-visible{outline:0}a.htt:focus-visible::after{outline:2px solid var(--f-focus);outline-offset:-2px;border-radius:4px}:is(.g-needs,.g-stuck) .htt{font-weight:700}
+.hsb{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;line-height:16px;color:var(--f-mute)}.hbr{font:11.5px ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:-.02em}.hst .hsb{display:flex;gap:9px}.hpl{display:none;position:relative;z-index:1;flex:none;margin-right:9px;color:var(--f-mid);text-decoration:none}.hpl:hover{text-decoration:underline;text-underline-offset:3px}.hpl i{font-style:normal;color:var(--f-mute)}.hst .hpl{margin:0}.hdl{min-width:0;overflow:hidden;text-overflow:ellipsis;color:var(--f-mid)}.hdl .i{width:13px;height:13px;margin-right:5px;vertical-align:-2px;color:var(--f-red)}.hrn{flex:none;max-width:60%;overflow:hidden;text-overflow:ellipsis}.hnt{overflow:hidden;text-overflow:ellipsis}
+.hrow:is(.g-work,.g-wrap):not(.hst) .hnt{color:var(--f-runt)}.hrow:not(.g-needs,.g-stuck):not(.hst) .hbr:not(:has(+ .hnt:empty)){display:none}.hrow:is(.g-needs,.g-stuck):not(.hst) .hbr+.hnt{display:none}
+.hph{display:grid;grid-template-columns:repeat(6,1fr);gap:2px;align-items:center}.hph i{pointer-events:none;height:4px;border-radius:1px;background:var(--f-off);opacity:.62}.hph .dn{background:var(--f-edge);opacity:1}.hph .now{height:13px;border-radius:2px;background:var(--f-edge);opacity:1}
+.hph .now.g-needs{background:var(--f-you);box-shadow:inset 0 0 0 1px var(--f-youl)}.hph .now.g-work{background:var(--f-run)}.hph .now.g-stuck{background:var(--f-red)}.hph .now.g-wrap{background:transparent;box-shadow:inset 0 0 0 1.5px var(--f-run);animation:hcyc 4.8s ease-in-out infinite}
+.hpw{overflow:hidden;white-space:nowrap;font-size:12px;font-weight:500;color:var(--f-mid)}.hpn{font-size:12px;color:var(--f-mute);font-variant-numeric:tabular-nums;text-align:right}
+.hac{display:flex;justify-content:flex-end;min-width:0;overflow:hidden}.htr{flex:none;display:block}.htr.b2{display:none}.x-base{fill:var(--f-off)}.x-quiet{fill:var(--f-edge)}.x-work{fill:var(--f-run)}.x-wait{fill:var(--f-you);stroke:var(--f-youl);stroke-width:.6}.x-commit{fill:var(--f-ink)}.x-failed{fill:none;stroke:var(--f-red);stroke-width:1.5}
+.hmeta{display:contents}.hc{position:relative;z-index:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;line-height:15px;color:var(--f-mid);font-variant-numeric:tabular-nums;text-decoration:none;pointer-events:none}a.hc{pointer-events:auto}a.hc:hover{text-decoration:underline;text-underline-offset:3px}.hc i{font-style:normal;color:var(--f-mute)}.hc .c-passed{color:var(--f-runt)}.hc .c-failed{color:var(--f-red)}.k-la{color:var(--f-mute)}
+:is(.k-ru,.k-pr) i{display:block;overflow:hidden;text-overflow:ellipsis}
+.hact{position:relative;z-index:1;display:flex;justify-content:flex-end;gap:4px;min-width:0}.hact form{display:flex;justify-content:flex-end;flex:1;min-width:0}.hact .hb{flex:1;min-width:0;min-height:25px;padding:0 6px;font-size:12.5px;overflow:hidden}.hact .hb.flat{flex:0 1 auto;padding:0 10px}
+.hon{grid-template-rows:minmax(43px,auto)}.hon .htt{white-space:normal}.hmore{width:24px;height:25px;padding:0;flex:none;border:0;border-radius:4px;background:none;color:var(--f-mute)}.hmore:hover{background:var(--f-tone2);color:var(--f-ink)}.hmore[aria-expanded=true] .i{rotate:180deg}
+.hopen{position:relative;z-index:1;grid-column:2/-1;min-width:0;padding:4px 0 14px;display:flex;flex-direction:column;gap:10px;cursor:auto}.hopen .why{margin:0;white-space:pre-line;overflow-wrap:anywhere;color:var(--f-mid)}.hopen .ask,.hopen .acts,.hopen .note{padding:0}.hopen .acts{flex-wrap:wrap}.hopen .hand{margin:0;color:var(--f-mid)}.hopen .hand dt{color:var(--f-mute)}.hopen .hand dd{margin:0;min-width:0}.hopen .reply[open]{order:0}.hopen .reply[open]>summary{display:none}.hopen :is(button,.btn):not(.icon,:disabled){border-color:transparent;background:var(--f-tone);color:var(--f-ink)}.hopen :is(button,.btn):not(.icon,:disabled):hover{background:var(--f-tone2)}.hopen :is(.you,.rec,.primary):not(:disabled){background:var(--f-pcap);color:var(--f-pt)}.hopen :is(.you,.rec,.primary):not(:disabled):hover{background:var(--f-pcaph)}.hopen :is(input[type=text],textarea){border-color:var(--f-edge);background:var(--f-plate)}.hopen a:not(.btn){color:inherit}.hopen:focus{outline:0}
+@container hlist (min-width:980px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 28px 144px 36px 100px 78px 28px 124px}.hcols,.hrow{column-gap:12px}.htr.b1{display:none}.htr.b2{display:block}:is(.k-ru,.k-pr) i{display:inline}}
+@container hlist (min-width:1200px){.hrow:not(.hst){min-height:35px}.hon:not(.hst){grid-template-rows:minmax(35px,auto)}.hrow:not(.hst) .htc{display:flex;align-items:baseline;gap:11px}.hrow:not(.hst) .htt{flex:none;max-width:62%}.hrow:not(.hst) .hsb{display:flex;align-items:baseline;gap:11px;flex:1;min-width:0;line-height:18px}.hrow:not(.hst) .hsb .hbr,.hrow:not(.hst) .hsb .hbr+.hnt{display:block!important}.hsb .hbr{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}.hrow:not(.hst) .hnt{order:-1;flex:0 1 auto;min-width:0}}
+@container hlist (max-width:799px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 28px 72px 66px 58px 28px 112px}.k-is{display:none}}
+@container hlist (max-width:749px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 28px 72px 58px 28px 112px}.k-ru{display:none}}
+@container hlist (max-width:679px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 72px 58px 28px 112px}.hpn,.hcols .k-pl{display:none}}
+@container hlist (max-width:644px){.hcols .k-ac{visibility:hidden}}
+@container hlist (max-width:560px){.hopen .hand{grid-template-columns:1fr;gap:2px}.hopen .hand dd{margin-bottom:6px}}
+@container hlist (max-width:619px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 72px 28px 112px}.k-pr{display:none}.hpl{display:inline}}
+@media(max-width:639px){.hcols{display:none}.hrow{grid-template-columns:16px 70px 46px minmax(26px,1fr) auto;grid-template-areas:"g t t t a" "g l w p a" "g m m m m";gap:3px 6px;min-height:84px;padding:7px 8px}.hrow.hon{grid-template-rows:none}
+.hgl{grid-area:g;align-self:start;margin-top:2px}.htc{grid-area:t;display:flex;align-items:baseline;gap:8px}.hst .htc{display:block}.hst .hsb{min-height:18px}.htt{flex:0 1 auto;max-width:100%;font-size:15.5px;line-height:20px;letter-spacing:-.01em}.hsb{flex:1 1 0;min-width:0;font-size:13px;line-height:18px}.hrow:is(.g-needs,.g-stuck):not(.hst) .hsb:not(:has(.hdl)),.hrow .hsb :is(.hbr,.hpl){display:none}.htc:has(.hdl){display:block}
+.hph{grid-area:l}.hpw{grid-area:w;min-height:17px}.hrow .hpn{grid-area:p;display:block;text-align:left}.hac{grid-area:3/2/4/-1;justify-self:end;margin:5px 0 -4px}.hmeta{grid-area:m;display:flex;gap:0 9px;min-width:0;margin-right:80px}.hmeta .hc{flex:none;font-size:12.5px;line-height:18px;color:var(--f-mute)}.hrow .hmeta .hc:empty{display:none}.hrow .k-ru{flex:0 1 auto;min-width:0;display:block}.hrow .k-is,.hrow .k-pr{display:block}.hmeta i{display:inline}.hmeta a.k-pr{overflow:visible;color:var(--f-mid)}.hmeta a.k-pr::after{content:"";position:absolute;inset:-20px -5px -7px}
+.hact{grid-area:a;align-self:start;gap:0}.hact form{flex:none}.hact .hb,.hact .hb.flat{flex:none;min-height:44px;min-width:76px;padding:0 9px;font-size:13.5px}.hact .hmore{width:44px;height:44px;margin-right:-10px}.hopen{grid-column:1/-1}.hopen :is(button,.btn){min-height:44px}.hopen input:not([type=radio],[type=checkbox]){min-height:44px;font-size:16px}}
+@media(prefers-reduced-motion:reduce){:is(.hm,.hrows) *,:is(.hm,.hrows) *::before{animation:none!important;transition:none!important}}
+`;
+
 // The kit's rhythm (ui.js): 13px body, 12px secondary, 11px captions, radius 6, 28px controls, color only for state. A touch screen gets bigger controls.
```

```js task-4-code
apply([
  ["home/page.js",".pop.grid button{height:36px;font-size:14px}}`;",".pop.grid button{height:36px;font-size:14px}}${LIST_CSS}`;"],
]);
```

5. Run the Verify command, then `node --test home/*.test.js`: no test fails (one is a known `todo`). Run `node home/layout-check.mjs --require` too: exit 0.

**Verify:** `node --test home/list.test.js home/design.test.js`

## Task 5
**The shell, the three lists and their empty states**

**Exists because:** the views and the repository filter are mixed in one place today, and an empty view is a blank page.

**Model:** sonnet

**Files:** `home/list.test.js`, `home/app/views.js`, `home/page.js`

**Interfaces:** Takes from Task 3 the rules, from Task 4 `ListRow` and `LIST_CSS`. Gives `Lists({ at, find = {}, home = null, backlogs = {}, failed = false, open = null, theme = "light", places = null, now })` in `home/app/views.js`:
- `at`: `placeOf` the address. `find`: the Backlog's `{ q, by, label }`. `home`: `GET /api/home`'s data. `backlogs`: root -> data or `"failed"`. `failed`: the last read of Home failed. `open`: the key of the open row. `theme`: as drawn now. `places`: `GET /api/start`'s, or null.
- Hooks for the app: `button[data-theme-to]` (the theme switch), `a[data-start]` (Start work), `.hsearch [name=q]` (the search box), `#bl` with `li[data-text]` and `#nomatch` (rows that the search hides), `#hbar`, `.hfilter`, `.hscroll` (the phone's bars; the classes `fl0` and `fl1` on `#hbar` fade the left and the right edge).

**Steps, test first:**

1. Notes. Pattern: `Home` and `Backlog` in `home/app/views.js`. The breakpoints are the mockup's: under 900 px a rail of icons, under 640 px the phone's bars. "Needs you" stands before a hairline, outside the part that scrolls, because it is not a repository. The reason why Home cannot know is said once, in the line `.hwarn` or in the empty state. The links to the other machines are in the rail, and in the list's foot where the rail has icons only. Nothing uses `Lists` yet.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-5-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
```

```diff task-5-tests
diff --git a/home/list.test.js b/home/list.test.js
--- a/home/list.test.js
+++ b/home/list.test.js
@@ -5,3 +5,3 @@
 import { ICONS } from "./app/icons.js";
-import { ListRow, Icon, Markdown } from "./app/views.js";
+import { ListRow, Lists, Icon, Markdown } from "./app/views.js";
 import { CSS } from "./page.js";
@@ -186 +186,137 @@
 });
+
+// --- The shell, the three views and their empty states ---
+const ISSUES = { here: { root: "/r/a", name: "a" }, up: true, stale: false, by: "agent", q: "alp", issuesUrl: "https://github.com/o/a/issues", filters: [{ key: "all", label: "All", on: false }, { key: "agent", label: "Created by agents", on: true }], labels: [{ name: "bug", count: 2, on: true }, { name: "ui", count: 1, on: false }], total: 3, invite: "No issue matches",
+  rows: [{ number: 1, ref: "#1", url: "https://github.com/o/a/issues/1", title: "Alpha", sub: "first", labels: ["bug"], from: null, by: "agent", age: "3d", start: "Start", text: "1 alpha first bug" }, { number: 3, ref: "#3", url: null, title: "Gamma", sub: "", labels: [], from: "From PR #9", by: "", age: "1h", start: "Resume", text: "3 gamma" }] };
+const NONE = { ...ISSUES, q: "", by: "all", rows: [], total: 0, invite: null, issuesUrl: "https://github.com/o/b/issues" };
+const TWO = [ROW(T("needs", "merge"), { ask: { requests: [Q()] } }), ROW(T("work"), { key: "w", title: "W" })];
+const page = (over = {}, props = {}) => all(html`<${Lists} at=${{ ...AT, ...over }} home=${HOME(TWO)} backlogs=${{ "/r/a": ISSUES, "/r/b": NONE }} now=${1e12} ...${props} />`);
+const part = (list, c) => [one(list, c), ...walk(one(list, c).kids)], hrefs = (list) => list.filter((n) => n.tag === "a").map((n) => n.props.href), current = (list) => list.filter((n) => n.props["aria-current"]).map(txt);
+
+test("the rail: the logo goes Home; the views with their counts come first, then Repos as a filter that each view keeps", () => {
+  const rail = part(page({ repo: "/r/a", group: "status" }), "hrail"), links = rail.filter((n) => has(n, "hnav"));
+  assert.equal(one(rail, "hlogo").props.href, "/");
+  assert.deepEqual(links.map((n) => [walk(n.kids).filter((x) => ["tx", "num", "gr", "ye"].some((c) => has(x, c))).map(txt).join(" ").trim(), n.props.href]), [
+    ["Home 2", "/?repo=%2Fr%2Fa&group=status"], ["Backlog 3", "/backlog?repo=%2Fr%2Fa&group=status"], ["Done this week 0", "/done?repo=%2Fr%2Fa&group=status"],
+    ["All repos 1 1", "/?group=status"], ["a 1 1", "/?repo=%2Fr%2Fa&group=status"], ["b", "/?repo=%2Fr%2Fb&group=status"]]);
+  assert.deepEqual(rail.filter((n) => n.props["aria-current"]).map((n) => [n.props["aria-current"], n.props.title]), [["page", "Home"], ["true", "a"]]);
+  assert.equal(txt(rail.find((n) => n.tag === "b")), "Repos");
+  assert.ok(rail.findIndex((n) => n.tag === "b") > rail.findIndex((n) => n.props.title === "Done this week"));
+  assert.deepEqual(hrefs(part(page({ view: "backlog" }), "hrail")).slice(4), ["/backlog", "/backlog?repo=%2Fr%2Fa", "/backlog?repo=%2Fr%2Fb"]);
+  assert.ok(!part(page({}, { home: null }), "hrail").some((n) => has(n, "num"))); // not read yet: no count, not 0
+});
+
+test("the top: the title names the repository, Group is a switch of links on Home only, and Start work starts in the filter's repository", () => {
+  const top = part(page({ repo: "/r/a" }), "htop");
+  assert.equal(txt(top.find((n) => n.tag === "h1")), "Home · a");
+  assert.deepEqual(part(top, "hflip").filter((n) => n.tag === "a").map((n) => [n.props.href, n.props["aria-current"] ?? null]), [[null, "true"], ["/?repo=%2Fr%2Fa&group=status", null], ["/?repo=%2Fr%2Fa&group=status", null]]);
+  assert.equal(top.find((n) => "data-start" in n.props).props.href, "/start?repo=%2Fr%2Fa");
+  for (const view of ["backlog", "done"]) assert.ok(!part(page({ view }), "htop").some((n) => has(n, "hflip")), view);
+  const off = page({}, { home: HOME(TWO, { up: false }), places: [{ key: "terminal", off: "No window." }] });
+  assert.ok(!off.some((n) => "data-start" in n.props) && off.some((n) => n.tag === "button" && n.props.disabled && n.props.title === "No window."));
+  assert.ok(off.some((n) => has(n, "note") && /^No multiplexer answers/.test(txt(n))) && !page().some((n) => has(n, "note") && /^No multiplexer/.test(txt(n))));
+});
+
+test("the phone's bars: Needs you stands apart from the repositories, before a hairline; the views are below, with their counts, and + beside them", () => {
+  const bar = one(page({ repo: "/r/a" }), "hbar"), filter = one(walk(bar.kids), "hfilter");
+  assert.deepEqual(filter.kids.map((n) => [n.tag, n.props.class ?? null]), [["a", null], ["i", null], ["div", "hscroll"]]);
+  assert.deepEqual([txt(filter.kids[0]), filter.kids[0].props.href], ["Needs you 1", "/?repo=%2Fr%2Fa&needs=1"]);
+  assert.deepEqual(filter.kids[2].kids.map((n) => [txt(n), n.props.href, n.props.class, n.props.draggable]), [["All repos", "/", null, "false"], ["a1", "/?repo=%2Fr%2Fa", "pick", "false"], ["b", "/?repo=%2Fr%2Fb", null, "false"]]);
+  assert.deepEqual(one(walk(bar.kids), "hviews").kids.map((n) => [n.props["aria-label"], n.props["aria-current"]]), [["Home, 2 tracks", "page"], ["Backlog, 3 open issues", null], ["Done this week", null]]);
+  assert.deepEqual([one(walk(bar.kids), "round").props.href, one(walk(bar.kids), "round").props["aria-label"]], ["/start?repo=%2Fr%2Fa", "Start work"]);
+  assert.equal(one(walk(one(page({ view: "done", repo: "/r/a" }), "hbar").kids), "hfilter").kids[0].props.href, "/?repo=%2Fr%2Fa&needs=1"); // from another view it goes Home with it on
+  assert.ok(!page({}, { home: HOME([], { repos: [], here: null }) }).some((n) => has(n, "hfilter")));
+});
+
+test("Home by repository: a heading with its counts and a + for that repository; an idle one says so; a row is drawn once, named by its key", () => {
+  const list = page(), heads = list.filter((n) => has(n, "hgrp")).map((n) => txt(one(walk(n.kids), "hgh")));
+  assert.deepEqual(heads, ["a1 needs you1 working", "bNobody is workingStart work"]);
+  assert.deepEqual(part(list, "hlist").filter((n) => n.tag === "a" && /^Start work in/.test(n.props["aria-label"] ?? "")).map((n) => n.props.href), ["/start?repo=%2Fr%2Fa", "/start?repo=%2Fr%2Fb"]);
+  assert.deepEqual(list.filter((n) => "data-row" in n.props).map((n) => n.props["data-row"]), ["run::x", "w"]);
+  const strip = one(list, "hstrip"), digits = walk(strip.kids).find((n) => n.tag === "svg" && has(n, "hlcd"));
+  assert.deepEqual([walk(strip.kids)[0].props.href, digits.props["aria-label"], walk(digits.kids).filter((n) => has(n, "l")).length], ["/?needs=1", 1, 2]);
+  assert.equal(txt(one(page({}, { home: HOME([TWO[1]]) }), "hstrip")), "Nothing needs you.");
+  const on = page({ needs: true });
+  assert.deepEqual([on.filter((n) => "data-row" in n.props).length, walk(one(on, "hstrip").kids).filter((n) => n.tag === "a").map((n) => n.props.href)], [1, ["/", "/"]]);
+  assert.equal(page({}, { open: "run::x" }).filter((n) => has(n, "hopen")).length, 1);
+});
+
+test("when Home cannot know, no heading, strip or count says that nothing is there", () => {
+  const over = { countKnown: false, warns: ["gh failed", "b"] }, quiet = page({}, { home: HOME([TWO[1]], over) }), some = page({}, { home: HOME(TWO, over) });
+  for (const l of [quiet, some, page({ group: "status" }, { home: HOME([TWO[1]], over) }), page({}, { home: HOME([], over) }), page({ view: "done" }, { home: HOME([], over) })]) assert.ok(!l.some((n) => n.kids.some((k) => typeof k === "string" && /Nothing needs|No agent is|Nobody is|Nothing was/.test(k))));
+  assert.equal(txt(one(quiet, "hwarn")), "Can't tell what needs you: gh failed · b"); // the reason once, on each width
+  assert.equal(txt(one(some, "hwarn")), "Can't tell if more needs you: gh failed · b");
+  assert.ok(!quiet.some((n) => has(n, "hstrip")));
+  assert.deepEqual([quiet, some, page()].map((l) => txt(one(l, "hfilter").kids[0])), ["Needs you ?", "Needs you 1+", "Needs you 1"]);
+  const nil = page({}, { home: HOME([], over) });
+  assert.deepEqual([txt(one(nil, "hnil")), txt(one(nil, "hwarn"))], ["Can't tell if an agent is at work.gh failedTry again", "b"]);
+});
+
+test("Home by status: the groups with their pictures; Needs you and Working say when they are empty", () => {
+  const heads = (home) => page({ group: "status" }, { home }).filter((n) => has(n, "hgrp")).map((n) => txt({ kids: n.kids.filter((k) => !has(k, "hrows")) }));
+  assert.deepEqual(heads(HOME(TWO)), ["Merge1", "Working1"]);
+  assert.deepEqual(heads(HOME([ROW(T("idle"))])), ["Needs youNothing needs you.", "WorkingNo agent is working.", "Idle1"]);
+});
+
+test("Backlog: a row, its Start link, and for one repository the chips; the search box is defaultValue and its form keeps the filters", () => {
+  const find = { q: "alp", by: "agent", label: ["bug"] }, list = page({ view: "backlog", repo: "/r/a" }, { find }), bl = part(list, "hlist");
+  assert.deepEqual(bl.filter((n) => has(n, "his")).map((n) => [n.props["data-row"], n.props["data-text"], txt(one(walk(n.kids), "hif"))]), [["issue:/r/a#1", "1 alpha first bug", "bug · agent · 3d"], ["issue:/r/a#3", "3 gamma", "From PR #9 · 1h"]]);
+  assert.deepEqual(bl.filter((n) => "data-do" in n.props).map((n) => [n.props.href, txt(n)]), [["/start?repo=%2Fr%2Fa&issue=1", "Start work"], ["/start?repo=%2Fr%2Fa&issue=3", "Resume"]]);
+  assert.deepEqual(bl.filter((n) => has(n, "chip")).map((n) => [n.props.href, n.props.class, n.props["aria-current"]]), [
+    ["/backlog?repo=%2Fr%2Fa&q=alp&label=bug", "chip", null], ["/backlog?repo=%2Fr%2Fa&q=alp&by=agent&label=bug", "chip on", "true"],
+    ["/backlog?repo=%2Fr%2Fa&q=alp&by=agent", "chip on", "true"], ["/backlog?repo=%2Fr%2Fa&q=alp&by=agent&label=bug&label=ui", "chip", null]]);
+  const box = bl.find((n) => n.tag === "input" && n.props.type === "search");
+  assert.deepEqual([box.props.name, box.props.defaultValue, "value" in box.props], ["q", "alp", false]);
+  assert.deepEqual(fields(one(bl, "hsearch")), { repo: "/r/a", by: "agent", label: "bug" });
+  assert.deepEqual([one(bl, "hquiet").props.id, one(bl, "hquiet").props.hidden], ["nomatch", true]);
+  const all2 = part(page({ view: "backlog" }), "hlist");
+  assert.ok(!all2.some((n) => has(n, "chip")) && txt(one(all2, "hgh")) === "a2 open issues"); // labels differ between repositories
+});
+
+test("Backlog: a repository whose issues could not be read keeps its heading, says so and offers Try again", () => {
+  const list = part(page({ view: "backlog" }, { backlogs: { "/r/a": ISSUES, "/r/b": "failed" } }), "hlist"), lost = one(list, "hfail");
+  assert.deepEqual(list.filter((n) => has(n, "hgh")).map(txt), ["a2 open issues", "b"]);
+  assert.equal(txt(lost), "Could not read the issues.Try again");
+  assert.deepEqual(walk(lost.kids).filter((n) => n.tag === "form").map((f) => [f.props.action, fields(f)]), [["/refresh", { repo: "/r/b" }]]);
+});
+
+test("Done this week: the tracks that are done, each with its pull request, how long ago, and its repository when all are shown", () => {
+  const done = ROW(T("done", null, { last: 1e12 - 3 * 3600e3, line: "Merged #842" }), { key: "d", lane: "done", title: "Split", ref: "#842", url: "https://github.com/o/a/pull/842", acts: [STOP] }), home = HOME([], { lanes: [{ key: "done", rows: [done] }] });
+  const list = part(page({ view: "done" }, { home }), "hlist"), row = one(list, "hdn");
+  assert.deepEqual([txt(one(list, "hsay")), one(walk(row.kids), "hti").props.href, one(walk(row.kids), "hpr").props.href, txt(one(walk(row.kids), "k-la")), txt(one(walk(row.kids), "hdr"))], ["Cooled: 1 track is done and needs nothing more.", done.href, "https://github.com/o/a/pull/842", "3h", "a"]);
+  assert.ok(!page({ view: "done", repo: "/r/a" }, { home }).some((n) => has(n, "hdr")));
+  assert.deepEqual(part(page({ view: "done" }, { home, open: "d" }), "hopen").filter((n) => n.tag === "form").map((n) => n.props.action), ["/stop"]);
+  assert.equal(txt(one(part(page({ view: "done" }, { home: HOME([], { lanes: [{ key: "done", rows: [{ ...done, deliveries: ["Answer delivery failed"] }] }] }) }), "hdn"), "hdl")), "Answer delivery failed");
+});
+
+test("an empty state is one title, one text and one action; loading is three bars with a word for a screen reader", () => {
+  const nil = (over, props) => { const l = part(page(over, props), "hnil"); return [l[0].props["data-empty"], l.filter((n) => ["a", "button"].includes(n.tag)).map((n) => [n.tag, txt(n), n.props.href ?? null])]; };
+  assert.deepEqual(nil({}, { home: HOME([], { engineDown: true }) }), ["engine", [["button", "Try again", null]]]);
+  assert.deepEqual(nil({ repo: "/r/b" }), ["idle", [["a", "Start work in b", "/start?repo=%2Fr%2Fb"]]]);
+  assert.deepEqual(nil({}, { home: HOME([]) }), ["first", [["a", "Start work", "/start"]]]);
+  assert.deepEqual(nil({ view: "backlog", repo: "/r/b" }), ["noissues", [["a", "Start work", "/start?repo=%2Fr%2Fb"], ["a", "Open issues on GitHub", "https://github.com/o/b/issues"]]]);
+  assert.deepEqual(nil({ view: "done", repo: "/r/b" }), ["nodone", [["a", "See what is running now", "/?repo=%2Fr%2Fb"]]]);
+  const wait = part(page({ view: "backlog" }, { backlogs: {} }), "hskel");
+  assert.deepEqual([wait[0].props["aria-busy"], txt(one(wait, "sr")), wait.filter((n) => has(n, "hsk")).length], ["true", "Loading issues", 3]);
+  const down = page({}, { home: HOME([], { engineDown: true }) });
+  assert.deepEqual(fields(part(down, "hnil").find((n) => n.tag === "form")), { repo: "" });
+  assert.equal(part(down, "htop").find((n) => "data-start" in n.props).props.href, "/start"); // a Full access start needs no engine
+});
+
+test("the foot and the notes: Refresh posts its repository, the theme switch, the other Homes, what failed, the mark of a running refresh, and the code warning", () => {
+  const list = page({}, { theme: "dark", home: HOME(TWO, { links: [{ name: "mini", url: "https://mini.example" }], warns: ["a", "b"], refreshing: true, codeChanged: true }) }), rail = part(list, "hrail");
+  assert.deepEqual(fields(rail.find((n) => n.tag === "form" && n.props.action === "/refresh")), { repo: "/r/a" });
+  assert.deepEqual(rail.filter((n) => has(n, "hfw")).map((n) => [txt(n), n.props["aria-pressed"], n.props["data-theme-to"]]), [["Light", "false", "light"], ["Dark", "true", null]]);
+  assert.deepEqual([txt(one(rail, "halso")), rail.find((n) => n.props.target === "_blank").props.href], ["Also: mini ↗", "https://mini.example"]);
+  assert.equal(txt(one(list, "hwarn")), "a · b");
+  assert.equal(txt(one(walk(one(part(list, "hlist"), "hfoot").kids), "halso")), "Also: mini ↗"); // the narrow rail has no room for them: the list's foot does
+  assert.match(CSS, /@media\(min-width:640px\) and \(max-width:899px\)\{\.hlist>\.hfoot:has\(\.halso\)\{display:grid/);
+  assert.deepEqual([list, page()].map((l) => [l.filter((n) => n.props.id === "loading").length, l.find((n) => "data-code-warning" in n.props).props.hidden, l.filter((n) => n.tag === "main" && "data-home" in n.props).length]), [[1, false, 1], [0, true, 1]]);
+  assert.ok(!list.some((n) => "style" in n.props || "checked" in n.props));
+});
+
+test("ListRow: the open part of a row has the agent menu of its step, and the first button of a row that waits for you is yellow", () => {
+  const picks = [{ key: "claude", name: "Claude", why: "", models: [{ value: "claude:", label: "Default" }, { value: "claude:opus", label: "opus" }] }], open = draw(ROW(T("needs", "other"), { acts: [NEXT, STOP] }), { open: true, picks });
+  assert.deepEqual(open.filter((n) => n.props.name === "pick").map((n) => n.props.value), ["claude:", "claude:opus"]);
+  assert.deepEqual(open.filter((n) => n.tag === "form").map((f) => walk(f.kids).find((n) => n.tag === "button").props.class ?? null), ["you", "nokey"]);
+});
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-5-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
```

```diff task-5-code
diff --git a/home/app/views.js b/home/app/views.js
--- a/home/app/views.js
+++ b/home/app/views.js
@@ -4,3 +4,3 @@
 import { ICONS, SVG_ATTRS } from "./icons.js";
-import { hrefOf, CODE_CHANGED, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, needsMe } from "./logic.js";
+import { hrefOf, CODE_CHANGED, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, needsMe, VIEWS, placeHref, toView, toRepo, toGroup, toNeeds, filterOf, talliesOf, countOf, screenOf, startOff, headOf, needsSay } from "./logic.js";
 import { Chat } from "./chat.js";
@@ -126,2 +126,59 @@
 
+// One issue of the Backlog, and one track that is done. ListRow draws a track of Home.
+const IssueRow = ({ row: r, root, off }) => { const href = hrefOf({ page: "start", params: { repo: root, issue: r.number } }), label = r.start === "Resume" ? "Resume" : "Start work";
+  return html`<li class="hrow2 his" data-row=${"issue:" + root + "#" + r.number} data-lane="backlog" data-text=${r.text}>${r.url ? html`<a class="hc" href=${r.url} target="_blank" rel="noreferrer" title="Open on GitHub" data-out>${r.ref}</a>` : html`<span class="hc">${r.ref}</span>`}<span class="hin"><span>${r.title}</span>${r.sub ? html`<span class="hsb2">${r.sub}</span>` : null}</span><span class="hc hif">${[...r.labels, r.from, r.by, r.age].filter(Boolean).join(" · ")}</span>${off ? html`<button type="button" class="hb flat" disabled title=${off}>${label}</button>` : html`<a class="hb flat" href=${href} data-do>${label}</a>`}</li>`; };
+const DoneRow = ({ row, all, picks, repo, open, now }) => { const { t } = row, more = row.acts.length > 0 || row.deliveries.length > 0;
+  return html`<li class=${"hrow2 hdn" + (all ? "" : " one") + (open ? " hon" : "")} data-row=${row.key} data-lane=${row.lane}><${Icon} name="check" cls="hck" />${all ? html`<span class="hc hdr">${t.repo?.label ?? ""}</span>` : null}<span class="hin">${row.href ? html`<a class="hti" href=${row.href}>${row.title}</a>` : row.title} <${Undelivered} texts=${row.deliveries} /></span>${row.url ? html`<a class="hc hpr" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel} data-out>${row.ref || "Link ↗"}</a>` : html`<span class="hc"></span>`}<span class="hc k-la" title=${t.line}>${ago(t.last, now)}</span>${more
+    ? html`<button type="button" class="hmore" data-open=${row.key} aria-expanded=${open ? "true" : "false"} aria-label=${(open ? "Close " : "More for ") + row.title}><${Icon} name="chevron-down" /></button>` : html`<span></span>`}${open ? html`<div class="hopen" tabindex="-1" role="group" aria-label=${"More for " + row.title}><p class="why">${t.line}</p>${row.deliveries.map((text) => html`<${Note} text=${text} />`)}<${Acts} row=${{ ...row, url: null }} picks=${picks} repo=${repo} /></div>` : null}</li>`; };
+
+// A number in seven segments, as on a display: the unlit ones stay faintly visible.
+const SEGMENTS = { a: "M1.5 1h5", b: "M7 1.5v4", c: "M7 7.5v4", d: "M1.5 12h5", e: "M1 7.5v4", f: "M1 1.5v4", g: "M1.5 6.5h5" }, LIT = ["abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg"];
+const Lcd = ({ n }) => { const digits = [...String(n)], w = digits.length * 10 - 2; return html`<svg class="hlcd" role="img" aria-label=${n} viewBox=${"0 0 " + w + " 13"} width=${w * 20 / 13} height="20">${digits.map((d, i) => Object.entries(SEGMENTS).map(([k, path]) => html`<path class=${LIT[d].includes(k) ? "l" : null} transform=${"translate(" + i * 10 + ")"} d=${path} />`))}</svg>`; };
+
+const plural = (n, one, more) => n + " " + (n === 1 ? one : more);
+const StartLink = ({ off, repo = null, cls = "", children }) => (off ? html`<button type="button" class=${"hb key" + cls} disabled title=${off} aria-label="Start work">${children}</button>` : html`<a class=${"hb key" + cls} href=${hrefOf({ page: "start", params: { repo } })} aria-label=${cls ? "Start work" : null} data-start>${children}</a>`);
+// A switch with two words: links when the address holds the choice, else buttons that main.js reads (data-theme-to).
+const Flip = ({ label, a, b, on, href, to }) => { const one = (text, me) => (href ? html`<a class="hfw" href=${me ? null : href} aria-current=${me ? "true" : null}>${text}</a>` : html`<button type="button" class="hfw" data-theme-to=${me ? null : to} aria-pressed=${me ? "true" : "false"}>${text}</button>`);
+  return html`<div class="hflip" role="group" aria-label=${label}>${href ? html`<span class="hleg">${label}</span>` : null}${one(a, !on)}${href ? html`<a class=${"hsw" + (on ? " r" : "")} href=${href} aria-label=${"Switch: " + label}><i></i></a>` : html`<button type="button" class=${"hsw" + (on ? " r" : "")} data-theme-to=${to} aria-label="Switch the theme"><i></i></button>`}${one(b, on)}</div>`; };
+const Foot = ({ home, theme }) => html`<div class="hfoot"><div class="hkeys"><span><kbd>j</kbd> <kbd>k</kbd> up/down</span><span><kbd>Enter</kbd> do it</span><span><kbd>r</kbd> refresh</span></div><div class="hfl"><${Flip} label="Theme" a="Light" b="Dark" on=${theme === "dark"} to=${theme === "dark" ? "light" : "dark"} /><${Refresh} fields=${{ repo: home?.here?.root ?? "" }} /></div>${home?.links.length ? html`<span class="halso">Also:${home.links.map((l) => html` <a href=${l.url} target="_blank" rel="noreferrer">${l.name} ↗</a>`)}</span>` : null}</div>`;
+
+// First the views, then the repositories: a filter on whichever view is open. The open view is a lit pill, the picked repository a dot.
+const ViewRail = ({ at, repo, home, backlogs, theme }) => html`<nav class="hrail" aria-label="Views and repositories"><a class="hlogo" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /><span class="tx">Forge</span></a>${VIEWS.map(([v, name]) => { const n = countOf(v, repo, home, backlogs);
+    return html`<a key=${v} class=${"hnav" + (at.view === v ? " on" : "")} href=${placeHref(toView(at, v))} aria-current=${at.view === v ? "page" : null} title=${name}><${Icon} name=${"v-" + v} /><span class="tx">${name}</span>${n === null ? null : html`<span class="num">${n}</span>`}</a>`; })}${home?.repos.length ? html`<div class="hrl"><b>Repos</b><span aria-hidden="true">Run</span><span aria-hidden="true">You</span></div>${[{ root: null, label: "All repos", icon: "list" }, ...home.repos].map((r) => { const { working, needs } = talliesOf(home, r.root), [, why] = needsSay(needs, home);
+    return html`<a key=${r.root ?? ""} class=${"hnav" + (repo === r.root ? " pick" : "")} href=${placeHref(toRepo(at, r.root))} aria-current=${repo === r.root ? "true" : null} title=${r.label}><${Icon} name=${r.icon} /><span class="tx">${r.label}</span><span class="hrd" title=${why ?? `${working} working, ${plural(needs, "needs you", "need you")}`}><span class="gr">${working || ""}</span><span class="ye">${needs || ""}</span></span></a>`; })}` : null}<span class="grow"></span><${Foot} home=${home} theme=${theme} /></nav>`;
+
+// The phone's two floating bars: the filter row, then the views with Start work beside them. main.js scrolls the repositories by the wheel and by a drag, and fades an edge that hides some.
+const ViewBar = ({ at, repo, home, backlogs, off }) => { const { needs } = talliesOf(home, repo), [count, why] = needsSay(needs, home);
+  return html`<div class="hbar" id="hbar">${home?.repos.length ? html`<div class="hfilter" role="group" aria-label="Filter"><a class=${at.needs ? "pick" : null} href=${placeHref(toNeeds(at))} aria-current=${at.needs ? "true" : null} title=${why}>Needs you <b class=${needs ? null : "z"}>${count}</b></a><i></i><div class="hscroll">${[{ root: null, label: "All repos" }, ...home.repos].map((r) => { const n = r.root ? talliesOf(home, r.root).needs : 0;
+    return html`<a key=${r.root ?? ""} class=${repo === r.root ? "pick" : null} href=${placeHref(toRepo(at, r.root))} aria-current=${repo === r.root ? "true" : null} draggable="false">${r.icon ? html`<${Icon} name=${r.icon} />` : null}<span class="ell">${r.label}</span>${n ? html`<b>${n}</b>` : null}</a>`; })}</div></div>` : null}<nav class="hviews" aria-label="Views">${VIEWS.map(([v, name]) => { const n = v === "done" ? null : countOf(v, repo, home, backlogs);
+    return html`<a key=${v} class=${at.view === v ? "on" : null} href=${placeHref(toView(at, v))} aria-current=${at.view === v ? "page" : null} aria-label=${name + (n === null ? "" : ", " + plural(n, v === "backlog" ? "open issue" : "track", v === "backlog" ? "open issues" : "tracks"))}><${Icon} name=${"v-" + v} />${n === null ? null : html`<span class="num">${n}</span>`}</a>`; })}</nav><${StartLink} off=${off} repo=${repo} cls=" round"><${Icon} name="plus" /></${StartLink}></div>`; };
+
+// One empty state (screenOf in logic.js): what is empty, why, and one next action.
+const Empty = ({ screen: { kind, title, text, act, link }, off, repo }) => (kind === "loading"
+  ? html`<div class="hskel" aria-busy="true"><span class="sr">${title}</span>${[1, 2, 3].map((n) => html`<div class=${"hsk w" + n}><i></i><i></i><i></i></div>`)}</div>`
+  : html`<div class="hnil" data-empty=${kind}><b>${title}</b>${text ? html`<p>${text}</p>` : null}<div class="do">${act.again ? html`<${Post} action="/refresh" fields=${{ repo: repo ?? "" }}><button class="hb key">${act.label}</button></${Post}>` : "start" in act ? html`<${StartLink} off=${off} repo=${act.start}>${kind === "idle" ? null : html`<${Icon} name="plus" />`}${act.label}</${StartLink}>` : html`<a class="hlink" href=${act.href}>${act.label}</a>`}${link ? html`<a class="hlink" href=${link.href} target="_blank" rel="noreferrer">${link.label}</a>` : null}</div></div>`);
+
+// The Backlog's search and filters. The search box is defaultValue: main.js hides the rows as the person types, and Preact must not write over the text. The chips are one repository's: labels differ between repositories.
+const Find = ({ at, find, data }) => { const picked = find.label ?? [], to = (over) => placeHref(at, { ...find, ...over }), chip = (href, on, text) => html`<a key=${text} href=${href} class=${"chip" + (on ? " on" : "")} aria-current=${on ? "true" : null}>${text}</a>`;
+  return html`<div class="hfind"><form method="get" action="/backlog" class="hsearch"><${Hidden} fields=${{ ...(at.repo ? { repo: at.repo } : {}), ...(at.group === "status" ? { group: "status" } : {}), ...(find.by ? { by: find.by } : {}), label: picked }} /><input type="search" name="q" defaultValue=${find.q ?? ""} placeholder="Search issues" aria-label="Search issues" /></form>${data ? html`${data.filters.map((f) => chip(to({ by: f.key === "all" ? null : f.key }), f.on, f.label))}${data.labels.map((l) => chip(to({ label: l.on ? picked.filter((x) => x !== l.name) : [...picked, l.name] }), l.on, l.name + " " + l.count))}` : null}</div>`; };
+
+const Heading = ({ g, count, plus }) => html`<div class="hgh">${g.icon ? html`<${Icon} name=${g.icon} cls=${g.none ? "off" : ""} />` : html`<span class="hgi"></span>`}<h2>${g.label}</h2><span class="hcnt">${count}</span><span class="grow"></span>${plus}</div>`;
+const Groups = ({ at, screen, home, repo, open, off, now }) => { const at0 = home.here?.root ?? "", all = !repo, status = at.group === "status";
+  if (at.view === "done") return html`<p class="hsay">Cooled: ${plural(screen.groups[0].rows.length, "track is done and needs", "tracks are done and need")} nothing more.</p><ul class="hrows hsheet">${screen.groups[0].rows.map((row) => html`<${DoneRow} key=${row.key} row=${row} all=${all} picks=${home.picks[row.root]} repo=${at0} open=${open === row.key} now=${now} />`)}</ul>`;
+  if (at.view === "backlog") return html`<div id="bl" class="hsheet">${screen.groups.map((g) => { const n = g.failed ? "" : plural(g.rows.length, "open issue", "open issues");
+    return html`<section class="hgrp" key=${g.key}>${all ? html`<${Heading} g=${g} count=${n} />` : html`<p class="hsay">${n}</p>`}${g.failed ? html`<div class="hquiet hfail">Could not read the issues.<${Post} action="/refresh" fields=${{ repo: g.root }}><button class="hb flat">Try again</button></${Post}></div>` : null}<ul class="hrows">${g.rows.map((r) => html`<${IssueRow} key=${r.number} row=${r} root=${g.root} off=${off} />`)}</ul></section>`; })}<p class="hquiet" id="nomatch" hidden>No issue matches.</p></div>`;
+  const rows = (g) => html`<ul class="hrows">${g.rows.map((row) => html`<${ListRow} key=${row.key} row=${row} picks=${home.picks[row.root]} repo=${at0} status=${status} open=${open === row.key} now=${now} />`)}</ul>`;
+  return html`<div class="hcols" aria-hidden="true"><span></span><span>Track</span><span class="k-ph">Phase</span><span class="k-pl">Plan</span><span class="k-ac">Last 2 hours</span><span class="k-is">Issue</span><span class="k-ru">Runs in</span><span class="k-pr">PR</span><span>Last</span><span></span></div>${screen.groups.map((g) => { if (status) return html`<section class="hgrp" key=${g.key}><${Heading} g=${g} count=${g.none ? "" : g.rows.length} />${g.none ? html`<p class="hquiet">${g.none}</p>` : rows(g)}</section>`;
+    const start = !g.root ? null : off ? html`<button type="button" class=${g.rows.length ? "hplus" : "hb flat"} disabled title=${off} aria-label=${"Start work in " + g.label}>${g.rows.length ? html`<${Icon} name="plus" />` : "Start work"}</button>` : html`<a class=${g.rows.length ? "hplus" : "hb flat"} href=${hrefOf({ page: "start", params: { repo: g.root } })} aria-label=${"Start work in " + g.label} title=${"Start work in " + g.label}>${g.rows.length ? html`<${Icon} name="plus" />` : "Start work"}</a>`;
+    return html`<section class=${"hgrp" + (g.rows.length ? "" : " hidle")} key=${g.key}><${Heading} g=${g} count=${g.needs || g.working ? html`${g.needs ? html`<b>${plural(g.needs, "needs you", "need you")}</b>` : null}${g.working ? html`<span>${g.working} working</span>` : null}` : g.idle} plus=${start} />${g.rows.length ? rows(g) : null}</section>`; })}`; };
+
+// The three list views in their shell. at: placeOf the address. find: the Backlog's { q, by, label }. backlogs: root -> GET /api/backlog's data or "failed". failed: the last read of Home failed. open: the key of the row whose open part is drawn.
+// theme: "light" or "dark", as it is drawn. places: GET /api/start's, or null.
+export const Lists = ({ at, find = {}, home = null, backlogs = {}, failed = false, open = null, theme = "light", places = null, now = Date.now() }) => {
+  const screen = screenOf(at, { home, backlogs, failed }), repo = filterOf(at, home), off = startOff(home, places), head = headOf(at, home), rows = screen.kind === "rows", { needs } = talliesOf(home, repo), onHome = at.view === "home" && rows, [, why] = needsSay(needs, home);
+  const all = home?.warns ?? [], warns = screen.kind === "engine" ? [] : screen.text && screen.text === all[0] ? all.slice(1) : onHome && why ? [why, ...all.slice(1)] : all; // the reason is said once
+  return html`<div class="hm"><${ViewRail} at=${at} repo=${repo} home=${home} backlogs=${backlogs} theme=${theme} /><div class="hmain"><header class="htop"><a class="hlogo2" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /></a><h1>${head.view}${head.repo ? html`<span> · ${head.repo}</span>` : null}</h1>${onHome ? html`<${Flip} label="Group" a="Repo" b="Status" on=${at.group === "status"} href=${placeHref(toGroup(at))} />` : null}<span class="grow"></span><${StartLink} off=${off} repo=${repo}><${Icon} name="plus" />Start work <kbd>N</kbd></${StartLink}></header>
+<main class="hlist" data-home>${home?.refreshing ? html`<i id="loading" hidden></i>` : null}<${CodeWarning} changed=${!!home?.codeChanged} />${home && !home.up ? html`<${Note} text=${NO_MULTIPLEXER} />` : null}${warns.length ? html`<p class="hwarn"><${Icon} name="triangle-alert" /><span>${warns.join(" · ")}</span></p>` : null}${at.view === "backlog" && ["rows", "nomatch"].includes(screen.kind) ? html`<${Find} at=${at} find=${find} data=${repo ? backlogs[repo] : null} />` : null}${onHome && needs ? html`<p class="hstrip"><a href=${placeHref(toNeeds(at))} aria-current=${at.needs ? "true" : null}><${Icon} name="s-you" />Needs you <${Lcd} n=${needs} /></a>${at.needs ? html`<a class="hlink" href=${placeHref(toNeeds(at))}>Show all tracks</a>` : null}</p>` : onHome && at.group === "repo" && !why ? html`<p class="hstrip hquiet">Nothing needs you.</p>` : null}${rows ? html`<${Groups} at=${at} screen=${screen} home=${home} repo=${repo} open=${open} off=${off} now=${now} />` : html`<${Empty} screen=${screen} off=${off} repo=${repo} />`}<${Foot} home=${home} theme=${theme} /></main></div><${ViewBar} at=${at} repo=${repo} home=${home} backlogs=${backlogs} off=${off} /></div>`;
+};
+
 // hrefFor(root): the link of one repository. Nothing with one repository or none.
diff --git a/home/page.js b/home/page.js
--- a/home/page.js
+++ b/home/page.js
@@ -17,2 +17,23 @@
 const LIST_CSS = `
+.hm{position:relative;display:grid;grid-template-columns:232px minmax(0,1fr);height:100dvh;background:var(--f-plate);color:var(--f-ink);font:400 13px/1.4 var(--f-body);-webkit-font-smoothing:antialiased}body:has(.hm){background:var(--f-rail)}.hm :focus-visible{outline:2px solid var(--f-focus);outline-offset:2px}.hm .i{stroke-width:2}.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}.ell{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
+.hrail{display:flex;flex-direction:column;min-height:0;padding:0 8px 14px;overflow:auto;background:var(--f-rail)}.hrail :focus-visible{outline-offset:-2px}
+.hlogo{display:flex;align-items:center;gap:9px;flex:none;height:44px;margin:4px 0;padding:0 8px;border-radius:4px;font:700 21px/1 var(--f-body);letter-spacing:-.03em;text-decoration:none}.hlogo .i{width:27px;height:27px}.hlogo:hover{color:var(--f-mid)}
+.hnav{position:relative;display:flex;align-items:center;gap:8px;flex:none;min-height:31px;padding:0 5px;border-radius:4px;color:var(--f-mid);font-weight:500;letter-spacing:-.015em;text-decoration:none}.hnav:hover{background:var(--f-plate)}.hnav.on{background:var(--f-hi);color:var(--f-ink);font-weight:700}.hnav .i{width:24px;height:24px}.hnav .tx{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
+.hnav.pick{color:var(--f-ink);font-weight:700}.hnav.pick::before,.hscroll .pick::before{content:"";position:absolute;left:-7px;top:50%;width:6px;height:6px;margin-top:-3px;border-radius:50%;background:var(--f-ink)}
+.num{padding-right:1px;color:var(--f-mute);font-weight:500;font-variant-numeric:tabular-nums}.hrd{display:grid;grid-template-columns:17px 23px;flex:none;text-align:right;font-weight:500;font-variant-numeric:tabular-nums}.hrd .gr{color:var(--f-runt)}.hrd .ye{color:var(--f-yout);font-weight:700}
+.hrl{display:flex;align-items:baseline;flex:none;margin-top:22px;padding:0 5px 4px 8px;font-size:12px;line-height:16px;color:var(--f-mute)}.hrl b{flex:1;font-weight:500}.hrl span{width:25px;text-align:right}.hrl span:last-child{width:23px}
+.hfoot{display:grid;gap:11px;padding:14px 8px 0;color:var(--f-mute);font-size:12px}.hkeys{display:flex;flex-wrap:wrap;gap:6px 11px}.hfl{display:flex;align-items:center;justify-content:space-between}.hfoot .rf{width:28px;height:28px;padding:0;color:var(--f-mid)}.hfoot .rf:hover{background:var(--f-plate)}.hlist>.hfoot{display:none}kbd{display:inline-block;padding:0 5px;border-radius:3px;background:var(--f-plate);font:500 11px/17px ui-monospace,SFMono-Regular,Menlo,monospace}.hb kbd{padding:0 0 0 2px;background:none;opacity:.7}
+.hflip{display:flex;align-items:center;gap:8px;flex:none}.hleg{margin-right:3px;font-size:12px;color:var(--f-mute)}.hfw{display:inline-flex;align-items:center;height:auto;min-height:26px;padding:0;border:0;background:none;font:500 13px var(--f-body);color:var(--f-mute);text-decoration:none}.hfw:hover{background:none;color:var(--f-ink)}.hfw:is([aria-current],[aria-pressed=true]){color:var(--f-ink);font-weight:700}
+.hsw{position:relative;display:block;width:40px;height:20px;flex:none;padding:2px;border:0;border-radius:4px;background:var(--f-slot)}.hsw:hover{background:var(--f-slot)}.hsw i{display:block;width:19px;height:16px;border-radius:3px;background:repeating-linear-gradient(90deg,var(--f-edge) 0 1px,transparent 1px 3px) center/7px 8px no-repeat,var(--f-cap);transition:margin .12s}.hsw.r i{margin-left:17px}
+.hmain{display:flex;flex-direction:column;min-width:0;min-height:0}.htop{display:flex;align-items:center;gap:24px;flex:none;height:54px;padding:0 20px 0 22px}.htop h1{min-width:0;margin:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font:700 21px/1.2 var(--f-body);letter-spacing:-.025em}.htop h1 span{color:var(--f-mute);font-weight:500}.htop .hb{flex:none}.hlogo2,.hbar{display:none}.hlogo2 .i{width:30px;height:30px}
+.hlist{display:block;flex:1;min-height:0;padding:0 12px 24px;overflow:auto;scrollbar-color:var(--f-off) transparent;scrollbar-width:thin}
+.hstrip{display:flex;align-items:center;gap:18px;margin:0;padding:2px 10px 12px}.hstrip>a:first-child{display:flex;align-items:center;gap:9px;font:700 15px/1 var(--f-body);text-decoration:none}.hstrip .i{width:16px;height:16px}.hlcd path{fill:none;stroke:var(--f-line);stroke-width:1.9}.hlcd .l{stroke:var(--f-yout)}
+.hgrp+.hgrp{margin-top:11px}.hgrp:not(.hidle):not(:has(li:not([hidden]),.hquiet)){display:none}.hgh{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:8px;height:30px;padding:0 6px 0 8px;background:var(--f-plate)}.hgh h2{margin:0;font:700 15px/1.2 var(--f-body);letter-spacing:-.012em;white-space:nowrap}.hgh .i,.hgi{width:20px;height:20px;flex:none}.hgh .i:has(g){width:16px;height:16px;margin:0 2px}.hgh .off{filter:grayscale(1);opacity:.45}.hgi{width:16px;margin:0 2px}
+.hcnt{display:flex;gap:11px;margin-left:5px;min-width:0;color:var(--f-mute);white-space:nowrap}.hcnt b{color:var(--f-yout);font-weight:700}.hidle h2{color:var(--f-mid)}.hidle .hb{min-height:26px;padding:0 10px;font-size:12.5px}.hplus{display:grid;place-items:center;width:28px;height:26px;padding:0;border-radius:4px;color:var(--f-mid)}.hplus:hover{background:var(--f-tone2);color:var(--f-ink)}.hplus .i{width:18px;height:18px}
+.hquiet{margin:0;padding:0 10px 6px 36px;line-height:20px;color:var(--f-mute)}.hstrip.hquiet{padding:2px 10px 12px}.hfail{display:flex;align-items:center;gap:12px}.hfail .hb{min-height:26px;padding:0 10px;font-size:12.5px}.hsay{margin:0;padding:3px 10px 10px;color:var(--f-mute)}.hwarn{display:flex;align-items:center;gap:8px;margin:0;padding:0 10px 10px;font-size:12px;color:var(--f-mid);overflow-wrap:anywhere}.hlist .note{padding:0 10px 10px;color:var(--f-mid)}
+.hsheet{max-width:920px}.hrow2{position:relative;display:grid;align-items:center;gap:11px;min-height:36px;padding:0 10px;border-top:1px solid var(--f-line)}.hrow2:first-child{border-color:transparent}.hrow2.cur,.hrow2.hon{outline:0;background:var(--f-hi);border-color:transparent;border-radius:4px}.his{grid-template-columns:42px minmax(0,1fr) auto 104px}.his .hb{min-height:25px;padding:0 10px;font-size:12.5px}.hin{min-width:0;overflow-wrap:anywhere}.hsb2{margin-left:9px;font-size:12px;color:var(--f-mute)}.hif{max-width:260px;color:var(--f-mute)}.hrow2 a.hc{color:var(--f-mute)}
+.hdn{grid-template-columns:18px 168px minmax(0,1fr) auto 32px 24px}.hdn.one{grid-template-columns:18px minmax(0,1fr) auto 32px 24px}.hck{width:18px;height:18px;color:var(--f-runt)}.hdr{color:var(--f-mute)}.hrow2 a.hpr{color:var(--f-runt)}.hti{text-decoration:none}.hti::after{content:"";position:absolute;inset:0}.hdn .k-la{text-align:right}.hrow2 .hmore{position:relative;z-index:1}
+.hnil{max-width:500px;padding:6px 10px 0;line-height:1.45}.hnil b{display:block;font:700 15px/1.35 var(--f-body);letter-spacing:-.012em}.hnil p{margin:3px 0 0;color:var(--f-mute)}.hnil .do{display:flex;flex-wrap:wrap;align-items:center;gap:10px 18px;margin-top:15px}.hlink{display:inline-flex;align-items:center;min-height:26px;color:var(--f-ink);font-weight:500;text-decoration:underline;text-decoration-color:var(--f-off);text-underline-offset:3px}.hlink:hover{text-decoration-color:currentColor}
+.hskel{max-width:920px}.hsk{display:grid;grid-template-columns:42px minmax(0,1fr) 84px;gap:11px;align-items:center;min-height:36px;padding:0 10px;border-top:1px solid var(--f-line)}.sr+.hsk{border-top:0}.hsk i{height:9px;border-radius:2px;background:var(--f-tone);animation:horb 2.4s ease-in-out infinite}.hsk i:first-child{width:28px}.hsk i:last-child{height:25px;border-radius:4px}.w1 i:nth-child(2){width:62%}.w2 i:nth-child(2){width:44%}.w3 i:nth-child(2){width:53%}
+.hfind{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:0 10px 10px}.hsearch{flex:0 1 260px}.hfind .chip{background:var(--f-tone)}.hfind .chip.on{border-color:var(--f-ink)}.hsearch input{background:var(--f-hi);border-color:var(--f-edge);border-radius:4px;font:13px var(--f-body)}
 .hb{display:inline-flex;align-items:center;justify-content:center;gap:7px;height:auto;min-height:30px;padding:0 13px;border:0;border-radius:4px;background:var(--f-tone);color:var(--f-ink);font:600 13px/1.2 var(--f-body);white-space:nowrap;text-decoration:none;cursor:pointer}.hb:hover{background:var(--f-tone2)}
@@ -47,3 +68,14 @@
 @container hlist (max-width:619px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 72px 28px 112px}.k-pr{display:none}.hpl{display:inline}}
-@media(max-width:639px){.hcols{display:none}.hrow{grid-template-columns:16px 70px 46px minmax(26px,1fr) auto;grid-template-areas:"g t t t a" "g l w p a" "g m m m m";gap:3px 6px;min-height:84px;padding:7px 8px}.hrow.hon{grid-template-rows:none}
+@media(max-width:899px){.hm{grid-template-columns:56px minmax(0,1fr)}.hrail .tx:not(.num),.hrl,.hrail .hkeys,.hrail .hfw,.hrail .halso{display:none}.hlogo{justify-content:center;padding:0}.hlogo+*{margin-top:0}.hnav{width:56px;min-height:36px;margin:0 -8px;padding:0;justify-content:center;border-radius:0}.hnav:is(.on,:hover){background:none}.hnav .i{border-radius:4px}.hnav:hover .i{background:var(--f-plate);box-shadow:0 0 0 3px var(--f-plate)}.hnav.on .i{background:var(--f-hi);box-shadow:0 0 0 3px var(--f-hi)}.hnav.pick::before{left:1px}.hrl+.hnav{margin-top:22px}
+.hrail .num{position:absolute;left:calc(50% + 6px);top:0;min-width:12px;padding:0 2px;border-radius:6px;background:var(--f-tone);color:var(--f-ink);font-size:9.5px;line-height:12px;text-align:center}.hrail .hrd{position:absolute;left:calc(50% + 13px);grid-template-columns:13px;font-size:11px;line-height:13px;text-align:center}.hrd .ye{order:-1}.hrail .hfoot{padding:14px 0 0}.hrail .hfl{flex-direction:column;gap:11px}}
+@media(min-width:640px) and (max-width:899px){.hlist>.hfoot:has(.halso){display:grid;padding:22px 10px 0}.hlist>.hfoot>:not(.halso){display:none}}
+@media(max-width:639px){.hm{--bars:calc(120px + max(12px,env(safe-area-inset-bottom)));display:flex;flex-direction:column}.hrail,.htop .hb,.hstrip{display:none}.hmain{flex:1}.htop{height:50px;gap:8px;padding:0 14px 0 16px}.hlogo2{display:grid;place-items:center;flex:none;width:40px;height:44px;margin-left:-5px}.htop h1{font-size:19px}.htop .hflip{margin-left:auto;gap:6px}.htop :is(.hleg,.grow){display:none}.hfw{min-height:44px;padding:0 3px}.hsw{width:50px;height:26px}.hsw::after{content:"";position:absolute;inset:-9px 0}.hsw i{width:24px;height:22px}.hsw.r i{margin-left:22px}
+.hlist{padding:0 8px calc(var(--bars) + 12px);scroll-padding-bottom:var(--bars)}.hlist>.hfoot{display:grid;padding:22px 8px 0}.hlist .hkeys{display:none}.hlist .halso a{display:inline-flex;align-items:center;min-height:44px}.hfoot .rf{width:44px;height:44px}.hgh{height:44px;padding-right:0}.hgh h2{font-size:17px;overflow:hidden;text-overflow:ellipsis;min-width:0}.hcnt{flex:none;gap:8px;margin-left:0;font-size:13.5px}.hplus{width:44px;height:44px}.hidle .hcnt{display:none}.hidle .hb,.hfail .hb,.hlink,.hnil .hb{min-height:44px}.hgrp+.hgrp{margin-top:14px}
+.hnil,.hquiet{font-size:14px}.hnil{padding:8px 8px 0}.hnil b{font-size:16.5px}.hquiet{padding-left:33px}.hsk{min-height:54px}.his{grid-template-columns:42px minmax(0,1fr) auto;padding:8px}.his .hb{min-height:44px}.hif,.hsb2,.hdr{display:none}.his .hc{line-height:44px}.his .hc,.hdn .hc{align-self:center}.hdn,.hdn.one{grid-template-columns:18px minmax(0,1fr) auto auto 24px;min-height:44px;padding:0 8px}.hdn .hpr{line-height:44px}.hrow2 .hmore{width:44px;height:44px;margin-left:-10px}.hfind{padding:0 8px 10px}.hsearch{flex:1 0 100%}.hsearch input{min-height:44px;font-size:16px}.hfind .chip{min-height:44px;display:inline-flex;align-items:center}
+.hbar{display:grid;grid-template-columns:minmax(0,1fr) 56px;gap:8px 12px;position:fixed;inset:auto 0 0;z-index:3;padding:0 max(12px,env(safe-area-inset-right)) max(12px,env(safe-area-inset-bottom)) max(12px,env(safe-area-inset-left))}.hbar::before{content:"";position:absolute;inset:-26px 0 0;z-index:-1;pointer-events:none;background:linear-gradient(transparent,var(--f-plate) 62px)}
+.hfilter,.hviews{background:var(--f-plate);box-shadow:0 1px 3px var(--f-shade),0 6px 20px var(--f-shade)}.hfilter{grid-column:1/-1;display:flex;align-items:center;justify-self:start;max-width:100%;min-width:0;overflow:hidden;border-radius:24px;user-select:none;-webkit-user-select:none}.hfilter>i{flex:none;width:1px;height:29px;background:var(--f-line)}.hfilter a{position:relative;display:flex;align-items:center;gap:6px;flex:none;min-height:48px;padding:0 9px 0 13px;font-size:14px;font-weight:500;color:var(--f-mid);text-decoration:none}.hfilter>a{padding:0 11px 0 19px}.hfilter .pick{color:var(--f-ink);font-weight:700}.hscroll .pick::before{left:3px}.hfilter .ell{max-width:142px}.hfilter .i{width:20px;height:20px}.hfilter b{color:var(--f-yout);font-variant-numeric:tabular-nums}.hfilter .z{color:var(--f-mute);font-weight:500}
+.hscroll{--l:0px;--r:0px;display:flex;flex:0 1 auto;min-width:0;padding-right:6px;overflow-x:auto;scroll-padding-inline:44px;scrollbar-width:none;mask-image:linear-gradient(90deg,transparent calc(var(--l)*.2),#000 var(--l),#000 calc(100% - var(--r)),transparent calc(100% - var(--r)*.2))}.hscroll::-webkit-scrollbar{display:none}.hbar.fl0 .hscroll{--l:44px}.hbar.fl1 .hscroll{--r:44px}
+.hviews{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;height:56px;padding:5px;border-radius:28px}.hviews a{position:relative;display:grid;place-items:center;border-radius:23px;color:var(--f-mid)}.hviews .on{background:var(--f-hi);color:var(--f-ink)}.hviews .i{width:24px;height:24px}.hviews .num{position:absolute;left:calc(50% + 8px);top:4px;min-width:17px;padding:0 4px;border-radius:8px;background:var(--f-tone);color:var(--f-ink);font-size:11px;line-height:16px;text-align:center}.hbar :focus-visible{outline-offset:-3px}.hb.round{width:54px;height:54px;padding:0;border-radius:50%;justify-self:center}.round .i{width:22px;height:22px}
+body:has(.hbar) :is(.toasts,#newdata){bottom:calc(142px + env(safe-area-inset-bottom))}
+.hcols{display:none}.hrow{grid-template-columns:16px 70px 46px minmax(26px,1fr) auto;grid-template-areas:"g t t t a" "g l w p a" "g m m m m";gap:3px 6px;min-height:84px;padding:7px 8px}.hrow.hon{grid-template-rows:none}
 .hgl{grid-area:g;align-self:start;margin-top:2px}.htc{grid-area:t;display:flex;align-items:baseline;gap:8px}.hst .htc{display:block}.hst .hsb{min-height:18px}.htt{flex:0 1 auto;max-width:100%;font-size:15.5px;line-height:20px;letter-spacing:-.01em}.hsb{flex:1 1 0;min-width:0;font-size:13px;line-height:18px}.hrow:is(.g-needs,.g-stuck):not(.hst) .hsb:not(:has(.hdl)),.hrow .hsb :is(.hbr,.hpl){display:none}.htc:has(.hdl){display:block}
```

5. Run the Verify command, then `node --test home/*.test.js`: no test fails (one is a known `todo`). Run `node home/layout-check.mjs --require` too: exit 0.

**Verify:** `node --test home/list.test.js`

## Task 6
**Home, Backlog and Done this week are the new lists, and the layout check knows them**

**Exists because:** until the app draws them, the new lists reach nobody. The layout check looks for the cards, so it changes in the same task; it also gets what no test sees today: two texts that overlap, a row under the phone's bars, a key that acts on the wrong row, a typed text that is lost.

**Model:** opus, because it changes the app's state, its races and its focus in one place, and a wrong order of two answers shows only in a browser

**Files:** `home/app.test.js`, `home/layout-check.mjs`, `GLOSSARY.md`, `home/AGENTS.md`, `home/README.md`, `home/app/logic.js`, `home/app/main.js`, `home/app/taps.js`, `home/app/views.js`

**Interfaces:** Takes from Task 5 `Lists` and its hooks, from Task 3 the place functions. Gives:
- `main.js` keeps `under` (the last list's address, also in `sessionStorage["forge.list"]`), `backlogs`, `open`, `places`, `counted` and `lost`.
- `Track` takes `back` (an address) in place of `repo`.
- `afterPost(result, route, moved, waits, under)` and `answered(result, { …, under })`: an answer never makes the form's repository the filter.
- `elsewhere`: all lists are one place. `homeKey`: `n` gives `{ act: "start" }`; with `inside` (the key was pressed in the open part of a row) Enter gives null.
- `home/app/taps.js`: `typedOf(root)` -> `{ note(field), draw(), forget(form) }`, what a person typed or picked in an open row.

**Enter acts only on the row a person opened.** A click that opens a row also selects it, and Enter inside an open part belongs to that part's own controls. j and k leave the open part.

**A typed text outlives its row: one map, not a hidden form.** A row that closes, moves to another group or is filtered away loses its form. To keep the form mounted and hidden does not work here: the grouping puts the row under another heading, and Preact makes a node anew when its parent changes; the Backlog and a track take the whole list away. So `typedOf` keeps each value by the form's name (the row's key, the action and the hidden fields, without `repo`) and the field's own. It is written on `input` and `change`, put back after each draw, and cleared when that form's POST ran. One mechanism holds every case.

It needs Chrome on the machine (`--require` fails without one), as CI has. The layout check:

| Assertion today | Now |
|---|---|
| a, b: no sideways scroll, nothing past the right edge | kept, for each list too |
| c: text 16 px from a phone's edge, and the chat's | kept |
| d: no empty gap in a card; a handoff label above or beside its value | changed: the same two on the open part of a row |
| e: a dialog fills a phone | kept (Start work and the confirm) |
| f: a fixed element is on the screen, 16 px from its edge | kept |
| g, h: Start work's list can be used, nothing lies over a control | kept |
| i: the Backlog list reaches the foot of its dialog | changed: the Backlog is no dialog. Each list scrolls inside the window, and its end is above the phone's bars |
| j, k: the Track page fits; the chat's pictures | kept |
| csp, "not drawn", script errors | kept, for each list too |
| the walk: row, track, tabs, Home in one document; Merge, Send back, Start | kept, with the new selectors |
| (new) m | a target of a list is 44 px high on a phone |
| (new) n | no two texts or controls of a row overlap, 360 to 1800 px in steps of 40 |
| (new) in the walk | the filter over the views, the grouping, the way back from a track, the theme switch, the wheel, the drag, "Needs you" stays in place |
| (new) o | the closed rows of a phone have one height |
| (new) p | each pull request has a link on its row, at each width of n |
| (new) in the walk | Enter after a row was opened while another was selected posts nothing; a typed text and a picked choice are there after the row was closed, grouped, filtered by repository and by Needs you, closed by another row, and left for the Backlog; the links to the other machines at 820 px |

**Steps, test first:**

1. Notes. Pattern: `main.js` as it is; every decision stays in `logic.js`. What to watch, each from a fault an earlier review found (`docs/learnings.md`, web-home-client-app-4): `#page` stays the same element; an answer older than the last one is dropped (`askedB` for the issues); the search box is `defaultValue`. A drag that ends outside the row has no click, so `drag` is cleared after `pointerup`. The old components stay until Task 7. In the layout check `overlaps` follows `check.mjs` of the mockup: what an ancestor clips is cut off before two boxes are compared, and a text never counts against itself (an ellipsis gives it two boxes).
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-6-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
```

```diff task-6-tests
diff --git a/home/app.test.js b/home/app.test.js
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -7,6 +7,6 @@
 import { ICONS } from "./app/icons.js";
-import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches, leftPlace, startLabel, doing, unanswered, dropped, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE } from "./app/logic.js";
+import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches, leftPlace, startLabel, doing, unanswered, dropped, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE, placeOf, rowsOf } from "./app/logic.js";
 import { confirmPage, CSS } from "./page.js";
-import { tapsOf } from "./app/taps.js";
-import { Home, Row, Lane, Ask, RepoMenu, Toasts, Confirm, Markdown, Icon, Backlog, Start, Track, Doc } from "./app/views.js";
+import { tapsOf, typedOf } from "./app/taps.js";
+import { Lists, Home, Row, Lane, Ask, RepoMenu, Toasts, Confirm, Markdown, Icon, Backlog, Start, Track, Doc } from "./app/views.js";
 import { Chat } from "./app/chat.js";
@@ -99,2 +99,6 @@
   assert.deepEqual(k("r", "a"), { act: "refresh" });
+  // Inside the open part of a row Enter is its own controls': the list does nothing, whichever row is selected. The other keys work there.
+  assert.deepEqual([k("Enter", "a", { inside: true }), k("Enter", "a")], [null, { act: "run" }]);
+  assert.ok(k("j", "a", { inside: true }).cur);
+  assert.deepEqual([k("n", "a"), homeKey("n", [], null), k("n", "a", { held: true })], [{ act: "start" }, { act: "start" }, {}]);
   assert.deepEqual(k("Escape", "a", { toast: true }), { act: "toast" });
@@ -231,5 +235,6 @@
 test("afterPost: what the app does with a POST's answer", () => {
-  const at = { page: "home", params: { repo: "/q" } }, toast = { tone: "done", title: "Done." }, home = { page: "home", params: { repo: "/r" } };
-  assert.deepEqual(afterPost({ ok: true, toast, location: "/?repo=/r" }, at), { toast, go: home, reload: true });
-  assert.deepEqual(afterPost({ ok: true, toast: null, location: "/" }, at), { go: at, reload: true });
+  const at = { page: "home", params: { repo: "/q" } }, toast = { tone: "done", title: "Done." }, home = { page: "done", params: { repo: "/z" } };
+  assert.deepEqual(afterPost({ ok: true, toast, location: "/?repo=/r" }, at), { toast, reload: true }); // a list stays as it is: the form's repository is no filter
+  assert.deepEqual(afterPost({ ok: true, toast: null, location: "/" }, { page: "backlog", params: {} }), { reload: true });
+  assert.deepEqual(afterPost({ ok: true, toast: null, location: "/?repo=/r" }, { page: "track", params: { repo: "/r", path: "/w" } }, false, false, home), { go: home, reload: true }); // any other page goes back to the last list
   assert.deepEqual(afterPost({ ok: true, toast: null, location: "/track?repo=%2Fr&path=%2Fw" }, at), { go: { page: "track", params: { repo: "/r", path: "/w" } }, reload: true });
@@ -251,5 +256,5 @@
 test("answered: what main.js does with a POST's answer, and what it leaves alone", () => {
-  const home = { page: "home", repo: "/r", path: undefined }, track = { page: "track", repo: "/r", path: "/w" }, route = { page: "home", params: { repo: "/r" } };
+  const home = { page: "home", repo: undefined, path: undefined }, track = { page: "track", repo: "/r", path: "/w" }, route = { page: "home", params: { repo: "/z" } }, onTrack = { page: "track", params: { repo: "/r", path: "/w" } }, under = { page: "home", params: { group: "status" } };
   const toast = { tone: "done", title: "Merged PR #7" }, ran = { ok: true, toast, location: "/" }, no = { ok: false, toast }, asks = { ok: false, confirm: { text: "Sure?" } }, own = { text: "Merge A?" }, other = { text: "Stop B?" };
-  const does = (result, more = {}) => answered(result, { at: home, now: home, openConfirm: null, own: null, route, ...more });
+  const does = (result, more = {}) => answered(result, { at: home, now: home, openConfirm: null, own: null, route, under, ...more });
   const none = { away: false, closes: false, unsent: false, stays: false, load: false };
@@ -258,5 +263,5 @@
   assert.deepEqual(does({ ...ran, location: "/track?repo=/r&path=/w" }), { ...none, toast, go: { page: "track", params: { repo: "/r", path: "/w" } }, load: true });
-  // Another page, repository or track alone is a new address.
-  for (const [now, location, go] of [[track, "/?repo=/r", { page: "home", params: { repo: "/r" } }], [home, "/?repo=/q", { page: "home", params: { repo: "/q" } }], [track, "/track?repo=/r&path=/v", { page: "track", params: { repo: "/r", path: "/v" } }]])
-    assert.deepEqual(does({ ...ran, location }, { at: now, now }).go, go, location);
+  // Another page or track alone is a new address. The repository of a form is no filter for a list.
+  for (const [now, on, location, go] of [[track, onTrack, "/?repo=/r", under], [home, route, "/?repo=/q", undefined], [track, onTrack, "/track?repo=/r&path=/v", { page: "track", params: { repo: "/r", path: "/v" } }]])
+    assert.deepEqual(does({ ...ran, location }, { at: now, now, route: on }).go, go, location);
   // The confirm: an answer opens one, its own answer closes it, and no other tap's answer touches it.
@@ -275,3 +280,4 @@
   assert.deepEqual(does(ran, { now: track }), { ...none, away: true, toast, load: true });
-  assert.deepEqual(does(ran, { now: { ...home, repo: "/q" } }), { ...none, away: true, toast });
+  assert.deepEqual(does(ran, { at: track, now: home }), { ...none, away: true, toast, load: true });
+  assert.deepEqual(does(ran, { at: track, now: { ...track, repo: "/q" } }), { ...none, away: true, toast });
   assert.deepEqual(does(no, { now: track }), { ...none, away: true, toast });
@@ -288,3 +294,3 @@
 test("main.js does what answered says, and decides nothing itself", () => {
-  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), call = "  const next = answered(result, { at, now: placeNow(), openConfirm: state.confirm, own: confirm, route: state.route, start, offScreen: start && !form.isConnected });\n", from = src.indexOf(call);
+  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), call = "  const next = answered(result, { at, now: placeNow(), openConfirm: state.confirm, own: confirm, route: state.route, under: listRoute(state.under), start, offScreen: start && !form.isConnected });\n", from = src.indexOf(call);
   assert.ok(from > src.indexOf("taps.end(tap);"));
@@ -296,2 +302,35 @@
 
+test("typedOf: what a person typed or picked in an open row is there again when the row is drawn anew, until its form's POST ran", () => {
+  const field = (name, type = "text", value = "") => ({ name, type, value, checked: false }), hidden = (fields) => Object.entries(fields).map(([name, value]) => ({ name, value }));
+  const form = (row, fields, inputs) => { const f = { closest: (s) => (s === "[data-row]" ? { dataset: { row } } : f), getAttribute: () => "/reply", querySelectorAll: (s) => (s === "input[type=hidden]" ? hidden(fields) : inputs) }; for (const i of inputs) i.closest = () => f; return f; };
+  const make = (row = "r1", repo = "/r", ask = "a1") => { const i = { a: field("q0", "radio", "0"), b: field("q0", "radio", "1"), text: field("text") }; return { ...i, form: form(row, { card: "c", repo, expectAsk: ask }, [i.a, i.b, i.text]) }; };
+  const root = { forms: [], querySelectorAll: () => root.forms }, typed = typedOf(root), one = make();
+  root.forms = [one.form];
+  one.text.value = "not on live data"; typed.note(one.text); one.b.checked = true; typed.note(one.b);
+  const again = make("r1", "/another"), other = make("r2"), next = make("r1", "/r", "a2"); // the repository a tap comes back to is not the form's name
+  root.forms = [again.form, other.form, next.form];
+  typed.draw();
+  assert.deepEqual([again, other, next].map((x) => [x.text.value, x.a.checked, x.b.checked]), [["not on live data", false, true], ["", false, false], ["", false, false]]); // another row and another question never inherit it
+  again.text.value = ""; typed.note(again.text); // emptied by the person: it stays empty
+  const third = make(); root.forms = [third.form]; typed.draw();
+  assert.deepEqual([third.text.value, third.b.checked], ["", true]);
+  typed.forget(third.form);
+  const last = make(); root.forms = [last.form]; typed.draw();
+  assert.deepEqual([last.text.value, last.b.checked], ["", false]);
+  typed.note({ closest: () => null }); // a field of no open row
+});
+
+test("main.js: a click that opens a row selects it, and the opened part takes the focus, never its text box", () => {
+  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
+  for (const line of ["mark(b.dataset.open, true);", 'inside: !!e.target.closest?.(".hopen")', 'root.querySelector(".hopen")?.focus({ preventScroll: true })', "useEffect(() => typed.draw());", "typed.forget(form);"]) assert.ok(src.includes(line), line);
+});
+
+test("main.js: Enter and o press what the row marks, n opens Start work, and the wheel is taken only when it scrolls the repositories", () => {
+  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
+  for (const line of ['if (r.act === "run") cur?.querySelector("[data-do]")?.click();', 'if (r.act === "open") cur?.querySelector("[data-out]")?.click();', 'if (r.act === "start") root.querySelector("a[data-start]")?.click();']) assert.ok(src.includes(line), line);
+  assert.match(src, /addEventListener\("wheel", onWheel, \{ passive: false \}\)/);
+  assert.ok(src.indexOf("room >= 1") < src.indexOf("e.preventDefault(); s.scrollLeft += by;"));
+  assert.match(src, /under: underOf\(here\(\), hrefOf\(listRoute\(read\(LIST\)\)\)\)/); // the way back from a track, also after a reload
+});
+
 test("leftPlace: another page or another repository is a move; the same place is not", () => {
@@ -309,7 +348,7 @@
 
-test("elsewhere: an address that names no repository is the one the server shows first; a tab and a dialog are the same place", () => {
+test("elsewhere: an address that names no repository is the one the server shows first; a tab, a dialog and every list are the same place", () => {
   const r = (url) => routeOf(url.replace("/track", TRACK_PATH)), is = (a, b, first) => elsewhere(r(a), r(b), first);
-  for (const [a, b] of [["/track?path=/w/a&tab=design", "/track?repo=/r&path=/w/a&tab=plan"], ["/", "/?repo=/r"], ["/?repo=/r", "/backlog?repo=/r"]]) { assert.equal(is(a, b, "/r"), false, a); assert.equal(is(b, a, "/r"), false, b); }
-  for (const [a, b] of [["/track?path=/w/a", "/track?repo=/q&path=/w/a"], ["/track?repo=/r&path=/w/a", "/track?repo=/r&path=/w/b"], ["/?repo=/r", "/track?repo=/r&path=/w/a"], ["/track?repo=/r", "/?repo=/r"], ["/", "/?repo=/q"]]) assert.equal(is(a, b, "/r"), true, a + " " + b);
-  assert.equal(is("/", "/?repo=/r", undefined), true); // not known yet
+  for (const [a, b] of [["/track?path=/w/a&tab=design", "/track?repo=/r&path=/w/a&tab=plan"], ["/", "/?repo=/r"], ["/?repo=/r", "/backlog?repo=/r"], ["/", "/?repo=/q"], ["/done?repo=/r", "/start?repo=/q"]]) { assert.equal(is(a, b, "/r"), false, a); assert.equal(is(b, a, "/r"), false, b); }
+  for (const [a, b] of [["/track?path=/w/a", "/track?repo=/q&path=/w/a"], ["/track?repo=/r&path=/w/a", "/track?repo=/r&path=/w/b"], ["/?repo=/r", "/track?repo=/r&path=/w/a"], ["/track?repo=/r", "/?repo=/r"]]) assert.equal(is(a, b, "/r"), true, a + " " + b);
+  assert.equal(is("/track?path=/w/a", "/track?repo=/r&path=/w/a", undefined), true); // not known yet
 });
@@ -359,3 +398,3 @@
   for (const c of CASES) {
-    const home = await homeData(c), list = all(html`<${Home} home=${home} /><${Toasts} list=${[]} /><${Confirm} confirm=${{ text: "", action: "/a", fields: {}, label: "" }} back="/" />`);
+    const home = await homeData(c), draw = (open = null) => all(html`<${Lists} at=${placeOf(routeOf("/"))} home=${home} open=${open} />`), shown = rowsOf(home, "home"), list = [...draw(), ...shown.flatMap((r) => draw(r.key)), ...all(html`<${Lists} at=${placeOf(routeOf("/done"))} home=${home} /><${Lists} at=${placeOf(routeOf("/backlog?repo=/r/forge"))} home=${home} />`), ...all(html`<${Toasts} list=${[]} /><${Confirm} confirm=${{ text: "", action: "/a", fields: {}, label: "" }} back="/" />`)];
     for (const n of list) {
@@ -365,4 +404,5 @@
     }
-    const rows = home.lanes.flatMap((l) => l.rows.map((r) => [r.key, l.key]));
-    assert.deepEqual(list.filter((n) => "data-row" in n.props).map((n) => [n.props["data-row"], n.props["data-lane"]]), rows);
+    const rows = (l) => l.map((r) => [r.key, r.lane].join(" ")).sort();
+    assert.deepEqual(draw().filter((n) => "data-row" in n.props).map((n) => [n.props["data-row"], n.props["data-lane"]].join(" ")).sort(), rows(shown));
+    assert.deepEqual(shown.length, home.lanes.filter((l) => ["needs", "flight"].includes(l.key)).flatMap((l) => l.rows).length); // no row of the server is lost
   }
@@ -688,3 +728,3 @@
 };
-const trackTree = (data, props = {}) => all(html`<${Track} data=${data} repo="/r/forge" retry="/again" ...${props} />`);
+const trackTree = (data, props = {}) => all(html`<${Track} data=${data} back="/done?group=status" retry="/again" ...${props} />`);
 const byClass = (list, c) => list.filter((n) => n.props.class === c);
@@ -696,3 +736,3 @@
   const list = trackTree(await trackData()), bar = one(list, "header", "bar"), main = one(list, "main", "track");
-  assert.deepEqual(under(bar).filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href]), [["← Home", "/?repo=%2Fr%2Fforge"]]);
+  assert.deepEqual(under(bar).filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href]), [["← Home", "/done?group=status"]]);
   assert.deepEqual([under(bar).find((n) => n.tag === "h1"), one(under(bar), "span", "sub")].map(txt), ["Feature x", "forge · feat/x"]);
@@ -837,3 +877,3 @@
   const loading = trackTree(null), failed = trackTree(null, { failed: true });
-  for (const l of [loading, failed]) { one(l, "main", "track"); assert.ok(l.some((n) => n.tag === "a" && n.props.href === "/?repo=%2Fr%2Fforge")); }
+  for (const l of [loading, failed]) { one(l, "main", "track"); assert.ok(l.some((n) => n.tag === "a" && n.props.href === "/done?group=status")); }
   assert.ok(loading.some((n) => n.kids.includes("Loading…")));
diff --git a/home/layout-check.mjs b/home/layout-check.mjs
--- a/home/layout-check.mjs
+++ b/home/layout-check.mjs
@@ -9,2 +9,3 @@
 import { fakeCore, fakeStream, seed } from "./fake.js";
+import { emptyData } from "./load.js";
 
@@ -20,3 +21,4 @@
 // The seed: Home with a Needs-you request, the Full access track /w/feat-x (pull request, tasks, agent, relay chat), and twelve backlog issues.
-// Not drawn: a Sandboxed run, a second repository (no repository menu), a draft row with a plan, a confirm page, the plan editor. The design editor needs a run that no longer owns the tree: its page sets the run to "reviewed" and back.
+// A second repository has one issue and no track; one merged change is Done this week.
+// Not drawn: a draft row with a plan, a confirm page, the plan editor. The design editor needs a run that no longer owns the tree: its page sets the run to "reviewed" and back.
 const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 };
@@ -42,2 +44,8 @@
   d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [ ] T1\n- [ ] T2\n- [ ] T3\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
+  files.runs.push({ card: "c5", backend: "files", state: "waiting", title: "Released", repo: "o/forge", clone: "/r/forge", branch: "feat/live", base: "main" });
+  files.requests.find((r) => r.id === "rel1").run_card = "c5"; // a run of its own: its row links to the release page, and c1's row has Merge
+  f.core.homeIssues = () => {}; // gh is a fake that fails: with its read Home could not tell what needs the person, and would say so
+  files.runs.find((r) => r.card === "c2").deliveries = [{ phase: "failed", reason: "Its session ended before the answer arrived" }];
+  files.runs.push({ card: "c6", backend: "files", kind: "full-access", state: "working", runState: "asking", actor: "human", reply: true, title: "Two questions", why: "Asks two things", repo: "o/forge", clone: "/r/forge", branch: "feat/two", base: "main", ask: { id: "a1", questions: [{ text: "Which one?", options: ["The first", "The second"] }, { text: "Why?", options: [] }] } });
+  files.runs.push({ card: "c7", backend: "files", kind: "sandboxed", lockedIn: true, state: "working", runState: "working", actor: "engine", step: "coder", title: "A Sandboxed run with no button", why: "Writing the guard", repo: "o/forge", clone: "/r/forge", branch: "feat/guard", base: "main", tasks: { done: 1, total: 4 } });
   const run = { card: "c9", backend: "files", kind: "full-access", state: "working", phase: "plan", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", tasks: { done: 0, total: 3 } };
@@ -48,5 +56,10 @@
     { backend: "files", card: "t_fence:activation", kind: "needs_input", text: "Merged. Run this:\n```sh\ngcloud run services update-traffic bot-service-api --region=us-west1 --to-revisions=bot-service-api-00042-abcdefghijklmnopqrstuvwxyz=100,--project=example-production\n```\nSteps: restart", title: "Make it live · fenced command (PR #737)", at: 0, run: "t_fence" }];
+  run.activity = { step: 300, end: Math.floor(Date.now() / 1000), tools: Array.from({ length: 24 }, (_, i) => (i > 3 ? i % 7 : 0)), failed: Array.from({ length: 24 }, (_, i) => +(i === 9)), waiting: Array.from({ length: 24 }, (_, i) => (i > 20 ? 300 : 0)), commits: Array.from({ length: 24 }, (_, i) => +(i === 9 || i === 15)) };
+  f.core.repos.push({ root: "/r/second-repository", on: null, error: null, data: { ...emptyData(), nwo: "o/second", repoUrl: "https://github.com/o/second", worktrees: [{ path: "/r/second-repository", branch: "main", main: true }] } });
+  f.store.set(f.core.issuesKey(null, "/r/second-repository"), { at: Date.now(), data: [issue(3, "An issue of the second repository", [])] });
+  d.worktrees.push({ path: "/w/done", branch: "feat/done", main: false }); d.docs["/w/done"] = { design: null, plan: null, designText: null };
+  d.prs.push({ id: "P13", number: 13, title: "A change that is merged", body: "", url: "https://github.com/o/forge/pull/13", isDraft: false, state: "MERGED", mergedAt: new Date().toISOString(), headRefName: "feat/done" });
   const labels = [["bug"], ["ui", "design"], ["bug", "ui", "paused"]];
   f.store.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: Array.from({ length: 12 }, (_, i) => issue(i + 1, i === 3 || i === 8 ? LONG : "Issue number " + (i + 1), labels[i % 3])) });
-  return { app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", watch: ({ onChange }) => { hooks.onChange = onChange; return { sync() {}, stop() {} }; }, every: () => 0, never() {}, pictures: async () => ({ dir }) }), run, slow, hooks, files }; // GET /events opens, and nothing changes while a page is drawn
+  return { app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", links: [{ name: "mini", url: "https://mini.example" }], watch: ({ onChange }) => { hooks.onChange = onChange; return { sync() {}, stop() {} }; }, every: () => 0, never() {}, pictures: async () => ({ dir }) }), run, slow, hooks, files }; // GET /events opens, and nothing changes while a page is drawn
 }
@@ -85,12 +98,9 @@
   }
-  for (const body of document.querySelectorAll(".wcard .wbody")) {
-    const top = body.closest(".wtop");
-    if (!top || getComputedStyle(top).flexDirection !== "column" || !visible(body)) continue;
-    const kids = [...body.children].filter(visible);
-    const gap = kids.length ? box(body).bottom - Math.max(...kids.map((k) => box(k).bottom)) : box(body).height;
-    if (gap > 2) out.push("d: empty gap of " + Math.round(gap) + " px in the card: " + name(body));
+  for (const part of document.querySelectorAll(".hopen")) { // the open part of a row reaches the foot of its row, and nothing in it is empty space
+    const kids = [...part.children].filter(visible), gap = box(part.closest("li")).bottom - Math.max(box(part).top, ...kids.map((k) => box(k).bottom));
+    if (!kids.length || gap > 30) out.push("d: empty gap of " + Math.round(gap) + " px in the open row: " + name(part));
   }
-  if (label.endsWith("home")) for (const dl of document.querySelectorAll(".wcard dl.hand")) { // a handoff label is above its value in a narrow card, beside it in a wide one
+  for (const dl of document.querySelectorAll(".hopen dl.hand")) { // a handoff label is above its value in a narrow list, beside it in a wide one
     const dt = dl.querySelector("dt"), dd = dt.nextElementSibling;
-    if (box(dl.closest(".wcard")).width <= 520) { if (box(dd).top < box(dt).bottom - 1) out.push("d: a handoff label not above its value: " + name(dl)); }
+    if (box(dl.closest(".hlist")).width <= 560) { if (box(dd).top < box(dt).bottom - 1) out.push("d: a handoff label not above its value: " + name(dl)); }
     else if (box(dd).left < box(dt).right || box(dd).left - box(dl).left >= 200) out.push("d: a handoff label not beside its value: " + name(dl));
@@ -102,5 +112,23 @@
   for (const e of document.body.querySelectorAll("*")) if (getComputedStyle(e).position === "fixed" && visible(e) && (box(e).left < 0 || box(e).right > cw || (width < 600 && !(box(e).left === 0 && box(e).right === cw) && (box(e).left < 15.5 || box(e).right > cw - 15.5)))) out.push("f: fixed element outside the screen or nearer than 16 px to its edge (" + Math.round(box(e).left) + " to " + Math.round(box(e).right) + " of " + cw + "): " + name(e));
-  if (label.endsWith("backlog")) { // at every size: the rows reach the foot of the dialog, so no part of it stays empty while more rows wait
-    const d = document.querySelector(".dlg"), list = document.querySelector("#bl"), foot = d && box(d).bottom - parseFloat(getComputedStyle(d).paddingBottom) - parseFloat(getComputedStyle(d).borderBottomWidth);
-    if (!list || Math.abs(box(list).bottom - foot) > 1) out.push("i: the Backlog list ends at " + (list ? Math.round(box(list).bottom) : "none") + ", not at the foot of its dialog (" + Math.round(foot) + "): #bl");
+  const list = document.querySelector(".hlist"), dialog = document.querySelector(".dlg");
+  if (list && !dialog) { // a list view: it scrolls inside the window, and at its end the floating bars of a phone cover nothing of it
+    if (de.scrollHeight > innerHeight + 0.5) out.push("i: the page scrolls, not the list (" + de.scrollHeight + " > " + innerHeight + "): html");
+    list.scrollTop = 1e6;
+    const last = Math.max(...[...list.children].filter(visible).map((e) => box(e).bottom)), bar = document.querySelector("#hbar"), top = visible(bar) ? box(bar).top : innerHeight;
+    if (last > top + 0.5) out.push("i: the list's end (" + Math.round(last) + ") is under the bars (" + Math.round(top) + "): .hlist");
+    if (visible(bar) !== width < 640) out.push("i: the phone's bars are " + (visible(bar) ? "" : "not ") + "drawn: #hbar");
+    const rows = [...document.querySelectorAll(".hrow:not(.hon):not(:has(.hdl))")].map((r) => Math.round(box(r).height)); // an answer that did not arrive has a line of its own
+    if (width < 640 && new Set(rows).size > 1) out.push("o: the rows of a phone are not of one height (" + rows.join(", ") + "): .hrow");
+    const more = [...document.querySelectorAll(".halso a")].some(visible);
+    if (!more) out.push("i: the links to the other machines are not drawn: .halso");
+    for (const t of document.querySelectorAll(".toasts")) t.remove(); // measured above
+    if (width < 600) for (const e of document.querySelectorAll(".hm :is(a[href],button,input)")) if (e.type !== "hidden" && visible(e)) { // m: 44 px high to a finger, with what its ::after adds
+      e.scrollIntoView({ block: "center", inline: "center" });
+      if (e.closest("dd, p")) continue; // a link inside a sentence
+      const b = box(e), x = (Math.max(b.left, 0) + Math.min(b.right, cw)) / 2, y = (b.top + b.bottom) / 2, mine = (dy) => { const hit = document.elementFromPoint(x, y + dy); return !!hit && (hit === e || e.contains(hit)); };
+      let up = 0, down = 0; while (up < 44 && mine(-up - 1)) up++; while (down < 44 && mine(down + 1)) down++;
+      if (!mine(0)) out.push("m: something is drawn over " + name(e) + " '" + e.textContent.trim().slice(0, 20) + "'");
+      else if (up + down + 1 < 43) out.push("m: a target of " + (up + down + 1) + " px, under 44: " + name(e) + " '" + e.textContent.trim().slice(0, 20) + "'");
+    }
+    list.scrollTop = 0; document.querySelector(".hscroll")?.scrollTo(0, 0);
   }
@@ -140,2 +168,20 @@
 
+// Runs in the page, at each width of the sweep: no two texts or controls of one line lie over each other, each pull request has a link, and no sideways scroll. What an ancestor clips is cut off first.
+function overlaps() {
+  const out = [], de = document.documentElement;
+  if (de.scrollWidth > de.clientWidth) out.push("a: page scrolls sideways (" + de.scrollWidth + " > " + de.clientWidth + "): html");
+  for (const r of document.querySelectorAll(".hrow")) if (r.querySelector(".k-pr[href]") && ![...r.querySelectorAll(".k-pr[href], .hpl")].some((a) => a.checkVisibility())) out.push("p: no link to the pull request is drawn: " + r.dataset.row);
+  for (const line of document.querySelectorAll(".hrow, .hrow2, .hgh, .hcols, .htop, .hstrip, .hnav, .hfilter > a, .hscroll > a")) {
+    if (!line.checkVisibility()) continue;
+    const boxes = [], walk = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
+    const cut = (r, from) => { let { left, right, top, bottom } = r; for (let a = from; a && a !== document.body; a = a.parentElement) { const s = getComputedStyle(a); if (s.overflowX !== "visible" || s.overflowY !== "visible") { const c = a.getBoundingClientRect(); left = Math.max(left, c.left); right = Math.min(right, c.right); top = Math.max(top, c.top); bottom = Math.min(bottom, c.bottom); } if (a === line) break; } return { left, right, top, bottom }; };
+    while (walk.nextNode()) { const n = walk.currentNode, e = n.parentElement; if (!n.textContent.trim() || !e.checkVisibility({ visibilityProperty: true }) || e.closest("button, .hb")) continue;
+      const r = document.createRange(); r.selectNodeContents(n); for (const q of r.getClientRects()) { const h = Math.max(0, (q.bottom - q.top - parseFloat(getComputedStyle(e).fontSize)) / 2); boxes.push({ ...cut({ left: q.left, right: q.right, top: q.top + h, bottom: q.bottom - h }, e), text: n.textContent.trim().slice(0, 30), n }); } }
+    for (const e of line.querySelectorAll(".hb, .hmore, .hph, .htr, .hgl, .i, .hsw, .hplus")) if (e.checkVisibility() && !line.matches(".hnav") && /* the narrow rail: a count sits on its icon's corner */ !e.parentElement.closest(".hb, .hmore, .hplus")) { const q = e.matches(".hmore") ? e.querySelector("svg").getBoundingClientRect() : e.getBoundingClientRect(); if (q.width) boxes.push({ ...cut(q, e), text: "." + [...e.classList].join("."), n: e }); }
+    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) { const a = boxes[i], b = boxes[j], w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
+      if (a.n !== b.n && w > 1 && h > 1 && a.right - a.left > 1 && b.right - b.left > 1) out.push("n: '" + a.text + "' lies over '" + b.text + "' (" + Math.round(w) + " x " + Math.round(h) + " px) in " + line.className.split(" ")[0]); }
+  }
+  return out;
+}
+
 // The message shown at once, on its way and refused: what app/chat.js draws.
@@ -145,3 +191,5 @@
 // Each page's selectors must be present once it has loaded: a 404, a load that timed out or a chat that never filled is "not drawn", not a pass.
-const PAGES = [["home", "/", [".wcard", ".wcard dl.hand", ".rq form[action='/answer']", "[data-row]"]], ["backlog", "/backlog?repo=/r/forge", [".dlg.wide", "#bl .row", ".wcard"]], ["start", "/start?repo=/r/forge", [".dlg", "form.start", ".wcard"]], ["track editor", "/track?repo=/r/forge&path=/w/feat-x&tab=design&edit=1", ["form.docedit .dbar"], "reviewed"],
+// The lists: Home both ways, a repository where nobody works, the Backlog of one repository and of all, and Done. "open" is Home with the row of a problem open.
+const LISTS = [["home", "/", [".hrow[data-row]", ".hrow form[action='/answer']", ".hidle"]], ["status", "/?group=status", [".hrow.hst", ".hgh .i"]], ["empty", "/?repo=/r/second-repository", ["[data-empty=idle]"]], ["backlog", "/backlog?repo=/r/forge", ["#bl .hrow2", ".hsearch"]], ["backlogs", "/backlog", ["#bl .hgh"]], ["done", "/done", [".hdn"]]];
+const PAGES = [...LISTS, ["open", "/", [".hopen dl.hand"]], ["start", "/start?repo=/r/forge", [".dlg", "form.start", ".hrow"]], ["track editor", "/track?repo=/r/forge&path=/w/feat-x&tab=design&edit=1", ["form.docedit .dbar"], "reviewed"],
   ...[["design", ".doc"], ["plan", ".tpane .row .ref"], ["pr", ".tpane .row .ref"], ["issues", ".tpane .row .ref"]].map(([tab, must]) => ["track " + tab, "/track?repo=/r/forge&path=/w/feat-x&tab=" + tab, [must]]), ["track chat", "/track?repo=/r/forge&path=/w/feat-x&tab=chat", [".chat .user", ".chat .asst p", ".chat .tools .t1", ".compose form[action='/chat/send']", ".user .pic img", ".asst .pic img"]],
@@ -182,2 +230,3 @@
         for (let i = 0; i < 200 && !events.some((e) => e.method === "Page.loadEventFired"); i++) await new Promise((r) => setTimeout(r, 50));
+        if (label === "open") { const more = "document.querySelector(" + JSON.stringify("[data-row*='t_live'] [data-open]") + ")"; await until("!!" + more); await run(more + "?.click()"); }
         const present = (sel) => "!!document.querySelector(" + JSON.stringify(sel) + ")";
@@ -185,3 +234,3 @@
         for (const sel of must) if (!(await run(present(sel)))) lines.push(width + " " + label + ": not drawn: " + sel);
-        if (label.endsWith("home")) await run("document.body.insertAdjacentHTML('beforeend'," + JSON.stringify(TOAST) + ")");
+        if (label === "home") await run("document.body.insertAdjacentHTML('beforeend'," + JSON.stringify(TOAST) + ")");
         if (label === "track chat") {
@@ -211,2 +260,11 @@
     }
+    // Every width between a small phone and a wide desktop: no text of a row over another.
+    for (const [label, path, [must]] of LISTS.filter(([l]) => l !== "empty")) {
+      await send("Page.navigate", { url: base + path });
+      await until("!!document.querySelector(" + JSON.stringify(must) + ")");
+      for (let width = 360; width <= 1800; width += 40) {
+        await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
+        for (const l of await run("(" + overlaps + ")()")) lines.push(width + " " + label + ": " + l);
+      }
+    }
     // No page load: from Home into a track, over its tabs and back, one document the whole way.
@@ -223,5 +281,15 @@
     };
-    await until("!!document.querySelector('.wcard')");
+    await until("!!document.querySelector('.hrow')");
     await run("window.__same = 1");
-    await step("the row", ["a.t[href^='/track']"], "!!document.querySelector('main.track')");
+    // Where the person is: the filter stays over the views, the grouping is in the address, and a track goes back to the list it was opened from.
+    const at = (search, more = "true") => "location.pathname + location.search === " + JSON.stringify(search) + " && " + more;
+    await step("the repository", [".hrail a.hnav", "forge"], at("/?repo=%2Fr%2Fforge", "document.title.endsWith('Home · forge')"));
+    await step("Backlog", [".hrail a.hnav", "Backlog"], at("/backlog?repo=%2Fr%2Fforge", "document.querySelectorAll('#bl li').length === 12"));
+    await step("Home from the rail", [".hrail a.hnav", "Home"], at("/?repo=%2Fr%2Fforge", "!!document.querySelector('.hrow')"));
+    await step("Status", [".hflip a.hfw", "Status"], at("/?repo=%2Fr%2Fforge&group=status", "!!document.querySelector('.hrow.hst')"));
+    await run("document.querySelector('.hrail button.hsw').click()");
+    const theme = await run("[document.documentElement.dataset.theme, localStorage.getItem('forge.theme'), getComputedStyle(document.body).colorScheme || getComputedStyle(document.documentElement).colorScheme].join()");
+    if (!/^(dark|light),\1/.test(theme)) lines.push("walk: the theme switch gave " + theme);
+    await run("localStorage.removeItem('forge.theme')");
+    await step("the row", ["a.htt[href^='/track']"], "!!document.querySelector('main.track')");
     await step("Plan", ["nav.tabs a", "Plan"], "!!document.querySelector('.tpane .row .ref')");
@@ -232,3 +300,52 @@
     if (!(await run("document.querySelector('#chat') === window.__chat"))) lines.push("walk: the chat was drawn again after a tab");
-    await step("← Home", ["header a.btn", "Home"], "!!document.querySelector('.wcard')");
+    await step("← Home", ["header a.btn", "Home"], at("/?repo=%2Fr%2Fforge&group=status", "!!document.querySelector('.hrow.hst')"));
+    // What a person types and picks in an open row outlives everything that draws the row anew, and Enter acts only on the row they opened.
+    await step("the logo of the rail", ["a.hlogo"], at("/"));
+    await run("(() => { const f = window.fetch; window.__posts = []; window.fetch = (u, o) => { if (o?.method === 'POST') __posts.push(u); return f(u, o); }; })()");
+    const press = async (key, text) => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key, code: key, windowsVirtualKeyCode: key === "Enter" ? 13 : key.toUpperCase().charCodeAt(0), ...(type === "keyDown" ? { ...(text ? { text } : {}) } : {}) }); };
+    const cur = "document.querySelector('.cur')?.dataset.row ?? ''", opener = "[data-row*='c6'] button[data-open]", opened = "!!document.querySelector(\"[data-row*='c6'] .hopen\")", idle = "document.activeElement === document.querySelector('.hopen')";
+    await press("Home");
+    for (let i = 0; i < 20 && !(await run("(" + cur + ").includes('c1')")); i++) { await press("j", "j"); await new Promise((r) => setTimeout(r, 30)); }
+    if (!(await run("(" + cur + ").includes('c1')"))) lines.push("walk: j does not reach the row of Merge: " + (await run(cur)));
+    await step("a row, while another is selected", [opener], opened + " && " + idle);
+    if (!(await run("(" + cur + ").includes('c6')"))) lines.push("walk: the row that a person opened is not the selected one");
+    await press("Enter", "\r"); await new Promise((r) => setTimeout(r, 300));
+    if (await run("__posts.length || !!document.querySelector('.dlg')")) lines.push("walk: Enter after a row was opened acted: " + (await run("__posts.join()")));
+    await press("j", "j");
+    if (!(await run("document.activeElement === document.body && !(" + cur + ").includes('c6')"))) lines.push("walk: j does not leave the open row");
+    await run("(() => { const p = document.querySelector('.hopen'); p.querySelector('input[type=radio][value=\"1\"]').click(); p.querySelector('[name=q1]').focus(); })()");
+    await send("Input.insertText", { text: "not on live data" });
+    await run("document.activeElement.blur()");
+    const kept = opened + " && document.querySelector('.hopen [name=q1]').value === 'not on live data' && document.querySelector('.hopen input[type=radio]:checked')?.value === '1'";
+    if (!(await run(kept))) lines.push("walk: a row does not take what is typed");
+    for (const [what, ...taps] of [
+      ["closed", [[opener], "!document.querySelector('.hopen')"], [[opener]]],
+      ["grouped by status and back", [[".hflip a.hfw", "Status"], at("/?group=status")], [[".hflip a.hfw", "Repo"]]],
+      ["filtered away by another repository", [[".hrail a.hnav", "second-repository"], at("/?repo=%2Fr%2Fsecond-repository")], [[".hrail a.hnav", "All repos"]]],
+      ["under Needs you", [[".hstrip a"], at("/?needs=1")], [[".hstrip a.hlink"]]],
+      ["closed by another row", [["[data-row*='c1'] .hmore"], "!!document.querySelector(\"[data-row*='c1'] .hopen\")"], [[opener]]],
+      ["left for the Backlog", [[".hrail a.hnav", "Backlog"], at("/backlog")], [[".hrail a.hnav", "Home"]]],
+    ]) for (const [sel, ready = kept] of taps) await step("typed text, " + what, sel, ready);
+    if (await run("__posts.length")) lines.push("walk: a look at the rows posted " + (await run("__posts.join()")));
+    await run("(() => { const f = document.querySelector('.hopen [name=q1]'); f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); })()");
+    await step("the row, closed again", [opener], "!document.querySelector('.hopen')");
+    // Between a phone and a desktop the rail has no room for the links to the other machines.
+    await send("Emulation.setDeviceMetricsOverride", { width: 820, height: 800, deviceScaleFactor: 1, mobile: false });
+    if (!(await run("[...document.querySelectorAll('.halso a')].some((a) => a.checkVisibility())"))) lines.push("walk: at 820 px no link to another machine is drawn");
+    // The phone's filter row with a mouse: the wheel and a drag scroll the repositories, a drag presses none, and Needs you stays where it is.
+    await send("Emulation.setDeviceMetricsOverride", { width: 400, height: 800, deviceScaleFactor: 1, mobile: false });
+    await step("the logo", ["a.hlogo2"], at("/"));
+    await run("document.querySelector('.hscroll').scrollLeft = 0");
+    const spot = await run("(() => { const b = document.querySelector('.hscroll').getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + 20, needs: document.querySelector('.hfilter > a').getBoundingClientRect().left }; })()"), mouse = (type, more) => send("Input.dispatchMouseEvent", { type, x: spot.x, y: spot.y, ...more }), left = () => run("document.querySelector('.hscroll').scrollLeft");
+    await mouse("mouseWheel", { deltaX: 0, deltaY: 60 });
+    await until("document.querySelector('.hscroll').scrollLeft > 20");
+    const wheeled = await left();
+    if (!(wheeled > 20)) lines.push("walk: the wheel does not scroll the repositories");
+    await mouse("mousePressed", { button: "left", buttons: 1, clickCount: 1 });
+    for (const dx of [10, 30, 60]) await mouse("mouseMoved", { x: spot.x + dx, button: "left", buttons: 1 });
+    await mouse("mouseReleased", { x: spot.x + 60, button: "left", clickCount: 1 });
+    if (!((await left()) < wheeled)) lines.push("walk: a drag does not scroll the repositories");
+    if (!(await run(at("/")))) lines.push("walk: a drag pressed a repository");
+    if ((await run("document.querySelector('.hfilter > a').getBoundingClientRect().left")) !== spot.needs) lines.push("walk: Needs you moved with the repositories");
+    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
     if ((await run("window.__same")) !== 1) lines.push("walk: the page loaded again");
@@ -236,3 +353,3 @@
     const said = (text) => "(() => { const b = document.querySelector('.dlg.small button.danger'); return b?.textContent === " + JSON.stringify(text) + " && b.disabled && b.classList.contains('going') && b.getAttribute('aria-busy') === 'true'; })()";
-    await step("Merge", [".rq form[action='/answer'] button", "Merge"], "!!document.querySelector('.dlg.small button.danger')");
+    await step("Merge", [".hrow form[action='/answer'] button", "Merge"], "!!document.querySelector('.dlg.small button.danger')");
     const now = await run("(() => { document.querySelector('.dlg.small button.danger').click(); return " + said("Merging…") + "; })()");
@@ -249,6 +366,7 @@
     // The same on a button in a row, with no confirm.
-    await step("Send back", [".rq form[action='/answer'] button", "Send back"], "[...document.querySelectorAll('[data-row] .going')].some((b) => b.textContent === 'Send back…')");
+    await step("the row of Merge", ["[data-row*='c1'] .hmore"], "!!document.querySelector('.hopen .rq')");
+    await step("Send back", [".hopen .rq form[action='/answer'] button", "Send back"], "[...document.querySelectorAll('[data-row] .going')].some((b) => b.textContent === 'Send back…')");
     seeded.slow.open?.();
     await until("!document.querySelector('.going')");
-    if (await run("[...document.querySelectorAll('.rq button')].some((b) => b.textContent.endsWith('…'))")) lines.push("walk: an answered Send back kept its doing word");
+    if (await run("[...document.querySelectorAll('.rq button')].some((b) => b.textContent === 'Send back…')")) lines.push("walk: an answered Send back kept its doing word");
     // Start work: the button and the line beside it both follow the step (syncStart writes that button's label on each draw). Last: the refresh after it empties the seed.
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-6-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | git apply
awk '/^```js (apply|task-6-code)$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | node --input-type=module
```

```diff task-6-code
diff --git a/GLOSSARY.md b/GLOSSARY.md
--- a/GLOSSARY.md
+++ b/GLOSSARY.md
@@ -189,3 +189,3 @@
 **Lane**:
-One group of work on Home: Needs you, In progress, Up next or Done this week.
+One group of rows in the data behind Home: Needs you, In progress, Up next or Done this week. Home's lists draw them by repository or by status.
 
diff --git a/home/README.md b/home/README.md
--- a/home/README.md
+++ b/home/README.md
@@ -37,7 +37,6 @@
 |---|---|
-| Needs you | Rows that wait for a person, such as a request, a blocked run or a design that is needed. |
-| In progress | Tracks and runs that are being worked on. |
-| Up next | Open issues assigned to the person, and the person's issues with the label `paused`. |
+| Home | Every track that is not finished, grouped by repository or by status: Needs you (Answer, Review, Merge, Release, Other), Stuck, Wrapping up, Working and Idle. Each row shows its phase, its plan, the last two hours of activity, its issue, where it runs, its pull request, and one button. |
 | Done this week | The person's pull requests, and runs, that were merged in the last 7 days. |
-| Backlog | The repository's open issues, with search and filters. It opens as a dialog over Home. |
+| Backlog | The open issues of one repository or of all, with search and filters. |
+| Repos | A filter for all three lists, in the rail or, on a phone, above the view bar. |
 | Start work | A dialog that starts an agent or a run from a draft, an issue or a brief. |
diff --git a/home/app/logic.js b/home/app/logic.js
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -41,7 +41,9 @@
 // Home's keys. rows: the rows drawn, top to bottom, as { key, lane }; cur: the selected row's key.
-// Gives { cur } for a move, { act } for an act ("run", "open", "refresh", "toast"), {} for a key that is taken and does nothing, null for a key that is not Home's.
-export function homeKey(key, rows, cur, { held = false, toast = false } = {}) {
+// Gives { cur } for a move, { act } for an act ("run", "open", "refresh", "start", "toast"), {} for a key that is taken and does nothing, null for a key that is not Home's.
+// inside: the key was pressed in the open part of a row, whose own controls take Enter: the selected row may be another one.
+export function homeKey(key, rows, cur, { held = false, toast = false, inside = false } = {}) {
   if (key === "Escape") return toast ? { act: "toast" } : null;
   if (key === "r") return held ? {} : { act: "refresh" };
-  if (!rows.length) return null;
+  if (key === "n") return held ? {} : { act: "start" };
+  if (!rows.length || (inside && key === "Enter")) return null;
   const i = Math.max(0, rows.findIndex((r) => r.key === cur)), to = (n) => ({ cur: rows[Math.max(0, Math.min(rows.length - 1, n))].key });
@@ -65,5 +67,5 @@
 
-// Two routes with other data under them: another repository, another track, or one of them is a Track page. A dialog over Home, or another tab of a track, is the same.
+// Two routes with other data under them: another track, or one of them is a Track page. The lists share one read of Home, whatever their filter, and Start is a dialog over them; another tab of a track is the same too.
 // first: the repository the server shows for an address that names none.
-export const elsewhere = (a, b, first) => { const place = ({ page, params }) => ({ page: page === "track", repo: params.repo ?? first, path: params.path }); return leftPlace(place(a), place(b)); };
+export const elsewhere = (a, b, first) => { const place = ({ page, params }) => (page === "track" ? { page: true, repo: params.repo ?? first, path: params.path } : { page: false }); return leftPlace(place(a), place(b)); };
 
@@ -148,4 +150,5 @@
 // What the app does after a POST's JSON answer: { toast?, confirm?, go?: a route, reload }. route: where the app is now, whose repository stays when the answer names none.
-// moved: the person went to another repository while the POST ran, so the answer only says what happened.
-export function afterPost({ ok, toast, confirm, location }, route, moved = false, waits = false) {
+// under: the last list. An answer that leads Home names the repository of the form, which is no filter: a person on a list stays there, any other page goes back to that list.
+// moved: the person went elsewhere while the POST ran, so the answer only says what happened.
+export function afterPost({ ok, toast, confirm, location }, route, moved = false, waits = false, under = listRoute()) {
   const out = { reload: false, ...(toast ? { toast } : {}) };
@@ -156,3 +159,3 @@
   const to = location ? routeOf(location) : null, repo = route?.params.repo;
-  if (to) out.go = { ...to, params: { ...(repo ? { repo } : {}), ...to.params } };
+  if (to && isList(to.page)) { if (!isList(route.page)) out.go = under; } else if (to) out.go = { ...to, params: { ...(repo ? { repo } : {}), ...to.params } };
   return out;
@@ -165,4 +168,4 @@
 // unsent, the text of a Start is kept for the next time it opens; stays, the Start form stays and says why.
-export function answered(result, { at, now, openConfirm, own, route, start = false, offScreen = false }) {
-  const gone = offScreen || leftPlace(at, now), waits = !gone && confirmWaits(result, openConfirm, own), away = gone || waits, { go, reload, ...next } = afterPost(result, route, away, waits);
+export function answered(result, { at, now, openConfirm, own, route, under, start = false, offScreen = false }) {
+  const gone = offScreen || leftPlace(at, now), waits = !gone && confirmWaits(result, openConfirm, own), away = gone || waits, { go, reload, ...next } = afterPost(result, route, away, waits, under);
   return { ...next, away, closes: !next.confirm && !!own && openConfirm === own, unsent: start && away && !result.ok, stays: start && !away && !result.ok,
@@ -170,3 +173,3 @@
     ...(go && leftPlace(now, { page: go.page, repo: go.params.repo ?? now.repo, path: go.params.path }) ? { go } : {}),
-    load: reload || (away && !!result.ok && now.repo === at.repo) }; // elsewhere on the same repository: Home's data is still new
+    load: reload || (away && !!result.ok && (!at.repo || !now.repo || now.repo === at.repo)) }; // elsewhere on the same repository, or on a list, which has every repository's rows: its data is new
 }
diff --git a/home/app/main.js b/home/app/main.js
--- a/home/app/main.js
+++ b/home/app/main.js
@@ -2,8 +2,12 @@
 import { html, render, useState, useEffect } from "../vendor/htm-preact.mjs";
-import { routeOf, hrefOf, homeAsk, homeKey, busy, answered, docTooBig, afterSave, docKeep, matches, leftPlace, startLabel, dropped, elsewhere, unanswered, UNREACHED } from "./logic.js";
-import { Home, Toasts, Confirm, Backlog, Start, Track } from "./views.js";
-import { tapsOf } from "./taps.js";
+import { routeOf, hrefOf, homeAsk, homeKey, busy, answered, docTooBig, afterSave, docKeep, matches, leftPlace, startLabel, dropped, elsewhere, unanswered, UNREACHED, isList, placeOf, listRoute, underOf, filterOf, talliesOf, themeOf, titleOf as listTitle } from "./logic.js";
+import { Lists, Toasts, Confirm, Start, Track } from "./views.js";
+import { tapsOf, typedOf, fieldsOf } from "./taps.js";
 
 const root = document.getElementById("app");
-const CUR = "forge.cur", TOASTS = "forge.toasts"; // TOASTS is sessionStorage: a sticky toast survives a load until it is closed
+const CUR = "forge.cur", LIST = "forge.list", TOASTS = "forge.toasts"; // sessionStorage: the selected row, the address of the last list, and the sticky toasts, which survive a load until they are closed
+const THEME = "forge.theme"; // localStorage: the theme the person picked. theme.js sets it before the first paint
+const systemDark = matchMedia("(prefers-color-scheme:dark)");
+const themeNow = () => { try { return themeOf(localStorage.getItem(THEME), systemDark.matches); } catch { return themeOf(null, systemDark.matches); } };
+const setTheme = (theme) => { document.documentElement.dataset.theme = theme; try { localStorage.setItem(THEME, theme); } catch { /* storage refused: it lasts until the next load */ } update({}); };
 const JSON_HEAD = { accept: "application/json" };
@@ -16,12 +20,13 @@
 const formOf = ({ params: { repo, draft, issue } }) => JSON.stringify([repo, draft, issue]);
-// home: the last data drawn. homeTitle: Home's own title. track: the open track's data (null: loading). pending: newer data of the page on screen (Home or the track), held while a person types. backlog, start: that dialog's data (null: loading); dlgFailed: its last fetch, or the track's, failed.
+// home: the last data drawn. counted: the last one whose Needs-you count was known, for the title. lost: the last read of Home failed. under: the address of the last list, which a dialog lies over and a track goes back to. backlogs: root -> GET /api/backlog's data or "failed". open: the key of the row whose open part is drawn. places: GET /api/start's, read only while the default place is down. track: the open track's data (null: loading). pending: newer data of the page on screen (Home or the track), held while a person types. start: the dialog's data (null: loading); dlgFailed: its last fetch, or the track's, failed.
 // unsent: { form, params }: a Start the server refused after the person had left it; the same form opens with it once.
 // said: the line beside the Start button. The listeners read state; draw is App's setter.
-let state = { route: here(), home: null, homeTitle: "Home", track: null, pending: null, backlog: null, start: null, dlgFailed: false, said: null, unsent: null, confirm: null, toasts: storedToasts() }, draw = () => {};
+let state = { route: here(), home: null, counted: null, lost: false, under: underOf(here(), hrefOf(listRoute(read(LIST)))), backlogs: {}, open: null, places: null, track: null, pending: null, start: null, dlgFailed: false, said: null, unsent: null, confirm: null, toasts: storedToasts() }, draw = () => {};
 const unsentOf = (route) => (state.unsent?.form === formOf(route) ? state.unsent.params : {});
 // The tab's title is the title of the page on screen.
-const titleOf = ({ route, homeTitle, track, backlog, start }) => {
+const titleOf = ({ route, home, counted, track, start }) => {
   if (route.page === "track") return track?.title ?? "Track";
-  const name = { backlog: backlog?.here.name, start: start?.repo?.name }[route.page];
-  return route.page === "home" ? homeTitle : { backlog: "Backlog", start: "Start work" }[route.page] + (name ? " · " + name : "");
+  if (route.page === "start") return "Start work" + (start?.repo ? " · " + start.repo.name : "");
+  const at = placeOf(route);
+  return listTitle(at, home, counted ? talliesOf(counted, filterOf(at, counted)).needs : 0);
 };
@@ -29,2 +34,3 @@
   state = { ...state, ...patch };
+  if (patch.route && isList(state.route.page)) store(LIST, state.under = underOf(state.route, state.under));
   document.title = titleOf(state);
@@ -47,6 +53,6 @@
 const left = new WeakMap();
-// menus: which open menus count. New data waits for a Reply and an agent menu; for the keys, any open menu has the keyboard.
-// A field inside a dialog holds Home's data back no more: Home is inert behind it. On a Track page only the rail's fields count: new data never draws the chat box or the editor again.
+// menus: which open menus count. New data waits for an agent menu, on a track also for a Reply (in an open row the Reply box is always there: only its text and its focus count); for the keys, any open menu has the keyboard.
+// A field inside a dialog holds Home's data back no more (Home is inert behind it), and the Backlog's search box never did. On a Track page only the rail's fields count: new data never draws the chat box or the editor again.
 const isBusy = (menus) => busy({
-  fields: [...root.querySelectorAll(onTrack() ? "aside.rail :is(input, textarea)" : "input, textarea")].filter((f) => !f.closest(".dlg")).map((f) => ({ type: f.type, value: f.value, hidden: f.hasAttribute("hidden"), focused: f === document.activeElement, left: left.get(f) })),
+  fields: [...root.querySelectorAll(onTrack() ? "aside.rail :is(input, textarea)" : "input, textarea")].filter((f) => !f.closest(".dlg, .hsearch")).map((f) => ({ type: f.type, value: f.value, hidden: f.hasAttribute("hidden"), focused: f === document.activeElement, left: left.get(f) })),
   openMenus: root.querySelectorAll(menus).length,
@@ -58,3 +64,3 @@
 const isElsewhere = (route) => elsewhere(route, state.route, first);
-const placeNow = () => ({ page: state.route.page, repo: repoNow(), path: state.route.params.path });
+const placeNow = () => ({ page: state.route.page, repo: isList(state.route.page) ? undefined : repoNow(), path: state.route.params.path }); // a list's filter is no place: the data under it is the same
 const load = (auto = false) => (onTrack() ? loadTrack(auto) : loadHome(auto));
@@ -68,3 +74,3 @@
   } catch {
-    if (n > applied && !isElsewhere(at)) { failed = true; say({ tone: "stop", title: UNREACHED }); }
+    if (n > applied && !isElsewhere(at)) { failed = true; update({ lost: true }); say({ tone: "stop", title: UNREACHED }); }
     return;
@@ -75,6 +81,6 @@
   if (!repo) first = home.here?.root;
-  const same = state.home && state.home.here?.root === home.here?.root;
-  if (home.countKnown || !same) update({ homeTitle: home.title }); // also while a field holds the data back; an unknown count keeps the last title of the same repository
-  const held = same && isBusy("details.reply[open], details.menu.pick[open]");
-  update(held ? { pending: home, home: { ...state.home, codeChanged: home.codeChanged } } : { home, pending: null });
+  const was = state.home?.repos.map((r) => r.root).join("\n"), held = state.home && isBusy("details.menu.pick[open]");
+  update({ lost: false, ...(home.countKnown ? { counted: home } : {}), ...(held ? { pending: home, home: { ...state.home, codeChanged: home.codeChanged } } : { home, pending: null }) }); // counted: also while a field holds the data back; an unknown count keeps the last one
+  if (!auto || state.route.page === "backlog" || was !== home.repos.map((r) => r.root).join("\n")) loadBacklogs();
+  if (home.up) { if (state.places) update({ places: null }); } else if (!state.places && home.repos.length) loadPlaces(home.repos[0].root);
   if ((gone || addr) && !auto) { // its toast shows once, and the address asks no more
@@ -86,2 +92,17 @@
 
+// The issues of each repository Home knows, for the Backlog and its count. One that did not answer keeps what it had.
+let askedB = 0;
+const findOf = ({ page, params: { q, by, label } }) => (page === "backlog" ? Object.fromEntries(Object.entries({ q, by, label }).filter(([, v]) => v !== undefined)) : {});
+const loadBacklogs = async () => {
+  const n = ++askedB, find = findOf(listRoute(state.under)), got = await Promise.all((state.home?.repos ?? []).map(async ({ root }) => {
+    try {
+      const r = await fetch("/api/backlog?" + new URLSearchParams(Object.entries({ repo: root, ...find }).flatMap(([k, v]) => [v].flat().map((x) => [k, x]))), { headers: JSON_HEAD });
+      if (r.status === 200) return [root, await r.json()];
+    } catch { /* said on the page */ }
+    return [root, state.backlogs[root] ?? "failed"];
+  }));
+  if (n === askedB) update({ backlogs: Object.fromEntries(got) });
+};
+const loadPlaces = async (repo) => { try { const r = await fetch("/api/start?" + new URLSearchParams({ repo }), { headers: JSON_HEAD }); if (r.status === 200) update({ places: (await r.json()).places }); } catch { /* the next read of Home asks again */ } };
+
 // An answer for a tab the person has left is dropped too: each tap on a tab is a route of its own.
@@ -110,3 +131,3 @@
   if (r.status === 404) { // the track is gone: Home says so
-    const to = routeOf(data.location);
+    const { gone, auto: addr } = routeOf(data.location).params, list = listRoute(state.under), to = { ...list, params: { ...list.params, gone, auto: addr } };
     history.replaceState(null, "", hrefOf(to));
@@ -122,6 +143,6 @@
 let askedD = 0;
-// What the dialog's address names is not there (404: the repository, 410: only the draft): say so and go to Home.
-const notThere = (status, data) => {
+// What the dialog's address names is not there (404: the repository, 410: only the draft): say so and go to the list.
+const notThere = (data) => {
   say({ tone: "stop", title: data.error ?? "That failed." });
-  const { repo } = state.route.params, to = { page: "home", params: status === 410 && repo !== undefined ? { repo } : {} };
+  const to = listRoute(state.under);
   history.replaceState(null, "", hrefOf(to));
@@ -163,3 +184,3 @@
   if (n !== askedD) return;
-  if (r.status !== 200) return drawn ? update({ said: { text: after || data.error, bad: true }, dlgFailed: false }) : notThere(r.status, data); // a form on screen is never taken away with its text
+  if (r.status !== 200) return drawn ? update({ said: { text: after || data.error, bad: true }, dlgFailed: false }) : notThere(data); // a form on screen is never taken away with its text
   const on = drawn ? picksNow(form) : {}, picked = on.issue, row = state.start?.issues?.find((i) => String(i.number) === picked);
@@ -183,3 +204,3 @@
 const filterBacklog = () => {
-  const box = root.querySelector(".bsearch [name=q]"), list = root.querySelector("#bl");
+  const box = root.querySelector(".hsearch [name=q]"), list = root.querySelector("#bl");
   if (!box || !list) return;
@@ -187,4 +208,3 @@
   for (const row of list.querySelectorAll("[data-text]")) { row.hidden = !matches(row.dataset.text, box.value); if (!row.hidden) left++; }
-  const invite = list.querySelector(".invite");
-  if (invite) invite.hidden = left > 0;
+  list.querySelector("#nomatch").hidden = left > 0 || !box.value;
 };
@@ -193,4 +213,4 @@
 const closeConfirm = () => { if (state.confirm !== running) update({ confirm: null }); };
-const dialogOn = ({ confirm, route }) => !!confirm || route.page === "backlog" || route.page === "start";
-// ✕, the shade and Escape: a confirm closes, else the Backlog or Start goes back to the Home route of its own repository address.
+const dialogOn = ({ confirm, route }) => !!confirm || route.page === "start";
+// ✕, the shade and Escape: a confirm closes, else Start goes back to the list under it.
 const closeDialog = () => {
@@ -198,3 +218,3 @@
   if (!dialogOn(state) || (starting && starting === startForm())) return;
-  const { repo } = state.route.params, to = { page: "home", params: repo === undefined ? {} : { repo } };
+  const to = listRoute(state.under);
   history.pushState(null, "", hrefOf(to));
@@ -207,14 +227,10 @@
   if (moved) { closeGone?.(); closeGone = null; }
-  if (page === "backlog") {
-    const repo = route.params.repo ?? first, drawn = state.backlog?.here.root;
-    if (drawn && repo !== undefined && repo !== drawn) update({ backlog: null, dlgFailed: false }); // another repository's rows (and Start links) are never drawn: Loading, or the failure
-  }
   const dialogStays = page === prev.page && (page !== "start" || formOf(route) === formOf(prev));
-  if (dialogStays && (route.params.q ?? "") !== (prev.params.q ?? "")) { const box = root.querySelector(".dlg [name=q]"); if (box) box.value = route.params.q ?? ""; } // another search: the box says it; typing after this stays
-  if (!dialogStays) { askedD++; update({ route, backlog: page === "backlog" ? state.backlog : null, start: null, dlgFailed: false, said: null, ...(prev.page === "start" && state.unsent?.form === formOf(prev) ? { unsent: null } : {}) }); } // the other dialog, or the other form, is closed: no answer for it is drawn
+  if (dialogStays && (route.params.q ?? "") !== (prev.params.q ?? "")) { const box = root.querySelector(page === "start" ? ".dlg [name=q]" : ".hsearch [name=q]"); if (box) box.value = route.params.q ?? ""; } // another search: the box says it; typing after this stays
+  if (!dialogStays) { askedD++; update({ route, start: null, dlgFailed: false, said: null, ...(prev.page === "start" && state.unsent?.form === formOf(prev) ? { unsent: null } : {}) }); } // the dialog, or the other form, is closed: no answer for it is drawn
   if (moved) update({ route, confirm: null, pending: null, track: null, dlgFailed: false }); else { update({ route, ...(page === "track" ? { pending: null } : {}) }); closeConfirm(); } // a track's held data is the tab's it was read for: the load below brings this tab's, and the rail's
   if (moved || failed || page === "track") load(); // failed: the same repository again is a retry. track: another tab, or the same one again
-  loadDialog();
+  else if (page === "backlog" && !(prev.page === page && hrefOf({ page, params: findOf(prev) }) === hrefOf({ page, params: findOf(route) }))) loadBacklogs(); // opened, or another search
+  if (page === "start") loadStart();
 };
-const loadDialog = () => ({ backlog: loadBacklog, start: () => loadStart() })[state.route.page]?.();
 const go = (route) => {
@@ -264,3 +280,3 @@
 const taps = tapsOf(root); // the pressed buttons whose POST is on its way
-const fieldsOf = (el) => [...el.querySelectorAll("input:not([type=hidden]), textarea")];
+const typed = typedOf(root); // what a person typed or picked in an open row
 const onSubmit = async (e) => {
@@ -268,3 +284,3 @@
   if (e.target.matches(".docedit")) return saveDoc(e);
-  if (e.target.matches(".bsearch")) { e.preventDefault(); return go(routeOf("/backlog?" + new URLSearchParams(new FormData(e.target)))); } // Enter in the search box: a new route
+  if (e.target.matches(".hsearch")) { e.preventDefault(); return go(routeOf("/backlog?" + new URLSearchParams([...new FormData(e.target)].filter(([, v]) => v)))); } // Enter in the search box: a new route
   if (e.target.id === "sf") { // Start's search: the same form, so the address changes in place and Back does not walk through searches
@@ -278,5 +294,5 @@
   if (by?.name) body.append(by.name, by.value);
-  const at = placeNow(), from = at.repo, confirm = form.closest(".dlg") ? state.confirm : null, request = confirm ? confirm.request : form.closest(".rq");
+  const at = placeNow(), from = at.repo ?? state.home?.here?.root, confirm = form.closest(".dlg") ? state.confirm : null, request = confirm ? confirm.request : form.closest(".rq");
   if (!body.has("repo") || action === "/refresh") body.set("repo", from ?? ""); // Refresh is for the address's repository, also when its data did not load
-  const sent = fieldsOf(form).map((f) => [f, f.value, f.checked]), tap = crypto.randomUUID();
+  const sent = fieldsOf(form).map((f) => [f, f.value, f.checked]), rowKey = (request ?? form).closest("[data-row]")?.dataset.row, tap = crypto.randomUUID();
   taps.begin(tap, form, by); // the look of the tap, before anything is awaited; every button of the form is off
@@ -292,2 +308,4 @@
     for (const [f] of sent) if (!kept.includes(f)) { if (["radio", "checkbox"].includes(f.type)) f.checked = f.defaultChecked; else f.value = f.defaultValue; }
+    typed.forget(form);
+    if (kept.length) typed.note(kept[0]);
     if (!kept.length) {
@@ -296,2 +314,3 @@
       if (reply) reply.open = false;
+      if (rowKey && rowKey === state.open) update({ open: null }); // answered: the row closes, and no other one that was opened since
     }
@@ -299,3 +318,3 @@
   }
-  const next = answered(result, { at, now: placeNow(), openConfirm: state.confirm, own: confirm, route: state.route, start, offScreen: start && !form.isConnected });
+  const next = answered(result, { at, now: placeNow(), openConfirm: state.confirm, own: confirm, route: state.route, under: listRoute(state.under), start, offScreen: start && !form.isConnected });
   if (next.unsent) update({ unsent: { form: startOf, params: Object.fromEntries(body) } });
@@ -322,2 +341,5 @@
   if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
+  const b = e.target.closest("button[data-open], button[data-theme-to]");
+  if (b?.dataset.themeTo) return setTheme(b.dataset.themeTo);
+  if (b?.dataset.open) { mark(b.dataset.open, true); return update({ open: state.open === b.dataset.open ? null : b.dataset.open }); } // the row a person opens is the selected one: Enter never acts on another
   const a = e.target.closest("a");
@@ -335,3 +357,3 @@
 // Home's keys. The selection is the row's key in sessionStorage, so a load and new data keep it.
-const rowEls = () => [...root.querySelectorAll("[data-row]")].filter((e) => !e.closest("details:not([open])")); // a row in the closed Done fold is not walked
+const rowEls = () => [...root.querySelectorAll("[data-row]")].filter((e) => !e.hidden); // a row that the search box hides is not walked
 const mark = (key, moved = false) => { // moved: the person moved the selection; only then is it stored and scrolled to, so data that drops the row for a moment does not forget it
@@ -348,12 +370,14 @@
   if (dialogOn(state)) { if (e.key === "Escape") { e.preventDefault(); dismiss(); } return; }
-  if (state.route.page !== "home") return;
-  if (isBusy("details.reply[open], details.menu[open]")) return;
-  if (e.key !== "Escape" && e.target.closest?.("a, button, summary, select, [contenteditable]")) return; // a control that has the focus keeps its own Enter and its own keys
+  if (!isList(state.route.page)) return;
+  if (isBusy("details.menu[open]")) return;
+  if (e.key !== "Escape" && e.target.closest?.("summary, select, [contenteditable]")) return; // a control that has the focus keeps its own keys
+  if (["Enter", " "].includes(e.key) && e.target.closest?.("a, button")) return; // and a link or a button its own Enter
   const cur = root.querySelector(".cur"), toast = state.toasts.at(-1);
-  const r = homeKey(e.key, rowEls().map((x) => ({ key: x.dataset.row, lane: x.dataset.lane })), cur?.dataset.row ?? null, { held: e.repeat, toast: !!toast });
+  const r = homeKey(e.key, rowEls().map((x) => ({ key: x.dataset.row, lane: x.dataset.lane })), cur?.dataset.row ?? null, { held: e.repeat, toast: !!toast, inside: !!e.target.closest?.(".hopen") });
   if (!r) return;
   e.preventDefault();
-  if (r.cur) mark(r.cur, true);
-  if (r.act === "run") cur?.querySelector(".acts form:not([action='/archive']):not([action='/retry']) > button:not(.nokey), .acts > a.btn:not(.icon)")?.click();
-  if (r.act === "open") cur?.querySelector(".acts a.icon[target=_blank]")?.click();
+  if (r.cur) { if (document.activeElement?.closest(".hopen")) document.activeElement.blur(); mark(r.cur, true); } // the keys leave the open part
+  if (r.act === "run") cur?.querySelector("[data-do]")?.click();
+  if (r.act === "open") cur?.querySelector("[data-out]")?.click();
+  if (r.act === "start") root.querySelector("a[data-start]")?.click();
   if (r.act === "refresh") root.querySelector("form[action='/refresh'] button")?.click();
@@ -380,5 +404,32 @@
 
+// The phone's filter row, for a mouse in a narrow window too: the wheel and a drag scroll the repositories, an edge fades only while it hides some, and a repository that is picked or reached by Tab comes into view.
+const scroller = () => root.querySelector(".hscroll");
+let picked = null, drag = null;
+const edges = () => {
+  const s = scroller(), bar = root.querySelector("#hbar"), me = s?.querySelector(".pick");
+  if (!s?.clientWidth) return;
+  if (me && picked !== me.getAttribute("href")) { picked = me.getAttribute("href"); const a = me.getBoundingClientRect(), b = s.getBoundingClientRect(); if (a.left < b.left || a.right > b.right - 44) me.scrollIntoView({ inline: "start", block: "nearest" }); }
+  bar.classList.toggle("fl0", s.scrollLeft > 2);
+  bar.classList.toggle("fl1", s.scrollLeft + s.clientWidth < s.scrollWidth - 2);
+};
+const onWheel = (e) => {
+  const s = scroller();
+  if (!s || !e.target.closest(".hfilter") || e.deltaX || e.ctrlKey) return;
+  const by = e.deltaY * (e.deltaMode ? 16 : 1), room = by > 0 ? s.scrollWidth - s.clientWidth - s.scrollLeft : s.scrollLeft;
+  if (room >= 1) { e.preventDefault(); s.scrollLeft += by; }
+};
+const watchBar = () => {
+  root.addEventListener("wheel", onWheel, { passive: false });
+  root.addEventListener("scroll", edges, true);
+  addEventListener("resize", edges);
+  root.addEventListener("pointerdown", (e) => { const s = e.target.closest(".hscroll"); drag = s && e.pointerType === "mouse" && !e.button ? { x: e.clientX, from: s.scrollLeft, on: false } : null; });
+  addEventListener("pointermove", (e) => { const s = scroller(); if (!drag || !e.buttons || !s) return; drag.on ||= Math.abs(e.clientX - drag.x) > 5; if (drag.on) s.scrollLeft = drag.from - (e.clientX - drag.x); });
+  addEventListener("click", (e) => { if (drag?.on) { e.preventDefault(); e.stopPropagation(); } }, true); // the end of a drag is no tap
+  for (const type of ["pointerup", "pointercancel"]) addEventListener(type, () => setTimeout(() => { drag = null; })); // after its click, which a drag that ends elsewhere does not have
+  root.addEventListener("focusin", (e) => { if (e.target.matches(".hscroll a:focus-visible")) e.target.scrollIntoView({ inline: "nearest", block: "nearest" }); });
+};
+
 let chatOpen = null; // "<track>|<chat id>" of the chat whose tab was shown
 function App() {
-  const [{ route, home, track, pending, backlog, start, dlgFailed, said, confirm, toasts }, set] = useState(state);
+  const [{ route, home, under, backlogs, lost, open, places, track, pending, start, dlgFailed, said, confirm, toasts }, set] = useState(state);
   const stream = streamOf({ route, home, track });
@@ -394,4 +445,6 @@
     addEventListener("popstate", () => { const to = here(); if (to) show(to); else location.reload(); });
-    root.addEventListener("input", (e) => { if (e.target.matches(".bsearch [name=q]")) filterBacklog(); });
-    root.addEventListener("change", syncStart);
+    root.addEventListener("input", (e) => { typed.note(e.target); if (e.target.matches(".hsearch [name=q]")) filterBacklog(); });
+    watchBar();
+    systemDark.addEventListener("change", () => update({}));
+    root.addEventListener("change", (e) => { typed.note(e.target); syncStart(); });
     setInterval(() => {
@@ -399,2 +452,3 @@
       if (live?.readyState === EventSource.CLOSED) follow(streamOf(state)); // one bad answer closes it for good
+      if (!onTrack()) loadBacklogs();
     }, 60000);
@@ -402,3 +456,3 @@
     load();
-    loadDialog();
+    if (state.route.page === "start") loadStart();
   }, []);
@@ -407,5 +461,11 @@
   useEffect(() => { if (home) mark(read(CUR)); }); // each draw can bring, drop or repaint the row
-  useEffect(() => { if (route.page === "backlog") filterBacklog(); if (route.page === "start") syncStart(); });
+  useEffect(() => { filterBacklog(); edges(); if (route.page === "start") syncStart(); });
+  useEffect(() => { // the part of an opened row takes the focus, never its text box: a phone would raise its keyboard, new data would wait while the person only reads, and a second Enter would press an answer
+    if (!open) return;
+    root.querySelector(".hopen")?.focus({ preventScroll: true });
+    root.querySelector(".hopen")?.closest("[data-row]").scrollIntoView({ block: "nearest" });
+  }, [open]);
+  useEffect(() => typed.draw());
   useEffect(() => taps.draw()); // after syncStart, which writes the Start button's label: a draw can also repaint a pressed button, or draw its row anew
-  const dialog = dialogOn({ confirm, route }), filled = !!(backlog || start);
+  const dialog = dialogOn({ confirm, route }), filled = !!start, list = listRoute(under);
   useEffect(() => { // behind a dialog nothing takes the focus or a tap; the dialog takes the focus when it opens
@@ -416,5 +476,5 @@
   // #page stays the same element when Home's first data replaces Loading: else Preact moves the dialog after it, and a field that is moved loses the focus.
-  return html`<div id="page">${route.page === "track" ? html`<${Track} data=${track} repo=${route.params.repo} failed=${dlgFailed} retry=${hrefOf(route)} opened=${chatKey !== null && chatOpen === chatKey} onToast=${say} onChanged=${() => load(true)} />` : home ? html`<${Home} home=${home} />` : html`<header class="bar"><h1>Forge</h1></header><main data-home><p class="note">Loading…</p></main>`}</div>
+  return html`<div id="page">${route.page === "track" ? html`<${Track} data=${track} back=${under} failed=${dlgFailed} retry=${hrefOf(route)} opened=${chatKey !== null && chatOpen === chatKey} onToast=${say} onChanged=${() => load(true)} />` : html`<${Lists} at=${placeOf(list)} find=${findOf(list)} home=${home} backlogs=${backlogs} failed=${lost} open=${open} theme=${themeNow()} places=${places} />`}</div>
     <${Toasts} list=${toasts} />${pending && !dialog ? html`<button type="button" id="newdata" class="pill" onClick=${() => update({ [onTrack() ? "track" : "home"]: state.pending, pending: null })}>New data</button>` : null}
-    ${route.page === "backlog" ? html`<${Backlog} data=${backlog} failed=${dlgFailed} retry=${hrefOf(route)} />` : null}${route.page === "start" ? html`<${Start} data=${start} failed=${dlgFailed} retry=${hrefOf(route)} said=${said} form=${formOf(route)} params=${{ ...route.params, ...unsentOf(route) }} />` : null}${confirm ? html`<${Confirm} confirm=${confirm} back=${hrefOf(route)} />` : null}`;
+    ${route.page === "start" ? html`<${Start} data=${start} failed=${dlgFailed} retry=${hrefOf(route)} said=${said} form=${formOf(route)} params=${{ ...route.params, ...unsentOf(route) }} />` : null}${confirm ? html`<${Confirm} confirm=${confirm} back=${hrefOf(route)} />` : null}`;
 }
diff --git a/home/app/taps.js b/home/app/taps.js
--- a/home/app/taps.js
+++ b/home/app/taps.js
@@ -1 +1,2 @@
+// What the page must not lose when it draws a form anew: the look of a pressed button (tapsOf) and what a person typed or picked (typedOf).
 // The taps on their way: what a pressed button shows from the tap until its answer. main.js begins, steps and ends them, and draws them again after each draw. No fetch and no state of the page: a test gives it plain objects.
@@ -3,6 +4,19 @@
 
-// A form's own name, to find it again when its row was drawn anew (another lane): the row, the action and the hidden fields. Text a person typed is not in it.
-const nameOf = (form) => JSON.stringify([form.closest("[data-row]")?.dataset.row ?? null, form.getAttribute("action"), ...[...form.querySelectorAll("input[type=hidden]")].map((f) => [f.name, f.value])]);
+// A form's own name, to find it again when its row was drawn anew (another lane, another grouping): the row, the action and the hidden fields. Text a person typed is not in it, nor `repo`: that is where the tap comes back to, and the filter changes it.
+const nameOf = (form) => JSON.stringify([form.closest("[data-row]")?.dataset.row ?? null, form.getAttribute("action"), ...[...form.querySelectorAll("input[type=hidden]")].filter((f) => f.name !== "repo").map((f) => [f.name, f.value])]);
 const wordsOf = (button) => (button.firstChild?.nodeType === 3 ? button.firstChild : null); // the text node is Preact's own: it stays. An icon has none
 
+export const fieldsOf = (el) => [...el.querySelectorAll("input:not([type=hidden]), textarea")];
+
+// What a person typed or picked in the open part of a row. The part goes when the row closes, moves to another group or is filtered away, so each value is kept here by its form's name and its own, and put back after each draw.
+// It lasts until its form's POST ran, or the page is loaded again.
+export function typedOf(root) {
+  const kept = new Map(), box = (f) => f.type === "radio" || f.type === "checkbox", keyOf = (form, f) => JSON.stringify([nameOf(form), f.name, box(f) ? f.value : null]);
+  return {
+    note(field) { const form = field.closest(".hopen form"); if (form) for (const f of fieldsOf(form)) kept.set(keyOf(form, f), box(f) ? f.checked : f.value); }, // all of them: a radio that is picked takes the pick from another
+    draw() { if (kept.size) for (const form of root.querySelectorAll(".hopen form")) for (const f of fieldsOf(form)) { const v = kept.get(keyOf(form, f)), at = box(f) ? "checked" : "value"; if (v !== undefined && f[at] !== v) f[at] = v; } },
+    forget(form) { for (const f of fieldsOf(form)) kept.delete(keyOf(form, f)); },
+  };
+}
+
 export function tapsOf(root) {
diff --git a/home/app/views.js b/home/app/views.js
--- a/home/app/views.js
+++ b/home/app/views.js
@@ -238,7 +238,7 @@
 
-// data: null while it loads. repo: the address's, for the way Home until then. retry: the address of this view, for a failed load.
+// data: null while it loads. back: the address of the list the person came from. retry: the address of this view, for a failed load.
 // The chat is a pane of its own beside the tab's, so it stays as it is while another tab shows. It mounts when its tab is first shown (opened: main.js remembers that for this track and chat), not before:
 // each mounted chat holds a stream open, and a browser gives one address 6. onToast, onChanged: mountChat's.
-export const Track = ({ data: d, repo, failed = false, retry, opened = false, onToast, onChanged }) => {
-  const bar = html`<header class="bar"><a href=${hrefOf({ page: "home", params: { repo: d?.place.repo ?? repo } })} class="btn secondary">← Home</a><h1>${d?.title ?? "Track"}</h1>${d ? html`<span class="sub">${d.sub}</span>` : null}<span class="grow"></span>${d ? html`<${Refresh} fields=${d.place} />` : null}</header>`;
+export const Track = ({ data: d, back = "/", failed = false, retry, opened = false, onToast, onChanged }) => {
+  const bar = html`<header class="bar"><a href=${back} class="btn secondary">← Home</a><h1>${d?.title ?? "Track"}</h1>${d ? html`<span class="sub">${d.sub}</span>` : null}<span class="grow"></span>${d ? html`<${Refresh} fields=${d.place} />` : null}</header>`;
   if (!d) return html`${bar}<main class="track">${failed ? html`<p class="note">Could not load the track. <a href=${retry} class="btn">Try again</a></p>` : html`<${Note} text="Loading…" />`}</main>`;
```

```js task-6-code
apply([
  ["home/AGENTS.md","An open Backlog or Start is not read again by itself: new issues show after a search, a filter tap or when it is opened again. ","The Backlog of every repository is read by the app, one `/api/backlog` call for each (`loadBacklogs` in `main.js`): on the first load, when the Backlog is opened, on another search or filter, after an action, and on `changed` or the minute timer while the Backlog is open. A repository that did not answer keeps its last rows, or shows as `failed`. An open Start is not read again by itself. "],
  ["home/AGENTS.md","The repository menu (`RepoMenu","The repositories are the filter `Repos` of the rail, and the filter row on a phone (`ViewRail` and `ViewBar` in `views.js`); Home learns them also repositories from the `repos` key of `muster status --json` (each configured repository with a clone on the host). ","Each of those repositories is "],
  ["home/AGENTS.md","its tracks show in Home's lanes, ","its tracks show in the three lists, "],
  ["home/AGENTS.md","- An answer that arrives after the person went to another page or repository only shows its toast (`leftPlace`, `afterPost`). ","- An answer that arrives after the person went to another page or another track only shows its toast (`leftPlace`, `afterPost`). A list's filter is no place: the answer names the repository of its form, which never becomes the filter, and a person on a list stays on it (`under` in `main.js` is the last list's address, also kept in `sessionStorage[\"forge.list\"]`: a dialog closes to it and a track's way Home goes to it). "],
  ["home/AGENTS.md","- `#page` (Home or a track) ","- `#page` (a list or a track) "],
  ["home/AGENTS.md","- A dialog (Backlog, Start, a confirm) makes Home `inert` and takes the focus. ","- A dialog (Start, a confirm) makes the list under it `inert` and takes the focus. "],
  ["home/AGENTS.md","It works on Home, also with no rows, and not under a dialog or on the Track page; `Row` in `views.js` puts `data-row` (the row's key) and `data-lane` on each row. ","It works on the three lists, also with no rows, and not under a dialog or on the Track page; each row of `views.js` (`ListRow`, `IssueRow`, `DoneRow`) has `data-row` (its key) and `data-lane`. Enter presses the row's `data-do`, o its `data-out` link, n the `data-start` link. "],
  ["home/AGENTS.md","a focused link, button or summary keeps its own keys. Title: `homeTitle` in `model.js`. While the count is not known (`countKnown` in the JSON) the app keeps the title it has for that repository; ","a focused link or button keeps its own Enter and Space, and a focused summary or select all its keys. Title: `titleOf` in `logic.js` (the page and the repository filter, with the Needs-you count before it). While the count is not known (`countKnown` in the JSON) the app keeps the last known one; "],
  ["home/AGENTS.md","Home cards and the Track rail draw loop phase beside activity using the same map in model.js. ","Home's rows and the Track rail draw loop phase beside activity using the same map in model.js. "],
  ["home/AGENTS.md","`taps.js` (what a pressed button shows until its answer)","`taps.js` (what a pressed button shows until its answer, and what a person typed in an open row)"],
  ["home/AGENTS.md","While a field has text or focus, or a Reply or an agent menu is open, Home swaps nothing","While a field has text or focus, or an agent menu is open, Home swaps nothing (an open row shows its Reply box at once, so that box alone holds nothing back; on a track an open Reply does)"],
  ["home/AGENTS.md","Home holds no timer for these.\n","Home holds no timer for these.\n\nThe lists. `Lists` in `views.js` draws Home (`/`), Backlog (`/backlog`) and Done this week (`/done`) in one shell: the rail (the logo goes Home, the views, then Repos), the top, and on a phone two floating bars. The address holds the place: `repo` (the filter, on each view), `group=status` and `needs=1`; the theme is the browser's (`localStorage[\"forge.theme\"]`). Under 900 px the rail has icons only, under 640 px the bars take its place, and every target there is 44 px high. A row (`ListRow`) is a grid of the facts in `t`; as its list narrows the columns go in this order: Issue, Runs in, Plan, the label over the activity strip, PR (`LIST_CSS` in `page.js`). Where the PR column is gone the row's quiet line has the link (`.hpl`); a phone has it in the last line. On a phone every closed row has the same three lines, with its button and its chevron side by side. An answer that did not arrive (`deliveries`) is said in the quiet line of the closed row. A row has one button (`buttonOf` in `logic.js`): the recommended choice of a Merge request, a step or a link acts at once. What must be read first (a question, a command, a problem) has a button that opens the row. The open part draws the same `Ask` and `Acts` as before, one row is open at a time (`open` in `main.js`), and while it is open the row's own button is not drawn, so no form is there twice. The row that a person opens becomes the selected one, its open part takes the focus (never its text box), and Enter inside an open part belongs to that part's controls (`inside` in `homeKey`). What a person typed or picked in an open row is kept by `typedOf` in `taps.js`, by the form's name and the field's, and put back after each draw until that form's POST ran: closing the row, another grouping, a filter or another view never loses it. While Home cannot know (`countKnown` is false) no text says that nothing is there: the empty states, the headings and the Needs-you count say \"Can't tell\" with the first of `warns` (`needsSay` and `screenOf` in `logic.js`). A repository whose issues could not be read keeps its heading in the Backlog, with Try again. Start work is off only with no repository or no place to open an agent, never because of the engine. The pictures of the states are in `icons.js` and take their colours from classes, because the CSP refuses a `style`. The wheel and a drag scroll the phone's filter row (`watchBar` in `main.js`); its wheel listener is not passive, and it takes the wheel only while there is something left to scroll.\n"],
  ["home/AGENTS.md","an empty gap in a card, a dialog that does not fill a phone screen, a Backlog list that ends above the foot of its dialog, ","an empty gap in an open row, a dialog that does not fill a phone screen, a list whose end is under the phone's bars, a target of a list under 44 px on a phone, closed rows of a phone that are not of one height, a pull request with no link, two texts or controls of a row that lie over each other at any width from 360 to 1800 px in steps of 40, "],
  ["home/app/main.js","const loadBacklog = async () => {\n","","const startForm = () => root.querySelector(\"form.start\"), pi"],
]);
```

5. Run the Verify command: exit 0 (one test is a known `todo`).

**Verify:** `node --test home/*.test.js && node home/layout-check.mjs --require`

## Task 7
**The old lanes, cards and Backlog dialog are gone**

**Exists because:** two sets of components for one page would drift apart, and the next change would go into the wrong one.

**Model:** sonnet

**Files:** `home/app.test.js`, `home/backlog.test.js`, `home/app/views.js`, `home/page.js`

**Interfaces:** Takes nothing new and gives nothing. Removed from `home/app/views.js`: `Row`, `Fact`, `RepoMenu`, `pageHref`, `Lane`, `Bar`, `Home`, `Backlog`; their CSS from `home/page.js`. The test "the lanes and the cards of the first Home are gone" is the proof that no code uses them.

Each removed test has its promise in `home/list.test.js`:

| Removed from `home/app.test.js` | Holds it now |
|---|---|
| Row: a form for each post act … | "ListRow: one button, with the fields …", "ListRow: the open part of a row has the agent menu …" |
| Row: the title link …, Row: a card's facts … | "ListRow: the facts of a track in their columns" |
| Row: a problem card's parts … | "ListRow: a problem's open part has its text and its steps …" |
| the repository menu | "the rail: …" |
| Backlog: a row, its Start link …; Home stays behind it …; the stale note … | "Backlog: a row, its Start link …"; for stale issues "where: every list with every data …" in `states.test.js` |
| Backlog: while it loads … | "an empty state is one title …" |
| Home's bar …, Home: the mark of a running refresh … | "the foot and the notes …", "the top: …" |
| Lane: the empty In progress lane …, Lane: the Backlog line … | "an empty state is one title …", "the rail: …" |

**Steps, test first:**

1. Notes. Pattern: `docs/learnings.md`, web-home-client-app-4: when old tests go, name where each of their facts is held.
2. Put in the tests, from the worktree root:

```sh
awk '/^```js (apply|task-7-tests)$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | node --input-type=module
```

```js task-7-tests
apply([
  ["home/app.test.js","import { Lists, Home, Row, Lane, Ask, RepoMenu, Toasts, Confirm, Markdown, Icon, Backlog, Start, Track, Doc } from \"./app/views.js\";\n","import { Lists, Ask, Toasts, Confirm, Markdown, Icon, Start, Track, Doc } from \"./app/views.js\";\n"],
  ["home/app.test.js","  assert.ok(names.has(\"plus\") && names.has(\"loader\"));\n","  assert.ok(names.has(\"plus\") && names.has(\"triangle-alert\"));\n"],
  ["home/app.test.js","\ntest(\"the shell: the page's head, and an empty app\", async () => {\n","\ntest(\"the lanes and the cards of the first Home are gone, from the code and from the stylesheet\", () => {\n  const src = readdirSync(new URL(\"./app/\", import.meta.url)).filter((n) => n.endsWith(\".js\")).map((n) => readFileSync(new URL(\"./app/\" + n, import.meta.url), \"utf8\")).join(\"\\n\");\n  for (const name of [\"Row\", \"Lane\", \"Bar\", \"Home\", \"RepoMenu\", \"Backlog\", \"Fact\"]) assert.doesNotMatch(src, new RegExp(\"const \" + name + \" = |<\\\\$\\\\{\" + name + \"\\\\}\"), name);\n  for (const c of [\"wcard\", \"wtop\", \"wempty\", \"facts\", \"bsearch\", \"c-labels\"]) assert.ok(!CSS.includes(\".\" + c) && !src.includes('\"' + c), c);\n});\n\ntest(\"the shell: the page's head, and an empty app\", async () => {\n"],
  ["home/app.test.js","const ROW = { key: \"run::x\", l","","test(\"Ask: a choice is a butto"],
  ["home/app.test.js","test(\"the repository menu, the","test(\"the toasts and the confirm\", () => {\n","  const toast = all(html`<${To"],
  ["home/app.test.js","const BL = {\n  here: { root: \"","","test(\"startLabel: the Start bu"],
  ["home/app.test.js","const HOME = (over = {}) => ({ here: { root: \"/r\" }, repos: [], picks: {}, up: true, links: [], warns: [], lanes: [], refreshing: false, codeChanged: false, ...over });\n\n",""],
  ["home/app.test.js","test(\"Home's bar: Refresh post","","const REQ = (over) => ({ id: \""],
  ["home/app.test.js","test(\"Backlog: the stale note,","","test(\"Start: a draft carries i"],
  ["home/app.test.js","});\n\ntest(\"Home: the mark of a","","});\n\ntest(\"Ask: the caption li"],
  ["home/backlog.test.js","  assert.ok(CSS.includes(\"container:bl/inline-size\") && CSS.includes(\"@container bl (max-width:900px)\") && CSS.includes(\"@container bl (max-width:640px)\"));\n","  assert.match(CSS, /@media\\(max-width:639px\\)\\{[^@]*\\.hif,\\.hsb2,\\.hdr\\{display:none\\}/); // on a phone the number, the title and the button stay\n"],
]);
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```js (apply|task-7-code)$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-screen.md | node --input-type=module
```

```js task-7-code
apply([
  ["home/app/views.js","const Fact = ({ f }) => html`<","","// A problem card's text: the "],
  ["home/app/views.js","export const Row = ({ row, pic","","// --- The list views. Class n"],
  ["home/app/views.js","// hrefFor(root): the link of ","","const Refresh = ({ fields }) ="],
  ["home/app/views.js","export const Bar = ({ home }) ","","// The Track page (GET /api/tr"],
  ["home/app/views.js","};\n\n// The Backlog dialog over","","};\n\n// One question as segment"],
  ["home/page.js",".also{font-size:12px;color:var(--muted)}.also a{color:var(--link)}\n.warn{display:flex;align-items:center;gap:6px;min-width:0;font-size:11px;color:var(--working)}\n","\n"],
  ["home/page.js",".secondary,.bl .btn{background:var(--raised)}",".secondary{background:var(--raised)}"],
  ["home/page.js",".sec{display:flex;align-items:","",".row{display:flex;align-items:"],
  ["home/page.js",".two{display:flex;flex-direction:column;gap:1px;flex:1;min-width:0}.two .t{flex:none;font-weight:500}",""],
  ["home/page.js",".tone-blocked{color:var(--blocked)}.tone-working{color:var(--working)}.tone-done{color:var(--done)}.tone-idle{color:var(--dim)}",""],
  ["home/page.js",".caps{font-size:10.5px;font-weight:600;color:var(--muted)}",""],
  ["home/page.js",".dlg.wide{width:min(980px,calc(100vw - 24px));height:min(820px,calc(100dvh - 24px))}",""],
  ["home/page.js",".wcard{container:wcard/inline-","",".reply:not([open]){flex:none}."],
  ["home/page.js","button.you,.btn.you,.wcard.t-y","button.you,.btn.you{background:var(--you);color:#161618}button.you:hover,.btn.you:hover{background:var(--you);opacity:.9}\n",".t-you{--c:var(--you)}.t-work{"],
  ["home/page.js",".bsearch{flex:0 1 300px;min-wi","","@view-transition{navigation:au"],
  ["home/page.js",".dlg,.dlg.wide,.dlg.small{inse",".dlg,.dlg.small{inset:0;transform:none;width:auto;max-width:none;height:auto;max-height:none;border:0;border-radius:0;overflow-y:auto}form.start .fill{flex:none}form.start .list{max-height:45dvh}",".list .opt .meta{display:none}"],
  ["home/page.js","@media(max-height:520px){.dlg,.dlg.wide,.dlg.small{overflow-y:auto}","@media(max-height:520px){.dlg,.dlg.small{overflow-y:auto}"],
  ["home/page.js",".sec,.note,.said,.foot,.opt .hint{font-size:13px}",".note,.said,.foot,.opt .hint{font-size:13px}"],
]);
```

5. Run the Verify command, then `node --test home/*.test.js`: no test fails (one is a known `todo`). Run `node home/layout-check.mjs --require` too: exit 0.

**Verify:** `node --test home/app.test.js home/list.test.js home/backlog.test.js`

## Not in this plan

- Start work's new layout and its choice between Terminal and In Forge (the next plan). Today's dialog opens from each + and from the Start work buttons, in its old colours.
- The new Track page and the peek panel. A row links to today's Track page, in its old colours.
- The Floor view and its switch.
- The waiting marks of a killed session (#857). The strip draws what the engine sends.
- Any server change besides the three facts and the line of Task 2.

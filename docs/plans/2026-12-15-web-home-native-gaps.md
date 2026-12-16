# Web Home gets what only native Home has

Goal: web Home gets keys, the Needs-you count in its title, links to other Homes, and the agent picker on a row's step and on Pause. Nothing under `herdr/mods/forge/` changes.

**Design:** `docs/decisions/2026-12-15-web-home-native-gaps.md`

Branch: `feat/web-home-native-gaps`

Verify the whole feature: `node --test home/*.test.js && node --test herdr/mods/forge/*.test.js && bash scripts/install-home.test.sh && python3 scripts/install.test.py && bash hooks/glossary.test.sh`

Followed: `home/AGENTS.md` (read it before any task), `docs/decisions/2026-12-06-web-home.md`, `docs/decisions/2026-12-15-web-home-live-and-edit.md`, and these lines of `docs/learnings.md`: 66 (Enter must not repeat while held), 707 (a menu is radios in a `<details>`, never a `<select>`), 774 (a row key is one per drawn row), 1062 and 1093 (the reload tag and the typing hold), 1091 (`home/server.test.js` has text guards on `server.js`: do not dodge one, name it), 1116 (`scripts/install.py` runs installers again with no flags, so it must hand a held value back).

Rules for every task: web Home has no package and no build step. Every value in HTML passes through `esc`. Every form must still work with no script. A POST never trusts a form: it sends an id and the server finds the object in its own data. Do not edit `herdr/mods/forge/`.

## Task 1
**The Needs-you count in Home's title**

**Exists because:** native Home shows the count as a Dock badge, and a web page cannot set that badge (#635); without the title a person must open Home to see that something waits.

**Model:** sonnet

**Files:** `home/page.js`, `home/live.js`, `home/server.test.js`, `home/live.test.js`.

**Interfaces:** gives `export const homeTitle(view)` in `page.js`. Takes `view.lanes`, `view.errs`, `view.loaded`, `view.here` as `homePage` already gets them.

**Steps, test first:**

1. In `home/server.test.js` add tests (follow the `homePage({ lanes: [], errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing: false, up: true, said: null })` calls already there, near line 113). Import `homeTitle` from `./page.js`.
   - `homeTitle({ lanes: [{ key: "needs", rows: [{}, {}] }], errs: [], musterErrs: [], loaded: true, here: { root: "/r/forge" } })` is `"(2) Home · forge"`. Every call below passes `musterErrs: []` unless it says otherwise.
   - With zero needs rows it is `"Home · forge"`. With `here: null` and two rows it is `"(2) Home"`.
   - With `errs: ["gh failed"]`, or with `musterErrs: ["status exited 1"]`, or with `loaded: false`, it has no count: `"Home · forge"`.
   - `homePage(...)` with `loaded: true` and no errs contains `<title>Home</title>` and does not contain `forge-count`. With `errs: ["x"]` it contains `<meta name="forge-count" content="unknown">`. With `musterErrs: ["x"]`, and with `loaded: false`, it contains that meta too.
2. In `home/live.test.js`:
   - Change the test "a busy page swaps nothing and shows the New data pill": in its first loop the page now fetches once (`p.fetches.length` is 1), `p.main.innerHTML` stays `"old"`, the pill shows, and `p.doc.title` is `"New title"`.
   - Add: when `freshDoc.querySelector('meta[name=forge-count][content=unknown]')` gives an object, a swap replaces `main` and `p.doc.title` stays `"Old"`. `page()` takes one more option, `unknown = false`, and the map inside `freshDoc.querySelector` (not the one of `doc`) gets the entry `"meta[name=forge-count][content=unknown]": unknown ? {} : null`.
   - Add: after a swap the document got one `forge-swap` event. Give the fake `doc` a `dispatchEvent(e)` that records `e.type`, and pass `Event` into the `vm.runInNewContext` context (`Event: class { constructor(type) { this.type = type; } }`).
3. In `home/page.js`, above `homePage`:
   ```js
   // Home's title: the Needs-you count, then the repository. No count when it is zero or not known (a failed source, or nothing loaded yet).
   const countKnown = (view) => !!view.loaded && !view.errs.length && !view.musterErrs.length; // requests come from the engine's read: a failed one hides Needs-you rows
   export const homeTitle = (view) => {
     const n = countKnown(view) ? view.lanes.find((l) => l.key === "needs")?.rows.length ?? 0 : 0, name = view.here ? view.here.root.split("/").pop() : "";
     return `${n ? `(${n}) ` : ""}Home${name ? ` · ${name}` : ""}`;
   };
   ```
   `homePage`'s last line becomes exactly: `return layout(homeTitle(view), html + (view.framed ? "" : l.foot), (countKnown(view) ? "" : '<meta name="forge-count" content="unknown">') + (view.framed ? "" : l.head + (typing(html) ? "" : again("/?" + q + "auto=1"))), view.framed);`. The bar's `<h1>` stays `Forge`.
4. In `home/live.js`, in `once`: move the line `const fresh = new DOMParser()...` to just above the line `if (!force && busy()) { newdata.hidden = false; return; }`, and put this line between them: `if (!fresh.querySelector("meta[name=forge-count][content=unknown]")) document.title = fresh.title; // the count is known also while a field holds the swap back; an unknown count keeps the last title`. Delete the old `document.title = fresh.title;` line. As the last line of `once` add `document.dispatchEvent(new Event("forge-swap")); // home.js puts the key selection back`. Change the listener to `es.addEventListener("changed", () => { swap(); }); // once() holds the swap back while a field is busy, after it has set the title`.

**Verify:** `node --test home/server.test.js home/live.test.js home/track.test.js home/events.test.js`

## Task 2
**Keys on Home**

**Exists because:** web Home needs the mouse for every act (#634); native Home's keys go away with native Home.

**Model:** sonnet

**Files:** `home/page.js`, `home/home.js`, `home/server.js`, `home/home.test.js`, `home/server.test.js`, `home/start.test.js`.

**Interfaces:** takes the `forge-swap` document event that Task 1 added to `live.js`. Gives `export function homeKey` in `home.js`, and the attributes `data-row` and `data-lane` on each Home row.

**Steps, test first:**

1. `home/home.test.js`: tests of `homeKey(key, rows, cur, { held, toast })`, where `rows` is `[{ key: "a", lane: "needs" }, { key: "b", lane: "flight" }, { key: "c", lane: "done" }]`:
   - `"j"` and `"ArrowDown"` from `"a"` give `{ cur: "b" }`; `"k"` and `"ArrowUp"` from `"b"` give `{ cur: "a" }`; `"k"` from `"a"` stays `{ cur: "a" }`; `"j"` from `"c"` stays `{ cur: "c" }`.
   - `"Home"` gives `{ cur: "a" }`, `"End"` gives `{ cur: "c" }`.
   - A `cur` that is in no row counts as the first row: `"j"` from `"zz"` gives `{ cur: "b" }`.
   - `"Enter"` on `"a"` gives `{ act: "run" }`; on `"c"` (lane `done`) gives `{}`.
   - `"o"` gives `{ act: "open" }`; `"r"` gives `{ act: "refresh" }`.
   - `"Escape"` gives `{ act: "toast" }` with `toast: true` and `null` with `toast: false`.
   - With `held: true`: `"j"` still moves; `"Enter"`, `"o"`, `"r"`, `"Home"` give `{}`.
   - `"x"` gives `null`. With `rows: []` every key but `"r"` and `"Escape"` gives `null`.
   - `homePage` in `home/server.test.js`: with `actions: () => post("/next", {}, "Remove worktree", "nokey")` (import `post` from `./page.js`) the row's button has `class="nokey"`. And in `home/start.test.js`, the Home row whose step is "Remove worktree" (the setup of the test near line 160) has `<button class="nokey">Remove worktree</button>`, and the row whose step is "Start" has no `nokey`.
2. `home/server.test.js`: `homePage` with one row `{ key: 'k"1', ... }` in lane `flight` (copy the row of the test near line 107) contains `data-row="k&quot;1"` and `data-lane="flight"`; a row in lane `needs` that is drawn as a card (the test near line 149) has both attributes on its `<article`.
3. `home/page.js` `rowHtml`: add `const at = ` data-row="${esc(row.key)}" data-lane="${esc(lane.key)}"`;` and put `${at}` inside the opening tag of each of the three outer elements: `<article class="wcard ..."${at}>`, `<div class="row dense"${at}>`, `<div class="row"${at}>`. In `CSS` add `.cur{outline:2px solid var(--sel);outline-offset:-2px}`.
   In `home/server.js` `actions`: move the line `const o = rowAction(lane, row, here), f = ...` above the `const step = ...` line, and give the step's `post(...)` the class `o.step?.kind === "remove" ? "nokey" : ""` as its fourth argument: Enter never presses "Remove worktree", in any lane (a merged track can sit in Needs you). `youify` skips a button that has a class, so that one button is not drawn in the `you` tone: accepted.
4. `home/home.js`, above the `if (typeof document !== "undefined")` block:
   ```js
   // Home's keys (native Home's homeKey). rows: the rows drawn, top to bottom, as { key, lane }; cur: the selected row's key.
   // Gives { cur } for a move, { act } for an act ("run", "open", "refresh", "toast"), {} for a key that is taken and does nothing, null for a key that is not Home's.
   export function homeKey(key, rows, cur, { held = false, toast = false } = {}) {
     if (key === "Escape") return toast ? { act: "toast" } : null;
     if (key === "r") return held ? {} : { act: "refresh" };
     if (!rows.length) return null;
     const i = Math.max(0, rows.findIndex((r) => r.key === cur)), to = (n) => ({ cur: rows[Math.max(0, Math.min(rows.length - 1, n))].key });
     const step = { j: 1, ArrowDown: 1, k: -1, ArrowUp: -1 }[key];
     if (step) return to(i + step);
     if (!["Home", "End", "Enter", "o"].includes(key)) return null;
     if (held) return {}; // a held key only moves: it never runs an action twice
     if (key === "Home") return to(0);
     if (key === "End") return to(rows.length - 1);
     if (key === "o") return { act: "open" };
     return rows[i].lane === "done" ? {} : { act: "run" }; // never "Remove worktree" from the keyboard
   }
   ```
5. `home/home.js`, inside the browser block, at its end. It runs only on a page that has a row with `data-row` (Home):
   ```js
   // Home's keys. The selection is the row's key in sessionStorage, so a load and a live swap keep it.
   if (document.querySelector("[data-row]")) { // Home only: the Backlog and Track pages have no data-row
     const CUR = "forge.cur";
     const rowEls = () => [...document.querySelectorAll("[data-row]")].filter((e) => !e.closest("details:not([open])")); // a row in the closed Done fold is not walked
     const curKey = () => { try { return sessionStorage.getItem(CUR); } catch { return null; } };
     const mark = (key, moved = false) => { // moved: the person moved the selection; only then is it stored and scrolled to, so a swap that drops the row for a moment does not forget it
       const els = rowEls(), el = els.find((e) => e.dataset.row === key) ?? els[0];
       for (const e of document.querySelectorAll(".cur")) e.classList.remove("cur");
       if (!el) return;
       el.classList.add("cur");
       if (!moved) return;
       try { sessionStorage.setItem(CUR, el.dataset.row); } catch { /* storage refused: the selection lasts until the next load */ }
       el.scrollIntoView({ block: "nearest" });
     };
     // live.js's busy(), plus an open menu: a field or a menu has the keyboard.
     const busy = () => !!document.querySelector("details.reply[open], details.menu[open]") || [...document.querySelectorAll("input, textarea")].some((f) =>
       f === document.activeElement || (f.value && !["hidden", "radio", "checkbox", "submit"].includes(f.type) && !f.hasAttribute("hidden")));
     mark(curKey());
     document.addEventListener("forge-swap", () => mark(curKey()));
     document.addEventListener("keydown", (e) => {
       if (e.metaKey || e.ctrlKey || e.altKey || busy()) return;
       if (e.key !== "Escape" && e.target.closest?.("a, button, summary, select, [contenteditable]")) return; // a control that has the focus keeps its own Enter and its own keys
       const els = rowEls(), cur = document.querySelector(".cur"), toast = [...document.querySelectorAll(".toast")].at(-1);
       const r = homeKey(e.key, els.map((x) => ({ key: x.dataset.row, lane: x.dataset.lane })), cur?.dataset.row ?? null, { held: e.repeat, toast: !!toast });
       if (!r) return;
       e.preventDefault();
       if (r.cur) mark(r.cur, true);
       if (r.act === "run") cur?.querySelector(".acts form:not([action='/archive']):not([action='/retry']) > button:not(.nokey), .acts > a.btn:not(.icon)")?.click();
       if (r.act === "open") cur?.querySelector(".acts a.icon[target=_blank]")?.click();
       if (r.act === "refresh") document.querySelector("form[action='/refresh'] button")?.click();
       if (r.act === "toast") toast.querySelector(".x").click(); // the click listener above closes it and forgets it
     });
   }
   ```

**Verify:** `node --test home/home.test.js home/server.test.js home/start.test.js`

## Task 3
**Links to other Homes: `--link`**

**Exists because:** web Home shows only its own machine (#636); Jason chose one Home per machine with a link to each other one.

**Model:** sonnet

**Files:** `home/server.js`, `home/page.js`, `home/server.test.js`, `scripts/install-home.sh`, `scripts/install-home.test.sh`, `scripts/install.py`, `scripts/install.test.py`.

**Interfaces:** gives `export function linksOf(argv)` in `server.js`; `createApp({ ..., links = [] })`; `serve({ ..., links = [] })`; `homePage` reads `view.links` (a list of `{ name, url }`, default `[]`).

**Steps, test first:**

1. `home/server.test.js` (follow the `muxes` tests near line 318):
   - `linksOf(["--port", "1", "--link", "mini=https://mini.ts.net:8802", "--link", "vps=http://10.0.0.2:8801/"])` deep-equals `[{ name: "mini", url: "https://mini.ts.net:8802" }, { name: "vps", url: "http://10.0.0.2:8801/" }]`. `linksOf([])` is `[]`.
   - Each of `["--link"]`, `["--link", "my mini=https://x"]`, `["--link", "mini=https://x y"]`, `["--link", "mini"]`, `["--link", "=https://x"]`, `["--link", "mini=javascript:alert(1)"]`, `["--link", "mini=ftp://x"]`, `["--link", "mini=notaurl"]` throws `/--link is <name>=<http or https address>/`.
   - `createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", links: [{ name: "mi<ni", url: "https://mini.ts.net:8802" }] })`: the body of `GET /` contains `Also:`, `href="https://mini.ts.net:8802"` and `mi&lt;ni`. With no `links` the body has no `Also:`.
2. `home/server.js`, beside `muxes`:
   ```js
   // --link <name>=<address>, any number of times: the other machines' web Homes, shown in Home's bar. Throws on a value that is not a name and an http(s) address.
   export function linksOf(argv) {
     const out = [];
     argv.forEach((a, i) => {
       if (a !== "--link") return;
       const v = argv[i + 1] ?? "", at = v.indexOf("="), name = v.slice(0, Math.max(0, at)), url = v.slice(at + 1);
       let ok = false;
       try { ok = /^[A-Za-z0-9._-]+$/.test(name) && !/\s/.test(url) && ["http:", "https:"].includes(new URL(url).protocol); } catch { /* not an address */ } // the same names and addresses as scripts/install-home.sh takes
       if (!ok) throw new Error("--link is <name>=<http or https address>");
       out.push({ name, url });
     });
     return out;
   }
   ```
   `createApp` takes `links = []` and the one `homePage({...})` call in `homeView` gets `links`. `serve` takes `links = []` and gives it to `createApp`. In the `process.argv` block, after the `muxes` check: `let links; try { links = linksOf(argv); } catch (e) { fail(e.message); }`, and `serve({ port, allow, origin, multiplexer, links })`.
3. `home/page.js` `homePage`: `const also = (view.links ?? []).length ? `<span class="also">Also: ${view.links.map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noreferrer">${esc(l.name)} ↗</a>`).join(" ")}</span>` : "";` and the bar's right side becomes `also + warn + post("/refresh", ...) + start`. CSS: `.also{font-size:12px;color:var(--muted)}.also a{color:var(--link)}`.
4. `scripts/install-home.test.sh` (follow its `--multiplexer` case near line 24 and its bad-value loop near line 45): `run --link mini=https://mini.ts.net:8802 --link vps=http://10.0.0.2:8801` exits 0 and the plist has `<string>--link</string>` twice, `<string>mini=https://mini.ts.net:8802</string>` and `<string>vps=http://10.0.0.2:8801</string>`; a later `run` with no `--link` writes a plist with no `--link` (the same rule as `--multiplexer`: the script keeps nothing, `install.py` hands held values back); `--link mini`, `--link mini=ftp://x` and `--link 'my mini=https://x'` exit 2.
5. `scripts/install-home.sh`: usage gets ` [--link <name>=<address>]...`; `links=()` beside the other defaults; the case `--link) [ $# -ge 2 ] || usage; [[ "$2" =~ ^[A-Za-z0-9._-]+=https?://[^[:space:]]+$ ]] || usage; links+=("$2"); shift 2 ;;`; after the `--multiplexer` line of `args`: `if [ ${#links[@]} -gt 0 ]; then for l in "${links[@]}"; do args+=(--link "$l"); done; fi` (the count check keeps macOS bash 3.2 with `set -u` off an empty list, and the quotes keep each value whole). `scripts/web-home.sh` starts no server (it only opens the terminal browser): it does not change.
6. `scripts/install.test.py` then `scripts/install.py`: add `home_links(m)` = every value that follows a `--link` in `home_args(m)`, in order; `home_act` adds `["--link", v]` for each, after the port. Test: with `home_plist("--port", "8801", "--link", "mini=https://mini.ts.net:8802", "--link", "vps=http://x")` as the old plist, `home_act` runs `install-home.sh` with both `--link` pairs (follow the test `home_act_keeps_the_plist` near line 655; in `home_act` the pairs go right after the `--port` lines and before `return`; Python 3.9 syntax, standard library only).

**Verify:** `node --test home/server.test.js && bash scripts/install-home.test.sh && python3 scripts/install.test.py`

## Task 4
**The agent picker on a row's step and on Pause**

**Exists because:** `POST /next` and `POST /pause` always start the default agent; native Home lets the person pick one on each of those buttons, and that goes away with native Home.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js`, `home/live.js`, `home/live.test.js`, `home/track.test.js`, `home/start.test.js`, `home/server.test.js`.

**Interfaces:** gives `export const agentMenu(kinds, def = null)` in `page.js` and a sixth parameter `extra = ""` on `post`. Takes `core.step(find, { ..., agent })` and `core.pause(find, { ..., agent })` from `herdr/mods/forge/actions.js` (`async pause(find, {...})` and `async step(find, {...})`, near lines 111 and 121): `agent` is an entry `{ key, name, run, installed }` of the agent list, or `null` for the default. Do not change that file.

**Steps, test first:**

1. Tests. `home/fake.js` `seed` installs two kinds (claude and codex) and records each start in `f.opened` as `{ folder, argv, task }`.
   - `home/track.test.js`: `POST /pause` with `{ ...from, agent: "codex" }` opens one agent whose `argv[0]` is `"codex"`. `POST /pause` with `{ ...from, agent: "nope" }` and with no `agent` both open the same `argv` as today's test at line 80 (read that value from a run with no `agent`, and compare).
   - `home/start.test.js` (its `POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" })` at line 46 is the pattern): the same three cases for `/next`.
   - `home/track.test.js`: the Track page's body has, inside the form with `action="/next"` and inside the form with `action="/pause"`, `<details class="menu pick">` with `name="agent" value="claude"` and `name="agent" value="codex"`, and no radio there is `checked`.
   - `home/start.test.js`: `GET /` has the menu inside the `action="/next"` form, has none inside the `/refresh`, `/archive`, `/retry` and `/focus` forms, and still contains `name="forge-refresh"` (the menu's radios do not stop the reload tag). With one installed kind the body has no `menu pick`: make a fresh setup, and call `f.store.set("forge.agents", { "": [{ key: "claude", name: "Claude Code", run: ["claude"], installed: true }] })` before the first request (`core.agentList(null)` reads that key).
   - `home/live.test.js`: a page where `document.querySelector("details.menu.pick[open], .pick input:checked")` gives an object is busy: on `changed`, `main` is not replaced and the pill shows. Add that selector to the fake `doc.querySelector` map behind a new `page()` option `picking = false`.
   - `home/server.test.js`: `GET /start` still has its named menu with `id="ag0"` and one radio `checked`.
2. `home/page.js`:
   - `post` becomes `(action, fields, label, cls = "", html = null, extra = "")` and puts `${extra}` between `</button>` and `</form>`. `extra` is HTML that is already safe.
   - Add, above `startPage`'s function:
     ```js
     // The agent menu: radios in a <details> (no <select>: each browser draws its own arrow on one). def: the kind picked first; then the picked name shows on the button
     // through :has(), and the page may hold one such menu (the ids). With no def it is a bare ▾ with nothing picked, for a row's step and Pause: a form sent with
     // no pick starts the default agent. ponytail: the bare menu opens downward (.pop.down.r); a row at the foot of the page, or the Track rail (it scrolls), can need a scroll to see it.
     export const agentMenu = (kinds, def = null) => {
       const opt = (a, i) => `<label class="opt"><input type="radio" name="agent"${def ? ` id="ag${i}"` : ""} value="${esc(a.key)}"${a.key === def?.key ? " checked" : ""}> ${esc(a.name)}</label>`;
       if (!def) return `<details class="menu pick"><summary class="btn icon" title="Run with another agent" aria-label="Run with another agent">${icon("chevron-down")}</summary><div class="pop down r">${kinds.map(opt).join("")}</div></details>`;
       return `<details class="menu"><summary class="btn" title="Run with another agent">${kinds.map((a, i) => `<span class="s${i}">${esc(a.name)}</span>`).join("")}${icon("chevron-down")}</summary><div class="pop">${kinds.map(opt).join("")}</div></details><style>${kinds.map((_, i) => `.menu:has(#ag${i}:checked) .s${i}{display:inline}`).join("")}</style>`;
     };
     ```
     The Start page's `const agents = ...` line becomes `const agents = agentMenu(kinds, def);`. Its HTML must not change (the test of step 1 holds it).
   - CSS: `.pop.down.r{left:auto;right:0}` and `form:has(>.menu.pick){display:inline-flex;gap:4px;align-items:center}`.
   - `typing`: the bare menu must not count as a field to type in, or Home loses its reload tag. Its `replace` becomes `html.replace(/<details class="(?:reply|menu pick)">.*?<\/details>/gs, "")`.
   - `youify` (line 179) changes only the first `<button` or `class="btn"` of a row's actions. The step's `<button>` comes before the menu's `class="btn icon"`, so it still gets `you`. Keep that order.
3. `home/server.js`, inside `createApp`:
   - `const pick = () => { const k = kindsNow(); return k.length > 1 ? agentMenu(k) : ""; };` and `const picked = (form) => kindsNow().find((a) => a.key === form.get("agent")) ?? null; // null: the loader core picks (the track's own agent first)`. Import `agentMenu` from `./page.js`.
   - `actions`: `post(a.post, { ...a.fields, ...extra }, a.label)` becomes `post(a.post, { ...a.fields, ...extra }, a.label, o.step?.kind === "remove" ? "nokey" : "", null, a.post === "/next" ? pick() : "")` (the fourth argument is the `nokey` class that Task 2 put there: keep it).
   - `trackView`: the Pause `post("/pause", { ...at, branch: it.branch }, "Pause → issue", "secondary")` gets `, null, pick()` as its fifth and sixth arguments.
   - `POST /pause`: `core.pause(..., { branch: form.get("branch") ?? "", agent: picked(form), on: null, call })`.
   - `POST /next`: `core.step(find, { label, branch: form.get("branch") ?? "", agent: picked(form), on: null, call, script })`.
   - `home/live.js` `busy`: it starts `!!document.querySelector("details.reply[open]")`; make that `!!document.querySelector("details.reply[open]") || !!document.querySelector("details.menu.pick[open], .pick input:checked")`, with the comment `// an agent picked on a row is lost to a swap, as typed text is`. (`home.js` has its own `busy` for the keys, from Task 2: it already counts an open menu and must not count a checked pick. Say in a comment on each that the other exists.)
   - `trackView` has `stepForm.startsWith("Started")`: a started step is still the bare text `Started`, so nothing changes there.

**Verify:** `node --test home/track.test.js home/start.test.js home/server.test.js home/focus.test.js home/live.test.js`

## Task 5
**The rules file says what was added**

**Exists because:** `home/AGENTS.md` is what the next agent reads before a change under `home/`; without these lines it removes the `typing` exception or the `forge-count` marker as dead code.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `README.md`.

**Steps:**

1. In `home/AGENTS.md`, add one paragraph after the paragraph that starts "The server keeps no page state between taps." It says, in the file's own plain style:
   - Keys: `homeKey` in `home.js` is the rule (pure, tested in `home.test.js`); the listener runs only on a page with `[data-row]` rows; `rowHtml` puts `data-row` (the row's key) and `data-lane` on each row; the selection is `sessionStorage["forge.cur"]`; `live.js` sends the document event `forge-swap` after a swap and `home.js` marks the row again; Enter never runs in the Done lane and never presses Archive, Try again or a `nokey` button ("Remove worktree"); a focused link, button or summary keeps its own keys.
   - Title: `homeTitle` in `page.js`; a page whose count is not known carries `<meta name="forge-count" content="unknown">` and `live.js` then keeps the title it has; `live.js` fetches on every `changed`, sets the title, and only then holds the swap back for a busy field.
   - Links: `--link <name>=<address>` on `server.js` and `scripts/install-home.sh` (`linksOf`); the server reads nothing from the other Home; `scripts/install.py` hands the held links back on a rerun (`home_links`).
   - Agent picker: `agentMenu` in `page.js`; the bare one (`menu pick`) is in each `/next` form and the Pause form when more than one kind is installed; `typing` leaves it out so Home keeps its reload tag; an open or picked menu holds a live swap back (`busy` in `live.js`); `/next` and `/pause` find the form's `agent` in `kindsNow()` and an unknown or missing value is `null`, the loader core's own pick.
2. In the same file, the sentence "Always on: `scripts/install-home.sh [--allow <tailscale login>] [--port <n>] [--name <tailnet name>]`" gets ` [--link <name>=<address>]...` after `[--name <tailnet name>]`.
3. In `README.md`, find the place that documents `scripts/install-home.sh` (`grep -n install-home README.md`). If it lists the script's flags, add `--link <name>=<address>` with one line: "a link in Home's bar to the web Home of another machine". If it lists no flags, change nothing there.

**Verify:** `grep -q 'forge-swap' home/AGENTS.md && grep -q 'forge-count' home/AGENTS.md && grep -q -- '--link <name>=<address>' home/AGENTS.md && grep -q 'agentMenu' home/AGENTS.md && bash hooks/glossary.test.sh home/AGENTS.md`

## Not in this plan

- The delete of native Home and the move of `load.js`, `model.js`, `actions.js`, `design.js` and the icons to `home/`: the second change, with its own design (#633).
- One page for every machine, a macOS notification, Herdr's own Remove worktree dialog, "Open tab" for a run with no agent, keys on the Track page and Backlog: cut in the design.

# Plan: all Lucide icons for a repository, in a picker that shows them

**Goal:** a repository can have any Lucide icon, and the picker in Settings shows the pictures.

**Design:** `docs/decisions/2026-12-31-full-lucide-icon-picker.md`

**Branch:** `feat/bring-in-a-more-complete-icon-set-maybe`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs --require && bash hooks/glossary.test.sh`

Follows: one explicit route for each vendor file and a pinned sha256 (`home/server.js`, the `htm-preact.mjs` route; `home/app.test.js`, "the vendor file is the one a person reviewed"); `docs/decisions/2026-12-22-home-redesign.md` (icon by name, `icon:` line); `docs/decisions/2026-12-25-home-settings.md` (one Save, changed fields only). Lessons: "ask `document.elementFromPoint` what a tap on each control hits"; "A size that stands for a phone needs touch emulation too"; "a task that edits `home/AGENTS.md` or a `home/docs/*.md` file names `node --test home/load.test.js` in its Verify".

## Task 1

**Home knows every Lucide icon**

**Exists because:** `icon: rocket` is refused today: only 12 names have a drawing.

**Model:** sonnet

**Files:** `home/vendor/lucide.json` (already in the worktree, not committed: do not make it again or edit it), `home/app/icons.js`, `home/model.js`, `home/server.js`, `home/app/main.js`, `home/model.test.js`, `home/api.test.js`, `home/app.test.js`, `home/THIRD_PARTY_NOTICES.md`, `home/docs/lists.md`, `home/docs/server-and-safety.md`, `home/docs/design.md`, `home/AGENTS.md`, `skills/README.md`.

**Interfaces given to Task 2:** from `home/app/icons.js`: `REPO_ICONS` (the 12 names), `iconByName(path)` (the pick by folder name), `addArt(art)` (takes `{ name: markup }` or undefined), `isRepoIcon(name)`. `GET /vendor/lucide.json`: `{ name: [markup, "search words"] }`. `GET /api/settings` gains `icons: { path: name }` for each repo and folder, and `art`; `GET /api/settings/repo` gains `art` for its own `values.icon`. `art` is left out when empty.

**Steps**

1. Tests first.
   - `home/app.test.js`: a test "the Lucide file is the one a person reviewed, and holds only drawings": sha256 of `home/vendor/lucide.json` is `f65b5942b4fe1e50660d45a330dc2aa647fa36933bd895e70a3676b6973377ea`; each name matches `/^[a-z0-9-]+$/`; each markup matches `/^(<(path|rect|circle|line|ellipse|polyline)( (d|x|y|width|height|rx|ry|cx|cy|r|x1|x2|y1|y2|fill|points)="[^"<>&]*")+\/>)+$/`; `REPO_ICONS` are all in it. The route `/vendor/lucide.json` answers 200 with `application/json; charset=utf-8`. A test for `addArt`: it adds a new name, never overwrites a name that `ICONS` has (`search`), takes `undefined`, and `isRepoIcon` is true for the 12 and for added names, false for `logo`. Delete from `ICONS` what the test added.
   - `home/model.test.js`, the `repoIcon` test: `icon: rocket` now gives `rocket`. In the fallback list replace `rocket` with `nope`, and add `icon: logo`, `icon: s-you`, `icon: constructor`: each gives `hammer`.
   - `home/api.test.js`: in "a repository's icon line is read for each repository", the first repository has `icon: rocket`, so it is `rocket` in both reads, and the answer has `art` with exactly the key `rocket`. In "GET /api/home sends only what a page reads" the keys stay as they are: no `art` when each icon is one of the 12. Add: `GET /api/start` and `GET /api/track` with a `rocket` repository carry `art.rocket`. In `home/server.test.js` or `home/api.test.js`: `GET /api/settings` has `icons` with the name for each repo and folder path and `art.rocket` for a `rocket` one; `GET /api/settings/repo` of it has `art.rocket`, and no `art` for `icon: anchor`, for no icon and for `icon: nope`.
2. `home/app/icons.js`, after `ICONS`:

```js
// The icons a repository gets by its name. The order is part of the pick: a change here moves the icons of the repositories with no `icon:` line. The person can choose any other icon of Lucide.
export const REPO_ICONS = ["box", "book-open", "layers", "hammer", "chart-column", "leaf", "app-window", "key-round", "flask-conical", "blend", "anchor", "funnel"];
export const iconByName = (path) => REPO_ICONS[[...path.split("/").pop()].reduce((h, c) => (h * 31 + c.codePointAt(0)) >>> 0, 0) % REPO_ICONS.length];
// The rest of Lucide (vendor/lucide.json) is too large for each load: an answer carries the drawings that its repositories use (`art`), and the open picker reads the file. A name that Home draws itself (search, list, settings) keeps Home's drawing, in the picker too.
const lucide = new Set(REPO_ICONS);
export const addArt = (art) => { for (const [name, markup] of Object.entries(art ?? {})) { lucide.add(name); if (!Object.hasOwn(ICONS, name)) ICONS[name] = markup; } };
export const isRepoIcon = (name) => lucide.has(name);
```

3. `home/model.js`: delete the `REPO_ICONS` array, its two comments and the old `repoIcon`. Import `REPO_ICONS` and `iconByName` from `./app/icons.js`, `readFileSync` from `node:fs`, and write:

```js
// Every icon of Lucide: name -> [markup, search words].
const LUCIDE = JSON.parse(readFileSync(new URL("./vendor/lucide.json", import.meta.url), "utf8"));
export { REPO_ICONS };
// A repository's icon: the exact line `icon: <name>` of its dev-loop file when Lucide has the name, else the one the base name of its folder picks (path; not its label, which gets longer when two folders share a name).
export const repoIcon = (path, text = null) => setting(text, "icon", Object.keys(LUCIDE)) ?? iconByName(path);
// The answer with the drawings of the icons that app/icons.js may not have. Markup comes only from the vendored file, never from a repository or another machine.
export const withArt = (data, names) => {
  const art = Object.fromEntries(names.filter((n) => Object.hasOwn(LUCIDE, n) && !REPO_ICONS.includes(n)).map((n) => [n, LUCIDE[n][0]]));
  return Object.keys(art).length ? { ...data, art } : data;
};
```

   Compute `Object.keys(LUCIDE)` once as a constant. The head comment of `model.js` says "Pure derivation": keep it, the file is a constant.
4. `home/server.js`: wrap only at the answer, never inside `homeData` or `trackData` (their text is the digest of the streams).
   - `/api/home`: `const data = await homeData(…)`, then `JSON.stringify(withArt(data, data.repos.map((r) => r.icon)))`.
   - `/api/start`: the same with `startData(v)`. `/api/track`: `withArt(data, [data.t?.repo?.icon])`.
   - `/api/settings` (no error): beside `push`, `icons`: for each path of `r.repos.map((x) => x.path)` and `r.folders`, `repoIcon(path, text)` with `text` from `loopText(path)`, read together with `Promise.all`, each raced with 1 s (`Promise.race`; then the name picks), so a folder that hangs never holds the page (test it with a read that never ends); then `withArt(answer, Object.values(icons))`. `/api/settings/repo` (no error): `withArt(r, [r.values?.icon])`. A POST answer does not change.
   - The route `GET /vendor/lucide.json` beside the `htm-preact.mjs` route, content type `application/json; charset=utf-8`.
5. `home/app/main.js`: import `addArt` from `./icons.js`; call it right after `r.json()` in `loadHome` (`addArt(home.art)`), `loadTrack` and `loadStart` (`addArt(data?.art)`), before any early return.
6. Docs. `home/docs/lists.md`: the icon sentence names Lucide's names and the 12 of the pick. `home/docs/server-and-safety.md`: a bullet for `vendor/lucide.json` in the vendor list (made from `lucide-static` 1.98.0, sha256 and allowed elements held by `app.test.js`, since `Icon` sets it as HTML; markup never comes from a repository or another machine). `home/docs/design.md`: the notices sentence names the file. `home/AGENTS.md`, Settings API: `icons` and `art`. `skills/README.md`, the `icon` row: any Lucide name (https://lucide.dev/icons), chosen in Home's Settings; with no line or another name the folder's name picks one of 12. `home/THIRD_PARTY_NOTICES.md`, the Lucide section: `vendor/lucide.json` is every icon of `lucide-static` 1.98.0, unchanged drawings, from `icon-nodes.json` (each node as one element) and `tags.json` (joined by a space), names sorted, one icon on a line. Run `bash hooks/glossary.test.sh` for the words.

**Verify:** `node --test home/app.test.js home/model.test.js home/api.test.js home/server.test.js home/start.test.js home/track.test.js home/settings.test.js home/load.test.js && bash hooks/glossary.test.sh`

## Task 2

**The picker shows the icons**

**Exists because:** the picker is a menu of 12 names: a person cannot see an icon, and cannot reach the others.

**Model:** sonnet

**Files:** `home/app/settings.js`, `home/settings-page.js` (CSS), `home/settings-page.test.js`, `home/layout-check.mjs`, `home/AGENTS.md`.

**Interfaces taken:** `REPO_ICONS`, `iconByName`, `addArt`, `isRepoIcon` from `home/app/icons.js`; `GET /vendor/lucide.json` (`{ name: [markup, "search words"] }`); `icons` and `art` of `GET /api/settings`; `art` of `GET /api/settings/repo`. `Icon` from `./views.js` draws a name and is the only way to draw one: a test refuses any other code in `app/` that sets HTML.

**The look:** `docs/decisions/2026-12-31-full-lucide-icon-picker-mockup/picker.html` (closed, open, search, phone).

**Steps**

1. Test first, in `home/settings-page.test.js`: `iconHits(set, text)` with a small set. `""` gives each name in order; `"launch"` finds `rocket` by its search words; `"Rocket "` finds it by name (case and spaces do not count); `"api"` finds an icon whose search words hold `API` (some have capitals); two words must both match (name or search words); `"zzz"` gives `[]`. Names that contain the text come before those that match only by search words.
2. `home/app/settings.js`: delete the `icons` map and the `<details>` with the icon `field`. Add:

```js
export const iconHits = (set, text) => {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const hits = Object.keys(set).filter((name) => words.every((w) => name.includes(w) || set[name][1].toLowerCase().includes(w)));
  return words.length ? [...hits.filter((n) => words.every((w) => n.includes(w))), ...hits.filter((n) => !words.every((w) => n.includes(w)))] : hits;
};
let lucide = null; // every icon, read when a picker opens first
function IconPicker({ path, value, set }) {
  const [open, setOpen] = useState(false), [text, setText] = useState(""), [failed, setFailed] = useState(""), [, drawn] = useState(0);
  const now = isRepoIcon(value) ? value : iconByName(path), hits = lucide && iconHits(lucide, text), search = !!text.trim();
  const read = async () => {
    setFailed("");
    try {
      const r = await fetch("/vendor/lucide.json");
      if (!r.ok) throw new Error("Home answered " + r.status + ".");
      const all = await r.json();
      addArt(Object.fromEntries(Object.entries(all).map(([name, [markup]]) => [name, markup])));
      lucide = all;
      drawn((n) => n + 1);
    } catch (e) { setFailed(e instanceof TypeError ? "Home did not answer." : e.message); }
  };
  const cells = (names) => html`<div class="igrid">${names.map((name) => html`<label key=${name} title=${name}><input type="radio" name="repo-icon" aria-label=${name} checked=${name === value} onChange=${() => set(name)} /><${Icon} name=${name} /></label>`)}</div>`;
  return html`<div class="setting"><span>Repository icon in Home<small>${isRepoIcon(value) ? "Shown beside the repo’s name in Home." : "Chosen from the repo’s name."}</small></span>
      <span class="inow"><${Icon} name=${now} /><b>${now}</b>${button(open ? "Close" : "Change", () => { setOpen(!open); if (!open && !lucide) read(); })}</span></div>
    ${open && html`<div class="ipick" onKeyDown=${(e) => { if (e.key === "Enter" && e.target.tagName === "INPUT") e.preventDefault(); }}>${failed ? html`<div class="snote" role="alert">The icons could not be read. ${failed} ${button("Try again", read)}</div>` : !lucide ? html`<p role="status">Reading the icons…</p>` : html`
      <input type="search" aria-label="Find an icon" placeholder="Find an icon, for example rocket or mail" value=${text} onInput=${(e) => setText(e.target.value)} />
      ${search ? cells(hits) : html`<h3>Used when you choose none</h3>${cells(REPO_ICONS)}<h3>All icons</h3>${cells(hits.filter((n) => !REPO_ICONS.includes(n)))}`}
      <p role="status">${search ? hits.length + (hits.length === 1 ? " icon matches." : " icons match.") : Object.keys(lucide).length + " icons from Lucide."}</p>`}
      ${value && button("Choose from repo name", () => set(""))}</div>`}`;
}
```

   `useState` comes from `../vendor/htm-preact.mjs`. The buttons made by `button()` are `type="button"` already. Enter in the search field or on an icon must not send the form; on a button it must press the button. A saved name that Lucide does not have draws the icon by name, as Home does.
3. In `hooks`, where the `<details>` was: `<${IconPicker} path=${path} value=${v.icon} set=${(s) => edit("icon", s)} />`. `hooks` gets `path` as its fourth argument and `repoFields` as its last one; the caller in `editor` has `path`. With `setup` there is no picker, as now.
4. In `load`: `addArt(state.art)` after `state` was read, `addArt(repo.art)` after `readRepo`; the same in `checkLatest` for `latest.art`. The rail (`links` in `draw`) draws `state.icons?.[path] ?? iconByName(path)` of that row's own path in place of `box`, also for a folder that is not set up yet (its link starts `?add=found`): give each entry of `repos` its path, and keep no icon on the General links and on Add repo. The phone's `<select>` cannot draw an icon: it stays. In `submit`, after a save of a repository that worked with no pull request (`r.pr`) and with `icon` in the changes, set `state.icons = { ...state.icons, [path]: isRepoIcon(draft.icon) ? draft.icon : iconByName(path) }` before the draw, so the rail follows at once.
5. CSS in `home/settings-page.js`: `.inow` (flex, gap 10px, centred, `min-width:0;max-width:100%`), its icon and its button `flex:none` and the button's words on one line, its `b` may break anywhere (the longest name is `chevrons-left-right-ellipsis` or longer); `.settings .i{width:20px;height:20px;flex:none}` unless a rule has it; `.ipick{padding:14px 0}`; its search field full width; `.igrid` (grid, `repeat(auto-fill,minmax(44px,1fr))`, `max-height:276px`, `overflow:auto`); its `label` (relative, centred, 44px high, radius 7px, pointer; hover and `:has(:checked)` get `var(--f-hi)`, checked also a 2px `var(--f-ink)` outline at offset -2px, `:has(:focus-visible)` the `var(--f-focus)` outline); its radio lies over the whole label (`position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer`), so a tap hits it. Under 760 px `.setting` is a column: the icon row stays readable, and the button is not squeezed. A media rule there gives inputs `min-height:44px` but not radios.
6. `home/layout-check.mjs`, in `settingsWalk` after "save after comparing" and its values check, for 390 (mobile and touch emulation as other phone walks do) and 1280: open `?repo=/r/forge`; the rail draws the icon of the repository (at 1280); press Change; wait for more than 2,000 radios; each of the first 12 labels is at least 44 x 44 px and `document.elementFromPoint` at its middle is its radio; no sideways overflow; type `launch` in Find an icon; tap `rocket` with a click at its middle; the row says `rocket` with a drawing that is not empty; take `settings-icons-<width>.png` when `shots`; save, go through the review page if there is one, and `seeded.settings.saved.values` is `{"icon":"rocket"}`. Also once: with the network request for `/vendor/lucide.json` blocked (`Network.setBlockedURLs`), Change shows Try again; unblock, press it, and the icons come. The walk's fake `settingsResponse` must answer as the server does: `icons` (`/r/forge`: `rocket` once saved, else `hammer`) and `art`. Right after that save and with no load, the rail's drawing for the repository at 1280 is Lucide's rocket. With `icon: chevrons-from-axis-dashed-horizontal`, or the longest name in the file, saved: at 390 nothing overflows sideways and Change is inside the screen and hit at its middle. Focus an icon's radio and press Enter: nothing is posted. Then a fresh load of `/`, `/start?repo=/r/forge`, a track of `/r/forge` and `/settings?repo=/r/forge` with `icon: rocket` in its dev-loop text (the seeded app's own answer for Home, Start and Track; the fake for Settings), with no picker opened: each repository icon's `innerHTML` is not empty and draws the rocket of `home/vendor/lucide.json`. This is the only proof of the `addArt` calls in `main.js`: take one out once and see it fail. Take the fix out once (for example `opacity:0` radio with no `inset`) and see the walk fail, then put it back.
7. `home/AGENTS.md`, Settings page: one bullet: the picker reads `vendor/lucide.json` only when it opens, and a drawing reaches the page only through `addArt`.

**Verify:** `node --test home/settings-page.test.js home/app.test.js home/design.test.js home/load.test.js && node home/layout-check.mjs --part interactions --require`

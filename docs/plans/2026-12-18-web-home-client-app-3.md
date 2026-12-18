# Web Home client app, stage 3: Release and Roll back on their own origin

**Goal:** A Release now or Roll back answer can be given only on a plain page with no script, served from a second origin (two more ports of the same server). The app's origin links to that page and can no longer answer those two choices. So a script in the app (a vendor file that turned bad, from stage 4 on) cannot read the release code, cannot type it, and cannot use a code it tricked out of the person. This is stage 3 of six in the design.

**Design:** `docs/decisions/2026-12-18-web-home-client-app.md`

**Branch:** `feat/web-home-client-app-3`

**Verify the whole feature:** `node --test home/*.test.js && bash scripts/install-home.test.sh && python3 scripts/install.test.py && node home/layout-check.mjs`

Followed: `home/AGENTS.md` (the lock list: every control with its threat; "A POST never trusts a path, a command or an argument list from a form"; "The server keeps no page state between taps"), `docs/decisions/2026-12-06-web-home.md` ("Two ports, because nothing documented tells a proxied request from a local one"), `docs/decisions/2026-12-15-home-clarity-redesign.md` (the release code, #629), `docs/learnings.md` line 702 (a control missing from the lock list gets removed later: every new control goes into the list with its threat). The gate tests in `home/server.test.js` ("gate" with `names` and `origins`, and the `serve({ port: 0, ... })` test) and the release tests in `home/answer.test.js` (`relSetup`, `hidden`, `plus`) are the patterns. This branch changes nothing under `engine/`.

Words used below. **App origin:** the two ports Home has today (local port P, tailnet port P+1). **Release origin:** the new ports, each an app port plus 2 (local P+2, tailnet P+3). **A release choice:** a pick of exactly `Release now` or `Roll back` on a request that has `release` set (the same test `answer` in `home/actions.js` uses for the release code).

Rules for every task: use the words of `GLOSSARY.md`. No commit trailer and no AI attribution. Read `home/AGENTS.md` before a change under `home/`.

## Task 1
**The loader core answers a release choice only when told the tap came from the release origin**

**Exists because:** the rule must live where the request is read again from the engine (`answer` in `home/actions.js`), not in a route: a route that forgets the check would let the app origin release.

**Model:** sonnet

**Files:** `home/actions.js`, `home/model.js` (two message constants), `home/answer.test.js`, and any other `home/*.test.js` that sends a release choice through `core.answer` or `POST /answer` (find them: `grep -ln "Release now\|Roll back" home/*.test.js`).

**Interface it gives:** `core.answer(id, input, opts)` reads a new `opts.release` (boolean; absent means false). Results are unchanged except two new refusals.

**Steps, test first:**
1. `home/answer.test.js`, beside the release-code tests (`relSetup`): add tests that call the loader core directly (`f.core.answer`), with a release request as `relSetup` seeds it:
   - `answer("rel1", { picks: ["Release now"] }, { on: null, call, confirmed: null, code: null })` (no `release`) → `{ refused: RELEASE_ELSEWHERE }`, and no `muster` call was made (check the fake's calls as the neighbouring tests do).
   - the same with `release: true` → a `confirm` with `code: true` (as today).
   - on a request that is not a release (seed a plain question with choices as other tests in the file do): with `release: true`, a pick → `{ refused: RELEASE_ONLY }`; and a typed note `{ text: "x" }` with `release: true` → `{ refused: RELEASE_ONLY }`.
   - a release request's other choice (read `seed(f, { release: true })` in `home/fake.js` for the choices of `rel1` and use its choice that is not `Release now`) with `release: true` → `{ refused: RELEASE_ONLY }`, and without `release` → answered as today.
2. Run `node --test home/answer.test.js` and see them fail.
3. `home/model.js`: next to `RELEASE_CODE`, export
   `export const RELEASE_ELSEWHERE = "Release now and Roll back are answered on the release page. Nothing ran.";`
   `export const RELEASE_ONLY = "Only Release now and Roll back are answered on the release page. Nothing ran.";`
   Import both in `home/actions.js`.
4. `home/actions.js`, `answer`: add `release = false` to the options it destructures. In `look`, compute `const moves = !!(q.release && (label === "Release now" || label === "Roll back"));`, define `ask` as `moves && !!A.checkCode` (same value as today), and return `moves` too. Then:
   - right after `if (typeof input === "function") input = input(q);`: `if (release && !input.picks) return { refused: RELEASE_ONLY };`
   - right after `const first = look(q, m);` and before `if (first.stop) return first.stop;`: `if (first.moves !== !!release) return { refused: first.moves ? RELEASE_ELSEWHERE : RELEASE_ONLY };`
   The second read (`again`) needs no new check: a token that differs already stops it.
5. Existing tests that now get the refusal, two kinds:
   - Tests that call the loader core directly (`home/load.test.js`, the block near lines 492 to 538 that calls `L.answer("rel1", …, e.o)` with `Release now` or `Roll back`): add `release: true` to the options they pass (`e.o`). These stay real tests of the release path.
   - Tests that go through the app's `POST /answer` in `home/answer.test.js` (the "hand-made q0 Release now asks first" test near line 200, the release-code flow near lines 212 to 235, and the changed-request flow near lines 293 to 314), and any in another file that `grep -ln "Release now\|Roll back" home/*.test.js` finds: Task 3 moves that flow to the release origin. In this task, mark only these with `{ todo: "moves to the release origin in the next task" }` (node:test's `todo` option), and list them in your report.
6. Run `node --test home/*.test.js`: nothing fails except tests marked `todo`.

**Verify:** `node --test home/answer.test.js home/engine-answer.test.js home/load.test.js`

## Task 2
**The server listens on the release origin and tells the app which origin a request came on**

**Exists because:** a browser separates pages by origin, and a port is part of an origin; without ports of its own the release page would share the app's origin, where any script could read it.

**Model:** sonnet

**Files:** `home/server.js`, `home/server.test.js`.

**Interfaces it gives:** `serve()` returns four servers when `allow` is given, else two, in this order: local app, [tailnet app], local release, [tailnet release]; put the release servers also in a new returned field `release` (an array) so a caller need not count. The request object that `handler` gives the app gains `release` (true on a release server) and `other` (the base address of the other origin for this request: on an app server the release origin, on a release server the app origin; no trailing slash). The exported constant `RELEASE_CSP` is exactly `default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`.

**Steps, test first:**
1. `home/server.test.js`, next to the test that calls `serve({ port: 0, allow: ["Me@Example.com"], origin: "https://m.example.ts.net:8802", app })`: 
   - with `allow`: `s.servers.length === 4`, `s.release.length === 2`, every address is `127.0.0.1`; without `allow`: 2 and 1.
   - with a stub `app` that returns `{ status: 200, body: JSON.stringify({ release: req.release, other: req.other }) }`: a GET to the local app port with `host: 127.0.0.1:<app port>` gives `release: false` and `other: "http://127.0.0.1:<local release port>"`; a GET with `host: localhost:<app port>` gives `other: "http://localhost:<local release port>"`; a GET to the local release port with its own host gives `release: true` and `other: "http://127.0.0.1:<app port>"`, and its answer's `content-security-policy` equals `RELEASE_CSP`; the app port's answer keeps `CSP`.
   - the tailnet pair, with `port: 0` the ports are random, so test the address rule as a pure function: export `otherOrigin(origin, by)` from `server.js` and assert `otherOrigin("https://m.example.ts.net:8802", 2) === "https://m.example.ts.net:8804"`, `otherOrigin("https://m.example.ts.net:8804", -2) === "https://m.example.ts.net:8802"`, and that `otherOrigin("https://m.example.ts.net", 2)` throws `--origin needs a port`.
   - gate on the local release port: a GET with the app port's `host` is 403 ("Wrong address."); a POST with `origin: http://127.0.0.1:<app port>` is 403 ("Wrong origin."); a POST with the release port's own origin reaches the app. The tailnet servers also listen on `127.0.0.1` (reach them at `http://127.0.0.1:<port>`: the tailnet app is `s.servers[1]`, the tailnet release is `s.release[1]`) and need the header `tailscale-user-login: me@example.com`. Their allowed origins come from the `origin` option, not from the random ports: on the tailnet release server, a request with no `tailscale-user-login` is 403; a POST with `origin: https://m.example.ts.net:8802` (the app's) is 403; a POST with `origin: https://m.example.ts.net:8804` reaches the app, and the app sees `release: true` and `other: "https://m.example.ts.net:8802"`. On the tailnet app server the app sees `other: "https://m.example.ts.net:8804"`.
2. Run `node --test home/server.test.js` and see them fail.
3. `home/server.js`:
   - Add `export const RELEASE_CSP = "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'";` beside `CSP`, with a comment: the release page runs no script, loads only Home's own CSS, posts only to itself and is framed by nobody.
   - Add `export const otherOrigin = (origin, by) => { const u = new URL(origin); if (!u.port) throw new Error("--origin needs a port"); u.port = String(Number(u.port) + by); return u.origin; };`
   - `handler(app, opts)`: use `opts.release ? RELEASE_CSP : CSP` in both places that set the header (`send` and the event-stream head). Build `req` with two more fields: `release: opts.release === true`, and `other: opts.tailnet ? opts.other : \`http://${String(request.headers.host ?? "").split(":")[0]}:${opts.otherPort}\`` (on a local server `gate` has already checked that `host` is one of the server's own names, so the host part is `127.0.0.1` or `localhost`). `req` is built before the `gate` call: set `req.release` when it is built and assign `req.other` on the line after the `gate` check passed.
   - `serve`: after the app servers listen, make the release servers the same way. Local release: opts `{ tailnet: false, allow: [], names: [], origins: [], release: true, otherPort: <local app port> }`, listening on `port === 0 ? 0 : port + 2`, then fill its `names` and `origins` from its own port as the local app server does; set `local.otherPort` to the local release port. Tailnet release (only when `allow.length`): opts `{ tailnet: true, allow: <the same list>, names: [], origins: [otherOrigin(origin, 2)], release: true, other: origin }`, listening on `port === 0 ? 0 : port + 3`; give the tailnet app server's opts `other: otherOrigin(origin, 2)`. Keep the order of `servers` given above (the startup line reads `servers[1]` as the tailnet app port) and return `release`.
   - The command line at the foot of the file: the port check becomes `port > 65532` with the message `--port must be 1 to 65532`; when `allow.length`, call `otherOrigin(origin, 2)` inside the existing `try`/`fail` style so a `--origin` with no port ends with its message and exit 2; add to the startup line `; Release and Roll back on port <s.release[0]'s port>` and, with `allow`, ` and the tailnet port <s.release[1]'s port>`. Wrap the `await serve(...)` call so a failed listen (a port in use) ends with `fail("web Home could not listen: " + e.message)` and not a stack trace.
4. In this task the app does not read `req.release` yet: a release server answers every route like an app server, but with `RELEASE_CSP`. Task 3 closes that. Say so in a comment above the release servers that Task 3 will delete.

**Verify:** `node --test home/server.test.js`

## Task 3
**The release page, its two routes, and the link to it**

**Exists because:** without the page nobody can release at all after Task 1; and without the route limit a release server would serve the whole app on the second origin.

**Model:** sonnet

**Files:** `home/server.js`, `home/page.js`, `home/answer.test.js`, `home/server.test.js`, `home/track.test.js` (if it draws a release request), `home/layout-check.mjs`.

**Interfaces it takes:** `req.release`, `req.other` (Task 2); `core.answer(..., { release })`, `RELEASE_ONLY` (Task 1). **It gives:** `releasePage({ title, text, fields, label, back, code, said })` and a third parameter of `requestBlock(q, repo, releaseBase = "")` and of `askUnder(lane, row, repo, releaseBase = "")` in `home/page.js`.

**Steps, test first:**
1. Tests. In `home/answer.test.js`, the request helpers `rq`/`POST` build the app's request object; add a way to set `release: true` and `other` on it (for example `{ ...POST("/answer", body), release: true, other: "http://127.0.0.1:8801" }`, and `other: "http://127.0.0.1:8803"` on app-origin requests). Un-todo the tests Task 1 marked and move their flow to the release origin:
   - App origin, Home with a release request: the Answer block has `<a class="btn` … `href="http://127.0.0.1:8803/release?id=rel1&amp;repo=…&amp;pick=Release+now"` (assert on the decoded parts: the base, `/release?`, `id=rel1`, `pick=Release%20now` or `pick=Release+now`), has no `<button` with `value="Release now"`, and still has a `<button` for the request's other choice.
   - App origin: `POST /answer` with `id=rel1&pick=Release+now` answers with the refusal `RELEASE_ELSEWHERE` in the page (through `gone`, as other refusals) and runs no `muster`.
   - Release origin: `GET /release?id=rel1&repo=/r&pick=Release+now` is 200; its body has `name="code"`, a `<form method="post" action="/answer">`, a hidden `confirmed`, hidden `id` and `pick`, a Cancel link whose `href` starts with `http://127.0.0.1:8801/`, no `<script`, no `<iframe`, and `<link rel="stylesheet" href="/home.css">`.
   - Release origin: posting that form's hidden fields plus `code=orchid-7` (use `hidden` and `plus`) is 200 (not a 303), runs `muster` with `["decisions","answer","rel1","--choice=Release now"]`, and its body has the engine's answer text and a link back whose `href` starts with `http://127.0.0.1:8801/`. A later `GET /` on the app origin shows no toast for it (the result was shown on the release page).
   - Release origin, wrong code (`relSetup("wrong")`): 200, body has `Wrong release code. Nothing ran.` and a link "Try again" back to the same `/release?…` address; no `muster decisions` call.
   - Release origin: `GET /`, `GET /backlog`, `GET /events`, `POST /reply`, `POST /start` are each 404 with a plain body; `GET /home.css` is 200; `GET /release` for a request that is not a release, or a `pick` that is not a release choice, is 200 with `RELEASE_ONLY` and no form; `GET /release` for an unknown id says the request is gone.
   - App origin: `GET /release` is 404. App origin: `POST /answer` with `id=rq3&q0=Release+now` (the hand-made form of the old "q0" test, on its release request) is refused with `RELEASE_ELSEWHERE` and runs nothing; that test keeps this one assertion and loses its confirm steps.
   - Release origin, while another action runs (hold one open as the file's "one action at a time" tests do, with their `gate` promise): the POST is 200 with the busy refusal's text on a release page, not a 303; and a later `GET /` on the app origin shows no toast from it.
   - Roll back: one test of the same GET and POST with `pick=Roll+back` on a request that offers it (seed as the existing Roll back test does, or as `confirmOf` in `home/model.js` needs).
2. Run `node --test home/answer.test.js home/server.test.js` and see them fail.
3. `home/page.js`:
   - `releasePage`: a plain page through `layout(title, body, "", true)` (its fourth argument `true` leaves out `/home.js`; check that it adds no other script) with no `dialog()`, no frame and no shade: `<div class="dlg small"><header class="bar"><h1>${esc(title)}</h1></header>…</div>`. With `fields` (a confirm): the same form `confirmPage` draws (`<form method="post" action="/answer">`, the hidden fields, the text, the `Release code` field when `code`, Cancel as a link to `back`, and the `danger` button with `label`); take the shared inner part out of `confirmPage` into one helper, `confirmForm({ text, action, fields, label, back, code })`, which returns the `<form>…</form>` both pages use, so the two cannot drift. With `said` instead of `fields` (a result or a refusal): `<div class="pad confirm">${said.title ? `<p><b>${esc(said.title)}</b></p>` : ""}${said.text ? `<p>${esc(said.text)}</p>` : ""}<div class="line">…links…</div></div>` where the links are `said.again` ("Try again", when given) and `back` ("Back to Home"). Every value through `esc`.
   - `requestBlock(q, repo = "", releaseBase = "")`: in the branch that draws one question's choices as buttons, when `q.release && releaseBase && (label === "Release now" || label === "Roll back")` and the choice is not the disabled `q.unready` one, draw a link in place of the button, outside or inside the form (a link in a form is fine): `<a class="btn ${rec ? "rec" : "outline"}" href="${esc(releaseBase + "/release?" + new URLSearchParams({ id: q.id, ...(typeof repo === "string" ? { repo } : repo), pick: label }))}">${esc(label)}</a>`, keeping the `title` hint. (`repo` is a string, or the Track page's place object with `repo`, `track` and `tab`: `repoField` shows both forms.) With no `releaseBase` the button stays, so a caller that does not know the base draws a button that the server refuses.
   - `askUnder(lane, row, repo = "", releaseBase = "")` passes it on. Find every caller of `requestBlock` and `askUnder` (`grep -n "requestBlock(\|askUnder(" home/*.js`): the Home page's `under`, and the Track rail's Answer block. Each must pass the base.
4. `home/server.js`, in `app(req)`:
   - Read `release` and `other` from `req` (default `false` and `""`). Pass `other` as `releaseBase` wherever the server calls `askUnder` or builds the Track rail (it reaches `page.js` through the view objects: follow `under:` in the `homePage` call and the Track page's call).
   - At the top of `app`, before any other route: `if (release) return releaseApp(req);`, and for the app origin: `if (path === "/release") return { status: 404, body: link("/", "Home") };`.
   - Add one helper inside `createApp`, next to `go`: `const homeOf = (get) => (get("track") ? go("/track", { repo: get("repo"), path: get("track"), tab: get("tab") }) : go("/", { repo: get("repo") })).headers.location;` (a path string). Read how `app` builds `place` and `home` today from `form`; if `home` is the same rule, make it use `homeOf` too, else leave `home` alone.
   - `releaseApp` (a function inside `createApp`, so it shares `core`, `call`, `act`, `go`, `homeOf` and the CSS). It never uses `gone`, `home` or the server's `said`: every outcome is a 200 release page. Read `act(fn, refuse)` to see how it calls its second argument when the server is busy or `fn` throws, and pass your own function there that returns the refusal page below: 
     - `GET /home.css` → the same answer as the app origin's route.
     - `GET /release` and `POST /answer`: both run `core.answer(id, { picks: [pick] }, { on: null, call, confirmed, code, release: true })`, where a GET reads `id`, `repo`, `track`, `tab`, `pick` from `query` with `confirmed: null, code: null`, and a POST reads them from `form` with `confirmed: form.get("confirmed")` and `code: form.get("code")`. Run the POST inside `act` as `POST /answer` does today (one action at a time); a GET needs no `act`: with `confirmed: null` a release choice can only come back as `confirm` or `refused`. If a GET ever comes back with neither (`r.done`), answer 500 with "Nothing should have run: tell the developer." (it cannot happen while `confirmOf` gives every release choice a text; the test in step 1 for a non-release pick covers the refusal path).
     - `const get = (k) => (method === "GET" ? query : form).get(k);` then `back = other + homeOf(get)` and `again = "/release?" + new URLSearchParams(` the non-empty ones of `id`, `repo`, `track`, `tab`, `pick` `)`.
     - `r.confirm` → `releasePage({ title: r.confirm.label, text: (r.confirm.again ? "This request changed. Nothing ran yet. " : "") + r.confirm.text, fields: { id, repo, track, tab, pick, confirmed: r.confirm.token } (leave out empty ones), label: r.confirm.label, back, code: r.confirm.code === true })`.
     - `r.refused` → 200 `releasePage({ title: pick, said: { text: r.refused, again }, back })` (leave `again` out when the refusal is `RELEASE_ONLY` or "That request is gone…").
     - done → 200 `releasePage({ title: pick, said: toastOf(r.done), back })` (`toastOf` in `home/model.js` gives `{ title, text }`: for a good result the title is the engine's words and the text is empty; for a failed one the title is "That failed" and the text says why). Do not set the server's `said`. Add a comment: a reload of this page posts the form again, which is harmless, because the request is gone by then and the answer is "That request is gone…".
     - anything else → `{ status: 404, headers: { "content-type": "text/plain; charset=utf-8" }, body: "Not here." }`.
   - Delete the comment Task 2 left.
5. `home/layout-check.mjs`: it draws every page from one `base` (the first server) and a `PAGES` list of `[label, path, must, state]`. Seed a release request with `seed(f, { release: true })` (it gives `rel1`); give a page entry an optional fifth field that says "release", and for such a page navigate to `http://127.0.0.1:<the port of the release server, release[0] of what serve() returned>` + path. Add the page `/release?id=rel1&repo=<the seeded repository>&pick=Release+now` at every size. The seeded request also shows on Home, with its Release now link: the existing rules now cover that link too, and must still pass.
6. Keys need no change: the Enter key in `home/home.js` acts on a row's `.acts` button, never on a choice in an Answer block. Check that this is still true (`grep -n "acts" home/home.js`) and say so in your report.

**Verify:** `node --test home/answer.test.js home/server.test.js home/track.test.js home/load.test.js && node home/layout-check.mjs`

## Task 4
**The install scripts share the release port, and the lock list names the new control**

**Exists because:** on another device the release page is reached through `tailscale serve`; without a second serve line the link from the app leads nowhere, and nobody could release from a phone.

**Model:** sonnet

**Files:** `scripts/install-home.sh`, `scripts/install-home.test.sh`, `scripts/install.py`, `scripts/install.test.py`, `home/AGENTS.md`, `docs/muster/setup.md` (only if it names Home's tailnet port or serve command), `docs/decisions/2026-12-18-web-home-client-app.md`.

**Steps, test first:**
1. `scripts/install-home.test.sh`: its tests run the script with fake `launchctl` and `tailscale` and check output with `has`. For `run --allow me@example.com --port 9000`: the output also has `tailscale serve --bg --https=9003 http://127.0.0.1:9003`; `--port 65533` exits 2 (the cap is 65532 now) and `--port 65532` is accepted; `--remove` prints exactly `To stop sharing it: tailscale serve --https=<port + 1> off, then tailscale serve --https=<port + 3> off` (when `tailscale` is found, as today).
2. `scripts/install.test.py`: beside the tests of `tailnet_check` and `tailnet_act` (they pass a stand-in for `Machine`): `tailnet_check` is `missing` when `tailscale serve status` shows only `:8802`, and `done` when it shows `:8802` and `:8804`; `tailnet_act` runs the serve command for 8802 and for 8804 and is true only when both exit 0; the label text reads `Web Home on the tailnet (ports 8802 and 8804)`. The existing assertions near lines 881 to 892 and 970 to 980 expect `(port 8802)` and build `done` from a status that shows only `:8802`: change them to the new label and a status with both ports.
3. Run both test commands and see them fail.
4. `scripts/install-home.sh`: the port check's upper bound becomes 65532; add `rport=$((port + 3))`; after the existing printed serve line add `echo "  tailscale serve --bg --https=$rport http://127.0.0.1:$rport"` and change the sentence before them to "For your other devices, run these once (the second is the Release page):"; in the `--remove` branch print the exact line of step 1 (the script does not know the port there, so `<port + 1>` and `<port + 3>` are printed as those words).
5. `scripts/install.py`: add `def release_port(m): return tailnet_port(m) + 2` with a docstring; `tailnet_check` requires both `":%d" % port` strings in the status output and uses the new label; `tailnet_act` runs both commands in order and returns whether both gave 0.
6. `home/AGENTS.md`, the lock list: add a bullet after the release-code bullet: "- Release now and Roll back are answered only on the release origin: two more `127.0.0.1` ports (each app port plus 2), which serve one plain page (`GET /release`, `POST /answer`, `GET /home.css`; anything else is 404) with `script-src` closed by `default-src 'none'` and `frame-ancestors 'none'`. The loader core's `answer` refuses a release choice that did not come from that origin, and refuses every other answer that did (`release` in `actions.js`). Threat: a script in the app's page (a vendor file that turned bad) reads the release code as it is typed, or draws a false code box. On another origin the script cannot read the page or post as it, and a code it tricked out of the person does nothing from the app's origin. Accepted: such a script can still start an agent or send chat text; the pinned vendor files and the CSP are the guard for that." The first bullet ("Both ports listen on `127.0.0.1` only") becomes "All four ports listen on `127.0.0.1` only". The second ("The tailnet port (the local port plus one) is the only one `tailscale serve` points at") becomes "The tailnet ports (the local port plus one, and plus three for the release page) are the only ones `tailscale serve` points at", keeping the rest of its sentence. In the new bullet, add as its last sentence: "This holds only while the app's own policy keeps `form-action 'self'` and `connect-src 'self'`: they stop a script in the app from posting to the release origin, so a later stage must not loosen either." In the paragraph near the end that starts "Always on: `scripts/install-home.sh", add that the script prints two `tailscale serve` commands, the second for the release page. In the release-code bullet, replace "Accepted: a script already in the page reads the code while it is typed." with "The code is typed only on the release origin's page, which runs no script." Then `node --test home/load.test.js`.
7. `docs/decisions/2026-12-18-web-home-client-app.md`, item 3 of the numbered list under **Chosen approach**: replace "`script-src 'none'`, `frame-ancestors 'none'`" with "no script (`default-src 'none'`), `frame-ancestors 'none'`", and add one sentence: "After the answer the release page shows the result itself and a link back; it does not redirect to the app, so its `form-action 'self'` holds in every browser."
8. `bash hooks/glossary.test.sh home/AGENTS.md`.

**Verify:** `bash scripts/install-home.test.sh && python3 scripts/install.test.py && node --test home/load.test.js`

## Task 5
**Start work is usable on a low screen (a phone held sideways)**

**Exists because:** issue #791: at 844 x 390 px the Start dialog's issue list shrinks to no height and "Where does it work?" is drawn over the search box, so no issue can be picked. It was found by stage 2's review and left out of that plan.

**Model:** sonnet

**Files:** `home/page.js` (the `CSS` string), `home/layout-check.mjs`, `home/AGENTS.md`.

**Steps, test first:**
1. `home/layout-check.mjs`: it loops over a list of widths with a fixed `height: 844` and `mobile: width < 600`. Change the list to sizes (`[{ w: 390, h: 844 }, { w: 1280, h: 844 }, { w: 844, h: 390 }]`), pass `height: h` and `mobile: w < 900`, and keep every `width < 600` rule gate as it is (so rules c, e and f stay on the 390 px pass). The third size runs over the same pages, and two rules that hold at every size: (g) on `/start` with seeded issues, the issue list (`.p-issue .list`) is visible and at least 88 px high; (h) no two visible direct children of `form.start` overlap (for each pair, their `getBoundingClientRect()` boxes do not intersect by more than 1 px).
2. Run `node home/layout-check.mjs` and see g and h fail at 844 x 390 on `/start`.
3. `home/page.js`, `CSS`: add a rule for low screens after the `@media(max-width:520px)` block: `@media(max-height:520px) and (max-width:900px){.dlg,.dlg.wide,.dlg.small{overflow-y:auto}.dlg .fill{flex:none}.dlg .list{min-height:88px;max-height:45dvh}form.start{flex:none;min-height:auto}}` (the width limit keeps a short desktop window as it is) — the whole dialog scrolls, and the list keeps a height (the under-520-wide block already does the same for narrow screens: `.dlg .fill{flex:none}.dlg .list{max-height:45dvh}`). Adjust only inside this block until the check passes at all three sizes, and look at the 844 x 390 picture of `/start` (`--shots <dir>`).
4. `home/AGENTS.md`: in the sentence about `node home/layout-check.mjs`, add "and at 844 x 390 px (a phone held sideways)" after the two widths.
5. The pull request's text says `Closes #791`.

**Verify:** `node home/layout-check.mjs --require`

## Not in this plan

- Stages 4 to 6 of the design.
- On the live host after merge (the build session tells the human, it does not do it): run `scripts/install-home.sh` again with the same flags, then the second `tailscale serve` line it prints, then `forge restart home`. Until then Release now from another device opens a page that does not load.

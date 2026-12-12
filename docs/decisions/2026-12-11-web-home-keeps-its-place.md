# Root cause: jasonrr/forge#422

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

What `repro.sh` does not show: it calls the app as a function, so it uses no real browser, no open port and no live engine.

# Root cause: web Home forgets, because each page sends back only part of what it knew

**The decision:** all four items are real on commit 2509045, so fix all four. #367 has a smaller risk than the report says. Two fixes need care: the refresh (#433) and the long text (#423).

The server keeps no page state between taps. This is by design. So each form and each redirect must carry what the next page needs. In these places they do not. The first three faults have this one cause. #433 is a missing feature.

`repro.sh` makes 24 checks. 18 fail now. The other 6 are control checks, and they pass.

## #422: the repository is lost. Confirmed.

- The answer form sends only the request id (`home/page.js:83`).
- The Archive button sends only the run's card id (`home/server.js:67`).
- `act` goes to `/` when no other address is given (`home/server.js:60`). `/answer` and `/archive` give none (lines 96 and 137).
- Their success paths also go to `/` (lines 123 and 147). So does `gone()`, which handles each refusal (line 73).
- **Not in the report:** both confirm pages have `back: "/"` (lines 113 and 140), and their hidden fields have no `repo` (lines 112 and 140). So Cancel loses the repository too. A fix of the first form only would lose it again after the confirm page.
- **Same fault, not in the report:** `/reply` (`home/page.js:110`, `home/server.js:125-136`). I s

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the worktree root. Exit 0: every item is fixed. Exit 1: at least one item still fails. Exit 2: the script could not run.
# It drives the real createApp (home/server.js) and reads the real HTML forms. No port and no network: the app is called as a function.
[ -f home/server.js ] || { echo "run this from the worktree root" >&2; exit 2; }
exec node --input-type=module - <<'JS'
import { pathToFileURL } from "node:url";
const at = (p) => import(pathToFileURL(process.cwd() + "/" + p).href);
const { createApp } = await at("home/server.js"), { fakeCore, seed } = await at("home/fake.js");
const B = "/r/other";
let bad = 0;
const check = (n, what, ok, got) => { if (!ok) bad++; console.log(`${ok ? "ok  " : "FAIL"} ${n} ${what}${ok ? "" : `: got ${JSON.stringify(got)}`}`); };
const un = (s) => s.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
const attr = (tag, k) => { const m = new RegExp(`\\s${k}="([^"]*)"`).exec(tag); return m ? un(m[1]) : null; };
// Every form that posts to `action`, as its hidden fields (what a browser sends).
const forms = (html, action) => [...html.matchAll(/<form\b[^>]*>[\s\S]*?<\/form>/g)].map((m) => m[0]).filter((f) => attr(f.match(/<form[^>]*>/)[0], "action") === action)
  .map((f) => new URLSearchParams([...f.matchAll(/<input\b[^>]*type="hidden"[^>]*>/g)].map((m) => [attr(m[0], "name"), attr(m[0], "value") ?? ""])));
const on = (html, name) => { const t = [...html.matchAll(/<input\b[^>]*>/g)].map((m) => m[0]).find((x) => attr(x, "name") === name && / checked(?=[\s>])/.test(x)); return t ? attr(t, "value") : null; };
const text = (html, name) => { const t = [...html.matchAll(/<input\b[^>]*>/g)].map((m) => m[0]).find((x) => attr(x, "name") === name); return t ? attr(t, "value") : null; };
const req = (o) => ({ method: "GET", path: "/", query: new URLSearchParams(), form: new URLSearchParams(), headers: {}, ...o });
const make = (run, over = {}) => {
  const f = fakeCore(over, run ?? ((cmd) => (cmd === "muster" ? { code: 0, stdout: "done" } : {}))); seed(f);
  f.core.repos.push({ ...f.core.repos[0], root: B, data: { ...f.core.repos[0].data, nwo: "o/other", worktrees: [], drafts: [] } });
  f.store.set(f.core.issuesKey(null, B), { at: Date.now(), data: [{ number: 7, title: "Seven", url: "https://github.com/o/other/issues/7", createdAt: "2026-12-01T00:00:00Z", labels: [], author: null, body: "" }] });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" });
  return { f, get: (url) => { const u = new URL(url, "http://x"); return app(req({ path: u.pathname, query: u.searchParams })); },
    post: (path, p) => app(req({ method: "POST", path, form: new URLSearchParams(p) })), musters: () => f.calls.filter((c) => c.cmd === "muster").length };
};
const plus = (form, more) => { const p = new URLSearchParams(form); for (const [k, v] of Object.entries(more)) p.set(k, v); return p; };
const home = "/?repo=" + encodeURIComponent(B), keeps = (r) => new URL(r.headers?.location ?? "/", "http://x").searchParams.get("repo") === B;
const metas = (html) => /<meta http-equiv="refresh"/.test(html);

// #422
{
  const a = make(), page = (await a.get(home)).body;
  const answer = forms(page, "/answer")[0], archive = forms(page, "/archive")[0];
  let r = await a.post("/answer", plus(answer, { pick: "Send back" }));
  check("#422", "an answer goes back to its repository", keeps(r), r.headers?.location);
  r = await a.post("/answer", plus(answer, { pick: "Nope" }));
  check("#422", "a refused answer goes back to its repository", keeps(r), r.headers?.location);
  const b = make(); r = await b.post("/answer", plus(answer, { pick: "Merge" }));
  check("#422", "Cancel on the Merge confirm page goes back to its repository", r.body.includes(`class="shade" href="${home}"`), /class="shade" href="([^"]*)"/.exec(r.body)?.[1]);
  r = await b.post("/answer", forms(r.body, "/answer")[0]);
  check("#422", "a confirmed Merge goes back to its repository", keeps(r), r.headers?.location);
  const c = make(); r = await c.post("/archive", archive);
  check("#422", "Cancel on the Archive confirm page goes back to its repository", r.body.includes(`class="shade" href="${home}"`), /class="shade" href="([^"]*)"/.exec(r.body)?.[1]);
  r = await c.post("/archive", forms(r.body, "/archive")[0]);
  check("#422", "a confirmed Archive goes back to its repository", keeps(r), r.headers?.location);
  let free; const held = new Promise((x) => { free = x; });
  const d = make(async (cmd) => { if (cmd === "muster") { await held; return { code: 0, stdout: "ok" }; } return {}; });
  const first = d.post("/answer", plus(answer, { pick: "Send back" }));
  while (!d.musters()) await new Promise((x) => setTimeout(x, 1));
  for (const [path, p] of [["/answer", plus(answer, { pick: "Send back" })], ["/archive", archive]]) { r = await d.post(path, p); check("#422", `a busy ${path} goes back to its repository`, keeps(r), r.headers?.location); }
  free(); await first;
}
// #423
{
  const a = make(() => ({}), { openAgent: async () => { throw new Error("no window"); } });
  const sent = { repo: B, from: "scratch", title: "Fix <the> \"thing\"", brief: "Line one\nLine & two", way: "sandboxed", mode: "yolo", agent: "codex" };
  let r = await a.post("/start", sent), h = (await a.get(r.headers.location)).body;
  check("#423", "(control) the form is back and says why", h.includes("no window"), r.headers.location);
  for (const k of ["way", "mode", "agent"]) check("#423", `the ${k} is kept`, on(h, k) === sent[k], on(h, k));
  check("#423", "the From scratch tab is kept", on(h, "from") === "scratch", on(h, "from"));
  check("#423", "the title is kept", text(h, "title") === sent.title, text(h, "title"));
  const brief = un(/<textarea name="brief"[^>]*>([\s\S]*?)<\/textarea>/.exec(h)?.[1] ?? "").replace(/^\n/, "");
  check("#423", "the brief is kept", brief === sent.brief, brief);
}
// #367
{
  const rel = (n) => ({ id: "rq3", kind: "release", backend: "files", run_card: "c1", questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]], actions: null,
    release: { ask: "release", branch: "production", changes: Array.from({ length: n }, (_, i) => ({ number: i + 1, title: "c" + i, sha: "s" + i })) } });
  const set = (a, q) => { a.f.store.get("forge.muster.").files.requests = [q]; };
  const a = make(); set(a, rel(2));
  let r = await a.post("/answer", { id: "rq3", pick: "Release now" });
  check("#367", "(control) the confirm page says 2 changes", r.body.includes("It releases 2 changes."), r.status);
  const form = forms(r.body, "/answer")[0];
  set(a, rel(3)); r = await a.post("/answer", form);
  check("#367", "a Release that changed runs nothing", a.musters() === 0, `${a.musters()} command(s) run`);
  check("#367", "it asks again with the new text", r.status === 200 && r.body.includes("It releases 3 changes."), r.status);
  const b = make(); set(b, rel(2)); await b.post("/answer", form);
  check("#367", "(control) the same Release runs once", b.musters() === 1, `${b.musters()} command(s) run`);
}
// #433
{
  const a = make();
  check("#433", "Home refreshes", metas((await a.get(home)).body), "no refresh tag");
  check("#433", "Backlog refreshes", metas((await a.get("/backlog?repo=" + encodeURIComponent(B))).body), "no refresh tag");
  check("#433", "(control) Start does not", !metas((await a.get("/start?repo=" + encodeURIComponent(B))).body), "a refresh tag");
  check("#433", "(control) the repository picker of Start does not", !metas((await a.get("/start")).body), "a refresh tag");
  check("#433", "(control) a confirm page does not", !metas((await a.post("/answer", { id: "rq1", pick: "Merge" })).body), "a refresh tag");
}
console.log(bad ? `${bad} check(s) fail` : "all checks pass");
process.exit(bad ? 1 : 0);
JS
~~~~

## A note from the human

Fix it. Refresh Backlog. Refresh Home only when it shows no text box.

## Deviations

- T1 commit bba38c3 — deviation: none — not fixed: none
- T2 commit 1f4744c — deviation: none — not fixed: none
- T3 commit f8d02b8 — deviation: none — not fixed: none
- T4 commit 0746324 — deviation: none — not fixed: none

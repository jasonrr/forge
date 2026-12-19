// Draws web Home's pages from a seeded server in headless Chrome at a phone width, a desktop width and a phone held sideways, and fails on the layout faults no other test sees.
// node home/layout-check.mjs [--require] [--shots <dir>]. Exit 0: every rule holds (or no Chrome, unless --require). Exit 1: one line for each broken rule.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import { createApp, serve } from "./server.js";
import { fakeCore, fakeStream, seed } from "./fake.js";

const argv = process.argv.slice(2), require = argv.includes("--require"), shots = argv.includes("--shots") ? argv[argv.indexOf("--shots") + 1] : null;
const SIZES = [{ w: 390, h: 844 }, { w: 1280, h: 844 }, { w: 844, h: 390 }, { w: 1280, h: 500 }]; // a phone, a desktop, a phone held sideways, a low desktop window

const findChrome = () => {
  const named = [process.env.CHROME, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"];
  for (const n of ["google-chrome", "chromium", "chromium-browser"]) for (const d of (process.env.PATH ?? "").split(delimiter)) named.push(join(d, n));
  return named.find((p) => p && existsSync(p));
};

// The seed: Home with a Needs-you request, the Full access track /w/feat-x (pull request, tasks, agent, relay chat), and twelve backlog issues.
// Not drawn: a Sandboxed run, a second repository (no repository menu), a draft row with a plan, a confirm page, the plan editor. The design editor needs a run that no longer owns the tree: its page sets the run to "reviewed" and back.
const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 };
const upd = (n, update) => JSON.stringify({ n, at: 1, kind: "update", update });
const tool = (n, id, title, sessionUpdate = "tool_call", status = "completed") => upd(n, { sessionUpdate, toolCallId: id, title, kind: "read", status });
const CHAT = [
  JSON.stringify({ n: 1, at: 1, kind: "said", q: 1, text: "Please make the phone layout use one side margin everywhere.", queued: false }),
  upd(2, { sessionUpdate: "agent_message_chunk", content: { type: "text", text: "I read the stylesheet first.\n\n- the bar uses 12 px\n- the chat uses 4 px\n\n" + "```js\nconst margin = 16;\n```\n" } }),
  tool(3, "a", "Read home/page.js"), tool(4, "b", "Read home/chat-page.js"), tool(5, "c", "Edit home/page.js"),
];
const FILES = { "/w/feat-x/docs/decisions/x.md": "# The design\n\nOne margin on a phone.\n\n- one\n- two\n", "/w/feat-x/docs/plans/x.md": "# Plan\n\n## Task 1\n**First**\n\n## Task 2\n**Second**\n\n## Task 3\n**Third**\n" };
const LONG = "A backlog title that runs on and on so that it has to wrap on a phone and still keep its margin, and then goes past one hundred and twenty characters";
const issue = (number, title, labels) => ({ number, title, url: "https://github.com/o/forge/issues/" + number, createdAt: "2026-12-01T00:00:00Z", labels: labels.map((name) => ({ name })), author: null, body: "" });

function build() {
  const st = fakeStream(CHAT);
  const f = fakeCore({ checkCode: async () => "ok", relays: () => [RELAY], stream: st.make, up: () => true, agents: () => [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }],
    readText: async (p) => { if (p in FILES) return FILES[p]; throw new Error("no file " + p); } },
  (cmd, args) => cmd === "git" ? args.includes("--show-current") ? {} : { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd the margin\n" } : cmd === "muster" ? { code: 0, stdout: "ok" } : args[0] === "pr" ? { code: 0, stdout: '{"body":"- [ ] T1"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
  seed(f, { release: true }); // rel1: Home's Release now link, and the release page
  const d = f.core.repos[0].data, files = f.store.get("forge.muster.").files;
  d.docs["/w/feat-x"] = { design: "docs/decisions/x.md", plan: "docs/plans/x.md", designText: "" };
  d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [ ] T1\n- [ ] T2\n- [ ] T3\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
  const run = { card: "c9", backend: "files", kind: "full-access", state: "working", phase: "plan", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", tasks: { done: 0, total: 3 } };
  files.runs.push(run);
  const labels = [["bug"], ["ui", "design"], ["bug", "ui", "paused"]];
  f.store.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: Array.from({ length: 12 }, (_, i) => issue(i + 1, i === 3 || i === 8 ? LONG : "Issue number " + (i + 1), labels[i % 3])) });
  return { app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", watch: () => ({ sync() {}, stop() {} }), every: () => 0, never() {} }), run }; // GET /events opens, and nothing changes while a page is drawn
}

// Runs in the page. Returns the broken rules as "<rule>: <element>".
function inPage(width, label) {
  const out = [], de = document.documentElement, cw = de.clientWidth;
  const name = (e) => e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (typeof e.className === "string" && e.className.trim() ? "." + e.className.trim().split(/\s+/).join(".") : "");
  const box = (e) => e.getBoundingClientRect();
  const visible = (e) => e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && box(e).width > 0 && box(e).height > 0;
  const clipped = (e) => { for (let a = e.parentElement; a && a !== document.body && a !== de; a = a.parentElement) { const s = getComputedStyle(a); if (/auto|scroll|hidden/.test(s.overflowX) && a.scrollWidth > a.clientWidth) return true; } return false; };
  const all = [...document.body.querySelectorAll("*")].filter((e) => !/^(SCRIPT|STYLE|IFRAME)$/.test(e.tagName) && visible(e) && !clipped(e));
  if (de.scrollWidth > cw) out.push("a: page scrolls sideways (" + de.scrollWidth + " > " + cw + "): html");
  for (const e of all) if (getComputedStyle(e).position !== "fixed" && box(e).right > cw + 0.5) out.push("b: reaches past the right edge (" + Math.round(box(e).right) + "): " + name(e));
  if (width < 600) for (const e of all) {
    const t = [...e.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim());
    if (!t.length) continue;
    const r = document.createRange(); let l = Infinity, rt = -Infinity;
    for (const n of t) { r.selectNodeContents(n); for (const q of r.getClientRects()) { l = Math.min(l, q.left); rt = Math.max(rt, q.right); } }
    if (l < 15.5 || rt > cw - 15.5) out.push("c: text " + Math.round(l) + " px from the left and " + Math.round(cw - rt) + " px from the right: " + name(e));
  }
  if (width < 600) for (const sel of [".chat .asst p", ".chat .tools .t1"]) { // the chat's own text has the same 16 px as every page: rule c alone lets 24 pass
    const n = document.querySelector(sel);
    if (!n || !visible(n)) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    const l = r.getBoundingClientRect().left;
    if (Math.abs(l - 16) > 0.5) out.push("c: chat text starts " + Math.round(l * 10) / 10 + " px from the left, not 16: " + name(n));
  }
  for (const body of document.querySelectorAll(".wcard .wbody")) {
    const top = body.closest(".wtop");
    if (!top || getComputedStyle(top).flexDirection !== "column" || !visible(body)) continue;
    const kids = [...body.children].filter(visible);
    const gap = kids.length ? box(body).bottom - Math.max(...kids.map((k) => box(k).bottom)) : box(body).height;
    if (gap > 2) out.push("d: empty gap of " + Math.round(gap) + " px in the card: " + name(body));
  }
  if (width < 600) for (const d of document.querySelectorAll(".dlg")) {
    const b = box(d);
    if (visible(d) && (b.left !== 0 || b.right !== cw || b.top !== 0)) out.push("e: dialog is not the whole screen (" + [b.left, b.top, b.right].map(Math.round) + "): " + name(d));
  }
  for (const e of document.body.querySelectorAll("*")) if (getComputedStyle(e).position === "fixed" && visible(e) && (box(e).left < 0 || box(e).right > cw || (width < 600 && !(box(e).left === 0 && box(e).right === cw) && (box(e).left < 15.5 || box(e).right > cw - 15.5)))) out.push("f: fixed element outside the screen or nearer than 16 px to its edge (" + Math.round(box(e).left) + " to " + Math.round(box(e).right) + " of " + cw + "): " + name(e));
  if (label.endsWith("backlog")) { // at every size: the rows reach the foot of the dialog, so no part of it stays empty while more rows wait
    const d = document.querySelector(".dlg"), list = document.querySelector("#bl"), foot = d && box(d).bottom - parseFloat(getComputedStyle(d).paddingBottom) - parseFloat(getComputedStyle(d).borderBottomWidth);
    if (!list || Math.abs(box(list).bottom - foot) > 1) out.push("i: the Backlog list ends at " + (list ? Math.round(box(list).bottom) : "none") + ", not at the foot of its dialog (" + Math.round(foot) + "): #bl");
  }
  if (label.includes("track")) { // at every size the Track page fits the window; on a desktop its pane scrolls, never the page
    const main = document.querySelector("main.track"), pane = document.querySelector(".tpane"), foot = main && box(main).bottom;
    if (!main || foot > innerHeight + 0.5) out.push("j: the Track page ends at " + (main ? Math.round(foot) : "none") + ", below the window (" + innerHeight + "): main.track");
    if (width === 1280 && !(pane && pane.scrollHeight >= pane.clientHeight && /^(auto|scroll)$/.test(getComputedStyle(pane).overflowY))) out.push("j: the pane does not scroll: .tpane");
  }
  if (label.endsWith("start")) { // at every size: the issue list can be used, and nothing is drawn over a control
    const list = document.querySelector(".p-issue .list");
    if (!list || !visible(list) || box(list).height < 88) out.push("g: issue list is not visible or is under 88 px high (" + (list ? Math.round(box(list).height) : "none") + "): .p-issue .list");
    // Boxes do not tell it: a part squeezed to no height still draws its controls over the next part. So ask what a tap in the middle of each control hits.
    for (const e of document.querySelectorAll("form.start :is(input,button,textarea)")) if (visible(e)) {
      e.scrollIntoView({ block: "center" });
      const b = box(e), hit = document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2);
      if (!hit || !(hit === e || e.contains(hit) || e.closest("label")?.contains(hit))) out.push("h: a tap on " + name(e) + "[name=" + e.name + "] hits " + (hit ? name(hit) : "nothing"));
    }
    for (const e of document.querySelectorAll(".dlg, .dlg .list")) e.scrollTop = 0; // the picture shows the top
  }
  for (const v of window.__csp ?? []) out.push("csp: " + v);
  return out;
}

// The message shown at once, on its way and refused: what app/chat.js draws.
const BUBBLES = '<div class="user pend"><div>One side margin, also here.</div><span class="mono">Sending…</span></div><div class="user failed"><div>And the same in the editor.</div><span class="mono">Not sent: the worktree is on another branch than the page showed, /w/feat-x/a/long/path/that/has/no/space/to/wrap/at</span></div>';
const TOAST = '<div class="toasts"><output class="toast"><b>Saved</b><p>The design was saved to docs/decisions.</p></output></div>';
// Each page's selectors must be present once it has loaded: a 404, a load that timed out or a chat that never filled is "not drawn", not a pass.
const PAGES = [["home", "/", [".wcard", ".rq form[action='/answer']", "[data-row]"]], ["backlog", "/backlog?repo=/r/forge", [".dlg.wide", "#bl .row", ".wcard"]], ["start", "/start?repo=/r/forge", [".dlg", "form.start", ".wcard"]], ["track editor", "/track?repo=/r/forge&path=/w/feat-x&tab=design&edit=1", ["form.docedit .dbar"], "reviewed"],
  ...[["design", ".doc"], ["plan", ".tpane .row .ref"], ["pr", ".tpane .row .ref"], ["issues", ".tpane .row .ref"]].map(([tab, must]) => ["track " + tab, "/track?repo=/r/forge&path=/w/feat-x&tab=" + tab, [must]]), ["track chat", "/track?repo=/r/forge&path=/w/feat-x&tab=chat", [".chat .user", ".chat .asst p", ".chat .tools .t1", ".compose form[action='/chat/send']"]],
  // The fifth field "release": drawn from the release server's own port.
  ["release", "/release?id=rel1&repo=/r/forge&pick=Release+now", ["form .danger", '[name="code"]'], "working", "release"]];

async function main() {
  const chrome = findChrome();
  if (!chrome) { console.log("layout-check: no Chrome found, skipped"); return require ? 1 : 0; }
  const dir = mkdtempSync(join(tmpdir(), "layout-check-")), lines = [];
  let server, proc, ws;
  try {
    const seeded = build();
    server = await serve({ port: 0, allow: [], origin: "", app: seeded.app });
    const base = "http://127.0.0.1:" + server.servers[0].address().port, releaseBase = "http://127.0.0.1:" + server.release[0].address().port;
    proc = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + dir, "--no-first-run", "--no-sandbox", "--disable-gpu", "about:blank"], { stdio: "ignore" });
    let port;
    for (let i = 0; i < 300 && !port; i++) { await new Promise((r) => setTimeout(r, 100)); try { port = readFileSync(join(dir, "DevToolsActivePort"), "utf8").split("\n")[0]; } catch {} }
    if (!port) throw new Error("Chrome did not start");
    const pages = await (await fetch("http://127.0.0.1:" + port + "/json")).json();
    ws = new WebSocket(pages.find((p) => p.type === "page").webSocketDebuggerUrl);
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = () => j(new Error("DevTools socket failed")); });
    let id = 0; const wait = new Map(), events = [];
    ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id) { wait.get(d.id)?.(d); wait.delete(d.id); } else events.push(d); };
    const send = (method, params = {}) => new Promise((r, j) => { wait.set(++id, (d) => (d.error ? j(new Error(method + ": " + d.error.message)) : r(d.result))); ws.send(JSON.stringify({ id, method, params })); });
    const run = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result.value;
    const until = async (cond, ms = 3000) => { const t = Date.now(); while (Date.now() - t < ms && !(await run(cond))) await new Promise((r) => setTimeout(r, 50)); };
    await send("Page.enable"); await send("Log.enable"); await send("Runtime.enable");
    await send("Page.addScriptToEvaluateOnNewDocument", { source: "window.__csp=[];addEventListener('securitypolicyviolation',e=>__csp.push(e.violatedDirective+' blocked '+(e.blockedURI||'inline')))" });
    if (shots) mkdirSync(shots, { recursive: true });
    for (const { w: width, h: height } of SIZES) {
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 900 });
      for (const [label, path, must, state = "working", origin] of PAGES) {
        seeded.run.state = state;
        events.length = 0;
        await send("Page.navigate", { url: (origin === "release" ? releaseBase : base) + path });
        for (let i = 0; i < 200 && !events.some((e) => e.method === "Page.loadEventFired"); i++) await new Promise((r) => setTimeout(r, 50));
        const present = (sel) => "!!document.querySelector(" + JSON.stringify(sel) + ")";
        await until(must.map(present).join(" && "));
        for (const sel of must) if (!(await run(present(sel)))) lines.push(width + " " + label + ": not drawn: " + sel);
        if (label.endsWith("home")) await run("document.body.insertAdjacentHTML('beforeend'," + JSON.stringify(TOAST) + ")");
        if (label === "track chat") await run("document.querySelector('#chat').insertAdjacentHTML('beforeend'," + JSON.stringify(BUBBLES) + ")");
        if (label === "track design") {
          if (await run(present("#chat"))) lines.push(width + " " + label + ": a chat nobody opened is drawn");
          const tap = (text) => run("[...document.querySelectorAll('nav.tabs a')].find((x) => x.textContent.includes(" + JSON.stringify(text) + "))?.click()");
          await tap("Chat"); // the chat mounts when its tab is first shown, and stays hidden on the tabs after it
          await until(present("#chat"));
          await tap("Design");
          await until("!!document.querySelector('.doc') && !!document.querySelector('#chat')");
          const high = await run("document.querySelector('#chat')?.closest('.tpane').getBoundingClientRect().height");
          if (high !== 0) lines.push(width + " " + label + ": the chat of the other tab is " + (high === undefined ? "not there" : high + " px high"));
        }
        await run("document.documentElement.classList.add('still')");
        await until("document.getAnimations().length === 0");
        for (const l of await run("(" + inPage + ")(" + width + "," + JSON.stringify(label) + ")")) lines.push(width + " " + label + ": " + l);
        for (const { method, params: p } of events) {
          if (method === "Runtime.exceptionThrown") lines.push(width + " " + label + ": script: " + [p.exceptionDetails.text, p.exceptionDetails.exception?.description].filter(Boolean).join(" "));
          if (method === "Log.entryAdded" && p.entry.level === "error" && !p.entry.url?.endsWith("/favicon.ico")) lines.push(width + " " + label + ": script: " + p.entry.text);
        }
        if (shots) writeFileSync(join(shots, label.replaceAll(" ", "-") + "-" + width + "x" + height + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      }
    }
    // No page load: from Home into a track, over its tabs and back, one document the whole way.
    seeded.run.state = "working";
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    events.length = 0;
    await send("Page.navigate", { url: base + "/" });
    for (let i = 0; i < 200 && !events.some((e) => e.method === "Page.loadEventFired"); i++) await new Promise((r) => setTimeout(r, 50));
    const click = (sel, text = "") => run("(() => { const e = [...document.querySelectorAll(" + JSON.stringify(sel) + ")].find((x) => x.textContent.includes(" + JSON.stringify(text) + ")); e?.click(); return !!e; })()");
    const step = async (what, sel, ready) => {
      if (!(await click(sel[0], sel[1]))) return lines.push("walk: nothing to tap for " + what);
      await until(ready);
      if (!(await run(ready))) lines.push("walk: " + what + " did not draw " + ready);
    };
    await until("!!document.querySelector('.wcard')");
    await run("window.__same = 1");
    await step("the row", ["a.t[href^='/track']"], "!!document.querySelector('main.track')");
    await step("Plan", ["nav.tabs a", "Plan"], "!!document.querySelector('.tpane .row .ref')");
    await step("Chat", ["nav.tabs a", "Chat"], "!!document.querySelector('.chat .user')");
    await run("window.__chat = document.querySelector('#chat')");
    await step("Plan again", ["nav.tabs a", "Plan"], "!!document.querySelector('.tpane .row .ref')");
    await step("Chat again", ["nav.tabs a", "Chat"], "!!document.querySelector('.chat .user')");
    if (!(await run("document.querySelector('#chat') === window.__chat"))) lines.push("walk: the chat was drawn again after a tab");
    await step("← Home", ["header a.btn", "Home"], "!!document.querySelector('.wcard')");
    if ((await run("window.__same")) !== 1) lines.push("walk: the page loaded again");
  } finally {
    try { ws?.close(); } catch {}
    proc?.kill();
    if (server) { server.servers.forEach((s) => s.closeAllConnections?.()); await server.close(); }
    await new Promise((r) => setTimeout(r, 300));
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); // Chrome can still write there for a moment
  }
  for (const l of new Set(lines)) console.log(l);
  return lines.length ? 1 : 0;
}

process.exit(await main());

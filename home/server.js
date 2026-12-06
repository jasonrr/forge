// Web Home: Home in a browser. A node:http server on 127.0.0.1 that draws the loader core's lanes as HTML. Design: docs/decisions/2026-12-06-web-home.md.
import http from "node:http";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createLoader, GH_TTL } from "../herdr/mods/forge/load.js";
import { nodeAdapter } from "./adapter.js";
import { esc, link, homePage } from "./page.js";

// The lock (docs/decisions/2026-12-06-web-home.md). Each control, and the threat it stops:
// - both ports listen on 127.0.0.1 only (serve). Threat: anyone on the local network taps Release now.
// - tailnet port: the request must carry a Tailscale-User-Login from the allow list. Threat: the tailnet's second user, or a tagged device, merges or releases.
//   Tailscale Serve strips this header from what a client sends, and the port listens on 127.0.0.1 only, so only Serve can set it.
// - any POST: its Origin must be one of this port's own addresses. Threat: a web page open in the person's browser posts to this server.
// - local port: the Host must be this port's own name. Threat: a web page the person visits points its own name at 127.0.0.1 (DNS rebinding) and reads Home:
//   issue titles, the command line of a permission request. Not in the design's list; added in the plan review, one line.
export function gate(req, { tailnet, allow, origins, names }) {
  if (tailnet) {
    const who = String(req.headers["tailscale-user-login"] ?? "").trim().toLowerCase();
    if (!who || !allow.includes(who)) return { status: 403, body: "Not allowed." };
  } else if (!names.includes(String(req.headers.host ?? ""))) return { status: 403, body: "Wrong address." };
  if (req.method === "GET") return null;
  if (req.method !== "POST") return { status: 405, body: "Method not allowed." };
  return origins.includes(String(req.headers.origin ?? "")) ? null : { status: 403, body: "Wrong origin." };
}

export function createApp({ core, A, auto = true, script }) {
  let last = 0, pending = Promise.resolve(), said = null, busy = false;
  const recent = new Map(); // what a button started, for one minute: a second tap must not start it again while the data still shows the old state
  const started = (key) => { const t = recent.get(key); if (t && Date.now() - t < 60000) return true; recent.delete(key); return false; };
  const call = { changed() {}, spawn(fn) { Promise.resolve().then(() => fn(call)).catch(() => {}); } }; // a page is drawn once: nothing to redraw
  const hereOf = (params) => { const r = core.repos.find((x) => x.root === params.get("repo")) ?? core.repos[0]; return r ? { root: r.root, on: null } : null; };
  const go = (path, params = {}) => { const q = Object.entries(params).filter(([, v]) => v !== "" && v != null).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&"); return { status: 303, headers: { location: q ? `${path}?${q}` : path } }; };
  const refresh = (here) => {
    if (core.refreshing) return pending;
    last = Date.now();
    pending = core.refreshHome(call, () => here).catch((e) => { said = { text: `Refresh failed: ${e?.message ?? e}`, bad: true }; });
    return pending;
  };
  const fresh = async (here) => { if (core.refreshing) await pending; await refresh(here); };
  // One action at a time (native Home's busy and launching flags): a double tap must not answer twice or start two agents.
  const act = async (fn, to = "/") => {
    if (busy) { said = { text: "Another action is running. Wait, then try again.", bad: true }; return go(to); }
    busy = true; try { return await fn(); } finally { busy = false; }
  };
  // ponytail: one `said` line for every browser; with two devices open, the device that loads first shows it. Per-device lines when that hurts.
  return async function app(req) {
    const { method, path, query, form } = req;
    if (method === "GET" && path === "/") {
      await A.look();
      let here = hereOf(query);
      if (auto && Date.now() - last > GH_TTL) refresh(here);
      if (auto && !core.loaded) { await Promise.race([pending, new Promise((r) => setTimeout(r, 8000))]); here = hereOf(query); }
      core.homeIssues(call, () => here);
      const body = homePage({ ...core.homeLanes(here), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), said });
      said = null;
      return { status: 200, body };
    }
    if (method === "POST" && path === "/refresh") {
      const here = hereOf(form);
      core.force = true;
      await refresh(here);
      if (core.force) await refresh(here);
      return go("/", { repo: form.get("repo") });
    }
    return { status: 404, body: link("/", "Home") };
  };
}

const MAX_BODY = 65536;

function handler(app, opts) {
  return async (request, response) => {
    const send = (status, headers, body) => { response.writeHead(status, { "content-type": "text/html; charset=utf-8", ...headers, "cache-control": "no-store" }); response.end(body); };
    let url;
    try { url = new URL(request.url, "http://x"); } catch { return send(400, { "content-type": "text/plain; charset=utf-8" }, "Bad address."); }
    const req = { method: request.method, path: url.pathname, query: url.searchParams, form: new URLSearchParams(""), headers: request.headers };
    const no = gate(req, opts);
    if (no) return send(no.status, { "content-type": "text/plain; charset=utf-8" }, no.body);
    if (req.method === "POST") {
      const chunks = []; let size = 0;
      try {
        for await (const c of request) {
          size += c.length;
          if (size > MAX_BODY) { send(413, { "content-type": "text/plain; charset=utf-8" }, "Too large."); request.destroy(); return; }
          chunks.push(c);
        }
      } catch { return; }
      req.form = new URLSearchParams(Buffer.concat(chunks).toString("utf8"));
    }
    try {
      const r = await app(req);
      send(r.status, r.headers ?? {}, r.body ?? "");
    } catch (e) { send(500, {}, esc(e?.message ?? e)); }
  };
}

const listen = (server, port) => new Promise((resolve, reject) => { server.once("error", reject); server.listen(port, "127.0.0.1", () => resolve(server.address().port)); });

export async function serve({ port, allow = [], origin, app }) {
  if (!app) {
    const A = nodeAdapter(); const core = createLoader(A);
    app = createApp({ core, A, script: fileURLToPath(new URL("../hooks/dev-loop.sh", import.meta.url)) });
  }
  const local = { tailnet: false, allow: [], names: [], origins: [] };
  const servers = [http.createServer(handler(app, local))];
  const p = await listen(servers[0], port);
  local.names.push(`127.0.0.1:${p}`, `localhost:${p}`);
  local.origins.push(`http://127.0.0.1:${p}`, `http://localhost:${p}`);
  if (allow.length) {
    const s = http.createServer(handler(app, { tailnet: true, allow: allow.map((x) => x.trim().toLowerCase()), names: [], origins: [origin] }));
    servers.push(s);
    await listen(s, port === 0 ? 0 : port + 1);
  }
  const close = () => Promise.all(servers.map((s) => new Promise((r) => { s.close(() => r()); s.closeAllConnections?.(); })));
  return { servers, close };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const argv = process.argv.slice(2), arg = (name) => { const i = argv.indexOf(name); return i < 0 ? undefined : argv[i + 1]; };
  const fail = (text) => { process.stderr.write(text + "\n"); process.exit(2); };
  const portText = arg("--port") ?? "8801", port = Number(portText);
  if (!/^\d+$/.test(portText) || port < 1 || port > 65534) fail("--port must be 1 to 65534");
  const allow = (arg("--allow") ?? "").split(",").map((s) => s.trim()).filter(Boolean), origin = arg("--origin");
  if (allow.length && !origin) fail("--origin is required with --allow");
  const s = await serve({ port, allow, origin });
  process.stdout.write(`Web Home on http://127.0.0.1:${s.servers[0].address().port}${allow.length ? ` and the tailnet port ${s.servers[1].address().port}` : ""}\n`);
}

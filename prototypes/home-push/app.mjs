// The disposable Home of the spike: the real Home app over fake data, with the notification routes around it.
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { fakeCore, seed } from "../../home/fake.js";
import { esc, trackHref } from "../../home/page.js";
import { createApp } from "../../home/server.js";
import { makePush, subscriptionOf } from "./push.mjs";

const ROOT = "/r/forge", TRACKS = { question: { card: "c9", branch: "feat/x", path: "/w/feat-x" }, permission: { card: "c10", branch: "feat/y", path: "/w/feat-y" } };
const JS = { "content-type": "text/javascript; charset=utf-8" };

export function makeApp({ dir, origin, post, wait = (fn, ms) => setTimeout(fn, ms) }) {
  const f = fakeCore({}, (cmd, args) => { // the engine's answer to a tap: the request leaves the list
    if (cmd !== "muster" || args[0] !== "decisions" || args[1] !== "answer") return {};
    const files = store();
    files.requests = files.requests.filter((r) => r.id !== args[2]);
    return { code: 0, stdout: "Answered.\n" };
  });
  const store = () => f.store.get("forge.muster.").files;
  seed(f);
  f.core.homeIssues = () => {};
  f.core.refreshHome = async () => {}; // Refresh would run the fake git, which fails, and empty the list
  const files = store(), data = f.core.repos[0].data;
  files.runs = []; files.requests = [];
  data.worktrees.push({ path: "/w/feat-y", branch: "feat/y", main: false });
  data.docs["/w/feat-y"] = data.docs["/w/feat-x"]; data.ages["/w/feat-y"] = data.ages["/w/feat-x"]; data.ahead["/w/feat-y"] = 1;
  for (const [kind, t] of Object.entries(TRACKS)) files.runs.push({ card: t.card, backend: "files", state: "waiting", title: `Test track for a ${kind}`, repo: "o/forge", clone: ROOT, branch: t.branch, base: "main" });

  const inner = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", service: { name: "push-test" }, pictures: async () => ({ dir }), changedCode: () => false });
  const push = makePush({ dir, origin, ...(post ? { post } : {}) });
  const made = new Map(); // id -> { kind, n, sent }: each request this server made, also after its answer
  const isOpen = (id) => store().requests.some((r) => r.id === id);
  const create = (kind) => {
    const id = randomBytes(8).toString("hex"), n = made.size + 1, { card } = TRACKS[kind], now = store();
    const request = kind === "question" ? { id, kind, backend: "files", run_card: card, questions: [{ text: `Test question ${n}. Pick an answer.` }], choices: [["Yes", "No"]] }
      : { id, kind, backend: "files", run_card: card, tool: "Bash", card: { command: `echo private-test-command-${n}`, why: `Test permission ${n}` }, questions: [], choices: [] };
    now.requests = [...now.requests.filter((r) => r.run_card !== card), request]; // one open request on each track, so the page shows exactly one
    made.set(id, { kind, n, sent: false });
    return id;
  };
  const page = (title, body, status = 200) => ({ status, body: `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title><link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/app/icon-full.png"></head><body><h1>${esc(title)}</h1>${body}<p><a href="/push">Test page</a></p></body></html>` });
  const send = (kind, name) => `<form method="post" action="/push/test"><input type="hidden" name="kind" value="${kind}"><button>${name}</button></form>`;
  const testPage = () => {
    const rows = [...made].reverse().map(([id, { kind, n, sent }]) => `<li>Test ${kind} ${n}: ${isOpen(id) ? "open" : "ended"}, id ${id}${["", "Send it again (must send nothing)", "Send a copy past the check (Apple may join it)"].map((label, i) => (i && sent ? `<form method="post" action="/push/test"><input type="hidden" name="id" value="${id}">${i === 2 ? '<input type="hidden" name="again" value="1">' : ""}<button>${label}</button></form>` : "")).join("")}</li>`).join("");
    return page("Notification test", `<p>This is a test Home with made-up data. Devices that get notifications: ${push.list().map((d) => esc(d.name)).join(", ") || "none"}.</p>
<p><button id="on" data-key="${push.publicKey}">Turn on notifications</button> <button id="off">Turn off notifications</button></p><p id="said" role="status"></p>
<p>Each test waits 15 seconds, so you can close the app first.</p>${send("question", "Send a test question")}${send("permission", "Send a test permission request")}<ol reversed>${rows}</ol><script src="/push.js"></script>`);
  };
  const back = { status: 303, headers: { location: "/push" }, body: "" }, bad = (text) => ({ status: 400, headers: { "content-type": "text/plain; charset=utf-8" }, body: text });

  const app = async (req) => {
    if (req.release) return inner(req);
    const { method, path, query, form, headers } = req, at = `${method} ${path}`;
    if (at === "GET /push") return testPage();
    if (at === "GET /push.js") return { status: 200, headers: JS, body: readFileSync(new URL("./client.js", import.meta.url), "utf8") };
    if (at === "GET /manifest.webmanifest") return { status: 200, headers: { "content-type": "application/manifest+json" }, body: JSON.stringify({ id: "/push", name: "Forge push test", short_name: "Push test", start_url: "/push", scope: "/", display: "standalone", icons: [{ src: "/app/icon.png", sizes: "512x512", type: "image/png" }] }) };
    if (at === "GET /request") {
      const id = query.get("id") ?? "", was = made.get(id);
      if (!was) return page("Request not found", "<p>This Home does not have that request.</p>", 404);
      const open = isOpen(id);
      push.log("opened", { id, open, name: nameOf(headers) });
      return open ? { status: 303, headers: { location: trackHref(ROOT, TRACKS[was.kind].path) }, body: "" } : page("Request ended", `<p>Test ${was.kind} ${was.n} was answered or ended. There is nothing to do.</p>`);
    }
    if (at === "POST /push/on") {
      const sub = subscriptionOf(form);
      if (!sub) return bad("This is not an Apple push subscription.");
      push.add(sub, nameOf(headers));
      return { status: 200, body: "" };
    }
    if (at === "POST /push/off") { push.remove(form.get("endpoint") ?? ""); return { status: 200, body: "" }; }
    if (at === "POST /push/test") {
      const old = form.get("id"), kind = old ? made.get(old)?.kind : form.get("kind");
      if (!Object.hasOwn(TRACKS, kind ?? "")) return bad("No such test.");
      if (old && !made.get(old).sent) return bad("The first send has not run yet."); // else the copy goes first and the first send becomes the duplicate
      const id = old ?? create(kind);
      wait(() => push.send({ id, kind }, { again: form.get("again") === "1" }).then(() => { made.get(id).sent = true; }).catch((e) => push.log("failed", { id, reason: e.name })), old ? 0 : 15000);
      return back;
    }
    return inner(req);
  };
  return { app, push };
}
const nameOf = (headers) => (/iPhone|iPad/.test(headers["user-agent"] ?? "") ? "iPhone" : "Mac");

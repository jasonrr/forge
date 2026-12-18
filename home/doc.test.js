import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";

const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const mk = (f) => createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
const GET = (q) => rq({ path: "/api/track", query: new URLSearchParams({ repo: "/r/forge", path: "/w/feat-x", tab: "design", ...q }) });
const POST = (body) => rq({ method: "POST", path: "/doc", form: new URLSearchParams({ repo: "/r/forge", track: "/w/feat-x", tab: "design", branch: "feat/x", file: "docs/decisions/d.md", text: "# d\nnew\n", base: "# d\n", ...body }) });
const P = "/w/feat-x/docs/decisions/d.md";
const track = async (app, q) => JSON.parse((await app(GET(q))).body); // GET /api/track
// The seeded track /w/feat-x with the design docs/decisions/d.md.
const setup = (text = "# d\n", run) => {
  const f = fakeCore({}, run);
  seed(f);
  f.core.repos[0].data.docs["/w/feat-x"] = { design: "docs/decisions/d.md", plan: null, designText: "" };
  f.files.set(P, text);
  return { f, app: mk(f) };
};

test("the design tab has an Edit link and no form", async () => {
  const { app } = setup(), { pane } = await track(app);
  assert.deepEqual([pane.editable, pane.edit], [true, null]);
});

test("edit=1 gives the file as read with its place, and the text is not escaped in the data", async () => {
  const { app } = setup('<b>&"\n');
  const d = await track(app, { edit: "1" });
  assert.deepEqual(d.pane.edit, { text: '<b>&"\n', base: '<b>&"\n', file: "docs/decisions/d.md", branch: "feat/x" });
  assert.deepEqual([d.place.repo, d.place.track, d.place.tab], ["/r/forge", "/w/feat-x", "design"]);
});


test("edit=1 on a tab that is not a design or a plan draws no form", async () => {
  const { app } = setup();
  assert.equal((await track(app, { edit: "1", tab: "pr" })).pane.edit, undefined);
});

test("a Save with a matching base writes the file, answers 303 to the tab, and the next page says Saved.", async () => {
  const { f, app } = setup();
  const r = await app(POST());
  assert.equal(r.status, 303);
  assert.equal(r.headers.location, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=design");
  assert.equal(f.files.get(P), "# d\nnew\n");
  const t = await track(app);
  assert.ok(JSON.stringify(t.toasts).includes("Saved.") && t.pane.html.includes("new"));
});

test("a browser's CRLF reaches writeText as LF", async () => {
  const { f, app } = setup();
  const seen = [];
  const w = f.A.writeText;
  f.A.writeText = async (p, t, e) => { seen.push([p, t, e]); return w(p, t, e); };
  await app(POST({ text: "# d\r\nnew\r\n", base: "# d\r\n" }));
  assert.deepEqual(seen[0], [P, "# d\nnew\n", "# d\n"]);
});

test("a track that is no row writes nothing", async () => {
  const { f, app } = setup();
  let wrote = 0;
  const w = f.A.writeText;
  f.A.writeText = async (...a) => { wrote++; return w(...a); };
  for (const tab of ["design", "plan"]) {
    const r = await app(POST({ repo: '<repo>', track: '<track>', tab, file: '<file>', text: '<text>', base: '<base>' }));
    assert.equal(r.status, 200);
    for (const value of ["repo", "track", "file", "text", "base"]) assert.ok(r.body.includes(`&lt;${value}&gt;`), value);
    assert.ok(r.body.includes(`name="tab" value="${tab}"`));
    assert.match(r.body, /copy|keep/i);
    assert.ok(r.body.includes('href="/?repo=%3Crepo%3E"'));
  }
  assert.equal(wrote, 0);
  assert.equal(f.files.get(P), "# d\n");
});

test("a form track of ../../etc writes nothing: the path comes from the row", async () => {
  const { f, app } = setup();
  const w = f.A.writeText, paths = [];
  f.A.writeText = async (p, ...a) => { paths.push(p); return w(p, ...a); };
  await app(POST({ track: "../../etc" }));
  assert.deepEqual(paths, []);
});

test("a refused save answers 200 with the person's text still in the box, and no reload tag", async () => {
  const { f, app } = setup("# d\nagent\n", (cmd, args) => (cmd === "git" && args[0] === "merge-file" ? { code: 255, stderr: "boom" } : {}));
  const w = f.A.writeText;
  let first = true;
  f.A.writeText = async (...a) => { if (first) { first = false; throw Object.assign(new Error("stale"), { code: "STALE" }); } return w(...a); };
  const r = await app(POST({ text: "# d\n<mine>\n" }));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes('<textarea name="text" rows="30" spellcheck="false">\n# d\n&lt;mine&gt;\n</textarea>'));
  assert.ok(r.body.includes("The merge failed"));
  assert.ok(!r.body.includes("forge-refresh") && !r.body.includes('http-equiv="refresh"'));
  assert.equal(f.files.get(P), "# d\nagent\n");
});

test("a file with CRLF line ends gets no Edit link and no form", async () => {
  const { app } = setup("# d\r\n");
  assert.equal((await track(app)).pane.editable, false);
  assert.equal((await track(app, { edit: "1" })).pane.edit, null);
});

test("a file that starts with an empty line keeps it: one newline follows the textarea tag", async () => {
  const { app } = setup("\n# d\n");
  assert.equal((await track(app, { edit: "1" })).pane.edit.text, "\n# d\n"); // the app's textarea draws it with one newline before it
});

test("a Save with a forged tab is refused with a page, not a 500", async () => {
  const { f, app } = setup();
  for (const tab of ["bogus", ""]) {
    const r = await app(POST({ tab }));
    assert.equal(r.status, 200, tab);
    assert.ok(r.body.includes("Nothing was saved."), tab);
  }
  assert.equal(f.files.get(P), "# d\n");
});

test("a refused Save keeps the text in the box even when the file is gone now", async () => {
  const { f, app } = setup();
  f.core.saveDoc = async () => { f.files.delete(P); return { refused: "x" }; };
  const b = (await app(POST())).body;
  assert.ok(b.includes('action="/doc"') && b.includes("\n# d\nnew\n</textarea>"));
});

test("file identity stays bound to the editor across refusals", async () => {
  const { f, app } = setup();
  assert.equal((await track(app, { edit: "1" })).pane.edit.file, "docs/decisions/d.md");
  for (const file of ["", "forged.md"]) {
    const r = await app(POST({ file }));
    assert.match(r.body, /Nothing was saved/);
    assert.ok(r.body.includes(`name="file" value="${file}"`));
    assert.equal(f.files.get(P), "# d\n");
  }
});

test("a renamed track document refuses repeated saves with the original identity", async () => {
  const { f, app } = setup();
  await track(app, { edit: "1" });
  f.core.repos[0].data.docs["/w/feat-x"].design = "replacement.md";
  f.files.set("/w/feat-x/replacement.md", "replacement");
  for (let i = 0; i < 2; i++) {
    const r = await app(POST());
    assert.match(r.body, /Nothing was saved/);
    assert.match(r.body, /name="file" value="docs\/decisions\/d.md"/);
    assert.match(r.body, /# d\nnew\n<\/textarea>/);
  }
  assert.equal(f.files.get("/w/feat-x/replacement.md"), "replacement");
  assert.equal(f.opened.length, 0);
});

test("edit identity and text come from the same item across an await", async () => {
  const { f, app } = setup();
  const original = f.core.trackDetail.bind(f.core);
  f.core.trackDetail = async (item, tab) => {
    const before = item.design;
    f.core.repos[0].data.docs["/w/feat-x"].design = "replacement.md";
    assert.equal(item.design, before);
    return original(item, tab);
  };
  const { edit } = (await track(app, { edit: "1" })).pane;
  assert.deepEqual([edit.file, edit.text], ["docs/decisions/d.md", "# d\n"]);
});

test("refusals retain the editor when design or plan metadata disappears", async () => {
  for (const tab of ["design", "plan"]) {
    const { f, app } = setup();
    f.core.repos[0].data.docs["/w/feat-x"][tab] = null;
    const r = await app(POST({ tab, text: "<human>", base: "<base>" }));
    assert.ok(r.body.includes('action="/doc"'), tab);
    assert.ok(r.body.includes('&lt;human&gt;') && r.body.includes('&lt;base&gt;'));
  }
});

test("oversized text or base refuses without writing and retains all fields", async () => {
  for (const field of ["text", "base"]) {
    const { f, app } = setup();
    const r = await app(POST({ [field]: "<&" + "x".repeat(1048576) }));
    assert.equal(r.status, 200);
    assert.ok(r.body.includes("&lt;&amp;"));
    assert.ok(r.body.includes('name="file" value="docs/decisions/d.md"'));
    assert.equal(f.files.get(P), "# d\n");
  }
});

test("JSON saves report a server track location and preserve completed warnings", async () => {
  const { f, app } = setup();
  const json = (body) => ({ ...POST(body), headers: { accept: "application/json" } });
  let r = await app(json({}));
  assert.equal(JSON.parse(r.body).ok, true);
  assert.match(JSON.parse(r.body).said, /Saved/);
  f.A.writeText = async () => ({ concurrent: true, recovery: "/tmp/previous", warning: "changed" });
  r = await app(json({ base: "# d\nnew\n" }));
  assert.equal(JSON.parse(r.body).ok, false);
  r = await app(POST({ base: "# d\nnew\n" }));
  assert.ok(r.body.includes('action="/doc"'));
});

test("an editor from an earlier branch refuses and retains its text", async () => {
  const { f, app } = setup();
  assert.equal((await track(app, { edit: "1" })).pane.edit.branch, "feat/x");
  const tree = f.core.repos[0].data.worktrees.find((w) => w.path === "/w/feat-x");
  tree.branch = "feat/other";
  const response = await app(POST({ branch: "feat/x", text: "my text" }));
  assert.equal(response.status, 200);
  assert.match(response.body, /my text/);
  assert.equal(f.files.get(P), "# d\n");
});

test("an owned track shows its document but no editor, even with edit=1", async () => {
  const { f, app } = setup();
  f.store.get("forge.muster.").files.runs.push({ card: "owned", backend: "files", state: "waiting", repo: "o/forge", clone: "/r/forge", branch: "feat/x" });
  for (const query of [{}, { edit: "1" }]) {
    const { pane } = await track(app, query);
    assert.ok(pane.html.includes("<h1>d</h1>"));
    assert.deepEqual([pane.editable, pane.edit], [false, null]);
  }
});

test("an older form without a branch retains its text and refuses", async () => {
  const { f, app } = setup();
  const response = await app(POST({ branch: "", text: "kept text" }));
  assert.equal(response.status, 200);
  assert.match(response.body, /kept text/);
  assert.equal(f.files.get(P), "# d\n");
});

test("POST /doc with the JSON header answers JSON for every outcome: a gone track, a refusal, a save and a busy server", async () => {
  const { f, app } = setup();
  const json = (body) => ({ ...POST(body), headers: { accept: "application/json" } });
  const said = async (body) => { const r = await app(json(body)); assert.equal(r.status, 200); assert.match(r.headers["content-type"], /application\/json/); return JSON.parse(r.body); };
  const gone = await said({ track: "/w/nowhere" });
  assert.equal(gone.ok, false);
  assert.match(gone.said, /gone/);
  assert.equal((await said({ branch: "other" })).ok, false); // a refusal
  assert.equal((await said({ text: "x".repeat(1048577) })).ok, false);
  assert.equal(f.files.get(P), "# d\n");
  const saved = await said({});
  assert.equal(saved.ok, true);
  assert.match(saved.said, /Saved/);
  assert.match(saved.location, /^\/track\?/);
  let release; const w = f.A.writeText;
  f.A.writeText = async (...a) => { await new Promise((r) => { release = r; }); return w(...a); };
  const slow = app(json({ base: "# d\nnew\n", text: "# d\nnewer\n" }));
  await new Promise((r) => setTimeout(r, 20));
  const busy = await said({ base: "# d\nnew\n" }); // the catch: another action runs
  assert.equal(busy.ok, false);
  assert.match(busy.said, /Another action/);
  release(); await slow;
});

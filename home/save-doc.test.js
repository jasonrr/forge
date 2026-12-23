import { test } from "node:test";
import assert from "node:assert/strict";
import { createLoader } from "./load.js";

// A fake adapter. run: (cmd, args, opts) => {code, stdout, stderr} | throws (a throw is a rejected exec).
function fake(run = () => ({ code: 0, stdout: "", stderr: "" }), over = {}) {
  const store = new Map(), calls = [], opened = [];
  const A = {
    exec: async (cmd, args, opts = {}) => { calls.push({ cmd, args, opts }); return run(cmd, args, opts); },
    cache: { get: (k) => store.get(k), set: (k, v) => { if (v === null) store.delete(k); else store.set(k, v); } },
    home: () => "/home/u",
    readText: async (path) => { throw new Error("no file " + path); },
    folders: async () => ({ groups: [], machines: [], ready: true }),
    agents: () => [],
    agentKinds: async () => null,
    openAgent: (o) => { opened.push(o); },
    ...over,
  };
  let changed = 0; const tasks = [];
  const call = { changed: () => { changed++; }, spawn: (fn) => { tasks.push(Promise.resolve().then(() => fn(call))); } };
  return { A, store, calls, opened, call, changes: () => changed, settle: async () => { while (tasks.length) await tasks.shift(); } };
}
const it = { path: "/w/x", branch: "feat/x", root: "/r", design: "docs/decisions/d.md", plan: null };
const P = "/w/x/docs/decisions/d.md";

// merge: what git merge-file answers. start: the file's text at the start (undefined: no file).
function setup(merge = { code: 0, stdout: "", stderr: "" }, start, extra = {}) {
  const files = new Map(), writes = [];
  if (start !== undefined) files.set(P, start);
  const f = fake((cmd) => (cmd === "git" ? merge : { code: 0, stdout: "", stderr: "" }), {
    writeText: async (path, text, expected) => {
      if ((files.get(path) ?? null) !== expected) throw new Error("stale");
      files.set(path, text); writes.push(path);
    },
    readText: async (path) => { if (!files.has(path)) throw new Error("no file"); return files.get(path); },
    scratch: async () => "/tmp/s",
    ...extra,
  });
  const loader = createLoader(f.A); loader.homeModel = () => [{ items: [it] }]; loader.loadMuster = async () => true; loader.moved = async () => null;
  return { f, files, writes, loader };
}
const rms = (f) => f.calls.filter((c) => c.cmd === "rm");

test("saveDoc: a clean write says Saved. and the file holds the text", async () => {
  const { f, files, loader } = setup(undefined, "old");
  assert.deepEqual(await loader.saveDoc(it, "design", "new", "old"), { done: { text: "Saved.", bad: false } });
  assert.equal(files.get(P), "new");
  assert.equal(f.calls.length, 0);
});

test("saveDoc: a stale file and a clean merge writes the merge, opens no agent, removes the temp files", async () => {
  const { f, files, loader } = setup({ code: 0, stdout: "merged", stderr: "" }, "agent");
  assert.deepEqual(await loader.saveDoc(it, "design", "mine", "base"), { done: { text: "Merged with the agent's edit and saved.", bad: false } });
  assert.equal(files.get(P), "merged");
  assert.equal(f.opened.length, 0);
  const git = f.calls.find((c) => c.cmd === "git"), tmp = git.args.at(-1).replace(/\.theirs$/, "");
  assert.equal(files.get(tmp + ".base"), "base");
  assert.equal(files.get(tmp + ".ours"), "mine");
  assert.equal(files.get(tmp + ".theirs"), "agent");
  assert.deepEqual(rms(f).at(-1).args, ["-f", tmp + ".base", tmp + ".ours", tmp + ".theirs"]);
});

test("saveDoc: a conflict writes the markers, opens one agent for the file, and a second identical Save does nothing", async () => {
  const { f, files, writes, loader } = setup({ code: 1, stdout: "<<<<", stderr: "" }, "agent");
  assert.deepEqual(await loader.saveDoc(it, "design", "mine", "base"), { done: { text: "Saved with conflict markers. An agent is resolving them.", bad: false } });
  assert.equal(files.get(P), "<<<<");
  assert.equal(f.opened.length, 1);
  assert.equal(f.opened[0].folder, "/w/x");
  assert.ok(f.opened[0].task.includes("docs/decisions/d.md"));
  assert.equal("mode" in f.opened[0], false);
  assert.equal(rms(f).length, 1);
  // the file now holds "<<<<", so the same Save sent again is a no-op only when the file holds the text: put it there
  files.set(P, "mine");
  const [calls, nWrites] = [f.calls.length, writes.length];
  assert.deepEqual(await loader.saveDoc(it, "design", "mine", "base"), { done: { text: "Saved.", bad: false } });
  assert.equal(f.calls.length, calls);
  assert.equal(writes.length, nWrites);
  assert.equal(f.opened.length, 1);
});

test("saveDoc: the conflict agent takes its mode from the dev-loop file that script reads (#880)", async () => {
  const { f, loader } = setup({ code: 1, stdout: "<<<<", stderr: "" }, "agent");
  const merge = f.A.exec;
  f.A.exec = async (cmd, args, o) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: "mode: yolo\n" } : merge(cmd, args, o));
  await loader.saveDoc(it, "design", "mine", "base", { script: "/s.sh" });
  assert.equal(f.opened[0].mode, "yolo");
});

test("saveDoc: a merge error (code 255 or null) refuses and leaves the file as the agent wrote it", async () => {
  for (const code of [255, null]) {
    const { f, files, loader } = setup({ code, stdout: "junk", stderr: "" }, "agent");
    const r = await loader.saveDoc(it, "design", "mine", "base");
    assert.match(r.refused, /^The merge failed: git merge-file error\. Nothing was saved\. Your text is still in the box\.$/);
    assert.equal(files.get(P), "agent");
    assert.equal(f.opened.length, 0);
    assert.equal(rms(f).length, 1);
  }
});

test("saveDoc: another tab, or an item with no file for the tab, is refused and nothing runs", async () => {
  const { f, writes, loader } = setup(undefined, "old");
  const no = { refused: "That file is not on this track now. Nothing was saved." };
  assert.deepEqual(await loader.saveDoc(it, "pr", "x", "old"), no);
  assert.deepEqual(await loader.saveDoc(it, "plan", "x", "old"), no);
  assert.deepEqual(await loader.saveDoc(null, "design", "x", "old"), no);
  assert.equal(f.calls.length, 0);
  assert.equal(writes.length, 0);
});

test("saveDoc: a file removed since is merged against an empty theirs and written expecting no file", async () => {
  const { f, files, loader } = setup({ code: 0, stdout: "mine", stderr: "" }); // no file; the first write expects "base"
  assert.deepEqual(await loader.saveDoc(it, "design", "mine", "base"), { done: { text: "Merged with the agent's edit and saved.", bad: false } });
  const tmp = f.calls.find((c) => c.cmd === "git").args.at(-1).replace(/\.theirs$/, "");
  assert.equal(files.get(tmp + ".theirs"), "");
  assert.equal(files.get(P), "mine"); // the final write expected null: the file did not exist
});

test("saveDoc: openAgent throwing gives the bad done line", async () => {
  const { loader } = setup({ code: 2, stdout: "<<<<", stderr: "" }, "agent", { openAgent: () => { throw new Error("no pane"); } });
  assert.deepEqual(await loader.saveDoc(it, "design", "mine", "base"), { done: { text: "Saved with conflict markers, and no agent started: no pane", bad: true } });
});

test("saveDoc: a file that changed again during the merge refuses", async () => {
  const s = setup({ code: 0, stdout: "merged", stderr: "" }, "agent");
  const orig = s.f.A.exec;
  s.f.A.exec = async (cmd, args, o) => { const r = await orig(cmd, args, o); if (cmd === "git") s.files.set(P, "agent again"); return r; };
  const r = await s.loader.saveDoc(it, "design", "mine", "base");
  assert.equal(r.refused, "The file changed again while it was saved. Nothing was saved. Your text is still in the box. Save again.");
  assert.equal(s.files.get(P), "agent again");
});

test("saveDoc: a Save while the file still holds conflict markers is refused: no merge, no write, no second agent", async () => {
  const marked = "a\n<<<<<<< yours\nmine\n=======\ntheirs\n>>>>>>> agent\n";
  const { f, files, writes, loader } = setup(undefined, marked);
  const r = await loader.saveDoc(it, "design", "mine again", "a\n");
  assert.match(r.refused, /conflict markers/);
  assert.equal(files.get(P), marked);
  assert.equal(writes.length, 0);
  assert.equal(f.calls.filter((c) => c.cmd === "git").length, 0);
  assert.equal(f.opened.length, 0);
});

test("saveDoc: web rejects a changed file identity and preserves write errors", async () => {
  const s = setup(undefined, "old", { isStale: e => e.code === "STALE", writeText: async () => { throw new Error("EACCES"); } });
  assert.match((await s.loader.saveDoc(it, "design", "new", "old", { file: "other" })).refused, /not on this track/);
  assert.match((await s.loader.saveDoc(it, "design", "new", "old", { file: it.design })).refused, /EACCES/);
  assert.equal(s.f.calls.length, 0);
});

test("saveDoc: typed stale merges, write errors refuse, and recovery is reported", async () => {
  for (const secondError of [false, true]) {
    let count = 0;
    const s = setup({ code: 1, stdout: "markers", stderr: "" }, "agent", {
      isStale: e => e.code === "STALE",
      writeText: async path => {
        if (path !== P) return;
        if (++count === 1) throw Object.assign(new Error("stale"), { code: "STALE" });
        if (secondError) throw new Error("EACCES");
        return { recovery: "/tmp/previous.md", concurrent: true };
      },
    });
    const r = await s.loader.saveDoc(it, "design", "mine", "base");
    if (secondError) assert.match(r.refused, /EACCES/);
    else { assert.match(r.done.text, /previous.md/); assert.match(r.done.text, /Saved with conflict markers.*no agent started.*review/i); assert.equal(r.done.bad, true); }
    assert.equal(s.f.opened.length, 0);
  }
  const s = setup(undefined, "old", { writeText: async () => ({ recovery: "/tmp/previous.md", concurrent: false }) });
  assert.match((await s.loader.saveDoc(it, "design", "new", "old")).done.text, /previous.md/);
});

test("web stale read preserves permission error", async () => {
  const s = setup(undefined, "old", { isStale: e => e.code === "STALE", writeText: async () => { throw Object.assign(new Error("stale"), { code: "STALE" }); }, readText: async () => { throw Object.assign(new Error("read EACCES"), { code: "EACCES" }); } });
  assert.match((await s.loader.saveDoc(it, "design", "new", "old")).refused, /read EACCES/);
  assert.equal(s.f.calls.length, 0);
});

test("conflict agent failure retains recovery and warning", async () => {
  let count = 0;
  const s = setup({ code: 1, stdout: "markers", stderr: "" }, "agent", { isStale: e => e.code === "STALE", writeText: async path => { if (path !== P) return; if (++count === 1) throw Object.assign(new Error("stale"), { code: "STALE" }); return { recovery: "/tmp/previous", warning: "check it" }; }, openAgent: () => { throw new Error("no pane"); } });
  const r = await s.loader.saveDoc(it, "design", "mine", "base");
  assert.match(r.done.text, /previous/);
  assert.match(r.done.text, /check it/);
  assert.equal(r.done.bad, true);
});

test("web first write EACCES refuses without a merge", async () => {
  const s = setup(undefined, "old", { isStale: e => e.code === "STALE", writeText: async () => { throw new Error("EACCES"); } });
  assert.match((await s.loader.saveDoc(it, "design", "new", "old")).refused, /EACCES/);
  assert.equal(s.f.calls.length, 0);
});

test("web second write EACCES preserves the error and typed stale refuses changed again", async () => {
  for (const code of ["EACCES", "STALE"]) {
    let count = 0;
    const s = setup({ code: 0, stdout: "merged", stderr: "" }, "agent", { isStale: e => e.code === "STALE", writeText: async path => { if (path !== P) return; throw Object.assign(new Error(++count === 1 ? "stale" : code), { code: count === 1 ? "STALE" : code }); } });
    const r = await s.loader.saveDoc(it, "design", "mine", "base");
    assert.match(r.refused, code === "STALE" ? /changed again/ : /EACCES/);
    assert.equal(s.f.opened.length, 0);
  }
});

test("concurrent creation asks to review without claiming a retained version", async () => {
  const s = setup(undefined, "old", { writeText: async () => ({ recovery: null, concurrent: true }) });
  const r = await s.loader.saveDoc(it, "design", "new", "old");
  assert.match(r.done.text, /Review the saved file and your text/);
  assert.doesNotMatch(r.done.text, /retained version/);
});

test("changed scratch inputs refuse before merging", async () => {
  for (const result of [{ concurrent: true }, { warning: "scratch changed" }]) {
    const s = setup(undefined, "agent", { isStale: e => e.code === "STALE", writeText: async path => { if (path === P) throw Object.assign(new Error("stale"), { code: "STALE" }); return result; } });
    const r = await s.loader.saveDoc(it, "design", "mine", "base");
    assert.match(r.refused, /scratch changed|merge inputs/);
    assert.equal(s.f.calls.filter(c => c.cmd === "git").length, 0);
    assert.equal(s.f.opened.length, 0);
  }
});

test("a later save uses submitted text as base and keeps a clean agent merge", async () => {
  const { mkdtempSync, writeFileSync, rmSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const { spawnSync } = await import("node:child_process");
  const dir = mkdtempSync(join(tmpdir(), "forge-merge-"));
  try {
    for (const agentEdit of [false, true]) {
      let disk = agentEdit ? "a\nkeep\nagent\n" : "a\nkeep\n";
      const f = fake((cmd, args) => {
        if (cmd !== "git") return { code: 0 };
        const r = spawnSync(cmd, args, { encoding: "utf8" });
        return { code: r.status, stdout: r.stdout, stderr: r.stderr };
      }, {
        scratch: async () => dir,
        readText: async () => disk,
        writeText: async (path, text, expected) => {
          if (path !== P) return writeFileSync(path, text);
          if (disk !== expected) throw Error("stale");
          disk = text;
        },
      });
      const loader = createLoader(f.A); loader.homeModel = () => [{ items: [it] }]; loader.loadMuster = async () => true; loader.moved = async () => null;
      const base = "a\nkeep\n", submitted = "ab\nkeep\n", pending = "abc\nkeep\n";
      assert.equal((await loader.saveDoc(it, "design", submitted, base)).done.bad, false);
      assert.equal((await loader.saveDoc(it, "design", pending, submitted)).done.bad, false);
      assert.equal(disk, agentEdit ? "abc\nkeep\nagent\n" : pending);
      assert.equal(f.opened.length, 0);
    }
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

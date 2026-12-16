// Web Home's adapter for the loader core (herdr/mods/forge/load.js): commands through node:child_process, a cache in memory, one machine.
import { execFile, spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { createHash } from "node:crypto";
import { readFile, readdir, writeFile, rename, rm, mkdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, dirname, basename, resolve } from "node:path";
import { makeCheck } from "./release-code.js";
import { herdrApp } from "./herdr-app.js";
import { localFolders } from "../herdr/mods/forge/load.js";

const defaultFs = { readText: (p) => readFile(p, "utf8"), readdir: (p, o) => readdir(p, o), writeFile, rename, rm, mkdir };

export function run(cmd, args, { cwd, on = null, timeout = 30000, input } = {}) {
  if (on) return Promise.reject(new Error("web Home runs commands on its own machine only"));
  return new Promise((resolve, reject) => {
    const child = execFile(cmd, args, { cwd, timeout, maxBuffer: 64 * 1024 * 1024, env: process.env }, (err, stdout, stderr) => {
      if (!err) resolve({ code: 0, stdout, stderr });
      else if (typeof err.code === "number") resolve({ code: err.code, stdout, stderr });
      else reject(err);
    });
    child.stdin?.end(input ?? undefined);
  });
}

// A command that prints for a long time (muster relay watch): its stdout by line, its end, and stop(). stderr is ignored.
export function stream(cmd, args, env = process.env) {
  const lines = [], ends = [];
  let ended = false;
  const child = spawn(cmd, args, { env, stdio: ["ignore", "pipe", "ignore"] });
  const end = () => { if (!ended) { ended = true; ends.forEach((fn) => fn()); } }; // a command that cannot start ends the stream too
  createInterface({ input: child.stdout }).on("line", (l) => lines.forEach((fn) => fn(l)));
  child.once("close", end);
  child.once("error", end);
  // an onEnd added after the end still runs
  return { onLine: (fn) => lines.push(fn), onEnd: (fn) => (ended ? fn() : ends.push(fn)), stop: () => { child.kill("SIGTERM"); } };
}

// The token of a confirm page (actions.js answer): short enough for a hidden field. It tells a changed request from the one shown; the lock is what stops another sender.
// A pid that no process has (a server that crashed). EPERM: the process is there but is another user's.
let saves = Date.now(); // each save's own temp name, across every adapter in this process; from the clock, so a server that gets a crashed server's pid starts past its names
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch (e) { return e.code === "EPERM"; } };

export const digest = (text) => createHash("sha1").update(text).digest("hex");

export function nodeAdapter({ exec = run, env = process.env, fs = defaultFs, mux = herdrApp(exec, env), also = null } = {}) {
  const store = new Map(), saving = new Map(); // saving: each document's last save, so the next one waits for it
  let last = { up: false, agents: [], folders: [], spaces: [] }, first = []; // first: the last good agents of the first multiplexer
  const look = async () => {
    const [now, more] = await Promise.all([mux.look(), also ? also.look().catch(() => null) : null]); // a second multiplexer that cannot be read adds nothing
    first = now.agents ?? first;
    last = { ...now, agents: [...first, ...(more?.agents ?? [])], relays: now.relays ?? more?.relays ?? last.relays }; // a list that could not be read keeps the last one
  };
  return {
    exec,
    digest,
    checkCode: makeCheck(exec),
    cache: { get: (k) => store.get(k), set: (k, v) => { if (v === null) store.delete(k); else store.set(k, v); } },
    home: () => env.HOME,
    readText: (path, on = null) => on ? Promise.reject(new Error("web Home reads files on its own machine only")) : fs.readText(path),
    // One save per document at a time in this server (`saving`, by resolved path), so two taps never both pass the compare. The compare runs after the temp write, just before the rename. The temp name holds this server's pid, so two servers never share one; a save removes the temp files that a server no longer running left beside its document.
    // ponytail: an agent does not wait for this server: its write in the gap between the compare and the rename (a read and a rename long) is still replaced unseen, and a symlink becomes a plain file. No lock file closes that gap, because agents would not take it.
    isStale: (e) => e?.code === "STALE",
    writeText: (path, text, expected) => {
      path = resolve(path);
      const save = (saving.get(path) ?? Promise.resolve()).then(async () => {
        const dir = dirname(path), stem = `.${basename(path)}.forge-`, tmp = join(dir, `${stem}${process.pid}-${++saves}`);
        try {
          await fs.writeFile(tmp, text, { flag: "wx" }); // a new file only: never through a link, a pipe or a folder put at that name
          const now = await fs.readText(path).catch((e) => { if (e?.code === "ENOENT") return null; throw e; });
          if (now !== expected) throw Object.assign(new Error("stale"), { code: "STALE" });
          await fs.rename(tmp, path);
        } catch (e) { await fs.rm(tmp, { force: true }); throw e; }
        for (const name of await fs.readdir(dir).catch(() => [])) {
          const pid = Number(/^(\d+)-\d+$/.exec(name.startsWith(stem) ? name.slice(stem.length) : "")?.[1]);
          if (pid && pid !== process.pid && !alive(pid)) await fs.rm(join(dir, name), { force: true }).catch(() => {}); // the text is saved: a leftover that cannot go fails nothing
        }
      });
      const done = save.catch(() => {});
      saving.set(path, done);
      done.then(() => { if (saving.get(path) === done) saving.delete(path); });
      return save;
    },
    scratch: async () => { const dir = join(tmpdir(), "forge-merge"); await fs.mkdir(dir, { recursive: true }); return dir; },
    look,
    folders: async () => {
      await look();
      return { groups: [...last.folders.map((p) => ({ on: null, paths: [p] })), ...await localFolders(fs, env.HOME, `${env.HERDR_APP_HOME ?? `${env.HOME}/.config/herdr-app`}/forge-repos`)], machines: [], ready: true };
    },
    agents: (on) => (on ? [] : last.agents),
    agentKinds: (on) => (on ? Promise.resolve(null) : mux.kinds()),
    openAgent: ({ folder, on, argv, task }) => on ? Promise.reject(new Error("web Home starts agents on its own machine only")) : mux.open({ folder, argv, task }),
    focus: (address) => (mux.tabs ? mux : also ?? mux).focus(address), // a tab is the Herdr app's, also when the relay opens agents
    stream: (cmd, args) => stream(cmd, args, env),
    // The agents' event stream (watch.js): the first multiplexer's, else the other's, else null.
    events: async () => (await mux.events((c, a) => stream(c, a, env))) ?? (also ? await also.events((c, a) => stream(c, a, env)) : null),
    up: () => last.up,
    relays: () => last.relays ?? [],
  };
}

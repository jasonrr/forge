// Web Home's adapter for the loader core (load.js): commands through node:child_process, a cache in memory, one machine.
import { execFile, spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { createHash } from "node:crypto";
import { readFile, readdir, mkdir, mkdtemp, realpath, rmdir, stat } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, dirname, basename } from "node:path";
import { fileURLToPath } from "node:url";
import { makeCheck } from "./release-code.js";
import { herdrApp } from "./herdr-app.js";
import { localFolders } from "./load.js";

const defaultFs = { readText: (p) => readFile(p, "utf8"), readdir, mkdir, mkdtemp, realpath, rmdir, stat };
const saveHelper = fileURLToPath(new URL("./save-document.py", import.meta.url));
const saving = new Map(); // last pending save by canonical path, shared by all adapters in this process

export function run(cmd, args, { cwd, on = null, timeout = 30000, killSignal, input } = {}) {
  if (on) return Promise.reject(new Error("web Home runs commands on its own machine only"));
  return new Promise((resolve, reject) => {
    const child = execFile(cmd, args, { cwd, timeout, killSignal, maxBuffer: 64 * 1024 * 1024, env: process.env }, (err, stdout, stderr) => {
      if (!err) resolve({ code: 0, stdout, stderr });
      else if (typeof err.code === "number") resolve({ code: err.code, stdout, stderr });
      else reject(err);
    });
    // A child that exits early can close stdin while a large edit is still being sent.
    child.stdin?.on("error", (err) => { if (err.code !== "EPIPE") reject(err); });
    child.stdin?.end(input ?? undefined);
  });
}

// A command that prints for a long time (muster relay watch): its stdout by line, its end, and stop(). stderr is ignored.
export function stream(cmd, args, env = process.env) {
  const lines = [], ends = [], held = []; // held: the lines that came before the first listener (events() gives a stream only when every file has answered)
  let ended = false;
  const child = spawn(cmd, args, { env, stdio: ["ignore", "pipe", "ignore"] });
  const finish = () => { if (ended && !held.length) ends.splice(0).forEach((fn) => fn()); }; // no end before the held lines
  const end = () => { if (!ended) { ended = true; finish(); } }; // a command that cannot start ends the stream too
  createInterface({ input: child.stdout }).on("line", (l) => (lines.length ? lines.forEach((fn) => fn(l)) : held.push(l)));
  child.once("close", end);
  child.once("error", end);
  // an onEnd added after the end still runs
  return { onLine: (fn) => { lines.push(fn); held.splice(0).forEach((l) => fn(l)); finish(); }, onEnd: (fn) => { ends.push(fn); finish(); }, stop: () => { child.kill("SIGTERM"); } };
}

// The token of a confirm page (actions.js answer): short enough for a hidden field. It tells a changed request from the one shown; the lock is what stops another sender.
export const digest = (text) => createHash("sha1").update(text).digest("hex");

export function nodeAdapter({ exec = run, env = process.env, fs = defaultFs, muxes = [herdrApp(exec, env)], wait = 2000 } = {}) {
  const store = new Map();
  // muxes: the multiplexer files. The first one's place is the default; the first file of a place in the list starts its agents, and in the Terminal place the file that setTerminal names. how: "terminal", "forge" or none (the default).
  const place = muxes[0].place, named = (name) => muxes.find((m) => m.name === name);
  let terminal = null;
  const starter = (how) => { const p = how || place; return (p === "terminal" && terminal) || muxes.find((m) => m.place === p); };
  const NOBODY = "No program opens that agent.";
  const kept = new Map(); // by file name: its last good agents
  const up = new Map(), dirs = new Map(); // by file name, so a read of some files leaves the others as they were
  let relays = [], missed = []; // missed: the files whose agents the last look did not read: they are as they were
  const failed = new Set();
  const read = async (m) => {
    const now = await m.look().catch(() => null);
    if (now?.agents) { kept.set(m.name, now.agents); failed.delete(m.name); } else failed.add(m.name);
    up.set(m.name, !!now?.up);
    dirs.set(m.name, now?.folders ?? []);
    if (now?.relays) relays = now.relays;
  };
  // The files whose event stream does not tell every change (polled). A read can take longer than the 5 s between two calls, so one that runs is shared:
  // a polled file is never read twice at once, so no old read lands after a new one. Each file has its own read, so one that hangs holds up no other.
  const polling = new Map(), polled = new Set(); // by file name: the read that runs, and the files that were read once
  // After its first read, a caller waits for a polled file for `wait` ms at most, and has what it gave before; its read lands later.
  const pollOne = (m) => {
    if (!polling.has(m.name)) polling.set(m.name, read(m).finally(() => { polling.delete(m.name); polled.add(m.name); }));
    if (!polled.has(m.name)) return polling.get(m.name);
    let timer;
    const timeout = new Promise((resolve) => {
      timer = setTimeout(resolve, wait);
    });
    return Promise.race([polling.get(m.name), timeout]).finally(() => clearTimeout(timer));
  };
  const poll = async () => { await Promise.all(muxes.filter((m) => m.polled).map(pollOne)); };
  // A page, a tap and a change of another file wait here.
  const look = async () => { await Promise.all([...muxes.filter((m) => !m.polled).map(read), poll()]); missed = muxes.map((m) => m.name).filter((name) => failed.has(name) || polling.has(name)); };
  return {
    exec,
    digest,
    checkCode: makeCheck(exec),
    cache: { get: (k) => store.get(k), set: (k, v) => { if (v === null) store.delete(k); else store.set(k, v); } },
    home: () => env.HOME,
    async directoryId(path) {
      const { dev, ino, birthtimeNs } = await fs.stat(path, { bigint: true });
      return `${dev}:${ino}:${birthtimeNs}`;
    },
    async readText(path, on = null, limit) { // limit (bytes): a file over it is not read
      if (on) throw new Error("web Home reads files on its own machine only");
      if (limit !== undefined && (await fs.stat(path)).size > limit) throw Object.assign(new Error(`${path} is over the limit of ${limit} bytes`), { code: "TOO_BIG" });
      return fs.readText(path);
    },
    isStale: (e) => e?.code === "STALE",
    async writeText(path, text, expected, recoveryDir) {
      path = await fs.realpath(path).catch(async (e) => {
        if (e?.code !== "ENOENT") throw e;
        return join(await fs.realpath(dirname(path)), basename(path));
      });
      const save = (saving.get(path) ?? Promise.resolve()).then(async () => {
        const directory = await fs.mkdtemp(join(recoveryDir ?? dirname(path), ".forge-save-"));
        const previous = join(directory, "previous.md");
        let result;
        try {
          const { code, stdout, stderr } = await exec("python3", [saveHelper], {
            input: JSON.stringify({ path, text, expected, directory }),
          });
          if (code !== 0) throw new Error(stderr.trim() || `Save helper exited with status ${code}`);
          result = JSON.parse(stdout);
          const success = result?.ok === true && (result.recovery === null || result.recovery === previous)
            && typeof result.concurrent === "boolean" && (result.warning === null || typeof result.warning === "string");
          const failure = result?.ok === false && typeof result.code === "string" && typeof result.message === "string";
          if (!success && !failure) throw new Error("Invalid response from the save helper");
        } catch (e) {
          if (e?.code === "ENOENT") {
            // The executable never started. Remove only the empty directory we made for it.
            await fs.rmdir(directory).catch(() => {});
            throw Object.assign(new Error("Web Home requires python3 to save documents"), { code: "ENOENT" });
          }
          throw new Error(`The document may have been saved. Check ${path} and the recovery directory ${directory} (${e.message})`);
        }
        if (!result.ok) throw Object.assign(new Error(result.message), { code: result.code });
        const { recovery, concurrent, warning } = result;
        return { recovery, concurrent, warning };
      });
      const done = save.catch(() => {});
      saving.set(path, done);
      done.then(() => { if (saving.get(path) === done) saving.delete(path); });
      return save;
    },
    scratch: async () => { const dir = join(tmpdir(), "forge-merge"); await fs.mkdir(dir, { recursive: true }); return dir; },
    look,
    poll,
    folders: async () => {
      await look();
      const folders = muxes.flatMap((m) => dirs.get(m.name) ?? []);
      return { groups: [...folders.map((p) => ({ on: null, paths: [p] })), ...await localFolders(fs, env.HOME, `${env.HERDR_APP_HOME ?? `${env.HOME}/.config/herdr-app`}/forge-repos`)], machines: [], ready: true };
    },
    agents: (on) => on ? [] : muxes.flatMap((m) => (kept.get(m.name) ?? []).map((a) => ({ ...a, mux: m.name }))),
    agentKinds: (on) => (on ? Promise.resolve(null) : starter().kinds()),
    first: place, // the place of a start that names none
    setTerminal: (name) => { const m = named(name); if (m?.place === "terminal") terminal = m; },
    terminal: () => starter("terminal"),
    kindsOf: async (how) => (await starter(how)?.kinds()) ?? null, // the agent kinds that place can start; null: not known
    openAgent: async ({ folder, on, argv, task, how, mode }) => {
      if (on) throw new Error("web Home starts agents on its own machine only");
      const m = starter(how);
      if (!m) throw new Error("No program opens an agent there.");
      return { ...await m.open({ folder, argv, task, ...(mode ? { mode } : {}) }), mux: m.name };
    },
    offOf: (name) => { const m = named(name); return m ? (up.get(name) ? null : m.off) : NOBODY; }, // why that file's agents cannot be opened now, or null
    focus: async (address, mux) => { // only the file that lists the agent: an address alone names none
      const m = named(mux);
      if (!m) throw new Error(NOBODY);
      return m.focus(address);
    },
    stream: (cmd, args) => stream(cmd, args, env),
    // The agents' event streams (watch.js), one for each file that has one. have: the names that are followed already; those files are not asked.
    events: async (have = new Set()) => (await Promise.all(muxes.filter((m) => !have.has(m.name)).map(async (m) => {
      const s = await m.events((c, a) => stream(c, a, env)).catch(() => null); // one file that fails loses no other's stream
      return s ? { name: m.name, stream: s, skipFirst: !!m.eventsStartWithList } : null;
    }))).filter(Boolean),
    missed: () => missed,
    up: (how) => !!up.get(starter(how)?.name),
    relays: () => relays,
  };
}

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
export const digest = (text) => createHash("sha1").update(text).digest("hex");

export function nodeAdapter({ exec = run, env = process.env, fs = defaultFs, mux = herdrApp(exec, env), also = null } = {}) {
  const store = new Map();
  // The two places an agent opens: "terminal" (the Herdr app, the one with tabs) and "forge" (the relay). mux is the default of the server (--multiplexer), also the other one.
  const place = mux.tabs ? "terminal" : "forge", second = mux.tabs ? "forge" : "terminal", muxOf = (how) => (!how || how === place ? mux : how === second ? also : null);
  let last = { up: false, agents: [], folders: [], spaces: [] }, ups = {}, first = []; // first: the last good agents of the first multiplexer
  const look = async () => {
    const [now, more] = await Promise.all([mux.look(), also ? also.look().catch(() => null) : null]); // a second multiplexer that cannot be read adds nothing
    first = now.agents ?? first;
    ups = { [place]: !!now.up, [second]: !!more?.up };
    last = { ...now, folders: [...(now.folders ?? []), ...(more?.folders ?? [])], agents: [...first, ...(more?.agents ?? [])], relays: now.relays ?? more?.relays ?? last.relays }; // a list that could not be read keeps the last one
  };
  return {
    exec,
    digest,
    checkCode: makeCheck(exec),
    cache: { get: (k) => store.get(k), set: (k, v) => { if (v === null) store.delete(k); else store.set(k, v); } },
    home: () => env.HOME,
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
    folders: async () => {
      await look();
      return { groups: [...last.folders.map((p) => ({ on: null, paths: [p] })), ...await localFolders(fs, env.HOME, `${env.HERDR_APP_HOME ?? `${env.HOME}/.config/herdr-app`}/forge-repos`)], machines: [], ready: true };
    },
    agents: (on) => (on ? [] : last.agents),
    agentKinds: (on) => (on ? Promise.resolve(null) : mux.kinds()),
    first: place, // the place of a start that names none
    kindsOf: async (how) => (await muxOf(how)?.kinds()) ?? null, // the agent kinds that place can start; null: not known
    openAgent: ({ folder, on, argv, task, how, mode }) => on ? Promise.reject(new Error("web Home starts agents on its own machine only")) : muxOf(how)?.open({ folder, argv, task, ...(mode ? { mode } : {}) }) ?? Promise.reject(new Error("No program opens an agent there.")),
    focus: (address) => (mux.tabs ? mux : also ?? mux).focus(address), // a tab is the Herdr app's, also when the relay opens agents
    stream: (cmd, args) => stream(cmd, args, env),
    // The agents' event stream (watch.js): the first multiplexer's, else the other's, else null.
    events: async () => (await mux.events((c, a) => stream(c, a, env))) ?? (also ? await also.events((c, a) => stream(c, a, env)) : null),
    up: (how) => (how ? !!ups[how] : last.up), // how: one place; none: the default one
    relays: () => last.relays ?? [],
  };
}

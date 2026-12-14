// Web Home's adapter for the loader core (herdr/mods/forge/load.js): commands through node:child_process, a cache in memory, one machine.
import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { readFile, readdir } from "node:fs/promises";
import { herdrApp } from "./herdr-app.js";
import { localFolders } from "../herdr/mods/forge/load.js";

const defaultFs = { readText: (p) => readFile(p, "utf8"), readdir: (p, o) => readdir(p, o) };

export function run(cmd, args, { cwd, on = null, timeout = 30000 } = {}) {
  if (on) return Promise.reject(new Error("web Home runs commands on its own machine only"));
  return new Promise((resolve, reject) => {
    const child = execFile(cmd, args, { cwd, timeout, maxBuffer: 64 * 1024 * 1024, env: process.env }, (err, stdout, stderr) => {
      if (!err) resolve({ code: 0, stdout, stderr });
      else if (typeof err.code === "number") resolve({ code: err.code, stdout, stderr });
      else reject(err);
    });
    child.stdin?.end();
  });
}

// The token of a confirm page (load.js answer): short enough for a hidden field. It tells a changed request from the one shown; the lock is what stops another sender.
export const digest = (text) => createHash("sha1").update(text).digest("hex");

export function nodeAdapter({ exec = run, env = process.env, fs = defaultFs, mux = herdrApp(exec, env), also = null } = {}) {
  const store = new Map();
  let last = { up: false, agents: [], folders: [], spaces: [] };
  const look = async () => {
    const now = await mux.look();
    const more = also ? await also.look().catch(() => null) : null; // a second multiplexer that cannot be read adds nothing
    const agents = now.agents === null ? null : [...now.agents, ...(more?.agents ?? [])];
    last = { ...now, agents: agents ?? last.agents, relays: now.relays ?? more?.relays ?? [] }; // a list that could not be read keeps the last one
  };
  return {
    exec,
    digest,
    cache: { get: (k) => store.get(k), set: (k, v) => { if (v === null) store.delete(k); else store.set(k, v); } },
    home: () => env.HOME,
    readText: (path, on = null) => on ? Promise.reject(new Error("web Home reads files on its own machine only")) : fs.readText(path),
    look,
    folders: async () => {
      await look();
      return { groups: [...last.folders.map((p) => ({ on: null, paths: [p] })), ...await localFolders(fs, env.HOME, `${env.HERDR_APP_HOME ?? `${env.HOME}/.config/herdr-app`}/forge-repos`)], machines: [], ready: true };
    },
    agents: (on) => (on ? [] : last.agents),
    agentKinds: (on) => (on ? Promise.resolve(null) : mux.kinds()),
    openAgent: ({ folder, on, argv, task }) => on ? Promise.reject(new Error("web Home starts agents on its own machine only")) : mux.open({ folder, argv, task }),
    up: () => last.up,
    relays: () => last.relays ?? [],
  };
}

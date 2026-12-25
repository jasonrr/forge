// Web Home's file for Rex. The Rex rules are in multiplexers/rex.py: this file calls it, and runs no rex command but events.
import { fileURLToPath } from "node:url";
import { agentKinds } from "./herdr-app.js";

const HELPER = fileURLToPath(new URL("../multiplexers/rex.py", import.meta.url));
const START = fileURLToPath(new URL("../multiplexers/codex-start.sh", import.meta.url)); // a Codex with an app-server of its own
const KINDS = new Set(["claude", "codex", "pi", "omp"]);
const UNSURE = "Rex did not confirm the start. Look in Rex before you start it again.";

// A client that came or went, not a change. look()'s own rex calls are such clients, so these lines would make each look cause the next.
const CAME_OR_WENT = new Set(["client_connected", "client_disconnected"]);
const noise = (line) => {
  try {
    const e = JSON.parse(line);
    return e?.type === "session_event" && CAME_OR_WENT.has(e.payload?.event?.type);
  } catch { return false; }
};

export function rexMux(exec, env = {}) {
  let rows = new Map(), up = false; // address → kind, from the last good look: focus gets no kind from its caller
  const helper = (args, opts) => exec("python3", [HELPER, ...args], opts);
  async function listed() {
    try {
      const r = await helper(["list"]);
      return r.code === 0 ? JSON.parse(r.stdout) : null;
    } catch { return null; }
  }
  async function trackOf({ address, kind, pid }) {
    try {
      const r = await exec("muster", ["track", "--resolve", "--multiplexer", "rex", "--pane", address, "--agent", kind, "--reporter", String(pid)]);
      return r.code === 0 ? r.stdout.trim() : "";
    } catch { return ""; } // no muster
  }
  return {
    name: "rex",
    place: "terminal",
    off: "Rex does not answer on this machine.",
    says: "Opens in a Rex block on your Mac. Has your tools and logins. You can also chat with it here.",
    polled: true, // rex events reports no change of program status, so the 5 s timer reads Rex
    async look() {
      const list = await listed();
      up = !!list?.up;
      if (!list) return { up, agents: null, folders: [], spaces: [] }; // null: Rex could not be read, which is not "no agents"
      rows = new Map(list.agents.map((a) => [a.address, a.kind]));
      const agents = [];
      // ponytail: one muster call per Rex agent per read, all at once; ask the helper for the bindings in one call if it gets slow
      const tracks = await Promise.all(list.agents.map(trackOf));
      list.agents.forEach((a, i) => agents.push({ address: a.address, status: a.status, key: a.kind, cwd: a.cwd, ...(tracks[i] ? { track: tracks[i] } : {}) }));
      return { up, agents, folders: [...new Set(agents.map((a) => a.cwd))], spaces: [] };
    },
    kinds: () => agentKinds(exec, env),
    async open({ folder, argv, task, mode }) {
      const kind = argv[0]?.split("/").pop();
      if (!KINDS.has(kind)) throw new Error("Rex starts only claude, codex, pi and omp.");
      // A block gets the Rex server's environment, so an agent that may ask has FORGE_NEVER_ASK taken out, as launch-worker does.
      const line = ["env", ...(mode ? ["FORGE_NEVER_ASK=1"] : ["-u", "FORGE_NEVER_ASK"]), ...(kind === "codex" ? ["sh", START] : []), ...argv, ...(typeof task === "string" && task !== "" ? ["--", task] : [])];
      // 120 s: a Codex with its own server can take over a minute. One call only: a start that is not confirmed may run.
      const r = await helper(["launch", folder, kind, JSON.stringify(line)], { timeout: 120000 }).catch(() => null);
      if (r?.code === 1) throw new Error(r.stderr.trim() || "the multiplexer refused");
      if (r?.code !== 0) throw Object.assign(new Error(UNSURE), { uncertain: true }); // the agent may run
      return { folder, address: r.stdout.trim() };
    },
    async focus(address) {
      const kind = rows.get(address);
      if (!kind) throw new Error("That agent is not in Rex now.");
      const r = await helper(["focus", address, kind]);
      if (r.code !== 0) throw new Error(r.stderr.trim() || "the multiplexer refused");
    },
    // null when the last look found no server, so nothing runs rex events in vain.
    async events(stream) {
      if (!up) return null;
      const s = stream("rex", ["--autostart=false", "events", "--json"]);
      return { ...s, onLine: (fn) => s.onLine((l) => { if (!noise(l)) fn(l); }) };
    },
  };
}

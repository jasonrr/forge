// What the terminal files share: the kinds each program is proven to start, the start line, an agent's track, and the file of a program that has a helper.
import { fileURLToPath } from "node:url";
import { agentKinds } from "./herdr-app.js";

const START = fileURLToPath(new URL("../multiplexers/codex-start.sh", import.meta.url)); // a Codex with an app-server of its own
// The kinds whose plain row passes in engine/tests/contract/launch/gate.json (terminal.test.js holds both equal). Without it Start offers a kind nobody saw start there.
export const PROVEN = { tmux: ["claude", "codex", "pi", "omp"], rex: ["claude", "codex", "pi", "omp"], orca: ["codex", "pi", "omp"], herdr: ["pi", "omp"] };
export const kindOf = (argv) => argv[0]?.split("/").pop();
export const KINDS = ["claude", "codex", "pi", "omp"]; // every kind a row can have: a program lists more kinds than it is proven to start
const notProven = (name) => `${name} is not proven there. Pick another agent or another place.`;

// The kinds of this machine; one that is installed and not proven in that program counts as not installed there, with why.
export async function kindsIn(mux, exec, env) {
  return (await agentKinds(exec, env))?.map((k) => (!k.installed || PROVEN[mux].includes(k.key) ? k : { ...k, installed: false, why: notProven(k.name) })) ?? null;
}
// Before anything is made. A caller with no list of kinds falls back to Claude, so the list alone is no gate.
export function mustStart(mux, argv, label) {
  const kind = kindOf(argv);
  if (!PROVEN[mux].includes(kind)) throw new Error(`${label} starts only ${PROVEN[mux].join(", ").replace(/, ([^,]*)$/, " and $1")}.`);
  return kind;
}
// A terminal gets its server's environment, so an agent that may ask has FORGE_NEVER_ASK taken out.
export const startLine = ({ argv, task, mode }) => ["env", ...(mode ? ["FORGE_NEVER_ASK=1"] : ["-u", "FORGE_NEVER_ASK"]), ...(kindOf(argv) === "codex" ? ["sh", START] : []), ...argv, ...(typeof task === "string" && task !== "" ? ["--", task] : [])];
// The worktree that muster bound to this terminal, "" for none, null when nobody can say now (exit 3). pid: the agent's process, when the file knows it.
export async function trackOf(exec, mux, { address, kind, pid }) {
  try {
    const r = await exec("muster", ["track", "--resolve", "--multiplexer", mux, "--pane", address, "--agent", kind, ...(pid ? ["--reporter", String(pid)] : [])]);
    return r.code === 0 ? r.stdout.trim() : r.code === 3 ? null : "";
  } catch { return null; }
}
// { address, kind, cwd, status, pid? } of a program → the rows of look().
// known: the file's own Map of address → track. An owner that cannot be proven now (an agent with a child agent) is not "no track":
// without the last answer the worktree's row says "no agent" and starts a second one there.
// ponytail: one muster call per agent per read, all at once; one call for all bindings if it gets slow
export async function rowsOf(exec, mux, list, known) {
  const tracks = await Promise.all(list.map(async (a) => (await trackOf(exec, mux, a)) ?? known.get(a.address) ?? ""));
  known.clear();
  list.forEach((a, i) => known.set(a.address, tracks[i]));
  return list.map((a, i) => ({ address: a.address, status: a.status, key: a.kind, cwd: a.cwd, ...(tracks[i] ? { track: tracks[i] } : {}) }));
}
// A command that got no answer before the start. Its error loses killed and signal, or the start reads as lost and is held as one that may run.
export const noAnswer = (label) => (e) => { throw Object.assign(new Error(e.killed ? `${label} did not answer in time.` : e.message), { code: e.code }); };
export const unsure = (label) => Object.assign(new Error(`${label} did not confirm the start. Look in ${label} before you start it again.`), { uncertain: true });

// The file of a program whose rules are in multiplexers/<helper>, with the commands list, launch and focus.
export function helperMux({ name, label, helper, where }, exec, env = {}) {
  const path = fileURLToPath(new URL(`../multiplexers/${helper}`, import.meta.url));
  const known = new Map();
  let rows = new Map(), up = false; // address → kind, from the last good look: focus gets no kind from its caller
  const call = (args, opts) => exec("python3", [path, ...args], opts);
  async function listed() {
    try {
      const r = await call(["list"]);
      return r.code === 0 ? JSON.parse(r.stdout) : null;
    } catch { return null; }
  }
  return {
    name,
    place: "terminal",
    off: `${label} does not answer on this machine.`,
    where,
    says: `Opens in ${where} on your Mac. Has your tools and logins. You can also chat with it here.`,
    polled: true, // the program tells no change of an agent's status, so the 5 s timer reads it
    isUp: () => up,
    async look() {
      const list = await listed();
      up = !!list?.up;
      if (!list) return { up, agents: null, folders: [], spaces: [] }; // null: it could not be read, which is not "no agents"
      rows = new Map(list.agents.map((a) => [a.address, a.kind]));
      const agents = await rowsOf(exec, name, list.agents, known);
      return { up, agents, folders: [...new Set(agents.map((a) => a.cwd))], spaces: [] };
    },
    kinds: () => kindsIn(name, exec, env),
    async open({ folder, argv, task, mode }) {
      const kind = mustStart(name, argv, label);
      // 120 s: a Codex with its own server can take over a minute. One call only: a start that is not confirmed may run.
      const r = await call(["launch", folder, kind, JSON.stringify(startLine({ argv, task, mode }))], { timeout: 120000 }).catch(() => null);
      if (r?.code === 1) throw new Error(r.stderr.trim() || "the multiplexer refused");
      if (r?.code !== 0) throw unsure(label); // the agent may run
      return { folder, address: r.stdout.trim() };
    },
    async focus(address) {
      const kind = rows.get(address);
      if (!kind) throw new Error(`That agent is not in ${label} now.`);
      const r = await call(["focus", address, kind]);
      if (r.code !== 0) throw new Error(r.stderr.trim() || "the multiplexer refused");
    },
    events: async () => null,
  };
}

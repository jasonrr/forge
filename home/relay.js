// Web Home's adapter for the relay (muster relay): every relay command line that home/ uses is in this file. Same five functions as herdr-app.js (look, kinds, open, focus, events).
const STATUS = { working: "working", blocked: "blocked", idle: "idle", starting: "idle" };

// Kinds the relay offers, with the adapter command each needs (omp speaks ACP itself).
// A kind whose hooks-fire fails in engine/tests/contract/relay/gate.json is not offered: its run does not report to muster.
const KINDS = [
  { key: "claude", name: "Claude Code", adapter: "claude-agent-acp" },
  { key: "codex", name: "Codex", adapter: "codex-acp" },
  { key: "pi", name: "Pi", adapter: "pi-acp" },
  { key: "omp", name: "omp", adapter: null },
];

const text = (r) => (r.stderr || r.stdout || "The session in Forge did not start, and gave no reason.").trim();

export async function assistantCommand(exec, op, scope) {
  try {
    const r = await exec("muster", ["assistant", op, scope], { timeout: op === "open" ? 80000 : 5000 });
    const data = JSON.parse(r.stdout);
    if (r.code === 0 && data.ok === true && data.id === "assistant-" + scope) return data;
    if (data.ok === false && typeof data.why === "string" && data.why) return { off: data.why };
  } catch { /* the assistant may be missing on this machine */ }
  return { off: "Forge Assistant is unavailable on this machine. Check Agents & models in Settings." };
}

export function relayMux(exec) {
  return {
    name: "relay",
    place: "forge",
    off: "Forge can’t reach agents on this machine.",
    async look() {
      let relays = null;
      try {
        const r = await exec("muster", ["relay", "list", "--json"]);
        if (r.code === 0) relays = JSON.parse(r.stdout).relays;
      } catch { /* unread */ }
      if (!Array.isArray(relays)) return { up: false, agents: null, relays: null, folders: [], spaces: [] };
      const agents = relays.filter((x) => x.state !== "gone" && (!Object.hasOwn(x, "track") || x.track)).map((x) => ({ address: x.id, status: STATUS[x.state] ?? "idle", key: x.kind, cwd: x.cwd, mux: "relay", ...(typeof x.track === "string" && x.track ? { track: x.track } : {}) })); // track: the worktree the agent moved into (muster relay list); cwd is where the relay started
      return { up: true, agents, relays, folders: [], spaces: [] };
    },
    async kinds() {
      let r;
      try {
        const names = KINDS.flatMap((k) => [k.key, k.adapter]).filter(Boolean).join(" ");
        r = await exec("sh", ["-c", `for k in ${names}; do command -v "$k" >/dev/null 2>&1 && echo "$k"; done; true`]);
      } catch { return null; }
      if (r.code !== 0) return null;
      const have = new Set(r.stdout.split("\n").map((l) => l.trim()));
      return KINDS.map((k) => ({ key: k.key, name: k.name, run: [k.key], installed: have.has(k.key) && (!k.adapter || have.has(k.adapter)) }));
    },
    // The model of argv (withModel wrote it as --model X) goes to the relay; every other flag of argv is dropped.
    async open({ folder, argv, task, mode }) {
      const i = argv.indexOf("--model"), model = i > 0 ? argv[i + 1] : null;
      const s = await exec("muster", ["relay", "start", "--kind", argv[0], "--cwd", folder, ...(model ? ["--model", model] : []), ...(mode ? ["--mode", mode] : [])]);
      if (s.code !== 0) throw new Error(text(s));
      const id = s.stdout.trim();
      if (task) {
        const m = await exec("muster", ["relay", "send", id, `--text=${task}`]);
        if (m.code !== 0) {
          await exec("muster", ["relay", "end", id]).catch(() => null); // a relay with no task would hold the folder against a second try
          throw new Error(text(m));
        }
      }
      return { folder, address: id };
    },
    // ponytail: no stream says that any relay changed (muster relay watch follows one relay). Relay rows change at the next look. Upgrade when muster relay has such a stream.
    async events() { return null; },
    async focus() { throw new Error("A session in Forge has no tab. Use its chat."); },
  };
}

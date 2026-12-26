// Web Home's adapter for the Herdr desktop app: every command line of that multiplexer that home/ uses is in this file. Another multiplexer is another file with a name, a place, its off sentence and the same five functions (look, kinds, open, focus, events).
import { fileURLToPath } from "node:url";
const KEYS = { "claude-code": "claude", claude: "claude", codex: "codex", pi: "pi", omp: "omp" };
const START = fileURLToPath(new URL("../multiplexers/codex-start.sh", import.meta.url)); // a Codex with an app-server of its own
// The kinds whose start argument stage 3c-forge T3 showed (design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md); any other kind still gets --task.
const START_ARG = new Set(["claude", "pi", "omp"]);

const json = async (p) => {
  try {
    const r = await p;
    return r.code === 0 ? JSON.parse(r.stdout) : null;
  } catch { return null; }
};

// The agent kinds this machine has; null: not known.
export async function agentKinds(exec, env = {}) {
  let r;
  try {
    r = await exec("sh", ["-c", 'for k in claude codex omp pi; do command -v "$k" >/dev/null 2>&1 && echo "$k"; done; true']);
  } catch { return null; }
  if (r.code !== 0) return null;
  const have = new Set(r.stdout.split("\n").map((l) => l.trim()));
  return [
    { key: "claude", name: "Claude Code", run: ["claude"], installed: have.has("claude") },
    { key: "codex", name: "Codex", run: ["codex", "--no-daemon"], installed: have.has("codex") },
    { key: "omp", name: "omp", run: ["omp"], installed: have.has("omp") },
    { key: "pi", name: "Pi", run: ["pi", ...(env.PI_PROVIDER && env.PI_MODEL ? ["--provider", env.PI_PROVIDER, "--model", env.PI_MODEL] : [])], installed: have.has("pi") }, // Herdr runs plain pi (knownAgents); the two values pick a model when the server has them
  ];
}

export function herdrApp(exec, env = {}) {
  const spacesOf = (ls) => (ls?.spaces ?? []).filter((s) => !s.machine && typeof s.folder === "string");
  async function trackOf(info) {
    const path = info?.labels?.["forge.track"];
    const pid = info?.foreground?.pid;
    if (typeof path !== "string" || !path || !Number.isSafeInteger(pid) || pid <= 1) return undefined;
    try {
      const proof = JSON.parse(info.labels["forge.track-owner"]);
      if (proof?.path !== path || proof.pid !== pid || typeof proof.started !== "string" || !proof.started) return undefined;
      const result = await exec("env", ["LC_ALL=C", "TZ=UTC0", "ps", "-o", "lstart=", "-p", String(pid)]);
      return result.code === 0 && result.stdout.trim() === proof.started ? path : undefined;
    } catch { return undefined; }
  }
  return {
    name: "herdr-app",
    place: "terminal",
    off: "No Herdr window is open on this machine.",
    where: "a Herdr pane",
    says: "Opens in a Herdr pane on your Mac. Has your tools and logins. You can also chat with it here.",
    eventsStartWithList: true, // the first line of hc events is the full list, not a change
    async look() {
      const [st, hc, ls] = await Promise.all([
        exec("herdr-app", ["status"]).catch(() => null),
        json(exec("hc", ["ls", "--json"])),
        json(exec("herdr-app", ["ls"])),
      ]);
      const here = (hc?.terminals ?? []).filter((t) => t.state === "live" && typeof t.cwd === "string" && t.cwd && !String(t.address).includes("/") && !t.machine);
      const spaces = spacesOf(ls).map((s) => ({ id: s.id, folder: s.folder }));
      const agents = [];
      for (const t of here.filter((t) => KEYS[t.agent])) { // ponytail: one hc get per agent terminal, in turn: hc ls --json prints no labels. If that gets slow, ask hc for a listing with labels.
        const detail = await json(exec("hc", ["get", t.address, "--json"]));
        const track = await trackOf(detail);
        const status_ms = detail?.status_ms ?? t.status_ms;
        agents.push({ address: t.address, status: t.status ?? "idle", ...(typeof status_ms === "number" && Number.isFinite(status_ms) && status_ms > 0 ? { status_ms } : {}), key: KEYS[t.agent], cwd: t.cwd, ...(typeof track === "string" && track ? { track } : {}) });
      }
      return {
        up: st?.code === 0,
        agents: hc ? agents : null, // null: the terminals could not be read, which is not "no agents"
        folders: [...new Set([...here.map((t) => t.cwd), ...spaces.map((s) => s.folder)])],
        spaces,
      };
    },
    kinds: () => agentKinds(exec, env),
    async open({ folder, argv, task, mode }) {
      const ls = await json(exec("herdr-app", ["ls"]));
      // ponytail: a space is matched by its folder only; model.js spaceFor also matches by terminals. Upgrade when a second space for one folder shows up.
      const space = spacesOf(ls).find((s) => s.folder === folder);
      const codex = argv[0]?.split("/").pop() === "codex";
      const first = typeof task === "string" && task !== "" ? ["--", task] : [];
      // A Codex (through codex-start.sh, its own app-server) and a kind in START_ARG take their task as their start
      // argument after "--": nothing is typed to them, and a task that starts with "-" is not read as an option.
      const own = START_ARG.has(argv[0]?.split("/").pop());
      const pre = mode ? ["env", "FORGE_NEVER_ASK=1"] : []; // an agent that never asks (#880)
      const tail = codex || own
        ? ["--argv", JSON.stringify([...pre, ...(codex ? ["sh", START] : []), ...argv, ...first]), "--focus", "false"]
        : ["--argv", JSON.stringify([...pre, ...argv]), "--task", task, "--focus", "false"];
      const r = await exec("herdr-app", space
        ? ["do", "tab.new", "--space", space.id, "--folder", folder, ...tail]
        : ["do", "space.new", "--folder", folder, ...tail]);
      if (r.code !== 0) throw new Error((r.stderr || r.stdout || "the multiplexer refused").trim());
      return { folder, address: (await json(r))?.terminal ?? null }; // the new agent's terminal, as look() lists it
    },
    // The agents' changes, one JSON line each; null when the app is not up, so nothing runs hc events in vain.
    async events(stream) {
      const st = await exec("herdr-app", ["status"]).catch(() => null);
      return st?.code === 0 ? stream("hc", ["events", "--json"]) : null;
    },
    // Two ways to the agent's tab, and one is enough. The forge.open label (docs/decisions/2026-12-16-web-home-agent-link.md): the forge mod's Home in every Herdr window
    // that shows this machine's terminals, also on another machine, sees a new value and shows the agent. agent.focus: the Herdr window of this machine, with no Home open.
    // The value only has to differ from the last one; nothing clears the label.
    async focus(address) {
      const tried = async (cmd, args) => { try { return await exec(cmd, args); } catch (e) { return { code: 1, stdout: "", stderr: String(e?.message ?? e) }; } };
      const [mark, r] = await Promise.all([tried("hc", ["label", address, `forge.open=${Date.now()}`]), tried("herdr-app", ["do", "agent.focus", "--terminal", address])]); // together: a command that hangs holds the tap for one timeout, not two
      if (r.code !== 0 && mark.code !== 0) throw new Error((r.stderr || r.stdout || "the multiplexer refused").trim());
    },
  };
}

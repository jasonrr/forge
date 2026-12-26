// Web Home's file for the Herdr TUI, the Herdr that runs in a terminal. The Herdr desktop app is herdr-app.js. Nothing types into a terminal here.
import { randomBytes } from "node:crypto";
import { realpath } from "node:fs/promises";
import { basename } from "node:path";
import { fileURLToPath } from "node:url";
import { KINDS, kindsIn, mustStart, noAnswer, rowsOf, startLine, unsure } from "./terminal.js";

const HARNESS = fileURLToPath(new URL("../multiplexers/harness.py", import.meta.url));
const STATUS = { working: "working", blocked: "blocked", idle: "idle", done: "idle" };
const gone = () => new Error("That agent is not in Herdr now.");

export function herdrMux(exec, env = {}) {
  const known = new Map();
  let terminals = new Map(); // pane id → terminal id, from the last good look
  async function herdr(args) {
    const r = await exec("herdr", args, { timeout: 10000 }).catch(noAnswer("Herdr"));
    const out = JSON.parse(r.stdout || r.stderr);
    if (out.result) return out.result;
    throw Object.assign(new Error(out.error?.message || "Herdr refused"), { code: out.error?.code });
  }
  const none = (agents) => ({ up: false, agents, folders: [], spaces: [] });
  return {
    name: "herdr",
    place: "terminal",
    off: "No Herdr server runs in a terminal on this machine.",
    where: "a pane of Herdr in the terminal",
    says: "Opens in a pane of Herdr in the terminal on your Mac. Has your tools and logins. You can also chat with it here.",
    polled: true, // the timer reads it
    async look() {
      let found;
      try {
        found = (await herdr(["agent", "list"])).agents.filter((a) => KINDS.includes(a.agent));
      } catch (e) {
        return none(e.code === "server_not_running" || e.code === "ENOENT" ? [] : null);
      }
      for (const a of found) if (terminals.get(a.pane_id) !== a.terminal_id) known.delete(a.pane_id); // a new server gives the pane ids again
      terminals = new Map(found.map((a) => [a.pane_id, a.terminal_id]));
      const agents = await rowsOf(exec, "herdr", found.map((a) => ({ address: a.pane_id, kind: a.agent, cwd: a.foreground_cwd || a.cwd, status: STATUS[a.agent_status] ?? "unknown" })), known);
      return { up: true, agents, folders: [...new Set(agents.map((a) => a.cwd))], spaces: [] };
    },
    kinds: () => kindsIn("herdr", exec, env),
    async open({ folder, argv, task, mode }) {
      const kind = mustStart("herdr", argv, "Herdr");
      const real = await realpath(folder).catch(() => folder); // herdr gives the resolved path
      const pane = (await herdr(["pane", "list"])).panes.find((p) => p.cwd === real);
      // A workspace made here stays when the start is refused: the next try finds it.
      const workspace = pane?.workspace_id ?? (await herdr(["workspace", "create", "--cwd", folder, "--label", basename(folder), "--no-focus"])).workspace.workspace_id;
      const label = `forge-${kind}-${randomBytes(4).toString("hex")}`;
      // One call only: a start that is not confirmed may run.
      const r = await exec("python3", [HARNESS, "herdr-start", workspace, folder, label, "--", ...startLine({ argv, task, mode })], { timeout: 30000 }).catch(() => null);
      if (r?.code === 1) throw new Error(r.stderr.trim() || "Herdr refused");
      if (r?.code !== 0) throw unsure("Herdr");
      return { folder, address: r.stdout.trim() };
    },
    // A restarted server can give a pane id again, so the terminal behind it is compared first.
    // herdr answers ok with no terminal attached too (checked with 0.9.5): then nothing is seen.
    async focus(address) {
      const was = terminals.get(address);
      const now = was && (await herdr(["agent", "get", address]).catch(() => null))?.agent?.terminal_id;
      if (!was || now !== was) throw gone();
      await herdr(["agent", "focus", address]);
    },
    events: async () => null,
  };
}

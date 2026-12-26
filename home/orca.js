// Web Home's file for Orca: every orca command line that home/ runs is in this file. Nothing types into a terminal here.
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { KINDS, kindsIn, mustStart, noAnswer, rowsOf, startLine, unsure } from "./terminal.js";

const STATUS = { working: "working", blocked: "blocked", waiting: "blocked", idle: "idle", done: "idle" };
const quote = (word) => `'${word.replaceAll("'", `'\\''`)}'`;

export function orcaMux(exec, env = {}, { fs = { mkdtemp, writeFile, rm }, pause = (ms) => new Promise((r) => setTimeout(r, ms)) } = {}) {
  const known = new Map();
  const unseen = new Map(); // handle → kind of an agent that Home started and Orca has not listed yet
  // --environment local: ORCA_ENVIRONMENT could name another machine.
  const call = (args, opts) => exec("orca", [...args, "--environment", "local", "--json"], { timeout: 10000, ...opts }).catch(noAnswer("Orca"));
  async function orca(args, opts) {
    const r = await call(args, opts);
    let out;
    try { out = JSON.parse(r.stdout); } catch { /* not JSON */ }
    if (r.code === 0 && out?.ok === true) return out.result;
    throw Object.assign(new Error(out?.error?.message || r.stderr.trim() || "Orca refused"), { code: out?.error?.code });
  }
  // Orca that was quit has no agents. Without this answer a row of it would say working for ever.
  async function quit() {
    try {
      const { result } = JSON.parse((await call(["status"])).stdout); // whatever the exit code
      return result.app.running === false && result.runtime.reachable === false;
    } catch (e) { return e.code === "ENOENT"; }
  }
  const none = (up, agents) => ({ up, agents, folders: [], spaces: [] });
  // Orca hides a checkout that git made until its repo shows those (engine/muster/multiplexers/orca.py open_tab does the same), and finds a new one about 16 s later.
  async function prepare(folder) {
    const git = await exec("git", ["-C", folder, "rev-parse", "--path-format=absolute", "--git-common-dir"]).catch(noAnswer("git"));
    if (git.code !== 0) throw new Error(git.stderr.trim() || "git refused");
    const main = dirname(git.stdout.trim());
    try {
      await orca(["repo", "show", "--repo", `path:${main}`]);
    } catch (e) {
      throw e.code === "repo_not_found" ? new Error("Orca does not know this repository. Add it in Orca, then start again.") : e;
    }
    if (folder !== main) await orca(["repo", "set", "--repo", `path:${main}`, "--external-worktree-visibility", "show"]);
    for (let waited = 0; ; waited++) {
      try {
        return await orca(["worktree", "show", "--worktree", `path:${folder}`]);
      } catch (e) {
        if (e.code !== "selector_not_found") throw e;
        if (waited === 60) throw new Error("Orca did not find the new worktree. Nothing started.");
        await pause(1000);
      }
    }
  }
  // Orca types the line into the new terminal's shell, so the task is never in it: the line reads it from a file and removes it.
  async function lineFor({ argv, task, mode }) {
    const line = startLine({ argv, mode }).map(quote).join(" ");
    if (typeof task !== "string" || task === "") return { line };
    const dir = await fs.mkdtemp(join(tmpdir(), "forge-task-"));
    const file = join(dir, "task");
    await fs.writeFile(file, task, { mode: 0o600 });
    return { line: `${line} -- "$(cat ${quote(file)}; rm -rf ${quote(dir)})"`, dir };
  }
  return {
    name: "orca",
    place: "terminal",
    off: "Orca does not answer on this machine.",
    where: "an Orca terminal",
    says: "Opens in an Orca terminal on your Mac. Has your tools and logins. You can also chat with it here.",
    polled: true, // Orca has no command that streams changes
    async look() {
      const waiting = [...unseen]; // before the read: one that starts during it is not in these lists
      let terms, ps;
      try {
        [terms, ps] = await Promise.all([orca(["terminal", "list", "--limit", "10000"]), orca(["worktree", "ps", "--limit", "10000"])]);
      } catch {
        return (await quit()) ? none(false, []) : none(false, null);
      }
      if (terms.truncated || ps.truncated) return none(true, null); // a cut list is not the list
      // a chat has no terminal, so it is left out
      const panes = new Map(terms.terminals.filter((t) => t.connected && !t.orphaned && t.executionHostId === "local").map((t) => [`${t.tabId}:${t.leafId}`, t]));
      const found = ps.worktrees.flatMap((w) => w.agents ?? []).flatMap((a) => {
        const t = panes.get(a.paneKey);
        return t && KINDS.includes(a.agentType) ? [{ address: t.handle, kind: a.agentType, cwd: t.worktreePath, status: STATUS[a.state] ?? "unknown" }] : [];
      });
      // Orca can miss an agent (pi at its trust question). Its terminal is still a row, or a second tap starts another agent in that worktree.
      const listed = new Set(found.map((a) => a.address));
      const open = new Map([...panes.values()].map((t) => [t.handle, t]));
      for (const [address, kind] of waiting) {
        const t = !listed.has(address) && open.get(address);
        if (t) found.push({ address, kind, cwd: t.worktreePath, status: "unknown" }); else unseen.delete(address);
      }
      const agents = await rowsOf(exec, "orca", found, known);
      return { up: true, agents, folders: [...new Set(agents.map((a) => a.cwd))], spaces: [] };
    },
    kinds: () => kindsIn("orca", exec, env),
    async open({ folder, argv, task, mode }) {
      const kind = mustStart("orca", argv, "Orca");
      await prepare(folder);
      const { line, dir } = await lineFor({ argv, task, mode });
      // One call only: a start that is not confirmed may run.
      const made = await orca(["terminal", "create", "--worktree", `path:${folder}`, "--command", line], { timeout: 30000 }).catch(() => null);
      if (!made?.terminal?.handle) {
        if (dir) setTimeout(() => fs.rm(dir, { recursive: true, force: true }).catch(() => {}), 600000).unref(); // a line that was typed has read it by then
        throw unsure("Orca");
      }
      unseen.set(made.terminal.handle, kind);
      return { folder, address: made.terminal.handle };
    },
    // A handle is never given to a second terminal, so Orca refuses a stale one.
    async focus(address) {
      const r = await orca(["terminal", "switch", "--terminal", address]);
      if (r.focus?.navigated === false) throw new Error("Orca has no window that can show it. Open Orca, then try again.");
    },
    events: async () => null,
  };
}

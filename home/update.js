// Update and restart from Home: this checkout's own scripts/forge, one job at a time. Home restarts last, because launchd ends this process and every command it started with it.
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

const at = (path) => fileURLToPath(new URL(path, import.meta.url));
// Both: an agent or a server that Home started inherits the name, but its parent is not launchd.
export const startedByLaunchd = (env = process.env, parent = process.ppid) => env.XPC_SERVICE_NAME === "com.forge.home" && parent === 1;
const BY_HAND = "This Home was not started by launchd, so it cannot restart itself. Stop it, then run its command again.";

// The updater's lines, sorted. A state that is not known here goes to hand with its words, so nothing the updater says gets lost.
const MOVES = ["available", "pending", "installed"], SAME = ["current"], DONE = ["updated", "restarted"], QUIET = ["observed", "compatible", "not installed", "blocked"]; // blocked: a part that waits for the checkout, whose own line says why
const isSource = (name) => name === "Forge checkout" || name === "Forge package";
export function sorted(text) {
  const out = { moves: [], same: [], done: [], hand: [], skipped: [], checkout: null, any: false, failed: false };
  for (const line of text.split("\n")) {
    if (!line.trim() || /^\s/.test(line)) continue; // indented: a hint about the line above, for a terminal
    const m = /^([a-z][a-z ]*): ([^(;]+)(.*)$/.exec(line);
    if (!m) { out.hand.push(line); continue; }
    const state = m[1], name = m[2].trim(), why = m[3].trim().replace(/^\(((?:[^()]|\([^()]*\))*)\)$/, "$1"); // the parentheses go only when they hold all of it
    out.any = true;
    if (isSource(name)) out.checkout = { state, why };
    if (state === "failed") out.failed = true;
    if (MOVES.includes(state)) out.moves.push({ state, name });
    else if (SAME.includes(state)) out.same.push(name);
    else if (DONE.includes(state)) out.done.push(name);
    else if (state === "skipped") out.skipped.push(why ? `${name}: ${why}` : name);
    else if (!QUIET.includes(state) && !isSource(name)) out.hand.push(why ? `${name}: ${why}` : name);
  }
  return out;
}
const shas = (why) => (/([0-9a-f]{7,40}) → ([0-9a-f]{7,40})/.exec(why ?? "") ?? []).slice(1).map((s) => s.slice(0, 7));

// What `forge update --check` found. update: the button can update something.
export function checked(text, err = "") {
  const { moves, same, hand, checkout, any } = sorted(text);
  if (!any) throw new Error(err.trim().split("\n").at(-1) || "The check gave no answer that Home can read."); // the launcher says on stderr what is missing
  const refused = checkout && !["available", "current"].includes(checkout.state) ? checkout.why || checkout.state : null;
  const update = !refused && moves.some((m) => m.state === "available"), [from = null, to = null] = checkout?.state === "available" ? shas(checkout.why) : [];
  if (!update && moves.length) hand.push((refused ? "Has to wait for the Forge checkout: " : "Could not see if this is new: ") + moves.map((m) => m.name).join(", "));
  return { refused, from, to, now: checkout?.state === "current" ? checkout.why.slice(0, 7) : null, update, will: update ? moves.map((m) => m.name) : [], hand, same };
}

const updatedTo = (text) => {
  const { done, hand, checkout, failed } = sorted(text), to = checkout?.state === "updated" ? shas(checkout.why)[1] : null;
  if (checkout && !["updated", "current"].includes(checkout.state)) return { title: "Forge's own code was not updated. Home restarted.", hand: [checkout.why || checkout.state, ...hand], bad: true };
  if (!checkout) return { title: "The update did not run. Home restarted.", hand, bad: true }; // another update holds the lock, or the launcher found no Python
  return { title: to ? `Forge is updated to ${to}.` : done.length ? `Updated: ${done.join(", ")}.` : "Nothing was updated. Home restarted.", hand, bad: failed };
};

// SIGKILL at the limit: an interactive shell ignores SIGTERM, and a .zshrc that hangs would hold Home shut.
// The restart of muster serve goes through the person's login shell: new agents get their environment from it, and launchd gave Home almost none of what a terminal has.
const inShell = (forge) => [process.env.SHELL || "/bin/zsh", ["-lic", `'${forge.replaceAll("'", "'\\''")}' restart relay`]];

// exec: the adapter's run. launchd: true when this process is the launchd agent.
export function makeUpdate({ exec, launchd = startedByLaunchd(), forge = at("../scripts/forge"), server = at("./server.js"), node = process.argv0, wait = (ms) => new Promise((r) => setTimeout(r, ms)) }) {
  // node: the name Home was started by. execPath is one installed version, which an upgrade of node takes away.
  const boot = randomUUID(), off = launchd ? null : BY_HAND; // boot: another one tells a page that Home restarted
  let run = null, checking = null; // run: { step, done, title, hand, bad, result }
  const job = async (update, gate, homeOnly) => {
    let result = { title: "Home restarted.", hand: [], bad: false };
    const step = (text) => { run = { ...run, step: text }; };
    const stop = (title, more = []) => { run = { step: null, done: true, title, hand: [...more, ...result.hand], bad: true, result: null }; gate.open(); };
    try {
      if (update) {
        step("Updating Forge…");
        try {
          const r = await exec(forge, ["update"], { timeout: 20 * 60000 });
          result = updatedTo(r.stdout);
          if (r.stderr?.includes("Traceback")) { result.bad = true; result.hand.push("Forge: the update stopped before its end; open this box again to see what is left"); } // exit 1 alone is normal: one part to do by hand gives it
        } catch { result = { title: "The update did not end. Home restarted.", hand: ["Forge: the update did not end; open this box again to see what is left"], bad: true }; }
      }
      step("Waiting for other actions to end…");
      await gate.shut();
      if (!homeOnly) {
        step("Restarting muster serve…");
        try {
          const r = await exec(...inShell(forge), { timeout: 120000, killSignal: "SIGKILL" }), { hand, skipped, any, failed } = sorted(r.stdout);
          result.hand.push(...skipped); // a Forge Assistant that was not idle keeps its old tools
          if (r.code !== 0) { result.hand.push(...(any ? hand : ["muster serve: the restart failed"])); result.bad ||= failed || !any; } // code 0: what else is there is the shell's own greeting
        } catch { result.hand.push("muster serve: the restart did not end"); result.bad = true; }
      }
      step("Trying the new Home code…");
      const tried = await exec(node, ["--input-type=module", "-e", "await import(process.argv[2]);", "--", "try", server], { timeout: 30000 }).catch(() => null);
      if (!tried) return stop("The new Home code could not be tried, so Home was not restarted.");
      if (tried.code !== 0) return stop("The new Home code does not start, so Home was not restarted.");
      run = { ...run, step: "Restarting Home…", result };
      await wait(3000); // each open page asks once a second: it has the result before Home goes
      const r = await exec(forge, ["restart", "home"], { timeout: 30000 }).catch(() => null);
      if (r?.code !== 0) { const out = r?.stdout ?? "", { hand } = sorted(out); return stop("Home did not restart.", hand.length ? hand : out.split("\n").filter((l) => l.trim())); }
      await wait(30000); // launchd ends this process long before
      stop("Home did not restart.");
    } catch (e) { stop("Home did not restart.", [String(e?.message ?? e)]); }
  };
  return {
    state: () => ({ boot, off, run }),
    check: () => (checking ??= exec(forge, ["update", "--check"], { timeout: 45000 }).then((r) => checked(r.stdout, r.stderr), () => { throw new Error("The check did not end. Try again."); }).finally(() => { checking = null; })),
    running: () => !!run && !run.done,
    // gate: shut() refuses new actions and waits for those on their way; open() ends that. The caller has checked off and running().
    start(update, gate, { homeOnly = false } = {}) { run = { step: update ? "Updating Forge…" : "Restarting…", done: false, title: null, hand: [], bad: false, result: null }; return job(update, gate, homeOnly); },
  };
}

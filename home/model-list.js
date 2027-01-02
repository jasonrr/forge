import { spawn } from "node:child_process";
import { homedir } from "node:os";
import { validModel } from "./repo-settings.js";

const LIMIT = 1024 * 1024, DEADLINE = 5000;
const commands = { codex: ["codex", "app-server"], pi: ["pi", "--no-extensions", "--list-models"], omp: ["omp", "models", "--no-extensions", "--json"] };

function runCommand(kind) {
  return new Promise((resolve, reject) => {
    const [cmd, ...args] = commands[kind], child = spawn(cmd, args, { cwd: homedir(), stdio: ["pipe", "pipe", "pipe"] });
    let output = "", bytes = 0, finished = false, cursor = null, complete = false;
    const seen = new Set(), models = [];
    const finish = (error, value) => { if (finished) return; finished = true; clearTimeout(timer); child.kill(); error ? reject(error) : resolve(value); };
    const timer = setTimeout(() => finish(Error("deadline")), DEADLINE);
    child.on("error", () => finish(Error("unavailable")));
    child.stdin.on("error", () => finish(Error("failed")));
    child.stderr.on("data", (chunk) => { bytes += chunk.length; if (bytes > LIMIT) finish(Error("output limit")); });
    child.stdout.on("data", (chunk) => {
      bytes += chunk.length;
      if (bytes > LIMIT) return finish(Error("output limit"));
      output += chunk.toString();
      if (kind !== "codex") return;
      while (output.includes("\n")) {
        const at = output.indexOf("\n"), line = output.slice(0, at); output = output.slice(at + 1);
        let msg; try { msg = JSON.parse(line); } catch { return finish(Error("malformed")); }
        if (!msg || typeof msg !== "object" || Array.isArray(msg)) return finish(Error("malformed"));
        if (msg.id === 1) {
          if (!msg.result) return finish(Error("malformed"));
          child.stdin.write(JSON.stringify({ method: "initialized", params: {} }) + "\n");
          child.stdin.write(JSON.stringify({ id: 2, method: "model/list", params: {} }) + "\n");
        } else if (msg.id === 2) {
          if (!Array.isArray(msg.result?.data) || msg.result.data.some((m) => typeof m?.id !== "string")) return finish(Error("malformed"));
          models.push(...msg.result.data.filter((m) => !m.hidden).map((m) => m.id));
          cursor = msg.result.nextCursor;
          if (cursor == null) { complete = true; child.stdin.end(); return; }
          if (typeof cursor !== "string" || seen.has(cursor)) return finish(Error("cursor"));
          seen.add(cursor);
          child.stdin.write(JSON.stringify({ id: 2, method: "model/list", params: { cursor } }) + "\n");
        }
      }
    });
    child.on("close", (code) => { if (code !== 0 || (kind === "codex" && (!complete || output.trim()))) finish(Error("failed")); else finish(null, kind === "codex" ? models : output); });
    if (kind === "codex") child.stdin.write(JSON.stringify({ id: 1, method: "initialize", params: { clientInfo: { name: "forge-home", version: "1" }, capabilities: {} } }) + "\n");
    else child.stdin.end();
  });
}
export async function listModels(kind, { run = runCommand } = {}) {
  if (!Object.hasOwn(commands, kind)) throw Error("unsupported");
  const output = await run(kind);
  if (kind === "codex") { if (!Array.isArray(output)) throw Error("malformed"); return [...new Set(output.filter((m) => typeof m === "string" && validModel(kind, m)))]; }
  if (kind === "omp") {
    const data = JSON.parse(output);
    if (!Array.isArray(data.models) || data.models.some((m) => typeof m?.selector !== "string")) throw Error("malformed");
    return [...new Set(data.models.map((m) => m.selector).filter((m) => validModel(kind, m)))];
  }
  const rows = output.trim().split(/\r?\n/), header = rows.shift();
  if (!/^provider\s+model\b/i.test(header)) throw Error("malformed");
  return [...new Set(rows.filter(Boolean).map((row) => { const [provider, model] = row.trim().split(/\s+/); if (!provider || !model) throw Error("malformed"); return provider + "/" + model; }).filter((m) => validModel(kind, m)))];
}

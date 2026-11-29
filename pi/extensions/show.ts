import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
// One copy of the spec, the Drawing results rule and the command check: hooks/show.js, which imports nothing.
import { asking, commandsOf, DRAWING, PATHS, SPEC, UNREAD } from "../../hooks/show.js";

// omp and plain pi both load this from package.json pi.extensions; neither runs hooks/show.js.
// The renderer is the same as Claude's: show/show.mjs open, one JSON view on stdin, one JSON line back.
const NAME = "show";
const SHOW = fileURLToPath(new URL("../../show/show.mjs", import.meta.url));
const DRAWING_TEXT: string = DRAWING.text.replaceAll("mcp__forge__show", NAME);

const blocksOf = (args: any): any[] | undefined => (Array.isArray(args?.blocks) ? args.blocks : undefined);

function runShow(view: object, signal?: AbortSignal): Promise<{ stdout: string; stderr: string }> {
  return new Promise((done) => {
    const child = spawn("sh", ["-c", `${PATHS} exec node "$1" open`, "sh", SHOW], { stdio: ["pipe", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    let why = "";
    const stop = (reason: string) => { why = reason; child.kill(); };
    const timer = setTimeout(() => stop("timed out after 30 s"), 30_000);
    const abort = () => stop("aborted");
    signal?.addEventListener("abort", abort, { once: true });
    if (signal?.aborted) abort();
    child.stdout.on("data", (d) => (stdout += d));
    child.stderr.on("data", (d) => (stderr += d));
    child.on("error", (e) => { clearTimeout(timer); done({ stdout, stderr: stderr || String(e) }); });
    child.on("close", () => { clearTimeout(timer); signal?.removeEventListener("abort", abort); done({ stdout, stderr: why ? `${why}\n${stderr}` : stderr }); });
    child.stdin.on("error", () => {}); // an early-exiting child: the close handler reports the failure
    child.stdin.end(JSON.stringify(view));
  });
}

export default function (pi: ExtensionAPI) {
  if (!process.env.HC_TERMINAL_ID) return; // like hooks/show.js: nothing outside the Herdr desktop app
  // The show watcher (show.mjs watch), on the one machine that opted in. Detached: never holds up loading.
  if (existsSync(join(process.env.FORGE_SHOW_DIR || join(homedir(), ".cache/forge/show"), "watch-on"))) {
    spawn("sh", ["-c", `${PATHS} exec node "$1" watch --ensure`, "sh", SHOW], { stdio: "ignore", detached: true }).on("error", () => {}).unref();
  }
  // omp injects arktype (its own omptype builder) and honours `approval`; plain pi has neither.
  // A wrong guess (omp dropping arktype) asks twice, or refuses when headless; never zero times: plain pi would have to add an omptype builder.
  // Not pi.typebox: plain pi's own schemas are TypeBox, so that is the field it could grow (#60).
  const omp = Boolean((pi as any).arktype);
  const typebox = (pi as any).typebox; // only for the parameters schema
  (pi as any).registerTool({
    name: NAME,
    label: "Show",
    description: SPEC.description,
    parameters: typebox ? typebox.Type.Unsafe(SPEC.inputSchema) : SPEC.inputSchema,
    // omp: a top-level tool, not one mounted as a bash command (the default for extension tools). Plain pi ignores it.
    loadMode: "essential",
    // omp: its own approval prompt. policy "prompt" asks even in yolo, omp's default mode, as hooks/show.js does in Claude.
    // Plain pi ignores approval.
    approval: (args: unknown) => {
      const blocks = blocksOf(args);
      if (!blocks) return { tier: "exec", policy: "prompt", reason: UNREAD };
      const commands = commandsOf(blocks);
      return commands.length ? { tier: "exec", policy: "prompt", reason: asking(commands) } : "read";
    },
    async execute(_id: string, params: any, signal: AbortSignal | undefined, _onUpdate: unknown, ctx: { cwd: string }) {
      const view = { pane: params.pane, title: params.title, blocks: params.blocks, placement: params.placement, terminal: process.env.HC_TERMINAL_ID, cwd: ctx.cwd };
      const done = await runShow(view, signal);
      const line = done.stdout.trim().split("\n").pop() ?? "";
      let out: any;
      try { out = JSON.parse(line); } catch { /* fall through */ }
      if (typeof out?.result === "string") return { content: [{ type: "text", text: out.result }], details: {} };
      throw new Error(typeof out?.deny === "string" ? out.deny : `forge show failed: ${(done.stderr || done.stdout || "no output").trim().slice(0, 400)}`);
    },
  });

  // Plain pi has no approval system: ask here before a view that runs commands, and refuse when nobody can be asked.
  if (!omp) {
    pi.on("tool_call", async (event: any, ctx: any) => {
      if (event.toolName !== NAME) return;
      const blocks = blocksOf(event.input);
      const commands = blocks ? commandsOf(blocks) : [];
      if (blocks && commands.length === 0) return;
      const message = blocks ? asking(commands) : UNREAD;
      if (!ctx.hasUI) return { block: true, reason: `forge show will not run commands with nobody to ask. ${message}` };
      if (await ctx.ui.confirm("forge show", message)) return;
      return { block: true, reason: "The person declined the pane's commands." };
    });
  }

  // Every turn, content-guarded: the same pattern as routing.ts.
  pi.on("before_agent_start", async (event: any) => {
    // omp passes the system prompt as string[] blocks, plain pi as a string: append a block, don't join them.
    if (Array.isArray(event.systemPrompt)) {
      if (event.systemPrompt.some((b: string) => b.includes(DRAWING_TEXT))) return;
      return { systemPrompt: [...event.systemPrompt, DRAWING_TEXT] };
    }
    if (event.systemPrompt.includes(DRAWING_TEXT)) return;
    return { systemPrompt: `${event.systemPrompt}\n\n${DRAWING_TEXT}` };
  });
}

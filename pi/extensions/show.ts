import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
// One copy of the spec, the Drawing results rule and the command check: hooks/show.js, which imports nothing.
import { commandsOf, described, DRAWING, PATHS, SPEC } from "../../hooks/show.js";

// omp and plain pi both load this from package.json pi.extensions; neither runs hooks/show.js.
// The renderer is the same as Claude's: show/show.mjs open, one JSON view on stdin, one JSON line back.
const NAME = "show";
const SHOW = fileURLToPath(new URL("../../show/show.mjs", import.meta.url));
const DRAWING_TEXT: string = DRAWING.text.replaceAll("mcp__forge__show", NAME);
const UNREAD = "forge show could not read this call’s blocks to check for commands.";

const blocksOf = (args: any): any[] | undefined => (Array.isArray(args?.blocks) ? args.blocks : undefined);
const commandLines = (blocks: any[]): string[] => commandsOf(blocks).map(described);
const asking = (lines: string[]) => `The pane will run ${lines.length} command(s): ${lines.join(" ; ")}`;

function runShow(view: object, signal?: AbortSignal): Promise<{ stdout: string; stderr: string }> {
  return new Promise((done) => {
    const child = spawn("sh", ["-c", `${PATHS} exec node "$1" open`, "sh", SHOW], { stdio: ["pipe", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    const stop = () => child.kill();
    const timer = setTimeout(stop, 30_000);
    signal?.addEventListener("abort", stop, { once: true });
    child.stdout.on("data", (d) => (stdout += d));
    child.stderr.on("data", (d) => (stderr += d));
    child.on("error", (e) => { clearTimeout(timer); done({ stdout, stderr: stderr || String(e) }); });
    child.on("close", () => { clearTimeout(timer); signal?.removeEventListener("abort", stop); done({ stdout, stderr }); });
    child.stdin.end(JSON.stringify(view));
  });
}

export default function (pi: ExtensionAPI) {
  if (!process.env.HC_TERMINAL_ID) return; // like hooks/show.js: nothing outside the Herdr desktop app
  // Present in omp only (a module namespace, {Type, default}). If plain pi ever adds it, the tool_call gate below stops registering: revisit then.
  const typebox = (pi as any).typebox;
  (pi as any).registerTool({
    name: NAME,
    label: "Show",
    description: SPEC.description,
    parameters: typebox ? typebox.Type.Unsafe(SPEC.inputSchema) : SPEC.inputSchema,
    // omp: a top-level tool, not one mounted as a bash command (the default for extension tools). Plain pi ignores it.
    loadMode: "essential",
    // omp: its own approval prompt. policy "prompt" asks even in yolo, omp's default mode, as hooks/show.js does in Claude.
    // Plain pi ignores approval and formatApprovalDetails.
    approval: (args: unknown) => {
      const blocks = blocksOf(args);
      if (!blocks) return { tier: "exec", policy: "prompt", reason: UNREAD };
      const lines = commandLines(blocks);
      return lines.length ? { tier: "exec", policy: "prompt", reason: asking(lines) } : "read";
    },
    formatApprovalDetails: (args: unknown) => commandLines(blocksOf(args) ?? []),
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
  if (!typebox) {
    pi.on("tool_call", async (event: any, ctx: any) => {
      if (event.toolName !== NAME) return;
      const blocks = blocksOf(event.input);
      const lines = blocks ? commandLines(blocks) : [];
      if (blocks && lines.length === 0) return;
      const message = blocks ? asking(lines) : UNREAD;
      if (!ctx.hasUI) return { block: true, reason: `forge show will not run commands with nobody to ask. ${message}` };
      if (await ctx.ui.confirm("forge show", message)) return;
      return { block: true, reason: "The person declined the pane's commands." };
    });
  }

  // Every turn, content-guarded: the same pattern as routing.ts.
  pi.on("before_agent_start", async (event: any) => {
    if (event.systemPrompt.includes(DRAWING_TEXT)) return;
    return { systemPrompt: `${event.systemPrompt}\n\n${DRAWING_TEXT}` };
  });
}

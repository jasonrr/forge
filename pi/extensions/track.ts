// Reports a pi or omp session's events to forge's hooks/track.sh, as hooks/hooks.json does for Claude Code and Codex.
// Pattern from engine/muster/pi_events.ts (copied, not imported: the forge side never imports the engine).
// No handler returns a value (returning one can block or change a tool call), and nothing throws into the agent.
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const TRACK = fileURLToPath(new URL("../../hooks/track.sh", import.meta.url));
const TIMEOUT_MS = 30_000;

export const sender = {
  send(event: string, payload: Record<string, unknown>): void {
    try {
      // The payload goes in as an argument, not through a pipe: omp exits right after its last event, before a pipe is written.
      const child = spawn("bash", ["-c", 'printf %s "$2" | bash "$0" "$1"', TRACK, event, JSON.stringify(payload)], { detached: true, stdio: "ignore", cwd: (payload.cwd as string) ?? process.cwd() });
      const timer = setTimeout(() => {
        try {
          if (child.pid) process.kill(-child.pid, "SIGKILL");
        } catch {}
      }, TIMEOUT_MS);
      timer.unref?.();
      child.on("error", () => clearTimeout(timer));
      child.on("close", () => clearTimeout(timer));
      child.unref();
    } catch {}
  },
};

const legend = (html: unknown) => {
  const m = /<legend[^>]*>([\s\S]*?)<\/legend>/.exec(typeof html === "string" ? html : "");
  return m?.[1].replace(/<[^>]*>/g, "").trim() || "a question";
};

export default function (pi: any) {
  try {
    const omp = Boolean(pi.arktype);
    const agent = omp ? "omp" : "pi";
    const on = (name: string, run: (e: any) => [string, Record<string, unknown>?] | undefined) => {
      try {
        pi.on(name, async (e: any, ctx: any) => {
          if (ctx?.agent?.kind === "sub") return;
          try {
            const sent = run(e ?? {});
            if (!sent) return;
            let session: unknown = null;
            try {
              session = ctx?.sessionManager?.getSessionId?.() ?? null;
            } catch {}
            const [event, extra] = sent;
            sender.send(event, { hook_event_name: event, session_id: session, cwd: ctx?.cwd ?? process.cwd(), agent, at: Date.now() / 1000, ...extra });
          } catch {}
        });
      } catch {}
    };
    const ask = (kind: string, text: string): [string, Record<string, unknown>] => ["Ask", { ask: { kind, text, options: [] } }];
    const answered = (): [string] => ["UserPromptSubmit"];
    on(omp ? "before_agent_start" : "input", () => ["UserPromptSubmit"]);
    on("tool_result", (e) => ["PostToolUse", { tool_name: e.toolName }]);
    on(omp ? "session_stop" : "agent_settled", () => ["Stop"]);
    on("session_shutdown", (e) => (omp || e.reason === "quit" ? ["SessionEnd"] : undefined));
    if (omp) {
      on("tool_call", (e) => (e.toolName === "ask" ? ask("question", legend(e.input?.html)) : undefined));
      on("tool_approval_requested", (e) => ask("approval", String(e.prompt?.full ?? "an approval").replace(/\s+/g, " ").trim()));
      on("tool_approval_resolved", answered);
    } else {
      on("ui_prompt_start", (e) => ask("question", e.title || "a question"));
      on("ui_prompt_end", answered);
    }
  } catch {}
}

// muster's hooks for pi and omp, loaded per run with `-e` (muster/pi.py). Each event runs `$MUSTER_HOOK <event>`
// with one JSON object on stdin in Claude Code's hook shape, so muster reads it as it reads Claude's hooks.
// Nothing here throws into the agent, not even at load, and a hook still running after 30 s is killed with its
// whole process group, as Claude Code kills a hook at its 30 s timeout (muster/claude.py hook_settings).
// In a role that is shut in (MUSTER_EVENTS set) muster hook cannot run inside srt: each event is written instead as
// one file, <counter>-<event>, holding the same payload, which events.drain feeds to the hook's code outside the lock.
import { spawn } from "node:child_process";
import { mkdirSync, renameSync, writeFileSync } from "node:fs";

const HOOK = process.env.MUSTER_HOOK;
const EVENTS = process.env.MUSTER_EVENTS;
const OMP = process.env.MUSTER_AGENT === "omp";
// The orchestrator's hook command carries --orchestrator (pipeline.hook_of); its session end is stamped so events.drain drops it.
const ORCHESTRATOR = /(^|\s)--orchestrator(\s|$)/.test(HOOK ?? "");
const TIMEOUT_MS = 30_000;
let seq = 0;
// A heartbeat: at most one in BEAT_MS while the model streams, and one each BEAT_MS while a tool runs. muster reads a
// working session with none for a minute as one that lost its connection (pipeline.silent). Cut test: without it a
// pi or omp session whose connection hangs shows "working" for ever, and nothing else tells it from thinking.
const BEAT_MS = 10_000;
let beatAt = 0;
const running = new Set<unknown>(); // the tool calls under way, by their id
let ticking: ReturnType<typeof setInterval> | null = null;

// The name sorts in the order written: milliseconds (15 digits), then this process's own count (6).
function save(event: string, payload: Record<string, unknown>): Promise<void> {
  try {
    mkdirSync(EVENTS as string, { recursive: true });
    const name = `${String(Date.now()).padStart(15, "0")}${String(seq++ % 1_000_000).padStart(6, "0")}-${event}`;
    const tmp = `${EVENTS}/.${name}.${process.pid}`; // a dot-name: the drain never takes a file half written
    writeFileSync(tmp, JSON.stringify(payload));
    renameSync(tmp, `${EVENTS}/${name}`);
  } catch {}
  return Promise.resolve();
}

function sessionId(ctx: any): unknown {
  try {
    return ctx?.sessionManager?.getSessionId?.() ?? null;
  } catch {
    return null;
  }
}

function hook(event: string, payload: Record<string, unknown>, ctx: any): Promise<void> {
  const recorded = { session_id: sessionId(ctx), ...payload };
  if (EVENTS) return save(event, recorded);
  return new Promise((resolve) => {
    if (!HOOK) return resolve();
    try {
      const cwd = ctx?.cwd ?? process.cwd();
      // detached: the hook leads its own process group, so a timeout kills the shell and muster under it.
      const child = spawn(`${HOOK} ${event}`, { shell: true, detached: true, cwd, stdio: ["pipe", "ignore", "ignore"] });
      const timer = setTimeout(() => {
        try {
          if (child.pid) process.kill(-child.pid, "SIGKILL");
        } catch {}
        resolve();
      }, TIMEOUT_MS);
      const done = () => {
        clearTimeout(timer);
        resolve();
      };
      child.on("error", done);
      child.on("close", done);
      child.stdin?.on("error", () => {});
      child.stdin?.end(JSON.stringify({ ...recorded, cwd }));
    } catch {
      resolve();
    }
  });
}

function beat(ctx: any, due = Date.now() - beatAt >= BEAT_MS): Promise<void> {
  if (due) {
    beatAt = Date.now();
    void hook("prompt", { hook_event_name: "Heartbeat" }, ctx); // not awaited: it never holds the stream
  }
  return Promise.resolve();
}

// No tool runs now: the next beat must come from the model's stream, so a hung request goes silent.
function quiet(): void {
  running.clear();
  if (ticking) clearInterval(ticking);
  ticking = null;
}

export default function (pi: any) {
  try {
    // Each registration on its own: an event name this pi or omp does not know costs only that event.
    const on = (name: string, run: (e: any, ctx: any) => Promise<void>) => {
      try {
        pi.on(name, async (e: any, ctx: any) => {
          // omp binds extensions again in every subagent; only the main agent speaks for the run.
          if (ctx?.agent?.kind === "sub") return;
          try {
            await run(e ?? {}, ctx);
          } catch {}
        });
      } catch {}
    };
    // omp does not fire "input" in print mode; its "before_agent_start" carries the prompt in both modes.
    let promptSession: unknown;
    on(OMP ? "before_agent_start" : "input", (e, ctx) => {
      promptSession = sessionId(ctx);
      return hook("prompt", { hook_event_name: "UserPromptSubmit", prompt: OMP ? e.prompt : e.text, session_id: promptSession }, ctx);
    });
    on("message_update", (_e, ctx) => {
      quiet(); // the model streams again: every tool of the last turn is done
      return beat(ctx);
    });
    on("tool_execution_start", (_e, ctx) => {
      running.add(_e.toolCallId);
      if (!ticking) {
        ticking = setInterval(() => void beat(ctx, true), BEAT_MS);
        ticking.unref?.(); // it never keeps the agent's process alive
      }
      return beat(ctx);
    });
    on("tool_result", (e, ctx) => {
      running.delete(e.toolCallId);
      if (!running.size) quiet();
      return hook("prompt", { hook_event_name: "PostToolUse", tool_name: e.toolName, tool_input: e.input }, ctx);
    });
    // pi's idle signal is "agent_settled" ("agent_end" can be followed by a retry); omp's turn end is "session_stop".
    on(OMP ? "session_stop" : "agent_settled", (e, ctx) => {
      quiet(); // a tool that ended with no result (an abort) must not beat through the idle time
      return hook("stop", { hook_event_name: "Stop", last_assistant_message: e.last_assistant_message }, ctx);
    });
    // An omp switch runs in the new session's context, after the old session's last prompt.
    const end = (reason: string, ctx: any, session_id = sessionId(ctx)) =>
      hook("session-end", { hook_event_name: "SessionEnd", ...(ORCHESTRATOR ? { orchestrator: true } : {}), reason, session_id }, ctx);
    const switched = (_e: any, ctx: any) => {
      const previous = promptSession;
      promptSession = undefined;
      quiet();
      return previous ? end("clear", ctx, previous) : Promise.resolve();
    };
    if (OMP) {
      on("session_switch", switched);
      on("session_branch", switched);
    }
    on("session_shutdown", (e, ctx) => {
      quiet();
      return !OMP && e.reason === "reload" ? Promise.resolve() : end(OMP || e.reason === "quit" ? "quit" : "clear", ctx);
    });
  } catch {}
}

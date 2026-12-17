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

// Keep this pi-subagents adapter in sync with the other standalone extension.
function childLifecycle(
  pi: any,
  sessionId: (ctx: any) => unknown,
  activity: (ctx: any) => void,
) {
  const rpc = "subagents:rpc:v1:";
  const events = pi.events;
  const unsubscribers: (() => void)[] = [];
  const earlyReady = new Set<string>();
  let sequence = 0;
  let session: {
    id: string;
    ctx: any;
    known: boolean;
    restored: boolean;
    stop?: () => void;
    stopped: boolean;
    snapshot?: string;
    uncertain: boolean;
    runs: Set<string>; // Ownership for terminal proof, independent of the provider’s active count.
    terminal: Set<string>;
    proofs: Map<string, Map<string, string>>;
  } | undefined;
  let queued = false;
  let cancel: (() => void) | undefined;
  let closed = false;

  const hasProvider = () => {
    try { return pi.getAllTools?.().some((tool: any) => tool.name === "subagent") === true; } catch { return true; }
  };
  const current = (ctx: any, restored = false) => {
    const id = sessionId(ctx);
    if (closed || typeof id !== "string" || !id) return;
    if (session?.id !== id) {
      cancel?.();
      session = {
        id, ctx, known: earlyReady.has(id), restored, stopped: false, uncertain: false,
        runs: new Set(), terminal: new Set(), proofs: new Map(),
      };
      earlyReady.clear();
    } else {
      session.ctx = ctx;
      session.restored ||= restored;
    }
    return session;
  };
  const safely = (run: () => void) => { try { run(); } catch {} };
  const on = (name: string, handle: (value: any) => void) => {
    try { return events?.on(name, (value: any) => safely(() => handle(value))); } catch { return undefined; }
  };
  const rows = (items: any): any[] => Array.isArray(items) ? items : [];
  const tokens = (t: any) => [t?.input, t?.output, t?.total, t?.window, t?.windowPeak];
  const facts = (row: any): unknown => [
    row?.id, row?.state, row?.startedAt, row?.updatedAt, row?.progressUpdatedAt, row?.activity?.state,
    row?.activity?.lastActivityAt, row?.activity?.turnCount, row?.activity?.toolCount,
    rows(row?.children).map(facts).map((child) => JSON.stringify(child)).sort(),
  ];
  const reconcile = () => {
    cancel?.();
    if (queued || closed) return;
    queued = true;
    // pi's event bus dispatches synchronously. Let the provider's other listeners finish updating its state.
    queueMicrotask(() => safely(() => {
      queued = false;
      const owner = session;
      if (!owner || sessionId(owner.ctx) !== owner.id || !(owner.known ||= hasProvider())) return;
      const requestId = `forge-${process.pid}-${++sequence}-${Math.random().toString(36).slice(2)}`;
      let off: (() => void) | undefined;
      let timer: ReturnType<typeof setTimeout>;
      let finished = false;
      const dispose = () => {
        finished = true;
        clearTimeout(timer);
        if (off) safely(off);
        cancel = undefined;
      };
      const finish = (reply?: any) => {
        if (finished) return;
        // Invalidate even a synchronous reply if a newer hint arrives in the same dispatch.
        queueMicrotask(() => safely(() => {
          if (finished) return;
          dispose();
          if (owner !== session || sessionId(owner.ctx) !== owner.id) return;
          const data = reply?.data;
          const fleet = data?.fleet;
          const count = fleet?.totalActive;
          const snapshot = data?.asyncSnapshot;
          const valid = reply?.version === 1 && reply.requestId === requestId && reply.method === "status"
            && reply.success === true && fleet?.version === 1 && Number.isSafeInteger(count) && count >= 0
            && Array.isArray(fleet.entries) && snapshot?.kind === "pi-subagents.async-status-snapshot"
            && snapshot.version === 1 && Array.isArray(snapshot.runs);
          let changed = false;
          if (valid) {
            const runs = snapshot.runs as any[];
            for (const run of runs) {
              if (typeof run?.id === "string") owner.runs.add(run.id);
            }
            const entries = rows(fleet.entries).map((row) => JSON.stringify([row?.key, row?.startedAt, tokens(row?.tokens)])).sort();
            const fingerprint = JSON.stringify([count, entries, runs.map(facts).map((row) => JSON.stringify(row)).sort()]);
            changed = owner.snapshot !== fingerprint;
            owner.snapshot = fingerprint;
          }
          const veto = Array.from(owner.proofs.values()).some((proofs) =>
            Array.from(proofs.values()).some((state) => state === "unknown" || state === "pending"));
          // shortcut: restored status omits process proofs and may omit failed runs, upgrade when native discovery exposes them.
          const uncertain = !valid || owner.restored || veto;
          if ((valid && count > 0) || uncertain) {
            owner.stopped = false;
            if ((valid && count > 0 && changed) || (uncertain && !owner.uncertain)) activity(owner.ctx);
          } else if (owner.stop && !owner.stopped) {
            owner.stopped = true;
            owner.stop();
          }
          owner.uncertain = uncertain;
        }));
      };
      cancel = dispose;
      off = on(rpc + "reply:" + requestId, finish);
      timer = setTimeout(finish, 1000);
      timer.unref?.();
      try { events?.emit(rpc + "request", { version: 1, requestId, method: "status", params: {} }); } catch { finish(); }
    }));
  };

  const subscribe = () => {
    const listen = (name: string, handle: (value: any) => void) => {
      const off = on(name, handle);
      if (typeof off === "function") unsubscribers.push(off);
    };
    listen(rpc + "ready", (e) => {
      const id = e?.session?.sessionId;
      if (typeof id !== "string") return;
      if (!session) earlyReady.add(id);
      else if (id === session.id) {
        session.known = true;
        reconcile();
      }
    });
    listen("subagent:jobs-changed", (e) => {
      if (session && (e?.sessionId === undefined || e.sessionId === session.id)) reconcile();
    });
    const lifecycle = (id: unknown, e: any, terminal = false) => {
      if (!session || typeof id !== "string" || !id) return;
      if (e.sessionId !== undefined ? e.sessionId !== session.id
        : e.parentWorkflowRunId && !session.runs.has(e.parentWorkflowRunId) && !session.runs.has(id)) return;
      session.known = true;
      // Ownerless foreground hints trigger a read. Only known runs can supply process proof.
      if (e.sessionId === session.id || session.runs.has(e.parentWorkflowRunId) || session.runs.has(id)) {
        session.runs.add(id);
        if (terminal) {
          session.terminal.add(id);
          session.proofs.delete(id);
        }
      }
      reconcile();
    };
    listen("subagent:async-started", (e) => { if (e) lifecycle(e.id, e); });
    listen("subagent:async-complete", (e) => {
      if (e) lifecycle(e.runId ?? e.id, e, ["complete", "completed", "failed", "cancelled", "canceled", "stopped", "aborted", "partial", "rejected"].includes(e.state));
    });
    listen("task:subagent:lifecycle", (e) => {
      if (["started", "completed", "failed", "aborted"].includes(e?.status)) lifecycle(e.id, e, e.status !== "started");
    });
    listen("subagent:process-terminal", (e) => {
      const run = e?.runId;
      if (!session?.runs.has(run) || session.terminal.has(run)
        || (e.sessionId !== undefined && e.sessionId !== session.id)
        || !["pending", "unknown", "observed"].includes(e.state)) return;
      let proofs = session.proofs.get(run);
      if (!proofs) session.proofs.set(run, proofs = new Map());
      const key = JSON.stringify([e.runnerProcessInstanceId, e.childIndex]);
      const before = proofs.get(key);
      if (before === e.state || before === "observed") return;
      proofs.set(key, e.state);
      reconcile();
    });
  };
  subscribe();
  return {
    start(e: any, ctx: any) {
      if (closed) {
        closed = false;
        subscribe();
      }
      const restored = e.reason === "reload" || e.reason === "resume"
        || (e.reason === "startup" && ctx?.sessionManager?.getEntries?.().some(
          (entry: any) => ["message", "compaction", "branch_summary"].includes(entry.type),
        ) === true);
      if (current(ctx, restored)) reconcile();
    },
    resume(ctx: any) {
      const owner = current(ctx);
      if (!owner) return;
      owner.stop = undefined;
      owner.stopped = false;
    },
    settle(ctx: any, stop: () => void) {
      const owner = current(ctx);
      if (!owner || !(owner.known ||= hasProvider())) return false;
      owner.stop = stop;
      reconcile();
      return true;
    },
    shutdown() {
      closed = true;
      cancel?.();
      session = undefined;
      earlyReady.clear();
      for (const off of unsubscribers.splice(0)) safely(off);
    },
  };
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
    const children = OMP ? undefined : childLifecycle(pi, sessionId, (ctx) => {
      void hook("prompt", { hook_event_name: "SubagentActivity", at: Date.now() / 1000 }, ctx);
    });
    if (children) {
      on("session_start", async (e, ctx) => { children.start(e, ctx); });
      on("agent_start", async (_e, ctx) => { children.resume(ctx); });
    }
    // omp does not fire "input" in print mode; its "before_agent_start" carries the prompt in both modes.
    let promptSession: unknown;
    on(OMP ? "before_agent_start" : "input", (e, ctx) => {
      children?.resume(ctx);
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
      const stop = () => hook("stop", { hook_event_name: "Stop", last_assistant_message: e.last_assistant_message }, ctx);
      return children?.settle(ctx, stop) ? Promise.resolve() : stop();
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
      children?.shutdown();
      quiet();
      return !OMP && e.reason === "reload" ? Promise.resolve() : end(OMP || e.reason === "quit" ? "quit" : "clear", ctx);
    });
  } catch {}
}

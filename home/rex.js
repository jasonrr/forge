// Web Home's file for Rex. The Rex rules are in multiplexers/rex.py: terminal.js calls it, and this file runs no rex command but events.
import { helperMux } from "./terminal.js";

// A client that came or went, not a change. look()'s own rex calls are such clients, so these lines would make each look cause the next.
const CAME_OR_WENT = new Set(["client_connected", "client_disconnected"]);
const noise = (line) => {
  try {
    const e = JSON.parse(line);
    return e?.type === "session_event" && CAME_OR_WENT.has(e.payload?.event?.type);
  } catch { return false; }
};

export function rexMux(exec, env = {}) {
  const mux = helperMux({ name: "rex", label: "Rex", helper: "rex.py", where: "a Rex block" }, exec, env);
  return {
    ...mux,
    // rex events reports no change of program status, so Rex is polled too. null when the last look found no server, so nothing runs rex events in vain.
    async events(stream) {
      if (!mux.isUp()) return null;
      const s = stream("rex", ["--autostart=false", "events", "--json"]);
      return { ...s, onLine: (fn) => s.onLine((l) => { if (!noise(l)) fn(l); }) };
    },
  };
}

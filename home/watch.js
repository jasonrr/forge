// The server knows when an agent or a file of a track changed: one onChange, a short wait after the first change. It follows nothing of the engine.
import { watch as fsWatch } from "node:fs";

// onGone: the watch failed (the folder was removed); follow forgets it, and the next sync opens it again.
export const nodeWatch = (path, onEvent, onGone = () => {}) => {
  const w = fsWatch(path, { recursive: true }, () => onEvent());
  w.on("error", () => { w.close(); onGone(); });
  return { close: () => w.close() };
};

// The agents (the multiplexer's events) and each folder of paths(). A burst of changes gives one onChange: a timer that restarts on each change would never fire.
// events() gives the event stream of the multiplexer that is up, or null when none is (adapter.js events). hc events ends only when the core does (docs/decisions/2026-11-29-show-local-window.md), so a stream that ends after its first line is started again after retry.
// A stream that ends with no line (no hc, no app), or no stream at all, is tried again only at the next sync (server.js runs one each 5 s while a page is open: one herdr-app status, no failing hc events).
export function follow({ events, watchDir = nodeWatch, paths, onChange, wait = 500, retry = 5000, setTimeout: st = setTimeout, clearTimeout: ct = clearTimeout }) {
  const watches = new Map();
  let stopped = false, timer = null, again = null, current = null, starting = false;
  const bump = () => {
    if (stopped || timer) return;
    timer = st(() => { timer = null; if (!stopped) onChange(); }, wait);
  };
  const start = async () => {
    again = null;
    if (stopped || starting) return;
    starting = true;
    let s = null;
    try { s = await events(); } catch { /* none */ }
    starting = false;
    if (!s) return;
    if (stopped) return s.stop();
    current = s;
    let first = true; // the first line after each start is the full list, not a change
    s.onLine(() => { if (s !== current || stopped) return; if (first) first = false; else bump(); });
    s.onEnd(() => {
      if (s !== current || stopped) return;
      current = null;
      if (!first) again = st(start, retry);
    });
  };
  const sync = () => {
    if (stopped) return;
    if (!current && !again) start();
    const now = new Set(paths());
    for (const [p, w] of watches) if (!now.has(p)) { w.close(); watches.delete(p); }
    for (const p of now) {
      if (watches.has(p)) continue;
      try { const w = watchDir(p, bump, () => { if (watches.get(p) === w) watches.delete(p); }); watches.set(p, w); } catch { /* the folder is absent: tried again at the next sync */ }
    }
  };
  sync();
  return {
    sync,
    stop: () => {
      stopped = true;
      if (timer) ct(timer);
      if (again) ct(again);
      timer = again = null;
      current?.stop();
      watches.forEach((w) => w.close());
      watches.clear();
    },
  };
}

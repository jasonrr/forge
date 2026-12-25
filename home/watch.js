// The server knows when an agent or a file of a track changed: one onChange, a short wait after the first change. It follows nothing of the engine.
import { watch as fsWatch } from "node:fs";

// onGone: the watch failed (the folder was removed); follow forgets it, and the next sync opens it again.
export const nodeWatch = (path, onEvent, onGone = () => {}) => {
  const w = fsWatch(path, { recursive: true }, () => onEvent());
  w.on("error", () => { w.close(); onGone(); });
  return { close: () => w.close() };
};

// The agents (the multiplexer's events) and each folder of paths(). A burst of changes gives one onChange: a timer that restarts on each change would never fire.
// events(have) gives { name, stream, skipFirst } for each multiplexer that has a stream and whose name is not in have (adapter.js events). skipFirst: the first line is the full list, not a change.
// A stream that ends, or one that could not start, is tried again only at the next sync (server.js runs one each 5 s while a page is open: one herdr-app status, no failing hc events).
export function follow({ events, watchDir = nodeWatch, paths, onChange, wait = 500, setTimeout: st = setTimeout, clearTimeout: ct = clearTimeout }) {
  const watches = new Map(), streams = new Map(); // streams: by the multiplexer's name
  let stopped = false, timer = null, starting = false;
  const bump = () => {
    if (stopped || timer) return;
    timer = st(() => { timer = null; if (!stopped) onChange(); }, wait);
  };
  const start = async () => {
    if (stopped || starting) return;
    starting = true;
    let found = [];
    try { found = await events(new Set(streams.keys())); } catch { /* none */ }
    starting = false;
    for (const { name, stream: s, skipFirst } of found) {
      if (stopped) { s.stop(); continue; }
      streams.set(name, s);
      let first = skipFirst;
      s.onLine(() => { if (streams.get(name) !== s || stopped) return; if (first) first = false; else bump(); });
      s.onEnd(() => { if (streams.get(name) === s) streams.delete(name); });
    }
  };
  const sync = () => {
    if (stopped) return;
    start();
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
      timer = null;
      streams.forEach((s) => s.stop());
      watches.forEach((w) => w.close());
      watches.clear();
    },
  };
}

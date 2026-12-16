// The forge.open mark (docs/decisions/2026-12-16-web-home-agent-link.md): web Home's tap on "Open agent" writes a new value of this label on the agent's terminal, and this mod
// in each Herdr window shows the agent of a value it has not seen. seen: terminal address -> the last value (null: no label), from the look before. A terminal's first sight only
// remembers, so an old mark never moves a window that just opened (and a tap in the second before a first sight is lost: the person taps again). go: the addresses with a new value, lowest value first (the value is the tap's time), so the last is the newest tap.
// A copy of openMarks in herdr/mods/forge/model.js, which goes with native Home (docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md).
export function openMarks(seen, terminals) {
  const next = new Map(), go = [];
  for (const t of terminals ?? []) {
    const v = t.labels?.["forge.open"] ?? null;
    next.set(t.address, v);
    if (v !== null && seen.has(t.address) && seen.get(t.address) !== v) go.push([Number(v) || 0, t.address]);
  }
  return { seen: next, go: go.sort((a, b) => a[0] - b[0]).map((x) => x[1]) };
}

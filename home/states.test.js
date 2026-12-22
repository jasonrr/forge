// Home's UI state map (states.js), walked with Home's own code. A known difference is a `todo`: it shows in the output and fails no run.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runs, tracks, toneOf, trackState } from "./model.js";
import { TONES } from "./design.js";
import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS } from "./states.js";

// A known difference: want is what should hold and does not. The second test fails the day it holds: then take the known difference out.
const known = (name, why, want) => {
  test(name, { todo: why }, want);
  test("still so: " + name, () => assert.throws(want, assert.AssertionError, "this is fixed now: take the known difference out"));
};

// --- Table 1: a row's status ---
const ENGINE = JSON.parse(readFileSync(new URL("../engine/tests/contract/states/rows.json", import.meta.url), "utf8"));
const PATH = "/r/.claude/worktrees/ring", NOW = Date.parse("2026-11-02T12:00:00Z");
const PR = { number: 55, title: "Ring", body: "", url: "https://github.com/me/r/pull/55", isDraft: false, state: "OPEN", headRefName: "feat/ring", mergedAt: null };
// The track Home makes of one run: the engine's status goes through runs(), as Home reads it, and then through tracks(), which calls group().
const trackOf = (kind, [state, actor], { run = {}, blocked, agents = [], requests = [] } = {}) => {
  const said = { card: "t_1", repo: "me/r", clone: "/r", branch: "feat/ring", worktree: PATH, kind, locked_in: kind === "sandboxed", state, run_state: state, actor, text: "", updated_at: 5, ...run };
  const read = runs({ api: 3, runs: [said], requests, blocked: blocked ? [{ card: "t_1", reason: blocked }] : [] }, "files");
  assert.equal(read.runs.length, 1, "Home reads the run");
  const [t] = tracks({ worktrees: [{ path: PATH, branch: "feat/ring", main: false }], docs: {}, prs: [PR], agents: agents.map((a) => ({ ...a, cwd: PATH })), requests: read.requests, ages: {}, now: NOW, root: "/r", nwo: "me/r", runs: read.runs });
  assert.equal(t.run?.card, "t_1", "the track has the run");
  return t;
};
const statusOf = (t) => t.group + "/" + toneOf(t);
const rows = Object.entries(ROW_STATUS).flatMap(([kind, list]) => list.map(([state, actor, status]) => ({ kind, row: [state, actor], status })));
const takes = (m) => rows.filter((r) => m.kinds.includes(r.kind) && (!m.states || m.states.includes(r.row[0]))); // the rows that can have a modifier
const nameOf = ({ kind, row }) => `${kind} ${row[0]} / ${row[1] ?? "nobody acts (null)"}`;

test("row status: each row of the engine has one entry, and no entry is without a row", () => {
  assert.deepEqual(Object.keys(ROW_STATUS).sort(), Object.keys(ENGINE).sort());
  for (const [kind, pairs] of Object.entries(ENGINE)) assert.deepEqual(ROW_STATUS[kind].map(([state, actor]) => JSON.stringify([state, actor])).sort(), pairs.map((p) => JSON.stringify(p)).sort(), kind);
});

for (const r of rows) test(`row status: ${nameOf(r)} is ${r.status}`, () => assert.equal(statusOf(trackOf(r.kind, r.row)), r.status));

for (const m of MODIFIERS) test(`row status: ${m.name}`, () => {
  assert.ok(takes(m).length);
  for (const r of takes(m)) assert.equal(statusOf(trackOf(r.kind, r.row, m)), m.to(r.status, r.row), nameOf(r));
});

test("row status: the statuses are the ones Home gives, and each has a tone of design.js", () => {
  const none = tracks({ worktrees: [{ path: PATH, branch: "feat/ring", main: false }], prs: [], agents: [], now: NOW, root: "/r", nwo: "me/r" })[0]; // a track with no run
  assert.equal(statusOf(none), "hold/idle");
  const given = [statusOf(none), ...rows.map((r) => r.status), ...MODIFIERS.flatMap((m) => takes(m).map((r) => m.to(r.status, r.row)))];
  assert.deepEqual([...new Set(given)].sort(), [...STATUSES].sort());
  for (const s of STATUSES) assert.ok(TONES.includes(s.split("/")[1]), s);
});

for (const d of DIFFERS) {
  const m = MODIFIERS.find((x) => x.name === d.modifier), entry = rows.find((r) => r.kind === d.kind && r.row[0] === d.state && r.row[1] === d.actor);
  assert.ok(entry && (!d.modifier || m), "a known difference names a row and a modifier of the tables: " + JSON.stringify(d));
  const name = `${nameOf(entry)}${m ? ", " + m.name : ""}`, t = trackOf(d.kind, entry.row, m);
  test(`row status: the known difference of ${name} is still the table's status, ${d.today}`, () => assert.equal(m ? m.to(entry.status, entry.row) : entry.status, d.today, "the table changed: take the known difference out"));
  known(`row status: ${name} is not ${d.today}`, d.why, () => assert.notEqual(statusOf(t), d.today));
}

{
  const t = trackOf("sandboxed", ["finished", null]);
  assert.equal(t.pr.state, "OPEN");
  known("headline: a finished run whose pull request is open does not say Merged", "headline() in model.js says \"Merged as PR #n\" for every track with the tone done", () => assert.doesNotMatch(trackState(t, { now: NOW }).headline, /^Merged/));
}

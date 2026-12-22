# Web Home: the UI state map

**Goal:** Home has a table of its states, like the engine's, so that the page is tested together with the engine. `home/states.js` holds two tables: the status Home gives each row of the engine, and the life of a tap. `home/states.test.js` walks every row and every step of a tap with Home's own code, and fails when one is missing. One change of product code, with no change of behavior: what `main.js` decides about a POST's answer moves into one function of `home/app/logic.js`, so that the walk runs the same decisions.

**Design:** `docs/decisions/2026-12-22-home-redesign.md`

**Branch:** `feat/home-state-map`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_home_rows.py -n 0 && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js && bash hooks/glossary.test.sh`

**How it works.** The engine prints a state and an actor for each run. Task 1 writes every such pair into a contract file and holds the file equal to the engine's code. Task 2 gives each pair one status in Home and checks it through the real `runs()`, `tracks()` (which calls `group()`) and `toneOf()`. Task 3 puts what `main.js` decides about an answer into one function. Task 4 lists the states and steps of a tap, and a small walker visits every state that the real `taps.js` and `logic.js` can reach. Task 5 writes the rule down and proves by planted defects that the checks can fail.

Table 3, where the person is (view, repository filter, grouping, List or Floor, width), is not in this plan. It comes with the new Home list.

**Followed:**

- `docs/learnings.md`, "one-run-state (PR #390, 2026-12-07)": a table of states and moves ships in the same pull request with a walk that drives real code and a test that fails when a move has no walk; known differences have a list of their own; count what was looked at before you trust a zero (the walk prints its number of states).
- `docs/learnings.md`, "one-stored-run-state PR 3 (PR #491, 2026-12-10)": the setup of a known difference is checked outside the assertion that is expected to fail.
- `docs/learnings.md`, "stops-states-and-rechecks (PR #729, 2026-12-17)": an expected value does not come from the function under test, so the doing-words are written out in the test.
- `docs/learnings.md`, "home-shows-engine-problems (PR #507, 2026-12-11)": a contract file is held equal to what the engine really has.
- `docs/learnings.md`, "home-redesign-2 (PR #850, 2026-12-22)": a block is placed by the text it follows, not by a line number.
- `engine/tests/test_state_walk.py` (`WALKED`, `DIFFERS`, `test_every_move_is_walked`) is the pattern.

## Task 1
**List the engine's rows in a contract file and hold it equal to the engine**

**Exists because:** Home's tests cannot read the engine's Python tables, so a new state or actor of the engine would reach Home with no test failing. The contract covers the rows only: a state and its actor. What else decides a status (the actors `status.ours` puts in place of the row's for a held question, the phases of Stop, the phases of a delivery) is not in it: `MODIFIERS` in `home/states.js` keeps that by hand, and names beside each entry the code it comes from.

**Model:** haiku

**Files:** `engine/tests/test_home_rows.py` (new), `engine/tests/contract/states/rows.json` (new)

**Interfaces:**

- Takes: `track.ROWS` (pairs of a Full access run), `states.WHY` (the words for each pair of a Sandboxed run), `states.STATES`, `states.FACTS`, `states.acts(state, actor, facts)`, `states.MOVES`, `states.recording(whole)` and `states.TRIES` in `engine/muster/`. Change none of them.
- An actor of `None` in `track.ROWS` means that nobody acts: `track.released` returns it as it is, and `track.answer` gives `ended` the actor `None` from `ACTORS`. `muster status --json` prints it as null, so the file says null. No other actor stands in for it.
- Gives: `engine/tests/contract/states/rows.json`, `{"full-access": [[state, actor], …], "sandboxed": [[state, actor], …]}`, with 20 and 31 pairs. The keys are the values of `kind` in the status. Task 2 reads it.

**Steps, test first:**

1. Write `engine/tests/test_home_rows.py`:

```python
"""Every row of the engine that Home draws, in tests/contract/states/rows.json: home/states.test.js reads the same file.

A pair is [state, actor], the keys run_state and actor of `muster status --json`; an actor of null means that nobody acts.
A Full access run's pairs are track.ROWS as they stand (track.answer reads ACTORS only for a state that has one actor).
A Sandboxed run's pairs are the ones states.WHY has words for, and the ones an unfinished Record it gives (states.recording).
"""
import itertools
import json
from pathlib import Path

from muster import states, track

FIXTURE = Path(__file__).resolve().parent / "contract" / "states" / "rows.json"
SAY = "update engine/tests/contract/states/rows.json, then home/states.js"


def listed(kind):
    rows = [tuple(pair) for pair in json.loads(FIXTURE.read_text())[kind]]
    assert len(rows) == len(set(rows)), f"{kind}: a pair is there twice"
    return set(rows)


def recording():
    """The pairs while a move to recorded has not finished: the engine goes on, or the human after too many tries."""
    start = {a for a, b, _ in states.MOVES if b == "recorded"}
    who = {states.recording({"next": {"to": "recorded", "effects": ["record_check"], "done": [], "tries": tries}})[0]
           for tries in (0, states.TRIES)}
    return set(itertools.product(start, who))


def test_the_full_access_rows_are_track_s():
    assert listed("full-access") == set(track.ROWS), SAY


def test_the_sandboxed_rows_are_the_state_table_s():
    assert listed("sandboxed") == set(states.WHY) | recording(), SAY


def test_no_actor_of_the_state_table_is_left_out():
    """states.WHY is a table of words. So each actor the state table can give, by any mix of all the facts, must be in it too."""
    mixes = [dict(zip(states.FACTS, mix)) for mix in itertools.product(*states.FACTS.values())]
    given = {(s["name"], states.acts(s["name"], s["actor"], facts)) for s in states.STATES for facts in mixes}
    assert given - listed("sandboxed") == set(), SAY
```

2. Run `bash scripts/test-engine.sh tests/test_home_rows.py -n 0`: three tests fail with FileNotFoundError.

3. Write `engine/tests/contract/states/rows.json`:

```json
{
  "full-access": [
    ["merged", "human"],
    ["merged", "nobody"],
    ["merged", "cleanup"],
    ["not-released", null],
    ["releasing", "engine"],
    ["live", "cleanup"],
    ["not-live", "human"],
    ["not-live", "engine"],
    ["not-live", null],
    ["ended", null],
    ["asking", "human"],
    ["working", "session"],
    ["wrapping", "nobody"],
    ["ready", "nobody"],
    ["ready", "human"],
    ["unavailable", "human"],
    ["ended-session", "human"],
    ["idle", "nobody"],
    ["quiet", "nobody"],
    ["waiting", "human"]
  ],
  "sandboxed": [
    ["gone", null],
    ["launching", "engine"],
    ["launch-failed", "human"],
    ["working", "human"],
    ["working", "session"],
    ["asking", "agent"],
    ["asking", "coordinator"],
    ["asking", "engine"],
    ["asking", "human"],
    ["stopped", null],
    ["recorded", null],
    ["dismissed", null],
    ["deciding-merge", "agent"],
    ["finished", null],
    ["finished", "coordinator"],
    ["finished", "human"],
    ["finished-skipped", "human"],
    ["recommended", "engine"],
    ["recommended", "human"],
    ["recommended", "nobody"],
    ["revising", "human"],
    ["revising", "session"],
    ["merging", "engine"],
    ["merged", "cleanup"],
    ["merged", "human"],
    ["merged", "nobody"],
    ["not-released", null],
    ["releasing", "engine"],
    ["live", "cleanup"],
    ["not-live", "engine"],
    ["not-live", "human"]
  ]
}
```

4. Run the same command: three tests pass. Then run `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_home_rows.py -n 0`

## Task 2
**Give each row of the engine one status in Home, and check it with Home's own code**

**Exists because:** `group()` and `toneOf()` in `home/model.js` decide a status by rules spread over several lines, and today's tests check a few rows by example. A row that nobody thought of gets some status, and no test says so.

**Model:** sonnet

**Files:** `home/states.js` (new), `home/states.test.js` (new)

**Interfaces:**

- Takes: `engine/tests/contract/states/rows.json`, `{"full-access": [[state, actor], …], "sandboxed": [[state, actor], …]}` (an actor of null: nobody acts). It exists, and `engine/tests/test_home_rows.py` holds it equal to the engine.
- Takes from `home/model.js`, unchanged: `runs(status, "files")`, which reads `muster status --json`; `tracks(input)`, which sets `t.group` with `group()`; `toneOf(t)`; `trackState(t, { now })`. And `TONES` from `home/design.js`.
- Gives, from `home/states.js`: `STATUSES`, `ROW_STATUS` (kind to a list of `[state, actor, status]`), `MODIFIERS`, `DIFFERS`. A status is `"<group>/<tone>"`. Task 4 adds two more exports to the same file and uses `known(name, why, want)` of the test file.
- `home/model.js` does not import `home/states.js`, and the server does not serve it.

**Findings.** Do not change product code for these. The table holds what the code gives today.

Known differences. Each is a `todo` in the output, and a second test fails the day it is fixed. An entry of `DIFFERS` also has `today`, its status as a literal, and a normal test holds it equal to the table: so a fix that changes the code and the table and leaves the entry fails too.

- Full access `idle` / `nobody` is `flight/work`: Home says "Agent's move" and "An agent is working" for a run where no agent did anything for a day.
- `merged` / `nobody`, both kinds, is `flight/work`: the release waits for CI, and Home says the same.
- Sandboxed `recommended` / `nobody` is `flight/work`: the merge waits for CI, and Home says the same.
- Sandboxed `stopped` with the engine's blocked reason is `done/stop`: it is in Done and says "Stuck" and "The run is blocked". The engine lists every stopped run as blocked (`states.standing`); only one stopped with the Stop button has the `stop` key, which hides that.
- `headline()` in `model.js` says "Merged as PR #n" for every track with the tone `done`, so also for a `finished` run whose pull request is open.

Seen, and not marked as wrong:

- Full access `quiet` / `nobody` is `flight/work`. `model.test.js` asserts it on purpose.
- A row whose actor is `engine` (launching, merging, releasing) is `flight/work` too, so it also reads "An agent is working" while muster works.
- Full access `not-live` / null is `done/done`: a release that failed and was left so has the tone of a success. Its text says that it is not live.
- `status.ours` can print `asking` with the actor `engine` or `nobody` for a held question that has its answer. `track.ROWS` does not list these two pairs, so they are modifiers here.
- `states.WHY` has words for `asking` / `coordinator`, and no code gives that pair.
- `group()` gives an actor that Home does not know `done`. No row has such an actor today; a new one fails the test of the contract file.

**Steps, test first:**

1. Write `home/states.test.js`:

```js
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
```

2. Run `node --test home/states.test.js`: it fails, because `home/states.js` is not there.

3. Write `home/states.js`:

```js
// Home's UI state map: the tables of what Home shows. states.test.js walks each row and each step with Home's own code, and fails when one is missing.
// The page never loads this file. A change to a status rule or a step of a tap changes its table here and the walk in the same pull request.

// --- Table 1: a row's status ---
// A status is the group and the tone Home's code gives a track, as "group/tone" (group and toneOf in model.js, TONES in design.js).
export const STATUSES = ["needs/you", "needs/stop", "flight/work", "flight/wrap", "flight/stop", "done/done", "done/stop", "hold/idle"];
// [state, actor, status] for each row of the engine: run_state and actor of `muster status --json` (null: nobody acts).
// engine/tests/test_home_rows.py holds the pairs of engine/tests/contract/states/rows.json equal to the engine's code, and states.test.js holds these equal to that file.
export const ROW_STATUS = {
  "full-access": [
    ["merged", "human", "needs/you"],
    ["merged", "nobody", "flight/work"],
    ["merged", "cleanup", "done/done"],
    ["not-released", null, "done/done"],
    ["releasing", "engine", "flight/work"],
    ["live", "cleanup", "done/done"],
    ["not-live", "human", "needs/you"],
    ["not-live", "engine", "flight/work"],
    ["not-live", null, "done/done"],
    ["ended", null, "done/done"],
    ["asking", "human", "needs/you"],
    ["working", "session", "flight/work"],
    ["wrapping", "nobody", "flight/wrap"],
    ["ready", "nobody", "flight/wrap"],
    ["ready", "human", "needs/you"],
    ["unavailable", "human", "needs/you"],
    ["ended-session", "human", "needs/you"],
    ["idle", "nobody", "flight/work"],
    ["quiet", "nobody", "flight/work"],
    ["waiting", "human", "needs/you"],
  ],
  sandboxed: [
    ["gone", null, "done/done"],
    ["launching", "engine", "flight/work"],
    ["launch-failed", "human", "needs/you"],
    ["working", "human", "needs/you"],
    ["working", "session", "flight/work"],
    ["asking", "agent", "flight/work"],
    ["asking", "coordinator", "flight/work"],
    ["asking", "engine", "flight/work"],
    ["asking", "human", "needs/you"],
    ["stopped", null, "done/done"],
    ["recorded", null, "done/done"],
    ["dismissed", null, "done/done"],
    ["deciding-merge", "agent", "flight/work"],
    ["finished", null, "done/done"],
    ["finished", "coordinator", "flight/work"],
    ["finished", "human", "needs/you"],
    ["finished-skipped", "human", "needs/you"],
    ["recommended", "engine", "flight/work"],
    ["recommended", "human", "needs/you"],
    ["recommended", "nobody", "flight/work"],
    ["revising", "human", "needs/you"],
    ["revising", "session", "flight/work"],
    ["merging", "engine", "flight/work"],
    ["merged", "cleanup", "done/done"],
    ["merged", "human", "needs/you"],
    ["merged", "nobody", "flight/work"],
    ["not-released", null, "done/done"],
    ["releasing", "engine", "flight/work"],
    ["live", "cleanup", "done/done"],
    ["not-live", "engine", "flight/work"],
    ["not-live", "human", "needs/you"],
  ],
};

// What else decides a status, beside the state and the actor. run: more keys of the run in `muster status --json`; blocked: the reason in its list "blocked";
// requests: its open requests; agents: the agents of the worktree. kinds: the run kinds that can have it; states: only these states (none: each).
// to: the status it makes of the row's own, was; row: [state, actor].
const over = (state, actor) => ["merged", "not-released", "releasing", "live", "not-live"].includes(state) || actor === null || actor === "cleanup";
const BOTH = ["full-access", "sandboxed"], FULL = ["full-access"], BOXED = ["sandboxed"];
const ASK = { id: "q1", run_card: "t_1", kind: "question", questions: [{ text: "Retry?" }], choices: [["Retry", "Skip"]] };
const sent = (phase) => ({ deliveries: [{ id: "q0", phase }] });
const flying = (was) => (was === "flight/wrap" ? was : "flight/work"), stuck = (was) => was.split("/")[0] + "/stop";
// Kept by hand: no contract file holds these. The comment above each group names the code its keys and values come from, so look there when the engine changes.
export const MODIFIERS = [
  // engine/muster/status.py: "requests" of the status, and "blocked", its list of runs with a reason (runs.blocked). In model.js: asks() and group().
  { name: "a request is open", kinds: BOTH, requests: [ASK], to: (was) => was }, // the engine's actor has said it already
  { name: "the run is blocked", kinds: BOXED, blocked: "launch failed", to: stuck },
  // engine/muster/track.py worktree_presence(), printed by status.ours as "worktree_presence": presence.
  { name: "its worktree is unavailable", kinds: FULL, run: { worktree_presence: "unavailable" }, to: () => "needs/you" },
  // home/model.js relayWaiting(): a.mux === "relay" && a.status === "blocked". The engine's row does not say it.
  { name: "its relay agent asks", kinds: FULL, agents: [{ address: "r1", mux: "relay", status: "blocked" }], to: (was, [state, actor]) => (over(state, actor) ? was : "needs/you") },
  // engine/muster/inbox.py deliveries(): if phase in ("waiting", "sending", "uncertain"), and the latest "failed". In model.js: group().
  { name: "an answer waits to be sent", kinds: BOTH, run: sent("waiting"), to: flying },
  { name: "an answer is being sent", kinds: BOTH, run: sent("sending"), to: flying },
  { name: "an answer was not delivered", kinds: BOTH, run: sent("failed"), to: (was) => was },
  { name: "an answer may not have arrived", kinds: BOTH, run: sent("uncertain"), to: () => "needs/you" },
  { name: "an answer is being sent and a request is open", kinds: BOTH, run: sent("sending"), requests: [ASK], to: () => "needs/you" },
  { name: "an answer is being sent and an approval is open", kinds: FULL, run: { ...sent("sending"), approve: { text: "make", id: "a1" } }, to: () => "needs/you" }, // the approval: track.approve_of, called by status.ours
  { name: "an answer is being sent and the run is blocked", kinds: BOXED, run: sent("sending"), blocked: "launch failed", to: () => "needs/stop" },
  // engine/muster/status.py ours(): actor = "engine" if outcome["phase"] in ("waiting", "sending") else "nobody", in place of the actor of the asking row.
  { name: "a held question has its answer on the way", kinds: FULL, states: ["asking"], run: { ...sent("sending"), actor: "engine" }, to: () => "flight/work" },
  { name: "a held question has its answer", kinds: FULL, states: ["asking"], run: { actor: "nobody" }, to: () => "flight/work" },
  // engine/muster/status.py entry(): actor = "human" if phase == "failed" else "engine" if phase in ("requested", "stopping") else None. The phases are the ones engine/muster/stopping.py saves.
  { name: "Stop was asked", kinds: BOXED, run: { stop: { phase: "requested" }, actor: "engine" }, to: () => "flight/work" },
  { name: "Stop runs", kinds: BOXED, run: { stop: { phase: "stopping" }, actor: "engine" }, to: () => "flight/work" },
  { name: "Stop failed", kinds: BOXED, run: { stop: { phase: "failed" }, actor: "human" }, to: () => "needs/stop" },
  { name: "Stop failed and an answer is being sent", kinds: BOXED, run: { ...sent("sending"), stop: { phase: "failed" }, actor: "human" }, to: () => "needs/stop" },
  { name: "Stop ended", kinds: BOXED, run: { stop: { phase: "stopped" }, actor: null }, to: () => "done/done" },
  { name: "Stop came after the merge", kinds: BOXED, run: { stop: { phase: "merged" }, actor: null }, to: () => "done/done" },
];

// Rows whose status today says something false. The tables above hold what the code gives, so the day it is fixed the row's own test fails:
// then change the row and take its line out here. today: the status it has now, written out, so a line that stays after the row changed fails. modifier: the row is wrong only with it.
export const DIFFERS = [
  { kind: "full-access", state: "idle", actor: "nobody", today: "flight/work", why: "no agent did anything for a day, and Home says that an agent is working" },
  { kind: "full-access", state: "merged", actor: "nobody", today: "flight/work", why: "the release waits for CI, and Home says that an agent is working" },
  { kind: "sandboxed", state: "merged", actor: "nobody", today: "flight/work", why: "the release waits for CI, and Home says that an agent is working" },
  { kind: "sandboxed", state: "recommended", actor: "nobody", today: "flight/work", why: "the merge waits for CI, and Home says that an agent is working" },
  { kind: "sandboxed", state: "stopped", actor: null, modifier: "the run is blocked", today: "done/stop", why: "a run that a person stopped is over, and Home says that it is stuck" },
];
```

4. Run the same command: 0 fail, 83 pass and 6 todo. A `todo` prints its assertion under "failing tests" and does not fail the run (exit 0).

**Verify:** `node --test home/states.test.js`

## Task 3
**Give main.js's decisions about an answer one function, which the walk can call**

**Exists because:** what Home does with an answer (which toast, whether the person is away, whether a confirm opens or closes) is written inside the submit handler of `main.js`, which needs a browser. A test could only copy it, and a copy stays green when `main.js` breaks.

**Model:** sonnet

**Files:** `home/app/logic.js`, `home/app/main.js`, `home/app.test.js`

**Interfaces:**

- Takes, unchanged, from `home/app/logic.js`: `leftPlace(at, now)`, `confirmWaits(result, open, own)` and `afterPost(result, route, moved, waits)`.
- Gives, from `home/app/logic.js`: `answered(result, { at, now, openConfirm, own, route, start, offScreen })`, which returns `{ toast?, confirm?, go?, load, away, closes, unsent, stays }`. Task 4 calls it.
- This is the one change of product code, and what the person sees does not change. `main.js` still does every effect: it ends the tap, resets the form, draws and navigates.
- `main.js` cannot run in a test. So one test holds that `taps.end(tap);` directly follows the `await send(…)` with no condition, and another holds the call of `answered` and the list of conditions after it.

**Steps, test first:**

1. In `home/app.test.js`, in the import from `./app/logic.js`, replace

```js
import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, confirmWaits, matches,
```

with

```js
import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches,
```

2. In the test "main.js gives each POST a tap id, begins and ends its look, follows its steps, and draws it again after syncStart", replace

```js
  const at = ["taps.begin(tap, form, by);", "await send(action, body, tap);", "taps.end(tap);", "if (result.ok) {"].map((s) => src.indexOf(s));
  assert.ok(at.every((n, i) => n > 0 && (!i || n > at[i - 1])), at.join());
```

with

```js
  const at = ["taps.begin(tap, form, by);", "await send(action, body, tap);", "taps.end(tap);", "if (result.ok) {"].map((s) => src.indexOf(s));
  assert.ok(at.every((n, i) => n > 0 && (!i || n > at[i - 1])), at.join());
  assert.ok(src.includes("\n  const result = await send(action, body, tap);\n  taps.end(tap);\n")); // directly after the answer, whatever it is: a refused tap ends too
```

3. In the test "confirmWaits: a confirm that comes while another tap's confirm is open does not take its place", remove this line. The new tests of step 4 hold the call:

```js
  assert.match(readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), /confirmWaits\(result, state\.confirm, confirm\)/);
```

4. Directly above the line `test("leftPlace: another page or another repository is a move; the same place is not", () => {`, add this with one empty line after it:

```js
test("answered: what main.js does with a POST's answer, and what it leaves alone", () => {
  const home = { page: "home", repo: "/r", path: undefined }, track = { page: "track", repo: "/r", path: "/w" }, route = { page: "home", params: { repo: "/r" } };
  const toast = { tone: "done", title: "Merged PR #7" }, ran = { ok: true, toast, location: "/" }, no = { ok: false, toast }, asks = { ok: false, confirm: { text: "Sure?" } }, own = { text: "Merge A?" }, other = { text: "Stop B?" };
  const does = (result, more = {}) => answered(result, { at: home, now: home, openConfirm: null, own: null, route, ...more });
  const none = { away: false, closes: false, unsent: false, stays: false, load: false };
  assert.deepEqual(does(ran), { ...none, toast, load: true }); // the place on screen: new data and no new address
  assert.deepEqual(does(no), { ...none, toast });
  assert.deepEqual(does({ ...ran, location: "/track?repo=/r&path=/w" }), { ...none, toast, go: { page: "track", params: { repo: "/r", path: "/w" } }, load: true });
  // The confirm: an answer opens one, its own answer closes it, and no other tap's answer touches it.
  assert.deepEqual(does(asks), { ...none, confirm: asks.confirm });
  assert.deepEqual(does(asks, { openConfirm: own, own }), { ...none, confirm: asks.confirm }); // its request changed: the new question takes the old one's place
  for (const result of [ran, no]) {
    assert.equal(does(result, { openConfirm: own, own }).closes, true);
    assert.equal(does(result, { openConfirm: other }).closes, false);
    assert.equal(does(result, { openConfirm: other, own }).closes, false);
    assert.equal(does(result, { own }).closes, false);
  }
  const waits = does(asks, { openConfirm: other });
  assert.deepEqual(waits, { ...none, away: true, toast: waits.toast });
  assert.equal(waits.toast.title, "Another question is open.");
  // The person left: a toast, no way back and no confirm. Home's data is read again only for the same repository.
  assert.deepEqual(does(ran, { now: track }), { ...none, away: true, toast, load: true });
  assert.deepEqual(does(ran, { now: { ...home, repo: "/q" } }), { ...none, away: true, toast });
  assert.deepEqual(does(no, { now: track }), { ...none, away: true, toast });
  assert.equal(does(asks, { now: track, openConfirm: other }).toast.title, "Not done: it asks first.");
  assert.equal(does(ran, { now: track, openConfirm: own, own }).closes, true);
  // Start: a refusal stays in the form, or its text is kept when the form is gone.
  assert.deepEqual(does(no, { start: true }), { ...none, toast, stays: true });
  assert.deepEqual(does(no, { start: true, offScreen: true }), { ...none, away: true, toast, unsent: true });
  assert.deepEqual(does(no, { start: true, now: track }), { ...none, away: true, toast, unsent: true });
  assert.deepEqual(does(ran, { start: true, offScreen: true }), { ...none, away: true, toast, load: true });
});

test("main.js does what answered says, and decides nothing itself", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), call = "  const next = answered(result, { at, now: placeNow(), openConfirm: state.confirm, own: confirm, route: state.route, start, offScreen: start && !form.isConnected });\n", from = src.indexOf(call);
  assert.ok(from > src.indexOf("taps.end(tap);"));
  const rest = src.slice(from + call.length, src.indexOf("\n};\n", from));
  assert.deepEqual([...rest.matchAll(/\bif \((.*?)\) /g)].map((m) => m[1]), ["next.unsent", "next.confirm", "next.closes", "next.stays", "document.activeElement === document.body", "!result.lost", "next.toast", "next.go", "!moves", "next.load"]);
  assert.match(rest, /if \(next\.confirm\) update\(\{ confirm: \{ \.\.\.next\.confirm, request \} \}\);\n  else if \(next\.closes\) update\(\{ confirm: null \}\);\n/);
  assert.equal(rest.split("confirm: null").length, 2);
});
```

5. Run `node --test home/app.test.js`: it fails, because `logic.js` has no export `answered`.

6. Add this at the end of `home/app/logic.js`, after an empty line:

```js
// What main.js does with a POST's answer: every decision between `await send(…)` and the end of its submit handler. The walk of states.test.js calls it too, so main.js decides nothing of its own there.
// at, now: the place (leftPlace) the form was sent from, and the one the person is at. openConfirm: the confirm that is open now. own: the confirm this POST was sent from, or null.
// start: it is the Start form; offScreen: that form is not on the screen any more.
// Gives { toast?, confirm?, go?, load, away, closes, unsent, stays }: go, a route to another place; load, read the data again; away, the answer only says what happened; closes, the open confirm goes;
// unsent, the text of a Start is kept for the next time it opens; stays, the Start form stays and says why.
export function answered(result, { at, now, openConfirm, own, route, start = false, offScreen = false }) {
  const gone = offScreen || leftPlace(at, now), waits = !gone && confirmWaits(result, openConfirm, own), away = gone || waits, { go, reload, ...next } = afterPost(result, route, away, waits);
  return { ...next, away, closes: !next.confirm && !!own && openConfirm === own, unsent: start && away && !result.ok, stays: start && !away && !result.ok,
    // The repository or the track on screen needs no new address, only new data.
    ...(go && leftPlace(now, { page: go.page, repo: go.params.repo ?? now.repo, path: go.params.path }) ? { go } : {}),
    load: reload || (away && !!result.ok && now.repo === at.repo) }; // elsewhere on the same repository: Home's data is still new
}
```

7. In `home/app/main.js`, in the import from `./logic.js`, replace

```js
import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, confirmWaits, docTooBig,
```

with

```js
import { routeOf, hrefOf, homeAsk, homeKey, busy, answered, docTooBig,
```

8. In `onSubmit` of `home/app/main.js`, replace these lines, from `const gone` to the end of the function,

```js
  const gone = (start && !form.isConnected) || leftPlace(at, placeNow()), waits = !gone && confirmWaits(result, state.confirm, confirm), away = gone || waits, next = afterPost(result, state.route, away, waits);
  if (start && away && !result.ok) update({ unsent: { form: startOf, params: Object.fromEntries(body) } });
  if (next.confirm) update({ confirm: { ...next.confirm, request } });
  else if (confirm && state.confirm === confirm) update({ confirm: null });
  if (start && !away && !result.ok) { // the form stays as it is and says why; its choices are read again, because the refusal can be about one that changed
    const { title, text } = result.toast;
    update({ said: { text: result.lost ? title + " " + text : text || title, bad: true } });
    if (document.activeElement === document.body) focused.focus();
    if (!result.lost) loadStart(state.said.text);
    return;
  }
  if (next.toast) say(next.toast);
  // The repository or the track on screen needs no new address, only new data.
  if (next.go && leftPlace(placeNow(), { page: next.go.page, repo: next.go.params.repo ?? repoNow(), path: next.go.params.path })) {
    const moves = isElsewhere(next.go); // then show loads the data
    go(next.go);
    if (!moves) load();
    return;
  }
  if (next.reload || (away && result.ok && repoNow() === from)) load(); // elsewhere on the same repository: Home's data is still new
```

with

```js
  const next = answered(result, { at, now: placeNow(), openConfirm: state.confirm, own: confirm, route: state.route, start, offScreen: start && !form.isConnected });
  if (next.unsent) update({ unsent: { form: startOf, params: Object.fromEntries(body) } });
  if (next.confirm) update({ confirm: { ...next.confirm, request } });
  else if (next.closes) update({ confirm: null });
  if (next.stays) { // the form stays as it is and says why; its choices are read again, because the refusal can be about one that changed
    const { title, text } = result.toast;
    update({ said: { text: result.lost ? title + " " + text : text || title, bad: true } });
    if (document.activeElement === document.body) focused.focus();
    if (!result.lost) loadStart(state.said.text);
    return;
  }
  if (next.toast) say(next.toast);
  if (next.go) {
    const moves = isElsewhere(next.go); // then show loads the data
    go(next.go);
    if (!moves) load();
    return;
  }
  if (next.load) load();
```

9. Run `node --test home/app.test.js`: every test passes. Then run `node home/layout-check.mjs`, because the page loads `main.js`. It needs Chrome: when Chrome does not start, say so in your task report.

**Verify:** `node --test home/app.test.js`

## Task 4
**List a tap's states and steps, and visit every state it can reach**

**Exists because:** a pressed button that never comes back, or that shows another tap's step, needs a certain order of a draw, a step and an answer. The tests in `app.test.js` try a few orders by hand; this one tries all of a small model.

**Model:** sonnet

**Files:** `home/states.js`, `home/states.test.js`

**Interfaces:**

- Takes, unchanged: `tapsOf(root)` in `home/app/taps.js` (`begin(id, form, by)`, `step(id, text)`, `draw()`, `end(id)`; the doing-word comes from `doing` in `logic.js`), `unanswered(status)` and `answered(result, { at, now, openConfirm, own, route })` in `home/app/logic.js` (`answered` gives `{ toast?, confirm?, go?, load, away, closes, unsent, stays }`, and `main.js` does what it says), and `toastOf` in `home/model.js`, which makes the server's toast.
- Takes: `known(name, why, want)` in `home/states.test.js`. It registers the test `want` as a `todo`, and a second test that fails when `want` holds.
- Gives, from `home/states.js`: `TAP_STATES`, a list of names, and `TAP_STEPS`, a list of `[step, from, to, the rule]` (`to` null: the state stays). A step is what happens to a tap; the server's `progress` text is one of them, "a step of this tap".
- `home/app/main.js` needs a browser, so `onSubmit` itself is not run. The model calls the same functions in the same order, and `answered` decides for both. The tests "main.js gives each POST a tap id…" and "main.js does what answered says…" in `app.test.js` hold the order and the call in the source.
- The forms A and B are of two rows and have the same buttons, by name and value, so a tap that is drawn on the other row's button is seen.
- `page` takes the taps module as a parameter. One test gives it a module whose `end` leaves a button off, and expects the walk to report it.
- Nothing in `taps.js` refuses a second submit. The browser does, because every button of the form is off. So the model's `press` returns when the button is off, and the check fails when `taps.js` leaves one on.
- An answer that asks first is a state of its own, `asks`, beside the three outcomes: nothing ran, and the confirm is open. When the person has left, or another confirm is open, it is `refused` with a toast.

**Steps, test first:**

1. In `home/states.test.js`, replace these three lines

```js
import { runs, tracks, toneOf, trackState } from "./model.js";
import { TONES } from "./design.js";
import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS } from "./states.js";
```

with

```js
import { runs, tracks, toneOf, toastOf, trackState } from "./model.js";
import { TONES } from "./design.js";
import { tapsOf } from "./app/taps.js";
import { answered, unanswered } from "./app/logic.js";
import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS } from "./states.js";
```

2. Add this at the end of `home/states.test.js`, after an empty line:

```js
// --- Table 2: a tap's life ---
// Visits every state that a model can reach, breadth first. A world holds real objects that cannot be copied, so each state is made again from its steps.
// actions: { name, params, can?, pre?, apply, post? }. can false: it cannot happen there, and is not tried. pre false: it is tried, and must change nothing.
// post gives what is wrong, or null. liveness: { name, by, from, to }: from each state with from, the actions named in by must be able to reach one with to.
function walk({ init, view, actions, invariants, liveness }) {
  const first = view(init()), nodes = new Map([[JSON.stringify(first), { view: first, steps: [], next: [] }]]), edges = [], fails = [];
  const fail = (name, steps, why) => fails.push({ name, why, steps: steps.map(([a, p]) => a.name + " " + JSON.stringify(p)) });
  for (const node of nodes.values()) { // the Map grows while it is read
    for (const i of invariants) if (!i.holds(node.view)) fail(i.name, node.steps, "does not hold");
    for (const a of actions) for (const p of a.params) {
      if (a.can && !a.can(node.view, p)) continue;
      const w = init(), steps = [...node.steps, [a, p]], allowed = a.pre?.(node.view, p) ?? true;
      let after, wrong;
      try { for (const [b, q] of steps) b.apply(w, q); after = view(w); wrong = allowed && a.post?.(node.view, after, p); } catch (e) { fail("no step throws", steps, String(e)); continue; }
      const key = JSON.stringify(after);
      if (!allowed && key !== JSON.stringify(node.view)) fail("precondition: " + a.name, steps, "it was not refused");
      if (wrong) fail("postcondition: " + a.name, steps, wrong);
      edges.push({ action: a.name, param: p, from: node.view, to: after });
      if (!nodes.has(key)) nodes.set(key, { view: after, steps, next: [] });
      node.next.push([a.name, key]);
    }
    if (nodes.size > 30000) { fail("the search ends", node.steps, "the model has too many states"); return { nodes, edges, fails }; } // liveness is not decided on a search that was cut off
  }
  for (const l of liveness) {
    const good = new Set([...nodes].filter(([, n]) => l.to(n.view)).map(([k]) => k));
    for (let size = -1; size !== good.size;) { size = good.size; for (const [k, n] of nodes) if (n.next.some(([name, to]) => l.by.includes(name) && good.has(to))) good.add(k); }
    for (const [k, n] of nodes) if (l.from(n.view) && !good.has(k)) fail(l.name, n.steps, "no way out");
  }
  return { nodes, edges, fails };
}

// The page of plain objects of app.test.js: what taps.js reads of a form and its buttons.
const button = (label, { name = "", value = "", off = false } = {}) => { const b = { name, value, disabled: off, isConnected: true, firstChild: { nodeType: 3, data: label }, classes: new Set(), attrs: {},
  classList: { add: (c) => b.classes.add(c), remove: (c) => b.classes.delete(c) }, setAttribute: (k, v) => { b.attrs[k] = v; }, removeAttribute: (k) => { delete b.attrs[k]; } }; return b; };
const formOf = ({ row, action, hidden }, buttons) => ({ buttons, closest: () => (row === null ? null : { dataset: { row } }), getAttribute: () => action,
  querySelectorAll: (sel) => (sel.startsWith("input") ? Object.entries(hidden).map(([name, value]) => ({ name, value })) : sel.includes(":not(:disabled)") ? buttons.filter((b) => !b.disabled) : buttons) });

// The same form of two rows, with the same buttons, and the confirm that an answer to one of them opens. The third button is off before any tap.
const CHOICES = [["Merge", { name: "pick", value: "Merge" }], ["Send back", { name: "pick", value: "Send back" }], ["Later", { name: "pick", value: "Later", off: true }]];
const FORMS = {
  A: { row: "r1", action: "/answer", hidden: { id: "q1" }, buttons: CHOICES },
  B: { row: "r2", action: "/answer", hidden: { id: "q2" }, buttons: CHOICES },
  confirm: { row: null, action: "/answer", hidden: { id: "q1", yes: "1" }, buttons: [["Merge", {}]] },
};
const WORDS = { Merge: "Merging…", "Merge PR #7": "Merge PR #7…", "Send back": "Send back…" }; // the doing-words, written out
const HERE = { page: "home", repo: "/r", path: undefined }, AWAY = { page: "track", repo: "/r", path: "/w" };
const names = Object.keys(FORMS), IDLE = { state: "idle", taps: [], toast: null, anew: false };

// The world as main.js keeps it: the taps on their way, the place, the open confirm and the toasts. Each action below calls what onSubmit and follow call, in their order.
// answered() decides for main.js and for this. main.js needs a browser, so it is not run here: tests in app.test.js hold that order and that call. Left out: the Start form, a chat's form, and the moment between Preact's draw and taps.draw().
const page = (tapsFrom = tapsOf) => { // tapsFrom: a test gives a broken one
  const w = { place: HERE, confirm: null, n: 0, on: {}, labels: { A: "Merge", B: "Merge", confirm: "Merge" }, form: Object.fromEntries(names.map((f) => [f, { ...IDLE, taps: [] }])) };
  w.taps = tapsFrom({ querySelectorAll: () => Object.values(w.on) });
  draw(w, "A"); draw(w, "B");
  return w;
};
// Preact draws a form with new nodes, or takes it off the screen; then main.js calls taps.draw().
const gone = (w, f) => { for (const b of w.on[f]?.buttons ?? []) b.isConnected = false; delete w.on[f]; };
const draw = (w, f) => { gone(w, f); w.on[f] = formOf(FORMS[f], FORMS[f].buttons.map(([label, more], i) => button(i ? label : w.labels[f], more))); w.taps.draw(); };
const press = (w, [f, i]) => {
  const form = w.on[f], by = form.buttons[i], me = w.form[f];
  if (by.disabled) return; // the browser's own rule: a button that is off submits nothing, by a click or by Enter
  const id = "tap" + ++w.n;
  me.taps.push({ id, at: w.place, own: f === "confirm" ? w.confirm : null, by: i, word: WORDS[by.firstChild.data], step: null });
  w.taps.begin(id, form, by);
  Object.assign(me, { state: "pressed", toast: null, anew: false, last: id });
};
const RESULT = {
  ran: () => ({ ok: true, toast: toastOf({ done: { text: "Merged PR #7" } }), location: "/" }),
  refused: () => ({ ok: false, toast: toastOf({ refused: "Not now" }) }),
  unknown: () => unanswered(undefined),
  asks: () => ({ ok: false, confirm: { text: "Merge PR #7?", action: "/answer", fields: {}, label: "Merge" } }),
};
const answer = (kind) => (w, f) => {
  const me = w.form[f], t = me.taps.shift(), result = RESULT[kind]();
  w.taps.end(t.id);
  const next = answered(result, { at: t.at, now: w.place, openConfirm: w.confirm, own: t.own, route: { page: w.place.page, params: { repo: w.place.repo, path: w.place.path } } });
  Object.assign(me, { state: next.confirm ? "asks" : kind === "asks" ? "refused" : kind, toast: next.toast?.title ?? null, anew: false });
  if (next.confirm) { w.confirm = { ...next.confirm, of: f }; Object.assign(w.form.confirm, IDLE, { taps: [] }); draw(w, "confirm"); }
  else if (next.closes) shut(w);
  if (next.go) come(w);
};
const leave = (w) => { w.place = AWAY; gone(w, "A"); gone(w, "B"); w.taps.draw(); }, come = (w) => { w.place = HERE; draw(w, "A"); draw(w, "B"); };
const shut = (w) => { w.form[w.confirm.of].state = "idle"; w.confirm = null; gone(w, "confirm"); w.taps.draw(); };

// What the person can see, and what the model knows of each tap.
const view = (w) => ({ here: w.place === HERE, confirm: w.confirm?.of ?? null, forms: Object.fromEntries(names.map((f) => {
  const { state, taps, toast, anew } = w.form[f];
  return [f, { state, toast, anew, label: w.labels[f], taps: taps.map(({ by, word, step }) => ({ by, word, step })),
    buttons: w.on[f]?.buttons.map((b) => ({ text: b.firstChild.data, off: b.disabled, going: b.classes.has("going"), busy: b.attrs["aria-busy"] ?? null })) ?? null }];
})) });
const pending = (v, f) => v.forms[f].taps.length > 0, shown = (v, f) => v.forms[f].buttons !== null;
const free = (v, f) => (f === "confirm" ? v.confirm !== null : v.confirm === null); // the confirm is modal: under it nothing is pressed
const drawn = (v, f) => FORMS[f].buttons.map(([label, { off = false }], i) => ({ text: i ? label : v.forms[f].label, off, going: false, busy: null })); // the form with no tap
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const others = (a, b, f) => names.filter((x) => x !== f).every((x) => same(a.forms[x], b.forms[x])); // the other forms are as they were
const to = (state) => (_, b, f) => (b.forms[f].state === state ? null : "it is " + b.forms[f].state);
const all = (...checks) => (a, b, p) => checks.map((c) => c(a, b, p)).find(Boolean) ?? null;
const onlyOf = (f, a, b) => (others(a, b, f) ? null : "it changed another form");
const settled = (kind, title) => all(to(kind), (a, b, f) => (pending(b, f) ? "the tap still runs" : !same(b.forms[f].toast, title) ? "the toast says " + b.forms[f].toast
  : b.here !== a.here ? "the place changed" : f === "confirm" ? (b.confirm === null && b.forms[a.confirm].state === "idle" ? null : "the confirm stays open") : b.confirm !== a.confirm ? "the confirm changed" : onlyOf(f, a, b)));
const late = (v) => !v.here || v.confirm !== null; // an answer that asks first can open no confirm

const ACTIONS = [
  { name: "press", params: [["A", 0], ["A", 1], ["A", 2], ["B", 0], ["confirm", 0]], can: (v, [f]) => shown(v, f) && !pending(v, f) && free(v, f), pre: (v, [f, i]) => !FORMS[f].buttons[i][1].off, apply: press,
    post: (a, b, [f, i]) => { const word = WORDS[a.forms[f].buttons[i].text]; return to("pressed")(a, b, f) ?? (b.forms[f].buttons[i].text !== word ? `the button says ${b.forms[f].buttons[i].text}, not ${word}` : onlyOf(f, a, b)); } },
  { name: "press again", params: [["A", 0], ["A", 1], ["A", 2], ["B", 0], ["confirm", 0]], can: (v, [f]) => shown(v, f) && pending(v, f) && free(v, f), pre: () => false, apply: press },
  { name: "a step of this tap", params: names, can: pending, apply: (w, f) => { const t = w.form[f].taps[0]; t.step = "Step of " + f + "…"; w.form[f].state = "step"; w.taps.step(t.id, t.step); },
    post: all(to("step"), (a, b, f) => onlyOf(f, a, b)) },
  { name: "a step of another tap", params: names, pre: () => false, apply: (w) => w.taps.step("another page's", "Step of another page…") },
  { name: "a step after the answer", params: names, can: (v, f) => !pending(v, f), pre: () => false, apply: (w, f) => w.taps.step(w.form[f].last ?? "none", "Late step…") },
  { name: "the label is drawn", params: ["A"], can: shown, apply: (w, f) => { w.labels[f] = w.labels[f] === "Merge" ? "Merge PR #7" : "Merge"; w.on[f].buttons[0].firstChild.data = w.labels[f]; w.taps.draw(); },
    post: (a, b, f) => to(a.forms[f].state)(a, b, f) ?? (b.forms[f].label === a.forms[f].label ? "the label is the old one" : onlyOf(f, a, b)) },
  { name: "the form is drawn anew", params: names, can: shown, apply: (w, f) => { w.form[f].anew = true; draw(w, f); }, post: (a, b, f) => (same({ ...a.forms[f], anew: true }, b.forms[f]) ? onlyOf(f, a, b) : "the form looks different") },
  { name: "the person leaves", params: ["A", "B"], can: (v) => v.here && !v.confirm, apply: leave, post: (a, b, f) => to(a.forms[f].state)(a, b, f) ?? (shown(b, f) ? "the form is there" : null) },
  { name: "the person comes back", params: ["A", "B"], can: (v) => !v.here, apply: come, post: (a, b, f) => to(a.forms[f].state)(a, b, f) ?? (shown(b, f) ? null : "the form is not there") },
  { name: "the answer: ran", params: names, can: pending, apply: answer("ran"), post: settled("ran", "Merged PR #7") },
  { name: "the answer: refused", params: names, can: pending, apply: answer("refused"), post: settled("refused", "That did not run") },
  { name: "the answer: unknown", params: names, can: pending, apply: answer("unknown"), post: settled("unknown", "Could not reach web Home.") },
  { name: "the answer: asks first", params: ["A", "B"], can: (v, f) => pending(v, f) && !late(v), apply: answer("asks"),
    post: all(to("asks"), (a, b, f) => (b.confirm !== f || !shown(b, "confirm") ? "no confirm is open" : b.forms[f].toast !== null ? "it has a toast" : null)) },
  { name: "the answer: asks first, too late", params: ["A", "B"], can: (v, f) => pending(v, f) && late(v), apply: answer("asks"),
    post: (a, b, f) => settled("refused", a.here ? "Another question is open." : "Not done: it asks first.")(a, b, f) },
  { name: "close", params: names, can: (v, f) => ["ran", "refused", "unknown"].includes(v.forms[f].state) || v.forms[f].state === "asks" && !pending(v, "confirm"),
    apply: (w, f) => { if (w.form[f].state === "asks") shut(w); else Object.assign(w.form[f], { state: "idle", toast: null, anew: false }); }, post: to("idle") },
];
const OUTCOME = /\b(Merged|Released|Started|Done)\b/;
const each = (holds) => (v) => names.every((f) => holds(v.forms[f], v, f));
const INVARIANTS = [
  { name: "invariant: a form has at most one tap on its way", holds: each((x) => x.taps.length <= 1 && (x.taps.length === 1) === ["pressed", "step"].includes(x.state)) },
  { name: "invariant: a form with a tap on its way has every button off", holds: each((x) => !x.taps.length || (x.buttons ?? []).every((b) => b.off)) },
  { name: "invariant: the pressed button says its doing-word or the step of its own tap, and no other button changes", holds: each((x, v, f) => !x.taps.length || !x.buttons || x.buttons.every((b, i) => { const [t] = x.taps, me = i === t.by;
    return b.text === (me ? t.step ?? t.word : drawn(v, f)[i].text) && b.going === me && b.busy === (me ? "true" : null); })) },
  { name: "invariant: a form with no tap on its way is as Home drew it", holds: each((x, v, f) => x.taps.length || !x.buttons || same(x.buttons, drawn(v, f))) }, // the postcondition of each answer: every button the tap turned off is as it was
  { name: "invariant: an outcome word is only in the toast of a tap that ran", holds: each((x) => !(x.buttons ?? []).some((b) => OUTCOME.test(b.text)) && (x.state === "ran" || !OUTCOME.test(x.toast ?? ""))) },
];
const LIVENESS = names.flatMap((f) => ["ran", "refused", "unknown"].map((kind) => ({ name: `liveness: ${f} is free again after the answer: ${kind}`, by: ["the answer: " + kind], from: (v) => pending(v, f), to: (v) => !pending(v, f) && (!shown(v, f) || same(v.forms[f].buttons, drawn(v, f))) })));

const seen = walk({ init: page, view, actions: ACTIONS, invariants: INVARIANTS, liveness: LIVENESS });
const formIn = (e) => [e.param].flat()[0];
for (const name of ["the search ends", "no step throws", ...ACTIONS.flatMap((a) => [...(a.pre ? ["precondition: " + a.name] : []), ...(a.post ? ["postcondition: " + a.name] : [])]), ...INVARIANTS.map((i) => i.name), ...LIVENESS.map((l) => l.name)]) {
  test("a tap, " + name, () => assert.deepEqual(seen.fails.find((x) => x.name === name), undefined));
}

test("a tap: the walk reaches each state of the table and no other", (t) => {
  t.diagnostic(`${seen.nodes.size} states, ${seen.edges.length} steps`);
  const reached = new Set([...seen.nodes.values()].flatMap((n) => names.map((f) => n.view.forms[f].state)));
  assert.deepEqual([...reached].sort(), [...TAP_STATES].sort());
});

test("a tap: every step of the table is walked from each of its states, and the walk makes no other step", () => {
  const listed = new Set(TAP_STEPS.flatMap(([name, from, end]) => from.map((s) => [name, s, end ?? s].join(" | "))));
  const walked = new Set(seen.edges.filter((e) => !(e.action === "press" && same(e.from, e.to))).map((e) => [e.action, e.from.forms[formIn(e)].state, e.to.forms[formIn(e)].state].join(" | "))); // a press of "Later", which is off, is no step
  assert.deepEqual([...listed].filter((s) => !walked.has(s)), [], "in the table and not walked");
  assert.deepEqual([...walked].filter((s) => !listed.has(s)), [], "walked and not in the table");
});

test("a tap: the walk sees a defect: an end() that leaves a button off", () => {
  const broken = (root) => { const taps = tapsOf(root), off = new Map(); return { ...taps, begin(id, form, by) { taps.begin(id, form, by); off.set(id, by); }, end(id) { taps.end(id); if (off.has(id)) off.get(id).disabled = true; } }; };
  const { fails } = walk({ init: () => page(broken), view, actions: ACTIONS, invariants: INVARIANTS, liveness: LIVENESS });
  assert.ok(fails.some((x) => x.name === "invariant: a form with no tap on its way is as Home drew it"));
  assert.ok(fails.some((x) => x.name.startsWith("liveness: ")));
});

{
  const w = page();
  press(w, ["A", 0]);
  w.on.A.buttons[1].disabled = true; // new data: Preact turns "Send back" off while the tap runs
  answer("refused")(w, "A");
  known("a tap: a button that Home turned off while the tap ran stays off after the answer", "issue #853", () => assert.equal(w.on.A.buttons[1].disabled, true));
}
```

3. Run `node --test home/states.test.js`: it fails, because `states.js` has no export `TAP_STEPS`.

4. Add this at the end of `home/states.js`, after an empty line:

```js
// --- Table 2: a tap's life ---
// Where the tap of one form is. ran, refused and unknown are the three answers of a POST (answered and unanswered in app/logic.js); asks is the answer that asks first (a confirm).
export const TAP_STATES = ["idle", "pressed", "step", "asks", "ran", "refused", "unknown"];
// [step, from, to, the rule], one line for each thing that can happen to a tap. to null: the tap stays where it is, and nothing the person sees of it changes but what the rule says. "a step of this tap" is the server's progress text (step in app/taps.js).
const PENDING = ["pressed", "step"], ENDED = ["ran", "refused", "unknown"], REST = ["idle", "asks", ...ENDED];
export const TAP_STEPS = [
  ["press", ["idle", ...ENDED], "pressed", "The pressed button says its doing-word, and every button of the form is off."],
  ["press again", PENDING, null, "Refused: a button that is off sends nothing."],
  ["a step of this tap", PENDING, "step", "The button says the step."],
  ["a step of another tap", TAP_STATES, null, "Nothing changes."],
  ["a step after the answer", REST, null, "Nothing changes."],
  ["the label is drawn", TAP_STATES, null, "Home drew the button's label again: the look stays, and the new label comes back at the end."],
  ["the form is drawn anew", TAP_STATES, null, "Its buttons are other nodes: the look goes to the new one."],
  ["the person leaves", TAP_STATES.filter((s) => s !== "asks"), null, "The form is not on the screen. Its tap goes on."],
  ["the person comes back", TAP_STATES.filter((s) => s !== "asks"), null, "The form is drawn again, with the look of a tap that still runs."],
  ["the answer: ran", PENDING, "ran", "The buttons are as they were, and the toast is the server's."],
  ["the answer: refused", PENDING, "refused", "The buttons are as they were, and the toast says that nothing ran."],
  ["the answer: unknown", PENDING, "unknown", "The buttons are as they were, and the toast says that it may have run."],
  ["the answer: asks first", PENDING, "asks", "The buttons are as they were, and the confirm is open."],
  ["the answer: asks first, too late", PENDING, "refused", "The person left, or another confirm is open: only a toast, and nothing ran."],
  ["close", [...ENDED, "asks"], "idle", "The toast or the confirm is closed."],
];
```

5. Run the same command: 0 fail, 119 pass and 7 todo, with the line "8560 states, 137656 steps", in about 4 seconds (the test with the broken `end` walks its own states). The seventh `todo` is issue #853.

**Verify:** `node --test home/states.test.js`

## Task 5
**Write the rule and the owner's decisions down, and plant defects by hand**

**Exists because:** an agent that changes a status rule must know that the table changes with it, the later stages need the owner's decisions of today, and a check that was never seen to fail proves nothing.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `docs/decisions/2026-12-22-home-redesign.md`. The planted defects go in a temporary copy and never in the repository.

**Interfaces:**

- Takes: `home/states.js` (`ROW_STATUS`, `MODIFIERS`, `DIFFERS`, `TAP_STATES`, `TAP_STEPS`), `home/states.test.js`, `answered` in `home/app/logic.js`, `engine/tests/test_home_rows.py` and `engine/tests/contract/states/rows.json`, all there already.
- Gives: text only. The root `AGENTS.md` names Home's tests as `home/*.test.js`, so it does not change. `GLOSSARY.md` needs no new word.

**Steps, test first:**

1. Run the Verify command below: it fails, because `home/AGENTS.md` does not name `home/states.js`.

2. Add this paragraph at the end of `home/AGENTS.md`, after an empty line:

```markdown
The UI state map is `home/states.js`: the status of each row of the engine (`ROW_STATUS`, and `MODIFIERS` for what else decides it) and the life of a tap (`TAP_STATES`, `TAP_STEPS`). The page does not load it. `states.test.js` walks each row and each step of a tap with Home's own code, and fails when a row, a state or a step is missing. `answered` in `app/logic.js` decides what happens after a POST's answer: `main.js` and the walk both call it, so a new decision goes there and not into `main.js`. A change to a status rule, a step of a tap or (later) a view rule changes the table and its walk in the same pull request. The engine's rows come from `engine/tests/contract/states/rows.json`, which `engine/tests/test_home_rows.py` holds equal to the engine: a new row of the engine changes that file first, then the table. That file covers rows only: `MODIFIERS` is kept by hand, with the engine code each entry comes from named beside it. A row that is wrong today is in `DIFFERS` with the status it has `today`, and its test is a `todo`; when you fix it, change its row and take its line out. Test: `node --test home/states.test.js`.
```

3. In `docs/decisions/2026-12-22-home-redesign.md`, directly below the numbered item that begins `7. **Look and motion.**` and above the empty line before `Followed:`, insert:

```markdown
8. **UI state map.** Home has a table of its states, like the engine's, so that the page is tested together with the engine. The tables are in `home/states.js`, and `home/states.test.js` walks them with Home's own code.
   - Table 1, a row's status: each row of the engine (state and actor) has one status in Home. The list of the engine's rows is a file that an engine test holds equal to the engine's code, so a new row fails a test on both sides. What else decides a status (a blocked run, an answer on its way, Stop) has a line of its own.
   - Table 2, a tap's life: from the press through the server's progress to the answer (ran, refused, unknown, or asks first). A small walker visits every state that a tap can reach and checks what must always hold. It calls the same function as the page for what an answer does.
   - The test fails when a row, a state or a step of a table is not walked. A place where Home is wrong today is in the output as a known difference, and the test fails the day it is fixed.
   - Table 3, where the person is (view, repository filter, grouping, List or Floor, width), comes with the new Home list.
```

4. In the same file, directly above the level-two heading "Cut and why", add a level-two heading with the words `Decided after approval (2026-12-22)`, an empty line, this text, and an empty line:

```markdown
The owner decided these for the later stages. Where the text above differs, this list wins.

- The words for a state are "Needs you" and "Working". The word "move" is not used for a state, and the Group switch reads "Repo | Status".
- The rail shows the views first: Home, Backlog, Done this week. Below them, under the heading "Repos", is the repository filter. It stays when the view changes, and the page title shows it.
- Floor is a switch on Home ("View: List | Floor") and not a page. It shows only when the window is wide enough.
- The Start work choices read Terminal, In Forge and Sandboxed. The person does not see the word "relay".
- Forge picks a repository's icon from a small set by the repository's name. A line `icon: <name>` in that repository's dev-loop file sets another one.
- Rows carry no repository icon when they are grouped by status. Answer, Review, Merge and Release each have their own icon.
- Every empty state says what is empty, why, and one next action.
- The Forge logo goes to Home.
- Yellow in the activity strip means that the run waited for the person.
```

5. Run `bash hooks/glossary.test.sh`.

6. Plant the defects. Save this script outside the repository, for example as `"$TMPDIR/plant.sh"`, and run it with `bash` from the worktree root. It works in a copy that it deletes, and takes about a minute:

```bash
d=$(mktemp -d "${TMPDIR:-/tmp}/plant.XXXXXX") && mkdir -p "$d/keep/engine/tests" && cp -R home "$d/keep/home" && cp -R engine/tests/contract "$d/keep/engine/tests/contract"
plant() { # plant <name> <file> <old text> <new text>: one defect in a fresh copy, then the names of the checks that caught it
  rm -rf "$d/now" && cp -R "$d/keep" "$d/now"
  OLD="$3" NEW="$4" node -e 'const fs = require("fs"), [f] = process.argv.slice(1), s = fs.readFileSync(f, "utf8"), { OLD, NEW } = process.env; if (s.split(OLD).length !== 2) throw Error("the text is not there once"); fs.writeFileSync(f, s.replace(OLD, () => NEW));' "$d/now/$2" || return
  caught=$(cd "$d/now" && node --test home/states.test.js home/app.test.js 2>&1 | grep '^✖' | grep -v 'failing tests' | sort -u | sed 's/ ([0-9.]*ms)//')
  echo "== $1"; echo "${caught:-NOT CAUGHT}"
}
plant "none" home/states.js 'Home'"'"'s UI state map' 'Home'"'"'s UI state map.'
plant "1. a wrong entry in the row map" home/states.js '["waiting", "human", "needs/you"]' '["waiting", "human", "flight/work"]'
plant "2. end() leaves a button off" home/app/taps.js 'for (const b of t.buttons) b.disabled = false;' 'for (const b of t.buttons.slice(1)) b.disabled = false;'
plant "3. paint() shows a step of another tap" home/app/taps.js 'const t = taps.get(id); if (!t) return null; t.text = text;' 'const t = taps.get(id) ?? [...taps.values()][0]; if (!t) return null; t.text = text;'
plant "4. a redraw does not hold the new buttons" home/app/taps.js '      hold(t);' '      t.buttons = [];'
plant "5. a doing-word that names an outcome" home/app/logic.js '["Merge", "Merging…"]' '["Merge", "Merged"]'
plant "6. an answer that never came says that it ran" home/app/logic.js 'title: status ? "That failed." : UNREACHED' 'title: "Done"'
plant "7. a table without a step" home/states.js '  ["press again", PENDING, null, "Refused: a button that is off sends nothing."],' ''
plant "8. a status rule changed in the code" home/model.js 'human" || relayWaiting(t) ? "needs"' 'human" ? "needs"'
plant "9. a tap is drawn on another row's button" home/app/taps.js 'nameOf(f) === t.name && ' ''
plant "10. main.js ends the tap only when it ran" home/app/main.js '  taps.end(tap);' '  if (result.ok) taps.end(tap);'
plant "11. main.js closes another tap's confirm" home/app/main.js 'else if (next.closes)' 'else if (state.confirm)'
plant "12. an answer closes another tap's confirm" home/app/logic.js '!!own && openConfirm === own' '!!openConfirm'
plant "13. a second confirm takes the place of the open one" home/app/logic.js 'away = gone || waits' 'away = gone'
rm -rf "$d"
```

Expected: "none" prints `NOT CAUGHT`, and each of the 13 defects is caught. The ones that must be caught, and by what:

- 1, a wrong entry in the row map: `row status: full-access waiting / human is flight/work`.
- 2, `end()` leaves a button off: `invariant: a form with no tap on its way is as Home drew it`, and the liveness checks of A and B.
- 3, `paint()` shows a step of another tap: `precondition: a step of another tap`, and `invariant: the pressed button says its doing-word or the step of its own tap, and no other button changes`.
- 9, a tap is drawn on another row's button: `invariant: a form has at most one tap on its way`, with others.
- 10, `main.js` ends the tap only when it ran: `main.js gives each POST a tap id…`.
- 11, `main.js` closes another tap's confirm: `main.js does what answered says, and decides nothing itself`.
- 12 and 13, the same two rules broken in `logic.js`: `answered: what main.js does with a POST's answer…`, and postconditions of the walk.

Defect 2 is also a test that stays: `a tap: the walk sees a defect: an end() that leaves a button off`.

When a defect prints `NOT CAUGHT`, stop and report it: the check is wrong, not the defect. Do not weaken a check.

7. Put in your task report, for the pull request's body, under the words "Planted defects", one line for each defect with the check that caught it. `git status --short` shows no changed file from this task other than `home/AGENTS.md` and `docs/decisions/2026-12-22-home-redesign.md`.

**Verify:** `grep -q 'home/states.js' home/AGENTS.md && grep -q 'UI state map' docs/decisions/2026-12-22-home-redesign.md && grep -q 'Decided after approval (2026-12-22)' docs/decisions/2026-12-22-home-redesign.md && bash hooks/glossary.test.sh && node --test home/states.test.js`

## Not in this plan

- Table 3, where the person is. It comes with the new Home list.
- A fix of any known difference. Each needs the owner's word on what the row should say.
- A tool that plants defects by itself.

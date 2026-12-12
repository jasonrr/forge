// Home answer walk: does Home put a run where the engine says?
//
// The engine gives one answer for each run it knows: `actor` and `why` in `muster status --json`
// (docs/decisions/2026-12-08-one-answer-who-must-act.md). This walk gives Home each run and reads where Home puts it.
// Each case goes through the real code: the status JSON through musterEntry (model.js), the PR lists through
// createLoader's loaded repositories, then tracks, homeGroups and homeRow. Design: docs/decisions/2026-12-11-home-shows-the-engine-answer.md.
// No network: the adapter is a fake, and a GitHub lookup that fails is an exec that throws (it changes nothing).
//
// Each case asserts:
// - actor human: the run's row is under Needs you;
// - any other actor (null included): the run's row is not under Needs you (a run Home hides is not under Needs you);
// - actor human: the row's title and words do not say "no question open" or "nothing to decide";
// - a case's own check, when it has one.
//
// The fixtures under engine/tests/contract/status/ give 7 runs; the cases by hand add 13.
//
// Table 1: cases
//
// | case                                                                 | result  | issue |
// |----------------------------------------------------------------------|---------|-------|
// | files.json t_ad4cb79d: asking, a question waits for you              | agrees  | -     |
// | files.json t_c0b1c2d3: working, a small job                          | agrees  | -     |
// | files.json t_f0a1b2c3: Full access, waiting for your message         | agrees  | -     |
// | hermes.json t_220: working, no run state                             | agrees  | -     |
// | release.json t_rel1: held release, open request, no run state        | Home's own rule | - |
// | release.json t_rel2: deploying, no run state                         | agrees  | -     |
// | release.json t_rel3: live, no run state (Home draws no row)          | agrees  | -     |
// | finished, nobody acts, its pull request open and not a draft         | agrees  | -     |
// | finished, the coordinator reviews, its pull request open             | agrees  | #427  |
// | between two sessions, an open request on the run card                | agrees  | #425  |
// | merged, a held release waits for your decision                       | agrees  | #430  |
// | mode yolo, the run's own agent answers its open question             | agrees  | #426  |
// | merged, no cached GitHub answer, the PR list still says open         | agrees  | #428  |
// | merged, the GitHub lookup fails after a cached answer of open        | agrees  | -     |
// | merged run, its worktree's PR list still open: the track is merged   | agrees  | #416  |
// | merged run, gh fails, no worktree: Done from the engine              | agrees  | #415  |
// | merged run, its bot pull request in no list: one row, on the worktree | agrees  | -     |
// | a new worktree on a reused branch name: the old merged run does not claim it | agrees | #504 |
// | an old-builder run, its bot pull request merged, no worktree: not under In progress | agrees | #501 |
// | working, the engine reports a failure on its card: a row under Needs you | agrees | -  |
//
// Table 2 (line numbers as on main before this change, commit 72c324a): each place in model.js and load.js that decided a group or a merged state for an engine run from the
// pull request, the terminal or a cache. "Deleted for a covered run" means: Home takes the engine's actor, words and
// run_state for a run with a run state, and keeps its own rule only for a track with no run state.
//
// | file:line         | what it reads                                                                   | result |
// |-------------------|---------------------------------------------------------------------------------|--------|
// | model.js:85       | over(): the progress key "finished" and actor; takes the run off its track      | deleted for a covered run (now only for a run nobody acts on with no pull request on the track): since PR #491 states.outside() moves a run whose pull request merged to merged |
// | model.js:368      | tracks(): the run's pr against the track's pull request link                    | kept: it tells an older run on a reused branch name from this track (#418) |
// | model.js:364,374  | tracks(): the open, else the merged, pull request of the branch; sets merged    | kept: the row takes its title and link from it, and a track with no record needs it |
// | model.js:116-123  | group() after the covered line                                                  | kept: a track with no record keeps them |
// | model.js:484,488  | homeGroups(): mergedPrs hide rule                                               | deleted for a covered run (now only for a run with no run state): since PR #491 states.outside() moves a run whose pull request merged to merged |
// | model.js:554      | homeRow() Done lane: the word "merged" from the pull request state              | deleted for a covered run: since PR #491 states.outside() moves a run whose pull request merged to merged |
// | model.js:140      | chip(): "merged" from the track's pull request before run state                 | deleted for a covered run: since PR #491 states.outside() moves a run whose pull request merged to merged |
// | load.js:121-131   | runMerged(): gh pr view of each run's pull request                              | deleted for a covered run: since PR #491 states.outside() moves a run whose pull request merged to merged |
// | load.js:135-140   | prsWithRuns(): the cached MERGED answer replaces the copy in the PR list        | deleted for a covered run: since PR #491 states.outside() moves a run whose pull request merged to merged |
//
// rules deleted for a covered run: 6 of 9
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createLoader, emptyData, MUSTER } from "./load.js";
import { musterEntry, homeRow, nextStep } from "./model.js";

const fixture = (name) => readFileSync(new URL(`../../../engine/tests/contract/status/${name}`, import.meta.url), "utf8");
const NWO = "o/r", ROOT = "/r", T = 1796030000; // a time in seconds; the words of a run do not depend on it
const pr = (n, over = {}) => ({ number: n, title: `Change ${n}`, body: "", url: `https://github.com/${NWO}/pull/${n}`, isDraft: false, state: "OPEN", headRefName: over.headRefName, mergedAt: null, updatedAt: "2026-12-09T10:00:00Z", author: { login: "muster-bot" }, ...over });
const ask = (card, release = null) => ({ id: `${card}`.padEnd(16, "0").slice(0, 16), kind: "question", run_card: card, questions: [{ text: "Go on?", multi: false, options: [] }], choices: [["Yes", "No"]], ...(release ? { release } : {}) });
const run = (over) => ({ card: "t_x", repo: NWO, clone: ROOT, base: "main", locked_in: true, kind: "sandboxed", tasks: null, step: null, role: null, release: null, reply: false, updated_at: T, ...over });

// Home's places for one case: the run's lane (or "hidden") and the row it draws there. world: { status, card, branch,
// worktree, prs, ghFails }. status goes through musterEntry as MUSTER_SCRIPT's stdout would bring it.
async function place({ status, card, branch, worktree = false, prs = [], ghFails = false }) {
  const store = new Map();
  const A = { exec: async () => { if (ghFails) throw new Error("gh could not reach GitHub"); return { code: 1, stdout: "", stderr: "" }; },
    cache: { get: (k) => store.get(k), set: (k, v) => (v === null ? store.delete(k) : store.set(k, v)) }, home: () => "/home/u", agents: () => [] };
  store.set(MUSTER, { ...musterEntry(`@@files 0\n${JSON.stringify(status)}\n`), at: Date.now() });
  const L = createLoader(A);
  const worktrees = [{ path: ROOT, branch: "main", main: true }, ...(worktree ? [{ path: `${ROOT}/wt/${branch.split("/").pop()}`, branch, main: false }] : [])];
  L.repos = [{ root: ROOT, on: null, error: null, data: { ...emptyData(), worktrees, prs, nwo: NWO } }];
  L.found = { assigned: [], paused: [], merged: [] };
  const all = [];
  for (const g of L.homeModel()) for (const it of g.items) {
    all.push({ lane: g.key, item: it, row: homeRow(g.key, it, Date.now()) });
    if (it.run?.card === card || (worktree && it.branch === branch && it.path)) return { lane: g.key, row: homeRow(g.key, it, Date.now()), item: it, all };
  }
  return { lane: "hidden", row: null, item: null, all };
}

const FIXTURES = [["files.json", "t_ad4cb79d"], ["files.json", "t_c0b1c2d3"], ["files.json", "t_f0a1b2c3"], ["hermes.json", "t_220"],
  ["release.json", "t_rel1"],
  ["release.json", "t_rel2"], ["release.json", "t_rel3"]];
const CASES = FIXTURES.map(([file, card]) => {
  const status = JSON.parse(fixture(file)), r = status.runs.find((x) => x.card === card);
  return { name: `${file} ${card}: ${r.state}`, world: { status, card, branch: r.branch }, actor: r.actor, ownRule: card === "t_rel1" }; // t_rel1: an open release request and no run state, so Home's own rule puts it under Needs you
});

const hand = (name, r, { requests = [], problems = [], ...world } = {}, check) => CASES.push({ name, check, actor: r.actor,
  world: { status: { api: 3, backend: "files", runs: [run(r)], requests, reviews: [], blocked: [], problems }, card: r.card, branch: r.branch, ...world } });

hand("finished, nobody acts, its pull request open and not a draft",
  { card: "t_h1", branch: "feat/left-open", state: "finished:open", text: "PR #56 open · nothing to decide", run_state: "finished", actor: null, why: "finished, nothing to decide", pr: pr(56).url },
  { worktree: true, prs: [pr(56, { headRefName: "feat/left-open" })] });
hand("finished, the coordinator reviews, its pull request open (#427)",
  { card: "t_h2", branch: "feat/in-review", state: "finished:review:1", text: "🔍 Bean is reviewing PR #57 · nothing to decide yet", run_state: "finished", actor: "coordinator", why: "the coordinator is reviewing the pull request", pr: pr(57).url },
  { worktree: true, prs: [pr(57, { headRefName: "feat/in-review" })] });
hand("between two sessions, an open request on the run card (#425)",
  { card: "t_h3", branch: "feat/between", state: "working:1:1796029000", text: "🟡 Your decision: question · since 14:00", run_state: "working", actor: "human", why: "a request waits for you", pr: pr(58).url, step: "plan" },
  { worktree: true, prs: [pr(58, { headRefName: "feat/between", isDraft: true })], requests: [ask("t_h3")] });
hand("merged, a held release waits for your decision (#430)",
  { card: "t_h4", branch: "feat/held", state: "merged:1:1796029000", text: "🟡 Your decision: question · since 14:00", run_state: "merged", actor: "human", why: "merged: the release is your decision", pr: pr(59).url,
    release: { branch: "production", sha: "c59", state: "held", deploy: null, live_at: null } },
  { worktree: true,
    requests: [ask("t_h4", { ask: "waiting", repo: NWO, branch: "production", sha: "c59", changes: [{ number: 59, title: "Change 59", sha: "c59" }] })] });
hand("mode yolo, the run's own agent answers its open question (#426)",
  { card: "t_h5", branch: "feat/yolo", state: "asking:agent", text: "The run's own agent is answering a question", run_state: "asking", actor: "agent", why: "the run's own agent is answering a question", pr: pr(60).url },
  { worktree: true, prs: [pr(60, { headRefName: "feat/yolo" })], requests: [ask("t_h5")] });
hand("merged, no cached GitHub answer, the PR list still says open (#428)",
  { card: "t_h6", branch: "feat/merged-unseen", state: "merged:done", text: "✅ PR #61 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(61).url },
  { worktree: true, prs: [pr(61, { headRefName: "feat/merged-unseen" })], ghFails: true });
hand("merged, the GitHub lookup fails after a cached answer of open",
  { card: "t_h7", branch: "feat/lookup-failed", state: "merged:1:1796029000", text: "🟡 Your decision: question · since 14:00", run_state: "merged", actor: "human", why: "merged: the release is your decision", pr: pr(62).url },
  { worktree: true, ghFails: true,
    requests: [ask("t_h7", { ask: "waiting", repo: NWO, branch: "production", sha: "c62", changes: [{ number: 62, title: "Change 62", sha: "c62" }] })] });

hand("merged run, its worktree's PR list still open: the track is merged (#416)",
  { card: "t_h8", branch: "feat/merged-open-list", state: "merged:done", text: "✅ PR #63 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(63).url },
  { worktree: true, prs: [pr(63, { headRefName: "feat/merged-open-list" })] },
  ({ item }) => assert.equal(item.merged, true));
hand("merged run, gh fails, no worktree: Done from the engine (#415)",
  { card: "t_h9", branch: "muster/64", state: "merged:done", text: "✅ PR #64 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(64).url, title: "Change 64", updated_at: Math.floor(Date.now() / 1000) },
  { ghFails: true },
  ({ lane, item }) => { assert.equal(lane, "done"); assert.equal(item.pr.url, pr(64).url); });
hand("merged run, its bot pull request in no list: one row, on the worktree",
  { card: "t_h10", branch: "feat/bot-pr", state: "merged:done", text: "✅ PR #65 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(65).url },
  { worktree: true, prs: [] },
  ({ lane, item }) => { assert.equal(lane, "done"); assert.ok(item.path); assert.equal(item.merged, true); });

hand("a new worktree on a reused branch name: the old merged run does not claim it (#504)",
  { card: "t_h12", branch: "feat/reused", state: "merged:done", text: "✅ PR #67 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(67).url, worktree_own: false },
  { worktree: true, prs: [pr(67, { headRefName: "feat/reused", state: "MERGED", mergedAt: "2026-12-09T10:00:00Z" })] },
  ({ all }) => {
    const tree = all.filter((x) => x.item.path && x.item.branch === "feat/reused"); // the new worktree's row
    assert.equal(tree.length, 1); assert.notEqual(tree[0].lane, "done");
    assert.equal(tree[0].item.run, null); assert.equal(tree[0].item.pr, null); assert.equal(tree[0].item.merged, false);
    assert.notEqual(nextStep(tree[0].item).kind, "remove");
  });

hand("an old-builder run, its bot pull request merged, no worktree: not under In progress (#501)",
  { card: "t_h13", branch: "muster/70", state: "finished", text: "✅ Finished · PR #70 merged", run_state: null, actor: null, why: null, pr: pr(70).url, title: "Change 70", locked_in: false, updated_at: Math.floor(Date.now() / 1000) },
  { prs: [] },
  ({ lane, all }) => {
    assert.equal(lane, "hidden"); // Home's own rule for a run with no run state: a settled run with no request draws no row of its own
    assert.ok(!all.some((x) => x.lane === "flight" && x.item.run?.card === "t_h13"));
  });

hand("working, the engine reports a failure on its card: one row under Needs you",
  { card: "t_h11", branch: "feat/problem", state: "working:1:1796029000", text: "working", run_state: "working", actor: "engine", why: "the engine works on it", pr: pr(66).url, title: "Change 66" },
  { worktree: true, prs: [pr(66, { headRefName: "feat/problem" })],
    problems: [{ card: "t_h11", kind: "failing", text: "gh tick keeps failing: HTTP 502; check `gh auth status` and GitHub; muster tries again each hour", at: 1796029000 }] },
  ({ all }) => {
    const rows = all.filter((x) => x.item.problem);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].lane, "needs");
    assert.equal(rows[0].row.title, "Change 66");
    assert.ok(rows[0].row.meta.includes("gh tick keeps failing: HTTP 502; check `gh auth status` and GitHub; muster tries again each hour"));
  });

test("the walk holds at most 20 cases", () => assert.ok(CASES.length <= 20, String(CASES.length)));

for (const c of CASES) {
  test(`engine answer: ${c.name}`, async () => {
    const { lane, row, item, all } = await place(c.world);
    if (c.actor === "human") {
      assert.equal(lane, "needs", `actor human, Home lane ${lane}`);
      const words = `${row.title} · ${row.meta}`;
      assert.doesNotMatch(words, /no question open|nothing to decide/, words);
    } else if (!c.ownRule) { // no run state: Home's own rule, by design docs/decisions/2026-12-11-home-shows-the-engine-answer.md
      assert.notEqual(lane, "needs", `actor ${c.actor}, Home lane needs: ${row?.meta}`);
    }
    c.check?.({ lane, item, all });
  });
}

// Home answer walk: does Home put a run where the engine says?
//
// The engine gives one answer for each run it knows: `actor` and `why` in `muster status --json`
// (docs/decisions/2026-12-08-one-answer-who-must-act.md). This walk gives Home each run and reads where Home puts it.
// Each case goes through the real code: the status JSON through musterEntry (model.js), the PR lists and the run's
// cached GitHub answer through createLoader's prsWithRuns and runMerged (load.js), then tracks, homeGroups and homeRow.
// No network: the adapter is a fake, and a GitHub lookup that fails is an exec that throws.
//
// Each case asserts:
// - actor human: the run's row is under Needs you;
// - any other actor (null included): the run's row is not under Needs you (a run Home hides is not under Needs you);
// - actor human: the row's title and words do not say "no question open" or "nothing to decide".
//
// A case that fails is a todo with its issue, or "new: <one sentence>". The issue bodies could not be read here
// (no network): a case names an issue only where the repository quotes that issue's words (docs/decisions/*.md,
// docs/learnings.md, model.test.js). #415, #416 and #441 are quoted nowhere in the repository, so no case names them.
// The fixtures under engine/tests/contract/status/ give 7 runs; the brief's cases add 7 by hand.
//
// Table 1: cases
//
// | case                                                                 | result  | issue |
// |----------------------------------------------------------------------|---------|-------|
// | files.json t_ad4cb79d: asking, a question waits for you              | agrees  | -     |
// | files.json t_c0b1c2d3: launched, no run state (old builder)          | agrees  | -     |
// | files.json t_f0a1b2c3: Full access, waiting for your message         | agrees  | -     |
// | hermes.json t_220: working, no run state                             | agrees  | -     |
// | release.json t_rel1: held release, open request, no run state        | differs | new   |
// | release.json t_rel2: deploying, no run state                         | agrees  | -     |
// | release.json t_rel3: live, no run state (Home draws no row)          | agrees  | -     |
// | finished, nobody acts, its pull request open and not a draft         | differs | new   |
// | finished, the coordinator reviews, its pull request open             | agrees  | #427  |
// | between two sessions, an open request on the run card                | agrees  | #425  |
// | merged, a held release waits for your decision                       | agrees  | #430  |
// | mode yolo, the run's own agent answers its open question             | agrees  | #426  |
// | merged, no cached GitHub answer, the PR list still says open         | agrees  | #428  |
// | merged, the GitHub lookup fails after a cached answer of open        | agrees  | -     |
//
// Table 2: each place in model.js and load.js that decides a group or a merged state for an engine run from the
// pull request, the terminal or a cache. "Removable" means: delete it if Home uses the engine's actor for each
// run that has a run state, and keep Home's own rules only for a track with no engine record.
//
// | file:line         | what it reads                                                                   | removable if Home uses actor |
// |-------------------|---------------------------------------------------------------------------------|------------------------------|
// | model.js:85       | over(): the progress key "finished" and actor; it takes the run off its track,   | yes: with the run kept, group() reads actor null and gives Done; the case "finished, nobody acts" fails only because of this rule |
// |                   | so the pull request rules of model.js:120 decide                                 |                              |
// | model.js:368      | tracks(): the run's pr against the track's pull request link; a difference takes | no: it tells an older run on a reused branch name from this track, and actor does not say which track a run is (a renamed repository changes the link too, #418) |
// |                   | the run off its track                                                           |                              |
// | model.js:364,374  | tracks(): the open, else the merged, pull request of the branch; sets merged     | no: the row takes its title and link from it, and a track with no engine record needs it |
// | model.js:116-123  | group() after the covered line: terminal status, open requests, pull request     | no: group() skips these lines already for a run with a run state (model.js:115); a track with no record keeps them |
// |                   | open and not a draft, merged, the progress key                                  |                              |
// | model.js:484,488  | homeGroups(): a run whose pull request is in the merged lists (the @me search    | yes: a run with a run state is hidden already by runLive (actor null or cleanup); this rule can also hide a run with actor human and an open request that is not a release |
// |                   | and runMerged's rows) and that has no release request is not drawn               |                              |
// | model.js:554      | homeRow() Done lane: the word "merged" when the pull request state is MERGED,    | yes: the engine's why says "merged" (merged, cleanup) and "live" (live, cleanup) itself |
// |                   | else the engine's why                                                           |                              |
// | model.js:140      | chip(): the chip says "merged" from the track's pull request before run state    | yes: the run states merged, releasing, live, not-live and not-released say it |
// | load.js:121-131   | runMerged(): gh pr view of each run's pull request, kept 30 days once MERGED;     | no: the engine's table has no row for a pull request merged by hand (finished, nobody acts: engine/tests/test_github_walk.py, #413), so this is the one reader that sees it |
// |                   | its MERGED answers become the Done rows of runs                                 |                              |
// | load.js:135-140   | prsWithRuns(): the cached MERGED answer replaces the copy in the PR list, so a   | no: the same reason as runMerged, and a track with no engine record reads it too |
// |                   | worktree still on the run's branch reads as merged                              |                              |
//
// rules removable: 4 of 9
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createLoader, emptyData, MUSTER } from "./load.js";
import { musterEntry, homeRow } from "./model.js";

const fixture = (name) => readFileSync(new URL(`../../../engine/tests/contract/status/${name}`, import.meta.url), "utf8");
const NWO = "o/r", ROOT = "/r", T = 1796030000; // a time in seconds; the words of a run do not depend on it
const pr = (n, over = {}) => ({ number: n, title: `Change ${n}`, body: "", url: `https://github.com/${NWO}/pull/${n}`, isDraft: false, state: "OPEN", headRefName: over.headRefName, mergedAt: null, updatedAt: "2026-12-09T10:00:00Z", author: { login: "muster-bot" }, ...over });
const ask = (card, release = null) => ({ id: `${card}`.padEnd(16, "0").slice(0, 16), kind: "question", run_card: card, questions: [{ text: "Go on?", multi: false, options: [] }], choices: [["Yes", "No"]], ...(release ? { release } : {}) });
const run = (over) => ({ card: "t_x", repo: NWO, clone: ROOT, base: "main", locked_in: true, kind: "sandboxed", tasks: null, step: null, role: null, release: null, reply: false, updated_at: T, ...over });

// Home's places for one case: the run's lane (or "hidden") and the row it draws there. world: { status, card, branch,
// worktree, prs, runPr, ghFails }. status goes through musterEntry as MUSTER_SCRIPT's stdout would bring it.
async function place({ status, card, branch, worktree = false, prs = [], runPr = null, ghFails = false }) {
  const store = new Map();
  const A = { exec: async () => { if (ghFails) throw new Error("gh could not reach GitHub"); return { code: 1, stdout: "", stderr: "" }; },
    cache: { get: (k) => store.get(k), set: (k, v) => (v === null ? store.delete(k) : store.set(k, v)) }, home: () => "/home/u", agents: () => [] };
  store.set(MUSTER, { ...musterEntry(`@@files 0\n${JSON.stringify(status)}\n`), at: Date.now() });
  if (runPr) store.set(`forge.gh.run-pr:${runPr.url}`, { at: 0, since: 0, data: runPr }); // an old answer: the next read asks GitHub again
  const L = createLoader(A);
  const worktrees = [{ path: ROOT, branch: "main", main: true }, ...(worktree ? [{ path: `${ROOT}/wt/${branch.split("/").pop()}`, branch, main: false }] : [])];
  L.repos = [{ root: ROOT, on: null, error: null, data: { ...emptyData(), worktrees, prs, nwo: NWO } }];
  const { rows } = await L.runMerged(); // the refresh's own step: each run's pull request, asked by its link
  L.found = { assigned: [], paused: [], merged: rows };
  for (const g of L.homeModel()) for (const it of g.items) {
    if (it.run?.card === card || (worktree && it.branch === branch && it.path)) return { lane: g.key, row: homeRow(g.key, it, Date.now()) };
  }
  return { lane: "hidden", row: null };
}

const FIXTURES = [["files.json", "t_ad4cb79d"], ["files.json", "t_c0b1c2d3"], ["files.json", "t_f0a1b2c3"], ["hermes.json", "t_220"],
  ["release.json", "t_rel1", "new: the fixture run has no run state, so the engine gives actor null, and Home's own rules put its open release request under Needs you"],
  ["release.json", "t_rel2"], ["release.json", "t_rel3"]];
const CASES = FIXTURES.map(([file, card, todo]) => {
  const status = JSON.parse(fixture(file)), r = status.runs.find((x) => x.card === card);
  return { name: `${file} ${card}: ${r.state}`, todo, world: { status, card, branch: r.branch }, actor: r.actor };
});

const hand = (name, todo, r, { requests = [], ...world } = {}) => CASES.push({ name, todo, actor: r.actor,
  world: { status: { api: 3, backend: "files", runs: [run(r)], requests, reviews: [], blocked: [] }, card: r.card, branch: r.branch, ...world } });

hand("finished, nobody acts, its pull request open and not a draft",
  "new: over() takes a finished run with actor null off its track, so the open pull request puts it under Needs you",
  { card: "t_h1", branch: "feat/left-open", state: "finished:open", text: "PR #56 open · nothing to decide", run_state: "finished", actor: null, why: "finished, nothing to decide", pr: pr(56).url },
  { worktree: true, prs: [pr(56, { headRefName: "feat/left-open" })] });
hand("finished, the coordinator reviews, its pull request open (#427)", undefined,
  { card: "t_h2", branch: "feat/in-review", state: "finished:review:1", text: "🔍 Bean is reviewing PR #57 · nothing to decide yet", run_state: "finished", actor: "coordinator", why: "the coordinator is reviewing the pull request", pr: pr(57).url },
  { worktree: true, prs: [pr(57, { headRefName: "feat/in-review" })] });
hand("between two sessions, an open request on the run card (#425)", undefined,
  { card: "t_h3", branch: "feat/between", state: "working:1:1796029000", text: "🟡 Your decision: question · since 14:00", run_state: "working", actor: "human", why: "a request waits for you", pr: pr(58).url, step: "plan" },
  { worktree: true, prs: [pr(58, { headRefName: "feat/between", isDraft: true })], requests: [ask("t_h3")] });
hand("merged, a held release waits for your decision (#430)", undefined,
  { card: "t_h4", branch: "feat/held", state: "merged:1:1796029000", text: "🟡 Your decision: question · since 14:00", run_state: "merged", actor: "human", why: "merged: the release is your decision", pr: pr(59).url,
    release: { branch: "production", sha: "c59", state: "held", deploy: null, live_at: null } },
  { worktree: true, runPr: { url: pr(59).url, number: 59, title: "Change 59", state: "MERGED", mergedAt: "2026-12-09T11:00:00Z", headRefName: "feat/held" },
    requests: [ask("t_h4", { ask: "waiting", repo: NWO, branch: "production", sha: "c59", changes: [{ number: 59, title: "Change 59", sha: "c59" }] })] });
hand("mode yolo, the run's own agent answers its open question (#426)", undefined,
  { card: "t_h5", branch: "feat/yolo", state: "asking:agent", text: "The run's own agent is answering a question", run_state: "asking", actor: "agent", why: "the run's own agent is answering a question", pr: pr(60).url },
  { worktree: true, prs: [pr(60, { headRefName: "feat/yolo" })], requests: [ask("t_h5")] });
hand("merged, no cached GitHub answer, the PR list still says open (#428)", undefined,
  { card: "t_h6", branch: "feat/merged-unseen", state: "merged:done", text: "✅ PR #61 merged", run_state: "merged", actor: "cleanup", why: "merged", pr: pr(61).url },
  { worktree: true, prs: [pr(61, { headRefName: "feat/merged-unseen" })], ghFails: true });
hand("merged, the GitHub lookup fails after a cached answer of open", undefined,
  { card: "t_h7", branch: "feat/lookup-failed", state: "merged:1:1796029000", text: "🟡 Your decision: question · since 14:00", run_state: "merged", actor: "human", why: "merged: the release is your decision", pr: pr(62).url },
  { worktree: true, runPr: { url: pr(62).url, number: 62, title: "Change 62", state: "OPEN", mergedAt: null, headRefName: "feat/lookup-failed" }, ghFails: true,
    requests: [ask("t_h7", { ask: "waiting", repo: NWO, branch: "production", sha: "c62", changes: [{ number: 62, title: "Change 62", sha: "c62" }] })] });

test("the walk holds at most 14 cases", () => assert.ok(CASES.length <= 14, String(CASES.length)));

for (const c of CASES) {
  test(`engine answer: ${c.name}`, c.todo ? { todo: c.todo } : {}, async () => {
    const { lane, row } = await place(c.world);
    if (c.actor === "human") {
      assert.equal(lane, "needs", `actor human, Home lane ${lane}`);
      const words = `${row.title} · ${row.meta}`;
      assert.doesNotMatch(words, /no question open|nothing to decide/, words);
    } else {
      assert.notEqual(lane, "needs", `actor ${c.actor}, Home lane needs: ${row?.meta}`);
    }
  });
}

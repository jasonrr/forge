import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, mkdtempSync, mkdirSync, writeFileSync, realpathSync, rmSync, symlinkSync, renameSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { ICONS } from "./app/icons.js";
import { REPO_SCRIPT, parseRepo, slimIssue, repoFor, spaceFor, canStartRun, MODES, buildWith, modeOf, neverAsks, wayOf, modeFor, sandboxedLine, startArgs, runArgv, draftBranch, startWay, REFUSED } from "./model.js";
import { rowAction, termControls, TERM_OFF } from "./model.js";
import { mockListArgs } from "./load.js";
import { NO_ANSWER, samePr, runPr, parseWorktrees, progress, linked, slugify, kind, labelNames, withLabels, labelCounts, planTasks, tracks, agentsOn, takenIssues, openMarks, isAgentIssue, issueFrom, lead, branchFor, pausedBranch, nextLabel, chip, DONE_WINDOW_MS, slimPr, closed, designArgs, trackFor, homeGroups, drafts, cacheLife, newest, QUIET_CAP, age, humanize, homeRow, backlogRow, taskFor, pickAgent, launchArgv, runs, musterEntry, musterView, musterErrors, kindFor, musterCmd, archivable, retryable, retryArgv, RETRY, MUSTER_SCRIPT, runFor, runLive, ownsTree, runLine, answerArgv, answeredLine, approveArgv, replyArgv, interruptArgv, isMerge, releaseWord, confirmOf, notNow, checksOf, toneOf, statusOf, phaseAt, trackFacts, REPO_ICONS, repoIcon, trackState, toastOf, EMPTY, backlogCells, BACKLOG_FILTERS, backlogPass, tabStep, handoffParts } from "./model.js";

const WT = "worktree /r\nHEAD aaa\nbranch refs/heads/main\n\nworktree /r/.claude/worktrees/ring\nHEAD bbb\nbranch refs/heads/feat/ring\n\nworktree /h/.herdr/worktrees/r/fix-login\nHEAD ccc\ndetached\n\nworktree /gone\nHEAD ddd\nbranch refs/heads/feat/gone\nprunable gitdir file points to non-existent location\n";

test("parseWorktrees: first is main, detached has no branch, prunable is dropped", () => {
  const w = parseWorktrees(WT);
  assert.deepEqual(w, [
    { path: "/r", branch: "main", main: true },
    { path: "/r/.claude/worktrees/ring", branch: "feat/ring", main: false },
    { path: "/h/.herdr/worktrees/r/fix-login", branch: null, main: false },
  ]);
});

test("progress counts PR checklist boxes", () => {
  assert.deepEqual(progress("Plan: x\n\n- [x] T1 — a\n- [ ] T2 — b\n- [x] T3 — c\n\nAfter merge:\n- [ ] run the installer\n"), { done: 2, total: 3 });
  assert.deepEqual(progress(null), { done: 0, total: 0 });
});

test("linked finds #n references once each, not inside words", () => {
  assert.deepEqual(linked("Fixes #12 and #7, see #12. abc#9 (#30)"), [12, 7, 30]);
});

test("slugify", () => {
  assert.equal(slugify("Ring: which bus carries beats?"), "ring-which-bus-carries-beats");
  assert.equal(slugify("  A  very long title that keeps going and going past forty chars "), "a-very-long-title-that-keeps-going-and-g");
});

test("kind from labels only", () => {
  assert.equal(kind({ labels: [{ name: "bug" }] }), "bug");
  assert.equal(kind({ labels: [{ name: "enhancement" }] }), "feature");
  assert.equal(kind({ labels: [{ name: "feature" }] }), "feature");
  assert.equal(kind({ labels: [{ name: "question" }] }), "question");
  assert.equal(kind({ labels: [{ name: "wontfix" }] }), null);
  assert.equal(kind({ labels: [] }), null);
});

test("planTasks joins plan headings with PR ticks", () => {
  const plan = "# Plan\n\n## Task 1\n**First**\n\n- x\n\n## Task 2\n**Second**\n";
  const body = "Plan: p\n\n- [x] T1 — First (u#task-1)\n- [ ] T2 — Second (u#task-2)\n";
  assert.deepEqual(planTasks(plan, body), [{ n: 1, title: "First", done: true }, { n: 2, title: "Second", done: false }]);
  assert.deepEqual(planTasks(plan, null), [{ n: 1, title: "First", done: false }, { n: 2, title: "Second", done: false }]);
});

function input(over = {}) {
  return {
    worktrees: parseWorktrees(WT),
    docs: { "/r/.claude/worktrees/ring": { design: "docs/decisions/2026-11-01-ring.md", plan: "docs/plans/2026-11-01-ring.md", designText: "Problem from issue #51.\nUnrelated to #12, colour #123456." } },
    prs: [{ number: 55, title: "Ring", body: "Plan: docs/plans/2026-11-01-ring.md\n\n- [x] T1 — a\n- [ ] T2 — b\n\nCloses #38", url: "u", isDraft: true, state: "OPEN", headRefName: "feat/ring", mergedAt: null }],
    agents: [],
    ages: { "/r/.claude/worktrees/ring": 1000 },
    now: Date.parse("2026-11-02T12:00:00Z"),
    ...over,
  };
}

test("tracks: one per non-main worktree; stage, group, issues, progress", () => {
  const ts = tracks(input());
  assert.equal(ts.length, 2);
  const t = ts.find((x) => x.branch === "feat/ring");
  assert.equal(t.branch, "feat/ring");
  assert.equal(t.slug, "ring");
  assert.equal(t.pr.number, 55);
  assert.equal(nextLabel(t), "Resume"); assert.equal(t.merged, false); assert.equal(t.ahead, null); // no count given: unknown, not 0 (#19)
  assert.equal(t.group, "hold");
  assert.deepEqual(t.issues, [38, 51]);
  assert.deepEqual(t.progress, { done: 1, total: 2 });
  assert.equal(t.at, 1000);
});

test("a detached worktree is still a track, named by its folder, with no PR", () => {
  const d = tracks(input()).find((x) => x.path === "/h/.herdr/worktrees/r/fix-login");
  assert.equal(d.slug, "fix-login"); assert.equal(d.branch, "(detached)"); assert.equal(d.pr, null);
  const blocked = tracks(input({ agents: [{ address: "t9", status: "blocked", cwd: "/h/.herdr/worktrees/r/fix-login" }] })).find((x) => x.slug === "fix-login");
  assert.equal(blocked.group, "needs");
});

test("tracks tolerates missing prs and agents", () => {
  assert.equal(tracks({ worktrees: parseWorktrees(WT), docs: {} }).length, 2);
});

test("tracks: a terminal's forge.track label wins over its folder, when it names a linked worktree", () => {
  const worktrees = [{ path: "/r", branch: "main", main: true }, { path: "/r/.claude/worktrees/a", branch: "feat/a", main: false }];
  const moved = { address: "t1", status: "working", key: "claude", cwd: "/r", track: "/r/.claude/worktrees/a" };
  const stale = { address: "t2", status: "idle", key: "claude", cwd: "/r", track: "/r/.claude/worktrees/gone" };
  const mainLabel = { address: "t3", status: "idle", key: "claude", cwd: "/r/.claude/worktrees/a", track: "/r" };
  const plain = { address: "t4", status: "idle", key: "claude", cwd: "/r/.claude/worktrees/a/src" };
  const [t] = tracks({ worktrees, agents: [moved, stale, mainLabel, plain] });
  assert.deepEqual(t.agents.map((a) => a.address), ["t1", "t4"]);
});

test("uppercase [X] counts as ticked", () => {
  assert.deepEqual(progress("- [X] T1 — a\n- [ ] T2 — b\n"), { done: 1, total: 2 });
  assert.equal(planTasks("## Task 1\n**A**\n", "- [X] T1 — A\n")[0].done, true);
});

test("a CLOSED PR (paused) does not count", () => {
  const t = tracks(input({ prs: [{ ...input().prs[0], state: "CLOSED" }] })).find((x) => x.branch === "feat/ring");
  assert.equal(t.pr, null); assert.equal(nextLabel(t), "Build");
});

test("group: blocked agent wins, then working, then ready PR, then merged, else hold", () => {
  const g = (over) => tracks(input(over))[0].group;
  const a = (status) => [{ address: "t9", status, cwd: "/r/.claude/worktrees/ring/sub" }];
  assert.equal(g({ agents: a("blocked") }), "needs");
  assert.equal(g({ prs: [{ ...input().prs[0], isDraft: false }] }), "needs");
  assert.equal(g({ agents: a("working") }), "flight");
  assert.equal(g({ agents: a("working"), prs: [{ ...input().prs[0], isDraft: false }] }), "flight");
  assert.equal(g({ prs: [{ ...input().prs[0], state: "MERGED" }] }), "done");
  assert.equal(g({ agents: a("idle") }), "hold");
  assert.equal(g({ agents: [{ address: "t9", status: "working", cwd: "/r/.claude/worktrees/ring2" }] }), "hold");
});

test("branchFor: a paused issue resumes its recorded branch; a bug gets fix/, else feat/", () => {
  assert.equal(branchFor({ title: "Paused: ring", labels: [{ name: "paused" }], body: "Paused from track `ring` at Plan.\nBranch: `feat/ring` (pushed)." }), "feat/ring");
  assert.equal(branchFor({ title: "Login 500s", labels: [{ name: "bug" }], body: "" }), "fix/login-500s");
  assert.equal(branchFor({ title: "Ring: which bus?", labels: [], body: "" }), "feat/ring-which-bus");
  assert.equal(branchFor({ title: "Odd", labels: [], body: "Branch: `--detach`" }), "feat/odd");
  assert.equal(branchFor(null, "  Pause a track  "), "feat/pause-a-track");
  assert.equal(branchFor({ number: 7, title: "日本語", labels: [], body: "" }), "feat/issue-7");
});

test("takenIssues and isAgentIssue", () => {
  assert.deepEqual(takenIssues(tracks(input())), new Map([[38, "ring"], [51, "ring"]]));
  assert.equal(isAgentIssue({ title: "[p2] Dispatch log grows", body: "" }), true);
  assert.equal(isAgentIssue({ title: "Thing", body: "Filed from the plan as out of scope.\nFrom PR #8" }), true);
  assert.equal(isAgentIssue({ title: "Thing", body: "No design yet." }), false);
});

test("branchFor: a Branch: line counts only on a paused issue", () => {
  assert.equal(branchFor({ title: "Plain", labels: [], body: "Branch: `feat/other`" }), "feat/plain");
  assert.equal(pausedBranch({ title: "Plain", labels: [], body: "Branch: `feat/other`" }), null);
  assert.equal(pausedBranch({ title: "Paused: x", labels: [], body: "Branch: `feat/x`" }), "feat/x");
  assert.equal(pausedBranch({ title: "x", labels: [{ name: "paused" }], body: "Branch: `feat/x`" }), "feat/x");
  assert.equal(pausedBranch({ title: "Paused: x", labels: [], body: "Branch: `--detach`" }), null);
  assert.equal(pausedBranch(null), null);
  assert.equal(pausedBranch({ title: "x", labels: [{ name: "paused" }], body: "no line here" }), null);
  assert.equal(pausedBranch({ title: "Paused: x", labels: [], body: "" }), null);
  assert.equal(pausedBranch({ title: "x", labels: [{ name: "paused" }], body: "see Branch: `release/2.0` for details" }), null);
});

test("nextLabel from facts: Start → Plan → Build → Resume → Review", () => {
  const t = (over) => tracks(input(over)).find((x) => x.branch === "feat/ring");
  assert.equal(nextLabel(t({ docs: {}, prs: [] })), "Start");
  assert.equal(nextLabel(t({ docs: { "/r/.claude/worktrees/ring": { design: "d" } }, prs: [] })), "Plan");
  assert.equal(nextLabel(t({ prs: [] })), "Build");
  assert.equal(nextLabel(t({})), "Resume");
  assert.equal(nextLabel(t({ prs: [{ ...input().prs[0], isDraft: false }] })), "Review");
  assert.equal(nextLabel(t({ docs: {} })), "Resume"); // a draft PR with no docs (rebased, or a fix/ branch): the PR decides, never "Start"
  assert.equal(nextLabel(t({ docs: {}, prs: [{ ...input().prs[0], isDraft: false }] })), "Review");
});

test("reason: the agent's message leads; without an agent, commits ahead and PR state", () => {
  const r = (over) => tracks(input(over)).find((x) => x.branch === "feat/ring").reason;
  const a = (status, msg) => [{ address: "t9", status, cwd: "/r/.claude/worktrees/ring", msg }];
  assert.equal(r({ agents: a("working", "running hooks test suite") }), "working · running hooks test suite");
  assert.equal(r({ agents: a("working", null) }), "working");
  assert.equal(r({ agents: a("blocked", "merge order?") }), "blocked · merge order?");
  assert.equal(r({ agents: a("blocked", null) }), "agent asked you something");
  assert.equal(r({ ahead: { "/r/.claude/worktrees/ring": 3 } }), "no agent · 3 commits ahead · draft PR #55");
  assert.equal(r({ ahead: { "/r/.claude/worktrees/ring": 1 }, prs: [] }), "no agent · 1 commit ahead · no PR");
  assert.equal(r({ agents: a("idle", "committed T2"), ahead: { "/r/.claude/worktrees/ring": 2 } }), "idle · committed T2 · 2 commits ahead · draft PR #55");
  assert.equal(r({ agents: a("done", null) }), "done · draft PR #55");
  assert.equal(r({ prs: [{ ...input().prs[0], isDraft: false }] }), "review PR #55");
});

test("takenIssues ignores merged tracks: a merged PR's #n must not grey open backlog issues", () => {
  const now = input().now;
  const ts = tracks(input({ prs: [input().prs[0], { number: 61, title: "x", body: "Filed #81 as deferred, see #82", url: "u", isDraft: false, state: "MERGED", headRefName: "fix/fresh", mergedAt: new Date(now - 86400 * 1000).toISOString() }] }));
  assert.deepEqual([...takenIssues(ts).keys()].sort(), [38, 51]);
});

test("done: a merged PR within 7 days is a track without a worktree; older or already-tracked ones are not", () => {
  const now = input().now;
  const merged = (n, branch, daysAgo) => ({ number: n, title: `PR ${n}`, body: "Closes #70", url: `u${n}`, isDraft: false, state: "MERGED", headRefName: branch, mergedAt: new Date(now - daysAgo * 86400 * 1000).toISOString() });
  const ts = tracks(input({ prs: [input().prs[0], merged(60, "feat/old", 8), merged(61, "fix/fresh", 2), merged(62, "feat/ring", 1)] }));
  const done = ts.filter((t) => t.group === "done");
  assert.deepEqual(done.map((t) => [t.pr.number, t.path, t.slug, t.branch, t.merged]), [[61, null, "fresh", "fix/fresh", true], [62, null, "ring", "feat/ring", true]]); // 62: an earlier merge on a branch whose worktree now has an open PR — history, shown as PR-only (#16)
  assert.equal(done[0].reason, "merged · PR #61");
  assert.deepEqual(done[0].issues, [70]);
  assert.equal(done[0].at, Date.parse(done[0].pr.mergedAt) / 1000);
  assert.equal(ts.filter((t) => t.branch === "feat/ring" && t.path).length, 1); // the worktree's own track attaches the open PR, not the merged one
  assert.equal(DONE_WINDOW_MS, 7 * 86400 * 1000);
});

test("done: with a known user only their own merged PRs are Done items; unknown user keeps all", () => {
  const now = input().now, at = new Date(now - 86400 * 1000).toISOString();
  const pr = (n, branch, login) => ({ number: n, title: `PR ${n}`, body: "", url: `u${n}`, isDraft: false, state: "MERGED", headRefName: branch, mergedAt: at, author: { login } });
  const prs = [pr(70, "fix/mine", "jr"), pr(71, "dependabot/npm/x", "dependabot[bot]")];
  const done = (me) => tracks(input({ prs, me })).filter((t) => t.group === "done").map((t) => t.branch);
  assert.deepEqual(done("jr"), ["fix/mine"]);
  assert.deepEqual(done(null).sort(), ["dependabot/npm/x", "fix/mine"]);
});

test("a worktree whose PR merged is done and dated by the merge, and shows the merged PR", () => {
  const t = tracks(input({ prs: [{ ...input().prs[0], state: "MERGED", mergedAt: "2026-11-01T00:00:00Z" }] })).find((x) => x.branch === "feat/ring");
  assert.equal(t.group, "done"); assert.equal(t.merged, true); assert.equal(t.at, Date.parse("2026-11-01T00:00:00Z") / 1000);
  assert.equal(t.reason, "merged · PR #55"); assert.equal(t.path, "/r/.claude/worktrees/ring");
});

test("a reused branch: an open PR wins over an old merged one listed first", () => {
  const t = tracks(input({ prs: [{ ...input().prs[0], number: 40, state: "MERGED", mergedAt: "2026-10-01T00:00:00Z" }, input().prs[0]] })).find((x) => x.branch === "feat/ring");
  assert.equal(t.pr.number, 55); assert.equal(t.merged, false);
});

test("chip: a blocked or working agent wins, then merged, then the first agent, then no agent", () => {
  const t = (over) => tracks(input(over)).find((x) => x.branch === "feat/ring");
  const a = (...st) => st.map((status, i) => ({ address: `t${i}`, status, cwd: "/r/.claude/worktrees/ring" }));
  const merged = { prs: [{ ...input().prs[0], state: "MERGED", mergedAt: "2026-11-01T00:00:00Z" }] };
  assert.equal(chip(t({ agents: a("idle", "blocked") })), "blocked");
  assert.equal(chip(t({ agents: a("idle", "working") })), "working");
  assert.equal(chip(t({ ...merged, agents: a("working") })), "working");
  assert.equal(chip(t({ ...merged, agents: a("idle") })), "merged");
  assert.equal(chip(t({ agents: a("done") })), "done");
  assert.equal(chip(t({})), "no agent");
});

test("agentsOn: only that machine's agents; an unknown space is nobody's", () => {
  const sp = [{ id: "s1", machine: null }, { id: "mbp/s2", machine: "mbp" }];
  const ag = [{ address: "t1", space: "s1" }, { address: "mbp/t2", space: "mbp/s2" }, { address: "mbp/t3", space: "mbp/s9" }];
  assert.deepEqual(agentsOn(ag, sp, null).map((a) => a.address), ["t1"]);
  assert.deepEqual(agentsOn(ag, sp, "mbp").map((a) => a.address), ["mbp/t2"]);
  assert.deepEqual(agentsOn(ag, sp, undefined).map((a) => a.address), ["t1"]);
});

test("slimPr keeps checklist lines, and of prose only the #refs and which it closes", () => {
  const p = { number: 1, headRefName: "feat/a", body: "Intro text\n- [x] T1 one\n- [ ] T2 two\nCloses #12, see #7 and abc#9\nlong prose\n" };
  assert.deepEqual(slimPr(p), { number: 1, headRefName: "feat/a", body: "- [x] T1 one\n- [ ] T2 two\ncloses #12, #7", checks: null });
  assert.equal(slimPr({ number: 2, body: null }).body, "");
});

test("trackFor returns the deepest linked worktree containing cwd, never main", () => {
  const wt = [{ path: "/r", branch: "main", main: true }, { path: "/w/feat-a", branch: "feat/a", main: false }, { path: "/w/feat-ab", branch: "feat/ab", main: false }, { path: "/w/feat-a/nested", branch: "feat/n", main: false }];
  assert.equal(trackFor(wt, "/w/feat-a"), "/w/feat-a");
  assert.equal(trackFor(wt, "/w/feat-a/src/x"), "/w/feat-a");
  assert.equal(trackFor(wt, "/w/feat-a/nested/y"), "/w/feat-a/nested");
  assert.equal(trackFor(wt, "/w/feat-ab"), "/w/feat-ab");
  assert.equal(trackFor(wt, "/r"), null);
  assert.equal(trackFor(wt, null), null);
});

test("homeGroups: needs/flight from tracks, hold folds into flight, planned minus taken, done deduped", () => {
  const now = Date.parse("2026-11-06T12:00:00Z");
  const t = (over) => ({ path: "/w/x", branch: "feat/x", slug: "x", pr: null, agents: [], issues: [], at: 100, merged: false, group: "hold", ...over });
  const repos = [{ root: "/code/forge", on: null, nwo: "o/forge", tracks: [
    t({ path: "/w/a", group: "needs", issues: [5] }),
    t({ path: "/w/b", group: "flight", at: 300 }),
    t({ path: "/w/c", group: "hold", at: 200 }),
    t({ path: "/w/d", group: "done", merged: true, pr: { url: "u/9", number: 9 }, at: now / 1000 - 3600 }),
  ] }];
  const issue = (n, nwo = "o/forge") => ({ repository: { name: nwo.split("/")[1], nameWithOwner: nwo }, number: n, title: `i${n}`, url: `i/${n}`, labels: [], createdAt: "2026-11-01T00:00:00Z" });
  const g = homeGroups({ repos, now,
    assigned: [issue(5), issue(6), issue(7, "o/elsewhere"), { ...issue(9), labels: [{ name: "paused" }] }],
    paused: [{ ...issue(6), labels: [{ name: "paused" }], body: "Paused from track x\nBranch: `feat/x` (pushed)." }, { ...issue(8), labels: [{ name: "paused" }] }, { ...issue(9), labels: [{ name: "paused" }] }],
    merged: [{ repository: { name: "forge", nameWithOwner: "o/forge" }, number: 9, title: "dup", url: "u/9", closedAt: "2026-11-06T10:00:00Z" },
             { repository: { name: "forge", nameWithOwner: "o/forge" }, number: 8, title: "new", url: "u/8", closedAt: "2026-11-05T10:00:00Z" },
             { repository: { name: "forge", nameWithOwner: "o/forge" }, number: 7, title: "old", url: "u/7", closedAt: "2026-10-01T10:00:00Z" }] });
  assert.deepEqual(g.map((x) => x.key), ["needs", "flight", "planned", "done"]);
  const by = Object.fromEntries(g.map((x) => [x.key, x.items]));
  assert.deepEqual(by.needs.map((i) => i.path), ["/w/a"]);
  assert.deepEqual(by.flight.map((i) => i.path), ["/w/b", "/w/c"]); // agent-backed first, then no-agent oldest first
  assert.deepEqual(by.planned.map((i) => [i.issue.number, i.paused, i.root]), [[6, true, "/code/forge"], [7, false, null], [9, false, "/code/forge"]]); // #5 is taken by /w/a; #6 once, as paused; #8 has the label and no Branch line: in no lane; #9 only an ordinary row
  assert.ok(!by.planned.some((i) => i.issue.number === 8));
  assert.deepEqual(by.done.map((i) => i.pr.number), [9, 8]); // #9 from the track (not duplicated), #8 from search, #7 outside the window
  assert.equal(by.needs[0].repo, "forge");
});

test("homeGroups: two repos sharing an nwo resolve to this computer's, in either order", () => {
  const remote = { root: "/r", on: "mbp", nwo: "o/x", tracks: [] }, local = { root: "/l", on: null, nwo: "o/x", tracks: [] };
  const issue = { repository: { name: "x", nameWithOwner: "o/x" }, number: 1, title: "t", url: "u", labels: [], createdAt: "2026-11-01T00:00:00Z" };
  for (const repos of [[remote, local], [local, remote]]) {
    const [p] = homeGroups({ repos, assigned: [issue] }).find((g) => g.key === "planned").items;
    assert.deepEqual([p.root, p.on], ["/l", null]);
  }
});

test("homeGroups: two local repos with one nwo: the first one in repos wins, and a local one beats a remote one listed first", () => {
  const mk = (root, on) => ({ root, on, nwo: "o/x", tracks: [] });
  const issue = { repository: { name: "x", nameWithOwner: "o/x" }, number: 1, title: "t", url: "u", labels: [], createdAt: "2026-11-01T00:00:00Z" };
  const planned = (repos) => homeGroups({ repos, assigned: [issue] }).find((g) => g.key === "planned").items[0];
  assert.equal(planned([mk("/own", null), mk("/clone", null)]).root, "/own");
  const p = planned([mk("/far", "mbp"), mk("/own", null), mk("/clone", null)]);
  assert.deepEqual([p.root, p.on], ["/own", null]);
});

test("drafts pairs new design/plan files by slug; ignores modified committed docs", () => {
  const out = [
    "?? docs/decisions/2026-11-06-forge-home.md",
    "?? docs/plans/2026-11-06-forge-home.md",
    "A  docs/decisions/2026-11-05-other.md",
    " M docs/decisions/2026-11-01-old.md",
    "?? docs/plans/notes.txt",
    "?? docs/decisions/2026-11-06-sub/x.md",
  ].join("\n");
  assert.deepEqual(drafts(out), [
    { slug: "forge-home", design: "docs/decisions/2026-11-06-forge-home.md", plan: "docs/plans/2026-11-06-forge-home.md" },
    { slug: "other", design: "docs/decisions/2026-11-05-other.md", plan: null },
  ]);
  assert.deepEqual(drafts(""), []);
});

test("homeGroups puts drafts in flight between agent-backed and no-agent tracks", () => {
  const t = (over) => ({ path: "/w/x", branch: "feat/x", slug: "x", pr: null, agents: [], issues: [], at: 100, merged: false, group: "hold", ...over });
  const g = homeGroups({ repos: [{ root: "/code/forge", on: null, nwo: "o/forge", tracks: [t({ path: "/w/h", group: "hold" }), t({ path: "/w/f", group: "flight" })],
    drafts: [{ slug: "forge-home", design: "docs/decisions/2026-11-06-forge-home.md", plan: null }] }] });
  const flight = g.find((x) => x.key === "flight").items;
  assert.deepEqual(flight.map((i) => i.path ?? `draft:${i.slug}`), ["/w/f", "draft:forge-home", "/w/h"]);
  assert.equal(flight[1].draft, true);
  assert.equal(flight[1].root, "/code/forge");
});

test("homeGroups: a PR-only Done track from two machines' copies of one repo shows once, the local copy's", () => {
  const t = { path: null, branch: null, slug: null, pr: { url: "u/5", number: 5 }, agents: [], issues: [], at: 100, merged: true, group: "done" };
  for (const order of [["mbp", null], [null, "mbp"]]) {
    const repos = order.map((on) => ({ root: "/code/x", on, nwo: "o/x", tracks: [{ ...t }] }));
    const done = homeGroups({ repos }).find((g) => g.key === "done").items;
    assert.deepEqual(done.map((i) => [i.pr.number, i.on]), [[5, null]]);
  }
});

test("homeGroups: a merged PR with a worktree on one machine beats the other machine's PR-only copy", () => {
  const prOnly = { path: null, branch: null, slug: null, pr: { url: "u/5", number: 5 }, agents: [], issues: [], at: 100, merged: true, group: "done" };
  const withWt = { ...prOnly, path: "/w/x-5", branch: "fix/x" };
  const repos = [{ root: "/code/x", on: null, nwo: "o/x", tracks: [prOnly] }, { root: "/code/x", on: "mbp", nwo: "o/x", tracks: [withWt] }];
  const done = homeGroups({ repos }).find((g) => g.key === "done").items;
  assert.deepEqual(done.map((i) => [i.pr.number, i.on, i.path]), [[5, "mbp", "/w/x-5"]]);
});

test("cacheLife stretches with quiet time, capped, never below the base ttl", () => {
  const m = 60000, h = 60 * m;
  assert.equal(cacheLife(m, null, 0), m);
  assert.equal(cacheLife(m, 0, 10 * m), m); // quiet 10 min: still the base
  assert.equal(cacheLife(m, 0, h), 3 * m);
  assert.equal(cacheLife(m, 0, 90 * 24 * h), QUIET_CAP);
  assert.equal(cacheLife(24 * h, 0, 90 * 24 * h), 24 * h); // a day-long ttl is never cut to the cap
});

test("newest picks the latest timestamp in a gh list, else null", () => {
  assert.equal(newest([{ updatedAt: "2026-01-01T00:00:00Z" }, { closedAt: "2026-03-01T00:00:00Z" }, { createdAt: "bad" }]), Date.parse("2026-03-01T00:00:00Z"));
  assert.equal(newest([]), null);
  assert.equal(newest({ login: "x" }), null);
});

test("issueFrom shows a source for every body isAgentIssue accepts (#12)", () => {
  for (const body of ["x\n\nFrom review of PR #11 https://g/11", "From PR #4", "Deferred from design docs/decisions/a.md.", "Filed from the build", "From review of the plan", "Deferred from design docs/decisions/x.md", "Deferred from the design review"]) {
    const i = { title: "t", body };
    assert.equal(isAgentIssue(i), true, body);
    assert.notEqual(issueFrom(i), "", body);
  }
  assert.equal(issueFrom({ body: "From review of PR #11 https://github.com/x/pull/11" }), "From review of PR #11");
  assert.equal(issueFrom({ body: "Deferred from design docs/decisions/2026-11-06-forge-home.md. Build once" }), "Deferred from design docs/decisions/2026-11-06-forge-home.md");
  assert.equal(issueFrom({ body: "Deferred from design docs/decisions/x.md\nmore" }), "Deferred from design docs/decisions/x.md");
  for (const body of ["From discussion on PR #29", "From reviewing the logs", "From PRs on this repo", "Undeferred from design x"]) { assert.equal(issueFrom({ body }), "", body); assert.equal(isAgentIssue({ title: "t", body }), false, body); }
  assert.equal(isAgentIssue({ title: "[p3] x", body: "" }), true);
});

test("the start skill states the slug rule model.js implements (#13)", () => {
  const skill = readFileSync(new URL("../skills/start/SKILL.md", import.meta.url), "utf8");
  assert.match(skill, /outside `a-z0-9` → `-`/);
  assert.match(skill, /cut to 40 characters/);
  assert.equal(slugify("a".repeat(60)).length, 40);
  assert.match(skill, /`fix\/<slug>` when the issue carries the `bug` label, else `feat\/<slug>`/);
  assert.match(skill, /use `issue-<n>` for an issue, else `work`/);
});

test("lead picks blocked, then working, then the first agent (#20)", () => {
  const b = { status: "blocked" }, w = { status: "working" }, i = { status: "idle" };
  assert.equal(lead({ agents: [i, w, b] }), b);
  assert.equal(lead({ agents: [i, w] }), w);
  assert.equal(lead({ agents: [i] }), i);
  assert.equal(lead({ agents: [] }), null);
});

test("tracks: a merged PR older than the worktree's HEAD belongs to an earlier track (#16)", () => {
  const old = { number: 1, state: "MERGED", headRefName: "feat/x", mergedAt: "2026-01-01T00:00:00Z", body: "" };
  const wt = [{ path: "/r", branch: "main", main: true }, { path: "/w", branch: "feat/x", main: false }];
  const fresh = tracks({ worktrees: wt, prs: [old], ages: { "/w": Date.parse("2026-01-02T00:00:00Z") / 1000 }, ahead: { "/w": 0 }, now: Date.parse("2026-01-03T00:00:00Z") });
  assert.equal(fresh[0].pr, null); assert.equal(fresh[0].group, "hold"); assert.equal(fresh[0].reason, "no agent · 0 commits ahead · no PR");
  const merged = tracks({ worktrees: wt, prs: [old], ages: { "/w": Date.parse("2025-12-30T00:00:00Z") / 1000 }, ahead: { "/w": 3 }, now: Date.parse("2026-01-02T00:00:00Z") }); // squash-merged: its commits are still ahead of main
  assert.equal(merged[0].pr, old); assert.equal(merged[0].group, "done");
  const tie = tracks({ worktrees: wt, prs: [old], ages: { "/w": Date.parse("2026-01-01T00:00:00Z") / 1000 }, ahead: {}, now: Date.parse("2026-01-02T00:00:00Z") }); // HEAD is the merge commit (pulled after the merge): still this PR
  assert.equal(tie[0].pr, old);
  const openToo = tracks({ worktrees: wt, prs: [old, { number: 2, state: "OPEN", isDraft: true, headRefName: "feat/x", body: "" }], ages: { "/w": 0 }, ahead: {}, now: 0 });
  assert.equal(openToo[0].pr.number, 2);
  assert.equal(fresh.filter((t) => !t.path).length, 1, "the old PR still shows as a PR-only Done item");
});

test("reason drops the commits-ahead segment when the count is unknown (#19)", () => {
  const wt = [{ path: "/r", branch: "main", main: true }, { path: "/w", branch: "feat/x", main: false }];
  assert.equal(tracks({ worktrees: wt, prs: [], ages: {}, ahead: {} })[0].reason, "no agent · no PR");
  assert.equal(tracks({ worktrees: wt, prs: [], ages: {}, ahead: { "/w": 1 } })[0].reason, "no agent · 1 commit ahead · no PR");
});

test("homeGroups: a PR-only Done copy yields to another machine's worktree track for the same PR (#35)", () => {
  const pr = { number: 9, state: "MERGED", headRefName: "feat/x", url: "u9", mergedAt: "2026-01-01T00:00:00Z", body: "" };
  const now = Date.parse("2026-01-02T00:00:00Z");
  const local = tracks({ worktrees: [{ path: "/r", branch: "main", main: true }], prs: [pr], ages: {}, ahead: {}, now });
  const remote = tracks({ worktrees: [{ path: "/r", branch: "main", main: true }, { path: "/w", branch: "feat/x", main: false }], prs: [pr], ages: {}, ahead: {}, now });
  const g = homeGroups({ repos: [{ root: "/r", on: null, nwo: "a/r", tracks: local }, { root: "/r", on: "box", nwo: "a/r", tracks: remote }], now });
  const done = g.find((x) => x.key === "done").items;
  assert.equal(done.length, 1); assert.equal(done[0].path, "/w"); assert.equal(done[0].on, "box");
});

// --- one-exec repo read, issue cache, repo lookup ---
test("parseRepo: sections, unreadable counts stay null, a failed status is null", () => {
  const r = parseRepo("@@base origin/main\n@@worktrees\nworktree /r\nHEAD a\nbranch refs/heads/main\n\nworktree /w a\nHEAD b\nbranch refs/heads/feat/x\n@@status\n?? docs/plans/2026-01-01-x.md\n@@wt /w a\ndocs/decisions/2026-01-01-x.md\ndocs/plans/2026-01-01-x.md\n@@age 1700000000\n@@ahead 3\n@@design\n Closes #12\n@@wt /w2\n@@age \n@@ahead \n@@design\n");
  assert.equal(r.base, "origin/main");
  assert.deepEqual(parseWorktrees(r.porcelain).map((w) => w.path), ["/r", "/w a"]);
  assert.equal(r.status, "?? docs/plans/2026-01-01-x.md");
  assert.deepEqual(r.per["/w a"], { files: ["docs/decisions/2026-01-01-x.md", "docs/plans/2026-01-01-x.md"], age: 1700000000, ahead: 3, designText: "Closes #12", mockups: [] });
  assert.deepEqual(r.per["/w2"], { files: [], age: null, ahead: null, designText: "", mockups: [] });
  const many = Array.from({ length: 14 }, (_, i) => `@@mock x-mockup/m${i}.html\n`).join("");
  assert.equal(parseRepo(`@@wt /w\n${many}@@design\n`).per["/w"].mockups.length, 12);
  assert.deepEqual(parseRepo("@@wt /w\n@@mock ../../etc/passwd\n@@mock x-mockup/Bad.html\n@@mock x-mockup/../y.html\n@@design\n").per["/w"].mockups, []);
  assert.equal(parseRepo("@@base main\n@@worktrees\nworktree /r\n@@status\n@@nostatus\n").status, null);
});

test("REPO_SCRIPT: runs against a real repo with a linked worktree (a space in its path) and parses", () => {
  const dir = realpathSync(mkdtempSync(`${tmpdir()}/forge repo-`)), root = `${dir}/main`, wt = `${dir}/wt one`;
  const git = (cwd, ...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", ...a], { cwd, stdio: "pipe" }).toString();
  try {
    mkdirSync(root); git(root, "init", "-q"); writeFileSync(`${root}/a`, "a");
    mkdirSync(`${root}/docs/decisions/2025-01-01-old-mockup`, { recursive: true }); writeFileSync(`${root}/docs/decisions/2025-01-01-old-mockup/old.html`, "old"); // already on the base: not a new mockup
    mkdirSync(`${root}/docs/decisions/o-mockup`); writeFileSync(`${root}/docs/decisions/o-mockup/o.html`, "o"); // renamed on the branch below
    git(root, "add", "."); git(root, "commit", "-qm", "init");
    git(root, "worktree", "add", "-q", "-b", "feat/x", wt);
    mkdirSync(`${wt}/docs/decisions`, { recursive: true }); mkdirSync(`${wt}/docs/plans`, { recursive: true });
    writeFileSync(`${wt}/docs/decisions/2026-01-01-x.md`, "# X\n\nprose\n@@claudebase #14\nCloses #12 and #13\nIssue: #7\n");
    mkdirSync(`${wt}/docs/decisions/2026-01-01-x-mock`); writeFileSync(`${wt}/docs/decisions/2026-01-01-x-mock/a.png`, "PNG #1\n"); // a design's pictures sort before it and are never the design
    mkdirSync(`${wt}/docs/decisions/2026-01-02-y-mockup`); writeFileSync(`${wt}/docs/decisions/2026-01-02-y-mockup/c.html`, "c"); // a mockup may come before its design
    git(wt, "mv", "docs/decisions/o-mockup", "docs/decisions/n-mockup");
    git(wt, "add", "."); git(wt, "commit", "-qm", "design");
    writeFileSync(`${wt}/docs/decisions/2026-01-03-z.md`, "z"); mkdirSync(`${wt}/docs/decisions/z-mockup`); writeFileSync(`${wt}/docs/decisions/z-mockup/s.html`, "s");
    git(wt, "add", "docs/decisions/2026-01-03-z.md", "docs/decisions/z-mockup"); // staged, not committed
    const mock = `${wt}/docs/decisions/2026-01-01-x-mockup`;
    mkdirSync(`${mock}/sub`, { recursive: true });
    for (const f of ["a.html", "b.md", "shot.png", "Bad.html", "sub/c.html"]) writeFileSync(`${mock}/${f}`, f);
    symlinkSync("a.html", `${mock}/l.html`);
    writeFileSync(`${wt}/docs/plans/2026-01-01-x.md`, "plan"); // untracked
    writeFileSync(`${wt}/docs/decisions/2026-01-04-a.md`, "a"); git(wt, "add", "docs/decisions/2026-01-04-a.md");
    renameSync(`${wt}/docs/decisions/2026-01-04-a.md`, `${wt}/docs/decisions/2026-01-04-b.md`); // staged, then renamed with plain mv: only the new name
    mkdirSync(`${root}/docs/decisions`, { recursive: true }); writeFileSync(`${root}/docs/decisions/2026-02-02-draft.md`, "d");
    writeFileSync(git(wt, "rev-parse", "--absolute-git-dir").trim() + "/muster-card.json", '{"card":"t_new","kind":"full-access"}');
    const r = parseRepo(execFileSync("sh", ["-c", REPO_SCRIPT], { cwd: root }).toString());
    assert.equal(r.base, "main");
    assert.deepEqual(parseWorktrees(r.porcelain).map((w) => [w.path, w.branch]), [[root, "main"], [wt, "feat/x"]]);
    assert.deepEqual(drafts(r.status), [{ slug: "draft", design: "docs/decisions/2026-02-02-draft.md", plan: null }]);
    const p = r.per[wt];
    assert.deepEqual(p.files, ["docs/decisions/2026-01-01-x.md", "docs/decisions/2026-01-03-z.md", "docs/decisions/2026-01-04-b.md", "docs/plans/2026-01-01-x.md"]);
    assert.deepEqual([p.card, p.fullAccess, p.dirty], ["t_new", true, true]);
    assert.equal(p.ahead, 1); assert.ok(p.age > 1600000000); assert.equal(p.designText, "@@claudebase #14\nCloses #12 and #13\nIssue: #7");
    assert.deepEqual(p.mockups, ["2026-01-01-x-mockup/a.html", "2026-01-01-x-mockup/b.md", "2026-01-02-y-mockup/c.html", "n-mockup/o.html", "z-mockup/s.html"]);
    assert.deepEqual(execFileSync("sh", mockListArgs(wt, r.base), { cwd: dir }).toString().trim().split("\n"), p.mockups); // the path holds a space
    assert.equal(r.claudeBases.size, 0);
    assert.throws(() => execFileSync("sh", ["-c", REPO_SCRIPT], { cwd: dir, stdio: "pipe" })); // not a repo: non-zero, never an empty success
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("Home drops Claude's marked helper checkouts but keeps ordinary and explicitly named worktrees", () => {
  const root = realpathSync(mkdtempSync(`${tmpdir()}/forge helper tracks-`));
  const git = (cwd, ...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", ...a], { cwd, stdio: "pipe" }).toString().trim();
  try {
    git(root, "init", "-q"); git(root, "commit", "--allow-empty", "-qm", "init");
    for (const [name, branch, marked, locked] of [
      ["agent-a8fbab79c3994860b", "feat/agents-md-map", true, true],
      ["agent-a7867a99594958e53", "feat/home-agents-md-map", true, false],
      ["agent-a1111111111111111", "feat/real-track", false, false],
      ["agent-notes", "feat/agent-notes", true, false],
    ]) {
      const wt = `${root}/.claude/worktrees/${name}`;
      git(root, "worktree", "add", "-q", "-b", branch, wt);
      if (marked) writeFileSync(`${git(wt, "rev-parse", "--absolute-git-dir")}/CLAUDE_BASE`, `${git(wt, "rev-parse", "HEAD")}\n`);
      if (locked) git(root, "worktree", "lock", "--reason", `claude agent ${name} (pid 6678)`, wt);
    }
    const r = parseRepo(execFileSync("sh", ["-c", REPO_SCRIPT], { cwd: root }).toString());
    assert.match(r.porcelain, /branch refs\/heads\/feat\/home-agents-md-map/);
    const worktrees = parseWorktrees(r.porcelain, r.claudeBases);
    assert.deepEqual(tracks({ worktrees }).map((t) => t.branch).sort(), ["feat/agent-notes", "feat/real-track"]);
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test("slimIssue keeps what the views read, with the whole body (search), cut only past the cap", () => {
  const i = { number: 7, title: "Paused: ring", url: "u", createdAt: "2026-01-01T00:00:00Z", labels: [{ name: "paused", color: "x" }], author: { login: "me", id: 1 }, body: "First line\n\nlots of prose\nBranch: `feat/ring`\nFrom review of PR #9\nmore" };
  const s = slimIssue(i);
  assert.equal(s.body, i.body); assert.equal(slimIssue({ body: "x".repeat(30000) }).body.length, 20000);
  assert.equal(Array.from({ length: 101 }, () => ({ body: "x".repeat(5000) })).map(slimIssue)[0].body.length, 300); // a long list keeps short bodies
  assert.equal(pausedBranch(s), "feat/ring"); assert.equal(issueFrom(s), issueFrom(i)); assert.equal(isAgentIssue(s), true);
  assert.deepEqual(s.labels, [{ name: "paused" }]); assert.deepEqual(s.author, { login: "me" });
  assert.equal(slimIssue({ number: 1, title: "t" }).body, "");
});

test("spaceFor: folder match first, else the space whose terminals sit in that worktree; never another machine's", () => {
  const spaces = [{ id: "a", folder: "/home", machine: null, tabs: [{ id: "t1" }] }, { id: "b", folder: "/home", machine: null, tabs: [{ id: "t2" }] }, { id: "c", folder: "/r/wt", machine: "m", tabs: [{ id: "t3" }] }, { id: "d", folder: "/x", machine: null, tabs: [] }];
  const panes = [{ tab: "t1", cwd: "/r/src" }, { tab: "t2", cwd: "/r/.claude/worktrees/wt/docs" }, { tab: "t2", cwd: null }], wts = ["/r", "/r/.claude/worktrees/wt"];
  assert.equal(spaceFor(spaces, panes, wts, "/x", null).id, "d"); // its folder
  assert.equal(spaceFor(spaces, panes, wts, "/r/.claude/worktrees/wt", null).id, "b"); // folder is home, a terminal is in the worktree
  assert.equal(spaceFor(spaces, panes, wts, "/r", null).id, "a"); // main checkout: not the space whose terminal is in the nested worktree
  assert.equal(spaceFor(spaces, panes, wts, "/r/wt", null), null); assert.equal(spaceFor(spaces, panes, wts, "/r/wt", "m").id, "c");
  assert.equal(spaceFor(spaces, panes, [], "/nowhere", null), null);
  const wrong = [{ id: "e", folder: "/r", machine: null, tabs: [{ id: "t9" }] }]; // its folder names the repo, its terminal is elsewhere: not that repo's space
  assert.equal(spaceFor(wrong, [{ tab: "t9", cwd: "/other" }], wts, "/r", null), null);
});

test("repoFor: checkout or linked worktree, deepest wins, machine must match", () => {
  const repos = [{ root: "/c/forge", on: null, worktrees: [{ path: "/c/forge" }, { path: "/h/.herdr/worktrees/forge/feat-x" }] }, { root: "/c", on: null, worktrees: [] }, { root: "/c/forge", on: "m", worktrees: [] }];
  assert.equal(repoFor(repos, "/c/forge/src", null), repos[0]);
  assert.equal(repoFor(repos, "/h/.herdr/worktrees/forge/feat-x/docs", null), repos[0]);
  assert.equal(repoFor(repos, "/c/other", null), repos[1]);
  assert.equal(repoFor(repos, "/c/forge", "m"), repos[2]);
  assert.equal(repoFor(repos, "/elsewhere", null), null); assert.equal(repoFor(repos, null, null), null);
});

test("age: m/h/d from unix seconds; unknown (0 or null) is null", () => {
  const now = 1_000_000_000_000;
  assert.equal(age(now / 1000 - 20, now), "now");
  assert.equal(age(now / 1000 - 120, now), "2m");
  assert.equal(age(now / 1000 - 7200, now), "2h");
  assert.equal(age(now / 1000 - 3 * 86400, now), "3d");
  assert.equal(age(0, now), null);
  assert.equal(age(null, now), null);
});

test("humanize: a slug as a title", () => {
  assert.equal(humanize("home-refresh"), "Home refresh");
  assert.equal(humanize("yaml_desc--fix"), "Yaml desc fix");
  assert.equal(humanize(""), "");
  assert.equal(humanize(null), "");
});

test("homeRow: one title and one meta sentence per item", () => {
  const now = 1_000_000_000_000, at = now / 1000 - 3600;
  const base = { repo: "forge", root: "/r/forge", on: null, path: "/wt/a", branch: "feat/home-refresh", slug: "home-refresh", issues: [], at, ahead: 4, progress: { done: 0, total: 0 }, pr: null, merged: false };
  assert.deepEqual(homeRow("needs", { ...base, agents: [{ status: "blocked" }], progress: { done: 3, total: 5 } }, now),
    { key: "t::/wt/a", lane: "needs", title: "Home refresh", meta: "forge · agent is waiting on you · 3 of 5 tasks", url: null });
  const pr = { number: 27, title: "Fix YAML parsing", url: "https://x/pull/27", isDraft: false, state: "OPEN" };
  assert.deepEqual(homeRow("needs", { ...base, agents: [], pr }, now),
    { key: "t::/wt/a", lane: "needs", title: "Fix YAML parsing", meta: "forge · PR #27 ready for review · 1h", url: "https://x/pull/27" });
  assert.deepEqual(homeRow("flight", { ...base, on: "mini", agents: [{ status: "working" }], pr: { ...pr, isDraft: true }, progress: { done: 1, total: 4 } }, now),
    { key: "t:mini:/wt/a", lane: "flight", title: "Fix YAML parsing", meta: "forge @ mini · agent working · 1 of 4 tasks · draft PR #27", url: "https://x/pull/27" });
  assert.deepEqual(homeRow("flight", { ...base, agents: [] }, now),
    { key: "t::/wt/a", lane: "flight", title: "Home refresh", meta: "forge · no agent · 4 commits ahead · 1h", url: null });
  assert.equal(homeRow("flight", { ...base, agents: [{ status: "idle" }], ahead: null, at: 0 }, now).meta, "forge · agent idle"); // unknown ahead and age: the segments drop
  assert.equal(homeRow("flight", { ...base, agents: [], ahead: 1 }, now).meta, "forge · no agent · 1 commit ahead · 1h");
  assert.deepEqual(homeRow("flight", { draft: true, path: null, slug: "command-center", design: "docs/decisions/x.md", plan: null, repo: "forge", root: "/r/forge", on: null, agents: [], issues: [], at: 0 }, now),
    { key: "draft::/r/forge:command-center", lane: "flight", title: "Command center", meta: "forge · draft on main · design written", url: null });
  assert.equal(homeRow("flight", { draft: true, path: null, slug: "x", design: "d.md", plan: "p.md", repo: "forge", root: "/r/forge", on: null, agents: [], issues: [], at: 0 }, now).meta, "forge · draft on main · plan written");
  const issue = { number: 31, title: "Board follows focus", url: "https://x/issues/31", repository: { nameWithOwner: "me/forge", name: "forge" } };
  assert.deepEqual(homeRow("planned", { issue, paused: true, repo: "forge", root: "/r/forge", on: null, at: now / 1000 - 2 * 86400 }, now),
    { key: "planned:me/forge#31", lane: "planned", title: "Board follows focus", meta: "forge · paused · 2d", url: "https://x/issues/31" });
  assert.deepEqual(homeRow("done", { ...base, path: null, branch: null, agents: [], pr: { ...pr, state: "MERGED" }, merged: true, at: now / 1000 - 86400 }, now),
    { key: "t::https://x/pull/27", lane: "done", title: "Fix YAML parsing", meta: "forge · merged 1d", url: "https://x/pull/27" });
});

test("backlogRow: an open issue as a row", () => {
  const now = 1_000_000_000_000;
  assert.deepEqual(backlogRow({ number: 9, title: "Login 500s", url: "https://x/issues/9", labels: [{ name: "bug" }], createdAt: new Date(now - 5 * 86400000).toISOString() }, now),
    { key: "backlog:#9", lane: "backlog", title: "Login 500s", meta: "bug · 5d", url: "https://x/issues/9" });
  assert.equal(backlogRow({ number: 9, title: "t", url: "u", labels: [], createdAt: "nonsense" }, now).meta, "");
});

test("taskFor: each harness's skill syntax; any other agent gets plain words", () => {
  assert.equal(taskFor("claude", "start", "#42"), "/forge:start #42");
  assert.equal(taskFor("codex", "start", "#42"), "$forge:start #42");
  assert.equal(taskFor("pi", "pause"), "/skill:pause");
  assert.equal(taskFor("omp", "plan", "docs/decisions/x.md"), "/skill:plan docs/decisions/x.md");
  assert.equal(taskFor("cursor", "start", "#42"), "Use the forge start skill: #42");
  assert.equal(taskFor("cursor", "pause"), "Use the forge pause skill.");
  assert.equal(taskFor("claude", "start", "Fix login\n\nthe brief"), "/forge:start Fix login\n\nthe brief");
});

test("launchArgv: Codex gets full access once; every other agent's command is passed on unchanged", () => {
  const BYPASS = "--dangerously-bypass-approvals-and-sandbox";
  assert.deepEqual(launchArgv({ key: "codex", run: ["codex", "--no-daemon"] }), ["codex", "--no-daemon", BYPASS]);
  assert.deepEqual(launchArgv({ key: "codex", run: ["codex", BYPASS] }), ["codex", BYPASS]);
  for (const own of [["--yolo"], ["-a", "on-request"], ["--approve-for-me"], ["--sandbox", "read-only"], ["-s", "workspace-write"], ["--sandbox=read-only"], ["-p", "mine"]]) // the person's own programs.json choice; Codex exits on the first three beside the bypass
    assert.deepEqual(launchArgv({ key: "codex", run: ["codex", ...own] }), ["codex", ...own]);
  for (const f of ["load.js", "actions.js"]) assert.doesNotMatch(readFileSync(new URL(`./${f}`, import.meta.url), "utf8"), /argv: agent\.run/); // every launch goes through launchArgv
  assert.deepEqual(launchArgv({ key: "claude", run: ["claude"] }), ["claude"]);
  assert.deepEqual(launchArgv({ key: "codex-alt", run: ["codex"] }), ["codex"]); // a custom programs.json entry is the person's own command
});

test("pickAgent: the track's agent when installed, else the most-picked installed, else null", () => {
  const list = [{ key: "codex", installed: false, run: ["codex", "--no-daemon"] }, { key: "claude", installed: true, run: ["claude"] }, { key: "pi", installed: true, run: ["pi"] }];
  assert.equal(pickAgent(list, [{ key: "pi", status: "idle" }]).key, "pi");
  assert.equal(pickAgent(list, [{ key: "claude", status: "idle" }, { key: "pi", status: "blocked" }]).key, "pi"); // the lead agent (blocked first) decides
  assert.equal(pickAgent(list, [{ key: "codex", status: "idle" }]).key, "claude"); // the track's agent is not installed here
  assert.equal(pickAgent(list, [{ key: null, status: "idle" }]).key, "claude");
  assert.equal(pickAgent(list).key, "claude");
  assert.equal(pickAgent(null), null);
  assert.equal(pickAgent([{ key: "pi", installed: false, run: ["pi"] }]), null);
});

const fx = (name) => JSON.parse(readFileSync(new URL(`../engine/tests/contract/${name}`, import.meta.url), "utf8"));
test("runs: a status fixture as plain data, tagged with its backend; another API number is refused", () => {
  const s = runs(fx("status/files.json"), "files");
  assert.equal(s.ok, true); assert.deepEqual(s.runs.map((r) => r.lockedIn), [true, true, false]);
  const w = s.runs.find((r) => r.lockedIn);
  assert.equal(w.backend, "files"); assert.equal(w.state, "asking"); assert.ok(w.tasks.total > 0); assert.ok(w.step); assert.ok(w.at > 0);
  assert.equal(s.requests.length, 1); assert.equal(s.requests[0].backend, "files"); assert.equal(s.requests[0].run_card, w.card);
  const bad = runs(fx("status/unknown-api.json"), "files");
  assert.equal(bad.ok, false); assert.match(bad.error, /surface API 4.*update forge/);
});
test("runs: a missing or malformed question never becomes a partial ask", () => {
  const s = fx("status/files.json"), run = s.runs.at(-1);
  assert.equal(runs(s, "files").runs.at(-1).ask, undefined);
  const ask = fx("status/nowait-ask.json");
  run.ask = { ...ask, questions: [...ask.questions, null] };
  assert.equal(runs(s, "files").runs.at(-1).ask, undefined);
  run.ask = ask;
  run.reply = false;
  assert.equal(runs(s, "files").runs.at(-1).ask, undefined);
});

test("runs: a request keeps what its checks said, without the time of the reading", () => {
  const of = (checks) => runs({ api: 3, runs: [], requests: [{ id: "r1", run_card: "t_1", checks }] }, "files").requests[0].checks;
  assert.deepEqual([{ head: "a", result: "running", at: 5 }, null, undefined, "x"].map(of), ["running", null, null, null]);
});
test("runs: a raw progress key is cut to its word, an archived run is dropped, only an explicit locked_in is shut in, a blocked card gives its run the reason, garbage is refused", () => {
  const run = { card: "t_1", repo: "me/r", clone: "/r", branch: "feat/x", state: "waiting:1:1764424920", text: "Your decision: question" };
  const s = runs({ api: 3, runs: [run, { ...run, card: "t_2", state: "archived" }, { branch: "feat/y" }, { ...run, card: "t_3", locked_in: true, role: "debugger" }], requests: [{ id: "a".repeat(16) }], blocked: [{ card: "t_3", reason: "launch failed at pane: no window" }] }, "files");
  assert.deepEqual(s.runs.map((r) => [r.card, r.state, r.lockedIn, r.role, r.tasks]), [["t_1", "waiting", false, null, null], ["t_3", "waiting", true, "debugger", null]]);
  assert.deepEqual(s.requests, []);
  assert.deepEqual(s.runs.map((r) => r.blocked), [null, "launch failed at pane: no window"]); // only the run whose card is in `blocked` gets the reason
  assert.equal(runs(null, "files").ok, false); assert.equal(runs("x", "files").ok, false);
});
test("runs: keeps the clone folders the engine lists, and adds no key when it lists none", () => {
  const base = { api: 3, runs: [], requests: [] };
  assert.deepEqual(runs({ ...base, repos: [{ repo: "o/a", path: "/c/a" }, { repo: "o/b" }, null, { repo: "o/c", path: "" }, { path: "/c/d" }] }, "files").clones, ["/c/a", "/c/d"]);
  assert.equal("clones" in runs(base, "files"), false);
  assert.equal("clones" in runs({ ...base, repos: "x" }, "files"), false);
});
test("musterEntry: the view, the launch flags, a failure or a status with no JSON keeps the last runs, nothing configured is null", () => {
  const sec = (b, code, body) => `@@${b} ${code}\n${body}\n`, files = JSON.stringify(fx("status/files.json"));
  assert.equal(musterEntry(""), null); assert.equal(musterView(null), null); assert.deepEqual(musterErrors(null), []);
  const both = musterEntry(sec("files", 0, `a warning line\n${files}`));
  assert.deepEqual(musterView(both).backends, ["files"]); assert.equal(musterView(both).runs.length, 3); assert.deepEqual(musterErrors(both), []);
  assert.deepEqual(musterView(both).has, []); // Home starts new work on files, and that one named neither flag
  assert.equal(musterView(both).starts, true);
  assert.deepEqual(musterView(musterEntry(sec("files", 0, files) + "@@files-has bug\n@@files-has issue\n")).has, ["bug", "issue"]);
  const failed = musterEntry(sec("files", 2, "muster: /h/config.toml: unknown settings ['x']"), both);
  assert.deepEqual(musterView(failed).backends, ["files"]); assert.equal(musterView(failed).runs.length, 3);
  assert.deepEqual(musterErrors(failed), ["run start: /h/config.toml: unknown settings ['x']"]);
  const mute = musterEntry(sec("files", 0, "no JSON here"), both); // exit 0 with no JSON line keeps the last runs like a failure
  assert.equal(musterView(mute).runs.length, 3); assert.deepEqual(musterErrors(mute), ["run start: status printed no JSON"]);
  const old = musterEntry(sec("files", 0, JSON.stringify(fx("status/unknown-api.json"))), both);
  assert.equal(musterView(old), null); assert.match(musterErrors(old)[0], /^run start: it speaks surface API 4/);
});
test("MUSTER_SCRIPT: runs against a stand-in engine, reads its status and the flags its launch help names; silent with none set up", () => {
  const dir = realpathSync(mkdtempSync(`${tmpdir()}/forge-muster-`)), env = { PATH: `${dir}/bin:/usr/bin:/bin`, HOME: dir, MUSTER_HOME: `${dir}/home` };
  try {
    mkdirSync(`${dir}/bin`); mkdirSync(`${dir}/home`);
    assert.equal(execFileSync("sh", ["-c", MUSTER_SCRIPT], { env, encoding: "utf8" }), ""); // no command, no settings file
    writeFileSync(`${dir}/bin/muster`, `#!/bin/sh\ncase "$1 $2" in "status --json") echo 'a warning'; echo '{"api": 3, "runs": [], "requests": []}';; "launch --help") echo 'usage: muster launch [--bug BUG] [--mode {ask,auto,yolo}] [--agent {claude}]';; *) exit 9;; esac\n`, { mode: 0o755 });
    assert.equal(execFileSync("sh", ["-c", MUSTER_SCRIPT], { env, encoding: "utf8" }), ""); // the command without its settings file
    writeFileSync(`${dir}/home/config.toml`, "");
    const v = musterView(musterEntry(execFileSync("sh", ["-c", MUSTER_SCRIPT], { env, encoding: "utf8" })));
    assert.deepEqual([v.backends, v.runs, v.has], [["files"], [], ["bug", "mode"]]);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
test("kindFor and musterCmd: Herdr's agent key as the engine's kind; the program", () => {
  for (const [kind, v] of Object.entries(fx("agents.json").kinds)) assert.equal(kindFor(v.herdr_key), kind);
  assert.equal(kindFor("claude-alt"), null); assert.equal(kindFor("constructor"), null); assert.equal(kindFor(null), null);
  assert.deepEqual(musterCmd(["status", "--json"]), ["muster", ["status", "--json"]]);
});

const RUN = { backend: "files", card: "t_1", repo: "Me/R", clone: "/r", branch: "feat/ring", worktree: "/elsewhere/ring", agent: "claude", lockedIn: true, role: null, state: "working", text: "Working · last activity 2 min ago", step: "coder", tasks: { done: 0, total: 4 }, pr: null, blocked: null, title: "Ring", at: 5 };
const ASK = { backend: "files", id: "a".repeat(16), kind: "question", run_card: "t_1", questions: [{ text: "Retry?", multi: false, hints: [] }], choices: [["Retry", "Skip"]], actions: null, recommended: null, card: null, tool: null, note: null };
test("runFor: same branch and the same clone, else the same GitHub name; the newest of several; the worktree path is not compared", () => {
  assert.equal(runFor([RUN], { root: "/r", nwo: null }, "feat/ring"), RUN);
  assert.equal(runFor([RUN], { root: "/other", nwo: "me/r" }, "feat/ring"), RUN);
  assert.equal(runFor([RUN], { root: "/other", nwo: "me/else" }, "feat/ring"), null);
  assert.equal(runFor([RUN], { root: "/r", nwo: "me/r" }, "feat/x"), null);
  assert.equal(runFor([{ ...RUN, card: "t_2", clone: "/other" }, RUN], { root: "/r", nwo: "me/r" }, "feat/ring"), RUN);
  assert.equal(runFor([{ ...RUN, card: "t_0", at: 1 }, RUN], { root: "/r", nwo: null }, "feat/ring"), RUN);
  assert.equal(runFor([{ ...RUN, branch: "muster/12" }], { root: "/r", nwo: null }, "muster/12").branch, "muster/12");
  assert.equal(runFor(undefined, { root: "/r", nwo: null }, "feat/ring"), null);
});
test("tracks with a run: a request or `waiting` needs you, a working run is in flight, the reason says sandboxed run and the chip its state", () => {
  const tr = (over) => tracks(input({ root: "/r", nwo: "me/r", ...over })).find((t) => t.branch === "feat/ring");
  const fly = tr({ runs: [RUN] });
  assert.equal(fly.run.card, "t_1"); assert.deepEqual(fly.requests, []); assert.equal(fly.group, "flight"); assert.equal(chip(fly), "working");
  assert.equal(fly.reason, "sandboxed run · task 2 of 2 · coder · Working · last activity 2 min ago"); // the PR checklist (1 of 2 ticked) leads
  assert.equal(tr({ runs: [{ ...RUN, state: "quiet" }], requests: [ASK] }).group, "needs");
  assert.equal(tr({ runs: [{ ...RUN, state: "waiting" }] }).group, "needs");
  assert.equal(tr({ runs: [{ ...RUN, blocked: "launch failed at pane: no window" }] }).group, "needs"); // a blocked launch needs you even while the state text says working
  assert.equal(tr({ runs: [{ ...RUN, state: "waiting" }], prs: [{ ...input().prs[0], state: "MERGED" }] }).group, "done");
  assert.equal(tr({ runs: [{ ...RUN, state: "turn" }] }).group, "hold");
});
const COV = { ...RUN, runState: "working", actor: "session", why: null }, OPEN = { ...input().prs[0], isDraft: false };
const covTr = (over, run) => tracks(input({ root: "/r", nwo: "me/r", ...over, runs: [{ ...COV, ...run }] })).find((t) => t.branch === "feat/ring");
const HEAD_NEWER = { "/r/.claude/worktrees/ring": 1e12 }; // the worktree's HEAD is newer than any run in these tests
const AG = (status) => [{ address: "t9", status, cwd: "/r/.claude/worktrees/ring" }];
test("Needs you shows the failed check on the asking run even with generic status text", () => {
  const reason = "the verify command failed: 1 failed (whole output: /tmp/verify.log)";
  const st = runs({ api: 3, runs: [{ card: "t_1", repo: "Me/R", clone: "/r", state: "waiting", branch: "feat/ring", kind: "sandboxed", run_state: "asking", actor: "human", text: "Waiting for you" }],
    blocked: [{ card: "wait", run_card: "t_1", block_kind: "needs_input", reason }],
    requests: [{ id: "q", kind: "question", run_card: "t_1", questions: [{ text: "The coder is blocked.\n\n" + reason }], choices: [["Stop the run"]] }] }, "files");
  const t = covTr({ requests: st.requests }, st.runs[0]);
  assert.equal(t.group, "needs");
  assert.ok(t.reason.includes(reason));
  assert.ok(t.requests[0].questions[0].text.includes(reason));
  assert.deepEqual(st.problems, []);
});
test("covered run: the run's own agent answers a question, so it is In progress (#426)", () => {
  const t = covTr({ prs: [OPEN], requests: [ASK] }, { runState: "asking", actor: "agent", state: "asking", text: "The run's own agent is answering a question" });
  assert.equal(t.group, "flight");
});
test("covered run: the coordinator reviews, so it is In progress (#427)", () => {
  assert.equal(covTr({ prs: [OPEN] }, { runState: "finished", actor: "coordinator", state: "finished" }).group, "flight");
});
test("covered run: actor human is Needs you", () => {
  assert.equal(covTr({}, { runState: "recommended", actor: "human" }).group, "needs");
  assert.equal(covTr({ agents: AG("working") }, { runState: "recommended", actor: "human" }).group, "needs");
});
test("covered run: a blocked terminal does not decide", () => {
  assert.equal(covTr({ agents: AG("blocked") }, { actor: "session" }).group, "flight");
});
test("covered run: live is Done and shown once (#428)", () => {
  const merged = { ...OPEN, state: "MERGED", mergedAt: "2026-11-02T00:00:00Z" };
  const t = covTr({ prs: [merged] }, { runState: "live", actor: "cleanup", state: "live", pr: merged.url });
  assert.equal(t.group, "done");
  const row = { repository: { name: "r", nameWithOwner: "me/r" }, number: 55, title: "Ring", url: merged.url, closedAt: "2026-11-02T00:00:00Z" };
  const g = homeGroups({ repos: [{ root: "/r", on: null, nwo: "me/r", tracks: [t], drafts: [] }], merged: [row], muster: {}, now: Date.parse("2026-11-02T12:00:00Z") });
  assert.deepEqual(g.flatMap((x) => x.items.map((i) => [x.key, i.pr?.url])).filter(([, u]) => u === merged.url), [["done", merged.url]]);
});
test("covered run: Done without a merged pull request does not say merged", () => {
  const now = Date.parse("2026-11-02T12:00:00Z");
  const t = covTr({ prs: [OPEN] }, { runState: "dismissed", actor: null, state: "dismissed", why: "dismissed by you" });
  assert.equal(t.group, "done");
  const meta = homeRow("done", t, now).meta;
  assert.ok(!meta.includes("merged") && meta.includes("dismissed by you"), meta);
  const m = { ...OPEN, state: "MERGED" };
  assert.ok(!homeRow("done", { ...t, pr: m }, now).meta.includes("merged")); // the engine's words, not the pull request's state
});
test("covered run: runLine prints the engine's text and adds no reviewed segment", () => {
  const text = "🟡 Your decision: PR #424 · Bean reviewed it · reviewed: merge · the check engine did not pass";
  const run = { ...COV, runState: "recommended", actor: "human", text };
  assert.deepEqual(runLine({ requests: [{ ...ASK, recommended: "merge" }], progress: { done: 0, total: 0 }, run: { ...run, tasks: null } }), ["sandboxed run", text]);
});
test("a run that is not covered keeps every old rule", () => {
  const tr = (over) => tracks(input({ root: "/r", nwo: "me/r", ...over })).find((t) => t.branch === "feat/ring");
  const nc = (r) => ({ ...r, runState: null, actor: null, why: null });
  assert.equal(tr({ runs: [nc(RUN)] }).group, "flight");
  assert.equal(tr({ runs: [nc({ ...RUN, state: "quiet" })], requests: [ASK] }).group, "needs");
  assert.equal(tr({ runs: [nc({ ...RUN, state: "waiting" })] }).group, "needs");
  assert.equal(tr({ runs: [nc({ ...RUN, state: "turn" })] }).group, "hold");
});
test("runLive and ownsTree of a covered run", () => {
  for (const actor of ["human", "session", "engine", "agent", "coordinator"]) assert.equal(runLive({ runState: "x", actor }), true, actor);
  for (const actor of [null, "cleanup"]) assert.equal(runLive({ runState: "x", actor }), false, String(actor));
  assert.equal(ownsTree({ runState: "releasing", actor: "engine" }, true), true);
  assert.equal(ownsTree({ runState: "merged", actor: "engine" }, true), false);
  assert.equal(ownsTree({ runState: "merged", actor: "cleanup", release: { state: "held", carriedBy: 5 } }, true), true);
  assert.equal(ownsTree({ runState: "working", actor: "session", release: { state: "deploying" } }, true), true);
});
const FA = { kind: "full-access", state: "working", runState: "working", actor: "session", why: "the agent is working", text: "" };
test("full access: runs keeps kind, and runLine starts with full access and prints the engine's words once", () => {
  assert.equal(runs({ api: 3, runs: [{ ...REL.runs[0], kind: "full-access" }], requests: [] }, "files").runs[0].kind, "full-access");
  assert.equal(runs({ api: 3, runs: [{ ...REL.runs[0], kind: undefined }], requests: [] }, "files").runs[0].kind, null);
  const t = covTr({}, { ...FA, tasks: { done: 1, total: 3 } });
  assert.deepEqual(runLine(t), ["full access", "the agent is working"]);
  assert.deepEqual(runLine(covTr({}, { ...FA, text: "Draft: 3 tasks" })), ["full access", "Draft: 3 tasks"]);
  assert.equal(runLine(covTr({}, { lockedIn: true })).at(0), "sandboxed run");
  assert.equal(runLine(covTr({}, { kind: null, lockedIn: false })).at(0), "not locked in");
});
test("full access: the actor decides the group whatever the terminal and pull request say", () => {
  const g = (actor, over = {}) => covTr({ prs: [OPEN], agents: AG("blocked") }, { ...FA, actor, ...over }).group;
  assert.equal(g("session"), "flight"); assert.equal(g("nobody", { runState: "idle" }), "flight");
  assert.equal(g("human", { runState: "ready" }), "needs");
  assert.equal(g("cleanup", { runState: "merged" }), "done"); assert.equal(g(null, { runState: "merged" }), "done");
});
test("full access: a run that wraps up has its own tone", () => {
  const tr = (runState, actor, kind = {}) => covTr({ prs: [OPEN] }, { ...FA, ...kind, runState, actor });
  for (const s of ["wrapping", "ready"]) {
    const t = tr(s, "nobody");
    assert.equal(t.group, "flight"); assert.equal(toneOf(t), "wrap");
    assert.equal(trackState(t).label, "Wrapping up"); assert.equal(trackState(t).headline, "Wrapping up");
  }
  assert.equal(toneOf(tr("ready", "human")), "you");
  assert.equal(toneOf(tr("working", "session")), "work"); assert.equal(toneOf(tr("quiet", "nobody")), "work");
  assert.equal(toneOf(tr("ready", "nobody", { kind: "sandboxed" })), "work");
  for (const runState of ["recommended", "merged"]) { // a request and a failed delivery keep it in Needs you: no wrap tone there
    const t = T5({ group: "needs", requests: [{ id: "a", kind: "build", actions: ["send-back"] }], run: { kind: "sandboxed", card: "t_w", runState, actor: "nobody", deliveries: [{ id: "q", phase: "failed" }] } });
    assert.equal(toneOf(t, "needs"), "you");
  }
});
test("full access: runLive for nobody, and a merged run's worktree may be removed", () => {
  assert.equal(runLive({ runState: "idle", actor: "nobody" }), true);
  assert.equal(ownsTree({ kind: "full-access", runState: "merged", actor: "cleanup" }, true), false);
});
test("full access: a ready run carries its Merge request", () => {
  const build = { ...ASK, kind: "build", actions: ["merge"], choices: [["Merge PR #7"]] };
  const t = covTr({ prs: [OPEN], requests: [build] }, { ...FA, runState: "ready", actor: "human" });
  assert.equal(t.group, "needs"); assert.deepEqual(t.requests, [build]); assert.equal(isMerge(t.requests[0], 0), true);
});
test("covered run in the state finished stays on its track", () => {
  const t = covTr({ prs: [OPEN] }, { runState: "finished", actor: "coordinator", state: "finished" });
  assert.notEqual(t.run, null); assert.equal(t.group, "flight");
  assert.equal(covTr({ prs: [], ages: HEAD_NEWER }, { runState: "live", actor: "cleanup", state: "finished" }).run, null);
});
test("covered run that ended (finished, nobody acts) keeps a track that has a pull request, and drops one with none", () => {
  const t = covTr({ prs: [OPEN] }, { runState: "finished", actor: null, state: "finished", pr: OPEN.url });
  assert.notEqual(t.run, null); assert.equal(t.group, "done");
  const reused = covTr({ ages: HEAD_NEWER }, { runState: "live", actor: "cleanup", state: "live", pr: "https://github.com/me/r/pull/9" }); // an earlier run on a reused branch name: HEAD is newer than the run
  assert.equal(reused.run, null); assert.equal(reused.merged, false);
});
test("covered run nobody acts on, its bot pull request in no list: the worktree keeps the run when HEAD is not newer than it", () => {
  const now = Date.parse("2026-11-06T12:00:00Z"), at = now / 1000 - 60, path = "/r/.claude/worktrees/nine", url = "https://github.com/o/r/pull/9";
  const track = (run) => tracks({ worktrees: [{ path, branch: "muster/9", main: false }], prs: [], ages: { [path]: at - 100 }, now, root: "/r", nwo: "o/r", runs: [{ ...COV, repo: "o/r", clone: "/r", branch: "muster/9", at, ...run }] })[0];
  const merged = track({ runState: "live", actor: "cleanup", pr: url });
  assert.equal(merged.run.branch, "muster/9"); assert.equal(merged.merged, true); assert.equal(merged.group, "done");
  const g = homeGroups({ repos: [{ root: "/r", on: null, nwo: "o/r", tracks: [merged], drafts: [] }], now, muster: { "": { runs: [merged.run], requests: [] } } });
  const items = g.flatMap((x) => x.items);
  assert.equal(items.length, 1); assert.ok(items[0].path);
  const stopped = track({ runState: "stopped", actor: null, pr: undefined });
  assert.notEqual(stopped.run, null); assert.equal(stopped.group, "done");
});
test("runs: worktree_own is true or false only when the status prints a boolean; an older engine that leaves it out gives null", () => {
  const own = (v) => runs({ api: 3, runs: [{ card: "t_1", branch: "feat/x", worktree_own: v }], requests: [] }, "files").runs[0].worktreeOwn;
  assert.equal(own(true), true); assert.equal(own(false), false); assert.equal(own(undefined), null); assert.equal(own("yes"), null);
});
test("a new worktree on a reused branch name is not the old run's: no run, no merged pull request, no Remove worktree (#504)", () => {
  const path = "/wt/forge/feat-x", url = "https://github.com/o/r/pull/9";
  const merged = Date.parse("2026-12-01T10:00:00Z") / 1000, now = Date.parse("2026-12-02T10:00:00Z");
  const oldRun = { backend: "files", card: "t_old", repo: "o/r", clone: "/r", branch: "feat/x", worktree: path, kind: "full-access", state: "live", runState: "live",
    actor: null, why: "live", text: "", pr: url, title: "X", at: merged + 3600, release: null, worktreeOwn: false }; // the engine touched the run after the merge
  const oldPr = { id: "PR_9", number: 9, url, state: "MERGED", headRefName: "feat/x", mergedAt: new Date(merged * 1000).toISOString(), body: "", title: "X" };
  const track = (head, run = oldRun) => tracks({ worktrees: [{ path: "/r", branch: "main", main: true }, { path, branch: "feat/x", main: false }],
    prs: [oldPr], runs: [run], requests: [], agents: [], ages: { [path]: head }, ahead: { [path]: 0 }, now, root: "/r", nwo: "o/r" })[0];
  for (const head of [merged, merged + 600]) { // HEAD is the old run's own squash commit; HEAD is a newer main tip, still older than the run's last activity
    const t = track(head);
    assert.equal(t.run, null, String(head)); assert.equal(t.pr, null); assert.equal(t.merged, false);
    assert.notEqual(t.group, "done"); assert.notEqual(nextStep(t).kind, "remove");
  }
  const mine = track(merged, { ...oldRun, worktreeOwn: true }); // the same facts, and the engine says the worktree is the run's
  assert.equal(mine.run.card, "t_old"); assert.equal(mine.pr.number, 9); assert.equal(mine.merged, true); assert.equal(nextStep(mine).kind, "remove");
  const older = track(merged, { ...oldRun, worktreeOwn: null }); // an engine older than worktree_own: today's rules, unchanged
  assert.equal(older.run.card, "t_old"); assert.equal(older.merged, true);
});
test("a disowned run with no pr of its own still disowns the merged pull request on its branch (#504)", () => {
  const path = "/wt/forge/feat-x", url = "https://github.com/o/r/pull/9", merged = Date.parse("2026-12-01T10:00:00Z") / 1000;
  const run = { backend: "files", card: "t_old", repo: "o/r", clone: "/r", branch: "feat/x", worktree: path, kind: "full-access", state: "merged", runState: "merged",
    actor: null, why: "merged", text: "", pr: null, title: "X", at: merged + 3600, release: null, worktreeOwn: false };
  const pr = { id: "PR_9", number: 9, url, state: "MERGED", headRefName: "feat/x", mergedAt: new Date(merged * 1000).toISOString(), body: "", title: "X" };
  const t = tracks({ worktrees: [{ path: "/r", branch: "main", main: true }, { path, branch: "feat/x", main: false }], prs: [pr], runs: [run], requests: [], agents: [],
    ages: { [path]: merged }, ahead: { [path]: 0 }, now: merged * 1000 + 86400000, root: "/r", nwo: "o/r" })[0];
  assert.equal(t.run, null); assert.equal(t.pr, null); assert.equal(t.merged, false); assert.notEqual(nextStep(t).kind, "remove");
});
test("runLive: a run whose agent is or may be at work owns its worktree; ended, turn, reviewed and finished do not", () => {
  for (const state of ["working", "quiet", "launched", "waiting"]) assert.equal(runLive({ state, blocked: null }), true, state);
  for (const state of ["ended", "turn", "reviewed", "finished"]) assert.equal(runLive({ state, blocked: null }), false, state);
  assert.equal(runLive({ state: "ended", blocked: "launch failed" }), true); assert.equal(runLive(null), false);
});
test("runLine: sandboxed run or not locked in, the task, the step or role, the engine's text, the recommendation", () => {
  const bare = { requests: [], progress: { done: 0, total: 0 } };
  assert.equal(runLine({ ...bare, run: RUN }).join(" · "), "sandboxed run · task 1 of 4 · coder · Working · last activity 2 min ago");
  assert.equal(runLine({ ...bare, run: { ...RUN, role: "debugger", step: null, tasks: null } }).join(" · "), "sandboxed run · debugger · Working · last activity 2 min ago");
  assert.equal(runLine({ ...bare, run: { ...RUN, state: "waiting", text: "🟡 Your decision: question · since 14:02", tasks: { done: 2, total: 5 } } }).join(" · "), "sandboxed run · task 3 of 5 · 🟡 Your decision: question · since 14:02");
  assert.equal(runLine({ ...bare, run: { ...RUN, tasks: null, blocked: "launch failed at pane: no window" } }).join(" · "), "sandboxed run · blocked: launch failed at pane: no window · Working · last activity 2 min ago"); // blocked follows the first segment and the step is dropped
  assert.equal(runLine({ ...bare, run: { ...RUN, lockedIn: false, step: null, tasks: null, state: "waiting", text: "🟡 Your decision: PR #214 · since 14:02" }, requests: [{ ...ASK, kind: "build", recommended: "merge" }] }).join(" · "), "not locked in · 🟡 Your decision: PR #214 · since 14:02 · reviewed: merge");
});
test("no engine: tracks, homeGroups and homeRow give the same result with runs absent, null or empty", () => {
  const plain = tracks(input()).map(({ run, requests, ...t }) => t);
  for (const over of [{ runs: null }, { runs: [], requests: [] }]) assert.deepEqual(tracks(input(over)).map(({ run, requests, ...t }) => t), plain);
  const repos = [{ root: "/r", on: null, nwo: "me/r", tracks: tracks(input()), drafts: [] }];
  assert.deepEqual(homeGroups({ repos, muster: {}, now: 1e12 }), homeGroups({ repos, now: 1e12 }));
  for (const g of homeGroups({ repos })) for (const it of g.items) assert.equal("requests" in homeRow(g.key, it), false);
});
test("homeGroups and homeRow with runs: a run no track shows is a row of its own, an older run on a shown branch is not; its draft is hidden", () => {
  const repos = [{ root: "/r", on: null, nwo: "me/r", tracks: tracks(input({ root: "/r", nwo: "me/r", runs: [RUN] })), drafts: [{ slug: "ring", design: "docs/decisions/2026-11-01-ring.md", plan: null }] }];
  const stray = { ...RUN, card: "t_9", repo: "me/far", clone: "/far", branch: "fix/far", state: "waiting", text: "Your decision: question", tasks: null, step: null, title: "Far" };
  const g = homeGroups({ repos, muster: { "": { runs: [{ ...RUN, card: "t_0", at: 1 }, RUN, stray, { ...stray, card: "t_7", at: 1 }, { ...stray, card: "t_8", branch: "fix/gone", state: "merged" }], requests: [{ ...ASK, run_card: "t_9" }] } } });
  const needs = g.find((x) => x.key === "needs").items, flight = g.find((x) => x.key === "flight").items;
  assert.deepEqual(needs.map((i) => [i.path, i.run.card, i.repo, i.root]), [[null, "t_9", "far", null]]);
  assert.deepEqual(flight.filter((i) => i.run || i.draft).map((i) => i.run?.card), ["t_1"]); assert.equal(flight[0].run.card, "t_1");
  const row = homeRow("needs", needs[0], 1e12);
  assert.deepEqual([row.key, row.title, row.meta, row.requests.length], ["run::t_9", "Far", "far · sandboxed run · Your decision: question", 1]);
  const fl = homeRow("flight", flight[0], 1e12);
  assert.equal(fl.meta, "r · sandboxed run · task 2 of 2 · coder · Working · last activity 2 min ago");
});
test("homeGroups: a draft with a run is hidden when its plan's header names another branch", () => {
  const plan = "docs/plans/2026-11-01-other.md", t = { ...tracks(input({ root: "/r", nwo: "me/r", runs: [RUN] })).find((x) => x.run), plan };
  const rows = (d) => homeGroups({ repos: [{ root: "/r", on: null, nwo: "me/r", tracks: [t], drafts: [{ slug: "other", design: null, plan: d }] }] }).flatMap((g) => g.items).filter((i) => i.draft).length;
  assert.equal(rows(plan), 0); assert.equal(rows("docs/plans/2026-11-02-other.md"), 1);
});
test("homeGroups: a stray run whose PR is merged is not a row, and the PR shows once under Done", () => {
  const now = Date.parse("2026-11-29T00:00:00Z"), pr = "https://github.com/me/far/pull/117";
  const stray = { ...RUN, card: "t_9", repo: "me/far", clone: "/far", branch: "fix/far", state: "blocked", pr };
  const mergedRows = [{ repository: { name: "far", nameWithOwner: "me/far" }, number: 117, title: "Far", url: pr, closedAt: "2026-11-28T00:00:00Z" }];
  const lanes = (merged) => homeGroups({ repos: [], merged, now, muster: { "": { runs: [stray, { ...stray, card: "t_8", branch: "fix/two", state: "ended", pr: "x/other" }], requests: [] } } });
  const g = lanes(mergedRows), all = g.flatMap((x) => x.items);
  assert.deepEqual(all.filter((i) => i.run).map((i) => i.run.card), ["t_8"]); // the other run's PR is not known as merged: today's behaviour
  assert.deepEqual(g.find((x) => x.key === "done").items.map((i) => i.pr.url), [pr]);
  assert.deepEqual(lanes([]).flatMap((x) => x.items).filter((i) => i.run).map((i) => i.run.card).sort(), ["t_8", "t_9"]); // no merged data: kept
});
test("tracks: a merged run, or a run of another PR, does not claim a new track on a reused branch name", () => {
  const tr = (over) => tracks(input({ root: "/r", nwo: "me/r", ...over })).find((t) => t.branch === "feat/ring");
  assert.equal(tr({ runs: [{ ...RUN, state: "merged", pr: "u/1" }] }).run, null);
  assert.equal(tr({ runs: [{ ...RUN, pr: "u/1" }] }).run, null); // the track's own PR is another url
  assert.equal(tr({ runs: [{ ...RUN, pr: input().prs[0].url }] }).run.card, "t_1");
  assert.equal(tr({ runs: [{ ...RUN, pr: "u/1" }], prs: [] }).run.card, "t_1"); // no PR on the track: nothing to compare
});
test("tracks: a renamed repository's run keeps its worktree by pull request number", () => {
  const n = input().prs[0].number, tr = (pr) => tracks(input({ root: "/r", nwo: "me/r", runs: [{ ...RUN, pr }] })).find((t) => t.branch === "feat/ring");
  assert.equal(tr(`https://github.com/old/x/pull/${n}`).run.card, "t_1");
  assert.equal(tr(`https://github.com/old/x/pull/${n + 1}`).run, null);
});
test("words a person reads: Home never says ad hoc, supervised, walled or grade", () => {
  for (const f of ["model.js", "load.js", "actions.js"]) assert.doesNotMatch(readFileSync(new URL(`./${f}`, import.meta.url), "utf8"), /\b(ad[ -]hoc|supervised|walled|grades?)\b/i, f); // "sandboxed" is no longer retired: it is the window's label (decide-together design)
});

test("Start: who can start a run, and the repo's preselected answer", () => {
  for (const kind of ["claude", "codex", "pi", "omp"]) assert.equal(canStartRun({ muster: true, kind }), true);
  for (const no of [{ muster: false, kind: "claude" }, { muster: false, kind: "omp" }, { muster: true, kind: "gemini" }, { muster: true, kind: null }]) assert.equal(canStartRun(no), false);
  assert.equal(buildWith("# dev loop\nrouting: on\nbuild-with: sandboxed\n"), "sandboxed"); assert.equal(buildWith("build-with: full-access"), "full-access"); assert.equal(buildWith("build-with: to" + "gether"), null);
  assert.equal(buildWith("build-with: sandboxed please\n"), null); assert.equal(buildWith("build-with: walled\n"), null); assert.equal(buildWith(null), null);
});

test("model.js and load.js keep starts from an issue or a brief on /forge:start", () => {
  const model = readFileSync(new URL("./model.js", import.meta.url), "utf8");
  assert.doesNotMatch(model, /export (const|function) (startsFrom|handOffGap|docFor|HAND_OVER)\b/);
  assert.equal((readFileSync(new URL("./load.js", import.meta.url), "utf8").match(/startArgs\(/g) ?? []).length, 2); // Full access and Sandboxed
});

test("Start: the modes, the answer picked first, the line under Sandboxed, what Start sends to /forge:start", () => {
  assert.deepEqual(MODES, [["ask", "Ask me", "It asks you each question."],
    ["auto", "Auto: small choices", "It takes the usual answer for small questions. The design and the merge stay yours."],
    ["yolo", "Yolo: everything", "It also merges when the tests and the review pass."]]);
  assert.equal(wayOf(null, buildWith("build-with: sandboxed\n")), "sandboxed"); assert.equal(wayOf(null, buildWith("build-with: full-access\n")), "full-access");
  assert.equal(wayOf(null, null), "full-access"); assert.equal(wayOf("full-access", "sandboxed"), "full-access");
  assert.equal(modeFor(null, null), "ask"); assert.equal(modeFor(null, "auto"), "auto"); assert.equal(modeFor("ask", "yolo"), "ask");
  assert.equal(modeFor(null, modeOf("routing: on\nmode: yolo\n")), "yolo"); assert.equal(modeFor(null, modeOf("mode: always\n")), "ask");
  const bug = { number: 184, title: "Orchestrator answers twice", labels: [{ name: "bug" }] }, feat = { number: 179, title: "Show the mode in Home", labels: [] };
  assert.equal(sandboxedLine({ issue: bug }), "#184 is a bug. It finds the cause, then asks you: fix it, record engine check facts, or dismiss it.");
  for (const issue of [feat, null]) assert.equal(sandboxedLine({ issue }), "It writes the design with you in a tab first. After your yes, it builds sandboxed.");
  assert.equal(sandboxedLine({ draft: { slug: "x", plan: "docs/plans/2026-12-01-x.md", design: "docs/decisions/2026-12-01-x.md" } }), "It starts from the plan docs/plans/2026-12-01-x.md.");
  assert.equal(sandboxedLine({ draft: { slug: "x", plan: null, design: "docs/decisions/2026-12-01-x.md" } }), "It starts from the approved design docs/decisions/2026-12-01-x.md.");
  assert.equal(startArgs({ issue: bug, mode: "auto" }), "#184 --mode auto --build-with full-access --build-in current-session");
  assert.equal(startArgs({ issue: bug, mode: "yolo", agent: "codex" }), "#184 --mode yolo --sandboxed --agent codex");
  assert.equal(startArgs({ title: "Fix login", brief: " the brief ", alsoIssue: true, mode: "ask" }), "Fix login\n\nthe brief\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls.\n\n--mode ask --build-with full-access --build-in current-session");
  assert.equal(startArgs({ title: "Fix login", mode: "auto", agent: "claude" }), "Fix login\n\n--mode auto --sandboxed --agent claude");
  assert.equal(startArgs({ title: "Fix it", brief: "Now", alsoIssue: true, mode: "auto", pictures: ["/t/a.png", "/t/b.jpg"] }), "Fix it\n\nNow\n\nPicture: /t/a.png\nPicture: /t/b.jpg\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls.\n\n--mode auto --build-with full-access --build-in current-session");
  assert.equal(startArgs({ issue: { number: 7 }, mode: "ask", pictures: ["/t/a.png"] }), "#7\n\nPicture: /t/a.png\n\n--mode ask --build-with full-access --build-in current-session");
  assert.equal(taskFor("claude", "start", startArgs({ issue: bug, mode: "auto", agent: "claude" })), "/forge:start #184 --mode auto --sandboxed --agent claude");
});

test("Start: the choice, and an agent that cannot run sandboxed", () => {
  const on = { muster: true, startKind: "claude" };
  const sandboxed = { offer: true, key: "sandboxed", refused: false }, fullAccess = { offer: true, key: "full-access", refused: false };
  const refused = { offer: false, key: "full-access", refused: true }, only = { offer: false, key: "full-access", refused: false };
  assert.deepEqual(startWay({ ...on, kind: "claude", line: "sandboxed" }), sandboxed);
  assert.deepEqual(startWay({ ...on, kind: "claude" }), fullAccess);
  assert.deepEqual(startWay({ ...on, kind: "claude", pick: "full-access", line: "sandboxed" }), fullAccess);
  assert.deepEqual(startWay({ ...on, kind: "claude", pick: "sandboxed" }), sandboxed);
  assert.deepEqual(startWay({ ...on, kind: "gemini", line: "sandboxed" }), refused);
  assert.deepEqual(startWay({ ...on, kind: "gemini", pick: "sandboxed" }), refused);
  assert.deepEqual(startWay({ ...on, kind: "gemini", pick: "full-access", line: "sandboxed" }), only);
  // The Start button's own agent cannot run sandboxed: no question is drawn, so nothing is refused.
  assert.deepEqual(startWay({ muster: true, startKind: "gemini", kind: "claude", line: "sandboxed" }), fullAccess);
  assert.deepEqual(startWay({ muster: true, startKind: "gemini", kind: "gemini", line: "sandboxed" }), only);
  for (const no of [{ muster: false, kind: "claude" }, { muster: undefined, kind: "claude" }, { muster: false, kind: null }])
    assert.deepEqual(startWay({ startKind: "claude", line: "sandboxed", ...no }), only);
  assert.match(REFUSED, /^That agent cannot start a run yet\. Pick another agent, or another place\.$/);
});

test("a run start's launch arguments: one shape per start", () => {
  const base = { root: "/r", branch: "feat/x", title: "X", kind: "claude" }, head = ["launch", "--cwd", "/r", "--branch", "feat/x", "--title=X"];
  assert.deepEqual(runArgv({ ...base, from: "design", file: "docs/decisions/x.md" }), [...head, "--design", "docs/decisions/x.md", "--agent", "claude"]);
  assert.deepEqual(runArgv({ ...base, from: "plan", file: "docs/plans/x.md", issue: 42 }), [...head, "--plan", "docs/plans/x.md", "--agent", "claude", "--issue", "42"]);
  assert.deepEqual(runArgv({ ...base, from: "job", file: "/tmp/b.md", verify: " node --test show/*.test.mjs " }), [...head, "--brief", "/tmp/b.md", "--role", "coder", "--verify=node --test show/*.test.mjs", "--agent", "claude"]);
  assert.deepEqual(runArgv({ ...base, from: "bug", file: "/tmp/b.md" }), [...head, "--bug", "/tmp/b.md", "--agent", "claude"]);
  assert.deepEqual(runArgv({ ...base, from: "design", file: "docs/decisions/x.md", mode: "auto" }), [...head, "--design", "docs/decisions/x.md", "--agent", "claude", "--mode", "auto"]);
  assert.equal(runArgv({ ...base, from: "job", file: "/tmp/b.md", verify: "t", mode: "yolo" }).includes("--mode"), false);
  assert.equal(runArgv({ ...base, from: "plan", file: "docs/plans/x.md", mode: "ask" }).includes("--mode"), false);
  assert.equal(modeOf("routing: on\nmode: yolo\n"), "yolo"); assert.equal(modeOf("mode: auto"), "auto");
  for (const m of ["auto", "yolo"]) assert.equal(neverAsks("claude", m), true);
  for (const [k, m] of [["claude", "ask"], ["claude", null], ["pi", "yolo"], ["codex", "auto"]]) assert.equal(neverAsks(k, m), false); // #880
  for (const t of ["mode: yolo please", "mode: always", "mode: always\nmode: yolo", null]) assert.equal(modeOf(t), null); // the first line decides, as in the skills and the hook
});

test("a draft's run start: the branch its plan names, else feat/<slug>", () => {
  assert.equal(draftBranch("# Plan: X\n\n**Branch:** `fix/lens-cap`\n", "lens-cap"), "fix/lens-cap");
  assert.equal(draftBranch("Branch: `deps/bump-node`", "x"), "deps/bump-node");
  assert.equal(draftBranch("**Branch:** `Feature/Bad Name`", "lens-cap"), "feat/lens-cap");
  assert.equal(draftBranch(null, "lens-cap"), "feat/lens-cap");
  assert.equal(draftBranch(null, "My_Feature v2"), "feat/my_feature-v2"); // the engine's branch rule takes lowercase only
  assert.equal(draftBranch(null, "---"), "feat/work"); // nothing usable is left: the same name as branchFor
  assert.equal(draftBranch(null, "日本語"), "feat/work");
});

const NEED = { kind: "design-needed", run_card: "t_1", card: "t_2", repo: "o/r", issue: 12, title: "Add export" };
test("design needed: only that review kind is kept, and it is a Needs-you row that hides the issue's Up-next row", () => {
  const st = runs({ api: 3, runs: [], requests: [], reviews: [NEED, { kind: "build", run_card: "t_3", card: "t_3" }, { kind: "design-needed", card: "t_4" }] }, "files");
  assert.deepEqual(st.needed, [{ backend: "files", kind: "design-needed", card: "t_2", run_card: "t_1", repo: "o/r", issue: 12, title: "Add export", reason: "" }]);
  assert.deepEqual(musterView({ files: { ...st, has: [] } }).needed, st.needed);
  const repos = [{ root: "/c/r", on: null, nwo: "o/r", tracks: [] }];
  const assigned = [{ repository: { name: "r", nameWithOwner: "o/r" }, number: 12, title: "Add export", url: "u", labels: [], createdAt: "2026-11-01T00:00:00Z" }];
  const g = homeGroups({ repos, assigned, muster: { "": { runs: [], requests: [], needed: st.needed } } });
  const [it] = g.find((x) => x.key === "needs").items;
  assert.equal(g.find((x) => x.key === "planned").items.length, 0);
  assert.deepEqual(homeRow("needs", it), { key: "needed::o/r#12", lane: "needs", title: "Add export", meta: "r · needs a design before it can be built", url: "https://github.com/o/r/issues/12" });
  assert.equal(it.root, "/c/r");
});
test("start needed: the row says why no Sandboxed run can start, and its button starts the issue with Full access", () => {
  const row = { kind: "start-needed", run_card: "t_9", card: "t_9", repo: "o/r", issue: 541, title: "Fix the label parser", reason: "omp cannot be shut in on Orca" };
  const st = runs({ api: 3, runs: [], requests: [], reviews: [row] }, "files");
  assert.deepEqual(st.needed, [{ backend: "files", kind: "start-needed", card: "t_9", run_card: "t_9", repo: "o/r", issue: 541, title: "Fix the label parser", reason: "omp cannot be shut in on Orca" }]);
  const g = homeGroups({ repos: [{ root: "/c/r", on: null, nwo: "o/r", tracks: [] }], assigned: [], muster: { "": { runs: [], requests: [], needed: st.needed } } });
  const [it] = g.find((x) => x.key === "needs").items;
  assert.equal(homeRow("needs", it).meta, "r · omp cannot be shut in on Orca");
  assert.deepEqual(designStep(it), { label: "Start it with Full access", task: { skill: "start", args: "#541 --build-with full-access --build-in current-session" } });
  assert.equal(designStep({ needed: { ...st.needed[0], kind: "design-needed" } }).label, "Write the design");
});
test("problems: a well-formed entry is kept as the engine says it, a malformed one is dropped", () => {
  const good = { card: "t_1", kind: "failing", text: "gh tick keeps failing", at: 5 };
  const st = runs({ api: 3, runs: [], requests: [], problems: [good, { kind: "failing", text: "no card" }, { card: "t_2", text: 7 }] }, "files");
  assert.deepEqual(st.problems, [{ backend: "files", ...good }]);
  assert.deepEqual(musterView({ files: { ...st, has: [] } }).problems, st.problems);
  assert.deepEqual(runs({ api: 3, runs: [], requests: [] }, "files").problems, []);
});

const KEPT = { id: "k".repeat(16), kind: "cleanup", run_card: "t_1", run: { repo: "o/forge", branch: "fix/label" }, questions: [{ header: "Workspace kept", text: "2 uncommitted or untracked files: a.py, b.py in fix/label", multi: false, options: [{ label: "Back up and remove", description: "Archive the run, back up the files, remove the workspace" }, { label: "Keep it", description: "Do not ask again" }] }], choices: [["Back up and remove", "Keep it"]], actions: null, recommended: null, card: null, tool: null, checks: null, release: null };
test("cleanup: a kept workspace is a Needs-you row of its own, with the request's choices, and its run's row does not carry it", () => {
  const st = runs({ api: 3, runs: [{ card: "t_1", repo: "o/forge", clone: "/c/forge", branch: "fix/label", state: "working" }], requests: [KEPT] }, "files");
  assert.deepEqual(st.requests.map((q) => [q.id, q.kind, q.run_card, q.repo]), [[KEPT.id, "cleanup", "t_1", "o/forge"]]);
  const g = homeGroups({ repos: [], muster: { "": st } });
  const row = homeRow("needs", g.find((x) => x.key === "needs").items.find((it) => it.cleanup));
  assert.deepEqual(row, { key: `cleanup::${KEPT.id}`, lane: "needs", title: "Workspace kept in forge", meta: "2 uncommitted or untracked files: a.py, b.py in fix/label", url: null, requests: [st.requests[0]] });
  const own = g.flatMap((x) => x.items).find((it) => it.run?.card === "t_1");
  assert.deepEqual(own.requests, []); assert.deepEqual(homeRow("flight", own).requests, []); // no run row shows its buttons
  assert.deepEqual(tracks(input({ root: "/r", nwo: "me/r", runs: [RUN], requests: [{ ...st.requests[0] }] })).find((t) => t.branch === "feat/ring").requests, []);
  const q = row.requests[0];
  assert.deepEqual(q.choices[0].map((label) => answerArgv(q, { picks: [label] }).argv), [["decisions", "answer", KEPT.id, "--choice=Back up and remove"], ["decisions", "answer", KEPT.id, "--choice=Keep it"]]);
  assert.equal(confirmOf(q, 0, null), "Back up and remove? The run is archived, and its workspace is removed after a backup.");
  assert.equal(confirmOf(q, 1, null), null);
  assert.equal(confirmOf({ ...q, kind: "question" }, 0, null), null); // only a cleanup request asks for that label
});
test("cleanup: a request with no run is still a row, with no repository in its title; another machine's says which; only a cleanup request may have no run", () => {
  const st = runs({ api: 3, runs: [], requests: [{ ...KEPT, run_card: null, run: null }, { ...KEPT, id: null }, { ...KEPT, id: "q".repeat(16), kind: "question", run_card: null }] }, "files");
  assert.deepEqual(st.requests.map((q) => [q.id, q.run_card, q.repo]), [[KEPT.id, null, null]]);
  const g = homeGroups({ repos: [], muster: { mini: st } });
  const row = homeRow("needs", g.find((x) => x.key === "needs").items[0]);
  assert.equal(row.key, `cleanup:mini:${KEPT.id}`); assert.equal(row.title, "Workspace kept @ mini"); assert.equal(row.meta, KEPT.questions[0].text);
});

test("design needed: a status with no reviews, and no engine at all, change nothing", () => {
  assert.deepEqual(runs({ api: 3, runs: [], requests: [] }, "files").needed, []);
  const repos = [{ root: "/c/r", on: null, nwo: "o/r", tracks: [] }];
  assert.deepEqual(homeGroups({ repos, muster: { "": { runs: [], requests: [] } } }), homeGroups({ repos }));
});
test("design needed: only an unmerged track that closes the issue replaces the row, not one that mentions it", () => {
  const muster = { "": { runs: [], requests: [], needed: [{ ...NEED, repo: "O/R" }] } };
  const rows = ({ body = "", designText = "", state = "OPEN" }) => {
    const ts = tracks({ root: "/c/r", worktrees: [{ path: "/w/x", branch: "feat/x" }], docs: { "/w/x": { designText } },
      prs: [slimPr({ number: 1, url: "u/1", headRefName: "feat/x", state, mergedAt: state === "MERGED" ? "2026-11-02T00:00:00Z" : null, body })] });
    return homeGroups({ repos: [{ root: "/c/r", on: null, nwo: "o/r", tracks: ts }], muster }).find((x) => x.key === "needs").items.filter((it) => it.needed).length;
  };
  assert.equal(rows({ body: "Closes #3. Out of scope: export is #12." }), 1);
  assert.equal(rows({ designText: "Export is deferred to #12.\nIssue #12 stays out of scope." }), 1);
  for (const body of ["Closes #12", "This fixes: #12.", "- [x] T1 done\nResolved #12"]) assert.equal(rows({ body }), 0, body);
  for (const designText of ["Issue: #12 · branch `feat/x`", "**Issue:** #12", "From issue #12.", "Issue #12 (from PR #8)."]) assert.equal(rows({ designText }), 0, designText);
  for (const text of ["This will not close #12.", "This does not fix #12", "Doesn't resolve #12.", "Not in this PR: fix #12", "Issue #12, deferred to later.", "Issue #12 (out of scope).", "Issue #12. Deferred.", "- Issue #12"]) {
    assert.equal(rows({ body: text }), 1, text);
    assert.equal(rows({ designText: text }), 1, text);
  }
  for (const body of ["This PR closes #12.", "Closes #3, closes #12", "See #7. Fixes #12", "Part of #7, closes #12"]) assert.equal(rows({ body }), 0, body);
  for (const designText of ["- **Issue:** #12", "- Issue: #12"]) assert.equal(rows({ designText }), 0, designText);
  assert.equal(rows({ body: "Closes #12", state: "MERGED" }), 1); // a merged track's body files issues for findings not fixed that must stay startable
});
test("design needed: the design is asked to name its issue, in the form that later replaces the row", () => {
  const args = designArgs(12);
  assert.match(args, / --build-in current-session$/);
  assert.match(args, /^issue #12\b/);
  assert.deepEqual(closed(/"([^"]+)"/.exec(args)[1]), [12]);
});

const REL = fx("status/release.json");
test("release: runs keeps the release of a run and of a request, and null when there is none", () => {
  const st = runs(REL, "files");
  assert.deepEqual(st.runs.map((r) => r.release?.state ?? null), ["held", "deploying", "live", "deploying"]);
  assert.equal(st.runs[1].release.deploy, "https://github.com/o/r/actions/runs/55");
  assert.deepEqual(st.requests.map((q) => q.release?.ask ?? null), ["waiting", "not-live", "not-live"]);
  assert.deepEqual(st.requests.at(-1).choices, [["Roll back", "Record it", "Dismiss it"]]);
  assert.equal(runs({ api: 3, runs: [{ ...REL.runs[0], release: undefined }], requests: [] }, "files").runs[0].release, null);
});
test("release: a Full access run's merged pull request is drawn by its release, in the engine's words", () => {
  const held = runs(REL, "files").runs.find((r) => r.kind === "full-access");
  assert.equal(held.worktreePresence, "unavailable");
  assert.match(runLine({ run: held }).join(" · "), /following the deploy.*Worktree unavailable/);
  const run = { ...held, worktreePresence: "available", worktreeOwn: true };
  assert.deepEqual(runLine({ run }), ["full access", "🚀 PR #12 released to production · following the deploy"]);
  for (const [runState, actor, lane] of [["merged", "human", "needs"], ["releasing", "engine", "done"], ["live", "cleanup", "done"], ["not-live", "human", "needs"], ["not-live", null, "done"], ["not-released", null, "done"]]) {
    const muster = { "": { runs: [{ ...run, runState, actor, at: Date.now() / 1000 }], requests: [] } };
    const { items } = homeGroups({ muster }).find((g) => g.key === lane);
    assert.deepEqual(items.map((t) => t.run.card), [run.card], `${runState} ${actor}`);
  }
});
test("release: a merged track with an open request needs you, deploying and live ones stay in Done", () => {
  const tr = (over) => tracks(input({ root: "/r", nwo: "me/r", prs: [{ ...input().prs[0], state: "MERGED" }], ...over })).find((t) => t.branch === "feat/ring");
  assert.equal(tr({ runs: [{ ...RUN, state: "held" }], requests: [{ ...ASK, release: { ask: "waiting" } }] }).group, "needs");
  assert.equal(tr({ runs: [{ ...RUN, state: "deploying" }] }).group, "done");
  assert.equal(tr({ runs: [{ ...RUN, state: "live" }] }).group, "done");
  assert.equal(tr({ runs: [{ ...RUN, state: "waiting" }] }).group, "done"); // phase 4's rule stands: merged, and nothing is asked
  assert.deepEqual(["held", "deploying", "live", "released", "not-live", "rolled-back", "merged", "x"].map(releaseWord), ["held for later", "deploying", "live", "released", "not live", "rolled back", "waiting for release", null]);
});
test("a carried release stays in Done with its PR and no removal step", () => {
  const text = "Awaiting release with PR #6";
  const [run] = runs({ api: 3, runs: [{ card: "t_5", repo: "me/r", clone: "/r", branch: "feat/fast", worktree: "/w/fast",
    kind: "full-access", state: "merged", run_state: "merged", actor: "cleanup", why: text, text, updated_at: 1e9,
    release: { state: "held", carried_by: 6 } }] }, "files").runs;
  const [[lane, row]] = mergedHome({ worktree: true, run });
  assert.equal(lane, "done");
  assert.doesNotMatch(row.meta, /held for later/);
  assert.match(row.meta, /Awaiting release with PR #6/);
  assert.equal(rowAction({ key: lane }, { item: { ...homeItem(null, true, run, []), requests: [] } }).step.kind, "tab");
});
test("release: a Done row says live, held or rolled back, by the run whose pull request it is", () => {
  const url = "https://github.com/me/r/pull/5", repos = [{ root: "/r", on: null, nwo: "me/r", tracks: [] }];
  const merged = [{ repository: { name: "r", nameWithOwner: "me/r" }, number: 5, title: "Faster list", url, closedAt: new Date(1e12 - 3600e3).toISOString() }];
  const run = { ...RUN, card: "t_5", branch: "feat/fast", state: "live", pr: url, release: { branch: "production", state: "live", deploy: null } };
  const g = homeGroups({ repos, merged, now: 1e12, muster: { "": { runs: [run], requests: [] } } });
  assert.equal(g.find((x) => x.key === "flight").items.length, 0); // a settled run with no request is not a row of its own
  assert.equal(homeRow("done", g.find((x) => x.key === "done").items[0], 1e12).meta, "r · merged 1h · live");
  const asked = homeGroups({ repos, merged, now: 1e12, muster: { "": { runs: [{ ...run, state: "waiting", release: { ...run.release, state: "held" } }], requests: [{ ...ASK, run_card: "t_5", release: { ask: "waiting" } }] } } });
  assert.equal(asked.find((x) => x.key === "needs").items[0].run.card, "t_5");
  assert.equal(asked.find((x) => x.key === "done").items.length, 0); // the same pull request is not drawn twice
  assert.deepEqual(homeGroups({ repos, merged, now: 1e12 }), homeGroups({ repos, merged, now: 1e12, muster: {} })); // no engine: nothing changes
});
test("release: a run row links to its deploy while it deploys or is not live, and to its pull request otherwise", () => {
  const it = (state, deploy) => ({ path: null, pr: null, repo: "r", on: null, agents: [], requests: [], run: { ...RUN, state, pr: "https://github.com/me/r/pull/5", release: { branch: "production", state, deploy } } });
  const row = homeRow("done", it("deploying", "https://github.com/me/r/actions/runs/55"), 1e12);
  assert.equal(row.url, "https://github.com/me/r/actions/runs/55");
  assert.equal(row.urlLabel, "Open deploy");
  assert.equal(homeRow("needs", it("not-live", "https://github.com/me/r/actions/runs/55"), 1e12).urlLabel, "Open deploy");
  const live = homeRow("done", { ...it("live", "https://github.com/me/r/actions/runs/55"), pr: { url: "https://github.com/me/r/pull/5" } }, 1e12);
  assert.equal(live.url, "https://github.com/me/r/pull/5");
  assert.equal("urlLabel" in live, false);
  const plain = homeRow("flight", it("deploying", null), 1e12);
  assert.equal(plain.url, "https://github.com/me/r/pull/5");
  assert.equal("urlLabel" in plain, false);
});
// A merged PR #5 as Home sees it: tracks() read from the repo, with its worktree or without, plus the gh search row and the engine's run.
// The item of a release row, as homeGroups makes it.
const homeItem = (row, worktree, run, changes) => ({ path: worktree ? "/w/fast" : null, branch: "feat/fast", group: "needs", merged: true, agents: [], issues: [4], plan: "p.md", progress: { done: 2, total: 2 }, pr: { number: 5, url: "u", state: "MERGED" }, reason: `full access · ${run.text}`, at: 1, run, requests: [{ ...ASK, run_card: "t_5", release: { ask: "release", branch: "production", changes } }] });
const mergedHome = ({ worktree = false, run = {}, requests = [] }) => {
  const url = "https://github.com/me/r/pull/5", at = new Date(1e12 - 3600e3).toISOString();
  const ts = tracks({ root: "/r", nwo: "me/r", now: 1e12, worktrees: [{ path: "/r", branch: "main", main: true }, ...(worktree ? [{ path: "/w/fast", branch: "feat/fast", main: false }] : [])],
    prs: [{ number: 5, title: "Faster list", body: "", url, state: "MERGED", headRefName: "feat/fast", mergedAt: at }], runs: [{ ...RUN, card: "t_5", branch: "feat/fast", pr: url, ...run }], requests });
  const groups = homeGroups({ repos: [{ root: "/r", on: null, nwo: "me/r", tracks: ts }], now: 1e12,
    merged: [{ repository: { name: "r", nameWithOwner: "me/r" }, number: 5, title: "Faster list", url, closedAt: at }],
    muster: { "": { runs: [{ ...RUN, card: "t_5", branch: "feat/fast", pr: url, ...run }], requests } } });
  return groups.flatMap((g) => g.items.map((it) => [g.key, homeRow(g.key, it, 1e12)]));
};
test("release: a Done row keeps its word whether the worktree is there or gone, and when the engine calls the run merged", () => {
  for (const worktree of [false, true]) {
    for (const [state, release] of [["live", "live"], ["held", "held"], ["rolled-back", "rolled-back"], ["merged", "released"], ["merged", "unreleased"]]) {
      const rows = mergedHome({ worktree, run: { state, release: { branch: "production", state: release, deploy: null } } });
      assert.deepEqual(rows.map(([lane, r]) => [lane, r.meta]), [["done", `r · merged 1h · ${releaseWord(release)}`]], `${release}, worktree ${worktree}`);
    }
    const rows = mergedHome({ worktree, run: { state: "unreleased", release: { branch: "production", state: "unreleased", deploy: null } } });
    assert.deepEqual(rows.map(([lane]) => lane), ["done"], `unreleased run, worktree ${worktree}`);
  }
});
test("release: a merged PR with no worktree is one row: Needs you for a release request, Done for a leftover build request", () => {
  const run = { state: "waiting", release: { branch: "production", state: "held", deploy: null } };
  const asked = mergedHome({ run, requests: [{ ...ASK, run_card: "t_5", release: { ask: "waiting" } }] });
  assert.deepEqual(asked.map(([lane]) => lane), ["needs"]);
  for (const worktree of [false, true]) { // the engine gives a build request `release: {ask: "merge"}` in a repo with release rules, `null` in one without
    for (const release of [null, { ask: "merge", branch: "main" }]) {
      const leftover = mergedHome({ worktree, run: { state: "waiting", release: null }, requests: [{ ...ASK, run_card: "t_5", kind: "build", release }] });
      assert.deepEqual(leftover.map(([lane]) => lane), ["done"], `${release?.ask}, worktree ${worktree}`);
    }
  }
});
test("release: a release request with several changes names them all", () => {
  const run = { state: "waiting", title: "Faster list", release: { branch: "production", state: "held", deploy: null } };
  const changes = [{ number: null, title: "Ruff in CI for the engine (#394) (#399)", sha: "11dad1bbdb" }, { number: null, title: "Blame skips the engine lint cleanup (#400) (#403)", sha: "9e1a40c6f7" }, { number: 404, title: "A check for a test defined twice in one engine test file", sha: "d599b669" }];
  const rel = (ask, cs) => mergedHome({ run, requests: [{ ...ASK, run_card: "t_5", release: { ask, branch: "production", ...(cs ? { changes: cs } : {}) } }] });
  const rows = rel("waiting", changes);
  assert.equal(rows.length, 1);
  assert.equal(rows[0][0], "needs");
  assert.equal(rows[0][1].title, "Release 3 changes to production");
  assert.equal(rows[0][1].meta, "R · held for later · 11dad1b Ruff in CI for the engine (#394) (#399) · 9e1a40c Blame skips the engine lint cleanup (#400) (#403) · PR #404 A check for a test defined twice in one engine test file");
  const one = rel("waiting", [changes[2]])[0][1], none = rel("waiting")[0][1];
  assert.equal(none.title, "Faster list");
  assert.deepEqual([one.title, one.meta], [none.title, none.meta]);
  assert.ok(rows[0][1].meta.includes("held for later"));
  assert.equal(rel("release", changes.slice(0, 2))[0][1].title, "Release 2 changes to production");
});
test("release: the row of a release with several changes says nothing of the one run that asks (#915)", () => {
  const changes = [{ number: 3, title: "One", sha: "a".repeat(40) }, { number: null, title: "Two", sha: "b".repeat(40) }, { number: 5, title: "Faster list", sha: "c".repeat(40) }], activity = { end: 1, work: [1] };
  const run = { kind: "full-access", runState: "merged", actor: "human", why: null, text: "PR #5 merged · the release is your decision", worktree: "/w/fast", worktreeOwn: true, activity, release: { branch: "production", state: "asked", deploy: null } };
  const row = (cs, worktree = true) => mergedHome({ worktree, run, requests: [{ ...ASK, run_card: "t_5", release: { ask: "release", branch: "production", changes: cs } }] })[0][1];
  for (const worktree of [true, false]) {
    const r = row(changes, worktree); r.item = homeItem(r, worktree, run, changes);
    const t = trackFacts("needs", r);
    assert.deepEqual([r.title, r.url], ["Release 3 changes to production", null]);
    assert.deepEqual([t.branch, t.pr, t.issue, t.plan, t.activity, t.runs], [null, null, null, null, null, { where: null, model: null }]);
    assert.equal(t.line, "#3, bbbbbbb, #5 · the release is your decision"); assert.deepEqual([t.status, t.phase], [{ group: "needs", sub: "release" }, { at: 5, word: "Release" }]);
    const own = trackFacts("needs", r, { own: true }); // its run's Track page
    assert.deepEqual([own.branch, own.pr.number, own.activity], ["feat/fast", 5, activity]);
  }
  const one = row([changes[2]]); one.item = homeItem(one, true, run, [changes[2]]);
  const t = trackFacts("needs", one); // one change: the row is that change
  assert.deepEqual([one.title, t.branch, t.pr.number, t.activity], ["Faster list", "feat/fast", 5, activity]);
});
test("accepted release is Done and owns its worktree until Live", () => {
  for (const [state, actor, releaseState, lane] of [["releasing", "engine", "merged", "done"], ["releasing", "engine", "deploying", "done"], ["live", "cleanup", "live", "done"]]) {
    const run = { kind: "full-access", runState: state, actor, text: "PR #5 · waiting for release", worktree: "/w/fast", worktreeOwn: true, release: { state: releaseState } };
    const [[group, row]] = mergedHome({ run });
    assert.equal(group, lane);
    row.item = homeItem(row, true, run, []);
    const facts = trackFacts(group, row);
    assert.equal(facts.phase.at, 5);
    assert.ok(facts.line);
    assert.equal(ownsTree(run, true), state === "releasing");
  }
});
test("release: a not-live run that asks reads waiting, and its row still links to the deploy", () => {
  const deploy = "https://github.com/me/r/actions/runs/55";
  const [[lane, row]] = mergedHome({ run: { state: "waiting", release: { branch: "production", state: "not-live", deploy } }, requests: [{ ...ASK, run_card: "t_5", release: { ask: "not-live" } }] });
  assert.deepEqual([lane, row.url, row.urlLabel], ["needs", deploy, "Open deploy"]);
});
test("ownsTree: a merged run keeps its worktree only while it deploys, so Home offers no Remove worktree there", () => {
  const run = (state) => ({ ...RUN, state });
  assert.equal(ownsTree(run("deploying"), true), true);
  for (const state of ["waiting", "working", "live", "held", "rolled-back", "finished"]) assert.equal(ownsTree(run(state), true), false, state);
  for (const state of ["working", "waiting", "deploying"]) assert.equal(ownsTree(run(state), false), true, state);
  assert.equal(ownsTree(run("finished"), false), false);
  assert.equal(ownsTree(null, true), false);
});

test("archivable: only a blocked run with nothing asked and no release pending; the archive argv names its id", () => {
  const r = (state, extra = {}) => ({ backend: "files", state, card: "t_1", blocked: "the session ended", ...extra });
  for (const s of ["ended", "launched", "turn", "quiet"]) assert.equal(archivable(r(s)), true, s);
  for (const s of ["ended", "turn", "reviewed", "quiet", "finished"]) assert.equal(archivable(r(s, { blocked: null })), false, s); // not blocked: cleanup retires it, or it is still going
  assert.equal(archivable(r("ended"), [{ id: "r1" }]), false); // an open request keeps its run
  assert.equal(archivable(r("ended", { release: { state: "merged" } })), false);
  assert.equal(archivable(r("ended", { release: { state: "live" } })), true);
  assert.equal(archivable(null), false);
  // a Full access run whose agent's session ended (#662): no agent is left to take a Reply, so the person may end the run
  const ended = { card: "t_fa", state: "ended-session", runState: "ended-session", kind: "full-access", blocked: null };
  assert.equal(archivable(ended), true);
  assert.equal(archivable(ended, [{ id: "r1" }]), false);
  assert.equal(archivable({ ...ended, release: { state: "merged" } }), false);
  for (const s of ["waiting", "working", "idle", "quiet", "asking", "ready"]) assert.equal(archivable({ ...ended, state: s, runState: s }), false, s); // an agent may still be there
});

test("retryable: only a run whose launch failed, with nothing asked; the argv names its id", () => {
  const r = (runState, extra = {}) => ({ card: "t_1", state: "ended", runState, blocked: "the launch failed", ...extra });
  assert.equal(retryable(r("launch-failed")), true);
  for (const s of ["working", "stopped", "finished-skipped", "asking", "launching", "", null]) assert.equal(retryable(r(s)), false, String(s));
  assert.equal(retryable(r("launch-failed"), [{ id: "r1" }]), false); // an open request keeps its run: it has Answer
  assert.equal(retryable({ card: "t_1", state: "launch-failed", blocked: "x" }), false); // a record with no run_state: the engine's state table does not cover it
  assert.equal(retryable(null), false);
  assert.deepEqual(retryArgv({ card: "t_1" }), ["recover", "t_1", "--background"]);
  assert.deepEqual(RETRY, { label: "Try again", tip: "Start this run's launch again", done: "The launch is being tried again. Home will show its outcome.", refused: "That launch cannot be tried again now.", running: "That launch is being tried again now. Wait for it.", failed: "Try again failed" });
});

test("labelNames: every label of an issue, in its own order", () => {
  assert.deepEqual(labelNames({ labels: [{ name: "bug" }, { name: "ready-for-agent" }] }), ["bug", "ready-for-agent"]);
  assert.deepEqual(labelNames({ labels: ["bug", { name: "" }, null] }), ["bug"]);
  assert.deepEqual(labelNames({}), []);
  assert.deepEqual(labelNames(null), []);
});

test("withLabels: keeps the issues that have every picked label", () => {
  const a = { number: 1, labels: [{ name: "bug" }, { name: "ready-for-agent" }] }, b = { number: 2, labels: [{ name: "bug" }] }, c = { number: 3, labels: [] };
  assert.deepEqual(withLabels([a, b, c], []), [a, b, c]);
  assert.deepEqual(withLabels([a, b, c], ["bug"]), [a, b]);
  assert.deepEqual(withLabels([a, b, c], ["bug", "ready-for-agent"]), [a]);
  assert.deepEqual(withLabels([a, b, c], ["wontfix"]), []);
});

test("labelCounts: each label with its count, most used first, then by name", () => {
  const issues = [{ labels: [{ name: "bug" }, { name: "ready-for-agent" }] }, { labels: [{ name: "bug" }, { name: "bug" }] }, { labels: [{ name: "enhancement" }] }, { labels: [] }];
  assert.deepEqual(labelCounts(issues), [["bug", 2], ["enhancement", 1], ["ready-for-agent", 1]]);
  assert.deepEqual(labelCounts([]), []);
});

test("backlogRow: the meta shows every label", () => {
  const now = 1_000_000_000_000, createdAt = new Date(now - 5 * 86400000).toISOString();
  assert.equal(backlogRow({ number: 9, title: "t", url: "u", labels: [{ name: "bug" }, { name: "ready-for-agent" }], createdAt }, now).meta, "bug · ready-for-agent · 5d");
  assert.equal(backlogRow({ number: 9, title: "t", url: "u", labels: [{ name: "enhancement" }], createdAt }, now).meta, "enhancement · 5d");
  assert.equal(backlogRow({ number: 9, title: "[p2] t", url: "u", labels: [], createdAt }, now).meta, "agent · 5d");
  assert.equal(backlogRow({ number: 9, title: "t", url: "u", labels: [], createdAt }, now).meta, "5d");
});

import { draftArgs, nextStep, draftStep, designStep, designArgs as designArgs5, nextLabel as nextLabel5 } from "./model.js";
test("draftArgs, draftStep, designStep", () => {
  assert.equal(draftArgs({ design: "docs/decisions/a.md", plan: null }), "docs/decisions/a.md");
  const p = "docs/decisions/a.md — the plan docs/plans/a.md is already written: skip authoring and go straight to the build";
  assert.equal(draftArgs({ design: "docs/decisions/a.md", plan: "docs/plans/a.md" }), p);
  assert.equal(draftArgs({ design: "docs/decisions/a.md", plan: null }, "auto"), "docs/decisions/a.md --mode auto --build-with full-access --build-in current-session");
  assert.ok(draftArgs({ design: null, plan: "docs/plans/a.md" }).startsWith("docs/plans/a.md"));
  assert.equal(draftStep({ plan: "p", design: "d" }).label, "Dispatch");
  assert.equal(draftStep({ plan: null, design: "d" }).label, "Plan");
  assert.deepEqual(designStep({ needed: { issue: 7 } }).task, { skill: "brainstorm", args: designArgs5(7) });
});
test("nextStep: pr, focus, remove, agent", () => {
  assert.deepEqual(nextStep({ path: null, pr: { url: "u" } }), { kind: "pr", label: "Open PR", url: "u" });
  const t = (o) => ({ path: "/w", branch: "feat/x", agents: [], merged: false, pr: null, design: null, plan: null, ...o });
  let s = nextStep(t({ agents: [{ status: "blocked", address: "t1" }] }));
  assert.equal(s.kind, "focus"); assert.equal(s.label, "Open agent"); assert.equal(s.address, "t1");
  assert.equal(nextStep(t({ agents: [{ status: "working", address: "t1" }] })).label, "Open agent");
  const m = t({ merged: true }); s = nextStep(m);
  assert.deepEqual(s, { kind: "remove", label: "Remove worktree" });
  const live = { kind: "full-access", backend: "files", runState: "live", actor: "cleanup" }, relay = (status) => ({ status, address: "r1", mux: "relay" });
  assert.deepEqual(nextStep(t({ merged: true, run: live, agents: [relay("blocked")] })), { kind: "remove", label: "Remove worktree", waiting: true });
  assert.equal(nextStep(t({ merged: true, run: live, agents: [relay("blocked"), { status: "done", address: "t1", mux: "herdr-app" }] })).kind, "remove");
  for (const o of [{ agents: [relay("blocked"), relay("working")] }, { agents: [relay("blocked"), { status: "unknown", address: "t9", mux: "tmux" }] }, { agents: [{ status: "blocked", address: "t1", mux: "herdr-app" }] }, { agents: [relay("blocked")], run: null }, { agents: [relay("blocked")], merged: false }])
    assert.equal(nextStep(t({ merged: true, run: live, ...o })).kind, "focus", JSON.stringify(o));
  s = nextStep(t({})); assert.equal(s.kind, "agent"); assert.equal(s.label, nextLabel5(t({}))); assert.deepEqual(s.task, { skill: "start", args: "--build-in current-session" });
});


test("a run whose PR is in the merged list leaves In progress, even past Done's window (an ended session is not settled)", () => {
  const run = { backend: "files", card: "t_1", repo: "o/r", clone: "/r", branch: "muster/696", state: "ended", text: "Session ended", pr: "https://github.com/o/r/pull/697", at: 1, tasks: null, blocked: null, release: null };
  const row = { repository: { name: "r", nameWithOwner: "o/r" }, number: 697, title: "Bug", url: run.pr, closedAt: "2026-12-07T18:13:19Z", run: true };
  const muster = { "": { runs: [run], requests: [] } }, lane = (g, k) => g.find((x) => x.key === k).items;
  const day1 = homeGroups({ merged: [row], muster, now: Date.parse("2026-12-08T16:00:00Z") });
  assert.deepEqual(lane(day1, "flight"), []);
  assert.deepEqual(lane(day1, "done").map((t) => t.pr.url), [run.pr]);
  const day30 = homeGroups({ merged: [row], muster, now: Date.parse("2027-01-06T16:00:00Z") });
  assert.deepEqual([lane(day30, "flight"), lane(day30, "done")], [[], []]);
  assert.equal(lane(homeGroups({ muster, now: Date.parse("2026-12-08T16:00:00Z") }), "flight").length, 1); // without the row: the bug this guards
});
import { askKey } from "./model.js";
test("a settled run whose PR url changed (repository rename) leaves In progress, and its merged row shows once in Done", () => {
  const run = { backend: "files", card: "t_1", repo: "new/x", clone: "/r", branch: "muster/5", state: "ended", text: "", pr: "https://github.com/old/x/pull/5", at: 1, tasks: null, blocked: null, release: null };
  const row = { repository: { name: "x", nameWithOwner: "new/x" }, id: "PR_5", card: "t_1", number: 5, title: "Bug", url: "https://github.com/new/x/pull/5", closedAt: "2026-12-07T18:13:19Z", run: true };
  const g = homeGroups({ merged: [row], muster: { "": { runs: [run], requests: [] } }, now: Date.parse("2026-12-08T16:00:00Z") }), lane = (k) => g.find((x) => x.key === k).items;
  assert.deepEqual(lane("flight"), []);
  assert.deepEqual(lane("done").map((t) => t.pr.url), [row.url]);
});
test("homeGroups: a renamed repository's Done row shows the run's release word, once, and drops the gone worktree's PR-only row", () => {
  const run = { backend: "files", card: "t_1", repo: "new/x", clone: "/r", branch: "muster/5", state: "ended", text: "", pr: "https://github.com/old/x/pull/5", at: 1, tasks: null, blocked: null, release: { state: "not-live" } };
  const row = { repository: { name: "x", nameWithOwner: "new/x" }, id: "PR_5", card: "t_1", number: 5, title: "Bug", url: "https://github.com/new/x/pull/5", closedAt: "2026-12-07T18:13:19Z", run: true };
  const muster = { "": { runs: [run], requests: [] } }, now = Date.parse("2026-12-08T16:00:00Z"), done = (g) => g.find((x) => x.key === "done").items;
  const a = done(homeGroups({ merged: [row], muster, now }));
  assert.deepEqual(a.map((t) => [t.pr.url, t.release]), [[row.url, "not-live"]]);
  const own = { path: null, branch: "muster/5", pr: { ...row, state: "CLOSED" }, merged: false, group: "done", at: 1, issues: [], agents: [], slug: "5", run: null };
  const b = done(homeGroups({ repos: [{ root: "/r", on: null, nwo: "new/x", tracks: [own] }], merged: [row], muster, now }));
  assert.deepEqual(b.map((t) => [t.pr.url, t.release]), [[row.url, "not-live"]]);
  const live = { ...run, state: "working", release: null };
  const c = homeGroups({ repos: [{ root: "/r", on: null, nwo: "new/x", tracks: [own] }], muster: { "": { runs: [live], requests: [] } }, now });
  assert.deepEqual(c.find((x) => x.key === "done").items, []); // the run's own row shows it
  assert.equal(c.find((x) => x.key === "flight").items.length, 1);
});
test("homeGroups: a pull request of another repository with the same number is not the run's", () => {
  const run = { backend: "files", card: "t_1", repo: "a/x", clone: "/a", branch: "muster/5", state: "working", text: "", pr: "https://github.com/a/x/pull/5", at: 1, tasks: null, blocked: null, release: { state: "live" } };
  const own = { path: null, branch: "other", pr: { id: "PR_B", number: 5, title: "B", url: "https://github.com/b/y/pull/5", state: "MERGED" }, merged: true, group: "done", at: 1, issues: [], agents: [], slug: "o", run: null };
  const g = homeGroups({ repos: [{ root: "/b", on: null, nwo: "b/y", tracks: [own] }], muster: { "": { runs: [run], requests: [] } }, now: 1e12 });
  const done = g.find((x) => x.key === "done").items;
  assert.deepEqual(done.map((t) => [t.pr.url, t.release]), [[own.pr.url, null]]);
  const ended = { ...run, state: "ended" }, h = homeGroups({ repos: [{ root: "/b", on: null, nwo: "b/y", tracks: [own] }], muster: { "": { runs: [ended], requests: [] } }, now: 1e12 });
  assert.equal(h.find((x) => x.key === "done").items[0].release, null);
});
test("homeGroups: a muster-only run row takes the clone that made the run, not the first clone of the repository", () => {
  const run = { backend: "files", card: "t_1", repo: "o/x", clone: "/b", branch: "muster/5", state: "working", text: "", pr: null, at: 1, tasks: null, blocked: null, release: null };
  const g = homeGroups({ repos: [{ root: "/a", on: null, nwo: "o/x", tracks: [] }, { root: "/b", on: null, nwo: "o/x", tracks: [] }], muster: { "": { runs: [run], requests: [] } }, now: 1e12 });
  assert.equal(g.find((x) => x.key === "flight").items[0].root, "/b");
});
test("homeRow: two clones' rows of one run have different keys", () => {
  const it = { repo: "forge", path: "/w/x", slug: "x", at: 0, run: { ...FA, card: "t_1", backend: "files" } };
  assert.notEqual(homeRow("flight", { ...it, root: "/a" }, 1e12).key, homeRow("flight", { ...it, root: "/b" }, 1e12).key);
  assert.equal(homeRow("flight", { ...it, root: "/a" }, 1e12).key, homeRow("flight", { ...it, root: "/a", path: null }, 1e12).key);
});
test("samePr: two cards for one pull request fall through to the node id, then the url", () => {
  assert.equal(samePr({ card: "t_1", id: "PR_1", url: "a" }, { card: "t_2", id: "PR_1", url: "b" }), true);
  assert.equal(samePr({ card: "t_1", id: "PR_1", url: "a" }, { card: "t_2", id: "PR_2", url: "a" }), false);
  assert.equal(samePr({ card: "t_1", url: "a" }, { card: "t_2", url: "a" }), true);
  assert.equal(samePr({ card: "t_1", url: "a" }, { card: "t_1", url: "b" }), true);
});
test("homeRow: a run's row keeps its key when its worktree path goes", () => {
  const it = { repo: "forge", path: "/w/x", slug: "x", at: 0, run: { ...FA, card: "t_1", backend: "files" } };
  assert.equal(homeRow("flight", it, 1e12).key, "run::t_1");
  assert.equal(homeRow("flight", { ...it, path: null }, 1e12).key, "run::t_1");
});
test("askKey: the open Answer block follows its run to the row's new key, and stays put otherwise", () => {
  const before = [{ key: "t::/wt/a", run: { card: "t_1" } }, { key: "t::/wt/b", run: null }], after = [{ key: "run::t_1", run: { card: "t_1" } }, { key: "t::/wt/b", run: null }];
  assert.equal(askKey("t::/wt/a", "t_1", before), "t::/wt/a");
  assert.equal(askKey("t::/wt/a", "t_1", after), "run::t_1"); // cleanup removed the worktree after the merge
  assert.equal(askKey("t::/wt/a", "t_1", [after[1]]), "t::/wt/a"); // the run left the lists: the result line still shows by itself
  assert.equal(askKey("rail", "t_1", after), "rail");
  assert.equal(askKey(null, "t_1", after), null);
  assert.equal(askKey("t::/wt/a", null, after), "t::/wt/a");
});

test("reply: runs reads it, replyArgv builds the command, homeRow offers it on a files run only", () => {
  const rs = (v) => runs({ api: 3, runs: [{ ...REL.runs[0], ...(v === undefined ? {} : { reply: v }) }], requests: [] }, "files").runs[0].reply;
  assert.equal(rs(true), true); assert.equal(rs(false), false); assert.equal(rs(undefined), false); assert.equal(rs("true"), false);
  const row = (over, lane = "flight") => homeRow(lane, { repo: "forge", path: "/w/x", slug: "x", at: 0, run: { ...FA, card: "t_1", backend: "files", reply: true, ...over } }, 1e12);
  assert.equal(row({}).reply, "t_1"); assert.equal(row({ reply: false }).reply, null);
  assert.equal(row({}, "done").reply == null, true);
  assert.deepEqual(row({ reply: false, replyWhy: "No inbox." }).noReply, { card: "t_1", why: "No inbox." });
  assert.equal(row({ reply: false }).noReply, null); assert.equal(row({ replyWhy: "No inbox." }).noReply, null);
});

test("reply_why: a bounded string on the run and its chat, nothing else", () => {
  const why = "This agent has no inbox. Restart this agent.";
  const r = (v, c) => runs({ api: 3, runs: [{ ...REL.runs[0], reply: false, reply_why: v, chat: { id: "s1", agent: "pi", reply: false, reply_why: c } }], requests: [] }, "files").runs[0];
  assert.equal(r(why, why).replyWhy, why); assert.equal(r(why, why).chat.replyWhy, why);
  assert.equal(r("x".repeat(500), 5).replyWhy.length, 200); assert.equal(r("x".repeat(500), 5).chat.replyWhy, null);
  for (const v of [5, "", null, undefined, {}]) assert.equal(r(v, v).replyWhy, null);
});

test("chat: runs reads it, the argv builders take a session", () => {
  const ch = (v) => runs({ api: 3, runs: [{ ...REL.runs[0], ...(v === undefined ? {} : { chat: v }) }], requests: [] }, "files").runs[0].chat;
  assert.deepEqual(ch({ id: "s1", agent: "claude", lines: true, interrupt: 1, more: 1 }), { id: "s1", agent: "claude", lines: true, interrupt: false, state: "idle", reply: null, replyWhy: null });
  assert.deepEqual([true, false, 1].map((reply) => ch({ id: "s1", agent: "claude", reply }).reply), [true, false, null]);
  assert.deepEqual(["working", "blocked", "idle", "asking", 7].map((state) => ch({ id: "s1", agent: "claude", state }).state), ["working", "blocked", "idle", "idle", "idle"]);
  for (const v of [null, undefined, "yes", { agent: "claude" }, { id: "s1" }]) assert.equal(ch(v), null);
  const run = { card: "t_1" };
  assert.deepEqual(interruptArgv(run), { argv: ["interrupt", "t_1"] });
  assert.deepEqual(interruptArgv(run, "s1"), { argv: ["interrupt", "t_1", "--session=s1"] });
  assert.deepEqual(replyArgv(run, " hi "), { argv: ["reply", "t_1", "--text=hi"] });
  assert.deepEqual(replyArgv(run, "hi", null, ""), { argv: ["reply", "t_1", "--text=hi", "--expect-ask="] });
  assert.deepEqual(replyArgv(run, "hi", "s1"), { argv: ["reply", "t_1", "--text=hi", "--session=s1"] });
  assert.deepEqual(replyArgv(run, "hi", "s1", null, ["/p/a.png", "/p/b.png"]), { argv: ["reply", "t_1", "--text=hi", "--session=s1", "--image=/p/a.png", "--image=/p/b.png"] });
  assert.deepEqual(replyArgv(run, " ", null, null, ["/p/a.png"]), { argv: ["reply", "t_1", "--text=", "--image=/p/a.png"] });
  assert.deepEqual(replyArgv(run, " "), { error: "Type a message first." });
});

test("approve: runs reads it, approveArgv builds the command", () => {
  const ap = (v) => runs({ api: 3, runs: [{ ...REL.runs[0], ...(v === undefined ? {} : { approve: v }) }], requests: [] }, "files").runs[0].approve;
  assert.deepEqual(ap({ text: "Bash: touch x", id: "s1", more: 1 }), { text: "Bash: touch x", id: "s1" });
  for (const v of [null, undefined, "yes", { text: "Bash: touch x" }]) assert.equal(ap(v), null);
  const run = { card: "t_1", approve: { text: "t", id: "s1" } };
  assert.deepEqual(approveArgv(run, { allow: true }), { argv: ["approve", "t_1", "--expect=s1", "--allow"] });
  assert.deepEqual(approveArgv(run, { deny: true, message: " no " }), { argv: ["approve", "t_1", "--expect=s1", "--deny", "--message=no"] });
  assert.deepEqual(approveArgv(run, {}), { error: "Allow or deny." });
});

test("engine answer: merged follows the covered run's state, not the pull request list", () => {
  const OP = { ...OPEN, number: 5 };
  assert.equal(covTr({ prs: [OP] }, { runState: "merged", actor: "cleanup", state: "merged", pr: OP.url }).merged, true);
  const m = { ...OP, state: "MERGED", mergedAt: "2026-11-01T00:00:00Z" };
  assert.equal(covTr({ prs: [m] }, { runState: "recommended", actor: "human", state: "waiting", pr: OP.url }).merged, false);
});
test("engine answer: chip prints a covered run's state over merged", () => {
  const t = covTr({}, { runState: "live", actor: "cleanup", state: "live" });
  assert.equal(chip({ ...t, agents: [], merged: true }), "live");
});
test("engine answer: a Done row prints the engine's words and the held word", () => {
  const now = Date.parse("2026-11-02T12:00:00Z"), pr = { url: "u", number: 5, state: "MERGED" };
  const it = (why) => ({ repo: "r", pr, at: now / 1000, release: why === "live" ? "live" : null, run: { ...COV, runState: why, actor: "cleanup", why } });
  assert.ok(homeRow("done", it("merged"), now).meta.includes("merged"));
  const live = homeRow("done", it("live"), now).meta;
  assert.ok(live.includes("live") && !live.includes("merged"), live);
  assert.equal(live.split("live").length - 1, 1, live); // the engine's why and the release word are both "live": said once
  const held = homeRow("needs", { repo: "r", run: { ...COV, runState: "recommended", actor: "human", release: { branch: "production", state: "held", deploy: null } }, requests: [], progress: { done: 0, total: 0 } }, now).meta;
  assert.ok(held.includes("held for later"), held);
});
test("engine answer: homeGroups draws a merged covered run from the engine alone", () => {
  const now = Date.parse("2026-11-06T12:00:00Z"), url = "https://github.com/o/r/pull/9";
  const run = { ...COV, repo: "o/r", clone: "/nowhere", branch: "muster/9", runState: "merged", actor: "cleanup", pr: url, title: "Fix it", at: now / 1000 - 60, release: { branch: "production", state: "live", deploy: null } };
  const g = (r, extra = {}) => homeGroups({ repos: [], now, ...extra, muster: { "": { runs: [r], requests: extra.requests ?? [] } } });
  const items = g(run).flatMap((x) => x.items);
  assert.equal(items.length, 1);
  assert.equal(g(run).find((x) => x.key === "done").items.length, 1);
  const row = homeRow("done", items[0], now);
  assert.deepEqual([row.title, row.url], ["Fix it", url]);
  assert.ok(row.meta.includes(releaseWord("live")), row.meta);
  assert.equal(g({ ...run, at: now / 1000 - DONE_WINDOW_MS / 1000 - 60 }).flatMap((x) => x.items).length, 0);
  assert.equal(g({ ...run, runState: "gone", actor: null }).flatMap((x) => x.items).length, 0);
});
test("engine answer: a merged covered run with an open question is under Needs you, though its pull request is in the merged rows", () => {
  const now = Date.parse("2026-11-06T12:00:00Z"), url = "https://github.com/o/r/pull/9";
  const run = { ...COV, repo: "o/r", clone: "/nowhere", branch: "muster/9", runState: "merged", actor: "human", pr: url, title: "Fix it", at: now / 1000 - 60 };
  const merged = [{ repository: { name: "r", nameWithOwner: "o/r" }, number: 9, title: "Fix it", url, closedAt: "2026-11-06T00:00:00Z" }];
  const g = homeGroups({ repos: [], merged, now, muster: { "": { runs: [run], requests: [{ ...ASK, run_card: run.card }] } } });
  assert.deepEqual(g.find((x) => x.key === "needs").items.map((i) => i.run.card), [run.card]);
});
test("engine answer: a draft of the same slug is still drawn beside a covered run nobody acts on", () => {
  const t = covTr({ ages: HEAD_NEWER }, { runState: "live", actor: null, state: "live" });
  const g = homeGroups({ repos: [{ root: "/r", on: null, nwo: "me/r", tracks: [{ ...t, run: { ...t.run, actor: null } }], drafts: [{ slug: t.slug, design: null, plan: null }] }] });
  assert.equal(g.flatMap((x) => x.items).filter((i) => i.draft).length, 1);
});

import { modelFor, withModel, modelsOf, noModels, pickValue, pickedModel } from "./model.js";
test("modelFor: Claude takes the name, codex, pi and omp their line, anything else nothing", () => {
  const text = "mode: yolo\ncodex-models: haiku=gpt-6-luna opus=gpt-6.2-sol\nomp-models: sonnet=openai/x\npi-models: haiku=\n";
  assert.equal(modelFor("claude", "haiku", null), "haiku");
  assert.equal(modelFor("codex", "haiku", text), "gpt-6-luna");
  assert.equal(modelFor("omp", "haiku", text), null); // a line with no haiku
  assert.equal(modelFor("pi", "haiku", text), null); // an empty entry
  assert.equal(modelFor("pi", "haiku", "pi-models: haiku=a/b\npi-models: haiku=c/d"), "a/b"); // the first line decides
  assert.equal(modelFor("codex", "haiku", null), null);
  assert.equal(modelFor("claude-alt", "haiku", text), null);
});
test("modelsOf: Claude its four names, the others their line without provider, in MODEL_NAMES order", () => {
  const kind = (key, run = [key]) => ({ key, name: key, run });
  assert.deepEqual(modelsOf(kind("claude"), null), ["haiku", "sonnet", "opus", "fable"].map((name) => ({ name, label: name, model: name })));
  assert.deepEqual(modelsOf(kind("omp"), "omp-models: opus=openai-codex/gpt-6.2-sol haiku=openai-codex/gpt-6-luna\n"), [{ name: "haiku", label: "gpt-6-luna", model: "openai-codex/gpt-6-luna" }, { name: "opus", label: "gpt-6.2-sol", model: "openai-codex/gpt-6.2-sol" }]);
  assert.deepEqual(modelsOf(kind("pi"), "omp-models: haiku=x\n"), []);
  assert.deepEqual(modelsOf(kind("claude-alt"), "omp-models: haiku=x\n"), []);
  // #735: a command that withModel would pass on as it is offers no model, and the page says why
  const own = kind("claude", ["ollama", "launch", "claude"]);
  assert.deepEqual(modelsOf(own, null), []); assert.equal(withModel(own.run, "opus"), own.run);
  assert.equal(noModels(own, ""), "claude takes no model from Home: its command starts with ollama.");
  assert.equal(noModels(kind("pi"), ""), "pi has no pi-models line in .claude/dev-loop.md.");
  assert.equal(noModels(kind("pi"), null), "The dev-loop file could not be read."); // #736: not "no line"
});
test("pickedModel: a name starts the model the page showed, or nothing (#737)", () => {
  const codex = { key: "codex", name: "Codex", run: ["codex"] }, was = "codex-models: opus=x/gpt-6.2-sol\n", [m] = modelsOf(codex, was);
  assert.equal(pickValue(m), "opus:x/gpt-6.2-sol");
  assert.deepEqual(pickedModel(codex, pickValue(m), was), { name: "opus" });
  assert.match(pickedModel(codex, pickValue(m), "codex-models: opus=x/other\n").refused, /opus is now x\/other for Codex, not the model the page showed\. Nothing started/);
  assert.match(pickedModel(codex, pickValue(m), "").refused, /Codex has no model opus now/);
  assert.match(pickedModel(codex, "opus", was).refused, /from an older page/); // a value with no model is never taken on trust
  assert.match(pickedModel(codex, pickValue(m), null).refused, /could not be read/); // not "has no model"
  assert.deepEqual(pickedModel({ key: "claude", name: "Claude Code", run: ["claude"] }, "opus:opus", null), { name: "opus" }); // Claude needs no file
});
test("withModel: one model in the command, and the run it was given is unchanged", () => {
  assert.deepEqual(withModel(["claude"], "haiku"), ["claude", "--model", "haiku"]);
  assert.deepEqual(withModel(["codex", "--no-daemon", "-m", "a"], "b"), ["codex", "--no-daemon", "--model", "b"]);
  assert.deepEqual(withModel(["codex", "--model=a", "--yolo"], "b"), ["codex", "--yolo", "--model", "b"]);
  assert.deepEqual(withModel(["codex", "-ma", "--yolo"], "b"), ["codex", "--yolo", "--model", "b"]);
  const run = ["pi", "--provider", "p", "--model", "a"];
  assert.deepEqual(withModel(run, "q/b"), ["pi", "--model", "q/b"]); assert.equal(run.length, 5);
  assert.equal(withModel(run, null), run);
  assert.deepEqual(withModel(["/opt/bin/claude"], "haiku"), ["/opt/bin/claude", "--model", "haiku"]);
  for (const own of [["ollama", "launch", "claude", "--model", "x"], ["python3", "-m", "wrapper"]]) assert.equal(withModel(own, "haiku"), own); // a wrapper is the person's own
});

// --- what each screen shows (Task 5) ---
const T5 = (over = {}) => ({ path: "/w/a", branch: "feat/a", slug: "a", design: null, plan: null, pr: null, run: null, agents: [], issues: [], at: 0, ahead: 0, merged: false, requests: [], group: "hold", progress: { done: 0, total: 0 }, reason: "no agent", ...over });
test("toneOf: one tone for each group, a blocked run first, and the lane's tone for an item with no group", () => {
  assert.deepEqual(["needs", "flight", "done", "hold"].map((group) => toneOf(T5({ group }))), ["you", "work", "done", "idle"]);
  assert.equal(toneOf(T5({ group: "needs", run: { blocked: "setup failed" } })), "stop");
  assert.deepEqual(["needs", "flight", "done", "planned", null].map((k) => toneOf({ cleanup: {} }, k)), ["you", "work", "done", "idle", "idle"]);
});
test("statusOf: what a row in Needs you waits for, and which one wins when two hold", () => {
  const sub = (over) => { const s = statusOf(T5({ group: "needs", ...over })); assert.equal(s.group, "needs"); return s.sub; };
  const release = { kind: "question", release: { ask: "waiting" } }, merge = { kind: "build", actions: ["merge", "send-back"] }, build = { kind: "build", actions: ["send-back"] }, design = { kind: "design" }, question = { kind: "question" };
  const pr = { number: 9, state: "OPEN", isDraft: false }, cov = { kind: "full-access", runState: "waiting", actor: "human" }, asks = { agents: [{ status: "blocked" }] };
  for (const q of [release, { kind: "question", release: { ask: "release" } }, { kind: "question", release: { ask: "not-live" } }]) assert.equal(sub({ requests: [q] }), "release");
  assert.equal(sub({ requests: [merge] }), "merge");
  assert.equal(sub({ requests: [{ ...merge, release: { ask: "merge" } }] }), "merge");
  for (const kind of ["question", "permission", "feedback"]) assert.equal(sub({ requests: [{ kind }] }), "answer");
  assert.equal(sub(asks), "answer");
  assert.equal(sub({ run: { ...cov, approve: { id: "a", text: "make" } } }), "answer");
  assert.equal(sub({ run: { ...cov, ask: { id: "a", questions: [] } } }), "answer");
  assert.equal(sub({ run: { ...cov, runState: "asking" } }), "answer");
  assert.equal(sub({ run: { ...cov, runState: "working", actor: "session" }, agents: [{ status: "blocked", mux: "relay" }] }), "answer");
  for (const q of [design, build]) assert.equal(sub({ requests: [q] }), "review");
  assert.equal(sub({ pr }), "review");
  assert.equal(sub({ pr, run: cov }), "review");
  for (const it of [{ run: cov }, { pr: { ...pr, isDraft: true }, run: cov }]) assert.equal(sub(it), "answer"); // its agent stopped and waits for a message, and no pull request waits for a review
  assert.equal(sub({ pr: { ...pr, isDraft: true }, run: { ...cov, runState: "ended-session" } }), "other");
  const stuck = { ...merge, unready: { label: "Merge", why: "it conflicts with main", stuck: true } }, soon = { ...merge, unready: { label: "Merge", why: "its checks still run", stuck: false } };
  assert.equal(sub({ requests: [stuck], pr, run: cov }), "answer"); // it cannot merge: a Reply sends the agent back
  assert.equal(sub({ requests: [stuck], pr, run: { kind: "sandboxed", runState: "recommended", actor: "human" } }), "review"); // Send back is on the request
  assert.equal(sub({ requests: [merge], pr, run: cov }), "merge");
  assert.equal(sub({ requests: [soon], pr }), "merge");
  assert.equal(sub({ requests: [soon], pr, run: cov }), "answer"); // it waits for a message, and its Merge cannot be tapped yet
  const two = [{ status: "blocked", mux: "relay" }, { status: "blocked" }], boxed = { kind: "sandboxed", runState: "working", actor: "session" };
  for (const agents of [two, [...two].reverse()]) assert.equal(sub({ run: boxed, agents }), "answer"); // any blocked agent, in either order
  assert.equal(sub({ requests: [merge], pr, run: { ...cov, runState: "asking" } }), "answer");
  assert.equal(sub({ requests: [merge], pr, run: { ...cov, approve: { id: "a", text: "make" } } }), "answer");
  assert.equal(sub({ pr, run: { ...cov, runState: "working", actor: "session", deliveries: [{ id: "q", phase: "uncertain" }] } }), "other"); // the agent works on: the pull request does not wait yet
  assert.equal(sub({ requests: [question], run: { ...cov, worktreePresence: "unavailable" } }), "other");
  assert.equal(sub({ requests: [release], run: { ...cov, worktreePresence: "unavailable" } }), "release");
  assert.equal(sub({ requests: [question, merge, release], pr, ...asks }), "release");
  assert.equal(sub({ requests: [question, merge], pr }), "answer");
  assert.equal(sub({ requests: [merge], pr, ...asks }), "answer");
  assert.equal(sub({ requests: [merge, design], pr }), "merge");
  assert.equal(sub({ requests: [question, design], pr }), "answer");
  assert.equal(sub({ pr, ...asks }), "answer");
  for (const it of [{ cleanup: {} }, { needed: {} }, { problem: {} }]) assert.deepEqual(statusOf(it, "needs"), { group: "needs", sub: "other" });
  assert.deepEqual(statusOf({ draft: true }, "flight"), { group: "idle", sub: null }); // a design on main that nobody plans yet
  assert.deepEqual(statusOf(T5({ group: "flight", run: { ...cov, runState: "idle", actor: "nobody", deliveries: [{ id: "q", phase: "sending" }] } })), { group: "work", sub: null }); // an answer is on its way to it
});
test("trackState: the headline of each tone", () => {
  const h = (over) => trackState(T5(over), { now: 1e12 }).headline;
  assert.equal(h({ group: "needs", run: { blocked: "x" } }), "The run is blocked");
  const rq = runs(fx("status/release.json"), "files").requests;
  assert.equal(h({ group: "needs", requests: rq.filter((q) => q.run_card === "t_rel1") }), "Release it");
  assert.equal(h({ group: "needs", requests: [{ id: "a" }] }), "Answer the request");
  assert.equal(h({ group: "needs", requests: [{ id: "a" }, { id: "b" }] }), "Answer 2 requests");
  assert.equal(h({ group: "needs", agents: [{ status: "blocked", address: "p1" }] }), "The agent asked you something");
  assert.equal(h({ group: "needs", pr: { number: 9, state: "OPEN", isDraft: false } }), "Review PR #9");
  assert.equal(h({ group: "needs" }), "Needs you");
  assert.equal(h({ group: "flight", progress: { done: 2, total: 5 } }), "Building task 3 of 5");
  assert.equal(h({ group: "flight", progress: { done: 5, total: 5 } }), "An agent is working");
  assert.equal(h({ group: "flight" }), "An agent is working");
  assert.equal(h({ group: "done", pr: { number: 4, state: "MERGED" }, merged: true }), "Merged as PR #4");
  assert.equal(h({ group: "done" }), "Done");
  assert.equal(h({ group: "hold" }), "Next: Start");
  assert.equal(h({ group: "hold", path: null }), "Idle");
});
test("checksOf counts failed, running and passed checks; no list or an empty one is null", () => {
  assert.deepEqual(checksOf([{ __typename: "CheckRun", status: "COMPLETED", conclusion: "SUCCESS" }, { __typename: "CheckRun", status: "IN_PROGRESS", conclusion: null }, { context: "ci", state: "FAILURE" }]), { passed: 1, failed: 1, running: 1 });
  assert.deepEqual(checksOf([{ __typename: "CheckRun", status: "COMPLETED", conclusion: "TIMED_OUT" }, { state: "PENDING" }, { state: "SUCCESS" }, { __typename: "CheckRun", status: "COMPLETED", conclusion: "SKIPPED" }]), { passed: 2, failed: 1, running: 1 });
  assert.equal(checksOf([]), null); assert.equal(checksOf(undefined), null);
});
test("trackState: an empty track says the empty lines", () => {
  const s = trackState(T5(), { now: 1e12 });
  assert.equal(s.tone, "idle"); assert.equal(s.label, "Idle"); assert.equal(s.text, "no agent");
  assert.deepEqual(s.plan, { empty: EMPTY.plan }); assert.deepEqual(s.pr, { empty: EMPTY.pr });
  assert.deepEqual(s.agents, []); assert.equal(s.emptyAgents, "No agent is on this track.");
  assert.equal(s.since, null); assert.equal(s.step.kind, "agent");
  assert.equal(trackState(T5(), { step: null }).step, null);
  assert.deepEqual(trackState(T5(), { step: { kind: "tab", label: "Open tab" } }).step, { kind: "tab", label: "Open tab" });
  assert.equal(trackState(T5({ path: null, pr: { number: 1, url: "u" } })).step, null);
});
test("trackState: since, plan, pull request and agents", () => {
  const now = 1e12;
  assert.equal(trackState(T5({ at: now / 1000 - 30 }), { now }).since, "Last change just now");
  assert.equal(trackState(T5({ at: now / 1000 - 7200, run: { at: now / 1000 - 600 } }), { now }).since, "Last change 10m ago");
  const s = trackState(T5({ plan: "docs/plans/p.md", progress: { done: 1, total: 3 }, ahead: 2, merged: false,
    pr: { number: 7, isDraft: true, checks: { passed: 2, failed: 0, running: 1 }, reviewDecision: "CHANGES_REQUESTED" },
    agents: [{ address: "a", status: "blocked" }, { address: "b", status: "working" }, { address: "c", status: "done" }, { address: "d", status: "idle" }] }),
  { now, tasks: [{ n: 1, title: "One", done: true }, { n: 2, title: "Two", done: false }] });
  assert.deepEqual(s.plan, { done: 1, total: 3, current: "Two" });
  assert.deepEqual(s.pr, { number: 7, state: "Draft", ahead: 2, checks: { passed: 2, failed: 0, running: 1 }, review: "Changes asked" });
  assert.deepEqual(s.agents.map((a) => a.tone), ["you", "work", "done", "idle"]);
  assert.equal(trackState(T5({ plan: "p", progress: { done: 0, total: 1 } })).plan.current, null);
  assert.equal(trackState(T5({ merged: true, pr: { number: 1, reviewDecision: "APPROVED" } })).pr.state, "Merged");
  assert.deepEqual(trackState(T5({ pr: { number: 1 } })).pr, { number: 1, state: "Open", ahead: 0, checks: null, review: null });
});
test("a cleanup request, a needed issue and a problem in Needs you say Needs you, never Idle", () => {
  const st = runs(fx("status/files.json"), "files");
  const cleanup = { backend: "files", id: "c1", kind: "cleanup", run_card: null, questions: [{ text: "Keep it?", multi: false, hints: [] }], choices: [["Back up and remove"]], repo: "o/r" };
  const needs = homeGroups({ repos: [{ root: "/r", on: null, nwo: "o/r", tracks: [], drafts: [] }], muster: { "": { ...st, requests: [...st.requests, cleanup] } } }).find((g) => g.key === "needs");
  const rows = needs.items.filter((it) => it.cleanup || it.needed || it.problem);
  assert.ok(rows.some((it) => it.cleanup) && rows.some((it) => it.needed) && rows.some((it) => it.problem));
  for (const it of rows) assert.equal(toneOf(it, "needs"), "you");
});
test("phaseAt: every line of its table, and which one wins", () => {
  const at = (over) => { const p = phaseAt(T5({ group: "flight", ...over })); return p && [p.at, p.word]; };
  const full = (more) => ({ kind: "full-access", ...more }), box = (step) => ({ kind: "sandboxed", step }), pr = { number: 9, state: "OPEN", isDraft: false }, draft = { ...pr, isDraft: true };
  const merge = { kind: "build", actions: ["merge"] }, release = { kind: "question", release: { ask: "waiting" } };
  // 1. it merged and a release is known
  assert.deepEqual(at({ merged: true, release: "live" }), [5, "Live"]);
  assert.deepEqual(at({ merged: true, release: "released" }), [5, "Release"]);
  for (const release of ["merged", "deploying", "held", "not-live", "rolled-back", "unreleased"]) assert.deepEqual(at({ merged: true, release }), [5, "Release"]);
  assert.deepEqual(at({ run: full({ runState: "live", actor: "cleanup" }) }), [5, "Live"]);
  for (const runState of ["not-released", "releasing", "not-live"]) assert.deepEqual(at({ run: full({ runState, actor: "engine" }) }), [5, "Release"]);
  assert.deepEqual(at({ merged: true, run: { ...box(null), release: { state: "merged" } } }), [5, "Release"]);
  assert.deepEqual(at({ pr: { ...pr, state: "MERGED" }, requests: [release] }), [5, "Release"]);
  // 2. it merged and no release is known
  assert.deepEqual(at({ merged: true, pr: { ...pr, state: "MERGED" } }), [4, "Merged"]);
  assert.deepEqual(at({ run: full({ runState: "merged", actor: "cleanup", phase: "build" }) }), [4, "Merged"]);
  // 3. the merge is what comes next: before the step, which still says review
  assert.deepEqual(at({ requests: [merge], run: box("branch-review") }), [4, "Merging"]);
  for (const runState of ["recommended", "deciding-merge", "merging"]) assert.deepEqual(at({ run: { ...box(null), runState, actor: "nobody" } }), [4, "Merging"]);
  // 4. the step or phase that the engine names: before the files
  for (const [step, want] of [["brainstorm", [0, "Designing"]], ["planner", [1, "Planning"]], ["coder", [2, "Building"]], ["debugger", [2, "Debugging"]], ["branch-review", [3, "Reviewing"]]]) assert.deepEqual(at({ run: box(step), plan: "p.md", pr: draft }), want, step);
  assert.deepEqual(at({ run: full({ phase: "review-branch" }) }), [3, "Reviewing"]);
  // 5. the pull request
  assert.deepEqual(at({ pr, plan: "p.md" }), [3, "Reviewing"]);
  assert.deepEqual(at({ pr: draft, progress: { done: 3, total: 3 } }), [3, "Reviewing"]);
  for (const progress of [{ done: 1, total: 3 }, { done: 0, total: 0 }]) assert.deepEqual(at({ pr: draft, progress, plan: "p.md" }), [2, "Building"]);
  // the build opens the pull request, so the session that made the plan says nothing once it is open (a Codex build reports no skill)
  for (const phase of ["brainstorm", "plan"]) assert.deepEqual(at({ pr: draft, progress: { done: 4, total: 5 }, run: { kind: "full-access", phase } }), [2, "Building"]);
  // 6. the files
  assert.deepEqual(at({ plan: "p.md", design: "d.md" }), [1, "Planning"]);
  assert.deepEqual(at({ design: "d.md" }), [0, "Designing"]);
  // 7. nothing says it
  assert.equal(at({}), null); assert.equal(at({ run: full({ phase: "start" }) }), null); assert.equal(at({ pr: { ...pr, state: "CLOSED" } }), null);
  for (const it of [{ cleanup: {} }, { needed: {} }, { problem: {} }]) assert.equal(phaseAt(it), null);
});
test("trackFacts: a row's facts for the screen, and null where nothing is known", () => {
  const repo = { root: "/r", label: "r", icon: "hammer" }, activity = { step: 300, end: 9, tools: [1], failed: [0], waiting: [0], commits: [0] };
  const row = (over, more = {}) => ({ title: "Ring", meta: "r · m", item: T5({ group: "flight", reason: "working · editing", ...over }), ...more });
  assert.deepEqual(trackFacts("flight", row({ at: 5, closes: [7], issues: [3, 7], plan: "p.md", progress: { done: 1, total: 4 }, pr: { number: 9, state: "OPEN", isDraft: true, checks: { passed: 3, failed: 0, running: 0 } }, agents: [{ status: "working", status_ms: 8000 }], run: { kind: "full-access", phase: "build", at: 6, activity } }), { repo }),
    { repo, branch: "feat/a", status: { group: "work", sub: null }, title: "Ring", line: "editing", phase: { at: 2, word: "Building" }, plan: { done: 1, total: 4 }, issue: 7, issues: [7], issueRepo: null, runs: { where: "terminal", model: null }, pr: { number: 9, draft: true, checks: "passed" }, last: 8000, activity });
  assert.deepEqual(trackFacts("hold", row({ group: "hold" })), { repo: null, branch: "feat/a", status: { group: "idle", sub: null }, title: "Ring", line: "working · editing", phase: null, plan: null, issue: null, issues: [], issueRepo: null, runs: { where: null, model: null }, pr: null, last: null, activity: null });
  const of = (over, more) => trackFacts("flight", row(over), more);
  for (const [checks, want] of [[{ passed: 1, failed: 1, running: 1 }, "failed"], [{ passed: 1, failed: 0, running: 1 }, "running"], [{ passed: 1, failed: 0, running: 0 }, "passed"], [null, null]]) assert.equal(of({ pr: { number: 1, checks } }).pr.checks, want);
  assert.deepEqual(of({ issues: [3], run: { kind: "sandboxed", tasks: { done: 2, total: 5 } } }).plan, { done: 2, total: 5 });
  assert.equal(of({ issues: [3] }).issue, 3);
  const relay = { id: "a1", state: "idle", model: "opus" }, term = [{ status: "idle" }], cov = { kind: "full-access" };
  assert.deepEqual(of({ run: cov, agents: term }, { relay }).runs, { where: "forge", model: "opus" }); // a live session in Forge wins over a terminal, as its chat does
  assert.deepEqual(of({ run: cov, agents: term }, { relay: { ...relay, state: "gone" } }).runs, { where: "terminal", model: null });
  assert.deepEqual(of({ agents: [{ status: "idle", mux: "relay" }] }).runs, { where: "forge", model: null });
  assert.deepEqual(of({ run: { ...cov, chat: { id: "c" } } }).runs, { where: "terminal", model: null });
  assert.deepEqual(of({ run: { kind: "sandboxed", lockedIn: true }, agents: term }, { relay }).runs, { where: "sandbox", model: null });
  assert.deepEqual(of({ run: { kind: "sandboxed" }, agents: term }).runs, { where: "terminal", model: null }); // not locked in: never shown as shut in
  assert.equal(trackFacts("needs", { title: "x", where: "r", meta: "r · Merged.", item: { problem: { text: "Merged." }, agents: [], issues: [] } }).line, "Merged."); // a problem says its own text
  assert.equal(trackFacts("needs", { title: "x", meta: "r · needs a design", item: { needed: {}, agents: [], issues: [4] } }).line, "r · needs a design");
  // The line of a run says only what the agent does: no part that a column shows, no word of the engine's.
  const line = (reason, run = {}) => of({ reason, run: { kind: "sandboxed", ...run } }).line;
  assert.deepEqual([line("full access · Drawing three directions"), line("sandboxed run · blocked: tests failed 3 times · in CI · Working"), line("not locked in · blocked: true · task 2 of 6 · coder · Working"), line("sandboxed run · blocked: blocked"), line("full access")], ["Drawing three directions", "tests failed 3 times · in CI", "coder", "", ""]);
  assert.equal(of({ reason: "blocked · task 2 of 6" }).line, "blocked · task 2 of 6"); // no run: the agent's own words
  const real = { kind: "sandboxed", runState: "working", actor: "engine", lockedIn: true, blocked: null, tasks: { done: 1, total: 6 }, text: "Writing the guard" };
  assert.equal(of({ reason: runLine({ run: real, requests: [] }).join(" · "), run: real }).line, "Writing the guard");
  assert.equal(trackFacts("backlog", { title: "i" }), null); assert.equal(trackFacts("planned", { title: "i", item: { issue: {} } }), null);
});
test("toastOf: refused, failed and done results; a confirm or nothing is no toast", () => {
  assert.deepEqual(toastOf({ refused: "no" }), { tone: "stop", title: "That did not run", text: "no", sticky: true });
  assert.deepEqual(toastOf({ done: { text: "boom", bad: true } }), { tone: "stop", title: "That failed", text: "boom", sticky: true });
  assert.deepEqual(toastOf({ done: { text: "Sent", bad: false } }), { tone: "done", title: "Sent", text: "", sticky: false });
  assert.deepEqual(toastOf({ text: "Sent" }), { tone: "done", title: "Sent", text: "", sticky: false });
  assert.deepEqual(toastOf({ text: "boom", bad: true }), { tone: "stop", title: "That failed", text: "boom", sticky: true });
  assert.equal(toastOf({ done: { text: "Worktree removed. Its agent did not stop: x", bad: false, agent: "Its agent did not stop: x" } }).sticky, true);
  const many = { title: "2 worktrees removed. 1 was kept.", text: "X: why" };
  assert.deepEqual(toastOf({ ...many, part: true }), { tone: "stop", ...many, sticky: true });
  assert.deepEqual(toastOf(many), { tone: "done", ...many, sticky: false });
  assert.deepEqual(toastOf({ ...many, bad: true }), { tone: "stop", ...many, sticky: true });
  for (const x of [{ confirm: "Merge now?" }, null, undefined, {}, 3]) assert.equal(toastOf(x), null);
});
test("EMPTY: the words of the empty places", () => {
  assert.equal(EMPTY.chatText("Claude"), "Tell Claude what to do on this track.");
  assert.equal(EMPTY.backlog("", null), "No issue matches"); assert.equal(EMPTY.backlog("csv", "bug"), 'No issue matches "csv" with bug');
});
test("backlogCells: the cells of an agent's issue, my issue and another person's", () => {
  const now = Date.parse("2026-11-03T00:00:00Z"), at = "2026-11-01T00:00:00Z";
  const agent = { number: 713, title: "[p2] Fix it", body: "\nFrom review of PR #709\nmore", url: "u713", labels: [{ name: "bug" }, "p2"], author: { login: "bot" }, createdAt: at };
  assert.deepEqual(backlogCells(agent, { me: "jr", now }), { ref: "#713", url: "u713", title: "[p2] Fix it", sub: "From review of PR #709", labels: ["bug", "p2"], from: "From review of PR #709", by: "agent", age: "2d" });
  const mine = { number: 1, title: "Mine", body: null, url: "u1", labels: [], author: { login: "jr" }, createdAt: "2026-11-02T23:30:00Z" };
  assert.deepEqual(backlogCells(mine, { me: "jr", now }), { ref: "#1", url: "u1", title: "Mine", sub: "", labels: [], from: null, by: "you", age: "30m" });
  const theirs = { number: 2, title: "Theirs", body: "Line one\nLine two", labels: [], author: { login: "kim" }, createdAt: "2026-11-02T22:00:00Z" };
  assert.deepEqual(backlogCells(theirs, { me: "jr", now }), { ref: "#2", url: null, title: "Theirs", sub: "Line one", labels: [], from: null, by: "kim", age: "2h" });
  assert.equal(backlogCells({ ...theirs, author: null }, { now }).by, "");
  assert.equal(backlogCells({ ...theirs, author: null }, { me: undefined, now }).by, ""); // an unknown me matches no one
  assert.equal(backlogPass({ ...theirs, author: null }, "yours", undefined), false);
  assert.deepEqual(BACKLOG_FILTERS, [["all", "All"], ["agent", "Created by agents"], ["yours", "Yours"]]);
  assert.deepEqual([agent, mine, theirs].map((i) => BACKLOG_FILTERS.map(([f]) => backlogPass(i, f, "jr"))), [[true, true, false], [true, false, true], [true, false, false]]);
});
test("tabStep: a button only for an agent step on an empty design tab, or an empty plan tab after a design", () => {
  const agent = { kind: "agent", label: "Start" };
  assert.equal(tabStep(T5(), "design", agent), agent);
  assert.equal(tabStep(T5({ design: "d" }), "plan", agent), agent);
  assert.equal(tabStep(T5(), "design", { kind: "focus", label: "Answer" }), null);
  assert.equal(tabStep(T5(), "design", { kind: "remove", label: "Remove worktree" }), null);
  assert.equal(tabStep(T5(), "plan", agent), null);
  assert.equal(tabStep(T5({ design: "d" }), "design", agent), null);
  assert.equal(tabStep(T5(), "pr", agent), null); assert.equal(tabStep(T5(), "issues", agent), null);
  assert.equal(tabStep(T5(), "design", null), null);
});
test("slimPr keeps the checks as three numbers, not the rollup", () => {
  const s = slimPr({ number: 1, body: "", statusCheckRollup: [{ state: "SUCCESS" }, { state: "ERROR" }], reviewDecision: "APPROVED" });
  assert.deepEqual(s.checks, { passed: 1, failed: 1, running: 0 }); assert.ok(!("statusCheckRollup" in s)); assert.equal(s.reviewDecision, "APPROVED");
});

test("answeredLine: Home's words first, the status word dropped, an outcome kept", () => {
  const q = { kind: "question" }, m = { kind: "merge" }, pick = { picks: ["Yes"] };
  assert.equal(answeredLine({ kind: "permission" }, { allow: true }, "answered"), "Answered: Allowed");
  assert.equal(answeredLine({ kind: "permission" }, { deny: true, message: "no" }, "answered"), "Answered: Denied");
  assert.equal(answeredLine(q, { text: "do it" }, "answered"), "Answered: a note");
  assert.equal(answeredLine(q, pick, "answered"), "Answered: Yes");
  assert.equal(answeredLine(q, { picks: ["Yes", ["A", "B"]] }, "answered"), "Answered: Yes, A, B");
  assert.equal(answeredLine(m, { picks: ["Merge"] }, "done: Merged\nIt is on main."), "Answered: Merge · Merged It is on main.");
  assert.equal(answeredLine(m, { picks: ["Merge"] }, "Merged."), "Answered: Merge · Merged.");
  assert.equal(answeredLine(m, { picks: ["Merge"] }, ""), "Answered: Merge");
  assert.equal(answeredLine(q, pick, "answered · warning: x"), "Answered: Yes · warning: x");
  assert.equal(answeredLine(q, pick, "error: boom"), "Answered: Yes · error: boom");
});

test("openMarks: a terminal's first sight only remembers; a changed forge.open value is new", () => {
  const T = (address, v) => ({ address, labels: v === undefined ? {} : { "forge.open": v } });
  let r = openMarks(new Map(), [T("t1", "5"), T("t2")]);
  assert.deepEqual(r.go, []); // an old mark never moves a window that just opened
  r = openMarks(r.seen, [T("t1", "5"), T("t2")]);
  assert.deepEqual(r.go, []);
  r = openMarks(r.seen, [T("t1", "5"), T("t2", "7"), T("mini/t3", "9")]);
  assert.deepEqual(r.go, ["t2"]); // t2 had no mark and has one now; mini/t3 is seen for the first time
  r = openMarks(r.seen, [T("t1", "8"), T("t2", "7"), T("mini/t3", "10")]);
  assert.deepEqual(r.go, ["t1", "mini/t3"]); // in the order of the values, so the newest tap is last
  r = openMarks(r.seen, [T("t1"), T("t2", "7")]);
  assert.deepEqual(r.go, []); // a label that went away is no tap, and a terminal that went away is forgotten
  assert.deepEqual([...r.seen], [["t1", null], ["t2", "7"]]);
  assert.deepEqual(openMarks(r.seen, undefined), { seen: new Map(), go: [] });
  assert.deepEqual(openMarks(new Map([["t1", null]]), [{ address: "t1" }]).go, []); // a terminal with no labels key
});

test("a request's unready is its engine object or null, and notNow says why", () => {
  const unready = { label: "Merge PR #7", why: "its checks still run", stuck: false };
  const req = { id: "q1", kind: "build", run_card: "t_1", questions: [], choices: [["Merge PR #7"]], actions: ["merge"] };
  const parse = (extra) => runs({ api: 3, runs: [], requests: [{ ...req, ...extra }] }, "files").requests[0];
  assert.deepEqual(parse({ unready }).unready, unready);
  assert.equal(parse({}).unready, null);
  assert.equal(notNow(parse({ unready })), "Not now: its checks still run");
});

test("slimming retains a paused branch beyond both body caps", () => {
  const issue = { title: "Paused: x", labels: [], body: "x".repeat(21000) + "\nBranch: `feat/x`" };
  for (const list of [undefined, Array(101)]) {
    const slim = slimIssue(issue, 0, list);
    assert.equal(pausedBranch(slim), "feat/x");
    assert.equal(pausedBranch(slimIssue(JSON.parse(JSON.stringify(slim)))), "feat/x");
    assert.equal(pausedBranch(slimIssue({ ...issue, title: "Ordinary" }, 0, list)), null);
    assert.equal(pausedBranch(slimIssue({ ...issue, body: issue.body.replace("feat/x", "--bad") }, 0, list)), null);
  }
});


test("orphan blocked facts and cleanup locations survive normalization", () => {
  const st = runs({ api: 3, runs: [{ card: "r", branch: "x" }], requests: [{ id: "wait", run_card: "r" }, { ...KEPT, run: { worktree: "/<folder>", workspace: "<space>" } }], problems: [{ card: "persist", text: "saved" }], blocked: [{ card: "r", reason: "run" }, { card: "persist", reason: "saved" }, { card: "wait", run_card: "r", reason: "waiting" }, { card: "start", title: "START FAILED", reason: "failed" }, { card: "r:activation", run_card: "r", reason: "activate" }] }, "files");
  assert.deepEqual(st.problems.map(p => p.card), ["persist", "start", "r:activation"]);
  assert.deepEqual(st.problems.map(p => p.run ?? null), [null, null, "r"]); // only an activation row names its run: Done records it
  assert.equal(st.requests[1].worktree, "/<folder>");
  assert.equal(st.requests[1].workspace, "<space>");
});

test("draft review requires a complete nonempty task checklist", () => {
  for (const [body, label] of [["", "Resume"], ["- [x] T1\n- [ ] T2", "Resume"], ["- [X] T1", "Review"]])
    assert.equal(nextLabel({ pr: { isDraft: true, body } }), label);
});

test("a worktree whose HEAD left the run's branch is still that run's track: one row, not two", () => {
  const path = "/wt/forge/feat-x";
  const run = { backend: "files", card: "t_1", repo: "o/r", clone: "/r", branch: "feat/x", worktree: path, kind: "full-access", state: "waiting", runState: "waiting",
    actor: "human", why: "the agent stopped and waits for your message", text: "", pr: null, title: "feat/x", at: 100, release: null, worktreeOwn: true };
  const track = (branch, r = run) => tracks({ worktrees: [{ path: "/r", branch: "main", main: true }, { path, branch, main: false }],
    prs: [], runs: [r], requests: [], agents: [], ages: { [path]: 200 }, ahead: { [path]: 0 }, now: 300000, root: "/r", nwo: "o/r" })[0];
  assert.equal(track(null).run?.card, "t_1"); // detached: the agent ran `git checkout origin/main`
  assert.equal(track("feat/other").run?.card, "t_1"); // another branch
  assert.equal(track(null, { ...run, worktreeOwn: false }).run, null); // the engine says the worktree is not the run's
  assert.equal(track(null, { ...run, worktreeOwn: null }).run, null); // an older engine: the branch rule only
  assert.equal(track(null, { ...run, worktree: "/wt/forge/other" }).run, null);
  const pr = (number, headRefName, state = "OPEN") => ({ id: "PR_" + number, number, url: "https://github.com/o/r/pull/" + number, state, headRefName, body: "", title: "X" });
  const mine = { ...run, pr: "https://github.com/o/r/pull/5" }, wts = (branch) => [{ path: "/r", branch: "main", main: true }, { path, branch, main: false }];
  const other = tracks({ worktrees: wts("feat/other"), prs: [pr(5, "feat/x"), pr(7, "feat/other")], runs: [mine], requests: [], agents: [], ages: { [path]: 200 }, ahead: {}, now: 300000, root: "/r", nwo: "o/r" })[0];
  assert.equal(other.run?.card, "t_1"); assert.equal(other.pr.number, 5); // the other branch's own pull request does not take the run away
  const done = tracks({ worktrees: wts(null), prs: [], runs: [{ ...mine, state: "merged", runState: "merged", actor: "cleanup" }], requests: [], agents: [], ages: { [path]: 200 }, ahead: {}, now: 300000, root: "/r", nwo: "o/r" })[0];
  assert.equal(done.merged, true);
});

test("runs keeps each answer delivery phase that needs a line, and drops a delivered answer", () => {
  const phases = ["waiting", "sending", "uncertain", "failed"];
  const deliveries = phases.map((phase) => ({ id: phase, phase, reason: "Evidence", action: "Inspect" }));
  const got = runs({ api: 3, runs: [{ card: "t1", branch: "fix/x", deliveries: [...deliveries, { id: "d", phase: "delivered", reason: "Sent", action: "" }] }] }, "files");
  assert.deepEqual(got.runs[0].deliveries, deliveries);
});

test("runs keeps a run's last 2 hours, and leaves the key out when an engine prints none or another shape", () => {
  const status = fx("status/files.json"), activity = status.runs[0].activity;
  const read = (value) => runs({ api: 3, runs: [{ card: "t1", branch: "fix/x", activity: value }] }, "files").runs[0];
  assert.deepEqual(runs(status, "files").runs.map((r) => r.activity), status.runs.map((r) => r.activity));
  assert.deepEqual(read({ ...activity, later: 1 }).activity, activity); // only the keys Home knows
  for (const bad of [undefined, null, [], { ...activity, end: "now" }, { ...activity, tools: [1] }, { ...activity, failed: activity.failed.map(() => "1") }, { ...activity, commits: null }])
    assert.equal("activity" in read(bad), false);
});

test("a Full access run with a missing worktree keeps its card, even alongside another run on the branch", () => {
  const raw = { ...fx("status/files.json").runs.at(-1), repo: "o/r", clone: "/r", worktree: "/w/held", branch: "feat/x" };
  const rows = (runs, worktrees = [], requests = []) => {
    const repo = { root: "/r", nwo: "o/r", worktrees, runs, requests };
    return homeGroups({ repos: [{ ...repo, tracks: tracks(repo) }], muster: { "": { runs, requests } } })
      .flatMap(({ key, items }) => items.map((it) => ({ key, it, row: homeRow(key, it) })));
  };
  const read = (over) => runs({ api: 3, runs: [{ ...raw, ...over }] }, "files").runs[0];
  const held = read({ worktree_presence: "unavailable", worktree_own: false, run_state: "unavailable",
    text: "Worktree unavailable — run retained.", reply: true, approve: { id: "a", text: "command" } });
  const other = { ...held, card: "t_other", worktree: "/w/other" };
  const waiting = [{ ...ASK, run_card: held.card }];
  const gone = rows([held, other], [], waiting);
  assert.equal(gone.filter(({ it }) => it.run?.card === held.card).length, 1);
  const first = gone.find(({ it }) => it.run?.card === held.card);
  assert.equal(first.key, "needs");
  assert.equal(first.it.run.worktreeOwn, false);
  assert.ok(!archivable(first.it.run, first.it.requests));
  assert.deepEqual([first.row.reply, first.row.approve, first.row.requests], [null, null, []]);

  const shipped = { ...held, runState: "merged", release: { state: "merged" }, text: "PR #3 merged · the release is your decision" };
  const release = { ...ASK, run_card: held.card, release: { ask: "waiting" } };
  const pending = rows([shipped], [], [...waiting, release])[0];
  assert.deepEqual(pending.row.requests, [release]);
  assert.match(pending.row.meta, /merged.*Worktree unavailable/);

  const back = read({ worktree_presence: "available", worktree_own: true });
  const restored = rows([back], [{ path: raw.worktree, branch: raw.branch }])[0];
  assert.equal(restored.row.key, first.row.key);
  assert.equal(restored.it.run.worktreeOwn, true);
  assert.equal(restored.row.reply, held.card);
  assert.equal(archivable(restored.it.run), false);
});

test("Home keeps an unavailable Full access run even when its identity fields are missing", () => {
  const status = { api: 3, runs: [{ kind: "full-access", card: "t_held", repo: "o/r", worktree_presence: "unavailable" }] };
  const muster = { "": runs(status, "files") };
  const { items } = homeGroups({ muster }).find((lane) => lane.key === "needs");
  assert.deepEqual(items.map((it) => it.run.card), ["t_held"]);
  assert.match(homeRow("needs", items[0]).meta, /Worktree unavailable/);
});

test("termControls: Send and Stop for every state, with and without Stop for the agent", () => {
  const T = TERM_OFF, rows = [
    ["working", true, null, null], ["working", false, null, T.noStop],
    ["blocked", true, T.dialog, T.stopDialog], ["blocked", false, T.dialog, T.stopDialog],
    ["idle", true, null, T.idle], ["idle", false, null, T.noStop],
    ["starting", true, null, T.idle], ["starting", false, null, T.noStop],
    ["gone", true, T.gone, T.gone], ["gone", false, T.gone, T.gone],
  ];
  for (const [state, interrupt, send, stop] of rows) assert.deepEqual([termControls(state, { interrupt }).send, termControls(state, { interrupt }).stop], [send, stop], state + " " + interrupt);
  assert.ok(termControls("working", { interrupt: true }).hint && !termControls("idle", { interrupt: true }).hint);
});

test("Last change includes working agent activity on Home and Track", () => {
  const now = 1e12, old = now / 1000 - 7200;
  const check = (agents, run, expected) => {
    const item = T5({ at: old, agents, run });
    assert.equal(trackState(item, { now }).since, expected);
    const { last } = trackFacts("flight", { title: "x", item });
    assert.equal(last && `Last change ${age(last / 1000, now)} ago`, expected);
  };
  check([{ status: "working", status_ms: now - 600000 }], null, "Last change 10m ago");
  check([{ status: "working", status_ms: now - 10800000 }], null, "Last change 2h ago");
  check([{ status: "working" }], null, null);
  check([{ status: "working", status_ms: "bad" }], null, null);
  check([{ status: "idle" }], null, "Last change 2h ago");
  check([{ status: "working" }], { at: now / 1000 - 600 }, "Last change 10m ago");
});

test("loop phase uses explicit evidence beside activity in Home and Track", () => {
  for (const [step, role, kind, phase, label] of [
    ["plan-review", "reviewer", "sandboxed", null, "Planning"],
    ["branch-fix", "reviewer", "sandboxed", null, "Building"],
    ["branch-rereview", "coder", "sandboxed", null, "Reviewing"],
    [null, "debugger", "sandboxed", null, "Debugging"],
    ["plan", "coder", "full-access", "review-branch", "Reviewing"],
    ["plan", "coder", "full-access", null, null],
  ]) {
    const item = { group: "flight", run: { step, role, kind, phase }, agents: [] };
    assert.equal(trackState(item).phase ?? null, label);
    assert.equal(trackFacts("flight", { title: "x", item }).phase?.word ?? null, label);
  }
});

test("an explicit binding on main or another repository frees the launch track", () => {
  const launch = "/r/worktrees/launch";
  const worktrees = [{ path: "/r", main: true }, { path: launch, branch: "launch" }];
  const agents = [
    { address: "relay", cwd: launch, track: "/r", mux: "relay" },
    { address: "terminal", cwd: launch, track: "/other/worktree" },
  ];
  assert.deepEqual(tracks({ worktrees, agents })[0].agents, []);
});

test('covered Full access run shows a blocked relay question', () => {
  const agents = [{ ...AG('blocked')[0], mux: 'relay', track: '/r/.claude/worktrees/ring' }];
  const t = covTr({ agents }, FA);
  assert.equal(t.group, 'needs');
  const row = homeRow('needs', t);
  assert.equal(toneOf(t), 'you');
  assert.match(row.meta, /agent.*(asked|waiting)/i);
});

test('delivery history does not hide a later relay question', () => {
  const agents = [{ ...AG('blocked')[0], mux: 'relay', track: '/r/.claude/worktrees/ring' }];
  for (const phase of ['delivered', 'failed']) {
    const t = covTr({ agents }, { ...FA, deliveries: [{ phase }] });
    assert.equal(t.group, 'needs', phase);
    const row = homeRow(t.group, t);
    assert.equal(toneOf(t), 'you', phase);
    assert.match(row.meta, /agent asked you something/i);
  }
});

test('blocked relay respects covered run lifecycle', () => {
  const agents = [{ ...AG('blocked')[0], mux: 'relay', track: '/r/.claude/worktrees/ring' }];
  assert.equal(covTr({ agents: [{ ...agents[0], status: 'working' }] }, FA).group, 'flight');
  assert.equal(covTr({ agents: [{ ...agents[0], status: 'idle' }] }, FA).group, 'flight');
  assert.equal(covTr({ agents }, { ...FA, actor: 'human', why: 'Review the plan' }).group, 'needs');
  assert.match(homeRow('needs', covTr({ agents }, { ...FA, actor: 'human', why: 'Review the plan' })).meta, /Review the plan/);
  assert.equal(covTr({ agents }, { ...FA, runState: 'live', actor: 'cleanup' }).group, 'done');
  assert.equal(covTr({ agents, prs: [{ ...OPEN, state: 'MERGED' }] }, FA).group, 'flight');
});

test('relay question presentation follows activity and run lifecycle', () => {
  const agent = { ...AG('blocked')[0], mux: 'relay', track: '/r/.claude/worktrees/ring' };
  const row = (status, run = FA, over = {}) => {
    const t = covTr({ agents: [{ ...agent, status }], ...over }, run);
    return { group: t.group, tone: toneOf(t), row: homeRow(t.group, t) };
  };
  for (const status of ['working', 'idle']) {
    const result = row(status);
    assert.equal(result.group, 'flight');
    assert.equal(result.tone, 'work');
    assert.doesNotMatch(result.row.meta, /agent asked you something/i);
  }
  const quiet = row('blocked', { ...FA, runState: 'quiet', state: 'quiet' });
  assert.equal(quiet.group, 'needs');
  assert.equal(quiet.tone, 'you');
  for (const run of [
    { ...FA, stop: { phase: 'stopped' }, actor: null },
    { ...FA, worktreePresence: 'unavailable' },
    { ...FA, runState: 'finished', actor: null },
    { ...FA, runState: 'merged', actor: 'engine' },
    { ...FA, runState: 'releasing', actor: 'engine' },
    { ...FA, runState: 'live', actor: 'cleanup' },
    { ...FA, deliveries: [{ phase: 'waiting' }] },
    { ...FA, deliveries: [{ phase: 'uncertain' }] },
  ]) {
    const blocked = row('blocked', run), idle = row('idle', run);
    assert.equal(blocked.group, idle.group, JSON.stringify(run));
    assert.equal(blocked.tone, idle.tone, JSON.stringify(run));
    assert.equal(blocked.row.meta, idle.row.meta, JSON.stringify(run));
  }
  const merged = { prs: [{ ...OPEN, state: 'MERGED' }] };
  assert.equal(row('blocked', FA, merged).row.meta, row('idle', FA, merged).row.meta);
});
for (const [state, runState] of [["finished", undefined], ["finished", null], ["merged", undefined], ["finished", "finished"]]) {
  test(`status ${state} with stored state ${runState}: Home places the run and its track`, () => {
    const isCovered = runState === "finished";
    const pr = isCovered ? OPEN : { ...OPEN, state: "MERGED", mergedAt: new Date(1e12).toISOString() };
    const st = runs({ api: 3, runs: [{
      card: RUN.card, branch: RUN.branch, clone: RUN.clone, repo: RUN.repo, state, run_state: runState,
      actor: isCovered ? "coordinator" : null, pr: pr.url, updated_at: 1e9,
    }] }, "files");
    const ts = tracks(input({ root: RUN.clone, nwo: RUN.repo, prs: [pr], runs: st.runs, now: 1e12 }));
    const t = ts.find((row) => row.branch === RUN.branch);
    assert.equal(t.run?.card ?? null, isCovered ? RUN.card : null);
    assert.equal(ownsTree(st.runs[0], !isCovered), isCovered);
    const g = homeGroups({ repos: [{ root: RUN.clone, nwo: RUN.repo, tracks: ts }], muster: { "": st }, now: 1e12 });
    assert.equal(g.find((lane) => lane.key === "done").items.length, isCovered ? 0 : 1);
    assert.equal(st.runs[0].state, isCovered ? "finished" : "merged");
    assert.equal(st.runs[0].runState, runState ?? null);
    const withoutPr = homeGroups({ muster: { "": st }, now: 1e12 });
    assert.equal(withoutPr.find((lane) => lane.key === "flight").items.length, isCovered ? 1 : 0);
  });
}
test("deferred closing mentions do not hide issues", () => {
  for (const text of ["Out of scope; fix #12 later.", "Not now. Fix #12 separately.", "Fix #12 is out of scope.", "Later. Fix #12", "Fix #12 in a later PR", "Fix #12 is deferred"]) assert.deepEqual(closed(text), [], text);
  assert.deepEqual(closed("Closes #12. Fixes #13"), [12, 13]);
  assert.deepEqual(closed("Fix #12\nCloses #13"), [12, 13]);
  for (const text of ["**Fix #12**", "- **Fix #12**"]) assert.deepEqual(closed(text), [12]);
  assert.deepEqual(closed("Fix #12, fix #13"), [12, 13]);
  assert.deepEqual(closed("- **Fix #12**, **fix #13**"), [12, 13]);
});

test("retained drafts remain visible after the archived run disappears", () => {
  const status = runs({ api: 3, runs: [], requests: [], problems: [{ card: "t_1", kind: "drafts", text: "Retained launch documents: /data/t_1/plan.md" }] }, "files");
  const rows = homeGroups({ muster: { "": status } }).find((g) => g.key === "needs").items;
  assert.ok(rows.some((row) => row.problem?.text.includes("/data/t_1/plan.md")));
});

test("incomplete run list warns without disabling starts and clears on recovery", () => {
  const status = { api: 3, backend: "files", runs: [{ card: "t_1", branch: "fix/a" }], complete: false, omitted: ["bad"], requests: [], reviews: [], blocked: [] };
  const entry = musterEntry(`@@files 0\n${JSON.stringify(status)}\n`);
  assert.equal(musterView(entry).runs.length, 1);
  assert.equal(musterView(entry).starts, true);
  assert.deepEqual(musterErrors(entry), ["Run list incomplete — 1 run could not be read"]);
  const partial = musterEntry(`@@files 0\n${JSON.stringify({ ...status, omitted: ["a", "b"] })}\n`, entry);
  assert.deepEqual(musterErrors(partial), ["Run list incomplete — 2 runs could not be read"]);
  const recovered = musterEntry(`@@files 0\n${JSON.stringify({ ...status, complete: true, omitted: [] })}\n`, entry);
  assert.deepEqual(musterErrors(recovered), []);
});

test("repoIcon: a repository's name picks its icon, always the same one, and the icon line sets another", () => {
  assert.equal(REPO_ICONS.length, 12); assert.equal(new Set(REPO_ICONS).size, 12);
  for (const n of REPO_ICONS) assert.ok(n in ICONS, n);
  // The names of one real machine: six repositories, six icons.
  assert.deepEqual(["forge", "RC-Data-Tools", "radicalcandorai", "radicalcandorwebsite", "hermes-rc-engineering-intake", "show"].map((n) => repoIcon(n)), ["hammer", "chart-column", "blend", "app-window", "funnel", "leaf"]);
  for (const path of ["/r/forge", "/q/forge", "r/forge"]) assert.equal(repoIcon(path), "hammer", path); // the folder's base name, never the longer label
  assert.equal(repoIcon("/r/forge", "routing: on\nicon: anchor\n"), "anchor");
  assert.equal(repoIcon("forge", "icon: rocket\n"), "rocket");
  for (const text of [null, "", "icon: nope\n", "icon: logo\n", "icon: s-you\n", "icon: constructor\n", "icon:anchor\n", "# icon: anchor\n"]) assert.equal(repoIcon("forge", text), "hammer", String(text)); // not in the set, or not the line: the name's own
  assert.ok(REPO_ICONS.includes(repoIcon("")));
});
test("handoffParts: one part per handoff label, on lines or after the end of a sentence", () => {
  const lines = "Merged. Not confirmed live. Follow the steps below.\nhttps://github.com/o/r/pull/7\nMerge triggers: nothing.\nSteps:\n1. restart\n2. check\nWho: Jason\nVerify live: `curl x`\nRollback: revert.";
  assert.deepEqual(handoffParts(lines), [
    { label: null, text: "Merged. Not confirmed live. Follow the steps below.\nhttps://github.com/o/r/pull/7" },
    { label: "Merge triggers", text: "nothing." }, { label: "Steps", text: "1. restart\n2. check" }, { label: "Who", text: "Jason" },
    { label: "Verify live", text: "`curl x`" }, { label: "Rollback", text: "revert." }]);
  const run = "Merged; activation not verified.\nhttps://github.com/o/r/pull/7\nMerge triggers: nothing. Verified: a.yml runs on a tag. Steps: 1) Deploy as usual. No new setting (verified). Who: Jason (or whoever deploys). Verify live: `gcloud run revisions list` shows a new revision; no new events. Rollback: promote the previous revision.";
  assert.deepEqual(handoffParts(run).map((p) => p.label), [null, "Merge triggers", "Steps", "Who", "Verify live", "Rollback"]);
  assert.equal(handoffParts(run)[0].text, "Merged; activation not verified.\nhttps://github.com/o/r/pull/7");
  assert.equal(handoffParts(run)[1].text, "nothing. Verified: a.yml runs on a tag.");
  assert.equal(handoffParts(run)[2].text, "1) Deploy as usual. No new setting (verified).");
});
test("handoffParts: a label inside a fenced block does not split, and a list number before a label is taken off", () => {
  const block = (open, close = open) => `Steps:\n${open}\nWho: me\nrm x\n${close}\nRollback: no`;
  for (const [open, close = open] of [["```"], ["~~~~"], ["  ```sh", "  ````"], ["````\n```", "````"]])
    assert.deepEqual(handoffParts(block(open, close)), [{ label: "Steps", text: `${open}\nWho: me\nrm x\n${close}`.trim() }, { label: "Rollback", text: "no" }], open);
  assert.deepEqual(handoffParts("Steps: ```\nWho: me\n```\nRollback: no").map((p) => p.label), ["Steps", "Rollback"]);
  assert.deepEqual(handoffParts("Steps:\n```\nWho: me\nRollback: no").map((p) => p.label), ["Steps"]);
  assert.deepEqual(handoffParts("Steps:\n- ```sh\n  Who: x\n  ```\nWho: me\nRollback: no"), [{ label: "Steps", text: "- ```sh\n  Who: x\n  ```" }, { label: "Who", text: "me" }, { label: "Rollback", text: "no" }]);
  assert.deepEqual(handoffParts("Merge triggers: none. Steps: ```sh\nWho: x\n```\nWho: me. Verify live: x. Rollback: no").map((p) => p.label), ["Merge triggers", "Steps", "Who", "Verify live", "Rollback"]);
  assert.deepEqual(handoffParts("Steps:\r\n```\r\nWho: x\r\n```\r\nRollback: no"), [{ label: "Steps", text: "```\nWho: x\n```" }, { label: "Rollback", text: "no" }]);
  assert.deepEqual(handoffParts("```a``` then.\nWho: me").map((p) => p.label), [null, "Who"]);
  assert.deepEqual(handoffParts("1. Who: Jason\n2. Verify live: check\n3) Rollback: revert"), [{ label: "Who", text: "Jason" }, { label: "Verify live", text: "check" }, { label: "Rollback", text: "revert" }]);
  for (const unit of ["```\n", "~~~ x\n", "```a`\n", "`", "\n", " ", " ```", "1. ", "~", ". Who: ```"]) {
    const text = unit.repeat(Math.ceil(100000 / unit.length)) + "`x`", start = Date.now();
    handoffParts(text);
    assert.ok(Date.now() - start < 1000, JSON.stringify(unit));
  }
});
test("handoffParts: no label is one part; a label inside a sentence or inside code does not split; a label splits once; a bullet or bold label is taken off", () => {
  assert.deepEqual(handoffParts("failed: no such file"), [{ label: null, text: "failed: no such file" }]);
  assert.deepEqual(handoffParts(""), []);
  assert.deepEqual(handoffParts("Steps: see the Who: line and ask.\nWho: Jason. Who: not twice"), [{ label: "Steps", text: "see the Who: line and ask." }, { label: "Who", text: "Jason. Who: not twice" }]);
  assert.deepEqual(handoffParts("Verify live: `grep -c Rollback: deploy.log` prints 0\nRollback: revert"), [{ label: "Verify live", text: "`grep -c Rollback: deploy.log` prints 0" }, { label: "Rollback", text: "revert" }]);
  assert.deepEqual(handoffParts("Steps: run the Verify live: check.\nVerify live: curl x"), [{ label: "Steps", text: "run the Verify live: check." }, { label: "Verify live", text: "curl x" }]);
  assert.deepEqual(handoffParts("- Who: Jason\n- Rollback: revert\n* **Steps:** restart"), [{ label: "Who", text: "Jason" }, { label: "Rollback", text: "revert" }, { label: "Steps", text: "restart" }]);
  assert.deepEqual(handoffParts("Steps: run `echo ok; Rollback: no` now. Rollback: yes"), [{ label: "Steps", text: "run `echo ok; Rollback: no` now." }, { label: "Rollback", text: "yes" }]);
  assert.deepEqual(handoffParts("Verify live: `curl x` Rollback: revert"), [{ label: "Verify live", text: "`curl x`" }, { label: "Rollback", text: "revert" }]);
  assert.deepEqual(handoffParts("**Who**: Jason"), [{ label: "Who", text: "Jason" }]);
});

test("an agent whose status nobody knows: its track offers Open agent and never a second agent, and the word is open", () => {
  const at = (status) => ({ address: status, status, mux: "tmux", cwd: "/r/.claude/worktrees/ring" });
  const [u, i, w, b] = ["unknown", "idle", "working", "blocked"].map(at);
  assert.deepEqual([lead({ agents: [i, u] }), lead({ agents: [u, w] }), lead({ agents: [u, b] })], [u, w, b]);
  const open = { kind: "focus", label: "Open agent", address: "unknown", mux: "tmux" };
  const facts = { path: "/w", agents: [u], ahead: 0, design: null, plan: null, pr: null, merged: false };
  for (const over of [{}, { design: "d" }, { plan: "p" }, { ahead: 2 }, { pr: { isDraft: false, state: "OPEN" } }, { merged: true }, { agents: [i, u] }]) assert.deepEqual(nextStep({ ...facts, ...over }), open, JSON.stringify(over));
  assert.equal(nextStep({ ...facts, agents: [u, b] }).address, "blocked");
  const t = tracks(input({ agents: [u], ahead: { "/r/.claude/worktrees/ring": 2 } })).find((x) => x.branch === "feat/ring");
  assert.equal(t.group, "hold"); // not work, and it asks nothing
  assert.equal(t.reason, "open · 2 commits ahead · draft PR #55");
  assert.equal(chip(t), "open");
  assert.equal(homeRow("flight", { ...t, ahead: null, at: 0, pr: null }, 0).meta, "agent open");
  assert.equal(trackState(t).agents[0].status, "open");
});


test("trackFacts: ready work waiting for PR checks retains the rest of its reason", () => {
  const item = T5({ reason: "full access · PR #7 is ready · deploy needs approval", pr: { number: 7, checks: { running: 1 } }, run: { kind: "full-access", runState: "ready", actor: "nobody" } });
  const t = trackFacts("flight", { title: "x", item });
  assert.match(t.line, /Waiting for checks/);
  assert.match(t.line, /deploy needs approval/);
  assert.doesNotMatch(t.line, /is ready/);
  assert.equal(trackFacts("flight", { item: { ...item, problem: { text: "Deployment failed" } } }).line, "Deployment failed");
});

test("owned worktree keeps its run and matching PR after a later commit", () => {
  const path = "/w", branch = "feat/x", url = "https://github.com/o/r/pull/7", now = Date.now();
  const run = { card: "t_a", branch, worktree: path, worktreeOwn: true, clone: "/r", kind: "full-access", pr: url, at: 1, runState: "live", actor: "cleanup" };
  const pr = { url, number: 7, headRefName: branch, state: "MERGED", mergedAt: new Date(now - 10000).toISOString() };
  for (const prs of [[], [pr], [{ ...pr, state: "CLOSED", mergedAt: null }]]) {
    const ts = tracks({ root: "/r", worktrees: [{ path, branch }], ages: { [path]: now / 1000 }, runs: [run], prs, now });
    assert.equal(ts.length, 1);
    assert.equal(ts[0].run?.card, run.card);
    assert.equal(ts[0].pr?.state, prs[0]?.state);
    if (prs[0]?.state === "CLOSED") assert.equal(trackState({ ...ts[0], merged: false }).pr.state, "Closed");
  }
});

test("Full access explains quiet, merged and dirty tracks without masking questions", async () => {
  const { linkedRow } = await import("./machines.js");
  const track = (over, dirty = false, requests = []) => tracks({ worktrees: [{ path: "/w", branch: "feat/x", dirty }], root: "/r", requests,
    runs: [{ kind: "full-access", card: "t_x", clone: "/r", branch: "feat/x", worktree: "/w", worktreeOwn: true, runState: "merged", actor: "human", text: "Merged · PR #6", ...over }] })[0];
  const quiet = track({ runState: "quiet", actor: "nobody", text: "Quiet for 40 min" });
  assert.equal(trackState(quiet).headline, "Quiet for 40 min");
  for (const dirty of [true, false]) {
    const it = track({}, dirty), row = { ...homeRow("needs", it), item: it }, t = trackFacts("needs", row);
    const linked = linkedRow({ key: row.key, lane: "needs", title: "X", t }, { name: "MacBookPro", origin: "https://mac.test" });
    for (const line of [linked.t.line, trackState(it).headline]) assert.match(line, dirty ? /uncommitted.*stash/i : /Remove worktree/);
    assert.deepEqual(linked.acts, []);
  }
  const busy = track({}, true);
  busy.agents = [{ status: "working" }];
  assert.match(trackState(busy).headline, /Uncommitted.*Open agent/i);
  const asking = track({ runState: "asking", text: "What next?", release: { state: "live" } });
  assert.equal(asking.group, "needs");
  assert.match(asking.reason, /What next/);
  assert.doesNotMatch(asking.reason, /Remove worktree/);
});

test("closed PR lookup uses the owning PR number even after five newer closures", async () => {
  const { openPrArgs, openPrsOf } = await import("./model.js");
  const query = openPrArgs(["feat/x"], { host: "github.com", nwo: "o/r", numbers: [79] });
  assert.match(query.at(-1), /pullRequest\(number:\$p0\)/);
  assert.ok(query.includes("p0=79"));
  const closed = { number: 79, state: "CLOSED", headRefName: "feat/x" };
  assert.deepEqual(openPrsOf({ data: { repository: { p0: closed, p1: { state: "MERGED" } } } }).map((p) => p.number), [79]);
});

test("track and draft facts show every explicitly associated design issue", () => {
  const designText = "Closes #1022\nIssues: #1020, #1021, #1022, #1023 and #1024\nBackground PR #1019";
  const ts = tracks(input({ docs: { "/r/.claude/worktrees/ring": { designText } }, prs: [] }));
  const groups = homeGroups({ repos: [{ root: "/r", nwo: "o/r", tracks: ts, drafts: [{ slug: "draft", designText }] }] });
  const items = groups.flatMap((g) => g.items);
  for (const it of [items.find((i) => i.branch === "feat/ring"), items.find((i) => i.draft)]) {
    const facts = trackFacts("flight", { item: it, title: "X", meta: "" });
    assert.deepEqual(facts.issues, [1022, 1020, 1021, 1023, 1024]);
    assert.equal(facts.issueRepo, "o/r");
  }
});

test("named issue lists accept Oxford commas and prose", () => {
  const designText = "Issues #638, #639, #641, #652, and #653 expose it.\nIssues: Closes #415, #416, #427, #428, #430.";
  const t = tracks(input({ docs: { "/r/.claude/worktrees/ring": { designText } }, prs: [] })).find((x) => x.branch === "feat/ring");
  assert.deepEqual(t.displayIssues, [638, 639, 641, 652, 653, 415, 416, 427, 428, 430]);
});

test("named issue lists allow annotations without including their references", () => {
  const designText = "Read issues #752 (including PR #1019 and its comment), #725, #669, #726, #753, #754 and #613 in full.";
  const t = tracks(input({ docs: { "/r/.claude/worktrees/ring": { designText } }, prs: [] })).find((x) => x.branch === "feat/ring");
  assert.deepEqual(t.displayIssues, [752, 725, 669, 726, 753, 754, 613]);
  const nested = tracks(input({ docs: { "/r/.claude/worktrees/ring": { designText: "Issues #1 (detail (from PR #99)), #2" } }, prs: [] })).find((x) => x.branch === "feat/ring");
  assert.deepEqual(nested.displayIssues, [1, 2]);
  const separate = tracks(input({ docs: { "/r/.claude/worktrees/ring": { designText: "PR #50\n\n(Issues #1 (detail (nested)), #2)" } }, prs: [] })).find((x) => x.branch === "feat/ring");
  assert.deepEqual(separate.displayIssues, [1, 2]);
  const wrapped = tracks(input({ docs: { "/r/.claude/worktrees/ring": { designText: "See (Issues #1, #2)." } }, prs: [] })).find((x) => x.branch === "feat/ring");
  assert.deepEqual(wrapped.displayIssues, [1, 2]);
});

test("design closing lists show each issue", () => {
  const designText = "Paths are from the repository root. Fixes #575, #578 and #579\nCloses #382, #384 and #392";
  const t = tracks(input({ docs: { "/r/.claude/worktrees/ring": { designText } }, prs: [] })).find((x) => x.branch === "feat/ring");
  assert.deepEqual(t.displayIssues, [575, 382, 578, 579, 384, 392]);
});

test("merged Full access run with no outstanding work is Done without GitHub data", () => {
  const path = "/w/x", branch = "feat/x";
  const run = { ...COV, kind: "full-access", runState: "merged", actor: "human", worktree: path, worktreeOwn: true, worktreePresence: "available", branch, repo: "o/r", clone: "/r", pr: "https://github.com/o/r/pull/1" };
  const [t] = tracks({ root: "/r", nwo: "o/r", worktrees: [{ path, branch }], runs: [run], requests: [], prs: [], agents: [] });
  assert.equal(t.group, "done");
  assert.equal(nextStep(t).kind, "remove");
});

// Home's loader core: commands, the cache, one repository, the engine's status. Imports nothing from Herdr; every call to the outside goes through the adapter A
// (createLoader(A)). All state lives in the returned object: each view copy makes its own.
import { cacheLife, newest, slimIssue, slimPr, parseWorktrees, parseRepo, drafts, REPO_SCRIPT, MUSTER_SCRIPT, musterEntry, musterView, tracks, homeGroups, homeRow, backlogRow, pausedBranch, musterErrors, DONE_WINDOW_MS, pickAgent, taskFor, launchArgv, modelFor, withModel, MAPPED, startArgs, kindFor, branchFor, draftBranch, humanize, musterCmd, runArgv, buildWith, modeOf, answerArgv, answeredLine, replyArgv, archiveArgv, archivable, asks, confirmOf, isMerge, RELEASE_CODE, rowAction, pausable } from "./model.js";

export const GIT = ["--no-optional-locks", "-c", "core.fsmonitor=false"];
export const PR_FIELDS = "id,number,title,body,url,isDraft,state,headRefName,mergedAt,updatedAt,author,statusCheckRollup,reviewDecision";
export const GH_TTL = 60000; // gh results are cached across all forge views for this long (shared()); GraphQL budget: 5000 pts/h per user
export const DAY = 86400000;
export const WARM = 30 * 60000;
export const oneByOne = async (fs) => { const out = []; for (const f of fs) out.push(await f()); return out; }; // run thunks one at a time
export const emptyData = () => ({ worktrees: [], docs: {}, prs: [], issues: [], ages: {}, ahead: {}, me: null, repoUrl: null, nwo: null, drafts: [] });
// shared.json keys, per machine + repo root: the last loadRepo result, and the slim open-issue list. Every view paints from these first.
// Issues belong to the GitHub repo, not the checkout: once the snapshot knows its name, every checkout of it (any machine, any clone) shares one list.
export const repoKey = (on, root) => `forge.repo.${on ?? ""}:${root}`;
export const ISSUE_ARGS = ["issue", "list", "--state", "open", "--limit", "500", "--json", "number,title,body,url,labels,author,createdAt"];
export const AGENTS = "forge.agents"; // shared.json: each machine's knownAgents() list, keyed by machine ("" = this computer)
export const MUSTER = "forge.muster."; // shared.json, per machine ("" = this computer): { at, files? } (model.js musterEntry)
export const CLAUDE = { key: "claude", name: "Claude Code", run: ["claude"], installed: true }; // the last resort when no list names an installed agent

// The local part of discovery: the paths listed in the forge-repos file (one per line, # comments, ~ allowed), then each entry of ~/.herdr/worktrees with its sub-directories.
// fs: { readText(path), readdir(path, { withFileTypes: true }) }, both Promises. Unreadable is no lines or no entries.
export async function localFolders(fs, home, listFile) {
  const groups = [], listed = (await fs.readText(listFile).catch(() => null)) ?? "";
  for (const line of listed.split("\n")) { const p = line.replace(/#.*/, "").trim(); if (p) groups.push({ on: null, paths: [p.replace(/^~(?=\/|$)/, home)] }); }
  const base = `${home}/.herdr/worktrees`;
  for (const e of await fs.readdir(base, { withFileTypes: true }).catch(() => [])) {
    const p = `${base}/${e.name}`;
    groups.push({ on: null, paths: [p, ...(await fs.readdir(p, { withFileTypes: true }).catch(() => [])).filter((k) => k.isDirectory()).map((k) => `${p}/${k.name}`)] });
  }
  return groups;
}

// The line an engine command printed, as Home shows it. what: "answer" or "reply".
const printed = (r, what) => ({ text: [r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the ${what} command exited ${r.code}`, bad: r.code !== 0 });
// Runs one engine command of an answer or a Reply, then reads the engine again: the request or the run it was for may be gone from the next status.
async function engine(core, A, argv, what, timeout, on, call) {
  const [cmd, args] = musterCmd(argv);
  try { return printed(await A.exec(cmd, args, { on, timeout }), what); }
  catch (e) { return { text: `The ${what} could not be sent: ${e?.message ?? e}`, bad: true }; }
  finally { await core.loadMuster(on, call, true); }
}

// The step kinds of a row that start an agent (model.js rowAction): the design-needed start, the removal of a merged worktree, the track's next skill.
const AGENT_STEPS = ["design", "remove", "agent"];
// The end of Pause and of a row's step: the two checks that stand in front of every agent start in a track's worktree, then the start.
// read: what the read of the engine gave. it: the track or the row's item. start(): starts the agent, or does the step in the surface's own way.
async function startAgent(core, read, on, it, branch, folder, start) {
  const no = core.unread(on, read) ?? (it.path ? await core.moved(it.path, branch, on) : null);
  if (no) return { refused: no };
  try { return { done: { text: null, bad: false, folder, opened: await start() } }; }
  catch (e) { return { done: { text: `The agent did not start: ${e?.message ?? e}`, bad: true } }; }
}

export function createLoader(A) {
  return {
    force: false, warming: false,
    repos: [], found: { assigned: [], paused: [], merged: [] }, homeErr: null, hereErr: null, meBy: {}, loaded: false, refreshing: false, issuesFor: {},
    // --- data ---
    // failed: exec REJECTED (no cwd, no program, machine unreachable) — not the same as git exiting non-zero ("not a repo").
    async git(args, cwd, on) { try { const r = await A.exec("git", [...GIT, ...args], { cwd, on }); return { ok: r.code === 0, out: (r.stdout ?? "").replace(/\n+$/, "") }; } catch { return { ok: false, out: "", failed: true }; } },
    async gh(args, cwd, on) { try { const r = await A.exec("gh", args, { cwd, on }); return r.code === 0 ? JSON.parse(r.stdout || "[]") : null; } catch { return null; } },
    issuesKey(on, root) { return `forge.issues.${A.cache.get(repoKey(on, root))?.nwo ?? `${on ?? ""}:${root}`}`; },
    // One cache for every forge view (shared(): persisted in shared.json; setShared re-renders every mod copy). Fresh → no call.
    // The 1 s slack keeps a timer that fires every ttl from always landing just inside the window (it would double the real interval).
    // Stores map(data) so big payloads are slimmed first. A failed call returns the last good data (stale beats empty), else null.
    // ponytail: two views expiring together both fetch once; harmless at this rate.
    // `since`: when the data last changed (an entry without one yet: its newest item). Data quiet for long stays fresh longer (cacheLife); quiet = false keeps the base ttl.
    async cachedGh(key, args, cwd, on, ttl = GH_TTL, map = (x) => x, quiet = true) {
      const k = `forge.gh.${key}`, hit = A.cache.get(k), now = Date.now();
      if (hit && !this.force && now - hit.at < cacheLife(ttl, quiet ? hit.since : null, now) - 1000) return hit.data; // force: Home's Refresh button (#36 option 1)
      const data = await this.gh(args, cwd, on);
      if (data === null) return hit?.data ?? null;
      const v = map(data), same = hit && JSON.stringify(hit.data) === JSON.stringify(v);
      A.cache.set(k, { at: now, data: v, since: hit?.since != null && same ? hit.since : hit?.since != null ? now : newest(v) ?? now }); // no since yet (new or pre-quiet entry): seed from the newest item
      return v;
    },
    // --- snapshots: paint the last known state at once, refresh behind it (stale-while-revalidate, every view) ---
    // A repo's last loadRepo result. Written only when it changed: setShared re-renders every mod and rewrites shared.json.
    saveRepo(root, on, d, base) {
      const v = { base, worktrees: d.worktrees, docs: d.docs, ages: d.ages, ahead: d.ahead, repoUrl: d.repoUrl, nwo: d.nwo, drafts: d.drafts }, k = repoKey(on, root);
      if (JSON.stringify(A.cache.get(k)) !== JSON.stringify(v)) A.cache.set(k, v);
    },
    // That snapshot as view data, joined with the cached PR lists, issue list and gh login (whatever their age), or null.
    snap(root, on) {
      const s = A.cache.get(repoKey(on, root)); if (!Array.isArray(s?.worktrees)) return null;
      const { base, ...d } = s, k = `${on ?? ""}:${root}`, o = A.cache.get(`forge.gh.pr-open:${k}`)?.data, m = A.cache.get(`forge.gh.pr-merged:${k}`)?.data;
      return { base: base ?? "origin/main", data: { ...emptyData(), ...d, prs: o && m ? [...o, ...m] : [], issues: A.cache.get(this.issuesKey(on, root))?.data ?? [], me: A.cache.get(`forge.gh.me:${on ?? ""}`)?.data ?? null } };
    },
    knownRepos() { return (A.cache.get("forge.home")?.repos ?? []).map((r) => ({ root: r.root, on: r.on ?? null, worktrees: A.cache.get(repoKey(r.on, r.root))?.worktrees ?? r.data?.worktrees ?? [] })); },
    // The open issues, whole (the views search bodies); a slim copy goes to shared.json for the next open. null: gh failed.
    async loadIssues(root, on) {
      const got = await this.gh(ISSUE_ARGS, root, on); if (!got) return null;
      const slim = got.map(slimIssue), k = this.issuesKey(on, root);
      const hit = A.cache.get(k);
      if (JSON.stringify(hit?.data) !== JSON.stringify(slim) || Date.now() - (hit?.at ?? 0) > 5 * 60000) A.cache.set(k, { at: Date.now(), data: slim }); // unchanged: `at` moves at most every 5 min (each write re-renders every mod)
      return got;
    },
    // Home keeps every repo's issue copy from going cold, so a backlog or Start opened anywhere paints at once, first open included:
    // a copy that is missing or older than WARM is refetched, one repo at a time. ponytail: ~2 gh calls an hour per repo while a Home tab exists.
    async warmIssues(repos) {
      if (this.warming) return; this.warming = true;
      try { for (const { root, on } of repos) if (Date.now() - (A.cache.get(this.issuesKey(on, root))?.at ?? 0) > WARM) await this.loadIssues(root, on); } finally { this.warming = false; }
    },
    // One repo's data, no this.* writes and no seq: the caller (refresh, Home) checks staleness. `prev` supplies keep-what-we-had values; always pass `on` (this.git's defaults are wrong for Home).
    async loadRepo(root, on, prev = emptyData()) {
      // One exec for all of git (model.js REPO_SCRIPT): the base ref (the clone's default branch, verified — origin/HEAD may dangle after a rename; "main" when nothing verifies), the worktrees, the drafts, and each linked worktree's new docs, HEAD time and commits ahead.
      const sh = await A.exec("sh", ["-c", REPO_SCRIPT], { cwd: root, on, timeout: 120000 }).catch(() => null); // one budget for every worktree, where each git call had 30 s; null: could not run (no folder, machine unreachable)
      if (!sh || sh.code !== 0) return { ok: false, error: (!sh ? (on ? `can't reach ${on}` : "can't run git") : "git worktree list failed") + (prev.worktrees.length ? " — showing the last data" : "") }; // never replace tracks with an empty list
      const p = parseRepo(sh.stdout), base = p.base, wt = parseWorktrees(p.porcelain);
      const docs = {}, ages = {}, ahead = {};
      for (const w of wt.filter((w) => !w.main)) {
        const x = p.per[w.path];
        if (!x) { if (prev.docs[w.path]) { docs[w.path] = prev.docs[w.path]; ages[w.path] = prev.ages[w.path] ?? 0; ahead[w.path] = prev.ahead[w.path] ?? null; } continue; } // its folder could not be read: not "no docs", keep what we had (a pruned worktree never gets here: parseWorktrees drops `prunable` blocks)
        docs[w.path] = { design: x.files.find((f) => f.startsWith("docs/decisions/")) ?? null, plan: x.files.find((f) => f.startsWith("docs/plans/")) ?? null, designText: x.designText };
        ages[w.path] = x.age ?? prev.ages[w.path] ?? 0; // a failed read keeps what we had, never 0 (#25)
        ahead[w.path] = x.ahead ?? prev.ahead[w.path] ?? null; // null: unknown (no base ref) — reason() drops the segment (#19)
      }
      const dr = p.status !== null ? drafts(p.status) : (prev.drafts ?? []); // could not run ≠ no drafts
      const key = `${on ?? ""}:${root}`, pl = (state, limit) => ["pr", "list", "--state", state, "--limit", String(limit), "--json", PR_FIELDS];
      const busy = Object.values(ages).some((t) => Date.now() / 1000 - t < 86400); // a commit in a linked worktree today: PRs may open or merge any minute, so no quiet stretch
      const calls = [() => this.cachedGh(`pr-open:${key}`, pl("open", 100), root, on, GH_TTL, (ps) => ps.map(slimPr), !busy),
        () => this.cachedGh(`pr-merged:${key}`, [...pl("merged", 30), "--author", "@me"], root, on, GH_TTL, (ps) => ps.map(slimPr), !busy),
        () => this.cachedGh(`repo:${key}`, ["repo", "view", "--json", "url,nameWithOwner"], root, on, DAY)];
      const [open, done, id] = on ? await oneByOne(calls) : await Promise.all(calls.map((f) => f())); // sequential on a remote: remote exec rule
      const prs = open && done ? [...open, ...done] : null; // tracks() ignores CLOSED; an OPEN PR on a reused branch still wins (model.js)
      return { ok: true, base, worktrees: wt, docs, ages, ahead, prs, repoUrl: id?.url ?? prev.repoUrl ?? null, nwo: id?.nameWithOwner ?? prev.nwo ?? null, drafts: dr }; // a failed lookup keeps the previous identity
    },
    // One status read per machine per GH_TTL for every forge view (the cachedGh rule). The script always exits 0, so a rejected exec,
    // a timeout or any other code is "unknown", changes nothing and gives false. No section at all: no engine here, and a stored entry is cleared.
    async loadMuster(on, call, force = false) {
      const k = MUSTER + (on ?? ""), hit = A.cache.get(k), now = Date.now();
      if (hit && !force && !this.force && now - hit.at < GH_TTL - 1000) return true;
      const r = await A.exec("sh", ["-c", MUSTER_SCRIPT], { on, timeout: 20000 }).catch(() => null);
      if (r?.code !== 0) return false;
      const next = musterEntry(r.stdout, hit);
      if (next) A.cache.set(k, { ...next, at: now }); else if (hit) A.cache.set(k, null); else return true;
      call.changed();
      return true;
    },
    // Each machine's agent-kind list (most picked first) in the cache, so every view and copy draws its launch menus at once. Written only on a change; a failed
    // or unanswered check keeps the last list.
    async loadAgentKinds(on, call) {
      try {
        const v = await A.agentKinds(on, call), all = A.cache.get(AGENTS) ?? {};
        if (v && JSON.stringify(all[on ?? ""]) !== JSON.stringify(v)) A.cache.set(AGENTS, { ...all, [on ?? ""]: v });
      } catch {}
    },
    // Repos = the git roots behind the folders A.folders() names, deduped by machine + git common dir.
    // A rejected exec (unreachable machine, missing folder) is "unknown", not "not a repo": refreshHome keeps that machine's previous repos.
    async discoverRepos() {
      const { groups, machines, ready } = await A.folders();
      const seen = new Map(), unreachable = new Set(), tried = new Set();
      const add = async (cwd, on) => {
        const k = `${on ?? ""}\n${cwd}`; if (tried.has(k)) return false; tried.add(k);
        const r = await this.git(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd, on);
        if (r.failed && on && !unreachable.has(on) && !(await A.exec("true", [], { on }).then(() => true, () => false))) unreachable.add(on); // a rejected exec is also a deleted folder: only a machine that answers nothing is unreachable (else its other repos would sit on stale data)
        if (!r.ok) return false;
        const root = r.out.replace(/\/\.git$/, ""); seen.set(`${on ?? ""}\n${root}`, { root, on: on ?? null }); return true;
      };
      const first = async (g) => { for (const p of g.paths) if (await add(p, g.on)) return; }; // the first path that is a repository names it
      const remote = {};
      for (const g of groups.filter((g) => g.on !== null)) (remote[g.on] ??= []).push(g);
      await Promise.all([ // this computer all at once; each remote machine one exec at a time (it caps concurrent execs)
        ...groups.filter((g) => g.on === null).map(first),
        ...Object.values(remote).map((gs) => oneByOne(gs.map((g) => () => first(g)))),
      ]);
      const name = (r) => `${r.root.split("/").pop()}\n${r.root}\n${r.on ?? ""}`; // a stable order, whatever answered first
      return { repos: [...seen.values()].sort((a, b) => (name(a) < name(b) ? -1 : 1)), unreachable, machines, ready };
    },
    async refreshHome(call, here) {
      this.homeIssues(call, here); // from the snapshot's repos: the shown repo's backlog does not wait for discovery
      if (this.refreshing) return null; this.refreshing = true;
      const forced = this.force; // a click during a running refresh is honoured by a forced run right after it (finally)
      const out = []; let unreachable, ready;
      try {
        const found = await this.discoverRepos(), { repos, machines } = found, slots = [];
        unreachable = found.unreachable; ready = found.ready;
        const noSpaces = !ready; // the layout has not loaded yet (a restored Home tab at app start): a local repo known only through its space would vanish for one tick
        for (const r of this.repos) if (!repos.some((x) => x.root === r.root && x.on === r.on)) {
          if (r.on && (unreachable.has(r.on) || !machines.includes(r.on))) repos.push({ root: r.root, on: r.on, stale: true });
          else if (!r.on && noSpaces) repos.push({ root: r.root, on: null }); // loads normally: the path is on this computer
        }
        const load = async (repo) => { // PR lists come from the shared cache
          const { root, on, stale } = repo, i = repos.indexOf(repo), put = (v) => { slots[i] = v; out.length = 0; out.push(...slots.filter(Boolean)); }; // out keeps discovery's order, whatever finishes first
          const prev = this.repos.find((r) => r.root === root && r.on === on)?.data ?? emptyData();
          if (stale) { put({ root, on, data: prev, error: `can't reach ${on} — showing the last data` }); return; }
          const r = await this.loadRepo(root, on, prev);
          put({ root, on, data: r.ok ? { ...r, prs: r.prs ?? prev.prs } : prev, error: r.ok ? (r.prs ? null : "gh unavailable — PRs may be stale") : r.error });
          if (r.ok) this.saveRepo(root, on, r, r.base);
          if (!this.loaded) { this.repos = [...out]; call.changed(); } // very first load (no snapshot): show each repo as it arrives
        };
        const sinceDay = new Date(Date.now() - DONE_WINDOW_MS).toISOString().slice(0, 10);
        const search = (key, args, map) => this.cachedGh(key, ["search", ...args], A.home(), null, undefined, map);
        const issueFields = "repository,number,title,url,labels,createdAt"; // no body (the cache persists) except the paused search, which keeps only its Branch line
        const [[assigned, paused, merged]] = await Promise.all([ // this computer in parallel; each remote machine one exec at a time
          Promise.all([search("s:assigned", ["issues", "--assignee", "@me", "--state", "open", "--limit", "100", "--json", issueFields]),
            // key s:paused2: a row saved under s:paused has no body and would read as not paused
            search("s:paused2", ["issues", "--author", "@me", "--label", "paused", "--state", "open", "--limit", "100", "--json", issueFields + ",body"], (rows) => rows.map((row) => ({ ...row, body: /^Branch: `[^`\s]+`.*$/m.exec(row.body ?? "")?.[0] ?? "" }))),
            search("s:merged", ["prs", "--author", "@me", "--merged-at", `>=${sinceDay}`, "--limit", "100", "--json", "id,repository,number,title,url,closedAt"])]),
          ...repos.filter((r) => !r.on).map(load),
          ...[...new Set(repos.filter((r) => r.on).map((r) => r.on))].map((m) => oneByOne(repos.filter((r) => r.on === m).map((r) => () => load(r)))),
        ]);
        this.repos = out;
        this.found = { assigned: assigned ?? this.found.assigned, paused: paused ?? this.found.paused, merged: merged ?? this.found.merged };
        this.homeErr = [assigned, paused, merged].includes(null) ? "gh search unavailable — Up next/Done may be stale" : null;
        const meBy = {};
        for (const { root, on } of out) if (!((on ?? "") in meBy)) meBy[on ?? ""] = (await this.cachedGh(`me:${on ?? ""}`, ["api", "user"], root, on, DAY, (u) => u.login)) ?? this.meBy[on ?? ""]; // one lookup per machine, sequential
        this.meBy = meBy; this.loaded = true;
        this.saveHome();
        call.changed();
        const asked = new Set(); // each machine's agent list, one machine at a time and after Home's data is drawn; a machine that did not answer is not asked
        for (const r of out) { const m = r.on ?? null; if (asked.has(m) || (m && unreachable.has(m)) || r.error?.startsWith("can't reach")) continue; asked.add(m); await this.loadAgentKinds(m, call); await this.loadMuster(m, call); }
        this.homeIssues(call, here); // a repo the snapshot did not know yet; after the agent checks, so its gh call never overlaps one on a remote
        call.changed();
        this.warmIssues(out.filter((r) => !r.error)); // not awaited: the refresh is done, this trickles behind it
      } finally { this.refreshing = false; if (forced) this.force = false; call.changed(); }
      return { repos: out, unreachable, ready };
    },
    // Home's last result in shared.json, so a new Home tab paints at once and refreshes behind it: the repo list here, each repo's data
    // under its own key (saveRepo), PR lists read back from their gh cache entries, whatever their age.
    // ponytail: one snapshot for all Home copies; the last refresh to finish wins, which is fine — they read the same sources.
    saveHome() {
      const v = { repos: this.repos.map(({ root, on, error }) => ({ root, on, error })), found: this.found, meBy: this.meBy };
      if (JSON.stringify(A.cache.get("forge.home")) !== JSON.stringify(v)) A.cache.set("forge.home", v);
    },
    seedHome() {
      const h = A.cache.get("forge.home"); if (!h?.repos) return;
      this.repos = h.repos.map((r) => ({ root: r.root, on: r.on ?? null, error: r.error ?? null, data: this.snap(r.root, r.on)?.data ?? { ...emptyData(), ...r.data } })); // r.data: a snapshot written before repos had their own keys
      this.found = h.found ? { ...h.found, merged: (h.found.merged ?? []).filter((p) => !p.run) } : this.found; this.meBy = h.meBy ?? {}; this.loaded = true; // run: rows a Home saved when it still asked GitHub for each run's pull request; the engine's run_state says it now
    },
    // Its open issues, refetched at most once per GH_TTL; Home renders them from the shared copy (loadIssues writes it).
    // ponytail: a Home tab left open in the background keeps the active space's repo warm (one gh call a minute), which also makes Backlog and Start open fresh there.
    homeIssues(call, here) {
      const h = here(); if (!h) return;
      const k = this.issuesKey(h.on, h.root); if (Date.now() - (this.issuesFor[k] ?? 0) < GH_TTL - 1000) return;
      this.issuesFor[k] = Date.now();
      call.spawn(async (call) => { const got = await this.loadIssues(h.root, h.on); if (!got) this.issuesFor[k] = 0; this.hereErr = got ? null : "gh unavailable — the backlog may be stale"; call.changed(); });
    },
    homeModel() { // live: A.agents() changes re-render the view by themselves
      const repos = this.repos.map(({ root, on, data }) => {
        const ag = A.agents(on), mu = this.musterOf(on);
        return { root, on, nwo: data.nwo, drafts: data.drafts, tracks: tracks({ worktrees: data.worktrees, docs: data.docs, prs: data.prs, agents: ag, ages: data.ages, ahead: data.ahead, me: this.meBy[on ?? ""] ?? null, runs: mu?.runs, requests: mu?.requests, root, nwo: data.nwo }) }; // that machine's gh user filters Done
      });
      const muster = Object.fromEntries([...new Set(this.repos.map((r) => r.on ?? ""))].map((m) => [m, this.musterOf(m || null)]).filter(([, v]) => v));
      return homeGroups({ repos, muster, ...this.found });
    },
    // Home's data as lanes of rows (model.js homeRow / backlogRow). here: the shown repository { root, on } or null. A row holds no action: a surface adds its own.
    homeLanes(here, now = Date.now()) {
      const groups = this.homeModel(), BACKLOG_ROWS = 8;
      const lanes = groups.filter((g) => this.loaded || g.key !== "done") // Done needs this.meBy: hidden until the first load ends
        .map((g) => ({ key: g.key, title: g.title, count: g.items.length, rows: g.items.map((it) => ({ ...homeRow(g.key, it, now), on: it.on ?? null, run: it.run ?? null, item: it })) }));
      if (here) { // the shown repo's backlog, minus what is already a track or listed under Up next
        const cached = A.cache.get(this.issuesKey(here.on, here.root))?.data;
        const skip = new Set(groups.flatMap((g) => g.items).filter((it) => it.root === here.root && (it.on ?? null) === here.on).flatMap((it) => (it.issue ? [it.issue.number] : it.merged ? [] : it.issues ?? [])));
        const open = (cached ?? []).filter((i) => !skip.has(i.number) && pausedBranch(i) === null);
        const name = here.root.split("/").pop(), lane = { key: "backlog", title: `Backlog · ${here.on ? `${name} @ ${here.on}` : name}`, here, loading: !cached, count: open.length,
          rows: open.slice(0, BACKLOG_ROWS).map((i) => ({ ...backlogRow(i, now), issue: i })) };
        const p = lanes.findIndex((l) => l.key === "planned");
        lanes.splice(p < 0 ? lanes.length : p + 1, 0, lane);
      }
      const errs = [this.homeErr, here ? this.hereErr : null, ...this.repos.filter((r) => r.error).map((r) => { const n = r.root.split("/").pop(); return `${r.on ? `${n} @ ${r.on}` : n}: ${r.error}`; })].filter(Boolean); // every source that failed, for the one header indicator (hereErr only while its backlog is shown: a stale one would also freeze the badge)
      const musterErrs = [...new Set(this.repos.map((r) => r.on ?? ""))].flatMap((m) => musterErrors(A.cache.get(MUSTER + m)).map((e) => (m ? `${e} @ ${m}` : e)));
      const shown = lanes.filter((l) => l.key === "needs" || l.key === "backlog" || l.rows.length || errs.length); // an empty lane is not drawn, unless a source failed: then empty may only mean "could not load", and the lane says so
      return { lanes: shown, errs, musterErrs };
    },
    async hasBranch(root, on, b) { return (await this.git(["show-ref", "--verify", "--quiet", `refs/heads/${b}`], root, on)).ok; },
    async onOrigin(root, on, b) { // exit 2 = no such branch; anything else non-zero (network, auth) must not pass for "absent"
      const r = await A.exec("git", [...GIT, "ls-remote", "--exit-code", "--heads", "origin", `refs/heads/${b}`], { cwd: root, on });
      if (r.code === 2) return false;
      if (r.code !== 0) throw new Error(`can't check origin for ${b}: ${(r.stderr || "git ls-remote failed").trim()}`);
      return true;
    },
    // That machine's home: Herdr's worktree path rule is ~/.herdr/worktrees/<repo>/<branch-with-dashes> on the space's machine. Pattern: mods/worktree/main.js:136.
    async homeOf(on) {
      if (!on) return A.home();
      const r = await A.exec("sh", ["-c", 'printf %s "$HOME"'], { on }); // rejects if unreachable: start()'s catch shows it
      if (r.code !== 0 || !r.stdout.trim()) throw new Error(`can't read the home folder on ${on}`);
      return r.stdout.trim();
    },
    // The answers a repo preselects, read once per repo through hooks/dev-loop.sh, the one reader of the dev-loop file. Its text is read here and run
    // where the repo is, so a connected machine needs no forge. It cannot run: null (nothing is preselected).
    async devLoopText(root, on, scriptPath) {
      const script = await A.exec("cat", [scriptPath]).catch(() => null);
      const r = script?.code === 0 ? await A.exec("bash", ["-c", script.stdout], { cwd: root, on, timeout: 20000 }).catch(() => null) : null;
      return r?.code === 0 ? r.stdout : null;
    },
    async devLoop(root, on, scriptPath) {
      const text = await this.devLoopText(root, on, scriptPath);
      return text === null ? null : { buildWith: buildWith(text), fileMode: modeOf(text) };
    },
    // An agent tab at path. task: prose, sent as is, or { skill, args }, written in the agent's own skill syntax (model.js taskFor).
    // agent: the entry the person picked; else the one on track, else the most-picked installed one (model.js pickAgent), else claude (also when the check fails).
    // model: a model name (haiku), or null for the agent's own model. script: the path of hooks/dev-loop.sh, read only for a kind whose models the dev-loop file names.
    async openAgent(path, task, { agent = null, on = null, track = null, model = null, script = null } = {}) {
      agent ??= pickAgent(this.agentList(on) ?? await A.agentKinds(on).catch(() => null), track?.agents) ?? CLAUDE;
      const text = typeof task === "string" ? task : taskFor(agent.key, task.skill, task.args);
      const lines = model && script && MAPPED.includes(agent.key) ? await this.devLoopText(path, on, script) : null;
      return A.openAgent({ folder: path, on, argv: withModel(launchArgv(agent), model && modelFor(agent.key, model, lines)), task: text });
    },
    // Always a worktree (the design: a track is a worktree), at Herdr's path so the spaces sidebar nests it under the repo. Sandboxed makes none: the agent
    // reads the work, then starts a run. Gives { ok, path, task } for the caller to open, or { ok: false, message }; errors are thrown.
    async prepareStart({ root, on, base, repoName, issue, title, brief, alsoIssue, mode, agent, way, say }) {
      const fromPaused = pausedBranch(issue) !== null; let branch = branchFor(issue, title);
      if (way === "sandboxed") { // Sandboxed: an agent tab in the main checkout reads the work, then starts a run for it. /forge:start makes no worktree first, so a run start leaves none behind
        if (fromPaused) return { ok: false, message: "This issue was paused with work on its branch. Choose Full access to resume it." }; // the engine would start a fresh branch from the base
        say("Opening the agent…");
        return { ok: true, path: root, task: { skill: "start", args: startArgs({ issue, title, brief, mode, agent: kindFor(agent.key) }) } };
      }
      await this.git(["fetch", "-q", "origin", "main"], root, on);
      const has = (b) => this.hasBranch(root, on, b), onOrigin = (b) => this.onOrigin(root, on, b);
      if (!fromPaused && await has(branch)) { // never silently reuse a branch that isn't this paused issue's: first free -2, -3, …
        const base = branch; let n = 2;
        for (; n <= 9; n++) { branch = `${base}-${n}`; if (!(await has(branch)) && !(await onOrigin(branch))) break; }
        if (n > 9) throw new Error(`${base} and ${base}-2…-9 are all taken — pick another title.`);
      }
      say("Creating worktree…");
      let exists = await has(branch);
      if (fromPaused && !exists && await onOrigin(branch)) { // a paused issue from another machine: resume its work, not a fresh branch from main
        const f = await this.git(["fetch", "-q", "origin", `${branch}:${branch}`], root, on);
        if (!f.ok) throw new Error(`could not fetch ${branch} from origin`);
        exists = true;
      } else if (fromPaused && exists && await onOrigin(branch)) await this.git(["fetch", "-q", "origin", `${branch}:${branch}`], root, on); // fast-forward a stale local paused branch; a non-ff or checked-out branch is left as is
      const path = `${await this.homeOf(on)}/.herdr/worktrees/${repoName}/${branch.replace(/\//g, "-")}`; // Herdr's worktree path rule: branch with / as -
      const r = await A.exec("git", [...GIT, "worktree", "add", ...(exists ? [path, branch] : ["--no-track", "-b", branch, path, base])], { cwd: root, on });
      if (r.code !== 0) return { ok: false, message: (r.stderr || "git worktree add failed").trim() };
      return { ok: true, path, task: { skill: "start", args: startArgs({ issue, title, brief, alsoIssue, mode }) } };
    },
    // A draft's Sandboxed start: the engine makes the worktree (through its multiplexer), the card and the pane. It always runs on files, where Home can answer.
    // The engine removes the draft it took.
    async draftRun({ root, on, draft, agent, mode, say, call }) {
      say("Reading the draft…");
      const branch = draftBranch(draft.plan ? await A.readText(`${root}/${draft.plan}`, on) : null, draft.slug);
      if (await this.hasBranch(root, on, branch) || await this.onOrigin(root, on, branch)) return { ok: false, message: `The branch ${branch} already exists. Name another in the plan's header.` }; // the engine's worktree code would reuse its work or refuse after making a card
      const m = this.musterOf(on), from = draft.plan ? "plan" : "design", file = draft.plan ?? draft.design, title = humanize(draft.slug);
      if (!m?.starts) return { ok: false, message: "Nothing on this machine can start a run now. Choose Full access." };
      say("Starting the run…");
      const [cmd, args] = musterCmd(runArgv({ root, branch, title, from, file, kind: kindFor(agent.key), mode: m.has.includes("mode") ? mode : null }));
      const r = await A.exec(cmd, args, { cwd: root, on, timeout: 600000 }); // it returns once the first role has its brief
      if (r.code !== 0) return { ok: false, message: (r.stderr || r.stdout || "The run did not start.").trim().split("\n").pop().replace(/^muster launch: /, "") };
      let launched; try { launched = JSON.parse(r.stdout.trim().split("\n").pop()); } catch { // the run exists: a second Start would launch a duplicate
        await this.loadMuster(on, call, true); return { ok: true, started: true, worktree: null, branch, message: "The run started, but its output could not be read: open Home to find the run." };
      }
      await this.loadMuster(on, call, true);
      return { ok: true, started: true, worktree: launched.worktree ?? launched.launch?.path ?? null, branch };
    },
    // What web Home's Track page shows of one track beside its row. t: a track row's item (with root and on). tab: design, plan, pr or issues; only that one is read.
    // error: what could not be read. log: the last commits, or null when git failed. Native Home's track pane reads its own (loadDoc in main.js), for its editor.
    async trackDetail(t, tab) {
      const on = t.on ?? null, out = { text: null, issues: [], log: null, error: null };
      if (tab === "design" || tab === "plan") {
        if (t[tab]) try { out.text = await A.readText(`${t.path}/${t[tab]}`, on); } catch (e) { out.error = `can't read ${t[tab]}: ${e?.message ?? e}`; }
      } else if (tab === "pr" && t.pr) {
        const r = await this.cachedGh(`prbody:${on ?? ""}:${t.root}:${t.pr.number}`, ["pr", "view", String(t.pr.number), "--json", "body"], t.root, on);
        out.text = r ? r.body ?? "" : null; if (!r) out.error = "couldn't load the description";
      } else if (tab === "issues") {
        const nwo = this.repos.find((r) => r.root === t.root && (r.on ?? null) === on)?.data.nwo;
        const got = await oneByOne(t.issues.map((n) => async () => (await this.cachedGh(`issue:${on ?? ""}:${t.root}:${n}`, ["issue", "view", String(n), "--json", "number,title,url,state"], t.root, on)) ?? { number: n, failed: true, url: nwo ? `https://github.com/${nwo}/issues/${n}` : null }));
        out.issues = got.filter((i) => i.failed || i.url?.includes("/issues/")); // gh issue view resolves PR numbers too
      }
      const lg = await this.git(["log", "-6", "--format=%h%x09%cr%x09%s"], t.path, on);
      if (lg.ok) out.log = lg.out.split("\n").filter(Boolean).map((l) => { const [hash, when, ...s] = l.split("\t"); return { hash, when, subject: s.join("\t") }; });
      return out;
    },
    // --- engine actions (docs/decisions/2026-12-13-home-engine-actions.md) ---
    // ponytail: the engine actions (answer, reply, archive, pause, step) live in the loader core because it has the runner (A.exec), the read of the engine
    // (loadMuster), the agent start (openAgent) and both adapters. They are a candidate for a file of their own. Move them out when one of these comes: a sixth
    // engine action, a second kind of token, or state that an action keeps between two calls.
    // Each action does the whole thing: its checks, the command, the printed line, the read of the engine after. Each gives exactly one of
    // { done: { text, bad } } (it ran: the line to show), { confirm: { text, token, label, again } } (ask first, then send token back as confirmed) and
    // { refused: text } (nothing ran). A Home gives the input and draws the result. It runs none of these commands by itself.
    // One answer to a request. input: { allow } | { deny, message? } | { text } | { picks: [label | [labels]] }, or a function that gives it for the request as
    // the engine has it now (web Home reads its form by that request's questions). confirmed: the token of the confirm the person said yes to, or null.
    // A pick must be one of its question's choices. A pick that confirmOf asks about gives confirm first; a yes counts only when the token is that of the
    // request as it is now (the engine is read first: a confirm can be open for long). The token covers the words shown, the pick, the questions, the choices and the release.
    async answer(id, input, { on = null, call, confirmed = null, code = null } = {}) {
      if (confirmed !== null) { const no = this.unread(on, await this.loadMuster(on, call, true)); if (no) return { refused: no }; } // #571: a yes over a failed read could count for a request that changed
      const m = this.musterOf(on), q = (m?.requests ?? []).find((x) => x.id === id);
      if (!q) return { refused: "That request is gone: it was answered or it ended." };
      if (typeof input === "function") input = input(q);
      if (q.release && input.text != null) return { refused: "A release request takes a choice, not a note." }; // a note equal to a choice's label counts as that choice and skips the confirm and the code
      if (input.picks) {
        if (input.picks.some((p, i) => [p ?? []].flat().some((v) => !(q.choices[i] ?? []).includes(v)))) return { refused: "That choice is not one of this request's." };
        const of = (m.runs ?? []).find((r) => r.card === q.run_card) ?? null; // the request's run, for its base branch
        const look = (q, mm) => {
          const of = (mm.runs ?? []).find((r) => r.card === q.run_card) ?? null; // the request's run, for its base branch
          const label = [input.picks[0] ?? []].flat().find((v) => confirmOf(q, q.choices[0].indexOf(v), of)); // confirmOf reads question 0's choices and actions, so only its picks can ask
          const j = label == null ? -1 : q.choices[0].indexOf(label), checks = isMerge(q, j) && q.checks ? ` Checks: ${q.checks}.` : "";
          const text = label == null ? null : confirmOf(q, j, of) + checks;
          const token = (A.digest ?? ((s) => s))(JSON.stringify([text, label ?? null, q.questions, q.choices, q.release ?? null])); // the pick too: a yes for one choice is never a yes for another
          const ask = !!(q.release && (label === "Release now" || label === "Roll back") && A.checkCode); // a Release and a roll back both move the deploy branch: each asks for the release code when this surface can check one
          const stop = confirmed !== null && confirmed !== token && text === null ? { refused: "That request changed. Nothing ran. Read it again, then answer." }
            : text !== null && confirmed !== token ? { confirm: { text, token, label, again: confirmed !== null, ...(ask ? { code: true } : {}) } } : null;
          return { token, ask, stop };
        };
        const first = look(q, m);
        if (first.stop) return first.stop;
        if (first.ask) {
          const c = await A.checkCode(code);
          if (c !== "ok") return { refused: RELEASE_CODE[c] ?? RELEASE_CODE.failed };
          const no = this.unread(on, await this.loadMuster(on, call, true)); if (no) return { refused: no }; // the check took time: read the engine again
          const m2 = this.musterOf(on), q2 = (m2?.requests ?? []).find((x) => x.id === id);
          if (!q2) return { refused: "That request is gone: it was answered or it ended." };
          const again = look(q2, m2);
          if (again.token !== first.token) return again.stop;
        }
      }
      const a = answerArgv(q, input);
      if (a.error) return { refused: a.error };
      const done = await engine(this, A, a.argv, "answer", 120000, on, call); // a Merge runs gh pr merge inside this call
      return { done: done.bad ? done : { ...done, text: answeredLine(q, input, done.text) } };
    },
    // One Reply to the agent of a Full access run. The engine's reply key says when a Reply is safe; Home never decides that by itself.
    async reply(card, text, { on = null, call } = {}) {
      const of = (this.musterOf(on)?.runs ?? []).find((r) => r.card === card);
      if (!of || !of.reply) return { refused: "A reply cannot be sent to that run now." };
      const a = replyArgv(of, text);
      if (a.error) return { refused: a.error };
      return { done: await engine(this, A, a.argv, "reply", 60000, on, call) };
    },
    // Archives one run, after a read of the engine: the run can work again since the surface drew it. The surface asks first in its own way (web Home: a
    // confirm page; native Home: a second tap). done.text is null when it worked.
    async archive(card, { on = null, call } = {}) {
      const no = this.unread(on, await this.loadMuster(on, call, true)); // #572: the run can work again since the last read
      if (no) return { refused: no };
      const m = this.musterOf(on), of = (m?.runs ?? []).find((r) => r.card === card);
      if (!of || !archivable(of, asks(m.requests, of))) return { refused: "That run cannot be archived now." };
      const [cmd, args] = musterCmd(archiveArgv(of));
      let done = { text: null, bad: false };
      try { const r = await A.exec(cmd, args, { on, timeout: 30000 }); if (r.code !== 0) done = { text: `Archive failed: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`, bad: true }; }
      catch (e) { done = { text: `Archive failed: ${e?.message ?? e}`, bad: true }; }
      await this.loadMuster(on, call, true);
      return { done };
    },
    // Why an action must run nothing after that read of the engine, or null. read: what loadMuster gave. A run can own a worktree since the last read, so a
    // failed read stops the action: the last good data may not show that run. No engine on the machine is no failure.
    unread(on, read) {
      const e = A.cache.get(MUSTER + (on ?? "")), lost = !!e?.files?.error;
      return read !== false && !lost ? null : `The runs on this machine could not be read${lost ? ` (${musterErrors(e).join(" · ")})` : ""}. Nothing ran. Try again.`;
    },
    // Why an agent must not start in that worktree, or null. A skill works on the branch the folder is on now. Git says which: the loaded data can be as old
    // as what the surface shows. branch: the one the surface showed.
    async moved(path, branch, on) {
      const r = await this.git(["branch", "--show-current"], path, on);
      if (!r.ok) return "The branch of that worktree could not be read. Nothing ran.";
      const now = r.out || "(detached)"; // as tracks() names it
      return now === branch ? null : `That worktree is now on ${now}, not on ${branch || "the branch the page showed"}. Nothing ran. Try again after the next refresh.`;
    },
    // Pause: the pause skill in a track's worktree. find(): the track as the surface's data has it now, or null; it is called after the read of the engine,
    // because a run can own the worktree since the last read. branch: the branch the surface showed. agent: the agent kind the person picked, or null.
    // done: { text: null, bad: false, folder, opened } (opened: what the adapter's openAgent gave), or { text, bad: true } when the agent did not start.
    // Nothing is read after the start: an agent that started a moment ago has changed nothing in the engine.
    async pause(find, { branch = "", agent = null, on = null, call } = {}) {
      const read = await this.loadMuster(on, call, true), it = find();
      if (!pausable(it)) return { refused: "That track cannot be paused now." };
      return startAgent(this, read, on, it, branch, it.path, () => this.openAgent(it.path, { skill: "pause" }, { agent, on, track: it }));
    },
    // A row's step that starts an agent (AGENT_STEPS). find(): { lane, row } as the surface's data has them now, or null; called after the read of the engine.
    // label: the step's label the surface showed (a row that now offers another step runs nothing). branch: the branch it showed, for a row with a worktree.
    // root: the main checkout that a design start and a removal work from (default: the item's). instead(s, it): the surface's own way to do the step, after
    // the checks: true when it did it (native Home: Herdr's Remove worktree dialog), false to let the agent start. done: as for pause; opened is null when
    // instead did it. script: the path of hooks/dev-loop.sh, for a step that names a model (openAgent).
    async step(find, { label, branch = "", agent = null, on = null, call, root = null, instead = null, script = null } = {}) {
      const read = await this.loadMuster(on, call, true), at = find(), s = at ? rowAction(at.lane, at.row).step : null;
      if (!s || !AGENT_STEPS.includes(s.kind)) return { refused: "That row has no step to start now." };
      if (s.label !== label) return { refused: `This row changed. It now shows “${s.label}”. Nothing ran.` };
      const it = at.row.item, folder = s.kind === "agent" ? s.path : root ?? it.root; // an agent step works in the track's worktree; the design start and the removal work from the main checkout
      return startAgent(this, read, on, it, branch, folder, async () => (instead && await instead(s, it) ? null : this.openAgent(folder, s.task, { agent, on, model: s.model, script, ...(s.kind === "design" ? {} : { track: it }) })));
    },
    // Saves the text of a track's design or plan (native Home's save rule, for both Homes): write when the file is still what the person started from, else
    // 3-way merge (git merge-file) and, on a conflict, an agent resolves the markers. it: the track's item. tab: "design" | "plan". text: what the person wrote.
    // base: the file's text when they started. Gives exactly one of { done: { text, bad } } or { refused: text }. The agent start has no `unread` or `moved` check:
    // the file is already written.
    async saveDoc(it, tab, text, base, { agent = null, on = null } = {}) {
      if ((tab !== "design" && tab !== "plan") || !it?.path || !it?.[tab]) return { refused: "That file is not on this track now. Nothing was saved." };
      const path = `${it.path}/${it[tab]}`, saved = { done: { text: "Saved.", bad: false } }; let tmp = null;
      try {
        try { await A.writeText(path, text, base); return saved; } catch { /* stale: merge below */ }
        const raw = await A.readText(path, on).catch(() => null), theirs = raw ?? "";
        if (raw === text) return saved; // a Save sent twice
        if (raw?.includes("\n<<<<<<< yours\n") || raw?.startsWith("<<<<<<< yours\n")) return { refused: "The file still has conflict markers that an agent is resolving. Nothing was saved. Your text is still in the box." }; // a second Save after a conflict: no nested markers, no second agent
        tmp = `${await A.scratch()}/${Date.now()}-${Math.random().toString(36).slice(2)}`;
        await Promise.all([A.writeText(`${tmp}.base`, base, null), A.writeText(`${tmp}.ours`, text, null), A.writeText(`${tmp}.theirs`, theirs, null)]);
        const r = await A.exec("git", ["merge-file", "-p", "-L", "yours", "-L", "before", "-L", "agent", `${tmp}.ours`, `${tmp}.base`, `${tmp}.theirs`], { on });
        // merge-file exits with the conflict count (0..127); anything else (a null code from a kill, 255) is an error with empty stdout, never written over the file.
        if (!(Number.isInteger(r.code) && r.code >= 0 && r.code <= 127)) return { refused: `The merge failed: ${(r.stderr || "git merge-file error").trim()}. Nothing was saved. Your text is still in the box.` };
        try { await A.writeText(path, r.stdout, raw); }
        catch { return { refused: "The file changed again while it was saved. Nothing was saved. Your text is still in the box. Save again." }; }
        if (r.code === 0) return { done: { text: "Merged with the agent's edit and saved.", bad: false } };
        try {
          await this.openAgent(it.path, `Resolve the conflict markers in ${it[tab]} (yours = the person's edit, agent = your earlier write); keep both intents, then stop.`, { agent, on, track: it });
          return { done: { text: "Saved with conflict markers. An agent is resolving them.", bad: false } };
        } catch (e) { return { done: { text: `Saved with conflict markers, and no agent started: ${e?.message ?? e}`, bad: true } }; }
      } catch (e) { return { refused: `The save failed: ${e?.message ?? e}. Your text is still in the box.` }; }
      finally { if (tmp) A.exec("rm", ["-f", `${tmp}.base`, `${tmp}.ours`, `${tmp}.theirs`]).catch(() => {}); }
    },
    musterOf(on) { return musterView(A.cache.get(MUSTER + (on ?? ""))); },
    agentList(on) { return A.cache.get(AGENTS)?.[on ?? ""] ?? null; }
  };
}

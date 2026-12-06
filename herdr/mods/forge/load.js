// Home's loader core: commands, the cache, one repository, the engine's status. Imports nothing from Herdr; every call to the outside goes through the adapter A
// (createLoader(A)). All state lives in the returned object: each view copy makes its own.
import { cacheLife, newest, slimIssue, slimPr, parseWorktrees, parseRepo, drafts, REPO_SCRIPT, MUSTER_SCRIPT, musterEntry, musterView } from "./model.js";

export const GIT = ["--no-optional-locks", "-c", "core.fsmonitor=false"];
export const PR_FIELDS = "number,title,body,url,isDraft,state,headRefName,mergedAt,updatedAt,author";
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
export const MUSTER = "forge.muster."; // shared.json, per machine ("" = this computer): { at, files?, hermes? } (model.js musterEntry)
export const CLAUDE = { key: "claude", name: "Claude Code", run: ["claude"], installed: true }; // the last resort when no list names an installed agent

export function createLoader(A) {
  return {
    force: false, warming: false,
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
    // a timeout or any other code is "unknown" and changes nothing. No section at all: no engine here, and a stored entry is cleared.
    async loadMuster(on, call, force = false) {
      const k = MUSTER + (on ?? ""), hit = A.cache.get(k), now = Date.now();
      if (hit && !force && !this.force && now - hit.at < GH_TTL - 1000) return;
      const r = await A.exec("sh", ["-c", MUSTER_SCRIPT], { on, timeout: 20000 }).catch(() => null);
      if (r?.code !== 0) return;
      const next = musterEntry(r.stdout, hit);
      if (next) A.cache.set(k, { ...next, at: now }); else if (hit) A.cache.set(k, null); else return;
      call.changed();
    },
    // Each machine's agent-kind list (most picked first) in the cache, so every view and copy draws its launch menus at once. Written only on a change; a failed
    // or unanswered check keeps the last list.
    async loadAgentKinds(on, call) {
      try {
        const v = await A.agentKinds(on, call), all = A.cache.get(AGENTS) ?? {};
        if (v && JSON.stringify(all[on ?? ""]) !== JSON.stringify(v)) A.cache.set(AGENTS, { ...all, [on ?? ""]: v });
      } catch {}
    },
    musterOf(on) { return musterView(A.cache.get(MUSTER + (on ?? ""))); },
    agentList(on) { return A.cache.get(AGENTS)?.[on ?? ""] ?? null; }
  };
}

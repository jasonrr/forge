// forge: the dev-loop's work, one track per worktree of the shown repo. Views in one mod, chosen by route() from props():
// Home {view:"home"}; track pane {view:"track"} or {track}; backlog {view:"backlog"}; Start ({view:"start"} or the mod.open overlay); and the "moved" notice for an old docked block. Stored state: only the shared gh cache, each machine's agent list and each machine's last hand-off status (shared()); everything else is derived
// from git worktrees, the docs on each branch, gh PRs/issues and the host's agents.
import { View, div } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle, TextView, InputState, Input, TextareaState, Textarea, EditorState, Editor, Popover } from "gpui-base";
import { spaces, panes, agents, focused, exec, readTextFile, writeTextFile, watchFolder, theme, settings, run, props, home, appHome, knownAgents, openOverlay, closeOverlay, setShared, shared, setBadge } from "herdr";
import { writeFile, mkdir, readdir, readFile } from "fs/promises"; // allowed: writes under ~/.config/herdr-app, reads under home (AGENTS.md "Other built-ins")
import { nextLabel, chip, lead, parseWorktrees, kind, planTasks, tracks, agentsOn, takenIssues, isParked, parkedFrom, branchFor, shelfBranch, slimPr, trackFor, homeGroups, drafts, DONE_WINDOW_MS, cacheLife, newest, REPO_SCRIPT, parseRepo, MUSTER_SCRIPT, musterEntry, musterView, musterErrors, slimIssue, repoFor, spaceFor, homeRow, backlogRow, pickAgent, taskFor, launchArgv, answerArgv, confirmOf, musterCmd, archivable, archiveArgv, kindFor, canHandOff, HAND_OVER, WAYS, buildWith, decideOf, startsFrom, docFor, handOffGap, handOffArgv, humanize, draftBranch, ownsTree, designArgs } from "./model.js";
import { RADIUS, TEXT, tokens, Icon, Spinner, Button, Skeleton, SectionHeader, KeyHints, Mono, Field, Radio } from "./ui.js";

const GIT = ["--no-optional-locks", "-c", "core.fsmonitor=false"];
const PR_FIELDS = "number,title,body,url,isDraft,state,headRefName,mergedAt,updatedAt,author";
const GH_TTL = 60000; // gh results are cached across all forge views for this long (shared()); GraphQL budget: 5000 pts/h per user
const DAY = 86400000, WARM = 30 * 60000;
const OVERLAY = 720; // the Start dialog, px square; mod.json "overlay" (the mod.open path) must say the same — JSON, so it cannot import this
const MONO = (el) => el.font_family(settings().font_family); // the terminal's mono font (AGENTS.md: settings().font_family)
const ago = (sec) => { const d = Math.max(0, Date.now() / 1000 - sec); return d < 3600 ? `${Math.floor(d / 60)}m` : d < 86400 ? `${Math.floor(d / 3600)}h` : `${Math.floor(d / 86400)}d`; };
const since = (iso) => ago(Date.parse(iso) / 1000);
// theme() colors are "#rrggbb" or "#rrggbbaa" (border is #ffffff18); add alpha only to the 6-digit ones.
const NONE = "#00000000"; // gpui takes only #rgb/#rrggbb/#rrggbbaa literals — never "transparent"
const alpha = (c, aa) => (/^#[0-9a-f]{6}$/i.test(c) ? c + aa : c);

// Where the person is: the space, the focused pane, or a terminal pane in the same tab. Read once at init by the views opened without a root (init: this.here), and on clicks.
function location() {
  const space = spaces().find((s) => s.active), f = focused();
  if (!space) return {}; // its machine's layout is loading: no cwd, so nothing runs locally on a remote path
  const all = panes(), pane = f?.pane ? all.find((p) => p.pane === f.pane) : null;
  const sibling = f?.tab ? all.find((p) => p.tab === f.tab && p.cwd) : null;
  // A focused mod pane (Home, a track pane) has no folder of its own: focused().cwd and the space's folder can both be the home folder
  // while every terminal of the space sits in the repo (seen live). So ask the terminals: the focused one, one beside it, any in this space.
  const tabs = new Set((space.tabs ?? []).map((tb) => tb.id)), inSpace = all.find((p) => tabs.has(p.tab) && p.cwd);
  const term = pane ? (pane.terminal ? pane.cwd : null) : f?.cwd; // no pane: a focused layout terminal block, which focused().cwd describes
  return { cwd: term || sibling?.cwd || inSpace?.cwd || f?.cwd || space.folder, machine: space.machine ?? null };
}

const oneByOne = async (fs) => { const out = []; for (const f of fs) out.push(await f()); return out; }; // run thunks one at a time
const emptyData = () => ({ worktrees: [], docs: {}, prs: [], issues: [], ages: {}, ahead: {}, me: null, repoUrl: null, nwo: null, drafts: [] });
// shared.json keys, per machine + repo root: the last loadRepo result, and the slim open-issue list. Every view paints from these first.
// Issues belong to the GitHub repo, not the checkout: once the snapshot knows its name, every checkout of it (any machine, any clone) shares one list.
const repoKey = (on, root) => `forge.repo.${on ?? ""}:${root}`, issuesKey = (on, root) => `forge.issues.${shared(repoKey(on, root))?.nwo ?? `${on ?? ""}:${root}`}`;
const ISSUE_ARGS = ["issue", "list", "--state", "open", "--limit", "500", "--json", "number,title,body,url,labels,author,createdAt"];
const AGENTS = "forge.agents"; // shared.json: each machine's knownAgents() list, keyed by machine ("" = this computer)
const MUSTER = "forge.muster."; // shared.json, per machine ("" = this computer): { at, files?, hermes? } (model.js musterEntry)
const CLAUDE = { key: "claude", name: "Claude Code", run: ["claude"], installed: true }; // the last resort when no list names an installed agent
// One machine's agents as the track model joins them (by cwd); key: the Herdr program each runs, for model.js pickAgent.
const agentRows = (on) => { const ps = panes(); return agentsOn(agents(), spaces(), on).map((a) => ({ address: a.address, status: a.status, key: a.program?.key ?? null, cwd: ps.find((p) => p.pane === a.pane)?.cwd ?? null })); };

export default class Forge extends View {
  init(_p, cx) {
    this.root = props()?.root ?? null; this.on = props()?.on ?? null; this.issuesAt = 0; this.refreshing = false; this.base = "origin/main";
    this.data = emptyData(); this.seq = 0; this.watchGen = 0; this.watched = "";
    this.w = 0; this.onSize = (size, cx) => { if (Math.abs((this.w ?? 0) - size.width) >= 1) { this.w = size.width; cx.notify(); } }; // container width: the views branch on narrow()
    this.filter = "all"; this.shown = 50; this.error = null; this.menu = null; // each view is its own copy of the mod, so these never collide; menu: the launch menu open in this copy (an agentMenu id), one at a time
    this.search = InputState.new({ placeholder: "Search" });
    this.search.on("change", (_e, cx) => cx.notify());
    this.repos = []; this.found = { assigned: [], shelved: [], merged: [] }; this.homeErr = null; this.meBy = {}; this.loaded = false; // Home: every repo; meBy: gh login per machine
    this.issuesFor = {}; this.hereErr = null; // Home: when the shown repo's backlog was last fetched, per repo
    const r = this.route();
    if (r === "moved") return; // an old docked copy: no git or gh work
    if (r === "home") { // Home spans every repo: no this.root, no this.here
      this.initAsk(); this.cur = null; this.order = []; this.doneOpen = false; this.scroll = ScrollHandle.new(); // Home's selection (a row key), the rows in screen order, the Done fold, the list's scroll
      this.keys = cx.focus_handle(); this.reveal = false;
      cx.spawn(async (cx) => { await cx.sleep(100); if (focused()?.terminal) return; try { this.keys.focus(); } catch {} }); // Home takes the keyboard once its first render has attached the handle (track_focus), unless a terminal has it (a Home restored in a background tab must not take the keys from the terminal in front); otherwise the first click does (root on_mouse_down)
      this.seedHome();
      this.refreshHome(cx);
      cx.timer.every(GH_TTL, (cx) => { if (!this.refreshing) this.refreshHome(cx); });
      return;
    }
    if (!props()?.root) {
      this.here = location();
      const k = repoFor(this.knownRepos(), this.here.cwd, this.here.machine); // a guess from the last snapshot; refresh() asks git and corrects it
      if (k) { this.root = k.root; this.on = k.on; }
    }
    this.seed(); // before initStart/initDetail: the track pane's first loadDoc needs the worktrees
    if (r === "start") this.initStart(cx);
    if (r === "track") this.initDetail(cx);
    this.refresh(cx);
    cx.timer.every(GH_TTL, (cx) => { if (!this.refreshing) this.refresh(cx); }); // the folder watch covers files, agents() re-renders by itself
  }

  // --- data ---
  // failed: exec REJECTED (no cwd, no program, machine unreachable) — not the same as git exiting non-zero ("not a repo").
  async git(args, cwd = this.root, on = this.on) { try { const r = await exec("git", [...GIT, ...args], { cwd, on }); return { ok: r.code === 0, out: (r.stdout ?? "").replace(/\n+$/, "") }; } catch { return { ok: false, out: "", failed: true }; } }
  async gh(args, cwd = this.root, on = this.on) { try { const r = await exec("gh", args, { cwd, on }); return r.code === 0 ? JSON.parse(r.stdout || "[]") : null; } catch { return null; } }
  // One cache for every forge view (shared(): persisted in shared.json; setShared re-renders every mod copy). Fresh → no call.
  // The 1 s slack keeps a timer that fires every ttl from always landing just inside the window (it would double the real interval).
  // Stores map(data) so big payloads are slimmed first. A failed call returns the last good data (stale beats empty), else null.
  // ponytail: two views expiring together both fetch once; harmless at this rate.
  // `since`: when the data last changed (an entry without one yet: its newest item). Data quiet for long stays fresh longer (cacheLife); quiet = false keeps the base ttl.
  async cachedGh(key, args, cwd, on, ttl = GH_TTL, map = (x) => x, quiet = true) {
    const k = `forge.gh.${key}`, hit = shared(k), now = Date.now();
    if (hit && !this.force && now - hit.at < cacheLife(ttl, quiet ? hit.since : null, now) - 1000) return hit.data; // force: Home's Refresh button (#36 option 1)
    const data = await this.gh(args, cwd, on);
    if (data === null) return hit?.data ?? null;
    const v = map(data), same = hit && JSON.stringify(hit.data) === JSON.stringify(v);
    setShared(k, { at: now, data: v, since: hit?.since != null && same ? hit.since : hit?.since != null ? now : newest(v) ?? now }); // no since yet (new or pre-quiet entry): seed from the newest item
    return v;
  }

  // --- snapshots: paint the last known state at once, refresh behind it (stale-while-revalidate, every view) ---
  // A repo's last loadRepo result. Written only when it changed: setShared re-renders every mod and rewrites shared.json.
  saveRepo(root, on, d, base) {
    const v = { base, worktrees: d.worktrees, docs: d.docs, ages: d.ages, ahead: d.ahead, repoUrl: d.repoUrl, nwo: d.nwo, drafts: d.drafts }, k = repoKey(on, root);
    if (JSON.stringify(shared(k)) !== JSON.stringify(v)) setShared(k, v);
  }
  // That snapshot as view data, joined with the cached PR lists, issue list and gh login (whatever their age), or null.
  snap(root, on) {
    const s = shared(repoKey(on, root)); if (!Array.isArray(s?.worktrees)) return null;
    const { base, ...d } = s, k = `${on ?? ""}:${root}`, o = shared(`forge.gh.pr-open:${k}`)?.data, m = shared(`forge.gh.pr-merged:${k}`)?.data;
    return { base: base ?? "origin/main", data: { ...emptyData(), ...d, prs: o && m ? [...o, ...m] : [], issues: shared(issuesKey(on, root))?.data ?? [], me: shared(`forge.gh.me:${on ?? ""}`)?.data ?? null } };
  }
  knownRepos() { return (shared("forge.home")?.repos ?? []).map((r) => ({ root: r.root, on: r.on ?? null, worktrees: shared(repoKey(r.on, r.root))?.worktrees ?? r.data?.worktrees ?? [] })); }
  seed() { const s = this.root ? this.snap(this.root, this.on) : null; if (s) { this.data = s.data; this.base = s.base; } }
  // The open issues, whole (the views search bodies); a slim copy goes to shared.json for the next open. null: gh failed.
  async loadIssues(root, on) {
    const got = await this.gh(ISSUE_ARGS, root, on); if (!got) return null;
    const slim = got.map(slimIssue), k = issuesKey(on, root);
    const hit = shared(k);
    if (JSON.stringify(hit?.data) !== JSON.stringify(slim) || Date.now() - (hit?.at ?? 0) > 5 * 60000) setShared(k, { at: Date.now(), data: slim }); // unchanged: `at` moves at most every 5 min (each write re-renders every mod)
    return got;
  }
  // shared.json only grows: entries for repos Home no longer lists (a removed worktree's root, a dropped machine) and issue copies
  // under a superseded key stay forever, and every setShared rewrites the whole file. Once per Home copy, after a full load, null them
  // (verified live with a probe mod: shared() then reads as absent; read with fs readFile — readTextFile did not return this file). ponytail: the "key": null stubs stay in the file; Herdr has no delete.
  async prune(repos) {
    if (this.pruned) return; this.pruned = true;
    let all; try { all = JSON.parse(await readFile(`${appHome()}/shared.json`, "utf8")); } catch { return; } // unreadable or mid-write: skip
    const live = new Set(repos.map((r) => `${r.on ?? ""}:${r.root}`)), nwos = new Set(repos.map((r) => r.data.nwo).filter(Boolean));
    for (const [k, v] of Object.entries(all ?? {})) {
      if (v === null) continue;
      const m = /^forge\.(gh\.pr-open:|gh\.pr-merged:|gh\.repo:|repo\.|issues\.)(.*)$/.exec(k); if (!m) continue;
      if (m[1] === "issues." ? !nwos.has(m[2]) && !(live.has(m[2]) && !repos.find((r) => `${r.on ?? ""}:${r.root}` === m[2])?.data.nwo) : !live.has(m[2])) setShared(k, null);
    }
  }
  // Home keeps every repo's issue copy from going cold, so a backlog or Start opened anywhere paints at once, first open included:
  // a copy that is missing or older than WARM is refetched, one repo at a time. ponytail: ~2 gh calls an hour per repo while a Home tab exists.
  async warmIssues(repos) {
    if (this.warming) return; this.warming = true;
    try { for (const { root, on } of repos) if (Date.now() - (shared(issuesKey(on, root))?.at ?? 0) > WARM) await this.loadIssues(root, on); } finally { this.warming = false; }
  }

  // Every data reset also forgets the issues cache: an emptied list must never pass for a fresh fetch.
  resetData() { this.data = emptyData(); this.issuesAt = 0; this.fetched = 0; this.base = "origin/main"; }
  refresh(cx) {
    cx.spawn(async (cx) => {
      const seq = ++this.seq; // a newer refresh (or a repo change) supersedes this one: it must not write its data
      this.refreshing = true;
      try {
        if (!props()?.root && this.here) { // only the key-opened Start overlay and track pane: they resolve the repo from where the person was when they opened them (this.here), then stay put; every other view is pinned to props().root and props().on
          const { cwd, machine } = this.here;
          if (!cwd) { this.error = "no space or folder to work from"; this.findRepos(cx); cx.notify(); return; }
          if (machine !== this.on) { this.on = machine; this.root = null; this.resetData(); }
          const common = await this.git(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd, machine);
          if (seq !== this.seq) return;
          if (common.failed && machine) { // a remote exec that did not run (unreachable machine, missing remote folder, a timeout) is not a verdict on the repo: keep what we have. A local one is (exec rejects on a missing folder — a removed worktree): fall through
            const up = await exec("true", [], { on: machine }).then(() => true, () => false); if (seq !== this.seq) return;
            this.error = (up ? "git did not answer" : `can't reach ${machine}`) + (this.root ? " — showing the last data" : ""); cx.notify(); return;
          }
          if (!common.ok) { this.root = null; this.resetData(); this.watch([], cx, machine); this.error = "no git repo in this space"; this.findRepos(cx); cx.notify(); return; }
          const r0 = common.out.replace(/\/\.git$/, "");
          if (r0 !== this.root) {
            this.root = r0; this.resetData(); this.seed();
            if (this.designDoc) { this.docsSet = false; this.designDoc.set_value(""); this.planDoc.set_value(""); this.from = null; this.bwFor = null; this.buildWith = null; } // the Start dialog's per-repo state belongs to the old repo
          } // another repo's PRs, issues and url must never show; its own last snapshot may
        }
        const root = this.root, on = this.on; // captured: after the first await below, never read this.root / this.on again (only refresh() writes these and each refresh bumps seq)
        const wantIssues = this.needIssues() && Date.now() - this.issuesAt >= GH_TTL - 1000; // only where the list is shown
        const [r, got] = await Promise.all([this.loadRepo(root, on, this.data), wantIssues ? this.loadIssues(root, on) : null]); // side by side: the list never waits on git
        if (seq !== this.seq || root !== this.root || on !== this.on) return;
        if (got) { this.data = { ...this.data, issues: got }; this.issuesAt = Date.now(); } // kept even when git failed below
        if (!r.ok) { this.error = r.error; cx.notify(); return; } // never replace tracks with an empty list
        this.watch([`${root}/docs`, ...r.worktrees.filter((w) => !w.main).map((w) => `${w.path}/docs`)], cx, on);
        const issues = this.data.issues;
        const me = (await this.cachedGh(`me:${on ?? ""}`, ["api", "user"], root, on, DAY, (u) => u.login)) ?? this.data.me; // a failed lookup keeps a known login
        if (seq !== this.seq) return;
        this.base = r.base;
        this.data = { worktrees: r.worktrees, docs: r.docs, prs: r.prs ?? this.data.prs, issues, ages: r.ages, ahead: r.ahead, me, repoUrl: r.repoUrl, nwo: r.nwo, drafts: r.drafts };
        this.error = !r.prs ? "gh unavailable — PRs may be stale" : wantIssues && !got ? "gh unavailable — issues may be stale" : null;
        this.fetched = Date.now();
        this.saveRepo(root, on, this.data, r.base);
        if (this.route() === "start") this.fillDocs();
        if (this.route() === "track") { // the detail pane's first load: track() is null until this data exists; remote: re-read every tick (no folder watch)
          this.loadDoc(cx, !!this.on); if (this.tab === "issues") this.fetchIssues(cx);
          const pn = this.tab === "pr" ? this.track()?.pr?.number : null; if (pn) this.fetchPrBody(cx, pn); // the shown PR body follows the gh cache (60 s): a failed load retries here, not only on a tab re-click (#35)
        }
        cx.notify();
        await this.loadAgents(on, cx); // after the data is drawn, and after gh, never beside it: one exec at a time on a remote
        await this.loadMuster(on, cx);
        if (this.route() === "start") await this.loadBuildWith(root, on, cx);
        cx.notify();
      } finally { if (seq === this.seq) this.refreshing = false; } // a superseded refresh must not clear the newer one's flag
    });
  }
  // One repo's data, no this.* writes and no seq: the caller (refresh, Home) checks staleness. `prev` supplies keep-what-we-had values; always pass `on` (this.git's defaults are wrong for Home).
  async loadRepo(root, on, prev = emptyData()) {
    // One exec for all of git (model.js REPO_SCRIPT): the base ref (the clone's default branch, verified — origin/HEAD may dangle after a rename; "main" when nothing verifies), the worktrees, the drafts, and each linked worktree's new docs, HEAD time and commits ahead.
    const sh = await exec("sh", ["-c", REPO_SCRIPT], { cwd: root, on, timeout: 120000 }).catch(() => null); // one budget for every worktree, where each git call had 30 s; null: could not run (no folder, machine unreachable)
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
  }
  // Repos = git roots behind open spaces (any machine) ∪ ~/.herdr/worktrees/* ∪ the paths listed in ~/.config/herdr-app/forge-repos
  // (one per line, # comments, ~ allowed; this computer only), deduped by machine + git common dir. The list keeps a repo on Home with no space or worktree open.
  // A rejected exec (unreachable machine, missing folder) is "unknown", not "not a repo": refreshHome keeps that machine's previous repos.
  async discoverRepos() {
    const seen = new Map(), unreachable = new Set(), tried = new Set();
    const add = async (cwd, on) => {
      const k = `${on ?? ""}\n${cwd}`; if (tried.has(k)) return false; tried.add(k);
      const r = await this.git(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd, on);
      if (r.failed && on && !unreachable.has(on) && !(await exec("true", [], { on }).then(() => true, () => false))) unreachable.add(on); // a rejected exec is also a deleted folder: only a machine that answers nothing is unreachable (else its other repos would sit on stale data)
      if (!r.ok) return false;
      const root = r.out.replace(/\/\.git$/, ""); seen.set(`${on ?? ""}\n${root}`, { root, on: on ?? null }); return true;
    };
    const base = `${home()}/.herdr/worktrees`, local = [], remote = {};
    const ps = panes(); // a space's folder is often the home folder; where its terminals sit names the repo (add() skips a folder already tried)
    for (const s of spaces()) { const tabs = new Set((s.tabs ?? []).map((tb) => tb.id)); for (const f of new Set([s.folder, ...ps.filter((p) => tabs.has(p.tab)).map((p) => p.cwd)])) if (f) (s.machine ? (remote[s.machine] ??= []) : local).push(f); }
    const listed = (await readTextFile(`${appHome()}/forge-repos`).catch(() => null)) ?? "";
    for (const line of listed.split("\n")) { const p = line.replace(/#.*/, "").trim(); if (p) local.push(p.replace(/^~(?=\/|$)/, home())); }
    const wtDir = async (e) => {
      const p = `${base}/${e.name}`;
      if (await add(p, null)) return; // a symlink to a repo, or a repo itself
      for (const k of await readdir(p, { withFileTypes: true }).catch(() => [])) if (k.isDirectory() && await add(`${p}/${k.name}`, null)) break; // a folder of worktrees: any one names the repo
    };
    await Promise.all([ // this computer all at once; each remote machine one exec at a time (it caps concurrent execs)
      ...local.map((p) => add(p, null)), ...(await readdir(base, { withFileTypes: true }).catch(() => [])).map(wtDir),
      ...Object.entries(remote).map(([m, fs]) => oneByOne(fs.map((f) => () => add(f, m)))),
    ]);
    const name = (r) => `${r.root.split("/").pop()}\n${r.root}\n${r.on ?? ""}`; // a stable order, whatever answered first
    return { repos: [...seen.values()].sort((a, b) => (name(a) < name(b) ? -1 : 1)), unreachable };
  }
  refreshHome(cx) {
    cx.spawn(async (cx) => {
      this.homeIssues(cx); // from the snapshot's repos: the shown repo's backlog does not wait for discovery
      if (this.refreshing) return; this.refreshing = true;
      this.archiveErr = null; // a stale failure line goes away on the next refresh
      const forced = this.force; // a click during a running refresh is honoured by a forced run right after it (finally)
      try {
        const { repos, unreachable } = await this.discoverRepos(), slots = [], out = [];
        const noSpaces = !spaces().length; // the layout has not loaded yet (a restored Home tab at app start): a local repo known only through its space would vanish for one tick
        for (const r of this.repos) if (!repos.some((x) => x.root === r.root && x.on === r.on)) {
          if (r.on && (unreachable.has(r.on) || !spaces().some((s) => (s.machine ?? null) === r.on))) repos.push({ root: r.root, on: r.on, stale: true });
          else if (!r.on && noSpaces) repos.push({ root: r.root, on: null }); // loads normally: the path is on this computer
        }
        const load = async (repo) => { // PR lists come from the shared cache
          const { root, on, stale } = repo, i = repos.indexOf(repo), put = (v) => { slots[i] = v; out.length = 0; out.push(...slots.filter(Boolean)); }; // out keeps discovery's order, whatever finishes first
          const prev = this.repos.find((r) => r.root === root && r.on === on)?.data ?? emptyData();
          if (stale) { put({ root, on, data: prev, error: `can't reach ${on} — showing the last data` }); return; }
          const r = await this.loadRepo(root, on, prev);
          put({ root, on, data: r.ok ? { ...r, prs: r.prs ?? prev.prs } : prev, error: r.ok ? (r.prs ? null : "gh unavailable — PRs may be stale") : r.error });
          if (r.ok) this.saveRepo(root, on, r, r.base);
          if (!this.loaded) { this.repos = [...out]; cx.notify(); } // very first load (no snapshot): show each repo as it arrives
        };
        const sinceDay = new Date(Date.now() - DONE_WINDOW_MS).toISOString().slice(0, 10);
        const search = (key, args) => this.cachedGh(key, ["search", ...args], home(), null);
        const issueFields = "repository,number,title,url,labels,createdAt"; // no body: Home never reads it and the cache persists
        const [[assigned, shelved, merged]] = await Promise.all([ // this computer in parallel; each remote machine one exec at a time
          Promise.all([search("s:assigned", ["issues", "--assignee", "@me", "--state", "open", "--limit", "100", "--json", issueFields]),
            search("s:shelved", ["issues", "--author", "@me", "--label", "shelved", "--state", "open", "--limit", "100", "--json", issueFields]),
            search("s:merged", ["prs", "--author", "@me", "--merged-at", `>=${sinceDay}`, "--limit", "100", "--json", "repository,number,title,url,closedAt"])]),
          ...repos.filter((r) => !r.on).map(load),
          ...[...new Set(repos.filter((r) => r.on).map((r) => r.on))].map((m) => oneByOne(repos.filter((r) => r.on === m).map((r) => () => load(r)))),
        ]);
        this.repos = out;
        this.found = { assigned: assigned ?? this.found.assigned, shelved: shelved ?? this.found.shelved, merged: merged ?? this.found.merged };
        this.homeErr = [assigned, shelved, merged].includes(null) ? "gh search unavailable — Up next/Done may be stale" : null;
        const meBy = {};
        for (const { root, on } of out) if (!((on ?? "") in meBy)) meBy[on ?? ""] = (await this.cachedGh(`me:${on ?? ""}`, ["api", "user"], root, on, DAY, (u) => u.login)) ?? this.meBy[on ?? ""]; // one lookup per machine, sequential
        this.meBy = meBy; this.loaded = true;
        this.saveHome();
        cx.notify();
        const asked = new Set(); // each machine's agent list, one machine at a time and after Home's data is drawn; a machine that did not answer is not asked
        for (const r of out) { const m = r.on ?? null; if (asked.has(m) || (m && unreachable.has(m)) || r.error?.startsWith("can't reach")) continue; asked.add(m); await this.loadAgents(m, cx); await this.loadMuster(m, cx); }
        this.homeIssues(cx); // a repo the snapshot did not know yet; after the agent checks, so its gh call never overlaps one on a remote
        cx.notify();
        this.warmIssues(out.filter((r) => !r.error)); // not awaited: the refresh is done, this trickles behind it
        if (spaces().length && !unreachable.size) this.prune(out); // only on a full picture: a loading layout or an unreachable machine hides repos that are still there
      } finally { this.refreshing = false; if (forced) this.force = false; this.syncBadge(null, true); cx.notify(); if (this.force) this.refreshHome(cx); } // a Refresh pressed during this run: honour it now, not at the next tick (the button is a spinner until then)
    });
  }
  // Home's last result in shared.json, so a new Home tab paints at once and refreshes behind it: the repo list here, each repo's data
  // under its own key (saveRepo), PR lists read back from their gh cache entries, whatever their age.
  // ponytail: one snapshot for all Home copies; the last refresh to finish wins, which is fine — they read the same sources.
  saveHome() {
    const v = { repos: this.repos.map(({ root, on, error }) => ({ root, on, error })), found: this.found, meBy: this.meBy };
    if (JSON.stringify(shared("forge.home")) !== JSON.stringify(v)) setShared("forge.home", v);
  }
  seedHome() {
    const h = shared("forge.home"); if (!h?.repos) return;
    this.repos = h.repos.map((r) => ({ root: r.root, on: r.on ?? null, error: r.error ?? null, data: this.snap(r.root, r.on)?.data ?? { ...emptyData(), ...r.data } })); // r.data: a snapshot written before repos had their own keys
    this.found = h.found ?? this.found; this.meBy = h.meBy ?? {}; this.loaded = true;
  }
  // The repo Home is shown in: the one behind the space it was opened in (it is the active space whenever Home is on screen).
  // A space with terminals in several repos: the repo most of them sit in (ties: the first), so one `cd` elsewhere does not flip the backlog.
  hereRepo() {
    const known = this.repos.map((r) => ({ root: r.root, on: r.on, worktrees: r.data.worktrees })), { cwd, machine } = location(), sp = spaces().find((s) => s.active);
    const tabs = new Set((sp?.tabs ?? []).map((tb) => tb.id)), tally = new Map();
    for (const p of panes()) if (tabs.has(p.tab) && p.cwd) { const r = repoFor(known, p.cwd, machine); if (r) tally.set(r, (tally.get(r) ?? 0) + 1); }
    return [...tally].sort((a, b) => b[1] - a[1])[0]?.[0] ?? repoFor(known, cwd, machine);
  }
  // Its open issues, refetched at most once per GH_TTL; Home renders them from the shared copy (loadIssues writes it).
  // ponytail: a Home tab left open in the background keeps the active space's repo warm (one gh call a minute), which also makes Backlog and Start open fresh there.
  homeIssues(cx) {
    const h = this.hereRepo(); if (!h) return;
    const k = issuesKey(h.on, h.root); if (Date.now() - (this.issuesFor[k] ?? 0) < GH_TTL - 1000) return;
    this.issuesFor[k] = Date.now();
    cx.spawn(async (cx) => { const got = await this.loadIssues(h.root, h.on); if (!got) this.issuesFor[k] = 0; this.hereErr = got ? null : "gh unavailable — the backlog may be stale"; cx.notify(); });
  }
  homeModel() { // live: agents() changes re-render this view by themselves
    const repos = this.repos.map(({ root, on, data }) => {
      const ag = agentRows(on), mu = this.musterOf(on);
      return { root, on, nwo: data.nwo, drafts: data.drafts, tracks: tracks({ worktrees: data.worktrees, docs: data.docs, prs: data.prs ?? [], agents: ag, ages: data.ages, ahead: data.ahead, me: this.meBy[on ?? ""] ?? null, runs: mu?.runs, requests: mu?.requests, root, nwo: data.nwo }) }; // that machine's gh user filters Done
    });
    const muster = Object.fromEntries([...new Set(this.repos.map((r) => r.on ?? ""))].map((m) => [m, this.musterOf(m || null)]).filter(([, v]) => v));
    return homeGroups({ repos, muster, ...this.found });
  }
  needIssues() { const r = this.route(); return r === "backlog" || r === "start"; }
  // One loop per docs/ dir (main root + each linked worktree); the set restarts only when the path list changes. A missing dir rejects: wait and retry while the set is current.
  // watchFolder is this computer only: a remote root watches nothing and the GH_TTL refresh picks up its docs. An empty set still ends the old loops.
  watch(paths, cx, on) {
    if (on) paths = [];
    const key = paths.join("\n"); if (key === this.watched) return;
    this.watched = key; const gen = ++this.watchGen;
    for (const p of paths) cx.spawn(async (cx) => { while (gen === this.watchGen) { try { await watchFolder(p); if (gen === this.watchGen) this.refresh(cx); } catch { await cx.sleep(5000); } } });
  }
  // Live: agents() and panes() change on their own and re-render this view; join them to tracks by cwd, on this view's machine only.
  live() {
    const mu = this.musterOf(this.on);
    return tracks({ ...this.data, agents: agentRows(this.on), runs: mu?.runs, requests: mu?.requests, root: this.root, nwo: this.data.nwo });
  }
  // Start passes props.track. A key-opened pane (props {view:"track"}) resolves once from where the person was (this.here) and keeps that for its life (this.pinned).
  // Nothing is stored: localStorage is shared by every copy opened with the same props (one store file per mod + props, seen live 2026-11-20), so a stored pin
  // sent every key-opened pane to the first pane's track, and to "No repo" once that worktree was removed. ponytail: after an app restart the pane resolves again from where focus is.
  trackPath() {
    if (props()?.track) return props().track;
    if (this.pinned) return this.pinned;
    this.pinned = trackFor(this.data.worktrees, this.here?.cwd) ?? null;
    return this.pinned;
  }
  track() { const p = this.trackPath(); return p ? this.live().find((t) => t.path === p) ?? null : null; } // tracks() also holds PR-only Done items with path null: never match those
  fetchPrBody(cx, n) { cx.spawn(async (cx) => { const r = await this.cachedGh(`prbody:${this.on ?? ""}:${this.root}:${n}`, ["pr", "view", String(n), "--json", "body"], this.root, this.on); this.prBody = r ? { n, body: r.body } : { n, body: null, failed: true }; cx.notify(); }); }
  async fetchIssues(cx) {
    const tr = this.track(); if (!tr) return;
    for (const n of tr.issues) { // sequential: remote exec rule
      const i = await this.cachedGh(`issue:${this.on ?? ""}:${this.root}:${n}`, ["issue", "view", String(n), "--json", "number,title,url,state"], this.root, this.on);
      this.issueInfo[n] = i === null ? { failed: true } : i.url?.includes("/issues/") ? i : { pr: true }; // gh issue view resolves PR numbers too
    }
    cx.notify();
  }
  narrow(px) { return this.w > 0 && this.w < px; } // false until the first layout reports a width
  repoName() { return (this.root ?? "").split("/").pop(); }
  // That machine's home: Herdr's worktree path rule is ~/.herdr/worktrees/<repo>/<branch-with-dashes> on the space's machine. Pattern: mods/worktree/main.js:136.
  async homeOn() {
    if (!this.on) return home();
    const r = await exec("sh", ["-c", 'printf %s "$HOME"'], { on: this.on }); // rejects if unreachable: start()'s catch shows it
    if (r.code !== 0 || !r.stdout.trim()) throw new Error(`can't read the home folder on ${this.on}`);
    return r.stdout.trim();
  }
  repoUrl() { return this.data.repoUrl ?? "https://github.com"; }

  // --- actions: every write is an agent's or the person's, never the panel's bookkeeping (clearCarried is the one exception) ---
  // Each machine's knownAgents() list (most picked first) in shared(), so every view and copy draws its launch menus at once. Written only on a change; a failed
  // or unanswered check keeps the last list. knownAgents documents no timeout: the race keeps a machine that stops answering from holding this.refreshing for good.
  async loadAgents(on, cx) {
    try {
      const v = await Promise.race([knownAgents({ on }), cx.sleep(30000).then(() => null)]), all = shared(AGENTS) ?? {};
      if (v && JSON.stringify(all[on ?? ""]) !== JSON.stringify(v)) setShared(AGENTS, { ...all, [on ?? ""]: v });
    } catch {}
  }
  // One status read per machine per GH_TTL for every forge view (the cachedGh rule). The script always exits 0, so a rejected exec,
  // a timeout or any other code is "unknown" and changes nothing. No section at all: no engine here, and a stored entry is cleared.
  async loadMuster(on, cx, force = false) {
    const k = MUSTER + (on ?? ""), hit = shared(k), now = Date.now();
    if (hit && !force && !this.force && now - hit.at < GH_TTL - 1000) return;
    const r = await exec("sh", ["-c", MUSTER_SCRIPT], { on, timeout: 20000 }).catch(() => null);
    if (r?.code !== 0) return;
    const next = musterEntry(r.stdout, hit);
    if (next) setShared(k, { ...next, at: now }); else if (hit) setShared(k, null); else return;
    cx.notify();
  }
  initAsk() { this.ask = { open: null, on: null, notes: {}, picks: {}, busy: null, said: null, confirm: null, confirmJ: null, typing: false }; }
  // Opens or closes the request blocks under `key` (a Home row's key, or "rail" in a track pane).
  toggleAsk(key, reqs, on, cx) {
    const open = this.ask.open === key;
    for (const s of Object.values(this.ask.notes)) s.release();
    Object.assign(this.ask, { open: open ? null : key, on, notes: {}, picks: {}, said: null, confirm: null, confirmJ: null, typing: false });
    if (!open) for (const q of reqs) if (q.backend === "files" && (q.kind === "permission" || q.questions.length === 1)) {
      const s = this.ask.notes[q.id] = InputState.new({ placeholder: q.kind === "permission" ? "reason, if you deny" : q.kind === "question" ? "or type an answer" : "or type what to change: it is sent back" });
      s.on("focus", () => { this.ask.typing = true; }); s.on("blur", () => { this.ask.typing = false; });
      s.on("submit", (_e, cx) => { if (q.kind !== "permission") cx.spawn((cx) => this.sendAnswer(q, on, { text: s.value() }, cx)); });
    }
    cx.notify();
  }
  // Runs one answer on the files backend (no button is drawn for a hermes request). What the engine printed stays under the row while its
  // block is open: after a success, a failed merge or "already answered or ended" the request itself is gone from the next status.
  async sendAnswer(q, on, input, cx) {
    const a = answerArgv(q, input), say = (text, bad) => { this.ask.said = { text, bad }; };
    if (a.error) { say(a.error, true); cx.notify(); return; }
    this.ask.busy = q.id; this.ask.confirm = null; this.ask.confirmJ = null; cx.notify();
    try {
      const [cmd, args] = musterCmd("files", a.argv), r = await exec(cmd, args, { on, timeout: 120000 }); // a Merge runs `gh pr merge` inside this call
      say([r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the answer command exited ${r.code}`, r.code !== 0);
    } catch (e) { say(`The answer could not be sent: ${e?.message ?? e}`, true); }
    finally { this.ask.typing = false; this.keys?.focus(); try { await this.loadMuster(on, cx, true); } finally { this.ask.busy = null; cx.notify(); } } // the focused note field may vanish with the answered request without a blur: give the keys back
  }
  // Archive button: the first tap arms that run (10 s), the second runs `muster ledger archive <card>` and rereads status. A failure shows in Home's warnings.
  async archive(run, on, cx) {
    if (!(this.armed?.card === run.card && Date.now() - this.armed.at < 10000)) { this.armed = { card: run.card, at: Date.now() }; cx.notify(); return; } // an arm older than 10 s needs a fresh tap
    this.armed = null; this.archiveErr = null; cx.notify();
    try {
      const [cmd, args] = musterCmd("files", archiveArgv(run)), r = await exec(cmd, args, { on, timeout: 30000 });
      if (r.code !== 0) this.archiveErr = `Archive failed: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`;
    } catch (e) { this.archiveErr = `Archive failed: ${e?.message ?? e}`; }
    await this.loadMuster(on, cx, true); cx.notify();
  }
  // The last answer's line, drawn under the open blocks: in tokens().blocked when `bad`, else muted. null: nothing was sent yet.
  askSaid() { const s = this.ask.said, k = tokens(); return s ? div().pl(32).py(2).text_size(TEXT.sm).text_color(s.bad ? k.blocked : k.mutedFg).child(s.text) : null; }
  // One request as a block under its row: the question or review card, one button per choice, and (files backend) a note field.
  requestBlock(q, on, run = null) {
    const k = tokens(), caption = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back" }[q.kind] ?? q.kind;
    const head = h_flex().gap(6).items_center().text_size(TEXT.xs).text_color(k.mutedFg).child(div().font_medium().child(caption)).when(q.tool, (e) => e.child(Mono(q.tool))).when(q.note, (e) => e.child(div().truncate().child(q.note)));
    const box = v_flex().gap(6).py(6).pl(32).pr(8).min_w(0).flex_none().child(head);
    if (q.backend === "hermes") {
      for (const x of q.questions) box.child(div().text_size(TEXT.sm).child(x.text));
      return box.child(div().text_size(TEXT.sm).text_color(k.mutedFg).child("Answer in your chat channel. A question or a permission prompt can also be answered in the agent's tab."));
    }
    const send = (input) => (_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendAnswer(q, on, input(), cx)); };
    const note = this.ask.notes[q.id], id = (s) => `rq-${q.id}-${s}`;
    if (this.ask.busy === q.id) return box.child(h_flex().gap(6).items_center().text_size(TEXT.sm).text_color(k.mutedFg).child(Spinner({ size: 14, color: k.working })).child("Sending…"));
    if (q.kind === "permission") {
      if (q.card?.command) box.child(Mono(q.card.command));
      if (q.card?.why) box.child(div().text_size(TEXT.sm).child(q.card.why));
      return box.child(h_flex().gap(6).items_center()
        .child(Button(id("allow"), { label: "Allow", size: "sm", onClick: send(() => ({ allow: true })) }))
        .child(Button(id("deny"), { label: "Deny", size: "sm", variant: "outline", onClick: send(() => ({ deny: true, message: note?.value() })) }))
        .when(note, (e) => e.child(Field(note))));
    }
    const single = q.questions.length === 1 && !q.questions[0].multi;
    q.questions.forEach((x, i) => {
      box.child(div().child(TextView.markdown(id(i), x.text)));
      const picked = (label) => (x.multi ? this.ask.picks[q.id]?.[i]?.includes(label) : this.ask.picks[q.id]?.[i] === label);
      const buttons = h_flex().gap(6).flex_wrap();
      if (single && this.ask.confirm === q.id) return;
      (q.choices[i] ?? []).forEach((label, j) => {
        const hint = x.hints?.[j], rec = q.recommended && q.actions?.[j] === q.recommended;
        buttons.child(Button(id(`${i}-${j}`), { label, size: "sm", variant: picked(label) ? "secondary" : rec ? "default" : "outline", tooltip: hint || undefined, onClick: (_e, cx) => {
          cx.stop_propagation();
          if (single) { if (confirmOf(q, j, run)) { this.ask.confirm = q.id; this.ask.confirmJ = j; cx.notify(); } else cx.spawn((cx) => this.sendAnswer(q, on, { picks: [label] }, cx)); return; }
          const mine = (this.ask.picks[q.id] ??= []);
          if (x.multi) { const set = (mine[i] ??= []), at = set.indexOf(label); if (at < 0) set.push(label); else set.splice(at, 1); } else mine[i] = label;
          cx.notify();
        } }));
      });
      box.child(buttons);
    });
    if (single && this.ask.confirm === q.id) {
      const j = this.ask.confirmJ, label = q.choices[0][j];
      box.child(h_flex().gap(6).items_center().flex_wrap().text_size(TEXT.sm)
        .child(div().child(confirmOf(q, j, run)))
        .child(Button(id("merge"), { label: label, size: "sm", variant: "destructive", onClick: send(() => ({ picks: [label] })) }))
        .child(Button(id("cancel"), { label: "Cancel", size: "sm", variant: "ghost", onClick: (_e, cx) => { cx.stop_propagation(); this.ask.confirm = null; this.ask.confirmJ = null; cx.notify(); } })));
    } else if (!single) box.child(Button(id("answer"), { label: "Answer", size: "sm", onClick: send(() => ({ picks: this.ask.picks[q.id] })) }));
    if (note) box.child(h_flex().gap(6).items_center().child(Field(note)).child(Button(id("note"), { label: "Send note", size: "sm", variant: "ghost", onClick: send(() => ({ text: note.value() })) })));
    return box;
  }
  musterOf(on) { return musterView(shared(MUSTER + (on ?? ""))); }
  agentList(on) { return shared(AGENTS)?.[on ?? ""] ?? null; }
  // An agent tab at path. task: prose, sent as is, or { skill, args }, written in the agent's own skill syntax (model.js taskFor).
  // agent: the knownAgents entry the person picked; else the one on track, else Herdr's most-picked installed one (model.js pickAgent), else claude (also when the check fails).
  async openAgent(path, task, { agent = null, on = this.on, track = null } = {}) {
    agent ??= pickAgent(this.agentList(on) ?? await knownAgents({ on }).catch(() => null), track?.agents) ?? CLAUDE;
    const text = typeof task === "string" ? task : taskFor(agent.key, task.skill, task.args);
    const space = this.spaceAt(path, on), argv = launchArgv(agent);
    if (space) run("tab.new", { space: space.id, argv, task: text }); else run("space.new", { folder: path, machine: on ?? "", argv, task: text });
  }
  // The open space of a checkout or worktree (model.js spaceFor): by its terminals, not only its folder, so a row or button never opens a second space for a track that has one.
  spaceAt(path, on) { return spaceFor(spaces(), panes(), [...this.data.worktrees, ...this.repos.flatMap((r) => r.data.worktrees)].map((w) => w.path), path, on); }
  openGitHub(url) { exec("open", [url]); }
  openHome() { // one Home: select the open one (by the name openHome gives it, on any space) before making another
    const open = spaces().flatMap((s) => s.tabs ?? []).find((tb) => tb.named && tb.name === "Forge");
    if (open) run("tab.select", { id: open.id }); else run("tab.new", { name: "Forge", mod: "forge", props: { view: "home" } });
  }
  openStart(issue, root = this.root, on = this.on, draft = null) { openOverlay({ mod: "forge", props: { view: "start", root, on, issue, draft }, kind: "dialog", width: OVERLAY, height: OVERLAY }); }
  // A run's tab: its agent when one is on it, else the pane sitting in its worktree, else nothing. Home's rows and a handed-off track's pane share it.
  runTab(it, on = it.on) {
    const a = it.agents ? lead(it) : null;
    if (a) return { label: "Open tab", go: () => run("agent.focus", { terminal: a.address }) };
    if (!it.run.worktree) return null; // no worktree recorded: nothing to look up (spaceAt would throw)
    const tabs = new Set((this.spaceAt(it.run.worktree, on)?.tabs ?? []).map((t) => t.id)), p = panes().find((x) => tabs.has(x.tab) && x.cwd === it.run.worktree);
    return p ? { label: "Open tab", go: () => run("pane.focus", { pane: p.pane }) } : null;
  }
  // The next verb for a track, run by an agent in that worktree.
  next(t, ctx = { root: this.root, on: this.on }) {
    if (!t.path) return { label: "Open PR", go: () => this.openGitHub(t.pr.url) };
    const a = lead(t); // blocked first, then working: the same pick as the row's chip and reason
    if (a?.status === "blocked") return { label: "Answer", go: () => run("agent.focus", { terminal: a.address }) };
    if (a?.status === "working") return { label: "Open tab", go: () => run("agent.focus", { terminal: a.address }) };
    if (t.merged) { // Herdr's own Remove worktree dialog closes the space it is given — only when this track has one (mods/worktree/main.js:2 documents {space, folder?, action}); otherwise an agent removes it
      const sp = this.spaceAt(t.path, ctx.on);
      // that dialog can --force, so offer it only for a clean worktree; a dirty one goes to the agent, which never forces
      return { label: "Remove worktree", go: async () => { const st = sp ? await this.git(["status", "--porcelain"], t.path, ctx.on) : null; return st?.ok && !st.out ? openOverlay({ mod: "worktree", props: { action: "remove", space: sp.id, folder: t.path }, kind: "dialog" })
        : this.openAgent(ctx.root, `This branch is merged. Run: git worktree remove "${t.path}" (never --force; if it refuses, say why and stop), then git branch -d ${t.branch} (never -D). Then stop.`, { on: ctx.on, track: t }); } };
    }
    // /forge:start is the only begin verb: it reads the branch and routes (debug / brainstorm / plan / build / review); the label is for the human.
    return { label: nextLabel(t), pick: { on: ctx.on, track: t }, go: (_cx, agent) => this.openAgent(t.path, { skill: "start" }, { agent, on: ctx.on, track: t }) };
  }
  draftStart(d, root, on) { // /forge:plan moves the uncommitted draft into a fresh worktree; /forge:start would not see it there
    const args = d.plan ? `${d.design ?? d.plan} — the plan ${d.plan} is already written: skip authoring and go straight to the hand-off` : d.design;
    return { label: d.plan ? "Dispatch" : "Plan", pick: { on, track: null }, go: (_cx, agent) => this.openAgent(root, { skill: "plan", args }, { agent, on }) };
  }
  designStart(it) { return { label: "Write the design", pick: { on: it.on, track: null }, go: (_cx, agent) => this.openAgent(it.root, { skill: "brainstorm", args: designArgs(it.needed.issue) }, { agent, on: it.on }) }; } // together, in the main checkout: the skill hands the approved design off with --issue
  // A draft's button asks the hand-over question (in the Start dialog) only where a hand-off can be offered; elsewhere it starts as before.
  draftAct(d, root, on) {
    const ds = this.draftStart(d, root, on), agent = pickAgent(this.agentList(on)) ?? CLAUDE;
    if (!canHandOff({ muster: !!this.musterOf(on)?.starts, kind: kindFor(agent.key) })) return ds;
    return { label: ds.label, pick: null, go: () => this.openStart(null, root, on, { slug: d.slug, design: d.design, plan: d.plan }) };
  }
  shelve(t, agent = null) { this.openAgent(t.path, { skill: "shelve" }, { agent, track: t }); }

  // --- shared pieces ---
  button(t, id, label, fn, primary = false) {
    return div().id(id).px(8).py(3).rounded(6).text_size(11.5).cursor_pointer()
      .bg(primary ? t.foreground : t.raised).text_color(primary ? t.canvas : t.foreground).when(primary, (e) => e.font_semibold())
      .hover((s) => s.bg(primary ? t.muted : t.hover)).child(label)
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation()).on_click((_e, cx) => fn(cx)); // fn gets a fresh cx: never close over render's
  }
  // The ▾ beside a launch button: names the agent the launch defaults to (the track's, else the most-picked installed); its menu lists that
  // machine's installed agents, and picking one launches with it: go(cx, agent). [] for a button that launches nothing (no pick) or while the
  // machine's list is still loading: the button alone then launches as before (openAgent picks the default itself).
  agentMenu(id, pick, go) {
    const list = pick ? (this.agentList(pick.on) ?? []).filter((a) => a.installed) : [], def = pickAgent(list, pick?.track?.agents);
    if (!def) return [];
    this.drawn.add(id); // render() closes an open menu that no longer draws
    const k = tokens();
    const item = (a) => h_flex().id(`${id}-i-${a.key}`).px(8).py(5).gap(8).items_center().rounded(RADIUS.sm).cursor_pointer().hover((s) => s.bg(k.accent))
      .child(div().w(12).text_color(k.mutedFg).child(a.key === def.key ? "✓" : ""))
      .child(div().whitespace_nowrap().child(a.name))
      .on_click((_e, cx) => { cx.stop_propagation(); this.menu = null; this.keys?.focus(); cx.notify(); go(cx, a); });
    const menu = v_flex().p(4).min_w(160).rounded(RADIUS.md).border_1().border_color(k.border).bg(k.popover).text_size(TEXT.sm).text_color(k.foreground).children(list.map(item));
    return [div().id(`${id}-w`).flex_none()
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation()).on_click((_e, cx) => cx.stop_propagation()) // a press here is not a press on the row behind it (a Home row jumps to its space)
      .child(Popover.new(id).anchor("top_right").open(this.menu === id).on_open_change((open, cx) => { this.menu = open ? id : this.menu === id ? null : this.menu; if (!open) this.keys?.focus(); cx.notify(); }) // top_right: every ▾ sits at the right end of its row, so the menu grows leftward (top_left ran off the pane's right edge, seen live). Closing clears only its own id: a press on another ▾ may report that one's open first. The Popover took the keyboard on open and does not hand it back to Home's handle (seen live: every key dead until a click on the row), so a close returns it (this.keys: Home only)
        .trigger(Button(`${id}-t`, { label: def.key, iconRight: "chevron-down", size: "sm", variant: "ghost", tooltip: "Run with another agent" }))
        .content(menu))];
  }
  link(t, id, label, url) { return this.button(t, id, `${label} ↗`, () => this.openGitHub(url)).bg(NONE).text_color(t.ansi12); }
  groupColor(t, key) { return { needs: t.blocked, flight: t.accent, hold: t.muted, planned: t.ansi12, done: t.ansi2 }[key]; }
  header(t, title, right, sub = `${this.repoName()} · ${this.base.replace("origin/", "")}`) {
    return h_flex().px(12).py(8).items_center().gap(8).flex_wrap().border_b(1).border_color(t.border)
      .child(div().font_semibold().text_size(14).child(title))
      .child(MONO(div()).text_size(11).text_color(t.muted).truncate().min_w(0).child(sub))
      .child(h_flex().flex_grow(1).min_w(0).justify_end().items_center().gap(8).flex_wrap().children(right ?? [])); // grows from its content width, so a crowded header wraps this group to a second line
  }
  empty(t, text) { return div().px(8).py(4).text_size(12).text_color(t.dim).child(text); }

  // Home's keys (e.keystroke: gpui's chord spelling). true: handled, the caller stops propagation.
  homeKey(e, cx) {
    if (this.menu) return false; // an open launch menu has the keyboard: Enter must not run the selected row's action behind it
    if (this.ask.typing) return false; // a note field has the keyboard
    if (this.ask.open && e.keystroke === "escape") { this.toggleAsk(this.ask.open, [], this.ask.on, cx); this.keys.focus(); return true; }
    const order = this.order ?? [], i = Math.max(0, order.findIndex((r) => r.key === this.cur)), r = order[i];
    const move = (n) => { const to = order[Math.max(0, Math.min(order.length - 1, n))]; if (to) { this.cur = to.key; this.reveal = true; } };
    if (e.is_held && !["j", "k", "up", "down"].includes(e.keystroke)) return true; // key repeat moves the selection, never re-runs an action or opens a second browser tab
    switch (e.keystroke) {
      case "j": case "down": move(i + 1); break;
      case "k": case "up": move(i - 1); break;
      case "home": move(0); break;
      case "end": move(order.length - 1); break;
      case "enter": if (r?.act && r.lane !== "done") r.act.go(cx); break; // never "Remove worktree" from the keyboard
      case "o": if (r?.url) this.openGitHub(r.url); break;
      case "r": if (!this.force) { this.force = true; this.refreshHome(cx); } break;
      default: return false;
    }
    cx.notify(); return true;
  }

  // Dock badge = the Needs-you count. render calls it with the count it already has, and only a change reaches Herdr. refreshHome calls it
  // forced every GH_TTL: the badge is global, so another Home copy that closed (close() clears it) is repaired within a minute.
  // A failed source means the count is unknown, not zero: keep the last badge.
  syncBadge(n = null, force = false) {
    if (!this.loaded) return;
    if (n === null) { const v = this.homeView(); if (v.errs.length) return; n = v.lanes.find((l) => l.key === "needs")?.rows.length ?? 0; }
    if (!force && n === this.badge) return;
    this.badge = n; setBadge(n ? String(n) : null);
  }

  // Home as lanes of rows (model.js homeRow / backlogRow), each with its one action. order: the rows top to bottom, as j/k walk them.
  homeView() {
    const groups = this.homeModel(), now = Date.now(), here = this.hereRepo(), BACKLOG_ROWS = 8;
    const act = (g, it) => {
      if (it.needed) return it.root ? this.designStart(it) : null;
      if (g.key === "planned") return it.root ? { label: it.shelved ? "Resume" : "Start", go: () => this.openStart(it.issue.number, it.root, it.on) } : null;
      if (it.draft) return this.draftAct(it, it.root, it.on);
      return it.path ? this.next(it, { root: it.root, on: it.on }) : null;
    };
    const jump = (it) => () => { const sp = this.spaceAt(it.path, it.on); if (sp) run("space.select", { id: sp.id }); else run("space.new", { folder: it.path, machine: it.on ?? "" }); }; // a track row jumps to its worktree's space, opening one if it has none
    const lanes = groups.filter((g) => this.loaded || g.key !== "done") // Done needs this.meBy: hidden until the first load ends
      .map((g) => ({ key: g.key, title: g.title, count: g.items.length, rows: g.items.map((it) => {
        const row = homeRow(g.key, it, now); // a run row never runs next(): that would start a second agent in the engine's worktree
        const tab = it.run ? this.runTab(it) : null, ask = row.requests?.length ? { label: "Answer", go: (cx) => this.toggleAsk(row.key, row.requests, it.on ?? null, cx) } : null;
        const drop = archivable(it.run, it.requests ?? []) ? { label: this.armed?.card === it.run.card && Date.now() - this.armed.at < 10000 ? "Archive?" : "Archive", go: (cx) => this.archive(it.run, it.on ?? null, cx) } : null; // a stale run: one tap arms, the second archives
        return { ...row, on: it.on ?? null, run: it.run ?? null, act: ask ?? (it.run && (!it.path || ownsTree(it.run, it.merged)) ? tab : act(g, it)), tab: ask ? tab : null, drop, jump: it.path ? jump(it) : null };
      }) }));
    if (here) { // the shown repo's backlog, minus what is already a track or listed under Up next
      const cached = shared(issuesKey(here.on, here.root))?.data;
      const skip = new Set(groups.flatMap((g) => g.items).filter((it) => it.root === here.root && (it.on ?? null) === here.on).flatMap((it) => (it.issue ? [it.issue.number] : it.merged ? [] : it.issues ?? [])));
      const open = (cached ?? []).filter((i) => !skip.has(i.number) && !(i.labels ?? []).some((l) => l.name === "shelved"));
      const name = here.root.split("/").pop(), lane = { key: "backlog", title: `Backlog · ${here.on ? `${name} @ ${here.on}` : name}`, here, loading: !cached, count: open.length,
        rows: open.slice(0, BACKLOG_ROWS).map((i) => ({ ...backlogRow(i, now), act: { label: "Start", go: () => this.openStart(i.number, here.root, here.on) }, jump: null })) };
      const p = lanes.findIndex((l) => l.key === "planned");
      lanes.splice(p < 0 ? lanes.length : p + 1, 0, lane);
    }
    const errs = [this.homeErr, here ? this.hereErr : null, ...this.repos.filter((r) => r.error).map((r) => { const n = r.root.split("/").pop(); return `${r.on ? `${n} @ ${r.on}` : n}: ${r.error}`; })].filter(Boolean); // every source that failed, for the one header indicator (hereErr only while its backlog is shown: a stale one would also freeze the badge)
    const musterErrs = [...new Set(this.repos.map((r) => r.on ?? ""))].flatMap((m) => musterErrors(shared(MUSTER + m)).map((e) => (m ? `${e} @ ${m}` : e)));
    const shown = lanes.filter((l) => l.key === "needs" || l.key === "backlog" || l.rows.length || errs.length); // an empty lane is not drawn, unless a source failed: then empty may only mean "could not load", and the lane says so
    return { lanes: shown, errs, musterErrs, order: shown.flatMap((l) => (l.key === "done" && !this.doneOpen ? [] : l.rows)) };
  }


  renderHome(cx) {
    const k = tokens(), { lanes, order, errs, musterErrs } = this.homeView(), warns = [...errs, ...musterErrs, ...(this.archiveErr ? [this.archiveErr] : [])];
    this.order = order;
    if (this.ask.typing) { const open = order.find((r) => r.key === this.ask.open); if (!(open?.requests ?? []).some((q) => this.ask.notes[q.id])) this.ask.typing = false; } // the focused note field left without a blur (answered elsewhere): give Home's keys back
    if (!errs.length) this.syncBadge(lanes.find((l) => l.key === "needs")?.rows.length ?? 0); // live: a newly blocked agent re-renders Home by itself
    if (!order.some((r) => r.key === this.cur)) this.cur = order[0]?.key ?? null; // the selection follows the data: a row that left hands over to the first
    const label = (r) => { const n = r.root.split("/").pop(); return r.on ? `${n} @ ${r.on}` : n; };
    const note = (text) => div().px(8).py(4).text_size(TEXT.sm).text_color(k.dim).child(text);
    const glyph = (r) => (r.tone === "working" ? Spinner({ size: 14, color: k.working }) : Icon(r.icon, { size: 14, color: { blocked: k.blocked, done: k.success }[r.tone] ?? k.dim }));
    const rowEl = (r) => {
      const on = r.key === this.cur;
      const actions = h_flex().id(`x-${r.key}`).flex_none().gap(4).items_center().on_mouse_down("left", (_e, cx) => cx.stop_propagation()) // a press on a button is not a press on the row (the same guard as button(), main.js)
        .when(r.act, (e) => e.child(Button(`a-${r.key}`, { label: r.act.label, iconRight: r.requests?.length ? "chevron-down" : undefined, size: "sm", variant: on ? "default" : "ghost", kbd: on && r.lane !== "done" ? "⏎" : undefined, onClick: (_e, cx) => { cx.stop_propagation(); r.act.go(cx); } })))
        .when(r.tab, (e) => e.child(Button(`t-${r.key}`, { label: r.tab.label, size: "sm", variant: "ghost", onClick: (_e, cx) => { cx.stop_propagation(); r.tab.go(cx); } })))
        .when(r.drop, (e) => e.child(Button(`d-${r.key}`, { label: r.drop.label, size: "sm", variant: "ghost", tooltip: "Archive this run: it leaves Home. Cleanup removes its worktree once no pull request from it is open (unmerged work is kept as a bundle first)", onClick: (_e, cx) => { cx.stop_propagation(); r.drop.go(cx); } })))
        .children(this.agentMenu(`m-${r.key}`, r.act?.pick, r.act?.go))
        .when(r.url, (e) => e.child(Button(`o-${r.key}`, { icon: "external", size: "icon-sm", variant: "ghost", tooltip: r.urlLabel ?? "Open on GitHub", onClick: (_e, cx) => { cx.stop_propagation(); this.openGitHub(r.url); } })));
      const el = h_flex().id(`r-${r.key}`).px(8).gap(10).min_w(0).flex_none().items_center().rounded(RADIUS.md).cursor_pointer()
        .bg(on ? k.selected : NONE).hover((s) => s.bg(on ? k.selected : k.accent))
        .on_click((_e, cx) => { this.cur = r.key; cx.notify(); if (r.jump) r.jump(); });
      return r.dense
        ? el.h(30)
          .child(div().w(48).flex_none().child(Mono(r.ref ?? "")))
          .child(div().flex_1().min_w(0).truncate().child(r.title))
          .when(!this.narrow(520), (e) => e.child(div().flex_none().max_w(240).truncate().text_size(TEXT.xs).text_color(k.mutedFg).child(r.meta)))
          .child(actions)
        : el.py(7)
          .child(glyph(r))
          .child(v_flex().flex_1().min_w(0).gap(1)
            .child(div().truncate().font_medium().child(r.title))
            .child(div().truncate().text_size(TEXT.xs).text_color(k.mutedFg).child(r.meta)))
          .child(actions);
    };
    const openBacklog = (r) => run("tab.new", { name: "Backlog", mod: "forge", props: { view: "backlog", root: r.root, on: r.on } });
    const kids = [], at = {}; // the scroll area's direct children, and each row's index among them (scroll_to_item counts direct children)
    const drawn = new Set(lanes.flatMap((l) => (l.key === "done" && !this.doneOpen ? [] : l.rows.map((r) => r.key))));
    if (this.ask.open && this.ask.open !== "rail" && !drawn.has(this.ask.open)) { const said = this.askSaid(); if (said) kids.push(said); } // the answered row left the lists: its result line still shows (Escape closes it)
    for (const l of lanes) {
      const folded = l.key === "done" && !this.doneOpen;
      const title = div().min_w(0).truncate().child(l.title); // an element, so a long "Backlog · repo @ machine" truncates instead of wrapping (SectionHeader's own text cannot shrink)
      if (l.key === "done") kids.push(SectionHeader(title, { count: l.count, id: "lane-done", action: Icon(folded ? "chevron-right" : "chevron-down", { size: 14, color: k.dim }) }).mt(10).min_w(0).flex_none().cursor_pointer().on_click((_e, cx) => { this.doneOpen = !this.doneOpen; cx.notify(); }));
      else kids.push(SectionHeader(title, { count: l.key === "backlog" && l.loading ? undefined : l.count, action: l.key === "backlog" ? Button("h-bo", { label: "Open backlog", size: "sm", variant: "ghost", onClick: () => openBacklog(l.here) }) : undefined }).mt(10).min_w(0).flex_none());
      if (l.key === "needs" && !l.rows.length) kids.push(note(!this.loaded ? "Loading…" : errs.length ? `Can't tell: ${errs[0]}` : "All clear. Nothing is waiting on you.")); // a failed fetch is never "all clear"
      if (l.key !== "needs" && l.key !== "backlog" && !l.rows.length) kids.push(note("Nothing loaded. A source failed, see the warning above.")); // only drawn when errs is non-empty (homeView)
      if (l.key === "backlog" && l.loading) kids.push(this.hereErr ? note(this.hereErr) : v_flex().px(8).py(4).gap(8).child(Skeleton({ h: 14 })).child(Skeleton({ h: 14, w: 320 })));
      if (l.key === "backlog" && !l.loading && !l.rows.length) kids.push(note("No open issues."));
      if (!folded) for (const r of l.rows) { at[r.key] = kids.length; kids.push(rowEl(r));
        if (this.ask.open === r.key) { for (const q of r.requests ?? []) kids.push(this.requestBlock(q, r.on, r.run)); const said = this.askSaid(); if (said) kids.push(said); } }
      if (l.key === "backlog" && l.count > l.rows.length) kids.push(note(`${l.count - l.rows.length} more in the backlog`));
    }
    if (this.reveal) { this.reveal = false; if (at[this.cur] != null) this.scroll.scroll_to_item(at[this.cur]); } // only after a key moved the selection: a wheel scroll is never undone
    if (this.repos.length) kids.push(h_flex().mt(10).px(8).gap(4).items_center().flex_wrap().flex_none().text_size(TEXT.sm).text_color(k.mutedFg)
      .child(div().mr(4).child("Backlogs"))
      .children(this.repos.map((r) => Button(`h-bk-${r.on ?? ""}-${r.root}`, { label: label(r), size: "sm", variant: "ghost", onClick: () => openBacklog(r) }))));
    const first = !this.loaded && !this.repos.length; // no snapshot yet: the very first open
    return v_flex().id("root").size_full().bg(k.canvas).text_size(TEXT.base).text_color(k.foreground).on_size_change(this.onSize)
      .track_focus(this.keys).on_mouse_down("left", () => this.keys.focus()).on_key_down((e, cx) => { if (this.homeKey(e, cx)) cx.stop_propagation(); })
      .child(h_flex().px(20).py(10).gap(10).items_center().flex_none().border_b(1).border_color(k.border)
        .child(div().flex_none().font_semibold().text_size(TEXT.lg).child("Forge"))
        .child(div().flex_1().min_w(0))
        .when(warns.length, (e) => e.child(h_flex().id("health").min_w(0).flex_shrink(1).gap(6).items_center().text_size(TEXT.xs).text_color(k.warning).tooltip(warns.join(" · "))
          .child(Icon("triangle-alert", { size: 14, color: k.warning }))
          .child(div().truncate().min_w(0).child(warns.length === 1 ? warns[0] : `${warns.length} sources are stale`))))
        .child(this.force ? h_flex().w(28).h(28).flex_none().items_center().justify_center().child(Spinner({ size: 14, color: k.mutedFg }))
          : Button("refresh", { icon: "refresh-cw", size: "icon-sm", variant: "ghost", tooltip: "Refresh", onClick: (_e, cx) => { this.force = true; cx.notify(); this.refreshHome(cx); } }))
        .child(Button("start", { label: "Start work", icon: "plus", size: "sm", onClick: () => this.openStart(null, null, null) })))
      .when(first, (el) => el.child(v_flex().px(20).py(16).gap(10).child(Skeleton({ h: 14, w: 120 })).child(Skeleton({ h: 30 })).child(Skeleton({ h: 30 })).child(Skeleton({ h: 30 }))))
      .when(!first, (el) => el.child(v_flex().id("home-body").flex_1().min_h(0).overflow_y_scroll().track_scroll(this.scroll).px(12).pb(12).gap(2).children(kids)))
      .when(!first && !this.narrow(560), (el) => el.child(KeyHints([["j", "down"], ["k", "up"], ["⏎", "run the row's action"], ["o", "open on GitHub"], ["r", "refresh"]])));
  }

  renderBacklog(cx) {
    const t = theme(), q = this.search.value().trim().toLowerCase(), taken = takenIssues(this.live()), me = this.data.me;
    const labels = (i) => (i.labels ?? []).map((l) => l.name);
    const shelved = this.data.issues.filter((i) => labels(i).includes("shelved") && !taken.has(i.number)); // already resumed → it is a track, not a shelf
    const pass = (i) => this.filter === "all" || (this.filter === "bug" && kind(i) === "bug") || (this.filter === "feature" && kind(i) === "feature") || (this.filter === "agent" && isParked(i)) || (this.filter === "yours" && i.author?.login === me);
    const rows = this.data.issues.filter((i) => !labels(i).includes("shelved") && pass(i) && (!q || `#${i.number} ${i.title} ${i.body ?? ""}`.toLowerCase().includes(q)));
    const chips = [["all", "All"], ["bug", "Bugs"], ["feature", "Features"], ["agent", "Parked by agents"], ["yours", "Yours"]];
    const cell = (w, el) => div().w(w).flex_none().child(el);
    const wide = !this.narrow(640); // below this the KIND, PARKED FROM and BY columns go, header and rows together
    const row = (i) => {
      const tk = taken.get(i.number), k = kind(i), parked = isParked(i);
      const from = parkedFrom(i);
      return h_flex().id(`b-${i.number}`).px(8).py(6).gap(10).items_center().rounded(6).hover((e) => e.bg(t.hover)).when(tk, (e) => e.opacity(0.55))
        .child(cell(64, this.link(t, `bl-${i.number}`, `#${i.number}`, i.url)))
        .when(wide, (e) => e.child(cell(72, k ? div().px(6).rounded(9).text_size(10.5).bg(k === "bug" ? alpha(t.blocked, "22") : alpha(t.ansi5, "22")).text_color(k === "bug" ? t.blocked : t.ansi5).child(k) : div())))
        .child(v_flex().flex_1().min_w(0).child(div().truncate().font_medium().child(i.title)).child(div().truncate().text_size(11).text_color(t.muted).child((i.body ?? "").split("\n").find(Boolean) ?? "")))
        .when(wide, (e) => e.child(cell(150, div().truncate().text_size(11).text_color(t.muted).child(tk ? `in track "${tk}"` : from)))
          .child(cell(90, div().px(6).rounded(9).truncate().text_size(10.5).bg(parked ? alpha(t.accent, "22") : t.border).text_color(parked ? t.ansi12 : t.muted).child(parked ? "agent" : i.author?.login === me ? "you" : i.author?.login ?? ""))))
        .child(cell(32, MONO(div()).text_size(11).text_color(t.muted).child(since(i.createdAt))))
        .child(cell(56, tk ? div() : this.button(t, `st-${i.number}`, "Start", () => this.openStart(i.number))));
    };
    return v_flex().id("root").size_full().bg(t.canvas).text_size(13).text_color(t.foreground).on_size_change(this.onSize)
      .child(this.header(t, "Backlog", [
        div().w(240).min_w(140).flex_shrink(1).h(28).px(8).flex().items_center().rounded(6).border(1).border_color(t.input).bg(t.surface).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).child(Input.new(this.search).h_full().w_full().text_size(12)),
        ...chips.map(([k, l]) => this.button(t, `f-${k}`, l, (cx) => { this.filter = k; this.shown = 50; cx.notify(); }).when(this.filter === k, (e) => e.bg(t.selection))),
        this.button(t, "home", "Home", () => this.openHome()),
      ]))
      .when(this.error, (el) => el.child(this.empty(t, this.error)))
      .when(shelved.length, (el) => el.child(v_flex().mx(12).mt(10).p(10).gap(6).rounded(8).bg(t.surface).border(1).border_color(alpha(t.ansi5, "66"))
        .child(div().text_size(10.5).font_semibold().text_color(t.ansi5).child("SHELVED WORK — a branch is waiting"))
        .children(shelved.map((i) => h_flex().id(`sh-${i.number}`).gap(10).items_center().py(3)
          .child(this.link(t, `shl-${i.number}`, `#${i.number}`, i.url))
          .child(div().flex_1().min_w(0).truncate().child(i.title))
          .child(MONO(div()).text_size(11).text_color(t.muted).child(since(i.createdAt)))
          .child(this.button(t, `rs-${i.number}`, "Resume", () => this.openStart(i.number), true))))))
      .child(v_flex().flex_1().overflow_y_scroll().px(12).py(10).gap(1)
        .child(h_flex().px(8).pb(4).gap(10).text_size(10.5).font_semibold().text_color(t.muted)
          .child(cell(64, div().child("ISSUE"))).when(wide, (e) => e.child(cell(72, div().child("KIND")))).child(div().flex_1().min_w(0).child("TITLE")).when(wide, (e) => e.child(cell(150, div().child("PARKED FROM"))).child(cell(90, div().child("BY")))).child(cell(32, div().child("AGE"))).child(cell(56, div())))
        .children(rows.length ? rows.slice(0, this.shown).map(row) : [this.empty(t, this.data.issues.length ? "nothing matches" : this.issuesAt ? "no open issues" : this.error ? "couldn't load the issues" : "loading…")]) // a failed fetch is never "no open issues"
        .child(h_flex().px(8).py(10).gap(12).items_center().text_size(11.5).text_color(t.muted)
          .child(div().child(`showing ${Math.min(this.shown, rows.length)} of ${rows.length}`))
          .when(rows.length > this.shown, (e) => e.child(this.button(t, "more", "Load 50 more", (cx) => { this.shown += 50; cx.notify(); })))));
  }
  initDetail(cx) {
    this.initAsk();
    this.tab = "design"; this.docs = {}; this.editing = false; this.editor = null; this.saveMsg = null; this.log = []; this.reloading = false; this.issueInfo = {}; this.prBody = null;
    cx.spawn(async (cx) => { if (this.on) return; // a remote track: refresh() (GH_TTL timer) reloads it
      while (!this.trackPath()) { if ((this.fetched && this.data.worktrees.length) || (this.error && !this.root)) return; await cx.sleep(1000); } // this.fetched: seeded worktrees are not a verdict — a worktree newer than the snapshot is still coming // a key-opened pane has no path until refresh() has the worktrees; loaded and still none: not in a track, nothing will change that
      for (;;) {
      try { await watchFolder(`${this.trackPath()}/docs`); } catch { if (this.data.worktrees.length && !this.track()) return; await cx.sleep(5000); continue; }
      if (!this.editing) { this.docs = {}; this.loadDoc(cx); }
    } }); // ends only when the worktree is gone (a missing docs/ retries every 5 s); while editing, save() reconciles instead
    this.loadDoc(cx);
  }
  // Reads the shown tab's file once per change; `expected` is the text on disk when it was read. reload: re-read everything, swap in when done.
  loadDoc(cx, reload = false) {
    cx.spawn(async (cx) => {
      const tr = this.track(); if (!tr) return;
      if (reload) { if (this.reloading) return; this.reloading = true; }
      try {
        const docs = reload ? {} : this.docs;
        for (const key of ["design", "plan"]) {
          if (!reload && docs[key] && docs[key].rel !== tr[key] && !this.editing) delete docs[key]; // a renamed file must reload
          const rel = tr[key]; if (!rel || docs[key]) continue;
          try { docs[key] = { rel, text: (await readTextFile(`${tr.path}/${rel}`, { on: this.on })) ?? "" }; } catch (e) { const old = this.docs[key]; docs[key] = reload && old?.rel === rel && old.text != null ? old : { rel, text: null, err: String(e) }; } // text null = unreadable: shown, never editable
        }
        if (reload) { if (this.editing) return; this.docs = docs; }
        const lg = await this.git(["log", "-6", "--format=%h%x09%s%x09%cr"], tr.path);
        if (!lg.failed) this.log = lg.out.split("\n").filter(Boolean).map((l) => l.split("\t")); // a failed remote run keeps the last list
        cx.notify();
      } finally { if (reload) this.reloading = false; }
    });
  }
  edit(cx) {
    const d = this.docs[this.tab]; if (!d || d.text === null) return;
    this.saveMsg = null;
    this.editBase = d.text; // NOT this.base (that is the git base ref the header and refresh use) — what the person started from: the `expected` for the save and the merge base — never the reloaded text
    this.editor = EditorState.new({ language: "markdown", value: d.text, soft_wrap: true, line_numbers: false, folding: false });
    this.editing = true; cx.notify();
  }
  // Stale save: 3-way merge with git merge-file (base = what we read, ours = the edit, theirs = disk).
  // Markers left → write them and open an agent tab in the worktree to resolve. Never a refusal.
  async save(cx) {
    if (this.saving) return;
    const tr = this.track(), d = this.docs[this.tab]; if (!tr || !d) return;
    this.saving = true; let tmp = null;
    try {
      const path = `${tr.path}/${d.rel}`, ours = this.editor.value();
      try { await writeTextFile(path, ours, this.editBase); this.saveMsg = "saved"; }
      catch {
        const raw = await readTextFile(path), theirs = raw ?? ""; // raw is null when the file is gone: expecting null recreates it
        const dir = `${appHome()}/data/forge-merge`; tmp = `${dir}/${Date.now()}`; // per save, so two panes never share files
        await mkdir(dir, { recursive: true });
        await Promise.all([writeFile(`${tmp}.base`, this.editBase), writeFile(`${tmp}.ours`, ours), writeFile(`${tmp}.theirs`, theirs)]);
        const r = await exec("git", ["merge-file", "-p", "-L", "yours", "-L", "before", "-L", "agent", `${tmp}.ours`, `${tmp}.base`, `${tmp}.theirs`]);
        // merge-file exits with the conflict count (0..127); anything else (a null code from a kill, 255) is an error with empty stdout — never write that over the file.
        if (!(r.code >= 0 && r.code <= 127)) { this.saveMsg = `merge failed: ${(r.stderr || "git merge-file error").trim()} — your text is still in the editor`; cx.notify(); return; }
        await writeTextFile(path, r.stdout, raw);
        if (r.code === 0) this.saveMsg = "merged with an agent's edit and saved";
        else { this.saveMsg = "conflict — an agent tab is resolving it"; this.openAgent(tr.path, `Resolve the conflict markers in ${d.rel} (yours = the person's edit, agent = your earlier write); keep both intents, then stop.`, { track: tr }); }
      }
      this.docs = {}; this.editing = false; this.editor = null; this.editBase = null; this.loadDoc(cx); cx.notify();
    } catch (e) { this.saveMsg = `save failed: ${e?.message ?? e} — your text is still in the editor`; cx.notify(); }
    finally { this.saving = false; if (tmp) exec("rm", ["-f", `${tmp}.base`, `${tmp}.ours`, `${tmp}.theirs`]).catch(() => {}); }
  }
  renderDetail(cx) {
    const t = theme(), tr = this.track();
    if (!tr) {
      const pane = (...kids) => v_flex().id("root").size_full().bg(t.surface).p(12).gap(8).text_color(t.dim).children(kids);
      if (!this.data.worktrees.length && !this.error) return pane("loading…");
      if (this.trackPath() && this.data.worktrees.length) return pane("This track's worktree is gone (shelved or removed).");
      const here = this.data.drafts ?? [];
      return pane(div().font_semibold().text_size(14).text_color(t.foreground).child(this.repoName() || "No repo"), this.data.worktrees.length ? "Not in a track." : this.error,
        ...(here.length ? [div().text_size(12).text_color(t.muted).child("Drafts here (not dispatched yet)"), ...here.map((d) => {
          const ds = this.draftAct(d, this.root, this.on);
          return h_flex().gap(8).items_center().min_w(0)
            .child(MONO(div()).flex_1().min_w(0).truncate().text_color(t.foreground).child(`${d.slug} · ${d.design ? "design ✓" : "design –"} · ${d.plan ? "plan ✓" : "plan –"}`))
            .children([["design", "Read design"], ["plan", "Read plan"]].filter(([k]) => d[k] && !this.on).map(([k, l]) => this.button(t, `rd-${d.slug}-${k}`, l, () => exec("open", [`${this.root}/${d[k]}`]))))
            .child(this.button(t, `ds-${d.slug}`, ds.label, ds.go, true))
            .children(this.agentMenu(`m-ds-${d.slug}`, ds.pick, ds.go));
        })] : []),
        h_flex().gap(8).child(this.button(t, "start", "+ Start work", () => this.openStart(null), true))
          .child(this.button(t, "home", "Home", () => this.openHome())));
    }
    const color = this.groupColor(t, tr.group), live = ownsTree(tr.run, tr.merged), nx = live ? this.runTab(tr, this.on) : this.next(tr), gh = this.repoUrl(); // a handed-off run owns its worktree: no next step, no shelve, no second agent
    const tabs = [["design", "Design"], ["plan", "Plan"], ["pr", tr.pr ? `PR #${tr.pr.number}${tr.pr.isDraft ? " (draft)" : ""}` : "PR"], ["issues", `Issues (${tr.issues.filter((n) => !this.issueInfo[n]?.pr).length})`]];
    const tabEl = (k, l) => div().id(`t-${k}`).flex_none().px(10).py(7).text_size(12.5).cursor_pointer().border_b(2).border_color(this.tab === k ? t.accent : NONE).text_color(this.tab === k ? t.foreground : t.muted).child(l)
      .on_click((_e, cx) => {
        if (this.editing) return;
        this.tab = k;
        if (k === "issues") cx.spawn((cx) => this.fetchIssues(cx));
        if (k === "pr" && tr.pr) this.fetchPrBody(cx, tr.pr.number);
        cx.notify();
      });
    const doc = (key) => {
      const begin = (_cx, agent) => this.openAgent(tr.path, { skill: "start" }, { agent, track: tr });
      const d = this.docs[key];
      if (!tr[key]) return v_flex().p(12).gap(8).child(div().text_color(t.dim).child(`no ${key} on this branch yet`)).when(!live, (e) => e.child(h_flex().gap(4).items_center().child(this.button(t, `mk-${key}`, key === "design" ? "Brainstorm" : "Plan", begin, true)).children(this.agentMenu(`m-mk-${key}`, { on: this.on, track: tr }, begin))));
      if (!d) return this.empty(t, "loading…");
      if (d.text === null) return this.empty(t, `can't read ${d.rel}: ${d.err}`);
      if (this.editing) return Editor.new(this.editor).flex_1().min_h(0);
      const body = v_flex().flex_1().min_h(0).px(16).py(12).child(TextView.markdown(`doc-${key}`, d.text).selectable().scrollable());
      if (key !== "plan") return body;
      const tasks = planTasks(d.text, tr.pr?.body);
      const blocked = lead(tr)?.status === "blocked" ? lead(tr) : null;
      return v_flex().flex_1().min_h(0)
        .when(blocked, (e) => e.child(h_flex().mx(16).mt(8).p(8).gap(8).items_center().rounded(6).bg(alpha(t.blocked, "14")).border(1).border_color(alpha(t.blocked, "66"))
          .child(div().flex_1().text_size(12).text_color(t.blocked).child("The build is waiting on you in its tab."))
          .child(this.button(t, "ans", "Answer", () => run("agent.focus", { terminal: blocked.address }), true))))
        .child(v_flex().px(16).py(8).gap(3).children(tasks.map((k) => h_flex().gap(8).items_center().text_size(12.5)
          .child(MONO(div()).w(16).text_color(k.done ? t.ansi2 : t.dim).child(k.done ? "✓" : "○"))
          .child(MONO(div()).text_color(t.muted).child(`T${k.n}`))
          .child(div().flex_1().min_w(0).truncate().text_color(k.done ? t.muted : t.foreground).child(k.title)))))
        .child(body);
    };
    const prTab = () => !tr.pr ? this.empty(t, "no PR yet — the build opens a draft PR as its first step")
      : v_flex().flex_1().min_h(0).px(16).py(12).gap(8)
        .child(h_flex().gap(8).items_center().child(div().font_semibold().flex_1().min_w(0).truncate().child(tr.pr.title)).child(div().text_size(11).text_color(t.muted).child(tr.pr.state.toLowerCase())).child(this.link(t, "prgh", "Open on GitHub", tr.pr.url)))
        .when(this.prBody?.n === tr.pr.number && this.prBody.failed, (e) => e.child(div().text_size(11).text_color(t.muted).child("couldn't load the full description")))
        .child(TextView.markdown("pr-body", (this.prBody?.n === tr.pr.number && !this.prBody.failed ? this.prBody.body : tr.pr.body) ?? "").selectable().scrollable());
    const issuesTab = () => v_flex().p(8).gap(2).children(tr.issues.length ? tr.issues.filter((n) => !this.issueInfo[n]?.pr).map((n) => {
      const i = this.issueInfo[n];
      return h_flex().id(`li-${n}`).px(8).py(6).rounded(6).gap(8).items_center().hover((e) => e.bg(t.hover))
        .child(MONO(div()).text_size(11).text_color(t.muted).child(`#${n}`))
        .child(div().flex_1().min_w(0).truncate().text_color(i?.state === "CLOSED" || !i || i.failed ? t.dim : t.foreground).child(!i ? "loading…" : i.failed ? "couldn't load" : i.title))
        .child(this.link(t, `ligh-${n}`, "Open on GitHub", i?.url ?? `${gh}/issues/${n}`));
    }) : [this.empty(t, "no linked issues")]);
    const slim = this.narrow(720); // below this the rail goes: reason + Next move under the header
    const rail = v_flex().id("rail").w(220).flex_none().overflow_y_scroll().p(12).gap(14).border_l(1).border_color(t.border).text_size(12)
      .child(v_flex().gap(4).child(div().text_size(10.5).font_semibold().text_color(t.muted).child("WAITING ON")).child(div().text_color(tr.group === "needs" ? t.blocked : t.foreground).child(tr.reason)))
      .when(tr.requests.length || this.ask.open === "rail", (el) => el.child(v_flex().gap(4)
        .child(div().text_size(10.5).font_semibold().text_color(t.muted).child("REQUESTS"))
        .child(h_flex().child(Button("rail-ask", { label: "Answer", size: "sm", onClick: (_e, cx) => this.toggleAsk("rail", tr.requests, this.on, cx) })))
        .children(this.ask.open === "rail" ? [...tr.requests.map((q) => this.requestBlock(q, this.on, tr.run)), this.askSaid()].filter(Boolean) : [])))
      .when(nx, (el) => el.child(v_flex().gap(4).child(div().text_size(10.5).font_semibold().text_color(t.muted).child("NEXT")).child(h_flex().gap(4).items_center().child(this.button(t, "rnx", nx.label, nx.go, true)).children(this.agentMenu("m-rnx", nx.pick, nx.go)))))
      .child(v_flex().gap(4).child(div().text_size(10.5).font_semibold().text_color(t.muted).child("AGENTS ON THIS TRACK"))
        .children(tr.agents.length ? tr.agents.map((a) => h_flex().id(`ag-${a.address}`).gap(6).items_center().cursor_pointer().hover((e) => e.text_color(t.accent)).on_click(() => run("agent.focus", { terminal: a.address }))
          .child(div().w(7).h(7).rounded(4).bg(t[a.status] ?? t.idle)).child(MONO(div()).child(a.address)).child(div().text_color(t.muted).child(a.status))) : [div().text_color(t.dim).child("none")]))
      .child(v_flex().gap(4).child(div().text_size(10.5).font_semibold().text_color(t.muted).child("ACTIVITY"))
        .children(this.log.length ? this.log.map(([h, s, when]) => v_flex().min_w(0).child(div().truncate().child(s)).child(MONO(div()).text_size(10.5).text_color(t.dim).child(`${h} · ${when}`))) : [div().text_color(t.dim).child("no commits yet")]));
    const canEdit = !this.on && (this.tab === "design" || this.tab === "plan") && this.docs[this.tab]?.text != null;
    return v_flex().id("root").size_full().bg(t.surface).text_size(13).text_color(t.foreground).on_size_change(this.onSize)
      .child(h_flex().px(12).py(8).gap(8).items_center().flex_wrap().border_b(1).border_color(t.border)
        .child(div().font_semibold().text_size(14).truncate().min_w(0).child(tr.slug))
        .child(MONO(div()).text_size(11).text_color(t.muted).truncate().min_w(0).flex_shrink(1).child(tr.branch))
        .when(tr.pr, (e) => e.child(this.link(t, "hpr", `PR #${tr.pr.number}`, tr.pr.url)))
        .children(tr.issues.slice(0, 3).map((n) => this.link(t, `hi-${n}`, `#${n}`, `${gh}/issues/${n}`)))
        .child(h_flex().flex_grow(1).justify_end().items_center().gap(8)
          .child(div().px(6).py(1).rounded(9).text_size(10.5).bg(alpha(color, "22")).text_color(color).child(chip(tr)))
          .when(!tr.merged && !live, (e) => e.child(this.button(t, "shelve", "Shelve → issue", () => this.shelve(tr))).children(this.agentMenu("m-shelve", { on: this.on, track: tr }, (_cx, a) => this.shelve(tr, a))))))
      .when(slim, (el) => el.child(h_flex().px(12).py(6).gap(8).items_center().border_b(1).border_color(t.border).text_size(12)
        .child(div().text_size(10.5).font_semibold().text_color(t.muted).flex_none().child("WAITING ON"))
        .child(div().flex_1().min_w(0).truncate().text_color(tr.group === "needs" ? t.blocked : t.foreground).child(tr.reason))
        .when(nx, (e) => e.child(h_flex().flex_none().gap(4).items_center().child(this.button(t, "rnx", nx.label, nx.go, true)).children(this.agentMenu("m-rnx", nx.pick, nx.go))))))
      .child(h_flex().flex_1().min_h(0).items_stretch()
        .child(v_flex().flex_1().min_w(0)
          .child(h_flex().px(8).items_center().gap(8).border_b(1).border_color(t.border)
            .child(h_flex().id("tabs").flex_1().min_w(0).overflow_x_scroll().children(tabs.map(([k, l]) => tabEl(k, l))))
            .child(h_flex().flex_none().items_center().gap(8)
              .when(this.saveMsg, (e) => e.child(div().text_size(11).text_color(t.muted).child(this.saveMsg)))
              .when(canEdit && !this.editing, (e) => e.child(this.button(t, "edit", "Edit", (cx) => this.edit(cx))))
              .when(this.editing, (e) => e.child(this.button(t, "cancel", "Cancel", (cx) => { this.editing = false; this.editor = null; this.saveMsg = null; this.docs = {}; this.loadDoc(cx); cx.notify(); })).child(this.button(t, "save", "Save", (cx) => cx.spawn((cx) => this.save(cx)), true)))))
          .child(this.tab === "design" ? doc("design") : this.tab === "plan" ? doc("plan") : this.tab === "pr" ? prTab() : issuesTab()))
        .when(!slim, (el) => el.child(rail)));
  }
  initStart(cx) {
    this.pickRepos = null; this.finding = false; // repos to choose from when no repo is focused; null until discovered
    this.mode = "issue"; this.sel = props().issue ?? null; this.alsoIssue = true; this.busy = null;
    this.title = InputState.new({ placeholder: "e.g. Shelve a track with a reason" });
    this.title.on("change", (_e, cx) => cx.notify());
    this.brief = TextareaState.new({ placeholder: "Links, constraints, what you already ruled out…", rows: 6 });
    this.wayPick = null; this.from = null; this.buildWith = null; this.decide = null; this.draft = props().draft ?? null; this.docsSet = false; this.bwFor = null;
    this.designDoc = InputState.new({ placeholder: "docs/decisions/….md" }); this.planDoc = InputState.new({ placeholder: "docs/plans/….md" }); this.verify = InputState.new({ placeholder: "the test command that must pass" });
    for (const s of [this.designDoc, this.planDoc, this.verify]) s.on("change", (_e, cx) => { if (!this.launching) this.busy = null; cx.notify(); });
    this.fillDocs();
  }
  // The answer a repo preselects, read once per repo: .claude/dev-loop.md, else .claude/tally-dev-loop.md (the first that exists decides, as the routing hook).
  async loadBuildWith(root, on, cx) {
    if (this.bwFor === root) return; this.bwFor = root; this.buildWith = null; this.decide = null;
    for (const f of ["dev-loop.md", "tally-dev-loop.md"]) { const t = await readTextFile(`${root}/.claude/${f}`, { on }).catch(() => null); if (t != null) { this.buildWith = buildWith(t); this.decide = decideOf(t); break; } }
    cx.notify();
  }
  // Each file field takes the repo's first draft of its kind, once; a draft plan makes "A plan" the start that is picked first.
  fillDocs() {
    const ds = this.data.drafts ?? [], design = ds.find((d) => d.design)?.design, plan = ds.find((d) => d.plan)?.plan;
    if (this.docsSet || !(design || plan)) return; this.docsSet = true;
    if (design) this.designDoc.set_value(design);
    if (plan) { this.planDoc.set_value(plan); this.from ??= "plan"; }
  }
  startAgent() { return pickAgent(this.agentList(this.on)) ?? CLAUDE; } // the agent the Start button names
  // The answer Start runs with `agent`. offer: "Hand it off" is drawn (the files backend answers on this machine and the agent's kind has roles).
  // key: the person's pick, else the repo's build-with line, else together; handed-off only while it is offered.
  // refused: the question was drawn for the Start button's agent with Hand it off picked (by the person or the repo's line), and another agent
  // whose kind has no roles was picked from the ▾.
  wayNow(agent = this.startAgent()) {
    const starts = this.musterOf(this.on)?.starts, shown = canHandOff({ muster: starts, kind: kindFor(this.startAgent().key) });
    const want = shown ? (this.wayPick ?? this.buildWith ?? "together") : "together"; // no question drawn for the Start button's agent: always together
    const offer = canHandOff({ muster: starts, kind: kindFor(agent.key) });
    return { offer, key: offer && want === "handed-off" ? "handed-off" : "together", refused: !offer && want === "handed-off" && shown };
  }
  // The starts the dialog draws now, and the one that is picked (the first when the pick is no longer drawn).
  fromNow() {
    const list = startsFrom({ scratch: this.mode === "scratch", bug: !!this.musterOf(this.on)?.has.includes("bug") });
    return { list, from: list.some((c) => c.key === this.from) ? this.from : list[0].key };
  }
  // What a hand-off from the dialog starts from, for handOff(): the file, or the brief's text, and `gap`: why it cannot start yet.
  handOffInput() {
    const { from } = this.fromNow(), typed = from === "design" ? this.designDoc.value() : from === "plan" ? this.planDoc.value() : null, verify = this.verify.value();
    const extra = this.brief.value().trim(), brief = from === "job" || from === "bug" ? `${this.title.value().trim()}${extra ? `\n\n${extra}` : ""}\n` : null;
    return { from, file: docFor(from, typed), verify, brief, gap: handOffGap({ from, file: typed, verify }) };
  }
  // A hand-off: the engine makes the worktree (through its host), the card and the pane, so Home makes none. Home writes the brief file when
  // the start sends one, opens the track pane on the worktree the launch names, and removes the drafts the launch carried to the branch.
  // It always runs on files, where Home can answer: with only Hermes answering, no hand-off is offered.
  async handOff(cx, { from, file = null, verify = "", brief = null, branch, title, issue = null, agent, draft = null }) {
    const m = this.musterOf(this.on), say = (s) => { this.busy = s; cx.notify(); };
    if (!m?.starts) return say("Nothing on this machine can take a hand-off now. Choose Work on it together.");
    let tmp = null;
    try {
      if (brief != null) file = tmp = await this.writeBrief(brief);
      say("Handing it off…");
      const [cmd, args] = musterCmd("files", handOffArgv({ root: this.root, branch, title, from, file, verify, kind: kindFor(agent.key), issue: issue && m.has.includes("issue") ? issue.number : null, decide: m.has.includes("decide") ? this.decide : null }));
      const r = await exec(cmd, args, { cwd: this.root, on: this.on, timeout: 600000 }); // it returns once the first role has its brief
      if (r.code !== 0) return say((r.stderr || r.stdout || "The hand-off failed.").trim().split("\n").pop().replace(/^muster launch: /, "")); // nothing is removed
      let run; try { run = JSON.parse(r.stdout.trim().split("\n").pop()); } catch { // the run exists: a second Start would launch a duplicate
        await this.loadMuster(this.on, cx, true); this.handed = true; return say("Handed off, but its output could not be read: open Home to find the run.");
      }
      const wt = run.worktree ?? run.launch?.path;
      const left = await this.clearCarried(run, draft);
      await this.loadMuster(this.on, cx, true);
      if (wt) this.openTrack(wt, branch);
      if (left) { this.handed = true; return say(left); }
      this.dismiss();
    } finally { if (tmp) exec("rm", ["-f", tmp], { on: this.on }).catch(() => {}); } // the engine keeps its own copy of the brief
  }
  // After a hand-off the main checkout gives up what the launch carried to the branch (merge design, point 3): the launch JSON's `plan` and
  // `design` paths, each only when git neither tracks nor ignores it (`git ls-files --error-unmatch` fails, `git check-ignore` fails: the engine keeps ignored paths off the branch). The launch names a design that is already
  // committed on main too, and that file stays. Returns null, or the words to show when something stays behind. The one repo write Home makes itself.
  async clearCarried(run, draft) {
    const files = [run.plan, run.design].filter((f) => typeof f === "string" && f);
    const sh = 'for f; do git ls-files --error-unmatch -- "$f" >/dev/null 2>&1 || git check-ignore -q -- "$f" || { rm -f -- "$f" && printf "%s\\n" "$f"; } || exit 1; done';
    const r = files.length ? await exec("sh", ["-c", sh, "sh", ...files], { cwd: this.root, on: this.on }).catch(() => null) : { code: 0, stdout: "" };
    if (r?.code !== 0) return `Handed off, but ${files.join(" and ")} could not be removed from the main checkout.`;
    const gone = (r.stdout ?? "").split("\n").filter(Boolean), kept = draft ? [draft.plan, draft.design].filter((f) => f && !gone.includes(f)) : [];
    return kept.length ? `Handed off. ${kept.join(" and ")} stayed in the main checkout.` : null;
  }
  // The brief as a file on the machine the engine runs on, by absolute path. This computer: under the app's data folder, as save() keeps
  // its merge files. A connected machine: writeTextFile has no `on`, so one sh call writes it under that machine's temp folder.
  async writeBrief(text) {
    const name = `${Date.now()}.md`;
    if (!this.on) { const dir = `${appHome()}/data/forge-briefs`; await mkdir(dir, { recursive: true }); await writeFile(`${dir}/${name}`, text); return `${dir}/${name}`; }
    const r = await exec("sh", ["-c", 'd="${TMPDIR:-/tmp}/forge-briefs" && mkdir -p "$d" && printf %s "$2" > "$d/$1" && printf %s "$d/$1"', "sh", name, text], { on: this.on });
    if (r.code !== 0 || !r.stdout) throw new Error(`The brief could not be written on ${this.on}.`);
    return r.stdout;
  }
  // The track pane beside the pane the hand-off opened. With no Herdr space on that worktree (another host), a tab of its own.
  openTrack(wt, name) {
    const p = { view: "track", track: wt, root: this.root, on: this.on }, sp = this.spaceAt(wt, this.on), tabs = new Set((sp?.tabs ?? []).map((tb) => tb.id));
    const pane = sp ? panes().find((x) => tabs.has(x.tab) && x.terminal && x.cwd === wt)?.pane : null;
    if (pane) { run("space.select", { id: sp.id }); run("pane.split", { direction: "right", pane, mod: "forge", props: p }); }
    else run("tab.new", { name, mod: "forge", props: p });
  }
  findRepos(cx) { // once per open: discovery can take ~20 s with a connected machine
    if (this.route() !== "start" || this.discovered || this.finding) return;
    const known = this.knownRepos(); if (known.length) this.pickRepos ??= known.map(({ root, on }) => ({ root, on })); // Home's last list at once; discovery replaces it
    this.finding = true; cx.notify();
    cx.spawn(async (cx) => { try { this.pickRepos = (await this.discoverRepos()).repos; } finally { this.finding = false; this.discovered = true; cx.notify(); } });
  }
  // Always a worktree (the design: a track is a worktree), at Herdr's path so the spaces sidebar nests it under the repo.
  // Then one agent tab there with /forge:start — the agent decides debug / brainstorm / plan / build by reading.
  async start(cx, picked = null) {
    if (this.launching) return; // one launch at a time: a field edit clears busy, so busy alone cannot guard it
    this.launching = true;
    try { await this.launch(cx, picked); } finally { this.launching = false; cx.notify(); }
  }
  async launch(cx, picked) {
    if (this.handed) { this.dismiss(); return; } // a hand-off already launched; the dialog only shows its leftover line
    if (this.draft) return this.startDraft(cx, picked);
    const issue = this.mode === "issue" ? this.data.issues.find((i) => i.number === this.sel) : null;
    const title = this.mode === "issue" ? issue?.title : this.title.value().trim();
    if (!title) { this.busy = "Pick an issue or type a title."; cx.notify(); return; }
    if (!this.root) { this.busy = "No git repo here."; cx.notify(); return; }
    try {
      let branch = branchFor(issue, title);
      this.busy = "Checking the branch…"; cx.notify();
      const list = await knownAgents({ on: this.on }); // before worktree add: an unreachable machine fails here, not after the worktree exists (a cached answer may pass; worktree add then fails with nothing made)
      const agent = picked ?? pickAgent(this.agentList(this.on)) ?? pickAgent(list) ?? CLAUDE; // picked: from the Start button's menu; else the list its ▾ label came from (the button launches the agent it names), else this fresh one
      const way = this.wayNow(agent), h = way.key === "handed-off" ? this.handOffInput() : null, fromShelf = shelfBranch(issue) !== null;
      if (h && fromShelf) { this.busy = "This issue was shelved with work on its branch. Work on it together to resume it."; cx.notify(); return; } // the engine would start a fresh branch from the base, or refuse after making a card
      if (way.refused || h?.gap) { this.busy = way.refused ? "That agent cannot take a hand-off yet. Pick another, or choose Work on it together." : h.gap; cx.notify(); return; }
      await this.git(["fetch", "-q", "origin", "main"]);
      const has = (b) => this.hasBranch(b), onOrigin = (b) => this.onOrigin(b);
      if (!fromShelf && await has(branch)) { // never silently reuse a branch that isn't this shelf's: first free -2, -3, …
        const base = branch; let n = 2;
        for (; n <= 9; n++) { branch = `${base}-${n}`; if (!(await has(branch)) && !(await onOrigin(branch))) break; }
        if (n > 9) throw new Error(`${base} and ${base}-2…-9 are all taken — pick another title.`);
      }
      if (h) return await this.handOff(cx, { ...h, branch, title, issue, agent });
      this.busy = "Creating worktree…"; cx.notify();
      let exists = await has(branch);
      if (fromShelf && !exists && await onOrigin(branch)) { // a shelf from another machine: resume its work, not a fresh branch from main
        const f = await this.git(["fetch", "-q", "origin", `${branch}:${branch}`]);
        if (!f.ok) throw new Error(`could not fetch ${branch} from origin`);
        exists = true;
      } else if (fromShelf && exists && await onOrigin(branch)) await this.git(["fetch", "-q", "origin", `${branch}:${branch}`]); // fast-forward a stale local shelf branch; a non-ff or checked-out branch is left as is
      const path = `${await this.homeOn()}/.herdr/worktrees/${this.repoName()}/${branch.replace(/\//g, "-")}`; // Herdr's worktree path rule: branch with / as -
      const r = await exec("git", [...GIT, "worktree", "add", ...(exists ? [path, branch] : ["--no-track", "-b", branch, path, this.base])], { cwd: this.root, on: this.on });
      if (r.code !== 0) { this.busy = (r.stderr || "git worktree add failed").trim(); cx.notify(); return; }
      const extra = this.mode === "issue" ? "" : this.brief.value().trim();
      const task = { skill: "start", args: issue ? `#${issue.number}` : `${title}${extra ? `\n\n${extra}` : ""}${this.alsoIssue ? "\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls." : ""}` };
      const hadSpace = !!this.spaceAt(path, this.on); // only a fresh space.new focuses the new space; an existing one goes through tab.new, whose focus is undocumented
      await this.openAgent(path, task, { agent });
      if (!hadSpace) run("pane.split", { direction: "right", mod: "forge", props: { view: "track", track: path, root: this.root, on: this.on } }); // run() returns no ids: this splits the focused pane, which openAgent's space.new/tab.new just made
      this.dismiss();
    } catch (e) { this.busy = String(e?.message ?? e); cx.notify(); }
  }
  async hasBranch(b) { return (await this.git(["show-ref", "--verify", "--quiet", `refs/heads/${b}`])).ok; }
  async onOrigin(b) { // exit 2 = no such branch; anything else non-zero (network, auth) must not pass for "absent"
    const r = await exec("git", [...GIT, "ls-remote", "--exit-code", "--heads", "origin", `refs/heads/${b}`], { cwd: this.root, on: this.on });
    if (r.code === 2) return false;
    if (r.code !== 0) throw new Error(`can't check origin for ${b}: ${(r.stderr || "git ls-remote failed").trim()}`);
    return true;
  }
  // A draft's start: together runs what the row's button ran before; handed off starts from the draft's plan, else its design.
  async startDraft(cx, picked) {
    const d = this.draft, agent = picked ?? this.startAgent(), way = this.wayNow(agent);
    if (way.refused) { this.busy = "That agent cannot take a hand-off yet. Pick another, or choose Work on it together."; cx.notify(); return; }
    try {
      if (way.key === "together") { this.busy = "Opening the agent…"; cx.notify(); await this.draftStart(d, this.root, this.on).go(cx, agent); this.dismiss(); return; }
      this.busy = "Reading the draft…"; cx.notify();
      const branch = draftBranch(d.plan ? await readTextFile(`${this.root}/${d.plan}`, { on: this.on }) : null, d.slug);
      if (await this.hasBranch(branch) || await this.onOrigin(branch)) { this.busy = `The branch ${branch} already exists. Name another in the plan's header.`; cx.notify(); return; } // the engine's worktree code would reuse its work or refuse after making a card
      await this.handOff(cx, { from: d.plan ? "plan" : "design", file: d.plan ?? d.design, branch, title: humanize(d.slug), agent, draft: d });
    } catch (e) { this.busy = String(e?.message ?? e); cx.notify(); }
  }
  dismiss() { if (props().overlay) closeOverlay(props().overlay); } // only the overlay closes; the tab-mounted view (scriptable check) never runs tab.close. NOT named close(): close(cx) is Herdr's lifecycle hook, called when this tab or pane goes
  renderStart(cx) {
    const t = theme(), taken = takenIssues(this.live()), q = this.search.value().trim().toLowerCase();
    const issues = this.data.issues.filter((i) => !q || `#${i.number} ${i.title}`.toLowerCase().includes(q));
    const sel = this.data.issues.find((i) => i.number === this.sel) ?? null;
    const tab = (k, l) => div().id(`m-${k}`).px(12).py(8).text_size(13).cursor_pointer().border_b(2).border_color(this.mode === k ? t.accent : NONE).text_color(this.mode === k ? t.foreground : t.muted).when(this.mode === k, (e) => e.font_semibold()).child(l).on_click((_e, cx) => { this.mode = k; cx.notify(); });
    const row = (i) => {
      const tk = taken.get(i.number), on = i.number === this.sel;
      return v_flex().id(`is-${i.number}`).px(10).py(7).rounded(6).gap(2).cursor_pointer().bg(on ? t.selection : NONE).when(tk, (e) => e.opacity(0.5)).hover((e) => e.bg(on ? t.selection : t.hover))
        .on_click((_e, cx) => { if (!tk) { this.sel = i.number; cx.notify(); } })
        .child(h_flex().items_center().gap(8)
          .child(div().w(12).h(12).rounded(6).border(1.5).border_color(on ? t.accent : t.idle).bg(on ? t.accent : NONE))
          .child(MONO(div()).text_size(11).text_color(t.muted).child(`#${i.number}`))
          .child(div().flex_1().min_w(0).truncate().font_medium().child(i.title))
          .when(kind(i), (e) => e.child(div().px(6).rounded(9).text_size(10.5).bg(alpha(t.ansi5, "22")).text_color(t.ansi5).child(kind(i))))
          .child(div().px(6).rounded(9).text_size(10.5).bg(isParked(i) ? alpha(t.accent, "22") : t.border).text_color(isParked(i) ? t.ansi12 : t.muted).child(isParked(i) ? "agent" : i.author?.login ?? ""))
          .child(MONO(div()).w(28).text_size(11).text_color(t.muted).child(since(i.createdAt))))
        .when(tk, (e) => e.child(div().pl(26).text_size(11).text_color(t.muted).child(`already in track "${tk}" — open it instead`)));
    };
    const picking = !this.root && (this.finding || this.pickRepos?.length > 0); // no repo focused: choose one first
    const pick = (r, i) => h_flex().id(`rp-${i}`).px(10).py(7).rounded(6).gap(8).items_center().cursor_pointer().hover((e) => e.bg(t.hover))
      .on_click((_e, cx) => { this.root = r.root; this.on = r.on; this.here = null; this.error = null; this.busy = null; this.resetData(); this.seed(); this.refresh(cx); })
      .child(div().font_medium().child(r.root.split("/").pop()))
      .when(r.on, (e) => e.child(div().text_size(11).text_color(t.muted).child(r.on)));
    const k = tokens(), now = this.wayNow(), fr = this.fromNow(), handed = now.key === "handed-off", gap = handed && !this.draft ? this.handOffInput().gap : null;
    const fields = { design: this.designDoc, plan: this.planDoc, job: this.verify };
    const muted = (text) => div().text_size(TEXT.sm).text_color(k.mutedFg).child(text);
    const way = ([key, label, hint]) => Radio(`way-${key}`, { label, w: 140, checked: now.key === key, onClick: (_e, cx) => { this.wayPick = key; if (!this.launching) this.busy = null; cx.notify(); } }).child(muted(hint).flex_1().min_w(0));
    const from = (c) => { const el = Radio(`from-${c.key}`, { label: c.label, w: 220, checked: fr.from === c.key, onClick: (_e, cx) => { this.from = c.key; this.wayPick = "handed-off"; if (!this.launching) this.busy = null; cx.notify(); } }); return fields[c.key] ? el.child(Field(fields[c.key])) : el; };
    const question = !now.offer ? null : v_flex().px(16).py(10).gap(6).flex_none().border_t(1).border_color(t.border)
      .child(div().font_medium().child(HAND_OVER))
      .children(WAYS.map(way))
      .child(this.draft ? muted(`What it starts from: ${this.draft.plan ? `the plan ${this.draft.plan}` : `the approved design ${this.draft.design}`}`).pl(20)
        : v_flex().pl(20).gap(4).child(muted("What it starts from")).children(fr.list.map(from)).when(gap, (e) => e.child(muted(gap))));
    const footer = picking ? "Pick a repo to start work in" : this.draft && !handed ? "Opens an agent tab with the draft" : handed ? "Handed off: it gets its own copy of the code and works by itself." : this.mode === "issue"
      ? (sel ? `Worktree ${branchFor(sel)}${/Branch: `/.test(sel.body ?? "") ? " (resumes the shelved branch)" : ""} · agent tab opens there with #${sel.number}` : "Pick an issue")
      : "Worktree from your one-liner · agent tab opens there with your brief";
    return v_flex().id("root").size_full().bg(t.surface).text_size(13).text_color(t.foreground).rounded(10).on_size_change(this.onSize)
      .child(this.header(t, "Start work", [this.button(t, "close", "✕", () => this.dismiss())], this.root ? undefined : picking ? "pick a repo" : ""))
      .when(picking, (el) => el.child(v_flex().flex_1().overflow_y_scroll().px(8).py(8).gap(2)
        .child(div().px(8).pb(4).text_size(12).text_color(t.muted).child("Start work in…"))
        .children(this.pickRepos ? this.pickRepos.map(pick) : [this.empty(t, "finding repos…")])))
      .when(!picking && !this.draft, (el) => el.child(h_flex().px(16).border_b(1).border_color(t.border).child(tab("issue", "From an issue")).child(tab("scratch", "From scratch"))))
      .when(!picking && !this.draft && this.mode === "issue", (el) => el
        .child(h_flex().px(16).py(10).gap(8).items_center()
          .child(div().flex_1().h(28).px(8).flex().items_center().rounded(6).border(1).border_color(t.input).bg(t.canvas).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).child(Input.new(this.search).h_full().w_full().text_size(12)))
          .child(div().text_size(12).text_color(t.muted).child(`${this.data.issues.length} open · ${[...taken.keys()].filter((n) => this.data.issues.some((i) => i.number === n)).length} already in a track`)))
        .child(v_flex().flex_1().overflow_y_scroll().px(8).gap(2).children(issues.length ? issues.map(row) : [this.empty(t, "no open issues")]))
        .when(sel, (e) => e.child(v_flex().px(16).py(12).gap(8).border_t(1).border_color(t.border).bg(t.canvas)
          .child(h_flex().items_baseline().gap(8)
            .child(MONO(div()).text_size(11).text_color(t.muted).child(`#${sel.number}`))
            .child(div().font_semibold().flex_1().min_w(0).truncate().child(sel.title))
            .child(this.link(t, "gh", "View on GitHub", sel.url)))
          .child(div().text_size(12.5).text_color(t.muted).max_h(60).overflow_hidden().child((sel.body ?? "").split("\n").filter(Boolean).slice(0, 3).join(" ")))
          .child(div().text_size(12).text_color(t.muted).child(handed ? "Handed off, it starts from the design or plan below. The issue's text is not sent." : "The agent reads the issue and picks how to begin: a bug starts with debug, a feature with brainstorm; a design or plan already on a branch is resumed. Nothing to choose here.")))))
      .when(!picking && !this.draft && this.mode === "scratch", (el) => el.child(v_flex().flex_1().px(16).py(16).gap(14)
        .child(div().text_size(12).text_color(t.muted).child("What is it? One line — this becomes the slug"))
        .child(div().h(32).px(10).flex().items_center().rounded(6).border(1).border_color(t.input).bg(t.canvas).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).child(Input.new(this.title).h_full().w_full().text_size(13)))
        .child(div().text_size(12).text_color(t.muted).child("Anything the agent should know (optional)"))
        .child(div().flex_1().min_h(120).p(8).rounded(6).border(1).border_color(t.input).bg(t.canvas).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).child(Textarea.new(this.brief).w_full().h_full().text_size(12.5)))
        .when(!handed, (e) => e.child(h_flex().id("also").gap(8).items_center().cursor_pointer().on_click((_e, cx) => { this.alsoIssue = !this.alsoIssue; cx.notify(); })
          .child(div().w(14).h(14).rounded(3).border(1).border_color(t.input).bg(this.alsoIssue ? t.accent : NONE))
          .child(div().text_size(12.5).child("Also open an issue so it shows in the backlog if this stalls"))))))
      .when(this.draft, (el) => el.child(div().flex_1().px(16).py(16).text_color(t.muted).child(`Draft · ${humanize(this.draft.slug)} · ${this.draft.plan ?? this.draft.design}`)))
      .when(!picking && question, (el) => el.child(question))
      .child(h_flex().px(16).py(12).gap(8).items_center().border_t(1).border_color(t.border)
        .child(div().id("msg").flex_1().min_w(0).truncate().tooltip(this.busy ?? footer).text_size(12).text_color(this.busy && !this.busy.endsWith("…") ? t.blocked : t.muted).child(this.busy ?? footer)) // shrinks and truncates (full text on hover), so a long issue line never pushes Start and its agent ▾ out of the dialog
        .child(this.button(t, "cancel", "Cancel", () => this.dismiss()))
        .when(!picking, (e) => e.child(this.button(t, "go", this.mode === "issue" ? (sel ? `Start from #${sel.number}` : "Start") : "Start", (cx) => { if (!this.launching && !this.busy?.endsWith("…")) cx.spawn((cx) => this.start(cx)); }, true))
          .children(this.agentMenu("m-go", { on: this.on, track: null }, (cx, a) => { if (!this.launching && !this.busy?.endsWith("…")) cx.spawn((cx) => this.start(cx, a)); }))));
  }

  // Which view this copy is. mod.open:forge (the ⌘⇧N key) opens the overlay with props {overlay} only — verified live 2026-11-06.
  // A docked layout block from before this change gets no props at all: "moved".
  // Herdr's lifecycle hook (AGENTS.md "Cleanup"): this Home tab is going, so it no longer keeps the badge true. Another open Home copy sets it again on its next refresh (syncBadge).
  async close() { if (this.route() === "home") setBadge(null); }

  route() {
    const p = props() ?? {};
    if (p.view === "start" || (p.overlay && !p.view)) return "start";
    if (p.view === "track" || p.track) return "track";
    if (p.view === "home") return "home";
    if (p.view === "backlog") return "backlog";
    return "moved";
  }
  render(cx) {
    this.drawn = new Set(); // the agent menus this render draws (agentMenu)
    const el = (() => { switch (this.route()) {
      case "start": return this.renderStart(cx);
      case "track": return this.renderDetail(cx);
      case "backlog": return this.renderBacklog(cx);
      case "home": return this.renderHome(cx);
      default: return this.renderMoved();
    } })();
    if (this.menu && !this.drawn.has(this.menu)) this.menu = null; // its row left (dispatched, merged into folded Done) or lost its ▾: an open menu nobody draws would keep Home's keys off (homeKey) and pop open again if the row returns
    return el;
  }
  renderMoved() {
    const t = theme();
    return v_flex().id("root").size_full().bg(t.surface).p(12).gap(6)
      .child(div().child("Forge moved out of the dock."))
      .child(div().text_color(t.muted).child("Run scripts/install-herdr-mod.sh: it adds keys for Home, Start work and the track pane, and prints the command to hide this block."));
  }
}

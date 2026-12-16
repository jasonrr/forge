// forge: the dev-loop's work, one track per worktree of the shown repo. Views in one mod, chosen by route() from props():
// Home {view:"home"}; track pane {view:"track"} or {track}; backlog {view:"backlog"}; Start ({view:"start"} or the mod.open overlay); and the "moved" notice for an old docked block. Stored state: only the shared gh cache, each machine's agent list, each machine's last run-start status and a run start whose dialog was closed, and the agent starts that still run or ended less than a minute ago (TAPS) (shared()); everything else is derived
// from git worktrees, the docs on each branch, gh PRs/issues and the multiplexer's agents.
import { View, div } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle, TextView, InputState, Input, TextareaState, Textarea, EditorState, Editor, Popover } from "gpui-base";
import { spaces, panes, agents, focused, exec, readTextFile, writeTextFile, watchFolder, theme, settings, run, props, home, appHome, knownAgents, openOverlay, closeOverlay, setShared, shared, setBadge, terminals } from "herdr";
import { mkdir, readdir, readFile } from "fs/promises"; // allowed: writes under ~/.config/herdr-app, reads under home (AGENTS.md "Other built-ins")
import { askKey, chip, lead, kind, planTasks, tracks, trackState, tabStep, EMPTY, agentsOn, takenIssues, isAgentIssue, branchFor, pausedBranch, trackFor, labelTrack, repoFor, spaceFor, labelNames, withLabels, labelCounts, pickAgent, rowAction, kindFor, canStartRun, MODE_Q, MODES, WHERE, WAYS, startWay, REFUSED, modeFor, sandboxedLine, humanize, pausable, draftStep, backlogCells, BACKLOG_FILTERS, backlogPass, toastOf, rowCard, HOME_GROUPS, RETRY, OPEN_AGENT, openMarks } from "./model.js";
import { createLoader, localFolders, GH_TTL, DAY, emptyData, CLAUDE } from "./load.js";
import { RAIL, TOAST_MS } from "./design.js";
import { RADIUS, TEXT, tokens, Tone, Segments, toneColor, Icon, Spinner, Button, Skeleton, SectionHeader, KeyHints, Mono, Field, Radio, Toast } from "./ui.js";

const TAPS = "forge.taps", TAP_MS = 60000, START_MS = 300000; // shared(): what starts an agent (startOnce's key) -> until when a tap on the same thing starts nothing: TAP_MS after the start, and at most START_MS while it runs
const BACKLOG = [980, 720]; // the Backlog window, px wide and high
const OVERLAY = 720; // the Start dialog, px square; mod.json "overlay" (the mod.open path) must say the same — JSON, so it cannot import this
const MONO = (el) => el.font_family(settings().font_family); // the terminal's mono font (AGENTS.md: settings().font_family)
const ago = (sec) => { const d = Math.max(0, Date.now() / 1000 - sec); return d < 3600 ? `${Math.floor(d / 60)}m` : d < 86400 ? `${Math.floor(d / 3600)}h` : `${Math.floor(d / 86400)}d`; };
const since = (iso) => ago(Date.parse(iso) / 1000);
// theme() colors are "#rrggbb" or "#rrggbbaa" (border is #ffffff18); add alpha only to the 6-digit ones.
const NONE = "#00000000"; // gpui takes only #rgb/#rrggbb/#rrggbbaa literals — never "transparent"
const alpha = (c, aa) => (/^#[0-9a-f]{6}$/i.test(c) ? c + aa : c);
// A request's note field: the placeholder of each kind, and the kind a request takes (null: no field, its answer is in its buttons).
const CAPTIONS = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back", cleanup: "Cleanup" };
const NOTES = { permission: "reason, if you deny", question: "or type an answer", change: "or type what to change: it is sent back" };
const noteKind = (q) => (q.kind === "cleanup" || (q.kind !== "permission" && q.questions.length !== 1) ? null : NOTES[q.kind] ? q.kind : "change"); // a cleanup request takes a choice only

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
  const src = pane?.terminal ? pane : sibling ?? inSpace ?? null; // the pane the folder came from
  const ags = agents(), near = ags.find((a) => src && a.pane === src.pane) ?? ags.find((a) => f?.tab && a.tab === f.tab) ?? ags.find((a) => a.space === space.id);
  return { cwd: term || sibling?.cwd || inSpace?.cwd || f?.cwd || space.folder, machine: space.machine ?? null, agent: near?.address ?? null };
}

// One machine's agents as the track model joins them (by cwd); key: the Herdr program each runs, for model.js pickAgent.
const agentRows = (on, labels = {}) => { const ps = panes(); return agentsOn(agents(), spaces(), on).map((a) => ({ address: a.address, status: a.status, key: a.program?.key ?? null, cwd: ps.find((p) => p.pane === a.pane)?.cwd ?? null, track: labels[a.address] ?? null })); };

// The picks that are still choices of the request (#573): a choice that left the request has no button, so the person could not unpick it.
const keptPicks = (picks = [], choices = []) => picks.map((p, i) => (Array.isArray(p) ? p.filter((v) => (choices[i] ?? []).includes(v)) : (choices[i] ?? []).includes(p) ? p : undefined));
// The call object load.js takes (load.js never keeps a cx: Herdr forbids it).
const callOf = (cx) => ({ changed: () => cx.notify(), spawn: (fn) => { cx.spawn((cx) => fn(callOf(cx))); }, cx });
const OPEN_LOOK = 1000; // ms between Home's looks for a new forge.open mark: terminals() is in memory, so a look runs no program
// Each step kind of a row (model.js rowAction, STEP_KINDS) as native Home's tap. What only shows a Herdr window is here: a focus, the run's tab, the Start
// dialog, the agent picker, Herdr's own Remove dialog. v: the view. s: the step. it: the row's item. tab: the run's tab (runTab), or null.
// find: gives the row as Home's data has it now, for a step that starts an agent (the loader core's checks). row-action.test.js fails when a kind has no entry.
const STEP_TAPS = {
  issue: (v, s) => ({ label: s.label, go: () => v.openStart(s.issue, s.root, s.on) }),
  design: (v, s, it, tab, find) => v.agentStep(s, it, find),
  draft: (v, s, it) => v.draftAct(it, it.root, it.on),
  tab: (v, s, it, tab) => tab, // a run row starts no step: that would be a second agent in the engine's worktree
  focus: (v, s) => ({ label: s.label, go: () => run("agent.focus", { terminal: s.address }) }),
  remove: (v, s, it, tab, find) => v.agentStep(s, it, find),
  agent: (v, s, it, tab, find) => v.agentStep(s, it, find),
};
// The Herdr adapter: everything load.js needs from the multiplexer. view: the mod copy (for spaceAt).
const herdrAdapter = (view) => ({
  exec,
  cache: { get: shared, set: setShared },
  home,
  readText: (path, on = null) => readTextFile(path, { on }),
  writeText: (path, text, expected) => writeTextFile(path, text, expected), // Herdr's own compare-and-write: rejects when the file is not `expected`
  scratch: async () => { const dir = `${appHome()}/data/forge-merge`; await mkdir(dir, { recursive: true }); return dir; },
  folders: async () => {
    const groups = [], ps = panes(), ss = spaces(); // a space's folder is often the home folder; where its terminals sit names the repo
    for (const s of ss) { const tabs = new Set((s.tabs ?? []).map((tb) => tb.id)); for (const f of new Set([s.folder, ...ps.filter((p) => tabs.has(p.tab)).map((p) => p.cwd)])) if (f) groups.push({ on: s.machine || null, paths: [f] }); }
    groups.push(...await localFolders({ readText: (p) => readTextFile(p), readdir }, home(), `${appHome()}/forge-repos`));
    return { groups, machines: ss.map((s) => s.machine ?? null), ready: ss.length > 0 };
  },
  agents: (on) => agentRows(on, view.trackLabels),
  agentKinds: (on, call) => (call?.cx ? Promise.race([knownAgents({ on }), call.cx.sleep(30000).then(() => null)]) : knownAgents({ on })),
  openAgent: ({ folder, on, argv, task }) => { const space = view.spaceAt(folder, on); if (space) run("tab.new", { space: space.id, argv, task }); else run("space.new", { folder, machine: on ?? "", argv, task }); },
});

export default class Forge extends View {
  init(_p, cx) {
    this.core = createLoader(herdrAdapter(this));
    this.trackLabels = {}; // terminal address -> its forge.track label, local terminals only (loadTrackLabels)
    this.root = props()?.root ?? null; this.on = props()?.on ?? null; this.issuesAt = 0; this.refreshing = false; this.base = "origin/main";
    this.data = emptyData(); this.seq = 0; this.watchGen = 0; this.watched = "";
    this.w = 0; this.onSize = (size, cx) => { if (Math.abs((this.w ?? 0) - size.width) >= 1) { this.w = size.width; cx.notify(); } }; // container width: the views branch on narrow()
    this.filter = "all"; this.labels = []; this.shown = 50; this.error = null; this.menu = null; // each view is its own copy of the mod, so these never collide; menu: the launch menu open in this copy (an agentMenu id), one at a time
    this.search = InputState.new({ placeholder: "Search" });
    this.search.on("change", (_e, cx) => cx.notify());
    const r = this.route();
    if (r === "moved") return; // an old docked copy: no git or gh work
    if (r === "home") { // Home spans every repo: no this.root, no this.here
      this.initAsk(); this.cur = null; this.order = []; this.doneOpen = false; this.scroll = ScrollHandle.new(); // Home's selection (a row key), the rows in screen order, the Done fold, the list's scroll
      this.keys = cx.focus_handle(); this.reveal = false;
      cx.spawn(async (cx) => { await cx.sleep(100); if (focused()?.terminal) return; try { this.keys.focus(); } catch {} }); // Home takes the keyboard once its first render has attached the handle (track_focus), unless a terminal has it (a Home restored in a background tab must not take the keys from the terminal in front); otherwise the first click does (root on_mouse_down)
      this.core.seedHome();
      this.refreshHome(cx);
      cx.timer.every(GH_TTL, (cx) => { if (!this.core.refreshing) this.refreshHome(cx); });
      this.openSeen = new Map(); // terminal address -> its last forge.open value (model.js openMarks)
      cx.timer.every(OPEN_LOOK, () => this.followOpen()); // a timer and no render: a Home tab that is not the shown one does not render, and its timer still runs (checked in Herdr 2026-12-16)
      return;
    }
    if (!props()?.root) {
      this.here = location();
      const k = repoFor(this.core.knownRepos(), this.here.cwd, this.here.machine); // a guess from the last snapshot; refresh() asks git and corrects it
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
  git(args, cwd = this.root, on = this.on) { return this.core.git(args, cwd, on); }
  gh(args, cwd = this.root, on = this.on) { return this.core.gh(args, cwd, on); }
  seed() { const s = this.root ? this.core.snap(this.root, this.on) : null; if (s) { this.data = s.data; this.base = s.base; } }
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
            if (!this.root && this.route() === "start") this.focusSearch(cx); // no guess at open: the repo is known only now
            this.root = r0; this.resetData(); this.seed();
            if (this.route() === "start") { this.bwFor = null; this.buildWith = null; this.fileMode = null; } // the Start dialog's per-repo state belongs to the old repo
          } // another repo's PRs, issues and url must never show; its own last snapshot may
        }
        const root = this.root, on = this.on; // captured: after the first await below, never read this.root / this.on again (only refresh() writes these and each refresh bumps seq)
        const wantIssues = this.needIssues() && Date.now() - this.issuesAt >= GH_TTL - 1000; // only where the list is shown
        const [r, got] = await Promise.all([this.core.loadRepo(root, on, this.data), wantIssues ? this.core.loadIssues(root, on) : null]); // side by side: the list never waits on git
        if (seq !== this.seq || root !== this.root || on !== this.on) return;
        if (got) { this.data = { ...this.data, issues: got }; this.issuesAt = Date.now(); } // kept even when git failed below
        if (!r.ok) { this.error = r.error; cx.notify(); return; } // never replace tracks with an empty list
        this.watch([`${root}/docs`, ...r.worktrees.filter((w) => !w.main).map((w) => `${w.path}/docs`)], cx, on);
        const issues = this.data.issues;
        const me = (await this.core.cachedGh(`me:${on ?? ""}`, ["api", "user"], root, on, DAY, (u) => u.login)) ?? this.data.me; // a failed lookup keeps a known login
        if (seq !== this.seq) return;
        this.base = r.base;
        this.data = { worktrees: r.worktrees, docs: r.docs, prs: r.prs ?? this.data.prs, issues, ages: r.ages, ahead: r.ahead, me, repoUrl: r.repoUrl, nwo: r.nwo, drafts: r.drafts };
        this.error = !r.prs ? "gh unavailable — PRs may be stale" : wantIssues && !got ? "gh unavailable — issues may be stale" : null;
        this.fetched = Date.now();
        this.core.saveRepo(root, on, this.data, r.base);
        if (this.route() === "track") { // the detail pane's first load: track() is null until this data exists; remote: re-read every tick (no folder watch)
          this.loadDoc(cx, !!this.on); if (this.tab === "issues") this.fetchIssues(cx);
          const pn = this.tab === "pr" ? this.track()?.pr?.number : null; if (pn) this.fetchPrBody(cx, pn); // the shown PR body follows the gh cache (60 s): a failed load retries here, not only on a tab re-click (#35)
        }
        cx.notify();
        await this.core.loadAgentKinds(on, callOf(cx)); // after the data is drawn, and after gh, never beside it: one exec at a time on a remote
        await this.core.loadMuster(on, callOf(cx));
        await this.loadTrackLabels(on); cx.notify(); // after muster: a slow hc must not hold back requests
        if (this.route() === "start") await this.loadBuildWith(root, on, cx);
        cx.notify();
      } finally { if (seq === this.seq) this.refreshing = false; } // a superseded refresh must not clear the newer one's flag
    });
  }
  refreshHome(cx) {
    cx.spawn(async (cx) => {
      const running = this.core.refreshing; // a call while a refresh runs only asks for the backlog (the core returns null): no badge, no redraw, no re-run, as before
      let r = null;
      try { r = await this.core.refreshHome(callOf(cx), () => this.hereRepo()); }
      finally { if (!running) { this.syncBadge(null, true); cx.notify(); if (this.core.force) this.refreshHome(cx); } } // on every exit, a throw too: a Refresh pressed during this run is honoured now, not at the next tick (the button is a spinner until then)
      await this.loadTrackLabels(null); cx.notify();
      if (r && spaces().length && !r.unreachable.size) this.prune(r.repos); // only on a full picture: a loading layout or an unreachable machine hides repos that are still there
    });
  }
  // The repo Home is shown in: the one behind the space it was opened in (it is the active space whenever Home is on screen).
  // A space with terminals in several repos: the repo most of them sit in (ties: the first), so one `cd` elsewhere does not flip the backlog.
  hereRepo() {
    const known = this.core.repos.map((r) => ({ root: r.root, on: r.on, worktrees: r.data.worktrees })), { cwd, machine } = location(), sp = spaces().find((s) => s.active);
    const tabs = new Set((sp?.tabs ?? []).map((tb) => tb.id)), tally = new Map();
    for (const p of panes()) if (tabs.has(p.tab) && p.cwd) { const r = repoFor(known, p.cwd, machine); if (r) tally.set(r, (tally.get(r) ?? 0) + 1); }
    const auto = [...tally].sort((a, b) => b[1] - a[1])[0]?.[0] ?? repoFor(known, cwd, machine), p = this.herePick;
    this.autoKey = auto ? `${auto.on ?? ""}:${auto.root}` : "";
    // A repository picked in the backlog line (repoMenu) wins until the active space's own repository changes: Home then follows the space again.
    if (p && p.auto === this.autoKey) { const hit = known.find((r) => r.root === p.root && (r.on ?? null) === p.on); if (hit) return hit; }
    else if (p) this.herePick = null;
    return auto;
  }
  // The repository name in Home's backlog line, as a menu of every repository Home knows: picking one shows its backlog (the same control as web Home, home/page.js laneHtml).
  repoMenu(here) {
    const id = "h-repo", k = tokens(), label = (r) => { const n = r.root.split("/").pop(); return r.on ? `${n} @ ${r.on}` : n; };
    this.drawn.add(id); // render() closes an open menu that no longer draws
    const item = (r, i) => h_flex().id(`${id}-i-${i}`).px(8).py(5).gap(8).items_center().rounded(RADIUS.sm).cursor_pointer().hover((s) => s.bg(k.accent))
      .child(div().w(12).text_color(k.mutedFg).child(r.root === here.root && (r.on ?? null) === (here.on ?? null) ? "✓" : ""))
      .child(div().whitespace_nowrap().child(label(r)))
      .on_click((_e, cx) => { cx.stop_propagation(); this.menu = null; this.herePick = { root: r.root, on: r.on ?? null, auto: this.autoKey }; this.keys?.focus(); cx.notify(); this.refreshHome(cx); }); // refreshHome: the picked repository's issues load now
    const menu = v_flex().p(4).min_w(160).rounded(RADIUS.md).border_1().border_color(k.border).bg(k.popover).text_size(TEXT.sm).text_color(k.foreground).children(this.core.repos.map(item));
    return div().id(`${id}-w`).flex_none()
      .child(Popover.new(id).anchor("top_left").open(this.menu === id).on_open_change((open, cx) => { this.menu = open ? id : this.menu === id ? null : this.menu; if (!open) this.keys?.focus(); cx.notify(); }) // the same open and close rules as agentMenu
        .trigger(Button(`${id}-t`, { label: label(here), iconRight: "chevron-down", size: "sm", variant: "ghost", tooltip: "Show another repository's backlog" }))
        .content(menu));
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
  // Web Home's "Open agent" reaches this window through the forge.open label (home/herdr-app.js focus): show the agent of the newest tap and bring Herdr in front of the browser.
  // Only Home looks, so one tap is one agent.focus in a window. open -b is macOS's; where it cannot run, the agent is still shown.
  followOpen() {
    try { // a timer's callback: a throw from Herdr (a terminal that closed, a restart) loses this look only, never the next one
      const r = openMarks(this.openSeen, terminals()); this.openSeen = r.seen;
      const address = r.go.at(-1);
      if (!address) return;
      run("agent.focus", { terminal: address });
      exec("open", ["-b", "dev.herdr.app"]).catch(() => {});
    } catch {}
  }
  // Live: agents() and panes() change on their own and re-render this view; join them to tracks by cwd, on this view's machine only.
  // forge.track: the worktree a session moved into while Herdr still reports its first folder (multiplexers/herdr-app.md, Track).
  // ponytail: local terminals only, one hc get per agent, in turn; a remote session's label is not read (web Home is one machine too). If it gets slow, ask hc for a listing with labels.
  async loadTrackLabels(on) {
    if (on || this.labelsBusy) return; // one pass at a time: refresh() and refreshHome() both call this
    this.labelsBusy = true;
    try {
      const next = {};
      for (const a of agentsOn(agents(), spaces(), null)) {
        try { const r = await exec("hc", ["get", a.address, "--json"], { timeout: 10000 }); next[a.address] = r.code === 0 ? JSON.parse(r.stdout).labels?.["forge.track"] ?? null : this.trackLabels[a.address] ?? null; }
        catch { next[a.address] = this.trackLabels[a.address] ?? null; } // hc could not run, or bad JSON: keep the last answer
      }
      this.trackLabels = next;
    } finally { this.labelsBusy = false; }
  }
  live() {
    const mu = this.core.musterOf(this.on);
    return tracks({ ...this.data, agents: agentRows(this.on, this.trackLabels), runs: mu?.runs, requests: mu?.requests, root: this.root, nwo: this.data.nwo });
  }
  // Start passes props.track. A key-opened pane (props {view:"track"}) resolves once from where the person was (this.here) and keeps that for its life (this.pinned).
  // Nothing is stored: localStorage is shared by every copy opened with the same props (one store file per mod + props, seen live 2026-11-20), so a stored pin
  // sent every key-opened pane to the first pane's track, and to "No repo" once that worktree was removed. ponytail: after an app restart the pane resolves again from where focus is.
  trackPath() {
    if (props()?.track) return props().track;
    if (this.pinned) return this.pinned;
    this.pinned = trackFor(this.data.worktrees, this.here?.cwd) ?? labelTrack(this.data.worktrees, this.trackLabels[this.here?.agent]) ?? null;
    return this.pinned;
  }
  track() { const p = this.trackPath(); return p ? this.live().find((t) => t.path === p) ?? null : null; } // tracks() also holds PR-only Done items with path null: never match those
  fetchPrBody(cx, n) { cx.spawn(async (cx) => { const r = await this.core.cachedGh(`prbody:${this.on ?? ""}:${this.root}:${n}`, ["pr", "view", String(n), "--json", "body"], this.root, this.on); this.prBody = r ? { n, body: r.body } : { n, body: null, failed: true }; cx.notify(); }); }
  async fetchIssues(cx) {
    const tr = this.track(); if (!tr) return;
    for (const n of tr.issues) { // sequential: remote exec rule
      const i = await this.core.cachedGh(`issue:${this.on ?? ""}:${this.root}:${n}`, ["issue", "view", String(n), "--json", "number,title,url,state"], this.root, this.on);
      this.issueInfo[n] = i === null ? { failed: true } : i.url?.includes("/issues/") ? i : { pr: true }; // gh issue view resolves PR numbers too
    }
    cx.notify();
  }
  narrow(px) { return this.w > 0 && this.w < px; } // false until the first layout reports a width
  repoName() { return (this.root ?? "").split("/").pop(); }
  repoUrl() { return this.data.repoUrl ?? "https://github.com"; }

  // --- actions: every write is an agent's or the person's, never the panel's bookkeeping ---
  // open: the key under which a block is open. ids: the requests that block draws. said: the last printed line (askSaid). typing: whose field has the keyboard (keysBack), or false.
  // spare, dropped: see makeFields.
  initAsk() { this.ask = { open: null, card: null, on: null, ids: [], notes: {}, spare: {}, dropped: [], reply: null, approve: null, picks: {}, busy: new Set(), said: null, confirm: null, asked: null, typing: false }; }
  // Closes the open block. The printed line (said) and the running commands (busy: the ids of requests and of runs) stay: neither belongs to the block.
  closeAsk() {
    this.ask.dropped.push(...Object.values(this.ask.notes), ...Object.values(this.ask.spare).map((f) => f.s));
    Object.assign(this.ask, { open: null, card: null, ids: [], notes: {}, spare: {}, reply: null, approve: null, picks: {}, confirm: null, asked: null, typing: false });
  }
  // Opens or closes the request blocks under `key` (a Home row's key, or "rail" in a track pane).
  toggleAsk(key, reqs, on, cx) {
    const open = this.ask.open === key;
    this.closeAsk(); this.freeFields(); Object.assign(this.ask, { on, said: null });
    if (!open) { Object.assign(this.ask, { open: key, card: reqs[0]?.run_card ?? null }); this.makeFields(reqs); this.holdRequests(reqs); }
    cx.notify();
  }
  // It is not known if Herdr lets a render make or release a field, so only a tap or a key does: makeFields and freeFields run in a handler, never in a render.
  // makeFields gives each of `reqs` its note field and keeps one spare of each kind. A render hands a spare to a request that comes later (holdRequests)
  // and puts the field of a request that left in `dropped`, which the next tap releases.
  makeFields(reqs) {
    const { notes, spare } = this.ask;
    const make = (kind, q = null) => {
      const f = { q, s: InputState.new({ placeholder: NOTES[kind] }) }, { s } = f; // f.q: the request this field answers, null while it is a spare
      s.on("focus", () => { this.ask.typing = f.q.id; }); s.on("blur", () => { if (f.q && this.ask.typing === f.q.id) this.ask.typing = false; });
      s.on("submit", (_e, cx) => { if (f.q.kind !== "permission") cx.spawn((cx) => this.sendAnswer(f.q, this.ask.on, { text: s.value() }, cx)); });
      return f;
    };
    for (const q of reqs) if (noteKind(q) && !notes[q.id]) notes[q.id] = make(noteKind(q), q).s;
    for (const kind of Object.keys(NOTES)) spare[kind] ??= make(kind);
  }
  freeFields() { for (const s of this.ask.dropped.splice(0)) s.release(); }
  // The open block draws `reqs`. Runs in a render too: a request without a note field takes the spare of its kind. With no spare left (two of one kind came since
  // the last tap) its block shows a "Write a note" button, which makes the field (requestBlock).
  holdRequests(reqs) {
    const { notes, spare, dropped } = this.ask, ids = this.ask.ids = reqs.map((q) => q.id);
    for (const id of Object.keys(notes)) if (!ids.includes(id)) { dropped.push(notes[id]); delete notes[id]; if (this.ask.typing === id) this.ask.typing = false; } // it left without a blur (answered elsewhere): give Home's keys back
    for (const q of reqs) { const f = notes[q.id] ? null : spare[noteKind(q)]; if (f) { f.q = q; notes[q.id] = f.s; delete spare[noteKind(q)]; } }
  }
  // Each render, before the block is drawn: the block belongs to the requests the person opened, not to the row. row: the row (or track) it is open
  // under, null when that left. It closes when none of its requests is left, so a later request never opens by itself. A request that comes while
  // one of them is still open joins the block.
  syncAsk(row) {
    if (!this.ask.open) return;
    if (this.ask.approve) { if (!row || row.requests?.length || !row.approve) this.closeAsk(); return; }
    const reqs = row?.requests ?? [];
    if (!row || (this.ask.reply ? reqs.length : !reqs.some((q) => this.ask.ids.includes(q.id)))) this.closeAsk();
    else if (!this.ask.reply) this.holdRequests(reqs);
    else if (!row.reply) this.ask.typing = false; // the Reply button left the row: give Home's keys back
  }
  // Opens or closes the Reply field under `key`: one line typed into the terminal of a Full access run's agent. It shares the block state of toggleAsk.
  toggleReply(key, run, on, cx) {
    const open = this.ask.open === key;
    this.closeAsk(); this.freeFields(); Object.assign(this.ask, { on, said: null });
    if (!open) {
      Object.assign(this.ask, { open: key, card: run.card, reply: run });
      const s = this.ask.notes.reply = InputState.new({ placeholder: "message to the agent" });
      s.on("focus", () => { this.ask.typing = run.card; }); s.on("blur", () => { if (this.ask.typing === run.card) this.ask.typing = false; });
      s.on("submit", (_e, cx) => { cx.spawn((cx) => this.sendReply(run, on, s.value(), cx)); });
    }
    cx.notify();
  }
  // Opens or closes the Allow and Deny block under `key`: one key in the terminal of a Full access run's Codex agent. The field holds the reason of a Deny.
  toggleApprove(key, run, on, cx) {
    const open = this.ask.open === key;
    this.closeAsk(); this.freeFields(); Object.assign(this.ask, { on, said: null });
    if (!open) {
      Object.assign(this.ask, { open: key, card: run.card, approve: run });
      const s = this.ask.notes.approve = InputState.new({ placeholder: NOTES.permission });
      s.on("focus", () => { this.ask.typing = run.card; }); s.on("blur", () => { if (this.ask.typing === run.card) this.ask.typing = false; });
    }
    cx.notify();
  }
  // The field of `id` (a request's id, or a run's card for its Reply field) left the screen, maybe without a blur: Home's keys work again.
  // A slow command must not take the keyboard from another field, or from a terminal, that the person uses now.
  keysBack(id) {
    if (this.ask.typing && this.ask.typing !== id) return;
    this.ask.typing = false;
    if (!focused()?.terminal) this.keys?.focus();
  }
  // Runs one Reply (`muster reply`); its printed line stays with the run (askSaid). The field is emptied after a send that worked.
  async sendReply(run, on, text, cx) {
    const field = this.ask.notes.reply, say = (t, bad) => { this.ask.said = { id: null, card: run.card, text: t, bad }; };
    if (this.ask.busy.has(run.card)) return; // a second tap before the spinner is drawn
    this.ask.busy.add(run.card); cx.notify();
    try {
      const r = await this.core.reply(run.card, text, { on, call: callOf(cx) });
      if (r.refused) say(r.refused, true);
      else { say(r.done.text, r.done.bad); if (!r.done.bad && field && this.ask.notes.reply === field) field.set_value(""); } // another run's Reply field may be open by now
    } catch (e) { say(`The reply could not be sent: ${e?.message ?? e}`, true); }
    finally { this.keysBack(run.card); this.ask.busy.delete(run.card); cx.notify(); } // the busy spinner replaces the focused field without a blur: give the keys back
  }
  // Runs one approval (`muster approve`); input.expect is the id of the command that was drawn. Its printed line stays with the run (askSaid).
  async sendApprove(run, on, input, cx) {
    const say = (t, bad) => { this.ask.said = { id: null, card: run.card, text: t, bad }; };
    if (this.ask.busy.has(run.card)) return; // a second tap before the spinner is drawn
    this.ask.busy.add(run.card); cx.notify();
    try {
      const r = await this.core.approve(run.card, input, { on, call: callOf(cx) });
      if (r.refused) say(r.refused, true); else say(r.done.text, r.done.bad);
    } catch (e) { say(`The approval could not be sent: ${e?.message ?? e}`, true); }
    finally { this.keysBack(run.card); this.ask.busy.delete(run.card); cx.notify(); }
  }
  // The approval under an open row: the command the row drew, Allow, Deny and the reason field, or a spinner while it sends. shown: the row's approve ({ card, text, id }).
  approveBlock(run, shown, on) {
    const k = tokens(), s = this.ask.notes.approve, box = v_flex().gap(6).py(6).pl(32).pr(8).min_w(0).flex_none();
    if (!s) return null;
    box.child(h_flex().gap(6).items_center().text_size(TEXT.xs).text_color(k.mutedFg).child(div().font_medium().child(CAPTIONS.permission))).child(Mono(shown.text));
    if (this.ask.busy.has(run.card)) return box.child(h_flex().gap(6).items_center().text_size(TEXT.sm).text_color(k.mutedFg).child(Spinner({ size: 14, color: k.working })).child("Sending…"));
    const send = (input) => (_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendApprove(run, on, input, cx)); };
    return box.child(h_flex().gap(6).items_center()
      .child(Button("ap-allow", { label: "Allow", size: "sm", onClick: send({ expect: shown.id, allow: true }) }))
      .child(Button("ap-deny", { label: "Deny", size: "sm", variant: "outline", onClick: (e, cx) => send({ expect: shown.id, deny: true, message: s.value() })(e, cx) }))
      .child(Field(s)));
  }
  // The Reply line under an open row: the field and Send, or a spinner while it sends.
  replyBlock(run, on) {
    const k = tokens(), s = this.ask.notes.reply, box = v_flex().gap(6).py(6).pl(32).pr(8).min_w(0).flex_none();
    if (!s) return null;
    if (this.ask.busy.has(run.card)) return box.child(h_flex().gap(6).items_center().text_size(TEXT.sm).text_color(k.mutedFg).child(Spinner({ size: 14, color: k.working })).child("Sending…"));
    return box.child(h_flex().gap(6).items_center().child(Field(s)).child(Button("reply-send", { label: "Send", size: "sm", onClick: (_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendReply(run, on, s.value(), cx)); } })));
  }
  // Runs one answer. What the engine printed is kept with the request's id and its
  // run's card (askSaid): after a success, a failed merge or "already answered or ended" the request itself is gone from the next status.
  // confirmed: the token of the confirm the person said yes to (ask.asked.token), or null for a first tap.
  async sendAnswer(q, on, input, cx, confirmed = null) {
    const say = (text, bad) => { this.ask.said = { id: q.id, card: q.run_card, text, bad }; };
    const unask = () => { if (this.ask.confirm === q.id) { this.ask.confirm = null; this.ask.asked = null; } }; // another request's confirm may be open by now
    if (this.ask.busy.has(q.id)) return; // a second tap before the spinner is drawn
    this.ask.busy.add(q.id); cx.notify();
    try {
      const r = await this.core.answer(q.id, input, { on, call: callOf(cx), confirmed });
      if (r.confirm) { this.ask.confirm = q.id; this.ask.asked = r.confirm; return; } // ask first, or ask again: the request changed since the confirm was drawn
      unask();
      if (r.refused) say(r.refused, true); else say(r.done.text, r.done.bad);
    } catch (e) { unask(); say(`The answer could not be sent: ${e?.message ?? e}`, true); } // never draw an old token again
    finally { this.keysBack(q.id); this.ask.busy.delete(q.id); cx.notify(); } // the focused note field may vanish with the answered request without a blur: give the keys back
  }
  // Archive button: the first tap arms that run (10 s), the second runs `muster archive <card>` and rereads status. A failure shows in Home's warnings.
  archive(run, on, cx) {
    if (!(this.armed?.card === run.card && Date.now() - this.armed.at < 10000)) { this.armed = { card: run.card, at: Date.now() }; cx.notify(); return; } // an arm older than 10 s needs a fresh tap
    this.armed = null; cx.notify();
    return cx.spawn(async (cx) => {
      try { const r = await this.core.archive(run.card, { on, call: callOf(cx) }); if (r.refused || r.done.bad) this.toast(r, cx); }
      catch (e) { this.toast({ refused: `Archive failed: ${e?.message ?? e}` }, cx); }
      cx.notify();
    });
  }
  // Try again button: one tap runs the loader core's retry (muster recover <card>) for a run whose launch failed. No arming: a retry removes nothing.
  // A launch can take minutes, so a second tap on the same run while the first runs starts nothing. The line it gives is a toast, good or bad.
  retry(run, on, cx) {
    this.retrying ??= new Set(); // cards whose Try again runs now: one per run, so a second run's end does not clear the first's guard
    if (this.retrying.has(run.card)) { this.toast({ refused: RETRY.running }, cx); return; }
    this.retrying.add(run.card); cx.notify();
    return cx.spawn(async (cx) => {
      try { this.toast(await this.core.retry(run.card, { on, call: callOf(cx) }), cx); }
      catch (e) { this.toast({ refused: `${RETRY.failed}: ${e?.message ?? e}` }, cx); }
      finally { this.retrying.delete(run.card); }
      cx.notify();
    });
  }
  // The last answer's or Reply's line: in tokens().blocked when `bad`, else muted. null: nothing was sent yet. renderHome draws it at its request
  // (said.id), else under the row of the same run (said.card), until the person opens another block or presses Escape.
  askSaid() { const s = this.ask.said, k = tokens(); return s ? div().pl(32).py(2).text_size(TEXT.sm).text_color(s.bad ? k.blocked : k.mutedFg).child(s.text) : null; }
  // One request as a block under its row: the question or review request, one button per choice, and a note field.
  requestBlock(q, on) {
    const k = tokens(), caption = CAPTIONS[q.kind] ?? q.kind;
    const head = h_flex().gap(6).items_center().text_size(TEXT.xs).text_color(k.mutedFg).child(div().font_medium().child(caption)).when(q.tool, (e) => e.child(Mono(q.tool))).when(q.note, (e) => e.child(div().truncate().child(q.note)));
    const box = v_flex().gap(6).py(6).pl(32).pr(8).min_w(0).flex_none().child(head);
    const send = (input) => (_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendAnswer(q, on, input(), cx)); };
    const note = this.ask.notes[q.id], id = (s) => `rq-${q.id}-${s}`;
    const write = () => Button(id("write"), { label: "Write a note", size: "sm", variant: "ghost", onClick: (_e, cx) => { cx.stop_propagation(); this.makeFields([q]); cx.notify(); } }); // no spare field was left for it (holdRequests)
    if (this.ask.busy.has(q.id)) return box.child(h_flex().gap(6).items_center().text_size(TEXT.sm).text_color(k.mutedFg).child(Spinner({ size: 14, color: k.working })).child("Sending…"));
    if (q.kind === "permission") {
      if (q.card?.command) box.child(Mono(q.card.command));
      if (q.card?.why) box.child(div().text_size(TEXT.sm).child(q.card.why));
      return box.child(h_flex().gap(6).items_center()
        .child(Button(id("allow"), { label: "Allow", size: "sm", onClick: send(() => ({ allow: true })) }))
        .child(Button(id("deny"), { label: "Deny", size: "sm", variant: "outline", onClick: send(() => ({ deny: true, message: note?.value() })) }))
        .when(note, (e) => e.child(Field(note))).when(!note, (e) => e.child(write())));
    }
    const single = q.questions.length === 1 && !q.questions[0].multi;
    q.questions.forEach((x, i) => {
      box.child(div().child(TextView.markdown(id(i), x.text)));
      const picked = (label) => (x.multi ? this.ask.picks[q.id]?.[i]?.includes(label) : this.ask.picks[q.id]?.[i] === label);
      const buttons = h_flex().gap(6).flex_wrap();
      if (single && this.ask.confirm === q.id) return;
      (q.choices[i] ?? []).forEach((label, j) => {
        const hint = x.hints?.[j], rec = q.recommended && q.actions?.[j] === q.recommended;
        buttons.child(Button(id(`${i}-${j}`), { label, size: "sm", disabled: q.unready?.label === label, variant: picked(label) ? "secondary" : rec ? "default" : "outline", tooltip: hint || undefined, onClick: (_e, cx) => {
          cx.stop_propagation();
          if (single) { cx.spawn((cx) => this.sendAnswer(q, on, { picks: [label] }, cx)); return; } // the loader core says when to ask first
          const mine = (this.ask.picks[q.id] ??= []);
          if (x.multi) { const set = (mine[i] ??= []), at = set.indexOf(label); if (at < 0) set.push(label); else set.splice(at, 1); } else mine[i] = label;
          cx.notify();
        } }));
      });
      box.child(buttons);
    });
    if (single && this.ask.confirm === q.id) {
      const a = this.ask.asked;
      box.child(h_flex().gap(6).items_center().flex_wrap().text_size(TEXT.sm)
        .child(div().child(a.text))
        .when(a.again, (e) => e.child(div().child("This request changed. Nothing ran yet.")))
        .child(Button(id("merge"), { label: a.label, size: "sm", variant: "destructive", onClick: (_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendAnswer(q, on, { picks: [a.label] }, cx, a.token)); } }))
        .child(Button(id("cancel"), { label: "Cancel", size: "sm", variant: "ghost", onClick: (_e, cx) => { cx.stop_propagation(); this.ask.confirm = null; this.ask.asked = null; cx.notify(); } })));
    } else if (!single) box.child(Button(id("answer"), { label: "Answer", size: "sm", onClick: send(() => ({ picks: (this.ask.picks[q.id] = keptPicks(this.ask.picks[q.id], q.choices)) })) }));
    if (!note && noteKind(q)) box.child(h_flex().child(write()));
    if (note) box.child(h_flex().gap(6).items_center().child(Field(note)).child(Button(id("note"), { label: "Send note", size: "sm", variant: "ghost", onClick: send(() => ({ text: note.value() })) })));
    return box;
  }
  devLoopScript() { return `${appHome()}/mods/forge/../../../hooks/dev-loop.sh`; } // mods/forge is a link into the forge checkout
  // An agent tab at path. task: prose, sent as is, or { skill, args }, written in the agent's own skill syntax (model.js taskFor).
  // agent: the knownAgents entry the person picked; else the one on track, else Herdr's most-picked installed one (model.js pickAgent), else claude (also when the check fails).
  openAgent(path, task, { agent = null, on = this.on, track = null } = {}) { return this.core.openAgent(path, task, { agent, on, track }); }
  // The open space of a checkout or worktree (model.js spaceFor): by its terminals, not only its folder, so a row or button never opens a second space for a track that has one.
  spaceAt(path, on) { return spaceFor(spaces(), panes(), [...this.data.worktrees, ...this.core.repos.flatMap((r) => r.data.worktrees)].map((w) => w.path), path, on); }
  openGitHub(url) { exec("open", [url]); }
  openHome() { // one Home: select the open one (by the name openHome gives it, on any space) before making another
    const open = spaces().flatMap((s) => s.tabs ?? []).find((tb) => tb.named && tb.name === "Forge");
    if (open) run("tab.select", { id: open.id }); else run("tab.new", { name: "Forge", mod: "forge", props: { view: "home" } });
  }
  // A track's pane as a tab of its own in the shown space. A second tap selects the open one, by the end of its name: the machine and the worktree's path,
  // because a branch name is not one track (two repositories, a detached worktree). Only in the shown space: another machine's tabs can have the same path.
  showTrack(it) {
    const end = ` · ${it.on ? `${it.on}:` : ""}${it.path}`, open = (spaces().find((s) => s.active)?.tabs ?? []).find((tb) => tb.named && tb.name.endsWith(end));
    if (open) run("tab.select", { id: open.id }); else run("tab.new", { name: it.branch + end, mod: "forge", props: { view: "track", track: it.path, root: it.root, on: it.on ?? null } });
  }
  openStart(issue, root = this.root, on = this.on, draft = null) { openOverlay({ mod: "forge", props: { view: "start", root, on, issue, draft }, kind: "dialog", width: OVERLAY, height: OVERLAY }); }
  // A run's tab: its agent when one is on it, else the pane sitting in its worktree, else nothing. Home's rows and a sandboxed run's track pane share it.
  runTab(it, on = it.on) {
    const a = it.agents ? lead(it) : null;
    if (a) return { label: OPEN_AGENT, go: () => run("agent.focus", { terminal: a.address }) };
    if (!it.run.worktree) return null; // no worktree recorded: nothing to look up (spaceAt would throw)
    const tabs = new Set((this.spaceAt(it.run.worktree, on)?.tabs ?? []).map((t) => t.id)), p = panes().find((x) => tabs.has(x.tab) && x.cwd === it.run.worktree);
    return p ? { label: "Open tab", go: () => run("pane.focus", { pane: p.pane }) } : null;
  }
  // Runs one agent start (act(call): a step or Pause of the loader core). Its refusal or failure is a toast.
  // The tap memory (TAPS) is one for every view, and it is written before the first await: a second tap for the same worktree (or the same issue or draft, for
  // a row with none), in Home or in a track pane, starts nothing while the first one runs and for a minute after. The core
  // reads the engine and git first, and a new agent takes time to show on the row. A start that did not happen frees its button: refused, failed, or a removal that Herdr's own dialog took over (opened is null then; a start gives
  // undefined here). ponytail: times only, because run() gives no id of the tab it opened; a wait of one minute even when the agent stopped at once.
  // cx.spawn: a tap's own cx ends with the tap (gpui-kit.d.ts, Context), and act awaits.
  startOnce(it, on, cx, what, act) {
    const key = `${on ?? ""}:${it.path ?? (it.needed ? `${it.root}#${it.needed.issue}` : `${it.root}:${it.slug}`)}`;
    const taps = () => Object.entries(shared(TAPS) ?? {}).filter(([, until]) => until > Date.now() && until - Date.now() <= START_MS); // a mark further ahead: the clock was set back, and it must not hold a button
    const mark = (ms) => setShared(TAPS, Object.fromEntries([...taps().filter(([k]) => k !== key), ...(ms ? [[key, Date.now() + ms]] : [])]));
    if (taps().some(([k]) => k === key)) { this.toast({ refused: "An agent is starting there, or started less than a minute ago. Nothing ran. Look for its tab, or try again in a minute." }, cx); return; }
    mark(START_MS); // longer than every read and check of a start together; a view that was closed in the middle of one leaves a mark that ends by itself
    return cx.spawn(async (cx) => {
      let r;
      try { r = await act(callOf(cx)); }
      catch (e) { r = { refused: `${what} did not start: ${e?.message ?? e}` }; }
      mark(!r.refused && !r.done.bad && r.done.opened !== null ? TAP_MS : 0);
      if (r.refused || r.done.bad) this.toast(r, cx); cx.notify();
    });
  }
  // A step that starts an agent (model.js rowAction: design, remove, agent), as this surface's button. The loader core does it (step in actions.js): it reads
  // the engine, checks that the row still offers this step and that the worktree is on the branch shown here, then starts the agent. find(): { lane, row }
  // as the data has them now. root: the main checkout a removal works from.
  agentStep(s, it, find, { root = it.root, on = it.on ?? null } = {}) {
    const go = (cx, agent = null) => this.startOnce(it, on, cx, "The step", (call) =>
      this.core.step(find, { label: s.label, branch: it.branch ?? "", agent, on, root, script: this.devLoopScript(), call, instead: (now, t) => this.removeDialog(now, t, on) }));
    return s.kind === "remove" ? { label: s.label, go } : { label: s.label, pick: { on, track: s.kind === "agent" ? it : null }, go }; // a removal has no agent picker
  }
  // Herdr's own Remove worktree dialog closes the space it is given (mods/worktree/main.js:2 documents {space, folder?, action}), so it is used only when this
  // track has a space; that dialog can --force, so only for a clean worktree. true: the dialog opened. false: an agent removes the worktree, and never forces.
  // The loader core calls this after its checks.
  async removeDialog(s, t, on) {
    if (s.kind !== "remove") return false;
    const sp = this.spaceAt(t.path, on), st = sp ? await this.git(["status", "--porcelain"], t.path, on) : null;
    if (!(st?.ok && !st.out)) return false;
    openOverlay({ mod: "worktree", props: { action: "remove", space: sp.id, folder: t.path }, kind: "dialog" });
    return true;
  }
  // The row with that key as Home's data has it now, with its lane, or null.
  rowNow(key) { for (const lane of this.core.homeLanes(this.hereRepo()).lanes) { const row = lane.rows.find((r) => r.key === key); if (row) return { lane, row }; } return null; }
  draftStart(d, root, on, mode = null) { // /forge:plan moves the uncommitted draft into a fresh worktree; /forge:start would not see it there. mode: the Start dialog's pick
    const s = draftStep(d, mode);
    return { label: s.label, pick: { on, track: null }, go: (_cx, agent) => this.openAgent(root, s.task, { agent, on }) };
  }
  // A draft's button asks "Where does it work?" (in the Start dialog) only where a run can be started; elsewhere it starts as before.
  draftAct(d, root, on) {
    const ds = this.draftStart(d, root, on), agent = pickAgent(this.core.agentList(on)) ?? CLAUDE;
    if (!canStartRun({ muster: !!this.core.musterOf(on)?.starts, kind: kindFor(agent.key) })) return { ...ds, go: (cx, agent) => this.startOnce({ root, slug: d.slug }, on, cx, "The draft", async () => ({ done: { opened: await ds.go(cx, agent) } })) };
    return { label: ds.label, pick: null, go: () => this.openStart(null, root, on, { slug: d.slug, design: d.design, plan: d.plan }) };
  }
  // Pause → issue, through the loader core (pause in actions.js): it reads the engine, checks the track as the data has it then and its branch, then starts the
  // pause skill.
  pause(tr, cx, agent = null) {
    return this.startOnce(tr, this.on, cx, "Pause", (call) => this.core.pause(() => this.track(), { branch: tr.branch, agent, on: this.on, call }));
  }

  // --- shared pieces ---
  // The track pane's line: what a save said (saveMsg). It has the full width and wraps. [] when there is none.
  paneMsg(t) {
    if (!this.saveMsg) return [];
    return [v_flex().id("pane-msg").flex_none().px(12).py(6).gap(2).border_b(1).border_color(t.border).text_size(12)
      .child(div().text_color(t.muted).child(this.saveMsg))];
  }
  // A refusal or a done line is a toast on this view (toasts belong to the view: each view is its own copy of the mod). A refusal stays until closed;
  // a done line goes after TOAST_MS. The same title and text is never shown twice.
  toast(result, cx) { this.addToast(toastOf(result), cx); }
  addToast(t, cx) {
    if (!t) return;
    this.toasts ??= [];
    if (this.toasts.some((x) => x.title === t.title && x.text === t.text)) return;
    const id = (this.toastSeq = (this.toastSeq ?? 0) + 1);
    this.toasts.push({ ...t, id });
    if (!t.sticky) cx.spawn(async (cx) => { await cx.sleep(TOAST_MS); this.closeToast(id); cx.notify(); });
    cx.notify();
  }
  closeToast(id) { this.toasts = (this.toasts ?? []).filter((x) => x.id !== id); }
  // The stack, bottom left of the view, newest last, at most 3.
  toastsEl() {
    const shown = (this.toasts ?? []).slice(-3);
    return v_flex().id("toasts").absolute().left(16).bottom(16).gap(8).children(shown.map((x) => Toast(`toast-${x.id}`, { tone: x.tone, title: x.title, text: x.text, onClose: (_e, cx) => { this.closeToast(x.id); cx.notify(); } })));
  }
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
    const list = pick ? (this.core.agentList(pick.on) ?? []).filter((a) => a.installed) : [], def = pickAgent(list, pick?.track?.agents);
    if (!def) return [];
    this.drawn.add(id); // render() closes an open menu that no longer draws
    const k = tokens();
    const item = (a) => h_flex().id(`${id}-i-${a.key}`).px(8).py(5).gap(8).items_center().rounded(RADIUS.sm).cursor_pointer().hover((s) => s.bg(k.accent))
      .child(div().w(12).text_color(k.mutedFg).child(a.key === def.key ? "✓" : ""))
      .child(div().whitespace_nowrap().child(a.name))
      .on_click((_e, cx) => { cx.stop_propagation(); this.menu = null; this.keys?.focus(); cx.notify(); go(cx, a); });
    const menu = v_flex().p(4).min_w(160).rounded(RADIUS.md).border_1().border_color(k.border).bg(k.popover).text_size(TEXT.sm).text_color(k.foreground).children(list.map(item));
    return [div().id(`${id}-w`).flex_none()
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation()).on_click((_e, cx) => cx.stop_propagation()) // a press here is not a press on the row behind it (a Home row opens its track)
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
    if ((this.ask.open || this.ask.said) && e.keystroke === "escape") { this.toggleAsk(this.ask.open, [], this.ask.on, cx); this.keys.focus(); return true; }
    if (this.toasts?.length && e.keystroke === "escape") { this.closeToast(this.toasts.at(-1).id); cx.notify(); return true; }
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
      case "r": if (!this.core.force) { this.core.force = true; this.refreshHome(cx); } break;
      default: return false;
    }
    cx.notify(); return true;
  }

  // Dock badge = the Needs-you count. render calls it with the count it already has, and only a change reaches Herdr. refreshHome calls it
  // forced every GH_TTL: the badge is global, so another Home copy that closed (close() clears it) is repaired within a minute.
  // A failed source means the count is unknown, not zero: keep the last badge.
  syncBadge(n = null, force = false) {
    if (!this.core.loaded) return;
    if (n === null) { const v = this.homeView(); if (v.errs.length) return; n = v.lanes.find((l) => l.key === "needs")?.rows.length ?? 0; }
    if (!force && n === this.badge) return;
    this.badge = n; setBadge(n ? String(n) : null);
  }

  stepTaps() { return STEP_TAPS; }
  // A row's step as this surface's button ({ label, go }), or null.
  stepAct(s, it, tab, find = () => null) { return s ? STEP_TAPS[s.kind]?.(this, s, it, tab, find) ?? null : null; }
  // Home as lanes of rows (model.js homeRow / backlogRow), each with its one action. order: the rows top to bottom, as j/k walk them.
  homeView() {
    const here = this.hereRepo(), v = this.core.homeLanes(here), now = Date.now();
    const toSpace = (it) => { const sp = this.spaceAt(it.path, it.on); if (sp) run("space.select", { id: sp.id }); else run("space.new", { folder: it.path, machine: it.on ?? "" }); }; // the worktree's space, opening one if it has none
    const toTab = (it) => { const a = lead(it); return { label: a ? OPEN_AGENT : "Open tab", go: () => (a ? run("agent.focus", { terminal: a.address }) : toSpace(it)) }; }; // the track's agent, else its space
    const lanes = v.lanes.map((lane) => ({ ...lane, rows: lane.rows.map((row) => {
      const a = rowAction(lane, row, here), it = row.item ?? null; // what the row offers is model.js rowAction; this only maps it
      if (!it) return { ...row, act: this.stepAct(a.step, null, null), jump: null }; // a backlog row has an issue and no item
      const tab = it.run ? this.runTab(it) : null;
      const ask = a.ask === "answer" ? { label: "Answer", go: (cx) => this.toggleAsk(row.key, row.requests, it.on ?? null, cx) }
        : a.ask === "approve" ? { label: "Answer", go: (cx) => this.toggleApprove(row.key, it.run, it.on ?? null, cx) }
        : a.ask === "reply" ? { label: "Reply", go: (cx) => this.toggleReply(row.key, it.run, it.on ?? null, cx) } : null;
      const drop = a.archive ? { label: this.armed?.card === it.run.card && Date.now() - this.armed.at < 10000 ? "Archive?" : "Archive", go: (cx) => this.archive(it.run, it.on ?? null, cx) } : null; // a stale run: one tap arms, the second archives
      const again = a.retry ? { label: RETRY.label, go: (cx) => this.retry(it.run, it.on ?? null, cx) } : null; // a run whose launch failed: one tap
      const act = ask ?? this.stepAct(a.step, it, tab, () => this.rowNow(row.key)), live = !!it.path && (lane.key === "needs" || lane.key === "flight");
      const shows = !ask && act && ["tab", "focus"].includes(a.step.kind); // the row's own button goes to the tab already
      // A tap on a live row opens its track, so each live row also has a button to its tab.
      return { ...row, act, tab: (ask ? tab : null) ?? (live && !shows ? toTab(it) : null), drop, again, jump: live ? () => this.showTrack(it) : it.path ? () => toSpace(it) : null };
    }) }));
    return { lanes, errs: v.errs, musterErrs: v.musterErrs, order: lanes.flatMap((l) => (l.key === "done" && !this.doneOpen ? [] : l.rows)) };
  }

  renderHome(cx) {
    const k = tokens(), { lanes, order, errs, musterErrs } = this.homeView(), warns = [...errs, ...musterErrs];
    this.order = order;
    this.ask.open = askKey(this.ask.open, this.ask.card, order); // the run's row has a new key (its worktree went): the block stays under it
    this.syncAsk(order.find((r) => r.key === this.ask.open));
    if (!errs.length) this.syncBadge(lanes.find((l) => l.key === "needs")?.rows.length ?? 0); // live: a newly blocked agent re-renders Home by itself
    if (!order.some((r) => r.key === this.cur)) this.cur = order[0]?.key ?? null; // the selection follows the data: a row that left hands over to the first
    const note = (text) => div().px(8).py(4).text_size(TEXT.sm).text_color(k.dim).child(text);
    const glyph = (r) => (r.tone === "working" ? Spinner({ size: 14, color: k.working }) : Icon(r.icon, { size: 14, color: { blocked: k.blocked, done: k.success }[r.tone] ?? k.dim }));
    const rowEl = (r) => {
      const on = r.key === this.cur;
      const actions = h_flex().id(`x-${r.key}`).flex_none().gap(4).items_center().on_mouse_down("left", (_e, cx) => cx.stop_propagation()) // a press on a button is not a press on the row (the same guard as button(), main.js)
        .when(r.act, (e) => e.child(Button(`a-${r.key}`, { label: r.act.label, iconRight: r.requests?.length ? "chevron-down" : undefined, size: "sm", variant: on ? "default" : "ghost", kbd: on && r.lane !== "done" ? "⏎" : undefined, onClick: (_e, cx) => { cx.stop_propagation(); r.act.go(cx); } })))
        .when(r.tab, (e) => e.child(Button(`t-${r.key}`, { label: r.tab.label, size: "sm", variant: "ghost", onClick: (_e, cx) => { cx.stop_propagation(); r.tab.go(cx); } })))
        .when(r.again, (e) => e.child(Button(`g-${r.key}`, { label: r.again.label, size: "sm", variant: "ghost", tooltip: RETRY.tip, disabled: !!this.retrying?.has(r.item?.run?.card), onClick: (_e, cx) => { cx.stop_propagation(); r.again.go(cx); } })))
        .when(r.drop, (e) => e.child(Button(`d-${r.key}`, { label: r.drop.label, size: "sm", variant: "ghost", tooltip: "Archive this run: it leaves Home. Cleanup removes its worktree once no pull request from it is open (unmerged work is kept as a bundle first)", onClick: (_e, cx) => { cx.stop_propagation(); r.drop.go(cx); } })))
        .children(this.agentMenu(`m-${r.key}`, r.act?.pick, r.act?.go))
        .when(r.url, (e) => e.child(Button(`o-${r.key}`, { icon: "external", size: "icon-sm", variant: "ghost", tooltip: r.urlLabel ?? "Open on GitHub", onClick: (_e, cx) => { cx.stop_propagation(); this.openGitHub(r.url); } })));
      const el = h_flex().id(`r-${r.key}`).px(8).gap(10).min_w(0).flex_none().items_center().rounded(RADIUS.md).cursor_pointer()
        .bg(on ? k.selected : NONE).hover((s) => s.bg(on ? k.selected : k.accent))
        .on_click((_e, cx) => { this.cur = r.key; cx.notify(); if (r.jump) r.jump(); });
      const card = r.lane === "needs" || r.lane === "flight" ? rowCard({ key: r.lane }, r) : null; // the same card web Home draws; backlog and done rows stay rows
      if (card) return h_flex().id(`r-${r.key}`).p(12).gap(10).min_w(0).flex_none().items_center().rounded(RADIUS.lg).cursor_pointer().border(1)
        .border_color(card.tone === "you" ? alpha(k.warning, "73") : k.border)
        .bg(on ? k.selected : NONE).hover((s) => s.bg(on ? k.selected : k.accent))
        .on_click((_e, cx) => { this.cur = r.key; cx.notify(); if (r.jump) r.jump(); })
        .child(v_flex().flex_1().min_w(0).gap(4)
          .child(Tone(card.tone, card.label))
          .child(div().min_w(0).truncate().font_medium().child(card.title))
          .when(card.text, (e) => e.child(div().min_w(0).truncate().text_size(TEXT.sm).text_color(k.mutedFg).child(card.text)))
          .when(card.facts.length, (e) => e.child(h_flex().min_w(0).gap(10).items_center().text_size(TEXT.xs).text_color(k.mutedFg)
            .children(card.facts.map((f) => h_flex().flex_none().gap(4).items_center().text_color(f.tone ? toneColor(f.tone) : k.mutedFg)
              .when(f.progress, (x) => x.child(div().w(48).child(Segments(f.progress.done, f.progress.total))))
              .child(f.text))))))
        .child(actions);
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
    const openBacklog = (r) => openOverlay({ mod: "forge", props: { view: "backlog", root: r.root, on: r.on }, kind: "dialog", width: BACKLOG[0], height: BACKLOG[1] }); // a window over Home, as Start work is
    const kids = [], at = {}; // the scroll area's direct children, and each row's index among them (scroll_to_item counts direct children)
    const said = this.ask.said, saidRow = said && order.find((r) => r.run?.card === said.card); // order holds exactly the rows drawn below
    if (said && !saidRow && !order.some((r) => r.key === this.ask.open)) kids.push(this.askSaid()); // the run left the lists: its line still shows, but never beside another run's open block (Escape closes it)
    const shown = [...lanes]; // the loader leaves an empty In progress or Done lane out; Home draws it, to say what to do (EMPTY)
    if (this.core.loaded) for (const [key, title] of HOME_GROUPS) if ((key === "flight" || key === "done") && !shown.some((l) => l.key === key)) {
      const ORDER = ["needs", "flight", "planned", "backlog", "done"], at = shown.findIndex((l) => ORDER.indexOf(l.key) > ORDER.indexOf(key));
      shown.splice(at < 0 ? shown.length : at, 0, { key, title, count: 0, rows: [] });
    }
    for (const l of shown) {
      const folded = l.key === "done" && !this.doneOpen;
      const title = l.key === "backlog" && this.core.repos.length > 1 ? h_flex().min_w(0).gap(2).items_center().child(div().flex_none().child("Backlog ·")).child(this.repoMenu(l.here)) : div().min_w(0).truncate().child(l.title); // an element, so a long "Backlog · repo @ machine" truncates instead of wrapping (SectionHeader's own text cannot shrink)
      if (l.key === "done") kids.push(SectionHeader(title, { count: l.count, id: "lane-done", action: Icon(folded ? "chevron-right" : "chevron-down", { size: 14, color: k.dim }) }).mt(10).min_w(0).flex_none().cursor_pointer().on_click((_e, cx) => { this.doneOpen = !this.doneOpen; cx.notify(); }));
      else kids.push(SectionHeader(title, { count: l.key === "backlog" && l.loading ? undefined : l.count, action: l.key === "backlog" ? Button("h-bo", { label: "Open backlog", size: "sm", variant: "ghost", onClick: () => openBacklog(l.here) }) : undefined }).mt(10).min_w(0).flex_none());
      if (l.key === "needs" && !l.rows.length) kids.push(note(!this.core.loaded ? "Loading…" : errs.length ? `Can't tell: ${errs[0]}` : EMPTY.needs)); // a failed fetch is never "all clear"
      if (l.key !== "needs" && l.key !== "backlog" && !l.rows.length && errs.length) kids.push(note("Nothing loaded. A source failed, see the warning above."));
      else if (!errs.length && !l.rows.length && this.core.loaded && !folded && l.key === "done") kids.push(note(EMPTY.done));
      else if (!errs.length && !l.rows.length && this.core.loaded && l.key === "flight") kids.push(v_flex().id("empty-flight").p(12).gap(4).rounded(RADIUS.lg).border(1).border_color(k.border)
        .child(div().font_medium().child(EMPTY.flightTitle)).child(div().min_w(0).text_size(TEXT.sm).text_color(k.mutedFg).child(EMPTY.flightText))
        .child(div().child(Button("empty-start", { label: "Start work", icon: "plus", size: "sm", onClick: () => this.openStart(null, null, null) }))));
      if (l.key === "backlog" && l.loading) kids.push(this.core.hereErr ? note(this.core.hereErr) : v_flex().px(8).py(4).gap(8).child(Skeleton({ h: 14 })).child(Skeleton({ h: 14, w: 320 })));
      if (l.key === "backlog" && !l.loading && !l.rows.length) kids.push(note("No open issues."));
      if (!folded) for (const r of l.rows) { at[r.key] = kids.length; kids.push(rowEl(r));
        const open = this.ask.open === r.key, reply = open ? this.ask.reply : null, approve = open ? this.ask.approve : null, reqs = open && !reply && !approve ? r.requests ?? [] : [];
        const inBlock = said && (reply || approve ? !said.id && said.card === (reply ?? approve).card : reqs.some((q) => q.id === said.id)); // the line's own request (or Reply field) is drawn: the line goes there
        if (r === saidRow && !inBlock) kids.push(this.askSaid());
        if (reply) { kids.push(this.replyBlock(reply, r.on) ?? div()); if (inBlock) kids.push(this.askSaid()); }
        if (approve && r.approve) { kids.push(this.approveBlock(approve, r.approve, r.on) ?? div()); if (inBlock) kids.push(this.askSaid()); }
        for (const q of reqs) { kids.push(this.requestBlock(q, r.on)); if (q.id === said?.id) kids.push(this.askSaid()); } }
      if (l.key === "backlog" && l.count > l.rows.length) kids.push(note(`${l.count - l.rows.length} more in the backlog`));
    }
    if (this.reveal) { this.reveal = false; if (at[this.cur] != null) this.scroll.scroll_to_item(at[this.cur]); } // only after a key moved the selection: a wheel scroll is never undone
    const first = !this.core.loaded && !this.core.repos.length; // no snapshot yet: the very first open
    return v_flex().id("root").size_full().bg(k.canvas).text_size(TEXT.base).text_color(k.foreground).on_size_change(this.onSize)
      .track_focus(this.keys).on_mouse_down("left", () => this.keys.focus()).on_key_down((e, cx) => { if (this.homeKey(e, cx)) cx.stop_propagation(); })
      .child(h_flex().px(20).py(10).gap(10).items_center().flex_none().border_b(1).border_color(k.border)
        .child(div().flex_none().font_semibold().text_size(TEXT.lg).child("Forge"))
        .child(div().flex_1().min_w(0))
        .when(warns.length, (e) => e.child(h_flex().id("health").min_w(0).flex_shrink(1).gap(6).items_center().text_size(TEXT.xs).text_color(k.warning).cursor_pointer().on_click((_e, cx) => this.addToast({ tone: "stop", title: "Home could not read everything", text: warns.join("\n"), sticky: true }, cx))
          .child(Icon("triangle-alert", { size: 14, color: k.warning }))
          .child(div().truncate().min_w(0).child(warns.length === 1 ? warns[0] : `${warns.length} sources are stale`))))
        .child(this.core.force ? h_flex().w(28).h(28).flex_none().items_center().justify_center().child(Spinner({ size: 14, color: k.mutedFg }))
          : Button("refresh", { icon: "refresh-cw", size: "icon-sm", variant: "ghost", tooltip: "Refresh", onClick: (_e, cx) => { this.core.force = true; cx.notify(); this.refreshHome(cx); } }))
        .child(Button("start", { label: "Start work", icon: "plus", size: "sm", onClick: () => this.openStart(null, null, null) })))
      .when(first, (el) => el.child(v_flex().px(20).py(16).gap(10).child(Skeleton({ h: 14, w: 120 })).child(Skeleton({ h: 30 })).child(Skeleton({ h: 30 })).child(Skeleton({ h: 30 }))))
      .when(!first, (el) => el.child(v_flex().id("home-body").flex_1().min_h(0).overflow_y_scroll().track_scroll(this.scroll).px(12).pb(12).gap(2).children(kids)))
      .when(!first && !this.narrow(560), (el) => el.child(KeyHints([["j", "down"], ["k", "up"], ["⏎", "run the row's action"], ["o", "open on GitHub"], ["r", "refresh"]])))
      .child(this.toastsEl());
  }

  renderBacklog(cx) {
    const t = theme(), q = this.search.value().trim().toLowerCase(), taken = takenIssues(this.live()), me = this.data.me;
    const paused = this.data.issues.filter((i) => pausedBranch(i) !== null && !taken.has(i.number)); // already resumed → it is a track, not a paused issue
    const listed = this.data.issues.filter((i) => pausedBranch(i) === null);
    if (listed.length) { const known = new Set(listed.flatMap(labelNames)); this.labels = this.labels.filter((p) => known.has(p)); } // a picked label that no listed issue has any more is dropped; an empty list (still loading) drops nothing
    const pass = (i) => backlogPass(i, this.filter, me);
    const rows = withLabels(listed.filter((i) => pass(i) && (!q || `#${i.number} ${i.title} ${i.body ?? ""}`.toLowerCase().includes(q))), this.labels);
    const tags = labelCounts(listed).map(([n]) => [n, rows.filter((i) => labelNames(i).includes(n)).length]); // every label of the listed issues, in an order the filter does not change; the count is the rows that stay when that label is picked too
    const chips = BACKLOG_FILTERS;
    const toggle = (n) => (cx) => { const at = this.labels.indexOf(n); if (at < 0) this.labels.push(n); else this.labels.splice(at, 1); this.shown = 50; cx.notify(); };
    const tone = (n) => (n === "bug" ? t.blocked : n === "enhancement" || n === "feature" ? t.ansi5 : n === "ready-for-agent" ? (t.ansi2 ?? t.done) : n === "ready-for-human" ? t.ansi12 : n.startsWith("needs-") ? (t.ansi3 ?? t.working) : t.muted); // the triage labels keep one colour each; any other label is neutral
    const tag = (n) => div().flex_none().px(6).rounded(9).text_size(10.5).bg(tone(n) === t.muted ? t.border : alpha(tone(n), "22")).text_color(tone(n)).child(n); // the neutral pair is the BY cell's: t.border under t.muted
    const cell = (w, el) => div().w(w).flex_none().child(el);
    const wide = !this.narrow(640), roomy = !this.narrow(900); // below 640 the LABELS and BY columns go, below 900 the FROM column, header and rows together
    const row = (i) => {
      const tk = taken.get(i.number), byAgent = isAgentIssue(i), c = backlogCells(i, { me });
      return h_flex().id(`b-${i.number}`).px(8).py(6).gap(10).items_center().rounded(6).hover((e) => e.bg(t.hover)).when(tk, (e) => e.opacity(0.55))
        .child(cell(64, this.link(t, `bl-${i.number}`, c.ref, c.url)))
        .child(v_flex().flex_1().min_w(0).child(div().truncate().font_medium().child(c.title)).child(div().truncate().text_size(11).text_color(t.muted).child(c.sub)))
        .when(wide, (e) => e.child(cell(220, h_flex().gap(4).overflow_hidden().children(c.labels.map(tag)))))
        .when(roomy, (e) => e.child(cell(150, div().truncate().text_size(11).text_color(t.muted).child(tk ? `in track "${tk}"` : c.from ?? ""))))
        .when(wide, (e) => e.child(cell(90, div().px(6).rounded(9).truncate().text_size(10.5).bg(byAgent ? alpha(t.accent, "22") : t.border).text_color(byAgent ? t.ansi12 : t.muted).child(c.by))))
        .child(cell(32, MONO(div()).text_size(11).text_color(t.muted).child(c.age)))
        .child(cell(56, tk ? div() : this.button(t, `st-${i.number}`, "Start", () => this.openStart(i.number))));
    };
    return v_flex().id("root").size_full().bg(props()?.overlay ? t.surface : t.canvas).when(props()?.overlay, (e) => e.rounded(10)).text_size(13).text_color(t.foreground).on_size_change(this.onSize)
      .child(this.header(t, "Backlog", [
        div().w(240).min_w(140).flex_shrink(1).h(28).px(8).flex().items_center().rounded(6).border(1).border_color(t.input).bg(t.surface).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).child(Input.new(this.search).h_full().w_full().text_size(12)),
        ...chips.map(([k, l]) => this.button(t, `f-${k}`, l, (cx) => { this.filter = k; this.shown = 50; cx.notify(); }).when(this.filter === k, (e) => e.bg(t.selection))),
        props()?.overlay ? this.button(t, "close", "✕", () => this.dismiss()) : this.button(t, "home", "Home", () => this.openHome()), // a window closes; a Backlog tab from before this change still goes to Home
      ]))
      .when(tags.length, (el) => el.child(h_flex().px(12).py(6).gap(6).items_center().flex_wrap().border_b(1).border_color(t.border)
        .child(div().text_size(10.5).font_semibold().text_color(t.muted).child("LABELS"))
        .children(tags.map(([n, c]) => { const on = this.labels.includes(n), col = tone(n), plain = col === t.muted; return this.button(t, `lbl:${n}`, `${n} ${c}`, toggle(n)).text_color(plain ? t.foreground : col).bg(plain ? (on ? t.selection : t.raised) : alpha(col, on ? "55" : "1c")).border(1).border_color(on ? (plain ? t.foreground : col) : NONE); }))
        .when(this.labels.length, (e) => e.child(this.button(t, "lb-clear", "Clear", (cx) => { this.labels = []; this.shown = 50; cx.notify(); }).bg(NONE).text_color(t.ansi12)))))
      .when(this.error, (el) => el.child(this.empty(t, this.error)))
      .when(paused.length, (el) => el.child(v_flex().mx(12).mt(10).p(10).gap(6).rounded(8).bg(t.surface).border(1).border_color(alpha(t.ansi5, "66"))
        .child(div().text_size(10.5).font_semibold().text_color(t.ansi5).child("PAUSED WORK — a branch is waiting"))
        .children(paused.map((i) => h_flex().id(`sh-${i.number}`).gap(10).items_center().py(3)
          .child(this.link(t, `shl-${i.number}`, `#${i.number}`, i.url))
          .child(div().flex_1().min_w(0).truncate().child(i.title))
          .child(MONO(div()).text_size(11).text_color(t.muted).child(since(i.createdAt)))
          .child(this.button(t, `rs-${i.number}`, "Resume", () => this.openStart(i.number), true))))))
      .child(v_flex().flex_1().overflow_y_scroll().px(12).py(10).gap(1)
        .child(h_flex().px(8).pb(4).gap(10).text_size(10.5).font_semibold().text_color(t.muted)
          .child(cell(64, div().child("ISSUE"))).child(div().flex_1().min_w(0).child("TITLE")).when(wide, (e) => e.child(cell(220, div().child("LABELS")))).when(roomy, (e) => e.child(cell(150, div().child("FROM")))).when(wide, (e) => e.child(cell(90, div().child("BY")))).child(cell(32, div().child("AGE"))).child(cell(56, div())))
        .children(rows.length ? rows.slice(0, this.shown).map(row) : [this.empty(t, this.data.issues.length ? "nothing matches" : this.issuesAt ? "no open issues" : this.error ? "couldn't load the issues" : "loading…")]) // a failed fetch is never "no open issues"
        .child(h_flex().px(8).py(10).gap(12).items_center().text_size(11.5).text_color(t.muted)
          .child(div().child(`showing ${Math.min(this.shown, rows.length)} of ${rows.length}${this.labels.length ? ` · filter: ${this.labels.join(" + ")}` : ""}`))
          .when(rows.length > this.shown, (e) => e.child(this.button(t, "more", "Load 50 more", (cx) => { this.shown += 50; cx.notify(); })))))
      .child(this.toastsEl());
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
  // The core saves (write, else git merge-file, else conflict markers and one agent): load.js saveDoc, for both Homes.
  async save(cx) {
    if (this.saving) return;
    const tr = this.track(), d = this.docs[this.tab]; if (!tr || !d) return;
    this.saving = true;
    try {
      const r = await this.core.saveDoc(tr, this.tab, this.editor.value(), this.editBase, { on: this.on });
      if (r.refused) { this.toast({ refused: r.refused }, cx); return; }
      this.saveMsg = r.done.text;
      this.docs = {}; this.editing = false; this.editor = null; this.editBase = null; this.loadDoc(cx); cx.notify();
    } catch (e) { this.toast({ refused: `save failed: ${e?.message ?? e} — your text is still in the editor` }, cx); }
    finally { this.saving = false; }
  }
  renderDetail(cx) {
    const t = theme(), tr = this.track();
    if (!tr) {
      const pane = (...kids) => v_flex().id("root").size_full().bg(t.surface).p(12).gap(8).text_color(t.dim).children(kids);
      if (!this.data.worktrees.length && !this.error) return pane("loading…");
      if (this.trackPath() && this.data.worktrees.length) return pane("This track's worktree is gone (paused or removed).");
      const here = this.data.drafts ?? [];
      return pane(div().font_semibold().text_size(14).text_color(t.foreground).child(this.repoName() || "No repo"), this.data.worktrees.length ? "Not in a track." : this.error, ...this.paneMsg(t),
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
    const act = rowAction({ key: "track" }, { item: tr }), live = act.step?.kind === "tab"; // a run of the engine owns the worktree (model.js rowAction): no next step, no pause, no second agent. A pane has no lane: any key but "planned"
    const paneRow = () => { const now = this.track(); return now ? { lane: { key: "track" }, row: { item: now } } : null; }; // the track as the data has it after the loader core's read
    const paneStep = (s) => (s.kind === "focus" ? STEP_TAPS.focus(this, s) : this.agentStep(s, tr, paneRow, { root: this.root, on: this.on })); // a track with a worktree has the kinds focus, remove and agent
    const color = this.groupColor(t, tr.group), nx = live ? this.runTab(tr, this.on) : paneStep(act.step), gh = this.repoUrl();
    const nextButton = (id) => h_flex().gap(4).items_center().child(this.button(t, id, nx.label, nx.go, true)).children(this.agentMenu(`m-${id}`, nx.pick, nx.go)); // the track's next step with its agent picker; only where nx is set
    const tabs = [["design", "Design"], ["plan", "Plan"], ["pr", tr.pr ? `PR #${tr.pr.number}${tr.pr.isDraft ? " (draft)" : ""}` : "PR"], ["issues", `Issues (${tr.issues.filter((n) => !this.issueInfo[n]?.pr).length})`]];
    const tabEl = (k, l) => div().id(`t-${k}`).flex_none().px(10).py(7).text_size(12.5).cursor_pointer().border_b(2).border_color(this.tab === k ? t.accent : NONE).text_color(this.tab === k ? t.foreground : t.muted).child(l)
      .on_click((_e, cx) => {
        if (this.editing) return;
        this.tab = k;
        if (k === "issues") cx.spawn((cx) => this.fetchIssues(cx));
        if (k === "pr" && tr.pr) this.fetchPrBody(cx, tr.pr.number);
        cx.notify();
      });
    const emptyTab = (key) => v_flex().p(12).gap(4).child(div().font_semibold().child(EMPTY.tab[key][0])).child(div().text_color(t.muted).child(EMPTY.tab[key][1])).when(tabStep(tr, key, act.step), (e) => e.child(nextButton(`mk-${key}`))); // the button only where the track's next step is an agent that writes this tab
    const doc = (key) => {
      const d = this.docs[key];
      if (!tr[key]) return emptyTab(key);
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
          .child(this.button(t, "ans", OPEN_AGENT, () => run("agent.focus", { terminal: blocked.address }), true))))
        .child(v_flex().px(16).py(8).gap(3).children(tasks.map((k) => h_flex().gap(8).items_center().text_size(12.5)
          .child(MONO(div()).w(16).text_color(k.done ? t.ansi2 : t.dim).child(k.done ? "✓" : "○"))
          .child(MONO(div()).text_color(t.muted).child(`T${k.n}`))
          .child(div().flex_1().min_w(0).truncate().text_color(k.done ? t.muted : t.foreground).child(k.title)))))
        .child(body);
    };
    const prTab = () => !tr.pr ? emptyTab("pr")
      : v_flex().flex_1().min_h(0).px(16).py(12).gap(8)
        .child(h_flex().gap(8).items_center().child(div().font_semibold().flex_1().min_w(0).truncate().child(tr.pr.title)).child(div().text_size(11).text_color(t.muted).child(tr.merged ? "merged" : tr.pr.state.toLowerCase())).child(this.link(t, "prgh", "Open on GitHub", tr.pr.url)))
        .when(this.prBody?.n === tr.pr.number && this.prBody.failed, (e) => e.child(div().text_size(11).text_color(t.muted).child("couldn't load the full description")))
        .child(TextView.markdown("pr-body", (this.prBody?.n === tr.pr.number && !this.prBody.failed ? this.prBody.body : tr.pr.body) ?? "").selectable().scrollable());
    const issuesTab = () => v_flex().p(8).gap(2).children(tr.issues.length ? tr.issues.filter((n) => !this.issueInfo[n]?.pr).map((n) => {
      const i = this.issueInfo[n];
      return h_flex().id(`li-${n}`).px(8).py(6).rounded(6).gap(8).items_center().hover((e) => e.bg(t.hover))
        .child(MONO(div()).text_size(11).text_color(t.muted).child(`#${n}`))
        .child(div().flex_1().min_w(0).truncate().text_color(i?.state === "CLOSED" || !i || i.failed ? t.dim : t.foreground).child(!i ? "loading…" : i.failed ? "couldn't load" : i.title))
        .child(this.link(t, `ligh-${n}`, "Open on GitHub", i?.url ?? `${gh}/issues/${n}`));
    }) : [emptyTab("issues")]);
    if (this.ask.open === "rail") this.syncAsk(tr);
    const said = this.ask.said?.card === tr.run?.card ? this.ask.said : null, railReqs = this.ask.open === "rail" ? tr.requests : []; // another run's line never shows in this pane
    const slim = this.narrow(720); // below this the rail goes: reason + Next move under the header
    const k = tokens(), label = (text) => div().text_size(TEXT.sm).text_color(k.mutedFg).child(text);
    const log = this.log ? this.log.map(([hash, subject, when]) => ({ hash, subject, when })) : null; // [hash, subject, when] rows, or not read yet
    const st = trackState(tr, { log, step: act.step }), ck = st.pr.checks;
    const section = (title, ...kids) => v_flex().gap(4).min_w(0).child(label(title)).children(kids);
    const note = (text, c = k.mutedFg) => div().min_w(0).text_size(TEXT.sm).text_color(c).child(text);
    const rail = v_flex().id("rail").w(RAIL.native).flex_none().overflow_y_scroll().p(12).gap(14).border_l(1).border_color(t.border).text_size(TEXT.base)
      .child(v_flex().gap(6).min_w(0).child(Tone(st.tone, st.label))
        .child(div().min_w(0).font_semibold().child(st.headline)).child(div().min_w(0).text_color(k.mutedFg).child(st.text))
        .when(st.since, (el) => el.child(note(st.since, k.dim)))
        .when(tr.requests.length || said, (el) => el.child(v_flex().gap(4)
          .child(h_flex().child(Button("rail-ask", { label: tr.requests.length ? "Answer" : "Close", size: "sm", onClick: (_e, cx) => this.toggleAsk("rail", tr.requests, this.on, cx) })))
          .children(said && !railReqs.some((q) => q.id === said.id) ? [this.askSaid()] : []) // its request is gone or not drawn: the line stays under the button
          .children(railReqs.flatMap((q) => [this.requestBlock(q, this.on), ...(q.id === said?.id ? [this.askSaid()] : [])]))))
        .when(nx, (el) => el.child(nextButton("rnx"))))
      .child(section("Plan", ...(st.plan.empty ? [note(st.plan.empty)] : [note(st.plan.total ? `${st.plan.done} of ${st.plan.total} tasks` : "Plan written", k.foreground), Segments(st.plan.done, st.plan.total), ...(st.plan.current ? [note(st.plan.current)] : [])])))
      .child(section("Pull request", ...(st.pr.empty ? [note(st.pr.empty)] : [
        note(`#${st.pr.number} · ${st.pr.state}${st.pr.ahead ? ` · ${st.pr.ahead} ahead` : ""}`, k.foreground),
        ...(ck ? [h_flex().gap(8).flex_wrap().children([ck.failed ? note(`${ck.failed} failed`, k.destructive) : null, ck.running ? note(`${ck.running} running`, k.info) : null, ck.passed ? note(`${ck.passed} passed`, k.success) : null].filter(Boolean))] : []),
        ...(st.pr.review ? [note(st.pr.review)] : [])])))
      .child(section("Agents", ...(st.agents.length ? st.agents.map((a) => h_flex().id(`ag-${a.address}`).gap(6).items_center().min_w(0).cursor_pointer().hover((e) => e.text_color(t.accent)).on_click(() => run("agent.focus", { terminal: a.address }))
        .child(div().w(7).h(7).flex_none().rounded(4).bg(toneColor(a.tone))).child(MONO(div()).min_w(0).truncate().child(a.address)).child(note(a.status))) : [note(st.emptyAgents)])))
      .child(section("Latest commit", ...(st.commit.empty ? [note(st.commit.empty)] : [
        div().min_w(0).truncate().child(st.commit.subject), MONO(div()).min_w(0).truncate().text_size(TEXT.xs).text_color(k.dim).child(`${st.commit.hash} · ${st.commit.when}`),
        ...(st.commit.more ? [note(`All ${st.commit.more + 1} commits`)] : [])])));
    const canEdit = !this.on && (this.tab === "design" || this.tab === "plan") && this.docs[this.tab]?.text != null;
    return v_flex().id("root").size_full().bg(t.surface).text_size(13).text_color(t.foreground).on_size_change(this.onSize)
      .child(h_flex().px(12).py(8).gap(8).items_center().flex_wrap().border_b(1).border_color(t.border)
        .child(div().font_semibold().text_size(14).truncate().min_w(0).child(tr.slug))
        .child(MONO(div()).text_size(11).text_color(t.muted).truncate().min_w(0).flex_shrink(1).child(tr.branch))
        .when(tr.pr, (e) => e.child(this.link(t, "hpr", `PR #${tr.pr.number}`, tr.pr.url)))
        .children(tr.issues.slice(0, 3).map((n) => this.link(t, `hi-${n}`, `#${n}`, `${gh}/issues/${n}`)))
        .child(h_flex().flex_grow(1).justify_end().items_center().gap(8)
          .child(div().px(6).py(1).rounded(9).text_size(10.5).bg(alpha(color, "22")).text_color(color).child(chip(tr)))
          .when(pausable(tr), (e) => e.child(this.button(t, "pause", "Pause → issue", (cx) => this.pause(tr, cx))).children(this.agentMenu("m-pause", { on: this.on, track: tr }, (cx, a) => this.pause(tr, cx, a))))))
      .when(slim, (el) => el.child(h_flex().px(12).py(6).gap(8).items_center().border_b(1).border_color(t.border).text_size(12)
        .child(Tone(st.tone, st.label)).child(div().flex_1().min_w(0).truncate().font_semibold().child(st.headline))
        .when(nx, (e) => e.child(nextButton("rnx").flex_none()))))
      .child(h_flex().flex_1().min_h(0).items_stretch()
        .child(v_flex().flex_1().min_w(0)
          .child(h_flex().px(8).items_center().gap(8).border_b(1).border_color(t.border)
            .child(h_flex().id("tabs").flex_1().min_w(0).overflow_x_scroll().children(tabs.map(([k, l]) => tabEl(k, l))))
            .child(h_flex().flex_none().items_center().gap(8)
              .when(canEdit && !this.editing, (e) => e.child(this.button(t, "edit", "Edit", (cx) => this.edit(cx))))
              .when(this.editing, (e) => e.child(this.button(t, "cancel", "Cancel", (cx) => { this.editing = false; this.editor = null; this.saveMsg = null; this.docs = {}; this.loadDoc(cx); cx.notify(); })).child(this.button(t, "save", "Save", (cx) => cx.spawn((cx) => this.save(cx)), true)))))
          .children(this.paneMsg(t))
          .child(this.tab === "design" ? doc("design") : this.tab === "plan" ? doc("plan") : this.tab === "pr" ? prTab() : issuesTab()))
        .when(!slim, (el) => el.child(rail)))
      .child(this.toastsEl());
  }
  initStart(cx) {
    this.pickRepos = null; this.finding = false; // repos to choose from when no repo is focused; null until discovered
    this.startFrom = "issue"; this.sel = props().issue ?? null; this.alsoIssue = true; this.busy = null;
    this.title = InputState.new({ placeholder: "e.g. Pause a track with a reason" });
    this.title.on("change", (_e, cx) => cx.notify());
    this.brief = TextareaState.new({ placeholder: "Links, constraints, what you already ruled out…", rows: 6 });
    this.wayPick = null; this.modePick = null; this.buildWith = null; this.fileMode = null; this.draft = props().draft ?? null; this.bwFor = null;
    if (this.root) this.focusSearch(cx);
  }
  // The Start window's search field takes the keyboard once a render has drawn it, as Home does with this.keys. A draft's window and the repo picker have no field.
  focusSearch(cx) {
    cx.spawn(async (cx) => { await cx.sleep(100); if (this.draft || !this.root || this.startFrom !== "issue") return; try { this.search.focus(); } catch {} });
  }
  // The answers a repo preselects, read once per repo through hooks/dev-loop.sh, the one reader of the dev-loop file. Its text is read here and run
  // where the repo is, so a connected machine needs no forge. It cannot run: nothing is preselected (Full access, Ask).
  async loadBuildWith(root, on, cx) {
    const key = `${on ?? ""}:${root}`; if (this.bwFor === key) return; this.bwFor = key; this.buildWith = null; this.fileMode = null;
    const r = await this.core.devLoop(root, on, this.devLoopScript());
    if (this.bwFor !== key) return; // another repo was picked meanwhile
    if (this.launching) { this.bwFor = null; return; } // Start runs with the answers that were on the screen; a failed start reads again
    if (r) { this.buildWith = r.buildWith; this.fileMode = r.fileMode; }
    cx.notify();
  }
  startAgent() { return pickAgent(this.core.agentList(this.on)) ?? CLAUDE; } // the agent the Start button names
  // The answer Start runs with `agent`: offer, key and refused, as startWay in model.js says.
  wayNow(agent = this.startAgent()) {
    return startWay({ muster: this.core.musterOf(this.on)?.starts, startKind: kindFor(this.startAgent().key), kind: kindFor(agent.key), pick: this.wayPick, line: this.buildWith });
  }
  modeNow() { return modeFor(this.modePick, this.fileMode); } // the mode Start runs with: the person's pick, else the repo's mode: line, else ask
  // The track pane beside the pane the run start opened. With no Herdr space on that worktree (another multiplexer), a tab of its own.
  openTrack(wt, name) {
    const p = { view: "track", track: wt, root: this.root, on: this.on }, sp = this.spaceAt(wt, this.on), tabs = new Set((sp?.tabs ?? []).map((tb) => tb.id));
    const pane = sp ? panes().find((x) => tabs.has(x.tab) && x.terminal && x.cwd === wt)?.pane : null;
    if (pane) { run("space.select", { id: sp.id }); run("pane.split", { direction: "right", pane, mod: "forge", props: p }); }
    else run("tab.new", { name, mod: "forge", props: p });
  }
  findRepos(cx) { // once per open: discovery can take ~20 s with a connected machine
    if (this.route() !== "start" || this.discovered || this.finding) return;
    const known = this.core.knownRepos(); if (known.length) this.pickRepos ??= known.map(({ root, on }) => ({ root, on })); // Home's last list at once; discovery replaces it
    this.finding = true; cx.notify();
    cx.spawn(async (cx) => { try { this.pickRepos = (await this.core.discoverRepos()).repos; } finally { this.finding = false; this.discovered = true; cx.notify(); } });
  }
  // Always a worktree (the design: a track is a worktree), at Herdr's path so the spaces sidebar nests it under the repo.
  // Then one agent tab there with /forge:start — the agent decides debug / brainstorm / plan / build by reading.
  async start(cx, picked = null) {
    if (this.launching) return; // one launch at a time: a field edit clears busy, so busy alone cannot guard it
    this.launching = true;
    try { await this.launch(cx, picked); } finally { this.launching = false; cx.notify(); }
  }
  async launch(cx, picked) {
    if (this.runStarted) { this.dismiss(); return; } // a run already started; the dialog only shows its leftover line
    if (this.draft) return this.startDraft(cx, picked);
    const issue = this.startFrom === "issue" ? this.data.issues.find((i) => i.number === this.sel) : null;
    const title = this.startFrom === "issue" ? issue?.title : this.title.value().trim();
    if (!title) { this.busy = "Pick an issue or type a title."; cx.notify(); return; }
    if (!this.root) { this.busy = "No git repo here."; cx.notify(); return; }
    try {
      this.busy = "Checking the branch…"; cx.notify();
      const list = await knownAgents({ on: this.on }); // before worktree add: an unreachable machine fails here, not after the worktree exists (a cached answer may pass; worktree add then fails with nothing made)
      const agent = picked ?? pickAgent(this.core.agentList(this.on)) ?? pickAgent(list) ?? CLAUDE; // picked: from the Start button's menu; else the list its ▾ label came from (the button launches the agent it names), else this fresh one
      const way = this.wayNow(agent), mode = this.modeNow(), extra = this.startFrom === "issue" ? "" : this.brief.value().trim();
      if (way.refused) { this.busy = REFUSED; cx.notify(); return; }
      const say = (s) => { this.busy = s; cx.notify(); };
      const p = await this.core.prepareStart({ root: this.root, on: this.on, base: this.base, repoName: this.repoName(), issue, title, brief: extra, alsoIssue: this.alsoIssue, mode, agent, way: way.key, say });
      if (!p.ok) { say(p.message); return; }
      const hadSpace = way.key === "sandboxed" || !!this.spaceAt(p.path, this.on); // only a fresh space.new focuses the new space; an existing one goes through tab.new, whose focus is undocumented. Sandboxed never splits a track pane
      await this.openAgent(p.path, p.task, { agent });
      if (!hadSpace) run("pane.split", { direction: "right", mod: "forge", props: { view: "track", track: p.path, root: this.root, on: this.on } }); // run() returns no ids: this splits the focused pane, which openAgent's space.new/tab.new just made
      this.dismiss();
    } catch (e) { this.busy = String(e?.message ?? e); cx.notify(); }
  }
  // A draft's start: Full access runs what the row's button ran before; Sandboxed starts from the draft's plan, else its design.
  async startDraft(cx, picked) {
    const d = this.draft, agent = picked ?? this.startAgent(), way = this.wayNow(agent);
    if (way.refused) { this.busy = REFUSED; cx.notify(); return; }
    try {
      if (way.key === "full-access") { this.busy = "Opening the agent…"; cx.notify(); await this.draftStart(d, this.root, this.on, this.modeNow()).go(cx, agent); this.dismiss(); return; }
      const say = (s) => { this.busy = s; cx.notify(); };
      const r = await this.core.draftRun({ root: this.root, on: this.on, draft: d, agent, mode: this.modeNow(), say, call: callOf(cx) });
      if (r.message) { if (r.started) this.runStarted = true; say(r.message); return; } // a refusal, or a run that started with output that could not be read: a second Start would launch a duplicate
      if (r.worktree) this.openTrack(r.worktree, r.branch);
      this.dismiss();
    } catch (e) { this.busy = String(e?.message ?? e); cx.notify(); }
  }
  dismiss() { if (props().overlay) closeOverlay(props().overlay); } // only the overlay closes; the tab-mounted view (scriptable check) never runs tab.close. NOT named close(): close(cx) is Herdr's lifecycle hook, called when this tab or pane goes
  renderStart(cx) {
    const t = theme(), taken = takenIssues(this.live()), q = this.search.value().trim().toLowerCase();
    const issues = this.data.issues.filter((i) => !q || `#${i.number} ${i.title}`.toLowerCase().includes(q));
    const sel = this.data.issues.find((i) => i.number === this.sel) ?? null;
    const tab = (k, l) => div().id(`m-${k}`).px(12).py(8).text_size(13).cursor_pointer().border_b(2).border_color(this.startFrom === k ? t.accent : NONE).text_color(this.startFrom === k ? t.foreground : t.muted).when(this.startFrom === k, (e) => e.font_semibold()).child(l).on_click((_e, cx) => { this.startFrom = k; cx.notify(); });
    const row = (i) => {
      const tk = taken.get(i.number), on = i.number === this.sel;
      return v_flex().id(`is-${i.number}`).px(10).py(7).rounded(6).gap(2).cursor_pointer().bg(on ? t.selection : NONE).when(tk, (e) => e.opacity(0.5)).hover((e) => e.bg(on ? t.selection : t.hover))
        .on_click((_e, cx) => { if (!tk) { this.sel = i.number; cx.notify(); } })
        .child(h_flex().items_center().gap(8)
          .child(div().w(12).h(12).rounded(6).border(1.5).border_color(on ? t.accent : t.idle).bg(on ? t.accent : NONE))
          .child(MONO(div()).text_size(11).text_color(t.muted).child(`#${i.number}`))
          .child(div().flex_1().min_w(0).truncate().font_medium().child(i.title))
          .when(kind(i), (e) => e.child(div().px(6).rounded(9).text_size(10.5).bg(alpha(t.ansi5, "22")).text_color(t.ansi5).child(kind(i))))
          .child(div().px(6).rounded(9).text_size(10.5).bg(isAgentIssue(i) ? alpha(t.accent, "22") : t.border).text_color(isAgentIssue(i) ? t.ansi12 : t.muted).child(isAgentIssue(i) ? "agent" : i.author?.login ?? ""))
          .child(MONO(div()).w(28).text_size(11).text_color(t.muted).child(since(i.createdAt))))
        .when(tk, (e) => e.child(div().pl(26).text_size(11).text_color(t.muted).child(`already in track "${tk}" — open it instead`)));
    };
    const picking = !this.root && (this.finding || this.pickRepos?.length > 0); // no repo focused: choose one first
    const pick = (r, i) => h_flex().id(`rp-${i}`).px(10).py(7).rounded(6).gap(8).items_center().cursor_pointer().hover((e) => e.bg(t.hover))
      .on_click((_e, cx) => { this.root = r.root; this.on = r.on; this.here = null; this.error = null; this.busy = null; this.resetData(); this.seed(); this.refresh(cx); this.focusSearch(cx); })
      .child(div().font_medium().child(r.root.split("/").pop()))
      .when(r.on, (e) => e.child(div().text_size(11).text_color(t.muted).child(r.on)));
    const k = tokens(), now = this.wayNow(), sandboxed = now.key === "sandboxed", lv = this.modeNow();
    const muted = (text) => div().text_size(TEXT.sm).text_color(k.mutedFg).child(text);
    const modeRadio = ([key, label, hint]) => Radio(`lv-${key}`, { label, w: 140, checked: lv === key, onClick: (_e, cx) => { this.modePick = key; if (!this.launching) this.busy = null; cx.notify(); } }).child(muted(hint).flex_1().min_w(0));
    const way = ([key, label, hint]) => Radio(`way-${key}`, { label, w: 140, checked: now.key === key, onClick: (_e, cx) => { this.wayPick = key; if (!this.launching) this.busy = null; cx.notify(); } }).child(muted(hint).flex_1().min_w(0));
    const modes = v_flex().px(16).py(10).gap(6).flex_none().border_t(1).border_color(t.border).child(div().font_medium().child(MODE_Q)).children(MODES.map(modeRadio));
    const under = this.draft ? sandboxedLine({ draft: this.draft }) : this.startFrom === "issue" && !sel ? null : sandboxedLine({ issue: this.startFrom === "issue" ? sel : null }); // the line under Sandboxed: only what the window can see
    const question = !now.offer ? null : v_flex().px(16).py(10).gap(6).flex_none().border_t(1).border_color(t.border)
      .child(div().font_medium().child(WHERE))
      .children(WAYS.map(way))
      .when(under, (e) => e.child(muted(under).pl(20)));
    const footer = picking ? "Pick a repo to start work in" : this.draft ? (sandboxed ? "Sandboxed: it gets its own copy of the code and works by itself." : "Opens an agent tab with the draft") : sandboxed ? "Opens an agent tab in the main checkout. It reads the work, then starts a run for it." : this.startFrom === "issue"
      ? (sel ? `Worktree ${branchFor(sel)}${pausedBranch(sel) !== null ? " (resumes the paused branch)" : ""} · agent tab opens there with #${sel.number}` : "Pick an issue")
      : "Worktree from your one-liner · agent tab opens there with your brief";
    return v_flex().id("root").size_full().bg(t.surface).text_size(13).text_color(t.foreground).rounded(10).on_size_change(this.onSize)
      .on_key_down((e, cx) => { if (e.keystroke === "escape" && !this.menu) { cx.stop_propagation(); this.dismiss(); } }) // the search field has the keyboard: Escape still closes the window
      .child(this.header(t, "Start work", [this.button(t, "close", "✕", () => this.dismiss())], this.root ? undefined : picking ? "pick a repo" : ""))
      .when(picking, (el) => el.child(v_flex().flex_1().overflow_y_scroll().px(8).py(8).gap(2)
        .child(div().px(8).pb(4).text_size(12).text_color(t.muted).child("Start work in…"))
        .children(this.pickRepos ? this.pickRepos.map(pick) : [this.empty(t, "finding repos…")])))
      .when(!picking && !this.draft, (el) => el.child(h_flex().px(16).border_b(1).border_color(t.border).child(tab("issue", "From an issue")).child(tab("scratch", "From scratch"))))
      .when(!picking && !this.draft && this.startFrom === "issue", (el) => el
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
          .child(div().text_size(12).text_color(t.muted).child("The agent reads the issue and picks how to begin: a bug starts with debug, a feature with brainstorm; a design or plan already on a branch is resumed.")))))
      .when(!picking && !this.draft && this.startFrom === "scratch", (el) => el.child(v_flex().flex_1().px(16).py(16).gap(14)
        .child(div().text_size(12).text_color(t.muted).child("What is it? One line — this becomes the slug"))
        .child(div().h(32).px(10).flex().items_center().rounded(6).border(1).border_color(t.input).bg(t.canvas).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).child(Input.new(this.title).h_full().w_full().text_size(13)))
        .child(div().text_size(12).text_color(t.muted).child("Anything the agent should know (optional)"))
        .child(div().flex_1().min_h(120).p(8).rounded(6).border(1).border_color(t.input).bg(t.canvas).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).child(Textarea.new(this.brief).w_full().h_full().text_size(12.5)))
        .when(!sandboxed, (e) => e.child(h_flex().id("also").gap(8).items_center().cursor_pointer().on_click((_e, cx) => { this.alsoIssue = !this.alsoIssue; cx.notify(); })
          .child(div().w(14).h(14).rounded(3).border(1).border_color(t.input).bg(this.alsoIssue ? t.accent : NONE))
          .child(div().text_size(12.5).child("Also open an issue so it shows in the backlog if this stalls"))))))
      .when(this.draft, (el) => el.child(div().flex_1().px(16).py(16).text_color(t.muted).child(`Draft · ${humanize(this.draft.slug)} · ${this.draft.plan ?? this.draft.design}`)))
      .when(!picking && question, (el) => el.child(question))
      .when(!picking, (el) => el.child(modes))
      .child(h_flex().px(16).py(12).gap(8).items_center().border_t(1).border_color(t.border)
        .child(div().id("msg").flex_1().min_w(0).truncate().tooltip(this.busy ?? footer).text_size(12).text_color(this.busy && !this.busy.endsWith("…") ? t.blocked : t.muted).child(this.busy ?? footer)) // shrinks and truncates (full text on hover), so a long issue line never pushes Start and its agent ▾ out of the dialog
        .child(this.button(t, "cancel", "Cancel", () => this.dismiss()))
        .when(!picking, (e) => e.child(this.button(t, "go", this.startFrom === "issue" ? (sel ? `Start from #${sel.number}` : "Start") : "Start", (cx) => { if (!this.launching && !this.busy?.endsWith("…")) cx.spawn((cx) => this.start(cx)); }, true))
          .children(this.agentMenu("m-go", { on: this.on, track: null }, (cx, a) => { if (!this.launching && !this.busy?.endsWith("…")) cx.spawn((cx) => this.start(cx, a)); }))))
      .child(this.toastsEl());
  }

  // Which view this copy is. mod.open:forge (the ⌘⇧N key) opens the overlay with props {overlay} only — verified live 2026-11-06.
  // A docked layout block from before this change gets no props at all: "moved".
  // Herdr's lifecycle hook (AGENTS.md "Cleanup"): this Home tab is going, so it no longer keeps the badge true. Another open Home copy sets it again on its next refresh (syncBadge).
  close() { if (this.route() === "home") setBadge(null); }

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

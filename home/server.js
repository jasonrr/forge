// Web Home: Home in a browser. A node:http server on 127.0.0.1 that draws the loader core's lanes as HTML. Design: docs/decisions/2026-12-06-web-home.md.
import http from "node:http";
import { createHash } from "node:crypto";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createLoader, GH_TTL, CLAUDE, MUSTER } from "../herdr/mods/forge/load.js";
import { nodeAdapter } from "./adapter.js";
import { esc, link, post, homePage, confirmPage, askUnder, startPage, backlogPage, matchQ, trackPage, TABS } from "./page.js";
import { answerArgv, replyArgv, confirmOf, isMerge, musterCmd, archivable, archiveArgv, nextStep, draftStep, designStep, ownsTree, pickAgent, kindFor, canStartRun, wayOf, modeFor,
  MODES, WAYS, REFUSED, musterErrors, pausedBranch, withLabels, slugify } from "../herdr/mods/forge/model.js";

// The lock (docs/decisions/2026-12-06-web-home.md). Each control, and the threat it stops:
// - both ports listen on 127.0.0.1 only (serve). Threat: anyone on the local network taps Release now.
// - tailnet port: the request must carry a Tailscale-User-Login from the allow list. Threat: the tailnet's second user, or a tagged device, merges or releases.
//   Tailscale Serve strips this header from what a client sends, and the port listens on 127.0.0.1 only, so only Serve can set it.
// - any POST: its Origin must be one of this port's own addresses. Threat: a web page open in the person's browser posts to this server.
// - local port: the Host must be this port's own name. Threat: a web page the person visits points its own name at 127.0.0.1 (DNS rebinding) and reads Home:
//   issue titles, the command line of a permission request. Not in the design's list; added in the plan review, one line.
export function gate(req, { tailnet, allow, origins, names }) {
  if (tailnet) {
    const who = String(req.headers["tailscale-user-login"] ?? "").trim().toLowerCase();
    if (!who || !allow.includes(who)) return { status: 403, body: "Not allowed." };
  } else if (!names.includes(String(req.headers.host ?? ""))) return { status: 403, body: "Wrong address." };
  if (req.method === "GET") return null;
  if (req.method !== "POST") return { status: 405, body: "Method not allowed." };
  return origins.includes(String(req.headers.origin ?? "")) ? null : { status: 403, body: "Wrong origin." };
}

// tapKey: what a tap on a row is remembered by. A track's is its worktree, never the row's key, which changes when an engine run for its branch appears.
const tapKey = (row) => (row.item.path ? `track:${row.item.path}` : row.key);

// A row's step on the page (native Home's homeView act, without what only shows a Herdr window): null, a link, a post to /next, or "Started".
// A run that owns its worktree gets none: a second agent must never start in the engine's worktree.
export function actOf(lane, row, { here, up, started = () => false }) {
  const it = row.item;
  const once = (key, v, what) => (started(key, what) ? { label: "Started", done: true } : v);
  // step: the label shown; branch: the one the row's worktree is on. Both are sent back only as a check (POST /next acts when they still hold), never as what runs.
  const step = (label) => once(tapKey(row), { label, post: "/next", fields: { key: row.key, repo: here?.root ?? "", ...(it.path ? { branch: it.branch } : {}), step: label } }, label);
  if (lane.key === "backlog") return up ? once(`issue:${here.root}#${row.issue.number}`, { label: pausedBranch(row.issue) !== null ? "Resume" : "Start", href: `/start?repo=${encodeURIComponent(here.root)}&issue=${row.issue.number}` }) : null;
  if (row.requests?.length) return null;
  if (it.needed) return up && it.root ? step(designStep(it).label) : null;
  if (lane.key === "planned") return up && it.root ? once(`issue:${it.root}#${it.issue.number}`, { label: it.paused ? "Resume" : "Start", href: `/start?repo=${encodeURIComponent(it.root)}&issue=${it.issue.number}` }) : null;
  if (it.draft) return up ? once(`draft:${it.root}:${it.slug}`, { label: draftStep(it).label, href: `/start?repo=${encodeURIComponent(it.root)}&draft=${encodeURIComponent(it.slug)}` }) : null;
  if (it.run && (!it.path || ownsTree(it.run, it.merged))) return null;
  if (!it.path) return null;
  const s = nextStep(it);
  return (s.kind === "remove" || s.kind === "agent") && up ? step(s.label) : null;
}

export function createApp({ core, A, auto = true, script }) {
  let last = 0, pending = Promise.resolve(), said = null, busy = false;
  // What each button started: a second tap must not start it again. For one minute a tap stops every button of its key, because the data still shows the old state.
  // After that it stops only its own button (what: Pause, or the step's label), and only while the agent it opened is at work.
  // ponytail: in memory, so a restart of the server forgets it; an agent that stopped with a plain-text question reads as done. A label on the terminal when that hurts.
  const taps = new Map();
  const tapped = (key, what, agent) => taps.set(`${key}\n${what}`, { key, what, at: Date.now(), address: agent?.address ?? null });
  const atWork = (address) => address !== null && A.agents(null).some((a) => a.address === address && (a.status === "working" || a.status === "blocked"));
  const started = (key, what = "") => [...taps.values()].some((t) => t.key === key && (Date.now() - t.at < 60000 || (t.what === what && atWork(t.address))));
  const call = { changed() {}, spawn(fn) { Promise.resolve().then(() => fn(call)).catch(() => {}); } }; // a page is drawn once: nothing to redraw
  const hereOf = (params) => { const r = core.repos.find((x) => x.root === params.get("repo")) ?? core.repos[0]; return r ? { root: r.root, on: null } : null; };
  const go = (path, params = {}) => { const q = Object.entries(params).filter(([, v]) => v !== "" && v != null).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&"); return { status: 303, headers: { location: q ? `${path}?${q}` : path } }; };
  const refresh = (here) => {
    if (core.refreshing) return pending;
    last = Date.now();
    pending = core.refreshHome(call, () => here).catch((e) => { said = { text: `Refresh failed: ${e?.message ?? e}`, bad: true }; });
    return pending;
  };
  const fresh = async (here) => { if (core.refreshing) await pending; await refresh(here); };
  // One action at a time (native Home's busy and launching flags): a double tap must not answer twice or start two agents.
  // refuse(text): the answer to a tap that comes while another action runs.
  const act = async (fn, refuse) => {
    if (busy) return refuse("Another action is running. Wait, then try again.");
    busy = true; try { return await fn(); } finally { busy = false; }
  };
  // extra: the Track page's place, so that a tap there comes back there.
  const actions = (here, extra = {}) => (lane, row) => {
    const a = actOf(lane, row, { here, up: A.up(), started });
    const step = !a ? "" : a.done ? "Started" : a.href ? link(a.href, a.label, "btn") : post(a.post, { ...a.fields, ...extra }, a.label);
    return step + (row.run && archivable(row.item?.run, row.item?.requests ?? []) ? post("/archive", { card: row.run.card, repo: here?.root ?? "", ...extra }, "Archive") : "");
  };
  // The row of the track in this worktree, or null. path comes from an address or a form: it is only compared with the server's own rows, never opened.
  const trackOf = (here, path) => {
    for (const lane of core.homeLanes(here).lanes) for (const row of lane.rows) if (path && row.item?.path === path) return { lane, row };
    return null;
  };
  const pausable = (it) => A.up() && !it.merged && !ownsTree(it.run, it.merged); // never a second agent in a worktree the engine's run owns
  // What each page that shows the rows does first: look at the multiplexer, and load when the data is old. Gives the shown repository.
  const open = async (query) => {
    await A.look();
    const here = hereOf(query);
    if (auto && Date.now() - last > GH_TTL) refresh(here);
    if (!auto || core.loaded) return here;
    await Promise.race([pending, new Promise((r) => setTimeout(r, 8000))]);
    return hereOf(query);
  };
  const startedText = (folder) => ({ text: `Agent started in ${folder}. It runs in the multiplexer on this machine. Talk to it from your chat channel, or at the multiplexer.`, bad: false });
  const kindsNow = () => { const k = (core.agentList(null) ?? []).filter((a) => a.installed); if (!k.length) k.push(CLAUDE); return k; };
  const repoOf = (params) => core.repos.find((r) => r.root === params.get("repo")) ?? (core.repos.length === 1 ? core.repos[0] : null);
  const draftOf = (repo, slug) => repo.data.drafts.find((d) => d.slug === slug) ?? null;
  const reload = () => core.loadMuster(null, call, true);
  // Why Pause or a step must start no agent after that read of the engine, or null.
  // A run can own the worktree since the last read, so a failed read stops the tap: the last good data may not show that run. No engine here is no failure.
  // Hermes stops a tap only where its last good read had a run in this repository: its plugin can be off for good, and it must not hold back all other work.
  // root: the repository of the row, which can be another than the one Home shows. Call it after look() and reload(); read: what reload() gave.
  const unread = (read, root) => {
    const e = A.cache.get(MUSTER), lost = !!e?.files?.error || (!!e?.hermes?.error && (e.hermes.runs ?? []).some((r) => !r.clone || r.clone === root));
    return read !== false && !lost ? null : `The runs on this machine could not be read${lost ? ` (${musterErrors(e).join(" · ")})` : ""}. Nothing ran. Try again.`;
  };
  // The skill works on the branch the folder is on now. Git says which: the loaded data can be as old as the page.
  const moved = async (it, branch) => {
    const r = await core.git(["branch", "--show-current"], it.path, null);
    if (!r.ok) return "The branch of that worktree could not be read. Nothing ran.";
    const now = r.out || "(detached)"; // as tracks() names it
    return now === branch ? null : `That worktree is now on ${now}, not on ${branch || "the branch the page showed"}. Nothing ran. Tap Refresh, then try again.`;
  };
  // ponytail: one `said` line for every browser; with two devices open, the device that loads first shows it. Per-device lines when that hurts.
  return async function app(req) {
    const { method, path, query, form } = req;
    // The server keeps no page state: each form sends the repository it was drawn for, and each way back to Home (a redirect, Cancel) names it again.
    // A form on the Track page also sends its worktree (track) and tab: the way back is that page.
    const place = Object.fromEntries(["track", "tab"].filter((k) => form.get(k)).map((k) => [k, form.get(k)]));
    const home = place.track ? go("/track", { repo: form.get("repo"), path: place.track, tab: place.tab }) : go("/", { repo: form.get("repo") ?? query.get("repo") });
    const gone = (text) => { said = { text, bad: true }; return home; };
    if (method === "GET" && path === "/") {
      const here = await open(query);
      // Home behind a window (page.js dialog), or a page that loaded itself again (its refresh tag): maybe nobody reads it, so it must not use up the one-time line.
      const framed = query.get("frame") === "1", quiet = framed || query.get("auto") === "1";
      // gone: a Track page led here because its track is gone. The address says it, not `said`, which would wait and then show on another track's page.
      const lost = query.get("gone") !== "1" ? null : { text: core.loaded ? "That track is gone (paused, merged or removed)." : "Still loading. Open the track again in a moment.", bad: false };
      core.homeIssues(call, () => here);
      const body = homePage({ ...core.homeLanes(here), actions: actions(here), under: (lane, row) => askUnder(lane, row, here?.root ?? ""), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), framed, said: (quiet ? null : said) ?? lost }); // a line that waits says more: what the tap that ended the track did
      if (!quiet) said = null;
      return { status: 200, body };
    }
    if (method === "GET" && path === "/track") {
      const here = await open(query), found = trackOf(here, query.get("path"));
      if (!found) return go("/", { repo: query.get("repo"), auto: query.get("auto"), frame: query.get("frame"), gone: "1" }); // auto, frame: maybe nobody reads Home either
      const { lane, row } = found, it = row.item, tab = TABS.includes(query.get("tab")) ? query.get("tab") : "design", extra = { track: it.path, tab }, at = { repo: here.root, ...extra };
      const framed = query.get("frame") === "1", quiet = framed || query.get("auto") === "1";
      const detail = await core.trackDetail(it, tab);
      const acts = actions(here, extra)(lane, row), pause = !pausable(it) ? "" : started(tapKey(row), "pause") ? (acts.startsWith("Started") ? "" : "Started") : post("/pause", { ...at, branch: it.branch }, "Pause → issue");
      const body = trackPage({ place: at, row, detail, acts: acts + pause, under: askUnder(lane, row, at), framed, refreshing: core.refreshing, said: quiet ? null : said });
      if (!quiet) said = null;
      return { status: 200, body };
    }
    if (method === "POST" && path === "/pause") return act(async () => {
      await A.look(); const read = await reload(); // a run can own the worktree since the last read
      const row = trackOf(hereOf(form), form.get("track"))?.row, it = row?.item;
      if (!it || !pausable(it)) return gone("That track cannot be paused now.");
      const no = unread(read, it.root);
      if (no) return gone(no);
      if (started(tapKey(row), "pause")) return gone("That was started already.");
      const other = await moved(it, form.get("branch") ?? "");
      if (other) return gone(other);
      try {
        tapped(tapKey(row), "pause", await core.openAgent(it.path, { skill: "pause" }, { on: null, track: it })); // the key of the row's next step: for a minute, Pause and the step stop each other
        said = startedText(it.path);
      } catch (e) { said = { text: `The agent did not start: ${e?.message ?? e}`, bad: true }; }
      return home;
    }, gone);
    if (method === "POST" && path === "/refresh") return act(async () => {
      const here = hereOf(form);
      core.force = true;
      await refresh(here);
      if (core.force) await refresh(here);
      const it = trackOf(here, place.track)?.row.item;
      if (it) { core.force = true; try { await core.trackDetail(it, place.tab); } finally { core.force = false; } } // the Track page's open tab has its own reads
      return home;
    }, gone);
    if (method === "POST" && path === "/answer") return act(async () => {
      if (form.has("confirmed")) await reload(); // the confirm page can be open for long: compare its yes with the engine's words of now, not with the last read
      const q = (core.musterOf(null)?.requests ?? []).find((x) => x.id === form.get("id"));
      if (!q) return gone("That request is gone: it was answered or it ended.");
      if (q.backend !== "files") return gone("Answer in your chat channel.");
      const what = form.get("act");
      const input = what === "allow" ? { allow: true } : what === "deny" ? { deny: true, message: form.get("message") ?? "" }
        : form.has("text") ? { text: form.get("text") } : form.has("pick") ? { picks: [form.get("pick")] }
        : { picks: q.questions.map((x, i) => (x.multi ? form.getAll("q" + i) : form.get("q" + i))) };
      if (input.picks) {
        // Every pick is one of its question's choices; a Merge or a Release now asks first. confirmOf reads question 0's choices and actions, so only its picks can ask.
        const named = form.has("pick") ? [["pick", input.picks[0]]] : input.picks.map((p, i) => ["q" + i, p]);
        if (input.picks.some((p, i) => [p ?? []].flat().some((v) => !(q.choices[i] ?? []).includes(v)))) return gone("That choice is not one of this request's.");
        const rows = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows);
        const run = rows.find((r) => (r.requests ?? []).some((x) => x.id === q.id))?.run ?? null;
        const label = [input.picks[0] ?? []].flat().find((v) => confirmOf(q, q.choices[0].indexOf(v), run));
        // The confirm page sends back a digest of what it asked about: a yes counts only for that. A request that changed since is asked again, or runs nothing.
        const j = label == null ? -1 : q.choices[0].indexOf(label), checks = isMerge(q, j) && q.checks ? ` Checks: ${q.checks}.` : "";
        const text = label == null ? null : confirmOf(q, j, run) + checks, yes = form.get("confirmed");
        const now = createHash("sha1").update(JSON.stringify([text, q.questions, q.choices, q.release ?? null])).digest("hex");
        if (yes !== null && yes !== now && text === null) return gone("That request changed. Nothing ran. Read it again, then answer.");
        if (text !== null && yes !== now) {
          const fields = { id: q.id, repo: form.get("repo") ?? "", ...place, ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: now };
          return { status: 200, body: confirmPage({ text: yes === null ? text : `This request changed. Nothing ran yet. ${text}`, action: "/answer", fields, label, back: home.headers.location }) };
        }
      }
      const a = answerArgv(q, input);
      if (a.error) return gone(a.error);
      const [cmd, args] = musterCmd("files", a.argv);
      try {
        const r = await A.exec(cmd, args, { on: null, timeout: 120000 });
        said = { text: [r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the answer command exited ${r.code}`, bad: r.code !== 0 };
      } catch (e) { said = { text: `The answer could not be sent: ${e?.message ?? e}`, bad: true }; } finally { await reload(); }
      return home;
    }, gone);
    if (method === "POST" && path === "/reply") return act(async () => {
      const run = (core.musterOf(null)?.runs ?? []).find((r) => r.card === form.get("card"));
      if (!run || !run.reply || run.backend !== "files") return gone("A reply cannot be sent to that run now.");
      const a = replyArgv(run, form.get("text") ?? "");
      if (a.error) return gone(a.error);
      const [cmd, args] = musterCmd("files", a.argv);
      try {
        const r = await A.exec(cmd, args, { on: null, timeout: 60000 });
        said = { text: [r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the reply command exited ${r.code}`, bad: r.code !== 0 };
      } catch (e) { said = { text: `The reply could not be sent: ${e?.message ?? e}`, bad: true }; } finally { await reload(); }
      return home;
    }, gone);
    if (method === "POST" && path === "/archive") return act(async () => {
      const row = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows).find((r) => r.run?.card === form.get("card") && archivable(r.item.run, r.item.requests ?? []));
      if (!row) return gone("That run cannot be archived now.");
      if (form.get("confirmed") !== "1") return { status: 200, body: confirmPage({ text: "Archive this run? It leaves Home. Cleanup removes its worktree once no pull request from it is open (unmerged work is kept as a bundle first).", action: "/archive", fields: { card: row.run.card, repo: form.get("repo") ?? "", ...place, confirmed: "1" }, label: "Archive", back: home.headers.location }) };
      const [cmd, args] = musterCmd("files", archiveArgv(row.item.run));
      try {
        const r = await A.exec(cmd, args, { on: null, timeout: 30000 });
        if (r.code !== 0) said = { text: `Archive failed: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`, bad: true };
      } catch (e) { said = { text: `Archive failed: ${e?.message ?? e}`, bad: true }; }
      await reload();
      return home;
    }, gone);
    if (method === "POST" && path === "/next") return act(async () => {
      await A.look(); const read = await reload(); // a run can own the worktree since the last read
      const here = hereOf(form), lanes = core.homeLanes(here).lanes;
      const lane = lanes.find((l) => l.rows.some((r) => r.key === form.get("key"))), row = lane?.rows.find((r) => r.key === form.get("key"));
      const now = row && actOf(lane, row, { here, up: A.up(), started });
      if (!now?.post) return gone("That row has no step to start now.");
      if (now.label !== form.get("step")) return gone(`This row changed. It now shows “${now.label}”. Nothing ran.`);
      const it = row.item, no = unread(read, it.root);
      if (no) return gone(no);
      const other = it.path ? await moved(it, form.get("branch") ?? "") : null;
      if (other) return gone(other);
      let folder, p;
      if (it.needed) { folder = it.root; p = core.openAgent(it.root, designStep(it).task, { on: null }); }
      else {
        const s = nextStep(it);
        if (s.kind === "remove") { folder = it.root; p = core.openAgent(it.root, s.task, { on: null, track: it }); }
        else { folder = s.path; p = core.openAgent(s.path, s.task, { on: null, track: it }); }
      }
      try {
        tapped(tapKey(row), now.label, await p);
        said = startedText(folder);
        await fresh(here);
      } catch (e) { said = { text: `The agent did not start: ${e?.message ?? e}`, bad: true }; }
      return home;
    }, gone);
    if (method === "GET" && path === "/backlog") {
      await A.look();
      const here = hereOf(query);
      if (!here) return go("/");
      let all = A.cache.get(core.issuesKey(null, here.root))?.data;
      if (all === undefined) { await core.loadIssues(here.root, null); all = A.cache.get(core.issuesKey(null, here.root))?.data; }
      const issues = all ?? [], picked = query.getAll("label"), q = query.get("q") ?? "";
      const body = backlogPage({ here, issues, shown: withLabels(issues, picked).filter((i) => matchQ(i, q)), picked, q, up: A.up(), now: Date.now(), stale: !all, find: query.get("find") === "1" });
      return { status: 200, body };
    }
    if (method === "GET" && path === "/start") {
      const repo = repoOf(query);
      if (!repo) { const body = startPage({ repos: core.repos, said }); said = null; return { status: 200, body }; }
      // A start that failed comes back here with what the person typed and picked (POST /start's back). A value that is not a choice gives the default.
      const sent = Object.fromEntries(query), one = (list, v) => (list.some(([k]) => k === v) ? v : null);
      const kinds = kindsNow(), def = kinds.find((a) => a.key === sent.agent) ?? pickAgent(kinds) ?? CLAUDE;
      const dl = await core.devLoop(repo.root, null, script);
      const muster = !!core.musterOf(null)?.starts, offer = kinds.some((a) => canStartRun({ muster, kind: kindFor(a.key) }));
      let draft = null, issues = null;
      const q = query.get("q") ?? "";
      if (query.get("draft")) { draft = draftOf(repo, query.get("draft")); if (!draft) return gone("That draft is gone."); }
      else {
        let all = A.cache.get(core.issuesKey(null, repo.root))?.data;
        if (all === undefined) all = await core.loadIssues(repo.root, null);
        issues = all ? all.filter((i) => matchQ(i, q)).slice(0, 50) : null;
        const mine = all?.find((i) => i.number === Number(sent.issue)); // an issue picked after a search can be past the first 50
        if (mine && issues && !issues.includes(mine)) issues.unshift(mine);
      }
      const body = startPage({ repo, draft, issues, q, picked: Number(sent.issue) || null, kinds, def, offer, typed: sent,
        way: offer ? wayOf(one(WAYS, sent.way), dl?.buildWith ?? null) : "full-access", mode: modeFor(one(MODES, sent.mode), dl?.fileMode ?? null), said });
      said = null;
      return { status: 200, body };
    }
    // Back to the form with every value the person sent. Node refuses an address near 16 KB (431), so a long brief is answered with the form itself, not a redirect.
    const back = (text) => {
      said = { text, bad: true };
      const r = go("/start", Object.fromEntries(form));
      return r.headers.location.length > MAX_LINK ? app({ ...req, method: "GET", query: form }) : r;
    };
    if (method === "POST" && path === "/start") return act(async () => {
      try {
        await A.look();
        const repo = repoOf(form);
        if (!repo) return go("/start");
        const slug = form.get("draft"), from = form.get("from");
        const key = slug ? `draft:${repo.root}:${slug}` : from === "issue" ? `issue:${repo.root}#${Number(form.get("issue"))}` : `scratch:${repo.root}:${slugify((form.get("title") ?? "").trim()) || (form.get("title") ?? "").trim()}`;
        if (key && started(key)) return gone("That was started already.");
        const kinds = kindsNow(), agent = kinds.find((a) => a.key === form.get("agent")) ?? pickAgent(kinds) ?? CLAUDE;
        const dl = await core.devLoop(repo.root, null, script);
        const mode = MODES.some(([k]) => k === form.get("mode")) ? form.get("mode") : modeFor(null, dl?.fileMode ?? null);
        const sandboxed = form.get("way") === "sandboxed";
        if (sandboxed && !canStartRun({ muster: !!core.musterOf(null)?.starts, kind: kindFor(agent.key) })) return back(REFUSED);
        const done = async (text, opened) => {
          said = { text, bad: false };
          if (key) tapped(key, "", key.startsWith("scratch:") ? null : opened); // the same title later can be other work
          await fresh({ root: repo.root, on: null });
          return go("/", { repo: repo.root });
        };
        if (slug) {
          const draft = draftOf(repo, slug);
          if (!draft) return gone("That draft is gone.");
          if (!sandboxed) { const opened = await core.openAgent(repo.root, draftStep(draft, mode).task, { agent, on: null }); return done(startedText(repo.root).text, opened); }
          const r = await core.draftRun({ root: repo.root, on: null, draft, agent, mode, say() {}, call });
          if (r.ok === false) return back(r.message);
          return done(r.message ?? `The run started on the branch ${r.branch}. It works by itself now, and messages you when it has a question.`);
        }
        let issue = null;
        if (from === "issue") {
          const all = await core.loadIssues(repo.root, null);
          if (!all) return back("gh unavailable — try again.");
          issue = all.find((i) => i.number === Number(form.get("issue"))) ?? null;
        }
        const title = issue ? issue.title : (form.get("title") ?? "").trim();
        if (!title) return back("Pick an issue or type a title.");
        const p = await core.prepareStart({ root: repo.root, on: null, base: core.snap(repo.root, null)?.base ?? "origin/main", repoName: repo.root.split("/").pop(), issue, title,
          brief: issue ? "" : (form.get("brief") ?? "").trim(), alsoIssue: !issue && form.get("also") === "on", mode, agent, way: sandboxed ? "sandboxed" : "full-access", say() {} });
        if (!p.ok) return back(p.message);
        const opened = await core.openAgent(p.path, p.task, { agent, on: null });
        return done(startedText(p.path).text, opened);
      } catch (e) { return back(String(e?.message ?? e)); }
    }, back);
    return { status: 404, body: link("/", "Home") };
  };
}

const MAX_BODY = 65536, MAX_LINK = 8000;

function handler(app, opts) {
  return async (request, response) => {
    const send = (status, headers, body) => { response.writeHead(status, { "content-type": "text/html; charset=utf-8", ...headers, "cache-control": "no-store", "content-security-policy": "frame-ancestors 'self'" }); response.end(body); };
    let url;
    try { url = new URL(request.url, "http://x"); } catch { return send(400, { "content-type": "text/plain; charset=utf-8" }, "Bad address."); }
    const req = { method: request.method, path: url.pathname, query: url.searchParams, form: new URLSearchParams(""), headers: request.headers };
    const no = gate(req, opts);
    if (no) return send(no.status, { "content-type": "text/plain; charset=utf-8" }, no.body);
    if (req.method === "POST") {
      const chunks = []; let size = 0;
      try {
        for await (const c of request) {
          size += c.length;
          if (size > MAX_BODY) { send(413, { "content-type": "text/plain; charset=utf-8" }, "Too large."); request.destroy(); return; }
          chunks.push(c);
        }
      } catch { return; }
      req.form = new URLSearchParams(Buffer.concat(chunks).toString("utf8"));
    }
    try {
      const r = await app(req);
      send(r.status, r.headers ?? {}, r.body ?? "");
    } catch (e) { send(500, {}, esc(e?.message ?? e)); }
  };
}

const listen = (server, port) => new Promise((resolve, reject) => { server.once("error", reject); server.listen(port, "127.0.0.1", () => resolve(server.address().port)); });

export async function serve({ port, allow = [], origin, app }) {
  if (!app) {
    const A = nodeAdapter(); const core = createLoader(A);
    app = createApp({ core, A, script: fileURLToPath(new URL("../hooks/dev-loop.sh", import.meta.url)) });
  }
  const local = { tailnet: false, allow: [], names: [], origins: [] };
  const servers = [http.createServer(handler(app, local))];
  const p = await listen(servers[0], port);
  local.names.push(`127.0.0.1:${p}`, `localhost:${p}`);
  local.origins.push(`http://127.0.0.1:${p}`, `http://localhost:${p}`);
  if (allow.length) {
    const s = http.createServer(handler(app, { tailnet: true, allow: allow.map((x) => x.trim().toLowerCase()), names: [], origins: [origin] }));
    servers.push(s);
    await listen(s, port === 0 ? 0 : port + 1);
  }
  const close = () => Promise.all(servers.map((s) => new Promise((r) => { s.close(() => r()); s.closeAllConnections?.(); })));
  return { servers, close };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const argv = process.argv.slice(2), arg = (name) => { const i = argv.indexOf(name); return i < 0 ? undefined : argv[i + 1]; };
  const fail = (text) => { process.stderr.write(text + "\n"); process.exit(2); };
  const portText = arg("--port") ?? "8801", port = Number(portText);
  if (!/^\d+$/.test(portText) || port < 1 || port > 65534) fail("--port must be 1 to 65534");
  const allow = (arg("--allow") ?? "").split(",").map((s) => s.trim()).filter(Boolean), origin = arg("--origin");
  if (allow.length && !origin) fail("--origin is required with --allow");
  const s = await serve({ port, allow, origin });
  process.stdout.write(`Web Home on http://127.0.0.1:${s.servers[0].address().port}${allow.length ? ` and the tailnet port ${s.servers[1].address().port}` : ""}\n`);
}

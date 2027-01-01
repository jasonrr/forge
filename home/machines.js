// The work of other machines (--link <name>=<address>). This server reads GET /api/home of each one and shows its rows as links to that Home.
// It sends nothing else there, and takes only facts: no markup, form or button, and no address but its own pages and a row's https link (its pull request or its deploy, which that Home names). Threat: a linked Home that turns bad draws a button or a script in this one.
import { httpsOnly } from "./page.js";
import { issueNumber, issueRepo } from "./model.js";

export const LINK_TTL = 15000; // ms between two reads of one machine
const LINK_WAIT = 10000, LINK_MAX = 8 * 1024 * 1024, OLD = 60000;
export const GROUPS = ["needs", "stuck", "wrap", "work", "idle", "done"], SUBS = ["answer", "review", "merge", "release", "agent-idle", "other"]; // statusOf's words (model.js)
const LANES = ["needs", "flight", "done"];

export async function fetchHome(origin, { wait = LINK_WAIT, max = LINK_MAX } = {}) {
  const r = await fetch(origin + "/api/home?auto=1", { headers: { accept: "application/json" }, redirect: "error", signal: AbortSignal.timeout(wait) });
  if (r.status !== 200) { await r.body?.cancel(); throw Object.assign(new Error("status " + r.status), { status: r.status }); }
  const parts = [];
  let size = 0;
  for await (const part of r.body) { size += part.length; if (size > max) throw new Error("too long"); parts.push(part); }
  return JSON.parse(Buffer.concat(parts).toString("utf8"));
}
export function whyOf(e) {
  if (e?.said) return e.said;
  if (e?.status === 403) return "it refused this machine. Its allowed Tailscale accounts must have yours, and a tagged machine has no account.";
  if (e?.status) return `it answered with status ${e.status}.`;
  if (e?.name === "TimeoutError") return "it did not answer in time.";
  return e?.cause?.code ? `could not connect (${e.cause.code}).` : "its answer is not the data of a Home.";
}

const text = (v, max = 300) => (typeof v === "string" ? v.slice(0, max) : ""), number = (v) => (Number.isFinite(v) ? v : null), one = (list, v) => (list.includes(v) ? v : null);
const buckets = (a) => (["step", "end"].every((k) => Number.isFinite(a?.[k])) && ["tools", "failed", "waiting", "commits"].every((k) => Array.isArray(a[k]) && a[k].length === 24 && a[k].every(Number.isFinite))
  ? { step: a.step, end: a.end, tools: a.tools, failed: a.failed, waiting: a.waiting, commits: a.commits } : null);
// The row's own track page on its Home. A row that has none (a release, a cleanup) leads to the list it is in.
const addressOf = (href, origin, lane) => {
  try { const u = new URL(href, origin); if (typeof href === "string" && u.origin === origin && u.pathname === "/track") return u.href; } catch { /* no address */ }
  return origin + { needs: "/?needs=1", flight: "/", done: "/done" }[lane];
};
// A row of another Home as this one draws it, or null for one that it cannot draw (an issue, a status of a newer Home).
export function linkedRow(row, { name, origin }) {
  const t = row?.t, lane = one(LANES, row?.lane), group = one(GROUPS, t?.status?.group);
  if (typeof row?.key !== "string" || !lane || !group) return null;
  const at = t.phase?.at, title = text(row.title) || "Untitled";
  return { key: `@${origin} ${row.key}`, lane, machine: name, title, href: addressOf(row.href, origin, lane), url: httpsOnly(row.url), urlLabel: text(row.urlLabel, 60) || "Open on GitHub", root: null, card: null, acts: [], ask: null,
    deliveries: Array.isArray(row.deliveries) ? row.deliveries.map((x) => text(x)).filter(Boolean).slice(0, 5) : [],
    t: { repo: t.repo?.label ? { root: null, label: text(t.repo.label), icon: "box" } : null, branch: text(t.branch) || null, status: { group, sub: one(SUBS, t.status.sub) }, title, line: text(t.line, 2000),
      phase: Number.isInteger(at) && at >= 0 && at <= 5 ? { at, word: text(t.phase.word) } : null,
      plan: number(t.plan?.total) ? { done: number(t.plan.done) ?? 0, total: t.plan.total } : null, issue: number(t.issue),
      ...(Array.isArray(t.issues) ? { issues: [...new Set(t.issues.filter(issueNumber))], issueRepo: issueRepo(t.issueRepo) } : {}),
      runs: { where: one(["terminal", "forge", "sandbox"], t.runs?.where), model: text(t.runs?.model) || null },
      pr: number(t.pr?.number) ? { number: t.pr.number, draft: t.pr.draft === true, checks: one(["passed", "failed", "running"], t.pr.checks) } : null, last: number(t.last), activity: buckets(t.activity) } };
}

// The names of a Done row's change: its pull request in its repository, and with its address, for a side that does not know the repository. A row of a release has the address of the deploy, which other changes of that release have too, so an address alone is a name only for a row with no pull request.
const marksOf = (row, repo) => {
  const n = row.t.pr?.number, pr = /^(https:\/\/[^/]+\/[^/]+\/[^/]+)\/pull\/(\d+)/.exec(row.url ?? "");
  return pr ? [`${same(pr[1])}#${pr[2]}`] : n ? [repo, row.url].filter(Boolean).map((x) => `${x}#${n}`) : row.url ? [row.url] : [];
};
const same = (url) => (typeof url === "string" ? url.toLowerCase().replace(/\/$/, "") : null);
export function makeMachines({ links = [], read = fetchHome, now = Date.now }) {
  const all = [...new Map(links.map(({ name, url }) => { const { origin } = new URL(url); return [origin, { name, origin, rows: [], at: null, why: null, note: null, tried: null, busy: null }]; })).values()];
  const load = (m) => (m.busy ??= (async () => {
    m.tried = now();
    try {
      const home = await read(m.origin);
      if (!Array.isArray(home?.lanes)) throw new Error("not a Home");
      if (!home.loaded) throw Object.assign(new Error("loading"), { said: "it is still loading." }); // its empty lists are not "no work"
      const repos = new Map((Array.isArray(home.repos) ? home.repos : []).map((r) => [r?.root, same(r?.url)]));
      const work = home.lanes.flatMap((l) => (LANES.includes(l?.key) && Array.isArray(l.rows) ? l.rows : [])).filter((row) => row?.t).slice(0, 1000);
      m.rows = work.map((row) => ({ row: linkedRow(row, m), repo: repos.get(row.t.repo?.root) ?? null })).filter((x) => x.row);
      const lost = work.length - m.rows.length; // a status that a newer Home has: said, never left out in silence
      // Nobody had a page open there: it answers with what it had, and reads GitHub now. Its rows stay old, and the next tick reads again.
      const cold = home.refreshing === true && (m.at === null || now() - m.at > OLD);
      if (cold) m.tried = now() - LINK_TTL;
      Object.assign(m, { at: cold ? m.at : now(), why: null, note: home.countKnown === false ? text(home.warns?.[0]) || "a read failed" : lost ? `${lost} of its rows cannot be shown. Update Forge on both machines.` : null });
    } catch (e) { m.why = whyOf(e); }
  })().finally(() => { m.busy = null; }));
  return {
    // Reads each machine whose last read is older than LINK_TTL (force: each one). onRead runs after each one, so a machine that hangs holds back no other.
    refresh: (onRead = () => {}, force = false) => Promise.all(all.filter((m) => force || m.tried === null || now() - m.tried >= LINK_TTL).map((m) => load(m).then(onRead))),
    // What GET /api/home sends. repos: the server's own, { root, label, icon, url }; lanes: its own rows. A change that both machines list in Done shows once, but a row with an answer that did not arrive stays. No other row is ever left out: it may be a request.
    // at: when the rows were read, only while they are old: else it would change the page at each read.
    view(repos, lanes) {
      const seen = new Set(lanes.filter((l) => l.key === "done").flatMap((l) => l.rows).filter((r) => r.t).flatMap((r) => marksOf(r, same(repos.find((x) => x.root === r.t.repo?.root)?.url))));
      return all.map((m) => {
        const old = m.at === null ? m.rows.length > 0 : !!m.why || now() - m.at > OLD;
        const rows = m.rows.filter(({ row, repo }) => { const marks = row.lane === "done" ? marksOf(row, repo) : [], twice = !row.deliveries.length && marks.some((k) => seen.has(k)); marks.forEach((k) => seen.add(k)); return !twice; })
          .map(({ row, repo }) => { const own = repos.find((r) => (repo && r.url ? same(r.url) === repo : r.label === row.t.repo?.label)); return { ...row, old, t: own ? { ...row.t, repo: { root: own.root, label: own.label, icon: own.icon } } : row.t }; });
        return { name: m.name, why: m.why, note: m.note, old, at: old || m.why ? m.at : null, reading: !m.at && !m.why, rows };
      });
    },
  };
}

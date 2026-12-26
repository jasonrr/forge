# Web Home shows the work of other machines (PR 3 of 3)

Goal: a person with work on two machines sees all of it on one Home. Each row of another machine is a link to that row on its own Home.

**Design:** `docs/decisions/2026-12-25-web-home-rex-adapter.md`

Only its section "PR 3: other machines". Issue: #636. Branch: `feat/web-home-other-machines`.

Whole feature: `node --test home/*.test.js && node home/layout-check.mjs --require`

**For every agent on this plan.** PR 2 (tmux, Orca and the Herdr TUI) is built by another agent on branch feat/web-home-terminal-adapters. It runs at the same time and changes some of the same files under home/. Keep changes to shared files small and do not do its part. This machine must stay responsive: run one heavy command at a time (test suites, home/layout-check.mjs, headless Chrome), with `nice -n 10`, and close every Chrome you start. Before a heavy command, check that the other run has none going (`ps -axo pid,command | grep -E "layout-check|node --test" | grep -v grep`), and wait if it has. Stop only processes that you started. No AI attribution in a commit.

## What is known

- Tailscale Serve and a tagged device. Documented: https://tailscale.com/kb/1312/serve. Read in the source of the installed version (1.106.7, `addTailscaleIdentityHeaders` in `ipn/ipnlocal/serve.go`): Serve first deletes `Tailscale-User-Login` from what a client sends, and sets it only when the sender's node is not tagged. Verified here on 2026-12-25 against the person's other Home: a plain GET from this machine (owned by a user) gave 200, the same GET with a forged login gave 200 too (the forged value was replaced), and the tailnet port on loopback with no Serve gave 403. Not run here: a GET from a tagged machine (the only one was offline).
- A GET of `/api/home?auto=1` takes no one-time message from the other person's page (`homeAsk` in `home/app/logic.js`, `quiet` in `homeData`). Its answer today is about 90 to 130 KB, and most rows are Done rows: the same merged pull requests on both machines.
- Learnings followed: `docs/learnings/home.md`: "when aggregating across machines, dedupe by GitHub identity (nwo / PR url), not by root path"; a list that failed is not empty; check every place alike. `home/AGENTS.md`: escape everything, the app only draws.
- The rows of another machine travel in a key of their own, `machines`, never in `lanes`. So the server's own row lookups and `rowAt` in the app can never take one for a local row, and a Home that reads this one never gets its own rows back.
- Reads run only while a page has a stream open here, never because of a GET. So two Homes that link to each other do not make each other read without end.

## Task 1

**home/machines.js: read another Home and keep its rows**

- **Exists because:** the server needs one place that reads a link, takes only safe facts from it, and keeps the last rows when it fails.
- **Model:** sonnet
- **Files:** new `home/machines.js`, new `home/machines.test.js`. Uses `httpsOnly` from `home/page.js`. Gives `makeMachines`, `fetchHome`, `linkedRow` and `LINK_TTL` to Task 2. Pattern: the kept list of each adapter in `home/adapter.js` (`kept`).

Step 1. Write `home/machines.test.js` (node:test, as `home/watch.test.js`). Cases:

1. `linkedRow` takes the facts and nothing that acts: a full row with `acts`, `ask`, `card` with html gives `acts: []`, `ask: null`, `card: null`, `machine` and a key that starts with `@` and the origin.
2. Its address: `/track?repo=%2Fr&path=%2Fw` becomes that path on the link's origin. `https://evil.example/track`, `//evil.example/track`, `javascript:alert(1)`, `/release?id=1` and null each become the origin plus the row's list: `/?needs=1`, `/` or `/done`.
3. Bad data never throws: a row with no `t`, an unknown status group, a string for `phase`, an `activity` with 3 buckets, an object as title, null. Each gives null or facts of the right type.
4. `fetchHome` against a real `http.createServer` on 127.0.0.1: 200 with JSON gives the data and the request was `GET /api/home?auto=1`; 403, 500, a redirect, text that is not JSON, a body over the limit and a server that never answers (pass a short `wait`) each reject, and `whyOf` gives a sentence for each. The redirect's target gets no request.
5. `makeMachines`: before a read `reading` is true. A good read gives rows, `why` null and `old` false. A read that fails after it keeps the same rows, with `why`, `old` true and `at`. An answer with `loaded: false` keeps the rows too. An answer with `countKnown: false` takes the rows and gives `note`, its first warning.
6. `refresh`: a second call inside `LINK_TTL` reads nothing, a forced one reads, two at once share one read, and a machine that hangs does not hold back `onRead` of the other.
7. `view`: a row goes to the local repository with the same GitHub address; with no address on one side, to the one with the same label; a repository with another address and the same label does not match and keeps `root: null`. A Done row that a local Done row or an earlier machine's has too is left out: by `url`, and by repository address and pull request number when the `url` differs (a deploy). A needs or flight row always stays: a local Done row with url U, and a release request (needs, no track page) with U, give both.
8. A row of a wanted lane with an unknown status group gives `note` with the number of rows that cannot be shown.

Step 2. Write `home/machines.js`:

```js
// The work of other machines (--link <name>=<address>). This server reads GET /api/home of each one and shows its rows as links to that Home.
// It sends nothing else there, and takes only facts: no markup, form or button, and no address but its own pages and a row's https link (a pull request). Threat: a linked Home that turns bad draws a button or a script in this one.
import { httpsOnly } from "./page.js";

export const LINK_TTL = 15000; // ms between two reads of one machine
const LINK_WAIT = 10000, LINK_MAX = 8 * 1024 * 1024, OLD = 60000;
const LANES = ["needs", "flight", "done"], GROUPS = ["needs", "stuck", "wrap", "work", "idle", "done"], SUBS = ["answer", "review", "merge", "release", "other"];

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
  return { key: `@${origin} ${row.key}`, lane, machine: name, title, href: addressOf(row.href, origin, lane), url: httpsOnly(row.url), urlLabel: "Open on GitHub", root: null, card: null, acts: [], ask: null,
    deliveries: Array.isArray(row.deliveries) ? row.deliveries.map((x) => text(x)).filter(Boolean).slice(0, 5) : [],
    t: { repo: t.repo?.label ? { root: null, label: text(t.repo.label), icon: "box" } : null, branch: text(t.branch) || null, status: { group, sub: one(SUBS, t.status.sub) }, title, line: text(t.line, 2000),
      phase: Number.isInteger(at) && at >= 0 && at <= 5 ? { at, word: text(t.phase.word) } : null,
      plan: number(t.plan?.total) ? { done: number(t.plan.done) ?? 0, total: t.plan.total } : null, issue: number(t.issue),
      runs: { where: one(["terminal", "forge", "sandbox"], t.runs?.where), model: text(t.runs?.model) || null },
      pr: number(t.pr?.number) ? { number: t.pr.number, draft: t.pr.draft === true, checks: one(["passed", "failed", "running"], t.pr.checks) } : null, last: number(t.last), activity: buckets(t.activity) } };
}

// A Done row's change, by its address and by its pull request: a row of a release has the address of the deploy.
const marks = (row, repo) => (row.lane === "done" ? [row.url, repo && row.t.pr ? `${repo}#${row.t.pr.number}` : null].filter(Boolean) : []);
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
      Object.assign(m, { at: now(), why: null, note: home.countKnown === false ? text(home.warns?.[0]) || "a read failed" : lost ? `${lost} of its rows cannot be shown. Update Forge on both machines.` : null });
    } catch (e) { m.why = whyOf(e); }
  })().finally(() => { m.busy = null; }));
  return {
    // Reads each machine whose last read is older than LINK_TTL (force: each one). onRead runs after each one, so a machine that hangs holds back no other.
    refresh: (onRead = () => {}, force = false) => Promise.all(all.filter((m) => force || m.tried === null || now() - m.tried >= LINK_TTL).map((m) => load(m).then(onRead))),
    // What GET /api/home sends. repos: the server's own, { root, label, icon, url }; lanes: its own rows. A change that both machines list in Done shows once. No other row is ever left out: it may be a request.
    // at: when the rows were read, only while they are old: else it would change the page at each read.
    view(repos, lanes) {
      const seen = new Set(lanes.filter((l) => l.key === "done").flatMap((l) => l.rows).filter((r) => r.t).flatMap((r) => marks(r, same(repos.find((x) => x.root === r.t.repo?.root)?.url))));
      return all.map((m) => {
        const old = !!m.at && (!!m.why || now() - m.at > OLD);
        const rows = m.rows.filter(({ row, repo }) => { const own = marks(row, repo), twice = own.some((k) => seen.has(k)); own.forEach((k) => seen.add(k)); return !twice; })
          .map(({ row, repo }) => { const own = repos.find((r) => (repo && r.url ? same(r.url) === repo : r.label === row.t.repo?.label)); return { ...row, old, t: own ? { ...row.t, repo: { root: own.root, label: own.label, icon: own.icon } } : row.t }; });
        return { name: m.name, why: m.why, note: m.note, old, at: old || m.why ? m.at : null, reading: !m.at && !m.why, rows };
      });
    },
  };
}
```

Check that `SUBS` and `GROUPS` are the words of `statusOf` in `home/model.js` and hold them equal in the test (walk `ROW_STATUS` of `home/states.js`).

**Verify:** `node --test home/machines.test.js`

## Task 2

**The server reads the links and sends their rows**

- **Exists because:** without it nothing calls the reader, and no page learns that the work of another machine changed.
- **Model:** sonnet
- **Files:** `home/server.js`, `home/api.test.js` (the list of keys), `home/machines.test.js` (two Homes), `home/events.test.js`, `home/layout-check.mjs` (one option only). Takes `makeMachines` and `fetchHome` from Task 1. Gives `/api/home` the key `machines` (each `{ name, why, note, old, at, reading, rows }`) and `repos[].url` to Task 3.

Step 1, tests first:

- `machines.test.js`, "two Homes with equal terminal ids and equal paths stay apart": two `fakeCore` with the same `seed` (`home/fake.js`), each with `agents: () => [{ address: "t1", mux: "herdr-app", cwd: "/w/feat-x", track: "/w/feat-x", status: "idle" }]` (take the row shape from `home/focus.test.js`) and its own `focus` recorder. Home A has `links: [{ name: "studio", url: "https://studio.example:8802" }]` and `readHome: async () => JSON.parse((await appB(GET /api/home?auto=1)).body)`. Open a Home stream on A with a fake `watch` and `every` (the `setup` of `events.test.js`), wait, then GET A's `/api/home`. Assert: `machines[0].rows` holds B's rows; no key is also in A's `lanes`; each has no act and no ask and an href that starts with `https://studio.example:8802/`; `POST /focus` on A with the key of B's row focuses nothing on A or B and says that the row is gone; the same POST with A's own key focuses A's `t1` only.
- Same file, "two Homes that link to each other": with no stream open, a GET of `/api/home` on A calls `readHome` zero times. With a stream on A only, B reads nothing, and B's rows that B itself got from A are not in A's `machines`.
- `machines.test.js`, `fetchHome` against the real lock: `serve({ port: 0, allow: ["a@b.co"], origin: "https://x.example:8802", app })` (the pattern in `server.test.js`), and a small `http` proxy that sets `Tailscale-User-Login` as Tailscale Serve does. Through the proxy with that login it gives the data; with no header it rejects with status 403.
- `events.test.js` (hold `readHome` until the stream's first `changed` is written, then let it go, and fire no timer: that first event comes in any case): a stream says `changed` after a machine's first read, and again when its row changes; it says nothing after a read that gave the same rows; a machine that fails after a good read says `changed` once.
- `api.test.js`: `machines` joins the list of keys, and `repos[0].url` is the repository's GitHub address or null.

Step 2, `home/server.js`, small edits only:

1. `import { fetchHome, makeMachines } from "./machines.js";`
2. `createApp` takes one more option, `readHome = fetchHome`. In its body: `const machines = makeMachines({ links, read: readHome });`
3. In `homeData`, `repos: repos.map((r) => ({ ...r, url: httpsOnly(core.repos.find((x) => x.root === r.root)?.data.repoUrl), counts: ... }))`: build this list once as `own` before the return, use it for `repos` and for `machines: machines.view(own, lanes)`, which stands after `links`.
4. `const readMachines = (force) => machines.refresh(() => check(), force);` beside `refreshEngine`. `startTimers` calls `readMachines()` once at its start, and the 5 s timer runs it too, as a third member of its `Promise.all`. A read never blocks `refreshEngine` or `A.poll`.
5. `POST /refresh`: `readMachines(true);` with no await, after `core.force = true`. Put `.catch(() => {})` where a rejection could be left unhandled.
6. The comment of `linksOf` says that the rows of these Homes are shown too.

Step 3: `home/layout-check.mjs`, its `createApp` gets `readHome: async () => hooks.machine ?? { loaded: true, countKnown: true, repos: [], lanes: [] }`, so the check never goes to the network.

**Verify:** `node --test home/machines.test.js home/events.test.js home/api.test.js home/server.test.js`

## Task 3

**The app draws the rows of other machines as links**

- **Exists because:** the person sees nothing new until the lists, the Floor, Done, the counts and the keys take these rows.
- **Model:** sonnet
- **Files:** `home/app/logic.js`, `home/app/views.js`, `home/app/main.js` (one line), `home/page.js` (CSS), `home/states.js`, `home/states.test.js`, `home/list.test.js`, `home/layout-check.mjs`. Takes `home.machines` from Task 2: rows with `lane`, `machine` (the name), `old`, an absolute `href`, and no acts.

Step 1, tests first, in `list.test.js` (its `HOME`, `ROW`, `T` and `draw` helpers) and `states.test.js`:

- `rowsOf`, `talliesOf`, `countOf` and `screenOf` count a machine's row, by repository and by status, and with the repository filter; `rowAt` never gives one, also when its worktree path is the same as a local one.
- `ListRow`, the Floor's token and `DoneRow` of such a row: the title is a link with `target="_blank"` and `rel="noreferrer"` to its href, the machine's name is drawn (with "old" when `old`), the one button of a list row is the link "Open ↗", and there is no `form`, no `button` and no open part.
- A Done row of a machine with `deliveries` has no `button` and no `.hopen`.
- While a machine has `why`, `note` or `reading`, and nothing here needs the person: `needsSay` gives `?`, and no screen, group or heading says "Nothing needs you.", "No agent is working." or "Idle" (the rule "What is missing or off" in `home/docs/lists.md`). The reason names the machine, and the page says it in one line, not two.
- The line of a machine: each case of `machineSays` below, and none when all is well.
- `WHERE_DATA` gets `"only another machine has work": { home: null, backlog: "norepos", done: null }`, and `DATA3` the same entry: `served(() => {}, [])` with one `machines` entry that has a needs row and a done row. The walk of every list must pass.

Step 2, `logic.js`:

```js
const lanesOf = (home, view) => {
  const own = (home?.lanes ?? []).filter((l) => LANES[view].includes(l.key)).flatMap((l) => l.rows), far = (home?.machines ?? []).flatMap((m) => m.rows).filter((r) => LANES[view].includes(r.lane)); // far: the rows of other machines (home/machines.js)
  const rows = [...own, ...far].filter((r) => r.t);
  return view === "done" && far.length ? rows.sort((a, b) => (b.t.last ?? 0) - (a.t.last ?? 0)) : rows;
};
// What Home says about a machine it reads (--link), or null when its rows are new and whole. m: an entry of home.machines.
export const machineSays = (m, now = Date.now()) => {
  const when = ago(m.at, now), from = !m.at ? " Its work is not shown." : ` Its rows are old: last read ${when === "now" ? "just now" : when + " ago"}.`;
  return m.why ? `Can’t read ${m.name}: ${m.why}${from}` : m.reading ? `Reading the work of ${m.name}…` : m.note ? `${m.name} can’t read all of its work: ${m.note}` : null;
};
```

- `unsure`: when Home's own count is known, a machine that is not read in full makes it unsure too: `home.machines?.find((m) => m.why || m.note || m.reading)` gives `"the work of " + m.name + " is not known"`. `countOf` gives null in place of 0 then, as for a `countKnown` that is false. In `views.js Lists` the line `[why, ...all.slice(1)]` is only for `!home.countKnown`, because the machine's own line says it already.
- `screenOf`: the "no repos" answer holds only when no row is there: `if (!home.repos.length && (at.view === "backlog" || !rowsOf(home, at.view).length))`. Its search text takes `row.machine` too.
- `buttonOf`, first line: `if (row.machine) return { button: { kind: "link", label: "Open ↗", title: "Open on " + row.machine, href: row.href, out: true }, more: false }; // its own Home has the buttons`

Step 3, `views.js`:

- `Title`: for a row with `machine`, `<a class="htt" href target="_blank" rel="noreferrer" title=${"Open on " + row.machine}><span class="hmt">${row.title}</span><${Machine} row=${row} /></a>`. `Machine` is `<span class="hmc">· ${row.machine}${row.old ? ", old" : ""}</span>`. The name is a flex item that never shrinks away, because a long title would else cut it off.
- `DoneRow`: the same two attributes on `a.hti`, and `Machine` after the title. Its `more` is false for a row with `machine`.
- `RowButton`, the link: `title=${b.title ?? b.label}`, and `target="_blank" rel="noreferrer"` when `b.out`.
- `Lists`: after the `warns` line, one `<p class="hwarn" data-machine=${m.name}>` with the `triangle-alert` icon for each machine whose `machineSays` gives a text (no icon while it only reads). It stands on each list with every kind of screen, so "Nothing needs you." is never alone while a machine cannot be read.

Step 4, `main.js` line of `rowsNow`: `routeOf(href)?.params.path`. An address of another origin gives null there, and the page would stop at each key.

Step 5, CSS in `page.js`, beside the `.htt` rules: `.htt:has(>.hmc){display:flex;gap:6px}.hmt{min-width:0;overflow:hidden;text-overflow:ellipsis}.hmc{flex:none;max-width:45%;overflow:hidden;text-overflow:ellipsis;font-weight:400;color:var(--f-mid)}` and for a token of the Floor `.ftok .htt:has(>.hmc){display:flex;flex-direction:column;gap:0}.ftok .hmt{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2}.ftok .hmc{max-width:100%}`. Read `home/docs/design.md` first.

Step 6, `layout-check.mjs`: one walk that sets `hooks.machine` to a Home with a needs row (a long title, repository "forge"), a working row and a done row, and opens Home. At a phone width and a desktop width, in List, Floor (desktop) and Done: the machine's name is in sight, nothing overflows, the title's link has the other origin, j and Enter do not throw. Set `hooks.machine` back to null after it.

**Verify:** `node --test home/list.test.js home/app.test.js home/states.test.js home/design.test.js`

## Task 4

**The rules and the words**

- **Exists because:** the docs say that the server reads nothing from the other Home, and Settings says that a link only opens a tab. Both are now wrong.
- **Model:** sonnet
- **Files:** `home/docs/server-and-safety.md`, `home/docs/lists.md`, `home/README.md`, `home/app/settings.js` (one sentence), `docs/decisions/2026-12-25-web-home-rex-adapter.md` (the check's answer).

1. `server-and-safety.md`, "Links": replace "the server reads nothing from the other Home". Say: while a page is open the server reads `GET /api/home?auto=1` of each link every 15 s (`machines.js`), as the person who owns this machine: Tailscale Serve sets the login for a machine a user owns, never for a tagged one, and replaces a login that a client sends. Threats and what holds them: a linked Home that turns bad draws a button or script here (only typed facts are taken, no markup, no form; its addresses are that Home's own pages and a row's https link); a redirect sends the read elsewhere (refused); a huge or hanging answer (8 MiB, 10 s). Accepted: each account on this Home's allow list sees the titles and status of the linked Home's work, also when that Home's own list does not have it; it can act there only when that list has it. A row of another machine is in `machines`, never in `lanes`, so no route here finds it. Reads start only while a page's stream is open, so two Homes that link to each other do not read without end. A Home that nobody opened for a while answers with what it had and reads GitHub then, so its first rows can be older than they look until the next read.
2. `lists.md`: a short part "Rows of other machines": where they are merged (`lanesOf`), what a row draws, how a repository is matched, the Done rule (a change that both machines list shows once), that a machine which cannot be read makes the counts "Can't tell", that a row with no track page leads to its list on that Home, the machine's line (`machineSays`), and that the Backlog and Start work are this machine's only.
3. `README.md`: `--link` also shows that machine's work. Both machines need `--link` to see each other.
4. `settings.js`: "Open another machine’s Home in a separate tab. The two machines keep their settings separate." becomes "Show another machine’s work here. Its rows open that machine’s Home in a separate tab. The two machines keep their settings separate."
5. The design file: under "Open questions" add 4, the Tailscale check with its answer (the facts under "What is known" above).

**Verify:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && node --test home/settings-page.test.js`

## Not in this plan

- Backlog issues of a repository that only another machine has. They are on GitHub and on that machine's Home.
- An action sent to another Home (cut in the design).

## Before the merge

One live run, read only: this branch's server on a free port with `--link` to the person's other Home. A row of that machine arrives, and its link opens the right page there.

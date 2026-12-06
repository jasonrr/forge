// Web Home's HTML: the loader core's lanes as one server-made page that fits a phone. No script: every button is a form.
// The look is native Home's (herdr/mods/forge/main.js, and the kit in ui.js): the same sizes, rows, buttons and icons.
import { readFileSync } from "node:fs";
import { WHERE, WAYS, MODE_Q, MODES, sandboxedLine, humanize, backlogRow, labelCounts, pausedBranch } from "../herdr/mods/forge/model.js";
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

const ICONS = {};
// One of native Home's icons (herdr/mods/forge/icons/), inline. The name is ours, never a value from a form.
const icon = (name, cls = "") => (ICONS[name] ??= readFileSync(new URL("../herdr/mods/forge/icons/" + name + ".svg", import.meta.url), "utf8").trim()).replace("<svg ", '<svg class="i' + (cls ? " " + cls : "") + '" aria-hidden="true" ');

export const link = (href, label, cls = "") => `<a href="${esc(href)}"${cls ? ` class="${esc(cls)}"` : ""}>${esc(label)}</a>`;

// html: the button's content, already safe (an icon), with the label as its tooltip; else the label, escaped.
export const post = (action, fields, label, cls = "", html = null) =>
  `<form method="post" action="${esc(action)}">${Object.entries(fields).map(([k, v]) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`).join("")}<button${cls ? ` class="${esc(cls)}"` : ""}${html ? ` title="${esc(label)}" aria-label="${esc(label)}"` : ""}>${html ?? esc(label)}</button></form>`;

export const matchQ = (issue, q) => {
  const n = String(q ?? "").toLowerCase();
  return !n || String(issue.title ?? "").toLowerCase().includes(n) || `#${issue.number}`.includes(n);
};

// The kit's rhythm (ui.js): 13px body, 12px secondary, 11px captions, radius 6, 28px controls, color only for state. A touch screen gets bigger controls.
const CSS = `:root{color-scheme:light dark;--bg:#fff;--fg:#18181b;--muted:#71717a;--dim:#a1a1aa;--border:#e4e4e7;--input:#d4d4d8;--raised:#f4f4f5;--hover:#f4f4f5;--sel:#e4e4e7;--primary:#18181b;--primary-fg:#fafafa;--blocked:#dc2626;--working:#b45309;--done:#16a34a;--link:#2563eb}
@media(prefers-color-scheme:dark){:root{--bg:#161618;--fg:#e4e4e7;--muted:#a1a1aa;--dim:#71717a;--border:#2a2a2e;--input:#3f3f46;--raised:#27272a;--hover:#222226;--sel:#303036;--primary:#fafafa;--primary-fg:#18181b;--blocked:#f87171;--working:#e5c07b;--done:#86d38a;--link:#7ab7ff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:13px/1.4 system-ui,-apple-system,sans-serif}
a{color:inherit}.grow{flex:1;min-width:0}.i{width:14px;height:14px;flex:none}.spin{animation:spin .9s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
.bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 20px;border-bottom:1px solid var(--border);position:sticky;top:0;background:var(--bg);z-index:1}
.bar h1{font-size:15px;font-weight:600;margin:0}.sub{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}
.warn{display:flex;align-items:center;gap:6px;min-width:0;font-size:11px;color:var(--working)}
main{display:flex;flex-direction:column;gap:2px;padding:0 12px 12px}
form{display:inline-flex;align-items:center;gap:6px;margin:0}
button,.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:28px;padding:0 10px;flex:none;border:1px solid transparent;border-radius:6px;background:transparent;color:var(--fg);font:500 12px system-ui,-apple-system,sans-serif;white-space:nowrap;text-decoration:none;cursor:pointer}
button:hover,.btn:hover{background:var(--hover)}.icon{width:28px;padding:0}
.primary,.rec{background:var(--primary);color:var(--primary-fg)}.primary:hover,.rec:hover{background:var(--primary);opacity:.9}
.outline{border-color:var(--input)}.secondary,.bl .btn{background:var(--raised)}.danger{background:var(--blocked);color:var(--bg)}.danger:hover{background:var(--blocked);opacity:.9}
input[type=text],textarea,select{height:28px;min-width:0;padding:0 8px;border:1px solid var(--input);border-radius:6px;background:var(--bg);color:inherit;font:12px system-ui,-apple-system,sans-serif}
input[type=text]{flex:1}textarea{display:block;width:100%;height:auto;padding:8px}input[type=radio],input[type=checkbox]{accent-color:var(--link);margin:0;flex:none}
.sec{display:flex;align-items:center;gap:6px;height:28px;margin-top:10px;padding:0 8px;font-size:12px;font-weight:500;color:var(--muted);list-style:none}.sec::-webkit-details-marker{display:none}
.sec .n{color:var(--dim)}summary.sec{cursor:pointer}details[open]>summary .chev{transform:rotate(90deg)}details.done>.row,details.done>.note{margin-top:2px}
.row{display:flex;align-items:center;gap:10px;min-width:0;padding:7px 8px;border-radius:6px}.row:hover{background:var(--hover)}.row.dense{min-height:30px;padding:0 8px}
.t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.two{display:flex;flex-direction:column;gap:1px;flex:1;min-width:0}.two .t{flex:none;font-weight:500}
.meta{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;color:var(--muted)}.dense>.meta{flex:none;max-width:240px}
.ref{width:48px;flex:none;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}a.ref{width:64px;color:var(--link);text-decoration:none}
.acts{display:flex;align-items:center;gap:4px;flex:none}.tone-blocked{color:var(--blocked)}.tone-working{color:var(--working)}.tone-done{color:var(--done)}.tone-idle{color:var(--dim)}
.note{margin:0;padding:4px 8px;font-size:12px;color:var(--dim)}.said{margin:0;padding:6px 8px;font-size:12px;color:var(--muted)}.bad{color:var(--blocked)}
.ask,.rq{display:flex;flex-direction:column;gap:6px;min-width:0}.ask{padding:6px 8px 6px 32px}.rq form{flex-wrap:wrap}.rq .note{padding:0;color:var(--muted)}
.cap{display:flex;gap:6px;align-items:center;font-size:11px;color:var(--muted)}.cap b{font-weight:500}code{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}.q{white-space:pre-wrap}
.foot{display:flex;align-items:center;gap:4px;flex-wrap:wrap;margin-top:10px;padding:0 8px;font-size:12px;color:var(--muted)}.foot span{margin-right:4px}
.chips{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:6px 12px;border-bottom:1px solid var(--border)}.caps{font-size:10.5px;font-weight:600;color:var(--muted)}
.chip{padding:3px 8px;border:1px solid transparent;border-radius:6px;background:var(--raised);font-size:11.5px;text-decoration:none}.chip.on{background:var(--sel);border-color:var(--fg)}
.sect{display:flex;flex-direction:column;gap:6px;padding:10px 16px;border-top:1px solid var(--border)}.sect h2{margin:0;font-size:13px;font-weight:500}.list{gap:2px;padding:8px}
.opt{display:flex;align-items:baseline;gap:8px;min-width:0;cursor:pointer}.opt .lb{width:140px;flex:none}.opt .hint{flex:1;min-width:0;font-size:12px;color:var(--muted)}.opt b{font-weight:500}
.list .opt{align-items:center;padding:7px 10px;border-radius:6px}.list .opt:hover{background:var(--hover)}.list .opt:has(:checked){background:var(--sel)}.list .ref{width:auto}
form.start{display:block}.line{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.pad{padding:12px 20px}.pad p{margin:0 0 10px}
@media(max-width:520px){.dense>.meta{display:none}.row.dense{padding:6px 8px}.t{white-space:normal}.bar{padding:10px 12px}.opt{flex-wrap:wrap}.opt .hint{flex-basis:100%;padding-left:21px}}
@media(pointer:coarse){body{font-size:15px}button,.btn{height:36px;padding:0 12px;font-size:14px}.icon{width:36px;padding:0}.row.dense{min-height:44px}.meta,.sub,.ref,.cap,code{font-size:12px}.sec,.note,.said,.foot,.opt .hint{font-size:13px}input[type=text],textarea,select{height:36px;font-size:16px}textarea{height:auto}.chip{padding:6px 10px;font-size:13px}}`;

export const layout = (title, body) =>
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title><style>${CSS}</style></head><body>${body}</body></html>`;
// The bar at the top of every page: the title, a small line beside it, and its buttons at the right (right is HTML).
const bar = (title, sub, right = "") => `<header class="bar"><h1>${esc(title)}</h1>${sub ? `<span class="sub">${esc(sub)}</span>` : ""}<span class="grow"></span>${right}</header>`;
const note = (text) => `<p class="note">${esc(text)}</p>`;
const out = (url, label) => (typeof url === "string" && url.startsWith("https://") ? `<a class="btn icon" href="${esc(url)}" target="_blank" rel="noreferrer" title="${esc(label)}" aria-label="${esc(label)}">${icon("external")}</a>` : "");

const CAPTION = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back" };
const hid = (id) => `<input type="hidden" name="id" value="${esc(id)}">`;

// One request under its row: the same things native Home shows (main.js requestBlock), as forms. Every answer is POST /answer with the request's id.
export function requestBlock(q) {
  const head = `<div class="cap"><b>${esc(CAPTION[q.kind] ?? q.kind)}</b>${q.tool ? ` <code>${esc(q.tool)}</code>` : ""}${q.note ? ` ${esc(q.note)}` : ""}</div>`;
  const box = (inner) => `<div class="rq">${head}${inner}</div>`;
  if (q.backend === "hermes") return box(`${q.questions.map((x) => `<div class="q">${esc(x.text)}</div>`).join("")}${note("Answer in your chat channel. A question or a permission prompt can also be answered in the agent's tab.")}`);
  const form = (inner) => `<form method="post" action="/answer">${hid(q.id)}${inner}</form>`;
  const one = q.questions.length === 1;
  let main;
  if (q.kind === "permission") {
    main = `${q.card?.command ? `<div><code>${esc(q.card.command)}</code></div>` : ""}${q.card?.why ? `<div>${esc(q.card.why)}</div>` : ""}${form(`<button class="primary" name="act" value="allow">Allow</button><button class="outline" name="act" value="deny">Deny</button><input type="text" name="message" placeholder="reason, if you deny">`)}`;
  } else if (one && !q.questions[0].multi) {
    const x = q.questions[0];
    main = `<div class="q">${esc(x.text)}</div>${form((q.choices[0] ?? []).map((label, j) => {
      const rec = q.recommended && q.actions?.[j] === q.recommended, hint = x.hints?.[j];
      return `<button class="${rec ? "rec" : "outline"}" name="pick" value="${esc(label)}"${hint ? ` title="${esc(hint)}"` : ""}>${esc(label)}</button>`;
    }).join(""))}`;
  } else {
    main = form(`${q.questions.map((x, i) => `<div class="q">${esc(x.text)}</div>${(q.choices[i] ?? []).map((label) => `<label class="opt"><input type="${x.multi ? "checkbox" : "radio"}" name="q${i}" value="${esc(label)}"> ${esc(label)}</label> `).join("")}`).join("")}<button class="primary">Answer</button>`);
  }
  const typed = q.kind !== "permission" && one ? form(`<input type="text" name="text" placeholder="${q.kind === "question" ? "or type an answer" : "or type what to change: it is sent back"}"><button>Send note</button>`) : "";
  return box(`${main}${typed}`);
}

// The page that asks before an answer that cannot be taken back. Nothing has run when it is drawn.
export const confirmPage = ({ text, action, fields, label, back }) =>
  layout("Confirm", `${bar("Confirm")}<div class="pad"><p>${esc(text)}</p><div class="line">${post(action, fields, label, "danger")}${link(back, "Cancel", "btn")}</div></div>`);

// Native Home opens this block with the row's Answer button. A page with no script shows it open.
export const askUnder = (lane, row) => (row.requests?.length ? `<div class="ask">${row.requests.map((q) => requestBlock(q)).join("")}</div>` : "");

function rowHtml(view, lane, row) {
  const acts = `<span class="acts">${view.actions ? view.actions(lane, row) : ""}${out(row.url, row.urlLabel ?? "Open on GitHub")}</span>`, under = view.under ? view.under(lane, row) : "";
  const glyph = row.tone === "working" ? icon("loader", "spin tone-working") : icon(row.icon ?? "circle", { blocked: "tone-blocked", done: "tone-done" }[row.tone] ?? "tone-idle");
  return row.dense
    ? `<div class="row dense"><span class="ref">${esc(row.ref ?? "")}</span><span class="t">${esc(row.title)}</span><span class="meta">${esc(row.meta)}</span>${acts}</div>${under}`
    : `<div class="row">${glyph}<span class="two"><span class="t">${esc(row.title)}</span><span class="meta">${esc(row.meta)}</span></span>${acts}</div>${under}`;
}

function laneHtml(view, lane) {
  const backlog = lane.key === "backlog", done = lane.key === "done";
  const count = backlog && lane.loading ? "" : `<span class="n">${esc(lane.count)}</span>`;
  const right = backlog && view.here ? `<span class="grow"></span>${link("/backlog?repo=" + encodeURIComponent(view.here.root), "Open backlog", "btn")}` : done ? `<span class="grow"></span>${icon("chevron-right", "chev")}` : "";
  const head = `<${done ? "summary" : "div"} class="sec"><span>${esc(lane.title)}</span>${count}${right}</${done ? "summary" : "div"}>`, rows = [];
  if (!lane.rows.length) {
    if (lane.key === "needs") rows.push(note(!view.loaded ? "Loading…" : view.errs.length ? `Can't tell: ${view.errs[0]}` : "All clear. Nothing is waiting on you."));
    else if (!backlog) rows.push(note("Nothing loaded. A source failed, see the warning above."));
  }
  if (backlog && lane.loading) rows.push(note("Loading…"));
  if (backlog && !lane.loading && !lane.rows.length) rows.push(note("No open issues."));
  rows.unshift(...lane.rows.map((row) => rowHtml(view, lane, row)));
  if (backlog && lane.count > lane.rows.length) rows.push(note(`${lane.count - lane.rows.length} more in the backlog`));
  return done ? `<details class="done">${head}${rows.join("")}</details>` : head + rows.join("");
}

const radio = (name, value, checked, label) => `<label class="opt"><input type="radio" name="${esc(name)}" value="${esc(value)}"${checked ? " checked" : ""}> ${label}</label>`;
const saidLine = (said) => (said ? `<p class="said${said.bad ? " bad" : ""}">${esc(said.text)}</p>` : "");
const pick = ([k, label, text], name, on) => radio(name, k, k === on, `<span class="lb">${esc(label)}</span><span class="hint">${esc(text)}</span>`);

// Start work as a page: the questions of native Home's Start dialog, one POST form. No repo: the list of repositories to pick from.
export function startPage(view) {
  const { repo, draft, issues, q = "", picked, kinds, def, offer, way, mode, said, repos = [] } = view;
  const home = link("/", "Cancel", "btn secondary");
  if (!repo) return layout("Start work", `${bar("Start work", "pick a repo", home)}${saidLine(said)}<div class="sect list" style="border:0"><p class="note">Which repository?</p>${repos.map((r) => `<a class="row" style="text-decoration:none" href="${esc("/start?repo=" + encodeURIComponent(r.root))}"><span class="t"><b>${esc(r.root.split("/").pop())}</b></span><span class="meta">${esc(r.root)}</span></a>`).join("")}</div>`);
  const name = repo.root.split("/").pop(), hid = (k, v) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`;
  let what, search = "";
  if (draft) what = `<div class="sect" style="border:0"><h2>${esc(humanize(draft.slug))}</h2><p class="note" style="padding:0">${esc(sandboxedLine({ draft }))}</p>${hid("draft", draft.slug)}</div>`;
  else {
    search = `<form method="get" action="/start" class="sect" style="border:0;flex-direction:row">${hid("repo", repo.root)}<input type="text" name="q" value="${esc(q)}" placeholder="search issues"><button class="secondary">Search</button></form>`;
    const fromIssue = !!picked || !!issues?.length;
    const list = issues === null ? note("gh unavailable — the backlog may be stale") : issues.map((i) => radio("issue", i.number, i.number === picked, `<span class="ref">#${esc(i.number)}</span><span class="t"><b>${esc(i.title)}</b></span>`)).join("");
    what = `<div class="sect">${radio("from", "issue", fromIssue, "<b>From an issue</b>")}</div><div class="sect list" style="border:0;padding-top:0">${list}</div>
<div class="sect">${radio("from", "scratch", !fromIssue, "<b>From scratch</b>")}<span class="hint note" style="padding:0">What is it? One line — this becomes the slug</span><div class="line"><input type="text" name="title" placeholder="title"></div><span class="hint note" style="padding:0">Anything the agent should know (optional)</span><textarea name="brief" rows="4" placeholder="brief"></textarea>
<label class="opt"><input type="checkbox" name="also"> Also open a GitHub issue</label></div>`;
  }
  const ways = WAYS.filter(([k]) => k !== "sandboxed" || offer).map((w) => pick(w, "way", way)).join("");
  const modes = MODES.map((m) => pick(m, "mode", mode)).join("");
  const agents = `<select name="agent" title="Run with another agent">${kinds.map((a) => `<option value="${esc(a.key)}"${a.key === def.key ? " selected" : ""}>${esc(a.name)}</option>`).join("")}</select>`;
  return layout(`Start work · ${name}`, `${bar("Start work", name)}${saidLine(said)}${search}
<form method="post" action="/start" class="start">${hid("repo", repo.root)}${what}<div class="sect"><h2>${esc(WHERE)}</h2>${ways}</div><div class="sect"><h2>${esc(MODE_Q)}</h2>${modes}</div><div class="sect line" style="flex-direction:row"><span class="grow"></span>${home}${agents}<button class="primary">Start</button></div></form>`);
}

// The Backlog view: every open issue of one repository, with search, label chips and Start.
export function backlogPage({ here, issues, shown, picked, q, up, now, stale = false }) {
  const name = here.root.split("/").pop(), hid = (k, v) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`;
  const href = (labels) => "/backlog?" + [["repo", here.root], ...(q ? [["q", q]] : []), ...labels.map((l) => ["label", l])].map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  const chips = labelCounts(issues).map(([n, c]) => link(href(picked.includes(n) ? picked.filter((p) => p !== n) : [...picked, n]), `${n} ${c}`, picked.includes(n) ? "chip on" : "chip")).join(" ");
  const rows = shown.map((i) => {
    const r = backlogRow(i, now), ok = typeof r.url === "string" && r.url.startsWith("https://");
    const ref = ok ? `<a class="ref" href="${esc(r.url)}" target="_blank" rel="noreferrer">${esc(r.ref)} ↗</a>` : `<span class="ref">${esc(r.ref)}</span>`;
    const start = up ? " " + link(`/start?repo=${encodeURIComponent(here.root)}&issue=${i.number}`, pausedBranch(i) !== null ? "Resume" : "Start", "btn") : "";
    return `<div class="row">${ref}<span class="two"><span class="t">${esc(r.title)}</span><span class="meta">${esc(r.meta)}</span></span><span class="acts">${start}</span></div>`;
  }).join("");
  const empty = !issues.length ? note("No open issues.") : !shown.length ? note("No issue matches.") : "";
  const search = `<form method="get" action="/backlog" style="flex:0 1 300px;min-width:140px">${hid("repo", here.root)}${picked.map((l) => hid("label", l)).join("")}<input type="text" name="q" value="${esc(q)}" placeholder="search issues"><button class="secondary">Search</button></form>`;
  return layout(`Backlog · ${name}`, `${bar("Backlog", name, search + link("/", "Home", "btn secondary"))}
${chips ? `<div class="chips"><span class="caps">LABELS</span>${chips}</div>` : ""}<main class="bl" style="padding-top:10px">${stale ? note("gh unavailable — the backlog may be stale") : ""}${rows}${empty}</main>`);
}

export function homePage(view) {
  const { here, repos = [], said } = view, warns = [...view.errs, ...view.musterErrs];
  const warn = !warns.length ? "" : `<span class="warn" title="${esc(warns.join(" · "))}">${icon("triangle-alert")}<span class="t">${esc(warns.length === 1 ? warns[0] : `${warns.length} sources are stale`)}</span></span>`;
  const start = view.up ? `<a href="${esc("/start" + (here ? "?repo=" + encodeURIComponent(here.root) : ""))}" class="btn primary">${icon("plus")}Start work</a>` : "";
  const names = (to) => repos.map((r) => link(to + encodeURIComponent(r.root), r.root.split("/").pop(), "btn")).join("");
  const body = [
    bar("Forge", "", warn + post("/refresh", { repo: here?.root ?? "" }, "Refresh", "icon", icon("refresh-cw")) + start),
    "<main>",
    saidLine(said),
    view.refreshing ? `<p class="note">Showing the last data. New data is loading. ${link(here ? "/?repo=" + encodeURIComponent(here.root) : "/", "Reload")}</p>` : "",
    view.up ? "" : note("No multiplexer answers on this machine. Buttons that start an agent are hidden."),
    ...view.lanes.map((lane) => laneHtml(view, lane)),
    repos.length ? `<div class="foot"><span>Backlogs</span>${names("/backlog?repo=")}</div>` : "",
    repos.length > 1 ? `<div class="foot" style="margin-top:0"><span>Home shows</span>${names("/?repo=")}</div>` : "",
    "</main>",
  ];
  return layout("Forge", body.join(""));
}

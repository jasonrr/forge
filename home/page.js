// Web Home's HTML: the loader core's lanes as one server-made page that fits a phone. No script: every button is a form.
import { WHERE, WAYS, MODE_Q, MODES, sandboxedLine, humanize, backlogRow, labelCounts, pausedBranch } from "../herdr/mods/forge/model.js";
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

export const link = (href, label, cls = "") => `<a href="${esc(href)}"${cls ? ` class="${esc(cls)}"` : ""}>${esc(label)}</a>`;

export const post = (action, fields, label, cls = "") =>
  `<form method="post" action="${esc(action)}">${Object.entries(fields).map(([k, v]) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`).join("")}<button${cls ? ` class="${esc(cls)}"` : ""}>${esc(label)}</button></form>`;

export const matchQ = (issue, q) => {
  const n = String(q ?? "").toLowerCase();
  return !n || String(issue.title ?? "").toLowerCase().includes(n) || `#${issue.number}`.includes(n);
};

const CSS = `:root{color-scheme:light dark;font-family:system-ui,-apple-system,sans-serif}
body{margin:0 auto;max-width:720px;padding:12px;line-height:1.4}
header{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header h1{font-size:1.2em;margin:0;flex:1}
form{display:inline}form.start{display:block}button,.btn{min-height:40px;padding:0 14px;font:inherit;border-radius:8px;border:1px solid #8886;background:transparent;color:inherit;cursor:pointer}
h2{font-size:.8em;letter-spacing:.06em;text-transform:uppercase;opacity:.7;margin:20px 0 6px}
.row{padding:8px 0;border-bottom:1px solid #8883}.meta{opacity:.7;font-size:.9em}.ref{font-family:ui-monospace,monospace;opacity:.7}
.note,.said{opacity:.8;margin:6px 0}.bad,.warn{color:#c33}a{color:inherit}
.chip{display:inline-block;padding:2px 10px;margin:2px;border:1px solid #8886;border-radius:12px;text-decoration:none}.chip.on{font-weight:700;border-color:currentColor}.q{white-space:pre-wrap;margin:6px 0}.rec{font-weight:700}.tone-blocked{color:#c33}.tone-working{color:#c80}.tone-done{color:#393}summary{cursor:pointer}summary h2{display:inline}`;

export const layout = (title, body) =>
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title><style>${CSS}</style></head><body>${body}</body></html>`;

const MARK = { blocked: "●", working: "◐", done: "✓" };
const note = (text) => `<p class="note">${esc(text)}</p>`;

const CAPTION = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back" };
const hid = (id) => `<input type="hidden" name="id" value="${esc(id)}">`;

// One request under its row: the same things native Home shows (main.js requestBlock), as forms. Every answer is POST /answer with the request's id.
export function requestBlock(q) {
  const head = `<div class="meta"><b>${esc(CAPTION[q.kind] ?? q.kind)}</b>${q.tool ? ` <code>${esc(q.tool)}</code>` : ""}${q.note ? ` ${esc(q.note)}` : ""}</div>`;
  if (q.backend === "hermes") return `${head}${q.questions.map((x) => `<div class="q">${esc(x.text)}</div>`).join("")}${note("Answer in your chat channel. A question or a permission prompt can also be answered in the agent's tab.")}`;
  const form = (inner) => `<form method="post" action="/answer">${hid(q.id)}${inner}</form>`;
  const one = q.questions.length === 1;
  let main;
  if (q.kind === "permission") {
    main = `${q.card?.command ? `<div><code>${esc(q.card.command)}</code></div>` : ""}${q.card?.why ? `<div>${esc(q.card.why)}</div>` : ""}${form(`<input type="text" name="message" placeholder="reason, if you deny"><button name="act" value="allow">Allow</button><button name="act" value="deny">Deny</button>`)}`;
  } else if (one && !q.questions[0].multi) {
    const x = q.questions[0];
    main = `<div class="q">${esc(x.text)}</div>${form((q.choices[0] ?? []).map((label, j) => {
      const rec = q.recommended && q.actions?.[j] === q.recommended, hint = x.hints?.[j];
      return `<button${rec ? ' class="rec"' : ""} name="pick" value="${esc(label)}"${hint ? ` title="${esc(hint)}"` : ""}>${esc(label)}${rec ? " *" : ""}</button>`;
    }).join(""))}`;
  } else {
    main = form(`${q.questions.map((x, i) => `<div class="q">${esc(x.text)}</div>${(q.choices[i] ?? []).map((label) => `<label><input type="${x.multi ? "checkbox" : "radio"}" name="q${i}" value="${esc(label)}"> ${esc(label)}</label> `).join("")}`).join("")}<button>Answer</button>`);
  }
  const typed = q.kind !== "permission" && one ? form(`<input type="text" name="text" placeholder="${q.kind === "question" ? "or type an answer" : "or type what to change: it is sent back"}"><button>Send note</button>`) : "";
  return `${head}${main}${typed}`;
}

// The page that asks before an answer that cannot be taken back. Nothing has run when it is drawn.
export const confirmPage = ({ text, action, fields, label, back }) =>
  layout("Confirm", `<p>${esc(text)}</p>${post(action, fields, label)} ${link(back, "Cancel")}`);

export const askUnder = (lane, row) => (row.requests?.length ? `<details open><summary>Answer</summary>${row.requests.map((q) => requestBlock(q)).join("")}</details>` : "");

function rowHtml(view, lane, row) {
  const url = typeof row.url === "string" && row.url.startsWith("https://") ? ` <a href="${esc(row.url)}" target="_blank" rel="noreferrer">${esc(row.urlLabel ?? "GitHub")}</a>` : "";
  const actions = view.actions ? view.actions(lane, row) : "", under = view.under ? view.under(lane, row) : "";
  const text = row.dense
    ? `${row.ref ? `<span class="ref">${esc(row.ref)}</span> ` : ""}${esc(row.title)} <span class="meta">${esc(row.meta)}</span>`
    : `<span class="tone-${esc(row.tone)}">${MARK[row.tone] ?? "○"}</span> ${esc(row.title)}<div class="meta">${esc(row.meta)}</div>`;
  return `<div class="row">${text}${url}${actions}${under}</div>`;
}

function laneHtml(view, lane) {
  const count = lane.key === "backlog" && lane.loading ? "" : ` (${esc(lane.count)})`;
  const head = `<h2>${esc(lane.title)}${count}${lane.key === "backlog" && view.here ? " " + link("/backlog?repo=" + encodeURIComponent(view.here.root), "Open backlog →") : ""}</h2>`, out = [];
  if (!lane.rows.length) {
    if (lane.key === "needs") out.push(note(!view.loaded ? "Loading…" : view.errs.length ? `Can't tell: ${view.errs[0]}` : "All clear. Nothing is waiting on you."));
    else if (lane.key !== "backlog") out.push(note("Nothing loaded. A source failed, see the warning above."));
  }
  if (lane.key === "backlog" && lane.loading) out.push(note("Loading…"));
  if (lane.key === "backlog" && !lane.loading && !lane.rows.length) out.push(note("No open issues."));
  out.unshift(...lane.rows.map((row) => rowHtml(view, lane, row)));
  if (lane.key === "backlog" && lane.count > lane.rows.length) out.push(note(`${lane.count - lane.rows.length} more in the backlog`));
  return lane.key === "done" ? `<details><summary>${head}</summary>${out.join("")}</details>` : `<section>${head}${out.join("")}</section>`;
}

const radio = (name, value, checked, label) => `<label><input type="radio" name="${esc(name)}" value="${esc(value)}"${checked ? " checked" : ""}> ${label}</label>`;
const saidLine = (said) => (said ? `<p class="said${said.bad ? " bad" : ""}">${esc(said.text)}</p>` : "");

// Start work as a page: the questions of native Home's Start dialog, one POST form. No repo: the list of repositories to pick from.
export function startPage(view) {
  const { repo, draft, issues, q = "", picked, kinds, def, offer, way, mode, said, repos = [] } = view;
  const back = link("/", "← Home");
  if (!repo) return layout("Start work", `${back}${saidLine(said)}<p>Which repository?</p>${repos.map((r) => `<p>${link("/start?repo=" + encodeURIComponent(r.root), r.root)}</p>`).join("")}`);
  const name = repo.root.split("/").pop(), hid = (k, v) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`;
  let what, search = "";
  if (draft) what = `<p><b>${esc(humanize(draft.slug))}</b></p><p class="note">${esc(sandboxedLine({ draft }))}</p>${hid("draft", draft.slug)}`;
  else {
    search = `<form method="get" action="/start">${hid("repo", repo.root)}<input type="text" name="q" value="${esc(q)}" placeholder="search issues"><button>Search</button></form>`;
    const fromIssue = !!picked || !!issues?.length;
    const list = issues === null ? note("gh unavailable — the backlog may be stale") : issues.map((i) => `<div>${radio("issue", i.number, i.number === picked, `#${esc(i.number)} ${esc(i.title)}`)}</div>`).join("");
    what = `<p>${radio("from", "issue", fromIssue, "<b>From an issue</b>")}</p>${list}
<p>${radio("from", "scratch", !fromIssue, "<b>From scratch</b>")}</p><p><input type="text" name="title" placeholder="title"></p><p><textarea name="brief" rows="4" placeholder="brief"></textarea></p>
<p><label><input type="checkbox" name="also"> Also open a GitHub issue</label></p>`;
  }
  const ways = WAYS.filter(([k]) => k !== "sandboxed" || offer).map(([k, label, text]) => `<div>${radio("way", k, k === way, `<b>${esc(label)}</b> ${esc(text)}`)}</div>`).join("");
  const modes = MODES.map(([k, label, text]) => `<div>${radio("mode", k, k === mode, `<b>${esc(label)}</b> ${esc(text)}`)}</div>`).join("");
  const agents = `<select name="agent">${kinds.map((a) => `<option value="${esc(a.key)}"${a.key === def.key ? " selected" : ""}>${esc(a.name)}</option>`).join("")}</select>`;
  return layout(`Start work · ${name}`, `${back}<h1>Start work · ${esc(name)}</h1>${saidLine(said)}${search}
<form method="post" action="/start" class="start">${hid("repo", repo.root)}${what}<h2>${esc(WHERE)}</h2>${ways}<h2>${esc(MODE_Q)}</h2>${modes}<p>${agents} <button>Start</button></p></form>`);
}

// The Backlog view: every open issue of one repository, with search, label chips and Start.
export function backlogPage({ here, issues, shown, picked, q, up, now, stale = false }) {
  const name = here.root.split("/").pop(), hid = (k, v) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`;
  const href = (labels) => "/backlog?" + [["repo", here.root], ...(q ? [["q", q]] : []), ...labels.map((l) => ["label", l])].map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  const chips = labelCounts(issues).map(([n, c]) => link(href(picked.includes(n) ? picked.filter((p) => p !== n) : [...picked, n]), `${n} ${c}`, picked.includes(n) ? "chip on" : "chip")).join(" ");
  const rows = shown.map((i) => {
    const r = backlogRow(i, now), url = typeof r.url === "string" && r.url.startsWith("https://") ? ` <a href="${esc(r.url)}" target="_blank" rel="noreferrer">GitHub</a>` : "";
    const start = up ? " " + link(`/start?repo=${encodeURIComponent(here.root)}&issue=${i.number}`, pausedBranch(i) !== null ? "Resume" : "Start", "btn") : "";
    return `<div class="row"><span class="ref">${esc(r.ref)}</span> ${esc(r.title)} <span class="meta">${esc(r.meta)}</span>${url}${start}</div>`;
  }).join("");
  const empty = !issues.length ? note("No open issues.") : !shown.length ? note("No issue matches.") : "";
  return layout(`Backlog · ${name}`, `${link("/", "← Home")}<h1>Backlog · ${esc(name)}</h1>
<form method="get" action="/backlog">${hid("repo", here.root)}${picked.map((l) => hid("label", l)).join("")}<input type="text" name="q" value="${esc(q)}" placeholder="search issues"><button>Search</button></form>
${stale ? note("gh unavailable — the backlog may be stale") : ""}<p>${chips}</p>${rows}${empty}`);
}

export function homePage(view) {
  const { here, repos = [], said } = view, warns = [...view.errs, ...view.musterErrs];
  const warn = !warns.length ? "" : warns.length === 1 ? `<span class="warn">⚠ ${esc(warns[0])}</span>` : `<span class="warn" title="${esc(warns.join(" · "))}">⚠ ${warns.length} sources are stale</span>`;
  const body = [
    `<header><h1>Forge</h1>${warn}${view.up ? link("/start" + (here ? "?repo=" + encodeURIComponent(here.root) : ""), "Start work", "btn") : ""}${post("/refresh", { repo: here?.root ?? "" }, "↻ Refresh")}</header>`,
    saidLine(said),
    view.refreshing ? `<p class="note">Showing the last data. New data is loading. ${link(here ? "/?repo=" + encodeURIComponent(here.root) : "/", "Reload")}</p>` : "",
    view.up ? "" : note("No multiplexer answers on this machine. Buttons that start an agent are hidden."),
    ...view.lanes.map((lane) => laneHtml(view, lane)),
    repos.length > 1 ? `<p class="note">Repositories ${repos.map((r) => link("/?repo=" + encodeURIComponent(r.root), r.root.split("/").pop()) + " " + link("/backlog?repo=" + encodeURIComponent(r.root), "backlog")).join(" ")}</p>` : "",
  ];
  return layout("Forge", body.join(""));
}

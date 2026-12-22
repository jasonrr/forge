// Home's components: props in, htm vnodes out, no hook. CSS (page.js), the keys and layout-check.mjs read the classes and names.
// A field a person can change gets its first state by defaultChecked or defaultValue, never checked or value: Preact would write those over what the person picked or typed.
import { html } from "../vendor/htm-preact.mjs";
import { ICONS, SVG_ATTRS } from "./icons.js";
import { hrefOf, CODE_CHANGED, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, needsMe, VIEWS, placeHref, toView, toRepo, toGroup, toNeeds, filterOf, talliesOf, countOf, screenOf, startOff, headOf, needsSay } from "./logic.js";
import { Chat } from "./chat.js";

const NO_MULTIPLEXER = "No multiplexer answers on this machine. Buttons that start an agent are hidden.";

// Icon and Markdown are the only places that set HTML: an icon is ours, and the server made a question's html and a problem card's parts safe (markdown.js).
const SVG = Object.fromEntries([...SVG_ATTRS.matchAll(/([\w-]+)="([^"]*)"/g)].map(([, k, v]) => [k, v]));
export const Icon = ({ name, cls = "" }) => html`<svg class=${"i" + (cls ? " " + cls : "")} aria-hidden="true" ...${SVG} dangerouslySetInnerHTML=${{ __html: ICONS[name] }}></svg>`;
export const Markdown = ({ tag, cls, text }) => html`<${tag} class=${cls} dangerouslySetInnerHTML=${{ __html: text }}></${tag}>`;

const Note = ({ text }) => html`<p class="note">${text}</p>`;
// One hidden input for each value: a multi-select sends a list.
const Hidden = ({ fields }) => Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => html`<input type="hidden" name=${k} value=${x ?? ""} />`));
const Post = ({ action, fields, children }) => html`<form method="post" action=${action}><${Hidden} fields=${fields} />${children}</form>`;

// rows: home.picks of the row's own repository.
export const PickMenu = ({ rows }) => html`<details class="menu pick"><summary class="btn icon" title="Run with another agent or model" aria-label="Run with another agent or model"><${Icon} name="chevron-down" /></summary><div class="pop down r grid">${rows.map((a) => html`<b>${a.name}</b><span>${a.models.map((m) => html`<button name="pick" value=${m.value}>${m.label}</button>`)}${a.models.length > 1 ? null : html`<i>${a.why}</i>`}</span>`)}</div></details>`;

const Out = ({ url, label }) => (url ? html`<a class="btn icon" href=${url} target="_blank" rel="noreferrer" title=${label} aria-label=${label}><${Icon} name="external" /></a>` : null);

const withRepo = (fields, repo) => ({ ...fields, repo: fields.repo ?? repo });
// you: the card waits for the person, so its first button is the yellow one.
export const Acts = ({ row, picks = [], repo = "", you = false }) => {
  const first = you ? row.acts.find((a) => !a.done && !a.nokey) : null;
  return html`<span class="acts">${row.acts.map((a) => {
    const cls = [a.cls, a.nokey && "nokey", a === first && "you"].filter(Boolean).join(" ") || null;
    return a.done ? a.label : a.href ? html`<a key=${a.label} href=${a.href} class=${cls}>${a.label}</a>`
      : html`<${Post} key=${a.label} action=${a.focus ? "/focus" : a.post} fields=${withRepo(a.focus ?? a.fields, repo)}><button class=${cls}>${a.label}</button>${a.pick ? html`<${PickMenu} rows=${picks} />` : null}</${Post}>`;
  })}<${Out} url=${row.url} label=${row.urlLabel} /></span>`;
};

// Deny is first: Enter in the reason box presses the form's first button. The CSS (.rq) draws Allow before it.
const AllowDeny = () => html`<button class="outline" name="act" value="deny">Deny</button><button class="primary" name="act" value="allow">Allow</button><input type="text" name="message" placeholder="reason, if you deny" />`;

// The keys inside hold a picked radio or a typed line to its own question and choice: a new question never inherits them.
const Request = ({ q, place }) => {
  const fields = { id: q.id, ...place }, only = q.questions.length === 1 && !q.questions[0].multi ? q.questions[0] : null, k = q.cleanup;
  const main = q.permission
    ? html`${q.permission.command ? html`<div><code>${q.permission.command}</code></div>` : null}${q.permission.why ? html`<div>${q.permission.why}</div>` : null}<${Post} action="/answer" fields=${fields}><${AllowDeny} /></${Post}>`
    : only
    ? html`<${Markdown} tag="div" cls="q" text=${only.html} /><${Post} action="/answer" fields=${fields}>${only.choices.map((c) => c.href
      ? html`<a key=${c.label} class=${"btn " + (c.rec ? "rec" : "outline")} href=${c.href} title=${c.hint || null}>${c.label}</a>`
      : html`<button key=${c.label} class=${c.rec ? "rec" : "outline"} name="pick" value=${c.label} title=${c.hint || null} disabled=${c.disabled}>${c.label}</button>`)}</${Post}>${only.choices.map((c) => (c.hint ? html`<p class="hints"><b>${c.label}</b>: ${c.hint}</p>` : null))}`
    : html`<${Post} action="/answer" fields=${fields}><div class="qs">${q.questions.map((x, i) => html`<fieldset class="qb" key=${i + x.html}><${Markdown} tag="legend" cls="q" text=${x.html} />${x.choices.map((c) => html`<label class="opt" key=${c.label}><input type=${x.multi ? "checkbox" : "radio"} name=${"q" + i} value=${c.label} /><span>${c.label}${c.hint ? html`<small class="hint">${c.hint}</small>` : null}</span></label>`)}</fieldset>`)}<div class="line"><span class="grow"></span><button class="primary">Answer</button></div></div></${Post}>`;
  return html`<div class="rq"><div class="cap"><b>${q.caption}</b>${q.tool ? html` <code>${q.tool}</code>` : null}${q.note ? " " + q.note : null}</div>${main}${k
    ? html`${k.worktree ? html`<div>Folder: <code>${k.worktree}</code></div>` : null}${k.workspace ? html`<div>Workspace: <code>${k.workspace}</code></div>` : null}<p>${k.guidance}</p>` : null}${q.typed
    ? html`<${Post} action="/answer" fields=${fields}><input type="text" name="text" placeholder=${q.typed} /><button>Send note</button></${Post}>` : null}</div>`;
};

const Question = ({ text, children }) => html`<fieldset class="qb"><legend class="q">${text}</legend>${children}</fieldset>`;
const ReplyText = () => html`<input type="text" name="text" placeholder="message to the agent" /><button>Send</button>`;

// What a row asks: its open requests, else the command its agent wants approved, else the Reply box. An approval and a Reply are keyed by their run and the id they answer.
// place: the fields that say where a tap comes back to: Home's repository, or a track's { repo, track, tab }.
// unfold: the Reply box is open from the start, as in an open row.
export const Ask = ({ ask, repo = "", place = { repo }, unfold = false }) => {
  const { requests, approve, reply, noReply } = ask ?? {};
  if (requests) return html`<div class="ask">${requests.map((q) => html`<${Request} key=${q.id} q=${q} place=${place} />`)}</div>`;
  if (approve) return html`<div class="ask" key=${approve.card + ":" + approve.id}><div class="rq"><div class="cap"><b>Permission</b></div><div><code>${approve.text}</code></div><${Post} action="/approve" fields=${{ card: approve.card, expect: approve.id, ...place }}><${AllowDeny} /></${Post}></div></div>`;
  if (noReply) return html`<div class="ask" key=${noReply.card + ":off"}><button class="btn" disabled title=${noReply.why}>Reply</button><p class="hints">${noReply.why}</p></div>`;
  if (!reply) return null;
  const { questions } = reply, fields = { card: reply.card, ...place, expectAsk: reply.expectAsk };
  if (!questions.length) return html`<details class="reply" key=${reply.card + ":" + reply.expectAsk} open=${unfold || null}><summary class="btn">Reply</summary><${Post} action="/reply" fields=${fields}><${ReplyText} /></${Post}></details>`;
  const [one] = questions;
  return html`<div class="ask" key=${reply.card + ":" + reply.expectAsk}><div class="rq">${questions.length === 1
    ? html`<${Question} text=${one.text}>${one.options.length ? html`<${Post} action="/reply" fields=${fields}>${one.options.map((o) => html`<button name="text" value=${one.text + " " + o}>${o}</button>`)}</${Post}>` : null}</${Question}>`
    : html`<${Post} action="/reply" fields=${fields}><div class="qs">${questions.map((x, i) => html`<${Question} text=${x.text}>${x.options.length
      ? x.options.map((o, j) => html`<label class="opt"><input type="radio" name=${"q" + i} value=${j} required /><span>${o}</span></label>`)
      : html`<input type="text" name=${"q" + i} aria-label=${x.text} required />`}</${Question}>`)}<div class="line"><button class="primary">Send answers</button></div></div></${Post}>`}<${Post} action="/reply" fields=${fields}><${ReplyText} /></${Post}></div></div>`;
};

const Fact = ({ f }) => html`<span class=${"fact" + (f.tone ? " t-" + f.tone : "")}>${f.progress ? html`<span class="mini">${Array.from({ length: f.progress.total }, (_, i) => html`<i class=${i < f.progress.done ? "d" : i === f.progress.done ? "n" : null}></i>`)}</span>` : null}${f.text}</span>`;

// A problem card's text: the parts with no label as lines, then one row per handoff label. Each html is the server's (cardParts in page.js).
const Parts = ({ parts }) => { const said = parts.filter((p) => !p.label), named = parts.filter((p) => p.label);
  return html`${said.map((p, i) => html`<${Markdown} key=${i} tag="div" cls="why q" text=${p.html} />`)}${named.length ? html`<dl class="rkv hand">${named.map((p) => html`<dt key=${"t" + p.label}>${p.label}</dt><${Markdown} key=${"d" + p.label} tag="dd" cls="q" text=${p.html} />`)}</dl>` : null}`; };

export const Row = ({ row, picks, repo = "" }) => {
  const { card } = row, you = card?.tone === "you", asks = row.ask ? html`<${Ask} ask=${row.ask} repo=${repo} />` : null;
  const acts = html`<${Acts} row=${row} picks=${picks} repo=${repo} you=${you} />`, deliveries = row.deliveries.map((text) => html`<${Note} text=${text} />`);
  const title = row.href ? html`<a href=${row.href} class="t">${row.title}</a>` : html`<span class="t">${row.title}</span>`;
  if (card) {
    const reply = !!row.ask?.reply && !row.ask.reply.questions.length; // a plain Reply box stands beside the buttons; anything else goes under the card
    return html`<article class=${"wcard t-" + card.tone} data-row=${row.key} data-lane=${row.lane}><div class="wtop"><div class="wbody"><span class="rtone">${card.label}</span>${card.phase ? html` <span class="meta">${card.phase}</span>` : null}<h3>${title}</h3>${card.text ? html`<p class="why">${card.text}</p>` : null}${card.parts ? html`<${Parts} parts=${card.parts} />` : null}${deliveries}${card.facts.length ? html`<div class="facts">${card.facts.map((f) => html`<${Fact} f=${f} />`)}</div>` : null}</div>${reply ? asks : null}${acts}</div>${asks && !reply ? html`<div class="wask">${asks}</div>` : null}</article>`;
  }
  const glyph = row.tone === "working" ? html`<${Icon} name="loader" cls="spin tone-working" />` : html`<${Icon} name=${row.icon} cls=${{ blocked: "tone-blocked", done: "tone-done" }[row.tone] ?? "tone-idle"} />`;
  return html`${row.dense
    ? html`<div class="row dense" data-row=${row.key} data-lane=${row.lane}><span class="ref">${row.ref}</span>${title}<span class="meta">${row.meta}</span>${acts}</div>`
    : html`<div class="row" data-row=${row.key} data-lane=${row.lane}>${glyph}<span class="two">${title}<span class="meta">${row.meta}</span></span>${acts}</div>`}${deliveries}${asks}`;
};

// --- The list views. Class names start with h; their CSS is the last part of page.js. ---
// The one button of a row (buttonOf in logic.js). data-do: what Enter presses. A button that opens the row has data-open, the row's key (main.js).
const RowButton = ({ button: b, row }) => {
  const cls = "hb " + (row.t.status.group === "needs" ? "pri" : row.t.status.group === "stuck" ? "key" : "flat");
  return b.kind === "post" ? html`<${Post} action=${b.action} fields=${b.fields}><button class=${cls} name=${b.name} value=${b.value} title=${b.value ?? b.label} data-do>${b.label}</button></${Post}>`
    : b.kind === "link" ? html`<a class=${cls} href=${b.href} title=${b.label} data-do>${b.label}</a>`
    : b.kind === "off" ? html`<button type="button" class="hb flat" disabled title=${b.why}>${b.label}</button>`
    : html`<button type="button" class=${cls} data-open=${row.key} aria-expanded="false" title=${b.label} data-do>${b.label}</button>`;
};
// The six phases as lamps: done, now (in the colour of the row's status) and to come.
const Lamps = ({ t: { phase, status } }) => (phase ? html`<span class="hph" role="img" aria-label=${phase.word} title=${phase.word}>${Array.from({ length: 6 }, (_, i) => html`<i class=${i < phase.at ? "dn" : i === phase.at ? "now g-" + status.group : null}></i>`)}</span>` : html`<span class="hph"></span>`);
const Trace = ({ activity, bars }) => { const { width, paths } = traceOf(activity, bars); return html`<svg class=${"htr b" + bars} viewBox=${"0 0 " + width + " 20"} width=${width} height="20" aria-hidden="true">${paths.map(([k, d]) => html`<path key=${k} class=${"x-" + k} d=${d} />`)}</svg>`; };
const sum = (list) => list.reduce((a, b) => a + b, 0), many = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const activitySays = (a) => (a ? `Last 2 hours: ${many(sum(a.tools), "tool")}, ${sum(a.failed)} failed, ${many(sum(a.commits), "commit")}` : "No activity in the last 2 hours");
// An answer that did not arrive (deliveries): said on the closed row, with its words.
const Undelivered = ({ texts }) => (texts.length ? html`<span class="hdl" title=${texts.join(" · ")}><${Icon} name="triangle-alert" /><span>${texts.join(" · ")}</span></span>` : null);
const CHECKED = { passed: "passed", failed: "failed", running: "running" };

// A track as one row. picks: home.picks of its repository. repo: the one its taps come back to. status: grouped by status, so the row names its repository. open: its open part is drawn, today's Ask and Acts.
export const ListRow = ({ row, picks, repo = "", status = false, open = false, now }) => {
  const { t } = row, { button, more } = buttonOf(row, repo), icon = status ? null : iconOf(row), where = whereOf(t), group = t.status.group, say = open && t.line && !row.card?.parts;
  const title = row.href ? html`<a class="htt" href=${row.href}>${row.title}</a>` : html`<span class="htt">${row.title}</span>`;
  const pr = () => (t.pr ? html`#${t.pr.number} <i class=${"c-" + t.pr.checks} title=${t.pr.draft && CHECKED[t.pr.checks] ? "draft, checks " + CHECKED[t.pr.checks] : null}>${t.pr.draft ? "draft" : CHECKED[t.pr.checks] ?? ""}</i>` : null), quiet = !row.deliveries.length;
  return html`<li class=${"hrow g-" + group + (status ? " hst" : "") + (open ? " hon" : "")} data-row=${row.key} data-lane=${row.lane}>${icon && icon !== "s-work" ? html`<${Icon} name=${icon} cls="hgl" />` : html`<span class="hgl"></span>`}
<div class="htc">${title}<div class="hsb">${status && t.repo ? html`<span class="hrn">${t.repo.label}</span>` : null}${row.url ? html`<a class="hpl" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel}>${pr() ?? "Link ↗"}</a>` : null}<${Undelivered} texts=${row.deliveries} />${quiet && !status && t.branch ? html`<span class="hbr">${t.branch}</span>` : null}${quiet ? html`<span class="hnt">${t.line.split("\n")[0]}</span>` : null}</div></div>
<${Lamps} t=${t} /><span class="hpw">${phaseWord(t.phase)}</span><span class="hpn">${t.plan ? t.plan.done + "/" + t.plan.total : ""}</span><span class="hac" role="img" aria-label=${activitySays(t.activity)} title=${activitySays(t.activity)}><${Trace} activity=${t.activity} bars=${1} /><${Trace} activity=${t.activity} bars=${2} /></span>
<span class="hmeta"><span class="hc k-is">${t.issue ? "#" + t.issue : ""}</span><span class="hc k-ru">${where.place ? html`${where.place} <i>${where.model}</i>` : null}</span>${row.url ? html`<a class="hc k-pr" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel} data-out>${pr() ?? "Link ↗"}</a>` : html`<span class="hc k-pr">${pr()}</span>`}<span class="hc k-la">${ago(t.last, now)}</span></span>
<span class="hact">${button && (!open || button.keep) ? html`<${RowButton} button=${button} row=${row} />` : null}${more || open ? html`<button type="button" class="hmore" data-open=${row.key} aria-expanded=${open ? "true" : "false"} aria-label=${(open ? "Close " : "More for ") + row.title}><${Icon} name="chevron-down" /></button>` : null}</span>${open
    ? html`<div class="hopen" tabindex="-1" role="group" aria-label=${"More for " + row.title}>${say ? html`<p class="why">${t.line}</p>` : null}${row.card?.parts ? html`<${Parts} parts=${row.card.parts} />` : null}${row.deliveries.map((text) => html`<${Note} text=${text} />`)}${row.ask ? html`<${Ask} ask=${row.ask} repo=${repo} unfold=${true} />` : null}<${Acts} row=${row} picks=${picks} repo=${repo} you=${needsMe(row) && !row.ask} /></div>` : null}</li>`;
};

// One issue of the Backlog, and one track that is done. ListRow draws a track of Home.
const IssueRow = ({ row: r, root, off }) => { const href = hrefOf({ page: "start", params: { repo: root, issue: r.number } }), label = r.start === "Resume" ? "Resume" : "Start work";
  return html`<li class="hrow2 his" data-row=${"issue:" + root + "#" + r.number} data-lane="backlog" data-text=${r.text}>${r.url ? html`<a class="hc" href=${r.url} target="_blank" rel="noreferrer" title="Open on GitHub" data-out>${r.ref}</a>` : html`<span class="hc">${r.ref}</span>`}<span class="hin"><span>${r.title}</span>${r.sub ? html`<span class="hsb2">${r.sub}</span>` : null}</span><span class="hc hif">${[...r.labels, r.from, r.by, r.age].filter(Boolean).join(" · ")}</span>${off ? html`<button type="button" class="hb flat" disabled title=${off}>${label}</button>` : html`<a class="hb flat" href=${href} data-do>${label}</a>`}</li>`; };
const DoneRow = ({ row, all, picks, repo, open, now }) => { const { t } = row, more = row.acts.length > 0 || row.deliveries.length > 0;
  return html`<li class=${"hrow2 hdn" + (all ? "" : " one") + (open ? " hon" : "")} data-row=${row.key} data-lane=${row.lane}><${Icon} name="check" cls="hck" />${all ? html`<span class="hc hdr">${t.repo?.label ?? ""}</span>` : null}<span class="hin">${row.href ? html`<a class="hti" href=${row.href}>${row.title}</a>` : row.title} <${Undelivered} texts=${row.deliveries} /></span>${row.url ? html`<a class="hc hpr" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel} data-out>${row.ref || "Link ↗"}</a>` : html`<span class="hc"></span>`}<span class="hc k-la" title=${t.line}>${ago(t.last, now)}</span>${more
    ? html`<button type="button" class="hmore" data-open=${row.key} aria-expanded=${open ? "true" : "false"} aria-label=${(open ? "Close " : "More for ") + row.title}><${Icon} name="chevron-down" /></button>` : html`<span></span>`}${open ? html`<div class="hopen" tabindex="-1" role="group" aria-label=${"More for " + row.title}><p class="why">${t.line}</p>${row.deliveries.map((text) => html`<${Note} text=${text} />`)}<${Acts} row=${{ ...row, url: null }} picks=${picks} repo=${repo} /></div>` : null}</li>`; };

// A number in seven segments, as on a display: the unlit ones stay faintly visible.
const SEGMENTS = { a: "M1.5 1h5", b: "M7 1.5v4", c: "M7 7.5v4", d: "M1.5 12h5", e: "M1 7.5v4", f: "M1 1.5v4", g: "M1.5 6.5h5" }, LIT = ["abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg"];
const Lcd = ({ n }) => { const digits = [...String(n)], w = digits.length * 10 - 2; return html`<svg class="hlcd" role="img" aria-label=${n} viewBox=${"0 0 " + w + " 13"} width=${w * 20 / 13} height="20">${digits.map((d, i) => Object.entries(SEGMENTS).map(([k, path]) => html`<path class=${LIT[d].includes(k) ? "l" : null} transform=${"translate(" + i * 10 + ")"} d=${path} />`))}</svg>`; };

const plural = (n, one, more) => n + " " + (n === 1 ? one : more);
const StartLink = ({ off, repo = null, cls = "", children }) => (off ? html`<button type="button" class=${"hb key" + cls} disabled title=${off} aria-label="Start work">${children}</button>` : html`<a class=${"hb key" + cls} href=${hrefOf({ page: "start", params: { repo } })} aria-label=${cls ? "Start work" : null} data-start>${children}</a>`);
// A switch with two words: links when the address holds the choice, else buttons that main.js reads (data-theme-to).
const Flip = ({ label, a, b, on, href, to }) => { const one = (text, me) => (href ? html`<a class="hfw" href=${me ? null : href} aria-current=${me ? "true" : null}>${text}</a>` : html`<button type="button" class="hfw" data-theme-to=${me ? null : to} aria-pressed=${me ? "true" : "false"}>${text}</button>`);
  return html`<div class="hflip" role="group" aria-label=${label}>${href ? html`<span class="hleg">${label}</span>` : null}${one(a, !on)}${href ? html`<a class=${"hsw" + (on ? " r" : "")} href=${href} aria-label=${"Switch: " + label}><i></i></a>` : html`<button type="button" class=${"hsw" + (on ? " r" : "")} data-theme-to=${to} aria-label="Switch the theme"><i></i></button>`}${one(b, on)}</div>`; };
const Foot = ({ home, theme }) => html`<div class="hfoot"><div class="hkeys"><span><kbd>j</kbd> <kbd>k</kbd> up/down</span><span><kbd>Enter</kbd> do it</span><span><kbd>r</kbd> refresh</span></div><div class="hfl"><${Flip} label="Theme" a="Light" b="Dark" on=${theme === "dark"} to=${theme === "dark" ? "light" : "dark"} /><${Refresh} fields=${{ repo: home?.here?.root ?? "" }} /></div>${home?.links.length ? html`<span class="halso">Also:${home.links.map((l) => html` <a href=${l.url} target="_blank" rel="noreferrer">${l.name} ↗</a>`)}</span>` : null}</div>`;

// First the views, then the repositories: a filter on whichever view is open. The open view is a lit pill, the picked repository a dot.
const ViewRail = ({ at, repo, home, backlogs, theme }) => html`<nav class="hrail" aria-label="Views and repositories"><a class="hlogo" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /><span class="tx">Forge</span></a>${VIEWS.map(([v, name]) => { const n = countOf(v, repo, home, backlogs);
    return html`<a key=${v} class=${"hnav" + (at.view === v ? " on" : "")} href=${placeHref(toView(at, v))} aria-current=${at.view === v ? "page" : null} title=${name}><${Icon} name=${"v-" + v} /><span class="tx">${name}</span>${n === null ? null : html`<span class="num">${n}</span>`}</a>`; })}${home?.repos.length ? html`<div class="hrl"><b>Repos</b><span aria-hidden="true">Run</span><span aria-hidden="true">You</span></div>${[{ root: null, label: "All repos", icon: "list" }, ...home.repos].map((r) => { const { working, needs } = talliesOf(home, r.root), [, why] = needsSay(needs, home);
    return html`<a key=${r.root ?? ""} class=${"hnav" + (repo === r.root ? " pick" : "")} href=${placeHref(toRepo(at, r.root))} aria-current=${repo === r.root ? "true" : null} title=${r.label}><${Icon} name=${r.icon} /><span class="tx">${r.label}</span><span class="hrd" title=${why ?? `${working} working, ${plural(needs, "needs you", "need you")}`}><span class="gr">${working || ""}</span><span class="ye">${needs || ""}</span></span></a>`; })}` : null}<span class="grow"></span><${Foot} home=${home} theme=${theme} /></nav>`;

// The phone's two floating bars: the filter row, then the views with Start work beside them. main.js scrolls the repositories by the wheel and by a drag, and fades an edge that hides some.
const ViewBar = ({ at, repo, home, backlogs, off }) => { const { needs } = talliesOf(home, repo), [count, why] = needsSay(needs, home);
  return html`<div class="hbar" id="hbar">${home?.repos.length ? html`<div class="hfilter" role="group" aria-label="Filter"><a class=${at.needs ? "pick" : null} href=${placeHref(toNeeds(at))} aria-current=${at.needs ? "true" : null} title=${why}>Needs you <b class=${needs ? null : "z"}>${count}</b></a><i></i><div class="hscroll">${[{ root: null, label: "All repos" }, ...home.repos].map((r) => { const n = r.root ? talliesOf(home, r.root).needs : 0;
    return html`<a key=${r.root ?? ""} class=${repo === r.root ? "pick" : null} href=${placeHref(toRepo(at, r.root))} aria-current=${repo === r.root ? "true" : null} draggable="false">${r.icon ? html`<${Icon} name=${r.icon} />` : null}<span class="ell">${r.label}</span>${n ? html`<b>${n}</b>` : null}</a>`; })}</div></div>` : null}<nav class="hviews" aria-label="Views">${VIEWS.map(([v, name]) => { const n = v === "done" ? null : countOf(v, repo, home, backlogs);
    return html`<a key=${v} class=${at.view === v ? "on" : null} href=${placeHref(toView(at, v))} aria-current=${at.view === v ? "page" : null} aria-label=${name + (n === null ? "" : ", " + plural(n, v === "backlog" ? "open issue" : "track", v === "backlog" ? "open issues" : "tracks"))}><${Icon} name=${"v-" + v} />${n === null ? null : html`<span class="num">${n}</span>`}</a>`; })}</nav><${StartLink} off=${off} repo=${repo} cls=" round"><${Icon} name="plus" /></${StartLink}></div>`; };

// One empty state (screenOf in logic.js): what is empty, why, and one next action.
const Empty = ({ screen: { kind, title, text, act, link }, off, repo }) => (kind === "loading"
  ? html`<div class="hskel" aria-busy="true"><span class="sr">${title}</span>${[1, 2, 3].map((n) => html`<div class=${"hsk w" + n}><i></i><i></i><i></i></div>`)}</div>`
  : html`<div class="hnil" data-empty=${kind}><b>${title}</b>${text ? html`<p>${text}</p>` : null}<div class="do">${act.again ? html`<${Post} action="/refresh" fields=${{ repo: repo ?? "" }}><button class="hb key">${act.label}</button></${Post}>` : "start" in act ? html`<${StartLink} off=${off} repo=${act.start}>${kind === "idle" ? null : html`<${Icon} name="plus" />`}${act.label}</${StartLink}>` : html`<a class="hlink" href=${act.href}>${act.label}</a>`}${link ? html`<a class="hlink" href=${link.href} target="_blank" rel="noreferrer">${link.label}</a>` : null}</div></div>`);

// The Backlog's search and filters. The search box is defaultValue: main.js hides the rows as the person types, and Preact must not write over the text. The chips are one repository's: labels differ between repositories.
const Find = ({ at, find, data }) => { const picked = find.label ?? [], to = (over) => placeHref(at, { ...find, ...over }), chip = (href, on, text) => html`<a key=${text} href=${href} class=${"chip" + (on ? " on" : "")} aria-current=${on ? "true" : null}>${text}</a>`;
  return html`<div class="hfind"><form method="get" action="/backlog" class="hsearch"><${Hidden} fields=${{ ...(at.repo ? { repo: at.repo } : {}), ...(at.group === "status" ? { group: "status" } : {}), ...(find.by ? { by: find.by } : {}), label: picked }} /><input type="search" name="q" defaultValue=${find.q ?? ""} placeholder="Search issues" aria-label="Search issues" /></form>${data ? html`${data.filters.map((f) => chip(to({ by: f.key === "all" ? null : f.key }), f.on, f.label))}${data.labels.map((l) => chip(to({ label: l.on ? picked.filter((x) => x !== l.name) : [...picked, l.name] }), l.on, l.name + " " + l.count))}` : null}</div>`; };

const Heading = ({ g, count, plus }) => html`<div class="hgh">${g.icon ? html`<${Icon} name=${g.icon} cls=${g.none ? "off" : ""} />` : html`<span class="hgi"></span>`}<h2>${g.label}</h2><span class="hcnt">${count}</span><span class="grow"></span>${plus}</div>`;
const Groups = ({ at, screen, home, repo, open, off, now }) => { const at0 = home.here?.root ?? "", all = !repo, status = at.group === "status";
  if (at.view === "done") return html`<p class="hsay">Cooled: ${plural(screen.groups[0].rows.length, "track is done and needs", "tracks are done and need")} nothing more.</p><ul class="hrows hsheet">${screen.groups[0].rows.map((row) => html`<${DoneRow} key=${row.key} row=${row} all=${all} picks=${home.picks[row.root]} repo=${at0} open=${open === row.key} now=${now} />`)}</ul>`;
  if (at.view === "backlog") return html`<div id="bl" class="hsheet">${screen.groups.map((g) => { const n = g.failed ? "" : plural(g.rows.length, "open issue", "open issues");
    return html`<section class="hgrp" key=${g.key}>${all ? html`<${Heading} g=${g} count=${n} />` : html`<p class="hsay">${n}</p>`}${g.failed ? html`<div class="hquiet hfail">Could not read the issues.<${Post} action="/refresh" fields=${{ repo: g.root }}><button class="hb flat">Try again</button></${Post}></div>` : null}<ul class="hrows">${g.rows.map((r) => html`<${IssueRow} key=${r.number} row=${r} root=${g.root} off=${off} />`)}</ul></section>`; })}<p class="hquiet" id="nomatch" hidden>No issue matches.</p></div>`;
  const rows = (g) => html`<ul class="hrows">${g.rows.map((row) => html`<${ListRow} key=${row.key} row=${row} picks=${home.picks[row.root]} repo=${at0} status=${status} open=${open === row.key} now=${now} />`)}</ul>`;
  return html`<div class="hcols" aria-hidden="true"><span></span><span>Track</span><span class="k-ph">Phase</span><span class="k-pl">Plan</span><span class="k-ac">Last 2 hours</span><span class="k-is">Issue</span><span class="k-ru">Runs in</span><span class="k-pr">PR</span><span>Last</span><span></span></div>${screen.groups.map((g) => { if (status) return html`<section class="hgrp" key=${g.key}><${Heading} g=${g} count=${g.none ? "" : g.rows.length} />${g.none ? html`<p class="hquiet">${g.none}</p>` : rows(g)}</section>`;
    const start = !g.root ? null : off ? html`<button type="button" class=${g.rows.length ? "hplus" : "hb flat"} disabled title=${off} aria-label=${"Start work in " + g.label}>${g.rows.length ? html`<${Icon} name="plus" />` : "Start work"}</button>` : html`<a class=${g.rows.length ? "hplus" : "hb flat"} href=${hrefOf({ page: "start", params: { repo: g.root } })} aria-label=${"Start work in " + g.label} title=${"Start work in " + g.label}>${g.rows.length ? html`<${Icon} name="plus" />` : "Start work"}</a>`;
    return html`<section class=${"hgrp" + (g.rows.length ? "" : " hidle")} key=${g.key}><${Heading} g=${g} count=${g.needs || g.working ? html`${g.needs ? html`<b>${plural(g.needs, "needs you", "need you")}</b>` : null}${g.working ? html`<span>${g.working} working</span>` : null}` : g.idle} plus=${start} />${g.rows.length ? rows(g) : null}</section>`; })}`; };

// The three list views in their shell. at: placeOf the address. find: the Backlog's { q, by, label }. backlogs: root -> GET /api/backlog's data or "failed". failed: the last read of Home failed. open: the key of the row whose open part is drawn.
// theme: "light" or "dark", as it is drawn. places: GET /api/start's, or null.
export const Lists = ({ at, find = {}, home = null, backlogs = {}, failed = false, open = null, theme = "light", places = null, now = Date.now() }) => {
  const screen = screenOf(at, { home, backlogs, failed }), repo = filterOf(at, home), off = startOff(home, places), head = headOf(at, home), rows = screen.kind === "rows", { needs } = talliesOf(home, repo), onHome = at.view === "home" && rows, [, why] = needsSay(needs, home);
  const all = home?.warns ?? [], warns = screen.kind === "engine" ? [] : screen.text && screen.text === all[0] ? all.slice(1) : onHome && why ? [why, ...all.slice(1)] : all; // the reason is said once
  return html`<div class="hm"><${ViewRail} at=${at} repo=${repo} home=${home} backlogs=${backlogs} theme=${theme} /><div class="hmain"><header class="htop"><a class="hlogo2" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /></a><h1>${head.view}${head.repo ? html`<span> · ${head.repo}</span>` : null}</h1>${onHome ? html`<${Flip} label="Group" a="Repo" b="Status" on=${at.group === "status"} href=${placeHref(toGroup(at))} />` : null}<span class="grow"></span><${StartLink} off=${off} repo=${repo}><${Icon} name="plus" />Start work <kbd>N</kbd></${StartLink}></header>
<main class="hlist" data-home>${home?.refreshing ? html`<i id="loading" hidden></i>` : null}<${CodeWarning} changed=${!!home?.codeChanged} />${off && home?.repos.length ? html`<${Note} text=${"Start work is off: " + off} />` : home && !home.up ? html`<${Note} text=${NO_MULTIPLEXER} />` : null}${warns.length ? html`<p class="hwarn"><${Icon} name="triangle-alert" /><span>${warns.join(" · ")}</span></p>` : null}${at.view === "backlog" && ["rows", "nomatch"].includes(screen.kind) ? html`<${Find} at=${at} find=${find} data=${repo ? backlogs[repo] : null} />` : null}${onHome && needs ? html`<p class="hstrip"><a href=${placeHref(toNeeds(at))} aria-current=${at.needs ? "true" : null}><${Icon} name="s-you" />Needs you <${Lcd} n=${needs} /></a>${at.needs ? html`<a class="hlink" href=${placeHref(toNeeds(at))}>Show all tracks</a>` : null}</p>` : onHome && at.group === "repo" && !why ? html`<p class="hstrip hquiet">Nothing needs you.</p>` : null}${rows ? html`<${Groups} at=${at} screen=${screen} home=${home} repo=${repo} open=${open} off=${off} now=${now} />` : html`<${Empty} screen=${screen} off=${off} repo=${repo} />`}<${Foot} home=${home} theme=${theme} /></main></div><${ViewBar} at=${at} repo=${repo} home=${home} backlogs=${backlogs} off=${off} /></div>`;
};

// hrefFor(root): the link of one repository. Nothing with one repository or none.
export const RepoMenu = ({ here, repos, hrefFor }) => (repos.length < 2 ? null
  : html`<details class="menu"><summary class="btn" title="Show another repository's backlog">${repos.find((r) => r.root === here.root)?.label ?? here.name}<${Icon} name="chevron-down" /></summary><div class="pop down">${repos.map((r) => html`<a href=${hrefFor(r.root)} class=${r.root === here.root ? "opt on" : "opt"}>${r.label}</a>`)}</div></details>`);

const pageHref = (page, here) => hrefOf({ page, params: { repo: here?.root } });

export const Lane = ({ lane, home }) => {
  const { here } = home, backlog = lane.key === "backlog", done = lane.key === "done", tag = done ? "summary" : "div";
  const menu = backlog && here && home.repos.length > 1;
  const head = html`<${tag} class="sec">${menu ? html`<span>Backlog ·</span><${RepoMenu} here=${here} repos=${home.repos} hrefFor=${(repo) => hrefOf({ page: "home", params: { repo } })} />` : html`<span>${lane.title}</span>`}${backlog && lane.loading ? null : html`<span class="n">${lane.count}</span>`}${backlog && here
    ? html`<span class="grow"></span><a href=${pageHref("backlog", here)} class="btn">Open backlog</a>` : done ? html`<span class="grow"></span><${Icon} name="chevron-right" cls="chev" />` : null}</${tag}>`;
  const rows = html`${lane.rows.map((row) => html`<${Row} key=${row.key} row=${row} picks=${home.picks[row.root]} repo=${here?.root} />`)}${lane.notes.map((text) => html`<${Note} text=${text} />`)}${lane.empty
    ? html`<div class="wempty"><h3>${lane.empty.title}</h3><p>${lane.empty.text}</p>${home.up ? html`<a href=${pageHref("start", here)} class="btn primary">+ Start work</a>` : null}</div>` : null}${lane.more ? html`<${Note} text=${lane.more + " more in the backlog"} />` : null}`;
  return done ? html`<details class="done">${head}${rows}</details>` : html`${head}${rows}`;
};

const Refresh = ({ fields }) => html`<${Post} action="/refresh" fields=${fields}><button class="icon rf" title="Refresh" aria-label="Refresh"><${Icon} name="refresh-cw" /></button></${Post}>`;
const CodeWarning = ({ changed }) => html`<div data-code-warning hidden=${!changed}><${Note} text=${CODE_CHANGED} /></div>`;

export const Bar = ({ home }) => html`<header class="bar"><h1>Forge</h1><span class="grow"></span>${home.links.length ? html`<span class="also">Also:${home.links.map((l) => html` <a href=${l.url} target="_blank" rel="noreferrer">${l.name} ↗</a>`)}</span>` : null}${home.warns.length
  ? html`<span class="warn" title=${home.warns.join(" · ")}><${Icon} name="triangle-alert" /><span class="t">${home.warns.length === 1 ? home.warns[0] : home.warns.length + " sources are stale"}</span></span>` : null}<${Refresh} fields=${{ repo: home.here?.root ?? "" }} />${home.up
  ? html`<a href=${pageHref("start", home.here)} class="btn primary"><${Icon} name="plus" />Start work</a>` : null}</header>`;

export const Home = ({ home }) => html`<${Bar} home=${home} /><main data-home>${home.refreshing ? html`<i id="loading" hidden></i>` : null}<${CodeWarning} changed=${home.codeChanged} />${home.up ? null : html`<${Note} text=${NO_MULTIPLEXER} />`}${home.lanes.map((lane) => html`<${Lane} key=${lane.key} lane=${lane} home=${home} />`)}</main>`;

// The Track page (GET /api/track). place: { repo, track, tab }. The classes are its CSS's: under 820 px the rail is a strip above the tabs.
const trackHref = (place, more) => hrefOf({ page: "track", params: { repo: place.repo, path: place.track, tab: place.tab, ...more } });
export const Tabs = ({ tabs, place }) => html`<nav class="tabs">${tabs.map(({ key, label, on }) => html`<a key=${key} href=${trackHref(place, { tab: key })} class=${on ? "on" : null}>${label}</a>`)}</nav>`;

const Line = ({ line: l }) => html`<div class="row dense"><span class="ref">${l.ref}</span><span class="t">${l.title}</span><span class="meta">${l.meta}</span><${Out} url=${l.url} label="Open on GitHub" /></div>`;
// The document editor. text and base are defaultValue: main.js keeps what is typed, and moves the base only with the sent text (a save with newer typing).
export const Doc = ({ edit, place }) => html`<form key=${edit.file} method="post" action="/doc" class="docedit"><${Hidden} fields=${{ repo: place.repo, track: place.track, tab: place.tab, file: edit.file, branch: edit.branch }} /><input type="hidden" name="base" defaultValue=${edit.base} /><div class="line dbar"><span class="grow"></span><a href=${trackHref(place)} class="btn secondary">Cancel</a><button class="primary">Save</button></div><p class="meta">The document and its original version are each limited to 1 MiB UTF-8.</p><textarea name="text" rows="30" spellcheck="false" defaultValue=${edit.text}></textarea></form>`;
// steps: the row's own buttons, for an empty tab that the row's step fills.
export const Pane = ({ pane, place, steps, picks }) => {
  if (pane.invite) return html`<div class="invite"><h3>${pane.invite.title}</h3><p>${pane.invite.text}</p>${pane.invite.step ? html`<${Acts} row=${{ acts: steps }} picks=${picks} />` : null}</div>`;
  const text = pane.html == null ? null : html`<${Markdown} tag="div" cls="doc" text=${pane.html} />`;
  if (pane.kind === "doc") return html`${pane.tasks.map((k) => html`<${Line} key=${k.n} line=${{ ref: `${k.done ? "✓" : "○"} T${k.n}`, title: k.title, meta: "" }} />`)}${pane.edit ? html`<${Doc} edit=${pane.edit} place=${place} />` : pane.editable ? html`<div class="row"><a href=${trackHref(place, { edit: "1" })} class="btn secondary">Edit</a></div>` : null}${text}`;
  if (pane.kind === "pr") return html`<${Line} line=${pane.row} />${text}`;
  return pane.kind === "issues" ? pane.rows.map((r) => html`<${Line} key=${r.ref} line=${r} />`) : null;
};

const Section = ({ title, empty, children }) => html`<section><h3>${title}</h3>${empty ? html`<p class="rnone">${empty}</p>` : children}</section>`;
const Fields = ({ list }) => html`<dl class="rkv">${list.filter(([, v]) => v).map(([k, v]) => html`<dt>${k}</dt><dd>${v}</dd>`)}</dl>`;
const CHECKS = [["passed", "t-done"], ["failed", "t-stop"], ["running", "t-work"]];
export const Rail = ({ data: { rail, place, picks, refreshing, codeChanged } }) => {
  const { state: s, log, acts } = rail, { plan, pr, commit } = s, checks = CHECKS.filter(([k]) => pr.checks?.[k] > 0);
  return html`<aside class="rail">${refreshing ? html`<i id="loading" hidden></i>` : null}<${CodeWarning} changed=${codeChanged} />
<section class="rstate"><span class=${"rtone t-" + s.tone}>${s.label}</span>${s.phase ? html` <span class="meta">${s.phase}</span>` : null}<h2>${s.headline}</h2><p>${s.text}</p>${s.since ? html`<p class="meta">${s.since}</p>` : null}${rail.deliveries.map((text) => html`<${Note} text=${text} />`)}<${Ask} ask=${rail.ask} place=${place} />${acts.length ? html`<${Acts} row=${{ acts }} picks=${picks} repo=${place.repo} />` : null}</section>
<${Section} title="Plan" empty=${plan.empty}><div class="rsegs">${Array.from({ length: plan.total ?? 0 }, (_, i) => html`<i class=${i < plan.done ? "d" : i === plan.done ? "n" : null}></i>`)}</div>${plan.current ? html`<p>${plan.done + 1}. ${plan.current}</p>` : null}</${Section}>
<${Section} title="Pull request" empty=${pr.empty}><${Fields} list=${[["#" + pr.number, pr.state + (typeof pr.ahead === "number" ? `, ${pr.ahead} commits ahead of main` : "")],
    ["Checks", checks.length ? checks.map(([k, cls], i) => html`${i ? ", " : ""}<span class=${cls}>${pr.checks[k]} ${k}</span>`) : null], ["Review", pr.review]]} /></${Section}>
<${Section} title="Agents" empty=${s.agents.length ? null : s.emptyAgents}>${s.agents.map((a) => html`<p key=${a.address}><span class=${"rtone t-" + a.tone}></span> <b>${a.address}</b> ${a.status}</p>`)}</${Section}>
<${Section} title="Latest commit" empty=${commit.empty}><p>${commit.subject}</p><p class="meta">${commit.when}, <code>${commit.hash}</code></p>${commit.more ? html`<details><summary>All ${commit.more + 1} commits</summary>${log.slice(1).map((c) => html`<${Line} key=${c.hash} line=${{ ref: c.hash, title: c.subject, meta: c.when }} />`)}</details>` : null}</${Section}></aside>`;
};

// data: null while it loads. repo: the address's, for the way Home until then. retry: the address of this view, for a failed load.
// The chat is a pane of its own beside the tab's, so it stays as it is while another tab shows. It mounts when its tab is first shown (opened: main.js remembers that for this track and chat), not before:
// each mounted chat holds a stream open, and a browser gives one address 6. onToast, onChanged: mountChat's.
export const Track = ({ data: d, repo, failed = false, retry, opened = false, onToast, onChanged }) => {
  const bar = html`<header class="bar"><a href=${hrefOf({ page: "home", params: { repo: d?.place.repo ?? repo } })} class="btn secondary">← Home</a><h1>${d?.title ?? "Track"}</h1>${d ? html`<span class="sub">${d.sub}</span>` : null}<span class="grow"></span>${d ? html`<${Refresh} fields=${d.place} />` : null}</header>`;
  if (!d) return html`${bar}<main class="track">${failed ? html`<p class="note">Could not load the track. <a href=${retry} class="btn">Try again</a></p>` : html`<${Note} text="Loading…" />`}</main>`;
  const steps = d.rail.acts.filter((a, i) => a.post !== "/pause" && !(a.done && i)); // Pause is the last one, and a "Started" after another button is Pause's
  return html`${bar}<main class="track"><div class="split"><div class="twork"><${Tabs} tabs=${d.tabs} place=${d.place} />${d.pane.kind === "chat" ? null : html`<div class="tpane">${d.error ? html`<${Note} text=${d.error} />` : null}<${Pane} pane=${d.pane} place=${d.place} steps=${steps} picks=${d.picks} /></div>`}${d.chat && (opened || d.pane.kind === "chat") ? html`<${Chat} key=${d.chat.id} chat=${d.chat} hidden=${d.pane.kind !== "chat"} onToast=${onToast} onChanged=${onChanged} />` : null}</div><${Rail} data=${d} /></div></main>`;
};

// The Backlog dialog over Home. data: GET /api/backlog's, null while it loads. retry: the address of this view, for a failed load.
// The search box is defaultValue: main.js hides the rows as the person types and Preact must not write over the text.
export const Backlog = ({ data, failed = false, retry }) => {
  const home = hrefOf({ page: "home", params: { repo: data?.here.root } }), d = data;
  const to = (params) => hrefOf({ page: "backlog", params: { repo: d.here.root, ...params } });
  const picked = d ? d.labels.filter((l) => l.on).map((l) => l.name) : [], search = d ? d.q : "";
  const query = (labels, by = d.by, q = d.q) => to({ q: q || undefined, by: by !== "all" ? by : undefined, label: labels });
  const chip = (href, on, text) => html`<a key=${text} href=${href} class=${"chip" + (on ? " on" : "")} aria-current=${on ? "true" : null}>${text}</a>`;
  const bar = html`<header class="bar"><h1>Backlog</h1>${d ? (d.repos.length > 1 ? html`<${RepoMenu} here=${d.here} repos=${d.repos} hrefFor=${(root) => hrefOf({ page: "backlog", params: { repo: root } })} />` : html`<span class="sub">${d.here.name}</span>`) : null}<span class="grow"></span>${d
    ? html`<form method="get" action="/backlog" class="bsearch"><${Hidden} fields=${{ repo: d.here.root, by: d.by !== "all" ? d.by : [], label: picked }} /><input type="search" name="q" defaultValue=${search} placeholder="Search issues" /><button class="secondary">Search</button></form>` : null}<a href=${home} class="btn secondary" data-close>✕</a></header>`;
  const rows = !d ? null : d.rows.map((r) => html`<div class="row" key=${r.number} data-text=${r.text}>${r.url ? html`<a class="ref" href=${r.url} target="_blank" rel="noreferrer">${r.ref} ↗</a>` : html`<span class="ref">${r.ref}</span>`}<span class="two"><span class="t">${r.title}</span><span class="meta">${r.sub}</span></span><span class="c-labels">${r.labels.map((l) => html`<span class="tag">${l}</span>`)}</span><span class="c-from">${r.from ?? ""}</span><span class="c-by">${r.by ? html`<span class=${"by" + (r.by === "agent" ? " agent" : "")}>${r.by}</span>` : ""}</span><span class="c-age">${r.age}</span><span class="acts">${r.start ? html`<a href=${hrefOf({ page: "start", params: { repo: d.here.root, issue: r.number } })} class="btn">${r.start}</a>` : null}</span></div>`);
  return html`<a class="shade" href=${home} aria-label="Cancel" data-close></a><div class="dlg wide" role="dialog" aria-modal="true" aria-label="Backlog">${bar}${d ? html`<div class="chips"><span class="caps">SHOW</span>${d.filters.map((f) => chip(query(picked, f.key), f.on, f.label))}</div>${d.labels.length
    ? html`<div class="chips"><span class="caps">LABELS</span>${d.labels.map((l) => chip(query(l.on ? picked.filter((x) => x !== l.name) : [...picked, l.name]), l.on, l.name + " " + l.count))}</div>` : null}` : null}<main id="bl" class="bl list fill">${failed ? html`<p class="note">Could not load the backlog. <a href=${retry} class="btn">Try again</a></p>` : null}${!d ? (failed ? null : html`<${Note} text="Loading…" />`)
    : html`${d.stale ? html`<${Note} text="gh unavailable — the backlog may be stale" />` : null}<div class="bh"><span class="ref">Issue</span><span class="t">Title</span><span class="c-labels">Labels</span><span class="c-from">From</span><span class="c-by">By</span><span class="c-age">Age</span><span class="acts"></span></div>${rows}${d.invite != null
      ? html`<div class="invite" hidden=${rows.length > 0}><h3>${d.invite}</h3><p><a href=${query([], d.by, "")}>Clear the search</a>${d.up ? html` · <a href=${hrefOf({ page: "start", params: { repo: d.here.root } })}>Start from a brief</a>` : null}</p></div>` : html`<${Note} text="No open issues." />`}`}</main></div>`;
};

// One question as segments. A choice's key is its value up to the ":": a model keeps its place (and the person's pick) when its name starts another model.
const Seg = ({ list, name, on, cls = "" }) => html`<div class=${"seg" + (cls ? " " + cls : "")}>${list.map(([k, label]) => html`<label key=${k.split(":")[0]}><input type="radio" name=${name} value=${k} defaultChecked=${k === on} /><span>${label}</span></label>`)}</div>${list.map(([k, , text]) => html`<p class="seg-hint" data-for=${k}>${text}</p>`)}`;

// The Start dialog over Home. data: GET /api/start's, null while it loads. said: { text, bad } beside the button. form: the form's name; another one is drawn new.
// params: the route's. A failed start that came back by an address brings what the person typed (title, brief, also, custom) as the fields' first state.
export const Start = ({ data: d, failed = false, retry, said = null, form = "", params = {} }) => {
  const repo = d?.repo, home = hrefOf({ page: "home", params: { repo: repo?.root } });
  const again = failed ? html`<p class="note">${repo ? "Could not load this again." : "Could not load the form."} <a href=${retry} class="btn">Try again</a></p>` : null;
  const tab = (v, on) => html`<input class="tabr" type="radio" name="from" id=${"from-" + v} value=${v} defaultChecked=${on} />`;
  const what = () => (d.draft ? html`<div class="sect fill nob"><h2>${d.draft.title}</h2><span class="hint">${d.draft.line}</span><${Hidden} fields=${{ draft: d.draft.slug }} />${again}</div>`
    : html`${tab("issue", d.fromIssue)}${tab("scratch", !d.fromIssue)}<div class="tabs"><label for="from-issue">From an issue</label><label for="from-scratch">From scratch</label></div>
<div class="p-issue fill"><div class="line pad2"><input type="text" name="q" form="sf" defaultValue=${d.q} placeholder="search issues" /><button class="secondary" form="sf">Search</button></div><div class="list fill">${again}${d.issues === null ? html`<${Note} text="gh unavailable — the backlog may be stale" />` : !d.issues.length ? html`<${Note} text="no open issues" />`
    : d.issues.map((i) => html`<label class="opt" key=${i.number}><input type="radio" name="issue" value=${i.number} defaultChecked=${i.number === d.picked} /> <span class="ref">#${i.number}</span><span class="t"><b>${i.title}</b></span><span class="meta">${i.meta}</span></label>`)}</div></div>
<div class="p-scratch fill sect nob"><span class="hint">What is it? One line — this becomes the slug</span><div class="line"><input type="text" name="title" defaultValue=${params.title ?? ""} /></div><span class="hint">Anything the agent should know (optional)</span><textarea name="brief" rows="5" defaultValue=${params.brief ?? ""}></textarea><label class="opt"><input type="checkbox" name="also" defaultChecked=${!!params.also} /> Also open an issue so it shows in the backlog if this stalls</label></div>`);
  const models = () => d.kinds.map((a) => (a.models.length
    ? html`<div class="mk" key=${a.key} data-k=${a.key}><${Seg} list=${a.models.map((m) => [m.value, m.label, ""])} name=${"model." + a.key} on=${a.models.find((m) => m.on)?.value} /></div>`
    : html`<p class="mnone" key=${a.key} data-k=${a.key}>${a.none + " It starts with its own model."}</p>`));
  const body = !d ? html`<div class="list fill">${again ?? html`<${Note} text="Loading…" />`}</div>`
    : !repo ? html`<div class="list fill"><${Note} text="Start work in…" />${d.repos.map((r) => html`<a class="opt" href=${hrefOf({ page: "start", params: { repo: r.root } })}><b>${r.label}</b><span class="meta">${r.root}</span></a>`)}</div>`
    : html`${d.draft ? null : html`<form id="sf" method="get" action="/start"><${Hidden} fields=${{ repo: repo.root }} /></form>`}<form key=${form} method="post" action="/start" class="start"><${Hidden} fields=${{ repo: repo.root }} />${what()}<div class="sect"><h2>${d.where}</h2><${Seg} list=${d.ways} name="way" on=${d.way} /></div><div class="sect"><h2>${d.modeQ}</h2><${Seg} list=${d.modes} name="mode" on=${d.mode} /></div><div class="sect two"><div><h2>Run with</h2><${Seg} list=${d.kinds.map((a) => [a.key, a.name, ""])} name="agent" on=${d.agent} cls="agents" /></div><div class="mcol"><h2>Model</h2><${Seg} list=${[["", "Default", ""], ["1", "Custom", ""]]} name="custom" on=${params.custom === "1" ? "1" : ""} />${models()}<p class=${d.draft ? "mdraft" : "msand"}>${d.sandNote}</p></div></div><div class="sect line"><span class=${"grow said nop" + (said?.bad ? " bad" : "")} aria-live="polite">${said?.text ?? ""}</span><a href=${home} class="btn secondary" data-close>Cancel</a><button class="primary">Start</button></div></form>`;
  return html`<a class="shade" href=${home} aria-label="Cancel" data-close></a><div class="dlg" role="dialog" aria-modal="true" aria-label="Start work"><header class="bar"><h1>Start work</h1>${d ? html`<span class="sub">${repo ? repo.name : "pick a repo"}</span>` : null}<span class="grow"></span><a href=${home} class="btn secondary" data-close>✕</a></header>${body}</div>`;
};

// list: each toast has a key (its title and text). main.js closes one by its × (a.x).
export const Toasts = ({ list }) => html`<div class="toasts" id="toasts" aria-live="polite">${list.map((t) => html`<output key=${t.key} class=${"toast t-" + (t.tone === "stop" ? "stop" : "done")} data-sticky=${t.sticky ? 1 : 0} data-key=${t.key}><b>${t.title}</b><p>${t.text}</p><a class="x" href="" aria-label="Close">×</a></output>`)}</div>`;

// Asks before an answer that cannot be taken back; nothing has run. A link with data-close closes it (main.js) and runs nothing.
export const Confirm = ({ confirm, back }) => html`<a class="shade" href=${back} aria-label="Cancel" data-close></a><div class="dlg small" role="dialog" aria-modal="true" aria-label="Confirm"><header class="bar"><h1>Confirm</h1><span class="grow"></span><a href=${back} class="btn secondary" data-close>✕</a></header><${Post} action=${confirm.action} fields=${confirm.fields}><div class="pad confirm"><p>${confirm.text}</p><div class="line"><span class="grow"></span><a href=${back} class="btn secondary" data-close>Cancel</a><button class="danger">${confirm.label}</button></div></div></${Post}></div>`;

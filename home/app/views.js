// Home's components: props in, htm vnodes out, no hook. CSS (page.js), the keys and layout-check.mjs read the classes and names.
// A field a person can change gets its first state by defaultChecked or defaultValue, never checked or value: Preact would write those over what the person picked or typed. The Start dialog's plates and selects are drawn from the pick main.js keeps; its text is not.
import { html } from "../vendor/htm-preact.mjs";
import { ICONS, SVG_ATTRS } from "./icons.js";
import { hrefOf, NOT_IN_HERDR, CODE_CHANGED, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, needsMe, VIEWS, NAV_VIEWS, filtersOf, clearFilters, placeHref, toView, toRepo, toGroup, toNeeds, filterOf, talliesOf, countOf, countSay, atLeast, partial, screenOf, rowAt, startOff, headOf, needsSay, NOWHERE, startSays, listRoute, openOf, frameOf, toTab, toFull, toClosed, statusWords, stepLabel, pendingMerge, bucketsOf, PHASES, tabEmpty, toShape, drawnOf, floorOf, footOf, OPEN_AGENT, railOf, machineSays, unsure, hasWork, removables } from "./logic.js";
import { Chat, mountReply } from "./chat.js";

// Icon and Markdown are the only places that set HTML: an icon is ours, and the server made a question's html and a problem card's parts safe (markdown.js).
const SVG = Object.fromEntries([...SVG_ATTRS.matchAll(/([\w-]+)="([^"]*)"/g)].map(([, k, v]) => [k, v]));
export const Icon = ({ name, cls = "" }) => html`<svg class=${"i" + (cls ? " " + cls : "")} aria-hidden="true" ...${SVG} dangerouslySetInnerHTML=${{ __html: ICONS[name] }}></svg>`;
export const Markdown = ({ tag, cls, text }) => html`<${tag} class=${cls} dangerouslySetInnerHTML=${{ __html: text }}></${tag}>`;

const releaseHref = (href) => {
  if (typeof location === "undefined") return href;
  const url = new URL(href, location.href);
  if (url.pathname !== "/release") return href;
  url.searchParams.set("back", location.pathname + location.search + location.hash);
  return url.href;
};

const Note = ({ text }) => html`<p class="note">${text}</p>`;
// One hidden input for each value: a multi-select sends a list.
const Hidden = ({ fields }) => Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => html`<input type="hidden" name=${k} value=${x ?? ""} />`));
const Post = ({ action, fields, children, id = null, hidden = null }) => html`<form method="post" action=${action} id=${id} hidden=${hidden}><${Hidden} fields=${fields} />${children}</form>`;

// rows: home.picks of the row's own repository.
export const PickMenu = ({ rows }) => html`<details class="menu pick"><summary class="btn icon" title="Run with another agent or model" aria-label="Run with another agent or model"><${Icon} name="chevron-down" /></summary><div class="pop down r grid">${rows.map((a) => html`<b>${a.name}</b><span>${a.models.map((m) => html`<button name="pick" value=${m.value}>${m.label}</button>`)}${a.models.length > 1 ? null : html`<i>${a.why}</i>`}</span>`)}</div></details>`;

const Out = ({ url, label }) => (url ? html`<a class="btn icon" href=${url} target="_blank" rel="noreferrer" title=${label} aria-label=${label}><${Icon} name="external" /></a>` : null);

const withRepo = (fields, repo) => ({ ...fields, repo: fields.repo ?? repo });
// you: the card waits for the person, so its first button is the yellow one.
export const Acts = ({ row, picks = [], repo = "", you = false, list = false }) => {
  const first = you ? row.acts.find((a) => !a.done && !a.nokey && !a.off) : null;
  return html`<span class="acts">${row.acts.map((a) => {
    const label = list ? stepLabel(a) : a.label, cls = [a.cls, a.nokey && "nokey", a === first && "you"].filter(Boolean).join(" ") || null;
    return a.done ? label : a.off ? html`<button type="button" key=${a.label} class=${cls} disabled title=${a.off}>${label}</button>` : a.href ? html`<a key=${a.label} href=${a.href} class=${cls}>${label}</a>`
      : html`<${Post} key=${a.label} action=${a.focus ? "/focus" : a.post} fields=${withRepo(a.focus ?? a.fields, repo)}><button class=${cls}>${label}</button>${a.pick ? html`<${PickMenu} rows=${picks} />` : null}</${Post}>`;
  })}<${Out} url=${row.url} label=${row.urlLabel} /></span>${[...new Set(row.acts.map((a) => a.off).filter(Boolean))].map((why) => html`<p class="hints" key=${why}>${why}</p>`)}`;
};

// Deny is first: Enter in the reason box presses the form's first button. The CSS (.rq) draws Allow before it.
const AllowDeny = () => html`<button class="outline" name="act" value="deny">Deny</button><button class="primary" name="act" value="allow">Allow</button><input type="text" name="message" placeholder="reason, if you deny" />`;

// The keys inside hold a picked radio or a typed line to its own question and choice: a new question never inherits them.
const Request = ({ q, place, quiet = false, pending = false }) => {
  const fields = { id: q.id, ...place }, only = q.questions.length === 1 && !q.questions[0].multi ? q.questions[0] : null, k = q.cleanup;
  const main = q.permission
    ? html`${q.permission.command ? html`<div><code>${q.permission.command}</code></div>` : null}${q.permission.why ? html`<div>${q.permission.why}</div>` : null}<${Post} action="/answer" fields=${fields}><${AllowDeny} /></${Post}>`
    : only
    ? html`<${Markdown} tag="div" cls="q" text=${pending && only.choices.some((c) => c.merge) ? only.html.trim().replace(/^<p>(PR #\d+) is ready\. Merge it\?<\/p>$/, "<p>Merge $1?</p>") : only.html} /><${Post} action="/answer" fields=${fields}>${only.choices.map((c) => c.href
      ? html`<a key=${c.label} class=${"btn " + (c.rec ? "rec" : "outline")} href=${releaseHref(c.href)} title=${c.hint || null}>${c.label}</a>`
      : html`<button key=${c.label} class=${c.rec ? "rec" : "outline"} name="pick" value=${c.label} title=${c.off ? null : c.hint || null} disabled=${c.disabled || pending && c.merge}>${c.label}</button>`)}</${Post}>${only.choices.map((c) => (c.off ? html`<div class=${"hints off" + (c.stuck ? " stuck" : "")}><b>${c.label} is off</b>: <${Markdown} tag="span" text=${c.off} /></div>` : c.hint ? html`<p class="hints"><b>${c.label}</b>: ${c.hint}</p>` : null))}`
    : html`<${Post} action="/answer" fields=${fields}><div class="qs">${q.questions.map((x, i) => html`<fieldset class="qb" key=${i + x.html}><${Markdown} tag="legend" cls="q" text=${x.html} />${x.choices.map((c) => html`<label class="opt" key=${c.label}><input type=${x.multi ? "checkbox" : "radio"} name=${"q" + i} value=${c.label} /><span>${c.label}${c.hint ? html`<small class="hint">${c.hint}</small>` : null}</span></label>`)}</fieldset>`)}<div class="line"><span class="grow"></span><button class="primary">Answer</button></div></div></${Post}>`;
  return html`<div class="rq" id=${"q-" + q.id}>${quiet && q.kind === "question" && !q.tool && !q.note ? null : html`<div class="cap"><b>${q.caption}</b>${q.tool ? html` <code>${q.tool}</code>` : null}${q.note ? " " + q.note : null}</div>`}${main}${k
    ? html`${k.worktree ? html`<div>Folder: <code>${k.worktree}</code></div>` : null}${k.workspace ? html`<div>Workspace: <code>${k.workspace}</code></div>` : null}<p>${k.guidance}</p>` : null}${q.typed
    ? html`<${Post} action="/answer" fields=${fields}><input type="text" name="text" placeholder=${q.typed} /><button>Send note</button></${Post}>` : null}</div>`;
};

const Question = ({ text, children }) => html`<fieldset class="qb"><legend class="q">${text}</legend>${children}</fieldset>`;
const ReplyText = ({ answer = false }) => html`<div class="replybox shell" ref=${mountReply}>
  <div class="thumbs" data-part="thumbs" role="list" hidden></div>
  <div class="entry">
    <button type="button" class="attach" aria-label="Add files" data-part="choose">＋</button>
    <textarea name="text" rows="1" aria-label=${answer ? "Answer" : "Message"} placeholder=${answer ? "Answer…" : "Reply…"}></textarea>
    <button type="button" data-send-toggle title="Change the key that sends" aria-label="Change the send key"><span data-k="enter">↵</span><span data-k="mod" hidden>⌘↵</span></button>
    <button class="round" aria-label="Send" title="Send">↑</button>
  </div>
  <input type="file" hidden multiple aria-label="Add files" data-part="files" />
  <small role="status" data-part="note" hidden></small></div>`;

// What a row asks: its open requests, else the command its agent wants approved, else the Reply box. An approval and a Reply are keyed by their run and the id they answer.
// place: the fields that say where a tap comes back to: Home's repository, or a track's { repo, track, tab }.
// unfold: the Reply box is open from the start, as in an open row.
export const Ask = ({ ask, repo = "", place = { repo }, unfold = false, quiet = false, pending = false, noFreeReply = false }) => {
  const { requests, approve, reply, noReply } = ask ?? {};
  if (requests) return html`<div class="ask">${requests.map((q) => html`<${Request} key=${q.id} q=${q} place=${place} quiet=${quiet} pending=${pending} />`)}</div>`;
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
      : html`<input type="text" name=${"q" + i} aria-label=${x.text} required />`}</${Question}>`)}<div class="line"><button class="primary">Send answers</button></div></div></${Post}>`}${noFreeReply ? html`<p class="hints">Or write a different answer below</p>` : html`<${Post} action="/reply" fields=${fields}><${ReplyText} answer=${true} /></${Post}>`}</div></div>`;
};

// A problem card's text: the parts with no label as lines, then one row per handoff label. Each html is the server's (problemParts in page.js).
const Parts = ({ parts }) => { const said = parts.filter((p) => !p.label), named = parts.filter((p) => p.label);
  return html`${said.map((p, i) => html`<${Markdown} key=${i} tag="div" cls="why q" text=${p.html} />`)}${named.length ? html`<dl class="rkv hand">${named.map((p) => html`<dt key=${"t" + p.label}>${p.label}</dt><${Markdown} key=${"d" + p.label} tag="dd" cls="q" text=${p.html} />`)}</dl>` : null}`; };

// --- The list views. Class names start with h; their CSS is the last part of page.js. ---
// The one button of a row (buttonOf in logic.js). data-do: what Enter presses. A button that opens the row has data-open, the row's key (main.js).
const RowButton = ({ button: b, row }) => {
  const cls = "hb " + (row.t.status.group === "needs" ? "pri" : row.t.status.group === "stuck" ? "key" : "flat");
  return b.kind === "post" ? html`<${Post} action=${b.action} fields=${b.fields}><button class=${cls} name=${b.name} value=${b.value} title=${b.value ?? b.label} data-do>${b.label}</button></${Post}>`
    : b.kind === "link" ? html`<a class=${cls} href=${releaseHref(b.href)} title=${b.title ?? b.label} target=${b.out ? "_blank" : null} rel=${b.out ? "noreferrer" : null} data-do>${b.label}</a>`
    : b.kind === "off" ? html`<button type="button" class="hb flat" disabled title=${b.why}>${b.label}</button>`
    : html`<button type="button" class=${cls} data-open=${row.key} aria-expanded="false" title=${b.label} data-do>${b.label}</button>`;
};
// The six phases as chevrons: done, now (in the colour of the row's status) and to come.
const Lamps = ({ t: { phase, status } }) => (phase ? html`<span class="hph" role="img" aria-label=${phase.word} title=${phase.word}>${PHASES.map((_, i) => html`<i class=${i < phase.at ? "dn" : i === phase.at ? "now g-" + status.group : null}></i>`)}</span>` : html`<span class="hph"></span>`);
const Trace = ({ activity, bars, align }) => { const { width, paths } = traceOf(activity, bars); return html`<svg class=${"htr b" + bars} viewBox=${"0 0 " + width + " 20"} preserveAspectRatio=${align || null} width=${width} height="20" aria-hidden="true">${paths.map(([k, d]) => html`<path key=${k} class=${"x-" + k} d=${d} />`)}</svg>`; };
const sum = (list) => list.reduce((a, b) => a + b, 0), many = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const activitySays = (a) => (a ? `Last 2 hours: ${many(sum(a.tools), "tool")}, ${sum(a.failed)} failed, ${many(sum(a.commits), "commit")}` : "No activity in the last 2 hours");
// An answer that did not arrive (deliveries): said on the closed row, with its words.
const Undelivered = ({ texts }) => (texts.length ? html`<span class="hdl" title=${texts.join(" · ")}><${Icon} name="triangle-alert" /><span>${texts.join(" · ")}</span></span>` : null);
const CHECKED = { passed: "passed", failed: "failed", running: "running" };

// The parts of a track that the list and the Floor both draw: a change of one is a change of both.
// A row of another machine leads to its own Home: the name never shrinks away, or a long title would cut it off.
const Machine = ({ row }) => (row.machine ? html`<span class="hmc">· ${row.machine}${row.old ? ", old" : ""}</span>` : null);
const Title = ({ row }) => (row.machine ? html`<a class="htt" href=${row.href} target="_blank" rel="noreferrer" title=${"Open on " + row.machine}><span class="hmt">${row.title}</span><${Machine} row=${row} /></a>` : row.href ? html`<a class="htt" href=${row.href}>${row.title}</a>` : html`<span class="htt">${row.title}</span>`);
const prOf = ({ pr }) => (pr ? html`#${pr.number} <i class=${"c-" + pr.checks} title=${pr.draft && CHECKED[pr.checks] ? "draft, checks " + CHECKED[pr.checks] : null}>${pr.draft ? "draft" : CHECKED[pr.checks] ?? ""}</i>` : null);
const Quiet = ({ row, out = null }) => (row.url ? html`<a class="hpl" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel} data-out=${out}>${prOf(row.t) ?? "Link ↗"}</a>` : null);
// The one button (not while the row is open, whose open part has its form; a link that the open part has not stays: button.keep) and what opens the rest.
const Act = ({ row, button, open }) => html`<span class="hact">${button && (!open || button.keep) ? html`<${RowButton} button=${button} row=${row} />` : null}</span>`;
const Status = ({ row, word, more, open }) => more || open ? html`<button type="button" class="hmore hstatus" title=${word} data-open=${row.key} aria-expanded=${open ? "true" : "false"} aria-label=${word + (open ? ", Close " : ", More for ") + row.title}>${word}<${Icon} name="chevron-down" /></button>` : html`<b class="hstatus">${word}</b>`;
// The open part of a row: its line, what it asks and its buttons (Ask and Acts).
const rowLine = (row, open) => {
  const { t, ask } = row;
  let line = t.line;
  if (t.pr && line === "review PR #" + t.pr.number) return "";
  if (line === "reviewed: merge" && t.status.sub === "merge") return "";
  if (t.status.group === "work") line = line.replace(/^working(?: · |$)/i, "");
  if (pendingMerge(row) || t.status.group === "wrap" && t.pr?.checks === "running") {
    line = line.split(" · ").filter((part) => part !== "Waiting for checks" && !/^PR #\d+ is ready(?:: the merge is your decision)?[.!]?$/.test(part)).join(" · ");
  }
  const first = line.split("\n")[0];
  if (!open) return first;
  const repeated = ask?.requests?.some((q) => q.questions.some((x) => x.html === first || x.html.trim() === "<p>" + first + "</p>")) || ask?.reply?.questions.some((q) => q.text === first);
  return repeated ? line.slice(first.length).trim() : line;
};
const Open = ({ row, picks, repo }) => {
  const line = rowLine(row, true);
  return html`<div class="hopen" tabindex="-1" role="group" aria-label=${"More for " + row.title}>${line && !row.card?.parts ? html`<p class="why">${line}</p>` : null}${row.card?.parts ? html`<${Parts} parts=${row.card.parts} />` : null}${row.deliveries.map((text) => html`<${Note} text=${text} />`)}${row.ask ? html`<${Ask} ask=${row.ask} repo=${repo} unfold=${true} pending=${pendingMerge(row)} />` : null}<${Acts} row=${{ ...row, url: null }} picks=${picks} repo=${repo} list=${true} you=${needsMe(row) && !row.ask} /></div>`;
};

// A track as one row. picks: home.picks of its repository. repo: the one its taps come back to. status: grouped by status, so the row names its repository. open: its open part is drawn, today's Ask and Acts.
export const ListRow = ({ row, picks, repo = "", status = false, open = false, now }) => {
  const { t } = row, { button, more } = buttonOf(row, repo), icon = status ? null : iconOf(row), where = whereOf(t), group = t.status.group, quiet = !row.deliveries.length, phase = phaseWord(t.phase);
  return html`<li class=${"hrow g-" + group + (status ? " hst" : "") + (open ? " hon" : "")} data-row=${row.key} data-lane=${row.lane} tabindex="-1">${icon && icon !== "s-work" ? html`<${Icon} name=${icon} cls="hgl" />` : html`<span class="hgl"></span>`}
<div class="htc"><${Title} row=${row} /><div class="hsb">${status && t.repo ? html`<span class="hrn">${t.repo.label}</span>` : null}<${Quiet} row=${row} /><${Undelivered} texts=${open ? [] : row.deliveries} />${quiet && !status && t.branch ? html`<span class="hbr">${t.branch}</span>` : null}${quiet && !open ? html`<span class="hnt">${rowLine(row, false)}</span>` : null}</div></div>
<div class="hprogress"><${Status} row=${row} word=${statusWords(row)[0]} more=${more} open=${open} /><span class="hpw">${button?.label === phase || (phase === "Review" && button?.label === "Review PR") ? "" : phase}</span><${Lamps} t=${t} /></div><span class="hpn">${t.plan ? t.plan.done + "/" + t.plan.total : ""}</span><span class="hac" role="img" aria-label=${activitySays(t.activity)} title=${activitySays(t.activity)}><${Trace} activity=${t.activity} bars=${1} /><${Trace} activity=${t.activity} bars=${2} /></span>
<span class="hmeta"><span class="hc k-is">${(t.issues ?? (t.issue ? [t.issue] : [])).map((n, i) => html`${i ? " " : ""}${t.issueRepo ? html`<a href=${"https://github.com/" + t.issueRepo + "/issues/" + n} target="_blank" rel="noreferrer">#${n}</a>` : "#" + n}`)}</span><span class="hc k-ru">${where.place ? html`${where.place} <i>${where.model}</i>` : null}</span>${row.url ? html`<a class="hc k-pr" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel} data-out>${prOf(t) ?? "Link ↗"}</a>` : html`<span class="hc k-pr">${prOf(t)}</span>`}<span class="hc k-la">${ago(t.last, now)}</span></span>
<${Act} row=${row} button=${button} open=${open} />${open ? html`<${Open} row=${row} picks=${picks} repo=${repo} />` : null}</li>`;
};

// One issue of the Backlog, and one track that is done. ListRow draws a track of Home.
const IssueRow = ({ row: r, root, off, open }) => { const href = hrefOf({ page: "start", params: { repo: root, issue: r.number } }), label = r.start === "Resume" ? "Resume" : "Start work", key = "issue:" + root + "#" + r.number, more = !!r.body?.trim();
  open = open && more;
  return html`<li class=${"hrow2 his" + (open ? " hon" : "")} data-row=${key} data-lane="backlog" data-text=${r.text} tabindex="-1"><span class="hin">${more ? html`<button type="button" class="hmore hichev" data-open=${key} aria-expanded=${open ? "true" : "false"} aria-label=${(open ? "Close " : "More for ") + r.title}><${Icon} name="chevron-down" /></button>` : null}<strong>${r.title}</strong>${r.sub && !open ? html`<span class="hsb2">${r.sub}</span>` : null}<span class="hc hif">${r.url ? html`<a href=${r.url} target="_blank" rel="noreferrer" title="Open on GitHub" data-out>${r.ref}</a>` : r.ref} ${r.labels.map((l) => html`<span class="hlabel">${l}</span>`)} ${[r.from, r.by, r.age].filter(Boolean).join(" · ")}</span></span>${off ? html`<button type="button" class="hb flat" disabled title=${off} aria-describedby=${whyId(off)}>${label}</button>` : html`<a class="hb flat" href=${href} data-do>${label}</a>`}${open ? html`<div class="hopen" tabindex="-1" role="group" aria-label=${"More for " + r.title}><p class="hbody">${r.body}</p>${r.url ? html`<a href=${r.url} target="_blank" rel="noreferrer" data-out>View issue ↗</a>` : null}</div>` : null}</li>`; };
const DoneRow = ({ row, all, picks, repo, open, now }) => { const { t } = row, far = !!row.machine, more = !!(row.href || t.line || row.acts.length || row.deliveries.length), prNumber = row.url?.match(/\/pull\/(\d+)\/?$/)?.[1];
  const outcome = t.status.group === "stuck" ? "Stuck" : /(?:^| · )(not[- ]live|release failed|live check failed)\b/i.test(t.line) ? "Not live" : /(?:^| · )(failed|failure|not[- ]released|stopped|ended|dismissed|abandoned|rolled back)\b/i.test(t.line) ? "Ended" : "Done";
  return html`<li class=${"hrow2 hdn" + (outcome !== "Done" ? " adverse" : "") + (open ? " hon" : "")} data-row=${row.key} data-lane=${row.lane} data-href=${row.href || null} tabindex="-1"><${Icon} name=${outcome === "Done" ? "check" : "triangle-alert"} cls="hck" /><span class="hin"><strong>${row.title}</strong>${!open && (outcome !== "Done" || t.phase?.at === 5 || t.line?.includes("Remove worktree")) ? html`<span class="hsb2">${t.line}</span>` : null}<${Undelivered} texts=${open ? [] : row.deliveries} /><span class="hc hif">${all ? html`<span class="hdr">${t.repo?.label ?? ""}</span> · ` : null}${row.url ? html`<a class="hpr" href=${row.url} target="_blank" rel="noreferrer" title=${row.urlLabel} data-out>${row.ref || prOf(t) || (prNumber ? "#" + prNumber : "Link ↗")}</a> · ` : null}<span class="k-la">${ago(t.last, now)}</span> <${Machine} row=${row} /></span></span><${Status} row=${row} word=${outcome} more=${more} open=${open} />${open ? html`<div class="hopen" tabindex="-1" role="group" aria-label=${"More for " + row.title}><p class="why">${t.line}</p>${row.href ? html`<a class="hti" href=${row.href} target=${far ? "_blank" : null} rel=${far ? "noreferrer" : null}>Open track →</a>` : null}${row.deliveries.map((text) => html`<${Note} text=${text} />`)}${far ? null : html`<${Acts} row=${{ ...row, url: null }} picks=${picks} repo=${repo} />`}</div>` : null}</li>`; };

const whyId = (off) => (off === NOWHERE ? "nowhere" : null); // the line on the page that says why a Start button is off: a finger and a screen reader have no tooltip
const plural = (n, one, more) => n + " " + (n === 1 ? one : more);
const StartLink = ({ off, repo = null, cls = "", children }) => (off ? html`<button type="button" class=${"hb key" + cls} disabled title=${off} aria-describedby=${whyId(off)} aria-label="Start work">${children}</button>` : html`<a class=${"hb key" + cls} href=${hrefOf({ page: "start", params: { repo } })} aria-label=${cls ? "Start work" : null} data-start>${children}</a>`);
// A switch with two words: links when the address holds the choice, else buttons that main.js reads (data-theme-to).
const Flip = ({ label, a, b, on, href, to }) => { const one = (text, me) => (href ? html`<a class="hfw" href=${me ? null : href} aria-current=${me ? "true" : null}>${text}</a>` : html`<button type="button" class="hfw" data-theme-to=${me ? null : to} aria-pressed=${me ? "true" : "false"}>${text}</button>`);
  return html`<div class="hflip" role="group" aria-label=${label} data-flip=${label}>${href ? html`<span class="hleg">${label}</span>` : null}${one(a, !on)}${href ? html`<a class=${"hsw" + (on ? " r" : "")} href=${href} aria-label=${"Switch: " + label}><i></i></a>` : html`<button type="button" class=${"hsw" + (on ? " r" : "")} data-theme-to=${to} aria-label="Switch the theme"><i></i></button>`}${one(b, on)}</div>`; };
// Opens the Update box.
const UpdateButton = ({ words = false }) => html`<button type="button" class="icon hup" data-update="open" title="Update Forge on this machine" aria-label="Update Forge"><${Icon} name="circle-arrow-up" />${words ? html`<span class="tx">Update</span>` : null}</button>`;
const MachineLinks = ({ home }) => home?.links.length ? html`<span class="halso">Also:${home.links.map((l) => html` <a href=${l.url} target="_blank" rel="noreferrer">${l.name} ↗</a>`)}</span>` : null;
// alone: a track in the place of the list, where j, k, Space and Enter do nothing.
// shape: what f switches to, or null where the switch is not drawn.
const Foot = ({ home, theme, alone = false, shape = null, assistant = false }) => html`<div class="hfoot"><div class="hkeys">${assistant ? null : alone ? html`<span><kbd>Esc</kbd> back</span>` : html`<span><kbd>j</kbd> <kbd>k</kbd> up/down</span><span><kbd>Space</kbd> peek</span><span><kbd>Enter</kbd> do it</span>`}${shape === "list" ? html`<span><kbd>h</kbd> <kbd>l</kbd> left/right</span>` : null}${shape ? html`<span><kbd>f</kbd> ${shape}</span>` : null}<span><kbd>r</kbd> refresh</span></div><a class="hup" href="/settings" aria-label="Settings" title="Settings"><${Icon} name="settings" /><span class="tx">Settings</span></a><button type="button" class="icon hup" data-shortcuts aria-label="Keyboard shortcuts"><kbd>?</kbd><span class="tx">Shortcuts</span></button><${UpdateButton} words=${true} /><div class="hfl"><${Flip} label="Theme" a="Light" b="Dark" on=${theme === "dark"} to=${theme === "dark" ? "light" : "dark"} /><${Refresh} fields=${{ repo: home?.here?.root ?? "" }} /></div><${MachineLinks} home=${home} /></div>`;

const viewHref = (at, v) => v === "assistant" ? "/assistant" : placeHref(toView(at, v));
const ViewRail = ({ at, home, backlogs, theme, alone, rail, shape }) => html`<nav class="hrail" aria-label="Views"><a class="hlogo" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /><span class="tx">Forge</span></a><button type="button" class="hrb" data-rail-to=${rail.slim ? "full" : "slim"} aria-label=${rail.slim ? "Show the full rail" : "Show icons only"} aria-expanded=${rail.slim ? "false" : "true"} disabled=${rail.forced} title=${rail.forced ? "No room for the full rail at this width" : null}><${Icon} name="chevron-left" /></button>${NAV_VIEWS.map(([v, name]) => { const n = v === "assistant" ? null : countSay(v, null, home, backlogs);
    return html`<a key=${v} class=${"hnav" + (at.view === v ? " on" : "")} data-view=${v} href=${viewHref(at, v)} aria-current=${at.view === v ? "page" : null} title=${name}><${Icon} name=${"v-" + v} /><span class="tx">${name}</span>${n === null ? null : html`<span class="num" title=${v === "backlog" ? null : partial(home)}>${n}</span>`}</a>`; })}<span class="grow"></span><${Foot} home=${home} theme=${theme} alone=${alone} shape=${shape} assistant=${at.view === "assistant"} /></nav>`;

// Both widths use the same controls. The browser keeps focus inside an open picker.
const Picker = ({ id, title, children }) => html`<dialog class="hpicker" id=${id} aria-label=${title}><header>${title}<button type="button" aria-label="Close" data-dismiss><${Icon} name="x" /></button></header>${children}</dialog>`;
const Repos = ({ at, home, repo, find }) => html`<${Picker} id="repos" title="Filter by repo">
  <label class="hlookup"><${Icon} name="search" /><input type="search" aria-label="Find a repo" placeholder="Find a repo" /></label>
  <div class="hchoice legend"><span>Repository</span><span>Working</span><span>Needs you</span></div>
  ${[{ root: null, label: "All repos", icon: "list" }, ...home.repos].map((r) => {
    const { working, needs } = talliesOf(home, r.root), [count, why] = needsSay(needs, home);
    return html`<a class="hchoice" key=${r.root ?? ""} data-repo=${r.label} aria-label=${r.label + ", " + (atLeast(working, home) || (why ? "?" : "0")) + " working, " + count + " need you"} href=${placeHref(toRepo(at, r.root), repo === r.root ? find : { ...find, label: null })} aria-current=${repo === r.root ? "true" : null} title=${why ?? r.label}>
      <span><${Icon} name=${r.icon} /><span class="ell">${r.label}</span>${repo === r.root ? " ✓" : ""}</span><span class="gr">${atLeast(working, home) || (why ? "?" : "")}</span><b>${count === "0" ? "" : count}</b></a>`;
  })}<p hidden>No repo matches.</p></${Picker}>`;

const Find = ({ at, find, data, name, q, removals }) => {
  const backlog = at.view === "backlog", hint = backlog ? "Search issues" : "Search tracks", picked = find.label ?? [];
  const to = (over) => placeHref(at, { ...find, ...over }), chip = (href, on, text) => html`<a key=${text} href=${href} class=${"chip" + (on ? " on" : "")} aria-current=${on ? "true" : null}>${text}</a>`;
  return html`<form method="get" action=${backlog ? "/backlog" : placeHref(at)} class="hsearch">
    ${backlog ? html`<${Hidden} fields=${{ ...(at.repo ? { repo: at.repo } : {}), ...(at.group === "status" ? { group: "status" } : {}), ...(at.shape ? { view: at.shape } : {}), ...(find.by ? { by: find.by } : {}), label: picked }} />` : null}
    <${Icon} name="search" />${name ? html`<span class="ell">${name}</span>` : null}<input type="search" name="q" defaultValue=${q} placeholder=${hint} aria-label=${hint} autocomplete="off" />
    <kbd>/</kbd><button type="button" class="herase" aria-label="Clear search"><${Icon} name="x" /></button><button class="hfinish">Done</button></form>
    ${backlog && (data || removals.length) ? html`<${Picker} id="filters" title="Filters">${removals}${data?.filters.map((f) => chip(to({ by: f.key === "all" ? null : f.key }), f.on, f.label))}${data?.labels.map((l) => chip(to({ label: l.on ? picked.filter((x) => x !== l.name) : [...picked, l.name] }), l.on, l.name + " " + l.count))}<a class="hreset" href=${placeHref(clearFilters(at))}>Clear all filters</a></${Picker}>` : null}`;
};

const ViewBar = ({ at, repo, home, backlogs, off, find, name, result, active }) => {
  const { needs } = talliesOf(home, repo), [count, why] = needsSay(needs, home), q = at.q ?? find.q ?? "", tracks = at.view === "home";
  const fields = tracks ? filtersOf(home) : [], data = at.view === "backlog" && repo && backlogs[repo] !== "failed" ? backlogs[repo] : null;
  const picks = fields.filter((f) => at[f.key]).map(({ key, label, choices }) => [label, choices.find(([v]) => v === at[key])?.[1] ?? at[key], placeHref({ ...at, [key]: null })]);
  if (find.by) picks.push(["Author", find.by, placeHref(at, { ...find, by: null })]);
  for (const label of find.label ?? []) picks.push(["Label", label, placeHref(at, { ...find, label: find.label.filter((l) => l !== label) })]);
  const clear = placeHref(clearFilters(at)), extra = q ? picks.length : picks.length - 1;
  const removals = picks.map(([label, value, href]) => html`<a class="hremove" href=${href} aria-label=${"Remove " + label + " " + value}><span>${label} · </span><span class="ell">${value}</span><${Icon} name="x" /></a>`);
  return html`<div class="hbar" id="hbar">${at.view !== "assistant" && hasWork(home) ? html`<div class="hfilter" role="group" aria-label="Filter">
    <button class="hrepos" data-picker="repos" aria-haspopup="dialog" aria-pressed=${!!repo} title=${name ?? "All repos"}><span class="ell">${name ?? "All repos"}</span><${Icon} name="chevron-down" /></button>
    <a class=${"hneeds" + (tracks ? "" : " phone")} href=${placeHref(toNeeds(at))} aria-current=${at.needs ? "true" : null} title=${why}>Needs you <b class=${needs ? null : "z"}>${count}</b></a>
    ${tracks || data || picks.length ? html`<button class="hadd" data-picker="filters" aria-label="Filters" aria-haspopup="dialog"><${Icon} name="plus" /><span>Filter</span><${Icon} name="funnel" cls="compact" /></button>` : null}
    <${Find} key=${at.view} at=${at} find=${find} data=${data} name=${name} q=${q} removals=${removals} />
    ${removals}
    ${extra > 0 ? html`<button class="hextra" data-picker="filters" aria-haspopup="dialog" aria-label=${extra + " more filters"}>+${extra}</button>` : null}
    <span class="hsaved"><button class="hglass" aria-label=${q ? "Edit search " + q : "Search"}><${Icon} name="search" /><span class="ell">${q}</span></button>${q ? html`<button class="herase" aria-label="Clear search"><${Icon} name="x" /></button>` : null}</span>
    ${active || at.view === "backlog" ? html`<${Result} result=${result} /><a class="hclear" hidden=${!active} href=${clear}>Clear all</a>` : null}
    <${Repos} home=${home} at=${at} repo=${repo} find=${find} />
    ${tracks ? html`<${Picker} id="filters" title="Filters">${removals}${fields.map(({ key, label, choices }) => html`<details name="filters"><summary>${label}<span>›</span></summary>
      ${choices.map(([v, text]) => html`<a aria-current=${at[key] === v ? "true" : null} href=${placeHref({ ...at, [key]: at[key] === v ? null : v })}>${text}${at[key] === v ? " ✓" : ""}</a>`)}
      ${!choices.length ? "None available" : null}</details>`)}
      <div class="hgroup">Group by${["repo", "status"].map((g) => html`<a aria-current=${at.group === g ? "true" : null} href=${placeHref({ ...at, group: g })}>${g === "repo" ? "Repo" : "Status"}${at.group === g ? " ✓" : ""}</a>`)}</div>
      <a class="hreset" href=${clear}>Clear all filters</a></${Picker}>` : null}
  </div>` : null}<nav class="hviews" aria-label="Views">${NAV_VIEWS.map(([v, name]) => { const n = v === "assistant" ? null : countSay(v, null, home, backlogs);
    return html`<a key=${v} class=${at.view === v ? "on" : null} data-view=${v} href=${viewHref(at, v)} aria-current=${at.view === v ? "page" : null} aria-label=${name + (n === null ? "" : ", " + plural(n, v === "backlog" ? "open issue" : "track", v === "backlog" ? "open issues" : "tracks"))}><${Icon} name=${"v-" + v} />${n === null ? null : html`<span class="num" title=${v === "backlog" ? null : partial(home)}>${n}</span>`}</a>`; })}</nav><${StartLink} off=${off} repo=${repo} cls=" round"><${Icon} name="plus" /></${StartLink}></div>`; };

// One empty state (screenOf in logic.js): what is empty, why, and one next action.
const Empty = ({ screen: { kind, title, text, act, link }, off, repo }) => (kind === "loading"
  ? html`<div class="hskel" aria-busy="true"><span class="sr">${title}</span>${[1, 2, 3].map((n) => html`<div class=${"hsk w" + n}><i></i><i></i><i></i></div>`)}</div>`
  : html`<div class="hnil" data-empty=${kind}><b>${title}</b>${text ? html`<p>${text}</p>` : null}<div class="do">${act.again ? html`<${Post} action="/refresh" fields=${{ repo: repo ?? "" }}><button class="hb key">${act.label}</button></${Post}>` : "start" in act ? html`<${StartLink} off=${off} repo=${act.start}><${Icon} name="plus" />${act.label}</${StartLink}>` : html`<a class="hlink" href=${act.href}>${act.label}</a>`}${link ? html`<a class="hlink" href=${link.href} target="_blank" rel="noreferrer">${link.label}</a>` : null}</div></div>`);

const Result = ({ result }) => result && html`<span class="hresult" aria-live="polite" title=${result.title}><span hidden=${!result.active}><span>${result.n}</span> of </span>${result.total}</span>`;

const Heading = ({ g, count, plus }) => html`<div class="hgh">${g.icon ? html`<${Icon} name=${g.icon} cls=${g.none ? "off" : ""} />` : html`<span class="hgi"></span>`}<h2>${g.label}</h2><span class="hcnt">${count}</span><span class="grow"></span>${plus}</div>`;
// What a repository's heading counts, and its own Start work: a + beside tracks, words where nobody works. The Floor has the + at the head of each line.
const Counts = ({ g }) => (g.needs || g.working ? html`${g.needs ? html`<b>${plural(g.needs, "needs you", "need you")}</b>` : null}${g.working ? html`<span>${g.working} working</span>` : null}` : g.idle);
const RepoStart = ({ g, off, plus = g.rows.length > 0 }) => (!g.root ? null : off ? html`<button type="button" class=${plus ? "hplus" : "hb flat"} disabled title=${off} aria-describedby=${whyId(off)} aria-label=${"Start work in " + g.label}>${plus ? html`<${Icon} name="plus" />` : "Start work"}</button>` : html`<a class=${plus ? "hplus" : "hb flat"} href=${hrefOf({ page: "start", params: { repo: g.root } })} aria-label=${"Start work in " + g.label} title=${"Start work in " + g.label}>${plus ? html`<${Icon} name="plus" />` : "Start work"}</a>`);
const Groups = ({ at, screen, home, repo, open, off, now }) => { const at0 = home.here?.root ?? "", all = !repo, status = at.group === "status";
  if (at.view === "done") { const rows = screen.groups[0].rows, n = removables(rows).length;
    return html`${n ? html`<div class="hsay hrm"><p>${plural(rows.length, "track", "tracks")} · ${plural(n, "local worktree", "local worktrees")}</p><button type="button" class="hb flat" data-remove-worktrees>Remove worktrees…</button></div>` : html`<p class="hsay">Cooled: ${plural(rows.length, "track is done and needs", "tracks are done and need")} nothing more.</p>`}<ul class="hrows hsheet">${rows.map((row) => html`<${DoneRow} key=${row.key} row=${row} all=${all} picks=${home.picks[row.root]} repo=${at0} open=${open === row.key} now=${now} />`)}</ul>`; }
  if (at.view === "backlog") return html`<div id="bl" class="hsheet">${screen.groups.map((g) => { const n = g.failed ? "" : plural(g.rows.length, "open issue", "open issues");
    return html`<section class="hgrp" key=${g.key}>${all ? html`<${Heading} g=${g} count=${n} />` : html`<p class="hsay">${n}</p>`}${g.failed ? html`<div class="hquiet hfail">Could not read the issues.<${Post} action="/refresh" fields=${{ repo: g.root }}><button class="hb flat">Try again</button></${Post}></div>` : null}<ul class="hrows">${g.rows.map((r) => html`<${IssueRow} key=${r.number} row=${r} root=${g.root} off=${off} open=${open === "issue:" + g.root + "#" + r.number} />`)}</ul></section>`; })}<p class="hquiet" id="nomatch" hidden>No issue matches.</p></div>`;
  const rows = (g) => html`<ul class="hrows">${g.rows.map((row) => html`<${ListRow} key=${row.key} row=${row} picks=${home.picks[row.root]} repo=${at0} status=${status} open=${open === row.key} now=${now} />`)}</ul>`;
  return html`<div class="hcols" aria-hidden="true"><span></span><span>Track</span><span class="k-ph">Status / phase</span><span class="k-pl">Plan</span><span class="k-ac">Last 2 hours</span><span class="k-is">Issue</span><span class="k-ru">Runs in</span><span class="k-pr">PR</span><span>Last</span><span></span></div>${screen.groups.map((g) => { if (status) return html`<section class="hgrp" key=${g.key}><${Heading} g=${g} count=${g.none ? "" : g.rows.length} />${g.none ? html`<p class="hquiet">${g.none}</p>` : rows(g)}</section>`;
    return html`<section class=${"hgrp" + (g.rows.length ? "" : " hidle")} key=${g.key}><${Heading} g=${g} count=${html`<${Counts} g=${g} />`} plus=${html`<${RepoStart} g=${g} off=${off} />`} />${g.rows.length ? rows(g) : null}</section>`; })}`; };

// --- The Floor: one line for each repository, a column for each phase, a token for each track (floorOf in logic.js). Class names start with f; their CSS is FLOOR_CSS in page.js. ---
// line, column: where it stands, for the keys (homeKey). A yellow or a red valve behind a token: nothing goes on until the person acts.
// The action below the summary keeps its space until selection, focus or hover. Release stays visible.
const Token = ({ row, line, column, repo, open }) => {
  const { t } = row, { button, more } = buttonOf(row, repo), icon = iconOf(row), [word, ask] = statusWords(row), group = t.status.group, note = t.plan ? t.plan.done + "/" + t.plan.total : t.phase ? "" : "no phase", release = ask === "Release";
  const quiet = open ? "" : rowLine(row, false) || (!row.url && t.pr ? "#" + t.pr.number : "");
  return html`<li class=${"fslot g-" + group}><article class=${"ftok g-" + group + (open ? " fon" : "")} data-row=${row.key} data-lane=${row.lane} data-line=${line} data-column=${column} tabindex="-1"><${Title} row=${row} /><div class="fst">${icon ? html`<${Icon} name=${icon} cls="hgl" />` : null}<${Status} row=${row} word=${word} more=${more} open=${open} />${ask ? html`<span class="sr">${ask}</span>` : null}<span class=${t.plan ? "hpn" : "hpn empty"}>${note}</span>
<p class="hsb"><${Quiet} row=${row} out=${true} />${row.deliveries.length ? html`<${Undelivered} texts=${open ? [] : row.deliveries} />` : html`<span class="hnt">${quiet}</span>`}</p><${Act} row=${row} button=${release ? null : button} open=${open} /></div>${release && button && !open ? html`<div class="fgo"><${RowButton} button=${button} row=${row} /></div>` : null}</article>${needsMe(row) && column < 5 ? html`<svg class="fvl" viewBox="0 0 16 16" aria-hidden="true"><path class=${group === "stuck" ? "p-r" : "p-y"} d="M1 1v14l14-14v14z" /></svg>` : null}</li>`;
};
// The open part of a token is as wide as its line, under it: a column is too narrow for a question. It has the row's key, so what is typed in it is the row's, as in the list.
const Floor = ({ at, screen, home, repo, open, off }) => { const at0 = home.here?.root ?? "", done = countSay("done", repo, home), lines = floorOf(screen.groups);
  return html`<div class="floor"><div class="fcols"><span></span>${PHASES.map((name, i) => html`<b key=${name} class=${lines.some((g) => g.columns[i].length) ? null : "off"}>${name}${i === 5 && done !== null ? html` <small title=${partial(home)}>${done} this week</small>` : null}</b>`)}</div>${lines.map((g, line) => { const on = g.rows.find((r) => r.key === open), start = g.rows.length ? null : html`<${RepoStart} g=${g} off=${off} />`;
    return html`<section class=${"fline" + (g.rows.length ? "" : " fidle")} key=${g.key} aria-label=${g.label}><div class="fhd"><h2><a class="fnm" href=${g.root ? placeHref(toRepo(at, repo ? null : g.root)) : null} title=${g.label + (repo ? ": show all repos" : ": show only this repo")}>${g.icon ? html`<${Icon} name=${g.icon} />` : null}<b>${g.label}</b></a></h2><${RepoStart} g=${g} off=${off} plus=${true} /><span class="hcnt"><${Counts} g=${g} /></span></div>${g.columns.map((rows, column) => (rows.length
      ? html`<ul class="fcell" role="list" key=${column} aria-label=${PHASES[column]}>${rows.map((row) => html`<${Token} key=${row.key} row=${row} line=${line} column=${column} repo=${at0} open=${row === on} />`)}</ul>`
      : html`<div class="fcell fnil" key=${column}>${column ? null : start}</div>`))}${on ? html`<div class="fpanel"><div class="fopen" key=${"open:" + on.key} data-row=${on.key}><b class="fowner">${on.title}</b><${Open} row=${on} picks=${home.picks[on.root]} repo=${at0} /></div></div>` : null}</section>`; })}</div>`; };

// The three list views in their shell. at: placeOf the address. find: the Backlog's { q, by, label }. backlogs: root -> GET /api/backlog's data or "failed". failed: the last read of Home failed. open: the key of the row whose open part is drawn.
// theme: "light" or "dark", as it is drawn. width: the window's, in px: it says whether the Floor has room (drawnOf). track: what Track takes, when one is open: beside the list, or in its place (frame "page").
export const Lists = ({ at, find = {}, home = null, backlogs = {}, failed = false, open = null, theme = "light", width = 0, rail = "full", track = null, now = Date.now() }) => {
  const drawn = drawnOf(at, width), screen = screenOf({ ...at, group: drawn.group }, { home, backlogs, failed, find }), offered = drawn.offered && hasWork(home), repo = filterOf(at, home), off = startOff(home), head = headOf(at, home), rows = screen.kind === "rows", { needs } = talliesOf(home, repo), onHome = at.view === "home" && rows, [, why] = needsSay(needs, home);
  const all = home?.warns ?? [], warns = screen.kind === "engine" ? [] : screen.text && screen.text === all[0] ? all.slice(1) : onHome && why && !home.countKnown ? [why, ...all.slice(1)] : all; // the reason is said once
  const page = track?.frame === "page", row = track && rowAt(home, openOf(track.route)?.path), root = track?.data?.t.repo?.root ?? row?.t.repo?.root ?? null, floor = drawn.floor && rows;
  const active = !!(repo || at.needs || at.q || at.phase || at.status || at.runsIn || at.pr || find.by || find.q || find.label?.length);
  const total = countSay(at.view, null, home, backlogs), n = screen.groups?.reduce((sum, g) => sum + g.rows.length, 0) ?? 0;
  const result = total === null || (at.view !== "backlog" && unsure(home) !== null) ? null : { n, active, title: at.view === "backlog" ? null : partial(home), total: at.view === "backlog" ? plural(total, "issue", "issues") : plural(total, "track", "tracks") };
  const list = page ? null : html`<div class="hmain"><header class="htop"><a class="hlogo2" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /></a><h1 tabindex="-1">${head.view}</h1><${Result} result=${result} /><button type="button" class="hcontrols" data-picker="controls" aria-haspopup="dialog" aria-label="Home controls">•••</button>${offered ? html`<${Flip} label="View" a="List" b="Floor" on=${drawn.floor} href=${placeHref(toShape(at))} />` : null}${at.view === "home" && hasWork(home) && !drawn.floor ? html`<${Flip} label="Group" a="Repo" b="Status" on=${at.group === "status"} href=${placeHref(toGroup(at))} />` : null}<span class="grow"></span><${StartLink} off=${off} repo=${repo}><${Icon} name="plus" />Start work <kbd>N</kbd></${StartLink}></header>
<${ViewBar} at=${at} repo=${repo} home=${home} backlogs=${backlogs} off=${off} find=${find} name=${head.repo} result=${result} active=${active} />
<${Picker} id="controls" title="Home controls"><${Foot} home=${home} theme=${theme} /></${Picker}><main class="hlist" data-home>${home?.refreshing ? html`<i id="loading" hidden></i>` : null}<${CodeWarning} changed=${!!home?.codeChanged} />${off && home?.repos.length ? html`<p class="note" id="nowhere">Start work is off: ${off}</p>` : null}${warns.length ? html`<p class="hwarn"><${Icon} name="triangle-alert" /><span>${warns.join(" · ")}</span></p>` : null}${(home?.machines ?? []).map((m) => { const says = machineSays(m, now); return says ? html`<p class="hwarn" key=${m.name} data-machine=${m.name}>${(m.reading || m.old) && !m.why ? null : html`<${Icon} name="triangle-alert" />`}<span>${says}</span></p>` : null; })}${floor ? html`<${Floor} at=${at} screen=${screen} home=${home} repo=${repo} open=${open} off=${off} />` : rows ? html`<${Groups} at=${{ ...at, group: drawn.group }} screen=${screen} home=${home} repo=${repo} open=${open} off=${off} now=${now} />` : html`<${Empty} screen=${screen} off=${off} repo=${repo} />`}<div class="hfoot"><${MachineLinks} home=${home} /></div></main></div>`;
  const r = railOf({ chosen: rail, width, floor: floor && !page, peek: !!track && !page });
  return html`<div class=${"hm" + (track ? page ? " pg" : " pk" : "") + (floor && !page ? " flr" : "") + (r.slim ? " slim" : "")}><${ViewRail} at=${at} home=${home} backlogs=${backlogs} theme=${theme} alone=${page} rail=${r} shape=${offered && !page ? (drawn.floor ? "list" : "floor") : null} />${list}${track ? html`<${Track} key="track" ...${track} row=${row} icon=${home?.repos.find((r) => r.root === root)?.icon ?? null} />` : null}</div>`;
};

const Refresh = ({ fields }) => html`<${Post} action="/refresh" fields=${fields}><button class="icon rf" title="Refresh" aria-label="Refresh"><${Icon} name="refresh-cw" /></button></${Post}>`;
const CodeWarning = ({ changed }) => html`<div data-code-warning hidden=${!changed}><p class="note">${CODE_CHANGED} <button type="button" class="btn" data-update="open">Update or restart</button></p></div>`;
const ASSISTANT_SETTINGS = "/settings?section=agents";
const AssistantOff = ({ text }) => html`<div class="assistant-off"><p role="status">${text}</p><a class="hlink" href=${ASSISTANT_SETTINGS}>Assistant settings</a></div>`;
export const Assistant = ({ chat, home, backlogs, theme, width, rail, onToast, onChanged }) => {
  const at = { view: "assistant" }, off = startOff(home), r = railOf({ chosen: rail, width });
  return html`<div class=${"hm assistant" + (r.slim ? " slim" : "")}><${ViewRail} at=${at} home=${home} backlogs=${backlogs} theme=${theme} rail=${r} />
    <main class="track assistant-page" aria-label="Assistant">
      <header class="htop"><a class="hlogo2" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /></a><h1 tabindex="-1">Assistant</h1><span class="grow"></span>
        ${chat?.id ? html`<span class="assistant-auto">Auto</span>` : null}<a class="btn icon" href=${ASSISTANT_SETTINGS} title="Assistant settings" aria-label="Assistant settings"><${Icon} name="settings" /></a>
        <${StartLink} off=${off}><${Icon} name="plus" />Start work <kbd>N</kbd></${StartLink}>
      </header>
      <p class="assistant-scope">General chat · All projects</p>
      ${chat?.id ? html`<${Chat} key=${chat.id} chat=${chat} onToast=${onToast} onChanged=${onChanged} />` : chat?.off ? html`<${AssistantOff} text=${chat.off} />` : html`<p class="assistant-off" role="status">Loading chat…</p>`}
      <${ViewBar} at=${at} home=${home} backlogs=${backlogs} off=${off} find=${{}} />
    </main></div>`;
};

// --- An open track (GET /api/track): beside the list (frame "peek") or alone (frame "page"). One component for both. Its CSS is TRACK_CSS in page.js; class names that are its own start with t. ---
// route: the address, from which every link here is made (toTab, toFull, toClosed in logic.js). place: { repo, track, tab }, where a tap comes back to.
const TAB_ICONS = { chat: "v-assistant", overview: "chart-column", plan: "list", design: "book-open", terminal: "app-window", pr: "s-review" };
const CONTENT = ["design", "plan", "pr", "terminal"];
const marker = (item, state, phase) => {
  if (!CONTENT.slice(0, 3).includes(item.key)) return {};
  const active = state.tone === "work" && state.phase === phase?.word && ({ design: "Designing", plan: "Planning", pr: "Reviewing" })[item.key] === state.phase || item.key === "pr" && state.pr.checks?.running > 0;
  return { "data-content": item.key, "data-empty": item.empty ? "true" : "false", "data-active": active ? "true" : "false" };
};
export const Tabs = ({ tabs, route, chat, state, phase }) => html`<nav class="tabs" role="tablist" aria-label="Track">${["chat", ...CONTENT].flatMap((key) => {
  const item = tabs.find((t) => t.key === key); if (!item || (key === "chat" && !chat)) return [];
  return html`<a key=${key} ...${marker(item, state, phase)} role="tab" href=${hrefOf(toTab(route, key))} class=${item.on ? "on" : null} aria-selected=${item.on ? "true" : "false"} tabindex=${item.on || (!tabs.some((t) => t.on && t.key !== "overview") && key === (chat ? "chat" : "design")) ? "0" : "-1"}><${Icon} name=${TAB_ICONS[key]} /><small>${item.label}</small><${ContentStatus} item=${item} /></a>`;
})}</nav>`;
const ContentStatus = ({ item }) => CONTENT.slice(0, 3).includes(item.key) ? html`<span class="sr content-status"></span>` : null;
const Line = ({ line: l }) => html`<div class="row dense"><span class="ref">${l.ref}</span><span class="t">${l.title}</span><span class="meta">${l.meta}</span><${Out} url=${l.url} label="Open on GitHub" /></div>`;
// The document editor. text and base are defaultValue: main.js keeps what is typed, and moves the base only with the sent text (a save with newer typing). back: the address with the editor closed.
export const Doc = ({ edit, place, back }) => html`<form key=${edit.file} method="post" action="/doc" class="docedit"><${Hidden} fields=${{ repo: place.repo, track: place.track, tab: place.tab, file: edit.file, branch: edit.branch }} /><input type="hidden" name="base" defaultValue=${edit.base} /><div class="line dbar"><span class="grow"></span><a href=${back} class="btn secondary">Cancel</a><button class="primary">Save</button></div><p class="meta">The document and its original version are each limited to 1 MiB UTF-8.</p><textarea name="text" aria-label=${"Text of " + edit.file} rows="30" spellcheck="false" defaultValue=${edit.text}></textarea></form>`;
const Nil = ({ name, title, text, children }) => html`<div class="hnil" data-empty=${name}><b>${title}</b>${text ? html`<p>${text}</p>` : null}<div class="do">${children}</div></div>`;
// A plan's tasks: done, the one it is at, and to come.
const Tasks = ({ list }) => { const at = list.findIndex((k) => !k.done);
  return html`<ol class="ttk">${list.map((k, i) => html`<li key=${k.n} class=${k.done ? "dn" : i === at ? "now" : null} aria-current=${i === at ? "step" : null}>${k.done ? html`<${Icon} name="check" />` : html`<i></i>`}<span>${k.done ? html`<span class="sr">Done: </span>` : null}${k.title}</span></li>`)}</ol>`; };
const CHECKS = [["passed", "c-passed"], ["failed", "c-failed"], ["running", ""]];
const Checks = ({ checks }) => { const list = CHECKS.filter(([k]) => checks?.[k] > 0); return list.length ? html`<span class="tck">${list.map(([k, cls], i) => html`${i ? ", " : ""}<span class=${cls}>${checks[k]} ${k}</span>`)}</span>` : null; };
const Block = ({ title, more = null, children }) => html`<section class="tbl"><h3>${title}${more ? html`<small>${more}</small>` : null}</h3>${children}</section>`;
// The activity strip, large: the list's own drawing, and over it one field for each 5 minutes that says what happened in it, under a pointer or after a tap.
const ActivityStrip = ({ activity: a, compact = false }) => html`<div class="tsp" role="group" aria-label=${(compact ? "Working. " : "") + activitySays(a)}><${Trace} activity=${a} bars=${4} align=${compact ? "xMinYMax meet" : null} />${bucketsOf(a).map((text, i) => html`<i key=${i} tabindex="-1"><span>${text}</span></i>`)}</div>`;
const Activity = ({ activity }) => html`<div class="tactivity"><${ActivityStrip} activity=${activity} compact=${true} /></div>`;
const Strip = ({ activity: a }) => html`<${Block} title="Last 2 hours">${a ? html`<${ActivityStrip} activity=${a} /><p class="tax" aria-hidden="true"><span>2 hours ago</span><span>1 hour ago</span><span>now</span></p>` : html`<p class="tno">No activity in the last 2 hours.</p>`}</${Block}>`;

// The design's mockups. A mockup is an agent's file: its HTML is drawn only in a frame with every sandbox lock on, from its own address (GET /mockup).
const Mockups = ({ items }) => {
  const folders = new Set(items.map((m) => m.id.split("/")[0]));
  return html`<div class="tms">${items.flatMap((m) => [html`<h3 key=${"h" + m.id} class="tmk" id=${"m-" + m.id}>${m.name}${folders.size > 1 ? html`<small>${m.id.split("/")[0]}</small>` : null}</h3>`,
    m.error ? html`<p key=${"e" + m.id} class="tno">${m.error}</p>` : m.src ? html`<iframe key=${m.src} class="tmf" sandbox="" loading="lazy" title=${m.name} src=${m.src}></iframe>`
      : html`<${Markdown} key=${"d" + m.id} tag="div" cls="doc" text=${m.html} />`])}</div>`;
};

// What the open tab shows. empty: tabEmpty's words, when there is nothing. steps: the row's own buttons, for an empty tab that the row's step fills.
export const Pane = ({ data: d, route, steps, empty = null }) => {
  const { pane, place, picks } = d, tab = (key, edit) => hrefOf(toTab(route, key, edit)), { state: s } = d.rail;
  if (empty) return html`<${Nil} name=${empty.key} title=${empty.title} text=${empty.text}>${empty.step ? html`<${Acts} row=${{ acts: steps }} picks=${picks} />` : null}<a class="hlink" href=${empty.act.href ?? tab(empty.act.tab)}>${empty.act.label}</a></${Nil}>`;
  const text = pane.html == null ? null : html`<${Markdown} tag="div" cls="doc" text=${pane.html} />`, tasks = pane.tasks?.length ? html`<${Tasks} list=${pane.tasks} />` : null;
  if (pane.kind === "overview") return null;
  if (pane.kind === "doc") return html`${tasks}${pane.edit ? html`<${Doc} edit=${pane.edit} place=${place} back=${tab(place.tab)} />` : pane.editable ? html`<p class="ted"><a href=${tab(place.tab, "1")} class="btn secondary">Edit</a></p>` : null}${pane.edit ? null : pane.mockupsError ? html`<p class="tno">${pane.mockupsError}</p>` : pane.mockups?.length ? html`<${Mockups} items=${pane.mockups} />` : null}${text}`;
  if (pane.kind === "pr") return html`<${Line} line=${pane.row} /><p class="tpr">${s.pr.state}${s.pr.review ? ", " + s.pr.review.toLowerCase() : ""}${Object.values(s.pr.checks ?? {}).some(Boolean) ? html` · <${Checks} checks=${s.pr.checks} />` : null}${typeof s.pr.ahead === "number" ? ` · ${plural(s.pr.ahead, "commit", "commits")} ahead of main` : ""}</p>${text}`;
  if (pane.kind === "terminal" && !pane.url) return pane.why || pane.retry
    ? html`<p role="alert">${pane.why ?? pane.said ?? "Could not open the shell."}</p>${pane.retry ? html`<button type="button" onClick=${pane.retry}>Try again</button>` : null}`
    : html`<p role="status">Opening shell…</p>`;
  if (pane.kind === "terminal") return html`<div class="terminal"><div><strong>Shell · ${d.t.repo.label}</strong><a class="hlink" href=${pane.url} target="_blank" rel="noreferrer">Pop out ↗</a></div>${pane.hint ? html`<span>${pane.hint}</span>` : null}<iframe key=${pane.url} src=${pane.url} title=${"Terminal for " + d.title}></iframe></div>`;
  return null;
};

const Overview = ({ data: d, route, showActs, page }) => {
  const { tasks, issues, error } = d.overview, tab = (key) => hrefOf(toTab(route, key)), { pr, agents, since } = d.rail.state;
  return html`<aside class="toverview" aria-label="Overview">${d.place.tab === "overview" && d.chat?.id ? html`<div class="tsheethead"><b>Overview</b><span class="grow"></span><a href=${tab("chat")} aria-label="Close"><${Icon} name="x" /></a></div>` : null}${page && d.place.tab === "overview" ? html`<${CodeWarning} changed=${d.codeChanged} />` : null}${error && (d.place.tab === "overview" || error !== d.error) ? html`<${Note} text=${error} />` : null}<div class="tofacts"><${Strip} activity=${d.t.activity} />
    ${CONTENT.map((key) => { const item = d.tabs.find((t) => t.key === key); return html`<div class="toitem"><a ...${marker(item, d.rail.state, d.t.phase)} href=${tab(key)}><${Icon} name=${TAB_ICONS[key]} /><b>${item.label}</b><span class="grow"></span><small>${key === "pr" && !pr.empty ? html`${item.count} · ${pr.state}${Object.values(pr.checks ?? {}).some(Boolean) ? html` · <${Checks} checks=${pr.checks} />` : null}` : item.count}</small><${ContentStatus} item=${item} /> ›</a>${key === "plan" && tasks.length ? html`<${Tasks} list=${tasks} />` : null}</div>`; })}
    ${issues.map((line) => html`<${Line} key=${line.ref} line=${line} />`)}<p class="tno">${d.t.branch}${typeof pr.ahead === "number" ? " · " + plural(pr.ahead, "commit", "commits") + " ahead of main" : ""}</p>${agents.map((a) => html`<p key=${a.address}>${a.address} · ${a.status}</p>`)}${since ? html`<p class="tno">${since}</p>` : null}</div>${showActs ? html`<${Acts} row=${{ acts: d.rail.acts.filter((a) => a.label !== OPEN_AGENT && a.post !== "/stop") }} picks=${d.picks} repo=${d.place.repo} />` : null}</aside>`;
};

// Measure the closed line at its actual width. A refresh must leave a reader's open disclosure alone.
const fitLine = (card = false, fold = false) => {
  let observer;
  return (el) => {
    observer?.disconnect();
    if (!el) return;
    const summary = el.firstElementChild, line = summary.firstElementChild;
    // A request arrives as rendered Markdown. Only its plain first line belongs in a summary.
    const questions = card ? el.querySelectorAll(".rq .q") : [];
    const question = questions[0]?.textContent.trim();
    if (question) line.textContent = question.split("\n", 1)[0];
    if (fold) return;
    const fit = () => {
      if (!el.clientWidth || (!card && el.open)) return;
      const clipped = questions.length > 1 || question?.includes("\n") || line.scrollWidth > line.clientWidth;
      if (card) {
        el.classList.toggle("long", clipped);
      } else {
        el.classList.toggle("more", clipped);
        summary.tabIndex = clipped ? 0 : -1;
      }
    };
    observer = new ResizeObserver(fit);
    observer.observe(el);
    fit();
  };
};

const StatusLine = ({ text }) => {
  const [first, ...rest] = text.trim().split("\n");
  return html`<details class=${rest.length ? "tln more" : "tln"} key=${text} ref=${rest.length ? null : fitLine()}>
    <summary><span class="ell">${first}</span><${Icon} name="chevron-down" /></summary>${rest.length ? html`<div>${rest.join("\n")}</div>` : null}
  </details>`;
};

// What the track needs from the person, or what it does now: the words, what is asked (the list's own Ask) and the row's buttons (its own Acts).
// What the header says already is not said again; with nothing else to say there is no card.
// fold: document tabs show a summary until the person opens the card.
const foldSays = (ask, title) => { const q = ask?.requests?.[0], picks = q?.permission || ask?.approve ? ["Allow", "Deny"] : q?.questions?.[0]?.choices.map((c) => c.label) ?? ask?.reply?.questions[0]?.options ?? []; return (title ?? "What it needs") + (picks.length ? ": " + picks.join(" / ") : ""); };
// first: no other button of the track is the yellow one (the foot's Open agent).
const Card = ({ data: d, ask, mine, first = true, fold = false, talks = false }) => {
  const request = ask?.requests?.[0], text = ask?.approve?.text ?? request?.permission?.command ?? ask?.reply?.questions?.[0]?.text ?? "";
  const long = text.includes("\n") || ask?.reply?.questions?.length > 1;
  const measure = !long && (!!text || !!request?.questions?.length);
  const identity = ask?.approve?.id ?? ask?.requests?.map((q) => q.id).join(":") ?? ask?.reply?.expectAsk;
  const { state: s, deliveries } = d.rail, acts = d.rail.acts.filter((a) => a.label !== OPEN_AGENT && (talks || a.post !== "/stop")), title = s.headline === statusWords(d)[0] ? null : s.headline, why = s.text && s.text !== title && !(d.t.line && s.text.endsWith(d.t.line)) ? s.text : null;
  return (title && mine) || why || ask || acts.length || deliveries.length ? html`<details key=${identity} class=${"tfo" + (long ? " long" : measure && !fold ? " measure" : "")} ref=${measure ? fitLine(true, fold) : null} open=${!fold}><summary><span class="ell">${text.trim().split("\n", 1)[0] || foldSays(ask, title ?? why)}</span><${Icon} name="chevron-down" /></summary><section class="tcd">${title && !(ask && /^(Question|The agent asked you something|Waiting for (an? )?answer)$/i.test(title)) ? html`<h3>${title}</h3>` : null}${why && !(ask && /^(Waiting for (an? )?answer|Waiting for you)$/i.test(why)) ? html`<p class="why">${why}</p>` : null}${deliveries.map((text) => html`<${Note} text=${text} />`)}${ask ? html`<${Ask} ask=${ask} place=${d.place} quiet=${true} noFreeReply=${talks && !!ask.reply?.questions.length} />` : null}${acts.length ? html`<${Acts} row=${{ acts }} picks=${d.picks} repo=${d.place.repo} you=${mine && !ask && first} />` : null}</section></details>` : null; };
const AssistantReview = ({ review, fields }) => review && html`<div class="assistant-review tcd" role="status">
  <h3>${{ waiting: "Waiting for review", active: "Review in progress", failed: "Review failed" }[review.state]}</h3>
  ${review.why ? html`<p class="why">${review.why}</p>` : null}
  ${review.state === "failed" ? html`<${Post} action="/chat/retry-review" fields=${{ ...fields, failure: review.failure }}><button class="btn">Retry review</button></${Post}>` : null}
</div>`;
const Phases = ({ t: { phase, status } }) => (phase ? html`<ol class="tph" aria-label="Phases">${PHASES.map((name, i) => html`<li key=${name} class=${i < phase.at ? "dn" : i === phase.at ? "now g-" + status.group : null} aria-current=${i === phase.at ? "step" : null}>${i === phase.at ? phaseWord(phase) : name}</li>`)}</ol>` : null);

// screen: trackScreen's. data: GET /api/track's, null while it loads. row: the track's row of Home, whose title and status stand here until then. icon: its repository's. under: the address of the list that a page goes back to. kept: the texts that a person typed on a track that is gone.
// low: the window is low (a phone held sideways, or its keyboard is up), so a chat gets the room of the phases and of its second line. tabindex -1: what is clicked takes the focus, and the keys that scroll are then its own (onKey in main.js).
// The chat is a pane of its own beside the tab's, so it stays as it is while another tab shows. It mounts when its tab is first shown (opened: chatShown in logic.js), not before. onToast, onChanged: mountChat's.
export const Track = ({ route, frame = "page", under = "/", screen, data: d = null, row = null, icon = null, kept = [], opened = false, low = false, onToast, onChanged }) => {
  const page = frame === "page", back = toClosed(route, under), close = hrefOf(back), known = screen.kind === "track" || screen.kind === "loading", t = known ? d?.t ?? row?.t ?? null : null, title = known ? d?.title ?? row?.title ?? "Track" : "Track";
  const { ask } = d?.rail ?? {}, asks = ask && (ask.requests || ask.approve || ask.reply?.questions.length) ? ask : null, visibleAsk = asks && !d?.pane.edit;
  const decision = d?.chat?.assistant && d.place.tab === "chat" && ask?.requests?.some((q) => q.kind === "build"), question = decision ? "View review decision" : "Needs you";
  const name = VIEWS.find(([v]) => v === back.page)[1], words = t && statusWords({ t }), mark = t && iconOf({ t });
  const head = html`<header class="thd" data-status=${t?.status.group}><div class="tl">${page ? html`<a class="tbk" href=${close} aria-label=${"Back to " + name}><${Icon} name="chevron-left" /><span>${name}</span></a>` : null}${t?.repo ? html`${icon ? html`<${Icon} name=${icon} />` : null}<b>${t.repo.label}</b>` : null}${t ? html`<span class="hbr ell">${t.branch}</span>` : null}<span class="grow"></span>${d ? html`<${Refresh} fields=${d.place} />` : null}${page ? null : html`${screen.kind === "track" ? html`<a class="btn icon" href=${hrefOf(toFull(route, d.place.repo))} title="Open full page" aria-label="Open full page"><${Icon} name="expand" /></a>` : null}<a class="btn icon" href=${close} title="Close" aria-label="Close"><${Icon} name="x" /></a>`}</div>
${title === t?.branch ? null : html`<${page ? "h1" : "h2"} class="ttt" tabindex="-1">${title}</${page ? "h1" : "h2"}>`}${words ? html`<div class=${"tst g-" + t.status.group}>${visibleAsk ? html`<button class="tjump" type="button" data-question aria-label=${question}>${question}</button>` : html`${words[0] === "Working" && t.activity ? html`<${Activity} activity=${t.activity} />` : null}${mark ? html`<${Icon} name=${mark} />` : null}<b>${words[0]}</b>${words[1] ? html`<span>${words[1]}</span>` : null}${visibleAsk || !t.line ? null : html`<${StatusLine} text=${t.line} />`}`}${t.plan ? html`<span class="tcount">${t.phase?.at === 2 ? "Build" : "Plan"} ${t.plan.done}/${t.plan.total}</span>` : null}${t ? html`<${Phases} t=${t} />` : null}</div>` : null}</header>`;
  const box = (more, rest) => html`<section class=${"track " + frame + more + (low ? " low" : "")} tabindex="-1" role=${page ? "main" : "complementary"} aria-label="Track">${head}${rest}</section>`;
  if (screen.kind === "loading") return box("", html`<div class="tbd"><div class="tpane" aria-busy="true"><span class="sr">Loading</span><div class="wbones" aria-hidden="true"><i></i><i></i><i></i></div></div></div>`);
  if (screen.kind !== "track") return box("", html`<div class="tbd"><div class="tpane" tabindex="-1"><${Nil} name=${screen.kind} title=${screen.title} text=${screen.text}>${screen.kind === "failed" ? html`<a class="hb key" href=${hrefOf(route)}>Try again</a>` : null}<a class="hlink" href=${close}>${page ? "Back to " + name : "Close"}</a></${Nil}>${screen.kind === "gone" && kept.length ? html`<${Block} title="What you typed here">${kept.map((text, i) => html`<textarea key=${i} readonly rows="4" aria-label="What you typed here">${text}</textarea>`)}</${Block}>` : null}</div></div>`);
  const mine = needsMe({ t }) || !!asks || d.rail.deliveries.length > 0, chat = d.pane.kind === "chat", empty = tabEmpty(d);
  const steps = d.rail.acts.filter((a, i) => !a.label.startsWith("Pause") && a.post !== "/stop" && !(a.done && i)); // Pause is the last one, and a "Started" after another button is Pause's
  const talks = chat && !!d.chat?.id, off = chat && d.chat?.off, open = d.rail.acts.find((a) => a.label === OPEN_AGENT) ?? null;
  const foot = footOf({ acts: d.rail.acts, ask, chat: d.chat?.id ? d.chat : null, edit: d.pane.edit, talks }), inBox = talks && !d.chat.assistant && open && !open.href && open.off !== NOT_IN_HERDR ? open : null;
  const questionHere = talks || (d.place.tab === "overview" && !d.chat?.id);
  const card = !d.pane.edit && (mine || (questionHere && asks)) ? html`<${Card} data=${d} ask=${questionHere ? asks : null} mine=${mine} first=${!foot?.open} fold=${!questionHere} talks=${talks} />` : null;
  const answer = talks && asks?.reply?.questions.length ? html`<${Post} key=${asks.reply.card + ":" + asks.reply.expectAsk} action="/reply" fields=${{ card: asks.reply.card, ...d.place, expectAsk: asks.reply.expectAsk }}><${ReplyText} answer=${true} /></${Post}>` : null;
  const review = d.chat?.assistant && html`<${AssistantReview} review=${d.chat.review} fields=${{ ...d.place, chat: d.chat.id }} />`;
  return box(" t-" + d.place.tab + (talks ? " talks" : "") + (d.chat?.id ? " has-chat" : ""), html`<${Tabs} tabs=${d.tabs} route=${route} chat=${!!d.chat?.id} state=${d.rail.state} phase=${d.t.phase} /><div class="tbd" role="tabpanel" aria-label=${d.tabs.find((x) => x.on).label}>${page ? html`${d.refreshing ? html`<i id="loading" hidden></i>` : null}` : null}<div class="tpane" tabindex="-1">${!chat && d.place.tab !== "overview" ? html`<div class="tsheethead"><b>${d.tabs.find((x) => x.on).label}</b><span class="grow"></span><button key=${d.place.tab} type="button" class="tsheetexpand" data-expand-sheet aria-label="Expand sheet" aria-expanded="false"><${Icon} name="expand" /></button><a href=${hrefOf(toTab(route, d.chat?.id ? "chat" : "overview"))} aria-label="Close"><${Icon} name="x" /><span>Back to ${d.chat?.id ? "Chat" : "track"}</span></a></div>` : null}${page && d.place.tab !== "overview" ? html`<${CodeWarning} changed=${d.codeChanged} />` : null}${d.error && d.place.tab !== "overview" ? html`<${Note} text=${d.error} />` : null}${talks ? null : card}${talks ? null : off ? html`<${AssistantOff} text=${off} />` : html`<${Pane} data=${d} route=${route} steps=${steps} empty=${empty} />`}</div>${d.chat?.id && (opened || chat) ? html`<${Chat} key=${d.chat.id} chat=${d.chat} hidden=${!chat} agent=${inBox} card=${talks ? [review, card] : null} answer=${answer} onToast=${onToast} onChanged=${onChanged} />` : null}${d.overview ? html`<${Overview} data=${d} route=${route} showActs=${!card} page=${page} />` : null}</div>${foot && (foot.reply || foot.open || foot.stop) ? html`<div class="tft">${foot.reply ? html`<${Ask} ask=${foot.reply} place=${d.place} unfold=${true} />` : null}${foot.open ? html`<${Acts} row=${{ acts: [foot.open.href ? { ...foot.open, href: hrefOf(toTab(route, "chat")) } : foot.open] }} repo=${d.place.repo} you=${mine && !asks} />` : null}${foot.stop ? html`<${Acts} row=${{ acts: [foot.stop] }} repo=${d.place.repo} />` : null}</div>` : null}${inBox?.focus ? html`<${Post} id="openagent" hidden action="/focus" fields=${withRepo(inBox.focus, d.place.repo)} />` : null}`);
};

// --- The Start work dialog, over Home. Class names start with w; their CSS is START_CSS in page.js. startSays in logic.js says what is chosen and what is missing. main.js reads data-pick: the choice a control makes. ---
// One question: its label, its controls and, when a start was refused about it (said.field), the reason.
const Asks = ({ label, name, said, children }) => html`<div class="wf" role="group" aria-label=${label}><span>${label}</span><div>${children}${said?.field === name ? html`<p class="wbad" role="alert">${said.text}</p>` : null}</div></div>`;
const Plate = ({ name, value, on, off = null, title = null, children }) => html`<button type="button" data-pick=${name} value=${value} aria-pressed=${on ? "true" : "false"} disabled=${!!off} title=${title}>${children}</button>`;
const Bones = ({ n = 1 }) => html`<div class="wbones" aria-hidden="true">${Array.from({ length: n }, () => html`<i></i>`)}</div>`;
// A select's options are written by selected, from the pick that main.js keeps: each change comes back to it, so the two never differ. empty: the words when nothing in the list is picked, null when something is.
const Picks = ({ name, label, empty, list, off = false }) => html`<select data-pick=${name} aria-label=${label} disabled=${off}>${empty ? html`<option key="" value="" disabled selected>${empty}</option>` : null}${list.map((o) => html`<option key=${"o" + o.value} value=${o.value} selected=${!empty && o.on} disabled=${!!o.off}>${o.label}</option>`)}</select>`;
// The issues to pick from, the picked one always among them, whatever else this part of the dialog says: what is sent is what is drawn. One that is closed says so, and a tap lets it go.
const Plates = ({ s }) => (s.issues.length ? html`<div class="wis">${s.issues.map((i) => html`<${Plate} key=${i.number} name="issue" value=${i.number} on=${i === s.issue} title=${i.closed ? "Remove #" + i.number : null}><span class="c">#${i.number}</span> <span>${i.closed ? "is not open now" : i.title}</span>${i.closed ? html`<${Icon} name="x" />` : null}</${Plate}>`)}</div>` : null);
const Issues = ({ d, s, pick, name, again }) => (d.issues === null ? html`<p class="wnote">GitHub did not answer, so the open issues of ${name} are not listed. ${again}</p><${Plates} s=${s} />`
  : !d.issues.length ? html`<p class="wnote">No open issues in ${name}. Describe the work above.</p><${Plates} s=${s} />`
  : html`<input type="search" class="wq" data-pick="q" defaultValue=${pick.q} placeholder=${"Or find an issue in " + name} aria-label="Find an issue" autocomplete="off" enterkeyhint="search" />
<${Plates} s=${s} />${s.none ? html`<div class="hnil" data-empty="nomatch"><b>No open issue in ${name} matches “${pick.q}”.</b><p>You can describe the work above instead.</p><div class="do"><button type="button" class="hlink" data-pick="q" value="">Clear the search</button></div></div>` : null}`);

// data: GET /api/start's, null while it loads. pick: what is chosen (startDrafts and startFill in logic.js). said: { text, bad, field } of the last start; the button says the step of a start on its way. form: the dialog's name (startKey); another one is drawn new. own: the data is the picked repository's; until then its place, mode and agent are not drawn, so another repository's are never tapped. draft: the address names one.
export const Start = ({ data: d, pick, failed = false, retry, said = null, form = "", draft = false }) => {
  const s = startSays(d, pick), loading = s.need === "load", repo = d?.repos.find((r) => r.root === pick.repo) ?? null, back = hrefOf({ page: "home" }), own = !!d?.repo && !!repo && !loading;
  const again = html`<a href=${retry} class="hlink">Try again</a>`, lost = failed ? html`<p class="wnote" role="alert">Could not reach web Home. ${again}</p>` : null, boxed = s.place?.key === "sandboxed";
  const what = draft ? d ? html`<p class="wdraft"><b>${d.draft?.title}</b><small>${d.draft?.line}</small></p>` : lost ?? html`<${Bones} n=${2} />`
    : html`<textarea key=${"text" + pick.swaps} data-pick="text" data-first=${pick.issue === null ? "" : null} rows="2" defaultValue=${pick.first} placeholder=${s.issue ? "Anything the agent should know about it (optional)" : "Describe the work in a sentence or two"} aria-label="What to do"></textarea><div class="wpics"><label class="wadd"><input type="file" class="sr" data-pics accept="image/png,image/jpeg,image/gif,image/webp" multiple aria-label="Add pictures" /><${Icon} name="image" />Add pictures</label><span>or paste or drop them here</span></div>
${pick.pics.length ? html`<div class="wths" role="list">${pick.pics.map((p) => html`<div key=${p.key} class=${"wth " + p.state} role="listitem"><img src=${p.url} alt=${p.name} /><button type="button" data-unpic=${p.key} aria-label=${"Remove picture " + p.name}><${Icon} name="x" /></button>${p.why ? html`<small>${p.why}</small>` : null}</div>`)}</div>` : null}${pick.text.trim() && !s.issue ? html`<label class="walso" key=${"also" + pick.swaps}><input type="checkbox" data-pick="also" defaultChecked=${pick.also} /> Also open an issue${pick.pics.length ? " with the pictures" : ""}, so it shows in the backlog if this stalls</label>` : null}
${!lost && own ? html`<${Issues} d=${d} s=${s} pick=${pick} name=${repo.label} again=${again} />` : html`<${Plates} s=${s} />${lost ?? (loading ? html`<div aria-busy="true"><span class="sr">Loading the issues</span><${Bones} n=${4} /></div>` : null)}`}`;
  const why = !said && s.need === "kind" ? s.kind?.off ?? null : null, offs = s.place ? s.kinds.filter((k) => k.off && k.off !== why) : []; // why: the reason of the agent that the button names. It stands beside the button, once, because the question can be under a phone's fold
  return html`<a class="shade" href=${back} aria-label="Close" data-close></a><div class="dlg wk" role="dialog" aria-modal="true" aria-label="Start work"><form key=${form} method="post" action="/start" class="start"><header class="whead"><h1>Start work</h1><a href=${back} class="wx" aria-label="Close" data-close><${Icon} name="x" /></a></header>
<div class="wb"><${Asks} label="Repo" name="repo" said=${said}>${d ? html`<div class="wpl">${(d.draft ? [repo] : d.repos).map((r) => html`<${Plate} key=${r.root} name="repo" value=${r.root} on=${r === repo}><${Icon} name=${r.icon} />${r.label}</${Plate}>`)}</div>` : html`<${Bones} />`}</${Asks}>
<${Asks} label="What to do" name="what" said=${said}>${what}</${Asks}>${d && !d.places ? null : html`
<${Asks} label="Where it works" name="place" said=${said}>${own ? html`<div class="wwh">${d.places.map((p) => html`<${Plate} key=${p.key} name="place" value=${p.key} on=${p === s.place} off=${p.off}><b>${p.label}</b><small>${p.off ?? p.text}</small></${Plate}>`)}</div>` : html`<${Bones} n=${3} />`}</${Asks}>
<${Asks} label="It may decide" name="mode" said=${said}>${own ? html`<div class="wpl">${d.modes.map(([key, label, text]) => html`<${Plate} key=${key} name="mode" value=${key} on=${key === pick.mode} title=${text}>${label}</${Plate}>`)}</div>` : html`<${Bones} />`}</${Asks}>
<${Asks} label="Agent" name=${said?.field === "model" ? "model" : "kind"} said=${said}>${own ? html`<div class="wtwo"><${Picks} name="kind" label="Agent" empty=${s.kind ? null : "Pick an agent"} list=${s.kinds.map((k) => ({ value: k.key, label: k.name, on: k === s.kind, off: k.off }))} />
<${Picks} key=${s.kind?.key} name="model" label="Model" empty=${pick.model && !s.model && !s.plain ? "Pick a model" : null} off=${s.plain || !s.kind?.models.length} list=${[{ value: "", label: "Default model", on: !s.model }, ...(s.kind?.models ?? []).map((m) => ({ value: m.value.split(":")[0], label: m.label, on: m === s.model }))]} /></div>
${offs.map((k) => html`<p class="wnote" key=${k.key}>${k.off}</p>`)}${s.kind?.none && !s.kind.off ? html`<p class="wnote">${s.kind.none} It starts with its own model.</p>` : null}${boxed ? html`<p class="wnote">${d.sandNote}</p>` : null}` : html`<${Bones} />`}</${Asks}>`}</div>
<footer class="wfoot"><p class=${"said" + (said?.bad ? " bad" : "")} aria-live="polite">${said?.field ? "" : said?.text ?? why ?? ""}</p><button class="hb key" disabled=${!!s.need}>${s.label}</button></footer></form></div>`;
};

// list: each toast has a key (its title and text). main.js closes one by its × (a.x).
export const Toasts = ({ list }) => html`<div class="toasts" id="toasts" aria-live="polite">${list.map((t) => html`<output key=${t.key} class=${"toast t-" + (t.tone === "stop" ? "stop" : "done")} data-sticky=${t.sticky ? 1 : 0} data-key=${t.key}><b>${t.title}</b><p>${t.text}</p><a class="x" href="" aria-label="Close">×</a></output>`)}</div>`;

// Asks before an answer that cannot be taken back; nothing has run. A link with data-close closes it (main.js) and runs nothing.
// confirm.list: the finished worktrees of removeAsk, all ticked. main.js writes a change of the ticks to the page only.
export const Confirm = ({ confirm, back }) => { const { list } = confirm;
  return html`<a class="shade" href=${back} aria-label="Cancel" data-close></a><div class=${"dlg " + (list ? "many" : "small")} role="dialog" aria-modal="true" aria-label=${confirm.title ?? "Confirm"}><header class="bar"><h1>${confirm.title ?? "Confirm"}</h1><span class="grow"></span><a href=${back} class="btn secondary" data-close>✕</a></header><${Post} action=${confirm.action} fields=${confirm.fields}><div class="pad confirm"><p>${confirm.text}</p>${list ? html`<label class="mall"><input type="checkbox" data-all defaultChecked />All ${list.length}</label><ul>${list.map((x) => html`<li key=${x.value}><label><input type="checkbox" name="track" value=${x.value} defaultChecked /><span class="mti">${x.title}${x.waiting ? html`<small>Its agent has an unanswered question</small>` : null}</span><span class="mrp">${x.repo}</span><span class="mrf">${x.ref}</span><span class="mag">${ago(x.last)}</span></label></li>`)}</ul>` : null}<div class="line"><span class="grow"></span><a href=${back} class="btn secondary" data-close>Cancel</a><button class="danger">${confirm.label}</button></div></div></${Post}></div>`; };

// Update and restart this machine's Forge. box: { phase, check, step, said, hand, off, boot }; main.js moves it. phase: checking, ready, running, failed, or reload (Home runs again, and a Start work text would be lost by a reload).
const UPDATE_ACTS = { update: "Update and restart", restart: "Restart", reload: "Load the page again" };
const updateWords = (text) => text.replace(/^Restarting muster serve…$/, "Restarting the agent service…")
  .replace(/^muster serve(?=:|$)/, "Agent service").replace(/^muster(?=:|$)/, "Forge tools")
  .replace(/^(Updated: |Has to wait for the Forge checkout: |Could not see if this is new: )(.+)$/, (_, prefix, tools) => prefix + tools.replace(/(^|, )muster(?=, |\.?$)/g, "$1Forge tools"));
export const UpdateBox = ({ box: { phase, check: c = null, step = "", said = "", hand = [], off = null, boot = null }, back }) => {
  const ready = phase === "ready", act = phase === "reload" ? "reload" : phase === "failed" || ready ? (boot === null ? null : c?.update ? "update" : "restart") : null, why = act && act !== "reload" ? off : null;
  const head = phase === "checking" ? "Looking for new code…" : phase === "running" ? step : !ready ? said : c.refused ? "Cannot update: " + c.refused : c.from ? `New code is ready: ${c.from} → ${c.to}` : c.update ? "New versions are ready." : `No new code is ready${c.now ? ` (${c.now})` : ""}.`;
  const rows = [["Will update", ready ? c.will : []], ["By hand", ready ? c.hand : hand], ["Up to date", ready ? c.same : []]].filter(([, list]) => list.length);
  const hint = phase === "running" ? "This can take 1 to 5 minutes. You can close this box: the work goes on." : phase === "reload" ? "A Start work text or a picture in a chat was not sent. Loading the page again drops it." : act ? "Agents keep running. Home is away for some seconds." : null;
  return html`<a class="shade" href=${back} aria-label="Close" data-close></a><div class="dlg small upd" role="dialog" aria-modal="true" aria-label="Update Forge on this machine"><header class="bar"><h1>Update Forge on this machine</h1><span class="grow"></span><a href=${back} class="btn secondary" aria-label="Close" data-close>✕</a></header><div class="pad confirm"><p aria-live="polite">${updateWords(head)}</p>${rows.length ? html`<dl class="rkv">${rows.map(([name, list]) => html`<dt>${name}</dt><dd>${name === "By hand" ? list.map((t) => html`<p>${updateWords(t)}</p>`) : list.map(updateWords).join(", ")}</dd>`)}</dl>` : null}${hint ? html`<p class="hint">${hint}</p>` : null}${why ? html`<p class="hint" id="noupdate">${why}</p>` : null}<div class="line"><span class="grow"></span><a href=${back} class="btn secondary" data-close>${phase === "running" || phase === "reload" ? "Close" : "Cancel"}</a>${act ? html`<button type="button" class="primary" data-update=${act} disabled=${!!why} aria-describedby=${why ? "noupdate" : null}>${UPDATE_ACTS[act]}</button>` : null}</div></div></div>`;
};

export const Shortcuts = ({ available: a, back }) => {
  const rows = [["1 / 2 / 3", "Home / Backlog / Done this week"], ...(a.search ? [["/", "Search"]] : []), ...(a.list ? [["j / k", "Next / previous row"]] : []), ...(a.peek ? [["Space", "Toggle peek"]] : []), ...(a.tabs ? [["[ / ]", "Previous / next track tab"]] : []), ...(a.full ? [["x", "Open peek as a full page"]] : []), ["Esc", "Close this guide"], ...(a.view ? [["f", "List / Floor"]] : []), ...(a.group ? [["g", "Group by repo / status"]] : []), ...(a.theme ? [["t", "Light / dark"]] : []), ...(a.rail ? [["\\", "Full rail / icons only"]] : [])];
  return html`<a class="shade" href=${back} aria-label="Close" data-close></a><div class="dlg small shortcuts" role="dialog" aria-modal="true" aria-label="Keyboard shortcuts"><header class="bar"><h1>Keyboard shortcuts</h1><span class="grow"></span><a href=${back} class="btn secondary" aria-label="Close" data-close>✕</a></header><dl class="pad">${rows.map(([key, text]) => html`<dt><kbd>${key}</kbd></dt><dd>${text}</dd>`)}</dl></div>`;
};

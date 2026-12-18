// Web Home's HTML: the loader core's lanes as one server-made page that fits a phone. Scripts: home/home.js on every page (toasts) and home/chat.js on the Chat tab: every button is still a form.
import { RELEASE_PICKS, pickValue, toastOf, rowCard, HOME_GROUPS, trackState, tabStep, EMPTY, WHERE, WAYS, MODE_Q, MODES, sandboxedLine, humanize, backlogRow, backlogCells, BACKLOG_FILTERS, labelCounts, pausedBranch, planTasks, ownsTree, deliveryLines, unavailable } from "./model.js";
import { markdown, markdownLines } from "./markdown.js";
import { cssVars } from "./design.js";
import { chatTab, CHAT_CSS } from "./chat-page.js";
import { ICONS, SVG_ATTRS } from "./app/icons.js";
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

// An icon from ./app/icons.js, inline. The name is ours, never a value from a form.
const icon = (name, cls = "") => `<svg class="i${cls ? " " + cls : ""}" aria-hidden="true" ${SVG_ATTRS}>${ICONS[name]}</svg>`;

export const link = (href, label, cls = "") => `<a href="${esc(href)}"${cls ? ` class="${esc(cls)}"` : ""}>${esc(label)}</a>`;

// fields: name -> value, or name -> list of values (one hidden input each, as a multi-select sends them).
// html: the button's content, already safe (an icon), with the label as its tooltip; else the label, escaped.
export const post = (action, fields, label, cls = "", html = null, extra = "") =>
  `<form method="post" action="${esc(action)}">${Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => `<input type="hidden" name="${esc(k)}" value="${esc(x)}">`)).join("")}<button${cls ? ` class="${esc(cls)}"` : ""}${html ? ` title="${esc(label)}" aria-label="${esc(label)}"` : ""}>${html ?? esc(label)}</button>${extra}</form>`;

export const matchQ = (issue, q) => {
  const n = String(q ?? "").toLowerCase();
  return !n || String(issue.title ?? "").toLowerCase().includes(n) || `#${issue.number}`.includes(n);
};

// The kit's rhythm (ui.js): 13px body, 12px secondary, 11px captions, radius 6, 28px controls, color only for state. A touch screen gets bigger controls.
// The Start form's rules by position, so no page needs a <style> of its own (style-src 'self'): the Nth choice of a .seg shows the Nth hint,
// and the Nth agent kind shows the Nth model block. ponytail: 8 positions; a ninth choice or agent kind shows no hint and no model block, raise SLOTS then.
const SLOTS = [1, 2, 3, 4, 5, 6, 7, 8];
const NTH = (n) => `:nth-child(${n} of :is(.mk,.mnone))`, AG = (n) => `form.start:has(.seg.agents label:nth-child(${n}) input:checked)`;
const BY_SLOT = SLOTS.map((n) => `.seg:has(label:nth-child(${n}) input:checked) ~ .seg-hint:nth-child(${n} of .seg-hint){display:block}`
  + `${AG(n)}:has(input[name=custom][value="1"]:checked) .mcol>.mk${NTH(n)}{display:block}`
  + `${AG(n)} .mcol>.mnone${NTH(n)}{display:block}`
  + `${AG(n)} .mcol:has(>.mnone${NTH(n)})>.seg{opacity:.45;pointer-events:none}`).join("");
export const CSS = `:root{${cssVars()};color-scheme:light dark;--bg:#fff;--fg:#18181b;--muted:#71717a;--dim:#a1a1aa;--border:#e4e4e7;--input:#d4d4d8;--raised:#f4f4f5;--hover:#f4f4f5;--sel:#e4e4e7;--primary:#18181b;--primary-fg:#fafafa;--you:light-dark(#a16207,#f5c542);--blocked:#dc2626;--working:#b45309;--done:#16a34a;--link:#2563eb;--surface:#fafafa}
@media(prefers-color-scheme:dark){:root{--bg:#161618;--fg:#e4e4e7;--muted:#a1a1aa;--dim:#71717a;--border:#2a2a2e;--input:#3f3f46;--raised:#27272a;--hover:#222226;--sel:#303036;--primary:#fafafa;--primary-fg:#18181b;--blocked:#f87171;--working:#e5c07b;--done:#86d38a;--link:#7ab7ff;--surface:#1e1e21}}
*{box-sizing:border-box}body{margin:0;padding-left:env(safe-area-inset-left);padding-right:env(safe-area-inset-right);background:var(--bg);color:var(--fg);font:13px/1.4 system-ui,-apple-system,sans-serif}
a{color:inherit}.grow{flex:1;min-width:0}.i{width:14px;height:14px;flex:none}.spin{animation:spin .9s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
body:has(#loading) .rf svg{animation:spin .9s linear infinite}
.bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 20px;border-bottom:1px solid var(--border);position:sticky;top:0;background:var(--bg);z-index:1}
.bar h1{font-size:15px;font-weight:600;margin:0}.sub{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}.also{font-size:12px;color:var(--muted)}.also a{color:var(--link)}
.warn{display:flex;align-items:center;gap:6px;min-width:0;font-size:11px;color:var(--working)}
main{display:flex;flex-direction:column;gap:2px;padding:0 12px 12px}
form{display:inline-flex;align-items:center;gap:6px;margin:0}
button,.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:28px;padding:0 10px;flex:none;border:1px solid transparent;border-radius:6px;background:transparent;color:var(--fg);font:500 12px system-ui,-apple-system,sans-serif;white-space:nowrap;text-decoration:none;cursor:pointer}
button:hover,.btn:hover{background:var(--hover)}button:disabled{opacity:.5;pointer-events:none}.icon{width:28px;padding:0}
.primary,.rec{background:var(--primary);color:var(--primary-fg)}.primary:hover,.rec:hover{background:var(--primary);opacity:.9}
.outline{border-color:var(--input)}.secondary,.bl .btn{background:var(--raised)}.danger{background:var(--blocked);color:var(--bg)}.danger:hover{background:var(--blocked);opacity:.9}
.menu{position:relative}.menu summary{list-style:none}.menu summary::-webkit-details-marker{display:none}.menu summary span{display:none}
.pop{position:absolute;right:0;bottom:calc(100% + 4px);z-index:2;display:flex;flex-direction:column;min-width:160px;padding:4px;border:1px solid var(--border);border-radius:6px;background:var(--surface);box-shadow:0 8px 24px #0006}.pop .opt{align-items:center;padding:5px 8px;border-radius:4px;font-size:12px}.pop .opt:hover{background:var(--hover)}@supports (anchor-name:--a){.menu>summary{anchor-name:--menu}.menu>.pop:not(.down){position-anchor:--menu;inset:auto;position-area:block-start span-inline-end;position-try-fallbacks:flip-block;margin:4px 0}}.pop.grid{display:grid;grid-template-columns:auto 1fr;gap:6px 12px;align-items:center;padding:10px 12px;min-width:0;width:max-content;max-width:calc(100vw - 24px)}.pop.grid b{font-size:12px;white-space:nowrap}.pop.grid span{display:flex;flex-wrap:wrap;gap:4px;align-items:center}.pop.grid button{height:26px;padding:0 8px;font-size:12px}.pop.grid i{font-style:normal;font-size:12px;color:var(--muted)}[data-row]:has(details.menu[open]){position:relative;z-index:3}.pop.down{top:calc(100% + 4px);bottom:auto;left:0;right:auto}.pop.down.r{left:auto;right:0}form:has(>.menu.pick){display:inline-flex;gap:4px;align-items:center}.pop a.opt{color:var(--fg);text-decoration:none}.pop .on{font-weight:600}.sec .menu .btn{margin-left:-6px;padding:0 6px;color:inherit}
input[type=text],input[type=search],input[type=password],textarea{height:28px;min-width:0;padding:0 8px;border:1px solid var(--input);border-radius:6px;background:var(--bg);color:inherit;font:12px system-ui,-apple-system,sans-serif}
input[type=text],input[type=search]{flex:1}textarea{display:block;width:100%;height:auto;padding:8px}input[type=radio],input[type=checkbox]{accent-color:var(--link);margin:0;flex:none}
.sec{display:flex;align-items:center;gap:6px;height:28px;margin-top:10px;padding:0 8px;font-size:12px;font-weight:500;color:var(--muted);list-style:none}.sec::-webkit-details-marker{display:none}
.sec .n{color:var(--dim)}summary.sec{cursor:pointer}details[open]>summary .chev{transform:rotate(90deg)}details.done>.row,details.done>.note{margin-top:2px}
.row{display:flex;align-items:center;gap:10px;min-width:0;padding:7px 8px;border-radius:6px}.row:hover{background:var(--hover)}.row.dense{min-height:30px;padding:0 8px}
.t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.two{display:flex;flex-direction:column;gap:1px;flex:1;min-width:0}.two .t{flex:none;font-weight:500}
.meta{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;color:var(--muted)}.dense>.meta{flex:none;max-width:240px}
.ref{width:48px;flex:none;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}a.ref{width:64px;color:var(--link);text-decoration:none}
.acts{display:flex;align-items:center;gap:4px;flex:none}.tone-blocked{color:var(--blocked)}.tone-working{color:var(--working)}.tone-done{color:var(--done)}.tone-idle{color:var(--dim)}
.row{position:relative;z-index:0}a.t{text-decoration:none}a.t::after{content:"";position:absolute;inset:0}.row .acts,.row a.ref{position:relative;z-index:1}
.tabs a{padding:8px 12px;border-bottom:2px solid transparent;color:var(--muted);text-decoration:none}.tabs a.on{border-bottom-color:var(--link);color:var(--fg);font-weight:600}.track .tabs{margin-top:10px;padding:0;overflow-x:auto;white-space:nowrap}.track .acts{flex-wrap:wrap;padding:0 8px}
.pill{border:1px solid var(--line,#888);border-radius:999px;padding:6px 14px;background:var(--bg,#fff);color:inherit;font:inherit;cursor:pointer}#newdata{position:fixed;bottom:calc(16px + env(safe-area-inset-bottom));left:calc(50% + (env(safe-area-inset-left) - env(safe-area-inset-right)) / 2);translate:-50% 0;z-index:10}#newdata[hidden]{display:none}.docedit textarea{width:100%;font:13px ui-monospace,SFMono-Regular,Menlo,monospace;field-sizing:content;min-height:50vh}.docedit{display:flex;flex-direction:column;align-items:stretch;gap:0}.dbar{position:sticky;top:0;z-index:1;padding:8px;background:var(--bg)}
.doc{padding:4px 8px;line-height:1.55;overflow-wrap:anywhere}.doc h1{font-size:18px}.doc h2{font-size:15px}.doc h3{font-size:13px}.doc a{color:var(--link)}.doc pre{padding:8px;overflow-x:auto;border-radius:6px;background:var(--raised);overflow-wrap:normal}.doc table{display:block;overflow-x:auto;border-collapse:collapse;overflow-wrap:normal}.doc th,.doc td{padding:4px 8px;border:1px solid var(--border);text-align:left}
.note{margin:0;padding:4px 8px;font-size:12px;color:var(--dim)}.said{margin:0;padding:6px 8px;font-size:12px;color:var(--muted)}.bad{color:var(--blocked)}
.toasts{position:fixed;left:max(20px,env(safe-area-inset-left));bottom:calc(20px + env(safe-area-inset-bottom));display:flex;flex-direction:column;gap:8px;width:min(400px,calc(100vw - 24px));z-index:9}
.toast{--t:var(--done);display:grid;grid-template-columns:1fr auto;gap:2px 10px;padding:11px 12px 11px 14px;border:1px solid var(--border);border-left:3px solid var(--t);border-radius:6px;background:var(--surface);box-shadow:0 10px 30px #0006;transition:opacity .25s,translate .25s;transition-delay:calc(sibling-index()*60ms)}
@starting-style{.toast{opacity:0;translate:0 12px}}
.toast.t-stop{--t:var(--blocked)}.toast b{font-weight:650}.toast p{margin:0;grid-column:1;font-size:12px;color:var(--muted)}.toast p:empty{display:none}.toast .x{grid-row:1/3;grid-column:2;align-self:start;color:var(--dim);font-size:16px;line-height:1;text-decoration:none}
.ask,.rq{display:flex;flex-direction:column;gap:6px;min-width:0}.ask{padding:6px 8px 6px 32px}.rq form{flex-wrap:wrap}.rq .note{padding:0;color:var(--muted)}
.rq form:has(>.qs){display:block}.qs{display:flex;flex-direction:column;gap:14px}.qb{display:flex;flex-direction:column;gap:6px;min-width:0;margin:0;padding:0;border:0}.qb legend{padding:0;margin-bottom:4px}.qs .opt{align-items:flex-start;padding:4px 6px;border-radius:6px}.qs .opt:hover{background:var(--hover)}.qs .opt input{margin-top:3px}.qs .opt>span{display:flex;flex-direction:column;min-width:0}.qs .opt .hint{flex:none;padding:0}.rq .hints{margin:0;font-size:12px;color:var(--muted)}.rq .hints b{font-weight:500}
.cap{display:flex;gap:6px;align-items:center;font-size:11px;color:var(--muted)}.cap b{font-weight:500}code{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}.q{overflow-wrap:anywhere}.q>*{margin:0}.q>*+*{margin-top:4px}.q ul,.q ol{padding-left:18px}.q a{color:var(--link)}.q pre,.q table{overflow-x:auto}.q pre{padding:8px;border-radius:6px;background:var(--raised);overflow-wrap:normal}.q table{border-collapse:collapse}.q th,.q td{padding:4px 8px;border:1px solid var(--border);text-align:left}:is(th,td).al-left,:is(.doc,.q) :is(th,td).al-left{text-align:left}:is(th,td).al-center,:is(.doc,.q) :is(th,td).al-center{text-align:center}:is(th,td).al-right,:is(.doc,.q) :is(th,td).al-right{text-align:right}
.chips{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:6px 12px;border-bottom:1px solid var(--border)}.caps{font-size:10.5px;font-weight:600;color:var(--muted)}
.cur{outline:2px solid var(--sel);outline-offset:-2px}
.chip{padding:3px 8px;border:1px solid transparent;border-radius:6px;background:var(--raised);font-size:11.5px;text-decoration:none}.chip.on{background:var(--sel);border-color:var(--fg)}
.seg{display:flex;border:1px solid var(--input);border-radius:6px;background:var(--bg);overflow:hidden}.seg label{flex:1;position:relative;text-align:center;padding:6px 10px;cursor:pointer;color:var(--muted);border-bottom:2px solid transparent}.seg input{position:absolute;opacity:0;pointer-events:none}.seg label:has(:checked){background:var(--raised);color:var(--fg);font-weight:600;border-bottom-color:var(--link)}.seg label:has(:focus-visible){outline:1px solid var(--link);outline-offset:-2px}
.seg-hint{display:none;margin:0;font-size:12px;color:var(--muted)}
.sect.two{display:grid;grid-template-columns:1fr 1fr;gap:6px 16px}.sect.two>div{display:flex;flex-direction:column;gap:6px;min-width:0}
.mk,.mnone,.mdraft,.msand{display:none}.mnone,.mdraft,.msand{margin:0;font-size:12px;color:var(--muted)}
${BY_SLOT}
.sect.nob{border:0}.said.nop{padding:0}#bl{padding-top:8px}
form.start:has(input[name=way][value=sandboxed]:checked) :is(.mdraft,.msand){display:block}
form.start:has(input[name=way][value=sandboxed]:checked):has(.mdraft) .mcol .seg{opacity:.45;pointer-events:none}
.sect{display:flex;flex-direction:column;gap:6px;flex:none;padding:10px 16px;border-top:1px solid var(--border)}.sect h2{margin:0;font-size:13px;font-weight:500}.sect.line{flex-direction:row;padding:12px 16px}.hint{font-size:12px;color:var(--muted)}
.back{position:fixed;inset:0;width:100%;height:100%;border:0;pointer-events:none}.shade{position:fixed;inset:0;background:#0008}
.dlg{position:fixed;left:calc(50% + (env(safe-area-inset-left) - env(safe-area-inset-right)) / 2);top:50%;transform:translate(-50%,-50%);display:flex;flex-direction:column;width:min(720px,calc(100vw - 24px));height:min(680px,calc(100dvh - 24px));max-width:calc(100vw - 24px - env(safe-area-inset-left) - env(safe-area-inset-right));overflow:hidden;border:1px solid var(--border);border-radius:10px;background:var(--surface);box-shadow:0 20px 60px #0008;transition:opacity .15s,translate .15s}
@starting-style{.dlg{opacity:0;translate:0 8px}}.dlg .list,.dlg .doc{overscroll-behavior:contain}
.dlg.wide{width:min(980px,calc(100vw - 24px));height:min(820px,calc(100dvh - 24px))}.dlg.small{width:min(440px,calc(100vw - 24px));height:auto;max-height:calc(100dvh - 24px);overflow-y:auto}.dlg .chips{flex:none}.dlg .bar{position:static;flex:none;padding:8px 12px;background:none}.dlg .bar h1{font-size:14px}.dlg input[type=text],.dlg input[type=search],.dlg textarea{background:var(--bg)}
.fill{display:flex;flex-direction:column;flex:1;min-height:0}.list{gap:2px;padding:0 8px 8px;overflow-y:auto}.pad2{flex:none;padding:10px 16px}
.tabr{position:absolute;opacity:0;pointer-events:none}.tabs{display:flex;flex:none;padding:0 16px;border-bottom:1px solid var(--border)}.tabs label{padding:8px 12px;border-bottom:2px solid transparent;color:var(--muted);cursor:pointer}
#from-issue:checked~.tabs label[for=from-issue],#from-scratch:checked~.tabs label[for=from-scratch]{border-bottom-color:var(--link);color:var(--fg);font-weight:600}.tabr:focus-visible~.tabs{outline:1px solid var(--link)}
#from-issue:checked~.p-scratch,#from-scratch:checked~.p-issue{display:none}
.opt{display:flex;align-items:baseline;gap:8px;min-width:0;cursor:pointer}.opt .lb{width:140px;flex:none}.opt .hint{flex:1;min-width:0;font-size:12px;color:var(--muted)}.opt b{font-weight:500}
.list .opt{align-items:center;flex:none;padding:7px 10px;border-radius:6px;text-decoration:none}.list .opt .meta{flex:none}.list .opt:hover{background:var(--hover)}.list .opt:has(:checked){background:var(--sel)}.list .ref{width:auto}
form.start{display:flex;flex-direction:column;align-items:stretch;gap:0;flex:1;min-height:0}.line{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.pad{padding:12px 20px}.pad p{margin:0 0 10px}
.dlg.small>form{display:block}.confirm{display:flex;flex-direction:column;gap:10px}.confirm p{margin:0}.confirm .hint{flex:none}.confirm .field{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)}.confirm .line{margin-top:6px}
body:has(.track){display:grid;grid-template-rows:auto minmax(0,1fr);height:100dvh;overflow:hidden}
main.track{display:grid;min-height:0;padding:0;container:track/inline-size}
.split{display:grid;grid-template-columns:minmax(0,1fr) var(--rail);min-height:0}
.twork{display:grid;grid-template-rows:auto minmax(0,1fr);min-height:0;min-width:0}
.tpane{overflow:auto;overscroll-behavior:contain;min-height:0;min-width:0}
.rail{display:flex;flex-direction:column;gap:20px;padding:18px 18px 28px;border-left:1px solid var(--border);background:var(--surface);overflow:auto;overscroll-behavior:contain}
.rail h3{margin:0 0 7px;font-size:12px;font-weight:600;color:var(--dim)}.rail p{margin:0}.rail .meta{white-space:normal}.rail dd{margin:0}
.rstate h2{margin:8px 0 6px;font-size:20px;line-height:1.2;font-weight:680}.rstate>p{color:var(--muted)}.rstate .acts{padding:0;margin-top:14px}
.rtone{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:600;color:var(--c,var(--muted))}.rtone::before{content:"";width:8px;height:8px;border-radius:99px;background:var(--c,var(--muted))}
.wcard{container:wcard/inline-size;position:relative;z-index:0;margin-bottom:8px;border:1px solid var(--border);border-radius:10px;background:var(--surface)}.wcard.t-you{border-color:color-mix(in oklab,var(--you) 45%,var(--border))}
.wtop{display:flex;align-items:center;flex-wrap:wrap;gap:6px 18px;padding:13px 16px}.wbody{flex:1 1 280px;min-width:0}.wbody h3{margin:4px 0 0;font-size:15px;font-weight:620}.wcard .t{flex:none;overflow:visible;white-space:normal}.wcard .why{margin:3px 0 0;color:var(--muted)}
.facts{display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px;margin-top:8px;font-size:12px;color:var(--dim)}.fact{color:var(--c,var(--dim))}.mini{display:inline-flex;gap:2px;margin-right:6px;vertical-align:middle}.mini i{width:12px;height:5px;border-radius:2px;background:color-mix(in srgb,var(--fg) 22%,transparent)}.mini .d{background:var(--done)}.mini .n{background:var(--link)}
.wcard .acts,.wcard .reply,.wask{position:relative;z-index:1}.wcard .acts{padding:0}.wask{padding:12px 16px;border-top:1px solid var(--border)}.wask .ask{padding:0}
.reply:not([open]){flex:none}.reply[open]{order:9;flex:1 0 100%}.reply summary{list-style:none;color:var(--muted)}.reply summary::-webkit-details-marker{display:none}.reply form{display:flex;margin-top:8px}.reply input[type=text]{flex:1}
button.you,.btn.you,.wcard.t-you .rec{background:var(--you);color:#161618}button.you:hover,.btn.you:hover{background:var(--you);opacity:.9}
.wempty{display:grid;gap:4px;justify-items:start;margin:0 0 8px;padding:20px;border:1px dashed var(--border);border-radius:10px}.wempty h3{margin:0;font-size:15px;font-weight:650}.wempty p{margin:0 0 8px;color:var(--muted)}
@container wcard (max-width:520px){.wtop{flex-direction:column;align-items:stretch}.wbody{flex:none}.wcard .acts{flex-wrap:wrap}}
.t-you{--c:var(--you)}.t-work{--c:var(--link)}.t-stop{--c:var(--blocked)}.t-done{--c:var(--done)}.t-idle{--c:var(--muted)}
.rsegs{display:flex;gap:3px;margin-bottom:8px}.rsegs i{flex:1;height:6px;border-radius:3px;background:color-mix(in srgb,var(--fg) 22%,transparent)}.rsegs .d{background:var(--done)}.rsegs .n{background:var(--link)}
.rkv{display:grid;grid-template-columns:auto 1fr;gap:5px 10px;margin:0}.rkv dt{color:var(--dim)}.rnone{color:var(--muted)}
.invite{display:grid;gap:4px;justify-items:center;margin:auto;padding:40px 20px;text-align:center}.invite h3{margin:0;font-size:16px;font-weight:650}.invite p{margin:0 0 10px;color:var(--muted)}
[hidden]{display:none!important}
.bsearch{flex:0 1 300px;min-width:140px}.bsearch input{flex:1}
.bl{container:bl/inline-size}.bl .ref{width:64px}.bh{display:flex;gap:10px;padding:0 8px 4px;font-size:10.5px;font-weight:600;color:var(--muted)}.bh .t{font-weight:600}
.c-labels{display:flex;gap:4px;width:220px;flex:none;overflow:hidden}.c-from{width:150px;flex:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;color:var(--muted)}.c-by{width:90px;flex:none;overflow:hidden}.c-age{width:32px;flex:none;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}
.bl .acts{width:56px;justify-content:flex-end}.tag,.by{flex:none;padding:0 6px;border-radius:9px;font-size:10.5px;background:var(--border);color:var(--muted)}.by.agent{background:color-mix(in oklab,var(--link) 20%,transparent);color:var(--link)}
@container bl (max-width:900px){.c-from{display:none}}@container bl (max-width:640px){.c-labels,.c-by{display:none}}
@view-transition{navigation:auto}
@container track (max-width:820px){.split{grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr)}.rail{order:-1;padding:10px 14px;gap:0;border-left:0;border-bottom:1px solid var(--border);overflow:visible}.rail>:not(.rstate):not([data-code-warning]){display:none}
.rstate{display:grid;grid-template-columns:1fr auto;align-items:center;gap:2px 10px}.rstate h2{margin:2px 0 0;font-size:15px}.rstate>p,.rstate>.rq{display:none}.rstate>.ask{grid-column:1/-1;padding-left:0}.rstate .acts{margin:0;grid-column:2;grid-row:1/3}.rstate .acts>:not(:first-child){display:none}
.tabs{overflow-x:auto;scroll-snap-type:x proximity}.tabs a{scroll-snap-align:start}}
@supports (container-type:scroll-state){@container track (max-width:820px){.twork{container-type:scroll-state;overflow:auto}.tpane{overflow:visible}.tabs{position:sticky;top:0;z-index:1;background:var(--bg);transition:translate .2s}@container scroll-state(scrolled:bottom){.tabs{translate:0 -100%}}}}
@media(max-width:520px){.sect.two{grid-template-columns:1fr}.dlg,.dlg.wide,.dlg.small{inset:0;transform:none;width:auto;max-width:none;height:auto;max-height:none;border:0;border-radius:0;overflow-y:auto}.dlg .fill{flex:none}.dlg .list{max-height:45dvh}.list .opt .meta{display:none}.dense>.meta{display:none}.track .dense>.meta{display:block}.row.dense{padding:6px 8px}.t{white-space:normal}.bar{padding:10px var(--s-4)}.opt{flex-wrap:wrap}.opt .hint{flex-basis:100%;padding-left:21px}.pop.grid,.pop.grid.down.r{position:fixed;left:12px;right:12px;top:auto;bottom:12px;width:auto;max-width:none}
.dlg .bar,.chips,.tabs,.track .tabs,.sect,.pad,.pad2,.doc,.rail{padding-inline:var(--s-4)}.tabs{scroll-padding-inline:var(--s-4)}main,.list{padding-inline:var(--s-2)}.tpane>.row{margin-inline:var(--s-2)}.docedit{padding-inline:var(--s-4)}.docedit .dbar{padding-inline:0}.docedit .meta{white-space:normal}.toasts{left:max(var(--s-4),env(safe-area-inset-left));right:max(var(--s-4),env(safe-area-inset-right));width:auto}
.bar{padding-top:max(10px,env(safe-area-inset-top))}.dlg{padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}.pop.grid,.pop.grid.down.r{left:max(12px,env(safe-area-inset-left));right:max(12px,env(safe-area-inset-right))}}
@media(max-height:520px){.dlg,.dlg.wide,.dlg.small{overflow-y:auto}.dlg .fill{flex:none}.dlg .list{min-height:88px;max-height:45dvh}form.start{flex:none;min-height:auto}}
.still *{transition:none!important;animation:none!important}
@media(min-width:521px){.rail .pop.grid{position:fixed;left:auto;right:max(12px,env(safe-area-inset-right));top:auto;bottom:12px;max-width:calc(100vw - 24px)}}@media(pointer:coarse){body{font-size:15px}button,.btn{height:36px;padding:0 12px;font-size:14px}.icon{width:36px;padding:0}.row.dense{min-height:44px}.meta,.sub,.ref,.cap,code{font-size:12px}.sec,.note,.said,.foot,.opt .hint{font-size:13px}input[type=text],input[type=password],textarea{height:36px;font-size:16px}textarea{height:auto}.pop .opt{padding:9px 10px;font-size:14px}.chip{padding:6px 10px;font-size:13px}.pop.grid button{height:36px;font-size:14px}}`;

// The tag that loads a page again after a minute (no script). A page where the person types or ticks must not have it: the new page is empty.
// With a script, home.js reloads on its own timer (a meta tag taken out of the page does not cancel a refresh the browser has set); with none, the noscript tag does.
// The stream of a page that swaps itself (live.js): the tag for the head, the New data pill for the end of the body.
const live = (url) => ({ head: `<meta name="forge-events" content="${esc(url)}"><script src="/live.js" defer></script>`, foot: '<button type="button" id="newdata" class="pill" hidden>New data</button>' });
const again = (url = "") => { const c = `60${url ? `;url=${esc(url)}` : ""}`; return `<noscript><meta http-equiv="refresh" content="${c}"></noscript><meta name="forge-refresh" content="${c}">`; };
export const layout = (title, body, head = "", framed = false) =>
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">${framed ? "" : '<script type="module" src="/home.js"></script>'}${head}<title>${esc(title)}</title><link rel="stylesheet" href="/home.css"></head><body>${body}</body></html>`;
// The bar at the top of every page: the title, a small line beside it, and its buttons at the right (right is HTML).
const bar = (title, sub, right = "", left = "") => `<header class="bar">${left}<h1>${esc(title)}</h1>${sub ? `<span class="sub">${esc(sub)}</span>` : ""}<span class="grow"></span>${right}</header>`;
const note = (text) => `<p class="note">${esc(text)}</p>`;
export const httpsOnly = (url) => (typeof url === "string" && url.startsWith("https://") ? url : null); // a link that leaves Home
const out = (url, label) => (httpsOnly(url) ? `<a class="btn icon" href="${esc(url)}" target="_blank" rel="noreferrer" title="${esc(label)}" aria-label="${esc(label)}">${icon("external")}</a>` : "");

const CAPTION = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back", cleanup: "Cleanup" };
const hid = (id) => `<input type="hidden" name="id" value="${esc(id)}">`;
// Where a tap goes back to: the repository Home shows, or on the Track page { repo, track, tab }.
const repoField = (place) => Object.entries(typeof place === "string" ? { repo: place } : place).map(([k, v]) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`).join("");
export const trackHref = (repo, path, tab = "") => `/track?repo=${encodeURIComponent(repo)}&path=${encodeURIComponent(path)}${tab ? `&tab=${tab}` : ""}`;
// A page with a field to type or tick in must not load itself again (again). Backlog's search box counts.
// A text input inside a details.reply does not count: the Reply form is in the page, closed. home.js reloads on its own timer and skips a tick while one is open or has text (holdReload).
// With no script (the noscript tag) the reload can still close an open Reply.
const typing = (html) => /<textarea|<input type="(?:text|search|radio|checkbox)"/.test(html.replace(/<details class="(?:reply|menu pick)">.*?<\/details>/gs, ""));

// A request as data: every text, choice and condition that requestBlock draws. GET /api/home sends it as it is. html is markdownLines' output, the one value that holds markup.
// repo: the repository Home shows now, or on the Track page its place (repoField). releaseBase: the release origin's address:
// a release choice is a link (href) to the release page there, never a button: this origin refuses it (RELEASE_ELSEWHERE).
export function reqOf(q, repo = "", releaseBase = "") {
  const permission = q.kind === "permission", one = q.questions.length === 1, buttons = one && !q.questions[0].multi; // buttons: a tap on a choice answers, so a choice can be recommended, disabled or a link
  return {
    id: q.id, kind: q.kind, caption: CAPTION[q.kind] ?? q.kind, tool: q.tool || null, note: q.note || null,
    permission: permission ? { command: q.card?.command || null, why: q.card?.why || null } : null,
    questions: permission ? [] : q.questions.map((x, i) => ({ html: markdownLines(x.text), multi: !!x.multi, choices: (q.choices[i] ?? []).map((label, j) => ({
      label, hint: x.hints?.[j] || "", rec: buttons && !!q.recommended && q.actions?.[j] === q.recommended, disabled: buttons && q.unready?.label === label,
      ...(buttons && q.release && releaseBase && RELEASE_PICKS.includes(label) && q.unready?.label !== label ? { href: `${releaseBase}/release?${new URLSearchParams({ id: q.id, ...(typeof repo === "string" ? { repo } : repo), pick: label })}` } : {}),
    })) })),
    typed: !permission && q.kind !== "cleanup" && one && !q.release ? (q.kind === "question" ? "or type an answer" : "or type what to change: it is sent back") : null,
    cleanup: q.kind !== "cleanup" ? null : { worktree: q.worktree || null, workspace: q.workspace || null,
      guidance: q.questions.some((x) => x.text.includes("cannot preserve:")) ? "Resolve the preservation problem above in this folder, then retry cleanup." : "Commit and push work you want to keep, then retry cleanup." },
  };
}

// One request under its row, as forms. Every answer is POST /answer with the request's id.
export function requestBlock(q, repo = "", releaseBase = "") {
  const r = reqOf(q, repo, releaseBase), form = (inner) => `<form method="post" action="/answer">${hid(r.id)}${repoField(repo)}${inner}</form>`;
  const title = (c) => (c.hint ? ` title="${esc(c.hint)}"` : "");
  let main;
  if (r.permission) {
    main = `${r.permission.command ? `<div><code>${esc(r.permission.command)}</code></div>` : ""}${r.permission.why ? `<div>${esc(r.permission.why)}</div>` : ""}${form(`<button class="primary" name="act" value="allow">Allow</button><button class="outline" name="act" value="deny">Deny</button><input type="text" name="message" placeholder="reason, if you deny">`)}`;
  } else if (r.questions.length === 1 && !r.questions[0].multi) {
    const { html, choices } = r.questions[0];
    main = `<div class="q">${html}</div>${form(choices.map((c) => c.href
      ? `<a class="btn ${c.rec ? "rec" : "outline"}" href="${esc(c.href)}"${title(c)}>${esc(c.label)}</a>`
      : `<button class="${c.rec ? "rec" : "outline"}" name="pick" value="${esc(c.label)}"${title(c)}${c.disabled ? " disabled" : ""}>${esc(c.label)}</button>`).join(""))}${choices.map((c) => c.hint ? `<p class="hints"><b>${esc(c.label)}</b>: ${esc(c.hint)}</p>` : "").join("")}`;
  } else {
    main = form(`<div class="qs">${r.questions.map((x, i) => `<fieldset class="qb"><legend class="q">${x.html}</legend>${x.choices.map((c) => `<label class="opt"><input type="${x.multi ? "checkbox" : "radio"}" name="q${i}" value="${esc(c.label)}"><span>${esc(c.label)}${c.hint ? `<small class="hint">${esc(c.hint)}</small>` : ""}</span></label>`).join("")}</fieldset>`).join("")}<div class="line"><span class="grow"></span><button class="primary">Answer</button></div></div>`);
  }
  const typed = r.typed ? form(`<input type="text" name="text" placeholder="${r.typed}"><button>Send note</button>`) : "", k = r.cleanup;
  const location = k ? `${k.worktree ? `<div>Folder: <code>${esc(k.worktree)}</code></div>` : ""}${k.workspace ? `<div>Workspace: <code>${esc(k.workspace)}</code></div>` : ""}<p>${k.guidance}</p>` : "";
  return `<div class="rq"><div class="cap"><b>${esc(r.caption)}</b>${r.tool ? ` <code>${esc(r.tool)}</code>` : ""}${r.note ? ` ${esc(r.note)}` : ""}</div>${main}${location}${typed}</div>`;
}

// A window over Home: Home sits behind it in a frame that takes no clicks, and a click beside the window goes back.
const dialog = (title, head, sub, back, inner, right = "", cls = "", meta = "") => layout(title, `<iframe class="back" src="${esc(back + (back.includes("?") ? "&" : "?") + "frame=1")}" tabindex="-1" aria-hidden="true"></iframe><a class="shade" href="${esc(back)}" aria-label="Cancel"></a><div class="dlg${cls ? " " + cls : ""}"><header class="bar"><h1>${esc(head)}</h1>${sub?.html ?? (sub ? `<span class="sub">${esc(sub)}</span>` : "")}<span class="grow"></span>${right}${link(back, "✕", "btn secondary")}</header>${inner}</div>`, meta);

// The form of a confirm: the hidden fields, the text, the release code when asked, Cancel and the button. confirmPage and releasePage both draw it.
const confirmForm = ({ text, action, fields, label, back, code = false }) => {
  const hiddens = Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => `<input type="hidden" name="${esc(k)}" value="${esc(x)}">`)).join("");
  const ask = code // a Release or a Roll back: the release code to type
    ? `<label class="field">Release code<input type="password" name="code" autocomplete="off" required autofocus></label><p class="hint">Only you know this code. A tap without it releases nothing.</p>`
    : "";
  return `<form method="post" action="${esc(action)}">${hiddens}<div class="pad confirm"><p>${esc(text)}</p>${ask}<div class="line"><span class="grow"></span>${link(back, "Cancel", "btn secondary")}<button class="danger">${esc(label)}</button></div></div></form>`;
};
// The page that asks before an answer that cannot be taken back. Nothing has run when it is drawn.
export const confirmPage = (o) => dialog("Confirm", "Confirm", "", o.back, confirmForm(o), "", "small");

// The release origin's page: no frame, no shade, no script. fields: a confirm; said: { title, text, again } a result or a refusal.
export const releasePage = ({ title, text, fields, label, back, code = false, said }) => layout(title, `<div class="dlg small"><header class="bar"><h1>${esc(title)}</h1></header>${fields
  ? confirmForm({ text, action: "/answer", fields, label, back, code })
  : `<div class="pad confirm">${said.title ? `<p><b>${esc(said.title)}</b></p>` : ""}${said.text ? `<p>${esc(said.text)}</p>` : ""}<div class="line">${said.again ? link(said.again, "Try again", "btn secondary") : ""}${link(back, "Back to Home", "btn secondary")}</div></div>`}</div>`, "", true);

const replyForm = ({ card, expectAsk }, place, inner) => `<form method="post" action="/reply"><input type="hidden" name="card" value="${esc(card)}">${repoField(place)}<input type="hidden" name="expectAsk" value="${esc(expectAsk)}">${inner}</form>`;
const replyText = '<input type="text" name="text" placeholder="message to the agent"><button>Send</button>';
const replyQuestions = (reply, place) => {
  const { questions } = reply, form = (inner) => replyForm(reply, place, inner);
  const field = (text, controls) => `<fieldset class="qb"><legend class="q">${esc(text)}</legend>${controls}</fieldset>`;
  let choices;
  if (questions.length === 1) {
    const [{ text, options }] = questions;
    choices = field(text, options.length ? form(options.map((option) => `<button name="text" value="${esc(`${text} ${option}`)}">${esc(option)}</button>`).join("")) : "");
  } else {
    const blocks = questions.map(({ text, options }, i) => {
      const controls = options.length
        ? options.map((option, j) => `<label class="opt"><input type="radio" name="q${i}" value="${j}" required><span>${esc(option)}</span></label>`).join("")
        : `<input type="text" name="q${i}" aria-label="${esc(text)}" required>`;
      return field(text, controls);
    }).join("");
    choices = form(`<div class="qs">${blocks}<div class="line"><button class="primary">Send answers</button></div></div>`);
  }
  return `<div class="ask"><div class="rq">${choices}${form(replyText)}</div></div>`;
};

// What a row asks, as data: its open requests, else the command its agent wants approved, else the Reply box (with the agent's questions, when it named them). null: nothing.
export const askFor = (lane, row, repo = "", releaseBase = "") => (row.requests?.length ? { requests: row.requests.map((q) => reqOf(q, repo, releaseBase)) }
  : row.approve ? { approve: { card: row.approve.card, id: row.approve.id, text: row.approve.text } }
  : row.reply ? { reply: { card: row.reply, expectAsk: row.ask?.id ?? "", questions: row.ask?.questions ?? [] } } : null);
// Native Home opens this block with the row's Answer button. A page with no script shows it open.
export const askUnder = (lane, row, repo = "", releaseBase = "") => { const { requests, approve, reply } = askFor(lane, row, repo, releaseBase) ?? {}; return requests ? `<div class="ask">${row.requests.map((q) => requestBlock(q, repo, releaseBase)).join("")}</div>`
  : approve ? `<div class="ask"><div class="rq"><div class="cap"><b>${esc(CAPTION.permission)}</b></div><div><code>${esc(approve.text)}</code></div><form method="post" action="/approve"><input type="hidden" name="card" value="${esc(approve.card)}"><input type="hidden" name="expect" value="${esc(approve.id)}">${repoField(repo)}<button class="primary" name="act" value="allow">Allow</button><button class="outline" name="act" value="deny">Deny</button><input type="text" name="message" placeholder="reason, if you deny"></form></div></div>`
  : reply?.questions.length ? replyQuestions(reply, repo)
  : reply ? `<details class="reply"><summary class="btn">Reply</summary>${replyForm(reply, repo, replyText)}</details>` : ""; };

// The first button of a card whose tone is you is the yellow one.
const youify = (h) => h.replace(/<button(?![^>]*\bclass=)|class="btn"/, (m) => (m === 'class="btn"' ? 'class="btn you"' : '<button class="you"'));
const factHtml = (f) => `<span class="fact${f.tone ? " t-" + esc(f.tone) : ""}">${f.progress ? `<span class="mini">${Array.from({ length: f.progress.total }, (_, i) => `<i${i < f.progress.done ? ' class="d"' : i === f.progress.done ? ' class="n"' : ""}></i>`).join("")}</span>` : ""}${esc(f.text)}</span>`;

// The label of a row's link out, its picture, and its card (null in the Backlog and Done lanes, which draw a line).
export const URL_LABEL = "Open on GitHub", ROW_ICON = "circle";
export const cardOf = (lane, row) => (lane.key === "backlog" || lane.key === "done" ? null : rowCard(lane, row));

function rowHtml(view, lane, row) {
  const acts = `<span class="acts">${view.actions ? view.actions(lane, row) : ""}${out(row.url, row.urlLabel ?? URL_LABEL)}</span>`, under = view.under ? view.under(lane, row) : "";
  const glyph = row.tone === "working" ? icon("loader", "spin tone-working") : icon(row.icon ?? ROW_ICON, { blocked: "tone-blocked", done: "tone-done" }[row.tone] ?? "tone-idle");
  const title = row.item?.path && view.here ? link(trackHref(view.here.root, row.item.path), row.title, "t") : `<span class="t">${esc(row.title)}</span>`; // a row with a worktree is a track: it opens the Track page
  const at = ` data-row="${esc(row.key)}" data-lane="${esc(lane.key)}"`;
  const card = cardOf(lane, row);
  const deliveries = deliveryLines(row.item?.run).map(note).join("");
  if (card) {
    const reply = under.startsWith('<details class="reply"');
    const you = card.tone === "you", a = you ? youify(acts) : acts;
    return `<article class="wcard t-${esc(card.tone)}"${at}><div class="wtop"><div class="wbody"><span class="rtone">${esc(card.label)}</span>${card.phase ? ` <span class="meta">${esc(card.phase)}</span>` : ""}<h3>${title}</h3>${card.text ? `<p class="why">${esc(card.text)}</p>` : ""}${deliveries}${card.facts.length ? `<div class="facts">${card.facts.map(factHtml).join("")}</div>` : ""}</div>${reply ? under : ""}${a}</div>${under && !reply ? `<div class="wask">${under}</div>` : ""}</article>`;
  }
  return row.dense
    ? `<div class="row dense"${at}><span class="ref">${esc(row.ref ?? "")}</span>${title}<span class="meta">${esc(row.meta)}</span>${acts}</div>${deliveries}${under}`
    : `<div class="row"${at}>${glyph}<span class="two">${title}<span class="meta">${esc(row.meta)}</span></span>${acts}</div>${deliveries}${under}`;
}

// The loader core leaves an empty In progress or Done lane out; Home draws it, to say what to do (EMPTY).
const ORDER = ["needs", "flight", "planned", "backlog", "done"];
export const withEmpty = (view) => {
  const lanes = [...view.lanes];
  if (view.loaded) for (const [key, title] of HOME_GROUPS) if ((key === "flight" || key === "done") && !lanes.some((l) => l.key === key)) {
    const at = lanes.findIndex((l) => ORDER.indexOf(l.key) > ORDER.indexOf(key));
    lanes.splice(at < 0 ? lanes.length : at, 0, { key, title, count: 0, rows: [] });
  }
  return lanes;
};

// The short name of a repository: two folders with one name get as many of their last segments as tell them apart.
export const repoLabel = (r, repos) => { const last = (x, n) => x.root.split("/").slice(-n).join("/"); let n = 1; while (n < r.root.split("/").length && repos.some((o) => o !== r && last(o, n) === last(r, n))) n++; return last(r, n); };

// The repository as a menu: picking another one shows that repository's backlog. hrefOf(root) is the link of one repository. "" with one repository or none.
export const repoMenu = (here, repos, hrefOf) => {
  const short = (r) => repoLabel(r, repos);
  return (repos ?? []).length > 1 ? `<details class="menu"><summary class="btn" title="Show another repository's backlog">${esc(short(repos.find((r) => r.root === here.root) ?? here))}${icon("chevron-down")}</summary><div class="pop down">${repos.map((r) => link(hrefOf(r.root), short(r), r.root === here.root ? "opt on" : "opt")).join("")}</div></details>` : "";
};

// What a lane says besides its rows: lines (notes), the block of an empty In progress lane (empty: { title, text } or null), and how many rows it leaves out (more: a number).
export const laneSays = (view, lane) => {
  const none = !lane.rows.length, notes = [];
  if (lane.key === "needs" && none) notes.push(!view.loaded ? "Loading…" : view.errs.length ? `Can't tell: ${view.errs[0]}` : EMPTY.needs);
  if (lane.key === "done" && none) notes.push(EMPTY.done);
  if (lane.key === "backlog" && (lane.loading || none)) notes.push(lane.loading ? "Loading…" : "No open issues.");
  return { notes, empty: lane.key === "flight" && none ? { title: EMPTY.flightTitle, text: EMPTY.flightText } : null, more: lane.key === "backlog" ? Math.max(0, lane.count - lane.rows.length) : 0 };
};

function laneHtml(view, lane) {
  const backlog = lane.key === "backlog", done = lane.key === "done";
  const count = backlog && lane.loading ? "" : `<span class="n">${esc(lane.count)}</span>`;
  const right = backlog && view.here ? `<span class="grow"></span>${link("/backlog?repo=" + encodeURIComponent(view.here.root), "Open backlog", "btn")}` : done ? `<span class="grow"></span>${icon("chevron-right", "chev")}` : "";
  // The backlog's line names its repository as a menu: picking another one shows that repository's backlog on Home.
  const menu = backlog && view.here ? repoMenu(view.here, view.repos, (root) => "/?repo=" + encodeURIComponent(root)) : "";
  const title = menu ? `<span>Backlog ·</span>${menu}` : `<span>${esc(lane.title)}</span>`;
  const head = `<${done ? "summary" : "div"} class="sec">${title}${count}${right}</${done ? "summary" : "div"}>`, { notes, empty, more } = laneSays(view, lane);
  const rows = [...lane.rows.map((row) => rowHtml(view, lane, row)), ...notes.map(note)];
  if (empty) rows.push(`<div class="wempty"><h3>${esc(empty.title)}</h3><p>${esc(empty.text)}</p>${view.up ? link("/start" + (view.here ? "?repo=" + encodeURIComponent(view.here.root) : ""), "+ Start work", "btn primary") : ""}</div>`);
  if (more) rows.push(note(`${more} more in the backlog`));
  return done ? `<details class="done">${head}${rows.join("")}</details>` : head + rows.join("");
}

const radio = (name, value, checked, label) => `<label class="opt"><input type="radio" name="${esc(name)}" value="${esc(value)}"${checked ? " checked" : ""}> ${label}</label>`;
// What a tap said, as toasts at the bottom left. The close link loads this page again: the toast was shown once. home.js keeps a sticky one until it is closed.
export const toasts = (list) => `<div class="toasts" id="toasts" aria-live="polite">${list.map((t) => `<output class="toast t-${t.tone === "stop" ? "stop" : "done"}" data-sticky="${t.sticky ? 1 : 0}" data-key="${esc(t.title + t.text)}"><b>${esc(t.title)}</b><p>${esc(t.text)}</p><a class="x" href="" aria-label="Close">×</a></output>`).join("")}</div>`;
const saidToast = (said) => toasts([toastOf(said)].filter(Boolean));
// One question as segments: the radios keep their names, and CSS shows only the picked answer's hint.
const segs = (list, name, on, cls = "") => `<div class="seg${cls ? " " + cls : ""}">${list.map(([k, label]) => `<label><input type="radio" name="${esc(name)}" value="${esc(k)}"${k === on ? " checked" : ""}><span>${esc(label)}</span></label>`).join("")}</div>${list.map(([k, , text]) => `<p class="seg-hint" data-for="${esc(k)}">${esc(text)}</p>`).join("")}`;

// Start work as a page with one POST form. No repo: the list of repositories to pick from.
// The ▾ of a step and of Pause: a row per installed agent kind and a button per model it offers (rows: [{ key, name, models: [{ name, label }] }]).
// Each button starts the step at once with that kind and model; the step's own button starts the default kind. No radios: a form sent by the step
// button has no pick. No <select> either: each browser draws its own arrow on one.
// ponytail: the menu opens downward (.pop.down.r); a row at the foot of the page can need a scroll to see it.
// pickRows: that menu as data. A model's value is what its button sends (pick); the first one is the kind's own model.
export const pickRows = (rows) => rows.map((a) => ({ key: a.key, name: a.name, why: a.models.length ? "" : a.why, models: [{ name: "", label: "Default" }, ...a.models].map((m) => ({ value: a.key + ":" + (m.name && pickValue(m)), label: m.label })) }));
export const pickMenu = (rows) => `<details class="menu pick"><summary class="btn icon" title="Run with another agent or model" aria-label="Run with another agent or model">${icon("chevron-down")}</summary><div class="pop down r grid">${pickRows(rows).map((a) => `<b>${esc(a.name)}</b><span>${a.models.map((m) => `<button name="pick" value="${esc(m.value)}">${esc(m.label)}</button>`).join("")}${a.models.length > 1 ? "" : `<i>${esc(a.why)}</i>`}</span>`).join("")}</div></details>`;
export function startPage(view) {
  const { repo, draft, issues, q = "", picked, kinds, def, offer, way, mode, said, repos = [], typed = {}, models = {}, none = {}, build = null } = view; // typed: what a start that failed sent
  if (!repo) return dialog("Start work", "Start work", "pick a repo", "/", `<div class="list fill"><p class="note">Start work in…</p>${repos.map((r) => `<a class="opt" href="${esc("/start?repo=" + encodeURIComponent(r.root))}"><b>${esc(r.root.split("/").pop())}</b><span class="meta">${esc(r.root)}</span></a>`).join("")}</div>${saidToast(said)}`);
  const name = repo.root.split("/").pop(), hid = (k, v) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`, back = "/?repo=" + encodeURIComponent(repo.root);
  let what, search = "";
  if (draft) what = `<div class="sect fill nob"><h2>${esc(humanize(draft.slug))}</h2><span class="hint">${esc(sandboxedLine({ draft }))}</span>${hid("draft", draft.slug)}</div>`;
  else {
    // The search is its own GET form: its field and button sit inside the POST form and name it with form="sf".
    search = `<form id="sf" method="get" action="/start">${hid("repo", repo.root)}</form>`;
    const fromIssue = typed.from ? typed.from === "issue" : !!picked || !!issues?.length || !!q, now = Date.now(); // a search with no match stays on its tab
    const tab = (v, on) => `<input class="tabr" type="radio" name="from" id="from-${v}" value="${v}"${on ? " checked" : ""}>`;
    const list = issues === null ? note("gh unavailable — the backlog may be stale") : !issues.length ? note("no open issues") : issues.map((i) => radio("issue", i.number, i.number === picked, `<span class="ref">#${esc(i.number)}</span><span class="t"><b>${esc(i.title)}</b></span><span class="meta">${esc(backlogRow(i, now).meta)}</span>`)).join("");
    what = `${tab("issue", fromIssue)}${tab("scratch", !fromIssue)}<div class="tabs"><label for="from-issue">From an issue</label><label for="from-scratch">From scratch</label></div>
<div class="p-issue fill"><div class="line pad2"><input type="text" name="q" form="sf" value="${esc(q)}" placeholder="search issues"><button class="secondary" form="sf">Search</button></div><div class="list fill">${list}</div></div>
<div class="p-scratch fill sect nob"><span class="hint">What is it? One line — this becomes the slug</span><div class="line"><input type="text" name="title" value="${esc(typed.title)}"></div><span class="hint">Anything the agent should know (optional)</span><textarea name="brief" rows="5">\n${esc(typed.brief)}</textarea>
<label class="opt"><input type="checkbox" name="also"${typed.also === "on" ? " checked" : ""}> Also open an issue so it shows in the backlog if this stalls</label></div>`;
  }
  const ways = segs(WAYS.filter(([k]) => k !== "sandboxed" || offer), "way", way), modes = segs(MODES, "mode", mode);
  const K = (a) => esc(a.key), offers = (a) => models[a.key] ?? [];
  const mcol = kinds.map((a) => {
    const list = offers(a), pick = (typed["model." + a.key] ?? "").split(":")[0]; // a start that failed keeps the name; its value is made again from what the name starts now
    if (!list.length) return `<p class="mnone" data-k="${K(a)}">${esc(none[a.key] ?? "")} It starts with its own model.</p>`;
    const on = list.find((m) => m.name === pick) ?? list.find((m) => m.name === build) ?? list[0];
    return `<div class="mk" data-k="${K(a)}">${segs(list.map((m) => [pickValue(m), m.label, ""]), "model." + a.key, pickValue(on))}</div>`;
  }).join("");
  const pickers = `<div class="sect two"><div><h2>Run with</h2>${segs(kinds.map((a) => [a.key, a.name, ""]), "agent", def.key, "agents")}</div><div class="mcol"><h2>Model</h2>${segs([["", "Default", ""], ["1", "Custom", ""]], "custom", typed.custom === "1" ? "1" : "")}${mcol}${draft ? `<p class="mdraft">A Sandboxed run from a draft uses the engine's model.</p>` : `<p class="msand">This model is for the agent that opens. The Sandboxed run it starts uses the engine's model.</p>`}</div></div>`;
  return dialog(`Start work · ${name}`, "Start work", name, back, `${search}<form method="post" action="/start" class="start">${hid("repo", repo.root)}${what}<div class="sect"><h2>${esc(WHERE)}</h2>${ways}</div><div class="sect"><h2>${esc(MODE_Q)}</h2>${modes}</div>${pickers}<div class="sect line"><span class="grow said nop${said?.bad ? " bad" : ""}">${esc(said?.text ?? "")}</span>${link(back, "Cancel", "btn secondary")}<button class="primary">Start</button></div></form>`);
}

// The Backlog view: every open issue of one repository, with search, filters, label chips and Start.
// The search box is always in the page, so this page has no reload tag (typing() sees it): new issues show after a search, a filter tap or a reload by hand.
export function backlogPage({ here, issues, shown, picked, q, by = "all", me = null, up, now, stale = false, repos = [] }) {
  const name = here.root.split("/").pop(), hid = (k, v) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`;
  const href = (labels, b = by, query = q) => "/backlog?" + [["repo", here.root], ...(query ? [["q", query]] : []), ...(b !== "all" ? [["by", b]] : []), ...labels.map((l) => ["label", l])].map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  const chips = labelCounts(issues).map(([n, c]) => { const on = picked.includes(n); return `<a href="${esc(href(on ? picked.filter((x) => x !== n) : [...picked, n]))}" class="chip${on ? " on" : ""}"${on ? ' aria-current="true"' : ""}>${esc(`${n} ${c}`)}</a>`; }).join(" ");
  const filters = BACKLOG_FILTERS.filter(([k]) => k !== "yours" || me).map(([k, l]) => `<a href="${esc(href(picked, k))}" class="chip${k === by ? " on" : ""}"${k === by ? ' aria-current="true"' : ""}>${esc(l)}</a>`).join(" ");
  const rows = shown.map((i) => {
    const c = backlogCells(i, { me, now }), ok = typeof c.url === "string" && c.url.startsWith("https://");
    const ref = ok ? `<a class="ref" href="${esc(c.url)}" target="_blank" rel="noreferrer">${esc(c.ref)} ↗</a>` : `<span class="ref">${esc(c.ref)}</span>`;
    const start = up ? link(`/start?repo=${encodeURIComponent(here.root)}&issue=${i.number}`, pausedBranch(i) !== null ? "Resume" : "Start", "btn") : "";
    const text = `${i.number} ${c.title} ${c.sub} ${c.labels.join(" ")}`.toLowerCase();
    return `<div class="row" data-text="${esc(text)}">${ref}<span class="two"><span class="t">${esc(c.title)}</span><span class="meta">${esc(c.sub)}</span></span><span class="c-labels">${c.labels.map((l) => `<span class="tag">${esc(l)}</span>`).join("")}</span><span class="c-from">${esc(c.from ?? "")}</span><span class="c-by">${c.by ? `<span class="by${c.by === "agent" ? " agent" : ""}">${esc(c.by)}</span>` : ""}</span><span class="c-age">${esc(c.age)}</span><span class="acts">${start}</span></div>`;
  }).join("");
  const header = `<div class="bh"><span class="ref">Issue</span><span class="t">Title</span><span class="c-labels">Labels</span><span class="c-from">From</span><span class="c-by">By</span><span class="c-age">Age</span><span class="acts"></span></div>`;
  const invite = issues.length ? `<div class="invite"${shown.length ? " hidden" : ""}><h3>${esc(EMPTY.backlog(q, picked.join(" + ")))}</h3><p>${link(href([], by, ""), "Clear the search")}${up ? " · " + link("/start?repo=" + encodeURIComponent(here.root), "Start from a brief") : ""}</p></div>` : note("No open issues.");
  const search = `<form method="get" action="/backlog" class="bsearch">${hid("repo", here.root)}${by !== "all" ? hid("by", by) : ""}${picked.map((l) => hid("label", l)).join("")}<input type="search" name="q" value="${esc(q)}" placeholder="Search issues" data-filter="#bl"><button class="secondary">Search</button></form>`;
  const menu = repoMenu(here, repos, (root) => "/backlog?repo=" + encodeURIComponent(root));
  return dialog(`Backlog · ${name}`, "Backlog", menu ? { html: menu } : name, "/?repo=" + encodeURIComponent(here.root), `
<div class="chips"><span class="caps">SHOW</span>${filters}</div>${chips ? `<div class="chips"><span class="caps">LABELS</span>${chips}</div>` : ""}<main id="bl" class="bl list fill">${stale ? note("gh unavailable — the backlog may be stale") : ""}${header}${rows}${invite}</main>`, search, "wide");
}

// Home's title: the Needs-you count, then the repository. No count when it is zero or not known (a failed source, or nothing loaded yet).
export const countKnown = (view) => !!view.loaded && !view.errs.length && !view.musterErrs.length; // requests come from the engine's read: a failed one hides Needs-you rows
export const homeTitle = (view) => {
  const n = countKnown(view) ? view.lanes.find((l) => l.key === "needs")?.rows.length ?? 0 : 0, name = view.here ? view.here.root.split("/").pop() : "";
  return `${n ? `(${n}) ` : ""}Home${name ? ` · ${name}` : ""}`;
};
const codeWarning = (changed) => `<div data-code-warning${changed ? "" : " hidden"}>${note("Home is running different code than its checkout. Restart Home on the server machine: run forge restart home (for launchd; the same as launchctl kickstart -k gui/$(id -u)/com.forge.home); for a manually started server, stop and rerun its original command.")}</div>`;

export function homePage(view) {
  const { here, repos = [], said } = view, warns = [...view.errs, ...view.musterErrs];
  const warn = !warns.length ? "" : `<span class="warn" title="${esc(warns.join(" · "))}">${icon("triangle-alert")}<span class="t">${esc(warns.length === 1 ? warns[0] : `${warns.length} sources are stale`)}</span></span>`;
  const also = (view.links ?? []).length ? `<span class="also">Also: ${view.links.map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noreferrer">${esc(l.name)} ↗</a>`).join(" ")}</span>` : "";
  const start = view.up ? `<a href="${esc("/start" + (here ? "?repo=" + encodeURIComponent(here.root) : ""))}" class="btn primary">${icon("plus")}Start work</a>` : "";
  const body = [
    bar("Forge", "", also + warn + post("/refresh", { repo: here?.root ?? "" }, "Refresh", "icon rf", icon("refresh-cw")) + start),
    "<main data-home>", // home.js installs Home's keys on this marker: Backlog and Track pages lack it
    view.refreshing ? '<i id="loading" hidden></i>' : "",
    codeWarning(view.codeChanged),
    view.up ? "" : note("No multiplexer answers on this machine. Buttons that start an agent are hidden."),
    ...withEmpty(view).map((lane) => laneHtml(view, lane)),
    "</main>",
    saidToast(said),
  ];
  const q = here ? `repo=${encodeURIComponent(here.root)}&` : "", l = live("/events?" + q + "at=home");
  const html = body.join("");
  return layout(homeTitle(view), html + (view.framed ? "" : l.foot), (countKnown(view) ? "" : '<meta name="forge-count" content="unknown">') + (view.framed ? "" : l.head + (typing(html) ? "" : again("/?" + q + "auto=1"))), view.framed);
}

const docForm = (place, edit, here) => `<form method="post" action="/doc" class="docedit" data-keep>${repoField(place)}<input type="hidden" name="file" value="${esc(edit.file)}"><input type="hidden" name="branch" value="${esc(edit.branch)}"><div class="line dbar"><span class="grow"></span>${link(here, "Cancel", "btn secondary")}<button class="primary">Save</button></div><p class="meta">The document and its original version are each limited to 1 MiB UTF-8. Without JavaScript, requests over 20 MiB cannot be retained.</p><textarea name="base" hidden>\n${esc(edit.base)}</textarea><textarea name="text" rows="30" spellcheck="false">\n${esc(edit.text)}</textarea></form>`;

export const docRecoveryPage = (place, edit) => layout("Recover document", `<main><h1>Track is gone</h1><p>Nothing was saved. Copy or keep your text; this track is no longer available.</p>${docForm(place, edit, "/?repo=" + encodeURIComponent(place.repo))}</main>`);

// The Track page. place: { repo, track, tab }. acts, under: HTML, as on its Home row.
export const TABS = ["chat", "design", "plan", "pr", "issues"];
// relay: the registry entry of the track's relay (id, state, why, kind, cwd), or null: with none there is no Chat tab, and tab=chat is the design.
export function trackPage({ place, row, detail, acts, under, framed, refreshing, said, relay = null, stepForm = "", step, edit = null, live: liveOn = true, codeChanged = false }) {
  const { repo, track } = place, tab = place.tab === "chat" && !relay ? "design" : place.tab, it = row.item, done = it.progress?.total ? ` ${it.progress.done}/${it.progress.total}` : "";
  const label = { design: "Design", plan: "Plan" + done, pr: it.pr ? `PR #${it.pr.number}${it.pr.isDraft ? " (draft)" : ""}` : "PR", chat: "Chat", issues: `Issues (${tab === "issues" ? detail.issues.length : it.issues.length})` }; // a number can be a pull request: known only when the tab has loaded them
  const doc = tab === "design" || tab === "plan", editable = !it.worktreeUnavailable && !unavailable(it.run) && !ownsTree(it.run, it.merged) && detail.text !== null && doc && it[tab] && !detail.text.includes("\r"), here = trackHref(repo, track, tab);
  const text = doc && edit && (!liveOn || editable) ? // edit is given: the form is drawn even when the file is gone now, so a refused save never loses the text
    docForm(place, edit, here)
    : detail.text === null ? "" : (editable ? `<div class="row">${link(here + "&edit=1", "Edit", "btn secondary")}</div>` : "") + `<div class="doc">${markdown(detail.text)}</div>`;
  const line = (ref, title, meta, right = "") => `<div class="row dense"><span class="ref">${esc(ref)}</span><span class="t">${esc(title)}</span><span class="meta">${esc(meta)}</span>${right}</div>`;
  // An empty tab: what it waits for, and the step's own form when that step is what fills it.
  const invite = () => `<div class="invite"><h3>${esc(EMPTY.tab[tab][0])}</h3><p>${esc(EMPTY.tab[tab][1])}</p>${tabStep(it, tab, step) ? stepForm : ""}</div>`;
  const tasks = tab === "plan" ? planTasks(detail.text, it.pr?.body) : null;
  const shown = {
    design: () => (it.design || edit ? text : invite()),
    plan: () => (it.plan || edit ? tasks.map((k) => line(`${k.done ? "✓" : "○"} T${k.n}`, k.title, "")).join("") + text : invite()),
    pr: () => (it.pr ? line(`#${it.pr.number}`, it.pr.title, it.merged ? "merged" : String(it.pr.state ?? "").toLowerCase(), out(it.pr.url, "Open on GitHub")) + text : invite()),
    chat: () => chatTab({ place: { ...place, chat: relay.id }, relay }),
    issues: () => detail.issues.map((i) => line(`#${i.number}`, i.failed ? "couldn't load" : i.title, String(i.state ?? "").toLowerCase(), out(i.url, "Open on GitHub"))).join("") || invite(),
  }[tab]();
  // The rail: the state of the track, drawn from trackState.
  const s = trackState(it, { log: detail.log, step, tasks });
  const none = (t) => `<p class="rnone">${esc(t)}</p>`, sec = (title, html) => `<section><h3>${title}</h3>${html}</section>`;
  const kv = (k, v) => (v == null ? "" : `<dt>${k}</dt><dd>${v}</dd>`);
  const c = s.pr.checks, checks = c && [c.passed > 0 ? `<span class="t-done">${esc(c.passed)} passed</span>` : "", c.failed > 0 ? `<span class="t-stop">${esc(c.failed)} failed</span>` : "", c.running > 0 ? `<span class="t-work">${esc(c.running)} running</span>` : ""].filter(Boolean).join(", ");
  const pl = s.plan, segs = pl.empty ? "" : Array.from({ length: pl.total }, (_, i) => `<i${i < pl.done ? ' class="d"' : i === pl.done ? ' class="n"' : ""}></i>`).join("");
  const rail = `<aside class="rail">${refreshing ? '<i id="loading" hidden></i>' : ""}${codeWarning(codeChanged)}<section class="rstate"><span class="rtone t-${s.tone}">${esc(s.label)}</span>${s.phase ? ` <span class="meta">${esc(s.phase)}</span>` : ""}<h2>${esc(s.headline)}</h2><p>${esc(s.text)}</p>${s.since ? `<p class="meta">${esc(s.since)}</p>` : ""}${deliveryLines(it.run).map(note).join("")}${under ?? ""}${acts ? `<div class="acts">${acts}</div>` : ""}</section>`
    + sec("Plan", pl.empty ? none(pl.empty) : `<div class="rsegs">${segs}</div>` + (pl.current ? `<p>${esc(pl.done + 1)}. ${esc(pl.current)}</p>` : ""))
    + sec("Pull request", s.pr.empty ? none(s.pr.empty) : `<dl class="rkv">${kv("#" + esc(s.pr.number), esc(s.pr.state) + (typeof s.pr.ahead === "number" ? `, ${esc(s.pr.ahead)} commits ahead of main` : ""))}${kv("Checks", checks || null)}${kv("Review", s.pr.review && esc(s.pr.review))}</dl>`)
    + sec("Agents", s.agents.map((a) => `<p><span class="rtone t-${a.tone}"></span> <b>${esc(a.address)}</b> ${esc(a.status)}</p>`).join("") || none(s.emptyAgents))
    + sec("Latest commit", s.commit.empty ? none(s.commit.empty) : `<p>${esc(s.commit.subject)}</p><p class="meta">${esc(s.commit.when)}, <code>${esc(s.commit.hash)}</code></p>${s.commit.more ? `<details><summary>All ${esc(s.commit.more + 1)} commits</summary>${detail.log.slice(1).map((x) => line(x.hash, x.subject, x.when)).join("")}</details>` : ""}`)
    + "</aside>";
  const html = [
    bar(row.title, `${it.repo} · ${it.branch}`, post("/refresh", place, "Refresh", "icon rf", icon("refresh-cw")), link("/?repo=" + encodeURIComponent(repo), "← Home", "btn secondary")),
    '<main class="track"><div class="split"><div class="twork">',
    `<nav class="tabs">${TABS.filter((k) => k !== "chat" || relay).map((k) => link(trackHref(repo, track, k), label[k], k === tab ? "on" : "")).join("")}</nav>`,
    '<div class="tpane">',
    detail.error ? note(detail.error) : "", shown,
    "</div></div>", rail, "</div></main>",
    saidToast(said),
  ].join("");
  const l = framed || !liveOn ? { head: "", foot: "" } : live(`/events?repo=${encodeURIComponent(repo)}&path=${encodeURIComponent(track)}&tab=${tab}&at=track`);
  return layout(row.title, html + l.foot, l.head + (tab === "chat" ? `<link rel="stylesheet" href="/chat.css">` : "") + (framed || typing(html) ? "" : again(trackHref(repo, track, tab) + "&auto=1")), framed);
}

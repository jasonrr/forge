// Web Home's HTML: the app's shell, the confirm page for a form's own POST, the release page, and the CSS that the app uses too. Home, Backlog, Start and the Track page are the app (home/app/), drawn from server.js's JSON.
import { RELEASE_PICKS, isMerge, pickValue, trackState, tabStep, EMPTY, planTasks, ownsTree, deliveryLines, unavailable, handoffParts } from "./model.js";
import { markdown, markdownLines, markdownPlain } from "./markdown.js";
import { cssVars, themed } from "./design.js";
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

export const link = (href, label, cls = "") => `<a href="${esc(href)}"${cls ? ` class="${esc(cls)}"` : ""}>${esc(label)}</a>`;

// fields: name -> value, or name -> list of values (one hidden input each, as a multi-select sends them).
// html: the button's content, already safe (an icon), with the label as its tooltip; else the label, escaped.
export const post = (action, fields, label, cls = "", html = null, extra = "") =>
  `<form method="post" action="${esc(action)}">${Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => `<input type="hidden" name="${esc(k)}" value="${esc(x)}">`)).join("")}<button${cls ? ` class="${esc(cls)}"` : ""}${html ? ` title="${esc(label)}" aria-label="${esc(label)}"` : ""}>${html ?? esc(label)}</button>${extra}</form>`;

// The list views (Home, Backlog, Done this week) and their rail, from the colours of design.js. A keycap (.pri, .key) stands on a side wall and travels down when it is pressed; any other button is flat.
// The columns of a row are one grid. As the list gets narrower a column goes, in this order: Issue, Runs in, Plan, the label over the activity strip, PR.
const LIST_CSS = `
.hb{display:inline-flex;align-items:center;justify-content:center;gap:7px;height:auto;min-height:30px;padding:0 13px;border:0;border-radius:4px;background:var(--f-tone);color:var(--f-ink);font:600 13px/1.2 var(--f-body);white-space:nowrap;text-decoration:none;cursor:pointer}.hb:hover{background:var(--f-tone2)}
.hb.pri,.hb.key{font-weight:700;transform:translateY(-2px);transition:transform .06s,box-shadow .06s}
.hb.key{background:var(--f-cap);color:var(--f-capt);box-shadow:0 0 0 1px var(--f-wall),0 4px 0 1px var(--f-wall)}.hb.key:hover{background:var(--f-caph)}.hb.key:active{transform:translateY(2px);box-shadow:0 0 0 1px var(--f-wall)}
.hb.pri{background:var(--f-pcap);color:var(--f-pt);box-shadow:0 0 0 1px var(--f-pwall),0 4px 0 1px var(--f-pwall)}.hb.pri:hover{background:var(--f-pcaph)}.hb.pri:active{transform:translateY(2px);box-shadow:0 0 0 1px var(--f-pwall)}
.hb:disabled{background:var(--f-tone);color:var(--f-mute);box-shadow:none;transform:none;opacity:1}.hb.going:disabled{background:none;color:var(--f-runt);font-size:11.5px}
.p-y{fill:var(--f-you);stroke:var(--f-youl);stroke-width:1.3;stroke-linejoin:round}.p-d{fill:var(--f-pt)}.p-k{fill:none;stroke:var(--f-pt);stroke-width:1.6}.p-l{fill:none;stroke:var(--f-youl);stroke-width:1.8}.p-r{fill:var(--f-red)}.p-h{fill:none;stroke:var(--f-hi);stroke-width:2.6}.p-g{fill:var(--f-run)}.p-o{fill:none;stroke:var(--f-run);stroke-width:1.5}
.p-1,.p-2,.p-3{transform-origin:8px 13px;animation:hlev 1.6s steps(3) infinite}.p-2{animation-delay:-.5s}.p-3{animation-delay:-1.1s}.p-t{transform-origin:8px 8px;animation:hspin 4.8s steps(8) infinite}@keyframes hlev{50%{transform:scaleY(.4)}}@keyframes hcyc{50%{background:var(--f-run)}}@keyframes horb{50%{opacity:.45}}@keyframes hspin{to{transform:rotate(1turn)}}
.hrows{list-style:none;margin:0;padding:0}.hlist{container:hlist/inline-size}.hlist>*{--g:16px minmax(0,1fr) 70px 46px 28px 72px 42px 66px 58px 28px 116px}
.hcols,.hrow{display:grid;align-items:center;column-gap:10px;grid-template-columns:var(--g);padding:0 8px 0 10px}.hcols{height:20px;font-size:12px;line-height:16px;color:var(--f-mute)}.hcols>*{white-space:nowrap;overflow:hidden}.hcols .k-ph{grid-column:span 2}.hcols .k-pl{text-align:right}
.hrow{position:relative;z-index:0;min-height:43px;border-top:1px solid var(--f-line)}.hrow:first-child{border-color:transparent}.hrow:hover{background:var(--f-hov)}.hrow.cur,.hrow.hon{outline:0;background:var(--f-hi);border-color:transparent;border-radius:4px}.hrow:is(.cur,.hon)+.hrow{border-color:transparent}
.hgl{width:16px;height:16px}.htc{min-width:0}.htt{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500;font-size:13.5px;line-height:18px;text-decoration:none}a.htt::after{content:"";position:absolute;inset:0}a.htt:focus-visible{outline:0}a.htt:focus-visible::after{outline:2px solid var(--f-focus);outline-offset:-2px;border-radius:4px}:is(.g-needs,.g-stuck) .htt{font-weight:700}
.hsb{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;line-height:16px;color:var(--f-mute)}.hbr{font:11.5px ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:-.02em}.hst .hsb{display:flex;gap:9px}.hpl{display:none;position:relative;z-index:1;flex:none;margin-right:9px;color:var(--f-mid);text-decoration:none}.hpl:hover{text-decoration:underline;text-underline-offset:3px}.hpl i{font-style:normal;color:var(--f-mute)}.hst .hpl{margin:0}.hdl{min-width:0;overflow:hidden;text-overflow:ellipsis;color:var(--f-mid)}.hdl .i{width:13px;height:13px;margin-right:5px;vertical-align:-2px;color:var(--f-red)}.hrn{flex:none;max-width:60%;overflow:hidden;text-overflow:ellipsis}.hnt{overflow:hidden;text-overflow:ellipsis}
.hrow:is(.g-work,.g-wrap):not(.hst) .hnt{color:var(--f-runt)}.hrow:not(.g-needs,.g-stuck):not(.hst) .hbr:not(:has(+ .hnt:empty)){display:none}.hrow:is(.g-needs,.g-stuck):not(.hst) .hbr+.hnt{display:none}
.hph{display:grid;grid-template-columns:repeat(6,1fr);gap:2px;align-items:center}.hph i{pointer-events:none;height:4px;border-radius:1px;background:var(--f-off);opacity:.62}.hph .dn{background:var(--f-edge);opacity:1}.hph .now{height:13px;border-radius:2px;background:var(--f-edge);opacity:1}
.hph .now.g-needs{background:var(--f-you);box-shadow:inset 0 0 0 1px var(--f-youl)}.hph .now.g-work{background:var(--f-run)}.hph .now.g-stuck{background:var(--f-red)}.hph .now.g-wrap{background:transparent;box-shadow:inset 0 0 0 1.5px var(--f-run);animation:hcyc 4.8s ease-in-out infinite}
.hpw{overflow:hidden;white-space:nowrap;font-size:12px;font-weight:500;color:var(--f-mid)}.hpn{font-size:12px;color:var(--f-mute);font-variant-numeric:tabular-nums;text-align:right}
.hac{display:flex;justify-content:flex-end;min-width:0;overflow:hidden}.htr{flex:none;display:block}.htr.b2{display:none}.x-base{fill:var(--f-off)}.x-quiet{fill:var(--f-edge)}.x-work{fill:var(--f-run)}.x-wait{fill:var(--f-you);stroke:var(--f-youl);stroke-width:.6}.x-commit{fill:var(--f-ink)}.x-failed{fill:none;stroke:var(--f-red);stroke-width:1.5}
.hmeta{display:contents}.hc{position:relative;z-index:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;line-height:15px;color:var(--f-mid);font-variant-numeric:tabular-nums;text-decoration:none;pointer-events:none}a.hc{pointer-events:auto}a.hc:hover{text-decoration:underline;text-underline-offset:3px}.hc i{font-style:normal;color:var(--f-mute)}.hc i[title]{pointer-events:auto}.hc .c-passed{color:var(--f-runt)}.hc .c-failed{color:var(--f-red)}.k-la{color:var(--f-mute)}
:is(.k-ru,.k-pr) i{display:block;overflow:hidden;text-overflow:ellipsis}
.hact{position:relative;z-index:1;display:flex;justify-content:flex-end;gap:4px;min-width:0}.hact form{display:flex;justify-content:flex-end;flex:1;min-width:0}.hact .hb{display:block;flex:1;min-width:0;min-height:25px;padding:0 4px;font-size:12.5px;line-height:25px;text-align:center;overflow:hidden;text-overflow:ellipsis}.hact .hb.going::before{display:inline-block;margin-right:7px;vertical-align:-1px}.hact .hb.flat{flex:0 1 auto;padding:0 10px}
.hon{grid-template-rows:minmax(43px,auto)}.hon .htt{white-space:normal}.hmore{width:24px;height:25px;padding:0;flex:none;border:0;border-radius:4px;background:none;color:var(--f-mute)}.hmore:hover{background:var(--f-tone2);color:var(--f-ink)}.hmore[aria-expanded=true] .i{rotate:180deg}
.hopen{position:relative;z-index:1;grid-column:2/-1;min-width:0;padding:4px 0 14px;display:flex;flex-direction:column;gap:10px;cursor:auto}.hopen .why{margin:0;white-space:pre-line;overflow-wrap:anywhere;color:var(--f-mid)}.hopen .ask,.hopen .acts,.hopen .note{padding:0}.hopen .acts{flex-wrap:wrap}.hopen .hand{margin:0;color:var(--f-mid)}.hopen .hand dt{color:var(--f-mute)}.hopen .hand dd{margin:0;min-width:0}.hopen .reply[open]{order:0}.hopen .reply[open]>summary{display:none}.hopen :is(button,.btn):not(.icon,:disabled){border-color:transparent;background:var(--f-tone);color:var(--f-ink)}.hopen :is(button,.btn):not(.icon,:disabled):hover{background:var(--f-tone2)}.hopen :is(.you,.rec,.primary):not(:disabled){background:var(--f-pcap);color:var(--f-pt)}.hopen :is(.you,.rec,.primary):not(:disabled):hover{background:var(--f-pcaph)}.hopen :is(input[type=text],textarea){border-color:var(--f-edge);background:var(--f-plate)}.hopen a:not(.btn){color:inherit}.hopen:focus{outline:0}
@container hlist (min-width:980px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 28px 144px 42px 100px 78px 28px 124px}.hcols,.hrow{column-gap:12px}.htr.b1{display:none}.htr.b2{display:block}:is(.k-ru,.k-pr) i{display:inline}}
@container hlist (min-width:1200px){.hrow:not(.hst){min-height:35px}.hon:not(.hst){grid-template-rows:minmax(35px,auto)}.hrow:not(.hst) .htc{display:flex;align-items:baseline;gap:11px}.hrow:not(.hst) .htt{flex:none;max-width:62%}.hrow:not(.hst) .hsb{display:flex;align-items:baseline;gap:11px;flex:1;min-width:0;line-height:18px}.hrow:not(.hst) .hsb .hbr,.hrow:not(.hst) .hsb .hbr+.hnt{display:block!important}.hsb .hbr{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}.hrow:not(.hst) .hnt{order:-1;flex:0 1 auto;min-width:0}}
@container hlist (max-width:799px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 28px 72px 66px 58px 28px 116px}.k-is{display:none}}
@container hlist (max-width:749px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 28px 72px 58px 28px 116px}.k-ru{display:none}}
@container hlist (max-width:679px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 72px 58px 28px 116px}.hpn,.hcols .k-pl{display:none}}
@container hlist (max-width:644px){.hcols .k-ac{visibility:hidden}}
@container hlist (max-width:560px){.hopen .hand{grid-template-columns:1fr;gap:2px}.hopen .hand dd{margin-bottom:6px}}
@container hlist (max-width:619px){.hlist>*{--g:16px minmax(0,1fr) 70px 46px 72px 28px 116px}.k-pr{display:none}.hpl{display:inline}}
@media(max-width:639px){.hcols{display:none}.hrow{grid-template-columns:16px 70px 46px minmax(26px,1fr) auto;grid-template-areas:"g t t t a" "g l w p a" "g m m m m";gap:3px 6px;min-height:84px;padding:7px 8px}.hrow.hon{grid-template-rows:none}
.hgl{grid-area:g;align-self:start;margin-top:2px}.htc{grid-area:t;display:flex;align-items:baseline;gap:8px}.hst .htc{display:block}.hst .hsb{min-height:18px}.htt{flex:0 1 auto;max-width:100%;font-size:15.5px;line-height:20px;letter-spacing:-.01em}.hsb{flex:1 1 0;min-width:0;font-size:13px;line-height:18px}.hrow:is(.g-needs,.g-stuck):not(.hst) .hsb:not(:has(.hdl)),.hrow .hsb :is(.hbr,.hpl){display:none}.htc:has(.hdl){display:block}
.hph{grid-area:l}.hpw{grid-area:w;min-height:17px}.hrow .hpn{grid-area:p;display:block;text-align:left}.hac{grid-area:3/2/4/-1;justify-self:end;margin:5px 0 -4px}.hmeta{grid-area:m;display:flex;gap:0 9px;min-width:0;margin-right:80px}.hmeta .hc{flex:none;font-size:12.5px;line-height:18px;color:var(--f-mute)}.hrow .hmeta .hc:empty{display:none}.hrow .k-ru{flex:0 1 auto;min-width:0;display:block}.hrow .k-is,.hrow .k-pr{display:block}.hmeta i{display:inline}.hmeta a.k-pr{overflow:visible;color:var(--f-mid)}.hmeta a.k-pr::after{content:"";position:absolute;inset:-20px -5px -7px}
.hact{grid-area:a;align-self:start;gap:0}.hact form{flex:none}.hact .hb,.hact .hb.flat{flex:none;min-height:44px;min-width:76px;padding:0 9px;font-size:13.5px;line-height:44px}.hact .hmore{width:44px;height:44px;margin-right:-10px}.hopen{grid-column:1/-1}.hopen :is(button,.btn){min-height:44px}.hopen input:not([type=radio],[type=checkbox]){min-height:44px;font-size:16px}}
@media(prefers-reduced-motion:reduce){:is(.hm,.hrows) *,:is(.hm,.hrows) *::before{animation:none!important;transition:none!important}}
`;

// The kit's rhythm (ui.js): 13px body, 12px secondary, 11px captions, radius 6, 28px controls, color only for state. A touch screen gets bigger controls.
// The Start form's rules by position, so no page needs a <style> of its own (style-src 'self'): the Nth choice of a .seg shows the Nth hint,
// and the Nth agent kind shows the Nth model block. ponytail: 8 positions; a ninth choice or agent kind shows no hint and no model block, raise SLOTS then.
const SLOTS = [1, 2, 3, 4, 5, 6, 7, 8];
const NTH = (n) => `:nth-child(${n} of :is(.mk,.mnone))`, AG = (n) => `form.start:has(.seg.agents label:nth-child(${n}) input:checked)`;
const BY_SLOT = SLOTS.map((n) => `.seg:has(label:nth-child(${n}) input:checked) ~ .seg-hint:nth-child(${n} of .seg-hint){display:block}`
  + `${AG(n)}:has(input[name=custom][value="1"]:checked) .mcol>.mk${NTH(n)}{display:block}`
  + `${AG(n)} .mcol>.mnone${NTH(n)}{display:block}`
  + `${AG(n)} .mcol:has(>.mnone${NTH(n)})>.seg{opacity:.45;pointer-events:none}`).join("");
export const CSS = `${themed(`:root{${cssVars()};color-scheme:light dark;--bg:light-dark(#fff,#161618);--fg:light-dark(#18181b,#e4e4e7);--muted:light-dark(#71717a,#a1a1aa);--dim:light-dark(#a1a1aa,#71717a);--border:light-dark(#e4e4e7,#2a2a2e);--input:light-dark(#d4d4d8,#3f3f46);--raised:light-dark(#f4f4f5,#27272a);--hover:light-dark(#f4f4f5,#222226);--sel:light-dark(#e4e4e7,#303036);--primary:light-dark(#18181b,#fafafa);--primary-fg:light-dark(#fafafa,#18181b);--you:light-dark(#a16207,#f5c542);--blocked:light-dark(#dc2626,#f87171);--working:light-dark(#b45309,#e5c07b);--done:light-dark(#16a34a,#86d38a);--link:light-dark(#2563eb,#7ab7ff);--surface:light-dark(#fafafa,#1e1e21)}:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}`)}
*{box-sizing:border-box}body{margin:0;padding-left:env(safe-area-inset-left);padding-right:env(safe-area-inset-right);background:var(--bg);color:var(--fg);font:13px/1.4 system-ui,-apple-system,sans-serif}
a{color:inherit}.grow{flex:1;min-width:0}.i{width:14px;height:14px;flex:none}.spin{animation:spin .9s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
body:has(#loading) .rf svg,.icon.going svg{animation:spin .9s linear infinite}
.bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 20px;border-bottom:1px solid var(--border);position:sticky;top:0;background:var(--bg);z-index:1}
.bar h1{font-size:15px;font-weight:600;margin:0}.sub{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}.also{font-size:12px;color:var(--muted)}.also a{color:var(--link)}
.warn{display:flex;align-items:center;gap:6px;min-width:0;font-size:11px;color:var(--working)}
main{display:flex;flex-direction:column;gap:2px;padding:0 12px 12px}
form{display:inline-flex;align-items:center;gap:6px;margin:0}
button,.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:28px;padding:0 10px;flex:none;border:1px solid transparent;border-radius:6px;background:transparent;color:var(--fg);font:500 12px system-ui,-apple-system,sans-serif;white-space:nowrap;text-decoration:none;cursor:pointer}
button:hover,.btn:hover{background:var(--hover)}button:disabled{opacity:.5;pointer-events:none}button.going:disabled{opacity:.85}.icon{width:28px;padding:0}
.going:not(.icon)::before{content:"";width:10px;height:10px;flex:none;border:2px solid;border-right-color:transparent;border-radius:50%;animation:spin .9s linear infinite}
@media(prefers-reduced-motion:reduce){.spin,body:has(#loading) .rf svg,.icon.going svg,.going:not(.icon)::before{animation:none}}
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
.pill{border:1px solid var(--line,#888);border-radius:999px;padding:6px 14px;background:var(--bg,#fff);color:inherit;font:inherit;cursor:pointer}#newdata{position:fixed;bottom:calc(16px + env(safe-area-inset-bottom));left:calc(50% + (env(safe-area-inset-left) - env(safe-area-inset-right)) / 2);translate:-50% 0;z-index:10}.docedit textarea{width:100%;font:13px ui-monospace,SFMono-Regular,Menlo,monospace;field-sizing:content;min-height:50vh}.docedit{display:flex;flex-direction:column;align-items:stretch;gap:0}.dbar{position:sticky;top:0;z-index:1;padding:8px;background:var(--bg)}
.doc{padding:4px 8px;line-height:1.55;overflow-wrap:anywhere}.doc h1{font-size:18px}.doc h2{font-size:15px}.doc h3{font-size:13px}.doc a{color:var(--link)}.doc pre{padding:8px;overflow-x:auto;border-radius:6px;background:var(--raised);overflow-wrap:normal}.doc table{display:block;overflow-x:auto;border-collapse:collapse;overflow-wrap:normal}.doc th,.doc td{padding:4px 8px;border:1px solid var(--border);text-align:left}
.note{margin:0;padding:4px 8px;font-size:12px;color:var(--dim)}.said{margin:0;padding:6px 8px;font-size:12px;color:var(--muted)}.bad{color:var(--blocked)}
.toasts{position:fixed;left:max(20px,env(safe-area-inset-left));bottom:calc(20px + env(safe-area-inset-bottom));display:flex;flex-direction:column;gap:8px;width:min(400px,calc(100vw - 24px));z-index:9}
.toast{--t:var(--done);display:grid;grid-template-columns:1fr auto;gap:2px 10px;padding:11px 12px 11px 14px;border:1px solid var(--border);border-left:3px solid var(--t);border-radius:6px;background:var(--surface);box-shadow:0 10px 30px #0006;transition:opacity .25s,translate .25s;transition-delay:calc(sibling-index()*60ms)}
@starting-style{.toast{opacity:0;translate:0 12px}}
.toast.t-stop{--t:var(--blocked)}.toast b{font-weight:650}.toast p{margin:0;grid-column:1;font-size:12px;color:var(--muted)}.toast p:empty{display:none}.toast .x{grid-row:1/3;grid-column:2;align-self:start;color:var(--dim);font-size:16px;line-height:1;text-decoration:none}
.ask,.rq{display:flex;flex-direction:column;gap:6px;min-width:0}.ask{padding:6px 8px 6px 32px}.rq form{flex-wrap:wrap}.rq button[value=allow]{order:-1}.rq .note{padding:0;color:var(--muted)}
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
.shade{position:fixed;inset:0;background:#0008}.shade,.dlg{z-index:4}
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
#app,#page{display:contents}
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
.wtop{display:flex;align-items:center;flex-wrap:wrap;gap:6px 18px;padding:13px 16px}.wbody{flex:1 1 280px;min-width:0}.wbody h3{margin:4px 0 0;font-size:15px;font-weight:620}.wcard .t{flex:none;overflow:visible;white-space:normal}.wcard .why{margin:3px 0 0;color:var(--muted)}.wcard .hand{margin-top:8px;color:var(--muted)}.wcard .hand dt{color:var(--dim);white-space:nowrap}.wcard .hand dd{margin:0;min-width:0}.wcard:has(.hand) .wtop{align-items:flex-start}
.facts{display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px;margin-top:8px;font-size:12px;color:var(--dim)}.fact{color:var(--c,var(--dim))}.mini{display:inline-flex;gap:2px;margin-right:6px;vertical-align:middle}.mini i{width:12px;height:5px;border-radius:2px;background:color-mix(in srgb,var(--fg) 22%,transparent)}.mini .d{background:var(--done)}.mini .n{background:var(--link)}
.wcard .acts,.wcard .reply,.wask{position:relative;z-index:1}.wcard .acts{padding:0}.wask{padding:12px 16px;border-top:1px solid var(--border)}.wask .ask{padding:0}
.reply:not([open]){flex:none}.reply[open]{order:9;flex:1 0 100%}.reply summary{list-style:none;color:var(--muted)}.reply summary::-webkit-details-marker{display:none}.reply form{display:flex;margin-top:8px}.reply input[type=text]{flex:1}
button.you,.btn.you,.wcard.t-you .rec{background:var(--you);color:#161618}button.you:hover,.btn.you:hover{background:var(--you);opacity:.9}
.wempty{display:grid;gap:4px;justify-items:start;margin:0 0 8px;padding:20px;border:1px dashed var(--border);border-radius:10px}.wempty h3{margin:0;font-size:15px;font-weight:650}.wempty p{margin:0 0 8px;color:var(--muted)}
@container wcard (max-width:520px){.wtop{flex-direction:column;flex-wrap:nowrap;align-items:stretch}.wcard:has(.hand) .wtop{align-items:stretch}.wbody{flex:none}.wcard .acts{flex-wrap:wrap}.wcard .hand{grid-template-columns:1fr;gap:2px}.wcard .hand dd{margin-bottom:6px}.wcard .hand dd:last-child{margin-bottom:0}}
.t-you{--c:var(--you)}.t-work{--c:var(--link)}.t-wrap{--c:var(--muted)}.t-stop{--c:var(--blocked)}.t-done{--c:var(--done)}.t-idle{--c:var(--muted)}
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
@media(max-width:520px){.sect.two{grid-template-columns:1fr}.dlg,.dlg.wide,.dlg.small{inset:0;transform:none;width:auto;max-width:none;height:auto;max-height:none;border:0;border-radius:0;overflow-y:auto}form.start .fill{flex:none}form.start .list{max-height:45dvh}#bl{min-height:45dvh}.list .opt .meta{display:none}.dense>.meta{display:none}.track .dense>.meta{display:block}.row.dense{padding:6px 8px}.t{white-space:normal}.bar{padding:10px var(--s-4)}.opt{flex-wrap:wrap}.opt .hint{flex-basis:100%;padding-left:21px}.pop.grid,.pop.grid.down.r{position:fixed;left:12px;right:12px;top:auto;bottom:12px;width:auto;max-width:none}
.dlg .bar,.chips,.tabs,.track .tabs,.sect,.pad,.pad2,.doc,.rail{padding-inline:var(--s-4)}.tabs{scroll-padding-inline:var(--s-4)}main,.list{padding-inline:var(--s-2)}.tpane>.row{margin-inline:var(--s-2)}.docedit{padding-inline:var(--s-4)}.docedit .dbar{padding-inline:0}.docedit .meta{white-space:normal}.toasts{left:max(var(--s-4),env(safe-area-inset-left));right:max(var(--s-4),env(safe-area-inset-right));width:auto}
.bar{padding-top:max(10px,env(safe-area-inset-top))}.dlg{padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}.pop.grid,.pop.grid.down.r{left:max(12px,env(safe-area-inset-left));right:max(12px,env(safe-area-inset-right))}}
@media(max-height:520px){.dlg,.dlg.wide,.dlg.small{overflow-y:auto}form.start .fill{flex:none}.dlg .list{min-height:88px}form.start .list{max-height:45dvh}form.start{flex:none;min-height:auto}}
.still *{transition:none!important;animation:none!important}
@media(min-width:521px){.rail .pop.grid{position:fixed;left:auto;right:max(12px,env(safe-area-inset-right));top:auto;bottom:12px;max-width:calc(100vw - 24px)}}@media(pointer:coarse){body{font-size:15px}button,.btn{height:36px;padding:0 12px;font-size:14px}.icon{width:36px;padding:0}.row.dense{min-height:44px}.meta,.sub,.ref,.cap,code{font-size:12px}.sec,.note,.said,.foot,.opt .hint{font-size:13px}input[type=text],input[type=password],textarea{height:36px;font-size:16px}textarea{height:auto}.pop .opt{padding:9px 10px;font-size:14px}.chip{padding:6px 10px;font-size:13px}.pop.grid button{height:36px;font-size:14px}}${LIST_CSS}`;

export const layout = (title, body, head = "") =>
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">${head}<title>${esc(title)}</title><link rel="stylesheet" href="/home.css"></head><body>${body}</body></html>`;
export const httpsOnly = (url) => (typeof url === "string" && url.startsWith("https://") ? url : null); // a link that leaves Home
const CAPTION = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back", cleanup: "Cleanup" };
export const trackHref = (repo, path, tab = "") => `/track?repo=${encodeURIComponent(repo)}&path=${encodeURIComponent(path)}${tab ? `&tab=${tab}` : ""}`;
// A problem card for the page: its text (rowCard's `problem`) as parts whose html is markdownPlain's output (markdown.js: no HTML, only http(s) links).
// The engine puts a pull request's address on the second line of the text (activation_reason in engine/muster/decisions.py): a GitHub one there,
// alone on its line, is drawn as a short link. Every other address stays as written.
const prLine = (text) => text.replace(/^([^\n]*\n)(https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/(\d+))(?=\n|$)/, "$1[Open PR #$3]($2)");
export function cardParts(card) {
  if (!card || card.problem == null) return card;
  const { problem, ...rest } = card;
  return { ...rest, parts: handoffParts(prLine(problem)).map((p) => ({ label: p.label, html: markdownPlain(p.text) })) };
}
// A request as data: every text, choice and condition that `Ask` in app/views.js draws. GET /api/home and /api/track send it as it is. html is markdownLines' output. It and a problem card's parts[].html (cardParts) are the values that hold markup.
// repo: the repository Home shows now, or on the Track page its place (its { repo, track, tab }). releaseBase: the release origin's address:
// a release choice is a link (href) to the release page there, never a button: this origin refuses it (RELEASE_ELSEWHERE).
// merge: the choice merges; Home's closed row acts at once on no other one (buttonOf in app/logic.js).
export function reqOf(q, repo = "", releaseBase = "") {
  const permission = q.kind === "permission", one = q.questions.length === 1, buttons = one && !q.questions[0].multi; // buttons: a tap on a choice answers, so a choice can be recommended, disabled or a link
  return {
    id: q.id, kind: q.kind, caption: CAPTION[q.kind] ?? q.kind, tool: q.tool || null, note: q.note || null,
    permission: permission ? { command: q.card?.command || null, why: q.card?.why || null } : null,
    questions: permission ? [] : q.questions.map((x, i) => ({ html: markdownLines(x.text), multi: !!x.multi, choices: (q.choices[i] ?? []).map((label, j) => ({
      label, hint: x.hints?.[j] || "", rec: buttons && !!q.recommended && q.actions?.[j] === q.recommended, disabled: buttons && q.unready?.label === label, ...(buttons && isMerge(q, j) ? { merge: true } : {}),
      ...(buttons && q.release && releaseBase && RELEASE_PICKS.includes(label) && q.unready?.label !== label ? { href: `${releaseBase}/release?${new URLSearchParams({ id: q.id, ...(typeof repo === "string" ? { repo } : repo), pick: label })}` } : {}),
    })) })),
    typed: !permission && q.kind !== "cleanup" && one && !q.release ? (q.kind === "question" ? "or type an answer" : "or type what to change: it is sent back") : null,
    cleanup: q.kind !== "cleanup" ? null : { worktree: q.worktree || null, workspace: q.workspace || null,
      guidance: q.questions.some((x) => x.text.includes("cannot preserve:")) ? "Resolve the preservation problem above in this folder, then retry cleanup." : "Commit and push work you want to keep, then retry cleanup." },
  };
}

// The form of a confirm: the hidden fields, the text, the release code when asked, Cancel and the button. confirmPage and releasePage both draw it.
const confirmForm = ({ text, action, fields, label, back, code = false }) => {
  const hiddens = Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => `<input type="hidden" name="${esc(k)}" value="${esc(x)}">`)).join("");
  const ask = code // a Release or a Roll back: the release code to type
    ? `<label class="field">Release code<input type="password" name="code" autocomplete="off" required autofocus></label><p class="hint">Only you know this code. A tap without it releases nothing.</p>`
    : "";
  return `<form method="post" action="${esc(action)}">${hiddens}<div class="pad confirm"><p>${esc(text)}</p>${ask}<div class="line"><span class="grow"></span>${link(back, "Cancel", "btn secondary")}<button class="danger">${esc(label)}</button></div></div></form>`;
};
// The page that asks before an answer that cannot be taken back. Nothing has run when it is drawn. A click beside the window (the shade) goes back.
export const confirmPage = (o) => layout("Confirm", `<a class="shade" href="${esc(o.back)}" aria-label="Cancel"></a><div class="dlg small"><header class="bar"><h1>Confirm</h1><span class="grow"></span>${link(o.back, "✕", "btn secondary")}</header>${confirmForm(o)}</div>`);

// The release origin's page: no shade, no script. fields: a confirm; said: { title, text, again } a result or a refusal.
export const releasePage = ({ title, text, fields, label, back, code = false, said }) => layout(title, `<div class="dlg small"><header class="bar"><h1>${esc(title)}</h1></header>${fields
  ? confirmForm({ text, action: "/answer", fields, label, back, code })
  : `<div class="pad confirm">${said.title ? `<p><b>${esc(said.title)}</b></p>` : ""}${said.text ? `<p>${esc(said.text)}</p>` : ""}<div class="line">${said.again ? link(said.again, "Try again", "btn secondary") : ""}${link(back, "Back to Home", "btn secondary")}</div></div>`}</div>`);

// What a row asks, as data: its open requests, else the command its agent wants approved, else the Reply box (with the agent's questions, when it named them). null: nothing.
export const askFor = (lane, row, repo = "", releaseBase = "") => (row.requests?.length ? { requests: row.requests.map((q) => reqOf(q, repo, releaseBase)) }
  : row.approve ? { approve: { card: row.approve.card, id: row.approve.id, text: row.approve.text } }
  : row.reply ? { reply: { card: row.reply, expectAsk: row.ask?.id ?? "", questions: row.ask?.questions ?? [] } }
  : row.noReply ? { noReply: row.noReply } : null);
// The ▾ of a step and of Pause: a row per installed agent kind and a button per model it offers (rows: [{ key, name, models: [{ name, label }] }]).
// Each button starts the step at once with that kind and model; the step's own button starts the default kind. No radios: a form sent by the step
// button has no pick. No <select> either: each browser draws its own arrow on one.
// ponytail: the menu opens downward (.pop.down.r); a row at the foot of the page can need a scroll to see it.
// pickRows: that menu as data. A model's value is what its button sends (pick); the first one is the kind's own model.
export const pickRows = (rows) => rows.map((a) => ({ key: a.key, name: a.name, why: a.models.length ? "" : a.why, models: [{ name: "", label: "Default" }, ...a.models].map((m) => ({ value: a.key + ":" + (m.name && pickValue(m)), label: m.label })) }));
// The Track page. place: { repo, track, tab }. acts, under: HTML, as on its Home row.
export const TABS = ["chat", "design", "plan", "pr", "issues"];
// What the Track page shows, as data: GET /api/track sends it. pane.html is markdown's output; edit is the document form's fields, or null when the text is shown.
export function trackParts({ place, row, detail, relay = null, step, edit = null }) {
  const tab = place.tab === "chat" && !relay ? "design" : place.tab, it = row.item, done = it.progress?.total ? ` ${it.progress.done}/${it.progress.total}` : "";
  const label = { design: "Design", plan: "Plan" + done, pr: it.pr ? `PR #${it.pr.number}${it.pr.isDraft ? " (draft)" : ""}` : "PR", chat: "Chat", issues: `Issues (${tab === "issues" ? detail.issues.length : it.issues.length})` }; // a number can be a pull request: known only when the tab has loaded them
  const editable = !it.worktreeUnavailable && !unavailable(it.run) && !ownsTree(it.run, it.merged) && detail.text !== null && (tab === "design" || tab === "plan") && !!it[tab] && !detail.text.includes("\r");
  const tasks = tab === "plan" ? planTasks(detail.text, it.pr?.body) : null, html = detail.text === null ? null : markdown(detail.text);
  // An empty tab: what it waits for, and whether the step's own form stands there, when that step is what fills it.
  const invite = (filled) => (filled ? null : { title: EMPTY.tab[tab][0], text: EMPTY.tab[tab][1], step: !!tabStep(it, tab, step) });
  const doc = () => {
    const form = edit && editable ? edit : null;
    return { kind: "doc", html: form ? null : html, editable, edit: form, tasks: tasks ?? [], invite: invite(it[tab] || edit) };
  };
  const pane = {
    design: doc, plan: doc, chat: () => ({ kind: "chat" }),
    pr: () => ({ kind: "pr", row: it.pr ? { ref: `#${it.pr.number}`, title: it.pr.title, meta: it.merged ? "merged" : String(it.pr.state ?? "").toLowerCase(), url: httpsOnly(it.pr.url) } : null, html, invite: invite(it.pr) }),
    issues: () => ({ kind: "issues", rows: detail.issues.map((i) => ({ ref: `#${i.number}`, title: i.failed ? "couldn't load" : i.title, meta: String(i.state ?? "").toLowerCase(), url: httpsOnly(i.url) })), invite: invite(detail.issues.length) }),
  }[tab]();
  return { title: row.title, sub: `${it.repo} · ${it.branch}`, tab, tabs: TABS.filter((k) => k !== "chat" || relay).map((key) => ({ key, label: label[key], on: key === tab })), error: detail.error, pane,
    state: trackState(it, { log: detail.log, step, tasks }), deliveries: deliveryLines(it.run) };
}

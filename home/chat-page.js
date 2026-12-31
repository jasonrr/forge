// The Chat tab of web Home: each relay event drawn as one piece of HTML { id, html }, and the tab itself.
// A piece's html carries its own id. A new id goes at the end of #chat, except an id that starts with "q-" (a queued message), which goes in #queued; an empty html removes the piece.
// Every value from an event passes through esc; Markdown drawings allow no raw HTML and only agent messages can embed pictures. A class name comes only from the fixed lists below.
import { esc, post } from "./page.js";
import { chatMarkdown, markdown, pic } from "./markdown.js";
import { themed } from "./design.js";
import { EMPTY, termControls, OPEN_AGENT } from "./model.js";

export const CHAT_CSS = themed(":root{--ok:light-dark(#10b981,#34d399);--fail:light-dark(#dc2626,#f87171);--failtx:light-dark(#b91c1c,#fca5a5);--oktx:light-dark(#047857,#6ee7b7);--warn:light-dark(#b45309,#fbbf24);--live:light-dark(#3b82f6,#60a5fa);--paper:light-dark(var(--bg),#1e1e21)}") + "\n@container track (max-width:859px){.track:not(.assistant-page) .chat{font-size:14px}}\n.track{--ok:var(--f-runt);--oktx:var(--f-runt);--fail:var(--f-red);--failtx:var(--f-red);--live:var(--f-runt);--paper:var(--f-tone)}\n.chatbox{display:grid;grid-template:minmax(0,1fr) auto/minmax(0,1fr);height:100%}\n@scope (.chatbox, form:has(>.replybox)) {\n.chat{--f3:color-mix(in srgb,var(--fg) 3%,transparent);--f6:color-mix(in srgb,var(--fg) 6%,transparent);--f10:color-mix(in srgb,var(--fg) 10%,transparent);--f20:color-mix(in srgb,var(--fg) 20%,transparent);--f70:color-mix(in srgb,var(--fg) 70%,transparent);--f90:color-mix(in srgb,var(--fg) 90%,transparent);--line:color-mix(in srgb,var(--border) 60%,transparent);display:flex;flex-direction:column;gap:16px;width:100%;max-width:44rem;margin:0 auto;padding:22px 16px 8px;font-size:15px;line-height:1.56;overflow-wrap:anywhere}\n.ic{flex:none}\n.mono{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:-.025em;color:var(--muted);font-variant-numeric:tabular-nums}\n.paper{padding:12px;background:var(--paper);border:1px solid var(--line);border-radius:16px}\n.field{background:var(--f6);border-radius:12px}\n.ok{color:var(--ok)}\n.fail{color:var(--fail)}\n.dimc{color:var(--muted)}\n.live{color:var(--live)}\n.user{display:grid;grid-template-columns:minmax(12%,1fr) auto;margin:6px 0 4px}\n.user>div{grid-column:2;padding:9px 14px;border-radius:15px;background:var(--f-tone);overflow-wrap:anywhere}\n.user>.mono{grid-column:2;justify-self:end;color:var(--muted);font-size:12px;overflow-wrap:anywhere}\n.user.failed>div{border:1px solid var(--fail)}\n.plan{display:flex;flex-direction:column;gap:12px;max-width:24rem}\n.plan .hd{display:flex;justify-content:space-between;align-items:baseline;font-size:13.5px;font-weight:500}\n.bar3{display:block;width:100%;height:3px;border:0;appearance:none;border-radius:9px;background:var(--f6);box-shadow:inset 0 0 0 1px var(--border);overflow:hidden}\n.bar3::-webkit-progress-bar{background:transparent}\n.bar3::-webkit-progress-value{background:color-mix(in srgb,var(--fg) 80%,transparent)}\n.bar3::-moz-progress-bar{background:color-mix(in srgb,var(--fg) 80%,transparent)}\n.steps{display:flex;flex-direction:column;gap:10px}\n.step{display:flex;gap:10px;align-items:center;font-size:13.5px;color:var(--muted)}\n.step.on{align-items:flex-start;color:var(--f90)}\n.step small{display:block;margin-top:2px;font-size:12px;color:var(--muted)}\n.slot{display:flex;align-items:center;justify-content:center;width:16px;height:16px;flex:none}\n.step.on .slot{height:20px}\n.dot{width:6px;height:6px;border-radius:9px;background:color-mix(in srgb,var(--fg) 15%,transparent);box-shadow:inset 0 0 0 1px var(--border)}\n.appr{display:flex;flex-direction:column;gap:14px;max-width:26rem;padding:16px;border-radius:20px}\n.appr .hd{display:flex;align-items:center;gap:12px}\n.chipi{display:flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:12px;background:var(--f6);color:var(--muted);flex:none}\n.chipi.d{background:color-mix(in srgb,var(--fail) 10%,transparent);color:var(--fail)}\n.appr b{display:block;font-size:13.5px;font-weight:500;line-height:1.4}\n.appr small{font-size:12px;color:var(--muted)}\n.cmd{padding:10px 14px;font:12px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--f70);overflow-x:auto;white-space:pre}\n.appr .worker-message{padding:10px 14px;white-space:pre-wrap;overflow-wrap:anywhere}\n.foot{display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:8px;min-height:32px}\n.offer{display:grid;gap:8px;max-width:36rem;font-size:13.5px}\n.offer dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 12px;margin:0}\n.offer :is(dt,small){color:var(--muted)}\n.offer small{display:block}\n.offer dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}\n.offer .foot a{display:inline-flex;align-items:center;min-height:32px;padding:0 6px}\n.rcpt{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--muted)}\n.chat button.pill,.compose button.pill{height:32px;padding:0 14px;border-radius:999px;font:500 12px system-ui,-apple-system,sans-serif;color:var(--muted)}\n.chat button.pill:hover{background:var(--f6)}\n.chat button.ink{background:var(--fg);color:var(--bg)}\n.chat button.ink:hover{background:var(--fg);opacity:.9}\n.chat button.red{background:var(--fail);color:var(--bg)}\n.chat button.sm{height:28px;padding:0 10px}\n.stop{display:flex;align-items:center;gap:8px}\n.rp{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;background:var(--f6)}\n.errb{display:flex;align-items:flex-start;gap:10px;max-width:30rem;padding:12px 16px;border-radius:16px;background:color-mix(in srgb,#ef4444 8%,transparent);font-size:14px}\n.errb b{display:block;font-weight:500;color:var(--fail)}\n.errb small{display:block;margin-top:2px;font-size:13px;line-height:1.375;color:color-mix(in srgb,var(--fail) 70%,transparent)}\n.unk{display:flex;align-items:center;gap:10px;max-width:26rem;padding:8px 14px;border-radius:12px}\n.jump{grid-area:1/1;align-self:end;justify-self:center;display:inline-flex;align-items:center;gap:6px;margin-bottom:8px;padding:6px 14px;border-radius:999px;font-size:12px;box-shadow:0 4px 14px #0002;z-index:1}\n.compose{grid-row:2;width:100%;min-height:0;overflow:auto;max-width:44rem;margin:0 auto;padding:8px 16px max(10px,env(safe-area-inset-bottom));overflow-wrap:anywhere}\n.qrun{display:flex;align-items:center;gap:10px;padding:10px 12px;font-size:13.5px}\n.ping{width:8px;height:8px;border-radius:9px;background:var(--live);box-shadow:0 0 0 3px color-mix(in srgb,var(--live) 25%,transparent);flex:none}\n.qhd{display:flex;justify-content:space-between;padding:0 4px}\n.qit{display:flex;align-items:center;gap:10px;padding:8px 8px 8px 12px;border-radius:16px;background:var(--f6);font-size:13.5px;color:color-mix(in srgb,var(--fg) 60%,transparent)}\n.t1{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}\n.gh{display:flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:99px;color:var(--muted)}\n.qlist{display:flex;flex-direction:column;gap:8px;max-height:15dvh;overflow:auto}\n.chat .user>div{white-space:pre-wrap}\n.chat .step.st-completed{color:var(--f90)}\n[hidden]{display:none!important}\n.chat .row2{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:13px}\n.opts{display:flex;flex-direction:column;gap:4px;max-width:26rem;padding:8px}\n.opts .q{padding:4px 8px 6px;font-size:13.5px;font-weight:500;line-height:20px}\n.opts .q small{display:block;font-weight:400;font-size:12px;color:var(--muted)}\n.opt2{display:flex;flex-direction:column;padding:8px;border-radius:12px;font-size:13.5px;line-height:20px;color:var(--f90)}\n.opt2:hover,.opt2.sel{background:var(--f6)}\n.opt2 small{font-size:12px;line-height:16px;color:var(--muted)}\n.chat button.opt2{width:100%;height:auto;align-items:flex-start;justify-content:flex-start;padding:8px;border:0;border-radius:12px;background:transparent;font:inherit;text-align:start;white-space:normal;overflow-wrap:anywhere;cursor:pointer}\n.chat button.opt2:hover{background:var(--f6)}\n.clog{grid-area:1/1;overflow-y:auto;overscroll-behavior:contain;scrollbar-gutter:stable}\n#nomsg:has(+ .chat:not(:empty)){display:none}\n:scope:has(.chat[inert]) :is(#live,#queued){display:none}\n.thumbs{display:flex;gap:20px;overflow:auto;max-height:16dvh;padding:8px 24px 0 0}\n.thumb{position:relative;flex:none}\n.thumb img{display:block;width:48px;height:48px;object-fit:cover;border-radius:8px}\n.thumb.up img{opacity:.5}\n.thumb.bad img{outline:2px solid var(--fail)}\n.thumb .mono{display:block;max-width:10rem;margin-top:4px;color:var(--failtx);overflow-wrap:anywhere}\n.thumb button{position:absolute;top:-8px;left:28px;width:32px;height:32px;padding:0;border:1px solid var(--border);border-radius:50%;background:var(--bg);font-size:16px}\n.pics{display:flex;flex-wrap:wrap;gap:8px}\n.user .pics{grid-column:2;justify-content:flex-end}\n.chat>div:not(.user)>.pics{padding:0 8px}\n.pic img,.pics>img{display:block;max-width:100%;max-height:320px;border-radius:12px}\n:scope.drag{outline:2px dashed var(--live);outline-offset:-4px}\n" + `
.shell{border-radius:24px;background:var(--f-hi);border:1px solid var(--f-edge);padding:4px 6px}
#answer:empty{display:none}#answer{flex:1;min-width:0}#answer form{display:flex}
.compose-row:has(#answer form){display:flex;align-items:end;gap:6px}
#answer:not(:empty)+.shell{padding:4px;border-radius:50%}
#answer:not(:empty)+.shell :is(.entry>:not(#stop),.thumbs,.whyoff),#answer:not(:empty)+.shell:not(:has(#stop:not([hidden]))){display:none}
.replybox.shell{min-width:0;width:100%;flex:1}.replybox.drag{outline:2px solid var(--f-focus)}
.replybox.shell .entry button{font-size:18px;flex:none;min-height:38px}
.thumb>span:first-child{display:block;max-width:12em;overflow-wrap:anywhere;padding:6px 22px 6px 8px;border-radius:8px;background:var(--f-tone)}
.thumb:has(>span:first-child) button{left:auto;right:-12px}.thumb.up>span{opacity:.6}
.shell form{display:block}
.shell:focus-within{outline:1px solid var(--f-mid)}
.entry,.chatmeta{display:flex;align-items:end;gap:4px}
:is(.compose .shell,.replybox.shell) .entry textarea{field-sizing:content;min-width:0;flex:1;padding:8px 3px;min-height:38px;max-height:min(24dvh,168px);overflow:auto;border:0;background:transparent;font-size:16px;line-height:22px;resize:none;outline:0}
:is(.compose .shell,.replybox.shell) .entry textarea:enabled:placeholder-shown{max-height:none}
.entry textarea::placeholder{color:var(--f-mute)}
:is(#entry,.replybox .entry) button{background:transparent}
.entry button{display:grid;place-items:center;width:38px;height:38px;padding:0;border-radius:50%;color:var(--f-mid)}
:is(#entry,.replybox .entry) .round{border:3px solid transparent;background:var(--f-ink);background-clip:padding-box;color:var(--f-rail)}
#stop:before{content:"";width:12px;height:12px;background:currentColor;border-radius:2px}
.entry .toagent{width:auto;padding:0 8px;border-radius:8px;color:var(--f-ink)}
.chatmeta{align-items:center;padding:0 7px 3px 10px}
#reconnecting{white-space:nowrap;color:var(--f-mute)}
#meta{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--f-mute)}
.whyoff{margin:0;padding:0 8px}
.compose [popover]{inset:auto auto calc(var(--kb,0px) + 60px) 50%;transform:translateX(-50%);margin:0;max-height:calc(100dvh - var(--kb,0px) - 72px);overflow:auto;padding:5px;background:var(--f-hi);color:var(--f-ink);border:1px solid var(--f-line);border-radius:10px;box-shadow:0 4px 24px var(--f-drop);font-size:13px}
@supports(bottom:anchor(top)){.compose [popover]{position-anchor:auto;bottom:anchor(top);transform:none;position-try-fallbacks:flip-block}#options{left:auto;right:anchor(right)}#images{left:anchor(left)}}
.compose [popover] button{width:100%;justify-content:start;height:38px}
.issues{overflow-wrap:anywhere}.issues label{display:block;min-height:36px;padding:6px 0}.issues .change{border-top:1px solid var(--f-line);margin-top:10px;padding:8px 0}.issues .change pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:16rem;overflow:auto;font:inherit}.issues small{display:block;color:var(--f-mute)}.issues button,.issues a{min-height:44px}.issues .foot{display:flex;gap:8px;justify-content:end;flex-wrap:wrap}.issues [data-prompt]{padding:4px 8px;margin-right:4px}
.offer .share-files label{display:block;overflow-wrap:anywhere;padding:6px 0}.offer .share-files pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:12rem;overflow:auto}
.compose small{display:block;color:var(--f-mute);padding:4px 10px}
@container track (max-width:520px){.chat{padding:12px 16px 8px}.entry .toagent{padding:0 4px}}
@media(max-width:639px),(pointer:coarse){.offer .foot a{min-height:44px}.entry button,.replybox.shell .entry button{width:44px;height:44px;min-height:44px}:is(#entry,.replybox .entry) .round{border-width:5px}:is(#entry,.replybox .entry) textarea{min-height:44px;padding-block:11px}}
@media(max-height:420px){.compose{padding-block:2px max(2px,env(safe-area-inset-bottom))}.chatmeta{padding-bottom:0}.thumbs{max-height:46px}.thumb img{height:32px}}

.chat>:is(.asst,.tools){min-width:0}
.chat :is(.asst,.thought)>:first-child{margin-top:0}
.chat :is(.asst,.thought)>:last-child{margin-bottom:0}
.chat :is(p,ul,ol,pre,blockquote){margin:8px 0}
.chat :is(h1,h2,h3,h4,h5,h6){font-size:1.04em;margin:14px 0 4px}
.chat :is(ul,ol){padding-left:22px}
.chat code{font:.88em/1.5 ui-monospace,Menlo,monospace;background:var(--f-tone);border-radius:4px;padding:2px 4px}
.chat :is(pre,table){max-width:100%;overflow:auto;display:block;background:var(--f-tone);padding:10px;border-radius:7px}
.chat :is(td,th){padding:4px 8px;text-align:left}
.chat a{color:inherit;text-underline-offset:3px;text-decoration-color:var(--f-edge)}
.chat a:hover{color:var(--f-focus);text-decoration-color:currentColor}
.chat :is(a,summary):focus-visible{outline:2px solid var(--f-focus);outline-offset:2px}
.tools summary{cursor:pointer;display:flex;align-items:baseline;gap:7px;list-style:none;padding:4px 0;border-radius:4px;font-size:13px;color:var(--f-mute)}
.tools summary::-webkit-details-marker{display:none}
.tools summary:before{content:"";width:6px;height:6px;border:solid currentColor;border-width:1.5px 1.5px 0 0;flex:none;transform:rotate(45deg);margin:0 5px 1px 3px}
.tools details[open]>summary:before{transform:translateY(-2px) rotate(135deg)}
.tools details[open]>summary{color:var(--f-mid)}
.items,.thought,.info{margin:4px 0 2px 6px;border-left:1px solid var(--f-off);padding:1px 0 1px 16px}
.info,.thought{font-size:13px;color:var(--f-mute);padding-block:5px}
.preview,.target,.tool-lead{min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.preview{font-style:italic}
details[open]>summary .preview,details:not([open])>summary .why{display:none}
.thought strong{color:var(--f-mid);font-weight:500}
.info code{white-space:pre-wrap;background:none;padding:0;font-size:12px}
.items summary{padding-block:5px}
.trow>summary{white-space:nowrap;overflow:hidden}
.target{font:12px/1.55 ui-monospace,Menlo,monospace;color:var(--f-mid)}
.tools .bad,.tools .bad>summary{color:var(--f-red)}
#live{max-width:44rem;padding:9px 16px 12px 59px;margin:auto;overflow-wrap:anywhere;color:var(--f-runt);font-weight:500;font-size:13px}
.bars{display:inline-block;overflow:hidden;vertical-align:baseline;height:15px;line-height:15px;margin-left:-43px;margin-right:10px;white-space:nowrap}
.bars i+i{margin-left:2px}
.bars i{display:inline-block;vertical-align:bottom;width:3px;border-radius:1px;background:var(--f-run);animation:chat-wave 1.5s ease-in-out infinite alternate;transform-origin:bottom}
${[6,11,8,15,10,5,12].map((h,i) => `.bars i:nth-child(${i+1}){height:${h}px;animation-delay:${-i*320}ms}`).join("")}
@keyframes chat-wave{to{transform:scaleY(.45)}}
@media(prefers-reduced-motion:reduce){.bars i{animation:none}}
}`;

const STATUS = ["pending", "in_progress", "completed", "failed"];
const pickClass = (prefix, list, v) => (list.includes(v) ? ` ${prefix}-${v}` : "");
const svg = (d, cls = "", n = 14) => `<svg class="ic ${cls}" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const I = {
  ok: svg('<path d="M20 6 9 17l-5-5"/>', "ok"), fail: svg('<path d="M18 6 6 18M6 6l12 12"/>', "fail"), spin: svg('<path d="M21 12a9 9 0 1 1-6.219-8.56"/>', "spin dimc"),
  term: svg('<path d="m4 17 6-6-6-6M12 19h8"/>', "", 18), up: svg('<path d="m5 12 7-7 7 7M12 19V5"/>', "", 20), x: svg('<path d="M18 6 6 18M6 6l12 12"/>', "", 12),
  image: svg('<rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>', "", 16),
  stop: svg('<rect x="4" y="4" width="16" height="16" rx="2" fill="currentColor"/>', "", 10), err: svg('<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>', "fail", 16),
};

export const chatState = (relay = {}) => ({ agent: relay.kind, term: relay.term === true, n: 0, msg: null, thought: null, user: null, tools: new Map(), group: null, pending: new Set(), active: null, live: "", liveTarget: "", gn: 0, offers: new Map(), reqs: new Map(), queued: new Map(), model: relay.model, pct: null, last: null });

// An event comes from an agent: any JSON value can be in any field. str and obj take only the type drawing needs; qn only a count.
const str = (v) => (typeof v === "string" ? v : "");
const obj = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
export const queueToken = (value) => typeof value === "string" && /^\d+-\d+$/.test(value);
const qn = (v) => (queueToken(v) || (Number.isSafeInteger(v) && v >= 0) ? v : null);
const HOW = ["allowed", "denied", "elsewhere"];
// chat: the relay the page was drawn for. The server only compares it with its own find (#603).
const fields = (place, more = {}) => ({ repo: place.repo, track: place.track, tab: "chat", chat: place.chat, ...more });
const piece = (id, html) => ({ id, html });
const base = (f) => f.slice(f.lastIndexOf("/") + 1);
// A person's message: its text too, and the base names of its pictures (Home's upload ids), so the app can match it to what it sent.
const mine = (id, html, said, images = []) => ({ id, html, said, ...(images.length ? { pics: images.map(base) } : {}) });
const row = (id, html, cls = "") => piece(id, `<div class="row2${cls}" id="${id}">${html}</div>`);

// Pictures. Nothing here looks at a path: GET /chat/image decides what it serves, and a refused one shows its alt text.
const YOURS = "Your picture", AGENTS = "Picture from the agent";
const files = (v) => (Array.isArray(v) ? v.filter((f) => f && typeof f === "string").slice(0, 4) : []); // 4: the engine's MAX_COUNT
const urlOf = (place) => (f) => "/chat/image?" + new URLSearchParams({ repo: place.repo, path: place.track, chat: place.chat, f });
const pics = (place, list, alt) => (list.length ? `<span class="pics">${list.map((f) => pic(urlOf(place)(f), alt)).join("")}</span>` : "");
const notKept = (s) => row("n-" + ++s.n, "Picture (not kept)");
const lost = (block) => block.type === "image" && (block.dropped === true || !str(block.path));
// The lines with which the engine names a person's pictures to the agent (`named` in engine/muster/pictures.py, `start_turn` in relay.py).
const NAMED_END = /(?:^|\s)Picture: (\/\S+)(?: \(the file is gone\))?\s*$/;
// The text of a terminal chat's person message without the run of Picture lines at its end, and the paths of that run. A line in the middle is what the person typed.
function unnamed(text) {
  const paths = [];
  for (let m; (m = NAMED_END.exec(text)); text = text.slice(0, m.index)) paths.unshift(m[1]);
  return { text: paths.length ? text.trim() : text, paths };
}

const modelName = (v) => str(v).replace(/^claude-(opus|sonnet|haiku|fable)-(\d+)-(\d+)$/i, (_, family, major, minor) => family[0].toUpperCase() + family.slice(1) + " " + major + "." + minor);
const metaPiece = (s) => piece("meta", `<span class="mono" id="meta">${esc([str(s.agent), modelName(s.model), s.term ? "terminal" : "", s.pct == null ? "" : s.pct + "% of context"].filter(Boolean).join(" · "))}</span>`);

const NO_REPLY = "A message cannot be sent to this agent now.";
// A terminal chat: Send and Stop are always drawn; termControls says which is off and why. data-send-off carries Send's reason to app/chat.js.
const termView = (state, place) => {
  const c = termControls(state, { interrupt: place.interrupt !== false });
  if (c.send === null && place.reply === false && state !== "blocked" && state !== "gone") c.send = place.noReply || NO_REPLY;
  return c;
};
const termStatus = (state, place) => {
  const c = termView(state, place);
  const label = state === "blocked" ? '<span class="rp mono waiting">waiting for your answer</span>' : state === "gone" ? "<span class=\"rp mono\">The agent's session has ended</span>" : "";
  return `<div class="stop" id="status" data-send-off="${esc(c.send ?? "")}" data-stop-off="${esc(c.stop ?? "")}"${state === "working" ? " data-working" : ""}>${label}${c.stop && state === "working" ? `<span class="mono">${esc(c.stop)}</span>` : ""}</div>`;
};

const statusHtml = (state, why, place) => {
  if (place.term) return termStatus(state, place);
  const f = fields(place);
  if (state === "working") return '<div id="status" data-working></div>';
  // "ended" is the relay's word (relay.py) for a normal end: idle, or `forge restart`. The next message opens the same chat, so there is nothing to say.
  if (state === "gone" && place.assistant) return why && why !== "ended" ? `<div class="errb" id="status">${I.err}<div><b>The assistant paused</b><small>${esc(why)}</small></div></div>` : '<div id="status"></div>';
  if (state === "gone") return `<div class="errb" id="status">${I.err}<div><b>The agent has ended</b><small>${esc(why ?? "")}</small></div><span class="grow"></span>${post("/chat/restart", f, "Restart", "pill sm")}</div>`;
  if (state === "blocked" || state === "starting") return `<div class="stop" id="status"><span class="rp mono${state === "blocked" ? " waiting" : ""}">${state === "blocked" ? "waiting for you" : "starting"}</span></div>`;
  return '<div id="status"></div>';
};

const RISKY = /^(rm |git push|git reset)/;
const card = (r, foot) => `<div class="paper appr${r.risky ? " risky" : ""}" id="${r.id}"><div class="hd"><span class="chipi${r.risky ? " d" : ""}">${I.term}</span><div><b>${r.worker ? (r.target ? "Send to the worker on " + esc(r.target) + "?" : "Send to this run’s worker?") : r.risky ? "Run a command that can delete or overwrite work" : "Run a tool"}</b><small>needs your approval</small></div></div><div class="field ${r.worker ? "worker-message" : "cmd"}">${esc(r.title)}</div><div class="foot">${foot}</div></div>`;
const ALWAYS = ["allow_always", "reject_always"];
// A plain permission has one allow_once option and at most one reject_once (its *_always options are never drawn); anything else, or an event with no options, is a question only when options say so.
const plain = (opts) => opts === null || !opts.some((o) => !ALWAYS.includes(o.kind)) || (opts.filter((o) => o.kind === "allow_once").length === 1 && opts.filter((o) => o.kind === "reject_once").length <= 1);
const asked = (r, foot, choices = "") => `<div class="paper opts" id="${r.id}"><div class="q">${esc(r.title)}<small>${foot}</small></div>${choices}</div>`;
const receipt = (r, how) => r.changes ? `<div class="paper issues" id="${r.id}">${how === "allowed" ? "GitHub changes approved" : "GitHub changes cancelled"}</div>` : r.question ? asked(r, how === "elsewhere" ? "Answered elsewhere" : how === "ended" ? "Ended" : "Answered") : receiptCard(r, how);
const receiptCard = (r, how) => card(r, `<span class="rcpt">${how === "allowed" ? I.ok : I.fail}${how === "allowed" ? "Allowed" : how === "denied" ? "Denied" : how === "elsewhere" ? "Answered elsewhere" : "Ended"}</span>`);
// A start that Forge Assistant proposed. Only an approval with a live token can use the preview. The relay returns the stored proposal for comparison.
const OFFER_END = new Map([["taken", "Starting…"], ["started", "Started"], ["lost", "Not confirmed. Check Home."], ["declined", "Not started"], ["replaced", "Replaced by a newer one"]]);
const offerCard = (o, foot) => `<div class="paper offer" id="${o.id}"><b>Start this work?</b><dl><dt>Repo</dt><dd>${esc(o.repo)}</dd><dt>Type</dt><dd>${esc(o.way ?? "Full access")}${o.way ? "" : "<small>The repository’s own choice could not be read.</small>"}</dd><dt>Brief</dt><dd>${esc(o.brief)}</dd></dl>${foot.includes("<form") ? (/^draft [^\s]+$/.test(o.brief) ? "<small>Draft starts cannot take files.</small>" : '<div class="share-files"></div>') : ""}<div class="foot">${foot}</div></div>`;
const issueTarget = (repo, number, kind = "issues") => /^[\w.-]+\/[\w.-]+$/.test(repo) && Number.isSafeInteger(number) && number > 0
  ? `<a href="https://github.com/${esc(repo)}/${kind}/${number}" target="_blank" rel="noreferrer">${esc(repo)} #${number}</a>` : esc(repo);
const promptButton = (title, prompt) => `<button type="button" class="pill" data-prompt="${esc(prompt)}">${esc(title)}</button>`;
const issueFields = { title: "Title", body: "Body", add_labels: "Add labels", remove_labels: "Remove labels", add_assignees: "Assign", remove_assignees: "Unassign", duplicate: "Duplicate of" };
const actions = { create: "Create issue", edit: "Edit issue", comment: "Post comment", close: "Close issue", reopen: "Reopen issue" };
const issueRow = (row, index, place) => {
  const { repo, number, action } = row;
  const related = Array.isArray(row.related) ? row.related.map(obj).map((m) => {
    const href = m.kind === "run" && place.runHref?.(repo, str(m.card));
    const run = `Run ${esc(str(m.card))}`;
    const ref = href ? `<a href="${esc(href)}">${run}</a>` : m.kind === "run" ? run : issueTarget(repo, m.number, m.kind === "pr" ? "pull" : "issues");
    const target = `${repo} #${m.number}`;
    const buttons = m.kind === "issue" && Number.isSafeInteger(m.number) ? promptButton("Draft update for #" + m.number, "Update " + target + " ") +
      (m.state === "OPEN" ? promptButton("Draft start for #" + m.number, "Propose starting work on " + target) : "") : "";
    return `<p>${ref} · ${esc(str(m.state))} · ${esc(str(m.title))}</p>${buttons}`;
  }).join("") : "";
  const gaps = Array.isArray(row.gaps) ? row.gaps.map((gap) => `<small>${esc(str(gap))}</small>`).join("") : "";
  const fields = Object.entries(issueFields).map(([k, title]) => {
    const value = row[k];
    return value === undefined ? "" : `<small>${k === "body" && action === "comment" ? "Comment" : title}</small><pre>${esc(Array.isArray(value) ? value.map(str).join(", ") : String(value))}</pre>`;
  }).join("");
  const images = ["create", "comment", "edit"].includes(action) ? '<div class="share-files"></div>' : "";
  return `<div class="change">${action === "create" ? "<b>Related work</b>" + (related || "<small>No matches found.</small>") + gaps : ""}
    <label><input type="checkbox" name="change" value="${index}" checked> ${actions[action]} · ${issueTarget(repo, number)} ${esc(str(row.titleBefore))}</label>
    ${fields}${row.warning ? `<b>${esc(str(row.warning))}</b>` : ""}${images}</div>`;
};
const issueCard = (r, place, buttons) => `<div class="paper issues" id="${r.id}"><b>Review GitHub changes</b>${r.changes.map((row, i) => issueRow(row, i, place)).join("")}<div class="foot">${buttons}</div></div>`;
const issueResults = (s, results) => {
  const rows = results.map(obj);
  const list = rows.map(({ repo, number, text, ok, action }) => {
    const again = !ok && number ? promptButton("Review again", `Review ${str(repo)} #${number} again before proposing any changes.`) : "";
    return `<p>${issueTarget(str(repo), number)} · ${esc(str(action))} · ${esc(str(text))} ${again}</p>`;
  }).join("");
  const id = "r-" + ++s.n;
  return piece(id, `<div class="paper issues" id="${id}"><b>${rows.filter((r) => r.ok).length} of ${rows.length} applied</b>${list}</div>`);
};
const ended = (s, token, how) => { const r = s.reqs.get(token); s.reqs.delete(token); return r && piece(r.id, receipt(r, HOW.includes(how) ? how : "ended")); };

const done = (t) => t.status === "completed" || t.status === "failed";
const verbs = new Map(Object.entries({
  read: ["Read","Reading"], write: ["Wrote","Writing"], edit: ["Edited","Editing"], search: ["Searched","Searching"],
  execute: ["Ran","Running"], code: ["Ran","Running"], poll: ["Checked for an update","Checking for an update"],
  wait: ["Waited for","Waiting for"], delegate: ["Delegated","Delegating"], steer: ["Sent guidance to","Sending guidance to"],
  resume: ["Resumed","Resuming"], reply: ["Replied to","Replying to"], fetch: ["Fetched","Fetching"], check: ["Checked","Checking"],
}));
const operation = t => verbs.has(t.operation) ? t.operation : t.kind;
const helper = t => t.title.includes(" › ") ? t.title.slice(0, t.title.lastIndexOf(" › ") + 3) : "";
function label(t) {
  const op = operation(t), pair = verbs.get(op), prefix = helper(t);
  const title = t.title.slice(prefix.length).trim().split("\n")[0];
  if (t.ended && !done(t)) return [prefix, "Unfinished", t.detail || title || t.action || "tool"];
  if (!pair) return [prefix + (title || t.action || "tool"), "", t.detail && !title.includes(t.detail) ? t.detail : ""];
  let target = t.detail || (title === t.action || title.toLowerCase() === op ? "" : title);
  if (t.action && target.startsWith(t.action + " ")) target = target.slice(t.action.length + 1);
  if (["read", "write", "edit"].includes(op)) target = base(target) || "file";
  if (!target) target = ({ execute:"command", code:"code", wait:"helper", steer:"helper", reply:"helper", delegate:"work" })[op] || "";
  return [prefix, pair[done(t) ? 0 : 1], target];
}
const group = s => s.group ??= { id: "g-" + ++s.gn, items: [] };
const liveHtml = (text, target = "") => `<div id="live" role="status"${target ? ` data-target="${target}"` : ""}${text ? "" : " hidden"}><span class="bars" aria-hidden="true">${"<i></i>".repeat(7)}</span>${esc(text)}</div>`;
const count = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");

function actionRow(run, place) {
  const t = run[0], key = t.key;
  if (t.text !== undefined) {
    const heading = t.text.trim().split("\n")[0].replace(/^#+\s*/, "").replaceAll("**","").slice(0, 86);
    return `<details data-key="${key}"><summary><span class="why">Reasoning</span><span class="preview">${esc(heading || "Reasoning")}</span></summary><div class="thought">${markdown(t.text)}</div></details>`;
  }
  const [lead, verb, target] = label(t), failed = run.some(x => x.status === "failed");
  const info = run.map(x => {
    const original = x.title || x.action || "";
    const full = [original, x.detail && !original.includes(x.detail) ? x.detail : ""].filter(Boolean).join(" · ");
    return `<div class="info"><code>${esc(full)}</code> · ${esc(x.status)}</div>${pics(place, x.pictures, AGENTS)}`;
  }).join("");
  return `<details data-key="${key}" class="trow${failed ? " bad" : ""}"><summary>${lead ? `<span class="tool-lead">${esc(lead)}</span>` : ""}${esc(verb)}${target ? ` <span class="target">${esc(target)}</span>` : ""}${run.length > 1 ? " ×" + run.length : ""}${failed ? " · Failed" : ""}</summary><div>${info}</div></details>`;
}

function groupHtml(g, active, place) {
  let n = 0, reads = 0, ran = 0, failures = 0, previous;
  const runs = [];
  for (const t of g.items) {
    if (t === active) { previous = null; continue; }
    const op = operation(t);
    if (t.text === undefined) {
      n++;
      if (t.status === "failed") failures++;
      if (t.status === "completed" && op === "read") reads++;
      if (t.status === "completed" && (op === "execute" || op === "code")) ran++;
    }
    if (op === "poll" && t.job && previous?.job === t.job && operation(previous) === op && helper(previous) === helper(t)) runs.at(-1).push(t);
    else runs.push([t]);
    previous = t;
  }
  const more = n - reads - ran;
  const head = [reads && "Read " + count(reads,"file"), ran && "Ran " + count(ran,"command"), more && (reads + ran ? more + " more" : count(n,"action"))].filter(Boolean).join(" · ") || "Reasoning";
  const rows = runs.map(run => run.length > 1 ? actionRow(run, place) : run[0].html ??= actionRow(run, place)).join("");
  const multi = runs.length > 1;
  return `<div class="tools" id="${g.id}"${rows ? "" : " hidden"}>${multi ? `<details><summary>${head}${failures ? ` <span class="bad"> · ${failures} failed</span>` : ""}</summary><div class="items">${rows}</div></details>` : rows}</div>`;
}

// Text that builds up across chunks (a message) is one piece until something else is drawn.
const grow = (s, key, text, make) => {
  if (!s[key]) s[key] = { id: "m-" + ++s.n, text: "" };
  s[key].text += text;
  return make(s[key]);
};

export function pieces(s, event, place) {
  const ev = obj(event), u = obj(ev.update), kind = str(u.sessionUpdate);
  const turn = ev.kind === "turn" || (ev.kind === "said" && ev.queued !== true) || ev.kind === "sent" || (kind === "user_message_chunk" && !s.user);
  const stopped = ev.kind === "state" && ["idle","gone"].includes(ev.state);
  const changed = new Set();
  if (turn || stopped) {
    for (const t of s.pending) {
      t.ended = true;
      t.html = null;
      changed.add(t.group);
    }
    s.pending.clear();
  }
  if (ev.kind === "turn") s.last = null;
  const activity = kind === "tool_call" || kind === "tool_call_update" || kind === "agent_thought_chunk";
  const prior = activity && s.tools.get(u.toolCallId);
  const hidden = (prior && (!ev.dropped || prior.lost)) || ["usage_update", "session_info_update", "available_commands_update","current_mode_update"].includes(kind) ||
    (ev.kind === "state" && !(place.term && ev.state === "blocked")) || ev.kind === "request-ended" || ev.kind === "offer-ended" || (ev.kind === "offer" && s.offers.has(ev.offer)) || ev.kind === "unqueued" || ev.queued === true;
  if (!hidden || stopped) {
    if (kind !== "agent_message_chunk") s.msg = null;
    if (kind !== "agent_thought_chunk") s.thought = null;
    if (kind !== "user_message_chunk") s.user = null;
    if (!activity || obj(u.content).type === "image") s.group = null;
  }
  const out = eventPieces(s, ev, u, kind, place);
  const active = s.last === "working" ? [...s.pending].at(-1) : null;
  const [lead, verb, target] = active ? label(active) : [];
  const live = active ? [lead + verb, target].filter(Boolean).join(" ") : s.last === "working" ? "Working" : "";
  if (s.dirty) changed.add(s.dirty);
  if (active !== s.active) {
    if (s.active) changed.add(s.active.group);
    if (active) changed.add(active.group);
  }
  s.active = active;
  s.dirty = null;
  for (const g of changed) out.unshift(piece(g.id, groupHtml(g, active, place)));
  const detail = active?.detail ?? "", op = active?.operation;
  const destination = ["edit", "write"].includes(op) ? /(?:^|\/)docs\/(decisions|plans)\//.exec(detail)?.[1] : op === "execute" && /^\s*gh\s+pr\s+(?:create|edit|ready|merge|close|reopen)\b/.test(detail) ? "pr" : "";
  const marked = destination === "decisions" ? "design" : destination === "plans" ? "plan" : destination || "";
  if (live !== s.live || marked !== s.liveTarget) out.push(piece("live", liveHtml(live, marked)));
  s.live = live; s.liveTarget = marked;
  return out;
}

function eventPieces(s, ev, u, kind, place) {
  const q = qn(ev.q);
  switch (ev.kind) {
    case "update": return update(s, u, kind, place, files(ev.pictures), ev.dropped === true);
    case "issue-results": return place.assistant && Array.isArray(ev.results) ? [issueResults(s, ev.results)] : [];
    case "request": {
      const tool = obj(ev.tool), token = str(ev.request), title = str(tool.title);
      const opts = Array.isArray(ev.options) ? ev.options.map((o) => ({ name: str(obj(o).name), kind: str(obj(o).kind) })) : null;
      if (tool.kind === "issues") {
        if (!place.assistant || !queueToken(token) || !Array.isArray(ev.changes) || !ev.changes.length ||
            ev.changes.some((row) => !Object.hasOwn(actions, obj(row).action) || !str(row.repo))) return [];
        const r = { id: "r-" + ++s.n, changes: ev.changes };
        s.reqs.set(token, r);
        const f = fields(place, { request: token });
        const label = r.changes.length === 1 ? actions[r.changes[0].action] : `Apply ${r.changes.length} changes`;
        return [piece(r.id, issueCard(r, place, post("/chat/answer", { ...f, answer: "deny" }, "Cancel", "pill") +
          post("/chat/answer", { ...f, answer: "allow" }, label, "primary")))];
      }
      const worker = place.assistant && tool.kind === "worker_message";
      const r = { id: "r-" + ++s.n, title, worker, target: worker && str(ev.card) && str(ev.repo) ? str(ev.repo) + " · " + str(ev.card) : "", risky: !worker && (tool.kind === "delete" || RISKY.test(title)), question: !plain(opts) };
      s.reqs.set(token, r);
      const f = fields(place, { request: token });
      if (r.question) {
        const choices = opts.map((o, i) => (ALWAYS.includes(o.kind) ? "" : post("/chat/answer", { ...f, answer: "choice", choice: i }, o.name, "opt2"))).join("");
        return [piece(r.id, asked(r, "needs your answer", choices))];
      }
      return [piece(r.id, card(r, post("/chat/answer", { ...f, answer: "deny" }, worker ? "Cancel" : "Deny", "pill") + (opts === null || opts.some((o) => o.kind === "allow_once") ? post("/chat/answer", { ...f, answer: "allow" }, worker ? "Send" : "Allow once", "pill " + (r.risky ? "red" : "ink")) : "")))];
    }
    case "request-ended": return [ended(s, str(ev.request), ev.how)].filter(Boolean);
    case "offer": {
      const token = str(ev.offer), repo = str(ev.repo), brief = str(ev.brief), was = s.offers.get(token);
      if (!place.assistant || !queueToken(token)) return [];
      const o = { id: was?.id ?? "r-" + ++s.n, repo, brief, way: was ? was.way : (["Full access", "Sandboxed"].includes(ev.access) ? ev.access : place.wayOf?.(repo) ?? null) };
      s.offers.set(token, o);
      return [piece(o.id, offerCard(o, post("/chat/decline", fields(place, { offer: token }), "Not now", "pill") + post("/chat/send", fields(place, { offer: token, text: `Start ${o.way ?? "Full access"} in ${repo}: ${brief}` }), "Start", "primary")))];
    }
    case "offer-ended": {
      const o = s.offers.get(str(ev.offer));
      const link = ev.how === "started" && typeof ev.link === "string" && /^\/(?:track)?\?[A-Za-z0-9\-_.!~*'()%&=]*$/.test(ev.link) ? ev.link : null; // only what Home itself sends, a track or the list: the event is data, and //, /\ or a tab after the slash would leave this origin
      return o ? [piece(o.id, offerCard(o, `<span class="rcpt">${OFFER_END.get(ev.how) ?? "Ended"}</span>${link ? `<a href="${esc(link)}">${link.startsWith("/track?") ? "View run" : "View in Home"}</a>` : ""}`))] : [];
    }
    case "said": {
      if (q === null) return [];
      const own = Array.isArray(ev.images), { text, paths } = place.term && !own ? unnamed(str(ev.text)) : { text: str(ev.text), paths: [] };
      const images = own ? files(ev.images) : paths, n = images.length;
      if (ev.queued !== true) return [mine("u-" + q, bubble("u-" + q, text, pics(place, images, YOURS)), text, images)];
      s.queued.set(q, { text, images });
      const force = !place.term && !place.assistant && queueToken(q) ? post("/chat/force", fields(place, { q }), "Force send", "pill sm").replace("<button", "<button disabled") : "";
      const remove = queueToken(q) ? post("/chat/unqueue", fields(place, { q }), "Remove", "gh", I.x) : "";
      return [mine("q-" + q, `<div class="qit" id="q-${q}"><span class="mono">${String(q).split("-").at(-1)}</span><span class="t1">${esc(text)}</span>${n ? `<span class="mono">+${n} picture${n === 1 ? "" : "s"}</span>` : ""}${force}${remove}</div>`, text, images)];
    }
    case "sent": {
      if (q === null) return [];
      const was = s.queued.get(q);
      s.queued.delete(q);
      return [piece("q-" + q, ""), ...(was ? [mine("u-" + q, bubble("u-" + q, was.text, pics(place, was.images, YOURS)), was.text, was.images)] : [])];
    }
    case "unqueued": if (q === null) return []; s.queued.delete(q); return [piece("q-" + q, "")];
    case "state": {
      const out = [piece("status", statusHtml(ev.state, str(ev.why), place))];
      if (place.term && ev.state === "blocked" && s.last !== "blocked") out.push(row("n-" + ++s.n, "The agent waits for your answer."));
      s.last = ev.state;
      if (ev.state === "gone") for (const t of [...s.reqs.keys()]) out.push(ended(s, t, "ended"));
      return out;
    }
    case "turn": return ev.stop === "cancelled" ? [row("n-" + ++s.n, I.stop + "Stopped")] : [];
    case "notice": return [row("n-" + ++s.n, esc(str(ev.text)))];
    default: return [];
  }
}

const bubble = (id, text, pictures) => `<div class="user" id="${id}">${text || !pictures ? `<div>${esc(text)}</div>` : ""}${pictures}</div>`;

function update(s, u, kind, place, pictures, dropped) { // dropped: the engine cut a tool's content that held a picture it did not keep
  const block = obj(u.content);
  if (block.type === "image" && kind.endsWith("_chunk")) {
    if (kind !== "user_message_chunk") s.msg = s.thought = null; // the words after the picture come after it; a person's message stays one bubble
    if (lost(block)) return [notKept(s)];
    const id = "m-" + ++s.n;
    return [piece(id, `<div id="${id}">${pics(place, [block.path], AGENTS)}</div>`)];
  }
  switch (kind) {
    case "agent_message_chunk": return [grow(s, "msg", str(block.text), (m) => piece(m.id, `<div class="asst" id="${m.id}">${chatMarkdown(m.text, urlOf(place), { ...place, mockupHref: (id) => `/track?repo=${encodeURIComponent(place.repo)}&path=${encodeURIComponent(place.track)}&tab=design#m-${id}` })}</div>`))];
    case "user_message_chunk": return [grow(s, "user", str(block.text), (m) => {
      const { text, paths } = unnamed(m.text);
      return mine(m.id, bubble(m.id, text, pics(place, paths, YOURS)), text, paths);
    })];
    case "agent_thought_chunk": {
      if (!str(block.text)) return [];
      const g = group(s);
      if (!s.thought) g.items.push(s.thought = { key: g.items.length + 1, text: "" });
      s.thought.text += block.text;
      s.thought.html = null;
      s.dirty = g;
      return [];
    }
    case "plan": {
      const es = (Array.isArray(u.entries) ? u.entries : []).filter((e) => e && typeof e === "object" && !Array.isArray(e)), done = es.filter((e) => e.status === "completed").length;
      return [piece("plan", `<div class="plan" id="plan"><div class="hd"><span>Plan</span><span class="mono">${done} of ${es.length}</span></div><progress class="bar3" value="${es.length ? Math.round((done / es.length) * 100) : 0}" max="100"></progress><div class="steps">${es.map((e) => `<div class="step${e.status === "in_progress" ? " on" : ""}${pickClass("st", STATUS, e.status)}"><span class="slot">${e.status === "completed" ? I.ok : e.status === "in_progress" ? I.spin : '<i class="dot"></i>'}</span><span>${esc(str(e.content))}<small>${esc(str(e.status))}</small></span></div>`).join("")}</div></div>`)];
    }
    case "tool_call": case "tool_call_update": {
      let t = s.tools.get(u.toolCallId);
      if (!t) {
        const g = group(s);
        t = { group:g, key:g.items.length + 1, title:"", status:"pending", pictures:[] };
        g.items.push(t);
        s.tools.set(u.toolCallId, t);
        if (kind === "tool_call") s.pending.add(t);
        else t.ended = true; // no start in this connection, so never promote it to the tail
        s.dirty = g;
      }
      for (const k of ["title","kind","status","operation","action","detail","job"]) {
        if (!str(u[k]) || t[k] === u[k]) continue;
        t[k] = u[k];
        s.dirty = t.group;
      }
      if (pictures.length) { t.pictures = pictures; s.dirty = t.group; }
      if (done(t)) s.pending.delete(t);
      if (s.dirty) t.html = null;
      if (s.active === t && !done(t)) s.dirty = null; // the tail alone changed
      if (!t.lost && dropped) { t.lost = true; s.group = null; return [notKept(s)]; }
      return [];
    }
    case "usage_update": {
      if (typeof u.used !== "number" || typeof u.size !== "number" || u.size <= 0) return [];
      const pct = (u.used / u.size) * 100;
      s.pct = pct >= 0 && pct <= 100 ? Math.round(pct) : null;
      return [metaPiece(s)];
    }
    case "session_info_update":
      if (!str(u.model).trim()) return [];
      s.model = u.model;
      return [metaPiece(s)];
    case "available_commands_update": case "current_mode_update": return [];
    default: return [row("x-" + ++s.n, `<span class="mono">${esc(kind)}</span>`, " field unk")];
  }
}

const hidden = (place) => Object.entries(fields(place)).map(([k, v]) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`).join("");

export const chatTab = ({ place, relay }) => {
  const term = relay.term === true, tp = { ...place, term, interrupt: relay.interrupt, reply: relay.reply, noReply: relay.noReply };
  const c = term ? termView(relay.state, tp) : null, off = c?.send ?? null;
  const normal = `Message ${place.assistant ? "the assistant" : relay.kind}…${term && c.hint ? " " + c.hint : ""}`, ph = off ?? normal;
  const dis = off === null ? "" : " disabled", working = relay.state === "working";
  const stopOff = working && !c?.stop ? "" : " disabled";
  const meta = `<div class="chatmeta">${metaPiece(chatState(relay)).html}<span class="mono" id="reconnecting" role="status" hidden>Reconnecting…</span></div>`;
  const intro = place.assistant === "general" ? "Ask about projects, start work or contact a worker. Review the proposal before it runs." : place.assistant ? "Ask about this run or ask the assistant to contact the worker." : term ? EMPTY.chatTextTerm : EMPTY.chatText(relay.kind);
  return `<div class="chatbox"><div class="clog" id="log"><div class="invite" id="nomsg"><h3>${esc(EMPTY.chatTitle)}</h3><p>${esc(intro)}</p></div><div id="chat" class="chat" data-chat="${esc(relay.id)}"></div>${liveHtml("")}<div id="decision"></div></div>
<button type="button" id="latest" class="jump" hidden>Jump to latest</button>
<div class="compose"><p class="said bad" id="said" role="status" hidden></p><div id="queued" class="qlist"></div>${statusHtml(relay.state, relay.why, term ? tp : place)}
<form id="interrupt" hidden method="post" action="/chat/stop">${hidden(place)}</form>
${place.assistant === "general" ? meta : ""}
<div class="compose-row"><div id="answer"></div>
<div class="shell"><form method="post" action="/chat/send">${hidden(place)}<div id="thumbs" class="thumbs" role="list" hidden></div><div class="entry" id="entry">
<button type="button" class="attach" aria-label="Add files"${off === null ? "" : " hidden"} popovertarget="images">${svg('<path d="M12 5v14M5 12h14"/>', "", 20)}</button>
<textarea name="text" rows="1" aria-label="Message" data-ph="${esc(normal)}" placeholder="${esc(ph)}"${dis}></textarea>
<button type="button" id="more" aria-label="Chat options" popovertarget="options">${svg('<path d="M5 12h.1M12 12h.1M19 12h.1" stroke-width="3"/>', "", 18)}</button>
<button class="round" title="Send" aria-label="Send" disabled${working ? " hidden" : ""}>${I.up}</button>
<button id="stop" class="round" form="interrupt" aria-label="Stop"${stopOff}${working ? "" : " hidden"}></button>
<button form="openagent" class="toagent" hidden>${OPEN_AGENT}</button></div></form><p class="hints whyoff" hidden></p></div></div>
${place.assistant === "general" ? "" : meta}
<input type="file" hidden multiple aria-label="Add files" id="files">
<div id="images" popover><button type="button" id="choose" autofocus>${I.image} Choose files</button><small>Or paste or drop images, text files or PDFs here</small></div>
<div id="options" popover><button type="button" class="keys" id="keys" data-send-toggle title="Change the key that sends"><span data-k="enter"><kbd>Enter</kbd> sends</span><span data-k="mod" hidden><kbd>⌘</kbd> <kbd>Enter</kbd> sends</span></button><small><kbd>Shift</kbd> <kbd>Enter</kbd> new line</small>
<button id="stopDraft" form="interrupt" hidden>Stop</button>
${term || place.assistant ? "" : post("/chat/end", fields(place), "End session", "pill sm")}</div></div></div>`;
};

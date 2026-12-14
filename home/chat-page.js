// The Chat tab of web Home: each relay event drawn as one piece of HTML { id, html }, and the tab itself.
// A piece's html carries its own id. A new id goes at the end of #chat, except an id that starts with "q-" (a queued message), which goes in #queued; an empty html removes the piece.
// Every value from an event passes through esc; the one text not escaped is markdown()'s output, which lets no HTML through. A class name comes only from the fixed lists below.
import { esc, post } from "./page.js";
import { markdown } from "./markdown.js";

export const CHAT_CSS = ":root{--ok:#10b981;--fail:#dc2626;--failtx:#b91c1c;--oktx:#047857;--warn:#b45309;--live:#3b82f6;--paper:var(--bg)}\n@media(prefers-color-scheme:dark){:root{--ok:#34d399;--fail:#f87171;--failtx:#fca5a5;--oktx:#6ee7b7;--warn:#fbbf24;--live:#60a5fa;--paper:#1e1e21}}\n.chat{--f3:color-mix(in srgb,var(--fg) 3%,transparent);--f6:color-mix(in srgb,var(--fg) 6%,transparent);--f10:color-mix(in srgb,var(--fg) 10%,transparent);--f20:color-mix(in srgb,var(--fg) 20%,transparent);--f70:color-mix(in srgb,var(--fg) 70%,transparent);--f90:color-mix(in srgb,var(--fg) 90%,transparent);--line:color-mix(in srgb,var(--border) 60%,transparent)}\n.chat{display:flex;flex-direction:column;gap:24px;width:100%;max-width:44rem;margin:0 auto;padding:16px 16px 8px;font-size:14px;line-height:1.625}\n.ic{flex:none}.mono{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:-.025em;color:var(--muted);font-variant-numeric:tabular-nums}\n.paper{background:var(--paper);border:1px solid var(--line);border-radius:16px}.field{background:var(--f6);border-radius:12px}\n.ok{color:var(--ok)}.fail{color:var(--fail)}.dimc{color:var(--muted)}.live{color:var(--live)}\n.user{display:grid;grid-template-columns:minmax(72px,1fr) auto;padding:0 8px}.user>div{grid-column:2;padding:8px 16px;border-radius:16px;background:var(--raised);overflow-wrap:anywhere}\n.asst{display:flex;flex-direction:column;gap:14px;padding:0 8px}.asst p{margin:0}.asst code{padding:2px 6px;border-radius:6px;background:var(--f6);font:.85em ui-monospace,SFMono-Regular,Menlo,monospace}\n.caret{display:inline-block;width:2px;height:16px;margin:0 0 -2px 2px;border-radius:9px;background:var(--live);animation:pulse 2s infinite}@keyframes pulse{50%{opacity:.5}}\n.reason{display:flex;align-items:center;gap:8px;padding:6px 0;color:var(--muted);font-size:14px}\n.plan{display:flex;flex-direction:column;gap:12px;max-width:24rem}.plan .hd{display:flex;justify-content:space-between;align-items:baseline;font-size:13.5px;font-weight:500}\n.bar3{height:3px;border-radius:9px;background:var(--f6);box-shadow:inset 0 0 0 1px var(--border);overflow:hidden}.bar3 i{display:block;height:100%;background:color-mix(in srgb,var(--fg) 80%,transparent)}\n.steps{display:flex;flex-direction:column;gap:10px}.step{display:flex;gap:10px;align-items:center;font-size:13.5px;color:var(--muted)}.step.on{align-items:flex-start;color:var(--f90)}.step small{display:block;margin-top:2px;font-size:12px;color:var(--muted)}\n.slot{display:flex;align-items:center;justify-content:center;width:16px;height:16px;flex:none}.step.on .slot{height:20px}.dot{width:6px;height:6px;border-radius:9px;background:color-mix(in srgb,var(--fg) 15%,transparent);box-shadow:inset 0 0 0 1px var(--border)}\n.group{overflow:hidden;max-width:34rem}.group .hd{display:flex;align-items:center;gap:10px;padding:10px 14px;font-size:13.5px}.group .hd .t{flex:1}\n.group .rows{border-top:1px solid var(--f6)}.trow{display:flex;align-items:center;gap:10px;padding:8px 14px}.trow .tg{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px;color:color-mix(in srgb,var(--fg) 80%,transparent)}.trow .mono:first-of-type{width:30px}\n.diff{overflow:hidden;max-width:34rem;font:12px ui-monospace,SFMono-Regular,Menlo,monospace}.diff .hd,.term .hd{display:flex;justify-content:space-between;gap:12px;padding:12px 16px 8px;color:var(--f90)}\n.diff .body{overflow-x:auto}.diff .in{width:max-content;min-width:100%}.dl{display:flex;padding:2px 16px;line-height:1.625;white-space:pre;color:var(--muted)}.dl b{width:16px;flex:none;font-weight:400}\n.dl.a{background:color-mix(in srgb,#10b981 10%,transparent);color:var(--oktx)}.dl.r{background:color-mix(in srgb,#ef4444 10%,transparent);color:var(--failtx)}\n.term{overflow:hidden;max-width:34rem;font:12px ui-monospace,SFMono-Regular,Menlo,monospace}.term .hd{padding-bottom:6px}.term .hd span{display:flex;align-items:center;gap:6px}.term .hd .mono{flex:none;white-space:nowrap}.term .hd .mono span{display:inline}\n.term .body{display:flex;flex-direction:column;gap:4px;padding:4px 16px 14px;color:var(--muted);overflow-x:auto;white-space:pre}.term .last{color:var(--f90)}.term .err{color:var(--fail)}\n.blk{display:inline-block;width:6px;height:12px;margin-left:2px;vertical-align:-1px;background:color-mix(in srgb,var(--live) 70%,transparent);animation:pulse 2s infinite}\n.appr{display:flex;flex-direction:column;gap:14px;max-width:26rem;padding:16px;border-radius:20px}.appr .hd{display:flex;align-items:center;gap:12px}\n.chipi{display:flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:12px;background:var(--f6);color:var(--muted);flex:none}.chipi.d{background:color-mix(in srgb,var(--fail) 10%,transparent);color:var(--fail)}\n.appr b{display:block;font-size:13.5px;font-weight:500;line-height:1.4}.appr small{font-size:12px;color:var(--muted)}.cmd{padding:10px 14px;font:12px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--f70);overflow-x:auto;white-space:pre}\n.foot{display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:8px;min-height:32px}.rcpt{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--muted)}\n.chat button.pill,.compose button.pill{height:32px;padding:0 14px;border-radius:999px;font:500 12px system-ui,-apple-system,sans-serif;color:var(--muted)}.chat button.pill:hover{background:var(--f6)}\n.chat button.ink{background:var(--fg);color:var(--bg)}.chat button.ink:hover{background:var(--fg);opacity:.9}.chat button.red{background:var(--fail);color:var(--bg)}.chat button.sm{height:28px;padding:0 10px}\n.opts{display:flex;flex-direction:column;gap:4px;max-width:26rem;padding:8px}.opts .q{padding:4px 8px 6px;font-size:13.5px;font-weight:500;line-height:20px}.opts .q small{display:block;font-weight:400;font-size:12px;color:var(--muted)}\n.opt2{display:flex;flex-direction:column;padding:8px;border-radius:12px;font-size:13.5px;line-height:20px;color:var(--f90)}.opt2:hover,.opt2.sel{background:var(--f6)}.opt2 small{font-size:12px;line-height:16px;color:var(--muted)}\n.stop{display:flex;align-items:center;gap:8px}.rp{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;background:var(--f6)}\n.errb{display:flex;align-items:flex-start;gap:10px;max-width:30rem;padding:12px 16px;border-radius:16px;background:color-mix(in srgb,#ef4444 8%,transparent);font-size:14px}.errb b{display:block;font-weight:500;color:var(--fail)}.errb small{display:block;margin-top:2px;font-size:13px;line-height:1.375;color:color-mix(in srgb,var(--fail) 70%,transparent)}\n.quota{display:flex;flex-direction:column;gap:10px;max-width:26rem;padding:14px}.quota .r{display:flex;justify-content:space-between;align-items:baseline;gap:8px}.quota b{font-size:13.5px;font-weight:500;color:var(--warn)}.bar4{height:4px;border-radius:9px;background:var(--f6);box-shadow:inset 0 0 0 1px var(--border);overflow:hidden}.bar4 i{display:block;height:100%;background:#f59e0b}\n.conn{display:flex;align-items:center;gap:10px;max-width:26rem;padding:10px 14px;font-size:13px}.conn .t{flex:1}\n.subag{display:flex;flex-direction:column;gap:8px;max-width:20rem;padding:10px 14px}.subag .r{display:flex;align-items:center;gap:8px;font-size:13.5px}.subag .r span:nth-child(2){flex:1}.subag .bar3 i{background:color-mix(in srgb,var(--fg) 60%,transparent)}\n.unk{display:flex;align-items:center;gap:10px;max-width:26rem;padding:8px 14px;border-radius:12px}\n.jump{position:sticky;bottom:150px;align-self:center;display:inline-flex;align-items:center;gap:6px;margin:-12px 0;padding:6px 14px;border-radius:999px;font-size:12px;box-shadow:0 4px 14px #0002;z-index:1}\n.compose{position:sticky;bottom:0;display:flex;flex-direction:column;gap:8px;width:100%;max-width:44rem;margin:0 auto;padding:8px 16px 16px;background:var(--bg);border-radius:16px 16px 0 0}\n.qrun{display:flex;align-items:center;gap:10px;padding:10px 12px;font-size:13.5px}.ping{width:8px;height:8px;border-radius:9px;background:var(--live);box-shadow:0 0 0 3px color-mix(in srgb,var(--live) 25%,transparent);flex:none}\n.qhd{display:flex;justify-content:space-between;padding:0 4px}.qit{display:flex;align-items:center;gap:10px;padding:8px 8px 8px 12px;border-radius:16px;background:var(--f6);font-size:13.5px;color:color-mix(in srgb,var(--fg) 60%,transparent)}\n.t1{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.gh{display:flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:99px;color:var(--muted)}\n.shell{display:flex;flex-direction:column;gap:8px;padding:8px;border:1px solid var(--f10);border-radius:16px;background:color-mix(in srgb,var(--raised) 30%,transparent)}\n.shell textarea{min-height:40px;padding:4px 10px;border:0;background:transparent;font-size:16px;line-height:24px;resize:none;outline:0}.shell .acts{display:flex;justify-content:space-between;align-items:center;padding:0}\n.compose button.round{width:28px;height:28px;padding:0;border-radius:99px;background:var(--fg);color:var(--bg)}\n.cap2{margin:6px 0 -14px;font:600 10.5px system-ui;letter-spacing:.04em;text-transform:uppercase;color:var(--dim)}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:26px 28px;max-width:60rem;margin:0 auto;padding:16px;align-items:start}.grid2>div{display:flex;flex-direction:column;gap:22px;min-width:0}\n@media(max-width:520px){.chat{padding:12px 4px 8px}.compose{padding:8px 4px 12px}.grid2{grid-template-columns:1fr}}.shell form{display:flex;flex-direction:column;gap:8px;width:100%}.shell form:not(.x){align-items:stretch}.stat{display:contents}.stat.none{display:none}.compose>.stop,.compose>.errb{margin:0 4px}.endrow{display:flex;justify-content:flex-end;padding:0 4px}.qlist{display:flex;flex-direction:column;gap:8px}.chat .user>div{white-space:pre-wrap}.chat details.reason summary{cursor:pointer;list-style:none}.chat .reason div{padding:4px 0 4px 22px;white-space:pre-wrap;font-size:13px}.chat .step.st-completed{color:var(--f90)}.chat .group.st-failed .hd{color:var(--fail)}.shell form{display:flex;flex-direction:column;gap:8px;width:100%}.qlist{display:flex;flex-direction:column;gap:8px}.endrow{display:flex;justify-content:flex-end;padding:0 4px}.chat .user>div{white-space:pre-wrap}.chat details.reason summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:8px}.chat .reason div{padding:4px 0 4px 22px;white-space:pre-wrap;font-size:13px}.chat .step.st-completed{color:var(--f90)}.chat .group.st-failed .hd{color:var(--fail)}.chat .row2{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:13px}";

const STATUS = ["pending", "in_progress", "completed", "failed"], KINDS = ["read", "edit", "delete", "move", "search", "execute", "think", "fetch", "other"];
const pickClass = (prefix, list, v) => (list.includes(v) ? ` ${prefix}-${v}` : "");
const svg = (d, cls = "", n = 14) => `<svg class="ic ${cls}" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const I = {
  ok: svg('<path d="M20 6 9 17l-5-5"/>', "ok"), fail: svg('<path d="M18 6 6 18M6 6l12 12"/>', "fail"), spin: svg('<path d="M21 12a9 9 0 1 1-6.219-8.56"/>', "spin dimc"),
  term: svg('<path d="m4 17 6-6-6-6M12 19h8"/>', "", 18), up: svg('<path d="m5 12 7-7 7 7M12 19V5"/>', "", 16), x: svg('<path d="M18 6 6 18M6 6l12 12"/>', "", 12),
  stop: svg('<rect x="4" y="4" width="16" height="16" rx="2" fill="currentColor"/>', "", 10), think: svg('<path d="m9 18 6-6-6-6"/>', "dimc", 12), err: svg('<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>', "fail", 16),
};

export const chatState = () => ({ n: 0, msg: null, thought: null, tools: new Map(), reqs: new Map(), queued: new Map(), model: null, pct: null });

const fields = (place, more = {}) => ({ repo: place.repo, track: place.track, tab: "chat", ...more });
const piece = (id, html) => ({ id, html });
const row = (id, html, cls = "") => piece(id, `<div class="row2${cls}" id="${id}">${html}</div>`);

const metaPiece = (s) => piece("meta", `<span class="mono" id="meta">${esc([s.model, s.pct == null ? null : s.pct + "% of context"].filter(Boolean).join(" · "))}</span>`);

const statusHtml = (state, why, place) => {
  const f = fields(place);
  if (state === "working") return `<div class="stop" id="status"><span class="rp mono">${I.stop}working</span><span class="grow"></span>${post("/chat/stop", f, "Stop", "pill sm")}</div>`;
  if (state === "gone") return `<div class="errb" id="status">${I.err}<div><b>The agent has ended</b><small>${esc(why ?? "")}</small></div><span class="grow"></span>${post("/chat/restart", f, "Restart", "pill sm")}</div>`;
  if (state === "blocked" || state === "starting") return `<div class="stop" id="status"><span class="rp mono">${state === "blocked" ? "waiting for you" : "starting"}</span></div>`;
  return '<div id="status"></div>';
};

const RISKY = /^(rm |git push|git reset)/;
const card = (r, foot) => `<div class="paper appr${r.risky ? " risky" : ""}" id="${r.id}"><div class="hd"><span class="chipi${r.risky ? " d" : ""}">${I.term}</span><div><b>${r.risky ? "Run a command that can delete or overwrite work" : "Run a tool"}</b><small>needs your approval</small></div></div><div class="field cmd">${esc(r.title)}</div><div class="foot">${foot}</div></div>`;
const receipt = (r, how) => card(r, `<span class="rcpt">${how === "allowed" ? I.ok : I.fail}${{ allowed: "Allowed", denied: "Denied", elsewhere: "Answered elsewhere" }[how] ?? "Ended"}</span>`);
const ended = (s, token, how) => { const r = s.reqs.get(token); s.reqs.delete(token); return r && piece(r.id, receipt(r, how)); };

const toolHtml = (t) => {
  const st = t.status === "completed" ? I.ok : t.status === "failed" ? I.fail : I.spin;
  return `<div class="paper group${pickClass("st", STATUS, t.status)}${pickClass("k", KINDS, t.kind)}" id="${t.id}"><div class="hd"><span class="t">${esc(t.title)}</span><span class="mono">${esc(t.status ?? "")}</span>${st}</div></div>`;
};

// Text that builds up across chunks (a message, a thought) is one piece until something else is drawn.
const grow = (s, key, text, make) => {
  if (!s[key]) s[key] = { id: "m-" + ++s.n, text: "" };
  s[key].text += text;
  return make(s[key]);
};

export function pieces(s, ev, place) {
  const u = ev.update ?? {}, kind = u.sessionUpdate;
  const quiet = ev.kind === "update" && ["agent_message_chunk", "agent_thought_chunk", "usage_update", "session_info_update", "available_commands_update"].includes(kind);
  if (!quiet) s.msg = s.thought = null;
  switch (ev.kind) {
    case "update": return update(s, u, kind);
    case "request": {
      const r = { id: "r-" + ++s.n, title: String(ev.tool?.title ?? ""), risky: ev.tool?.kind === "delete" || RISKY.test(ev.tool?.title ?? "") };
      s.reqs.set(ev.request, r);
      const f = fields(place, { request: ev.request });
      return [piece(r.id, card(r, post("/chat/answer", { ...f, answer: "deny" }, "Deny", "pill") + post("/chat/answer", { ...f, answer: "allow" }, "Allow once", "pill " + (r.risky ? "red" : "ink"))))];
    }
    case "request-ended": return [ended(s, ev.request, ev.how)].filter(Boolean);
    case "said": {
      if (!ev.queued) return [piece("u-" + ev.q, `<div class="user" id="u-${ev.q}"><div>${esc(ev.text)}</div></div>`)];
      s.queued.set(ev.q, ev.text);
      return [piece("q-" + ev.q, `<div class="qit" id="q-${ev.q}"><span class="mono">${ev.q}</span><span class="t1">${esc(ev.text)}</span>${post("/chat/unqueue", fields(place, { q: ev.q }), "Remove", "gh", I.x)}</div>`)];
    }
    case "sent": {
      const text = s.queued.get(ev.q);
      s.queued.delete(ev.q);
      return [piece("q-" + ev.q, ""), ...(text == null ? [] : [piece("u-" + ev.q, `<div class="user" id="u-${ev.q}"><div>${esc(text)}</div></div>`)])];
    }
    case "unqueued": s.queued.delete(ev.q); return [piece("q-" + ev.q, "")];
    case "state": {
      const out = [piece("status", statusHtml(ev.state, ev.why, place))];
      if (ev.state === "gone") for (const t of [...s.reqs.keys()]) out.push(ended(s, t, "ended"));
      return out;
    }
    case "turn": return ev.stop === "cancelled" ? [row("n-" + ++s.n, I.stop + "Stopped")] : [];
    case "notice": return [row("n-" + ++s.n, esc(ev.text))];
    default: return [];
  }
}

function update(s, u, kind) {
  switch (kind) {
    case "agent_message_chunk": return [grow(s, "msg", u.content?.text ?? "", (m) => piece(m.id, `<div class="asst" id="${m.id}">${markdown(m.text)}</div>`))];
    case "agent_thought_chunk": return [grow(s, "thought", u.content?.text ?? "", (m) => piece(m.id, `<details class="reason" id="${m.id}"><summary>${I.think}<span>Reasoning</span></summary><div>${esc(m.text)}</div></details>`))];
    case "plan": {
      const es = u.entries ?? [], done = es.filter((e) => e.status === "completed").length;
      return [piece("plan", `<div class="plan" id="plan"><div class="hd"><span>Plan</span><span class="mono">${done} of ${es.length}</span></div><div class="bar3"><i style="width:${es.length ? Math.round((done / es.length) * 100) : 0}%"></i></div><div class="steps">${es.map((e) => `<div class="step${e.status === "in_progress" ? " on" : ""}${pickClass("st", STATUS, e.status)}"><span class="slot">${e.status === "completed" ? I.ok : e.status === "in_progress" ? I.spin : '<i class="dot"></i>'}</span><span>${esc(e.content)}<small>${esc(e.status)}</small></span></div>`).join("")}</div></div>`)];
    }
    case "tool_call": case "tool_call_update": {
      let t = s.tools.get(u.toolCallId);
      if (!t) s.tools.set(u.toolCallId, (t = { id: "t-" + ++s.n, title: "", status: "pending" }));
      for (const k of ["title", "kind", "status"]) if (u[k] != null) t[k] = u[k];
      return [piece(t.id, toolHtml(t))];
    }
    case "usage_update":
      if (Number.isFinite(u.used) && u.size > 0) s.pct = Math.round((u.used / u.size) * 100);
      return [metaPiece(s)];
    case "session_info_update":
      if (typeof u.model === "string") s.model = u.model;
      return [metaPiece(s)];
    case "available_commands_update": return [];
    default: return [row("u-" + ++s.n, `<span class="mono">${esc(kind)}</span>`, " field unk")];
  }
}

const hidden = (place) => Object.entries(fields(place)).map(([k, v]) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`).join("");

export const chatTab = ({ place, relay }) => `<div id="chat" class="chat"></div>
<div class="compose"><div id="queued" class="qlist"></div>${statusHtml(relay.state, relay.why, place)}
<div class="shell"><form method="post" action="/chat/send">${hidden(place)}<textarea name="text" rows="2" placeholder="Message ${esc(relay.kind)}…"></textarea><div class="acts"><span class="mono" id="meta">${esc(relay.kind)}</span><button class="round" title="Send">${I.up}</button></div></form></div>
<div class="endrow">${post("/chat/end", fields(place), "End session", "pill sm")}</div></div>
<noscript><p class="note">The chat needs the page's script.</p></noscript><script src="/chat.js" defer></script>`;

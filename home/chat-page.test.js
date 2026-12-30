import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { TERM_OFF } from "./model.js";
import { esc } from "./page.js";
import { chatState, pieces, chatTab, CHAT_CSS } from "./chat-page.js";

const place = { repo: "/r/forge", track: "/w/feat-x", chat: "ab12cd34" };
const EVENTS = readFileSync(new URL("../engine/tests/contract/relay/events.jsonl", import.meta.url), "utf8").trim().split("\n").map((l) => JSON.parse(l));
const upd = (update, n = 1) => ({ n, at: 1, kind: "update", update });
const chunk = (text, kind = "agent_message_chunk") => upd({ sessionUpdate: kind, content: { type: "text", text } });
const feed = (state, evs) => evs.flatMap((e) => pieces(state, e, place));
const last = (ps, id) => ps.filter((p) => p.id === id).at(-1);

test("every event of the fixture draws, and an unknown update is one plain escaped row", () => {
  const s = chatState(), all = feed(s, EVENTS);
  assert.ok(all.length > 10);
  const u = pieces(s, upd({ sessionUpdate: "<i>weird" }), place);
  assert.equal(u.length, 1);
  assert.ok(u[0].html.includes("&lt;i&gt;weird") && !u[0].html.includes("<i>weird"));
});

test("message chunks replace one piece, drawn by markdown, and no script gets through", () => {
  const s = chatState(), a = pieces(s, chunk("hello "), place), b = pieces(s, chunk("**b**"), place);
  assert.equal(a[0].id, b[0].id);
  assert.ok(b[0].html.includes("<strong>b</strong>") && b[0].html.includes("hello"));
  assert.ok(!pieces(s, chunk("<script>alert(1)</script>"), place)[0].html.includes("<script"));
});

test("a message after a tool call is a new piece: message, tool, message", () => {
  const s = chatState();
  const m1 = pieces(s, chunk("one"), place)[0], t = pieces(s, upd({ sessionUpdate: "tool_call", toolCallId: "a", title: "ls", status: "pending" }), place)[0], m2 = pieces(s, chunk("two"), place)[0];
  assert.equal(new Set([m1.id, t.id, m2.id]).size, 3);
  assert.ok(m2.html.includes("two") && !m2.html.includes("one"));
});

test("a thought is a closed details and a plan lists each status", () => {
  const s = chatState(), th = pieces(s, chunk("hmm", "agent_thought_chunk"), place)[0];
  assert.ok(th.html.includes("<details") && !/<details[^>]* open/.test(th.html) && th.html.includes("hmm"));
  const p = pieces(s, upd({ sessionUpdate: "plan", entries: [{ content: "Make it", priority: "high", status: "in_progress" }, { content: "List it", priority: "low", status: "pending" }] }), place)[0].html;
  for (const x of ["Make it", "in_progress", "List it", "pending"]) assert.ok(p.includes(x), x);
});

test("a tool call and its update are one piece with a counted group id, and nothing from the event is raw", () => {
  const s = chatState(), id = 'x" onload="y';
  const a = pieces(s, upd({ sessionUpdate: "tool_call", toolCallId: id, title: "touch x", kind: "execute", status: "pending" }), place)[0];
  const b = pieces(s, upd({ sessionUpdate: "tool_call_update", toolCallId: id, status: "<b>" }), place)[0];
  assert.equal(a.id, b.id);
  assert.match(a.id, /^g-\d+$/);
  assert.ok(b.html.includes("touch x") && b.html.includes("&lt;b&gt;") && !b.html.includes("<b>") && !b.html.includes("onload"));
  const c = pieces(s, upd({ sessionUpdate: "tool_call", toolCallId: "z", title: "t", kind: 'x" y', status: "completed" }), place)[0].html;
  assert.ok(!c.includes('x" y') && c.includes("completed"));
});

const tool = (id, title, status = "pending", sessionUpdate = "tool_call") => upd({ sessionUpdate, toolCallId: id, title, status });
test("tool calls in a row are one folded group; a message ends it; an update goes back to its own group", () => {
  const s = chatState();
  const a = pieces(s, tool("a", "ls"), place)[0], b = pieces(s, tool("b", "cat x"), place)[0];
  assert.equal(a.id, "g-1");
  assert.equal(b.id, "g-1");
  assert.match(b.html, /^<div class="tools" id="g-1">/);
  assert.ok(!/<details[^>]* open/.test(b.html));
  assert.match(b.html, /2 actions.*ls.*cat x/);
  const done = (id, title) => pieces(s, tool(id, title, "completed", "tool_call_update"), place)[0];
  done("a", "ls");
  const d2 = done("b", "cat x");
  assert.match(d2.html, /<summary>2 actions<\/summary>/);
  assert.equal((d2.html.match(/class="trow/g) || []).length, 2);
  assert.ok(d2.html.includes("completed"));
  pieces(s, chunk("said"), place);
  assert.equal(pieces(s, tool("c", "rm"), place)[0].id, "g-2");
  assert.equal(pieces(s, tool("a", "ls", "failed", "tool_call_update"), place)[0].id, "g-1");
  assert.ok(!feed(chatState(), [tool("z", "t")]).some((p) => /^t-/.test(p.id)));
});

test("the working tail preserves the helper label and escapes the target", () => {
  const s = chatState();
  feed(s, [{kind:"state", state:"working"}, tool("p", "Review task")]);
  const [group, live] = pieces(s, action("c", "read", { title:"Review › Read", detail:"<x>", status:"pending" }), place);
  assert.match(group.html, /Review task/);
  assert.doesNotMatch(group.html, /&lt;x&gt;/);
  assert.match(live.html, /Review › Reading &lt;x&gt;/);
});

test("a long command is one line when closed and whole when its row is open", () => {
  const title = "python3 - <<'EOF'\nprint(1)\nEOF";
  const h = pieces(chatState(), tool("a", title, "completed"), place)[0].html;
  assert.ok(h.includes('<summary><span class="tool-lead">python3 - &lt;&lt;&#39;EOF&#39;</span></summary>'));
  assert.equal((h.match(/<details/g) || []).length, 1);
  assert.ok(h.includes('<code>python3 - &lt;&lt;&#39;EOF&#39;\nprint(1)\nEOF</code>'));
  assert.ok(!/<details[^>]* open/.test(h));
});

test("a tool with no title yet is the row \"tool\"", () => {
  const h = pieces(chatState(), tool("a", "", "pending"), place)[0].html;
  assert.ok(h.includes('<summary><span class="tool-lead">tool</span></summary>'));
});

test("usage, session info and commands between tool calls do not split a group", () => {
  const s = chatState();
  pieces(s, tool("a", "ls", "completed"), place);
  pieces(s, upd({ sessionUpdate: "usage_update", used: 1, size: 10 }), place);
  pieces(s, upd({ sessionUpdate: "session_info_update", model: "m" }), place);
  pieces(s, upd({ sessionUpdate: "available_commands_update", availableCommands: [] }), place);
  const p = pieces(s, tool("b", "pwd", "completed"), place)[0];
  assert.equal(p.id, "g-1");
  assert.ok(p.html.includes("2 actions"));
});

const forms = (html) => [...html.matchAll(/<form[^>]*>/g)].map((m) => m[0]);
test("a request is a card with an Allow form and a Deny form, and request-ended closes it", () => {
  const s = chatState(), ev = (tool, request = "9-1") => ({ n: 1, at: 1, kind: "request", request, tool });
  const r = pieces(s, ev({ toolCallId: "t", title: "touch x", kind: "execute" }), place)[0];
  assert.match(r.id, /^r-\d+$/);
  assert.deepEqual(forms(r.html), ['<form method="post" action="/chat/answer">', '<form method="post" action="/chat/answer">']);
  for (const x of ['name="repo" value="/r/forge"', 'name="track" value="/w/feat-x"', 'name="tab" value="chat"', 'name="request" value="9-1"', 'name="answer" value="allow"', 'name="answer" value="deny"']) assert.ok(r.html.includes(x), x);
  assert.ok(r.html.includes('name="chat" value="ab12cd34"') && !r.html.includes('name="relay"') && !r.html.includes('name="id"')); // chat: only a check against the server's own find (#603)
  assert.ok(!r.html.includes("chipi d"));
  for (const t of [{ title: "rm x" }, { title: "git push -f" }, { title: "git reset --hard" }, { title: "x", kind: "delete" }]) assert.ok(pieces(s, ev(t, "9-2"), place)[0].html.includes("chipi d"), t.title);
  for (const [how, words] of [["allowed", "Allowed"], ["denied", "Denied"], ["elsewhere", "Answered elsewhere"]]) {
    const r2 = pieces(s, ev({ title: "ls" }, "8-" + how), place)[0];
    const e = pieces(s, { n: 2, at: 1, kind: "request-ended", request: "8-" + how, how }, place)[0];
    assert.equal(e.id, r2.id);
    assert.ok(e.html.includes(words) && !e.html.includes("<form"), how);
  }
});

const QUESTION = [{ name: "red", kind: "allow_once" }, { name: "<b>blue</b>", kind: "allow_once" }, { name: "Always", kind: "allow_always" }, { name: "neither", kind: "reject_once" }];
test("a request with several answers is a question: one form for each option that is not always, and no option id", () => {
  const s = chatState(), ev = (options, request = "9-1") => ({ n: 1, at: 1, kind: "request", request, tool: { title: "red or <i>blue</i>?" }, options });
  const q = pieces(s, ev(QUESTION), place)[0];
  assert.ok(q.html.includes('class="paper opts"') && q.html.includes("red or &lt;i&gt;blue&lt;/i&gt;?") && !q.html.includes("<i>"));
  assert.equal(forms(q.html).length, 3);
  for (const x of ['name="answer" value="choice"', 'name="choice" value="0"', 'name="choice" value="1"', 'name="choice" value="3"', 'name="request" value="9-1"', 'name="repo" value="/r/forge"', 'name="track" value="/w/feat-x"', 'name="tab" value="chat"', "&lt;b&gt;blue&lt;/b&gt;"]) assert.ok(q.html.includes(x), x);
  assert.ok(!q.html.includes('value="2"') && !q.html.includes("Always") && !q.html.includes("<b>blue"));
  const e = pieces(s, { kind: "request-ended", request: "9-1", how: "allowed" }, place)[0];
  assert.equal(e.id, q.id);
  assert.ok(e.html.includes("Answered") && !e.html.includes("elsewhere") && !e.html.includes("<form"));
  pieces(s, ev(QUESTION, "9-2"), place);
  assert.ok(pieces(s, { kind: "request-ended", request: "9-2", how: "elsewhere" }, place)[0].html.includes("Answered elsewhere"));
});

test("a request with no answer the person may pick draws the plain card with Deny only", () => {
  for (const options of [[], [{ name: "Always", kind: "allow_always" }, { name: "Never", kind: "reject_always" }]]) {
    const r = pieces(chatState(), { kind: "request", request: "9-1", tool: { title: "ls" }, options }, place)[0];
    assert.deepEqual(forms(r.html).length, 1);
    assert.ok(r.html.includes('name="answer" value="deny"') && !r.html.includes('value="allow"') && !r.html.includes("opts"), JSON.stringify(options));
  }
});

test("an answer button wraps, has no fixed height, fills the card and keeps the hover highlight", () => {
  const rule = (sel) => CHAT_CSS.split("\n").find((l) => l.startsWith(sel + "{")) ?? "";
  const base = rule(".chat button.opt2");
  assert.ok(base && /white-space:normal/.test(base) && !/nowrap/.test(base) && !/(^|[;{])height:(?!auto)/.test(base) && /width:100%/.test(base) && /text-align:start/.test(base) && /overflow-wrap:anywhere/.test(base) && /align-items:flex-start/.test(base) && /justify-content:flex-start/.test(base));
  assert.ok(/background:var\(--f6\)/.test(rule(".chat button.opt2:hover")));
});

test("a plain permission keeps its card, with or without options; an old event has none", () => {
  const s = chatState(), plain = [{ name: "Allow once", kind: "allow_once" }, { name: "Always", kind: "allow_always" }, { name: "Deny", kind: "reject_once" }];
  for (const options of [plain, undefined, [{ name: "Allow once", kind: "allow_once" }]]) {
    const r = pieces(s, { kind: "request", request: "9-1", tool: { title: "ls" }, options }, place)[0];
    assert.ok(r.html.includes('name="answer" value="allow"') && !r.html.includes("opts"), JSON.stringify(options));
  }
});

test("a replayed message of the person is a bubble of escaped text, grown by chunks and ended by another piece", () => {
  const s = chatState(), a = pieces(s, chunk("hi <b>", "user_message_chunk"), place)[0], b = pieces(s, chunk("**x**", "user_message_chunk"), place)[0];
  assert.equal(a.id, b.id);
  assert.ok(b.html.includes('class="user"') && b.html.includes("hi &lt;b&gt;**x**") && !b.html.includes("<strong>") && !b.html.includes("user_message_chunk"));
  pieces(s, chunk("answer"), place);
  assert.notEqual(pieces(s, chunk("again", "user_message_chunk"), place)[0].id, a.id);
  assert.deepEqual(pieces(s, upd({ sessionUpdate: "current_mode_update", currentModeId: "x" }), place), []);
});

test("said is a user bubble, queued is a form to remove it, sent moves it, unqueued drops it", () => {
  const s = chatState();
  const u = pieces(s, { kind: "said", q: 1, text: "<b>hi</b> **no**", queued: false }, place)[0].html;
  assert.ok(u.includes("&lt;b&gt;hi") && u.includes("**no**") && !u.includes("<strong>"));
  const q = pieces(s, { kind: "said", q: "741-2", text: "later", queued: true }, place)[0];
  assert.ok(q.html.includes('action="/chat/force"') && q.html.includes("Force send") && q.html.includes("<button disabled"));
  assert.ok(!pieces(chatState(), { kind: "said", q: "741-2", text: "later", queued: true }, { ...place, term: true })[0].html.includes("/chat/force"));
  assert.ok(q.html.includes('action="/chat/unqueue"') && q.html.includes('name="q" value="741-2"') && q.html.includes("later"));
  const sent = pieces(s, { kind: "sent", q: "741-2" }, place);
  assert.equal(sent.find((p) => p.id === q.id).html, "");
  assert.ok(sent.some((p) => p.html.includes("later") && !p.html.includes("/chat/unqueue")));
  pieces(s, { kind: "said", q: "741-3", text: "x", queued: true }, place);
  assert.deepEqual(pieces(s, { kind: "unqueued", q: "741-3" }, place).map((p) => p.html), [""]);
  assert.ok(!pieces(s, { kind: "said", q: 2, text: "older relay", queued: true }, place)[0].html.includes("/chat/unqueue"));
});

test("each piece with a person's message carries its text as said, and no other piece does", () => {
  const s = chatState(), text = "<b>hi</b>\nthere", said = (e) => pieces(s, e, place).map((p) => [p.id, p.said]);
  assert.deepEqual(said({ kind: "said", q: 1, text, queued: false }), [["u-1", text]]);
  assert.deepEqual(said({ kind: "said", q: "741-2", text, queued: true }), [["q-741-2", text]]);
  assert.deepEqual(said({ kind: "sent", q: "741-2" }), [["q-741-2", undefined], ["u-741-2", text]]);
  assert.deepEqual([...said(chunk("a ", "user_message_chunk")), ...said(chunk("b", "user_message_chunk"))].map((x) => x[1]), ["a ", "a b"]);
  assert.ok(!Object.hasOwn(pieces(s, chunk("agent"), place)[0], "said"));
});

test("state draws the status piece, and gone ends every open request", () => {
  const s = chatState(), st = (state, why = null) => pieces(s, { kind: "state", state, why }, place);
  const w = st("working")[0];
  assert.equal(w.id, "status");
  assert.ok(w.html.includes('data-working') && !w.html.includes("/chat/restart"));
  const i = st("idle")[0].html;
  assert.ok(!i.includes("data-working") && !i.includes("/chat/restart"));
  const r = pieces(s, { kind: "request", request: "1-1", tool: { title: "ls" } }, place)[0];
  const g = st("gone", "exited with code <3>");
  const status = g.find((p) => p.id === "status");
  assert.ok(status.html.includes("exited with code &lt;3&gt;") && status.html.includes('action="/chat/restart"'));
  assert.ok(!g.find((p) => p.id === r.id).html.includes("<form"));
  assert.ok(pieces(s, { kind: "turn", stop: "cancelled" }, place)[0].html.includes("Stopped"));
  assert.ok(pieces(s, { kind: "notice", text: "a <b>" }, place)[0].html.includes("a &lt;b&gt;"));
});

test("an assistant that ended normally shows no error, live or reloaded, and a failure shows its reason", () => {
  const at = { ...place, assistant: "general" }, relay = { id: at.chat, state: "gone", kind: "Forge assistant" };
  const drawn = (why) => [pieces(chatState(), { kind: "state", state: "gone", why }, at).find((p) => p.id === "status").html, chatTab({ place: at, relay: { ...relay, why } })];
  for (const html of drawn("ended")) {
    assert.ok(html.includes('<div id="status"></div>'));
    assert.doesNotMatch(html, /errb|The assistant paused/);
  }
  assert.doesNotMatch(drawn("ended")[1], /<textarea[^>]* disabled/);
  for (const html of drawn("the agent exited with code <3>")) assert.match(html, /class="errb" id="status".*The assistant paused.*the agent exited with code &lt;3&gt;/);
});

test("usage and session info change only meta, and the command list draws nothing", () => {
  const s = chatState();
  assert.deepEqual(pieces(s, upd({ sessionUpdate: "usage_update", used: 50, size: 200 }), place).map((p) => p.id), ["meta"]);
  const m = pieces(s, upd({ sessionUpdate: "session_info_update", model: "Opus <5>" }), place);
  assert.deepEqual(m.map((p) => p.id), ["meta"]);
  assert.ok(m[0].html.includes("Opus &lt;5&gt;") && m[0].html.includes("25%"));
  assert.deepEqual(pieces(s, upd({ sessionUpdate: "available_commands_update", availableCommands: [] }), place), []);
});

test("the tab: send form, empty chat, End session, and a reloaded gone relay still offers Restart", () => {
  const relay = { id: "ab12cd34", state: "idle", why: null, kind: "claude", cwd: "/w/feat-x" };
  const h = chatTab({ place, relay });
  assert.ok(h.includes('<form method="post" action="/chat/send">') && h.includes('<textarea name="text"'));
  assert.ok(h.includes('<div id="chat" class="chat" data-chat="ab12cd34"></div>'));
  assert.ok(!h.includes("<script") && !h.includes("<noscript>"));
  assert.ok(h.includes('action="/chat/end"') && h.includes('data-chat="ab12cd34"'));
  for (const f of h.split("<form").slice(1)) assert.ok(f.includes('name="chat" value="ab12cd34"'), "every form carries the relay it was drawn for (#603)");
  assert.ok(!/<script(?![^>]*src=)/.test(h) && !/\son\w+=/.test(h));
  assert.ok(!h.includes("/chat/restart"));
  const g = chatTab({ place, relay: { ...relay, state: "gone", why: "it exited" } });
  assert.ok(g.includes('action="/chat/restart"') && g.includes("it exited"));
  assert.ok(CHAT_CSS.includes(".chat"));
  for (const id of ["latest", "reconnecting", "said"]) assert.ok(h.includes(`id="${id}" `) || h.includes(`id="${id}"`), id);
  assert.ok(CHAT_CSS.includes("[hidden]{display:none!important}"));
});

test("a hostile q is never drawn, and ids of a person's message and an unknown update differ", () => {
  const s = chatState();
  for (const q of ['1" onclick="x', -1, 1.5, null, {}, "1"]) {
    for (const ev of [{ kind: "said", q, text: "a", queued: true }, { kind: "said", q, text: "a", queued: false }, { kind: "sent", q }, { kind: "unqueued", q }]) assert.deepEqual(pieces(s, ev, place), [], JSON.stringify(ev));
  }
  const u = pieces(s, upd({ sessionUpdate: "weird" }), place)[0], said = pieces(s, { kind: "said", q: 1, text: "a", queued: false }, place)[0];
  assert.notEqual(u.id, said.id);
  assert.ok(!u.id.startsWith("u-"));
});

test("message, thought, message are three pieces in order", () => {
  const s = chatState(), a = pieces(s, chunk("A"), place)[0], t = pieces(s, chunk("T", "agent_thought_chunk"), place)[0], b = pieces(s, chunk("B"), place)[0];
  assert.equal(new Set([a.id, t.id, b.id]).size, 3);
  assert.ok(!b.html.includes("A") || !b.html.includes("AB"));
  const t2 = pieces(s, chunk("U", "agent_thought_chunk"), place)[0];
  assert.notEqual(t2.id, t.id);
});

test("pieces never throws on any JSON value, and draws no [object Object] or Infinity", () => {
  const vals = [null, 1, "abc", [], {}, [null, 1, "x"], { a: 1 }, true];
  const kinds = ["state", "said", "sent", "unqueued", "update", "request", "request-ended", "turn", "notice", "nope", "offer", "offer-ended"];
  const ups = ["agent_message_chunk", "agent_thought_chunk", "plan", "tool_call", "tool_call_update", "usage_update", "session_info_update", "available_commands_update", "zzz"];
  const s = chatState();
  for (const v of vals) {
    for (const k of kinds) for (const f of ["q", "text", "queued", "request", "tool", "how", "stop", "state", "why", "update", "offer", "repo", "access", "brief"]) {
      for (const at of [place, { ...place, assistant: "general" }]) {
        const out = pieces(s, { kind: k, [f]: v }, at);
        for (const p of out) assert.ok(!p.html.includes("[object"), k + f);
      }
    }
    for (const k of ups) for (const f of ["content", "entries", "toolCallId", "title", "status", "kind", "used", "size", "model"]) {
      const out = pieces(s, upd({ sessionUpdate: k, [f]: v }), place);
      for (const p of out) assert.ok(!p.html.includes("[object") && !p.html.includes("Infinity") && !p.html.includes("NaN"), k + f);
    }
  }
  for (const bad of [null, 1, "x", []]) pieces(s, bad, place);
  assert.ok(!pieces(s, upd({ sessionUpdate: "usage_update", used: 1, size: 1e-300 }), place)[0].html.includes("Infinity"));
  assert.ok(!pieces(s, upd({ sessionUpdate: "usage_update", used: 5, size: 1 }), place)[0].html.includes("500%"));
});

const general = { repo: "", track: "", chat: "assistant-general", assistant: "general", wayOf: () => "Sandboxed" };
const offer = { kind: "offer", offer: "5-1", repo: "o/forge", access: null, brief: "Fix <b>login</b>\nIn Safari" };

test("a proposed start draws a card whose Start sends the exact command made of the words on it", () => {
  const [p, ...more] = pieces(chatState(), offer, general);
  assert.equal(more.length, 0);
  for (const part of ["Start this work?", "o/forge", "Sandboxed", "Fix &lt;b&gt;login&lt;/b&gt;\nIn Safari"]) assert.ok(p.html.includes(part), part);
  assert.ok(!p.html.includes("<b>login"));
  const forms = p.html.match(/<form.*?<\/form>/gs);
  assert.equal(forms.length, 2);
  assert.match(forms[0], /action="\/chat\/decline".*name="offer" value="5-1".*Not now/s);
  assert.match(forms[1], /action="\/chat\/send".*name="offer" value="5-1".*>Start</s);
  assert.ok(forms[1].includes('name="text" value="Start Sandboxed in o/forge: Fix &lt;b&gt;login&lt;/b&gt;\nIn Safari"'), forms[1]);
});

test("an ended offer keeps its card without buttons, and the same token opens it again as it was", () => {
  const s = chatState(), [first] = pieces(s, offer, general);
  const words = { taken: "Starting…", started: "Started", lost: "Not confirmed. Check Home.", declined: "Not started", replaced: "Replaced by a newer one", ended: "Ended", constructor: "Ended" };
  for (const [how, word] of Object.entries(words)) {
    const [p] = pieces(s, { kind: "offer-ended", offer: "5-1", how }, general);
    assert.equal(p.id, first.id);
    assert.ok(!p.html.includes("<form") && p.html.includes(`<span class="rcpt">${word}</span>`), how);
  }
  const end = (link) => pieces(s, { kind: "offer-ended", offer: "5-1", how: "started", link }, general)[0].html;
  assert.ok(end("/track?repo=%2Fr&path=%2Fw%2Fa-b").includes('<span class="rcpt">Started</span><a href="/track?repo=%2Fr&amp;path=%2Fw%2Fa-b">View run</a>'), end("/track?repo=%2Fr&path=%2Fw%2Fa-b"));
  assert.ok(end("/?repo=%2Fr").includes('<a href="/?repo=%2Fr">View in Home</a>'));
  for (const bad of ["//evil.example/track?", "/\\evil.example", "/\t/evil.example", "/\n/evil.example", "/track?a=\tb", "/track?a=\"b", "/settings", "https://evil.example/", "javascript:alert(1)", "", 7, null]) assert.ok(!end(bad).includes("<a "), String(bad)); // only an address of this Home
  assert.ok(!pieces(s, { kind: "offer-ended", offer: "5-1", how: "lost", link: "/track?x" }, general)[0].html.includes("<a "));
  const [again] = pieces(s, offer, { ...general, wayOf: () => "Full access" });
  assert.deepEqual(again, first);
  const [before] = pieces(s, chunk("I can "), general);
  pieces(s, offer, general);
  assert.equal(pieces(s, chunk("do that."), general)[0].id, before.id); // an offer that opens again does not cut a message in two
});

test("only an Assistant chat draws a proposed start, and an unknown token ends nothing", () => {
  const s = chatState();
  assert.deepEqual(pieces(s, offer, place), []);
  assert.deepEqual(pieces(s, { kind: "offer-ended", offer: "5-1", how: "taken" }, place), []);
  assert.deepEqual(pieces(s, { kind: "offer-ended", offer: "9-9", how: "taken" }, general), []);
});

test("a receipt's how is a fixed check, not a property lookup", () => {
  const s = chatState();
  pieces(s, { kind: "request", request: "1-1", tool: { title: "ls" } }, place);
  const e = pieces(s, { kind: "request-ended", request: "1-1", how: "constructor" }, place)[0].html;
  assert.ok(!e.includes("function") && !e.includes("native code"));
});

test("CHAT_CSS declares each selector once, and holds no rule of an unused piece", () => {
  const sels = [...CHAT_CSS.replace("@scope (.chatbox, form:has(>.replybox)) {\n", "").replace(/\}\s*$/, "").replace(/@(?:media|container)[^{]*\{(?:[^{}]*\{[^}]*\})*\}/g, "").matchAll(/(?:^|\})([^{}@]+)\{/g)].map((m) => m[1].trim());
  assert.equal(sels.length, new Set(sels).size, sels.filter((x, i) => sels.indexOf(x) !== i).join(" | "));
  for (const dead of [".diff", ".dl", ".term", ".blk", ".quota", ".bar4", ".subag", ".cap2", ".grid2"]) assert.ok(!CHAT_CSS.includes(dead), dead);
  assert.ok(CHAT_CSS.includes(".jump"));
  assert.ok(CHAT_CSS.includes(".shell form{display:block}"));
  assert.ok(CHAT_CSS.includes(".clog{grid-area:1/1;"), ".clog is placed in row 1 explicitly");
  assert.ok(CHAT_CSS.includes(".compose{grid-row:2;"), ".compose is placed in row 2 explicitly");
});

test("the tab: Open agent stands right of Send, drawn hidden, names a form outside the chat's, and its reason has a line of its own", () => {
  const relay = { id: "a", state: "idle", why: null, kind: "claude", cwd: "/w" };
  for (const h of [chatTab({ place, relay }), chatTab({ place: { ...place, term: true }, relay: { ...relay, term: true, interrupt: true, reply: true } })]) {
    assert.match(h, /aria-label="Send" disabled>.*aria-label="Stop".*<button form="openagent" class="toagent" hidden>Open agent<\/button>/s);
    assert.ok(h.includes('<p class="hints whyoff" hidden>'));
    assert.ok(h.includes('<form id="interrupt" hidden'));
    assert.equal(h.match(/action="\/chat\/stop"/g).length, 1);
    assert.doesNotMatch(h, /<form(?:(?!<\/form>)[\s\S])*<form/);
    assert.equal(h.split('form="openagent"').length, 2);
    assert.ok(!h.includes('id="openagent"'), "Track draws that form, outside the chat");
  }
});

test("the tab: the log scrolls in its own box, with an empty invite, the key switch and a scoped stylesheet", () => {
  const h = chatTab({ place, relay: { id: "a", state: "idle", why: null, kind: "claude", cwd: "/w" } });
  assert.ok(h.includes('<div class="chatbox"><div class="clog" id="log"><div class="invite" id="nomsg"><h3>No message yet</h3><p>Tell claude what to do on this track.</p></div><div id="chat" class="chat" data-chat="a"></div><div id="live" role="status" hidden>'));
  assert.ok(h.includes('<button type="button" class="keys" id="keys" data-send-toggle title="Change the key that sends"><span data-k="enter"><kbd>Enter</kbd> sends</span><span data-k="mod" hidden>'), "one toggle, one choice shown");
  assert.ok(h.includes("<kbd>Shift</kbd> <kbd>Enter</kbd> new line") && !h.includes("Enter sends</button>"));
  assert.match(h, /aria-label="Chat options".*id="meta">claude<\/span>.*popover.*End session/s);
  assert.ok(!CHAT_CSS.includes(".shell .acts"));
  assert.ok(CHAT_CSS.includes("@scope (.chatbox, form:has(>.replybox)) {") && /^:root\{/.test(CHAT_CSS) && !CHAT_CSS.includes("position:sticky;bottom:0"));
  assert.ok(CHAT_CSS.includes("field-sizing:content") && CHAT_CSS.includes("#nomsg:has(+ .chat:not(:empty)){display:none}"));
});

// A terminal chat (docs/decisions/2026-12-17-terminal-chat.md): the ten rows of model.test.js through the real tab.
test("a terminal chat draws Send and Stop in every state, off with its reason, and never End or Restart", () => {
  for (const [state, interrupt, send, stop] of [["working",true,null,null],["working",false,null,"noStop"],["blocked",true,"dialog","stopDialog"],["blocked",false,"dialog","stopDialog"],["idle",true,null,"idle"],["idle",false,null,"noStop"],["starting",true,null,"idle"],["starting",false,null,"noStop"],["gone",true,"gone","gone"],["gone",false,"gone","gone"]]) {
    const html = chatTab({ place: { ...place, term: true }, relay: { id: "s1", state, kind: "claude", cwd: "/w", term: true, interrupt, reply: true } });
    const name = state + " " + interrupt, sendWhy = send && TERM_OFF[send], stopWhy = stop && TERM_OFF[stop];
    assert.ok(html.includes(">Stop</button>"), name);
    assert.equal(html.includes("data-working"), state === "working", name);
    assert.equal(html.includes('id="stop" class="round" form="interrupt" aria-label="Stop" disabled'), stop !== null, name);
    assert.equal(/<textarea[^>]* disabled>/.test(html), send !== null, name);
    for (const why of [sendWhy, stopWhy].filter(Boolean)) assert.ok(html.includes(esc(why)), name + " " + why);
    assert.ok(!html.includes("/chat/end") && !html.includes("/chat/restart") && !html.includes("endrow"), name);
    assert.ok(html.includes("claude · terminal") && html.includes("What the agent says in its terminal shows here."), name);
  }
});

test("a terminal chat's placeholder carries the hint while working, and a reply that cannot be sent turns Send off", () => {
  const tab = (state, over = {}) => chatTab({ place, relay: { id: "s1", state, kind: "claude", cwd: "/w", term: true, interrupt: true, reply: true, ...over } });
  assert.ok(tab("working").includes('placeholder="Message claude… It reaches the agent when this turn ends."'));
  assert.ok(tab("idle").includes('placeholder="Message claude…"'));
  assert.ok(tab("idle", { reply: false }).includes('placeholder="A message cannot be sent to this agent now." disabled'));
  assert.ok(tab("idle", { reply: false, noReply: "No <inbox>." }).includes('placeholder="No &lt;inbox&gt;." disabled'));
  assert.ok(tab("working", { reply: false }).includes('data-ph="Message claude… It reaches the agent when this turn ends."')); // the placeholder Send gets back when it turns on
  assert.ok(tab("blocked", { reply: false }).includes(esc(TERM_OFF.dialog)));
  assert.ok(tab("idle", { kind: "<i>x" }).includes("&lt;i&gt;x · terminal") && !tab("idle", { kind: "<i>x" }).includes("<i>x"));
});

test("blocked status labels can be hidden when the track has a question", () => {
  for (const term of [false, true]) {
    const p = pieces(chatState(), { kind: "state", state: "blocked" }, { ...place, term }).find((x) => x.id === "status");
    assert.match(p.html, /class="rp mono waiting"/);
  }
});

test("a terminal chat's blocked state is one row of words, once per change, and one status piece", () => {
  const s = chatState(), tp = { ...place, term: true }, blocked = { kind: "state", state: "blocked" };
  const a = pieces(s, blocked, tp);
  assert.equal(a.filter((p) => p.id === "status").length, 1);
  assert.equal(a.filter((p) => p.html.includes("The agent waits for your answer.")).length, 1);
  assert.equal(pieces(s, blocked, tp).filter((p) => p.html.includes("waits for your answer")).length, 0);
  pieces(s, { kind: "state", state: "working" }, tp);
  assert.equal(pieces(s, blocked, tp).filter((p) => p.html.includes("waits for your answer")).length, 1);
  assert.equal(pieces(chatState(), blocked, place).length, 1); // a relay draws no row
});

test("a stream's status piece keeps Send off for a run that takes no message", () => {
  const out = pieces(chatState(), { kind: "state", state: "working" }, { repo: "/r", track: "/w", chat: "s1", term: true, interrupt: true, reply: false });
  const status = out.find((p) => p.id === "status");
  assert.ok(status, "a status piece");
  assert.match(status.html, /data-send-off="A message cannot be sent to this agent now\."/);
});

const srcs = (html) => [...html.matchAll(/<a class="pic" href="([^"]*)" target="_blank" rel="noreferrer"><img src="([^"]*)" alt="([^"]*)" loading="lazy"><\/a>/g)].map(([, href, src, alt]) => {
  assert.equal(href, src);
  const [path, query] = src.replaceAll("&amp;", "&").split("?"), q = new URLSearchParams(query);
  assert.deepEqual([path, q.get("repo"), q.get("path"), q.get("chat")], ["/chat/image", place.repo, place.track, place.chat]);
  assert.ok(alt);
  return q.get("f");
});
const image = (content, kind = "agent_message_chunk") => upd({ sessionUpdate: kind, content: { type: "image", ...content } });

test("a person's pictures are drawn under the words, at most 4, and said stays the words", () => {
  const s = chatState(), said = (q, text, images, queued = false) => pieces(s, { kind: "said", q, text, images, queued }, place)[0];
  const a = said(1, "look", ["/t/1.png", 7, null, "/t/2.png", "/t/3.png", "/t/4.png", "/t/5.png"]);
  assert.match(a.html, /^<div class="user" id="u-1"><div>look<\/div><span class="pics"><a .*<\/a><\/span><\/div>$/);
  assert.deepEqual(srcs(a.html), ["/t/1.png", "/t/2.png", "/t/3.png", "/t/4.png"]);
  assert.equal(a.said, "look");
  const b = said(2, "", ["/t/1.png"]);
  assert.match(b.html, /^<div class="user" id="u-2"><span class="pics">/);
  assert.equal(b.said, "");
  for (const none of [undefined, [], "x", {}, [1]]) assert.equal(said(3, "t", none).html, '<div class="user" id="u-3"><div>t</div></div>');
  const bad = '/t/"<b>&\'.png', c = said(4, "", [bad]).html;
  assert.deepEqual(srcs(c), [bad]);
  assert.ok(!c.includes("<b>") && c.includes("&amp;path=") && !c.includes("&path="), c);
});

test("a queued message says how many pictures it has, and draws them when it is sent", () => {
  const s = chatState(), said = (q, images) => pieces(s, { kind: "said", q, text: "later", images, queued: true }, place)[0];
  const two = said("1-1", ["/t/1.png", "/t/2.png"]);
  assert.ok(two.html.includes("later") && two.html.includes("+2 pictures") && !two.html.includes("<img"));
  assert.equal(two.said, "later");
  assert.ok(said("1-2", ["/t/1.png"]).html.includes("+1 picture<"));
  assert.ok(!said("1-3").html.includes("picture"));
  const sent = pieces(s, { kind: "sent", q: "1-1" }, place)[1];
  assert.deepEqual(srcs(sent.html), ["/t/1.png", "/t/2.png"]);
  assert.equal(sent.said, "later");
});

test("the picture lines that the engine wrote in a message become pictures, also when a path comes in two chunks", () => {
  const replay = (...texts) => { const s = chatState(); return texts.flatMap((t) => pieces(s, chunk(t, "user_message_chunk"), place)).at(-1); };
  const a = replay("look <b>\n\nPicture: /t/1", ".png\nPicture: /t/2.png");
  assert.deepEqual(srcs(a.html), ["/t/1.png", "/t/2.png"]);
  assert.ok(a.html.includes("<div>look &lt;b&gt;</div><span"));
  assert.equal(a.said, "look <b>");
  const b = replay("one line Picture: /t/1.png Picture: /t/2.png");
  assert.deepEqual([srcs(b.html), b.said], [["/t/1.png", "/t/2.png"], "one line"]);
  const c = replay("Picture: /t/1.png");
  assert.equal(c.said, "");
  assert.ok(!c.html.includes("<div></div>"));
  const gone = replay("hi\n\nPicture: /t/1.png (the file is gone)\nPicture: /t/2.png");
  assert.deepEqual([srcs(gone.html), gone.said], [["/t/1.png", "/t/2.png"], "hi"]);
  assert.equal(replay("MyPicture: /t/1.png, Picture: none").said, "MyPicture: /t/1.png, Picture: none");
});

test("a picture from the agent is a piece of its own, and the words after it come after it", () => {
  const s = chatState(), m1 = pieces(s, chunk("before"), place)[0], p = pieces(s, image({ mimeType: "image/png", path: "/p/a.png" }), place), m2 = pieces(s, chunk("after"), place)[0];
  assert.equal(p.length, 1);
  assert.ok(p[0].html.includes('id="' + p[0].id + '"') && p[0].html.includes('alt="Picture from the agent"'));
  assert.deepEqual(srcs(p[0].html), ["/p/a.png"]);
  assert.equal(new Set([m1.id, p[0].id, m2.id]).size, 3);
  assert.ok(!m2.html.includes("before"));
});

test("a picture that was not kept is one line of words", () => {
  for (const kind of ["agent_message_chunk", "user_message_chunk"]) for (const content of [{ dropped: true }, {}, { path: 7 }, { path: "/p/a.png", dropped: true }]) {
    const s = chatState(), a = pieces(s, image(content, kind), place), b = pieces(s, image(content, kind), place);
    assert.deepEqual(a.map((p) => p.html), ['<div class="row2" id="' + a[0].id + '">Picture (not kept)</div>']);
    assert.notEqual(a[0].id, b[0].id);
  }
  const s = chatState(), m = pieces(s, chunk("a ", "user_message_chunk"), place)[0]; // one message of the person stays one bubble
  pieces(s, image({ dropped: true }, "user_message_chunk"), place);
  const n = pieces(s, chunk("b", "user_message_chunk"), place)[0];
  assert.deepEqual([n.id, n.said], [m.id, "a b"]);
});

test("a terminal chat's person message names its pictures at its end: the words stay, the pictures are drawn, in the queue too", () => {
  const tp = { ...place, term: true }, say = (text, more = {}, at = tp) => pieces(chatState(), { kind: "said", q: 1, text, queued: false, ...more }, at)[0];
  const a = say("look at this\n\nPicture: /t/1.png");
  assert.deepEqual([a.said, srcs(a.html), a.pics], ["look at this", ["/t/1.png"], ["1.png"]]);
  assert.ok(!a.html.includes("Picture: "));
  const b = say("look at this Picture: /t/1.png Picture: /t/2.png (the file is gone)");
  assert.deepEqual([b.said, srcs(b.html), b.pics], ["look at this", ["/t/1.png", "/t/2.png"], ["1.png", "2.png"]]);
  const c = say("Picture: /t/1.png\nPicture: /t/2.png");
  assert.deepEqual([c.said, srcs(c.html)], ["", ["/t/1.png", "/t/2.png"]]);
  assert.ok(!c.html.includes("<div></div>"));
  const mid = say("The Big Picture: /home is slow");
  assert.deepEqual([mid.said, srcs(mid.html), mid.pics], ["The Big Picture: /home is slow", [], undefined]);
  const both = say("a Picture: /x/y.png then Picture: /t/1.png");
  assert.deepEqual([both.said, srcs(both.html)], ["a Picture: /x/y.png then", ["/t/1.png"]]);
  const rl = say("hi\n\nPicture: /t/1.png", {}, place); // a relay's message names its pictures in images, so its words are what was typed
  assert.deepEqual([rl.said, srcs(rl.html)], ["hi\n\nPicture: /t/1.png", []]);
  const own = say("hi Picture: /t/1.png", { images: ["/t/9.png"] });
  assert.deepEqual([own.said, srcs(own.html), own.pics], ["hi Picture: /t/1.png", ["/t/9.png"], ["9.png"]]);
  const s = chatState(), q = pieces(s, { kind: "said", q: "1-1", text: "later\n\nPicture: /t/1.png", queued: true }, tp)[0];
  assert.ok(q.html.includes("later") && q.html.includes("+1 picture<") && !q.html.includes("Picture: "));
  assert.equal(q.said, "later");
  const sent = pieces(s, { kind: "sent", q: "1-1" }, tp)[1];
  assert.deepEqual([sent.said, srcs(sent.html), sent.pics], ["later", ["/t/1.png"], ["1.png"]]);
  const s2 = chatState(), chunks = ["The Big Picture: /home", " is slow"].flatMap((t) => pieces(s2, chunk(t, "user_message_chunk"), tp));
  assert.deepEqual([chunks.at(-1).said, srcs(chunks.at(-1).html)], ["The Big Picture: /home is slow", []]);
});

test("a tool's pictures are under its own row, stay on a later update, and one not kept is said once", () => {
  const s = chatState(), t = (id, more, rest = {}) => pieces(s, { ...upd({ sessionUpdate: "tool_call_update", toolCallId: id, title: "shot " + id, ...more }), ...rest }, place);
  t("a", { status: "pending" });
  t("b", { status: "pending" });
  t("a", {}, { pictures: ["/p/a.png", 4] });
  const g = t("a", { status: "completed" });
  assert.equal(g.length, 1);
  assert.match(g[0].html, /shot a.*<span class="pics">.*shot b/);
  assert.deepEqual(srcs(g[0].html), ["/p/a.png"]);
  const content = [{ type: "content", content: { type: "image", dropped: true } }], d = t("b", { content }, { dropped: true });
  assert.ok(d.length === 1 && d[0].html.includes("Picture (not kept)"));
  assert.equal(t("b", { content }, { dropped: true }).length, 0);
  assert.equal(t("c", { content }).length, 1); // the event says it: the engine cuts a tool's content
});

test("a picture that the agent names in its message is drawn from this chat's address", () => {
  const h = pieces(chatState(), chunk('see shots/a.png and ![the "x"](b.png)'), place)[0].html;
  assert.deepEqual(srcs(h), ["shots/a.png", "b.png"]);
  assert.ok(h.includes('alt="the &quot;x&quot;"'));
});

test("the box takes pictures: a picker with no name (no form field carries a file) and a row for them; hidden while Send is off", () => {
  const tab = (state) => chatTab({ place, relay: { id: "s1", state, kind: "claude", cwd: "/w", term: true, interrupt: true, reply: true } });
  const h = tab("idle"), input = /<input (type="file" [^>]*)>/.exec(h)?.[1] ?? "";
  assert.ok(h.includes('<div id="thumbs" class="thumbs" role="list" hidden></div><div class="entry"'));
  for (const a of ['type="file"', 'hidden', "multiple", 'aria-label="Add files"']) assert.ok(input.includes(a), a);
  assert.ok(!input.includes("name="));
  assert.match(h, /Choose files.*paste.*drop/is);
  assert.ok(tab("blocked").includes('class="attach" aria-label="Add files" hidden')); // a status piece shows it again (app/chat.js)
});

const action = (id, operation, rest = {}) => upd({ sessionUpdate: "tool_call", toolCallId: id, title: operation, operation, status: "completed", ...rest });
test("thoughts and repeated reads share a group, with safe markdown, stable rows and explicit failures", () => {
  const s = chatState(), read = (id) => action(id, "read", { detail: "src/<x>" });
  const [first, thought, last] = feed(s, [read("a"), chunk("**Checking**\n\n![x](a.png)", "agent_thought_chunk"), read("b")]);
  assert.equal(first.id, thought.id);
  assert.match(last.html, /Read 2 files.*data-key="1".*&lt;x&gt;.*<strong>Checking<\/strong>.*data-key="3"/s);
  assert.doesNotMatch(last.html, /<img|<x>/);
  const [failure] = pieces(s, action("a", "read", { status: "failed" }), place);
  assert.match(failure.html, /1 failed.*Failed/s);
});
test("only consecutive polls for a known job and helper combine", () => {
  const poll = (i, job, title = "A › Poll") => action(i, "poll", { job, title, status: i === 2 ? "failed" : "completed" });
  const { html } = feed(chatState(), [poll(1,"a"), poll(2,"a"), poll(3,"a","B › Poll"), poll(4,"a"), poll(5), poll(6)]).at(-1);
  assert.equal(html.match(/data-key=/g).length, 5);
  assert.match(html, /6 actions.*1 failed.*A › <\/span>Checked for an update.*×2.*Failed.*B › <\/span>Checked/s);
});
test("delayed working status moves just the latest unfinished call to the tail until turn end", () => {
  const s = chatState(), state = state => ({ kind: "state", state }), working = state("working");
  feed(s, [tool("a","old"), { kind:"said", q:1, text:"next" }, tool("b","parallel"), action("c","read",{status:"pending"})]);
  const update = rest => upd({ sessionUpdate:"tool_call_update", toolCallId:"c", ...rest });
  const active = feed(s, [working, update({detail:"a.js"})]);
  assert.match(active.find(p => p.id === "g-2").html, /parallel/);
  assert.match(active.at(-1).html, /Reading a.js/);
  assert.equal(feed(s, [update({detail:"a.js"})]).length, 0);
  assert.match(feed(s, [update({status:"completed"})]).at(-1).html, /parallel/);
  const end = feed(s, [{kind:"turn",stop:"cancelled"}]);
  assert.match(end.find(p => p.id === "live").html, /hidden/);
  assert.doesNotMatch(end.find(p => p.id === "g-2").html, /parallel[^<]*completed/);
  assert.match(feed(s, [update({status:"failed"}), working]).at(-1).html, /Working/);
  for (const stop of ["blocked","idle","gone"]) assert.match(feed(s, [working,state(stop)]).at(-1).html, /hidden/);
});

test("an interrupted command is unfinished until a result actually arrives", () => {
  const s = chatState();
  const out = feed(s, [action(1, "execute", {status:"pending", detail:"ls"}), {kind:"turn",stop:"cancelled"}]);
  const history = out.findLast(p => p.id === "g-1").html;
  assert.match(history, /Unfinished/);
  assert.doesNotMatch(history, /Running|Ran /);
  assert.match(pieces(s, action(1, "execute"), place)[0].html, /Ran /);
});

test("late results do not split reasoning or prose", () => {
  for (const kind of ["agent_message_chunk", "agent_thought_chunk"]) {
    const s = chatState();
    feed(s, [tool("a", "ls"), chunk("hello"), chunk("**think", kind), tool("a","ls","completed","tool_call_update")]);
    assert.match(pieces(s, chunk("ing**", kind), place)[0].html, /<strong>thinking<\/strong>/);
  }
});

test("a mockup's path in an agent's message is a link to the Design tab, in a person's message it stays text", () => {
  const path = "docs/decisions/x-mockup/page.html";
  const h = pieces(chatState(), chunk("see " + path), place)[0].html;
  assert.ok(h.includes('<a href="/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x&amp;tab=design#m-x-mockup/page.html">' + path + "</a>"), h);
  assert.doesNotMatch(pieces(chatState(), chunk("see " + path, "user_message_chunk"), place)[0].html, /<a /);
});

test("model and usage keep the agent and terminal labels", () => {
  const relay = { id: "s", kind: "claude", model: "claude-sonnet-5-6", term: true, state: "idle" };
  assert.match(chatTab({ place, relay }), /claude · Sonnet 5\.6 · terminal/);
  const s = chatState(relay);
  assert.match(pieces(s, upd({ sessionUpdate: "usage_update", used: 1, size: 2 }), place)[0].html, /claude · Sonnet 5\.6 · terminal · 50%/);
  assert.match(pieces(s, upd({ sessionUpdate: "session_info_update", model: "<new>" }), place)[0].html, /claude · &lt;new&gt; · terminal · 50%/);
  assert.deepEqual(pieces(s, upd({ sessionUpdate: "session_info_update" }), place), []);
  assert.deepEqual(pieces(s, upd({ sessionUpdate: "usage_update" }), place), []);
});

test("a worker permission previews escaped text and offers Send or Cancel", () => {
  const state = chatState(), run = { ...place, assistant: "t_abcdef01" };
  const pending = { n: 1, at: 1, kind: "request", request: "1-2",
    tool: { kind: "worker_message", title: "Can you check <this>?\nWhat’s left?" },
    options: [{ kind: "allow_once", name: "Send" }, { kind: "reject_once", name: "Cancel" }] };
  const [shown] = pieces(state, pending, run);
  assert.match(shown.html, /Send to this run’s worker\?/);
  assert.match(shown.html, /Can you check &lt;this&gt;\?\nWhat’s left\?/);
  assert.match(shown.html, />Cancel<\/button>/);
  assert.match(shown.html, />Send<\/button>/);
  const [ended] = pieces(state, { n: 2, at: 2, kind: "request-ended", request: "1-2", how: "denied" }, run);
  assert.equal(ended.id, shown.id);
  assert.doesNotMatch(ended.html, /<form/);
});

test("the live tail marks only identifiable active document edits", () => {
  const s = chatState();
  pieces(s, { kind: "state", state: "working" }, place);
  const live = (ev) => last(pieces(s, ev, place), "live")?.html;
  assert.match(live(action("edit", "edit", { detail: "docs/plans/example.md", status: "pending" })), /data-target="plan"/);
  assert.doesNotMatch(live(action("other", "read", { detail: "docs/plans/example.md", status: "pending" })), /data-target=/);
});

test("live targets change even when labels match and clear on completion or interruption", () => {
  const s = chatState(), live = ev => last(pieces(s, ev, place), "live")?.html;
  pieces(s, { kind: "state", state: "working" }, place);
  assert.match(live(action("a", "edit", { detail: "docs/plans/a.md", status: "pending" })), /data-target="plan"/);
  assert.doesNotMatch(live(upd({ sessionUpdate: "tool_call_update", toolCallId: "a", detail: "other/a.md" })), /data-target=/);
  assert.match(live(upd({ sessionUpdate: "tool_call_update", toolCallId: "a", detail: "docs/decisions/a.md" })), /data-target="design"/);
  assert.match(live(upd({ sessionUpdate: "tool_call_update", toolCallId: "a", status: "completed" })), /Working/);
  assert.doesNotMatch(live(action("b", "execute", { detail: "echo gh pr edit 1", status: "pending" })), /data-target=/);
  assert.match(live(action("c", "execute", { detail: "gh pr edit 1 --title x", status: "pending" })), /data-target="pr"/);
  assert.match(live(action("d", "execute", { detail: "gh pr create --title x", status: "pending" })), /data-target="pr"/);
  assert.match(live({ kind: "state", state: "idle" }), /hidden/);
  const reconnected = chatState();
  assert.ok(!last(pieces(reconnected, { kind: "state", state: "idle" }, place), "live"));
});

test("general worker approvals name the selected run, and drafts explain file limits", () => {
  const [shown] = pieces(chatState(), { kind: "request", request: "1-3", repo: "o/forge", card: "t_abcdef01",
    tool: { kind: "worker_message", title: "Check Safari" }, options: [{ kind: "allow_once", name: "Send" }] }, general);
  assert.match(shown.html, /Send to the worker on o\/forge · t_abcdef01\?/);
  assert.match(shown.html, />Send<\/button>/);
  assert.match(shown.html, />Cancel<\/button>/);
  assert.match(pieces(chatState(), offer, general)[0].html, /class="share-files"/);
  const [draft] = pieces(chatState(), { ...offer, brief: "draft web-home" }, general);
  assert.match(draft.html, /Draft starts cannot take files/);
  assert.doesNotMatch(draft.html, /class="share-files"/);
});

test("Assistant issue approvals escape text and end the entire selection on one tap", () => {
  const s = chatState(), at = { ...place, assistant: "general" };
  const ev = { kind: "request", request: "5-2", tool: { kind: "issues" }, changes: [
    { repo: "o/forge", action: "comment", number: 2, body: "<script>bad</script>", titleBefore: "T" },
    { repo: "o/forge", action: "edit", number: 4, add_labels: ["go"], warning: "Can start work" }] };
  const [p] = pieces(s, ev, at);
  assert.match(p.html, /Apply 2 changes/);
  assert.match(p.html, /Can start work/);
  assert.match(p.html, /&lt;script&gt;bad/);
  assert.doesNotMatch(p.html, /<script>/);
  const [end] = pieces(s, { kind: "request-ended", request: "5-2", how: "allowed" }, at);
  assert.equal(end.id, p.id);
  assert.doesNotMatch(end.html, /<form/);
  const [result] = pieces(s, { kind: "issue-results", results: [{ repo: "o/forge", number: 2, ok: true, text: "Applied" }, { repo: "o/forge", number: 4, ok: false, text: "Issue changed" }] }, at);
  assert.match(result.html, /1 of 2 applied/);
  assert.match(result.html, /Review again/);
});

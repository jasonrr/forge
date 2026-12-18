const { trackPage, askUnder } = await import(new URL("../../../home/page.js", import.meta.url));
const { chatState, pieces } = await import(new URL("../../../home/chat-page.js", import.meta.url));
import { writeFileSync } from "node:fs";
const OUT = new URL(".", import.meta.url);
const place = { repo: "/r/forge", track: "/w/retry-change", tab: "chat" };
const upd = (update, n) => ({ n, at: 1, kind: "update", update });
const chunk = (text, kind = "agent_message_chunk") => ({ sessionUpdate: kind, content: { type: "text", text } });
const tool = (id, title, status = "completed", kind = "execute") => ({ sessionUpdate: "tool_call", toolCallId: id, title, status, kind });
function page(name, { state, evs, requests, agentStatus }) {
  const row = { title: "Retry waits 2 s, then 4 s", lane: "needs", item: { repo: "o/forge", branch: "fix/retry-backoff", reason: "r", agents: [{ address: "t41m", status: agentStatus, key: "claude", cwd: place.track }], issues: [], design: "d.md", plan: "p.md", progress: { done: 1, total: 3 } }, requests };
  const detail = { text: "", issues: [], log: [], error: null };
  const relay = { id: "t41m", state, why: null, kind: "claude", cwd: place.track };
  const s = chatState(); let n = 0; const by = new Map();
  for (const e of evs) for (const p of pieces(s, e.sessionUpdate ? upd(e, ++n) : e, { ...place, chat: relay.id })) by.set(p.id, p.html);
  let html = trackPage({ place, row, detail, relay, under: askUnder("needs", row, place.repo), acts: "" });
  html = html.replace('<div id="chat" class="chat" data-chat="t41m"></div>', '<div id="chat" class="chat" data-chat="t41m">' + [...by.values()].join("") + "</div>").replace(/<div class="invite" id="nomsg">.*?<\/div>/s, "");
  html = html.replace(/<div class="endrow">.*?<\/form><\/div>/s, "").replace('<span class="mono" id="meta">claude</span>', '<span class="mono" id="meta">claude · terminal t41m</span>').replace(/<script[^>]*><\/script>/g, "").replace(/<meta name="forge-events"[^>]*>/, "");
  if (name === "working") html = html.replace('placeholder="Message claude…"', 'placeholder="Message claude… It is typed into the terminal when this turn ends."');
  const st = ["Working", "Claude is working", "Task 2 of 3: the retry wait"];
  html = html.replace(/(<span class="rtone t-)\w+(">)[^<]*(<\/span><h2>)[^<]*(<\/h2><p>)[^<]*/, (m, a, b, c, d) => a + "work" + b + st[0] + c + st[1] + d + st[2]);
  html = html.replace('<details class="tools live"', '<details class="tools live" open');
  writeFileSync(new URL(name + ".html", OUT), html);
  console.log(name, html.length, [...by.keys()].join(","));
}
const calls = ["Read docs/plans/2026-12-18-retry.md", "Grep retry engine/muster", "Read engine/muster/retry.py", "Bash bash scripts/test-engine.sh tests/test_retry.py", "Read engine/tests/test_retry.py", "Grep backoff engine/muster", "Read docs/learnings.md", "Bash git diff --stat origin/main", "Read engine/AGENTS.md"];
page("working", { state: "working", agentStatus: "working", requests: [], evs: [
  chunk("Write the plan for the retry change.", "user_message_chunk"),
  chunk("I start a reviewer for the plan."),
  tool("p", "Agent Review task 4", "pending"),
  ...calls.map((c, i) => tool(`c:${i + 1}`, `Review task 4 › ${c}`)),
] });

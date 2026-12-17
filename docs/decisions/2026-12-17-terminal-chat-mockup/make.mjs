
import { trackPage, askUnder } from "/Users/jasonrosoff/.herdr/worktrees/forge/feat-design-a-way-to-view-chat-and-interact-c/home/page.js";
import { chatState, pieces } from "/Users/jasonrosoff/.herdr/worktrees/forge/feat-design-a-way-to-view-chat-and-interact-c/home/chat-page.js";
import { writeFileSync, mkdirSync } from "node:fs";
const OUT = "/Users/jasonrosoff/.herdr/worktrees/forge/feat-design-a-way-to-view-chat-and-interact-c/docs/decisions/2026-12-17-terminal-chat-mockup"; mkdirSync(OUT, { recursive: true });
const place = { repo: "/r/forge", track: "/w/fix-retry-backoff", tab: "chat" };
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
  if (name !== "working") html = html.replace('<textarea name="text" rows="2" placeholder="Message claude…">', '<textarea name="text" rows="2" disabled placeholder="A dialog is open in the terminal. Answer it first.">').replace('<button class="pill sm">Stop</button>', '<span class="mono">Stop is off while a dialog is open&nbsp;</span><button class="pill sm" disabled>Stop</button>').replace('<button class="round" title="Send">', '<button class="round" title="Send" disabled>');
  
  const st = name === "working" ? ["Working", "Claude is working", "Task 2 of 3: the retry wait"] : ["Needs you", name === "question" ? "Claude asks a question" : "Claude asks for a permission", "Answer here. The answer goes to the agent in its terminal."];
  html = html.replace(/(<span class="rtone t-)\w+(">)[^<]*(<\/span><h2>)[^<]*(<\/h2><p>)[^<]*/, (m, a, b, c, d) => a + (name === "working" ? "work" : "stop") + b + st[0] + c + st[1] + d + st[2]);
  if (name !== "working") html = html.replace(/(<span class="rp mono">.*?<\/svg>)working/s, "$1waiting for your answer");
  writeFileSync(OUT + "/" + name + ".html", html);
  console.log(name, html.length, [...by.keys()].join(","));
}
const talk = [
  { kind: "notice", text: "Earlier messages are in the terminal." },
  chunk("Make the retry wait 2 s, then 4 s.\nKeep the old test.", "user_message_chunk"),
  chunk("I will change `retry.py` and add one test."),
  tool("a", "Read engine/muster/retry.py", "completed", "read"), tool("b", "Edit engine/muster/retry.py", "completed", "edit"), tool("c", "bash scripts/test-engine.sh tests/test_retry.py"),
  chunk("The test passes. I am running the whole suite now."),
];
page("working", { state: "working", agentStatus: "working", requests: [], evs: [...talk, tool("d", "bash scripts/test-engine.sh", "in_progress")] });
page("asking", { state: "working", agentStatus: "blocked", evs: [...talk, tool("e", "ls build", "completed"), chunk("The build folder is stale. I want to remove it."), { kind: "notice", text: "Claude asks to run a command. Answer at the right." }],
  requests: [{ id: "q1", kind: "permission", tool: "Bash", questions: [{ text: "Allow Bash?" }], choices: [[]], card: { command: "rm -rf build", why: "Remove the stale build folder" } }] });

page("question", { state: "working", agentStatus: "blocked", evs: [...talk, chunk("Two tests use the old wait. I can change them or keep them."), { kind: "notice", text: "Claude asks a question. Answer at the right." }],
  requests: [{ id: "q2", kind: "question", questions: [{ text: "Two old tests expect a 1 s wait. What do I do with them?", hints: ["They then expect 2 s and 4 s.", "They stay and fail until you look."] }], choices: [["Update the tests", "Keep them as they are"]], actions: [] }] });

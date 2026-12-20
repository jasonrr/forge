import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";

const setup = (over = {}, run) => {
  const f = fakeCore({}, run ?? ((cmd) => (cmd === "muster" ? { code: 0, stdout: "Sent." } : {})));
  seed(f);
  const files = f.store.get("forge.muster.").files;
  files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: "waiting", actor: "human", why: "the agent stopped and waits for your message", reply: true,
    state: "running", title: "Full access run", repo: "o/forge", clone: "/r/forge", worktree: "/w/full-x", branch: "feat/full-x", base: "main", ...over });
  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x" }) };
};
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
const musters = (f) => f.calls.filter((c) => c.cmd === "muster");
const home = async (app) => JSON.parse((await app(rq({ path: "/api/home", query: new URLSearchParams("repo=/r/forge") }))).body);
const rowOf = (d) => d.lanes.flatMap((l) => l.rows).find((r) => r.key.startsWith("run::f1:"));
const askOf = async (app) => rowOf(await home(app)).ask?.reply;

test("a run that can take a reply shows a form under its row; one that cannot shows none", async () => {
  const a = setup();
  assert.deepEqual(await askOf(a.app), { card: "f1", expectAsk: "", questions: [] });
  const n = setup({ reply: false });
  assert.equal(await askOf(n.app), undefined);
  const w = setup({ reply: false, replyWhy: "This agent has no inbox. Restart this agent." });
  assert.deepEqual(rowOf(await home(w.app)).ask, { noReply: { card: "f1", why: "This agent has no inbox. Restart this agent." } });
});

test("POST /reply runs muster reply with the text, redirects, and the next page shows the output", async () => {
  const { f, app } = setup();
  const r = await app(POST("/reply", "card=f1&text=go on&expectAsk="));
  assert.equal(r.status, 303);
  assert.equal(r.headers.location, "/");
  const m = musters(f);
  assert.equal(m.length, 1);
  assert.deepEqual(m[0].args, ["reply", "f1", "--text=go on", "--expect-ask="]);
  assert.equal((await home(app)).toasts[0].title, "Sent.");
});

test("a failing command shows as a failure", async () => {
  const { app } = setup({}, (cmd) => (cmd === "muster" ? { code: 1, stderr: "no pane" } : {}));
  await app(POST("/reply", "card=f1&text=hi&expectAsk="));
  const [t] = (await home(app)).toasts;
  assert.ok(t.tone === "stop" && t.sticky === true && t.text.includes("no pane"));
});

test("an empty text runs nothing", async () => {
  const { f, app } = setup();
  await app(POST("/reply", "card=f1&text=%20%20&expectAsk="));
  assert.equal(musters(f).length, 0);
  assert.equal((await home(app)).toasts[0].text, "Type a message first.");
});

test("an unknown card or reply false runs nothing", async () => {
  for (const [over, card] of [[{}, "nope"], [{ reply: false }, "f1"]]) {
    const { f, app } = setup(over);
    await app(POST("/reply", `card=${card}&text=hi&expectAsk=`));
    assert.equal(f.calls.filter((c) => c.cmd === "muster").length, 0);
  }
});

test("a text with markup is one argument and shows as the plain text", async () => {
  const text = 'a <b>"x"</b> --flag';
  const { f, app } = setup({}, (cmd, args) => (cmd === "muster" ? { code: 0, stdout: "Sent: " + args[2] } : {}));
  await app(POST("/reply", new URLSearchParams({ card: "f1", text, expectAsk: "" }).toString()));
  assert.deepEqual(musters(f)[0].args, ["reply", "f1", "--text=" + text, "--expect-ask="]);
  assert.ok((await home(app)).toasts[0].title.includes(text));
});

// #422: a reply goes back to the repository Home showed.
test("a reply keeps its repository, sent or refused", async () => {
  const { app } = setup();
  assert.equal(rowOf(await home(app)).root, "/r/forge");
  assert.equal((await askOf(app)).card, "f1");
  assert.equal((await app(POST("/reply", "card=f1&text=go on&repo=/r/forge&expectAsk="))).headers.location, "/?repo=%2Fr%2Fforge");
  assert.equal((await app(POST("/reply", "card=nope&text=hi&repo=/r/forge"))).headers.location, "/?repo=%2Fr%2Fforge");
});

const CHAT = { id: "s1", agent: "claude", lines: true, interrupt: true };
test("interrupt runs muster interrupt with the session; a run with no chat or no interrupt refuses", async () => {
  const { f, app } = setup({ chat: CHAT });
  await f.core.loadMuster(null, { changed() {} }, true);
  assert.equal((await f.core.interrupt("f1", { session: "s1" })).refused, undefined);
  assert.deepEqual(musters(f)[0].args, ["interrupt", "f1", "--session=s1"]);
  assert.deepEqual((await f.core.interrupt("f1")).done.bad, false);
  assert.deepEqual(musters(f)[1].args, ["interrupt", "f1"]);
  for (const over of [{}, { chat: { ...CHAT, interrupt: false } }]) {
    const b = setup(over); await b.f.core.loadMuster(null, { changed() {} }, true);
    assert.equal((await b.f.core.interrupt("f1")).refused, "That agent cannot be stopped from here now.");
    assert.equal((await b.f.core.interrupt("nope")).refused, "That agent cannot be stopped from here now.");
    assert.equal(musters(b.f).length, 0);
  }
});

test("interrupt refuses a run whose worktree is unavailable", async () => {
  const { f } = setup({ chat: CHAT, worktreePresence: "unavailable" });
  await f.core.loadMuster(null, { changed() {} }, true);
  const r = await f.core.interrupt("f1");
  assert.ok(r.refused && r.refused !== "That agent cannot be stopped from here now.");
  assert.equal(musters(f).length, 0);
});

test("reply takes a session", async () => {
  const { f } = setup({ chat: CHAT });
  await f.core.loadMuster(null, { changed() {} }, true);
  await f.core.reply("f1", "a\nb", { session: "s1" });
  assert.deepEqual(musters(f)[0].args, ["reply", "f1", "--text=a\nb", "--session=s1"]);
});

test("reply takes pictures, with or without a text", async () => {
  const { f } = setup({ chat: CHAT });
  await f.core.loadMuster(null, { changed() {} }, true);
  await f.core.reply("f1", "look", { session: "s1", images: ["/p/a.png"] });
  await f.core.reply("f1", "", { session: "s1", images: ["/p/a.png"] });
  assert.deepEqual(musters(f).map((c) => c.args), [["reply", "f1", "--text=look", "--session=s1", "--image=/p/a.png"], ["reply", "f1", "--text=", "--session=s1", "--image=/p/a.png"]]);
  assert.equal((await f.core.reply("f1", " ", { session: "s1" })).refused, "Type a message first.");
});

test("Home and Track bind every question choice and free text to the shown ask", async () => {
  const { app, f } = setup({ ask: { id: "ask-id", questions: [{ text: "<Color?>", options: ["Blue & green"] }, { text: "Size?", options: ["Small"] }] } });
  f.core.repos[0].data.worktrees.push({ path: "/w/full-x", branch: "feat/full-x", main: false });
  assert.deepEqual(await askOf(app), { card: "f1", expectAsk: "ask-id", questions: [{ text: "<Color?>", options: ["Blue & green"] }, { text: "Size?", options: ["Small"] }] });
  const track = JSON.parse((await app(rq({ path: "/api/track", query: new URLSearchParams("repo=/r/forge&path=/w/full-x") }))).body);
  assert.deepEqual(track.rail.ask.reply, await askOf(app)); // the Track page's form is the one of the row
  for (const token of ["old", ""]) await app(POST("/reply", `card=f1&text=Small&expectAsk=${token}`));
  assert.equal(musters(f).length, 0);
  await app(POST("/reply", "card=f1&text=Size%3F+Small&expectAsk=ask-id"));
  assert.deepEqual(musters(f)[0].args, ["reply", "f1", "--text=Size? Small", "--expect-ask=ask-id"]);
});

test("a multi-question form sends all choices in one contextual reply", async () => {
  const { app, f } = setup({ ask: { id: "ask-id", questions: [{ text: "Color?", options: ["Red", "Blue"] }, { text: "Size?", options: ["Small"] }] } });
  assert.deepEqual((await askOf(app)).questions.map((q) => q.text), ["Color?", "Size?"]); // one ask, so one form
  await app(POST("/reply", "card=f1&expectAsk=ask-id&q0=1"));
  await app(POST("/reply", "card=f1&expectAsk=ask-id&q0=1&q1=99"));
  await app(POST("/reply", "card=f1&expectAsk=ask-id&q0=0&q0=1"));
  assert.equal(musters(f).length, 0);
  await app(POST("/reply", "card=f1&expectAsk=ask-id&q0=1&q1=0"));
  assert.deepEqual(musters(f).map(({ args }) => args), [["reply", "f1", "--text=Color? Blue\nSize? Small", "--expect-ask=ask-id"]]);
});

test("an ordinary Reply posts an explicit expectation of no question", async () => {
  const { app, f } = setup();
  assert.equal((await askOf(app)).expectAsk, "");
  await app(POST("/reply", "card=f1&text=an old form"));
  assert.equal(musters(f).length, 0);
  await app(POST("/reply", "card=f1&text=go on&expectAsk="));
  assert.deepEqual(musters(f)[0].args, ["reply", "f1", "--text=go on", "--expect-ask="]);
});

test("a multi-question form supports a question with no choices", async () => {
  const { app, f } = setup({ ask: { id: "ask-id", questions: [{ text: "Color?", options: ["Blue"] }, { text: "Why?", options: [] }] } });
  assert.deepEqual((await askOf(app)).questions[1], { text: "Why?", options: [] });
  await app(POST("/reply", "card=f1&expectAsk=ask-id&q0=0&q1=The+sky"));
  assert.deepEqual(musters(f)[0].args, ["reply", "f1", "--text=Color? Blue\nWhy? The sky", "--expect-ask=ask-id"]);
});

test("a question found on refresh blocks a generic Reply", async () => {
  const { app, f } = setup();
  await app(rq());
  f.core.loadMuster = async () => {
    f.store.get("forge.muster.").files.runs.find(({ card }) => card === "f1").ask = {
      id: "new-ask", questions: [{ text: "Color?", options: ["Blue"] }],
    };
    return true;
  };
  await app(POST("/reply", "card=f1&text=go on&expectAsk="));
  assert.equal(musters(f).length, 0);
  assert.match((await home(app)).toasts[0].text, /^The question changed\./);
});

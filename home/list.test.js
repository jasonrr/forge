// The list views: the rules of a row (logic.js) and what the components draw (views.js).
import { test } from "node:test";
import assert from "node:assert/strict";
import { doing, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, startOff, screenOf, talliesOf, rowsOf } from "./app/logic.js";
import { ICONS } from "./app/icons.js";
import { askFor, CSS } from "./page.js";
import { ListRow, Icon, Markdown } from "./app/views.js";
import { html } from "./vendor/htm-preact.mjs";

const T = (group, sub = null, over = {}) => ({ repo: { root: "/r/a", label: "a", icon: "hammer" }, branch: "feat/x", status: { group, sub }, title: "X", line: "it waits", phase: null, plan: null, issue: null, runs: { where: null, model: null }, pr: null, last: null, activity: null, ...over });
const ROW = (t, over = {}) => ({ key: "run::x", lane: "needs", root: "/r/a", title: "X", href: "/track?repo=%2Fr%2Fa&path=%2Fw%2Fx", url: null, urlLabel: "Open on GitHub", dense: false, ref: "", meta: "", icon: "circle", tone: null, card: { tone: "you", label: "Needs you", text: "", facts: [] }, deliveries: [], acts: [], ask: null, t, ...over });
const Q = (over = {}) => ({ id: "q1", kind: "build", caption: "Review", tool: null, note: null, permission: null, typed: null, cleanup: null, questions: [{ html: "<p>Go?</p>", multi: false, choices: [{ label: "Merge", hint: "", rec: true, disabled: false, ...((over.kind ?? "build") === "build" ? { merge: true } : {}) }, { label: "Send back", hint: "", rec: false, disabled: false }] }], ...over });
const NEXT = { label: "Start", post: "/next", fields: { key: "k", repo: "/r/a", step: "Start" }, pick: true }, STOP = { label: "Stop", post: "/stop", fields: { card: "c" }, nokey: true };

test("buttonOf: a tap that needs no reading is the button itself, and the rest stands behind it", () => {
  const of = (sub, over) => { const { button: b, more } = buttonOf(ROW(T("needs", sub), over), "/r/a"); return [b?.kind ?? null, b?.label ?? null, more]; };
  assert.deepEqual(buttonOf(ROW(T("needs", "merge"), { ask: { requests: [Q()] } }), "/r/a"), { button: { kind: "post", label: "Merge", action: "/answer", fields: { id: "q1", repo: "/r/a" }, name: "pick", value: "Merge" }, more: true });
  const off = Q(); off.questions[0].choices[0].disabled = true;
  assert.deepEqual(of("merge", { ask: { requests: [off] } }), ["open", "Answer…", false]); // the choice that is recommended cannot run now
  const release = Q({ kind: "question", questions: [{ html: "x", multi: false, choices: [{ label: "Release now", rec: false, disabled: false, href: "http://127.0.0.1:8803/release?id=q1" }, { label: "Don't release", disabled: false }] }] });
  assert.deepEqual(buttonOf(ROW(T("needs", "release"), { ask: { requests: [release] } })).button, { kind: "link", label: "Release now", href: "http://127.0.0.1:8803/release?id=q1" }); // the release code is asked on its own page
  assert.deepEqual(of("review", { ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), ["link", "Review", true]);
  assert.equal(buttonOf(ROW(T("needs", "review"))).button.href, "/track?repo=%2Fr%2Fa&path=%2Fw%2Fx&tab=pr");
});

test("buttonOf: of the server's own requests, only a recommended merge acts at once; each other recommendation is read first", () => {
  const LABEL = { merge: "Merge PR #7", "send-back": "Send back with this feedback", nothing: "Leave PR open", approve: "Approve the design", revise: "Send back…" };
  const ask = (kind, actions, recommended, over = {}) => askFor("needs", { requests: [{ id: "q1", kind, questions: [{ text: "Go?" }], actions, recommended, choices: [actions.map((a) => LABEL[a])], ...over }] }, "/r/a", "http://rel");
  const of = (a) => { const { button: b } = buttonOf(ROW(T("needs", "merge"), { ask: a }), "/r/a"); return [b.kind, b.label, b.value ?? null]; }, BUILD = ["merge", "send-back", "nothing"];
  assert.deepEqual(ask("build", BUILD, "merge").requests[0].questions[0].choices.map((c) => c.merge ?? "no key"), [true, "no key", "no key"]);
  assert.ok(ask("design", ["merge", "revise"], "merge").requests[0].questions[0].choices.every((c) => !("merge" in c))); // only a build request merges
  assert.deepEqual(of(ask("build", BUILD, "merge")), ["post", "Merge", "Merge PR #7"]); // the PR column names the pull request
  assert.equal(doing("Merge"), "Merging…");
  assert.deepEqual(of(ask("build", ["send-back", "merge", "nothing"], "send-back")), ["open", "Answer…", null]); // the person has not seen the feedback
  assert.deepEqual(of(ask("build", BUILD, "nothing")), ["open", "Answer…", null]);
  assert.deepEqual(of(ask("build", BUILD, null)), ["open", "Answer…", null]);
  assert.deepEqual(of(ask("build", BUILD, "merge", { unready: { label: "Merge PR #7", why: "CI runs" } })), ["open", "Answer…", null]);
  assert.deepEqual(of(ask("design", ["approve", "revise"], "approve")), ["open", "Answer…", null]);
  const release = (choices) => ask("question", [], null, { choices: [choices], release: { branch: "production" } });
  assert.deepEqual(of(release(["Release now", "Don't release"])), ["link", "Release now", null]);
  assert.deepEqual(of(release(["Roll back", "Record it", "Dismiss it"])), ["open", "Answer…", null]); // what went wrong is read first
});

test("buttonOf: a question or a command is read before it is answered, so its button opens the row", () => {
  const of = (ask, over = {}) => { const { button: b, more } = buttonOf(ROW(T("needs", "answer"), { ask, ...over }), "/r/a"); return [b?.kind, b?.label, more]; };
  assert.deepEqual(of({ requests: [Q({ kind: "question" })] }), ["open", "Answer…", false]);
  assert.deepEqual(of({ requests: [Q(), Q({ id: "q2" })] }), ["open", "Answer…", false]);
  assert.deepEqual(of({ requests: [Q({ kind: "cleanup" })] }), ["open", "Answer…", false]);
  assert.deepEqual(of({ requests: [Q({ kind: "permission", permission: { command: "rm x", why: null }, questions: [] })] }), ["open", "Allow…", false]);
  assert.deepEqual(of({ approve: { card: "c", id: "s1", text: "ls" } }), ["open", "Allow…", false]);
  assert.deepEqual(of({ reply: { card: "c", expectAsk: "a1", questions: [{ text: "A?", options: [] }] } }), ["open", "Answer…", false]);
  assert.deepEqual(of({ reply: { card: "c", expectAsk: "", questions: [] } }, { acts: [NEXT] }), ["open", "Reply", false]);
  assert.deepEqual(of({ noReply: { card: "c", why: "Its session ended." } }), ["off", "Reply", true]);
  assert.deepEqual(of(null, { acts: [{ label: "Done", post: "/activated", fields: {}, nokey: true }] }), ["open", "Open", false]); // never the button that Enter must not press
});

test("buttonOf: a row that nobody waits for has its next step or none, and Stop, Archive, Try again and a Reply stand behind it", () => {
  const of = (group, over) => { const { button: b, more } = buttonOf(ROW(T(group), over), "/r/a"); return [b?.kind ?? null, b?.label ?? null, more]; };
  assert.deepEqual(of("idle", { acts: [NEXT] }), ["post", "Start", true]); // more: the agent menu
  assert.deepEqual(buttonOf(ROW(T("idle"), { acts: [{ label: "Open agent", focus: { key: "k", repo: "/q" } }] }), "/r/a").button, { kind: "post", label: "Open agent", action: "/focus", fields: { key: "k", repo: "/q" } });
  assert.deepEqual(of("idle", { acts: [{ label: "Start", cls: "btn", href: "/start?issue=7" }] }), ["link", "Start", false]);
  assert.deepEqual(of("work", { acts: [STOP], ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), [null, null, true]);
  assert.deepEqual(of("work", { acts: [{ label: "Started", done: true }] }), [null, null, false]);
  assert.deepEqual(of("stuck", { acts: [{ label: "Try again", post: "/retry", fields: {} }, { label: "Archive", post: "/archive", fields: {} }] }), ["open", "Open", false]);
  assert.deepEqual(of("work", { deliveries: ["Not delivered"] }), [null, null, true]);
});

test("a row's small texts: the phase in one word, where it runs, and how long ago", () => {
  assert.deepEqual(["Designing", "Planning", "Building", "Debugging", "Reviewing", "Merging", "Merged", "Release", "Live"].map((word) => phaseWord({ at: 0, word })), ["Design", "Plan", "Build", "Debug", "Review", "Merge", "Merged", "Release", "Live"]);
  assert.equal(phaseWord(null), "");
  assert.deepEqual([whereOf({ runs: { where: "forge", model: "opus" } }), whereOf({ runs: { where: null, model: null } })], [{ place: "Forge", model: "opus" }, { place: "", model: "" }]);
  const now = 1e12, min = 60000;
  assert.deepEqual([null, now, now - 59 * min, now - 60 * min, now - 23 * 60 * min, now - 49 * 60 * min].map((t) => ago(t, now)), ["", "now", "59m", "1h", "23h", "2d"]);
});

test("traceOf: 24 buckets as bars, a cross for a failed tool, a tick for a commit, yellow where the run waited; no activity is a quiet line", () => {
  const zero = () => Array(24).fill(0), a = { step: 300, end: 0, tools: zero(), failed: zero(), waiting: zero(), commits: zero() }, count = (t, k) => (Object.fromEntries(t.paths)[k]?.match(/M/g) ?? []).length;
  const none = traceOf(null);
  assert.deepEqual([none.width, none.paths.map(([k]) => k), count(none, "base")], [72, ["base"], 24]);
  a.tools[4] = 9; a.tools[6] = 1; a.failed[4] = 1; a.commits[6] = 2; a.waiting[7] = 300; a.waiting[8] = 300; a.waiting[9] = 20;
  const one = traceOf(a), two = traceOf(a, 2);
  assert.deepEqual(["base", "work", "quiet", "wait", "failed", "commit"].map((k) => count(one, k)), [4, 2, 16, 1, 2, 1]); // a cross is two strokes
  assert.deepEqual([two.width, count(two, "work"), count(two, "wait")], [144, 4, 1]);
  for (const [, d] of [...one.paths, ...two.paths]) assert.doesNotMatch(d, /NaN|undefined/);
});

const HOME = (rows, over = {}) => ({ loaded: true, countKnown: !over.engineDown, engineDown: false, up: true, here: { root: "/r/a", name: "a" }, repos: [{ root: "/r/a", label: "a", icon: "hammer" }, { root: "/r/b", label: "b", icon: "leaf" }], links: [], warns: [], picks: {}, refreshing: false, codeChanged: false, lanes: [{ key: "needs", rows }], ...over });
const AT = { view: "home", repo: null, group: "repo", needs: false };

test("the groups: by status in the page's order, by repository with what needs the person first, and a row with no repository of Home's is never lost", () => {
  const make = (key, group, sub, over) => ROW(T(group, sub, over), { key }), rows = [make("w", "work"), make("rel", "needs", "release"), make("s", "stuck"), make("i", "idle"), make("a", "needs", "answer"), make("v", "wrap"), make("lost", "needs", "other", { repo: null }), make("else", "work", null, { repo: { root: null, label: "far", icon: "box" } })], home = HOME(rows);
  const by = (over) => screenOf({ ...AT, ...over }, { home }).groups.map((g) => [g.label, g.rows.map((r) => r.key).join(" ")]);
  assert.deepEqual(by({ group: "status" }), [["Answer", "a"], ["Release", "rel"], ["Other", "lost"], ["Stuck", "s"], ["Wrapping up", "v"], ["Working", "w else"], ["Idle", "i"]]);
  assert.deepEqual(by({}), [["a", "a rel s v w i"], ["b", ""], ["No repo", "lost"], ["far", "else"]]);
  assert.deepEqual(by({ needs: true }), [["a", "a rel s"], ["No repo", "lost"]]);
  assert.deepEqual(by({ repo: "/r/a", group: "status", needs: true }).map(([l]) => l), ["Answer", "Release", "Stuck"]);
  assert.deepEqual([talliesOf(home), talliesOf(home, "/r/a"), rowsOf(home, "home").length], [{ needs: 4, working: 3 }, { needs: 3, working: 2 }, 8]);
  for (const r of rows) if (iconOf(r)) assert.ok(iconOf(r) in ICONS, iconOf(r));
});

test("startOff: Start work is off with its reason when there is nothing to start in, or no place can open an agent; an engine that does not answer turns nothing off", () => {
  const off = [{ key: "terminal", off: "No window." }, { key: "forge", off: "Relay is off." }];
  assert.equal(startOff(HOME([])), null);
  assert.equal(startOff(HOME([], { engineDown: true })), null); // a Full access start needs no engine
  assert.equal(startOff(HOME([], { repos: [] })), "No repo to start work in");
  assert.equal(startOff(null), "Home has not loaded yet");
  assert.equal(startOff(HOME([], { up: false })), null); // the places are not read yet
  assert.equal(startOff(HOME([], { up: false }), [off[0], { key: "forge", off: null }]), null);
  assert.equal(startOff(HOME([], { up: false }), off), "No window. Relay is off.");
});

// A vnode tree opened with plain calls: the components of the lists use no hook. Each node: { tag, key, props, kids }, or a text.
const nodes = (v) => (v == null || typeof v === "boolean" ? [] : Array.isArray(v) ? v.flatMap(nodes) : typeof v !== "object" ? [String(v)]
  : typeof v.type === "function" ? nodes(v.type(v.props)).map((n) => (v.type === Icon || v.type === Markdown ? { ...n, html: true } : n)) : [{ tag: v.type, key: v.key, props: v.props, kids: nodes(v.props.children) }]);
const walk = (list) => list.flatMap((n) => (typeof n === "string" ? [] : [n, ...walk(n.kids)])), all = (v) => walk(nodes(v)), txt = (n) => (typeof n === "string" ? n : n.kids.map(txt).join(""));
const has = (n, c) => String(n.props.class ?? "").split(" ").includes(c), one = (list, c) => { const found = list.filter((n) => has(n, c)); assert.equal(found.length, 1, c); return found[0]; };
const fields = (form) => Object.fromEntries(walk(form.kids).filter((n) => n.tag === "input" && n.props.type === "hidden").map((n) => [n.props.name, n.props.value]));
const draw = (row, props = {}) => all(html`<${ListRow} row=${row} repo="/r/a" now=${1e12} ...${props} />`);

test("ListRow: the facts of a track in their columns", () => {
  const t = T("work", null, { phase: { at: 2, word: "Building" }, plan: { done: 4, total: 7 }, issue: 105, runs: { where: "terminal", model: null }, pr: { number: 846, draft: true, checks: "failed" }, last: 1e12 - 22 * 60000, line: "Writing the guard\nmore" });
  const list = draw(ROW(t, { url: "https://github.com/o/a/pull/846", ask: { reply: { card: "c", expectAsk: "", questions: [] } } }));
  assert.deepEqual([list[0].tag, list[0].props["data-row"], list[0].props["data-lane"]], ["li", "run::x", "needs"]);
  assert.deepEqual(["htt", "hbr", "hnt", "hpw", "hpn", "k-is", "k-ru", "k-pr", "k-la"].map((c) => txt(one(list, c)).trim()), ["X", "feat/x", "Writing the guard", "Build", "4/7", "#105", "Terminal", "#846 draft", "22m"]);
  assert.deepEqual([one(list, "htt").props.href, one(list, "k-pr").props.href, one(list, "k-pr").props.target, one(list, "k-pr").props.rel], ["/track?repo=%2Fr%2Fa&path=%2Fw%2Fx", "https://github.com/o/a/pull/846", "_blank", "noreferrer"]);
  assert.deepEqual(one(list, "hph").kids.map((i) => i.props.class), ["dn", "dn", "now g-work", null, null, null]);
  assert.equal(one(list, "hph").props["aria-label"], "Building");
  assert.ok(!list.some((n) => "style" in n.props)); // the CSP
  const bare = draw(ROW(T("idle", null, { line: "" }), { href: null })); // nothing known: empty cells in the same columns
  assert.deepEqual(["hpw", "hpn", "k-is", "k-ru", "k-pr", "k-la"].map((c) => txt(one(bare, c)).trim()), ["", "", "", "", "", ""]);
  assert.equal(one(bare, "htt").tag, "span");
  assert.equal(one(bare, "hac").props["aria-label"], "No activity in the last 2 hours");
});

test("ListRow: a long label is whole in its title, the Review link stays in an open row, and draft checks are said in words", () => {
  const review = ROW(T("needs", "review", { pr: { number: 846, draft: true, checks: "failed" } }));
  const link = (props) => draw(review, props).filter((n) => "data-do" in n.props).map((n) => [n.tag, txt(n), n.props.title]);
  assert.deepEqual([link(), link({ open: true })], [[["a", "Review", "Review"]], [["a", "Review", "Review"]]]);
  assert.equal(one(draw(ROW(T("needs", "merge"), { ask: { requests: [Q({ questions: [{ html: "", multi: false, choices: [{ label: "Merge PR #7", rec: true, merge: true }] }] })] } })), "hb").props.title, "Merge PR #7");
  const word = (pr) => { const i = walk(one(draw(ROW(T("work", null, { pr }))), "k-pr").kids).find((n) => n.tag === "i"); return [txt(i), i.props.title ?? null]; };
  assert.deepEqual(["failed", "running", "passed", null].map((checks) => word({ number: 1, draft: true, checks })), [["draft", "draft, checks failed"], ["draft", "draft, checks running"], ["draft", "draft, checks passed"], ["draft", null]]);
  assert.deepEqual(word({ number: 1, draft: false, checks: "failed" }), ["failed", null]);
});

test("ListRow: the pull request is also a link in the quiet line, for the widths where its column goes", () => {
  const list = draw(ROW(T("work", null, { pr: { number: 846, draft: true, checks: null } }), { url: "https://github.com/o/a/pull/846" })), quiet = one(walk(one(list, "hsb").kids), "hpl");
  assert.deepEqual([quiet.tag, quiet.props.href, quiet.props.target, quiet.props.rel, txt(quiet)], ["a", "https://github.com/o/a/pull/846", "_blank", "noreferrer", "#846 draft"]);
  assert.ok(!draw(ROW(T("work"))).some((n) => has(n, "hpl")));
  // Each rule that hides the column shows the link, and the phone has the column's own link in its last line.
  for (const [rule] of CSS.matchAll(/@container hlist[^{]*\{(?:[^{}]*\{[^}]*\})*\}/g)) assert.equal(/\.k-pr\{display:none\}/.test(rule), rule.includes(".hpl{display:inline}"), rule.slice(0, 60));
  assert.match(CSS, /\.hrow \.k-pr\{display:block\}/);
});

test("ListRow: an answer that did not arrive is said on the closed row, in its quiet line", () => {
  for (const status of [false, true]) {
    const said = one(walk(one(draw(ROW(T("needs", "answer"), { deliveries: ["Answer delivery failed · its session ended"] }), { status }), "hsb").kids), "hdl");
    assert.deepEqual([txt(said), said.props.title, said.kids[0].tag], ["Answer delivery failed · its session ended", "Answer delivery failed · its session ended", "svg"]);
  }
  assert.ok(!draw(ROW(T("needs", "answer"))).some((n) => has(n, "hdl")));
});

test("ListRow: an opened row with a Reply shows its box at once and names its part, which main.js gives the focus", () => {
  const open = draw(ROW(T("needs", "answer"), { ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), { open: true }), part = one(open, "hopen");
  assert.deepEqual([part.props.tabindex, part.props.role, part.props["aria-label"]], ["-1", "group", "More for X"]);
  assert.equal(open.find((n) => n.tag === "details").props.open, true);
  assert.ok(!open.some((n) => "autofocus" in n.props));
});

test("ListRow: by status it names its repository; by repository it has the picture of its status", () => {
  const row = ROW(T("needs", "merge"));
  assert.equal(txt(one(draw(row, { status: true }), "hrn")), "a");
  const own = draw(row);
  assert.ok(!own.some((n) => has(n, "hrn")) && one(own, "hgl").tag === "svg");
  assert.equal(one(draw(row, { status: true }), "hgl").tag, "span");
  for (const g of ["work", "idle"]) assert.equal(one(draw(ROW(T(g))), "hgl").tag, "span", g);
});

test("ListRow: one button, with the fields its form has today; the rest is in the open part, today's Ask and Acts, and then the button is not drawn twice", () => {
  const row = ROW(T("needs", "merge"), { ask: { requests: [Q({ typed: "or type what to change" })] }, acts: [STOP], deliveries: ["Not delivered"] });
  const shut = draw(row), form = shut.filter((n) => n.tag === "form");
  assert.deepEqual(form.map((f) => [f.props.method, f.props.action, fields(f)]), [["post", "/answer", { id: "q1", repo: "/r/a" }]]);
  const b = shut.filter((n) => "data-do" in n.props);
  assert.deepEqual(b.map((n) => [n.props.class, n.props.name, n.props.value, txt(n)]), [["hb pri", "pick", "Merge", "Merge"]]);
  assert.deepEqual(shut.filter((n) => "data-open" in n.props).map((n) => [n.props.class, n.props["data-open"], n.props["aria-expanded"], n.props["aria-label"]]), [["hmore", "run::x", "false", "More for X"]]);
  const open = draw(row, { open: true });
  assert.ok(!open.some((n) => "data-do" in n.props));
  assert.deepEqual(open.filter((n) => n.tag === "form").map((f) => f.props.action), ["/answer", "/answer", "/stop"]);
  assert.deepEqual(open.filter((n) => n.props.name === "pick").map((n) => n.props.value), ["Merge", "Send back"]);
  assert.ok(open.some((n) => has(n, "note") && txt(n) === "Not delivered"));
  assert.equal(open.find((n) => n.props["data-open"]).props["aria-expanded"], "true");
});

test("ListRow: Answer… opens the row and posts nothing; a Reply that cannot run is drawn off with its reason; a stuck row's key is not yellow", () => {
  const ask = draw(ROW(T("needs", "answer"), { ask: { requests: [Q({ kind: "question" })] } })), b = one(ask, "hb");
  assert.deepEqual([b.tag, b.props.type, b.props.class, b.props["data-open"], txt(b)], ["button", "button", "hb pri", "run::x", "Answer…"]);
  assert.ok(!ask.some((n) => n.tag === "form" || has(n, "hmore")));
  const off = one(draw(ROW(T("needs", "answer"), { ask: { noReply: { card: "c", why: "Its session ended." } } })), "hb");
  assert.deepEqual([off.props.disabled, off.props.title, "data-do" in off.props], [true, "Its session ended.", false]);
  assert.equal(one(draw(ROW(T("stuck"), { ask: { reply: { card: "c", expectAsk: "", questions: [] } } })), "hb").props.class, "hb key");
  const deny = draw(ROW(T("needs", "answer"), { ask: { approve: { card: "c", id: "s1", text: "ls" } } }), { open: true }).filter((n) => n.props.name === "act").map((n) => n.props.value);
  assert.deepEqual(deny, ["deny", "allow"]); // Enter in the reason box presses Deny
});

test("ListRow: a problem's open part has its text and its steps, and its line only once", () => {
  const card = { tone: "you", label: "Needs you", text: null, facts: [], parts: [{ label: null, html: "<p>Merged.</p>" }, { label: "Steps", html: "<p>restart</p>" }] };
  const list = draw(ROW(T("needs", "other"), { card, acts: [{ label: "Done", post: "/activated", fields: { card: "p" }, nokey: true }] }), { open: true });
  assert.ok(list.some((n) => has(n, "hand")) && !list.some((n) => n.tag === "p" && n.props.class === "why"));
  assert.deepEqual(list.filter((n) => n.tag === "form").map((f) => f.props.action), ["/activated"]);
  for (const n of list) if ("dangerouslySetInnerHTML" in n.props) assert.ok(n.html, n.tag);
});

test("the pictures of the states use only classes that home.css has, and no style of their own", () => {
  for (const [name, svg] of Object.entries(ICONS)) { assert.doesNotMatch(svg, /style=/, name); for (const [, c] of svg.matchAll(/class="([^"]+)"/g)) for (const k of c.split(" ")) assert.ok(CSS.includes("." + k), name + " " + k); }
});

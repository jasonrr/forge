// The list views: the rules of a row (logic.js) and what the components draw (views.js).
import { test } from "node:test";
import assert from "node:assert/strict";
import { doing, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, startOff, NOWHERE, screenOf, countOf, filtersOf, talliesOf, rowsOf, floorOf, PHASES, rowAt, needsSay, machineSays } from "./app/logic.js";
import { ICONS } from "./app/icons.js";
import { askFor, CSS, reqOf } from "./page.js";
import { ListRow, Lists, Icon, Markdown } from "./app/views.js";
import { html } from "./vendor/htm-preact.mjs";
import { makeMachines } from "./machines.js";

const T = (group, sub = null, over = {}) => ({ repo: { root: "/r/a", label: "a", icon: "hammer" }, branch: "feat/x", status: { group, sub }, title: "X", line: "it waits", phase: null, plan: null, issue: null, runs: { where: null, model: null }, pr: null, last: null, activity: null, ...over });
const ROW = (t, over = {}) => ({ key: "run::x", lane: "needs", root: "/r/a", title: "X", href: "/track?repo=%2Fr%2Fa&path=%2Fw%2Fx", url: null, urlLabel: "Open on GitHub", card: null, deliveries: [], acts: [], ask: null, t, ...over });
const Q = (over = {}) => ({ id: "q1", kind: "build", caption: "Review", tool: null, note: null, permission: null, typed: null, cleanup: null, questions: [{ html: "<p>Go?</p>", multi: false, choices: [{ label: "Merge", hint: "", rec: true, disabled: false, ...((over.kind ?? "build") === "build" ? { merge: true } : {}) }, { label: "Send back", hint: "", rec: false, disabled: false }] }], ...over });
const NEXT = { label: "Start", post: "/next", fields: { key: "k", repo: "/r/a", step: "Start" }, pick: true }, STOP = { label: "Stop", post: "/stop", fields: { card: "c" }, nokey: true };

test("buttonOf: a tap that needs no reading is the button itself, and the rest stands behind it", () => {
  const of = (sub, over) => { const { button: b, more } = buttonOf(ROW(T("needs", sub), over), "/r/a"); return [b?.kind ?? null, b?.label ?? null, more]; };
  assert.deepEqual(buttonOf(ROW(T("needs", "merge"), { ask: { requests: [Q()] } }), "/r/a"), { button: { kind: "post", label: "Merge", action: "/answer", fields: { id: "q1", repo: "/r/a" }, name: "pick", value: "Merge" }, more: true });
  const off = Q(); off.questions[0].choices[0].disabled = true;
  assert.deepEqual(of("merge", { ask: { requests: [off] } }), ["open", "Answer…", false]); // the choice that is recommended cannot run now
  const release = Q({ kind: "question", questions: [{ html: "x", multi: false, choices: [{ label: "Release now", rec: false, disabled: false, href: "http://127.0.0.1:8803/release?id=q1" }, { label: "Don't release", disabled: false }] }] });
  assert.deepEqual(buttonOf(ROW(T("needs", "release"), { ask: { requests: [release] } })).button, { kind: "link", label: "Release now", href: "http://127.0.0.1:8803/release?id=q1" }); // the release code is asked on its own page
  assert.deepEqual(of("review", { ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), ["link", "Review PR", true]);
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
  assert.deepEqual(of({ reply: { card: "c", expectAsk: "", questions: [] } }, { acts: [NEXT] }), ["open", "Reply…", false]);
  assert.deepEqual(of({ noReply: { card: "c", why: "Its session ended." } }), ["off", "Reply", true]);
  assert.deepEqual(of(null, { acts: [{ label: "Done", post: "/activated", fields: {}, nokey: true }] }), ["open", "Details…", false]); // never the button that Enter must not press
});

test("buttonOf: a row that nobody waits for has its next step or none, and Stop, Archive, Try again and a Reply stand behind it", () => {
  const of = (group, over) => { const { button: b, more } = buttonOf(ROW(T(group), over), "/r/a"); return [b?.kind ?? null, b?.label ?? null, more]; };
  assert.deepEqual(of("idle", { acts: [NEXT] }), ["post", "Start", true]); // more: the agent menu
  assert.deepEqual(buttonOf(ROW(T("idle"), { acts: [{ label: "Open agent", focus: { key: "k", repo: "/q" } }] }), "/r/a").button, { kind: "post", label: "Open agent", action: "/focus", fields: { key: "k", repo: "/q" } });
  assert.deepEqual(of("idle", { acts: [{ label: "Start", cls: "btn", href: "/start?issue=7" }] }), ["link", "Start", false]);
  assert.deepEqual(of("work", { acts: [STOP], ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), [null, null, true]);
  assert.deepEqual(of("work", { acts: [{ label: "Started", done: true }] }), [null, null, false]);
  assert.deepEqual(of("idle", { acts: [{ label: "Start", off: "No window." }] }), ["off", "Start", true]); // the open part says why
  assert.deepEqual(of("stuck", { acts: [{ label: "Try again", post: "/retry", fields: {} }, { label: "Archive", post: "/archive", fields: {} }] }), ["open", "Details…", false]);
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
  const none = traceOf(null); // the newest bucket's bars are a path of their own, "now": they grow in (motion.js)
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

test("with no repository here and work of another machine, the filters, the search and Group are there; a total that is not known is not said", () => {
  const list = page({}, { home: farHome([FAR("work", { lane: "flight" })], {}, { repos: [] }) });
  assert.deepEqual([list.filter((n) => has(n, "hfilter")).length, list.filter((n) => has(n, "hsearch")).length, list.filter((n) => n.props["data-flip"] === "Group").length], [1, 1, 1]);
  const total = (over) => page({ view: "done" }, { home: farHome([FAR("done", { lane: "done" })], { why: "x." }, over) }).filter((n) => has(n, "hresult")).map(txt);
  assert.deepEqual(total(), ["1 of 1+ tracks"]); // "1 of " is hidden with no filter
  assert.deepEqual(total({ countKnown: false, warns: ["gh failed"] }), []);
});

test("the switch List or Floor is there when only another machine has rows: a Floor always has its way back", () => {
  const row = { ...ROW(T("work"), { key: "@x a", lane: "flight" }), machine: "mini", old: false, acts: [], href: "https://mini.example/track?path=%2Fw" }, home = HOME([], { repos: [], machines: [{ name: "mini", why: null, note: null, reading: false, old: false, at: null, rows: [row] }] });
  const list = all(html`<${Lists} at=${{ ...AT, shape: "floor" }} home=${home} width=${1600} />`);
  assert.deepEqual([list.filter((n) => has(n, "floor")).length, list.filter((n) => n.props["data-flip"] === "View").length], [1, 1]);
});

test("startOff: Start work is off with its reason when there is nothing to start in, or no place can open an agent; an engine that does not answer turns nothing off", () => {
  assert.equal(startOff(HOME([])), null);
  assert.equal(startOff(HOME([], { engineDown: true })), null); // a Full access start needs no engine
  assert.equal(startOff(HOME([], { repos: [] })), "No repo to start work in");
  assert.equal(startOff(null), "Home has not loaded yet");
  assert.equal(startOff(HOME([], { up: false })), NOWHERE); // up: any place can open an agent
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
  assert.equal(txt(one(list, "hstatus")), "Working");
  assert.equal(txt(one(draw(ROW(T("work", null, { plan: { done: 0, total: 3 } }))), "hpn")), "0/3");
  assert.ok(!list.some((n) => "style" in n.props)); // the CSP
  const bare = draw(ROW(T("idle", null, { line: "" }), { href: null })); // nothing known: empty cells in the same columns
  assert.equal(txt(one(bare, "hstatus")), "Idle");
  assert.deepEqual(["hpw", "hpn", "k-is", "k-ru", "k-pr", "k-la"].map((c) => txt(one(bare, c)).trim()), ["", "", "", "", "", ""]);
  assert.equal(one(bare, "htt").tag, "span");
  assert.equal(one(bare, "hac").props["aria-label"], "No activity in the last 2 hours");
});

test("ListRow: a long label is whole in its title, the Review link stays in an open row, and draft checks are said in words", () => {
  const review = ROW(T("needs", "review", { pr: { number: 846, draft: true, checks: "failed" } }));
  const link = (props) => draw(review, props).filter((n) => "data-do" in n.props).map((n) => [n.tag, txt(n), n.props.title]);
  assert.deepEqual([link(), link({ open: true })], [[["a", "Review PR", "Review PR"]], [["a", "Review PR", "Review PR"]]]);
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
  assert.deepEqual(shut.filter((n) => "data-open" in n.props).map((n) => [n.props.class, n.props["data-open"], n.props["aria-expanded"], n.props["aria-label"]]), [["hmore hstatus", "run::x", "false", "Needs you, More for X"]]);
  assert.equal(txt(one(shut, "hmore")), "Needs you");
  const open = draw(row, { open: true });
  assert.ok(!open.some((n) => "data-do" in n.props));
  assert.deepEqual(open.filter((n) => n.tag === "form").map((f) => f.props.action), ["/answer", "/answer", "/stop"]);
  assert.deepEqual(open.filter((n) => n.props.name === "pick").map((n) => n.props.value), ["Merge", "Send back"]);
  assert.ok(open.some((n) => has(n, "note") && txt(n) === "Not delivered"));
  assert.equal(open.find((n) => n.props["data-open"]).props["aria-expanded"], "true");
});

test("a button whose place is down is drawn disabled with its reason: in the row, and as words in the open part", () => {
  const why = "No Herdr window is open on this machine.", row = ROW(T("idle"), { acts: [{ label: "Start", off: why }, { label: "Pause → issue", off: why }] });
  assert.deepEqual(draw(row).filter((n) => n.tag === "button" && n.props.disabled).map((n) => [txt(n), n.props.title, "data-do" in n.props]), [["Start", why, false]]);
  const open = draw(row, { open: true });
  assert.deepEqual(open.filter((n) => n.tag === "button" && n.props.disabled).map((n) => [txt(n), n.props.title]), [["Start", why], ["Pause → issue", why]]);
  assert.ok(!open.some((n) => n.tag === "form"));
  assert.deepEqual(open.filter((n) => has(n, "hints")).map(txt), [why]); // said once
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
  const card = { parts: [{ label: null, html: "<p>Merged.</p>" }, { label: "Steps", html: "<p>restart</p>" }] };
  const list = draw(ROW(T("needs", "other"), { card, acts: [{ label: "Done", post: "/activated", fields: { card: "p" }, nokey: true }] }), { open: true });
  assert.ok(list.some((n) => has(n, "hand")) && !list.some((n) => n.tag === "p" && n.props.class === "why"));
  assert.deepEqual(list.filter((n) => n.tag === "form").map((f) => f.props.action), ["/activated"]);
  for (const n of list) if ("dangerouslySetInnerHTML" in n.props) assert.ok(n.html, n.tag);
});

test("the pictures of the states use only classes that home.css has, and no style of their own", () => {
  for (const [name, svg] of Object.entries(ICONS)) { assert.doesNotMatch(svg, /style=/, name); for (const [, c] of svg.matchAll(/class="([^"]+)"/g)) for (const k of c.split(" ")) assert.ok(CSS.includes("." + k), name + " " + k); }
});

// --- The shell, the three views and their empty states ---
const ISSUES = { here: { root: "/r/a", name: "a" }, up: true, stale: false, by: "agent", q: "alp", issuesUrl: "https://github.com/o/a/issues", filters: [{ key: "all", label: "All", on: false }, { key: "agent", label: "Created by agents", on: true }], labels: [{ name: "bug", count: 2, on: true }, { name: "ui", count: 1, on: false }], total: 3, invite: "No issue matches",
  rows: [{ number: 1, ref: "#1", url: "https://github.com/o/a/issues/1", title: "Alpha", sub: "first", labels: ["bug"], from: null, by: "agent", age: "3d", start: "Start", text: "1 alpha first bug" }, { number: 3, ref: "#3", url: null, title: "Gamma", sub: "", labels: [], from: "From PR #9", by: "", age: "1h", start: "Resume", text: "3 gamma" }] };
const NONE = { ...ISSUES, q: "", by: "all", rows: [], total: 0, invite: null, issuesUrl: "https://github.com/o/b/issues" };
const TWO = [ROW(T("needs", "merge"), { ask: { requests: [Q()] } }), ROW(T("work"), { key: "w", title: "W" })];
const page = (over = {}, props = {}) => all(html`<${Lists} at=${{ ...AT, ...over }} home=${HOME(TWO)} backlogs=${{ "/r/a": ISSUES, "/r/b": NONE }} now=${1e12} ...${props} />`);
const part = (list, c) => [one(list, c), ...walk(one(list, c).kids)];

test("the rail keeps global counts and only links to views", () => {
  const list = page({ repo: "/r/b", group: "status" }), rail = part(list, "hrail");
  assert.equal(one(rail, "hlogo").props.href, "/");
  assert.deepEqual(rail.filter((n) => has(n, "hnav")).map((n) => [txt(n), n.props.href]), [
    ["Home2", "/?repo=%2Fr%2Fb&group=status"], ["Backlog3", "/backlog?repo=%2Fr%2Fb&group=status"], ["Done this week0", "/done?repo=%2Fr%2Fb&group=status"], ["Assistant", "/assistant"]]);
  assert.equal(txt(one(part(list, "htop"), "hresult")), "0 of 2 tracks");
  assert.ok(!part(page({}, { home: null }), "hrail").some((n) => has(n, "num"))); // not read yet: no count, not 0
});

test("the top: the title names the view, Group is a switch of links on Home only, and Start work starts in the filter's repository", () => {
  const top = part(page({ repo: "/r/a" }), "htop");
  assert.equal(txt(top.find((n) => n.tag === "h1")), "Home");
  assert.deepEqual(part(top, "hflip").filter((n) => n.tag === "a").map((n) => [n.props.href, n.props["aria-current"] ?? null]), [[null, "true"], ["/?repo=%2Fr%2Fa&group=status", null], ["/?repo=%2Fr%2Fa&group=status", null]]);
  assert.equal(top.find((n) => "data-start" in n.props).props.href, "/start?repo=%2Fr%2Fa");
  for (const view of ["backlog", "done"]) assert.ok(!part(page({ view }), "htop").some((n) => has(n, "hflip")), view);
  const off = page({}, { home: HOME(TWO, { up: false }) });
  assert.ok(!off.some((n) => "data-start" in n.props) && off.some((n) => n.tag === "button" && n.props.disabled && n.props.title === NOWHERE));
  const notes = (list) => list.filter((n) => has(n, "note")).map(txt).filter((s) => !/running different code/.test(s)); // that one is hidden
  assert.deepEqual(notes(off), ["Start work is off: " + NOWHERE]); // said in words, on the page
  assert.deepEqual(notes(page()), []);
  assert.ok(off.some((n) => n.props.id === "nowhere" && has(n, "note")) && !page().some((n) => n.props.id === "nowhere"));
  // The reason of each Start button that is off is that line, not only a tooltip: a finger and a screen reader have no tooltip.
  for (const view of ["home", "backlog"]) {
    const buttons = page({ view }, { home: HOME(TWO, { up: false }) }).filter((n) => n.tag === "button" && n.props.title === NOWHERE);
    assert.ok(buttons.length > 2 && buttons.every((n) => n.props["aria-describedby"] === "nowhere"), view);
  }
  assert.ok(off.some((n) => has(n, "hplus") && n.props.disabled && n.props["aria-describedby"] === "nowhere"));
  assert.ok(CSS.includes(".hm button:is(:disabled,[aria-disabled=true])[title]{pointer-events:auto}")); // the reason shows on a greyed button too
});

test("Done: the line of a done track shows on its time", () => {
  assert.match(CSS, /\.hc\[title\][^{}]*\{pointer-events:auto\}/);
  assert.ok(page({ view: "done" }, { home: HOME([], { lanes: [{ key: "done", rows: [ROW(T("done", null, { line: "Merged it" }), { key: "d", lane: "done" })] }] }) }).some((n) => has(n, "hstatus") && n.props.title === "Done"));
});

test("on a phone an idle repository still says Idle", () => {
  assert.doesNotMatch(CSS, /\.hidle \.hcnt\{display:none\}/);
});

test("the toolbar scopes Needs you and Start while the view counts stay global", () => {
  const bar = one(page({ repo: "/r/a" }), "hbar"), filter = part(walk(bar.kids), "hfilter");
  assert.equal(txt(one(filter, "hrepos")), "a");
  assert.deepEqual(filter.filter((n) => n.props["data-repo"]).map((n) => [n.props["data-repo"], n.props.href, n.props["aria-current"]]), [
    ["All repos", "/", null], ["a", "/?repo=%2Fr%2Fa", "true"], ["b", "/?repo=%2Fr%2Fb", null]]);
  assert.ok(!page({}, { home: HOME([], { repos: [], here: null }) }).some((n) => has(n, "hfilter")));
  assert.deepEqual([txt(one(filter, "hneeds")), one(filter, "hneeds").props.href], ["Needs you 1", "/?repo=%2Fr%2Fa&needs=1"]);
  assert.equal(one(filter, "hsearch").kids.find((n) => n.props.name === "q").props.placeholder, "Search tracks");
  assert.deepEqual(one(walk(bar.kids), "hviews").kids.map((n) => [n.props["aria-label"], n.props["aria-current"]]), [["Home, 2 tracks", "page"], ["Backlog, 3 open issues", null], ["Done this week, 0 tracks", null], ["Assistant", null]]);
  assert.deepEqual([one(walk(bar.kids), "round").props.href, one(walk(bar.kids), "round").props["aria-label"]], ["/start?repo=%2Fr%2Fa", "Start work"]);
  assert.equal(one(page({ view: "done", repo: "/r/a" }), "hneeds").props.href, "/?repo=%2Fr%2Fa&needs=1");
  const picked = page({ group: "status", status: "work", needs: true });
  assert.equal(picked.find((n) => has(n, "hremove")).props.href, "/?group=status&needs=1");
  assert.equal(one(picked, "hclear").props.href, "/?group=status");
});

test("Home by repository: a heading with its counts and a + for that repository; an idle one says so; a row is drawn once, named by its key", () => {
  const list = page(), heads = list.filter((n) => has(n, "hgrp")).map((n) => txt(one(walk(n.kids), "hgh")));
  assert.deepEqual(heads, ["a1 needs you1 working", "bIdleStart work"]);
  assert.deepEqual(part(list, "hlist").filter((n) => n.tag === "a" && /^Start work in/.test(n.props["aria-label"] ?? "")).map((n) => n.props.href), ["/start?repo=%2Fr%2Fa", "/start?repo=%2Fr%2Fb"]);
  assert.deepEqual(list.filter((n) => "data-row" in n.props).map((n) => n.props["data-row"]), ["run::x", "w"]);
  assert.equal(txt(one(page({}, { home: HOME([TWO[1]]) }), "hneeds")), "Needs you 0");
  const on = page({ needs: true });
  assert.deepEqual([on.filter((n) => "data-row" in n.props).length, one(on, "hneeds").props.href], [1, "/"]);
  assert.equal(page({}, { open: "run::x" }).filter((n) => has(n, "hopen")).length, 1);
});

test("when Home cannot know, no heading or count says that nothing is there", () => {
  const over = { countKnown: false, warns: ["gh failed", "b"] }, quiet = page({}, { home: HOME([TWO[1]], over) }), some = page({}, { home: HOME(TWO, over) });
  for (const l of [quiet, some, page({ group: "status" }, { home: HOME([TWO[1]], over) }), page({}, { home: HOME([], over) }), page({ view: "done" }, { home: HOME([], over) })]) assert.ok(!l.some((n) => n.kids.some((k) => typeof k === "string" && /Nothing needs|No agent is|Nobody is|Nothing was/.test(k))));
  assert.equal(txt(one(quiet, "hwarn")), "Can't tell what needs you: gh failed · b"); // the reason once, on each width
  assert.equal(txt(one(some, "hwarn")), "Can't tell if more needs you: gh failed · b");
  assert.deepEqual([quiet, some, page()].map((l) => txt(one(l, "hneeds"))), ["Needs you ?", "Needs you 1+", "Needs you 1"]);
  const nil = page({}, { home: HOME([], over) });
  assert.deepEqual([txt(one(nil, "hnil")), txt(one(nil, "hwarn"))], ["Can't tell if an agent is at work.gh failedTry again", "b"]);
});

test("Home by status: the groups with their pictures; Needs you and Working say when they are empty", () => {
  const heads = (home) => page({ group: "status" }, { home }).filter((n) => has(n, "hgrp")).map((n) => txt({ kids: n.kids.filter((k) => !has(k, "hrows")) }));
  assert.deepEqual(heads(HOME(TWO)), ["Merge1", "Working1"]);
  assert.deepEqual(heads(HOME([ROW(T("idle"))])), ["Needs youNothing needs you.", "WorkingNo agent is working.", "Idle1"]);
});

// --- The Floor ---
const FLOOR = [ROW(T("needs", "merge", { phase: { at: 4, word: "Merging" }, plan: { done: 3, total: 3 }, pr: { number: 848, draft: false, checks: "passed" }, last: 1e12 - 8 * 60000 }), { url: "https://github.com/o/a/pull/848", ask: { requests: [Q()] } }), ROW(T("work", null, { line: "Writing the guard\nmore" }), { key: "w", title: "W" }),
  ROW(T("needs", "answer", { phase: { at: 2, word: "Building" } }), { key: "ask", title: "Ask", ask: { requests: [Q({ id: "q2", kind: "question", typed: "or type" })] } }), ROW(T("stuck", null, { phase: { at: 2, word: "Building" } }), { key: "s", title: "S" }), ROW(T("idle", null, { phase: { at: 5, word: "Live" } }), { key: "i", title: "I" })];
const floor = (over = {}, props = {}) => page({ shape: "floor", ...over }, { home: HOME(FLOOR, props.repos ?? {}), width: 1650, ...props }), tokens = (list) => list.filter((n) => has(n, "ftok"));

const railed = (list) => [list.find((n) => /^hm( |$)/.test(n.props.class ?? "")).props.class.split(" ").includes("slim"), one(list, "hrb").props];
const BTN = (slim, forced) => ({ type: "button", class: "hrb", "data-rail-to": slim ? "full" : "slim", "aria-label": slim ? "Show the full rail" : "Show icons only", "aria-expanded": slim ? "false" : "true", disabled: forced, title: forced ? "No room for the full rail at this width" : null });

test("the rail's button: icons only or full as the person chose; the Floor with no room forces icons and the button says why", () => {
  const of = (list) => { const [slim, { children, ...props }] = railed(list); return [slim, props]; };
  assert.deepEqual(of(page({}, { rail: "slim", width: 1512 })), [true, BTN(true, false)]);
  assert.deepEqual(of(page({}, { rail: "full", width: 1512 })), [false, BTN(false, false)]);
  assert.deepEqual(of(floor({}, { rail: "full", width: 1280 })), [true, BTN(true, true)]);
});

test("floorOf: each track stands once, in the column of its phase, in the order of the list; one with no phase stands first", () => {
  const groups = screenOf(AT, { home: HOME(FLOOR) }).groups, [a, b] = floorOf(groups);
  assert.deepEqual([a.columns.map((c) => c.map((r) => r.key).join(" ")), b.columns.map((c) => c.length)], [["w", "", "ask s", "", "run::x", "i"], [0, 0, 0, 0, 0, 0]]);
  assert.deepEqual([a.needs, a.working], [groups[0].needs, groups[0].working]);
});

test("the switch List or Floor: links on Home, only where the Floor has room; the address keeps the choice in each other link", () => {
  const flips = (list) => list.filter((n) => has(n, "hflip") && n.props["data-flip"] !== "Theme").map((n) => n.props["data-flip"]), view = (list) => walk(list.find((n) => n.props["data-flip"] === "View").kids).filter((n) => n.tag === "a").map((n) => n.props.href);
  assert.deepEqual([floor(), floor({}, { width: 0 }), floor({ view: "backlog" }), page({ shape: "list" }, { width: 1336 }), floor({ peek: "/w/x" }), page({}, {})].map(flips), [["View"], ["Group"], [], ["View", "Group"], ["View"], ["Group"]]);
  assert.deepEqual([view(floor({ repo: "/r/a", needs: true })), view(page({}, { width: 1650 }))], [[ "/?repo=%2Fr%2Fa&needs=1&view=list", "/?repo=%2Fr%2Fa&needs=1&view=list", null], [null, "/?view=floor", "/?view=floor"]]);
  assert.ok(floor().filter((n) => has(n, "hnav") && n.props["data-view"] !== "assistant").every((n) => /[?&]view=floor$/.test(n.props.href)));
  assert.deepEqual([floor(), floor({}, { width: 0 }), floor({ group: "status" }, { width: 0 })].map((l) => [l.some((n) => has(n, "floor")), l.some((n) => has(n, "hst"))]), [[true, false], [false, false], [false, true]]);
  assert.ok(floor({ view: "backlog", repo: "/r/a" }).some((n) => n.tag === "input" && n.props.name === "view" && n.props.value === "floor")); // the search form of the Backlog
});

test("the Floor: a heading for each phase, a line for each repository with the list's counts, and an idle one with its Start work", () => {
  const list = floor();
  assert.deepEqual(one(list, "fcols").kids.slice(1).map((n) => [txt(n).split(" ")[0], n.props.class]), PHASES.map((p) => [p, ["Plan", "Review"].includes(p) ? "off" : null]));
  const lines = list.filter((n) => has(n, "fline")), heads = lines.map((n) => txt(one(walk(n.kids), "fhd")));
  assert.deepEqual([heads, lines.map((n) => has(n, "fidle"))], [["a3 need you1 working", "bIdle"], [false, true]]);
  assert.deepEqual(heads, page({}, { home: HOME(FLOOR) }).filter((n) => has(n, "hgh")).map((n) => txt(n).replace("Start work", ""))); // one function counts for both
  assert.deepEqual(walk(lines[1].kids).filter((n) => has(n, "hb")).map((n) => [txt(n), n.props.href]), [["Start work", "/start?repo=%2Fr%2Fb"]]);
  const plus = (line) => one(walk(one(walk(line.kids), "fhd").kids), "hplus").props; // each line has its Start work in its head, also one with tracks in each column
  assert.deepEqual(lines.map((n) => [plus(n).href, plus(n)["aria-label"]]), [["/start?repo=%2Fr%2Fa", "Start work in a"], ["/start?repo=%2Fr%2Fb", "Start work in b"]]);
  assert.deepEqual(lines.map((n) => walk(n.kids).filter((x) => has(x, "hplus")).length), [1, 1]); // and nowhere else
  assert.deepEqual([lines.map((n) => txt(walk(n.kids).find((x) => x.tag === "h2"))), list.filter((n) => n.tag === "h2").length], [["a", "b"], 2]); // the repositories are the headings, as in the list
  assert.deepEqual(walk(lines[0].kids).filter((n) => n.tag === "ul").map((n) => n.props["aria-label"]), ["Design", "Build", "Merge", "Live"]);
  assert.deepEqual([one(walk(lines[0].kids), "fnm").props.href, one(walk(floor({ repo: "/r/a" }).find((n) => has(n, "fline")).kids), "fnm").props.href], ["/?repo=%2Fr%2Fa&view=floor", "/?view=floor"]);
  assert.deepEqual([floor({ needs: true }).filter((n) => has(n, "fline")).length, tokens(floor({ needs: true })).length], [1, 3]);
  const off = floor({}, { repos: { up: false } }).find((n) => has(n, "fidle"));
  assert.deepEqual(walk(off.kids).filter((n) => has(n, "hb")).map((n) => [n.props.disabled, n.props.title]), [[true, NOWHERE]]);
  assert.deepEqual([one(walk(off.kids), "hplus").props.disabled, one(walk(off.kids), "hplus").props.title], [true, NOWHERE]);
});

test("the Floor keeps the toolbar and its keys", () => {
  const keys = (list) => txt(list.find((n) => has(n, "hkeys"))), all = one(floor({ needs: true }), "hneeds");
  assert.equal(all.props.href, "/?view=floor");
  assert.deepEqual([floor(), page({ shape: "list" }, { width: 1650, home: HOME(FLOOR) })].map((l) => /h l left\/right/.test(keys(l))), [true, false]);
});

test("idle repositories stay visible on List and Floor", () => {
  for (const [drawPage, cls] of [[page, "hidle"], [floor, "fidle"]]) {
    const groups = (list) => list.filter((n) => has(n, cls)).map((n) => { const nodes = [n, ...walk(n.kids)]; return [txt(one(nodes, "hcnt")), one(nodes, "hb").props.href]; });
    const list = drawPage({}, { home: HOME([]), width: 1650 });
    assert.deepEqual(groups(list), [["Idle", "/start?repo=%2Fr%2Fa"], ["Idle", "/start?repo=%2Fr%2Fb"]]);
    assert.equal(list.filter((n) => n.props["data-row"]).length, 0);
    assert.equal(list.some((n) => n.props["data-flip"] === "View"), true);
    assert.deepEqual(groups(drawPage({ repo: "/r/b" }, { home: HOME([]), width: 1650 })), [["Idle", "/start?repo=%2Fr%2Fb"]]);
  }
  const status = page({ group: "status" }, { home: HOME([]) });
  assert.deepEqual(status.filter((n) => has(n, "hquiet")).map(txt), ["Nothing needs you.", "No agent is working."]);
  assert.equal(one(page({ needs: true }, { home: HOME([]) }), "hnil").props["data-empty"], "quiet");
});

const token = (list, key) => { const n = tokens(list).find((x) => x.props["data-row"] === key); return [n, ...walk(n.kids)]; }, dos = (l) => l.filter((n) => "data-do" in n.props), formsOf = (l) => l.filter((n) => n.tag === "form").map((f) => [f.props.action, fields(f)]);
test("a token has three lines: the title, the status and the plan, what goes on or what is asked; no strip and no time", () => {
  const list = floor(), says = (key) => ["hpn", "htt", "hnt"].map((c) => txt(one(token(list, key), c))), word = (key) => txt(one(token(list, key), "hstatus"));
  assert.deepEqual(tokens(list).map((n) => [n.props["data-row"], n.props["data-lane"], n.props["data-line"], n.props["data-column"]]), [["w", "needs", 0, 0], ["ask", "needs", 0, 2], ["s", "needs", 0, 2], ["run::x", "needs", 0, 4], ["i", "needs", 0, 5]]);
  assert.ok(token(list, "run::x").findIndex((n) => has(n, "htt")) < token(list, "run::x").findIndex((n) => has(n, "fst")));
  assert.deepEqual([says("run::x"), says("w")], [["3/3", "X", "it waits"], ["no phase", "W", "Writing the guard"]]);
  assert.deepEqual([word("run::x"), word("w"), word("i"), one(token(list, "run::x"), "hgl").tag], ["Needs you", "Working", "Idle", "svg"]);
  assert.ok(!tokens(list).flatMap((n) => walk(n.kids)).some((n) => has(n, "hac") || has(n, "k-la")));
  assert.ok("data-out" in one(token(list, "run::x"), "hpl").props); // what the key o opens
  assert.deepEqual(list.filter((n) => has(n, "fvl")).map((n) => n.kids[0].props.class), ["p-y", "p-r", "p-y"]); // a valve is shut behind what waits for the person, and behind nothing else
  assert.ok(!list.some((n) => "style" in n.props)); // the CSP
});

test("a token has the row's own button and form beside its status, where Enter finds it; its open part is the row's, under its line, with the row's key", () => {
  const merge = token(floor(), "run::x"), row = draw(FLOOR[0]), by = (l) => dos(l).map((n) => [n.props.class, n.props.value]);
  assert.deepEqual([formsOf(merge), by(merge)], [formsOf(row), by(row)]);
  assert.equal(one(merge, "hstatus").props.title, "Needs you"); // the column can cut the word
  assert.ok(dos(walk(one(merge, "fst").kids)).length === 1 && !merge.some((n) => has(n, "fgo")));
  const open = floor({}, { open: "ask" }), part = one(open, "fopen"), ask = token(open, "ask");
  assert.deepEqual([part.props["data-row"], one(walk(part.kids), "hopen").props["aria-label"], formsOf(walk(part.kids))], ["ask", "More for Ask", formsOf(draw(FLOOR[2], { open: true }))]);
  assert.ok(!dos(ask).length && ask.some((n) => n.props["aria-expanded"] === "true"));
});

test("only a release has its button on the token itself: once, and not while its open part has it", () => {
  const release = ROW(T("needs", "release", { phase: { at: 5, word: "Live" }, pr: { number: 847, draft: false, checks: "passed" }, line: "" }), { key: "rel", ask: { requests: [Q({ questions: [{ html: "<p>Release?</p>", multi: false, choices: [{ label: "Release now", href: "/release?id=q", hint: "", rec: true, disabled: false }] }] })] } });
  const of = (open) => token(floor({}, { home: HOME([release]), open }), "rel");
  assert.deepEqual([txt(one(of(null), "fgo")), dos(of(null)).length, txt(one(of(null), "hnt"))], ["Release now", 1, "#847"]);
  assert.ok(!of("rel").some((n) => has(n, "fgo")) && !dos(of("rel")).length);
});

test("a token's link to a review stays while its open part is drawn, as in the row; a greyed button at rest takes no tap from the token", () => {
  const review = ROW(T("needs", "review", { phase: { at: 3, word: "Review" }, pr: { number: 846, draft: true, checks: "failed" } }), { key: "rev" });
  const of = (open) => dos(token(floor({}, { home: HOME([review]), open }), "rev")).map((n) => [n.tag, txt(n)]);
  assert.deepEqual([of(null), of("rev")], [[["a", "Review PR"]], [["a", "Review PR"]]]);
  assert.ok(CSS.includes(".fst .hact button:is(:disabled,[aria-disabled=true])[title]{pointer-events:inherit}"));
});

test("a token's button shows while the token has the focus itself, as a tap gives it, and while a press is on its way", () => {
  const shown = ".ftok:is(.cur,.fon,:focus,:has(:focus-visible,.hact :focus,.going))>.fst>"; // one list for the button and for the plan that makes room for it
  assert.ok(CSS.includes(shown + ".hact{") && !CSS.includes(shown + ".hpn:has(+.hact>*){display:none}"));
});

test("Backlog: a row, its Start link, and for one repository the chips; the search box is defaultValue and its form keeps the filters", () => {
  const find = { q: "alp", by: "agent", label: ["bug"] }, list = page({ view: "backlog", repo: "/r/a" }, { find }), bl = part(list, "hlist");
  assert.deepEqual(bl.filter((n) => has(n, "his")).map((n) => [n.props["data-row"], n.props["data-text"], txt(one(walk(n.kids), "hif"))]), [["issue:/r/a#1", "1 alpha first bug", "#1 bug agent · 3d"], ["issue:/r/a#3", "3 gamma", "#3  From PR #9 · 1h"]]);
  assert.deepEqual(bl.filter((n) => "data-do" in n.props).map((n) => [n.props.href, txt(n)]), [["/start?repo=%2Fr%2Fa&issue=1", "Start work"], ["/start?repo=%2Fr%2Fa&issue=3", "Resume"]]);
  assert.deepEqual(list.filter((n) => has(n, "chip")).map((n) => [n.props.href, n.props.class, n.props["aria-current"]]), [
    ["/backlog?repo=%2Fr%2Fa&q=alp&label=bug", "chip", null], ["/backlog?repo=%2Fr%2Fa&q=alp&by=agent&label=bug", "chip on", "true"],
    ["/backlog?repo=%2Fr%2Fa&q=alp&by=agent", "chip on", "true"], ["/backlog?repo=%2Fr%2Fa&q=alp&by=agent&label=bug&label=ui", "chip", null]]);
  const links = list.filter((n) => n.props["data-repo"]).map((n) => n.props.href);
  assert.deepEqual(links, ["/backlog?q=alp&by=agent", "/backlog?repo=%2Fr%2Fa&q=alp&by=agent&label=bug", "/backlog?repo=%2Fr%2Fb&q=alp&by=agent"]);
  const box = list.find((n) => n.props.name === "q");
  assert.deepEqual([box.props.name, box.props.defaultValue, "value" in box.props], ["q", "alp", false]);
  assert.deepEqual(fields(one(list, "hsearch")), { repo: "/r/a", by: "agent", label: "bug" });
  assert.deepEqual([one(bl, "hquiet").props.id, one(bl, "hquiet").props.hidden], ["nomatch", true]);
  const all2 = part(page({ view: "backlog" }), "hlist");
  assert.ok(!all2.some((n) => has(n, "chip")) && txt(one(all2, "hgh")) === "a2 open issues"); // labels differ between repositories
});

test("Backlog disclosure preserves cached plain text and omits empty details", () => {
  const data = { ...ISSUES, rows: ISSUES.rows.map((r, i) => ({ ...r, body: i ? "  " : "First <tag>\nSecond" })) };
  const props = { backlogs: { "/r/a": data }, open: "issue:/r/a#1" };
  const rows = part(page({ view: "backlog", repo: "/r/a" }, props), "hlist").filter((n) => has(n, "his"));
  assert.equal(txt(one(walk(rows[0].kids), "hbody")), "First <tag>\nSecond");
  assert.equal(one(walk(rows[0].kids), "hichev").props["aria-expanded"], "true");
  assert.ok(!walk(rows[1].kids).some((n) => "data-open" in n.props));
  const cleared = { ...data, rows: data.rows.map((r) => ({ ...r, body: "" })) };
  const refreshed = page({ view: "backlog", repo: "/r/a" }, { ...props, backlogs: { "/r/a": cleared } });
  assert.ok(!refreshed.some((n) => has(n, "hopen") || "data-open" in n.props));
});

test("Backlog: a repository whose issues could not be read keeps its heading, says so and offers Try again", () => {
  const list = part(page({ view: "backlog" }, { backlogs: { "/r/a": ISSUES, "/r/b": "failed" } }), "hlist"), lost = one(list, "hfail");
  assert.deepEqual(list.filter((n) => has(n, "hgh")).map(txt), ["a2 open issues", "b"]);
  assert.equal(txt(lost), "Could not read the issues.Try again");
  assert.deepEqual(walk(lost.kids).filter((n) => n.tag === "form").map((f) => [f.props.action, fields(f)]), [["/refresh", { repo: "/r/b" }]]);
});

test("Done this week: the tracks that are done, each with its pull request, how long ago, and its repository when all are shown", () => {
  const done = ROW(T("done", null, { last: 1e12 - 3 * 3600e3, line: "Merged #842" }), { key: "d", lane: "done", title: "Split", ref: "#842", url: "https://github.com/o/a/pull/842", acts: [STOP] }), home = HOME([], { lanes: [{ key: "done", rows: [done] }] });
  const list = part(page({ view: "done" }, { home }), "hlist"), row = one(list, "hdn");
  assert.deepEqual([txt(one(list, "hsay")), one(part(page({ view: "done" }, { home, open: "d" }), "hopen"), "hti").props.href, one(walk(row.kids), "hpr").props.href, txt(one(walk(row.kids), "k-la")), txt(one(walk(row.kids), "hdr"))], ["Cooled: 1 track is done and needs nothing more.", done.href, "https://github.com/o/a/pull/842", "3h", "a"]);
  assert.ok(!walk(row.kids).some((n) => has(n, "hti")));
  assert.ok(!page({ view: "done", repo: "/r/a" }, { home }).some((n) => has(n, "hdr")));
  assert.deepEqual(part(page({ view: "done" }, { home, open: "d" }), "hopen").filter((n) => n.tag === "form").map((n) => n.props.action), ["/stop"]);
  assert.equal(txt(one(part(page({ view: "done" }, { home: HOME([], { lanes: [{ key: "done", rows: [{ ...done, deliveries: ["Answer delivery failed"] }] }] }) }), "hdn"), "hdl")), "Answer delivery failed");
});

test("Done names a pull request from its track or URL", () => {
  const row = ROW(T("done", null, { pr: { number: 123, draft: false, checks: "passed" } }), { lane: "done", ref: null, url: "https://github.com/o/a/pull/123" });
  const show = (r) => txt(one(page({ view: "done" }, { home: HOME([], { lanes: [{ key: "done", rows: [r] }] }) }), "hpr"));
  assert.match(show(row), /#123/);
  assert.equal(show({ ...row, t: { ...row.t, pr: null } }), "#123");
});

test("an empty state is one title, one text and one action; loading is three bars with a word for a screen reader", () => {
  const nil = (over, props) => { const l = part(page(over, props), "hnil"); return [l[0].props["data-empty"], l.filter((n) => ["a", "button"].includes(n.tag)).map((n) => [n.tag, txt(n), n.props.href ?? null])]; };
  assert.deepEqual(nil({}, { home: HOME([], { engineDown: true }) }), ["engine", [["button", "Try again", null]]]);
  assert.deepEqual(nil({ view: "backlog", repo: "/r/b" }), ["noissues", [["a", "Start work", "/start?repo=%2Fr%2Fb"], ["a", "Open issues on GitHub", "https://github.com/o/b/issues"]]]);
  assert.deepEqual(nil({ view: "done", repo: "/r/b" }), ["nodone", [["a", "See what is running now", "/?repo=%2Fr%2Fb"]]]);
  const wait = part(page({ view: "backlog" }, { backlogs: {} }), "hskel");
  assert.deepEqual([wait[0].props["aria-busy"], txt(one(wait, "sr")), wait.filter((n) => has(n, "hsk")).length], ["true", "Loading issues", 3]);
  const down = page({}, { home: HOME([], { engineDown: true }) });
  assert.deepEqual(fields(part(down, "hnil").find((n) => n.tag === "form")), { repo: "" });
  assert.equal(part(down, "htop").find((n) => "data-start" in n.props).props.href, "/start"); // a Full access start needs no engine
});

test("the foot and the notes: Refresh posts its repository, the theme switch, the other Homes, what failed, the mark of a running refresh, and the code warning", () => {
  const list = page({}, { theme: "dark", home: HOME(TWO, { links: [{ name: "mini", url: "https://mini.example" }], warns: ["a", "b"], refreshing: true, codeChanged: true }) }), rail = part(list, "hrail");
  assert.deepEqual(fields(rail.find((n) => n.tag === "form" && n.props.action === "/refresh")), { repo: "/r/a" });
  assert.deepEqual(rail.filter((n) => has(n, "hfw")).map((n) => [txt(n), n.props["aria-pressed"], n.props["data-theme-to"]]), [["Light", "false", "light"], ["Dark", "true", null]]);
  assert.deepEqual([txt(one(rail, "halso")), rail.find((n) => n.props.target === "_blank").props.href], ["Also: mini ↗", "https://mini.example"]);
  assert.equal(txt(one(list, "hwarn")), "a · b");
  assert.equal(txt(one(walk(one(part(list, "hlist"), "hfoot").kids), "halso")), "Also: mini ↗");
  assert.ok(!part(part(list, "hlist"), "hfoot").some((n) => n.tag === "button" || n.tag === "form" || n.props.href === "/settings")); // the narrow rail has no room for them: the list's foot does
  assert.match(CSS, /@media\(min-width:640px\) and \(max-width:899px\)\{\.hlist>\.hfoot:has\(\.halso\)\{display:grid/);
  assert.deepEqual([list, page()].map((l) => [l.filter((n) => n.props.id === "loading").length, l.find((n) => "data-code-warning" in n.props).props.hidden, l.filter((n) => n.tag === "main" && "data-home" in n.props).length]), [[1, false, 1], [0, true, 1]]);
  assert.ok(!list.some((n) => "style" in n.props || "checked" in n.props));
});

test("phone controls are in a named header picker on every list", () => {
  for (const view of ["home", "backlog", "done"]) {
    const list = page({ view }, { home: HOME([], { links: [{ name: "mini", url: "https://mini.example" }] }) });
    const trigger = part(list, "htop").find((n) => n.props["data-picker"] === "controls");
    assert.equal(trigger?.props["aria-haspopup"], "dialog");
    assert.ok(trigger.props["aria-label"]);
    const sheet = walk([list.find((n) => n.tag === "dialog" && n.props.id === "controls")]);
    assert.equal(sheet[0].props["aria-label"], "Home controls");
    assert.ok(sheet.some((n) => n.props.href === "/settings"));
    assert.ok(sheet.some((n) => "data-shortcuts" in n.props));
    assert.ok(sheet.some((n) => n.props["data-update"] === "open"));
    assert.deepEqual(fields(sheet.find((n) => n.tag === "form" && n.props.action === "/refresh")), { repo: "/r/a" });
    assert.ok(sheet.some((n) => "data-theme-to" in n.props));
    assert.ok(sheet.some((n) => n.props.href === "https://mini.example"));
  }
});

test("Update has a button in the rail's foot, in the phone sheet and at the code warning", () => {
  const list = page({}, { home: HOME(TWO, { codeChanged: true }) });
  const opens = (l) => l.filter((n) => n.tag === "button" && n.props["data-update"] === "open").map((n) => n.props["aria-label"] ?? txt(n));
  assert.deepEqual(opens(part(list, "hrail")), ["Update Forge"]);
  assert.deepEqual(opens(part(list, "htop")), []);
  assert.deepEqual(opens(walk([list.find((n) => n.props.id === "controls")])), ["Update Forge"]);
  assert.deepEqual(opens(walk([list.find((n) => "data-code-warning" in n.props)])), ["Update or restart"]);
});

test("ListRow: the open part of a row has the agent menu of its step, and the first button of a row that waits for you is yellow", () => {
  const picks = [{ key: "claude", name: "Claude", why: "", models: [{ value: "claude:", label: "Default" }, { value: "claude:opus", label: "opus" }] }], open = draw(ROW(T("needs", "other"), { acts: [NEXT, STOP] }), { open: true, picks });
  assert.deepEqual(open.filter((n) => n.props.name === "pick").map((n) => n.props.value), ["claude:", "claude:opus"]);
  assert.deepEqual(open.filter((n) => n.tag === "form").map((f) => walk(f.kids).find((n) => n.tag === "button").props.class ?? null), ["you", "nokey"]);
});

test("ListRow: a row that does not wait for you has no yellow button in its open part; a link act is yellow when it does, and keeps its own class", () => {
  const LINK = { label: "Review", href: "/track" }, classes = (group, acts) => draw(ROW(T(group, group === "needs" ? "other" : null), { acts }), { open: true }).filter((n) => n.tag === "a" && n.kids.join("") === "Review" || n.tag === "button" && !has(n, "hmore")).map((n) => n.props.class ?? null);
  assert.deepEqual(classes("work", [NEXT, STOP]), [null, "nokey"]);
  assert.deepEqual(classes("work", [LINK]), [null]);
  assert.deepEqual(classes("needs", [LINK]), ["you"]);
  assert.deepEqual(classes("work", [{ ...LINK, cls: "rec" }]), ["rec"]);
});

test("Backlog: a search whose read failed keeps its box and its words, so the person can change it", () => {
  const box = (backlogs, repo = "/r/a") => { const l = page({ view: "backlog", repo }, { find: { q: "margin" }, backlogs }); return [one(l, "hnil").props["data-empty"], l.find((n) => n.props.name === "q")?.props.defaultValue]; };
  assert.deepEqual(box({ "/r/a": "failed", "/r/b": NONE }), ["unread", "margin"]);
  assert.deepEqual(box({ "/r/a": "failed", "/r/b": "failed" }, null), ["unread", "margin"]);
});

test("track filters intersect before grouping and leave global counts alone", () => {
  const row = ROW(T("work", null, { title: "Fix Toolbar", repo: { root: "/r/a", label: "Forge" }, branch: "feat/picker", issue: 105, pr: { number: 846 }, runs: { where: "terminal" }, phase: { at: 2, word: "Building" } }));
  const home = HOME([row, ROW(T("needs", "answer"), { key: "ask" })]);
  const show = (over, data = home) => screenOf({ ...AT, ...over }, { home: data });
  const at = { q: "toolbar PICKER forge #105 846", phase: "build", status: "work", pr: "yes", runsIn: "terminal" };
  assert.deepEqual(show(at).groups.map((g) => g.rows), [[row]]);
  assert.deepEqual(filtersOf(home).map(({ key, choices }) => [key, choices]), [
    ["phase", [["build", "Build"]]], ["status", [["answer", "Answer"], ["work", "Working"]]],
    ["runsIn", [["terminal", "Terminal"]]], ["pr", [["yes", "Has PR"], ["no", "No PR"]]],
  ]);
  assert.deepEqual(show({ ...at, group: "status" }).groups.map((g) => g.key), ["work"]);
  for (const over of [{ phase: "plan" }, { status: "answer" }, { pr: "no" }, { runsIn: "forge" }, { needs: true }]) {
    const s = show({ ...at, q: "", ...over });
    assert.deepEqual([s.kind, s.act.label], ["nomatch", "Clear filters"]);
  }
  assert.deepEqual([countOf("home", null, home), talliesOf(home)], [2, { needs: 1, working: 1 }]);
  const missing = { ...at, q: "missing" };
  assert.equal(show(missing).act.label, "Clear the search");
  assert.equal(show(missing, { ...home, countKnown: false }).kind, "unknown");
  assert.equal(show(missing, { ...home, loaded: false, countKnown: false }).kind, "loading");
  const done = HOME([], { lanes: [{ key: "done", rows: [row] }] });
  assert.deepEqual(show({ view: "done", q: "#846" }, done).groups[0].rows, [row]);
  assert.equal(show({ view: "done", q: "missing" }, done).kind, "nomatch");
});

// A row of another machine, as machines.js gives it: facts and a link to its own Home, no act.
const FAR = (group, over = {}) => ROW(T(group, group === "needs" ? "answer" : null), { key: "@https://mini.example " + group, root: null, machine: "mini", old: false, title: "Far " + group, href: "https://mini.example/track?repo=%2Fr%2Fa&path=%2Fw%2Fx", ...over });
const farHome = (rows, m = {}, over = {}) => HOME([], { machines: [{ name: "mini", why: null, note: null, old: false, at: null, reading: false, rows, ...m }], ...over });

test("a machine's row counts in the lists, by repository and status; rowAt never gives it", () => {
  const rows = [FAR("needs"), FAR("work", { lane: "flight" }), FAR("done", { lane: "done" })], home = farHome(rows);
  assert.deepEqual([rowsOf(home, "home").length, rowsOf(home, "done").length, rowsOf(home, "home", "/r/a").length, rowsOf(home, "home", "/r/b").length], [2, 1, 2, 0]);
  assert.deepEqual(talliesOf(home), { needs: 1, working: 1 });
  assert.deepEqual([countOf("home", null, home), countOf("done", "/r/a", home)], [2, 1]);
  assert.deepEqual(screenOf({ ...AT, group: "status" }, { home }).groups.map((g) => g.label), ["Answer", "Working"]);
  assert.equal(screenOf({ ...AT, q: "mini" }, { home }).groups[0].rows.length, 2);
  assert.equal(rowAt(home, "/w/x"), null);
  const local = ROW(T("work"), { key: "local" });
  assert.equal(rowAt({ ...home, lanes: [{ key: "flight", rows: [local] }] }, "/w/x"), local);
  const none = HOME([], { repos: [], machines: home.machines });
  assert.equal(screenOf(AT, { home: none }).kind, "rows");
  assert.equal(screenOf({ ...AT, view: "backlog" }, { home: none }).kind, "norepos");
});

test("Done: the rows of this and of other machines stand by the time of their last change", () => {
  const at = (key, last) => ROW(T("done", null, { last }), { key, lane: "done" }), home = farHome([{ ...FAR("done", { lane: "done" }), key: "new", t: T("done", null, { last: 3 }) }], {}, { lanes: [{ key: "done", rows: [at("a", 4), at("b", 2)] }] });
  assert.deepEqual(rowsOf(home, "done").map((r) => r.key), ["a", "new", "b"]);
});

test("a row of a machine is a link to its own Home, with the machine's name and nothing that acts", () => {
  const acts = (list) => list.filter((n) => n.tag === "form" || n.tag === "button" || has(n, "hopen"));
  const link = (list, c) => { const a = one(list, c); return [a.tag, a.props.href.startsWith("https://mini.example/"), a.props.target, a.props.rel]; };
  const row = FAR("needs"), list = draw(row, { open: false });
  assert.deepEqual(link(list, "htt"), ["a", true, "_blank", "noreferrer"]);
  assert.equal(txt(one(list, "hmc")), "· mini");
  assert.equal(txt(one(draw({ ...row, old: true }), "hmc")), "· mini, old");
  assert.deepEqual([one(list, "hb").tag, txt(one(list, "hb")), one(list, "hb").props.target, one(list, "hb").props.href], ["a", "Open ↗", "_blank", row.href]);
  assert.deepEqual(acts(list), []);
  const token = tokens(floor({}, { home: farHome([FAR("needs", { t: T("needs", "answer", { phase: { at: 2, word: "Building" } }) })]) }))[0];
  assert.deepEqual([link(walk(token.kids), "htt")[2], txt(one(walk(token.kids), "hmc")), acts(walk(token.kids))], ["_blank", "· mini", []]);
  const done = page({ view: "done" }, { home: farHome([FAR("done", { lane: "done", deliveries: ["Not delivered"] })]), open: FAR("done", { lane: "done" }).key }), line = walk(done.find((n) => has(n, "hdn")).kids);
  assert.deepEqual([link(line, "hti"), txt(one(line, "hmc")), line.filter((n) => n.tag === "form").length, line.filter((n) => "data-open" in n.props).length], [["a", true, "_blank", "noreferrer"], "· mini", 0, 1]);
});

test("a machine that is not read in full: nothing is said to be quiet, and one line names it", () => {
  const work = ROW(T("wrap"), { key: "wrap" });
  for (const [m, says] of [
    [{ why: "it did not answer in time." }, "Can’t read mini: it did not answer in time. Its activity is not available."],
    [{ why: "it did not answer in time.", at: 1e12 - 5 * 60000 }, "Can’t read mini: it did not answer in time. Its rows are old: last read 5m ago."],
    [{ why: "x.", at: 1e12 }, "Can’t read mini: x. Its rows are old: last read just now."],
    [{ reading: true }, "Reading the work of mini…"],
    [{ old: true, at: 1e12 - 3600000 }, "Reading the work of mini…"], // nobody had a page open: the next read is on its way
    [{ note: "a read failed" }, "mini can’t read all of its work: a read failed"],
  ]) {
    const m1 = { name: "mini", why: null, note: null, reading: false, at: null, ...m };
    assert.equal(machineSays(m1, 1e12), says);
    const home = farHome([], m, { lanes: [{ key: "needs", rows: [work] }] });
    assert.deepEqual(needsSay(0, home), ["0+", "Counts may leave out work of mini"]);
    assert.equal(countOf("done", null, home), 0);
    assert.ok(page({}, { home }).some((n) => n.props["data-row"] === "wrap"));
    const list = page({}, { home }), said = list.filter((n) => has(n, "hwarn"));
    assert.deepEqual(said.map((n) => [n.props["data-machine"], txt(n)]), [["mini", says]]);
    for (const at of [{}, { group: "status" }, { needs: true }]) assert.doesNotMatch(txt({ kids: page(at, { home }) }), /Nothing needs you|No agent is working\.|Idle(?! on this machine)/);
  }
  assert.equal(machineSays({ name: "mini", why: null, note: null, reading: false, at: null }), null);
  assert.equal(page({}, { home: farHome([FAR("needs")]) }).filter((n) => has(n, "hwarn")).length, 0);
});

const WORDS = "Counts may leave out work of mini", titled = (list) => list.filter((n) => n.props.title === WORDS);

test("a machine that answers again: the line, the plus and the scope go", async () => {
  let down = true, rows = [], now = 1e12;
  const machines = makeMachines({ links: [{ name: "mini", url: "https://mini.example" }], now: () => now,
    read: async () => { if (down) throw Object.assign(new Error(), { name: "TimeoutError" }); return { loaded: true, countKnown: true, repos: [], lanes: [{ key: "flight", rows }] }; } });
  const draws = async () => { await machines.refresh(() => {}, true); const home = HOME([]); home.machines = machines.view(home.repos, home.lanes); return page({}, { home, backlogs: {}, width: 1600, now }); };
  const seen = (list) => ({ warns: list.filter((n) => has(n, "hwarn")).map((n) => n.props["data-machine"]), unknown: list.filter((n) => n.props["data-empty"] === "unknown").length,
    needs: txt(one(list, "hneeds")), rail: list.filter((n) => has(n, "num")).map(txt), heads: list.filter((n) => has(n, "hcnt")).map(txt) });
  assert.deepEqual(seen(await draws()), { warns: ["mini"], unknown: 0, needs: "Needs you 0+", rail: ["0+", "0+", "0+", "0+"], heads: ["Idle on this machine", "Idle on this machine"] });
  down = false;
  const back = await draws();
  assert.deepEqual(seen(back), { warns: [], unknown: 0, needs: "Needs you 0", rail: ["0", "0", "0", "0"], heads: ["Idle", "Idle"] });
  assert.equal(titled(back).length, 0);
  rows = [FAR("work", { lane: "flight" })];
  await draws();
  down = true;
  const old = await draws();
  assert.equal(txt(one(old, "hmc")), "· mini, old");
  assert.match(txt(one(old, "hwarn")), /Its rows are old/);
});

test("with a machine that is not read, a search and a filter name this machine, and the total has a plus", () => {
  const home = farHome([], { why: "x." }, { lanes: [{ key: "needs", rows: [ROW(T("work"), { key: "w" }), ROW(T("idle", null, { title: "Other" }), { key: "i", title: "Other" })] }] });
  const says = (over) => { const s = screenOf({ ...AT, ...over }, { home }); return [s.kind, s.title, s.act?.label]; };
  assert.deepEqual(says({ q: "zzz" }), ["nomatch", "No tracks on this machine match “zzz”", "Clear the search"]);
  assert.deepEqual(says({ status: "stuck" }), ["nomatch", "No track on this machine matches.", "Clear filters"]);
  assert.deepEqual(screenOf({ ...AT, q: "other" }, { home }).groups.flatMap((g) => g.rows.map((r) => r.key)), ["i"]);
  assert.equal(txt(one(page({ q: "other" }, { home }).filter((n) => has(n, "htop")).flatMap((n) => walk(n.kids)), "hresult")), "1 of 2+ tracks");
});

test("with a machine that is not read, each count with a plus says what it may leave out", () => {
  const home = farHome([], { why: "x." }), list = page({}, { home }), floor_ = page({ shape: "floor" }, { home: farHome([FAR("needs", { t: T("needs", "answer", { phase: { at: 2, word: "Building" } }) })], { why: "x." }), width: 1600 });
  const picks = list.filter((n) => has(n, "hchoice") && n.props["data-repo"]).map((n) => n.props["aria-label"]);
  assert.deepEqual(picks, ["All repos, 0+ working, 0+ need you", "a, 0+ working, 0+ need you", "b, 0+ working, 0+ need you"]);
  const busy = page({}, { home: farHome([], { why: "x." }, { lanes: [{ key: "flight", rows: [ROW(T("work"), { key: "w" })] }] }) });
  assert.equal(busy.find((n) => n.props["data-repo"] === "a").props["aria-label"], "a, 1+ working, 0+ need you");
  assert.equal(txt(one(walk(busy.find((n) => n.props["data-repo"] === "a").kids), "gr")), "1+");
  // The rail's and the phone bar's numbers, the result line and the Needs you link.
  assert.deepEqual([...new Set(titled(list).map((n) => n.props.class))].filter((c) => c !== "hchoice").sort(), ["hneeds", "hresult", "num"]);
  assert.equal(titled(list).filter((n) => has(n, "num")).length, 4); // Home and Done in both bars: the Backlog's number has no plus
  assert.deepEqual(titled(floor_).filter((n) => n.tag === "small").map(txt), ["0+ this week"]);
  assert.equal(needsSay(1, farHome([FAR("needs")], { why: "x." }))[0], "1+"); // a kept row counts
});

test("a heading of a repository that is not here says Can't tell while a machine is not read", () => {
  const idle = FAR("idle", { lane: "flight", machine: "other", t: T("idle", null, { repo: { root: null, label: "far", icon: "box" } }) });
  const says = (m) => screenOf(AT, { home: HOME([], { machines: [{ name: "mini", why: null, note: null, old: false, at: null, reading: false, rows: [], ...m }, { name: "other", why: null, note: null, old: false, at: null, reading: false, rows: [idle] }] }) }).groups.find((g) => g.label === "far").idle;
  assert.deepEqual([says({ why: "x." }), says({})], ["Can't tell", "Idle"]);
  const own = farHome([], { why: "x." }, { lanes: [{ key: "flight", rows: [ROW(T("idle", null, { repo: null }), { key: "own" })] }] }); // a row of this machine with no repository folder
  assert.equal(screenOf(AT, { home: own }).groups.find((g) => g.label === "No repo").idle, "Idle on this machine");
});

test("pending checks block a recommended merge and distinguish review actions", () => {
  const pending = ROW(T("needs", "merge", { pr: { number: 7, draft: false, checks: "running" } }), { ask: { requests: [Q()] } });
  assert.equal(buttonOf(pending).button.kind, "open");
  const open = draw(pending, { open: true });
  assert.ok(open.some((n) => txt(n).includes("Waiting for checks")));
  assert.ok(open.some((n) => n.tag === "button" && n.props.disabled && txt(n) === "Merge"));
  assert.equal(buttonOf(ROW(T("needs", "review"))).button.label, "Review PR");
});

test("pending checks preserve other choices and leave passed checks actionable", () => {
  for (const checks of ["passed", "failed", null]) {
    const row = ROW(T("needs", "merge", { pr: { number: 7, checks } }), { ask: { requests: [Q()] } });
    assert.equal(buttonOf(row).button.kind, "post", String(checks));
  }
  const pending = ROW(T("needs", "merge", { pr: { number: 7, checks: "running" } }), { ask: { requests: [Q(), Q({ id: "q2", kind: "question" })] } });
  const open = draw(pending, { open: true });
  assert.equal(open.filter((n) => n.tag === "button" && n.props.name === "pick" && n.props.disabled).length, 1);
  assert.ok(open.some((n) => n.tag === "button" && n.props.value === "Send back" && !n.props.disabled));
});

test("open row keeps a long summary whole and says a repeated question once", () => {
  const line = "A long explanation that will be truncated in a narrow row, and has a unique ending.";
  const row = ROW(T("needs", "answer", { line }), { ask: { requests: [Q({ kind: "question", questions: [{ html: "<p>Go?</p>", choices: [] }] })] } });
  const open = draw(row, { open: true });
  assert.ok(open.some((n) => has(n, "why") && txt(n) === line));
  assert.ok(!open.some((n) => has(n, "hnt") && txt(n) === line));
});

test("row actions distinguish starting a review and preserve pending alternatives", () => {
  const row = ROW(T("idle"), { acts: [{ label: "Review", post: "/next", fields: { step: "Review" } }] });
  assert.equal(buttonOf(row).button.label, "Start review");
  assert.equal(doing("Start review"), "Starting…");
  assert.ok(draw(row, { open: true }).some((n) => n.tag === "button" && txt(n) === "Start review"));
  const pending = ROW(T("needs", "merge", { pr: { number: 7, checks: "running" } }), { ask: { requests: [Q()] } });
  const list = floor({}, { home: HOME([pending]), open: pending.key });
  assert.ok(list.some((n) => has(n, "hstatus") && txt(n) === "Waiting for checks"));
  assert.ok(list.some((n) => n.tag === "button" && n.props.value === "Merge" && n.props.disabled));
});

test("Done shows an adverse outcome", () => {
  const row = ROW(T("done", null, { line: "Release failed: service unavailable" }), { lane: "done" });
  const list = page({ view: "done" }, { home: HOME([], { lanes: [{ key: "done", rows: [row] }] }) });
  assert.ok(list.some((n) => has(n, "hsb2") && txt(n) === row.t.line));
  assert.equal(txt(one(list, "hstatus")), "Not live");
  assert.ok(list.some((n) => has(n, "hmore")));
});

test("a pending merge preserves other context without the generated ready claim", () => {
  const request = reqOf({ kind: "build", questions: [{ text: "PR #7 is ready. Merge it?" }], choices: [["Merge PR #7"]], actions: ["merge"] });
  const row = ROW(T("needs", "merge", { line: "PR #7 is ready: the merge is your decision · Keep this", pr: { number: 7, checks: "running" } }), { ask: { requests: [request] } });
  const open = draw(row, { open: true });
  assert.equal(txt(one(open, "why")), "Keep this");
  assert.doesNotMatch(JSON.stringify(one(open, "q").props), /is ready/);
  assert.equal(txt(one(draw(row), "hnt")), "Keep this");
});

test("a generated review line and question do not echo the PR or the open prompt", () => {
  const row = ROW(T("needs", "review", { line: "review PR #7", pr: { number: 7 } }));
  assert.ok(!draw(row).some((n) => has(n, "hnt") && txt(n)));
  const question = ROW(T("needs", "answer", { line: "Go?" }), { ask: { requests: [reqOf({ kind: "question", questions: [{ text: "Go?" }], choices: [["Yes"]] })] } });
  assert.ok(!draw(question, { open: true }).some((n) => has(n, "why")));
});

test("all issue numbers are searchable and link to their repository", () => {
  const row = ROW(T("work", null, { issue: 1, issues: [1, 2], issueRepo: "owner/repo" }), { lane: "flight" });
  assert.equal(screenOf({ ...AT, q: "#2" }, { home: HOME([row]) }).groups[0].rows[0], row);
  const links = draw(row).filter((n) => n.tag === "a" && n.props.href?.includes("/issues/"));
  assert.deepEqual(links.map((n) => [n.props.href, n.props.target, n.props.rel, n.props["data-out"]]), [["https://github.com/owner/repo/issues/1", "_blank", "noreferrer", undefined], ["https://github.com/owner/repo/issues/2", "_blank", "noreferrer", undefined]]);
  assert.equal(draw(ROW(T("work", null, { issues: [1], issueRepo: null }))).filter((n) => n.tag === "a" && n.props.href?.includes("/issues/")).length, 0);
});

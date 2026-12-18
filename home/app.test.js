import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { ICONS } from "./app/icons.js";

const VENDOR = new URL("./vendor/htm-preact.mjs", import.meta.url);
const rq = (path) => ({ method: "GET", path, query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {} });
const app = () => { const f = fakeCore(); seed(f); return createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" }); };

test("the vendor file is the one a person reviewed", () => {
  const b = readFileSync(VENDOR);
  assert.ok(
    createHash("sha256").update(b).digest("hex") === "72284e8e9079c87817145df1110f74e8a2aa040b2fc384922e18dfcb46fc1fd7" && b.length === 13194,
    "home/vendor/htm-preact.mjs changed: a vendor update is a pull request of its own that a person reviews",
  );
});

test("the vendor file exports Preact, its hooks and htm, and does no I/O", async () => {
  const m = await import("./vendor/htm-preact.mjs");
  assert.deepEqual(Object.keys(m).sort(), "h html render Component createContext useState useReducer useEffect useLayoutEffect useRef useImperativeHandle useMemo useCallback useContext useDebugValue useErrorBoundary".split(" ").sort());
  const text = readFileSync(VENDOR, "utf8");
  for (const bad of ["fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "eval(", "new Function", "import(", "document.cookie", "localStorage"]) assert.ok(!text.includes(bad), bad);
});

test("the vendor file and the app's files are served; nothing else is", async () => {
  const a = app();
  for (const p of ["/vendor/htm-preact.mjs", "/app/icons.js"]) {
    const r = await a(rq(p));
    assert.equal(r.status, 200, p);
    assert.equal(r.headers["content-type"], "text/javascript; charset=utf-8");
  }
  for (const p of ["/app/nope.js", "/app/../server.js", "/app/%2e%2e/server.js", "/vendor/markdown-it.cjs"]) assert.equal((await a(rq(p))).status, 404, p);
});

test("every icon page.js uses is in ICONS", () => {
  const src = readFileSync(new URL("./page.js", import.meta.url), "utf8") + readFileSync(new URL("./model.js", import.meta.url), "utf8");
  const names = new Set([...src.matchAll(/\bicon\("([a-z-]+)"/g)].map((m) => m[1]));
  assert.ok(names.has("plus") && names.has("loader"));
  for (const n of names) assert.ok(n in ICONS, n);
});

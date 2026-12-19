import { test } from "node:test";
import assert from "node:assert/strict";
import { chatMarkdown, markdown, markdownLines } from "./markdown.js";
import { CSS } from "./page.js";

test("headings, lists and tables become HTML", () => {
  const h = markdown("# Title\n\n- one\n\n| a | b |\n|---|---|\n| 1 | 2 |\n");
  for (const s of ["<h1>Title</h1>", "<li>one</li>", "<table>", "<td>1</td>"]) assert.ok(h.includes(s), s);
});

test("HTML in the text stays text", () => {
  const h = markdown('<script>alert(1)</script>\n\n<form action="/answer"><button>Go</button></form>\n\nx <img src=x onerror=alert(1)>');
  for (const s of ["<script", "<form", "<button", "<img"]) assert.ok(!h.includes(s), s);
  assert.ok(h.includes("&lt;script&gt;"));
});

test("only an http link is a link, and it opens a new tab", () => {
  const h = markdown("[a](javascript:alert(1)) [b](JaVaScRiPt:alert(1)) [c](data:text/html,x) [d](/archive) <javascript:alert(1)>");
  assert.ok(!h.includes("<a "), h);
  assert.ok(markdown("[ok](https://example.com/x)").includes('<a href="https://example.com/x" target="_blank" rel="noreferrer">ok</a>'));
});

test("a picture is not loaded, and no text is an empty page", () => {
  assert.ok(!markdown("![p](https://example.com/x.png)").includes("<img"));
  assert.equal(markdown(null), "");
});

test("markdownLines keeps a single newline as a line break, and markdown does not", () => {
  assert.ok(markdownLines("one\ntwo").includes("<br>"));
  assert.ok(!markdown("one\ntwo").includes("<br>"));
  assert.ok(markdownLines('<script>alert(1)</script>').includes("&lt;script&gt;"));
});

test("a table's column alignment is a class, never a style attribute (style-src 'self')", () => {
  const src = "| a | b | c | d |\n|:--|:-:|--:|---|\n| 1 | 2 | 3 | 4 |\n";
  for (const f of [markdown, markdownLines]) {
    const h = f(src);
    assert.ok(!h.includes(" style="), h);
    for (const s of ['<th class="al-left">', '<th class="al-center">', '<th class="al-right">', '<td class="al-right">3</td>', "<td>4</td>"]) assert.ok(h.includes(s), s);
  }
  for (const k of ["left", "center", "right"]) assert.ok(CSS.includes(`:is(.doc,.q) :is(th,td).al-${k}{text-align:${k}}`), k);
});

const urlOf = (f) => "/i?" + new URLSearchParams({ f });
const drawn = (text) => [...chatMarkdown(text, urlOf).matchAll(/<a class="pic" href="([^"]*)" target="_blank" rel="noreferrer"><img src="([^"]*)" alt="([^"]*)" loading="lazy"><\/a>/g)].map(([, href, src, alt]) => {
  assert.equal(href, src);
  return [new URLSearchParams(src.slice(3)).get("f"), alt];
});

test("chatMarkdown: a long run of the character that stands for emphasis costs linear time, and a path still starts after one", () => {
  const t0 = Date.now(), out = chatMarkdown("\u{e000}".repeat(200000), urlOf);
  assert.ok(Date.now() - t0 < 2000 && typeof out === "string");
  assert.ok(chatMarkdown("_x_/a.png", urlOf).includes('<a class="pic"'));
  assert.ok(chatMarkdown("dir/_x_.png", urlOf).includes('<a class="pic"'));
});

test("chatMarkdown draws a file that the agent names", () => {
  for (const [text, ...want] of [
    ["see shots/a.png.", ["shots/a.png", "shots/a.png"]], ["./a.png", ["./a.png", "./a.png"]], ["../x/a.JPEG", ["../x/a.JPEG", "../x/a.JPEG"]], ["(/abs/a.webp)", ["/abs/a.webp", "/abs/a.webp"]],
    ["![x](a_b.png)", ["a_b.png", "x"]], ["![a *b* c](_a_/b.gif)", ["_a_/b.gif", "a *b* c"]], ["a ![x](a.png) b.png", ["a.png", "x"], ["b.png", "b.png"]], ["![](a.png)", ["a.png", "a.png"]],
    ["a_b_c.png", ["a_b_c.png", "a_b_c.png"]], ["dir/_x_.png", ["dir/_x_.png", "dir/_x_.png"]], ["_x_/a.png", ["_x_/a.png", "_x_/a.png"]], ["dir/__x__/a.png", ["dir/__x__/a.png", "dir/__x__/a.png"]],
    ["**shots/a.png**", ["shots/a.png", "shots/a.png"]], ["_shots/a.png_", ["shots/a.png", "shots/a.png"]],
    ["| a |\n|---|\n| t/a.png |", ["t/a.png", "t/a.png"]], ['![say "<hi>" & go](a.png)', ["a.png", "say &quot;&lt;hi&gt;&quot; &amp; go"]],
  ]) assert.deepEqual(drawn(text), want, text);
  assert.ok(chatMarkdown("_shots/a.png_", urlOf).includes('<em><a class="pic"'));
  const cut = chatMarkdown("dir/_x.png foo_ end", urlOf); // the emphasis began inside the path: what is left of it is text again
  assert.ok(!cut.includes("em>") && cut.includes("</a> foo_ end"), cut);
});

test("chatMarkdown leaves everything else as markdown() draws it", () => {
  for (const text of ["§shots/a.png§", "§§§\nshots/a.png\n§§§", "§x§/a.png", "[shots/a.png](https://x/y)", "[_a_/b.png](https://x/y)", "https://x/a.png", "https://x/_b_/a.png", "https://x/~u/a.png?b=c.png", "<https://x/a.png>",
    "[a](https://x/a.png)", "![a](https://x/y.png)", "data:image/png;base64,AAAA", "![a](data:image/png;base64,AAAA)", "javascript:x.png", "![a](javascript:x.png)", "![a](file:///x/y.png)", "~/x/a.png",
    "file.pngx", "a.png/b", "*.png", "the .png files", "_a_ **b** c_d_e", "# T\n\n- one\n\n<img src=x>"].map((t) => t.replaceAll("§", "\x60"))) {
    const h = chatMarkdown(text, urlOf);
    assert.equal(h, markdown(text), text);
    assert.ok(!h.includes("<img"), text);
  }
  assert.equal(chatMarkdown(null, urlOf), "");
});

test("a long line with no path costs chatMarkdown little more than markdown()", () => {
  for (const unit of ["1,", "a", "a.", "@", "/", "![a", "_a_ ", "_a_/b.png "]) {
    const text = unit.repeat(20000), start = Date.now();
    markdown(text);
    const plain = Date.now();
    chatMarkdown(text, urlOf);
    assert.ok(Date.now() - plain < 1000 + 3 * (plain - start), unit);
  }
});

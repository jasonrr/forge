import { test } from "node:test";
import assert from "node:assert/strict";
import { markdown, markdownLines } from "./markdown.js";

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

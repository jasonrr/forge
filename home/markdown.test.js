import { test } from "node:test";
import assert from "node:assert/strict";
import { chatMarkdown, markdown, markdownLines, markdownPlain } from "./markdown.js";
import { problemParts } from "./page.js";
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

test("markdownPlain keeps a command's words, links a bare http address, and lets no HTML or other link through", () => {
  assert.equal(markdownPlain("rm build/*.o and dist/*.whl then python -m pkg.__main__"), "<p>rm build/*.o and dist/*.whl then python -m pkg.__main__</p>\n");
  assert.equal(markdownPlain("# of errors is 0"), "<p># of errors is 0</p>\n");
  assert.ok(markdownPlain("[error]: https://example.com/x").includes("[error]: <a href=\"https://example.com/x\""));
  const links = markdownPlain("see https://github.com/o/r/pull/7. Ask www.x.com a@b.co ftp://x.y/z mailto:a@b.co");
  assert.equal(links.match(/<a /g).length, 1);
  assert.ok(links.includes('<a href="https://github.com/o/r/pull/7" target="_blank" rel="noreferrer">https://github.com/o/r/pull/7</a>.'), links);
  const hostile = markdownPlain("run `curl https://a.b` <script>x</script> <img src=x onerror=y> [a](javascript:alert(1)) ![p](https://a.b/p.png)\none\ntwo");
  assert.ok(hostile.includes("<code>curl https://a.b</code>") && hostile.includes("&lt;script&gt;") && hostile.includes("<br>"), hostile);
  assert.ok(!/<script|<img|href="javascript:/.test(hostile), hostile);
  assert.ok(markdownPlain("1. one\n2. two").includes("<ol>"));
  assert.ok(markdownPlain("docker run \\\n  img").includes("run \\<br>"), markdownPlain("docker run \\\n  img"));
  assert.equal(markdownPlain("find . -name \\*.pyc -exec rm {} \\; a\\|b"), "<p>find . -name \\*.pyc -exec rm {} \\; a\\|b</p>\n");
  assert.equal(markdownPlain("~~x~~ &copy;"), "<p>~~x~~ &amp;copy;</p>\n");
});

test("markdownPlain shows a link's address as written and keeps the words of a fence's opening line", () => {
  for (const url of ["https://api.x.com/s?q=a%20b%22c", "https://xn--80ak6aa92e.com"]) assert.ok(markdownPlain(url).includes(`>${url}</a>`), markdownPlain(url));
  assert.equal(markdownPlain("```gcloud run deploy api --no-traffic\n```"), "<pre><code>gcloud run deploy api --no-traffic\n</code></pre>\n");
  assert.equal(markdownPlain("~~~kubectl apply <f>\nx\n~~~"), "<pre><code>kubectl apply &lt;f&gt;\nx\n</code></pre>\n");
  assert.equal(markdownPlain("```make\n```"), "<pre><code>make\n</code></pre>\n");
  assert.equal(markdownPlain("```sh\n<b>\n```"), "<pre><code>&lt;b&gt;\n</code></pre>\n");
});

test("problemParts: only the second line's GitHub pull request address becomes a short link", () => {
  const html = (problem) => problemParts(problem).map((p) => p.html).join("");
  const url = "https://github.com/o/r/pull/7";
  for (const problem of [`Merged.\nx\n${url}`, `${url}`, "Merged.\nhttps://evil.example/o/r/pull/7", `Merged.\n${url}/files`, `Steps:\n\`\`\`\ncurl \\\n${url}\n\`\`\``]) assert.ok(!html(problem).includes("Open PR"), html(problem));
  assert.ok(html(`Merged.\n${url}\nSteps: none.`).includes(">Open PR #7</a>"));
});

test("problemParts: a problem's text is labelled parts of safe HTML, and the pull request's own line is a short link", () => {
  const parts = problemParts("Merged.\nhttps://github.com/o/r/pull/7\nSteps: run `x` <script>alert(1)</script> [a](javascript:alert(1))\nWho: Jason, see https://example.com/doc.");
  assert.deepEqual(parts.map((p) => p.label), [null, "Steps", "Who"]);
  assert.ok(parts[0].html.includes('<a href="https://github.com/o/r/pull/7" target="_blank" rel="noreferrer">Open PR #7</a>'), parts[0].html);
  assert.ok(parts[1].html.includes("<code>x</code>") && parts[1].html.includes("&lt;script&gt;") && !parts[1].html.includes("<script") && !parts[1].html.includes('href="javascript:'), parts[1].html);
  assert.ok(parts[2].html.includes('<a href="https://example.com/doc"'), parts[2].html);
});

test("chat resolves safe relative links on the track branch and still draws pictures locally", () => {
  const render = (target, repoUrl = "https://git.example/o/r") => chatMarkdown(`[doc](${target}) ![p](a.png)`, f => "/pic/" + f, { repoUrl, branch: "feat/a" });
  assert.match(render("./docs/a.md#test"), /href="https:\/\/git.example\/o\/r\/blob\/feat\/a\/docs\/a.md#test" target="_blank".*src="\/pic\/a.png"/);
  for (const t of ["..#a", "..?x", "docs/..#x", "../x", "%2e%2E/x", "%252e%252e/x", "/x", "//x", "a/%2f../x", "javascript:x", "file:x", "a\\..\\x"]) assert.doesNotMatch(render(t), /<a href=/, t);
  assert.doesNotMatch(render("README.md", "javascript:bad"), /<a href=/);
});

const P = "docs/decisions/2026-12-24-x-mockup/page.html", ID = "2026-12-24-x-mockup/page.html";
const mockupHref = (id) => "/track?repo=%2Fr&path=%2Fw%2Ffeat-x&tab=design#m-" + id;
const HREF = 'href="' + mockupHref(ID).replaceAll("&", "&amp;") + '"';
const INSTANCES = [{ repoUrl: "https://git.example/o/r", branch: "feat/a" }, {}];
const chat = (text, more) => chatMarkdown(text, urlOf, { ...more, track: "/w/feat-x", mockupHref });
test("chatMarkdown lets markdown-it read a [label](mockup path) link, in each of its forms", () => {
  for (const more of INSTANCES) {
    for (const [text, words] of [
      [`[x](${P} "title")`, "x"], [`[x](<${P}>)`, "x"], [`[see \`code\`](${P})`, "see <code>code</code>"], [`[l](${P}#frag)`, "l"], [`[**bold** label](${P})`, "<strong>bold</strong> label"],
    ]) assert.equal(chat(text, more), `<p><a ${HREF}>${words}</a></p>\n`, text);
  }
});

test("chatMarkdown links a mockup's path to the Design tab, and only that shape", () => {
  for (const more of INSTANCES) {
    for (const [text, words] of [
      [`[the page](${P})`, "the page"], [`[the page](./${P})`, "the page"], [`see ${P} now`, P], [`${P} is it`, P], [`see ${P}.`, P], [`see ./${P}`, "./" + P],
      [`see /w/feat-x/${P} now`, "/w/feat-x/" + P], [`see \`${P}\``, `<code>${P}</code>`], [`\`./${P}\``, `<code>./${P}</code>`], [`\`/w/feat-x/${P}\``, `<code>/w/feat-x/${P}</code>`],
    ]) {
      const out = chat(text, more);
      assert.equal(out.split("<a ").length, 2, text);
      assert.ok(out.includes(`<a ${HREF}>${words}</a>`), text + " " + out);
      assert.doesNotMatch(out, /target=|blob\//, text);
    }
    assert.ok(chat(`see ${P}.`, more).includes("</a>."));
    const odd = "docs/decisions/a-_x_-mockup/page.html";
    assert.ok(chat("see " + odd, more).includes(`#m-a-_x_-mockup/page.html">${odd}</a>`), "emphasis");
    assert.ok(chatMarkdown("see /w/a_b_/" + P, urlOf, { ...more, track: "/w/a_b_", mockupHref }).includes(`${HREF}>/w/a_b_/${P}</a>`), "a track with an underscore");
    for (const text of [`https://github.com/o/r/blob/b/${P}`, `/other/tree/${P}`, `${P}.bak`, `x${P}`, `${P}/more`, `\`\`\`\n${P}\n\`\`\``, `\`see ${P}\``, "docs/decisions/2026-12-24-x-mockup/Bad Name.html", "docs/a.md", `![a](${P})`])
      assert.equal(chat(text, more), chatMarkdown(text, urlOf, more), text);
    for (const text of [`"${P}"`, `<${P}>`, `javascript:x ${P} "onclick=1`]) {
      const out = chat(text, more);
      assert.deepEqual([...out.matchAll(/<a ([^>]*)>/g)].map((m) => m[1]), [HREF], text);
    }
  }
  assert.doesNotMatch(chatMarkdown(P, urlOf, {}), /<a /); // no mockupHref: as before
  assert.doesNotMatch(chatMarkdown(`[a](${P})`, urlOf, {}), /<a /);
  for (const draw of [markdown, markdownLines, markdownPlain]) for (const text of [P, `[a](${P})`, `\`${P}\``]) assert.doesNotMatch(draw(text), /<a /, text);
});

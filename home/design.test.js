import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { cssVars, themed, COLORS, TONES, TONE_LABEL } from "./design.js";
import { CSS } from "./page.js";
import { CHAT_CSS } from "./chat-page.js";

test("cssVars writes the sizes web Home reads", () => {
  const v = cssVars();
  for (const s of ["--r-md:6px", "--t-base:13px", "--t-xxl:20px", "--s-4:16px"]) assert.ok(v.includes(s), s);
});

test("every tone has a label", () => {
  for (const t of TONES) assert.ok(TONE_LABEL[t], t);
});

test("design.js imports nothing", () => {
  assert.doesNotMatch(readFileSync(new URL("./design.js", import.meta.url), "utf8"), /\bimport\b/);
});

test("each colour of the lists is written once, for light and for dark, and follows color-scheme", () => {
  const v = cssVars();
  for (const [name, pair] of Object.entries(COLORS)) { assert.equal(pair.length, 2, name); assert.ok(v.includes(`--f-${name}:light-dark(${pair[0]},${pair[1]})`), name); }
  for (const css of [CSS, CHAT_CSS]) assert.doesNotMatch(css, /prefers-color-scheme/); // a rule of its own would not follow the switch
  assert.ok(CSS.includes(":root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}"));
});

test("a browser that does not know light-dark() gets the light page: each colour is plain first, and light-dark() stands only inside its @supports block", () => {
  assert.equal(themed(":root{color-scheme:light dark;--a:light-dark(#fff,#000);--b:light-dark(var(--a),#1e1e21)}"), ":root{color-scheme:light;--a:#fff;--b:var(--a)}\n@supports(color:light-dark(#000,#fff)){:root{color-scheme:light dark;--a:light-dark(#fff,#000);--b:light-dark(var(--a),#1e1e21)}}");
  for (const css of [CSS, CHAT_CSS]) {
    const from = css.indexOf("@supports(color:light-dark(#000,#fff)){"), to = css.indexOf("}}", from), names = (s) => [...s.matchAll(/(--[\w-]+):/g)].map((m) => m[1]);
    assert.ok(from > 0);
    assert.doesNotMatch(css.slice(0, from) + css.slice(to), /light-dark\(/);
    assert.deepEqual(names(css.slice(0, from)), names(css.slice(from, to)));
  }
  assert.ok(CSS.startsWith(":root{") && CSS.slice(0, CSS.indexOf("@supports")).includes("--f-ink:#191b1a;"));
});

test("the text colours can be read on each surface, in light and in dark (4.5 to 1)", () => {
  const lum = (hex) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
  for (const [text, on] of [["ink", ["rail", "plate", "hi", "tone"]], ["mid", ["rail", "plate", "hi", "tone"]], ["mute", ["rail", "plate", "hi"]], ["yout", ["rail", "plate"]], ["runt", ["rail", "plate"]], ["red", ["plate"]], ["pt", ["pcap"]], ["capt", ["cap"]]])
    for (const s of on) for (const i of [0, 1]) assert.ok(ratio(COLORS[text][i], COLORS[s][i]) >= 4.5, `${text} on ${s} ${i ? "dark" : "light"}: ${ratio(COLORS[text][i], COLORS[s][i]).toFixed(2)}`);
});

test("words on the phone's glass bars can be read over a yellow button and over solid text (4.5 to 1)", () => {
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const lum = (c) => { const [r, g, b] = c.map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
  const over = (top, under) => { const a = parseInt(top.slice(7, 9), 16) / 255; return rgb(top).map((v, i) => v * a + under[i] * (1 - a)); }; // a colour with an alpha, on what is under it
  const strong = (c, s = 1.8) => { const grey = 0.213 * c[0] + 0.715 * c[1] + 0.072 * c[2]; return c.map((v) => Math.min(255, Math.max(0, grey + (v - grey) * s))); }; // saturate(180%), as in page.js
  assert.ok(CSS.includes("backdrop-filter:blur(8px) saturate(180%)") && CSS.includes("background:var(--f-glass)"));
  for (const [rule, text] of [[".hfilter .phone{", "ink"], [".hfilter .z{", "ink"], [".hfilter b{", "yout"], [".hviews a{", "ink"]]) { // the colours measured below are the ones drawn
    const at = CSS.indexOf(rule);
    assert.ok(at >= 0 && CSS.slice(at, CSS.indexOf("}", at)).includes(`color:var(--f-${text})`), rule);
  }
  for (const i of [0, 1]) for (const [text, behind] of [["ink", "pcap"], ["ink", "ink"], ["ink", "plate"], ["yout", "pcap"], ["yout", "plate"]]) { // a count over solid text is left out: blurred letters are never one solid colour
    const r = ratio(rgb(COLORS[text][i]), over(COLORS.glass[i], strong(rgb(COLORS[behind][i]))));
    assert.ok(r >= 4.5, `${text} on glass over ${behind} ${i ? "dark" : "light"}: ${r.toFixed(2)}`);
  }
});

test("the status control of a row, which opens the row, shows an underline and never a filled box; the keyboard focus has a small outline", () => {
  const rules = [...CSS.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((m) => m[1].includes(".hmore")).map((m) => [m[1].trim(), m[2]]);
  const bodyOf = (selector) => rules.find(([s]) => s === selector)?.[1] ?? "";
  assert.match(bodyOf(".hmore"), /-webkit-tap-highlight-color:transparent/);
  assert.equal(bodyOf(".hmore:is(:hover,:active)"), "background:none;text-decoration:underline;text-underline-offset:3px"); // background:none beats button:hover
  for (const [s, body] of rules) assert.doesNotMatch(body, /background:(?!none)/, s);
  assert.match(bodyOf(".hmore:focus-visible"), /outline:0;text-decoration:underline/);
  assert.match(bodyOf(".hmore:focus-visible::after"), /position:absolute;.*outline:2px solid var\(--f-focus\)/); // out of the layout: the row does not shift
});

test("the CSS has no class that nothing draws", () => {
  const code = ["app/views.js", "app/settings.js", "app/chat.js", "app/main.js", "app/motion.js", "app/taps.js", "app/logic.js", "markdown.js", "page.js", "chat-page.js"]
    .map((f) => readFileSync(new URL("./" + f, import.meta.url), "utf8").replace(/^(export )?const [A-Z_]*(CSS|SLIM) = `[^]*?`;$/gm, "")).join("\n");
  const classes = new Set([...(CSS + CHAT_CSS).replace(/url\([^)]*\)/g, "").matchAll(/\.([a-z][\w-]*)/gi)].map((m) => m[1]));
  // The first letters of a class that the code puts together: a tone or an open tab, a table cell, a word of highlighted code, a status group, a width, a part of the strip.
  const made = /^(t|al|g|x|p)-|^[wb]\d$/;
  assert.deepEqual([...classes].filter((c) => !made.test(c) && !new RegExp("(?<![\\w-])" + c + "(?![\\w-])").test(code)), []);
});

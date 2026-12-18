// Markdown as HTML for the Track page. The one text in home/ that does not pass through esc (page.js): an agent or a pull request wrote it, and a link or a
// button that works in Home's own page could tap Release now. So: no HTML from the text (html: false), no pictures, and only http(s) links, in a new tab.
import { createRequire } from "node:module";
const MarkdownIt = createRequire(import.meta.url)("./vendor/markdown-it.cjs"); // markdown-it 14.3.3, dist/markdown-it.min.js, unchanged (MIT: vendor/markdown-it.LICENSE)

const instance = (breaks) => {
  const m = new MarkdownIt({ html: false, breaks }).disable("image");
  m.validateLink = (url) => /^https?:\/\//i.test(url);
  m.renderer.rules.link_open = (tokens, i, options, _env, self) => {
    tokens[i].attrSet("target", "_blank"); tokens[i].attrSet("rel", "noreferrer");
    return self.renderToken(tokens, i, options);
  };
  // A table's column alignment: markdown-it writes style="text-align:..." (blocked by style-src 'self'), so it becomes a class; the rules are in CSS (page.js).
  for (const tag of ["th_open", "td_open"]) m.renderer.rules[tag] = (tokens, i, options, _env, self) => {
    const t = tokens[i], al = /^text-align:(left|center|right)$/.exec(t.attrGet("style") ?? "")?.[1];
    t.attrs = (t.attrs ?? []).filter(([k]) => k !== "style");
    if (al) t.attrSet("class", "al-" + al);
    return self.renderToken(tokens, i, options);
  };
  return m;
};

const md = instance(false);
// A request's question is an agent's or the engine's text, plain lines included (the engine's blocked note is labelled lines): one newline stays one line break.
const mdLines = instance(true);

export const markdown = (text) => md.render(String(text ?? ""));
export const markdownLines = (text) => mdLines.render(String(text ?? ""));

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
  return m;
};

const md = instance(false);
// A request's question is an agent's or the engine's text, plain lines included (the engine's blocked note is labelled lines): one newline stays one line break.
const mdLines = instance(true);

export const markdown = (text) => md.render(String(text ?? ""));
export const markdownLines = (text) => mdLines.render(String(text ?? ""));

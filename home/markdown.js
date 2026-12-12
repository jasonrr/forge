// Markdown as HTML for the Track page. The one text in home/ that does not pass through esc (page.js): an agent or a pull request wrote it, and a link or a
// button that works in Home's own page could tap Release now. So: no HTML from the text (html: false), no pictures, and only http(s) links, in a new tab.
import { createRequire } from "node:module";
const MarkdownIt = createRequire(import.meta.url)("./vendor/markdown-it.cjs"); // markdown-it 14.3.3, dist/markdown-it.min.js, unchanged (MIT: vendor/markdown-it.LICENSE)

const md = new MarkdownIt({ html: false }).disable("image");
md.validateLink = (url) => /^https?:\/\//i.test(url);
md.renderer.rules.link_open = (tokens, i, options, _env, self) => {
  tokens[i].attrSet("target", "_blank"); tokens[i].attrSet("rel", "noreferrer");
  return self.renderToken(tokens, i, options);
};

export const markdown = (text) => md.render(String(text ?? ""));

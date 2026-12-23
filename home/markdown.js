// Markdown as HTML for the Track page, and a problem row's text on Home. The one text in home/ that does not pass through esc (page.js): an agent or a pull request wrote it, and a link or a
// button that works in Home's own page could tap Release now. So: no HTML from the text (html: false), no pictures, and only http(s) links, in a new tab.
import { createRequire } from "node:module";
const MarkdownIt = createRequire(import.meta.url)("./vendor/markdown-it.cjs"); // markdown-it 14.3.3, dist/markdown-it.min.js, unchanged (MIT: vendor/markdown-it.LICENSE)

const instance = (breaks, plain = false) => {
  const m = new MarkdownIt({ html: false, breaks, linkify: plain }).disable("image");
  // plain: the engine's own words, often with commands in them. Only code, lists, links and line breaks are drawn, so a *, a _, a backslash, a ~~ or a &copy; stays as written,
  // a line that starts with # is no heading and "[x]: address" is no link definition; a bare http(s) address is a link (validateLink below refuses every other kind).
  // A link also shows as written, not decoded (%22, an xn-- name), and a fence's opening line keeps its words: its info string is drawn when it holds a space or the block is empty.
  if (plain) {
    m.normalizeLinkText = (url) => url;
    m.renderer.rules.fence = (tokens, i) => {
      const { info, content } = tokens[i], line = info.trim();
      return `<pre><code>${m.utils.escapeHtml(line && (/\s/.test(line) || !content) ? `${line}\n${content}` : content)}</code></pre>\n`;
    };
    m.disable(["emphasis", "heading", "lheading", "reference", "hr", "blockquote", "code", "table", "escape", "entity", "strikethrough"]); m.linkify.set({ fuzzyLink: false, fuzzyEmail: false, fuzzyIP: false });
  }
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
const mdPlain = instance(true, true);

const { escapeHtml } = md.utils; // not esc: page.js imports this file

// One picture of a chat. It opens in a new tab.
export const pic = (url, alt) => `<a class="pic" href="${escapeHtml(url)}" target="_blank" rel="noreferrer"><img src="${escapeHtml(url)}" alt="${escapeHtml(alt)}" loading="lazy"></a>`;

// The agent's message in a chat: markdown(), plus a picture for each file it names, as ![alt](file) or as a bare path.
// The rule reads an inline token's words as one string (src), because markdown-it splits dir/_x_.png into emphasis. In it CUT stands for what is not plain text
// (code, a link) and US for each "_" that became emphasis. An address (https://…) is matched first, so no part of it is taken for a path. A bare path begins
// only where no character of a path is before it, so a long line is not read again from each of its characters.
const CUT = "\u{fffc}", US = "\u{e000}";
const NAMED = /(?<![\w+.-])[a-z][\w+.-]*:\/\/[^\s\u{fffc}]*|!\[([^\[\]\u{fffc}]*)\]\(([^\s()<>\u{fffc}]+)\)|(?<![\w@%+.,\/:~\u{fffc}\u{e000}-])([\w@%+.,\/\u{e000}-]+\.(?:png|jpe?g|gif|webp))(?![\w\/])/giu;
const SCHEME = /^[a-z][a-z0-9+.-]*:/i;
const words = (s) => s.replaceAll(US, "_");

const drawPictures = (state) => {
  for (const block of state.tokens) {
    if (block.type !== "inline") continue;
    const parts = [], open = [], marks = new Map(); // parts: each child and its place in src; mate: the other end of an emphasis; marks: the emphasis at a place
    let src = "", links = 0;
    for (const token of block.children) {
      const part = { token, at: src.length };
      if (token.type === "link_open") links++;
      if (links === 0 && token.type === "text") { part.text = true; src += token.content; }
      else if (links === 0 && token.type === "softbreak") src += "\n";
      else if (links === 0 && /^(em|strong|s)_(open|close)$/.test(token.type)) {
        src += token.markup.replaceAll("_", US);
        marks.set(part.at, part);
        if (token.nesting === 1) open.push(part);
        else { part.mate = open.pop(); part.mate.mate = part; }
      } else src += CUT;
      if (token.type === "link_close") links--;
      part.end = src.length;
      parts.push(part);
    }
    const found = [];
    for (const m of src.matchAll(NAMED)) {
      const end = m.index + m[0].length, target = m[2] ?? m[3];
      if (target === undefined || SCHEME.test(target)) continue;
      let at = m.index;
      while (marks.get(at)?.mate.at >= end) at = marks.get(at).end; // _shots/a.png_ is a path in emphasis; _x_/a.png is a path that begins with "_"
      const file = words(m[2] ?? src.slice(at, end));
      found.push({ at, end, html: pic(state.env.urlOf(file), words(m[1] || file)) });
    }
    if (!found.length) continue;
    let i = 0;
    for (const p of marks.values()) {
      while (found[i]?.end <= p.at) i++;
      p.inPath = found[i]?.at < p.end;
    }
    const out = [], put = (type, content) => { if (content) out.push(Object.assign(new state.Token(type, "", 0), { content })); };
    i = 0;
    for (const p of parts) {
      if (p.inPath) continue;
      if (p.mate?.inPath) { put("text", p.token.markup); continue; } // the other end of this emphasis is a part of a path
      if (!p.text) { out.push(p.token); continue; }
      let at = p.at;
      while (found[i]?.at < p.end) {
        const f = found[i];
        put("text", src.slice(at, f.at));
        put("html_inline", f.html);
        f.html = ""; // drawn once, at its first words
        at = Math.min(f.end, p.end);
        if (f.end > p.end) break;
        i++;
      }
      put("text", src.slice(at, p.end));
    }
    block.children = out;
  }
};
const mdChat = instance(false);
// After text_join: pictures are off and validateLink refuses a file's name, so by then ![x](a.png) is plain text in one token.
mdChat.core.ruler.after("text_join", "pictures", drawPictures);

// A relative link must stay below the branch. Refuse encoded separators and
// double escaping as well as traversal so a second URL decoder cannot change it.
const relative = url => /^(?:\.\/)?[\w.-]/.test(url) && !/(?:^|\/)\.\.(?:[\/?#]|$)|[:\\]|%(?:2e|2f|5c|25|3a)/i.test(url);
const mdRepo = instance(false);
const external = mdRepo.validateLink, link = mdRepo.renderer.rules.link_open;
mdRepo.validateLink = url => external(url) || relative(url);
mdRepo.renderer.rules.link_open = (tokens, i, options, env, self) => {
  const href = tokens[i].attrGet("href");
  if (!external(href)) tokens[i].attrSet("href", env.blob + href.replace(/^\.\//, ""));
  return link(tokens, i, options, env, self);
};
// Keep ![alt](path) in the text consumed by drawPictures, even with relative links enabled.
mdRepo.inline.ruler.before("link", "local_picture", (state, silent) => {
  if (state.src[state.pos] !== "[" || state.src[state.pos-1] !== "!") return false;
  if (!silent) state.pending += "[";
  state.pos++;
  return true;
});
mdRepo.core.ruler.after("text_join", "pictures", drawPictures);

export function chatMarkdown(text, urlOf, { repoUrl, branch } = {}) {
  const body = String(text ?? "");
  if (branch && relative(branch) && /^https?:\/\//i.test(repoUrl) && URL.canParse(repoUrl)) {
    const url = new URL(repoUrl);
    if (!url.username && !url.password && !url.search && !url.hash) {
      const blob = url.href.replace(/\/$/, "") + "/blob/" + branch.split("/").map(encodeURIComponent).join("/") + "/";
      return mdRepo.render(body, { urlOf, blob });
    }
  }
  return mdChat.render(body, { urlOf });
}
export const markdown = (text) => md.render(String(text ?? ""));
export const markdownLines = (text) => mdLines.render(String(text ?? ""));
export const markdownPlain = (text) => mdPlain.render(String(text ?? ""));

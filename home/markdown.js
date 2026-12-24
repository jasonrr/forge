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

// A mockup path, as an agent writes it in a chat: docs/decisions/<folder>-mockup/<file>, plain, after ./ or after the track's own folder. It links to the Design tab.
// The link is made from this shape alone, and its address holds only the folder and the file (A-Za-z0-9._-), so nothing else of the message reaches the href.
// US: an "_" that markdown-it read as emphasis.
const FOLDER = `[A-Za-z0-9][A-Za-z0-9._${US}-]*-mockup`, FILE = "[a-z0-9-]+\\.(?:html|md)";
const mockShape = (track) => `(?:\\./${track ? "|" + track.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replaceAll("_", `[_${US}]`) + "/" : ""})?docs/decisions/(${FOLDER})/(${FILE})`;
// The whole of a string, else null: the mockup's address.
const mockAt = (text, { track, mockupHref }) => {
  const m = mockupHref && new RegExp(`^${mockShape(track)}$`).exec(text);
  return m ? mockupHref(words(m[1]) + "/" + m[2]) : null;
};
// In a sentence.
const mockPaths = (track) => new RegExp(`(?<![\\w/.:-])${mockShape(track)}(?![\\w/-]|\\.\\w)`, "g");
// The target of [label](path) that a chat with no repository lets through: the relative form, whose #fragment is dropped. validateLink cannot know the
// track, so a [label](<track>/…) target stays text, with a repository too (the bare absolute path in it still links).
const MOCK_TARGET = new RegExp(`^${mockShape()}(?:#.*)?$`);
// A link's target as the mockup's address, with no #fragment.
const mockTarget = (href, env) => mockAt(href.replace(/#.*$/, ""), env);
// meta: link_open leaves this link as it is, with no new tab and no branch prefix.
const mockLink = (state, href, inner) => [Object.assign(new state.Token("link_open", "a", 1), { attrs: [["href", href]], meta: { mock: true } }), inner, new state.Token("link_close", "a", -1)];
const textToken = (state, content) => Object.assign(new state.Token("text", "", 0), { content });

const drawPictures = (state) => {
  const { mockupHref, track } = state.env;
  for (const block of state.tokens) {
    if (block.type !== "inline") continue;
    const parts = [], open = [], marks = new Map(); // parts: each child and its place in src; mate: the other end of an emphasis; marks: the emphasis at a place
    let src = "", links = 0;
    for (const token of block.children) {
      const part = { token, at: src.length };
      if (token.type === "link_open") links++;
      if (links === 0 && token.type === "text") { part.text = true; src += token.content; }
      else if (links === 0 && token.type === "softbreak") src += "\n";
      else if (links === 0 && token.type === "code_inline" && mockAt(token.content, state.env)) { part.code = mockAt(token.content, state.env); src += CUT; }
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
    const found = [], taken = [];
    for (const m of src.matchAll(NAMED)) {
      taken.push([m.index, m.index + m[0].length]); // an address or a picture: no mockup link inside it
      const end = m.index + m[0].length, target = m[2] ?? m[3];
      if (target === undefined || SCHEME.test(target)) continue;
      let at = m.index;
      while (marks.get(at)?.mate.at >= end) at = marks.get(at).end; // _shots/a.png_ is a path in emphasis; _x_/a.png is a path that begins with "_"
      const file = words(m[2] ?? src.slice(at, end));
      found.push({ at, end, add: [Object.assign(new state.Token("html_inline", "", 0), { content: pic(state.env.urlOf(file), words(m[1] || file)) })] });
    }
    if (mockupHref) for (const m of src.matchAll(mockPaths(track))) {
      const end = m.index + m[0].length;
      if (taken.some(([a, b]) => m.index < b && end > a)) continue;
      found.push({ at: m.index, end, add: mockLink(state, mockupHref(words(m[1]) + "/" + m[2]), textToken(state, words(m[0]))) });
    }
    found.sort((a, b) => a.at - b.at);
    if (!found.length && !parts.some((p) => p.code)) continue;
    let i = 0;
    for (const p of marks.values()) {
      while (found[i]?.end <= p.at) i++;
      p.inPath = found[i]?.at < p.end;
    }
    const out = [], put = (content) => { if (content) out.push(textToken(state, content)); };
    i = 0;
    for (const p of parts) {
      if (p.inPath) continue;
      if (p.mate?.inPath) { put(p.token.markup); continue; } // the other end of this emphasis is a part of a path
      if (p.code) { out.push(...mockLink(state, p.code, p.token)); continue; }
      if (!p.text) { out.push(p.token); continue; }
      let at = p.at;
      while (found[i]?.at < p.end) {
        const f = found[i];
        put(src.slice(at, f.at));
        out.push(...f.add);
        f.add = []; // drawn once, at its first words
        at = Math.min(f.end, p.end);
        if (f.end > p.end) break;
        i++;
      }
      put(src.slice(at, p.end));
    }
    block.children = out;
  }
};
const mdChat = instance(false);
// After text_join: pictures are off and validateLink refuses a file's name, so by then ![x](a.png) is plain text in one token.
mdChat.core.ruler.after("text_join", "pictures", drawPictures);

// A [label](mockup path) link and a mockup link of drawPictures: only an href, no new tab. Any other link is left to `other`.
const mockOpen = (other) => (tokens, i, options, env, self) => {
  const href = tokens[i].attrGet("href"), mock = tokens[i].meta?.mock ? href : mockTarget(href, env);
  if (!mock) return other(tokens, i, options, env, self);
  tokens[i].attrs = [["href", mock]];
  return self.renderToken(tokens, i, options);
};
// Keep ![alt](path) in the text consumed by drawPictures, even where a relative link is let through.
const localPicture = (state, silent) => {
  if (state.src[state.pos] !== "[" || state.src[state.pos-1] !== "!") return false;
  if (!silent) state.pending += "[";
  state.pos++;
  return true;
};
// A chat with no repository, when it can link mockups: mdChat, which also lets markdown-it read a link to one. Without mockupHref mdChat leaves it as text.
const mdMock = instance(false);
const web = mdMock.validateLink;
mdMock.validateLink = url => web(url) || MOCK_TARGET.test(url);
mdMock.renderer.rules.link_open = mockOpen(mdMock.renderer.rules.link_open);
mdMock.inline.ruler.before("link", "local_picture", localPicture);
mdMock.core.ruler.after("text_join", "pictures", drawPictures);

// A relative link must stay below the branch. Refuse encoded separators and
// double escaping as well as traversal so a second URL decoder cannot change it.
const relative = url => /^(?:\.\/)?[\w.-]/.test(url) && !/(?:^|\/)\.\.(?:[\/?#]|$)|[:\\]|%(?:2e|2f|5c|25|3a)/i.test(url);
const mdRepo = instance(false);
const external = mdRepo.validateLink, link = mdRepo.renderer.rules.link_open;
mdRepo.validateLink = url => external(url) || relative(url);
mdRepo.renderer.rules.link_open = mockOpen((tokens, i, options, env, self) => {
  const href = tokens[i].attrGet("href");
  if (!external(href)) tokens[i].attrSet("href", env.blob + href.replace(/^\.\//, ""));
  return link(tokens, i, options, env, self);
});
mdRepo.inline.ruler.before("link", "local_picture", localPicture);
mdRepo.core.ruler.after("text_join", "pictures", drawPictures);

export function chatMarkdown(text, urlOf, { repoUrl, branch, track, mockupHref } = {}) {
  const body = String(text ?? "");
  if (branch && relative(branch) && /^https?:\/\//i.test(repoUrl) && URL.canParse(repoUrl)) {
    const url = new URL(repoUrl);
    if (!url.username && !url.password && !url.search && !url.hash) {
      const blob = url.href.replace(/\/$/, "") + "/blob/" + branch.split("/").map(encodeURIComponent).join("/") + "/";
      return mdRepo.render(body, { urlOf, blob, track, mockupHref });
    }
  }
  return (mockupHref ? mdMock : mdChat).render(body, { urlOf, track, mockupHref });
}
export const markdown = (text) => md.render(String(text ?? ""));
export const markdownLines = (text) => mdLines.render(String(text ?? ""));
export const markdownPlain = (text) => mdPlain.render(String(text ?? ""));

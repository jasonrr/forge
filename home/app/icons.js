// The icons (Lucide, ISC; see THIRD_PARTY_NOTICES.md): each name maps to the inner markup of its <svg>; every icon shares SVG_ATTRS.
export const SVG_ATTRS = "xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.75\" stroke-linecap=\"round\" stroke-linejoin=\"round\"";
export const ICONS = {
  "settings": '<path d="M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="9" cy="18" r="2"/>',
  "box": "<path d=\"M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z\"/><path d=\"m3.3 7 8.7 5 8.7-5\"/><path d=\"M12 22V12\"/>",
  "book-open": "<path d=\"M12 5v16\"/><path d=\"M20.001 19A2 2 0 0 0 22 17V5a2 2 0 0 0-1.999-2L16 3.002A5 5 0 0 0 12 5a5 5 0 0 0-4-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 1.999 2H8a5 5 0 0 1 4 2 5 5 0 0 1 4-2z\"/>",
  "layers": "<path d=\"M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z\"/><path d=\"M2 12a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 12\"/><path d=\"M2 17a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 17\"/>",
  "hammer": "<path d=\"m15 12-9.373 9.373a1 1 0 0 1-3.001-3L12 9\"/><path d=\"m18 15 4-4\"/><path d=\"m21.5 11.5-1.914-1.914A2 2 0 0 1 19 8.172v-.344a2 2 0 0 0-.586-1.414l-1.657-1.657A6 6 0 0 0 12.516 3H9l1.243 1.243A6 6 0 0 1 12 8.485V10l2 2h1.172a2 2 0 0 1 1.414.586L18.5 14.5\"/>",
  "chart-column": "<path d=\"M3 3v16a2 2 0 0 0 2 2h16\"/><path d=\"M18 17V9\"/><path d=\"M13 17V5\"/><path d=\"M8 17v-3\"/>",
  "leaf": "<path d=\"M11 20a10 10 0 0 0 10-10 25.9 25.9 0 0 0-1.04-7.281 1 1 0 0 0-1.755-.325C15.833 5.5 13 5.5 9.8 6.1A7 7 0 0 0 11 20\"/><path d=\"M2 21a5 5 0 0 1 2.911-4.544C7.613 15.212 8.351 15.24 11 13\"/>",
  "app-window": "<rect x=\"2\" y=\"4\" width=\"20\" height=\"16\" rx=\"2\"/><path d=\"M14 4v4\"/><path d=\"M18 4v4\"/><path d=\"M2 8h20\"/>",
  "key-round": "<path d=\"M2.586 17.414A2 2 0 0 0 2 18.828V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.172a2 2 0 0 0 1.414-.586l.814-.814a6.5 6.5 0 1 0-4-4z\"/><circle cx=\"16.5\" cy=\"7.5\" r=\".5\" fill=\"currentColor\"/>",
  "flask-conical": "<path d=\"M14 2v6a2 2 0 0 0 .245.96l5.51 10.08A2 2 0 0 1 18 22H6a2 2 0 0 1-1.755-2.96l5.51-10.08A2 2 0 0 0 10 8V2\"/><path d=\"M6.453 15h11.094\"/><path d=\"M8.5 2h7\"/>",
  "blend": "<circle cx=\"15\" cy=\"9\" r=\"7\"/><circle cx=\"9\" cy=\"15\" r=\"7\"/>",
  "anchor": "<path d=\"M12 6v16\"/><path d=\"m19 13 2-1a9 9 0 0 1-18 0l2 1\"/><path d=\"M9 11h6\"/><circle cx=\"12\" cy=\"4\" r=\"2\"/>",
  "search": '<circle cx="10.5" cy="10.5" r="7.5"/><path d="m16 16 5 5"/>',
  "funnel": "<path d=\"M10 20a1 1 0 0 0 .553.895l2 1A1 1 0 0 0 14 21v-7a2 2 0 0 1 .517-1.341L21.74 4.67A1 1 0 0 0 21 3H3a1 1 0 0 0-.742 1.67l7.225 7.989A2 2 0 0 1 10 14z\"/>",
  "chevron-down": "<path d=\"m6 9 6 6 6-6\"/>",
  "chevron-left": "<path d=\"m15 18-6-6 6-6\"/>",
  "expand": "<path d=\"M15 3h6v6\"/><path d=\"m21 3-7 7\"/><path d=\"M9 21H3v-6\"/><path d=\"m3 21 7-7\"/>",
  "external": "<path d=\"M15 3h6v6\"/><path d=\"M10 14 21 3\"/><path d=\"M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6\"/>",
  "plus": "<path d=\"M5 12h14\"/><path d=\"M12 5v14\"/>",
  "circle-arrow-up": "<circle cx=\"12\" cy=\"12\" r=\"10\"/><path d=\"m16 12-4-4-4 4\"/><path d=\"M12 16V8\"/>",
  "refresh-cw": "<path d=\"M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8\"/><path d=\"M21 3v5h-5\"/><path d=\"M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16\"/><path d=\"M8 16H3v5\"/>",
  "triangle-alert": "<path d=\"m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3\"/><path d=\"M12 9v4\"/><path d=\"M12 17h.01\"/>",
  "image": "<rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\" ry=\"2\"/><circle cx=\"9\" cy=\"9\" r=\"2\"/><path d=\"m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21\"/>",
  "x": "<path d=\"M18 6 6 18\"/><path d=\"m6 6 12 12\"/>",
  // Forge's own: the logo, the views, and the states of a row (s-). A state's colours are classes of home.css (.p-y, .p-r, .p-g …): a style here would be refused by the CSP.
  "logo": "<path transform=\"translate(0 3.2) scale(.8)\" fill=\"currentColor\" stroke=\"none\" d=\"M0 2h8V0h21v5.5c-4.5 0-7.5 2-7.5 5.5h2.5l2 11H8l2-11h2.5C12.5 6.5 7 4.5 0 4.5z\"/>",
  "list": "<path d=\"M4 6h16M4 12h16M4 18h16\"/>",
  "v-home": "<path d=\"M4 11l8-7 8 7v9H4z\"/>",
  "v-backlog": "<path d=\"M4 13l3-8h10l3 8v6H4zM4 13h4.5l1.5 2.5h4l1.5-2.5H20\"/>",
  "v-done": "<circle cx=\"12\" cy=\"12\" r=\"8\"/><path d=\"M8.5 12.2l2.5 2.5 4.5-5\"/>",
  "v-assistant": '<path d="M20 15a3 3 0 0 1-3 3H9l-5 3V7a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3zM8 9h8M8 13h5"/>',
  "check": "<path d=\"M5 12.8l4.5 4.6L19 7\"/>",
  "s-you": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-y\" d=\"M2 1.5L14.5 8 2 14.5z\"/></g>",
  "s-answer": "<g transform=\"scale(1.5)\" stroke=\"none\"><circle class=\"p-y\" cx=\"8\" cy=\"8\" r=\"6.7\"/><path class=\"p-k\" d=\"M5.9 6.5a2.1 2.1 0 1 1 3.2 1.8c-.7.4-1.1.8-1.1 1.5\"/><circle class=\"p-d\" cx=\"8\" cy=\"11.9\" r=\"1\"/></g>",
  "s-review": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-y\" d=\"M.8 8C2.8 4.6 5.2 3 8 3s5.2 1.6 7.2 5c-2 3.4-4.4 5-7.2 5S2.8 11.4.8 8z\"/><circle class=\"p-d\" cx=\"8\" cy=\"8\" r=\"2.3\"/></g>",
  "s-merge": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-l\" d=\"M4 4v8M4 5c0 3.5 3 4 7.5 4\"/><circle class=\"p-y\" cx=\"4\" cy=\"3.2\" r=\"2.3\"/><circle class=\"p-y\" cx=\"4\" cy=\"12.8\" r=\"2.3\"/><circle class=\"p-y\" cx=\"12.5\" cy=\"9\" r=\"2.3\"/></g>",
  "s-release": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-y\" d=\"M8 1l6 6.3h-3.5V11h-5V7.3H2z\"/><path class=\"p-y\" d=\"M3 13h10v1.8H3z\"/></g>",
  "s-stuck": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-r\" d=\"M5 .8h6L15.2 5v6L11 15.2H5L.8 11V5z\"/><path class=\"p-h\" d=\"M4 8h8\"/></g>",
  "s-work": "<g transform=\"scale(1.5)\" stroke=\"none\"><path class=\"p-g p-1\" d=\"M2 5h3v8H2z\"/><path class=\"p-g p-2\" d=\"M6.5 2.5h3V13h-3z\"/><path class=\"p-g p-3\" d=\"M11 6h3v7h-3z\"/></g>",
  "s-wrap": "<g transform=\"scale(1.5)\" stroke=\"none\"><circle class=\"p-o\" cx=\"8\" cy=\"8\" r=\"6.4\"/><path class=\"p-g p-t\" d=\"M8 8V3.2A4.8 4.8 0 0 1 12.8 8z\"/></g>",
};
// The icons a repository gets by its name. The order is part of the pick: a change here moves the icons of the repositories with no `icon:` line. The person can choose any other icon of Lucide.
export const REPO_ICONS = ["box", "book-open", "layers", "hammer", "chart-column", "leaf", "app-window", "key-round", "flask-conical", "blend", "anchor", "funnel"];
export const iconByName = (path) => REPO_ICONS[[...path.split("/").pop()].reduce((h, c) => (h * 31 + c.codePointAt(0)) >>> 0, 0) % REPO_ICONS.length];
// The rest of Lucide (vendor/lucide.json) is too large for each load: an answer carries the drawings that its repositories use (`art`), and the open picker reads the file. A name that Home draws itself (search, list, settings) keeps Home's drawing, in the picker too.
const lucide = new Set(REPO_ICONS);
export const addArt = (art) => { for (const [name, markup] of Object.entries(art ?? {})) { lucide.add(name); if (!Object.hasOwn(ICONS, name)) ICONS[name] = markup; } };
export const isRepoIcon = (name) => lucide.has(name);

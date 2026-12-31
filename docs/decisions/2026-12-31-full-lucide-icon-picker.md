# All Lucide icons for a repository, in a picker that shows them

## Problem

A person can give a repository one of only 12 icons in Home, so two repositories often look the same. The picker in Settings is a menu of names: the person cannot see an icon before they save it.

## Chosen approach

Keep Lucide, and bring in all of it. Every icon of Home already comes from Lucide, so old and new icons have one look, and the licence notice is already in `home/THIRD_PARTY_NOTICES.md`. Checked on 2026-12-31: Lucide 1.98.0 (ISC) has 2,228 icons with search words (`icon-nodes.json` and `tags.json` of the npm package `lucide-static`). Heroicons 2.2.0 (MIT) has 324 outline icons and another line style, so it is a smaller set that would not match.

- **The set.** One vendored file, `home/vendor/lucide.json`: name → [inner SVG markup, search words]. Made from those two files at the pinned version 1.98.0. About 790 KB, 175 KB compressed in git. No package and no build step. The notices name the version and how the file was made. Only `Icon` sets this markup as HTML, so a test holds the file to drawing elements (path, rect, circle, line, ellipse, polyline) and their shape attributes.
- **The name.** `icon: <name>` in the dev-loop file stays as it is, and now takes any Lucide name. Forge's own pictures (`logo`, `s-you` and so on) are not repository icons. An unknown name still falls back to the icon that the folder's name picks.
- **No icon moves.** The pick by name stays on the same 12 icons in the same order, so a repository with no line keeps its icon.
- **Home stays light.** Home never loads the whole set (the server sends files with no cache and no compression). An answer that names repositories also carries the drawing of each chosen icon that `app/icons.js` does not have, once per answer, and the app adds it to `ICONS` before it draws. Only the open picker fetches the whole file.
- **The picker**, in Settings, a repository, Hooks & skills. The row shows the icon and its name, with Change. Change opens a search field and a grid of pictures: first the 12, then all, in a box that scrolls. Search looks in names and search words ("launch" finds rocket). A tap selects; the page's own Save saves. Choose from repo name clears the line. Each icon has its name as title and accessible name, works with the keyboard, and is at least 44 px high. While the file loads the picker says so; when it cannot load, it says why and offers to try again, and the saved icon stays.
- **The Settings menu** draws the same box beside every repository. It takes each repository's own icon instead.

Mockup: [picker.html](2026-12-31-full-lucide-icon-picker-mockup/picker.html). All four pieces ship: closed, open, search, phone. Its list holds a sample of the icons; the real one holds all.

Choices made without asking: Lucide and not a second set; the full set and not a longer hand-picked list; the picker opens in the page and not in a dialog.

Follows `2026-12-22-home-redesign.md` (the icon by name, and the `icon:` line) and `2026-12-25-home-settings.md` (one Save, changed fields only).

## Cut and why

- Heroicons, Tabler or Phosphor beside Lucide: two styles in one list, for no missing icon that anyone named.
- Own uploaded icons and icon colours: not asked, and a colour in Home means a state.
- More icons in the pick by name: it would change the icon of repositories that people know.
- An update script: the notices give the source, and a new version is rare.

## Open questions

None.

## Deviations

- T1 commit cdc2bb33 — deviation: a slow or failed read of a folder's settings file gives the icon by name after 1 s, so Settings never waits for it; a folder whose read hangs is read again at each Settings load (review p3, ends at the 20 s limit of a command) — not fixed: none
- T2 commit 2d84584a — deviation: Choose from repo name is always in the open picker, so the focus stays; the menu also takes the icon of a compare with newer settings (review p3s) — not fixed: none

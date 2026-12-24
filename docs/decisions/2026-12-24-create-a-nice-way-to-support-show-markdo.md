# Mockups as HTML and markdown files, shown in the session and in Home

Followed: `docs/decisions/2026-12-12-web-home-track-page.md` (tabs, the document pane), `docs/decisions/2026-12-21-split-show.md` (forge does not detect show), `home/docs/server-and-safety.md` (no HTML, picture or working control from a document in Home's page), and the lesson in `docs/learnings/home.md` that a plan which copies a mockup lists which of its pieces ship. No search online: a frame with `sandbox` and a `Content-Security-Policy: sandbox` response are documented web platform behaviour; the layout check proves them here in a real browser.

## Problem

The design rule (step 6 of `engine/prompts/standards/design.md` and its copies) permits only ASCII mockups. Four designs already made HTML pages and pictures in a folder of their own name (`docs/decisions/<design>-mockup/`), with no rule for them. Home shows a design's text only: it drops every file in a subfolder and lets no HTML through. So the human cannot see a real mockup where they approve the work, and a Sandboxed run does not get the mockup folder at all.

## Chosen approach

Jason chose in a question round: mockups show in the agent session and in Home; a mockup is a file, and show is only a viewer; the agent picks the kind by rule. The rest are my choices.

1. **The rule** (source `engine/prompts/standards/design.md`, then copied; `bash hooks/standards.test.sh` holds the copies). Step 6 becomes: for a change to a web screen, an HTML page: one file, its CSS inside, no script, realistic data. For a terminal UI or a text, a markdown file (a drawing in a code block is fine). A small change may stay an ASCII drawing in the design. Files go in `docs/decisions/<design file name without .md>-mockup/`, named `[a-z0-9-]+\.(html|md)`, and the design names each one and says which pieces ship. A launch refuses a design that names a mockup file the run would not carry. Put the mockup in front of the human with the tool the harness has (the show tool: a picture of the page, a before and after, or the markdown; else a browser pane; else the path). Sign-off is on a mockup, as today.
2. **The folder travels with the design.** Each place that moves, commits or places the design does the same with its mockup folder: /forge:brainstorm's move to the main checkout, /forge:plan's bring-in, /forge:build's first commit, and the engine's `place_design` and `place_docs` (`engine/muster/pipeline.py`) with the copy the run keeps (`engine/muster/adhoc.py`). Found while planning, same rule: /forge:build's own move, the coordinate skill's "the one file you write", and in the engine `accept_plan` (it refuses any other staged file), `commit_plan` and `take_drafts`. The engine carries only files of the name rule, at most 12, each through its safe document reader.
3. **Home: the mockups in the Design tab.** (Jason chose this on 2026-12-24 during the build, in place of a tab of their own: seven tabs need 474 px and the peek has 410 px; a shorter name and smaller gaps still need 428 px. Where this section says "the Mockups tab" or `tab=mockups`, read "the Design tab" and `tab=design`: the Design tab draws the mockups first, then the design's text, and is not empty when there are mockups and no design file yet. The drawing below shows the old tab.) `REPO_SCRIPT` in `home/model.js` also lists the files, of the name rule, of each `docs/decisions/*-mockup/` folder that is new on the branch (found while planning: not only the design's own folder, because the mockup is made for sign-off before the design file exists); the row gets `mockups` (at most 12). A track with at least one gets the tab `mockups` after `design`; a track with none shows the tab only while it is the open one, with a line that says there are none. The tab draws every mockup, one under the other, under its file name: a `.md` through `markdown()`, as a design is drawn; a `.html` in `<iframe sandbox="" loading="lazy" title="<name>">`, 70 % of the window high, at the pane's width (so the peek shows it narrow and the full page wide).
4. **The route** `GET /mockup?repo&path&f=<name>`. Checks, each the same 404 "Not here.": the gate; `sec-fetch-site` absent or `same-origin`; the track is the server's own row and `f` is in its `mockups`; the file is read as the Design tab reads its file (the loader's `readText`) and is at most 256 KiB (found while planning: the engine's reader refuses more, and Home must not show a mockup that a launch refuses; the rule of step 1 says the limit). `REPO_SCRIPT` lists only regular files that are not links, so `mockups` holds no link (found while planning: the loader has no `realpath`, and the Design tab has the same reader; a link swapped in after the list is read shows a file of this machine to its owner in the locked frame, no more). It answers `text/html`, `nosniff`, `cross-origin-resource-policy: same-origin` and its own policy `sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:`. The app's policy gains `frame-src 'self'`; `send` lets this one route set its policy. Threat this stops: an agent writes the page, and a script, form or link of it on Home's origin could tap Release now. In the frame the page has no origin of Home, no script, no form and no way out of the frame.
5. **The chat.** Jason chose this in a second round. In `chatMarkdown` (`home/markdown.js`), a link or a bare path in the agent's message that has the shape of a mockup's path (`docs/decisions/<folder>-mockup/<name>`, also with the worktree's path in front, also alone in backticks) becomes a link to this track's Mockups tab at that mockup (`tab=mockups#m-<folder>/<name>`, each mockup's head has the id `m-<folder>/<name>`; `home/app/main.js` keeps the `#` part of such a link and scrolls to it after the tab is drawn), in the same window. It is not a GitHub link and draws no frame in the message. Any other path is treated as today. Found while planning: the link comes from the shape, not from the row's list, because the row is read once in 60 s and an agent names a file seconds after it wrote it. For the same reason the tab reads the folder when it is opened, its address is valid for every track, and a frame's address changes with the file's text, so a changed mockup is drawn again. The rule of step 1 tells the agent to name the file's path in its message.
6. **Held by tests:** `home/server.test.js` (the route's refusals, both policies), `home/app.test.js` and `home/api.test.js` (the tab list, a frame only in this tab), `home/markdown.test.js` (a mockup's path in a chat message links to the tab; `markdown()` is unchanged), `home/layout-check.mjs` (a seed mockup of each kind in the peek, the full page and a phone; a script in the seed page does not run), an engine test that a placed design has its folder. `home/docs/track-page.md`, `home/docs/server-and-safety.md`, `skills/AGENTS.md` and `GLOSSARY.md` (the word Mockup) say the rule.

```
Track page, Design has two mockups (peek, 410 px)
┌───────────────────────────────────────────────┐
│ Mockups in Home                             x │
│ Overview  Chat  Plan  Design  MOCKUPS  PR     │
├───────────────────────────────────────────────┤
│ track-tab.html                                │
│ ┌───────────────────────────────────────────┐ │
│ │  (the HTML page, drawn in a locked frame, │ │
│ │   at the width of this pane; no script,   │ │
│ │   no working button)                      │ │
│ └───────────────────────────────────────────┘ │
│ picker.md                                     │
│   Pick an agent                               │
│   > claude   fable                            │
│     codex    gpt                              │
├───────────────────────────────────────────────┤
│ [Reply.....................................]  │
└───────────────────────────────────────────────┘
No mockup folder: no Mockups tab, as today.
```

## Cut and why

- Pictures (`.png`) of a mockup in Home: the frame shows the real page, and the agent session has show for pictures. Nothing breaks without them.
- A mockup drawn in the chat message itself: Jason chose the link; a frame in each message needs a height rule for a narrow chat.
- A show view saved as a mockup file: Jason chose show as the viewer only.
- A width switch (phone or desk) on the frame, and a link that opens a mockup alone: the peek and the full page give two widths already.
- Scripts, linked CSS or linked pictures in a mockup: each is a request to Home or a way to act in it. One file with its CSS inside is enough to judge a look.
- Mockups for a draft in the main checkout: a draft has no Track page today.
- Run-time detection of show in forge: the rule says "the tool the harness has".

## Open questions

None.

## Deviations
- T1 commits 6c9c381b, 54dd875b — deviation: the folder move of plan's Sandboxed step and of brainstorm is inside the one command that sets `ROOT` (`&& { …; }`), and build's move is one command (review p2: a second command had no `ROOT`); the listings of start, pause and review-branch use `-c core.quotePath=false`; review-branch step 3 lists only `docs/plans` and has no filter; the fix had no second review, /forge:review-branch reads it — not fixed: none
- T2 commits 1a9be522, 6efd2c79 — deviation: a mockup path that the design names and that is already on the base is accepted (review p2: a design may cite an older design's mockup), and the path must not follow a word character, `/`, `.` or `-`; `status.retained_drafts` names the run folder's `mockups` too; an unreadable folder is a `LaunchError`; `take_drafts` handles the plan, the design and the mockups in one loop; the fix had no second review, /forge:review-branch reads it — not fixed: none
- T3 commits b1d88db3, a807cb76 — deviation: the list of new documents also takes files added in the index and counts a rename as added (`--no-renames`), for designs and plans too (review p3, the same shell line serves all three); ids are sorted with `sort -u` under `LC_ALL=C`; `mockupList` takes the base ref from the repository's saved status and falls back to `origin/main`; the fix had no second review, /forge:review-branch reads it — not fixed: none
- T4 commits db35804e, 9540d207 — deviation: `GET /mockup` with a repository the server does not have and the track's real path is served, locked (as `/chat/image` does: `hereOf` falls back to the first repository; the row is still the server's own); `tab=mockups` is a valid tab for every track, so `tabOf` did not change; `trackLoad` needed no change; the frame's address takes its version from an FNV-1a hash of the text; the fix had no second review, /forge:review-branch reads it — not fixed: none
- T5 commit 6c745c2b — deviation: no Mockups tab. Seven tabs need 474 px and the peek has 410 px; the three fallbacks of the plan, and the name Mocks with smaller gaps (428 px), were measured and do not fit. Jason chose the Design tab: it draws the Edit button, then the mockups, then the design's text; no mockups while the editor is open; it is not empty when there are mockups and no design file; `tab=mockups` answers as Overview; `TABS` has six tabs again, so the older track page design needs no `Superseded` line. A frame is `min(70vh, 560px)` high. The layout check reads the locked frame's document through the frame's own target, and has a new page for the Design tab in the peek. Task 4's tab data was reworked in the same commit — not fixed: none (two review p3 go to T6: a test that cannot fail, and a failed listing that says nothing)
- T6 commits 3a7e30be, 056d9fb3, ffb57e1f — deviation: the link opens the Design tab (T5's change); the mockup match is part of `drawPictures`, not a second core rule; markdown-it parses `[label](path)` itself (a chat with no repository uses a second instance, `mdMock`, only when `mockupHref` is given), so a label link with an absolute worktree path does not link its label: the path inside it links; a mockup link carries only an `href` (a title is dropped); `go()` and `popstate` clear `wantMock`, and so does the first draw of the Design tab without that mockup; a failed listing says "The mockups could not be listed." on the Design tab (review p3 of T5); `home/app.test.js` runs `main.js` against a stubbed page; the fix had no second review, /forge:review-branch reads it — not fixed: none

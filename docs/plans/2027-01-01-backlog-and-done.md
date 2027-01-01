# Make Backlog and Done easier to scan and expand inline

**Design:** `docs/decisions/2027-01-01-backlog-and-done.md`

Branch `feat/give-the-backlog-and-completed-uis-a-glo`. Verify with `node --test home/*.test.js && node home/layout-check.mjs --require`.

## Task 1
**Give Backlog and Done padded, title-first rows with inline details**

**Exists because:** both lists hide useful facts and the entire Done title opens a track instead of expanding. They share the row grid, disclosure behavior and keyboard routing.

**Model:** sonnet

**Files:** home/{server.js,app/views.js,app/main.js,page.js,api.test.js,backlog.test.js,list.test.js,layout-check.mjs,docs/lists.md}. Read home/AGENTS.md and its relevant guides.

**Interfaces and steps, test first:**

1. In the API and list tests assert multiline cached text as plain text, unchanged search, repository-specific issue keys, meaningful disclosures only, direct actions, Done local and remote destinations and warnings. Replace the phone CSS test that requires hiding metadata. Add real browser checks in layout-check.mjs using existing seeds for taps, fold, keyboard Peek from closed Done, direct links and buttons, visible facts and padding at phone and desktop widths. Keep existing checks including machinesWalk, adapting where the track link appears.
2. In /api/backlog add `body: i.body ?? ""` from the same cached issue as backlogCells, retaining sub and text. Follow IssueRow, DoneRow, Status and Groups in views.js. Use state.open, button[data-open] with aria-expanded and accessible names, .hon, .hin and .hopen focusable group, tabindex=-1 on rows. Use issue:<root>#<number> and existing Done keys. Render escaped available body preserving line breaks, with original link. Keep data-text, data-out, data-do, disabled reasons and selectors. Preserve warnings, PR, remote machine, local-only actions and confirmed removal.
3. Make Done Open track an explicit .hti inside expanded content. Keep closed-row path available to rowsNow and shortcutActions in main.js via row data or persistent anchor. Retain remote target and rel, modifier clicks, selection and Peek. Adjust bare-tap guard for .hdn without catching links, controls, selected text or detail content. Check Escape focus, search hiding an expanded issue, long content, no accidental action on second tap, Enter inert on Done.
4. Replace the old .hrow2 grids and conflicting mobile rules in page.js to follow the approved mockup, Dec 27 row clarity, Dec 28 compact Track and Jan 1 optional cleanup. Reuse tokens and controls, 44 px hit areas, 12/16 px highlight insets, long wrapped facts, compact preview, label chips, visible adverse outcomes and joined detail. Check narrow widths, both themes, and the home-floor lessons on focus and touch. Document the interaction in lists.md, explicitly updating its remote-row rule for Done only. Remote Done can expand for information and Open track, never local actions.

**Verify:** `node --test home/api.test.js home/backlog.test.js home/list.test.js home/app.test.js && node home/layout-check.mjs --require`

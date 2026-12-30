# Show every issue a design names in Home

**Design:** `docs/decisions/2026-12-30-home-design-issues.md`
Branch `feat/show-all-issues-named-by-a-design-in-the`
Verify with `node --test home/*.test.js` and `node home/layout-check.mjs --require`.

## Task 1
**Show and search all design issues with links to their repository**

**Exists because:** trackFacts selects only the first number and drafts discard references, hiding four issues in #1064.
**Model:** sonnet

Files under home/ are model.js, machines.js, app/logic.js, app/views.js, page.js docs/lists.md, docs/server-and-safety.md and their model, machines, list, api and layout-check tests. Follow the typed facts in 2026-12-18-web-home-client-app, docs/lists.md and the Home learning about using the row's own checkout.

1. Test the path from tracks and homeGroups to trackFacts with Closes #1022 first, repeated references to #1020 through #1024 and background PR #1019. Cover drafts, Issues: #1, #2 and mixed closing and named issues, old singular facts, missing owner, linked Home validation, search for a later number and rendered link destinations.
2. Keep closed, taken and built semantics. For display combine all closes with explicit Issue/Issues lists in designText using linked and Set, excluding PR commentary. Preserve fallback when no explicit associations exist. Carry r.nwo from homeGroups for tracks and drafts, needed.repo for needed rows. Pass a list of numbers and owner through trackFacts and linkedRow, preserving singular compatibility and empty release rows. Validate positive safe integers and owner/repo, never trust a remote href.
3. Search every number in screenOf. Render independent GitHub issues links like the PR anchor with noreferrer and target blank, leaving data-out on the PR for the keyboard action. Use text without an owner. Wrap within the Issue cell, enable pointer events, allow mobile wrapping and check a multi-issue row at phone, intermediate and wide widths in layout-check. Document the row facts and linked Home trust boundary. Keep release rows empty and leave unrelated actions alone.

**Verify:** `node --test home/model.test.js home/api.test.js home/machines.test.js home/list.test.js`

# Make Home row states, questions and actions clear

**Design:** `docs/decisions/2026-12-27-home-row-clarity.md`

Branch `feat/feature-review-all-of-the-states-a-row-c`. Verify with `node --test home/*.test.js && node home/layout-check.mjs --require`. Follow the 2026-12-22 Home redesign, 2026-12-23 Floor decision and home-floor, tap-on-release-row and release-row-and-remove-worktree lessons. Use the linked approved mockup as the visual reference.

## Task 1
**Clarify status, actions and expanded content**

**Exists because:** Home can describe a PR as ready while checks run, duplicate a question, and offer two different Review actions with identical names.

**Model:** sonnet

**Files and interfaces:** home/{model.js,page.js,app/logic.js,app/views.js,states.js,docs/lists.md,*.test.js,layout-check.mjs}. Follow trackFacts, buttonOf, statusWords, ListRow, Token, DoneRow, Open and Acts. Keep API, raw action values, engine authority, Track page, counts, grouping, tap state and eligibility intact. Task 2 moves disclosure and styles rows.

**Steps, test first:** Extend list.test.js, model.test.js and the states walk as appropriate. First reproduce ready/nobody plus PR checks.running and repeated summaries. Cover all 13 lane/status pairs and modifiers including unready, disabled and multiple choices, unrelated wrapping, failed and unknown checks, remote, no button, drafts and Done. With pending merge checks show Waiting for checks once, no ready claim or enabled Merge on list or Floor, including expansion. Check both the header and Ask with contradictory inputs, plus a passed, enabled recommendation. Leave an unrelated actionable question available. Preserve failure reasons, full questions, delivery warnings and other choices. Keep distinct direct and opening actions. Use Review PR for a PR tab, Start review for starting an agent, Reply… and Details… for expanding. Preserve busy labels. Show adverse Done outcomes. Remove redundant generated copy (working, PR numbers, merge/review, repeated summary, link and warning in open part), keeping unique text, truncated details, commands and links accessible. Remove Floor hint. Keep the Backlog Start work/Resume behavior. Update affected tests and docs.

**Verify:** `node --test home/list.test.js home/app.test.js home/model.test.js home/states.test.js home/row-action.test.js`

## Task 2
**Move disclosure to the status and align responsive rows**

**Exists because:** A separate chevron column wastes space, expanded questions look detached and controls jump at phone and intermediate widths.

**Model:** sonnet

**Files and interfaces:** home/{app/views.js,app/main.js,app/logic.js,page.js,states.js,docs/lists.md,docs/design.md,docs/keys.md,*.test.js,layout-check.mjs}. Follow existing Act, Open, ListRow, DoneRow, Token, LIST_CSS, FLOOR_CSS and the layout-check tap walk. Use task 1 wording and buttonOf. Read the design and rows.html. Keep existing data-open, aria-expanded, data-do, accessible names, title links, focus, keys, form ownership and drafts.

**Steps, test first:** Add failing DOM and browser checks for disclosure beside status without reserved action space, visibility, sizing and real hit testing for the status and its neighboring action and title. Make status plus small chevron one button where more or open, including Done and Floor. Keep Answer… etc as sole openers until open. No disclosure on remote, Backlog or empty details. Preserve selected Floor visibility, counts and immediate release. Use flush themed highlight and compact connected question area, aligned header and controls, slim 30 px faces with stable 44 px tap targets on list and phone, centered beside title and branch on phone and vertically on wider rows. Keep Floor compact and usable at minimum width. Remove unused hint CSS. Preserve metadata, including activity and plan, sparse and busy rows, responsive PR links, disabled reasons, long titles and multiple questions. Check light/dark at 320, 390, 729, 1100 with peek and desktop, no overlap with title or other controls, equal phone row height, touch and keyboard open, close and retained typing. Update tests, state walk and docs where rules change. Run node --test home/list.test.js home/app.test.js home/states.test.js too.

**Verify:** `node home/layout-check.mjs --require`

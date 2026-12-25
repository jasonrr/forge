# Preserve the Home view after a release

**Design:** `docs/decisions/2026-12-25-release-return-view.md`

Branch `feat/after-a-successful-release-in-forge-i-am`

Verify with `node --test home/app.test.js home/answer.test.js`.

## Task 1
**Carry the current view through release confirmation**

**Exists because:** The release repository carried in the link replaces the browser's current filter and loses the rest of its address.

**Model:** sonnet

In `home/app/views.js`, use one helper at the two release anchor renderers, including the Track card. Read the current browser pathname, query and fragment at render time. Home updates browser history before drawing, and the helper keeps the components hook-free. Keep real anchor hrefs so normal clicks, keyboard navigation and opening a new tab carry the same address. Only add the `back` query parameter to release links. Leave the API data unmodified and retain existing id, repo, track, tab and pick fields.

In `home/server.js`, parse the optional `back` value on both GET and POST against a fixed local base with the URL parser. Require a root-relative input, same parsed origin and a pathname of `/`, `/backlog`, `/done` or `/track`. Use the parsed pathname, query and fragment appended to the server's trusted app origin. Invalid or absent values use the legacy `homeOf` address. Preserve the validated address in the existing hidden and retry fields. Exclude only the new `back` field from the overlapping form key so two views otherwise sending the same form continue to share an answer and each response gets its own return link. Keep the preexisting confirm, code check, action and refresh rules.

Test first in `home/app.test.js` and `home/answer.test.js`. Check that the rendered Release now and Roll back hrefs preserve the current route independently of the action repo, then trace the valid filtered root address from GET Cancel through POST refresh and Back to Home. Check a Track address, invalid/external values, legacy fallback, and overlapping submissions with distinct return addresses. Use the existing Ask/row rendering and release form test fixtures. Extend the wrong-code test through the Try again link and the next confirmation to prove it retains the return address. In `home/layout-check.mjs`, use the existing browser fixture to assert that the real Floor link contains the All repos address, then change view or filter and assert that the link for the same release has the new address. Update the release return paragraph of `home/docs/server-and-safety.md`.

Follow `docs/decisions/2026-12-23-release-return.md` for the existing refresh and `home/docs/lists.md` for route state. Keep return navigation independent of the release and repository selection.

**Verify:** `node --test home/app.test.js home/answer.test.js`

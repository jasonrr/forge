# Return to Home two seconds after Release now succeeds (#900)

**Design:** `docs/decisions/2026-12-23-release-return.md`

Branch `feat/automatically-redirect-me-to-home-after`. Verify with `node --test home/*.test.js`.
Follow the /start redirect learning in docs/learnings.md for preserving place, the meta check in 2026-12-11-web-home-keeps-its-place and the script-free form in 2026-12-18-web-home-client-app.

## Task 1
**Return to the existing Home destination after release success**
**Exists because:** The result currently requires an extra tap.
**Model:** sonnet

1. In home/answer.test.js extend the release origin tests first. Require the success result to keep its text and Back to Home button, include “Returning to Home in 2 seconds.” and contain a two-second meta refresh with the same escaped URL as the link. Exercise track and tab preservation. Check that the confirmation, wrong code, failed muster answer (nonzero command exit) and successful Roll back have neither the message nor refresh. Reuse the existing second-tap test for failed commands. Add a successful overlap test with its deferred fakeCore, sending identical fields from two different req.other values (local and tailnet). Assert one command and each response's own Home address in both refresh and link. Run Verify and see the missing refresh fail.
2. In home/page.js update the said comment to include tone and give releasePage a block body. Use `const returning = title === "Release now" && said?.tone === "done";` from server.js releaseApp and model.js toastOf. When true insert `<p>Returning to Home in 2 seconds.</p>` before the button row and pass `<meta http-equiv="refresh" content="2;url=${esc(back)}">` as layout's third argument. Otherwise use empty strings. Preserve the existing link, form, CSP and HTTP 200.
3. In home/server.js releaseApp preserve the double-tap rule from 2026-12-18-web-home-client-app. The first browser's rendered page would redirect the second browser to the wrong host. Share only the answer by changing releasing from { key, page } to { key, answer } in code and comment, dropping .then(show) from ask and using `return show(await releasing.answer);` at both return sites. Keep the guards and finally cleanup.
4. Record the behavior beside the release origin in home/AGENTS.md and add the required superseded-in-part line under the title of docs/decisions/2026-12-18-web-home-client-app.md pointing to the new decision.

**Verify:** `node --test home/answer.test.js`

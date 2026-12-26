# Check live links and short phone interactions in Home

**Design:** `docs/decisions/2026-12-26-audit-home-navigation.md`
Branch `feat/audit-home-navigation`
Verify with `node --test home/model.test.js home/start.test.js && node home/layout-check.mjs --require`.

## Task 1
**Check destinations and usable controls**

**Exists because:** A stale deploy URL can displace the pull request and only a real browser sees focus and covered controls.
**Model:** sonnet
**Files and interfaces:** home/model.test.js, home/start.test.js and home/layout-check.mjs. Use homeRow, seeded, go, step, sure and the existing Chrome device override.
**Steps:** Add the live state with both URLs to the existing link test, asserting the PR URL and no deploy label. Rename the Start agent order and no-model reason test. In the seeded Chrome interaction walk use a separate draft plan as in row-action.test.js and verify its Dispatch link reaches Start for that draft. With a reviewed run open the plan editor as in the Design walk. Verify its plan filename, focus the textarea and type, then cancel. Open Merge confirmation as in the existing walk, check initial Cancel focus, inert background and cancel. For these cases use 390 by 500, check horizontal overflow and hit-test controls at their centers like the existing question walk. Restore fixture and viewport, keep the other walks and correct the stale comment. Follow the December 18 client app decision and Home lessons on visible controls. Record disposable fault results separately.
**Verify:** `node --test home/model.test.js home/start.test.js && node home/layout-check.mjs --require`

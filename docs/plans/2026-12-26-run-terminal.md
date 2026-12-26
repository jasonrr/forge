# Give Run and Peek a live Terminal tab and move linked issues to Overview

**Design:** `docs/decisions/2026-12-26-run-terminal.md`
Branch `feat/feature-add-a-terminal-tab-or-button-to`. Verify with `node --test home/*.test.js && node home/layout-check.mjs --require`.

## Task 1
**Replace Issues with Terminal beside Chat and keep linked issues on Overview**

**Exists because:** Run and Peek share a tab contract and need to reach the same live terminal without losing issue details.
**Model:** sonnet

**Files and interfaces:** home/server.js, load.js, page.js, app/{logic,views,main,motion}.js as needed, related home/*.test.js, layout-check.mjs and home/docs/{track-page,server-and-safety}.md. Follow trackParts and Track from 2026-12-12-web-home-track-page and the browser terminal from 2026-12-25-browser-terminal-install-step. See approved mockup in the design. Follow the Home learning on narrow Peek.

**Steps, test first:** Update API, render, loader and layout expectations first. Test direct attachment, missing or invalid setup, wrong agent, unchanged release policy, both frames, Pop out, Overview stream updates, keyboard End to PR, old issue links and plan with issues. Then replace Issues in TABS with Terminal after Chat. Move the existing cached issue read and Line rows onto Overview, retaining tasks, failures, PR filtering and Facts navigation. Use agentOf and A.agents for the current track only. Read ~/.forge/person-terminal when serving the shell and terminal data with injectable test data (test config installed after Home starts, reload the page for new frame permissions). Accept only configured HTTPS or loopback HTTP origins without credentials, paths, parameters or fragments. Extend app frame-src only with those origins. Follow docs/install.md and multiplexers/{herdr-app,tmux,herdr}.md for URLs, encoding the live tN or tmux pane_id as arg, explaining manual selection for herdr. Explain missing setup, unsupported program or absent terminal through tabEmpty. Keep chat-only rows intact. Render a titled interactive iframe only while selected, keyed to the destination, with agent/repo and a persistent Pop out link to the same URL (target _blank, noreferrer). Keep it stable during refresh and avoid duplicate connections from motion copies. Check layout with narrow Peek, phone and desktop. Update the two Home docs.

**Verify:** `node --test home/api.test.js home/app.test.js home/track.test.js home/load.test.js home/server.test.js`

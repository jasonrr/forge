# Open a reusable worktree shell from Terminal in Run and Peek

**Design:** `docs/decisions/2026-12-26-worktree-shell.md`
Branch `feat/worktree-shell`. Verify with `node --test home/*.test.js && node home/layout-check.mjs --require`.

## Task 1
**Give Terminal a named shell independent of the agent**

**Exists because:** In Forge has no agent terminal, and a shell must be independent of Chat.
**Model:** sonnet

**Files and interfaces:** home/server.js, adapter.js, terminal.js, herdr-app.js, herdr.js, tmux.js, fake.js, page.js, app/{main,views,logic}.js, related home/*.test.js, layout-check.mjs, home/docs/{track-page,server-and-safety}.md and home/shell.js if useful. Follow 2026-12-26-run-terminal, 2026-12-25-browser-terminal-install-step and 2026-12-16-worktree-unavailable. Follow the narrow Peek learning in docs/learnings/home.md.

**Steps, test first:** Replace agent attachment tests with failing API, adapter, browser and render checks. Include an In Forge run, no agents, changed or unavailable worktree, missing setup, two concurrent opens, exit and reopen, stale response, native command errors and Pop out. Keep the existing origin parser, iframe policy, motion and Overview. Remove the obsolete Terminal-only fresh agent list plumbing. GET track and streams have no shell side effects. Supply an opaque key derived from the server’s repo, path and run card (branch for unowned tracks) via adapter.digest, no agent lookup. On Terminal mount POST /terminal once for this key, using the existing Origin gate and server lookup like /doc. Resolve only current local worktree rows, reject unavailable, stale or chat-only targets. Force a fresh engine read for run ownership before lookup, fail closed on an unreadable previously known run, and test same-path replacement. Owned runs can change branch or detach without changing shell. Check Git registration (and branch for unowned tracks, null means "(detached)") using parseWorktrees and git worktree list --porcelain before launching. Use argument arrays and server-owned cwd. No arbitrary browser command, cwd, URL or mux. Coalesce concurrent starts with the same key, no persistent extra store.

Choose a configured browser terminal independently of the agent, preferring the selected terminal when supported, otherwise the configured Herdr desktop app, tmux or Herdr TUI. Use native names per run, including for Pop out. hc run --bg --rm --no-notify --no-parent --name NAME --cwd PATH with no program starts the shell (verified locally), hc get by name finds live sessions. tmux on the default server uses a dedicated named session, new-session -d -s NAME -c PATH, with exact matching and no agent client switch. Herdr TUI uses a labelled workspace in the worktree like home/herdr.js and explains manual selection. Never start an agent or send keystrokes. On errors show a reason and retry. Keep the terminal iframe stable on updates, guard against stale responses on switching rows, show Shell · repo, make Pop out use the same URL. Update Home docs.

**Verify:** `node --test home/adapter.test.js home/api.test.js home/app.test.js home/track.test.js home/server.test.js`

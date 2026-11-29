# Learnings

## forge-owned-guidance (PR #8, 2026-11-01)

- Plan code mirrored bash `[ -f ]` with `statSync(p, { throwIfNoEntry: false })` → that only suppresses ENOENT, so EACCES/ENOTDIR throw; a TS port of a shell test needs a try/catch-false, and the parity test should include an unsearchable `.claude`.
- `codex plugin marketplace upgrade` only refreshes Git marketplace snapshots → the installed plugin stays on its versioned cache until `codex plugin add forge@forge` runs again; and upgrade on a local marketplace exits 1. Verify a CLI refresh path end-to-end in a throwaway CODEX_HOME before writing it into a plan.
- A worktree fallback written as one shell line ending in `cd "$WT"` → harnesses that run each command in a fresh process (Codex) lose the cd; say "run later commands in $WT" explicitly. Also: the rtk-wrapped `grep` in this shell miscounts patterns containing `$`; run verify greps with /usr/bin/grep.
- `.trim()` on a subprocess path is not `$(...)`: bash strips only trailing newlines, so a TS port must use `.replace(/
+$/, "")`, or parity breaks on paths that end in whitespace.

## herdr-work-panel (PR #11, 2026-11-02)

- A plan step that copies from a live user folder (~/.config/herdr-app/mods/forge) → the operator may delete it mid-build, and deleting the folder also deletes the install symlink placed there; plans should vendor the source into the repo at plan time and verify the symlink at each later task, not only in Task 1.
- A gpui-kit mod helper named `close` → Herdr calls `close(cx)` as the View's lifecycle hook when its tab goes away → a helper that runs `tab.close` then closes the *focused* tab, i.e. the agent that opened the check tab, and its space; it killed the build twice. Never name a View method after a lifecycle hook (check AGENTS.md "Cleanup"), and never write an unscoped `tab.close` in a mod or a verify line: close only a captured id.
- A plan that reuses an instance field across tasks (`this.base` = git base ref in Task 3, the editor's merge base in Task 5) → a later task silently clobbers state an earlier task's render reads; grep the plan for every `this.<field>` assignment before handing out tasks.
- `gh pr view` on a branch falls back to a CLOSED or MERGED PR when no open one exists → any "no PR yet → create" check built on it silently never fires for a reused branch; use `gh pr list --head <br> --state open`.
- `git worktree remove` without `--force` refuses untracked files but silently deletes ignored ones (`.env`, local config) → a cleanup skill must list `git status --porcelain --ignored` and stop on non-regenerable files before removing.
- A UI that offers per-stage verbs next to a skill that routes by reading → two routers that disagree (the panel said "Resume build" where the skill said review); when a design names one entry verb, every button should call it and only labels may vary.
- `git ls-remote --exit-code --heads origin <name>` matches path suffixes and returns 128 on a network failure → ask for `refs/heads/<name>` and treat only exit 2 as "absent", or a flaky network silently turns a resume into a fresh branch.
- `gh issue view <n>` happily resolves a PR number → check the URL contains `/issues/` before treating `#n` from prose as an issue.
- gpui flex children default to their content width, so `flex_1().truncate()` text without `.min_w(0)` pushes siblings off the pane instead of truncating → every shrinkable row needs `min_w(0)`; a plan for a gpui view should say so and include a narrow-pane screenshot check (split the check tab's own pane, close the tab by id).

## work-panel-live-state (PR #17, 2026-11-02)

- Repointing the mod symlink at a worktree mid-session → fresh tabs load the new code but the already-docked copy keeps the old build (it does not hot-reload across a symlink target change), and `herdr-app shot` returns the last painted frame, which stops changing when the window is not repainting → a plan that verifies the docked panel should have the human reopen it (or restart the app) after the install step, not try to remount it with `layout.hide`/`layout.show` from the CLI.
- A Done list sourced from `gh pr list --state all` → it includes every author's and every bot's merges; any view built from repo-wide PRs needs an author filter against `gh api user`, decided at design time, not found in review.
- Picking a branch's PR by state (open, else merged) → a re-created branch name inherits an old merged PR; a design that keys tracks on branch names should say how a reused name is told apart (merge time vs first commit).

## support-connected-machines (PR #22, 2026-11-02)

- A remote space vanishes from spaces() while its machine layout loads, which hits every space lookup, not only the agent join → plan each spaces().find for the missing-space case (location() needed a guard the plan only gave agentsOn).
- exec rejecting means two things: missing cwd locally, unreachable remotely → branch on machine before deciding to keep or wipe data.
- hc exec --on allows 16 concurrent execs per machine, and each open panel view refreshes on its own timer → never fan out per-worktree execs in parallel on a remote, and treat a rejected exec as "could not run", not as an empty result.
- `command -v herdr-app` only proves the binary exists; a Mac with no Herdr window fails every herdr-app call with exit 2 → gate desktop-app steps on `herdr-app status`.
- The forge repo is public: a manual check run on a private repo must be written up generically (the auto-mode classifier blocked a PR body naming private branches).

## forge-home (PR #29, 2026-11-06)

- `herdr-app check` and `herdr-app status` both pass a mod whose render throws a ReferenceError (a missing import) → only a live render (open the view, take a shot) proves a main.js change; brief implementers to grep every model call against the import line.
- A mounted mod copy keeps old code after a fix even though its error card says "re-renders on the next change" → close and reopen the pane/tab before re-checking.
- A plan live check that requires clicking inside a mod dialog (choose a mode, type, press Start) has no CLI path: herdr-app do can open the dialog but not click in it → write such checks as a CLI proxy of the same commands, or plan them for the human.
- The plan routed main-checkout drafts through /forge:start, but start only reads artifacts on the branch it creates, and an untracked draft never reaches that branch → before a plan hands a file path to a skill, read that skill's routing for where it looks; /forge:plan is the only skill that moves main-checkout drafts.
- A review-fix pass that changes load order (progressive render) can expose state that was only consistent at the end of the old sequence (Done before meBy) → re-review a fix with the question "what was only true after the old last step?"
- The same GitHub repo checked out on two connected machines doubles every per-repo list Home merges (Done showed each PR twice) → when aggregating across machines, dedupe by GitHub identity (nwo / PR url), not by root path.
- A per-key TTL cache with no stale-while-revalidate → every view opened after the TTL waits on the full sequential refetch; paint from the last result first, refresh behind it.

## issue-cleanup (#38, 2026-11-07)

- Telling a reused branch name's old merged PR from the worktree's own (the open question above) → HEAD commit time vs `mergedAt` works for merge-commit, squash and rebase merges (the branch's commits stay older than the merge); it misreads a worktree that pulls main after its own merge, which is the accepted ceiling.
- A missing count read as `Number("") || 0` paints a confident `0 commits ahead` on every card when the base ref is wrong → keep "could not read" as `null` and have the renderer drop the segment.
- A local `exec` rejects on a missing cwd (herdr.d.ts), so a local git call that "failed" is a verdict (the folder is gone) while a remote one is not (the machine may be unreachable) → branch on `machine` before treating a rejected exec as "keep the last data".
- `git symbolic-ref refs/remotes/origin/HEAD` happily returns a dangling target after the default branch was renamed → verify the ref it names like any other candidate before using it as the base.
- A `null` introduced for "unknown" reaches every renderer of the field, not only the one the issue named → grep all readers before relying on one formatter to drop it.

## plans-off-main (PR #41, 2026-11-19)

- `git diff --name-only base...HEAD -- docs/plans` lists deleted and edited files, not just added ones → every "the branch's plan/design" lookup needs `--diff-filter=A`; this PR's own diff (adding one plan, deleting five) named six files and `git rm` failed atomically.
- A routing rule that infers "the build already ran" from where changed files live (outside `docs/`) misfires both ways (a README edit, a docs-only build) → route on a recorded fact instead: the shelf's Stage and Done line.
- Plan files once shipped skill text verbatim with unquoted `$(basename "$PWD")` paths → test any copy-paste shell block in a throwaway repo with a space in its name and a non-`main` default branch before shipping.

## command-center (PR #47, 2026-11-20)

- A plan that embeds class-method code inside an indented markdown list → implementers paste it with the list's extra indent; strip the list indent from code blocks in plans, or tell the implementer to match the class's indent.
- A Herdr key handler that runs an action on `enter` → gpui auto-repeat fires it again while held (`KeyEvent.is_held`); guard actions, let only movement keys repeat.
- Replacing a clickable button with a spinner while a flag is set → any path that leaves the flag set (a click during a running refresh) leaves the UI with no way out; clear or honour the flag on every exit.

## track-pane-shared-pin (2026-11-20)

- A mod copy's `localStorage` is one store file per mod + props (`data/<mod>/store-<hash>.json`), not per pane, whatever Herdr's docs say → a value "remembered per pane" there is shared by every pane opened with the same props (every ⌘⇧J track pane read one pin, left behind by a test worktree in another session); verify "per copy" storage with two live copies before relying on it, and keep per-pane state in memory or in props.

## forge-show (PR #53, 2026-11-21)

- A mod's `writeTextFile(path, text, expected)` needs the file's current content as `expected`; with two arguments it creates a file once and then rejects every overwrite, silently if the call sits in a `try` → a helper that reads then writes, and a live check that runs the write twice, not once.
- `herdr-app check` runs a mod's `init()` for real, writes and overlays included → any mod that acts on files at start must return early when `checking()` is true, or `scripts/publish.sh` triggers it.
- `node --test <dir>/` fails on Node 22 (it reads the argument as a file) → write the glob, `node --test dir/*.test.mjs`.
- A hooks-module tool answered from a `tool.call` hook never reaches `tool.check`, so its permission guard is dead code → serve a registered tool from `tool.run`, and prove the guard with a run that must be refused (`claude --plugin-dir . --debug-file <f> -p …`, then grep the log for `tool.check`).
- fzf's full-screen interface covers anything printed before it starts → put the question in `--header`; check a picker with a screenshot, not from its exit code.
- A page pane's `serve` process keeps the code it started with, so a page rewritten by a newer script is overwritten by the old one on the next tick → when testing a page change live, close the pane and open it again; after a release, panes already open show old rendering until reopened.
- "Reloads only when content changed" was in the design but the version was a timestamp, and no test held it → when a design states a property, the plan needs a test that names it.
- The same rule written in four places (which blocks carry a command: hook, validator, refresh loop, page) had already drifted → validate once at the boundary and reject what the rest does not handle.
- A release-time check on a file shared with another tool (Codex reads `hooks/hooks.json`) cannot be run from a feature branch → list it in the PR as a step before the release is relied on, and say it is untested.

## show-in-openmausbot (PR #55, 2026-11-23)

- A plan that pastes a near-copy of an existing write routine (writePage → pageFolder) → review flags drift; plan a shared helper up front.
- A live card that reloads on any folder change → every "skip if unchanged" guard, pictures included, is load-bearing; say so in the comment or a reviewer will call it dead code.
- In zsh, ${VAR:+--flag value} passes one word → write optional CLI args out explicitly in hc/herdr commands.

## omp-show (PR #58, 2026-11-28)

- A plan's loader check that greps the debug log for the file name (`show\.js`) when the log names the module by plugin (`hooks module forge@inline loaded`) → the check can only come back "not run"; grep for the line the loader actually prints, and prove the module with a call that reaches it (a command view that must be denied).
- A plan that pastes the ask wording into a second module while exporting the command check from the first → review flags the drift anyway; when a rule is exported to keep one copy, export the strings that go with it too.
- A plan fact recorded as "both hosts: `before_agent_start` returns `{systemPrompt}`" without the type → omp passes `string[]` blocks, a template literal joined them with commas on every turn, and string-only test fakes passed; when a handler runs in two hosts, probe the event's shape in each host and give the test one fake per shape.
- A bug copied from an existing file (`routing.ts` had the same string-only prompt handling on `main`) → "follows the existing pattern" is not evidence the pattern works in a host it was never run in.
- `pi -p` and `omp -p` can hang on an open stdin, and `pi -p` does not exit after a blocked tool call → run headless probes with `</dev/null` and a time limit.

## omp-extension-files (2026-11-28)

- `package.json` `pi.extensions` naming a directory → omp expands an installed plugin's directory with `.mjs` and `.cjs` too (configured directories take only `.ts`/`.js`), so a `*.test.mjs` beside the extensions loads as one and warns at every start. List each extension file; a test pins the list. Check a loader rule against the code path for that install type, not a neighbouring one.

## page-picture-reads (PR #63, 2026-11-28)

- Reading every picture before writing output prevents partial files after a denied read → it does not make disk writes transactional: a failed rename can still leave copied assets and a temporary file; track write-failure cleanup separately (#64).
- An absolute path can name a FIFO → `readFileSync` can wait forever rather than return a denied read; picture inputs need a separate regular-file check if special paths are supported (#65).
- A sequence message accepted through its `from`/`to` branch can still carry an invalid `note` → rendering can throw after validation and leave earlier picture copies; validate optional fields on every accepted shape (#66).
- The approval review required the parked p2s on this branch → finish rendering before output, reject non-regular picture files, validate every supplied sequence note field, and stage changed output with hard-linked originals for rename-failure rollback; #64, #65 and #66 are now included in this PR.
- Hard-link backups work on APFS but fail on ExFAT → fall back to copying originals with their timestamps on filesystems without hard links; test both publication and rollback through that fallback. Interrupted staging cleanup remains a p3 follow-up (#71).

## agent-picker (PR #62, 2026-11-28)

- A gpui `Popover` keeps its default `top_left` anchor even at a pane's right edge: the doc says it is "clamped into the window", but a ▾ at the end of a row opened its menu past the pane edge, cut off → set `.anchor("top_right")` for any trigger that sits at the right end of a row.
- Herdr's `knownAgents()` documents no timeout, unlike `exec` (30 s) → never await it bare inside a `this.refreshing` window; race it against `cx.sleep(...)`, or a machine that stops answering freezes that view's refresh timer for good.
- Adding a control to a footer row whose message is `flex_1` without `min_w(0)` pushed the new control out of the dialog once the message got long (a long issue title) → any row gaining a control needs its text cell `min_w(0).truncate()`, checked with the longest real data, not the empty state.
- A controlled gpui Popover's open state lives in the mod (`this.menu`), and an unmounted Popover reports no close → when the row holding an open menu stops rendering, the state sticks (here it kept Home's keys off). Collect the ids a render draws and clear any open id that isn't among them.
- A gpui Popover takes the keyboard when it opens and does not hand it back to the view's own focus handle when it closes (every Home key went dead until a click on the row) → on every close path (on_open_change false, item click) call the view's handle .focus().

## show-pane-remote (2026-11-29)

- The show pane flickers only over Herdr's remote path → the phone app, and the desktop app showing a terminal on a remote machine. A desktop viewing a local terminal never flickers. Over the remote path any new terminal-browser frame can blank the whole pane, even a single added dot (A/B tested via CDP from the phone). An idle page paints nothing; the 1.5 s `.v.js` poll produces no compositor frames. [INFERENCE, untested] terminal-browser's `render.transport` auto likely uses shared memory locally and inline image data remotely, so the gap between dropping the old image and the new one landing exists only remotely.
- `render.presenter full` (terminal-browser, applies to new windows) is the only setting where an update ever came through clean over the remote path. Tested from the phone: one-dot edit clean 1/1 under full and blanked 1/1 in a new control window under auto; in-place updates under full blanked 5 of 9; reloads blanked 5 of 5 (3 under auto, 2 under full). A spike that redraws the page in place (one frame per update, scroll kept; branch `spike/show-in-place`) only halves the blanks, so the fix belongs in Herdr's remote image relay, not the page.
- A show pane started while the phone is viewing its space fails terminal-browser's graphics check ("Unsupported terminal", exit 1) → open it while the desktop is viewing that space. Reproduced 3 times, from both the spike and the main checkout.
- A page pane's `serve` process keeps the `show.mjs` it started with, and rewrites `.html`/`.v.js` on every view change → a newer `open` and an older `serve` race on the same files (the live charter pane still runs the 0.6.0 serve). Any change to the page's file contract has to tolerate an old serve, or restart the pane.
- "Tiny on the phone" is Herdr's single PTY size per terminal → whichever viewer touched it last owns the size. When the phone owns it the page re-lays out to ~358 CSS px and reads fine. When the desktop owns it (137×63 here, 1086 CSS px), the phone draws that grid scaled down to about a third. The page CSS is already responsive, so forge has nothing to fix here.
- `hc ls --json` is an object (`{machines, terminals, hidden_finished}`) whose terminals carry no `argv`, and on the Mac it lists no remote terminals → a check for "which terminals run X" has to `hc get` each address (on the remote, via `hc exec --on`); the live check's serve count was done that way (PR #73).

## show-local-window (PR #73, 2026-11-29)

- A plan probe that fakes a header window's mirror with `sh -c 'echo …; sleep'` → the header's own kept-window guard (`check(mirror, ["mirror", serve])`) says "no" and closes the window at once, and closing an overlay window removes its terminal; a probe for a view with a self-check must satisfy that check (here argv `sh -c … sh mirror <serve>`).
- `h_flex` lives in `gpui-base`, not `gpui-kit`, and `herdr-app check` fails the import → grep each gpui import against the right `declare module` block in gpui-kit.d.ts before writing it into a plan.
- `props()` read after an await in a bare promise from `on_click` may not resolve to the clicking copy → capture `props().overlay` inside the click and run async work in `cx.spawn`.
- `herdr-app do` prints `{"error": …}` and exits 1, so `herdr()` (execFileSync) throws on every refusal and `!herdr(…).error` never sees one → read a refusal from the thrown `e.stdout`; test fakes for herdr-app refusals must exit 1, or the suite passes on a branch real Herdr never takes.
- A mirror that treats SIGHUP as "the person closed the window" also gets SIGHUP from the watcher's own `hc kill` (hangup first, no signal choice) → any cleanup kill of a process that owns a park record must hide the record first, and restore holds left by a crash on the next start.
- `terminal.park` answered without an error but did not take in one of three live opens (manual park right after worked) → a park is not proven by its reply; check the pane is gone (issue #78).

## import-muster (PR #80, 2026-11-29)

- Importing a tree with a `pyproject.toml` one level down makes `dev_scripts/setup-worktree.sh` run `uv sync` in it, leaving an untracked lockfile in every new worktree → the install proof's "engine/ is clean" check and the shelve and cleanup gates failed; when a branch adds a manifest, start a second session in the worktree and read `git status` before calling it done.
- The worktree bootstrap only runs when a session starts in the worktree, and a controller that entered it with `EnterWorktree` never triggers it → the per-task reviews saw a clean tree and missed what the branch reviewers (fresh sessions) hit at once.
- A plan's time budget measured on a machine without Hermes's `.venv` does not hold where the real `hermes` CLI is present: `engine/tests/test_kanban_contract.py` drives it in a fresh home per test (10 to 15 s each) and the suite takes 6 to 7 minutes → budget whole-suite runs at 8 minutes and use single-file runs in task Verify lines.
- A worktree-isolated Claude Code session refuses compound shell lines that name git (`a && git …`, `sh -c`, `git -C`) → a plan's one-line Verify cannot run as written there; put it in a script file or run the parts one by one.
- `gh pr view` prints a multi-line hint to stderr when its output is captured → a body read with stderr merged gets the hint pasted into the pull request on the next edit; read it with `2>/dev/null`.
- A pipe to `tail` hides a long test run's progress and its exit code → an implementer could not tell slow from hung; write the output to a file and read the file.

## show-render-test (2026-11-29)

- A test that forced a render failure with a 20,000-deep object relied on `JSON.stringify` overflowing the stack, which Node 26 no longer does → it failed on `main` on one machine and stopped `publish.sh`; force a failure with something every runtime refuses (a circular value), never with a resource limit.

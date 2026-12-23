# Learnings

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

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

## muster: muster (PR #1, 2026-10-07)

- `python3 -m pytest` assumed by the plan, but the system python3 has no pytest → verify commands fail as written; run them inside a project `.venv` (`uv venv .venv && uv pip install --python .venv/bin/python pytest`, then `. .venv/bin/activate`).
- A contract test file that mixes modules (test_kanban_contract imported rc_intake and rc_run) cannot port whole in the first module's task → assign each test to the task that ports the module it imports, or it silently drops.
- The plan inventoried scripts, not the live crontab: the source ran a third every-minute job (`rc_run.py flush`) the plan never named → read `crontab -l` (or the scheduler) when porting cron-driven code; muster-flush.sh was added at Task 7.
- `hermes plugins validate` uses a RecordingContext whose get_config returns the default, so it never sees Hermes rejecting a plugin setting key whose first segment is reserved (`model`, `plugins`, `security`, `settings`; hermes_cli/plugins_state.py) → every command crashed under real Hermes; only a temp-HERMES_HOME run of the real CLI caught it (setting renamed `agent_model`).
- Hand-mirroring a host path resolver (board db) missed profiles, the `HERMES_KANBAN_DB` pin and slug normalisation → when code runs inside the host process, import the host's resolver instead of copying it.

## muster: base branch (issue #4, 2026-10-07)

- A config suffix on a free-form path (`owner/name=/path@base`) → any `@` already in the path parses as a branch that `check-ref-format` accepts, so the clone path is silently cut; exempt only the unambiguous form (`/@`), document the rest, and validate every git ref argument (`--base -x` reached `git fetch` as an option) in the one function all launches route through (`launcher.plan`).

## muster: hardening (issue #7, 2026-10-07)

- Free text passed as an argparse positional after options (`kanban block --kind K <card> <reason>`) → a reason starting with `--kind=` is parsed as the option and the block fails with exit 2; put `--` before the positionals whenever any of them is agent- or human-written.

## muster: 2026-10-07 carried from rc-intake docs/learnings.md

- A hermes call without `HERMES_HOME` set → it reads another home's board; set it before any `hermes` call. Do not pin `HERMES_KANBAN_HOME` to it: hermes shares one board root across profiles (`kanban_home()`), so pinning forks the board away from the gateway; ask `hermes_cli.kanban_db.kanban_db_path` for the db path.
- A hook that can fail the agent → the agent stalls on a hook error; every fallible step goes inside the retry/log net, exit 0 (only `done` with no context exits 1).
- A Notification hook matcher that includes `idle_prompt` → a wait card for every idle ping; exclude it.
- A hook that opens a wait card without reading the ledger first → a wait card on a finished or blocked ledger; read the ledger first.
- Removing a worktree without checking the pane's agent state yourself → a live agent loses its checkout; check state before `worktree remove`.
- Idle judged from a clock or a single sample → false idle; idle is a persisted first-seen time of an unchanged fingerprint.
- Judging a prompt delivered by the call returning → a brief that never arrived looks sent; save "sending" before the prompt call and judge delivery by herdr state + `completion_seq` + the UserPromptSubmit hook's sha256.
- Trusting `kanban show --json` for the block kind → it lacks `block_kind`; read it from the board sqlite read-only.
- Treating an untrusted-path `agent_not_ready` as a failure → a retry loop on a question only a person can answer; it is a person-wait.
- A test fake that keys a resource globally when the real system keys it per repo (fake herdr: branch unique across all clones) → a cross-repo bug cannot even be reproduced; key fakes the way the real system does.

## muster: issue-run outbox (issue #5, 2026-10-07)

- Saving an event only after its delivery failed (the design the issue proposed) → a hook killed mid-move still loses it; save first, deliver from the outbox, and make every move read state first so a replay never repeats one.
- A routing check on "the directory exists" (`intake.recover`: `runs/<card>/` means an ad-hoc run) → it misroutes as soon as another kind writes there (issue cards' outboxes); key on the record file (`run.json`), not its directory.

## muster: automatic approvers (issue #2, 2026-10-08)

- A rule that requires "both labels" from one dict keyed by label name → an entry whose label equals the main label collapses it to one label event, silently weakening the rule; reject the collision in `config.require()`, and reject unknown entry keys so a typo (`lable`) cannot silently fall back to the default.

## muster: Project status (issue #3, 2026-10-08)

- The issue named `gh project field-list` as the source of the ids, but `item-edit --project-id` needs the Project's node id, which only `gh project view` returns → read the real `gh` JSON (`--format json` against a live Project) before writing a fake, not the issue's sketch.

## muster: proposal snapshots (issue #14, 2026-10-08)

- A command the agent runs from its own shell, routed through the hook entry point (`hook propose`) → it reads stdin like a hook and hangs on the pane's tty until the 30 s timeout; exempt agent-run events (`done`, `propose`) from the stdin read in both `events.hook` and `adhoc.hook`.
- A PreToolUse gate keyed on the tool payload alone (`tool_name` + `tool_input`) → PostToolUse carries the same payload, so the answered question's close was denied and its wait card stayed open; gate on the hook event (`notification` = PreToolUse here), not on the payload.

## muster: actionable decisions (issue #17, 2026-10-08)

- Answering a Claude dialog by keystrokes (Escape + prompt) → fragile and interrupts work; a `PermissionRequest` hook runs in parallel with the pane's dialog and its `updatedInput.answers` answers an AskUserQuestion natively (verified live, also under `--permission-mode auto`), so answer through the hook and let whichever side answers first win.
- A `PermissionRequest` hook that exits 2 (argparse on an unknown subcommand, an older plugin) → Claude reads it as a deny; register it as `<cmd> permission || exit 0` so any failure leaves the dialog to the pane.
- `gh pr checks` (with or without `--required`) exits 1 with "no checks reported" on a repository without checks → a merge gate built on it refuses every merge there; gate on `gh pr view --json mergeStateStatus` and let `gh pr merge --match-head-commit` stay GitHub's authority.
- Switching a card to the `wake` delivery mode → Hermes sends no ping at all; make it conditional on muster being able to page the human itself (platform, bridge hook in the pane's settings, a fresh gateway heartbeat), or idle and old-pane waits go silent.
- A plain message to a Telegram group bot in privacy mode → never reaches the gateway (only replies to the bot, @mentions and commands do); after "Other", send a `ForceReply(selective=True)` that mentions the human, so their phone opens a reply bound to the question.
- PostToolUse's `tool_input` for an AskUserQuestion gains `answers` and other fields → a fingerprint of the whole input never matches the PermissionRequest's; fingerprint `questions` only.
- A kanban wake is an internal event and skips `pre_gateway_dispatch` → a plugin cannot swallow the woken agent's commentary there; skip the wake (no subscription when muster pages itself) and have the skill reply a bare `[SILENT]`, which Hermes drops on internal turns, when it has nothing new.
- A subagent's permission prompt (payload carries `agent_id`, `agent_type`) → Claude shows its dialog only after the PermissionRequest hook returns (2.1.295), so herdr never shows the pane blocked and a bridge that waits for `blocked` drops it; skip that check for subagents, and hold one only while the gateway is up.
- A muster pane runs `--permission-mode auto`, so a harmless command never prompts → to test prompts live, add a `permissions.ask` rule for one exact command to the throwaway worktree's ignored `.claude/settings.local.json` after launch; Claude reloads it live and the ask rule overrides auto mode.
- Herdr's `agent_status` is read off the screen, so a scrolled-back pane read `idle` while its dialog was still up, and the gateway staled a live request as "Answered in the pane". Claude sends the PermissionRequest hook SIGTERM when the pane answers a permission prompt first (2.1.295), so take that as the signal and never herdr's screen status.
- Trusting that SIGTERM for a pane-answered AskUserQuestion too → none came (2.1.302): the bridge's hook heartbeated for 5 h, the request stayed `open`, and every topic reopen asked it again (#42). The host's own evidence is the AskUserQuestion's PostToolUse/PostToolUseFailure, or the next UserPromptSubmit; `bridge.settle` ends the request from those.
- muster rebuilt Hermes surfaces it could have reused: heartbeat, lock, typed-answer parser, clarify bookkeeping and settle tracking. It also shipped permission prompts as numbered clarify buttons over JSON, because Hermes's approval card was "private". A simplicity review against Hermes's source cut them. Two cuts were reverted on purpose: the narrow tap/reply authorization (talking to the Hermes agent is not permission to approve) and the outcome edits (the human must see whether an answer arrived). Rule in AGENTS.md: approved surfaces first, unavoidable private use in `muster/hermes_private.py`, tracked upstream (#20).
- An "Allow session" button sent back as `updatedPermissions` (a session `addRules` for the exact Bash command) → Claude asked again for the identical command, with or without an ask rule. Claude's own "Yes, and always allow access to <dir>" did not stop the next `touch` there either (2.1.295). So the card offers only Allow once and Deny; never offer a scope Claude does not honour.

## muster: outcome labels (issue #21, 2026-10-09)

- A ✓ label written right after the PermissionRequest hook prints its answer → it confirms the stdout write, not that Claude applied it (the pane can win, or Claude can exit, at the same moment); label what muster knows ("Sent to Claude") and keep ✓ for outcomes muster verified.

## muster: run topics (issue #24, 2026-10-09)

- Hermes's Telegram sends retry a gone thread without it (to General), and `SendResult` does not say which thread a message landed in → muster cannot tell from a send that a topic was deleted; probe the topic itself (`reopen_forum_topic`: TOPIC_NOT_MODIFIED when open, "thread not found" when deleted), and never answer a muster message found outside its topic.
- A subscription with `--chat-type forum` → the coordinator's wake gets session `…:forum:<chat>:<thread>` while the human's replies in that topic are `…:group:…` (the adapter builds inbound sources with "group"); keep the configured chat_type and add only `--thread-id`.
- Presenting a request the moment its new topic exists, then running the repair that re-presents the run's open requests → the prompt was sent twice; hold presentation until the repair for that thread has run.

## muster: labelled buttons (issue #22, 2026-10-09)

- Putting option labels on buttons cut to a phone-safe width → two labels sharing a long prefix (`… us-east-1` / `… us-west-2`) or a blank label give buttons the human cannot tell apart, which Hermes's numbered buttons never did; number the buttons (and their body lines) whenever plain labels would collide or be blank.
- A topic name built from the readable title alone (`app#24 Fix it`) → two runs with the same title match the same topic-created notice and can adopt each other's topic; end every name with the ledger id and ignore a notice that matches more than one run.
- Hermes's `create_handoff_thread` returns None for every failure, including a timeout after Telegram made the topic → a retry on None can make a second topic; call create once per destination and, without the notice, fall back rather than retry.
- A repair that writes "done" after a loop that logs and skips failed card subscriptions → the coordinator's wake stays on the dead topic with no retry; keep the unmoved cards, retry them, and mark done only when notify-list shows each one at the new destination and not the old.

- Hashing the UserPromptSubmit `prompt` as delivery evidence → Claude Code hands a long paste to the hook wrapped as `\n\n<pasted_content id="…">\n…\n</pasted_content id="…">\n`, so a delivered send-back never matched and muster offered retries while Claude worked on it; record the hash of the text inside that exact wrapper too, and test with a fake that wraps as Claude does.

## muster: retired run topics (issue #28, 2026-10-10)

- A topic retired only by the step that removes the worktree (cleanup's `conversation.finish`) → a ledger archived by hand, or a workspace removed by hand, left its topic `open`, and the deleted-topic probe made a new one when the human deleted it; gate every create and reopen on a fresh board read of the ledger (`archived` → delete, never recreate), and write `closed`/`deleted` only after Telegram confirms the call.
- Treating "no such task" from `hermes kanban show` as archived → a gateway pointed at the wrong board (or HERMES_HOME) would read every run as gone and delete every topic; delete only on an explicit `archived`.

## muster: duplicate error reports (issue #34, 2026-10-16)

- Hermes's kanban `create --idempotency-key` returns only a non-archived card (kanban_db.py:1201) → an archived card's issue, still open and labeled, gets a fresh card on the next tick; record a resolved approval event (`held.json` closed, `launch.json` retired) and skip it in intake, so only a new label event re-authorizes.
- A first design keyed duplicates on arrival time (60 min window) → it holds every unrelated report in the window and still cannot tell one incident from two; the human redirected to a cheap model judgment through Hermes's own `ctx.llm` + `register_auxiliary_task`, with the live run's agent making the final call.
- Blocking a held card `--kind needs_input`, then unblocking it on release → the run's own later `needs_input` block sends the card to triage (same-kind re-block); hold with a generic block.
- A herdr prompt to an idle agent with a muster wait card open → the prompt hook takes it as the human's answer and closes the wait; deliver only when no `muster-wait` marker and no queued event exist in that run.

## muster: finished runs with a vanished worktree (issue #33, 2026-10-16)

- Cleanup found runs only through worktrees that still exist, and retired a topic only after a removal it made itself → a `done` run whose checkout vanished another way (#480) was never seen again, and the gateway's probe kept its topic open forever; reconcile from the durable records (conversation.json, launch.json, run.json) by path, not only from herdr's listing.
- Wrapping an existing locked helper (`retire` takes `launcher.launch_lock`, non-blocking per open file) inside the same lock → the run refuses itself as "busy"; split the body out so one lock covers the recheck and the write.

## muster: design review (issue #36, 2026-10-16)

- A side effect riding on an event the agent waits for (the coordinator's wake inside the `proposal` delivery) → its failure kept the version from arming, and as a queued entry it would stop the queue and switch off `reconcile`'s backstops; give it its own outbox event that `drain`, `reconcile` and cleanup's owner check step past (`runs.owned`).
- A one-tap action whose payload another agent wrote (Send back's revisions) → the human would send words they never saw, labelled as theirs; put the payload on the message itself, capped so the cut never reaches it.

## muster: topic lifecycle (t_b9615602, 2026-10-16)

- A conversation closed only as a side effect of deleting a resource (`cleanup.remove` -> `conversation.finish`) → every resource blocker (dirty tree, child process, ownership mismatch, stale request) kept a finished run's topic open; close on the work's own end (the merge) and let resource checks gate only the removal.
- A "liveness probe" built from a mutating call (`reopen_forum_topic` on an in-memory timer) → it undid every human close and fired again on each restart; with no read API, detect a gone topic from evidence a send already leaves (a prompt that fell back to General), never by changing the thing checked.

## muster: channels design (issue #40, 2026-10-17)

- The Hermes docs say plugin platform factories run before core handlers, and the 2026-10-08 decision planned a Slack guard on that → in the Slack adapter source, core `hermes_clarify_*`/`hermes_approve_*` listeners are registered first and Bolt runs only the first match, so a plugin cannot narrow who answers Hermes's own Slack prompts; muster's Slack prompts use muster-owned action ids, and claims about precedence are checked in the adapter source, not the docs.
- A "durable prompts" skip rule written as "every question has a saved message" → a permission request has no questions, so it read as fully shown and would never be presented; define the slots per request kind.

## muster: channels implementation (issue #43, 2026-10-17)

- A test that patches the conversation clock (`shared.now`) for `closed_at` while requests stamp `created_at` with the real `time.time()` → every request looks newer than any close, so an "older than the close never reopens" test passed through the reopen path; set the patched clock from `time.time()` where both timestamps meet.
- A follow-up step after a terminal state (unsubscribing a `deleted` run's cards), gated on a new field → every older record lacks the field; gate on `unsubscribed is False`, not falsiness, or each old deleted reference would be stepped again.

## muster: run progress (issue #46, 2026-10-17)

- Ordering "review-ready" against the newest tool event → the agent's own `hook done` runs in a Bash tool whose PostToolUse lands after it, so the run would never read ready; order it against the next human prompt (a send-back), not tool events.
- A "never repost" guard written as `saved.get("lost_thread") == thread` → with no topics the thread is `None`, so every main-chat run matched and was never posted (caught by the plan attack); compare a stored `{"thread": …}` record, never a bare value that may be None.

## muster: undoable cleanup (t_b8907f9d, 2026-10-18)

- Backing up a checkout with `git stash push -u` → it rewrites the working tree and the stash stack every worktree shares; build the same three-parent commit with `commit-tree` from trees written through temporary `GIT_INDEX_FILE`s, so `git stash apply --index` restores it and nothing live is touched.
- `git bundle create` given a bare commit id → it silently leaves that commit out; name it with a ref (deleted right after), and verify by fetching the bundle into an empty repository, never by `bundle verify` alone.
- `git init` on an existing directory → succeeds and reuses it; a restore command that must not overwrite starts with `mkdir`.
- A file flagged assume-unchanged or skip-worktree → `git status`, `git add -u` and `git worktree remove`'s dirty check all skip its edits, so a backup built from them verifies yet misses them; read the flags with `git ls-files -v` (lowercase tag or `S`) and keep the checkout (issue #49).

## muster: human collaboration UX (2026-10-18)

- Formatting Slack text by running agent text through Hermes's `adapter.format_message` alone → it escapes only broadcast mentions, so a raw `<@U…>` in agent text would still ping; escape with `shared.slack_text` first, then convert: `format_message` keeps existing entities and still turns `**bold**`, headings and `[x](url)` into mrkdwn.
- Writing Markdown into a Telegram clarify prompt → muster's clarify path (`send_labelled_clarify`, like Hermes's `send_clarify`) HTML-escapes the text, so `**` shows literally; Telegram cards get plain text (`shared.plain`), and only a separate `adapter.send` message (the full review) gets Hermes's MarkdownV2 conversion.
- Using a stored outcome string as a state marker ("Sent ✓" picked out delivered send-backs) → rewording it for humans would have silently broken re-review; match outcomes through a constant that also accepts the old string (`sendback.SENT`).
- Telegram's re-presentation after a restart cleared `partial`, so a human's answer to one question of several was lost on every gateway restart; keep the parts and present only the unanswered questions.
- Giving an early design tap to the version's question only when one was open at scan time → a question asked and answered in the pane between two scans was never seen, so a later ask for the same version got the old tap; reconcile ended questions first, even when none is open.

## muster: clarify-code-organization (2026-10-19)

- Moving functions between modules keyed by bare name → `launch`, `recover`, `relaunch`, `note` and `log` exist in both core and runs, so a name-keyed map rewrites intake's own `launch()` calls to `adhoc.launch`; key every move by (source module, name), and qualify only references that resolve to a module global (symtable), never locals that share the name (`run`, `plan`).

## muster: clear-decision-messages (2026-10-19)

- Making a tap act at once (one-tap send-back) → requests already on screen were created under the old rules (their card never showed the feedback), so the new fast path would have sent text the human never saw; gate the new behavior on a field only new requests carry (`hints`) and keep the old confirmation for the rest.
- A gateway test whose tap now reaches `decisions.run_of` or `obsolete` → it runs the real `hermes kanban` / `gh` CLI, which is slow enough to time out a 2 s wait; stub both in any test that drives a send-back through the gateway.

## muster: slack-working-and-review-order (2026-10-20)

- A coordinator review woken by a kanban card in a Slack thread → Hermes posts its tool-activity bubble at the coordinator's first tool call, so Muster's finished review always lands below it (Slack orders replies by post time), and `display.platforms.slack.cleanup_progress` likely never fires for these turns (an authority-admitted wake replies through `session_ingress.deliver_response`, which skips the post-delivery callbacks); lead to the review from the thread parent instead of trying to reorder replies.
- Adding a field to the Slack thread parent that appears after the status line was edited (the review's permalink) → `gateway.scan` runs `progress_pass` before it presents requests and `progress.due` only re-edits on new text, so the parent would never show it; refresh the parent where the field is saved.

## muster: slack-acceptance-design (2026-10-20)

- Muster's tests used `fake_slack` plus `fake_hermes.Subs`, which records subscriptions but posts no ping → Hermes-owned messages (the notify+wake "🔍 is reviewing" ping, the coordinator's tool-progress bubble) existed in no test, so a stale review line and a leftover bubble passed every suite. Test the thread with Hermes's real gateway and Slack adapter against its own stand-in, and assert the exact visible set of messages.
- An isolation stub for `herdr` or `gh` placed earlier on PATH → `core.prepare_env` prepends `$HOME/.local/bin:/opt/homebrew/bin`, where the real binaries live, and the production `hermes` launcher runs `python3 -I`, which drops `PYTHONPATH` and so any sitecustomize shim. Intercept at `core.run`, and put the wrappers in the test `$HOME/.local/bin`.

## muster: human-directed-agent-messages (2026-10-20)

- A blanket "never prompt any agent" in a skill, written to keep review feedback behind the human's tap → the coordinator read it as "no mid-run delivery exists" and refused a message the human asked for; scope a prohibition to the thing it guards (its own feedback, approvals) and name the allowed path.
- zsh's `echo` turns a JSON `\n` escape back into a newline → check single-line encoded text with `printf '%s'`, not `echo`.

## muster: markdown-decision-attachments (2026-10-20)

- Trusting Hermes's public `adapter.send_document` result → on a failed upload both the Slack and Telegram adapters post a "couldn't send file" notice and return that notice's `success=True`, so a caller would claim a file the human never got; Slack uploads through Bolt's `files_upload_v2` (it raises), Telegram through `hermes_private.send_document` with an `on_error` that returns the failure.
- Expecting a permalink from `files_upload_v2` → `files.completeUploadExternal` answers only `{id, title}` per file; ask `files_info` for the permalink, and say "the files in this thread" without it.
- Recording only which files a Telegram card got → a deleted topic remade by the repair re-presents the card in the new topic, which then said "the Markdown files above" over none; record the topic with the files and send them again when the card's topic differs.

## muster: slack-acceptance (2026-10-20)

- Hermes's e2e harness gives the child gateway `HOME=<tmp>` and `HERMES_HOME=<tmp>/.hermes` → Hermes takes that for the native default home, gives it the bare `ai.hermes.gateway` label, finds the real account's plist (it reads `pwd`, not `HOME`) and refuses to start while production's gateway runs; give the child its own `HOME` apart from the gateway home.
- A dead-port `HTTPS_PROXY` with loopback in `NO_PROXY` → Hermes's Slack adapter sets the proxy on its clients explicitly, even for a 127.0.0.1 stand-in, and skips it only when `NO_PROXY` names `slack.com`; list Slack's hosts there and lean on the stand-in's fake token for Slack egress.
- The "slack-working-and-review-order" guess that `cleanup_progress` never fires for wake turns → wrong: against a real gateway the coordinator's bubble is posted and deleted within a second of its turn; the stale reply that stays is the notifier's "🔍 … is reviewing" ping, on both the design and the PR path.
- A scripted builder that only proposes → Muster's card ends "the builder hasn't asked yet"; a real builder then asks with AskUserQuestion, and its held `PermissionRequest` hook is what receives the approval, so drive both hooks. Likewise set the fake pane idle after a `Stop` hook, or a send-back is refused as "the builder was busy".

## muster: stale-review-notices (2026-10-20)

- A card subscribed `notify+wake` → Hermes's notifier posts its completion as a thread reply that Muster never gets an id for, so it can never be retired. For a notice the status message already carries, subscribe `wake` (Hermes still wakes the coordinator with the summary as handoff), and switch a long-lived card's mode in place with `notify-subscribe` naming only its row key and `--delivery-mode` (last-write-wins).

## muster: activation-after-merge (2026-10-21)

- A prompt edit committed straight to main without `MUSTER_REGOLD=1` (1296583, c459877) → main carried two failing tests (`test_brief_keeps_forbidden_list`, the prompt goldens) until the next prompt change; regenerate the goldens and fix the needles in the same commit as any prompt edit.
- A side step after an irreversible action caught only the exceptions its author listed, while `core.subscribe` raises `core.LaunchError` → a merge that landed would have been recorded as failed; after the irreversible part, guard a follow-on step with `except Exception`, log it (and the log write itself), and let a later pass retry it.

## muster: agent-owned-setup (2026-10-22)

- A 308 s `herdr worktree create` (radicalcandorai#518) looked like slow dependency installs → 300 s of it was one `npm audit` bulk request that hung until npm's default 300 s `fetch-timeout`, inside the repo's synchronous post-checkout bootstrap; checkout, LFS, `uv sync` and both installs took ~8 s. Time a stall from npm's own debug logs (`~/.npm/_logs`: each file's birth is an install's start and its mtime its end; `verbose audit error` names the call) and from file birth times in the worktree, before redesigning the launch path.

## muster: configurable-operating-profile (2026-10-22)

- Treating "which profile muster runs under" as a value muster could route to → Hermes loads each plugin, its `config.yaml` settings and its `plugin_data_dir` per profile home (`hermes_cli/plugins.py` `_plugin_managers_by_home`), so the only safe setting confirms the loading profile; naming another would split config from state. The plugin settings form also has only static `choices`, so a profile picker is a text field. Name the profile from the home (`get_active_profile_name`), as the gateway names itself to its notifier, not `current_profile_name`, which an env pin can override.
- `core.hermes_home()` now returns the served profile's home under a multiplexed gateway → anything read from it (the Telegram DM fallback's `TELEGRAM_HOME_CHANNEL` in `.env`) is that profile's, not the host's; a test that overrides the home must give that home its own `.env` or a set `notify_chat_id`.

## muster: profile-safe-test-setup (2026-10-22)

- A test sandbox that replaced only `HERMES_HOME`/`HERMES_KANBAN_HOME` → run inside a Hermes agent (Bean: `HERMES_PROFILE=bean`), Hermes's `current_profile_name` took the inherited pin over the sandbox home and 72 subscription read-backs failed; a board pin (`HERMES_KANBAN_DB`) could likewise reach the live board once Hermes imports. The sandbox now drops every inherited `HERMES_*`; a test that wants another profile sets its own pin.
- Hermes's dev `.venv` editable install maps root modules statically, so a root module added after the install (`hermes_yaml`) is unimportable there while production works (its launcher puts the checkout root on `sys.path`) → conftest appends that root. `hermes --run-module pytest` is not a test runner: with a temporary `HERMES_HOME` it builds a ~1 GB dependency environment per data root, which `tests/test_kanban_contract.py`'s real-CLI fixture also triggers on every test.

## muster: hermes-update-2026-11-01 (PR #72, 2026-11-01)

- The acceptance rig called the gateway ready once the Slack socket opened → the local Hermes Slack-health commit (2d7a947838) publishes `retrying` until its first Socket Mode watchdog tick (~15 s), and `decisions.gateway_up` reads the published state, so every lifecycle launch fell back to the channel and the gate failed on both the old and new install. The rig now waits for the published `connected`, as muster does.
- muster's cards bypass Hermes's `_ask_human`/`clarify_tool`, so they missed `agent.redact.redact_approval_display` (all secret shapes, hidden characters shown) → `core.display` applies it at render; requests keep raw labels because answers map back by index. `tests/fake_hermes.py` replaces `agent.redact` wholesale, so a new function muster calls there must be added to the fake or the Telegram gateway tests fail silently in a background handler.
- A card has a second text besides its blocks: `shared.fallback` builds the notification/screen-reader text from the raw question → redacting only `render`/`buttons` left the secret in the push notification; any display rule must cover `fallback` too.

## muster: orca-host (PR #73, 2026-11-12)

- A plan that adds a key to a record, claiming "existing tests pass unchanged" → exact-dict assertions break (test_core links, test_decisions run_of); grep tests for `== {` on that dict before claiming it.
- Reading a record earlier inside a loop (here: parsing the card before `paths.add`) can drop a side effect another branch relied on → a corrupt card stopped claiming its path and a run record could remove that worktree; keep claims before anything that can fail.
- A test that inspects lazily-filled state (a target link filled only in check()) passes vacuously; run the test against the pre-fix code before trusting it.
- A reviewer's "fail closed" fix on a lookup every launch makes (raise on any orphaned terminal) turns a rare crash-window miss into a stall of all launches after a routine restart → before applying an invariant fix, check how often its trigger state occurs on the hot path.
- A plan's verify command for an opt-in suite (tests/acceptance) copied only the opt-in flag → it fails at import without HERMES_AGENT_DIR; copy the whole invocation from the suite's README.
- Discovery that lists through the configured host (here `hosts.configured()` in cleanup) makes that host's outage stall every other host's cleanup → list from the shared substrate (git) and let a down host read as "unknown", never as an error for the whole repo.
- A side effect placed only on the create path (Orca's external-worktree visibility) is skipped by crash recovery and adopt, which reuse an existing checkout → put idempotent preconditions on the step every path passes through (open_tab), not on create.
- A live check run with the desktop window open does not cover the headless runtime (`orca serve`): pane titles need a renderer → run host live checks in every runtime mode the operator will use.
- A live test that worked only because Orca happened to be quick (a git-made checkout removed or opened at once) hid a launch bug: Orca finds a checkout git made about 16 s later, with no rescan command → wait for a host's discovery on the shared step (open_tab), and have live tests follow the real flow (open a terminal) rather than shortcut it.
- A live test on a fresh untrusted repo leaned on Orca reporting Claude's trust dialog, which it does only sometimes → run live agents in a repo Claude already trusts, as real runs do (worktrees inherit the repo's trust), and leave the dialog mapping to the fake.

## muster: activate-alert-pr-link (2026-11-14)

- A link saved only in a card's body (the Activate card's "ledger … | <url> | head …") never reaches the human: Hermes's needs-input alert shows just the title and the block reason → anything the human must act on from the alert goes in the block reason.

## muster: herdr-core-host (PR #84, 2026-11-19)

- A mutation check made with macOS `sed -i` (no backup suffix) edits nothing and the "failing" test still passes, so the check looks done and proves nothing → use `sed -i ''` and confirm the edit with `git diff --stat` before reading the test result.
- Probing the host CLI live during planning (hidden throwaway terminals) settled every shape the fake needed before any code; the probes a reviewer then asked for (a dialog after typing, name reuse, status stability) took one command each → probe live while planning, and again whenever a reviewer names an unverified shape, instead of hedging in code.
- A one-shot planning probe read `hc get` on a just-started shell (no `foreground`) and the plan generalised it to "foreground only while a program runs"; a moment later hc reports the shell itself as foreground, which would have refused every launch → probe a state after it settles, not only at the instant of creation, and let the opt-in live test run before the docs task.
- The plan typed `export K=V; claude` into a host shell to copy Orca's flow. On a host whose shell is a pane a person keeps using, the run's identity overrides (GH_TOKEN=, GH_CONFIG_DIR) outlived the agent and would have made the person's own gh calls act as the bot. → Pass an agent's env as `env K=V <agent>`, so it ends with the agent. Check first that the host still detects an env-launched agent (hc does).

## muster: clarify-attempt-text-response (2026-11-19)

- A Hermes name with no leading underscore (`resolve_text_response_for_session`) was still deleted without notice, because it was never on Hermes's published plugin list (`website/docs/developer-guide/plugins/public-api.md`) → check a name against that list, not its underscore, before relying on it; the other clarify calls muster makes (`register`, `wait_for_response`, `get_pending_for_session`, `clear_session`, `attempt_text_response`) are unlisted too.
- `tests/test_hermes_private.py` reads the local `~/.hermes/hermes-agent` checkout, so it fails on unchanged main whenever that checkout drifts (here `send_clarify` and `send_document` shapes) → run it on origin/main before blaming your diff.

## muster: standalone-muster (PR #89, 2026-11-21)

- argparse with `exit_on_error=False` still calls `error()` for missing args but raises `ArgumentError` for a bad `choices=` value → a parser meant to raise one error type needs both the `error()` override and an `ArgumentError` catch.
- A second implementation of a Hermes CLI (the file ledger) matched the contract test but diverged on untested fallbacks (thread-less subscription matching, #90) → name the CLI's fallback rules in the plan, or the contract test, when cloning a CLI.
- A CLI answer path built on `decisions.answer_part` must skip "duplicate" slots as the channels do, and the channels' "covered Approval" rule lives only in `gateway.S.covered` (memory) → any new decision surface has to re-derive it from `decisions.approval_slot`; a public helper in decisions.py would stop the drift.
- Standalone `runs.acked` returning True made `runs.flush` mark a run `closed` the moment its card was done, and the plan used "not closed" as "review pending" → under Hermes `closed` meant "the wake was delivered"; when a backend has no notifier, a delivery flag cannot stand in for "reviewed". Key a review queue on the review artifact (a build request), not on delivery state.
- A file-per-record store keyed by a CLI argument (`ledger.load(card)`) was a path traversal until review → validate ids against the generator's shape at the one load function, the way `inbox.ID` guards request ids.
- Three reviewers running pytest at once on one machine starved each other (the hermes-param contract tests never finished for two of them) → tell parallel reviewers to run only the files-scoped tests, and run the slow full suite once in the controller.

## muster: role-contracts (2026-11-28)

- `diff.ignoreSubmodules=all`, set so muster's git starts nothing inside a directory an agent made, also hides staged gitlinks from `git diff --cached --raw` → the nested-repository refusal never fired, and its unit test passed only because it fed a faked `--raw` string. A check that must see gitlinks passes `--ignore-submodules=none` on the command line; test it against a real nested repository.
- Muster reads files an agent wrote (`BLOCKED.md`, report files) with the operator's reach, which is wider than the agent's → an agent can symlink a file it cannot read and have muster paste its first line into a chat. Never follow a symlink when reading agent-written text that leaves the machine.
- Run inside a muster pane (`MUSTER_PANE` set), `tests/test_standalone_e2e.py` fails ("a builder pane cannot answer its own request"), and in this Herdr desktop session `tests/test_bridge.py`'s two self-SIGTERM tests hang, on unchanged main too → run the suite with `env -u MUSTER_PANE` (and `-u MUSTER_RELAY` in a relay session) and `-k "not sigterm and not pane_answering_as_the_hook"` there, and say so.
- `srt` refuses a blocked HTTP request with its proxy's own `403` (`X-Proxy-Error: blocked-by-allowlist`), and `curl -s` exits 0 on any HTTP reply → the live attack "internet by address" reported an escape that was a refusal. A network attack must use `curl -f` (or check the status code and remote IP) before "it answered" counts as "it got out".
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` in a session's settings `env` forces the permission mode back to default (Claude Code 2.1.332 prints "Permission mode forced to default" only on stderr), and the Bash tool then lost `GIT_CONFIG_GLOBAL` → an interactive role pane prompted and paged the human, and `claude -p` (where a prompt silently becomes a denial) hid it from the live test. Pair `dontAsk` with `permissions.denyInsteadOfPrompting` and assert the warning is absent.
- In `dontAsk`, Claude Code refuses Bash commands its safety check flags (long compound commands, ones setting `PYTHONPATH`), even inside an allowed sandbox path, and `claude -p` probes with short commands all pass → a role whose only write path is the shell can fail on how the model phrases one command; test roles with a real interactive pane, not only `-p`.

## muster: role-pane-path-and-dialog (2026-11-28)

- The operator's shell PATH held another project's `.venv/bin` (`python`, `pyright-langserver`) inside the home folder → in a role pane `python` resolved there and was unreadable behind the wall, and the language server on PATH is what made Claude Code offer its pyright plugin. Look at what the pane's inherited PATH actually resolves before blaming the wall or the prompt.
- Putting the worktree's tool folders on the pane's own PATH also changes how the pane finds `claude` → a repo whose dependencies ship `node_modules/.bin/claude` would start that binary, unsandboxed. Change the PATH of the agent's commands only (Claude Code's `CLAUDE_ENV_FILE`), never the PATH that launches the agent.
- A role-only `CLAUDE_CONFIG_DIR` looked like the way to give roles their own Claude Code config, but the macOS Keychain sign-in belongs to the default config folder → `claude -p` there answers "Not logged in". Probe sign-in before designing around a separate config folder.

## muster: role-clean-env (2026-11-28)

- On herdr-core a variable exported in the shell that runs `muster launch` never reaches the pane even without `env -i` (hc starts its own login shell; a probe terminal showed `MUSTER_MARKER` absent), while what the operator's rc files export does (`OPENAI_API_KEY` set in a plain hc shell) → a live "marker" check for env leaks must look at names the pane's own shell exports, not one set in the launching shell, or it passes before the fix too.
- Claude Code adds its own variables to every Bash command (`CLAUDE_CODE_*`, `AI_AGENT`, `GIT_EDITOR`, `SHELL`, `TMPDIR`) and its sandbox adds proxy and `GIT_CONFIG_*` ones, so a role command's `env` is longer than the allowlist muster passes → compare an `env | cut -d= -f1` list against the operator's own exported names, not against the allowlist.

## muster: role-pipeline (PR #102, 2026-11-28)

- A plan's Verify line named a test file whose tests hang (`tests/test_bridge.py`, the SIGTERM tests) → the implementer's run never ended; a Verify command must be one the planner has run to its end, with the suite's standing `-k` filter.
- An exclude pathspec naming a path the repo ignores makes `git add` refuse the whole stage → build such lists from what git reports now, not from a list saved earlier, and test staging against a real repository.
- A walled coder told only "git add fails" concluded it could not remove a tracked file → say what muster does with each kind of change (edits, new files, deletions), not only what the role cannot do.
- A transition saved in two steps (index, then step) left states no step function expects → one save per transition, sessions started by a function the next flush can call again.
- An unfamiliar repo stops the first role session at Claude Code's trust dialog → the first run in a new repo needs a person at the pane once.
- A reviewer's output file was opened with a plain `open` and parsed with `json.loads` → a FIFO or 60,000 brackets from one misled agent froze or aborted the flush for every run; a file an agent wrote is opened non-blocking, size-checked, and parsed with RecursionError caught.
- An expected-failure list made the suite green and hid two tests failing for a real reason (a changed private Hermes shape) → triage such a list by cause before adding to it (issue 103).
- A human's Skip was recorded only by the action it led to → a crash or a failed publish between the two un-did the answer; save the answer as state the step reads, then act.
- A wall that allows a folder allows every file in it → the role's wall is not the commit's filter; muster checks the staged paths against what the step may produce before it commits.

## muster: stuck-runs-visible (issues 95 and 96, 2026-11-29)

- A check that reads the host each flush opened its card the moment the host said "blocked" → it pre-empted the agent's own hook, whose questions and buttons were then lost; a second signal for the same event waits one flush for the first.
- "Not blocked" was computed as the absence of "blocked" → a vanished pane read as recovered and archived the only card; act only on a positive reading.
- A list that hides a slot and an answer that counts slots derived "which slots" separately → the human's choice was dropped as a duplicate while the command reported success; one function gives the slots to both.

## muster: test-suite-audit (PR #111, 2026-11-29)

- A list of "known failures" marked non-strict xfail hid tests that failed only under the wrong interpreter → the two real alarms on it (Hermes had reshaped a private name muster writes) were muted with them; a test that cannot run in an environment fails or skips with its reason, never joins a list.
- A drift test read the Hermes source for a string that could appear anywhere in the file → it stayed green through three shape changes that would break the call; check the structure the call depends on (the class's bases, the signature, no override).
- A helper thread looped until the code under test did something → when that code broke, the test hung for hours and swallowed SIGTERM instead of failing; every wait in a test has a bound.
- A workaround was updated to a private shape that only newer Hermes has → the declared minimum version silently became wrong; a change to hermes_private.py checks the oldest tag `requires_hermes` allows.
- Parallel reviewers and mutation agents shared one worktree → one saw another's temporary mutation as a failure; each gets its own checkout.

## muster: agent-kinds (PR #112, 2026-11-29)

- A harness's first start in a new worktree can show a dialog the host reports as "no agent" (Codex: "Trust this folder?") → the launch times out as "not ready"; start it with the folder already trusted, and test a first launch live, not only in a folder the harness has seen.
- A macOS permission dialog can block every process of a CLI at once (Codex, even `--version`, for 15 minutes) → a hang across unrelated commands is the machine, not the change; ask the human to look at the screen.
- `core.prepare_env` puts `~/.local/bin` first on PATH → a test wrapper named `muster` earlier on PATH is not what hooks run; a live test of hook code must point `config.muster_bin` at the wrapper.
- An agent with its own question UI (Codex) will use it unless the brief forbids it → the host keeps saying "working" and no card opens; the brief must name the one way to ask.
- A harness that binds extensions again in each sub-agent (omp) sends the sub-agent's events as the run's → check `ctx.agent.kind` before trusting an extension event.
- A check that types into a pane needs the same guards as the dialog path it replaces (stale version, already answered, never twice on recovery) → list the dialog path's refusals first and port each one.

## muster: codex-roles (PR #120, 2026-11-29)

- A harness that saves its login by rename (Codex `auth.json`) cannot share it through a symlink in a per-run home → the copy goes stale or signs the original out; read how the login is written before designing a per-run home.
- A value read from the environment at several moments of one run (`CODEX_HOME`) differs between the launch shell, cron and recover → the pane, the wall and the server list disagree; decide it once at launch and save it on the run.
- Resolving a writable path to its real path turns a folder the agent can replace with a link into a write grant on the link's target → refuse a writable path that is itself a link before resolving anything.
- A fix for one review finding introduced a worse one (the real-path rule) → a fix to a wall gets its own re-review with a live probe, every time.
- `gh pr view` prints a hint to stdout in some states → take fields with `--json … -q` and never the last line.
- A shell helper with a short timeout moves a slow command to the background and returns nothing → give `muster tick` and other slow commands an explicit timeout.

## muster-cutover (PR #84, 2026-11-29)

- Moving a plugin's manual out of the folder the plugin installs from leaves its error messages and setting descriptions pointing at files an install does not have → text a running program prints names a URL, not a path relative to the repository.
- A branch that moves old files into `docs/decisions/` makes `git diff --diff-filter=A -- docs/decisions` list all of them as added (the pathspec hides where the renames came from) → the review skill's "the design this branch adds" lookup and Home's design link pick a wrong file on such a branch; name the design by hand there.
- The two `tests/test_bridge.py` tests that hung in a Herdr desktop session pass now, and `scripts/test-engine.sh` no longer filters them → ignore the older `muster:` learnings that tell a planner to add `-k "not sigterm and not pane_answering_as_the_hook"`.
- A plan step that bounds a whole-suite run with an alarm shorter than the suite on the build machine can only ever report "timed out" → bound the specific tests in question, then run the suite once without the bound.
- `gh pr create` at the end of a `set -o pipefail` script piped through `tail` failed with no output while the push before it had worked → check the remote state before re-running an outward step.

## handoff-fixes (PR #122, 2026-11-29)

- A handed-off pipeline's first run on a repository meets everything no plan listed: the repo in `repos`, a `role_prepare` entry, write access for the publishing login, a test runner that finds a Python inside the wall → check each before the first launch, and run one throwaway task first.
- A role's command check on top of the OS wall adds refusals and no protection: 28 of 47 role sessions had harmless shell lines refused in `dontAsk`, and a brief that forbids "another spelling" turns each refusal into a check that never ran → allow `Bash` by rule and let the sandbox confine it; prove both halves with a real run (the line runs; `touch ~/x` still fails).
- A check that names a filter (`-k`) or a whole suite that cannot pass inside the wall → a regression passes the task's check, or a coder spends its turn proving a failure is not its own. A Verify names whole test files that pass inside the wall; the whole suite is the coordinator's, outside.
- A human's ruling given at a stop that the next reviewer never sees → each fresh reviewer re-argues the same line against the plan's literal words. A ruling must be in the reviewer's brief, above the task, and said to hold.
- A "fix" that adds a merge path for an exceptional state (a skipped pipeline's draft) brings that state's whole life with it: what the card offers, what GitHub reports just after "ready", who completes the card → three of the branch review's four p2 came from that one task. Count those before adding the path; the per-task reviewer sees only the diff.
- Plan steps that say what to change in a fake ("pop from the front", "the fake that answers git") without reading the fixture → the two plan reviewers found a blocker and five wrong guesses. Read the fixture a test step leans on before writing the step.
- A commit made with `git commit -- <paths>` while another agent edits the same file commits that agent's half-done edit too → when two agents share a tree, give them disjoint files, not just disjoint commits.

## forge-muster-merge-p4-home (PR #127, 2026-11-30)

- A plan written before the phases it depends on merged (its `[UNVERIFIED]` items name another branch's plan) → its kind lists and line references go stale as those land (here Codex roles); rerun the plan review against the merged code before building, not only the ambiguity pass.
- A guard against acting in a handed-off worktree added to one surface (Home rows) → the other surface on the same track (the track pane's NEXT, doc buttons, Shelve) still started a second agent there; put the "does a run own this worktree" rule in one helper (`runLive`) and grep every caller of the next-step code when adding it.
- "A run exists" is not "a run is at work": the engine keeps ended, reviewed and turn runs listed → a guard keyed on any unfinished run hid Shelve and Remove worktree on merged tracks; key it on the states where a builder may be active.
- Live UI proofs on the person's own Herdr window → a renamed copy of the mod (`mods/forge-p4`, with `mod: "forge"` rewritten) opened as tabs in your own space renders every view on real data, but clicks and keys on the person's display are out of bounds; a plan should say which proofs need a click so they land in the driver's live run, not in the build.
- A cheap implementer removed a true sentence from AGENTS.md because it believed the test it names did not exist → when a doc task deletes a claim, grep for the claim's evidence before accepting the deletion.

## short-turn-marker (2026-11-30)

- A role's hooks write markers only into an `activity` folder that `progress.launched` makes after `send_prompt` → a turn that ends within seconds of its brief lost its `prompt`/`stop` markers and `pipeline.turn_ended` fell back to the ten-minute IDLE_AFTER; make the folder before the brief is sent.

## faster-engine-tests (2026-11-30)

- pytest deletes old `pytest-N` folders under the shared `pytest-of-<user>` root when it starts, and a nested pytest started by a test counts too → a test that spawned pytest took 61 s deleting an old full run's 1.2M files, and the outer run paid the same at start-up where `--durations` never shows it. Give a nested pytest its own `--basetemp`, and keep the files each test writes few.
- Each real-Hermes kanban contract test made a Hermes home of about 41k files (69% of a full run's files) → those tests are opt-in with `KANBAN_LIVE=1`, and `publish.sh` sets it.
- conftest's autouse `sandbox` fixture deletes every `HERMES_*` variable → an opt-in switch named `HERMES_…` silently never turns on; name opt-in switches like `KANBAN_LIVE`.

## fewer-stops (PR #153, 2026-11-30)

- A plan step that says how many tests fail first (task 5: 7 of 9) or how many files change (task 8: "two files", one named) was not checked when the plan was → the implementer reported 6 of 9 and one file. Leave counts out of a plan unless the plan check ran that step alone.
- Sonnet implementers skipped the failing-first run twice when the brief only listed it as a step → say in the dispatch brief to run it before writing code and to put its output in the report. After that it ran every time.
- A new path that lets work go on without a person (parking findings) was planned without tracing who reads "nothing blocking" downstream → the by-itself merge rule's clean verdict would have merged a parked p2 untapped; all three branch lenses found it. When a change removes a stop, list every reader of the state that stop used to guard.
- Two loops that share one counter (failed checks and fix rounds) → a rule keyed on the counter (park at the limit) fired for findings that never had a fix round. Key a new rule on the fact it means (a recheck happened), not on the shared count.

## muster: home-stale-runs (2026-12-01)

- muster: cleanup's `settle()` walked only `conversation.every()` (runs with a chat topic) → on a machine with no chat channel no finished run was ever retired, `status --json` kept every old run, and Forge Home showed weeks of merged work as In progress and stale blocked runs as Needs you. It now walks every run record too.
- muster: `status --json` lists only open decision requests (answered and executing ones vanish) → a surface cannot tell from status alone whether archiving a run is safe (an answered by-itself merge still runs on an archived card); Home offers Archive only on runs the engine itself marked blocked.

## muster: blocked revision (PR #169, 2026-12-01)

- A send-back leaves the ledger card done, and `adhoc.reconcile` (the idle page) runs only while it is ready → anything a revision needs a human for must open its own wait in `deliver()`'s done branch, or it is only a log line (issue 161).
- A pipeline run's prompt closes no wait card (the pipeline owns its own), and a finished pipeline keeps its coder pane for send-backs → a wait opened from `deliver()` on such a run needs its own close, or its marker swallows every later wait.
- A file that remembers which card muster opened is lost by one failed `block` or `archive` between the two writes → ask the board instead: the card's block comment already says what opened it, and a retry reads the same answer.

## codex-interactive-sandbox (2026-12-01)

- An interactive Codex launch passed only `--no-daemon` (the mod forwarded Herdr's program `run` unchanged; the start and plan skills spelled the same argv) → Codex's default `workspace-write` sandbox kept the network off and the worktree's git directory read-only, so every `gh` call and commit asked for approval. `--no-daemon` is about the background server only. All three paths now add `--dangerously-bypass-approvals-and-sandbox`, as the engine's plain run does; `engine/tests/contract/agents.json` holds the argv and `contract.test.js` checks both skills and `launchArgv` against it.
- Herdr's programs.json can change the `run` of the built-in `codex` key, not only add new keys → appending a flag by key alone breaks or overrides the person's own command (Codex 0.171 exits on the bypass beside `--yolo`, `-a` or `--approve-for-me`, and the bypass silently beats `--sandbox read-only`). `launchArgv` adds nothing when the run already sets a sandbox, an approval policy or a profile.

## muster: orchestrator (2026-12-01)

- A prompt submitted in any pane of a run ends every open question of that run (`bridge.settle`, called by `adhoc.handle` with no `keep`) → a second agent muster prompts in the same run (the orchestrator) would end the very question it was given. Keep a question the run itself holds out of `decisions.open_requests`, which every channel, status and `bridge.settle` read, rather than patching each reader.
- A run whose card completes is marked closed by the flush, which never calls `advance` for it again (`runs.flush`) → whatever a run must do at its end (close a pane, post a comment, ask one more question) goes before `adhoc.complete`, not in `advance`'s finished branch.
- `ensure_sessions` made every session it delivered the run's own pane (`run["launch"]`), the one a send-back reaches → a session that is not a step's must be kept out of it, or a send-back types into the wrong agent.

## orchestrator (PR #173, 2026-12-01)

- A plan that says existing assertions "keep passing as written" after a wording change (T7: `SKIP_SAYS`, `what_stopped`) → grep the old strings in every test before saying so; five assertions in three other test files had to change.
- A task that adds a keyword argument to a function other tests fake (T8: `release.merge_rule(..., by=)`) → list every fake of that function in the task's files, or its first run breaks suites outside the file list.
- An implementer brief that only cites the standard's "test first" line → sonnet implementers wrote tests and code in one pass on T2 and T3; an explicit "paste the failing output before production code" line in the brief fixed it from T4 on.
- Per-task reviews that each read one task's diff passed every task clean, and the branch review still found three p1s, all in crash/replay windows between saves and side effects (build_done, rewait, a shared Stop marker) → a plan that adds a new step with a side effect (a merge, a card completion) should name its replay test per save point, not leave it to review.
- Several sessions sharing one per-run hook marker (the Stop mtime, the session-end event) → a new role's session can end another role's turn; give a new session kind its own marker before it ships (issue #174 is the remaining case).

## decide-together (PR #188, 2026-12-01)

- A build controller that awaits the Agent tool in a script loop → the tool returns at launch, not at the end, so every review and fix round started at once on one tree; dispatch one agent per turn and wait for its notification.
- `.claude/dev-loop.md` is tracked in this repo, though AGENTS.md and the skills call it gitignored → a rule that reads the level from "the dev-loop file here" lets a branch set its own level; check `git ls-files .claude` before trusting a config file as the operator's (#191).

## muster: timeout-kills-group (2026-12-01)

- core.run's timeout killed only the program it started → under srt, the sandboxed bash and uv lived on holding the worktree's .venv lock, so every `muster recover` hung on that lock and timed out again. A command now runs in its own process group, and a timeout kills the group.
- uv inside srt can hang for good in its first network setup (a SystemConfiguration lookup that never answers; intermittent, seen 2026-12-01 with uv 0.13.9, srt 0.0.83) → a role_prepare that downloads can stall at random. A retry with a warm cache passes.
- After a group kill, waiting on the pipes (communicate) still hangs when a grandchild left the group with setsid and keeps them open → wait on the process (proc.wait()), never on its output.
- role_prepare runs again on recover, over what the failed run left → a prepare command must be safe to run twice (`uv venv --clear`, not `uv venv`).

## muster: plan-review-recheck (2026-12-01)

- Plan review started two fresh full-lens reviewers every round, with no word of the last findings → each round could raise new blocking findings and a sound plan used up its three rounds (RC-Data-Tools#244). Rounds after a fix are now one recheck reviewer, as a task's review is.
- A pipeline flag saved one write before the goto that clears the step's sessions → a restart in that gap reads the old sessions under the new flag. Decide what a step reads from the sessions it has, not from a flag saved beside them.

## multiplexer-adapters (PR #198, 2026-12-02)

- `orca worktree create --agent … --prompt` on a folder Orca does not know as a repo → the error is `agent_session_operation_unknown` ('could not confirm the launch outcome'), not `repo_not_found`; check `orca repo show --repo path:<dir>` first.
- `orca orchestration send` from a shell outside an Orca terminal → `no_active_sender_terminal`; only a session with `ORCA_TERMINAL_HANDLE` can send, so a report-back cannot be tested from another multiplexer.
- `orca worktree rm --worktree path:<checkout>` with two agent terminals open in the checkout (CLI 1.4.272, app 1.4.259) → it deleted the files, left `.git` and the git worktree entry, and returned `worktree_removal_in_progress` after 180 s, twice; Orca kept listing the workspace after `git worktree remove --force` cleared the disk. Close with `orca terminal close --worktree path:<checkout> --all`, then `git worktree remove`; Orca drops the entry within about 30 s.
- That hang was not the command: the CLI was newer than the running app (the background service had not restarted since the upgrade) → compare `orca --version` with `orca status --json` (`.result.runtime.appVersion`) and restart before replacing a platform's own command; after the restart `orca worktree rm` finished in under 1 s and the adapter uses it again.
- A plan's shared rules section does not reach an implementer who is given one task → each task must say to read that section, or the brief must paste it.
- `contract.test.js` asserts on skill text (argv tables, a sentence count) → a plan that moves skill text must list those assertions and retarget them in the same task.
- `orca worktree create --branch <taken name>` → Orca adds a number suffix and succeeds, so "stop if the branch exists" never fires; check the branch is free with git first and compare `.result.worktree.branch` (it is `refs/heads/<name>`).
- A dispatch that checks the agent kind after it makes the checkout → the fallback ("build inline", "cd to the path") finds the branch taken and the plan moved; check the kind before anything is made.

## agent-models (PR #200, 2026-12-02)

- `gh pr view --json body` read through a tool that merges stderr into stdout picks up gh's "hint: … gh event listen" notice, and writing that back with `gh pr edit --body-file -` stacks the notice into the PR body each tick → read the body with `2>/dev/null` before editing it.
- A skill that reads a new line from the gitignored dev-loop file inherits whatever seeding that skill does: build and review-branch copy the file into a fresh worktree, plan does not → a new dev-loop line read by plan is silently absent in a /forge:start worktree (issue #204).

## muster: srt and uv (issue #199, 2026-12-02)

- A role_prepare `uv sync` inside srt hung until the launch gave up ("no answer in 300 s"), while `curl` to the same host through the same wall answered in 0.3 s → uv's HTTP client asks macOS for its proxy settings (`SCDynamicStoreCreateWithOptions`, mach service `com.apple.SystemConfiguration.configd`) and srt's Seatbelt profile blocks that lookup by waiting, not by failing. `sandbox.profile` allows that one service, for srt and (since #244) for Claude Code's own sandbox, which takes the same keys. When a tool hangs inside the wall and works outside it, `sample <pid>` names the blocked call.

## muster: orca-host-live (2026-12-02)

- An Orca command that never finishes, or an error reply with `"_meta": {"runtimeId": null}` → the CLI was newer than the running app (CLI 1.4.272, app 1.4.259: the background service `com.stablyai.orca.serve` had not restarted since the upgrade); compare `orca --version` with `orca status --json` (`.result.runtime.appVersion`) before calling it a bug in the command.
- Replacing a platform's own command because it failed → a two-step removal of our own was built, reviewed and had four findings parked, then the cause was the version mismatch and the human chose the native command back (it may do more in Orca's UI than we can see); check versions and restart before writing a replacement.
- Running a hanging remove command against the live test's fixed names → Orca kept those workspaces as "still deleting" and refused the names until its service restarted.
- A design that promises to fix an issue before anyone has read the tool's help → #87 needed a flag Orca does not have; check the native command exists before the design names the fix.

## muster-configure (PR #212, 2026-12-02)
- A helper that runs `config.require()` before `config.load_file()` inherits `standalone = False` and demands the hermes executable → set and restore `config.standalone` too; tests on a machine with Hermes cannot see it, so hide Hermes in the test.
- A "use your gh login?" confirm that defaults to yes when a value is already set lets Enter replace the approver → default a replacing confirm to no when the file already has a value.
- tomlkit `doc[key] = list` drops the comments inside the old array → a configure step that promises to keep comments must edit arrays in place (issue #213).

## stopped-revisions-and-levels (PR #220, 2026-12-02)

- After a send-back the ledger card stays `done`, so every check that runs only while it is `ready` is silent for a revision → a new page or clock for a first build needs its twin in `adhoc.revised`.
- A wait card closes on an event from the pane, and a merge sends none → whatever ends a run from outside the pane needs its own close in the flush.
- `.claude/dev-loop.md` can be tracked, so a rule read from the worktree's copy is a rule the branch under review wrote → read a permission from main (`hooks/level.sh`).
- A run has one wait card for every kind of wait, and an open one swallows the next → code that closes it must first read what opened it (`adhoc.wait_says`), or it drops a real question.
- macOS opens `.Claude/x` as `.claude/x`, but `git ls-files` matches case → ask git with `:(icase)` when the answer guards a file that is then read from disk.

## muster: plain-handed-up-questions (2026-12-02)

A question handed to the human reads in this order: the reason, "My pick" (the orchestrator's only), then Details. Answer text is cut at a word, never mid-word.
- Filtering a shown question by a text prefix ("Muster would pick") → strips agent-written paragraphs the human must see whole; remove muster's own paragraph by identity, never by matching text.
- Capping redacted text to its pre-redaction length → a silent mid-sentence cut that can flip meaning; redact first, then cap at a word boundary.
- A send-back that asks a shut-in coder to merge main or push → the coder blocks with no question (#222).

## muster: merge-conflicts (PR #230, 2026-12-03)

- A half-done merge kept in a worktree someone else uses → three reviews, three new ways to strand the run; make the conflicted merge an ordinary commit (`git merge-tree --write-tree`, `git commit-tree`) in a copy, and no state is left to repair.
- A fix that depends on the coordinator → a machine or channel with no agent gets nothing; muster's own roles are the only agents every run has.
- `role_prepare` runs with a network → run it on the base's files when the branch holds code nobody has merged.
- A wait card closed by one check and opened by another → the same ping every few minutes; the check that closes it must know who still waits.

## one-dev-loop-reader (PR #251, 2026-12-03)

- Claude Code replaces `$1` in skill text with a skill argument, so plan's shell function ran `dir=--decide` → put no positional parameter in a skill's shell block.
- macOS `tr` in a UTF-8 locale stops at a byte that is not UTF-8 and the rest of the file is lost → run `LC_ALL=C tr` on text a person wrote.
- A dialog that reads its defaults in the background can change them between the click and the launch → ignore a read that ends while a launch runs.

## muster: cleanup-tracebacks (PR #246, 2026-12-03)

- muster: an `except` that turns an error into `NotReady` (cleanup's `owner_free`) → the handlers that print a traceback never see the original error; call `trace(error)` before the new raise.

## dev-loop-main-ref (PR #273, 2026-12-03)

- A remote that is not `origin` or `upstream` can be a contributor's fork or a push target, even when it is the only one → never read a permission from its `main`.
- `git rev-parse` fails in the same way for "no repository" and "git refuses this one" → match the text "not a git repository (or any" under `LC_ALL=C` before you read a file as one no branch can write.

## hand-off-clean-up (2026-12-03)

- `muster launch` returns when the first role has its brief, but the plan and design are committed only when the first coder ends (`--plan`) or the plan is accepted (`--design`) → a draft removed after the launch is on no branch yet; the run folder's copy is the safe one, so the engine compares with that and removes the draft itself (`take_drafts`).
- Herdr cancels a closed dialog's tasks, but its `exec` goes on → work that must follow a long `exec` belongs to Home's refresh, not to the dialog.
- `git log --find-object` on a branch also matches the base's old history → use the range `origin/<base>..<branch>` to ask what the branch itself added.

## engine-takes-the-draft (PR #277, 2026-12-04)

- A caller that must guess when a file is safe to delete gets a new edge with each fix → let the side that holds the copy delete the original.

## ci-and-production-releases (PR #279, 2026-12-04)

- A file's time comes from a coarse clock on Linux, so two writes in one instant tie → set the time from `time.time_ns()` when order matters.
- A test that awaits `asyncio.all_tasks()` once misses a task that a task starts → loop until none is left.
- A next version committed after each release gives two merged changes one number → let Claude Code use the commit id.

## muster: own-secret-redaction (2026-12-04)

- Tests that needed Hermes's `agent.redact` failed in each sandboxed run and stopped three of them → a sandboxed run has no Hermes, so a test must not need it. Check with `HERMES_AGENT_DIR=/nonexistent`.

## notice-cards (PR #299, 2026-12-04)

- A plan with a blank line between `## Task N` and its bold title → the checklist command in /forge:build reads the title from the next line and writes empty titles. Put the title directly under the heading.
- A caller that saves a card's id only after the post returns loses the card when a later step fails → save the id when the card is made, with a mark that it is not sent yet.

## glossary-renames (PR #306, 2026-12-05)

- A guard script that runs `git grep` inside `if` reads exit 128 (bad regex, bad path) as "no match" → it prints OK having checked nothing; a guard test must fail on an exit above 1 (#307).

## glossary-mode (PR #309, 2026-12-05)

- A capability probe with `grep -q -- --<flag>` matches any longer flag with that prefix (`--mode` in `--model`), and argparse then reads the new flag as an abbreviation of the old one → probe a flag with `grep -qw`.
- A one-time rewrite script that uses `sed -i` silently fails on a symlink on macOS, and an `&&` list hides the failure from `set -e` → write through the link (`sed > tmp; cat tmp > f`) on its own lines, and test the script on a symlink, a broken file and a missing path.

## glossary-hidden (PR #310, 2026-12-05)

- A guard regex that allows a word only after one letter (`(^|[^l])\.park` keeps `terminal.park`) also catches the escaped form `terminal\.park` in test regexes → plan the guard pattern against every spelling in tests, or the builder rewrites the tests to dodge it.
- Replacing a verb word for word ("parked" → "hidden") breaks the past tense ("pages it hidden") → a rename plan names the verb forms ("hid", "has hidden"), not only the participle.
- A plan that dictates a migration script by hand drops paths the earlier script covered (`profiles/*` in decide-to-mode.sh) → a plan for a state-rewrite script lists the earlier script's paths and its skip-a-bad-file rule as requirements.

## glossary-model-name (PR #313, 2026-12-05)

- A plan's "For the pull request body" line → build makes the body from the task checklist only, so the note was missing until review; add it when the draft PR is opened.
- A guard pattern that spares one API's `tier:` key → it also spares the retired `model_tiers:` in YAML; retire the whole old setting name as its own entry.
- A one-time key rename script → check whether the new key is already there, or a person who set it by hand gets a file that no longer loads.

## glossary-start-a-run (PR #317, 2026-12-05)
- A rename that brings in a new project word (Sandboxed) can collide with an older banned-word test (`engine/tests/test_prompts.py` banned "sandboxed") → grep the tests for ban lists of the new word when planning a rename.
- A clean-break rename of saved file names and keys leaves a window between merge and the migration script where timers read the new names only (duplicate run, wrong hold state) → a plan for such a rename names stopping the muster timers before the pull, in its PR note.

## glossary-coder (PR #319, 2026-12-05)

- A rename plan that lists the saved texts to keep (ANSWER_SENT, the choice label) missed sendback.DELIVERED, which is compared through SENT → before planning a rename of user text, grep every tuple or set that saved outcomes are compared against, and list each member.

## glossary-multiplexer (PR #321, 2026-12-05)

- A bulk rename of "host" in tests also caught "the gateway host", a channel's host → only the full engine suite (test_gateway.py is outside the task's Verify list) found it; run the whole suite after a word rename.
- A rename script listed only the record files the plan named (run.json, launch.json, workspaces) → the branch review found pipeline.json sessions and decision requests also carry the key; before writing a migration, grep every writer of the key into saved data.

## glossary-run-card (PR #324, 2026-12-05)
- A surface API number is also pinned in prose skills (openmausbot/forge-muster/SKILL.md said 1 while the engine said 2) → the plan's API-number grep must cover openmausbot/, or the bot refuses every status after a bump.
- A rename script run after the new engine started finds files in both the old and new folder (a fresh .lock) → it must say what it leaves instead of removing the old folder silently.

## glossary-last-sweep (PR #328, 2026-12-05)

- A review diff written into the worktree (`.review.diff`) holds the retired words it removes → `bash hooks/glossary.test.sh` fails on it for every reviewer; write the diff outside the tree (the scratchpad) or delete it before a reviewer runs the guard.

## paused-needs-branch (PR #330, 2026-12-05)

- A test fixture that adds only a body to an issue meant to read as paused → it does not count, because the paused test needs the label or a `Paused:` title as well; give fixtures every field the predicate reads.
- A skill that restates a predicate from code in its own words (here `pausedBranch`) → it drops a clause (the branch-name check) and the two disagree; when a plan copies a predicate into a skill, copy every clause or point at the code.

## agent-docs (PR #337, 2026-12-05)

- A sharper end condition in a role prompt that names a way out (a section for parts left out) → it contradicts the brief the engine puts above it ("cut none"), and nothing in the engine reads that section; check each new prompt sentence against every brief the engine sends that role (`planner_brief`, the release brief of the debugger).
- A demand in a role prompt that the engine does not check (a script that must fail) → a role that cannot meet it inside its sandbox fakes it or blocks; say in the same sentence what to do when it cannot be met.

## home-core (PR #342, 2026-12-06)

- An import guard whose lookbehind skips names after "." also skips a spread call (`...name(`) → a removed import passed every test and would have thrown at render; check spread uses by hand until #343 is fixed.
- A text-match test ("main.js calls this.core.refreshHome(") passed while the call gave a value where the loader wanted a function → Home would crash on every refresh; a step that hands main.js a call shape needs a reviewer who reads the callee, since no test runs main.js.

## web-home (PR #347, 2026-12-06)

- In Code Mode the Agent tool returns at once with async_launched, so a script that awaits it does not wait for the coder → a build's coder and reviewer ran side by side; wait on a report file that the subagent writes last, with a shell loop (a file-exists poll in the script counts as script time and ran into the 600 s limit).
- The plan's home/AGENTS.md text names three lock controls, but server.js also checks the Host on the local port (against DNS rebinding) → a later agent that trusts the list could remove that check; the next change to home/AGENTS.md should name it.
- A POST that sends only an id and works out the action again at tap time can act on another state than the button showed (#349) → send the action kind too, and refuse when it changed.

## web-home-look (PR #352, 2026-12-06)

- A `<select>` with `appearance:none` and a drawn arrow → some browsers keep their own arrow too, and headless Chrome does not show it. A menu that must look the same everywhere is radios in a `<details>`, with the picked name shown through `:has()`.
- A page shown in a frame behind a window still runs its GET → it used up the one-time `said` line that the person never saw. A read that no person sees must say so (`auto=1`) and clear nothing.
- The terminal browser needs a terminal that draws pictures → it cannot open in a Herdr app pane ("Unsupported terminal"). Screenshots for a look check came from headless Chrome with `--force-dark-mode`; its smallest window is 500px wide.

## worktree-from-the-start (PR #355, 2026-12-06)

- A skill step that moves a draft between the main checkout and a worktree with a plain `mv` → it can overwrite a newer copy at the destination; use `mv -n` and check the source is gone (macOS `mv -n` exits 0 on a collision).

## muster: srt-tmpdir (2026-12-06)

- srt sets the walled command's TMPDIR to $CLAUDE_CODE_TMPDIR, else /tmp/claude, and nothing creates /tmp/claude (Claude Code now uses /tmp/claude-<uid>) → every verify command that makes a temp file fails inside the wall with "mkdtemp ... No such file or directory" while it passes outside; muster/sandbox.py env() and the pi and omp role_env name CLAUDE_CODE_TMPDIR.
- Inside the srt wall on macOS a bare `mktemp -d` (or `-t x`) ignores TMPDIR and writes to /var/folders/.../T, which the wall does not allow → a verify command must write temp files with `mktemp -d "$TMPDIR/x.XXXXXX"`, Python tempfile or Node mkdtemp.

## muster: srt-start-folder (2026-12-06)

- srt denies writes to `.git/hooks` (and its other built-in paths) under the folder srt itself starts in, not under the walled command's folder, and muster started srt in its own folder: the home folder under cron → a verify command that makes a git repository in its temp folder (`~/.muster/data/runs/<card>/cache/tmp`) failed in every flush with "cannot copy ... .git/hooks/...: Operation not permitted" (pytest prints that on stdout, so the card said only "srt: exit 1"), and passed by hand from any folder that is not above the run folder; `muster/sandbox.py` run() now starts srt in the worktree, as the pane does. To reproduce a flush failure by hand, `cd ~` first.

## one-run-state (PR #390, 2026-12-07)

- A plan had new flush code read the whole board with `status.cards()` → in the tests that drive real flushes (not standalone, a fake `core.kanban`, no Hermes database) that read raises, and the first fix put those eight test modules on a skip list, which turned the new check off exactly where it mattered. Before a plan adds a board read to the flush, name how the flush tests' fake board answers it.
- A time limit on a state was measured from the run's own files → a release that moves several changes at once writes only the repo's release record, so an older change read as stuck while its deploy was fine. When a limit is "unchanged for N minutes", list every record a healthy step in that state writes, and count them all.
- A "nobody acts" limit was put on a state by its name alone → a role run that ends in a report, and a run with no pull request to review, were told as stuck. A limit belongs to "who must act next", so first prove that somebody has something to do.
- The plan's check "no existing test ends in an illegal mix" ran only where a test calls `runs.flush` → it covered about 24 real runs and passed with nothing to say; looking after every `pipeline.advance` gave 1,264 looks and the first real evidence. Before trusting a zero, count what was looked at.
- The plan's code table left out four moves and two limits that the design's table had → the reviewer who compared the two tables found them, the reviewers of single tasks could not. When a plan transcribes an approved table, add a test or a review step that compares the two.
- Tests proved each state and no move → 24 of 37 moves had no test, three approved moves were ones the code never makes, and four reviews that read the code missed it. A table of states and moves ships, in the same pull request, with a walk that drives real code through every move and a test that fails when a move has no walk.
- Walks called the last function of a pass (cleanup.retire) instead of the pass → seven walks stayed green with the pass's rules broken. A walk enters where the engine enters (the flush, the tap, the CLI verb), and its review mutates the engine to see the walk fail.
- A known difference marked xfail counted as covered, and xfail swallowed a broken setup → the coverage test was green for moves nobody made. Keep covered and known-different in separate lists, each difference with an issue, and narrow xfail to the one assertion.
- A table change added a new mix for a state and a walk into it, and no walk out of it → the next normal step (the human answers) was an illegal move by the table. After any table change, walk every move out of the new mix too.

## engine-ruff-in-ci (PR #399, 2026-12-07)

- A verify command with `-n auto` assumes pytest-xdist in the interpreter `scripts/test-engine.sh` picks; that is Hermes's venv first, which has no xdist → the run fails with "unrecognized arguments: -n". Write plan verifies without `-n auto`, or set `HERMES_PYTHON=engine/.venv/bin/python`. (Since PR #675 the script adds `-n auto` itself, only when xdist imports and no test file is named.)
- A step a plan marks "after the merge (not a task)" lives only in the plan, and review-branch removes the plan before the merge → open its GitHub issue at plan time, not at review (#400).

## run-state-five (PR #407, 2026-12-08)

- A fix written against a state table can itself make a move the table does not list (enrolling a stopped run made finished-skipped -> merged) → run the state check (conftest) on every probe, not only on the walk, and re-review each fix round.
- A refusal the table asks for (recommend while revising) can remove the only way out of a state → for every move you block, name the move that still leaves the state, or the run is stuck.
- "Nudged" is not "the nudge arrived": a flag saved before a delivery that can fail makes the next step act on a message the agent never got → save the flag after the delivery is confirmed.
- Reviewers who revert each fix in a scratch copy found branches no test pinned (an unread merge, a failed card post) → ask for a mutation table in every test review.

## release-dont-release (PR #417, 2026-12-08)

- A plan's verify that names only some engine test files → a golden card in tests/test_cards.py changed with the request text and only the full suite caught it; a change to request text or choices names tests/test_cards.py (regenerate with MUSTER_REGOLD=1).
- A new choice on a request that muster keeps open → requests made by the old code stay open without it; make the pass re-make a request whose choices are out of date.

## home-merged-run-in-progress (2026-12-08)

- A Sandboxed run opens its pull request as the run's bot account, not as the human → Home's merged lists, filtered to `--author @me`, never see it merge, and the run stayed under In progress. Dropping the author filter is wrong (a stranger's PR with the same branch name marks a worktree done, and the 100-row list sorts by creation): Home asks GitHub about each run's own PR by URL instead (`runMerged` in `herdr/mods/forge/load.js`). The engine side is #413.
- A run's branch name is `muster/<issue>`, so the same name repeats across repositories and after a run ends → match a run to a repository by clone or nwo, and use only the newest run on a branch, before you give its PR to a worktree (`prsWithRuns` in `herdr/mods/forge/load.js`).
- A PR's link changes when its repository is renamed, and Home keys on the link in three places (`homeGroups`, the @me search, `tracks()`) → a fix in one place shows the PR twice in another; two tries failed in review. See #418.

## web-home-busy-redirect (PR #420, 2026-12-08)

- A web Home redirect back to `/start` → GET /start draws the form with the repo's default way, mode and agent, so a second tap starts with choices the person did not pick; send back every value the form sent. Until #423 was fixed, a refused tap went to `/?repo=` instead; now it goes back to its filled form.

## one-answer-who-must-act (PR #440, 2026-12-08)

- A test of an open question on a covered pipeline run builds the run unlaunched → the table reads it as launching and hides the question; launch it and save the request id in the pipeline state, as a real run does.
- A task Verify that names `tests/acceptance/` cannot pass on a machine whose Hermes venv lacks aiohttp, ruamel and dotenv → only CI (pinned Hermes, `uv sync`) runs it; say so in the plan's Verify rather than list it as a local check.
- A test that reads state other tests filled (a module-level set, "runs last") → passes serially and fails under CI's `pytest -n auto`, where each worker has its own; check a plan's order-dependent test with `-n auto` before it lands.
- A plan that moves who-acts onto the state table must also carry the open requests the table does not read (permission, a role question, a send-back retry) and the design still under review → else the actor and words say someone else works while a request waits; route both through one function that status and the words share.
- A status read that may call GitHub needs a total time budget under its slowest reader's timeout (Home: 20 s) → a per-call cap times a count can pass it.

## home-answer-line-loses-row (PR #446, 2026-12-08)

- A Home row's key is its worktree path while the worktree is there and its run card after → cleanup removing a merged run's worktree changes the key under an open Answer block; state that must stay with a run follows the card (`askKey`), never the row key.
- Keying every run row by its card to make the key stable → two clones that hold the run's branch get one key, and web Home's POST /next acts on the first; a row key must stay one per drawn row.

## publish-codex-list-hangs (2026-12-08)

- `codex plugin list` with no `-m` also reads its remote marketplaces over the network → it took minutes and `scripts/publish.sh` looked hung after the Claude Code update; name the marketplace (`-m forge`, 50 ms) in any script that only asks about forge.

## full-access-engine-record (PR #454, 2026-12-09)

- A plan names `cli.main([...argv])` for a CLI test → `cli.main` takes a parsed Namespace and a context; a CLI test calls `cli.standalone([...])`.
- A plan's Verify names a test file from memory (`tests/test_adhoc.py`) → it does not exist and the verify cannot pass; check each Verify path with `ls` when writing the plan.
- An extension hands a detached child its payload through a stdin pipe → omp exits right after its last event, before the pipe is written, and the child reads nothing; pass the payload as an argument, and prove a hook with a real `-p` run, not only unit tests.
- A hook script stamps the event time itself in a background child → two events sent close together can be stamped out of order; stamp the time where the event happens and keep a given one.
- A rule "make no new request while any request at this head exists" fixes a churn loop → it also blocks the honest case (a stale request after draft and back); hold back only on live statuses, and end a request in a way that refreshes the reading it was made from.
- A per-task fix of a finding is reviewed only by that task's reviewer → three of the branch review's p2s were regressions from such fixes; a fix that changes a rule of the merge path wants the channel-safety lens before the branch review.
- A test checks a module-level set that other tests fill → it passes in the serial `scripts/test-engine.sh` and fails in CI's `pytest -n auto`; run the suite once with `-n auto` before the push, or skip such a test under `PYTEST_XDIST_WORKER`.

## full-access-engine-record-2 (PR #461, 2026-12-09)

- A held Claude `PermissionRequest` hook whose stderr is still an open pipe → Claude 2.1.340 ignores the decision it prints (the dialog stays); `hooks/track.sh` starts with `exec 2>/dev/null`.
- Claude 2.1.340 sends no SIGTERM to a held hook when the dialog is answered in the terminal (an earlier note says 2.1.295 did) → a request must also end from the agent's own events: a PostToolUse of the same tool and input, or a Stop, of that session (`bridge.settle`).
- A coder brief that says "prove with real sessions" without saying how → the coder calls it out of scope; give the scratch repo, the muster wrapper on this branch's engine with its own `MUSTER_HOME`, and the hc commands.
- `muster track` makes no run in a repository with no `origin` remote, and `hooks/track.sh` then leaves a 10 minute `forge-no-track-*` marker in `$TMPDIR` → a scratch repo for a live proof needs an `origin` URL, and a retry needs the marker deleted.
- A chat channel's own approval timeout is a second deadline beside `bridge.poll`'s → a rule that a kind never expires must also hold in `bridge.deliver`, where a timeout answer arrives.
- Text typed into a terminal from Home → strip control characters, not only newlines: ESC can end a bracketed paste and Ctrl-C interrupts the agent.

## full-access-answer-reply-stale (2026-12-09)

- An approval denied in Claude's terminal fires no hook at all (no PostToolUse, PostToolUseFailure or PermissionDenied; hooks reference), and the running call is not in the transcript yet → the only evidence is a later tool that started after the dialog opened: event time less `duration_ms` (which leaves out the dialog) after the request's `created_at` (`bridge.started_at`).
- Claude runs a hook command through bash, which execs it → in `hooks/track.sh`, `$PPID` is the claude process (seen live, 2.1.340); pi's `send` goes through `bash -c`, so `pi/extensions/track.ts` sends its own `process.pid`.
- `hooks/hooks.json` is shared with Codex, and Codex 0.175 knows no `PostToolUseFailure` (not in its binary) → check a Claude-only event against Codex before adding it to that file (PR #466 dropped it).

## one-stored-run-state (PR #482, 2026-12-10)
- A plan that makes one function the only writer of a key (`runs.patch` refuses `state`) must first grep for every current writer of that key name → `relaunch` and `ensure_sessions` already saved a different `state` (a launch outcome string), and the builder had to drop it mid-task.
- A move spec that says what a once effect does when it is cut off must also say what it does when it raises → the plan left it open, and the builder chose at most once (`lost`), not a retry.
- A plan that turns "the step's writes" into effects must check where each write really runs → `file_unfixed` was planned inside conclude but runs in `fix()` at the round limit, and the planned effect list named six effects no move of the task used.
- A plan step that says "check each pair against MOVES and DIFFERS; stop and ask on a miss" must be run while planning, not left to the build → Task 4 found three moves the code makes in neither table, and the build waited on the human mid-way.
- A crash walk made from the move table finds what hand-picked kill points miss → it found a launch that stored `working` before `launched` was saved and a merge left outside its move; write that walk first, before converting steps to moves.
- A design that says "the stored state is written and compared" needs a plan task for the compare in production code, not only in tests → no task had it, and the branch review found it missing.
- A new id shape for requests must be checked against every validator of request ids before it is chosen → `<card>-m<n>` failed the 16-hex checks of inbox, Slack and Telegram; a hash of it in the old shape changed one place.

## parallel-approvals (2026-12-10)

- A denied Claude approval (Esc or "No") interrupts the whole turn: no hook fires, its parallel calls are dropped, no later tool starts and no Stop comes (seen live, 2.1.341) → a tool that ends or starts while a request is open is always a parallel one, never evidence of a denial; end a request only on the PostToolUse of its own tool and input, and on the next UserPromptSubmit (#457, #467). This corrects the "later tool" bullet above.
- Another PreToolUse hook that rewrites a command (rtk turned `ls` into `rtk ls`) → PreToolUse carries the input before the rewrite, while PermissionRequest and PostToolUse carry it after (seen live, 2.1.341); so tie a PostToolUse to its PermissionRequest by tool and input, and never a PreToolUse's `tool_use_id` by input.
- Home's Deny goes back as a hook decision, and Claude then goes on with the turn (unlike a denial in the terminal) → a held ask must end when its request ends, not only on its own tool's event (review of PR #475).
- A Claude-only hook event → put it in `hooks/claude-hooks.json`, which `.claude-plugin/plugin.json`'s `hooks` field names; Claude loads it beside `hooks/hooks.json` (seen live, 2.1.341), and Codex's manifest names no hooks file, so Codex never reads it.
- A request that goes stale is not a closed dialog ("Expired in the chat", a muster error) → only a delivered answer or the pane's own evidence means the dialog is gone (#476).
- The three sources of "the dialog ended" for a Full access approval (seen live, 2.1.341, through hooks/track.sh): SIGTERM to the held hook within 0.1 s (a denial in the terminal, Esc or No: exact), the held hook's own exit (an answer from Home: exact), and the dialog's own PostToolUse (an allow in the terminal: the one inferred case, which keeps the row until the tool ends). An allow sends the hook nothing; when Claude dies, track.sh's parent watch ends muster within 2 s. Do not change these rules again unless a fault is seen twice in real use (comment above `bridge.settle`).
- A SIGTERM to the held hook from track.sh's parent watch (Claude crashed) looks like a denial → check the agent's pid before marking the session stopped, or gone() never finds the dead agent; and never stamp a newer `at` on a session from a side path, or `hooked` drops the agent's next real event (review of PR #475).
- Claude Code's PermissionRequest hook payload has no `tool_use_id` (PreToolUse and PostToolUse have one; seen live, 2.1.346) → an allow in the terminal can only be inferred from a PostToolUse, so the limits below stay until the host gives that field. Live proof for #506 on 2026-12-11 (2.1.346, scratch linked worktree, forge's real `hooks/track.sh`, own `MUSTER_HOME`): the wrong reading is "asking" for some seconds, until the turn ends (Stop or the next prompt); Reply is still refused while a request is open (`track.reply_to`). Fixed only when the host gives an exact signal; the rule above `bridge.settle` stays.

  | was | produced live | what was seen | how long the wrong reading lasts |
  |---|---|---|---|
  | #476 | 0 of 2: could not be made | standalone muster has no chat timeout, and the 24 h deadline counts in the held hook's own clock (no saved time to set back) | — |
  | #477 | 2 of 2 (4 of 4) | an allow 0.07 s after the request: the #464 guard (`AFTER`) skips its PostToolUse, the request ends at Stop ("Ended: the builder moved on"); an allow after 2.5 s ends "Answered in the pane" | the rest of the turn (7 s) |
  | #478 | 2 of 2 | the plan dialog is the only one with an edit (`ctrl+g`; `tab` on Bash or Write only adds a note): an edited plan's PostToolUse has the edited plan. An unedited plan approval was the same 3 of 3: its PostToolUse input was `{}` | the rest of the turn |
  | #479 parallel | 0 of 2: could not be made | Claude ran the parallel reads before it showed the dialog, so none ended between the ask and its request | — |
  | #479 subagent | 2 of 2 | a subagent's dialog denied with No (its hook already returned: no SIGTERM, no event) | until the next prompt (about 6 s) |
  | #487 | 2 of 2, with the saved times set back 2 days | an Esc read "idle for 2 days" | until the next event; fixed: `track.closed` saves its own time as `closed`, and `track.answer` counts the age from it |

## one-run-id (PR #481, 2026-12-10)

- A run keeps the pull request url it saw when it opened → after a repository rename every url compare (worktree match, merged dedup, release word) splits one pull request into two rows; match by number inside a repo, else by card or node id.
- `ps -o lstart=` prints in the caller's locale and time zone → a stored start time compared as text needs LC_ALL=C and TZ pinned on both the write and the read.
- Review triage filed the rest of this PR's own fault as new issues → the PR closed 4 and opened 4, and was sent back; a repeat of the same fault in the same files is fixed on the branch.
- A fallback match by PR number defaulted the row's repository to the run's own → it matched any repository's PR with that number; a number match needs the row's repository known independently.

## one-stored-run-state PR 3 (PR #491, 2026-12-10)

- A new row of MOVES makes old test lists stale in files no task names (MOVES_ARTIFICIAL, a release test's "illegal" parameter, a read counter) → three tests failed only in the whole suite; run the whole engine suite after every task that adds a row, not only the task's Verify files.
- The plan moved "chosen merge, waiting for checks" from deciding-merge to merging in STATES, but the code makes deciding-merge > merging only when the merge request exists → fix the read (build_fact) to match where the code moves, and check a table change against the step's real call order before you plan it.
- Comparing stored and read state in conftest found a real step with no move (adhoc.stalled opening a wait card) and a sweep that changed records under a stored state (inbox.stale on a closed pull request) → the compare is worth its cost; plan a human decision for each record change outside a move.
- A human's rule put in one caller (inbox.stale) missed the other caller of the same check (gateway's obsolete) → put a rule in the shared function every caller routes through, and grep callers before you place it.
- A flush step that reads the stored state, then calls GitHub, then moves, races a tap that finishes in between → re-read the stored state under the run's lock after any slow outside call and act only when it is unchanged.

## a-failure-that-repeats-tells-the-human (PR #498, 2026-12-11)

- A strict xfail probe whose setup never reaches the failing call still "fails" as expected → the conclude probe of the fail-forever walk called publish.ready 0 times on main, and its docstring said 10. A probe's fixture should assert it reached the call (as ticking and accepting do) before the probe is trusted.
- A row matched by a substring of its text (clear's part) catches a neighbour ("move " is inside "remove ") → a move that worked cleared the worktree removal row. Match a row by the start of its text when its text starts with a fixed name.
- A rule that clears a row when its target is "not seen" clears it on every gap in the listing → clear on the fact itself (the worktree folder is gone from disk), stored with the count.

## home-shows-the-engine-answer (PR #497, 2026-12-11)

- A rule that drops a run from its worktree when the track has no pull request → a Sandboxed run's bot-made pull request is in no list Home reads (the merged search is `--author @me`), so the merged run lost its worktree and showed twice; test a track rule with an empty PR list, not only with the PR present.
- A plan's "delete the lookup" without walking what the lookup also fed → runMerged also fed the merged rows that hid old-builder runs (#501) and the Done row of a late hand merge (#500); list each consumer of a deleted source in the plan.

## engine-sees-hand-merge-ended (PR #508, 2026-12-11)

- A plan step conditional on a move that `tests/test_state_walk.py` lists in `NOT_WALKED` (here `deciding-merge > stopped`, #386) is moot → check `NOT_WALKED` while planning and drop the step, instead of leaving the coder to find it.

## home-shows-engine-problems (PR #507, 2026-12-11)

- A contract fixture under engine/tests/contract/status/ is checked against what the engine really prints (test_contract.py, from test_status.py's worlds) → a value added by hand to a fixture fails the engine suite; make the world print it.

## engine-watches-github (PR #513, 2026-12-11)

- Removing a "this never changes" early return (a merged pull request) turns a one-time read into polling until archive → bound the new read by the fact that makes it useful (the worktree still exists), not by the archive.
- A test row that pins today's pick (open, else newest) can encode a bug (a closed pull request hiding a merge) → check a pinned order against a decision before keeping it.

## blocked-coder-gets-a-request (PR #516, 2026-12-11)

- Delivery evidence keyed on the sha of the text, with no time bound, is safe for text muster writes (it carries a head or a version) but not for a human's bare words → bound it by the request's creation time whenever the typed text is the human's own.
- An option label a human might type ("Stop") is read as a tap by `gateway.shape` → give a destructive option a label nobody types as an answer ("Stop the run").
- An "orchestrator first" hand-off needs a step that reads the orchestrator's answer; after a pipeline's step `finished` nothing does, and a held request is hidden from every channel → check who reads an answer before holding a request for an agent.

## approval-dialog-limits (PR #523, 2026-12-11)

- A second time saved beside an old one on the same record (`closed` beside `at` in a session file) → every reader of the old time still reads the old one: the age was fixed first, and the review found `newest` and then `status`'s `updated_at` still on `at`; add one helper (`track.seen`) and grep every reader of the old field in the same change.
- A live proof in a scratch `MUSTER_HOME` with more than one session of the same run → an old session's newer time can hide the fault (or prove a false fix); delete the old session files of killed scratch sessions before each try.

## one-run-record-no-cards (PR #541, 2026-12-12)

- A plan that names a test table by line number, read before any task ran → after the first task no number holds and the coder picks by name; write the test name first and leave the numbers out.
- A deletion plan that lists the places to change in one file → the branches in sibling files that the deletion makes unreachable (`conflicts.unrest`, `recover` of an old record, `launcher.other_prompt_since`) stay behind; end each deletion task with a search for arms that test the deleted fact.
- Two tables marked tests DELETE that also proved kept behaviour (a cut preview, a settle that breaks) → for each deleted test, name the kept line it runs, or port it.
- A task that deletes a fallback and verifies with the test files it names → three other files fed the same fallback and failed only in the full suite; give a deletion task the full suite as its Verify.
- A new record file beside an existing one of the same kind (`start-needed.json` beside `needed.json`) → every function that looks for the first by its name (`issue_card`, `started_run`) must look for the second too; search the constant of the old record and answer for each reader.

## web-home-track-page (PR #542, 2026-12-12)

- A new POST that starts an agent was modelled on one that trusts the last read (`/next`) → a run that took the worktree since then got a second agent; read the engine (`reload`) first in each tap that starts an agent, and test with a run that appears between the page and the tap.
- Two buttons that start an agent in one worktree, each with its own "started" key → both start; give every start in a worktree one key.
- A page part read through `cachedGh` outside `refreshHome` → Refresh clears `force` before that part is read, so it stays old; a new lazy read needs its own forced read in `/refresh`.
- A row copied to a new page brings the phone rule that hides its small text → look at the page at phone width; no test sees it.
- `gh` can print `hint:` lines on stderr → a body read with stderr merged and then written back puts them in the pull request; read with `2>/dev/null`.

## one-run-record-no-cards-2 (PR #547, 2026-12-12)

- A plan that replaces a check (`states.name`) by one that skips some rows (`states.placed` skips end states) → the tests that called the old one lose that cover in silence; for each replaced call in a test, name what the old one refused and assert that.
- `is_file()` and then `stat()` of a file that another process archives → a test that fails one time in 20; stat once and suppress `FileNotFoundError`.
- A new step put before the step that finishes a cut-off move (`states.carry` before `states.settle`) → the pending move of a run archived by hand was dropped and its effects never ran; a new flush step that moves a run goes after `settle`, with a flush test that has `next` set.
- A plan that gives an end of a run the effect `close_sessions` alone → the orchestrator's pane stayed open, because it is no step's session; copy the whole end of a sibling path (`leave`, `halt`), not only its effects.
- A read that moves to another record (the card's `archived` to the stored state) → texts in other files (`cleanup.py`, `lands.py`) went on telling the person to do the old thing, which then did nothing; with the read, search each text that tells a person how to cause it.
- A view worked out from two stored facts (the state name and the block) gives a wrong answer while only one of them is written (`stopped` with no block stood "ended") → decide from the fact that a move always writes, and let the other one only add to it.
- A pane id kept after its agent ended can belong to another agent of the same kind → compare the agent's name and folder (`launcher.is_ours`) before a close, not its kind alone.
- A check on the stored name alone (`name == "gone"`) misses a run archived with no stored state → ask `states.standing` at each place that refuses a tap.

## web-home-track-page-faults (PR #546, 2026-12-12)

- A web Home tap checked against the repository its form names (`repo`) → Home draws rows of every repository, so the check reads the wrong one; after the row is found, use the row's own `root`.
- An agent list that could not be read passed on as an empty list → "no agents" frees a button while its agent still works; a failed read is null, and the last list stays.

## one-run-record-no-cards-3 (PR #549, 2026-12-12)

- A plan that moves a fact from a card to a record and names only the main place that ended the card (`end_reviews` on a move) → a recommendation for a newer commit left the old review listed; list every caller of the function that archives the card, and end the record in each.
- A request id made from a signature (`move_rid` way) finds an ANSWERED request again when the same state comes back, and its old answer then silences the new question → skip every ended request (stale and done) when the next id is made, and test: answer, clean, same state again.
- A signature made from `git status` and HEAD holds no file content and no index flag → what decides the choices of a question (here: can the work be preserved) goes into its signature too.
- A one-time carry that is tried again after a busy record → its second try overwrote what the first one had carried and what had ended since; write a key only when the record does not have it, and let an ended fact stay as `null`, not as a missing key.
- A button that ends a run and promises a later act (remove the workspace) → an open request of that run blocked the act for good while the button's own request said done; for each such promise, list every check that can refuse the later act, and test the button with one of each open.
- A change of what the coordinator skill tells an agent to read → the old steps in other paragraphs ("read the card", "a completed review card") went on saying the opposite; after such a change, search the whole skill for each card name.

## one-run-record-no-cards-4 (PR #551, 2026-12-12)

- A one-time carry that leaves a field of the new record empty (`key=""`) → the code that compares that field took the carried wait for another one and told the person twice; for each field of a carried record, list who compares it, and test the carry followed by that caller.
- A carry that takes every failed read for "the card is lost" and then deletes its source → one busy board loses the fact for good; only "no such task" is a lost card, any other error keeps the source for the next flush.
- A carry placed after the step that finishes cut-off moves → the move found nothing to close and the carry opened it again; carry first what a saved move can act on.
- A new record that ends with its run → the plan named one move to `gone` (`cleanup.retired`) and two others (`states.carry`, `states.outside`) left it open; search for each `"gone"` in a move.
- A table that turns `not <marker>.exists()` into `decisions.wait(CARD) is None` → in a test whose run has another id the new assert is always true; check the id of each changed assert.

## cleanup-no-warning-for-a-live-run (PR #557, 2026-12-12)

- A warning in `cleanup.coding` is also what stops the removal (`step` removes a worktree with no warning and no gate) and what holds the answer Keep it → a first fix that took the warning away lost both; leave the warning as it is and decide in `step` whether to ask.
- A request ended only after a check → the check stops early at a busy pane, so a run that worked again kept its old request, and a tap archived it; end it before the check, and look at the run again when the answer is acted on.

## one-run-record-no-cards-5 (PR #553, 2026-12-13)

- A plan that deletes a surface and searches only for its name (`hermes`, `telegram`) → the promises it kept stayed in the text ("messages you", "wakes the coordinator", "pings the human"); search also for what the surface did, in skills, manuals, Home and comments.
- A plan that deletes a module and lists the names to move → helpers in other modules whose only caller was that module stayed as dead code (`progress.due`, `decisions.reconcile`); after such a delete, list each function that only tests still call.

## one-run-record-no-cards-6 (PR #564, 2026-12-13)

- A fake board that raised on a read hid an engine fault: the effect `end_reviews` failed in the release tests, so the move to `merged` stayed cut off and the state check skipped the run; with the card read gone, 9 tests failed on an older gap (a run enrolled after its deploy ended stayed `merged`) → a plan that deletes a card command says which fakes raise on it, and expects the state check to look at more runs after the deletion.
- A plan that wrote the new sentence of a manual from memory ("`root-cause.md` is in the worktree, the row says it is recorded") → both halves were false, and a deleted card had been the only text that named the file; for each fact a deleted text told, read where the code keeps it and what the row prints before you write the new sentence.
- A task that greps the manual for the words "card" and "notice" → four promises of a deleted notice stayed, because they say "tells you" and "you are told"; list the verbs of a deleted message (tell, say, show, ask) beside its nouns.

## one-run-record-no-cards-7 (PR #567, 2026-12-13)

- A plan written through a tool that eats backslashes lost the one in two patterns (`t_w+` for `t_\w+`, `/s*` for `/\s*`) → the second would have made a guard that can never fail; read each regular expression of a finished plan back from the file, and see each new guard fail once.
- A new glossary pattern for a word that stays in one compound ("card file") → it hit the plan's own new sentences; run the pattern over the plan's replacement texts before the plan is approved.
- A task that replaces a word in a comment ("reads the board") → the new comment said something the code does not do ("reads GitHub"); read the function that the comment names, and delete a comment whose reason is gone.
- A one-time read of old records is cheap to prove on real ones: copy each `run.json`, `cards/` and `intake/*/*.json` to a scratch `MUSTER_HOME` with outside commands refused, and compare each run before and after (111 runs here); copy by name, because `runs/` holds gigabytes of work files.
- A read that replaces a key lookup (one answer) by a search over files sorted by path → the first folder name won, not the record that matters; when two records can match, say in the plan which one wins, and test it with the other one first in the sort.

## home-engine-actions (PR #570, 2026-12-13)

- A plan that moves "does this ask first?" behind a call makes each tap take the busy mark, also a tap that runs nothing → the one mark (`ask.busy`) was taken from another request that still ran, and its button could send twice; when a step becomes a call, list each piece of one-value view state that it now touches, and test two requests at once.
- A rule "read the engine first" with tests whose fake read always fails → the tests hold that a yes runs on old data (#571); for each read before an action, the plan says what happens when the read fails, and its fake has a read that works and one that fails.

## home-engine-actions-2 (PR #574, 2026-12-13)

- A task says "run the test: it fails", and the coder filters the output with a grep that matches nothing → three of four coders never saw the failure and went on; the dispatcher puts the old code file back for one run (`git show <commit>:<file>`), sees the new tests fail, and restores it before the review starts.
- A change that must keep behavior, with the old code still in git → run the old and the new file side by side on made-up rows and compare the calls of each tap, not only the labels; limit the rows to shapes that `homeGroups` can make, or impossible mixes hide the result in noise.

## home-engine-actions-3 (PR #577, 2026-12-13)

- A tap's own `cx` in a Herdr mod ends when the handler returns (`gpui-kit.d.ts`, `Context`) → a plan's `async go(cx) { await …; cx.notify(); }` passed every test, because the fake `cx` never ends, and in Herdr the refusal it must draw is lost. Put all that follows an await in `cx.spawn(async (cx) => …)`, and tap through `tap()` of `herdr/mods/forge/fake-herdr.js`, whose `cx` ends with the handler.
- A check that reads the engine or git in front of an action on a tap → the screen stands still for seconds, the person taps again, and both taps pass every check. A plan that adds a read in front of a start also names what holds the second tap.

## remove-worktree-haiku (PR #576, 2026-12-13)

- A plan edits flags in a program's `run` by the agent's key alone → the `run` can be a wrapper (`ollama launch claude --model x`, `python3 -m wrapper`) whose flags mean something else; check that the first word is the program itself before you add or remove a flag.

## show-pane-graphics-race (PR #580, 2026-12-13)

- A show pane dies about 0.1 s after it opens ("Unsupported terminal", exit 1) while the tool says "Opened" → a new Herdr terminal answers the kitty graphics question with "no" until a window is attached (measured: "no" at 2 and 55 ms, "OK" at 155 ms; never with no viewer), and terminal-browser asks once at its start. `PIXEL_SKIP_GRAPHICS_CHECK=1` skips the question. This is likely also the phone case under show-pane-remote. A started pane is proven by `hc get <terminal>`, not by the reply of `pane.split`.

## home-tap-opens-track (PR #584, 2026-12-13)

- A Herdr tab is found again only by its name (`panes()` gives no mod props) → a name made from the repository and branch selected another track's tab; put the machine and worktree path in the name.
- A tap that changes its target can remove the only way to the old target → the row tap was the one way to the space of a track with an idle agent; look at every kind of row, not only the one in the request.

## home-action-follow-ups (PR #583, 2026-12-13)

- A plan replaced a mark that ends with the work by a mark with a fixed time from the tap → work that takes longer than that time lost its guard, and its late end deleted the mark of the next tap; add up the time limits of every await behind the mark, and let the fixed time start when the work ends.
- A question to the human named a label of the screen ("the same as NEXT") → the human did not know what it meant, and the label itself was the fault; say what a button does before you name it, and read such an answer as a finding about the screen.

## facts-in-fields (PR #586, 2026-12-13)

- A one-time step over saved files caught a file that does not parse (`ValueError`, `TypeError`, `AttributeError`) but not one that parses and lacks a key its own writer needs (`KeyError` in `decisions.save`) → that one file would have stopped the step for every record after it, at every flush. In a loop over saved records, list what the write raises too, and put a record that parses but has no keys in the test.
- The state walk with other words did not see `pipeline.stop` read a header again: no walk leaves behind the request that a crash made → a walk proves only the readers it reaches. Put each kind of reader back once, and where no walk fails, check the source in a test (`tests/test_facts_owned.py`).
- The one-time step read requests, `checks.json` and the steps record, but not a move that was cut off: `run.json` `state.next.args` holds the fields of requests not yet made or ended, and `states.finish` runs them as they were saved → when a request gets a new field, grep the writers of `args["request"]` and `args["end"]` too.
- The fix for that failed on 51 of this machine's real runs (`run.json` `state` was a string there, an old launch outcome), and every test passed; only the log of the proof on copied real records showed it → run the proof again after each change to a one-time step, read its log as well as its output, and read a run's state through `states.stored`.

## facts-in-fields-2 (PR #587, 2026-12-13)

- The one-time step called a note with no mark and no `note_by` in a saved patch the human's → a patch holds only the keys that changed, so newer code leaves `note_by` out when the author is the same. When a one-time step reads a patch, read the record it patches too: a key that is missing there can mean "unchanged", not "old".
- The step wrote the steps record and then the move that patches it, and the move's reading looks at the steps record → a crash between the two writes would have changed what the next run reads. Write the record that is read last, and test the step with each write failing once.
- A comment said "whole or not at all, as save_json writes", but the code had no fsync → a power cut could have left an empty `findings.jsonl` beside a written marker. Call the shared writer; do not copy its idea.

## facts-in-fields-3 (PR #588, 2026-12-13)

- The new tests held the first reader of each code, and a check broken on purpose at a second reader (`adhoc.revised`, the merge's read after `UNKNOWN`) left every test green → when a function returns a code, list the places that take it, break each one once, and add a test where nothing fails.

## full-access-release (PR #589, 2026-12-14)

- A plan said that a run "can ask once" for a release that is already out, and its tests had one run → with three runs there were three requests, because GitHub lists no commits for a branch that holds them already and the roll-up reads that list. Test a "one request" rule with three runs.
- A change that takes the place of an older one was removed from the deploy's card list → the list could be empty, which no code before it met, and a late change read the default "deploying" without end. When a list can now become empty, read each place that takes its first entry.
- A general fix ("the branch holds it, so it is released") broke two tests that keep the opposite on purpose → read the tests and the manual of a shared function before a rule is added to it.
- `gh pr view` can print a hint on stderr, and a shell tool that merges stderr into stdout put that hint into the pull request body → read the body with `2>/dev/null` before it is written back.

## codex-hooks-modules (PR #608, 2026-12-14)

- a key that only Claude Code reads (`modules`) was put in `hooks/hooks.json`, the file Codex reads too → Codex refused the whole file (it knows only `description` and `hooks`), so no forge hook ran in Codex from 2026-11-21, and nothing failed: `codex exec` printed one warning line and the ACP adapter showed nothing. A file two harnesses parse holds only what both know, and a change to it is checked in each harness, not only in the one it was made for. `hooks/list` of `codex app-server` lists what Codex loaded, with no model call.
- the first text of this bullet said the warning showed "only" in `hooks/list`, from the one probe that had been run → two reviewers ran `codex exec` and saw it there too; a sentence with "only" or "never" in a record needs the probe that looked elsewhere.

## full-access-release-faults (PR #594, 2026-12-14)

- A guard that asks "is there another run" through `track.records()` does not see a run whose retirement is finished → name in the plan whether an archived run counts, and test the guard with the other run archived first (issue #595).
- A guard that stops a read to prevent a double take-in can make a thing nobody's → when two runs share one branch, give each pull request to one run by a rule with no gap (here: time), and test the moment before, at and after the change of run.
- The plan turned the design's "walk with a younger run" into unit tests, and only the branch review saw it → compare the plan's tests with the design's check list, line by line, before the build.

## acp-relay (PR #600, 2026-12-14)
- a live gate's recipe assumed forge was installed and current in every agent on the build machine → omp had no plugin and pi's copy had no `track.ts`, so two kinds could not run until the worktree's extension was loaded for the probe; a plan with a live gate names how to check each agent's install first
- a scratch repository for a hook test had no `origin` → `muster track` makes no run without a GitHub-shaped remote and the hook looks dead; the recipe for a scratch repository adds `git remote add origin https://github.com/<owner>/<name>.git`
- a gate cell had three values (`pass`, `fail`, `n/a`) and `n/a` meant one thing → omp's "the agent asks, but nothing is held for Home" fitted none and stopped the build for a decision; a gate's values cover "the order does not exist for this kind"
- a helper said a result with log names and the logs were not there (it had deleted them in a reset) → the row had no proof; read the evidence folder before a helper's table is believed
- a task that adds a subcommand named `cli.py` and not `tests/test_cli.py` → the `WIRED` table there lists every subcommand and failed; a plan that adds a `SUBCOMMANDS` entry names that test file
- the plan said "`start` in a folder that has a live relay is refused" and named no lock → two starts at once both passed the check; a plan's "only one" rule names the lock that holds across the check and the act
- a client helper asked again after any failed request → a send or an answer the server had acted on could be done twice; a retry is written only for the failure that proves nothing was sent
- the plan's tests for the chat named `esc` for text fields and not for numbers → a count from an event (`q`) went raw into an id attribute; a rule "every value passes through `esc`" gets one test that feeds a hostile value to every field, numbers too
- the mockups showed diff and terminal pieces and the plan's tests asked only for a tool's title and status → those pieces were not built and their copied CSS was dead; a plan that copies a mockup lists which of its pieces ship
- the plan gave the server an `event: gone` and the page script no rule for it → the browser's EventSource asked again every 3 seconds after the agent ended; a plan that ends a stream on purpose says what the reader does with that end
- a live test for an agent was written inside a suite whose autouse fixture hides that agent's home (`CODEX_HOME`) → the test could not pass on any machine; a plan with a live test for an agent reads `tests/conftest.py` for what the suite hides from it
- a live test set a bad API key for every kind, also the kinds whose key the code does not remove → pi failed for the test's own reason; a test that plants a bad value plants it only where the code under test removes it
- the plan gave a request two answers (Allow, Deny) and kept one option id for each kind → a question from pi or omp, whose answers are all `allow_once`, sent its last answer on a tap that showed none of them; a plan for an agent's request reads what each adapter sends for a question, not only for a permission, and draws what the person picks.
- secret removal was written for each event of a stream → a token split over two chunks passed; the review's fix (redact the text so far for each chunk) cost seconds on a long reply and still showed parts → removal on a live stream needs text held back, which is a design with a cost, not a review fix (issue #607). The owner accepted the risk (2026-12-14): only the person past web Home's lock sees the chat, and the agent's own session file holds the same text. Do not add a buffer to `muster relay watch` without a new decision.
- a socket folder was put under `tempfile.gettempdir()` → a shell with another TMPDIR looked in another folder, could not reach the server and could not start one; a place that every client must find is never taken from the environment.
- `end` waited for the pid to go and the relay was the server's own child → the ended child stayed a zombie, the wait ran out and the registry file stayed (10 of 10); a wait on a child's end polls the child, or waits on a file the child removes last.
- a fix gave the page a rule for `event: gone` and the server sent `gone` whenever its watch command ended → a restart of `muster serve` closed every chat for good; an end event that stops a reader is sent only after the sender has checked the thing is really gone.
- three reviewers in their own terminals found four p1 that ten per-task reviews had passed, each in the join between tasks (the relay's options and the chat's buttons, a restart and the registry, a load's replay and the chat's pieces) → per-task review does not replace the branch review; a plan lists the joins it wants probed.

## agent-cannot-answer-a-permission-request (PR #616, 2026-12-14)

- A new refusal keyed on an agent's environment variable (`MUSTER_RELAY`) → the suite's own tests that answer as the person fail when the build itself runs in a relay; clear the new variable in `engine/tests/conftest.py` and `scripts/test-engine.sh` in the same change, first.
- A refusal keyed on the caller's environment → any surface that runs the CLI from its own process (web Home's `/answer`) answers for the agent anyway; list every surface that runs the command before calling a check a lock.
## relay-live-codex-home (PR #615, 2026-12-14)

- muster: conftest's autouse sandbox points `CODEX_HOME` at a folder that does not exist → a live test that runs the real Codex must read the real home at import and set it back (`test_kinds_live.py`, `test_relay_live.py`), or codex-acp exits 1 before the agent starts.
## muster: relay-folder-is-the-worktree (PR #612, 2026-12-14)

- `git rev-parse --is-inside-work-tree` exits 0 inside `.git` and prints `false` → a check on its exit code alone lets a folder through that has no toplevel; read its output.
- A session that itself runs on a relay has `MUSTER_RELAY` set → `muster relay answer` refuses it, and `test_the_answer_command_sends_a_choice_or_a_boolean` fails there; run the engine suite with `env -u MUSTER_RELAY -u MUSTER_PANE`.
## relay-writer-thread (PR #610, 2026-12-14)

- A test that waits for a state that lasts only milliseconds (`wait_state(id, "working")` on a turn that ends at once) fails on a busy machine → wait on the event that ends it (`events(run, turn_done)`), not on a state seen by polling.

## home-clarity-redesign (PR #626, 2026-12-15)
- A plan that gives a call with units (`age(sec, now / 1000)`) without reading the callee → the coder must check the real signature; `age` takes `now` in ms. And a plan field that needs data the listed options do not carry (`plan.current` needs task titles) → add the input to the interface in the plan.
- A plan that holds back a reload by removing the `meta[http-equiv=refresh]` element → the browser keeps the reload it already planned; put the tag in `<noscript>` and let the page script run the reload (home/home.js `refreshPlan`).
- A task's Verify command that runs only some of the folder's test files (task 11 left out `row-action.test.js`) → a broken old test slips past the task; run `node --test herdr/mods/forge/*.test.js home/*.test.js` after any change to `main.js`.
- Coders and reviewers that read only strings never see layout → a browser screenshot from a seeded server (createApp + fakeCore, headless Chrome with `--virtual-time-budget`) found a centred chat composer, a doubled empty lane and an off-screen button that every test passed.
## install-script (PR #621, 2026-12-15)

- A check that parses a command's JSON through a run that joins stdout and stderr (`Machine.run`) fails when the tool also writes to stderr (`omp auth export` does, ~17 KB) → parse only the leading JSON value, and prove each JSON check once against the real command with `--check`.
- A plan's general rule ("an installed web Home keeps its multiplexer") and the same plan's act and test for that part (`--multiplexer` from the answers) disagreed → when a plan settles a rule, check every task that touches it says the same, and write the test from the rule.
- A check written for one of a set ("crontab holds `muster tick`" standing for tick, flush and cleanup) passes when the others are missing → a done check over a set tests every member, as the launchd branch did.
- A plan that copies one agent's install commands from the README misses a refresh step a learning names for another (`codex plugin marketplace upgrade`, `docs/learnings.md:8`) → when a plan lists commands per agent, check each agent's line in `docs/learnings.md` and `scripts/publish.sh`, which hold the refresh paths.

## dispatch-leaves-worktree (2026-12-15)

- A session that plan moved into the track's worktree stayed there after Dispatch, with its `forge.track` label set → Herdr and both Homes join an agent to a track by that label, so the session showed beside the build agent it started instead of above it; a session leaves the worktree and clears the label once another agent owns the track.
- A skill step that moves the session ("leave the worktree") makes every later sentence that assumes where the session is wrong ("that is already so unless a launch failed") → when a step changes where the session is, search the skill for each sentence that states or assumes the place, and fix them in the same change.

## design-tab-shows-picture (PR #630, 2026-12-15)

- Home took the first new file under docs/decisions as the design → a folder of pictures beside the design sorts before it (- is before .), and the Design tab drew a PNG as text. The repository read now lists only the .md files directly in the folder.

## roll-back-asks-release-code (PR #631, 2026-12-15)

- A lock named for one answer (Release now) left the other answer that moves the deploy branch (Roll back) open → name a lock by what it protects (the deploy branch), and list every label the engine has that moves it.

## chat-relay-id-check (PR #632, 2026-12-15)

- web Home finds a track's relay by its worktree (newest first) → a page drawn for an older relay in that worktree acts on the newer one unless each form carries the drawn relay's id as a check (compared, never acted on); `muster relay restart` keeps the id, so a restart is the same chat.

## web-home-live-and-edit (PR #637, 2026-12-15)
- A plan that moves a route's body into a helper for a second caller (a stream's draw) must list each side effect in that body (`core.homeIssues` starts `gh`) and say whether the new caller keeps it → the moved side effect ran on every draw of a stream, a `gh` per change when `gh` failed.
- A plan that adds a call a text-guard test bans (`server.test.js` forbids `loadMuster(` in `server.js`) must name the guard and how it changes → the coder hid the call behind `.apply` to pass the test.
- A save rule that treats a repeated Save as safe by comparing the file to the person's text misses the case where the first Save left conflict markers → a second Save nested the markers and started a second agent; check for the markers too.
- A page script that reloads on a failed fetch must apply the same typing hold as its swap → a reload emptied a field the person was typing in.

## web-home-events-643 (PR #644, 2026-12-15)

- `follow().sync()` in `home/watch.js` runs only when something calls it (a page opens or closes, a change, the 5 s tick in `server.js`) → a retry "at the next sync" with no timed caller never comes, so a Herdr app that starts after the page opened was not followed until the 5 s tick got a `follower?.sync()`.
- `stream()` in `home/adapter.js` dropped an `onEnd` added after the child ended → a stream handed over through an `await` (watch.js `start`) could look alive forever; `onEnd` now runs at once when the stream already ended.

## web-home-design-fixes (PR #645, 2026-12-15)

- A plan step that says "add X next to Y" where Y has a comment block above it → the coder put X between Y's comment and Y; say "above the comment of Y".

## lfs-status-in-sandbox (2026-12-15)

- A git command inside the wall on a repository with Git LFS files → for a file git must hash again, the LFS clean filter writes under the clone's `.git/lfs/tmp`, the wall refuses it and git exits 128 (radicalcandorai#723: the launch failed at role_prepare's untracked list). Turn the filter off for that command (`-c filter.lfs.process= -c filter.lfs.clean= -c filter.lfs.required=false`) when only the untracked lines are read.

## home-retry-failed-launch (PR #651, 2026-12-15)

- A plan that asserts the last toast after two overlapping taps → wrong: the slower first tap ends last and its toast wins; assert that some toast holds the refusal.
- A race test that waits on a gate only the first call opens → on the old code a repeat call waits forever and the suite hangs instead of failing; open the gate only for the first call so the old code fails fast.
## forge-keys-web-home (PR #654, 2026-12-15)

- A "this binding is ours" rule that matches on one field (a script path suffix) also takes the person's edits of that binding (another direction, another page) → match the whole action we write, letting only the fields that legitimately vary (checkout path, address) differ.
- `printf '%02X' "'c"` on macOS /bin/bash 3.2 sign-extends a byte over 0x7F (`%FFFFFFFFFFFFFFC3`) → mask with `& 255`, and keep `LC_ALL=C` local to the function so an exec'd program keeps the person's locale.
- An install flag whose value is written into a config (`--home-url` into keys.json) is lost on the next run without the flag, and `scripts/install.py` reruns installers with no flags → a rerun with no flag keeps the value the config already holds.
- A script that computes a repository root must strip `/.git` from the common git folder, as `herdr/mods/forge/load.js` does, not take its `dirname` → else a bare repository's worktree names a folder web Home does not know.
## web-home-save-race (PR #650, 2026-12-15)

- A fixed temp-file name beside a document lets concurrent saves share a path or reuse a link or pipe → give every save a private random directory and create its proposed file exclusively. A PID can name different processes in different namespaces, so it cannot establish who owns a leftover.
- Atomic exchange publishes the bytes at the staged path without comparing the target first. Keep every displaced inode at a recovery path and inspect it for a concurrent change. A writer with an old open descriptor can still edit that inode after the exchange.

## web-home-native-gaps (PR #659, 2026-12-15)

- A shell regex that pre-checks a value the server later parses (`--link` in install-home.sh vs `new URL` in linksOf) drifts from it → a value the regex lets through crash-loops a launchd agent; have the script run the server's own parser.
- A page feature gated on "a row exists at load" (`[data-row]`) misses rows a live swap brings later → gate on a page marker (`<main data-home>`), not on content.
- A new control that holds the live swap (`busy` in live.js) also needs the no-stream 60 s reload (`holdReload` in home.js) → the two holds are separate lists; change both.

## forge-update (PR #672, 2026-12-16)

- Porcelain status can hide index-marked edits and execute clean filters; legacy grafts can make distinct histories look related → guard those inputs before authorizing a read-only Git preview or fast-forward.
- uv can honor a configured pip prefix even with `--python` set, and an interrupted uninstall can leave a second `.dist-info` after a retry → isolate the destination and prove which incomplete metadata belongs to the prior attempt.
- Named plugin upgrades can replace complete cache trees, and native inventory can migrate a registry selected by dotenv → use disposable native profiles to verify writes as well as response formats; check ownership of the whole replacement destination.
- An absolute CLI path does not fix a relative `PATH` for its `env` shebang → keep interpreter lookup anchored to the caller for harness probes, but exclude relative entries from isolated Git calls.
- A fixed launcher path can hold the command the installer refused to replace → check its symlink and marker before running either preview or apply, even when the path is absolute.
- A clean cache can hold unpublished commits outside its checked-out branch, even in a remote-tracking namespace → verify the refs a native directory replacement will discard, not just the working tree and `HEAD`.
- omp rewrites tracked symlinks to paths in a temporary install directory → use regular copies so the links cannot dangle and fresh installs pass the updater's clean-cache check.
- omp's native marketplace refresh replaces a separate checkout, and even a scoped upgrade can overwrite an existing cache for another version → check both caches and rule out other versions and project installs before manual recovery.

## ended-session-row (PR #664, 2026-12-15)

- muster: a check that asks "is the agent gone" only for sessions in a busy state (`gone()` asked for `working` and `asking`) never sees an agent that stopped first and ended after → the run reads "waits for your message" and takes a Reply no agent gets; ask for every state in which the agent can end, and wait for quiet only where another event can still come.
- An engine command that ends a run (`muster archive` on a Full access run) is no way out until a surface offers it → when a state has the human as its actor, check that Home gives that row a button that ends it.
- muster: a mark set from one answer of the multiplexer (`gone`) that only an agent's event can take back sticks for an agent that sends no events (one that waits at its prompt) → when a check moves from "once, after quiet" to "at once", make it follow the answer both ways at each sweep.
- muster: "an agent answers in the pane" is not "this session's agent answers": a later agent in the same pane took an ended session's mark back, and a Reply could reach it → a check that brings a session back must also see the session's own process (`alive(pid, started)`), and a session with no known process keeps its mark.

## muster: revising stands ended (2026-12-16)

- `states.standing` reads a run that revises after a send-back (stored `revising`, or `asking` with a revision due) as `ended` → a check that keys only on `active`/`blocked` treats a working agent as finished; `states.holds_worktree` is the one check that knows (#559).
## cleanup-live-run (2026-12-16)

- muster: `cleanup.step` read `live()` only on the warning path, and `coding()` clears the warning when preserve() can keep the work → a live run whose pull request merged lost its workspace. A guard that must hold for every removal goes right before `remove()`, not inside one branch.
- muster: cleanup asked "does this run still hold its worktree" in three places with three tests (cleanup.live, the removal guard, answered) → a stopped run's merged worktree that could not be backed up stayed for ever with no request (#674). One question gets one function in states (holds_worktree), and tests/test_cleanup_walk.py drives every stored state through it.
## track-moved-session (PR #668, 2026-12-16)

- A pi, omp or Codex session moves into a worktree with `cd`, and its events go on naming its first folder (only Claude's `EnterWorktree` changes the `cwd` an event carries) → `hooks/track.sh` saw the main checkout and made no run, so Home drew the working agent with no engine status and the age of the branch's last commit; a rule that keys on a session's folder must also read the `forge.track` label.
- A hook that must do nothing without opt-in gained a multiplexer call ahead of the opt-in check → a new early branch in `hooks/track.sh` needs its own `routing: on` check before it asks anything outside the repository.
- A label that a session sets and must clear is trusted only as far as its agent cannot say where it is → Claude's events carry its real folder, so the label is for pi, omp and Codex only.

## merge-button-only-when-mergeable (PR #677, 2026-12-16)

- A plan's Verify grep for a name the branch added (`^HELD = ` in release.py) also matched a constant of the same name that main already has → a revert check greps for the branch's own name in the one file it was added to, or compares the tree with the merge base.
- A plan task that changes what a shared function prints (`decisions.shown` takes `recommended` away) listed only the test files it thought of → `test_review_end.py` held the old rule and failed; the task's Verify should run every test file that greps for the changed key.
- muster: a refusal written for a tap (`--choice`) missed the same answer typed as a note, because `decisions.shape` counts a note equal to a label as that choice → a guard on a choice checks every input that `shape` maps to it, in the engine and in Home.
- muster: a request was made from one fact (the pull request is ready; the change is merged) while its tap checked more (checks, the merge state, CI's result) → Home showed a Merge or Release button that was refused. Hiding the request until the tap can work was the wrong fix: it needs a take-back, a re-make and time limits, and has no place for the reason. The request stays, and the engine says in one key (`unready`) which choice cannot work now and why; the row's actor and the answer's refusal read the same function.
- muster: a typed note on a Full access run's Merge request went down the Sandboxed send-back path, found no pane, was lost and ended the request → a path written for one kind of run must be checked for the other kind before a new screen leans on it.
- muster: a new branch in `inbox.answer` that sends a note to the agent was placed before the open and stale checks → a note on an answered request reached the agent's terminal. A branch that acts goes after the guards that every answer passes.
## faster-test-runs (PR #675, 2026-12-16)

- An agent cut the suite's output with `tail`, could not see the pass count, and ran the whole suite again → three 9-minute runs where one was enough. Run the suite once into a log file and read the file.
- Checks that read a module's SEEN skipped under xdist, and CI always ran with `-n auto` → the walk completeness checks ran nowhere but a local serial run. `xdist_group` plus `--dist loadgroup` keeps a module on one worker. A worker does not see `--dist` in its config; it reads it from `workerinput["mainargv"]`.
- Tests that assign into `config.settings` leaked into the next test on the same worker → a change in test order failed 23 tests. The sandbox fixture now resets every key of `config.DEFAULTS` per test.

## secret-masking (2026-12-16)

- A secret pattern that starts with \b misses a token right after an escape a repr writes (\n, \x0b): the escape ends in a letter, so there is no word break → redact.GITHUB also starts after those escapes.
- A masked label can match two raw choices (two tokens that differ only in the secret) → decisions.shown numbers a repeat " (2)", so each shown label maps back to one choice.
## document-save-races (PR #683, 2026-12-16)

- Treating a publication error as proof that publication did not happen → cleanup can delete the displaced original; retain the directory after an attempted exchange or link whose outcome is uncertain.
- Keeping the editor when a save completes while the person types → the success result must carry the recovery message too, rather than relying on a later navigation to show it.
- Comparing URL strings made by URLSearchParams and encodeURIComponent → spaces become `+` in one and `%20` in the other; compare the query values before accepting a navigation.
- A refusal form selected by the track's current document metadata → removing the document hides the retained text; an explicit edit takes precedence over the empty tab.
- A successful save followed by newer typing kept the pre-save merge base → the next save conflicted with the person's own already-saved edit; the submitted text is the common ancestor for pending typing and any clean merge of the submission.
- A track disappearing took the redirect path before the edit refusal renderer → a no-script save discarded the text; retain it in a recovery page even when no trusted track row exists.
- An early return for concurrent publication ran before the merge-conflict branch → it preserved the bytes but hid unresolved markers; report both the conflict and the concurrent change.

## codex-approve-from-home (2026-12-16)

- An action that answers "what the agent asks now" from a page that can be minutes old approves a command the person never saw → the tap carries the id of what was drawn (`--expect`), and the engine compares it before it acts. The same holds for a text the engine cut: what cannot be shown whole is not offered.
- Text sent from inside an hc terminal arrives wrapped as `<hc from="…">` → pop HC_TERMINAL_ID before a send, as `muster reply` does (seen again in the 2026-12-16 spike).
- Codex shows a "Hooks need review" dialog the first time it runs in a new worktree path → a live walk that starts Codex in a fresh scratch repo must pass that dialog first (option 3, continue without trusting), or it waits on the wrong dialog.
- A wrap loop that cuts `row[:width]` never ends at a width of 0 or less → check the width before the loop; a width comes from a multiplexer unchecked (review of PR #705).
## web-home-agent-link (PR #689, 2026-12-16)

- A plan step that says "after <quoted text>, add one sentence" inside a long paragraph → the coder inserts at the literal spot, even mid-sentence; quote the end of the whole sentence (its period) as the anchor.
- A callback the Herdr mod gives `cx.timer.every` calls Herdr functions that can throw (a terminal that closed) → wrap its body in try/catch; the plan's code had none and two reviewers found it.
## home-reconnect-retry (PR #688, 2026-12-16)

- Detaching recovery releases Home's tap guard while the run still says launch-failed → retain the engine's existing locks in the worker before acknowledging it, and never reacquire the inherited tick lock through intake.recover.

## retire-native-home (PR #693, 2026-12-16)

- Checking a legacy symlink and then unlinking its live name can delete a rollback replacement → move to private isolation first, then verify the moved entry and preserve it for recovery on a mismatch.
## pi-ask-user-to-forge-ask (PR #692, 2026-12-16)

- A pi agent with a second question tool installed (`ask_user` of pi-ask-user) picked it over `forge_ask`, whatever the routing block says → its dialog is `ctx.ui.custom`, with no title and no handle, so Home showed "a question" and only Open tab; refuse the call in `tool_call` with a reason that names `forge_ask`, since words in a prompt do not hold.
- Sending an agent from one tool to another by a refused call → check the other tool is active (`pi.getActiveTools`), and say in the reason what the other tool cannot take (object options, a free-text answer), or the agent is left with no way to ask.

## p1-give-web-home-a-reliable-cross-machin (PR #703, 2026-12-16)

- A `place: bottom` mod linked under ~/.config/herdr-app/mods is docked by Herdr into the shown layout's file and `seen.json` within seconds, and its timer runs with no tab shown → a listener that must run with the window can be a 1 px docked mod; the block stays named in the layout after the link is removed, and a new link acts again with no restart.
- `/forge:update` (`checkout_mods`) only reports a mod with no link as "not installed" → a new mod reaches an existing machine only through `scripts/install-herdr-mod.sh` or `scripts/install.sh`; say so in the plan's human steps (#704).
## release-request-carries-hand-pushed (2026-12-16)

- muster: a release request listed only the commits GitHub's compare of the deploy branch gave → after a push by hand moved the branch past an asked change, the next request did not carry that change, so its own request stayed open beside it; `release.carries` now adds the waiting changes the branch already holds, as `begin_deploy` releases them with the move.

## one-rule-for-a-runs-worktree (PR #711, 2026-12-16)
- muster: a plan said `progress.touch(card, "revision")` makes a revision due → it does not until `progress.touch(card, "launched")` came first (sendback.state compares the two). A plan that makes a revision due in a test names both touches.
- Home: a comment said `git worktree remove` refuses "unsaved files" → it refuses only tracked edits and untracked files; ignored files (.env, build output) are deleted with the worktree. Say which kind when a rule leans on git refusing.
## merge-release-consistency (PR #706, 2026-12-16)

- Check failure words also reach sandboxed run status, inbox and automatic merge rules → verify those consumers when the check sentence changes.
- Review sessions can stop at Codex's hook trust prompt before running any probe → disabling hooks for the read-only review session lets it run without changing hook trust.

## harness-env-and-xdist-loadgroup (PR #708, 2026-12-16)

- A test-harness machine whose `env()` falls back to the real `os.environ` → the operator's ambient selector (`PI_PACKAGE_DIR` here) reaches the code under test and fails pi's ownership check intermittently, reading as a stale checkout (#694); a harness's environment must be exactly its own overrides, never a merge with the machine's.
- muster: a pytest-xdist worker's `setup_config` overwrites `config.option.dist` with `"no"`, and `workerinput`'s `mainargv` is the raw main command line → the `whole_module` fixture (`tests/conftest.py`) that parses `mainargv` for `--dist loadgroup` skips its check when the flag comes from `PYTEST_ADDOPTS` or the ini `addopts` (#676); the worker's reliable signal is `config.option.loadgroup`, which xdist sets from the worker's own parse of all three sources.
- An integration step that wrote ran for every checkout state, because `main` calls `checkout_integrations` even when the update refused the checkout → a write that enables code must check the state that verified it, not only the link evidence beside it; `checkout_mods` now links only from `current`/`updated` (`pending` previews) (PR #708 review).
- Ownership evidence recorded in a first pass can be repointed by the installer before the link is created → re-read it at the moment of the write; the re-read→link window is inherent without a shared lock, the same one `scripts/install-herdr-mod.sh` has between its `readlink` and `ln -s` (PR #708 review).
## home-boundary-fixes (PR #707, 2026-12-16)

- When a cleanup location affects the confirmation digest, show that location on the confirmation page → a changed target is visible before the person confirms again.
- A GitHub repository name can be shared by multiple checkouts → key backlog requests and failures by machine and checkout even when their issue data shares a cache.
- A worktree can switch branches without changing its path or document filename → carry the editor’s branch through submission and recovery, and compare it before saving.

## codex-ask-title (2026-12-16)

- muster: Codex's `request_user_input_async` names a question's text `title`, and `request_user_input` names it `question` → `track.ask_of` read only `question`, so Home showed "The agent asks you a question" with no text; read a real rollout (`~/.codex/sessions`) for a tool's argument names, never the other tool's.

## home-detached-run-row (2026-12-16)

- Web Home joined a run to its worktree by branch name only → when the agent ran `git checkout origin/main` in the worktree (detached HEAD), Home drew the run and the worktree as two rows; a run with `worktree_own` true is joined by worktree path first (`tracks` in `home/model.js`).
- A rule that reads the commit time of a worktree's HEAD (`stale`, `over`) or names its branch (`removeTask`) is wrong once HEAD is not the run's branch → check each reader of `t.branch` and of the HEAD time when a track can carry a run from another branch.

## home-activate-done-button (PR #714, 2026-12-16)

- A change that makes hidden engine rows show in Home (#707: every `blocked` row with no run) and gives them no action → the person sees a Your move row with nothing to tap; each new kind of row needs its action, or its reason for none, in the same change.
- `muster activated --unverified` took any activation of kind steps or unknown, verified or not → a late report could replace the checked evidence; a command a tap can reach must refuse the state the tap did not see.

## stop-run (PR #715, 2026-12-16)

- muster: a new command also changes the exact dispatch table in `tests/test_cli.py` → include that file in the command's scoped verification.
- muster: placing a Stop check before merge readback interrupts recovery → read GitHub before deciding whether cancellation permits another action.
- muster: a Stop can persist while an admitted completion holds the run lock → settle that accepted Stop even when the completed move would now make a new Stop ineligible.
- muster: the decision that a pane is empty cannot come from agent display status alone → a booting process can lack status while it owns the foreground.
- Home: an additive field changes both the engine fixture shape and Home's exact key check → update both contracts while keeping old engine output readable.
- muster: a pipeline answer can be accepted before its requested shutdown succeeds → record the answer's checked outcome after session closure and pull request readback, using the originating request ID for replay.

## answer-delivery (PR #716, 2026-12-16)

- Session identity on a terminal record cannot detect a conversation reset inside the same process. Trace prompt and reset evidence through each native hook and the Sandboxed event drain before setting the files in scope.
- A filed prompt serves both dialog settlement and receipt capture. Validate and attach its session before either consumer so the dialog and the receipt have the same owner.

## finished-worktree-new-track (2026-12-16)

- A session that stays in a worktree after its pull request merged and starts the next work there on a new branch → `muster track` returns the merged run (the git dir's link names it) and Home joins the worktree to that run, so the working agent shows only as the merged run's Done row. The skills' "work in place" rule now sends such a session to a new worktree.
- A check of "is this worktree's track finished" that reads only the current branch's merged pull request → it misses the session that already made a new branch in place (the reported case), and it fires on a branch that went on after its merge. Ask the engine which branch the worktree's run is on (`muster status --json`: `worktree`, `worktree_own`, `branch`), and count a merged pull request only when its head is `HEAD`.
## worktree-unavailable (PR #717, 2026-12-16)

- A NUL-delimited Git registry can contain a carriage return in a path → normalizing line endings can turn a registered worktree into a false removal.
- Git can omit a worktree from a successful listing when its admin link is missing → verify the registry is complete before treating an absent path as removal.
- A presence probe can outlast the original answer target → check the exact session or proposal again before delivery.

## revision-ended-status (PR #719, 2026-12-16)

- muster: closing a revision's wait leaves its blocked activity facts intact → end the revision and held question in the same replayable state move.
- muster: queued PR-ending evidence can outlive a reopening or a newer question → re-read closure and compare current evidence under the run lock before applying cleanup.
- muster: state walks also drive crash tests by fixture signature → keep parameterized edge probes separate from the registered walk.

## pipeline-stuck-work (PR #723, 2026-12-16)

- Session-bound hook evidence can be absent after a new prompt → readiness clocks must also reset against the recorded prompt timestamp, including the orchestrator; missing identity is a fallback, never permission to reuse an old idle clock. Audit deep conflict/crash fixtures too: shared Stop helpers otherwise never reach their intended failure injection.
- Reusing a brief during a targeted Restart → receipt hashes must also be bounded by the replacement prompt time, or a dead session can falsely confirm its send.
- Restarting only one reviewer bypasses whole-step cleanup → clear only its generated output before reserving the replacement, and never clear again after that record is saved.

## pi-subagent-status (PR #722, 2026-12-16)

- Pi's brand-new startup already contains model_change and thinking_level_change entries → getEntryCount is not evidence of recovered conversation history; probe the native startup before using it to select a conservative restored-session status.
- Pi subagent result delivery and native process-terminal proof are separate observations → a completion notification must not erase a pending or unknown exit observation; retain the veto until matching observed proof arrives, even when the native fleet count is zero.

## detached-head-reads-unavailable (2026-12-16)

- muster: `track.worktree_presence` compared the checked-out branch with the run's branch → a Full access run whose agent ran `git checkout origin/main` (detached `HEAD`) read "Worktree unavailable" with only Archive; a worktree's identity is its Git link and nonce, never its branch, which an agent can change at any time.

## stops-states-and-rechecks (PR #729, 2026-12-17)

- A table keyed by one thing (the stop's code) when the behaviour also depends on a second (the step) → the plan's first table could not be built; one resolver over both (`pipeline.actions`) is what made text and action agree. Find every key the behaviour turns on before drawing the table.
- "Do the step again with what is there" (`answered` alone, next flush) is not the same at every step → at the plan review the flush counts sessions again and can start a reviewer, so `again` accepts the plan in the same call. Trace the next flush for each step before one action serves all.
- A new end of a run (Skip at the last step) reached an old state (finished-skipped) whose readers assumed "a draft, plan on the branch" → Merge, the recommend text, a status label, the manual and a crash replay each said something untrue. When a state gets a new way in, grep every reader of the state and of the fact behind it (`skipped`), not only the move.
- Two failures counted under one back-off key (`gh ready` for the ready call and for the read back) → four of one and one of the other asked the human early. One key per thing that can fail.
- A words function that reads a saved field (`state["code"]`) which its caller has not saved yet → every blocked stop would have raised. Pass the value; do not read the record inside the function that is about to write it.
- A walk whose expected value comes from the function under test (`actions`) proves text and action agree, not that either is right → the per-step tests still carry what each stop should do.

## home-harness-model-pickers (PR #730, 2026-12-17)

- A popup inside the Track rail (`overflow:auto`) is cut off at 1280 wide, and no test in `home/` sees it → only the Playwright reachability check found it; a plan that adds a popup anywhere in Home needs that picture check as a task, not as an afterthought.
- A plan step that names an anchor passage ("from X to Y") in a file an earlier task also edits goes stale → name the passage by its first words only, or let one task own the file.
- A new request field that a long-running engine process (muster serve) must read is dropped silently by the copy still running from before the update → a feature that adds a field to a serve request needs a restart on update or a refusal when the field is lost.
## forge-update-check-previews-a-mod-lin (PR #727, 2026-12-17)

- A `--check` preview that reads the checkout's files to say what the update will do → it describes the old revision, and is wrong each time the update itself adds or removes that file. Ask the target revision's tree (`git ls-tree <sha> -- <path>`), and say "the update decides" when that object is not local.

## home-model-pick-follow-ups (2026-12-17)

- A page that shows a mapped value (a model's label) while its form sends only the name → the server maps the name again later, from another read or another repository's text, and starts a model the person did not tap. Send what was shown beside the name, refuse a mismatch, and map once from the text that was checked.
- A rule written for one surface ("the model on the label, or nothing") with an older path that still allows the opposite (the relay went on with the agent's own model after a refusal) → the review reads it as a broken invariant. When a fix states a rule, search every path that reaches the same end and change or name each one in the same PR.
- Advice to stop a process by name (`pkill -f 'muster serve'`) → it matches any process whose arguments hold those words, an agent with that text in its task too. A Unix socket gives its listener's pid (`LOCAL_PEERPID` on macOS, `SO_PEERCRED` on Linux), also for a server too old to know a stop request.
- A client that restarts a shared server after an old answer → a second client with the same old answer stops the new server. Take one lock and ask again before stopping anything.
## terminal-chat (PR #739, 2026-12-17)

- A real Claude session line copied as a contract sample carried `service_tier` in its `usage` block, and `hooks/glossary.test.sh` matched the retired word `tier` there → drop `usage` and other fields the reader never reads when cutting an agent's session file into a sample.
- The plan had `muster interrupt` reuse `reply_to`, but `reply_to` only takes the `REPLY` states, which leave out `quiet` → before a plan reuses a guard function, check that its state list holds every state the new command must act on.
- muster: the Codex scratch run showed `Hook failed: plugin contents changed` on every turn → hooks of a plugin are not trusted in a scratch folder; do not read that line as a failure of the chat or Stop proof.
- muster: pi's mid-turn send and interrupt, and `session` for kinds pi and omp, stayed `not-run` in `gate.json` (no session record of kind pi or omp exists unless the track hook wrote one in a linked worktree with routing on) → a live proof for those kinds needs a record made by a real tracked run first.
- muster: `herdr workspace list` answered `server_not_running` (herdr 0.9.5 installed, no server) and only Claude was run in Orca → every herdr value and the other Orca kinds are `not-run`; a pair with no pass stays off `LINES` and `INTERRUPT`.
- muster: `hc interrupt` at an open permission dialog (Claude, Herdr app) printed `{"key":"esc","outcome":"stopped"}`, closed the dialog and denied the command → Stop at a dialog is a denial, so the engine refuses it while a dialog is open and Home answers the request instead.
- muster: a message queued with `hc send` while Claude counted, then `hc interrupt` → the queued text was neither dropped nor left in the input box; it was sent as its own user message after `[Request interrupted by user]` and answered → Stop does not clear the queue, so say so where Stop is drawn.
- muster: a bare `pi` started by `hc run` in a scratch folder failed its model login (no provider key in that terminal's environment) → start pi with `--provider` and `--model` from `PI_PROVIDER` and `PI_MODEL` for a live proof, as `multiplexers/herdr-app.md` does.
- A docs task changed a sentence of `home/AGENTS.md` that `home/load.test.js` matches word for word, and its Verify ran no Home test → a task that edits `home/AGENTS.md` names `node --test home/load.test.js` in its Verify.
- A message sent to Claude mid-turn is written as an `attachment` row (type `queued_command`), not a user row, and the Task 1 samples sent every message between turns → a reader's samples need a message sent mid-turn, since that is how Home's messages usually arrive.
- A tool title was cut to its display length before `redact` ran, so a cut could split a secret past the finder's pattern → redact the whole text first, then cut.
- A stream place built once at open carried a run value (`reply`) that changes during the stream → a stream reads run values from the server's current row for each piece, never from the open-time copy.

## one-rule-for-what-blocks (PR #748, 2026-12-17)

- muster: a step decides what kind of step it was from a text that the same step overwrites when it sends work back (`task["fix"]["feedback"]`, `plan_recheck`) → a crash between that save and the `goto` makes the repeat read the same review with the next round's rule, and an open p2 passes as a note. A fact about a session goes on the session's record when `begin` starts it; and list every place that makes or replaces a session record (the quiet Restart rebuilt one without the new key).
- muster: a field an agent writes that turns blocking on (`of`) was dropped when it was badly written → the finding failed open, as a note. A field that says "this still blocks" must block when it is present and cannot be read: drop only on the side that asks more of the work, never less.
- muster: a new "goes on" path (a plan at its round limit) left a saved key set on purpose so a repeated flush still matched its sessions → a later early return (`accept_plan` calling `plan_fix`) inherited the stale key and the next review was a recheck of an old list. When a key is left set across a call, read every early return of that call.
- muster: a plan task changed a function's signature (`blocking(findings)` → `blocking(findings, kind)`) and its Verify named six test files, not the seventh that called it → the suite was red for one commit. A task that changes a signature greps `tests/` for every caller and names each file in its Verify.
- muster: the walk of every (review, finding) pair passed on its first run, and each real fault of this branch was on a path beside the walk (a crash repeat, a restarted session, a refused accept, a run from before the change) → a walk proves the table, not the repeats. A plan for a stateful rule lists, beside the walk, the repeat of each step after a crash and a run that started under the old code.
## terminal-chat-follow-ups (PR #755, 2026-12-17)

- "The newest session" was worked out again in each place that needed the chat's session (the watch, status, Reply, Stop) → a child agent's first event moved all four to another session and the chat said the agent ended. Pick the session in one function and pass its id to the verbs, which then judge that session by its own state.
- The first fix picked "the live session seen first" → review showed a dead Codex (no pid, no SessionEnd) then held the chat of the next agent in its pane, and Send typed into that agent. "Newest" and "first" both fail; in one pane only a running process tells a child from the next agent. Ask what proves the fact before a rule is built on it.
- The second fix kept an ended session as a pane's last resort (to show a resumed session before its first prompt) → an ended Codex session kept Send on, and the text went to the next agent in the pane. A session that said it ended gets nothing typed into it; a resumed one shows again at its first event.
- `--session` was compared only after a target was found, and the watch took no session at all → a page drawn for one session could type into, stop or follow the next. A verb that acts for a page takes the id the page showed and checks it first, before any other rule.
- A test called `monkeypatch.undo()` to take back one patch → it took back every fixture's patch too, and the next line read the real data dir. Use `with monkeypatch.context() as patch:` for a patch that ends inside a test.
- A chat of one session read the state of the whole run → another agent's dialog turned its Send off, and another agent's work turned its Stop on. A view of one part takes its state from that part (`track.answer(only=)`).
- Home kept its own table from the run state to the chat state beside the engine's → `asking` read as "a dialog is open" in both, though a nowait ask opens none and the engine took the Reply. A second surface for a state takes the engine's word as a key; it never maps the run state again.
- A piece id that counts from the start of a connection is only good inside that connection → a replay that starts at a later event (the last 200) wrote new text into old boxes. Draw from nothing on each connection, or give ids that do not depend on where the replay starts.
- A new verb that types into another agent's terminal (`reply`, `interrupt`) was added without the `core.agent_calling()` check its relay twin has → when a verb gets a second transport, copy its caller check with it.

## relay-chat-follows-moved-session (PR #751, 2026-12-17)

- A relay's registry `cwd` is its start folder, and Home found a track's chat by it; a session that makes a new worktree for new work (#718) left its chat on the finished track's row → find an agent's track from the run its session reports to (`relay.tracks`), never from the folder it started in.
- The first fix took the newest report that carried the relay's id, and a child agent (`claude -p`, `codex exec`) inherits `MUSTER_RELAY` → an id an agent's environment hands down names a family of processes; match the session id the relay itself holds.
- `tracks()` skipped an ended session and named a worktree that was removed → a lookup that places a chat must say where an ended agent last was, and must check that the place is still there.
## omp-relay-auto-approve (2026-12-17)

- muster: omp in a terminal never asks (its approval mode is yolo), but `omp --mode acp` asks before each shell command (measured, omp 19.7.1: a `session/request_permission` for `echo`) → a relay omp stopped at every command. The relay now starts it with `--auto-approve` (measured: no request), as a role's omp starts. A new agent kind behind the relay needs its own approval probe: the terminal's behaviour proves nothing about ACP mode.
- muster: omp's `--auto-approve` forces its approval mode to yolo, so it also overrides a stricter `tools.approvalMode` in the person's own omp config; a `prompt` or `deny` rule for one tool still applies (review of PR #750, omp 19.7.1) → `docs/muster/setup.md` says so. omp in ACP mode turns a default yolo into always-ask, so the relay cannot tell a default from a choice.

## install-old-code (PR #758, 2026-12-17)

- A live page's busy-input hold also delays a server-code warning inside its ordinary swap, and the narrow Track rail hides children outside its state block → update the warning marker before the hold and keep that marker visible in the narrow rail.

## skill-doc-text (PR #759, 2026-12-17)

- The engine and GitHub prove different reasons a worktree track is finished → a successful read from one cannot replace a failed read from the other; require every applicable reader, and distinguish an absent optional engine from a configured engine that failed.
- A successful status command can omit unreadable run records or failed rows → consumers must not assume its run list proves completeness; the unchanged engine boundary is tracked in #763.
## show-tool-edges (PR #760, 2026-12-17)

- Async remote copying needs owned process groups through spawn; execFile does not pass detached through → killing a negative execFile child PID does not cancel its copy tree.
- A helper retry can exceed an age-only lock expiry → reclaim only a proven-dead owner, so a delayed live request remains serialized.
- Writing lock ownership after mkdir leaves a hard-kill gap → populate a private candidate first and rename it atomically; reclaim a dead owner's exact PID-named file before rmdir, never recursively remove a contested lock path.
- A stamp check before a page write is not exclusion across processes → open and serve must share a publication lock around validation and final writes, with commands outside it.

## test-flakes (PR #766, 2026-12-17)

- A stale relay record already saying idle can satisfy a restart test's readiness check before the new child exists → use a distinct stale state; End during Popen must also be remembered and reap the child once it exists, rather than crashing a kill thread on None.pid.
- Awaiting a Promise from a deliberately unreferenced child leaves Node's event loop empty → a real sender.hold test needs its own live handle, cleaned in finally, and a test deadline. Node 22.23.0 cancelled the test and its successors before this change.

## muster: engine-lose-work (PR #764, 2026-12-17)

- tomlkit arrays include standalone comment groups with Null values → collecting comments by value-not-None alone duplicates them on every configure save; distinguish actual value groups and test repeated saves plus shrinking to empty.
- A dry run that no longer saves clocks cannot seed its own quiet window → fixture helpers must use normal checks before the final dry check, and shared fake CLI worlds must model newly required process evidence across multiplexer switches.

- A temporary Git index protects live files but ordinary commit can attach its old tree to a concurrently advanced HEAD → use native commit-tree plus update-ref with the expected parent, and Git’s locked two-tree merge to advance only baseline index entries.
- O_NOFOLLOW protects only the final path component, and opening with O_TRUNC destroys bytes before fstat can refuse a hard link → traverse relative parents by descriptor and validate the opened regular, single-link inode before any write.

- Concurrent default pytest runs can finish all cases and then spend minutes deleting retained shared temporary trees → use fresh unique basetemp directories for scoped probes, and collect the process exit instead of treating a 100% display as success.
## home-small (PR #765, 2026-12-17)

- hc get includes status_ms while hc ls omits it → a fixture that puts it on the listing passes while Home loses real activity; test the detail response already read for labels.
- scripts/test-engine.sh changes into engine before pytest → named test paths start with tests/, and nonexistent page.test.js must not replace the actual Track and Reply route tests in a plan.
- A nowait ask has no tool fingerprint → the old tool-completion branch cleared it during unrelated work; retain it until actual input and clear retained state when terminal/process identity changes.
- Filtering malformed choices while displaying the rest → a partial dialog looks complete; validate the full public question set before offering buttons.
- omp 19.7.1 still contains a legacy pi XML parser but emits a different user skill template → verify the invocation producer at the installed pinned revision, not a matching parser found in its binary.
- Newest session activity cannot prove phase ownership → use the existing terminal or relay owner and leave ambiguous process identity unknown.
- Sending one answer from a multi-question async dialog clears the whole ask on its resulting prompt → collect the choices in one form and deliver one contextual message.
- Absence of an expectation token is different from an explicit expectation of no question → preserve the empty sentinel through forms, argv and the final target check so a newly opened ask gets no stale generic reply.
- Starting a full suite while a coder still adds regressions can mix imported code and later test files → run the merge-gate suite only after the implementation tree is stable.
## relay-chat-wrong-agent (PR #762, 2026-12-17)

## muster: relay-chat-wrong-agent (PR #762, 2026-12-17)

- A terminal chat takes its session identity from the engine cache, while a relay chat takes its identity from the multiplexer listing → refreshing only multiplexer data leaves an idle terminal stream attached to its old session; share the page engine read with chat streams.
- Recovering a torn worktree link by a branch that can change → another branch creates a duplicate run or detached HEAD prevents recovery; recover by repository, canonical worktree and nonce, and restore only the link without rewriting the run.

- A valid JSON card link can reference another live run → validate the referenced record against the actual Git-dir nonce and canonical worktree before trusting the link, including in `muster/events.py` rather than only the explicit tracking command.
- Checking directory existence before reading its branch races a worktree rename → confirm presence before treating a branch-read refusal as a held-answer failure, and reread when the state transition loses to a simultaneous answer.
- A native session's launch folder can be a visit to an opted-out checkout → resolve the proven explicit binding first, then check routing opt-in in its owning checkout before any run report.

- A checked Chat id does not pin its worktree through transport → carry the server-resolved track into every Chat action and compare after the latest registry read, including End and Restart.
- A hook that lacks native proof is not proof that a binding became optional → retain the recorded ownership requirement, and use the existing relay epoch in ephemeral message and permission ids so old taps cannot target a restarted lifetime.
- A missing legacy launch cwd may mean a deleted nested worktree, not a deleted subfolder → report unknown when the old root cannot be proved; new records store the canonical top before any deletion.
- Removing a native label restores the terminal's original-folder fallback → explicit Return must bind main with the same process proof, as relay Return does, to release an initial linked worktree.

- A Return command that uses ROOT from an earlier tool call can leave ownership unchanged → resolve main from Git in the same command and stop before binding when Git fails.

- A concurrent phase projection still called report-derived relay location after ownership became explicit → trace newly merged callers too, and project phase from the persisted binding plus current hook-owner proof instead of restoring inference.

## relay-turns (PR #767, 2026-12-17)

- A native UI bridge can create an ACP permission distinct from a tool's held hook request; aborting that UI locally need not cancel ACP → relay forge_ask uses the native ACP answer path alone, and Home projects its blocked state for active Full access rows.
- A global npm pi install can differ from the managed pi on PATH → compare native RPC and ACP startup through the actual executable before duplicating default-model selection.
- Delivery history retains delivered and failed terminal outcomes → a current-question indicator must distinguish unresolved delivery precedence from completed history.

## release-edges (PR #757, 2026-12-17)

- GitHub compare without a paging query stays capped even with CLI pagination → send per_page and consume every page, including commit-to-PR associations.
- A deploy’s run ids cannot identify multiple PRs from that run after a manual push → record exact PR commit membership at deployment creation and preserve it through takeover, enrollment and rollback; leave ambiguous legacy links unknown.
- A release-code preflight and verification read can disagree → verify once and treat unreadable records separately from a wrong code.
- An added status projection changes both engine and Home contract fixtures → update both contract assertions with the projection.
## state-names (PR #761, 2026-12-17)
## muster: state names (PR #761, 2026-12-17)

- A first-read carry that requires a free launch lock → a status read can hide an active run or fail; preview the renamed values while busy and persist before replay under the lock.
- A blocked run can advance to recommended or merged after work ends → cleanup must retain the stopped step or durable skipped facts, rather than check only the original terminal state.
- Progress keys can come from release.words before the resolved branch → trace every producer, including a release with no live check, when renaming an outward key.
- Shared pytest numbered-directory cleanup can dominate test teardown → use a private basetemp when several agents run large suites.
- Removing a kind exemption → exercise its continuation after Fix it too; debugger identity survives into the ordinary build and merge rows.
- A registered crash walk covers one path for its state pair. Use direct tests for other kinds and for both Leave it answer routes.
- Guarding only the selected release → a held younger target starves a safe older approval; filter candidates before selection and before ask-me request creation.
- A release read-back can be newer than the requested commit → check the installed tip against held changes before completing the existing journal.
- An automatic child or native hook can mutate its parent outside the usual flush path → trace parent effects and delivery commit points as well as the run step.
- A release carrier can be merged but not enrolled yet → include its existing run lock in the final release check.
- Parameterized walk arguments look like fixture names to the generic crash harness → register fixture-only entry points and keep the parameter variants as ordinary tests.
- Publishing saved issue evidence needs its own approval because the experiment exposed credentials in some shell forms. The state and hold fixes ship with the existing Leave it behavior, and #385 stays open for a separate design.

- A hold can be confirmed during a GitHub or workspace read → guard the actual write under the existing run locks, including every request producer and late-enrollment lookup.
- A saved release result can be ahead of its stored run state after a crash → replay its local state projection before the initial check, without finishing another pending journal or bypassing an existing confirmed hold.
- Comparing argv positions in race probes → pagination can silently stop the injection; match the endpoint and assert the injected event happened.

- Moving a request before its durable intent to preserve a mid-read hold → creates an orphan on crash; save the existing intent after the final hold check and before making the request visible.
## engine-small (PR #768, 2026-12-17)

- Bounding an asynchronous write queue without propagating enqueue refusal → callers report successful sends or permissions that were dropped; test saturation through public actions as well as shutdown.
- A --design run publishes through accept_plan, while --plan uses commit_plan → a publication check must cover both paths and older plan_link evidence; retained copies alone cannot prove a document was unpublished.
- Sharing a flush snapshot across runs → a later synchronous wait write can be absent from it; keep the shared stable reads and recheck the wait immediately before an idle nudge.
- Path.exists/is_file can suppress permission errors → ownership checks need explicit stat/read failure handling, and a closed agent session must not be mistaken for an archived run.
- A queue sentinel cannot interrupt a socket send already blocked in the kernel → bound the actual write at each forwarding hop, and keep idle select loops independent of that write deadline.
- A newly merged ownership reader can bypass a completeness-aware display → audit the rebased callers too; release carrier holds and locks need the same unreadable-record protection.
- A dangling record symlink fails stat like an absent file → observe the directory entry with lstat before reading, so a broken target reports an incomplete scan.
- A saved open pull request is evidence that a run is not yet a merged carrier → preserve that evidence when handling unknown ownership, or an unrelated held run can starve safe releases.
- A shared test fake that drops new reader arguments breaks every imported state and crash walk → forward the omission collector and scan options to the real reader instead of weakening those assertions.

## muster: remove run hold (2026-12-17)

- Building #389’s stop before its required two weeks without false alarms → an advisory check acquired a broad hold before its evidence existed; restore report-only checking and park #389.
- Three fix rounds where the hold caused its own failures → stop adding exceptions; Jason chose deletion, preserving the unmerged work on `fix/hold-escapes`.

- Removing a broad hold can also remove a useful existing critical section → retain the cleanup run lock across eligibility and archive, without any mismatch predicate, so recovery cannot restart a run between them.

## record-facts-only (PR #772, 2026-12-17)

- A CLI help or missing-config refusal does not execute a changed answer path → use the configured fixture-backed CLI walks before accepting a clean review verdict.

- A release answer may publish successfully before local completion → make the existing completion journal durable before acknowledgment; direct owners retain their existing request outcome before acknowledgment.
- Shared deployment identity includes branch as well as commit → update branch-specific test targets and exercise every caller, golden card and derived Full access row in the full suite.

- Pending answer projection before the existing state comparison can hide a real mismatch → retain advisory comparison precedence and project actor/reason together from the same snapshot.
- Completion can clear a request before the final run save → derive finishing activity from the existing completion journal as well as the request, with no extra saved flag.

- A canonical same-repository workflow URL can still name the wrong observed run → validate its numeric identity independently of its displayed check label.
- A URL endpoint substring can also be a repository name → match the endpoint after the canonical repository prefix.
- Invalid optional observation shapes can block the question before rendering unknowns → normalize their shape at the snapshot boundary too.
- A failed fake subprocess can make pytest print inherited environment values → give probes harmless environments before inducing failures.
- Not live fallback belongs to the merged carrier rather than a new debugger → plan and test that owner’s actual kernel moves, not only Root cause’s asking moves.


## record-it-dead-ends (PR #773, 2026-12-17)

- An invalid saved issue is not a valid publication destination → use the own-repository new-issue path at the shared publisher, including legacy frozen targets, and reject nonpositive issue numbers before launch.
- Counting only publication failures leaves local completion retrying forever → apply the existing failure records and TRIES cap around the whole fallback action, and derive both paths’ words through recording().
- A request’s selected facts may fail to save before a retry is counted → recognize the existing failure counter for projection and Recover instead of requiring the later publication record.

## background-agent-progress (PR #776, 2026-12-18)

- A design named a file for a working child from samples of finished children (pi's `_meta.json`) → that file is written only when the child ends; prove a "while it works" fact with a child that sleeps, before the design names the file.
- A forked Codex child's rollout file starts with a copy of its parent's lines (a second `session_meta`, then the parent's calls up to `spawn_agent`) → a reader of child files shows the parent's old calls under the child's name; drop a child call whose id the main file already gave.
- `json.loads` on a line of 200 000 `[` raises `RecursionError`, which is not a `ValueError` → a reader of agent-written lines that catches only `ValueError` stops; catch both.
- A reader of agent-written folders checked only that a file resolves inside the agent's sessions folder → a symlink to another session's file in the same folder passed, and its lines would show in this chat; compare the resolved path with the path itself (`resolve() == real / relative_to(root)`), so no link is followed at all.
- A child's id came from a file or folder name and went into an event id with no redaction → a name an agent chose is agent text; redact every string that leaves, ids too.
## pi-role-login (PR #774, 2026-12-18)

- A plan step said "after the `print(f\"--- {kind} exit ...\")` line" in a file where two functions have that line → the coder put the block in the wrong function and two live runs passed without the new check. Name the function and quote a line that is in it only once.
- muster: pi stops using a login's access token 5 minutes before it runs out, and a session entry with an empty `refresh` cannot renew → a minimum taken from omp (10 minutes) would have promised a role 5 minutes. Read the harness's own cut-off before you reuse another harness's number.
- muster: a new refusal at a session start (`write`) with no twin in the check before the card (`check_role`) → the run gets a card and a worktree, then blocks, on every start for a credential that can never pass. Put each start-time refusal in the early check too.
## relay-chat-slow-replay (2026-12-18)

- muster: a filter that runs on every stored event at each read (the relay watch redacted 20 MB of events on every connect, at about 1 MB a second, and 17 MB of it was tool output that Home never draws) → each page load and each reconnect emptied the chat and took 20 to 30 s to draw it again, so sent messages looked dropped. Before making slow work faster, check who reads its result: dropping what no reader draws took the replay from 20 s to 2 s. Measure a replay of a long real chat.
- A post that takes seconds with no change on the page reads as "not sent" → show the wait at the tap (`#posting` in `home/chat.js`), whatever the server's speed.
- muster: slow CPU work moved into the relay's process, first under its lock and then in a watcher's thread (redaction: 38 s for 1 MB of base64) → both stall a send, a hook and an answer, because Python runs one thread at a time; a hook gives up after 2 s. Keep such work in the reader's own process, and time the worst input before it goes anywhere requests wait.

## delivered-answer-lines (PR #785, 2026-12-18)

- A status list that keeps "the latest outcome per scope" where each standalone question is its own scope → the list grows by one entry with each answer for the life of the run; list only the outcomes that ask the person to act.

## ci-speed-and-flakes (2026-12-18)

- muster: a test that removes a request's file with no lock, while `bridge.poll` runs → poll's `decisions.update` (read, then write, under the lock) read it just before and writes it back, and the loop never ends (two CI runs on main cut off at 12 min) → a test removes a record under `decisions.locked`, as `decisions.save` does.
- muster: a test that counts open descriptors before and after a call → an earlier test's unreachable open files close when the collector happens to run inside the call, and the count drops (`assert 14 == 16`) → `gc.collect()` before the first count.

## forge-restart (PR #787, 2026-12-18)

- muster: a test that writes a live relay's registry file with `core.save_json` races the relay's own save (both use `<id>.json.tmp`, so one `os.replace` fails with FileNotFoundError) → to test what a reader does with a changed record, patch `relay.registry` in the test and leave the file alone
- muster: a Claude session that never had a message has no file, so `session/load` answers "Resource not found" → anything that ends and reloads a relay must start a new session for one with no message yet (the registry's `blank`); `turns` cannot say it, because it starts at 0 again after each restart. The fake agent loads any session, so only a probe with the real adapter found it
- muster: a relay's socket answers before its session is loaded → a command that reports a restart must wait for the load (`launch(settle=True)`), or it reports a dead agent as restarted
- muster: `muster serve` keeps the environment of the shell that started it and gives it to every agent → a new command that starts the server from an agent's shell must not pass on that session's own variables (`SESSION_VARS`)
- muster: a relay agent that reads `idle` can still have background work → a plan that ends idle agents must say what it does with that work (#788)

## multiplexer-adapters-2 (PR #792, 2026-12-18)

- Native workspace ID changes affect direct conflict cleanup as well as quiet cleanup → trace every remove_argv caller before replacing a path selector with an ID selector.
- A model-pinned worker returned without beginning implementation, and follow-up dispatch reported "aborted before dispatch" → check worker status and retry a fresh default-model worker on a clean worktree.
- Orca's visible agent list and process census can disagree across panes → aggregate matching counts cannot establish the absence of an agent in one missing pane; pass the native create reply locally for newly made shells.
- Orca 1.4.312 diagnostics memory reports sessionId (PTY ID), paneKey and login PID → verify the specific terminal's process tree to recover an empty shell even when another pane is live.
## web-home-client-app (PR #789, 2026-12-18)

- Home sorts repositories with `<`, which puts capital letters before small ones → a planned order in a test must follow that (`RC-Data-Tools` comes before `aaa`).
- A plan step gave an instruction and then withdrew it with "Instead" in the same step → delete the old instruction from the plan, so that a coder cannot follow both.
- Home got a second source of repositories, so one GitHub repository can be in its list two times (the person's checkout and muster's clone) → a new source needs a test with both copies, because each lookup by `nwo` must say which copy wins.
- A folder that exists is not a clone: `git rev-parse` in a plain folder inside a repository answers for the outer one → test for `.git` in the folder itself.

## web-home-client-app-2 (PR #790, 2026-12-18)

- A plan for `style-src 'self'` that looks for `style=` only in our own source misses the HTML a library writes → markdown-it puts `style="text-align:…"` on the cells of an aligned table, and the browser drops it with no error. Run each renderer on a sample before the plan lists the places.
- `viewport-fit=cover` in the page head holds at every width, but the plan put the side safe-area insets inside `@media(max-width:520px)` → a phone on its side (about 850 px wide) lost the clear space Safari gave it. Put side insets outside a width query.
- Headless Chrome reports each safe-area inset as 0, but DevTools has `Emulation.setSafeAreaInsetsOverride` → a check can set an inset; it is not only "write with care".
- A layout check that draws only some tabs passes on the same fault in the others (the Plan tab was still at 8 px) → draw each tab, and give each page a selector that must be there, or a 404 passes.

## web-home-client-app-3 (PR #793, 2026-12-18)

- Setting `url.port` to a number over 65535 does nothing and gives no error → an address made by "the same origin, port plus 2" can come back as the same origin, which removes the separation it was made for. Check the range before you set it.
- A plan that gives a page's link a new parameter named two callers; a third (the page a refused `POST /doc` draws) kept the old button → list each caller of the drawing function in the plan, the refusal pages too.
- A page that is opened by a link can be the first request after a server restart → it must read the engine before it says that something is gone.
- A layout rule that compares the boxes of a form's parts passed on the fault it was written for: a part squeezed to no height still draws its controls over the next part → ask `document.elementFromPoint` what a tap on each control hits, and run the rule once with the fix taken out.
- A width limit on a rule for low screens left out the larger phones (915 and 932 px held sideways) → a fault of height gets a rule on height only.
- `gh` prints hint lines on stderr, and a shell helper that merges stderr into stdout put them in the pull request's text → read a body with `2>/dev/null` before you write it back.
- A page that shows a result itself, and not through the app's one-time line, loses that result on a double tap: the browser draws only the last answer → the same form sent again while it runs must get the first one's result, not "busy".
- A page whose address carries a label must check the label against the known ones before it draws it as a title → `esc` stops code, not a false instruction.

## web-home-client-app-4 (PR #795, 2026-12-18)

- A dialog over a live page in one script → the unit tests and the layout check passed while a real Chrome showed stale filter text, lost focus, and a late answer that pulled the person back. Give the reviewer of such a task a headless Chrome with two repositories and delayed answers, and name these races in the task.
- `defaultValue` does not change a field the person touched → a plan that says "use defaultValue" must also say, for each move to another address, if the form is a new one (another key) or the same one.
- Tests that move from drawn HTML to JSON lose the facts of the drawing → when a page becomes data plus views, the plan lists for each old test where its fact goes: the JSON, the view, or both. Break the rule once to prove the new test.
- A form with a text box and two submit buttons → Enter in the box presses the first button, so a typed reason to deny allowed the command, on main too. The safe choice is the first button in the markup; CSS gives the order a person sees.
- A stream that says "changed" compares with its own first digest → what changed between the page's read and that digest is never said. The server says "changed" once when the digest exists.
## orca-delivery-models (PR #797, 2026-12-18)

- Orca CLI and runtime 1.4.312 both support `agent launch --surface terminal --model` for Codex, pi and omp → the adapter can pass the resolved model without constructing an agent command line. Using a disposable worktree of the muster-live scratch repo, each agent answered OK with its selected model: Codex 0.179.0 `gpt-6-luna` (session model and provider `openai`), pi and omp `openai-codex/gpt-6-luna` (assistant records show model and provider, API `openai-codex-responses`). The native worktree removal deleted the scratch branch. No-model and Claude launches were not rerun live; the adapter keeps their existing default and explicit model behavior. Retry and refusal behavior was checked against CLI help and the shell contract, without provoking a lost receipt.
## web-home-client-app-5 (PR #796, 2026-12-18)

- "Open once, then `fstat`" hangs on a named pipe, because `open` itself waits for a writer → open a path that a person gives with `O_NONBLOCK` beside `O_NOFOLLOW`, and test it with `os.mkfifo`.
- "The bytes go only into the request" was not enough: Claude's ACP adapter sends each earlier picture back on `session/load` → when a plan keeps data out of an event, also read what the real adapter replays (`sdk-to-acp.js`), because the fake agent replays only text.
- A new key in a request to a relay is ignored by a relay that started before it, which answers ok; relays stay up for days → a plan that adds a key to the socket request also adds a key to the registry file, and `relay.call` refuses when it is missing, as `track_version` does.
- A check that lists bad characters one range at a time missed direction marks, zero-width characters and lone surrogates → `str.isprintable()` is the whole list; check it before the text is put in a message.

## web-home-client-app-6 (PR #800, 2026-12-18)

- the plan said "a new chat id mounts a new chat" after Restart, but a relay that is restarted keeps its id → a plan that hangs a refresh on an id that changes must check, in the engine's own design, that the id does change
- the old page's stream had no first `changed`, so a change between the page's fetch and the stream's first digest was missed until the next one → a view that fetches and then opens a stream needs one `changed` at the first digest
- the plan's rules for a sent message had "ok" and "refused" but no "the answer was lost" → a rule set for a POST names three outcomes: it ran, it was refused, nobody knows
- a view that stays open through a server restart got a 404 from the stream before the data was loaded, and a browser never opens such an `EventSource` again → every stream needs its own try-again for a source that closed for good, and one shared wait so that it cannot loop (818 requests in 3 s without it)
- a hidden chat held a stream on every tab, and a browser gives `http://127.0.0.1` six connections → count the open streams of a page times three browser tabs before a view keeps one open while hidden
- the task reviews passed code whose faults only showed when two events crossed (a reconnect during a send, typing after a save) → a branch review of a live view lists pairs of events and runs each pair in a browser

## adapter-launch-conformance (PR #799, 2026-12-18)

- muster: Native readiness and an accepted prompt can precede missing turn receipts → require matching hook evidence before calling a live launch successful; keep uncertain sends unreplayed.
- muster: Orca native runtime cleanup needs the operator's CLI environment while probe agents need isolated state → keep those environments separate and register scratch credential removal before staging.

- muster: Orca CLI and runtime 1.4.312: `ORCA_LIVE=1 bash scripts/test-engine.sh tests/test_orca_live.py` recorded Codex plain and role startup, recovery, hooks and write boundaries; pi prompt delivery was not proved and the omp role probe was interrupted. #104 stays open for pi/omp delivery and the full Codex ensure path.
- muster: Herdr 0.9.5, pi 1.10.0 and omp 19.7.1: `HERDR_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_live.py` found pi under srt but could not prove ownership or recovery from native process information; omp role readiness was not detected. #105 stays open for safe wrapped role launch and recovery.
- Reviewer startup hit Codex's changed-hook trust prompt before reading its brief → restart only the affected read-only reviewer with the session-local hooks feature disabled; leave trust settings untouched.

## portable-track-binding (PR #801, 2026-12-18)

- muster: A session's ordinary event time cannot prove its current native binding: an unbound delayed event can advance it after a move. Save the validated binding's timestamp and process proof with the session and compare both before offering or executing its controls.
- muster: Herdr 0.9.5 with pi 1.10.0 and omp 19.7.1 in named disposable servers and empty agent homes: actual native owner proof bound worktree A, moved to B and returned to main; a synthetic session event lost ownership after each move. No agent hook, model turn or action delivery was exercised. Codex 0.179.0 briefly had an identified process but the owner was no longer provable at the first bind; no Codex move passed. Orca 1.4.312 with an empty agent home: pi 1.10.0 and omp 19.7.1 under an ordinary interactive shell passed actual native owner binding A → B → main with a synthetic event; Codex 0.179.0 was briefly identified but ownership could not be proved at the first bind. Direct-exec pi initially failed because native foreground contained both the login wrapper and its direct agent child in one pgid; after recognizing that exact layout, the same walk passed. Other foreground shells remain rejected. Actual agent hooks and action behavior remain unproved for all combinations. The named-server direct-exec smoke test passed separately.
- muster: A binding left by a replaced native process does not bind its successor. Save a newly validated unbound owner's process proof, and validate absence again under the binding lock before creating a run or recording its event; the old binding still prevents the old process from reclaiming the session.

- muster: Skipping the Track command when an explicit move enters an opted-out checkout leaves the old run attached. Release the same owner-addressed binding without creating a run in the destination.
- A separate Git directory can sit outside the main checkout, and even Git's worktree list can name that directory. The clearing step follows the actual return, so use the verified current checkout's top-level path instead of deriving it from Git metadata.

## web-home-client-app-7 (PR #802, 2026-12-18)

- The plan said "read where `relay.py` unlinks" the relay's registry record, but `serve.py` (`end`) unlinks it, a file the task did not name; the coder stopped at a helper that nothing called, with a test of the helper only → for a clean-up, grep the unlink while planning, name that file, and ask for a test that goes through the command that ends the thing.
- Code called by the relay's reader loop that writes a file can raise on a full disk, and that ends the chat → each new file write there returns "dropped" on `OSError`, with a test.
- A `muster serve` from before an update goes on ending relays with its old code → a file that a new relay makes must also be found and removed later by the new code, not only at the end of its own relay.

## tmux-adapter (PR #804, 2026-12-18)

- tmux -c expands format syntax, including a trailing #, and kill-server can leave a socket file → escape literal hashes in launch paths and establish absence using saved server identity and native errors.
- Native tmux origin options survive respawn and creation command lists are not transactional → persist intent before launch, verify origin and process incarnation after launch, refuse uncertain adoption rather than launch a duplicate.
- tmux display-message can emit blank fields after a pane disappears → use a single list-panes sample with server identity and a controlled fixture exit at the observed boundary; an empty response alone is not proof of loss.
- A native conditional tmux send can prove delivery of literal bytes but cannot establish a provider turn → retain delivery and role gates until native readiness and owning receipt evidence are available.
- Linux ps can truncate agent argv and lsof can truncate spaced socket paths → request wide process output and use matching Unix socket inodes and the full procfs path. A false native close condition can still exit zero → verify original pane absence before removing ownership records.
- tmux wait-for signals its waiting client, not an agent process in another pane → a report file and successful signal do not establish automatic dispatcher delivery, even when the approval prompt remains untouched.
- A shared-server tool address refusal can collapse native context, process ancestry and listener ownership failures into one exit → record allowlisted failing predicates before attempting a credential-backed dispatch, because mocked context cannot prove the actual remote tool environment.
- Matching native Codex tool context, exact app-server argv and ancestral PID still left the private Unix listener name absent from lsof → stop after the second address-capture failure; distinguish native socket name inspection from endpoint/argv identity, and compare process start samples in the same timezone.
- Codex 0.179.0 creates a requested Unix listen path as a symbolic link to a separate native socket, while lsof preserves the bound target’s literal name → verify resolved socket identity and original process incarnation without changing the conversation’s explicit endpoint. A credential-free listener can isolate this failure before another model-backed run.
- Direct native Codex TUI startup can have multiple foreground descendants even when the pane PID and executable match → the strict single-root ownership predicate refused at the actual invocation and later samples, so do not assume creation metadata establishes safe monitoring or close. Keep the check and evaluate a native remote worker mode separately.
- The native remote Codex TUI also had a transient extra foreground member at creation, then became a stable single-root client; guarded close left the shared app-server and independent client intact → require bounded proof of the same original pane before returning a child address, and distinguish TUI cleanup from remote conversation/turn lifetime.
- Remote Codex native turns inherited the app-server checkout even when the TUI process and tmux pane were in the worker checkout → use explicit native --cd and verify actual remote context after normal trust confirmation; a local cwd and launch acknowledgement alone cannot establish the remote worker’s checkout.
- The native trust dialog’s positive selected option and canonical target were proved, but the test also required an irrelevant alternate label → treat only exact selected action, target, native dialog and ownership as required; stop after two internal test-control failures without sending a key.
- The actual selected remote worker’s Full access turn finished and native checkout thread/list plus thread/read proved idle before and after guarded close → remote TUI exit leaves inactive history and shared client/server alive; do not infer terminal settlement from pane disappearance. When an isolated server stops with an active tool barrier, its native socket can remain; record the exact target before launch, verify owner absence and inode before removing an orphan.
- An actual original tool-approval prompt stayed unchanged after an exact worker queue and settled worker, but no operator resolved it within the authorized window → record held safety independently of post-resolution receipt. Read native settlement for the exact worker and complete checkout, including loaded aliases, and refuse uncertainty rather than treating the TUI exit as cancellation.
- Normal operator resolution of the held approval produced the exact automatic original receipt/ACK and settled worker, but the conditional complete settlement read separately refused despite a narrower native idle snapshot → preserve the checkout on the actual gate refusal, keep approval delivery evidence distinct from cleanup authorization, and do not infer the missing predicate from the narrower read.
- Comparing loaded native working directories only by root inode misses active work in real or symlinked descendants, and normalizing then forgetting the supplied checkout alias misses retargets → require canonical containment with path boundary, directory identity and original alias revalidation before authorizing cleanup.
- Codex can load additional native ephemeral idle conversations in the worker checkout without saved history or queue support → require two exact live idle/ephemeral identity and cwd reads for these additional unlisted threads; preserve worker terminal history and non-ephemeral evidence. The actual pre/post-close checks passed on the observed ephemeral shape.
- A complete native settlement read can refuse while a narrow worker snapshot reports idle → preserve fixed refusal-stage diagnostics across endpoint, client, loaded metadata and pagination boundaries; compare the actual failed invocation instead of assigning its cause from the successful subset.
- Native loaded-thread list contained an exact-checkout idle conversation missing from both saved-thread lists, so requiring saved membership alone refused valid-looking settlement → require its own complete native terminal turn pages and stable exact idle metadata, never infer history from metadata-only read’s empty turns.

## interactive-role-checks (PR #805, 2026-12-18)

- muster: An observation pause can raise EOF or interrupt during teardown → put cleanup in finally and test both exits.
- muster: A probe module is also imported through runpy from an isolated working directory → import test-only helpers inside the live entry point.
- muster: omp 19.7.1 encrypts new credential stores using the OS vault by default → configure the disposable role import and runtime consistently to carry only the short-lived credential without vault dependency; preserve operator store settings.
- muster: Herdr directly execs srt with node as the shell PID and the agent as a direct foreground child → check the exact wrapper, child identity, checkout and assigned name; native action acknowledgments are not necessarily JSON.
- muster: Herdr omp can report a stalled native prompt wait after the actual turn completes → settle uncertain delivery only from matching evidence of the original session.
- muster: A direct exec keeps the original shell PID across startup, but an interrupted controller may not save the child proof → persist and recheck the original empty-shell incarnation before exec; recover only the exact child, never replay an uncertain launch. Herdr clears a unique live name when an agent is replaced, so use that native target for a wrapped role prompt.

## web-home-client-app-8 (PR #803, 2026-12-18)

- An address that answers from a list Home read earlier → the first thing an agent makes can be 404 until the next read; plan the second try in the client with the route, not after it.
- A flex row squeezed on a phone wraps its text and nothing reaches outside → a layout rule for sideways overflow passes; hold the row's height too.
- markdown-it splits `dir/_x_.png` into emphasis before a core rule sees it → a rule on single text tokens misses the path; match on the inline token's words joined into one string.
- A relay and a terminal chat send the same kind of event with other fields (`said` with `images`, or with the paths in its text) → a drawing test fed with hand-made events passes while the real chat is wrong; take the test's event from the engine's own reader.
- A message matched by its words alone → two messages with no words are the same message; match on what each one has.
- The relay's `slim` cuts tool events before Home sees them → a test that feeds Home the uncut event proves nothing; look at `slim` before reading a new field.

## p2-a-picture-of-8-to-10-mib-sent-from-a (PR #807, 2026-12-18)

- muster: one size constant held two limits, a picture a person sends to a model and a picture the agent made that is only shown → a lower limit in web Home alone left the command line with the old one. A limit that comes from the model's API is its own constant (`MAX_SENT` in `muster/pictures.py`), and each surface that sends is held to it.

## harness-messaging (PR #808, 2026-12-19)

- muster: A Codex queue can return success and the original shared-server thread can record a receipt while its assistant acknowledgement is missing → require independently matching receipt, acknowledgement and native completed turn for delivery credit.
- muster: Replacing a Codex TUI in a pane leaves its shared-server thread addressable in the observed control → check the desired conversation lifecycle before treating a stale terminal address as refused.
- muster: A probe counted serialized transcript substrings instead of actual response items → require exact role-specific event content and native turn order; an acknowledgement in the sent report cannot be credited as independent proof.
- muster: A real queue send left a visible Codex permission dialog unchanged and produced a receipt after the operator resolved it → preserve the ordinary operator interaction, and keep receipt and completion evidence separate from tool acceptance.
- muster: A scratch socket path derived from pytest's temporary folder exceeded macOS Unix socket length → use a private short temporary directory and register cleanup before spawning the server.

- muster: The native omp mesh routes by PID within a daemon-wide room regardless of project → prove a private daemon endpoint and original process/session binding before discovery or send.
- muster: Exact hook receipts may coexist with a missing distinct response → retain input acceptance, session-matching Stop and response as separate evidence, and stop the measured control after its two failures.
- muster: An external controller can reattach to a private Codex thread or interrupt an active interactive TUI on the same server → retain the exact thread and process identity, and do not transfer that result to an embedded daemonless process or Home ownership.

- muster: A group leader can exit while a descendant ignores SIGTERM → verify termination of the owned private process group and private socket server before deleting scratch credentials.
- muster: An evidence coverage check that matches only a kind or outcome can accept a controller result in place of a native peer operation → bind direction, execution mode, native transport and successful acceptance evidence, with mutation checks.
- muster: Native RPC JSON decoding and assertion rewriting can expose raw provider diagnostics on mismatch → fail with a sanitized message without raw exception or comparison values.


## orca-startup (PR #809, 2026-12-19)

- muster: The private startup file with the complete frozen envelope passed automatic delivery, challenge response, matching hooks and sandbox boundaries in a normal role and in lost-result recovery probes; a repeated normal role ensure returned delivery-unknown after one send. Plain normal and recovery both passed twice. The gate remains blocked for automatic role startup; no payload threshold was inferred or retried. Plain pi readiness remains open.
- muster: An isolated agent HOME also redirects the native Orca CLI to a nonexistent runtime → restore the operator HOME for native scratch cleanup. The initial four startup cases passed their evidence checks but failed teardown. Exact scratch branch cleanup and a second run with corrected cleanup removed the disposable worktrees.
- muster: A failed normal ensure skipped observation and erased the distinction between withheld submission, rejected identity and late receipt → capture actual native send and delivery-decision evidence before observing the same attempt within its existing deadline, and preserve the first failure.
- muster: A late exact receipt can arrive after an empty read while the original accepted input is still within its submission window → wait only inside the remaining monotonic budget with ownership and conflict checks. The amended live gate stopped three cases during tab setup before any send; this does not establish a delivery failure.
- muster: A single instrumented four-case gate passed after intermittent native tab Unknown failures → it establishes all four startup paths in that run, while the tab failure cause remains unobserved; keep the diagnostic on the test only.
- muster: A pre-grant observation of the fresh-shell predicate occurs earlier than the existing take_agent observation → distinguish an added opportunity for native visibility uncertainty from a proven regression; preserve guard evidence and record the intermittent failure. An exact receipt can settle explicit recovery despite a conflict that blocked the bounded wait → review recovery policy separately (#810).

## Plain pi on Orca (PR #812, 2026-12-19)

- A project trust dialog returns readiness before the first prompt → keep the original terminal, profile and saved launch alive while the operator chooses session-only trust. Recheck identity and ownership, then recover from disk. Starting over with a fresh profile asks for trust again.

## research-external-prior-art-before-choos (PR #814, 2026-12-19)

- A standard under `engine/prompts/standards/` has engine tests that read its words (`tests/test_prompts.py` finds the design sections by their first bold name) → a plan that changes a standard names `bash scripts/test-engine.sh tests/test_prompts.py` in its Verify, not only the hook tests.

## tmux-harness-parity (PR #815, 2026-12-19)

- A probe that needs a Claude permission or inbound dialog approved → an agent may not approve it, so only the decline path gets evidence; plan the pass condition on a decline, or plan a person for that step.
- A scratch clone under the temporary folder raises Claude's folder trust dialog → use an empty folder inside a checkout that is already trusted.
- muster: tmux 3.8a refuses a command over about 16 KB → a brief goes through the private start file and becomes the agent's argument there, never part of the tmux command.
- Starting omp for a live probe ran the operator's own auto-update (19.7.1 to 19.8.6) → write the version that ran in each row, and turn the update check off in a fixture where the harness has a switch for it.
- omp `/reload` keeps the session and its extensions, and omp draws a running clock beside an open dialog → a revoke case must use `/new`, and a byte-identical pane check needs that clock hidden.
- Ask for a human choice in a dialog inside a long run → with nobody there it blocked the whole build for two hours; start all other work first and keep a safe default.
- tmux pair runs: a Claude dispatcher reads a report inside its running turn and draws it above an open dialog → "a new turn after the first" and "byte-identical pane" cannot pass for Claude, whatever the sender does.
- An ownership check right after an agent starts sees its short-lived children → poll the unchanged strict check for a few seconds; do not read one sample as a refusal.
- muster: tmux live runs proved plain delivery for all four kinds and the role for claude, pi and omp; the Codex role (until tmux-codex-role below) and the queue have no pass row → `PROVEN` lists only rows with a pass, and the first prompt is the start argument because typed input could answer a dialog.
- tmux pair rows: seven of the eight pairs with a pi or omp dispatcher passed all nine cases → enable a pair only from its rows, and write a first failure in the row's `reason`. A Codex dispatcher was not run then (trust dialog); #817 ran it.
- A live runner that reads an exit code from an agent's free text → it missed Codex's bare `17` and cost a working pair; a failed case's reader gets a look after the first failure, before the second attempt.
- A report line that demands `suite <N> OK` → a worker with failing tests cannot tell the truth and reads the refusal as a dead dispatcher; a fixed line shape needs a form for each bad result, and its own message for a wrong shape.
- A message that an extension sends into a pi session reaches the model as the person's words → put a label line first that says who sent it and that it approves nothing.
- An evidence row's `reason` held the word "runner", which is the user name on CI → the gate test refused it there and passed on the Mac; write "test script" in a row.

## codex-dispatcher-pairs (PR #817, 2026-12-20)

- A check that accepts one exact command line blocked every live test of that path → accept the options that cannot change what the check proves (here `-c` before `--listen`), and keep each other option refused.
- One pass rule for four harnesses failed Claude for doing its native thing → write down how each harness delivers before the pass rule, and let the owner choose an exception for one harness.
- A cheap model that must spell a slug backward misses some answers although every report arrived once → when a live case fails, read the session file before you blame the delivery; the row stays a fail.
- A stand-in operator may only decline a Claude dialog → Claude then often explains the declined command beside its ACK, so an exact ACK after a decline is a weak test of delivery.

## tmux-codex-role (PR #820, 2026-12-20)

- muster: a walled Codex (0.179.0) keeps a child `codex --codex-run-as-fs-helper` for its whole session, which a Codex with no wall does not start → a check that counts processes by program name sees two agents; print the whole process tree in a live test that fails on ownership, or the cause stays unknown.
- muster: `-k codex` in `tests/test_tmux_live.py` also picks the pi and omp cases, whose model name holds "codex" → name the exact test id, or a live run costs three agents.
- muster: `runs(argv, kind)` is also true for a sandbox or interpreter wrapper → an exception that says "a child of the agent" compares the program name itself, and its test has a wrapper as the parent.
## tmux-pair-reruns (PR #818, 2026-12-20)

- Four live pair cases failed twice. In three of them the cheap dispatcher model gave no exact ACK (a misspelling, added words, or no answer); in the fourth the worker mistyped the command once and the test's own reader missed an exit code once. All four passed at once with a sonnet-class dispatcher and the repaired reader → when a pass rule needs an exact answer from a model, choose a model that can give it before the two attempts are used.

## muster: agent-inbox (2026-12-20)

- omp's `sendUserMessage` promise resolves only when the turn ends → the reader never awaits it; it answers `ok` once the call was made without throwing.
- A Unix socket fails inside a role's wall (`EPERM`), and a file inbox works → a role reads `IN` (read-only, outside the writes) and writes `OUT` in its cache; no socket, no wall exception.
- A poll loop that rereads `IN` answers the same command twice after a reload or a slow pass → an in-memory taken set (names added before the first `await`), a skip when `OUT/<id>.json` already exists, and a 30 s stale rule that never answers an old command.
- A reader that keeps its `MUSTER_INBOX` and `MUSTER_OUTBOX` in the environment lets a child pi open a second reader on the same folders → the reader deletes both from `process.env` after it opens.
- `ready.json` has `"started": null` inside a role, because the wall refuses `ps` → the sender checks only that the pid is alive there; a plain session also checks the start text.
- `/tmp` is a link to `/private/tmp` on a Mac and the extension reports the real path → compare paths after `realpath`, and keep no `/private/` path in a gate row.
- A human start whose text is `/skill:<name>` is not expanded by pi or omp → the model sees the raw text and reads the skill itself; a name the harness lacks gets no skill.
- The wall attacks (create in `IN`, rename `IN`, swap the run's `inbox-N`, write outside the writes) all failed after every operation in four live sessions → keep them in the live test, run after each operation, not once at the start.
- A plan named `ps` for a process inside the role wall, and the wall refuses it → run each command of a contract inside the real wall before the plan is fixed, not only the transport.
- One shared contract test took the module as a parameter and still built every reader from the first module, so the second copy was never tested → break the second copy on purpose once, and see its test fail.
- Each side had a stand-in for the other, and the real sender refused the real reader's address (`/tmp` is a link) → one test must join the real sender and the real reader.
- The plan listed the engine's callers and missed two that also typed: a send-back to a Full access run and the coordinate skill's own commands → for "no typed input", search the skills and the docs too, not only the code.
- A role writes the cache of its whole run, so an early session can leave files where a later one looks → clear a new session's folder before its first start.

## cleanup-idle-sandboxed-codex (issue #819, 2026-12-20)

- muster: the file helper was not Codex's only child: after its first tool call Codex 0.179.0 also keeps `codex-code-mode-host` open, with or without a wall, and it was still there after 4 idle minutes → prove a "this agent is idle" check live after a turn that used a tool, not only on a fresh agent (#821).
- muster: Codex's JavaScript cell can outlive its turn, but Codex 0.179.0 runs the commands it asks for only in a turn → a process that stays open is no proof of work; test it with a delayed command, and run the same command with the turn open as the control.
- muster: a Codex sub-agent works on after the main turn ended while Herdr, the Herdr app and Orca all say done or idle, with no process of its own → "the agent is idle" covers one conversation; test an idle check with a sub-agent too.

## agent-inbox-claude (PR #826, 2026-12-20)

- A plan that adds a second Claude Code hooks module to a plugin → Claude Code 2.1.353 refuses it (one module per plugin, one unmatched hook per event); plan one entry module (`hooks/forge.js`) that imports the parts and registers each shared event once.
- A plan that moves a kind from typed delivery to the inbox → every fake world that starts that kind by default (fake_herdr, fake_orca, fake_herdr_core, test_runs.machine) breaks (1,650 tests for claude); plan the fake-world inbox stand-in as its own task before the flip.
- `$.prompt.submit` refuses a text that begins with `/` ("would run a command as the user") → a person's `/name` from Home goes through `$.command.run`, and only while the agent is idle.
- A `$.prompt.submit` with `wait: false` resolves only when the turn ends → never await a submit in a poll pass; answer after a short race and let the call run on.
- A mod's `session.start` does not fire again after `/clear`, and the session id changes → read `$.session.id()` at each use (the live run saw `ready.json` take the new id).
- The classic `UserPromptSubmit` hook gets the bare text of a framed `$.prompt.submit` (not "The <plugin> plugin sent a message: ...") → a check of the prompt hook compares the bare text.
- Claude's trust dialog for a scratch git folder under `/tmp` ("Trust this folder?" or "Trust this repository?") has "No, exit" as its first choice → a live test that may trust its own folder moves the selection down before Enter; Enter alone ends the session.
- A role started with `--setting-sources ""` loads no project skill, so a person's `/skill` there fails → a live proof of a command in a role brings its skill in a plugin folder of the test's own.
- haiku ran "sleep 20" in the background unless told otherwise, and the finished background command started a turn of its own later → a live test that needs a busy turn says "in the foreground", or a later case meets a turn it did not start.
- A link planted at `ready.json.tmp` in a fresh Claude role's outbox kept the unwalled reader from opening → a new role session's outbox is emptied before its settings are written, for every kind whose reader writes there.
- A system prompt section that a hooks module adds after the session's first prompt did not reach the model (it quoted the section only when the reader opened before the first prompt) → decide a section before the first prompt, or expect it only after `/clear` or a compaction.
- Claude draws a message that waits behind an open permission dialog above that dialog, and the running tool's clock counts → a whole-pane equality check during a Claude dialog fails by the inbox too; compare from the dialog's top rule down, or choose another rule.
- An inbox reader that answers only after a turn starts keeps its taken set in memory → a plugin reload in that window delivers the prompt again; mark a command taken in OUT before delivering it.

## codex-server-client (PR #829, 2026-12-20)

- muster: a Codex app-server with the role's wall and a `codex --remote` TUI with Full access flags → the wall was off for the thread: the TUI's own flags override the server's. The TUI alone with the wall held, and the wall on both held → stage 3b puts the wall flags on the TUI always, and on the server too.
- muster: under `--remote` the app-server runs the hooks, not the TUI (every hook command's parent pid was the server's) → a check of a hook's parent process expects the server's pid.
- muster: "Hooks need review" opened at the start of every role session with `--remote`, and not in a Full access one, so the hooks of a role with a server were never seen to run → stage 3b must settle this dialog before a role depends on its hooks.
- muster: `kill -9` of a Codex app-server left the listen link and the real socket file too (not a dangling link, as the plan said) → a path that exists is no live server; connect and check the pid and start time. The client then answers "no live agent at this inbox".
- muster: the TUI reconnected by itself to a new server at the same path and loaded its old thread there, about 1 s later → the thread id outlives the server; a check right after a server start sees "not loaded", so wait for the TUI before the first message, and record the new pid and start.
- muster: Codex 0.179.0 loads two threads after the first prompt of one TUI → `thread/loaded/list` does not say which one the person sees; take the thread id from the session's own hooks or rollout.
- muster: a second client that asks for the pending approvals (`thread/resume`) and leaves without an answer did not end the approval or its dialog → reading a pending approval by `thread/resume` is safe. A first command approval carries no `approvalId` key at all, so its id is `itemId`.
- muster: `thread/queue/add` works in 0.179.0 though the schema file does not list it; a text queued so, before an interrupt, waited until a later turn had ended → a live test with a queued text drains the queue before it counts replies.
- muster: the client needs the new package `websockets` → an installed muster gets it by `forge update` or `uv tool install --editable engine --reinstall`; do that before stage 3b imports the client, or every command that imports it fails.
- `websockets` 17.4 matched the plan's reading of its source in every name and argument → reading the installed package's source at plan time saved a fix round.
- A live check that a model "never answers PERSON" failed because the person's own message may get that answer → tie each reply to the message before it, then judge only the replies to the messages under test.
- A wall probe that counts any failure as "held" also passes when `curl` or `python3` is missing → require the wall's own error text, and run a control that gets through.
- A text with a lone surrogate passed the length check and then raised from `encode()` in some operations and not in others → check that a text is whole characters once, where every operation reads it, before any connection.
## direct-start-herdr-app (PR #828, 2026-12-20)

- `hc run` shows no foreground for about 1 s after the terminal is made → a start check waits through a missing foreground and never reads it as "no agent".
- While the wrapper zsh reads its rc files the foreground is the wrapper itself, with the script in its argv → treat that as still starting, never as an agent that exited; `session` answers unknown and `quiet` raises NotReady.
- `hc(*args)` puts `--json` last, and after a `--` it reached the program → build an `hc run` that has an argv by hand, with `--json` before the `--`.
- A pane name was saved before its terminal existed, so recovery took the early return and skipped the step that labels the terminal → when a start moves to a later step, walk each recovery path that the earlier step did as a side effect.
- The second lookup by name in `take_agent` found the pane's own booting agent and refused the launch → on a multiplexer whose terminal already exists, skip the lookup that guards a new one.
- A test that compared whole environments printed the person's secret values on its first failure → compare, then report key names only; keep a dump at mode 0600 and remove it before anything that can fail.
- SIGKILL of the terminal's process does not finish an `hc` terminal made with `--keep`: it comes back live as a shell → `hc kill` finishes a terminal in a test.
- A simulated shell line ran the system `PATH` first after a login shell's `path_helper`, and `SHLVL` differed because `zsh -lic` execs its last command → a simulation puts the stand-ins first on `PATH` in the home's `.zprofile` and leaves `SHLVL` out of the comparison.
- Accepting Claude's trust dialog in a live test writes to the person's config → leave the agent at the dialog when the assertion holds there.
- A removal by name of a finished terminal took any workspace's one, because the workspace check saw only live terminals → a removal checks the label of the exact thing it removes, live or finished.
- `hc get` also has no foreground for a moment while an agent exits (a live run failed on it) → a reader of `foreground` never indexes it, in a test too.

## direct-start-herdr (PR #830, 2026-12-20)

- A typed role start ran under a middle `zsh -f`, which sets LOGNAME itself, so the plan's "equal but for PWD, OLDPWD, SHLVL and _" could not pass → before a plan states that two starts give equal environments, run both and list the names that differ.
- The plan changed which process is the pane's own (the wrapper, no longer the srt line) but left one identity check on the old process → when a process tree gains a level, walk every line that compares a pid or an identity.
- A Stop that starts to look something up can fail where it returned at once before: `herdr pane list --workspace <gone>` answers `workspace_not_found` → for each new lookup in a stop or cleanup path, ask what it answers when the thing is already gone.
- A fake world's "agent gone" that only drops the agent leaves the start wrapper running, so two tests waited out the 120 s start → model an exit as what the real process tree does next.
- A live record said "every assertion holds with it `blocked`" while the test printed a wrong key and asserted no status → read a live test's printed values against its record before you take the record.
- `assert "PATH" in env` prints the whole environment when it fails, though the comparison after it prints names only → reduce every check on an environment to a bool or to names before the assert.
- After a stop and start of a herdr session, a `layout.apply` pane comes back with its label and with no agent: herdr does not run the pane's command again, and keeps neither its argv nor its env pairs in the session's files → a recovery after a herdr restart finds the pane by its label at a shell and makes it again.
- While an agent exits, the pane's foreground passes through `stty` and `path_helper` before the login shell settles → wait for the pane's own shell; never judge one reading.
- A live case passed in one run and failed in the next: after an agent exits, its login shell looks like other work for a second or two (`stty`, `path_helper`, a second `zsh`, an old agent record), and herdr leaves the key `foreground_processes` out for a moment. A fix for the one shape first seen did not hold → repeat a live start-again case many times (24 here), keep each failure's text, and give the whole judgement a settle time instead of naming shapes.
- `starting` matched one argv element, but herdr may give only a command line, which is then split into words → match a script in the joined line.
- A skill block that replaces a terminal had no check that the terminal is empty, so a second run would have stopped a live agent → a block that stops something first proves what is in it, and each step runs only after the one before passed.

## codex-by-server (PR #832, 2026-12-21)

- muster: the plan took the command of Codex's PermissionRequest hook and the command of its server for one string, and every unit test used one string for both. Live, the server holds the whole shell line (`/bin/zsh -lc '…'`) and the hook only the script, so each Approve would have been refused → when two sources name one thing, read both live once before a check compares them, and give the test's stand-in each source's own shape.
- muster: a server killed with SIGKILL stayed in `ps` as `<defunct>` with its start time, because the Codex screen does not reap it → "same pid and same start time" does not prove that a child of a live process still runs; look at its command line too.
- muster: the plan's live case used `approval_policy="untrusted"`, which Codex 0.179.0 refuses at start → run each config value a plan names once against the installed version.
- muster: the plan gave `hooks/track.sh` as the hook command of an engine launch, but the engine passes its own event names (`prompt`), and its panes set `MUSTER_PANE`, at which the script leaves → when a rig joins two hook systems, check the event names and the variables each one stops at.
- muster: macOS's TMPDIR is too long for a Codex socket (104 bytes), so tests that made their socket folder there failed → a test makes its socket folder directly in `/tmp`, as `relay.sockets()` does.
- muster: a second start of one launch uses the same socket path, and the first server removes the link at that path as it ends, which could be the new server's → end the old server, wait until it is gone, and forget its pid before the new one starts.
- muster: a person who resumes a session by hand has no server, but the session file still named the old one → an event that names no server drops the saved address, so the message goes by `codex queue`.
- muster: a sibling launch that is still starting has a prompt receipt before its record names its session, so its thread looked like a newer thread of this launch → compare a receipt's text with the briefs of the other launches too, not only their sessions.
- muster: when the brief became the start argument, 11 older tests waited for a receipt that their fake world gave only for a sent prompt → a fake world gives every evidence the real start gives, in the same change that moves the evidence.
- muster: "the start failed" was read as "the brief reached nobody", but a program can take its brief and then exit → before a start is forgotten so it can run again, read the receipts of that start.
- muster: "the hook named no server" was read as "there is no server", but one failed `ps` in the hook gives the same event → drop a saved address only on proof that the process it names is gone.

## remove-typed-input-engine (PR #834, 2026-12-21)

- muster: deleting the tests of a typed route also deleted the only tests of paths that stay (the relay branches of `track.reply` and `decisions._send`, the Orca startup file and the role wall live proofs); each task's reviewer found it, the suite did not → before a test of a deleted route goes, name what else it holds, and move that to a test of its own first.
- muster: the plan named a grep and its expected hits before each deletion, and no unexpected caller turned up in five tasks; only `HC_SENT` still had a reader and stayed → give every deletion step its grep and its expected answer.
- muster: a session file with no agent name is bound as claude (`core.kind_of`'s default), so a waiting send-back ended as "replaced" when the same session named pi → when a wait must survive a record that fills in later, leave the filled-in field out of the identity check.
- muster: the docs, the coordinate skill and the comments still said "typed" after the code stopped → search skills, docs and comments for the old route in the same task as the code, by the old words (`grep -nF`), and leave a person's typing, Orca's start line and history.
- muster: new tests that were made in the same pass as the deletions were never seen red → write the one that holds the new rule first, run it, then delete.
- muster: the herdr analysis start (`muster analysis-start`, a tab whose own program is Claude) is shown by unit tests with the fake herdr world, not live → run it live once before relying on it; herdr can hand a closed workspace's id to another, so the start checks the workspace first.
- muster: a request's text to the person (`adhoc.blocked_request`) still said that muster types the answer into the pane, though the docstrings above and below it were corrected; the grep looked for `typed`, not `types it` → search for each form of the verb (type, types, typed, press, presses), and in strings that a person reads too.

## herdr-start-helper (PR #835, 2026-12-21)

- A live probe recorded an agent's version from the probe's own shell → `hc run` had started another install of pi (1.5.0, not 1.10.0), because the app's PATH and a login shell's PATH differ. Read the version from the agent's own screen, or start it by its full path.
- `hc wait --children all` right after `hc run` → it returned "idle" for agents that had not begun their first turn, so half-made reports were read. Wait for the report's own END OF REVIEW line, not for idle.

## codex-server-start-forge (PR #831, 2026-12-21)

- Codex trusts a plugin's hooks by the plugin's content, so each forge release opened "Hooks need review" in every Codex that forge started, and its first prompt waited there (28 live cases) → a Codex started by forge gets `--dangerously-bypass-hook-trust` (the human's decision); one started by hand still asks.
- With `--remote`, `--cd` makes Codex ask for folder trust in a linked worktree of a trusted repository, though the same start in that folder without `--cd` does not → start the pane in the folder and leave `--cd` out.
- A dead dispatcher's address gave "outcome uncertain", because `ps` exits 1 for a missing process and that error was read as a failed send → catch the errors of the check before a send apart from those of the send; only the send can be uncertain. The unit tests gave the check a ready answer, so only the live replacement case showed it.
- Plugin hooks do run under the start helper's own server: `UserPromptSubmit`, `PostToolUse` and `Stop` were seen in the Herdr app and in herdr, each with the `codex` key (socket, pid, start time).
- Codex runs its hooks through a login shell, which puts the system folders first in `PATH` → a test's stand-in program needs a `ZDOTDIR` with a `.zprofile` that puts it first again; an inherited `PATH` is not enough, and the log stays empty with no error.
- A Codex dispatcher told to "wait" called its own sleep tool for 12 hours, and a queued report waits until the turn ends → tell a dispatcher to end its turn.
- `hc ls` and `herdr agent get` both show `codex` for a Codex behind the start helper.
- In the Herdr app the Codex screen is the terminal's own program, so its server ends with it. In a herdr pane the shell stays, and so does the server, with parent pid 1: a report to it was refused with "the Codex of this address has ended", and the next start of the helper ended it and removed its folder.
- A server that ends with its pane leaves its empty `/tmp/fcx.*` folder with the log until the system cleans `/tmp`.
- Orca refused `path:<this worktree>` with `selector_not_found`, because Orca did not make the worktree → a live Orca proof needs a worktree that Orca knows; plan it with one.
- A report whose send command had run but printed bytes that are no text was called "refused" (`UnicodeDecodeError` is a `ValueError`), found by the branch review → after a send has started, each error is "uncertain"; map errors where the send is, not in a wide `except` around it.
- `test_stop_group_kills_remaining_owned_descendant` failed once in a full parallel run with live agents beside it, and passed 8 of 8 times alone → a kill-and-look test can meet a killed process that is not reaped yet when the machine is busy.
- A small model copied a command with nested quoting wrong → give a test agent a command that is quoted only once.

## remove-typed-input (PR #836, 2026-12-21)

- herdr named a Codex that `herdr-start` started with forge's wrapper argv and `codex-start.sh` `codex` (`.result.agent.agent`) at once, with no dialog (no "Hooks need review", no folder trust; the screen showed "5 warnings", not opened) → `layout.apply` with the wrapper is a sound way to start a Codex on herdr.
- The process tree was `/bin/zsh -lic "$@"` → `codex --remote unix:///tmp/fcx.…/s --dangerously-bypass-hook-trust …` (the flag once, no `--no-daemon`) → `codex app-server --listen unix:///tmp/fcx.…/s`, the screen's child in its group → `harness.py address codex` named that server and `harness.py report` reached it with nothing typed.
- A pane that `layout.apply` made had herdr's own variables: the names set were HERDR_ENV, HERDR_PANE_ID, HERDR_TAB_ID and HERDR_WORKSPACE_ID, and the agent's own `herdr agent get "$HERDR_PANE_ID"` named itself → `herdr-start` needs no `env`; an agent started so sees the multiplexer.
- First dispatcher case: a dispatcher told "Then wait." kept one turn open for over 8 minutes while its worker's report sat queued, and no ACK came → a queued report waits for the turn to end (as the 3b-forge finding says); tell a test dispatcher to end its turn with one word. With that prompt the second case passed: the worker printed `report queued; receipt unconfirmed`, the report arrived once as a new turn, and the dispatcher answered `ACK-c3xf-done`.
- Closing the dispatcher and worker tabs (`herdr tab close <tab_id>`, the id read with `herdr agent get <pane>`) ended their app-servers; only the empty `/tmp/fcx.*` folders stayed, and were removed by hand.
- Orca (1.4.316): multiplexers/orca.md's Codex line started the screen with the app-server as its child, but `harness.py address codex` refused with "ancestor arguments unavailable". The walk read every ancestor's arguments, and the tree there is `login` (owned by root) → `/bin/zsh -l` → codex; macOS refuses another user's process arguments → `codex_address` reads the owner with `ps -A -o pid=,ppid=,uid=` and skips an ancestor of another user without reading it (an own-uid ancestor that cannot be read still refuses); live-test an address in each multiplexer's own process tree, because a fake tree in a unit test has no root-owned ancestor. Live after the fix (commit "A Codex in an Orca terminal can give its return address"): the same line started the screen, `address codex` wrote one address for the app-server (`unix:///tmp/fcx.…/s`), `report` printed `report queued; receipt unconfirmed`, and the screen showed `ACK-c3xf-done`; closing the terminal ended the app-server.
- Plan C's probes, each kind started with its first prompt as the start argument: claude=pass, pi=pass, omp=pass (the `- Stage 3c-forge T3 ` line), so no kind types a first prompt.
- The census of typed commands in `engine/muster` left `orca.start_agent`'s start line and launcher's two step-name tuples, so no candidate was kept; the earlier kept names are in the deviation lines of T4 and T6.
- The run left 5 new Codex thread files under `~/.codex/sessions`; `~/.codex` was not changed otherwise.
- The first test of the skipped root ancestor passed with the fix taken out, because its fake answered for that ancestor without being asked to refuse → make the fake fail as the real call does, then take the fix out once and see the test fail.
- The typed-lines check named the commands seen in use, so `tmux paste-buffer` and `orca terminal split --command` passed it → take the pattern from each multiplexer's `--help` list, not from the lines that exist.

## scrub-typed-input (PR #840, 2026-12-21)

- A plan's list of line-number citations written from a search misses the ends of ranges (`479-480, 503-504` was listed as `479`) → check a renumbering with a script that compares the text of each old line with the text of its new line, ranges included.
- A plan's Verify `! grep -rn "<old name>" engine/tests` also reads `__pycache__` and fails on an old `.pyc` after a correct rename → use `git grep` for "the old name is gone".

## readme-rewrite (PR #841, 2026-12-21)

- A rewrite brief that lists the strings a test holds → the writer changed only a few words around them (`docs/surfaces.md`) and stale facts stayed. Say in the brief that everything outside those strings must be restated and checked, and name the paragraphs.
- A present document used as the source for a rewrite → its false statements come along (which multiplexers take a pi or omp role, who draws the Track page, how long a permission request waits). A review of prose must compare each statement with the code, not with the old text.
- A short true sentence about a safeguard ("backs up unsaved work first", "lets these logins open web Home") → a person relies on more than the code gives. Name what the safeguard leaves out in the same place (files git ignores; a login can also answer a merge).
- A Mermaid node id that is a reserved word (`call`) → the diagram counts and reads well in review but does not draw. Draw each block before the pull request is ready.

## split-show (PR #842, 2026-12-21)

- A part of the installer that is "old" on every check, by design → `--check` could never exit 0 on a complete machine. When a part gets a new kind of end state, walk every reader of the state (`work`, `settled`, `--check`), not only the one the plan names.
- A folder leaves the plugin payload, and `forge update` compares payload folders by a list → the updater that is running still has the old list, so the first update after the release says that a good Codex plugin differs and exits 1. The second run passes. Say so in the pull request and at the release.
- A script retires an old link, but the installer runs that script only when its check says missing → the check must look for the old link too, or the retirement never runs on a machine that is otherwise done.

## muster: uv-certs-in-the-wall (2026-12-21)

- A tool inside the wall gets a new version from Homebrew, and the new version asks a macOS service that the wall does not reach (uv 0.14: trustd, for certificates) → every sandboxed launch fails at `role_prepare` with an error that names the server, not the wall (`invalid peer certificate: OSStatus -26276`). Reproduce the one command inside `srt` with the run's own `prepare.srt.json` before you look at the network. Prefer a setting of the tool (`UV_TLS_CA_STORE=bundled` in `sandbox.env`) over a new Mach service in the wall.

## activate-card-legible (PR #845, 2026-12-21)

- A plan's "Do not change" list named a test file that asserts the engine's fresh output beside its stored samples → the task's own Verify could not pass; grep each protected test for assertions on what the changed function returns before listing it.
- A renderer meant to keep a command's words was checked with `*`, `_` and `#` only → markdown-it's `escape`, `entity` and `strikethrough` rules still took `\`, `&copy;` and `~~` away. List a renderer's rules and decide each one, not only the characters you thought of.
- A card that starts to draw fenced code gets a `pre` as wide as its longest line → a flex column with `flex-wrap:wrap` takes that width and the page scrolls sideways on a phone. Seed the layout check with a long fenced line whenever a place starts to draw markdown.
- One regex that steps over code and finds labels grew a new edge with each review round (fence, list fence, CRLF, a label in mid-line) → hide the code first in a small line scan with positions kept, then match labels in what is left. Time each pattern on 100,000 spaces: `[ \t]*` before `.*` took 5 s.
- A rewrite of "this line is the pull request's address" by its shape alone → an address of another site in the agent's text reads "Open PR #7" too. Rewrite only at the place where the engine itself writes it.

## muster: run-cache-cleanup (PR #847, 2026-12-21)

- A plan gave `not os.path.lexists(path)` as the proof that a worktree is gone → it is also true for an unmounted disk and an unreadable parent, and the code would then delete. `cleanup.gone()` in the same file already asks for proof; before a new delete rule, look for the module's own test of the same fact.
- The plan's Verify for an engine change was the engine tests and ruff only → a comment with a retired word passed them and turned the pull request's `forge` check red. Put `bash hooks/glossary.test.sh` in the Verify of any change that adds text.

## home-redesign (PR #849, 2026-12-22)

- A plan added a read of GitHub under the run's lock to every Stop and checked only the readers that wait for the lock → `muster archive`, which does not wait, was refused for seconds after each turn. When a lock is held more often or for longer, list every taker with `wait=0`.
- A new state of "nobody's move" replaced a row that said "Your move" by accident → a question whose event is dropped (a background helper's permission dialog) lost its only sign on Home. For each new quiet state, ask which waits for the person the engine cannot see.
## home-redesign-2 (PR #850, 2026-12-22)

- A plan's zero-context diff that only inserts lines is placed by its line number alone (`git apply --unidiff-zero`) → a small fix between two tasks moved the file, and the block landed inside another test with no error. Give an insert-only block a context line, or apply it by the text it follows.
- A look that is put back on a form after a draw knew the form by its action and hidden fields → one row can have two such forms ("Send answers" and "Send"), and the look went to the wrong one and left the pressed one open. Include what makes the pressed button itself differ.
- One field name means two things in Home's forms: `pick` is a model in the agent menu and the choice in an answer → a rule on the name alone turned "Merging…" into "Starting…". Check the form's action too.

## home-activity (PR #854, 2026-12-22)

- A plan gives a new git read of a Sandboxed run as `git -C <worktree>` → the worktree's .git file chooses the git config of a command outside the wall; read the clone (it holds the same branches) or use `publish.git_of`, and give `git log` `--no-show-signature`, because `log.showSignature` starts the gpg program even with `--format=%ct`.
- A plan excuses a gap of a new field with "the row already says so" → check it with two sessions in one run: the row follows the newest session, and the field can still show the dead one.
- Data in buckets that end at now changes at each read, not only its end time → keep the whole field out of a change digest, or round the end.

## home-state-map (PR #856, 2026-12-22)

- A model that merges states by what the person sees also merges the states of the code's hidden memory → an order such as press, leave, come back, answer is never run, and a defect that needs it stays green. Put what the code under test can remember (a form that left the screen) into the state key, even when nothing on the screen shows it.
- A hand-kept list of cases had "Stop ended" and "blocked" apart, but the engine gives both for one stopped run → removing the rule that joins them failed no test. List the combination the engine really gives, not only each key alone.

## home-data (PR #858, 2026-12-22)

- A plan's rule table said "not stuck" and its text said "can be tapped" for the same case → the code followed the table, and a row said "merge" over a button that was off. When a table and its text both give a rule, read them against each other with the third value (here: not ready, but not stuck).
- A plan gave a new place its reason for being off, and kept the old fallback ("no agent installed: offer Claude") for the default place → the same state was refused in one place and failed after the worktree was made in the other. When a check is new for one of two equal places, run the other one through it too.
- A plan let a Sandboxed start open "where a place is up" and pinned it with a test → a place that is up can still not start the picked agent (#859). Ask of each place both questions: is it up, and can it start this one.
- A fix of a false "Claude is offered" went into one of the two callers of the same fallback → the review found the other (Sandboxed) with the same fault. Fix the function that gives the fallback, not the caller that was reported.

## state-truth (PR #863, 2026-12-22)

- A rule "drop every event of a helper" on three routes also dropped the one event that needs the person (its PermissionRequest) → the row said "Wrapping up" beside an open dialog. When a filter drops a whole class of events, list which of them the person must see, and keep the rule in one function that every route calls (now `track.helper_hooked`).
- muster: Codex 0.179.0 goes on in the same turn after a `decline` through its app-server, and no hook reports the decline (the next hook was the next tool, 2 s later); after Escape in its screen no hook came for 45 s → an answer that the engine itself delivered is the only proof that the dialog closed, so the delivery ends the question (`track.answered`).
- muster: Claude Code 2.1.356 showed a background helper's permission dialog on the idle parent's terminal 20 to 40 s after its hook returned, and after a decline sent no PostToolUse for the command; with Code Mode on, the helper's PostToolUse names the outer `REPL` call, not `Bash` → the fingerprint of the asked command cannot close a helper's question there. It ends when the helper ends and wakes its parent (a prompt).
- A mark that is saved only in the session file (`gone`) left the run's event log saying that the session still waits → every reader of the log (the activity strip) was wrong while the row was right. When a state has two records, the function that writes one writes the other.
- A live probe pressed Enter to open the agent view while a permission dialog could appear, and the Enter allowed the dialog → in a probe that may only decline, never send Enter while a dialog may be pending; use Escape and read the pane first.
- A state that one event opens needs an event that closes it on the same route → the first fix let a helper's question in on every route, and beside a working parent nothing closed it: the row asked for the rest of the turn (review p1). Before a new event may open a state, name the event that ends it in each case, and take the event only where one exists.
- A hook that may make a run (`muster track --cwd`, `recover_link`) got a new kind of caller (a helper, whose folder can be a worktree of its own) → the helper's event could have made a run for that folder. When an event of a new source passes a filter, read every side effect behind the filter, not only the one the fix wants.
- A line written to the event log to mirror a mark ("stop" when a gone mark is taken back) was written without the state that the mirrored line depends on (an ended session, a Stop beside helpers) → a wait that nothing closes. A mirror line follows the same conditions as the line it stands for.

## helper-question-ends (PR #870, 2026-12-22)

- muster: a helper's question was kept in the parent's own slot (`state`, `ask`) → the parent's prompt ended it and the parent's work could not show beside it, so it was let in only while the parent was idle. A question that another actor opens gets a slot of its own, keyed by that actor (`helper_asks` by `agent_id`), and one reader (`track.sessions`) lays it over the state.
- muster: no event says that a helper's permission dialog closed; its next event of any kind, and its SubagentStop, prove that it went on → after an Allow of a long command the row still asks until that command ends. A Stop of the parent that names no running helper drops every helper's question, so a SubagentStop that never comes leaves none open.
- A new branch of `track.hooked` was put before the check that drops a late event (`at < saved["at"]`) → a helper's question from before a Stop or a session end, landing late, opened again. A branch that returns early still needs its own rule for an event that lands late; here the time at which every helper's question last ended (`helper_end`).
- A line "answer" was written to the event log when the last helper's question ended, with no look at the parent's own open dialog → the log's wait ended while the row still asked. A writer of a shared log line checks every state that the line speaks for.
- `for task in tasks if isinstance(tasks, list)` in a generator filters each item and still iterates `None` → every Stop raised, and the hook's catch hid it; only the tests of the log showed it. Make the list first, then iterate.

## home-engine-no-answer (PR #868, 2026-12-22)

- A loader that reads, waits and then writes its copy of the stored entry (`{ ...hit }` taken before the `await`) wrote old runs over a newer read's answer when its own read failed late → the review's p1. A write after an `await` reads the stored entry again and writes nothing when it changed.
- A new failure mark on the stored entry reached only the readers that already looked at it: the empty lanes still said "Nothing waits on you" (they read another list of errors), and a Home with no repository yet listed no machine to ask for errors → when a state gets a new way to be "unknown", walk every text that says "nothing" and every list the warning passes through.
- Test fakes whose status command always failed relied on "a failed read changes nothing" → 100 tests failed once a failed read was recorded. A fake that stands for a good answer gives a good answer, or says where it undoes the real effect.
## home-screen (PR #866, 2026-12-22)

- A button that acts at once was given to "the recommended choice" of a request → a recommended "Send back with this feedback" sent a text that nobody had read, and a design was approved unread. A one-tap button names the action that it may do (`merge`), never "what is recommended".
- A key handler that leaves a field out of "is the person busy" (the search box, so that new data is not held back) also let Home's keys act on what was typed there → two questions need two answers: whether new data waits, and whose key it is. A walk step must type real keys into each field.
- A sticky heading and a scroll to a row are judged at rest in a picture of the top → a heading stood alone over its last row, and a tall row opened with its title out of view. The layout check now scrolls past each group's end and opens rows of three groups.
- A fact that was read once while something was down (`places`, read only while the default place is down) was kept until that same thing came up → Start work stayed off though another place had come up. Data that says "off" is read again with each read of the page, not only when it is missing.
- Rows kept from the last good read were kept across another search too → a failed search showed the old rows as its result. What is kept after a failure must carry the question it answers.
- The layout check passed on a Mac and failed on each CI run: a wheel listener on `#app` got no event from the bar in Chrome on Linux (on the window it does), `draggable="false"` as a text made Preact set `draggable` to true, and a drag was forgotten by a timer. Run a new browser walk once in a Linux container before the push, give a boolean property a boolean, and end a state by the next event, not by a timer.

## home-start (PR #872, 2026-12-22)

- The dialog kept the controls of the repository before on screen until the next one's data came → a tap in that time saved the old repository's place, mode and agent as the new one's last choices, and Terminal could stand in for its Sandboxed. The walk of the state map allowed those taps only after the data had come. A control whose data belongs to another question is not drawn, and the rule function refuses it too.
- The reason of a picked agent that is off stood under its selects → on a phone the button said "Pick another agent" with no reason in sight, and so did a 1280 px window with a long issue list. A reason that a button names stands beside the button.
- A walk with one typed text for two repositories could not see a text that went to the wrong one → a value that must not mix gets a different value for each owner.
- A text box and a tick box with a `defaultValue` were kept as the same element when another repository's text took their place → a box that the person had used kept its own state, so the dialog showed one thing and sent another (three reviewers found it, no unit test could). A field is a new element (a new key) each time its content comes from another owner, and a browser walk reads the POST beside the screen.
- "The last choices" saved each choice on screen with every tap → a default became the person's choice, and a later change of the repository's file was ignored. Remember only what was picked.

## home-pr-read (#873, 2026-12-23)

- Home read the first 100 open pull requests of a repository to find the few of its own tracks → on a large public repository GitHub answered 502 every time, with any field list, and the warning never ended. Ask GitHub for the rows that are drawn (here: by head branch, in one GraphQL call), not for a page of everything to filter here.
- A failed gh call said "gh unavailable" whatever gh printed → a 502 of GitHub read as a missing program. A warning says the reason the failed command gave.
- The by-branch read asked for 20 pull requests of each head name → two popular names (main, patch-1: forks of strangers) brought 40 heavy rows and the same 502. The weight of a GitHub read is the rows it returns with their checks, not the rows it searches: measure with the worst names, and keep the page small.
- gh api graphql asks github.com unless --hostname is given, and gh pr list asks the host of the folder → a swap of one for the other changes the host. Name the host and the repository in the call.
- On a changed set of branches the kept list was marked old but kept → a failed read then gave the old list as if read, with no warning. A kept answer for another question is dropped, not aged.

## home-track (PR #875, 2026-12-22)

- One list of keys that a digest leaves out was used for Home's rows and for the track's own data, because `meta` counts time in the first → in the second `meta` is the state of an issue and a pull request, and a close no longer reached the open page. A key is left out per data set, never by name for all.
- A walk of the layout check asked for a mark (`.cur`) that any redraw takes away → it failed once in some runs. A walk asks for the thing itself (the row, by its key), not for a mark on it.
- The kept text of an editor was updated only when the answer of its save also closed the editor → a person who typed on and left was merged against their own save. What is saved is recorded for each save that ran, before any question about what the screen does next.
- A guard against a second save was keyed by the form element → the same document opened again is another element. Key a guard by the thing (track and tab), not by its form.
- "No row is selected" became a state that a person can be in (an open track that the filter hides), and an old `Math.max(0, findIndex)` made it row 0 → the first j passed a row over. When a new state gives an old function a value it never had, walk that function with it.
- A Refresh button that stood only on lists got a second place (the rail beside a track) → the server's answer, which names a list, led the person off the track. A control that is drawn on one more page needs its answer walked from that page.
- A walk that sends a real POST to the seeded server changes the data for every later step → the failure showed 40 steps further, as "Invalid parameters". A walk of what the page does with an answer fakes the answer.
- Chrome fires `change` on a dirty text field when it is removed, and Preact has taken the form's hidden fields out by then → the kept text got a name with no track in it. Listen to `input` for a text and to `change` only for a radio or a box.
- A walk waited until a button was drawn, not until it was on → it failed in 1 of 3 runs. Wait for the state that the next step needs.
- A walk pressed ArrowDown when `scrollTop` had its last value, some frames before Chrome's `scrollend` → Chrome dropped the key and the walk failed in 1 of 180 rounds. After a key that scrolls, wait for `scrollend`, not for the number.
- The same walk sent Space with no character, which scrolls nothing in Chrome, and passed because the scroll before it still moved → it failed each time once the walk waited. A wait that is made right can show that the next step never proved anything.
- `GET /api/track` took the repository from the address, and the address of a track beside the list may name none → for a moment the forms of a track of another repository had the first repository's name. Take a track's repository from its own row.
- The layout check drew a phone held sideways with a mouse, so no `pointer:coarse` rule was ever drawn there → tabs of 32 px passed. A size that stands for a phone needs touch emulation too, and the first true draw showed that the chat log no longer had its room.
- A new design replaced parts of an older one and only the new file said so → a reader of the old file believes it. The task that adds a design also puts the `Superseded in part` line in the old one.

## home-floor (PR #877, 2026-12-22)

- A walk whose model gives no rows to the pages beside the one it studies → it cannot see a row of another page become the selection. Give each page of the model what the real page draws there.
- A control that shows only while its parent has the focus is gone when a tap focuses the control: the press ends on the parent and nothing runs → the rule must also hold while the control itself has the focus. Prove it with two emulated taps, not by reading the CSS.
- A walk that compares `history.length` passes also with the fault: Chrome stops at 50 entries, and a long walk is there already → compare `navigation.currentEntry.key`, and run each new check once against the old code.
- A copy of an element that is drawn outside its parent loses the size and the colour that rules of the parent gave it → take them from the computed style before the draw, and let the check compare them.
- A tap that draws the page anew at once puts another button under a pointer that has not moved → the second click of a double click pressed another track's Merge. Where a first click swaps the view, the second one (`detail` over 1) may press only what the first one hit.

## pr-body-hint (PR #879, 2026-12-22)

- "Read the body with `2>/dev/null`" was written here three times and in the skill's own command, and the hint still got into pull request bodies, because an agent writes such a command again in its own words → when a rule only holds if each agent copies a command exactly, put the command in a script (`hooks/pr-tasks.sh`).
- `home/contract.test.js` holds words of the skills, so a changed command in `skills/*/SKILL.md` fails there and not in `hooks/*.test.sh` → run `node --test home/*.test.js` after a change to a skill.
- `gh pr list --head <branch>` matches the branch's name only and lists a fork's pull request too → before you write to one, check that it is this repository's (`isCrossRepository`) or that its `headRefOid` is in the branch. To sort the own one first is not enough: with no own one open, the fork's is taken.

## Home's three small fixes: #871, #853, #869 (2026-12-23)

- A field that no page draws can still be what makes the page read again → `/events` left `t.last` out of its digest because the text "Last change 5m ago" was in it too. Taking that unread text out of `/api/home` would have stopped every age on Home, with all tests green. The backlog lane's `count` did the same for the open Backlog page (found in review of PR #881). Before you remove a field from the JSON, look at the digest in `home/server.js` as well as at `home/app/`.

## a queued merge that GitHub drops: #852 (2026-12-23)

- A pull request that waits in a GitHub merge queue has `autoMergeRequest: null` (7 of 7 read live in nixpkgs, kibana and servo), and `gh pr view --json` 2.108 has no field for the queue → "open with no auto-merge" does not mean that the queue dropped it. Read `isInMergeQueue` and `autoMergeRequest` together by GraphQL (`decisions.queue_state`).

## never-ask-at-auto-or-yolo (PR #883, 2026-12-23)

- a reviewer probed `hooks/track.sh` with edge payloads and no fake `muster` on PATH → a held request reached the live muster of this worktree's run; a review brief for a hook must say to put a fake `muster` first on PATH.
- a captured payload keeps Claude's key `effort`, whose value `medium` is a retired word → `hooks/glossary.test.sh` fails on the fixture; run that check in the Verify of every task that adds a file.
- `permissions.denyInsteadOfPrompting` still calls the `PermissionRequest` hook and waits for it, and takes `AskUserQuestion` out of the session → a held hook then hangs the agent, and the agent cannot ask the person; deny in the hook instead (Claude Code 2.1.357).
- a live Claude started with `--plugin-dir <worktree>` writes `tsconfig.json` and `.claude-plugin/types/` into that worktree → remove both after the proof, before a commit.
- a session can lack `AskUserQuestion` (claude-agent-acp takes it away from a client that announces no `elicitation.form`; see `## relay-question-tool`) → a text that tells the agent to ask with it must also say what to do without it.
- the relay's start thread writes a fact from the session answer while its reader thread already takes updates → an older value can replace a newer one; write the answer's value only when no update came first.
- a start that goes around a multiplexer's own agent start loses that multiplexer's settings for new agents (Orca's permission setting) → name what is lost in the design.

## phase-from-latest-skill (PR #888, 2026-12-23)

- A track can hold several open agents (the plan agent stays open to get the build agent's report), and the chat's rule "the first agent has it" was used for the phase too → Home said Plan while the build was at task 5 of 5. Before you reuse a pick of "the run's session", ask what the other open sessions say.
- Two readers of one format, where only one skips blank lines (`pipeline.parse` in the engine, `planTasks` in Home) → a plan that `muster plan check` passed had tasks with no name in Home. Put each form that one reader accepts in the shared fixture (`engine/tests/contract/plan/valid.md`).
- A pick of "the latest" that leaves out what it cannot prove (an ended session, a relay with no record, two sessions with no pid) falls back to the older answer, which is the fault again → keep such a one in the comparison with the answer "not known".
## killpg-eperm (issue #884, 2026-12-23)

- muster: macOS `killpg` gives EPERM (`PermissionError`), not ESRCH, while a group holds only dead processes that nobody has reaped yet (300 of 300 tries) → after a kill, catch both; in a wait loop EPERM means "look again", not "gone".

## orca-permission-mode (PR #887, 2026-12-23)

- `claude --permission-mode auto` wins over `defaultMode` in the settings, but with `disableAutoMode` it starts in `default` with exit 0 (measured, Claude Code 2.1.357) → a text must not say that the flag always gives auto mode.

## home-liquid-glass-bar (PR #893, 2026-12-23)

- a bar that loses `overflow:hidden` so that its 44 px links can reach past its 36 px height also stops clipping their focus rings → `home/layout-check.mjs` measures targets and no rings; after such a change, draw the page with the focus on a link in the bar.

## track-step-zsh-path (PR #890, 2026-12-23)

- A shell block that an agent runs from a skill or a multiplexer file runs in the person's shell, often zsh → a variable named `path` empties PATH and `status` is read-only there, while the same block passes in bash. `bash hooks/multiplexers.test.sh` refuses these names; prove a changed block with `zsh -f`, because a `.zshenv` can put the real `hc` before a fake one.

## start-work-pictures (PR #902, 2026-12-23)

- A plan with an empty line between `## Task N` and its bold title → `muster plan check` prints the titles and passes, but the checklist of the pull request, which reads the very next line, gets empty titles. Put the title directly under the heading.
- `:is(textarea,select,.wq)` counts as its strongest part, the class → `.wk select` after it loses. Give the later rule one class more, or take the tag out of the list.
- A skill that tells an agent to open a file that a line of text names → say whose text counts. An issue on a public repository is written by anyone, and the agent would describe a private file in public.
- A walk of the state map that never loads slowly and has one repository → its table of steps looks complete and is not. A value that moves between dialogs needs a slow walk and a walk with two repositories.
- `node --test pi/extensions/track.test.mjs` in a session of the relay → three `forge_ask` tests fail, because the test reads the session's own `MUSTER_RELAY`. Run it with `env -u MUSTER_RELAY`.

## layout-check-start-step (issue #894, 2026-12-23)

- A page can send a tap before its `EventSource` is open (the Start button is on as soon as `/api/start` answers, the stream opens only after `/api/home`), and an event written then is gone → a check that fails by chance was a real fault of the app. A stream that tells a state sends the present one when it opens. To find such a race, hold the stream in the test until the tap is on its way, not a slower machine.

## restart-lock-and-off-reason (PR #891, 2026-12-23)

- muster: a relay removes its socket before it frees its lock → a restart that waits only for the socket can start the new relay too early, and it ends at once; wait for the lock, the last thing a process lets go.
- A reason that stands only in a request's question text is not seen beside a button that is off, whose own line still said what a tap would do → say the reason in the button's own line, in place of what a tap would do.

## relay-question-tool (issue #898, 2026-12-23)

- muster: claude-agent-acp drops `AskUserQuestion` when the client's `initialize` does not announce `elicitation.form`, and says nothing → the agent asks in plain text, and Home shows only "the agent stopped and waits for your message". With it announced, the question comes as `elicitation/create` beside the `PermissionRequest` hook; an answer to either ends the other (`$/cancel_request`). So when an adapter seems to lack a tool, read what it asks of the client's capabilities first.
- muster: with `elicitation.form` announced, an MCP server's own form comes by the same method and can use the same field names → it would pass as the agent's question; only the agent's form has a `toolCallId`, so ask for that.
- `(bash scripts/test-engine.sh …) &` in a script → the shell starts the job with SIGINT ignored, no child can trap it, and `test_a_start_stopped_while_it_waits_ends_its_server_and_itself[2]` fails each time; start the suite in the foreground or with the harness's own background option.
## tap-on-release-row (PR #905, 2026-12-23)

- A click handler on a whole row also gets the click that ends a drag, so marking text to copy it opened the row, and a mark dragged out of an open part closed it → a tap on something that holds text checks `getSelection().isCollapsed`.
- A closed row has a chevron only when its button does not open it already (`more` in `buttonOf`) → find what opens a row by `[data-open]`, never by `.hmore`.

## relay-codex-hooks (2026-12-23)

- Codex updates its plugins by itself when it starts, and its hook trust is for one exact copy → a trust saved by a script was gone 7 seconds later, and the hooks ended with an error that an ACP client never sees. Set `APP_SERVER_LOGS` to a folder for codex-acp and read `hook/completed` there.
- A probe for "do the hooks fire" ran in a scratch repository with no GitHub remote, where `muster track` makes no run and says nothing → it could not pass. Run the step by hand in the scratch first, and only then blame the agent.
- codex-acp words a decline or a cancel of a late question as "The user declined to answer this question." → a client that cannot show a question must answer with an error, which tells the agent nothing.
## open-agent-in-the-message-bar (PR #914, 2026-12-23)

- A plan checked a new control of the chat's key row at 390 and 1280 px only, and in the peek (410 px of a 1280 px window) the control was outside the screen: an implicit grid column (`.chatbox` with no `grid-template-columns`) grows to the smallest width of its content → a control added to the chat's box is checked in the peek and at 360 px too, with a terminal chat's long meta, and a grid that holds a flex row names its column `minmax(0,1fr)`.
- The plan's own snippet took the yellow from Open agent beside a Reply box, because `ask` in `Track` also holds a plain Reply → a rule about "a question waits" reads `asks`, never `ask`.
- A bar that is now always drawn took the last room from a question in a window 260 px high (a phone held sideways) → a change that keeps a part on screen at all times is checked at the lowest window with a question open: can its buttons still be hit?
- The card gave up its yellow button for one that the foot then left out, so a waiting track had no main button → the part that draws a button says who has the colour, not the data it was picked from.

## release-row-and-remove-worktree (PR #916, 2026-12-23)

- An agent that Home starts for one small job in the main checkout stays open when the job is done, and the relay lets one agent run in a folder → the first "Remove worktree" worked and each later one failed with "a relay already runs in this folder". A job of fixed commands with no judgement is run by the server itself, not by an agent.
- A release request sits on the card of the newest change, so a row built from that card said the branch, activity and pull request of one run under the title "Release 4 changes" → a row whose title is about several things takes no fact from one of them.
- `git worktree remove` without force deletes new files and exits 0 when the config has `status.showUntrackedFiles=no` → pass `-c status.showUntrackedFiles=normal`.

## home-chat (PR #919, 2026-12-23)

- pi relay emits a title before the input, and a status update can repeat the name alone → match by call ID inside watch and preserve the more specific classification when only status changes.
- Codex exec wraps shell calls in JavaScript and omp eval puts its description in title → replay actual sessions from each reader before choosing which fields to show. Treat malformed arguments and multiline scripts as source, never a display title.
- A late update to an older tool adds no visible row → keep the current text or thought together, or Markdown delimiters can land in separate disclosures.

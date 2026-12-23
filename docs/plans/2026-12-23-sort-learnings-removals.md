# Lessons proposed for removal (PR 2 of #913)

121 of 1179 lessons. Nothing is removed until a person approves this list.

| Subject | Bytes now | Lessons now | To remove | Bytes after |
|---|--:|--:|--:|--:|
| harnesses.md | 50405 | 180 | 16 | 45530 |
| home.md | 59427 | 227 | 26 | 53028 |
| multiplexers.md | 53917 | 186 | 9 | 51785 |
| plans-and-reviews.md | 28560 | 102 | 7 | 26713 |
| relay.md | 10917 | 37 | 2 | 10451 |
| releases-and-github.md | 22220 | 84 | 10 | 20188 |
| runs.md | 61092 | 224 | 25 | 54012 |
| sandbox.md | 12699 | 36 | 4 | 11642 |
| tests.md | 28672 | 103 | 22 | 22061 |
| Total | 327909 | 1179 | 121 | 295410 |

### harnesses.md

**R1** · removed-code · under "muster: muster (PR #1, 2026-10-07)"
> - `hermes plugins validate` uses a RecordingContext whose get_config returns the default, so it never sees Hermes rejecting a plugin setting key whose first segment is reserved (`model`, `plugins`, `security`, `settings`; hermes_cli/plugins_state.py) → every command crashed under real Hermes; only a temp-HERMES_HOME run of the real CLI caught it (setting renamed `agent_model`).

Proof: Hermes plugin settings / `hermes plugins validate`; muster has no plugin; git grep -n -i hermes -- engine/muster (nothing). Second check: Hermes plugins only; git grep outside docs/: no plugins validate or RecordingContext; muster has no plugin.

**R2** · removed-code · under "muster: 2026-10-07 carried from rc-intake docs/learnings.md"
> - A hermes call without `HERMES_HOME` set → it reads another home's board; set it before any `hermes` call. Do not pin `HERMES_KANBAN_HOME` to it: hermes shares one board root across profiles (`kanban_home()`), so pinning forks the board away from the gateway; ask `hermes_cli.kanban_db.kanban_db_path` for the db path.

Proof: HERMES_HOME, HERMES_KANBAN_HOME, kanban_db_path; git grep -n -i hermes -- engine/muster (nothing). Second check: HERMES_HOME only in tests and one-off scripts/renames (paths, no hermes call); no kanban_db_path.

**R3** · held · under "muster: 2026-10-07 carried from rc-intake docs/learnings.md"
> - A Notification hook matcher that includes `idle_prompt` → a wait card for every idle ping; exclude it.

Proof: engine/tests/test_claude.py test_notification_matcher_excludes_idle_prompt asserts idle_prompt not in ASK_NOTIFICATIONS and the matcher equals it. Second check: engine/tests/test_claude.py:24 asserts idle_prompt not in ASK_NOTIFICATIONS; claude.py:21 keeps the reason.

**R4** · removed-code · under "muster: channels design (issue #40, 2026-10-17)"
> - The Hermes docs say plugin platform factories run before core handlers, and the 2026-10-08 decision planned a Slack guard on that → in the Slack adapter source, core `hermes_clarify_*`/`hermes_approve_*` listeners are registered first and Bolt runs only the first match, so a plugin cannot narrow who answers Hermes's own Slack prompts; muster's Slack prompts use muster-owned action ids, and claims about precedence are checked in the adapter source, not the docs.

Proof: hermes_clarify_*/hermes_approve_* Slack listeners; git grep -n -i hermes -- engine/muster (nothing). Second check: Hermes Slack adapter only; git grep outside docs/: no hermes_clarify; engine/muster has no Slack sender.

**R5** · removed-code · under "muster: configurable-operating-profile (2026-10-22)"
> - Treating "which profile muster runs under" as a value muster could route to → Hermes loads each plugin, its `config.yaml` settings and its `plugin_data_dir` per profile home (`hermes_cli/plugins.py` `_plugin_managers_by_home`), so the only safe setting confirms the loading profile; naming another would split config from state. The plugin settings form also has only static `choices`, so a profile picker is a text field. Name the profile from the home (`get_active_profile_name`), as the gateway names itself to its notifier, not `current_profile_name`, which an env pin can override.

Proof: Hermes profiles, _plugin_managers_by_home, get_active_profile_name; git grep -n -i hermes -- engine/muster (nothing). Second check: Hermes profiles only; no get_active_profile_name; test_no_hermes.py holds operating_profile gone.

**R6** · removed-code · under "muster: configurable-operating-profile (2026-10-22)"
> - `core.hermes_home()` now returns the served profile's home under a multiplexed gateway → anything read from it (the Telegram DM fallback's `TELEGRAM_HOME_CHANNEL` in `.env`) is that profile's, not the host's; a test that overrides the home must give that home its own `.env` or a set `notify_chat_id`.

Proof: core.hermes_home(), TELEGRAM_HOME_CHANNEL; git grep -n -i hermes -- engine/muster (nothing). Second check: core.hermes_home gone (test_no_hermes.py core names); no TELEGRAM_HOME_CHANNEL.

**R7** · removed-code · under "muster: clarify-attempt-text-response (2026-11-19)"
> - A Hermes name with no leading underscore (`resolve_text_response_for_session`) was still deleted without notice, because it was never on Hermes's published plugin list (`website/docs/developer-guide/plugins/public-api.md`) → check a name against that list, not its underscore, before relying on it; the other clarify calls muster makes (`register`, `wait_for_response`, `get_pending_for_session`, `clear_session`, `attempt_text_response`) are unlisted too.

Proof: resolve_text_response_for_session and the Hermes clarify calls; git grep -n -i hermes -- engine/muster (nothing). Second check: Hermes clarify calls only; git grep outside docs/: no resolve_text_response or attempt_text_response.

**R8** · repeat · under "full-access-engine-record-2 (PR #461, 2026-12-09)"
> - Claude 2.1.340 sends no SIGTERM to a held hook when the dialog is answered in the terminal (an earlier note says 2.1.295 did) → a request must also end from the agent's own events: a PostToolUse of the same tool and input, or a Stop, of that session (`bridge.settle`).

Proof: harnesses.md ## muster: actionable decisions (issue #17) "Trusting that SIGTERM for a pane-answered AskUserQuestion": no SIGTERM, end from the agent's own events; also the "three sources" bullet in ## parallel-approvals. Second check: harnesses.md:48 and :125 (both keep) say no SIGTERM on allow, end from agent's own events; bridge.settle docstring holds Stop.

**R9** · repeat · under "full-access-answer-reply-stale (2026-12-09)"
> - An approval denied in Claude's terminal fires no hook at all (no PostToolUse, PostToolUseFailure or PermissionDenied; hooks reference), and the running call is not in the transcript yet → the only evidence is a later tool that started after the dialog opened: event time less `duration_ms` (which leaves out the dialog) after the request's `created_at` (`bridge.started_at`).

Proof: superseded by harnesses.md ## parallel-approvals "A denied Claude approval (Esc or \"No\")", which says it corrects this "later tool" bullet and restates that a denial fires no hook. Second check: harnesses.md:120 (keep) corrects the 'later tool' rule and restates that a denial fires no hook.

**R10** · repeat · under "full-access-answer-reply-stale (2026-12-09)"
> - `hooks/hooks.json` is shared with Codex, and Codex 0.175 knows no `PostToolUseFailure` (not in its binary) → check a Claude-only event against Codex before adding it to that file (PR #466 dropped it).

Proof: harnesses.md ## codex-hooks-modules "a key that only Claude Code reads": a file two harnesses parse holds only what both know, check in each. Second check: harnesses.md:123 and :144 (keep) say the same; AGENTS.md states Codex 0.175 lacks PostToolUseFailure.

**R11** · held · under "terminal-chat (PR #739, 2026-12-17)"
> - A tool title was cut to its display length before `redact` ran, so a cut could split a secret past the finder's pattern → redact the whole text first, then cut.

Proof: engine/tests/test_chat.py::test_title_redacts_before_the_cut fails if a secret is cut before redact (opened; chat.py:266 says why). Second check: engine/tests/test_chat.py:140 fails on cut-before-redact (URL password, private key); chat.py:266 keeps reason.

**R12** · held · under "background-agent-progress (PR #776, 2026-12-18)"
> - A reader of agent-written folders checked only that a file resolves inside the agent's sessions folder → a symlink to another session's file in the same folder passed, and its lines would show in this chat; compare the resolved path with the path itself (`resolve() == real / relative_to(root)`), so no link is followed at all.

Proof: engine/tests/test_chat.py::test_children_a_symlink_to_another_session_inside_the_root_is_left_out (opened; chat.py:64 _plain). Second check: test_chat.py:351 symlink inside the root is left out; chat.py _plain docstring keeps reason.

**R13** · held · under "muster: agent-inbox (2026-12-20)"
> - A reader that keeps its `MUSTER_INBOX` and `MUSTER_OUTBOX` in the environment lets a child pi open a second reader on the same folders → the reader deletes both from `process.env` after it opens.

Proof: pi/extensions/track.test.mjs 'inbox (pi_events.ts): with both set it writes ready.json and clears the variables' asserts left == [undefined, undefined]. Second check: pi/extensions/track.test.mjs:815 asserts both variables cleared; pi_events.ts:488 keeps reason.

**R14** · repeat · under "agent-inbox-claude (PR #826, 2026-12-20)"
> - A link planted at `ready.json.tmp` in a fresh Claude role's outbox kept the unwalled reader from opening → a new role session's outbox is emptied before its settings are written, for every kind whose reader writes there.

Proof: docs/learnings/harnesses.md, muster: agent-inbox, 'A role writes the cache of its whole run' (clear a new session's folder before its first start). Second check: harnesses.md:258 (keep) clear a session's folder before first start; test_agent_inbox.py:174 also holds the link case.

**R15** · repeat · under "codex-server-client (PR #829, 2026-12-20)"
> - muster: "Hooks need review" opened at the start of every role session with `--remote`, and not in a Full access one, so the hooks of a role with a server were never seen to run → stage 3b must settle this dialog before a role depends on its hooks.

Proof: docs/learnings/harnesses.md, codex-server-start-forge, 'Codex trusts a plugin's hooks by the plugin's content' (dialog settled by the bypass flag). Second check: harnesses.md:306 (keep) settles the dialog; codex.py:176 passes the bypass flag to roles.

**R16** · repeat · under "codex-by-server (PR #832, 2026-12-21)"
> - muster: macOS's TMPDIR is too long for a Codex socket (104 bytes), so tests that made their socket folder there failed → a test makes its socket folder directly in `/tmp`, as `relay.sockets()` does.

Proof: docs/learnings/harnesses.md, harness-messaging, 'muster: A scratch socket path derived from pytest's temporary folder'. Second check: harnesses.md:228 (keep) private short temp dir for sockets; relay.md:13 covers TMPDIR.

### home.md

**R17** · removed-code · under "herdr-work-panel (PR #11, 2026-11-02)"
> - gpui flex children default to their content width, so `flex_1().truncate()` text without `.min_w(0)` pushes siblings off the pane instead of truncating → every shrinkable row needs `min_w(0)`; a plan for a gpui view should say so and include a narrow-pane screenshot check (split the check tab's own pane, close the tab by id).

Proof: gpui layout; only mod left draws an empty div: git grep -n -e min_w -e flex_1 -- . ':!docs' ':!engine/docs' finds nothing. Second check: gpui only (min_w/flex_1 gone); general row-width point is carried by R26, which I reject.

**R18** · removed-code · under "forge-show (PR #53, 2026-11-21)"
> - A mod's `writeTextFile(path, text, expected)` needs the file's current content as `expected`; with two arguments it creates a file once and then rejects every overwrite, silently if the call sits in a `try` → a helper that reads then writes, and a live check that runs the write twice, not once.

Proof: mod writeTextFile: git grep -n writeTextFile -- herdr finds nothing (no mod writes files). Second check: no mod writes files; herdr/mods/forge-open/main.js has no writeTextFile (relay.py hit is ACP capability).

**R19** · removed-code · under "forge-show (PR #53, 2026-11-21)"
> - fzf's full-screen interface covers anything printed before it starts → put the question in `--header`; check a picker with a screenshot, not from its exit code.

Proof: no fzf picker left (scripts/install.py only installs fzf): git grep -n -e 'fzf --' -e '\-\-header=' -- . ':!docs' ':!engine/docs' finds nothing. Second check: no fzf picker: scripts/install.py only installs fzf.

**R20** · removed-code · under "forge-show (PR #53, 2026-11-21)"
> - A page pane's `serve` process keeps the code it started with, so a page rewritten by a newer script is overwritten by the old one on the next tick → when testing a page change live, close the pane and open it again; after a release, panes already open show old rendering until reopened.

Proof: show page pane moved to jasonrr/show: git grep -n -e 'page pane' -- . ':!docs' ':!engine/docs' finds nothing. Second check: show page pane left this repo; stale-process point covered by home.md:13 and :19 (keep).

**R21** · removed-code · under "show-in-openmausbot (PR #55, 2026-11-23)"
> - A live card that reloads on any folder change → every "skip if unchanged" guard, pictures included, is load-bearing; say so in the comment or a reviewer will call it dead code.

Proof: show live card moved to jasonrr/show: git grep -n -i -e 'live card' -- . ':!docs' ':!engine/docs' finds nothing. Second check: show live card left this repo; git grep outside docs/: no 'live card'.

**R22** · removed-code · under "page-picture-reads (PR #63, 2026-11-28)"
> - A sequence message accepted through its `from`/`to` branch can still carry an invalid `note` → rendering can throw after validation and leave earlier picture copies; validate optional fields on every accepted shape (#66).

Proof: show sequence renderer moved to jasonrr/show: git grep -n -e 'sequence message' -e sequenceDiagram -- . ':!docs' ':!engine/docs' finds nothing. Second check: show sequence renderer left this repo; git grep outside docs/: no sequence message.

**R23** · removed-code · under "page-picture-reads (PR #63, 2026-11-28)"
> - The approval review required the parked p2s on this branch → finish rendering before output, reject non-regular picture files, validate every supplied sequence note field, and stage changed output with hard-linked originals for rename-failure rollback; #64, #65 and #66 are now included in this PR.

Proof: one-time review order for show branch, show left the repo: git grep -n -e 'sequence message' -e sequenceDiagram -- . ':!docs' ':!engine/docs' finds nothing. Second check: one-time review order for a show PR; no sequence renderer or page pictures here.

**R24** · removed-code · under "agent-picker (PR #62, 2026-11-28)"
> - A gpui `Popover` keeps its default `top_left` anchor even at a pane's right edge: the doc says it is "clamped into the window", but a ▾ at the end of a row opened its menu past the pane edge, cut off → set `.anchor("top_right")` for any trigger that sits at the right end of a row.

Proof: gpui Popover, no mod has one: git grep -n -e on_open_change -e '.anchor("' -- . ':!docs' ':!engine/docs' finds nothing. Second check: gpui Popover gone; forge-open/main.js draws an empty div.

**R25** · removed-code · under "agent-picker (PR #62, 2026-11-28)"
> - Herdr's `knownAgents()` documents no timeout, unlike `exec` (30 s) → never await it bare inside a `this.refreshing` window; race it against `cx.sleep(...)`, or a machine that stops answering freezes that view's refresh timer for good.

Proof: Herdr mod refresh timer with cx.sleep is gone: git grep -n -e 'cx\.sleep' -- . ':!docs' ':!engine/docs' finds nothing. Second check: Herdr knownAgents() is not called (only comments); home/adapter.js:109 uses mux.kinds(); no cx.sleep.

**R27** · removed-code · under "agent-picker (PR #62, 2026-11-28)"
> - A controlled gpui Popover's open state lives in the mod (`this.menu`), and an unmounted Popover reports no close → when the row holding an open menu stops rendering, the state sticks (here it kept Home's keys off). Collect the ids a render draws and clear any open id that isn't among them.

Proof: gpui Popover, no mod has one: git grep -n -e on_open_change -e '.anchor("' -- . ':!docs' ':!engine/docs' finds nothing. Second check: gpui Popover gone; no on_open_change.

**R28** · removed-code · under "agent-picker (PR #62, 2026-11-28)"
> - A gpui Popover takes the keyboard when it opens and does not hand it back to the view's own focus handle when it closes (every Home key went dead until a click on the row) → on every close path (on_open_change false, item click) call the view's handle .focus().

Proof: gpui Popover, no mod has one: git grep -n -e on_open_change -e '.anchor("' -- . ':!docs' ':!engine/docs' finds nothing. Second check: gpui Popover gone; no on_open_change.

**R29** · removed-code · under "show-local-window (PR #73, 2026-11-29)"
> - `props()` read after an await in a bare promise from `on_click` may not resolve to the clicking copy → capture `props().overlay` inside the click and run async work in `cx.spawn`.

Proof: gpui on_click/props in a mod: git grep -n -e on_click -e 'cx\.spawn' -- . ':!docs' ':!engine/docs' finds nothing. Second check: gpui mod on_click/props/cx.spawn gone; git grep outside docs/: no hits.

**R30** · removed-code · under "muster: human collaboration UX (2026-10-18)"
> - Formatting Slack text by running agent text through Hermes's `adapter.format_message` alone → it escapes only broadcast mentions, so a raw `<@U…>` in agent text would still ping; escape with `shared.slack_text` first, then convert: `format_message` keeps existing entities and still turns `**bold**`, headings and `[x](url)` into mrkdwn.

Proof: engine Slack cards gone: git grep -n -e format_message -e slack_text -- . ':!docs' ':!engine/docs' finds nothing. Second check: Hermes Slack formatting only; no format_message or slack_text.

**R31** · removed-code · under "muster: human collaboration UX (2026-10-18)"
> - Writing Markdown into a Telegram clarify prompt → muster's clarify path (`send_labelled_clarify`, like Hermes's `send_clarify`) HTML-escapes the text, so `**` shows literally; Telegram cards get plain text (`shared.plain`), and only a separate `adapter.send` message (the full review) gets Hermes's MarkdownV2 conversion.

Proof: engine Telegram clarify path gone: git grep -n -e send_labelled_clarify -e send_clarify -- . ':!docs' ':!engine/docs' finds nothing. Second check: Hermes Telegram clarify only; no send_clarify outside engine/docs.

**R32** · removed-code · under "muster: human collaboration UX (2026-10-18)"
> - Giving an early design tap to the version's question only when one was open at scan time → a question asked and answered in the pane between two scans was never seen, so a later ask for the same version got the old tap; reconcile ended questions first, even when none is open.

Proof: design tap producer removed (engine/muster/decisions.py:1800 comment): git grep -n -i -e 'design tap' -e 'early tap' -- . ':!docs' ':!engine/docs' finds nothing. Second check: design producer removed (decisions.py:1800); no early design tap left.

**R33** · removed-code · under "hand-off-clean-up (2026-12-03)"
> - Herdr cancels a closed dialog's tasks, but its `exec` goes on → work that must follow a long `exec` belongs to Home's refresh, not to the dialog.

Proof: Herdr mod dialog gone: git grep -n -e 'openOverlay(' -e 'cx\.spawn' -- herdr finds nothing. Second check: Herdr dialog gone; no openOverlay or cx.spawn in herdr/.

**R34** · held · under "home-core (PR #342, 2026-12-06)"
> - An import guard whose lookbehind skips names after "." also skips a spread call (`...name(`) → a removed import passed every test and would have thrown at render; check spread uses by hand until #343 is fixed.

Proof: home/load.test.js "the import guard sees a name after a spread, and still skips a member access" (#343 fixed). Second check: home/load.test.js:404 holds the spread case; #343 fixed, so the hand check is obsolete.

**R35** · removed-code · under "home-engine-actions-3 (PR #577, 2026-12-13)"
> - A tap's own `cx` in a Herdr mod ends when the handler returns (`gpui-kit.d.ts`, `Context`) → a plan's `async go(cx) { await …; cx.notify(); }` passed every test, because the fake `cx` never ends, and in Herdr the refusal it must draw is lost. Put all that follows an await in `cx.spawn(async (cx) => …)`, and tap through `tap()` of `herdr/mods/forge/fake-herdr.js`, whose `cx` ends with the handler.

Proof: Herdr mod tap cx gone: git grep -n -e 'cx\.spawn' -e 'cx\.notify' -- . ':!docs' ':!engine/docs' finds nothing. Second check: Herdr mod tap cx gone; no cx.spawn/cx.notify; herdr/mods/forge/fake-herdr.js no longer exists.

**R36** · removed-code · under "home-clarity-redesign (PR #626, 2026-12-15)"
> - A plan that holds back a reload by removing the `meta[http-equiv=refresh]` element → the browser keeps the reload it already planned; put the tag in `<noscript>` and let the page script run the reload (home/home.js `refreshPlan`).

Proof: server-rendered page reload gone: git grep -n refreshPlan -- . ':!docs' finds nothing. Second check: git grep refreshPlan finds nothing and home/home.js is gone; meta refresh is now only server-rendered on answer pages, with no script holding it.

**R37** · held · under "web-home-events-643 (PR #644, 2026-12-15)"
> - `stream()` in `home/adapter.js` dropped an `onEnd` added after the child ended → a stream handed over through an `await` (watch.js `start`) could look alive forever; `onEnd` now runs at once when the stream already ended.

Proof: home/adapter.test.js "stream: an onEnd added after the end still runs". Second check: home/adapter.test.js:260 adds onEnd after end and asserts it runs; would fail without adapter.js:41.

**R38** · removed-code · under "web-home-native-gaps (PR #659, 2026-12-15)"
> - A new control that holds the live swap (`busy` in live.js) also needs the no-stream 60 s reload (`holdReload` in home.js) → the two holds are separate lists; change both.

Proof: live.js/home.js holds gone: git grep -n holdReload -- . ':!docs' finds nothing. Second check: git grep holdReload finds nothing; home/ has no live.js or home.js.

**R39** · removed-code · under "codex-approve-from-home (2026-12-16)"
> - A wrap loop that cuts `row[:width]` never ends at a width of 0 or less → check the width before the loop; a width comes from a multiplexer unchecked (review of PR #705).

Proof: screen wrap loop gone: git grep -n '\[:width\]' -- . ':!docs' ':!engine/docs' finds nothing. Second check: git grep '[:width]' finds nothing; no width-driven cut loop found in engine/muster.

**R40** · held · under "web-home-agent-link (PR #689, 2026-12-16)"
> - A callback the Herdr mod gives `cx.timer.every` calls Herdr functions that can throw (a terminal that closed) → wrap its body in try/catch; the plan's code had none and two reviewers found it.

Proof: herdr/mods/forge-open/open-mark.test.js "a look where Herdr throws loses only that look" (the one mod timer). Second check: open-mark.test.js:76 makes herdr.run throw; herdr/mods/forge-open/main.js:14 is the only mod timer and its try has the reason in a comment.

**R41** · repeat · under "release-edges (PR #757, 2026-12-17)"
> - An added status projection changes both engine and Home contract fixtures → update both contract assertions with the projection.

Proof: docs/learnings/home.md ## stop-run: 'Home: an additive field changes both the engine fixture shape'. Second check: twin home.md:253 (stop-run) is keep and says the same: update both engine fixture and Home key check.

**R42** · repeat · under "web-home-client-app-6 (PR #800, 2026-12-18)"
> - the old page's stream had no first `changed`, so a change between the page's fetch and the stream's first digest was missed until the next one → a view that fetches and then opens a stream needs one `changed` at the first digest

Proof: docs/learnings/home.md ## web-home-client-app-4: 'A stream that says "changed" compares with its own first digest'. Second check: twin home.md:326 (client-app-4) is keep and says the same first-digest rule.

**R43** · repeat · under "home-data (PR #858, 2026-12-22)"
> - A fix of a false "Claude is offered" went into one of the two callers of the same fallback → the review found the other (Sandboxed) with the same fault. Fix the function that gives the fallback, not the caller that was reported.

Proof: docs/learnings/runs.md:271: 'A human's rule put in one caller (inbox.stale) missed the other caller'. Second check: twin runs.md:271 is keep: put the rule in the shared function and grep callers.

### multiplexers.md

**R45** · repeat · under "issue-cleanup (#38, 2026-11-07)"
> - A local `exec` rejects on a missing cwd (herdr.d.ts), so a local git call that "failed" is a verdict (the folder is gone) while a remote one is not (the machine may be unreachable) → branch on `machine` before treating a rejected exec as "keep the last data".

Proof: docs/learnings/multiplexers.md, support-connected-machines, 'exec rejecting means two things' (also covers the remote 'could not run' case). Second check: twin multiplexers.md:16 is keep: missing cwd locally vs unreachable remote, branch on machine.

**R46** · repeat · under "show-pane-remote (2026-11-29)"
> - A show pane started while the phone is viewing its space fails terminal-browser's graphics check ("Unsupported terminal", exit 1) → open it while the desktop is viewing that space. Reproduced 3 times, from both the spike and the main checkout.

Proof: docs/learnings/multiplexers.md, show-pane-graphics-race, 'A show pane dies about 0.1 s after it opens' (same failure; it names this case and the PIXEL_SKIP fix). Second check: twin multiplexers.md:115 is keep, names this phone case and gives the cause and PIXEL_SKIP fix.

**R47** · removed-code · under "show-pane-remote (2026-11-29)"
> - A page pane's `serve` process keeps the `show.mjs` it started with, and rewrites `.html`/`.v.js` on every view change → a newer `open` and an older `serve` race on the same files (the live charter pane still runs the 0.6.0 serve). Any change to the page's file contract has to tolerate an old serve, or restart the pane.

Proof: show.mjs and the .v.js page files (show moved to jasonrr/show): git grep -n -e 'show\.mjs' -e '\.v\.js' -- . ':!docs' finds nothing. Second check: git grep 'show\.mjs' and '\.v\.js' outside docs finds nothing; show is a separate repo.

**R48** · removed-code · under "show-local-window (PR #73, 2026-11-29)"
> - `terminal.park` answered without an error but did not take in one of three live opens (manual park right after worked) → a park is not proven by its reply; check the pane is gone (issue #78).

Proof: terminal.park: git grep -n -e 'terminal\.park' -e 'terminal park' -- . ':!docs' finds nothing. Second check: git grep 'terminal\.park'/'terminal park' finds nothing; proof-by-reply rule survives in multiplexers.md:115.

**R50** · repeat · under "muster: orca-host-live (2026-12-02)"
> - Replacing a platform's own command because it failed → a two-step removal of our own was built, reviewed and had four findings parked, then the cause was the version mismatch and the human chose the native command back (it may do more in Orca's UI than we can see); check versions and restart before writing a replacement.

Proof: docs/learnings/multiplexers.md, multiplexer-adapters, 'That hang was not the command: the CLI was newer than the running app' (compare versions, restart before replacing). Second check: twin multiplexers.md:82 is keep: compare versions and restart before replacing a platform's own command.

**R51** · repeat · under "one-rule-for-a-runs-worktree (PR #711, 2026-12-16)"
> - Home: a comment said `git worktree remove` refuses "unsaved files" → it refuses only tracked edits and untracked files; ignored files (.env, build output) are deleted with the worktree. Say which kind when a rule leans on git refusing.

Proof: docs/learnings/multiplexers.md, herdr-work-panel, '`git worktree remove` without `--force` refuses untracked files but silently deletes ignored ones'. Second check: twin multiplexers.md:7 is keep: remove without --force refuses untracked but silently deletes ignored files.

**R52** · removed-code · under "tmux-adapter (PR #804, 2026-12-18)"
> - A native conditional tmux send can prove delivery of literal bytes but cannot establish a provider turn → retain delivery and role gates until native readiness and owning receipt evidence are available.

Proof: git grep -n -e send-keys -e paste-buffer -- multiplexers/tmux.py engine/muster → nothing: the tmux send route was removed; the receipt rule stays in adapter-launch-conformance. Second check: git grep send-keys/paste-buffer: only tests, READMEs and the ban in multiplexers.test.sh, no tmux send route; receipt rule kept at multiplexers.md:203.

**R53** · repeat · under "tmux-harness-parity (PR #815, 2026-12-19)"
> - A scratch clone under the temporary folder raises Claude's folder trust dialog → use an empty folder inside a checkout that is already trusted.

Proof: docs/learnings/tests.md, "muster: orca-host (PR #73, 2026-11-12)", "A live test on a fresh untrusted repo leaned on Orca..." (run live agents where Claude already trusts). Second check: twin tests.md:65 is keep: run live agents in a repo Claude already trusts.

**R55** · repeat · under "direct-start-herdr (PR #830, 2026-12-20)"
> - While an agent exits, the pane's foreground passes through `stty` and `path_helper` before the login shell settles → wait for the pane's own shell; never judge one reading.

Proof: multiplexers.md, "direct-start-herdr (PR #830, 2026-12-20)", "A live case passed in one run and failed in the next..." (same shell transients; settle time, repeated live). Second check: twin multiplexers.md:313 is keep and fuller: stty/path_helper transients, settle time.

### plans-and-reviews.md

**R56** · removed-code · under "show-local-window (PR #73, 2026-11-29)"
> - A plan probe that fakes a header window's mirror with `sh -c 'echo …; sleep'` → the header's own kept-window guard (`check(mirror, ["mirror", serve])`) says "no" and closes the window at once, and closing an overlay window removes its terminal; a probe for a view with a self-check must satisfy that check (here argv `sh -c … sh mirror <serve>`).

Proof: show's header window moved to jasonrr/show; git grep -n -e 'kept-window' -e 'overlay window' -e 'header window' -- . ':!docs' ':!engine/docs' ':!home/vendor' finds nothing. Second check: git grep 'kept-window'/'overlay window'/'header window' finds nothing; show left the repo.

**R57** · held · under "muster: activation-after-merge (2026-10-21)"
> - A prompt edit committed straight to main without `MUSTER_REGOLD=1` (1296583, c459877) → main carried two failing tests (`test_brief_keeps_forbidden_list`, the prompt goldens) until the next prompt change; regenerate the goldens and fix the needles in the same commit as any prompt edit.

Proof: engine/tests/test_prompts.py::test_prompts_match_pre_refactor_output fails on stale goldens and names MUSTER_REGOLD; CI runs it on every PR and push. Second check: engine/tests/test_prompts.py:40-48 fails on stale goldens and names MUSTER_REGOLD in its docstring.

**R58** · repeat · under "orchestrator (PR #173, 2026-12-01)"
> - An implementer brief that only cites the standard's "test first" line → sonnet implementers wrote tests and code in one pass on T2 and T3; an explicit "paste the failing output before production code" line in the brief fixed it from T4 on.

Proof: plans-and-reviews.md, fewer-stops, 'Sonnet implementers skipped the failing-first run twice'. Second check: twin plans-and-reviews.md:100 is keep: brief says run the failing test first and report its output.

**R59** · held · under "decide-together (PR #188, 2026-12-01)"
> - `.claude/dev-loop.md` is tracked in this repo, though AGENTS.md and the skills call it gitignored → a rule that reads the level from "the dev-loop file here" lets a branch set its own level; check `git ls-files .claude` before trusting a config file as the operator's (#191).

Proof: hooks/session-start.test.sh 'The mode is main's, never the branch's own (issue 191)' (hooks/dev-loop.sh prints main's copy only). Second check: hooks/session-start.test.sh:54-68 fails if a branch copy of dev-loop.md counts; hooks/dev-loop.sh reads main's only.

**R60** · held · under "agent-models (PR #200, 2026-12-02)"
> - A skill that reads a new line from the gitignored dev-loop file inherits whatever seeding that skill does: build and review-branch copy the file into a fresh worktree, plan does not → a new dev-loop line read by plan is silently absent in a /forge:start worktree (issue #204).

Proof: no skill copies the file now: hooks/dev-loop.sh:40 reads the main checkout's untracked file; hooks/session-start.test.sh 'a linked worktree gets the main checkout's untracked file'. Second check: session-start.test.sh:82-85 (linked worktree reads main checkout's file) and home/contract.test.js:250 (plan uses the one reader); no skill copies the file.

**R62** · held · under "web-home (PR #347, 2026-12-06)"
> - The plan's home/AGENTS.md text names three lock controls, but server.js also checks the Host on the local port (against DNS rebinding) → a later agent that trusts the list could remove that check; the next change to home/AGENTS.md should name it.

Proof: home/AGENTS.md:11 now names the Host check and DNS rebinding; home/server.test.js gate test expects 403 for a foreign Host. Second check: home/AGENTS.md:11 names the Host/DNS-rebinding check; home/server.test.js:58 expects 403 for a foreign Host.

**R63** · repeat · under "stop-run (PR #715, 2026-12-16)"
> - muster: a new command also changes the exact dispatch table in `tests/test_cli.py` → include that file in the command's scoped verification.

Proof: plans-and-reviews.md, acp-relay, 'a task that adds a subcommand named `cli.py`' (also engine/tests/test_cli.py WIRED). Second check: twin plans-and-reviews.md:225 is keep: WIRED in tests/test_cli.py, name the file in the plan.

### relay.md

**R66** · held · under "muster: relay-folder-is-the-worktree (PR #612, 2026-12-14)"
> - A session that itself runs on a relay has `MUSTER_RELAY` set → `muster relay answer` refuses it, and `test_the_answer_command_sends_a_choice_or_a_boolean` fails there; run the engine suite with `env -u MUSTER_RELAY -u MUSTER_PANE`.

Proof: engine/tests/conftest.py:17-18 pops MUSTER_PANE and MUSTER_RELAY, so test_serve.py::test_the_answer_command_sends_a_choice_or_a_boolean no longer sees them. Second check: engine/tests/conftest.py pops MUSTER_RELAY/MUSTER_PANE and scripts/test-engine.sh:21 unsets them, so no manual env -u is needed.

**R68** · held · under "relay-question-tool (issue #898, 2026-12-23)"
> - muster: with `elicitation.form` announced, an MCP server's own form comes by the same method and can use the same field names → it would pass as the agent's question; only the agent's form has a `toolCallId`, so ask for that.

Proof: engine/tests/test_relay.py::test_a_form_that_is_no_question_of_the_agent_is_declined (MCP form with no toolCallId); refusal engine/muster/relay.py:448. Second check: engine/tests/test_relay.py parametrize has an MCP form with question_0 and no toolCallId; refusal in relay.py questions_of.

### releases-and-github.md

**R69** · repeat · under "import-muster (PR #80, 2026-11-29)"
> - `gh pr view` prints a multi-line hint to stderr when its output is captured → a body read with stderr merged gets the hint pasted into the pull request on the next edit; read it with `2>/dev/null`.

Proof: docs/learnings/releases-and-github.md, ## pr-body-hint (PR #879, 2026-12-22), ""Read the body with `2>/dev/null`" was written here". Second check: twin releases-and-github.md:225 is keep with the stronger rule (use the script); hooks/pr-tasks.test.sh fails if the stderr hint reaches the body.

**R70** · held · under "muster: automatic approvers (issue #2, 2026-10-08)"
> - A rule that requires "both labels" from one dict keyed by label name → an entry whose label equals the main label collapses it to one label event, silently weakening the rule; reject the collision in `config.require()`, and reject unknown entry keys so a typo (`lable`) cannot silently fall back to the default.

Proof: engine/tests/test_config.py:159 test_require_rejects_a_malformed_auto_approver (cases label 'Agent-Ready' and 'lable'); refusal engine/muster/config.py:121-130. Second check: engine/tests/test_config.py parametrize includes label 'Agent-Ready' and key 'lable'; refusal in config.require.

**R71** · repeat · under "agent-models (PR #200, 2026-12-02)"
> - `gh pr view --json body` read through a tool that merges stderr into stdout picks up gh's "hint: … gh event listen" notice, and writing that back with `gh pr edit --body-file -` stacks the notice into the PR body each tick → read the body with `2>/dev/null` before editing it.

Proof: docs/learnings/releases-and-github.md, ## pr-body-hint (PR #879, 2026-12-22), ""Read the body with `2>/dev/null`" was written here". Second check: twin releases-and-github.md:225 (## pr-body-hint, marked keep) carries the 2>/dev/null rule and supersedes it with a script; stderr-merge cause also in hooks/pr-tasks.sh:5-6.

**R72** · held · under "muster-configure (PR #212, 2026-12-02)"
> - A "use your gh login?" confirm that defaults to yes when a value is already set lets Enter replace the approver → default a replacing confirm to no when the file already has a value.

Proof: engine/tests/test_configure.py test_a_different_gh_login_does_not_default_to_replacing_the_approver (asserts confirm default False). Second check: test_configure.py:106-110 asserts ask.defaults[0] is False for a differing gh login; code configure.py:194-195.

**R73** · held · under "muster-configure (PR #212, 2026-12-02)"
> - tomlkit `doc[key] = list` drops the comments inside the old array → a configure step that promises to keep comments must edit arrays in place (issue #213).

Proof: engine/tests/test_configure.py test_changed_array_keeps_comments and test_removed_array_entries_keep_comments. Second check: test_configure.py:177-213 assert comments survive changed and removed array entries via configure.apply.

**R74** · held · under "ci-and-production-releases (PR #279, 2026-12-04)"
> - A next version committed after each release gives two merged changes one number → let Claude Code use the commit id.

Proof: scripts/publish.test.sh:45 jq asserts .claude-plugin/plugin.json has no version. Second check: scripts/publish.test.sh:45 (under set -euo pipefail) fails if .claude-plugin/plugin.json gets a version.

**R75** · repeat · under "web-home-track-page (PR #542, 2026-12-12)"
> - `gh` can print `hint:` lines on stderr → a body read with stderr merged and then written back puts them in the pull request; read with `2>/dev/null`.

Proof: docs/learnings/releases-and-github.md, ## pr-body-hint (PR #879, 2026-12-22), ""Read the body with `2>/dev/null`" was written here". Second check: twin releases-and-github.md:225 (## pr-body-hint, marked keep) carries the 2>/dev/null rule and supersedes it with a script; stderr-merge cause also in hooks/pr-tasks.sh:5-6.

**R76** · repeat · under "full-access-release (PR #589, 2026-12-14)"
> - `gh pr view` can print a hint on stderr, and a shell tool that merges stderr into stdout put that hint into the pull request body → read the body with `2>/dev/null` before it is written back.

Proof: docs/learnings/releases-and-github.md, ## pr-body-hint (PR #879, 2026-12-22), ""Read the body with `2>/dev/null`" was written here". Second check: twin releases-and-github.md:225 (## pr-body-hint, marked keep) carries the 2>/dev/null rule and supersedes it with a script; stderr-merge cause also in hooks/pr-tasks.sh:5-6.

**R77** · held · under "forge-restart (PR #787, 2026-12-18)"
> - muster: `muster serve` keeps the environment of the shell that started it and gives it to every agent → a new command that starts the server from an agent's shell must not pass on that session's own variables (`SESSION_VARS`)

Proof: engine/tests/test_relay.py test_the_adapter_gets_no_session_variable_of_the_shell_that_started_the_server; filter engine/muster/relay.py:1060. Second check: test_relay.py:418-426 sets every SESSION_VARS name and fails if any reaches the adapter; filter relay.py:1060.

**R78** · repeat · under "web-home-client-app-3 (PR #793, 2026-12-18)"
> - `gh` prints hint lines on stderr, and a shell helper that merges stderr into stdout put them in the pull request's text → read a body with `2>/dev/null` before you write it back.

Proof: docs/learnings/releases-and-github.md, ## pr-body-hint (PR #879, 2026-12-22), ""Read the body with `2>/dev/null`" was written here". Second check: twin releases-and-github.md:225 (## pr-body-hint, marked keep) carries the 2>/dev/null rule and supersedes it with a script; stderr-merge cause also in hooks/pr-tasks.sh:5-6.

### runs.md

**R79** · removed-code · under "muster: 2026-10-07 carried from rc-intake docs/learnings.md"
> - Trusting `kanban show --json` for the block kind → it lacks `block_kind`; read it from the board sqlite read-only.

Proof: Hermes kanban CLI/board gone; `git grep -n -F 'kanban show' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: git grep -i kanban outside docs: only GLOSSARY.md and glossary.test.sh retired word; inbox.py block_kind is muster's own record.

**R80** · removed-code · under "muster: run topics (issue #24, 2026-10-09)"
> - Hermes's Telegram sends retry a gone thread without it (to General), and `SendResult` does not say which thread a message landed in → muster cannot tell from a send that a topic was deleted; probe the topic itself (`reopen_forum_topic`: TOPIC_NOT_MODIFIED when open, "thread not found" when deleted), and never answer a muster message found outside its topic.

Proof: Hermes Telegram sends/reopen_forum_topic gone; `git grep -n -i telegram -- 'engine/muster/*.py' home hooks pi skills scripts` finds nothing. Second check: git grep -i 'telegram|forum' outside docs: only gitleaks.toml and test fixtures, no channel code; reopen_forum_topic 0 hits.

**R81** · removed-code · under "muster: run topics (issue #24, 2026-10-09)"
> - A subscription with `--chat-type forum` → the coordinator's wake gets session `…:forum:<chat>:<thread>` while the human's replies in that topic are `…:group:…` (the adapter builds inbound sources with "group"); keep the configured chat_type and add only `--thread-id`.

Proof: Telegram/forum subscriptions gone; `git grep -n -i telegram -- 'engine/muster/*.py' home hooks pi skills scripts` finds nothing. Second check: git grep -i 'telegram|forum' outside docs: only gitleaks.toml and test fixtures, no channel code; forum subscriptions gone.

**R82** · removed-code · under "muster: run topics (issue #24, 2026-10-09)"
> - Presenting a request the moment its new topic exists, then running the repair that re-presents the run's open requests → the prompt was sent twice; hold presentation until the repair for that thread has run.

Proof: run topics gone; `git grep -n -i telegram -- 'engine/muster/*.py' home hooks pi skills scripts` finds nothing. Second check: git grep -i 'telegram|forum' outside docs: only gitleaks.toml and test fixtures, no channel code; no run topics or topic repair.

**R83** · removed-code · under "muster: labelled buttons (issue #22, 2026-10-09)"
> - A topic name built from the readable title alone (`app#24 Fix it`) → two runs with the same title match the same topic-created notice and can adopt each other's topic; end every name with the ledger id and ignore a notice that matches more than one run.

Proof: Telegram topic names gone; `git grep -n -i telegram -- 'engine/muster/*.py' home hooks pi skills scripts` finds nothing. Second check: git grep -i 'telegram|forum' outside docs: only gitleaks.toml and test fixtures, no channel code; no topic names or topic notices.

**R84** · removed-code · under "muster: labelled buttons (issue #22, 2026-10-09)"
> - Hermes's `create_handoff_thread` returns None for every failure, including a timeout after Telegram made the topic → a retry on None can make a second topic; call create once per destination and, without the notice, fall back rather than retry.

Proof: Hermes topic API gone; `git grep -n -F 'create_handoff_thread' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: git grep create_handoff_thread: 0 hits.

**R85** · removed-code · under "muster: retired run topics (issue #28, 2026-10-10)"
> - A topic retired only by the step that removes the worktree (cleanup's `conversation.finish`) → a ledger archived by hand, or a workspace removed by hand, left its topic `open`, and the deleted-topic probe made a new one when the human deleted it; gate every create and reopen on a fresh board read of the ledger (`archived` → delete, never recreate), and write `closed`/`deleted` only after Telegram confirms the call.

Proof: run topics gone; `git grep -n -i telegram -- 'engine/muster/*.py' home hooks pi skills scripts` finds nothing. Second check: git grep -i 'telegram|forum' outside docs: only gitleaks.toml and test fixtures, no channel code; cleanup.py 'no topic' is only a message string.

**R86** · removed-code · under "muster: retired run topics (issue #28, 2026-10-10)"
> - Treating "no such task" from `hermes kanban show` as archived → a gateway pointed at the wrong board (or HERMES_HOME) would read every run as gone and delete every topic; delete only on an explicit `archived`.

Proof: topic retirement by board read gone; `git grep -n -F 'kanban show' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: git grep 'kanban': no board read left; topic retirement gone.

**R87** · removed-code · under "muster: duplicate error reports (issue #34, 2026-10-16)"
> - A first design keyed duplicates on arrival time (60 min window) → it holds every unrelated report in the window and still cannot tell one incident from two; the human redirected to a cheap model judgment through Hermes's own `ctx.llm` + `register_auxiliary_task`, with the live run's agent making the final call.

Proof: Hermes duplicate-report judgment gone; `git grep -n -F 'register_auxiliary_task' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: register_auxiliary_task 0 hits; no error-report/incident dedup in engine/muster.

**R88** · removed-code · under "muster: duplicate error reports (issue #34, 2026-10-16)"
> - Blocking a held card `--kind needs_input`, then unblocking it on release → the run's own later `needs_input` block sends the card to triage (same-kind re-block); hold with a generic block.

Proof: card block kinds/triage gone; `git grep -n -i kanban -- engine/muster` finds nothing. Second check: triage is kanban behaviour; engine/muster states.block has no triage or same-kind re-block (grep triage: 0).

**R89** · removed-code · under "muster: slack-working-and-review-order (2026-10-20)"
> - A coordinator review woken by a kanban card in a Slack thread → Hermes posts its tool-activity bubble at the coordinator's first tool call, so Muster's finished review always lands below it (Slack orders replies by post time), and `display.platforms.slack.cleanup_progress` likely never fires for these turns (an authority-admitted wake replies through `session_ingress.deliver_response`, which skips the post-delivery callbacks); lead to the review from the thread parent instead of trying to reorder replies.

Proof: Slack thread ordering gone; `git grep -n -F 'cleanup_progress' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: git grep -i 'slack' outside docs: only gitleaks.toml, a load.js/test fixtures, no channel code; cleanup_progress 0 hits.

**R90** · removed-code · under "muster: slack-working-and-review-order (2026-10-20)"
> - Adding a field to the Slack thread parent that appears after the status line was edited (the review's permalink) → `gateway.scan` runs `progress_pass` before it presents requests and `progress.due` only re-edits on new text, so the parent would never show it; refresh the parent where the field is saved.

Proof: Slack thread parent gone; `git grep -n -F 'progress_pass' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: git grep -i 'slack' outside docs: only gitleaks.toml, a load.js/test fixtures, no channel code; progress_pass 0 hits.

**R91** · removed-code · under "muster: markdown-decision-attachments (2026-10-20)"
> - Trusting Hermes's public `adapter.send_document` result → on a failed upload both the Slack and Telegram adapters post a "couldn't send file" notice and return that notice's `success=True`, so a caller would claim a file the human never got; Slack uploads through Bolt's `files_upload_v2` (it raises), Telegram through `hermes_private.send_document` with an `on_error` that returns the failure.

Proof: Slack/Telegram attachments gone; `git grep -n -F 'send_document' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: send_document 0 hits; git grep -i 'slack' outside docs: only gitleaks.toml, a load.js/test fixtures, no channel code;.

**R92** · removed-code · under "muster: markdown-decision-attachments (2026-10-20)"
> - Expecting a permalink from `files_upload_v2` → `files.completeUploadExternal` answers only `{id, title}` per file; ask `files_info` for the permalink, and say "the files in this thread" without it.

Proof: Slack upload gone; `git grep -n -F 'files_upload_v2' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: files_upload_v2 and files_info 0 hits.

**R93** · removed-code · under "muster: markdown-decision-attachments (2026-10-20)"
> - Recording only which files a Telegram card got → a deleted topic remade by the repair re-presents the card in the new topic, which then said "the Markdown files above" over none; record the topic with the files and send them again when the card's topic differs.

Proof: Telegram file cards gone; `git grep -n -i telegram -- 'engine/muster/*.py' home hooks pi skills scripts` finds nothing. Second check: git grep -i 'telegram|forum' outside docs: only gitleaks.toml and test fixtures, no channel code; no file cards.

**R94** · removed-code · under "muster: slack-acceptance (2026-10-20)"
> - The "slack-working-and-review-order" guess that `cleanup_progress` never fires for wake turns → wrong: against a real gateway the coordinator's bubble is posted and deleted within a second of its turn; the stale reply that stays is the notifier's "🔍 … is reviewing" ping, on both the design and the PR path.

Proof: Slack wake-turn bubble gone; `git grep -n -F 'cleanup_progress' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: cleanup_progress 0 hits; Slack wake bubble gone.

**R95** · removed-code · under "muster: stale-review-notices (2026-10-20)"
> - A card subscribed `notify+wake` → Hermes's notifier posts its completion as a thread reply that Muster never gets an id for, so it can never be retired. For a notice the status message already carries, subscribe `wake` (Hermes still wakes the coordinator with the summary as handoff), and switch a long-lived card's mode in place with `notify-subscribe` naming only its row key and `--delivery-mode` (last-write-wins).

Proof: Hermes card subscriptions gone; `git grep -n -F 'notify-subscribe' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: notify-subscribe 0 hits; no Hermes notifier.

**R97** · removed-code · under "muster: hermes-update-2026-11-01 (PR #72, 2026-11-01)"
> - A card has a second text besides its blocks: `shared.fallback` builds the notification/screen-reader text from the raw question → redacting only `render`/`buttons` left the secret in the push notification; any display rule must cover `fallback` too.

Proof: Slack blocks/notification text gone; `git grep -n -F 'shared.fallback' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: shared.fallback 0 hits, no Slack/push text; generic 'redact every string that leaves' is kept at harnesses.md:217.

**R98** · removed-code · under "muster: activate-alert-pr-link (2026-11-14)"
> - A link saved only in a card's body (the Activate card's "ledger … | <url> | head …") never reaches the human: Hermes's needs-input alert shows just the title and the block reason → anything the human must act on from the alert goes in the block reason.

Proof: Hermes card alerts gone; `git grep -n -i -e hermes -e kanban -- engine/muster/'*.py'` finds nothing. Second check: Hermes needs-input alert gone (git grep kanban/hermes: no alert code in engine/muster).

**R99** · removed-code · under "muster: standalone-muster (PR #89, 2026-11-21)"
> - A CLI answer path built on `decisions.answer_part` must skip "duplicate" slots as the channels do, and the channels' "covered Approval" rule lives only in `gateway.S.covered` (memory) → any new decision surface has to re-derive it from `decisions.approval_slot`; a public helper in decisions.py would stop the drift.

Proof: chat channels and gateway.S.covered gone; `git grep -n -F 'approval_slot' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: approval_slot 0 hits, no gateway/channels; skipping answered slots is now inbox.slots and inbox.py:399.

**R100** · removed-code · under "muster: home-stale-runs (2026-12-01)"
> - muster: cleanup's `settle()` walked only `conversation.every()` (runs with a chat topic) → on a machine with no chat channel no finished run was ever retired, `status --json` kept every old run, and Forge Home showed weeks of merged work as In progress and stale blocked runs as Needs you. It now walks every run record too.

Proof: chat-topic run index gone; settle walks run records; `git grep -n -F 'conversation.every' -- engine/muster engine/tests home hooks skills scripts` finds nothing. Second check: conversation.every 0 hits; no chat-topic run index left.

**R101** · removed-code · under "muster: blocked revision (PR #169, 2026-12-01)"
> - A file that remembers which card muster opened is lost by one failed `block` or `archive` between the two writes → ask the board instead: the card's block comment already says what opened it, and a retry reads the same answer.

Proof: card board and card comments gone; `git grep -n -i kanban -- engine/muster` finds nothing. Second check: git grep -i kanban: no card board or card comments left.

**R102** · held · under "secret-masking (2026-12-16)"
> - A secret pattern that starts with \b misses a token right after an escape a repr writes (\n, \x0b): the escape ends in a letter, so there is no word break → redact.GITHUB also starts after those escapes.

Proof: engine/tests/test_core.py test_any_secret_right_after_an_escape_is_hidden_on_a_card and test_a_github_token_right_after_an_escape_in_a_repr_is_redacted. Second check: test_core.py:240-255 fail if a token after an escape shows; reason is also in comments at redact.py:13-18.

**R103** · held · under "secret-masking (2026-12-16)"
> - A masked label can match two raw choices (two tokens that differ only in the secret) → decisions.shown numbers a repeat " (2)", so each shown label maps back to one choice.

Proof: engine/tests/test_inbox.py test_two_choices_that_mask_alike_are_told_apart_and_each_answers_its_own. Second check: test_inbox.py:68-81 fails if two masked-alike labels are not numbered or map to the wrong raw choice.

**R106** · held · under "muster: engine-lose-work (PR #764, 2026-12-17)"
> - tomlkit arrays include standalone comment groups with Null values → collecting comments by value-not-None alone duplicates them on every configure save; distinguish actual value groups and test repeated saves plus shrinking to empty.

Proof: engine/tests/test_configure.py test_array_comments_are_not_duplicated. Second check: test_configure.py:216 test_array_comments_are_not_duplicated counts each comment once; Null filter at configure.py:48 fails it if dropped.

### sandbox.md

**R108** · held · under "muster: codex-roles (PR #120, 2026-11-29)"
> - Resolving a writable path to its real path turns a folder the agent can replace with a link into a write grant on the link's target → refuse a writable path that is itself a link before resolving anything.

Proof: engine/tests/test_kinds.py::test_a_write_path_that_is_a_link_is_refused_... and ..._pi_or_omp_role_..._is_a_link_is_refused_...; codex.py:145, pi.py:240. Second check: test_kinds.py:264 and :863 refuse linked write paths (codex, pi, omp) and nothing is written; reason in comment at codex.py:138.

**R109** · held · under "muster: timeout-kills-group (2026-12-01)"
> - core.run's timeout killed only the program it started → under srt, the sandboxed bash and uv lived on holding the worktree's .venv lock, so every `muster recover` hung on that lock and timed out again. A command now runs in its own process group, and a timeout kills the group.

Proof: engine/tests/test_core.py::test_a_timeout_stops_everything_the_command_started; engine/muster/core.py:166-171. Second check: test_core.py:781 fails if the child outlives the timeout; reason is in the core.run comment.

**R110** · held · under "muster: timeout-kills-group (2026-12-01)"
> - After a group kill, waiting on the pipes (communicate) still hangs when a grandchild left the group with setsid and keeps them open → wait on the process (proc.wait()), never on its output.

Proof: engine/tests/test_core.py::test_a_timeout_returns_even_when_a_grandchild_left_the_group; engine/muster/core.py:175. Second check: test_core.py:283/798 fail if a setsid grandchild's pipes block the timeout path; interrupt path reason kept in core.py comment.

**R111** · held · under "muster: srt-tmpdir (2026-12-06)"
> - srt sets the walled command's TMPDIR to $CLAUDE_CODE_TMPDIR, else /tmp/claude, and nothing creates /tmp/claude (Claude Code now uses /tmp/claude-<uid>) → every verify command that makes a temp file fails inside the wall with "mkdtemp ... No such file or directory" while it passes outside; muster/sandbox.py env() and the pi and omp role_env name CLAUDE_CODE_TMPDIR.

Proof: engine/tests/test_role_sandbox.py:46-47 and test_kinds.py:960 assert CLAUDE_CODE_TMPDIR names the run tmp; why is in sandbox.py:61. Second check: test_role_sandbox.py:47 and test_kinds.py:960 hold CLAUDE_CODE_TMPDIR; why is in the sandbox.env docstring.

### tests.md

**R112** · removed-code · under "import-muster (PR #80, 2026-11-29)"
> - A plan's time budget measured on a machine without Hermes's `.venv` does not hold where the real `hermes` CLI is present: `engine/tests/test_kanban_contract.py` drives it in a fresh home per test (10 to 15 s each) and the suite takes 6 to 7 minutes → budget whole-suite runs at 8 minutes and use single-file runs in task Verify lines.

Proof: test_kanban_contract.py and Hermes .venv gone: ls engine/tests/test_kanban_contract.py fails; git grep -n -e KANBAN_LIVE -e test_kanban_contract.py -- . ':!docs' ':!engine/docs' -> only old plans. Second check: git grep KANBAN/test_kanban_contract outside docs: nothing; budget is only about that suite.

**R113** · removed-code · under "muster: channels implementation (issue #43, 2026-10-17)"
> - A test that patches the conversation clock (`shared.now`) for `closed_at` while requests stamp `created_at` with the real `time.time()` → every request looks newer than any close, so an "older than the close never reopens" test passed through the reopen path; set the patched clock from `time.time()` where both timestamps meet.

Proof: conversation clock and channels gone: git grep -n -e shared.now -e closed_at -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep shared.now/closed_at outside docs: nothing; rule is about the gone conversation clock.

**R114** · removed-code · under "muster: clear-decision-messages (2026-10-19)"
> - A gateway test whose tap now reaches `decisions.run_of` or `obsolete` → it runs the real `hermes kanban` / `gh` CLI, which is slow enough to time out a 2 s wait; stub both in any test that drives a send-back through the gateway.

Proof: gateway and `hermes kanban` gone: git grep -n -e 'hermes kanban' -e gateway_up -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep 'hermes kanban'/gateway_up: nothing; conftest sets decisions.ASK_GITHUB False.

**R115** · removed-code · under "muster: slack-acceptance-design (2026-10-20)"
> - Muster's tests used `fake_slack` plus `fake_hermes.Subs`, which records subscriptions but posts no ping → Hermes-owned messages (the notify+wake "🔍 is reviewing" ping, the coordinator's tool-progress bubble) existed in no test, so a stale review line and a leftover bubble passed every suite. Test the thread with Hermes's real gateway and Slack adapter against its own stand-in, and assert the exact visible set of messages.

Proof: git grep -n -e fake_slack -e fake_hermes -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep fake_slack/fake_hermes: nothing; Hermes Slack messages only.

**R116** · removed-code · under "muster: slack-acceptance (2026-10-20)"
> - Hermes's e2e harness gives the child gateway `HOME=<tmp>` and `HERMES_HOME=<tmp>/.hermes` → Hermes takes that for the native default home, gives it the bare `ai.hermes.gateway` label, finds the real account's plist (it reads `pwd`, not `HOME`) and refuses to start while production's gateway runs; give the child its own `HOME` apart from the gateway home.

Proof: git grep -n -e HERMES_AGENT_DIR -e ai.hermes.gateway -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep HERMES_AGENT_DIR/ai.hermes.gateway: nothing; Hermes launchd behaviour only.

**R117** · removed-code · under "muster: slack-acceptance (2026-10-20)"
> - A dead-port `HTTPS_PROXY` with loopback in `NO_PROXY` → Hermes's Slack adapter sets the proxy on its clients explicitly, even for a 127.0.0.1 stand-in, and skips it only when `NO_PROXY` names `slack.com`; list Slack's hosts there and lean on the stand-in's fake token for Slack egress.

Proof: Hermes Slack adapter gone: git grep -n -e NO_PROXY -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep NO_PROXY: nothing; Hermes Slack adapter only.

**R118** · removed-code · under "muster: slack-acceptance (2026-10-20)"
> - A scripted builder that only proposes → Muster's card ends "the builder hasn't asked yet"; a real builder then asks with AskUserQuestion, and its held `PermissionRequest` hook is what receives the approval, so drive both hooks. Likewise set the fake pane idle after a `Stop` hook, or a send-back is refused as "the builder was busy".

Proof: old builder card gone: git grep -n -e "hasn't asked yet" -e fake_hermes -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep "hasn't asked yet"/fake_hermes: nothing; old scripted builder rig.

**R119** · removed-code · under "muster: profile-safe-test-setup (2026-10-22)"
> - A test sandbox that replaced only `HERMES_HOME`/`HERMES_KANBAN_HOME` → run inside a Hermes agent (Bean: `HERMES_PROFILE=bean`), Hermes's `current_profile_name` took the inherited pin over the sandbox home and 72 subscription read-backs failed; a board pin (`HERMES_KANBAN_DB`) could likewise reach the live board once Hermes imports. The sandbox now drops every inherited `HERMES_*`; a test that wants another profile sets its own pin.

Proof: git grep -n -e HERMES_KANBAN_HOME -e HERMES_KANBAN_DB -e current_profile_name -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep HERMES_KANBAN/current_profile_name: nothing; Hermes env pins only.

**R120** · removed-code · under "muster: profile-safe-test-setup (2026-10-22)"
> - Hermes's dev `.venv` editable install maps root modules statically, so a root module added after the install (`hermes_yaml`) is unimportable there while production works (its launcher puts the checkout root on `sys.path`) → conftest appends that root. `hermes --run-module pytest` is not a test runner: with a temporary `HERMES_HOME` it builds a ~1 GB dependency environment per data root, which `tests/test_kanban_contract.py`'s real-CLI fixture also triggers on every test.

Proof: git grep -n -e hermes_yaml -e '--run-module' -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep hermes_yaml/--run-module: nothing; Hermes venv only.

**R121** · removed-code · under "muster: hermes-update-2026-11-01 (PR #72, 2026-11-01)"
> - The acceptance rig called the gateway ready once the Slack socket opened → the local Hermes Slack-health commit (2d7a947838) publishes `retrying` until its first Socket Mode watchdog tick (~15 s), and `decisions.gateway_up` reads the published state, so every lifecycle launch fell back to the channel and the gate failed on both the old and new install. The rig now waits for the published `connected`, as muster does.

Proof: git grep -n -e gateway_up -e Socket.Mode -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep gateway_up/Socket.Mode: nothing; Hermes gateway only.

**R122** · removed-code · under "muster: orca-host (PR #73, 2026-11-12)"
> - A plan's verify command for an opt-in suite (tests/acceptance) copied only the opt-in flag → it fails at import without HERMES_AGENT_DIR; copy the whole invocation from the suite's README.

Proof: tests/acceptance gone: git grep -n -e HERMES_AGENT_DIR -- . ':!docs' ':!engine/docs' -> nothing; ls engine/tests/acceptance fails. Second check: engine/tests/acceptance is gone; general rule survives in keep lesson plans-and-reviews.md:80 (run each Verify to its end).

**R123** · removed-code · under "muster: clarify-attempt-text-response (2026-11-19)"
> - `tests/test_hermes_private.py` reads the local `~/.hermes/hermes-agent` checkout, so it fails on unchanged main whenever that checkout drifts (here `send_clarify` and `send_document` shapes) → run it on origin/main before blaming your diff.

Proof: git grep -n -e send_clarify -- . ':!docs' ':!engine/docs' -> nothing; ls engine/tests/test_hermes_private.py fails. Second check: git grep send_clarify: nothing; test_hermes_private.py is gone.

**R124** · held · under "muster: role-contracts (2026-11-28)"
> - Run inside a muster pane (`MUSTER_PANE` set), `tests/test_standalone_e2e.py` fails ("a builder pane cannot answer its own request"), and in this Herdr desktop session `tests/test_bridge.py`'s two self-SIGTERM tests hang, on unchanged main too → run the suite with `env -u MUSTER_PANE` (and `-u MUSTER_RELAY` in a relay session) and `-k "not sigterm and not pane_answering_as_the_hook"` there, and say so.

Proof: scripts/test-engine.test.sh lines 21-23: fails unless test-engine.sh unsets MUSTER_PANE and MUSTER_RELAY; its -k filter is retired by muster-cutover. Second check: scripts/test-engine.test.sh asserts pane=unset relay=unset; conftest pops both; -k advice retired by keep lesson tests.md:101.

**R125** · repeat · under "muster: role-pipeline (PR #102, 2026-11-28)"
> - An expected-failure list made the suite green and hid two tests failing for a real reason (a changed private Hermes shape) → triage such a list by cause before adding to it (issue 103).

Proof: tests.md, muster: test-suite-audit, 'A list of "known failures" marked non-strict xfail'. Second check: twin tests.md:89 is keep and stronger: a test that cannot run fails or skips with its reason, never joins a list.

**R126** · removed-code · under "muster: test-suite-audit (PR #111, 2026-11-29)"
> - A workaround was updated to a private shape that only newer Hermes has → the declared minimum version silently became wrong; a change to hermes_private.py checks the oldest tag `requires_hermes` allows.

Proof: git grep -n -e requires_hermes -- . ':!docs' ':!engine/docs' -> nothing; no engine/muster/hermes_private.py. Second check: git grep requires_hermes: nothing; no hermes_private.py.

**R127** · removed-code · under "faster-engine-tests (2026-11-30)"
> - Each real-Hermes kanban contract test made a Hermes home of about 41k files (69% of a full run's files) → those tests are opt-in with `KANBAN_LIVE=1`, and `publish.sh` sets it.

Proof: git grep -n -e KANBAN_LIVE -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep KANBAN_LIVE: nothing; few-files rule stays in keep lesson tests.md:114.

**R128** · removed-code · under "faster-engine-tests (2026-11-30)"
> - conftest's autouse `sandbox` fixture deletes every `HERMES_*` variable → an opt-in switch named `HERMES_…` silently never turns on; name opt-in switches like `KANBAN_LIVE`.

Proof: git grep -n -e KANBAN_LIVE -- . ':!docs' ':!engine/docs' -> nothing; engine/tests/conftest.py sandbox no longer deletes HERMES_*. Second check: git grep KANBAN_LIVE: nothing; conftest no longer deletes HERMES_*.

**R130** · removed-code · under "muster-configure (PR #212, 2026-12-02)"
> - A helper that runs `config.require()` before `config.load_file()` inherits `standalone = False` and demands the hermes executable → set and restore `config.standalone` too; tests on a machine with Hermes cannot see it, so hide Hermes in the test.

Proof: git grep -n -F -e config.standalone -e 'standalone =' -- . ':!docs' ':!engine/docs' -> nothing. Second check: git grep config.standalone/'standalone =': nothing.

**R131** · removed-code · under "engine-ruff-in-ci (PR #399, 2026-12-07)"
> - A verify command with `-n auto` assumes pytest-xdist in the interpreter `scripts/test-engine.sh` picks; that is Hermes's venv first, which has no xdist → the run fails with "unrecognized arguments: -n". Write plan verifies without `-n auto`, or set `HERMES_PYTHON=engine/.venv/bin/python`. (Since PR #675 the script adds `-n auto` itself, only when xdist imports and no test file is named.)

Proof: git grep -n -e HERMES_PYTHON -- . ':!docs' ':!engine/docs' -> nothing; scripts/test-engine.sh uses only engine/.venv. Second check: git grep HERMES_PYTHON: nothing; test-engine.sh uses engine/.venv and adds -n only with xdist.

**R132** · removed-code · under "one-answer-who-must-act (PR #440, 2026-12-08)"
> - A task Verify that names `tests/acceptance/` cannot pass on a machine whose Hermes venv lacks aiohttp, ruamel and dotenv → only CI (pinned Hermes, `uv sync`) runs it; say so in the plan's Verify rather than list it as a local check.

Proof: ls engine/tests/acceptance fails; git grep -n -e HERMES_AGENT_DIR -- . ':!docs' ':!engine/docs' -> nothing. Second check: engine/tests/acceptance is gone; HERMES_AGENT_DIR grep: nothing.

**R133** · repeat · under "full-access-engine-record (PR #454, 2026-12-09)"
> - A test checks a module-level set that other tests fill → it passes in the serial `scripts/test-engine.sh` and fails in CI's `pytest -n auto`; run the suite once with `-n auto` before the push, or skip such a test under `PYTEST_XDIST_WORKER`.

Proof: tests.md, one-answer-who-must-act, 'A test that reads state other tests filled'. Second check: twin tests.md:154 is keep: module-level set filled by other tests, check with -n auto.

**R134** · repeat · under "faster-test-runs (PR #675, 2026-12-16)"
> - An agent cut the suite's output with `tail`, could not see the pass count, and ran the whole suite again → three 9-minute runs where one was enough. Run the suite once into a log file and read the file.

Proof: tests.md, import-muster, 'A pipe to `tail` hides a long test run'. Second check: twin tests.md:16 is keep: tail hides progress and exit code, write to a file and read it.

### Not removed after the second check

- R26 · home · Adding a control to a footer row whose message is `flex_1` · gpui wording, but 'a row gaining a control: check with longest real data, not empty state' applies to web Home rows; home/layout-check.mjs:35 LONG covers only some and no keep lesson says it (home.md:362 is code lines only)
- R44 · home · The kept text of an editor was updated only when the answe · twin home.md:217 is about the merge base only; it omits 'record what was saved for each save that ran, whatever the screen does next' (closing the editor), a later recurrence
- R49 · multiplexers · An Orca command that never finishes, or an error reply wit · twin multiplexers.md:82 lacks the symptom (error reply with _meta.runtimeId null); grep runtimeId in docs/learnings finds only R49's line
- R54 · multiplexers · `assert "PATH" in env` prints the whole environment when i · twin multiplexers.md:296 is about comparing whole environments; it omits that even a membership assert dumps the whole env (secret leak, recurred after the twin)
- R61 · plans-and-reviews · A plan with a blank line between `## Task N` and its bold · no test or refusal: the fix is only skill text (skills/build/SKILL.md:18); git grep finds no test that runs that command
- R64 · plans-and-reviews · A plan with an empty line between `## Task N` and its bold · no test or refusal: only skill text (SKILL.md:18); standard.md:14 still says title on the next line; no test runs the checklist command
- R65 · relay · a scratch repository for a hook test had no `origin` → `mu · twin harnesses.md:109 says only 'needs an origin URL'; it omits that it must be GitHub-shaped (engine/muster/adhoc.py:70 ORIGIN matches github.com only)
- R67 · relay · A new request field that a long-running engine process (mu · twin relay.md:67 is about relays and registry keys; it does not cover muster serve, the other long-running process this lesson names
- R96 · runs · muster's cards bypass Hermes's `_ask_human`/`clarify_tool` · second half still holds today: core.display masks at render and requests keep raw labels, mapped by index (decisions.py:204,212; inbox.py:47); its only other lesson copy R103 is also being removed
- R104 · runs · muster: queued PR-ending evidence can outlive a reopening · twin runs.md:272 re-reads only the stored state after a slow call; this one also re-reads PR closure and queued evidence (reopening, newer question)
- R105 · runs · muster: a plan task changed a function's signature (`block · twin tests.md:196 is about changed printed output; this one is about a changed signature: grep tests/ for every caller and name each file in Verify
- R107 · runs · A walk of the state map that never loads slowly and has on · home.md:411/413 teach other rules (controls of old data not drawn; distinct value per owner); neither says a state-map walk needs both a slow load and two repositories
- R129 · tests · `contract.test.js` asserts on skill text (argv tables, a s · twin tests.md:291 says run node --test after a skill change; it does not say a plan must list and retarget the skill-text assertions in the same task (grep retarget docs/learnings: no other)
- R135 · tests · Concurrent default pytest runs can finish all cases and th · twin tests.md:114 is about nested pytest; it says nothing of concurrent runs or of taking the process exit over a 100% display
- R136 · tests · Shared pytest numbered-directory cleanup can dominate test · twin tests.md:114 says basetemp for a nested pytest only, not for several agents running large suites (R135, the closer one, is also listed)
- R137 · tests · muster: new tests that were made in the same pass as the d · twin tests.md:61 is about lazily-filled state against pre-fix code; not about writing new tests red before deleting in the same pass

# Home UI and server

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## herdr-work-panel (PR #11, 2026-11-02)

- A gpui-kit mod helper named `close` → Herdr calls `close(cx)` as the View's lifecycle hook when its tab goes away → a helper that runs `tab.close` then closes the *focused* tab, i.e. the agent that opened the check tab, and its space; it killed the build twice. Never name a View method after a lifecycle hook (check AGENTS.md "Cleanup"), and never write an unscoped `tab.close` in a mod or a verify line: close only a captured id.
- A UI that offers per-stage verbs next to a skill that routes by reading → two routers that disagree (the panel said "Resume build" where the skill said review); when a design names one entry verb, every button should call it and only labels may vary.
- gpui flex children default to their content width, so `flex_1().truncate()` text without `.min_w(0)` pushes siblings off the pane instead of truncating → every shrinkable row needs `min_w(0)`; a plan for a gpui view should say so and include a narrow-pane screenshot check (split the check tab's own pane, close the tab by id).

## work-panel-live-state (PR #17, 2026-11-02)

- Repointing the mod symlink at a worktree mid-session → fresh tabs load the new code but the already-docked copy keeps the old build (it does not hot-reload across a symlink target change), and `herdr-app shot` returns the last painted frame, which stops changing when the window is not repainting → a plan that verifies the docked panel should have the human reopen it (or restart the app) after the install step, not try to remount it with `layout.hide`/`layout.show` from the CLI.
- A Done list sourced from `gh pr list --state all` → it includes every author's and every bot's merges; any view built from repo-wide PRs needs an author filter against `gh api user`, decided at design time, not found in review.

## forge-home (PR #29, 2026-11-06)

- `herdr-app check` and `herdr-app status` both pass a mod whose render throws a ReferenceError (a missing import) → only a live render (open the view, take a shot) proves a main.js change; brief implementers to grep every model call against the import line.
- A mounted mod copy keeps old code after a fix even though its error card says "re-renders on the next change" → close and reopen the pane/tab before re-checking.
- The same GitHub repo checked out on two connected machines doubles every per-repo list Home merges (Done showed each PR twice) → when aggregating across machines, dedupe by GitHub identity (nwo / PR url), not by root path.
- A per-key TTL cache with no stale-while-revalidate → every view opened after the TTL waits on the full sequential refetch; paint from the last result first, refresh behind it.

## issue-cleanup (#38, 2026-11-07)

- A missing count read as `Number("") || 0` paints a confident `0 commits ahead` on every card when the base ref is wrong → keep "could not read" as `null` and have the renderer drop the segment.

## command-center (PR #47, 2026-11-20)

- A Herdr key handler that runs an action on `enter` → gpui auto-repeat fires it again while held (`KeyEvent.is_held`); guard actions, let only movement keys repeat.
- Replacing a clickable button with a spinner while a flag is set → any path that leaves the flag set (a click during a running refresh) leaves the UI with no way out; clear or honour the flag on every exit.

## forge-show (PR #53, 2026-11-21)

- A mod's `writeTextFile(path, text, expected)` needs the file's current content as `expected`; with two arguments it creates a file once and then rejects every overwrite, silently if the call sits in a `try` → a helper that reads then writes, and a live check that runs the write twice, not once.
- `herdr-app check` runs a mod's `init()` for real, writes and overlays included → any mod that acts on files at start must return early when `checking()` is true, or `scripts/publish.sh` triggers it.
- fzf's full-screen interface covers anything printed before it starts → put the question in `--header`; check a picker with a screenshot, not from its exit code.
- A page pane's `serve` process keeps the code it started with, so a page rewritten by a newer script is overwritten by the old one on the next tick → when testing a page change live, close the pane and open it again; after a release, panes already open show old rendering until reopened.
- The same rule written in four places (which blocks carry a command: hook, validator, refresh loop, page) had already drifted → validate once at the boundary and reject what the rest does not handle.

## show-in-openmausbot (PR #55, 2026-11-23)

- A live card that reloads on any folder change → every "skip if unchanged" guard, pictures included, is load-bearing; say so in the comment or a reviewer will call it dead code.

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

## show-local-window (PR #73, 2026-11-29)

- `h_flex` lives in `gpui-base`, not `gpui-kit`, and `herdr-app check` fails the import → grep each gpui import against the right `declare module` block in gpui-kit.d.ts before writing it into a plan.
- `props()` read after an await in a bare promise from `on_click` may not resolve to the clicking copy → capture `props().overlay` inside the click and run async work in `cx.spawn`.

## show-render-test (2026-11-29)

- A test that forced a render failure with a 20,000-deep object relied on `JSON.stringify` overflowing the stack, which Node 26 no longer does → it failed on `main` on one machine and stopped `publish.sh`; force a failure with something every runtime refuses (a circular value), never with a resource limit.

## muster: human collaboration UX (2026-10-18)

- Formatting Slack text by running agent text through Hermes's `adapter.format_message` alone → it escapes only broadcast mentions, so a raw `<@U…>` in agent text would still ping; escape with `shared.slack_text` first, then convert: `format_message` keeps existing entities and still turns `**bold**`, headings and `[x](url)` into mrkdwn.
- Writing Markdown into a Telegram clarify prompt → muster's clarify path (`send_labelled_clarify`, like Hermes's `send_clarify`) HTML-escapes the text, so `**` shows literally; Telegram cards get plain text (`shared.plain`), and only a separate `adapter.send` message (the full review) gets Hermes's MarkdownV2 conversion.
- Using a stored outcome string as a state marker ("Sent ✓" picked out delivered send-backs) → rewording it for humans would have silently broken re-review; match outcomes through a constant that also accepts the old string (`sendback.SENT`).
- Telegram's re-presentation after a restart cleared `partial`, so a human's answer to one question of several was lost on every gateway restart; keep the parts and present only the unanswered questions.
- Giving an early design tap to the version's question only when one was open at scan time → a question asked and answered in the pane between two scans was never seen, so a later ask for the same version got the old tap; reconcile ended questions first, even when none is open.

## forge-muster-merge-p4-home (PR #127, 2026-11-30)

- A guard against acting in a handed-off worktree added to one surface (Home rows) → the other surface on the same track (the track pane's NEXT, doc buttons, Shelve) still started a second agent there; put the "does a run own this worktree" rule in one helper (`runLive`) and grep every caller of the next-step code when adding it.
- "A run exists" is not "a run is at work": the engine keeps ended, reviewed and turn runs listed → a guard keyed on any unfinished run hid Shelve and Remove worktree on merged tracks; key it on the states where a builder may be active.

## one-dev-loop-reader (PR #251, 2026-12-03)

- A dialog that reads its defaults in the background can change them between the click and the launch → ignore a read that ends while a launch runs.

## hand-off-clean-up (2026-12-03)

- Herdr cancels a closed dialog's tasks, but its `exec` goes on → work that must follow a long `exec` belongs to Home's refresh, not to the dialog.

## glossary-hidden (PR #310, 2026-12-05)

- Replacing a verb word for word ("parked" → "hidden") breaks the past tense ("pages it hidden") → a rename plan names the verb forms ("hid", "has hidden"), not only the participle.

## home-core (PR #342, 2026-12-06)

- An import guard whose lookbehind skips names after "." also skips a spread call (`...name(`) → a removed import passed every test and would have thrown at render; check spread uses by hand until #343 is fixed.
- A text-match test ("main.js calls this.core.refreshHome(") passed while the call gave a value where the loader wanted a function → Home would crash on every refresh; a step that hands main.js a call shape needs a reviewer who reads the callee, since no test runs main.js.

## web-home (PR #347, 2026-12-06)

- A POST that sends only an id and works out the action again at tap time can act on another state than the button showed (#349) → send the action kind too, and refuse when it changed.

## web-home-look (PR #352, 2026-12-06)

- A `<select>` with `appearance:none` and a drawn arrow → some browsers keep their own arrow too, and headless Chrome does not show it. A menu that must look the same everywhere is radios in a `<details>`, with the picked name shown through `:has()`.
- A page shown in a frame behind a window still runs its GET → it used up the one-time `said` line that the person never saw. A read that no person sees must say so (`auto=1`) and clear nothing.

## home-merged-run-in-progress (2026-12-08)

- A Sandboxed run opens its pull request as the run's bot account, not as the human → Home's merged lists, filtered to `--author @me`, never see it merge, and the run stayed under In progress. Dropping the author filter is wrong (a stranger's PR with the same branch name marks a worktree done, and the 100-row list sorts by creation): Home asks GitHub about each run's own PR by URL instead (`runMerged` in `herdr/mods/forge/load.js`). The engine side is #413.
- A run's branch name is `muster/<issue>`, so the same name repeats across repositories and after a run ends → match a run to a repository by clone or nwo, and use only the newest run on a branch, before you give its PR to a worktree (`prsWithRuns` in `herdr/mods/forge/load.js`).
- A PR's link changes when its repository is renamed, and Home keys on the link in three places (`homeGroups`, the @me search, `tracks()`) → a fix in one place shows the PR twice in another; two tries failed in review. See #418.

## web-home-busy-redirect (PR #420, 2026-12-08)

- A web Home redirect back to `/start` → GET /start draws the form with the repo's default way, mode and agent, so a second tap starts with choices the person did not pick; send back every value the form sent. Until #423 was fixed, a refused tap went to `/?repo=` instead; now it goes back to its filled form.

## home-answer-line-loses-row (PR #446, 2026-12-08)

- A Home row's key is its worktree path while the worktree is there and its run card after → cleanup removing a merged run's worktree changes the key under an open Answer block; state that must stay with a run follows the card (`askKey`), never the row key.
- Keying every run row by its card to make the key stable → two clones that hold the run's branch get one key, and web Home's POST /next acts on the first; a row key must stay one per drawn row.

## home-shows-the-engine-answer (PR #497, 2026-12-11)

- A rule that drops a run from its worktree when the track has no pull request → a Sandboxed run's bot-made pull request is in no list Home reads (the merged search is `--author @me`), so the merged run lost its worktree and showed twice; test a track rule with an empty PR list, not only with the PR present.
- A plan's "delete the lookup" without walking what the lookup also fed → runMerged also fed the merged rows that hid old-builder runs (#501) and the Done row of a late hand merge (#500); list each consumer of a deleted source in the plan.

## home-shows-engine-problems (PR #507, 2026-12-11)

- A contract fixture under engine/tests/contract/status/ is checked against what the engine really prints (test_contract.py, from test_status.py's worlds) → a value added by hand to a fixture fails the engine suite; make the world print it.

## web-home-track-page (PR #542, 2026-12-12)

- A new POST that starts an agent was modelled on one that trusts the last read (`/next`) → a run that took the worktree since then got a second agent; read the engine (`reload`) first in each tap that starts an agent, and test with a run that appears between the page and the tap.
- Two buttons that start an agent in one worktree, each with its own "started" key → both start; give every start in a worktree one key.
- A page part read through `cachedGh` outside `refreshHome` → Refresh clears `force` before that part is read, so it stays old; a new lazy read needs its own forced read in `/refresh`.
- A row copied to a new page brings the phone rule that hides its small text → look at the page at phone width; no test sees it.

## web-home-track-page-faults (PR #546, 2026-12-12)

- A web Home tap checked against the repository its form names (`repo`) → Home draws rows of every repository, so the check reads the wrong one; after the row is found, use the row's own `root`.
- An agent list that could not be read passed on as an empty list → "no agents" frees a button while its agent still works; a failed read is null, and the last list stays.

## home-engine-actions (PR #570, 2026-12-13)

- A plan that moves "does this ask first?" behind a call makes each tap take the busy mark, also a tap that runs nothing → the one mark (`ask.busy`) was taken from another request that still ran, and its button could send twice; when a step becomes a call, list each piece of one-value view state that it now touches, and test two requests at once.
- A rule "read the engine first" with tests whose fake read always fails → the tests hold that a yes runs on old data (#571); for each read before an action, the plan says what happens when the read fails, and its fake has a read that works and one that fails.

## home-engine-actions-3 (PR #577, 2026-12-13)

- A tap's own `cx` in a Herdr mod ends when the handler returns (`gpui-kit.d.ts`, `Context`) → a plan's `async go(cx) { await …; cx.notify(); }` passed every test, because the fake `cx` never ends, and in Herdr the refusal it must draw is lost. Put all that follows an await in `cx.spawn(async (cx) => …)`, and tap through `tap()` of `herdr/mods/forge/fake-herdr.js`, whose `cx` ends with the handler.
- A check that reads the engine or git in front of an action on a tap → the screen stands still for seconds, the person taps again, and both taps pass every check. A plan that adds a read in front of a start also names what holds the second tap.

## home-tap-opens-track (PR #584, 2026-12-13)

- A Herdr tab is found again only by its name (`panes()` gives no mod props) → a name made from the repository and branch selected another track's tab; put the machine and worktree path in the name.
- A tap that changes its target can remove the only way to the old target → the row tap was the one way to the space of a track with an idle agent; look at every kind of row, not only the one in the request.

## home-action-follow-ups (PR #583, 2026-12-13)

- A plan replaced a mark that ends with the work by a mark with a fixed time from the tap → work that takes longer than that time lost its guard, and its late end deleted the mark of the next tap; add up the time limits of every await behind the mark, and let the fixed time start when the work ends.
- A question to the human named a label of the screen ("the same as NEXT") → the human did not know what it meant, and the label itself was the fault; say what a button does before you name it, and read such an answer as a finding about the screen.

## acp-relay (PR #600, 2026-12-14)
- the plan's tests for the chat named `esc` for text fields and not for numbers → a count from an event (`q`) went raw into an id attribute; a rule "every value passes through `esc`" gets one test that feeds a hostile value to every field, numbers too
- the mockups showed diff and terminal pieces and the plan's tests asked only for a tool's title and status → those pieces were not built and their copied CSS was dead; a plan that copies a mockup lists which of its pieces ship
- the plan gave the server an `event: gone` and the page script no rule for it → the browser's EventSource asked again every 3 seconds after the agent ended; a plan that ends a stream on purpose says what the reader does with that end
- a fix gave the page a rule for `event: gone` and the server sent `gone` whenever its watch command ended → a restart of `muster serve` closed every chat for good; an end event that stops a reader is sent only after the sender has checked the thing is really gone.

## home-clarity-redesign (PR #626, 2026-12-15)
- A plan that gives a call with units (`age(sec, now / 1000)`) without reading the callee → the coder must check the real signature; `age` takes `now` in ms. And a plan field that needs data the listed options do not carry (`plan.current` needs task titles) → add the input to the interface in the plan.
- A plan that holds back a reload by removing the `meta[http-equiv=refresh]` element → the browser keeps the reload it already planned; put the tag in `<noscript>` and let the page script run the reload (home/home.js `refreshPlan`).
- Coders and reviewers that read only strings never see layout → a browser screenshot from a seeded server (createApp + fakeCore, headless Chrome with `--virtual-time-budget`) found a centred chat composer, a doubled empty lane and an off-screen button that every test passed.
## design-tab-shows-picture (PR #630, 2026-12-15)

- Home took the first new file under docs/decisions as the design → a folder of pictures beside the design sorts before it (- is before .), and the Design tab drew a PNG as text. The repository read now lists only the .md files directly in the folder.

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

## home-retry-failed-launch (PR #651, 2026-12-15)

- A plan that asserts the last toast after two overlapping taps → wrong: the slower first tap ends last and its toast wins; assert that some toast holds the refusal.
- A race test that waits on a gate only the first call opens → on the old code a repeat call waits forever and the suite hangs instead of failing; open the gate only for the first call so the old code fails fast.
## web-home-save-race (PR #650, 2026-12-15)

- A fixed temp-file name beside a document lets concurrent saves share a path or reuse a link or pipe → give every save a private random directory and create its proposed file exclusively. A PID can name different processes in different namespaces, so it cannot establish who owns a leftover.
- Atomic exchange publishes the bytes at the staged path without comparing the target first. Keep every displaced inode at a recovery path and inspect it for a concurrent change. A writer with an old open descriptor can still edit that inode after the exchange.

## web-home-native-gaps (PR #659, 2026-12-15)

- A page feature gated on "a row exists at load" (`[data-row]`) misses rows a live swap brings later → gate on a page marker (`<main data-home>`), not on content.
- A new control that holds the live swap (`busy` in live.js) also needs the no-stream 60 s reload (`holdReload` in home.js) → the two holds are separate lists; change both.

## document-save-races (PR #683, 2026-12-16)

- Treating a publication error as proof that publication did not happen → cleanup can delete the displaced original; retain the directory after an attempted exchange or link whose outcome is uncertain.
- Keeping the editor when a save completes while the person types → the success result must carry the recovery message too, rather than relying on a later navigation to show it.
- Comparing URL strings made by URLSearchParams and encodeURIComponent → spaces become `+` in one and `%20` in the other; compare the query values before accepting a navigation.
- A refusal form selected by the track's current document metadata → removing the document hides the retained text; an explicit edit takes precedence over the empty tab.
- A successful save followed by newer typing kept the pre-save merge base → the next save conflicted with the person's own already-saved edit; the submitted text is the common ancestor for pending typing and any clean merge of the submission.
- A track disappearing took the redirect path before the edit refusal renderer → a no-script save discarded the text; retain it in a recovery page even when no trusted track row exists.
- An early return for concurrent publication ran before the merge-conflict branch → it preserved the bytes but hid unresolved markers; report both the conflict and the concurrent change.

## codex-approve-from-home (2026-12-16)

- A wrap loop that cuts `row[:width]` never ends at a width of 0 or less → check the width before the loop; a width comes from a multiplexer unchecked (review of PR #705).
## web-home-agent-link (PR #689, 2026-12-16)

- A plan step that says "after <quoted text>, add one sentence" inside a long paragraph → the coder inserts at the literal spot, even mid-sentence; quote the end of the whole sentence (its period) as the anchor.
- A callback the Herdr mod gives `cx.timer.every` calls Herdr functions that can throw (a terminal that closed) → wrap its body in try/catch; the plan's code had none and two reviewers found it.
## home-reconnect-retry (PR #688, 2026-12-16)

- Detaching recovery releases Home's tap guard while the run still says launch-failed → retain the engine's existing locks in the worker before acknowledging it, and never reacquire the inherited tick lock through intake.recover.

## retire-native-home (PR #693, 2026-12-16)

- Checking a legacy symlink and then unlinking its live name can delete a rollback replacement → move to private isolation first, then verify the moved entry and preserve it for recovery on a mismatch.
## home-boundary-fixes (PR #707, 2026-12-16)

- When a cleanup location affects the confirmation digest, show that location on the confirmation page → a changed target is visible before the person confirms again.
- A GitHub repository name can be shared by multiple checkouts → key backlog requests and failures by machine and checkout even when their issue data shares a cache.
- A worktree can switch branches without changing its path or document filename → carry the editor’s branch through submission and recovery, and compare it before saving.

## home-detached-run-row (2026-12-16)

- Web Home joined a run to its worktree by branch name only → when the agent ran `git checkout origin/main` in the worktree (detached HEAD), Home drew the run and the worktree as two rows; a run with `worktree_own` true is joined by worktree path first (`tracks` in `home/model.js`).
- A rule that reads the commit time of a worktree's HEAD (`stale`, `over`) or names its branch (`removeTask`) is wrong once HEAD is not the run's branch → check each reader of `t.branch` and of the HEAD time when a track can carry a run from another branch.

## home-activate-done-button (PR #714, 2026-12-16)

- A change that makes hidden engine rows show in Home (#707: every `blocked` row with no run) and gives them no action → the person sees a Your move row with nothing to tap; each new kind of row needs its action, or its reason for none, in the same change.
- `muster activated --unverified` took any activation of kind steps or unknown, verified or not → a late report could replace the checked evidence; a command a tap can reach must refuse the state the tap did not see.

## stop-run (PR #715, 2026-12-16)

- Home: an additive field changes both the engine fixture shape and Home's exact key check → update both contracts while keeping old engine output readable.

## home-harness-model-pickers (PR #730, 2026-12-17)

- A popup inside the Track rail (`overflow:auto`) is cut off at 1280 wide, and no test in `home/` sees it → only the Playwright reachability check found it; a plan that adds a popup anywhere in Home needs that picture check as a task, not as an afterthought.

## home-model-pick-follow-ups (2026-12-17)

- A page that shows a mapped value (a model's label) while its form sends only the name → the server maps the name again later, from another read or another repository's text, and starts a model the person did not tap. Send what was shown beside the name, refuse a mismatch, and map once from the text that was checked.
- A rule written for one surface ("the model on the label, or nothing") with an older path that still allows the opposite (the relay went on with the agent's own model after a refusal) → the review reads it as a broken invariant. When a fix states a rule, search every path that reaches the same end and change or name each one in the same PR.
- Advice to stop a process by name (`pkill -f 'muster serve'`) → it matches any process whose arguments hold those words, an agent with that text in its task too. A Unix socket gives its listener's pid (`LOCAL_PEERPID` on macOS, `SO_PEERCRED` on Linux), also for a server too old to know a stop request.

## terminal-chat (PR #739, 2026-12-17)

- A stream place built once at open carried a run value (`reply`) that changes during the stream → a stream reads run values from the server's current row for each piece, never from the open-time copy.

## terminal-chat-follow-ups (PR #755, 2026-12-17)

- A chat of one session read the state of the whole run → another agent's dialog turned its Send off, and another agent's work turned its Stop on. A view of one part takes its state from that part (`track.answer(only=)`).
- Home kept its own table from the run state to the chat state beside the engine's → `asking` read as "a dialog is open" in both, though a nowait ask opens none and the engine took the Reply. A second surface for a state takes the engine's word as a key; it never maps the run state again.
- A piece id that counts from the start of a connection is only good inside that connection → a replay that starts at a later event (the last 200) wrote new text into old boxes. Draw from nothing on each connection, or give ids that do not depend on where the replay starts.

## install-old-code (PR #758, 2026-12-17)

- A live page's busy-input hold also delays a server-code warning inside its ordinary swap, and the narrow Track rail hides children outside its state block → update the warning marker before the hold and keep that marker visible in the narrow rail.

## home-small (PR #765, 2026-12-17)

- hc get includes status_ms while hc ls omits it → a fixture that puts it on the listing passes while Home loses real activity; test the detail response already read for labels.
- Filtering malformed choices while displaying the rest → a partial dialog looks complete; validate the full public question set before offering buttons.
- Sending one answer from a multi-question async dialog clears the whole ask on its resulting prompt → collect the choices in one form and deliver one contextual message.
- Absence of an expectation token is different from an explicit expectation of no question → preserve the empty sentinel through forms, argv and the final target check so a newly opened ask gets no stale generic reply.

## muster: relay-chat-wrong-agent (PR #762, 2026-12-17)

- A checked Chat id does not pin its worktree through transport → carry the server-resolved track into every Chat action and compare after the latest registry read, including End and Restart.

## release-edges (PR #757, 2026-12-17)

- An added status projection changes both engine and Home contract fixtures → update both contract assertions with the projection.
## relay-chat-slow-replay (2026-12-18)

- muster: a filter that runs on every stored event at each read (the relay watch redacted 20 MB of events on every connect, at about 1 MB a second, and 17 MB of it was tool output that Home never draws) → each page load and each reconnect emptied the chat and took 20 to 30 s to draw it again, so sent messages looked dropped. Before making slow work faster, check who reads its result: dropping what no reader draws took the replay from 20 s to 2 s. Measure a replay of a long real chat.
- A post that takes seconds with no change on the page reads as "not sent" → show the wait at the tap (`#posting` in `home/chat.js`), whatever the server's speed.

## web-home-client-app (PR #789, 2026-12-18)

- Home sorts repositories with `<`, which puts capital letters before small ones → a planned order in a test must follow that (`RC-Data-Tools` comes before `aaa`).
- Home got a second source of repositories, so one GitHub repository can be in its list two times (the person's checkout and muster's clone) → a new source needs a test with both copies, because each lookup by `nwo` must say which copy wins.
- A folder that exists is not a clone: `git rev-parse` in a plain folder inside a repository answers for the outer one → test for `.git` in the folder itself.

## web-home-client-app-2 (PR #790, 2026-12-18)

- A plan for `style-src 'self'` that looks for `style=` only in our own source misses the HTML a library writes → markdown-it puts `style="text-align:…"` on the cells of an aligned table, and the browser drops it with no error. Run each renderer on a sample before the plan lists the places.
- `viewport-fit=cover` in the page head holds at every width, but the plan put the side safe-area insets inside `@media(max-width:520px)` → a phone on its side (about 850 px wide) lost the clear space Safari gave it. Put side insets outside a width query.
- Headless Chrome reports each safe-area inset as 0, but DevTools has `Emulation.setSafeAreaInsetsOverride` → a check can set an inset; it is not only "write with care".
- A layout check that draws only some tabs passes on the same fault in the others (the Plan tab was still at 8 px) → draw each tab, and give each page a selector that must be there, or a 404 passes.

## web-home-client-app-3 (PR #793, 2026-12-18)

- Setting `url.port` to a number over 65535 does nothing and gives no error → an address made by "the same origin, port plus 2" can come back as the same origin, which removes the separation it was made for. Check the range before you set it.
- A page that is opened by a link can be the first request after a server restart → it must read the engine before it says that something is gone.
- A layout rule that compares the boxes of a form's parts passed on the fault it was written for: a part squeezed to no height still draws its controls over the next part → ask `document.elementFromPoint` what a tap on each control hits, and run the rule once with the fix taken out.
- A width limit on a rule for low screens left out the larger phones (915 and 932 px held sideways) → a fault of height gets a rule on height only.
- A page that shows a result itself, and not through the app's one-time line, loses that result on a double tap: the browser draws only the last answer → the same form sent again while it runs must get the first one's result, not "busy".
- A page whose address carries a label must check the label against the known ones before it draws it as a title → `esc` stops code, not a false instruction.

## web-home-client-app-4 (PR #795, 2026-12-18)

- A dialog over a live page in one script → the unit tests and the layout check passed while a real Chrome showed stale filter text, lost focus, and a late answer that pulled the person back. Give the reviewer of such a task a headless Chrome with two repositories and delayed answers, and name these races in the task.
- `defaultValue` does not change a field the person touched → a plan that says "use defaultValue" must also say, for each move to another address, if the form is a new one (another key) or the same one.
- Tests that move from drawn HTML to JSON lose the facts of the drawing → when a page becomes data plus views, the plan lists for each old test where its fact goes: the JSON, the view, or both. Break the rule once to prove the new test.
- A form with a text box and two submit buttons → Enter in the box presses the first button, so a typed reason to deny allowed the command, on main too. The safe choice is the first button in the markup; CSS gives the order a person sees.
- A stream that says "changed" compares with its own first digest → what changed between the page's read and that digest is never said. The server says "changed" once when the digest exists.
## web-home-client-app-5 (PR #796, 2026-12-18)

- "Open once, then `fstat`" hangs on a named pipe, because `open` itself waits for a writer → open a path that a person gives with `O_NONBLOCK` beside `O_NOFOLLOW`, and test it with `os.mkfifo`.
- "The bytes go only into the request" was not enough: Claude's ACP adapter sends each earlier picture back on `session/load` → when a plan keeps data out of an event, also read what the real adapter replays (`sdk-to-acp.js`), because the fake agent replays only text.
- A check that lists bad characters one range at a time missed direction marks, zero-width characters and lone surrogates → `str.isprintable()` is the whole list; check it before the text is put in a message.

## web-home-client-app-6 (PR #800, 2026-12-18)

- the plan said "a new chat id mounts a new chat" after Restart, but a relay that is restarted keeps its id → a plan that hangs a refresh on an id that changes must check, in the engine's own design, that the id does change
- the old page's stream had no first `changed`, so a change between the page's fetch and the stream's first digest was missed until the next one → a view that fetches and then opens a stream needs one `changed` at the first digest
- the plan's rules for a sent message had "ok" and "refused" but no "the answer was lost" → a rule set for a POST names three outcomes: it ran, it was refused, nobody knows
- a view that stays open through a server restart got a 404 from the stream before the data was loaded, and a browser never opens such an `EventSource` again → every stream needs its own try-again for a source that closed for good, and one shared wait so that it cannot loop (818 requests in 3 s without it)
- a hidden chat held a stream on every tab, and a browser gives `http://127.0.0.1` six connections → count the open streams of a page times three browser tabs before a view keeps one open while hidden
- the task reviews passed code whose faults only showed when two events crossed (a reconnect during a send, typing after a save) → a branch review of a live view lists pairs of events and runs each pair in a browser

## web-home-client-app-7 (PR #802, 2026-12-18)

- The plan said "read where `relay.py` unlinks" the relay's registry record, but `serve.py` (`end`) unlinks it, a file the task did not name; the coder stopped at a helper that nothing called, with a test of the helper only → for a clean-up, grep the unlink while planning, name that file, and ask for a test that goes through the command that ends the thing.

## web-home-client-app-8 (PR #803, 2026-12-18)

- An address that answers from a list Home read earlier → the first thing an agent makes can be 404 until the next read; plan the second try in the client with the route, not after it.
- A flex row squeezed on a phone wraps its text and nothing reaches outside → a layout rule for sideways overflow passes; hold the row's height too.
- markdown-it splits `dir/_x_.png` into emphasis before a core rule sees it → a rule on single text tokens misses the path; match on the inline token's words joined into one string.
- A relay and a terminal chat send the same kind of event with other fields (`said` with `images`, or with the paths in its text) → a drawing test fed with hand-made events passes while the real chat is wrong; take the test's event from the engine's own reader.
- A message matched by its words alone → two messages with no words are the same message; match on what each one has.
- The relay's `slim` cuts tool events before Home sees them → a test that feeds Home the uncut event proves nothing; look at `slim` before reading a new field.

## p2-a-picture-of-8-to-10-mib-sent-from-a (PR #807, 2026-12-18)

- muster: one size constant held two limits, a picture a person sends to a model and a picture the agent made that is only shown → a lower limit in web Home alone left the command line with the old one. A limit that comes from the model's API is its own constant (`MAX_SENT` in `muster/pictures.py`), and each surface that sends is held to it.

## activate-card-legible (PR #845, 2026-12-21)

- A renderer meant to keep a command's words was checked with `*`, `_` and `#` only → markdown-it's `escape`, `entity` and `strikethrough` rules still took `\`, `&copy;` and `~~` away. List a renderer's rules and decide each one, not only the characters you thought of.
- A card that starts to draw fenced code gets a `pre` as wide as its longest line → a flex column with `flex-wrap:wrap` takes that width and the page scrolls sideways on a phone. Seed the layout check with a long fenced line whenever a place starts to draw markdown.
- One regex that steps over code and finds labels grew a new edge with each review round (fence, list fence, CRLF, a label in mid-line) → hide the code first in a small line scan with positions kept, then match labels in what is left. Time each pattern on 100,000 spaces: `[ \t]*` before `.*` took 5 s.
- A rewrite of "this line is the pull request's address" by its shape alone → an address of another site in the agent's text reads "Open PR #7" too. Rewrite only at the place where the engine itself writes it.

## home-redesign (PR #849, 2026-12-22)

- A new state of "nobody's move" replaced a row that said "Your move" by accident → a question whose event is dropped (a background helper's permission dialog) lost its only sign on Home. For each new quiet state, ask which waits for the person the engine cannot see.
## home-redesign-2 (PR #850, 2026-12-22)

- A look that is put back on a form after a draw knew the form by its action and hidden fields → one row can have two such forms ("Send answers" and "Send"), and the look went to the wrong one and left the pressed one open. Include what makes the pressed button itself differ.
- One field name means two things in Home's forms: `pick` is a model in the agent menu and the choice in an answer → a rule on the name alone turned "Merging…" into "Starting…". Check the form's action too.

## home-activity (PR #854, 2026-12-22)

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

- A mark that is saved only in the session file (`gone`) left the run's event log saying that the session still waits → every reader of the log (the activity strip) was wrong while the row was right. When a state has two records, the function that writes one writes the other.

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

## home-floor (PR #877, 2026-12-22)

- A walk whose model gives no rows to the pages beside the one it studies → it cannot see a row of another page become the selection. Give each page of the model what the real page draws there.
- A control that shows only while its parent has the focus is gone when a tap focuses the control: the press ends on the parent and nothing runs → the rule must also hold while the control itself has the focus. Prove it with two emulated taps, not by reading the CSS.
- A walk that compares `history.length` passes also with the fault: Chrome stops at 50 entries, and a long walk is there already → compare `navigation.currentEntry.key`, and run each new check once against the old code.
- A copy of an element that is drawn outside its parent loses the size and the colour that rules of the parent gave it → take them from the computed style before the draw, and let the check compare them.
- A tap that draws the page anew at once puts another button under a pointer that has not moved → the second click of a double click pressed another track's Merge. Where a first click swaps the view, the second one (`detail` over 1) may press only what the first one hit.

## Home's three small fixes: #871, #853, #869 (2026-12-23)

- A field that no page draws can still be what makes the page read again → `/events` left `t.last` out of its digest because the text "Last change 5m ago" was in it too. Taking that unread text out of `/api/home` would have stopped every age on Home, with all tests green. The backlog lane's `count` did the same for the open Backlog page (found in review of PR #881). Before you remove a field from the JSON, look at the digest in `home/server.js` as well as at `home/app/`.

## home-liquid-glass-bar (PR #893, 2026-12-23)

- a bar that loses `overflow:hidden` so that its 44 px links can reach past its 36 px height also stops clipping their focus rings → `home/layout-check.mjs` measures targets and no rings; after such a change, draw the page with the focus on a link in the bar.

## start-work-pictures (PR #902, 2026-12-23)

- `:is(textarea,select,.wq)` counts as its strongest part, the class → `.wk select` after it loses. Give the later rule one class more, or take the tag out of the list.

## layout-check-start-step (issue #894, 2026-12-23)

- A page can send a tap before its `EventSource` is open (the Start button is on as soon as `/api/start` answers, the stream opens only after `/api/home`), and an event written then is gone → a check that fails by chance was a real fault of the app. A stream that tells a state sends the present one when it opens. To find such a race, hold the stream in the test until the tap is on its way, not a slower machine.

## restart-lock-and-off-reason (PR #891, 2026-12-23)

- A reason that stands only in a request's question text is not seen beside a button that is off, whose own line still said what a tap would do → say the reason in the button's own line, in place of what a tap would do.

## tap-on-release-row (PR #905, 2026-12-23)

- A click handler on a whole row also gets the click that ends a drag, so marking text to copy it opened the row, and a mark dragged out of an open part closed it → a tap on something that holds text checks `getSelection().isCollapsed`.
- A closed row has a chevron only when its button does not open it already (`more` in `buttonOf`) → find what opens a row by `[data-open]`, never by `.hmore`.

## open-agent-in-the-message-bar (PR #914, 2026-12-23)

- A plan checked a new control of the chat's key row at 390 and 1280 px only, and in the peek (410 px of a 1280 px window) the control was outside the screen: an implicit grid column (`.chatbox` with no `grid-template-columns`) grows to the smallest width of its content → a control added to the chat's box is checked in the peek and at 360 px too, with a terminal chat's long meta, and a grid that holds a flex row names its column `minmax(0,1fr)`.
- The plan's own snippet took the yellow from Open agent beside a Reply box, because `ask` in `Track` also holds a plain Reply → a rule about "a question waits" reads `asks`, never `ask`.
- A bar that is now always drawn took the last room from a question in a window 260 px high (a phone held sideways) → a change that keeps a part on screen at all times is checked at the lowest window with a question open: can its buttons still be hit?
- The card gave up its yellow button for one that the foot then left out, so a waiting track had no main button → the part that draws a button says who has the colour, not the data it was picked from.

## release-row-and-remove-worktree (PR #916, 2026-12-23)

- A release request sits on the card of the newest change, so a row built from that card said the branch, activity and pull request of one run under the title "Release 4 changes" → a row whose title is about several things takes no fact from one of them.

## home-chat (PR #919, 2026-12-23)

- pi relay emits a title before the input, and a status update can repeat the name alone → match by call ID inside watch and preserve the more specific classification when only status changes.
- Codex exec wraps shell calls in JavaScript and omp eval puts its description in title → replay actual sessions from each reader before choosing which fields to show. Treat malformed arguments and multiline scripts as source, never a display title.
- A late update to an older tool adds no visible row → keep the current text or thought together, or Markdown delimiters can land in separate disclosures.

## chat-tool-status (PR #926, 2026-12-23)

- A chat flex row inherits `overflow-wrap: anywhere` → a long command can split even “Ran”; reserve one line for the status and let the command and helper name truncate separately.

## claude-subagent-worktrees (2026-12-23)

- Git still lists a Claude subagent checkout after it changes to a normal feature branch or loses its lock → check its native directory name and `CLAUDE_BASE` in the linked Git metadata. A name alone can also belong to an ordinary checkout.
- The repo scan puts design text and section headers on one stream → prefix payload lines before printing them, so prose cannot become scanner metadata.

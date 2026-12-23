# Multiplexers and worktree ownership

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## herdr-work-panel (PR #11, 2026-11-02)

- `git worktree remove` without `--force` refuses untracked files but silently deletes ignored ones (`.env`, local config) → a cleanup skill must list `git status --porcelain --ignored` and stop on non-regenerable files before removing.

## work-panel-live-state (PR #17, 2026-11-02)

- Picking a branch's PR by state (open, else merged) → a re-created branch name inherits an old merged PR; a design that keys tracks on branch names should say how a reused name is told apart (merge time vs first commit).

## support-connected-machines (PR #22, 2026-11-02)

- A remote space vanishes from spaces() while its machine layout loads, which hits every space lookup, not only the agent join → plan each spaces().find for the missing-space case (location() needed a guard the plan only gave agentsOn).
- exec rejecting means two things: missing cwd locally, unreachable remotely → branch on machine before deciding to keep or wipe data.
- hc exec --on allows 16 concurrent execs per machine, and each open panel view refreshes on its own timer → never fan out per-worktree execs in parallel on a remote, and treat a rejected exec as "could not run", not as an empty result.
- `command -v herdr-app` only proves the binary exists; a Mac with no Herdr window fails every herdr-app call with exit 2 → gate desktop-app steps on `herdr-app status`.

## issue-cleanup (#38, 2026-11-07)

- Telling a reused branch name's old merged PR from the worktree's own (the open question above) → HEAD commit time vs `mergedAt` works for merge-commit, squash and rebase merges (the branch's commits stay older than the merge); it misreads a worktree that pulls main after its own merge, which is the accepted ceiling.
- A local `exec` rejects on a missing cwd (herdr.d.ts), so a local git call that "failed" is a verdict (the folder is gone) while a remote one is not (the machine may be unreachable) → branch on `machine` before treating a rejected exec as "keep the last data".

## track-pane-shared-pin (2026-11-20)

- A mod copy's `localStorage` is one store file per mod + props (`data/<mod>/store-<hash>.json`), not per pane, whatever Herdr's docs say → a value "remembered per pane" there is shared by every pane opened with the same props (every ⌘⇧J track pane read one pin, left behind by a test worktree in another session); verify "per copy" storage with two live copies before relying on it, and keep per-pane state in memory or in props.

## show-in-openmausbot (PR #55, 2026-11-23)

- In zsh, ${VAR:+--flag value} passes one word → write optional CLI args out explicitly in hc/herdr commands.

## show-pane-remote (2026-11-29)

- The show pane flickers only over Herdr's remote path → the phone app, and the desktop app showing a terminal on a remote machine. A desktop viewing a local terminal never flickers. Over the remote path any new terminal-browser frame can blank the whole pane, even a single added dot (A/B tested via CDP from the phone). An idle page paints nothing; the 1.5 s `.v.js` poll produces no compositor frames. [INFERENCE, untested] terminal-browser's `render.transport` auto likely uses shared memory locally and inline image data remotely, so the gap between dropping the old image and the new one landing exists only remotely.
- `render.presenter full` (terminal-browser, applies to new windows) is the only setting where an update ever came through clean over the remote path. Tested from the phone: one-dot edit clean 1/1 under full and blanked 1/1 in a new control window under auto; in-place updates under full blanked 5 of 9; reloads blanked 5 of 5 (3 under auto, 2 under full). A spike that redraws the page in place (one frame per update, scroll kept; branch `spike/show-in-place`) only halves the blanks, so the fix belongs in Herdr's remote image relay, not the page.
- A show pane started while the phone is viewing its space fails terminal-browser's graphics check ("Unsupported terminal", exit 1) → open it while the desktop is viewing that space. Reproduced 3 times, from both the spike and the main checkout.
- A page pane's `serve` process keeps the `show.mjs` it started with, and rewrites `.html`/`.v.js` on every view change → a newer `open` and an older `serve` race on the same files (the live charter pane still runs the 0.6.0 serve). Any change to the page's file contract has to tolerate an old serve, or restart the pane.
- "Tiny on the phone" is Herdr's single PTY size per terminal → whichever viewer touched it last owns the size. When the phone owns it the page re-lays out to ~358 CSS px and reads fine. When the desktop owns it (137×63 here, 1086 CSS px), the phone draws that grid scaled down to about a third. The page CSS is already responsive, so forge has nothing to fix here.
- `hc ls --json` is an object (`{machines, terminals, hidden_finished}`) whose terminals carry no `argv`, and on the Mac it lists no remote terminals → a check for "which terminals run X" has to `hc get` each address (on the remote, via `hc exec --on`); the live check's serve count was done that way (PR #73).

## show-local-window (PR #73, 2026-11-29)

- `herdr-app do` prints `{"error": …}` and exits 1, so `herdr()` (execFileSync) throws on every refusal and `!herdr(…).error` never sees one → read a refusal from the thrown `e.stdout`; test fakes for herdr-app refusals must exit 1, or the suite passes on a branch real Herdr never takes.
- A mirror that treats SIGHUP as "the person closed the window" also gets SIGHUP from the watcher's own `hc kill` (hangup first, no signal choice) → any cleanup kill of a process that owns a park record must hide the record first, and restore holds left by a crash on the next start.
- `terminal.park` answered without an error but did not take in one of three live opens (manual park right after worked) → a park is not proven by its reply; check the pane is gone (issue #78).

## muster: base branch (issue #4, 2026-10-07)

- A config suffix on a free-form path (`owner/name=/path@base`) → any `@` already in the path parses as a branch that `check-ref-format` accepts, so the clone path is silently cut; exempt only the unambiguous form (`/@`), document the rest, and validate every git ref argument (`--base -x` reached `git fetch` as an option) in the one function all launches route through (`launcher.plan`).

## muster: actionable decisions (issue #17, 2026-10-08)

- Herdr's `agent_status` is read off the screen, so a scrolled-back pane read `idle` while its dialog was still up, and the gateway staled a live request as "Answered in the pane". Claude sends the PermissionRequest hook SIGTERM when the pane answers a permission prompt first (2.1.295), so take that as the signal and never herdr's screen status.

## muster: agent-owned-setup (2026-10-22)

- A 308 s `herdr worktree create` (radicalcandorai#518) looked like slow dependency installs → 300 s of it was one `npm audit` bulk request that hung until npm's default 300 s `fetch-timeout`, inside the repo's synchronous post-checkout bootstrap; checkout, LFS, `uv sync` and both installs took ~8 s. Time a stall from npm's own debug logs (`~/.npm/_logs`: each file's birth is an install's start and its mtime its end; `verbose audit error` names the call) and from file birth times in the worktree, before redesigning the launch path.

## muster: orca-host (PR #73, 2026-11-12)

- Reading a record earlier inside a loop (here: parsing the card before `paths.add`) can drop a side effect another branch relied on → a corrupt card stopped claiming its path and a run record could remove that worktree; keep claims before anything that can fail.
- Discovery that lists through the configured host (here `hosts.configured()` in cleanup) makes that host's outage stall every other host's cleanup → list from the shared substrate (git) and let a down host read as "unknown", never as an error for the whole repo.
- A side effect placed only on the create path (Orca's external-worktree visibility) is skipped by crash recovery and adopt, which reuse an existing checkout → put idempotent preconditions on the step every path passes through (open_tab), not on create.

## muster: herdr-core-host (PR #84, 2026-11-19)

- Probing the host CLI live during planning (hidden throwaway terminals) settled every shape the fake needed before any code; the probes a reviewer then asked for (a dialog after typing, name reuse, status stability) took one command each → probe live while planning, and again whenever a reviewer names an unverified shape, instead of hedging in code.
- A one-shot planning probe read `hc get` on a just-started shell (no `foreground`) and the plan generalised it to "foreground only while a program runs"; a moment later hc reports the shell itself as foreground, which would have refused every launch → probe a state after it settles, not only at the instant of creation, and let the opt-in live test run before the docs task.
- The plan typed `export K=V; claude` into a host shell to copy Orca's flow. On a host whose shell is a pane a person keeps using, the run's identity overrides (GH_TOKEN=, GH_CONFIG_DIR) outlived the agent and would have made the person's own gh calls act as the bot. → Pass an agent's env as `env K=V <agent>`, so it ends with the agent. Check first that the host still detects an env-launched agent (hc does).

## muster: agent-kinds (PR #112, 2026-11-29)

- `core.prepare_env` puts `~/.local/bin` first on PATH → a test wrapper named `muster` earlier on PATH is not what hooks run; a live test of hook code must point `config.muster_bin` at the wrapper.
- A check that types into a pane needs the same guards as the dialog path it replaces (stale version, already answered, never twice on recovery) → list the dialog path's refusals first and port each one.

## multiplexer-adapters (PR #198, 2026-12-02)

- `orca worktree create --agent … --prompt` on a folder Orca does not know as a repo → the error is `agent_session_operation_unknown` ('could not confirm the launch outcome'), not `repo_not_found`; check `orca repo show --repo path:<dir>` first.
- `orca orchestration send` from a shell outside an Orca terminal → `no_active_sender_terminal`; only a session with `ORCA_TERMINAL_HANDLE` can send, so a report-back cannot be tested from another multiplexer.
- `orca worktree rm --worktree path:<checkout>` with two agent terminals open in the checkout (CLI 1.4.272, app 1.4.259) → it deleted the files, left `.git` and the git worktree entry, and returned `worktree_removal_in_progress` after 180 s, twice; Orca kept listing the workspace after `git worktree remove --force` cleared the disk. Close with `orca terminal close --worktree path:<checkout> --all`, then `git worktree remove`; Orca drops the entry within about 30 s.
- That hang was not the command: the CLI was newer than the running app (the background service had not restarted since the upgrade) → compare `orca --version` with `orca status --json` (`.result.runtime.appVersion`) and restart before replacing a platform's own command; after the restart `orca worktree rm` finished in under 1 s and the adapter uses it again.
- `orca worktree create --branch <taken name>` → Orca adds a number suffix and succeeds, so "stop if the branch exists" never fires; check the branch is free with git first and compare `.result.worktree.branch` (it is `refs/heads/<name>`).
- A dispatch that checks the agent kind after it makes the checkout → the fallback ("build inline", "cd to the path") finds the branch taken and the plan moved; check the kind before anything is made.

## muster: orca-host-live (2026-12-02)

- An Orca command that never finishes, or an error reply with `"_meta": {"runtimeId": null}` → the CLI was newer than the running app (CLI 1.4.272, app 1.4.259: the background service `com.stablyai.orca.serve` had not restarted since the upgrade); compare `orca --version` with `orca status --json` (`.result.runtime.appVersion`) before calling it a bug in the command.
- Replacing a platform's own command because it failed → a two-step removal of our own was built, reviewed and had four findings parked, then the cause was the version mismatch and the human chose the native command back (it may do more in Orca's UI than we can see); check versions and restart before writing a replacement.
- Running a hanging remove command against the live test's fixed names → Orca kept those workspaces as "still deleting" and refused the names until its service restarted.
- A design that promises to fix an issue before anyone has read the tool's help → #87 needed a flag Orca does not have; check the native command exists before the design names the fix.

## web-home-look (PR #352, 2026-12-06)

- The terminal browser needs a terminal that draws pictures → it cannot open in a Herdr app pane ("Unsupported terminal"). Screenshots for a look check came from headless Chrome with `--force-dark-mode`; its smallest window is 500px wide.

## worktree-from-the-start (PR #355, 2026-12-06)

- A skill step that moves a draft between the main checkout and a worktree with a plain `mv` → it can overwrite a newer copy at the destination; use `mv -n` and check the source is gone (macOS `mv -n` exits 0 on a collision).

## one-run-id (PR #481, 2026-12-10)

- `ps -o lstart=` prints in the caller's locale and time zone → a stored start time compared as text needs LC_ALL=C and TZ pinned on both the write and the read.

## one-run-record-no-cards-2 (PR #547, 2026-12-12)

- A pane id kept after its agent ended can belong to another agent of the same kind → compare the agent's name and folder (`launcher.is_ours`) before a close, not its kind alone.

## remove-worktree-haiku (PR #576, 2026-12-13)

- A plan edits flags in a program's `run` by the agent's key alone → the `run` can be a wrapper (`ollama launch claude --model x`, `python3 -m wrapper`) whose flags mean something else; check that the first word is the program itself before you add or remove a flag.

## show-pane-graphics-race (PR #580, 2026-12-13)

- A show pane dies about 0.1 s after it opens ("Unsupported terminal", exit 1) while the tool says "Opened" → a new Herdr terminal answers the kitty graphics question with "no" until a window is attached (measured: "no" at 2 and 55 ms, "OK" at 155 ms; never with no viewer), and terminal-browser asks once at its start. `PIXEL_SKIP_GRAPHICS_CHECK=1` skips the question. This is likely also the phone case under show-pane-remote. A started pane is proven by `hc get <terminal>`, not by the reply of `pane.split`.

## dispatch-leaves-worktree (2026-12-15)

- A session that plan moved into the track's worktree stayed there after Dispatch, with its `forge.track` label set → Herdr and both Homes join an agent to a track by that label, so the session showed beside the build agent it started instead of above it; a session leaves the worktree and clears the label once another agent owns the track.

## forge-keys-web-home (PR #654, 2026-12-15)

- A script that computes a repository root must strip `/.git` from the common git folder, as `herdr/mods/forge/load.js` does, not take its `dirname` → else a bare repository's worktree names a folder web Home does not know.
## track-moved-session (PR #668, 2026-12-16)

- A hook that must do nothing without opt-in gained a multiplexer call ahead of the opt-in check → a new early branch in `hooks/track.sh` needs its own `routing: on` check before it asks anything outside the repository.
- A label that a session sets and must clear is trusted only as far as its agent cannot say where it is → Claude's events carry its real folder, so the label is for pi, omp and Codex only.

## codex-approve-from-home (2026-12-16)

- Text sent from inside an hc terminal arrives wrapped as `<hc from="…">` → pop HC_TERMINAL_ID before a send, as `muster reply` does (seen again in the 2026-12-16 spike).

## p1-give-web-home-a-reliable-cross-machin (PR #703, 2026-12-16)

- A `place: bottom` mod linked under ~/.config/herdr-app/mods is docked by Herdr into the shown layout's file and `seen.json` within seconds, and its timer runs with no tab shown → a listener that must run with the window can be a 1 px docked mod; the block stays named in the layout after the link is removed, and a new link acts again with no restart.

## one-rule-for-a-runs-worktree (PR #711, 2026-12-16)
- muster: a plan said `progress.touch(card, "revision")` makes a revision due → it does not until `progress.touch(card, "launched")` came first (sendback.state compares the two). A plan that makes a revision due in a test names both touches.
- Home: a comment said `git worktree remove` refuses "unsaved files" → it refuses only tracked edits and untracked files; ignored files (.env, build output) are deleted with the worktree. Say which kind when a rule leans on git refusing.
## stop-run (PR #715, 2026-12-16)

- muster: the decision that a pane is empty cannot come from agent display status alone → a booting process can lack status while it owns the foreground.

## finished-worktree-new-track (2026-12-16)

- A session that stays in a worktree after its pull request merged and starts the next work there on a new branch → `muster track` returns the merged run (the git dir's link names it) and Home joins the worktree to that run, so the working agent shows only as the merged run's Done row. The skills' "work in place" rule now sends such a session to a new worktree.
- A check of "is this worktree's track finished" that reads only the current branch's merged pull request → it misses the session that already made a new branch in place (the reported case), and it fires on a branch that went on after its merge. Ask the engine which branch the worktree's run is on (`muster status --json`: `worktree`, `worktree_own`, `branch`), and count a merged pull request only when its head is `HEAD`.
## worktree-unavailable (PR #717, 2026-12-16)

- A NUL-delimited Git registry can contain a carriage return in a path → normalizing line endings can turn a registered worktree into a false removal.
- Git can omit a worktree from a successful listing when its admin link is missing → verify the registry is complete before treating an absent path as removal.
- A presence probe can outlast the original answer target → check the exact session or proposal again before delivery.

## detached-head-reads-unavailable (2026-12-16)

- muster: `track.worktree_presence` compared the checked-out branch with the run's branch → a Full access run whose agent ran `git checkout origin/main` (detached `HEAD`) read "Worktree unavailable" with only Archive; a worktree's identity is its Git link and nonce, never its branch, which an agent can change at any time.

## terminal-chat (PR #739, 2026-12-17)

- The plan had `muster interrupt` reuse `reply_to`, but `reply_to` only takes the `REPLY` states, which leave out `quiet` → before a plan reuses a guard function, check that its state list holds every state the new command must act on.
- muster: `herdr workspace list` answered `server_not_running` (herdr 0.9.5 installed, no server) and only Claude was run in Orca → every herdr value and the other Orca kinds are `not-run`; a pair with no pass stays off `LINES` and `INTERRUPT`.
- muster: a bare `pi` started by `hc run` in a scratch folder failed its model login (no provider key in that terminal's environment) → start pi with `--provider` and `--model` from `PI_PROVIDER` and `PI_MODEL` for a live proof, as `multiplexers/herdr-app.md` does.

## show-tool-edges (PR #760, 2026-12-17)

- Async remote copying needs owned process groups through spawn; execFile does not pass detached through → killing a negative execFile child PID does not cancel its copy tree.
- A helper retry can exceed an age-only lock expiry → reclaim only a proven-dead owner, so a delayed live request remains serialized.
- Writing lock ownership after mkdir leaves a hard-kill gap → populate a private candidate first and rename it atomically; reclaim a dead owner's exact PID-named file before rmdir, never recursively remove a contested lock path.
- A stamp check before a page write is not exclusion across processes → open and serve must share a publication lock around validation and final writes, with commands outside it.

## home-small (PR #765, 2026-12-17)

- Newest session activity cannot prove phase ownership → use the existing terminal or relay owner and leave ambiguous process identity unknown.

## muster: relay-chat-wrong-agent (PR #762, 2026-12-17)

- Recovering a torn worktree link by a branch that can change → another branch creates a duplicate run or detached HEAD prevents recovery; recover by repository, canonical worktree and nonce, and restore only the link without rewriting the run.

- A valid JSON card link can reference another live run → validate the referenced record against the actual Git-dir nonce and canonical worktree before trusting the link, including in `muster/events.py` rather than only the explicit tracking command.
- Checking directory existence before reading its branch races a worktree rename → confirm presence before treating a branch-read refusal as a held-answer failure, and reread when the state transition loses to a simultaneous answer.
- A native session's launch folder can be a visit to an opted-out checkout → resolve the proven explicit binding first, then check routing opt-in in its owning checkout before any run report.

- A missing legacy launch cwd may mean a deleted nested worktree, not a deleted subfolder → report unknown when the old root cannot be proved; new records store the canonical top before any deletion.
- Removing a native label restores the terminal's original-folder fallback → explicit Return must bind main with the same process proof, as relay Return does, to release an initial linked worktree.

- A concurrent phase projection still called report-derived relay location after ownership became explicit → trace newly merged callers too, and project phase from the persisted binding plus current hook-owner proof instead of restoring inference.

## engine-small (PR #768, 2026-12-17)

- Path.exists/is_file can suppress permission errors → ownership checks need explicit stat/read failure handling, and a closed agent session must not be mistaken for an archived run.
- A dangling record symlink fails stat like an absent file → observe the directory entry with lstat before reading, so a broken target reports an incomplete scan.

## multiplexer-adapters-2 (PR #792, 2026-12-18)

- Native workspace ID changes affect direct conflict cleanup as well as quiet cleanup → trace every remove_argv caller before replacing a path selector with an ID selector.
- Orca's visible agent list and process census can disagree across panes → aggregate matching counts cannot establish the absence of an agent in one missing pane; pass the native create reply locally for newly made shells.
- Orca 1.4.312 diagnostics memory reports sessionId (PTY ID), paneKey and login PID → verify the specific terminal's process tree to recover an empty shell even when another pane is live.
## orca-delivery-models (PR #797, 2026-12-18)

- Orca CLI and runtime 1.4.312 both support `agent launch --surface terminal --model` for Codex, pi and omp → the adapter can pass the resolved model without constructing an agent command line. Using a disposable worktree of the muster-live scratch repo, each agent answered OK with its selected model: Codex 0.179.0 `gpt-6-luna` (session model and provider `openai`), pi and omp `openai-codex/gpt-6-luna` (assistant records show model and provider, API `openai-codex-responses`). The native worktree removal deleted the scratch branch. No-model and Claude launches were not rerun live; the adapter keeps their existing default and explicit model behavior. Retry and refusal behavior was checked against CLI help and the shell contract, without provoking a lost receipt.
## adapter-launch-conformance (PR #799, 2026-12-18)

- muster: Native readiness and an accepted prompt can precede missing turn receipts → require matching hook evidence before calling a live launch successful; keep uncertain sends unreplayed.
- muster: Orca native runtime cleanup needs the operator's CLI environment while probe agents need isolated state → keep those environments separate and register scratch credential removal before staging.

- muster: Orca CLI and runtime 1.4.312: `ORCA_LIVE=1 bash scripts/test-engine.sh tests/test_orca_live.py` recorded Codex plain and role startup, recovery, hooks and write boundaries; pi prompt delivery was not proved and the omp role probe was interrupted. #104 stays open for pi/omp delivery and the full Codex ensure path.
- muster: Herdr 0.9.5, pi 1.10.0 and omp 19.7.1: `HERDR_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_live.py` found pi under srt but could not prove ownership or recovery from native process information; omp role readiness was not detected. #105 stays open for safe wrapped role launch and recovery.

## portable-track-binding (PR #801, 2026-12-18)

- muster: A session's ordinary event time cannot prove its current native binding: an unbound delayed event can advance it after a move. Save the validated binding's timestamp and process proof with the session and compare both before offering or executing its controls.
- muster: Herdr 0.9.5 with pi 1.10.0 and omp 19.7.1 in named disposable servers and empty agent homes: actual native owner proof bound worktree A, moved to B and returned to main; a synthetic session event lost ownership after each move. No agent hook, model turn or action delivery was exercised. Codex 0.179.0 briefly had an identified process but the owner was no longer provable at the first bind; no Codex move passed. Orca 1.4.312 with an empty agent home: pi 1.10.0 and omp 19.7.1 under an ordinary interactive shell passed actual native owner binding A → B → main with a synthetic event; Codex 0.179.0 was briefly identified but ownership could not be proved at the first bind. Direct-exec pi initially failed because native foreground contained both the login wrapper and its direct agent child in one pgid; after recognizing that exact layout, the same walk passed. Other foreground shells remain rejected. Actual agent hooks and action behavior remain unproved for all combinations. The named-server direct-exec smoke test passed separately.
- muster: A binding left by a replaced native process does not bind its successor. Save a newly validated unbound owner's process proof, and validate absence again under the binding lock before creating a run or recording its event; the old binding still prevents the old process from reclaiming the session.

- muster: Skipping the Track command when an explicit move enters an opted-out checkout leaves the old run attached. Release the same owner-addressed binding without creating a run in the destination.
- A separate Git directory can sit outside the main checkout, and even Git's worktree list can name that directory. The clearing step follows the actual return, so use the verified current checkout's top-level path instead of deriving it from Git metadata.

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

- muster: Herdr directly execs srt with node as the shell PID and the agent as a direct foreground child → check the exact wrapper, child identity, checkout and assigned name; native action acknowledgments are not necessarily JSON.
- muster: Herdr omp can report a stalled native prompt wait after the actual turn completes → settle uncertain delivery only from matching evidence of the original session.
- muster: A direct exec keeps the original shell PID across startup, but an interrupted controller may not save the child proof → persist and recheck the original empty-shell incarnation before exec; recover only the exact child, never replay an uncertain launch. Herdr clears a unique live name when an agent is replaced, so use that native target for a wrapped role prompt.

## orca-startup (PR #809, 2026-12-19)

- muster: The private startup file with the complete frozen envelope passed automatic delivery, challenge response, matching hooks and sandbox boundaries in a normal role and in lost-result recovery probes; a repeated normal role ensure returned delivery-unknown after one send. Plain normal and recovery both passed twice. The gate remains blocked for automatic role startup; no payload threshold was inferred or retried. Plain pi readiness remains open.
- muster: An isolated agent HOME also redirects the native Orca CLI to a nonexistent runtime → restore the operator HOME for native scratch cleanup. The initial four startup cases passed their evidence checks but failed teardown. Exact scratch branch cleanup and a second run with corrected cleanup removed the disposable worktrees.
- muster: A failed normal ensure skipped observation and erased the distinction between withheld submission, rejected identity and late receipt → capture actual native send and delivery-decision evidence before observing the same attempt within its existing deadline, and preserve the first failure.
- muster: A late exact receipt can arrive after an empty read while the original accepted input is still within its submission window → wait only inside the remaining monotonic budget with ownership and conflict checks. The amended live gate stopped three cases during tab setup before any send; this does not establish a delivery failure.
- muster: A single instrumented four-case gate passed after intermittent native tab Unknown failures → it establishes all four startup paths in that run, while the tab failure cause remains unobserved; keep the diagnostic on the test only.
- muster: A pre-grant observation of the fresh-shell predicate occurs earlier than the existing take_agent observation → distinguish an added opportunity for native visibility uncertainty from a proven regression; preserve guard evidence and record the intermittent failure. An exact receipt can settle explicit recovery despite a conflict that blocked the bounded wait → review recovery policy separately (#810).

## Plain pi on Orca (PR #812, 2026-12-19)

- A project trust dialog returns readiness before the first prompt → keep the original terminal, profile and saved launch alive while the operator chooses session-only trust. Recheck identity and ownership, then recover from disk. Starting over with a fresh profile asks for trust again.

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

## tmux-codex-role (PR #820, 2026-12-20)

- muster: a walled Codex (0.179.0) keeps a child `codex --codex-run-as-fs-helper` for its whole session, which a Codex with no wall does not start → a check that counts processes by program name sees two agents; print the whole process tree in a live test that fails on ownership, or the cause stays unknown.
- muster: `runs(argv, kind)` is also true for a sandbox or interpreter wrapper → an exception that says "a child of the agent" compares the program name itself, and its test has a wrapper as the parent.
## tmux-pair-reruns (PR #818, 2026-12-20)

- Four live pair cases failed twice. In three of them the cheap dispatcher model gave no exact ACK (a misspelling, added words, or no answer); in the fourth the worker mistyped the command once and the test's own reader missed an exit code once. All four passed at once with a sonnet-class dispatcher and the repaired reader → when a pass rule needs an exact answer from a model, choose a model that can give it before the two attempts are used.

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

## remove-typed-input-engine (PR #834, 2026-12-21)

- muster: a session file with no agent name is bound as claude (`core.kind_of`'s default), so a waiting send-back ended as "replaced" when the same session named pi → when a wait must survive a record that fills in later, leave the filled-in field out of the identity check.
- muster: the herdr analysis start (`muster analysis-start`, a tab whose own program is Claude) is shown by unit tests with the fake herdr world, not live → run it live once before relying on it; herdr can hand a closed workspace's id to another, so the start checks the workspace first.
- muster: a request's text to the person (`adhoc.blocked_request`) still said that muster types the answer into the pane, though the docstrings above and below it were corrected; the grep looked for `typed`, not `types it` → search for each form of the verb (type, types, typed, press, presses), and in strings that a person reads too.

## herdr-start-helper (PR #835, 2026-12-21)

- A live probe recorded an agent's version from the probe's own shell → `hc run` had started another install of pi (1.5.0, not 1.10.0), because the app's PATH and a login shell's PATH differ. Read the version from the agent's own screen, or start it by its full path.
- `hc wait --children all` right after `hc run` → it returned "idle" for agents that had not begun their first turn, so half-made reports were read. Wait for the report's own END OF REVIEW line, not for idle.

## codex-server-start-forge (PR #831, 2026-12-21)

- With `--remote`, `--cd` makes Codex ask for folder trust in a linked worktree of a trusted repository, though the same start in that folder without `--cd` does not → start the pane in the folder and leave `--cd` out.
- Orca refused `path:<this worktree>` with `selector_not_found`, because Orca did not make the worktree → a live Orca proof needs a worktree that Orca knows; plan it with one.
- A report whose send command had run but printed bytes that are no text was called "refused" (`UnicodeDecodeError` is a `ValueError`), found by the branch review → after a send has started, each error is "uncertain"; map errors where the send is, not in a wide `except` around it.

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

## never-ask-at-auto-or-yolo (PR #883, 2026-12-23)

- a start that goes around a multiplexer's own agent start loses that multiplexer's settings for new agents (Orca's permission setting) → name what is lost in the design.

## killpg-eperm (issue #884, 2026-12-23)

- muster: macOS `killpg` gives EPERM (`PermissionError`), not ESRCH, while a group holds only dead processes that nobody has reaped yet (300 of 300 tries) → after a kill, catch both; in a wait loop EPERM means "look again", not "gone".

## orca-permission-mode (PR #887, 2026-12-23)

- `claude --permission-mode auto` wins over `defaultMode` in the settings, but with `disableAutoMode` it starts in `default` with exit 0 (measured, Claude Code 2.1.357) → a text must not say that the flag always gives auto mode.

## track-step-zsh-path (PR #890, 2026-12-23)

- A shell block that an agent runs from a skill or a multiplexer file runs in the person's shell, often zsh → a variable named `path` empties PATH and `status` is read-only there, while the same block passes in bash. `bash hooks/multiplexers.test.sh` refuses these names; prove a changed block with `zsh -f`, because a `.zshenv` can put the real `hc` before a fake one.

## release-row-and-remove-worktree (PR #916, 2026-12-23)

- An agent that Home starts for one small job in the main checkout stays open when the job is done, and the relay lets one agent run in a folder → the first "Remove worktree" worked and each later one failed with "a relay already runs in this folder". A job of fixed commands with no judgement is run by the server itself, not by an agent.
- `git worktree remove` without force deletes new files and exits 0 when the config has `status.showUntrackedFiles=no` → pass `-c status.showUntrackedFiles=normal`.

# Show pages from remote machines in a local floating window

> Moved (2026-12-21): the show tool is now jasonrr/show.

## Problem

A show page opened by an agent on another machine (mbp-dev) runs terminal-browser there. The Mac only views its pixels over Herdr's remote path, and every new frame there can blank the whole pane: page updates, hover, every scroll tick. A desktop viewing a local terminal never flickers (see docs/learnings.md, show-pane-remote). Herdr keeps every pane of a remote space on that machine, and a mod pane can't hold a terminal, so the page can't become a local pane. A local floating window can show it.

## Chosen approach

Automatic, on the Mac only:

1. **`show.mjs watch`** runs in a kept hc terminal named `forge-show-watch`. It follows `hc events --json`, which pushes every terminal change, including those on other machines. When a terminal on another machine (address `<machine>/tN`) starts with argv `node …/show.mjs serve <stem>` after the watcher started, it opens a mirror window for it. It first asks that machine's `show.mjs parks`. A copy too old to answer `yes` doesn't know about parked pages, and would split a second pane on every update, so its page is left as a pane.
2. **Starting the watcher:** `scripts/install-herdr-mod.sh --watch` (opt-in, run on the machine you sit at) writes the marker `~/.cache/forge/show/watch-on` and starts it. `node show.mjs watch --ensure` starts it only where that marker exists, and replaces a running one only when its own forge version is newer. Claude, Codex and omp each have their own copy of forge, and replacing on a path mismatch would make them kill each other's watcher. `--ensure` runs from `show open`, `hooks/session-start.sh` and `pi/extensions/show.ts`. Herdr's unique terminal names stop two starts at once from running two watchers.
3. **`show.mjs mirror <machine> <stem> <serve>`** runs in a local terminal. It copies the remote `<stem>.html` and `.v.js` into `~/.cache/forge/show/remote/<machine>/` with `hc exec --on <machine> cat`, and copies the page's image and compare pictures (`file://` URLs) with `base64`, rewriting those URLs. It runs terminal-browser on the local page, and checks the remote `.v.js` every 1.5 s, copying the page when it changes.
   - It exits when the remote serve has ended, and the window then closes itself. A dropped connection doesn't count as ended.
   - If the person quits terminal-browser, or the mirror is killed, it ends a page it parked, like Close. If terminal-browser fails, it gives the remote pane back (`terminal.keep`). When it can't reach the machine to do either, it leaves the park record for the watcher to recover.
4. **The window:** the forge-show helper opens an overlay `window` with `key: show-<machine>-<stem>` and `keep: true`, so it remembers its spot and reopens after a restart or layout switch. Its layout is a 28 px forge-show header block above the mirror terminal. The header shows the page title and two buttons:
   - **Show workspace:** `agent.focus` on the agent that drew the page.
   - **Close:** ends the remote serve, then the mirror. If the remote machine can't be reached, it leaves the window open rather than strand a parked page.

   When a kept window reopens, the header checks its mirror is still that mirror, and closes the window otherwise: terminal ids are reused after a restart.
5. **Park the remote pane** with `terminal.park` once the helper acks, the mirror runs, and the serve is still that page's serve. Its serve keeps running, so command blocks still refresh. The watcher records each park in `remote/<machine>/<stem>.parked`. On start it reopens a window for any recorded page whose serve still runs with no mirror, so a mirror killed hard (an hc core restart) doesn't leave the page invisible. If no Mac window acks, nothing is parked and the phone keeps the pane.
6. **Remote `show open`:** treat a page terminal that is parked but still that page's serve (`hc get`: live, argv has `serve` and the stem) as open. Write the page and don't split, and on removal kill it instead of `pane.close`.

## Cut and why

- **Log panes:** not mirrored. They're text, so they don't flicker.
- **Mirroring panes already open when the watcher starts:** a first start could pop a window for every old remote pane at once. Reopen a page with a show call instead. Pages this feature parked are the exception (step 5), because nothing else would ever show them again.
- **Pinning the window to its space:** Herdr overlay windows float over every space. Chosen: open over whatever is shown.
- **Restart from forge Home, and reconnecting `hc events` inside the watcher:** `hc events` only ends when the core does, and the core ending ends the watcher's own terminal too. Session start and show calls restart it.
- **Following a page's later title in the header:** the title is fixed when the window opens; the page's own heading shows the current one.

## Open questions

- With a Mac window open, a parked page isn't visible on the phone. Accepted for now; revisit if the phone matters more than the desktop.
- Closing an overlay window can't be done by name (`overlay.close`), and a window closes itself when its terminal ends. Close in the header and quitting terminal-browser both end the page; a mirror killed hard is recovered by the watcher's next start (step 5).

## Deviations

- T1 commit 763ec2f, 357fc6f — deviation: `h_flex` is imported from `gpui-base` (`herdr-app check` rejects it from `gpui-kit`); review moved the header actions into `cx.spawn` with the overlay id captured in the click, so Close never reads `props()` after an await; the live probe's fake mirror needed argv holding `mirror <serve>`, or the header's kept-window check closes the window at once — parked: none
- T2 commit 3c9bcd9, 5d1fe01 — deviation: review found `open` split a second serve when `hc get` could not say (`unknown`); it now splits only on `no`, and on `unknown` writes the page, keeps the stored pane and says it could not check it — parked: none
- T3 commit 606a291, 2d52ddc — deviation: review fixes: `localPictures` returns `{ html, failed }` and a failed picture copy leaves the stamp so the next tick retries (a picture gone for good is re-read each tick); the mirror settles a `.parked` record only when its `serve` is this mirror's, so a stale record for an earlier serve of the same stem never gets that serve killed — parked: https://github.com/jasonrr/forge/issues/74
- T4 commit 5d12576, 87dd797 — deviation: after a successful park the watcher checks the mirror again and gives the pane back if the window went in the gap before the record; review fixes: a failed reopen of a parked page gives its pane back before killing the mirror (killing it first made the mirror end the page), the snapshot seeds the watcher's map of running mirrors (replacing `recover`'s `mirrored` set, so a replaced watcher never opens a second window and each retry sees mirrors that died since), and `.ready` holds its serve so an older mirror of the same stem cannot remove a newer one's — parked: none
- T5 commit 3b9c2fc, 53c4568 — deviation: review fixes: the hook reads `${HOME:-}` (under `set -u` an unset HOME made it exit 1 and drop the routing block), looks for node with show.js's extra folders appended to the inherited PATH, the install script rejects unknown arguments, and the pi test removes its temp folder; `readlink -f` without a fallback for symlinked plugin paths was accepted (macOS 12.3+ has it, and show.ts has the same exposure) — parked: none
- T6 commit 1ba705d (docs) — deviation: docs written by the controller (two paragraph edits); live check passed on mbp-dev: window headed "E2E 1" with table and chart, remote space listed only the shell (page pane parked), update reached the local copy ("E2E 2" shown in the page; the header keeps the first title by design) with one serve, killing the remote serve closed the window and left no `.parked`; the serve count used `hc get` per terminal on mbp-dev because `hc ls --json` carries no argv — parked: none
- review commit ca08ac6 — deviation: a failed reopen of a parked page with no Herdr window hides the record (`.parked.hold`) while the mirror dies, so the mirror's quit cannot end the serve; remote reads pipe stderr; `mirrorFor` returns whether a window shows and `recover` retries a false or a throw; the local copy's version is a hash of the local html, so a retried picture reloads the page; the watcher logs why a window did not show; the header carries `stem` and Close checks it; a watcher whose script is gone is replaced; `--watch` writes the marker before the node check — parked: https://github.com/jasonrr/forge/issues/75 https://github.com/jasonrr/forge/issues/76 https://github.com/jasonrr/forge/issues/77
- review commit 4826ccf — deviation: a park refusal is read from the thrown output (real `herdr-app do` prints `{error}` and exits 1) and removes the record, an unreadable reply keeps it; `recover` restores a `.parked.hold` left by a watcher that died mid-hold; the hold waits while the mirror check is not `no`. A re-run of the live check passed (open, update reloads with the hash version, close by killing the serve), except one of three opens whose park did not take — parked: https://github.com/jasonrr/forge/issues/78
- review commit 14f4dae — deviation: operator asked to fix #78 in this PR: after `terminal.park` the watcher polls the Mac's `herdr-app ls` for the serve terminal for about 2 s and parks once more if it is still listed; every park reply is logged to the watcher's output — parked: none

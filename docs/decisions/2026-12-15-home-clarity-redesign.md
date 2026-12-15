# Home says clearly whose move it is

## Problem

Home exists so one person can manage running agent work fast. Today it is hard to read, on both surfaces (web Home `home/`, native Home `herdr/mods/forge/main.js`):

- A message or an error is one small line (`saidLine`, `stepErr`, `paneMsg`) that the next load removes. There are no toasts.
- The web track page has no rail. Agents and Activity are drawn after the tab content, so the Chat tab pushes them off the screen. The native rail (220 px) shows only requests, the next step, agent addresses and commit hashes, while `tracks()` and `runs()` in `model.js` already hold the reason, the task count, the pull request and the release state.
- Web chat: the page scrolls, not the chat. No key sends a message. Each tool call is a card of its own with a 24 px gap.
- The two Homes share logic (`model.js`, `load.js`) and icons, but no design: the web CSS is a hand copy of `ui.js`.

Followed: `2026-12-06-web-home.md` and `home/AGENTS.md` (the lock; `load.js` loads, `home/` draws; each form names `repo`), `2026-12-12-web-home-track-page.md` (reversed here: one column), `2026-12-13-home-engine-actions.md` (a new step kind goes in `model.js` first), `2026-11-20-command-center.md` (lanes by whose move; no timers of a blocked state).

## Chosen approach

Pictures and the CSS they were drawn with are in `docs/decisions/2026-12-15-home-clarity-redesign-mock/` (`a-track-rail.png`, `a-track-phone.png`, `home.png`, `f-release.png`, `g-backlog.png`, `h-start.png`, `i-native.png`, `m.css`). Jason picked each from a picture. Build to the pictures.

**Shared design.** Native Home is GPUI, not a web page, so no CSS can be shared (checked: Herdr mods have no web view). What both Homes share is data, in two places:

- `herdr/mods/forge/design.js` (new, pure): the sizes, radii, spacing and the five tones (`you`, `work`, `stop`, `done`, `idle`: "Your move", "Agent's move", "Stuck", "Done", "Nobody is working"). `ui.js` reads it; `page.js` writes it out as CSS custom properties. Colours stay each surface's own (Herdr's theme; the web palette).
- `model.js`: `trackState(track)` gives the rail as sections of plain data (tone, headline, sentence, last change, actions; plan; pull request; agents; latest commit). `rowCard(row)` gives a Home card the same way. `toastOf(result)` turns a done or refused result into `{tone, title, text, action}`. Each Home only draws these. A word on a screen is written once, in the model.

**The rail** (both Homes). Top to bottom: whose move (the tone's words) with a headline and one sentence; the step buttons, one yellow button when the move is the person's; Plan as segments with the current task; Pull request (number, draft or open or merged, checks, review); Agents (address and status; no surface has an agent's own message, checked); the latest commit, with the rest folded. "Last change" is the newer of the run's `at` and the HEAD time. `PR_FIELDS` in `load.js` gains `statusCheckRollup,reviewDecision` (chosen without asking: one more field on a call that already runs). Web: the rail is a 340 px column on the right; the tab content scrolls inside its own column. When the track container is under 820 px (a container query, so a phone and a narrow window act alike) the rail becomes a strip above the tabs with the tone, the headline and the first button. Native: the rail is 300 px and the slim bar draws the same strip.

**Home.** Needs you and In progress are cards from `rowCard`: tone, title, the reason as a sentence, then the facts (repository, pull request, checks, tasks, last change). A request's question and choices sit in the card. Reply is a button that opens the field, not a field that is always open. Backlog and Done stay dense lines.

**Toasts.** Web: a stack at the bottom left. A refusal stays until closed and can carry one action ("Load the page again"); a done line leaves after 6 s. Native: a `Toast` piece in `ui.js`, same rules, in place of `stepErr`, `archiveErr`, `paneMsg` and the health line's tooltip.

**Chat** (web). The log scrolls inside the tab (`overscroll-behavior: contain`); the composer stays at the bottom of the tab. Enter sends and Shift+Enter makes a line; a switch makes it Cmd+Enter, kept in `localStorage`; with a coarse pointer Enter always makes a line. Tool calls in a row fold into one line ("Read 6 files", "Edited 3 files, ran 2 commands") that opens; the running call is one line with its time.

**Backlog and Start work** keep their windows. Backlog: native Home's Backlog stays as it is (Jason: it is good). Web Backlog shows the same columns from one model function (`backlogCells`): issue, title with the first line of the body under it, labels, From, By, age, Start; and the same filter (All, Created by agents, Yours). Its search box is always there and filters as you type; a label is a chip that toggles. This replaces picture `g-backlog.png` for the columns; a title keeps its `[p2]` as written, with no tag of its own, on both Homes. Start work: Where and How much are segments, with the sentence of the picked answer under them; the button names what starts ("Start on #614").

**Empty states** (pictures `j-home-empty.png`, `k-track-empty.png`, `l-backlog-empty.png`). An empty place says what is true and offers the next act; its words come from the model, so both Homes say the same. An empty lane that needs no act is one line ("Nothing waits on you.", "Nothing merged this week yet."). In progress with no work is a box with Start work. A chat with no message says whom you talk to, with the composer ready. An empty rail section says what makes it ("No plan yet. The agent writes one after the design."). An empty Design, Plan, PR or Issues tab (pictures `m-tab-empty-*.png`) says what makes its content and which step comes first; it draws the rail's yellow button only when that step makes this tab's content (the rule native Home has today in `nextButton`), else a link to the tab that comes first. The button is safe only under the rule that exists (`main.js` line 833): the track has a next step (`nextStep`), no agent works on the track now, and the step is not a removal; its tap goes through the loader core's `step` and its checks. In any other case the tab shows the words with no button (Jason's condition). A backlog search with no match names the search and the label, with "Clear the search" and "Start from a brief".

**Scripts and the release code** (Jason's decision, a change to the lock). Every web page may load scripts, as ES modules served by the server, with no build step. The CSP stays `script-src 'self'`: no inline script, none from elsewhere. Every form still works with no script. Because a script in the page can now tap a button, a Release answer on web Home needs a code that only the person knows: it is set, and changed at any time, by a step of `muster configure` (Jason's decision; a hidden question, blank keeps the code there is). The engine keeps only a scrypt hash (`hashlib.scrypt`, a random salt) in `<muster home>/release-code`, mode 600, not in `config.toml`, whose backups would copy it. `muster release-code check` reads a code from stdin and exits 0 (right), 1 (wrong) or 2 (none set); the code is never an argument. The confirm page has the field (`autocomplete="off"`); the server runs that command, through the adapter's `exec` with a new `input` option, before the loader core's `answer` runs. No code set: web Home refuses Release and says "Set a release code: run muster configure". Five wrong codes stop Release for 15 minutes (threat: a script that guesses). Threat the code stops: a script in the page, or a page that got past the Origin check, taps Release now. A release request takes a choice only: a typed note on it is refused, because the engine reads a note that equals a choice's words as that choice, and a note would pass with no code. The code is asked for a Release only; a Merge stays one tap (Jason's answer). Changed on 2026-12-15 (#629, Jason's answer): a Roll back asks for the code too, because it also moves the deploy branch. Not stopped, and accepted: a script already in the page reads the code while it is typed. Native Home and `muster decisions answer` ask for no code. This part is the first tasks of the plan, in the same pull request, before the task that adds a script to a page that had none.

**CSS**, each with its job: `@view-transition { navigation: auto }` (Home to track and back with no script); container queries (rail, cards); `@starting-style` (toast and window entry); anchor positioning with `popover` (the agent menu, the health tooltip); `@scope` (chat rules, which today collide with page rules); `overscroll-behavior: contain` (chat log, rail, windows); scroll snap (the tab strip on a phone); `scroll-state()` (the strip hides on scroll down, "Jump to latest" shows when the log is not at its end); a scroll-driven shadow under the bar; `sibling-index()` (toast stagger); `field-sizing: content` (composer); `light-dark()`. A browser without one of these still works: the piece only stays plain.

One plan and one pull request, in this order: release code; design.js and the model functions; web toasts, rail, cards, chat, Backlog and Start work; native Home.

## Cut and why

- A PaintWorklet for the spinner, CSS carousels, scroll-triggered animations: no screen here needs them, and a worklet is decoration.
- Live update of Home with no page load: not asked for. The one-minute reload stays; a refusal toast is kept in `sessionStorage` so the reload does not remove it.
- An authenticator code for Release: Jason chose the fixed code.
- A `--release-code` flag on `scripts/install-home.sh`: `muster configure` is the one place to set it.
- A web view inside Herdr to draw one Home for both: Herdr has none, and that is work in another repository.
- A chat tab in native Home: the agent's terminal is there.

## Open questions

None. Jason approved the design from the pictures on 2026-12-15.

## Deviations
- T1 commit adcb35e3 — deviation: check falls back to sys.stdin.readline when stdin has no buffer (test StringIO); configure skips the settings check when only the code changed — not fixed: none
- T2 commit e8544d06 — deviation: in-flight checks count toward the five-wrong lock (review p2: a parallel burst passed it); no exact 15-minute boundary assertion — not fixed: none
- T3 commit ff3184ac — deviation: none (cases a-i folded into one load test; an unknown verdict falls back to the failed text) — not fixed: none
- T4 commit 604e3227 — deviation: none — not fixed: none
- T5 commit f6d38c3d — deviation: trackState takes a tasks option (planTasks) for plan.current; since calls age(sec, now) in ms; a plan shows counts when progress.total > 0 too; backlogCells.age keeps main.js ago() words — not fixed: none
- T6 commit 55a4f129 — deviation: chat test compares the event by JSON (vm objects fail deepEqual); /home.js is tested through the app function; the Start toast shows only on the pick-a-repo window — not fixed: none
- T7 commit 3bcded70 — deviation: none in behaviour (cssVars and TONE_LABEL come from design.js); no browser screenshot yet, checked at the end — not fixed: none
- T8 commit 4729eef3 — deviation: empty In progress and Done lanes are added back in page.js (withEmpty: load.js leaves them out); the reload is home.js's timer with the meta tag in <noscript> (removing the tag does not cancel a planned reload) — not fixed: none
- T9 commit ff4fd690 — deviation: server.test.js tool-call ids changed t-2 to g-1 (same fault, outside the file list); .hint hides on touch screens too; .jump overlays the log with explicit grid placement (review p2: it was off the screen) — not fixed: none
- T10 commit ee534923 — deviation: matches drops a leading # from a typed word; by=yours with no GitHub login falls back to All; a global [hidden]{display:none!important} — not fixed: none
- T11 commit 380e64fa — deviation: no Requests label (the button and request blocks sit in the state section); "Plan written" when a plan has no task count; trackState gets no tasks in native Home, so the current task title is not shown there (as the task asked) — not fixed: none
- T11 fix 1015905e — row-action.test.js expected the old Open tab button beside a working agent; the test now follows tabStep. Web screenshot pass 6f4dec97: composer row as the mock, no doubled "No work is running", Pause has a button look — not fixed: none
- T12 commit 4c035cc6 — deviation: new icons/x.svg; row-action and answer-block tests read toasts through lastToast; Escape closes a toast only in Home; the toast position in Herdr is not seen yet — not fixed: none
- T13 commit ca5f4dff — deviation: main.js imports HOME_GROUPS to put back the empty lanes; cards not seen in a real Herdr window yet — not fixed: none
- T14 commit 06e0c7db — deviation: none (no stale find=1 or one-script sentence was left to remove) — not fixed: none
- review commit fe56fbde — deviation: native Backlog's Yours needs a known login; configure asks "Set the release code?" when only the code changed and says why a short code is refused — not fixed: https://github.com/jasonrr/forge/issues/628 https://github.com/jasonrr/forge/issues/629

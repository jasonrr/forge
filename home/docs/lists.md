# Web Home: the lists

Paths are from the repository root. The root `AGENTS.md` applies too.

## The data of a row

Each row of Home that is work (not only an issue) and the Track page have one key `t`, the row as facts: repository, branch, status, title, line, phase, plan, issue, where it runs and with which model, pull request, last change and activity (`trackFacts` in `model.js`).

A row's `mockups` are the ids (`<folder>/<file>`) of the mockup files that are new in its worktree (`REPO_SCRIPT`); it comes with the repository's status, so it can be 60 s old.

`parseWorktrees` in `model.js` excludes Claude Code's linked subagent checkouts before Home builds tracks or looks up their PRs: the directory is `.claude/worktrees/agent-` followed by 17 hex digits and Git reports a `CLAUDE_BASE` marker in its worktree metadata (`REPO_SCRIPT`). An ordinary Git checkout with the same name but no marker is still a track. Home leaves the files and Git records alone.

Each entry of `repos` in `/api/home` has its `icon` and its `counts` (`working`: the groups work and wrap; `needs`: needs and stuck), from the rows of that answer by the repository's folder: a row whose repository has no folder on this machine counts for none.

The data holds only what `app/` reads: a lane is its `key` and its `rows`, a row has a `card` only for a problem (`parts`), and what a row says and looks like comes from its `t` (a test in `api.test.js` lists the keys, #871).

`engineDown` is true while the engine's last read failed (not for a list that is cut short, and not on a machine with no engine).

The `line` of `t` says only what the agent does: `trackFacts` takes a run's reason without "full access", "sandboxed run", "not locked in", "task n of m" and a bare "blocked", which the columns show; the row of a release with more than one change (`releaseOf`) is the release's and not the run's whose card asks: `trackFacts` gives it no branch, pull request, plan, activity or place, its line names each change, and it leads to no track (`own` gives the run's facts, for its Track page; #915); the card of the Track page has the whole text (`runLine`), but not when the header's line is its end.

A repository has an icon: `repoIcon` in `model.js` takes the line `icon: <name>` of its dev-loop file when Lucide has the name (`vendor/lucide.json`), else the one of the 12 in `REPO_ICONS` (`app/icons.js`) that the base name of its folder picks.

## A row's action

The model decides each row's action (`rowAction`: Answer or Reply, the row's step, and whether Archive and Try again are offered, and a second step "Remove worktree" for an archived folder or an empty track (`isEmpty`: no commit of its own, no pull request, no agent, no run)).

Home removes a worktree itself (`removeWorktree` in `actions.js`): `git worktree remove` and `git branch -d` in the main checkout, never with force, and it opens no agent (threat: an agent that ended its work stays open in the main checkout, and the relay lets one agent run in a folder, so each later removal was refused; #915).

A merged track of the engine whose relay agent only holds a question offers Remove worktree, not Open agent: that question counts no more. An agent that works, or whose state is unknown, keeps Open agent. After git removed the folder, a removal ends the track's relay agents (`muster relay end`); one that did not end is named with that command. A terminal's agent stays: the terminal is the person's. Nothing goes when Home could not read the track's agents at the tap (`missed` in `adapter.js`), when its agent has a question that the button did not show, or when another worktree is inside its folder.

`actOf` in `server.js` only maps its step kinds (`WEB_STEPS`) to a link, a post, a button to the agent's tab (`POST /focus`, which runs the `focus` of the file that lists the agent; a relay agent's is a link to its Chat tab) or nothing, and `row-action.test.js` walks every kind of row through it.

A `start-needed` row is drawn like a "design needed" row with the engine's reason, and its button "Start it with Full access" (`designStep`) opens an agent on the issue with /forge:start.

A request of kind `cleanup` (a workspace that cleanup kept) is a Needs-you row of its own and never a run row's (`asks` in `model.js` leaves it out): "Workspace kept in <repository>", the question's text, its worktree and workspace when available, guidance, and its choices in the Answer block; the confirm digest covers those locations; "Back up and remove" asks first (`confirmOf`).

## Runs with an unusual state

When a run retires between polls, Home checks the worktree list again. A retained Full access folder still has its Git card link. Only a complete engine read can mark an absent card archived. An omitted card blocks Start and removal, including a tap from an older page. Closed PRs attach only by the owning run's PR identity.

Full access Archive removes the run from Home and leaves the folder. A retained folder offers Start and Remove worktree. A stuck Merge request with no agent available to reply can be archived after confirmation. The engine still refuses a live session. An unavailable worktree with any open request cannot be archived.

A merged row tells the person when the worktree can be removed. For uncommitted files it directs them to Terminal to commit or stash first. Linked Homes show the same guidance and open the owning Home. Single removal asks for confirmation with the same warning as bulk removal and checks the track again after confirmation.

Run delivery outcomes come from `muster status --json` in `deliveries`. Home and Track show the escaped evidence and guidance alongside the run. The same run can have a new answerable request while an earlier answer waits for its original session or has a recorded delivery outcome.

A Full access run with `worktree_presence: "unavailable"` stays in Needs you while its worktree is unavailable. Home keeps its own row even when the repository scan finds no worktree and `worktree_own` is false. Home and Track offer Archive when eligible, preserve release requests, and withhold actions that need the worktree. Local actions read the engine again before acting. Restoring the original worktree lets the engine verify its identity and resume the same run.

A run with `worktree_presence: "removed"` never shows as a track: `homeModel` takes that path out of Home's list of worktrees when a good engine read began after that list was made. Its merged pull request stays under Done this week, with no step.

## Phase and status

Home's rows and the header of an open track draw loop phase beside activity using the same map in model.js. Sandboxed runs use their current step or role. Full access runs use the optional phase in muster status, which is that of the agent that entered a skill last. Beside an open pull request a Full access phase of design or plan does not count (`phaseAt`): the build opened it, and a Codex that builds from a brief reports no skill. Known phase remains visible while that session waits or is idle.

`statusOf` in `model.js` is the one rule for what a row says: its `group` (needs, stuck, wrap, work, idle, done) and, for needs, its `sub` (answer, review, merge, release, agent-idle, other; the first that holds in the order release, answer, merge, review, agent-idle, other, but an unavailable worktree gives `other` before `answer`; a Merge request that the engine calls stuck is no merge, and a Full access run whose agent stopped and waits is `answer` unless a merge that can be tapped now waits, or a review with no Merge request that is off).

`trackFacts` gives a row as facts (the `t` of a row on the wire), and `phaseAt` its place on the way Design, Plan, Build, Review, Merge, Live: the rule table is the comment above it.

The lane is another thing (`group`): a stuck or an idle row stays in the lane it has.

A row of the actor `nobody` is `wrap` ("Wrapping up") when the engine's row is `wrapping`, `ready` or, for a Sandboxed run, `recommended` (its Merge waits for the checks), and for both kinds `merged` (its Release now waits for CI): `wraps` keys on the engine's words and works nothing out. Home holds no timer for these.

## The lists, their address and the Floor

Assistant follows Done this week in the rail and the phone view bar. Start work has its own button. The Assistant view has no list filters.

The lists. `Lists` in `views.js` draws Home (`/`), Backlog (`/backlog`) and Done this week (`/done`) in one shell: the rail (the logo goes Home, then the three views), the top, and on a phone two floating bars of tinted glass (`.hfilter`, `.hviews` and the round Start work; design `docs/decisions/2026-12-23-home-liquid-glass-bar.md`): the list shows through, so words on them use `ink`, a count badge has a solid `tone`, and a test in `design.test.js` holds the filter row's words and counts to 4.5 to 1 over a yellow button; the glass stands on the element itself, never on a pseudo-element in an isolated or clipped box, which lets sharp text through.

The address holds `repo` on each view, `group=status`, `needs=1`, `view=list|floor`, the search `q` and on Home the choices `phase`, `status`, `runsIn` and `pr`. The theme is the browser's (`localStorage["forge.theme"]`). The rail's choice is the browser's too (`localStorage["forge.rail"]`, `railNow` and `setRail` in `main.js`). An address that names no `view` takes the one this browser chose last (`named` in `logic.js`), so an address of Home always says what is drawn.

`drawnOf` in `logic.js` is the one rule of what Home draws at a width (`shownAt` asks it for an address and a window: `main.js` at each draw, and the walk of `states.test.js`): the Floor has room when `FLOOR` (1044 px) is free beside the narrow rail (56 px), so from a window of 1100 px. Its six columns then have about 145 px each. An open peek takes no room from it: the Floor keeps its width, the peek's column hides its right 410 px, the list's box scrolls sideways (`.flr.pk .floor` in `page.js`), and the selected token is scrolled into view. Beside a peek, the open part of a token is as wide as the part of the list in sight allows (`.flr.pk .fopen`). Without that room Home is the list and the address keeps the choice.

A Floor token puts the title above status and plan progress. Selecting the token reveals its actions and keeps the count visible. The Floor has the list's own groups by repository (`screenOf`), each split into six columns by `columnOf` (`floorOf`): the same tracks, the same counts.

When List and Floor take each other's place (`swapped`), the row that was drawn as selected is stored first, so it stays the selected one. The address that the switch leaves names the view that it drew (`leftAs`), so one Back leads to it.

A row's title, and Space, open its track beside the list: the list's own address with `peek` (the worktree; empty for a row that has no track) and `tab` (`toPeek`, `toTab`, `toClosed` and `frameOf` in `logic.js`). Under `PEEK_MIN` (1100 px of window) the same address is drawn as the track alone, so a resize, a reload and a shared link keep the track and the selected destination; a missing tab resolves after Chat availability is known; `Open full page` leads to `/track`, which a title's link has too for another tab of the browser.

The peek is 410 px wide. The rail has icons only when the person chose that with the button at its head (`button.hrb`), or when the width forces it: under `RAIL_PEEK` (1280 px) beside a peek, and under `RAIL_FLOOR` (1512 px) beside the Floor (`railOf` in `logic.js`). When the width forces it, the button is drawn disabled, with its reason as title. From 900 px up the class `slim` on `.hm` draws the narrow rail.

A step of j, k or a tab's arrows replaces the address, a tap adds one. The way back brings the list's scroll place again (`keepScroll`).

Under 900 px the width alone rules: the rail has icons only and its button is not drawn. Under 640 px the bars take its place, and every target there is 44 px high. The header opens a Home controls sheet with Settings, Shortcuts, Update, Refresh, the theme switch and links to other machines. Closing it returns focus to the header button, including after Shortcuts and Update.

## A row and its open part

A Home row keeps its main action centered on the right. The button face is 30 px high and its tap area is 44 px high. Below 800 px of list space, status, progress, activity and metadata move below the title. On phones the action sits beside the title and branch, with progress and metadata on separate lines below. Where details are available the status and chevron are one button. The open part shares the row highlight. On Floor the open part names its track below the repository line.

An answer that did not arrive (`deliveries`) is said in the quiet line of the closed row.

A group's heading sticks to the top only while a part of its rows is in sight under it (`--tail`), and a row that is scrolled to comes under the heading, not behind it (`scroll-padding-top` of `.hlist`, the heading's height).

A row has one button (`buttonOf` in `logic.js`): a recommended merge (it says "Merge"), Release now, a step or a link acts at once. What must be read first (any other answer, a question, a command, a problem) has a button that opens the row.

A PR tab button says Review PR; an agent step says Start review. A running merge check says Waiting for checks and leaves the Merge choice off in both the row and its open part; other choices and the engine’s own reasons stay available. The row’s summary moves into the open part so its full text can be read once.

The open part draws the same `Ask` and `Acts` as before, one row is open at a time (`open` in `main.js`), and while it is open the row's own button is not drawn, so no form is there twice.

Backlog and Done rows expand from the title, chevron or unused row space; links, controls and selected text keep their own behavior. Backlog shows cached issue text as plain text and links to the original. Done keeps Open track inside its detail, while Space can peek at a closed local row.

A tap anywhere on a row whose title is no link (it has no track to open, such as a release) opens and closes it, as its chevron or its Answer… button does (`bare` in `main.js`); a drag that marks text does not.

The row that a person opens becomes the selected one, its open part takes the focus (never its text box), and Enter inside an open part belongs to that part's controls (`inside` in `homeKey`).

What a person typed or picked in an open row is kept by `typedOf` in `taps.js`, by the form's name and the field's, and put back after each draw until that form's POST ran: closing the row, another grouping, a filter or another view never loses it. The name is taken when the form is sent, because a row that is closed while the POST runs leaves the form with no row; text typed after the send stays.

## What is missing or off

While Home cannot know what is on this machine (`countKnown` is false; a linked machine that is not read is in [Rows of other machines](#rows-of-other-machines)) no text says that nothing is there: the empty states, the headings and the Needs-you count say "Can't tell" with the first of `warns` (`needsSay` and `screenOf` in `logic.js`).

A repository whose issues could not be read keeps its heading in the Backlog, with Try again.

Start work is off only with no repository or while no place can open an agent (`startOff`; `up` in `/api/home` and `/api/backlog` is true when any place, a terminal or Forge, can), never because of the engine.

A button that needs the server's default place (a row's next step, Pause; not Remove worktree, which opens no agent) stays where it is while that place can open no agent (`ownOff` in `server.js`: it is down, or every agent kind installed there is not proven, `NONE_PROVEN`), and so does Open agent while the agent's own program does not answer (`offOf` in `adapter.js`; inside Herdr, a Herdr agent while no Herdr window is open): the server sends it as `{ label, off }`, its reason and nothing to post (`offAct` in `server.js`), the page draws it disabled, and the open part of the row says the reason in words. It is never left out.

An agent whose program tells no status (`unknown`: tmux, and at times the Herdr TUI and Orca) reads "open" (`statusWord` in `model.js`), and its row's step is Open agent, so no second agent starts in its worktree.

The pictures of the states are in `icons.js` and take their colours from classes, because the CSP refuses a `style`.

## Filters

`ViewBar` in `views.js` puts the same filters above the results on a wide screen and above the views on a phone. The views count all repositories (`countOf` with a null repository). The result count follows the visible rows. Needs you counts the chosen repository and uses `needsSay` even when a read failed. On a phone it can also take a person back to Home from another view.

All repos opens a searchable list with repository icons and counts for Working and Needs you. Filter offers the choices present in the rows (`filtersOf`). On a phone both pickers are bottom sheets. The filter sheet has grouping separate from filters. A tap on a selected filter's × removes it. Clear all keeps the grouping, List or Floor and an open peek.

On Home and Done, typing searches the title, branch, repository and issue or pull request number. `screenOf` applies every filter before making groups. List, Floor and the keys use the same rows. `searchTracks` adds a history entry for the first edit and replaces it while typing. On a phone the search box takes the place of both bars above the keyboard. Done leaves the query in the filter row.

Done this week says how many of the tracks on screen still have a worktree on this machine, with **Remove worktrees…** (`removables` in `logic.js`: a row of this machine that offers Remove worktree now; the filter and the search narrow them; no button at zero). It opens one dialog that lists them, all ticked, with one box for all. A track whose agent holds a question says so. The list stays as it was at the tap, whatever new data says. `POST /remove-worktrees` sends the ticked ones, and the server checks each again before it removes it. Design: `docs/decisions/2026-12-26-remove-finished-worktrees.md`.

## Rows of other machines

`machines` in `/api/home` has one entry for each `--link`, with its rows (`machines.js`). `lanesOf` in `logic.js` is the one place that puts them with this machine's rows, so the lists, the Floor, the filters, the search and the counts all have them. `rowAt` reads `lanes` only: a worktree of another machine can have the same path as one here.

A row of another machine shows the machine's name after its title. Its title and its one button ("Open ↗") are links to its track page on its own Home, in a new tab. A row with no track page there (a release, a cleanup) leads to the list it is in. It has no form and no open part, except on Done: a remote row expands to show its information and Open track, without local actions.

It stands under the repository here that has the same GitHub address, or the same name when one side does not know the address; else under a heading of its own, with no Start work. A change that both machines list in Done shows once, by its repository and pull request (one with an answer that did not arrive stays). No other row is left out, because it may be a request.

A machine that cannot be read says so in one line with the reason (`machineSays`), and its last rows stay, marked "old". A Home that nobody had open answers with what it had while it reads GitHub (`refreshing`): its rows are "old" until the next read, 5 s later. Until it is read in full, and while this machine is read well (`partial`), Home shows what it knows: the counts of Needs you, the rail, the phone bar, the repository picker, the result line and the Floor's "this week" have a plus (`atLeast`, `countSay`; the hover text names the machine), the counts in a heading and on Done's own line do not, and a text that says nothing is there names this machine ("Idle on this machine"). A heading of a repository that is not here, with idle rows of other machines only, says "Can't tell". The Backlog's count has no plus. A failed read of this machine wins: it says "Can't tell" as above (`unsure`).

The Backlog and Start work are for this machine only.

## Backlog and repositories

The Backlog of every repository is read by the app, one `/api/backlog` call for each (`loadBacklogs` in `main.js`): on the first load, when the Backlog is opened, on another search or filter, after an action, on `changed` while the Backlog is open or when the list of repositories changed, and on the minute timer (the rail shows the count, beside a track too). A repository that did not answer keeps the rows it has for the same search, else it shows as `failed`.

Typing in the Backlog's search box hides rows by their `data-text` at once (`matches` in `logic.js`). Enter makes it a new address. Clearing the query keeps the author and labels. Changing the repository clears its labels.

The `by` filter (`all|agent|yours`) is applied on the server with `backlogPass`; Yours needs the GitHub login (`core.snap(...).data.me`) and is not drawn without it.

Home also learns repositories from the `repos` key of `muster status --json` (each configured repository with a clone on the host). Each of those repositories is loaded on every refresh like any other (worktrees, pull requests, issues), its tracks show in the three lists, and Start can open an agent in that clone. Repositories that the multiplexer or the folder lists name stay first, so Home still opens on one of them; with more than one repository, Start with no `repo` asks which.

## The app's own rules

The app's own rules, each from a fault a review found:

- An answer that arrives after the person went to another page or another track only shows its toast (`leftPlace`, `afterPost`). A list's filter is no place: the answer names the repository of its form, which never becomes the filter, and a person on a list stays on it (`under` in `main.js` is the last list's address, also kept in `sessionStorage["forge.list"]`: a dialog closes to it and a track's way Home goes to it). An answer older than the last one applied, or for a dialog that was closed, is dropped.
- Text a person typed and a choice they picked are never replaced. A field gets its first state by `defaultValue` or `defaultChecked`, never `value` or `checked`, and a form, a request or a choice has a `key` that says which one it is, so an answer never moves to another question. What a person typed or picked in an open row or on a track is also kept by the form's name (`typedOf` in `taps.js`: the row, the action and the hidden fields without `repo` and `tab`) and put back after each draw, so closing the row, another tab, another track and a reload of the page (`savedMap`, `sessionStorage`) lose nothing. It ends when the form's POST ran: `forget` takes what the form held when it was sent (`sentOf`), so text typed after the send stays, and in a document it is then merged against the text that was saved. An edit of a design or a plan is kept with the base, the branch and the file it began from, and opens its editor again until it is saved or cancelled. Edit, Save and Cancel take the place of the address they leave (`onlyEdit` in `logic.js`), so one Back leaves the tab. The chat keeps its own box the same way (`drafts` in `chat.js`).
- A POST with no JSON answer says that it may have run (`unanswered`): the browser cannot tell a POST that never left from one whose answer was lost. Only a 413 says that nothing ran.
- A tap shows at once, before anything is awaited: the pressed button says what it does (`doing` in `logic.js`: "Merging…", "Starting…"), has the class `going` and `aria-busy`, and every button of its form is off. A tap marks a button with `aria-disabled` and never writes `disabled`, which is Preact's: so the end of the tap leaves what new data turned off meanwhile (#853). `onSubmit` refuses a form that such a button sends (`held`), and a CSS rule for a button that is off uses `OFF` in `page.js`, which means both. So is every other form on the page that sends the same action for the same `id`, `card` or `key` (`thingOf`), and the same button there has the same look: the row, its open part and the card of the open track can draw one request, and one tap answers it. The server refuses a second answer to a request while the first one runs (`guard`). `taps.js` keeps each one by its tap id until the POST answers, writes the step of a `progress` event into it (in Start too: the line beside its button says a refusal or a reason, never the step), and draws it again after each draw, on the new button when the row was drawn anew. A Reply to a question (a nonempty `expectAsk`) also dims and makes inert both the choices and free text while sending. A refusal restores them immediately. After success the tap ends and that question (its run and its `expectAsk`) stays inert wherever the page still draws it: a failed refresh, or new data held back by another field, can leave it on the screen. Another question of the same run is on at once. The look never says an outcome: "Merged" and "Released" come only from the server's data.
- `#page` (a list or a track) stays the same element while its content loads and changes: else Preact moves the dialog after it, and a field that is moved loses the focus.
- A dialog (Start, a confirm) makes the list under it `inert` and takes the focus. Escape, ✕ and the shade close it, but not while its own POST is on its way.

## Update and restart

Update (`UpdateButton` in `views.js`) is in the rail's foot, in the phone header sheet, and in the code warning. Its box (`UpdateBox`) has these phases: `checking`, `ready` (what is new, and Update and restart, or Restart), `running` (the step; Close leaves the work on), `failed` (the reason; a button again where a retry can run) and `reload` (Home runs again, and a Start work text or a picture in a chat would be lost by a reload, so the person loads the page). `main.js` asks `GET /api/update` each second while a run is on, loads the page again when `boot` changes, and opens the box by itself for `failed` and `reload`, but never over a confirm or an open Start dialog: then it says it in a toast.

## The state map

The UI state map is `home/states.js`: the lane and the status of each row of the engine (`ROW_STATUS`, with what the engine always prints beside the row, and `MODIFIERS` for what else decides it) the life of a tap (`TAP_STATES`, `TAP_STEPS`), the life of a question with its Reply forms (`QUESTION_STATES`, `QUESTION_STEPS`) and where the person is (`WHERE`, `WHERE_STEPS`, `WHERE_DATA`: the view, the repository filter, the grouping, only what needs me, List or Floor, whether the Floor has room, the width, the theme and the rail, and the empty state of each view for each kind of data) the Start work dialog (`START_STATES`, `START_STEPS`) and the open track (`TRACK`, `TRACK_STEPS`: beside the list or alone, its tab, the width, the kept text and the streams). The page does not load it. `states.test.js` walks each row, each step of a tap and each step of the dialog with Home's own code, and fails when a row, a state or a step is missing.

`answered` in `app/logic.js` decides what a POST's answer does (the toast, the confirm, the way on, the new data, and whether a Start form stays): `main.js` and the walk both call it, so a new decision of that kind goes there and not into `main.js`. The walk does not run what `main.js` does itself: it ends the tap and resets a form that ran.

Where the person is, which rows and groups a view shows, its counts, its title and its one empty state are pure functions in `app/logic.js` (`placeOf` to `titleOf`; `screenOf` is the one place that picks an empty state, so no view is ever blank), and so is the one button of a row (`buttonOf`).

The Start work dialog is there too (`startDrafts` to `startSaid`): its open with the kept text, the choices it opens with, one choice, what is missing, what the button says, what the tap sends and what a refusal says. The open track is there too (`openOf` to `streamOf`). Start work's walk uses `GET /api/start`'s own answers, and `start.test.js` holds that `POST /start` refuses exactly what those answers give as off.

A change to a status rule, a step of a tap or a view rule changes the table and its walk in the same pull request.

The engine's rows come from `engine/tests/contract/states/rows.json`, which `engine/tests/test_home_rows.py` holds equal to the engine: a new row of the engine changes that file first, then the table. That file covers rows only: `MODIFIERS` is kept by hand, with the code each entry comes from named beside it (the engine's, or `relayWaiting` in `model.js`).

A row that is wrong today is in `DIFFERS` with the status it has `today`, and its test is a `todo`; when you fix it, change its row and take its line out.

Test: `node --test home/states.test.js`.

Track row facts carry `issues`, the distinct closing and explicitly named design issues, and `issueRepo`, the owning checkout's owner/repository. Older rows can carry only `issue`. With no owner, issue numbers are text; release rows show no issues.

A clean, idle Full access chat with no pending work offers Reply or Remove worktree. The compact row says Agent idle and Reply or end. Removal is optional and confirmed individually; Home checks for new commits and open pull requests again before it removes the folder.

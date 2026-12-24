# Web Home: server and safety

Paths are from the repository root. The root `AGENTS.md` applies too.

## The lock

The lock, each control with the threat it stops. Do not remove one without a new design:

- Every port (two, or four with `--allow`) listens on `127.0.0.1` only. Threat: anyone on the local network taps Release now.
- The tailnet ports (the local port plus one, and plus three for the release page) are the only ones `tailscale serve` points at, and every request on it must carry a `Tailscale-User-Login` from the `--allow` list. Threat: the tailnet's second user, or a tagged device.
- On the local port the `Host` must be that port's own name. Threat: a page points its own name at 127.0.0.1 (DNS rebinding) and reads Home.
- Every POST must have an `Origin` that is one of that port's own addresses. Threat: a web page open in the person's browser posts to this server.
- Every answer of the app's ports carries (the release ports have a stricter one, two items below) `content-security-policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'`. Threat: a web page puts Home in a frame and gets the person to click a button in it; that click has Home's own `Origin`. Home draws no frame itself. `script-src 'self'` lets only Home's own files run (the app's files in `APP_FILES` and `/vendor/htm-preact.mjs`), so no inline script and no script from elsewhere. `default-src 'none'` with `connect-src 'self'`, `img-src 'self' blob:`, `style-src 'self'`, `form-action 'self'` and `base-uri 'none'` lets a script in the page load and send nothing outside Home (threat: a vendor script that turns bad sends chat text or the release code elsewhere); so no page has a `<style>` block or a `style` attribute, and the CSS comes from `GET /home.css` and `GET /chat.css`.
- A Release answer and a Roll back answer each need the release code (both move the deploy branch; #629; `muster configure` sets it; `muster release-code check` compares; `actions.js` `answer` calls the adapter's `checkCode` after its fresh read; five wrong codes stop Release and Roll back for 15 minutes). Threat: a script in the page, or a page that got past the Origin check, taps Release now or Roll back. The code is typed only on the release origin's page, which runs no script.
- Release now and Roll back are answered only on the release origin: two more `127.0.0.1` ports (each app port plus 2), which serve one plain page (`GET /release`, `POST /answer`, `GET /home.css`; anything else is 404) with `script-src` closed by `default-src 'none'` and `frame-ancestors 'none'`. The loader core's `answer` refuses a release choice that did not come from that origin, and refuses every other answer that did (`release` in `actions.js`). Threat: a script in the app's page (a vendor file that turned bad) reads the release code as it is typed, or draws a false code box. On another origin the script cannot read the page or post as it, and a code it tricked out of the person does nothing from the app's origin. Accepted: such a script can still start an agent or send chat text; the pinned vendor files and the CSP are the guard for that. This holds only while the app's own policy keeps `form-action 'self'` and `connect-src 'self'`: they stop a script in the app from posting to the release origin, so a later stage must not loosen either.
- A successful Release now result includes a two-second HTML refresh to the exact Back to Home address, including a track and its tab when present. The result and the button stay visible until navigation. Confirmations, refusals, failed answers and Roll back stay on the page. Identical overlapping release forms share the engine answer and render each browser’s own Home address (`releasing` in `server.js`; design `docs/decisions/2026-12-23-release-return.md`).
- `POST /doc` writes a track's design or plan with no release code. Accepted: the same person (the Origin check, the tailnet allow list) can already start an agent on that track with any text; the file is found from the server's own row.
- `POST /retry` (Try again on a run whose launch failed) runs `muster recover <card> --background` with no release code and no confirm. Accepted: it moves no deploy branch and removes nothing, the card is found from the server's own rows, and the same person can already start an agent with any text. It does not hold the one-action-at-a-time flag (`act`): a launch can take minutes, and the page waits only for the worker acknowledgement (up to 30 s). The worker retains the existing engine locks until recovery ends, so another recovery is refused rather than queued. Home shows the outcome from the run record; output is in the data dir's `logs/recover.log`.
- `POST /activated` (Done on a Make it live row: a merged change whose activation is not verified, the engine's `<run>:activation` row under `blocked`) asks first (the confirm carries a digest of the row's id, run and text, and a row that changed since runs nothing), then runs `muster activated <run> --evidence /dev/stdin --unverified` with no release code. The engine refuses `--unverified` for an activation that is already verified, so a late tap never replaces the coordinator's check. Accepted: it moves no branch and removes nothing, it only records that the person reported the change active and that nobody checked it, and the row is found from the server's own rows. A checked activation stays the coordinator's (`muster activated` with the live check's output).
- `POST /chat/upload` takes a person's picture as raw bytes and saves it in Home's own folder, with no release code. Threat: a page that got past the Origin check, or a big body, fills the disk or makes Home write a file that is no picture. Held by the Origin check and the tailnet allow list, a body over 7 MiB refused as it arrives, a kind taken from the bytes (no name from the request is used), at most 200 files in a folder that is 0700 and the user's own, and a sweep of files older than 7 days. The reply names the file by an id (`<uuid>.<ext>`), never a path, and the send takes only ids. `POST /start/upload` is the same with no chat to name, held by the same controls, and `POST /start` takes only ids and turns them into paths itself.
- `GET /chat/image` serves a file the engine's chat log names. Threat: an agent writes `~/.ssh/id_rsa` (or a page elsewhere asks for it) as a picture and Home hands it out. Its checks are in [Track page](track-page.md), under Pictures. It sends the file with `nosniff` and `cross-origin-resource-policy: same-origin`.
- `POST /chat/stop` for a terminal chat runs `muster interrupt` with no release code and no confirm. Accepted: it ends one turn and loses no work, the run is found from the server's own rows, and the same person can already type into that agent.
- The browser of each device keeps the text of its last 20 chats, also after the device loses access (the Cache API, [Track page](track-page.md)). Accepted 24 December 2026: the engine has redacted the text, and the browser's "clear site data" removes it. The markup is the server's own, and `script-src 'self'` holds for it.

## Reply and approve

`POST /reply` sends a Full access run's id and the text; the loader core's `reply` finds the run again in its own data and runs `muster reply`. The run's optional `ask` gives Home and Track each nonblocking question and its choices. A multi-question form submits all answers together. The core assembles the reply from the question text and option indices after reading status again. Every Reply form carries `expectAsk` for the displayed occurrence or an empty value when it shows no question. The engine checks it again after it finds the agent's session.

`POST /approve` sends a Full access run's id, `expect` (the id of the command the page drew), `act` (`allow` or `deny`) and a reason; the loader core's `approve` finds the run again, sends nothing when the agent asks for another command by then, and runs `muster approve`, which checks the id again and answers through the agent's own app-server, with no key pressed. It needs no release code and no confirm. Accepted: it answers one command the person sees on the page, the same person can already start an agent with any text, and a tap for a request that changed answers nothing.

## Forms, HTML and vendor files

A POST never trusts a path, a command or an argument list from a form: it sends an id, and the server finds the object again in its own data.

Every value in the server's HTML passes through `esc`, and in the app Preact escapes it (only `Icon` and `Markdown` in `views.js` set HTML), with one exception: the output of `markdown` (`markdown.js`), which shows a design, a plan or a pull request's text, and of `markdownLines` (the same rules, but a single newline is a line break, because a question is plain lines as much as markdown), which shows a request's question, and of `markdownPlain` (line breaks, code, lists and http(s) links only, so the engine's words and commands stay as written; a bare http(s) address is a link), which shows the parts of a problem row's text (`problemParts` in `page.js`; `handoffParts` in `model.js` splits the text at the handoff labels, for drawing only, and the confirm digest of `POST /activated` still covers the engine's text).

That text is written by an agent or on GitHub, and a working button or link of its own in Home's page could tap Release now. So all three let no HTML, no picture and no link but http(s) through, and `markdown.test.js` holds that. A table's column alignment comes out as a class (`al-left`, `al-center`, `al-right`, with rules in `CSS`), never a `style` attribute, because `style-src 'self'` blocks one.

The server draws HTML only for the shell, the confirm page of a form posted with no JSON header (`confirmPage`), the release page, and the chat's markup and pieces (`chatTab`, `pieces` in `chat-page.js`; `page.js` also holds the CSS and `trackParts`, the Track page's data). No script is inline and none comes from elsewhere.

A POST without the JSON header keeps its plain answers, the server's fallback: a 303 to the page, a confirm page, a plain text 4xx for a refusal (`POST /doc`: 303 when saved, else a 409 with the reason; nothing is drawn again).

- `vendor/markdown-it.cjs` is markdown-it's built file, unchanged: replace it whole, never edit it.
- `vendor/htm-preact.mjs` is htm 3.1.1's build of Preact with htm, unchanged, the one vendor file the browser runs: `app.test.js` holds its sha256, and an update is a pull request of its own that a person reviews (threat: a vendor release that turns bad reaches Home unseen).

Before a change to a command line in `herdr-app.js`, check it against `herdr-app commands` and `hc --help`.

## Stop a sandboxed run

`POST /stop` takes a Sandboxed run id from Home's own rows and runs `muster stop <run>` through the loader core. It reads the engine before showing confirmation and before acting. The confirmation covers the run and action, including Retry stop, and preserves the repository and Track page tab. The engine's `can_stop` and `stop` fields drive the control and the status text. Stop requested and the running shutdown share the pending label. A failed shutdown offers Retry stop, and a confirmed shutdown shows Stopped or the already merged outcome. Stop retains the worktree until Archive. This action needs no release code because it cannot move a deploy branch. The same authorized person can already control the run.

## Update and restart

`GET /api/update` gives the state of `update.js`: `boot` (a new one means Home restarted), `off` (why this Home cannot update itself) and `run` (the work that is on, or how it ended). `POST /update` takes `act`: `check` (what `forge update --check` finds), `update` (update, then restart) or `restart`. No value of the form reaches a command line.

The order is: update; let no new POST in and wait for those on their way; restart `muster serve` through the person's login shell (new agents get its environment, and launchd gives Home almost none); try the new Home code; restart Home. Home is last, because launchd ends it and every command it started. The wait keeps that from cutting off an answer or a merge. The try stops a broken `main` from taking Home away from a person with no terminal.

It runs this checkout's `scripts/forge` by its full path, never bare `forge`. It needs no release code: it only moves this machine to merged code, and the same person can start an agent with any text. It is not on the release origin. It works only when launchd started Home (`XPC_SERVICE_NAME` and the parent process).

## What holds a second tap

What holds a second tap. `act` in `server.js` runs one action at a time and refuses the second ("Another action is running"): it holds what makes or changes a checkout, opens an agent or reads everything again (`/start`, `/next`, `/pause`, `/doc`, `/refresh`), and the release origin's `/answer`, which also takes the `guard` key of its request: an answer on Home and one on the release page for one request do not both run. An update (`POST /update`) holds `act` until it ends.

`guard` holds what only tells the engine something about one run or one request (`/answer` on the app origin, `/reply`, `/approve`, `/archive`, `/stop`, `/activated`, `/focus`): by the route and the id its form posts, so a second tap on the same one is refused with that route's own words (`STILL`) and any other tap runs at once, also beside an `act`.

`/retry` and `/chat/send` have a set of their own (`retrying`, `sending`). A new route that opens an agent or touches a checkout goes through `act`; one that only tells the engine something goes through `guard`.

The message of a tap belongs to that tap. A POST with `accept: application/json` runs inside a store of its own (`AsyncLocalStorage`, `tap` in `server.js`), and its toast goes out with its own answer, so two on their way at once never take each other's. Every place that sets or reads a message goes through `tell` and `told`, never the variable `said`: they use the store when there is one, and `said`, the one-time line that the next page shows, for a POST without that header.

## State and actions

The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal) names it again. A new form does the same.

A start that fails leaves the app's form as it is and says why at the question it is about, else beside the button; a POST without JSON goes back to Start with its values in the address (a brief too long for one stays out), and the app draws them.

A confirm page sends back a digest of the request it asked about (`confirmed`); when the request changed since, nothing runs. The loader core's `answer` makes that digest with the adapter's `digest` (sha1, `adapter.js`) and compares it; the app draws the confirm from the JSON, and the server draws a confirm page for a form of the Track page. The digest covers what the person saw; a tap with `confirmed` reads the engine again before it compares.

The engine actions are `answer`, `reply`, `interrupt`, `approve`, `archive`, `activated`, `stop`, `retry`, `pause` and `step` in `actions.js`.

Home reads the engine through `muster status --json`; `musterEntry` in `model.js` refuses another surface API number.

A read that gets no answer (the command ran past 20 s or could not run) changes no run and is recorded: `loadMuster` puts the error `NO_ANSWER` on the stored entry, so the warnings of `/api/home` name it (also with no repository known), an empty view says "Can't tell" with it, an action that reads the engine first is refused with it (`unread`), and the next read asks again; two reads that overlap leave what the same two reads leave one after the other, in the order they started, whichever ends first (`reads`; #867, #869).

## Live updates

`GET /events` is the pages' own stream: it sends `changed` (no content) when the page it was opened for would now draw differently (a digest of Home's JSON for `at=home`; for `at=track` of Home's JSON and the track's, without `toasts`, `refreshing` and the texts that count time, because a page that shows a track has Home's list or its rail beside it, and one stream is for both; Home's own stream with the text that the page draws from `t.last` ("5m") in its place, so an age moves on once a minute, and the track's without it; both with the kept issue list, for the Backlog page, and with the sums of `t.activity` in place of its buckets, which move with the clock; each stream also gets one `changed` when its first digest is taken, since the app read its data before that digest and what changed in between would otherwise be missed), 403 when `sec-fetch-site` is present and not `same-origin`, 404 for a track that is not the server's own row, at most 8 open streams.

It also sends `progress` with `{"tap","text"}`, the step the work of a tap is at now ("Creating worktree…", "Opening the agent…", "Reading the draft…", "Starting the run…", "Merging on GitHub…"), to every open page, and to a page whose stream opens while the tap runs its last step (`running` in `server.js`, until the tap's answer: a tap can come before the stream is open, #894): the app adds a `tap` id (a UUID) to each form it posts and ignores the steps of any other one.

`tapId` in `server.js` drops a `tap` that is no UUID (threat: a form value written into an event stream could start an event of its own), and nothing is looked up by it. The loader core says a step through `say` in the options of a start or `call.say`; a POST without the JSON header, or without a tap id, says none, and a quick engine action has none.

`watch.js` follows the event stream of the multiplexer that is up (`events`: `hc events` when `herdr-app status` works; the relay has none, so with only the relay it follows no agents) and each open track's `docs/` and `HEAD` log; the engine is read each 5 s while a page is open; GitHub data keeps its 60 s cache.

The app follows `GET /events?at=home` and gets `/api/home` again on `changed` and each minute while it has no stream or its last load failed; on that timer it also opens a stream again that one bad answer closed for good.

A page with an open track follows `GET /events?at=track` in its place (`streamOf` in `logic.js`; one stream, whose digest has Home's data too; while a track loads the page keeps the stream it has, and a track that j or k reach is read when the steps have rested for 150 ms, `REST`) and gets `/api/home` and `/api/track` again on `changed`.

While a field has text or focus, or an agent menu is open, that part of the page swaps nothing and shows the `New data` pill (an open Reply box alone holds nothing back). The list and the open track are two parts and wait each alone (`isBusy(part)`, `pending` and `pendingTrack` in `main.js`): of a track only its questions and buttons wait (`rail` in its data), its tab and its header still change, and a chat box or an open editor never holds new data back.

## Links

Links: `--link <name>=<address>` on `server.js` and `scripts/install-home.sh` (`linksOf`, which the install script runs on each `--link` before it writes the plist; it refuses an address with a user name or password); the server reads nothing from the other Home, and `scripts/install.py` hands the held links back on a rerun (`home_links`).

## Saving a document

Web Home's adapter recognizes stale content only by error code `STALE` (`isStale`); other write and read errors keep their own messages. The loader uses this optional classifier without changing callers whose adapter has none. Web Home resolves the document's canonical path before queuing a save. All adapters in the process use that queue. An existing symlink resolves to its target, and a new file resolves through its parent. An atomic exchange preserves the inode displaced at the canonical path. The first comparison can refuse a stale edit. If a writer changes that target after the comparison, Home keeps the displaced entry and reports a detected change after saving. The exchange cannot guarantee path identity across the race. A symlink or another file type that appears at the canonical path during the race is kept as the displaced entry. Creating a new file uses an atomic link that refuses an occupied path. Home checks the published text after either operation and warns if it differs from the submission or the check fails. This check can only report changes it observes.

Standalone Home previously needed only Node. Saving documents now also requires `python3` on its PATH. The adapter creates a private `.forge-save-*` directory beside the target and sends the edit and expected text to `save-document.py` over JSON stdin. The helper replies with JSON naming the I/O error or the completed save and its recovery information. macOS and Linux use their native exchange operations. A system or filesystem without atomic exchange refuses an overwrite. If publication returns an error or the helper's outcome is unknown, Home says the document may have been saved and names the recovery location. The directory stays in place because it may already hold the displaced file.

Every exchange keeps the previous file at `.forge-save-*/previous.md`, even when its text matches what the editor started from. The save message gives the path. An agent with the old file still open can keep writing to that inode. Recovery directories can appear as untracked files and take disk space until removed manually. Remove them when the retained versions are no longer needed and the writers holding them have finished. A successful creation has no displaced file.

## Always on

Always on: `scripts/install-home.sh [--allow <tailscale login>] [--port <n>] [--name <tailnet name>] [--link <name>=<address>]...` writes the launchd agent `com.forge.home` (macOS) and prints two `tailscale serve` commands for other devices (the second is for the release page); `--remove` takes it out. Before using an already running Web Home after changing its checkout, restart the server so it loads the new code and assets: `forge restart home` (`launchctl kickstart -k gui/$(id -u)/com.forge.home`) for the launchd install. Test: `bash scripts/install-home.test.sh`.

Home and Track warn when the code changed after the server started (`code-check.js`; it leaves out tests, `AGENTS.md` and the `*.md` files of `home/docs/`). On the server machine, restart a launchd install with `forge restart home` (`launchctl kickstart -k gui/$(id -u)/com.forge.home`); for a manually started server, stop it and rerun its original command.

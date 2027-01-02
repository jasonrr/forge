# Web Home: the Track page and its chat

Paths are from the repository root. The root `AGENTS.md` applies too.

## The page

The Track page (`GET /track?repo=&path=&tab=` is the shell; the app draws it from `GET /api/track`) shows one track: a row whose item has a worktree links to it (not the row of a release with more than one change, until it is answered).

A worktree track offers Design, Plan, PR and Terminal, plus Chat when available; wide tracks also show Overview. `tabs` in the JSON gives each destination its name, count and `empty`; `tabEmpty` gives empty views their message and next action. A Sandboxed run without a local worktree opens only Chat. A missing tab resolves to Chat when available, otherwise Overview; explicit and legacy addresses keep their fallback. The resolved tab is kept in the address for refresh and navigation.

The server compares `path` with its own rows and never opens it. Each form sends `track` and `tab`, so its return leads to that track.

`Track` in `views.js` draws both frames: a page alone in place of the list and a peek beside it. The header keeps repository, branch, title, status, progress and the six phase chevrons. At 860 px of track width, Overview has an independently scrolling 330 px column; links open the document or terminal in the main area with a return to Chat. Narrow tracks use a floating labeled navigation bar and one scrollable sheet; document and terminal sheets can expand. The previously opened chat stays mounted underneath, inert while a sheet is open. A narrow track without Chat leads with its card and actions. Legacy Overview links return to Chat when it is available, or that card otherwise. The Working header shows a two-hour activity graph when data is available, with five-minute details on tap; other statuses keep their labels.

`Card` uses the list's `Ask` and `Acts`. A pending question appears after Chat, or first on the card when no Chat exists. The single Needs you shortcut in the header returns to and reveals that question from a sheet. Reply questions use the answer field in the chat composer, keeping the ordinary reply form and the chat draft separate. The header compacts away from the reading edge and restores there. An open editor is never covered by the card. Stop and Open agent retain their session and ownership checks.

Inside `.track` the older colour names (`--bg`, `--fg`, …) are set to the list's colours once, so the chat, the editor and the markdown need no colours of their own there.

What stands in place of the track while it loads, when its load failed, when it is gone and for a row with no track is `trackScreen` in `logic.js`: never blank, never another track's data; a track that is gone shows the texts that were typed on it (`typed.of`).

While the person sees less than 640 px of height (`low`, from `visualViewport`: a phone held sideways, or its keyboard is up), the narrow header makes room for Chat and the field keeps its full width as it grows.

The closed status stays on one centered line with a 44 px disclosure target; its expanded detail uses the available row width.

The page ends above a phone's keyboard (`--kb`). The track fills the window; the glass composer and persistent navigation float over the log. The centered metadata sits beneath the input, and the log leaves enough room to reach its last content above the controls. `layout-check.mjs` checks the scroll owners and controls.

Design: `docs/decisions/2026-12-28-compact-track.md`.

## Overview and Terminal

Overview and the mobile bar mark Design, Plan and PR as empty or available, and show activity for a working design, planning or review phase and running PR checks. These signals work even before Chat opens. Once Chat catches up, an identifiable live edit can also mark its target. Finishing that edit clears the edit signal while any ongoing phase or checks stay visible. Replay and generic work do not mark a specific item.

Overview reads plan tasks separately from the selected document. Old `tab=issues` addresses open Overview. Linked issues use the GitHub cache and skip numbers that resolve to pull requests; a background read does not delay Chat. Recent work and its git log read are removed.

Terminal follows Chat in both Peek and the full page. Opening Terminal starts a shell at the worktree root with your permissions, even for a run In Forge or a track without an agent. It edits the same files as the run. Chat and Open agent still reach the agent. An unavailable worktree cannot open a shell.

Pop out opens the same shell in a new tab, including for first sign-in. Page updates keep the frame connected. Leaving Terminal keeps commands running. Come back to reconnect, or type `exit` to end the shell and open a new one on the next visit.

Home uses the selected terminal when configured for browser access, then tries the configured Herdr desktop app, tmux or Herdr TUI in that order. In the TUI, pick the workspace named above the terminal. If you run ttyd yourself, use the same machine and default tmux server as Home. Unset both `TMUX` and `TMUX_TMPDIR` before starting ttyd. Home cannot inspect the socket behind a configured web address.

Follow [the browser terminal setup](../../docs/install.md#a-terminal-in-the-browser-optional) and reload Home to give the page permission to frame the new origin.

## The Design tab

The Design tab draws the design's mockups (`trackDetail(t, "design")` reads them beside the design's text) first, under the Edit button, then the text; while the editor is open it draws no mockups. When the list of a worktree's mockups cannot be read (the command fails or times out), the Design tab says "The mockups could not be listed." where they would stand, and it is not the empty state. An HTML mockup is a frame with `sandbox=""` of `GET /mockup` ([Server and safety](server-and-safety.md)), and the frame's address changes with the file's text, so a changed file loads again. A `.md` mockup is drawn by `markdown`. The tab is not empty when there are mockups and no design.

## Pause and the next step

`POST /pause` and `POST /next` run in the loader core (`pause` and `step` in `actions.js`): it reads the engine first and runs nothing when that read fails (`unread`), refuses a Pause where the engine's run owns the worktree (`pausable` in `model.js`), and runs nothing when git says the worktree is on another branch than the `branch` the page showed (`moved`). The server gives the row and draws the result.

A tap is remembered by the track's worktree (`tapKey`): for a minute it stops Pause and the step, and after that it stops its own button while the agent it opened works.

## Editing a design or a plan

The Track page hides Edit when an engine run owns the worktree. `saveDoc` reads the engine and checks ownership and the branch before each target write and before starting a conflict agent; these checks are bounded and do not lock out a later run acquisition.

`POST /doc` saves a design or a plan through the loader core's `saveDoc`: the form sends `track`, `tab`, the text, `base` (the text as read), the opened branch and filename as identity; the server finds the file from its own row and checks the identity. Each normalized text and base is limited to 1 MiB UTF-8; `/doc` has a 20 MiB transport cap and other POSTs have 64 KiB.

A refusal or completed save needing attention keeps the editor and its original text, base and filename: the app's JSON answer carries only its own message (`said` is left alone, as the other posts do), and transport and network failures keep the current editor, and newer typing during a save stays unsaved, using the confirmed submitted text as its next merge base (`afterSave`).

A form posted without JSON gets a 303 or a plain 409 text, also when the track is gone. The text says whether the file was written: a save that needs attention (`done.bad`) is a 409 too.

## The Chat tab

The Chat tab: `chat-page.js` draws each relay event as a piece (`pieces`, `chatState`, `chatTab`), every event value through `esc` and the agent’s message text through `chatMarkdown` and supplied reasoning through picture-free `markdown` (`markdown.js`); `app/chat.js` is the Chat tab: `mountChat` runs the markup `chatTab` drew inside `Chat`, the one component outside `main.js` with hooks, and the stream's pieces are set into it as HTML (so `app/chat.js` is a third place that sets HTML, beside `Icon` and `Markdown`; the pieces are not components).

`GET /chat/events` is a `text/event-stream` of pieces: 404 for a path that is not the server's own row or a track with no chat, 403 when `sec-fetch-site` is present and not `same-origin`, at most 4 open streams for one chat. Besides `piece` and `gone` it sends `ready` (see The stream and mounting).

On the Chat tab Open agent stands right of Send in the chat's own box, only inside Herdr and only for a terminal agent: the button is in the server's markup and names the form `openagent`, which `Track` draws; `Chat` shows it, hides it and turns it off.

The chat log scrolls inside the tab, adjacent tools and thoughts share a `g-N` piece, and the send key is the person's pick in `localStorage["forge.send"]`.

An omp permission is answered in the Chat tab only.

A request is answered on the card of the open track (`rail.ask` in its data). On Chat the card occupies a slot after live activity inside the log, outside the cached transcript. A reader at the tail follows a new question to its beginning when it is taller than the log; a reader in history keeps their place. The card forms use the app’s ordinary submit and typed-value handling.

`vendor/assistant-ui.LICENSE` is the licence of the chat's design.

The Chat metadata line shows the agent, its latest reported model, `terminal` for a terminal chat, and context usage when known. Claude family and version IDs are formatted for reading.

## A terminal chat

A Full access run with a `chat` key and no relay has the Chat tab too (`termOf` and `chatOf` in `server.js`): a live relay wins over a terminal chat in the same worktree, but an ended relay (state `gone`) does not hide it. Its stream is `muster chat watch <card> --session=<the chat id>`, and its stream place carries `term`, `interrupt` and `reply`. `POST /chat/send` runs the loader core's `reply` and `POST /chat/stop` its `interrupt`; the other chat posts answer 400.

The chat id of a terminal chat is the agent's session id. Its state is the engine's `chat.state` (working, blocked, idle) and its Send follows `chat.reply`: both are of the chat's own session, and Home never works them out from the run's state or the run's `reply`.

Every kind stops by its inbox or, for Codex, its own app-server; nothing is pressed in a terminal.

## Assistant

The Assistant view opens one general conversation across connected projects. Each Sandboxed run has its own conversation under Chat. A row without a local worktree links directly to Chat with a `run:<card>` address. The server matches that address to its own Sandboxed rows. Worktree actions still resolve only their original track addresses.

`muster assistant info` supplies availability, the model, and review status. Opening either chat page reads that information. Send and Retry review resume the existing session with `muster assistant open`. Open chat tabs reconnect with the same id after idle exit. The browser can show its saved transcript immediately. A browser profile with an empty cache gets the prior transcript when the session resumes on the next message or review.

The run chat shows Waiting for review, Review in progress, or the failure and Retry review. View review decision leads to the existing decision on the Track page. Ask the assistant to contact a worker in either chat. General chat can look up a run, while run chat stays with its worker. The permission card shows the repository, run and exact message. Send delivers it once through the worker inbox. Cancel closes the card. Test evidence and skipped checks appear in the assistant’s messages. Configure the assistant in Agents & models in Settings.

With GitHub enabled, ask Assistant to search issues and pull requests, file an issue, change its title, description, labels or assignees, comment, close a duplicate or reopen it. A proposed new issue includes matches from the chosen repository and any gaps in the search. Open a matching run from its Home link. Draft update and Draft start put a request before any words already in the composer for you to review and send. Run chat stays within the run’s repository and reads only its own run record.

Review GitHub changes shows one repository per batch, up to 20 changes. Uncheck any rows you want to leave out. Each change that can upload images has a separate choice of pictures already sent in this chat. Logs and PDFs stay out of GitHub unless their text is included in the preview. An approval label can start work. Apply runs the checked changes once and shows a result for each. If an issue changed, review it again. GitHub does not offer conditional issue writes, so a change between the final read and the write can still be overwritten. If GitHub did not confirm a write, check the issue before trying again.

[Assistant design](../../docs/decisions/2026-12-25-forge-assistant.md) · [Assistant actions](../../docs/decisions/2026-12-30-assistant-actions.md)

## The relay's posts and the chat id

For a relay, `POST /chat/send|stop|force|unqueue|answer|restart|end` run `muster relay <verb>`; they do not go through `act`, and `/chat/end` asks first. In Forge Assistant, `POST /chat/decline` (Not now on a proposed start) runs `muster relay offer`, and the `offer` field of `/chat/send` (Start on it) is described in [Start](start.md).

The server resolves the relay id from its own rows or from the general Assistant page. Each chat form and `GET /chat/events` carry `chat` to confirm they still refer to that conversation. A mismatch is refused (a newer relay in the same worktree is another chat, #603). Assistant relays are independent of worktrees. Worktree relays carry `--track` as a precondition.

A stream whose chat loses ownership or is replaced ends with `gone` and `{"changed":true}`, and the chat reads the track and connects again (the app mounts another chat when the id changed).

Stream identity includes the chat id and whether it is a terminal; ownership is checked before each piece and after a one-second refresh while idle.

## Send and Stop

Queued relay messages offer Force send when the chat is caught up and the agent is working, even beside a question the agent does not wait on. A blocking question or approval prevents Force send. Force send interrupts the current turn and sends that message next. When the relay starts the message’s turn, it closes untouched nonblocking questions that were open at Send. Removing a queued message leaves the card usable. Partial answers and newer questions stay open (#976).

Send and Stop have separate forms and share one slot in the reply field. Working with no draft shows Stop. With words or pictures it moves to Chat options beside the send key preference and the relay’s End session. Either post holds both actions until it settles. Enter in the field can only send.

The plus opens Choose images, with paste and drop available too.

One `POST /chat/send` runs for a chat at a time (`sending` in `server.js`; `app/chat.js` also holds a form whose post is on its way): a second one is refused and sends nothing.

A sent message shows at once as the last child of `#chat` (of the copy while that shows), marked "Sending…" (the post takes about 2 s, because the server reads the engine first), and `settle` in `logic.js` decides what becomes of it: the stream's copy of it (matched by its words, `norm`, and by its pictures: the `pics` of the piece equal the ids of the pending message's pictures, so a message of only pictures is not taken for another one; a copy in a replay is only remembered, `seen`, and the bubble goes when the post answers) replaces it, a refusal marks it failed with the reason and puts the text back in the box (`giveBack`), a 4xx answer says nothing ran and no answer says (title and text) it "may have been sent", and an answer that was lost leaves the box without the sent text once the stream shows the message (newer typing stays) and closes that toast. A lost one is not matched in a replay: if the stream did not reconnect it is replaced by its new copy, else the failed bubble stays.

Typed chat text is kept for its track or Assistant conversation (`forge.chat` in `sessionStorage`, `drafts`), so it outlives the chat and a reload of the page.

The text of a message whose POST has no answer yet is kept too (`forge.flying` in `sessionStorage`): after a reload in between it is in the box again.

## The stream and mounting

A piece's id counts from the start of its own stream connection, so `app/chat.js` empties `#chat` and `#queued` when a connection opens and draws from nothing: never keep a piece across connections, and never match one with the saved copy.

The browser saves the markup of the chat (`savedChats` in `app/taps.js`, the Cache API `forge.chats`: one entry for each repository, track and chat id, the 20 saved last), so a chat shows at once. The copy stands before `#chat`, `inert` and with no ids, so no old Allow, link or form in it acts and no piece is found in it; `#chat` draws out of sight and the line "Catching up…" shows.

The stream sends `ready` once for a connection, when the replay is over: a relay's after its first event newer than the connection, or after 1 s with no line (5 s while the replay is behind the relay's last event); a terminal chat's after its watch's first state, or after 1 s with no line; also before the `gone` of an agent that ended (a `gone` for a chat that changed has none). It sends none while the stream lacks the chat: a watch that says only that its session is gone gives none; a restarted relay gives none while its state is "starting" (its history comes as new events then), and a restart that fails gives none at all. The saved copy then stays.

At `ready` the fresh chat takes the copy's place: a reader at the end of the log stays at the end, one above it keeps the place and gets the jump button. A reconnect uses the chat on screen as the copy. A message sent while the copy shows is not matched by a copy in the replay (`replay` in `settle`), a sent one loses its bubble only to its own words and pictures, and at `ready` the mark goes. When the agent has ended (`gone`, not changed) and no `ready` came, the copy stays with its forms taken out, and is usable (not `inert`) until a new connection opens.

The page keeps the reading position of the 20 chats left last in history (`places` in `app/chat.js`; a reload forgets it), so another tab or a new mount of the chat returns there. A reader at the tail has none and returns to the tail. The position comes back with the saved copy, or at `ready` when there is no copy or it is too short. A send, a jump to the latest or a scroll before `ready` cancels that. Pieces that arrive between two paints scroll the log once, and following stops when the reader is more than 1 px above the end.

The chat is saved at `ready`, then at most each 3 s while it changes, and when it unmounts with a change not yet saved. Where the browser refuses the Cache API, has none or is full, nothing is saved and a chat loads from its stream alone.

Restart keeps the relay's id, so the chat opens its stream again after the app read the track.

The chat opens its stream again by itself: after `gone` with `changed` it reads the track (`onChanged`) and connects again, at once the first time and no sooner than 5 s after the last time; a stream the browser closed for good (a 404 while Home restarts) is tried again after 5 s; one timer at most, cleared on unmount; Restart, a person's tap, is at once.

The chat mounts only when its tab is shown for the first time for this track and chat id (`chatOpen` in `main.js`, `opened` in `Track`) and then stays mounted, hidden, until the person leaves the track: each mounted chat holds a stream open, and a browser gives one address 6.

## Pictures

**Attachments.** Chat and free Reply forms share the same entry behavior in `mountComposer` including expanded rows, peek, detail and question answers. Enter or Command/Ctrl Enter sends according to the shared preference. Shift Enter adds a line. On a touch screen use Send. Select, paste or drop up to four files per message. A reply keeps its card and expected question, and Chat keeps its session.

Alongside pictures, Chat accepts UTF-8 text including logs and code, and PDFs with selectable text. Install Poppler’s `pdftotext` on the Home machine for PDF support. Scans without selectable text need a screenshot. The server extracts text at upload, stores only the extracted text for a PDF and sends named blocks in the message. Keep text and extracted contents together under 64 KiB. File names and IDs of sent Assistant files are available to clients of this chat for later sharing, subject to the upload folder’s retention and the same chat. A failed upload must be removed before sending.

**Pictures.** A message can carry up to 4 pictures. The picture control (`.attach`, at least 32 px, and 44 px on a phone) is drawn hidden where Send is off, because a terminal chat's Send can come on later.

A picture is uploaded at once, when it is picked, pasted or dropped: `POST /chat/upload?repo&track&chat` takes the raw bytes and answers `{ ok, id, name, kind }` for named files or `{ ok: false, said }` (`save` in `pictures.js` finds the kind by the file's first bytes, never by its name or the browser's type; a body over `MAX_PICTURE` is a 413 as it arrives).

The send posts ids (`image`), never paths: `attachment` checks the chat or reply card and turns each id into a file of that folder (a regular file, no symlink) and the path goes to the engine (`muster relay send --image`, `muster reply --image`).

The limit is `MAX_PICTURE` = 7 MiB in `home/pictures.js` (as base64 9.8 MB, under the 10 MB a model takes for one picture, #798); `app/logic.js` holds a copy that a test keeps equal, because a browser cannot import `pictures.js`.

One rule, `sendable` in `logic.js`, says whether a message can be sent, for the button, Enter and the form's submit alike.

A paste of a picture with words keeps the words in the box (only the file names Finder adds are left out).

Thumbs are not kept when the chat unmounts (typed text is).

`GET /chat/image?repo&path&chat&f=<file>` draws a picture of the log. Its checks, in this order, each answering the same 404 "Not here.": `sec-fetch-site` is absent or `same-origin` (an address typed by hand has `none`, so only a request from Home's own page gets a picture); the track is the server's own row and `chat` is its chat's id; `f` is given; the file (a relative one from the worktree) is, after `realpath`, under the worktree, Home's folder or the relay's own `pictures-<chat id>` folder named in its record; it is a regular file of at most 10 MiB (`MAX_SERVED`, the engine's cap) opened with no symlink; its first bytes are a picture. It runs no command.

`chatMarkdown` is `markdown()` plus a picture for each file the agent names (`![alt](file)` or a bare path) and is used only for the chat: `markdown()` keeps every picture out, because a design, a plan or a pull request's text is written by anyone and a picture is a request to Home.

It also makes a link of a **mockup path**: `docs/decisions/<name>-mockup/<file>.html` or `.md`, plain (after `./` or the track's own folder too), in a code span that holds nothing else, or as the target of a Markdown link (there the relative path only; a `#` fragment is dropped). The link opens the Design tab of the open track, in the same frame, and scrolls to that mockup once (`#m-<folder>/<file>`, also on a full load of that address). The link comes from the path's shape, not from the row's list, which can be 60 s old when the agent names a file it has just written: so a path to a mockup that is not new on this branch (an older design's) opens the tab and scrolls nowhere. It also scrolls nowhere when the read that the click or the load started draws the tab without that mockup: a later read does not move the reader.

A picture of the log that fails is asked for once more after 1.5 s: the first picture of a chat can be 404 until Home has read the relay's record; when that fails too (a file name in a sentence that is no file), the picture is replaced by its alt text.

A tool's pictures come in the event field `pictures` and sit in its group; a tool's picture the engine did not keep comes as `dropped: true` on the event (`slim` cuts the content) and draws "Picture (not kept)".

A terminal chat's person message names its pictures in the text, as a run of `Picture: <path>` entries at its end (`unnamed` in `chat-page.js`, for `said` and for chunks alike; one in the middle is the person's own words).

## Chat activity

Chat activity. Each connection starts with empty history and a hidden `#live` after `#chat`. While working, the tail shows the most recent unfinished call of this turn or Working. A turn boundary retires unfinished calls without assuming success. Late results update their original group. Each group snapshot carries numeric row keys in order of first appearance. The browser keeps the disclosures and their focus as the group grows. Home reads the engine’s optional operation and detail, keeps original titles in the disclosures, counts repeated calls and combines only consecutive polls with the same explicit job and helper. Relative links in agent messages resolve against the track branch and its repository’s HTTP(S) URL. Picture paths still use the local chat image route.

## The agent link: Open agent

In Needs you, expand a Sandboxed question to see Open agent beside the answer form. Inside Herdr it focuses the worker when its terminal is available. In a browser it opens the run’s Chat tab, including when the worktree is missing. The tab shows the reason if the assistant is unavailable. Visiting it only reads the conversation.

`look` reads `forge.track` and `forge.track-owner` from `hc get <address> --json`. It uses the label when the proof names the same path and matches the foreground PID and process start time. The relay registry's `track` is the checkout the relay explicitly owns. `cwd` is its adapter launch folder. `relayOf` joins the relay to its track, and Every relay Chat action passes that track back to the engine as a precondition.

Open agent goes to the `focus` of the file that lists the agent ([Start](start.md)). For a Rex agent it brings the block to the front (`multiplexers/rex.py focus`). For Orca it runs `orca terminal switch`, which asks an Orca window to show the terminal. For tmux it runs `switch-client` on the client that was used last (`multiplexers/tmux.py focus`), and for the Herdr TUI `herdr agent focus`: both change what an attached terminal shows and do not bring that terminal's window forward. With no terminal attached, tmux refuses and the Herdr TUI answers ok with nothing to see. `focus` in `herdr-app.js` puts the label `forge.open=<milliseconds>` on the terminal with `hc label` and then runs `agent.focus`; one of the two is enough. Nothing clears the label because more than one window can read it.

In each Herdr window, `herdr/mods/forge-open/` docks an empty 1 px strip and acts on a new label value (`look` in `main.js` and `openMarks` in `marks.js`), so Open agent works on another machine with no Forge tab shown. The mod starts no timer under `herdr-app check`; `open-mark.test.js` holds its listener behavior.

This holds inside Herdr: `scripts/web-home.sh` marks the address with `in=herdr`, `main.js` keeps the mark in `sessionStorage["forge.herdr"]`, and elsewhere `actsHere` in `logic.js` makes the button a link to the Chat tab, or disabled with its reason when the track has no live chat. The button of a Rex, tmux, Orca or Herdr TUI agent (`raise`) with no live chat stays as it is there, because it acts in that program on the Mac.

Designs: `docs/decisions/2026-12-16-web-home-agent-link.md` and `docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md`.

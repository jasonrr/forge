# Web Home: Start, and how an agent opens

Paths are from the repository root. The root `AGENTS.md` applies too.

## The adapter and the places an agent opens

`adapter.js` is web Home's adapter for the loader core (`load.js`): commands through `node:child_process`, a cache in memory, one machine (every `on` is null).

A multiplexer has one file in `home/`, with `name`, `place`, `off` (why its agents cannot be opened while it does not answer) and five functions (`look`, `kinds`, `open`, `focus`, `events`). A terminal file also has `says`, the text of the Terminal place, and `where`, what a started agent runs in ("a Herdr pane"; the started text says it). Optional: `polled` (its events do not tell every change, so it is also read each 5 s while a page is open) and `eventsStartWithList` (the first line of its stream is the full list, not a change). The server loads six: `herdr-app.js` (every command line of the Herdr desktop app), `relay.js` (the relay), `rex.js` (Rex), `tmux.js` (tmux), `orca.js` (every `orca` command line) and `herdr.js` (the Herdr TUI). `home/terminal.js` holds what the terminal files share: the kinds each program is proven to start (`PROVEN`), the start line, each agent's track (`muster track --resolve`) and the file of a program that has a helper. `rex.js` and `tmux.js` hold no rule of their program: they read and drive it through `multiplexers/rex.py` and `tmux.py`; `rex.js` also runs `rex events` for its event stream. The server lists the agents of all six, takes their repositories and follows their event streams. The adapter keeps each file's last good list: a file gives `agents: null` for a list it could not read, which is not "no agents".

In Rex, tmux, Orca and the Herdr TUI a kind is started only when its `plain` row passes in `engine/tests/contract/launch/gate.json` (`PROVEN`; `terminal.test.js` holds both equal). One that is installed and not proven in that program is listed in the dialog, off, with the reason "… is not proven there"; when every installed kind is like that, the place is off (`NONE_PROVEN`).

tmux has no status for an agent, and herdr can answer `unknown`. Such an agent reads "open", its row's step is Open agent, and no second agent starts in its worktree.

Every agent row carries `mux`, the name of its file, and an action goes to that file only. Open agent is off by the row's own program. Outside Herdr, the Open agent of a Rex, tmux, Orca or Herdr TUI row leads to the chat when the track has one, else it shows the agent in its program ([Track page](track-page.md)).

The adapter names the two places an agent opens: `terminal` and `forge` (the relay, "In Forge" to a person). The `terminal` place is the file that muster's `multiplexer` setting names:

| muster's `multiplexer` | Terminal is |
| --- | --- |
| `rex`, `tmux`, `orca` | that program |
| `herdr` (also a settings file with no `multiplexer` line, which reads as `herdr`) | the Herdr TUI: muster opens its own runs there too |
| `herdr-core`, `relay`, any other value | the Herdr app |
| no settings file (`muster settings` says `exists: false`) | the Herdr app: nobody chose the default |

The server reads the setting when it starts and after a settings write, and a read that fails changes nothing. `up(how)`, `kindsOf(how)` and `openAgent({ how })` ask one place; without `how` the default one answers. `--multiplexer herdr-app|relay` on `server.js` (and on `scripts/install-home.sh`) names the default place: `/next`, Pause, a conflict agent and a start that names no place open there.

A kind whose hooks-fire fails in `engine/tests/contract/relay/gate.json` is not in the relay's kinds.

`openAgent` also takes `mode` (the picked one, else the dev-loop file's), and a Claude at `auto` or `yolo` starts with `FORGE_NEVER_ASK=1`, so it is never asked about a permission (`docs/decisions/2026-12-23-never-ask-at-auto-or-yolo.md`).

A Codex opens through `multiplexers/codex-start.sh` (its own Codex app-server, so Send reaches it with no typed input).

A Codex, claude, pi or omp agent takes its task as its last argument, after `--`, not `--task` (`open` in `herdr-app.js`; design, What still types).

## The Start dialog

- The Start dialog is drawn from `state.pick` in `main.js`: a control with `data-pick` makes one choice (`startChoose`), and the POST sends `startBody`, never the fields of the form. The server's data never moves a choice that was made: one that is off now stays, shown with its reason, and the button says what to pick.
- What was typed in Start is kept at each change (`startDrafts` in `logic.js`, one text for each repository and one for each issue and draft; a text never shows in another repository's dialog), so it is there when the dialog opens again, also after a refusal that came when the person had left. A start that ran ends it.
- When Start closes, the focus goes back to the link that opened it, else to the page's heading (`focusBack` in `main.js`).
- When the button says "Pick another agent", the reason stands beside it and not under the selects, because on a phone those are under the fold.
- No place is ever chosen instead of one that is off: when the wanted one (the person's last, else `place` of `GET /api/start`, the repository's build-with or the server's default) is off, none is picked.
- A picked issue always has its plate, also while the list is not read, and one that closed stays picked, marked, until the person taps it: what is sent is what is shown.
- A picked repository that is gone (404) is forgotten at once, and the dialog asks for another. In the dialog another repository takes the text along, unless it has its own. The repository that is picked in the dialog changes no address.
- Its middle scrolls and its foot stays; on a phone it is the whole screen above the keyboard (`covered` in `logic.js`, `--kb`).
- The place, mode, agent kind and model that the person picked last in each repository (never a default that they did not touch) are in `localStorage` (`forge.start`), and `startFill` picks them only when they can still be made.
- A refusal names the question it is about (`field` in the JSON of `POST /start`), and the dialog says it there.
- Its pictures (`pics`) are part of the pick: they come by its button, a paste or a drop (`addPictures` in `main.js`; none for a draft's start, which the server would drop), an upload's end goes to every kept pick that has the picture, by its key (`drafts.uploaded`) and to the pick on screen, never to the pick from before the `await`, and Start waits for it.
- An open Start is not read again by itself.

## The agent and model picker

Agent and model picker: `PickMenu` in `views.js` (from `pickRows` in `page.js`) is the ▾ in each `/next` form and the Pause form: a row per installed agent kind and a button per model it offers (`modelsOf` in `model.js`, from the dev-loop file's `<kind>-models:` lines; the server keeps that text for 60 s, `loopText`).

A button is `name="pick" value="<kind>:<name>:<model>"` (`<kind>:` for Default, that kind's own model, also on a step that names one) and starts the step at once; `/next` and `/pause` take only a kind in `kindsNow()` and a name that kind offers, a form with no `pick` is the loader core's own pick, and any other value is refused.

Start has no popup: its agent kind and its model are two native selects, because a popup at the foot of the dialog is cut off by `.dlg`'s `overflow:hidden`. A kind that is off is a disabled option, and its reason is a line under the selects, because an option can show none.

The rule of the picker: a tap starts the model its label showed, or nothing, and says why. So a model's button or radio sends `<name>:<model>` (`pickValue`), and `pickedModel` refuses a name that now starts another model; the start then maps the name with the same text the check read (`loop` to `openAgent`), never a second read.

A row's menu and its tap use the dev-loop text of the row's own repository (`loopTexts`, `rootOf`). A repository with no row needs it only for its icon: `keptText` gives the text that is kept and starts the read beside the draw, so such a read never holds up a draw. A failed read keeps the last good text and is tried again after 5 s; with no good text the page says the file could not be read, and a tap on a mapped model is refused with that reason.

A kind whose command cannot take a model (`takesModel`, the one rule `withModel` also uses) offers none, and `noModels` gives the reason the page shows.

## `POST /start` and `GET /api/start`

A Sandboxed start from an issue or a brief keeps the model and says that it is the first agent's only.

`POST /start` takes `how`, the place the agent opens in: `terminal` or `forge` (none: the server's default). Sandboxed names no place.

With no draft, an agent opens to start the run, and only in a place that is up and can start the picked agent kind (the server's default place first, `sandOf` in `server.js`; #859): in `GET /api/start` a kind that no such place can start is sent in the Sandboxed place with `off`, its reason, and is never the picked one, and `POST /start` refuses it with the same reason.

The kinds of Sandboxed are those that are installed for some place, not only for the server's default one (#862). A Sandboxed start from a draft opens no agent, so no place's kinds hold it, and a kind that is only not proven in a terminal counts as installed for it.

`GET /api/start` gives every place (`places`: Terminal, In Forge, Sandboxed) with its words, `off` (the reason it can start nothing now, or null) and `kinds`: every agent kind that is installed for some place, where one that this place cannot start has `off`, its reason (`notHere`, `noPlace` in `model.js`; #861).

A place or a kind that is off is sent with its reason, never left out, and the POST refuses it with the same reason.

A refusal of `POST /start` names in `field` what it is about (`repo`, `what`, `place`, `kind`, `model`), when it is about one of them.

`POST /start` refuses an agent kind that the place cannot start or that is no longer installed.

Under the relay, a model the agent refuses ends the relay (its task never runs), and `muster relay start` starts `muster serve` again by itself when that still runs older code.


## Start work in Assistant chat

In either Assistant chat, ask in your own words for work on a connected repository. A run chat stays in its repository. For example, “Start work on Forge issue #123.” The proposal names the repository, run type and brief. The first line of a brief becomes its title. An exact `#123` picks an open issue and `draft <slug>` picks an existing design or plan. The run type comes from your request, then the repo's `build-with` setting, then Full access. Home says when it cannot read the setting.

Only the Start button approves a proposal. Typing a command or “yes” sends a message. Select any files to share from earlier messages in this conversation. You can review the extracted text before starting. Draft starts use the existing design or plan and cannot take files. Not now declines the proposal.

Home takes the offer once from the relay with `muster relay offer … --how taken` and checks the stored proposal against the preview before calling the usual Start work action. The relay checks access again. A refused start reopens the proposal. A successful start links to the track or Home, including after a reload.

For Full access, the repository’s `start-harness` and `start-place` lines provide defaults before the machine defaults. A remembered browser choice for either field takes precedence independently; a missing or unavailable wanted agent or place requires another selection. Sandboxed keeps its own selection rules. A model choice is tied to its agent without pinning the agent itself.

The request uses the same defaults and Start action as the form. For a Sandboxed brief or issue, the receipt says that the intake agent opened. A Sandboxed draft starts the run directly. A Full access draft opens an agent to continue it. If Home could not confirm the start, check Home before sending the request again.

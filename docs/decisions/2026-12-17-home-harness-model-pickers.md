# Web Home: pick the agent kind and the model name

> Superseded in part (2026-12-23): Remove worktree starts no agent and has no ▾ menu: Home runs git itself (#915). The menus of the other steps stay.

## Problem

Web Home starts agents from three places: the Start page, each step button of a row (`POST /next`) and Pause. Two things are wrong.

1. **The agent menu on Start shows one agent kind.** The page holds every installed kind (on the reporter's machine: Claude Code, Pi, omp), but the menu opens downward at the foot of the Start dialog and the dialog's edge cuts it off after the first line. Reproduced 2026-12-17 at 1280×800 on `/start?repo=…`: the labels Pi and omp are in the page and are not the top element at their own position. At 390×844 all three show.
2. **Nobody can pick a model.** Home passes a model only for Remove worktree (`haiku`). Every other agent starts with its own default. And a Home that runs with `--multiplexer relay` drops even that: `open` in `home/relay.js` passes no model, and `muster relay start` takes none.

Records followed: `2026-12-02-agent-models.md` (model names and the `<kind>-models:` lines), `2026-11-28-agent-picker.md` and `2026-12-15-web-home-native-gaps.md` (the agent menu), `2026-12-13-remove-worktree-haiku.md`, `2026-12-14-acp-relay.md` (it cut "model and mode pickers"; this design takes back the model part, at start only).

## Chosen approach

**The models of an agent kind.** One function gives the model names a kind offers, from the dev-loop file on main: Claude Code offers haiku, sonnet, opus and fable; codex, pi and omp offer the names on their `<kind>-models:` line, and each is drawn as the model it maps to without its provider (omp's `opus=openai-codex/gpt-6.2-sol` reads "gpt-6.2-sol"). A kind with no such line offers none: it shows Default only, with the reason ("Pi has no pi-models line in .claude/dev-loop.md. It starts with its own model.").

**Start page.** One new section above the buttons, in two columns, drawn with the existing `segs` (radios, no script). One section and not two, so the issue list keeps its height at 1280×800. Under 520px wide the columns stack.

```
Run with                      Model
[ Claude Code | Pi | omp ]    [ Default | Custom ]
                              [ gpt-6-luna | gpt-6.1-terra | gpt-6.2-sol ]   (omp and Custom picked)

                                             Cancel   [ Start ]
```

- The agent kinds are a visible row, so no popup opens inside the dialog and nothing can cut it off. The labelled form of `agentMenu` (the one with `def`) has no other user and is deleted. With one installed kind the row still shows, so the person sees what runs.
- The names row is the picked kind's own (one row per kind in the page, shown through `:has()` on the picked kind and on Custom). For a kind that offers no names, Custom is greyed and the reason shows in its place.
- Under Custom, the name picked first is the dev-loop file's `build-model` when the kind offers it, else the kind's first name. A failed Start keeps what was picked (`typed`).
- A Sandboxed start from a draft runs `muster launch --plan|--design`, which refuses `--model`. There the Model column stays in the page, greyed, with the line "A Sandboxed run from a draft uses the engine's model." The server sends no model on that path.

**Step buttons and Pause.** Today the ▾ holds radios: the person picks a kind, then presses the step button. That order is not clear, and a second group of radios would make it worse. The ▾ menu becomes a grid where each choice is a button that starts the step at once with that kind and that model:

```
[ Plan it ] [▾]
  ┌──────────────────────────────────────────────────────────┐
  │ Claude Code  [Default] [haiku] [sonnet] [opus] [fable]   │
  │ Pi           [Default]  no pi-models line                │
  │ omp          [Default] [gpt-6-luna] [gpt-6.1-terra] […]  │
  └──────────────────────────────────────────────────────────┘
```

The step button itself is unchanged: it starts the default agent kind with its own model (on Remove worktree, with that step's `haiku`). The ▾ shows also with one installed kind. The summary's title becomes "Run with another agent or model". The reload hold in `home.js` and `live.js` keeps its `details.menu.pick[open]` part and drops `.pick input:checked`, since the menu holds no radios.

The open ▾ menu in the Done lane draws under the next rows' text today (seen 2026-12-17: "forge · merged 12h" shows through the menu). It is the same fault as on Start, a popup that its surroundings cover, so it is fixed here: an open menu is above its neighbours.

**Server.** Start sends `agent` and `model` (empty for Default); a ▾ button sends both in its own value. The server takes a model only when the picked kind offers that name, and refuses any other value. `/start`, `/next` and `/pause` pass it as `model` to `openAgent`, which already maps it per kind (`modelFor`, `withModel`). A picked model wins over a step's own model.

**Relay (engine).** `muster relay start` and `muster relay run` take `--model <model>`. The relay sets it once the session exists, the way it already sets Codex's mode: for omp as `--model` on its command line; for `claude-agent-acp` and `pi-acp` through the call the pinned adapter version has (the installed copies hold `session/set_config_option` and `unstable_setSessionModel`). If the adapter refuses, the relay emits a `notice` ("model opus was not set: <why>") and goes on with the agent's default: a start never fails because of a model. `open` in `home/relay.js` stops dropping the model and passes `--model`. The first task of the plan is a probe of each of the three adapters that proves the exact call, kept as a contract fixture under `engine/tests/contract/relay/`.

**Proof by eye.** The build takes a picture of the open Start page and of an open ▾ menu on a Home row, a Track rail step and Pause, at 1280×800 and 390×844, from real data, and checks that every option is the top element at its position.

## One rule for every pick (added with the fixes of #732 to #738)

A tap starts the model its label showed, or nothing, and the page says why. The seven faults were all a break of that rule, so the design now holds it in one place each:

- A model's button or radio sends `<name>:<model>`. The server refuses a name that no longer starts that model (#737), and the start maps the name with the text the check read, never a second read.
- A row's menu and its tap use the dev-loop text of the row's own repository (#734). A failed read is not kept, and the page does not call it a missing line (#736).
- A kind whose command cannot take a model offers none, by the same rule that `withModel` uses (#735).
- A Sandboxed start from an issue or a brief keeps the model for the agent that opens, and the page says the run uses the engine's model (#733).
- `muster relay start` ends the relay it got when the server's answer does not name the model it sent, ends that `muster serve` (its process is found from the socket's peer) and starts again on a new one; `muster serve` refuses a start field it does not know, with the same result (#732). What breaks without the restart: the person must find and stop the right process by hand, and a `pkill` by name can stop an agent whose task holds those words. A restart loses nothing: the server keeps no state and relays are their own sessions.
- Under the relay, a model the adapter refuses ends the relay and its task never runs. `muster relay start` waits up to 20 seconds to hear of it, so the tap itself says why; a Restart of a session whose model is refused goes on with a notice, so the session stays reachable. This replaces "a start never fails because of a model" below: an agent that works with another model than the one tapped is the fault this rule exists for.
- In a ▾ menu, Default is that kind's own model on every step, also on Remove worktree. Only the step's own button uses the step's model.
- `POST /start` refuses a kind that is no longer installed. It never starts another kind in its place.
- The phone rule of the row menu is as specific as the rule that opens it to the right (#738).

## Cut and why

- A model list read from the adapter (ACP `availableModels`): it exists only after a session starts. The dev-loop file's lines are the project's one list.
- Remembering the last pick, and a per-repository default in Home: nothing breaks without them; `build-model` already gives the first name.
- A model picker on Reply, Try again and the chat: they talk to an agent that already runs. Changing a running relay's model is a different feature.
- Codex under the relay: still off (`gate.json`, hooks-fire fails). Not this work.
- `--model` for a Sandboxed draft run: the engine refuses it with `--plan` and `--design` on purpose.

## Open questions

- Whether a relay that is loaded again (`--load`) keeps its model or needs it set again: the adapter probe answers it.

## Deviations
- T1 commit 8b39e3ba — deviation: reference.md run row also got [--load <session>], which it was missing; a test Namespace got model=None — not fixed: none
- T2 commit bdf0417e — deviation: the claude load case sends one turn before ending the first relay (Claude saves no session without a turn); open question answered: a loaded session gets the model set again by the relay, and that passed live — not fixed: none
- T3 commit a75d9f69 — deviation: none — not fixed: none
- T4 commit 2cc39c9f — deviation: older keepsAll tests fake the dev-loop text so a model.codex row exists — not fixed: none
- T5 commit 81fa6328 — deviation: track.test.js setup takes a loop option; home/AGENTS.md Agent picker paragraph rewritten here (T6 replaces it) — not fixed: none
- T6 commit 87fca60d — deviation: the rail ▾ menu was cut off by the rail overflow at 1280; fixed with position:fixed at the Track pane bottom-right above 520px (it opens away from its ▾ but every button is reachable) — not fixed: none
- review commit (this commit) — deviation: none; a stale comment in home/home.js fixed — not fixed: https://github.com/jasonrr/forge/issues/732 https://github.com/jasonrr/forge/issues/733 https://github.com/jasonrr/forge/issues/734 https://github.com/jasonrr/forge/issues/735 https://github.com/jasonrr/forge/issues/736 https://github.com/jasonrr/forge/issues/737 https://github.com/jasonrr/forge/issues/738

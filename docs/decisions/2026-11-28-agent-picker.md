# Agent picker and per-agent skill commands in the Herdr mod

## Problem

The forge Herdr mod (`herdr/mods/forge/main.js`) starts agents with Herdr's most-picked installed agent and always sends a Claude Code slash command as the first message (`/forge:start #42`, `/forge:plan …`, `/forge:shelve`). Only Claude Code reliably runs that: Codex calls plugin skills as `$plugin:skill`, and pi and omp as `/skill:name`. There is also no way to pick which agent a button launches.

## Chosen approach

- **Rewrite the task per agent.** A pure `taskFor(key, skill, args)` in `herdr/mods/forge/model.js` turns a forge skill call into each harness's syntax:

  | Agent key (`knownAgents` / `Program.key`) | First message |
  |---|---|
  | `claude` | `/forge:start #42` |
  | `codex` | `$forge:start #42` |
  | `pi`, `omp` | `/skill:start #42` |
  | anything else | `Use the forge start skill: #42` |

  Prose tasks (conflict fix, merged-worktree removal) pass through unchanged.
- **A split button on every launch.** Every button that opens an agent (Start work, a track's next step, Brainstorm/Plan on a track, Plan/Dispatch for a draft, Shelve) shows the agent it will use and has a ▾ that opens a menu of that machine's installed agents. Picking one launches with it right away.
- **Default agent:** the agent already running on that track (`agents()[].program.key`, matched to a `knownAgents` entry), else Herdr's most-picked installed agent (first `installed` in `knownAgents({ on })`), else `["claude"]` as today.
- **Plumbing:** the view caches each machine's `knownAgents({ on })` list, loaded at refresh. `agentsOn`-derived agent rows carry the program key. If the list hasn't loaded, a button behaves as today.

Mockups (approved):

```
Home row
 ● fix/login-redirect   agent idle · 3 commits ahead         [ Resume ▏claude ▾ ]
Track pane (no design yet)
  no design on this branch yet     [ Brainstorm ▏codex ▾ ]
Start work footer
                                        [ Cancel ]  [ Start from #42 ▏claude ▾ ]
 ▾ open:  ┌──────────────────┐
          │ ✓ Claude Code    │
          │   Codex          │
          │   omp            │
          │   pi             │
          └──────────────────┘
```

## Cut and why

- **Remembering the last pick:** the owner set the default rule (track's agent, else most-picked); a memory would compete with it.
- **pi `--provider/--model` flags (as `skills/start` adds):** the mod launches with Herdr's `run` from `programs.json`, which is where pi is configured for Herdr.
- **Syntax mapping for custom keys (`claude-alt`, …):** they get the plain-sentence fallback, which every agent understands.
- **A per-view agent selector or ⌥-click:** a view selector loses the per-track default on Home; a modifier click is undiscoverable.
- **A ▾ on Remove worktree:** its button usually opens Herdr's own Remove worktree dialog, not an agent, so a pick there would be ignored. When it does start an agent (dirty worktree), that agent is the track's default.

## Open questions

- None left. omp's `/skill:start` was checked live during the build: omp loads and runs the start skill from it.

## Deviations

- T1 commit a68cf60 — deviation: none — parked: none
- T2 commits f48e2f2, 2e44329 — deviation: review fix: loadAgents races knownAgents against a 30 s cx.sleep (it documents no timeout, and a hung check would hold this.refreshing for good); refresh() runs it after the data is drawn; Home runs homeIssues after the agent loop so no gh call overlaps a remote check — parked: none
- T3 commits 4a19968, e9e681e, 28715cd — deviation: live check found the menu cut off at the pane's right edge, so Popover now anchors top_right; the Start footer's message truncates (min_w(0)), since a long issue line pushed the ▾ out of the dialog; review fixes: Home's keys yield to an open menu, a vanished ▾ clears its open state, closing clears only its own id, README says 'each button that runs a forge skill' — parked: none
- review commits 68ca799, 6ad9135 — deviation: render() closes an open agent menu whose row no longer draws (it kept Home's keys off); start() resolves the default from the cached list its ▾ label came from, then the fresh list, then claude; comments corrected — parked: https://github.com/jasonrr/forge/issues/67 https://github.com/jasonrr/forge/issues/68 https://github.com/jasonrr/forge/issues/69
- review commit e9c2e17 — deviation: closing an agent menu hands the keyboard back to Home (this.keys.focus()); the Popover kept it, and every Home key stayed dead until a row click (owner's live check) — parked: none

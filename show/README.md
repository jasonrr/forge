# Show

The show tool lets an agent draw charts, tables, diagrams, pictures and diffs in a pane beside its session in the Herdr desktop app, and ask a choice or confirm question in a floating window. The agent sends a view (JSON made of blocks); `show.mjs` builds a themed web page from it and opens it in a `terminal-browser` pane.

```mermaid
flowchart LR
  session[Agent session]
  show[show.mjs]
  page[Page]
  pane[terminal-browser<br/>pane]
  picker[Picker<br/>fzf]
  mod[forge-show mod]
  session -->|tool call| show
  show --> page
  page --> pane
  show -->|choice block| picker
  picker -->|answer| session
  mod -->|theme| page
  mod -->|window| picker
```

The tool is `mcp__forge__show` in Claude Code (`hooks/show.js`) and a tool of the same name in omp and pi (`pi/extensions/show.ts`). Both only act inside the Herdr desktop app. The picker sends the pick to the agent's terminal with `hc send` (function `pick` in `show/show.mjs`); issue #839 is open to change that.

## Blocks

| Block | What it draws |
|---|---|
| `markdown` | Text. |
| `stats` | One to eight tiles with a label, a value and an optional sparkline. |
| `table` | Columns and rows, or the output of a command that is run again every `every` seconds. |
| `chart` | A `line`, `area`, `bar` or `donut` chart from the same data as a table. |
| `flow` | A flow diagram from nodes and edges. |
| `sequence` | A sequence diagram from actors and messages. |
| `mermaid` | A Mermaid diagram from its text. |
| `image` | A picture from an absolute path or an http(s) URL. |
| `compare` | Two pictures, before and after. |
| `diff` | A patch, or the diff of a repository against a base ref. |
| `log` | The last lines of a command, run again every `every` seconds. |
| `choice` | A question with two or more options, each with an optional preview. The answer goes to the agent. |
| `confirm` | A summary with Confirm and Cancel. The answer goes to the agent. |

A view with a block that has a command asks the person before the command runs.

`blocks.mjs` checks every view before anything opens and names the field that is wrong.

## Mods

| Mod | What it does |
|---|---|
| `herdr/mods/forge-show` | Writes Herdr's theme colours where the show tool reads them, opens each page terminal as a floating window, and draws the header of a window that shows another machine's page. |
| `herdr/mods/forge-open` | Docks a 1 px strip in each Herdr window. When web Home sets a new `forge.open` label on an agent's terminal, it shows that agent and brings Herdr to the front. |

## Requirements

- The Herdr desktop app, with the `hc` and `herdr-app` commands.
- `terminal-browser`, which shows the page.
- `fzf` for `choice` and `confirm`. Without it the question is listed in the terminal and answered by number.
- A network connection: the page loads marked, Mermaid, Chart.js and diff2html from `cdn.jsdelivr.net` (`show/page.mjs`).

## On another machine

A page served on another machine opens on the machine that runs `show.mjs watch`, in a local floating window with a header. `bash scripts/install-herdr-mod.sh --watch` turns this on; it also adds the Forge keys for web Home.

## In OpenMausBot

`show.mjs page <file>` writes the same page as a folder (`.forge-show/<pane>/`) and calls nothing from Herdr. The skill `openmausbot/forge-show/` tells an OpenMausBot bot to run its `page.mjs`, which does the same, and to show the folder with its `show_html` tool. `scripts/install-openmausbot-skill.sh` links the skill into `~/.claude/skills`.

## Test

```sh
node --test show/*.test.mjs
node --test herdr/mods/forge-open/*.test.js
```

## Links

- [`show/AGENTS.md`](AGENTS.md): rules for agents that change the tool
- [`show/THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md): the page is adapted from cockpit

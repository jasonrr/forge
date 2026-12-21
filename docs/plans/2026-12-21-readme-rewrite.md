# Rewrite the READMEs and the overview documents

**Goal:** a person who understands harnesses and multiplexers can read the root `README.md` and say what forge and muster deliver together and what each part does; each component has a README with one diagram; the three overview documents are rewritten in the same plain style. No code or behaviour changes.

**Design:** `docs/decisions/2026-12-21-readme-rewrite.md`

**Branch:** `chore/readme-rewrite`

**Verify the whole feature** (run `cd engine && uv sync` once first: a new worktree has no `engine/.venv`): `bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && node --test home/*.test.js && node --test show/*.test.mjs && bash scripts/test-engine.sh tests/test_surfaces_doc.py tests/test_prompts.py`

Followed: `AGENTS.md` (the map of every part; "AGENTS.md holds the facts"), `GLOSSARY.md`, the tests that hold documentation text (`home/contract.test.js`, `show/skill.test.mjs`, `engine/tests/test_surfaces_doc.py`, `engine/tests/test_prompts.py`, `hooks/multiplexers.test.sh`). No outside search was needed: this is a rewrite of the repository's own text.

## Task 1
**The root README and docs/install.md**

**Exists because:** the root README does not say what forge and muster deliver or what the parts are, and most of its length is install and migration detail.

**Model:** opus

**Files:** `README.md` (rewrite), `docs/install.md` (new), `prompts/clean-up-plans.md` (delete), `docs/muster/setup.md` (one link).

**Rules for the text (the human's, binding).**
- The reader understands harnesses (Claude Code, Codex, pi, omp) and terminal multiplexers, and has not seen this repository.
- State exactly what the thing does, in as few words as possible. Use a literal description, not a metaphor.
- Never write marketing or slop forms: "just one X", "one command", "all in one", "code factory", a "not this, but that" contrast, "seamless", "powerful", "simply", "easy", a "Why use it" pitch, a rhetorical question, a closing summary that repeats the text, an em dash used for drama.
- Check every statement against the code, a test, an `AGENTS.md` file or a command's `--help` before you write it. Leave out a statement you cannot check. Do not copy a sentence from the old file without that check.
- Use the words of `GLOSSARY.md` (read it first). `bash hooks/glossary.test.sh` must pass: run it early. It refuses retired words, among them "board", "card", "backend" and "ledger" outside code ticks in these files.
- A README is for a person. Rules for agents stay in the `AGENTS.md` files: link to them, never copy them.
- Order of a README: what it is (two or three sentences), the diagram, the parts (a table), what it connects to, how to run or test it, links.

**Rules for a diagram.** One fenced `mermaid` block (GitHub draws it), `flowchart LR` or `sequenceDiagram`. At most 9 nodes and 10 arrows (in a `sequenceDiagram`, participants count as nodes and messages as arrows). At most one `subgraph`, never nested. An arrow label has at most three words; an arrow whose meaning is plain has none. A node label has at most two short lines (`<br/>`). No colours, no styling, no icons. Detail that does not fit goes in the table under the diagram.

**Steps:**

1. Read, in this order: `AGENTS.md`, `GLOSSARY.md`, the present `README.md`, `engine/README.md`, `docs/surfaces.md`, `multiplexers/README.md`, `hooks/routing.md`, the `description` lines of each `skills/*/SKILL.md`.
2. Write `docs/install.md`. Move there from the present `README.md`, with each command checked against the script it names (`scripts/install.sh`, `scripts/forge`, `scripts/install-home.sh`, `scripts/install-herdr-mod.sh`, `scripts/install-openmausbot-skill.sh`): the installer and `--check`; the per-harness commands (Claude Code, pi, Codex, omp) and which branch each follows; Codex hook trust; "New machine"; "Update this machine" with the `forge_update` wrapper kept byte for byte; `forge restart`; the omp upgrade steps and every condition the present text lists before them; web Home setup and the Herdr mod setup with its key bindings and `--home-url`; Show's requirements and `--watch`; the OpenMausBot skill install; the engine install (`uv tool install --editable engine`, then a link to `engine/README.md`). Give it headings by task ("Install", "Install by hand", "Update", "Restart", "Web Home", "Herdr mods", "Show on another machine", "OpenMausBot", "Engine"). No diagram is needed in this file.
3. Do not carry over these parts of the present `README.md`; they describe versions that are gone: "Coming from tally ≤ 0.2.x", "Upgrading from the old docked Home", "To restore the old docked Home", "Old plans in other repos". Run `grep -rn "clean-up-plans" . --exclude=clean-up-plans.md --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=worktrees --exclude-dir=decisions --exclude-dir=plans`; if `README.md` is the only file it prints (a decision file also names it; records are not edited), `git rm prompts/clean-up-plans.md` (and remove the folder `prompts/` if it is then empty); else leave the file and report.
4. Rewrite `README.md` with these sections, at most 120 lines in all:
   - `# Forge`, then two or three sentences: forge is a set of skills, hooks and a web page (web Home) that take a request to a reviewed pull request through four steps, each run by a coding agent in a harness; muster (`engine/`) is a Python command that runs the same steps in sandboxed agents, keeps a record of each run and holds the questions a person must answer; forge works without muster. Check each clause before you keep it.
   - The diagram below, as it is (correct a label only if the code contradicts it, and say so in your report):

```mermaid
flowchart LR
  person([Person])
  home[Web Home]
  engine[muster engine]
  pr[(Pull request)]
  subgraph panes[Multiplexer panes]
    session[Agent session<br/>with forge skills]
    worker[Build agent<br/>Full access]
    run[Run<br/>Sandboxed]
  end
  person --> home
  person --> session
  home -->|muster commands| engine
  session -->|hook events| engine
  session -->|starts| worker
  engine -->|starts| run
  worker --> pr
  run --> pr
```

   - A table under it with one row for each node and each labelled arrow, saying in one sentence what it is (for example: "hook events: `hooks/track.sh` reports a session's events to `muster track` when the repository has `routing: on`"). The rows also say what the diagram leaves out for simplicity: a build agent reports hook events too, and web Home can start an agent session in a pane (Start work).
   - `## Parts`: a table with the columns Part, Folder, What it does, Needs (Needs: the tools the part requires, for example `gh`, a multiplexer, the Herdr desktop app, `muster`, or "nothing more"). Rows: Skills (`skills/`), Hooks and pi extensions (`hooks/`, `pi/extensions/`), Multiplexer adapters (`multiplexers/`), Web Home (`home/`), Show tool (`show/`), Herdr mods (`herdr/mods/`), Engine: muster (`engine/`), Install and release scripts (`scripts/`), OpenMausBot skills (`openmausbot/`). Link each folder that has a README (after this plan: `skills/` or `docs/skills.md`, `hooks/`, `multiplexers/`, `home/`, `show/`, `engine/`); write the links now; later tasks make the files, and the last task checks every link, so a link to a file that does not exist yet is correct here. For the skills link use `skills/README.md`; Task 4 corrects it if the file lands elsewhere.
   - `## The loop`: the four steps (`/forge:brainstorm`, `/forge:plan`, `/forge:build`, `/forge:review-branch`) as a numbered list, one sentence each saying what the step takes and what it leaves (a design file in `docs/decisions/`, a plan file, a draft pull request with a checklist, review findings fixed or filed). Then one line each for `/forge:start`, `/forge:debug`, `/forge:pause`, `/forge:setup`, `/forge:update`, `/forge:coordinate`. `ls skills` shows ten skill folders; the root `AGENTS.md` says "the six skills", which is out of date (the last task corrects it): where you give a number, it is ten. No second diagram here: `skills/README.md` has the loop's diagram.
   - `## Full access and Sandboxed`: what each is, in two short paragraphs. It must contain this sentence exactly (a test holds it): "It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask." It must not contain "hand this over" or "hand the work over" (a test refuses them).
   - `## Requirements`: git, `gh` logged in, a GitHub remote; a multiplexer is needed to dispatch work into its own pane (name the five: the Herdr desktop app, herdr, Orca, tmux, the ACP relay).
   - `## Install`: `bash scripts/install.sh` in one code block, one sentence on what it asks, and a link to `docs/install.md`.
   - `## Documents`: a list of links with one line each: `docs/install.md`, `engine/README.md`, `docs/muster/setup.md`, `docs/muster/reference.md`, `docs/muster/architecture.md`, `docs/muster/design.md`, `docs/surfaces.md`, `GLOSSARY.md`, `AGENTS.md`.
   - `MIT.`
5. In `docs/muster/setup.md` line 19, change the link `../../README.md#install` to `../install.md`.

**Verify:** `sh -c 'grep -q "^\`\`\`mermaid" README.md && test -f docs/install.md && ! grep -qE "Coming from tally|code factory|docked Home" README.md && [ "$(wc -l < README.md)" -le 120 ] && grep -q "forge_update --check" docs/install.md && node --test home/contract.test.js && bash hooks/glossary.test.sh'`

## Task 2
**engine/README.md**

**Exists because:** it opens with a claim and a "Why use it" pitch, and a reader cannot see from it how one run goes through the engine's parts.

**Model:** opus

**Files:** `engine/README.md` (rewrite). Rules for this folder: `engine/AGENTS.md`.

**Rules for the text (the human's, binding).**
- The reader understands harnesses (Claude Code, Codex, pi, omp) and terminal multiplexers, and has not seen this repository.
- State exactly what the thing does, in as few words as possible. Use a literal description, not a metaphor.
- Never write marketing or slop forms: "just one X", "one command", "all in one", "code factory", a "not this, but that" contrast, "seamless", "powerful", "simply", "easy", a "Why use it" pitch, a rhetorical question, a closing summary that repeats the text, an em dash used for drama.
- Check every statement against the code, a test, an `AGENTS.md` file or a command's `--help` before you write it. Leave out a statement you cannot check. Do not copy a sentence from the old file without that check.
- Use the words of `GLOSSARY.md` (read it first). `bash hooks/glossary.test.sh` must pass: run it early. It refuses retired words, among them "board", "card", "backend" and "ledger" outside code ticks in these files.
- A README is for a person. Rules for agents stay in the `AGENTS.md` files: link to them, never copy them.
- Order of a README: what it is (two or three sentences), the diagram, the parts (a table), what it connects to, how to run or test it, links.

**Rules for a diagram.** One fenced `mermaid` block (GitHub draws it), `flowchart LR` or `sequenceDiagram`. At most 9 nodes and 10 arrows (in a `sequenceDiagram`, participants count as nodes and messages as arrows). At most one `subgraph`, never nested. An arrow label has at most three words; an arrow whose meaning is plain has none. A node label has at most two short lines (`<br/>`). No colours, no styling, no icons. Detail that does not fit goes in the table under the diagram.

**Steps:**

1. Read `engine/AGENTS.md`, `GLOSSARY.md`, the present `engine/README.md`, `docs/muster/architecture.md`, `docs/muster/setup.md` (headings and the first paragraph of each section), `docs/surfaces.md`, and run `cd engine && uv sync && uv run muster --help` (a new worktree has no `engine/.venv`; the sync needs the network once).
2. Rewrite `engine/README.md`, at most 150 lines:
   - `# Muster`, then two or three sentences: what the command does (starts coding agents in sandboxed roles in multiplexer panes, keeps a record of each run under the data folder, holds each question for a person as a request that Home or `muster decisions` answers, follows a merged pull request to its release where a repository sets release rules). Check each clause.
   - A diagram of one run, within the diagram rules, as a `flowchart LR`: a request (an issue, a design, a plan or a brief) → the run and its record → the roles (take the names from the files `engine/prompts/role-*.md`; show the ones a pipeline run uses and name the others in the table) → a pull request → the person's decision (merge) → release. Show the person's requests as one node that the run reaches and returns from.
   - `## Parts`: a table (Part, Module or folder, What it does) for: runs and records, requests and decisions, roles and the sandbox, the pipeline, multiplexer adapters (`muster/multiplexers/`), the agent inbox, the relay and `muster serve`, the hook receiver (`muster track`, `muster hook`), cleanup. Take module names from "Module map" in `docs/muster/architecture.md` and confirm each file exists.
   - `## Install`: the three commands the present file has, checked.
   - `## Start work`: one short paragraph and one command each for the ways the present file lists (from a GitHub issue, an ad-hoc request, research without a pull request, from another harness), each with a link to its section of `docs/muster/setup.md` or `docs/muster/reference.md`. Keep every link target that the present file uses, and check that each anchor exists in the target file.
   - `## What a person decides`: the list of decisions, one line each, from the present section "What you decide", checked against `docs/muster/reference.md`.
   - `## Safety`: what the sandbox stops and what it does not, in at most eight lines, from the present section, checked against `docs/muster/design.md` and `engine/AGENTS.md`.
   - `## Development`: the suite and lint commands as `AGENTS.md` (root) gives them.
   - `## Documents`: links to the four files of `docs/muster/`, `docs/surfaces.md`, `engine/AGENTS.md`. Then the licence line the present file has.
   - No "Why use it" section.

**Verify:** `sh -c 'grep -q "^\`\`\`mermaid" engine/README.md && ! grep -qE "^## Why use it|Muster is one command" engine/README.md && [ "$(wc -l < engine/README.md)" -le 150 ] && bash hooks/glossary.test.sh engine/README.md'`

## Task 3
**multiplexers/README.md**

**Exists because:** it starts with the detection rules that skills execute, and a person cannot see what an adapter file is for or how a dispatched agent reports back.

**Model:** sonnet

**Files:** `multiplexers/README.md`. The skills read this file and do its `## Detect`; `hooks/multiplexers.test.sh` holds its text.

**Rules for the text (the human's, binding).**
- The reader understands harnesses (Claude Code, Codex, pi, omp) and terminal multiplexers, and has not seen this repository.
- State exactly what the thing does, in as few words as possible. Use a literal description, not a metaphor.
- Never write marketing or slop forms: "just one X", "one command", "all in one", "code factory", a "not this, but that" contrast, "seamless", "powerful", "simply", "easy", a "Why use it" pitch, a rhetorical question, a closing summary that repeats the text, an em dash used for drama.
- Check every statement against the code, a test, an `AGENTS.md` file or a command's `--help` before you write it. Leave out a statement you cannot check. Do not copy a sentence from the old file without that check.
- Use the words of `GLOSSARY.md` (read it first). `bash hooks/glossary.test.sh` must pass: run it early. It refuses retired words, among them "board", "card", "backend" and "ledger" outside code ticks in these files.
- A README is for a person. Rules for agents stay in the `AGENTS.md` files: link to them, never copy them.
- Order of a README: what it is (two or three sentences), the diagram, the parts (a table), what it connects to, how to run or test it, links.

**Rules for a diagram.** One fenced `mermaid` block (GitHub draws it), `flowchart LR` or `sequenceDiagram`. At most 9 nodes and 10 arrows (in a `sequenceDiagram`, participants count as nodes and messages as arrows). At most one `subgraph`, never nested. An arrow label has at most three words; an arrow whose meaning is plain has none. A node label has at most two short lines (`<br/>`). No colours, no styling, no icons. Detail that does not fit goes in the table under the diagram.

**Steps:**

1. Read `hooks/multiplexers.test.sh` in full first: it holds the first paragraph's words (for example `**Track**, optional,`), and it requires that the first mention of each `\`multiplexers/<name>.md\`` in this file comes in the order herdr-app, herdr, orca, relay, tmux. Then read the five adapter files, `multiplexers/harness.py` (its commands `address`, `validate`, `report`, `herdr-start`) and `multiplexers/codex-start.sh`.
2. Keep the present first paragraph, the whole `## Detect` section and the last line ("To add a multiplexer: …") word for word. Do not move text out of `## Detect`.
3. Insert between the first paragraph and `## Detect`:
   - `## How a skill uses an adapter`: a diagram within the diagram rules (`flowchart LR`): a skill in a session → Detect → the adapter file → the multiplexer's own commands → a worktree and an agent in a new pane; and the child agent → `harness.py report` → the dispatcher's inbox. Then three or four sentences that say the same in words. Name no `multiplexers/<name>.md` file in this section or in the diagram's labels: the test's order rule counts the first mention of each file, and the table below is where they are first named.
   - `## Adapters`: a table (Multiplexer, File, Detected by, Has a window). Write each file as `\`multiplexers/<name>.md\`` and keep the row order herdr-app, herdr, orca, relay, tmux, so the test's order rule holds. Take "Detected by" from `## Detect` and from each file's own `## Detect`. Start the section with one sentence that says the table is a summary and that `## Detect` below holds the order of precedence.
   - `## Helpers`: one line each for `harness.py`, `codex-start.sh`, `tmux.py`, `tmux-settlement.mjs`, `pairs_live.py`: what it does (say "live test" for a file that only runs live cases), checked against the file and against the root `AGENTS.md`.
4. Run `bash hooks/multiplexers.test.sh`. If it fails on the order rule, the first mention of an adapter file is out of order: reorder your new text, never the test.

**Verify:** `sh -c 'grep -q "^\`\`\`mermaid" multiplexers/README.md && grep -q "^## Adapters" multiplexers/README.md && bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh multiplexers/README.md'`

## Task 4
**READMEs for the skills and for the hooks**

**Exists because:** neither folder says what its files do for a person; the only descriptions are rules for agents in `AGENTS.md`.

**Model:** sonnet

**Files:** `skills/README.md` or `docs/skills.md` (new; step 1 decides), `hooks/README.md` (new), `README.md` (one link, only if step 1 moves the file).

**Rules for the text (the human's, binding).**
- The reader understands harnesses (Claude Code, Codex, pi, omp) and terminal multiplexers, and has not seen this repository.
- State exactly what the thing does, in as few words as possible. Use a literal description, not a metaphor.
- Never write marketing or slop forms: "just one X", "one command", "all in one", "code factory", a "not this, but that" contrast, "seamless", "powerful", "simply", "easy", a "Why use it" pitch, a rhetorical question, a closing summary that repeats the text, an em dash used for drama.
- Check every statement against the code, a test, an `AGENTS.md` file or a command's `--help` before you write it. Leave out a statement you cannot check. Do not copy a sentence from the old file without that check.
- Use the words of `GLOSSARY.md` (read it first). `bash hooks/glossary.test.sh` must pass: run it early. It refuses retired words, among them "board", "card", "backend" and "ledger" outside code ticks in these files.
- A README is for a person. Rules for agents stay in the `AGENTS.md` files: link to them, never copy them.
- Order of a README: what it is (two or three sentences), the diagram, the parts (a table), what it connects to, how to run or test it, links.

**Rules for a diagram.** One fenced `mermaid` block (GitHub draws it), `flowchart LR` or `sequenceDiagram`. At most 9 nodes and 10 arrows (in a `sequenceDiagram`, participants count as nodes and messages as arrows). At most one `subgraph`, never nested. An arrow label has at most three words; an arrow whose meaning is plain has none. A node label has at most two short lines (`<br/>`). No colours, no styling, no icons. Detail that does not fit goes in the table under the diagram.

**Steps:**

1. Decide where the skills document goes. `package.json` gives pi the folder `skills` as its skills, and a harness may load a Markdown file at the root of that folder as a skill. Check: read pi's rule for skill discovery (`pi --help`, the pi documentation for skills in its installed package: `ls "$(npm root -g)"/@*/pi*/docs 2>/dev/null`, or the pi README), and run `grep -rn "skills/\*" hooks/*.sh scripts/*.sh scripts/*.py home/*.js | head -20` to see whether a test or script treats every entry of `skills/` as a skill folder. Known from the plan's review (verified in pi's source, `dist/core/skills.js`, `loadSkillFromFile`): pi does read Markdown files at the root of the folder, and skips one that has no front matter `description`; Claude Code and Codex load only `SKILL.md` files; no script in this repository globs every entry of `skills/`. omp was not checked: find its skill loader the same way (`ls "$(npm root -g)"` and search its package for `SKILL.md`). If omp also skips a root file with no `description`, write `skills/README.md` with no front matter at all (the file starts with its `# ` title). If pi loads a root Markdown file as a skill, or you cannot establish that it does not, write `docs/skills.md`, and change the skills link in the root `README.md` Parts table to it. Say in your report which case held and the evidence.
2. Write the skills document. Read each `skills/*/SKILL.md` (its front matter and first section) and `hooks/standards.test.sh`. Content: two or three sentences on what a skill is here (a Markdown file of instructions that a harness loads when the person or the routing block names it); a diagram of the loop within the diagram rules (`flowchart LR`: brainstorm → design file → plan → plan file → build → draft pull request → review-branch → merge; `start` as the entry that picks one of them); a table with one row for each folder that `ls skills` prints, ten today (Skill, Takes, Leaves behind, Asks the person); the skills that are not in the diagram (`coordinate`, `debug`, `pause`, `setup`, `update`) are described in the table only; a section on how each harness names a skill (`/forge:plan` in Claude Code, `$forge:plan` in Codex, `/skill:plan` in pi and omp: confirm with `grep -n '\$forge:\|/skill:' skills/*/SKILL.md`); a section on settings (`.claude/dev-loop.md`: list exactly the settings that `hooks/dev-loop.sh` and `skills/setup/SKILL.md` name, among them `routing`, `mode`, `build-with`, `build-model` and the `<kind>-models` lines); a section "Copies" that says which files are copies of files under `engine/` and that `bash hooks/standards.test.sh` holds them equal (take the list from that test).
3. Write `hooks/README.md`, covering `hooks/` and `pi/extensions/`. Read every file in both folders and the root `AGENTS.md` bullets on `hooks/track.sh`, `hooks/routing.md` and "Agent inbox". Content: two or three sentences on what the folder is (the code a harness runs at session events: Claude Code and Codex through `hooks.json` and `claude-hooks.json`, pi and omp through the extensions); a diagram within the diagram rules (`flowchart LR`: a harness event → `track.sh` or `track.ts` → `muster track` / `muster hook`; a sender → inbox file → the reader (`inbox.js`, `track.ts`) → the session); a table of files (File, Runs when, What it does), one row for each file that is not a test: `hooks.json`, `claude-hooks.json` (for these two, "Runs when" is which harness reads the file), `session-start.sh`, `dev-loop.sh`, `routing.md`, `track.sh`, `forge.js`, `show.js`, `inbox.js`, and `pi/extensions/routing.ts`, `show.ts`, `track.ts`; if the diagram would pass 9 nodes, show one sender and one reader and name the others in the table; a section "When events are reported" (only in a linked worktree of a repository with `routing: on`; the hook always exits 0; a `PermissionRequest` is held for Home's answer, except for Codex); a section "Tests" with the commands from the root `AGENTS.md`.

**Verify:** `sh -c '{ grep -q "^\`\`\`mermaid" skills/README.md 2>/dev/null || grep -q "^\`\`\`mermaid" docs/skills.md; } && grep -q "^\`\`\`mermaid" hooks/README.md && bash hooks/standards.test.sh && bash hooks/track.test.sh && bash hooks/glossary.test.sh'`

## Task 5
**READMEs for web Home and for the show tool**

**Exists because:** a person who opens `home/` or `show/` finds only rules for agents and no statement of what the part does or what it connects to.

**Model:** sonnet

**Files:** `home/README.md` (new), `show/README.md` (new).

**Rules for the text (the human's, binding).**
- The reader understands harnesses (Claude Code, Codex, pi, omp) and terminal multiplexers, and has not seen this repository.
- State exactly what the thing does, in as few words as possible. Use a literal description, not a metaphor.
- Never write marketing or slop forms: "just one X", "one command", "all in one", "code factory", a "not this, but that" contrast, "seamless", "powerful", "simply", "easy", a "Why use it" pitch, a rhetorical question, a closing summary that repeats the text, an em dash used for drama.
- Check every statement against the code, a test, an `AGENTS.md` file or a command's `--help` before you write it. Leave out a statement you cannot check. Do not copy a sentence from the old file without that check.
- Use the words of `GLOSSARY.md` (read it first). `bash hooks/glossary.test.sh` must pass: run it early. It refuses retired words, among them "board", "card", "backend" and "ledger" outside code ticks in these files.
- A README is for a person. Rules for agents stay in the `AGENTS.md` files: link to them, never copy them.
- Order of a README: what it is (two or three sentences), the diagram, the parts (a table), what it connects to, how to run or test it, links.

**Rules for a diagram.** One fenced `mermaid` block (GitHub draws it), `flowchart LR` or `sequenceDiagram`. At most 9 nodes and 10 arrows (in a `sequenceDiagram`, participants count as nodes and messages as arrows). At most one `subgraph`, never nested. An arrow label has at most three words; an arrow whose meaning is plain has none. A node label has at most two short lines (`<br/>`). No colours, no styling, no icons. Detail that does not fit goes in the table under the diagram.

**Steps:**

1. `home/README.md`. Read `home/AGENTS.md`, `home/server.js` (its routes), `home/load.js`, `home/model.js` (the sections of Home), `home/actions.js`, `home/adapter.js`, `home/herdr-app.js`, `home/relay.js`, `scripts/install-home.sh`, `scripts/web-home.sh`, and "Web Home" in `docs/surfaces.md`. Content: two or three sentences (a local web server that shows each repository's forge work and the engine's runs, and sends a person's actions to the engine and the multiplexer); a diagram within the diagram rules (`flowchart LR`: browser ↔ `server.js`; `server.js` → loader; loader → `muster status --json`, `gh`, git; actions → `muster` commands and the multiplexer); a table of what a person sees (the sections Needs you, In progress, Up next, Done this week; the Track page; Backlog; Chat) with one sentence each, each confirmed in `home/model.js`, `home/page.js` or `home/chat-page.js` and left out if you cannot find it; a table of actions (Action, What it runs), taken from `home/actions.js`; a section "Who may use it" (the lock, the release code, the address it listens on), two or three sentences that link to `home/AGENTS.md` and `docs/surfaces.md` for the rules; a section "Run and test" (`bash scripts/install-home.sh`, `node --test home/*.test.js`, `node home/layout-check.mjs`). Say what Home shows without muster (confirm in `home/load.js`).
2. `show/README.md`, covering `show/` and `herdr/mods/`. Read `show/AGENTS.md`, `show/show.mjs` (its commands), `show/blocks.mjs` (the block types), `show/page.mjs`, `hooks/show.js`, `pi/extensions/show.ts`, the two folders under `herdr/mods/`, `scripts/install-herdr-mod.sh`, `openmausbot/forge-show/SKILL.md`. Content: two or three sentences (a tool an agent calls to draw charts, tables, diagrams, pictures and diffs in a pane beside its session in the Herdr desktop app, and to ask a choice or confirm question in a floating window); a diagram within the diagram rules (`flowchart LR`: the agent's tool call → `show.mjs` → a page → a terminal-browser pane; a choice block → the picker → the answer to the session; the `forge-show` mod as the source of the theme and the window); a table of block types (Block, What it draws) from `blocks.mjs`; a table of the mods (`forge-show`, `forge-open`: what each does); a section "Requirements" (the Herdr desktop app, terminal-browser, `fzf` for questions, a network connection for Chart.js and Mermaid from jsdelivr: confirm the URLs in `page.mjs`); a section "On another machine" (`--watch`), "In OpenMausBot" (one paragraph), "Test" (`node --test show/*.test.mjs`, `node --test herdr/mods/forge-open/*.test.js`). State in one sentence that the picker sends a pick to the agent's terminal with `hc send` (function `pick` in `show/show.mjs`; issue #839 is open to change it).

**Verify:** `sh -c 'grep -q "^\`\`\`mermaid" home/README.md && grep -q "^\`\`\`mermaid" show/README.md && node --test home/*.test.js && node --test show/*.test.mjs && bash hooks/glossary.test.sh'`

## Task 6
**docs/muster/architecture.md and docs/muster/design.md**

**Exists because:** the two overview documents of the engine were written at different times, in a different style from the READMEs, and have no picture.

**Model:** opus

**Files:** `docs/muster/architecture.md`, `docs/muster/design.md` (rewrite both). Do not edit `docs/muster/setup.md` or `docs/muster/reference.md`, except a link that your heading changes break.

**Rules for the text (the human's, binding).**
- The reader understands harnesses (Claude Code, Codex, pi, omp) and terminal multiplexers, and has not seen this repository.
- State exactly what the thing does, in as few words as possible. Use a literal description, not a metaphor.
- Never write marketing or slop forms: "just one X", "one command", "all in one", "code factory", a "not this, but that" contrast, "seamless", "powerful", "simply", "easy", a "Why use it" pitch, a rhetorical question, a closing summary that repeats the text, an em dash used for drama.
- Check every statement against the code, a test, an `AGENTS.md` file or a command's `--help` before you write it. Leave out a statement you cannot check. Do not copy a sentence from the old file without that check.
- Use the words of `GLOSSARY.md` (read it first). `bash hooks/glossary.test.sh` must pass: run it early. It refuses retired words, among them "board", "card", "backend" and "ledger" outside code ticks in these files.
- A README is for a person. Rules for agents stay in the `AGENTS.md` files: link to them, never copy them.
- Order of a README: what it is (two or three sentences), the diagram, the parts (a table), what it connects to, how to run or test it, links.

**Rules for a diagram.** One fenced `mermaid` block (GitHub draws it), `flowchart LR` or `sequenceDiagram`. At most 9 nodes and 10 arrows (in a `sequenceDiagram`, participants count as nodes and messages as arrows). At most one `subgraph`, never nested. An arrow label has at most three words; an arrow whose meaning is plain has none. A node label has at most two short lines (`<br/>`). No colours, no styling, no icons. Detail that does not fit goes in the table under the diagram.

**Steps:**

1. Read both files, `engine/AGENTS.md`, `engine/README.md`, `docs/decisions/2026-12-10-one-stored-run-state.md`, `docs/decisions/2026-12-14-acp-relay.md`, `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, and list `engine/muster/*.py` and `engine/muster/multiplexers/`.
2. Before you change a heading, run `grep -rnE "architecture\.md#|design\.md#" . --include=*.md --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=worktrees --exclude-dir=decisions --exclude-dir=plans`. Keep every heading that a link names, or correct the link in the same commit. Where the steps below give a new heading name and a link names the present one, the present one stays.
3. Rewrite `docs/muster/architecture.md`: what it describes in two sentences; a diagram within the diagram rules of the processes and stores (`flowchart LR`: the `muster` command run by a surface or a hook, `muster serve` and its relays, the data folder, the multiplexer panes, GitHub); "The path of one run" as a numbered list with the module that does each step; "Processes" (which process stays up and which run once: confirm in the code and `engine/AGENTS.md`); "Module map" as a table (Module, What it does) with one row for every `engine/muster/*.py` file, each subfolder, and `pi_events.ts`, each confirmed to exist, and no row for a file that does not; "Where state lives"; "Tracing". Keep the fact that Orca types one start line (present line 12), restated in the plain style, and remove any other statement about typing into a terminal. The present line 66 has the words "One command"; the last task's check refuses that phrase, so word it another way.
4. Rewrite `docs/muster/design.md`: its subject is why the engine is built this way. Keep each reason the present file gives if it is still true in the code, stated as a plain reason with what it costs; remove a reason that is no longer true and say so in your report. One diagram within the diagram rules of who can do what (`flowchart LR`: the person, a surface, the engine, a sandboxed role, GitHub; label the arrows with what each may do, for example "answers requests", "pushes a branch"). Headings as plain noun phrases ("Agents run in a folder of their own", "The person decides merges", "GitHub identity limits what a role can do"), unless step 2 found a link to the present heading.

**Verify:** `sh -c 'grep -q "^\`\`\`mermaid" docs/muster/architecture.md && grep -q "^\`\`\`mermaid" docs/muster/design.md && ! grep -qE "The interface is not the invention|The folder is the agent" docs/muster/design.md && bash hooks/glossary.test.sh docs/muster'`

## Task 7
**docs/surfaces.md**

**Exists because:** the surface contract mixes its rules with history, and a reader cannot see which commands a surface calls and what comes back.

**Model:** sonnet

**Files:** `docs/surfaces.md` (rewrite, within the tests that hold it).

**Rules for the text (the human's, binding).**
- The reader understands harnesses (Claude Code, Codex, pi, omp) and terminal multiplexers, and has not seen this repository.
- State exactly what the thing does, in as few words as possible. Use a literal description, not a metaphor.
- Never write marketing or slop forms: "just one X", "one command", "all in one", "code factory", a "not this, but that" contrast, "seamless", "powerful", "simply", "easy", a "Why use it" pitch, a rhetorical question, a closing summary that repeats the text, an em dash used for drama.
- Check every statement against the code, a test, an `AGENTS.md` file or a command's `--help` before you write it. Leave out a statement you cannot check. Do not copy a sentence from the old file without that check.
- Use the words of `GLOSSARY.md` (read it first). `bash hooks/glossary.test.sh` must pass: run it early. It refuses retired words, among them "board", "card", "backend" and "ledger" outside code ticks in these files.
- A README is for a person. Rules for agents stay in the `AGENTS.md` files: link to them, never copy them.
- Order of a README: what it is (two or three sentences), the diagram, the parts (a table), what it connects to, how to run or test it, links.

**Rules for a diagram.** One fenced `mermaid` block (GitHub draws it), `flowchart LR` or `sequenceDiagram`. At most 9 nodes and 10 arrows (in a `sequenceDiagram`, participants count as nodes and messages as arrows). At most one `subgraph`, never nested. An arrow label has at most three words; an arrow whose meaning is plain has none. A node label has at most two short lines (`<br/>`). No colours, no styling, no icons. Detail that does not fit goes in the table under the diagram.

**Steps:**

1. Read first, in full, the three tests that hold this file: `engine/tests/test_surfaces_doc.py`, `home/contract.test.js` (search it for `surfaces.md`), `show/skill.test.mjs` (search it for `surfaces.md`). They require, among other things: the text `"api": 3`; the headings `### Skill pack`, `### Panel`, `### Web Home` and `## Checklist for a new surface` with its table rows; the strings `Tailscale-User-Login`, `Origin`, `release code`, `GET /events`, `Where does it work?`, `**Full access.**`, `**Sandboxed.**`, `"locked_in"`, `not locked in`; the sentence "It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask."; a line that matches `Without \`--into\`…every Claude Code session…\`forge-muster\``; every `muster` command and flag named must exist in the CLI; no `muster launch` with `--brief` and without `--role`; none of the words supervised, walled, grade, ad hoc, ad-hoc. The tests also refuse the strings `herdr/mods/forge/` and `| Herdr Home | None added`. Keep the present sentence that starts "Without `--into`" word for word. Run `cd engine && uv sync` once (a new worktree has no `engine/.venv`), then run the three tests before you edit, so you know they pass now.
2. Rewrite the prose around the tables in the plain style. Keep every row of the Surface API table and of the checklist table; check each command against `cd engine && uv run muster <command> --help`. Keep the heading names that the tests name. Add, after the first paragraph, one diagram within the diagram rules (`sequenceDiagram` with the participants Person, Surface, `muster`, Agent: the surface reads `muster status --json`, shows a request, the person answers, the surface runs `muster decisions answer`, the engine delivers the answer to the agent). Remove sentences that only tell history ("used to", "before version"), unless a test holds them or they are a row of a table you must keep: where the two rules meet, the test and the table win.
3. Run the three tests again. If one fails, restore the text it names; never edit a test.

**Verify:** `sh -c 'grep -q "^\`\`\`mermaid" docs/surfaces.md && node --test home/contract.test.js && node --test show/skill.test.mjs && bash scripts/test-engine.sh tests/test_surfaces_doc.py && bash hooks/glossary.test.sh docs/surfaces.md'`

## Task 8
**Check the prompts README, add the rule to AGENTS.md, and check every link and diagram**

**Exists because:** a broken link or a diagram that GitHub cannot draw defeats the purpose of the rewrite, and the next writer needs the rule that keeps READMEs and `AGENTS.md` apart.

**Model:** sonnet

**Files:** `engine/prompts/README.md` (corrections only), `AGENTS.md` (one sentence), any file of Tasks 1 to 7 that a check below finds wrong.

**Steps:**

1. `engine/prompts/README.md`: `engine/tests/test_prompts.py` holds its inventory equal to the files. Read each statement and correct one that the files contradict; remove a marketing phrase if there is one; change nothing else. Run `cd engine && uv sync` once if `engine/.venv` is missing, then `bash scripts/test-engine.sh tests/test_prompts.py`.
2. `AGENTS.md`, the section "## AGENTS.md holds the facts" does not exist in this repository's file; put the sentence at the end of the first line that starts "> All important facts go in this file.": " A component's `README.md` describes it for a person and links here; it holds no rule for an agent." In the same file, the bullet that starts "- `skills/*/SKILL.md` — the six skills." is out of date: `ls skills` shows ten; change "the six skills" to "the ten skills".
3. Links. Save the script below, without its leading indentation, to a file in your scratch or temporary folder (not in the repository), and run it with `python3 <file>` from the worktree root; it must print nothing:

   ```bash
   python3 - <<'EOF'
   import re, os, glob
   files = ["README.md", "docs/install.md", "docs/skills.md", "docs/surfaces.md", *glob.glob("*/README.md"), *glob.glob("docs/muster/*.md"), "engine/prompts/README.md"]
   for f in filter(os.path.exists, files):
       text = open(f).read()
       for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
           if "://" in target or target.startswith("mailto:"): continue
           if not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(f), target))): print(f, "->", target)
   EOF
   ```

   Correct each link it prints.
4. Diagrams. For each changed file that has a `mermaid` block, count its nodes, arrows and `subgraph` lines against the diagram rules (at most 9 nodes, 10 arrows, one `subgraph`, arrow labels of at most three words) and correct a diagram that breaks them by moving detail into its table. Then draw each one: draw each diagram with the `mcp__forge__show` tool (block type `mermaid`, one pane for each file) and look at the result; a diagram that does not draw has a syntax error. If you have no such tool, run `npx -y @mermaid-js/mermaid-cli@10 -i <file>.md -o "$(mktemp -d)/<name>.md"`, which writes one SVG for each block and fails on a syntax error (the first run downloads a browser), and say in the report which way you used. Correct every diagram that fails.
5. Read all the changed files once more against the rules for the text, as a reader who has not seen this repository, and answer from the root `README.md` alone: what do forge and muster deliver together; what does each part do; how does work get from a request to a pull request. If the README does not answer one, correct the README. Remove every phrase the rules forbid: `grep -rnEi "just one|one command|all[- ]in[- ]one|seamless|powerful|simply|code factory|not just|more than just" README.md docs/install.md docs/skills.md docs/surfaces.md */README.md docs/muster/architecture.md docs/muster/design.md` must print nothing (ignore a missing file).

**Verify:** `sh -c '! grep -rnEi "just one|one command|all[- ]in[- ]one|seamless|powerful|simply|code factory|not just|more than just" README.md docs/install.md docs/surfaces.md engine/README.md multiplexers/README.md hooks/README.md home/README.md show/README.md docs/muster/architecture.md docs/muster/design.md && grep -q "describes it for a person" AGENTS.md && bash hooks/glossary.test.sh && bash scripts/test-engine.sh tests/test_prompts.py'`

## Not in this plan

- `docs/muster/setup.md` and `docs/muster/reference.md`: a manual of commands, corrected today by the scrub (pull request #840). Only broken links are corrected.
- The `description` lines of `.claude-plugin/plugin.json`, `.codex-plugin/` and `package.json` ("a code factory for agents"): a manifest change reaches every install; the pull request names it as a follow-up for the human.
- `GLOSSARY.md`, `docs/learnings.md`, decision files, any code.

The pull request body lists each file with one line on what changed, the statements that were removed because they could not be checked, and a picture or the SVG of each diagram.

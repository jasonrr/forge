# Rewrite the READMEs and the overview documents

Date: 2026-12-21. Followed: `AGENTS.md` ("AGENTS.md holds the facts"), `GLOSSARY.md` (one meaning for each word), `docs/decisions/2026-12-21-scrub-typed-input.md` (this morning's correction of the manual, which this work does not repeat).

## Problem

A person who knows what a harness and a multiplexer are cannot learn from the documentation what forge and muster deliver together, or what each part does. The root `README.md` lists four skills, then spends most of its length on install, update, old migrations and feature detail for web Home and Show. It has no picture of the parts. Only `engine/`, `multiplexers/` and `engine/prompts/` have a README; `skills/`, `hooks/`, `home/`, `show/` and `herdr/mods/` have none. `engine/README.md` opens with a claim ("Muster is one command") and a "Why use it" section in place of a description. `docs/muster/architecture.md`, `docs/muster/design.md` and `docs/surfaces.md` were written at different times and no document connects them.

## Chosen approach

**Reader.** A person who understands harnesses (Claude Code, Codex, pi, omp) and terminal multiplexers, and has not seen this repository. After the root README they can say what forge and muster deliver together and name what each part does. After a component README they can say what that part takes in, what it gives out and what it connects to.

**Writing rules (the human's, binding on every file below).**
- State exactly what the thing does, in as few words as possible. Prefer a literal description to a metaphor.
- No marketing phrases and no slop forms: "just one X", "one command", "all in one", "not this but that" contrasts, "seamless", "powerful", "simply", a "Why use it" pitch, rhetorical questions, a closing summary that repeats the text.
- Every statement is checked against the code or a command's `--help` before it is written. A statement that cannot be checked is left out.
- Words come from `GLOSSARY.md`; `bash hooks/glossary.test.sh` passes.
- A README is for a person. Rules for agents stay in the `AGENTS.md` files, and a README links to them and never copies them.

**Files.** (The human chose: add the five missing READMEs; move how-to text and delete old migration notes; rewrite the three overview documents; a parts-and-connections diagram as the main view.)

| File | Action |
|---|---|
| `README.md` | Rewrite. Sections: what forge and muster deliver; the parts diagram (below); a table of parts (part, folder, what it does, what it needs); the loop as a second small diagram (brainstorm, plan, build, review-branch; start, debug, pause beside it); Full access and Sandboxed in one short section; install in three lines with a link; a map of the documents; licence. |
| `docs/install.md` | New. Takes from the root README: the installer, the per-harness commands, "New machine", "Update this machine" with the launcher wrapper, `forge restart`, the omp upgrade steps, web Home setup, Herdr mod setup, Show's `--watch`, the OpenMausBot skill install. |
| deleted text | "Coming from tally ≤ 0.2.x", "Upgrading from the old docked Home", "To restore the old docked Home", "Old plans in other repos" (and `prompts/clean-up-plans.md` if nothing else links to it). They describe versions that are gone. |
| `engine/README.md` | Rewrite: what muster does, a diagram of one run (request, plan, sandboxed roles, review, the person's decisions, merge, release), its parts (runs and records, decisions, roles and the sandbox, pipeline, multiplexer adapters, agent inbox, relay and serve), how a surface uses it. Install and development commands stay, shortened. "Why use it" goes. |
| `multiplexers/README.md` | Keep its Detect section word for word (the skills execute it). Add above it: what an adapter file is for, a diagram (skill → Detect → adapter file → the multiplexer's commands → worktree and agent; the child's report back through `harness.py`), and a table of the five adapters. |
| `skills/README.md` (or `docs/skills.md`, if pi or another harness would load a Markdown file at the root of `skills/` as a skill; the plan checks this first) | New: the skills, what each takes and leaves behind (design file, plan file, draft pull request, issues), a diagram of the loop with its files, how a skill picks a multiplexer, the copies from `engine/`. |
| `hooks/README.md` | New, covering `hooks/` and `pi/extensions/`: what runs at session start, which events go to the engine and when, the routing block, the inbox reader, the show tool's registration. A diagram: harness event → hook or extension → `muster track` / `muster hook`; inbox file → reader → the session. |
| `home/README.md` | New: what web Home shows and which actions it has, a diagram (browser ↔ `server.js` ↔ loader → `muster status --json`, `gh`, git, the multiplexer; actions → `muster` commands), how to run and test it. |
| `show/README.md` | New, covering `show/` and `herdr/mods/`: the show tool's blocks, a diagram (tool call → `show.mjs` → page → terminal-browser pane; choice or confirm → picker → the session; `forge-show` and `forge-open` mods), requirements, tests. |
| `engine/prompts/README.md` | Check each statement against the files; correct; no restructure. |
| `docs/muster/architecture.md`, `docs/muster/design.md`, `docs/surfaces.md` | Full rewrite under the same rules, one Mermaid diagram each (architecture: modules and the two processes; design: the trust boundaries, who can do what; surfaces: a surface, the commands it calls, the engine). The Surface API table in `surfaces.md` keeps every row, checked against `muster --help`. |
| `docs/muster/setup.md`, `docs/muster/reference.md` | Not rewritten. Links to moved or renamed sections are corrected. |
| `AGENTS.md` | One line: each component folder has a README for people; facts for agents stay in `AGENTS.md`. |

**Every README has the same order:** what it is (two or three sentences), the diagram, the parts, what it connects to, how to run or test it, links. A Mermaid diagram is a fenced `mermaid` block, so GitHub draws it. Each arrow has a label that says what goes across it (a command, a hook event, an inbox file).

**Diagram rules (the human asked for visual simplicity; a diagram must read well as GitHub draws it).** At most 9 nodes and 10 arrows. At most one `subgraph`, never nested. An arrow label has at most three words; an arrow whose meaning is plain has none. A node label has at most two short lines. Detail that does not fit goes in the table under the diagram or in a component's own diagram. The root diagram shows only the main path; git, GitHub's CI, the relay, the show pane and the agent inbox appear in the component diagrams.

**Root diagram, approved shape** (the writer may correct a label that the code contradicts, and says so in the pull request):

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

**Checks.** Each diagram is drawn once with the Mermaid version GitHub uses before the pull request is opened, and a picture of it is in the pull request. Every relative link in the changed files resolves. `bash hooks/glossary.test.sh`, `bash hooks/multiplexers.test.sh` (it reads `multiplexers/README.md`) and `bash hooks/standards.test.sh` pass. A reviewer with none of this context reads the root README and answers three questions (what do forge and muster deliver, what does each part do, how does a message reach a running agent); a wrong answer is a defect.

## Cut and why

- **A test that greps for marketing phrases.** The phrases change faster than a list; the reviewers and the human's read are the check.
- **A README in every folder (`scripts/`, `pi/`, `openmausbot/`, `prompts/`, `dev_scripts/`).** `pi/extensions/` is described with `hooks/`, and the others are named in the root table.
- **A rewrite of `docs/muster/setup.md` and `reference.md`.** They are a manual of commands and were corrected today.
- **Changes to `GLOSSARY.md`, `docs/learnings.md` or any decision file.** They are records, not overviews.
- **Any change to code or to behaviour.**

## Open questions

None.

## Deviations

- T1 commit af0e7369, ea707b1c — deviation: the README has a table row for messages to a running agent (the design asks for it, the plan does not); the ACP relay is named as a multiplexer that has no panes — not fixed: none
- T2 commit f3b68339 and its review fix — deviation: the parts table has a Release row; "ad-hoc run" is "from a written request", a glossary word — not fixed: none
- T3 commit 4c0f593e and its review fix — deviation: none — not fixed: none
- T4 commit 80be4496 and its review fix — deviation: none (skills/README.md is safe: pi skips a root file with no description, omp loads only SKILL.md) — not fixed: none
- T5 commit 30eac99b and its review fix — deviation: none — not fixed: none
- T6 commit e51692ad and its review fix — deviation: architecture.md has a table of pipeline steps; design.md gives five reasons that the old file did not have — not fixed: none
- T7 commit dfd5662a, dab77b5a and the review fix — deviation: long cells of the Surface API table moved to lists under it; stale facts corrected beyond the prose — not fixed: none
- T8 commit aa24609b and the diagram fixes — deviation: the prompts README had no row for role-orchestrator.md (added); the skills and multiplexers diagrams are shorter than the plan describes; the show diagram used a word that Mermaid reserves — not fixed: none
- review commit 640a3709 — deviation: the documents now say what cleanup does not save, what a login on Home's allow list can do, and that an origin is a label in Full access — not fixed: https://github.com/jasonrr/forge/issues/839 (the show picker types with `hc send`, which `AGENTS.md` does not list as an exception)

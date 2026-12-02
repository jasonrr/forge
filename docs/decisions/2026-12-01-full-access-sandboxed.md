# One question and two answers everywhere: Full access or Sandboxed

## Problem

Home's Start work window asks "Where does it work?" with the answers **Full access** and **Sandboxed** (`docs/decisions/2026-12-01-decide-together.md`, shipped in v0.19.0). The skills still ask "How do you want to hand this over?" with the answers "Work on it together" and "Hand it off". A person sees two names for one choice. Jason, 2026-12-01: "Home/ screen new screen and skills should say it."

## Chosen approach

Everywhere a person reads the question or names one of its answers, use the window's words:

- The question is **Where does it work?**
- **Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.
- **Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave, and messages you when it has a question and when the work is ready to look at. Each step is tested and checked by a second agent before the next one starts.

(Home's window keeps its own shorter sentences and "in a tab here".)

"Full access" and "Sandboxed" are names of answers, always written with a capital and never as a verb phrase. A sentence that tells an agent what to do says "go on in this conversation (**Full access**)", not "go on with full access": the second reads as a permission the agent gives itself. How much the agent asks is the level's job (ask, auto, yolo), so the Full access sentence does not say "it asks you as it goes".

Places, from a scan of main before v0.19.0 (find each again with `grep -rn`; line numbers moved):

- The "Handing off" section of `skills/brainstorm`, `skills/plan`, `skills/debug` and `skills/start` (four identical copies; `herdr/mods/forge/contract.test.js` pins that they are identical and pins the words), and each sentence in those four skills that names an answer ("or the answer is **Work on it together**", "For **Hand it off**:", "offer to work on it together").
- `skills/setup/SKILL.md` section 3b.
- `engine/skills/coordinate/SKILL.md` (the source; copy it to `skills/coordinate/SKILL.md` again, `bash hooks/standards.test.sh` checks it): the question, the two answers, the line that tells a coordinator which words to say to the human, and each sentence that names an answer.
- `openmausbot/forge-muster/SKILL.md`: the line that lists the words the operator reads.
- `herdr/mods/forge`: any message or label that still names an old answer, in Home's main screen as well as the Start window.
- `docs/surfaces.md`, and `engine/tests/test_surfaces_doc.py`, which pins the old words and bans "sandboxed" in that file.
- The word "sandboxed" comes off the banned list of each test where a changed file would now fail it (`engine/tests/test_surfaces_doc.py`, `engine/tests/test_cli.py`, `engine/tests/test_prompts.py`, `engine/tests/test_config.py`, `show/skill.test.mjs`: change only the ones that a changed file is checked by, and say which were left). The other banned words stay banned.

Tests that pin the old words are changed to pin the new ones. The engine suite runs for this change (`bash scripts/test-engine.sh`), because files under `engine/` change.

## Cut and why

- **The file values `build-with: together` and `build-with: handed-off` stay.** A new value would break each repository that has the old one. Skills and Home map `handed-off` to Sandboxed and anything else to Full access.
- **The verb "hand off" stays** in sentences such as "Handed off on branch X", in `muster launch` help, in flags (`--hand-off`) and in section headings that describe the act. Only the question and the names of its two answers change.
- **"Shut in" stays** in prose that tells what a sandboxed agent cannot do, and in the role prompts under `engine/prompts/`. It is not the name of an answer.
- **Old decision records are not rewritten.**

## Open questions

None.

## Deviations
- T1 commit d7d928e — deviation: none — parked: none
- T2 commit 8e0c495 — deviation: none — parked: none
- T3 commit 3988b6c — deviation: none — parked: none
- T4 commit 697a3a5 — deviation: none — parked: none

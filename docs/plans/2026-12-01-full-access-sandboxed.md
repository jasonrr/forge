# Full access or Sandboxed everywhere

Goal: everywhere a person reads the question or names one of its answers, the skills, the coordinator, the bot skill, the surface contract and the README use Home's words: **Where does it work?**, **Full access** and **Sandboxed**.

**Design:** `docs/decisions/2026-12-01-full-access-sandboxed.md`

**Branch:** `chore/full-access-sandboxed`

**Verify the whole feature:** `bash hooks/session-start.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js && node --test herdr/mods/forge/contract.test.js && node --test show/*.test.mjs && bash scripts/test-engine.sh`

The engine suite runs for this branch: files under `engine/` change. If `bash scripts/test-engine.sh` exits 1 for want of a Python with pytest, run `cd engine && uv sync` first, then run it again from the worktree root.

/forge:build creates nothing: no branch, no worktree. The builder is dispatched into a worktree already on `chore/full-access-sandboxed`, and works there.

"Full access" and "Sandboxed" are names of answers: always capitalised, never a verb phrase. A sentence that tells an agent what to do says "go on in this conversation (**Full access**)", never "go on with full access".

Followed: `docs/decisions/2026-12-01-decide-together.md` (Home's `WHERE`/`WAYS` wording and its bans, `herdr/mods/forge/model.js`), `docs/decisions/2026-11-29-symlink-proof.md` (`skills/coordinate/SKILL.md` is a copy of `engine/skills/coordinate/SKILL.md`: edit the source, then `cp`). Each edit is an exact-text replacement: check a current text with `grep -F -c` before you replace it; it must occur once in the file named (in Task 1's Handing off group, once in each of the four files).

## Task 1
**The four Handing off sections and their skills say Where does it work?, Full access and Sandboxed**

- **Exists because:** the skills still ask "How do you want to hand this over?" while Home asks "Where does it work?": one choice with two names.
- **Model:** haiku
- **Files:** `skills/brainstorm/SKILL.md`, `skills/plan/SKILL.md`, `skills/debug/SKILL.md`, `skills/start/SKILL.md`, `herdr/mods/forge/contract.test.js`
- **Interfaces:** The four **Handing off** sections stay byte-identical (`contract.test.js` `handing()` compares them). The `build-with:` values `together` and `handed-off` and the `--hand-off` flag do not change. Task 2 extends the `OLD_ANSWERS` test this task adds.

### Steps, test first

**Test first: `herdr/mods/forge/contract.test.js`**

1. In `herdr/mods/forge/contract.test.js`, replace this text:

```text
    "How do you want to hand this over?",
    "**Work on it together.** It works in the conversation you are in. You see what it does and it asks you as it goes. If you stop, it stops.",
    "**Hand it off.** It works by itself and carries on when you leave. It messages you when it has a question and when the work is ready to look at. It is shut in with a copy of the code and nothing else: it cannot go online and cannot send anything out. Each step is tested and checked by a second agent before the next one starts.",
```

with:

```text
    "Where does it work?",
    "**Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.",
    "**Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave, and messages you when it has a question and when the work is ready to look at. Each step is tested and checked by a second agent before the next one starts.",
```

2. In `herdr/mods/forge/contract.test.js`, replace this text:

```text
  assert.ok(first.includes("use the first free `<branch>-2` to `-9`"));
});
```

with:

```text
  assert.ok(first.includes("use the first free `<branch>-2` to `-9`"));
});

// full-access-sandboxed: the skills name the question and its answers as Home's Start window does.
const OLD_ANSWERS = /How do you want to hand this over|work(ing)? on it together|\*\*Hand it off[.*:]|(picks|offer) "Hand it off"|hand-over question/i;
const LOWER = /full access/; // case-sensitive: "Full access" is the name of an answer, never a verb phrase
test("full-access-sandboxed: no skill names the old question or its old answers", () => {
  for (const name of HAND) for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(skill(name), rx, name);
});
```

Run `node --test herdr/mods/forge/contract.test.js`: it fails (the pins and the new test).

**The **Handing off** section: make each edit below in each of the four files `skills/brainstorm/SKILL.md`, `skills/plan/SKILL.md`, `skills/debug/SKILL.md` and `skills/start/SKILL.md` (each current text occurs once in each file)**

3. In each of the four files, replace this text:

```text
say in one line that nothing on this machine can take a hand-off now, then go on together.
```

with:

```text
say in one line that nothing on this machine can take a hand-off now, then go on in this conversation (**Full access**).
```

4. In each of the four files, replace this text:

```text
> How do you want to hand this over?
```

with:

```text
> Where does it work?
```

5. In each of the four files, replace this text:

```text
> - **Work on it together.** It works in the conversation you are in. You see what it does and it asks you as it goes. If you stop, it stops.
```

with:

```text
> - **Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.
```

6. In each of the four files, replace this text:

```text
> - **Hand it off.** It works by itself and carries on when you leave. It messages you when it has a question and when the work is ready to look at. It is shut in with a copy of the code and nothing else: it cannot go online and cannot send anything out. Each step is tested and checked by a second agent before the next one starts.
```

with:

```text
> - **Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave, and messages you when it has a question and when the work is ready to look at. Each step is tested and checked by a second agent before the next one starts.
```

7. In each of the four files, replace this text:

```text
prints `build-with: together` or `build-with: handed-off`. No such line means `together`.
```

with:

```text
prints `build-with: together` or `build-with: handed-off`. `build-with: handed-off` names **Sandboxed**. Anything else, or no such line, names **Full access**.
```

8. In each of the four files, replace this text:

```text
the human already chose **Hand it off**. At `auto` or `yolo`, ask nothing either: take the answer listed first and say so in one line, such as "Working on it together (the level is auto)."
```

with:

```text
the human already chose **Sandboxed**. At `auto` or `yolo`, ask nothing either: take the answer listed first and say so in one line, such as: Took the answer "Full access" (the level is auto). Or: Took the answer "Sandboxed" (the level is auto).
```

9. In each of the four files, replace this text:

```text
**Work on it together:** go on as the step that sent you here says.
```

with:

```text
**Full access:** go on as the step that sent you here says.
```

10. In each of the four files, replace this text:

```text
**Hand it off:** if both commands in the check exited 0,
```

with:

```text
**Sandboxed:** if both commands in the check exited 0,
```

11. In each of the four files, replace this text:

```text
Tell the human what it said and offer to work on it together.
```

with:

```text
Tell the human what it said and offer to go on in this conversation (**Full access**) instead.
```

**Sentences outside that section that name an answer**

12. In `skills/brainstorm/SKILL.md`, replace this text:

```text
or the answer is **Work on it together**, offer /forge:plan. For **Hand it off**:
```

with:

```text
or the answer is **Full access**, offer /forge:plan. For **Sandboxed**:
```

13. In `skills/plan/SKILL.md`, replace this text:

```text
or the answer is **Work on it together**, go on with the bullets below, unchanged. In herdr or the desktop app, put the hand-over question first in the same prompt as the two questions below, so there is still one round trip, and ignore the other two answers when the answer is **Hand it off**.
```

with:

```text
or the answer is **Full access**, go on with the bullets below, unchanged. In herdr or the desktop app, put **Where does it work?** first in the same prompt as the two questions below, so there is still one round trip, and ignore the other two answers when the answer is **Sandboxed**.
```

14. In `skills/plan/SKILL.md`, replace this text:

```text
is taken, ask the hand-over question alone. Outside herdr it is the only question. For **Hand it off**:
```

with:

```text
is taken, ask **Where does it work?** alone. Outside herdr it is the only question. For **Sandboxed**:
```

15. In `skills/debug/SKILL.md`, replace this text:

```text
or the answer is **Work on it together**, work on it here.
```

with:

```text
or the answer is **Full access**, work on it here.
```

16. In `skills/debug/SKILL.md`, replace this text:

```text
For **Hand it off**:
```

with:

```text
For **Sandboxed**:
```

17. In `skills/start/SKILL.md`, replace this text:

```text
already answered "How do you want to hand this over?" with **Hand it off**.
```

with:

```text
already answered "Where does it work?" with **Sandboxed**.
```

18. In `skills/start/SKILL.md`, replace this text:

```text
A shelved track is resumed together:
```

with:

```text
A shelved track is resumed in a conversation (Full access):
```

19. In `skills/start/SKILL.md`, replace this text:

```text
If a launch then fails and the human wants to work on it together,
```

with:

```text
If a launch then fails and the human wants it done in a conversation (Full access),
```

20. In `skills/start/SKILL.md`, replace this text:

```text
or the answer is **Work on it together**, go on with the next sub-bullet. For **Hand it off**:
```

with:

```text
or the answer is **Full access**, go on with the next sub-bullet. For **Sandboxed**:
```

**Lower-case "full access" in the Codex dispatch sentences (it names Codex's own sandbox switch, not an answer)**

21. In `skills/plan/SKILL.md`, replace this text:

```text
the bypass gives the builder full access (Codex's default sandbox blocks `gh` and commits in a worktree)
```

with:

```text
the bypass turns off Codex's own sandbox (it blocks `gh` and commits in a worktree)
```

22. In `skills/plan/SKILL.md`, replace this text:

```text
`-- --dangerously-bypass-approvals-and-sandbox` (full access, as in the desktop app)
```

with:

```text
`-- --dangerously-bypass-approvals-and-sandbox` (Codex's own sandbox off, as in the desktop app)
```

23. In `skills/start/SKILL.md`, replace this text:

```text
(full access, as the Start work button gives it:
```

with:

```text
(Codex's own sandbox off, as the Start work button gives it:
```

24. In `skills/start/SKILL.md`, replace this text:

```text
(full access, as in the desktop app)
```

with:

```text
(Codex's own sandbox off, as in the desktop app)
```

**Verify:** `node --test herdr/mods/forge/contract.test.js`

## Task 2
**Setup and the routing block name the same question and answers**

- **Exists because:** /forge:setup asks which answer to offer first in the old words, and the routing block tells `auto` to take the answer to the old question.
- **Model:** haiku
- **Files:** `skills/setup/SKILL.md`, `hooks/routing.md`, `herdr/mods/forge/contract.test.js`
- **Interfaces:** Takes the `OLD_ANSWERS` test Task 1 added to `contract.test.js`. `hooks/session-start.test.sh` and `pi/extensions/routing.ts` read `hooks/routing.md` whole and pin none of the changed words. The line setup writes stays `build-with: together` or `build-with: handed-off` (contract.test.js pins it).

### Steps, test first

**Test first: `herdr/mods/forge/contract.test.js`**

1. In `herdr/mods/forge/contract.test.js`, replace this text:

```text
  for (const name of HAND) for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(skill(name), rx, name);
});
```

with:

```text
  for (const name of [...HAND, "setup"]) for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(skill(name), rx, name);
  const routing = readFileSync(new URL("../../../hooks/routing.md", import.meta.url), "utf8");
  for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(routing, rx, "hooks/routing.md");
  assert.ok(routing.includes('the answer to "Where does it work?" that the `build-with:` line names'), "hooks/routing.md");
  assert.ok(skill("setup").includes('when a skill asks "Where does it work?": **Full access** (the default) or **Sandboxed**'));
});
```

Run `node --test herdr/mods/forge/contract.test.js`: it fails.

**The files**

2. In `skills/setup/SKILL.md`, replace this text:

```text
when a skill asks "How do you want to hand this over?": **Work on it together** (the default) or **Hand it off**.
```

with:

```text
when a skill asks "Where does it work?": **Full access** (the default) or **Sandboxed**.
```

3. In `skills/setup/SKILL.md`, replace this text:

```text
Write the answer as the exact line `build-with: together` or `build-with: handed-off`.
```

with:

```text
Write the answer as the exact line `build-with: together` or `build-with: handed-off`: **Full access** is `together`, **Sandboxed** is `handed-off`.
```

4. In `skills/setup/SKILL.md`, replace this text:

```text
the level also holds for work done together in a session.
```

with:

```text
the level also holds for work done in a session (Full access).
```

5. In `hooks/routing.md`, replace this text:

```text
the `build-with:` answer to "How do you want to hand this over?" (no line: together),
```

with:

```text
the answer to "Where does it work?" that the `build-with:` line names (`build-with: handed-off` names the answer Sandboxed; any other line, or none, names the answer Full access),
```

**Verify:** `node --test herdr/mods/forge/contract.test.js`

## Task 3
**The coordinator and the bot say Full access and Sandboxed**

- **Exists because:** the coordinator asks the old question in the old words and tells itself to say "work on it together" and "hand it off"; the bot skill lists "hand it off" as a word its operator reads.
- **Model:** haiku
- **Files:** `engine/skills/coordinate/SKILL.md` (the source), `skills/coordinate/SKILL.md` (a byte copy, checked by `bash hooks/standards.test.sh`), `openmausbot/forge-muster/SKILL.md`, `engine/tests/test_cli.py`, `show/skill.test.mjs`, `herdr/mods/forge/contract.test.js`
- **Interfaces:** Edit only the source under `engine/`, then copy it (AGENTS.md: the copies under `skills/` are copies of files under `engine/`). The section heading `## Hand it off` and the sentence that points to it (`as "Hand it off" says`) stay: they name the act, not an answer. "shut in" stays in prose. Takes the `OLD_ANSWERS` test Tasks 1 and 2 built.

### Steps, test first

**Tests first**

1. In `herdr/mods/forge/contract.test.js`, replace this text:

```text
  for (const name of [...HAND, "setup"]) for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(skill(name), rx, name);
```

with:

```text
  for (const name of [...HAND, "setup", "coordinate"]) for (const rx of [OLD_ANSWERS, LOWER]) assert.doesNotMatch(skill(name), rx, name);
  assert.ok(skill("coordinate").includes('Offer "Full access" only when you are a session that can build in that checkout with forge\'s skills.'), "coordinate keeps the guard");
```

2. In `engine/tests/test_cli.py`, replace this text:

```text
    assert not re.search(r"\b(supervised|walled|grade|sandboxed|ad[ -]hoc)\b", text, re.I)
```

with:

```text
    for words in ("Where does it work?", "**Full access.**", "**Sandboxed.**"):
        assert words in text, f"coordinate lacks {words!r}"
    assert "How do you want to hand this over?" not in text
    assert not re.search(r"\b(supervised|walled|grade|ad[ -]hoc)\b", text, re.I)
```

3. In `show/skill.test.mjs`, replace this text:

```text
'--role', 'every 5 minutes']) {
```

with:

```text
'--role', 'every 5 minutes', '"Sandboxed", "handed off"']) {
```

4. In `show/skill.test.mjs`, replace this text:

```text
'prompts/standards', 'muster wait']) {
```

with:

```text
'prompts/standards', 'muster wait', '"hand it off"']) {
```

5. In `show/skill.test.mjs`, replace this text:

```text
  assert.doesNotMatch(skill, /\b(supervised|walled|grade|sandboxed|ad[ -]hoc)\b/i)
```

with:

```text
  assert.doesNotMatch(skill, /\b(supervised|walled|grade|ad[ -]hoc)\b/i)
```

Run the Verify command below: it fails.

**The coordinator, in `engine/skills/coordinate/SKILL.md` only**

6. In `engine/skills/coordinate/SKILL.md`, replace this text:

```text
say "work on it together" and "hand it off", and say handed-off work is "shut in".
```

with:

```text
call the two answers "Full access" and "Sandboxed", and say handed-off work is "shut in".
```

7. In `engine/skills/coordinate/SKILL.md`, replace this text:

```text
> How do you want to hand this over?
```

with:

```text
> Where does it work?
```

8. In `engine/skills/coordinate/SKILL.md`, replace this text:

```text
> - **Work on it together.** It works in the conversation you are in. You see what it does and it asks you as it goes. If you stop, it stops.
```

with:

```text
> - **Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.
```

9. In `engine/skills/coordinate/SKILL.md`, replace this text:

```text
> - **Hand it off.** It works by itself and carries on when you leave. It messages you when it has a question and when the work is ready to look at. It is shut in with a copy of the code and nothing else: it cannot go online and cannot send anything out. Each step is tested and checked by a second agent before the next one starts.
```

with:

```text
> - **Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave, and messages you when it has a question and when the work is ready to look at. Each step is tested and checked by a second agent before the next one starts.
```

10. In `engine/skills/coordinate/SKILL.md`, replace this text:

```text
Offer "Work on it together" only when you are a session
```

with:

```text
Offer "Full access" only when you are a session
```

11. In `engine/skills/coordinate/SKILL.md`, replace this text:

```text
say the design is ready and offer "Hand it off" alone.
```

with:

```text
say the design is ready and offer "Sandboxed" alone.
```

12. In `engine/skills/coordinate/SKILL.md`, replace this text:

```text
Only when the human asks for it, or picks "Hand it off" above.
```

with:

```text
Only when the human asks for it, or picks "Sandboxed" above.
```

13. In `engine/skills/coordinate/SKILL.md`, replace this text:

```text
When the human has approved the design and picks "Hand it off", run
```

with:

```text
When the human has approved the design and picks "Sandboxed", run
```

Then copy it: `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.

**The bot**

14. In `openmausbot/forge-muster/SKILL.md`, replace this text:

```text
What your operator reads from you says "hand it off", "handed off",
```

with:

```text
What your operator reads from you says "Sandboxed", "handed off",
```

**Verify:** `bash hooks/standards.test.sh && node --test herdr/mods/forge/contract.test.js && node --test show/skill.test.mjs && bash scripts/test-engine.sh tests/test_cli.py`

## Task 4
**The surface contract, the README and Home's comments use the same words**

- **Exists because:** `docs/surfaces.md` tells every surface the old question and answers, and `engine/tests/test_surfaces_doc.py` pins them and bans "sandboxed" there.
- **Model:** haiku
- **Files:** `docs/surfaces.md`, `engine/tests/test_surfaces_doc.py`, `README.md`, `herdr/mods/forge/model.js` (one comment), `herdr/mods/forge/main.js` (three comments), `herdr/mods/forge/contract.test.js`
- **Interfaces:** Home's labels and sentences (`WHERE`, `WAYS` in `model.js`) already say "Where does it work?", "Full access" and "Sandboxed" and do not change; only comments that say the skills use other words change. Takes the `contract.test.js` test Task 3 left (the coordinator guard line is its anchor). `model.test.js` bans no word this task adds.

### Steps, test first

**Test first**

1. In `engine/tests/test_surfaces_doc.py`, replace this text:

```text
    for words in ("How do you want to hand this over?", "Work on it together", "Hand it off", '"locked_in"', "not locked in"):
        assert words in text, f"docs/surfaces.md lacks {words!r}"
    old = re.findall(r"\b(supervised|walled|grade|sandboxed|ad[ -]hoc|muster tier)\b", text, re.I)
```

with:

```text
    for words in ("Where does it work?", "**Full access.**", "**Sandboxed.**", '"locked_in"', "not locked in"):
        assert words in text, f"docs/surfaces.md lacks {words!r}"
    for words in ("How do you want to hand this over?", "Work on it together", "**Hand it off.**"):
        assert words not in text, f"docs/surfaces.md still says {words!r}"
    old = re.findall(r"\b(supervised|walled|grade|ad[ -]hoc|muster tier)\b", text, re.I)
```

2. In `herdr/mods/forge/contract.test.js`, replace this text:

```text
  assert.ok(skill("coordinate").includes('Offer "Full access" only when you are a session that can build in that checkout with forge\'s skills.'), "coordinate keeps the guard");
```

with:

```text
  assert.ok(skill("coordinate").includes('Offer "Full access" only when you are a session that can build in that checkout with forge\'s skills.'), "coordinate keeps the guard");
  assert.doesNotMatch(readFileSync(new URL("../../../README.md", import.meta.url), "utf8"), /hand this over|hand the work over/i, "README.md");
```

Run `bash scripts/test-engine.sh tests/test_surfaces_doc.py` and `node --test herdr/mods/forge/contract.test.js`: both fail.

**The files**

3. In `docs/surfaces.md`, replace this text:

```text
The skills ask "How do you want to hand this over?", and it has two answers. Home's Start work window asks "Where does it work?" in its place, with its own two labels for the same answers, and then "How much may it decide without you?".

**Work on it together.**
It works in the conversation you are in. You see what it does and it asks you as it goes. If you stop, it stops.

**Hand it off.**
It works by itself and carries on when you leave. It messages you when it has a question and when the work is
ready to look at. It is shut in with a copy of the code and nothing else: it cannot go online and cannot send
anything out. Each step is tested and checked by a second agent before the next one starts.
```

with:

```text
The skills and Home's Start work window ask one question, "Where does it work?", with two answers. Home's window gives each answer a shorter sentence of its own, and then asks "How much may it decide without you?".

**Full access.**
It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.

**Sandboxed.**
It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on
when you leave, and messages you when it has a question and when the work is ready to look at. Each step is
tested and checked by a second agent before the next one starts.
```

4. In `docs/surfaces.md`, replace this text:

```text
Labels, options, cards and chat text say "handed off",
```

with:

```text
Labels, options, cards and chat text say "Full access", "Sandboxed", "handed off",
```

5. In `docs/surfaces.md`, replace this text:

```text
It can work on a task together with the person, or hand it off with `coordinate` when the engine is installed.
```

with:

```text
It can work on a task in the person's session (Full access), or hand it off (Sandboxed) with `coordinate` when the engine is installed.
```

6. In `README.md`, replace this text:

```text
**Start work** and a draft's button then ask how you want to hand the work over. Work on it together: an agent works in a tab and asks you as it goes, as before. Hand it off: it works by itself, shut in with a copy of the code, and messages you when it has a question or the work is ready.
```

with:

```text
**Start work** and a draft's button then ask "Where does it work?". Full access: an agent works in a tab with your tools and your logins, as before. Sandboxed: it has a copy of the code and nothing else, works by itself, and messages you when it has a question or the work is ready.
```

7. In `herdr/mods/forge/model.js`, replace this text:

```text
// Full access and Sandboxed are this window's own labels: the skills keep "Work on it together" and "Hand it off", and build-with: keeps its values.
```

with:

```text
// Full access and Sandboxed are the skills' answers too (docs/decisions/2026-12-01-full-access-sandboxed.md); build-with: keeps its values.
```

8. In `herdr/mods/forge/main.js`, replace this text:

```text
// A draft's button asks the hand-over question (in the Start dialog)
```

with:

```text
// A draft's button asks "Where does it work?" (in the Start dialog)
```

9. In `herdr/mods/forge/main.js`, replace this text:

```text
offer: "Hand it off" is drawn
```

with:

```text
offer: "Sandboxed" is drawn
```

10. In `herdr/mods/forge/main.js`, replace this text:

```text
with Hand it off picked
```

with:

```text
with Sandboxed picked
```

**Verify:** `bash scripts/test-engine.sh tests/test_surfaces_doc.py && node --test herdr/mods/forge/contract.test.js && node --test herdr/mods/forge/model.test.js`

## Not in this plan

- The `build-with: together` and `build-with: handed-off` values, the `--hand-off` flag, and the verb "hand off" ("Handed off on branch X", `muster launch` help, the headings `## Handing off`, `## Or hand it off` and `## Hand it off`) stay, as the design's "Cut and why" says. Skills and Home map `handed-off` to Sandboxed and anything else to Full access.
- "Shut in" stays in prose and in the role prompts under `engine/prompts/`. Old decision records are not rewritten.
- Home's labels and sentences in `herdr/mods/forge/model.js` and `main.js` already use the new words and keep their shorter sentences; only two comments change.
- Bans on "sandboxed" removed, each in a test that checks a file this plan makes contain the word: `engine/tests/test_surfaces_doc.py` (`docs/surfaces.md`), `engine/tests/test_cli.py` (`engine/skills/coordinate/SKILL.md`), `show/skill.test.mjs` (`openmausbot/forge-muster/SKILL.md`). `herdr/mods/forge/contract.test.js` and `model.test.js` dropped it in v0.19.0.
- Bans on "sandboxed" left: `engine/tests/test_prompts.py` (checks `engine/prompts/standards/*.md` and `role-*.md`, which this plan does not change) and `engine/tests/test_config.py` (checks a section of `docs/muster/setup.md`, which this plan does not change). Every other banned word stays banned.

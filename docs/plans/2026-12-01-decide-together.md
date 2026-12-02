# Plan: the ask, auto and yolo levels for work done together

**Design:** `docs/decisions/2026-12-01-decide-together.md`

**Branch:** `feat/decide-together`

**Goal:** work done in a session gets the same level a handed-off run has (`ask`, `auto`, `yolo`, the dev-loop file's `decide:` line, or `--decide` on /forge:start). The session-start hook says what the levels mean, each skill reads the level where it asks, /forge:setup asks for it, and Home's Start work window asks "Where does it work?" (Full access or Sandboxed) and "How much may it decide without you?" instead of asking for a file path.

**Verify (whole feature):** `bash hooks/session-start.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js && node --test herdr/mods/forge/contract.test.js && node --experimental-strip-types --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))'`

No change under `engine/`: `muster launch` already takes `--decide {ask,auto,yolo}` and `--agent {claude,codex,pi,omp}` (checked with `muster launch --help` on 2026-12-01), so the engine suite is skipped in the full run.

## Research and patterns followed

- `docs/decisions/2026-12-01-orchestrator.md` point 5: the level names and the `decide:` line; absent is `ask`. Home already reads it with `decideOf` (`herdr/mods/forge/model.js`) and passes `--decide` from `handOffArgv`.
- The skills read `build-with:` and `builder-model:` with `grep '^key:'` on the dev-loop file; the level is read the same way (`grep '^decide:'`), falling back to the main checkout's copy because a fresh worktree lacks the gitignored file (build and review-branch copy it in with their seed one-liner).
- `hooks/session-start.sh` and `pi/extensions/routing.ts` mirror each other, and `hooks/session-start.test.sh` checks both on the same temp repos; the level line follows that pattern. The test asserts the block never says `tally`, so the new routing.md paragraph names only `.claude/dev-loop.md`.
- **Copies that must stay identical.** `hooks/standards.test.sh` checks only the `standard.md`/`review-standard.md` files and `skills/coordinate/` against `engine/`; this plan edits none of those, so no `engine/` source changes. The four `## Handing off` sections of `skills/start`, `skills/brainstorm`, `skills/plan` and `skills/debug` SKILL.md are byte-identical and `herdr/mods/forge/contract.test.js` ("the four skills hold one identical Handing off section") fails if they differ, so Task 2 makes the same edits in all four. SKILL.md files are edited in place.
- `contract.test.js` also bans the words supervised, walled, grade, sandboxed, ad hoc in skills; `model.test.js` bans ad hoc, supervised, walled, sandboxed, grade(s) in `model.js`, `main.js` and `ui.js`. Jason took "sandboxed" off both lists (design item 4): Task 2 and Task 6 remove only that word, and the other words stay retired; no new text uses them. The skills keep "shut in". `engine/tests/test_surfaces_doc.py` still bans "sandboxed" in `docs/surfaces.md`, so Task 8 does not use the word there.
- **The level rules are written once.** The order the level is read in is one sentence, identical in the four Handing off sections, in build, in review-branch and in `hooks/routing.md`; Task 3's test checks that. The yolo merge conditions live only in review-branch's gate, and the hook paragraph points there.
- Home's start already opens agent tabs through `openAgent(path, { skill, args })` and `taskFor` (model.js); Sandboxed from an issue or a brief reuses that, in the main checkout, as `designStart` does for a design-needed row. Learnings followed: "one entry verb" (forge-home: every start goes through /forge:start), "/forge:plan is the only skill that moves main-checkout drafts" (the draft row still launches from its file), "a ruling must be in the reviewer's brief" and "paste the failing output before production code" (orchestrator, PR #173).
- Every `gh` flag used was checked against `--help`: `gh pr ready`, `gh pr merge --squash --match-head-commit SHA`, `gh pr view --json statusCheckRollup`. The jq filter in Task 3 was run against PR #173 (prints 0) and a sample with an in-progress, a pending and a failed check (prints 3). No `hc`, `herdr` or `herdr-app` flag is added.

## Task 1
**The hook paragraph and the level line (Claude hook and pi extension)**

**Exists because:** without it a session in a repo at `auto` or `yolo` is never told what the level means or that it is set; the paragraph is the one place that states what is never decided without the human.

**Model:** sonnet

**Files:** `hooks/routing.md`, `hooks/session-start.sh`, `pi/extensions/routing.ts`, `hooks/session-start.test.sh`.

**Interfaces:** `pi/extensions/routing.ts` gains the export `levelLine(cwd: string): string` (the line `This repository's level is auto.` or `... yolo.`, else `""`); `routingEnabled(cwd)` keeps its signature. The hook adds the same line after `</dev-loop>`, only while `routing: on`.

**Steps, test first.** Make every edit as an exact-string replacement of the quoted text (copy it byte for byte; the quoted blocks are the file's own text, without the fence lines). Run the task's Verify line first and paste its failing output in your report before you edit any production file.

1. In `hooks/session-start.test.sh`, replace this text (it appears exactly once):

```text
node --experimental-strip-types --no-warnings --input-type=module -e '
const { routingEnabled } = await import(process.argv[1]);
```

with:

```text
# The level line (docs/decisions/2026-12-01-decide-together.md): after the block, only for decide: auto or yolo, only while routing is on.
mkdir -p "$t/auto/.claude" "$t/yolo/.claude" "$t/bad/.claude" "$t/offauto/.claude"
printf 'routing: on\ndecide: auto\n' > "$t/auto/.claude/dev-loop.md"
printf 'routing: on\ndecide: yolo\n' > "$t/yolo/.claude/dev-loop.md"
printf 'routing: on\ndecide: always\n' > "$t/bad/.claude/dev-loop.md"
printf 'routing: off\ndecide: auto\n' > "$t/offauto/.claude/dev-loop.md"
run "$t/auto" | jq -e '.hookSpecificOutput.additionalContext | test("</dev-loop>\nThis repository.s level is auto[.]\n$")' >/dev/null
run "$t/yolo" | jq -e '.hookSpecificOutput.additionalContext | test("</dev-loop>\nThis repository.s level is yolo[.]\n$")' >/dev/null
run "$t/bad" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>") and (test("This repository.s level") | not)' >/dev/null
run "$t/new" | jq -e '.hookSpecificOutput.additionalContext | test("This repository.s level") | not' >/dev/null
[ -z "$(run "$t/offauto")" ]
node --experimental-strip-types --no-warnings --input-type=module -e '
const { routingEnabled, levelLine } = await import(process.argv[1]);
const lv = ["auto", "yolo", "bad", "new"].map((d) => levelLine(`${process.argv[2]}/${d}`));
if (lv.join("|") !== "This repository\x27s level is auto.|This repository\x27s level is yolo.||") throw new Error(`routing.ts level line disagrees with hook: ${lv}`);
```

Run `bash hooks/session-start.test.sh`: it fails (no level line; `levelLine` is not exported).

2. In `hooks/routing.md`, replace this text (it appears exactly once; whole lines):

```text
Trivial one-file changes and pure questions are exempt. When this rule triggers a skill, say so in one line.
```

with:

```text
Trivial one-file changes and pure questions are exempt. When this rule triggers a skill, say so in one line.
How much you decide without the human is the level: ask, auto or yolo. The dev-loop file (`.claude/dev-loop.md`) can set it with its `decide:` line. The level is the first of these: a level the human said in this conversation; `--decide <level>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `decide: <level>` in your brief, which counts as the human's words; the first line of the dev-loop file here that is exactly `decide: ask`, `decide: auto` or `decide: yolo` (`grep -m1 -xE 'decide: (ask|auto|yolo)'`); that same line in the main checkout's dev-loop file when there is no dev-loop file here. Anything else, or nothing, is `ask`. At ask, ask each question as the skill says. At auto, take the usual answer to a small question and say what you took in one line: the `build-with:` answer to "How do you want to hand this over?" (no line: together), Dispatch with the `builder-model:` default, a plan file when you found exactly one. Then mark the finished pull request ready and stop: the merge is the human's. At yolo, do the same, except that the merge follows /forge:review-branch's gate. At every level, never decide these without the human: approval of a design; a change the plan does not name; the stop after three failed fixes; anything that deletes work or cannot be undone; a question no skill names.
```

3. In `hooks/session-start.sh`, replace this text (it appears exactly once):

```text
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$ctx"
```

with:

```text
# The repo's level (docs/decisions/2026-12-01-decide-together.md): one line after the block, only for auto or yolo.
level="$(grep -m1 -E '^decide: (ask|auto|yolo)$' "$cfg" 2>/dev/null || true)"; level="${level#decide: }"
case "$level" in auto|yolo) ctx="${ctx}This repository's level is ${level}.\\n" ;; esac
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$ctx"
```

4. In `pi/extensions/routing.ts`, replace this text (it appears exactly once; whole lines):

```text
// Mirrors hooks/session-start.sh: look in cwd first, then its git toplevel; in each,
// .claude/dev-loop.md then the older .claude/tally-dev-loop.md. The first that is a
// regular file (`[ -f ]`) decides alone — an unreadable one means off, never a
// fall-through. A `routing: on` line, exact (no CRLF).
export function routingEnabled(cwd: string): boolean {
  for (const dir of [cwd, gitToplevel(cwd)]) {
    if (!dir) continue;
    for (const name of ["dev-loop.md", "tally-dev-loop.md"]) {
      const p = join(dir, ".claude", name);
      if (!isFile(p)) continue;
      try {
        return readFileSync(p, "utf8").split("\n").some((line) => line === "routing: on");
      } catch {
        return false;
      }
    }
  }
  return false;
}

```

with:

```text
// Mirrors hooks/session-start.sh: look in cwd first, then its git toplevel; in each,
// .claude/dev-loop.md then the older .claude/tally-dev-loop.md. The first that is a
// regular file (`[ -f ]`) decides alone — an unreadable one means off, never a
// fall-through. null: no such file; "": it could not be read.
function devLoopText(cwd: string): string | null {
  for (const dir of [cwd, gitToplevel(cwd)]) {
    if (!dir) continue;
    for (const name of ["dev-loop.md", "tally-dev-loop.md"]) {
      const p = join(dir, ".claude", name);
      if (!isFile(p)) continue;
      try {
        return readFileSync(p, "utf8");
      } catch {
        return "";
      }
    }
  }
  return null;
}

// A `routing: on` line, exact (no CRLF).
export function routingEnabled(cwd: string): boolean {
  return (devLoopText(cwd) ?? "").split("\n").some((line) => line === "routing: on");
}

// The line the hook adds after the block (docs/decisions/2026-12-01-decide-together.md): the first exact
// `decide: ask|auto|yolo` line, named only when it is auto or yolo; "" otherwise.
export function levelLine(cwd: string): string {
  const level = (devLoopText(cwd) ?? "").split("\n").find((line) => /^decide: (ask|auto|yolo)$/.test(line))?.slice("decide: ".length);
  return level === "auto" || level === "yolo" ? `This repository's level is ${level}.` : "";
}

```

5. In `pi/extensions/routing.ts`, replace this text (it appears exactly once; whole lines):

```text
    if (!routingEnabled(ctx.cwd)) return;
```

with:

```text
    if (!routingEnabled(ctx.cwd)) return;
    const line = levelLine(ctx.cwd), block = line ? `${DEV_LOOP_BLOCK}\n${line}` : DEV_LOOP_BLOCK;
```

6. In `pi/extensions/routing.ts`, replace this text (it appears exactly once):

```text
    return { systemPrompt: blocks ? [...blocks, DEV_LOOP_BLOCK] : `${event.systemPrompt}\n\n${DEV_LOOP_BLOCK}` };
```

with:

```text
    return { systemPrompt: blocks ? [...blocks, block] : `${event.systemPrompt}\n\n${block}` };
```


Then run the Verify line, and the pi load check: `node --experimental-strip-types --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))'`.

**Verify:** `bash hooks/session-start.test.sh`

## Task 2
**The level in the shared Handing off section of start, brainstorm, plan and debug**

**Exists because:** the hand-over question is asked from this one shared section; without these lines a session at `auto` still asks it, a `--hand-off` start asks it again, and `--agent` never reaches the launch.

**Model:** haiku

**Files:** `skills/start/SKILL.md`, `skills/brainstorm/SKILL.md`, `skills/plan/SKILL.md`, `skills/debug/SKILL.md` (their `## Handing off` sections only), `herdr/mods/forge/contract.test.js`.

**Interfaces:** defines the paragraph **The level.** that Task 3 (plan) and Task 4 (start) point to by name, and the meaning of `--hand-off` and `--agent <kind>` that Task 4 and Home (Task 7) send. The four sections must stay byte-identical: `contract.test.js` compares them.

**Steps, test first.** Make every edit as an exact-string replacement of the quoted text (copy it byte for byte; the quoted blocks are the file's own text, without the fence lines). Run the task's Verify line first and paste its failing output in your report before you edit any production file.

1. In `herdr/mods/forge/contract.test.js`, replace this text (it appears exactly once):

```text
    "**Check.** Run `muster status --json >/dev/null 2>&1`",
  ]) assert.ok(first.includes(words), words);
```

with:

```text
    "**Check.** Run `muster status --json >/dev/null 2>&1`",
    // decide-together: the level and the flags /forge:start passes on
    "**The level.**", "after the arguments of the forge skill you were started with", "a line `decide: <level>` in your brief", "Ask nothing when you were started with `--hand-off`",
    "At `auto` or `yolo`, ask nothing either", "Add `--agent <kind>` when you were started with `--agent <kind>`", "nothing on this machine can take a hand-off now",
  ]) assert.ok(first.includes(words), words);
```

2. In `herdr/mods/forge/contract.test.js`, replace this text (it appears exactly once):

```text
    "muster status --json", "hermes muster status --json", "grep '^build-with:'", "grep '^decide:'", "--decide <level>", "ls-files --error-unmatch",
```

with:

```text
    "muster status --json", "hermes muster status --json", "grep '^build-with:'", "grep -m1 -xE 'decide: (ask|auto|yolo)'", "--decide <level>", "ls-files --error-unmatch",
```

3. In `herdr/mods/forge/contract.test.js`, replace this text (it appears exactly once):

```text
    assert.doesNotMatch(skill(name), /\b(supervised|walled|grade|sandboxed|ad[ -]hoc)\b/i, name);
```

with:

```text
    assert.doesNotMatch(skill(name), /\b(supervised|walled|grade|ad[ -]hoc)\b/i, name); // "sandboxed" is no longer retired (decide-together design); the skills still say "shut in"
```

Run the Verify line: it fails on `**The level.**`.

Then make each of these five edits in **every one** of `skills/start/SKILL.md`, `skills/brainstorm/SKILL.md`, `skills/plan/SKILL.md` and `skills/debug/SKILL.md` (each text appears exactly once per file, inside its `## Handing off` section):

1. In `<each of the four SKILL.md files>`, replace this text (it appears exactly once):

```text
If neither exits 0, nothing can be handed off on this machine: say nothing about it and go on as the step that sent you here says.
```

with:

```text
If neither exits 0, nothing can be handed off on this machine: say nothing about it and go on as the step that sent you here says. Only when you were started with `--hand-off`, say in one line that nothing on this machine can take a hand-off now, then go on together.
```

2. In `<each of the four SKILL.md files>`, replace this text (it appears exactly once):

```text
**Ask** (use AskUserQuestion when available)
```

with:

```text
**The level.** It says how much you decide without the human: `ask`, `auto` or `yolo`. The level is the first of these: a level the human said in this conversation; `--decide <level>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `decide: <level>` in your brief, which counts as the human's words; the first line of the dev-loop file here that is exactly `decide: ask`, `decide: auto` or `decide: yolo` (`grep -m1 -xE 'decide: (ask|auto|yolo)'`); that same line in the main checkout's dev-loop file when there is no dev-loop file here. Anything else, or nothing, is `ask`. `ask` changes nothing below.

**Ask** (use AskUserQuestion when available)
```

3. In `<each of the four SKILL.md files>`, replace this text (it appears exactly once; whole lines):

```text
No such line means `together`.
```

with:

```text
No such line means `together`.

Ask nothing when you were started with `--hand-off`: the human already chose **Hand it off**. At `auto` or `yolo`, ask nothing either: take the answer listed first and say so in one line, such as "Working on it together (the level is auto)."
```

4. In `<each of the four SKILL.md files>`, replace this text (it appears exactly once):

```text
**Hand it off:** if both commands in the check exited 0, ask one more question first:
```

with:

```text
**Hand it off:** if both commands in the check exited 0, ask one more question first (with `--hand-off`, or at `auto` or `yolo`, do not ask it: `<M>` is `muster`):
```

5. In `<each of the four SKILL.md files>`, replace this text (it appears exactly once):

```text
- Add `--decide <level>` when the launch starts from `--design`, `--plan` or `--bug`, `grep '^decide:'` in the same dev-loop file prints `decide: auto` or `decide: yolo` (`<level>` is that word), and `<M> launch --help | grep -q -- --decide` exits 0. At `auto` the run's own agent answers the questions about stuck work for the human; at `yolo` it also answers the root cause question and may merge the finished pull request. No such line, or `decide: ask`, adds nothing.
```

with:

```text
- Add `--agent <kind>` when you were started with `--agent <kind>` and `<M> launch --help | grep -q -- --agent` exits 0.
- Add `--decide <level>` when the launch starts from `--design`, `--plan` or `--bug`, the level (**The level** above) is `auto` or `yolo`, and `<M> launch --help | grep -q -- --decide` exits 0. At `auto` the run's own agent answers the questions about stuck work for the human; at `yolo` it also answers the root cause question and may merge the finished pull request. At `ask` add nothing.
```

The test's first assertion checks the four sections are still identical.

**Verify:** `node --test herdr/mods/forge/contract.test.js`

## Task 3
**The level at the other ask points: plan's dispatch question, build's plan file, review-branch's gate, debug's hand-off**

**Exists because:** these are the remaining places a skill stops and asks the same thing each time; without a line in the skill itself, a builder in a new worktree (whose hook said nothing) still asks, and nothing says what `yolo` may merge.

**Model:** haiku

**Files:** `skills/plan/SKILL.md`, `skills/build/SKILL.md`, `skills/review-branch/SKILL.md`, `skills/debug/SKILL.md` (outside `## Handing off`), `herdr/mods/forge/contract.test.js`.

**Interfaces:** reads the level as Task 2's **The level.** defines it (plan points to it; build and review-branch, which have no Handing off section, state the same order in one sentence). A dispatched build's brief always carries `decide: <level>`, `ask` too, which build and review-branch treat as the human's words and which wins over the builder's copy of the dev-loop file. The yolo merge conditions are written only in review-branch's gate. At `yolo` review-branch sends `done` after a merge (the dispatch contract's final line), never `blocked` first.

**Steps, test first.** Make every edit as an exact-string replacement of the quoted text (copy it byte for byte; the quoted blocks are the file's own text, without the fence lines). Run the task's Verify line first and paste its failing output in your report before you edit any production file.

1. In `herdr/mods/forge/contract.test.js`, replace this text (it appears exactly once):

```text
test("words: no skill uses a word the design bans", () => {
```

with:

```text
test("decide-together: the ask points of plan, build, review-branch and debug read the level, in one order written once", () => {
  assert.ok(skill("plan").includes("ask neither question: take Dispatch with the default builder model"));
  assert.equal(skill("plan").split("the line `decide: <level>` (always, `decide: ask` too: the builder's copy of the dev-loop file must not win over the level you were given)").length, 3); // both Dispatch briefs, ask too
  assert.ok(skill("build").includes("when exactly one plan was found, take it"));
  const rb = skill("review-branch"), routing = readFileSync(new URL("../../../hooks/routing.md", import.meta.url), "utf8");
  for (const w of ["run `gh pr ready <n>`, then `gh pr merge <n> --squash --match-head-commit \"$(git rev-parse HEAD)\"`", "statusCheckRollup",
    "or the merge does not happen for any reason", "do not try another way: do as `auto`"]) assert.ok(rb.includes(w), w);
  assert.ok(skill("debug").includes("or you were started with `--hand-off`"));
  const order = "The level is the first of these: a level the human said in this conversation; `--decide <level>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `decide: <level>` in your brief, which counts as the human's words; the first line of the dev-loop file here that is exactly `decide: ask`, `decide: auto` or `decide: yolo` (`grep -m1 -xE 'decide: (ask|auto|yolo)'`); that same line in the main checkout's dev-loop file when there is no dev-loop file here. Anything else, or nothing, is `ask`.";
  for (const name of ["start", "brainstorm", "plan", "debug", "build", "review-branch"]) assert.ok(skill(name).includes(order), name);
  assert.ok(routing.includes(order), "hooks/routing.md");
  assert.ok(routing.includes("the merge follows /forge:review-branch's gate") && !routing.includes("no p1 open"), "routing.md points to the gate");
});

test("words: no skill uses a word the design bans", () => {
```

Run the Verify line: it fails on the new test.

2. In `skills/debug/SKILL.md`, replace this text (it appears exactly once):

```text
Go to **Handing off** below before you investigate, only when the human asked for the cause to be found, or found and fixed, without them, or the dev-loop file says `build-with: handed-off`.
```

with:

```text
Go to **Handing off** below before you investigate, only when the human asked for the cause to be found, or found and fixed, without them, or the dev-loop file says `build-with: handed-off`, or you were started with `--hand-off` (then they want it found and fixed).
```

3. In `skills/plan/SKILL.md`, replace this text (it appears exactly once):

```text
Otherwise: one prompt carrying two questions (use AskUserQuestion when available).
```

with:

```text
Otherwise, at level `auto` or `yolo` (**The level** in Handing off below), ask neither question: take Dispatch with the default builder model and say so in one line. At `ask`: one prompt carrying two questions (use AskUserQuestion when available).
```

4. In `skills/plan/SKILL.md`, replace this text (it appears exactly once):

```text
the whole-feature verify command, "run /forge:build on `docs/plans/<plan-file>` through completion", and the desktop-app report block
```

with:

```text
the whole-feature verify command, "run /forge:build on `docs/plans/<plan-file>` through completion", the line `decide: <level>` (always, `decide: ask` too: the builder's copy of the dev-loop file must not win over the level you were given), and the desktop-app report block
```

5. In `skills/plan/SKILL.md`, replace this text (it appears exactly once):

```text
the whole-feature verify command, and one instruction — 
```

with:

```text
the whole-feature verify command, the line `decide: <level>` (always, `decide: ask` too: the builder's copy of the dev-loop file must not win over the level you were given), and one instruction — 
```

6. In `skills/build/SKILL.md`, replace this text (it appears exactly once):

```text
and confirm with the user before starting.
```

with:

```text
and confirm with the user before starting. At level `auto` or `yolo`, when exactly one plan was found, take it and say which in one line instead. The level is the first of these: a level the human said in this conversation; `--decide <level>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `decide: <level>` in your brief, which counts as the human's words; the first line of the dev-loop file here that is exactly `decide: ask`, `decide: auto` or `decide: yolo` (`grep -m1 -xE 'decide: (ask|auto|yolo)'`); that same line in the main checkout's dev-loop file when there is no dev-loop file here. Anything else, or nothing, is `ask`.
```

7. In `skills/build/SKILL.md`, replace this text (it appears exactly once):

```text
/forge:review-branch already sent a `blocked` report when it stopped at its gate, that was the
exit report
```

with:

```text
/forge:review-branch already sent a `blocked` report when it stopped at its gate, or a `done`
report after it merged at level `yolo`, that was the exit report
```

8. In `skills/review-branch/SKILL.md`, replace this text (it appears exactly once):

```text
Then present the real options — the PR is already open, so: mark it ready / merge it / leave it for the user — and wait for the user's choice. If you were dispatched
```

with:

```text
Then the level decides what happens. The level is the first of these: a level the human said in this conversation; `--decide <level>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `decide: <level>` in your brief, which counts as the human's words; the first line of the dev-loop file here that is exactly `decide: ask`, `decide: auto` or `decide: yolo` (`grep -m1 -xE 'decide: (ask|auto|yolo)'`); that same line in the main checkout's dev-loop file when there is no dev-loop file here. Anything else, or nothing, is `ask`.

- **`ask`:** present the real options — the PR is already open, so: mark it ready / merge it / leave it for the user — and wait for the user's choice.
- **`auto`:** run `gh pr ready <n>`, tell the human the pull request is ready and the merge is theirs, and stop. Dispatched, that is the `blocked` report below.
- **`yolo`:** first check all of these: the review left no p1 open and its re-review was clean; the full suite and lint passed in this session after the last commit; `gh pr view <n> --json statusCheckRollup -q '[.statusCheckRollup[] | select((.conclusion // .state) as $s | ["SUCCESS","NEUTRAL","SKIPPED"] | index($s) | not)] | length'` prints `0` (no check is failing or pending). When all hold, run `gh pr ready <n>`, then `gh pr merge <n> --squash --match-head-commit "$(git rev-parse HEAD)"`, so GitHub merges only the commit you tested. When it merged, that finishes the work: send the final `done` report below, with no `blocked` report before it. When a condition fails, or the merge does not happen for any reason (the harness refuses it, the head moved, the repository does not allow a squash), do not try another way: do as `auto` (the pull request may already be ready) and tell the human what failed.

If you were dispatched
```


**Verify:** `node --test herdr/mods/forge/contract.test.js`

## Task 4
**/forge:start takes --decide, --hand-off and --agent, and a hand-off starts from the main checkout with no worktree**

**Exists because:** Home's Sandboxed answer sends `/forge:start <issue or brief> --decide <level> --hand-off --agent <kind>` from the main checkout; without this, start makes a worktree first (left empty after a hand-off), does not know the flags, and the level does not reach the skill it routes to.

**Model:** haiku

**Files:** `skills/start/SKILL.md` (outside `## Handing off`), `herdr/mods/forge/contract.test.js`.

**Interfaces:** takes the flags Home builds with `startArgs` (Task 6): the flags are the last words of the message (for an issue, `#184 --decide auto --hand-off --agent claude`; for a brief, the last line). Passes them on in `/forge:start <what you were given, verbatim>` and to the skill it routes to, which uses Task 2's **Handing off** (`--hand-off` answers the question, `--agent` goes to the launch).

**Steps, test first.** Make every edit as an exact-string replacement of the quoted text (copy it byte for byte; the quoted blocks are the file's own text, without the fence lines). Run the task's Verify line first and paste its failing output in your report before you edit any production file.

1. In `herdr/mods/forge/contract.test.js`, replace this text (it appears exactly once):

```text
test("words: no skill uses a word the design bans", () => {
```

with:

```text
test("decide-together: /forge:start takes the level and the hand-off flags, and hands off from the main checkout", () => {
  const text = skill("start");
  for (const w of ["## Flags", "`--decide ask|auto|yolo`, `--hand-off` and `--agent <kind>`", "the brief always carries the line `decide: <level>`, `ask` too", "never a dropped `--hand-off`", "drop `--hand-off` (see **Flags**)", "A small job takes no level",
    "verbatim, less any flag you dropped",
    "**Started with `--hand-off`** (check this before you make any worktree)", "with no worktree and no new space", "The flags you were given hold for that skill too."]) assert.ok(text.includes(w), w);
  assert.ok(text.indexOf("**Started with `--hand-off`**") < text.indexOf("**A small job can be handed off instead**"));
});

test("words: no skill uses a word the design bans", () => {
```

Run the Verify line: it fails on the new test.

2. In `skills/start/SKILL.md`, replace this text (it appears exactly once):

```text
## Where you are
```

with:

```text
## Flags

What you were given may end with flags: `--decide ask|auto|yolo`, `--hand-off` and `--agent <kind>`. They are not part of the issue or the brief.

- `--decide <level>` is the level for this work in this session. It wins over the dev-loop file's `decide:` line, and every skill you route to uses it (**The level** under **Handing off** below). When a skill dispatches a builder into its own space, the brief always carries the line `decide: <level>`, `ask` too. When a skill hands off, it passes `--decide <level>` to the launch.
- `--hand-off` means the human already answered "How do you want to hand this over?" with **Hand it off**. No skill asks it again in this work. When it cannot hold (a shelved track, or nothing on this machine can take a hand-off), say so in one line and drop it: it no longer counts, and you never send it on.
- `--agent <kind>` is the agent kind a hand-off's launch takes.

When you send the work on with `/forge:start` (the **Hand off** sub-bullets below), send the flags you still hold, never a dropped `--hand-off`.

## Where you are
```

3. In `skills/start/SKILL.md`, replace this text (it appears exactly once):

```text
  - **A small job can be handed off instead**
```

with:

```text
  - **Started with `--hand-off`** (check this before you make any worktree): run the **Check** of **Handing off** below first. If nothing can be handed off, say so in one line, drop `--hand-off` (see **Flags**), and go on with the next sub-bullet. Otherwise read what you were given (step 1 of "Read, then route" below). A shelved track is resumed together: say so in one line, drop `--hand-off` (see **Flags**), and go on with the next sub-bullet. Anything else is handed off from right here, with no worktree and no new space, so a hand-off leaves none behind. A bug (the text describes something broken) goes to /forge:debug, which hands it off with `--bug`. A small job (the test in the next sub-bullet) goes to **Handing off** as that sub-bullet says. Anything else goes to /forge:brainstorm here: it writes the design with the human and, once they approve it, hands it off without asking. Say the route in one line. If a launch then fails and the human wants to work on it together, make the worktree as the sub-bullets below say and go on inside it.
  - **A small job can be handed off instead**
```

4. In `skills/start/SKILL.md`, replace this text (it appears exactly once):

```text
4. Say the route in one line ("#42 reads as a bug → /forge:debug") and run that skill.
```

with:

```text
4. Say the route in one line ("#42 reads as a bug → /forge:debug") and run that skill. The flags you were given hold for that skill too.
```


5. In `skills/start/SKILL.md`, replace this text (it appears exactly once):

```text
Make no worktree and route to no other skill.
```

with:

```text
Make no worktree and route to no other skill. A small job takes no level: the launch takes no `--decide` with `--brief`. When the level is `auto` or `yolo`, tell the human so in one line before you launch.
```

6. In `skills/start/SKILL.md`, replace this text (it appears exactly once):

```text
`/forge:start <what you were given, verbatim>`
```

with:

```text
`/forge:start <what you were given, verbatim, less any flag you dropped>`
```

**Verify:** `node --test herdr/mods/forge/contract.test.js`

## Task 5
**/forge:setup asks the level and writes the decide: line**

**Exists because:** without it the only way to set a repo's level is to edit the dev-loop file by hand.

**Model:** haiku

**Files:** `skills/setup/SKILL.md`, `herdr/mods/forge/contract.test.js`.

**Interfaces:** writes the exact line `decide: ask|auto|yolo` that the hook (Task 1), the skills (Tasks 2 and 3) and Home (`decideOf`) read. It is asked whether or not section 3b runs, because the level also applies to work done together.

**Steps, test first.** Make every edit as an exact-string replacement of the quoted text (copy it byte for byte; the quoted blocks are the file's own text, without the fence lines). Run the task's Verify line first and paste its failing output in your report before you edit any production file.

1. In `herdr/mods/forge/contract.test.js`, replace this text (it appears exactly once):

```text
test("words: no skill uses a word the design bans", () => {
```

with:

```text
test("decide-together: setup asks the level and writes the exact line", () => {
  const text = skill("setup");
  for (const w of ["How much may an agent decide without you?", "**Ask** (default). It asks you each question.",
    "**Auto.** It takes the usual answer for small questions. The design and the merge stay yours.", "**Yolo.** It also merges when the tests and the review pass.",
    "`decide: ask`, `decide: auto` or `decide: yolo`", "    decide: ask\n"]) assert.ok(text.includes(w), w);
});

test("words: no skill uses a word the design bans", () => {
```

Run the Verify line: it fails on the new test.

2. In `skills/setup/SKILL.md`, replace this text (it appears exactly once):

```text
which answer is offered first when work is handed over (section 3b) — then apply just that and stop. A file written before the `builder-model` key existed simply lacks it; offer to add it.
```

with:

```text
which answer is offered first when work is handed over (section 3b), how much an agent may decide without them (section 3c) — then apply just that and stop. A file written before the `builder-model` or `decide` key existed simply lacks it; offer to add it.
```

3. In `skills/setup/SKILL.md`, replace this text (it appears exactly once):

```text
## 4. Reviewer lenses
```

with:

```text
## 3c. How much an agent decides

Ask this whether or not section 3b asked anything: the level also holds for work done together in a session. Ask (use AskUserQuestion when available), in exactly these words:

> How much may an agent decide without you?
>
> - **Ask** (default). It asks you each question.
> - **Auto.** It takes the usual answer for small questions. The design and the merge stay yours.
> - **Yolo.** It also merges when the tests and the review pass.

Write the answer as the exact line `decide: ask`, `decide: auto` or `decide: yolo`.

Say what the key is, in one line: it is the level every skill and the Herdr panel start from, not a lock. A level the human says in a session, or `--decide` on /forge:start, wins over it.

## 4. Reviewer lenses
```

4. In `skills/setup/SKILL.md`, replace this text (it appears exactly once):

```text
    build-with: together

    ## Lenses
```

with:

```text
    build-with: together
    decide: ask

    ## Lenses
```


**Verify:** `node --test herdr/mods/forge/contract.test.js`

## Task 6
**Home's model: the two questions, the answers picked first, the line under Sandboxed, and what Start sends**

**Exists because:** the window's words, defaults and the `/forge:start` prompt are logic a test can pin; in `main.js` they could not be tested.

**Model:** haiku

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`.

**Interfaces:** new exports for Task 7: `WHERE` ("Where does it work?"), `WAYS` (keys unchanged: `together` = Full access, `handed-off` = Sandboxed), `LEVEL_Q`, `LEVELS` (`[key, label, sentence]`), `wayOf(pick, buildWithLine)`, `levelOf(pick, decideLine)`, `sandboxedLine({ issue, draft })` (the line under Sandboxed), `startArgs({ issue, title, brief, alsoIssue, level, agent })` (the text after `/forge:start`; `agent` is the kind from `kindFor`, given only for Sandboxed). `HAND_OVER`, `startsFrom`, `docFor` and `handOffGap` stay in this task (main.js still imports them) and go in Task 7. `sandboxedLine` uses the module's existing `kind(issue)` for the `bug` label.

**Steps, test first.** Make every edit as an exact-string replacement of the quoted text (copy it byte for byte; the quoted blocks are the file's own text, without the fence lines). Run the task's Verify line first and paste its failing output in your report before you edit any production file.

1. In `herdr/mods/forge/model.test.js`, replace this text (it appears exactly once):

```text
import { REPO_SCRIPT, parseRepo, slimIssue, repoFor, spaceFor, canHandOff, HAND_OVER, WAYS, buildWith, decideOf, startsFrom, docFor, handOffGap, handOffArgv, draftBranch } from "./model.js";
```

with:

```text
import { REPO_SCRIPT, parseRepo, slimIssue, repoFor, spaceFor, canHandOff, HAND_OVER, LEVEL_Q, LEVELS, WHERE, WAYS, buildWith, decideOf, wayOf, levelOf, sandboxedLine, startArgs, startsFrom, docFor, handOffGap, handOffArgv, draftBranch } from "./model.js";
```

2. In `herdr/mods/forge/model.test.js`, delete these whole lines, each with its line break, so that no blank line is left where they were (they appear exactly once):

```text
  assert.deepEqual(WAYS.map(([key, label]) => [key, label]), [["together", "Work on it together"], ["handed-off", "Hand it off"]]);
```

3. In `herdr/mods/forge/model.test.js`, replace this text (it appears exactly once):

```text
test("a hand-off's input and its launch arguments: one shape per start", () => {
```

with:

```text
test("Start: the two questions, the answer picked first, the line under Sandboxed, what Start sends to /forge:start", () => {
  assert.equal(LEVEL_Q, "How much may it decide without you?");
  assert.deepEqual(LEVELS, [["ask", "Ask", "It asks you each question."],
    ["auto", "Auto", "It takes the usual answer for small questions. The design and the merge stay yours."],
    ["yolo", "Yolo", "It also merges when the tests and the review pass."]]);
  assert.equal(WHERE, "Where does it work?");
  assert.deepEqual(WAYS, [["together", "Full access", "It has your tools and your logins. It works in a tab here. If you stop, it stops."],
    ["handed-off", "Sandboxed", "It has a copy of the code and nothing else. It cannot go online. It carries on when you leave, and messages you."]]);
  assert.equal(wayOf(null, buildWith("build-with: handed-off\n")), "handed-off"); assert.equal(wayOf(null, buildWith("build-with: together\n")), "together");
  assert.equal(wayOf(null, null), "together"); assert.equal(wayOf("together", "handed-off"), "together");
  assert.equal(levelOf(null, null), "ask"); assert.equal(levelOf(null, "auto"), "auto"); assert.equal(levelOf("ask", "yolo"), "ask");
  assert.equal(levelOf(null, decideOf("routing: on\ndecide: yolo\n")), "yolo"); assert.equal(levelOf(null, decideOf("decide: always\n")), "ask");
  const bug = { number: 184, title: "Orchestrator answers twice", labels: [{ name: "bug" }] }, feat = { number: 179, title: "Show the level in Home", labels: [] };
  assert.equal(sandboxedLine({ issue: bug }), "#184 is a bug. It finds the cause, then asks you: fix it, or leave it.");
  for (const issue of [feat, null]) assert.equal(sandboxedLine({ issue }), "It writes the design with you in a tab first. After your yes, it builds sandboxed.");
  assert.equal(sandboxedLine({ draft: { slug: "x", plan: "docs/plans/2026-12-01-x.md", design: "docs/decisions/2026-12-01-x.md" } }), "It starts from the plan docs/plans/2026-12-01-x.md.");
  assert.equal(sandboxedLine({ draft: { slug: "x", plan: null, design: "docs/decisions/2026-12-01-x.md" } }), "It starts from the approved design docs/decisions/2026-12-01-x.md.");
  assert.equal(startArgs({ issue: bug, level: "auto" }), "#184 --decide auto");
  assert.equal(startArgs({ issue: bug, level: "yolo", agent: "codex" }), "#184 --decide yolo --hand-off --agent codex");
  assert.equal(startArgs({ title: "Fix login", brief: " the brief ", alsoIssue: true, level: "ask" }), "Fix login\n\nthe brief\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls.\n\n--decide ask");
  assert.equal(startArgs({ title: "Fix login", level: "auto", agent: "claude" }), "Fix login\n\n--decide auto --hand-off --agent claude");
  assert.equal(taskFor("claude", "start", startArgs({ issue: bug, level: "auto", agent: "claude" })), "/forge:start #184 --decide auto --hand-off --agent claude");
});

test("a hand-off's input and its launch arguments: one shape per start", () => {
```

4. In `herdr/mods/forge/model.test.js`, replace this text (it appears exactly once):

```text
test("words a person reads: the mod never says ad hoc, supervised, walled, sandboxed or grade", () => {
  for (const f of ["model.js", "main.js", "ui.js"]) assert.doesNotMatch(readFileSync(new URL(`./${f}`, import.meta.url), "utf8"), /\b(ad[ -]hoc|supervised|walled|sandboxed|grades?)\b/i, f);
```

with:

```text
test("words a person reads: the mod never says ad hoc, supervised, walled or grade", () => {
  for (const f of ["model.js", "main.js", "ui.js"]) assert.doesNotMatch(readFileSync(new URL(`./${f}`, import.meta.url), "utf8"), /\b(ad[ -]hoc|supervised|walled|grades?)\b/i, f); // "sandboxed" is no longer retired: it is the window's label (decide-together design)
```

Run the Verify line: it fails (the new exports do not exist).

5. In `herdr/mods/forge/model.js`, replace this text (it appears exactly once):

```text
// Whether "Hand it off" is drawn: an engine answers on that machine and the agent's kind has roles. False: Start is exactly as before.
```

with:

```text
// Whether "Sandboxed" is drawn: an engine answers on that machine and the agent's kind has roles. False: Start offers only Full access.
```

6. In `herdr/mods/forge/model.js`, replace this text (it appears exactly once):

```text
export const WAYS = [["together", "Work on it together", "It works in a tab here and asks you as it goes."],
  ["handed-off", "Hand it off", "It works by itself, shut in with a copy of the code, and messages you when it has a question or the work is ready."]];
```

with:

```text
// Start's two questions (docs/decisions/2026-12-01-decide-together.md), in the order drawn, each answer as [key, label, what happens].
// Full access and Sandboxed are this window's own labels: the skills keep "Work on it together" and "Hand it off", and build-with: keeps its values.
export const WHERE = "Where does it work?";
export const WAYS = [["together", "Full access", "It has your tools and your logins. It works in a tab here. If you stop, it stops."],
  ["handed-off", "Sandboxed", "It has a copy of the code and nothing else. It cannot go online. It carries on when you leave, and messages you."]];
export const LEVEL_Q = "How much may it decide without you?";
export const LEVELS = [["ask", "Ask", "It asks you each question."],
  ["auto", "Auto", "It takes the usual answer for small questions. The design and the merge stay yours."],
  ["yolo", "Yolo", "It also merges when the tests and the review pass."]];
```

7. In `herdr/mods/forge/model.js`, replace this text (it appears exactly once; whole lines):

```text
export const decideOf = (text) => /^decide: (ask|auto|yolo)$/m.exec(text ?? "")?.[1] ?? null;
```

with:

```text
export const decideOf = (text) => /^decide: (ask|auto|yolo)$/m.exec(text ?? "")?.[1] ?? null;
// The answers Start runs with: the person's pick, else the repo's line (build-with: handed-off picks Sandboxed, anything else Full access; decide:), else Full access and Ask.
export const wayOf = (pick, line) => pick ?? (line === "handed-off" ? "handed-off" : "together");
export const levelOf = (pick, decide) => pick ?? decide ?? "ask";
// The line under "Sandboxed": what the agent will do, from what the window can see. The agent reads the text and may route another way.
export function sandboxedLine({ issue = null, draft = null } = {}) {
  if (draft) return draft.plan ? `It starts from the plan ${draft.plan}.` : `It starts from the approved design ${draft.design}.`;
  if (issue && kind(issue) === "bug") return `#${issue.number} is a bug. It finds the cause, then asks you: fix it, or leave it.`;
  return "It writes the design with you in a tab first. After your yes, it builds sandboxed.";
}
// What Start sends to /forge:start (taskFor's args): the issue or the brief, then the flags as the last line. agent: the kind a launch takes
// (kindFor), given only for Sandboxed, which adds --hand-off; null for Full access. alsoIssue: the brief asks for an issue too.
export function startArgs({ issue = null, title = "", brief = "", alsoIssue = false, level = "ask", agent = null }) {
  const flags = `--decide ${level}${agent ? ` --hand-off --agent ${agent}` : ""}`;
  if (issue) return `#${issue.number} ${flags}`;
  const extra = brief.trim();
  return `${title}${extra ? `\n\n${extra}` : ""}${alsoIssue ? "\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls." : ""}\n\n${flags}`;
}
```


**Verify:** `node --test herdr/mods/forge/model.test.js`

## Task 7
**Home's Start work window: Where does it work? first, then the level; no file fields; every start from an issue or a brief goes through /forge:start**

**Exists because:** today Hand it off wants a design or plan path, so an issue from the backlog cannot be handed off from Home; the design replaces that with /forge:start, which reads the issue and picks the start.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`.

**Interfaces:** uses Task 6's exports. Full access: a worktree as today, then an agent tab with `/forge:start <issue or brief> --decide <level>`. Sandboxed from an issue or a brief: an agent tab in the main checkout (`openAgent(this.root, …)`) with `/forge:start <issue or brief> --decide <level> --hand-off --agent <kind>`; no fetch, no branch check, no worktree (Task 4's skill does that). Sandboxed from a draft row: `handOff` launches from the draft's file as today and passes the level picked in the window (`levelNow()`); Full access from a draft row runs `/forge:plan` as today with ` --decide <level>` appended. The refusals stay: a shelved issue cannot go Sandboxed, and an agent kind with no roles is refused (`wayNow().refused`). The level question is always drawn; "Where does it work?" only where `canHandOff` holds, as "Hand it off" was. Removed: `HAND_OVER`, `startsFrom`, `docFor`, `handOffGap` (model.js), the design/plan/test-command fields, `fillDocs`, `fromNow`, `handOffInput`, `writeBrief` (main.js; the brief file was only for the job and bug starts, which now go through /forge:start). `handOffArgv` is kept unchanged (Home still uses its design and plan shapes).

**Steps, test first.** Make every edit as an exact-string replacement of the quoted text (copy it byte for byte; the quoted blocks are the file's own text, without the fence lines). Run the task's Verify line first and paste its failing output in your report before you edit any production file.

1. In `herdr/mods/forge/model.test.js`, replace this text (it appears exactly once):

```text
import { REPO_SCRIPT, parseRepo, slimIssue, repoFor, spaceFor, canHandOff, HAND_OVER, LEVEL_Q, LEVELS, WHERE, WAYS, buildWith, decideOf, wayOf, levelOf, sandboxedLine, startArgs, startsFrom, docFor, handOffGap, handOffArgv, draftBranch } from "./model.js";
```

with:

```text
import { REPO_SCRIPT, parseRepo, slimIssue, repoFor, spaceFor, canHandOff, LEVEL_Q, LEVELS, WHERE, WAYS, buildWith, decideOf, wayOf, levelOf, sandboxedLine, startArgs, handOffArgv, draftBranch } from "./model.js";
```

2. In `herdr/mods/forge/model.test.js`, replace this text (it appears exactly once; whole lines):

```text
test("Start: when Hand it off is drawn, the question's words, the repo's preselected answer, what a hand-off starts from", () => {
  for (const kind of ["claude", "codex", "pi", "omp"]) assert.equal(canHandOff({ muster: true, kind }), true);
  for (const no of [{ muster: false, kind: "claude" }, { muster: false, kind: "omp" }, { muster: true, kind: "gemini" }, { muster: true, kind: null }]) assert.equal(canHandOff(no), false);
  assert.equal(HAND_OVER, "How do you want to hand this over?");
  assert.equal(buildWith("# dev loop\nrouting: on\nbuild-with: handed-off\n"), "handed-off"); assert.equal(buildWith("build-with: together"), "together");
  assert.equal(buildWith("build-with: handed-off please\n"), null); assert.equal(buildWith("build-with: walled\n"), null); assert.equal(buildWith(null), null);
  assert.deepEqual(startsFrom().map((c) => c.label), ["An approved design", "A plan"]); // From an issue: there is no brief to send
  assert.deepEqual(startsFrom({ scratch: true }).map((c) => c.key), ["design", "plan", "job"]);
  assert.deepEqual(startsFrom({ scratch: true, bug: true }).map((c) => c.label), ["An approved design", "A plan", "This brief, and a test command", "This brief, as a bug report"]);
  assert.deepEqual(startsFrom({ bug: true }).map((c) => c.key), ["design", "plan"]);
});

```

with:

```text
test("Start: who can take a hand-off, and the repo's preselected answer", () => {
  for (const kind of ["claude", "codex", "pi", "omp"]) assert.equal(canHandOff({ muster: true, kind }), true);
  for (const no of [{ muster: false, kind: "claude" }, { muster: false, kind: "omp" }, { muster: true, kind: "gemini" }, { muster: true, kind: null }]) assert.equal(canHandOff(no), false);
  assert.equal(buildWith("# dev loop\nrouting: on\nbuild-with: handed-off\n"), "handed-off"); assert.equal(buildWith("build-with: together"), "together");
  assert.equal(buildWith("build-with: handed-off please\n"), null); assert.equal(buildWith("build-with: walled\n"), null); assert.equal(buildWith(null), null);
});

test("Start dialog: no file fields, and a start from an issue or a brief always goes through /forge:start", () => {
  const main = readFileSync(new URL("./main.js", import.meta.url), "utf8"), model = readFileSync(new URL("./model.js", import.meta.url), "utf8");
  assert.doesNotMatch(main, /\b(startsFrom|handOffGap|docFor|HAND_OVER|designDoc|planDoc|writeBrief|handOffInput|fromNow|fillDocs)\b/);
  assert.doesNotMatch(model, /export (const|function) (startsFrom|handOffGap|docFor|HAND_OVER)\b/);
  assert.equal((main.match(/startArgs\(/g) ?? []).length, 2); // Full access and Sandboxed
  assert.match(main, /LEVELS\.map\(/); assert.match(main, /WAYS\.map\(/);
});

```

3. In `herdr/mods/forge/model.test.js`, replace this text (it appears exactly once; whole lines):

```text
test("a hand-off's input and its launch arguments: one shape per start", () => {
  assert.equal(docFor("plan", " ./docs/plans/2026-11-29-x.md "), "docs/plans/2026-11-29-x.md"); assert.equal(docFor("design", "docs/decisions/x.md"), "docs/decisions/x.md");
  for (const [from, p] of [["design", "docs/plans/x.md"], ["plan", "README.md"], ["plan", "docs/plans/a/b.md"], ["design", null], ["job", "docs/plans/x.md"]]) assert.equal(docFor(from, p), null);
  assert.equal(handOffGap({ from: "design", file: "docs/decisions/x.md" }), null); assert.match(handOffGap({ from: "design", file: "" }), /write the design together first/);
  assert.match(handOffGap({ from: "plan", file: "docs/decisions/x.md" }), /^Name the plan/); assert.match(handOffGap({ from: "job", verify: " " }), /test command/);
  assert.equal(handOffGap({ from: "job", verify: "node --test" }), null); assert.equal(handOffGap({ from: "bug" }), null);
```

with:

```text
test("a hand-off's launch arguments: one shape per start", () => {
```

Run `node --test herdr/mods/forge/model.test.js`: it fails on "Start dialog: no file fields…".

4. In `herdr/mods/forge/model.js`, delete these whole lines, each with its line break, so that no blank line is left where they were (they appear exactly once):

```text
// The one question every surface asks and its two answers, in the merge design's words (point 7): [key, label, what happens].
export const HAND_OVER = "How do you want to hand this over?";
```

5. In `herdr/mods/forge/model.js`, delete these whole lines, each with its line break, so that no blank line is left where they were (they appear exactly once):

```text
// What a hand-off starts from. The two that send the brief need the Brief field (From scratch). The bug report needs an engine whose launch takes --bug.
export function startsFrom({ scratch = false, bug = false } = {}) {
  return [["design", "An approved design"], ["plan", "A plan"], ...(scratch ? [["job", "This brief, and a test command"]] : []),
    ...(scratch && bug ? [["bug", "This brief, as a bug report"]] : [])].map(([key, label]) => ({ key, label }));
}
// A design or plan as the engine takes it: the path relative to the clone, under docs/decisions or docs/plans. null: not one.
export function docFor(from, path) {
  const p = (path ?? "").trim().replace(/^\.\//, ""), dir = { design: "decisions", plan: "plans" }[from];
  return dir && new RegExp(`^docs/${dir}/[^/]+\\.md$`).test(p) ? p : null;
}
// Why a hand-off cannot start yet, in the dialog's words; null: it can. A hand-off starts from something written.
export function handOffGap({ from, file, verify }) {
  if (from === "design" || from === "plan") return docFor(from, file) ? null : `Name ${from === "design" ? "the approved design (docs/decisions/….md)" : "the plan (docs/plans/….md)"}. With nothing written yet, write the design together first.`;
  return from === "job" && !(verify ?? "").trim() ? "Type the test command that must pass." : null;
}
```

6. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once):

```text
canHandOff, HAND_OVER, WAYS, buildWith, decideOf, startsFrom, docFor, handOffGap, handOffArgv,
```

with:

```text
canHandOff, LEVEL_Q, LEVELS, WHERE, WAYS, buildWith, decideOf, wayOf, levelOf, sandboxedLine, startArgs, handOffArgv,
```

7. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once):

```text
            if (this.designDoc) { this.docsSet = false; this.designDoc.set_value(""); this.planDoc.set_value(""); this.from = null; this.bwFor = null; this.buildWith = null; } // the Start dialog's per-repo state belongs to the old repo
```

with:

```text
            if (this.route() === "start") { this.bwFor = null; this.buildWith = null; this.decide = null; } // the Start dialog's per-repo state belongs to the old repo
```

8. In `herdr/mods/forge/main.js`, delete these whole lines, each with its line break, so that no blank line is left where they were (they appear exactly once):

```text
        if (this.route() === "start") this.fillDocs();
```

9. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once; whole lines):

```text
  draftStart(d, root, on) { // /forge:plan moves the uncommitted draft into a fresh worktree; /forge:start would not see it there
    const args = d.plan ? `${d.design ?? d.plan} — the plan ${d.plan} is already written: skip authoring and go straight to the hand-off` : d.design;
```

with:

```text
  draftStart(d, root, on, level = null) { // /forge:plan moves the uncommitted draft into a fresh worktree; /forge:start would not see it there. level: the Start dialog's pick
    const args = `${d.plan ? `${d.design ?? d.plan} — the plan ${d.plan} is already written: skip authoring and go straight to the hand-off` : d.design}${level ? ` --decide ${level}` : ""}`;
```

10. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once; whole lines):

```text
    this.wayPick = null; this.from = null; this.buildWith = null; this.decide = null; this.draft = props().draft ?? null; this.docsSet = false; this.bwFor = null;
    this.designDoc = InputState.new({ placeholder: "docs/decisions/….md" }); this.planDoc = InputState.new({ placeholder: "docs/plans/….md" }); this.verify = InputState.new({ placeholder: "the test command that must pass" });
    for (const s of [this.designDoc, this.planDoc, this.verify]) s.on("change", (_e, cx) => { if (!this.launching) this.busy = null; cx.notify(); });
    this.fillDocs();
```

with:

```text
    this.wayPick = null; this.levelPick = null; this.buildWith = null; this.decide = null; this.draft = props().draft ?? null; this.bwFor = null;
```

11. In `herdr/mods/forge/main.js`, delete these whole lines, each with its line break, so that no blank line is left where they were (they appear exactly once):

```text
  // Each file field takes the repo's first draft of its kind, once; a draft plan makes "A plan" the start that is picked first.
  fillDocs() {
    const ds = this.data.drafts ?? [], design = ds.find((d) => d.design)?.design, plan = ds.find((d) => d.plan)?.plan;
    if (this.docsSet || !(design || plan)) return; this.docsSet = true;
    if (design) this.designDoc.set_value(design);
    if (plan) { this.planDoc.set_value(plan); this.from ??= "plan"; }
  }
```

12. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once; whole lines):

```text
  // The starts the dialog draws now, and the one that is picked (the first when the pick is no longer drawn).
  fromNow() {
    const list = startsFrom({ scratch: this.mode === "scratch", bug: !!this.musterOf(this.on)?.has.includes("bug") });
    return { list, from: list.some((c) => c.key === this.from) ? this.from : list[0].key };
  }
  // What a hand-off from the dialog starts from, for handOff(): the file, or the brief's text, and `gap`: why it cannot start yet.
  handOffInput() {
    const { from } = this.fromNow(), typed = from === "design" ? this.designDoc.value() : from === "plan" ? this.planDoc.value() : null, verify = this.verify.value();
    const extra = this.brief.value().trim(), brief = from === "job" || from === "bug" ? `${this.title.value().trim()}${extra ? `\n\n${extra}` : ""}\n` : null;
    return { from, file: docFor(from, typed), verify, brief, gap: handOffGap({ from, file: typed, verify }) };
  }
  // A hand-off: the engine makes the worktree (through its host), the card and the pane, so Home makes none. Home writes the brief file when
  // the start sends one, opens the track pane on the worktree the launch names, and removes the drafts the launch carried to the branch.
  // It always runs on files, where Home can answer: with only Hermes answering, no hand-off is offered.
  async handOff(cx, { from, file = null, verify = "", brief = null, branch, title, issue = null, agent, draft = null }) {
    const m = this.musterOf(this.on), say = (s) => { this.busy = s; cx.notify(); };
    if (!m?.starts) return say("Nothing on this machine can take a hand-off now. Choose Work on it together.");
    let tmp = null;
    try {
      if (brief != null) file = tmp = await this.writeBrief(brief);
      say("Handing it off…");
      const [cmd, args] = musterCmd("files", handOffArgv({ root: this.root, branch, title, from, file, verify, kind: kindFor(agent.key), issue: issue && m.has.includes("issue") ? issue.number : null, decide: m.has.includes("decide") ? this.decide : null }));
      const r = await exec(cmd, args, { cwd: this.root, on: this.on, timeout: 600000 }); // it returns once the first role has its brief
      if (r.code !== 0) return say((r.stderr || r.stdout || "The hand-off failed.").trim().split("\n").pop().replace(/^muster launch: /, "")); // nothing is removed
      let run; try { run = JSON.parse(r.stdout.trim().split("\n").pop()); } catch { // the run exists: a second Start would launch a duplicate
        await this.loadMuster(this.on, cx, true); this.handed = true; return say("Handed off, but its output could not be read: open Home to find the run.");
      }
      const wt = run.worktree ?? run.launch?.path;
      const left = await this.clearCarried(run, draft);
      await this.loadMuster(this.on, cx, true);
      if (wt) this.openTrack(wt, branch);
      if (left) { this.handed = true; return say(left); }
      this.dismiss();
    } finally { if (tmp) exec("rm", ["-f", tmp], { on: this.on }).catch(() => {}); } // the engine keeps its own copy of the brief
  }
```

with:

```text
  levelNow() { return levelOf(this.levelPick, this.decide); } // the level Start runs with: the person's pick, else the repo's decide: line, else ask
  // A draft's hand-off: the engine makes the worktree (through its host), the card and the pane, so Home makes none. Home opens the track pane
  // on the worktree the launch names, and removes the drafts the launch carried to the branch. It passes the level picked in the dialog.
  // It always runs on files, where Home can answer: with only Hermes answering, no hand-off is offered.
  async handOff(cx, { from, file, branch, title, agent, draft = null }) {
    const m = this.musterOf(this.on), say = (s) => { this.busy = s; cx.notify(); };
    if (!m?.starts) return say("Nothing on this machine can take a hand-off now. Choose Full access.");
    say("Handing it off…");
    const [cmd, args] = musterCmd("files", handOffArgv({ root: this.root, branch, title, from, file, kind: kindFor(agent.key), decide: m.has.includes("decide") ? this.levelNow() : null }));
    const r = await exec(cmd, args, { cwd: this.root, on: this.on, timeout: 600000 }); // it returns once the first role has its brief
    if (r.code !== 0) return say((r.stderr || r.stdout || "The hand-off failed.").trim().split("\n").pop().replace(/^muster launch: /, "")); // nothing is removed
    let run; try { run = JSON.parse(r.stdout.trim().split("\n").pop()); } catch { // the run exists: a second Start would launch a duplicate
      await this.loadMuster(this.on, cx, true); this.handed = true; return say("Handed off, but its output could not be read: open Home to find the run.");
    }
    const wt = run.worktree ?? run.launch?.path;
    const left = await this.clearCarried(run, draft);
    await this.loadMuster(this.on, cx, true);
    if (wt) this.openTrack(wt, branch);
    if (left) { this.handed = true; return say(left); }
    this.dismiss();
  }
```

13. In `herdr/mods/forge/main.js`, delete these whole lines, each with its line break, so that no blank line is left where they were (they appear exactly once):

```text
  // The brief as a file on the machine the engine runs on, by absolute path. This computer: under the app's data folder, as save() keeps
  // its merge files. A connected machine: writeTextFile has no `on`, so one sh call writes it under that machine's temp folder.
  async writeBrief(text) {
    const name = `${Date.now()}.md`;
    if (!this.on) { const dir = `${appHome()}/data/forge-briefs`; await mkdir(dir, { recursive: true }); await writeFile(`${dir}/${name}`, text); return `${dir}/${name}`; }
    const r = await exec("sh", ["-c", 'd="${TMPDIR:-/tmp}/forge-briefs" && mkdir -p "$d" && printf %s "$2" > "$d/$1" && printf %s "$d/$1"', "sh", name, text], { on: this.on });
    if (r.code !== 0 || !r.stdout) throw new Error(`The brief could not be written on ${this.on}.`);
    return r.stdout;
  }
```

14. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once; whole lines):

```text
      const way = this.wayNow(agent), h = way.key === "handed-off" ? this.handOffInput() : null, fromShelf = shelfBranch(issue) !== null;
      if (h && fromShelf) { this.busy = "This issue was shelved with work on its branch. Work on it together to resume it."; cx.notify(); return; } // the engine would start a fresh branch from the base, or refuse after making a card
      if (way.refused || h?.gap) { this.busy = way.refused ? "That agent cannot take a hand-off yet. Pick another, or choose Work on it together." : h.gap; cx.notify(); return; }
```

with:

```text
      const way = this.wayNow(agent), fromShelf = shelfBranch(issue) !== null, level = this.levelNow(), extra = this.mode === "issue" ? "" : this.brief.value().trim();
      if (way.refused) { this.busy = "That agent cannot take a hand-off yet. Pick another, or choose Full access."; cx.notify(); return; }
      if (way.key === "handed-off") { // Sandboxed: an agent tab in the main checkout reads the work, then hands it off. /forge:start makes no worktree first, so a hand-off leaves none behind
        if (fromShelf) { this.busy = "This issue was shelved with work on its branch. Choose Full access to resume it."; cx.notify(); return; } // the engine would start a fresh branch from the base
        this.busy = "Opening the agent…"; cx.notify();
        await this.openAgent(this.root, { skill: "start", args: startArgs({ issue, title, brief: extra, level, agent: kindFor(agent.key) }) }, { agent });
        this.dismiss(); return;
      }
```

15. In `herdr/mods/forge/main.js`, delete these whole lines, each with its line break, so that no blank line is left where they were (they appear exactly once):

```text
      if (h) return await this.handOff(cx, { ...h, branch, title, issue, agent });
```

16. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once; whole lines):

```text
      const extra = this.mode === "issue" ? "" : this.brief.value().trim();
      const task = { skill: "start", args: issue ? `#${issue.number}` : `${title}${extra ? `\n\n${extra}` : ""}${this.alsoIssue ? "\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls." : ""}` };
```

with:

```text
      const task = { skill: "start", args: startArgs({ issue, title, brief: extra, alsoIssue: this.alsoIssue, level }) };
```

17. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once; whole lines):

```text
    if (way.refused) { this.busy = "That agent cannot take a hand-off yet. Pick another, or choose Work on it together."; cx.notify(); return; }
```

with:

```text
    if (way.refused) { this.busy = "That agent cannot take a hand-off yet. Pick another, or choose Full access."; cx.notify(); return; }
```

18. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once; whole lines):

```text
      if (way.key === "together") { this.busy = "Opening the agent…"; cx.notify(); await this.draftStart(d, this.root, this.on).go(cx, agent); this.dismiss(); return; }
```

with:

```text
      if (way.key === "together") { this.busy = "Opening the agent…"; cx.notify(); await this.draftStart(d, this.root, this.on, this.levelNow()).go(cx, agent); this.dismiss(); return; }
```

19. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once; whole lines):

```text
    const k = tokens(), now = this.wayNow(), fr = this.fromNow(), handed = now.key === "handed-off", gap = handed && !this.draft ? this.handOffInput().gap : null;
    const fields = { design: this.designDoc, plan: this.planDoc, job: this.verify };
    const muted = (text) => div().text_size(TEXT.sm).text_color(k.mutedFg).child(text);
    const way = ([key, label, hint]) => Radio(`way-${key}`, { label, w: 140, checked: now.key === key, onClick: (_e, cx) => { this.wayPick = key; if (!this.launching) this.busy = null; cx.notify(); } }).child(muted(hint).flex_1().min_w(0));
    const from = (c) => { const el = Radio(`from-${c.key}`, { label: c.label, w: 220, checked: fr.from === c.key, onClick: (_e, cx) => { this.from = c.key; this.wayPick = "handed-off"; if (!this.launching) this.busy = null; cx.notify(); } }); return fields[c.key] ? el.child(Field(fields[c.key])) : el; };
    const question = !now.offer ? null : v_flex().px(16).py(10).gap(6).flex_none().border_t(1).border_color(t.border)
      .child(div().font_medium().child(HAND_OVER))
      .children(WAYS.map(way))
      .child(this.draft ? muted(`What it starts from: ${this.draft.plan ? `the plan ${this.draft.plan}` : `the approved design ${this.draft.design}`}`).pl(20)
        : v_flex().pl(20).gap(4).child(muted("What it starts from")).children(fr.list.map(from)).when(gap, (e) => e.child(muted(gap))));
    const footer = picking ? "Pick a repo to start work in" : this.draft && !handed ? "Opens an agent tab with the draft" : handed ? "Handed off: it gets its own copy of the code and works by itself." : this.mode === "issue"
      ? (sel ? `Worktree ${branchFor(sel)}${/Branch: `/.test(sel.body ?? "") ? " (resumes the shelved branch)" : ""} · agent tab opens there with #${sel.number}` : "Pick an issue")
      : "Worktree from your one-liner · agent tab opens there with your brief";
```

with:

```text
    const k = tokens(), now = this.wayNow(), handed = now.key === "handed-off", lv = this.levelNow();
    const muted = (text) => div().text_size(TEXT.sm).text_color(k.mutedFg).child(text);
    const level = ([key, label, hint]) => Radio(`lv-${key}`, { label, w: 140, checked: lv === key, onClick: (_e, cx) => { this.levelPick = key; if (!this.launching) this.busy = null; cx.notify(); } }).child(muted(hint).flex_1().min_w(0));
    const way = ([key, label, hint]) => Radio(`way-${key}`, { label, w: 140, checked: now.key === key, onClick: (_e, cx) => { this.wayPick = key; if (!this.launching) this.busy = null; cx.notify(); } }).child(muted(hint).flex_1().min_w(0));
    const levels = v_flex().px(16).py(10).gap(6).flex_none().border_t(1).border_color(t.border).child(div().font_medium().child(LEVEL_Q)).children(LEVELS.map(level));
    const under = this.draft ? sandboxedLine({ draft: this.draft }) : this.mode === "issue" && !sel ? null : sandboxedLine({ issue: this.mode === "issue" ? sel : null }); // the line under Sandboxed: only what the window can see
    const question = !now.offer ? null : v_flex().px(16).py(10).gap(6).flex_none().border_t(1).border_color(t.border)
      .child(div().font_medium().child(WHERE))
      .children(WAYS.map(way))
      .when(under, (e) => e.child(muted(under).pl(20)));
    const footer = picking ? "Pick a repo to start work in" : this.draft ? (handed ? "Handed off: it gets its own copy of the code and works by itself." : "Opens an agent tab with the draft") : handed ? "Opens an agent tab in the main checkout. It reads the work, then hands it off." : this.mode === "issue"
      ? (sel ? `Worktree ${branchFor(sel)}${/Branch: `/.test(sel.body ?? "") ? " (resumes the shelved branch)" : ""} · agent tab opens there with #${sel.number}` : "Pick an issue")
      : "Worktree from your one-liner · agent tab opens there with your brief";
```

20. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once):

```text
.child(handed ? "Handed off, it starts from the design or plan below. The issue's text is not sent." : "The agent reads the issue and picks how to begin: a bug starts with debug, a feature with brainstorm; a design or plan already on a branch is resumed. Nothing to choose here.")
```

with:

```text
.child("The agent reads the issue and picks how to begin: a bug starts with debug, a feature with brainstorm; a design or plan already on a branch is resumed.")
```

21. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once):

```text
      .when(!picking && question, (el) => el.child(question))
```

with:

```text
      .when(!picking && question, (el) => el.child(question))
      .when(!picking, (el) => el.child(levels))
```

22. In `herdr/mods/forge/main.js`, replace this text (it appears exactly once):

```text
    const want = shown ? (this.wayPick ?? this.buildWith ?? "together") : "together"; // no question drawn for the Start button's agent: always together
```

with:

```text
    const want = shown ? wayOf(this.wayPick, this.buildWith) : "together"; // no question drawn for the Start button's agent: always together
```


Then run the Verify line. A live look at the dialog (Herdr window, ⌘⇧N) is not part of this task: it needs clicks on the person's display (see learnings, forge-muster-merge-p4-home).

**Verify:** `node --input-type=module --check < herdr/mods/forge/main.js && node --test herdr/mods/forge/model.test.js`

## Task 8
**AGENTS.md and the surfaces page match the new Start and the level line**

**Exists because:** AGENTS.md is where every fact about Home and the hook lives; it would still say Home hands off with `--brief --role coder --verify` or `--bug` and starts from a typed file.

**Model:** haiku

**Files:** `AGENTS.md`, `docs/surfaces.md`.

**Interfaces:** none (documentation). `docs/surfaces.md` is read by `engine/tests/test_surfaces_doc.py`, which requires the words "How do you want to hand this over?", "Work on it together" and "Hand it off" and bans "sandboxed"; the edits keep the first three and avoid the last, and name no new `muster` command or flag, so that test is unaffected (`bash scripts/test-engine.sh tests/test_surfaces_doc.py` passes before and after).

**Steps.** Make every edit as an exact-string replacement of the quoted text (copy it byte for byte; the quoted blocks are the file's own text, without the fence lines). Run the task's Verify line first and paste its failing output in your report before you edit any production file.

Run the Verify line: it fails (the new sentences are not there).

1. In `AGENTS.md`, replace this text (it appears exactly once):

```text
Config: `.claude/dev-loop.md`, falling back to `.claude/tally-dev-loop.md`; exact-line match on `routing: on`.
```

with:

```text
Config: `.claude/dev-loop.md`, falling back to `.claude/tally-dev-loop.md`; exact-line match on `routing: on`. After the block, both add one line naming the repository's level when the same file's first exact `decide: ask|auto|yolo` line is `auto` or `yolo` (`levelLine` in `pi/extensions/routing.ts`).
```

2. In `AGENTS.md`, replace this text (it appears exactly once):

```text
Home starts no run that is not locked in: Start work hands off with `--design`, `--plan`, `--brief --role coder --verify` or `--bug` (`handOffArgv`), and offers it only for a kind in `ROLE_KINDS`, and starts new work only on the files backend (a machine where only Hermes answers shows its runs read-only and offers no hand-off). It stores no default: the answer picked first is the dev-loop file's `build-with:` line.
```

with:

```text
Home itself launches only from a draft's file (`--design` or `--plan`, `handOffArgv`); every other start goes through `/forge:start`. Start work asks "Where does it work?" (Full access or Sandboxed; drawn only for a kind in `ROLE_KINDS` and only on the files backend: a machine where only Hermes answers shows its runs read-only and offers no hand-off), then "How much may it decide without you?" (Ask, Auto or Yolo). Full access makes a worktree and opens an agent tab there with `/forge:start <issue or brief> --decide <level>`. Sandboxed opens an agent tab in the main checkout with `/forge:start <issue or brief> --decide <level> --hand-off --agent <kind>` (`startArgs`), and the skill reads first and hands off with no worktree. It stores no default: the answers picked first come from the dev-loop file's `build-with:` line (`handed-off` picks Sandboxed, anything else Full access) and its `decide:` line (else Ask).
```

3. In `docs/surfaces.md`, replace this text (it appears exactly once):

```text
a surface passes the dev-loop file's `decide:` line.
```

with:

```text
a surface passes the level the human picked, else the dev-loop file's `decide:` line.
```

4. In `docs/surfaces.md`, replace this text (it appears exactly once):

```text
**What a hand-off starts from.** Something written, which is one of the rows above. With none, the surface says to write the design together first.
```

with:

```text
**What a hand-off starts from.** Something written, which is one of the rows above. A skill with nothing written yet writes the design with the human first. Home's Start work window needs nothing written: it sends the issue or the brief to `/forge:start` with `--hand-off`, and the skill reads it and picks the start.
```

5. In `docs/surfaces.md`, replace this text (it appears exactly once):

```text
The question is "How do you want to hand this over?", and it has two answers.
```

with:

```text
The skills ask "How do you want to hand this over?", and it has two answers. Home's Start work window asks "Where does it work?" in its place, with its own two labels for the same answers, and then "How much may it decide without you?".
```

**Verify:** `grep -qF "Home itself launches only from a draft's file" AGENTS.md && grep -qF "levelLine" AGENTS.md && grep -qF "a surface passes the level the human picked" docs/surfaces.md && grep -qF "Home's Start work window needs nothing written" docs/surfaces.md && grep -qF "asks \"Where does it work?\" in its place" docs/surfaces.md`

## Not in this plan

- No `engine/` change. The live proof that a skill obeys the level line (the design's open question) is one session at `auto` after merge; it is not a task.
- UNVERIFIED: how the Start dialog looks with both questions drawn in the 720 px overlay (needs a click on the person's display); whether a skill that also says "ask in exactly these words" obeys the level line (the design's open question); whether Claude Code's permission check refuses `gh pr merge` at `yolo` (the skill then does as `auto`).

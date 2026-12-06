# Debug makes the worktree before the fix

**Goal:** /forge:debug, started in the main checkout, makes the track's worktree and moves the session into it before the first change it means to keep, so a small fix gets a track and never lands on `main` as loose changes.

**Design:** `docs/decisions/2026-12-06-debug-worktree-before-the-fix.md`

**Branch:** `feat/debug-worktree-before-the-fix`

**Verify the whole feature:** `bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/contract.test.js herdr/mods/forge/model.test.js`

No file under `engine/` changes, so the engine suite is not part of this plan.

**Followed:** `docs/decisions/2026-12-06-worktree-from-the-start.md` and the `## Where you are` section of `skills/brainstorm/SKILL.md` (same commands, same words), `docs/decisions/2026-12-02-multiplexer-adapters.md` (skills name no multiplexer command; the optional `## Track` heading).

**Words:** use `GLOSSARY.md`. In skill text never write `Full access` in lower case, and never the words `level`, `host`, `tier`, `hand off`, `together`, `builder`, `controller`, `walled`, `supervised`.

## Task 1
**Debug makes the track's worktree before its first change**

**Exists because:** a small fix from /forge:debug in the main checkout is written on `main` with no worktree, no track and no pull request.

**Model:** sonnet

**Files:** `skills/debug/SKILL.md`, `hooks/multiplexers.test.sh`, `herdr/mods/forge/contract.test.js`, `AGENTS.md` (repository root). Do not change `skills/debug/standard.md` (it is a copy of an engine file) and change nothing inside the `## Starting a run` section or the `## Or start a run` section of the skill (a test holds `## Starting a run` identical in four skills).

**Interfaces:** /forge:start already puts a session in a worktree before it routes to debug, which is why `HERE` ≠ `ROOT` means work in place. Refers by name to the optional `## Track` heading of a multiplexer file (it exists in `multiplexers/herdr-app.md`). In `herdr/mods/forge/contract.test.js`, `skill(name)` returns the text of `skills/<name>/SKILL.md`. In `hooks/multiplexers.test.sh`, every skill in `SKILLS` must contain the pointer sentence (the `POINTER` variable there) and must not match `FORBIDDEN`; the section below holds the pointer sentence word for word.

**Steps, test first:**

1. In `hooks/multiplexers.test.sh`, change `SKILLS=(plan start pause review-branch brainstorm)` to `SKILLS=(plan start pause review-branch brainstorm debug)`.
2. In `herdr/mods/forge/contract.test.js`, add at the end of the file:

```js
test("worktree from the start: debug makes the track's worktree before its first change, not at the start", () => {
  const text = skill("debug");
  const at = text.indexOf("\n## Before the first change\n");
  assert.ok(at > text.indexOf("\n## Find the cause\n") && at < text.indexOf("\n## Fix and exit\n"));
  const section = text.slice(at, text.indexOf("\n## Fix and exit\n"));
  for (const phrase of [
    "Find the cause where you are",
    "before the first change you mean to keep",
    "**`HERE` ≠ `ROOT`:** you are in the track's worktree. Work in place",
    'git -C "$ROOT" worktree add --no-track -b fix/<slug> "$WT" origin/main',
    "call it with `path` set to the value of `$WT`, never with `name`",
    "open no space and start no agent",
    "When that file has a `## Track` heading, do it",
    "Take out only what you added, by hand",
    "never restore a whole file",
    "If they say to go no further, the worktree has nothing in it",
  ]) assert.ok(section.includes(phrase), phrase);
  assert.doesNotMatch(text, /on a branch that is not the default branch/); // the fix is always on fix/<slug> now
});
```

3. Run `bash hooks/multiplexers.test.sh` and `node --test herdr/mods/forge/contract.test.js`: both fail.
4. In `skills/debug/SKILL.md`, insert this section between the end of the `## Find the cause` section (after the paragraph that starts `**Circuit breaker:**`) and the line `## Fix and exit`, with one blank line above the new heading and one blank line between the last bullet and `## Fix and exit`:

```
## Before the first change

Find the cause where you are: read, run and reproduce there. Then, before the first change you mean to keep (the failing test, the fix, added handling, a learnings bullet), do this once. A debug that ends with no change skips it. `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`; `HERE=$(git rev-parse --show-toplevel)`.

- **`HERE` ≠ `ROOT`:** you are in the track's worktree. Work in place, whatever the branch is called. Never make another.
- **Otherwise** make the track's worktree and move this session into it. The conversation stays here: open no space and start no agent. Each command below sets its own `ROOT`.
  - First take out of the main checkout what you put there while you looked (temporary logging, a scratch file). Take out only what you added, by hand: a change that was there before you began is the human's, so never restore a whole file (no `git checkout` or `git restore` on it) and never `git stash`.
  - `<slug>` is a short kebab-case name for the bug, at most 40 characters, and the branch is `fix/<slug>`. The branch must be new. It is free when `git -C "$ROOT" show-ref --verify --quiet refs/heads/fix/<slug>` exits 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/fix/<slug>` exits 2. Exit 0 from either means it is taken: use the first free `<slug>-2` to `<slug>-9`, and if all are taken, ask the human for another name. Any other exit: say so and go no further.
  - Make it, in one command (a shell variable is gone by your next tool call): `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b fix/<slug> "$WT" origin/main && echo "$WT"`. It prints the worktree path: keep it, as text, for the steps below. If it fails, say why and go no further.
  - **Move in.** With `EnterWorktree`: call it with `path` set to the value of `$WT`, never with `name` (a name makes a second worktree on a branch of its own). Without it (Codex, pi, omp): `cd` to that path, and pass it as the working directory where `cd` doesn't persist between commands.
  - **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. When that file has a `## Track` heading, do it with the worktree path. No multiplexer, or a file with no `## Track`: there is nothing to do.
  - Tell the human in one line: the worktree path and the branch.
  - The worktree is made from `origin/main`. If the bug does not reproduce there (the main checkout was ahead or had other changes), say so and ask the human before you go on. If they say to go no further, the worktree has nothing in it: move this session back to the main checkout (`ExitWorktree` with `keep`, or `cd` to it), do the clearing line of your multiplexer file's `## Track` when it has that heading, then `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); git -C "$ROOT" worktree remove "<that path>" && git -C "$ROOT" branch -d fix/<slug>` (never `--force`, never `-D`); if either refuses, leave it and say so.
```

5. In `## Fix and exit`, replace the sentence start `After a small fix on a branch that is not the default branch: push it,` with `After a small fix, or any other change you keep (added handling, a learnings bullet): it is on the worktree's branch, never on the default branch. Commit it, push it,`. Keep the rest of that paragraph.
6. In `## Fix and exit`, in the bullet that starts `- Fix too big for inline`, append, after its last words `the root-cause writeup is the design input.`, a space and: `Put the failing test's code in that writeup when you wrote one: a Sandboxed run that starts later does not see this worktree. /forge:plan makes the track's worktree itself, or works in place when you already moved into one.`
7. In the repository root `AGENTS.md`, in the bullet that starts `- `skills/*/SKILL.md` — the six skills.`, append to the end of the bullet (after its last words `and both Homes read it.`) a space and the sentence in this block, exactly, with plain backticks:

```
/forge:debug makes the same worktree later: before the first change it means to keep, not at the start (`## Before the first change`; design `docs/decisions/2026-12-06-debug-worktree-before-the-fix.md`).
```

8. Run `bash hooks/multiplexers.test.sh`, `node --test herdr/mods/forge/contract.test.js` and `bash hooks/glossary.test.sh`: all pass.

**Verify:** `bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh && node --test herdr/mods/forge/contract.test.js`

## Not in this plan

- A worktree at the start of debug: the human chose "before the fix".
- A second copy of the worktree steps: the section repeats brainstorm's words, because a test needs the pointer sentence inside each skill.

## After merge

- The skills run from the installed plugin, which follows `production`: the change is live after a release and `/reload-plugins`.

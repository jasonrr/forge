# Root cause: jasonrr/forge#204

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Issue #204 — Plan loses builder model settings in a fresh worktree

Plan reads model settings from the current worktree. When the dev-loop file exists only in the main checkout, Plan never reaches it. Plan falls back to `opus` for the builder choice and finds no model mapping for Codex, pi or omp. Codex and omp then use their own defaults. Pi keeps the caller's provider and model. See `skills/plan/SKILL.md:41,45–47`.

## Where the settings go missing

- Setup offers to ignore the dev-loop file by default. Start creates a linked worktree from a Git branch and continues there. Those steps leave the ignored file in the main checkout. See `skills/setup/SKILL.md:100–103` and `skills/start/SKILL.md:25–33`.
- Plan already finds the main checkout with `git rev-parse --path-format=absolute --git-common-dir`. Its `decide:` rule explicitly falls back to that checkout when neither local filename exists. The model reads have no matching fallback or copy step. See `skills/plan/SKILL.md:14,41,45–47,130`.
- Build and Review Branch both copy the dev-loop file from the main checkout before their own model reads. By the time Build does this, Plan's builder is already running. See `skills/build/SKILL.md:24,29` and `skills/review-branch/SKILL.md:10,26`.

## What the reproduction showed

From the Forge worktree root, run `bash /Users/jasonrosoff/.muster/data/runs/t_90f25674/scratch/repro.sh`. For both `.claude/dev-loop.md` and legacy `.claude/tally-dev-loop.md`, the main checkout returned `sonne

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the Forge worktree root. All fixture writes stay beside this script.
set -euo pipefail

if [ ! -f skills/plan/SKILL.md ] || [ ! -f skills/build/SKILL.md ]; then
  printf '%s\n' 'Run from the Forge worktree root.' >&2
  exit 2
fi

scratch="$(cd "$(dirname "$0")" && pwd -P)"
fixture="$(mktemp -d "$scratch/plan-model-repro.XXXXXX")"
trap 'rm -rf "$fixture"' EXIT
main="$fixture/main"
worktree="$fixture/worktree"
mkdir "$main" "$worktree" "$main/.claude" "$worktree/.claude"

read_models() (
  cd "$1"
  set -f # Split mapping entries on spaces with filename expansion disabled.
  cfg=/dev/null
  for name in dev-loop.md tally-dev-loop.md; do
    if [ -f ".claude/$name" ]; then
      cfg=".claude/$name"
      break
    fi
  done
  printf '  config: %s\n' "$cfg" >&2
  # Model reads and fallbacks specified by Plan. /dev/null represents no file.
  builder="$(grep '^builder-model:' "$cfg" || true)"
  builder="${builder#builder-model: }"
  builder="${builder:-opus}"
  printf 'builder=%s\n' "$builder"
  for kind in codex pi omp; do
    line="$(grep -m1 "^${kind}-models:" "$cfg" || true)"
    model='<no mapped model>'
    for entry in ${line#*:}; do
      if [[ "$entry" == "$builder="* ]]; then
        model="${entry#*=}"
        break
      fi
    done
    printf '%s=%s\n' "$kind" "$model"
  done
)

expected='builder=sonnet
codex=codex-sonnet
pi=provider/pi-sonnet
omp=provider/omp-sonnet'
missing='builder=opus
codex=<no mapped model>
pi=<no mapped model>
omp=<no mapped model>'

for name in dev-loop.md tally-dev-loop.md; do
  printf '\n=== Main checkout has %s ===\n' "$name"
  printf '%s\n' \
    'builder-model: sonnet' \
    'codex-models: opus=codex-opus sonnet=codex-sonnet' \
    'pi-models: opus=provider/pi-opus sonnet=provider/pi-sonnet' \
    'omp-models: opus=provider/omp-opus sonnet=provider/omp-sonnet' > "$main/.claude/$name"

  printf 'Read from main checkout:\n'
  actual="$(read_models "$main")"
  printf '%s\n' "$actual"
  [ "$actual" = "$expected" ]

  printf 'Read from fresh worktree:\n'
  actual="$(read_models "$worktree")"
  printf '%s\n' "$actual"
  [ "$actual" = "$missing" ]

  printf 'Read from the same worktree after supplying the config:\n'
  cp "$main/.claude/$name" "$worktree/.claude/$name"
  actual="$(read_models "$worktree")"
  printf '%s\n' "$actual"
  [ "$actual" = "$expected" ]
  rm "$main/.claude/$name" "$worktree/.claude/$name"
done

printf '\nReproduced: a missing worktree config loses the builder default and all three mappings.\n'
~~~~

## A note from the run's orchestrator

In `skills/plan/SKILL.md:41` and `skills/plan/SKILL.md:45`, use the same file for the builder default and all three model mappings. Follow Plan’s existing `decide:` rule at line 130 and its Git lookup at line 14. Check the current worktree first, then the main checkout. In each place, check `.claude/dev-loop.md` before `.claude/tally-dev-loop.md`. Keep the existing defaults for missing settings. Build and Review Branch copy the file, which creates a snapshot that can go stale (`skills/build/SKILL.md:24`, `skills/review-branch/SKILL.md:10`). The shell and pi routing lookups stop at the worktree root (`hooks/session-start.sh:8`, `pi/extensions/routing.ts:11`). Installed Git 2.54.0 and grep already provide the lookup and reads. A small skill-text change avoids a new dependency to maintain or license, a build step, and another runtime process. Check both filenames, local-file priority, and missing settings.


## Scope: the human's decision (2026-12-02)

Out of scope: a main checkout made with `git init --separate-git-dir`. Forge never makes one. The fix uses Plan's existing Git lookup at `skills/plan/SKILL.md:14` as it is, the same lookup the `decide:` rule at line 130 already uses, with the same limit. Do not add a check for that layout, a decoy fixture for it, or a new way to pass the main checkout path. A review finding about that layout is not a defect of this fix: record it as out of scope, not as p1.

## Deviations

- T1 commit d090ba8 — deviation: none — parked: none

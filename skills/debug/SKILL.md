---
name: debug
description: Use on any bug, test failure, or unexpected behavior, before proposing fixes — root cause first, one hypothesis at a time. The second loop entry beside /forge:brainstorm; exits into an inline fix or /forge:plan.
---

# Debug

No fix before root cause. Symptom patches come back; time pressure makes guessing tempting and guessing is slower.

## Find the cause

Read `standard.md` beside this file and follow it: reproduce, trace to the source, one hypothesis at a time.

**Circuit breaker:** three failed fixes means the architecture is in question, not your luck — stop and take it to the user before attempt four. Each fix revealing a new problem somewhere else is the signature.

## Fix and exit

- Small fix: failing test reproducing the bug first (watch it fail), then the fix, then the full suite. Fresh output before claiming fixed.
- Fix too big for inline (architectural, multi-file): take the diagnosis to /forge:plan — the root-cause writeup is the design input.
- Genuinely environmental/external (rare — most "no root cause" is incomplete investigation): list what you ruled out in the learnings bullet below, add handling (retry, timeout, clear error) and logging for next time.

Follow-ups the investigation turns up become GitHub issues, not part of this fix — `gh issue create --title '[p2] <one line>' --body-file -` with a quoted `<<'EOF'` heredoc (finding text carries backticks and `$`; the title stays in single quotes with no quote characters inside) body saying what you saw and the symptom you were debugging. When the root cause would surprise the next session, append one `pattern → consequence` bullet to `docs/learnings.md`, under a dated heading — `## <slug or short label> (YYYY-MM-DD)`, blank line before the heading, one bullet per line. If a heading with that `## <slug or short label> ` prefix already exists, append under it rather than opening a second one. If the file is missing, create it with a `# Learnings` H1. Commit it with the fix, or on its own when there is no fix commit.

# Give an engineering judgment in Report and Forge Assistant

## Problem

On Forge, Report accounted for old branches while the release needing a decision was visible only in muster. The reader tests can pass even when the answer gives a maintainer no useful next step. Someone using Home cannot ask Assistant for the same investigation.

## Chosen approach

Give the skill and Assistant one shared set of instructions. Answer “Given what we’re trying to achieve, how are we doing and where should I direct my attention?” Lead with a judgment, the consequence and the most useful next action. Cite the evidence that changes the decision. Mention gaps that could reverse it. If nothing warrants attention, say so and stop. Keep the inventory and deeper proof for follow-up.

On request, check active work and review several recent changes, even on a quiet project. Group related changes by goal. Compare explicit intent in issues, PRs, decisions and the current conversation with code, tests and observed results. Look for repeated failures, blocked work and goals still unmet after merge. Distinguish user feedback from repository evidence. When intent is unclear, state what can be verified without inventing a goal.

Keep the [standalone skill](2026-12-26-work-discovery.md) useful with Git alone. Reuse the project reader and targeted GitHub reads. When available, use Forge plans, reviews, deviations, run records, pending requests, releases and live checks to test the judgment. Recheck current state before recommending action. A merge, a release and verified behavior are distinct.

Give [Assistant](2026-12-25-forge-assistant.md) a read-only project tool using the installed reader. Resolve the connected project within the current chat’s scope and enforce existing access per source. Keep the engine and plugin independently usable. Never run a reader supplied by the inspected project or combine other chat transcripts. Follow the [Home PR reads and release lessons](../learnings/releases-and-github.md) on targeted queries and confirming outcomes. Reporting authorizes no action.

Use the [Forge examples](2026-12-27-report-judgment-mockup/forge.md) for both surfaces. Ship the response pattern and evidence rules. Check that a confirmed pending release disappears from recommendations once released, that missing evidence stays unknown, and that feedback changes the judgment only when available.

## Cut and why

Separate prompts invite drift. A skill-only change leaves Home unable to answer. Skip scores, stored reports, schedules and a dashboard. The current conversation and existing records suffice for an on-demand judgment.

## Open questions

None for this design.

## Deviations

- T1 commit d65eeb23 — deviation: none — not fixed: none
- T2 commit 21b4e8c4 — deviation: added CLI wiring coverage and kept check interpretation in decisions.py to respect record ownership — not fixed: none
- review commit 20568f71 — deviation: report known differences between local and remote branch tips so readers can judge whether recent history is current — not fixed: none

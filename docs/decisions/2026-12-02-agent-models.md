# Models for Codex, pi and omp

Date: 2026-12-02. Status: proposed.

## Problem

Forge names models with Claude's words: `haiku`, `sonnet`, `opus`, `fable`. A plan task says `**Model:** sonnet`, reviewers run on `sonnet`, and `builder-model:` picks the builder. In Codex, pi or omp these words do nothing. Reviewers and builders start with no model flag and take the agent's own default, and pi copies the session's model. Muster's `model_tiers` maps the words for handed-off runs, but it is one list for every agent, and Codex and omp name models in different ways.

Jason (2026-12-02): choose models for the other agents the way we do for Claude, with a line per agent; muster takes the same per-agent form.

## Design

1. **One line per agent in the dev-loop file.**

       codex-models: haiku=gpt-5.4-mini sonnet=gpt-5.4 opus=gpt-6.2-sol
       pi-models: haiku=openai/gpt-5.4-mini sonnet=openai/gpt-5.4 opus=anthropic/claude-opus-5-5
       omp-models: sonnet=openai/gpt-5.4 opus=anthropic/claude-opus-5-5

   Words separated by spaces, each `<word>=<model>`, where `<word>` is `haiku`, `sonnet`, `opus` or `fable`. pi and omp models are `provider/model`. Read with `grep -m1 '^<kind>-models:'`. Claude has no line: the words are its own models.

2. **The rule, one sentence, the same in each skill that names a model** (plan, build, review-branch, debug): in Codex, pi or omp, a model word means the model the dev-loop file's `<kind>-models:` line gives that word; when the line or the word is missing, pass no model, as today (pi keeps the session's `--provider` and `--model`). A contract test checks the sentence is identical in each.

3. **Where it applies.**
   - review-branch: the reviewer command gets `-m <model>` (Codex) or `--model <model>` (pi, omp) for `sonnet`.
   - plan: the dispatched builder gets the model for the `builder-model` answer the same way. The builder-model question still offers the words.
   - plan's two plan reviewers, build's implementers and reviewers, and debug's subagents use the harness's own subagent tool. They pass the mapped model when that tool takes one.
   - start: no change (it passes no model for any agent).

4. **Setup asks.** After `builder-model`, `/forge:setup` asks which other agents you use (Codex, pi, omp; any or none). For each one picked, it asks for the model for each word and writes the line. No answer writes no line.

5. **Muster takes the same per-agent form.** A `model_tiers` entry may start with an agent: `codex:sonnet=gpt-6.2-sol`, `omp:opus=anthropic/claude-opus-5-5`. For a run of that agent, its own entry wins, then an entry with no agent (today's form, kept so current settings still work). The same word twice for one agent is refused, as today. `docs/muster/setup.md` says so.

## Cut and why

- **`fable` as a muster tier.** Muster's plans and pipeline use only `haiku`, `sonnet`, `opus` today. Add it when a plan needs it.
- **Muster reading the dev-loop file.** Muster keeps its own settings, as it does for every other key. The two use the same `<word>=<model>` form, so one can be copied to the other for `haiku`, `sonnet` and `opus` (muster has no `fable` and refuses a model with `:` in it).
- **Home choosing a model.** Home passes no model for any agent today.

## Open question

- Does Codex's `spawn_agent` take a model? If not, Codex subagents keep Codex's default. The build checks this live and says what it found.

## Deviations
- T1 commit 92afd05 — deviation: also edited engine/muster/pi.py (step 5 names its message; the Files list left it out) — parked: none
- T2 commit 4e487f8 — deviation: none (the plan's "<builder model> is …" sentence placed right after the desktop omp argv, its first use) — parked: none
- T3 commit fc22125 — deviation: none — parked: none
- review commit ed16db3 — deviation: the Cut list now says a models line copies to model_tiers only for haiku, sonnet and opus — parked: https://github.com/jasonrr/forge/issues/204 https://github.com/jasonrr/forge/issues/205 https://github.com/jasonrr/forge/issues/206

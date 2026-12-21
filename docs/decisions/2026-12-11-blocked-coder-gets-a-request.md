# A blocked coder gets a request

> Superseded in part (2026-12-21): the answer typed into the agent's pane (`decisions.type_prompt`, now `decisions.give_prompt`, which sends by the inbox). Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

## Problem

Issue #436, seen twice in real use (run cards t_7a9b7ff8 on 2026-12-08, t_d17d8979 on 2026-12-11). A role run whose coder writes `BLOCKED.md` and stops gets only a wait card, with its text cut after the first line, and no request:

- a small job (`muster launch --brief --role coder`): `adhoc.deliver`, the idle branch, `working > asking` with "The agent has been idle for 10 minutes and is not finished: the coder is blocked: <first line>";
- a handback coder after a send-back: `adhoc.deliver`, the done branch, `revising > asking` with "The coder is blocked: <first line>".

`muster status --json` lists no request, both Homes draw the row with no Answer block, and `muster reply` refuses ("not a Full access run"). The human can only type into the pane. At auto or yolo a pipeline run's orchestrator is not asked.

## Chosen approach

Reuse, no new kind, no new process:

- **Request kind: `question`, `held: True`**, as `pipeline.stop` and `release` make it, with the header `Blocked`. The inbox, `muster decisions` and both Homes' Answer block already draw and answer it; its owner reads the answer on the flush.
- **Text:** the whole note, read by `pipeline.blocked_note` (its labelled lines Doing, Stuck on, Need, Tried, else every line; redacted by `decisions.redact`, capped as today), after one line naming the run. The wait card's own text is unchanged.
- **Answers:** free text (the note field, as the pipeline's "type a hint instead of tapping"), and one option, **Stop**.
- **Made in the same move** that opens the wait today (`working > asking`, `revising > asking`), only when `BLOCKED.md` exists; an idle run with no note keeps today's wait alone.
- **The answer, read by `adhoc` on the flush** (as `pipeline.act` reads its held question):
  - **Text:** muster types it into the agent's pane as the human's words (`decisions.type_prompt`, with its delivery evidence), then the existing move `asking > working` (a first build) or `asking > revising` (a handback), whose rule says "the answer is the human's own words". The request ends done, and the wait closes as today. A send that does not arrive (the agent is busy or gone) leaves a new copy of the request with the reason on top, as a send-back's retry does (PR #498).
  - **Stop:** the run card is archived: the existing move `any > gone`. Nothing is merged or sent; cleanup takes the run as for any archived run.
- **Every mode goes to the human.** A blocked handback gets the same request as a small job at ask, auto and yolo. The orchestrator is not asked first (decided 2026-12-11, answer A): at step `finished` no code reads an orchestrator's answer (`pipeline.advance` returns there, and a closed run's flush skips it), and a held request is hidden from every channel, so the run would hang with nobody told.

**Choices that need the human's yes:**
1. Reusing the held `question` kind (no new kind).
2. Stop = archive the run card (`any > gone`). The pipeline's `asking > stopped` does not fit here: the `stopped` row asks for a pipeline at step `stopped`.

No new MOVES row.

**Proof:** a walk drives a small job whose coder writes `BLOCKED.md` and stops: one open held question with the whole note, an answer typed, the text reaches the pane (delivery evidence), the stored state is `working`. One more case each: a handback (`asking > revising`) and Stop (`gone`). Closes #436 only when the first passes.

## Cut and why

- Retry with a hint / Publish as it is (in #436's wish list): the typed answer is the hint, and "publish as it is" is a choice the human can type. Fewer options, one path.
- A change to the wait card's text: the request carries the whole note.
- The orchestrator first at auto or yolo for a blocked handback: no step reads its answer after `finished` (see above). No issue is opened for it.
- `muster reply` for a Sandboxed run: the request is the one way in, as for every other Sandboxed question.

## Open questions

None. Approved 2026-12-11: reuse the held question, Stop archives the run card, the two extra buttons cut, and no orchestrator first for a handback.

## Deviations

- T1 commit 11905dd — deviation: the handback branch (revising > asking) got the request in T1 too; answer_blocked ends a request stale when the run left asking (a prompt typed in the pane), so cleanup is never blocked; the retry copy's id is a hash of the original id plus "-retry" (the 16-hex id format) — not fixed: none
- T2 commit d7d299a — deviation: review fixes in the same commit: run.json carries blocked_request: true while a Blocked request is not ended, so the flush reads decisions only for such a run; a tapped Stop archives from asking, working or revising; typed "Stop" is typed into the pane (partial tells a tap from text); an answer already typed ends "Sent", not stale. No test runs the real type_prompt for a non-pipeline coder (the only pane fake is the pipeline walk's): the crash-resume test fakes the multiplexer and launcher.seen — not fixed: none
- review commit 7472041 — deviation: the Stop option is labelled "Stop the run" (a typed "Stop" matched the label "Stop" as a tap and archived the run); a tapped Stop archives only from asking, working or revising, else it ends stale; delivery evidence counts only from the request's creation (`since=` on `type_prompt` and `launcher.seen`, used only here), so a repeated short answer is still typed; the manual (`docs/muster/reference.md`, `setup.md`) and the MOVES copy in `2026-12-07-one-run-state.md` updated — not fixed: none

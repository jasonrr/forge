# A blocked coder gets a request: plan

Goal: a role run whose coder writes `BLOCKED.md` and stops opens a held `question` request with the whole note; a typed answer is typed into the pane as the human's words and the run goes back to work; Stop archives the run card.

**Design:** `docs/decisions/2026-12-11-blocked-coder-gets-a-request.md`

Branch: `feat/blocked-coder-gets-a-request`

Whole-feature verify: `bash scripts/test-engine.sh` (from the repository root; never pytest from the root). Lint: `cd engine && uv run ruff check muster tests`.

Followed (read each before coding): `pipeline.stop` (`engine/muster/pipeline.py` ~line 1925: how a held question is made inside a move with the `make_request` effect, `holds`, `orchestrated`, `page`), `pipeline.act` and `pipeline.answered` (~line 2046, 2174: how the owner reads its held question's answer on the flush), `pipeline.blocked_note` (~line 253), `adhoc.deliver` (`engine/muster/adhoc.py` ~line 224: the idle branch `working > asking` and the done branch `revising > asking`), `decisions.type_prompt` (delivery with evidence) and `decisions.make_feedback(..., failed=)` (the retry copy with the reason on top), `runs.flush` (`engine/muster/runs.py` ~line 353: which function runs for a role run, and the `closed` branch that skips `reconcile`), `effects.py` (the `make_request` and archive effects), MOVES rows `working > asking`, `asking > working`, `asking > revising`, `any > gone` in `states.py`. Rules: `engine/AGENTS.md`. Every move used exists; this plan adds no MOVES row and no request kind.

## Task 1

**A blocked small job asks, and its answer reaches the pane**

**Exists because:** a small job's coder that writes BLOCKED.md and stops gets only a wait card with its first line, and no way to answer (#436).

**Model:** sonnet

**Files:** `engine/muster/adhoc.py` (and `engine/muster/runs.py` only if the flush does not reach the new reader for this run), a new test file `engine/tests/test_blocked_request.py`.

**Interfaces given to Task 2:** `adhoc.BLOCKED_HEADER = "Blocked"`; `adhoc.blocked_request(run, contract)` -> the `request` dict for the `make_request` effect (kind `question`, `held: True`, `wait: None`, `run` as `pipeline.stop` builds it, `questions`: one question with header `Blocked`, the text, one option `Stop` with a description saying it archives the run and nothing is merged or sent, `choices: [["Stop"]]`); `adhoc.answer_blocked(run)` -> reads the newest held `Blocked` question of the run and acts on an answered one.

**Facts from the plan check (traced, use them):**
- `effects.make_request` (`effects.py:77`) works for a role run with `args={"request": {...}, "key": entry["key"], ...}` and NO `save_as`/`patch` (those call `pipeline.load`, which raises for a role run). Effects list `["open_wait", "make_request"]`. The request id is `move_rid(card, n)`, so a replayed move finds it.
- `events.moved` (`events.py:390-396`) runs the effects with `n=0` when the stored state is not in `froms` (a redelivered event): then `create` makes a random id. So check "never two" BEFORE building the args, counting Blocked questions that are `open` or `answered`.
- An answer from `muster decisions answer <id> --text T` / `--choice Stop` (`inbox.py:243`) sets status `answered` and `answer = {<question text>: value}` (`gateway.compose`): read the value as `list(req["answer"].values())[0]`, as `pipeline.answer` does (`pipeline.py:2031`). Nothing else (execute, gateway, inbox.sweep) acts on an answered held question, so `answer_blocked` must end it.
- Call `answer_blocked` from `runs.flush` right after `adhoc.end_wait(load(card))` (`runs.py:~390`), guarded by `run.get("role")` and stored state name `asking` (cheap: no decisions read otherwise). It then runs for a small job (card ready) and for a handback (card done, `closed=True`, whose branch skips `reconcile`).
- In `answer_blocked`: if the stored state is not `asking`, end any open or answered Blocked question as `stale` (a run that left asking another way must not keep a request: cleanup refuses a run with one). Type only while the stored state is `asking`.
- The move after a delivered answer: `events.moved(card, ("asking",), "revising" if events.status(card) == "done" else "working", {"event": "answer"}, ["close_wait"])`, as `adhoc.close_note_wait` picks its target (`adhoc.py:183-201`). The typed answer's own prompt hook may move it first: the `froms` guard makes the second a no-op.
- Stop: one move `events.moved(card, ("asking",), "gone", {"status": "archived"}, ["set_card", "close_wait"])` (`any > gone` is legal), not a bare `kanban archive`. If the MOVES row text for `any > gone` says "by hand" only, add "or a Stop answer to a blocked coder's question".
- The retry copy: create it with a deterministic rid (from the original id plus "-retry", as `decisions.create` accepts `rid`), then end the original, so a crash between them makes no second copy.
- `pipeline.blocked_note` and `pipeline.BLOCKED`: import `pipeline` lazily inside `adhoc` functions (pipeline imports adhoc at the top).
- A coder that leaves its BLOCKED.md in place gets a new question at its next idle cycle once the last one ended: accepted, as today's wait card behaves.

**Steps, test first:**

1. Test (`test_blocked_request.py`, building a small job the way `engine/tests/test_role_runs.py` does and reusing its fixtures by import with `# noqa: F401 - fixture`; `engine/tests/test_blocked_revision.py` has `note`, `coder` and `flush_stop` helpers for a blocked note): the coder writes a BLOCKED.md with Doing, Stuck on and Need lines (Need holding three choices A/B/C) and stops; the flush runs until the idle page (move the clock past `adhoc.IDLE_AFTER` as those tests do). Assert: the stored state is `asking`; exactly one open request for the run, kind `question`, `held` true, header `Blocked`, whose text holds every line of the note (all three choices); `muster status --json` (`status.snapshot()`) lists it under `requests`.
2. Then answer it with text (as a human does: `decisions.answer_part` or the function `muster decisions answer <id> --text` calls; read `inbox.py`), run the flush: the typed text reached the pane (the fake multiplexer's prompt record, and delivery evidence as `decisions.type_prompt` waits for it: read how tests of `_send` make the evidence appear), the request is done, and the stored state is `working`.
3. A second test: answer Stop: the stored state is `gone` (the run card archived) and nothing was typed.
4. A third: the pane's agent is gone when the answer arrives: the request ends, and a new open `Blocked` question for the run starts with the reason (e.g. "Not sent: the agent's session is gone"), as `make_feedback(failed=)` does.
5. Code:
   - In `adhoc.deliver`'s idle branch: when the role's `BLOCKED.md` exists (`pipeline.blocked_note(roles.resolve(run))` or `blocked_reason` is not None), the same `events.moved(card, ("working",), "asking", ...)` call also makes the request: add the `make_request` effect and its args as `pipeline.stop` passes them (read `effects.make_request`: it may save the request id; give it what it needs for a run with no pipeline state). The text: one line "The <role> of <run title> is blocked. Type your answer: muster types it into the agent's pane as your words." then a blank line and `pipeline.blocked_note(contract)`. Never two: if an open `Blocked` question exists for the run, make none.
   - `answer_blocked(run)`, called on every flush for a role run (find where `runs.flush` calls `adhoc.reconcile`; call it before reconcile; and make sure the `closed` branch reaches it too if a role run at `asking` can be closed): for the newest held `Blocked` question whose status is `answered`:
     - text: `decisions.type_prompt(req["id"], decisions.run_of(card), text)`. None (delivered): move `asking > working` (`events.moved` or `states.move`, as the code that leaves `asking` today does: read the branch of `deliver` that moves `("asking",) -> "working"`), close the wait (`close_wait` effect), and end the request done with outcome "↩️ Sent\nThe agent received your answer.". A why: end the request done with that why, and make a new copy (`decisions.create` with the same fields, `retry_of`, text prefixed with `**<why>.**`).
     - Stop: end the request done with "⏹ Stopped\nThe run is archived; nothing was merged or sent." and archive the run card the way a hand archive does (`core.kanban("archive", card)`; the next flush's `states.outside` makes the move `any > gone`), or call the move directly if the code has a helper; read `states.outside`.
   - Use `decisions.transition` for request status changes, as the pipeline does.

**Verify:** `bash scripts/test-engine.sh tests/test_blocked_request.py tests/test_role_runs.py tests/test_state_walk.py tests/test_states.py tests/test_decisions.py`

## Task 2

**A blocked handback asks too, and a pipeline's orchestrator gets it first at auto or yolo**

**Exists because:** a coder sent back after a review (`revising > asking`, `adhoc.deliver`'s done branch) that writes BLOCKED.md gets only a wait card, and at yolo its orchestrator is never asked (#436's first sighting, run card t_7a9b7ff8).

**Model:** sonnet

**Files:** `engine/muster/adhoc.py`, `engine/tests/test_blocked_request.py`.

**Interfaces:** `adhoc.blocked_request` and `adhoc.answer_blocked` from Task 1; `pipeline.holds`, `pipeline.orchestrated`, `orchestrator.classify` as `pipeline.stop` uses them.

**Steps, test first:**

1. Test: a send-back run (the walk helper `sent_back_run` in `engine/tests/test_state_walk.py`, or the fixtures `test_role_runs.py` uses for a revision) whose coder writes BLOCKED.md and stops: one open held `Blocked` question with the whole note; answer with text; flush: typed into the pane, stored state `revising`.
2. Test: the same for a pipeline run launched with mode yolo (read how `tests/test_pipeline_*.py` set a run's mode and fake the orchestrator; `grep -n "holder" engine/tests/*.py`): the request has `holder: "orchestrator"` and the orchestrator is asked (`pipeline.orchestrated` called, its fake records it); the human is paged only when the orchestrator does not answer, as for a blocked task.
3. Code: in `deliver`'s done branch, the `events.moved(card, ("revising",), "asking", ...)` for a blocked note also makes the request (same as Task 1). For a pipeline run, decide the holder with `pipeline.holds(run, state, adhoc.BLOCKED_HEADER, klass)` where `klass = orchestrator.classify("coder-blocked", False)` (check the code name `pipeline.BLOCKED` uses for a blocked coder), set `holder: "orchestrator"` when held, skip `open_wait` when held (as `pipeline.stop` does), and after the move call `pipeline.orchestrated(run, state, req, klass)`; if it returns False, page the human (`pipeline.page` or `open_wait`, as stop does). `answer_blocked` moves `asking > revising` when the run was revising (read the stored state's previous name, or the run's `revising` fact as `states.facts` reads it).

**Verify:** `bash scripts/test-engine.sh tests/test_blocked_request.py tests/test_role_runs.py tests/test_state_walk.py tests/test_pipeline_loop.py tests/test_states.py`

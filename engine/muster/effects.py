"""effects: every write a move of states.move makes outside run.json's state key, each declared with its kind
(design docs/decisions/2026-12-10-one-stored-run-state.md). A checked effect reads first and acts only when its result
is not there, so it is safe to run twice. A once effect cannot be read back: states.finish saves its name before it runs,
and a replay skips it. An effect is called fn(card, args, n) and reads what is not in args with runs.load(card) when it
runs. This module imports states only inside function bodies: states imports it at load."""

import functools

KINDS = ("checked", "once")
TIMEOUT = 60  # s each outside call of an effect may take
EFFECTS = {}  # name -> (kind, fn)


def effect(kind):
    """Register fn under its own name with its kind."""
    if kind not in KINDS:
        raise ValueError(f"effect kind {kind!r}: one of {KINDS}")

    def register(fn):
        if fn.__name__ in EFFECTS:
            raise ValueError(f"effect {fn.__name__} is registered twice")
        @functools.wraps(fn)
        def limited(card, args, n):
            from . import core  # lazy: see the module docstring

            with core.limited(TIMEOUT):  # the design's 60 s for each outside call (gh, the multiplexer)
                return fn(card, args, n)
        EFFECTS[fn.__name__] = (kind, limited)
        return limited
    return register


# The effects of the pipeline's moves (muster/pipeline.py, adhoc.launch_run and adhoc.recover). Each reads first.


@effect("checked")
def set_blocked(card, args, n):
    """Keep run.json "blocked" for a run with a stored state: set from args "kind" (default needs_input) and "text" when
    args["status"] is "blocked" and the run is active, cleared by every other status. It writes nothing else."""
    from . import states  # lazy: see the module docstring

    if states.name_of(card) is None:
        return
    if args["status"] != "blocked":
        states.block(card, None)
    elif states.standing(card) == "active":
        states.block(card, {"kind": args.get("kind") or "needs_input", "text": args["text"]})


# A move that a crash cut off before set_card was renamed names it in its journal (state.next.effects and done), and a
# lost effect names it in its problem's redo.effect: the old name runs the same effect.
EFFECTS["set_card"] = EFFECTS["set_blocked"]


@effect("checked")
def end_request(card, args, n):
    """Each [rid, froms, to, fields] of args["end"]: the request moved to `to` with fields, only from one of froms
    (decisions.transition), so a replay finds it moved and leaves it."""
    from . import decisions  # lazy: see the module docstring

    for rid, froms, to, fields in args["end"]:
        decisions.transition(rid, tuple(froms), to, **fields)


@effect("checked")
def make_request(card, args, n):
    """decisions.create(args["request"] without its "kind"), id decisions.move_rid(card, n), so a replay finds the first. With
    no move (n 0), args "rid" when given (decisions.settled), so a second mover finds the first card. With "save_as", its id goes into that key of the steps record."""
    from . import decisions  # lazy: see the module docstring

    fields = dict(args["request"])
    req = decisions.create(fields.pop("kind"), card, rid=decisions.move_rid(card, n) if n else args.get("rid"), **fields)
    if args.get("save_as"):
        save_step(card, {"patch": {args["save_as"]: req["id"]}}, n)


@effect("checked")
def post_review(card, args, n):
    """The review that is due, args["due"] (run.json "review_due"), which inbox.reviews lists. A move saved before
    pull request 3, part 2 also holds args["review"], the fields of an old review: nothing reads them."""
    from . import states  # lazy: see the module docstring

    if args.get("due"):
        states.keep(card, "review_due", args["due"])


@effect("checked")
def end_reviews(card, args, n):
    """The review that is due ends (run.json "review_due"), but the one of the commit args["keep"] (states.end_due)."""
    from . import states  # lazy: see the module docstring

    states.end_due(card, args.get("keep"))


@effect("checked")
def note_merged(card, args, n):
    """A pull request merged outside muster, recorded where states.build_fact reads it: each open or answered build
    request ends stale, then a done build request (id decisions.move_rid, so a replay finds it) has the result
    merged (decisions.ended_as). Its answer "by": "outside" keeps release.tapped from reading it as muster's own merge."""
    from . import decisions  # lazy: see the module docstring

    outcome = args.get("outcome") or decisions.MERGED_OUTSIDE.format(url=args["url"])
    for r in decisions.for_run_card(card, "build"):
        if r["status"] in decisions.PENDING:
            decisions.transition(r["id"], decisions.PENDING, "stale",
                                 outcome=args.get("outcome") or "The pull request was merged outside muster.")
    req = decisions.create("build", card, rid=decisions.move_rid(card, n), status="done", pr=args["url"],
                           head=args["head"], base=args["base"], answer={"by": "outside"},
                           **decisions.ended_as("merged", outcome))
    decisions.save(req)  # create writes to decisions/; a done request belongs in archive/


@effect("checked")
def merge_request(card, args, n):
    """Carry out the build request make_request made (id decisions.move_rid, or the newest by its head and answer), as
    decisions.execute does, only while it is still answered and GitHub does not read its pull request merged: a replay
    finds it executing or ended, and decisions.recover settles one a death left executing. A pending Stop permits
    readback without finishing the move. GitHub unread raises during ordinary replay so finish can try again."""
    import os

    from . import decisions, pipeline, stopping  # lazy: see the module docstring

    want = args["request"]
    req = next((r for r in decisions.for_run_card(card, "build") if r["id"] == decisions.move_rid(card, n) or not n and
                r.get("head") == want["head"] and r.get("answer") == want["answer"]), None)
    if req is None or req["status"] not in ("answered", "executing"):
        stopping.check(card)
        return
    if req["status"] == "executing" and not stopping.cancelled(card):
        return
    merged = pipeline.merged_on_github(req["pr"])
    stopping.check(card)
    if merged is None:
        raise RuntimeError(f"{req['pr']}: GitHub could not be read")
    if merged or req["status"] != "answered":
        return
    decisions.execute(req["id"], f"cli:{os.getpid()}")  # never raises; a failed merge comes back as a fresh card


@effect("checked")
def open_wait(card, args, n):
    """The run's wait, as events.open_wait makes one: "detail", "key" (default <card>:pipeline:<the steps record's
    request>), "opened" (what opened it, a word of decisions.OPENED; default "step") and "ask" (the agent's questions). A
    wait that fails to open is logged: events.moved checks that the run has one, and the entry stays."""
    from . import adhoc, events, pipeline, runs  # lazy: see the module docstring

    key = args.get("key") or f"{card}:pipeline:{pipeline.load(card)['request']}"
    try:
        events.open_wait(adhoc.as_link(runs.load(card)), detail=args.get("detail"), key=key,
                         opened=args.get("opened") or "step", ask=args.get("ask"))
    except runs.ERRORS as error:
        runs.log(f"{card} move {n}: the wait is not opened: {error}")


@effect("checked")
def close_wait(card, args, n):
    """End the run's open wait, when it has one."""
    from . import events  # lazy: see the module docstring

    events.close_wait(card, args.get("event") or "move")


@effect("checked")
def end_revision(card, args, n):
    """A pull request ended: no revision or held Blocked question remains due."""
    from . import adhoc, decisions, progress

    (progress.activity(card) / "revision").unlink(missing_ok=True)
    for req in adhoc.blocked_questions(card, *decisions.PENDING):
        decisions.transition(req["id"], decisions.PENDING, "stale", outcome="The pull request ended.")
    adhoc.mark_blocked(card, False)


@effect("checked")
def touch(card, args, n):
    """The activity file args["name"] (review or revision), with args "url" as its text, unless it changed at or after
    args["at"], the time the move was asked for."""
    from . import progress  # lazy: see the module docstring

    path = progress.activity(card) / args["name"]
    if path.is_file() and path.stat().st_mtime >= args["at"]:
        return
    progress.touch(card, args["name"], args.get("url"))


@effect("checked")
def save_step(card, args, n):
    """args["patch"] into the steps record as it is now: a patch, so a session record saved since the move is kept."""
    from . import pipeline  # lazy: see the module docstring

    state = pipeline.load(card)
    if any(state.get(k, object()) != v for k, v in args["patch"].items()):
        pipeline.save(card, {**state, **args["patch"]})


def root_publication(text, *, script):
    """Split only when the rendered evidence would exceed GitHub's issue body or comment limit."""
    from . import pipeline

    if len(text.encode("utf-8")) <= 64_000:  # leave space for the publication marker
        yield text
        return
    if not script:
        while text:
            end = text.rfind("\n", 0, 8192) + 1 if len(text) > 8192 else len(text)
            end = end or 8192
            yield text[:end]
            text = text[end:]
        return
    fence = text.rsplit("\n", 1)[-1]
    heading, script = text[:-len(fence)].rsplit(f"\n{fence}sh\n", 1)
    lead = heading + ("The script continues in the following comments. Copy the blocks in order. "
                      "Where a block says it continues a line, join it to the previous block without a newline.\n\n")
    while len(script) > 8192:  # even four-byte characters and worst-case fences fit with the heading
        end = script.rfind("\n", 0, 8192) + 1
        if not end:
            end = 8192
        yield lead + pipeline.root_script(script[:end])
        lead = "Reproduction script continued" + (", continuing the previous line" if script[end - 1] != "\n" else "")
        lead += ".\n\n"
        script = script[end:]
    if script:
        yield lead + pipeline.root_script(script)


@effect("checked")
def publish_root(card, args, n):
    from . import core, publish

    record = args["record"]
    run = {"repo": record["repo"]}
    fallback = bool(args.get("fallback"))
    text = core.display(record["text"]) if fallback else record["text"]
    title = core.display(record["title"]) if fallback else record["title"]
    parts = iter(root_publication(text, script=not fallback))
    text, marker = next(parts), record["marker"]
    if record["issue"]:
        url, holds = str(record["issue"]), False
    else:
        url, holds = publish.open_issue(run, title, text, marker, record["since"])
    if not holds:
        publish.issue_comment(run, url, text, marker)
    for i, part in enumerate(parts, 2):
        publish.issue_comment(run, url, part, f"{marker}-part-{i}")


@effect("checked")
def end_failed_deploy(card, args, n):
    from . import release

    release.ended(*args["deploy_end"])


@effect("checked")
def close_root(card, args, n):
    from . import pipeline, runs

    if args.get("deploy_end"):
        end_failed_deploy(card, args, n)
    pipeline.close_orchestrator(runs.load(card), pipeline.load(card))


@effect("checked")
def close_sessions(card, args, n):
    """Close the tabs of the step's sessions that are still recorded, then clear them. A role run has one session, its
    pane: that tab is closed (a tab that is already gone is logged, not an error) and its session credential goes."""
    from . import core, launcher, multiplexers, pi, pipeline, runs, stopping  # lazy: see the module docstring

    if not pipeline.exists(card):
        run = runs.load(card)
        if run.get("pane"):
            try:  # read first: only the run's own agent is closed, never a pane that is gone or that runs another agent
                launch = run.get("launch") or {}
                multiplexer = multiplexers.of(launch)
                agent = multiplexer.agent(run["pane"])
                if agent is not None and launch.get("name") and launch.get("path") and launcher.is_ours(agent, launch):
                    multiplexer.close_tab(run["pane"])
            except core.CommandError as error:
                runs.log(f"{card}: could not close pane {run['pane']}: {error}")
        pi.forget(runs.run_dir(card))
        return
    state = pipeline.load(card)
    if state["sessions"]:
        pipeline.close_tabs(runs.load(card), state["sessions"], stopping_sensitive=True)
        with stopping.locked(card):
            stopping.check(card)
            pipeline.save(card, {**state, "sessions": []})


@effect("checked")
def end_pipeline_questions(card, args, n):
    from . import pipeline_quiet

    pipeline_quiet.end_questions(card)


@effect("checked")
def restart_session(card, args, n):
    from . import adhoc, pipeline_quiet, runs, states, stopping

    try:
        pipeline_quiet.restart_session(card, args)
    except stopping.Cancelled:
        raise
    except (*runs.ERRORS, RuntimeError) as error:
        states.problem(card, "failing", f"Restart could not confirm closure. {adhoc.said(error)}. "
                       f"Run muster recover {card} to retry.", what="move")
        raise


@effect("checked")
def stop_sessions(card, args, n):
    from . import core, pi, pipeline, runs, stopping

    run = runs.load(card)
    if run.get("pipeline"):
        state = pipeline.load(card)
        launch = run.get("launch") or {}
        records = [*state["sessions"]]
        if state.get("orchestrator"):
            records.append(state["orchestrator"])
        # run.json is written before the steps record. Use the newer mirror when both describe that same launch.
        mirror_pane = launch.get("pane") or run.get("pane")
        mirror = next((rec for rec in state["sessions"]
                       if mirror_pane and rec.get("settings") and rec["settings"] == launch.get("settings")), None)
        mirror_only = {**launch, "pane": mirror_pane} if mirror_pane and mirror is None else None
        if mirror_only:
            records.append(mirror_only)
        errors = []
        for rec in records:
            saved = {**rec, **launch, "pane": mirror_pane} if rec is mirror else rec
            try:
                stopping.close_session(saved)
            except (core.CommandError, RuntimeError, OSError) as error:
                errors.append(f"{saved.get('role', 'session')} {saved.get('pane')}: {error}")
                continue
            if saved.get("settings"):
                pi.forget(runs.run_dir(card), saved["settings"])
            if rec is state.get("orchestrator"):
                state["orchestrator"] = None
            elif rec in state["sessions"]:
                state["sessions"].remove(rec)
            pipeline.save(card, state)
            if rec is mirror or rec is mirror_only:
                runs.patch(card, launch={**launch, "pane": None}, pane=None)
        if errors:
            raise RuntimeError("; ".join(errors))
    else:
        launch = run.get("launch") or {}
        stopping.close_session({**launch, "pane": launch.get("pane") or run.get("pane")})
        pi.forget(runs.run_dir(card))
        runs.patch(card, launch={**launch, "pane": None}, pane=None)


@effect("checked")
def stop_pr(card, args, n):
    from . import decisions, runs, stopping

    if pr := stopping.disarm_pr(card, runs.load(card)):
        outcome = f"GitHub confirmed the pull request merged: {pr['url']}"
        for req in decisions.for_run_card(card, "build"):
            if req.get("pr") == pr["url"] and (req["status"] == "executing" or decisions.result_of(req) == "queued"):
                decisions.transition(req["id"], ("executing", "done"), "done",
                                     **decisions.ended_as("merged", outcome))
        note_merged(card, {"url": pr["url"], "head": pr["headRefOid"], "base": pr["baseRefName"], "outcome": outcome}, n)
        decisions.update(args["stop_rid"], merged_pr=pr["url"])


@effect("checked")
def stop_requests(card, args, n):
    from . import decisions, events, runs, stopping

    source = stopping.load(card).get("source")
    runs.cancel_events(card)
    events.close_wait(card, "The run is stopping.")
    for req in decisions.for_run_card(card):
        if req["id"] == source or req["kind"] == "cleanup" or req.get("release") and req.get("ask") != "root-cause" and (
            req["release"].get("ask") != "merge" or req["status"] == "executing"
        ):
            continue
        if decisions.result_of(req) == "queued":
            decisions.transition(req["id"], ("done",), "stale", result=None,
                                 outcome="GitHub confirmed the pull request is no longer queued.")
        if req["status"] in decisions.OPEN:
            outcome = ("The run is stopping. An admitted operation may already have run."
                       if req["status"] == "executing" else "The run is stopping. The request was cancelled.")
            decisions.transition(req["id"], decisions.OPEN, "stale", outcome=outcome)


@effect("checked")
def stop_step(card, args, n):
    from . import lands, pipeline, release, runs, states, stopping

    run = runs.load(card)
    req = stopping.load(card)
    if not run.get("pipeline"):
        states.block(card, None if req.get("merged_pr") else {"kind": "needs_input", "text": "Stopped"})
        return
    state = pipeline.load(card)
    if state.get("step") == "stopped":
        return
    if req.get("merged_pr"):
        outcome = "Merge already completed; sessions closed; worktree retained."
    elif req.get("pr_state") == "OPEN":
        outcome = f"The pull request stays a draft: {req['pr_url']}"
    elif req.get("pr_state") == "CLOSED":
        outcome = "The pull request is closed."
    else:
        outcome = "No pull request was opened." + pipeline.saved(card)
    if run.get("deploy") and state["step"] == "debug":
        release.unfound(run["deploy"], "the debugger was stopped before it found one")
    pipeline.post_orchestrator_answers(run, state)
    text = f"The pipeline was stopped by {pipeline._who(state)} at {pipeline.where(state)}. {lands.stopped_says(run) or outcome}"
    states.block(card, None if req.get("merged_pr") else {"kind": "needs_input", "text": text})
    save_step(card, {"patch": {**dict.fromkeys(("request", "why", "code", "detail", "decision", "by", "asking")),
                               "step": "stopped"}}, n)

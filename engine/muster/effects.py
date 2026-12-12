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

            with core.limited(TIMEOUT):  # the design's 60 s for each outside call (gh, hermes kanban, the multiplexer)
                return fn(card, args, n)
        EFFECTS[fn.__name__] = (kind, limited)
        return limited
    return register


# The effects of the pipeline's moves (muster/pipeline.py, adhoc.launch_run and adhoc.recover). Each reads first.


@effect("checked")
def set_card(card, args, n):
    """The run card to args["status"]: done (args "text" the summary, "wake" switches the run's mode first, as a
    pull request waiting for review does), blocked (from ready only: hermes routes a second same-kind block to triage;
    "kind", default needs_input, "text"; "ping" switches a wake-only run to notify+wake first, "event" reads the
    block back), ready (from blocked only) or archived. For a run with a stored state it also keeps run.json's blocked:
    set when it blocks an active run, cleared by every other status. Pull request 3 takes the card writes out of this
    effect; the block stays its work."""
    from . import core, events, states  # lazy: see the module docstring

    status = args["status"]
    if states.name_of(card) is not None:  # the block follows the card: set from active only, cleared by any other status
        if status != "blocked":
            states.block(card, None)
        elif states.standing(card) == "active":
            states.block(card, {"kind": args.get("kind") or "needs_input", "text": args["text"]})
    try:
        now = events.status(card)
    except core.CommandError as error:
        if status == "archived" and "no such task" in str(error):  # a card deleted by hand: nothing to archive
            return
        raise
    if now == status:
        return
    if status == "done":
        if args.get("wake"):
            core.switch_mode(card, "notify+wake", "wake")
        core.kanban("complete", card, "--summary", args["text"], timeout=60)
        events.expect(card, "done", "complete")
    elif status == "blocked":
        if now == "ready":
            if args.get("ping"):  # the block pings the human: a wake-only run switches first
                core.switch_mode(card, "wake", "notify+wake")
            core.kanban("block", "--kind", args.get("kind") or "needs_input", card, args["text"], timeout=60)
            if args.get("event"):
                events.expect(card, "blocked", args["event"])
    elif status == "ready":
        if now == "blocked":
            core.kanban("unblock", card, timeout=60)
    else:
        core.kanban("archive", card, timeout=60)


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
    """The review card args["review"] (cards.post's key, title, body and text): its key finds the one an earlier try made.
    args["due"] is the review that is due (run.json "review_due")."""
    from . import cards, states  # lazy: see the module docstring

    if args.get("due"):
        states.keep(card, "review_due", args["due"])  # the record first: inbox.reviews reads it, not the card
    cards.post(cards.WAKE, card, **args["review"])


@effect("checked")
def end_reviews(card, args, n):
    """Archive the run's review cards, but those of the commit args["keep"] when given (cards.end_reviews). The review
    that is due ends with them (run.json "review_due"), but the one of the commit to keep (states.end_due)."""
    from . import cards, states  # lazy: see the module docstring

    states.end_due(card, args.get("keep"))  # the record first
    cards.end_reviews(card, args.get("keep"))


@effect("checked")
def note_merged(card, args, n):
    """A pull request merged outside muster, recorded where states.build_fact reads it: each open or answered build
    request ends stale, then a done build request (id decisions.move_rid, so a replay finds it) says merged. Its
    answer "by": "outside" keeps release.tapped from reading it as muster's own merge."""
    from . import decisions  # lazy: see the module docstring

    for r in decisions.for_run_card(card, "build"):
        if r["status"] in ("open", "answered"):
            decisions.transition(r["id"], ("open", "answered"), "stale",
                                 outcome="The pull request was merged outside muster.")
    req = decisions.create("build", card, rid=decisions.move_rid(card, n), status="done", pr=args["url"],
                           head=args["head"], base=args["base"], answer={"by": "outside"},
                           outcome=f"✅ Merged outside muster\n{args['url']} was merged on GitHub, not by muster.")
    decisions.save(req)  # create writes to decisions/; a done request belongs in archive/


@effect("checked")
def merge_request(card, args, n):
    """Carry out the build request make_request made (id decisions.move_rid, or the newest by its head and answer), as
    decisions.execute does, only while it is still answered and GitHub does not read its pull request merged: a replay
    finds it executing or ended, and decisions.recover settles one a death left executing. GitHub unread raises: a
    failed try, which finish runs again."""
    import os

    from . import decisions, pipeline  # lazy: see the module docstring

    want = args["request"]
    req = next((r for r in decisions.for_run_card(card, "build") if r["id"] == decisions.move_rid(card, n) or not n and
                r.get("head") == want["head"] and r.get("answer") == want["answer"]), None)
    if req is None or req["status"] != "answered":
        return
    merged = pipeline.merged_on_github(req["pr"])
    if merged is None:
        raise RuntimeError(f"{req['pr']}: GitHub could not be read")
    if merged:
        return
    decisions.execute(req["id"], f"cli:{os.getpid()}")  # never raises; a failed merge comes back as a fresh card


@effect("checked")
def open_wait(card, args, n):
    """A wait card, as events.open_wait opens one (its marker, claimed by exclusive create, is the check): "detail",
    "key" (default <card>:pipeline:<the steps record's request>), "ask" (the agent's questions), "proposal" and
    "bridged". A wait card that fails to open is logged: the request stands, and the pipeline's page opens it at the
    next flush."""
    from . import adhoc, events, pipeline, runs  # lazy: see the module docstring

    key = args.get("key") or f"{card}:pipeline:{pipeline.load(card)['request']}"
    try:
        events.open_wait(runs.run_dir(card), adhoc.as_link(runs.load(card)), detail=args.get("detail"), key=key,
                         ask=args.get("ask"), proposal=args.get("proposal"), bridged=bool(args.get("bridged")))
    except runs.ERRORS as error:
        runs.log(f"{card} move {n}: no wait card: {error}")


@effect("checked")
def close_wait(card, args, n):
    """Archive the wait card in the run's marker, when there is one."""
    from . import events, runs  # lazy: see the module docstring

    events.close_wait(runs.run_dir(card), args.get("event") or "move")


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


@effect("checked")
def close_sessions(card, args, n):
    """Close the tabs of the step's sessions that are still recorded, then clear them. A role run has one session, its
    pane: that tab is closed (a tab that is already gone is logged, not an error) and its session credential goes."""
    from . import core, launcher, multiplexers, pi, pipeline, runs  # lazy: see the module docstring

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
        pipeline.close_tabs(runs.load(card), state["sessions"])
        pipeline.save(card, {**state, "sessions": []})

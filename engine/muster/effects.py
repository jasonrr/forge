"""effects: every write a move of states.move makes outside run.json's state key, each declared with its kind
(design docs/decisions/2026-12-10-one-stored-run-state.md). A checked effect reads first and acts only when its result
is not there, so it is safe to run twice. A once effect cannot be read back: states.finish saves its name before it runs,
and a replay skips it. An effect is called fn(card, args, n) and reads what is not in args with runs.load(card) when it
runs. This module imports states only inside function bodies: states imports it at load."""

KINDS = ("checked", "once")
EFFECTS = {}  # name -> (kind, fn)


def effect(kind):
    """Register fn under its own name with its kind."""
    if kind not in KINDS:
        raise ValueError(f"effect kind {kind!r}: one of {KINDS}")

    def register(fn):
        if fn.__name__ in EFFECTS:
            raise ValueError(f"effect {fn.__name__} is registered twice")
        EFFECTS[fn.__name__] = (kind, fn)
        return fn
    return register

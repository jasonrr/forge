# Root cause: jasonrr/forge#292

> Superseded in part (2026-12-21): the send-back typed with `hc send`. Why `launcher.prompt_seen` unwraps `<hc from>` and pasted-content wrappers stays. Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: muster does not recognise its own message when it has two wrappers

**Fix `prompt_seen` in `engine/muster/launcher.py` so it removes both wrappers.** It removes only one today.

## What happens

1. Muster sends the feedback with `hc send`. It then waits for proof that the builder got this exact text.
2. The proof is a hash (a short fingerprint of the text). The builder's prompt hook saves it.
3. Two tools add text around the message:
   - `hc send` adds `<hc from="…">…</hc>` when it runs inside an hc terminal.
   - Claude Code then adds `<pasted_content …>…</pasted_content …>` around a long message.
4. `prompt_seen` removes the paste wrapper **or** the hc wrapper, never both (`engine/muster/launcher.py:176`).
5. So it saves the hash of `<hc …>message</hc>`. Muster looks for the hash of `message`. They never match.
6. `type_prompt` waits 10 seconds and says "Delivery could not be confirmed" (`engine/muster/decisions.py:1305-1308`).
7. The retry has the same text. Muster finds no proof of the first send, so it types the message again (`decisions.py:1290`).

## Why no re-review card opened

It is the same fault. A re-review starts only after a send-back that is recorded as delivered. None was recorded.

- `decisions.rereview` stops at `decisions.py:252-254`.
- The regular check, `adhoc.revised`, stops at `engine/muster/adhoc.py:368-370`.

## Evidence

`repro.sh` runs the real send-back code. Only the terminal and the hook call are faked.

| How the message reaches 

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/sh
# Run from the worktree root. Exit 1: the bug is there. Exit 0: it is fixed.
# It runs muster's real send-back code. Only the terminal and GitHub-facing parts are faked.
# Nothing real is touched: muster's data goes to a temporary folder.
set -eu
SRC="${MUSTER_SRC:-$PWD/engine}"   # MUSTER_SRC: try another copy of the engine
PY="$PWD/engine/.venv/bin/python"; [ -x "$PY" ] || PY=python3
TMP="$(mktemp -d "${TMPDIR:-/tmp}/repro.XXXXXX")"; trap 'rm -rf "$TMP"' EXIT
# The Python below the #PY line is read from this file: a sandboxed shell cannot always make a here-document.
code=0
MUSTER_HOME="$TMP" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$SRC" "$PY" -c \
  "import sys; exec(open(sys.argv[1]).read().split(chr(10) + chr(35) + chr(80) + chr(89) + chr(10), 1)[1])" "$0" || code=$?
exit "$code"
#PY
import sys

from muster import adhoc, config, decisions, hosts, launcher, sendback

config.standalone = True
decisions.SEEN_WAIT = 0.2          # the fake hook reports before prompt() returns, so a longer wait adds nothing
adhoc.catch_up = lambda card: None  # git only

PASTE = '\n\n<pasted_content id="ef30">\n%s\n</pasted_content id="ef30">\n'  # Claude Code, for a long prompt
HC = '<hc from="t48">%s</hc>'                                                 # hc send, from inside an hc terminal


def case(name, wrap):
    ledger = "t_" + name
    evidence = config.data_dir() / "runs" / ledger
    evidence.mkdir(parents=True)
    run = {"repo": "o/r", "branch": "fix/x", "base": "main", "worktree": str(evidence), "pane": "p", "title": "x",
           "evidence_dir": str(evidence), "kind": "adhoc", "card": ledger, "host": "herdr-core"}
    decisions.run_of = lambda _: dict(run)
    typed = []

    class Host:
        NAME = "herdr-core"

        @staticmethod
        def agent(pane):
            return {"agent_status": "idle"}

        @staticmethod
        def prompt(pane, text):  # the builder gets it, and its UserPromptSubmit hook runs
            typed.append(text)
            launcher.prompt_seen(evidence, {"prompt": wrap(text), "session_id": "s"})
            return "working"     # hc said started: true

    hosts.of = lambda rec: Host
    req = decisions.create("feedback", ledger, run=run, head="a" * 40, base="main",
                           pr="https://github.com/o/r/pull/1", cycle=2, feedback="Change the label.\n" * 20,
                           status="answered", answer={"action": "send"})
    decisions.execute(req["id"])
    first = decisions.load(req["id"])
    retries = [r for r in decisions.for_ledger(ledger, "feedback") if r["status"] == "open"]
    for r in retries:            # the human taps "Send feedback to builder"
        decisions.transition(r["id"], ("open",), "answered", answer={"action": "send"})
        decisions.execute(r["id"])
    recorded = len(sendback.delivered(decisions.for_ledger(ledger, "feedback")))
    ok = first["status"] == "done" and len(typed) == 1 and recorded == 1
    print(f"{'ok ' if ok else 'BUG'} {name}: first send {first['status']}: {first['outcome'].splitlines()[0]!r}; "
          f"the builder got it {len(typed)} time(s), same text: {len(set(typed)) == 1}; "
          f"send-backs recorded as delivered: {recorded}")
    return ok


results = [case("plain", lambda t: t), case("paste_only", lambda t: PASTE % t), case("hc_only", lambda t: HC % t),
           case("hc_inside_paste", lambda t: PASTE % (HC % t))]
sys.exit(0 if all(results) else 1)
~~~~

## Deviations

- T1 commit e3ee7dd — deviation: none — parked: none

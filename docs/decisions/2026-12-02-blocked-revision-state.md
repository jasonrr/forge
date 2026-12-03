# Root cause: jasonrr/forge#226

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: a blocked revision reads as "revisions pending"

**The run's state never looks at the blocked wait card, and the "revisions pending" rule hides the end of the coder's turn.**
(A wait card is the card muster opens when an agent needs a person.)

The fault is in `engine/muster/progress.py`, in `state()`. The report in forge#226 is correct.

## What happens

1. The human sends the pull request back. Muster records `revision`.
2. The coder writes `BLOCKED.md` and ends its turn. Muster records `stop`.
3. Muster opens a blocked wait card (`engine/muster/adhoc.py:163-171`). This part works.
4. The wait card has no request. A request is a question with answers to pick. `state()` gets only open requests, as `waits` (`engine/muster/status.py:60` and `:78`). So `waits` is empty, and the "Your decision" rule at `progress.py:232` does not apply.
5. The next rule that fits is at `progress.py:242`. It asks only: "Is the send-back newer than the last review?" It does not ask if the coder still works. It returns `revision`.
6. The "turn ended" rule is at `progress.py:251`. The code never gets there.

A blocked coder publishes no new review. So step 5 stays true until a person acts.

**Why Home shows it as running:** Home counts `revision` as work in progress (`herdr/mods/forge/model.js:66`). Home also reads the list of blocked cards, but it looks for the run's own card (`model.js:159` and `:165`). The wait card has a different id, so Home finds no match.

## Evidence

Run `bash 

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/bash
# Run from the worktree root. Shows forge#226: a coder blocked on a revision still reads "revisions pending".
# It makes its own muster home in a temporary folder and removes it. It needs no network and changes nothing else.
# Exit 1: the bug is there. Exit 0: the bug is gone. Exit 2: the script could not set the case up.
set -u
root=$(pwd)
py="$root/engine/.venv/bin/python"; [ -x "$py" ] || py=python3
tmp=$(mktemp -d "${TMPDIR:-/tmp}/repro226.XXXXXX") || exit 2
trap 'rm -rf "$tmp"' EXIT
export MUSTER_HOME="$tmp/home" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/engine"
mkdir -p "$MUSTER_HOME" "$tmp/tree"
printf 'repos = ["o/r=%s"]\nworktrees = "%s"\n' "$tmp/tree" "$tmp" > "$MUSTER_HOME/config.toml"
code='import json, os, sys, time, traceback
from pathlib import Path

try:
    from muster import adhoc, config, core, ledger, progress, runs, status
    config.load_file()
    C, tree, now = "t_0000226a", Path(sys.argv[1]), time.time()
    ledger.save(config.settings["board"], {
        "id": C, "title": "T", "body": "", "status": "done", "assignee": None, "created_at": int(now), "created_by": "",
        "key": None, "block_kind": None, "kinds_blocked": [], "events": 0, "comments": [], "subs": []})
    core.save_json(runs.run_dir(C) / "run.json", {
        "card": C, "repo": "o/r", "title": "T", "branch": "fix/x", "base": "main", "pane": "p1", "role": "coder",
        "verify": "true", "worktree": str(tree), "git_dir": str(tree / ".git"), "workspace": "w", "launched": True,
        "launch": {"clone": str(tree), "branch": "fix/x", "base": "main", "path": str(tree), "host": "herdr-core",
                   "kind": "claude"}})

    def at(kind, ago, text=""):
        f = progress.activity(C) / kind
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        os.utime(f, (now - ago, now - ago))

    def row():
        return next(r for r in status.snapshot(now)["runs"] if r["card"] == C)

    at("launched", 9000, json.dumps({"dir": str(runs.run_dir(C)), "sha256": "x"}))
    at("review", 7200, "https://github.com/o/r/pull/9")
    at("recommended", 7100)
    at("prompt", 3660)    # the send-back reaches the coder
    at("revision", 3660)
    at("tool", 3620)      # the coder works
    working = row()
    (tree / "BLOCKED.md").write_text("Doing: the revision\nStuck on: the pull request body\nNeed: an edit\nTried: gh\n")
    at("stop", 3600)      # the coder ends its turn: the code of muster opens the wait card
    adhoc.deliver(runs.load(C), {"event": "stop", "detail": "", "key": f"{C}:wait:1"})
    wait = runs.wait_card(runs.run_dir(C))
    snap = status.snapshot(now)
    cards = {b["card"]: b for b in snap["blocked"]}
    assert wait in cards, f"no blocked wait card: {wait} {cards}"
    stuck = row()
    (progress.activity(C) / "revision").unlink()  # the control: the same run without the send-back evidence
    control = row()
except Exception:
    traceback.print_exc()
    sys.exit(2)

print("1. coder at work      :", working["state"], "|", working["text"])
print("2. blocked, turn ended:", stuck["state"], "|", stuck["text"])
print("   open wait card     :", wait, "|", cards[wait]["block_kind"], "|", cards[wait]["reason"])
print("   open requests      :", len(snap["requests"]), "| card of the run in `blocked`:", C in cards)
print("3. as 2, no `revision`:", control["state"], "|", control["text"])
Path(sys.argv[2]).write_text(json.dumps(snap))
if working["state"] != "revision":
    print("WRONG: a coder at work must still read `revision`")
    sys.exit(1)
if stuck["state"] == "revision":
    print("BUG: the coder is blocked and its turn ended, but the run still reads `revision`")
    sys.exit(1)
print("OK: the stuck run no longer reads `revision`")
'
"$py" -c "$code" "$tmp/tree" "$tmp/status.json"
result=$?
# What Home draws for case 2, when node is there.
if [ -s "$tmp/status.json" ] && command -v node >/dev/null; then
  node --no-warnings --input-type=module -e '
    const { runs, homeRow } = await import(process.argv[1]);
    const { readFileSync } = await import("node:fs");
    const r = runs(JSON.parse(readFileSync(process.argv[2], "utf8")), "files").runs[0];
    const h = homeRow("flight", { run: r, requests: [], agents: [], repo: "r", path: null });
    console.log("Home draws case 2 as  :", "tone", h.tone, "| icon", h.icon);
  ' "$root/herdr/mods/forge/model.js" "$tmp/status.json" || echo "Home's row: not checked (node failed)"
fi
exit $result
~~~~

## Deviations

- T1 commit ffcfcd7 — deviation: none — parked: none

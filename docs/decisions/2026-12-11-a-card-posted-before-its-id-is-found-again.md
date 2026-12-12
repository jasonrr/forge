# Root cause: jasonrr/forge#300

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

What `repro.sh` does not show: it uses the test suite's fake board, so it does not show a real Hermes board, a real process kill or a real failed call to the board.

# Root cause: #300 and #301

**Both bugs are real. They have two different causes.**

- **#300:** the reminder's id is saved too late. If a step fails before the save, nothing knows the card.
- **#301:** the warning's id is usually saved. But no code looks at it after the worktree (the run's folder) is gone.

A crash adds a second way to lose a warning card. In that case its id is not saved at all.

## #300: the reminder card

1. `engine/muster/hold.py:253` sets `rec["reminder"]` only after `cards.post` returns.
2. `cards.post` makes the card, subscribes, blocks it, and then reads it back. A failure in any step after the first leaves a card with no saved id.
3. `cards.post` can give the id early, through `made` (`engine/muster/cards.py:41`). `hold.remind` does not use it.
4. The hold ends in three places: `hold.py:317`, `hold.py:322` and `hold.py:441`. Each one calls `archive(rec["reminder"])`. With no id, `archive(None)` does nothing and gives no error.
5. The hold is then marked finished, so no later pass looks again.

If the hold stays open, the next pass repairs this. `cards.post` finds the same card by its key. The bug needs the hold to end first.

## #301: the warning card

1. `engine/muster/cleanup.py:1274` visits only the targets it finds. A worktree removed by hand is not a target.
2. Only `forget` (`cle

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Repro for #300 and #301. Run from the worktree root. Exits 0 when no card is left behind, 1 while the bug is there,
# 2 when the check itself could not run. It writes only to a temporary folder, and uses the suite's own fakes.
# Usage: repro.sh [pytest arguments]      ENGINE=<folder> checks another copy of engine/.
set -uo pipefail
engine="$(cd "${ENGINE:-engine}" && pwd)" || exit 2
py="${HERMES_PYTHON:-$PWD/engine/.venv/bin/python}"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/repro.XXXXXX")" || exit 2
trap 'rm -rf "$tmp"' EXIT
# Two files: each suite module has automatic fixtures that would change the other one's settings.
cat > "$tmp/test_repro_300.py" <<'PY'
import argparse

import pytest

from muster import core, intake
from tests import test_hold
from tests.test_hold import fake, old_route  # noqa: F401  (fixtures)


# -- #300 -------------------------------------------------------------------------------------------------------------

def reminder_hits(fake, monkeypatch, when):
    """#493's agent is gone, so #494's hold posts its one reminder. `when`: None (all works), "read-back" (the one
    `show` after the block fails), "create" (the process dies once the card is on the board)."""
    test_hold.tick()
    del fake.world.agents[fake.pane(493)]
    key, real, hit = f"muster-hold-reminder:{fake.card_of(494)}", core.kanban, []

    def kanban(*args):
        out = real(*args)
        mine = fake.keys.get(key, [])
        if when == "create" and not hit and args[0] == "create" and key in args:
            hit.append(1)
            raise KeyboardInterrupt
        if when == "read-back" and not hit and args[0] == "show" and args[1] in mine:
            hit.append(1)
            raise core.CommandError("database is locked")
        return out

    monkeypatch.setattr(core, "kanban", kanban)
    if when == "create":
        with pytest.raises(KeyboardInterrupt):
            test_hold.tick()
    else:
        test_hold.tick()
    assert bool(hit) == (when is not None)
    [card] = fake.keys[key]
    return card


def close(fake):
    fake.issues[494].update(state="closed", state_reason="completed")
    test_hold.tick()


def recover(fake):
    assert intake.recover(argparse.Namespace(card=fake.card_of(494), resend=False, adopt=False)) == 0
    test_hold.tick()


@pytest.mark.parametrize("end", [close, recover])
@pytest.mark.parametrize("when", [None, "read-back", "create"])
def test_300_the_reminder_ends_with_its_hold(fake, monkeypatch, when, end):
    card = reminder_hits(fake, monkeypatch, when)
    end(fake)
    rec = test_hold.held(fake, 494)
    test_hold.tick()
    assert rec["finished"] is True
    assert fake.cards[card]["status"] == "archived", f"reminder {card} left {fake.cards[card]['status']}; saved id {rec['reminder']}"
PY
cat > "$tmp/test_repro_301.py" <<'PY'
import json
import shutil
from pathlib import Path

import pytest

from muster import cleanup, core
from tests import test_cleanup
from tests.test_cleanup import cleanup_state, world  # noqa: F401  (fixtures)


# -- #301 -------------------------------------------------------------------------------------------------------------

def removed_by_hand(world):
    shutil.rmtree(world.path)
    world.removed = True


@pytest.mark.parametrize("when", [None, "subscribe", "crash"])
def test_301_a_warning_ends_when_its_worktree_is_removed_by_hand(world, monkeypatch, when):
    Path(world.path).mkdir()
    world.status = "UU a.py\n"
    if when:
        def fails(card, run_card=None):
            raise KeyboardInterrupt if when == "crash" else core.LaunchError("the subscription did not read back")
        monkeypatch.setattr(core, "subscribe", fails)
    if when == "crash":
        with pytest.raises(KeyboardInterrupt):
            test_cleanup.window(world)
    else:
        test_cleanup.window(world)
    [card] = [c for c in world.cards if c.startswith("t_warn")]
    removed_by_hand(world)
    for _ in range(3):
        test_cleanup.tick(world, 5)
    warned = json.loads(cleanup.state_path().read_text())["warned"]
    assert world.cards[card]["status"] == "archived", f"warning {card} left {world.cards[card]['status']}; warned {warned}"


def test_301_control_a_warning_ends_when_its_worktree_becomes_clean(world):
    Path(world.path).mkdir()
    world.status = "UU a.py\n"
    test_cleanup.window(world)
    [card] = world.cards
    world.status = ""
    test_cleanup.tick(world, 5)
    assert world.cards[card]["status"] == "archived"
PY
cd "$engine" || exit 2
check() {
  env -u MUSTER_PANE PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$engine" "$py" -m pytest -q -p no:cacheprovider \
    -p tests.conftest --basetemp="$tmp/t" --rootdir="$tmp" "$tmp"/test_repro_*.py --tb=line "$@"
}
# The healthy paths first: when they fail, the check is broken and says nothing about the bug.
check -k "control or None-" >"$tmp/control.txt" 2>&1 || { cat "$tmp/control.txt"; echo "repro: the healthy paths fail"; exit 2; }
check ${1+"$@"}
code=$?
case $code in
  0) echo "repro: no card is left behind" ;;
  1) echo "repro: BUG PRESENT, a card is left on the board" ;;
  *) echo "repro: the check could not run (pytest exit $code)"; code=2 ;;
esac
exit $code
~~~~

## A note from the run's orchestrator

Use choice 1 of the report: save the key before the post (`scratch/candidate-key.patch`). Choice 2 still fails the 3 crash cases. Archive a warning only when its folder is gone from the disk. Add a test where the worktree list fails and the folder still exists: the warning must stay. `forget` drops the saved entry even when the archive fails. For a folder that is gone, keep the entry, so the next pass tries again. Remove the `ponytail:` note in `engine/muster/cleanup.py`.

## Deviations

- T1 commit 1865091 — deviation: none — not fixed: none
- T2 commit 6dc8e45 — deviation: none — not fixed: none
- T3 commit aba43c9 — deviation: none — not fixed: none
- T4 commit 4547fd0 — deviation: none — not fixed: none

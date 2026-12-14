"""carries: the one-time reads of the card files an older muster left under <data dir>/cards/<folder>/, before the
engine made the run id. Nothing writes that folder, and nothing but this module reads it (tests/test_no_card_write.py)."""
import json
import re
import time

from . import config, core

ID = re.compile(r"t_[0-9a-f]{8}")  # the shape of every id a card had: an id names a file, never a path


def folder():
    return config.data_dir() / "cards"


def left(card):
    """The card file an older muster left for this id, from any folder under cards/ (the setting that named the folder
    is gone), as the old muster saved it; None when there is none, when the id has another shape, or when the file is no
    JSON object. Raises OSError when cards/, a folder under it or the file exists and cannot be read: the source stays,
    and the carry tries again at the next flush."""
    if not ID.fullmatch(card):
        return None
    try:
        folders = sorted(p for p in folder().iterdir() if p.is_dir())
    except FileNotFoundError:
        return None
    for sub in folders:
        try:
            rec = json.loads((sub / f"{card}.json").read_text())
        except (FileNotFoundError, ValueError):
            continue
        if isinstance(rec, dict):
            return rec
    return None


def all_left():
    """Every old card file that is not archived, from every folder under cards/, oldest first.
    A file that cannot be read, is no JSON object or has no number for created_at is skipped."""
    found = []
    for path in folder().glob("*/*.json"):
        try:
            rec = json.loads(path.read_text())
        except (OSError, ValueError) as error:
            core.log("carries", f"skipped unreadable card file {path.name}: {error}")  # one file must not stop the rest
            continue
        if (isinstance(rec, dict) and isinstance(rec.get("created_at"), (int, float))
                and rec.get("status") != "archived"):
            found.append(rec)
    return sorted(found, key=lambda rec: rec["created_at"])


def review_key(key):
    """(run id, commit, cycle or None) of an old review's key `review:<run id>:<commit>[:<cycle>]`, else None."""
    parts = (key or "").split(":")
    return (parts[1], parts[2], parts[3] if len(parts) == 4 else None) if parts[0] == "review" and len(parts) in (3, 4) else None


CARRIED = "cards-carried"  # <data dir>/cards-carried: carry() ran


def carry():
    """Once for a data dir, when muster stops reading these cards: a blocked old activation becomes run.json "activation",
    and the newest live old review of a run that is not gone becomes run.json "review_due". Only a run with a run.json
    (a Full access run too), and only a key the run does not have yet. Then the marker is written and the folder is
    never read for this again. A busy run: no marker, and the next flush tries again. A cleanup warning needs no carry:
    the cleanup pass makes the request of a warning that stands."""
    from . import launcher, runs, states  # lazy

    marker = config.data_dir() / CARRIED
    if marker.exists():
        return
    live = all_left()
    found = {}  # (run id, key of run.json): its value. live is oldest first, so the newest card wins
    for c in live:
        key = c.get("key") or ""
        parts, review = key.split(":"), review_key(key)
        # A one-time reader of an older muster's record, which has no field for this: it reads the words (kept by
        # docs/decisions/2026-12-13-facts-in-fields.md, "Cut and why"). New code saves a field and reads that.
        if key.startswith("muster-activate:") and len(parts) == 3 and c.get("status") == "blocked":
            reason = c["comments"][-1]["body"] if c.get("comments") else ""
            found[parts[1], "activation"] = {
                "kind": "unknown" if reason.startswith("Activation unknown") else "steps", "text": reason, "url": None,
                "head": parts[2], "title": c.get("title") or "", "at": time.time()}
        elif review:
            cycle = review[2] or ""
            found[review[0], "review_due"] = {"head": review[1], "cycle": int(cycle) if cycle.isdigit() else None}
    done = True
    for (run_card, name), value in found.items():
        if not (runs.run_dir(run_card) / "run.json").is_file():
            continue
        try:
            with states.lock(run_card):
                # a key the run has, also one that ended (None), is newer than the card: a second try brings nothing back
                if name not in runs.load(run_card) and not (name == "review_due" and states.standing(run_card) == "gone"):
                    states.keep(run_card, name, value)
        except ValueError:
            continue  # a run.json that is no JSON: no later try reads it either
        except (launcher.LaunchFailure, OSError):
            done = False
    if done:
        marker.write_text("")

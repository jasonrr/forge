"""carries: the one-time reads of the card files an older muster left under <data dir>/cards/<folder>/, before the
engine made the run id. Nothing writes that folder, and nothing but this module reads it (tests/test_no_card_write.py)."""
import json
import re

from . import config

ID = re.compile(r"t_[0-9a-f]{8}")  # the shape of every id a card had: an id names a file, never a path


def folder():
    return config.data_dir() / "cards"


def left(card):
    """The card file an older muster left for this id, from any folder under cards/ (the setting that named the folder
    is gone), as the board saved it; None when there is none, when the id has another shape, or when the file is no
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

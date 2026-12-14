"""The module that owns a record owns its facts (docs/decisions/2026-12-13-facts-in-fields.md, item 2). A key whose name
is its own is named in quotes only in its owner (KEYS), where one function saves it and one reads it. OTHER_RECORDS
counts the places where another record has a key of the same name, so a new use fails."""
import re
from pathlib import Path

import pytest

import muster

ROOT = Path(muster.__file__).parent
KEYS = {"handed_up": "decisions.py", "advised_by": "decisions.py", "verdict": "decisions.py",
        "lens": "pipeline.py", "note_by": "pipeline.py"}  # key: the file of the module that owns it
# pipeline.py: each orchestrator.jsonl line keeps "handed_up" (3), and the steps record and a finding keep "verdict"
# (9); release.py reads the steps record's "verdict" (1).
OTHER_RECORDS = {("pipeline.py", "handed_up"): 3, ("pipeline.py", "verdict"): 9, ("release.py", "verdict"): 1}


def pattern(key):
    return re.compile(rf"""["']{key}["']""")


def named(key):
    """{file under muster/: how often it names key in quotes}, for each file that names it."""
    found = {path.relative_to(ROOT).as_posix(): len(pattern(key).findall(path.read_text()))
             for path in sorted(ROOT.rglob("*.py"))}
    return {name: n for name, n in found.items() if n}


def test_the_pattern_sees_both_quotes_and_no_other_word():
    assert len(pattern("verdict").findall("""x["verdict"] or x.get('verdict') or verdict_of(x) or "verdicts" """)) == 2


@pytest.mark.parametrize("key", KEYS)
def test_only_the_owner_names_the_key(key):
    got = named(key)
    assert KEYS[key] in got  # its owner saves and reads it
    assert {name: n for name, n in got.items() if name != KEYS[key]} == {
        name: n for (name, k), n in OTHER_RECORDS.items() if k == key}


# A question's header is words for a person; which question it is, is its ask (decisions.ask_of). The readers that are
# left: an agent's own question in bridge.py and claude.py, the question file an orchestrator reads in pipeline.py, and
# decisions.old_request and carry_facts, which issue #585 deletes. The walk with other words reaches no request that a
# crash left behind (pipeline.stop finds it again), so the source is checked here.
HEADER_READ = re.compile(r"""(?:\[|\.get\()["']header["']""")
HEADER_READERS = {"bridge.py": 1, "claude.py": 1, "decisions.py": 3, "pipeline.py": 1}


def test_no_other_code_reads_a_questions_header():
    found = {path.relative_to(ROOT).as_posix(): len(HEADER_READ.findall(path.read_text()))
             for path in sorted(ROOT.rglob("*.py"))}
    assert {name: n for name, n in found.items() if n} == HEADER_READERS


# Words for a person that the engine read as a fact, where no walk with other words reaches the reader: each pattern,
# with the files that may still name it. Those are only the one-time readers that issue #585 deletes.
WORDS_READ = {
    "a problem row's text": (re.compile(r"""\[["']text["']\]\.startswith|in p\[["']text["']\]"""), {}),  # what or key
    "a lens in a summary": (re.compile(r"\[recheck\]"), {}),  # pipeline.lens_of
    "the mark of a note": (re.compile(r"\\u2063|\u2063"), {"pipeline.py": 1}),  # pipeline.note_by; OLD_BY_ORCH
    "the advice in a pick": (re.compile(r"\bAGAIN in\b"), {"decisions.py": 1}),  # a question's again; old_question
    "the busy words of a re-review": (re.compile(r"startswith\((?:decisions\.)?BUSY_RUN"), {}),
    "a refusal's words": (re.compile(r"""["'] is CLOSED["']"""), {}),  # decisions.closed reads refusal's code
    "the words of a checkout that cannot be kept": (re.compile(r"""["']cannot preserve["'] (?:not )?in """), {}),  # preservable
    "the first word of a file's reason": (re.compile(r"""why\.startswith\(["']no ["']\)"""), {}),  # pipeline._read_file's code
}


@pytest.mark.parametrize("words", WORDS_READ)
def test_no_code_reads_these_words(words):
    pattern, allowed = WORDS_READ[words]
    found = {path.relative_to(ROOT).as_posix(): len(pattern.findall(path.read_text()))
             for path in sorted(ROOT.rglob("*.py"))}
    assert {name: n for name, n in found.items() if n} == allowed

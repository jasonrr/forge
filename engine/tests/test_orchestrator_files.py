"""The orchestrator's question and answer files, and a role's whole blocked note."""
import json
import os
from pathlib import Path

import pytest

from muster import adhoc, core, pipeline
from tests.test_pipeline_loop import (
    pipe,  # noqa: F401 - fixture
    run,
    state,
)
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

CHOICES = ["Retry", "Skip"]


def put(tmp_path, data, name="a.json"):
    path = tmp_path / name
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


def test_read_answer_cleans_every_key(tmp_path):
    path = put(tmp_path, {"choice": " Retry ", "note": "  a\n  b  ", "reason": "x   y\nz ghp_" + "a" * 36,
                          "remembered": None, "lean": "Retry"})
    got, why = pipeline.read_answer(path, CHOICES)
    assert why is None
    assert got == {"choice": "Retry", "note": "a\n  b", "reason": "x y z [redacted]", "remembered": "",
                   "looked": "", "lean": "Retry"}


def test_read_answer_accepts_ask(tmp_path):
    assert pipeline.read_answer(put(tmp_path, {"choice": "ask"}), CHOICES)[0]["choice"] == "ask"


def test_read_answer_refuses_a_choice_not_listed(tmp_path):
    assert pipeline.read_answer(put(tmp_path, {"choice": "Merge"}), CHOICES) == (
        None, "the answer's choice 'Merge' is not one of the choices")


def test_read_answer_refuses_a_number(tmp_path):
    got, why = pipeline.read_answer(put(tmp_path, {"choice": "Retry", "reason": 5}), CHOICES)
    assert got is None and why == "the answer's reason is not text"


def test_read_answer_refuses_bad_files_without_raising_or_blocking(tmp_path):
    good = put(tmp_path, {"choice": "Retry"}, "good.json")
    link = tmp_path / "link.json"
    link.symlink_to(good)
    fifo = tmp_path / "fifo.json"
    os.mkfifo(fifo)
    for path in (put(tmp_path, "not json"), put(tmp_path, "[1]"), put(tmp_path, "[" * 70000), link, fifo,
                 put(tmp_path, " " * (pipeline.ANSWER_MAX + 1), "big.json"), tmp_path / "missing.json"):
        got, why = pipeline.read_answer(path, CHOICES)
        assert got is None and why, path


def test_write_private_replaces_a_planted_link(tmp_path):
    target = tmp_path / "target"
    target.write_text("keep")
    path = tmp_path / "sub" / "f.md"
    path.parent.mkdir()
    path.symlink_to(target)
    pipeline.write_private(path, "new")
    assert target.read_text() == "keep" and not path.is_symlink() and path.read_text() == "new"
    pipeline.write_private(path, "newer")
    assert path.read_text() == "newer"


def question():
    return {"header": "Pipeline", "text": "Q text", "options": [{"label": "Retry", "description": "d1"},
                                                                 {"label": "Skip", "description": "d2"}]}


def test_write_question_holds_what_the_orchestrator_needs(pipe):
    r, s = run(pipe), state(pipe)
    answer = pipeline.orchestrator_dir(r) / "answer-1.json"
    answer.parent.mkdir(parents=True, exist_ok=True)
    answer.write_text("stale")
    path, got = pipeline.write_question(r, s, 1, question())
    assert path == pipeline.orchestrator_dir(r) / "question-1.md" and got == answer and not answer.exists()
    text = path.read_text()
    for part in ("Q text", "Retry", "d1", "Skip", "d2", str(answer), r["worktree"], "Write part one"):
        assert part in text, part
    assert "last check output" not in text
    s["feedback"] = "> E assert 1 == 2"
    note = "Doing: a\nStuck on: b\nNeed: c\nTried: d\n"
    walls = pipeline.contract(r, "coder")
    Path(walls["blocked"]).parent.mkdir(parents=True, exist_ok=True)
    Path(walls["blocked"]).write_text(note)
    text = pipeline.write_question(r, s, 1, question())[0].read_text()
    assert "## The last check output" in text and "> > E assert 1 == 2" in text
    assert "> Doing: a\n> Stuck on: b\n> Need: c\n> Tried: d" in text


@pytest.fixture
def walls(tmp_path):
    return {"blocked": str(tmp_path / "BLOCKED.md")}


def note(walls, text):
    with open(walls["blocked"], "w") as f:
        f.write(text)
    return pipeline.blocked_note(walls)


def test_blocked_note_labelled_lines(walls):
    text = "Hello\nDoing: a\nfiller\n**Stuck on:** b\n- Need: c\nTried: d\nbye\n"
    assert note(walls, text) == "Doing: a\nStuck on: b\nNeed: c\nTried: d"
    assert note(walls, "Tried: z\nDoing: y\n") == "Doing: y\nTried: z"


def test_blocked_note_without_labels_and_empty(walls):
    assert note(walls, "  one  \n\n two\n") == "one\ntwo"
    assert note(walls, "") == "(no reason given)"


def test_blocked_note_none_for_no_file_link_or_fifo(walls, tmp_path):
    assert pipeline.blocked_note(walls) is None
    real = tmp_path / "real"
    real.write_text("Doing: a")
    os.symlink(real, walls["blocked"])
    assert pipeline.blocked_note(walls) is None
    os.unlink(walls["blocked"])
    os.mkfifo(walls["blocked"])
    assert pipeline.blocked_note(walls) is None


def test_blocked_note_reads_the_code_of_a_missing_file_not_its_words(walls, monkeypatch):
    monkeypatch.setattr(pipeline, "_read_file", lambda *a: (None, "missing", "Other words"))
    assert pipeline.blocked_note(walls) is None


def test_blocked_note_says_why_a_file_that_is_too_big_was_not_read(walls, monkeypatch):
    monkeypatch.setattr(pipeline, "_read_file", lambda *a: (None, "big", "no words"))
    assert pipeline.blocked_note(walls) == "no words"


def test_a_secret_in_a_blocked_note_is_redacted(walls):
    """Issue 181: the note reaches the question a human reads, and its chat card."""
    token = "ghp_" + "a1B2c3" * 6
    assert token not in note(walls, f"Doing: x\nNeed: {token}\n")
    assert "[redacted]" in note(walls, f"Need: {token}\n")
    assert "[redacted]" in note(walls, f"plain {token}\n")
    assert token not in adhoc.blocked_reason(walls)

@pytest.mark.parametrize("inside", range(7))
def test_blocked_note_redacts_before_cuts(walls, inside):
    url = "postgres://bob:ZZZZZ@db.example/x"
    for limit, prefix, reader in ((507, "Doing: ", pipeline.blocked_note), (500, "", pipeline.blocked_note),
                                  (300, "", adhoc.blocked_reason), (4096, " " * 3900, pipeline.blocked_note),
                                  (4096, " " * 3900, adhoc.blocked_reason)):
        text = prefix + "a" * (limit - inside - len(prefix) - len("postgres://bob:")) + url
        note(walls, text)
        result = reader(walls)
        assert "postgres://bob:" in result and "Z" not in result and "Z" not in core.display(result)



def test_answer_redacts_prose_and_invalid_choice_before_cuts(tmp_path):
    url = "postgres://bob:ZZZZZ@db.example/x"
    for key, cap in pipeline.ANSWER_KEYS.items():
        value = "a" * (cap - len("postgres://bob:") - 3) + url
        data = {"choice": "Retry", key: value}
        got, why = pipeline.read_answer(put(tmp_path, data), CHOICES)
        shown = why if key == "choice" else got[key]
        assert "Z" not in shown and "Z" not in core.display(shown)


def test_oversized_note_still_blocks(walls):
    note(walls, "a" * (pipeline.NOTE_MAX + 1))
    assert "over" in adhoc.blocked_reason(walls)


@pytest.mark.parametrize("inside", range(7))
def test_blocked_note_redacts_before_total_cut(walls, inside):
    url = "postgres://bob:ZZZZZ@db.example/x"
    text = "a" * 500 + "\n" + "b" * 500 + "\n" + "c" * (1500 - 1002 - inside - len("postgres://bob:")) + url
    shown = note(walls, text)
    assert "postgres://bob:" in shown and "Z" not in shown and "Z" not in core.display(shown)

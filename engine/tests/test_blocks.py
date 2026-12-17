"""BLOCKS is the one place a severity decides what blocks; no other comparison of a severity is allowed."""

import ast
from pathlib import Path

import muster.pipeline as pipeline


def finding(severity):
    return {"severity": severity, "verdict": "confirmed", "where": "a.py:1", "summary": "x", "scenario": "y"}


def test_blocks_keys():
    assert set(pipeline.BLOCKS) == {"first", "recheck", "branch", "branch-recheck", "limit", "clean"}


def test_blocking_and_notes():
    p1, p2, p3 = finding("p1"), finding("p2"), finding("p3")
    found = [p1, p2, p3]
    assert pipeline.blocking(found, "first") == [p1, p2]
    assert pipeline.blocking(found, "branch") == [p1]
    assert pipeline.blocking(found, "limit") == [p1]
    assert pipeline.blocking(found, "branch-recheck") == []
    assert pipeline.blocking(found, "clean") == [p1, p2]
    assert pipeline.notes_of(found, "first") == [p3]


def severity_comparisons(source):
    """Line numbers of each comparison that has "p1", "p2" or "p3" (or a tuple, list or set of them) as an operand."""
    sev = {"p1", "p2", "p3"}

    def is_sev(node):
        if isinstance(node, ast.Constant):
            return node.value in sev
        return isinstance(node, (ast.Tuple, ast.List, ast.Set)) and any(is_sev(e) for e in node.elts)

    return [n.lineno for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Compare)
            and any(is_sev(o) for o in [n.left, *n.comparators])]


def test_the_walk_catches_a_comparison():
    assert severity_comparisons('f["severity"] == "p1"') == [1]
    assert severity_comparisons('f["severity"] in ("p1", "p2")') == [1]
    assert severity_comparisons('CAPPED.get(name, "p1")\nt["p3"]') == []


def test_no_severity_is_compared_outside_blocks():
    source = (Path(pipeline.__file__)).read_text()
    assert severity_comparisons(source) == []

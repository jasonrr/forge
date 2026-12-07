"""Tests that end in an illegal mix of run facts (docs/decisions/2026-12-07-one-run-state.md).

KNOWN maps a test's node id to the issue number of the hole the design lists (#377 a stale build request and no new
review card, #378, #380, #381 a run card moved by hand, #382, #383 a queued merge, #384, #385, #386): muster's own
functions drove the test there. The fix for an issue removes its KNOWN lines; a test that stops ending illegal fails
until its line is gone.

ARTIFICIAL maps a node id to one sentence: the test writes records no run can have (a half-built fixture, a
monkeypatched step), so the mix says nothing about the table.
"""
KNOWN = {}
ARTIFICIAL = {}

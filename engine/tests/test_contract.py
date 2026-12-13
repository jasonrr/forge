"""The formats forge and the engine share. Each fixture in tests/contract/ is read here and by
herdr/mods/forge/contract.test.js: a change to one side that the other cannot read fails a suite."""
import json
import re
import shutil
from pathlib import Path

import pytest

from muster import cli, core, pipeline

CONTRACT = Path(__file__).resolve().parent / "contract"
FIELDS = ("n", "title", "model", "verify")


def test_plan_valid_fixture_parses_to_its_tasks():
    want = json.loads((CONTRACT / "plan" / "valid.tasks.json").read_text())
    got = pipeline.parse((CONTRACT / "plan" / "valid.md").read_text())
    assert [{k: t[k] for k in FIELDS} for t in got] == want


@pytest.mark.parametrize("name, message", sorted(json.loads((CONTRACT / "plan" / "invalid.json").read_text()).items()))
def test_plan_invalid_fixtures_are_refused(name, message):
    with pytest.raises(core.LaunchError, match=re.escape(message)):
        pipeline.parse((CONTRACT / "plan" / name).read_text())


def test_plan_check_exit_codes(standalone_home, capsys, tmp_path):
    valid, want = str(CONTRACT / "plan" / "valid.md"), json.loads((CONTRACT / "plan" / "valid.tasks.json").read_text())
    assert cli.standalone(["plan", "check", valid]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Task 1: Add the parser [haiku] verify: pytest -q tests/test_parser.py",
        "Task 2: Wire the flag [opus] verify: make test", "ok: 2 tasks"]
    assert cli.standalone(["plan", "check", "--json", valid]) == 0
    assert json.loads(capsys.readouterr().out) == {"api": 3, "tasks": want}
    assert cli.standalone(["plan", "check", str(CONTRACT / "plan" / "invalid-no-verify.md")]) == 1
    assert "muster plan check: Task 2 has no Verify command" in capsys.readouterr().err
    assert cli.standalone(["plan", "check", str(tmp_path / "missing.md")]) == 2


def test_checklist_pipeline_writer_matches_the_fixture():
    cases = json.loads((CONTRACT / "checklist" / "cases.json").read_text())
    for case in (c for c in cases if c["writer"] == "pipeline"):
        assert pipeline.checklist(case["tasks"]) == case["body"]


def test_findings_fixture_reads_and_renders(tmp_path):
    got, why = pipeline.read_findings(str(CONTRACT / "findings" / "valid.json"))
    assert why is None and [set(f) for f in got] == [{"severity", "verdict", "where", "summary", "scenario"}] * 2
    assert pipeline.comment("Branch review", got) == (CONTRACT / "findings" / "valid.comment.txt").read_text()
    for n, body in enumerate(json.loads((CONTRACT / "findings" / "invalid.json").read_text())):
        path = tmp_path / f"{n}.json"
        path.write_text(body if isinstance(body, str) else json.dumps(body))
        assert pipeline.read_findings(str(path)) == (None, "the findings file is not in the asked shape")


def test_lenses_fixture_every_lens_is_read_and_three_are_run():
    cases = json.loads((CONTRACT / "lenses" / "cases.json").read_text())
    assert [name for name, _ in pipeline.DEFAULT_LENSES] == cases["default"]
    assert pipeline.CAPPED == cases["capped"] and pipeline.BRANCH_REVIEWERS == cases["max_branch_reviewers"]
    for name, want in cases["files"].items():
        every = [lens[0] for lens in pipeline.lenses((CONTRACT / "lenses" / name).read_text())]
        assert every == want["names"]
        assert every[:pipeline.BRANCH_REVIEWERS] == want["run"] and every[pipeline.BRANCH_REVIEWERS:] == want["left"]


def test_agents_table_matches_the_adapters_and_the_multiplexer_names():
    from muster import config
    from muster.multiplexers import herdr_core

    table = json.loads((CONTRACT / "agents.json").read_text())
    assert table["api"] == core.API and tuple(table["kinds"]) == config.KINDS
    for kind, row in table["kinds"].items():
        assert set(row) == {"hc_app", "herdr_key", "argv"}, kind
        assert herdr_core.APPS.get(row["hc_app"], row["hc_app"]) == kind
        argv = core.adapter(kind).command("m", ["muster", "hook"], "/tmp/settings.json")
        assert argv[0] == row["argv"][0] == kind, (kind, argv)
        assert core.kind_of({"kind": kind}) == kind
    assert core.kind_of({}) == "claude"


def shape(value):
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [shape(v) for v in value]
    return {type(None): "null", bool: "bool", int: "number", float: "number", str: "string"}[type(value)]


def test_status_fixtures_have_the_shape_the_engine_prints(standalone_home, monkeypatch):
    from tests.test_status import files_world, launching_world, release_world

    for name, world in (("files.json", files_world), ("hermes.json", launching_world), ("release.json", release_world)):
        want = json.loads((CONTRACT / "status" / name).read_text())
        shutil.rmtree(standalone_home / "data", ignore_errors=True)  # each world starts with no runs and no requests
        with monkeypatch.context() as patch:  # and without the stubs of the one before
            got = world(patch)
        assert shape(got) == shape(want), name
        assert [(r["locked_in"], r["role"], r["state"], r["step"]) for r in got["runs"]] == [(r["locked_in"], r["role"], r["state"], r["step"]) for r in want["runs"]]
    assert json.loads((CONTRACT / "status" / "unknown-api.json").read_text())["api"] != core.API


def test_branch_types_match_the_fixture():
    from muster import adhoc

    table = json.loads((CONTRACT / "branches.json").read_text())
    assert adhoc.BRANCH.pattern.startswith("(" + "|".join(table["types"]) + ")/")
    assert all(adhoc.BRANCH.fullmatch(b) for b in table["valid"])
    assert not any(adhoc.BRANCH.fullmatch(b) for b in table["invalid"])


def test_deviations_fixture_is_what_the_pipeline_writes():
    state = {"tasks": [{"n": 1, "state": "done", "rounds": 0, "p3": [], "head": "1a2b3c4d"},
                       {"n": 2, "state": "done", "rounds": 2, "p3": [{}], "head": "5d6e7f80"}], "fix_head": "9a8b7c6d"}
    lines = (CONTRACT / "deviations.md").read_text().splitlines()
    assert pipeline.deviations(state) == [line for line in lines if line.startswith("- ")]


PLAN_WITH = "## Task 1\n**One**\n\n{body}\n**Verify:** `{verify}`\n"


@pytest.mark.parametrize("verify, body, message", [
    ('pytest tests/test_cli.py -k "plan or parser"', "", "Task 1: Verify uses a -k filter"),
    ("bash scripts/test-engine.sh", "", "Task 1: Verify runs a whole suite"),
    ("cd engine && pytest -q", "", "Task 1: Verify runs a whole suite"),
    ("npm test", "", "Task 1: Verify runs a whole suite"),
    ("pytest -q 2>&1 | tail -5", "", "Task 1: Verify runs a whole suite"),
    ("pytest -n 4", "", "Task 1: Verify runs a whole suite"),
    ("pytest tests/a.py && pytest", "", "Task 1: Verify runs a whole suite"),
    ("pytest -kfoo tests/a.py", "", "Task 1: Verify uses a -k filter"),
    ("bash scripts/x.test.sh", "```bash\nT=$(mktemp -u)\n```", "line 5: mktemp with no template"),
    ("f=$(mktemp) && bash scripts/x.test.sh", "", "line 5: mktemp with no template"),
    ("bash scripts/x.test.sh", "```bash\nT=$(mktemp -d)\n```", "line 5: mktemp with no template"),
])
def test_a_plan_that_repeats_a_known_stop_is_refused(verify, body, message):
    with pytest.raises(core.LaunchError, match=re.escape(message)):
        pipeline.parse(PLAN_WITH.format(verify=verify, body=body))


@pytest.mark.parametrize("verify, body", [
    ("bash scripts/test-engine.sh tests/test_cli.py", ""),
    ("pytest -q tests/test_parser.py", ""),
    ("node --test show/blocks.test.mjs", ""),
    ("make test", '```\nT=$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")\n```'),
    ("sort -k 2 names.txt", "Never use a bare `mktemp`."),
])
def test_a_plan_that_names_its_test_files_is_accepted(verify, body):
    assert pipeline.parse(PLAN_WITH.format(verify=verify, body=body))[0]["verify"] == verify

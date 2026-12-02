import tomllib

import pytest

pytest.importorskip("tomlkit", reason="muster configure needs engine/.venv (uv sync); Hermes's Python lacks tomlkit")

from muster import config, configure


def test_with_tiers_replaces_one_agents_entries_and_keeps_the_rest():
    entries = ["sonnet=x", "codex:sonnet=a", "omp:opus=b"]
    assert configure.tiers_of(entries, "omp") == {"opus": "b"}
    assert configure.with_tiers(entries, "codex", {"haiku": "h", "sonnet": "", "opus": "o"}) == [
        "sonnet=x", "omp:opus=b", "codex:haiku=h", "codex:opus=o"]


def test_apply_sets_keys_and_keeps_comments():
    text = '# mine\nrepos = ["a/b"]  # keep\nhost = "herdr"\n'
    out = configure.apply(text, {"host": "orca", "model_tiers": ["codex:sonnet=gpt-6.1-terra"]})
    assert "# mine" in out and "# keep" in out
    data = tomllib.loads(out)
    assert data["host"] == "orca" and data["repos"] == ["a/b"] and data["model_tiers"] == ["codex:sonnet=gpt-6.1-terra"]
    assert tomllib.loads(configure.apply("", {"repos": ["o/a"]})) == {"repos": ["o/a"]}


def test_problem_names_what_require_refuses_and_restores_settings():
    before = dict(config.settings)
    assert configure.problem({"approver_login": "me", "approver_id": 7, "repos": ["o/a"]}, {}) is None
    assert "approver_id" in configure.problem({"approver_login": "me", "approver_id": 0, "repos": ["o/a"]}, {})
    assert config.settings == before

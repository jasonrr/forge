"""CI runs the suite in parts (MUSTER_SHARD in tests/conftest.py): together the parts are every test, each once."""
from types import SimpleNamespace

import pytest

from tests import conftest


def test_the_parts_are_the_whole_suite_and_a_grouped_module_stays_in_one(request, monkeypatch):
    every = list(request.session.items)
    config = SimpleNamespace(hook=SimpleNamespace(pytest_deselected=lambda items: None))
    parts = []
    for k in (1, 2, 3):
        monkeypatch.setenv("MUSTER_SHARD", f"{k}/3")
        kept = list(every)
        conftest.pytest_collection_modifyitems(config, kept)
        parts.append(kept)
    assert sorted(map(id, sum(parts, []))) == sorted(map(id, every))
    for part in parts:  # a group's tests are all in this part or none is
        groups = {conftest.shard_key(i) for i in part if i.get_closest_marker("xdist_group")}
        assert all(i in part for i in every if conftest.shard_key(i) in groups)


@pytest.mark.parametrize("bad", ["0/4", "5/4"])
def test_a_part_that_does_not_exist_is_refused_not_run_as_nothing(monkeypatch, bad):
    monkeypatch.setenv("MUSTER_SHARD", bad)
    with pytest.raises(pytest.UsageError):
        conftest.pytest_collection_modifyitems(None, [])

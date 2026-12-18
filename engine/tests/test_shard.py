"""CI runs the suite in parts (--part in tests/conftest.py): together the parts are every test, each once."""
from types import SimpleNamespace

import pytest

from tests import conftest


def config(part):
    return SimpleNamespace(getoption=lambda name: part, hook=SimpleNamespace(pytest_deselected=lambda items: None))


def test_the_parts_are_the_whole_suite_and_a_grouped_module_stays_in_one(request):
    every = list(request.session.items)
    parts = []
    for k in range(1, 6):  # 5 parts: CI's own six have no factor in common with it, so each of these is a real cut of what CI kept
        kept = list(every)
        conftest.pytest_collection_modifyitems(config(f"{k}/5"), kept)
        parts.append(kept)
    assert sorted(map(id, sum(parts, []))) == sorted(map(id, every))
    for part in parts:  # a group's tests are all in this part or none is
        groups = {conftest.shard_key(i) for i in part if i.get_closest_marker("xdist_group")}
        assert all(i in part for i in every if conftest.shard_key(i) in groups)


@pytest.mark.parametrize("bad", ["0/4", "5/4", "x", "1/0", "1/2/3"])
def test_a_part_that_does_not_exist_is_refused_not_run_as_nothing(bad):
    with pytest.raises(pytest.UsageError):
        conftest.pytest_collection_modifyitems(config(bad), [])

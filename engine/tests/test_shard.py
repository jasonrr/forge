"""CI runs the suite in parts (--part in tests/conftest.py): together the parts are every test, each once."""
from types import SimpleNamespace

import pytest

from tests import conftest


def config(part):
    return SimpleNamespace(getoption=lambda name: part, hook=SimpleNamespace(pytest_deselected=lambda items: None))


# Five cuts the six-part CI selection again; six checks the CI split itself.
@pytest.mark.parametrize("count", [5, 6])
def test_the_parts_are_the_whole_suite_and_a_grouped_module_stays_in_one(request, count):
    marker = pytest.mark.xdist_group("synthetic").mark
    pair = [SimpleNamespace(nodeid=f"synthetic::{name}", get_closest_marker=lambda name: marker)
            for name in ("one", "two")]
    every = list(request.session.items) + pair
    parts = []
    for k in range(1, count + 1):
        kept = list(every)
        conftest.pytest_collection_modifyitems(config(f"{k}/{count}"), kept)
        parts.append(kept)
    assert sorted(map(id, sum(parts, []))) == sorted(map(id, every))
    seen = set()
    for part in parts:
        groups = {mark.args for i in part if (mark := i.get_closest_marker("xdist_group"))}
        assert seen.isdisjoint(groups)
        seen.update(groups)


@pytest.mark.parametrize("bad", ["0/4", "5/4", "x", "1/0", "1/2/3"])
def test_a_part_that_does_not_exist_is_refused_not_run_as_nothing(bad):
    with pytest.raises(pytest.UsageError):
        conftest.pytest_collection_modifyitems(config(bad), [])

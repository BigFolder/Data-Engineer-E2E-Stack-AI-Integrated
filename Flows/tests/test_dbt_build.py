from unittest.mock import MagicMock

import pytest
from prefect.testing.utilities import prefect_test_harness

from flows.pipelines import dbt_build


@pytest.fixture(scope="module", autouse=True)
def temporary_prefect():
    with prefect_test_harness():
        yield


@pytest.mark.parametrize(
    ("select", "command"),
    [
        ("", ["build"]),
        ("fct_reviews+ agg_reviews", ["build", "--select", "fct_reviews+", "agg_reviews"]),
    ],
)
def test_builds_everything_or_only_what_is_selected(monkeypatch, select, command):
    runner = MagicMock()
    monkeypatch.setattr(dbt_build, "configure_dbt", MagicMock())
    monkeypatch.setattr(dbt_build, "PrefectDbtRunner", lambda: runner)
    dbt_build.dbt_build_flow(select)
    runner.invoke.assert_called_once_with(command)

from unittest.mock import MagicMock

import pytest
from prefect import flow
from prefect.testing.utilities import prefect_test_harness
from snowflake.connector.errors import OperationalError, ProgrammingError

from flows.pipelines import clothing_reviews


@pytest.fixture(scope="module", autouse=True)
def temporary_prefect():
    """Run against a throwaway Prefect database instead of the developer's own."""
    with prefect_test_harness():
        yield


@pytest.fixture
def loader(monkeypatch):
    loader = MagicMock()
    monkeypatch.setattr(clothing_reviews, "SnowflakeConnection", MagicMock())
    monkeypatch.setattr(clothing_reviews, "S3CsvLoader", lambda *args: loader)
    return loader


@flow
def copy_only():
    # The real settings, without the waiting
    return clothing_reviews.copy_into_snowflake.with_options(retry_delay_seconds=0)("raw/x.csv", 5)


def test_outage_is_retried_until_it_works(loader):
    loader.load.side_effect = [OperationalError("down"), OperationalError("down"), 5]
    assert copy_only() == 5
    assert loader.load.call_count == 3


def test_outage_fails_after_three_retries(loader):
    loader.load.side_effect = OperationalError("down")
    with pytest.raises(OperationalError):
        copy_only()
    assert loader.load.call_count == 4


@pytest.mark.parametrize("error", [ProgrammingError("bad SQL"), ValueError("bad file")])
def test_permanent_errors_are_not_retried(loader, error):
    loader.load.side_effect = error
    with pytest.raises(type(error)):
        copy_only()
    assert loader.load.call_count == 1


def test_models_are_built_after_loading(loader, monkeypatch, tmp_path):
    runner = MagicMock()
    monkeypatch.setattr(clothing_reviews, "configure_dbt", MagicMock())
    monkeypatch.setattr(clothing_reviews, "PrefectDbtRunner", lambda: runner)
    loader.check_file.return_value = loader.load.return_value = loader.count_rows.return_value = 5
    loader.upload.return_value = "raw/x.csv"

    assert clothing_reviews.clothing_reviews_flow(tmp_path / "x.csv") == 5

    runner.invoke.assert_called_once()
    assert "source:raw.clothing_reviews+" in runner.invoke.call_args.args[0]


@pytest.mark.parametrize("problem", ["check_file", "check_size"])
def test_a_bad_file_is_never_uploaded(loader, monkeypatch, tmp_path, problem):
    runner = MagicMock()
    monkeypatch.setattr(clothing_reviews, "PrefectDbtRunner", lambda: runner)
    getattr(loader, problem).side_effect = ValueError("bad file")

    with pytest.raises(ValueError, match="bad file"):
        clothing_reviews.clothing_reviews_flow(tmp_path / "x.csv")

    loader.upload.assert_not_called()
    loader.load.assert_not_called()
    runner.invoke.assert_not_called()


def test_a_smaller_file_can_be_allowed(loader):
    loader.check_file.return_value = 5
    assert clothing_reviews.check_csv.fn("x.csv", allow_fewer_rows=True) == 5
    loader.check_size.assert_not_called()


def test_models_are_not_built_from_an_incomplete_load(loader, monkeypatch, tmp_path):
    runner = MagicMock()
    monkeypatch.setattr(clothing_reviews, "PrefectDbtRunner", lambda: runner)
    loader.check_file.return_value, loader.count_rows.return_value = 5, 4
    loader.load.return_value, loader.upload.return_value = 4, "raw/x.csv"

    with pytest.raises(ValueError, match="expected 5 rows"):
        clothing_reviews.clothing_reviews_flow(tmp_path / "x.csv")

    runner.invoke.assert_not_called()

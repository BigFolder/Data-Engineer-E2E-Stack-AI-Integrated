import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from prefect.testing.utilities import prefect_test_harness

from flows.classes.review_search import DIMENSIONS, ROWS_PER_INSERT, EmbeddingStore, ReviewSearch
from flows.classes.reviews import Review
from flows.pipelines import embed_reviews

VECTOR = [0.12345678] * DIMENSIONS


def make_reviews(count):
    return [Review(i, f"hash {i}", f"Review {i}") for i in range(count)]


def make_search():
    connection, embedder = MagicMock(), MagicMock()
    connection.query.return_value = [{"REVIEW_ID": 1}]
    embedder.question.return_value = VECTOR
    return ReviewSearch(connection, embedder), connection


def test_save_sends_small_parts_with_rounded_numbers():
    connection = MagicMock()
    count = ROWS_PER_INSERT + 1
    EmbeddingStore(connection).save(make_reviews(count), [VECTOR] * count)

    parts = [json.loads(call.args[1][1]) for call in connection.query.call_args_list]
    assert [len(part) for part in parts] == [ROWS_PER_INSERT, 1]
    assert parts[0][0][:2] == [0, "hash 0"]
    assert parts[0][0][2][0] == 0.123457


def test_values_from_claude_never_become_part_of_the_sql():
    search, connection = make_search()
    attack = "x'; drop table reviews; --"

    search.find("itchy", class_name=attack, max_rating=2, min_rating=None)

    sql, values = connection.query.call_args.args
    assert attack not in sql and values["class_name"] == attack
    assert "%(max_rating)s" in sql and "min_rating" not in sql


def test_shown_sql_has_the_filters_but_not_the_numbers():
    search, _ = make_search()
    sql, rows = search.find("itchy", max_rating=2)
    assert rows == [{"REVIEW_ID": 1}]
    assert "reviews.rating <= 2" in sql
    assert "0.123" not in sql and "%(" not in sql


def test_unknown_filter_is_refused():
    search, connection = make_search()
    with pytest.raises(ValueError, match="color"):
        search.find("itchy", color="red")
    connection.query.assert_not_called()


# The flow


@pytest.fixture(scope="module")
def temporary_prefect():
    with prefect_test_harness():
        yield


@pytest.fixture
def outside(monkeypatch, temporary_prefect):
    """Fake Snowflake, embedding model and dbt."""
    fakes = SimpleNamespace(store=MagicMock(), runner=MagicMock(), embedder=MagicMock())
    fakes.embedder.reviews.side_effect = lambda texts: iter([VECTOR] * len(texts))
    monkeypatch.setattr(embed_reviews, "SnowflakeConnection", MagicMock())
    monkeypatch.setattr(embed_reviews, "SnowflakeSettings", MagicMock())
    monkeypatch.setattr(embed_reviews, "EmbeddingStore", lambda connection: fakes.store)
    monkeypatch.setattr(embed_reviews, "Embedder", lambda: fakes.embedder)
    monkeypatch.setattr(embed_reviews, "load_reviews", lambda connection: make_reviews(5))
    monkeypatch.setattr(embed_reviews, "configure_dbt", MagicMock())
    monkeypatch.setattr(embed_reviews, "PrefectDbtRunner", lambda: fakes.runner)
    monkeypatch.setattr(embed_reviews, "REVIEWS_PER_PART", 2)
    return fakes


def test_only_new_and_changed_reviews_are_embedded(outside):
    outside.store.embedded.return_value = {(0, "hash 0"), (1, "older text")}
    assert embed_reviews.embed_reviews_flow() == 4
    saved = [[r.review_id for r in call.args[0]] for call in outside.store.save.call_args_list]
    assert saved == [[1, 2], [3, 4]]
    outside.runner.invoke.assert_called_once()

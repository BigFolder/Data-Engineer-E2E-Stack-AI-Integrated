import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from prefect.testing.utilities import prefect_test_harness

from flows.classes.claude_reviews import (
    MAX_TOKENS,
    MODEL,
    ClaudeReviewLabeler,
    ReviewLabels,
    ReviewResult,
)
from flows.classes.review_label_store import ReviewLabelStore
from flows.classes.reviews import Review
from flows.pipelines import label_reviews

LABELS = {"sentiment": "mixed", "main_topic": "fit", "sizing_issue": "none", "summary": "Fine."}
LABELS_JSON = json.dumps(LABELS)
REVIEWS = [Review(i, f"{i:032x}", f"Review {i}") for i in range(3)]


@pytest.fixture(scope="module", autouse=True)
def temporary_prefect():
    with prefect_test_harness():
        yield


# Talking to Claude


def batch_entry(custom_id, text=LABELS_JSON, stop_reason="end_turn", type="succeeded"):
    message = SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=400, output_tokens=90),
    )
    return SimpleNamespace(custom_id=custom_id, result=SimpleNamespace(type=type, message=message))


def read(*entries):
    client = MagicMock()
    client.messages.batches.results.return_value = entries
    return list(ClaudeReviewLabeler(client).results("batch"))


def test_submit_sends_each_review_without_automatic_retries():
    client = MagicMock()
    create = client.with_options.return_value.messages.batches.create
    create.return_value.id = "batch"

    assert ClaudeReviewLabeler(client).submit(REVIEWS) == "batch"

    client.with_options.assert_called_once_with(max_retries=0)
    requests = create.call_args.kwargs["requests"]
    assert [request["custom_id"] for request in requests] == [f"{i}-{i:032x}" for i in range(3)]
    assert all(len(request["custom_id"]) <= 64 for request in requests)
    params = requests[0]["params"]
    assert (params["model"], params["max_tokens"]) == (MODEL, MAX_TOKENS)
    assert params["messages"][0]["content"] == "<review>\nReview 0\n</review>"


def test_results_hold_the_labels_and_usage():
    assert read(batch_entry("7-abc")) == [
        ReviewResult(7, "abc", "ok", ReviewLabels(**LABELS), input_tokens=400, output_tokens=90)
    ]


@pytest.mark.parametrize(
    ("entry", "status"),
    [
        (batch_entry("7-abc", stop_reason="refusal"), "refusal"),
        (batch_entry("7-abc", text='{"sentiment": "mi', stop_reason="max_tokens"), "max_tokens"),
        (batch_entry("7-abc", text=json.dumps({**LABELS, "sentiment": "?"})), "invalid_output"),
        (batch_entry("7-abc", text=""), "invalid_output"),
    ],
)
def test_unusable_answers_are_kept_because_they_cost_money(entry, status):
    (result,) = read(entry)
    assert (result.status, result.labels, result.output_tokens) == (status, None, 90)


@pytest.mark.parametrize("type", ["errored", "expired", "canceled"])
def test_requests_that_were_free_are_left_out(type):
    assert read(batch_entry("7-abc", type=type)) == []


def test_estimate_uses_batch_prices():
    client = MagicMock()
    client.messages.count_tokens.return_value.input_tokens = 1_000
    reviews = REVIEWS * 1_000

    estimate = ClaudeReviewLabeler(client).estimate_cost(reviews, output_tokens_per_review=100)

    # 3 million tokens in at $0.05, and 300,000 out at $0.25 per million
    assert estimate == pytest.approx(0.15 + 0.075)
    assert client.messages.count_tokens.call_count <= 10


# Saving the labels


def test_save_is_one_transaction():
    connection = MagicMock()
    result = ReviewResult(7, "abc", "ok", ReviewLabels(**LABELS), 400, 90)
    refused = ReviewResult(8, "def", "refusal", None, 400, 0)

    ReviewLabelStore(connection).save("batch", [result, refused])

    statements = [call.args[0].split()[0] for call in connection.query.call_args_list]
    assert statements == ["begin", "delete", "insert", "update", "commit"]
    saved = json.loads(connection.query.call_args_list[2].args[1][0])
    assert saved[0]["labels"] == LABELS
    assert (saved[1]["status"], saved[1]["labels"]) == ("refusal", None)


# The flow


@pytest.fixture
def outside(monkeypatch):
    """Fake Claude, Snowflake and dbt. No label exists yet, and no batch is unfinished."""
    fakes = SimpleNamespace(labeler=MagicMock(), store=MagicMock(), connection=MagicMock())
    fakes.runner = MagicMock()
    fakes.store.open_batches.return_value = []
    fakes.store.labeled.return_value = set()
    fakes.store.average_output_tokens.return_value = None
    fakes.connection.query.return_value = [
        {"REVIEW_ID": r.review_id, "INPUT_HASH": r.input_hash, "INPUT_TEXT": r.input_text}
        for r in REVIEWS
    ]
    fakes.labeler.estimate_cost.return_value = 0.01
    fakes.labeler.submit.return_value = "batch"
    fakes.labeler.results.return_value = [
        ReviewResult(0, REVIEWS[0].input_hash, "ok", ReviewLabels(**LABELS), 400, 90)
    ]
    connect = MagicMock()
    connect.return_value.__enter__.return_value = fakes.connection
    monkeypatch.setattr(label_reviews, "SnowflakeConnection", connect)
    monkeypatch.setattr(label_reviews, "SnowflakeSettings", MagicMock())
    monkeypatch.setattr(label_reviews, "ReviewLabelStore", lambda connection: fakes.store)
    monkeypatch.setattr(label_reviews, "ClaudeReviewLabeler", lambda: fakes.labeler)
    monkeypatch.setattr(label_reviews, "configure_dbt", MagicMock())
    monkeypatch.setattr(label_reviews, "PrefectDbtRunner", lambda: fakes.runner)
    return fakes


def test_nothing_is_sent_by_default(outside):
    assert label_reviews.label_reviews_flow() == 0
    outside.labeler.estimate_cost.assert_called_once()
    outside.labeler.submit.assert_not_called()


def test_nothing_is_sent_above_the_cost_limit(outside):
    outside.labeler.estimate_cost.return_value = 0.11
    with pytest.raises(ValueError, match="above the limit"):
        label_reviews.label_reviews_flow(submit=True)
    outside.labeler.submit.assert_not_called()


def test_submit_labels_saves_and_builds(outside):
    assert label_reviews.label_reviews_flow(submit=True) == 1
    outside.store.add_batch.assert_called_once_with("batch", 3)
    outside.store.save.assert_called_once()
    outside.runner.invoke.assert_called_once()


def test_labeled_reviews_are_skipped_and_the_limit_holds(outside):
    outside.store.labeled.return_value = {(0, REVIEWS[0].input_hash), (1, "older text")}
    label_reviews.label_reviews_flow(limit=1, submit=True)
    outside.labeler.submit.assert_called_once_with([REVIEWS[1]])


def test_unfinished_batch_is_collected_before_paying_for_more(outside):
    outside.store.open_batches.return_value = ["earlier"]
    label_reviews.label_reviews_flow(submit=True)
    outside.labeler.wait.assert_called_once_with("earlier")
    outside.labeler.submit.assert_not_called()


def test_batch_is_cancelled_if_it_cannot_be_recorded(outside):
    outside.store.add_batch.side_effect = OSError("Snowflake is down")
    with pytest.raises(OSError):
        label_reviews.label_reviews_flow(submit=True)
    outside.labeler.submit.assert_called_once()
    outside.labeler.cancel.assert_called_once_with("batch")

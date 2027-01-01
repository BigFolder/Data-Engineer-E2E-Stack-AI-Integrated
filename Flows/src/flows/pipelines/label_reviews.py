"""Labels clothing reviews with Claude, and saves the labels in RAW for dbt.

The flow at the bottom runs these steps:

1. Look for batches that an earlier run paid for but did not collect. If there are any, collect them
   and skip to step 6.
2. Choose reviews that have no labels yet.
3. Estimate the cost, and stop if it is above the limit.
4. Send the reviews to Claude as one batch.
5. Wait for the results, and save them in RAW.
6. Build and test the dbt models that use the labels.

This costs money, so by default it stops after the estimate. Add --submit to run it:

python -m flows.pipelines.label_reviews --limit 50 --submit
"""

import argparse
from collections import Counter

from prefect import flow, task
from prefect_dbt import PrefectDbtRunner

from flows.classes.claude_reviews import ClaudeReviewLabeler, Review, cost
from flows.classes.dbt import DBT_PREFIX, configure_dbt
from flows.classes.retries import RETRY_DELAYS, is_worth_retrying
from flows.classes.review_label_store import ReviewLabelStore
from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings

DEFAULT_LIMIT = 50
DEFAULT_MAX_COST = 0.10

# A cautious guess, used until there are measured results for the current prompt
ASSUMED_OUTPUT_TOKENS = 300

# Shared by every task that is safe to repeat
RETRIES = {
    "retries": len(RETRY_DELAYS),
    "retry_delay_seconds": RETRY_DELAYS,
    "retry_condition_fn": is_worth_retrying,
}


@task(name="Find unfinished batches", **RETRIES)
def find_open_batches() -> list[str]:
    """Create the tables if needed, and return batches that an earlier run did not collect."""
    with SnowflakeConnection() as connection:
        store = ReviewLabelStore(connection)
        store.create_tables()
        return store.open_batches()


@task(name="Choose reviews", **RETRIES)
def choose_reviews(limit: int) -> list[Review]:
    """Return up to limit reviews that have no labels from the current model and prompt."""
    with SnowflakeConnection() as connection:
        done = ReviewLabelStore(connection).labeled()
    # The cleaned reviews are in ANALYTICS, which only the dbt login can read
    with SnowflakeConnection(SnowflakeSettings.load(DBT_PREFIX)) as connection:
        # Ordering by hash gives a mixed sample that is the same every time
        rows = connection.query(
            "select REVIEW_ID, INPUT_HASH, INPUT_TEXT from INT_CLOTHING_REVIEWS_FOR_AI "
            "order by INPUT_HASH, REVIEW_ID"
        )
    reviews = [Review(row["REVIEW_ID"], row["INPUT_HASH"], row["INPUT_TEXT"]) for row in rows]
    return [review for review in reviews if (review.review_id, review.input_hash) not in done][
        :limit
    ]


@task(name="Estimate cost", **RETRIES)
def estimate_cost(reviews: list[Review]) -> float:
    """Return the expected price in US dollars, based on earlier results if there are any."""
    with SnowflakeConnection() as connection:
        measured = ReviewLabelStore(connection).average_output_tokens()
    output_tokens = ASSUMED_OUTPUT_TOKENS if measured is None else measured
    return ClaudeReviewLabeler().estimate_cost(reviews, output_tokens)


# Not retried, because a second attempt could pay for the same reviews again
@task(name="Submit to Claude")
def submit_batch(reviews: list[Review]) -> str:
    """Start the batch and record it. Returns its ID."""
    labeler = ClaudeReviewLabeler()
    with SnowflakeConnection() as connection:
        batch_id = labeler.submit(reviews)
        print(f"Submitted batch {batch_id}")
        try:
            ReviewLabelStore(connection).add_batch(batch_id, len(reviews))
        except Exception:
            # Without the record, a later run would pay for these reviews again
            labeler.cancel(batch_id)
            raise
    return batch_id


@task(name="Collect labels", **RETRIES)
def collect_batch(batch_id: str) -> int:
    """Wait for a batch and save its results. Returns the number of reviews labeled."""
    labeler = ClaudeReviewLabeler()
    labeler.wait(batch_id)
    # Read everything before saving, so a dropped connection cannot leave half a batch
    results = list(labeler.results(batch_id))
    with SnowflakeConnection() as connection:
        ReviewLabelStore(connection).save(batch_id, results)

    statuses = Counter(result.status for result in results)
    spent = sum(cost(result.input_tokens, result.output_tokens) for result in results)
    print(f"Batch {batch_id} cost ${spent:.4f}. Results: {dict(statuses)}")
    return statuses["ok"]


def build_dbt_models() -> None:
    """Build and test the models that use the labels, and the answers they are checked against."""
    configure_dbt()
    PrefectDbtRunner().invoke(
        [
            # "build" creates the models and runs their tests. The + means "and everything after it"
            "build",
            *("--select", "source:raw.claude_review_labels+", "clothing_review_expected_labels"),
        ]
    )


@flow(name="label-reviews", log_prints=True)
def label_reviews_flow(
    limit: int = DEFAULT_LIMIT, max_cost: float = DEFAULT_MAX_COST, submit: bool = False
) -> int:
    """Label up to limit reviews. Returns how many were labeled.

    Stops before spending anything if the estimate is above max_cost, or if submit is False.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")

    open_batches = find_open_batches()
    if open_batches:
        # Already paid for, so finish these first. Run again to label more.
        print(f"Collecting {len(open_batches)} unfinished batches instead of starting a new one")
        labeled = sum(collect_batch(batch_id) for batch_id in open_batches)
    else:
        reviews = choose_reviews(limit)
        if not reviews:
            print("Every review is already labeled")
            return 0
        estimate = estimate_cost(reviews)
        print(f"Labeling {len(reviews)} reviews will cost about ${estimate:.4f}")
        if estimate > max_cost:
            raise ValueError(
                f"The estimate is above the limit of ${max_cost:.2f}. Nothing was sent"
            )
        if not submit:
            print("Nothing was sent. Add --submit to run it")
            return 0
        labeled = collect_batch(submit_batch(reviews))

    if not labeled:
        raise RuntimeError("No review was labeled. See the batch in the Claude Console")
    build_dbt_models()
    return labeled


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Label clothing reviews with Claude")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="most reviews to label")
    parser.add_argument(
        "--max-cost", type=float, default=DEFAULT_MAX_COST, help="stop above this many US dollars"
    )
    parser.add_argument("--submit", action="store_true", help="spend money and label the reviews")
    args = parser.parse_args()
    label_reviews_flow(args.limit, args.max_cost, args.submit)

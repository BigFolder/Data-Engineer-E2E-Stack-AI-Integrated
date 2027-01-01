"""Loads the Women's E-Commerce Clothing Reviews dataset into RAW, and builds its dbt models.

The flow at the bottom runs these steps in order, and stops at the first one that fails:

1. Upload the CSV to S3.
2. Copy it from S3 into the RAW.CLOTHING_REVIEWS table.
3. Check that every row arrived.
4. Build and test the dbt models that use the reviews.

In Prefect, a flow is the whole job and a task is one step of it. Each task shows up by name in the
Prefect UI, and can be retried without starting over.

Dataset (CC0): https://www.kaggle.com/datasets/nicapotato/womens-ecommerce-clothing-reviews
"""

import argparse
from pathlib import Path

from prefect import flow, task
from prefect_dbt import PrefectDbtRunner

from flows.classes.dbt import configure_dbt
from flows.classes.retries import RETRY_DELAYS, is_worth_retrying
from flows.classes.s3_to_snowflake import CsvColumn, CsvTable, S3CsvLoader
from flows.classes.snowflake import SnowflakeConnection

# Name in the CSV, name in Snowflake, and type. The order must match the file
CLOTHING_REVIEWS = CsvTable(
    name="CLOTHING_REVIEWS",
    folder="clothing_reviews",
    columns=(
        CsvColumn("", "REVIEW_ID", "number"),  # This column has no name in the CSV
        CsvColumn("Clothing ID", "CLOTHING_ID", "number"),
        CsvColumn("Age", "AGE", "number"),
        CsvColumn("Title", "TITLE", "varchar"),
        CsvColumn("Review Text", "REVIEW_TEXT", "varchar"),
        CsvColumn("Rating", "RATING", "number"),
        CsvColumn("Recommended IND", "RECOMMENDED_IND", "number"),
        CsvColumn("Positive Feedback Count", "POSITIVE_FEEDBACK_COUNT", "number"),
        CsvColumn("Division Name", "DIVISION_NAME", "varchar"),
        CsvColumn("Department Name", "DEPARTMENT_NAME", "varchar"),
        CsvColumn("Class Name", "CLASS_NAME", "varchar"),
    ),
)


@task(
    name="Upload CSV to S3",
    retries=len(RETRY_DELAYS),
    retry_delay_seconds=RETRY_DELAYS,
    retry_condition_fn=is_worth_retrying,
)
def upload_to_s3(csv_path: Path) -> tuple[str, int]:
    """Check the file and upload it. Returns its S3 key and row count."""
    with SnowflakeConnection() as connection:
        loader = S3CsvLoader(connection, CLOTHING_REVIEWS)
        rows = loader.check_file(csv_path)
        return loader.upload(csv_path), rows


@task(
    name="Copy into Snowflake",
    retries=len(RETRY_DELAYS),
    retry_delay_seconds=RETRY_DELAYS,
    retry_condition_fn=is_worth_retrying,
)
def copy_into_snowflake() -> int:
    """Load files that are not in the table yet. Returns the number of rows added."""
    with SnowflakeConnection() as connection:
        loader = S3CsvLoader(connection, CLOTHING_REVIEWS)
        loader.create_table()
        return loader.load()


@task(
    name="Check row count",
    retries=len(RETRY_DELAYS),
    retry_delay_seconds=RETRY_DELAYS,
    retry_condition_fn=is_worth_retrying,
)
def check_row_count(key: str, expected: int) -> None:
    """Fail if the table does not hold every row of the file exactly once."""
    with SnowflakeConnection() as connection:
        actual = S3CsvLoader(connection, CLOTHING_REVIEWS).count_rows(key)
    if actual != expected:
        raise ValueError(f"{key}: expected {expected} rows in Snowflake, found {actual}")


def build_dbt_models() -> None:
    """Build and test everything that depends on the reviews. Fails if any model or test does.

    Each model and test shows up as its own task in Prefect. dbt retries dropped connections itself.
    Models of the labels and embeddings are left to the flows that create their sources.
    """
    configure_dbt()
    PrefectDbtRunner().invoke(
        [
            # "build" creates the models and runs their tests. The + means "and everything after it"
            "build",
            *("--select", "source:raw.clothing_reviews+"),
            *("--exclude", "source:raw.claude_review_labels+", "source:raw.review_embeddings+"),
        ]
    )


@flow(name="clothing-reviews", log_prints=True)
def clothing_reviews_flow(csv_path: Path) -> int:
    """Load the CSV into Snowflake through S3, then build its models. Returns the rows added."""
    key, expected = upload_to_s3(csv_path)
    added = copy_into_snowflake()
    check_row_count(key, expected)
    print(f"Added {added} rows. {key} has all {expected} rows in Snowflake.")
    build_dbt_models()
    return added


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load the clothing reviews CSV into Snowflake")
    parser.add_argument("csv_path", type=Path)
    clothing_reviews_flow(parser.parse_args().csv_path)

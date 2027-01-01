"""Loads the Women's E-Commerce Clothing Reviews dataset into RAW, and builds its dbt models.

Dataset (CC0): https://www.kaggle.com/datasets/nicapotato/womens-ecommerce-clothing-reviews
"""

import argparse
from pathlib import Path
from typing import Any

from prefect import flow, task
from prefect_dbt import PrefectDbtRunner
from snowflake.connector.errors import ProgrammingError

from flows.classes.dbt import configure_dbt
from flows.classes.s3_to_snowflake import CsvColumn, CsvTable, S3CsvLoader
from flows.classes.snowflake import SnowflakeConnection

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


# Waits between attempts, in seconds. Repeating a task is safe, because files that are already
# uploaded or loaded are skipped.
RETRY_DELAYS = [10, 30, 60]


def is_worth_retrying(task: Any, task_run: Any, state: Any) -> bool:
    """Retry outages and timeouts, but not errors that would fail the same way again."""
    try:
        state.result()
    except (ValueError, FileNotFoundError, ProgrammingError):
        # A bad file, a wrong path, or SQL or data that Snowflake rejects
        return False
    except Exception:
        return True
    return False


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
    """
    configure_dbt()
    PrefectDbtRunner().invoke(["build", "--select", "source:raw.clothing_reviews+"])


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

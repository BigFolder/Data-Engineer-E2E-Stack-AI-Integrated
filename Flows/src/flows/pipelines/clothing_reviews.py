"""Loads the Women's E-Commerce Clothing Reviews dataset into RAW.CLOTHING_REVIEWS.

Dataset (CC0): https://www.kaggle.com/datasets/nicapotato/womens-ecommerce-clothing-reviews
"""

import argparse
from pathlib import Path

from prefect import flow, task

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


@task
def upload_to_s3(csv_path: Path) -> tuple[str, int]:
    """Check the file and upload it. Returns its S3 key and row count."""
    with SnowflakeConnection() as connection:
        loader = S3CsvLoader(connection, CLOTHING_REVIEWS)
        rows = loader.check_file(csv_path)
        return loader.upload(csv_path), rows


@task
def copy_into_snowflake() -> int:
    """Load files that are not in the table yet. Returns the number of rows added."""
    with SnowflakeConnection() as connection:
        loader = S3CsvLoader(connection, CLOTHING_REVIEWS)
        loader.create_table()
        return loader.load()


@task
def check_row_count(key: str, expected: int) -> None:
    """Fail if the table does not hold every row of the file exactly once."""
    with SnowflakeConnection() as connection:
        actual = S3CsvLoader(connection, CLOTHING_REVIEWS).count_rows(key)
    if actual != expected:
        raise ValueError(f"{key}: expected {expected} rows in Snowflake, found {actual}")


@flow(name="clothing-reviews", log_prints=True)
def clothing_reviews_flow(csv_path: Path) -> int:
    """Load the CSV into Snowflake through S3. Returns the number of rows added."""
    key, expected = upload_to_s3(csv_path)
    added = copy_into_snowflake()
    check_row_count(key, expected)
    print(f"Added {added} rows. {key} has all {expected} rows in Snowflake.")
    return added


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load the clothing reviews CSV into Snowflake")
    parser.add_argument("csv_path", type=Path)
    clothing_reviews_flow(parser.parse_args().csv_path)

"""Loads the Women's E-Commerce Clothing Reviews dataset into RAW, and builds its dbt models.

The flow at the bottom runs these steps in order, and stops at the first one that fails:

1. Check the CSV: its columns, empty values, repeated IDs and size. A bad file stops here, before it
   reaches S3 or Snowflake.
2. Upload it to S3. With --from-s3, the file is there already: step 1 checks a temporary copy of it,
   and this step is skipped.
3. Copy it from S3 into the RAW.CLOTHING_REVIEWS table, in place of any rows it loaded before.
4. Check that every row arrived.
5. Build and test the dbt models that use the reviews. They read the newest file of each year.

Each file holds all the reviews of one year, with IDs that continue where the year before ended. A
new year is added to the others, and another file for the same year replaces only that year. Running
it again with the same file gives the same tables. To go back to an earlier version of a year, run
it with that file, or with its name in S3:

python -m flows.pipelines.clothing_reviews "<path to the CSV>" --year 2025
python -m flows.pipelines.clothing_reviews --from-s3 <name>.csv --year 2025

tools/demo_yearly_files.py shows this step by step.

In Prefect, a flow is the whole job and a task is one step of it. Each task shows up by name in the
Prefect UI, and can be retried without starting over.

Dataset (CC0): https://www.kaggle.com/datasets/nicapotato/womens-ecommerce-clothing-reviews
"""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from prefect import flow, task
from prefect_dbt import PrefectDbtRunner

from flows.classes.dbt import configure_dbt
from flows.classes.retries import RETRY_DELAYS, is_worth_retrying
from flows.classes.s3_to_snowflake import CsvColumn, CsvTable, S3CsvLoader
from flows.classes.snowflake import SnowflakeConnection

# Name in the CSV, name in Snowflake, and type. The order must match the file.
# max_empty is above what the dataset has: 16% of titles, 4% of texts and 0.1% of categories are
# empty, and nothing else
CLOTHING_REVIEWS = CsvTable(
    name="CLOTHING_REVIEWS",
    folder="clothing_reviews",
    columns=(
        CsvColumn("", "REVIEW_ID", "number", unique=True),  # This column has no name in the CSV
        CsvColumn("Clothing ID", "CLOTHING_ID", "number"),
        CsvColumn("Age", "AGE", "number"),
        CsvColumn("Title", "TITLE", "varchar", max_empty=0.25),
        CsvColumn("Review Text", "REVIEW_TEXT", "varchar", max_empty=0.10),
        CsvColumn("Rating", "RATING", "number"),
        CsvColumn("Recommended IND", "RECOMMENDED_IND", "number"),
        CsvColumn("Positive Feedback Count", "POSITIVE_FEEDBACK_COUNT", "number"),
        CsvColumn("Division Name", "DIVISION_NAME", "varchar", max_empty=0.01),
        CsvColumn("Department Name", "DEPARTMENT_NAME", "varchar", max_empty=0.01),
        CsvColumn("Class Name", "CLASS_NAME", "varchar", max_empty=0.01),
    ),
)


@task(
    name="Check the CSV",
    retries=len(RETRY_DELAYS),
    retry_delay_seconds=RETRY_DELAYS,
    retry_condition_fn=is_worth_retrying,
)
def check_csv(csv_path: Path, year: int, allow_fewer_rows: bool) -> int:
    """Fail if the file looks wrong, before anything is uploaded. Returns its row count."""
    with SnowflakeConnection() as connection:
        loader = S3CsvLoader(connection, CLOTHING_REVIEWS)
        return _check(loader, csv_path, year, allow_fewer_rows)


@task(
    name="Check the file in S3",
    retries=len(RETRY_DELAYS),
    retry_delay_seconds=RETRY_DELAYS,
    retry_condition_fn=is_worth_retrying,
)
def check_s3_file(name: str, year: int, allow_fewer_rows: bool) -> tuple[str, int]:
    """Do the same checks on a file that is already in S3. Returns its S3 key and row count."""
    with SnowflakeConnection() as connection, TemporaryDirectory() as folder:
        loader = S3CsvLoader(connection, CLOTHING_REVIEWS)
        copy = Path(folder) / "copy.csv"
        key = loader.download(name, copy)
        return key, _check(loader, copy, year, allow_fewer_rows)


def _check(loader: S3CsvLoader, csv_path: Path, year: int, allow_fewer_rows: bool) -> int:
    rows = loader.check_file(csv_path)
    loader.create_table()
    if not allow_fewer_rows:
        loader.check_size(rows, year)
    return rows


@task(
    name="Upload CSV to S3",
    retries=len(RETRY_DELAYS),
    retry_delay_seconds=RETRY_DELAYS,
    retry_condition_fn=is_worth_retrying,
)
def upload_to_s3(csv_path: Path) -> str:
    """Upload the file, unless S3 already has it. Returns its S3 key."""
    with SnowflakeConnection() as connection:
        return S3CsvLoader(connection, CLOTHING_REVIEWS).upload(csv_path)


@task(
    name="Copy into Snowflake",
    retries=len(RETRY_DELAYS),
    retry_delay_seconds=RETRY_DELAYS,
    retry_condition_fn=is_worth_retrying,
)
def copy_into_snowflake(key: str, expected: int, year: int) -> int:
    """Put the file's rows in the table, replacing those of an earlier run. Returns how many."""
    with SnowflakeConnection() as connection:
        return S3CsvLoader(connection, CLOTHING_REVIEWS).load(key, expected, year)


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
def clothing_reviews_flow(
    year: int,
    csv_path: Path | None = None,
    from_s3: str | None = None,
    allow_fewer_rows: bool = False,
) -> int:
    """Load the CSV into Snowflake through S3, then build its models. Returns the rows loaded.

    Give either csv_path or from_s3. The file replaces the reviews in use for its year, so it must
    have all reviews of that year. Other years stay as they are.

    Args:
        year: The year that the file covers.
        csv_path: A CSV file on this computer.
        from_s3: The name of a CSV file that an earlier run uploaded, such as 1a2b3c.csv.
        allow_fewer_rows: Turn on if the file is meant to have over 10% fewer rows than the one in
            use for the same year.
    """
    # A field left empty in the Prefect UI can arrive as an empty text, which as a path means "."
    has_path = csv_path not in (None, Path())
    if has_path == bool(from_s3):
        raise ValueError("Give either the path of a CSV file or the name of one in S3")
    if from_s3:
        key, expected = check_s3_file(from_s3, year, allow_fewer_rows)
    else:
        expected = check_csv(csv_path, year, allow_fewer_rows)
        key = upload_to_s3(csv_path)
    loaded = copy_into_snowflake(key, expected, year)
    check_row_count(key, expected)
    print(f"Loaded {loaded} rows for {year}. {key} has all {expected} rows in Snowflake.")
    build_dbt_models()
    return loaded


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load the clothing reviews CSV into Snowflake")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("csv_path", type=Path, nargs="?", help="a CSV file on this computer")
    source.add_argument("--from-s3", metavar="NAME", help="a CSV file that is already in S3")
    parser.add_argument("--year", type=int, required=True, help="the year that the file covers")
    parser.add_argument(
        "--allow-fewer-rows",
        action="store_true",
        help="load the file even if it has over 10%% fewer rows than the one in use for its year",
    )
    args = parser.parse_args()
    clothing_reviews_flow(args.year, args.csv_path, args.from_s3, args.allow_fewer_rows)

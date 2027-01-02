"""Walks through loading one file per year, with the real loader and a temporary table.

python -m flows.tools.demo_yearly_files "<path to the clothing reviews CSV>"

The real dataset has no dates, so the years are made up: the first 1,000 reviews play the part of
2025, and the next 1,000 that of 2026. Their IDs continue from one file to the next.

1. Load 2025.
2. Load 2026. It is added to 2025.
3. Load 2026 again. Nothing changes.
4. Load a corrected 2025, with another rating for review 0 and without review 999. 2026 stays.
5. Load the corrected 2025 file as 2026 by mistake. It is refused.
6. Load the first 2025 file again, to go back.

After each step it shows what is in the table, and what the final tables would use: the newest file
of each year. The table is temporary, so Snowflake drops it at the end and the real data is not
touched.
Three small files stay in S3, in the folder demo_yearly_reviews.
"""

import argparse
import csv
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from flows.classes.s3_to_snowflake import S3CsvLoader
from flows.classes.snowflake import SnowflakeConnection
from flows.pipelines.clothing_reviews import CLOTHING_REVIEWS

DEMO_TABLE = replace(CLOTHING_REVIEWS, name="DEMO_YEARLY_REVIEWS", folder="demo_yearly_reviews")
ROWS_PER_YEAR = 1_000

# The same rule as in DBT/models/staging/stg_clothing_reviews.sql
IN_USE = f"""
select
    _FILE_YEAR as FILE_YEAR,
    count(*) as REVIEWS,
    count(distinct REVIEW_ID) as DIFFERENT_IDS,
    max(iff(REVIEW_ID = 0, RATING, null)) as RATING_OF_REVIEW_0
from (
    select *
    from {DEMO_TABLE.name}
    qualify _SOURCE_FILE = first_value(_SOURCE_FILE) over (
        partition by _FILE_YEAR
        order by _LOADED_AT desc, _SOURCE_FILE desc
    )
)
group by _FILE_YEAR
order by _FILE_YEAR
"""


def write_files(source: Path, folder: Path) -> dict[str, Path]:
    """Cut the real file into two years, and make a corrected version of the first one."""
    with source.open(encoding="utf-8-sig", newline="") as file:
        header, *rows = csv.reader(file)
    first, second = rows[:ROWS_PER_YEAR], rows[ROWS_PER_YEAR : 2 * ROWS_PER_YEAR]
    if len(second) < ROWS_PER_YEAR:
        raise ValueError(f"The demo needs a file with at least {2 * ROWS_PER_YEAR} reviews")

    rating = header.index("Rating")
    corrected = [list(row) for row in first[:-1]]
    corrected[0][rating] = "1" if first[0][rating] != "1" else "5"

    files = {}
    for name, content in {"2025": first, "2026": second, "corrected 2025": corrected}.items():
        files[name] = folder / f"{name}.csv"
        with files[name].open("w", encoding="utf-8", newline="") as file:
            csv.writer(file).writerows([header, *content])
    return files


def load(loader: S3CsvLoader, path: Path, year: int) -> None:
    """Do the same as the clothing-reviews flow, without Prefect and dbt."""
    rows = loader.check_file(path)
    loader.check_size(rows, year)
    loader.load(loader.upload(path), rows, year)


def show(connection: SnowflakeConnection) -> None:
    total = connection.query(f"select count(*) as ROW_COUNT from {DEMO_TABLE.name}")
    print(f"   in the table: {total[0]['ROW_COUNT']} rows")
    for row in connection.query(IN_USE):
        rating = row["RATING_OF_REVIEW_0"]
        print(
            f"   in use for {row['FILE_YEAR']}: {row['REVIEWS']} reviews, "
            f"{row['DIFFERENT_IDS']} different IDs"
            + (f", review 0 has {rating} stars" if rating is not None else "")
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Show how yearly files are added and corrected")
    parser.add_argument("csv_path", type=Path)
    source = parser.parse_args().csv_path

    # A temporary table only exists in its own connection, so everything uses the same one
    with TemporaryDirectory() as folder, SnowflakeConnection() as connection:
        files = write_files(source, Path(folder))
        loader = S3CsvLoader(connection, DEMO_TABLE)
        loader.create_table(temporary=True)
        steps = [
            ("Load 2025", "2025", 2025),
            ("Load 2026: added to 2025", "2026", 2026),
            ("Load 2026 again: nothing changes", "2026", 2026),
            ("Load a corrected 2025: 2026 stays", "corrected 2025", 2025),
            ("Load the corrected 2025 file as 2026 by mistake", "corrected 2025", 2026),
            ("Load the first 2025 file again: back to the start", "2025", 2025),
        ]
        for number, (title, name, year) in enumerate(steps, start=1):
            print(f"{number}. {title}")
            try:
                load(loader, files[name], year)
            except ValueError as error:
                print(f"   refused: {error}")
            show(connection)


if __name__ == "__main__":
    main()

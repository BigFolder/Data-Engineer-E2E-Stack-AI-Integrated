"""Loads CSV files into Snowflake through S3.

1. check_file: stop before anything is uploaded if the file has the wrong columns, too many empty
   values or repeated IDs.
2. create_table: create the table on the first run.
3. check_size: stop if the file has far fewer rows than the one in use for the same year, because it
   may be cut off.
4. upload: put the file in S3. For a file that is there already, download gets a copy for the
   checks above instead.
5. load: Snowflake copies the rows from S3 by itself, which is much faster than sending them one by
   one. They replace the rows that an earlier run loaded from the same file, and are saved with the
   year the file covers, so that each year can be added or corrected without touching the others.
6. count_rows: lets the caller check that every row arrived.

A stage is Snowflake's name for a place to read files from, here a folder in our S3 bucket.
pipelines/clothing_reviews.py runs these steps.
"""

import csv
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

from flows.classes.snowflake import SnowflakeConnection

# Names that are safe to put into SQL and S3 paths
_IDENTIFIER = re.compile(r"[A-Z][A-Z0-9_]*")
_FOLDER = re.compile(r"[a-z0-9_]+")
# A file name only, without folders
_CSV_NAME = re.compile(r"[A-Za-z0-9_-]+[.]csv")

# A file with a smaller share of the current rows than this is probably cut off
MIN_SHARE_OF_CURRENT_ROWS = 0.9


@dataclass(frozen=True)
class CsvColumn:
    """A CSV column and the table column it is loaded into.

    max_empty is the largest share of rows that may have no value, from 0 to 1. Set it a bit above
    what is normal, so that a sudden jump stops the load.
    """

    header: str
    name: str
    type: str
    max_empty: float = 0
    unique: bool = False


@dataclass(frozen=True)
class CsvTable:
    """A table and the folder in the stage that holds its CSV files."""

    name: str
    folder: str
    columns: tuple[CsvColumn, ...]

    def __post_init__(self) -> None:
        # These go straight into SQL, so allow plain names only.
        for name in (self.name, *(column.name for column in self.columns)):
            if not _IDENTIFIER.fullmatch(name):
                raise ValueError(f"Not a plain upper-case name: {name!r}")
        if not _FOLDER.fullmatch(self.folder):
            raise ValueError(f"Not a plain lower-case folder name: {self.folder!r}")


class S3CsvLoader:
    """Uploads CSV files to the S3 folder behind a Snowflake stage, and copies them into a table.

    Loading the same file twice is safe: S3 file names are a hash of the contents, and a load first
    deletes the rows that came from the same file. Loading an older file again makes it the newest
    one, so that is also the way back from a bad file.
    """

    def __init__(
        self,
        connection: SnowflakeConnection,
        table: CsvTable,
        stage: str = "S3_RAW",
        s3_client: Any = None,
    ) -> None:
        if not _IDENTIFIER.fullmatch(stage):
            raise ValueError(f"Not a plain upper-case name: {stage!r}")
        self._connection = connection
        self._table = table
        self._stage = stage
        self._s3 = s3_client or boto3.client("s3")

    def check_file(self, path: Path) -> int:
        """Check the file's columns and values, and return the number of data rows.

        Runs before the upload, so a bad file never reaches S3 or Snowflake.
        """
        # utf-8-sig also accepts the invisible mark that Excel puts at the start of a file
        expected = [column.header for column in self._table.columns]
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file)
            header = next(reader, [])
            if header != expected:
                raise ValueError(f"{path.name}: expected columns {expected}, found {header}")
            rows = 0
            empty = [0] * len(expected)
            seen: list[set[str]] = [set() for _ in expected]
            repeated = [0] * len(expected)
            for row in reader:
                if len(row) != len(expected):
                    raise ValueError(
                        f"{path.name}: the row ending on line {reader.line_num} has "
                        f"{len(row)} columns, expected {len(expected)}"
                    )
                rows += 1
                for i, column in enumerate(self._table.columns):
                    value = row[i].strip()
                    if not value:
                        empty[i] += 1
                    elif column.unique:
                        repeated[i] += value in seen[i]
                        seen[i].add(value)
        if not rows:
            raise ValueError(f"{path.name}: the file has no data rows")

        # List every problem at once, so nobody has to fix them one run at a time
        problems = []
        for i, column in enumerate(self._table.columns):
            if empty[i] > column.max_empty * rows:
                problems.append(
                    f"{column.name} is empty in {empty[i]} of {rows} rows "
                    f"(allowed: {column.max_empty:.0%})"
                )
            if repeated[i]:
                problems.append(f"{column.name} repeats an earlier value in {repeated[i]} rows")
        if problems:
            raise ValueError(f"{path.name}: {'; '.join(problems)}")
        return rows

    def check_size(self, rows: int, year: int) -> None:
        """Fail if a file has far fewer rows than the one in use for its year.

        The table must exist.
        """
        result = self._connection.query(
            f"select count(*) as ROW_COUNT from {self._table.name} where _SOURCE_FILE = "
            f"(select _SOURCE_FILE from {self._table.name} where _FILE_YEAR = %s "
            "order by _LOADED_AT desc, _SOURCE_FILE desc limit 1)",
            [year],
        )
        current = result[0]["ROW_COUNT"]
        if rows < MIN_SHARE_OF_CURRENT_ROWS * current:
            raise ValueError(
                f"The file has {rows} rows, but the one in use for {year} has {current}. "
                "It may be cut off. "
                "If it is right, allow fewer rows"
            )

    def upload(self, path: Path) -> str:
        """Upload a file, unless S3 already has the same contents, and return its S3 key."""
        with path.open("rb") as file:
            # A fingerprint of the contents. The same contents always get the same name in S3
            digest = hashlib.file_digest(file, "sha256").hexdigest()[:16]
        bucket, prefix = self._stage_location()
        key = f"{prefix}{self._table.folder}/{digest}.csv"
        if not self._exists(bucket, key):
            self._s3.upload_file(str(path), bucket, key)
        return key

    def download(self, name: str, path: Path) -> str:
        """Save a copy of a file that is already in S3, and return its S3 key."""
        if not _CSV_NAME.fullmatch(name):
            raise ValueError(f"Not the name of a CSV file, such as 1a2b3c.csv: {name!r}")
        bucket, prefix = self._stage_location()
        key = f"{prefix}{self._table.folder}/{name}"
        if not self._exists(bucket, key):
            raise FileNotFoundError(f"S3 has no file {key}")
        self._s3.download_file(bucket, key, str(path))
        return key

    def create_table(self, temporary: bool = False) -> None:
        """Create the table if it does not exist.

        A temporary table is gone when the connection closes.
        """
        columns = ", ".join(f"{column.name} {column.type}" for column in self._table.columns)
        self._connection.query(
            f"create {'temporary ' if temporary else ''}table if not exists {self._table.name} "
            f"({columns}, _SOURCE_FILE varchar, _LOADED_AT timestamp_ltz, _FILE_YEAR number)"
        )
        # For a table from before files had a year
        self._connection.query(
            f"alter table {self._table.name} add column if not exists _FILE_YEAR number"
        )

    def load(self, key: str, expected: int, year: int) -> int:
        """Replace the rows of one S3 file, all or nothing, and return how many there are.

        If a row is invalid, the number of rows is wrong or an ID belongs to another year, the table
        stays as it was: the unfinished transaction is undone.
        """
        self._connection.query("begin")
        try:
            loaded = self._replace(key, expected, year)
        except Exception:
            self._connection.query("rollback")
            raise
        self._connection.query("commit")
        return loaded

    def _replace(self, key: str, expected: int, year: int) -> int:
        names = ", ".join(column.name for column in self._table.columns)
        # Snowflake calls the columns of a file $1, $2, and so on
        fields = ", ".join(f"${i}" for i in range(1, len(self._table.columns) + 1))
        # In a transaction, so other connections see the delete and the new rows at once, or
        # neither. Rows without a year are from before files had one
        self._connection.query(
            f"delete from {self._table.name} where _SOURCE_FILE = %s "
            "and (_FILE_YEAR = %s or _FILE_YEAR is null)",
            [key, year],
        )
        # metadata$... records which file each row came from, and when it was loaded.
        # Snowflake remembers which files it has loaded and skips them. force turns that off,
        # because the delete above already prevents duplicates.
        results = self._connection.query(
            f"copy into {self._table.name} ({names}, _SOURCE_FILE, _LOADED_AT, _FILE_YEAR) "
            f"from (select {fields}, metadata$filename, metadata$start_scan_time, {int(year)} "
            f"from @{self._stage}/{self._table.folder}/) "
            "file_format = (type = csv skip_header = 1 field_optionally_enclosed_by = '\"' "
            "escape_unenclosed_field = none empty_field_as_null = true null_if = ()) "
            "files = (%s) force = true on_error = abort_statement",
            [key.rpartition("/")[2]],
        )
        # Without a matching file, Snowflake returns a single row without this column
        loaded = sum(result.get("rows_loaded", 0) for result in results)
        if loaded != expected:
            raise ValueError(f"{key}: expected to load {expected} rows, but loaded {loaded}")
        for column in self._table.columns:
            if column.unique:
                self._check_other_years(column.name, key, year)
        return loaded

    def _check_other_years(self, column: str, key: str, year: int) -> None:
        """Fail if the file has IDs that are in use for another year.

        For example, if a file is loaded again with the wrong year.
        """
        table = self._table.name
        result = self._connection.query(
            # The newest file of each other year
            f"with other_files as (select _FILE_YEAR, _SOURCE_FILE from {table} "
            "where _FILE_YEAR is distinct from %s group by _FILE_YEAR, _SOURCE_FILE "
            "qualify row_number() over (partition by _FILE_YEAR "
            "order by max(_LOADED_AT) desc, _SOURCE_FILE desc) = 1) "
            f"select count(*) as CLASHES from {table} as new "
            f"inner join {table} as other on new.{column} = other.{column} "
            "inner join other_files on other._SOURCE_FILE = other_files._SOURCE_FILE "
            "and other._FILE_YEAR is not distinct from other_files._FILE_YEAR "
            "where new._SOURCE_FILE = %s and new._FILE_YEAR = %s",
            [year, key, year],
        )
        clashes = result[0]["CLASHES"]
        if clashes:
            raise ValueError(
                f"{key}: {clashes} values of {column} are already in use for another year. "
                f"Check that {year} is the right year. IDs must continue where the last file ended"
            )

    def count_rows(self, key: str) -> int:
        """Return the number of rows in the table that came from one S3 file."""
        result = self._connection.query(
            f"select count(*) as ROW_COUNT from {self._table.name} where _SOURCE_FILE = %s", [key]
        )
        return result[0]["ROW_COUNT"]

    def _stage_location(self) -> tuple[str, str]:
        """Ask Snowflake where the stage points, so the bucket is configured in one place."""
        for row in self._connection.query(f"describe stage {self._stage}"):
            if (row["parent_property"], row["property"]) == ("STAGE_LOCATION", "URL"):
                url = json.loads(row["property_value"])[0]
                bucket, _, prefix = url.removeprefix("s3://").partition("/")
                return bucket, prefix
        raise ValueError(f"Stage {self._stage} has no S3 location")

    def _exists(self, bucket: str, key: str) -> bool:
        """Check whether S3 has the file. Any error other than "not found" is a real problem."""
        try:
            self._s3.head_object(Bucket=bucket, Key=key)
        except ClientError as error:
            if error.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return False
            raise
        return True

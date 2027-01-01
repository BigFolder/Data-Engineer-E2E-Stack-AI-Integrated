"""Loads CSV files into Snowflake through S3.

1. check_file: stop early if the file does not look as expected.
2. upload: put the file in S3.
3. create_table: create the table on the first run.
4. load: Snowflake copies the rows from S3 by itself, which is much faster than sending them one by
   one.
5. count_rows: lets the caller check that every row arrived.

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


@dataclass(frozen=True)
class CsvColumn:
    """A CSV column and the table column it is loaded into."""

    header: str
    name: str
    type: str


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

    Loading the same file twice is safe: S3 file names include a hash of the contents, and
    Snowflake skips files it has already loaded.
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
        """Check the header and the width of every row, and return the number of data rows."""
        # utf-8-sig also accepts the invisible mark that Excel puts at the start of a file
        expected = [column.header for column in self._table.columns]
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file)
            header = next(reader, [])
            if header != expected:
                raise ValueError(f"{path.name}: expected columns {expected}, found {header}")
            rows = 0
            for row in reader:
                if len(row) != len(expected):
                    raise ValueError(
                        f"{path.name}: the row ending on line {reader.line_num} has "
                        f"{len(row)} columns, expected {len(expected)}"
                    )
                rows += 1
        return rows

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

    def create_table(self) -> None:
        """Create the table if it does not exist."""
        columns = ", ".join(f"{column.name} {column.type}" for column in self._table.columns)
        self._connection.query(
            f"create table if not exists {self._table.name} "
            f"({columns}, _SOURCE_FILE varchar, _LOADED_AT timestamp_ltz)"
        )

    def load(self) -> int:
        """Copy files that are not loaded yet, and return the number of rows added.

        If any row is invalid, nothing is loaded.
        """
        names = ", ".join(column.name for column in self._table.columns)
        # Snowflake calls the columns of a file $1, $2, and so on
        fields = ", ".join(f"${i}" for i in range(1, len(self._table.columns) + 1))
        # metadata$... records which file each row came from, and when it was loaded
        results = self._connection.query(
            f"copy into {self._table.name} ({names}, _SOURCE_FILE, _LOADED_AT) "
            f"from (select {fields}, metadata$filename, metadata$start_scan_time "
            f"from @{self._stage}/{self._table.folder}/) "
            "file_format = (type = csv skip_header = 1 field_optionally_enclosed_by = '\"' "
            "escape_unenclosed_field = none empty_field_as_null = true null_if = ()) "
            "pattern = '.*[.]csv' on_error = abort_statement"
        )
        # With nothing new to load, Snowflake returns a single row without this column.
        return sum(result.get("rows_loaded", 0) for result in results)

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

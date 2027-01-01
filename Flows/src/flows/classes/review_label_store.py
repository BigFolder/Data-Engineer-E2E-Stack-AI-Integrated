"""Saves Claude's review labels, and the batches they came from, in RAW.

CLAUDE_REVIEW_BATCHES has one row for every batch we paid for. COLLECTED_AT stays empty until its
results are saved, so an interrupted run can be picked up later.
CLAUDE_REVIEW_LABELS has one row for every result. dbt builds its models from it.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict
from itertools import batched

from flows.classes.claude_reviews import MODEL, PROMPT_VERSION, ReviewResult
from flows.classes.snowflake import SnowflakeConnection

# Keeps each statement well under Snowflake's size limit
ROWS_PER_INSERT = 500


class ReviewLabelStore:
    """Keeps track of what has been paid for, so that no review is paid for twice."""

    def __init__(self, connection: SnowflakeConnection) -> None:
        self._connection = connection

    def create_tables(self) -> None:
        """Create the tables if they do not exist."""
        self._connection.query(
            "create table if not exists CLAUDE_REVIEW_BATCHES ("
            "BATCH_ID varchar, MODEL varchar, PROMPT_VERSION varchar, REVIEW_COUNT number, "
            "SUBMITTED_AT timestamp_ltz, COLLECTED_AT timestamp_ltz)"
        )
        self._connection.query(
            "create table if not exists CLAUDE_REVIEW_LABELS ("
            "REVIEW_ID number, INPUT_HASH varchar, STATUS varchar, SENTIMENT varchar, "
            "MAIN_TOPIC varchar, SIZING_ISSUE varchar, SUMMARY varchar, INPUT_TOKENS number, "
            "OUTPUT_TOKENS number, MODEL varchar, PROMPT_VERSION varchar, BATCH_ID varchar, "
            "LABELED_AT timestamp_ltz)"
        )

    def add_batch(self, batch_id: str, review_count: int) -> None:
        """Record a batch as soon as it is submitted, so a later run can collect it."""
        self._connection.query(
            "insert into CLAUDE_REVIEW_BATCHES select %s, %s, %s, %s, current_timestamp(), null",
            [batch_id, MODEL, PROMPT_VERSION, review_count],
        )

    def open_batches(self) -> list[str]:
        """Return the batches whose results are not saved yet, oldest first."""
        rows = self._connection.query(
            "select BATCH_ID from CLAUDE_REVIEW_BATCHES where COLLECTED_AT is null "
            "order by SUBMITTED_AT"
        )
        return [row["BATCH_ID"] for row in rows]

    def labeled(self) -> set[tuple[int, str]]:
        """Return the ID and text hash of each review done with the current model and prompt.

        Includes reviews that Claude refused or answered badly, because those cost money too.
        """
        rows = self._connection.query(
            "select REVIEW_ID, INPUT_HASH from CLAUDE_REVIEW_LABELS "
            "where MODEL = %s and PROMPT_VERSION = %s",
            [MODEL, PROMPT_VERSION],
        )
        return {(row["REVIEW_ID"], row["INPUT_HASH"]) for row in rows}

    def average_output_tokens(self) -> float | None:
        """Return the measured average for the current model and prompt, or None without data."""
        rows = self._connection.query(
            "select avg(OUTPUT_TOKENS) as AVERAGE from CLAUDE_REVIEW_LABELS "
            "where MODEL = %s and PROMPT_VERSION = %s",
            [MODEL, PROMPT_VERSION],
        )
        average = rows[0]["AVERAGE"]
        return None if average is None else float(average)

    def save(self, batch_id: str, results: Sequence[ReviewResult]) -> None:
        """Save a batch's results and mark it as collected, all or nothing.

        Saving the same batch again replaces its rows. If this fails, closing the connection
        undoes the unfinished transaction.
        """
        # A transaction: other connections see all of the changes below at once, or none of them
        self._connection.query("begin")
        self._connection.query("delete from CLAUDE_REVIEW_LABELS where BATCH_ID = %s", [batch_id])
        # Send the results as JSON, and let Snowflake turn them into rows: flatten makes one row of
        # each item in the list, and value:status::varchar reads one field and sets its type.
        for rows in batched(results, ROWS_PER_INSERT):
            self._connection.query(
                "insert into CLAUDE_REVIEW_LABELS "
                "select value:review_id::number, value:input_hash::varchar, value:status::varchar, "
                "value:labels:sentiment::varchar, value:labels:main_topic::varchar, "
                "value:labels:sizing_issue::varchar, value:labels:summary::varchar, "
                "value:input_tokens::number, value:output_tokens::number, "
                "batches.MODEL, batches.PROMPT_VERSION, batches.BATCH_ID, current_timestamp() "
                "from table(flatten(parse_json(%s))) "
                "cross join CLAUDE_REVIEW_BATCHES as batches where batches.BATCH_ID = %s",
                [json.dumps([_as_dict(result) for result in rows]), batch_id],
            )
        self._connection.query(
            "update CLAUDE_REVIEW_BATCHES set COLLECTED_AT = current_timestamp() "
            "where BATCH_ID = %s",
            [batch_id],
        )
        self._connection.query("commit")


def _as_dict(result: ReviewResult) -> dict[str, object]:
    labels = result.labels.model_dump() if result.labels else None
    return {**asdict(result), "labels": labels}

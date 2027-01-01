"""The reviews as AI models get them. Shared by the labeling and embedding flows."""

from dataclasses import dataclass

from flows.classes.snowflake import SnowflakeConnection


@dataclass(frozen=True)
class Review:
    """A review for an AI model. The hash is 32 characters, and changes when the text does."""

    review_id: int
    input_hash: str
    input_text: str


def load_reviews(connection: SnowflakeConnection) -> list[Review]:
    """Return every review with text. Needs the dbt login, because they are in ANALYTICS."""
    # Ordering by hash gives a mixed sample that is the same every time
    rows = connection.query(
        "select REVIEW_ID, INPUT_HASH, INPUT_TEXT from INT_CLOTHING_REVIEWS_FOR_AI "
        "order by INPUT_HASH, REVIEW_ID"
    )
    return [Review(row["REVIEW_ID"], row["INPUT_HASH"], row["INPUT_TEXT"]) for row in rows]

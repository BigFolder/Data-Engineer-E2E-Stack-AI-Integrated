"""Finds reviews by meaning, for the chatbot. This is the retrieval in RAG.

An embedding is a list of numbers that captures what a text means, so texts that mean the same get
similar numbers even if they share no words: "itchy" is close to "scratchy".

1. pipelines/embed_reviews.py makes an embedding of every review, and EmbeddingStore saves them.
2. dbt copies the current ones to ANALYTICS, where the chatbot can read them.
3. ReviewSearch makes an embedding of what the user is looking for, and Snowflake returns the
   reviews with the most similar ones.

The embedding model is small and runs on this computer, so it is free.
"""

import json
from collections.abc import Iterator, Sequence
from itertools import batched
from typing import Any

from flows.classes.reviews import Review
from flows.classes.snowflake import SnowflakeConnection

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384

# Keeps each statement under Snowflake's size limit
ROWS_PER_INSERT = 200

SEARCH_RESULTS = 10

# Conditions that a search can add, and the filter that each belongs to
FILTERS = {
    "clothing_id": "reviews.clothing_id = %(clothing_id)s",
    "department_name": "lower(reviews.department_name) = lower(%(department_name)s)",
    "class_name": "lower(reviews.class_name) = lower(%(class_name)s)",
    "min_rating": "reviews.rating >= %(min_rating)s",
    "max_rating": "reviews.rating <= %(max_rating)s",
}


class Embedder:
    """Turns texts into embeddings. Downloads the model, about 70 MB, the first time."""

    def __init__(self) -> None:
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            # Slow to import, so only when needed
            from fastembed import TextEmbedding

            self._model = TextEmbedding(EMBEDDING_MODEL)
        return self._model

    def reviews(self, texts: Sequence[str]) -> Iterator[list[float]]:
        return (vector.tolist() for vector in self._load().passage_embed(texts))

    def question(self, text: str) -> list[float]:
        return next(iter(self._load().query_embed(text))).tolist()


class EmbeddingStore:
    """Saves embeddings in RAW."""

    def __init__(self, connection: SnowflakeConnection) -> None:
        self._connection = connection

    def create_table(self) -> None:
        self._connection.query(
            "create table if not exists REVIEW_EMBEDDINGS (REVIEW_ID number, INPUT_HASH varchar, "
            f"MODEL varchar, EMBEDDING vector(float, {DIMENSIONS}), EMBEDDED_AT timestamp_ltz)"
        )

    def embedded(self) -> set[tuple[int, str]]:
        """Return the ID and text hash of each review that the current model has done."""
        rows = self._connection.query(
            "select REVIEW_ID, INPUT_HASH from REVIEW_EMBEDDINGS where MODEL = %s",
            [EMBEDDING_MODEL],
        )
        return {(row["REVIEW_ID"], row["INPUT_HASH"]) for row in rows}

    def save(self, reviews: Sequence[Review], embeddings: Sequence[Sequence[float]]) -> None:
        # Six decimals are plenty for comparing, and make the statements much smaller
        items = [
            [review.review_id, review.input_hash, [round(number, 6) for number in embedding]]
            for review, embedding in zip(reviews, embeddings, strict=True)
        ]
        for rows in batched(items, ROWS_PER_INSERT):
            # Sent as JSON. flatten makes one row of each item in the list.
            self._connection.query(
                "insert into REVIEW_EMBEDDINGS select value[0]::number, value[1]::varchar, %s, "
                f"value[2]::array::vector(float, {DIMENSIONS}), current_timestamp() "
                "from table(flatten(parse_json(%s)))",
                [EMBEDDING_MODEL, json.dumps(rows, separators=(",", ":"))],
            )


class ReviewSearch:
    """Searches the reviews with the chatbot's read-only connection."""

    def __init__(self, connection: SnowflakeConnection, embedder: Embedder | None = None) -> None:
        self._connection = connection
        self._embedder = embedder or Embedder()

    def find(self, text: str, **filters: int | str | None) -> tuple[str, list[dict[str, Any]]]:
        """Return the SQL and the reviews that are closest in meaning, closest first.

        There are always results, even if no review is really about the text.
        """
        used = {name: value for name, value in filters.items() if value is not None}
        unknown = used.keys() - FILTERS.keys()
        if unknown:
            raise ValueError(f"Unknown filters: {', '.join(sorted(unknown))}")
        # Values never go into the SQL itself, only the fixed conditions above
        conditions = "".join(f"\n    and {FILTERS[name]}" for name in used)
        sql = f"""\
select
    reviews.review_id,
    reviews.clothing_id,
    reviews.class_name,
    reviews.rating,
    reviews.review_title,
    reviews.review_text,
    round(vector_cosine_similarity(
        embeddings.embedding, parse_json(%(embedding)s)::array::vector(float, {DIMENSIONS})
    ), 3) as similarity
from fct_clothing_review_embeddings as embeddings
inner join fct_clothing_reviews as reviews
    on embeddings.review_id = reviews.review_id
where embeddings.model_name = %(model)s{conditions}
order by similarity desc, reviews.review_id
limit {SEARCH_RESULTS}"""
        embedding = json.dumps(self._embedder.question(text))
        rows = self._connection.query(
            sql, {"embedding": embedding, "model": EMBEDDING_MODEL, **used}
        )
        # For people to read, so without the 384 numbers
        shown = {"embedding": "<embedding of the search text>", "model": EMBEDDING_MODEL, **used}
        return sql % {name: repr(value) for name, value in shown.items()}, rows

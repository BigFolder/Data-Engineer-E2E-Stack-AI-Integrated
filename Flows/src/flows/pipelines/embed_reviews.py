"""Makes the reviews searchable by meaning, for the chatbot.

The flow at the bottom runs these steps:

1. Find the reviews without an embedding. classes/review_search.py explains what that is.
2. Make the embeddings on this computer, and save them in RAW. This is free.
3. Build and test the dbt model that the chatbot searches.

python -m flows.pipelines.embed_reviews
"""

from itertools import batched

from prefect import flow, task
from prefect_dbt import PrefectDbtRunner

from flows.classes.dbt import DBT_PREFIX, configure_dbt
from flows.classes.retries import RETRY_DELAYS, is_worth_retrying
from flows.classes.review_search import Embedder, EmbeddingStore
from flows.classes.reviews import Review, load_reviews
from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings

# Saved after every part, so an interrupted run continues where it stopped
REVIEWS_PER_PART = 2_000

RETRIES = {
    "retries": len(RETRY_DELAYS),
    "retry_delay_seconds": RETRY_DELAYS,
    "retry_condition_fn": is_worth_retrying,
}


@task(name="Find reviews to embed", **RETRIES)
def find_new_reviews() -> list[Review]:
    with SnowflakeConnection() as connection:
        store = EmbeddingStore(connection)
        store.create_table()
        done = store.embedded()
    with SnowflakeConnection(SnowflakeSettings.load(DBT_PREFIX)) as connection:
        reviews = load_reviews(connection)
    return [review for review in reviews if (review.review_id, review.input_hash) not in done]


# A retry can save some reviews twice. That is harmless, because dbt keeps one of each.
@task(name="Embed and save", **RETRIES)
def embed_and_save(reviews: list[Review]) -> None:
    embeddings = list(Embedder().reviews([review.input_text for review in reviews]))
    with SnowflakeConnection() as connection:
        EmbeddingStore(connection).save(reviews, embeddings)


def build_dbt_models() -> None:
    """Build and test the models that use the embeddings."""
    configure_dbt()
    PrefectDbtRunner().invoke(["build", "--select", "source:raw.review_embeddings+"])


@flow(name="embed-reviews", log_prints=True)
def embed_reviews_flow() -> int:
    """Embed the reviews that are new or changed. Returns how many there were."""
    reviews = find_new_reviews()
    print(f"{len(reviews)} reviews to embed")
    done = 0
    for part in batched(reviews, REVIEWS_PER_PART):
        embed_and_save(list(part))
        done += len(part)
        print(f"{done} of {len(reviews)} done")
    build_dbt_models()
    return len(reviews)


if __name__ == "__main__":
    embed_reviews_flow()

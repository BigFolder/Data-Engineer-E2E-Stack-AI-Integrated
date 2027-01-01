"""The smallest possible flow: a starting point for new ones, and a check that Prefect works."""

from prefect import flow, task


@task(name="Extract")
def extract() -> list[int]:
    """Placeholder for reading from a source."""
    return [1, 2, 3]


@task(name="Transform")
def transform(rows: list[int]) -> list[int]:
    """Placeholder for a transformation."""
    return [row * 2 for row in rows]


@flow(name="example", log_prints=True)
def example_flow() -> list[int]:
    """Placeholder flow showing how tasks are wired together."""
    rows = transform(extract())
    print(f"Processed {len(rows)} rows")
    return rows


if __name__ == "__main__":
    example_flow()

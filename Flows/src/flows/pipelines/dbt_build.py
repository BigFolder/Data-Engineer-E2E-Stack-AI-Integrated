"""Rebuilds the dbt models in Snowflake and runs their tests, without loading any new data.

Use this after changing a model in DBT/. The flows that load or create data build the models that
use it themselves, as their last step.

The flow at the bottom runs these steps:

1. Give dbt its Snowflake login, which can only read RAW and build in ANALYTICS.
2. Run "dbt build": create the models in the right order, and run the tests of each one.

Each model and test shows up as its own task in Prefect. The flow fails if any of them does.

python -m flows.pipelines.dbt_build
python -m flows.pipelines.dbt_build --select agg_clothing_reviews_by_age_group+
"""

import argparse

from prefect import flow
from prefect_dbt import PrefectDbtRunner

from flows.classes.dbt import configure_dbt


@flow(name="dbt-build", log_prints=True)
def dbt_build_flow(select: str = "") -> None:
    """Build and test the dbt models.

    Args:
        select: Which models, such as "fct_clothing_reviews". Add a + at the end to include
            everything that is built from it. Leave empty for the whole project.
    """
    configure_dbt()
    command = ["build"]
    if select:
        command += ["--select", *select.split()]
    print(f"dbt {' '.join(command)}")
    PrefectDbtRunner().invoke(command)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build and test the dbt models")
    parser.add_argument("--select", default="", help="which models (default: all)")
    dbt_build_flow(parser.parse_args().select)

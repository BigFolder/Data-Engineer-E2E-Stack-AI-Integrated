"""Runs dbt on the project in DBT/, with the dbt login from .env or Parameter Store.

python -m flows.tools.run_dbt build --select stg_clothing_reviews
"""

import sys

from dbt.cli.main import cli

from flows.classes.dbt import configure_dbt


def main() -> None:
    configure_dbt()
    cli(sys.argv[1:])


if __name__ == "__main__":
    main()

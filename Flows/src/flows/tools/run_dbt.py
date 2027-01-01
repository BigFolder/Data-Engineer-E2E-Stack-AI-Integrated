"""Runs dbt on the project in DBT/, with the dbt login from .env or Parameter Store.

python -m flows.tools.run_dbt build --select stg_clothing_reviews
"""

import os
import sys
from pathlib import Path

from dbt.cli.main import cli

from flows.classes.snowflake import SnowflakeSettings

DBT_PREFIX = "DBT_SNOWFLAKE"
PROJECT_DIR = Path(__file__).parents[4] / "DBT"


def dbt_environment(settings: SnowflakeSettings) -> dict[str, str]:
    """Return the variables that DBT/profiles.yml reads.

    dbt hides values from its logs when their names start with DBT_ENV_SECRET_.
    """
    values = {
        "DBT_SNOWFLAKE_ACCOUNT": settings.account,
        "DBT_SNOWFLAKE_USER": settings.user,
        "DBT_SNOWFLAKE_ROLE": settings.role,
        "DBT_SNOWFLAKE_WAREHOUSE": settings.warehouse,
        "DBT_SNOWFLAKE_DATABASE": settings.database,
        "DBT_SNOWFLAKE_SCHEMA": settings.schema,
        "DBT_ENV_SECRET_PRIVATE_KEY": settings.private_key,
        "DBT_ENV_SECRET_PRIVATE_KEY_PASSPHRASE": settings.private_key_passphrase,
    }
    return {name: value or "" for name, value in values.items()}


def main() -> None:
    os.environ.update(dbt_environment(SnowflakeSettings.load(DBT_PREFIX)))
    os.environ.setdefault("DBT_PROJECT_DIR", str(PROJECT_DIR))
    os.environ.setdefault("DBT_PROFILES_DIR", str(PROJECT_DIR))
    cli(sys.argv[1:])


if __name__ == "__main__":
    main()

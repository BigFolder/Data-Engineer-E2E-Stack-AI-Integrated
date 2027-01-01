"""Runs one read-only query with the dbt login, and prints the rows as JSON.

python -m flows.tools.query "select * from RAW.CLOTHING_REVIEWS" --limit 5
"""

import argparse
import json

from flows.classes.dbt import DBT_PREFIX
from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings, check_read_only


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one read-only Snowflake query")
    parser.add_argument("sql")
    parser.add_argument("--limit", type=int, default=20, help="most rows to print (default: 20)")
    args = parser.parse_args()

    check_read_only(args.sql)
    with SnowflakeConnection(SnowflakeSettings.load(DBT_PREFIX)) as connection:
        rows = connection.query(args.sql)
    for row in rows[: args.limit]:
        # ASCII output, because Windows terminals cannot print every character
        print(json.dumps(row, default=str))
    print(f"{min(len(rows), args.limit)} of {len(rows)} rows shown")


if __name__ == "__main__":
    main()

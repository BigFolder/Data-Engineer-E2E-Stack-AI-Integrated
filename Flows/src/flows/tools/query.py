"""Runs one read-only query with the dbt login, and prints the rows as JSON.

python -m flows.tools.query "select * from RAW.CLOTHING_REVIEWS" --limit 5
"""

import argparse
import json
import re

from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings
from flows.tools.run_dbt import DBT_PREFIX

READ_ONLY_STARTS = ("select", "with", "show", "describe", "desc", "explain")
_COMMENTS = re.compile(r"\A(\s+|--[^\n]*(\n|\Z)|/\*.*?\*/)*", re.DOTALL)


def check_read_only(sql: str) -> None:
    """Refuse statements that could change data. Snowflake itself refuses several at once."""
    words = _COMMENTS.sub("", sql, count=1).split(maxsplit=1)
    first_word = words[0].lower() if words else ""
    if first_word not in READ_ONLY_STARTS:
        raise ValueError(f"Only read-only queries are allowed, not {first_word or 'nothing'!r}")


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

"""Snowflake connection using key-pair authentication.

All our Python code reaches Snowflake through here. Only dbt and Terraform connect by
themselves. Snowflake holds the public key, and we prove who we are with the private key, which
is never sent.
"""

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

import boto3
import snowflake.connector
from dotenv import load_dotenv

DEFAULT_PREFIX = "SNOWFLAKE"

# The only statements that check_read_only lets through
READ_ONLY_STARTS = ("select", "with", "show", "describe", "desc", "explain")
# Spaces and comments at the start, which could otherwise hide the first word
_COMMENTS = re.compile(r"\A(\s+|--[^\n]*(\n|\Z)|/\*.*?\*/)*", re.DOTALL)


@dataclass(frozen=True)
class SnowflakeSettings:
    """Connection settings. The key and passphrase are left out of repr so they stay out of logs."""

    account: str
    user: str
    private_key: str = field(repr=False)
    private_key_passphrase: str | None = field(default=None, repr=False)
    role: str | None = None
    warehouse: str | None = None
    database: str | None = None
    schema: str | None = None

    @classmethod
    def load(cls, prefix: str = DEFAULT_PREFIX) -> Self:
        """Use Parameter Store if <prefix>_PARAMETER_PATH is set, otherwise use .env.

        The prefix selects the login: SNOWFLAKE for the flows, DBT_SNOWFLAKE for dbt and
        CHATBOT_SNOWFLAKE for the chatbot.
        """
        load_dotenv()
        path = os.getenv(f"{prefix}_PARAMETER_PATH")
        return cls.from_parameter_store(path) if path else cls.from_env(prefix)

    @classmethod
    def from_env(cls, prefix: str = DEFAULT_PREFIX) -> Self:
        """Read <prefix>_* variables. The private key is read from <prefix>_PRIVATE_KEY_PATH."""
        names = (
            "account",
            "user",
            "private_key_passphrase",
            "role",
            "warehouse",
            "database",
            "schema",
        )
        values = {name: os.getenv(f"{prefix}_{name.upper()}") for name in names}
        # .env holds the path of the key, not the key itself
        key_path = os.getenv(f"{prefix}_PRIVATE_KEY_PATH")
        if key_path:
            values["private_key"] = Path(key_path).expanduser().read_text(encoding="utf-8")
        return cls._from_values(values, source=f"environment ({prefix}_* variables)")

    @classmethod
    def from_parameter_store(cls, path: str, client: Any = None) -> Self:
        """Read parameters stored under a path, such as /data-stack/dev/snowflake/account."""
        client = client or boto3.client("ssm")
        prefix = path.rstrip("/") + "/"
        pages = client.get_paginator("get_parameters_by_path").paginate(
            Path=prefix, WithDecryption=True
        )
        values = {
            parameter["Name"].removeprefix(prefix): parameter["Value"]
            for page in pages
            for parameter in page["Parameters"]
        }
        return cls._from_values(values, source=f"Parameter Store path {prefix}")

    @classmethod
    def _from_values(cls, values: Mapping[str, str | None], source: str) -> Self:
        # Keep only the settings that exist above, and treat empty ones as missing
        known = {name: values.get(name) or None for name in cls.__dataclass_fields__}
        missing = [name for name in ("account", "user", "private_key") if not known[name]]
        if missing:
            raise ValueError(f"Missing Snowflake settings in {source}: {', '.join(missing)}")
        return cls(**known)


class SnowflakeConnection:
    """Opens a connection on entry and always closes it on exit.

    with SnowflakeConnection() as snowflake:
        rows = snowflake.query("select * from orders where id = %s", [1])
    """

    def __init__(self, settings: SnowflakeSettings | None = None) -> None:
        self._settings = settings or SnowflakeSettings.load()
        self._connection: Any = None

    def __enter__(self) -> Self:
        settings = self._settings
        self._connection = snowflake.connector.connect(
            # Log in with a token signed by the private key
            authenticator="SNOWFLAKE_JWT",
            account=settings.account,
            user=settings.user,
            private_key=settings.private_key,
            private_key_password=settings.private_key_passphrase,
            role=settings.role,
            warehouse=settings.warehouse,
            database=settings.database,
            schema=settings.schema,
        )
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def query(
        self,
        sql: str,
        params: Sequence[Any] | Mapping[str, Any] | None = None,
        max_rows: int | None = None,
    ) -> list[dict[str, Any]]:
        """Run one statement and return its rows, or the first max_rows, as dictionaries.

        Pass values through params, never by formatting them into the SQL.
        """
        if self._connection is None:
            raise RuntimeError("Use SnowflakeConnection in a 'with' block")
        # DictCursor returns rows as {"COLUMN": value}
        with self._connection.cursor(snowflake.connector.DictCursor) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall() if max_rows is None else cursor.fetchmany(max_rows)


def check_read_only(sql: str) -> None:
    """Refuse statements that could change data. Snowflake itself refuses several at once."""
    words = _COMMENTS.sub("", sql, count=1).split(maxsplit=1)
    first_word = words[0].lower() if words else ""
    if first_word not in READ_ONLY_STARTS:
        raise ValueError(f"Only read-only queries are allowed, not {first_word or 'nothing'!r}")

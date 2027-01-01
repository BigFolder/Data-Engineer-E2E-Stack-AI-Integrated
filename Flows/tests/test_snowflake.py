from unittest.mock import MagicMock

import pytest

from flows.classes import snowflake as module
from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    """Keep a developer's real .env and SNOWFLAKE_* variables out of the tests."""
    monkeypatch.setattr(module, "load_dotenv", lambda: None)
    for name in list(module.os.environ):
        if name.startswith(("SNOWFLAKE_", "DBT_SNOWFLAKE_")):
            monkeypatch.delenv(name)


def fake_ssm(*pages):
    client = MagicMock()
    client.get_paginator.return_value.paginate.return_value = [
        {"Parameters": [{"Name": name, "Value": value} for name, value in page.items()]}
        for page in pages
    ]
    return client


def test_load_reads_environment_and_key_file(monkeypatch, tmp_path):
    key_file = tmp_path / "key.p8"
    key_file.write_text("PEM")
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "acct")
    monkeypatch.setenv("SNOWFLAKE_USER", "svc")
    monkeypatch.setenv("SNOWFLAKE_ROLE", "")
    monkeypatch.setenv("SNOWFLAKE_PRIVATE_KEY_PATH", str(key_file))

    settings = SnowflakeSettings.load()

    assert (settings.account, settings.user, settings.private_key) == ("acct", "svc", "PEM")
    assert settings.role is None


def test_prefix_keeps_logins_apart(monkeypatch, tmp_path):
    key_file = tmp_path / "key.p8"
    key_file.write_text("PEM")
    for prefix in ("SNOWFLAKE", "DBT_SNOWFLAKE"):
        monkeypatch.setenv(f"{prefix}_ACCOUNT", "acct")
        monkeypatch.setenv(f"{prefix}_USER", prefix)
        monkeypatch.setenv(f"{prefix}_PRIVATE_KEY_PATH", str(key_file))

    assert SnowflakeSettings.load().user == "SNOWFLAKE"
    assert SnowflakeSettings.load("DBT_SNOWFLAKE").user == "DBT_SNOWFLAKE"


def test_load_prefers_parameter_store(monkeypatch):
    client = fake_ssm(
        {"/dev/snowflake/account": "acct", "/dev/snowflake/user": "svc"},
        {"/dev/snowflake/private_key": "PEM"},
    )
    monkeypatch.setattr(module.boto3, "client", lambda service: client)
    monkeypatch.setenv("SNOWFLAKE_PARAMETER_PATH", "/dev/snowflake")

    assert SnowflakeSettings.load() == SnowflakeSettings("acct", "svc", "PEM")
    client.get_paginator.return_value.paginate.assert_called_once_with(
        Path="/dev/snowflake/", WithDecryption=True
    )


def test_missing_settings_are_named():
    with pytest.raises(ValueError, match="account, user, private_key"):
        SnowflakeSettings.from_env()


def test_secrets_are_not_in_repr():
    text = repr(SnowflakeSettings("acct", "svc", "SECRET-KEY", "SECRET-PHRASE"))
    assert "SECRET" not in text


def test_connection_queries_and_closes_on_error(monkeypatch):
    connect = MagicMock()
    monkeypatch.setattr(module.snowflake.connector, "connect", connect)
    cursor = connect.return_value.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [{"ID": 1}]

    with pytest.raises(RuntimeError, match="boom"):
        with SnowflakeConnection(SnowflakeSettings("acct", "svc", "PEM", "phrase")) as connection:
            assert connection.query("select %s", [1]) == [{"ID": 1}]
            raise RuntimeError("boom")

    cursor.execute.assert_called_once_with("select %s", [1])
    assert connect.call_args.kwargs["private_key_password"] == "phrase"
    connect.return_value.close.assert_called_once()


def test_query_needs_with_block():
    with pytest.raises(RuntimeError, match="with"):
        SnowflakeConnection(SnowflakeSettings("acct", "svc", "PEM")).query("select 1")

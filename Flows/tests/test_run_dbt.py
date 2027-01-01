from flows.classes.snowflake import SnowflakeSettings
from flows.tools.run_dbt import PROJECT_DIR, dbt_environment


def test_secrets_use_names_that_dbt_hides():
    environment = dbt_environment(SnowflakeSettings("acct", "svc", "SECRET-KEY", "SECRET-PHRASE"))

    secret_names = {name for name, value in environment.items() if "SECRET-" in value}
    assert len(secret_names) == 2
    assert all(name.startswith("DBT_ENV_SECRET_") for name in secret_names)


def test_missing_settings_become_empty():
    assert dbt_environment(SnowflakeSettings("acct", "svc", "PEM"))["DBT_SNOWFLAKE_ROLE"] == ""


def test_project_is_next_to_flows():
    assert PROJECT_DIR.name == "DBT"
    assert (PROJECT_DIR.parent / "Flows" / "pyproject.toml").exists()

# Flows

Prefect flows for the data stack. Dependencies are managed with Poetry.

## Setup

Run these from the `Flows/` directory:

```
python -m poetry install
python -m poetry run python -m flows.pipelines.example
python -m poetry run pytest
python -m poetry run ruff check .
```

## Layout

- `src/flows/pipelines/`: one module per pipeline, holding the flow and the tasks only it uses
- `src/flows/tasks/`: tasks used by two or more pipelines
- `src/flows/classes/`: reusable plain Python classes, such as a Snowflake connection or an S3 loader
- `tests/`: pytest tests

Add a dependency with `python -m poetry add <package>`, and commit `poetry.lock` with it.

## Snowflake credentials

`SnowflakeConnection` uses key-pair authentication and finds its settings in one of two places.

**Locally:** copy `.env.example` to `.env` and fill it in.

**Deployed:** set `SNOWFLAKE_PARAMETER_PATH`, for example to `/data-stack/dev/snowflake`, and create
these parameters under it:

- Required: `account`, `user`, `private_key` (the full PEM text)
- Optional: `private_key_passphrase`, `role`, `warehouse`, `database`, `schema`

Store `private_key` and `private_key_passphrase` as `SecureString`. The job needs an AWS region and
an IAM role that allows `ssm:GetParametersByPath` on that path, plus `kms:Decrypt` if the parameters
use a customer-managed key.

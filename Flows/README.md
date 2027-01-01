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
- `src/flows/tasks/`: tasks and task settings, such as retries, used by two or more pipelines
- `src/flows/classes/`: reusable plain Python classes, such as a Snowflake connection or an S3 loader
- `tests/`: pytest tests

Add a dependency with `python -m poetry add <package>`, and commit `poetry.lock` with it.

## Load the clothing reviews

Needs the deployed infrastructure, the Snowflake credentials below, and an AWS login (`aws login`).
Download the dataset linked in the main README, then run:

```
python -m poetry run python -m flows.pipelines.clothing_reviews "<path to the CSV>"
```

The flow checks the file, uploads it to S3, copies it into `RAW.CLOTHING_REVIEWS`, and fails unless every
row arrived exactly once. It then builds the dbt models that use the reviews and runs their tests, each as
its own Prefect task. If any model or test fails, so does the flow. Running it again with the same file adds nothing. A file with different contents
is added next to the old one, so `_SOURCE_FILE` and `_LOADED_AT` record where each row came from.

Outages and timeouts are retried up to three times. Errors that would only repeat, such as a malformed CSV
or rejected SQL, fail straight away.

To load another CSV, define a `CsvTable` as in `pipelines/clothing_reviews.py`.

You may see warnings about `credentials-login` from `snowflake.connector`. They are harmless.

## Label the reviews with Claude

Claude reads each review and returns its sentiment, main topic, sizing complaint and a one-sentence summary.
Needs the clothing reviews loaded as above, and `ANTHROPIC_API_KEY` in `.env`.

This costs money, so without `--submit` it only shows an estimate:

```
python -m poetry run python -m flows.pipelines.label_reviews --limit 50
python -m poetry run python -m flows.pipelines.label_reviews --limit 50 --submit
```

- **Limits:** it labels at most 50 reviews, and stops if the estimate is above $0.10. Raise these with
  `--limit` and `--max-cost`. The estimate is not a guarantee, so set a spending limit in the Claude Console
  as well.
- **Never pays twice:** reviews already labeled with the same text, model and instructions are skipped. If a
  run is interrupted, the next one collects the batch that was already paid for.
- **Changing the instructions or labels** makes every review count as new, because old and new labels cannot
  be compared.
- **Batches:** requests go through the Message Batches API at half price. Most finish within an hour, but it
  can take up to 24.

The labels are saved in `RAW.CLAUDE_REVIEW_LABELS`, and the flow then builds the dbt models that use them.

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

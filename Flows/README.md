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

- `src/flows/pipelines/`: one module per pipeline, holding the flow and its tasks
- `src/flows/classes/`: all code shared by pipelines, such as a Snowflake connection, an S3 loader or retry
  settings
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

## Run the flows from the Prefect UI

`prefect.yaml` deploys the three flows to a Prefect server on your own computer, which is free. Run each
numbered step from `Flows/`. The server and the worker keep running, so give each its own terminal. In every
terminal, first set the address (PowerShell):

```
$env:PREFECT_API_URL = "http://127.0.0.1:4200/api"
```

1. Start the server, which has the UI and remembers all runs: `python -m poetry run prefect server start`
2. The first time only, create the work pool:
   `python -m poetry run prefect work-pool create local --type process`
3. Deploy, now and whenever `prefect.yaml` changes: `python -m poetry run prefect --no-prompt deploy --all`
4. Start the worker, which runs the flows: `python -m poetry run prefect worker start --pool local`

Then open http://127.0.0.1:4200/deployments and choose **Run**, or use
`python -m poetry run prefect deployment run example/dev --watch`.

- **Changing flow code needs no new deployment.** Each run starts a new Python process that reads the code in
  this folder.
- **Nothing is scheduled,** and `label-reviews` only estimates its cost unless `submit` is turned on for a run.
- **Runs start only while the server and worker are running.** Stop either with Ctrl+C.

On AWS the same flows could run as ECS tasks. This is not built here. The differences:

| | Locally | On ECS |
|---|---|---|
| Work pool type | `process` | `ecs` |
| A run is | A Python process started by the worker | A Fargate task started by the worker |
| Code comes from | This folder | A Docker image |
| CPU and memory | Shared with everything on this computer | Set for each task |
| Settings come from | `.env` | Parameter Store and an IAM role |

**Why not Terraform?** Prefect has an [official Terraform provider](https://github.com/PrefectHQ/terraform-provider-prefect)
for Prefect 3, which can manage deployments and schedules too. This repo uses `prefect.yaml` because
`prefect deploy` reads each flow's parameters from its code, while in Terraform that schema is written by hand.
Terraform would be a good fit for the infrastructure of an ECS setup, such as the cluster, IAM roles and worker,
with the deployments staying in `prefect.yaml`.

## Ask questions in plain English

A text-to-SQL chatbot: you type a question, Claude writes the SQL, Snowflake runs it, and you get the answer
with the SQL it used. Needs the dbt models built, `ANTHROPIC_API_KEY`, and the `CHATBOT_SNOWFLAKE_*` settings
in `.env`.

```
python -m poetry run python -m flows.tools.chat --web
python -m poetry run python -m flows.tools.chat
python -m poetry run python -m flows.tools.chat "Which products run small?"
```

The first opens a web page, the second a conversation in the terminal, and the third answers one question. The
page is at http://localhost:8501, and only this computer can open it. Stop it with Ctrl+C.

- **Read-only:** its Snowflake login can read the finished tables in `ANALYTICS` and nothing else. The code
  also refuses anything but a single read-only statement.
- **Knows the tables from dbt:** it reads the table and column descriptions that dbt saves in Snowflake, so
  improving a description in `DBT/` improves the chatbot.
- **Limits:** 5 queries per question, 60 seconds per query, and $0.10 per conversation, which `--max-cost`
  changes. Every answer shows what it cost.
- **Model:** Claude Haiku 5.5 by default. `--model claude-opus-5-6` is more thorough, but costs about 50 times
  as much.
- **Data leaves Snowflake:** the rows a query returns are sent to the Claude API.

`flows.tools.evaluate_chatbot` scores it on 13 questions whose right answers come from SQL written by hand.
Three of them cannot be answered, to check that it says so. Running it costs money.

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

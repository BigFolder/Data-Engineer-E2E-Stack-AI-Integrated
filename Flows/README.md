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

## Which flow does what

| Flow in Prefect | File in `pipelines/` | What it does | Runs dbt |
|---|---|---|---|
| `clothing-reviews` | `clothing_reviews.py` | Loads the CSV into `RAW` through S3 | Yes, the models of the reviews |
| `dbt-build` | `dbt_build.py` | **Only runs dbt**, for example after changing a model | Yes, all models or the ones you choose |
| `label-reviews` | `label_reviews.py` | Has Claude label the reviews. Costs money | Yes, the models of the labels |
| `embed-reviews` | `embed_reviews.py` | Makes the reviews searchable by meaning | Yes, the models of the embeddings |
| `example` | `example.py` | Checks that Prefect works. Needs no accounts | No |

To set up everything from nothing, run `clothing-reviews`, then `label-reviews` and `embed-reviews`. After that,
`dbt-build` is enough when only a model changed.

## Load the clothing reviews

Needs the deployed infrastructure, the Snowflake credentials below, and an AWS login (`aws login`).
Download the dataset linked in the main README, then run:

```
python -m poetry run python -m flows.pipelines.clothing_reviews "<path to the CSV>" --year 2025
```

The flow checks the file, uploads it to S3, copies it into `RAW.CLOTHING_REVIEWS`, and fails unless every
row arrived exactly once. It then builds the dbt models that use the reviews and runs their tests, each as
its own Prefect task. If any model or test fails, so does the flow.

**If it runs twice,** the tables stay the same. A load deletes the rows that came from the same file and adds
them again in one transaction, so there are no duplicates, and nobody sees a half-loaded table.

**If the file is bad,** the flow stops before uploading it, and lists what is wrong:

- other columns than expected, or a row with too many or too few
- more empty values than normal, such as over 10% of the review texts
- a review number that appears twice
- over 10% fewer rows than the file in use for the same year. If that is right, add `--allow-fewer-rows`

A file whose review numbers are already in use for another year is refused during the load, which is then undone.

dbt then tests the values, such as ratings from 1 to 5, before it replaces the final tables.

**Each file covers one year,** and has all reviews of that year. Review numbers continue where the year before
ended, so they are never used twice. `--year` says which year it is, and is saved as `_FILE_YEAR`:

- a new year is added to the others
- another file for the same year, such as a corrected one, replaces only that year

The real dataset has no dates. Its year only says which delivery the rows came from, and loading it as 2025 is a
choice made for this demo.

**To go back to earlier data,** run the flow with the earlier file. Every file that was loaded is still in S3, so
its name there is enough. The same checks run on a temporary copy, and nothing is uploaded:

```
python -m poetry run python -m flows.pipelines.clothing_reviews --from-s3 <name>.csv --year 2025
```

`_SOURCE_FILE` in `RAW.CLOTHING_REVIEWS` has the names. The models use the newest file
of each year. The rows of older files stay in `RAW`, where `_SOURCE_FILE` and `_LOADED_AT` record where each row
came from. A pipeline with daily data would work the same way, with a date instead of a year.

**To see it step by step,** run the walkthrough. It cuts 2,000 reviews into a made-up 2025 and 2026, and uses a
temporary table, so the real data is not touched:

```
python -m poetry run python -m flows.tools.demo_yearly_files "<path to the CSV>"
```

| Step | Rows in the table | In use for 2025 | In use for 2026 |
|---|---|---|---|
| 1. Load 2025 | 1,000 | 1,000 | |
| 2. Load 2026 | 2,000 | 1,000 | 1,000 |
| 3. Load 2026 again | 2,000 | 1,000 | 1,000 |
| 4. Load a corrected 2025 with one review less | 2,999 | 999, corrected | 1,000 |
| 5. Load that file as 2026 by mistake | 2,999, refused | 999, corrected | 1,000 |
| 6. Load the first 2025 file again | 2,999 | 1,000 | 1,000 |

After loading a file with other contents, also run `embed-reviews` and `label-reviews`, which costs money for new
or changed texts. Until then, the tables of the labels and the search still describe the earlier file.

Outages and timeouts are retried up to three times. Errors that would only repeat, such as a malformed CSV
or rejected SQL, fail straight away.

To load another CSV, define a `CsvTable` as in `pipelines/clothing_reviews.py`.

You may see warnings about `credentials-login` from `snowflake.connector`. They are harmless.

## Rebuild the dbt models

Builds the models in `DBT/` and runs their tests, without loading data. In the Prefect UI, every model and test
is a task of its own:

```
python -m poetry run python -m flows.pipelines.dbt_build
python -m poetry run python -m flows.pipelines.dbt_build --select agg_clothing_reviews_by_age_group+
```

The first builds the whole project, which needs the tables of `label-reviews` and `embed-reviews` as well. The
second builds one model and everything that uses it. `flows.tools.run_dbt` runs any dbt command without Prefect.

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
- **Avoids paying twice:** reviews already labeled with the same text, model and instructions are skipped. If a
  run is interrupted, the next one collects the batch that was already paid for, even without `--submit`. One
  small gap is left: if the run dies after Claude accepts a batch but before its ID is saved, the next run with
  `--submit` pays for those reviews again. If a run stops while submitting, look for the batch in the Claude
  Console first.
- **Changing the instructions or labels** makes every review count as new, because old and new labels cannot
  be compared.
- **Batches:** requests go through the Message Batches API at half price. Most finish within an hour, but it
  can take up to 24.

The labels are saved in `RAW.CLAUDE_REVIEW_LABELS`, and the flow then builds the dbt models that use them.

## Make the reviews searchable by meaning

Turns every review into an embedding: 384 numbers that capture what it means, so that the chatbot can find
"scratchy" when someone asks about "itchy". Needs the clothing reviews loaded as above.

```
python -m poetry run python -m flows.pipelines.embed_reviews
```

- **Free:** the model, [BGE small](https://huggingface.co/BAAI/bge-small-en-v1.5), runs on your computer. The
  first run downloads it from Hugging Face. Snowflake can make embeddings too, but not on a trial account.
- **Only what is new:** reviews already embedded with the same text and model are skipped, and an interrupted
  run continues where it stopped. All 22,641 reviews took about 8 minutes.
- **Saved in Snowflake** as the `VECTOR` type in `RAW.REVIEW_EMBEDDINGS`. The flow then builds
  `fct_clothing_review_embeddings`, which the chatbot searches.

`python -m poetry run python -m flows.tools.evaluate_search` compares it with a keyword search, for free.

## Run the flows from the Prefect UI

One command, from `Flows/`, starts a free Prefect server on your own computer and opens its UI:

```
python -m poetry run python -m flows.tools.prefect_ui
```

It starts the server, which remembers all runs, deploys the five flows in `prefect.yaml`, and starts a worker to
run them. When the page opens, pick a flow and choose **Run**. Keep the terminal open, and press Ctrl+C there to
stop everything.

- **Run it again after changing `prefect.yaml`,** so that the UI gets the changes.
- **Changing flow code needs no new deployment.** Each run starts a new Python process that reads the code in
  this folder.
- **Nothing is scheduled,** and `label-reviews` pays for nothing new unless `submit` is turned on for a
  run. Without it, a run estimates the cost, or collects a batch that an earlier run already paid for.
- **Runs start only while it is running.** Past runs are still there the next time.

<details>
<summary>The same steps by hand</summary>

The server and the worker keep running, so give each its own terminal. In every terminal, first set the address
(PowerShell):

```
$env:PREFECT_API_URL = "http://127.0.0.1:4200/api"
```

1. Start the server: `python -m poetry run prefect server start`
2. The first time only, create the work pool:
   `python -m poetry run prefect work-pool create local --type process`
3. Deploy: `python -m poetry run prefect --no-prompt deploy --all`
4. Start the worker: `python -m poetry run prefect worker start --pool local`

To start a run from the terminal: `python -m poetry run prefect deployment run example/dev --watch`.

</details>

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

You type a question, and get the answer with everything that was run to find it. Claude chooses between two
tools:

- **Text-to-SQL,** for what can be counted: Claude writes the SQL, and Snowflake runs it.
- **Review search (RAG),** for what customers say about something: Snowflake returns the 10 reviews closest in
  meaning, and Claude answers from them and names the ones it used.

Needs the dbt models built, `ANTHROPIC_API_KEY`, and the `CHATBOT_SNOWFLAKE_*` settings in `.env`. The search
also needs the embeddings from the `embed-reviews` flow above.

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
- **Limits:** 5 queries and searches per question, 60 seconds per query, and $0.10 per conversation, which `--max-cost`
  changes. Every answer shows what it cost.
- **Model:** Claude Haiku 5.5 by default. `--model claude-opus-5-6` is more thorough, but costs about 50 times
  as much.
- **Data leaves Snowflake:** the rows a query returns are sent to the Claude API.

`flows.tools.evaluate_chatbot` scores it on 16 questions. Ten have their right answer in SQL written by hand,
three need the review search, and three cannot be answered, to check that it says so. For the search questions
it checks that the answer is on the subject, names a review that was found, and quotes only what reviews say. Running it costs money.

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

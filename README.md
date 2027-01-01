# Data-Engineer-Stack-AI-Integration

Demo repo of an end-to-end data stack with AI integration: AWS, Snowflake, Prefect, dbt, and AI (LLM
enrichment, RAG and a text-to-SQL chatbot).

This is a showcase. Everything under "Try it" runs without an AWS or Snowflake account.

## How it fits together

```mermaid
flowchart LR
    csv[Clothing reviews CSV] --> s3[S3 bucket, raw/]
    s3 -->|stage S3_RAW| raw[(Snowflake RAW)]
    raw -->|dbt models| analytics[(Snowflake ANALYTICS)]
    analytics -->|review text| claude[Claude API]
    claude -->|labels| raw
    analytics -.-> ai[AI: RAG, text-to-SQL]
    prefect[Prefect flows] -->|COPY INTO| raw
    prefect -->|runs dbt| analytics
    prefect -->|sends batches| claude
```

Dotted lines are planned.

| Folder | What it shows | Status |
|---|---|---|
| [AWS/](AWS/) | Terraform for the S3 bucket and the role Snowflake reads it with | Deployed |
| [Snowflake/](Snowflake/) | Terraform for the warehouse, database, role, key-pair user and S3 stage | Deployed |
| [Flows/](Flows/) | Prefect flow that loads a CSV into Snowflake through S3, then builds and tests the dbt models | Working against the deployed infrastructure |
| [DBT/](DBT/) | dbt models that clean the reviews and summarise them by department and product | Built and tested in dev |
| AI: review labels | Claude reads each review and returns its sentiment, main topic, sizing complaint and a summary | Tried on 50 reviews in dev |
| AI: review labels in Snowflake Cortex | The same labels, made inside Snowflake by a dbt model | Written, not run: needs a paid Snowflake account |
| AI: RAG and text-to-SQL | | Planned |

## Review labels from Claude

A Prefect flow sends reviews to Claude Haiku 5.5 in batches and saves the labels in `RAW`, and dbt joins them to
the reviews. It only spends money when told to, stops above a cost limit, and never pays for the same review
twice. See [Flows/README.md](Flows/README.md#label-the-reviews-with-claude).

The first sample of 50 reviews took two minutes and cost $0.003. At that rate, all 22,641 reviews with text
would cost about $1.36. Claude did not see the star ratings, so they serve as a rough check:

| Stars | Reviews | Positive | Mixed | Negative |
|---|---|---|---|---|
| 5 | 26 | 25 | 1 | 0 |
| 4 | 12 | 8 | 4 | 0 |
| 3 | 7 | 1 | 4 | 2 |
| 2 | 5 | 0 | 1 | 4 |

The sample had no 1-star reviews. Two examples:

| Review | Sentiment | Topic | Sizing | Summary by Claude |
|---|---|---|---|---|
| "Worth every single penny. size up - they are very tight!" | positive | fit | runs small | Reviewer finds the item worth the price but says it runs tight and advises sizing up. |
| "I loved fabric, print and back detail. design, however, was a little too boxy to be flattering on me. even at great price i sent it back." | mixed | style | none | Reviewer loved the fabric, print and back detail but found the boxy design unflattering and returned it. |

Reading all 50 showed two weak spots. Some reviewers who chose another size than usual were not marked as a
sizing complaint, and "fit" is picked as the topic too readily, once for a zipper that was hard to reach.

## Claude Code agents

Two agents in `.claude/agents/` help with the work in this repo:

- **dbt-engineer** designs, writes, tests and validates dbt models. Its Snowflake login can read `RAW` and
  build in the dev `ANALYTICS` schema, and nothing else. The `choose-materialization` skill guides it in
  choosing between views, tables and incremental models.
- **poetry-deps** upgrades Python libraries, and checks our code for breaking changes first.

## Data

[Women's E-Commerce Clothing Reviews](https://www.kaggle.com/datasets/nicapotato/womens-ecommerce-clothing-reviews)
from Kaggle: 23,486 anonymised reviews with ratings and product categories, CC0 (public domain). The file
is not in this repo. It has no review dates, so the demo does not show trends over time.

## Try it

**Infrastructure** (needs Terraform 1.17 or later). This simulates an apply with fake cloud responses and
creates nothing:

```
cd Snowflake
terraform init
terraform test
```

Do the same in `AWS/`. Add `-verbose` to `terraform test` to see every resource.

**Flows** (needs Python 3.12 or 3.13, and Poetry):

```
cd Flows
python -m poetry install
python -m poetry run pytest
python -m poetry run python -m flows.pipelines.example
```

GitHub Actions runs these tests on every pull request, and checks the style and validity of the dbt project.
It needs no secrets. The dbt data tests need Snowflake, so they run with the flow instead.

## Deployment

Snowflake and AWS are deployed. Flows can connect to Snowflake, and Snowflake can read files from S3.
Details are in
[Snowflake/README.md](Snowflake/README.md) and [AWS/README.md](AWS/README.md).

- [x] Create the key pairs with `Snowflake/create_keys.sh`
- [x] Run `Snowflake/bootstrap.local.sql` in Snowsight
- [x] Fill in `Snowflake/terraform.tfvars` and apply
- [x] Fill in `Flows/.env` and test the connection
- [x] Fill in `AWS/terraform.tfvars` and apply
- [x] Connect S3 to Snowflake: apply `Snowflake/`, then `AWS/` again

| Detail | Value |
|---|---|
| Snowflake cloud and region | AWS, `ca-central-1` |
| AWS region | `ca-central-1` |
| Snowflake edition | `<TODO>` |
| Snowflake first deployed | 2026-12-31 |
| AWS first deployed | 2026-12-31 |

Keep account names, account IDs, role ARNs, keys and passphrases out of this file. They belong in
`terraform.tfvars` and `.env`, which Git ignores.

### Screenshots

`<TODO: Snowflake database and schemas in Snowsight>`

`<TODO: files in the S3 bucket, and the same files listed from the S3_RAW stage>`

`<TODO: a completed Prefect flow run>`

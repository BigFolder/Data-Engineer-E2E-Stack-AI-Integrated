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
    user[Question in plain English] --> chatbot[Text-to-SQL chatbot]
    chatbot <-->|writes the SQL| claude
    chatbot <-->|read-only SQL| analytics
    analytics -.-> rag[AI: RAG]
    prefect[Prefect flows] -->|COPY INTO| raw
    prefect -->|runs dbt| analytics
    prefect -->|sends batches| claude
```

Dotted lines are planned.

| Folder | What it shows | Status |
|---|---|---|
| [AWS/](AWS/) | Terraform for the S3 bucket and the role Snowflake reads it with | Deployed |
| [Snowflake/](Snowflake/) | Terraform for the warehouse, database, role, key-pair user and S3 stage | Deployed |
| [Flows/](Flows/) | Prefect flow that loads a CSV into Snowflake through S3, then builds and tests the dbt models | Working against the deployed infrastructure, and deployed to a local Prefect server |
| [DBT/](DBT/) | dbt models that clean the reviews and summarise them by department and product | Built and tested in dev |
| AI: review labels | Claude reads each review and returns its sentiment, main topic, sizing complaint and a summary | All 22,641 reviews with text processed in dev |
| AI: review labels in Snowflake Cortex | The same labels, made inside Snowflake by a dbt model | Written, not run: needs a paid Snowflake account |
| AI: text-to-SQL chatbot | Answers questions in plain English with SQL that Claude writes, through a read-only login | Working in dev: 13 of 13 test questions right |
| AI: RAG | | Planned |

## Review labels from Claude

A Prefect flow sends reviews to Claude Haiku 5.5 in batches and saves the labels in `RAW`, and dbt joins them to
the reviews. It only spends money when told to, stops above a cost limit, and never pays for the same review
twice. See [Flows/README.md](Flows/README.md#label-the-reviews-with-claude).

All 22,641 reviews with text went through it for **$1.60**, tests included. The full run took 16 minutes. Four
reviews got no labels because Claude's answer ran too long. Claude did not see the star ratings, so they serve
as a rough check:

| Stars | Reviews | Positive | Mixed | Negative |
|---|---|---|---|---|
| 5 | 12,537 | 95% | 5% | 0.3% |
| 4 | 4,907 | 53% | 42% | 5% |
| 3 | 2,823 | 3% | 54% | 43% |
| 2 | 1,549 | 0.2% | 24% | 76% |
| 1 | 821 | 1% | 10% | 88% |

### What the labels show

- **Fit drives bad reviews.** It is the main topic of 53% of 1 and 2-star reviews, and quality of 29%. Happy
  reviews are mostly about style (46%).
- **Some products need a size note.** 40% of the reviews of jeans 1038 say they run large, and 30% of those of
  jeans 1030 say they run small. Both average more than 4 stars, so the ratings do not show it.
- **Some 1-star reviews are probably mistakes.** Nine of them read as positive, such as "Love this top! it's
  pretty, unique and well made". All nine reviewers also recommend the product.

A plain keyword search for phrases such as "runs large" and "size up" points to the same products.

Two examples:

| Review | Sentiment | Topic | Sizing | Summary by Claude |
|---|---|---|---|---|
| "I loved fabric, print and back detail. design, however, was a little too boxy to be flattering on me. even at great price i sent it back." | mixed | style | none | Loved fabric, print and back detail, but boxy design wasn't flattering; returned. |
| "These would have been the perfect black pants! great cut [...] they were just too hard to put on. sending them back, since i don't have an assistant to zip them up whenever i need." | negative | other | none | Great black pants, but the back zipper was too hard to put on alone, so returned. |

### Measuring a change to the instructions

After the first 50 reviews, the instructions were rewritten to fix summaries that were too long and sizing
complaints that were missed. Both versions then labeled the same reviews. This is how they scored on 50
reviews that were not used to improve the instructions, with the right answers committed beforehand:

| Right answers out of 50 | First version | Second version |
|---|---|---|
| Main topic | 46 | 49 |
| Sizing complaint | 46 | 47 |
| Summary of at most 20 words | 40 | 50 |

The shorter summaries are a clear gain. The other two differences are too small to be sure of. On the first 50
reviews, topic fell from 49 to 44 and sizing from 47 to 44, but those answers were written after reading the
first version's labels, so they favor it. Direction of sizing is the main remaining weakness: Claude
sometimes misses that a reviewer changed size, or turns it around.

The right answers were written by Claude Opus 5.6, which helped build this repo, and not by a person. They are
in [DBT/seeds/](DBT/seeds/), and `agg_review_label_accuracy` scores every version against them.

## Asking questions in plain English

A chatbot turns a question into SQL, runs it in Snowflake, and shows the answer together with the SQL and the
cost. It runs as a web page on your own computer, or in the terminal.

<img src="docs/images/chatbot.png" width="600" alt="The chatbot answers what unhappy customers complain about, with a table of topics, and shows the SQL and the rows behind it">

- **It cannot change data.** It has its own Snowflake login that can only read the finished tables. Attempts to
  create a table, delete or update rows, or read `RAW` with that login were all refused by Snowflake itself.
- **It learns the tables from dbt.** The descriptions in the dbt project are saved in Snowflake, and the
  chatbot reads them there.
- **It admits what it does not know.** The data has no review dates, so "Which month had the most reviews?"
  gets that explanation instead of a made-up month.

It is tested on 13 questions, scored against SQL written by hand. Claude Haiku 5.5, the cheapest model, got
**13 of 13 right at about $0.001 per question**. The questions are fairly direct, so this does not show how it
does on vague or complicated ones.

## Claude Code agents

Three agents in `.claude/agents/` help with the work in this repo:

- **dbt-engineer** designs, writes, tests and validates dbt models. Its Snowflake login can read `RAW` and
  build in the dev `ANALYTICS` schema, and nothing else. The `choose-materialization` skill guides it in
  choosing between views, tables and incremental models.
- **prefect-deploy** deploys the flows, on a free local Prefect server by default. It asks before it uses
  anything that costs money or turns on a schedule.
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
| Snowflake edition | Enterprise (trial) |
| Snowflake first deployed | 2026-12-31 |
| AWS first deployed | 2026-12-31 |

Keep account names, account IDs, role ARNs, keys and passphrases out of this file. They belong in
`terraform.tfvars` and `.env`, which Git ignores.

### Screenshots

**The flow in Prefect.** It loads the reviews through S3, checks the row count, and then runs every dbt model
and test as its own task.

![A completed run of the clothing-reviews flow in Prefect](docs/images/prefect-run.png)

**The source file in S3.** Its name is a fingerprint of its contents. The run above used the same file, so it
did not upload it again, and the time is still that of the first upload.

![The CSV file in the S3 bucket](docs/images/s3-file.png)

**The tables in Snowflake.** The descriptions come from the dbt project, and the chatbot reads them to learn
what each table is for.

![The RAW and ANALYTICS tables in Snowflake, with the columns of the review labels table](docs/images/snowflake-tables.png)

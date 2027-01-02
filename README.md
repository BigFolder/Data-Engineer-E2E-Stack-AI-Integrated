# End-to-End Data Stack with an AI Chatbot

[![Checks](https://github.com/BigFolder/ai-data-stack/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/BigFolder/ai-data-stack/actions/workflows/checks.yml)

Demo repo of an end-to-end data stack with AI integration: AWS, Snowflake, Prefect, dbt, and AI (LLM
enrichment, RAG and a text-to-SQL chatbot).

This is a demo all sat in one repo. [What production would need](#what-production-would-need) lists
what is missing. Everything under "Try it" runs without an AWS or Snowflake account.

Claude Code helps build this repo through pull requests that a person reviews and merges: see
[how a request becomes a merge](#claude-code-agents).

## How it fits together

```mermaid
flowchart LR
    csv[Clothing reviews CSV] --> s3[S3 bucket, raw/]
    s3 -->|stage S3_RAW| raw[(Snowflake RAW)]
    raw -->|dbt models| analytics[(Snowflake ANALYTICS)]
    analytics -->|review text| claude[Claude API]
    claude -->|labels| raw
    analytics -->|review text| embedder[Embedding model on this computer]
    embedder -->|embeddings| raw
    user[Question in plain English] --> chatbot[Chatbot]
    chatbot <-->|writes SQL or a search, then the answer| claude
    chatbot <-->|read-only SQL and search by meaning| analytics
    prefect[Prefect flows] -->|COPY INTO| raw
    prefect -->|runs dbt| analytics
    prefect -->|sends batches| claude
```

| | Part | What it shows | Status |
|---|---|---|---|
| ✅ | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/icons/aws-dark.svg"><img src="docs/icons/aws.svg" height="18" alt="AWS"></picture> [AWS/](AWS/) | Terraform for the S3 bucket and the role Snowflake reads it with | Deployed |
| ✅ | <img src="docs/icons/snowflake.svg" height="18" alt="Snowflake"> [Snowflake/](Snowflake/) | Terraform for the warehouse, database, role, key-pair user and S3 stage | Deployed |
| ✅ | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/icons/prefect-dark.svg"><img src="docs/icons/prefect.svg" height="18" alt="Prefect"></picture> [Flows/](Flows/) | Prefect flows that load a CSV into Snowflake through S3, build and test the dbt models, and run the AI steps | Working against the deployed infrastructure, and deployed to a local Prefect server |
| ✅ | <img src="docs/icons/dbt.svg" height="18" alt="dbt"> [DBT/](DBT/) | dbt models that clean the reviews and summarise them by department, product and age group | Built and tested |
| ✅ | <img src="docs/icons/claude.svg" height="18" alt="Claude"> AI: review labels | Claude reads each review and returns its sentiment, main topic, sizing complaint and a summary | All 22,641 reviews with text processed |
| ⏸️ | <img src="docs/icons/snowflake.svg" height="18" alt="Snowflake"> AI: review labels in Snowflake Cortex | The same labels, made inside Snowflake by a dbt model | Written, not run: needs a paid Snowflake account |
| ✅ | <img src="docs/icons/claude.svg" height="18" alt="Claude"> AI: text-to-SQL chatbot | Answers questions in plain English with SQL that Claude writes, through a read-only login | Working: 16 of 16 test questions right, 3 of them with RAG |
| ✅ | <img src="docs/icons/claude.svg" height="18" alt="Claude"> AI: RAG | The chatbot finds reviews by meaning and answers from them, naming the ones it used | Working on all 22,641 reviews with text |

✅ built and working, ⏸️ written but never run

## Review labels from Claude

A Prefect flow sends reviews to Claude Haiku 5.5 in batches and saves the labels in `RAW`, and dbt joins them to
the reviews. It only spends money when told to, stops above a cost limit, and skips reviews that are already
labeled. See [Flows/README.md](Flows/README.md#label-the-reviews-with-claude).

All 22,641 reviews with text went through it for **$1.60**, tests included. The full run took 16 minutes. Four
reviews got no labels because Claude's answer ran too long. A dbt test fails if more than 1% of the labeled
reviews have no usable labels. Claude did not see the star ratings, so they serve as a rough check:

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

A chatbot answers questions with SQL that it writes, or by searching the reviews, and shows what it ran and
what it cost. It runs as a web page on your own computer, or in the terminal.

<img src="docs/images/chatbot.png" width="600" alt="The chatbot answers what unhappy customers complain about, with a table of topics, and shows the SQL and the rows behind it">

- **It cannot change data.** It has its own Snowflake login that can only read the finished tables. Attempts to
  create a table, delete or update rows, or read `RAW` with that login were all refused by Snowflake itself.
- **It learns the tables from dbt.** The descriptions in the dbt project are saved in Snowflake, and the
  chatbot reads them there.
- **It admits what it does not know.** The data has no review dates, so "Which month had the most reviews?"
  gets that explanation instead of a made-up month.

It is tested on 16 questions: ten scored against SQL written by hand, three that need the review search, and
three that the data cannot answer. Claude Haiku 5.5, the cheapest model, got **16 of 16 right at about $0.001
per question**. The questions are fairly direct, so this does not show how it does on vague or complicated ones.

### Searching the reviews by meaning (RAG)

No column says what customers think of zippers or itchy wool, so for such questions the chatbot looks up the
10 reviews closest in meaning and answers from those.

1. A small, free model turns each review into 384 numbers that capture its meaning. It runs on your own
   computer, because Snowflake's AI functions are blocked on trial accounts.
2. Snowflake stores the numbers in its `VECTOR` type, and compares them with those of the question.
3. Claude reads the closest reviews, and quotes the ones it uses with their numbers, so you can check them.

<img src="docs/images/review-search.png" width="480" alt="The chatbot answers what customers say about itchy sweaters with quotes and review numbers, and shows the search and the reviews it found">

To see whether this beats a keyword search, both ran the same eight searches, worded differently from how
customers say it. These are the results on the subject, out of 10 each:

| Search | By meaning | By keywords |
|---|---|---|
| the fabric irritates my skin | 6 | 2 |
| you can see my underwear through it | 3 | **10** |
| got smaller after doing the laundry | 9 | 0 |
| I paid someone to adjust the length | 3 | 2 |
| makes me look like I am expecting a baby | 10 | 3 |
| damaged after wearing it once | 5 | 2 |
| people say nice things when I wear it | 6 | 0 |
| costs far too much for what you get | 9 | 0 |
| **Total of 80** | **51** | **19** |

Keywords win when the search happens to contain the right word, here "through". The scoring is rough: it looks
for words such as "shrunk" in the results, so it misses reviews that say it in another way.

**It finds examples, not totals.** Ten reviews cannot show how common something is. The chatbot is told so, and
usually says it, but in testing it once still called something "the most common complaint" based on a search.

## Claude Code agents

Every change Claude Code makes here takes the same path, set out in [CLAUDE.md](CLAUDE.md):

```mermaid
flowchart TD
    subgraph work [1. Make the change]
        direction LR
        ask[Person asks] --> branch[Claude creates a branch]
        branch -->|an agent fits| agent[Agent does the work]
        branch -->|none fits| self[Claude does the work]
        agent --> review[Claude reviews and runs checks]
        self --> review
    end
    subgraph merge [2. Check and merge]
        direction LR
        pr[Claude opens pull request with proof] --> ci[GitHub runs checks]
        ci --> person[Person reviews and merges]
    end
    work --> merge
```

- **The person** asks for the change, decides on anything that costs money or deletes data, applies Terraform
  changes, and reviews and merges the pull request.
- **Claude** does the rest: the branch, the work, its own review, the checks, and a pull request that shows what
  was run and what was not.

**A real example:** in [pull request #12](https://github.com/BigFolder/ai-data-stack/pull/12), the `prefect-deploy`
agent checked the five Prefect deployments. Nothing blocked deploying them, but some descriptions were wrong about
costs and logins. The agent reworded most of the deployment descriptions and Claude edited the rest, GitHub's checks
passed, and a person merged it.

### The three agents

They are in `.claude/agents/`, and `CLAUDE.md` says when to use each one:

- **dbt-engineer** designs, writes, tests and validates dbt models. Its Snowflake login can read `RAW` and
  build in `ANALYTICS`, and nothing else. The `choose-materialization` skill guides it in
  choosing between views, tables and incremental models.
- **prefect-deploy** deploys the flows, on a free local Prefect server by default. It asks before it uses
  anything that costs money or turns on a schedule.
- **poetry-deps** upgrades Python libraries, and checks our code for breaking changes first.

The agents never commit, and they stop if `main` is open.

### What keeps Claude from merging

Claude Code opens its own pull requests through [GitHub's MCP server](https://github.com/github/github-mcp-server).
Three layers keep it from merging them:

1. **The token cannot merge.** It is a fine-grained token for this repo only, with write access to pull requests
   and read-only access to contents. GitHub needs write access to contents for a merge, so it refuses.
2. **The merge tool is not loaded.** [.mcp.json](.mcp.json) asks the server for four tools: create, update, read
   and list pull requests.
3. **Claude Code blocks other ways.** [.claude/settings.json](.claude/settings.json) denies merge commands, and
   commands that read the saved Git login.

**What this does not cover:** `git push` uses the person's own GitHub login, which can merge. The third layer makes
it hard to misuse that login, not impossible. A team would give Claude its own GitHub account, keep personal logins
off the machine it runs on, and require an approval from a person.

To use it in your own copy, [create a token](https://github.com/settings/personal-access-tokens/new) for your repo
with **Pull requests: Read and write** and **Contents: Read-only**. Save it in an environment variable called
`GITHUB_PAT`, never in a file in the repo, and change the repo name in `CLAUDE.md`.

## When something goes wrong

Three questions to ask of any pipeline, and the answers here:

| Question | Answer |
|---|---|
| **What if it runs twice?** | The tables stay the same. A load replaces the rows of its own file in one transaction, the final tables are rebuilt with one row per review, and reviews that already have labels are not paid for again. |
| **What if the data is bad?** | The flow refuses a file with other columns, too many empty values, repeated review numbers or far fewer rows than before, and uploads nothing. dbt then tests the values before it replaces the reviews table and its summaries. |
| **How do you go back or reload?** | Run the flow with the file you want. Nothing depends on today's date. The reviews have no dates, so a file takes the place of a daily partition. |

What it does not do yet:

- **No check that data is recent,** because the one file never changes and there is no schedule. See
  [what would change with live data](#if-the-data-kept-changing).
- **Some tests run after their table is replaced,** such as the one that compares the summaries with the reviews.
  The flow fails, but the new table is already visible.
- **The one-run-at-a-time limit only covers runs started in Prefect.** Two started in a terminal at the same time
  are not stopped.
- **Labels and search do not update with a new file** until their own flows run.

Details are in [Flows/README.md](Flows/README.md#load-the-clothing-reviews) and
[DBT/README.md](DBT/README.md#cleaning-decisions).

### If the data kept changing

**None of this is built.** The source is one fixed file, so a check for recent data would either always warn or
mean nothing. With a shop that sends new and edited reviews every day, this is the plan:

| Part | Now | With daily data |
|---|---|---|
| **Loading** | By hand, the whole dataset in one file | On a schedule, one file per day. The date is a setting of the run and never "today", so any day can be run again |
| **Running a day again** | Replaces the rows of that file | Replaces the rows of that day and leaves the others alone. The last 30 days are 30 such runs |
| **Edited and late reviews** | The newest file replaces everything | Each review needs the time it was last changed. dbt keeps the newest version, and each run also looks back a few days for late ones |
| **Deleted reviews** | Gone when a newer file does not have them | The source has to mark them as deleted, because a daily file only has what changed |
| **Recent data** | Not checked | dbt's source freshness on `_LOADED_AT` warns after a day without a load, and fails after two. A second check on the review dates catches a feed that arrives on time with old data |
| **Size checks** | Compared with the file in use | Compared with a normal day, such as the average of the last four of the same weekday |
| **dbt tables** | Rebuilt completely, which takes seconds | The large ones become incremental, once a full rebuild is too slow or costly |
| **Labels and search** | Updated by running their flows | Run after each load. They already skip texts they have done, so only new and edited reviews cost money |

The times are starting points, to be agreed with the people who use the data.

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

### What production would need

Names such as `FLOWS_DEV` come from the Terraform setting `environment`, which is `dev` here. It is the only
environment there is. Before this could run in production, it would need at least:

- **More data, arriving regularly.** The demo loads one CSV by hand. Real use means several sources, scheduled
  loads, incremental models, and alerts when data is late or wrong.
- **A production environment** with its own state, logins and keys. The Terraform code allows for one, but it has
  never been tried.
- **Flows that run on their own.** Prefect now runs on one computer, and only while it is switched on.
- **Shared Terraform state,** with locking, and changes planned and applied from pull requests, for example with
  Atlantis. Now the state is a file on one computer, and changes are applied by hand. `AWS/` and `Snowflake/`
  already have separate states, so each could move to a repository of its own.
- **Releases that run by themselves,** with the dbt tests run against Snowflake before a change goes live. Now
  GitHub only checks that the project is valid.
- **A hosted chatbot** with sign-in and a spending limit for each user. Now it only opens on your own computer.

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

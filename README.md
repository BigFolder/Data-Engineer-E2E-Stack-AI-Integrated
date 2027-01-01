# Data-Engineer-Stack-AI-Integration

Demo repo of an end-to-end data stack with AI integration: AWS, Snowflake, Prefect, dbt, and AI (LLM
enrichment, RAG and a text-to-SQL chatbot).

This is a showcase. Everything under "Try it" runs without an AWS or Snowflake account.

## How it fits together

```mermaid
flowchart LR
    csv[CSV files] --> s3[S3 bucket, raw/]
    s3 -->|stage S3_RAW| raw[(Snowflake RAW)]
    raw -->|dbt models| analytics[(Snowflake ANALYTICS)]
    analytics -.-> ai[AI: enrichment, RAG, text-to-SQL]
    prefect[Prefect flows] -.->|COPY INTO| raw
    prefect -.->|runs dbt| analytics
```

Dotted lines are planned.

| Folder | What it shows | Status |
|---|---|---|
| [AWS/](AWS/) | Terraform for the S3 bucket and the role Snowflake reads it with | Written, tested with mocks |
| [Snowflake/](Snowflake/) | Terraform for the warehouse, database, role, key-pair user and S3 stage | Deployed, except the S3 stage |
| [Flows/](Flows/) | Prefect project with a Snowflake connection class | Connection class, tested against Snowflake, and example flow |
| dbt models | | Planned |
| AI features | | Planned |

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

GitHub Actions runs these Terraform and Python tests on every pull request, without any secrets.

## Deployment

Snowflake is deployed and the flows can connect to it. AWS is next. Details are in
[Snowflake/README.md](Snowflake/README.md) and [AWS/README.md](AWS/README.md).

- [x] Create the key pairs with `Snowflake/create_keys.sh`
- [x] Run `Snowflake/bootstrap.local.sql` in Snowsight
- [x] Fill in `Snowflake/terraform.tfvars` and apply
- [x] Fill in `Flows/.env` and test the connection
- [ ] Fill in `AWS/terraform.tfvars` and apply
- [ ] Connect S3 to Snowflake: apply `Snowflake/`, then `AWS/` again

| Detail | Value |
|---|---|
| Snowflake cloud and region | AWS, `ca-central-1` |
| AWS region | `ca-central-1` |
| Snowflake edition | `<TODO>` |
| Snowflake first deployed | 2026-12-31 |
| AWS first deployed | `<TODO>` |

Keep account names, account IDs, role ARNs, keys and passphrases out of this file. They belong in
`terraform.tfvars` and `.env`, which Git ignores.

### Screenshots

`<TODO: Snowflake database and schemas in Snowsight>`

`<TODO: files in the S3 bucket, and the same files listed from the S3_RAW stage>`

`<TODO: a completed Prefect flow run>`

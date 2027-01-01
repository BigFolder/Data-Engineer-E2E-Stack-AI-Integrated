# Snowflake

Terraform for the Snowflake objects the flows use. With the default `DEV` environment it creates:

- Warehouse `FLOWS_DEV_WH`: extra small, suspends after 60 seconds idle
- Database `DATA_STACK_DEV`, with schemas `RAW` and `ANALYTICS`
- Optionally, stage `RAW.S3_RAW`, which reads files from the bucket in `AWS/`
- Service users `FLOWS_DEV`, `DBT_DEV` and `CHATBOT_DEV`, each with its own role and key pair

## Demo, no account needed

```
terraform init
terraform test
```

This simulates an apply with fake Snowflake responses and creates nothing. Add `-verbose` to see every
resource. The rest of this file is only for deploying to a real account.

## Deploying for real

You need Terraform 1.17 or later and a Snowflake account where you can use `ACCOUNTADMIN`.

### Who can do what

| Login | `RAW` | `ANALYTICS` |
|---|---|---|
| `FLOWS_DEV` | Create and load tables | No access |
| `DBT_DEV` | Read only | Build models |
| `CHATBOT_DEV` | No access | Read finished tables only, for at most 60 seconds per query |

A production environment is a second deployment with `environment = "PROD"` and its own state, users and
keys. Keep the production keys off development machines: that is what stops a developer, or an AI agent,
from changing production.

### First-time setup

**1. Create the key pairs**, one each for Terraform, the flows, dbt and the chatbot. Run this from the repo folder, in a
Git Bash terminal. It asks you to choose a passphrase for each key.

```bash
bash Snowflake/create_keys.sh
```

**2. Create the Terraform user.** The script writes `bootstrap.local.sql`, a copy of `bootstrap.sql` with
your public key filled in. Run all of it in Snowsight.

**3. Fill in the variables.** Copy `terraform.tfvars.example` to `terraform.tfvars` and add the two
values the SQL printed.

**4. Apply.** In PowerShell, from this folder:

```powershell
$env:SNOWFLAKE_PRIVATE_KEY_PASSPHRASE = "<passphrase of terraform.p8>"
terraform init
terraform plan
terraform apply
```

**5. Connect the flows.** Run `terraform output -raw flows_env` and copy the lines into `Flows/.env`. Set
`SNOWFLAKE_PRIVATE_KEY_PATH` to `~/.snowflake/keys/flows.p8`, and `SNOWFLAKE_PRIVATE_KEY_PASSPHRASE` to
that key's passphrase.

**6. Connect dbt.** Do the same with `terraform output -raw dbt_env`, `DBT_SNOWFLAKE_PRIVATE_KEY_PATH` and
`DBT_SNOWFLAKE_PRIVATE_KEY_PASSPHRASE`, using `~/.snowflake/keys/dbt.p8`.

**7. Connect the chatbot (optional).** Do the same with `terraform output -raw chatbot_env`,
`CHATBOT_SNOWFLAKE_PRIVATE_KEY_PATH` and `CHATBOT_SNOWFLAKE_PRIVATE_KEY_PASSPHRASE`, using
`~/.snowflake/keys/chatbot.p8`.

**8. Connect S3 (optional).** Once the connection works, follow `AWS/README.md`.

## Good to know

- State is kept locally in `terraform.tfstate`, which Git ignores. Do not delete it: Terraform uses it to
  know what it created. Move it to a remote backend such as S3 before anyone else runs this.
- Commit `.terraform.lock.hcl`, which pins the provider version.
- `terraform destroy` drops the database and everything in it.

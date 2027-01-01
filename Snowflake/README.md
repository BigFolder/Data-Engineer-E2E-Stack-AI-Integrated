# Snowflake

Terraform for the Snowflake objects the flows use. With the default `DEV` environment it creates:

- Warehouse `FLOWS_DEV_WH`: extra small, suspends after 60 seconds idle
- Database `DATA_STACK_DEV`, with schemas `RAW` and `ANALYTICS`
- Optionally, stage `RAW.S3_RAW`, which reads files from the bucket in `AWS/`
- Role `FLOWS_DEV_ROLE` and service user `FLOWS_DEV`, which logs in with a key pair

## Demo, no account needed

```
terraform init
terraform test
```

This simulates an apply with fake Snowflake responses and creates nothing. Add `-verbose` to see every
resource. The rest of this file is only for deploying to a real account.

## Deploying for real

You need Terraform 1.17 or later and a Snowflake account where you can use `ACCOUNTADMIN`.

### First-time setup

**1. Create two key pairs**, one for Terraform and one for the flows. Run this from the repo folder, in a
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

**6. Connect S3 (optional).** Once the connection works, follow `AWS/README.md`.

## Good to know

- State is kept locally in `terraform.tfstate`, which Git ignores. Do not delete it: Terraform uses it to
  know what it created. Move it to a remote backend such as S3 before anyone else runs this.
- Commit `.terraform.lock.hcl`, which pins the provider version.
- `terraform destroy` drops the database and everything in it.

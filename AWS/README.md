# AWS

Terraform for the AWS side of the stack. It has its own state and credentials, separate from `Snowflake/`.
With the default `dev` environment it creates:

- Bucket `data-stack-dev-<account id>`, with public access blocked
- IAM role `data-stack-dev-snowflake`, which lets Snowflake read files under `raw/` and nothing else

## Demo, no account needed

```
terraform init
terraform test
```

This simulates an apply with fake AWS responses and creates nothing. Add `-verbose` to see every
resource. The rest of this file is only for deploying to a real account.

## Deploying for real

You need Terraform 1.17 or later, and AWS credentials that can manage S3 and IAM, from a profile
(`AWS_PROFILE`) or environment variables.

### Connecting S3 to Snowflake

Each side needs a value from the other, so the first setup takes three applies. Get the basic
`Snowflake/` setup working first.

1. **Here:** copy `terraform.tfvars.example` to `terraform.tfvars`, set `region`, and run
   `terraform init` and `terraform apply`. This creates the bucket.
2. **In `Snowflake/`:** paste the output of `terraform output -raw snowflake_tfvars` into
   `terraform.tfvars`, and apply. This creates the storage integration and the stage.
3. **Here again:** paste the output of `terraform output -raw aws_tfvars`, run in `Snowflake/`, into this
   folder's `terraform.tfvars`, and apply. This creates the role that Snowflake uses.

To check it, upload a CSV to `raw/` in the bucket and run this in Snowflake:

```sql
list @DATA_STACK_DEV.RAW.S3_RAW;
```

A new role can take a minute to start working.

## Good to know

- If the storage integration is ever recreated, its values change and step 3 must be repeated.
- `terraform destroy` fails while the bucket holds files, so they cannot be deleted by accident.
- State is local and ignored by Git, as in `Snowflake/`. Commit `.terraform.lock.hcl`.

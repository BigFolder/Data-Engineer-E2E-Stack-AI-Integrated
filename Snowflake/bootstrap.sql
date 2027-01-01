-- Run once in Snowsight as an admin, before the first terraform apply.
-- It creates the user that Terraform logs in as.

use role securityadmin;

create user if not exists terraform
    type = service
    rsa_public_key = '<PASTE TERRAFORM PUBLIC KEY>'
    comment = 'Used by Terraform to manage this account';

grant role sysadmin to user terraform;
grant role securityadmin to user terraform;

-- Lets Terraform create the storage integration that reads from S3
use role accountadmin;
grant create integration on account to role sysadmin;

-- Copy these two values into terraform.tfvars
select current_organization_name() as organization_name, current_account_name() as account_name;

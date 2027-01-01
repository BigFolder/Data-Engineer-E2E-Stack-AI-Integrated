# Both providers log in as the TERRAFORM user from bootstrap.sql.
# The key's passphrase comes from the SNOWFLAKE_PRIVATE_KEY_PASSPHRASE environment variable.

# Creates the warehouse, database and schemas.
provider "snowflake" {
  organization_name = var.organization_name
  account_name      = var.account_name
  user              = "TERRAFORM"
  authenticator     = "SNOWFLAKE_JWT"
  private_key       = file(pathexpand(var.terraform_private_key_path))
  role              = "SYSADMIN"
}

# Creates users, roles and grants.
provider "snowflake" {
  alias = "security"

  organization_name = var.organization_name
  account_name      = var.account_name
  user              = "TERRAFORM"
  authenticator     = "SNOWFLAKE_JWT"
  private_key       = file(pathexpand(var.terraform_private_key_path))
  role              = "SECURITYADMIN"
}

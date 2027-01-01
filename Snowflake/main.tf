# The Snowflake objects everything else uses, and the login of the Prefect flows.
# The logins of dbt and the chatbot are in dbt.tf and chatbot.tf, and the connection to S3 is in s3.tf.
#
# How access works in Snowflake: privileges are granted to a role, and the role is granted to a user. To
# read a table, a role also needs USAGE on the database and schema it is in, and on a warehouse to run
# the query.

locals {
  schemas = {
    RAW       = "Data as loaded from the source, such as S3 CSV files"
    ANALYTICS = "Models built by dbt"
  }

  # Snowflake wants the keys without their BEGIN and END lines or line breaks.
  flows_public_key   = replace(file(pathexpand(var.flows_public_key_path)), "/-----[^-]+-----|\\s/", "")
  dbt_public_key     = replace(file(pathexpand(var.dbt_public_key_path)), "/-----[^-]+-----|\\s/", "")
  chatbot_public_key = replace(file(pathexpand(var.chatbot_public_key_path)), "/-----[^-]+-----|\\s/", "")
}

# Storage and compute

# A warehouse is the computer that runs queries, and it costs credits while it is on. This one is the
# smallest size, turns on by itself when a query arrives, and turns off after 60 seconds without one.
resource "snowflake_warehouse" "flows" {
  name                = "FLOWS_${var.environment}_WH"
  warehouse_size      = "XSMALL"
  auto_suspend        = 60
  auto_resume         = "true"
  initially_suspended = true
  comment             = "Runs the Prefect flows and dbt. Managed by Terraform."
}

resource "snowflake_database" "data_stack" {
  name    = "DATA_STACK_${var.environment}"
  comment = "Managed by Terraform."
}

# One schema for each entry in local.schemas above
resource "snowflake_schema" "this" {
  for_each = local.schemas

  database = snowflake_database.data_stack.name
  name     = each.key
  comment  = each.value
}

# Role and user for the flows

# "snowflake.security" is a second connection with the rights to manage users. See providers.tf.
resource "snowflake_account_role" "flows" {
  provider = snowflake.security

  name    = "FLOWS_${var.environment}_ROLE"
  comment = "Used by the Prefect flows to load RAW. Managed by Terraform."
}

# A service user is for programs. It logs in with a key pair and cannot have a password.
resource "snowflake_service_user" "flows" {
  provider = snowflake.security

  name              = "FLOWS_${var.environment}"
  rsa_public_key    = local.flows_public_key
  default_role      = snowflake_account_role.flows.name
  default_warehouse = snowflake_warehouse.flows.name
  comment           = "Runs the Prefect flows. Managed by Terraform."
}

resource "snowflake_grant_account_role" "flows_to_user" {
  provider = snowflake.security

  role_name = snowflake_account_role.flows.name
  user_name = snowflake_service_user.flows.name
}

# Lets admins see and manage what the flows create.
resource "snowflake_grant_account_role" "flows_to_sysadmin" {
  provider = snowflake.security

  role_name        = snowflake_account_role.flows.name
  parent_role_name = "SYSADMIN"
}

# What the role may do. It owns the tables it creates, so it needs no extra grants on them.

resource "snowflake_grant_privileges_to_account_role" "warehouse" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.flows.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.flows.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "database" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.flows.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.data_stack.name
  }
}

# ANALYTICS belongs to dbt. See dbt.tf.
resource "snowflake_grant_privileges_to_account_role" "flows_raw" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.flows.name
  privileges        = ["USAGE", "CREATE TABLE", "CREATE VIEW", "CREATE STAGE", "CREATE FILE FORMAT"]

  on_schema {
    schema_name = snowflake_schema.this["RAW"].fully_qualified_name
  }
}

# This grant was renamed. Tells Terraform to keep the existing one instead of replacing it.
moved {
  from = snowflake_grant_privileges_to_account_role.schema["RAW"]
  to   = snowflake_grant_privileges_to_account_role.flows_raw
}

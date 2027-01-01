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

resource "snowflake_schema" "this" {
  for_each = local.schemas

  database = snowflake_database.data_stack.name
  name     = each.key
  comment  = each.value
}

# Role and user for the flows

resource "snowflake_account_role" "flows" {
  provider = snowflake.security

  name    = "FLOWS_${var.environment}_ROLE"
  comment = "Used by the Prefect flows to load RAW. Managed by Terraform."
}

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

moved {
  from = snowflake_grant_privileges_to_account_role.schema["RAW"]
  to   = snowflake_grant_privileges_to_account_role.flows_raw
}

# Login for dbt, for people and for the dbt-engineer agent. It reads RAW and builds in ANALYTICS, and
# can do nothing else. Each environment has its own user and key, so a DEV key cannot reach PROD.

resource "snowflake_account_role" "dbt" {
  provider = snowflake.security

  name    = "DBT_${var.environment}_ROLE"
  comment = "Reads RAW and builds dbt models in ANALYTICS. Managed by Terraform."
}

resource "snowflake_service_user" "dbt" {
  provider = snowflake.security

  name              = "DBT_${var.environment}"
  rsa_public_key    = local.dbt_public_key
  default_role      = snowflake_account_role.dbt.name
  default_warehouse = snowflake_warehouse.flows.name
  comment           = "Runs dbt. Managed by Terraform."
}

resource "snowflake_grant_account_role" "dbt_to_user" {
  provider = snowflake.security

  role_name = snowflake_account_role.dbt.name
  user_name = snowflake_service_user.dbt.name
}

# Lets admins see and manage what dbt builds.
resource "snowflake_grant_account_role" "dbt_to_sysadmin" {
  provider = snowflake.security

  role_name        = snowflake_account_role.dbt.name
  parent_role_name = "SYSADMIN"
}

resource "snowflake_grant_privileges_to_account_role" "dbt_warehouse" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.flows.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "dbt_database" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.data_stack.name
  }
}

# RAW: read only

resource "snowflake_grant_privileges_to_account_role" "dbt_raw_schema" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE"]

  on_schema {
    schema_name = snowflake_schema.this["RAW"].fully_qualified_name
  }
}

# Snowflake treats tables that exist now and tables made later as two separate grants, so both are
# needed.
resource "snowflake_grant_privileges_to_account_role" "dbt_raw_existing_tables" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["SELECT"]

  on_schema_object {
    all {
      object_type_plural = "TABLES"
      in_schema          = snowflake_schema.this["RAW"].fully_qualified_name
    }
  }
}

resource "snowflake_grant_privileges_to_account_role" "dbt_raw_future_tables" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["SELECT"]

  on_schema_object {
    future {
      object_type_plural = "TABLES"
      in_schema          = snowflake_schema.this["RAW"].fully_qualified_name
    }
  }
}

# ANALYTICS: dbt owns what it builds here, so it can replace its own models

resource "snowflake_grant_privileges_to_account_role" "dbt_analytics" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE", "CREATE TABLE", "CREATE VIEW"]

  on_schema {
    schema_name = snowflake_schema.this["ANALYTICS"].fully_qualified_name
  }
}

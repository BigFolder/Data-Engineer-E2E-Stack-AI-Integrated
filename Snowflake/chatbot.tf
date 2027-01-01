# Login for the text-to-SQL chatbot, which runs SQL that an AI model wrote. It can read the finished
# tables in ANALYTICS and nothing else, so even a wrong or malicious query cannot change data.

resource "snowflake_account_role" "chatbot" {
  provider = snowflake.security

  name    = "CHATBOT_${var.environment}_ROLE"
  comment = "Reads the finished tables in ANALYTICS. Managed by Terraform."
}

resource "snowflake_service_user" "chatbot" {
  provider = snowflake.security

  name              = "CHATBOT_${var.environment}"
  rsa_public_key    = local.chatbot_public_key
  default_role      = snowflake_account_role.chatbot.name
  default_warehouse = snowflake_warehouse.flows.name
  comment           = "Runs the text-to-SQL chatbot. Managed by Terraform."

  # Stops a badly written query before it uses much credit
  statement_timeout_in_seconds = 60
}

resource "snowflake_grant_account_role" "chatbot_to_user" {
  provider = snowflake.security

  role_name = snowflake_account_role.chatbot.name
  user_name = snowflake_service_user.chatbot.name
}

# USAGE lets the role run queries and find the tables. It does not allow changing anything.
resource "snowflake_grant_privileges_to_account_role" "chatbot_warehouse" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.chatbot.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.flows.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "chatbot_database" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.chatbot.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.data_stack.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "chatbot_schema" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.chatbot.name
  privileges        = ["USAGE"]

  on_schema {
    schema_name = snowflake_schema.this["ANALYTICS"].fully_qualified_name
  }
}

# Tables only: dbt's staging and intermediate models are views, so the chatbot does not see them

resource "snowflake_grant_privileges_to_account_role" "chatbot_existing_tables" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.chatbot.name
  privileges        = ["SELECT"]

  on_schema_object {
    all {
      object_type_plural = "TABLES"
      in_schema          = snowflake_schema.this["ANALYTICS"].fully_qualified_name
    }
  }
}

# dbt replaces its tables on every build, and a replaced table counts as new
resource "snowflake_grant_privileges_to_account_role" "chatbot_future_tables" {
  provider = snowflake.security

  account_role_name = snowflake_account_role.chatbot.name
  privileges        = ["SELECT"]

  on_schema_object {
    future {
      object_type_plural = "TABLES"
      in_schema          = snowflake_schema.this["ANALYTICS"].fully_qualified_name
    }
  }
}

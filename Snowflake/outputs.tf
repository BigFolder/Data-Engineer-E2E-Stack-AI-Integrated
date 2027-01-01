output "flows_env" {
  description = "Lines for Flows/.env. Add the key path and passphrase yourself."
  value       = <<-EOT
    SNOWFLAKE_ACCOUNT=${var.organization_name}-${var.account_name}
    SNOWFLAKE_USER=${snowflake_service_user.flows.name}
    SNOWFLAKE_ROLE=${snowflake_account_role.flows.name}
    SNOWFLAKE_WAREHOUSE=${snowflake_warehouse.flows.name}
    SNOWFLAKE_DATABASE=${snowflake_database.data_stack.name}
    SNOWFLAKE_SCHEMA=${snowflake_schema.this["RAW"].name}
  EOT
}

output "dbt_env" {
  description = "Lines for Flows/.env. Add the key path and passphrase yourself."
  value       = <<-EOT
    DBT_SNOWFLAKE_ACCOUNT=${var.organization_name}-${var.account_name}
    DBT_SNOWFLAKE_USER=${snowflake_service_user.dbt.name}
    DBT_SNOWFLAKE_ROLE=${snowflake_account_role.dbt.name}
    DBT_SNOWFLAKE_WAREHOUSE=${snowflake_warehouse.flows.name}
    DBT_SNOWFLAKE_DATABASE=${snowflake_database.data_stack.name}
    DBT_SNOWFLAKE_SCHEMA=${snowflake_schema.this["ANALYTICS"].name}
  EOT
}

output "chatbot_env" {
  description = "Lines for Flows/.env. Add the key path and passphrase yourself."
  value       = <<-EOT
    CHATBOT_SNOWFLAKE_ACCOUNT=${var.organization_name}-${var.account_name}
    CHATBOT_SNOWFLAKE_USER=${snowflake_service_user.chatbot.name}
    CHATBOT_SNOWFLAKE_ROLE=${snowflake_account_role.chatbot.name}
    CHATBOT_SNOWFLAKE_WAREHOUSE=${snowflake_warehouse.flows.name}
    CHATBOT_SNOWFLAKE_DATABASE=${snowflake_database.data_stack.name}
    CHATBOT_SNOWFLAKE_SCHEMA=${snowflake_schema.this["ANALYTICS"].name}
  EOT
}

output "aws_tfvars" {
  description = "Paste into AWS/terraform.tfvars."
  value       = var.s3_source == null ? "" : <<-EOT
    snowflake_trust = {
      iam_user_arn = "${snowflake_storage_integration_aws.s3[0].describe_output[0].iam_user_arn}"
      external_id  = "${snowflake_storage_integration_aws.s3[0].describe_output[0].external_id}"
    }
  EOT
}

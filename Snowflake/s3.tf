# Read access to the S3 bucket managed in AWS/. Created once s3_source is set.
# No AWS keys are stored in Snowflake: it assumes an IAM role instead.

resource "snowflake_storage_integration_aws" "s3" {
  count = var.s3_source == null ? 0 : 1

  name                      = "S3_${var.environment}"
  enabled                   = true
  storage_provider          = "S3"
  storage_allowed_locations = [var.s3_source.url]
  storage_aws_role_arn      = var.s3_source.role_arn
  comment                   = "Managed by Terraform."
}

resource "snowflake_stage_external_s3" "raw" {
  count = var.s3_source == null ? 0 : 1

  name                = "S3_RAW"
  database            = snowflake_database.data_stack.name
  schema              = snowflake_schema.this["RAW"].name
  url                 = var.s3_source.url
  storage_integration = snowflake_storage_integration_aws.s3[0].name
  comment             = "Source files in S3. Managed by Terraform."
}

resource "snowflake_grant_privileges_to_account_role" "stage" {
  provider = snowflake.security
  count    = var.s3_source == null ? 0 : 1

  account_role_name = snowflake_account_role.flows.name
  privileges        = ["USAGE"]

  on_schema_object {
    object_type = "STAGE"
    object_name = snowflake_stage_external_s3.raw[0].fully_qualified_name
  }
}

# Read access to the S3 bucket managed in AWS/. Created once s3_source is set.
# No AWS keys are stored in Snowflake: it assumes an IAM role instead.

# The trust between Snowflake and AWS: which role to assume, and which folder it may be used for.
# "count" creates one if s3_source is set, and none if it is not.
resource "snowflake_storage_integration_aws" "s3" {
  count = var.s3_source == null ? 0 : 1

  name                      = "S3_${var.environment}"
  enabled                   = true
  storage_provider          = "S3"
  storage_allowed_locations = [var.s3_source.url]
  storage_aws_role_arn      = var.s3_source.role_arn
  comment                   = "Managed by Terraform."
}

# The name that SQL uses for that folder, as in: copy into ... from @S3_RAW
resource "snowflake_stage_external_s3" "raw" {
  count = var.s3_source == null ? 0 : 1

  name                = "S3_RAW"
  database            = snowflake_database.data_stack.name
  schema              = snowflake_schema.this["RAW"].name
  url                 = var.s3_source.url
  storage_integration = snowflake_storage_integration_aws.s3[0].name
  comment             = "Source files in S3. Managed by Terraform."
}

# Lets the flows read files from the stage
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

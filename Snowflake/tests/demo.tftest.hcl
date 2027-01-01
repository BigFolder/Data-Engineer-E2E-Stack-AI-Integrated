# Simulates an apply with fake Snowflake responses. Needs no account, and creates nothing.
# demo.pub is a throwaway public key whose private key was never saved.

mock_provider "snowflake" {
  mock_resource "snowflake_schema" {
    defaults = { fully_qualified_name = "\"DATA_STACK_DEV\".\"RAW\"" }
  }
  mock_resource "snowflake_stage_external_s3" {
    defaults = { fully_qualified_name = "\"DATA_STACK_DEV\".\"RAW\".\"S3_RAW\"" }
  }
  mock_resource "snowflake_storage_integration_aws" {
    defaults = {
      describe_output = [{ iam_user_arn = "arn:aws:iam::111122223333:user/demo", external_id = "DEMO" }]
    }
  }
}

mock_provider "snowflake" {
  alias = "security"
}

variables {
  organization_name       = "DEMO_ORG"
  account_name            = "DEMO_ACCOUNT"
  flows_public_key_path   = "tests/fixtures/demo.pub"
  dbt_public_key_path     = "tests/fixtures/demo.pub"
  chatbot_public_key_path = "tests/fixtures/demo.pub"

  # Set here so that a real terraform.tfvars cannot change the demo.
  environment = "DEV"
  s3_source   = null
}

run "core_infrastructure" {
  assert {
    condition     = can(regex("^MII[A-Za-z0-9+/=]+$", snowflake_service_user.flows.rsa_public_key))
    error_message = "The public key must have no BEGIN or END lines and no line breaks."
  }
  assert {
    condition     = strcontains(output.flows_env, "SNOWFLAKE_ACCOUNT=DEMO_ORG-DEMO_ACCOUNT\nSNOWFLAKE_USER=FLOWS_DEV\n")
    error_message = "flows_env must match the variables Flows/ reads."
  }
  assert {
    condition     = length(snowflake_stage_external_s3.raw) == 0 && output.aws_tfvars == ""
    error_message = "The S3 stage must stay off until s3_source is set."
  }
}

run "dbt_access" {
  assert {
    condition = alltrue([
      for grant in [
        snowflake_grant_privileges_to_account_role.dbt_raw_existing_tables,
        snowflake_grant_privileges_to_account_role.dbt_raw_future_tables,
      ] : toset(grant.privileges) == toset(["SELECT"])
    ]) && toset(snowflake_grant_privileges_to_account_role.dbt_raw_schema.privileges) == toset(["USAGE"])
    error_message = "dbt must only be able to read RAW."
  }
  assert {
    condition     = toset(snowflake_grant_privileges_to_account_role.dbt_database.privileges) == toset(["USAGE"])
    error_message = "dbt must not be able to create schemas."
  }
}

run "chatbot_access" {
  assert {
    condition = alltrue([
      for grant in [
        snowflake_grant_privileges_to_account_role.chatbot_existing_tables,
        snowflake_grant_privileges_to_account_role.chatbot_future_tables,
      ] : toset(grant.privileges) == toset(["SELECT"])
    ])
    error_message = "The chatbot must only be able to read tables."
  }
  assert {
    condition = alltrue([
      for grant in [
        snowflake_grant_privileges_to_account_role.chatbot_warehouse,
        snowflake_grant_privileges_to_account_role.chatbot_database,
        snowflake_grant_privileges_to_account_role.chatbot_schema,
      ] : toset(grant.privileges) == toset(["USAGE"])
    ])
    error_message = "The chatbot must not be able to create or change anything."
  }
  assert {
    condition     = tonumber(snowflake_service_user.chatbot.statement_timeout_in_seconds) == 60
    error_message = "The chatbot's queries must have a time limit."
  }
}

run "with_s3_stage" {
  variables {
    s3_source = {
      url      = "s3://data-stack-dev-111122223333/raw/"
      role_arn = "arn:aws:iam::111122223333:role/data-stack-dev-snowflake"
    }
  }
  assert {
    condition     = snowflake_stage_external_s3.raw[0].storage_integration == "S3_DEV"
    error_message = "The stage must use the storage integration, not AWS keys."
  }
  assert {
    condition     = strcontains(output.aws_tfvars, "external_id  = \"DEMO\"")
    error_message = "aws_tfvars must pass on Snowflake's external ID."
  }
}

run "rejects_invalid_environment" {
  command = plan
  variables {
    environment = "dev"
  }
  expect_failures = [var.environment]
}

# Simulates an apply with fake AWS responses. Needs no account, and creates nothing.

mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "111122223333" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::data-stack-dev-111122223333" }
  }
}

variables {
  region = "us-east-1"

  # Set here so that a real terraform.tfvars cannot change the demo.
  environment     = "dev"
  snowflake_trust = null
}

run "bucket" {
  assert {
    condition     = aws_s3_bucket.data.bucket == "data-stack-dev-111122223333"
    error_message = "The bucket name must include the account ID, so it is unique."
  }
  assert {
    condition     = length(aws_iam_role.snowflake) == 0
    error_message = "The role must not exist until snowflake_trust is set."
  }
}

run "snowflake_role" {
  variables {
    snowflake_trust = {
      iam_user_arn = "arn:aws:iam::444455556666:user/demo"
      external_id  = "DEMO"
    }
  }
  assert {
    condition     = jsondecode(aws_iam_role.snowflake[0].assume_role_policy).Statement[0].Condition.StringEquals["sts:ExternalId"] == "DEMO"
    error_message = "The role must check Snowflake's external ID."
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.snowflake_read[0].policy).Statement[0].Resource == "arn:aws:s3:::data-stack-dev-111122223333/raw/*"
    error_message = "Snowflake must only be able to read raw/."
  }
}

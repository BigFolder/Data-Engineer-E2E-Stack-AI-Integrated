variable "region" {
  description = "AWS region. Use your Snowflake account's region if you can, to avoid transfer costs."
  type        = string
}

variable "environment" {
  description = "Added to every resource name."
  type        = string
  default     = "dev"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{0,15}$", var.environment))
    error_message = "Use up to 16 lower-case letters, digits and hyphens, starting with a letter."
  }
}

variable "snowflake_trust" {
  description = "Snowflake's side of the S3 connection, from the aws_tfvars output in Snowflake/. Leave unset on the first apply."
  type = object({
    iam_user_arn = string
    external_id  = string
  })
  default = null
}

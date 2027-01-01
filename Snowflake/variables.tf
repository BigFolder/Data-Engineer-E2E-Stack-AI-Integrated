variable "organization_name" {
  description = "First part of the Snowflake account identifier. bootstrap.sql prints it."
  type        = string
}

variable "account_name" {
  description = "Second part of the Snowflake account identifier. bootstrap.sql prints it."
  type        = string
}

variable "terraform_private_key_path" {
  description = "Private key of the TERRAFORM user."
  type        = string
  default     = "~/.snowflake/keys/terraform.p8"
}

variable "flows_public_key_path" {
  description = "Public key of the user that runs the flows."
  type        = string
  default     = "~/.snowflake/keys/flows.pub"
}

variable "dbt_public_key_path" {
  description = "Public key of the user that runs dbt."
  type        = string
  default     = "~/.snowflake/keys/dbt.pub"
}

variable "chatbot_public_key_path" {
  description = "Public key of the user that runs the text-to-SQL chatbot."
  type        = string
  default     = "~/.snowflake/keys/chatbot.pub"
}

variable "environment" {
  description = "Added to every object name, so environments can share an account."
  type        = string
  default     = "DEV"

  validation {
    condition     = can(regex("^[A-Z][A-Z0-9_]*$", var.environment))
    error_message = "Use upper-case letters, digits and underscores, starting with a letter."
  }
}

variable "s3_source" {
  description = "S3 folder to read and the role to read it with, from the snowflake_tfvars output in AWS/. Leave unset until the bucket exists."
  type = object({
    url      = string
    role_arn = string
  })
  default = null
}

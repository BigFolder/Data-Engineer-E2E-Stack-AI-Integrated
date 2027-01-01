output "snowflake_tfvars" {
  description = "Paste into Snowflake/terraform.tfvars."
  value       = <<-EOT
    s3_source = {
      url      = "s3://${aws_s3_bucket.data.bucket}/${local.raw_prefix}"
      role_arn = "${local.snowflake_role_arn}"
    }
  EOT
}

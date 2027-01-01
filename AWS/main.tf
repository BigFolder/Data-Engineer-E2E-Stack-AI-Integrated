# The S3 bucket for source files, and the role that lets Snowflake read them.
#
# Connecting the two takes two applies here, because each side needs a value from the other:
# 1. Apply this folder. It creates the bucket.
# 2. Apply Snowflake/ with the bucket's details. Snowflake then has an identity of its own in AWS.
# 3. Apply this folder again with that identity. It creates the role that trusts it.

# Looks up which AWS account we are in
data "aws_caller_identity" "current" {}

locals {
  name = "data-stack-${var.environment}"
  # Bucket names must be unique in all of AWS, so add the account ID.
  bucket_name = "${local.name}-${data.aws_caller_identity.current.account_id}"

  # Snowflake can read this folder only.
  raw_prefix = "raw/"

  # Worked out from the name, because Snowflake needs it before the role exists.
  snowflake_role_name = "${local.name}-snowflake"
  snowflake_role_arn  = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/${local.snowflake_role_name}"
}

# Bucket for source files

resource "aws_s3_bucket" "data" {
  bucket = local.bucket_name
}

# Nobody can make the bucket or its files public, not even by mistake.
resource "aws_s3_bucket_public_access_block" "data" {
  bucket = aws_s3_bucket.data.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Role that Snowflake assumes to read the bucket. Created once snowflake_trust is set.

resource "aws_iam_role" "snowflake" {
  count = var.snowflake_trust == null ? 0 : 1

  name        = local.snowflake_role_name
  description = "Lets Snowflake read source files from S3"

  # Who may use the role: only Snowflake, and only with the external ID it made for us
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { AWS = var.snowflake_trust.iam_user_arn }
      Condition = { StringEquals = { "sts:ExternalId" = var.snowflake_trust.external_id } }
    }]
  })
}

resource "aws_iam_role_policy" "snowflake_read" {
  count = var.snowflake_trust == null ? 0 : 1

  name = "read-raw-files"
  role = aws_iam_role.snowflake[0].id

  # What the role may do: read and list files in raw/, and nothing else
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:GetObjectVersion"]
        Resource = "${aws_s3_bucket.data.arn}/${local.raw_prefix}*"
      },
      {
        Effect    = "Allow"
        Action    = "s3:ListBucket"
        Resource  = aws_s3_bucket.data.arn
        Condition = { StringLike = { "s3:prefix" = ["${local.raw_prefix}*"] } }
      },
      {
        Effect   = "Allow"
        Action   = "s3:GetBucketLocation"
        Resource = aws_s3_bucket.data.arn
      },
    ]
  })
}

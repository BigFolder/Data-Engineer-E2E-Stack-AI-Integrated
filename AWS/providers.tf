# Credentials come from your AWS profile or environment variables, never from this folder.
provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = "data-stack"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

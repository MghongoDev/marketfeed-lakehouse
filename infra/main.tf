terraform {
  required_version = ">= 1.0"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.30"
    }
  }
}

provider "cloudflare" {}

resource "cloudflare_r2_bucket" "lakehouse" {
  account_id    = var.cloudflare_account_id
  name          = var.bucket_name
  storage_class = "Standard"
}

output "bronze_bucket" {
  value       = cloudflare_r2_bucket.lakehouse.name
  description = "Private R2 bucket that holds the bronze files"
}

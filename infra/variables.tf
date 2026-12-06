variable "cloudflare_account_id" {
  description = "Cloudflare account that owns the R2 bucket"
  type        = string
}

variable "bucket_name" {
  description = "Name of the private R2 bucket"
  type        = string
  default     = "marketfeed-lakehouse"
}

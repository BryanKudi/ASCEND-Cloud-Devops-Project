variable "aws_region" {
  description = "AWS region to create resources in."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Prefix used to name resources so they're easy to find/destroy."
  type        = string
  default     = "ascend"
}

variable "visibility_timeout_seconds" {
  description = "How long a received message stays hidden before reappearing. Set this LONGER than your worker's max processing time."
  type        = number
  default     = 60
}

variable "max_receive_count" {
  description = "Number of delivery attempts before a message is sent to the dead-letter queue."
  type        = number
  default     = 3
}

# --- Secrets pushed into SSM Parameter Store ------------------------------
# These are read by the EC2 worker at boot (see ec2.tf / user_data.sh.tftpl).
# Pass them in via TF_VAR_* env vars — never commit real values. The Python
# provisioner prompts for missing values and exports them for Terraform.
variable "supabase_url" {
  description = "Supabase project API URL (stored as a SecureString in SSM)."
  type        = string
  default     = ""
  sensitive   = true
}

variable "supabase_secret_key" {
  description = "Supabase sb_secret_ API key (stored as a SecureString in SSM)."
  type        = string
  default     = ""
  sensitive   = true
}

# --- EC2 worker -----------------------------------------------------------
variable "instance_type" {
  description = "EC2 instance type for the media worker."
  type        = string
  default     = "t3.micro"
}

variable "worker_repo_url" {
  description = "Git URL of this repo. If set, user_data clones it and runs worker.py as a systemd service. Leave empty to provision the box without deploying code."
  type        = string
  default     = ""

  # The instance has no SSH key or token, so only an https:// clone of a
  # public repo works; a git@ URL fails at boot with no visible error.
  validation {
    condition     = var.worker_repo_url == "" || startswith(var.worker_repo_url, "https://")
    error_message = "worker_repo_url must be an https:// URL (the worker has no SSH key to clone with)."
  }
}

variable "worker_branch" {
  description = "Branch to deploy on the worker."
  type        = string
  default     = "main"
}


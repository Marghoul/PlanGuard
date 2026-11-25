# Secrets live in SSM Parameter Store (SecureString, aws/ssm key; standard tier is free).
#
# External secrets are created as placeholders and Terraform then ignores the
# value, so the real keys are set out-of-band and never end up in .tf files,
# tfvars or git:
#   aws ssm put-parameter --name /planguard/dev/gemini_api_key --type SecureString --overwrite --value ...
#   aws ssm put-parameter --name /planguard/dev/github_app_private_key --type SecureString --overwrite --value file://key.pem
#
# Generated secrets (webhook, session signing) are created here; they live in
# the encrypted remote state.

locals {
  external = {
    gemini_api_key         = "Service Gemini API key (used when an installation has no own key)"
    github_app_private_key = "GitHub App private key (PEM)"
    github_client_secret   = "GitHub App OAuth client secret (Sign in with GitHub)"
  }
}

resource "aws_ssm_parameter" "external" {
  for_each = local.external

  name        = "${var.ssm_prefix}/${each.key}"
  description = "PlanGuard: ${each.value}. Set manually, Terraform ignores the value."
  type        = "SecureString"
  value       = "CHANGE_ME"

  lifecycle {
    ignore_changes = [value]
  }
}

resource "random_password" "generated" {
  for_each = toset(["webhook_secret", "session_secret"])

  length  = 48
  special = false
}

resource "aws_ssm_parameter" "generated" {
  for_each = random_password.generated

  name        = "${var.ssm_prefix}/${each.key}"
  description = "PlanGuard: generated ${each.key}"
  type        = "SecureString"
  value       = each.value.result
}

# Secrets live in SSM Parameter Store (SecureString, aws/ssm key; standard tier is free).
# Terraform creates placeholders and then ignores the value, so real keys are
# set out-of-band and never end up in .tf files or in git:
#   aws ssm put-parameter --name /planguard/dev/gemini_api_key --type SecureString --overwrite --value ...

resource "aws_ssm_parameter" "external" {
  for_each = toset(["gemini_api_key", "github_token"])

  name        = "${var.ssm_prefix}/${each.key}"
  description = "PlanGuard ${each.key} (set manually, Terraform ignores the value)"
  type        = "SecureString"
  value       = "CHANGE_ME"

  lifecycle {
    ignore_changes = [value]
  }
}

# HMAC secret shared with the GitHub Action. Generated here; it is stored in the
# encrypted remote state, read it with: terraform output -raw hmac_secret
resource "random_password" "hmac" {
  length  = 48
  special = false
}

resource "aws_ssm_parameter" "hmac_secret" {
  name        = "${var.ssm_prefix}/hmac_secret"
  description = "PlanGuard HMAC secret for signed /analyze requests"
  type        = "SecureString"
  value       = random_password.hmac.result
}

# One role per Lambda, each with only the actions it actually uses.

locals {
  log_group_arn = {
    for key, name in var.function_names :
    key => "arn:aws:logs:${var.aws_region}:${var.account_id}:log-group:/aws/lambda/${name}"
  }
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# ----------------------------------------------------------------- analyzer

resource "aws_iam_role" "analyzer" {
  name               = "${var.name_prefix}-analyzer"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "analyzer" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${local.log_group_arn["analyzer"]}:*"]
  }

  statement {
    sid       = "WriteHistory"
    actions   = ["dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = [var.history_table_arn]
  }

  statement {
    sid       = "ReadPricing"
    actions   = ["dynamodb:Scan"]
    resources = [var.pricing_table_arn]
  }

  statement {
    sid       = "StorePlans"
    actions   = ["s3:PutObject"]
    resources = ["${var.plans_bucket_arn}/plans/*"]
  }

  statement {
    sid       = "ReadSecrets"
    actions   = ["ssm:GetParameters"]
    resources = var.ssm_parameter_arns
  }

  statement {
    sid       = "DecryptSecretsViaSsm"
    actions   = ["kms:Decrypt"]
    resources = ["arn:aws:kms:${var.aws_region}:${var.account_id}:key/*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.aws_region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "analyzer" {
  name   = "analyzer-least-privilege"
  role   = aws_iam_role.analyzer.id
  policy = data.aws_iam_policy_document.analyzer.json
}

# ----------------------------------------------------------------- history (read-only)

resource "aws_iam_role" "history" {
  name               = "${var.name_prefix}-history"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "history" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${local.log_group_arn["history"]}:*"]
  }

  statement {
    sid       = "ReadHistory"
    actions   = ["dynamodb:Query", "dynamodb:GetItem"]
    resources = [var.history_table_arn, "${var.history_table_arn}/index/by_id"]
  }
}

resource "aws_iam_role_policy" "history" {
  name   = "history-read-only"
  role   = aws_iam_role.history.id
  policy = data.aws_iam_policy_document.history.json
}

# ----------------------------------------------------------------- GitHub OIDC (optional)
# Lets the self-check workflow run `terraform plan` on this repository
# without long-lived AWS keys in GitHub secrets.

resource "aws_iam_openid_connect_provider" "github" {
  count = var.enable_github_oidc && var.create_github_oidc_provider ? 1 : 0

  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_openid_connect_provider" "github" {
  count = var.enable_github_oidc && !var.create_github_oidc_provider ? 1 : 0
  url   = "https://token.actions.githubusercontent.com"
}

locals {
  github_oidc_arn = var.enable_github_oidc ? (
    var.create_github_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : data.aws_iam_openid_connect_provider.github[0].arn
  ) : ""
}

data "aws_iam_policy_document" "github_assume" {
  count = var.enable_github_oidc ? 1 : 0

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.github_oidc_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repository}:*"]
    }
  }
}

resource "aws_iam_role" "github_plan" {
  count = var.enable_github_oidc ? 1 : 0

  name                 = "${var.name_prefix}-github-plan"
  assume_role_policy   = data.aws_iam_policy_document.github_assume[0].json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "github_plan_readonly" {
  count = var.enable_github_oidc ? 1 : 0

  role       = aws_iam_role.github_plan[0].name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "github_plan_extra" {
  statement {
    sid       = "DecryptSsmDuringRefresh"
    actions   = ["kms:Decrypt"]
    resources = ["arn:aws:kms:${var.aws_region}:${var.account_id}:key/*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.aws_region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "github_plan_extra" {
  count = var.enable_github_oidc ? 1 : 0

  name   = "plan-refresh-extras"
  role   = aws_iam_role.github_plan[0].id
  policy = data.aws_iam_policy_document.github_plan_extra.json
}

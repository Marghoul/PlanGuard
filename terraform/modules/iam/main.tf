# One role per Lambda, each with only the actions it actually uses.

locals {
  log_group_arn = {
    for key, name in var.function_names :
    key => "arn:aws:logs:${var.aws_region}:${var.account_id}:log-group:/aws/lambda/${name}"
  }
  # Organisations' own Gemini keys: <ssm_prefix>/byok/<installation id>
  byok_arn = "arn:aws:ssm:${var.aws_region}:${var.account_id}:parameter${var.ssm_prefix}/byok/*"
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

  # History records, REPOS summary, Gemini quota counters and cache, session lookup.
  statement {
    sid       = "HistoryQuotaCacheSessions"
    actions   = ["dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:GetItem"]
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
    sid     = "ReadSecrets"
    actions = ["ssm:GetParameters"]
    resources = [
      var.ssm_parameter_arns["gemini_api_key"],
      var.ssm_parameter_arns["github_app_private_key"],
    ]
  }

  statement {
    sid       = "ReadOrganisationGeminiKeys"
    actions   = ["ssm:GetParameter"]
    resources = [local.byok_arn]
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
    sid       = "ReadHistoryAndSessions"
    actions   = ["dynamodb:Query", "dynamodb:GetItem"]
    resources = [var.history_table_arn, "${var.history_table_arn}/index/by_id"]
  }
}

resource "aws_iam_role_policy" "history" {
  name   = "history-read-only"
  role   = aws_iam_role.history.id
  policy = data.aws_iam_policy_document.history.json
}

# ----------------------------------------------------------------- account (sign-in, webhooks, settings)

resource "aws_iam_role" "account" {
  name               = "${var.name_prefix}-account"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "account" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${local.log_group_arn["account"]}:*"]
  }

  # Sessions, installations, REPOS visibility, quota read-out.
  statement {
    sid       = "SessionsInstallations"
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem", "dynamodb:Query"]
    resources = [var.history_table_arn]
  }

  statement {
    sid     = "ReadSecrets"
    actions = ["ssm:GetParameters"]
    resources = [
      var.ssm_parameter_arns["github_client_secret"],
      var.ssm_parameter_arns["webhook_secret"],
      var.ssm_parameter_arns["session_secret"],
      var.ssm_parameter_arns["github_app_private_key"], # onboarding PRs are opened as the App
    ]
  }

  # Webhook answers fast and hands the onboarding PRs to an async invocation of itself.
  statement {
    sid       = "AsyncSelfInvokeForOnboarding"
    actions   = ["lambda:InvokeFunction"]
    resources = ["arn:aws:lambda:${var.aws_region}:${var.account_id}:function:${var.function_names["account"]}"]
  }

  statement {
    sid       = "ManageOrganisationGeminiKeys"
    actions   = ["ssm:GetParameter", "ssm:PutParameter", "ssm:DeleteParameter"]
    resources = [local.byok_arn]
  }

  statement {
    sid       = "EncryptDecryptViaSsm"
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey"]
    resources = ["arn:aws:kms:${var.aws_region}:${var.account_id}:key/*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.aws_region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "account" {
  name   = "account-least-privilege"
  role   = aws_iam_role.account.id
  policy = data.aws_iam_policy_document.account.json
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

# Lambda functions + API Gateway HTTP API.
# Both functions share one deployment package (pure Python stdlib + boto3 from the runtime).

data "archive_file" "backend" {
  type        = "zip"
  source_dir  = var.source_dir
  output_path = "${path.root}/.build/backend.zip"
  excludes    = ["**/__pycache__/**", "**/*.pyc", "tests/**"]
}

resource "aws_cloudwatch_log_group" "lambda" {
  for_each = var.function_names

  name              = "/aws/lambda/${each.value}"
  retention_in_days = var.log_retention_days
}

locals {
  functions = {
    analyzer = {
      handler     = "planguard.analyze_handler.handler"
      role        = var.analyzer_role_arn
      timeout     = 29
      memory_size = 256
      description = "PlanGuard: rules, cost, Gemini explanation, GitHub comment"
    }
    history = {
      handler     = "planguard.history_handler.handler"
      role        = var.history_role_arn
      timeout     = 10
      memory_size = 128
      description = "PlanGuard: read-only history API for the dashboard"
    }
    account = {
      handler     = "planguard.account_handler.handler"
      role        = var.account_role_arn
      timeout     = 120 # API routes are still cut at 30 s by API Gateway; the async onboarding job may take longer
      memory_size = 256
      description = "PlanGuard: Sign in with GitHub, App webhooks, Gemini key settings"
    }
  }
}

resource "aws_lambda_function" "this" {
  for_each = local.functions

  function_name    = var.function_names[each.key]
  description      = each.value.description
  role             = each.value.role
  handler          = each.value.handler
  runtime          = "python3.13"
  architectures    = ["arm64"]
  timeout          = each.value.timeout
  memory_size      = each.value.memory_size
  filename         = data.archive_file.backend.output_path
  source_code_hash = data.archive_file.backend.output_base64sha256

  environment {
    variables = var.environment_variables
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.lambda[each.key].name
  }

  depends_on = [aws_cloudwatch_log_group.lambda]
}

# ----------------------------------------------------------------- HTTP API

resource "aws_apigatewayv2_api" "this" {
  name          = "${var.name_prefix}-api"
  protocol_type = "HTTP"
  description   = "PlanGuard API"

  cors_configuration {
    allow_origins = var.cors_origins
    allow_methods = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    allow_headers = ["content-type", "authorization"]
    max_age       = 3600
  }
}

resource "aws_cloudwatch_log_group" "api_access" {
  name              = "/aws/apigateway/${var.name_prefix}-api"
  retention_in_days = var.log_retention_days
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.this.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit  = var.throttle_rate
    throttling_burst_limit = var.throttle_burst
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_access.arn
    format = jsonencode({
      requestId = "$context.requestId"
      ip        = "$context.identity.sourceIp"
      route     = "$context.routeKey"
      status    = "$context.status"
      latencyMs = "$context.responseLatency"
      error     = "$context.integrationErrorMessage"
    })
  }
}

resource "aws_apigatewayv2_integration" "this" {
  for_each = aws_lambda_function.this

  api_id                 = aws_apigatewayv2_api.this.id
  integration_type       = "AWS_PROXY"
  integration_uri        = each.value.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 30000
}

locals {
  routes = {
    "POST /analyze"        = "analyzer"
    "POST /analyze/manual" = "analyzer"
    "GET /repos"           = "history"
    "GET /history"         = "history"
    "GET /analysis/{id}"   = "history"

    "GET /auth/login"             = "account"
    "GET /auth/callback"          = "account"
    "POST /auth/logout"           = "account"
    "GET /me"                     = "account"
    "GET /settings"               = "account"
    "PUT /settings/gemini-key"    = "account"
    "DELETE /settings/gemini-key" = "account"
    "POST /settings/onboard"      = "account"
    "POST /github/webhook"        = "account"
  }
}

resource "aws_apigatewayv2_route" "this" {
  for_each = local.routes

  api_id    = aws_apigatewayv2_api.this.id
  route_key = each.key
  target    = "integrations/${aws_apigatewayv2_integration.this[each.value].id}"
}

resource "aws_lambda_permission" "api" {
  for_each = aws_lambda_function.this

  statement_id  = "AllowHttpApiInvoke"
  action        = "lambda:InvokeFunction"
  function_name = each.value.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.this.execution_arn}/*/*"
}

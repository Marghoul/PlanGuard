locals {
  provisioned = var.billing_mode == "PROVISIONED"

  # pricing.json -> one DynamoDB item per (resource type, variant).
  pricing_items = merge([
    for rtype, variants in var.pricing : {
      for variant, price in variants : "${rtype}|${variant}" => {
        rtype   = rtype
        variant = variant
        price   = price
      }
    }
  ]...)
}

# Analysis history, single-table design:
#   pk = REPO#<owner/name>, sk = AN#<timestamp>#<id>   -> one analysis
#   pk = REPOS,             sk = <owner/name>          -> latest score per repository
#   GSI by_id (gsi1pk = analysis id)                    -> lookup by id for the dashboard
resource "aws_dynamodb_table" "history" {
  name         = "${var.name_prefix}-history"
  billing_mode = var.billing_mode
  hash_key     = "pk"
  range_key    = "sk"

  read_capacity  = local.provisioned ? var.read_capacity : null
  write_capacity = local.provisioned ? var.write_capacity : null

  attribute {
    name = "pk"
    type = "S"
  }
  attribute {
    name = "sk"
    type = "S"
  }
  attribute {
    name = "gsi1pk"
    type = "S"
  }

  global_secondary_index {
    name            = "by_id"
    hash_key        = "gsi1pk"
    projection_type = "KEYS_ONLY"
    read_capacity   = local.provisioned ? 2 : null
    write_capacity  = local.provisioned ? 2 : null
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = var.enable_point_in_time_recovery
  }

  server_side_encryption {
    enabled = true
  }

  tags = { Name = "${var.name_prefix}-history" }
}

# Price table: overrides the prices bundled with the Lambda without a redeploy.
resource "aws_dynamodb_table" "pricing" {
  name         = "${var.name_prefix}-pricing"
  billing_mode = var.billing_mode
  hash_key     = "pk"
  range_key    = "sk"

  read_capacity  = local.provisioned ? 1 : null
  write_capacity = local.provisioned ? 1 : null

  attribute {
    name = "pk"
    type = "S"
  }
  attribute {
    name = "sk"
    type = "S"
  }

  point_in_time_recovery {
    enabled = var.enable_point_in_time_recovery
  }

  server_side_encryption {
    enabled = true
  }

  tags = { Name = "${var.name_prefix}-pricing" }
}

resource "aws_dynamodb_table_item" "price" {
  for_each = local.pricing_items

  table_name = aws_dynamodb_table.pricing.name
  hash_key   = aws_dynamodb_table.pricing.hash_key
  range_key  = aws_dynamodb_table.pricing.range_key

  item = jsonencode({
    pk          = { S = each.value.rtype }
    sk          = { S = each.value.variant }
    monthly_usd = { N = tostring(each.value.price) }
  })
}

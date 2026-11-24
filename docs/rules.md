# Правила и скоринг

Все находки создаются детерминированными правилами в [`src/backend/planguard/rules.py`](../src/backend/planguard/rules.py)
и [`cost.py`](../src/backend/planguard/cost.py). ИИ не добавляет и не удаляет находки.

## Каталог

| ID | Severity | Что проверяется | Ресурсы |
|---|---|---|---|
| SEC-001 | critical | порт 22/3389 или все порты открыты для `0.0.0.0/0` / `::/0` | `aws_security_group`, `aws_security_group_rule`, `aws_vpc_security_group_ingress_rule` |
| SEC-002 | high / critical | публичный S3: отключён Public Access Block, публичный ACL, политика с `Principal: "*"` без условий | `aws_s3_bucket_public_access_block`, `aws_s3_bucket_acl`, `aws_s3_bucket_policy` |
| SEC-003 | medium | новый бакет без `aws_s3_bucket_server_side_encryption_configuration` | `aws_s3_bucket` |
| SEC-004 | high / medium | БД или EBS без шифрования | `aws_db_instance`, `aws_rds_cluster`, `aws_ebs_volume` |
| SEC-005 | critical / high / medium | IAM `Action: "*"` на `Resource: "*"`, `AdministratorAccess`, `service:*` на `*` | `aws_iam_*policy`, `aws_iam_role.inline_policy`, `*_policy_attachment` |
| SEC-006 | critical | `publicly_accessible = true` у RDS | `aws_db_instance`, `aws_rds_cluster_instance` |
| SEC-007 | medium | открыт в интернет порт, отличный от 80/443 | security groups |
| REL-001 | critical | удаление stateful-ресурса (БД, бакет, таблица, диск, KMS-ключ…) | 17 типов |
| REL-002 | high | replace stateful-ресурса (с указанием атрибута из `replace_paths`) | 17 типов |
| REL-003 | high | `backup_retention_period = 0` | `aws_db_instance` |
| REL-004 | low | нет deletion protection + skip_final_snapshot; нет PITR у DynamoDB | `aws_db_instance`, `aws_dynamodb_table` |
| COST-001 | medium | новый ресурс дороже $30/мес (NAT Gateway, крупные инстансы, EKS…) | по таблице цен |
| COST-002 | medium / high | суммарная дельта ≥ $50 / ≥ $200 в месяц | весь план |

## Скоринг

```
score = min(100, Σ веса)       critical = 33, high = 15, medium = 8, low = 3
если есть critical → score = max(score, порог)
уровень: 0–19 низкий · 20–39 средний · 40–69 высокий · 70–100 критический
вердикт: score ≥ порог (40) → block (status failure) · есть находки → warn · иначе → pass
```

Пример из демо: SSH на весь мир (33) + бакет без шифрования (8) = **41/100, высокий, merge заблокирован**.

## Стоимость

Таблица цен — [`pricing.json`](../src/backend/planguard/pricing.json) (on-demand, us-east-1, 730 ч/мес).
Это цены для оценки *анализируемых* планов, они не зависят от региона, где развёрнут сам PlanGuard (eu-north-1).
В других регионах реальные цены могут отличаться на 5–15 %; при необходимости их можно переопределить в DynamoDB `pricing`.
Terraform загружает её же в DynamoDB `pricing`; записи в таблице переопределяют встроенные цены без редеплоя.
Для `create` берётся цена `after`, для `delete` — минус цена `before`, для `update/replace` — разница.
Usage-based сервисы (Lambda, S3, DynamoDB on-demand, API Gateway) не оцениваются.

## Как добавить правило

1. Функция `check_*` в `rules.py`, возвращающая список `finding(...)`.
2. Вызов в `evaluate()` и строка в `RULE_CATALOG`.
3. Тест в `tests/test_engine.py`.

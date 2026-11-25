# Сценарий демо (10 минут)

## Подготовка (до начала)

- [ ] `terraform apply` для dev выполнен, секреты в SSM заполнены, подписка SNS подтверждена.
- [ ] В репозитории настроены `PLANGUARD_API_URL`, установлен PlanGuard GitHub App, branch protection с required check `PlanGuard`.
- [ ] Заранее подготовлены две ветки: `demo/open-ssh` (риск) и коммит с исправлением (см. ниже).
- [ ] Открыты вкладки: PR, дашборд, CloudWatch dashboard, `demo/main.tf`.
- [ ] План Б: `tests/fixtures/plan_risky.json` и `demo-plan.json` лежат локально для ручной загрузки.
- [ ] Один «прогревочный» запуск, чтобы не ловить cold start и проверить квоту Gemini.

## Ход

| Время | Что делаем | Что говорим |
|---|---|---|
| 0:00–1:00 | Слайд с проблемой: plan на сотни строк | Опасные изменения проскакивают в apply; Infracost и Checkov дают разрозненные отчёты |
| 1:00–2:30 | Схема архитектуры (README) | GitHub Action → API Gateway → Lambda → правила → Gemini → DynamoDB/S3 → комментарий; Terraform-модули |
| 2:30–4:30 | Открываем PR `demo/open-ssh` | Изменение: SSH для 0.0.0.0/0, бакет без шифрования, t3.micro → t3.small. Показываем запуск Action |
| 4:30–5:30 | Комментарий бота | «⚠️ Риск: высокий (41/100)», объяснение Gemini, готовый HCL-фикс, статус `PlanGuard` красный, merge заблокирован |
| 5:30–7:00 | Дашборд | Скор упал на графике, диаграмма Mermaid подсвечивает `aws_security_group.web`, таблица стоимости |
| 7:00–8:00 | Применяем фикс из комментария, push | Новый запуск, комментарий обновился (тот же, не новый), статус зелёный, скор на графике вернулся |
| 8:00–9:00 | Self-check: PR в `terraform/` | PlanGuard проверяет собственный Terraform: least privilege, шифрование, нет NAT — низкий риск |
| 9:00–10:00 | CloudWatch dashboard, бюджет, итоги | Метрики RiskScore/Blocked, алармы, стоимость ≈ $0; вопросы |

## Изменения для ветки `demo/open-ssh`

В `demo/main.tf`:

```hcl
# 1) в aws_security_group.web добавить
  ingress {
    description = "SSH for debugging"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

# 2) удалить ресурс aws_s3_bucket_server_side_encryption_configuration.reports

# 3) в aws_instance.web
  instance_type = "t3.small"
```

Ожидаемо: SEC-001 (critical) + SEC-003 (medium) = 41/100, стоимость ≈ +$18.83/мес (t3.small + EIP на пустом state).

## Исправление

Вернуть ресурс шифрования и заменить `cidr_blocks = ["0.0.0.0/0"]` для порта 22 на адрес VPN (`["203.0.113.10/32"]`)
или удалить правило SSH. Ожидаемо: 0/100, вердикт «можно применять».

## Вопросы, к которым готовимся

- *Почему не просто спросить ChatGPT?* — автоматизация на каждый PR, детерминированный вердикт, история, блокировка merge.
- *Что если ИИ ошибётся?* — ИИ не влияет на скор; при сбое используются тексты правил.
- *А секреты из плана?* — маскируем по `*_sensitive`, в Gemini уходят только находки.
- *Почему Lambda не в VPC?* — NAT Gateway стоит $33/мес; VPC подготовлена, решение описано в architecture.md.
- *Как масштабируется?* — serverless, throttling, DynamoDB single-table; добавление репозитория — 1 workflow-файл.
- *Сколько стоит?* — ≈ $0 в free tier, Budget-алерт на $1.

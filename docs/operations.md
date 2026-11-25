# Эксплуатация: стоимость, мониторинг, troubleshooting

## Стоимость

Оценка для учебной нагрузки (~1 000 анализов в месяц, один аккаунт, оба окружения).

| Сервис | Free tier | Наше использование | $/мес |
|---|---|---|---|
| Lambda | 1M запросов + 400k GB-s навсегда | ~3k вызовов × ~2 c × 0.25 GB ≈ 1.5k GB-s | 0 |
| API Gateway HTTP API | 1M вызовов/мес (12 мес) | ~5k | 0 (потом ~$0.005) |
| DynamoDB | 25 RCU/WCU + 25 GB навсегда | PROVISIONED: 8 RCU + 8 WCU на окружение | 0 |
| S3 | 5 GB (12 мес) | < 50 MB (lifecycle 14–30 дней) | ~0 |
| CloudFront | 1 TB + 10M запросов навсегда | мегабайты | 0 |
| CloudWatch | 10 метрик, 10 алармов, 3 дашборда, 5 GB логов | ~8 алармов + EMF-метрики, 2 дашборда (dev+prod) | 0–0.50 |
| SSM Parameter Store | standard — бесплатно | 3 параметра на окружение | 0 |
| SNS | 1 000 e-mail | единицы | 0 |
| AWS Budgets | 2 бюджета бесплатно | 1–2 | 0 |
| Gemini API | free quota | 1 вызов на PR с находками | 0 |
| **Итого** | | | **≈ $0** |

> Лимиты free tier зависят от даты создания аккаунта (с 15.07.2025 — free plan с кредитами). Проверьте свои условия
> в Billing → Free Tier. Алармов больше 10 на два окружения → каждый дополнительный $0.10/мес.

### Решения, которые экономят деньги

- **Нет NAT Gateway** (экономия $32.85/мес) — Lambda вне VPC, для VPC только бесплатные gateway endpoints.
- **Нет interface endpoints** ($7.30/мес за AZ) и KMS CMK ($1/мес) — используются AWS managed ключи.
- **DynamoDB PROVISIONED 5/5** укладывается в always-free 25 RCU/WCU; on-demand можно включить переменной.
- **arm64 Lambda** на ~20 % дешевле x86; пакет без зависимостей → быстрый cold start.
- **Lifecycle и TTL**: планы удаляются через 14–30 дней, история — через 90–365 дней.
- **Логи**: retention 7–30 дней; access-логи API в компактном JSON.
- **Gemini вызывается только при наличии находок**; ответ ограничен `maxOutputTokens`.
- **Throttling API** 5 rps / burst 10 защищает от счёта при злоупотреблении.
- **AWS Budget $1** с алертом по факту и прогнозу.

## Мониторинг

| Что | Где |
|---|---|
| Логи Lambda | CloudWatch Logs `/aws/lambda/planguard-<env>-analyzer`, `…-history` |
| Access-логи API | `/aws/apigateway/planguard-<env>-api` (requestId, ip, route, status, latency) |
| Дашборд | CloudWatch → Dashboards → `planguard-<env>-overview` |
| Кастомные метрики | namespace `PlanGuard` (EMF из логов): `RiskScore`, `Findings`, `Blocked`, `AIExplained` |
| Алармы → SNS → e-mail | ошибки и throttles Lambda, analyzer > 20 c, API 5xx |
| Бюджет | AWS Budgets `planguard-<env>-monthly` |

Полезные запросы Logs Insights:

```
fields @timestamp, @message
| filter @message like /analysis /
| parse @message "analysis * repo=* score=* verdict=*" as id, repo, score, verdict
| sort @timestamp desc
```

```
fields @timestamp, @message
| filter @message like /gemini call failed|github .* failed|rejected request/
| sort @timestamp desc
```

## Troubleshooting

| Симптом | Причина / решение |
|---|---|
| Action: `HTTP 401 invalid OIDC token` | в workflow нет `permissions: id-token: write` или audience не `planguard` |
| Action: `HTTP 403 PlanGuard App не установлен` | установите App на репозиторий: `https://github.com/apps/<slug>/installations/new` |
| Action: `HTTP 503 GitHub App is not configured` | не заданы `github_app_id` в tfvars или `github_app_private_key` в SSM |
| «Войти через GitHub» → `login-error?reason=state` | ссылка входа старше 10 минут — войдите заново |
| Вход работает, но приватных репозиториев не видно | App не установлен на них, или вы вошли до установки — выйдите и войдите снова |
| В комментарии «дневной лимит Gemini исчерпан» | увеличьте `ai_daily_limit` или укажите свой ключ в «Настройках» |
| Action: `timestamp is outside the allowed 5 minute window` | часы раннера / повторная отправка старого запроса — перезапустите job |
| Action: `No OIDC token available` | PR из форка (GitHub не выдаёт им OIDC-токены) или нет `id-token: write` |
| `HTTP 413` | план больше 5 МБ — разбейте конфигурацию или используйте `-target` |
| `HTTP 400 ожидается JSON из terraform show -json` | отправлен текстовый вывод plan; нужен `terraform show -json tfplan` и `terraform_wrapper: false` |
| Нет комментария в PR, в ответе `github.comment: error: HTTP 403/404` | токен не имеет доступа к репозиторию или прав `Pull requests: write` |
| Нет статуса `PlanGuard` | у токена нет `Commit statuses: write`; проверьте `github.status` в ответе API |
| В комментарии нет блока «Вывод ИИ» | нет ключа Gemini в SSM (значение `CHANGE_ME`), исчерпана квота или таймаут 15 c — см. логи `gemini call failed` |
| Модель Gemini не найдена (404 в логах) | поменяйте `gemini_model` (например, `gemini-2.5-flash`) и сделайте apply |
| Дашборд: «API не настроен» | открыт локальный `config.js`; в AWS он генерируется Terraform — сделайте apply и инвалидацию CloudFront |
| Дашборд: CORS error | origin не в `cors_origins`; для локальной разработки добавьте его в `extra_cors_origins` |
| Дашборд показывает старую версию | `aws cloudfront create-invalidation --distribution-id <id> --paths "/*"` |
| Диаграмма не рисуется | заблокирован `cdn.jsdelivr.net` (сеть/расширение) — код Mermaid показывается текстом |
| `terraform init`: Error acquiring the state lock | прерванный apply оставил `.tflock` — `terraform force-unlock <ID>` |
| `terraform init` долго/ошибки доступа к файлам на Windows | OneDrive синхронизирует `.terraform` — перенесите репозиторий вне OneDrive |
| Self-check: `Not authorized to perform sts:AssumeRoleWithWebIdentity` | `enable_github_oidc = true` не применён или `github_repository` не совпадает с репозиторием |
| DynamoDB `ProvisionedThroughputExceededException` | всплеск записей; переключите `dynamodb_billing_mode = "PAY_PER_REQUEST"` |

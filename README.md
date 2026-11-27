# 🛡️ PlanGuard

**Проверка Terraform-изменений прямо в Pull Request.**
Разработчик открывает PR → GitHub Action делает `terraform plan` и отправляет JSON плана в облачный сервис →
детерминированные правила находят риски по безопасности, надёжности и стоимости → Gemini объясняет их простым языком
и предлагает исправление → в PR появляется комментарий и статус-чек, который блокирует merge при высоком риске,
а в веб-дашборде остаётся история и диаграмма изменений.

```
⚠️ Риск: высокий (41/100) — ⛔ merge заблокирован
🔴 SEC-001  aws_security_group.web   Порт 22 (SSH) открыт для 0.0.0.0/0
🟡 SEC-003  aws_s3_bucket.reports    Бакет создаётся без явного шифрования
Ожидаемая стоимость: +$18.83/мес
```

> Финальный проект курса «Cloud-Native AI Application Deployment»: AWS (free tier) + Google Gemini + Terraform.

## Почему это не «чат с нейронкой»

| | |
|---|---|
| **Автоматизация** | срабатывает на каждый PR, ничего не копируется вручную |
| **Детерминированное ядро** | риски находят правила по JSON плана; ИИ только объясняет. Результат стабилен и проверяем (есть unit-тесты) |
| **История** | какие репозитории, какие риски, как менялся скор |
| **Встроенность в процесс** | GitHub App: установил и выбрал репозитории; запросы подтверждены OIDC-токеном GitHub, sticky-комментарий и commit status `PlanGuard` блокирует merge |
| **Два языка** | дашборд переключается EN/RU; отчёты бота, статусы и объяснения Gemini — на языке `report_language` (по умолчанию английский) |
| **Онбординг в 1 клик** | после установки App бот сам присылает PR с готовым workflow — остаётся нажать Merge |
| **Вход через GitHub** | дашборд показывает только то, к чему у вас есть доступ на GitHub |
| **Контроль ИИ-бюджета** | дневной лимит Gemini на установку, кэш повторных объяснений, свой ключ организации |

Infracost показывает стоимость, Checkov/tfsec — security-находки. PlanGuard сводит оба в один вердикт
«можно ли применять» с объяснением человеческим языком и трендом по времени.

## Архитектура

```mermaid
flowchart LR
  dev([Разработчик]) -->|PR с .tf| gh[GitHub Actions<br/>terraform plan + show -json]
  gh -->|POST /analyze<br/>OIDC-токен GitHub| apigw[API Gateway<br/>HTTP API]
  user([Браузер]) -->|HTTPS| cf[CloudFront] --> s3site[(S3: дашборд)]
  user -->|GET /repos /history /analysis| apigw
  apigw --> analyzer[Lambda analyzer<br/>правила · стоимость]
  apigw --> history[Lambda history]
  analyzer -->|объяснение + фикс| gemini[[Gemini API]]
  analyzer -->|комментарий + status| ghapi[[GitHub REST API]]
  analyzer --> ddb[(DynamoDB<br/>история, цены)]
  analyzer --> s3plans[(S3: планы без секретов)]
  analyzer --> ssm[(SSM Parameter Store<br/>ключи)]
  history --> ddb
  analyzer & history --> cw[CloudWatch<br/>логи · метрики · алармы] --> sns[SNS → e-mail]
```

| Слой | Сервис | Роль |
|---|---|---|
| Frontend | S3 + CloudFront (OAC) | дашборд, HTTPS, security headers |
| API | API Gateway HTTP API | `/analyze`, `/analyze/manual`, `/repos`, `/history`, `/analysis/{id}`, `/auth/*`, `/me`, `/settings`, `/github/webhook` |
| Логика | Lambda ×2 (Python 3.13, arm64) | правила, стоимость, вызов Gemini, комментарий в PR / чтение истории |
| AI | Gemini API (free tier) | объяснение и исправление |
| Данные | DynamoDB ×2 | история анализов (single-table + GSI), таблица цен |
| Хранилище | S3 | планы (с вырезанными секретами), lifecycle 14–30 дней |
| Секреты | SSM Parameter Store | ключ Gemini, приватный ключ и client secret GitHub App, webhook/session секреты, ключи организаций (BYOK) |
| Доступ | IAM | отдельная роль на каждую Lambda, least privilege; OIDC-роль для CI |
| Мониторинг | CloudWatch + SNS + Budgets | логи, EMF-метрики, алармы, дашборд, бюджет $1 |
| Сеть | VPC, приватные подсети, SG, gateway endpoints | требование «Networking»; Lambda вне VPC — [почему](docs/architecture.md#почему-lambda-вне-vpc) |

Подробно: [docs/architecture.md](docs/architecture.md).

## Структура репозитория

```
PlanGuard/
├── terraform/                 # вся инфраструктура (корневой модуль)
│   ├── main.tf variables.tf outputs.tf versions.tf backend.tf
│   ├── environments/          # dev.tfvars, prod.tfvars, *.backend.hcl
│   ├── bootstrap/             # S3-бакет для remote state (один раз на аккаунт)
│   └── modules/               # network, storage, database, secrets, iam, api, frontend, monitoring
├── src/
│   ├── backend/planguard/     # код Lambda (stdlib + boto3, без зависимостей)
│   └── frontend/              # дашборд (HTML + JS-модуль, без сборки)
├── .github/
│   ├── actions/planguard/     # composite action: OIDC-токен и отправка плана
│   └── workflows/             # demo, self-check, tests
├── demo/                      # демо-инфраструктура для live-демо (только plan)
├── tests/                     # unit-тесты правил, скоринга, JWT/OIDC, доступа, вебхуков, лимитов Gemini
└── docs/                      # архитектура, деплой, эксплуатация, демо, правила
```

## Быстрый старт

Полная инструкция — [docs/setup-guide.md](docs/setup-guide.md). Коротко:

```bash
# 0. Тесты (Python 3.11+, без зависимостей)
python -m unittest discover -s tests -v

# 1. State-бакет (один раз)
cd terraform/bootstrap && terraform init && terraform apply

# 2. Окружение dev
cd .. && terraform init -backend-config=environments/dev.backend.hcl -backend-config="bucket=planguard-tfstate-<ACCOUNT_ID>"
TF_VAR_alert_email=you@example.com terraform apply -var-file=environments/dev.tfvars

# 3. Секреты
aws ssm put-parameter --name /planguard/dev/gemini_api_key --type SecureString --overwrite --value "<ключ Gemini>"
aws ssm put-parameter --name /planguard/dev/github_app_private_key --type SecureString --overwrite --value file://app.pem

# 4. GitHub: variable PLANGUARD_API_URL = terraform output -raw api_url
#    + зарегистрировать GitHub App и установить его на репозитории (docs/setup-guide.md, раздел 5)
```

## Документация

- [Архитектура, потоки данных, безопасность](docs/architecture.md)
- [Деплой по шагам](docs/setup-guide.md)
- [Стоимость, мониторинг, troubleshooting](docs/operations.md)
- [Каталог правил и скоринг](docs/rules.md)
- [Сценарий 10-минутного демо](docs/demo-script.md)

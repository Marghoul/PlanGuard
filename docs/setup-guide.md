# Деплой PlanGuard

## 0. Что нужно

| Инструмент | Версия | Windows (winget) |
|---|---|---|
| Terraform | ≥ 1.10 | `winget install Hashicorp.Terraform` |
| AWS CLI | v2 | `winget install Amazon.AWSCLI` |
| Python | ≥ 3.11 (для тестов) | `winget install Python.Python.3.13` |
| Git | любая | уже установлен |
| GitHub CLI (необязательно) | любая | `winget install GitHub.cli` |

Аккаунты: AWS (free tier), Google AI Studio (ключ Gemini: https://aistudio.google.com/apikey), GitHub.

> **Важно для Windows + OneDrive.** Папка `.terraform` с провайдером AWS весит ~700 МБ, OneDrive будет её синхронизировать
> и может блокировать файлы. Лучше держать репозиторий вне OneDrive, например `C:\dev\PlanGuard`.

## 1. AWS-доступ

1. Создайте IAM-пользователя или используйте IAM Identity Center (рекомендуется) с правами администратора **только для деплоя**.
2. `aws configure` (или `aws configure sso`), регион `eu-north-1`.
3. Проверка: `aws sts get-caller-identity`.
4. В консоли Billing включите «Receive Free Tier Usage Alerts». Проверьте условия free tier своего аккаунта:
   у аккаунтов, созданных после 15.07.2025, действует free plan с кредитами вместо классических 12 месяцев.

## 2. Тесты локально

```bash
python -m unittest discover -s tests -v
```

## 3. Remote state (один раз на аккаунт)

```bash
cd terraform/bootstrap
terraform init
terraform apply
terraform output -raw state_bucket   # planguard-tfstate-<ACCOUNT_ID>
```

## 4. Окружение dev

```bash
cd terraform
terraform init -reconfigure \
  -backend-config=environments/dev.backend.hcl \
  -backend-config="bucket=planguard-tfstate-<ACCOUNT_ID>"

export TF_VAR_alert_email="you@example.com"     # PowerShell: $env:TF_VAR_alert_email="you@example.com"
terraform plan  -var-file=environments/dev.tfvars -out=tfplan
terraform apply tfplan
```

После apply подтвердите подписку SNS в письме от AWS.

Полезные outputs:

```bash
terraform output dashboard_url
terraform output -raw api_url
terraform output github_app_settings
terraform output -raw webhook_secret
terraform output github_plan_role_arn
```

### prod

То же самое с `environments/prod.backend.hcl` и `environments/prod.tfvars` (другой state-файл).
Переключение между окружениями — всегда `terraform init -reconfigure` с нужным `*.backend.hcl`.

## 5. GitHub App (авторизация и подключение репозиториев)

PlanGuard работает как GitHub App: пользователь устанавливает его на свой аккаунт или организацию и сам выбирает
репозитории. Общих токенов и секретов в репозиториях нет.

### 5.1. Регистрация App (один раз)

GitHub → Settings → Developer settings → **GitHub Apps → New GitHub App**. Значения URL берутся из
`terraform output github_app_settings`:

| Поле | Значение |
|---|---|
| GitHub App name | `PlanGuard-<ваш ник>` (имя должно быть уникальным на GitHub) |
| Homepage URL | `homepage_url` |
| Callback URL | `callback_url` (…/auth/callback) |
| Expire user authorization tokens | ✅ |
| Request user authorization (OAuth) during installation | ❌ |
| Webhook → Active | ✅ |
| Webhook URL | `webhook_url` (…/github/webhook) |
| Webhook secret | `terraform output -raw webhook_secret` |
| Repository permissions | **Pull requests: Read & write**, **Commit statuses: Read & write**, **Contents: Read & write**, **Workflows: Read & write**, Metadata: Read-only |
| Organization permissions | Members: Read-only (чтобы определить администратора организации) |
| Subscribe to events | Installation и Installation repositories приходят всегда; дополнительные не нужны |
| Where can this GitHub App be installed? | Any account (или Only on this account для учебного стенда) |

После создания на странице App:
1. Запишите **App ID**, **Client ID** и **slug** (часть адреса `github.com/apps/<slug>`).
2. **Generate a new client secret** → скопируйте.
3. **Generate a private key** → скачается `.pem`.

### 5.2. Параметры и секреты

В `environments/dev.tfvars` (это не секреты):

```hcl
github_app_id        = "123456"
github_app_client_id = "Iv23li..."
github_app_slug      = "planguard-yourname"
```

Секреты — только в SSM, командами в своём терминале:

```bash
aws ssm put-parameter --name /planguard/dev/github_app_private_key --type SecureString --overwrite --value file://planguard.private-key.pem
aws ssm put-parameter --name /planguard/dev/github_client_secret   --type SecureString --overwrite --value "<client secret>"
aws ssm put-parameter --name /planguard/dev/gemini_api_key         --type SecureString --overwrite --value "<ключ Gemini>"
```

Затем `terraform apply -var-file=environments/dev.tfvars` ещё раз. Lambda кэширует секреты 5 минут.

### 5.3. Установка

Откройте `https://github.com/apps/<slug>/installations/new`, выберите аккаунт и репозитории. GitHub пришлёт webhook,
и репозитории появятся на дашборде. Каждый пользователь видит только свои: репозитории, к которым у него есть доступ
на GitHub через установку App, и свои ручные загрузки. Если доступ появился после входа — выйдите и войдите снова.

## 6. Подключение репозитория

**Автоматически (рекомендуется).** После установки App PlanGuard сам открывает в каждом выбранном репозитории
с Terraform PR «🛡️ Подключить PlanGuard» с готовым `.github/workflows/planguard.yml` (ветка `planguard/setup`).
PR сразу проверяется самим PlanGuard — пользователь видит отчёт о своей текущей инфраструктуре и нажимает **Merge**.
Повторно запросить PR можно на дашборде: Настройки → «Прислать PR с настройкой». Для этого App нужны права
**Contents** и **Workflows: Read & write**; после их добавления владелец установки подтверждает новые права на GitHub,
и PlanGuard проверяет все репозитории установки.

Сгенерированный workflow по умолчанию строит план с фейковыми AWS-ключами и локальным state (override-файл
создаётся только на время CI), поэтому ему не нужны ни секреты, ни доступ к облаку. Для плана по реальному AWS —
настроить креды перед шагом plan и переменную репозитория `PLANGUARD_MOCK_AWS = false`.

**Вручную** — то же самое руками:

В репозитории нужен только workflow и одна переменная — **секретов нет**:

Settings → Secrets and variables → Actions → Variables → `PLANGUARD_API_URL` = `terraform output -raw api_url`.

```yaml
# .github/workflows/planguard.yml
on: pull_request
permissions:
  contents: read
  id-token: write        # OIDC-токен, которым репозиторий подтверждает себя перед PlanGuard
jobs:
  planguard:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with: { terraform_wrapper: false }
      - run: terraform init -input=false && terraform plan -input=false -out=tfplan && terraform show -json tfplan > plan.json
      - uses: Marghoul/PlanGuard/.github/actions/planguard@main
        with:
          api-url: ${{ vars.PLANGUARD_API_URL }}
          plan-json: plan.json
```

Как это защищено: GitHub подписывает OIDC-токен, в котором указан репозиторий. Lambda проверяет подпись по JWKS
GitHub, издателя, аудиторию `planguard` и срок действия, берёт имя репозитория **из токена** и проверяет, что в нём
установлен App. Подделать чужой репозиторий нельзя, а без установки App анализ отклоняется (HTTP 403).

**Блокировка merge:** Settings → Branches → Add rule для `main` → «Require status checks to pass» → `PlanGuard`.

**Self-check собственного Terraform** (необязательно): variable `PLANGUARD_SELF_CHECK = true`, secrets
`AWS_PLAN_ROLE_ARN` (`terraform output -raw github_plan_role_arn`), `TF_STATE_BUCKET`, `ALERT_EMAIL`.

### Язык

- Дашборд: переключатель **EN / RU** в шапке (запоминается в браузере; по умолчанию — язык браузера).
- Тексты бота (комментарий в PR, статус-чек, объяснения Gemini, PR онбординга): переменная `report_language`,
  `en` (по умолчанию) или `ru`. Находки правил хранятся сразу на двух языках, поэтому дашборд показывает их на выбранном
  языке; текст Gemini — на языке отчёта.

### Чьи токены Gemini тратятся

- По умолчанию — ключ сервиса (`/planguard/<env>/gemini_api_key`) с лимитом `ai_daily_limit` вызовов в день на
  установку App и `manual_ai_daily_limit` на пользователя для ручных загрузок.
- Повторный анализ того же плана берёт объяснение из кэша (DynamoDB, 7 дней) и квоту не тратит.
- Владелец аккаунта или администратор организации может на дашборде (Настройки) указать **свой ключ Gemini**:
  он проверяется запросом к Google, хранится в SSM SecureString (`<prefix>/byok/<installation id>`) и никогда не
  возвращается в браузер. Тогда тратится квота организации, лимит сервиса не применяется.
- Если квота исчерпана, вердикт не меняется — в комментарии показываются тексты правил и пометка об этом.

## 7. Проверка

1. Откройте `dashboard_url`, нажмите «Войти через GitHub».
2. «Загрузить план» → вставьте `tests/fixtures/plan_risky.json` → скор 100/100 и вердикт «merge заблокирован».
3. Создайте PR, меняющий `demo/main.tf` (см. [demo-script.md](demo-script.md)).
4. «Настройки» → видно использование Gemini за сегодня и источник ключа.
## 8. Локальная разработка дашборда

```bash
cd src/frontend
# config.js → window.PLANGUARD_CONFIG = { apiUrl: "<api_url>", environment: "local" };
python -m http.server 8000
```

`http://localhost:8000` разрешён в CORS для dev (`extra_cors_origins`). Не коммитьте `config.js` с реальным URL.

## 9. Удаление

```bash
cd terraform
terraform destroy -var-file=environments/dev.tfvars
```

State-бакет защищён `prevent_destroy`; удаляйте его вручную, когда проект больше не нужен.

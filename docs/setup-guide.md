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
terraform output -raw hmac_secret
terraform output github_plan_role_arn
```

### prod

То же самое с `environments/prod.backend.hcl` и `environments/prod.tfvars` (другой state-файл).
Переключение между окружениями — всегда `terraform init -reconfigure` с нужным `*.backend.hcl`.

## 5. Секреты

**Gemini:** создайте ключ в Google AI Studio.

**GitHub token:** Settings → Developer settings → Fine-grained tokens → доступ к нужным репозиториям, права:
`Pull requests: Read and write`, `Commit statuses: Read and write`, `Metadata: Read`.

```bash
aws ssm put-parameter --name /planguard/dev/gemini_api_key --type SecureString --overwrite --value "<ключ>"
aws ssm put-parameter --name /planguard/dev/github_token  --type SecureString --overwrite --value "<токен>"
```

Lambda кэширует секреты 5 минут. Без ключа Gemini PlanGuard работает, но объяснения берутся из текстов правил.

## 6. Настройка GitHub-репозитория

Settings → Secrets and variables → Actions:

| Тип | Имя | Значение |
|---|---|---|
| Variable | `PLANGUARD_API_URL` | `terraform output -raw api_url` |
| Secret | `PLANGUARD_HMAC_SECRET` | `terraform output -raw hmac_secret` |
| Variable | `PLANGUARD_SELF_CHECK` | `true` (для проверки собственного Terraform) |
| Secret | `AWS_PLAN_ROLE_ARN` | `terraform output -raw github_plan_role_arn` |
| Secret | `TF_STATE_BUCKET` | `planguard-tfstate-<ACCOUNT_ID>` |
| Secret | `ALERT_EMAIL` | тот же e-mail, что в `TF_VAR_alert_email` |

**Блокировка merge:** Settings → Branches → Add rule для `main` → «Require status checks to pass» → выбрать `PlanGuard`
(появится после первого анализа) → «Require a pull request before merging».

### Подключение к другому репозиторию

```yaml
# .github/workflows/planguard.yml в любом репозитории с Terraform
on: pull_request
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
          hmac-secret: ${{ secrets.PLANGUARD_HMAC_SECRET }}
          plan-json: plan.json
```

Токен GitHub в SSM должен иметь доступ и к этому репозиторию.

## 7. Проверка

1. Откройте `dashboard_url` — пустая страница «Пока нет анализов».
2. «Загрузить план» → вставьте `tests/fixtures/plan_risky.json` → должен получиться скор 100/100 и вердикт «merge заблокирован».
3. Создайте PR, меняющий `demo/main.tf` (см. [demo-script.md](demo-script.md)).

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

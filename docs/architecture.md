# Архитектура PlanGuard

## 1. Компоненты

```mermaid
flowchart TB
  subgraph GitHub
    pr[Pull Request] --> act[Action: terraform plan → show -json → HMAC]
    status[Commit status PlanGuard<br/>required check]
    comment[Sticky-комментарий]
  end

  subgraph AWS["AWS (eu-north-1)"]
    subgraph edge[Edge]
      cf[CloudFront + OAC<br/>security headers, HTTPS]
    end
    s3site[(S3 site<br/>private)]
    api[API Gateway HTTP API<br/>throttling, CORS, access logs]
    subgraph compute[Lambda, Python 3.13 arm64]
      an[analyzer]
      hi[history]
    end
    ddb[(DynamoDB history<br/>pk/sk + GSI by_id, TTL)]
    price[(DynamoDB pricing)]
    s3plans[(S3 plans<br/>SSE, TLS-only, lifecycle)]
    ssm[(SSM SecureString)]
    cw[CloudWatch Logs / Metrics / Alarms / Dashboard]
    sns[SNS → e-mail]
    bud[AWS Budgets $1]
    subgraph vpc[VPC 10.20.0.0/16]
      sub[2 приватные подсети]
      gw[Gateway endpoints S3 + DynamoDB]
      sg[SG: no ingress, 443 egress]
    end
  end

  gemini[[Google Gemini API]]

  act -->|POST /analyze| api
  cf --> s3site
  api --> an & hi
  an --> ddb & price & s3plans & ssm
  hi --> ddb
  an -->|HTTPS| gemini
  an -->|REST| status & comment
  an & hi & api --> cw --> sns
```

| Модуль Terraform | Ресурсы |
|---|---|
| `network` | VPC, 2 приватные подсети, route table, gateway endpoints S3/DynamoDB, закрытый default SG, workload SG |
| `storage` | S3 для планов: block public access, BucketOwnerEnforced, SSE, lifecycle, deny non-TLS |
| `database` | DynamoDB `history` (single-table, GSI `by_id`, TTL, SSE) и `pricing` (+ заполнение из `pricing.json`) |
| `secrets` | SSM SecureString: `gemini_api_key`, `github_token` (плейсхолдеры), `hmac_secret` (random_password) |
| `iam` | роли analyzer и history с минимальными правами; опционально OIDC-провайдер и read-only роль для CI |
| `api` | zip-пакет, 2 Lambda, log groups, HTTP API, routes, stage с throttling и access-логами |
| `frontend` | S3 site, CloudFront + OAC, response headers policy (CSP, HSTS), загрузка файлов, `config.js` |
| `monitoring` | SNS, алармы (errors, throttles, duration, 5xx), CloudWatch dashboard, AWS Budget |

Окружения `dev` и `prod` — один корневой модуль и разные `environments/*.tfvars` + отдельные state-файлы
(`environments/*.backend.hcl`). State в S3 с версионированием и нативной блокировкой `use_lockfile` (Terraform ≥ 1.10).

## 2. Поток «PR → вердикт»

```mermaid
sequenceDiagram
  autonumber
  participant Dev as Разработчик
  participant GH as GitHub Actions
  participant API as API Gateway
  participant L as Lambda analyzer
  participant SSM as SSM
  participant G as Gemini
  participant DB as DynamoDB / S3
  participant GHA as GitHub API

  Dev->>GH: push в PR (изменения *.tf)
  GH->>GH: terraform plan -out tfplan<br/>terraform show -json tfplan
  GH->>API: POST /analyze + X-PlanGuard-Timestamp/Signature
  API->>L: event (payload v2)
  L->>SSM: GetParameters (кэш 5 мин)
  L->>L: проверка HMAC и окна ±5 мин
  L->>GHA: status = pending
  L->>L: правила → стоимость → скор → Mermaid
  L->>G: находки + конфиг ресурсов (без секретов)
  G-->>L: summary, explanation, fix (JSON schema)
  L->>DB: план без секретов в S3, запись в history
  L->>GHA: создать/обновить комментарий
  L->>GHA: status = success / failure
  L-->>GH: score, verdict, url
  GH->>GH: fail job, если verdict = block
```

Если Gemini недоступен или кончилась квота — анализ всё равно завершается: в комментарии используются тексты правил.
Если недоступен GitHub API — анализ сохраняется, а на демо используется ручная загрузка (`/analyze/manual`).

## 3. Потоки данных

```mermaid
flowchart LR
  plan[plan.json<br/>может содержать секреты] --> redact{redact_plan<br/>after_sensitive / before_sensitive}
  redact -->|resource_changes без секретов,<br/>configuration без constant_value| s3[(S3 plans, 14–30 дней)]
  plan --> rules[Правила + стоимость]
  rules --> findings[findings, score, verdict, cost, mermaid]
  findings --> ctx[ai_context: только ресурсы с находками,<br/>после редактирования, ≤1500 символов]
  ctx --> gemini[[Gemini]]
  gemini --> merge[merge: только для существующих находок]
  findings --> merge --> ddb[(DynamoDB: result_json, TTL)]
  merge --> pr[Комментарий в PR]
  ddb --> dash[Дашборд]
```

Модель данных DynamoDB (`history`):

| pk | sk | Содержимое |
|---|---|---|
| `REPO#owner/name` | `AN#2026-11-10T12:00:00Z#<id>` | сводка (score, level, verdict, cost_delta, pr, sha…) + `result_json`, `expires_at` (TTL) |
| `REPOS` | `owner/name` | последний скор, вердикт, счётчик анализов |
| GSI `by_id`: `gsi1pk = <id>` | | поиск анализа по id (KEYS_ONLY → GetItem) |

## 4. Безопасность

- **Аутентификация webhook.** `HMAC-SHA256(secret, "<timestamp>." + body)`, сравнение `hmac.compare_digest`, окно ±5 минут
  против replay. Секрет генерирует Terraform (`random_password`) и хранит в SSM SecureString.
- **Ручная загрузка** (`/analyze/manual`) не подписана, поэтому никогда не пишет в GitHub, ограничена throttling'ом
  API Gateway (5 rps, burst 10) и размером тела 5 МБ.
- **Секреты** только в SSM Parameter Store; в Terraform плейсхолдеры + `ignore_changes`, в git ничего нет.
- **Секреты из плана.** `terraform show -json` печатает sensitive-значения открытым текстом. PlanGuard маскирует всё,
  что помечено в `*_sensitive`, выбрасывает `variables`, `prior_state`, `planned_values` и `constant_value` перед
  сохранением в S3 и отправкой в Gemini. Free tier Gemini может использовать запросы для улучшения моделей — поэтому
  туда уходят только находки и замаскированный конфиг затронутых ресурсов.
- **Prompt injection.** Имена ресурсов и теги контролирует автор PR. Модель не влияет на скор и вердикт; системный
  промпт запрещает выполнять инструкции из данных; ответ принимается только по JSON-схеме и только для существующих
  находок; длины обрезаются; `@упоминания` и HTML-комментарии нейтрализуются; дашборд выводит текст через
  `textContent`, Mermaid работает в `securityLevel: strict`.
- **IAM least privilege.** analyzer: `PutItem/UpdateItem` на history, `Scan` на pricing, `PutObject` в `plans/*`,
  `GetParameters` на 3 параметра, `kms:Decrypt` только через SSM. history: только `Query/GetItem`. Без `*` в Action.
- **CI без долгоживущих ключей.** Self-check получает read-only роль через GitHub OIDC (`sub = repo:<owner>/<repo>:*`).
- **S3.** Block Public Access, BucketOwnerEnforced, SSE, политика deny при `aws:SecureTransport = false`, сайт доступен
  только через CloudFront OAC.
- **Заголовки.** CSP (скрипты только self + cdn.jsdelivr.net), HSTS, X-Frame-Options DENY, nosniff, Referrer-Policy.
- **Fork PR.** Секреты GitHub недоступны в PR из форков — action завершится с понятной ошибкой, утечки не будет.

## 5. Масштабируемость и надёжность

- Serverless: Lambda и HTTP API масштабируются автоматически; throttling защищает от всплесков и счёта.
- Анализ идемпотентен и детерминирован; повторный запуск workflow обновляет тот же комментарий (маркер).
- Внешние зависимости (Gemini, GitHub) — best effort с таймаутами; их сбой не ломает анализ.
- Таймауты выстроены под лимит API Gateway 30 c: Gemini 15 c, GitHub 8 c на запрос, Lambda 29 c, аларм на 20 c.
- Цены в DynamoDB можно править без редеплоя; при недоступности таблицы используются цены из пакета.

## Почему Lambda вне VPC

Требование «Networking» закрывает модуль `network`, но функции PlanGuard обращаются только к публичным API
(Gemini, GitHub) и к AWS-сервисам. Если поместить Lambda в приватные подсети, для выхода в интернет нужен NAT Gateway
(~$32.85/мес + трафик), а для SSM — interface endpoint (~$7.30/мес за AZ). Это сразу выводит проект из free tier.
Поэтому:

- Lambda работает в управляемой AWS-сети (это безопасно: входящих подключений нет, вызывается только API Gateway);
- VPC с приватными подсетями, закрытым default SG и бесплатными gateway endpoints подготовлена для будущих
  workload'ов (например, если анализатору понадобится доступ к приватным ресурсам) — переключение сводится к
  `vpc_config` в модуле `api` и добавлению NAT/endpoint'ов;
- сам PlanGuard ловит этот случай у других: NAT Gateway даёт находку `COST-001`.

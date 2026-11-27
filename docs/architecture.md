# Архитектура PlanGuard

## 1. Компоненты

```mermaid
flowchart TB
  subgraph GitHub
    pr[Pull Request] --> act[Action: terraform plan → show -json → OIDC-токен]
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
| `secrets` | SSM SecureString: `gemini_api_key`, `github_app_private_key`, `github_client_secret` (плейсхолдеры), `webhook_secret`, `session_secret` (random_password); ключи организаций `byok/<installation>` создаёт Lambda |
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
  GH->>GH: OIDC-токен GitHub (audience planguard)
  GH->>API: POST /analyze + Authorization: Bearer <OIDC>
  API->>L: event (payload v2)
  L->>L: подпись по JWKS GitHub, iss/aud/exp,<br/>репозиторий берётся из токена
  L->>GHA: App JWT → установка в репозитории?<br/>→ токен установки (1 ч)
  L->>SSM: ключи (кэш 5 мин)
  L->>GHA: status = pending
  L->>L: правила → стоимость → скор → Mermaid
  L->>DB: кэш объяснения? квота установки?
  L->>G: находки + конфиг ресурсов (без секретов)<br/>ключ организации или сервиса
  G-->>L: summary, explanation, fix (JSON schema)
  L->>DB: план без секретов в S3, запись в history
  L->>GHA: создать/обновить комментарий
  L->>GHA: status = success / failure
  L-->>GH: score, verdict, url
  GH->>GH: fail job, если verdict = block
```

Если Gemini недоступен или кончилась дневная квота установки — анализ всё равно завершается: в комментарии используются тексты правил и пометка о причине.
Если недоступен GitHub API — анализ сохраняется, а на демо используется ручная загрузка (`/analyze/manual`).

## 2а. Вход через GitHub и подключение репозиториев

```mermaid
sequenceDiagram
  autonumber
  participant U as Пользователь
  participant D as Дашборд (CloudFront)
  participant A as Lambda account
  participant GH as GitHub
  participant DB as DynamoDB

  U->>GH: Install PlanGuard App, выбирает репозитории
  GH->>A: webhook installation (X-Hub-Signature-256)
  A->>DB: INST#id, REPOS: private, installation_id
  A-)A: асинхронный self-invoke (ответ вебхуку < 1 с)
  A->>GH: токен установки → ветка planguard/setup,<br/>.github/workflows/planguard.yml, PR «Подключить PlanGuard»
  GH->>GH: PR сразу запускает проверку PlanGuard
  U->>D: «Войти через GitHub»
  D->>A: GET /auth/login
  A-->>U: 302 на github.com/login/oauth/authorize (state с HMAC)
  U->>GH: разрешает доступ
  GH-->>A: GET /auth/callback?code&state
  A->>GH: code → user token; /user, /user/installations, их репозитории
  A->>DB: SESSION#sha256(token): логин, репозитории, права, TTL 8 ч
  A-->>D: 302 #/login?token=… (фрагмент, сразу стирается)
  D->>A: GET /me, /repos … Authorization: Bearer token
```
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
| `REPOS` | `owner/name` | последний скор, вердикт, счётчик анализов, `private`, `installation_id`, `installed` |
| `INST#<id>` | `META` | установка GitHub App (аккаунт, тип, статус) — из вебхуков |
| `SESSION#<sha256(token)>` | `META` | сессия дашборда: логин, доступные репозитории и установки, TTL 8 ч |
| `QUOTA#inst:<id>` / `QUOTA#user:<login>` | `YYYY-MM-DD` | число вызовов Gemini за день (атомарный счётчик, TTL 2 дня) |
| `AICACHE` | `sha256(model + prompt)` | кэш объяснения Gemini, TTL 7 дней |
| GSI `by_id`: `gsi1pk = <id>` | | поиск анализа по id (KEYS_ONLY → GetItem) |

## 4. Безопасность

- **Аутентификация Action → API: OIDC вместо общих секретов.** GitHub подписывает короткоживущий JWT (RS256)
  с claim `repository`. Lambda проверяет подпись по JWKS GitHub (ротация ключей учтена), `iss`, `aud = planguard`,
  `exp`/`nbf`, и берёт репозиторий **только из токена**. Репозиторий не может выдать себя за другой.
- **Авторизация: GitHub App.** Анализ принимается, только если App установлен в репозитории
  (`GET /repos/{repo}/installation` под App JWT). Комментарии и статусы пишутся токеном установки (живёт 1 час,
  права только на выбранные репозитории) — личных токенов нет. RS256-подпись реализована на чистом Python и сверена с OpenSSL.
- **Вебхуки App** проверяются по `X-Hub-Signature-256` (HMAC-SHA256 с секретом из SSM, `compare_digest`).
- **Вход на дашборд (OAuth GitHub App).** `state` подписан HMAC и живёт 10 минут (защита от CSRF). После входа
  сервер сам запрашивает у GitHub список установок и репозиториев пользователя и кладёт его в сессию — клиенту
  не доверяем. Токен сессии — 256 бит случайности, в DynamoDB хранится только его SHA-256, TTL 8 часов;
  в браузер он приходит во фрагменте URL (не уходит на сервер) и сразу убирается из адресной строки.
- **Кто что видит: каждый — только своё.** Без входа дашборд ничего не показывает. После входа — только репозитории
  (и публичные, и приватные), к которым у пользователя есть доступ на GitHub через установки PlanGuard App, и его ручные
  загрузки. Список считает сервер при входе по данным GitHub. Для чужого анализа API отвечает 404, не подтверждая,
  что он существует; без входа — 401 с предложением войти.
- **Ключ Gemini организации (BYOK)** менять может только владелец аккаунта или администратор организации;
  ключ проверяется запросом к Google, хранится в SSM SecureString и никогда не возвращается в браузер.
- **Ручная загрузка** (`/analyze/manual`) требует входа, никогда не пишет в GitHub, ограничена throttling'ом
  API Gateway (5 rps, burst 10), размером тела 5 МБ и дневным лимитом Gemini на пользователя.
- **Секреты** только в SSM Parameter Store; в Terraform плейсхолдеры + `ignore_changes`, в git ничего нет.
- **Секреты из плана.** `terraform show -json` печатает sensitive-значения открытым текстом. PlanGuard маскирует всё,
  что помечено в `*_sensitive`, выбрасывает `variables`, `prior_state`, `planned_values` и `constant_value` перед
  сохранением в S3 и отправкой в Gemini. Free tier Gemini может использовать запросы для улучшения моделей — поэтому
  туда уходят только находки и замаскированный конфиг затронутых ресурсов.
- **Prompt injection.** Имена ресурсов и теги контролирует автор PR. Модель не влияет на скор и вердикт; системный
  промпт запрещает выполнять инструкции из данных; ответ принимается только по JSON-схеме и только для существующих
  находок; длины обрезаются; `@упоминания` и HTML-комментарии нейтрализуются; дашборд выводит текст через
  `textContent`, Mermaid работает в `securityLevel: strict`.
- **IAM least privilege — три роли.** analyzer: `Put/Update/GetItem` на history, `Scan` на pricing, `PutObject` в
  `plans/*`, `GetParameters` на 2 секрета, `GetParameter` на `byok/*`, `kms:Decrypt` только через SSM.
  history: только `Query/GetItem`. account: сессии и установки в DynamoDB, 3 своих секрета, запись только в `byok/*`.
  Без `*` в Action.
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

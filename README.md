# 🛡️ PlanGuard

**Terraform change review right in the pull request: security, reliability and cost risks,
an AI explanation with a ready fix, and blocking of dangerous merges.**

| | |
|---|---|
| Dashboard | https://dvcpha77rrkfv.cloudfront.net |
| API | https://gxvzp8qwk7.execute-api.eu-north-1.amazonaws.com |
| GitHub App | https://github.com/apps/planguard-marghoul |
| Cloud | AWS, region eu-north-1 (Stockholm), everything is created by Terraform |
| AI | Google Gemini API (`gemini-flash-latest`, fallback `gemini-flash-lite-latest`) |

> Final project for the course "Fundamentals of Cloud Technologies" (Cloud-Native AI Application Deployment).

---

## Why

In a real project `terraform plan` is hundreds of lines; people skim it, and dangerous changes
(open SSH, a deleted database, a public bucket, administrator rights) reach `apply`. Tools like Checkov
or Infracost show either security or cost, as separate reports.

On every PR PlanGuard gives **one clear "can this be applied" verdict**:

```
🛡️ PlanGuard — ⚠️ Risk: high (41/100) — ⛔ merge blocked
🔴 SEC-001  aws_security_group.web  Port 22 (SSH) is open to 0.0.0.0/0
🟡 SEC-003  aws_s3_bucket.reports   Bucket is created without explicit encryption
Expected cost: +$18.83/mo
```

## Highlights

- **Deterministic core.** 13 rules over the plan JSON (SEC/REL/COST) and a cost estimate from a price table.
  The 0–100 score and the verdict are computed by rules, not by AI: the same plan always gives the same result.
- **AI only explains.** Gemini receives the risks already found (with plan secrets removed) and returns a
  plain-language explanation and a corrected HCL snippet. If it does not answer, the verdict does not change.
- **GitHub App and one-click onboarding.** Install the App → the bot opens a PR with a ready workflow →
  click Merge. No secrets in the repository: requests are authenticated with a GitHub OIDC token.
- **`PlanGuard` comment and status check** on every PR; a high risk blocks the merge.
- **Dashboard:** GitHub sign-in, everyone sees only their own repositories; score trend, analysis, change
  map, cost; EN/RU, light and dark themes.
- **AI cost control:** a daily limit per installation, cache of repeated explanations, the organisation's
  own Gemini key (BYOK).

## How it works

```mermaid
flowchart LR
  dev([Developer]) -->|PR with .tf| gha[GitHub Actions<br/>terraform plan → show -json]
  gha -->|POST /analyze<br/>GitHub OIDC token| api[API Gateway<br/>HTTP API]
  user([Browser]) -->|HTTPS| cf[CloudFront] --> site[(S3: dashboard)]
  user -->|/repos /history /analysis /me| api
  api --> an[Lambda analyzer<br/>rules · cost · score]
  api --> hi[Lambda history]
  api --> ac[Lambda account<br/>sign-in · webhooks · settings]
  an -->|explanation| gem[[Gemini API]]
  an -->|comment + status| gh[[GitHub API<br/>App installation token]]
  ac -->|setup PR| gh
  an & hi & ac --> ddb[(DynamoDB<br/>history, sessions, quotas, cache)]
  an --> s3[(S3: plans without secrets)]
  an & ac --> ssm[(SSM Parameter Store<br/>secrets)]
  an & hi & ac --> cw[CloudWatch → SNS → e-mail]
```

1. A PR changes `.tf` → the workflow runs `terraform plan` and `terraform show -json`.
2. The Action gets a short-lived **OIDC token** from GitHub and sends the plan to `POST /analyze`.
3. Lambda verifies the token signature, takes the repository name **from the token** and checks that
   the PlanGuard App is installed in it.
4. Rules find the risks; cost, score and verdict are computed, and a change graph is built.
5. Gemini explains the findings: first the cache, then the organisation's key or the service quota.
6. The result is saved to DynamoDB (the plan goes to S3 without secrets); the PR gets a comment and a
   `PlanGuard` status check (red with the `block` verdict).

Details: [docs/architecture.md](docs/architecture.md), rules: [docs/rules.md](docs/rules.md).

## Connect your repository (users)

1. Install the App: https://github.com/apps/planguard-marghoul/installations/new and choose repositories.
2. Within a minute every repository with Terraform gets a PR **"🛡️ Set up PlanGuard"** from the bot —
   it already contains a report on the current infrastructure. Click **Merge**.
3. Done: every PR that changes `.tf` is checked automatically.
4. History and charts: https://dvcpha77rrkfv.cloudfront.net → "Sign in with GitHub".

By default the workflow builds the plan with fake AWS keys and a local state (the cloud is not touched).
For a plan against real AWS, configure credentials and set the repository variable `PLANGUARD_MOCK_AWS = false`.

## Deploy PlanGuard from scratch (administrators)

You need: an AWS account, Terraform ≥ 1.10, AWS CLI v2, Python ≥ 3.11, a Gemini key and a GitHub account.
Full step-by-step guide: [docs/setup-guide.md](docs/setup-guide.md). In short:

```bash
# 1. Tests (no dependencies; install boto3 to also run the 5 DynamoDB session tests)
python -m unittest discover -s tests -v

# 2. Bucket for the remote state (once per account)
cd terraform/bootstrap && terraform init && terraform apply

# 3. dev environment
cd .. && terraform init -backend-config=environments/dev.backend.hcl -backend-config="bucket=planguard-tfstate-<ACCOUNT_ID>"
terraform apply -var-file=environments/dev.tfvars          # TF_VAR_alert_email=<alert e-mail>

# 4. Register the GitHub App (URLs: terraform output github_app_settings),
#    put github_app_id / client_id / slug into environments/dev.tfvars and run terraform apply again

# 5. Secrets — only in SSM, with your own commands
aws ssm put-parameter --name /planguard/dev/gemini_api_key         --type SecureString --overwrite --value "<key>"
aws ssm put-parameter --name /planguard/dev/github_app_private_key --type SecureString --overwrite --value file://app.pem
aws ssm put-parameter --name /planguard/dev/github_client_secret   --type SecureString --overwrite --value "<secret>"
```

## Repository structure

```
terraform/                  infrastructure: root module + 8 modules
  modules/                  network, storage, database, secrets, iam, api, frontend, monitoring
  environments/             dev.tfvars, prod.tfvars, *.backend.hcl (state in S3 with locking)
  bootstrap/                bucket for the remote state
src/backend/planguard/      code of the three Lambdas (Python 3.13, stdlib + boto3 only)
  rules.py cost.py scoring.py engine.py diagram.py   deterministic core
  ai.py ai_budget.py        Gemini: prompt, retries, fallback model, limits, cache
  oidc.py jwt_rsa.py auth.py github.py onboarding.py webhooks.py   authorisation and GitHub App
src/frontend/               dashboard: HTML + CSS + JS module without a build step
.github/workflows/          demo, self-check, tests, benchmark
.github/actions/planguard/  composite action for other repositories
demo/                       demo infrastructure (plan only, fake keys)
tests/                      68 unit tests (rules, scoring, JWT/OIDC, access, webhooks, AI budget, onboarding)
tools/ai_eval.py            evaluation of Gemini answers (25 scenarios, two reviewers)
docs/                       architecture, setup, operations, rules, demo script
```

## Security (summary)

- Secrets only in SSM Parameter Store (SecureString); no keys or `terraform.tfstate` in git.
- Action → API: GitHub OIDC token (RS256, signature checked via JWKS, `iss`/`aud`/`exp`), the repository comes from the token.
- Comments are written with an App installation token (1 hour, selected repositories only); no personal tokens.
- Three Lambdas with separate least-privilege IAM roles; no `*` in Actions.
- Plan secrets (`*_sensitive`) are removed before storage and before sending to Gemini; the model's answer
  is accepted only by JSON schema and only for existing findings (prompt injection protection).
- Dashboard: CSP `script-src 'self'`, HSTS, GitHub OAuth sign-in with an HMAC-protected state, sessions stored as SHA-256.

## Cost

Everything fits into the free tier: a month of the dev environment cost **$0.00**
(AWS Budgets, forecast $0.003; budget alert at $1). No NAT Gateway, no interface endpoints, DynamoDB in
PROVISIONED 5/5 mode. Details: [docs/operations.md](docs/operations.md).

## Documentation

| Document | About |
|---|---|
| [docs/architecture.md](docs/architecture.md) | components, flows, sequence, security |
| [docs/setup-guide.md](docs/setup-guide.md) | deployment from an empty account to a working URL |
| [docs/operations.md](docs/operations.md) | cost, monitoring, common problems |
| [docs/rules.md](docs/rules.md) | rule catalogue and score formula |
| [docs/demo-script.md](docs/demo-script.md) | 10-minute demo script |

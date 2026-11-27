"""Onboarding pull request: after the App is installed, PlanGuard proposes its own workflow.

For every newly connected repository that contains Terraform and has no
PlanGuard workflow yet, the App (with its installation token) creates the
branch `planguard/setup`, commits `.github/workflows/planguard.yml` and opens
a pull request. The user only has to press "Merge". Because the PR touches
the workflow file, the check runs on the onboarding PR itself, so the very
first thing the user sees is a PlanGuard report of their current Terraform.

The pure part (directory detection, workflow and PR text) has no network calls.
"""
from __future__ import annotations

import base64
import json
import logging
import posixpath
import urllib.error

log = logging.getLogger(__name__)

WORKFLOW_PATH = ".github/workflows/planguard.yml"
BRANCH = "planguard/setup"
MAX_DIRS = 5
MAX_REPOS_PER_JOB = 20
SKIP_PARTS = {".terraform", "node_modules", "vendor", ".git", "test", "tests", "examples", "example", "fixtures"}


# --------------------------------------------------------------------------- pure helpers

def detect_terraform_dirs(paths: list[str], limit: int = MAX_DIRS) -> list[str]:
    """Root modules to plan: directories with *.tf files, excluding reusable modules and test code.

    `paths` are repository file paths (from the git tree). "." means the repository root.
    """
    dirs: set[str] = set()
    for path in paths:
        if not path.endswith(".tf"):
            continue
        directory = posixpath.dirname(path) or "."
        parts = set(directory.split("/"))
        if parts & SKIP_PARTS or "modules" in parts:
            continue
        dirs.add(directory)
    # Shallow directories first (root modules are usually near the top), then alphabetically.
    return sorted(dirs, key=lambda d: (0 if d == "." else d.count("/") + 1, d))[:limit]


def has_planguard_workflow(paths: list[str]) -> bool:
    """Any workflow whose file name mentions PlanGuard counts as "already set up"."""
    return any(
        p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml"))
        and "planguard" in posixpath.basename(p).lower()
        for p in paths
    )


def render_workflow(dirs: list[str], api_url: str) -> str:
    matrix = json.dumps(dirs)
    return WORKFLOW_TEMPLATE.replace("__DIRS__", matrix).replace("__API__", api_url.rstrip("/"))


def render_pr_body(dirs: list[str], dashboard_url: str, lang: str = "en") -> str:
    dir_list = "\n".join(f"- `{d}`" for d in dirs)
    label = "История и диаграммы" if lang == "ru" else "History and diagrams"
    dashboard = f"\n\n{label}: {dashboard_url}" if dashboard_url else ""
    template = PR_BODY_TEMPLATE_RU if lang == "ru" else PR_BODY_TEMPLATE_EN
    return template.format(dirs=dir_list, dashboard=dashboard)


# --------------------------------------------------------------------------- GitHub operations

def _exists(client, path: str) -> bool:
    try:
        client.request("GET", path)
        return True
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise


def onboard_repo(client, repo: str, api_url: str, dashboard_url: str, lang: str = "en") -> dict:
    """Open the onboarding PR in one repository. Idempotent: safe to repeat for webhook retries."""
    info = client.request("GET", f"/repos/{repo}")
    if info.get("archived"):
        return {"repo": repo, "status": "skipped", "reason": "archived"}
    default = info.get("default_branch") or "main"

    if _exists(client, f"/repos/{repo}/contents/{WORKFLOW_PATH}?ref={default}"):
        return {"repo": repo, "status": "skipped", "reason": "workflow already exists"}
    if _exists(client, f"/repos/{repo}/git/ref/heads/{BRANCH}"):
        return {"repo": repo, "status": "skipped", "reason": "setup branch already exists"}

    tree = client.request("GET", f"/repos/{repo}/git/trees/{default}?recursive=1")
    paths = [item["path"] for item in tree.get("tree") or [] if item.get("type") == "blob"]
    if has_planguard_workflow(paths):
        return {"repo": repo, "status": "skipped", "reason": "workflow already exists"}
    dirs = detect_terraform_dirs(paths)
    if not dirs:
        return {"repo": repo, "status": "skipped", "reason": "no Terraform files"}

    base_sha = client.request("GET", f"/repos/{repo}/git/ref/heads/{default}")["object"]["sha"]
    client.request("POST", f"/repos/{repo}/git/refs", {"ref": f"refs/heads/{BRANCH}", "sha": base_sha})
    client.request("PUT", f"/repos/{repo}/contents/{WORKFLOW_PATH}", {
        "message": "ci: add PlanGuard Terraform review",
        "content": base64.b64encode(render_workflow(dirs, api_url).encode("utf-8")).decode("ascii"),
        "branch": BRANCH,
    })
    pr = client.request("POST", f"/repos/{repo}/pulls", {
        "title": PR_TITLE.get(lang, PR_TITLE["en"]),
        "head": BRANCH, "base": default,
        "body": render_pr_body(dirs, dashboard_url, lang),
        "maintainer_can_modify": True,
    })
    return {"repo": repo, "status": "opened", "pr_url": pr.get("html_url", ""), "dirs": dirs}


def run_job(client, repos: list[str], api_url: str, dashboard_url: str, lang: str = "en") -> list[dict]:
    results = []
    for repo in repos[:MAX_REPOS_PER_JOB]:
        try:
            result = onboard_repo(client, repo, api_url, dashboard_url, lang)
        except urllib.error.HTTPError as exc:
            reason = "no permission (App needs Contents and Workflows: write)" if exc.code in (403, 404) else f"HTTP {exc.code}"
            result = {"repo": repo, "status": "error", "reason": reason}
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as exc:
            result = {"repo": repo, "status": "error", "reason": str(exc)[:200]}
        log.info("onboarding %s", json.dumps(result, ensure_ascii=False))
        results.append(result)
    return results


# --------------------------------------------------------------------------- templates

WORKFLOW_TEMPLATE = r"""# PlanGuard: risk review of Terraform changes in every pull request.
# Added automatically by the PlanGuard GitHub App. Safe to edit.
#
# Out of the box `terraform plan` runs with MOCK AWS credentials and local state,
# so nothing in your cloud is read or changed and no secrets are needed.
# To plan against real AWS: configure credentials before the plan step
# (e.g. aws-actions/configure-aws-credentials with OIDC) and set the
# repository variable PLANGUARD_MOCK_AWS = false.
name: PlanGuard

on:
  pull_request:
    paths:
      - "**/*.tf"
      - "**/*.tfvars"
      - ".github/workflows/planguard.yml"

permissions:
  contents: read
  id-token: write # short-lived OIDC token proves to PlanGuard which repository is calling

jobs:
  plan:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        dir: __DIRS__
    defaults:
      run:
        working-directory: ${{ matrix.dir }}
    env:
      PLANGUARD_API: __API__
      TF_INPUT: "0"
      AWS_REGION: us-east-1 # used only when the project does not set a region itself
    steps:
      - uses: actions/checkout@v4

      - uses: hashicorp/setup-terraform@v3
        with:
          terraform_wrapper: false

      - name: Mock AWS for plan-only runs
        if: vars.PLANGUARD_MOCK_AWS != 'false'
        run: |
          mock='provider "aws" {
            access_key                  = "mock-access-key"
            secret_key                  = "mock-secret-key"
            skip_credentials_validation = true
            skip_requesting_account_id  = true
            skip_metadata_api_check     = true
          }'
          if grep -qs 'provider "aws"' *.tf; then
            printf '%s\n' "$mock" > zz_planguard_override.tf
          else
            printf '%s\n' "$mock" > zz_planguard_mock.tf
          fi
          if grep -qs 'backend "' *.tf; then
            printf 'terraform {\n  backend "local" {}\n}\n' >> zz_planguard_override.tf
          fi

      - name: terraform plan
        run: |
          terraform init -input=false
          terraform plan -input=false -refresh=false -lock=false -out=tfplan
          terraform show -json tfplan > plan.json

      - name: PlanGuard
        env:
          SHA: ${{ github.event.pull_request.head.sha }}
          WORKDIR: ${{ matrix.dir }}
        run: |
          set -euo pipefail
          oidc="$(curl -sS --fail -H "Authorization: Bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" \
            "${ACTIONS_ID_TOKEN_REQUEST_URL}&audience=planguard" | jq -r .value)"
          echo "::add-mask::$oidc"
          jq -c -n --arg sha "$SHA" --arg workdir "$WORKDIR" --slurpfile plan plan.json \
            '{sha: $sha, workdir: $workdir, plan: $plan[0]}' > body.json
          code="$(curl -sS -o resp.json -w '%{http_code}' --max-time 60 -X POST "$PLANGUARD_API/analyze" \
            -H 'Content-Type: application/json' -H "Authorization: Bearer $oidc" --data-binary @body.json)"
          if [ "$code" != "200" ]; then
            echo "::error::PlanGuard API returned HTTP $code: $(cat resp.json)"
            exit 1
          fi
          {
            echo "### 🛡️ PlanGuard ($WORKDIR): $(jq -r .headline resp.json)"
            echo "- Verdict: **$(jq -r .verdict resp.json)**, findings: $(jq -r .findings resp.json)"
            echo "- [Open in dashboard]($(jq -r .url resp.json))"
          } >> "$GITHUB_STEP_SUMMARY"
          if [ "$(jq -r .verdict resp.json)" = "block" ]; then
            echo "::error::PlanGuard blocked this change: $(jq -r .url resp.json)"
            exit 1
          fi
"""

PR_TITLE = {"en": "🛡️ Set up PlanGuard: Terraform review in every PR",
            "ru": "🛡️ Подключить PlanGuard: проверка Terraform в каждом PR"}

PR_BODY_TEMPLATE_EN = """### 🛡️ PlanGuard is connected to this repository

This PR adds `.github/workflows/planguard.yml`. After merge every pull request that changes Terraform is checked
automatically: security, reliability and cost risks, a plain-language explanation and fix from AI,
a PR comment and the `PlanGuard` status check.

**Terraform directories found:**
{dirs}

**What to do:** nothing — review the PlanGuard report below and press **Merge**.
No secrets or keys are needed: the repository proves its identity with a one-time GitHub OIDC token.

**Default mode:** `terraform plan` runs with mock AWS credentials and an empty local state, so nothing in your cloud
is read or changed and every resource shows up as "create". If the plan fails:
- variables without defaults → add them to `terraform.tfvars` or as `env: TF_VAR_<name>` in the workflow;
- AWS `data` sources need real access → configure credentials and set the repository variable `PLANGUARD_MOCK_AWS = false`.

**Block merges on high risk:** Settings → Branches → rule for the default branch → Require status checks → `PlanGuard`.{dashboard}

<sub>Opened by the PlanGuard GitHub App. Not needed? Close it and delete the `planguard/setup` branch; the bot will only propose setup again if you request it in the dashboard settings.</sub>
"""

PR_BODY_TEMPLATE_RU = """### 🛡️ PlanGuard подключён к репозиторию

Этот PR добавляет `.github/workflows/planguard.yml`. После merge каждый pull request с изменениями Terraform
будет автоматически проверяться: риски безопасности, надёжности и стоимости, объяснение и исправление от ИИ,
комментарий в PR и статус-чек `PlanGuard`.

**Найденные Terraform-директории:**
{dirs}

**Что нужно сделать:** ничего — проверьте отчёт PlanGuard ниже и нажмите **Merge**.
Секреты и ключи не нужны: репозиторий подтверждает себя одноразовым OIDC-токеном GitHub.

**Как это работает по умолчанию:** `terraform plan` выполняется с фейковыми AWS-ключами и пустым локальным state,
поэтому ничего в облаке не читается и не меняется, а в плане все ресурсы — «создать». Если план не строится:
- переменные без значений по умолчанию → добавьте их в `terraform.tfvars` или `env: TF_VAR_<имя>` в workflow;
- `data`-источники AWS требуют реального доступа → настройте креды и переменную репозитория `PLANGUARD_MOCK_AWS = false`.

**Блокировка merge:** Settings → Branches → правило для основной ветки → Require status checks → `PlanGuard`.{dashboard}

<sub>PR создан GitHub App PlanGuard. Не нужен — закройте его и удалите ветку `planguard/setup`; повторно бот предложит настройку, только если вы запросите её в настройках дашборда.</sub>
"""

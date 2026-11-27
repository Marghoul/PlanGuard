"""All user-facing backend text in English and Russian.

Rules store finding texts in both languages (`texts`), so the dashboard can switch
language without re-running the analysis. The PR comment, commit status, Gemini
answers and the onboarding PR use the report language (REPORT_LANGUAGE, default en).
"""
from __future__ import annotations

LANGUAGES = ("en", "ru")
DEFAULT = "en"


def norm(lang: str | None) -> str:
    return lang if lang in LANGUAGES else DEFAULT


# --------------------------------------------------------------------------- rule texts: key -> lang -> (title, message)

RULES: dict[str, dict[str, tuple[str, str]]] = {
    "SEC-001.all": {
        "en": ("All ports are open to the internet",
               "`{address}` allows inbound traffic on every port from {src}. Any service behind this "
               "security group becomes reachable from the internet."),
        "ru": ("Все порты открыты в интернет",
               "`{address}` разрешает входящий трафик на все порты с {src}. Любой сервис за этой группой "
               "становится доступен из интернета."),
    },
    "SEC-001.admin": {
        "en": ("Port {port} ({service}) is open to {src}",
               "`{address}` opens {service} (port {port}) to {src}. Bots scan such ports around the clock and "
               "brute-force passwords. Restrict the source to your VPN/office address or use AWS SSM Session Manager."),
        "ru": ("Порт {port} ({service}) открыт для {src}",
               "`{address}` открывает {service} (порт {port}) для {src}. Такие порты постоянно сканируют боты и "
               "перебирают пароли. Ограничьте источник адресом VPN/офиса или используйте AWS SSM Session Manager."),
    },
    "SEC-007": {
        "en": ("Port {ports} is open to {src}",
               "`{address}` opens port(s) {ports} to the whole internet. Unless this is a public web service, "
               "restrict the source."),
        "ru": ("Порт {ports} открыт для {src}",
               "`{address}` открывает порт(ы) {ports} для всего интернета. Если это не публичный веб-сервис, "
               "ограничьте источник."),
    },
    "SEC-002.pab": {
        "en": ("S3 public access block is disabled",
               "`{address}` turns off: {flags}. The bucket can become public through an ACL or a bucket policy."),
        "ru": ("Отключена блокировка публичного доступа S3",
               "В `{address}` выключены флаги: {flags}. Бакет может стать публичным через ACL или политику."),
    },
    "SEC-002.acl": {
        "en": ("Public ACL `{acl}`", "`{address}` grants the `{acl}` ACL: the bucket contents are readable by outsiders."),
        "ru": ("Публичный ACL `{acl}`", "`{address}` выдаёт ACL `{acl}`: содержимое бакета доступно посторонним."),
    },
    "SEC-002.policy": {
        "en": ('Bucket policy allows Principal "*"',
               "`{address}` allows {actions} to anyone on the internet without conditions. To serve a website, "
               "use CloudFront OAC instead of a public bucket."),
        "ru": ('Политика бакета открыта для Principal "*"',
               "`{address}` разрешает {actions} любому пользователю интернета без условий. Для сайта используйте "
               "CloudFront OAC вместо публичного бакета."),
    },
    "SEC-003": {
        "en": ("Bucket `{label}` is created without explicit encryption",
               "There is no aws_s3_bucket_server_side_encryption_configuration for `{address}`. AWS applies SSE-S3 "
               "by default, but explicit configuration (KMS, bucket key) is required by most security policies and audits."),
        "ru": ("Бакет `{label}` создаётся без явного шифрования",
               "Для `{address}` нет ресурса aws_s3_bucket_server_side_encryption_configuration. AWS по умолчанию "
               "включает SSE-S3, но явная настройка (KMS, bucket key) — требование большинства политик безопасности и аудита."),
    },
    "SEC-004.db": {
        "en": ("Database without encryption",
               "`{address}` is created with storage_encrypted = false. Encryption can only be turned on later by "
               "restoring from a snapshot into a new database."),
        "ru": ("База данных без шифрования",
               "`{address}` создаётся с storage_encrypted = false. Включить шифрование потом можно только через "
               "снапшот и пересоздание базы."),
    },
    "SEC-004.ebs": {
        "en": ("EBS volume without encryption", "`{address}` is created without encryption."),
        "ru": ("EBS-диск без шифрования", "`{address}` создаётся без шифрования."),
    },
    "SEC-005.admin": {
        "en": ("IAM policy grants full access (*:*)",
               '`{address}` allows Action "*" on Resource "*" — administrator rights for the whole account. '
               "If this role leaks, the entire AWS account is compromised."),
        "ru": ("IAM-политика даёт полный доступ (*:*)",
               '`{address}` разрешает Action "*" на Resource "*" — это права администратора аккаунта. '
               "Утечка такой роли означает компрометацию всего AWS-аккаунта."),
    },
    "SEC-005.broad": {
        "en": ("Broad permissions {actions} on all resources",
               '`{address}` grants {actions} on Resource "*". List specific actions and resource ARNs (least privilege).'),
        "ru": ("Широкие права {actions} на все ресурсы",
               '`{address}` выдаёт {actions} на Resource "*". Перечислите конкретные действия и ARN ресурсов '
               "(least privilege)."),
    },
    "SEC-005.attach": {
        "en": ("AdministratorAccess policy is attached",
               "`{address}` attaches AdministratorAccess. Create a policy with only the permissions that are needed."),
        "ru": ("Подключена политика AdministratorAccess",
               "`{address}` подключает AdministratorAccess. Создайте политику с минимально необходимыми правами."),
    },
    "SEC-006": {
        "en": ("Database is reachable from the internet",
               "`{address}` has publicly_accessible = true. The database gets a public address; keep it in private "
               "subnets and connect through the application or a bastion."),
        "ru": ("База данных доступна из интернета",
               "`{address}` имеет publicly_accessible = true. База получает публичный адрес; держите её в приватных "
               "подсетях и подключайтесь через приложение или бастион."),
    },
    "REL-001": {
        "en": ("Resource with data will be destroyed",
               "`{address}` will be destroyed together with its data. Make sure this is intended and that a fresh "
               "backup or snapshot exists."),
        "ru": ("Удаление ресурса с данными",
               "`{address}` будет удалён вместе с данными. Убедитесь, что это намеренно и есть свежий бэкап/снапшот."),
    },
    "REL-002": {
        "en": ("Resource with data will be re-created",
               "`{address}` will be destroyed and created again (replace); its data will be lost."),
        "ru": ("Ресурс с данными будет пересоздан",
               "`{address}` будет удалён и создан заново (replace), данные будут потеряны."),
    },
    "REL-002.paths": {
        "en": ("Resource with data will be re-created",
               "`{address}` will be destroyed and created again (replace); its data will be lost. "
               "Caused by changes to: {paths}."),
        "ru": ("Ресурс с данными будет пересоздан",
               "`{address}` будет удалён и создан заново (replace), данные будут потеряны. "
               "Причина — изменение атрибутов: {paths}."),
    },
    "REL-003": {
        "en": ("Automated backups are disabled",
               "`{address}` has backup_retention_period = 0: point-in-time recovery is impossible."),
        "ru": ("Автоматические бэкапы отключены",
               "У `{address}` backup_retention_period = 0: point-in-time восстановление невозможно."),
    },
    "REL-004.db": {
        "en": ("No deletion protection and no final snapshot", "`{address}` can be deleted without a final snapshot."),
        "ru": ("Нет защиты от удаления и финального снапшота", "`{address}` можно удалить без финального снапшота."),
    },
    "REL-004.pitr": {
        "en": ("Point-in-time recovery is not enabled",
               "PITR is not enabled for `{address}` — accidentally deleted items cannot be restored."),
        "ru": ("Не включён point-in-time recovery",
               "Для `{address}` не включён PITR — случайно удалённые записи не восстановить."),
    },
    "COST-001": {
        "en": ("Expensive resource: ~${price}/mo",
               "`{address}` ({type}) will cost about ${price} per month. Check whether it is needed in this "
               "environment or pick a cheaper option (e.g. VPC gateway endpoints instead of a NAT Gateway, t4g instead of t3)."),
        "ru": ("Дорогой ресурс: ~${price}/мес",
               "`{address}` ({type}) обойдётся примерно в ${price} в месяц. Проверьте, нужен ли он в этом окружении, "
               "или выберите более дешёвый вариант (например, VPC gateway endpoints вместо NAT Gateway, t4g вместо t3)."),
    },
    "COST-002": {
        "en": ("Monthly cost grows by ${delta}", "In total this change adds about ${delta} per month to the AWS bill."),
        "ru": ("Стоимость растёт на ${delta}/мес", "Суммарно изменение добавит около ${delta} в месяц к счёту AWS."),
    },
}


def rule_texts(key: str, **params) -> dict[str, dict[str, str]]:
    out = {}
    for lang, (title, message) in RULES[key].items():
        out[lang] = {"title": title.format(**params), "message": message.format(**params)}
    return out


# --------------------------------------------------------------------------- everything else: key -> lang -> text

TEXT: dict[str, dict[str, str]] = {
    "level.low": {"en": "low", "ru": "низкий"},
    "level.medium": {"en": "medium", "ru": "средний"},
    "level.high": {"en": "high", "ru": "высокий"},
    "level.critical": {"en": "critical", "ru": "критический"},
    "verdict.block": {"en": "⛔ merge blocked", "ru": "⛔ merge заблокирован"},
    "verdict.warn": {"en": "⚠️ apply with caution", "ru": "⚠️ можно применять с осторожностью"},
    "verdict.pass": {"en": "✅ safe to apply", "ru": "✅ можно применять"},
    "headline": {"en": "Risk: {level} ({score}/100)", "ru": "Риск: {level} ({score}/100)"},
    "per_month": {"en": "/mo", "ru": "/мес"},
    "cost_label": {"en": "Expected cost", "ru": "Ожидаемая стоимость"},
    "changes_label": {"en": "Changes", "ru": "Изменения"},
    "changes": {"en": "+{create} to create, ~{update} to change, ±{replace} to replace, −{delete} to destroy",
                "ru": "+{create} создать, ~{update} изменить, ±{replace} пересоздать, −{delete} удалить"},
    "table_header": {"en": "| | Rule | Resource | Issue |", "ru": "| | Правило | Ресурс | Проблема |"},
    "details": {"en": "Explanations and suggested fixes", "ru": "Объяснения и предложения исправлений"},
    "no_findings": {"en": "No risks found. 🎉", "ru": "Рисков не найдено. 🎉"},
    "cost_details": {"en": "Cost by resource", "ru": "Стоимость по ресурсам"},
    "cost_header": {"en": "| Resource | Action | Δ $/mo |", "ru": "| Ресурс | Действие | Δ $/мес |"},
    "cost_note": {"en": "Estimate at us-east-1 on-demand prices (730 h/month); usage-based services are not included.",
                  "ru": "Оценка по on-demand ценам us-east-1 (730 ч/мес); usage-based сервисы не учтены."},
    "open_dashboard": {"en": "Open in dashboard", "ru": "Открыть в дашборде"},
    "rules_footer": {"en": "risks found by deterministic rules", "ru": "риски найдены детерминированными правилами"},
    "ai_footer": {"en": "explanations: {model}", "ru": "объяснения: {model}"},
    "status": {"en": "Risk {score}/100 ({level}), {findings} findings, {cost}",
               "ru": "Риск {score}/100 ({level}), {findings} находок, {cost}"},
    "status_pending": {"en": "PlanGuard is analysing the plan…", "ru": "PlanGuard анализирует план…"},
    "status_invalid": {"en": "Invalid plan: {error}", "ru": "Некорректный план: {error}"},
    "no_changes": {"en": "No changes", "ru": "Нет изменений"},
    "diagram_too_big": {"en": "Diagram is too large", "ru": "Диаграмма слишком большая"},
    "ai.service": {"en": "Gemini (service quota)", "ru": "Gemini (квота сервиса)"},
    "ai.byok": {"en": "Gemini (organisation key)", "ru": "Gemini (ключ организации)"},
    "ai.cache": {"en": "Gemini (cached)", "ru": "Gemini (из кэша)"},
    "ai.quota": {"en": "daily Gemini limit reached — rule texts shown",
                 "ru": "дневной лимит объяснений Gemini исчерпан — показаны тексты правил"},
    "ai.disabled": {"en": "Gemini is not configured — rule texts shown", "ru": "Gemini не настроен — показаны тексты правил"},
    "ai.error": {"en": "Gemini did not answer — rule texts shown", "ru": "Gemini не ответил — показаны тексты правил"},
    "ai.none": {"en": "", "ru": ""},
    "ai.language": {"en": "English", "ru": "Russian"},
}


def t(key: str, lang: str = DEFAULT, **params) -> str:
    entry = TEXT[key]
    return entry.get(norm(lang), entry[DEFAULT]).format(**params)

// PlanGuard dashboard: plain ES module, no build step.
// All dynamic text goes through textContent; only our own static SVG icon paths are inserted as markup.

const CONFIG = window.PLANGUARD_CONFIG || { apiUrl: "", environment: "local" };
const API = (CONFIG.apiUrl || "").replace(/\/$/, "");
const app = document.getElementById("app");
const SEVERITIES = ["critical", "high", "medium", "low"];

// ------------------------------------------------------------------ i18n

const I18N = {
  en: {
    "nav.repos": "Repositories", "nav.upload": "Upload plan", "nav.settings": "Settings",
    "footer": "Risks are found by deterministic rules; AI (Gemini) only explains them.",
    "auth.login": "Sign in with GitHub", "auth.logout": "Sign out", "auth.settings": "Settings",
    "theme.light": "Light theme", "theme.system": "System theme", "theme.dark": "Dark theme",
    "level.low": "low", "level.medium": "medium", "level.high": "high", "level.critical": "critical",
    "sev.critical": "Critical", "sev.high": "High", "sev.medium": "Medium", "sev.low": "Low", "sev.all": "All",
    "verdict.pass": "safe to apply", "verdict.warn": "apply with caution", "verdict.block": "merge blocked",
    "action.create": "create", "action.update": "change", "action.replace": "replace", "action.delete": "destroy",
    "ai.service": "service quota", "ai.byok": "your organisation's key",
    "ai.cache": "cached — Gemini was not called again",
    "ai.quota": "daily Gemini limit reached — rule texts shown",
    "ai.disabled": "Gemini is not configured — rule texts shown", "ai.error": "Gemini did not answer — rule texts shown",
    "per_month": "/mo", "loading": "Loading…", "error": "Something went wrong", "retry": "Try again",
    "api_missing": "API is not configured: config.js has no apiUrl (local mode).",
    "home.title": "Terraform change risks",
    "home.lead": "Every pull request with Terraform is checked by security, reliability and cost rules. This is the history of your repositories.",
    "home.signed_in": (login, n) => `Signed in as ${login}. You see only your own data: ${n} repositories your GitHub account can access through the PlanGuard App, and your manual uploads.`,
    "home.connect": "Connect repositories",
    "home.welcome_title": "Every user sees only their own repositories",
    "home.welcome_text": "Sign in with GitHub to see the risk history of your repositories, or install the PlanGuard App to start checking pull requests.",
    "home.install": "Install the PlanGuard App",
    "home.empty_title": "No analyses yet",
    "home.empty_text": "Open a pull request that changes Terraform in a connected repository, or upload a plan manually.",
    "home.empty_upload": "Upload a plan",
    "kpi.repos": "Repositories", "kpi.blocked": "Blocked now", "kpi.avg": "Average risk", "kpi.cost": "Cost Δ, latest",
    "kpi.blocked_sub": (n) => `of ${n} with analyses`, "kpi.avg_sub": "latest score per repository", "kpi.cost_sub": "sum over repositories",
    "kpi.analyses": "Analyses", "kpi.latest": "Latest risk", "kpi.blocks": "Blocked PRs", "kpi.change": "Change since first",
    "repo.private": "Private repository", "repo.app_off": "App disconnected", "repo.setup_pr": "Setup PR", "repo.no_analyses": "no analyses yet",
    "th.repo": "Repository", "th.last_risk": "Latest risk", "th.verdict": "Verdict", "th.cost": "Cost", "th.analyses": "Analyses",
    "th.updated": "Updated", "th.when": "When", "th.risk": "Risk", "th.findings": "Findings",
    "th.resource": "Resource", "th.action": "Action", "th.before": "Before", "th.after": "After", "th.delta": "Δ $/mo",
    "trend.title": "Risk score trend", "trend.aria": "Risk score of each analysis over time", "trend.threshold": "block threshold",
    "trend.hint": "Each dot is one analysis; above the dashed line the merge is blocked. Hover for details, click to open it below.",
    "history.title": "Analyses", "no_data": "No data",
    "back.repos": "Repositories", "back": "Back",
    "diagram.title": "Change map", "diagram.risky": "has findings", "diagram.legend": "Legend", "diagram.level": (n) => (n === 1 ? "Level 1 · base resources" : `Level ${n}`), "diagram.uses": "uses", "diagram.empty": "No resource changes in this plan.",
    "diagram.isolated": "Changes without links to other changed resources", "diagram.truncated": "Only the first 120 resources are shown.",
    "diagram.hint": "Dependencies are on the left, resources that use them on the right. Hover a resource to see its links; click a highlighted one to jump to its findings.",
    "panel.selected": "Selected analysis", "panel.position": (i, n) => `${i} of ${n}`, "panel.older": "Older analysis", "panel.newer": "Newer analysis",
    "history.hint": "Click a row to open it above",
    "finding.rule_text": "Rule text", "finding.fix": "Suggested fix", "copy": "Copy", "copied": "Copied",
    "analysis.risk": (level) => `Risk: ${level}`, "analysis.threshold": (n) => `block threshold ${n}`,
    "analysis.cost": "Monthly cost Δ", "analysis.changes": "Changes", "analysis.findings_n": "Findings",
    "analysis.changes_fmt": (c) => `+${c.create || 0} · ~${c.update || 0} · ±${c.replace || 0} · −${c.delete || 0}`,
    "analysis.ai": "AI summary", "analysis.model": (m) => `model: ${m}`,
    "analysis.ai_other_lang": "AI text is in the language of the report",
    "analysis.findings": "Findings", "analysis.none": "No risks found", "analysis.none_text": "The rules found nothing to worry about in this plan.",
    "analysis.cost_title": "Cost by resource", "analysis.run": "GitHub Actions run",
    "upload.title": "Manual plan upload",
    "upload.need_login": "Only signed-in users can upload plans: the result is stored in your personal history.",
    "upload.lead": (login) => `Fallback entry point in case GitHub is unavailable. The result goes to your personal history manual/${login}; no PR comment is created.`,
    "upload.label": "Label", "upload.label_hint": "Shown in the history, e.g. the environment name.",
    "upload.file": "plan.json file", "upload.paste": "…or paste the JSON",
    "upload.how": "How to get the plan", "upload.submit": "Analyse",
    "upload.not_json": "This is not JSON. Use the output of terraform show -json tfplan.", "upload.running": "Analysing…",
    "usage.unlimited": (n) => `${n} explanations today · no limit (own key)`,
    "usage.limited": (n, l) => `${n} of ${l} Gemini explanations today`,
    "usage.after": "After the limit rule texts are shown; the verdict does not change.",
    "key.title": "Own Gemini API key", "key.label": "Gemini API key",
    "key.hint": "Get one at aistudio.google.com/apikey. It is checked with Google, stored encrypted and never shown again.",
    "key.placeholder": "AIza…", "key.replace": "Replace key", "key.save": "Save key", "key.checking": "Checking the key with Google…",
    "key.saved": "Key saved: explanations now use your quota.", "key.remove": "Remove own key",
    "onboard.title": "Setup pull request", "onboard.sending": "Sending request…", "onboard.button": "Send setup PR",
    "onboard.hint": "PlanGuard opens a PR with a ready workflow in repositories with Terraform where it is not set up yet. You only press Merge.",
    "settings.title": "Settings", "settings.lead": "Gemini usage and keys of the PlanGuard App installations you can access.",
    "settings.org": "Organisation", "settings.personal": "Personal account",
    "settings.repos": (n) => `${n} repositories`, "settings.key_own": "Own key", "settings.key_service": "Service quota",
    "settings.admin_only": "Only the account owner or an organisation admin can change the key and request setup PRs.",
    "settings.who_pays": "By default explanations use the shared service quota with a daily limit per installation; repeated plans come from the cache for free.",
    "settings.byok": "An organisation can set its own Gemini key: then its quota is used and the limit is lifted.",
    "settings.change_repos": "Change connected repositories on GitHub",
    "settings.no_installs": "The PlanGuard App is not installed on any account available to you yet.",
    "settings.manual": "Manual uploads", "settings.manual_hint": "Explanations for plans uploaded on this site use the service quota.",
    "login.failed": "Sign-in failed", "login.retry": "Try again", "login.unknown": "unknown error",
    "login.state": "the sign-in link expired or was tampered with", "login.denied": "access was not granted on GitHub",
    "login.github": "GitHub did not answer", "login.required": "Sign in to continue",
    "err.sign_in_required": "Sign in with GitHub to see this page: everyone sees only their own repositories.",
    "err.not_admin": "Only the account owner or an organisation admin can do this.",
    "err.bad_key_format": "The key has an invalid format.", "err.key_rejected": "Google rejected this key.",
    "err.login_not_configured": "Sign in with GitHub is not configured yet.",
    "ok.onboarding_queued": "PlanGuard will open a setup PR in repositories where it is not set up yet (usually within a minute).",
    "locale": "en-GB",
  },
  ru: {
    "nav.repos": "Репозитории", "nav.upload": "Загрузить план", "nav.settings": "Настройки",
    "footer": "Риски находят детерминированные правила, ИИ (Gemini) только объясняет их.",
    "auth.login": "Войти через GitHub", "auth.logout": "Выйти", "auth.settings": "Настройки",
    "theme.light": "Светлая тема", "theme.system": "Как в системе", "theme.dark": "Тёмная тема",
    "level.low": "низкий", "level.medium": "средний", "level.high": "высокий", "level.critical": "критический",
    "sev.critical": "Критично", "sev.high": "Высокий", "sev.medium": "Средний", "sev.low": "Низкий", "sev.all": "Все",
    "verdict.pass": "можно применять", "verdict.warn": "с осторожностью", "verdict.block": "merge заблокирован",
    "action.create": "создать", "action.update": "изменить", "action.replace": "пересоздать", "action.delete": "удалить",
    "ai.service": "квота сервиса", "ai.byok": "ключ вашей организации",
    "ai.cache": "из кэша — Gemini повторно не вызывался",
    "ai.quota": "дневной лимит Gemini исчерпан — показаны тексты правил",
    "ai.disabled": "Gemini не настроен — показаны тексты правил", "ai.error": "Gemini не ответил — показаны тексты правил",
    "per_month": "/мес", "loading": "Загрузка…", "error": "Что-то пошло не так", "retry": "Повторить",
    "api_missing": "API не настроен: config.js без apiUrl (локальный режим).",
    "home.title": "Риски Terraform-изменений",
    "home.lead": "Каждый pull request с Terraform проверяется правилами безопасности, надёжности и стоимости. Здесь история ваших репозиториев.",
    "home.signed_in": (login, n) => `Вы вошли как ${login}. Видны только ваши данные: репозитории, доступные вашему GitHub-аккаунту через PlanGuard App (${n}), и ваши ручные загрузки.`,
    "home.connect": "Подключить репозитории",
    "home.welcome_title": "Каждый видит только свои репозитории",
    "home.welcome_text": "Войдите через GitHub, чтобы увидеть историю рисков своих репозиториев, или установите PlanGuard App, чтобы начать проверять pull request'ы.",
    "home.install": "Установить PlanGuard App",
    "home.empty_title": "Анализов пока нет",
    "home.empty_text": "Откройте pull request с изменением Terraform в подключённом репозитории или загрузите план вручную.",
    "home.empty_upload": "Загрузить план",
    "kpi.repos": "Репозитории", "kpi.blocked": "Сейчас заблокировано", "kpi.avg": "Средний риск", "kpi.cost": "Δ стоимости, последние",
    "kpi.blocked_sub": (n) => `из ${n} с анализами`, "kpi.avg_sub": "последний скор по репозиториям", "kpi.cost_sub": "сумма по репозиториям",
    "kpi.analyses": "Анализов", "kpi.latest": "Последний риск", "kpi.blocks": "Заблокировано PR", "kpi.change": "Изменение с первого",
    "repo.private": "Приватный репозиторий", "repo.app_off": "App отключён", "repo.setup_pr": "PR с настройкой", "repo.no_analyses": "анализов пока нет",
    "th.repo": "Репозиторий", "th.last_risk": "Последний риск", "th.verdict": "Вердикт", "th.cost": "Стоимость", "th.analyses": "Анализов",
    "th.updated": "Обновлено", "th.when": "Когда", "th.risk": "Риск", "th.findings": "Находок",
    "th.resource": "Ресурс", "th.action": "Действие", "th.before": "Было", "th.after": "Стало", "th.delta": "Δ $/мес",
    "trend.title": "Тренд риск-скора", "trend.aria": "Риск-скор каждого анализа во времени", "trend.threshold": "порог блокировки",
    "trend.hint": "Каждая точка — один анализ; выше пунктира merge блокируется. Наведите для подробностей, нажмите — откроется ниже.",
    "history.title": "Анализы", "no_data": "Нет данных",
    "back.repos": "Репозитории", "back": "Назад",
    "diagram.title": "Карта изменений", "diagram.risky": "есть находки", "diagram.legend": "Легенда", "diagram.level": (n) => (n === 1 ? "Уровень 1 · базовые ресурсы" : `Уровень ${n}`), "diagram.uses": "использует", "diagram.empty": "В этом плане нет изменений ресурсов.",
    "diagram.isolated": "Изменения без связей с другими изменёнными ресурсами", "diagram.truncated": "Показаны только первые 120 ресурсов.",
    "diagram.hint": "Слева зависимости, справа ресурсы, которые их используют. Наведите на ресурс, чтобы увидеть связи; клик по подсвеченному откроет его находки.",
    "panel.selected": "Выбранный анализ", "panel.position": (i, n) => `${i} из ${n}`, "panel.older": "Предыдущий анализ", "panel.newer": "Следующий анализ",
    "history.hint": "Нажмите на строку, чтобы открыть её выше",
    "finding.rule_text": "Текст правила", "finding.fix": "Предложение исправления", "copy": "Копировать", "copied": "Скопировано",
    "analysis.risk": (level) => `Риск: ${level}`, "analysis.threshold": (n) => `порог блокировки ${n}`,
    "analysis.cost": "Δ стоимости в месяц", "analysis.changes": "Изменения", "analysis.findings_n": "Находок",
    "analysis.changes_fmt": (c) => `+${c.create || 0} · ~${c.update || 0} · ±${c.replace || 0} · −${c.delete || 0}`,
    "analysis.ai": "Вывод ИИ", "analysis.model": (m) => `модель: ${m}`,
    "analysis.ai_other_lang": "текст ИИ — на языке отчёта",
    "analysis.findings": "Находки", "analysis.none": "Рисков не найдено", "analysis.none_text": "Правила не нашли в этом плане ничего опасного.",
    "analysis.cost_title": "Стоимость по ресурсам", "analysis.run": "Запуск GitHub Actions",
    "upload.title": "Ручная загрузка плана",
    "upload.need_login": "Загружать планы вручную могут только вошедшие пользователи: результат сохраняется в вашей личной истории.",
    "upload.lead": (login) => `Запасной вход на случай, если GitHub недоступен. Результат попадёт в вашу личную историю manual/${login}, комментарий в PR не создаётся.`,
    "upload.label": "Метка", "upload.label_hint": "Видна в истории, например название окружения.",
    "upload.file": "Файл plan.json", "upload.paste": "…или вставьте JSON",
    "upload.how": "Как получить план", "upload.submit": "Проанализировать",
    "upload.not_json": "Это не JSON. Нужен вывод terraform show -json tfplan.", "upload.running": "Анализирую…",
    "usage.unlimited": (n) => `Сегодня объяснений: ${n} · без лимита (свой ключ)`,
    "usage.limited": (n, l) => `Сегодня ${n} из ${l} объяснений Gemini`,
    "usage.after": "После лимита показываются тексты правил, вердикт не меняется.",
    "key.title": "Свой ключ Gemini API", "key.label": "Ключ Gemini API",
    "key.hint": "Получить: aistudio.google.com/apikey. Ключ проверяется у Google, хранится зашифрованным и больше не показывается.",
    "key.placeholder": "AIza…", "key.replace": "Заменить ключ", "key.save": "Сохранить ключ", "key.checking": "Проверяю ключ в Google…",
    "key.saved": "Ключ сохранён: объяснения идут по вашей квоте.", "key.remove": "Удалить свой ключ",
    "onboard.title": "PR с настройкой", "onboard.sending": "Отправляю запрос…", "onboard.button": "Прислать PR с настройкой",
    "onboard.hint": "PlanGuard откроет PR с готовым workflow в репозиториях с Terraform, где он ещё не подключён. Останется нажать Merge.",
    "settings.title": "Настройки", "settings.lead": "Расход Gemini и ключи установок PlanGuard App, к которым у вас есть доступ.",
    "settings.org": "Организация", "settings.personal": "Личный аккаунт",
    "settings.repos": (n) => `репозиториев: ${n}`, "settings.key_own": "Свой ключ", "settings.key_service": "Квота сервиса",
    "settings.admin_only": "Менять ключ и запрашивать PR с настройкой может только владелец аккаунта или администратор организации.",
    "settings.who_pays": "По умолчанию объяснения идут по общей квоте сервиса с дневным лимитом на установку; повторные планы берутся из кэша бесплатно.",
    "settings.byok": "Организация может указать свой ключ Gemini: тогда тратится её квота, а лимит снимается.",
    "settings.change_repos": "Изменить подключённые репозитории на GitHub",
    "settings.no_installs": "PlanGuard App пока не установлен ни в одном доступном вам аккаунте.",
    "settings.manual": "Ручные загрузки", "settings.manual_hint": "Объяснения для планов, загруженных на сайте, идут по квоте сервиса.",
    "login.failed": "Не удалось войти", "login.retry": "Попробовать ещё раз", "login.unknown": "неизвестная ошибка",
    "login.state": "истекла или подделана ссылка входа", "login.denied": "доступ не разрешён на GitHub",
    "login.github": "GitHub не ответил", "login.required": "Войдите, чтобы продолжить",
    "err.sign_in_required": "Войдите через GitHub, чтобы увидеть эту страницу: каждый видит только свои репозитории.",
    "err.not_admin": "Это может сделать только владелец аккаунта или администратор организации.",
    "err.bad_key_format": "Ключ имеет неверный формат.", "err.key_rejected": "Google не принял этот ключ.",
    "err.login_not_configured": "Вход через GitHub ещё не настроен.",
    "ok.onboarding_queued": "PlanGuard откроет PR с настройкой в репозиториях, где он ещё не подключён (обычно в течение минуты).",
    "locale": "ru-RU",
  },
};

const LANG_KEY = "planguard.lang";
const THEME_KEY = "planguard.theme";

function stored(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function store(key, value) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch { /* storage blocked: the choice lasts until reload */ }
}

let LANG = ["en", "ru"].includes(stored(LANG_KEY)) ? stored(LANG_KEY)
  : ((navigator.language || "").toLowerCase().startsWith("ru") ? "ru" : "en");

function t(key, ...args) {
  const value = I18N[LANG][key] ?? I18N.en[key] ?? key;
  return typeof value === "function" ? value(...args) : value;
}

// Texts of a finding in the UI language (older analyses only have one language).
const ftext = (f, field) => (f.texts && f.texts[LANG] && f.texts[LANG][field]) || f[field];

// ------------------------------------------------------------------ DOM helpers & icons

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(2)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

const SVG_NS = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  for (const child of children.flat()) if (child) el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  return el;
}

// Lucide icons (ISC licence), static path data only.
const ICONS = {
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  repo: '<path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" x2="12" y1="3" y2="15"/>',
  settings: '<path d="M20 7h-9"/><path d="M14 17H5"/><circle cx="17" cy="17" r="3"/><circle cx="7" cy="7" r="3"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  monitor: '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/>',
  lock: '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  external: '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
  critical: '<path d="M12 16h.01"/><path d="M12 8v4"/><path d="M15.312 2a2 2 0 0 1 1.414.586l4.688 4.688A2 2 0 0 1 22 8.688v6.624a2 2 0 0 1-.586 1.414l-4.688 4.688a2 2 0 0 1-1.414.586H8.688a2 2 0 0 1-1.414-.586l-4.688-4.688A2 2 0 0 1 2 15.312V8.688a2 2 0 0 1 .586-1.414l4.688-4.688A2 2 0 0 1 8.688 2z"/>',
  high: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  medium: '<circle cx="12" cy="12" r="10"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
  low: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  check: '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
  pr: '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M13 6h3a2 2 0 0 1 2 2v7"/><line x1="6" x2="6" y1="9" y2="21"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/>',
  github: '<path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4"/><path d="M9 18c-4.51 2-5-2-7-2"/>',
  key: '<path d="m15.5 7.5 2.3 2.3a1 1 0 0 0 1.4 0l2.1-2.1a1 1 0 0 0 0-1.4L19 4"/><path d="m21 2-9.6 9.6"/><circle cx="7.5" cy="15.5" r="5.5"/>',
  sparkles: '<path d="M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z"/>',
  dollar: '<line x1="12" x2="12" y1="2" y2="22"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>',
  activity: '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
  back: '<path d="m15 18-6-6 6-6"/>',
  forward: '<path d="m9 18 6-6-6-6"/>',
  diagram: '<rect x="16" y="16" width="6" height="6" rx="1"/><rect x="2" y="16" width="6" height="6" rx="1"/><rect x="9" y="2" width="6" height="6" rx="1"/><path d="M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3"/><path d="M12 12V8"/>',
  file: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="m10 13-2 2 2 2"/><path d="m14 17 2-2-2-2"/>',
  copy: '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  layers: '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
};

function icon(name, cls = "") {
  const el = document.createElementNS(SVG_NS, "svg");
  el.setAttribute("viewBox", "0 0 24 24");
  el.setAttribute("class", `icon ${cls}`.trim());
  el.setAttribute("aria-hidden", "true");
  el.innerHTML = ICONS[name] || ICONS.info; // static, trusted path data
  return el;
}

const LEVEL_COLOR = { low: "var(--sev-low)", medium: "var(--sev-medium)", high: "var(--sev-high)", critical: "var(--sev-critical)" };

// ------------------------------------------------------------------ theme

function themeMode() {
  const mode = stored(THEME_KEY);
  return ["light", "dark", "system"].includes(mode) ? mode : "system";
}

function applyTheme(mode) {
  const dark = mode === "dark" || (mode === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.documentElement.dataset.themeMode = mode;
}

function setTheme(mode) {
  store(THEME_KEY, mode === "system" ? null : mode);
  applyTheme(mode);
  renderChrome(); // charts and the change diagram are styled with CSS tokens and follow the theme by themselves
}

window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if (themeMode() === "system") applyTheme("system");
});

function setLang(lang) {
  LANG = lang;
  store(LANG_KEY, lang);
  renderChrome();
  router();
}

// ------------------------------------------------------------------ session ("Sign in with GitHub")

const TOKEN_KEY = "planguard.session";
let me = null; // { login, name, avatar_url, installations, repos, install_url }

const getToken = () => stored(TOKEN_KEY);
const setToken = (token) => store(TOKEN_KEY, token || null);

function errorText(data, status) {
  return (data.code && I18N[LANG][`err.${data.code}`]) || data.error || `HTTP ${status}`;
}

async function api(path, options = {}) {
  if (!API) throw new Error(t("api_missing"));
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(API + path, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && token && path === "/me") setToken(null); // expired session
  if (!res.ok) throw Object.assign(new Error(errorText(data, res.status)), { status: res.status, code: data.code });
  return data;
}

async function loadMe() {
  me = null;
  if (getToken()) {
    try { me = await api("/me"); } catch { me = null; }
  }
  renderChrome();
}

function installUrl() {
  return (me && me.install_url) || (CONFIG.githubAppSlug ? `https://github.com/apps/${CONFIG.githubAppSlug}/installations/new` : "");
}

const loginLink = (cls = "btn") => h("a", { class: cls, href: `${API}/auth/login`, "aria-label": t("auth.login") },
  icon("github"), h("span", { class: "label" }, t("auth.login")));

async function logout() {
  try { await api("/auth/logout", { method: "POST" }); } catch { /* already gone */ }
  setToken(null);
  me = null;
  renderChrome();
  location.hash = "#/";
}

// ------------------------------------------------------------------ chrome: nav, switches, user

function currentSection() {
  return location.hash.replace(/^#\/?/, "").split(/[/?]/)[0] || "";
}

function renderChrome() {
  document.documentElement.lang = LANG;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  document.getElementById("brand-mark").replaceChildren(icon("shield"));
  document.getElementById("env").textContent = CONFIG.environment || "";

  const section = currentSection();
  const active = { "": "repos", repo: "repos", analysis: "repos", upload: "upload", settings: "settings" }[section] || "";
  const navItem = (key, href, ic) => h("a", { href, "aria-current": active === key ? "page" : null },
    icon(ic, "sm"), h("span", {}, t(`nav.${key}`)));
  document.getElementById("nav").replaceChildren(
    navItem("repos", "#/", "repo"), navItem("upload", "#/upload", "upload"), navItem("settings", "#/settings", "settings"));

  document.getElementById("lang").replaceChildren(...["en", "ru"].map((code) => h("button", {
    type: "button", "aria-pressed": String(code === LANG), title: code === "en" ? "English" : "Русский",
    onclick: () => code !== LANG && setLang(code),
  }, code.toUpperCase())));

  const mode = themeMode();
  document.getElementById("theme").replaceChildren(...[["light", "sun"], ["system", "monitor"], ["dark", "moon"]].map(([m, ic]) =>
    h("button", { type: "button", "aria-pressed": String(m === mode), title: t(`theme.${m}`), "aria-label": t(`theme.${m}`),
      onclick: () => m !== mode && setTheme(m) }, icon(ic, "sm"))));

  const box = document.getElementById("auth");
  if (me) {
    box.replaceChildren(h("span", { class: "toolbar" },
      h("a", { href: "#/settings", class: "user", title: t("auth.settings") },
        me.avatar_url ? h("img", { src: me.avatar_url, alt: "", width: 28, height: 28 }) : icon("github"),
        h("span", { class: "name" }, me.login)),
      h("button", { class: "btn ghost sm", type: "button", onclick: logout, title: t("auth.logout"), "aria-label": t("auth.logout") }, icon("logout", "sm"))));
  } else {
    box.replaceChildren(loginLink("btn sm"));
  }
}

// ------------------------------------------------------------------ shared UI pieces

const money = (v) => `${Number(v) >= 0 ? "+" : "−"}$${Math.abs(Number(v || 0)).toFixed(2)}${t("per_month")}`;
const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString(t("locale"), { dateStyle: "medium", timeStyle: "short" }) : "—");

function badge(level, score) {
  return h("span", { class: `badge lvl-${level}` }, h("span", { class: "dot" }), `${score}/100 · ${t(`level.${level}`)}`);
}

function verdictPill(verdict) {
  const ic = { pass: "check", warn: "medium", block: "critical" }[verdict] || "info";
  return h("span", { class: `pill v-${verdict}` }, icon(ic, "sm"), t(`verdict.${verdict}`));
}

function sevTag(sev) {
  return h("span", { class: `sev lvl-${sev}` }, icon(sev, "sm"), t(`sev.${sev}`));
}

function scoreBar(score, level) {
  return h("span", { class: "scorebar", "aria-hidden": "true" },
    h("span", { style: `width:${Math.max(4, score)}%;background:${LEVEL_COLOR[level] || "var(--brand)"}` }));
}

function kpi(label, ic, value, sub = "", cls = "") {
  return h("div", { class: `kpi ${cls}` },
    h("div", { class: "kpi-label" }, icon(ic, "sm"), label),
    h("div", { class: "kpi-value" }, value),
    sub ? h("div", { class: "kpi-sub" }, sub) : null);
}

function cardTitle(ic, text, extra = null) {
  return h("div", { class: "card-head" }, h("h2", { class: "card-title" }, icon(ic), text), extra);
}

function emptyState(ic, title, text, ...actions) {
  return h("div", { class: "card empty fade-in" },
    h("div", { class: "empty-icon" }, icon(ic)),
    h("h2", {}, title), h("p", {}, text),
    actions.length ? h("div", { class: "actions" }, actions) : null);
}

function copyButton(getText) {
  const btn = h("button", { type: "button", class: "btn secondary sm copy", onclick: async () => {
    try {
      await navigator.clipboard.writeText(getText());
      btn.lastChild.textContent = t("copied");
      setTimeout(() => { btn.lastChild.textContent = t("copy"); }, 1600);
    } catch { /* clipboard blocked */ }
  } }, icon("copy", "sm"), h("span", {}, t("copy")));
  return btn;
}

function codeBlock(text) {
  return h("div", { class: "code" }, h("pre", {}, h("code", {}, text)), copyButton(() => text));
}

function table(headers, rows) {
  return h("div", { class: "table-wrap" }, h("table", { class: "responsive" },
    h("thead", {}, h("tr", {}, headers.map((k) => h("th", {}, k.startsWith("th.") ? t(k) : k)))),
    h("tbody", {}, rows)));
}

// A table cell that also carries its header for the stacked mobile layout.
const cell = (label, attrs, ...children) => h("td", { ...attrs, "data-label": label.startsWith("th.") ? t(label) : label }, children);

function render(...nodes) {
  app.replaceChildren(...nodes.flat().filter(Boolean));
  app.firstElementChild?.classList.add("fade-in");
}

function loading(kind = "list") {
  const sk = (w, hgt) => h("div", { class: "skeleton", style: `width:${w};height:${hgt}px` });
  const tiles = h("div", { class: "kpis" }, [1, 2, 3, 4].map(() => h("div", { class: "kpi" }, sk("60%", 12), h("div", { style: "height:12px" }), sk("40%", 26))));
  const rows = h("div", { class: "card stack" }, [1, 2, 3, 4].map(() => sk("100%", 18)));
  app.replaceChildren(h("div", { "aria-busy": "true", "aria-label": t("loading") },
    h("div", { class: "page-head" }, h("div", { style: "width:100%" }, sk("38%", 30), h("div", { style: "height:10px" }), sk("62%", 14))),
    kind === "list" ? tiles : null, rows));
}

function showError(err, retry) {
  if (err.status === 401 && !me) {
    render(emptyState("lock", t("login.required"), err.message, loginLink()));
    return;
  }
  render(h("div", { class: "card error-card" }, cardTitle("critical", t("error")),
    h("p", { class: "muted" }, err.message || String(err)),
    retry ? h("div", { style: "margin-top:16px" }, h("button", { class: "btn secondary", type: "button", onclick: retry }, t("retry"))) : null));
}

// ------------------------------------------------------------------ home

function connectCallout() {
  const url = installUrl();
  return h("div", { class: "callout" }, icon("info"),
    h("div", {}, h("p", {}, t("home.signed_in", me.login, (me.repos || []).length)),
      url ? h("div", { class: "actions" }, h("a", { class: "btn secondary sm", href: url, target: "_blank", rel: "noopener" },
        icon("github", "sm"), t("home.connect"), icon("external", "sm"))) : null));
}

function repoState(r) {
  if (r.installed === false) return h("span", { class: "chip" }, t("repo.app_off"));
  if (r.onboarding_pr && !r.last_analysis_id) {
    return h("a", { class: "chip", href: r.onboarding_pr, target: "_blank", rel: "noopener" }, icon("pr", "sm"), t("repo.setup_pr"));
  }
  return null;
}

async function viewHome() {
  const head = h("div", { class: "page-head" }, h("div", {}, h("h1", {}, t("home.title")), h("p", { class: "lead" }, t("home.lead"))));
  if (!me) {
    const url = installUrl();
    render(head, emptyState("shield", t("home.welcome_title"), t("home.welcome_text"), loginLink(),
      url ? h("a", { class: "btn secondary", href: url, target: "_blank", rel: "noopener" }, t("home.install"), icon("external", "sm")) : null));
    return;
  }
  loading();
  const { repos } = await api("/repos");
  if (!repos.length) {
    render(head, connectCallout(), h("div", { style: "height:16px" }),
      emptyState("pr", t("home.empty_title"), t("home.empty_text"), h("a", { class: "btn", href: "#/upload" }, icon("upload", "sm"), t("home.empty_upload"))));
    return;
  }
  const analysed = repos.filter((r) => r.last_analysis_id);
  const blocked = analysed.filter((r) => r.last_verdict === "block").length;
  const avg = analysed.length ? Math.round(analysed.reduce((s, r) => s + Number(r.last_score || 0), 0) / analysed.length) : 0;
  const cost = analysed.reduce((s, r) => s + Number(r.last_cost_delta || 0), 0);

  const rows = repos.map((r) => h("tr", {},
    cell("th.repo", {}, h("a", { class: "repo-cell", href: `#/repo/${r.repo}` },
      r.private !== false ? h("span", { class: "lock", title: t("repo.private") }, icon("lock", "sm")) : icon("repo", "sm"),
      r.repo), " ", repoState(r)),
    cell("th.last_risk", {}, r.last_analysis_id ? [scoreBar(r.last_score, r.last_level), badge(r.last_level, r.last_score)]
      : h("span", { class: "muted small" }, t("repo.no_analyses"))),
    cell("th.verdict", {}, r.last_verdict ? verdictPill(r.last_verdict) : "—"),
    cell("th.cost", { class: "num" }, r.last_analysis_id ? money(r.last_cost_delta) : "—"),
    cell("th.analyses", { class: "num" }, r.analyses || 0),
    cell("th.updated", {}, r.last_analysis_id ? h("a", { href: `#/analysis/${r.last_analysis_id}` }, fmtDate(r.updated_at)) : "—")));

  render(head, h("div", { class: "kpis" },
    kpi(t("kpi.repos"), "repo", repos.length),
    kpi(t("kpi.blocked"), "critical", blocked, t("kpi.blocked_sub", analysed.length), blocked ? "critical" : "ok"),
    kpi(t("kpi.avg"), "activity", `${avg}/100`, t("kpi.avg_sub")),
    kpi(t("kpi.cost"), "dollar", money(cost), t("kpi.cost_sub"))),
  connectCallout(), h("div", { style: "height:16px" }),
  h("div", { class: "card flush" }, table(["th.repo", "th.last_risk", "th.verdict", "th.cost", "th.analyses", "th.updated"], rows)));
}

// ------------------------------------------------------------------ repository: trend + selected analysis + history on one page

const analysisCache = new Map(); // analysis_id -> { meta, result }

async function fetchAnalysis(id) {
  if (!analysisCache.has(id)) analysisCache.set(id, await api(`/analysis/${encodeURIComponent(id)}`));
  return analysisCache.get(id);
}

// Monotone cubic interpolation (Fritsch–Carlson): smooth, never overshoots 0..100.
function monotonePath(pts) {
  const n = pts.length;
  if (n < 2) return "";
  if (n === 2) return `M${pts[0][0]},${pts[0][1]}L${pts[1][0]},${pts[1][1]}`;
  const dx = [], m = [], tg = [];
  for (let i = 0; i < n - 1; i++) { dx[i] = pts[i + 1][0] - pts[i][0]; m[i] = (pts[i + 1][1] - pts[i][1]) / dx[i]; }
  tg[0] = m[0]; tg[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) tg[i] = m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) { tg[i] = 0; tg[i + 1] = 0; continue; }
    const a = tg[i] / m[i], b = tg[i + 1] / m[i], s = a * a + b * b;
    if (s > 9) { const tau = 3 / Math.sqrt(s); tg[i] = tau * a * m[i]; tg[i + 1] = tau * b * m[i]; }
  }
  let d = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 0; i < n - 1; i++) {
    const [x0, y0] = pts[i], [x1, y1] = pts[i + 1];
    d += `C${x0 + dx[i] / 3},${y0 + tg[i] * dx[i] / 3} ${x1 - dx[i] / 3},${y1 - tg[i + 1] * dx[i] / 3} ${x1},${y1}`;
  }
  return d;
}

function trendChart(items, onSelect) {
  const points = [...items].reverse();
  const W = 760, H = 250, L = 36, R = 18, T = 18, B = 30;
  const x = (i) => L + (points.length === 1 ? (W - L - R) / 2 : (i * (W - L - R)) / (points.length - 1));
  const y = (s) => T + (1 - Number(s) / 100) * (H - T - B);
  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "trend", role: "group", "aria-label": t("trend.aria") },
    svg("defs", {}, svg("linearGradient", { id: "trendFill", x1: "0", x2: "0", y1: "0", y2: "1" },
      svg("stop", { offset: "0%", class: "trend-stop-a" }), svg("stop", { offset: "100%", class: "trend-stop-b" }))));
  chart.append(svg("rect", { x: L, y: y(100), width: W - L - R, height: y(40) - y(100), class: "band", rx: 6 }));
  for (const s of [0, 20, 40, 70, 100]) {
    chart.append(svg("line", { x1: L, x2: W - R, y1: y(s), y2: y(s), class: s === 40 ? "threshold" : "grid" }));
    chart.append(svg("text", { x: L - 8, y: y(s) + 4, class: "axis", "text-anchor": "end" }, String(s)));
  }
  chart.append(svg("text", { x: W - R - 4, y: y(40) - 7, class: "axis threshold-label", "text-anchor": "end" }, t("trend.threshold")));
  const pts = points.map((p, i) => [x(i), y(p.score)]);
  if (pts.length > 1) {
    const line = monotonePath(pts);
    chart.append(svg("path", { d: `${line}L${pts[pts.length - 1][0]},${y(0)}L${pts[0][0]},${y(0)}Z`, class: "area" }));
    chart.append(svg("path", { d: line, class: "line" }));
  }
  const tip = h("div", { class: "chart-tip", role: "tooltip", hidden: true });
  const wrap = h("div", { class: "chart-wrap" }, chart, tip);
  const showTip = (p, i) => {
    tip.replaceChildren(
      h("div", { class: "tip-row" }, badge(p.level, p.score), verdictPill(p.verdict)),
      h("div", { class: "tip-meta" }, fmtDate(p.created_at), p.pr ? ` · PR #${p.pr}` : "", ` · ${p.findings_count} `, t("th.findings").toLowerCase(), ` · ${money(p.cost_delta)}`));
    tip.hidden = false;
    const left = (pts[i][0] / W) * 100, top = (pts[i][1] / H) * 100;
    tip.style.left = `${Math.min(Math.max(left, 18), 82)}%`;
    tip.style.top = `${top}%`;
    tip.classList.toggle("below", top < 35);
  };
  points.forEach((p, i) => {
    const label = `${p.score}/100 · ${t(`level.${p.level}`)} · ${fmtDate(p.created_at)}${p.pr ? ` · PR #${p.pr}` : ""}`;
    const g = svg("g", { class: "pt", tabindex: "0", role: "button", "aria-label": label, "data-id": p.analysis_id },
      svg("circle", { cx: pts[i][0], cy: pts[i][1], r: 16, class: "hit" }),
      svg("circle", { cx: pts[i][0], cy: pts[i][1], r: 6, class: `dot lvl-${p.level}` }));
    g.addEventListener("mouseenter", () => showTip(p, i));
    g.addEventListener("focus", () => showTip(p, i));
    g.addEventListener("mouseleave", () => { tip.hidden = true; });
    g.addEventListener("blur", () => { tip.hidden = true; });
    g.addEventListener("click", () => onSelect(p.analysis_id));
    g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(p.analysis_id); } });
    chart.append(g);
  });
  if (points.length > 1) {
    chart.append(svg("text", { x: L, y: H - 8, class: "axis" }, fmtDate(points[0].created_at)));
    chart.append(svg("text", { x: W - R, y: H - 8, class: "axis", "text-anchor": "end" }, fmtDate(points[points.length - 1].created_at)));
  }
  return wrap;
}

function historyTable(items, onSelect) {
  const rows = items.map((it) => {
    const tr = h("tr", { class: "selectable", tabindex: "0", "data-id": it.analysis_id, "aria-selected": "false" },
      cell("th.when", {}, h("span", { class: "row-link" }, fmtDate(it.created_at))),
      cell("PR", {}, it.pr ? h("span", { class: "chip" }, icon("pr", "sm"), `#${it.pr}`) : "—"),
      cell("Commit", {}, h("code", {}, (it.sha || "").slice(0, 7) || "—")),
      cell("th.risk", {}, scoreBar(it.score, it.level), badge(it.level, it.score)),
      cell("th.verdict", {}, verdictPill(it.verdict)),
      cell("th.findings", { class: "num" }, it.findings_count),
      cell("th.cost", { class: "num" }, money(it.cost_delta)));
    tr.addEventListener("click", () => onSelect(it.analysis_id));
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(it.analysis_id); } });
    return tr;
  });
  return table(["th.when", "PR", "Commit", "th.risk", "th.verdict", "th.findings", "th.cost"], rows);
}

async function viewRepo(repo, selectedId) {
  loading();
  const { items } = await api(`/history?repo=${encodeURIComponent(repo)}&limit=50`);
  const latest = items[0];
  const first = items[items.length - 1];
  const delta = latest && first ? latest.score - first.score : 0;
  const panel = h("section", { class: "analysis-panel", id: "analysis-panel", "aria-live": "polite" });

  const select = async (id, { scroll = true, push = true } = {}) => {
    if (!id) return;
    const index = items.findIndex((i) => i.analysis_id === id);
    for (const el of app.querySelectorAll("[data-id]")) {
      const on = el.dataset.id === id;
      el.classList.toggle("selected", on);
      if (el.tagName === "TR") el.setAttribute("aria-selected", String(on));
    }
    if (push) history.pushState(null, "", `#/repo/${repo}?a=${id}`);
    panel.replaceChildren(h("div", { class: "skeleton", style: "height:160px" }));
    if (scroll) panel.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    try {
      const { meta, result } = await fetchAnalysis(id);
      const nav = (step) => {
        const target = items[index + step];
        return h("button", { type: "button", class: "btn ghost sm", disabled: !target, "aria-label": t(step > 0 ? "panel.older" : "panel.newer"),
          title: t(step > 0 ? "panel.older" : "panel.newer"), onclick: () => target && select(target.analysis_id) }, icon(step > 0 ? "back" : "forward", "sm"));
      };
      panel.replaceChildren(
        h("div", { class: "panel-head" },
          h("div", { class: "panel-title" }, h("span", { class: "panel-kicker" }, t("panel.selected")),
            h("strong", {}, fmtDate(meta.created_at)), meta.pr ? h("span", { class: "chip" }, icon("pr", "sm"), `#${meta.pr}`) : null),
          h("div", { class: "panel-actions" },
            index >= 0 ? h("span", { class: "muted small" }, t("panel.position", index + 1, items.length)) : null,
            nav(1), nav(-1))),
        analysisView(result, meta, { embedded: true }));
    } catch (err) {
      panel.replaceChildren(h("p", { class: "status-line error" }, err.message));
    }
  };

  render(
    h("div", { class: "crumbs" }, h("a", { href: "#/" }, t("back.repos")), "/", h("span", {}, repo)),
    h("div", { class: "page-head" }, h("h1", { class: "mono", style: "font-size:1.5rem" }, repo),
      repo.startsWith("manual/") ? null : h("a", { class: "btn secondary sm", href: `https://github.com/${repo}`, target: "_blank", rel: "noopener" },
        icon("github", "sm"), "GitHub", icon("external", "sm"))),
    items.length ? h("div", { class: "kpis" },
      kpi(t("kpi.analyses"), "layers", items.length),
      kpi(t("kpi.latest"), "activity", `${latest.score}/100`, t(`level.${latest.level}`), latest.verdict === "block" ? "critical" : ""),
      kpi(t("kpi.blocks"), "critical", items.filter((i) => i.verdict === "block").length),
      kpi(t("kpi.change"), "activity", `${delta > 0 ? "+" : ""}${delta}`, "", delta < 0 ? "ok" : delta > 0 ? "critical" : "")) : null,
    h("div", { class: "card" }, cardTitle("activity", t("trend.title")),
      items.length ? [trendChart(items, (id) => select(id)), h("p", { class: "muted small", style: "margin-top:8px" }, t("trend.hint"))]
        : h("p", { class: "muted" }, t("no_data"))),
    items.length ? panel : null,
    items.length ? h("div", { class: "card flush" }, cardTitle("layers", t("history.title"), h("span", { class: "muted small" }, t("history.hint"))),
      historyTable(items, (id) => select(id))) : null);

  const initial = items.some((i) => i.analysis_id === selectedId) ? selectedId : latest && latest.analysis_id;
  await select(initial, { scroll: Boolean(selectedId), push: false });
}

// ------------------------------------------------------------------ change diagram (own SVG/HTML renderer, no Mermaid)

const NODE_W = 220, NODE_H = 54, GAP_X = 60, GAP_Y = 14, GRAPH_PAD = 18;
const SEV_RANK = { critical: 4, high: 3, medium: 2, low: 1 };
const ACTION_SIGN = { create: "+", update: "~", replace: "±", delete: "−" };

function worstByAddress(findings) {
  const worst = {};
  for (const f of findings || []) {
    if (!worst[f.address] || SEV_RANK[f.severity] > SEV_RANK[worst[f.address]]) worst[f.address] = f.severity;
  }
  return worst;
}

// Analyses stored before the structured graph existed only have the Mermaid text: parse our own format.
function parseLegacyMermaid(code, findings) {
  const worst = worstByAddress(findings);
  const unescape = (s) => s.replace(/#quot;/g, '"').replace(/#lt;/g, "<").replace(/#gt;/g, ">");
  const nodes = [], edges = [];
  let module = "";
  for (const raw of (code || "").split("\n")) {
    const line = raw.trim();
    let m;
    if ((m = line.match(/^subgraph \S+\["(.*)"\]$/))) { module = unescape(m[1]); continue; }
    if (line === "end") { module = ""; continue; }
    if ((m = line.match(/^(r\d+)\["(.*)"\]:::(\w+)$/))) {
      const short = unescape(m[2].split("<br/>")[0]).replace(/^⚠ /, "").replace(/^[+~±−] /, "");
      const address = module ? `${module}.${short}` : short;
      const [type, ...name] = short.split(".");
      nodes.push({ id: m[1], address, type, name: name.join("."), module, action: m[3], severity: worst[address] || null });
      continue;
    }
    if ((m = line.match(/^(r\d+) --> (r\d+)$/))) edges.push([m[1], m[2]]);
  }
  return { nodes, edges };
}

function graphOf(result) {
  const graph = result.graph && Array.isArray(result.graph.nodes) ? result.graph : parseLegacyMermaid(result.mermaid, result.findings);
  const worst = worstByAddress(result.findings);
  for (const n of graph.nodes) n.severity = n.severity || worst[n.address] || null;
  return graph;
}

// Layered layout: dependencies on the left, resources that use them to the right.
function layoutGraph(graph) {
  const ids = new Set(graph.nodes.map((n) => n.id));
  const deps = new Map(graph.nodes.map((n) => [n.id, []]));
  const users = new Map(graph.nodes.map((n) => [n.id, []]));
  for (const [a, b] of graph.edges) {
    if (ids.has(a) && ids.has(b) && a !== b) { deps.get(a).push(b); users.get(b).push(a); }
  }
  const layer = new Map();
  const depth = (id, stack = new Set()) => {
    if (layer.has(id)) return layer.get(id);
    if (stack.has(id)) return 0; // cycle guard
    stack.add(id);
    const d = deps.get(id);
    const value = d.length ? 1 + Math.max(...d.map((x) => depth(x, stack))) : 0;
    stack.delete(id);
    layer.set(id, value);
    return value;
  };
  graph.nodes.forEach((n) => depth(n.id));

  const linked = graph.nodes.filter((n) => deps.get(n.id).length || users.get(n.id).length);
  const isolated = graph.nodes.filter((n) => !deps.get(n.id).length && !users.get(n.id).length);
  const buckets = [];
  for (const n of linked) (buckets[layer.get(n.id)] = buckets[layer.get(n.id)] || []).push(n);
  const columns = buckets.filter(Boolean);
  const row = new Map();
  columns.forEach((col, ci) => {
    const bary = (n) => {
      const d = deps.get(n.id).filter((x) => row.has(x));
      return d.length ? d.reduce((s, x) => s + row.get(x), 0) / d.length : Number.MAX_SAFE_INTEGER;
    };
    col.sort(ci === 0
      ? (a, b) => users.get(b.id).length - users.get(a.id).length || a.address.localeCompare(b.address)
      : (a, b) => bary(a) - bary(b) || a.address.localeCompare(b.address));
    col.forEach((n, ri) => row.set(n.id, ri));
  });
  const maxRows = Math.max(0, ...columns.map((c) => c.length));
  const height = GRAPH_PAD * 2 + maxRows * NODE_H + Math.max(0, maxRows - 1) * GAP_Y;
  const width = GRAPH_PAD * 2 + columns.length * NODE_W + Math.max(0, columns.length - 1) * GAP_X;
  const pos = new Map();
  columns.forEach((col, ci) => {
    const colHeight = col.length * NODE_H + (col.length - 1) * GAP_Y;
    const offset = (height - GRAPH_PAD * 2 - colHeight) / 2; // centre short columns
    col.forEach((n, ri) => pos.set(n.id, { x: GRAPH_PAD + ci * (NODE_W + GAP_X), y: GRAPH_PAD + offset + ri * (NODE_H + GAP_Y) }));
  });
  const edges = graph.edges.filter(([a, b]) => pos.has(a) && pos.has(b) && a !== b);
  return { linked, isolated, pos, edges, width, height, columns, deps };
}

function graphNode(n, onPick, style = "") {
  const typeLine = n.module ? `${n.module.replace(/^module\./, "")} › ${n.type}` : n.type;
  const label = `${n.address} · ${t(`action.${n.action}`)}${n.severity ? ` · ${t(`sev.${n.severity}`)}` : ""}`;
  // One signal per fact: the sign circle is the action, the small icon is the risk; words live in the tooltip.
  return h("button", {
    type: "button", class: `gnode act-${n.action}${n.severity ? ` risky sev-${n.severity}` : ""}`, style,
    title: label, "aria-label": label, "data-node": n.id, "data-address": n.address,
    onclick: () => onPick(n),
  },
    h("span", { class: "gnode-sign", "aria-hidden": "true" }, ACTION_SIGN[n.action] || "•"),
    h("span", { class: "gnode-text" }, h("span", { class: "gnode-type" }, typeLine), h("span", { class: "gnode-name" }, n.name || n.address)),
    n.severity ? h("span", { class: `gnode-risk lvl-${n.severity}`, "aria-hidden": "true" }, icon(n.severity, "sm")) : null);
}

function changeDiagram(result, onPick) {
  const graph = graphOf(result);
  if (!graph.nodes.length) return h("p", { class: "muted" }, t("diagram.empty"));
  const L = layoutGraph(graph);
  const parts = [];
  if (L.linked.length) {
    const edgesSvg = svg("svg", { class: "graph-edges", width: L.width, height: L.height, viewBox: `0 0 ${L.width} ${L.height}`, "aria-hidden": "true" },
      svg("defs", {}, svg("marker", { id: "graph-arrow", viewBox: "0 0 10 10", refX: "9", refY: "5", markerWidth: "7", markerHeight: "7", orient: "auto" },
        svg("path", { d: "M0,1 L9,5 L0,9 z", class: "graph-arrowhead" }))));
    for (const [a, b] of L.edges) {
      // b is a dependency of a: draw from the dependency (left) to the resource that uses it (right).
      const from = L.pos.get(b), to = L.pos.get(a);
      const x1 = from.x + NODE_W, y1 = from.y + NODE_H / 2, x2 = to.x - 2, y2 = to.y + NODE_H / 2;
      const dx = Math.max(24, (x2 - x1) / 2);
      edgesSvg.append(svg("path", { d: `M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}`, class: "graph-edge",
        "data-a": a, "data-b": b, "marker-end": "url(#graph-arrow)" }));
    }
    const canvas = h("div", { class: "graph-canvas", style: `width:${L.width}px;height:${L.height}px` }, edgesSvg,
      L.linked.map((n) => {
        const p = L.pos.get(n.id);
        return graphNode(n, onPick, `left:${p.x}px;top:${p.y}px;width:${NODE_W}px;height:${NODE_H}px`);
      }));
    const highlight = (id, on) => {
      canvas.classList.toggle("focus", on);
      for (const e of edgesSvg.querySelectorAll(".graph-edge")) e.classList.toggle("hl", on && (e.dataset.a === id || e.dataset.b === id));
      for (const nodeEl of canvas.querySelectorAll(".gnode")) {
        const related = nodeEl.dataset.node === id || L.edges.some(([a, b]) => (a === id && b === nodeEl.dataset.node) || (b === id && a === nodeEl.dataset.node));
        nodeEl.classList.toggle("related", on && related);
      }
    };
    for (const nodeEl of canvas.querySelectorAll(".gnode")) {
      nodeEl.addEventListener("mouseenter", () => highlight(nodeEl.dataset.node, true));
      nodeEl.addEventListener("mouseleave", () => highlight(nodeEl.dataset.node, false));
      nodeEl.addEventListener("focus", () => highlight(nodeEl.dataset.node, true));
      nodeEl.addEventListener("blur", () => highlight(nodeEl.dataset.node, false));
    }
    // Narrow screens get a stacked view: one level per row, each resource lists what it uses.
    const byId = new Map(graph.nodes.map((n) => [n.id, n]));
    const stacked = h("div", { class: "graph-stacked" }, L.columns.map((col, ci) => h("div", { class: "graph-level" },
      h("p", { class: "graph-subtitle" }, t("diagram.level", ci + 1)),
      h("div", { class: "graph-grid" }, col.map((n) => {
        const uses = L.deps.get(n.id).map((d) => byId.get(d)).filter(Boolean);
        return h("div", { class: "gnode-wrap" }, graphNode(n, onPick),
          uses.length ? h("p", { class: "gnode-uses" }, icon("back", "sm"), `${t("diagram.uses")} `,
            uses.map((u, i) => [i ? ", " : "", h("code", {}, u.name || u.address)])) : null);
      })))));

    // Fit wide graphs into the card; below 60% the text gets unreadable, so use the stacked view.
    const sizer = h("div", { class: "graph-sizer" }, canvas);
    const scroller = h("div", { class: "graph-scroll" }, sizer);
    const holder = h("div", { class: "graph-views" }, scroller, stacked);
    const fit = () => {
      const available = holder.clientWidth - 6; // border + rounding headroom, so no scrollbar flickers in
      if (available <= 0) return;
      const scale = Math.min(1, available / L.width);
      const narrow = scale < 0.6;
      holder.classList.toggle("narrow", narrow);
      canvas.style.transform = !narrow && scale < 1 ? `scale(${scale})` : "";
      scroller.style.overflowX = !narrow && scale < 1 ? "hidden" : "auto"; // scaled graph fits: nothing to scroll
      sizer.style.width = `${Math.floor(L.width * (narrow ? 1 : scale))}px`;
      sizer.style.height = `${Math.ceil(L.height * (narrow ? 1 : scale))}px`;
    };
    if (window.ResizeObserver) new ResizeObserver(fit).observe(holder);
    requestAnimationFrame(fit);
    parts.push(holder);
  }
  if (L.isolated.length) {
    parts.push(h("div", { class: "graph-isolated" },
      L.linked.length ? h("p", { class: "graph-subtitle" }, t("diagram.isolated")) : null,
      h("div", { class: "graph-grid" }, L.isolated.map((n) => graphNode(n, onPick)))));
  }
  if (graph.truncated) parts.push(h("p", { class: "muted small" }, t("diagram.truncated")));
  return h("div", { class: "graph" }, parts);
}

// ------------------------------------------------------------------ analysis (used embedded on the repository page and standalone)

function findingCard(f) {
  const message = ftext(f, "message");
  const explanation = f.ai_explanation || message;
  const fix = f.ai_fix || f.fix;
  return h("article", { class: `finding sev-${f.severity}`, "data-sev": f.severity, "data-address": f.address },
    h("div", { class: "finding-head" }, sevTag(f.severity), h("strong", {}, ftext(f, "title"))),
    h("div", { class: "addr" }, h("span", { class: "chip" }, h("code", {}, f.rule_id)), h("code", {}, f.address),
      f.action && f.action !== "noop" ? h("span", {}, `· ${t(`action.${f.action}`)}`) : null),
    h("p", { class: "body" }, explanation),
    f.ai_explanation ? h("details", {}, h("summary", {}, t("finding.rule_text")), h("p", { class: "muted", style: "margin-top:8px" }, message)) : null,
    fix ? h("details", { open: true }, h("summary", {}, t("finding.fix")), codeBlock(fix)) : null);
}

function findingsCard(findings) {
  const list = h("div", {}, findings.map(findingCard));
  const counts = Object.fromEntries(SEVERITIES.map((s) => [s, findings.filter((f) => f.severity === s).length]));
  let active = "all";
  const filters = h("div", { class: "filters", role: "group", "aria-label": t("analysis.findings") });
  const draw = () => {
    filters.replaceChildren(...["all", ...SEVERITIES.filter((s) => counts[s])].map((s) => h("button", {
      type: "button", "aria-pressed": String(active === s), "data-filter": s, onclick: () => { active = s; draw(); },
    }, s === "all" ? null : icon(s, "sm"), t(`sev.${s}`), h("span", { class: "count" }, s === "all" ? findings.length : counts[s]))));
    for (const el of list.children) el.hidden = active !== "all" && el.dataset.sev !== active;
  };
  draw();
  const card = h("div", { class: "card" }, cardTitle("high", t("analysis.findings"), findings.length > 1 ? filters : null), list);
  card.reset = () => { active = "all"; draw(); };
  return card;
}

function analysisView(result, meta = {}, { embedded = false } = {}) {
  const c = result.changes || {};
  const sourceLabel = result.ai_source && I18N[LANG][`ai.${result.ai_source}`] ? t(`ai.${result.ai_source}`) : "";

  const head = h("div", { class: "card summary" },
    h("div", { class: "score-ring", style: `--score:${result.score}`, "data-level": result.level, role: "img",
      "aria-label": `${result.score}/100` }, h("strong", {}, result.score), h("small", {}, "/ 100")),
    h("div", {},
      h(embedded ? "h2" : "h1", { class: "summary-title" }, t("analysis.risk", t(`level.${result.level}`))),
      h("div", { class: "summary-meta" }, verdictPill(result.verdict),
        h("span", { class: "chip" }, t("analysis.threshold", result.block_threshold)),
        !embedded && meta.repo ? h("a", { class: "chip", href: `#/repo/${meta.repo}` }, icon("repo", "sm"), meta.repo) : null,
        !embedded && meta.pr ? h("span", { class: "chip" }, icon("pr", "sm"), `#${meta.pr}`) : null,
        meta.sha ? h("span", { class: "chip" }, h("code", {}, meta.sha.slice(0, 7))) : null,
        !embedded ? h("span", { class: "chip" }, fmtDate(meta.created_at)) : null,
        meta.run_url ? h("a", { class: "chip", href: meta.run_url, target: "_blank", rel: "noopener" }, icon("github", "sm"), t("analysis.run"), icon("external", "sm")) : null),
      h("div", { class: "summary-stats" },
        h("div", {}, h("div", { class: "stat-label" }, t("analysis.cost")), h("div", { class: "stat-value" }, money(result.cost.monthly_delta))),
        h("div", {}, h("div", { class: "stat-label" }, t("analysis.changes")), h("div", { class: "stat-value mono", style: "font-size:1rem" }, t("analysis.changes_fmt", c))),
        h("div", {}, h("div", { class: "stat-label" }, t("analysis.findings_n")),
          h("div", { class: "summary-meta", style: "margin-top:4px" }, SEVERITIES.filter((s) => (result.counts || {})[s]).map((s) =>
            h("span", { class: `badge lvl-${s}` }, icon(s, "sm"), `${result.counts[s]} ${t(`sev.${s}`)}`))
            .concat(result.findings.length ? [] : [h("span", { class: "badge v-pass" }, icon("check", "sm"), "0")]))))));

  const aiLang = result.ai && (result.ai.lang || result.lang);
  const otherLang = aiLang && aiLang !== LANG ? ` · ${t("analysis.ai_other_lang")}` : "";
  const ai = result.ai && result.ai.summary
    ? h("div", { class: "card ai-card" }, cardTitle("sparkles", t("analysis.ai")),
      h("p", { class: "ai-text" }, result.ai.summary),
      h("p", { class: "muted small", style: "margin-top:12px" }, t("analysis.model", result.ai.model) + (sourceLabel ? " · " + sourceLabel : "") + otherLang))
    : (sourceLabel && result.findings.length ? h("div", { class: "callout" }, icon("info"), h("p", {}, sourceLabel)) : null);

  const findings = result.findings.length ? findingsCard(result.findings)
    : emptyState("check", t("analysis.none"), t("analysis.none_text"));

  // Clicking a risky resource in the diagram jumps to its findings.
  const pick = (node) => {
    const target = root.querySelector(`.finding[data-address="${CSS.escape(node.address)}"]`);
    if (!target) return;
    if (findings.reset) findings.reset();
    target.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
    target.classList.remove("flash");
    void target.offsetWidth; // restart the animation
    target.classList.add("flash");
  };
  const diagramCard = h("div", { class: "card" }, cardTitle("diagram", t("diagram.title"),
    h("div", { class: "legend", role: "list", "aria-label": t("diagram.legend") },
      ["create", "update", "replace", "delete"].map((a) => h("span", { class: `act-chip act-${a}`, role: "listitem" },
        h("span", { class: "sign", "aria-hidden": "true" }, ACTION_SIGN[a]), t(`action.${a}`))),
      h("span", { class: "act-chip risky", role: "listitem" }, h("span", { class: "sign", "aria-hidden": "true" }, icon("high", "sm")), t("diagram.risky")))),
    changeDiagram(result, pick),
    h("p", { class: "muted small", style: "margin-top:10px" }, t("diagram.hint")));

  const costNote = (result.cost.notes && result.cost.notes[LANG]) || result.cost.note;
  const costCard = result.cost.items.length ? h("div", { class: "card flush" }, cardTitle("dollar", t("analysis.cost_title")),
    table(["th.resource", "th.action", "th.before", "th.after", "th.delta"], result.cost.items.map((i) => h("tr", {},
      cell("th.resource", {}, h("code", {}, i.address)), cell("th.action", {}, t(`action.${i.action}`)),
      cell("th.before", { class: "num" }, i.before ?? "—"), cell("th.after", { class: "num" }, i.after ?? "—"),
      cell("th.delta", { class: "num" }, (i.delta >= 0 ? "+" : "") + i.delta.toFixed(2))))),
    h("p", { class: "muted small", style: "padding:12px 24px 18px" }, costNote)) : null;

  const root = h("div", { class: "stack" }, head, ai, findings, diagramCard, costCard);
  return root;
}

function renderAnalysis(result, meta = {}) {
  render(
    h("div", { class: "crumbs" }, h("a", { href: "#/" }, t("back.repos")), "/", h("span", {}, fmtDate(meta.created_at))),
    analysisView(result, meta));
}

async function viewAnalysis(id) {
  loading("detail");
  const found = await fetchAnalysis(id);
  if (found.meta && found.meta.repo) {
    // One page for everything: open the analysis inside its repository page.
    history.replaceState(null, "", `#/repo/${found.meta.repo}?a=${id}`);
    renderChrome();
    await viewRepo(found.meta.repo, id);
    return;
  }
  renderAnalysis(found.result, found.meta);
}

// ------------------------------------------------------------------ upload

function viewUpload() {
  const head = h("div", { class: "page-head" }, h("div", {}, h("h1", {}, t("upload.title"))));
  if (!me) {
    render(head, emptyState("upload", t("login.required"), t("upload.need_login"), loginLink()));
    return;
  }
  const textarea = h("textarea", { id: "plan-json", rows: 12, placeholder: '{"format_version": "1.2", "resource_changes": [ ... ]}', spellcheck: "false" });
  const label = h("input", { id: "plan-label", type: "text", value: "demo", maxlength: 60, "aria-describedby": "label-hint" });
  const status = h("p", { class: "status-line", role: "status" });
  const file = h("input", { id: "plan-file", type: "file", accept: ".json,application/json", onchange: async (e) => {
    const f = e.target.files[0];
    if (f) textarea.value = await f.text();
  } });
  const submit = h("button", { class: "btn", type: "submit" }, icon("shield", "sm"), t("upload.submit"));
  const form = h("form", { class: "card stack", onsubmit: async (e) => {
    e.preventDefault();
    let plan;
    try { plan = JSON.parse(textarea.value); } catch {
      status.className = "status-line error"; status.textContent = t("upload.not_json"); textarea.focus(); return;
    }
    submit.disabled = true;
    status.className = "status-line"; status.textContent = t("upload.running");
    try {
      const data = await api("/analyze/manual", { method: "POST", body: JSON.stringify({ label: label.value, plan, lang: LANG }) });
      analysisCache.set(data.analysis_id, { meta: { repo: data.repo, created_at: new Date().toISOString() }, result: data.result });
      location.hash = `#/repo/${data.repo}?a=${data.analysis_id}`;
    } catch (err) {
      status.className = "status-line error"; status.textContent = err.message;
      submit.disabled = false;
    }
  } },
    h("div", { class: "callout" }, icon("info"), h("p", {}, t("upload.lead", me.login))),
    h("div", { class: "grid-2" },
      h("div", { class: "field" }, h("label", { for: "plan-label" }, t("upload.label")), label,
        h("span", { class: "hint", id: "label-hint" }, t("upload.label_hint"))),
      h("div", { class: "field" }, h("label", { for: "plan-file" }, t("upload.file")), file)),
    h("div", { class: "field" }, h("label", { for: "plan-json" }, t("upload.paste")), textarea),
    h("details", {}, h("summary", { class: "small", style: "cursor:pointer;color:var(--brand)" }, t("upload.how")),
      codeBlock("terraform plan -out tfplan\nterraform show -json tfplan > plan.json")),
    h("div", { style: "display:flex;gap:12px;align-items:center;flex-wrap:wrap" }, submit, status));
  render(head, form);
}

// ------------------------------------------------------------------ settings

function usageBlock(used, limit) {
  if (!limit) return h("div", {}, h("div", { class: "usage-row" }, h("span", {}, t("usage.unlimited", used))));
  const pct = Math.min(100, Math.round((used / limit) * 100));
  return h("div", {},
    h("div", { class: "usage", role: "progressbar", "aria-valuenow": used, "aria-valuemin": 0, "aria-valuemax": limit, "aria-label": t("usage.limited", used, limit) },
      h("span", { style: `width:${Math.max(pct, used ? 3 : 0)}%`, class: pct >= 100 ? "full" : pct >= 75 ? "warn" : "" })),
    h("div", { class: "usage-row" }, h("span", {}, t("usage.limited", used, limit)), h("span", {}, `${pct}%`)),
    h("p", { class: "muted small", style: "margin-top:4px" }, t("usage.after")));
}

function keySection(inst) {
  const id = `key-${inst.id}`;
  const input = h("input", { id, type: "password", placeholder: t("key.placeholder"), autocomplete: "off", spellcheck: "false", "aria-describedby": `${id}-hint` });
  const status = h("p", { class: "status-line", role: "status" });
  const save = h("button", { class: "btn", type: "submit" }, icon("key", "sm"), inst.gemini_key === "own" ? t("key.replace") : t("key.save"));
  const form = h("form", { class: "field", onsubmit: async (e) => {
    e.preventDefault();
    save.disabled = true;
    status.className = "status-line"; status.textContent = t("key.checking");
    try {
      await api("/settings/gemini-key", { method: "PUT", body: JSON.stringify({ installation_id: inst.id, key: input.value.trim() }) });
      input.value = "";
      await viewSettings();
    } catch (err) {
      status.className = "status-line error"; status.textContent = err.message;
      save.disabled = false;
    }
  } },
    h("label", { for: id }, t("key.label")),
    h("div", { class: "key-row" }, input, save),
    h("span", { class: "hint", id: `${id}-hint` }, t("key.hint")), status);
  const remove = inst.gemini_key === "own" ? h("button", { type: "button", class: "btn danger-ghost sm", onclick: async () => {
    try {
      await api(`/settings/gemini-key?installation_id=${inst.id}`, { method: "DELETE" });
      await viewSettings();
    } catch (err) { status.className = "status-line error"; status.textContent = err.message; }
  } }, t("key.remove")) : null;
  return h("div", { class: "section" }, h("div", { class: "section-title" }, icon("key", "sm"), t("key.title")), form, remove);
}

function onboardSection(inst) {
  const status = h("p", { class: "status-line", role: "status" });
  const button = h("button", { class: "btn secondary", type: "button", onclick: async () => {
    button.disabled = true;
    status.className = "status-line"; status.textContent = t("onboard.sending");
    try {
      const data = await api("/settings/onboard", { method: "POST", body: JSON.stringify({ installation_id: inst.id }) });
      status.className = "status-line ok";
      status.textContent = (data.code && I18N[LANG][`ok.${data.code}`]) || data.message;
    } catch (err) {
      status.className = "status-line error"; status.textContent = err.message;
      button.disabled = false;
    }
  } }, icon("pr", "sm"), t("onboard.button"));
  return h("div", { class: "section" }, h("div", { class: "section-title" }, icon("pr", "sm"), t("onboard.title")),
    h("p", { class: "muted small", style: "margin-bottom:12px" }, t("onboard.hint")), button, status);
}

async function viewSettings() {
  const head = h("div", { class: "page-head" }, h("div", {}, h("h1", {}, t("settings.title")), h("p", { class: "lead" }, t("settings.lead"))));
  if (!me) {
    render(head, emptyState("settings", t("login.required"), t("err.sign_in_required"), loginLink()));
    return;
  }
  loading("detail");
  const data = await api("/settings");
  const cards = data.installations.map((inst) => h("div", { class: "card" },
    h("div", { class: "card-head" },
      h("h2", { class: "card-title" }, icon("github"), inst.account),
      h("div", { class: "summary-meta", style: "margin:0" },
        h("span", { class: "chip" }, inst.type === "Organization" ? t("settings.org") : t("settings.personal")),
        h("span", { class: "chip" }, t("settings.repos", inst.repos ?? "—")),
        h("span", { class: `badge ${inst.gemini_key === "own" ? "v-pass" : "lvl-low"}` }, icon("key", "sm"),
          inst.gemini_key === "own" ? t("settings.key_own") : t("settings.key_service")))),
    usageBlock(inst.used_today, inst.daily_limit),
    inst.can_manage ? [keySection(inst), onboardSection(inst)]
      : h("div", { class: "section" }, h("p", { class: "muted small" }, icon("lock", "sm"), " ", t("settings.admin_only")))));
  render(head, h("div", { class: "stack" },
    h("div", { class: "callout" }, icon("info"), h("div", {}, h("p", {}, t("settings.who_pays")), h("p", {}, t("settings.byok")),
      installUrl() ? h("div", { class: "actions" }, h("a", { class: "btn secondary sm", href: installUrl(), target: "_blank", rel: "noopener" },
        icon("github", "sm"), t("settings.change_repos"), icon("external", "sm"))) : null)),
    cards.length ? cards : emptyState("github", t("settings.no_installs"), "", installUrl()
      ? h("a", { class: "btn", href: installUrl(), target: "_blank", rel: "noopener" }, t("home.install")) : null),
    h("div", { class: "card" }, cardTitle("upload", t("settings.manual")),
      h("p", { class: "muted small", style: "margin-bottom:8px" }, t("settings.manual_hint")),
      usageBlock(data.manual.used_today, data.manual.daily_limit))));
}

function viewLoginError(params) {
  const reason = params.get("reason");
  const text = ["state", "denied", "github"].includes(reason) ? t(`login.${reason}`) : t("login.unknown");
  render(emptyState("lock", t("login.failed"), text, h("a", { class: "btn", href: `${API}/auth/login` }, icon("github"), t("login.retry"))));
}

// ------------------------------------------------------------------ router

async function router() {
  const hash = location.hash.replace(/^#\/?/, "");
  const [path, query = ""] = hash.split("?");
  const params = new URLSearchParams(query);
  const [section, ...rest] = path.split("/");
  renderChrome();
  try {
    if (section === "login") {
      // Token arrives in the fragment (never sent to servers); move it to storage and clean the URL.
      setToken(params.get("token"));
      history.replaceState(null, "", "#/");
      await loadMe();
      await viewHome();
    } else if (section === "login-error") viewLoginError(params);
    else if (section === "repo" && rest.length >= 2) await viewRepo(decodeURIComponent(rest.join("/")), params.get("a"));
    else if (section === "analysis" && rest[0]) await viewAnalysis(rest[0]);
    else if (section === "upload") viewUpload();
    else if (section === "settings") await viewSettings();
    else await viewHome();
  } catch (err) {
    showError(err, router);
  }
  window.scrollTo(0, 0);
}

applyTheme(themeMode());
renderChrome();
window.addEventListener("hashchange", router);
(location.hash.startsWith("#/login?") ? Promise.resolve() : loadMe()).then(router);

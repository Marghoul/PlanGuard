// PlanGuard dashboard: plain ES module, no build step.
// All dynamic text goes through textContent; only Mermaid's sanitized SVG is inserted as markup.

const CONFIG = window.PLANGUARD_CONFIG || { apiUrl: "", environment: "local" };
const API = (CONFIG.apiUrl || "").replace(/\/$/, "");
const MERMAID_URL = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs";
const app = document.getElementById("app");

// ------------------------------------------------------------------ i18n

const I18N = {
  en: {
    "nav.repos": "Repositories", "nav.upload": "Upload plan", "nav.settings": "Settings",
    "footer": "Risks are found by deterministic rules; AI (Gemini) only explains them.",
    "auth.login": "Sign in with GitHub", "auth.logout": "Sign out", "auth.settings": "Settings",
    "level.low": "low", "level.medium": "medium", "level.high": "high", "level.critical": "critical",
    "verdict.pass": "safe to apply", "verdict.warn": "apply with caution", "verdict.block": "merge blocked",
    "action.create": "create", "action.update": "change", "action.replace": "replace", "action.delete": "destroy",
    "ai.service": "service quota", "ai.byok": "your organisation's key",
    "ai.cache": "cached — Gemini was not called again",
    "ai.quota": "daily Gemini limit reached — rule texts shown",
    "ai.disabled": "Gemini is not configured — rule texts shown", "ai.error": "Gemini did not answer — rule texts shown",
    "per_month": "/mo", "loading": "Loading…", "error": "Error: ",
    "api_missing": "API is not configured: config.js has no apiUrl (local mode).",
    "home.title": "Terraform change risks",
    "home.lead": "Every pull request with Terraform is checked by security, reliability and cost rules. This is the history per repository.",
    "home.signed_in": (login, n) => `Signed in as ${login}: you see only your own data — ${n} repositories your GitHub account can access through the PlanGuard App, and your manual uploads.`,
    "home.connect": "Connect repositories", "home.connect_hint": " — pick repositories on GitHub; PlanGuard will check their PRs.",
    "home.public_only": "Every user sees only their own repositories and analyses. ", "home.sign_in_link": "Sign in with GitHub",
    "home.sign_in_hint": " to see yours and to upload plans manually.",
    "home.install": "Install the PlanGuard App",
    "home.empty": "No analyses visible to you yet. Open a PR that changes Terraform or ", "home.empty_upload": "upload a plan manually",
    "repo.private": "private", "repo.app_off": "App disconnected", "repo.setup_pr": "setup PR ↗", "repo.no_analyses": "no analyses",
    "th.repo": "Repository", "th.last_risk": "Latest risk", "th.verdict": "Verdict", "th.cost": "Cost", "th.analyses": "Analyses",
    "th.updated": "Updated", "th.when": "When", "th.risk": "Risk", "th.findings": "Findings",
    "th.resource": "Resource", "th.action": "Action", "th.before": "Before", "th.after": "After", "th.delta": "Δ $/mo",
    "trend.title": "Risk score trend", "trend.aria": "Risk score trend", "trend.threshold": "block threshold", "no_data": "No data",
    "back.repos": "← All repositories", "back": "← Back",
    "diagram.failed": "Could not render the diagram: ", "diagram.loading": "Drawing the diagram…",
    "diagram.title": "Change diagram", "diagram.risky": " ⚠ — has findings",
    "finding.rule_text": "Rule text", "finding.fix": "Suggested fix",
    "analysis.risk": (level) => `Risk: ${level}`, "analysis.threshold": (n) => `threshold ${n}`,
    "analysis.changes": (c) => ` · +${c.create || 0} create · ~${c.update || 0} change · ±${c.replace || 0} replace · −${c.delete || 0} destroy`,
    "analysis.ai": "AI summary", "analysis.model": (m) => `model: ${m}`,
    "analysis.ai_other_lang": "AI text is in the language of the report",
    "analysis.findings": (n) => `Findings (${n})`, "analysis.none": "No risks found 🎉", "analysis.cost": "Cost",
    "upload.title": "Manual plan upload",
    "upload.need_login": "Only signed-in users can upload plans: the result is stored in your personal history.",
    "upload.lead": (login) => `Fallback entry point in case GitHub is unavailable. The result goes to your personal history manual/${login}; no PR comment is created.`,
    "upload.label": "Label ", "upload.file": "plan.json file ", "upload.submit": "Analyse",
    "upload.not_json": "This is not JSON. Use the output of terraform show -json tfplan.", "upload.running": "Analysing…",
    "usage.unlimited": (n) => `Explanations today: ${n} (no limit — own key)`,
    "usage.limited": (n, l) => `Gemini explanations today: ${n} of ${l}. After the limit rule texts are shown; the verdict does not change.`,
    "key.placeholder": "Gemini API key", "key.replace": "Replace key", "key.save": "Save key", "key.checking": "Checking the key with Google…",
    "key.remove": "Remove own key and go back to the service quota",
    "onboard.sending": "Sending request…", "onboard.button": "Send setup PR",
    "onboard.hint": "PlanGuard will open a PR with a ready workflow in repositories with Terraform where it is not set up yet. You only press Merge.",
    "settings.title": "Settings", "settings.org": "organisation", "settings.personal": "personal account",
    "settings.repos": (n) => `Repositories in the installation: ${n} · Gemini key: `,
    "settings.key_own": "own (organisation quota is used)", "settings.key_service": "PlanGuard service",
    "settings.admin_only": "The key can be changed by the account owner or an organisation admin.",
    "settings.who_pays": "Whose tokens are spent: by default the shared service quota with a daily limit per installation and a cache of repeated explanations. ",
    "settings.byok": "An organisation can set its own Gemini key: then its quota is used and the limit is lifted. The key is stored encrypted in AWS SSM and is never shown.",
    "settings.change_repos": "Change connected repositories on GitHub ↗",
    "settings.no_installs": "The PlanGuard App is not installed on any account available to you yet.",
    "settings.manual": "Manual uploads",
    "login.failed": "Sign-in failed: ", "login.retry": "Try again", "login.unknown": "unknown error",
    "login.state": "the sign-in link expired or was tampered with", "login.denied": "access was not granted on GitHub",
    "login.github": "GitHub did not answer",
    "err.sign_in_required": "Sign in with GitHub to see this page: everyone sees only their own repositories.", "err.not_admin": "Only the account owner or an organisation admin can do this.",
    "err.bad_key_format": "The key has an invalid format.", "err.key_rejected": "Google rejected this key.",
    "err.login_not_configured": "Sign in with GitHub is not configured yet.",
    "ok.onboarding_queued": "PlanGuard will open a setup PR in repositories where it is not set up yet (usually within a minute).",
    "locale": "en-GB",
  },
  ru: {
    "nav.repos": "Репозитории", "nav.upload": "Загрузить план", "nav.settings": "Настройки",
    "footer": "Риски находят детерминированные правила, ИИ (Gemini) только объясняет их.",
    "auth.login": "Войти через GitHub", "auth.logout": "Выйти", "auth.settings": "Настройки",
    "level.low": "низкий", "level.medium": "средний", "level.high": "высокий", "level.critical": "критический",
    "verdict.pass": "можно применять", "verdict.warn": "с осторожностью", "verdict.block": "merge заблокирован",
    "action.create": "создать", "action.update": "изменить", "action.replace": "пересоздать", "action.delete": "удалить",
    "ai.service": "квота сервиса", "ai.byok": "ключ вашей организации",
    "ai.cache": "из кэша — Gemini повторно не вызывался",
    "ai.quota": "дневной лимит Gemini исчерпан — показаны тексты правил",
    "ai.disabled": "Gemini не настроен — показаны тексты правил", "ai.error": "Gemini не ответил — показаны тексты правил",
    "per_month": "/мес", "loading": "Загрузка…", "error": "Ошибка: ",
    "api_missing": "API не настроен: config.js без apiUrl (локальный режим).",
    "home.title": "Риски Terraform-изменений",
    "home.lead": "Каждый pull request с Terraform проверяется правилами безопасности, надёжности и стоимости. Здесь история по репозиториям.",
    "home.signed_in": (login, n) => `Вы вошли как ${login}: видны только ваши данные — ${n} репозиториев, доступных вашему GitHub-аккаунту через PlanGuard App, и ваши ручные загрузки.`,
    "home.connect": "Подключить репозитории", "home.connect_hint": " — выберите репозитории на GitHub, PlanGuard начнёт проверять их PR.",
    "home.public_only": "Каждый пользователь видит только свои репозитории и анализы. ", "home.sign_in_link": "Войдите через GitHub",
    "home.sign_in_hint": ", чтобы увидеть свои и загружать планы вручную.",
    "home.install": "Установить PlanGuard App",
    "home.empty": "Пока нет видимых вам анализов. Откройте PR с изменением Terraform или ", "home.empty_upload": "загрузите план вручную",
    "repo.private": "приватный", "repo.app_off": "App отключён", "repo.setup_pr": "PR с настройкой ↗", "repo.no_analyses": "нет анализов",
    "th.repo": "Репозиторий", "th.last_risk": "Последний риск", "th.verdict": "Вердикт", "th.cost": "Стоимость", "th.analyses": "Анализов",
    "th.updated": "Обновлено", "th.when": "Когда", "th.risk": "Риск", "th.findings": "Находок",
    "th.resource": "Ресурс", "th.action": "Действие", "th.before": "Было", "th.after": "Стало", "th.delta": "Δ $/мес",
    "trend.title": "Тренд риск-скора", "trend.aria": "Тренд риск-скора", "trend.threshold": "порог блокировки", "no_data": "Нет данных",
    "back.repos": "← Все репозитории", "back": "← Назад",
    "diagram.failed": "Не удалось отрисовать диаграмму: ", "diagram.loading": "Рисую диаграмму…",
    "diagram.title": "Диаграмма изменений", "diagram.risky": " ⚠ — есть находки",
    "finding.rule_text": "Текст правила", "finding.fix": "Предложение исправления",
    "analysis.risk": (level) => `Риск: ${level}`, "analysis.threshold": (n) => `порог ${n}`,
    "analysis.changes": (c) => ` · +${c.create || 0} создать · ~${c.update || 0} изменить · ±${c.replace || 0} пересоздать · −${c.delete || 0} удалить`,
    "analysis.ai": "Вывод ИИ", "analysis.model": (m) => `модель: ${m}`,
    "analysis.ai_other_lang": "текст ИИ — на языке отчёта",
    "analysis.findings": (n) => `Находки (${n})`, "analysis.none": "Рисков не найдено 🎉", "analysis.cost": "Стоимость",
    "upload.title": "Ручная загрузка плана",
    "upload.need_login": "Загружать планы вручную могут только вошедшие пользователи: результат сохраняется в вашей личной истории.",
    "upload.lead": (login) => `Запасной вход на случай, если GitHub недоступен. Результат попадёт в вашу личную историю manual/${login}, комментарий в PR не создаётся.`,
    "upload.label": "Метка ", "upload.file": "Файл plan.json ", "upload.submit": "Проанализировать",
    "upload.not_json": "Это не JSON. Нужен вывод terraform show -json tfplan.", "upload.running": "Анализирую…",
    "usage.unlimited": (n) => `Сегодня объяснений: ${n} (без лимита — свой ключ)`,
    "usage.limited": (n, l) => `Сегодня объяснений Gemini: ${n} из ${l}. После лимита показываются тексты правил, вердикт не меняется.`,
    "key.placeholder": "Ключ Gemini API", "key.replace": "Заменить ключ", "key.save": "Сохранить ключ", "key.checking": "Проверяю ключ в Google…",
    "key.remove": "Удалить свой ключ и вернуться к квоте сервиса",
    "onboard.sending": "Отправляю запрос…", "onboard.button": "Прислать PR с настройкой",
    "onboard.hint": "PlanGuard откроет PR с готовым workflow в репозиториях с Terraform, где он ещё не подключён. Останется нажать Merge.",
    "settings.title": "Настройки", "settings.org": "организация", "settings.personal": "личный аккаунт",
    "settings.repos": (n) => `Репозиториев в установке: ${n} · Ключ Gemini: `,
    "settings.key_own": "свой (тратится квота организации)", "settings.key_service": "сервиса PlanGuard",
    "settings.admin_only": "Ключ может менять владелец аккаунта или администратор организации.",
    "settings.who_pays": "Чьи токены тратятся: по умолчанию — общая квота сервиса с дневным лимитом на установку и кэшем повторных объяснений. ",
    "settings.byok": "Организация может указать свой ключ Gemini: тогда тратится её квота, а лимит снимается. Ключ хранится зашифрованным в AWS SSM и никогда не показывается.",
    "settings.change_repos": "Изменить список подключённых репозиториев на GitHub ↗",
    "settings.no_installs": "PlanGuard App пока не установлен ни в одном доступном вам аккаунте.",
    "settings.manual": "Ручные загрузки",
    "login.failed": "Не удалось войти: ", "login.retry": "Попробовать ещё раз", "login.unknown": "неизвестная ошибка",
    "login.state": "истекла или подделана ссылка входа", "login.denied": "доступ не разрешён на GitHub",
    "login.github": "GitHub не ответил",
    "err.sign_in_required": "Войдите через GitHub, чтобы увидеть эту страницу: каждый видит только свои репозитории.", "err.not_admin": "Это может сделать только владелец аккаунта или администратор организации.",
    "err.bad_key_format": "Ключ имеет неверный формат.", "err.key_rejected": "Google не принял этот ключ.",
    "err.login_not_configured": "Вход через GitHub ещё не настроен.",
    "ok.onboarding_queued": "PlanGuard откроет PR с настройкой в репозиториях, где он ещё не подключён (обычно в течение минуты).",
    "locale": "ru-RU",
  },
};

const LANG_KEY = "planguard.lang";

function initialLang() {
  try {
    const saved = localStorage.getItem(LANG_KEY);
    if (saved === "en" || saved === "ru") return saved;
  } catch { /* storage blocked */ }
  return (navigator.language || "").toLowerCase().startsWith("ru") ? "ru" : "en";
}

let LANG = initialLang();

function t(key, ...args) {
  const value = I18N[LANG][key] ?? I18N.en[key] ?? key;
  return typeof value === "function" ? value(...args) : value;
}

function setLang(lang) {
  LANG = lang;
  try { localStorage.setItem(LANG_KEY, lang); } catch { /* storage blocked */ }
  applyStaticTexts();
  renderAuth();
  router();
}

function applyStaticTexts() {
  document.documentElement.lang = LANG;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  const switcher = document.getElementById("lang");
  if (switcher) {
    switcher.replaceChildren(...["en", "ru"].map((code) => h("button", {
      type: "button", class: code === LANG ? "active" : "", "aria-pressed": String(code === LANG),
      onclick: () => code !== LANG && setLang(code),
    }, code.toUpperCase())));
  }
}

// Texts of a finding in the UI language (older analyses only have one language).
const ftext = (f, field) => (f.texts && f.texts[LANG] && f.texts[LANG][field]) || f[field];

// ------------------------------------------------------------------ helpers

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

function svg(tag, attrs = {}, ...children) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  for (const child of children.flat()) if (child) el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  return el;
}

// ------------------------------------------------------------------ session ("Sign in with GitHub")

const TOKEN_KEY = "planguard.session";
let me = null; // { login, name, avatar_url, installations, repos, install_url }

function getToken() {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
}

function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch { /* storage blocked: session lasts until reload */ }
}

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
  if (!res.ok) throw Object.assign(new Error(errorText(data, res.status)), { status: res.status });
  return data;
}

async function loadMe() {
  me = null;
  if (getToken()) {
    try { me = await api("/me"); } catch { me = null; }
  }
  renderAuth();
}

function installUrl() {
  return (me && me.install_url) || (CONFIG.githubAppSlug ? `https://github.com/apps/${CONFIG.githubAppSlug}/installations/new` : "");
}

function renderAuth() {
  const box = document.getElementById("auth");
  if (!box) return;
  if (me) {
    box.replaceChildren(
      h("a", { href: "#/settings", class: "user", title: t("auth.settings") },
        me.avatar_url ? h("img", { src: me.avatar_url, alt: "", width: 24, height: 24 }) : null, me.login),
      h("button", { class: "link", type: "button", onclick: logout }, t("auth.logout")));
  } else {
    box.replaceChildren(h("a", { class: "btn", href: `${API}/auth/login` }, t("auth.login")));
  }
}

async function logout() {
  try { await api("/auth/logout", { method: "POST" }); } catch { /* already gone */ }
  setToken(null);
  me = null;
  renderAuth();
  location.hash = "#/";
}

const money = (v) => `${Number(v) >= 0 ? "+" : "−"}$${Math.abs(Number(v || 0)).toFixed(2)}${t("per_month")}`;
const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString(t("locale"), { dateStyle: "medium", timeStyle: "short" }) : "—");

function badge(level, score) {
  return h("span", { class: `badge lvl-${level}` }, `${score}/100 · ${t(`level.${level}`)}`);
}

function verdictPill(verdict) {
  return h("span", { class: `pill v-${verdict}` }, t(`verdict.${verdict}`));
}

function loading() {
  app.replaceChildren(h("p", { class: "muted" }, t("loading")));
}

function showError(err) {
  if (err.status === 401 && !me) {
    app.replaceChildren(h("div", { class: "card notice" }, h("p", {}, err.message),
      h("a", { class: "btn", href: `/auth/login` }, t("auth.login"))));
    return;
  }
  app.replaceChildren(h("div", { class: "card error" }, h("strong", {}, t("error")), err.message || String(err)));
}

// ------------------------------------------------------------------ views

function connectCard() {
  const url = installUrl();
  if (me) {
    return h("div", { class: "card notice" },
      h("p", {}, t("home.signed_in", me.login, (me.repos || []).length)),
      url ? h("p", {}, h("a", { class: "btn", href: url, target: "_blank", rel: "noopener" }, t("home.connect")),
        t("home.connect_hint")) : null);
  }
  return h("div", { class: "card notice" },
    h("p", {}, t("home.public_only"), h("a", { href: `${API}/auth/login` }, t("home.sign_in_link")), t("home.sign_in_hint")),
    url ? h("p", {}, h("a", { class: "btn", href: url, target: "_blank", rel: "noopener" }, t("home.install"))) : null);
}

function repoState(r) {
  if (r.installed === false) return h("span", { class: "muted small" }, t("repo.app_off"));
  if (r.onboarding_pr && !r.last_analysis_id) {
    return h("a", { class: "small", href: r.onboarding_pr, target: "_blank", rel: "noopener" }, t("repo.setup_pr"));
  }
  return null;
}

const headRow = (keys) => h("thead", {}, h("tr", {}, keys.map((k) => h("th", {}, k.startsWith("th.") ? t(k) : k))));

async function viewHome() {
  loading();
  const { repos } = await api("/repos");
  const intro = h("section", { class: "hero" }, h("h1", {}, t("home.title")), h("p", { class: "muted" }, t("home.lead")));
  if (!me) {
    app.replaceChildren(intro, connectCard());
    return;
  }
  if (!repos.length) {
    app.replaceChildren(intro, connectCard(), h("div", { class: "card" }, t("home.empty"),
      h("a", { href: "#/upload" }, t("home.empty_upload")), "."));
    return;
  }
  const rows = repos.map((r) => h("tr", {},
    h("td", {}, r.private !== false ? h("span", { title: t("repo.private"), class: "lock" }, "🔒 ") : null,
      h("a", { href: `#/repo/${r.repo}` }, r.repo), " ", repoState(r)),
    h("td", {}, r.last_analysis_id ? badge(r.last_level, r.last_score) : h("span", { class: "muted" }, t("repo.no_analyses"))),
    h("td", {}, r.last_verdict ? verdictPill(r.last_verdict) : "—"),
    h("td", { class: "num" }, r.last_analysis_id ? money(r.last_cost_delta) : "—"),
    h("td", { class: "num" }, r.analyses || 0),
    h("td", {}, r.last_analysis_id ? h("a", { href: `#/analysis/${r.last_analysis_id}` }, fmtDate(r.updated_at)) : "—")));
  app.replaceChildren(intro, connectCard(), h("div", { class: "card table-wrap" }, h("table", {},
    headRow(["th.repo", "th.last_risk", "th.verdict", "th.cost", "th.analyses", "th.updated"]),
    h("tbody", {}, rows))));
}

function trendChart(items) {
  const points = [...items].reverse();
  const W = 720, H = 220, P = 32;
  const x = (i) => P + (points.length === 1 ? (W - 2 * P) / 2 : (i * (W - 2 * P)) / (points.length - 1));
  const y = (s) => H - P - (Number(s) / 100) * (H - 2 * P);
  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "trend", role: "img", "aria-label": t("trend.aria") });
  for (const s of [0, 40, 70, 100]) {
    chart.append(svg("line", { x1: P, x2: W - P, y1: y(s), y2: y(s), class: s === 40 ? "threshold" : "grid" }));
    chart.append(svg("text", { x: 4, y: y(s) + 4, class: "axis" }, String(s)));
  }
  chart.append(svg("text", { x: W - P, y: y(40) - 6, class: "axis", "text-anchor": "end" }, t("trend.threshold")));
  if (points.length > 1) {
    chart.append(svg("polyline", { points: points.map((p, i) => `${x(i)},${y(p.score)}`).join(" "), class: "line" }));
  }
  points.forEach((p, i) => {
    const dot = svg("circle", { cx: x(i), cy: y(p.score), r: 6, class: `dot lvl-${p.level}` },
      svg("title", {}, `${p.score}/100 · ${fmtDate(p.created_at)}${p.pr ? ` · PR #${p.pr}` : ""}`));
    chart.append(svg("a", { href: `#/analysis/${p.analysis_id}` }, dot));
  });
  return chart;
}

async function viewRepo(repo) {
  loading();
  const { items } = await api(`/history?repo=${encodeURIComponent(repo)}&limit=50`);
  const rows = items.map((it) => h("tr", {},
    h("td", {}, h("a", { href: `#/analysis/${it.analysis_id}` }, fmtDate(it.created_at))),
    h("td", {}, it.pr ? `#${it.pr}` : "—"),
    h("td", {}, h("code", {}, (it.sha || "").slice(0, 7) || "—")),
    h("td", {}, badge(it.level, it.score)),
    h("td", {}, verdictPill(it.verdict)),
    h("td", { class: "num" }, it.findings_count),
    h("td", { class: "num" }, money(it.cost_delta))));
  app.replaceChildren(
    h("p", {}, h("a", { href: "#/" }, t("back.repos"))),
    h("h1", {}, repo),
    h("div", { class: "card" }, h("h2", {}, t("trend.title")), items.length ? trendChart(items) : h("p", { class: "muted" }, t("no_data"))),
    h("div", { class: "card table-wrap" }, h("table", {},
      headRow(["th.when", "PR", "Commit", "th.risk", "th.verdict", "th.findings", "th.cost"]),
      h("tbody", {}, rows))));
}

let mermaidModule = null;
async function renderMermaid(container, code) {
  try {
    if (!mermaidModule) {
      mermaidModule = (await import(MERMAID_URL)).default;
      const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      mermaidModule.initialize({ startOnLoad: false, securityLevel: "strict", theme: dark ? "dark" : "default", flowchart: { htmlLabels: true } });
    }
    const { svg: markup } = await mermaidModule.render(`m${Date.now()}`, code);
    container.innerHTML = markup; // sanitized by Mermaid (securityLevel: strict)
  } catch (err) {
    container.replaceChildren(h("p", { class: "muted" }, t("diagram.failed") + err.message), h("pre", {}, code));
  }
}

function findingCard(f) {
  const message = ftext(f, "message");
  const explanation = f.ai_explanation || message;
  const fix = f.ai_fix || f.fix;
  return h("article", { class: `finding sev-${f.severity}` },
    h("header", {},
      h("span", { class: `sev sev-${f.severity}` }, f.severity),
      h("code", {}, f.rule_id),
      h("strong", {}, ftext(f, "title"))),
    h("p", { class: "addr" }, h("code", {}, f.address), f.action && f.action !== "noop" ? ` · ${t(`action.${f.action}`)}` : ""),
    h("p", {}, explanation),
    f.ai_explanation ? h("details", {}, h("summary", {}, t("finding.rule_text")), h("p", { class: "muted" }, message)) : null,
    fix ? h("details", { open: true }, h("summary", {}, t("finding.fix")), h("pre", {}, h("code", {}, fix))) : null);
}

function renderAnalysis(result, meta = {}) {
  const c = result.changes || {};
  const head = h("div", { class: "card summary" },
    h("div", { class: "score-ring", style: `--score:${result.score}`, "data-level": result.level }, h("span", {}, result.score), h("small", {}, "/100")),
    h("div", {},
      h("h1", {}, t("analysis.risk", t(`level.${result.level}`))),
      h("p", {}, verdictPill(result.verdict), " ", h("span", { class: "muted" }, t("analysis.threshold", result.block_threshold))),
      h("p", { class: "muted" },
        meta.repo ? [h("a", { href: `#/repo/${meta.repo}` }, meta.repo), meta.pr ? ` · PR #${meta.pr}` : "", meta.sha ? ` · ${meta.sha.slice(0, 7)}` : "", " · "] : "",
        fmtDate(meta.created_at)),
      h("p", {}, h("strong", {}, money(result.cost.monthly_delta)), t("analysis.changes", c)),
      meta.run_url ? h("p", {}, h("a", { href: meta.run_url, target: "_blank", rel: "noopener" }, "GitHub Actions run ↗")) : null));

  const sourceLabel = result.ai_source && I18N[LANG][`ai.${result.ai_source}`] ? t(`ai.${result.ai_source}`) : "";
  const aiLang = result.ai && (result.ai.lang || result.lang);
  const otherLang = aiLang && aiLang !== LANG ? ` · ${t("analysis.ai_other_lang")}` : "";
  const ai = result.ai && result.ai.summary
    ? h("div", { class: "card ai" }, h("h2", {}, t("analysis.ai")), h("p", {}, result.ai.summary),
      h("p", { class: "muted small" }, t("analysis.model", result.ai.model) + (sourceLabel ? " · " + sourceLabel : "") + otherLang))
    : (sourceLabel && result.findings.length ? h("div", { class: "card notice" }, h("p", { class: "muted" }, sourceLabel)) : null);

  const findings = h("div", { class: "card" }, h("h2", {}, t("analysis.findings", result.findings.length)),
    result.findings.length ? result.findings.map(findingCard) : h("p", {}, t("analysis.none")));

  const diagram = h("div", { class: "mermaid-box" }, h("p", { class: "muted" }, t("diagram.loading")));
  const diagramCard = h("div", { class: "card" }, h("h2", {}, t("diagram.title")),
    h("p", { class: "legend" },
      h("span", { class: "lg create" }, t("action.create")), h("span", { class: "lg update" }, t("action.update")),
      h("span", { class: "lg replace" }, t("action.replace")), h("span", { class: "lg delete" }, t("action.delete")), t("diagram.risky")),
    diagram);

  const costNote = (result.cost.notes && result.cost.notes[LANG]) || result.cost.note;
  const costCard = result.cost.items.length ? h("div", { class: "card table-wrap" }, h("h2", {}, t("analysis.cost")),
    h("table", {}, headRow(["th.resource", "th.action", "th.before", "th.after", "th.delta"]),
      h("tbody", {}, result.cost.items.map((i) => h("tr", {},
        h("td", {}, h("code", {}, i.address)), h("td", {}, t(`action.${i.action}`)),
        h("td", { class: "num" }, i.before ?? "—"), h("td", { class: "num" }, i.after ?? "—"),
        h("td", { class: "num" }, (i.delta >= 0 ? "+" : "") + i.delta.toFixed(2)))))),
    h("p", { class: "muted small" }, costNote)) : null;

  // replaceChildren() would print null as text: drop the optional cards that are absent.
  app.replaceChildren(...[h("p", {}, h("a", { href: meta.repo ? `#/repo/${meta.repo}` : "#/" }, t("back"))),
    head, ai, findings, diagramCard, costCard].filter(Boolean));
  renderMermaid(diagram, result.mermaid);
}

async function viewAnalysis(id) {
  loading();
  const { meta, result } = await api(`/analysis/${encodeURIComponent(id)}`);
  renderAnalysis(result, meta);
}

function viewUpload() {
  if (!me) {
    app.replaceChildren(h("div", { class: "card" }, h("h1", {}, t("upload.title")),
      h("p", {}, t("upload.need_login")),
      h("a", { class: "btn", href: `${API}/auth/login` }, t("auth.login"))));
    return;
  }
  const textarea = h("textarea", { rows: 12, placeholder: '{"format_version": "1.2", "resource_changes": [ ... ]}', spellcheck: "false" });
  const label = h("input", { type: "text", value: "demo", maxlength: 60 });
  const status = h("p", { class: "muted" });
  const file = h("input", { type: "file", accept: ".json,application/json", onchange: async (e) => {
    const f = e.target.files[0];
    if (f) textarea.value = await f.text();
  } });
  const submit = h("button", { type: "submit" }, t("upload.submit"));
  const form = h("form", { class: "card upload", onsubmit: async (e) => {
    e.preventDefault();
    let plan;
    try { plan = JSON.parse(textarea.value); } catch { status.textContent = t("upload.not_json"); return; }
    submit.disabled = true;
    status.textContent = t("upload.running");
    try {
      const data = await api("/analyze/manual", { method: "POST", body: JSON.stringify({ label: label.value, plan, lang: LANG }) });
      history.replaceState(null, "", `#/analysis/${data.analysis_id}`);
      renderAnalysis(data.result, { repo: data.repo, created_at: new Date().toISOString() });
    } catch (err) {
      status.textContent = t("error") + err.message;
      submit.disabled = false;
    }
  } },
    h("h1", {}, t("upload.title")),
    h("p", { class: "muted" }, t("upload.lead", me.login)),
    h("pre", {}, h("code", {}, "terraform plan -out tfplan\nterraform show -json tfplan > plan.json")),
    h("label", {}, t("upload.label"), label),
    h("label", {}, t("upload.file"), file),
    textarea, submit, status);
  app.replaceChildren(form);
}

function usageBar(used, limit) {
  if (!limit) return h("p", { class: "muted small" }, t("usage.unlimited", used));
  const pct = Math.min(100, Math.round((used / limit) * 100));
  return h("div", {},
    h("div", { class: "usage", role: "progressbar", "aria-valuenow": used, "aria-valuemax": limit },
      h("span", { style: `width:${pct}%`, class: pct >= 100 ? "full" : "" })),
    h("p", { class: "muted small" }, t("usage.limited", used, limit)));
}

function keyForm(inst, onChange) {
  const input = h("input", { type: "password", placeholder: t("key.placeholder"), autocomplete: "off", spellcheck: "false" });
  const status = h("p", { class: "muted small" });
  const save = h("button", { type: "submit" }, inst.gemini_key === "own" ? t("key.replace") : t("key.save"));
  const form = h("form", { class: "keyform", onsubmit: async (e) => {
    e.preventDefault();
    save.disabled = true;
    status.textContent = t("key.checking");
    try {
      await api("/settings/gemini-key", { method: "PUT", body: JSON.stringify({ installation_id: inst.id, key: input.value.trim() }) });
      input.value = "";
      onChange();
    } catch (err) {
      status.textContent = t("error") + err.message;
      save.disabled = false;
    }
  } }, input, save, status);
  const remove = inst.gemini_key === "own" ? h("button", { type: "button", class: "link danger", onclick: async () => {
    try {
      await api(`/settings/gemini-key?installation_id=${inst.id}`, { method: "DELETE" });
      onChange();
    } catch (err) { status.textContent = t("error") + err.message; }
  } }, t("key.remove")) : null;
  return h("div", {}, form, remove);
}

function onboardButton(inst) {
  const status = h("p", { class: "muted small" });
  const button = h("button", { type: "button", onclick: async () => {
    button.disabled = true;
    status.textContent = t("onboard.sending");
    try {
      const data = await api("/settings/onboard", { method: "POST", body: JSON.stringify({ installation_id: inst.id }) });
      status.textContent = (data.code && I18N[LANG][`ok.${data.code}`]) || data.message;
    } catch (err) {
      status.textContent = t("error") + err.message;
      button.disabled = false;
    }
  } }, t("onboard.button"));
  return h("div", { class: "onboard" }, h("p", { class: "muted small" }, t("onboard.hint")), button, status);
}

async function viewSettings() {
  if (!me) {
    app.replaceChildren(h("div", { class: "card" }, h("h1", {}, t("settings.title")),
      h("a", { class: "btn", href: `${API}/auth/login` }, t("auth.login"))));
    return;
  }
  loading();
  const data = await api("/settings");
  const cards = data.installations.map((inst) => h("div", { class: "card" },
    h("h2", {}, `${inst.account} `, h("span", { class: "muted small" }, inst.type === "Organization" ? t("settings.org") : t("settings.personal"))),
    h("p", { class: "muted" }, t("settings.repos", inst.repos ?? "—"),
      h("strong", {}, inst.gemini_key === "own" ? t("settings.key_own") : t("settings.key_service"))),
    usageBar(inst.used_today, inst.daily_limit),
    inst.can_manage
      ? [keyForm(inst, viewSettings), onboardButton(inst)]
      : h("p", { class: "muted small" }, t("settings.admin_only"))));
  app.replaceChildren(
    h("h1", {}, t("settings.title")),
    h("div", { class: "card notice" },
      h("p", {}, t("settings.who_pays"), t("settings.byok")),
      installUrl() ? h("p", {}, h("a", { href: installUrl(), target: "_blank", rel: "noopener" }, t("settings.change_repos"))) : null),
    // replaceChildren() does not flatten arrays: spread the cards, otherwise they are stringified.
    ...(cards.length ? cards : [h("div", { class: "card" }, t("settings.no_installs"))]),
    h("div", { class: "card" }, h("h2", {}, t("settings.manual")), usageBar(data.manual.used_today, data.manual.daily_limit)));
}

function viewLoginError(params) {
  const reason = params.get("reason");
  const text = ["state", "denied", "github"].includes(reason) ? t(`login.${reason}`) : t("login.unknown");
  app.replaceChildren(h("div", { class: "card error" }, h("p", {}, t("login.failed"), text, "."),
    h("a", { class: "btn", href: `${API}/auth/login` }, t("login.retry"))));
}

// ------------------------------------------------------------------ router

async function router() {
  const hash = location.hash.replace(/^#\/?/, "");
  const [path, query = ""] = hash.split("?");
  const params = new URLSearchParams(query);
  const [section, ...rest] = path.split("/");
  try {
    if (section === "login") {
      // Token arrives in the fragment (never sent to servers); move it to storage and clean the URL.
      setToken(params.get("token"));
      history.replaceState(null, "", "#/");
      await loadMe();
      await viewHome();
    } else if (section === "login-error") viewLoginError(params);
    else if (section === "repo" && rest.length >= 2) await viewRepo(decodeURIComponent(rest.join("/")));
    else if (section === "analysis" && rest[0]) await viewAnalysis(rest[0]);
    else if (section === "upload") viewUpload();
    else if (section === "settings") await viewSettings();
    else await viewHome();
  } catch (err) {
    showError(err);
  }
  window.scrollTo(0, 0);
}

document.getElementById("env").textContent = CONFIG.environment || "";
applyStaticTexts();
window.addEventListener("hashchange", router);
(location.hash.startsWith("#/login?") ? Promise.resolve() : loadMe()).then(router);

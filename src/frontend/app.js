// PlanGuard dashboard: plain ES module, no build step.
// All dynamic text goes through textContent; only Mermaid's sanitized SVG is inserted as markup.

const CONFIG = window.PLANGUARD_CONFIG || { apiUrl: "", environment: "local" };
const API = (CONFIG.apiUrl || "").replace(/\/$/, "");
const MERMAID_URL = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs";
const app = document.getElementById("app");

const LEVEL_LABEL = { low: "низкий", medium: "средний", high: "высокий", critical: "критический" };
const VERDICT_LABEL = { pass: "можно применять", warn: "с осторожностью", block: "merge заблокирован" };
const ACTION_LABEL = { create: "создать", update: "изменить", replace: "пересоздать", delete: "удалить" };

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

async function api(path, options = {}) {
  if (!API) throw new Error("API не настроен: config.js без apiUrl (локальный режим).");
  const res = await fetch(API + path, { ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

const money = (v) => `${Number(v) >= 0 ? "+" : "−"}$${Math.abs(Number(v || 0)).toFixed(2)}/мес`;
const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString("ru-RU", { dateStyle: "medium", timeStyle: "short" }) : "—");

function badge(level, score) {
  return h("span", { class: `badge lvl-${level}` }, `${score}/100 · ${LEVEL_LABEL[level] || level}`);
}

function verdictPill(verdict) {
  return h("span", { class: `pill v-${verdict}` }, VERDICT_LABEL[verdict] || verdict);
}

function loading(text = "Загрузка…") {
  app.replaceChildren(h("p", { class: "muted" }, text));
}

function showError(err) {
  app.replaceChildren(h("div", { class: "card error" }, h("strong", {}, "Ошибка: "), err.message || String(err)));
}

// ------------------------------------------------------------------ views

async function viewHome() {
  loading();
  const { repos } = await api("/repos");
  const intro = h("section", { class: "hero" },
    h("h1", {}, "Риски Terraform-изменений"),
    h("p", { class: "muted" }, "Каждый pull request с Terraform проверяется правилами безопасности, надёжности и стоимости. Здесь история по репозиториям."));
  if (!repos.length) {
    app.replaceChildren(intro, h("div", { class: "card" }, "Пока нет анализов. Откройте PR с изменением Terraform или ",
      h("a", { href: "#/upload" }, "загрузите план вручную"), "."));
    return;
  }
  const rows = repos.map((r) => h("tr", {},
    h("td", {}, h("a", { href: `#/repo/${r.repo}` }, r.repo)),
    h("td", {}, badge(r.last_level, r.last_score)),
    h("td", {}, verdictPill(r.last_verdict)),
    h("td", { class: "num" }, money(r.last_cost_delta)),
    h("td", { class: "num" }, r.analyses),
    h("td", {}, h("a", { href: `#/analysis/${r.last_analysis_id}` }, fmtDate(r.updated_at)))));
  app.replaceChildren(intro, h("div", { class: "card table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, ["Репозиторий", "Последний риск", "Вердикт", "Стоимость", "Анализов", "Обновлено"].map((t) => h("th", {}, t)))),
    h("tbody", {}, rows))));
}

function trendChart(items) {
  const points = [...items].reverse();
  const W = 720, H = 220, P = 32;
  const x = (i) => P + (points.length === 1 ? (W - 2 * P) / 2 : (i * (W - 2 * P)) / (points.length - 1));
  const y = (s) => H - P - (Number(s) / 100) * (H - 2 * P);
  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "trend", role: "img", "aria-label": "Тренд риск-скора" });
  for (const s of [0, 40, 70, 100]) {
    chart.append(svg("line", { x1: P, x2: W - P, y1: y(s), y2: y(s), class: s === 40 ? "threshold" : "grid" }));
    chart.append(svg("text", { x: 4, y: y(s) + 4, class: "axis" }, String(s)));
  }
  chart.append(svg("text", { x: W - P, y: y(40) - 6, class: "axis", "text-anchor": "end" }, "порог блокировки"));
  if (points.length > 1) {
    chart.append(svg("polyline", { points: points.map((p, i) => `${x(i)},${y(p.score)}`).join(" "), class: "line" }));
  }
  points.forEach((p, i) => {
    const dot = svg("circle", { cx: x(i), cy: y(p.score), r: 6, class: `dot lvl-${p.level}` },
      svg("title", {}, `${p.score}/100 · ${fmtDate(p.created_at)}${p.pr ? ` · PR #${p.pr}` : ""}`));
    const link = svg("a", { href: `#/analysis/${p.analysis_id}` }, dot);
    chart.append(link);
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
    h("p", {}, h("a", { href: "#/" }, "← Все репозитории")),
    h("h1", {}, repo),
    h("div", { class: "card" }, h("h2", {}, "Тренд риск-скора"), items.length ? trendChart(items) : h("p", { class: "muted" }, "Нет данных")),
    h("div", { class: "card table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Когда", "PR", "Commit", "Риск", "Вердикт", "Находок", "Стоимость"].map((t) => h("th", {}, t)))),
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
    container.replaceChildren(h("p", { class: "muted" }, "Не удалось отрисовать диаграмму: " + err.message), h("pre", {}, code));
  }
}

function findingCard(f) {
  const explanation = f.ai_explanation || f.message;
  const fix = f.ai_fix || f.fix;
  return h("article", { class: `finding sev-${f.severity}` },
    h("header", {},
      h("span", { class: `sev sev-${f.severity}` }, f.severity),
      h("code", {}, f.rule_id),
      h("strong", {}, f.title)),
    h("p", { class: "addr" }, h("code", {}, f.address), f.action && f.action !== "noop" ? ` · ${ACTION_LABEL[f.action] || f.action}` : ""),
    h("p", {}, explanation),
    f.ai_explanation ? h("details", {}, h("summary", {}, "Текст правила"), h("p", { class: "muted" }, f.message)) : null,
    fix ? h("details", { open: true }, h("summary", {}, "Предложение исправления"), h("pre", {}, h("code", {}, fix))) : null);
}

function renderAnalysis(result, meta = {}) {
  const c = result.changes || {};
  const head = h("div", { class: "card summary" },
    h("div", { class: "score-ring", style: `--score:${result.score}` , "data-level": result.level }, h("span", {}, result.score), h("small", {}, "/100")),
    h("div", {},
      h("h1", {}, `Риск: ${LEVEL_LABEL[result.level] || result.level}`),
      h("p", {}, verdictPill(result.verdict), " ", h("span", { class: "muted" }, `порог ${result.block_threshold}`)),
      h("p", { class: "muted" },
        meta.repo ? [h("a", { href: `#/repo/${meta.repo}` }, meta.repo), meta.pr ? ` · PR #${meta.pr}` : "", meta.sha ? ` · ${meta.sha.slice(0, 7)}` : "", " · "] : "",
        fmtDate(meta.created_at)),
      h("p", {}, h("strong", {}, money(result.cost.monthly_delta)), ` · +${c.create || 0} создать · ~${c.update || 0} изменить · ±${c.replace || 0} пересоздать · −${c.delete || 0} удалить`),
      meta.run_url ? h("p", {}, h("a", { href: meta.run_url, target: "_blank", rel: "noopener" }, "GitHub Actions run ↗")) : null));

  const ai = result.ai && result.ai.summary
    ? h("div", { class: "card ai" }, h("h2", {}, "Вывод ИИ"), h("p", {}, result.ai.summary), h("p", { class: "muted small" }, `модель: ${result.ai.model}`))
    : null;

  const findings = h("div", { class: "card" }, h("h2", {}, `Находки (${result.findings.length})`),
    result.findings.length ? result.findings.map(findingCard) : h("p", {}, "Рисков не найдено 🎉"));

  const diagram = h("div", { class: "mermaid-box" }, h("p", { class: "muted" }, "Рисую диаграмму…"));
  const diagramCard = h("div", { class: "card" }, h("h2", {}, "Диаграмма изменений"),
    h("p", { class: "legend" },
      h("span", { class: "lg create" }, "создать"), h("span", { class: "lg update" }, "изменить"),
      h("span", { class: "lg replace" }, "пересоздать"), h("span", { class: "lg delete" }, "удалить"), " ⚠ — есть находки"),
    diagram);

  const costCard = result.cost.items.length ? h("div", { class: "card table-wrap" }, h("h2", {}, "Стоимость"),
    h("table", {}, h("thead", {}, h("tr", {}, ["Ресурс", "Действие", "Было", "Стало", "Δ $/мес"].map((t) => h("th", {}, t)))),
      h("tbody", {}, result.cost.items.map((i) => h("tr", {},
        h("td", {}, h("code", {}, i.address)), h("td", {}, ACTION_LABEL[i.action] || i.action),
        h("td", { class: "num" }, i.before ?? "—"), h("td", { class: "num" }, i.after ?? "—"),
        h("td", { class: "num" }, (i.delta >= 0 ? "+" : "") + i.delta.toFixed(2)))))),
    h("p", { class: "muted small" }, result.cost.note)) : null;

  app.replaceChildren(h("p", {}, h("a", { href: meta.repo ? `#/repo/${meta.repo}` : "#/" }, "← Назад")), head, ai, findings, diagramCard, costCard);
  renderMermaid(diagram, result.mermaid);
}

async function viewAnalysis(id) {
  loading();
  const { meta, result } = await api(`/analysis/${encodeURIComponent(id)}`);
  renderAnalysis(result, meta);
}

function viewUpload() {
  const textarea = h("textarea", { rows: 12, placeholder: '{"format_version": "1.2", "resource_changes": [ ... ]}', spellcheck: "false" });
  const label = h("input", { type: "text", value: "demo", maxlength: 60 });
  const status = h("p", { class: "muted" });
  const file = h("input", { type: "file", accept: ".json,application/json", onchange: async (e) => {
    const f = e.target.files[0];
    if (f) textarea.value = await f.text();
  } });
  const submit = h("button", { type: "submit" }, "Проанализировать");
  const form = h("form", { class: "card upload", onsubmit: async (e) => {
    e.preventDefault();
    let plan;
    try { plan = JSON.parse(textarea.value); } catch { status.textContent = "Это не JSON. Нужен вывод terraform show -json tfplan."; return; }
    submit.disabled = true;
    status.textContent = "Анализирую…";
    try {
      const data = await api("/analyze/manual", { method: "POST", body: JSON.stringify({ label: label.value, plan }) });
      history.replaceState(null, "", `#/analysis/${data.analysis_id}`);
      renderAnalysis(data.result, { repo: `manual/${label.value}`, created_at: new Date().toISOString() });
    } catch (err) {
      status.textContent = "Ошибка: " + err.message;
      submit.disabled = false;
    }
  } },
    h("h1", {}, "Ручная загрузка плана"),
    h("p", { class: "muted" }, "Запасной вход на случай, если GitHub недоступен. Результат попадёт в историю как manual/<метка>, комментарий в PR не создаётся."),
    h("pre", {}, h("code", {}, "terraform plan -out tfplan\nterraform show -json tfplan > plan.json")),
    h("label", {}, "Метка ", label),
    h("label", {}, "Файл plan.json ", file),
    textarea, submit, status);
  app.replaceChildren(form);
}

// ------------------------------------------------------------------ router

async function router() {
  const hash = location.hash.replace(/^#\/?/, "");
  const [section, ...rest] = hash.split("/");
  try {
    if (section === "repo" && rest.length >= 2) await viewRepo(decodeURIComponent(rest.join("/")));
    else if (section === "analysis" && rest[0]) await viewAnalysis(rest[0]);
    else if (section === "upload") viewUpload();
    else await viewHome();
  } catch (err) {
    showError(err);
  }
  window.scrollTo(0, 0);
}

document.getElementById("env").textContent = CONFIG.environment || "";
window.addEventListener("hashchange", router);
router();

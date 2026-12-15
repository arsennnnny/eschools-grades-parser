"""Локальный веб-интерфейс (127.0.0.1) для входа в diary.e-schools.by и просмотра/экспорта оценок."""

from __future__ import annotations

import json
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from .auth import ESchoolsAuthError, RoleType, login_auto
from .client import ESchoolsAPIError, ESchoolsClient
from .demo import build_demo_report
from .exporters import build_csv_text, build_html_report, build_xlsx_bytes
from .models import DiaryReport, build_diary_report


class _AppState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.client: ESchoolsClient | None = None
        self.report: DiaryReport | None = None


WEB_PAGE_HTML = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Парсер оценок — diary.e-schools.by</title>
<style>
  :root {
    --bg: #f4f6fb; --surface: #ffffff; --surface-2: #f8fafc; --border: #e2e8f0;
    --text: #0f172a; --muted: #64748b; --accent: #2563eb; --accent-hover: #1d4ed8;
    --danger-bg: #fee2e2; --danger-fg: #991b1b;
    --g-high-bg: #dcfce7; --g-high-fg: #166534;
    --g-good-bg: #dbeafe; --g-good-fg: #1e40af;
    --g-mid-bg:  #fef3c7; --g-mid-fg:  #92400E;
    --g-low-bg:  #fee2e2; --g-low-fg:  #991b1b;
    --g-abs-bg:  #f1f5f9; --g-abs-fg:  #475569;
    --shadow: 0 2px 6px rgba(15,23,42,.06), 0 12px 28px rgba(15,23,42,.05);
  }
  [data-theme="dark"] {
    --bg: #000000; --surface: #0a0a0c; --surface-2: #121215; --border: #202026;
    --text: #fafafa; --muted: #71717a; --accent: #fafafa; --accent-hover: #e4e4e7;
    --danger-bg: #240a0a; --danger-fg: #fca5a5;
    --g-high-bg: #072614; --g-high-fg: #4ade80;
    --g-good-bg: #0b1c36; --g-good-fg: #7dd3fc;
    --g-mid-bg:  #291a06; --g-mid-fg:  #fbbf24;
    --g-low-bg:  #2b0c0c; --g-low-fg:  #f87171;
    --g-abs-bg:  #151519; --g-abs-fg:  #71717a;
    --shadow: 0 2px 6px rgba(0,0,0,.6), 0 12px 28px rgba(0,0,0,.45);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.45;
  }
  .wrap { max-width: 1280px; margin: 0 auto; padding: 24px 18px 56px; }
  .login-shell {
    max-width: 440px; margin: 48px auto; background: var(--surface); border: 1px solid var(--border);
    border-radius: 20px; padding: 28px; box-shadow: var(--shadow);
  }
  .login-shell h1 { margin: 0 0 6px; font-size: 22px; letter-spacing: -0.02em; }
  .login-shell p.sub { margin: 0 0 20px; color: var(--muted); font-size: 14px; }
  label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 6px; color: var(--text); }
  .field { margin-bottom: 14px; }
  input[type="text"], input[type="password"], input[type="search"], select {
    width: 100%; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--border);
    background: var(--surface-2); color: var(--text); font-size: 14px; outline: none;
  }
  input:focus, select:focus { border-color: var(--accent); }
  .btn-primary {
    width: 100%; border: 0; border-radius: 11px; padding: 11px 16px; background: var(--accent);
    color: var(--bg); font-size: 14.5px; font-weight: 700; cursor: pointer; transition: background .15s;
  }
  .btn-primary:hover { background: var(--accent-hover); }
  .btn-primary:disabled { opacity: .6; cursor: wait; }
  .btn {
    border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    padding: 8px 13px; border-radius: 10px; font-size: 13px; font-weight: 600; cursor: pointer;
    text-decoration: none; display: inline-flex; align-items: center; gap: 6px;
  }
  .btn:hover { border-color: var(--accent); }
  .btn-ghost { background: transparent; width: 100%; margin-top: 10px; justify-content: center; }
  .error-box {
    background: var(--danger-bg); color: var(--danger-fg); border-radius: 10px;
    padding: 10px 12px; font-size: 13.5px; margin-bottom: 14px; display: none;
  }
  .note { font-size: 12px; color: var(--muted); margin-top: 14px; }
  .hidden { display: none !important; }

  .topbar {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 16px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
    padding: 20px 24px; box-shadow: var(--shadow); margin-bottom: 16px;
  }
  .topbar h1 { margin: 0 0 6px; font-size: 21px; }
  .meta { font-size: 13.5px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .kpi { background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; box-shadow: var(--shadow); }
  .kpi .lbl { font-size: 11.5px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; font-weight: 700; }
  .kpi .val { font-size: 24px; font-weight: 800; margin-top: 4px; }
  .kpi .sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
  .toolbar { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 14px; }
  .tabs { display: flex; gap: 6px; background: var(--surface); padding: 5px; border-radius: 12px; border: 1px solid var(--border); }
  .tab { border: 0; background: transparent; color: var(--muted); padding: 8px 14px; border-radius: 8px; font-size: 13.5px; font-weight: 600; cursor: pointer; }
  .tab.active { background: var(--accent); color: var(--bg); }
  .controls { display: flex; gap: 8px; flex-wrap: wrap; }
  .controls input, .controls select { width: auto; min-width: 180px; padding: 8px 12px; }

  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 16px; box-shadow: var(--shadow); overflow: hidden; }
  .table-scroll { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { padding: 11px 12px; border-bottom: 1px solid var(--border); text-align: center; vertical-align: middle; }
  th { background: var(--surface-2); font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
  th:first-child, td:first-child { text-align: left; }
  tbody tr.subj-row { cursor: pointer; }
  tbody tr.subj-row:hover td { background: var(--surface-2); }
  .subj-name { font-weight: 650; }
  .subj-teacher { font-size: 11.5px; color: var(--muted); margin-top: 2px; }
  .q-main { display: flex; align-items: center; justify-content: center; gap: 6px; }
  .badge { display: inline-flex; align-items: center; justify-content: center; min-width: 28px; height: 26px; padding: 0 7px; border-radius: 8px; font-weight: 750; font-size: 13.5px; }
  .avg-tag { font-size: 12.5px; font-weight: 650; padding: 2px 7px; border-radius: 6px; }
  .mini-marks { margin-top: 4px; font-size: 11.5px; color: var(--muted); max-width: 145px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; margin-inline: auto; }
  .t-high { background: var(--g-high-bg); color: var(--g-high-fg); }
  .t-good { background: var(--g-good-bg); color: var(--g-good-fg); }
  .t-mid  { background: var(--g-mid-bg);  color: var(--g-mid-fg); }
  .t-low  { background: var(--g-low-bg);  color: var(--g-low-fg); }
  .t-abs  { background: var(--g-abs-bg);  color: var(--g-abs-fg); }
  .t-none { color: var(--muted); }
  tfoot td { background: var(--surface-2); font-weight: 750; border-top: 2px solid var(--border); }
  .detail-row td { background: var(--surface-2); text-align: left; padding: 14px 18px; }
  .detail-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
  .detail-q { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; }
  .detail-q h4 { margin: 0 0 8px; font-size: 13px; display: flex; justify-content: space-between; }
  .pills { display: flex; flex-wrap: wrap; gap: 6px; }
  .pill { display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border-radius: 7px; font-size: 12.5px; font-weight: 700; }
  .pill small { font-weight: 500; opacity: .78; font-size: 11px; }
  .hint { margin-top: 8px; font-size: 12px; color: var(--muted); }
  .q-filter-bar { display: flex; gap: 6px; flex-wrap: wrap; padding: 12px 16px; border-bottom: 1px solid var(--border); background: var(--surface-2); }
  .q-chip { border: 1px solid var(--border); background: var(--surface); color: var(--text); padding: 6px 12px; border-radius: 999px; font-size: 13px; font-weight: 600; cursor: pointer; }
  .q-chip.active { background: var(--accent); color: var(--bg); border-color: var(--accent); }
  .q-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 12px; padding: 16px; }
  .scard { border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; background: var(--surface); }
  .scard-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 8px; }
  .scard-title { font-weight: 700; font-size: 15px; }
  .scard-meta { display: flex; flex-wrap: wrap; gap: 10px; font-size: 12px; color: var(--muted); margin-bottom: 10px; }
</style>
</head>
<body>
<div class="wrap">
  <section id="loginView" class="login-shell">
    <h1>Вход в diary.e-schools.by</h1>
    <p class="sub">Введите логин и пароль от электронного дневника — оценки соберутся в таблицу по предметам и четвертям.</p>
    <div id="errorBox" class="error-box"></div>
    <form id="loginForm">
      <div class="field">
        <label for="loginInput">Логин</label>
        <input id="loginInput" type="text" autocomplete="username" placeholder="Логин ученика или родителя" required />
      </div>
      <div class="field">
        <label for="passInput">Пароль</label>
        <input id="passInput" type="password" autocomplete="current-password" placeholder="Пароль" required />
      </div>
      <div class="field">
        <label for="roleSelect">Тип аккаунта</label>
        <select id="roleSelect">
          <option value="auto">Определить автоматически (рекомендуется)</option>
          <option value="student">Ученик (через RIOS OAuth)</option>
          <option value="parent">Родитель</option>
        </select>
      </div>
      <button id="submitBtn" class="btn-primary" type="submit">Войти и собрать оценки</button>
    </form>
    <button id="demoBtn" class="btn btn-ghost" type="button">Посмотреть пример таблицы (демо)</button>
    <p class="note">
      Логин и пароль отправляются напрямую с вашего компьютера на официальный сервер <code>diary.e-schools.by</code> и никуда не сохраняются.
      Если включён VPN, отключите его для доменов <code>.by</code>.
    </p>
  </section>

  <section id="reportView" class="hidden">
    <header class="topbar">
      <div>
        <h1 id="studentTitle"></h1>
        <div class="meta" id="metaLine"></div>
      </div>
      <div class="actions">
        <select id="childSelect" class="hidden" style="width:auto"></select>
        <a class="btn" href="/api/export/xlsx">Скачать Excel (.xlsx)</a>
        <a class="btn" href="/api/export/csv">CSV</a>
        <a class="btn" href="/api/export/html">HTML-файл</a>
        <button class="btn" id="themeBtn" type="button">Тема</button>
        <button class="btn" id="logoutBtn" type="button">Сменить аккаунт</button>
      </div>
    </header>

    <section class="kpi-grid" id="kpiGrid"></section>

    <div class="toolbar">
      <div class="tabs">
        <button class="tab active" data-tab="matrix" type="button">Сводка по четвертям</button>
        <button class="tab" data-tab="quarter" type="button">Подробно по четверти</button>
        <button class="tab" data-tab="log" type="button">Журнал по датам</button>
      </div>
      <div class="controls">
        <input type="search" id="searchInput" placeholder="Поиск предмета…" />
        <select id="sortSelect">
          <option value="name">Сортировка: А → Я</option>
          <option value="avg_desc">Сортировка: ср. балл ↓</option>
          <option value="avg_asc">Сортировка: ср. балл ↑</option>
        </select>
      </div>
    </div>

    <main class="card">
      <section id="viewMatrix" class="table-scroll"></section>
      <section id="viewQuarter" class="hidden"></section>
      <section id="viewLog" class="hidden table-scroll"></section>
    </main>
  </section>
</div>

<script>
const Q_KEYS = ["FIRST_QUARTER", "SECOND_QUARTER", "THIRD_QUARTER", "FOURTH_QUARTER"];
const Q_SHORT = { FIRST_QUARTER: "I ч.", SECOND_QUARTER: "II ч.", THIRD_QUARTER: "III ч.", FOURTH_QUARTER: "IV ч." };
const Q_FULL  = { FIRST_QUARTER: "I четверть", SECOND_QUARTER: "II четверть", THIRD_QUARTER: "III четверть", FOURTH_QUARTER: "IV четверть" };
const EXTRA_LABELS = { FIRST_HALF: "I полуг.", SECOND_HALF: "II полуг.", YEAR: "Год", EXAM: "Экзамен", FINAL: "Итог" };

let REPORT = null;
const state = { tab: "matrix", query: "", sort: "name", expanded: new Set(), selectedQ: "FIRST_QUARTER" };

function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]); }
function parseNum(v) { if (v === null || v === undefined || v === "") return null; const n = Number(String(v).replace(",", ".")); return Number.isFinite(n) && n >= 0 && n <= 10 ? n : null; }
function toneClass(v) { if (v === null || v === undefined || Number.isNaN(v)) return "t-none"; if (v >= 8.5) return "t-high"; if (v >= 6.5) return "t-good"; if (v >= 4.5) return "t-mid"; return "t-low"; }
function fmtAvg(v) { return v === null || v === undefined ? "—" : Number(v).toFixed(2); }
function fmtDateShort(iso) { return iso && iso.length >= 10 ? iso.slice(8, 10) + "." + iso.slice(5, 7) : (iso || ""); }

function applyTheme(t) { document.documentElement.setAttribute("data-theme", t); try { localStorage.setItem("eschools-web-theme", t); } catch (e) {} }
(function initTheme() {
  let saved = ""; try { saved = localStorage.getItem("eschools-web-theme") || ""; } catch (e) {}
  applyTheme(saved || "dark");
})();
document.getElementById("themeBtn").addEventListener("click", () => applyTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"));

function showError(msg) {
  const box = document.getElementById("errorBox");
  box.textContent = msg;
  box.style.display = msg ? "block" : "none";
}

async function loadDiary(payload) {
  showError("");
  const btn = document.getElementById("submitBtn");
  const demoBtn = document.getElementById("demoBtn");
  btn.disabled = true; demoBtn.disabled = true;
  btn.textContent = payload.demo ? "Загрузка демо…" : "Входим и собираем оценки…";
  try {
    const resp = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) throw new Error(data.error || "Ошибка загрузки данных");
    openReport(data.report, data.children || []);
  } catch (err) {
    showError(err.message || String(err));
  } finally {
    btn.disabled = false; demoBtn.disabled = false;
    btn.textContent = "Войти и собрать оценки";
  }
}

document.getElementById("loginForm").addEventListener("submit", e => {
  e.preventDefault();
  loadDiary({
    username: document.getElementById("loginInput").value.trim(),
    password: document.getElementById("passInput").value,
    role: document.getElementById("roleSelect").value,
    demo: false,
  });
});
document.getElementById("demoBtn").addEventListener("click", () => loadDiary({ demo: true }));
document.getElementById("logoutBtn").addEventListener("click", () => {
  document.getElementById("reportView").classList.add("hidden");
  document.getElementById("loginView").classList.remove("hidden");
  document.getElementById("passInput").value = "";
});

document.getElementById("childSelect").addEventListener("change", async e => {
  const pid = e.target.value;
  try {
    const resp = await fetch("/api/switch-child", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ child: pid }),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) throw new Error(data.error || "Ошибка смены ученика");
    openReport(data.report, data.children || []);
  } catch (err) {
    alert(err.message || String(err));
  }
});

function openReport(report, children) {
  REPORT = report;
  state.expanded = new Set();
  state.selectedQ = Q_KEYS[REPORT.meta.active_quarter_index] || "FIRST_QUARTER";
  document.getElementById("loginView").classList.add("hidden");
  document.getElementById("reportView").classList.remove("hidden");

  const sel = document.getElementById("childSelect");
  if (children && children.length > 1) {
    sel.innerHTML = children.map(c => `<option value="${esc(c.profile_id)}" ${c.full_name === REPORT.meta.student_name ? "selected" : ""}>${esc(c.full_name)}</option>`).join("");
    sel.classList.remove("hidden");
  } else {
    sel.classList.add("hidden");
  }
  renderHeaderAndKpi();
  renderAll();
}

function filteredSubjects() {
  const q = state.query.trim().toLowerCase();
  let list = REPORT.subjects.filter(s => !q || s.subject.toLowerCase().includes(q) || (s.teacher || "").toLowerCase().includes(q));
  if (state.sort === "avg_desc") list.sort((a, b) => (b.year_current_average ?? -1) - (a.year_current_average ?? -1) || a.subject.localeCompare(b.subject, "ru"));
  else if (state.sort === "avg_asc") list.sort((a, b) => (a.year_current_average ?? 99) - (b.year_current_average ?? 99) || a.subject.localeCompare(b.subject, "ru"));
  else list.sort((a, b) => a.subject.localeCompare(b.subject, "ru"));
  return list;
}

function renderHeaderAndKpi() {
  const m = REPORT.meta;
  document.getElementById("studentTitle").textContent = m.student_name + (m.class_label ? " · " + m.class_label : "");
  const parts = [];
  if (m.school_name) parts.push(esc(m.school_name));
  parts.push(`Учебный год: <b>${esc(m.school_year)}</b>`);
  parts.push(`Обновлено: ${esc(m.generated_at)}`);
  if (m.is_demo) parts.push(`<span class="avg-tag t-good">ДЕМО</span>`);
  document.getElementById("metaLine").innerHTML = parts.join(" · ");

  const activeKey = Q_KEYS[m.active_quarter_index] || "FIRST_QUARTER";
  const activeAvg = REPORT.summary.quarter_current_averages[activeKey];
  const graded = REPORT.subjects.filter(s => s.year_current_average !== null);
  const best = graded.length ? graded.reduce((a, b) => b.year_current_average > a.year_current_average ? b : a) : null;
  const kpis = [
    { lbl: "Общий ср. балл", val: fmtAvg(REPORT.summary.overall_current_average), sub: `по ${REPORT.summary.total_marks_count} оценкам`, cls: toneClass(REPORT.summary.overall_current_average) },
    { lbl: Q_FULL[activeKey] + " (ср.)", val: fmtAvg(activeAvg), sub: "текущая четверть", cls: toneClass(activeAvg) },
    { lbl: "Предметов", val: String(REPORT.subjects.length), sub: `пропусков (н): ${REPORT.summary.total_absent_count}`, cls: "" },
    { lbl: "Лучший предмет", val: best ? fmtAvg(best.year_current_average) : "—", sub: best ? best.subject : "нет данных", cls: best ? toneClass(best.year_current_average) : "" },
  ];
  document.getElementById("kpiGrid").innerHTML = kpis.map(k => `<div class="kpi"><div class="lbl">${esc(k.lbl)}</div><div class="val"><span class="${k.cls ? "avg-tag " + k.cls : ""}">${esc(k.val)}</span></div><div class="sub">${esc(k.sub)}</div></div>`).join("");
}

function renderMatrix() {
  const extras = REPORT.summary.present_extra_periods || [];
  const subs = filteredSubjects();
  const activeIdx = REPORT.meta.active_quarter_index;
  const totalCols = 1 + 4 + extras.length + 3;

  let head = `<tr><th>Предмет</th>`;
  Q_KEYS.forEach((qk, idx) => { head += `<th>${esc(Q_SHORT[qk])}${idx === activeIdx ? " ★" : ""}</th>`; });
  extras.forEach(ep => { head += `<th>${esc(EXTRA_LABELS[ep] || ep)}</th>`; });
  head += `<th>Ср. год</th><th>Отм.</th><th>Н</th></tr>`;

  let body = "";
  for (const s of subs) {
    const isExp = state.expanded.has(s.subject);
    body += `<tr class="subj-row" data-subject="${esc(s.subject)}"><td><div class="subj-name">${isExp ? "▾ " : "▸ "}${esc(s.subject)}</div>${s.teacher ? `<div class="subj-teacher">${esc(s.teacher)}</div>` : ""}</td>`;
    for (const qk of Q_KEYS) {
      const q = s.quarters[qk];
      const omNum = parseNum(q.official_mark);
      let cellHtml = `<span class="t-none">—</span>`;
      if (q.official_mark || q.average !== null) {
        const parts = [];
        if (q.official_mark) parts.push(`<span class="badge ${toneClass(omNum)}">${esc(q.official_mark)}</span>`);
        if (q.average !== null) parts.push(`<span class="avg-tag ${toneClass(q.average)}">${fmtAvg(q.average)}</span>`);
        const mini = q.marks_text ? `<div class="mini-marks" title="${esc(q.marks_text)}">${esc(q.marks_text)}</div>` : "";
        cellHtml = `<div class="q-main">${parts.join("")}</div>${mini}`;
      }
      body += `<td>${cellHtml}</td>`;
    }
    for (const ep of extras) {
      const v = (s.extra_finals || {})[ep] || "";
      body += v ? `<td><span class="badge ${toneClass(parseNum(v))}">${esc(v)}</span></td>` : `<td><span class="t-none">—</span></td>`;
    }
    body += `<td>${s.year_current_average !== null ? `<span class="avg-tag ${toneClass(s.year_current_average)}">${fmtAvg(s.year_current_average)}</span>` : '<span class="t-none">—</span>'}</td>`;
    body += `<td>${s.total_marks_count || "—"}</td>`;
    body += `<td>${s.total_absent_count ? `<span class="avg-tag t-low">${s.total_absent_count}</span>` : "—"}</td></tr>`;

    if (isExp) {
      const qBlocks = Q_KEYS.map(qk => {
        const q = s.quarters[qk];
        const pills = q.marks.length ? q.marks.map(m => {
          const mv = m.numeric_values.length ? m.numeric_values.reduce((a, b) => a + b, 0) / m.numeric_values.length : null;
          const tip = [m.date, m.comment, m.topic].filter(Boolean).join(" · ");
          return `<span class="pill ${toneClass(mv)}" title="${esc(tip)}">${esc(m.mark)}<small>${esc(fmtDateShort(m.date))}</small></span>`;
        }).join("") : `<span class="t-none">Оценок нет</span>`;
        const hint = q.next_target && q.tens_needed ? `<div class="hint">До <b>${q.next_target}</b> нужно ещё <b>${q.tens_needed}×10</b></div>` : "";
        return `<div class="detail-q"><h4><span>${esc(Q_FULL[qk])}</span><span>${q.official_mark ? `Итог: <b>${esc(q.official_mark)}</b>` : (q.average !== null ? `Ср.: <b>${fmtAvg(q.average)}</b>` : "")}</span></h4><div class="pills">${pills}</div>${hint}</div>`;
      }).join("");
      body += `<tr class="detail-row"><td colspan="${totalCols}"><div class="detail-grid">${qBlocks}</div></td></tr>`;
    }
  }
  let foot = `<tr><td>Средний / Итого</td>`;
  for (const qk of Q_KEYS) {
    const ca = REPORT.summary.quarter_current_averages[qk];
    const oa = REPORT.summary.quarter_official_averages[qk];
    foot += `<td>${esc(oa !== null && ca !== null ? `${fmtAvg(oa)} (${fmtAvg(ca)})` : (oa !== null ? fmtAvg(oa) : fmtAvg(ca)))}</td>`;
  }
  extras.forEach(() => { foot += `<td>—</td>`; });
  foot += `<td>${fmtAvg(REPORT.summary.overall_current_average)}</td><td>${REPORT.summary.total_marks_count}</td><td>${REPORT.summary.total_absent_count}</td></tr>`;

  const el = document.getElementById("viewMatrix");
  el.innerHTML = `<table><thead>${head}</thead><tbody>${body}</tbody><tfoot>${foot}</tfoot></table>`;
  el.querySelectorAll("tr.subj-row").forEach(tr => tr.addEventListener("click", () => {
    const name = tr.getAttribute("data-subject");
    if (state.expanded.has(name)) state.expanded.delete(name); else state.expanded.add(name);
    renderMatrix();
  }));
}

function renderQuarterView() {
  const el = document.getElementById("viewQuarter");
  const chips = [...Q_KEYS.map(qk => [qk, Q_FULL[qk]]), ["ALL", "Весь год"]].map(([k, lbl]) =>
    `<button class="q-chip ${state.selectedQ === k ? "active" : ""}" data-q="${k}" type="button">${esc(lbl)}</button>`
  ).join("");
  const cards = filteredSubjects().map(s => {
    let marks = [], avg = null, off = null, absent = 0, nextTarget = null, tensNeeded = null;
    if (state.selectedQ === "ALL") {
      Q_KEYS.forEach(qk => { marks.push(...s.quarters[qk].marks); absent += s.quarters[qk].absent_count; });
      avg = s.year_current_average; off = (s.extra_finals || {}).YEAR || null;
    } else {
      const q = s.quarters[state.selectedQ];
      marks = q.marks; avg = q.average; off = q.official_mark; absent = q.absent_count;
      nextTarget = q.next_target; tensNeeded = q.tens_needed;
    }
    const pills = marks.length ? marks.map(m => {
      const mv = m.numeric_values.length ? m.numeric_values.reduce((a, b) => a + b, 0) / m.numeric_values.length : null;
      const tip = [m.date, m.comment, m.topic].filter(Boolean).join(" · ");
      return `<span class="pill ${toneClass(mv)}" title="${esc(tip)}">${esc(m.mark)}<small>${esc(fmtDateShort(m.date))}</small></span>`;
    }).join("") : `<span class="t-none">Нет оценок</span>`;
    const meta = [`<span>Оценок: <b>${marks.length}</b></span>`];
    if (off) meta.push(`<span>Итог: <b>${esc(off)}</b></span>`);
    if (absent) meta.push(`<span>Пропусков: <b>${absent}</b></span>`);
    if (nextTarget && tensNeeded) meta.push(`<span>До ${nextTarget}: <b>${tensNeeded}×10</b></span>`);
    return `<div class="scard"><div class="scard-top"><div class="scard-title">${esc(s.subject)}</div><span class="badge ${toneClass(avg)}">${fmtAvg(avg)}</span></div><div class="scard-meta">${meta.join("")}</div><div class="pills">${pills}</div></div>`;
  }).join("");
  el.innerHTML = `<div class="q-filter-bar">${chips}</div><div class="q-cards">${cards}</div>`;
  el.querySelectorAll(".q-chip").forEach(b => b.addEventListener("click", () => { state.selectedQ = b.getAttribute("data-q"); renderQuarterView(); }));
}

function renderLog() {
  const q = state.query.trim().toLowerCase();
  const rows = [...REPORT.entries].reverse().filter(e => !q || e.subject.toLowerCase().includes(q) || (e.topic || "").toLowerCase().includes(q) || (e.comment || "").toLowerCase().includes(q));
  const trs = rows.map(e => {
    const mv = e.numeric_values.length ? e.numeric_values.reduce((a, b) => a + b, 0) / e.numeric_values.length : null;
    return `<tr><td style="text-align:left;white-space:nowrap">${esc(e.date)}</td><td>${esc(e.quarter)}</td><td style="text-align:left;font-weight:600">${esc(e.subject)}</td><td><span class="badge ${e.is_absent ? "t-abs" : toneClass(mv)}">${esc(e.mark)}</span></td><td style="text-align:left;color:var(--muted)">${esc(e.comment || e.topic || "—")}</td></tr>`;
  }).join("");
  document.getElementById("viewLog").innerHTML = `<table><thead><tr><th>Дата</th><th>Четверть</th><th>Предмет</th><th>Оценка</th><th>Комментарий / Тема</th></tr></thead><tbody>${trs || '<tr><td colspan="5" style="padding:24px;color:var(--muted)">Записей нет</td></tr>'}</tbody></table>`;
}

function renderAll() {
  if (!REPORT) return;
  document.getElementById("viewMatrix").classList.toggle("hidden", state.tab !== "matrix");
  document.getElementById("viewQuarter").classList.toggle("hidden", state.tab !== "quarter");
  document.getElementById("viewLog").classList.toggle("hidden", state.tab !== "log");
  if (state.tab === "matrix") renderMatrix();
  if (state.tab === "quarter") renderQuarterView();
  if (state.tab === "log") renderLog();
}

document.querySelectorAll(".tab").forEach(btn => btn.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  state.tab = btn.getAttribute("data-tab");
  renderAll();
}));
document.getElementById("searchInput").addEventListener("input", e => { state.query = e.target.value; renderAll(); });
document.getElementById("sortSelect").addEventListener("change", e => { state.sort = e.target.value; renderAll(); });
</script>
</body>
</html>
"""


def _make_handler(app_state: _AppState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_bytes(
            self,
            status: int,
            data: bytes,
            content_type: str,
            *,
            filename: str | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, status: int, obj: Any) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, raw, "application/json; charset=utf-8")

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                self._send_bytes(HTTPStatus.OK, WEB_PAGE_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return

            with app_state.lock:
                report = app_state.report

            if path == "/api/export/xlsx":
                if not report:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Сначала выполните вход"})
                    return
                self._send_bytes(
                    HTTPStatus.OK,
                    build_xlsx_bytes(report),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    filename="grades.xlsx",
                )
                return

            if path == "/api/export/csv":
                if not report:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Сначала выполните вход"})
                    return
                self._send_bytes(
                    HTTPStatus.OK,
                    build_csv_text(report).encode("utf-8-sig"),
                    "text/csv; charset=utf-8",
                    filename="grades.csv",
                )
                return

            if path == "/api/export/html":
                if not report:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Сначала выполните вход"})
                    return
                self._send_bytes(
                    HTTPStatus.OK,
                    build_html_report(report).encode("utf-8"),
                    "text/html; charset=utf-8",
                    filename="grades.html",
                )
                return

            if path == "/api/export/json":
                if not report:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Сначала выполните вход"})
                    return
                self._send_json(HTTPStatus.OK, report.to_dict())
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            length = int(self.headers.get("Content-Length") or 0)
            if length > 64 * 1024:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Payload too large"})
                return
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Некорректный JSON"})
                return

            if path == "/api/login":
                try:
                    if body.get("demo"):
                        report = build_demo_report()
                        with app_state.lock:
                            app_state.client = None
                            app_state.report = report
                        self._send_json(HTTPStatus.OK, {"ok": True, "report": report.to_dict(), "children": []})
                        return

                    username = str(body.get("username") or "").strip()
                    password = str(body.get("password") or "")
                    role_raw = str(body.get("role") or "auto").lower()
                    role: RoleType = role_raw if role_raw in ("auto", "student", "parent") else "auto"
                    child = body.get("child")

                    tokens = login_auto(username, password, role=role)
                    client = ESchoolsClient(tokens)
                    bundle = client.fetch_raw_diary_bundle(child_selector=child)
                    report = build_diary_report(bundle)
                    children = [
                        {"profile_id": c.profile_id, "full_name": c.full_name}
                        for c in report.children
                    ]
                    with app_state.lock:
                        app_state.client = client
                        app_state.report = report
                    self._send_json(
                        HTTPStatus.OK,
                        {"ok": True, "report": report.to_dict(), "children": children},
                    )
                except (ESchoolsAuthError, ESchoolsAPIError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": f"Внутренняя ошибка: {exc}"})
                return

            if path == "/api/switch-child":
                with app_state.lock:
                    client = app_state.client
                if not client:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Активная сессия не найдена"})
                    return
                try:
                    bundle = client.fetch_raw_diary_bundle(child_selector=body.get("child"))
                    report = build_diary_report(bundle)
                    children = [
                        {"profile_id": c.profile_id, "full_name": c.full_name}
                        for c in report.children
                    ]
                    with app_state.lock:
                        app_state.report = report
                    self._send_json(
                        HTTPStatus.OK,
                        {"ok": True, "report": report.to_dict(), "children": children},
                    )
                except (ESchoolsAuthError, ESchoolsAPIError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})

    return Handler


def start_web_server(host: str = "127.0.0.1", port: int = 8765, *, open_browser: bool = True) -> None:
    """Запускает локальный веб-интерфейс парсера."""
    state = _AppState()
    server = ThreadingHTTPServer((host, port), _make_handler(state))
    url = f"http://{host}:{port}"
    print(f"Локальный веб-интерфейс запущен: {url}")
    print("Нажмите Ctrl+C для остановки.")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    finally:
        server.server_close()

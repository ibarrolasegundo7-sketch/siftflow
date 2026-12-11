"use strict";

const state = {
  folders: [],
  rules: [],
  presets: [],
  history: [],
  lang: localStorage.getItem("sf_lang") || "es",
  autostart: false,
  tab: "rules",
  busy: false,
};

const I18N = {
  es: {
    nav_rules: "Reglas y carpetas", nav_sim: "Simulador", nav_presets: "Plantillas", nav_history: "Historial y Undo",
    local_badge: "100% local · API con token", export_btn: "Exportar", import_btn: "Importar", autostart_lbl: "Iniciar con el sistema",
    beta_msg: "Beta: probá primero con archivos descartables y usá siempre «Simular» antes de ejecutar.",
    title_rules: "Reglas y carpetas", sub_rules: "Definí dónde buscar, qué condiciones cumplir y qué hacer con cada archivo.",
    title_simulator: "Simulador (Dry-Run)", sub_simulator: "Previsualizá cada operación antes de modificar un solo archivo.",
    title_presets: "Plantillas", sub_presets: "Reglas listas para usar: instalalas en una carpeta y ajustalas a tu gusto.",
    title_history: "Historial y Undo", sub_history: "Revisá cada ejecución y revertí lotes cuando lo necesites.",
    stability_lbl: "Estabilidad (s)", stability_help: "Segundos que un archivo debe permanecer sin cambios antes de procesarlo.",
    btn_dry: "Simular", btn_run: "Ejecutar ahora",
    kpi_folders: "Carpetas activas", kpi_rules: "Reglas activas", kpi_files: "Archivos organizados", kpi_bytes: "Volumen procesado",
    ob_step1: "Agregá una carpeta para vigilar", ob_step2: "Creá una regla o instalá una plantilla", ob_step3: "Simulá, revisá y ejecutá",
    hdr_folders: "Carpetas vigiladas", btn_add_folder: "+ Carpeta", hdr_rules: "Reglas de automatización", btn_add_rule: "+ Nueva regla",
    search_rules: "Buscar reglas…",
    hdr_sim: "Vista previa de la simulación", sim_hint: "Ejecutá una simulación para previsualizar los cambios sin tocar el disco.",
    th_rule: "Regla", th_action: "Acción", th_src: "Origen", th_dest: "Destino proyectado", th_status: "Estado",
    hdr_presets: "Biblioteca de plantillas", lbl_dest_folder: "Instalar en:",
    hdr_history: "Historial de ejecuciones", btn_refresh: "Actualizar", hide_sim: "Ocultar simulaciones",
    recovery_msg: "Se detectaron ejecuciones interrumpidas tras un cierre inesperado.", recover_btn: "Recuperar / revertir",
    mdl_folder_new: "Agregar carpeta vigilada", mdl_folder_edit: "Editar carpeta", lbl_name: "Nombre descriptivo", lbl_path: "Ruta absoluta o con ~",
    lbl_recursive: "Incluir subcarpetas", lbl_enabled: "Activa", btn_cancel: "Cancelar", btn_save: "Guardar",
    mdl_rule_new: "Nueva regla", mdl_rule_edit: "Editar regla", lbl_rule_name: "Nombre de la regla", lbl_watch_folder: "Carpeta vigilada",
    lbl_desc: "Descripción (opcional)", lbl_cond: "Si…", lbl_act: "Entonces…",
    mode_all: "se cumplen TODAS las condiciones", mode_any: "se cumple ALGUNA condición",
    btn_add_cond: "+ Condición", btn_add_act: "+ Acción",
    tpl_hint: "Variables: {year} {month} {day} {stem} {ext} {name} {parent} {size_kb}",
    lbl_advanced: "Opciones avanzadas", lbl_priority: "Prioridad (menor = primero)", lbl_stop: "Detener tras coincidir",
    lbl_negate: "NO", remove: "Quitar",
    cond_extension: "Extensión", cond_name_contains: "Nombre contiene", cond_name_regex: "Nombre (regex)",
    cond_size_gt_kb: "Tamaño mayor a (KB)", cond_size_lt_kb: "Tamaño menor a (KB)", cond_age_days_gt: "Antigüedad mayor a (días)",
    cond_content_contains: "Contenido contiene", cond_item_type: "Tipo de elemento",
    ph_extension: "pdf, docx, tar.gz", ph_name_contains: "factura", ph_name_regex: "^IMG_\\d+", ph_size_gt_kb: "1024",
    ph_size_lt_kb: "100", ph_age_days_gt: "30", ph_content_contains: "CUIT",
    item_file: "Archivo", item_dir: "Carpeta",
    act_move: "Mover a", act_copy: "Copiar a", act_rename: "Renombrar a", act_archive_zip: "Comprimir en ZIP", act_trash: "Enviar a papelera",
    ph_move: "Documentos/{year}/{month}", ph_copy: "Respaldo/{year}", ph_rename: "{year}-{month}-{day}_{name}", ph_archive_zip: "Archivos/{stem}.zip",
    col_rename_counter: "Si existe: conservar ambos", col_skip: "Si existe: omitir", col_overwrite: "Si existe: sobrescribir (con backup)",
    badge_recursive: "Recursiva", badge_level1: "Solo nivel 1", badge_disabled: "Inactiva",
    no_folders: "Todavía no hay carpetas vigiladas.", no_rules: "Todavía no hay reglas.", no_rules_match: "Ninguna regla coincide con la búsqueda.",
    no_history: "Todavía no hay ejecuciones registradas.", no_matches: "Ningún archivo coincide con las reglas activas.",
    need_folder_first: "Primero agregá una carpeta.", edit: "Editar", delete: "Eliminar", enable: "Activar", disable: "Desactivar",
    install_preset: "Instalar", all_folders: "Todas las carpetas",
    confirm_delete_folder: "¿Eliminar la carpeta «{name}»?", confirm_delete_folder_rules: "También se eliminarán {n} regla(s) asociadas. Los archivos no se tocan.",
    confirm_delete_rule: "¿Eliminar la regla «{name}»?", confirm_delete_detail: "Esta acción no modifica archivos en disco.",
    confirm_run_title: "Confirmar ejecución", confirm_run: "Se ejecutarán {n} regla(s) activas sobre tus archivos reales. Te recomendamos simular antes.",
    confirm_destructive: "Algunas reglas envían archivos a la papelera interna o sobrescriben destinos (con backup previo):",
    confirm_undo_title: "Revertir lote", confirm_undo: "Se intentará deshacer {n} operación(es) del lote {id}.",
    confirm_import_title: "Importar configuración", confirm_import: "Se importarán {f} carpeta(s) y {r} regla(s).",
    confirm_import_destructive: "Incluye reglas destructivas (papelera/sobrescritura).",
    btn_confirm: "Confirmar", btn_delete: "Eliminar", btn_execute: "Ejecutar", btn_undo: "Revertir", btn_import: "Importar",
    toast_saved: "Guardado", toast_deleted: "Eliminado", toast_preset: "Plantilla «{name}» instalada",
    toast_sim_done: "Simulación lista: {n} operación(es)", toast_exec_done: "Ejecutadas {n} operación(es), {e} error(es)",
    toast_reverted: "Lote revertido", toast_undo_warn: "El lote quedó en estado «{state}». Revisá el historial.",
    toast_recovered: "Recuperados {n} lote(s)", toast_recover_warn: "Recuperación con conflictos ({n})",
    toast_imported: "Importadas {f} carpeta(s) y {r} regla(s)", toast_invalid_json: "El archivo no es un JSON válido",
    toast_autostart_on: "Inicio automático activado", toast_autostart_off: "Inicio automático desactivado",
    toast_conn: "No se pudo conectar con SiftFlow", err_need_cond: "Agregá al menos una condición con valor.",
    err_need_act: "Agregá al menos una acción.", err_need_target: "La acción «{a}» necesita un destino.",
    sim_summary: "Analizados: {s} · Coincidencias: {m} · Operaciones: {o}",
    hist_meta: "Analizados {s} · Coincidencias {m} · Ejecutadas {x} · Errores {e}", hist_ops: "Ver {n} operación(es)",
    kind_sim: "Simulación", kind_real: "Real", undo: "Deshacer",
    st_planned: "planificada", st_executed: "ejecutada", st_skipped: "omitida", st_error: "error", st_conflict: "conflicto",
    st_rejected: "rechazada", st_reverted: "revertida",
  },
  en: {
    nav_rules: "Rules & folders", nav_sim: "Simulator", nav_presets: "Presets", nav_history: "History & Undo",
    local_badge: "100% local · token-protected API", export_btn: "Export", import_btn: "Import", autostart_lbl: "Start with the system",
    beta_msg: "Beta: try it on disposable files first and always “Simulate” before running.",
    title_rules: "Rules & folders", sub_rules: "Define where to look, which conditions to match and what to do with each file.",
    title_simulator: "Simulator (Dry-Run)", sub_simulator: "Preview every operation before a single file is touched.",
    title_presets: "Presets", sub_presets: "Ready-made rules: install them on a folder and tweak them.",
    title_history: "History & Undo", sub_history: "Review each execution and revert batches when needed.",
    stability_lbl: "Stability (s)", stability_help: "Seconds a file must stay unchanged before it is processed.",
    btn_dry: "Simulate", btn_run: "Run now",
    kpi_folders: "Active folders", kpi_rules: "Active rules", kpi_files: "Files organized", kpi_bytes: "Data processed",
    ob_step1: "Add a folder to watch", ob_step2: "Create a rule or install a preset", ob_step3: "Simulate, review and run",
    hdr_folders: "Watched folders", btn_add_folder: "+ Folder", hdr_rules: "Automation rules", btn_add_rule: "+ New rule",
    search_rules: "Search rules…",
    hdr_sim: "Simulation preview", sim_hint: "Run a simulation to preview changes without touching the disk.",
    th_rule: "Rule", th_action: "Action", th_src: "Source", th_dest: "Projected destination", th_status: "Status",
    hdr_presets: "Preset library", lbl_dest_folder: "Install on:",
    hdr_history: "Execution history", btn_refresh: "Refresh", hide_sim: "Hide simulations",
    recovery_msg: "Interrupted executions were detected after an unexpected shutdown.", recover_btn: "Recover / rollback",
    mdl_folder_new: "Add watched folder", mdl_folder_edit: "Edit folder", lbl_name: "Display name", lbl_path: "Absolute path or ~",
    lbl_recursive: "Include subfolders", lbl_enabled: "Enabled", btn_cancel: "Cancel", btn_save: "Save",
    mdl_rule_new: "New rule", mdl_rule_edit: "Edit rule", lbl_rule_name: "Rule name", lbl_watch_folder: "Watched folder",
    lbl_desc: "Description (optional)", lbl_cond: "If…", lbl_act: "Then…",
    mode_all: "ALL conditions match", mode_any: "ANY condition matches",
    btn_add_cond: "+ Condition", btn_add_act: "+ Action",
    tpl_hint: "Variables: {year} {month} {day} {stem} {ext} {name} {parent} {size_kb}",
    lbl_advanced: "Advanced options", lbl_priority: "Priority (lower = first)", lbl_stop: "Stop after match",
    lbl_negate: "NOT", remove: "Remove",
    cond_extension: "Extension", cond_name_contains: "Name contains", cond_name_regex: "Name (regex)",
    cond_size_gt_kb: "Size greater than (KB)", cond_size_lt_kb: "Size less than (KB)", cond_age_days_gt: "Older than (days)",
    cond_content_contains: "Content contains", cond_item_type: "Item type",
    ph_extension: "pdf, docx, tar.gz", ph_name_contains: "invoice", ph_name_regex: "^IMG_\\d+", ph_size_gt_kb: "1024",
    ph_size_lt_kb: "100", ph_age_days_gt: "30", ph_content_contains: "VAT",
    item_file: "File", item_dir: "Folder",
    act_move: "Move to", act_copy: "Copy to", act_rename: "Rename to", act_archive_zip: "Compress to ZIP", act_trash: "Send to trash",
    ph_move: "Documents/{year}/{month}", ph_copy: "Backup/{year}", ph_rename: "{year}-{month}-{day}_{name}", ph_archive_zip: "Archives/{stem}.zip",
    col_rename_counter: "If exists: keep both", col_skip: "If exists: skip", col_overwrite: "If exists: overwrite (with backup)",
    badge_recursive: "Recursive", badge_level1: "Top level only", badge_disabled: "Disabled",
    no_folders: "No watched folders yet.", no_rules: "No rules yet.", no_rules_match: "No rules match your search.",
    no_history: "No executions recorded yet.", no_matches: "No files matched the active rules.",
    need_folder_first: "Add a folder first.", edit: "Edit", delete: "Delete", enable: "Enable", disable: "Disable",
    install_preset: "Install", all_folders: "All folders",
    confirm_delete_folder: "Delete folder “{name}”?", confirm_delete_folder_rules: "{n} associated rule(s) will also be deleted. Files are not touched.",
    confirm_delete_rule: "Delete rule “{name}”?", confirm_delete_detail: "This does not modify files on disk.",
    confirm_run_title: "Confirm execution", confirm_run: "{n} active rule(s) will run on your real files. Simulating first is recommended.",
    confirm_destructive: "Some rules send files to the internal trash or overwrite destinations (backup first):",
    confirm_undo_title: "Revert batch", confirm_undo: "SiftFlow will try to undo {n} operation(s) of batch {id}.",
    confirm_import_title: "Import configuration", confirm_import: "{f} folder(s) and {r} rule(s) will be imported.",
    confirm_import_destructive: "Includes destructive rules (trash/overwrite).",
    btn_confirm: "Confirm", btn_delete: "Delete", btn_execute: "Run", btn_undo: "Revert", btn_import: "Import",
    toast_saved: "Saved", toast_deleted: "Deleted", toast_preset: "Preset “{name}” installed",
    toast_sim_done: "Simulation ready: {n} operation(s)", toast_exec_done: "Executed {n} operation(s), {e} error(s)",
    toast_reverted: "Batch reverted", toast_undo_warn: "Batch ended in state “{state}”. Check the history.",
    toast_recovered: "Recovered {n} batch(es)", toast_recover_warn: "Recovery finished with conflicts ({n})",
    toast_imported: "Imported {f} folder(s) and {r} rule(s)", toast_invalid_json: "The file is not valid JSON",
    toast_autostart_on: "Autostart enabled", toast_autostart_off: "Autostart disabled",
    toast_conn: "Could not reach SiftFlow", err_need_cond: "Add at least one condition with a value.",
    err_need_act: "Add at least one action.", err_need_target: "Action “{a}” needs a target.",
    sim_summary: "Scanned: {s} · Matched: {m} · Operations: {o}",
    hist_meta: "Scanned {s} · Matched {m} · Executed {x} · Errors {e}", hist_ops: "Show {n} operation(s)",
    kind_sim: "Simulation", kind_real: "Real", undo: "Undo",
    st_planned: "planned", st_executed: "executed", st_skipped: "skipped", st_error: "error", st_conflict: "conflict",
    st_rejected: "rejected", st_reverted: "reverted",
  },
};

const COND_TYPES = ["extension", "name_contains", "name_regex", "size_gt_kb", "size_lt_kb", "age_days_gt", "content_contains", "item_type"];
const ACT_TYPES = ["move", "copy", "rename", "archive_zip", "trash"];
const COLLISIONS = ["rename_counter", "skip", "overwrite"];

/* ---------- helpers ---------- */

function t(key, vars) {
  const dict = I18N[state.lang] || I18N.es;
  let s = dict[key] ?? I18N.es[key] ?? key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
  return s;
}

function $(id) { return document.getElementById(id); }

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function option(value, label, selected) {
  const o = el("option", "", label);
  o.value = value;
  if (selected) o.selected = true;
  return o;
}

function clearNode(node) { while (node.firstChild) node.removeChild(node.firstChild); }

function getToken() {
  const meta = document.querySelector('meta[name="siftflow-token"]');
  return meta ? meta.getAttribute("content") : "";
}

function isDestructive(rule) {
  return rule.enabled && rule.actions.some((a) => a.type === "trash" || a.collision === "overwrite");
}

function fmtBytes(bytes) {
  if (!bytes) return "0 KB";
  const units = ["KB", "MB", "GB", "TB"];
  let v = bytes / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(i === 0 ? 1 : 2)} ${units[i]}`;
}

function fmtError(detail) {
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc || []).filter((x) => x !== "body").join(".")}: ${d.msg}`).join(" · ");
  }
  return detail || "API error";
}

async function api(path, opts = {}) {
  let res;
  try {
    res = await fetch(path, {
      ...opts,
      headers: { "Content-Type": "application/json", "X-SiftFlow-Token": getToken(), ...(opts.headers || {}) },
    });
  } catch (_) {
    throw new Error(t("toast_conn"));
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(fmtError(err.detail));
  }
  return res.json();
}

function toast(msg, kind = "info") {
  const stack = $("toast-stack");
  const node = el("div", `toast toast-${kind}`, msg);
  stack.appendChild(node);
  setTimeout(() => node.classList.add("leaving"), kind === "error" ? 5200 : 3200);
  setTimeout(() => node.remove(), kind === "error" ? 5600 : 3600);
}

async function guarded(fn) {
  try { return await fn(); } catch (e) { toast(e.message, "error"); return undefined; }
}

/* ---------- modals ---------- */

function openModal(id) {
  const m = $(id);
  m.classList.remove("hidden");
  const first = m.querySelector("input:not([type=hidden]), select, button");
  if (first) setTimeout(() => first.focus(), 30);
}
function closeModal(id) { $(id).classList.add("hidden"); }

let confirmResolver = null;
function confirmDialog({ title, summary, details = [], okLabel, danger = true }) {
  $("confirm-title").textContent = title;
  $("confirm-summary").textContent = summary || "";
  const box = $("confirm-details");
  clearNode(box);
  details.forEach((line) => box.appendChild(el("div", "", line)));
  box.classList.toggle("hidden", !details.length);
  const ok = $("btn-confirm-proceed");
  ok.textContent = okLabel || t("btn_confirm");
  ok.className = danger ? "btn-danger-solid" : "btn-primary";
  openModal("modal-confirm");
  setTimeout(() => ok.focus(), 40);
  return new Promise((resolve) => { confirmResolver = resolve; });
}
function settleConfirm(ans) {
  closeModal("modal-confirm");
  if (confirmResolver) { const r = confirmResolver; confirmResolver = null; r(ans); }
}

/* ---------- i18n & tabs ---------- */

function applyLang(lang) {
  state.lang = I18N[lang] ? lang : "es";
  localStorage.setItem("sf_lang", state.lang);
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((n) => { n.placeholder = t(n.dataset.i18nPlaceholder); });
  document.querySelectorAll("[data-i18n-title]").forEach((n) => { n.title = t(n.dataset.i18nTitle); });
  $("lang-es").classList.toggle("active-lang", state.lang === "es");
  $("lang-en").classList.toggle("active-lang", state.lang === "en");
  updateTitle();
  renderAll();
}

function updateTitle() {
  $("page-title").textContent = t(`title_${state.tab}`);
  $("page-sub").textContent = t(`sub_${state.tab}`);
}

function switchTab(name) {
  state.tab = name;
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${name}`));
  updateTitle();
}

/* ---------- data ---------- */

async function refreshAll() {
  const [stats, folders, rules, presets, history] = await Promise.all([
    api("/api/stats"), api("/api/folders"), api("/api/rules"), api("/api/presets"), api("/api/history?limit=50"),
  ]);
  Object.assign(state, { folders, rules, presets, history, autostart: Boolean(stats.autostart_enabled) });
  $("kpi-folders").textContent = stats.active_folders;
  $("kpi-rules").textContent = stats.active_rules;
  $("kpi-files").textContent = stats.files_processed;
  $("kpi-bytes").textContent = fmtBytes(stats.bytes_processed);
  $("recovery-banner").classList.toggle("hidden", !stats.interrupted_count);
  $("chk-autostart").checked = state.autostart;
  renderAll();
}

function renderAll() {
  renderOnboarding();
  renderFolders();
  renderRules();
  renderFolderSelects();
  renderPresets();
  renderHistory();
}

function renderOnboarding() {
  const hasFolder = state.folders.length > 0;
  const hasRule = state.rules.length > 0;
  const hasRun = state.history.length > 0;
  $("onboarding").classList.toggle("hidden", hasFolder && hasRule && hasRun);
  $("step-folder").classList.toggle("done", hasFolder);
  $("step-rule").classList.toggle("done", hasRule);
  $("step-sim").classList.toggle("done", hasRun);
}

function emptyState(text, btnLabel, onClick) {
  const box = el("div", "empty-state");
  box.appendChild(el("div", "muted", text));
  if (btnLabel) {
    const b = el("button", "btn-secondary btn-sm", btnLabel);
    b.addEventListener("click", onClick);
    box.appendChild(b);
  }
  return box;
}

function renderFolders() {
  const wrap = $("folders-list");
  clearNode(wrap);
  if (!state.folders.length) {
    wrap.appendChild(emptyState(t("no_folders"), t("btn_add_folder"), () => openFolderModal()));
    return;
  }
  state.folders.forEach((f) => {
    const card = el("div", `item-card${f.enabled ? "" : " is-disabled"}`);
    const left = el("div", "item-body");
    const title = el("div", "item-title");
    title.appendChild(el("span", "", f.name));
    title.appendChild(el("span", "badge", f.recursive ? t("badge_recursive") : t("badge_level1")));
    if (!f.enabled) title.appendChild(el("span", "badge badge-muted", t("badge_disabled")));
    left.appendChild(title);
    left.appendChild(el("div", "item-meta mono", f.path));
    const nRules = state.rules.filter((r) => r.folder_id === f.id).length;
    left.appendChild(el("div", "item-meta", `${nRules} ${state.lang === "en" ? "rule(s)" : "regla(s)"}`));

    const actions = el("div", "item-actions");
    actions.appendChild(toggleSwitch(f.enabled, (on) => saveFolder({ ...f, enabled: on })));
    actions.appendChild(iconBtn("✎", t("edit"), () => openFolderModal(f)));
    actions.appendChild(iconBtn("🗑", t("delete"), () => removeFolder(f), "danger"));
    card.appendChild(left);
    card.appendChild(actions);
    wrap.appendChild(card);
  });
}

function iconBtn(icon, label, onClick, variant = "") {
  const b = el("button", `icon-btn ${variant}`, icon);
  b.title = label;
  b.setAttribute("aria-label", label);
  b.addEventListener("click", onClick);
  return b;
}

function toggleSwitch(on, onChange) {
  const lbl = el("label", "toggle");
  lbl.title = on ? t("disable") : t("enable");
  const input = el("input");
  input.type = "checkbox";
  input.checked = on;
  input.setAttribute("aria-label", lbl.title);
  input.addEventListener("change", () => onChange(input.checked));
  lbl.appendChild(input);
  lbl.appendChild(el("span", "toggle-track"));
  return lbl;
}

function describeCondition(c) {
  let val = c.value;
  if (c.type === "item_type") val = c.value === "dir" ? t("item_dir") : t("item_file");
  return `${c.negate ? t("lbl_negate") + " " : ""}${t("cond_" + c.type)}: ${val}`;
}

function describeAction(a) {
  const base = t("act_" + a.type);
  if (a.type === "trash") return base;
  const col = a.collision && a.collision !== "rename_counter" ? ` (${t("col_" + a.collision)})` : "";
  return `${base} ${a.target}${col}`;
}

function renderRules() {
  const wrap = $("rules-list");
  clearNode(wrap);
  if (!state.rules.length) {
    if (state.folders.length) {
      wrap.appendChild(emptyState(t("no_rules"), t("btn_add_rule"), () => openRuleModal()));
    } else {
      wrap.appendChild(emptyState(t("no_rules")));
    }
    return;
  }
  const q = ($("rules-filter").value || "").trim().toLowerCase();
  const folderMap = Object.fromEntries(state.folders.map((f) => [f.id, f.name]));
  const visible = state.rules.filter((r) => !q || `${r.name} ${r.description} ${folderMap[r.folder_id] || ""}`.toLowerCase().includes(q));
  if (!visible.length) { wrap.appendChild(el("div", "muted empty-state", t("no_rules_match"))); return; }

  visible.forEach((r) => {
    const card = el("div", `item-card${r.enabled ? "" : " is-disabled"}`);
    const left = el("div", "item-body");
    const title = el("div", "item-title");
    title.appendChild(el("span", "", r.name));
    title.appendChild(el("span", "badge badge-amber", folderMap[r.folder_id] || r.folder_id));
    if (isDestructive({ ...r, enabled: true })) title.appendChild(el("span", "badge badge-red", "⚠"));
    left.appendChild(title);
    if (r.description) left.appendChild(el("div", "item-meta", r.description));
    const joiner = r.match_mode === "any" ? (state.lang === "en" ? " OR " : " O ") : (state.lang === "en" ? " AND " : " Y ");
    const ifLine = el("div", "rule-line");
    ifLine.appendChild(el("span", "kw", state.lang === "en" ? "IF" : "SI"));
    ifLine.appendChild(el("span", "mono", r.conditions.map(describeCondition).join(joiner)));
    const thenLine = el("div", "rule-line");
    thenLine.appendChild(el("span", "kw", state.lang === "en" ? "THEN" : "ENTONCES"));
    thenLine.appendChild(el("span", "mono", r.actions.map(describeAction).join(" → ")));
    left.appendChild(ifLine);
    left.appendChild(thenLine);

    const actions = el("div", "item-actions");
    actions.appendChild(toggleSwitch(r.enabled, (on) => saveRule({ ...r, enabled: on })));
    actions.appendChild(iconBtn("✎", t("edit"), () => openRuleModal(r)));
    actions.appendChild(iconBtn("🗑", t("delete"), () => removeRule(r), "danger"));
    card.appendChild(left);
    card.appendChild(actions);
    wrap.appendChild(card);
  });
}

function renderFolderSelects() {
  const fill = (sel, withAll) => {
    const prev = sel.value;
    clearNode(sel);
    if (withAll) sel.appendChild(option("", t("all_folders")));
    if (!state.folders.length && !withAll) { sel.appendChild(option("", "—")); return; }
    state.folders.forEach((f) => sel.appendChild(option(f.id, f.name)));
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
  };
  fill($("rul-folder"), false);
  fill($("preset-folder-select"), false);
  fill($("sim-folder"), true);
}

function renderPresets() {
  const wrap = $("presets-grid");
  clearNode(wrap);
  state.presets.forEach((p) => {
    const card = el("div", "preset-card");
    const top = el("div");
    top.appendChild(el("div", "item-title", p.name));
    top.appendChild(el("div", "item-meta", p.description));
    const joiner = p.match_mode === "any" ? " | " : " & ";
    top.appendChild(el("div", "preset-spec mono", (p.conditions || []).map(describeCondition).join(joiner)));
    top.appendChild(el("div", "preset-spec mono", "→ " + (p.actions || []).map(describeAction).join(" → ")));
    const btn = el("button", "btn-secondary btn-sm", t("install_preset"));
    btn.disabled = !state.folders.length;
    btn.title = state.folders.length ? "" : t("need_folder_first");
    btn.addEventListener("click", () => installPreset(p));
    card.appendChild(top);
    card.appendChild(btn);
    wrap.appendChild(card);
  });
}

function statusBadge(status) {
  const cls = {
    executed: "badge-green", reverted: "badge-amber", planned: "", skipped: "badge-muted",
    error: "badge-red", conflict: "badge-red", rejected: "badge-red",
  }[status] ?? "";
  return el("span", `badge ${cls}`, t("st_" + status) === "st_" + status ? status : t("st_" + status));
}

function renderHistory() {
  const wrap = $("history-list");
  clearNode(wrap);
  const hideSim = $("chk-hide-sim").checked;
  const items = state.history.filter((b) => !(hideSim && b.dry_run));
  if (!items.length) { wrap.appendChild(emptyState(t("no_history"))); return; }

  items.forEach((b) => {
    const card = el("div", "item-card history-card");
    const left = el("div", "item-body");
    const title = el("div", "item-title");
    title.appendChild(el("span", "", new Date(b.timestamp).toLocaleString(state.lang === "en" ? "en-US" : "es-AR")));
    title.appendChild(el("span", b.dry_run ? "badge badge-muted" : "badge", b.dry_run ? t("kind_sim") : t("kind_real")));
    const stateCls = b.state === "completed" ? "badge-green" : b.state === "reverted" ? "badge-amber" : b.state === "simulated" ? "badge-muted" : "badge-red";
    title.appendChild(el("span", `badge ${stateCls}`, b.state));
    left.appendChild(title);
    left.appendChild(el("div", "item-meta mono", b.batch_id));
    left.appendChild(el("div", "item-meta", t("hist_meta", { s: b.total_scanned, m: b.total_matched, x: b.total_executed, e: b.total_errors })));

    const ops = b.operations || [];
    if (ops.length) {
      const det = el("details", "ops-details");
      det.appendChild(el("summary", "", t("hist_ops", { n: ops.length })));
      const list = el("div", "ops-list");
      ops.slice(0, 200).forEach((op) => {
        const row = el("div", "op-row");
        row.appendChild(statusBadge(op.status));
        row.appendChild(el("span", "mono op-path", `${op.source_path} → ${op.destination_path}`));
        if (op.message) row.appendChild(el("span", "muted small", op.message));
        list.appendChild(row);
      });
      det.appendChild(list);
      left.appendChild(det);
    }

    const actions = el("div", "item-actions");
    const canUndo = !b.dry_run && !b.reverted && b.state !== "reverted" && ops.length > 0;
    if (canUndo) {
      const btn = el("button", "btn-secondary btn-sm", t("undo"));
      btn.addEventListener("click", () => undoBatch(b));
      actions.appendChild(btn);
    }
    card.appendChild(left);
    card.appendChild(actions);
    wrap.appendChild(card);
  });
}

/* ---------- rule editor ---------- */

function condRow(cond = { type: "extension", value: "", negate: false }) {
  const row = el("div", "edit-row cond-row");
  const typeSel = el("select", "input-sm");
  COND_TYPES.forEach((ct) => typeSel.appendChild(option(ct, t("cond_" + ct), ct === cond.type)));
  const valWrap = el("div", "val-wrap");

  const renderValue = (value) => {
    clearNode(valWrap);
    let input;
    if (typeSel.value === "item_type") {
      input = el("select", "input-sm cond-value");
      input.appendChild(option("file", t("item_file"), value !== "dir"));
      input.appendChild(option("dir", t("item_dir"), value === "dir"));
    } else {
      input = el("input", "input-sm cond-value");
      const numeric = ["size_gt_kb", "size_lt_kb", "age_days_gt"].includes(typeSel.value);
      input.type = numeric ? "number" : "text";
      if (numeric) { input.min = "0"; input.step = "any"; }
      input.placeholder = t("ph_" + typeSel.value);
      input.value = value || "";
      input.required = true;
    }
    valWrap.appendChild(input);
  };
  typeSel.addEventListener("change", () => renderValue(""));
  renderValue(cond.value);

  const neg = el("label", "checkbox-row neg");
  const negInput = el("input");
  negInput.type = "checkbox";
  negInput.className = "cond-negate";
  negInput.checked = Boolean(cond.negate);
  neg.appendChild(negInput);
  neg.appendChild(el("span", "", t("lbl_negate")));

  typeSel.classList.add("cond-type");
  row.appendChild(neg);
  row.appendChild(typeSel);
  row.appendChild(valWrap);
  row.appendChild(iconBtn("✕", t("remove"), () => row.remove(), "danger"));
  return row;
}

function actRow(act = { type: "move", target: "", collision: "rename_counter" }) {
  const row = el("div", "edit-row act-row");
  const typeSel = el("select", "input-sm act-type");
  ACT_TYPES.forEach((at) => typeSel.appendChild(option(at, t("act_" + at), at === act.type)));
  const target = el("input", "input-sm act-target");
  target.type = "text";
  target.value = act.target || "";
  target.spellcheck = false;
  const colSel = el("select", "input-sm act-collision");
  COLLISIONS.forEach((c) => colSel.appendChild(option(c, t("col_" + c), c === (act.collision || "rename_counter"))));

  const sync = () => {
    const isTrash = typeSel.value === "trash";
    target.classList.toggle("hidden", isTrash);
    colSel.classList.toggle("hidden", isTrash);
    target.placeholder = t("ph_" + typeSel.value);
  };
  typeSel.addEventListener("change", sync);
  sync();

  row.appendChild(typeSel);
  row.appendChild(target);
  row.appendChild(colSel);
  row.appendChild(iconBtn("✕", t("remove"), () => row.remove(), "danger"));
  return row;
}

function openRuleModal(rule) {
  if (!state.folders.length) { toast(t("need_folder_first"), "error"); openFolderModal(); return; }
  const r = rule || {};
  $("mdl-rule-title").textContent = rule ? t("mdl_rule_edit") : t("mdl_rule_new");
  $("rul-id").value = r.id || "";
  $("rul-name").value = r.name || "";
  $("rul-desc").value = r.description || "";
  $("rul-folder").value = r.folder_id || state.folders[0].id;
  $("rul-mode").value = r.match_mode || "all";
  $("rul-priority").value = r.priority ?? 100;
  $("rul-stop").checked = r.stop_on_match ?? true;
  $("rul-enabled").checked = r.enabled ?? true;
  const conds = $("cond-list");
  const acts = $("act-list");
  clearNode(conds);
  clearNode(acts);
  (r.conditions && r.conditions.length ? r.conditions : [undefined]).forEach((c) => conds.appendChild(condRow(c)));
  (r.actions && r.actions.length ? r.actions : [undefined]).forEach((a) => acts.appendChild(actRow(a)));
  openModal("modal-rule");
}

function collectRule() {
  const conditions = [...document.querySelectorAll("#cond-list .cond-row")].map((row) => ({
    type: row.querySelector(".cond-type").value,
    value: String(row.querySelector(".cond-value").value || "").trim(),
    negate: row.querySelector(".cond-negate").checked,
  })).filter((c) => c.value);
  const actions = [...document.querySelectorAll("#act-list .act-row")].map((row) => {
    const type = row.querySelector(".act-type").value;
    return {
      type,
      target: type === "trash" ? "" : row.querySelector(".act-target").value.trim(),
      collision: type === "trash" ? "rename_counter" : row.querySelector(".act-collision").value,
    };
  });
  if (!conditions.length) throw new Error(t("err_need_cond"));
  if (!actions.length) throw new Error(t("err_need_act"));
  const missing = actions.find((a) => a.type !== "trash" && !a.target);
  if (missing) throw new Error(t("err_need_target", { a: t("act_" + missing.type) }));

  const payload = {
    name: $("rul-name").value.trim(),
    description: $("rul-desc").value.trim(),
    folder_id: $("rul-folder").value,
    match_mode: $("rul-mode").value,
    priority: parseInt($("rul-priority").value, 10) || 100,
    stop_on_match: $("rul-stop").checked,
    enabled: $("rul-enabled").checked,
    conditions,
    actions,
  };
  const id = $("rul-id").value;
  if (id) {
    payload.id = id;
    const existing = state.rules.find((x) => x.id === id);
    if (existing) payload.created_at = existing.created_at;
  }
  return payload;
}

async function saveRule(rule) {
  await guarded(async () => {
    await api("/api/rules", { method: "POST", body: JSON.stringify(rule) });
    toast(t("toast_saved"), "success");
  });
  await guarded(refreshAll);
}

/* ---------- folders ---------- */

function openFolderModal(folder) {
  const f = folder || {};
  $("mdl-folder-title").textContent = folder ? t("mdl_folder_edit") : t("mdl_folder_new");
  $("fld-id").value = f.id || "";
  $("fld-name").value = f.name || "";
  $("fld-path").value = f.path || "";
  $("fld-recursive").checked = Boolean(f.recursive);
  $("fld-enabled").checked = f.enabled ?? true;
  openModal("modal-folder");
}

async function saveFolder(folder) {
  const ok = await guarded(async () => {
    await api("/api/folders", { method: "POST", body: JSON.stringify(folder) });
    toast(t("toast_saved"), "success");
    return true;
  });
  await guarded(refreshAll);
  return ok;
}

async function removeFolder(f) {
  const n = state.rules.filter((r) => r.folder_id === f.id).length;
  const ok = await confirmDialog({
    title: t("confirm_delete_folder", { name: f.name }),
    summary: n ? t("confirm_delete_folder_rules", { n }) : t("confirm_delete_detail"),
    okLabel: t("btn_delete"),
  });
  if (!ok) return;
  await guarded(async () => {
    await api(`/api/folders/${encodeURIComponent(f.id)}`, { method: "DELETE" });
    toast(t("toast_deleted"), "success");
  });
  await guarded(refreshAll);
}

async function removeRule(r) {
  const ok = await confirmDialog({ title: t("confirm_delete_rule", { name: r.name }), summary: t("confirm_delete_detail"), okLabel: t("btn_delete") });
  if (!ok) return;
  await guarded(async () => {
    await api(`/api/rules/${encodeURIComponent(r.id)}`, { method: "DELETE" });
    toast(t("toast_deleted"), "success");
  });
  await guarded(refreshAll);
}

async function installPreset(p) {
  const folderId = $("preset-folder-select").value;
  if (!folderId) { toast(t("need_folder_first"), "error"); return; }
  const ok = await guarded(async () => {
    await api("/api/presets/install", { method: "POST", body: JSON.stringify({ preset_id: p.id, folder_id: folderId }) });
    toast(t("toast_preset", { name: p.name }), "success");
    return true;
  });
  await guarded(refreshAll);
  if (ok) switchTab("rules");
}

/* ---------- execution ---------- */

function setBusy(busy) {
  state.busy = busy;
  ["btn-dry-run", "btn-run-now", "btn-sim-run"].forEach((id) => { $(id).disabled = busy; });
  document.body.classList.toggle("busy", busy);
}

function renderSimulation(batch) {
  $("sim-summary").textContent = t("sim_summary", { s: batch.total_scanned, m: batch.total_matched, o: batch.operations.length });
  const tbody = $("sim-tbody");
  clearNode(tbody);
  if (!batch.operations.length) {
    const tr = el("tr");
    const td = el("td", "muted", t("no_matches"));
    td.colSpan = 5;
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }
  batch.operations.forEach((op) => {
    const tr = el("tr");
    tr.appendChild(el("td", "", op.rule_name));
    tr.appendChild(el("td", "", t("act_" + op.action_type)));
    tr.appendChild(el("td", "path-cell", op.source_path));
    tr.appendChild(el("td", "path-cell", op.destination_path));
    const stTd = el("td");
    stTd.appendChild(statusBadge(op.status));
    if (op.message) stTd.title = op.message;
    tr.appendChild(stTd);
    tbody.appendChild(tr);
  });
}

async function runEngine(dryRun, folderId = null) {
  if (state.busy) return;
  const scoped = state.rules.filter((r) => r.enabled && (!folderId || r.folder_id === folderId));
  const destructive = scoped.filter(isDestructive);
  if (!dryRun) {
    const ok = await confirmDialog({
      title: t("confirm_run_title"),
      summary: t("confirm_run", { n: scoped.length }) + (destructive.length ? " " + t("confirm_destructive") : ""),
      details: destructive.map((r) => `${r.name}: ${r.actions.map(describeAction).join(" → ")}`),
      okLabel: t("btn_execute"),
      danger: destructive.length > 0,
    });
    if (!ok) return;
  }
  setBusy(true);
  try {
    const stability = parseFloat($("stability-seconds").value);
    const batch = await api("/api/execute", {
      method: "POST",
      body: JSON.stringify({
        folder_id: folderId,
        dry_run: dryRun,
        stability_seconds: Number.isFinite(stability) ? Math.max(0, stability) : 0.25,
        allow_destructive: !dryRun && destructive.length > 0,
      }),
    });
    if (dryRun) {
      switchTab("simulator");
      renderSimulation(batch);
      toast(t("toast_sim_done", { n: batch.operations.length }), "success");
    } else {
      toast(t("toast_exec_done", { n: batch.total_executed, e: batch.total_errors }), batch.total_errors ? "error" : "success");
    }
  } catch (e) {
    toast(e.message, "error");
  } finally {
    setBusy(false);
  }
  await guarded(refreshAll);
}

async function undoBatch(b) {
  const ok = await confirmDialog({
    title: t("confirm_undo_title"),
    summary: t("confirm_undo", { n: b.operations.length, id: b.batch_id }),
    okLabel: t("btn_undo"),
    danger: false,
  });
  if (!ok) return;
  await guarded(async () => {
    const res = await api(`/api/undo/${encodeURIComponent(b.batch_id)}`, { method: "POST" });
    if (res.state === "reverted") toast(t("toast_reverted"), "success");
    else toast(t("toast_undo_warn", { state: res.state }), "error");
  });
  await guarded(refreshAll);
}

/* ---------- wiring ---------- */

document.querySelectorAll(".nav-btn").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
$("btn-dry-run").addEventListener("click", () => runEngine(true));
$("btn-sim-run").addEventListener("click", () => runEngine(true, $("sim-folder").value || null));
$("btn-run-now").addEventListener("click", () => runEngine(false));
$("btn-refresh-history").addEventListener("click", () => guarded(refreshAll));
$("chk-hide-sim").addEventListener("change", renderHistory);
$("rules-filter").addEventListener("input", renderRules);
$("lang-es").addEventListener("click", () => applyLang("es"));
$("lang-en").addEventListener("click", () => applyLang("en"));

$("btn-dismiss-beta").addEventListener("click", () => {
  $("beta-banner").classList.add("hidden");
  localStorage.setItem("sf_beta_dismissed", "1");
});
if (localStorage.getItem("sf_beta_dismissed")) $("beta-banner").classList.add("hidden");

$("chk-autostart").addEventListener("change", async (e) => {
  const desired = e.target.checked;
  await guarded(async () => {
    const res = await api("/api/system/autostart", { method: "POST", body: JSON.stringify({ enabled: desired }) });
    state.autostart = Boolean(res.enabled);
    toast(state.autostart ? t("toast_autostart_on") : t("toast_autostart_off"), "success");
  });
  e.target.checked = state.autostart;
});

$("btn-recover").addEventListener("click", () => guarded(async () => {
  const res = await api("/api/recovery", { method: "POST" });
  const hasWarn = (res.batches || []).some((b) => b.state !== "reverted");
  toast(hasWarn ? t("toast_recover_warn", { n: res.recovered_count }) : t("toast_recovered", { n: res.recovered_count }), hasWarn ? "error" : "success");
  await refreshAll();
}));

$("btn-new-folder").addEventListener("click", () => openFolderModal());
$("btn-new-rule").addEventListener("click", () => openRuleModal());
$("btn-add-cond").addEventListener("click", () => $("cond-list").appendChild(condRow()));
$("btn-add-act").addEventListener("click", () => $("act-list").appendChild(actRow()));
document.querySelectorAll("[data-close]").forEach((btn) => btn.addEventListener("click", () => closeModal(btn.dataset.close)));
$("btn-confirm-proceed").addEventListener("click", () => settleConfirm(true));
$("btn-confirm-cancel").addEventListener("click", () => settleConfirm(false));

document.querySelectorAll(".modal").forEach((m) => m.addEventListener("mousedown", (e) => {
  if (e.target !== m) return;
  if (m.id === "modal-confirm") settleConfirm(false); else closeModal(m.id);
}));
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const open = [...document.querySelectorAll(".modal:not(.hidden)")].pop();
  if (!open) return;
  if (open.id === "modal-confirm") settleConfirm(false); else closeModal(open.id);
});

$("form-folder").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = $("fld-id").value;
  const existing = state.folders.find((f) => f.id === id);
  const ok = await saveFolder({
    ...(existing || {}),
    ...(id ? { id } : {}),
    name: $("fld-name").value.trim(),
    path: $("fld-path").value.trim(),
    recursive: $("fld-recursive").checked,
    enabled: $("fld-enabled").checked,
  });
  if (ok) closeModal("modal-folder");
});

$("form-rule").addEventListener("submit", async (e) => {
  e.preventDefault();
  const ok = await guarded(async () => {
    await api("/api/rules", { method: "POST", body: JSON.stringify(collectRule()) });
    toast(t("toast_saved"), "success");
    return true;
  });
  if (ok) { closeModal("modal-rule"); await guarded(refreshAll); }
});

$("btn-export").addEventListener("click", () => guarded(async () => {
  const data = await api("/api/export");
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `siftflow-config-${new Date().toISOString().slice(0, 10)}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}));

$("input-import").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  e.target.value = ""; // allow re-importing the same file
  if (!file) return;
  let parsed;
  try { parsed = JSON.parse(await file.text()); } catch (_) { toast(t("toast_invalid_json"), "error"); return; }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) { toast(t("toast_invalid_json"), "error"); return; }
  const rules = Array.isArray(parsed.rules) ? parsed.rules : [];
  const folders = Array.isArray(parsed.folders) ? parsed.folders : [];
  const destructive = rules.some((r) => (r.actions || []).some((a) => a.type === "trash" || a.collision === "overwrite"));
  const ok = await confirmDialog({
    title: t("confirm_import_title"),
    summary: t("confirm_import", { f: folders.length, r: rules.length }) + (destructive ? " " + t("confirm_import_destructive") : ""),
    okLabel: t("btn_import"),
    danger: destructive,
  });
  if (!ok) return;
  parsed.confirm_destructive = destructive;
  await guarded(async () => {
    const res = await api("/api/import", { method: "POST", body: JSON.stringify(parsed) });
    toast(t("toast_imported", { f: res.folders, r: res.rules }), "success");
    await refreshAll();
  });
});

(async function init() {
  applyLang(state.lang);
  switchTab("rules");
  guarded(async () => {
    const h = await api("/api/health");
    $("app-version").textContent = `v${h.version}`;
  });
  await guarded(refreshAll);
})();

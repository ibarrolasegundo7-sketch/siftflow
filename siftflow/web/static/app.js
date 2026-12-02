const state = { folders: [], rules: [], presets: [], history: [], lang: localStorage.getItem("sf_lang") || "es", autostart: false };

const I18N = {
  es: {
    nav_rules: "Reglas & Carpetas", nav_sim: "Simulador Dry-Run", nav_presets: "Plantillas Listas", nav_history: "Historial & Rollback",
    local_badge: "100% Local · Token Protegido", export_btn: "Exportar JSON", import_btn: "Importar",
    page_title: "Reglas y Carpetas Vigiladas", page_sub: "Automatiza descargas, facturas, capturas y archivos sin suscripciones.",
    btn_dry: "Simular (Dry-Run)", btn_run: "Ejecutar Reglas Ahora",
    kpi_folders: "Carpetas Activas", kpi_rules: "Reglas Activas", kpi_files: "Archivos Organizados", kpi_bytes: "Volumen Procesado",
    hdr_folders: "Carpetas Vigiladas", btn_add_folder: "+ Carpeta", hdr_rules: "Reglas de Automatización", btn_add_rule: "+ Nueva Regla",
    hdr_sim: "Vista Previa de Simulación (Dry-Run)", sim_hint: "Ejecuta una simulación para previsualizar cambios sin tocar el disco.",
    th_rule: "Regla", th_action: "Acción", th_src: "Origen", th_dest: "Destino Proyectado", th_status: "Estado",
    hdr_presets: "Biblioteca de Plantillas", lbl_dest_folder: "Carpeta destino:",
    hdr_history: "Historial de Ejecuciones y Rollback", btn_refresh: "Actualizar",
    recovery_msg: "Se detectaron ejecuciones interrumpidas tras un cierre inesperado.", recover_btn: "Recuperar / Revertir",
    mdl_folder_title: "Añadir Carpeta Vigilada", lbl_name: "Nombre descriptivo", lbl_path: "Ruta absoluta o con ~",
    lbl_recursive: "Incluir subcarpetas recursivamente", btn_cancel: "Cancelar", btn_save: "Guardar",
    mdl_rule_title: "Crear Regla de Automatización", lbl_rule_name: "Nombre de la regla", lbl_watch_folder: "Carpeta vigilada",
    lbl_desc: "Descripción", lbl_mode: "Modo de coincidencia", lbl_cond: "Condición Principal", lbl_act: "Acción y Colisión",
    btn_create_rule: "Crear Regla", autostart_on: "Inicio automático: ON", autostart_off: "Inicio automático: OFF"
  },
  en: {
    nav_rules: "Rules & Folders", nav_sim: "Dry-Run Simulator", nav_presets: "Ready Presets", nav_history: "History & Rollback",
    local_badge: "100% Local · Token Protected", export_btn: "Export JSON", import_btn: "Import",
    page_title: "Rules & Watched Folders", page_sub: "Automate downloads, invoices, screenshots, and files with zero subscriptions.",
    btn_dry: "Simulate (Dry-Run)", btn_run: "Run Rules Now",
    kpi_folders: "Active Folders", kpi_rules: "Active Rules", kpi_files: "Files Organized", kpi_bytes: "Data Processed",
    hdr_folders: "Watched Folders", btn_add_folder: "+ Folder", hdr_rules: "Automation Rules", btn_add_rule: "+ New Rule",
    hdr_sim: "Dry-Run Simulation Preview", sim_hint: "Run a simulation to preview exact changes without touching disk.",
    th_rule: "Rule", th_action: "Action", th_src: "Source", th_dest: "Projected Destination", th_status: "Status",
    hdr_presets: "Preset Library", lbl_dest_folder: "Target folder:",
    hdr_history: "Execution History & Rollback", btn_refresh: "Refresh",
    recovery_msg: "Interrupted executions were detected after an unexpected shutdown.", recover_btn: "Recover / Rollback",
    mdl_folder_title: "Add Watched Folder", lbl_name: "Display name", lbl_path: "Absolute path or ~",
    lbl_recursive: "Include subfolders recursively", btn_cancel: "Cancel", btn_save: "Save",
    mdl_rule_title: "Create Automation Rule", lbl_rule_name: "Rule name", lbl_watch_folder: "Watched folder",
    lbl_desc: "Description", lbl_mode: "Match mode", lbl_cond: "Primary Condition", lbl_act: "Action & Collision",
    btn_create_rule: "Create Rule", autostart_on: "Autostart: ON", autostart_off: "Autostart: OFF"
  }
};

function getToken() {
  const meta = document.querySelector('meta[name="siftflow-token"]');
  return meta ? meta.getAttribute("content") : "";
}

function applyLang(lang) {
  state.lang = lang;
  localStorage.setItem("sf_lang", lang);
  const dict = I18N[lang] || I18N.es;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.getAttribute("data-i18n");
    if (dict[k]) el.textContent = dict[k];
  });
  document.getElementById("lang-es").classList.toggle("active-lang", lang === "es");
  document.getElementById("lang-en").classList.toggle("active-lang", lang === "en");
  updateAutostartBtn();
}

function updateAutostartBtn() {
  const dict = I18N[state.lang] || I18N.es;
  document.getElementById("btn-autostart").textContent = state.autostart ? dict.autostart_on : dict.autostart_off;
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      "X-SiftFlow-Token": getToken(),
      ...(opts.headers || {}),
    },
    ...opts,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "API Error");
  }
  return res.json();
}

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 3200);
}

function fmtBytes(bytes) {
  if (!bytes) return "0 KB";
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

async function refreshAll() {
  const [stats, folders, rules, presets, history] = await Promise.all([
    api("/api/stats"),
    api("/api/folders"),
    api("/api/rules"),
    api("/api/presets"),
    api("/api/history"),
  ]);
  state.folders = folders;
  state.rules = rules;
  state.presets = presets;
  state.history = history;
  state.autostart = Boolean(stats.autostart_enabled);

  document.getElementById("kpi-folders").textContent = stats.active_folders;
  document.getElementById("kpi-rules").textContent = stats.active_rules;
  document.getElementById("kpi-files").textContent = stats.files_processed;
  document.getElementById("kpi-bytes").textContent = fmtBytes(stats.bytes_processed);
  document.getElementById("recovery-banner").classList.toggle("hidden", !stats.interrupted_count);
  updateAutostartBtn();

  renderFolders();
  renderRules();
  renderFolderSelects();
  renderPresets();
  renderHistory();
}

function renderFolders() {
  const wrap = document.getElementById("folders-list");
  if (!state.folders.length) {
    wrap.innerHTML = `<div class="muted">${state.lang === "en" ? "No watched folders yet." : "No hay carpetas vigiladas."}</div>`;
    return;
  }
  wrap.innerHTML = state.folders.map((f) => `
    <div class="item-card">
      <div>
        <div class="item-title">
          ${escapeHtml(f.name)}
          <span class="badge">${f.recursive ? "Recursive" : "Level 1"}</span>
        </div>
        <div class="item-meta mono">${escapeHtml(f.path)}</div>
      </div>
      <div class="item-actions">
        <button class="btn-danger btn-sm" onclick="removeFolder('${f.id}')">${state.lang === "en" ? "Delete" : "Eliminar"}</button>
      </div>
    </div>
  `).join("");
}

function renderRules() {
  const wrap = document.getElementById("rules-list");
  if (!state.rules.length) {
    wrap.innerHTML = `<div class="muted">${state.lang === "en" ? "No rules configured." : "No hay reglas configuradas."}</div>`;
    return;
  }
  const folderMap = Object.fromEntries(state.folders.map((f) => [f.id, f.name]));
  wrap.innerHTML = state.rules.map((r) => {
    const condTxt = r.conditions.map((c) => `${c.type}: ${c.value}`).join(" · ");
    const actTxt = r.actions.map((a) => `${a.type} → ${a.target || "trash"}`).join(" · ");
    return `
      <div class="item-card">
        <div>
          <div class="item-title">
            ${escapeHtml(r.name)}
            <span class="badge badge-amber">${escapeHtml(folderMap[r.folder_id] || r.folder_id)}</span>
          </div>
          <div class="item-meta mono">IF (${r.match_mode.toUpperCase()}): ${escapeHtml(condTxt)}</div>
          <div class="item-meta mono">THEN: ${escapeHtml(actTxt)}</div>
        </div>
        <div class="item-actions">
          <button class="btn-danger btn-sm" onclick="removeRule('${r.id}')">${state.lang === "en" ? "Delete" : "Eliminar"}</button>
        </div>
      </div>
    `;
  }).join("");
}

function renderFolderSelects() {
  const opts = state.folders.map((f) => `<option value="${f.id}">${escapeHtml(f.name)} (${escapeHtml(f.path)})</option>`).join("");
  document.getElementById("rul-folder").innerHTML = opts || `<option value="">--</option>`;
  document.getElementById("preset-folder-select").innerHTML = opts || `<option value="">--</option>`;
}

function renderPresets() {
  const wrap = document.getElementById("presets-grid");
  wrap.innerHTML = state.presets.map((p) => `
    <div class="preset-card">
      <div>
        <div class="item-title">${escapeHtml(p.name)}</div>
        <div class="item-meta">${escapeHtml(p.description)}</div>
      </div>
      <button class="btn-secondary btn-sm" onclick="installPreset('${p.id}')">${state.lang === "en" ? "Install Preset" : "Instalar en carpeta"}</button>
    </div>
  `).join("");
}

function renderHistory() {
  const wrap = document.getElementById("history-list");
  if (!state.history.length) {
    wrap.innerHTML = `<div class="muted">${state.lang === "en" ? "No executions recorded yet." : "Aún no hay ejecuciones registradas."}</div>`;
    return;
  }
  wrap.innerHTML = state.history.map((b) => {
    const badge = b.dry_run
      ? `<span class="badge">DRY-RUN</span>`
      : b.reverted
        ? `<span class="badge badge-amber">REVERTED</span>`
        : `<span class="badge badge-green">EXECUTED</span>`;
    const canUndo = !b.dry_run && !b.reverted && b.total_executed > 0;
    return `
      <div class="item-card">
        <div>
          <div class="item-title mono">${b.batch_id} ${badge}</div>
          <div class="item-meta">${new Date(b.timestamp).toLocaleString()} · Scanned: ${b.total_scanned} · Matched: ${b.total_matched} · Executed: ${b.total_executed}</div>
        </div>
        <div class="item-actions">
          ${canUndo ? `<button class="btn-secondary btn-sm" onclick="undoBatch('${b.batch_id}')">Undo / Rollback</button>` : ""}
        </div>
      </div>
    `;
  }).join("");
}

async function runEngine(dryRun) {
  try {
    const batch = await api("/api/execute", { method: "POST", body: JSON.stringify({ dry_run: dryRun }) });
    if (dryRun) {
      switchTab("simulator");
      document.getElementById("sim-summary").textContent =
        `Scanned: ${batch.total_scanned} · Matched: ${batch.total_matched} · Operations: ${batch.operations.length}`;
      const tbody = document.getElementById("sim-tbody");
      tbody.innerHTML = batch.operations.length
        ? batch.operations.map((op) => `
            <tr>
              <td>${escapeHtml(op.rule_name)}</td>
              <td>${op.action_type}</td>
              <td>${escapeHtml(op.source_path)}</td>
              <td>${escapeHtml(op.destination_path)}</td>
              <td><span class="badge">${op.status}</span></td>
            </tr>
          `).join("")
        : `<tr><td colspan="5" class="muted">No files matched active rules.</td></tr>`;
      toast("Dry-Run completed");
    } else {
      toast(`Executed: ${batch.total_executed} operations`);
    }
    await refreshAll();
  } catch (e) {
    toast(e.message);
  }
}

window.removeFolder = async (id) => { await api(`/api/folders/${id}`, { method: "DELETE" }); toast("Deleted"); refreshAll(); };
window.removeRule = async (id) => { await api(`/api/rules/${id}`, { method: "DELETE" }); toast("Deleted"); refreshAll(); };
window.installPreset = async (presetId) => {
  const folderId = document.getElementById("preset-folder-select").value;
  if (!folderId) return toast("Select a folder first");
  await api("/api/presets/install", { method: "POST", body: JSON.stringify({ preset_id: presetId, folder_id: folderId }) });
  toast("Preset installed");
  await refreshAll();
  switchTab("rules");
};
window.undoBatch = async (batchId) => { await api(`/api/undo/${batchId}`, { method: "POST" }); toast(`Reverted ${batchId}`); refreshAll(); };

function switchTab(name) {
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${name}`));
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

document.querySelectorAll(".nav-btn").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
document.getElementById("btn-dry-run").addEventListener("click", () => runEngine(true));
document.getElementById("btn-run-now").addEventListener("click", () => runEngine(false));
document.getElementById("btn-refresh-history").addEventListener("click", refreshAll);
document.getElementById("lang-es").addEventListener("click", () => { applyLang("es"); refreshAll(); });
document.getElementById("lang-en").addEventListener("click", () => { applyLang("en"); refreshAll(); });

document.getElementById("btn-autostart").addEventListener("click", async () => {
  const res = await api("/api/system/autostart", { method: "POST", body: JSON.stringify({ enabled: !state.autostart }) });
  state.autostart = res.enabled;
  updateAutostartBtn();
  toast(state.autostart ? "Autostart ON" : "Autostart OFF");
});

document.getElementById("btn-recover").addEventListener("click", async () => {
  const res = await api("/api/recovery", { method: "POST" });
  toast(`Recovered ${res.recovered_count} batch(es)`);
  refreshAll();
});

document.getElementById("btn-new-folder").addEventListener("click", () => document.getElementById("modal-folder").classList.remove("hidden"));
document.getElementById("btn-new-rule").addEventListener("click", () => document.getElementById("modal-rule").classList.remove("hidden"));
document.querySelectorAll("[data-close]").forEach((btn) =>
  btn.addEventListener("click", () => document.getElementById(btn.dataset.close).classList.add("hidden"))
);

document.getElementById("form-folder").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/folders", {
    method: "POST",
    body: JSON.stringify({
      name: document.getElementById("fld-name").value,
      path: document.getElementById("fld-path").value,
      recursive: document.getElementById("fld-recursive").checked,
    }),
  });
  document.getElementById("modal-folder").classList.add("hidden");
  e.target.reset();
  toast("Folder saved");
  refreshAll();
});

document.getElementById("form-rule").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/rules", {
    method: "POST",
    body: JSON.stringify({
      name: document.getElementById("rul-name").value,
      description: document.getElementById("rul-desc").value,
      folder_id: document.getElementById("rul-folder").value,
      match_mode: document.getElementById("rul-mode").value,
      conditions: [{ type: document.getElementById("rul-cond-type").value, value: document.getElementById("rul-cond-val").value }],
      actions: [{
        type: document.getElementById("rul-act-type").value,
        target: document.getElementById("rul-act-target").value,
        collision: document.getElementById("rul-act-collision").value,
      }],
    }),
  });
  document.getElementById("modal-rule").classList.add("hidden");
  e.target.reset();
  toast("Rule saved");
  refreshAll();
});

document.getElementById("btn-export").addEventListener("click", async () => {
  const data = await api("/api/export");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.download = "siftflow-rules.json";
  a.click();
});

document.getElementById("input-import").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  await api("/api/import", { method: "POST", body: await file.text() });
  toast("Imported");
  refreshAll();
});

applyLang(state.lang);
refreshAll();

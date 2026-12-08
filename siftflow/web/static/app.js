const state = { folders: [], rules: [], presets: [], history: [], lang: localStorage.getItem("sf_lang") || "es", autostart: false };

const I18N = {
  es: {
    wait_label: "Espera (s)",
    nav_rules: "Reglas y carpetas", nav_sim: "Simulador", nav_presets: "Plantillas", nav_history: "Historial",
    local_badge: "100% Local · Token Protegido", export_btn: "Exportar JSON", import_btn: "Importar",
    page_title: "Reglas y Carpetas Vigiladas (Beta)", page_sub: "Elegí qué carpetas vigilar y cómo organizar sus archivos.",
    btn_dry: "Simular", btn_run: "Ejecutar reglas",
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
    wait_label: "Wait (s)",
    nav_rules: "Rules & Folders", nav_sim: "Dry-Run Simulator", nav_presets: "Ready Presets", nav_history: "History & Rollback",
    local_badge: "100% Local · Token Protected", export_btn: "Export JSON", import_btn: "Import",
    page_title: "Rules & Watched Folders (Beta)", page_sub: "Automate downloads, invoices, screenshots, and files with zero subscriptions.",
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

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}


function askDestructiveModal(summaryText, detailsLines) {
  return new Promise((resolve) => {
    const modal = document.getElementById("modal-confirm-destructive");
    document.getElementById("confirm-summary").textContent = summaryText;
    const box = document.getElementById("confirm-details");
    clearNode(box);
    detailsLines.forEach((line) => box.appendChild(el("div", "", line)));
    modal.classList.remove("hidden");

    const cleanup = (ans) => {
      modal.classList.add("hidden");
      document.getElementById("btn-confirm-proceed").removeEventListener("click", onOk);
      document.getElementById("btn-confirm-cancel").removeEventListener("click", onCancel);
      resolve(ans);
    };
    const onOk = () => cleanup(true);
    const onCancel = () => cleanup(false);
    document.getElementById("btn-confirm-proceed").addEventListener("click", onOk);
    document.getElementById("btn-confirm-cancel").addEventListener("click", onCancel);
  });
}

function clearNode(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

function getToken() {
  const meta = document.querySelector('meta[name="siftflow-token"]');
  return meta ? meta.getAttribute("content") : "";
}

function applyLang(lang) {
  state.lang = lang;
  document.documentElement.lang = lang;
  localStorage.setItem("sf_lang", lang);
  const dict = I18N[lang] || I18N.es;
  document.querySelectorAll("[data-i18n]").forEach((node) => {
    const k = node.getAttribute("data-i18n");
    if (dict[k]) node.textContent = dict[k];
  });
  document.getElementById("lang-es").classList.toggle("active-lang", lang === "es");
  document.getElementById("lang-en").classList.toggle("active-lang", lang === "en");
  updateAutostartBtn();
  updateTitle();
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
    const detail = Array.isArray(err.detail)
      ? err.detail.map((issue) => issue.msg).join(" · ")
      : err.detail;
    throw new Error(detail || res.statusText || "API Error");
  }
  return res.json();
}

let toastTimer;
function toast(msg) {
  const node = document.getElementById("toast");
  node.textContent = msg;
  node.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.add("hidden"), 3200);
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
  clearNode(wrap);
  if (!state.folders.length) {
    wrap.appendChild(el("div", "muted", state.lang === "en" ? "No watched folders yet." : "Agregá una carpeta para empezar."));
    return;
  }
  state.folders.forEach((f) => {
    const card = el("div", "item-card");
    const left = el("div");
    const title = el("div", "item-title", f.name + " ");
    title.appendChild(el("span", "badge", f.recursive ? "Recursive" : "Level 1"));
    left.appendChild(title);
    left.appendChild(el("div", "item-meta mono", f.path));

    const actions = el("div", "item-actions");
    const delBtn = el("button", "btn-danger btn-sm", state.lang === "en" ? "Delete" : "Eliminar");
    delBtn.addEventListener("click", () => removeFolder(f.id));
    actions.appendChild(delBtn);

    card.appendChild(left);
    card.appendChild(actions);
    wrap.appendChild(card);
  });
}

function renderRules() {
  const wrap = document.getElementById("rules-list");
  clearNode(wrap);
  if (!state.rules.length) {
    wrap.appendChild(el("div", "muted", state.lang === "en" ? "No rules configured." : "Creá una regla o elegí una plantilla para tu carpeta."));
    return;
  }
  const folderMap = Object.fromEntries(state.folders.map((f) => [f.id, f.name]));
  state.rules.forEach((r) => {
    const condTxt = r.conditions.map((c) => `${c.type}: ${c.value}`).join(" · ");
    const actTxt = r.actions.map((a) => `${a.type} -> ${a.target || "trash"}`).join(" · ");
    const card = el("div", "item-card");
    const left = el("div");
    const title = el("div", "item-title", r.name + " ");
    title.appendChild(el("span", "badge badge-amber", folderMap[r.folder_id] || r.folder_id));
    left.appendChild(title);
    left.appendChild(el("div", "item-meta mono", `IF (${r.match_mode.toUpperCase()}): ${condTxt}`));
    left.appendChild(el("div", "item-meta mono", `THEN: ${actTxt}`));

    const actions = el("div", "item-actions");
    const delBtn = el("button", "btn-danger btn-sm", state.lang === "en" ? "Delete" : "Eliminar");
    delBtn.addEventListener("click", () => removeRule(r.id));
    actions.appendChild(delBtn);

    card.appendChild(left);
    card.appendChild(actions);
    wrap.appendChild(card);
  });
}

function renderFolderSelects() {
  ["rul-folder", "preset-folder-select"].forEach((id) => {
    const sel = document.getElementById(id);
    const previous = sel.value;
    clearNode(sel);
    if (!state.folders.length) {
      const opt = el("option", "", "--");
      opt.value = "";
      sel.appendChild(opt);
      return;
    }
    state.folders.forEach((f) => {
      const opt = el("option", "", `${f.name} (${f.path})`);
      opt.value = f.id;
      opt.selected = f.id === previous;
      sel.appendChild(opt);
    });
  });
}

function renderPresets() {
  const wrap = document.getElementById("presets-grid");
  clearNode(wrap);
  state.presets.forEach((p) => {
    const card = el("div", "preset-card");
    const top = el("div");
    top.appendChild(el("div", "item-title", p.name));
    top.appendChild(el("div", "item-meta", p.description));
    const btn = el("button", "btn-secondary btn-sm", state.lang === "en" ? "Install Preset" : "Instalar en carpeta");
    btn.addEventListener("click", () => installPreset(p.id));
    card.appendChild(top);
    card.appendChild(btn);
    wrap.appendChild(card);
  });
}

function renderHistory() {
  const wrap = document.getElementById("history-list");
  clearNode(wrap);
  if (!state.history.length) {
    wrap.appendChild(el("div", "muted", state.lang === "en" ? "No executions recorded yet." : "Aún no hay ejecuciones registradas."));
    return;
  }
  state.history.forEach((b) => {
    const card = el("div", "item-card");
    const left = el("div");
    const title = el("div", "item-title mono", b.batch_id + " ");
    const badgeClass = b.dry_run ? "badge" : b.reverted ? "badge badge-amber" : "badge badge-green";
    title.appendChild(el("span", badgeClass, b.state.toUpperCase()));
    left.appendChild(title);
    left.appendChild(el("div", "item-meta", `${new Date(b.timestamp).toLocaleString()} · Scanned: ${b.total_scanned} · Matched: ${b.total_matched} · Executed: ${b.total_executed} · Errors: ${b.total_errors}`));
    (b.operations || []).filter((op) => op.status === "conflict" || op.status === "error" || op.status === "rejected" || op.backup_path).slice(0, 5).forEach((op) => {
      const info = op.backup_path ? `[${op.status}] ${op.source_path} (Backup OK)` : `[${op.status}] ${op.source_path}: ${op.message}`;
      left.appendChild(el("div", "item-meta mono", info));
    });

    const actions = el("div", "item-actions");
    const canUndo = !b.dry_run && !b.reverted && b.state !== "reverted" && b.operations.length > 0;
    if (canUndo) {
      const btn = el("button", "btn-secondary btn-sm", "Undo / Rollback");
      btn.addEventListener("click", () => undoBatch(b.batch_id));
      actions.appendChild(btn);
    }
    card.appendChild(left);
    card.appendChild(actions);
    wrap.appendChild(card);
  });
}

async function runEngine(dryRun) {
  const stability = document.getElementById("stability-seconds");
  if (!stability.reportValidity()) return;
  const buttons = document.querySelectorAll("#btn-dry-run, #btn-run-now");
  buttons.forEach((button) => { button.disabled = true; });
  try {
    await executeRules(dryRun, stability.valueAsNumber);
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

async function executeRules(dryRun, stabilitySeconds) {
  if (!dryRun) {
    const hasDestructive = state.rules.some((r) => r.enabled && r.actions.some((a) => a.type === "trash" || a.collision === "overwrite"));
    if (hasDestructive) {
      const affected = state.rules
        .filter((r) => r.enabled && r.actions.some((a) => a.type === "trash" || a.collision === "overwrite"))
        .map((r) => `${r.name}: ${r.actions.map((a) => `${a.type} (${a.collision}) -> ${a.target || "trash"}`).join(", ")}`);
      const ok = await askDestructiveModal(
        state.lang === "en"
          ? "These active rules perform trash or overwrite actions (backups will be created before overwrite):"
          : "Estas reglas activas realizan acciones de papelera o sobrescritura (se creará backup previo antes de sobrescribir):",
        affected
      );
      if (!ok) return;
    }
  }
  try {
    const batch = await api("/api/execute", { method: "POST", body: JSON.stringify({ dry_run: dryRun, stability_seconds: stabilitySeconds, allow_destructive: !dryRun && state.rules.some((r) => r.enabled && r.actions.some((a) => a.type === "trash" || a.collision === "overwrite")) }) });
    if (dryRun) {
      switchTab("simulator");
      document.getElementById("sim-summary").textContent = `Scanned: ${batch.total_scanned} · Matched: ${batch.total_matched} · Operations: ${batch.operations.length}`;
      const tbody = document.getElementById("sim-tbody");
      clearNode(tbody);
      if (!batch.operations.length) {
        const tr = el("tr");
        const td = el("td", "muted", "No files matched active rules.");
        td.colSpan = 5;
        tr.appendChild(td);
        tbody.appendChild(tr);
      } else {
        batch.operations.forEach((op) => {
          const tr = el("tr");
          tr.appendChild(el("td", "", op.rule_name));
          tr.appendChild(el("td", "", op.action_type));
          tr.appendChild(el("td", "", op.source_path));
          tr.appendChild(el("td", "", op.destination_path));
          const stTd = el("td");
          stTd.appendChild(el("span", "badge", op.status));
          tr.appendChild(stTd);
          tbody.appendChild(tr);
        });
      }
      toast("Dry-Run completed");
    } else {
      toast(`Executed: ${batch.total_executed} operations`);
    }
    await refreshAll();
  } catch (e) {
    toast(e.message);
  }
}

async function removeFolder(id) { await api(`/api/folders/${encodeURIComponent(id)}`, { method: "DELETE" }); toast("Deleted"); refreshAll(); }
async function removeRule(id) { await api(`/api/rules/${encodeURIComponent(id)}`, { method: "DELETE" }); toast("Deleted"); refreshAll(); }
async function installPreset(presetId) {
  const folderId = document.getElementById("preset-folder-select").value;
  if (!folderId) return toast("Select a folder first");
  await api("/api/presets/install", { method: "POST", body: JSON.stringify({ preset_id: presetId, folder_id: folderId }) });
  toast("Preset installed");
  await refreshAll();
  switchTab("rules");
}
async function undoBatch(batchId) {
  try {
    const res = await api(`/api/undo/${encodeURIComponent(batchId)}`, { method: "POST" });
    if (res.state === "reverted") {
      toast(`Reverted ${batchId}`);
    } else {
      toast(`Warning: ${batchId} ended in state '${res.state}'. Check History.`);
    }
  } catch (e) {
    toast(e.message);
  }
  refreshAll();
}

function updateTitle() {
  const tab = document.querySelector(".nav-btn.active");
  document.getElementById("page-title").textContent = tab.textContent;
  document.querySelector(".subtitle").hidden = tab.dataset.tab !== "rules";
}

function switchTab(name) {
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  updateTitle();
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${name}`));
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
  const hasWarn = (res.batches || []).some((b) => b.state !== "reverted");
  toast(hasWarn ? `Recovery completed with conflicts/partial items (${res.recovered_count})` : `Recovered ${res.recovered_count} batch(es)`);
  refreshAll();
});

document.getElementById("btn-new-folder").addEventListener("click", () => document.getElementById("modal-folder").classList.remove("hidden"));
document.getElementById("btn-new-rule").addEventListener("click", () => document.getElementById("modal-rule").classList.remove("hidden"));
document.querySelectorAll("[data-close]").forEach((btn) =>
  btn.addEventListener("click", () => document.getElementById(btn.dataset.close).classList.add("hidden"))
);

document.getElementById("form-folder").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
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
  } catch (err) {
    toast(err.message);
  }
});

document.getElementById("form-rule").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.currentTarget;
  const submit = form.querySelector('[type="submit"]');
  submit.disabled = true;
  try {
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
    toast(state.lang === "en" ? "Rule saved" : "Regla guardada");
    await refreshAll();
  } catch (err) {
    toast(err.message);
  } finally {
    submit.disabled = false;
  }
});

document.getElementById("btn-export").addEventListener("click", async () => {
  const data = await api("/api/export");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.download = "siftflow-rules.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});

document.getElementById("input-import").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";
  try {
    const parsed = JSON.parse(await file.text());
    const hasDestructive = (parsed.rules || []).some((r) => (r.actions || []).some((a) => a.type === "trash" || a.collision === "overwrite"));
    if (hasDestructive) {
      parsed.confirm_destructive = window.confirm(state.lang === "en" ? "Imported JSON contains destructive rules (trash/overwrite). Confirm import?" : "El JSON importado contiene reglas destructivas (papelera/sobrescritura). ¿Confirmar importación?");
      if (!parsed.confirm_destructive) return;
    }
    await api("/api/import", { method: "POST", body: JSON.stringify(parsed) });
    toast("Imported");
    refreshAll();
  } catch (err) {
    toast(err.message);
  }
});

applyLang(state.lang);
refreshAll();

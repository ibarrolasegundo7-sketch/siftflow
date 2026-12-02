const state = { folders: [], rules: [], presets: [], history: [] };

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Error de API");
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

  document.getElementById("kpi-folders").textContent = stats.active_folders;
  document.getElementById("kpi-rules").textContent = stats.active_rules;
  document.getElementById("kpi-files").textContent = stats.files_processed;
  document.getElementById("kpi-bytes").textContent = fmtBytes(stats.bytes_processed);

  renderFolders();
  renderRules();
  renderFolderSelects();
  renderPresets();
  renderHistory();
}

function renderFolders() {
  const wrap = document.getElementById("folders-list");
  if (!state.folders.length) {
    wrap.innerHTML = `<div class="muted">No hay carpetas vigiladas. Añade una para comenzar.</div>`;
    return;
  }
  wrap.innerHTML = state.folders.map((f) => `
    <div class="item-card">
      <div>
        <div class="item-title">
          ${escapeHtml(f.name)}
          <span class="badge">${f.recursive ? "Recursiva" : "Nivel 1"}</span>
        </div>
        <div class="item-meta mono">${escapeHtml(f.path)}</div>
      </div>
      <div class="item-actions">
        <button class="btn-danger btn-sm" onclick="removeFolder('${f.id}')">Eliminar</button>
      </div>
    </div>
  `).join("");
}

function renderRules() {
  const wrap = document.getElementById("rules-list");
  if (!state.rules.length) {
    wrap.innerHTML = `<div class="muted">No hay reglas configuradas. Crea una regla o instala una plantilla.</div>`;
    return;
  }
  const folderMap = Object.fromEntries(state.folders.map((f) => [f.id, f.name]));
  wrap.innerHTML = state.rules.map((r) => {
    const condTxt = r.conditions.map((c) => `${c.type}: ${c.value}`).join(" · ");
    const actTxt = r.actions.map((a) => `${a.type} → ${a.target || "papelera"}`).join(" · ");
    return `
      <div class="item-card">
        <div>
          <div class="item-title">
            ${escapeHtml(r.name)}
            <span class="badge badge-amber">${escapeHtml(folderMap[r.folder_id] || r.folder_id)}</span>
          </div>
          <div class="item-meta mono">SI (${r.match_mode.toUpperCase()}): ${escapeHtml(condTxt)}</div>
          <div class="item-meta mono">ENTONCES: ${escapeHtml(actTxt)}</div>
        </div>
        <div class="item-actions">
          <button class="btn-danger btn-sm" onclick="removeRule('${r.id}')">Eliminar</button>
        </div>
      </div>
    `;
  }).join("");
}

function renderFolderSelects() {
  const opts = state.folders.map((f) => `<option value="${f.id}">${escapeHtml(f.name)} (${escapeHtml(f.path)})</option>`).join("");
  document.getElementById("rul-folder").innerHTML = opts || `<option value="">Crea una carpeta primero</option>`;
  document.getElementById("preset-folder-select").innerHTML = opts || `<option value="">Crea una carpeta primero</option>`;
}

function renderPresets() {
  const wrap = document.getElementById("presets-grid");
  wrap.innerHTML = state.presets.map((p) => `
    <div class="preset-card">
      <div>
        <div class="item-title">${escapeHtml(p.name)}</div>
        <div class="item-meta">${escapeHtml(p.description)}</div>
      </div>
      <button class="btn-secondary btn-sm" onclick="installPreset('${p.id}')">Instalar en carpeta</button>
    </div>
  `).join("");
}

function renderHistory() {
  const wrap = document.getElementById("history-list");
  if (!state.history.length) {
    wrap.innerHTML = `<div class="muted">Aún no hay ejecuciones registradas.</div>`;
    return;
  }
  wrap.innerHTML = state.history.map((b) => {
    const badge = b.dry_run
      ? `<span class="badge">DRY-RUN</span>`
      : b.reverted
        ? `<span class="badge badge-amber">REVERTIDO</span>`
        : `<span class="badge badge-green">EJECUTADO</span>`;
    const canUndo = !b.dry_run && !b.reverted && b.total_executed > 0;
    return `
      <div class="item-card">
        <div>
          <div class="item-title mono">${b.batch_id} ${badge}</div>
          <div class="item-meta">Fecha: ${new Date(b.timestamp).toLocaleString()} · Escaneados: ${b.total_scanned} · Coincidencias: ${b.total_matched} · Ejecutados: ${b.total_executed}</div>
        </div>
        <div class="item-actions">
          ${canUndo ? `<button class="btn-secondary btn-sm" onclick="undoBatch('${b.batch_id}')">Deshacer (Undo)</button>` : ""}
        </div>
      </div>
    `;
  }).join("");
}

async function runEngine(dryRun) {
  try {
    const batch = await api("/api/execute", {
      method: "POST",
      body: JSON.stringify({ dry_run: dryRun }),
    });
    if (dryRun) {
      switchTab("simulator");
      document.getElementById("sim-summary").textContent =
        `Escaneados: ${batch.total_scanned} · Coincidencias: ${batch.total_matched} · Operaciones simuladas: ${batch.operations.length}`;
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
        : `<tr><td colspan="5" class="muted">Ningún archivo coincidió con las reglas activas.</td></tr>`;
      toast("Simulación Dry-Run completada");
    } else {
      toast(`Ejecución completada: ${batch.total_executed} operaciones`);
    }
    await refreshAll();
  } catch (e) {
    toast(e.message);
  }
}

window.removeFolder = async (id) => {
  await api(`/api/folders/${id}`, { method: "DELETE" });
  toast("Carpeta eliminada");
  refreshAll();
};

window.removeRule = async (id) => {
  await api(`/api/rules/${id}`, { method: "DELETE" });
  toast("Regla eliminada");
  refreshAll();
};

window.installPreset = async (presetId) => {
  const folderId = document.getElementById("preset-folder-select").value;
  if (!folderId) return toast("Primero añade una carpeta vigilada");
  await api("/api/presets/install", {
    method: "POST",
    body: JSON.stringify({ preset_id: presetId, folder_id: folderId }),
  });
  toast("Plantilla instalada correctamente");
  await refreshAll();
  switchTab("rules");
};

window.undoBatch = async (batchId) => {
  await api(`/api/undo/${batchId}`, { method: "POST" });
  toast(`Lote ${batchId} revertido`);
  refreshAll();
};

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
  toast("Carpeta añadida");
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
      conditions: [{
        type: document.getElementById("rul-cond-type").value,
        value: document.getElementById("rul-cond-val").value,
      }],
      actions: [{
        type: document.getElementById("rul-act-type").value,
        target: document.getElementById("rul-act-target").value,
      }],
    }),
  });
  document.getElementById("modal-rule").classList.add("hidden");
  e.target.reset();
  toast("Regla creada");
  refreshAll();
});

document.getElementById("btn-export").addEventListener("click", async () => {
  const data = await api("/api/export");
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "siftflow-rules.json";
  a.click();
});

document.getElementById("input-import").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const payload = JSON.parse(await file.text());
  await api("/api/import", { method: "POST", body: JSON.stringify(payload) });
  toast("Configuración importada");
  refreshAll();
});

refreshAll();

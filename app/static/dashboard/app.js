// Medefence CRM & MES - Yönetici Paneli (vanilla JS, build adımı gerektirmez)
const API_BASE = "/api/v1";

const state = {
  token: localStorage.getItem("medefence_token") || null,
  username: localStorage.getItem("medefence_username") || null,
  role: localStorage.getItem("medefence_role") || null,
  ocrFile: null,
};

document.getElementById("api-base-label").textContent = window.location.origin + API_BASE;

// ---------------------------------------------------------------------
// Kimlik doğrulama
// ---------------------------------------------------------------------
function authHeaders(extra = {}) {
  return { Authorization: `Bearer ${state.token}`, ...extra };
}

async function apiFetch(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { ...(options.headers || {}), ...authHeaders() },
  });
  if (response.status === 401) {
    logout();
    throw new Error("Oturum süresi doldu, lütfen tekrar giriş yapın.");
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      detail = body.detail || JSON.stringify(body);
    } catch (_) {
      /* yanıt JSON değilse varsayılan mesaj kullanılır */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return response;
}

function decodeJwtRole(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1]));
    return payload.role || null;
  } catch (_) {
    return null;
  }
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const username = document.getElementById("login-username").value.trim();
  const password = document.getElementById("login-password").value;
  const errorEl = document.getElementById("login-error");
  errorEl.classList.add("hidden");

  try {
    const body = new URLSearchParams();
    body.set("username", username);
    body.set("password", password);
    const response = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || "Giriş başarısız.");
    }
    const data = await response.json();
    state.token = data.access_token;
    state.username = username;
    state.role = decodeJwtRole(state.token);
    localStorage.setItem("medefence_token", state.token);
    localStorage.setItem("medefence_username", state.username);
    localStorage.setItem("medefence_role", state.role || "");
    enterApp();
  } catch (err) {
    errorEl.textContent = err.message;
    errorEl.classList.remove("hidden");
  }
});

function logout() {
  state.token = null;
  localStorage.removeItem("medefence_token");
  localStorage.removeItem("medefence_username");
  localStorage.removeItem("medefence_role");
  document.getElementById("app-shell").classList.add("hidden");
  document.getElementById("login-screen").classList.remove("hidden");
}
document.getElementById("logout-btn").addEventListener("click", logout);

function isManagement() {
  return state.role === "admin" || state.role === "merkez";
}

function enterApp() {
  document.getElementById("login-screen").classList.add("hidden");
  document.getElementById("app-shell").classList.remove("hidden");
  document.getElementById("current-username").textContent = state.username || "-";
  document.getElementById("current-role").textContent = (state.role || "-").toUpperCase();
  refreshCurrentSection();
}

// ---------------------------------------------------------------------
// Sol menü / bölüm geçişleri
// ---------------------------------------------------------------------
const SECTION_TITLES = {
  overview: "Genel Bakış",
  lots: "Lot Üretim",
  ocr: "Evrak Yükle (OCR)",
  excel: "Excel İşlemleri",
  machines: "Makine Analitiği",
  quality: "Kalite Kontrol",
};
let activeSection = "overview";

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active-nav"));
    btn.classList.add("active-nav");
    activeSection = btn.dataset.section;
    document.getElementById("page-title").textContent = SECTION_TITLES[activeSection];
    document.querySelectorAll(".content-section").forEach((sec) => sec.classList.add("hidden"));
    document.getElementById(`section-${activeSection}`).classList.remove("hidden");
    refreshCurrentSection();
  });
});

function refreshCurrentSection() {
  loadKpiSummary();
  if (activeSection === "lots") loadLots();
  if (activeSection === "machines") loadMachineStats();
  if (activeSection === "quality") loadQualityQueue();
}

document.getElementById("apply-filters-btn").addEventListener("click", refreshCurrentSection);

function currentFilters() {
  const dateFrom = document.getElementById("filter-date-from").value;
  const dateTo = document.getElementById("filter-date-to").value;
  const machineNo = document.getElementById("filter-machine").value.trim();
  const params = new URLSearchParams();
  if (dateFrom) params.set("date_from", dateFrom);
  if (dateTo) params.set("date_to", dateTo);
  if (machineNo) params.set("machine_no", machineNo);
  return params;
}

// ---------------------------------------------------------------------
// Genel Bakış / KPI Kartları
// ---------------------------------------------------------------------
async function loadKpiSummary() {
  if (!isManagement()) {
    ["kpi-total-quantity", "kpi-defect-rate", "kpi-environment", "kpi-active-machines"].forEach(
      (id) => (document.getElementById(id).textContent = "—")
    );
    document.getElementById("kpi-total-lots").textContent = "Yönetici yetkisi gerekir";
    return;
  }
  try {
    const res = await apiFetch(`/dashboard/summary?${currentFilters().toString()}`);
    const data = await res.json();
    renderKpiCards(data);
    if (activeSection === "overview") renderOverview(data);
  } catch (err) {
    console.error(err);
  }
}

function renderKpiCards(data) {
  document.getElementById("kpi-total-quantity").textContent = data.production.total_quantity.toLocaleString("tr-TR");
  document.getElementById("kpi-total-lots").textContent = `${data.production.total_lot_count} lot · ort. ${data.production.average_quantity_per_machine}/makine`;

  document.getElementById("kpi-defect-rate").textContent = `${data.defects.total_defect_rate_percent}%`;
  document.getElementById("kpi-defect-qty").textContent = `${data.defects.total_defect_quantity.toLocaleString("tr-TR")} adet fire`;

  const temp = data.environment.average_temperature_c;
  const hum = data.environment.average_humidity_percent;
  document.getElementById("kpi-environment").textContent = `${hum ?? "–"}% / ${temp ?? "–"}°C`;
  document.getElementById("kpi-env-samples").textContent = `${data.environment.humidity_sample_count} nem, ${data.environment.temperature_sample_count} sıcaklık örneği`;

  document.getElementById("kpi-active-machines").textContent = data.production.active_machine_count;
}

function renderOverview(data) {
  const machinesBody = document.getElementById("top-defective-machines");
  machinesBody.innerHTML = data.defects.top_defective_machines
    .map(
      (m) => `<tr class="border-t border-slate-100">
        <td class="py-1.5 font-semibold">${m.machine_no}</td>
        <td>${m.total_quantity.toLocaleString("tr-TR")}</td>
        <td>${m.total_defect_quantity.toLocaleString("tr-TR")}</td>
        <td class="text-rose-600 font-semibold">${m.defect_rate_percent}%</td>
      </tr>`
    )
    .join("") || `<tr><td class="py-2 text-slate-400" colspan="4">Veri yok</td></tr>`;

  const reasonsList = document.getElementById("downtime-reasons");
  reasonsList.innerHTML = data.common_downtime_reasons
    .map(
      (r) => `<li class="flex items-center justify-between border-b border-slate-100 pb-2">
        <span class="truncate pr-3">${escapeHtml(r.note)}</span>
        <span class="status-pill status-kalite_kontrolde shrink-0">${r.occurrence_count}×</span>
      </li>`
    )
    .join("") || `<li class="text-slate-400">Kayıtlı duruş notu yok</li>`;

  const notesBody = document.getElementById("recent-notes");
  notesBody.innerHTML = data.recent_operator_notes
    .map(
      (n) => `<tr class="border-t border-slate-100">
        <td class="py-1.5 font-semibold">${n.lot_number}</td>
        <td>${n.machine_no}</td>
        <td>${n.operator_username || "-"}</td>
        <td>${n.production_date}</td>
        <td class="text-slate-600">${escapeHtml(n.note)}</td>
      </tr>`
    )
    .join("") || `<tr><td class="py-2 text-slate-400" colspan="5">Not bulunmuyor</td></tr>`;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

async function downloadConsolidatedReport(format) {
  try {
    const params = currentFilters();
    params.set("format", format);
    const res = await apiFetch(`/dashboard/export-consolidated-report?${params.toString()}`);
    const blob = await res.blob();
    triggerBlobDownload(blob, `konsolide_rapor.${format}`);
  } catch (err) {
    alert(`Rapor indirilemedi: ${err.message}`);
  }
}

function triggerBlobDownload(blob, fileName) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------------
// Lot Üretim
// ---------------------------------------------------------------------
document.getElementById("lot-generate-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const resultEl = document.getElementById("lot-generate-result");
  resultEl.textContent = "Gönderiliyor...";
  resultEl.className = "text-sm mt-3 text-slate-500";
  try {
    const payload = {
      caliber: document.getElementById("lot-caliber").value,
      machine_no: document.getElementById("lot-machine").value.trim(),
      shift: document.getElementById("lot-shift").value,
      quantity: Number(document.getElementById("lot-quantity").value || 0),
    };
    const res = await apiFetch("/lots/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const lot = await res.json();
    resultEl.textContent = `✔ Lot üretildi: ${lot.lot_number}`;
    resultEl.className = "text-sm mt-3 text-emerald-600 font-semibold";
    loadLots();
  } catch (err) {
    resultEl.textContent = `✖ ${err.message}`;
    resultEl.className = "text-sm mt-3 text-rose-600 font-semibold";
  }
});

async function loadLots() {
  const tbody = document.getElementById("lots-table-body");
  tbody.innerHTML = `<tr><td class="py-3 text-slate-400" colspan="9">Yükleniyor...</td></tr>`;
  try {
    const res = await apiFetch(`/lots/?${currentFilters().toString()}&limit=100`);
    const lots = await res.json();
    tbody.innerHTML =
      lots
        .map(
          (lot) => `<tr class="border-t border-slate-100">
            <td class="py-1.5 font-semibold">${lot.lot_number}</td>
            <td>${lot.caliber}</td>
            <td>${lot.machine_no}</td>
            <td>${lot.shift}</td>
            <td>${lot.quantity.toLocaleString("tr-TR")}</td>
            <td>${lot.defect_quantity.toLocaleString("tr-TR")}</td>
            <td><span class="status-pill status-${lot.status}">${lot.status}</span></td>
            <td class="text-xs text-slate-400">${lot.source}</td>
            <td>${renderStatusActions(lot)}</td>
          </tr>`
        )
        .join("") || `<tr><td class="py-3 text-slate-400" colspan="9">Kayıt bulunamadı</td></tr>`;
  } catch (err) {
    tbody.innerHTML = `<tr><td class="py-3 text-rose-600" colspan="9">${err.message}</td></tr>`;
  }
}

function renderStatusActions(lot) {
  return `<select class="form-input text-xs py-1" onchange="updateLotStatus('${lot.lot_number}', this.value); this.value='';">
    <option value="">Durum güncelle…</option>
    <option value="uretimde">→ Üretimde</option>
    <option value="kalite_kontrolde">→ Kalite Kontrolde</option>
    <option value="onaylandi">→ Onaylandı</option>
    <option value="reddedildi">→ Reddedildi</option>
    <option value="sevk_edildi">→ Sevk Edildi</option>
  </select>`;
}

async function updateLotStatus(lotNumber, newStatus) {
  if (!newStatus) return;
  let note = null;
  let defectQuantity = null;
  if (newStatus === "onaylandi" || newStatus === "reddedildi") {
    note = window.prompt(`"${newStatus}" için opsiyonel not:`, "") || null;
    const defectInput = window.prompt("Fire/ıskarta adedi (opsiyonel, boş bırakılabilir):", "");
    if (defectInput !== null && defectInput.trim() !== "") defectQuantity = Number(defectInput);
  }
  try {
    await apiFetch(`/lots/${lotNumber}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: newStatus, note, defect_quantity: defectQuantity }),
    });
    loadLots();
    if (activeSection === "quality") loadQualityQueue();
  } catch (err) {
    alert(`Durum güncellenemedi: ${err.message}`);
  }
}

// ---------------------------------------------------------------------
// Evrak Yükle (OCR)
// ---------------------------------------------------------------------
const dropzone = document.getElementById("ocr-dropzone");
const ocrFileInput = document.getElementById("ocr-file-input");
const ocrUploadBtn = document.getElementById("ocr-upload-btn");

dropzone.addEventListener("click", () => ocrFileInput.click());
["dragenter", "dragover"].forEach((evt) =>
  dropzone.addEventListener(evt, (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  })
);
["dragleave", "drop"].forEach((evt) =>
  dropzone.addEventListener(evt, (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
  })
);
dropzone.addEventListener("drop", (e) => {
  const file = e.dataTransfer.files[0];
  if (file) setOcrFile(file);
});
ocrFileInput.addEventListener("change", (e) => {
  if (e.target.files[0]) setOcrFile(e.target.files[0]);
});

function setOcrFile(file) {
  state.ocrFile = file;
  dropzone.querySelector("p.font-semibold").textContent = `Seçildi: ${file.name}`;
  ocrUploadBtn.disabled = false;
}

ocrUploadBtn.addEventListener("click", async () => {
  const statusEl = document.getElementById("ocr-status");
  const resultPanel = document.getElementById("ocr-result-panel");
  if (!state.ocrFile) return;

  statusEl.textContent = "AI ile okunuyor, lütfen bekleyin...";
  statusEl.className = "text-sm mt-3 text-slate-500";
  resultPanel.classList.add("hidden");

  const formData = new FormData();
  formData.append("file", state.ocrFile);
  const machineOverride = document.getElementById("ocr-machine-override").value.trim();
  const shiftOverride = document.getElementById("ocr-shift-override").value;
  const caliberOverride = document.getElementById("ocr-caliber-override").value;
  const quantityOverride = document.getElementById("ocr-quantity-override").value;
  if (machineOverride) formData.append("machine_no_override", machineOverride);
  if (shiftOverride) formData.append("shift_override", shiftOverride);
  if (caliberOverride) formData.append("caliber_override", caliberOverride);
  if (quantityOverride) formData.append("quantity_override", quantityOverride);

  try {
    const res = await apiFetch("/ocr/process-document", { method: "POST", body: formData });
    const data = await res.json();
    statusEl.textContent = `✔ Lot oluşturuldu: ${data.lot.lot_number}`;
    statusEl.className = "text-sm mt-3 text-emerald-600 font-semibold";
    renderOcrResult(data);
    resultPanel.classList.remove("hidden");
    loadLots();
  } catch (err) {
    statusEl.textContent = `✖ ${err.message}`;
    statusEl.className = "text-sm mt-3 text-rose-600 font-semibold";
  }
});

function renderOcrResult(data) {
  const c = document.getElementById("ocr-result-content");
  const ex = data.extraction;
  const warnings = ex.confidence_warnings.length
    ? `<div class="text-amber-600 text-xs mt-2">⚠ ${ex.confidence_warnings.map(escapeHtml).join(" · ")}</div>`
    : "";
  c.innerHTML = `
    <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
      <div><span class="form-label">Lot No</span>${data.lot.lot_number}</div>
      <div><span class="form-label">Makine</span>${data.lot.machine_no}</div>
      <div><span class="form-label">Vardiya</span>${data.lot.shift}</div>
      <div><span class="form-label">Kalibre</span>${data.lot.caliber}</div>
      <div><span class="form-label">Miktar</span>${data.lot.quantity}</div>
      <div><span class="form-label">Fire</span>${data.lot.defect_quantity}</div>
      <div><span class="form-label">Barut Lot</span>${data.lot.gunpowder_lot_no || "-"}</div>
      <div><span class="form-label">Kapsül Lot</span>${data.lot.primer_lot_no || "-"}</div>
      <div><span class="form-label">Sıcaklık</span>${data.lot.ambient_temperature_c ?? "-"}°C</div>
      <div><span class="form-label">Nem</span>${data.lot.ambient_humidity_percent ?? "-"}%</div>
    </div>
    ${data.lot.operator_notes ? `<p class="mt-2"><span class="form-label">Operatör Notu</span>${escapeHtml(data.lot.operator_notes)}</p>` : ""}
    ${warnings}
    <button class="btn-secondary mt-3" onclick="downloadOcrExcel('${data.excel_file_base64}', '${data.excel_file_name}')">⬇ Üretilen Excel'i indir</button>
  `;
}

function downloadOcrExcel(base64, fileName) {
  const byteChars = atob(base64);
  const byteNumbers = new Array(byteChars.length);
  for (let i = 0; i < byteChars.length; i++) byteNumbers[i] = byteChars.charCodeAt(i);
  const blob = new Blob([new Uint8Array(byteNumbers)], {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });
  triggerBlobDownload(blob, fileName);
}

// ---------------------------------------------------------------------
// Excel İşlemleri
// ---------------------------------------------------------------------
document.getElementById("excel-import-btn").addEventListener("click", async () => {
  const input = document.getElementById("excel-import-input");
  const resultEl = document.getElementById("excel-import-result");
  if (!input.files[0]) {
    resultEl.innerHTML = `<p class="text-rose-600">Lütfen bir .xlsx dosyası seçin.</p>`;
    return;
  }
  resultEl.innerHTML = `<p class="text-slate-500">Yükleniyor...</p>`;
  const formData = new FormData();
  formData.append("file", input.files[0]);
  try {
    const res = await apiFetch("/excel/import", { method: "POST", body: formData });
    const data = await res.json();
    resultEl.innerHTML = `
      <p class="font-semibold text-emerald-600">✔ ${data.success_count}/${data.total_rows} satır aktarıldı${data.failed_count ? `, ${data.failed_count} satır hatalı` : ""}.</p>
      ${
        data.errors.length
          ? `<ul class="mt-2 text-xs text-rose-600 list-disc pl-4">${data.errors
              .map((e) => `<li>Satır ${e.row}: ${escapeHtml(e.message)}</li>`)
              .join("")}</ul>`
          : ""
      }
    `;
    loadLots();
  } catch (err) {
    resultEl.innerHTML = `<p class="text-rose-600">✖ ${err.message}</p>`;
  }
});

async function downloadLotsExcel() {
  try {
    const res = await apiFetch(`/excel/export?${currentFilters().toString()}`);
    const blob = await res.blob();
    triggerBlobDownload(blob, "lot_export.xlsx");
  } catch (err) {
    alert(`Dışa aktarılamadı: ${err.message}`);
  }
}

// ---------------------------------------------------------------------
// Makine Analitiği
// ---------------------------------------------------------------------
let machineChart = null;
document.getElementById("machine-granularity").addEventListener("change", loadMachineStats);

async function loadMachineStats() {
  if (!isManagement()) return;
  const granularity = document.getElementById("machine-granularity").value;
  const tbody = document.getElementById("machine-stats-body");
  tbody.innerHTML = `<tr><td class="py-3 text-slate-400" colspan="6">Yükleniyor...</td></tr>`;
  try {
    const params = currentFilters();
    params.set("granularity", granularity);
    const res = await apiFetch(`/dashboard/machine-stats?${params.toString()}`);
    const data = await res.json();
    tbody.innerHTML =
      data.rows
        .map(
          (r) => `<tr class="border-t border-slate-100">
            <td class="py-1.5 font-semibold">${r.machine_no}</td>
            <td>${r.period_label}</td>
            <td>${r.lot_count}</td>
            <td>${r.total_quantity.toLocaleString("tr-TR")}</td>
            <td>${r.total_defect_quantity.toLocaleString("tr-TR")}</td>
            <td class="${r.defect_rate_percent > 5 ? "text-rose-600 font-semibold" : ""}">${r.defect_rate_percent}%</td>
          </tr>`
        )
        .join("") || `<tr><td class="py-3 text-slate-400" colspan="6">Veri yok</td></tr>`;
    renderMachineChart(data.rows);
  } catch (err) {
    tbody.innerHTML = `<tr><td class="py-3 text-rose-600" colspan="6">${err.message}</td></tr>`;
  }
}

function renderMachineChart(rows) {
  const labels = [...new Set(rows.map((r) => r.period_label))].sort();
  const machines = [...new Set(rows.map((r) => r.machine_no))];
  const palette = ["#0f172a", "#06b6d4", "#f97316", "#8b5cf6", "#22c55e", "#ef4444", "#eab308"];
  const datasets = machines.map((m, idx) => ({
    label: `Makine ${m}`,
    data: labels.map((label) => {
      const match = rows.find((r) => r.machine_no === m && r.period_label === label);
      return match ? match.total_quantity : 0;
    }),
    backgroundColor: palette[idx % palette.length],
  }));

  const ctx = document.getElementById("machine-chart").getContext("2d");
  if (machineChart) machineChart.destroy();
  machineChart = new Chart(ctx, {
    type: "bar",
    data: { labels, datasets },
    options: {
      responsive: true,
      plugins: { legend: { position: "bottom" } },
      scales: { y: { beginAtZero: true } },
    },
  });
}

// ---------------------------------------------------------------------
// Kalite Kontrol
// ---------------------------------------------------------------------
async function loadQualityQueue() {
  const tbody = document.getElementById("quality-queue-body");
  tbody.innerHTML = `<tr><td class="py-3 text-slate-400" colspan="7">Yükleniyor...</td></tr>`;
  document.getElementById("quality-permission-note").classList.toggle("hidden", isManagement());
  try {
    const params = currentFilters();
    params.set("status", "kalite_kontrolde");
    const res = await apiFetch(`/lots/?${params.toString()}&limit=100`);
    const lots = await res.json();
    tbody.innerHTML =
      lots
        .map(
          (lot) => `<tr class="border-t border-slate-100">
            <td class="py-1.5 font-semibold">${lot.lot_number}</td>
            <td>${lot.machine_no}</td>
            <td>${lot.caliber}</td>
            <td>${lot.quantity.toLocaleString("tr-TR")}</td>
            <td>${lot.defect_quantity.toLocaleString("tr-TR")}</td>
            <td class="text-slate-500 text-xs max-w-xs truncate">${escapeHtml(lot.operator_notes || "-")}</td>
            <td class="space-x-1 whitespace-nowrap">
              <button class="btn-secondary" onclick="updateLotStatus('${lot.lot_number}', 'onaylandi')">✔ Onayla</button>
              <button class="btn-secondary" onclick="updateLotStatus('${lot.lot_number}', 'reddedildi')">✖ Reddet</button>
            </td>
          </tr>`
        )
        .join("") || `<tr><td class="py-3 text-slate-400" colspan="7">Kalite kontrol bekleyen lot yok</td></tr>`;
  } catch (err) {
    tbody.innerHTML = `<tr><td class="py-3 text-rose-600" colspan="7">${err.message}</td></tr>`;
  }
}

// ---------------------------------------------------------------------
// Başlangıç
// ---------------------------------------------------------------------
if (state.token) {
  enterApp();
}

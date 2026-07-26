// Medefence CRM & MES - Yönetici Paneli (vanilla JS, build adımı gerektirmez)
const API_BASE = "/api/v1";

const state = {
  token: localStorage.getItem("medefence_token") || null,
  username: localStorage.getItem("medefence_username") || null,
  role: localStorage.getItem("medefence_role") || null,
  ocrFile: null,
  ocrExtraction: null,
  ocrFinalizeResult: null,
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
  pallets: "Paletleme",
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
    closeSidebar();
  });
});

// ---------------------------------------------------------------------
// Mobil açılır (off-canvas) sol menü
// ---------------------------------------------------------------------
const sidebarEl = document.getElementById("sidebar");
const sidebarBackdropEl = document.getElementById("sidebar-backdrop");

function openSidebar() {
  sidebarEl.classList.add("sidebar-open");
  sidebarBackdropEl.classList.remove("hidden");
}
function closeSidebar() {
  sidebarEl.classList.remove("sidebar-open");
  sidebarBackdropEl.classList.add("hidden");
}
document.getElementById("sidebar-open-btn").addEventListener("click", openSidebar);
document.getElementById("sidebar-close-btn").addEventListener("click", closeSidebar);
sidebarBackdropEl.addEventListener("click", closeSidebar);

function refreshCurrentSection() {
  loadKpiSummary();
  if (activeSection === "lots") loadLots();
  if (activeSection === "machines") loadMachineStats();
  if (activeSection === "quality") loadQualityQueue();
  if (activeSection === "pallets") {
    document.getElementById("pallet-kk-panel").classList.toggle("hidden", !isManagement());
    loadPalletWorkOrders();
  }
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
  resultEl.className = "text-sm text-slate-500";
  document.getElementById("lot-generate-print-btn").classList.add("hidden");
  try {
    const payload = {
      caliber: document.getElementById("lot-caliber").value,
      machine_no: document.getElementById("lot-machine").value.trim(),
      shift: document.getElementById("lot-shift").value,
      quantity: Number(document.getElementById("lot-quantity").value || 0),
      revision_number: Number(document.getElementById("lot-revision").value || 1),
    };
    const res = await apiFetch("/lots/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const lot = await res.json();
    resultEl.textContent = `✔ Lot üretildi: ${lot.lot_number}`;
    resultEl.className = "text-sm text-emerald-600 font-semibold";
    const printBtn = document.getElementById("lot-generate-print-btn");
    printBtn.classList.remove("hidden");
    printBtn.onclick = () => printLotLabel(lot.lot_number);
    loadLots();
  } catch (err) {
    resultEl.textContent = `✖ ${err.message}`;
    resultEl.className = "text-sm text-rose-600 font-semibold";
    document.getElementById("lot-generate-print-btn").classList.add("hidden");
  }
});

async function loadLots() {
  const tbody = document.getElementById("lots-table-body");
  tbody.innerHTML = `<tr><td class="py-3 text-slate-400" colspan="11">Yükleniyor...</td></tr>`;
  try {
    const res = await apiFetch(`/lots/?${currentFilters().toString()}&limit=100`);
    const lots = await res.json();
    tbody.innerHTML =
      lots
        .map(
          (lot) => `<tr class="border-t border-slate-100">
            <td class="py-1.5 font-semibold">${lot.lot_number}</td>
            <td>${lot.revision_number > 1 ? `Rev-${String(lot.revision_number).padStart(2, "0")}` : "-"}</td>
            <td>${lot.caliber}</td>
            <td>${lot.machine_no}</td>
            <td>${lot.shift}</td>
            <td>${lot.quantity.toLocaleString("tr-TR")}</td>
            <td>${lot.defect_quantity.toLocaleString("tr-TR")}</td>
            <td><span class="status-pill status-${lot.status}">${lot.status}</span></td>
            <td class="text-xs text-slate-400">${lot.source}</td>
            <td><button class="btn-secondary" onclick="printLotLabel('${lot.lot_number}')">🏷️</button></td>
            <td>${renderStatusActions(lot)}</td>
          </tr>`
        )
        .join("") || `<tr><td class="py-3 text-slate-400" colspan="11">Kayıt bulunamadı</td></tr>`;
  } catch (err) {
    tbody.innerHTML = `<tr><td class="py-3 text-rose-600" colspan="11">${err.message}</td></tr>`;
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

// ---------------------------------------------------------------------
// Koli Etiketi Yazdırma (Barkod / QR)
//
// Not: Paletleme modülündeki koli okutma mantığı, okutulan barkodu
// DOĞRUDAN bir Lot Numarasıyla eşleştirir (ayrı bir "koli kimliği" kaydı
// yoktur). Bu yüzden bir lota ait tüm kolilerin etiketi birebir aynı
// görseldir; kaç kopya basılacağı burada, yazdırma önizlemesinde seçilir.
// ---------------------------------------------------------------------
async function printLotLabel(lotNumber) {
  try {
    const [code128Blob, qrBlob] = await Promise.all([
      apiFetch(`/lots/${encodeURIComponent(lotNumber)}/barcode?format=code128`).then((r) => r.blob()),
      apiFetch(`/lots/${encodeURIComponent(lotNumber)}/barcode?format=qr`).then((r) => r.blob()),
    ]);
    openLabelPrintWindow(lotNumber, {
      code128: URL.createObjectURL(code128Blob),
      qr: URL.createObjectURL(qrBlob),
    });
  } catch (err) {
    alert(`Etiket oluşturulamadı: ${err.message}`);
  }
}

function openLabelPrintWindow(lotNumber, imageUrls) {
  const printWindow = window.open("", "_blank", "width=480,height=680");
  if (!printWindow) {
    alert("Yazdırma penceresi açılamadı. Lütfen tarayıcınızın pop-up engelleyicisini kontrol edin.");
    return;
  }
  const safeLotNumber = escapeHtml(lotNumber);
  printWindow.document.write(`<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<title>${safeLotNumber} — Koli Etiketi</title>
<style>
  body { font-family: system-ui, sans-serif; text-align: center; padding: 16px; color: #0f172a; }
  h1 { font-size: 1rem; margin-bottom: 4px; }
  p.hint { font-size: 0.8rem; color: #64748b; margin-top: 0; }
  .controls { margin: 16px 0; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: center; }
  .controls label { font-size: 0.85rem; }
  .controls input[type="number"] { width: 64px; text-align: center; padding: 4px; }
  .controls select, .controls input, .controls button { font-size: 0.85rem; padding: 6px 10px; border-radius: 6px; border: 1px solid #cbd5e1; }
  .controls button { background: #0f172a; color: #fff; border: none; cursor: pointer; }
  .label-grid { display: flex; flex-wrap: wrap; gap: 14px; justify-content: center; }
  .label-item { border: 1px dashed #94a3b8; border-radius: 8px; padding: 10px; }
  .label-item img { display: block; max-width: 260px; max-height: 140px; margin: 0 auto; }
  .label-item .caption { font-size: 0.7rem; color: #64748b; margin-top: 4px; }
  @media print {
    .controls { display: none; }
    .label-item { border: none; page-break-inside: avoid; }
  }
</style>
</head>
<body>
  <h1>Koli Etiketi: ${safeLotNumber}</h1>
  <p class="hint">Koli okutma sistemi bu barkod/QR'ı doğrudan Lot Numarası olarak tanır.</p>
  <div class="controls">
    <label>Tür:
      <select id="symbology-select">
        <option value="code128">Barkod (Code128 — el tipi okuyucu)</option>
        <option value="qr">QR Kod (kamera ile okutma)</option>
      </select>
    </label>
    <label>Kopya sayısı: <input id="copy-count" type="number" min="1" max="200" value="1" /></label>
    <button id="update-btn">Güncelle</button>
    <button id="print-btn">🖨️ Yazdır</button>
  </div>
  <div id="label-grid" class="label-grid"></div>
  <script>
    const IMAGE_URLS = ${JSON.stringify(imageUrls)};
    function renderLabels() {
      const symbology = document.getElementById('symbology-select').value;
      const count = Math.max(1, Math.min(200, Number(document.getElementById('copy-count').value || 1)));
      const grid = document.getElementById('label-grid');
      grid.innerHTML = '';
      for (let i = 0; i < count; i++) {
        const item = document.createElement('div');
        item.className = 'label-item';
        const img = document.createElement('img');
        img.src = IMAGE_URLS[symbology];
        const caption = document.createElement('div');
        caption.className = 'caption';
        caption.textContent = ${JSON.stringify(lotNumber)};
        item.appendChild(img);
        item.appendChild(caption);
        grid.appendChild(item);
      }
    }
    document.getElementById('update-btn').addEventListener('click', renderLabels);
    document.getElementById('symbology-select').addEventListener('change', renderLabels);
    document.getElementById('print-btn').addEventListener('click', () => window.print());
    renderLabels();
  </script>
</body>
</html>`);
  printWindow.document.close();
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
// Evrak Yükle (OCR) — 3 Adımlı Mobil Akış:
//   1. Fotoğrafı Tara (Gemini/GPT-4o OCR)  -> POST /ocr/extract
//   2. Çıkarılan Verileri Kontrol Et/Düzenle (istemci tarafı, düzenlenebilir form)
//   3. Excel İndir / Lot Oluştur           -> POST /ocr/finalize
// ---------------------------------------------------------------------
const dropzone = document.getElementById("ocr-dropzone");
const ocrFileInput = document.getElementById("ocr-file-input");
const ocrPdfInput = document.getElementById("ocr-pdf-input");
const ocrScanBtn = document.getElementById("ocr-scan-btn");
const ocrReviewPanel = document.getElementById("ocr-review-panel");
const ocrFinalizePanel = document.getElementById("ocr-finalize-panel");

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
ocrPdfInput.addEventListener("change", (e) => {
  if (e.target.files[0]) setOcrFile(e.target.files[0]);
});

function setOcrFile(file) {
  state.ocrFile = file;
  document.getElementById("ocr-dropzone-label").textContent = `Seçildi: ${file.name}`;
  ocrScanBtn.disabled = false;
  resetOcrFlowFromStep(2); // yeni fotoğraf seçilirse önceki inceleme/sonuç adımlarını sıfırla
}

function setStepBadgeDone(stepNumber, done) {
  document.getElementById(`ocr-step${stepNumber}-badge`).classList.toggle("step-done", done);
}

function resetOcrFlowFromStep(fromStep) {
  if (fromStep <= 2) {
    ocrReviewPanel.classList.add("hidden");
    setStepBadgeDone(1, false);
  }
  if (fromStep <= 3) {
    ocrFinalizePanel.classList.add("hidden");
    document.getElementById("ocr-download-btn").classList.add("hidden");
    document.getElementById("ocr-finalize-status").textContent = "";
    setStepBadgeDone(2, false);
    state.ocrFinalizeResult = null;
  }
}

// --- ADIM 1: Fotoğrafı Tara ---------------------------------------------
ocrScanBtn.addEventListener("click", async () => {
  const statusEl = document.getElementById("ocr-status");
  if (!state.ocrFile) return;

  statusEl.textContent = "AI ile taranıyor, lütfen bekleyin...";
  statusEl.className = "text-sm mt-3 text-slate-500";
  ocrScanBtn.disabled = true;
  resetOcrFlowFromStep(2);

  const formData = new FormData();
  formData.append("file", state.ocrFile);

  try {
    const res = await apiFetch("/ocr/extract", { method: "POST", body: formData });
    const extraction = await res.json();
    state.ocrExtraction = extraction;
    statusEl.textContent = "✔ Tarama tamamlandı. Lütfen aşağıdaki verileri kontrol edin.";
    statusEl.className = "text-sm mt-3 text-emerald-600 font-semibold";
    setStepBadgeDone(1, true);
    populateOcrReviewForm(extraction);
    ocrReviewPanel.classList.remove("hidden");
    ocrFinalizePanel.classList.remove("hidden");
    ocrReviewPanel.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    statusEl.textContent = `✖ ${err.message}`;
    statusEl.className = "text-sm mt-3 text-rose-600 font-semibold";
  } finally {
    ocrScanBtn.disabled = false;
  }
});

// --- ADIM 2: Çıkarılan Verileri Kontrol Et / Düzenle --------------------
function populateOcrReviewForm(ex) {
  document.getElementById("ocr2-machine").value = ex.machine_no || "";
  document.getElementById("ocr2-shift").value = ex.shift || "X";
  document.getElementById("ocr2-caliber").value = ex.caliber || "9x19mm";
  document.getElementById("ocr2-quantity").value = ex.quantity ?? "";
  document.getElementById("ocr2-defect").value = ex.defect_quantity ?? 0;
  document.getElementById("ocr2-revision").value = ex.revision_number ?? 1;
  document.getElementById("ocr2-gunpowder").value = ex.gunpowder_lot_no || "";
  document.getElementById("ocr2-primer").value = ex.primer_lot_no || "";
  document.getElementById("ocr2-temp").value = ex.ambient_temperature_c ?? "";
  document.getElementById("ocr2-humidity").value = ex.ambient_humidity_percent ?? "";
  document.getElementById("ocr2-notes").value = ex.operator_notes || "";

  const warningsEl = document.getElementById("ocr-warnings");
  if (ex.confidence_warnings && ex.confidence_warnings.length) {
    warningsEl.textContent = `⚠ AI'ın emin olamadığı alanlar (lütfen kontrol edin): ${ex.confidence_warnings.join(" · ")}`;
    warningsEl.classList.remove("hidden");
  } else {
    warningsEl.classList.add("hidden");
  }

  const preview = document.getElementById("ocr2-table-preview");
  if (ex.table_rows && ex.table_rows.length) {
    const columns = Object.keys(ex.table_rows[0]);
    preview.innerHTML = `<table class="w-full min-w-[420px]"><thead><tr class="text-left text-slate-400">${columns
      .map((c) => `<th class="py-1 pr-3">${escapeHtml(c)}</th>`)
      .join("")}</tr></thead><tbody>${ex.table_rows
      .map(
        (row) =>
          `<tr class="border-t border-slate-100">${columns
            .map((c) => `<td class="py-1 pr-3">${escapeHtml(row[c])}</td>`)
            .join("")}</tr>`
      )
      .join("")}</tbody></table>`;
  } else {
    preview.innerHTML = `<p class="text-slate-400">Belgede ayrı tablo satırı bulunamadı.</p>`;
  }
}

function readOcrReviewForm() {
  const ex = state.ocrExtraction || {};
  return {
    ...ex,
    machine_no: document.getElementById("ocr2-machine").value.trim(),
    shift: document.getElementById("ocr2-shift").value,
    caliber: document.getElementById("ocr2-caliber").value,
    quantity: Number(document.getElementById("ocr2-quantity").value || 0),
    defect_quantity: Number(document.getElementById("ocr2-defect").value || 0),
    revision_number: Number(document.getElementById("ocr2-revision").value || 1),
    gunpowder_lot_no: document.getElementById("ocr2-gunpowder").value.trim() || null,
    primer_lot_no: document.getElementById("ocr2-primer").value.trim() || null,
    ambient_temperature_c: document.getElementById("ocr2-temp").value
      ? Number(document.getElementById("ocr2-temp").value)
      : null,
    ambient_humidity_percent: document.getElementById("ocr2-humidity").value
      ? Number(document.getElementById("ocr2-humidity").value)
      : null,
    operator_notes: document.getElementById("ocr2-notes").value.trim() || null,
  };
}

// --- ADIM 3: Excel İndir / Lot Oluştur -----------------------------------
document.getElementById("ocr-finalize-btn").addEventListener("click", async () => {
  const statusEl = document.getElementById("ocr-finalize-status");
  const downloadBtn = document.getElementById("ocr-download-btn");
  const payload = readOcrReviewForm();

  if (!payload.machine_no || !payload.shift || !payload.caliber) {
    statusEl.textContent = "✖ Makine No, Vardiya ve Kalibre alanları zorunludur.";
    statusEl.className = "text-sm mt-3 text-rose-600 font-semibold";
    return;
  }

  statusEl.textContent = "Lot oluşturuluyor ve Excel üretiliyor...";
  statusEl.className = "text-sm mt-3 text-slate-500";
  downloadBtn.classList.add("hidden");

  try {
    const res = await apiFetch("/ocr/finalize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    state.ocrFinalizeResult = data;
    setStepBadgeDone(2, true);
    statusEl.textContent = `✔ Lot oluşturuldu: ${data.lot.lot_number} (Revizyon: ${data.lot.revision_number})`;
    statusEl.className = "text-sm mt-3 text-emerald-600 font-semibold";
    downloadBtn.classList.remove("hidden");
    loadLots();
  } catch (err) {
    statusEl.textContent = `✖ ${err.message}`;
    statusEl.className = "text-sm mt-3 text-rose-600 font-semibold";
  }
});

document.getElementById("ocr-download-btn").addEventListener("click", () => {
  if (!state.ocrFinalizeResult) return;
  downloadOcrExcel(state.ocrFinalizeResult.excel_file_base64, state.ocrFinalizeResult.excel_file_name);
});

document.getElementById("ocr-restart-btn").addEventListener("click", () => {
  state.ocrFile = null;
  state.ocrExtraction = null;
  state.ocrFinalizeResult = null;
  ocrFileInput.value = "";
  ocrPdfInput.value = "";
  ocrScanBtn.disabled = true;
  document.getElementById("ocr-dropzone-label").textContent = "Fotoğraf çekmek veya galeriden seçmek için dokunun";
  document.getElementById("ocr-status").textContent = "";
  resetOcrFlowFromStep(2);
  document.getElementById("section-ocr").scrollIntoView({ behavior: "smooth", block: "start" });
});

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
// Paletleme (Palletizing) — KK Palet İş Emri Tanımlama + Saha Çalışanı
// Dizim Modu (koli barkodu okutma, kabul/red görsel+sesli geri bildirim)
// ---------------------------------------------------------------------
const palletState = {
  workOrders: [],
  activePalletNumber: null,
};

function playBeep({ frequency, duration, type = "sine" }) {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();
    oscillator.type = type;
    oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(0.25, ctx.currentTime);
    oscillator.connect(gain);
    gain.connect(ctx.destination);
    oscillator.start();
    oscillator.stop(ctx.currentTime + duration / 1000);
    setTimeout(() => ctx.close(), duration + 150);
  } catch (_) {
    /* Web Audio API desteklenmiyorsa sessizce yoksay */
  }
}

function playAcceptSound() {
  playBeep({ frequency: 880, duration: 140 });
}

function playRejectSound() {
  playBeep({ frequency: 200, duration: 220, type: "square" });
  setTimeout(() => playBeep({ frequency: 200, duration: 220, type: "square" }), 240);
}

let palletAllocationRowSeq = 0;

function addPalletAllocationRow(lotNumber = "", boxCount = "") {
  palletAllocationRowSeq += 1;
  const rowId = `pallet-row-${palletAllocationRowSeq}`;
  const row = document.createElement("div");
  row.id = rowId;
  row.className = "grid grid-cols-3 gap-2 items-end";
  row.innerHTML = `
    <div class="col-span-2">
      <label class="form-label">Lot Numarası</label>
      <input class="form-input pallet-row-lot" placeholder="örn. 1Y260723" value="${escapeHtml(lotNumber)}" />
    </div>
    <div class="flex gap-1 items-end">
      <div class="flex-1">
        <label class="form-label">Koli Adedi</label>
        <input type="number" min="1" class="form-input pallet-row-count" value="${escapeHtml(String(boxCount))}" />
      </div>
      <button type="button" class="btn-secondary shrink-0" aria-label="Satırı kaldır">✕</button>
    </div>
  `;
  row.querySelector("button").addEventListener("click", () => row.remove());
  document.getElementById("pallet-allocation-rows").appendChild(row);
}
addPalletAllocationRow(); // formda en az bir satır ile başla

document.getElementById("pallet-add-row-btn").addEventListener("click", () => addPalletAllocationRow());

document.getElementById("pallet-create-btn").addEventListener("click", async () => {
  const statusEl = document.getElementById("pallet-create-status");
  const palletNumber = document.getElementById("pallet-number-input").value.trim();
  const rows = [...document.querySelectorAll("#pallet-allocation-rows > div")];
  const allocations = rows
    .map((row) => ({
      lot_number: row.querySelector(".pallet-row-lot").value.trim(),
      allowed_box_count: Number(row.querySelector(".pallet-row-count").value || 0),
    }))
    .filter((a) => a.lot_number);

  if (!palletNumber || allocations.length === 0) {
    statusEl.textContent = "✖ Palet No ve en az bir Lot satırı (adet > 0) gereklidir.";
    statusEl.className = "text-sm mt-3 text-rose-600 font-semibold";
    return;
  }

  statusEl.textContent = "Oluşturuluyor...";
  statusEl.className = "text-sm mt-3 text-slate-500";
  try {
    await apiFetch("/pallets/work-orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pallet_number: palletNumber,
        allocations,
        notes: document.getElementById("pallet-notes-input").value.trim() || null,
      }),
    });
    statusEl.textContent = `✔ Palet iş emri oluşturuldu: ${palletNumber}`;
    statusEl.className = "text-sm mt-3 text-emerald-600 font-semibold";
    document.getElementById("pallet-number-input").value = "";
    document.getElementById("pallet-notes-input").value = "";
    document.getElementById("pallet-allocation-rows").innerHTML = "";
    addPalletAllocationRow();
    loadPalletWorkOrders();
  } catch (err) {
    statusEl.textContent = `✖ ${err.message}`;
    statusEl.className = "text-sm mt-3 text-rose-600 font-semibold";
  }
});

async function loadPalletWorkOrders() {
  const tbody = document.getElementById("pallet-work-orders-body");
  tbody.innerHTML = `<tr><td class="py-3 text-slate-400" colspan="6">Yükleniyor...</td></tr>`;
  try {
    const res = await apiFetch("/pallets/work-orders?limit=200");
    const workOrders = await res.json();
    palletState.workOrders = workOrders;
    renderPalletWorkOrdersTable(workOrders);
    renderPalletSelect(workOrders);
  } catch (err) {
    tbody.innerHTML = `<tr><td class="py-3 text-rose-600" colspan="6">${err.message}</td></tr>`;
  }
}

function renderPalletWorkOrdersTable(workOrders) {
  const tbody = document.getElementById("pallet-work-orders-body");
  tbody.innerHTML =
    workOrders
      .map(
        (w) => `<tr class="border-t border-slate-100">
          <td class="py-1.5 font-semibold">${w.pallet_number}</td>
          <td><span class="status-pill status-${w.status}">${w.status}</span></td>
          <td>${w.total_scanned_boxes}/${w.total_required_boxes} (%${w.progress_percent})</td>
          <td>${w.created_by_username || "-"}</td>
          <td class="text-xs text-slate-500 whitespace-nowrap">${w.started_at ? new Date(w.started_at).toLocaleString("tr-TR") : "-"}</td>
          <td class="text-xs text-slate-500 whitespace-nowrap">${w.completed_at ? new Date(w.completed_at).toLocaleString("tr-TR") : "-"}</td>
        </tr>`
      )
      .join("") || `<tr><td class="py-3 text-slate-400" colspan="6">Kayıt bulunamadı</td></tr>`;
}

function renderPalletSelect(workOrders) {
  const select = document.getElementById("pallet-select");
  const selectable = workOrders.filter((w) => w.status === "planlandi" || w.status === "diziliyor");
  const previousValue = select.value;
  select.innerHTML =
    `<option value="">— Palet iş emri seçin —</option>` +
    selectable
      .map(
        (w) =>
          `<option value="${w.pallet_number}">${w.pallet_number} (${w.total_scanned_boxes}/${w.total_required_boxes})</option>`
      )
      .join("");
  if (selectable.some((w) => w.pallet_number === previousValue)) {
    select.value = previousValue;
  } else if (previousValue) {
    // Seçili palet artık listede yok (tamamlandı) — dizim alanını kapat.
    palletState.activePalletNumber = null;
    document.getElementById("pallet-scan-area").classList.add("hidden");
    document.getElementById("pallet-select-hint").classList.remove("hidden");
  }
}

document.getElementById("pallet-refresh-select-btn").addEventListener("click", loadPalletWorkOrders);

document.getElementById("pallet-select").addEventListener("change", (e) => {
  palletState.activePalletNumber = e.target.value || null;
  const scanArea = document.getElementById("pallet-scan-area");
  const hint = document.getElementById("pallet-select-hint");
  const barcodeInput = document.getElementById("pallet-barcode-input");

  if (palletState.activePalletNumber) {
    scanArea.classList.remove("hidden");
    hint.classList.add("hidden");
    const workOrder = palletState.workOrders.find(
      (w) => w.pallet_number === palletState.activePalletNumber
    );
    renderPalletProgress(workOrder);
    resetPalletFeedback();
    barcodeInput.disabled = false;
    barcodeInput.placeholder = "Koli barkodunu okutun (veya elle yazıp Enter'a basın)";
    barcodeInput.value = "";
    barcodeInput.focus();
  } else {
    scanArea.classList.add("hidden");
    hint.classList.remove("hidden");
  }
});

function renderPalletProgress(workOrder) {
  const container = document.getElementById("pallet-progress-list");
  if (!workOrder) {
    container.innerHTML = "";
    return;
  }
  container.innerHTML = workOrder.allocations
    .map((a) => {
      const pct = a.allowed_box_count > 0 ? Math.min((a.scanned_box_count / a.allowed_box_count) * 100, 100) : 0;
      return `
      <div>
        <div class="flex justify-between text-xs font-semibold mb-1">
          <span>${escapeHtml(a.lot_number)}</span>
          <span class="${a.is_complete ? "text-emerald-600" : "text-slate-500"}">${a.scanned_box_count} / ${a.allowed_box_count}${a.is_complete ? " ✔" : ""}</span>
        </div>
        <div class="w-full bg-slate-200 rounded-full h-2.5">
          <div class="h-2.5 rounded-full ${a.is_complete ? "bg-emerald-500" : "bg-turquoise-500"}" style="width: ${pct}%"></div>
        </div>
      </div>`;
    })
    .join("");
}

function resetPalletFeedback() {
  const banner = document.getElementById("pallet-feedback-banner");
  banner.className = "pallet-feedback pallet-feedback-idle";
  document.getElementById("pallet-feedback-text").textContent = "Koli barkodunu okutmaya hazır";
}

function showPalletFeedback(accepted, message) {
  const banner = document.getElementById("pallet-feedback-banner");
  banner.className = `pallet-feedback ${accepted ? "pallet-feedback-accepted" : "pallet-feedback-rejected"}`;
  document.getElementById("pallet-feedback-text").textContent = message;
}

const palletBarcodeInput = document.getElementById("pallet-barcode-input");
palletBarcodeInput.addEventListener("keydown", async (e) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  const barcode = palletBarcodeInput.value.trim();
  if (!barcode || !palletState.activePalletNumber) return;

  palletBarcodeInput.value = "";
  palletBarcodeInput.disabled = true;
  try {
    const res = await apiFetch(
      `/pallets/work-orders/${encodeURIComponent(palletState.activePalletNumber)}/scan`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ barcode }),
      }
    );
    const data = await res.json();
    handlePalletScanResult(data);
  } catch (err) {
    showPalletFeedback(false, err.message);
    playRejectSound();
  } finally {
    palletBarcodeInput.disabled = false;
    palletBarcodeInput.focus();
  }
});

function handlePalletScanResult(data) {
  showPalletFeedback(data.accepted, data.message);
  if (data.accepted) {
    playAcceptSound();
  } else {
    playRejectSound();
  }

  const idx = palletState.workOrders.findIndex(
    (w) => w.pallet_number === data.work_order.pallet_number
  );
  if (idx >= 0) palletState.workOrders[idx] = data.work_order;
  renderPalletProgress(data.work_order);
  renderPalletWorkOrdersTable(palletState.workOrders);
  renderPalletSelect(palletState.workOrders);

  if (data.work_order.status === "tamamlandi") {
    palletBarcodeInput.disabled = true;
    palletBarcodeInput.placeholder = "Bu palet tamamlandı. Devam etmek için başka bir palet seçin.";
  }
}

// ---------------------------------------------------------------------
// Başlangıç
// ---------------------------------------------------------------------
if (state.token) {
  enterApp();
}

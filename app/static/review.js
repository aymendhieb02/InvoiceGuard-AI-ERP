const API = "/api/v1";
const sectionFields = {
  supplier: ["name", "tax_id", "address", "email", "phone", "bank_iban", "bank_rib", "bank_swift", "website"],
  customer: ["name", "tax_id", "address", "email", "phone"],
  invoice: ["number", "date", "due_date", "currency", "purchase_order_number", "payment_terms"],
  amounts: ["subtotal_ht", "discount", "shipping", "stamp_tax", "vat_amount", "total_ttc", "net_payable", "tax_rate"],
};
const numericFields = new Set(["subtotal_ht", "discount", "shipping", "stamp_tax", "vat_amount", "total_ttc", "net_payable", "tax_rate", "quantity", "unit_price", "total_ht"]);
const canonicalLineColumns = ["description", "reference", "quantity", "unit", "unit_price", "discount", "tax_rate", "total_ht", "total_ttc"];
const frenchLabels = {
  supplier: "Fournisseur", customer: "Client", invoice: "Facture", amounts: "Montants",
  name: "Nom", tax_id: "Identifiant fiscal", address: "Adresse", email: "E-mail", phone: "Téléphone",
  bank_iban: "IBAN", bank_rib: "RIB", bank_swift: "Code SWIFT", website: "Site web",
  number: "Numéro de facture", date: "Date de facture", due_date: "Date d’échéance", currency: "Devise",
  purchase_order_number: "Numéro de commande", payment_terms: "Conditions de paiement",
  subtotal_ht: "Sous-total HT", discount: "Remise", shipping: "Frais de livraison", stamp_tax: "Droit de timbre",
  vat_amount: "Montant TVA", total_ttc: "Total TTC", net_payable: "Net à payer", tax_rate: "Taux de TVA (%)",
  description: "Désignation", reference: "Référence", quantity: "Quantité", unit: "Unité",
  unit_price: "Prix unitaire HT", total_ht: "Total HT",
};
let review = null;
let dirty = false;
let currentProvider = "mock";
let loaderTimer = null;

const $ = (id) => document.getElementById(id);
const label = (value) => frenchLabels[value] || value.replaceAll("_", " ");
const setBusy = (busy) => ["save", "approve", "copy", "download"].forEach((id) => $(id).disabled = busy || ((id === "copy" || id === "download") && !review?.approved));

function toast(message) {
  $("toast").textContent = message;
  $("toast").classList.add("show");
  setTimeout(() => $("toast").classList.remove("show"), 2600);
}

function markDirty() {
  dirty = true;
  $("save-state").textContent = "Corrections non enregistrées";
  if (review?.approved) {
    review.approved = false;
    review.document.validation.erp_export_allowed = false;
    updateStatus();
  }
}

function typedValue(input, field) {
  if (input.value.trim() === "") return null;
  return numericFields.has(field) ? Number(input.value) : input.value;
}

function scalarInput(value, field, onChange) {
  const input = document.createElement("input");
  input.type = numericFields.has(field) ? "number" : "text";
  if (input.type === "number") input.step = "any";
  input.value = value ?? "";
  input.addEventListener("input", () => { onChange(typedValue(input, field)); markDirty(); });
  return input;
}

function renderSections() {
  const root = $("sections");
  root.replaceChildren();
  Object.entries(sectionFields).forEach(([section, fields]) => {
    const block = document.createElement("section");
    block.className = "form-section";
    const title = document.createElement("div");
    title.className = "form-title-row";
    title.innerHTML = `<div><p class="section-kicker">Champs ERP normalisés</p><h3>${label(section)}</h3></div>`;
    const add = document.createElement("button");
    add.className = "button secondary";
    add.type = "button";
    add.textContent = "Ajouter un champ libre";
    add.onclick = () => { review.document[section].additional_fields[`custom_${Date.now()}`] = null; markDirty(); renderSections(); };
    title.append(add);
    block.append(title);

    const grid = document.createElement("div");
    grid.className = "field-grid";
    fields.forEach((field) => {
      const wrap = document.createElement("div");
      wrap.className = "field";
      const caption = document.createElement("label");
      caption.textContent = label(field);
      wrap.append(caption, scalarInput(review.document[section][field], field, (value) => review.document[section][field] = value));
      grid.append(wrap);
    });
    block.append(grid);

    const extras = review.document[section].additional_fields || {};
    Object.entries(extras).forEach(([key, value]) => block.append(additionalRow(section, key, value)));
    root.append(block);
  });
}

function additionalRow(section, originalKey, value) {
  const row = document.createElement("div");
  row.className = "additional-row";
  const keyInput = document.createElement("input");
  keyInput.value = originalKey;
  keyInput.setAttribute("aria-label", "Nom du champ libre");
  const valueInput = scalarInput(value, originalKey, (next) => review.document[section].additional_fields[keyInput.value] = next);
  valueInput.setAttribute("aria-label", "Valeur du champ libre");
  keyInput.addEventListener("change", () => {
    const nextKey = keyInput.value.trim();
    if (!nextKey || nextKey === originalKey) return;
    const extras = review.document[section].additional_fields;
    extras[nextKey] = extras[originalKey];
    delete extras[originalKey];
    markDirty(); renderSections();
  });
  const remove = document.createElement("button");
  remove.className = "icon-button"; remove.type = "button"; remove.textContent = "×"; remove.title = "Supprimer le champ libre";
  remove.onclick = () => { delete review.document[section].additional_fields[keyInput.value]; markDirty(); renderSections(); };
  row.append(keyInput, valueInput, remove);
  return row;
}

function lineColumns() {
  const custom = new Set();
  review.document.line_items.forEach((item) => Object.keys(item.additional_fields || {}).forEach((key) => custom.add(key)));
  return [...canonicalLineColumns, ...custom];
}

function renderLines() {
  const table = $("line-table");
  table.replaceChildren();
  const columns = lineColumns();
  const head = document.createElement("thead");
  const headRow = document.createElement("tr");
  [...columns, ""].forEach((column) => { const th = document.createElement("th"); th.textContent = label(column); headRow.append(th); });
  head.append(headRow); table.append(head);
  const body = document.createElement("tbody");
  review.document.line_items.forEach((item, index) => {
    const row = document.createElement("tr");
    columns.forEach((column) => {
      const td = document.createElement("td");
      const custom = !canonicalLineColumns.includes(column);
      const value = custom ? item.additional_fields?.[column] : item[column];
      td.append(scalarInput(value, column, (next) => {
        if (custom) { item.additional_fields ||= {}; item.additional_fields[column] = next; }
        else item[column] = next;
      }));
      row.append(td);
    });
    const removeCell = document.createElement("td"); removeCell.className = "row-delete";
    const remove = document.createElement("button"); remove.className = "icon-button"; remove.type = "button"; remove.textContent = "×";
    remove.title = "Supprimer la ligne";
    remove.onclick = () => { review.document.line_items.splice(index, 1); markDirty(); renderLines(); };
    removeCell.append(remove); row.append(removeCell); body.append(row);
  });
  table.append(body);
}

function renderValidation() {
  const validation = review.document.validation;
  const box = $("validation-summary");
  box.className = `validation-summary ${validation.is_valid ? "valid" : "invalid"}`;
  box.replaceChildren();
  const title = document.createElement("strong");
  title.textContent = validation.is_valid ? "Validation financière réussie" : "Corrections nécessaires";
  box.append(title);
  const messages = [...validation.errors, ...validation.warnings];
  if (messages.length) {
    const list = document.createElement("ul");
    messages.forEach((message) => { const item = document.createElement("li"); item.textContent = message; list.append(item); });
    box.append(list);
  }
}

function updateStatus() {
  $("revision").textContent = `Révision ${review.revision}`;
  $("approval-badge").textContent = review.approved ? "Approuvée" : "Non approuvée";
  $("approval-badge").className = `badge ${review.approved ? "ready" : (review.document.validation.is_valid ? "neutral" : "blocked")}`;
  $("readiness").textContent = review.approved
    ? "Facture validée et approuvée. Le JSON ERP est prêt."
    : review.document.validation.is_valid
      ? "Validation réussie. L’approbation humaine reste obligatoire."
      : "Les erreurs bloquantes doivent être corrigées.";
  $("copy").disabled = !review.approved;
  $("download").disabled = !review.approved;
}

function renderReview() {
  $("upload-view").classList.add("hidden");
  $("workspace").classList.remove("hidden");
  $("action-bar").classList.remove("hidden");
  $("source-name").textContent = review.filename;
  const source = `${API}/reviews/${review.id}/source`;
  const preview = $("preview"); preview.replaceChildren();
  const media = review.content_type === "application/pdf" ? document.createElement("iframe") : document.createElement("img");
  media.src = source; media.title = "Aperçu de la facture"; if (media.tagName === "IMG") media.alt = `Aperçu de ${review.filename}`;
  preview.append(media);
  renderSections(); renderLines(); renderValidation(); updateStatus();
}

async function request(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(typeof payload.detail === "string" ? payload.detail : payload.detail?.message || "Request failed.");
  }
  return response;
}

async function upload(file) {
  const form = new FormData(); form.append("file", file);
  $("upload-error").textContent = "";
  startExtractionLoader();
  try {
    const [response] = await Promise.all([
      request(`${API}/reviews`, { method: "POST", body: form }),
      new Promise((resolve) => setTimeout(resolve, 1100)),
    ]);
    review = await response.json(); dirty = false;
    history.replaceState({}, "", `/?review=${review.id}`);
    renderReview(); toast("Extraction terminée — vérifiez les données");
  } catch (error) { $("upload-error").textContent = error.message; }
  finally { stopExtractionLoader(); }
}

async function saveReview(showToast = true) {
  setBusy(true);
  try {
    const response = await request(`${API}/reviews/${review.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ expected_revision: review.revision, document: review.document }),
    });
    review = await response.json(); dirty = false;
    $("save-state").textContent = "Corrections enregistrées";
    renderValidation(); updateStatus();
    if (showToast) toast("Corrections enregistrées et revalidées");
    return true;
  } catch (error) { toast(error.message); return false; }
  finally { setBusy(false); }
}

async function approve() {
  if (dirty && !(await saveReview(false))) return;
  setBusy(true);
  try {
    const response = await request(`${API}/reviews/${review.id}/approve`, { method: "POST" });
    review = await response.json(); dirty = false;
    renderValidation(); updateStatus(); toast("Facture approuvée pour l’export ERP");
  } catch (error) { toast(error.message); }
  finally { setBusy(false); }
}

async function exportJson(download) {
  try {
    const response = await request(`${API}/reviews/${review.id}/export`);
    const blob = await response.blob();
    if (download) {
      const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = `${review.filename.replace(/\.[^.]+$/, "")}_erp.json`; link.click(); URL.revokeObjectURL(link.href);
    } else {
      await navigator.clipboard.writeText(await blob.text()); toast("JSON ERP copié");
    }
  } catch (error) { toast(error.message); }
}

$("file-input").addEventListener("change", (event) => event.target.files[0] && upload(event.target.files[0]));
$("save").onclick = () => saveReview();
$("approve").onclick = approve;
$("copy").onclick = () => exportJson(false);
$("download").onclick = () => exportJson(true);
$("add-row").onclick = () => { review.document.line_items.push({ description: null, reference: null, quantity: null, unit: null, unit_price: null, discount: null, tax_rate: null, total_ht: null, total_ttc: null, status: "needs_review", additional_fields: {} }); markDirty(); renderLines(); };
$("add-column").onclick = () => {
  const name = prompt("Nom de la nouvelle colonne");
  if (!name?.trim()) return;
  review.document.line_items.forEach((item) => { item.additional_fields ||= {}; item.additional_fields[name.trim()] ??= null; });
  markDirty(); renderLines();
};

function startExtractionLoader() {
  const realProvider = currentProvider !== "mock";
  const steps = realProvider
    ? [
        ["Préparation du document…", "Lecture du fichier et rendu des pages PDF."],
        ["Analyse par le Vision LLM…", "Le modèle lit la facture et extrait les champs et les lignes."],
        ["Contrôle des données…", "Normalisation du JSON et vérifications financières."],
      ]
    : [
        ["Préparation du document…", "Lecture du fichier importé."],
        ["Extraction de démonstration…", "Mode mock actif : aucun modèle Vision réel n’est appelé."],
        ["Contrôle des données…", "Application du schéma strict et des règles de sécurité."],
      ];
  let index = 0;
  const show = () => {
    $("loader-title").textContent = steps[index][0];
    $("loader-detail").textContent = steps[index][1];
    index = (index + 1) % steps.length;
  };
  show();
  loaderTimer = setInterval(show, 1150);
  $("extraction-loader").classList.remove("hidden");
  $("file-input").disabled = true;
}

function stopExtractionLoader() {
  clearInterval(loaderTimer);
  loaderTimer = null;
  $("extraction-loader").classList.add("hidden");
  $("file-input").disabled = false;
}

async function loadProviderStatus() {
  try {
    const response = await request(`${API}/health`);
    const health = await response.json();
    currentProvider = health.vision_provider;
    const mock = currentProvider === "mock";
    $("provider-badge").textContent = mock ? "Moteur : démonstration mock" : `Moteur Vision : ${currentProvider}`;
    $("provider-badge").className = `badge ${mock ? "blocked" : "ready"}`;
  } catch {
    $("provider-badge").textContent = "Moteur : indisponible";
    $("provider-badge").className = "badge blocked";
  }
}

(async function restore() {
  await loadProviderStatus();
  const id = new URLSearchParams(location.search).get("review");
  if (!id) return;
  try { const response = await request(`${API}/reviews/${id}`); review = await response.json(); renderReview(); }
  catch { history.replaceState({}, "", "/"); }
})();

// The library's export window: choose entries of any area, get them as one file (library_file.py). The
// import window reads it again. Classic script after importer.js, whose names of the areas it uses.

const exporter = { picked: new Set(), search: "", kind: "", origin: "", limit: IMPORT_PAGE };

const EXPORT_ORIGINS = { custom: t("Eigene Erstellung"), import: t("Importiert"), ddb: t("D&D Beyond") };
const exportOrigin = (e) => (e.source === "custom" ? "custom" : ["ddb", "dndbeyond"].includes(e.source) ? "ddb" : "import");

const exportDialog = document.createElement("dialog");
exportDialog.id = "lib-export";
exportDialog.className = "lib-dialog";
exportDialog.innerHTML = `
  <div class="imp-head"><h2>${t("Inhalte exportieren")}</h2><button class="ghost imp-close" title="${t("Schliessen (Esc)")}">✕</button></div>
  <div class="imp-body">
    <p class="muted small">${t("Eine Datei mit den angehakten Einträgen, auch aus mehreren Bereichen. In einem anderen Kampagnenbuch liest sie „⇩ Importieren → Datei oder Text“.")}</p>
    <div class="form-row imp-tools">
      <input class="imp-search" type="search" placeholder="${t("Name suchen...")}" aria-label="${t("Name suchen...")}" />
      <select class="exp-kind" aria-label="${t("Bereich")}"><option value="">${t("Alle Bereiche")}</option>${Object.entries(IMPORT_KINDS).map(([k, label]) =>
        `<option value="${k}">${label}</option>`).join("")}</select>
      <select class="exp-origin" aria-label="${t("Quelle")}"><option value="">${t("Alle Quellen")}</option>${Object.entries(EXPORT_ORIGINS).map(([k, label]) =>
        `<option value="${k}">${escapeHtml(label)}</option>`).join("")}</select>
    </div>
    <label class="ef-check imp-pick-all"><input type="checkbox" /> <span></span></label>
    <div class="imp-rows"></div>
    <div class="imp-foot">
      <div class="exp-options">
        <input class="exp-name" maxlength="80" placeholder="${t("Name der Sammlung (freiwillig)")}" aria-label="${t("Name der Sammlung (freiwillig)")}" />
        <label class="ef-check"><input type="checkbox" class="exp-images" checked /> ${t("Bilder mitgeben")}</label>
        <label class="ef-check"><input type="checkbox" class="exp-notes" checked /> ${t("Eigene Notizen mitgeben")}</label>
      </div>
      <p class="muted small">${escapeHtml(t("Nur eigene oder frei verwendbare Inhalte weitergeben: keine Texte und Bilder aus gekauften Büchern oder von D&D Beyond."))}</p>
      <div class="ef-actions"><span class="imp-status" role="status"></span><button class="exp-run"></button></div>
    </div>
  </div>`;
document.getElementById("library").appendChild(exportDialog);
const exp$ = (sel) => exportDialog.querySelector(sel);

// Every entry of the library as {key, kind, id, name, name_en, source, is_2024}, by area and name.
function exportEntries() {
  const lists = { monsters: state.customMonsters, items: state.items, spells: state.spells };
  return Object.keys(IMPORT_KINDS).flatMap((kind) => (lists[kind] || charOptions(kind))
    .map((e) => ({ key: `${kind}/${e.id}`, kind, id: e.id, name: e.name, name_en: e.name_en, source: e.source, is_2024: e.is_2024 }))
    .sort((a, b) => a.name.localeCompare(b.name)));
}

function openExporter(kind) {
  Object.assign(exporter, { picked: new Set(), search: "", kind, origin: "", limit: IMPORT_PAGE, entries: exportEntries() });
  exp$(".imp-search").value = "";
  exp$(".exp-kind").value = kind;
  exp$(".exp-origin").value = "";
  exportStatus("");
  drawExportRows();
  exportDialog.showModal();
}

function exportStatus(text, bad = false) {
  exp$(".imp-status").textContent = text;
  exp$(".imp-status").classList.toggle("bad", bad);
}

const exportMatches = () => exporter.entries.filter((e) => (!exporter.kind || e.kind === exporter.kind)
  && (!exporter.origin || exportOrigin(e) === exporter.origin)
  && (!exporter.search || `${e.name}\n${e.name_en || ""}`.toLowerCase().includes(exporter.search)));

function drawExportRows() {
  const rows = exportMatches();
  const shown = rows.slice(0, exporter.limit);
  let last = null;
  const box = exp$(".imp-rows");
  box.innerHTML = shown.map((e) => {
    const head = !exporter.kind && e.kind !== last ? `<h3>${IMPORT_KINDS[e.kind]} (${rows.filter((x) => x.kind === e.kind).length})</h3>` : "";
    last = e.kind;
    return `${head}<div class="list-item imp-row"><label class="ef-check"><input type="checkbox" class="imp-pick" value="${e.key}" ${exporter.picked.has(e.key) ? "checked" : ""} />
      <strong>${escapeHtml(e.name)}</strong></label>${e.is_2024 ? `<span class="imp-badge">2024</span>` : ""}<span class="muted">${escapeHtml(EXPORT_ORIGINS[exportOrigin(e)])}</span></div>`;
  }).join("") || `<p class="muted">${exporter.entries.length ? t("Keine Treffer für die aktuellen Filter.") : t("Noch leer. „⇩ Importieren“ holt zum Beispiel die Grundregeln.")}</p>`;
  if (rows.length > shown.length) {
    const more = document.createElement("button");
    more.className = "ghost";
    more.textContent = t("Weitere {n} zeigen", { n: Math.min(IMPORT_PAGE, rows.length - shown.length) });
    more.addEventListener("click", () => { exporter.limit += IMPORT_PAGE; drawExportRows(); });
    box.append(more);
  }
  drawExportCount();
}

function drawExportCount() {
  const rows = exportMatches();
  const picked = rows.filter((e) => exporter.picked.has(e.key)).length;
  const all = exp$(".imp-pick-all input");
  all.checked = rows.length > 0 && picked === rows.length;
  all.indeterminate = picked > 0 && picked < rows.length;
  exp$(".imp-pick-all span").textContent = t("Alle angezeigten ({n})", { n: rows.length });
  exp$(".exp-run").disabled = !exporter.picked.size;
  exp$(".exp-run").textContent = tn(exporter.picked.size, "⇩ {n} Eintrag herunterladen", "⇩ {n} Einträge herunterladen");
}

for (const [sel, key] of [[".imp-search", "search"], [".exp-kind", "kind"], [".exp-origin", "origin"]]) {
  exp$(sel).addEventListener("input", (e) => {
    exporter[key] = key === "search" ? e.target.value.trim().toLowerCase() : e.target.value;
    exporter.limit = IMPORT_PAGE;
    drawExportRows();
  });
}
exp$(".imp-close").addEventListener("click", () => exportDialog.close());
exp$(".imp-rows").addEventListener("change", (e) => {
  if (!e.target.matches(".imp-pick")) return;
  exporter.picked[e.target.checked ? "add" : "delete"](e.target.value);
  drawExportCount();
});
exp$(".imp-pick-all input").addEventListener("change", (e) => {
  for (const x of exportMatches()) exporter.picked[e.target.checked ? "add" : "delete"](x.key);
  drawExportRows();
});
exp$(".exp-run").addEventListener("click", async () => {
  const entries = {};
  for (const e of exporter.entries) if (exporter.picked.has(e.key)) (entries[e.kind] ||= []).push(e.id);
  try {
    const { url } = await importPost("/api/library/file", {
      entries, name: exp$(".exp-name").value, images: exp$(".exp-images").checked, notes: exp$(".exp-notes").checked,
    });
    const a = document.createElement("a");
    a.href = url;
    a.download = "";
    document.body.append(a);
    a.click();
    a.remove();
    exportStatus(t("Der Download läuft."));
  } catch (err) {
    exportStatus(err.message, true);
  }
});

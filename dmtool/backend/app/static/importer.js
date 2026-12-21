// The library's one import window, opened from every library page: pick a source, look through what it
// brings, import, take it back (library_import.py). Classic script after options.js; it uses api(),
// escapeHtml() and state of library.js and the entry form of entryform.js.
//
// The preview itself stays on the server under a token; the page holds one line per entry (rows) with
// what the DM chose: picked, and mode ("replace" or "copy") for a name the library has.

const IMPORT_KINDS = {
  monsters: t("Monster"), items: t("Items"), spells: t("Zauber"), classes: t("Klassen"), subclasses: t("Unterklassen"),
  races: t("Völker"), backgrounds: t("Hintergründe"), feats: t("Talente"),
};
const IMPORT_RELOAD = { monsters: () => loadCustomMonsters(), items: () => loadCustomItems(), spells: () => loadCustomSpells() };
const reloadLibrary = (kinds) => Promise.all([...new Set(kinds.map((k) => IMPORT_RELOAD[k] || loadCharOptions))].map((load) => load()));

const IMPORT_SOURCES = {
  wyrmdesk: { icon: "🐉", title: t("Wyrmdesk-Inhalte"), text: t("Die freien Grundregeln (SRD 2014 und 2024) mit deutschen Texten.") },
  open5e: { icon: "🌐", title: t("Open5e"), text: t("Die freie Sammlung im Internet, auf Englisch, auch mit Drittanbietern.") },
  ddb: { icon: "📋", title: t("D&D Beyond"), text: t("Eigene, gekaufte Inhalte aus deinem Browser.") },
  file: { icon: "📄", title: t("Datei oder Text"), text: t("Eine Bibliotheksdatei (⇧ Exportieren), eigene Dokumente aus Word oder LibreOffice oder kopierter Text.") },
};

const importSourceTitle = (source) => (source === "library" ? t("Bibliotheksdatei") : IMPORT_SOURCES[source]?.title || source);

const IMPORT_PAGE = 200; // rows drawn at once

// Runs on a D&D Beyond class, background or feat page in the DM's own browser: copies the subclasses,
// the background or the feat on it to the clipboard. Nothing is sent anywhere; the DM pastes it here.
const DDB_BOOKMARKLET = `(()=>{const r=[...document.querySelectorAll('.static-container-race')].find((x)=>{const t=x.querySelector('h1');return t&&/(species|race) details\\s*$/i.test(t.textContent.trim())});
const s=r?null:document.querySelector('.subitems-list-details');
const b=r||s?null:document.querySelector('.details-container-background,.details-container-feat');
const a=r||s||b?null:document.querySelector('.p-article-content');
if(!r&&!s&&!b&&!a){alert('Hier gibt es nichts zu kopieren. Bitte eine Klassen-, Volks-, Hintergrund- oder Talent-Seite oder ein Buchkapitel von D&D Beyond öffnen.');return}
const h=document.querySelector('.page-heading h1')||document.querySelector('h1');
const html=(a?'<meta name="ddb-url" content="'+location.href.split('#')[0]+'">':'')+'<div class="page-heading">'+(h?h.outerHTML:'')+'</div>'+(r||s||b||a).outerHTML;
const name=h?h.textContent.trim().split(/\\s{2,}/)[0]:'';
const what=a?'Kapitel '+name:r?'Volk '+name:s?s.querySelectorAll('.subitems-list-details-item').length+' Unterklassen':(b.matches('.details-container-feat')?'Talent ':'Hintergrund ')+name;
const ok=()=>alert(what+' kopiert. Jetzt im Kampagnenbuch einfügen'+(a?' (⚙ Einrichtung → Abenteuer von D&D Beyond).':'.'));
const old=()=>{const t=document.createElement('textarea');t.value=html;document.body.appendChild(t);t.select();
document.execCommand('copy');t.remove();ok()};
navigator.clipboard?navigator.clipboard.writeText(html).then(ok,old):old()})()`.replace(/\n/g, "");

const importer = { kind: "monsters", source: "wyrmdesk", page: null };

const importDialog = document.createElement("dialog");
importDialog.id = "lib-import";
importDialog.className = "lib-dialog";
importDialog.innerHTML = `
  <div class="imp-head"><h2>${t("Inhalte importieren")}</h2><button class="ghost imp-close" title="${t("Schliessen (Esc)")}">✕</button></div>
  <div class="imp-body"></div>`;
document.getElementById("library").appendChild(importDialog);
const importBody = importDialog.querySelector(".imp-body");
importDialog.querySelector(".imp-close").addEventListener("click", () => importDialog.close());

// An open preview is still there after closing the window by mistake, on the page it was opened from.
function openImporter(kind) {
  if (kind !== importer.kind || !importer.page) {
    importer.kind = kind;
    importer.page = null;
    showImportSources();
  }
  importDialog.showModal();
}

async function importRequest(url, options) {
  const resp = await fetch(url, options);
  if (resp.ok) return resp.json();
  let detail;
  try {
    detail = (await resp.json()).detail;
  } catch { /* no JSON: a proxy's page */ }
  throw new Error(typeof detail === "string" ? detail : t("Der Server antwortet mit Fehler {n}.", { n: resp.status }));
}

const importPost = (url, body) => importRequest(url, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

// ---------- step 1: the source ----------

function showImportSources() {
  importer.page = null;
  importBody.innerHTML = `
    <div class="imp-sources" role="group" aria-label="${t("Quelle")}">${Object.entries(IMPORT_SOURCES).map(([key, s]) => `
      <button class="ghost imp-source" data-source="${key}" aria-pressed="${key === importer.source}">
        <b>${s.icon} ${escapeHtml(s.title)}</b><span>${escapeHtml(s.text)}</span></button>`).join("")}</div>
    <div class="imp-ask"></div>
    <p class="imp-status" role="status"></p>
    <details class="imp-recent" hidden><summary>${t("Letzte Importe")}</summary><div class="list"></div></details>`;
  importBody.querySelectorAll(".imp-source").forEach((b) => b.addEventListener("click", () => {
    importer.source = b.dataset.source;
    importBody.querySelectorAll(".imp-source").forEach((x) => x.setAttribute("aria-pressed", x === b));
    importStatus("");
    showImportAsk();
  }));
  showImportAsk();
  showRecentImports();
}

function importStatus(text, bad = false) {
  const el = importBody.querySelector(".imp-status");
  if (!el) return;
  el.textContent = text;
  el.classList.toggle("bad", bad);
}

const IMPORT_ASK = {
  wyrmdesk: () => `
    <div class="ef-row imp-kinds">${Object.entries(IMPORT_KINDS).map(([k, label]) => `
      <label class="ef-check"><input type="checkbox" value="${k}" ${k === importer.kind ? "checked" : ""} /> ${label}</label>`).join("")}
      <button type="button" class="ghost imp-all">${t("Alle Bereiche")}</button></div>`,
  open5e: () => `
    <div class="form-row">
      <label class="ef-field"><span>${t("Bereich")}</span><select class="imp-kind">${Object.entries(IMPORT_KINDS).map(([k, label]) =>
        `<option value="${k}" ${k === importer.kind ? "selected" : ""}>${label}</option>`).join("")}</select></label>
      <label class="ef-field"><span>${t("Name (leer: alles)")}</span><input class="imp-query" placeholder="${t("englisch, z.B. goblin")}" /></label>
      <label class="ef-field"><span>${t("Umfang")}</span><select class="imp-srd">
        <option value="1">${t("Nur 5e-SRD (offizielle Grundregeln)")}</option>
        <option value="">${t("Alle Open5e-Quellen (inkl. Drittanbieter)")}</option></select></label>
    </div>`,
  ddb: () => `
    <ol class="imp-steps">
      <li>${t("Einmalig dieses Lesezeichen in die Lesezeichenleiste ziehen:")} <a class="ddb-bookmarklet" href="javascript:${encodeURIComponent(DDB_BOOKMARKLET)}">${t("📋 DDB kopieren")}</a></li>
      <li>${escapeHtml(t("Auf D&D Beyond angemeldet die Seite öffnen und das Lesezeichen anklicken: eine Klasse (für ihre Unterklassen), ein Volk, einen Hintergrund, ein Talent oder den Anhang eines Abenteuers (für Monster und magische Gegenstände)."))}</li>
      <li>${t("Hier einfügen. Mehrere Seiten kann man nacheinander kopieren und untereinander einfügen.")}</li>
    </ol>
    <textarea class="imp-text" rows="3" placeholder="${t("Hier einfügen (Strg+V)")}" aria-label="${t("Kopierte Seite")}"></textarea>
    <label class="ef-field"><span>${t("Oder die gespeicherte Seite wählen (Strg+S, „nur HTML“)")}</span>
      <input type="file" class="imp-files" accept=".html,.htm,text/html" multiple /></label>
    <p class="muted small">${escapeHtml(t("Ganze Abenteuer mit Orten, NPCs und Karten liest „Einrichtung → Abenteuer von D&D Beyond“."))}</p>`,
  file: () => `
    <label class="ef-field"><span>${t("Dateien (.json, .docx, .odt, .txt, .md)")}</span>
      <input type="file" class="imp-files" accept=".json,.docx,.odt,.txt,.md" multiple /></label>
    <label class="ef-field"><span>${t("Oder Text einfügen")}</span><textarea class="imp-text" rows="6"></textarea></label>
    <details class="imp-example"><summary>${t("So muss ein Dokument aussehen")}</summary>
      <div class="form-row">
        <label class="ef-field"><span>${t("Bereich")}</span><select class="imp-ex-kind">${Object.entries(IMPORT_KINDS).map(([k, label]) =>
          `<option value="${k}" ${k === importer.kind ? "selected" : ""}>${label}</option>`).join("")}</select></label>
        <label class="ef-field"><span>${t("Sprache")}</span><select class="imp-ex-lang"><option value="de">Deutsch</option>
          <option value="en" ${window.UI_LANG === "de" ? "" : "selected"}>English</option></select></label>
        <span class="imp-ex-files">${t("Als Vorlage herunterladen:")} <a data-format="docx" download>Word (.docx)</a> · <a data-format="txt" download>${t("Text (.txt)")}</a></span>
      </div>
      <pre class="imp-ex-text" tabindex="0" aria-label="${t("Beispiel")}"></pre>
      <ul class="small">
        <li>${t("Zuoberst der Bereich als Überschrift, darunter jeder Eintrag mit seinem Namen als Überschrift. In Word und LibreOffice sind das die Formatvorlagen Überschrift 1 und 2, in einer Textdatei # und ##.")}</li>
        <li>${t("Die Angaben stehen eine pro Zeile mit den Bezeichnungen der Eingabemaske. Was fehlt, bleibt leer, und die Reihenfolge ist frei.")}</li>
        <li>${t("Merkmale und Aktionen beginnen mit ihrem Namen, fett oder gefolgt von einem Punkt.")}</li>
        <li>${t("Mehrere Bereiche in einem Dokument sind möglich. Deutsch und Englisch werden gelesen, Monster auch so, wie sie in den Regelbüchern von 2014 und 2024 stehen.")}</li>
      </ul></details>
    <p class="muted small">${t("Eine Bibliotheksdatei (.json) kommt genau so zurück, wie sie exportiert wurde. Bei Dokumenten und Texten ist die Erkennung nicht perfekt: Schau die Einträge in der Vorschau an. Monster bleiben als „Zu kontrollieren“ markiert, bis du sie geprüft hast.")}</p>`,
};

function showImportAsk() {
  const ask = importBody.querySelector(".imp-ask");
  ask.innerHTML = `<form>${IMPORT_ASK[importer.source]()}
    <div class="ef-actions"><button type="submit">${t("Vorschau zeigen")}</button><span class="muted small">${t("Importiert wird erst im nächsten Schritt.")}</span></div></form>`;
  ask.querySelector(".imp-all")?.addEventListener("click", () => {
    const boxes = [...ask.querySelectorAll(".imp-kinds input")];
    const on = boxes.some((b) => !b.checked);
    boxes.forEach((b) => { b.checked = on; });
  });
  ask.querySelector(".ddb-bookmarklet")?.addEventListener("click", (e) => {
    e.preventDefault();
    importStatus(t("In die Lesezeichenleiste ziehen, nicht hier anklicken."), true);
  });
  ask.querySelector(".imp-example")?.addEventListener("toggle", showImportExample);
  ask.querySelectorAll(".imp-ex-kind, .imp-ex-lang").forEach((el) => el.addEventListener("change", showImportExample));
  const form = ask.querySelector("form");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    try {
      const page = await loadImportPreview(form);
      if (!page) return;
      if (!page.rows.length) return importStatus(t("Nichts gefunden."), true);
      showImportPreview(page);
    } catch (err) {
      importStatus(err.message, true);
    } finally {
      btn.disabled = false;
    }
  });
}

// The example of the chosen area: shown, and as a file to write one's own entries over.
async function showImportExample() {
  const box = importBody.querySelector(".imp-example");
  const url = (format) => `/api/library/import/example/${box.querySelector(".imp-ex-kind").value}?${new URLSearchParams({
    lang: box.querySelector(".imp-ex-lang").value, format })}`;
  box.querySelectorAll("[data-format]").forEach((a) => { a.href = url(a.dataset.format); });
  const wanted = url("text");
  const pre = box.querySelector(".imp-ex-text");
  pre.dataset.url = wanted;
  const resp = await fetch(wanted);
  const text = resp.ok ? await resp.text() : t("Der Server antwortet mit Fehler {n}.", { n: resp.status });
  if (pre.dataset.url === wanted) pre.textContent = text; // another one was picked meanwhile
}

async function loadImportPreview(form) {
  const source = importer.source;
  if (source === "wyrmdesk" || source === "open5e") {
    const kinds = source === "wyrmdesk" ? [...form.querySelectorAll(".imp-kinds input:checked")].map((b) => b.value) : [form.querySelector(".imp-kind").value];
    if (!kinds.length) return importStatus(t("Wähle mindestens einen Bereich."), true);
    importStatus(t("Lade die Einträge … (kann bis zu einer Minute dauern)"));
    return importPost("/api/library/import/preview", {
      source, kinds, query: form.querySelector(".imp-query")?.value || "", srd: source === "wyrmdesk" || !!form.querySelector(".imp-srd").value,
    });
  }
  const text = form.querySelector(".imp-text").value.trim();
  const parts = [...(text ? [["", text]] : []), ...[...form.querySelector(".imp-files").files].map((f) => [f.name, f])];
  if (!parts.length) return importStatus(t("Erst einfügen oder eine Datei wählen."), true);
  importStatus(t("Lese …"));
  // One after the other into the same preview; a file without anything in it doesn't stop the others.
  let page = null;
  const failed = [];
  for (const [name, body] of parts) {
    const query = new URLSearchParams({ filename: name, token: page ? page.token : "", kind: importer.kind });
    try {
      page = await importRequest(`/api/library/import/read?${query}`, { method: "POST", body });
      if (page.unreadable.length) failed.push([name, page.unreadable.slice(0, 10).join(", ") + (page.unreadable.length > 10 ? " …" : "")].filter(Boolean).join(": "));
    } catch (err) {
      failed.push(name && !err.message.includes(name) ? `${name}: ${err.message}` : err.message);
    }
  }
  if (!page) throw new Error(failed.join(" "));
  page.failed = failed;
  return page;
}

// ---------- step 2: the preview ----------

// Which entries of a D&D Beyond page follow which rules is guessed; the DM may change it.
const importRulesOpen = (row) => importer.page.source === "ddb" && !!row.rules;
const importState = (row) => (row.blocked || row.missing.length ? "incomplete" : row.existing ? "existing" : "new");

function suggestImport(row) {
  row.picked = !row.existing && !row.twin && !row.blocked;
  row.mode = "replace";
}

function showImportPreview(page) {
  importer.page = page;
  page.rows.forEach(suggestImport);
  Object.assign(page, { search: "", show: "", edition: "", limit: IMPORT_PAGE, editing: null });
  const count = (state) => page.rows.filter((r) => importState(r) === state).length;
  const several = [["new", t("Neu")], ["existing", t("Schon vorhanden")], ["incomplete", t("Unvollständig")]].filter(([s]) => count(s));
  const rules = page.rows.some(importRulesOpen);
  importBody.innerHTML = `
    ${page.failed?.length ? `<p class="imp-status bad">${escapeHtml(t("Nicht gelesen: {files}", { files: page.failed.join(" ") }))}</p>` : ""}
    <div class="form-row imp-tools">
      <input class="imp-search" type="search" placeholder="${t("Name suchen...")}" aria-label="${t("Name suchen...")}" />
      <select class="imp-show" aria-label="${t("Anzeigen")}"><option value="">${t("Alle ({n})", { n: page.rows.length })}</option>${several.map(([s, label]) =>
        `<option value="${s}">${label} (${count(s)})</option>`).join("")}</select>
      ${!rules && new Set(page.rows.map((r) => r.is_2024)).size > 1 ? `<select class="imp-edition" aria-label="${t("Regelwerk")}"><option value="">${t("Alle Regelwerke")}</option><option>2014</option><option>2024</option></select>` : ""}
      ${count("existing") || page.rows.some((r) => r.existing) || rules ? `<label class="imp-inline">${t("Schon vorhandene:")} <select class="imp-existing">
        <option value="">${t("auslassen")}</option><option value="replace">${t("ersetzen")}</option><option value="copy">${t("als Kopie dazu")}</option></select></label>` : ""}
      ${rules ? `<label class="imp-inline">${t("Regelwerk für alle:")} <select class="imp-rules-all"><option value="">–</option><option value="0">2014</option><option value="1">2024</option></select></label>` : ""}
    </div>
    <label class="ef-check imp-pick-all"><input type="checkbox" /> <span></span></label>
    <div class="imp-rows"></div>
    <div class="ef-actions imp-foot">
      <button class="ghost imp-back">${t("← Andere Quelle")}</button><span class="imp-status" role="status"></span>
      <button class="imp-run"></button>
    </div>`;
  const $ = (sel) => importBody.querySelector(sel);
  $(".imp-search").addEventListener("input", (e) => { page.search = e.target.value.trim().toLowerCase(); page.limit = IMPORT_PAGE; drawImportRows(); });
  $(".imp-show").addEventListener("change", (e) => { page.show = e.target.value; page.limit = IMPORT_PAGE; drawImportRows(); });
  $(".imp-edition")?.addEventListener("change", (e) => { page.edition = e.target.value; page.limit = IMPORT_PAGE; drawImportRows(); });
  $(".imp-existing")?.addEventListener("change", (e) => {
    for (const r of page.rows) {
      if (!r.existing || r.blocked || r.twin) continue;
      r.picked = !!e.target.value;
      if (e.target.value) r.mode = e.target.value;
    }
    drawImportRows();
  });
  $(".imp-rules-all")?.addEventListener("change", (e) => {
    if (!e.target.value) return;
    page.rows.filter(importRulesOpen).forEach((r) => setImportRules(r, e.target.value === "1"));
    drawImportRows();
  });
  $(".imp-pick-all input").addEventListener("change", (e) => {
    for (const r of importMatches()) if (!r.blocked) r.picked = e.target.checked;
    drawImportRows();
  });
  $(".imp-back").addEventListener("click", showImportSources);
  $(".imp-run").addEventListener("click", runImport);
  drawImportRows();
}

function setImportRules(row, is2024) {
  row.is_2024 = is2024;
  row.existing = row.rules[is2024 ? 1 : 0];
  suggestImport(row);
}

const importMatches = () => importer.page.rows.filter((r) =>
  (!importer.page.search || r.name.toLowerCase().includes(importer.page.search)) && (!importer.page.show || importState(r) === importer.page.show)
  && (!importer.page.edition || (importer.page.edition === "2024") === r.is_2024));

function importRowHtml(r) {
  const badges = [
    r.is_2024 && !importRulesOpen(r) ? `<span class="imp-badge">2024</span>` : "",
    r.missing.length ? `<span class="imp-badge warn">${escapeHtml(r.blocked ? t("Es fehlt: {what}", { what: r.missing.join(", ") }) : t("Ohne {what}", { what: r.missing.join(", ") }))}</span>` : "",
    r.review && !r.blocked ? `<span class="imp-badge">${t("bitte prüfen")}</span>` : "",
    r.twin && !r.existing ? `<span class="imp-badge" title="${t("Derselbe Name kommt in dieser Quelle mehrmals vor. Angehakt wird dieser eine Kopie, wenn der andere auch dabei ist.")}">${t("Name doppelt")}</span>` : "",
  ].join("");
  return `
    <div class="list-item imp-row" data-i="${r.i}">
      <label class="ef-check"><input type="checkbox" class="imp-pick" ${r.picked ? "checked" : ""} ${r.blocked ? "disabled" : ""} /> <strong>${escapeHtml(r.name || t("(ohne Name)"))}</strong></label>
      <span class="muted">${escapeHtml([r.info, r.origin].filter(Boolean).join(" · "))}</span>
      ${badges}
      <span class="spacer"></span>
      ${importRulesOpen(r) ? `<select class="imp-rules" aria-label="${t("Regelwerk")}"><option value="0">2014</option><option value="1" ${r.is_2024 ? "selected" : ""}>2024</option></select>` : ""}
      ${r.existing ? `<span class="muted">${t("Schon vorhanden")}</span><select class="imp-mode" aria-label="${t("Schon vorhanden")}">
        <option value="">${t("auslassen")}</option>
        <option value="replace" ${r.picked && r.mode === "replace" ? "selected" : ""}>${t("ersetzen")}</option>
        <option value="copy" ${r.picked && r.mode === "copy" ? "selected" : ""}>${t("als Kopie dazu")}</option></select>` : ""}
      <button class="ghost imp-edit" aria-expanded="${importer.page.editing === r.i}">${t("Ansehen")}</button>
    </div>`;
}

function drawImportRows() {
  const page = importer.page;
  const rows = importMatches();
  const box = importBody.querySelector(".imp-rows");
  const shown = rows.slice(0, page.limit);
  const kinds = new Set(page.rows.map((r) => r.kind));
  let last = null;
  // The open form is moved over, not built anew: what was typed in it stays.
  const form = box.querySelector(".imp-form");
  box.innerHTML = shown.map((r) => {
    const head = kinds.size > 1 && r.kind !== last ? `<h3>${IMPORT_KINDS[r.kind]} (${rows.filter((x) => x.kind === r.kind).length})</h3>` : "";
    last = r.kind;
    return head + importRowHtml(r);
  }).join("") || `<p class="muted">${t("Keine Treffer für die aktuellen Filter.")}</p>`;
  if (rows.length > shown.length) {
    const more = document.createElement("button");
    more.className = "ghost";
    more.textContent = t("Weitere {n} zeigen", { n: Math.min(IMPORT_PAGE, rows.length - shown.length) });
    more.addEventListener("click", () => { page.limit += IMPORT_PAGE; drawImportRows(); });
    box.append(more);
  }
  if (form && page.editing !== null) box.querySelector(`[data-i="${page.editing}"]`)?.after(form);
  if (!box.querySelector(".imp-form")) page.editing = null;
  drawImportCount();
}

function drawImportCount() {
  const page = importer.page;
  const rows = importMatches().filter((r) => !r.blocked);
  const picked = rows.filter((r) => r.picked).length;
  const all = importBody.querySelector(".imp-pick-all input");
  all.checked = rows.length > 0 && picked === rows.length;
  all.indeterminate = picked > 0 && picked < rows.length;
  importBody.querySelector(".imp-pick-all span").textContent = page.search || page.show || page.edition ? t("Alle angezeigten ({n})", { n: rows.length }) : t("Alle auswählen");
  const n = page.rows.filter((r) => r.picked).length;
  const run = importBody.querySelector(".imp-run");
  run.disabled = !n;
  run.textContent = tn(n, "{n} Eintrag importieren", "{n} Einträge importieren");
}

importBody.addEventListener("change", (e) => {
  const el = e.target.closest(".imp-row");
  if (!el) return;
  const row = importer.page.rows[Number(el.dataset.i)];
  if (e.target.matches(".imp-pick")) {
    row.picked = e.target.checked;
    const mode = el.querySelector(".imp-mode");
    if (mode) mode.value = row.picked ? row.mode : "";
  } else if (e.target.matches(".imp-mode")) {
    if (row.blocked) return void (e.target.value = "");
    row.picked = !!e.target.value;
    if (e.target.value) row.mode = e.target.value;
    el.querySelector(".imp-pick").checked = row.picked;
  } else if (e.target.matches(".imp-rules")) {
    setImportRules(row, e.target.value === "1");
    return drawImportRows();
  }
  drawImportCount();
});

// "Ansehen": the entry in the library's own form, to correct it before it goes in.
importBody.addEventListener("click", async (e) => {
  if (!e.target.closest(".imp-edit")) return;
  const page = importer.page;
  const i = Number(e.target.closest(".imp-row").dataset.i);
  const row = page.rows[i];
  importBody.querySelector(".imp-form")?.remove();
  const close = page.editing === i;
  page.editing = close ? null : i;
  if (close) return drawImportRows();
  const url = `/api/library/import/preview/${page.token}/${i}`;
  try {
    const entry = await importRequest(url);
    if (importer.page !== page || page.editing !== i) return;
    if (row.rules) entry.is_2024 = row.is_2024;
    const wrap = document.createElement("div");
    wrap.className = "imp-form";
    wrap.append(entryFormNode(row.kind, entry, {
      submitLabel: t("Übernehmen"),
      cancelLabel: t("Schliessen"),
      onSubmit: async (body) => {
        const fresh = await importRequest(url, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
        Object.assign(row, fresh, { picked: true, twin: row.twin });
        wrap.remove();
        page.editing = null;
        drawImportRows();
      },
      onCancel: () => {
        wrap.remove();
        page.editing = null;
        drawImportRows();
      },
    }));
    importBody.querySelector(`.imp-row[data-i="${i}"]`)?.after(wrap);
    drawImportRows();
  } catch (err) {
    page.editing = null;
    importStatus(err.message, true);
  }
});

async function runImport() {
  const page = importer.page;
  const picked = page.rows.filter((r) => r.picked);
  const btn = importBody.querySelector(".imp-run");
  btn.disabled = true;
  importStatus(t("Importiere …"));
  try {
    const done = await importPost("/api/library/import/run", {
      token: page.token,
      picks: picked.map((r) => ({ i: r.i, mode: r.existing ? r.mode : "skip", ...(importRulesOpen(r) ? { is_2024: r.is_2024 } : {}) })),
    });
    await reloadLibrary(picked.map((r) => r.kind));
    showImportResult(done, picked);
  } catch (err) {
    importStatus(err.message, true);
    btn.disabled = false;
  }
}

// ---------- step 3: the result ----------

function showImportResult(done, picked) {
  importer.page = null;
  const lines = [
    done.added && tn(done.added, "{n} Eintrag neu in der Bibliothek", "{n} Einträge neu in der Bibliothek"),
    done.replaced && tn(done.replaced, "{n} Eintrag ersetzt", "{n} Einträge ersetzt"),
    done.skipped && tn(done.skipped, "{n} Eintrag ausgelassen, weil es ihn inzwischen gibt", "{n} Einträge ausgelassen, weil es sie inzwischen gibt"),
  ].filter(Boolean);
  const review = picked.filter((r) => r.review).length;
  importBody.innerHTML = `
    <div class="imp-result"><h3>✓ ${t("Import fertig")}</h3><ul>${lines.map((l) => `<li>${l}</li>`).join("")}</ul>
      ${review ? `<p>${t("Im Bestiarium zeigt „⚠ Nur zu kontrollierende“ die Monster, die du noch prüfen solltest.")}</p>` : ""}</div>
    <p class="imp-status" role="status"></p>
    <div class="ef-actions">
      ${done.id ? `<button class="ghost imp-undo">${t("↶ Rückgängig")}</button>` : ""}
      <button class="ghost imp-more">${t("Weiteres importieren")}</button><button class="imp-done">${t("Fertig")}</button></div>`;
  importBody.querySelector(".imp-undo")?.addEventListener("click", async (e) => {
    e.target.disabled = true;
    const text = await undoImport(done.id);
    if (text) importBody.querySelector(".imp-result").innerHTML = `<h3>${escapeHtml(text)}</h3>`;
  });
  importBody.querySelector(".imp-more").addEventListener("click", showImportSources);
  importBody.querySelector(".imp-done").addEventListener("click", () => {
    showImportSources();
    importDialog.close();
  });
  importBody.querySelector(".imp-done").focus();
}

// Returns what happened, null if it failed (the reason is then shown).
async function undoImport(id) {
  try {
    const r = await importPost(`/api/library/imports/${id}/undo`, {});
    await reloadLibrary(Object.keys(IMPORT_KINDS));
    return [
      t("Rückgängig gemacht: {removed} entfernt, {restored} wiederhergestellt.", r),
      r.kept.length ? t("Seither geändert und darum behalten: {names}.", { names: r.kept.slice(0, 10).join(", ") + (r.kept.length > 10 ? " …" : "") }) : "",
    ].filter(Boolean).join(" ");
  } catch (err) {
    importStatus(err.message, true);
    return null;
  }
}

async function showRecentImports() {
  const box = importBody.querySelector(".imp-recent");
  let list;
  try {
    list = await importRequest("/api/library/imports");
  } catch {
    return;
  }
  if (!box.isConnected) return;
  box.hidden = !list.length;
  box.querySelector(".list").innerHTML = list.map((r) => `
    <div class="list-item" data-id="${r.id}">
      <strong>${escapeHtml(importSourceTitle(r.source))}</strong>
      <span class="muted">${escapeHtml([r.label !== importSourceTitle(r.source) && r.label, new Date(`${r.created_at.replace(" ", "T")}Z`).toLocaleString(UI_LOCALE, { dateStyle: "short", timeStyle: "short" }),
        t("{added} neu, {replaced} ersetzt", r)].filter(Boolean).join(" · "))}</span>
      <span class="spacer"></span><button class="ghost">${t("↶ Rückgängig")}</button></div>`).join("");
  box.querySelectorAll(".list-item").forEach((el) => el.querySelector("button").addEventListener("click", async (e) => {
    if (!confirm(t("Diesen Import rückgängig machen? Neue Einträge werden gelöscht, ersetzte wiederhergestellt."))) return;
    e.target.disabled = true;
    const text = await undoImport(Number(el.dataset.id));
    if (!text) return;
    importStatus(text);
    showRecentImports();
  }));
}
